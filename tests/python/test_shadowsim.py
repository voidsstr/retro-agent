"""shadowsim.py + gentrace.py - the P0 simulator for the h5 Glide shadow FIFO (clean-room lane, V5 6000).

`voodoo-cleanroom/vcr-kmd/evidence/perf_1222/shadowsim/shadowsim.py` started as a copy of the armed
FIFOSTAT step's fifosim.py (md5 2aab847458db74a9ed25c959541d44a7) and adds what
voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md sec. 7.4 asks of P0: ICD site sets (sparse,
spread, marks), the cap with its forced copies, the lock window's write-through, grLfbUnlock as a
drain, the mirror's costs as parameters, and the sec. 7.4 go/no-go. gentrace.py writes synthetic
traces in the a23e3d1 format whose answers are known.

What is pinned here, each on a synthetic trace whose answer is known:
* the generator writes EXACTLY what the true C trace code writes: the same calls replayed through
  the pinned h5fifostat.h (tests/native/harness/h5_fifostat_replay.c) give byte-identical files,
  including record and event caps, lost frames, wraps, a rebase, NOEND, nesting, marks and a partial
  row; the reader reads them back;
* with every addition switched off the shadow model IS fifosim's design (b), frame for frame, and
  `shadowsim.py fifosim` prints what the armed fifosim.py prints;
* a burst plus a gap hides min(L, g*BW) - in direct mode (the trace) and with Glide's sites only (P2);
* an ICD stretch is covered only while its backlog lasts (and only up to the cap), and not at all in
  the stretch after a swap (the swap ended drained);
* with zero costs, the cap's pacing equals direct mode (exactly for a burst that runs into the swap,
  within one packet a burst otherwise), and a cap that is ignored breaks that;
* a lock window drains at every session end; grLfbUnlock drains; MakeRoom's drain runs inside the
  measured wait;
* the lock count follows glfb.c (sec. 4.2): a nested lock's, an unlock's and a region read's or
  write's own packets are written with the count at 0 (never written through), the count is back
  after a region, a failed unlock leaves it, and an idle lock's read waits for the lock's own last
  drain;
* the self-check FAILS on a trace whose stall today's model cannot reproduce, and then every
  prediction says UNVERIFIED and the command exits 1; NOTHING TO CHECK tags every go/no-go
  UNVERIFIED too;
* a trace with no marks says "no marks in this trace" and predicts nothing for marks - never a
  substitute; marks are written only on request and then the file is flagged not-a23e3d1; a trace
  WITH marks that --placements leaves out decides nothing, and never says "no marks";
* the go/no-go on both sides of +3 %, for each rule of sec. 7.4, and end to end; NO DECISION (never
  NO-GO) when the placement the rule decides on was not predicted; INVALID for a mirror kind whose
  cap breaks a sec. 5.3 limit, kept out of the overall; the overall line, the JSON and the CSV carry
  the self-check's verdict and the costs' state;
* a --costs file is MEASURED only when it says "measured": true, gives site_cycles and was measured
  at the trace's TSC rate; --mark-type refuses a type a23e3d1 defines.

SHADOWSIM_PATH and GENTRACE_PATH override the modules' paths (shadowsim/mutate.py runs these tests
against planted faults). Nothing here talks to a network or a fleet box, and nothing touches the
armed step's folder (glide094l_fifostat/): its fifosim.py is only read and run with -B.
"""
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SD = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/shadowsim"
SIM = Path(os.environ.get("SHADOWSIM_PATH", SD / "shadowsim.py"))
GEN = Path(os.environ.get("GENTRACE_PATH", SD / "gentrace.py"))
ARMED = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat/fifosim.py"
ARMED_MD5 = "2aab847458db74a9ed25c959541d44a7"
REPLAY = REPO / "tests/native/harness/h5_fifostat_replay.c"
NATIVE = REPO / "tests/native"


def _load(path, name):
    if not path.exists():
        pytest.skip(f"{path} is missing - NOT tested")
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    was, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # no __pycache__ in evidence folders
    try:
        spec.loader.exec_module(m)
    finally:
        sys.dont_write_bytecode = was
    return m


ss = _load(SIM, "shadowsim_under_test")
gt = _load(GEN, "gentrace_under_test")

L = 940.0
INF = math.inf


def zero_costs(miss=0.0, copy=1e12, site=0.0, session=0.0, measured=True):
    return {"measured": measured, "source": "test", "miss_cpb": {"plain": miss, "aliased": miss},
            "copy_mbps": copy, "site_cycles": site, "session_cycles": session}


def exact(**kw):
    """the policy with the bus's own lead, no line rounding, no cap: the cleanest known answers"""
    base = dict(cap=INF, policy_lead=L, slice_bytes=L, line=0)
    base.update(kw)
    return ss.ShadowParams(**base)


def trace_of(sc_or_data):
    """a Trace of a Scene's file (or of bytes); its bytes kept as .data for the armed reader"""
    data = sc_or_data if isinstance(sc_or_data, bytes) else sc_or_data.finish()
    tr = ss.Trace(data, "synthetic")
    tr.data = data
    return tr


def run(tr, frac=None, placements=(), spread=(2.0,), S=None, c=None, include_first=False, **kw):
    c = c or zero_costs()
    S = S or exact()
    P = ss.Params(tr.h["tsc_hz"], 230.0, L, 0, c["copy_mbps"], 0, 0)
    summ, today, res = ss.analyse_shadow(tr, P, S, c, frac, "test", placements, spread,
                                         include_first=include_first, **kw)
    return summ, today, res, P


def frame(res, name, f, kind="plain"):
    return {x["frame"]: x for x in res[kind][name][0]}[f]


def calib(sc):
    """frame 0: sessions that cannot stall, for the intrinsic fit; ends with a swap"""
    sc.clean(40)
    sc.gap(us=50)
    sc.swap(read_cycles=60000)


def R_cycles(sc):
    return sc.R                                   # bytes a cycle


def I(sc, B):
    return sc.a + sc.c * B


