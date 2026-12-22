"""fifosim.py - the reader and the FIFO stall models for the h5 Glide FIFOSTAT trace (clean-room lane).

`voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat/fifosim.py` reads what OUR h5
Glide's measurement build retro3dfx-094l-fifostat writes with FX_GLIDE_FIFOSTAT=<file> (format:
the branch's h5fifostat.h, pinned as tests/native/h5fifostat_pin.h) and models the write-combined
FIFO stall on the V5 6000: TODAY's path, which must reproduce the stall the trace measured (the
self-check), and DESIGN (b), a cached shadow buffer trickled into the FIFO at session starts and
drained at sync points and swaps.

What is pinned here, on synthetic traces whose answer is known:
* the reader: a file the TRUE C trace code wrote (tests/native/harness/h5_fifostat_writer.c,
  compiled against the pin) reads back field for field; a torn, short or foreign file is refused;
* the self-check PASSES on a trace made by a bus of the stated rate and lead, and FAILS when the
  model is given the wrong bus or lead - a check that cannot fail checks nothing; it FAILS a model
  that puts the right total in the wrong frames (review, 094l), and does not judge the per-frame r
  of frames that are alike;
* timing noise alone is not a stall: a session's measured stall is signed and the clean sessions'
  mean residual comes off it, so a stall-free trace with noise is NOTHING TO CHECK and design (b)
  removes nothing from it (review, 094l: max(0, dur - I) read +/-150 cycles of noise as a stall);
* rows are numbered from the header: a partial row after a full frame table is frames_seen - 1;
* the intrinsic cost fit recovers a + c*B from sessions that cannot have stalled, and the grid fit
  recovers the bus rate and lead;
* a read of the card clamps the modelled bus (PCI ordering), and the clamp is counted;
* design (b) on hand-computable traces: a big session drained at the swap stalls exactly
  (B - L)/R; sessions with room to trickle stall nothing; a small slice leaves the rest for the
  swap; NOEND bytes are carried; the offset carries across frames;
* frames that cannot be modelled (a full buffer, the event cap, the file write, a mode set, the
  trace's end) are refused with the reason, never averaged in;
* the command line's exit status: 0 read and checked, 1 the self-check FAILED, 2 unreadable.

FIFOSIM_PATH overrides the module's path (the mutation check runs these tests against planted
faults). Nothing here talks to a network or a fleet box.
"""
import importlib.util
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EV = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat"
SIM = Path(os.environ.get("FIFOSIM_PATH", EV / "fifosim.py"))
HARNESS = REPO / "tests/native/harness/h5_fifostat_writer.c"
NATIVE = REPO / "tests/native"


def _load():
    if not SIM.exists():
        pytest.skip(f"{SIM} is missing - fifosim NOT tested")
    spec = importlib.util.spec_from_file_location("fifosim_under_test", SIM)
    m = importlib.util.module_from_spec(spec)
    was, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # no __pycache__ in the evidence folder
    try:
        spec.loader.exec_module(m)
    finally:
        sys.dont_write_bytecode = was
    return m


fs = _load()

HZ = 2_000_000_000
# h5fifostat.h: types, flags, marks
T_SESSION, T_MAKEROOM, T_SWAP, T_FINISH, T_STATUS = 0, 1, 2, 3, 4
T_LFBLOCK, T_OPEN = 6, 10
F_NOEND, F_MAKEROOM, F_FENCE = 1, 2, 4
M_OPEN, M_CLOSE, M_PARTIAL, M_WINDOW, M_WRITE = 1, 2, 4, 8, 16
ROW_NAMES = ("t0_lo", "t0_hi", "cycles", "sessions", "bytes", "sess_cycles", "fifo_bytes", "noend",
             "empty", "idle_ends", "mr_calls", "mr_waits", "mr_wait_cycles", "mr_polls", "fences",
             "wraps", "rec_first", "rec_n", "rec_dropped", "ev_dropped", "ev_nested", "marks")


def info(ty, flags=0, low=0):
    return (ty << 28) | ((flags & 0xF) << 24) | (low & 0xFFFFFF)


def row(**kw):
    """a frame row: 54 u32 in h5fs_frame's declaration order"""
    v = [0] * 54
    t0 = kw.pop("t0", 0)
    v[0], v[1] = t0 & 0xFFFFFFFF, t0 >> 32
    for k, x in kw.items():
        v[ROW_NAMES.index(k)] = x
    return v


