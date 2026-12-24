#!/usr/bin/env python3
"""shadowsim2.py - the shadow-FIFO simulator re-calibrated on P1's measured arms (clean-room lane,
our h5 Glide on the Voodoo 5 6000 of .124; host only, 2026-12-24).

P0 (perf_1222/shadowsim/shadowsim.py) predicted P2 and P3 of shadow-fifo.md. The P1 gate
(perf_1223/glide094m_shadow) then measured P1's mode 2 at -11 to -14 % and mode 3 at -5 to -7 %,
against a "bound" of -1 to -2 %. That bound was P0's P2 row's copy and miss cost, not a run of P1's
modes. This script:

  1. REPLAYS P1's modes as built (fork retro3dfx-094m-shadow 7b4d28e: h5shadowx.h, fifo.c) on the
     archived FIFOSTAT traces with P0's machinery - the trace reader, TODAY's model, the removed
     stall, the bus (R, L), the drains, MakeRoom, the read waits and the lock count are P0's,
     loaded from its own file, which is not changed:
       m2    no trickle; a room check that finds more than the cap pending copies ALL of it (keep 0,
             no fence); every sync point drains and fences (h5sfDrainAll);
       m3    m2, plus a drain and a fence at EVERY packet end (_grShadowPacketEnd, wtAlways);
       m3nf  m3 without the per-packet fence: NOT BUILT, the one mode that would separate the copy
             call's cost from the fence's on the card;
     and, for every policy, the FIFO wrap P0 did not have: the lap's tail is copied at the room
     check that wraps (_grShadowWrap). Its fences replace direct mode's own fence-jump-fence, so
     they cost nothing extra [I]. The trace counts wraps per frame without a time; they are placed
     where the frames' bytes cross the FIFO's size (wrap_sessions) [I];
  2. adds the cost terms P1 constrains and P0 did not have, and CALIBRATES them:
       cb    cycles a byte for every byte that passes through the mirror, over ringcost's measured
             misses and copy issue: FITTED on mode 2;
       mode 3's per-packet cost, FITTED on mode 3, in one of four places. P1 cannot tell them apart:
       mode 3 copies once and fences once per packet. qf: a card-side fence (h5sfFence, a locked
       xchg) waits until the bus has drained to qf bytes; f0: a fence costs a fixed f0 cycles;
       call: all of it is the copy CALL (fences free), which P2's trickle would pay at every copy;
       joint: a copy call plus a qf fence, split so both titles agree;
     each under two readings of the stall a shadow mode removes: A, the session's measured stall
     (P0's); B, TODAY's modelled one. That grid (A, A-f0, A-call, A-joint, B, B-f0, B-call, B-joint)
     is fitted to P1's arms as measured, with RtCW's mode 3 - the loosest arm - one standard error
     either way (-rt3+, -rt3-), and with RtCW's mode 3 from its last three runs (-last3: its five
     runs rise in time order). Under A only: a 150-cycle copy call, a write-combined copy at the
     front-side bus's rate, the room check free, no wraps, the bus along the ridge TODAY's
     self-check allows, the GPU absorbing P1's extra time, all four arms one standard error either
     way. A calibration is WITHIN tolerance when all four traced cells are within 1 point of its own
     targets AND every solve converged;
  3. PREDICTS P2 and P3 (sparse, spread, marks when a trace has them), plain and aliased mirror, with
     each calibration, applies shadow-fifo.md sec. 7.4's rule (P0's gonogo) to the central
     calibration A, and reports the range over every calibration and over those within tolerance.
     The decision is ROBUST only when every calibration within tolerance agrees with it;
  4. (`sens`) refits with the copy call FIXED from 35 to 550 cycles under A and B (the one number P1
     cannot see), moves one value at a time from A until RtCW reaches the +3 % line, predicts what
     would separate the copy call from the fence (P2's RtCW cell, the m3nf mode) with each
     calibration, replays P2/P3 with every trickle and cap copy ending on a packet boundary (sec.
     5.3: P2 must) and with a fence after every trickle slice (sec. 3.3: P2 takes none), and walks
     from A back to P0's terms one term at a time.

A fitted value is FITTED, never MEASURED; an assumed one is ASSUMED. Nothing here talks to a network
or a fleet box. Usage:
  shadowsim2.py all [--traces DIR] [--out DIR] [--jobs N]        calibrate, predict, write the reports
  shadowsim2.py sens [--traces DIR] [--results DIR] [--jobs N]   what would turn the decision (after `all`)
  shadowsim2.py replay TRACE --mode m2|m3|m3nf|p2 [knobs]        one replay, printed
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# voodoo-cleanroom/vcr-kmd/evidence; SHADOWSIM2_EVIDENCE lets mutate2.py run a copy kept elsewhere
EVID = Path(os.environ.get("SHADOWSIM2_EVIDENCE", HERE.parent.parent))
P0_PATH = Path(os.environ.get("SHADOWSIM_PATH", EVID / "perf_1222/shadowsim/shadowsim.py"))
P0_MD5 = "4996dc6ffbd1d35912a298a9d4b39347"                  # perf_1222/shadowsim/shadowsim.py as committed
P1_DIR = EVID / "perf_1223/glide094m_shadow"
RINGCOST = EVID / "perf_1222/ringcost/costs.json"
ARCHIVE = Path.home() / ".retro-fleet/v5-evidence/2026-12-23/fifostat-traces"     # read-only, with MD5SUMS
TRACE_DIR = Path(os.environ.get("FIFOSTAT_TRACES", ARCHIVE))
TRACES = {"rt": "fifostat_rt_fs.bin", "q3": "fifostat_q3_fs.bin", "tse": "fifostat_tse_fs.bin",
          "ut": "fifostat_ut_fs.bin", "d3": "fifostat_d3_fs.bin"}
# P1's cells that a FIFOSTAT trace was taken in: the same title, cell, depth, resolution and cfg 5.
# RtCW's differ in texture state (trace: GL_LINEAR_MIPMAP_LINEAR, compression off; P1:
# GL_LINEAR_MIPMAP_NEAREST, compression on); Quake III's in nothing the results rows record [V]
P1_CELL_TRACE = {"rt16": "rt", "q3_16": "q3"}
TITLE_NAMES = {"rt": "RtCW 16-bit", "q3": "Quake III 16-bit", "tse": "Serious Sam TSE 32-bit",
               "ut": "UT (UE1 via g2on3) 16-bit", "d3": "DOOM 3 32-bit"}
P1_CAP = 16384.0                    # FX_GLIDE_SHADOWFIFO_CAP's default; the logs say cap=16384 [V]
FENCE_LIMIT = 65536                 # FX_GLIDE_FENCE_LIMIT in dwords; the logs say fence=65536 [V]
FSB_MBPS = 2133.0                   # 133 MHz DDR x 8 bytes: the Athlon XP's bus, a WC copy's ceiling [I]
GO_PCT = 3.0
TOL_PP = 1.0                        # shadow-fifo.md sec. 9.2: "predicted P1's mode-2 cells within 1 point"


# ---- P0, loaded as it is ----------------------------------------------------------------------
def md5_file(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_p0(path=None):
    path = Path(path or P0_PATH)
    spec = importlib.util.spec_from_file_location("shadowsim_p0", str(path))
    m = importlib.util.module_from_spec(spec)
    was, sys.dont_write_bytecode = sys.dont_write_bytecode, True     # no __pycache__ in evidence folders
    try:
        spec.loader.exec_module(m)
    finally:
        sys.dont_write_bytecode = was
    m.P0_FILE_MD5 = md5_file(path)
    return m


# ---- what P1 measured [V] -----------------------------------------------------------------------
def read_speed(path):
    """speed.txt: {cell: {"m0": [fps], "m2": [fps], "m3": [fps], "file_pct": [...]}}"""
    out = {}
    with open(path) as f:
        for line in f:
            tok = line.split()
            if not tok or not re.fullmatch(r"[a-z0-9_]+", tok[0]) or tok[0] == "title":
                continue
            groups, cur, i = [], [], 1
            while i < len(tok) and len(groups) < 3:
                try:
                    v = float(tok[i])
                except ValueError:
                    break
                cur.append(v)
                i += 1
                if i < len(tok) and tok[i] == "/":
                    i += 1
                    continue
                groups.append(cur)
                cur = []
            if len(groups) != 3:
                continue
            pct = [float(x[:-1]) for x in tok[i:i + 3] if x.endswith("%")]
            out[tok[0]] = {"m0": groups[0], "m2": groups[1], "m3": groups[2], "file_pct": pct}
    return out


def read_sflog(path):
    """the close line of one h5shadow log: {key: int}, and d_<type>: (drains, bytes)"""
    with open(path) as f:
        lines = [ln for ln in f if "at=close" in ln]
    if not lines:
        return None
    d = {}
    for tok in lines[-1].split():
        if "=" not in tok:
            continue
        k, v = tok.split("=", 1)
        if k == "pid":
            continue
        if k.startswith("d_") and "/" in v:
            n, b = v.split("/", 1)
            d[k] = (int(n), int(b))
        elif re.fullmatch(r"\d+", v):
            d[k] = int(v)
        else:
            d[k] = v
    return d


def read_sflogs(folder):
    """{cell: {mode: [close-line dicts, by run]}}"""
    out = {}
    for p in sorted(Path(folder).glob("sf_*_m[23]_*.log")):
        m = re.fullmatch(r"sf_(.+)_m([23])_(\d+)\.log", p.name)
        if not m:
            continue
        d = read_sflog(p)
        if d:
            out.setdefault(m.group(1), {}).setdefault(int(m.group(2)), []).append(d)
    return out


def read_frames(p1_dir):
    """{cell: the timedemo's frames a run} from every round's results.csv [V]"""
    out = {}
    for p in sorted(Path(p1_dir).glob("round_*/*/results.csv")):
        m = re.fullmatch(r"(.+)_(m[023]|warm\d*)(_\d+)?", p.parent.name)
        if not m:
            continue
        with open(p) as f:
            for row in csv.DictReader(f):
                try:
                    out.setdefault(m.group(1), set()).add(int(row["frames"]))
                except (KeyError, ValueError):
                    pass
    return {k: (sorted(v)[0] if len(v) == 1 else None) for k, v in out.items()}


def arm(fps):
    n = len(fps)
    mean = sum(fps) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in fps) / (n - 1)) if n > 1 else 0.0
    return mean, sd, sd / math.sqrt(n)


def rate_of(m0, mx):
    """(rate %, its standard error %) of the runs mx against the runs m0: mean fps over mean fps - 1"""
    z, _, sz = arm(m0)
    m, _, sm = arm(mx)
    r = m / z
    se = r * math.sqrt((sm / m) ** 2 + (sz / z) ** 2)
    return 100.0 * (r - 1.0), 100.0 * se


def meas_rate(speed, cell, mode):
    """(rate %, its standard error %) of mode m against m0, every run"""
    return rate_of(speed[cell]["m0"], speed[cell][f"m{mode}"])


def read_runs(p1_dir):
    """{cell: {mode: [fps, ...]}} in TIME order, from every round's <cell>_m<mode>_<run>/results.csv
    (its stamp) [V]. The warm-up runs are left out."""
    got = {}
    for p in sorted(Path(p1_dir).glob("round_*/*/results.csv")):
        m = re.fullmatch(r"(.+)_m([023])_(\d+)", p.parent.name)
        if not m:
            continue
        with open(p) as f:
            for row in csv.DictReader(f):
                try:
                    got.setdefault(m.group(1), {}).setdefault(int(m.group(2)), []).append(
                        (row["stamp"], float(row["avg_fps"])))
                except (KeyError, ValueError):
                    pass
    return {c: {mo: [v for _, v in sorted(x)] for mo, x in d.items()} for c, d in got.items()}


def targets_for(spec, meas, runs=None, titles=None):
    """the arms a calibration is fitted to. meas: {title: {2: (rate, se), 3: (rate, se)}}; spec:
      None           as measured;
      "+se" / "-se"  every arm moved by one standard error (+: less cost);
      "gpu"          P1's slower frames absorbed direct mode's MakeRoom waits (gpu_absorbed; titles);
      "cell:<title>:<mode>:+" / ":-"      one arm moved by one standard error;
      "cell:<title>:<mode>:last<N>"       one arm from its LAST N runs in time order (runs: the
                                          traced cell's {0: [...], mode: [...]}, from read_runs)"""
    if spec is None:
        return meas
    if spec in ("+se", "-se"):
        sg = 1.0 if spec == "+se" else -1.0
        return {k: {mo: (x[mo][0] + sg * x[mo][1], x[mo][1]) for mo in (2, 3)} for k, x in meas.items()}
    if spec == "gpu":
        return {k: {mo: (gpu_absorbed(titles[k], x[mo][0]), x[mo][1]) for mo in (2, 3)} for k, x in meas.items()}
    if spec.startswith("cell:"):
        _, ck, cm, cs = spec.split(":")
        cm = int(cm)
        if cs in ("+", "-"):
            sg = 1.0 if cs == "+" else -1.0
            return {k: {mo: (x[mo][0] + (sg * x[mo][1] if (k == ck and mo == cm) else 0.0), x[mo][1])
                        for mo in (2, 3)} for k, x in meas.items()}
        mm = re.fullmatch(r"last(\d+)", cs)
        if mm:
            n = int(mm.group(1))
            r = runs[ck]
            if len(r[cm]) < n or n < 2:
                raise ValueError(f"{spec}: {ck} mode {cm} has {len(r[cm])} runs")
            moved = rate_of(r[0], r[cm][-n:])
            return {k: {mo: (moved if (k == ck and mo == cm) else x[mo]) for mo in (2, 3)} for k, x in meas.items()}
    raise ValueError(f"unknown targets {spec!r}")


def verify_traces(folder):
    """{file: "OK" | "MISMATCH" | "MISSING"} against the folder's MD5SUMS (absent: {})"""
    folder = Path(folder)
    sums = folder / "MD5SUMS"
    if not sums.exists():
        return {}
    out = {}
    for line in sums.read_text().splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        want, name = parts[0], parts[1].lstrip("*")
        p = folder / name
        out[name] = "MISSING" if not p.exists() else ("OK" if md5_file(p) == want else "MISMATCH")
    return out


# ---- the FIFO wraps -----------------------------------------------------------------------------
def wrap_sessions(ss, trace, rows, step=64):
    """{frame: {session start times whose room check wraps the FIFO}} and per-segment info.
    The a23e3d1 trace counts a frame's wraps (row "wraps") but not when they came. A lap holds the
    header's fifo_bytes, and the rows' fifo_bytes are the bytes that went into the FIFO (the jumps
    included), so the wraps fall where the cumulative bytes cross phi + k * F: phi is the middle of
    the longest run of phases (`step`-byte grid) that gives every frame its counted wraps, and each
    wrap goes to the room check of the first packet past that point [I]."""
    F = int(trace.h["fifo_bytes"])
    out, info = {}, []
    if not rows or F <= 0:
        return out, info
    segs, cur = [], [rows[0]]
    for r in rows[1:]:
        if r["frame"] == cur[-1]["frame"] + 1:
            cur.append(r)
        else:
            segs.append(cur)
            cur = [r]
    segs.append(cur)
    for seg in segs:
        X = [0]
        for r in seg:
            X.append(X[-1] + r["fifo_bytes"])
        W = [r["wraps"] for r in seg]
        if not sum(W):
            info.append({"frames": len(seg), "wraps": 0, "placed": 0})
            continue
        ok = []
        for phi in range(0, F, step):
            good = True
            for i in range(len(seg)):
                if (X[i + 1] - phi) // F - (X[i] - phi) // F != W[i]:
                    good = False
                    break
            ok.append(good)
        runs, start = [], None
        for i, g in enumerate(ok + [False]):
            if g and start is None:
                start = i
            elif not g and start is not None:
                runs.append((start, i - 1))
                start = None
        if ok and ok[0] and ok[-1] and len(runs) > 1:   # the run that wraps around phi = 0
            a0, b0 = runs.pop(0)
            a1, b1 = runs.pop(-1)
            runs.append((a1, b0 + len(ok)))
        mism = 0
        if runs:
            a, b = max(runs, key=lambda x: x[1] - x[0])
            phi = ((a + b) // 2 % len(ok)) * step
            width = (b - a + 1) * step
        else:                                           # no phase fits every frame: the closest one
            best = None
            for k in range(len(ok)):
                p = k * step
                m = sum(abs((X[i + 1] - p) // F - (X[i] - p) // F - W[i]) for i in range(len(seg)))
                if best is None or m < best[0]:
                    best = (m, p)
            mism, phi = best
            width = 0
        placed = 0
        for i, r in enumerate(seg):
            k = -((phi - X[i]) // F)                    # the first k with phi + k * F >= X[i]
            offs = []
            while phi + k * F < X[i + 1]:
                offs.append(phi + k * F - X[i])
                k += 1
            if not offs:
                continue
            sess = sorted((r["t0"] + t, a) for t, dur, a, inf in trace.records(r) if ss.rtype(inf) == ss.T_SESSION)
            c, j, got = 0, 0, set()
            for ts, B in sess:
                while j < len(offs) and c + B > offs[j]:
                    got.add(ts)
                    j += 1
                c += B
            if got:
                out[r["frame"]] = got
                placed += len(got)
        info.append({"frames": len(seg), "wraps": sum(W), "placed": placed, "phase": phi,
                     "phase_window_bytes": width, "mismatched_frames": mism})
    return out, info


# ---- the costs ----------------------------------------------------------------------------------
class Costs:
    """Cycles at the trace's TSC. MEASURED (ringcost): miss_cpb, copy_mbps, and room_cycles - its
    stand-in for a site check (RDTSC + arithmetic), used for P1's room hook, which is not timed.
    FITTED: cb, f0 (or qf, or copy_cycles). ASSUMED: copy_cycles (the copy call's own cost)."""
    KEYS = ("miss_cpb", "copy_mbps", "room_cycles", "cb", "f0", "qf", "copy_cycles", "fence_limit")

    def __init__(self, miss_cpb=0.0195, copy_mbps=3746.4, room_cycles=34.9, cb=0.0, f0=0.0, qf=math.inf,
                 copy_cycles=0.0, fence_limit=FENCE_LIMIT):
        self.miss_cpb = float(miss_cpb)
        self.copy_mbps = float(copy_mbps)
        self.room_cycles = float(room_cycles)
        self.cb = float(cb)
        self.f0 = float(f0)
        self.qf = float(qf)
        self.copy_cycles = float(copy_cycles)
        self.fence_limit = int(fence_limit)

    def copy(self, **kw):
        c = Costs(**{k: getattr(self, k) for k in self.KEYS})
        for k, v in kw.items():
            if k not in self.KEYS:
                raise AttributeError(k)
            setattr(c, k, int(v) if k == "fence_limit" else float(v))
        return c

    def fence_costs(self):
        return self.f0 > 0 or math.isfinite(self.qf)

    def as_dict(self):
        return {k: (None if isinstance(getattr(self, k), float) and math.isinf(getattr(self, k))
                    else getattr(self, k)) for k in self.KEYS}


POLICIES = ("p2", "m2", "m3", "m3nf")


def model2(ss, trace, rows, P, intr, S, K, policy="p2", sites=None, removed="measured", today=None, wraps=None,
           slice_fence=False, pkt_bound=False):
    """Per-frame replay. ss: P0's module; P: ss.Params (R, L, the copy rate C); S: ss.ShadowParams
    (the cap, the trickle's lead and slice, lines, misses, the site check, the lock and drain
    switches); K: Costs; policy:
      "p2"  the design's P2 (P3 with `sites`), P0's model_shadow: a trickle at every site, the cap
            copying down to cap - policy_lead. With K's new terms at 0 (cb, f0, copy_cycles 0; qf
            inf) and wraps None it IS ss.model_shadow, frame for frame;
      "m2"  P1's mode 2: no trickle (a site costs S.site, P1's room hook), the cap copies everything
            pending (keep 0), sync points drain and fence;
      "m3"  P1's mode 3: m2 plus a drain and a fence at every packet end;
      "m3nf" mode 3 without the per-packet fence (not built): a drain at every packet end, the fence
            left to the next sync point.
    pkt_bound: every trickle copy ends on a packet boundary (rounded DOWN to the last packet end it
    reaches) and every cap copy too (rounded UP to the next one), as sec. 5.3 requires of P2; P1's
    copies and every drain copy whole packets already.
    removed: "measured" (P0's: a session's removed stall is its measured dur - I(B) - delta) or
    "model" (TODAY's modelled stall of that session; `today` = ss.model_today for these rows).
    wraps: {frame: {session start times}} from wrap_sessions, or None (P0: no wraps). The shadow
    timeline is the measured one shifted by `off`, carried across consecutive frames, as P0's."""
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}")
    a, c, delta = ss._intr(intr)
    trickle = policy == "p2"
    every_end = policy in ("m3", "m3nf")
    end_fence = policy == "m3"
    fence_bytes = (K.fence_limit - 1) * 4.0
    priced = K.fence_costs()
    sm_by_frame = {}
    if removed == "model":
        if today is None:
            raise ValueError("removed='model' needs today (ss.model_today)")
        sm_by_frame = {t["frame"]: [sm for sx, sm in t["per_session"]] for t in today}
    elif removed != "measured":
        raise ValueError(f"unknown removed {removed!r}")
    out = []
    st = None
    prev_frame = None
    keys = ("stall", "copy", "book", "removed", "miss", "cbcost", "read_wait", "mr_extra", "mr_hidden",
            "trickled", "icd", "forced", "drained", "through", "packet", "wrapped", "mr_drained",
            "unlock_drained", "sites", "icd_sites", "read_waits", "forced_n", "through_n", "packet_n",
            "wrap_n", "trickle_stall", "icd_stall", "wrap_stall", "fences", "fence", "fence_wait",
            "copies", "ovh")
    for row in rows:
        if prev_frame is None or row["frame"] != prev_frame + 1:
            st = {"Q": 0.0, "tq": float(row["t0"]), "off": 0.0, "pending": 0.0, "lock": 0, "zero": 0,
                  "unfenced": False, "since": 0.0, "pk": []}       # pk: the pending packets' sizes (pkt_bound)
        prev_frame = row["frame"]
        off0 = st["off"]
        acc = dict.fromkeys(keys, 0.0)
        sessions = 0
        peak = 0.0
        sms = sm_by_frame.get(row["frame"], ())
        smi = 0
        wset = wraps.get(row["frame"], ()) if wraps else ()

        def decay(t_meas):
            tb = t_meas + st["off"]
            if tb > st["tq"]:
                st["Q"] = max(0.0, st["Q"] - P.R * (tb - st["tq"]))
                st["tq"] = tb

        def run_for(cyc, key):
            """CPU time the bus runs through"""
            if cyc > 0:
                st["off"] += cyc
                acc[key] += cyc
                st["Q"] = max(0.0, st["Q"] - P.R * cyc)
                st["tq"] += cyc

        def fence(count_only=False):
            """h5sfFence: f0 cycles, or until the bus is down to qf bytes, whichever is later"""
            acc["fences"] += 1
            st["unfenced"] = False
            st["since"] = 0.0
            if count_only or not priced:
                return
            w = (st["Q"] - K.qf) / P.R if st["Q"] > K.qf else 0.0
            acc["fence_wait"] += max(0.0, w - K.f0)
            run_for(max(K.f0, w), "fence")

        def push(n, key):
            """h5sfCopy: the call, the copy (P0's _push), a fence after every fenceLimit - 1 dwords"""
            if K.copy_cycles > 0:
                run_for(K.copy_cycles, "ovh")
            t, w, st["Q"] = ss._push(st["Q"], n, P)
            acc["stall"] += w
            if key == "trickled":
                acc["trickle_stall"] += w
            elif key == "icd":
                acc["icd_stall"] += w
            elif key == "wrapped":
                acc["wrap_stall"] += w
            acc["copy"] += t - w
            acc[key] += n
            acc["copies"] += 1
            st["pending"] -= n
            if pkt_bound:                                  # whole packets only, oldest first
                left = n
                while st["pk"] and st["pk"][0] <= left + 1e-6:
                    left -= st["pk"].pop(0)
                if left > 1e-6:
                    raise AssertionError(f"pkt_bound: a copy of {n} B ends inside a packet")
            st["off"] += t
            st["tq"] += t
            st["unfenced"] = True
            st["since"] += n
            if st["since"] >= fence_bytes:
                fence()

        def drain_all(key, fenced=True):
            """h5sfDrainAll: everything pending, then a fence when a card store came since the last one"""
            if st["pending"] > 0:
                push(st["pending"], key)
            if fenced and st["unfenced"]:
                fence()

        def whole(n, up):
            """n bytes from the oldest pending, moved to a packet end: down to the last one at or before
            n (a trickle) or up to the first one at or past n (the cap)"""
            c = 0.0
            for b in st["pk"]:
                if up:
                    c += b
                    if c >= n - 1e-6:
                        return c
                else:
                    if c + b > n + 1e-6:
                        return c
                    c += b
            return c

        def site(key):
            st["off"] += S.site                            # P0's convention: the bus pauses for a check
            st["tq"] += S.site
            acc["book"] += S.site
            if not trickle:
                return
            n = min(S.slice, st["pending"], max(0.0, S.policy_lead - st["Q"]))
            if S.line > 0:
                n = math.floor(n / S.line) * S.line
            if pkt_bound:
                n = whole(n, False)
            if n > 0:
                push(n, key)
                if slice_fence:                            # against sec. 3.3: a fence after every slice
                    fence()

        ex = row["frame"] in sites if sites else False
        for it in ss._items_shadow(trace, row, S, sites.get(row["frame"], ()) if ex else ()):
            k = it[0]
            if k == "s":
                _, s, d, B, noend = it
                decay(s)
                sessions += 1
                if s in wset:                              # _grShadowWrap: the lap's tail first
                    acc["wrap_n"] += 1
                    if st["pending"] > 0:
                        push(st["pending"], "wrapped")
                    fence(count_only=True)                 # fence, jump, fence: direct mode's own [I]
                    fence(count_only=True)
                acc["sites"] += 1
                site("trickled")
                if st["pending"] > S.cap:                  # the cap at the room check
                    n = st["pending"] if not trickle else st["pending"] - max(0.0, S.cap - S.policy_lead)
                    if pkt_bound:
                        n = whole(n, True)
                    acc["forced_n"] += 1
                    push(n, "forced")
                I = a + c * B
                if not noend:
                    if removed == "model":
                        gone = sms[smi] if smi < len(sms) else d - I - delta
                        smi += 1
                    else:
                        gone = d - I - delta
                    acc["removed"] += gone
                    st["off"] -= gone
                extra = B * S.miss_cpb + S.session         # the packet goes into the mirror (P0)
                acc["miss"] += extra
                st["off"] += extra
                if K.cb > 0:
                    st["off"] += B * K.cb
                    acc["cbcost"] += B * K.cb
                st["pending"] += B
                if pkt_bound:
                    st["pk"].append(float(B))
                peak = max(peak, st["pending"])
                if every_end or (S.lock_wt and st["lock"] > 0 and st["zero"] == 0):
                    decay(s + (d if not noend else I + delta))   # the packet's end
                    if every_end:
                        acc["packet_n"] += 1
                        drain_all("packet", end_fence)
                    elif st["pending"] > 0:                # the lock window's write-through (sec. 4.2)
                        acc["through_n"] += 1
                        drain_all("through")
            elif k == "i":
                decay(it[1])
                acc["icd_sites"] += 1
                site("icd")
            elif k in ("es", "ee"):
                decay(it[1])
                if st["pending"] > 0 or st["unfenced"]:
                    drain_all("unlock_drained" if it[2] == ss.T_LFBUNLOCK else "drained")
            elif k == "mw":
                if S.mr_drain and (st["pending"] > 0 or st["unfenced"]):
                    decay(it[1])                           # D_ROOM: before the poll, inside the wait
                    n = st["pending"]
                    t, Q1 = 0.0, st["Q"]
                    if n > 0:
                        t, w, Q1 = ss._push(Q1, n, P)
                        t += K.copy_cycles
                        acc["ovh"] += K.copy_cycles
                        acc["copies"] += 1
                        Q1 = max(0.0, Q1 - P.R * K.copy_cycles)
                    acc["fences"] += 1
                    if priced:
                        fw = (Q1 - K.qf) / P.R if Q1 > K.qf else 0.0
                        ft = max(K.f0, fw)
                        t += ft
                        acc["fence"] += ft
                        Q1 = max(0.0, Q1 - P.R * ft)
                    st["Q"] = Q1
                    extra = max(0.0, t - it[2])            # the copy runs inside the measured wait
                    acc["mr_extra"] += extra
                    acc["mr_hidden"] += t - extra
                    acc["mr_drained"] += n
                    st["pending"] = 0.0
                    st["pk"] = []
                    st["off"] += extra
                    st["tq"] += t
                    st["unfenced"] = False
                    st["since"] = 0.0
            elif k == "r":
                if S.read_wait:
                    decay(it[1])
                    tb = it[1] + st["off"]
                    w = st["tq"] + st["Q"] / P.R - tb
                    if w > 0:
                        acc["read_wait"] += w
                        acc["read_waits"] += 1
                        st["off"] += w
                        st["Q"] = 0.0
                        st["tq"] = tb + w
            elif k in ("ls", "us", "rs"):
                st["zero"] += 1
            elif k == "lk":
                st["zero"] = max(0, st["zero"] - 1)
                st["lock"] += 1
            elif k == "ue":
                st["zero"] = max(0, st["zero"] - 1)
                st["lock"] = max(0, st["lock"] - 1)
            elif k == "re":
                st["zero"] = max(0, st["zero"] - 1)
        frame_b = row["cycles"] + (st["off"] - off0)
        r = {"frame": row["frame"], "cycles": row["cycles"], "frame_b": frame_b, "sessions": sessions,
             "pending_end": st["pending"], "pending_peak": peak, "lock_end": st["lock"]}
        for kk in keys:
            r[kk] = acc[kk]
        r["stall_b"], r["copy_b"], r["book_b"] = acc["stall"], acc["copy"], acc["book"]
        out.append(r)
    return out


# ---- one title: the trace, its TODAY fit, its self-check ------------------------------------------
class Title:
    """trace: an ss.Trace already in memory (a synthetic one in the tests) instead of a file"""

    def __init__(self, ss, key, path, bus_mbps=230.0, lead=940.0, tol=0.25, trace=None):
        self.key = key
        self.path = Path(path) if path is not None else None
        self.trace = trace if trace is not None else ss.Trace.load(str(path))
        self.hz = self.trace.h["tsc_hz"]
        self.bus_mbps, self.lead = float(bus_mbps), float(lead)
        P = ss.Params(self.hz, bus_mbps, lead)
        self.rows = [r for r in self.trace.rows if ss.usable(self.trace, r) is None]
        summ, today, _ = ss.analyse(self.trace, P, [], tol, False, None)
        self.summ = summ
        self.error = summ.get("error")
        if self.error:
            return
        i = summ["intrinsic"]
        self.intr = (i["a_cycles"], i["c_cycles_per_byte"], i["delta_cycles"])
        self.today = ss.model_today(self.trace, self.rows, P, self.intr)
        self.verdict = summ["selfcheck"]["verdict"]
        self.n = len(self.rows)
        self.raw = float(sum(r["cycles"] for r in self.rows))
        # FIFOSTAT's own hook (its header's hook_cycles a room check) is not in P1's builds: the
        # rates are against the frame without it [V: header; I: that it adds, not overlaps]
        self.hooks = float(self.trace.h["hook_cycles"]) * sum(r["sessions"] + r["empty"] for r in self.rows)
        self.meas = self.raw - self.hooks
        self.bytes = sum(r["bytes"] for r in self.rows) / self.n
        self.sessions = sum(r["sessions"] for r in self.rows) / self.n
        self.mr_wait = sum(r["mr_wait_cycles"] for r in self.rows) / self.n
        self.exe = self.trace.h["exe"].strip()
        self.wraps, self.wrap_info = wrap_sessions(ss, self.trace, self.rows)

    def P(self, ss, K):
        return ss.Params(self.hz, self.bus_mbps, self.lead, 0, K.copy_mbps, 0, 0)

    def ms(self, cyc):
        return cyc * 1000.0 / self.hz


def shadow_params(ss, K, miss, policy):
    """P1's modes: the cap 16384, keep 0, no trickle, the room hook at room_cycles. P2/P3: P0's
    policy (cap 16384 down to cap - 896, slice 896, lines 64) with a site check at room_cycles"""
    if policy in ("m2", "m3", "m3nf"):
        return ss.ShadowParams(cap=P1_CAP, policy_lead=P1_CAP, slice_bytes=0.0, line=ss.LINE_BYTES,
                               miss_cpb=miss, site_cycles=K.room_cycles, session_cycles=0.0)
    return ss.ShadowParams(cap=ss.CAP_BYTES, policy_lead=ss.POLICY_LEAD, slice_bytes=ss.SLICE_BYTES,
                           line=ss.LINE_BYTES, miss_cpb=miss, site_cycles=K.room_cycles, session_cycles=0.0)


def run(ss, T, K, policy, sites=None, removed="measured", miss=None, wraps=True, slice_fence=False,
        pkt_bound=False):
    """frame-rate change % (meas / pred - 1, FIFOSTAT's hook taken out of both), the same with it
    left in (P0's convention), the frame change in ms, and the per-frame totals"""
    S = shadow_params(ss, K, K.miss_cpb if miss is None else miss, policy)
    fr = model2(ss, T.trace, T.rows, T.P(ss, K), T.intr, S, K, policy, sites, removed,
                T.today if removed == "model" else None, T.wraps if wraps else None, slice_fence, pkt_bound)
    fb = sum(f["frame_b"] for f in fr)
    tot = {k: sum(f[k] for f in fr) / T.n for k in fr[0] if k not in ("frame", "cycles", "frame_b")}
    return {"rate_pct": 100.0 * (T.meas / (fb - T.hooks) - 1.0), "rate_p0conv_pct": 100.0 * (T.raw / fb - 1.0),
            "frame_ms": T.ms((fb - T.hooks) / T.n), "meas_ms": T.ms(T.meas / T.n),
            "delta_ms": T.ms((fb - T.raw) / T.n), "per_frame": tot}


# ---- calibration --------------------------------------------------------------------------------
def solve(fn, target, lo, hi, tol=0.002, it=40):
    """x in [lo, hi] with fn(x) = target, fn monotone. Returns (x, fn(x), how)."""
    flo, fhi = fn(lo), fn(hi)
    if (flo - target) * (fhi - target) > 0:
        return (lo, flo, "NO ROOT: at the low end") if abs(flo - target) < abs(fhi - target) \
            else (hi, fhi, "NO ROOT: at the high end")
    x0, y0, x1, y1 = lo, flo, hi, fhi
    side = 0
    for _ in range(it):
        x = x1 - (y1 - target) * (x1 - x0) / (y1 - y0) if y1 != y0 else 0.5 * (x0 + x1)
        if not min(x0, x1) < x < max(x0, x1):
            x = 0.5 * (x0 + x1)
        fx = fn(x)
        if abs(fx - target) < tol:
            return x, fx, "solved"
        if (fx - target) * (y1 - target) < 0:
            x0, y0 = x1, y1
            side = 0
        else:
            if side == -1:                     # Illinois: keep a stale end from stalling the secant
                y0 = target + 0.5 * (y0 - target)
            side = -1
        x1, y1 = x, fx
    return x1, y1, "iterations"


FIT_RANGE = {"cb": (0.0, 8.0), "f0": (0.0, 4000.0), "qf": (0.0, 940.0), "copy_cycles": (0.0, 4000.0)}


def joint_call_bound(call_alone):
    """the joint split's copy-call range from each title's call-alone fit {title: (call, rate, how)} -
    mode 3's per-packet cost all in the copy call, fences free: 0 to the SMALLEST of them. Past it,
    that title's fences would have to cost less than nothing. Derived per run, so a calibration
    under other assumptions (B: TODAY's modelled stall) gets its own range"""
    return 0.0, min(v[0] for v in call_alone.values())


def calibrate(ss, titles, meas, K0, m3_param="f0", removed="measured", rounds=2, wraps=True, log=None):
    """Fit cb on mode 2 and m3_param (f0, qf, copy_cycles, or joint: copy_cycles and qf) on mode 3:
    each title alone, then the titles' mean, twice round. meas: {title: {2: (rate, se), 3: (rate,
    se)}}. Returns the last round's per-title solutions, the calibrated Costs, every cell predicted
    vs measured with the shared values, each title's cells predicted from the OTHER title's values
    (leave one out), and `problems`: every last-round solve that did not converge (NO ROOT, or the
    iteration limit). judge() fails a calibration that has one."""
    K = K0.copy()
    if m3_param in ("qf", "copy_cycles", "joint"):
        K = K.copy(f0=0.0)
    per, extra = {}, {}
    for rnd in range(rounds):
        cbs = {}
        for key, T in titles.items():
            cbs[key] = solve(lambda v: run(ss, T, K.copy(cb=v), "m2", removed=removed, wraps=wraps)["rate_pct"],
                             meas[key][2][0], *FIT_RANGE["cb"])
        K = K.copy(cb=sum(v[0] for v in cbs.values()) / len(cbs))
        if m3_param == "joint":
            # mode 3's per-packet cost split into a fixed part charged to the copy CALL (so P2's trickle
            # pays it too) and a fence that waits for the bus to drain to qf: the one split for which
            # both titles' qf agree. Two cells, two values: exact when a root exists in the range
            keys = list(titles)
            alone = {}
            for key in keys:
                alone[key] = solve(lambda v: run(ss, titles[key], K.copy(copy_cycles=v, qf=math.inf), "m3",
                                                 removed=removed, wraps=wraps)["rate_pct"],
                                   meas[key][3][0], *FIT_RANGE["copy_cycles"])
            jr = joint_call_bound(alone)
            memo = {}

            def qf_at(key, cc):
                return solve(lambda v: run(ss, titles[key], K.copy(copy_cycles=cc, qf=v), "m3", removed=removed,
                                           wraps=wraps)["rate_pct"], meas[key][3][0], *FIT_RANGE["qf"])

            def gap_at(cc):
                memo[cc] = {k: qf_at(k, cc) for k in keys}
                return memo[cc][keys[0]][0] - memo[cc][keys[1]][0]

            cc, gv, how = solve(gap_at, 0.0, *jr, tol=0.5)
            r = memo[cc] if cc in memo else {k: qf_at(k, cc) for k in keys}
            K = K.copy(copy_cycles=cc, qf=sum(v[0] for v in r.values()) / len(r))
            per = {"cb": cbs, "qf": r, "copy_cycles": {k: (cc, gv, how) for k in keys}}
            extra = {"joint_call_range": list(jr),
                     "call_alone": {k: {"value": v[0], "rate_pct": v[1], "how": v[2]} for k, v in alone.items()}}
            if log:
                log(f"    round {rnd + 1}: cb {K.cb:.3f} c/B ({', '.join(f'{k} {v[0]:.3f}' for k, v in cbs.items())}); "
                    f"the call alone {', '.join(f'{k} {v[0]:.1f}' for k, v in alone.items())} cycles, so the split's "
                    f"range is {jr[0]:.0f}-{jr[1]:.1f}; copy call {cc:.1f} cycles ({how}: the titles' qf differ by "
                    f"{gv:+.2f} B); qf {K.qf:.1f} ({', '.join(f'{k} {v[0]:.1f}' for k, v in r.items())})")
            continue
        m3s = {}
        for key, T in titles.items():
            m3s[key] = solve(lambda v: run(ss, T, K.copy(**{m3_param: v}), "m3", removed=removed,
                                           wraps=wraps)["rate_pct"], meas[key][3][0], *FIT_RANGE[m3_param])
        K = K.copy(**{m3_param: sum(v[0] for v in m3s.values()) / len(m3s)})
        per = {"cb": cbs, m3_param: m3s}
        if log:
            log(f"    round {rnd + 1}: cb {K.cb:.3f} c/B ({', '.join(f'{k} {v[0]:.3f}' for k, v in cbs.items())}); "
                f"{m3_param} {getattr(K, m3_param):.1f} ({', '.join(f'{k} {v[0]:.1f}' for k, v in m3s.items())})")
    problems = []
    for p_, d in per.items():
        for k, v in d.items():
            if v[2] != "solved":
                problems.append(f"{p_} {k}: {v[2]}")
    cells = {}
    for key, T in titles.items():
        for mode in (2, 3):
            r = run(ss, T, K, f"m{mode}", removed=removed, wraps=wraps)
            cells[f"{key} m{mode}"] = {"pred_pct": r["rate_pct"], "meas_pct": meas[key][mode][0],
                                       "meas_se_pct": meas[key][mode][1], "err_pp": r["rate_pct"] - meas[key][mode][0],
                                       "delta_ms": r["delta_ms"], "per_frame": r["per_frame"]}
    loo = {}
    if len(titles) == 2 and m3_param != "joint":
        keys = list(titles)
        for i, key in enumerate(keys):
            other = keys[1 - i]
            Ko = K.copy(cb=per["cb"][other][0], **{m3_param: per[m3_param][other][0]})
            for mode in (2, 3):
                r = run(ss, titles[key], Ko, f"m{mode}", removed=removed, wraps=wraps)
                loo[f"{key} m{mode}"] = {"pred_pct": r["rate_pct"], "meas_pct": meas[key][mode][0],
                                         "err_pp": r["rate_pct"] - meas[key][mode][0],
                                         "from": f"{other}'s cb {per['cb'][other][0]:.3f} c/B, "
                                                 f"{m3_param} {per[m3_param][other][0]:.1f}"}
    out = {"costs": K, "m3_param": m3_param, "removed": removed, "wraps": wraps,
           "per_title": {p_: {k: {"value": v[0], "rate_pct": v[1], "how": v[2]} for k, v in d.items()}
                         for p_, d in per.items()},
           "cells": cells, "loo": loo, "problems": problems}
    out.update(extra)
    return out


def judge(cal, tol=TOL_PP):
    """WITHIN tolerance: every cell within tol of the calibration's own targets AND every solve
    converged - a NO ROOT leaves a value at the end of its range, and the cells it then reproduces
    say nothing about the term it was meant to fit"""
    worst = max(abs(e["err_pp"]) for e in cal["cells"].values())
    cal["worst_err_pp"] = worst
    cal["solves_ok"] = not cal["problems"]
    cal["within_tol"] = worst <= tol and cal["solves_ok"]
    why = []
    if worst > tol:
        why.append(f"worst cell {worst:.2f} pp")
    why += cal["problems"]
    cal["outside_why"] = "; ".join(why)
    return cal


def gpu_absorbed(T, rate_pct):
    """P1's rate as a CPU-side cost if direct mode's MakeRoom waits (T.mr_wait a frame) were all
    absorbed by P1's slower frames: the frame change grows by them [I]"""
    frame = T.meas / T.n
    d = frame * (100.0 / (100.0 + rate_pct) - 1.0) + T.mr_wait
    return 100.0 * (frame / (frame + d) - 1.0)


# ---- predictions --------------------------------------------------------------------------------
def placements(ss, T, frac):
    """{name: (sites, info)} for P3: sparse, spread 2/4/8 us, marks when the trace has them"""
    P = ss.Params(T.hz, T.bus_mbps, T.lead)
    out = {}
    if frac is not None and frac > 0:
        for pl in ["sparse"] + [f"spread:{u:g}" for u in ss.SPREAD_US]:
            sites, inf = ss.placement_sites(T.trace, T.rows, P, pl, frac)
            out[ss.placement_label(pl)] = (sites, inf)
    m, inf = ss.placement_sites(T.trace, T.rows, P, "marks", frac or 0.0)
    if m is not None:
        out["marks"] = (m, inf)
    return out


def icd_frac(ss, T):
    f, src = ss.icd_share(T.exe)
    if f is None and T.exe.lower() == "quake3.exe":
        return 0.163, ("candidate: retrogl.dll's 16.3 % of the samples (perf_1216 prof_q3_c, x32, older "
                       "builds), as P0 used it - not the design's number [I]")
    return f, src


def predict(ss, T, K, kind, plc, removed="measured", miss_plain=2.6394, wraps=True):
    miss = K.miss_cpb if kind == "aliased" else miss_plain
    res = {"P2": run(ss, T, K, "p2", None, removed, miss, wraps)}
    for name, (sites, inf) in plc.items():
        res[name] = run(ss, T, K, "p2", sites, removed, miss, wraps)
    return res


# ---- the run ------------------------------------------------------------------------------------
def V(vid, why, m3="qf", chg=None, removed="measured", wraps=True, targets=None, bus=None, family=None, tset=""):
    return {"id": vid, "why": why, "m3": m3, "chg": chg or {}, "removed": removed, "wraps": wraps,
            "targets": targets, "bus": bus, "family": family or vid, "tset": tset}


# Where mode 3's per-packet cost lives, under the two readings of the stall a shadow mode removes. P1
# cannot tell the four places apart: mode 3 copies once and fences once per packet (2,871 copy calls
# and 2,872 fences a RtCW frame in the replay). The central calibration A charges it to a fence that
# waits on the bus, with the measured stall removed and the copy call at ringcost's 34.9 cycles. That
# choice is [I] physics (a locked instruction waits on the bus; h5sfCopy has none, and ringcost's
# copy loop costs about 8-12 cycles a call), NOT the best fit: A-joint and a 150-250-cycle call fit
# the four cells closer (README).
FAMILIES = (
    ("A", "qf", "measured", {}, "CENTRAL: cb from mode 2; a fence waits for the bus to drain to qf bytes, from "
                                "mode 3; a copy call costs 34.9 cycles (ASSUMED: ringcost's site-check stand-in); "
                                "P0's removed stall (the measured one); wraps placed"),
    ("A-f0", "f0", "measured", {}, "a fence costs a FIXED f0 cycles, from mode 3, instead of waiting on the bus"),
    ("A-call", "copy_cycles", "measured", {"copy_cycles": 0.0},
     "mode 3's per-packet cost is ALL the copy call (fences free), so P2's trickle pays it at every copy"),
    ("A-joint", "joint", "measured", {}, "mode 3's per-packet cost split so both titles agree: a copy call (P2's "
                                         "trickle pays it) plus a fence that waits on the bus; both FITTED"),
    ("B", "qf", "model", {}, "A, with TODAY's MODELLED stall removed instead of the measured one"),
    ("B-f0", "f0", "model", {}, "A-f0, with TODAY's modelled stall removed"),
    ("B-call", "copy_cycles", "model", {"copy_cycles": 0.0}, "A-call, with TODAY's modelled stall removed"),
    ("B-joint", "joint", "model", {}, "A-joint, with TODAY's modelled stall removed"),
)
# RtCW's mode 3 is the loosest of the four arms (5 runs, +-0.88 pp), and its runs rise in time order
TARGET_SETS = (
    ("", None, ""),
    ("-rt3+", "cell:rt:3:+", "RtCW's mode 3 at its mean + 1 standard error (less cost)"),
    ("-rt3-", "cell:rt:3:-", "RtCW's mode 3 at its mean - 1 standard error (more cost)"),
    ("-last3", "cell:rt:3:last3", "RtCW's mode 3 from its last three runs (the five rise in time order)"),
)
VARIANTS = tuple(V(f + suf, why + (f"; {tw}" if tw else ""), m3, chg, removed, targets=tg, family=f, tset=suf)
                 for f, m3, removed, chg, why in FAMILIES for suf, tg, tw in TARGET_SETS) + (
    V("A-call150", "a copy call costs 150 cycles (ASSUMED: 3-5 times h5sfCopy's own instructions), the rest "
                   "of mode 3's per-packet cost is the fence", chg={"copy_cycles": 150.0}),
    V("A-fsb", f"a copy into write-combined memory runs at the bus's {FSB_MBPS:.0f} MB/s, not 3746 (cached "
               "to cached, the one rate ringcost measured)", chg={"copy_mbps": FSB_MBPS}),
    V("A-room0", "P1's room hook and P2's site check cost nothing (the 34.9 is ringcost's stand-in, not "
                 "P1's code)", chg={"room_cycles": 0.0}),
    V("A-nowrap", "no wrap drains (P0's model)", wraps=False),
    V("A-gpu", "P1's slower frames absorbed all of direct mode's MakeRoom waits, so P1's CPU-side cost is "
               "larger by them", targets="gpu"),
    # the bus: R and L trade off along a ridge that TODAY's self-check allows on both traces (+-5 % on R
    # alone fails it: README); these are the ridge's ends that still pass on both
    V("A-busLo", "a slower bus with a longer lead: 226.5 MB/s, 1034 B (TODAY re-modelled, PASS on both traces)",
      bus=(226.5, 1034.0)),
    V("A-busHi", "a faster bus with a shorter lead: 233.5 MB/s, 893 B (TODAY re-modelled, PASS on both traces)",
      bus=(233.5, 893.0)),
    V("A+se", "central, fitted to the measured arms + 1 standard error (less cost)", targets="+se"),
    V("A-se", "central, fitted to the measured arms - 1 standard error (more cost)", targets="-se"),
)
CENTRAL = "A"
MAIN_VARIANTS = ("A", "A-f0", "A-call", "A-call150", "A-joint", "B", "B-f0", "B-call", "B-joint")  # TSE and UT too


def decide(rates, info, central=CENTRAL, go_pct=GO_PCT, arm="sparse"):
    """sec. 7.4's rule on the central calibration, and how far the other calibrations agree with it.
    rates: {calibration: {"sparse": %, "P2": %, "plain": %, "sparse_pkt": %, "P2_pkt": %, "gonogo":
    [decision, why]}} for RtCW (the aliased mirror unless "plain"; _pkt: the copies end on packet
    boundaries, sec. 5.3); info: {calibration: {"within_tol": bool, "copy_cycles": cycles, "removed":
    "measured"|"model"}}; arm: the rate the line is drawn on ("sparse" or "sparse_pkt"). The decision
    is ROBUST only when every calibration WITHIN the tolerance is on the central one's side of the
    line. The copy calls on either side are reported for each reading of the removed stall, because
    the copy call is what P1 cannot see (README)."""
    sp = {v: r[arm] for v, r in rates.items()}
    wt = sorted(v for v in rates if info[v]["within_tol"])
    go = {v: sp[v] >= go_pct for v in rates}
    other = [v for v in wt if go[v] != go[central]]
    split = {}
    for rem in sorted({info[v]["removed"] for v in rates}):
        cg = [info[v]["copy_cycles"] for v in wt if go[v] and info[v]["removed"] == rem]
        cn = [info[v]["copy_cycles"] for v in wt if not go[v] and info[v]["removed"] == rem]
        split[rem] = {"go_max_cycles": max(cg) if cg else None, "nogo_min_cycles": min(cn) if cn else None}
    p2 = "P2_pkt" if arm.endswith("_pkt") else "P2"
    return {"arm": arm, "decision": rates[central]["gonogo"][0] if arm == "sparse" else
            ("GO" if sp[central] >= go_pct else "NO-GO"),
            "why": rates[central]["gonogo"][1] if arm == "sparse" else
            f"no marks; sparse with packet-bounded copies predicts {sp[central]:+.1f} %", "central": central,
            "central_pct": sp[central], "central_P2_pct": rates[central][p2],
            "central_within_tol": info[central]["within_tol"],
            "range_pct": [min(sp.values()), max(sp.values())],
            "within_tol": wt,
            "range_within_tol_pct": [min(sp[v] for v in wt), max(sp[v] for v in wt)] if wt else None,
            "below_go": sorted(v for v in rates if not go[v]),
            "below_go_within_tol": [v for v in wt if not go[v]],
            "robust": not other, "against_central_within_tol": other,
            "copy_call_within_tol": split,
            "by_variant": sp, "P2_by_variant": {v: r[p2] for v, r in rates.items()},
            "plain_by_variant": {v: r["plain"] for v, r in rates.items()} if arm == "sparse" else None}


def rt_rates(rt, vs):
    """decide()'s rates from the RtCW predictions of the calibrations vs"""
    return {v: {"sparse": rt[v]["aliased"]["rates"]["sparse"], "P2": rt[v]["aliased"]["rates"]["P2"],
                "sparse_pkt": rt[v]["aliased"]["rates_pkt"]["sparse"], "P2_pkt": rt[v]["aliased"]["rates_pkt"]["P2"],
                "plain": rt[v]["plain"]["rates"]["sparse"], "gonogo": rt[v]["aliased"]["gonogo"]} for v in vs}


def home_path(p):
    """a path with the home folder as ~ (the reports are committed)"""
    s, h = str(p), str(Path.home())
    return "~" + s[len(h):] if s == h or s.startswith(h + os.sep) else s


_W = {}         # what a worker needs; set before the pool forks, so the workers share it unpickled


def _calibrate_variant(vid):
    """one calibration and its predictions, in a pool worker or in-process (--jobs 1). Returns (vid,
    the calibration with its Costs as a dict, its log lines, {title: {mirror: predictions}})."""
    w = _W
    ss, v, ring = w["ss"], w["vmap"][vid], w["ring"]
    lines = []
    log = lines.append
    mp, tgt = v["m3"], v["targets"]
    ft = w["fit_t"]
    if v["bus"]:
        ft = {}
        for key in w["fit_t"]:
            Tb = Title(ss, key, Path(w["traces"]) / TRACES[key], *v["bus"])
            if Tb.error:
                raise ValueError(f"{key} under bus {v['bus']}: {Tb.error}")
            ft[key] = Tb
    mv = targets_for(tgt, w["meas"], w["runs"], ft)
    log("")
    log(f"== 2. calibration {vid}: {v['why']} ==")
    if tgt:
        log("  targets: " + ", ".join(f"{k} m{mo} {mv[k][mo][0]:+.2f} +- {mv[k][mo][1]:.2f} %" for k in mv for mo in (2, 3)))
    if v["bus"]:
        log("  TODAY's self-check under this bus: " + ", ".join(
            f"{k} {T.verdict} (stall measured {T.ms(T.summ['selfcheck']['meas_stall_cycles'] / T.n):.3f}, "
            f"model {T.ms(T.summ['selfcheck']['model_stall_cycles'] / T.n):.3f} ms)" for k, T in ft.items()))
    cal = judge(calibrate(ss, ft, mv, w["K0"].copy(**v["chg"]), mp, v["removed"], wraps=v["wraps"], log=log))
    cal.update({"why": v["why"], "targets": tgt, "bus": v["bus"] or (230.0, 940.0), "family": v["family"],
                "tset": v["tset"]})
    K = cal["costs"]
    fitted = f"qf {K.qf:.1f} B" if mp == "joint" else (f"{mp} {getattr(K, mp):.1f}" + (" B" if mp == "qf" else " cycles"))
    log(f"  FITTED cb {K.cb:.3f} c/B, {fitted}"
        + f"; copy call {K.copy_cycles:.1f} cycles ({'FITTED' if mp in ('copy_cycles', 'joint') else 'ASSUMED'}); "
        f"copy {K.copy_mbps:.0f} MB/s ({'MEASURED' if K.copy_mbps == ring['copy_mbps'] else 'ASSUMED'}), "
        f"misses {K.miss_cpb} c/B (MEASURED); room check {K.room_cycles} cycles")
    for p_, d in cal["per_title"].items():
        log(f"    per title {p_}: " + ", ".join(f"{k} {x['value']:.3f} ({x['how']})" for k, x in d.items()))
    for name, e in cal["cells"].items():
        T = ft[name.split()[0]]
        pf = e["per_frame"]
        log(f"  {name}: predicted {e['pred_pct']:+.2f} %, measured {e['meas_pct']:+.2f} +- {e['meas_se_pct']:.2f} % "
            f"(error {e['err_pp']:+.2f} pp); cb {T.ms(pf['cbcost']):.3f} ms, fences {T.ms(pf['fence']):.3f} ms "
            f"({pf['fences']:.0f}), copy calls {T.ms(pf['ovh']):.3f} ms ({pf['copies']:.0f})")
    log(f"  worst cell error {cal['worst_err_pp']:.2f} pp: "
        + ("WITHIN the tolerance (1 point, every solve converged)" if cal["within_tol"]
           else f"OUTSIDE the tolerance: {cal['outside_why']}"))
    for name, e in cal["loo"].items():
        log(f"  leave-one-out {name}: predicted {e['pred_pct']:+.2f} %, measured {e['meas_pct']:+.2f} % "
            f"(error {e['err_pp']:+.2f} pp) from {e['from']}")
    preds = {}
    for key in w["pred_keys"]:
        if key not in w["fit_t"] and vid not in MAIN_VARIANTS:
            continue
        T, plc = w["titles"][key], w["plc"][key]
        if key in ft and ft[key] is not w["fit_t"][key]:            # its own bus: its own sites too
            T, plc = ft[key], placements(ss, ft[key], w["frac"][key])
        preds[key] = {}
        for kind in ("aliased", "plain"):
            res = predict(ss, T, K, kind, plc, cal["removed"], ring["miss_cpb"]["plain"], cal["wraps"])
            rates = {n: r["rate_pct"] for n, r in res.items() if n != "P2"}
            preds[key][kind] = {"rates": {n: r["rate_pct"] for n, r in res.items()},
                                "rates_p0conv": {n: r["rate_p0conv_pct"] for n, r in res.items()},
                                "frame_ms": {n: r["frame_ms"] for n, r in res.items()},
                                "trickled_share": {n: (r["per_frame"]["trickled"] + r["per_frame"]["icd"])
                                                   / max(1.0, T.bytes) for n, r in res.items()},
                                "gonogo": list(ss.gonogo(rates))}
        if plc:                    # sec. 5.3: every trickle and cap copy ends on a packet boundary
            sp_sites = plc[ss.placement_label("sparse")][0]
            preds[key]["aliased"]["rates_pkt"] = {
                n: run(ss, T, K, "p2", st_, cal["removed"], K.miss_cpb, cal["wraps"], pkt_bound=True)["rate_pct"]
                for n, st_ in (("P2", None), ("sparse", sp_sites))}
    cal["costs"] = K.as_dict()
    return vid, cal, lines, preds


def pool_map(fn, items, jobs, note=None):
    """[fn(x) for x in items], in `jobs` forked workers when jobs > 1 (the results in items' order)"""
    if jobs <= 1 or len(items) <= 1:
        out = []
        for i, x in enumerate(items):
            out.append(fn(x))
            if note:
                note(i + 1, len(items), x)
        return out
    import multiprocessing
    global _FN
    _FN = fn                    # the workers fork after this: they call it without pickling it
    got = {}
    with multiprocessing.get_context("fork").Pool(min(jobs, len(items))) as pool:
        for n, (i, r) in enumerate(pool.imap_unordered(_indexed, list(enumerate(items)))):
            got[i] = r
            if note:
                note(n + 1, len(items), items[i])
    return [got[i] for i in range(len(items))]


_FN = None


def _indexed(job):
    i, x = job
    return i, _FN(x)


def default_jobs():
    return max(1, min(12, (os.cpu_count() or 2) - 2))


def main_all(a):
    t_start = time.time()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    lines = []

    def log(s=""):
        lines.append(s)
        if not a.quiet:
            print(s, flush=True)

    def note(n, tot, x):
        if not a.quiet:
            print(f"  ({n}/{tot} done: {x})", file=sys.stderr, flush=True)

    ss = load_p0(a.p0)
    log("shadowsim2 - the shadow FIFO model re-calibrated on P1 (clean-room lane, V5 6000 .124), host only")
    log(f"P0 module: {P0_PATH.name} md5 {ss.P0_FILE_MD5} "
        f"({'as committed' if ss.P0_FILE_MD5 == P0_MD5 else 'NOT the committed P0 file ' + P0_MD5}) [V]")
    tv = verify_traces(a.traces)
    src = Path(a.traces)
    if src.resolve() == ARCHIVE.resolve():
        where = f"the archive {home_path(ARCHIVE)}"
    else:
        av = verify_traces(ARCHIVE) if (ARCHIVE / "MD5SUMS").exists() else {}
        same = av and (ARCHIVE / "MD5SUMS").read_bytes() == (src / "MD5SUMS").read_bytes() \
            if (src / "MD5SUMS").exists() else False
        where = (f"a copy of the archive {home_path(ARCHIVE)} (archive against its MD5SUMS: "
                 + (", ".join(f"{k} {v}" for k, v in sorted(av.items())) or "not found")
                 + f"; the copy's MD5SUMS {'IDENTICAL to' if same else 'NOT the same as'} the archive's)")
    log(f"traces: {where}; the files read, against MD5SUMS: "
        + (", ".join(f"{k} {v}" for k, v in sorted(tv.items())) or "no MD5SUMS"))
    if any(v != "OK" for v in tv.values()):
        log("  WARNING: a trace does not match its MD5SUMS")
    ring = json.load(open(RINGCOST))
    K0 = Costs(miss_cpb=ring["miss_cpb"]["aliased"], copy_mbps=ring["copy_mbps"], room_cycles=ring["site_cycles"],
               copy_cycles=ring["site_cycles"])
    log(f"MEASURED (ringcost costs.json md5 {md5_file(RINGCOST)[:8]}): misses {ring['miss_cpb']['aliased']} c/B "
        f"aliased, {ring['miss_cpb']['plain']} plain; copy {ring['copy_mbps']} MB/s (cached to cached: the "
        f"write-combined destination was refused); site check {ring['site_cycles']} cycles (stand-in) [V]")
    speed = read_speed(P1_DIR / "speed.txt")
    logs = read_sflogs(P1_DIR / "sflogs")
    frames = read_frames(P1_DIR)
    runs = read_runs(P1_DIR)
    log(f"P1 measured (speed.txt md5 {md5_file(P1_DIR / 'speed.txt')[:8]}; aliased mirror, cap 16384, cfg 5) [V]:")
    meas_all = {}
    for cell, d in speed.items():
        r2, s2 = meas_rate(speed, cell, 2)
        r3, s3 = meas_rate(speed, cell, 3)
        meas_all[cell] = {2: (r2, s2), 3: (r3, s3)}
        log(f"  {cell:6s} m0 {arm(d['m0'])[0]:7.2f} fps  m2 {r2:+6.2f} +- {s2:.2f} %  m3 {r3:+6.2f} +- {s3:.2f} %  "
            f"({frames.get(cell)} demo frames; trace: {P1_CELL_TRACE.get(cell, 'none')})")
    for cell in P1_CELL_TRACE:                      # the runs in time order, from the results rows' stamps
        rr = runs.get(cell, {})
        same = all(sorted(rr.get(mo, [])) == sorted(speed[cell][f"m{mo}"]) for mo in (0, 2, 3))
        log(f"  {cell} in time order (results.csv stamps; {'the same runs as' if same else 'NOT the runs of'} "
            f"speed.txt): " + "; ".join(f"m{mo} " + " ".join(f"{x:g}" for x in rr.get(mo, [])) for mo in (0, 2, 3)))
        if not same:
            raise ValueError(f"{cell}: the results rows and speed.txt disagree")
        if len(rr[3]) > 3:
            r3l = rate_of(rr[0], rr[3][-3:])
            log(f"    mode 3's last three runs: {r3l[0]:+.2f} +- {r3l[1]:.2f} % (all {len(rr[3])}: "
                f"{meas_all[cell][3][0]:+.2f} %)")

    titles = {}
    for key in ("rt", "q3", "tse", "ut", "d3"):
        p = Path(a.traces) / TRACES[key]
        if not p.exists():
            log(f"  {key}: {p.name} MISSING - not modelled")
            continue
        T = Title(ss, key, p)
        if T.error:
            log(f"  {key}: {T.error}")
            continue
        titles[key] = T
        sc = T.summ["selfcheck"]
        log(f"  trace {key} ({T.exe}): {T.n} frames, {T.ms(T.raw / T.n):.3f} ms ({T.ms(T.meas / T.n):.3f} without "
            f"FIFOSTAT's hook), {T.bytes / 1024:.1f} KiB and {T.sessions:.0f} packets a frame; MakeRoom waits "
            f"{T.ms(T.mr_wait):.3f} ms a frame; TODAY self-check {T.verdict} (stall measured "
            f"{T.ms(sc['meas_stall_cycles'] / T.n):.3f}, model {T.ms(sc['model_stall_cycles'] / T.n):.3f} ms); "
            f"wraps " + "; ".join(f"{w['wraps']} counted, {w.get('placed', 0)} placed, phase window "
                                   f"{w.get('phase_window_bytes', 0)} B, {w.get('mismatched_frames', 0)} frames off"
                                   for w in T.wrap_info))
    fit_t = {P1_CELL_TRACE[c]: titles[P1_CELL_TRACE[c]] for c in P1_CELL_TRACE if P1_CELL_TRACE[c] in titles}
    meas = {P1_CELL_TRACE[c]: meas_all[c] for c in P1_CELL_TRACE if P1_CELL_TRACE[c] in titles}
    runs_t = {P1_CELL_TRACE[c]: runs[c] for c in P1_CELL_TRACE if P1_CELL_TRACE[c] in titles}
    if len(fit_t) < 2:
        log("NOT CALIBRATED: the RtCW and Quake III traces are both needed")
        (out / "report.txt").write_text("\n".join(lines) + "\n")
        return 2

    # 1. P0's machinery on P1's policies, no new term
    log("")
    log("== 1. P0's terms only (cb = f0 = 0, a copy call free), run on P1's modes ==")
    unc = {}
    Kp0 = K0.copy(copy_cycles=0.0)
    for key, T in fit_t.items():
        for mode in (2, 3):
            for wr in (False, True):
                r = run(ss, T, Kp0, f"m{mode}", wraps=wr)
                pf = r["per_frame"]
                name = f"{key} m{mode}" + ("" if wr else " (no wraps)")
                unc[name] = {"pred_pct": r["rate_pct"], "meas_pct": meas[key][mode][0],
                             "err_pp": r["rate_pct"] - meas[key][mode][0], "delta_ms": r["delta_ms"],
                             "removed_ms": T.ms(pf["removed"]), "stall_ms": T.ms(pf["stall"]),
                             "copy_ms": T.ms(pf["copy"]), "miss_ms": T.ms(pf["miss"]), "room_ms": T.ms(pf["book"]),
                             "read_wait_ms": T.ms(pf["read_wait"]), "mr_extra_ms": T.ms(pf["mr_extra"]),
                             "cap_copies": pf["forced_n"], "wraps": pf["wrap_n"], "fences": pf["fences"]}
                log(f"  {name}: predicted {r['rate_pct']:+.2f} %, measured {meas[key][mode][0]:+.2f} % (error "
                    f"{r['rate_pct'] - meas[key][mode][0]:+.2f} pp); the frame {r['delta_ms']:+.3f} ms = "
                    f"-{T.ms(pf['removed']):.3f} removed, +{T.ms(pf['stall']):.3f} bus stall in copies, "
                    f"+{T.ms(pf['copy']):.3f} copy, +{T.ms(pf['miss']):.3f} misses, +{T.ms(pf['book']):.3f} room "
                    f"hook, +{T.ms(pf['read_wait']):.3f} read waits, +{T.ms(pf['mr_extra']):.3f} MakeRoom; "
                    f"{pf['forced_n']:.1f} cap copies, {pf['wrap_n']:.2f} wraps, {pf['fences']:.1f} fences a frame")

    # 2. the calibrations, each with its predictions (4.), in parallel
    pred_keys = [k for k in ("rt", "q3", "tse", "ut") if k in titles]
    fracs, plcs = {}, {}
    for key in pred_keys:
        fracs[key] = icd_frac(ss, titles[key])
        plcs[key] = placements(ss, titles[key], fracs[key][0])
    _W.clear()
    _W.update({"ss": ss, "vmap": {v["id"]: v for v in VARIANTS}, "fit_t": fit_t, "titles": titles, "meas": meas,
               "runs": runs_t, "K0": K0, "ring": ring, "traces": a.traces, "plc": plcs,
               "frac": {k: f[0] for k, f in fracs.items()}, "pred_keys": pred_keys})
    order = sorted(VARIANTS, key=lambda v: (v["m3"] != "joint", v["bus"] is None))    # the long ones first
    done = {r[0]: r for r in pool_map(_calibrate_variant, [v["id"] for v in order], a.jobs, note)}
    cals, vpreds = {}, {}
    for v in VARIANTS:
        _, cal, ln, pr = done[v["id"]]
        cal["costs"] = costs_from_json(cal["costs"])
        cals[v["id"]] = cal
        vpreds[v["id"]] = pr
        for x in ln:
            log(x)

    # 3. P1's logs against the central replay
    log("")
    log("== 3. the central replay's counts against P1's own logs (a log covers the whole run - loading and "
        "the demo's first frames too - over the demo's frames: an upper bound) ==")
    logcmp = {}
    for cell, key in P1_CELL_TRACE.items():
        fr = frames.get(cell)
        for mode in (2, 3):
            rl = logs.get(cell, {}).get(mode, [])
            if not rl or not fr:
                continue
            pf = cals[CENTRAL]["cells"][f"{key} m{mode}"]["per_frame"]
            lg = {k: sum((r[k][0] if isinstance(r.get(k), tuple) else r.get(k, 0)) for r in rl) / len(rl) / fr
                  for k in ("d_cap", "d_packet", "d_wrap", "fences")}
            logcmp[f"{cell} m{mode}"] = {"log_per_frame": lg, "replay_per_frame": {
                "d_cap": pf["forced_n"], "d_packet": pf["packet_n"], "d_wrap": pf["wrap_n"], "fences": pf["fences"]}}
            log(f"  {cell} m{mode}: cap copies {pf['forced_n']:.1f} (log {lg['d_cap']:.1f}), packet drains "
                f"{pf['packet_n']:.0f} (log {lg['d_packet']:.0f}), wraps {pf['wrap_n']:.2f} (log {lg['d_wrap']:.2f}), "
                f"fences {pf['fences']:.1f} (log {lg['fences']:.1f}) a frame")

    log("  every P1 cell, mode 3 against mode 0 per packet drain (1/fps_m3 - 1/fps_m0 over the log's packet "
        "drains a demo frame: the NET change a drain, not a drain's own cost - it carries mode 3's other costs, "
        "and the stall mode 3 removes is netted out of it; the log's count includes loading, so it over-counts "
        "a demo frame's drains) [I]:")
    hz = titles["rt"].hz
    for cell in speed:
        fr = frames.get(cell)
        rl = logs.get(cell, {}).get(3, [])
        if not rl or not fr:
            continue
        pk = sum(r.get("d_packet", (0, 0))[0] for r in rl) / len(rl) / fr
        z, m3 = arm(speed[cell]["m0"])[0], arm(speed[cell]["m3"])[0]
        d = (1.0 / m3 - 1.0 / z) * hz
        logcmp.setdefault(f"{cell} m3 apparent", {})["cycles_per_drain"] = d / pk if pk else None
        logcmp[f"{cell} m3 apparent"]["drains_per_frame"] = pk
        tr = P1_CELL_TRACE.get(cell)
        extra = ""
        if tr:
            e = cals[CENTRAL]["cells"][f"{tr} m3"]
            pf = e["per_frame"]
            per = e["delta_ms"] * hz / 1000.0 / max(1.0, pf["packet_n"])
            extra = (f"; the central replay the same way: {per:.0f} cycles each over its {pf['packet_n']:.0f} drains "
                     f"(its fences alone {pf['fence'] / max(1.0, pf['packet_n']):.0f}: they carry the bus wait that "
                     f"the removed stall had)")
        log(f"    {cell:6s} {pk:6.0f} drains a frame, {d / pk if pk else float('nan'):5.0f} cycles each" + extra)

    # 4. predictions
    log("")
    log("== 4. P2 and P3 (frame-rate change against direct mode; sec. 7.4 decides on RtCW, aliased, sparse) ==")
    preds = {}
    for key in pred_keys:
        T = titles[key]
        frac, src_ = fracs[key]
        plc = plcs[key]
        log(f"  {TITLE_NAMES[key]} ({T.exe}): self-check {T.verdict}; ICD share "
            f"{'none' if frac is None else f'{100 * frac:.1f} %'} ({src_}); P3 placements: {', '.join(plc) or 'none'}")
        preds[key] = {"_info": {"selfcheck": T.verdict, "icd_frac": frac, "icd_src": src_,
                                "sites_per_frame": {n: inf.get("sites_per_frame") for n, (s, inf) in plc.items()}}}
        for v in VARIANTS:
            vid = v["id"]
            if key not in vpreds[vid]:
                continue
            preds[key][vid] = vpreds[vid][key]
            for kind in ("aliased", "plain"):
                rs = vpreds[vid][key][kind]["rates"]
                pk = vpreds[vid][key][kind].get("rates_pkt")
                log(f"    {vid:13s} {kind:7s}: P2 {rs['P2']:+5.1f} %"
                    + "".join(f"; {n} {x:+5.1f} %" if i == 0 else f", {n} {x:+5.1f} %"
                              for i, (n, x) in enumerate((n, x) for n, x in rs.items() if n != "P2"))
                    + (f"  -> {vpreds[vid][key][kind]['gonogo'][0]}" if key == "rt" else "")
                    + (f"  (packet-bounded: P2 {pk['P2']:+5.1f} %, sparse {pk['sparse']:+5.1f} %)" if pk else ""))
        if key in fit_t:                      # the title with its OWN fitted values, not the two titles' mean
            ca = cals[CENTRAL]
            Ko = ca["costs"].copy(**{pp: ca["per_title"][pp][key]["value"] for pp in ("cb", ca["m3_param"])})
            preds[key]["A-own"] = {}
            for kind in ("aliased", "plain"):
                res = predict(ss, T, Ko, kind, plc, ca["removed"], ring["miss_cpb"]["plain"], ca["wraps"])
                rates = {n: r["rate_pct"] for n, r in res.items() if n != "P2"}
                preds[key]["A-own"][kind] = {"rates": {n: r["rate_pct"] for n, r in res.items()},
                                             "rates_p0conv": {n: r["rate_p0conv_pct"] for n, r in res.items()},
                                             "frame_ms": {n: r["frame_ms"] for n, r in res.items()},
                                             "costs": Ko.as_dict(), "gonogo": list(ss.gonogo(rates))}
                log(f"    {'A-own':13s} {kind:7s}: P2 {res['P2']['rate_pct']:+5.1f} %; "
                    + ", ".join(f"{n} {r['rate_pct']:+5.1f} %" for n, r in res.items() if n != "P2")
                    + f"  (this title's own cb {Ko.cb:.3f} c/B, {ca['m3_param']} {getattr(Ko, ca['m3_param']):.1f})")
        p0 = {}
        for kind in ("aliased", "plain"):
            res = predict(ss, T, Kp0, kind, plc, "measured", ring["miss_cpb"]["plain"], wraps=False)
            p0[kind] = {"rates": {n: r["rate_pct"] for n, r in res.items()},
                        "rates_p0conv": {n: r["rate_p0conv_pct"] for n, r in res.items()}}
        preds[key]["P0"] = p0
        sp0 = p0["aliased"]["rates_p0conv"].get("sparse")
        log(f"    P0 terms      aliased: P2 {p0['aliased']['rates']['P2']:+5.1f} %; "
            + ", ".join(f"{n} {x:+5.1f} %" for n, x in p0["aliased"]["rates"].items() if n != "P2")
            + (f"  (P0's convention, FIFOSTAT's hook left in: sparse {sp0:+.1f} %)" if sp0 is not None else ""))

    # 5. the decision
    dec = None
    rt = preds.get("rt")
    if rt:
        vs = [v["id"] for v in VARIANTS]
        rates = rt_rates(rt, vs)
        info = {v: {"within_tol": cals[v]["within_tol"], "copy_cycles": cals[v]["costs"].copy_cycles,
                    "removed": cals[v]["removed"]} for v in vs}
        dec = decide(rates, info)
        dec["central_p0conv_pct"] = rt[CENTRAL]["aliased"]["rates_p0conv"]["sparse"]
        dec["packet_bounded"] = decide(rates, info, arm="sparse_pkt")
        sp = dec["by_variant"]
        log("")
        log(f"== 5. DECISION (sec. 7.4: RtCW 16-bit, aliased mirror, sparse ICD sites, central calibration "
            f"{CENTRAL}): {dec['decision']} - {dec['why']} ==")
        log("  RtCW sparse, aliased, by calibration: " + ", ".join(f"{k} {x:+.1f} %" for k, x in sp.items()))
        log("  RtCW P2, aliased, by calibration:     " + ", ".join(f"{k} {x:+.1f} %" for k, x in dec["P2_by_variant"].items()))
        log("  RtCW sparse, plain, by calibration:   " + ", ".join(f"{k} {x:+.1f} %" for k, x in dec["plain_by_variant"].items()))
        log(f"  within the tolerance ({TOL_PP:g} point on all four cells of their own targets, every solve converged): "
            f"{len(dec['within_tol'])} of {len(vs)}: {', '.join(dec['within_tol']) or 'none'}")
        rw = dec["range_within_tol_pct"]
        log(f"  RtCW sparse, aliased: every calibration {dec['range_pct'][0]:+.1f} to {dec['range_pct'][1]:+.1f} %; "
            + (f"those within the tolerance {rw[0]:+.1f} to {rw[1]:+.1f} %" if rw else "none within the tolerance"))
        log(f"  below +{GO_PCT:g} %: {', '.join(dec['below_go']) or 'none'}; of them within the tolerance: "
            f"{', '.join(dec['below_go_within_tol']) or 'none'}")
        n_o = len(dec["against_central_within_tol"])
        log(f"  ROBUST: {'yes' if dec['robust'] else 'NO'} - "
            + ("every calibration within the tolerance is on the central one's side of the line" if dec["robust"] else
               f"{n_o} within the tolerance {'is' if n_o == 1 else 'are'} on the other side: "
               + ", ".join(f"{v} {sp[v]:+.1f} % (copy call {info[v]['copy_cycles']:.0f} cycles)"
                           for v in dec["against_central_within_tol"])))
        for rem, cc in dec["copy_call_within_tol"].items():
            log(f"  within the tolerance, the {rem} stall removed ({'A' if rem == 'measured' else 'B'}): "
                + (f"GO with a copy call up to {cc['go_max_cycles']:.0f} cycles" if cc["go_max_cycles"] is not None
                   else "no GO")
                + (f", NO-GO from {cc['nogo_min_cycles']:.0f}" if cc["nogo_min_cycles"] is not None else ", no NO-GO"))
        pk = dec["packet_bounded"]
        rwp = pk["range_within_tol_pct"]
        log(f"  with every trickle and cap copy ending on a packet boundary (sec. 5.3 requires it of P2): central "
            f"{pk['central_pct']:+.1f} % sparse ({pk['decision']}), P2 {pk['central_P2_pct']:+.1f} %; within the "
            f"tolerance {rwp[0]:+.1f} to {rwp[1]:+.1f} %; below +{GO_PCT:g} % within the tolerance: "
            f"{', '.join(pk['below_go_within_tol']) or 'none'}; ROBUST: {'yes' if pk['robust'] else 'NO'}")
        log("  RtCW sparse, packet-bounded, by calibration: " + ", ".join(f"{k} {x:+.1f} %" for k, x in pk["by_variant"].items()))
    log(f"(ran {time.time() - t_start:.0f} s, {a.jobs} job{'s' if a.jobs != 1 else ''})")

    (out / "report.txt").write_text("\n".join(lines) + "\n")

    def costs_json(cal):
        d = cal["costs"].as_dict()
        d["fitted"] = ["cb"] + (["copy_cycles", "qf"] if cal["m3_param"] == "joint" else [cal["m3_param"]])
        d["removed"] = cal["removed"]
        d["wraps"] = cal["wraps"]
        d["targets"] = cal["targets"]
        return d

    js = {"p0_md5": ss.P0_FILE_MD5, "traces_md5": tv, "ringcost": ring,
          "p1_measured": {c: {"m2_pct": v[2][0], "m2_se": v[2][1], "m3_pct": v[3][0], "m3_se": v[3][1],
                              "frames": frames.get(c), "trace": P1_CELL_TRACE.get(c)} for c, v in meas_all.items()},
          "p1_runs_in_time_order": {c: runs.get(c) for c in P1_CELL_TRACE},
          "titles": {k: {"exe": T.exe, "frames": T.n, "frame_ms": T.ms(T.raw / T.n), "frame_nohook_ms": T.ms(T.meas / T.n),
                         "selfcheck": T.verdict, "bytes_per_frame": T.bytes, "packets_per_frame": T.sessions,
                         "mr_wait_ms": T.ms(T.mr_wait), "wraps": T.wrap_info} for k, T in titles.items()},
          "uncalibrated": unc,
          "calibrations": {vid: {"why": c["why"], "family": c["family"], "tset": c["tset"], "costs": costs_json(c),
                                 "per_title": c["per_title"], "bus": c["bus"], "worst_err_pp": c["worst_err_pp"],
                                 "solves_ok": c["solves_ok"], "problems": c["problems"], "within_tol": c["within_tol"],
                                 "outside_why": c["outside_why"],
                                 "joint_call_range": c.get("joint_call_range"), "call_alone": c.get("call_alone"),
                                 "cells": {k: {kk: vv for kk, vv in v.items() if kk != "per_frame"}
                                           for k, v in c["cells"].items()},
                                 "loo": c["loo"]} for vid, c in cals.items()},
          "logs_vs_replay": logcmp, "predictions": preds, "decision": dec}
    (out / "shadowsim2.json").write_text(json.dumps(js, indent=1, default=str) + "\n")
    with open(out / "cells.csv", "w") as f:
        f.write("calibration,cell,predicted_pct,measured_pct,measured_se_pct,error_pp\n")
        for name, e in unc.items():
            f.write(f"P0 terms only,{name},{e['pred_pct']:.3f},{e['meas_pct']:.3f},,{e['err_pp']:.3f}\n")
        for vid, c in cals.items():
            for name, e in c["cells"].items():
                f.write(f"{vid},{name},{e['pred_pct']:.3f},{e['meas_pct']:.3f},{e['meas_se_pct']:.3f},{e['err_pp']:.3f}\n")
            for name, e in c["loo"].items():
                f.write(f"{vid} leave-one-out,{name},{e['pred_pct']:.3f},{e['meas_pct']:.3f},,{e['err_pp']:.3f}\n")
    with open(out / "predictions.csv", "w") as f:
        f.write("title,calibration,mirror,arm,rate_pct,rate_p0_convention_pct\n")
        for t, pv in preds.items():
            for vid, vd in pv.items():
                if vid.startswith("_"):
                    continue
                for kind, kd in vd.items():
                    for n, x in kd["rates"].items():
                        f.write(f"{t},{vid},{kind},{n},{x:.3f},{kd['rates_p0conv'][n]:.3f}\n")
    return 0


def main_replay(a):
    ss = load_p0(a.p0)
    T = Title(ss, "x", a.trace, a.bus_mbps, a.lead)
    if T.error:
        print(f"shadowsim2: {T.error}", file=sys.stderr)
        return 2
    K = Costs(miss_cpb=a.miss_cpb, copy_mbps=a.copy_mbps, room_cycles=a.room_cycles, cb=a.cb, f0=a.f0,
              qf=a.qf if a.qf is not None else math.inf, copy_cycles=a.copy_cycles)
    r = run(ss, T, K, a.mode, removed=a.removed, wraps=not a.no_wraps, pkt_bound=a.pkt_bound)
    pf = r["per_frame"]
    print(f"{a.trace}: {a.mode} frame {r['meas_ms']:.3f} -> {r['frame_ms']:.3f} ms ({r['rate_pct']:+.2f} % rate; "
          f"{r['rate_p0conv_pct']:+.2f} % with FIFOSTAT's hook left in); "
          + ", ".join(f"{k} {T.ms(v):.3f} ms" for k, v in pf.items()
                      if k in ("removed", "stall", "copy", "miss", "cbcost", "fence", "ovh", "book", "read_wait"))
          + f"; fences {pf['fences']:.1f}, copies {pf['copies']:.1f}, cap copies {pf['forced_n']:.1f}, "
          f"wraps {pf['wrap_n']:.2f} a frame")
    return 0


def costs_from_json(d):
    return Costs(**{k: (math.inf if (k == "qf" and d.get(k) is None) else d[k]) for k in Costs.KEYS})


CALL_SCAN = (34.9, 150.0, 250.0, 350.0, 450.0, 500.0, 550.0, 600.0, 650.0, 700.0)   # the copy call FIXED, cb, qf refitted
KEY_CALS = ("A", "A-joint", "B-f0", "B-call", "B-joint")


def _sens_refit(job):
    """one refit with the copy call FIXED (cb and qf fitted on P1's arms as measured) and its RtCW
    P2 and sparse, in a worker"""
    removed, cc = job
    w = _W
    ss = w["ss"]
    cal = judge(calibrate(ss, w["titles"], w["meas"], w["K0"].copy(copy_cycles=cc), "qf", removed))
    K, T = cal["costs"], w["titles"]["rt"]
    return {"removed": removed, "copy_cycles": cc, "cb": K.cb, "qf": K.qf, "worst_err_pp": cal["worst_err_pp"],
            "within_tol": cal["within_tol"], "problems": cal["problems"],
            "P2": run(ss, T, K, "p2", None, removed)["rate_pct"],
            "sparse": run(ss, T, K, "p2", w["sparse"][(230.0, 940.0)], removed)["rate_pct"],
            "per_title": {p_: {k: x["value"] for k, x in d.items()} for p_, d in cal["per_title"].items()}}


def _sens_discriminate(vid):
    """with one committed calibration: RtCW's P2 and sparse as designed and with every trickle and
    cap copy ending on a packet boundary, and both titles' m3 and m3nf (mode 3 without the
    per-packet fence), in a worker"""
    w = _W
    ss = w["ss"]
    c = w["js"]["calibrations"][vid]
    K = costs_from_json(c["costs"])
    rem, wr, bus = c["costs"]["removed"], c["costs"]["wraps"], tuple(c["bus"])
    ts, sp = w["bus_titles"][bus], w["sparse"][bus]
    out = {"within_tol": c["within_tol"], "copy_cycles": K.copy_cycles, "family": c.get("family"),
           "tset": c.get("tset")}
    for name, sites, pb in (("P2", None, False), ("P2_pkt", None, True), ("sparse", sp, False), ("sparse_pkt", sp, True)):
        out[name] = run(ss, ts["rt"], K, "p2", sites, rem, wraps=wr, pkt_bound=pb)["rate_pct"]
    for key in ("rt", "q3"):
        for pol in ("m3", "m3nf"):
            out[f"{key} {pol}"] = run(ss, ts[key], K, pol, None, rem, wraps=wr)["rate_pct"]
    return vid, out


def main_sens(a):
    """What would turn the decision. Reads the committed results (results/shadowsim2.json) and
    replays RtCW and Quake III: (1) refits with the copy call FIXED from 35 to 550 cycles under A
    and B, and where RtCW crosses +3 %; (2) one value at a time moved from A until RtCW reaches the
    +3 % line, with no refit; (3) what would separate the copy call from the fence, with every
    committed calibration: RtCW's P2 (on the card it is the design's next step) and mode 3 without
    its per-packet fence (m3nf); (4) P2/P3 with every trickle and cap copy ending on a packet
    boundary (sec. 5.3), and with a fence after every trickle slice (sec. 3.3 says P2 takes none);
    (5) the walk from A back to P0's terms; (6) TODAY's self-check at other buses."""
    t_start = time.time()
    res_dir = Path(a.results)
    js = json.loads((res_dir / "shadowsim2.json").read_text())
    ss = load_p0(a.p0)
    tv = verify_traces(Path(a.traces))
    for key in ("rt", "q3"):
        if tv.get(TRACES[key]) != "OK":
            raise ValueError(f"{TRACES[key]}: {tv.get(TRACES[key])} against MD5SUMS")
    titles = {k: Title(ss, k, Path(a.traces) / TRACES[k]) for k in ("rt", "q3")}
    for T in titles.values():
        if T.error:
            raise ValueError(T.error)
    T = titles["rt"]
    frac, _src = icd_frac(ss, T)
    bus_titles = {(230.0, 940.0): titles}
    for c in js["calibrations"].values():
        b = tuple(c["bus"])
        if b not in bus_titles:
            bus_titles[b] = {k: Title(ss, k, Path(a.traces) / TRACES[k], *b) for k in ("rt", "q3")}
    sparse_by_bus = {b: placements(ss, ts["rt"], frac)[ss.placement_label("sparse")][0] for b, ts in bus_titles.items()}
    sparse = sparse_by_bus[(230.0, 940.0)]
    ring = js["ringcost"]
    plain = ring["miss_cpb"]["plain"]
    K0 = Costs(miss_cpb=ring["miss_cpb"]["aliased"], copy_mbps=ring["copy_mbps"], room_cycles=ring["site_cycles"],
               copy_cycles=ring["site_cycles"])
    speed = read_speed(P1_DIR / "speed.txt")
    meas = {P1_CELL_TRACE[c]: {2: meas_rate(speed, c, 2), 3: meas_rate(speed, c, 3)} for c in P1_CELL_TRACE}
    KA = costs_from_json(js["calibrations"]["A"]["costs"])
    lines = []

    def log(x=""):
        lines.append(x)
        if not a.quiet:
            print(x, flush=True)

    def note(n, tot, x):
        if not a.quiet:
            print(f"  ({n}/{tot} done: {x})", file=sys.stderr, flush=True)

    def rate(K, sites, miss=None, sf=False, removed="measured", pb=False):
        return run(ss, T, K, "p2", sites, removed, K.miss_cpb if miss is None else miss, True, sf, pb)["rate_pct"]

    _W.clear()
    _W.update({"ss": ss, "titles": titles, "meas": meas, "K0": K0, "js": js, "bus_titles": bus_titles,
               "sparse": sparse_by_bus})
    out = {"central": KA.as_dict(), "icd_share": frac}
    log("shadowsim2 sens - what would turn the decision (RtCW 16-bit; the calibrations from results/shadowsim2.json) "
        "[V: replays]")
    base = rate(KA, sparse)
    out["central_sparse_pct"] = base
    log(f"  central A: sparse aliased {base:+.2f} % (the committed decision: {js['decision']['central_pct']:+.2f} %)")

    # 1. the copy call, which P1 cannot see: refit with it fixed
    log("")
    log("== 1. the copy call FIXED, cb and qf refitted on P1's four traced cells (A: the measured stall removed; "
        "B: TODAY's modelled one) ==")
    jobs = [(rem, cc) for rem in ("measured", "model") for cc in CALL_SCAN]
    scan = pool_map(_sens_refit, jobs, a.jobs, note)
    for r in scan:
        q = r["per_title"]["qf"]
        r["qf_gap"] = q["rt"] - q["q3"]
        log(f"  {'A' if r['removed'] == 'measured' else 'B'} copy call {r['copy_cycles']:5.1f}: cb {r['cb']:.3f}, qf "
            f"{r['qf']:.1f} B (RtCW {q['rt']:.1f}, Quake III {q['q3']:.1f}: they differ by {r['qf_gap']:+.1f}); worst "
            f"cell {r['worst_err_pp']:.2f} pp "
            f"{'within' if r['within_tol'] else 'OUTSIDE: ' + ('; '.join(r['problems']) or 'the tolerance')}; "
            f"RtCW P2 {r['P2']:+.2f} %, sparse {r['sparse']:+.2f} %")
    out["call_scan"] = scan
    for rem in ("measured", "model"):        # where the titles' qf agree: the joint split's roots on this grid
        pts = [r for r in scan if r["removed"] == rem and not r["problems"]]
        flips = [(p_["copy_cycles"], q_["copy_cycles"]) for p_, q_ in zip(pts, pts[1:])
                 if (p_["qf_gap"] > 0) != (q_["qf_gap"] > 0)]
        jc = js["calibrations"]["A-joint" if rem == "measured" else "B-joint"]
        near = min(pts, key=lambda r: abs(r["qf_gap"])) if pts else None
        log(f"  {'A' if rem == 'measured' else 'B'}: "
            + (f"the titles' qf agree between " + ", ".join(f"{x:.0f} and {y:.0f}" for x, y in flips)
               + f" cycles ({len(flips)} sign change{'s' if len(flips) != 1 else ''} of their difference between "
               f"converged points of the grid)"
               if flips else "the titles' qf difference changes sign between no two converged points of the grid"
               + (f" (closest: {near['qf_gap']:+.1f} B at {near['copy_cycles']:.0f} cycles)" if near else ""))
            + f"; the joint calibration found {jc['costs']['copy_cycles']:.1f} cycles "
            f"({'converged' if not jc['problems'] else 'did NOT converge'})")
        out.setdefault("qf_agree_between", {})["A" if rem == "measured" else "B"] = flips
    cross = {}
    for rem in ("measured", "model"):
        pts = [r for r in scan if r["removed"] == rem and not r["problems"]]       # every converged refit
        hit = None
        for p_, q_ in zip(pts, pts[1:]):
            if (p_["sparse"] - GO_PCT) * (q_["sparse"] - GO_PCT) <= 0 and p_["sparse"] != q_["sparse"]:
                hit = (p_["copy_cycles"] + (GO_PCT - p_["sparse"]) * (q_["copy_cycles"] - p_["copy_cycles"])
                       / (q_["sparse"] - p_["sparse"]), p_, q_)
                break
        lab = "A" if rem == "measured" else "B"
        last_in = max((r["copy_cycles"] for r in pts if r["within_tol"]), default=None)
        if hit is None:
            cross[lab] = {"last_within_cycles": last_in}
            log(f"  {lab}: RtCW sparse does not cross +{GO_PCT:g} % on the grid; the last refit within the tolerance "
                f"is at {last_in} cycles")
            continue
        chk = _sens_refit((rem, hit[0]))
        chk["last_within_cycles"] = last_in
        cross[lab] = chk
        log(f"  {lab}: RtCW sparse crosses +{GO_PCT:g} % at a copy call of about {hit[0]:.0f} cycles (between "
            f"{hit[1]['copy_cycles']:.0f} and {hit[2]['copy_cycles']:.0f}, "
            f"{'both within' if hit[1]['within_tol'] and hit[2]['within_tol'] else 'NOT both within'} the tolerance); "
            f"refitted there: sparse {chk['sparse']:+.2f} %, P2 {chk['P2']:+.2f} %, worst cell "
            f"{chk['worst_err_pp']:.2f} pp {'within' if chk['within_tol'] else 'OUTSIDE'}; the last refit within the "
            f"tolerance is at {last_in} cycles")
    out["call_crossing"] = cross

    # 2. one value at a time from A, no refit
    log("")
    log("== 2. one value moved from A, the rest central, no refit ==")
    be = {}
    for name, lo, hi, unit in (("copy_cycles", KA.copy_cycles, 3000.0, "cycles a copy call"),
                               ("cb", KA.cb, 8.0, "cycles a byte written to the mirror")):
        for arm_, sites in (("P2", None), ("sparse", sparse)):
            x, y, how = solve(lambda v: rate(KA.copy(**{name: v}), sites), GO_PCT, lo, hi, tol=0.01)
            be[f"{name} {arm_}"] = {"value": x, "rate_pct": y, "how": how}
            log(f"  {arm_:6s} reaches +{GO_PCT:g} % at {name} = {x:.3f} {unit} ({how}; central {getattr(KA, name):.3f})")
    out["break_even"] = be
    pts = {}
    for label, K in (("qf 0 (a fence waits for the bus to empty)", KA.copy(qf=0.0)),
                     ("qf inf (fences free)", KA.copy(qf=math.inf)),
                     ("cb 0 (the fitted per-byte cost absent)", KA.copy(cb=0.0))):
        pts[label] = {"P2": rate(K, None), "sparse": rate(K, sparse)}
        log(f"  {label}: P2 {pts[label]['P2']:+.2f} %, sparse {pts[label]['sparse']:+.2f} %")
    out["points"] = pts

    # 3. what would separate the copy call from the fence
    log("")
    log("== 3. what would tell the copy call from the fence, by calibration: RtCW P2 (the design's next card step) "
        "and mode 3 without its per-packet fence (m3nf, not built), both titles; m3 is fitted ==")
    vids = list(js["calibrations"])
    disc = dict(pool_map(_sens_discriminate, vids, a.jobs, note))
    for vid in vids:
        d = disc[vid]
        log(f"  {vid:13s} {'within ' if d['within_tol'] else 'OUTSIDE'} call {d['copy_cycles']:6.1f}: RtCW P2 "
            f"{d['P2']:+6.2f} % (packet-bounded {d['P2_pkt']:+6.2f}), sparse {d['sparse']:+6.2f} % "
            f"({d['sparse_pkt']:+6.2f}); m3nf RtCW {d['rt m3nf']:+6.2f} % (m3 {d['rt m3']:+6.2f}), "
            f"Quake III {d['q3 m3nf']:+6.2f} % (m3 {d['q3 m3']:+6.2f})")
    out["discriminators"] = disc
    wt = [v for v in vids if disc[v]["within_tol"]]
    for k in ("P2", "P2_pkt", "sparse_pkt", "rt m3nf", "q3 m3nf"):
        xs = [disc[v][k] for v in wt]
        log(f"  within the tolerance, {k}: {min(xs):+.2f} to {max(xs):+.2f} %")

    # 4. the trickle's two rules: packet boundaries (sec. 5.3) and no fence per slice (sec. 3.3)
    log("")
    log("== 4. P2 and P3 sparse with a fence after every trickle slice (sec. 3.3 says P2 takes none) ==")
    sf = {}
    for cid in KEY_CALS:
        c = js["calibrations"][cid]
        K, rem = costs_from_json(c["costs"]), c["costs"]["removed"]
        for kind, miss in (("aliased", K.miss_cpb), ("plain", plain)):
            if kind == "plain" and cid not in ("A", "A-joint"):
                continue
            r2 = rate(K, None, miss, True, rem)
            r3 = rate(K, sparse, miss, True, rem)
            sf[f"{cid} {kind}"] = {"P2": r2, "sparse": r3}
            log(f"  {cid} {kind}: P2 {r2:+.2f} %, sparse {r3:+.2f} %")
    out["slice_fence"] = sf

    # 5. the way back to P0's prediction, one term at a time: what each new term costs RtCW
    walk, K = [], KA
    log("")
    log("== 5. from A back to P0's terms, one term at a time (sparse, P2 in brackets) ==")
    for label, chg, wr in (("A (central)", {}, True),
                           ("cb 0", {"cb": 0.0}, True),
                           ("and fences free (qf inf)", {"qf": math.inf}, True),
                           ("and the copy call free (copy_cycles 0)", {"copy_cycles": 0.0}, True),
                           ("and no wraps: P0's terms", {}, False)):
        K = K.copy(**chg) if chg else K
        r2 = run(ss, T, K, "p2", None, "measured", K.miss_cpb, wr)["rate_pct"]
        r3 = run(ss, T, K, "p2", sparse, "measured", K.miss_cpb, wr)["rate_pct"]
        walk.append({"step": label, "P2": r2, "sparse": r3})
        log(f"    {label}: {r3:+.2f} % ({r2:+.2f})")
    out["walk_to_p0"] = walk

    # 6. why A-busLo/A-busHi move the rate and the lead together: TODAY's self-check along the way
    log("")
    log("== 6. TODAY's self-check (P0's, stall measured/model ms) at other buses - the bus variants keep to the ridge ==")
    scan_b = []
    for r_mbps, lead in ((230.0, 940.0), (230.0 * 0.99, 940.0), (230.0 * 1.01, 940.0), (230.0 * 0.95, 940.0),
                         (230.0 * 1.05, 940.0), (226.5, 1034.0), (233.5, 893.0)):
        row = {"bus_mbps": r_mbps, "lead": lead}
        for key in ("rt", "q3"):
            Tb = bus_titles[(r_mbps, lead)][key] if (r_mbps, lead) in bus_titles else \
                Title(ss, key, Path(a.traces) / TRACES[key], r_mbps, lead)
            if Tb.error:
                raise ValueError(f"{key} under bus {r_mbps}/{lead}: {Tb.error}")
            sc = Tb.summ["selfcheck"]
            row[key] = {"verdict": Tb.verdict, "meas_ms": Tb.ms(sc["meas_stall_cycles"] / Tb.n),
                        "model_ms": Tb.ms(sc["model_stall_cycles"] / Tb.n)}
        scan_b.append(row)
        log(f"    {r_mbps:6.1f} MB/s, lead {lead:4.0f} B: " + ", ".join(
            f"{k} {row[k]['verdict']} ({row[k]['meas_ms']:.3f}/{row[k]['model_ms']:.3f})" for k in ("rt", "q3")))
    out["bus_scan"] = scan_b
    log(f"(ran {time.time() - t_start:.0f} s, {a.jobs} job{'s' if a.jobs != 1 else ''})")
    (res_dir / "sensitivity.txt").write_text("\n".join(lines) + "\n")
    (res_dir / "sensitivity.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("all")
    p.add_argument("--traces", default=str(TRACE_DIR))
    p.add_argument("--out", default=str(HERE / "results"))
    p.add_argument("--p0", default=None)
    p.add_argument("--jobs", type=int, default=default_jobs(), help="forked workers (1: in-process)")
    p.add_argument("--quiet", action="store_true")
    p = sub.add_parser("sens")
    p.add_argument("--traces", default=str(TRACE_DIR))
    p.add_argument("--results", default=str(HERE / "results"))
    p.add_argument("--p0", default=None)
    p.add_argument("--jobs", type=int, default=default_jobs(), help="forked workers (1: in-process)")
    p.add_argument("--quiet", action="store_true")
    p = sub.add_parser("replay")
    p.add_argument("trace")
    p.add_argument("--mode", choices=POLICIES, default="m2")
    p.add_argument("--p0", default=None)
    p.add_argument("--bus-mbps", type=float, default=230.0)
    p.add_argument("--lead", type=float, default=940.0)
    p.add_argument("--miss-cpb", type=float, default=0.0195)
    p.add_argument("--copy-mbps", type=float, default=3746.4)
    p.add_argument("--room-cycles", type=float, default=34.9)
    p.add_argument("--cb", type=float, default=0.0)
    p.add_argument("--f0", type=float, default=0.0)
    p.add_argument("--qf", type=float, default=None)
    p.add_argument("--copy-cycles", type=float, default=0.0)
    p.add_argument("--removed", choices=("measured", "model"), default="measured")
    p.add_argument("--no-wraps", action="store_true")
    p.add_argument("--pkt-bound", action="store_true", help="every trickle and cap copy ends on a packet end (sec. 5.3)")
    a = ap.parse_args(argv)
    try:
        return {"all": main_all, "sens": main_sens, "replay": main_replay}[a.cmd](a)
    except (OSError, ValueError) as e:
        print(f"shadowsim2: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