# ---- the generator writes what the C code writes ------------------------------------------------
def _cc():
    return os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    cc = _cc()
    if not cc:
        pytest.skip("no host C compiler - the generator is NOT checked against the C writer")
    d = tmp_path_factory.mktemp("replay")
    exe = d / "replay"
    r = subprocess.run([cc, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", "-I", str(NATIVE), str(REPLAY),
                        "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr

    def go(script, out):
        sp = d / "s.txt"
        sp.write_text(script)
        r = subprocess.run([str(exe), str(sp), str(out)], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    return go


def torture():
    """every writer path: window, caps (records, events, frames), NOEND, empty, idle, nesting, a nested
    MakeRoom wait, fences, wraps, a rebase, OPEN/CLOSE/type-14 marks, path separators, long strings"""
    w = gt.Writer(first=1, count=3, ev_cap=2, t0=10 ** 6, pos0=4096, rec_cap=40, frm_cap=3)
    t, off, fifo = 10 ** 6, 4096, 8192
    files = ("h5/glide3/src/gdraw.c", "h5\\glide3\\src\\gxdraw.c", "fxcmd.h")
    w.mark(gt.T_OPEN, t + 1)
    for fr in range(6):
        for k in range(7):
            nb = 64 * (k + 1)
            if off + nb + 64 > fifo:
                w.makeroom_calls(1)
                w.wrap(off + 4)
                off = 0
            w.room_check(off, files[k % 3], 100 + k, gt.F_FENCE if k == 0 else 0)
            t += 50
            w.stamp(t)
            off += nb
            t += 200 + 3 * nb
            w.end(t, off)
            t += 300
        w.room_check(off, files[2], 700, 0)        # left open: closed NOEND by the next
        w.stamp(t + 5)
        off += 20
        t += 60
        w.room_check(off, files[2], 701, gt.F_MAKEROOM)
        w.stamp(t)
        t += 40
        w.end(t, off)                              # empty
        w.end(t + 1, off)                          # idle
        w.ev_begin()
        w.ev_begin()
        w.ev_end(gt.T_STATUS, t + 10, t + 20, 0x80000000)
        w.makeroom_wait(t + 30, t + 130, 9, fr == 3)
        w.ev_end(gt.T_FINISH, t + 5, t + 300, 0)
        t += 400
        for k in range(4):                         # the cap (2) drops two
            w.ev_begin()
            w.ev_end(gt.T_STATUS, t, t + 7, k)
            t += 20
        w.mark(14, t)
        w.ev_begin()
        ts = t
        w.room_check(off, files[0], 2833, 0)
        w.stamp(t + 20)
        off += 16
        t += 90
        w.end(t, off)
        t += 500
        w.makeroom_calls(2)
        w.ev_end(gt.T_SWAP, ts, t, 77)
        w.frame_end(t, off)
        t += 1000
        if fr == 2:
            p = w.pos(off)
            off = 256
            w.rebase(p, off)
    w.room_check(off, files[1], 1000, 0)
    w.stamp(t)
    off += 32
    t += 300
    w.end(t, off)
    w.mark(gt.T_CLOSE, t + 10)
    meta = gt.default_meta(2_000_000_000, exe="a" * 80, flags=gt.H_CTRISETUP | gt.H_AT_CLOSE, fifo_bytes=fifo,
                           build=gt.BUILD_C + " " + "x" * 40)
    return w, w.serialize(meta, True, t + 20, off)


def test_the_generator_writes_byte_for_byte_what_the_c_trace_code_writes(replay, tmp_path):
    w, data = torture()
    out = tmp_path / "c.bin"
    info = replay(w.script_text(), out)
    assert out.read_bytes() == data
    assert info["rows"] == 3 and info["files"] == 3
    tr = ss.Trace(data, "torture")                 # and the reader takes it
    assert tr.h["frames_lost"] == 3 and tr.h["rec_dropped"] > 0 and tr.h["rows"] == 4
    assert len(tr.h["exe"]) == 63 and tr.h["build"].startswith(gt.BUILD_C)
    assert any(r["ev_dropped"] for r in tr.rows) and any(r["wraps"] for r in tr.rows)
    for kind in ("burst", "rtcw", "lock", "marks"):
        sc, data = gt.demo(kind, 3)
        out = tmp_path / f"{kind}.bin"
        replay(sc.script, out)
        assert out.read_bytes() == data, kind


def test_a_scene_reads_back_with_its_known_answers():
    sc, data = gt.demo("rtcw", 4)
    tr = ss.Trace(data, "rtcw")
    assert tr.h["build"] == ss.BUILD_C and tr.h["exe"] == "WolfMP.exe"
    assert tr.h["flags"] & ss.H_WINDOW_DONE and tr.h["flags"] & ss.H_AT_WINDOW
    assert not tr.h["flags"] & ss.H_PARTIAL_ROW
    assert [r["frame"] for r in tr.rows] == [0, 1, 2, 3]
    for r, a in zip(tr.rows, sc.answers["frames"]):
        assert r["sessions"] == a["sessions"] and r["bytes"] == a["bytes"] and r["cycles"] == a["cycles"]
        assert ss.usable(tr, r) is None
    assert sc.a23e3d1 and sc.answers["a23e3d1"]


def test_marks_are_written_only_on_request_and_then_the_file_is_not_a23e3d1():
    sc = gt.Scene()
    with pytest.raises(ValueError):
        sc.icd_mark()
    sc2, _ = gt.demo("marks", 2)
    assert not sc2.a23e3d1


# ---- with the additions off it is fifosim's design (b) ------------------------------------------
def _armed():
    import hashlib
    if not ARMED.exists():
        pytest.skip("the armed fifosim.py is absent")
    assert hashlib.md5(ARMED.read_bytes()).hexdigest() == ARMED_MD5, "the armed fifosim.py changed"
    return _load(ARMED, "fifosim_armed_readonly")


def _mr_scene():
    sc = gt.Scene(first=0, count=4)
    calib(sc)
    for _ in range(3):
        sc.burst(12, 480, gap_cycles=40)
        sc.session(480, mr_wait=(3000, 7))
        sc.session(200, noend=True)
        sc.gap(us=15)
        sc.event(gt.T_STATUS, 200)
        sc.burst(6, 300)
        sc.lock()
        sc.session(64)
        sc.unlock()
        sc.gap(us=12)
        sc.swap()
    return sc


@pytest.mark.parametrize("kind", ["rtcw", "lock", "mr"])
def test_with_every_addition_off_it_is_fifosims_design_b_frame_for_frame(kind):
    fs = _armed()
    tr = trace_of(_mr_scene() if kind == "mr" else gt.demo(kind, 4)[1])
    rows = [r for r in tr.rows if ss.usable(tr, r) is None]
    P = ss.Params(tr.h["tsc_hz"], 230.0, L, 1024, 2000.0, 50.0, 0)
    a, c, n, d = ss.fit_intrinsic(tr, rows, P)
    S = ss.ShadowParams(cap=INF, policy_lead=L, slice_bytes=1024, line=0, miss_cpb=0.0, site_cycles=50.0,
                        session_cycles=0.0, lock_wt=False, unlock_drain=False, mr_drain=False, read_wait=False)
    got = ss.model_shadow(tr, rows, P, (a, c, d), S, None)
    ft = fs.Trace(tr.data, "x")
    want = fs.model_b(ft, [r for r in ft.rows if fs.usable(ft, r) is None],
                      fs.Params(tr.h["tsc_hz"], 230.0, L, 1024, 2000.0, 50.0, 0), (a, c, d))
    assert len(got) == len(want)
    for g, w in zip(got, want):
        for k in ("frame_b", "removed", "stall_b", "copy_b", "book_b", "trickled", "drained", "pending_end"):
            assert g[k] == pytest.approx(w[k], rel=1e-12, abs=1e-9), (k, g["frame"])


def test_the_fifosim_subcommand_prints_what_the_armed_fifosim_prints(tmp_path):
    _armed()
    sc, data = gt.demo("rtcw", 4)
    p = tmp_path / "t.bin"
    p.write_bytes(data)
    a = subprocess.run([sys.executable, "-B", str(ARMED), str(p), "--slice", "512,1024"], capture_output=True,
                       text=True, timeout=120)
    b = subprocess.run([sys.executable, "-B", str(SIM), "fifosim", str(p), "--slice", "512,1024"],
                       capture_output=True, text=True, timeout=120)
    assert a.returncode == b.returncode == 0, (a.stderr, b.stderr)
    assert a.stdout == b.stdout and "DESIGN (b) slice 512" in a.stdout


# ---- a burst plus a gap hides min(L, g*BW) ------------------------------------------------------
def _two_bursts(gap_us):
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=50)
    sc.burst(20, 480, gap_cycles=40)
    if gap_us:
        sc.gap(us=gap_us)
    sc.burst(20, 480, gap_cycles=40)
    sc.swap(read_cycles=60000)
    return sc


@pytest.mark.parametrize("gap_us", [2.0, 20.0])
def test_a_burst_plus_a_gap_hides_min_L_and_g_times_BW(gap_us):
    base, wide = _two_bursts(0), _two_bursts(gap_us)
    g = wide.us(gap_us)
    lead = L / base.R
    hide = min(g, lead)
    t0, t1 = trace_of(base), trace_of(wide)
    # direct mode, as the trace measured it
    assert t1.rows[1]["cycles"] - t0.rows[1]["cycles"] == pytest.approx(g - hide, abs=4)
    # the TODAY model sees the same (self-check PASS on both)
    s0, _, r0, _ = run(t0)
    s1, _, r1, _ = run(t1)
    assert s0["selfcheck"]["verdict"] == s1["selfcheck"]["verdict"] == "PASS"
    # shadow mode with Glide's sites only gets the same; the last packet's own build is the only slack
    b0, b1 = frame(r0, "P2", 1)["frame_b"], frame(r1, "P2", 1)["frame_b"]
    assert b1 - b0 == pytest.approx(g - hide, abs=I(base, 480) + 4)
    assert b1 - b0 >= g - hide - 4                     # never hides more than one lead


# ---- an ICD stretch is covered only while its backlog lasts, and not after a swap ----------------
def _stretch(n, G_us, first_us=50.0):
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=first_us)
    sc.burst(n, 480, gap_cycles=40)
    sc.gap(us=G_us)
    sc.swap(read_cycles=60000)
    return sc


def test_an_icd_stretch_is_covered_only_while_its_backlog_lasts():
    # a small backlog in a long stretch: the saving is the backlog's bus time, less the lead P2 had
    sc = _stretch(10, 200.0)
    _, _, res, P = run(trace_of(sc), frac=1.0, placements=("spread",), spread=(2.0,))
    p2, p3 = frame(res, "P2", 1), frame(res, "P3 spread:2", 1)
    b = p2["drained"] - 16                              # the swap drains the backlog (and its own packet)
    save = p2["frame_b"] - p3["frame_b"]
    assert b > 2 * L
    assert save == pytest.approx((b - L) / sc.R, rel=0.01)
    assert save < sc.us(200.0) / 2
    assert p3["drained"] == pytest.approx(16, abs=1)    # nothing left for the swap
    assert p3["icd_stall"] == 0 and p3["trickle_stall"] == 0     # a site never copies past the lead
    # a big backlog in a short stretch: the whole stretch is covered, less the lead P2 already had
    sc = _stretch(60, 40.0)
    _, _, res, P = run(trace_of(sc), frac=1.0, placements=("spread",), spread=(2.0,))
    p2, p3 = frame(res, "P2", 1), frame(res, "P3 spread:2", 1)
    save = p2["frame_b"] - p3["frame_b"]
    assert save == pytest.approx(sc.us(40.0) - L / sc.R, abs=I(sc, 480) + 0.01 * sc.us(40.0))


def test_the_cap_copies_down_to_cap_minus_the_lead():
    """one 6000-byte packet, then a room check with the bus idle: the site copies one lead (940),
    the cap (4096) then forces 6000 - 940 - (4096 - 940) = 1904 bytes, once"""
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=20)
    sc.session(6000)
    sc.gap(us=1)
    sc.session(64)
    sc.gap(us=20)
    sc.swap(read_cycles=60000)
    cap = 4096.0
    _, _, res, _ = run(trace_of(sc), S=exact(cap=cap))
    p2 = frame(res, "P2", 1)
    assert p2["forced_n"] == 1
    assert p2["forced"] == pytest.approx((6000 - L) - (cap - L))
    assert p2["trickled"] == pytest.approx(L)