def write_trace(rows, recs, files=("gdraw.c",), first=0, count=None, hz=HZ, flags=1,
                build="retro3dfx-094l-fifostat h5 glide3x c-trisetup v2", exe="WolfSP.exe",
                rec_cap=None, rec_dropped=0, frames_lost=0, ev_cap=256, hook=50, rdtsc=30):
    """the file format, written independently of the reader (offsets typed from h5fifostat.h)"""
    count = len(rows) if count is None else count
    h = bytearray(256)
    h[0:8] = b"H5FIFOST"
    for off, v in ((8, 1), (12, 256), (16, 16), (20, 216), (24, 64), (28, len(files)), (32, first),
                   (36, count), (40, len(recs)), (44, rec_cap or max(len(recs), 1)), (48, rec_dropped),
                   (52, len(rows)), (56, len(rows) + frames_lost), (60, frames_lost), (64, ev_cap),
                   (68, flags), (80, hook), (84, rdtsc), (88, 262144), (92, 4), (96, 1024), (100, 768),
                   (104, 16), (108, 1), (112, 0x10000), (116, 4242), (120, 1), (124, 1)):
        struct.pack_into("<I", h, off, v)
    struct.pack_into("<Q", h, 72, hz)
    h[128:128 + len(build)] = build.encode()
    h[192:192 + len(exe)] = exe.encode()
    out = bytes(h)
    for f in files:
        out += f.encode().ljust(64, b"\0")
    for r in rows:
        out += struct.pack("<54I", *r)
    for r in recs:
        out += struct.pack("<4I", *r)
    return out


def synth(frames=12, R_mbps=230.0, L=940.0, a=120.0, c=0.6, seed=1, bursts=8, per_burst=25,
          status_every=3, sizes=(256, 512, 768, 1024, 1536, 2048), big_first=0.0):
    """a trace made by today's write-combined path with a known bus: rows + records, every frame in
    the window. The reads (status calls, the swap's pending-swap read) wait for the posted writes."""
    rnd = random.Random(seed)
    R = R_mbps * 1e6 / HZ
    t = 1_000_000
    T = float(t)
    rows, recs = [], []
    for f in range(frames):
        t0 = t
        fr = []
        nsess = nbytes = 0

        def session(B, t_now):
            nonlocal T, nsess, nbytes
            s = t_now
            Tp = max(T, s) + B / R
            e = max(s + a + c * B, Tp - L / R)
            d = int(round(e - s))
            T = max(Tp, s + d)
            fr.append((s - t0, d, B, info(T_SESSION, 0, (1 << 16) | (len(fr) & 0xFFFF))))
            nsess += 1
            nbytes += B
            return s + d

        for b in range(bursts):
            t += rnd.randint(20000, 60000)
            for k in range(per_burst):
                if k == 0:
                    B = 8192 if rnd.random() < big_first else rnd.randint(16, 900)
                else:
                    B = rnd.choice(sizes)
                t = session(B, t) + rnd.randint(50, 400)
            if status_every and b % status_every == 0:
                ts = t
                te = max(ts + 300, int(math.ceil(T)) + 50)
                fr.append((ts - t0, te - ts, 0x80000000, info(T_STATUS)))
                t = te + 100
        ts = t
        thr = max(200, int(math.ceil(T - ts)) + 10)
        t = session(16, ts + thr + 100) + 300
        fr.append((ts - t0, t - ts, thr, info(T_SWAP)))
        rows.append(row(t0=t0, cycles=t - t0, sessions=nsess, bytes=nbytes, rec_first=len(recs),
                        rec_n=len(fr), marks=M_WINDOW))
        recs.extend(fr)
    return rows, recs


def trace_of(rows, recs, **kw):
    return fs.Trace(write_trace(rows, recs, **kw), "synthetic")


def params(**kw):
    kw.setdefault("hz", HZ)
    return fs.Params(**kw)


# ---- the reader -------------------------------------------------------------------------------
def _cc():
    return os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")