def test_the_cap_bounds_what_a_stretch_can_cover():
    sc = _stretch(60, 300.0)
    cap = 16384.0
    _, _, res, P = run(trace_of(sc), frac=1.0, placements=("spread",), spread=(2.0,), S=exact(cap=cap))
    p2, p3 = frame(res, "P2", 1), frame(res, "P3 spread:2", 1)
    save = p2["frame_b"] - p3["frame_b"]
    assert p2["pending_peak"] <= cap + 480 + 1e-6
    assert save <= (cap + 480 - L) / sc.R + 1
    assert save >= (cap - 2 * L) / sc.R
    _, _, res, P = run(trace_of(_stretch(60, 300.0)), frac=1.0, placements=("spread",), spread=(2.0,))
    nocap = frame(res, "P2", 1)["frame_b"] - frame(res, "P3 spread:2", 1)["frame_b"]
    assert nocap > save * 1.3                           # without the cap the same stretch covers more


def test_the_icd_stretch_is_the_end_of_each_gap_and_its_share_of_the_frame():
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=50)
    for g in (40, 120, 80):
        sc.burst(6, 480, gap_cycles=40)
        sc.gap(us=g)
    sc.swap(read_cycles=60000)
    tr = trace_of(sc)
    row = tr.rows[1]
    P = ss.Params(tr.h["tsc_hz"], 230.0, L, 0, 1e12, 0, 0)
    gmin = ss.GAP_MIN_US * P.hz / 1e6
    gaps = ss.frame_gaps(tr, row, gmin)
    starts = [b[0] for b in ss.busy_intervals(tr, row)]
    for frac in (0.05, 0.2):
        st, info = ss.icd_stretches(tr, row, frac, gmin)
        assert not info["clamped"]
        assert len(st) == len(gaps) >= 3
        for (s0, e0), (gs, ge, _) in zip(st, gaps):
            assert e0 == ge and e0 in starts             # it ends where Glide's next call starts
            assert gs <= s0 < e0
            assert (e0 - s0) / (ge - gs) == pytest.approx(info["share"])   # the same share of each gap
        assert sum(e0 - s0 for s0, e0 in st) == pytest.approx(frac * row["cycles"], rel=1e-9)
    st, info = ss.icd_stretches(tr, row, 0.99, gmin)
    assert info["clamped"] and info["share"] == 1.0      # never more than the gaps


def test_the_site_sets():
    st = [(1000.0, 4000.0), (10000.0, 10600.0)]
    assert ss.sites_sparse(st, 3) == [1000.0, 2000.0, 3000.0, 10000.0, 10200.0, 10400.0]
    assert ss.sites_spread(st, 1000.0) == [1000.0, 2000.0, 3000.0, 10000.0]
    sc, data = gt.demo("rtcw", 3)
    tr = trace_of(data)
    rows = [r for r in tr.rows if ss.usable(tr, r) is None]
    P = ss.Params(tr.h["tsc_hz"], 230.0, L, 0, 1e12, 0, 0)
    gmin = ss.GAP_MIN_US * P.hz / 1e6
    for pl, per_stretch in (("sparse", lambda a, b: 3),
                            ("spread:2", lambda a, b: math.ceil((b - a) / (2 * P.hz / 1e6))),
                            ("spread:8", lambda a, b: math.ceil((b - a) / (8 * P.hz / 1e6)))):
        sites, info = ss.placement_sites(tr, rows, P, pl, 0.216)
        for row in rows:                                 # every site lies in one of the frame's stretches
            st, _ = ss.icd_stretches(tr, row, 0.216, gmin)
            got = sites[row["frame"]]
            assert all(any(a <= t < b for a, b in st) for t in got)
            assert len(got) == sum(per_stretch(a, b) for a, b in st), pl
    assert ss.placement_sites(tr, rows, P, "marks", 0.216)[0] is None