@pytest.fixture(scope="module")
def c_trace(tmp_path_factory):
    cc = _cc()
    if not cc:
        pytest.skip("no host C compiler - the C-written trace is NOT checked")
    d = tmp_path_factory.mktemp("fifostat_writer")
    exe = d / "writer"
    r = subprocess.run([cc, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", "-I", str(NATIVE),
                        str(HARNESS), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = d / "t.bin"
    r = subprocess.run([str(exe), str(out)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return fs.Trace.load(out), json.loads(r.stdout)


def test_a_trace_the_c_code_wrote_reads_back_field_for_field(c_trace):
    t, want = c_trace
    h = t.h
    assert h["build"].startswith(fs.BUILD_PREFIX)
    assert h["exe"] == "harness.exe"
    assert (h["first"], h["count"], h["ev_cap"]) == (1, 2, 3)
    assert h["tsc_hz"] == HZ and h["hook_cycles"] == 55 and h["rdtsc_cycles"] == 31
    assert h["fifo_bytes"] == 8192 and h["chips"] == 4 and (h["width"], h["height"], h["bpp"]) == (1024, 768, 16)
    assert h["flags"] & fs.H_PARTIAL_ROW and h["flags"] & fs.H_WINDOW_DONE and h["flags"] & fs.H_AT_CLOSE
    assert h["rows"] == want["rows"] + 1 == len(t.rows)          # + the partial row
    assert h["rec_n"] == want["records"] == len(t.recs)
    assert t.files == ["gdraw.c", "gxdraw.c"]
    assert want["done_at"] == 2 and want["window_done"] == 1
    assert want["path_len"] == len("C:\\RETRO_AGENT\\cr\\t.bin")
    for i in range(4):
        r = t.rows[i]
        assert r["frame"] == i
        for k in ("sessions", "bytes", "noend", "cycles", "wraps", "ev_dropped", "ev_nested", "mr_calls",
                  "rec_n", "fifo_bytes"):
            src = {"noend": "noend", "ev_dropped": "ev_dropped", "ev_nested": "ev_nested"}.get(k, k)
            assert r[k] == want[src][i], (k, i)
        assert r["empty"] == want["empty"][i] and r["idle_ends"] == want["idle"][i]
        assert r["bytes"] == want["frame_bytes"][i]
        assert bool(r["marks"] & M_WINDOW) == (i in (1, 2))
    assert t.rows[1]["wraps"] == 1 and t.rows[1]["fifo_bytes"] == t.rows[1]["bytes"] + 4   # the jump packet
    last = t.rows[4]
    assert last["marks"] & M_PARTIAL and last["marks"] & M_CLOSE and last["sessions"] == 1
    # frame 1's records: 13 sessions (one NOEND), a MakeRoom wait, grFinish, 3 of 4 status, the swap
    kinds = [fs.rtype(x[3]) for x in t.records(t.rows[1])]
    assert kinds.count(T_SESSION) == 13 and kinds.count(T_FINISH) == 1 and kinds.count(T_SWAP) == 1
    assert kinds.count(T_STATUS) == 3 and kinds.count(T_MAKEROOM) == 1
    fin = [x for x in t.records(t.rows[1]) if fs.rtype(x[3]) == T_FINISH][0]
    assert fin[3] & 0xFFFFFF == 2                                # two status polls nested in it
    noend = [x for x in t.records(t.rows[1]) if fs.rtype(x[3]) == T_SESSION and fs.rflags(x[3]) & F_NOEND]
    assert len(noend) == 1 and noend[0][1] == 0 and noend[0][2] == 20
    assert fs.site(t, noend[0][3]) == ("gxdraw.c", 700)
    first = t.records(t.rows[1])[0]
    assert fs.rflags(first[3]) == F_FENCE and first[2] == 64 and fs.site(t, first[3]) == ("gdraw.c", 100)
    # frame 3 runs on across the pause: no wrap, its bytes counted from the paused position
    assert t.rows[3]["fifo_bytes"] == t.rows[3]["bytes"]


def test_the_tsc_rate_is_read_as_64_bits():
    rows, recs = synth(frames=2, bursts=2, per_burst=3)
    t = fs.Trace(write_trace(rows, recs, hz=(1 << 32) + 12345))
    assert t.h["tsc_hz"] == (1 << 32) + 12345


def test_a_torn_short_or_foreign_file_is_refused():
    rows, recs = synth(frames=2, bursts=2, per_burst=3)
    good = write_trace(rows, recs)
    fs.Trace(good)
    for bad, why in ((good[:-1], "truncated"), (good + b"\0", "truncated"), (good[:100], "shorter"),
                     (b"NOTFIFO!" + good[8:], "magic"),
                     (good[:8] + struct.pack("<I", 2) + good[12:], "version"),
                     (good[:16] + struct.pack("<I", 20) + good[20:], "layout")):
        with pytest.raises(fs.TraceError, match=why):
            fs.Trace(bad)
    # a row naming records past the end
    r2 = [list(x) for x in rows]
    r2[1][ROW_NAMES.index("rec_n")] += 5
    with pytest.raises(fs.TraceError, match="past the end"):
        fs.Trace(write_trace(r2, recs))


# ---- today's model and its self-check ---------------------------------------------------------
def test_the_intrinsic_cost_is_fitted_from_sessions_that_cannot_have_stalled():
    rows, recs = synth()
    t = trace_of(rows, recs)
    a, c, n, _ = fs.fit_intrinsic(t, t.rows, params())
    assert n >= 80                                   # the bursts' first sessions
    assert a == pytest.approx(120.0, abs=6.0)
    assert c == pytest.approx(0.6, abs=0.02)
    # a session bigger than the lead stalls even after a long gap: it must not be fitted
    rows, recs = synth(big_first=0.35, seed=3)
    t = trace_of(rows, recs)
    big = [x for x in t.recs if fs.rtype(x[3]) == T_SESSION and x[2] == 8192]
    assert len(big) >= 20 and min(x[1] for x in big) > 120 + 0.6 * 8192 + 1000   # they did stall
    a, c, n, _ = fs.fit_intrinsic(t, t.rows, params())
    assert a == pytest.approx(120.0, abs=6.0) and c == pytest.approx(0.6, abs=0.02)
    # with no session clean enough, it refuses rather than guessing
    with pytest.raises(fs.TraceError, match="cannot be fitted"):
        fs.fit_intrinsic(t, t.rows[:1], params(), min_clean=10_000)


def test_the_self_check_passes_with_the_bus_that_made_the_trace():
    rows, recs = synth()
    t = trace_of(rows, recs)
    P = params(bus_mbps=230, lead=940)
    intr = fs.fit_intrinsic(t, t.rows, P)[:2]
    today = fs.model_today(t, t.rows, P, intr)
    chk = fs.selfcheck(today, P, 0.25)
    assert chk["verdict"] == "PASS"
    assert chk["rel_err"] < 0.02
    assert chk["r"] > 0.99
    assert chk["meas_stall_cycles"] > 0.2 * chk["frame_cycles"]       # a real stall was measured
    assert sum(f["clamps"] for f in today) == 0                         # the reads agree with the bus


@pytest.mark.parametrize("bus,lead", [(460, 940), (115, 940), (230, 4096), (230, 128)])
def test_the_self_check_fails_with_the_wrong_bus_or_lead(bus, lead):
    rows, recs = synth()
    t = trace_of(rows, recs)
    P = params(bus_mbps=bus, lead=lead)
    intr = fs.fit_intrinsic(t, t.rows, params())[:2]
    chk = fs.selfcheck(fs.model_today(t, t.rows, P, intr), P, 0.25)
    assert chk["verdict"] == "FAIL", chk


def test_a_trace_with_no_stall_is_nothing_to_check():
    rows, recs = synth(sizes=(16, 32, 64))
    t = trace_of(rows, recs)
    P = params()
    chk = fs.selfcheck(fs.model_today(t, t.rows, P, fs.fit_intrinsic(t, t.rows, P)[:2]), P, 0.25)
    assert chk["verdict"] == "NOTHING TO CHECK"


def quiet_noisy(frames=6, groups=61, spike=900):
    """a trace with NO bus stall whose session times carry right-skewed noise: every session 32 bytes
    (I = 139 cycles), one in ten +spike cycles - in the clean sessions (each group's first after a
    30 000-cycle gap, the frame's very first excepted: nothing precedes it) as often as in the rest:
    groups 1..60 are clean and 6 of them spiked. Median residual 0, mean spike / 10."""
    rows, recs = [], []
    t = 1_000_000
    for f in range(frames):
        t0, fr = t, []
        for g in range(groups):
            t += 30000
            for i in range(10):
                d = 139 + (spike if (i + g) % 10 == 3 else 0)
                fr.append((t - t0, d, 32, info(T_SESSION)))
                t += d + 200
        fr.append((t - t0, 600, 300, info(T_SWAP)))
        t += 600
        rows.append(row(t0=t0, cycles=t - t0, sessions=10 * groups, bytes=320 * groups, rec_first=len(recs),
                        rec_n=len(fr), marks=M_WINDOW))
        recs.extend(fr)
    return rows, recs


def test_timing_noise_alone_is_not_a_stall():
    P = params(bus_mbps=230, lead=940)
    t = trace_of(*quiet_noisy())
    a, c, n, delta = fs.fit_intrinsic(t, t.rows, P)
    assert (a, c) == (139.0, 0.0) and n == 6 * 60 and delta == pytest.approx(90.0)
    today = fs.model_today(t, t.rows, P, (a, c, delta))
    chk = fs.selfcheck(today, P, 0.25)
    assert chk["model_stall_cycles"] == 0.0                      # the bus keeps up: nothing stalls
    assert chk["meas_stall_cycles"] == pytest.approx(0.0, abs=1e-6)
    assert chk["verdict"] == "NOTHING TO CHECK"
    # what max(0, dur - I) made of it: 90 cycles a session, 2.6 % of the frames - a FAIL
    pos = sum(max(0.0, sx + delta) for f in today for sx, _ in f["per_session"])
    assert pos > 0.02 * chk["frame_cycles"]
    # design (b) removes no stall that was never there
    b = fs.model_b(t, t.rows, params(trickle_cycles=0), (a, c, delta))
    assert sum(f["removed"] for f in b) == pytest.approx(0.0, abs=1e-6)
    # ... and so does the path the step runs
    summ, _, _ = fs.analyse(t, params(trickle_cycles=0), [1024])
    assert summ["intrinsic"]["delta_cycles"] == pytest.approx(90.0)
    assert summ["selfcheck"]["verdict"] == "NOTHING TO CHECK"
    assert summ["b"]["1024"]["removed_ms"] == pytest.approx(0.0, abs=1e-9)
    # the review's case: zero-median uniform noise of +/-150 cycles on synth's stall-free trace
    rows, recs = synth(sizes=(16, 32, 64))
    rnd = random.Random(5)
    recs = [(r[0], max(1, int(round(r[1] + rnd.uniform(-150, 150)))), r[2], r[3])
            if fs.rtype(r[3]) == T_SESSION else r for r in recs]
    t = trace_of(rows, recs)
    intr = fs.fit_intrinsic(t, t.rows, P)
    chk = fs.selfcheck(fs.model_today(t, t.rows, P, (intr[0], intr[1], intr[3])), P, 0.25)
    assert chk["verdict"] == "NOTHING TO CHECK" and abs(chk["meas_stall_cycles"]) < 0.005 * chk["frame_cycles"]


def test_the_stall_in_the_wrong_frames_fails_even_when_the_total_matches():
    P = params()

    def fr(meas, mod):
        return {"meas_stall": meas, "model_stall": mod, "cycles": 4_000_000}
    # the review's case: measured in frame 0, modelled in frame 1 - the total exact, r -0.5
    chk = fs.selfcheck([fr(1e6, 0), fr(0, 1e6), fr(0, 0)], P, 0.25)
    assert chk["rel_err"] == 0.0 and chk["r"] == pytest.approx(-0.5)
    assert chk["verdict"] == "FAIL" and chk["failed_on"] == ["frames"] and chk["frame_err"] == pytest.approx(2.0)
    # the bound: the sum of the frames' errors against the measured total, 2 * tol by default
    near = [fr(1e6, 0.7e6), fr(1e6, 1.3e6), fr(1e6, 1e6)]            # total exact, 0.6e6 of 3e6 off
    chk = fs.selfcheck(near, P, 0.25)
    assert chk["frame_err"] == pytest.approx(0.2) and chk["frame_tol"] == 0.5 and chk["verdict"] == "PASS"
    assert fs.selfcheck(near, P, 0.25, frame_tol=0.19)["verdict"] == "FAIL"
    assert fs.selfcheck(near, P, 0.25, frame_tol=0.21)["verdict"] == "PASS"
    # frames that are alike, with small opposite errors: r is -1 and means nothing - PASS
    rnd = random.Random(2)
    alike = []
    for _ in range(50):
        e = rnd.uniform(-1.0, 1.0) * 20000
        alike.append(fr(1e6 + e, 1e6 - e))
    chk = fs.selfcheck(alike, P, 0.25)
    assert chk["r"] < -0.99 and chk["verdict"] == "PASS"
    # and the total still decides on its own
    chk = fs.selfcheck([fr(1e6, 1.3e6)] * 3, P, 0.25)
    assert chk["failed_on"] == ["total"] and chk["verdict"] == "FAIL"


def test_a_partial_row_after_a_full_frame_table_is_numbered_from_the_header():
    rows, recs = synth(frames=3, bursts=2, per_burst=3)
    rows[-1][ROW_NAMES.index("marks")] |= M_PARTIAL
    t = trace_of(rows, recs, frames_lost=5, flags=1 | fs.H_PARTIAL_ROW)
    assert [r["frame"] for r in t.rows] == [0, 1, 7]     # 2 rows stored, 5 frames lost, then the partial one
    t = trace_of(rows, recs, frames_lost=5)               # no partial row: every row is its index
    assert [r["frame"] for r in t.rows] == [0, 1, 2]
    bad = bytearray(write_trace(rows, recs, frames_lost=5))
    struct.pack_into("<I", bad, 56, len(rows) + 4)        # frames seen disagrees with rows + lost
    with pytest.raises(fs.TraceError, match="cannot be numbered"):
        fs.Trace(bytes(bad))


def test_the_grid_fit_recovers_the_bus_and_the_lead():
    rows, recs = synth(frames=6, R_mbps=230, L=1024)
    t = trace_of(rows, recs)
    P = params()
    intr = fs.fit_intrinsic(t, t.rows, P)[:2]
    fit = fs.fit_bus(t, t.rows, P, intr, rates=[190, 200, 210, 220, 230, 240, 250, 260, 270],
                     leads=[512, 768, 1024, 1536, 2048])
    err, mb, L = fit[0]
    assert (mb, L) == (230, 1024), fit[:3]


def test_a_read_of_the_card_clamps_the_modelled_bus():
    # 8000 bytes at a 230 MB/s bus take 69565 cycles; a status read returns 1000 cycles after the
    # session: the real bus was done (PCI ordering), the model's was not - clamp, and the next
    # session (bus idle in truth) then shows no modelled stall
    P = params(bus_mbps=230, lead=940)
    recs = [(100, 600, 8000, info(T_SESSION)),
            (1700, 300, 0, info(T_STATUS)),
            (2100, 500, 512, info(T_SESSION))]
    rows = [row(t0=1_000_000, cycles=5000, sessions=2, bytes=8512, rec_n=3, marks=M_WINDOW)]
    t = trace_of(rows, recs)
    f = fs.model_today(t, t.rows, P, (100.0, 0.5))[0]
    assert f["clamps"] == 1
    assert f["clamp_cycles"] == pytest.approx(100 + 8000 / P.R - 2000, rel=1e-9)
    assert f["per_session"][1] == (pytest.approx(500 - (100 + 256)), 0.0)
    # without the read the second session is modelled as stalled behind the first's bytes
    t2 = trace_of([row(t0=1_000_000, cycles=5000, rec_n=2, marks=M_WINDOW)], [recs[0], recs[2]])
    f2 = fs.model_today(t2, t2.rows, P, (100.0, 0.5))[0]
    assert f2["clamps"] == 0 and f2["per_session"][1][1] > 10_000


def test_noend_bytes_still_load_the_modelled_bus():
    # a NOEND session (its end unknown) still put 8000 bytes on the bus: the next session waits
    P = params(bus_mbps=230, lead=940)
    recs = [(100, 0, 8000, info(T_SESSION, F_NOEND)), (2100, 500, 512, info(T_SESSION))]
    t = trace_of([row(t0=0, cycles=90000, rec_n=2, marks=M_WINDOW)], recs)
    f = fs.model_today(t, t.rows, P, (100.0, 0.5))[0]
    assert f["noend_bytes"] == 8000 and f["sessions"] == 1
    want = (100 + 8000 / P.R + 512 / P.R - 940 / P.R) - (2100 + 100 + 256)
    assert f["model_stall"] == pytest.approx(want, rel=1e-9)


def test_a_noidle_lfb_lock_is_not_a_read_and_an_idle_one_is():
    P = params()
    for a_field, clamps in ((0x00, 1), (0x10, 0)):          # GR_LFB_NOIDLE = 0x10
        recs = [(100, 600, 8000, info(T_SESSION)), (1700, 300, a_field, info(T_LFBLOCK))]
        t = trace_of([row(t0=0, cycles=5000, rec_n=2, marks=M_WINDOW)], recs)
        assert fs.model_today(t, t.rows, P, (100.0, 0.5))[0]["clamps"] == clamps


# ---- design (b) -------------------------------------------------------------------------------
def _b(recs, cycles, slice_bytes=1024, copy_mbps=1e9, trickle=0, frames=1, **pk):
    rows = []
    for i in range(frames):
        mine = [r for r in recs if r[4] == i] if recs and len(recs[0]) == 5 else (recs if i == 0 else [])
        rows.append((mine, cycles))
    flat, rr = [], []
    for i, (mine, cyc) in enumerate(rows):
        mine = [r[:4] for r in mine]
        rr.append(row(t0=1_000_000 + i * cycles, cycles=cyc, rec_first=len(flat), rec_n=len(mine), marks=M_WINDOW))
        flat.extend(mine)
    t = trace_of(rr, flat)
    P = params(slice_bytes=slice_bytes, copy_mbps=copy_mbps, trickle_cycles=trickle, **pk)
    return fs.model_b(t, t.rows, P, (100.0, 0.5)), P


def test_b_a_big_session_drained_at_the_swap_stalls_exactly_what_does_not_fit():
    # one 4000-byte session that today took 30000 cycles (I = 100 + 2000 = 2100), then the swap
    out, P = _b([(1000, 30000, 4000, info(T_SESSION)), (40000, 2000, 0, info(T_SWAP))], 50000)
    f = out[0]
    assert f["removed"] == pytest.approx(30000 - 2100)
    assert f["stall_b"] == pytest.approx((4000 - 940) / P.R, rel=1e-6)
    assert f["drained"] == 4000 and f["trickled"] == 0
    assert f["frame_b"] == pytest.approx(50000 - (30000 - 2100) + (4000 - 940) / P.R, rel=1e-6)


def test_b_sessions_with_room_to_trickle_stall_nothing():
    # 500-byte sessions 20000 cycles apart: each start trickles the previous one's bytes into an
    # idle bus; only the last is left for the swap, and it fits the lead
    recs = [(1000 + 20000 * k, 400, 500, info(T_SESSION)) for k in range(10)]
    recs.append((1000 + 20000 * 10, 500, 0, info(T_SWAP)))
    out, P = _b(recs, 300000)
    f = out[0]
    assert f["stall_b"] == pytest.approx(0.0, abs=1e-6)
    assert f["trickled"] == 500 * 9 and f["drained"] == 500
    assert f["removed"] == pytest.approx(10 * (400 - 350))


def test_b_a_small_slice_leaves_the_rest_for_the_swap():
    recs = [(1000 + 20000 * k, 400, 500, info(T_SESSION)) for k in range(10)]
    recs.append((1000 + 20000 * 10, 500, 0, info(T_SWAP)))
    out, P = _b(recs, 300000, slice_bytes=100)
    f = out[0]
    assert f["trickled"] == 100 * 9
    pend = 500 * 10 - 900
    assert f["drained"] == pend
    assert f["stall_b"] == pytest.approx((pend - 940) / P.R, rel=1e-6)


def test_b_a_trickle_never_stalls_and_the_swaps_own_packet_is_drained():
    # 1000-byte sessions 1000 cycles apart: the bus takes 115 bytes in that time, so after the
    # first one a trickle moves only what the bus drained; the swap's packet (inside the swap
    # event) is drained at the swap's end
    recs = [(1000 + 1000 * k, 300, 1000, info(T_SESSION)) for k in range(5)]
    recs += [(7000, 3000, 0, info(T_SWAP)), (7500, 200, 64, info(T_SESSION))]
    out, P = _b(recs, 12000, slice_bytes=4096)
    f = out[0]
    assert f["trickle_stall"] == 0.0
    assert 940 <= f["trickled"] < 940 + 4 * 200
    assert f["drained"] + f["trickled"] == pytest.approx(5 * 1000 + 64)
    assert f["pending_end"] == 0.0
    assert f["stall_b"] > 0


def test_b_the_copy_and_the_bookkeeping_are_charged():
    recs = [(1000 + 20000 * k, 400, 500, info(T_SESSION)) for k in range(10)]
    recs.append((1000 + 20000 * 10, 500, 0, info(T_SWAP)))
    out, P = _b(recs, 300000, copy_mbps=500, trickle=40)
    f = out[0]
    assert f["book_b"] == pytest.approx(400)
    assert f["copy_b"] == pytest.approx(5000 / P.C, rel=1e-6)
    assert f["frame_b"] == pytest.approx(300000 - f["removed"] + f["stall_b"] + f["copy_b"] + 400, rel=1e-9)


def test_b_noend_bytes_are_carried_and_sync_points_drain():
    recs = [(1000, 0, 3000, info(T_SESSION, F_NOEND)),
            (2000, 100, 0, info(T_FINISH)),
            (3000, 400, 200, info(T_SESSION)),
            (9000, 500, 0, info(T_SWAP))]
    out, P = _b(recs, 20000)
    f = out[0]
    assert f["drained"] == 3200
    assert f["stall_b"] == pytest.approx((3000 - 940) / P.R, rel=1e-6)    # at grFinish; 200 B fit later
    assert f["removed"] == pytest.approx(400 - 200)


def test_b_the_offset_and_the_backlog_carry_into_the_next_frame():
    # frame 0 ends with a full drain right at its end; frame 1 starts with that backlog
    recs = [(1000, 100, 940, info(T_SESSION), 0), (1200, 10, 0, info(T_SWAP), 0),
            (5, 400, 940, info(T_SESSION), 1), (500, 10, 0, info(T_SWAP), 1)]
    out, P = _b(recs, 1210, frames=2)
    assert out[0]["stall_b"] == pytest.approx(0.0, abs=1e-6)
    # at frame 1's swap the first 940 bytes have drained only partly: a stall
    assert out[1]["stall_b"] > 0
    # the backlog drains over the MEASURED time from frame 0's last drain: a frame 0 that runs on
    # 48 800 cycles after its swap leaves frame 1 an idle bus
    out, P = _b(recs, 50000, frames=2)
    assert out[1]["stall_b"] == pytest.approx(0.0, abs=1e-6)


# ---- frames that cannot be modelled -----------------------------------------------------------
def test_frames_that_cannot_be_modelled_are_refused_with_the_reason():
    rows, recs = synth(frames=8, bursts=20, per_burst=10)
    marks = [M_WINDOW, M_WINDOW | M_WRITE, M_WINDOW | M_PARTIAL, M_WINDOW | M_OPEN, M_WINDOW,
             M_WINDOW, M_WINDOW, 0]
    for i, m in enumerate(marks):
        rows[i][ROW_NAMES.index("marks")] = m
    rows[4][ROW_NAMES.index("rec_dropped")] = 3
    rows[5][ROW_NAMES.index("ev_dropped")] = 1
    t = trace_of(rows, recs)
    summ, today, b = fs.analyse(t, params(trickle_cycles=0), [1024])
    assert summ["usable"] == [0, 6]
    why = dict(summ["refused"])
    assert set(why) == {1, 2, 3, 4, 5}                  # frame 7 is outside the window: not listed
    assert "WRITE" in why[1] and "PARTIAL" in why[2] and "OPEN" in why[3]
    assert "dropped" in why[4] and "cap" in why[5]
    assert [f["frame"] for f in today] == [0, 6]


def test_analyse_reports_a_foreign_build_and_marks_b_unverified_when_the_check_fails():
    rows, recs = synth(frames=6)
    t = trace_of(rows, recs, build="retro3dfx-094i h5 glide3x")
    summ, _, _ = fs.analyse(t, params(bus_mbps=460, trickle_cycles=0), [1024, 4096])
    assert summ["build_ok"] is False
    assert summ["selfcheck"]["verdict"] == "FAIL"
    assert all(v["verified"] is False for v in summ["b"].values())
    summ, _, _ = fs.analyse(trace_of(rows, recs), params(trickle_cycles=0), [1024])
    assert summ["build_ok"] is True and summ["b"]["1024"]["verified"] is True
    # the v1 build (914cb72) timed the swap's a from its loop: not the build this reader models
    assert fs.BUILD_C == "retro3dfx-094l-fifostat h5 glide3x c-trisetup v2"
    for other in ("retro3dfx-094l-fifostat h5 glide3x c-trisetup v1", "retro3dfx-094l-fifostat h5 glide3x asm-trisetup v2"):
        summ, _, _ = fs.analyse(trace_of(rows, recs, build=other), params(trickle_cycles=0), [1024])
        assert summ["build_ok"] is False, other


def test_the_command_line(tmp_path, capsys):
    rows, recs = synth(frames=6)
    p = tmp_path / "t.bin"
    p.write_bytes(write_trace(rows, recs))
    j = tmp_path / "s.json"
    c = tmp_path / "f.csv"
    assert fs.main([str(p), "--json", str(j), "--csv", str(c), "--slice", "512,2048"]) == 0
    out = capsys.readouterr().out
    assert "PASS" in out and "DESIGN (b) slice 512" in out and "DESIGN (b) slice 2048" in out
    s = json.loads(j.read_text())
    assert s["selfcheck"]["verdict"] == "PASS" and set(s["b"]) == {"512", "2048"}
    lines = c.read_text().splitlines()
    assert len(lines) == 7 and lines[0].startswith("frame,frame_ms,meas_stall_ms")
    assert fs.main([str(p), "--bus-mbps", "460", "--quiet"]) == 1
    (tmp_path / "torn.bin").write_bytes(p.read_bytes()[:-3])
    assert fs.main([str(tmp_path / "torn.bin"), "--quiet"]) == 2
    assert fs.main([str(tmp_path / "missing.bin"), "--quiet"]) == 2
    # the hooks: taken out of both frame times when asked
    assert fs.main([str(p), "--json", str(j), "--subtract-hooks"]) == 0
    assert "taken out of the frame times; the stalls are still the traced timeline" in capsys.readouterr().out
    s2 = json.loads(j.read_text())
    assert s2["today"]["frame_ms"] < s["today"]["frame_ms"]
    # the per-frame tolerance reaches the check
    assert s["selfcheck"]["frame_tol"] == 0.5
    assert fs.main([str(p), "--json", str(j), "--frame-tol", "0.0", "--quiet"]) == 1
    s3 = json.loads(j.read_text())
    assert s3["selfcheck"]["frame_tol"] == 0.0 and s3["selfcheck"]["failed_on"] == ["frames"]