def test_a_site_copies_whole_lines():
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=20)
    sc.session(100)
    sc.gap(us=20)
    sc.session(64)
    sc.gap(us=20)
    sc.swap(read_cycles=60000)
    tr = trace_of(sc)
    _, _, res, _ = run(tr, S=exact(line=64))
    assert frame(res, "P2", 1)["trickled"] == 64          # 100 pending: one whole line, 36 B wait
    _, _, res, _ = run(tr, S=exact(line=0))
    assert frame(res, "P2", 1)["trickled"] == 100


def test_the_mirror_costs_are_charged():
    """a CPU-bound frame (the bus idle at every room check): the misses and per-packet costs add to
    the frame one for one; the copy is charged at its rate, the site checks at their cost"""
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    for _ in range(10):
        sc.gap(us=20)
        sc.session(480)
    sc.gap(us=20)
    sc.swap(read_cycles=60000)
    tr = trace_of(sc)
    _, _, r0, _ = run(tr)
    _, _, r1, _ = run(tr, c=zero_costs(miss=0.5, session=100.0))
    f0, f1 = frame(r0, "P2", 1), frame(r1, "P2", 1)
    bytes_ = tr.rows[1]["bytes"]
    assert f1["miss"] == pytest.approx(0.5 * bytes_ + 100.0 * tr.rows[1]["sessions"])
    assert f1["frame_b"] - f0["frame_b"] == pytest.approx(f1["miss"], abs=1e-6)
    _, _, r2, _ = run(tr, c=zero_costs(copy=100.0, site=200.0))      # a slow copy and dear checks
    f2 = frame(r2, "P2", 1)
    assert f2["copy"] == pytest.approx(bytes_ / (100e6 / tr.h["tsc_hz"]), rel=1e-6)   # every byte, once
    assert f2["book"] == pytest.approx(200.0 * f2["sites"])


def test_the_stretch_after_a_swap_has_nothing_to_copy():
    sc = gt.Scene(first=0, count=3)
    calib(sc)
    for _ in range(2):
        sc.gap(us=100)                              # the frame's first stretch: after the swap
        sc.burst(30, 480, gap_cycles=40)
        sc.swap(read_cycles=0)                      # the burst runs into the swap: no other gap
    tr = trace_of(sc)
    _, _, res, _ = run(tr, frac=1.0, placements=("spread",), spread=(2.0,), include_first=True)
    for f in (1, 2):
        p2, p3 = frame(res, "P2", f), frame(res, "P3 spread:2", f)
        assert p3["icd_sites"] > 40                  # the sites are there ...
        assert p3["icd"] == 0                        # ... and copy nothing
        assert p3["frame_b"] == pytest.approx(p2["frame_b"], abs=1e-6)
    _, _, res, _ = run(tr, frac=1.0, placements=("spread",), spread=(2.0,))
    assert frame(res, "P3 spread:2", 1)["icd_sites"] == 0   # and by default none are put there


# ---- with zero costs, the cap's pacing is direct mode ----------------------------------------------
def test_with_zero_costs_cap_pacing_equals_direct_mode():
    # a burst that runs straight into the swap, packets back to back: direct mode, but for the
    # first packet's build - the shadow's bus starts when that packet is copied, not while it is
    # written (the one packet a burst the mirror always holds, sec. 5.3)
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=30)
    sc.burst(25, 480, gap_cycles=0)
    sc.swap(read_cycles=0)
    tr = trace_of(sc)
    _, _, res, _ = run(tr, S=exact(cap=0.0))
    d = frame(res, "P2", 1)["frame_b"] - tr.rows[1]["cycles"]
    assert d == pytest.approx(I(sc, 480), abs=2 * 26)
    # bursts with gaps (and ICD sites in them): within one packet a burst of direct mode
    sc = gt.Scene(first=0, count=3)
    calib(sc)
    for _ in range(2):
        sc.gap(us=30)
        sc.burst(15, 480, gap_cycles=40)
        sc.gap(us=40)
        sc.burst(15, 480, gap_cycles=40)
        sc.gap(us=30)
        sc.swap(read_cycles=0)
    tr = trace_of(sc)
    bound = 2 * (480 / sc.R) + 2 * 32
    _, _, res, _ = run(tr, frac=1.0, placements=("spread",), spread=(2.0,), S=exact(cap=0.0))
    for f in (1, 2):
        meas = tr.rows[f]["cycles"]
        for name in ("P2", "P3 spread:2"):
            fb = frame(res, name, f)["frame_b"]
            assert abs(fb - meas) <= bound, (name, f, fb - meas)
            assert frame(res, name, f)["pending_peak"] <= 480 + 1e-6
    # the same frames without the cap: the ICD's sites take the gaps, far past one packet a burst
    _, _, res, _ = run(tr, frac=1.0, placements=("spread",), spread=(2.0,), S=exact())
    assert tr.rows[1]["cycles"] - frame(res, "P3 spread:2", 1)["frame_b"] > 2 * bound


# ---- the lock window, the unlock, MakeRoom --------------------------------------------------------
def _lock_scene(ok=True, noidle=False, nested=False, inside=3):
    sc = gt.Scene(first=0, count=2, exe="SeriousSam.exe")
    calib(sc)
    sc.gap(us=20)
    sc.burst(10, 480, gap_cycles=40)
    sc.lock(ok=ok, noidle=noidle)
    if nested:
        sc.lock()
    for _ in range(inside):
        sc.gap(us=5)
        sc.session(64, line=500)
    sc.unlock()
    if nested:
        sc.gap(us=5)
        sc.session(64, line=501)                     # still inside the outer lock
        sc.unlock()
    sc.gap(us=5)
    sc.session(64, line=502)                         # after the window: buffered again
    sc.gap(us=20)
    sc.swap(read_cycles=60000)
    return sc


def test_a_lock_window_drains_at_every_session_end():
    _, _, res, _ = run(trace_of(_lock_scene()), S=exact(cap=16384.0))
    p2 = frame(res, "P2", 1)
    assert p2["through_n"] == 3 and p2["through"] == pytest.approx(3 * 64)
    _, _, res, _ = run(trace_of(_lock_scene(noidle=True)), S=exact(cap=16384.0))
    assert frame(res, "P2", 1)["through_n"] == 3          # NOIDLE is still a lock
    _, _, res, _ = run(trace_of(_lock_scene(nested=True)), S=exact(cap=16384.0))
    assert frame(res, "P2", 1)["through_n"] == 4          # the outer lock still holds after one unlock
    _, _, res, _ = run(trace_of(_lock_scene(ok=False)), S=exact(cap=16384.0))
    assert frame(res, "P2", 1)["through_n"] == 0          # a lock that failed holds nothing
    _, _, res, _ = run(trace_of(_lock_scene()), S=exact(cap=16384.0, lock_wt=False))
    p2 = frame(res, "P2", 1)
    # without the write-through the window's packets stay in the mirror: the next room check's site
    # takes each (the bus drained in the 5 us between), and the unlock finds the last one
    assert p2["through_n"] == 0 and p2["unlock_drained"] == pytest.approx(64)


def test_grlfbunlock_drains():
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=20)
    sc.burst(10, 480, gap_cycles=40)
    sc.gap(us=30)
    sc.unlock()
    sc.gap(us=30)
    sc.swap(read_cycles=60000)
    tr = trace_of(sc)
    _, _, res, _ = run(tr, S=exact())
    p2 = frame(res, "P2", 1)
    assert p2["unlock_drained"] > 2000 and p2["drained"] == pytest.approx(16, abs=1)
    _, _, res, _ = run(tr, S=exact(unlock_drain=False))
    p2 = frame(res, "P2", 1)
    assert p2["unlock_drained"] == 0 and p2["drained"] > 2000


def test_makerooms_drain_runs_inside_the_measured_wait():
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=20)
    sc.burst(12, 480, gap_cycles=40)
    sc.session(480, mr_wait=(400000, 50))           # a 200 us wait for the card: the drain hides in it
    sc.gap(us=20)
    sc.swap(read_cycles=60000)
    tr = trace_of(sc)
    _, _, res, _ = run(tr, S=exact())
    p2 = frame(res, "P2", 1)
    assert p2["mr_drained"] > 3000
    assert p2["mr_extra"] == 0 and p2["mr_hidden"] > 0
    _, _, res, _ = run(tr, S=exact(mr_drain=False))
    assert frame(res, "P2", 1)["mr_drained"] == 0


def test_a_read_after_a_drain_waits_for_the_whole_backlog():
    """PCI ordering: a read of the card cannot complete before the posted writes ahead of it. The bus
    is idle in direct mode when grSstStatus runs (200 us after the burst); the shadow drains its
    backlog there, and the read then waits for the last lead to cross: drain stall + read wait = the
    backlog's whole bus time"""
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=20)
    sc.burst(20, 480, gap_cycles=40)
    sc.gap(us=200)
    sc.event(gt.T_STATUS, 200)
    sc.gap(us=50)
    sc.swap(read_cycles=60000)
    tr = trace_of(sc)
    _, _, res, _ = run(tr, S=exact())
    p2 = frame(res, "P2", 1)
    n = p2["drained"] - 16                                   # the status drain (the swap's packet aside)
    assert n > 4 * L
    assert p2["read_waits"] == 1
    assert p2["read_wait"] == pytest.approx(L / sc.R - 200, abs=2)
    assert p2["stall"] + p2["read_wait"] == pytest.approx(n / sc.R - 200, abs=4)
    _, _, res, _ = run(tr, S=exact(read_wait=False))
    q = frame(res, "P2", 1)
    assert q["read_wait"] == 0 and p2["frame_b"] - q["frame_b"] == pytest.approx(L / sc.R - 200, abs=2)


# ---- the self-check guards every prediction ------------------------------------------------------
def _unexplained():
    """packets bigger than the lead (so the intrinsic fit never sees them) that each stall 20000
    cycles more than the bus can explain: TODAY cannot reproduce the measured stall"""
    sc = gt.Scene(first=0, count=3)
    calib(sc)
    for _ in range(2):
        for _k in range(20):
            sc.gap(us=100)                           # the bus drains between packets
            sc.session(2000, extra=20000)            # the bus explains ~8200 cycles of stall, not 28200
        sc.swap()
    return sc


def test_the_self_check_fails_where_today_cannot_reproduce_the_stall_and_marks_it(tmp_path):
    tr = trace_of(_unexplained())
    summ, _, res, _ = run(tr, frac=0.2, placements=("sparse", "spread"))
    assert summ["selfcheck"]["verdict"] == "FAIL"
    sh = summ["shadow"]
    assert sh["verified"] is False
    for kind in sh["kinds"].values():
        for e in kind.values():
            assert e["verified"] is False and e["verdict"] == "FAIL"
    for g in sh["gonogo"].values():
        assert any("UNVERIFIED" in t for t in g["tags"])
    p = tmp_path / "bad.bin"
    p.write_bytes(_unexplained().finish())
    r = subprocess.run([sys.executable, "-B", str(SIM), str(p)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and "[UNVERIFIED: the self-check said FAIL]" in r.stdout
    # and a trace the model does reproduce PASSES, its predictions verified
    summ, _, _, _ = run(trace_of(_two_bursts(20.0)))
    assert summ["selfcheck"]["verdict"] == "PASS" and summ["shadow"]["verified"] is True


# ---- marks: reported absent, never faked ----------------------------------------------------------
def test_marks_absent_is_reported_never_faked(tmp_path):
    sc, data = gt.demo("rtcw", 4)
    tr = trace_of(data)
    summ, _, res, _ = run(tr, frac=0.216, placements=("sparse", "spread", "marks"), S=exact(cap=16384.0))
    sh = summ["shadow"]
    assert sh["marks"]["count"] == 0 and sh["marks"]["note"] == "no marks in this trace"
    for kind in res.values():
        assert "P3 marks" not in kind and "P3 sparse" in kind
    for g in sh["gonogo"].values():
        assert "marks" not in g["rates"] and not g["why"].startswith("marks")
    p = tmp_path / "t.bin"
    p.write_bytes(data)
    r = subprocess.run([sys.executable, "-B", str(SIM), str(p)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "no marks in this trace" in r.stdout and "P3 marks" not in r.stdout
    # a trace that carries marks gets the placement, and the decision follows the marks
    sc, data = gt.demo("marks", 4)
    summ, _, res, _ = run(trace_of(data), frac=0.216, placements=("sparse", "marks"), S=exact(cap=16384.0))
    assert summ["shadow"]["marks"]["count"] == 4 * 12 * 4
    assert "P3 marks" in res["plain"]
    assert summ["shadow"]["gonogo"]["plain"]["why"].startswith("marks")


# ---- the go/no-go --------------------------------------------------------------------------------
def test_gonogo_rules_on_each_side_of_three_percent():
    g = ss.gonogo
    assert g({"sparse": 3.0})[0] == "GO"
    assert g({"sparse": 2.99})[0] == "NO-GO"
    assert g({"sparse": 2.99, "spread 2 us": 3.0})[0] == "RECORD THE MARKS FIRST"
    assert g({"sparse": 2.99, "spread 2 us": 2.99, "spread 8 us": 2.5})[0] == "NO-GO"
    assert g({"marks": 3.0, "sparse": 0.0})[0] == "GO"
    assert g({"marks": 2.99, "sparse": 10.0, "spread 2 us": 10.0})[0] == "NO-GO"    # marks decide
    assert g({"marks": None, "sparse": 3.01})[0] == "GO"                           # no marks: sparse
    assert g({"sparse": 2.0}) == ("NO-GO", "no marks; sparse +2.0 % < +3 %")
    # nothing the rule decides on was predicted: NO DECISION, never NO-GO (and never spread alone)
    assert g({})[0] == "NO DECISION"
    assert g({"marks": None})[0] == "NO DECISION"
    assert g({"spread 2 us": 50.0, "spread 8 us": 1.0})[0] == "NO DECISION"


def _frames(first_us, n_bursts, gap_us, frames=4, exe="WolfMP.exe"):
    sc = gt.Scene(first=0, count=frames + 1, exe=exe)
    calib(sc)
    for _ in range(frames):
        sc.gap(us=first_us)
        for _b in range(n_bursts):
            sc.gap(us=gap_us)
            sc.burst(14, 478, gap_cycles=170)
        sc.swap()
    return sc


def _cli(tmp_path, sc, *args):
    p = tmp_path / "t.bin"
    p.write_bytes(sc.finish())
    r = subprocess.run([sys.executable, "-B", str(SIM), str(p), *args], capture_output=True, text=True,
                       timeout=180)
    return r


def test_gonogo_end_to_end_each_side_of_three_percent(tmp_path):
    r = _cli(tmp_path, _frames(400, 12, 40))         # RtCW-like: the ICD's stretches are long
    assert r.returncode == 0, r.stderr
    assert "GO/NO-GO (aliased mirror, sec. 7.4): GO - no marks; sparse predicts" in r.stdout
    assert "PROVISIONAL: costs UNMEASURED" in r.stdout
    r = _cli(tmp_path, _frames(15000, 3, 40))        # the game's own work dwarfs the stall
    assert r.returncode == 0, r.stderr
    assert "GO/NO-GO (aliased mirror, sec. 7.4): NO-GO" in r.stdout
    assert "GO/NO-GO overall: NO-GO" in r.stdout


def test_spread_only_says_record_the_marks_first(tmp_path):
    r = _cli(tmp_path, _frames(400, 6, 120), "--icd-frac", "0.6")
    assert r.returncode == 0, r.stderr
    assert "RECORD THE MARKS FIRST" in r.stdout


# ---- the command line ----------------------------------------------------------------------------
def test_measured_costs_drop_the_provisional_tag(tmp_path):
    cp = tmp_path / "costs.json"
    cp.write_text(json.dumps({"measured": True, "source": "ringcost test", "miss_cpb": {"plain": 1.0,
                              "aliased": 0.1}, "copy_mbps": 4000.0, "site_cycles": 35, "tsc_hz": 2004.55e6}))
    r = _cli(tmp_path, _frames(400, 12, 40), "--costs", str(cp), "--json", str(tmp_path / "s.json"))
    assert r.returncode == 0, r.stderr
    assert "SHADOW costs (MEASURED: ringcost test)" in r.stdout and "PROVISIONAL" not in r.stdout
    s = json.loads((tmp_path / "s.json").read_text())
    assert s["shadow"]["costs"]["measured"] is True and s["shadow"]["costs"]["site_cycles"] == 35
    r = _cli(tmp_path, _frames(400, 12, 40), "--costs", str(cp), "--copy-mbps", "3000")
    assert "PROVISIONAL" in r.stdout and "hand-set" in r.stdout      # a hand-set value is not a measurement


def test_the_icd_share_comes_from_the_exe_or_is_refused(tmp_path):
    r = _cli(tmp_path, _frames(400, 4, 40, frames=2, exe="quake3.exe"))
    assert r.returncode == 0, r.stderr
    assert "ICD share: NONE" in r.stdout and "prof_q3_c.report.txt" in r.stdout and "NO DECISION" in r.stdout
    r = _cli(tmp_path, _frames(400, 4, 40, frames=2, exe="UnrealTournament.exe"), "--json", str(tmp_path / "u.json"))
    s = json.loads((tmp_path / "u.json").read_text())
    k = s["shadow"]["kinds"]["plain"]
    assert s["shadow"]["icd"]["frac"] == 0.0
    assert k["P3 sparse"]["frame_ms"] == pytest.approx(k["P2"]["frame_ms"])   # UE1: P3 = P2
    r = _cli(tmp_path, _frames(400, 4, 40, frames=2, exe="quake3.exe"), "--icd-frac", "0.163")
    assert "ICD share 16.3 %" in r.stdout and "NO DECISION" not in r.stdout


def test_cap_warnings_and_refusals(tmp_path):
    r = _cli(tmp_path, _frames(400, 4, 40, frames=2), "--cap", "65400")      # + the 478 B packets >= 64 KB
    assert "an ALIASED mirror cannot hold it" in r.stdout
    p = tmp_path / "torn.bin"
    p.write_bytes(gt.demo("burst", 2)[1][:-5])
    r = subprocess.run([sys.executable, "-B", str(SIM), str(p)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 2 and "torn" in r.stderr
    r = _cli(tmp_path, _frames(400, 4, 40, frames=2), "--icd-frac", "1.5")
    assert r.returncode == 2


def test_the_costs_default_to_the_designs_estimates():
    m = ss.COST_PRESETS["mid"]
    # sec. 7.2 per 700 KB at 2004.55 MHz: misses 0.5 ms plain, 0.05 ms aliased; copy 0.125 ms
    assert m["miss_cpb"]["plain"] == pytest.approx(0.5e-3 * 2004.55e6 / 699926, rel=1e-9)
    assert m["miss_cpb"]["aliased"] == pytest.approx(0.05e-3 * 2004.55e6 / 699926, rel=1e-9)
    assert m["copy_mbps"] == pytest.approx(699926 / 0.125e-3 / 1e6, rel=1e-9)
    assert ss.icd_share("WOLFMP.EXE")[0] == pytest.approx(2.04 / 9.45)
    assert ss.icd_share("DOOM3.exe")[0] == 0.51
    assert ss.icd_share("nothing.exe")[0] is None


# ---- the lock count as glfb.c keeps it (sec. 4.2) ------------------------------------------------
OK_LOCK = 1 | (1 << 8) | (1 << 16)                   # type 1, buffer 1, it succeeded
NOIDLE_LOCK = OK_LOCK | gt.GR_LFB_NOIDLE


def _count_scene(case):
    """a burst, then a case of lock calls with 64 B packets; through_n counts the packets written
    through (lfbLockCount != 0 at their end). Each case's comments give the count glfb.c has there."""
    sc = gt.Scene(first=0, count=2, exe="SeriousSam.exe")
    calib(sc)
    sc.gap(us=20)
    sc.burst(10, 480, gap_cycles=40)

    def pkt(line):
        sc.gap(us=5)
        sc.session(64, line=line)

    if case in ("write", "read"):                    # a region alone: its packets at 0, then 0
        sc.gap(us=5)
        sc.event(gt.T_LFBWRITE if case == "write" else gt.T_LFBREAD, 400, 1 | (1 << 16), sessions=(64,))
        pkt(510)
    elif case in ("write in lock", "read in lock"):  # 1, the region's own at 0, 1 again after it
        sc.lock()
        sc.gap(us=5)
        sc.event(gt.T_LFBWRITE if case == "write in lock" else gt.T_LFBREAD, 400, 1 | (1 << 16), sessions=(64,))
        pkt(511)                                     # through
        sc.unlock()
        pkt(512)
    elif case == "nested lock":                      # 1, the nested lock's own at 0, then 2, 1, 0
        sc.lock()
        sc.gap(us=5)
        sc.event(gt.T_LFBLOCK, 400, NOIDLE_LOCK, sessions=(64,))
        pkt(513)                                     # through (2)
        sc.unlock()
        pkt(514)                                     # through (1)
        sc.unlock()
        pkt(515)
    elif case == "unlock's own":                     # 2, the unlock's own at 0, then 1, 0
        sc.lock()
        sc.lock()
        sc.gap(us=5)
        sc.event(gt.T_LFBUNLOCK, 300, OK_LOCK, read=False, sessions=(64,))
        pkt(516)                                     # through (1)
        sc.unlock()
        pkt(517)
    elif case == "failed unlock":                    # 2, a failed unlock leaves it at 2, then 1, 0
        sc.lock()
        sc.lock()
        pkt(518)                                     # through (2)
        sc.unlock(ok=False)
        pkt(519)                                     # through (2)
        sc.unlock()
        pkt(520)                                     # through (1)
        sc.unlock()
        pkt(521)
    else:
        raise ValueError(case)
    sc.gap(us=20)
    sc.swap(read_cycles=60000)
    return sc


@pytest.mark.parametrize("case, through", [
    ("write", 0), ("read", 0), ("write in lock", 1), ("read in lock", 1), ("nested lock", 2),
    ("unlock's own", 1), ("failed unlock", 3)])
def test_the_lock_count_is_glfbs(case, through):
    """glfb.c (a23e3d1): _grLfbLock saves the count and sets it to 0 (:1610, :1613) for its own
    packets, then count + 1 (:1932); _grLfbUnlock the same (:2094, :2097), then count - 1 (:2158),
    and only when it succeeds (:2092 rval); a region read or write goes through both and writes no
    packet between them - so a call's own packets are never written through, and a region leaves the
    count as it found it (sec. 4.2)"""
    _, _, res, _ = run(trace_of(_count_scene(case)), S=exact(cap=16384.0))
    p2 = frame(res, "P2", 1)
    assert p2["through_n"] == through and p2["through"] == pytest.approx(64 * through)
    assert p2["lock_end"] == 0


@pytest.mark.parametrize("call", ["lock", "noidle lock", "region read"])
def test_a_calls_read_waits_for_its_own_last_drain(call):
    """sec. 4.2: _grLfbLock drains right before its idle block (:1879), after the last of its own
    packets, so the idle read waits for them to cross the bus; a region read reads after its inner
    lock the same way. A NOIDLE lock has no read. The bus is idle before the call."""
    sc = gt.Scene(first=0, count=2)
    calib(sc)
    sc.gap(us=50)
    if call == "region read":
        sc.event(gt.T_LFBREAD, 400, 1 | (1 << 16), sessions=(512,))
    else:
        sc.event(gt.T_LFBLOCK, 400, NOIDLE_LOCK if call == "noidle lock" else OK_LOCK, sessions=(512,))
        sc.gap(us=50)
        sc.unlock()
    sc.gap(us=50)
    sc.swap(read_cycles=60000)
    _, _, res, _ = run(trace_of(sc), S=exact(cap=16384.0))
    p2 = frame(res, "P2", 1)
    if call == "noidle lock":
        assert p2["read_waits"] == 0 and p2["read_wait"] == 0
    else:
        assert p2["read_waits"] == 1 and p2["read_wait"] == pytest.approx(512 / sc.R, abs=2)


# ---- the self-check's verdict on every decision ---------------------------------------------------
def _quiet(exe="WolfMP.exe"):
    """packets the bus finishes before the next one: no stall to speak of (under 1 % of the frame), so
    the self-check has NOTHING TO CHECK"""
    sc = gt.Scene(first=0, count=3, exe=exe)
    calib(sc)
    for _ in range(2):
        for _k in range(10):
            sc.gap(us=20)
            sc.session(480)
        sc.gap(us=20)
        sc.swap(read_cycles=60000)
    return sc


def _overall(stdout):
    return next(ln for ln in stdout.splitlines() if ln.startswith("GO/NO-GO overall:"))


def test_nothing_to_check_tags_every_decision_unverified(tmp_path):
    summ, _, _, _ = run(trace_of(_quiet()), frac=0.216, placements=("sparse", "spread"), S=exact(cap=16384.0))
    assert summ["selfcheck"]["verdict"] == "NOTHING TO CHECK"
    sh = summ["shadow"]
    want = "UNVERIFIED: the self-check said NOTHING TO CHECK"
    assert sh["gonogo"] and all(want in g["tags"] for g in sh["gonogo"].values())
    assert sh["gonogo_overall_decision"] in ss.RANK and want in sh["gonogo_overall_tags"]
    r = _cli(tmp_path, _quiet())
    assert r.returncode == 0, r.stderr
    assert want in _overall(r.stdout)
    assert all(want in ln for ln in r.stdout.splitlines() if ln.startswith("GO/NO-GO ("))


def test_the_overall_decision_carries_its_tags_in_the_report_the_json_and_the_csv(tmp_path):
    p = tmp_path / "bad.bin"
    p.write_bytes(_unexplained().finish())
    js, cs = tmp_path / "bad.json", tmp_path / "bad.csv"
    r = subprocess.run([sys.executable, "-B", str(SIM), str(p), "--json", str(js), "--csv", str(cs)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 1, r.stderr
    line = _overall(r.stdout)
    assert "UNVERIFIED: the self-check said FAIL" in line and "PROVISIONAL: costs UNMEASURED" in line
    sh = json.loads(js.read_text())["shadow"]
    assert sh["gonogo_overall_decision"] in ss.RANK and sh["gonogo_overall_kind"] in ("plain", "aliased")
    assert sh["gonogo_overall_tags"] == ["PROVISIONAL: costs UNMEASURED", "UNVERIFIED: the self-check said FAIL"]
    assert line == "GO/NO-GO overall: " + sh["gonogo_overall"]
    assert "UNVERIFIED: the self-check said FAIL" in sh["gonogo_overall"] and "PROVISIONAL" in sh["gonogo_overall"]
    rows = cs.read_text().splitlines()
    assert rows[0].split(",")[:3] == ["frame", "selfcheck", "costs"] and len(rows) > 1
    assert all(row.split(",")[1:3] == ["FAIL", "UNMEASURED"] for row in rows[1:])
    # a PASS with sec. 7.2's estimates: PROVISIONAL alone, on the line and on every CSV row
    r = _cli(tmp_path, _frames(400, 12, 40), "--csv", str(cs))
    assert r.returncode == 0, r.stderr
    line = _overall(r.stdout)
    assert "PROVISIONAL: costs UNMEASURED" in line and "UNVERIFIED" not in line and "information only" not in line
    assert all(row.split(",")[1:3] == ["PASS", "UNMEASURED"] for row in cs.read_text().splitlines()[1:])
    # a title the rule was not written for
    r = _cli(tmp_path, _frames(400, 12, 40, exe="quake3.exe"), "--icd-frac", "0.163")
    assert "information only: the sec. 7.4 rule is RtCW's" in _overall(r.stdout)


# ---- what a --costs file must prove ---------------------------------------------------------------
def test_a_costs_file_is_measured_only_when_it_says_so_and_matches_the_trace(tmp_path):
    hz = 2004.55e6                                  # the generator's clock
    good = {"measured": True, "source": "ringcost test", "miss_cpb": {"plain": 1.0, "aliased": 0.1},
            "copy_mbps": 4000.0, "site_cycles": 35, "tsc_hz": hz}
    cp, js, cs = tmp_path / "c.json", tmp_path / "s.json", tmp_path / "s.csv"

    def cli(c):
        cp.write_text(json.dumps(c))
        r = _cli(tmp_path, _frames(400, 12, 40), "--costs", str(cp), "--json", str(js), "--csv", str(cs))
        assert r.returncode == 0, r.stderr
        return r.stdout, json.loads(js.read_text())["shadow"], cs.read_text().splitlines()[1].split(",")[2]

    out, sh, col = cli(good)
    assert "SHADOW costs (MEASURED: ringcost test)" in out and "PROVISIONAL" not in out and "UNMEASURED" not in out
    assert sh["costs"]["measured"] is True and sh["costs"]["unmeasured_why"] == [] and col == "MEASURED"
    out, sh, col = cli(dict(good, tsc_hz=hz * 1.019))       # within 2 %: the same machine's clock
    assert sh["costs"]["measured"] is True
    for name, c, why in [
        ("no measured key", {k: v for k, v in good.items() if k != "measured"}, 'it has no "measured" key'),
        ("measured false", dict(good, measured=False), "it says false"),
        ("measured a string", dict(good, measured="yes"), 'it says "yes"'),
        ("measured 1", dict(good, measured=1), "it says 1"),
        ("no site_cycles", {k: v for k, v in good.items() if k != "site_cycles"}, "has no site_cycles"),
        ("no tsc_hz", {k: v for k, v in good.items() if k != "tsc_hz"}, "gives no tsc_hz"),
        ("another clock", dict(good, tsc_hz=hz * 1.05), "another clock's cycles"),
        ("a slower clock", dict(good, tsc_hz=hz / 1.05), "another clock's cycles"),
    ]:
        out, sh, col = cli(c)
        assert sh["costs"]["measured"] is False and col == "UNMEASURED", name
        assert "PROVISIONAL: costs UNMEASURED" in _overall(out), name
        assert any(why in w for w in sh["costs"]["unmeasured_why"]) and f"UNMEASURED: " in out and why in out, name
    # and costs_state on its own (analyse_shadow's callers may hand it a dict): only the bool True counts
    assert ss.costs_state({"measured": True}, None) == (True, [])
    for c in ({}, {"measured": "yes"}, {"measured": 1}, {"measured": None}, {"measured": False}):
        assert ss.costs_state(c, None)[0] is False, c
    assert ss.costs_state({"measured": True, "tsc_hz": 1.0e9}, 2.0e9)[0] is False


def test_the_mark_type_must_be_one_a23e3d1_leaves_free(tmp_path):
    p = tmp_path / "m.bin"
    p.write_bytes(gt.demo("marks", 2)[1])

    def sim(*args):
        return subprocess.run([sys.executable, "-B", str(SIM), str(p), *args], capture_output=True, text=True,
                              timeout=120)
    for t in (0, 5, 13):
        r = sim("--mark-type", str(t))
        assert r.returncode == 2 and f"already defines record type {t}" in r.stderr, t
    for t in (16, -1):
        r = sim("--mark-type", str(t))
        assert r.returncode == 2 and "4 bits" in r.stderr, t
    r = sim("--mark-type", "14")
    assert r.returncode == 0 and "marks (record type 14): no marks" not in r.stdout and "P3 marks" in r.stdout
    r = sim("--mark-type", "15")                     # the type-14 records are then no type a23e3d1 knows
    assert r.returncode == 0 and _overall(r.stdout).startswith("GO/NO-GO overall: NO DECISION")
    assert "another --mark-type" in r.stdout


# ---- NO DECISION, never NO-GO, when the rule's placement was not predicted ------------------------
def test_marks_left_out_or_never_predicted_decide_nothing(tmp_path):
    p = tmp_path / "m.bin"
    p.write_bytes(gt.demo("marks", 4)[1])
    js = tmp_path / "m.json"
    r = subprocess.run([sys.executable, "-B", str(SIM), str(p), "--placements", "sparse,spread", "--json", str(js)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "no marks" not in r.stdout and "LEFT OUT by --placements" in r.stdout and "P3 sparse" in r.stdout
    sh = json.loads(js.read_text())["shadow"]
    for g in sh["gonogo"].values():
        assert g["decision"] == "NO DECISION" and "leaves marks out" in g["why"]
    assert sh["gonogo_overall_decision"] == "NO DECISION" and sh["gonogo_overall_kind"] is None
    assert _overall(r.stdout).startswith("GO/NO-GO overall: NO DECISION")
    # no marks, and sparse not asked for: spread alone decides nothing either
    summ, _, _, _ = run(trace_of(gt.demo("rtcw", 4)[1]), frac=0.216, placements=("spread",), spread=(2.0, 8.0),
                        S=exact(cap=16384.0))
    for g in summ["shadow"]["gonogo"].values():
        assert g["decision"] == "NO DECISION" and g["why"].startswith("neither marks nor sparse")


# ---- a cap that breaks sec. 5.3 makes that mirror kind's decision INVALID -------------------------
def test_a_cap_that_breaks_a_sec_5_3_limit_is_invalid(tmp_path):
    f = ss.cap_limits
    assert f(16384, 512, 1 << 20) == {}
    assert set(f(65536 - 512, 512, 1 << 20)) == {"aliased"}          # cap + the largest == 64 KB
    assert f(65536 - 513, 512, 1 << 20) == {}
    fifo = 16384 + 2 * 512 + 32
    assert set(f(16384, 512, fifo)) == {"plain", "aliased"}          # cap + 2 x the largest == the FIFO - 32
    assert f(16384, 512, fifo + 1) == {}
    assert set(f(INF, 512, 1 << 20)) == {"plain", "aliased"} and "--no-cap" in f(INF, 512, 1 << 20)["plain"]
    assert set(f(16384, 512, 0)) == {"plain", "aliased"}             # no FIFO size: nothing to check against
    assert "no FIFO size" in f(16384, 512, 0)["plain"]
    js = tmp_path / "c.json"
    r = _cli(tmp_path, _frames(400, 4, 40, frames=2), "--cap", "65400", "--json", str(js))   # 478/512 B packets
    assert r.returncode == 0, r.stderr
    sh = json.loads(js.read_text())["shadow"]
    assert sh["gonogo"]["aliased"]["decision"] == "INVALID" and sh["gonogo"]["plain"]["decision"] in ss.RANK
    assert sh["gonogo_overall_kind"] == "plain" and "the aliased mirror is INVALID" in sh["gonogo_overall"]
    assert "ALIASED mirror (UNMEASURED costs)  [INVALID: " in r.stdout
    r = _cli(tmp_path, _frames(400, 4, 40, frames=2), "--cap", "1048000", "--json", str(js))   # FIFO 1 MB
    sh = json.loads(js.read_text())["shadow"]
    assert {g["decision"] for g in sh["gonogo"].values()} == {"INVALID"}
    assert sh["gonogo_overall_decision"] == "INVALID" and _overall(r.stdout).startswith("GO/NO-GO overall: INVALID")
    r = _cli(tmp_path, _frames(400, 4, 40, frames=2), "--no-cap", "--json", str(js))
    sh = json.loads(js.read_text())["shadow"]
    assert {g["decision"] for g in sh["gonogo"].values()} == {"INVALID"} and "--no-cap" in sh["gonogo"]["plain"]["why"]

