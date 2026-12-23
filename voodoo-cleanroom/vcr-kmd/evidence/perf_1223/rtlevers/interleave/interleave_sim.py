#!/usr/bin/env python3
"""interleave_sim.py - what RtCW's frame would gain if our ICD did its per-vertex work in slices
between its FIFO stores, instead of all of it before a draw's burst (clean-room lane, host only).

Reads, never writes, the FX_GLIDE_FIFOSTAT trace of RtCW 1024x768x16 on .124 (perf_1222/
glide094l_fifostat/traces/fifostat_rt_fs.bin) through that folder's own reader and stall model
(fifosim.py: Trace, fit_intrinsic, model_today, selfcheck), imported by path with bytecode
writing off. Writes only into --out (default: results/ beside this script).

THE MODEL is fifosim's, unchanged: a FIFO write session of B bytes starting at s costs
I(B) = a + c*B cycles of CPU when nothing stalls; the bus is free at T and drains R bytes a
cycle; the CPU may run L bytes ahead of it:
    T' = max(T, s) + B/R;  e = max(s + I, T' - L/R);  stall = e - (s + I);  T = T'
A read of the card clamps T to the read's end when T is later. fifosim's self-check of this
model on this trace PASSES (measured stall 1.576 ms/frame, model 1.403). perf_1221/overlap2
measured the same law directly: CPU work after a group of stores hides min(work, 4.1 us).

THE REPLAY (open loop, the shape of ../bytes/levermodel.py): every session keeps its residual
(measured duration - modelled duration) and every gap between events keeps its length, so with
no change the replay reproduces each measured frame exactly (checked). A change moves CPU time;
later events shift by everything moved so far; each session's stall is re-modelled on the
shifted timeline. Reads and MakeRoom waits keep their measured durations [inferred: fifosim
keeps MakeRoom waits as measured too].

A DRAW here is a run of vertex packets - _grDrawTriangleList (gxdraw.c:382, "L"),
_grDrawVertexList (gstrip.c:201, "F"), internal_trisetup (gxdraw.c:511, "T") - with no state
session between them and no gap of --split-us or more.

THE CHANGE modelled, per draw of at least --min-bytes:
  1. W_k, the ICD's per-vertex work for the draw, is taken out of the gap that holds it: the gap
     right before the draw's ENTRY BURST, the run of state sessions made inside grDrawVertexArray's
     validate (any site not in IMMEDIATE), each less than 3 us after the one before, right before
     the first packet. The ICD's own state calls (IMMEDIATE: grTexSource and friends, made by
     fxSetupFXUnits) come before the vertex work, so the burst stops at one. Capped at that gap;
     caps are counted. --w-place largest = the first version's rule: the largest gap between the
     previous draw's last vertex packet and this draw's first. W_k is NOT in the trace: it is --w-ms (ms/frame, from perf_1221/rtmodes) spread
     over all draws in proportion to bytes_k ** --w-exp; a draw that exactly repeats the previous
     draw's packet sizes (a CVA multi-pass re-draw [inferred]) gets --repeat-w times the weight.
  2. --fused-frac of W_k is removed for good (the fused kernel of fused-vertex-path.md). The rest
     goes back in front of the draw's slices. A slice is one grDrawVertexArray call of k tested
     triangles (--k, the first call --first-k). In bytes that is k * tri_b, tri_b = the frame's
     L+F packet bytes / 9,148 tested array triangles (perf_1219/rtcw counters; about 73 B); the
     vertex bytes are cut at the packet boundary nearest that target (--slice-rule nearest).
     --slice-rule floor is the first version's rule (a new slice once the open one holds --slice
     bytes, the first --first-slice); review finding 1 showed it made bigger slices than the design.
     Each slice's share (by bytes) of the work plus its overhead goes before the slice's first
     packet: overhead = --ovh-mult * (--overhead-call-cyc + --overhead-us + --overhead-tri-cyc per
     tested triangle). --slice-rule none = no interleave (the rest goes back in front of the first
     packet: today's order).
  3. --clip-policy draw leaves any draw holding an F or T packet (a clipped triangle [inferred])
     unsliced: the per-draw fallback. tri (default) slices every draw: per-triangle clipping.

A MODEL-FREE BOUND is printed too: over sliced draws, sum of min(moved W_k * (1 - first slice's
share), the draw's stall) - a draw cannot gain more than its stall, nor hide its first slice -
once with the measured stall and once with the model's.

Every number this script prints is a MODEL OUTPUT [I], except the lines marked "measured".

Usage:  python3 -B interleave_sim.py [--sweep] [options]   (see --help)
"""
import argparse
import importlib.util
import json
import os
import sys

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
EV = os.path.abspath(os.path.join(HERE, "..", "..", ".."))            # vcr-kmd/evidence
FSDIR = os.path.join(EV, "perf_1222", "glide094l_fifostat")
DEF_TRACE = os.path.join(FSDIR, "traces", "fifostat_rt_fs.bin")

# perf_1221/rtmodes/analysis.txt, ms per body frame of 9.447 ms (5,866 frames, 28,344 samples):
#   _emit_wgt0 0.218 + __mesa_x86_cliptest_points4 0.186 + _emit_wgt0t1 0.173
#   + __mesa_sse_transform_points3_general 0.173                                  = 0.750
#   + _fx_render_triangles_elts_batched 0.113 (its pointer build is per vertex too) = 0.863
W_CORE_MS = 0.750
W_WITH_LOOP_MS = 0.863
BODY_FRAME_MS = 9.447

VSITES = {("gxdraw.c", 382): "L", ("gstrip.c", 201): "F", ("gxdraw.c", 511): "T"}
ARRAY_TRIS = 9148          # ours: tested triangles a frame in arrays (perf_1219/rtcw/README.md counters)
BURST_US = 3.0             # entry burst: validate sessions < 3 us apart right before a first packet
# Glide API entries the ICD itself calls before a draw's vertex work (fxSetupFXUnits: grTexSource
# gtex.c:3045, grTexClampMode gtex.c:1135, grTexMipMapMode gtex.c:2633) or at frame level (clear
# _grBufferClear2D gglide.c:964-1107, grFlush gsst.c:3608, grBufferSwap gglide.c:2822-2912). Every
# other state site in this trace sits inside grDrawVertexArray's validate (_grValidateState,
# _grValidateTMUState, _grTex2ppc, _grChipMask, _grEnableSliCtrl, grSstOrigin from distate.c).
IMMEDIATE = {("gtex.c", 3045), ("gtex.c", 1135), ("gtex.c", 2633), ("gglide.c", 964),
             ("gglide.c", 997), ("gglide.c", 1081), ("gglide.c", 1102), ("gglide.c", 1107),
             ("gsst.c", 3608), ("gglide.c", 2822), ("gglide.c", 2836), ("gglide.c", 2857),
             ("gglide.c", 2912)}


def load_fifosim():
    spec = importlib.util.spec_from_file_location("fifosim_ro", os.path.join(FSDIR, "fifosim.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def frame_events(fs, tr, row):
    """fifosim._items with each session's site kind kept: ('s', start, dur, bytes, noend, kind)
    and ('r', end) for the reads that clamp the bus, in fifosim's order."""
    t0 = row["t0"]
    out = []
    for t, dur, a, info in tr.records(row):
        ty, fl = fs.rtype(info), fs.rflags(info)
        ts = t0 + t
        if ty == fs.T_SESSION:
            st = fs.site(tr, info)
            kind = VSITES.get(st) or ("I" if st in IMMEDIATE else "S")
            out.append((ts, 1, ("s", ts, dur, a, bool(fl & fs.F_NOEND), kind)))
        elif ty == fs.T_SWAP:
            out.append((ts + a, 0, ("r", ts + a)))
        elif ty == fs.T_LFBLOCK:
            if not (a & fs.GR_LFB_NOIDLE):
                out.append((ts + dur, 0, ("r", ts + dur)))
        elif ty in fs.READS:
            out.append((ts + dur, 0, ("r", ts + dur)))
    out.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in out]


def today_closed(evs, row, P, a, c):
    """fifosim.model_today for one frame (closed loop: the measured starts), keeping each
    session's modelled stall. Returns (per-event stall or None, total)."""
    T = row["t0"]
    sm = []
    tot = 0.0
    for it in evs:
        if it[0] == "s":
            _, s, d, B, noend, kind = it
            if noend:
                T = max(T, s) + B / P.R
                sm.append(None)
                continue
            I = a + c * B
            Tp = max(T, s) + B / P.R
            e = max(s + I, Tp - P.L / P.R)
            sm.append(e - (s + I))
            tot += e - (s + I)
            T = Tp
        else:
            if T > it[1]:
                T = it[1]
            sm.append(None)
    return sm, tot


def segment_draws(evs, split_cycles):
    """lists of event indices of vertex sessions; a draw ends at a state session or a gap of
    split_cycles or more between vertex packets"""
    draws = []
    cur = None
    last_v_end = None
    state_since = False
    for i, it in enumerate(evs):
        if it[0] != "s":
            continue
        _, s, d, B, noend, kind = it
        if kind in ("S", "I"):
            state_since = True
            continue
        if cur is None or state_since or (s - last_v_end) >= split_cycles:
            if cur is not None:
                draws.append(cur)
            cur = [i]
        else:
            cur.append(i)
        last_v_end = s + d
        state_since = False
    if cur is not None:
        draws.append(cur)
    return draws


def gaps_before(evs):
    """{session event index: CPU gap before it} - from the previous session's end, or from the
    last read's end after it, whichever is later; the frame's first session has none"""
    g = {}
    prev_end = None
    last_read = None
    for i, it in enumerate(evs):
        if it[0] == "s":
            s, d = it[1], it[2]
            if prev_end is not None:
                lim = prev_end if last_read is None else max(prev_end, last_read)
                g[i] = max(0.0, s - lim)
            prev_end = s + d
            last_read = None
        else:
            last_read = it[1]
    return g


def slice_draw(evs, dr, slice_bytes, first_slice, rule="floor"):
    """[[first event index, bytes, packets]] at packet boundaries. floor (the first version): a
    new slice once the open one holds its target. nearest (the design): a new slice before a
    packet when stopping is closer to the target than taking the packet. The first slice's target
    is first_slice, every later one slice_bytes."""
    slices = []
    acc = 0
    lim = first_slice
    for i in dr:
        b = evs[i][3]
        if not slices:
            new = True
        elif rule == "nearest":
            new = abs(acc + b - lim) > abs(acc - lim)
        else:
            new = acc >= lim
        if new:
            if slices:
                lim = slice_bytes
            slices.append([i, 0, 0])
            acc = 0
        slices[-1][1] += b
        slices[-1][2] += 1
        acc += b
    return slices


def wgap_session(evs, g, cand, burst):
    """the session whose gap holds a draw's vertex work: from the first packet (cand[-1]) walk
    back over the entry burst - validate sessions ("S"), each less than `burst` after the one
    before. An IMMEDIATE session ("I") ends the walk: the ICD makes it before the vertex work."""
    q = len(cand) - 1
    while q > 0 and g[cand[q]] < burst and evs[cand[q - 1]][5] == "S":
        q -= 1
    return cand[q]


def plan_frame(evs, draws, cfg, alpha, weights):
    """({event index: cycles added before it (negative = removed)}, per-draw facts, (adj_w,
    adj_s)): adj_w holds the vertex work taken out of a gap, adj_s what goes back before the
    slices (work share + overhead); adj is their sum. defer_sim.py needs them apart."""
    g = gaps_before(evs)
    adj_w, adj_s = {}, {}
    facts = []
    prev_last = None
    for dr, wt in zip(draws, weights):
        vbytes = sum(evs[i][3] for i in dr)
        W = alpha * wt
        has_clip = any(evs[i][5] in ("F", "T") for i in dr)
        f = {"bytes": vbytes, "W": W, "clip": has_clip, "sliced": False, "capped": 0.0,
             "first_share": 1.0, "nslices": 1, "moved": 0.0, "removed": 0.0, "wsess": None,
             "first_bytes": vbytes, "packets": len(dr), "ovh": 0.0, "tris": 0.0}
        lo = (prev_last + 1) if prev_last is not None else 0
        cand = [i for i in range(lo, dr[0] + 1) if evs[i][0] == "s" and i in g]
        prev_last = dr[-1]
        if cand:
            if cfg["w_place"] == "wgap" and cand[-1] == dr[0]:
                f["wsess"] = wgap_session(evs, g, cand, cfg["burst_cyc"])
            else:
                f["wsess"] = max(cand, key=lambda i: g[i])
        eligible = vbytes >= cfg["min_bytes"] and cand
        if cfg["clip_policy"] == "draw" and has_clip:
            eligible = False
        if not eligible:
            facts.append(f)
            continue
        best = f["wsess"]
        Wm = min(W, g[best])
        f["capped"] = W - Wm
        adj_w[best] = adj_w.get(best, 0.0) - Wm
        removed = Wm * cfg["fused_frac"]
        back = Wm - removed
        f["removed"] = removed
        if cfg["slice_rule"] == "none":
            # no interleave: what is left goes back in front of the first packet (today's order)
            adj_s[dr[0]] = adj_s.get(dr[0], 0.0) + back
            facts.append(f)
            continue
        f["sliced"] = True
        f["moved"] = back
        if cfg["slice_rule"] == "nearest":
            slices = slice_draw(evs, dr, cfg["k"] * cfg["tri_b"], cfg["first_k"] * cfg["tri_b"],
                                "nearest")
        else:
            slices = slice_draw(evs, dr, cfg["slice"], cfg["first_slice"] or cfg["slice"], "floor")
        for first, sb, npk in slices:
            tris = sb / cfg["tri_b"]
            o = cfg["ovh_mult"] * (cfg["overhead_cyc"] + cfg["overhead_tri_cyc"] * tris)
            adj_s[first] = adj_s.get(first, 0.0) + back * sb / vbytes + o
            f["ovh"] += o
            f["tris"] += tris
        f["nslices"] = len(slices)
        f["first_share"] = slices[0][1] / vbytes
        f["first_bytes"] = slices[0][1]
        facts.append(f)
    adj = dict(adj_w)
    for k, v in adj_s.items():
        adj[k] = adj.get(k, 0.0) + v
    return adj, facts, (adj_w, adj_s)


def replay_open(evs, row, P, a, c, sm_today, adj, vcut=0.0):
    """open-loop replay: each session keeps its residual. Returns (frame shift in cycles,
    modelled stall, clamps). With adj empty and vcut 0 the shift is exactly 0.
    vcut > 0 removes that fraction of every vertex packet's bytes past its 4-byte header (the
    ../bytes lever, for the composition rows only); the session's CPU cost follows I(B)."""
    T = row["t0"]
    shift = 0.0
    stall = 0.0
    clamps = 0
    for i, it in enumerate(evs):
        if it[0] == "s":
            shift += adj.get(i, 0.0)
            _, s, d, B, noend, kind = it
            B2 = B - (B - 4) * vcut if (vcut and kind in ("L", "F", "T") and B > 4) else B
            s2 = s + shift
            if noend:
                T = max(T, s2) + B2 / P.R
                continue
            I = a + c * B
            I2 = a + c * B2
            Tp = max(T, s2) + B2 / P.R
            e = max(s2 + I2, Tp - P.L / P.R)
            st = e - (s2 + I2)
            stall += st
            # the session's duration changes by its stall change and by its own CPU cost change
            shift += (st - sm_today[i]) + (I2 - I)
            T = Tp
        else:
            r2 = it[1] + shift
            if T > r2:
                T = r2
                clamps += 1
    return shift, stall, clamps


# The design: k = 10 tested triangles a call, the first call 5, cut at the nearest packet
# boundary. Overhead a call (README "The overhead a call", revised after the review):
# grDrawVertexArray 110 cycles (42,095 cycles/frame of its own profile time over >= 382 calls a
# frame counted in this trace) + loop bookkeeping 150 + kernel calls 120 + partial packets 65 =
# 445 cycles, plus the triangle walk at 15 cycles a tested triangle (10-20 assumed).
DEFAULTS = dict(w_ms=W_CORE_MS, w_exp=1.0, repeat_w=1.0, slice_rule="nearest", k=10, first_k=5,
                slice=900, first_slice=0, overhead_call_cyc=445.0, overhead_us=0.0,
                overhead_tri_cyc=15.0, ovh_mult=1.0, w_place="wgap", min_bytes=1880, split_us=3.0,
                clip_policy="tri", fused_frac=0.0, vcut=0.0)


def tested_tri_bytes(pre):
    """bytes a tested array triangle: the frames' mean L+F packet bytes / ARRAY_TRIS"""
    lf = sum(it[3] for (row, evs, draws) in pre for it in evs if it[0] == "s" and it[5] in ("L", "F"))
    return lf / len(pre) / ARRAY_TRIS


def prepare(fs, tr, rows, P, split_us):
    split_cycles = split_us * P.hz / 1e6
    pre = []
    for row in rows:
        evs = frame_events(fs, tr, row)
        draws = segment_draws(evs, split_cycles)
        pre.append((row, evs, draws))
    return pre


def prep_cfg(cfg, P, pre):
    """cfg with the derived cycle counts: overhead a call, the burst gap, bytes a tested triangle"""
    cfg = dict(cfg)
    cfg["overhead_cyc"] = cfg["overhead_call_cyc"] + cfg["overhead_us"] * P.hz / 1e6
    cfg["burst_cyc"] = BURST_US * P.hz / 1e6
    cfg["tri_b"] = tested_tri_bytes(pre)
    return cfg


def weights_alpha(pre, cfg, cyc_ms):
    """weights per draw (bytes ** w_exp, times repeat_w for an exact repeat of the previous
    draw's packet sizes) and alpha, the cycles a unit of weight, so W sums to w_ms a frame"""
    allw = []
    for (row, evs, draws) in pre:
        ws = []
        prev = None
        for dr in draws:
            seq = tuple(evs[i][3] for i in dr)
            w = float(sum(seq)) ** cfg["w_exp"]
            if prev is not None and seq == prev:
                w *= cfg["repeat_w"]
            ws.append(w)
            prev = seq
        allw.append(ws)
    alpha = cfg["w_ms"] * cyc_ms / (sum(sum(ws) for ws in allw) / len(pre))
    return allw, alpha


def run(fs, tr, rows, P, intr, cfg, pre_cache, detail=False):
    a, c, delta = intr
    cyc_ms = P.hz / 1000.0
    key = cfg["split_us"]
    if key not in pre_cache:
        pre_cache[key] = prepare(fs, tr, rows, P, key)
    pre = pre_cache[key]
    cfg = prep_cfg(cfg, P, pre)
    allw, alpha = weights_alpha(pre, cfg, cyc_ms)
    t = dict(shift=0.0, stall_today=0.0, stall_new=0.0, bound_meas=0.0, bound_model=0.0, draws=0,
             sliced=0, sliced_bytes=0, bytes=0, capped=0.0, capped_draws=0, W=0.0, moved=0.0,
             removed=0.0, clip_draws=0, clip_bytes=0, clip_stall=0.0, clip_stall_model=0.0,
             slices=0, overhead=0.0, clamps=0, exact=True, tf_sessions=0, first_bytes=0,
             sliced_packets=0, tris=0.0)
    classes = {}
    for (row, evs, draws), ws in zip(pre, allw):
        sm, sm_tot = today_closed(evs, row, P, a, c)
        adj, facts, _ = plan_frame(evs, draws, cfg, alpha, ws)
        z, _, _ = replay_open(evs, row, P, a, c, sm, {})
        if abs(z) > 1e-6:
            t["exact"] = False
        shift, st_new, cl = replay_open(evs, row, P, a, c, sm, adj, cfg.get("vcut", 0.0))
        t["shift"] += shift
        t["stall_today"] += sm_tot
        t["stall_new"] += st_new
        t["clamps"] += cl
        for dr, f in zip(draws, facts):
            mstall = sum(evs[i][2] - (a + c * evs[i][3]) - delta for i in dr if not evs[i][4])
            mstall = max(0.0, mstall)
            mod = sum(sm[i] for i in dr if sm[i] is not None)
            t["draws"] += 1
            t["bytes"] += f["bytes"]
            t["W"] += f["W"]
            t["tf_sessions"] += sum(1 for i in dr if evs[i][5] in ("F", "T"))
            if f["clip"]:
                t["clip_draws"] += 1
                t["clip_bytes"] += f["bytes"]
                t["clip_stall"] += mstall
                t["clip_stall_model"] += mod
            t["removed"] += f["removed"]
            if f["capped"] > 0:
                t["capped_draws"] += 1
            t["capped"] += f["capped"]
            if f["sliced"]:
                t["sliced"] += 1
                t["sliced_bytes"] += f["bytes"]
                t["moved"] += f["moved"]
                t["slices"] += f["nslices"]
                t["overhead"] += f["ovh"]
                t["first_bytes"] += f["first_bytes"]
                t["sliced_packets"] += f["packets"]
                t["tris"] += f["tris"]
                hid = f["moved"] * (1 - f["first_share"])
                t["bound_meas"] += min(hid, mstall)
                t["bound_model"] += min(hid, mod)
            if detail:
                k = size_class(f["bytes"])
                e = classes.setdefault(k, dict(draws=0, bytes=0, stall=0.0, stall_model=0.0, W=0.0,
                                               clip=0))
                e["draws"] += 1
                e["bytes"] += f["bytes"]
                e["stall"] += mstall
                e["stall_model"] += mod
                e["W"] += f["W"]
                e["clip"] += 1 if f["clip"] else 0
    n = len(pre)
    ms = lambda v: v / n / cyc_ms
    res = dict(cfg)
    res.pop("overhead_cyc", None)
    res.pop("burst_cyc", None)
    res["tested_tri_bytes"] = res.pop("tri_b")
    res.update({
        "frames": n,
        "gain_ms": -ms(t["shift"]),
        "fps_gain_pct": 100.0 * (BODY_FRAME_MS / (BODY_FRAME_MS + ms(t["shift"])) - 1.0),
        "stall_today_ms": ms(t["stall_today"]),
        "stall_new_ms": ms(t["stall_new"]),
        "bound_measured_ms": ms(t["bound_meas"]),
        "bound_model_ms": ms(t["bound_model"]),
        "overhead_ms": ms(t["overhead"]),
        "removed_ms": ms(t["removed"]),
        "moved_ms": ms(t["moved"]),
        "draws_per_frame": t["draws"] / n,
        "sliced_per_frame": t["sliced"] / n,
        "slices_per_frame": t["slices"] / n,
        "calls_per_frame": t["slices"] / n,
        "mean_slice_bytes": t["sliced_bytes"] / t["slices"] if t["slices"] else 0.0,
        "packets_per_slice": t["sliced_packets"] / t["slices"] if t["slices"] else 0.0,
        "mean_first_slice_bytes": t["first_bytes"] / t["sliced"] if t["sliced"] else 0.0,
        "sliced_tris_per_frame": t["tris"] / n,
        "sliced_byte_share": t["sliced_bytes"] / t["bytes"] if t["bytes"] else 0.0,
        "W_capped_ms": ms(t["capped"]),
        "capped_draws_per_frame": t["capped_draws"] / n,
        "W_total_ms": ms(t["W"]),
        "clip_draws_per_frame": t["clip_draws"] / n,
        "clip_byte_share": t["clip_bytes"] / t["bytes"] if t["bytes"] else 0.0,
        "clip_stall_measured_ms": ms(t["clip_stall"]),
        "clip_stall_model_ms": ms(t["clip_stall_model"]),
        "tf_sessions_per_frame": t["tf_sessions"] / n,
        "clamps_per_frame": t["clamps"] / n,
        "replay_exact": t["exact"],
        "vertex_bytes_per_frame": t["bytes"] / n,
    })
    if detail:
        res["classes"] = {k: dict(draws_per_frame=v["draws"] / n, kib_per_frame=v["bytes"] / n / 1024,
                                  stall_measured_ms=ms(v["stall"]), stall_model_ms=ms(v["stall_model"]),
                                  W_ms=ms(v["W"]), clip_draws_per_frame=v["clip"] / n)
                          for k, v in sorted(classes.items(), key=lambda kv: CLASS_ORDER.index(kv[0]))}
    return res


CLASS_EDGES = [(0, 940), (940, 1880), (1880, 4096), (4096, 8192), (8192, 16384), (16384, 1 << 30)]
CLASS_ORDER = [f"{lo}-{hi if hi < (1 << 30) else 'inf'}" for lo, hi in CLASS_EDGES]


def size_class(b):
    for (lo, hi), name in zip(CLASS_EDGES, CLASS_ORDER):
        if lo <= b < hi:
            return name
    return CLASS_ORDER[-1]


SWEEP = [
    # the vertex work W
    ("W = core kernels + the pointer build", dict(w_ms=W_WITH_LOOP_MS)),
    ("W = 2/3 of the core kernels", dict(w_ms=0.5)),
    ("W weighted bytes^0.7", dict(w_exp=0.7)),
    ("W weighted bytes^1.3", dict(w_exp=1.3)),
    ("repeat draws carry 0.3 of the weight", dict(repeat_w=0.3)),
    ("W out of the largest gap (first version's rule)", dict(w_place="largest")),
    # the slicing: k tested triangles a call (the first call first_k)
    ("k 5, first 5", dict(k=5)),
    ("k 8, first 5", dict(k=8)),
    ("k 15, first 5", dict(k=15)),
    ("k 20, first 5", dict(k=20)),
    ("k 40, first 5", dict(k=40)),
    ("k 10, first 10", dict(first_k=10)),
    ("k 10, first 3", dict(first_k=3)),
    # the first version's slicing, for the record (review finding 1)
    ("1st version: floor 900 B, 0.2 us flat, largest gap",
     dict(slice_rule="floor", slice=900, first_slice=0, overhead_call_cyc=0.0, overhead_tri_cyc=0.0,
          overhead_us=0.2, w_place="largest")),
    ("review: floor 450/300 B, 0.2 us flat, largest gap",
     dict(slice_rule="floor", slice=450, first_slice=300, overhead_call_cyc=0.0, overhead_tri_cyc=0.0,
          overhead_us=0.2, w_place="largest")),
    # the overhead a call (445 cycles + 15 a tested triangle = 595 at k 10, 0.30 us)
    ("overhead 0", dict(ovh_mult=0.0)),
    ("overhead x0.5", dict(ovh_mult=0.5)),
    ("overhead x1.5", dict(ovh_mult=1.5)),
    ("overhead x2", dict(ovh_mult=2.0)),
    ("overhead x3", dict(ovh_mult=3.0)),
    ("overhead x4", dict(ovh_mult=4.0)),
    ("walk 0 a triangle (today's walk already paid)", dict(overhead_tri_cyc=0.0)),
    ("walk 30 cycles a triangle", dict(overhead_tri_cyc=30.0)),
    # eligibility and draws
    ("slice every draw (min 0)", dict(min_bytes=0)),
    ("min 940 B", dict(min_bytes=940)),
    ("min 3760 B", dict(min_bytes=3760)),
    ("draw split at 2 us", dict(split_us=2.0)),
    ("draw split at 5 us", dict(split_us=5.0)),
    ("clipped draws fall back whole (per-draw policy)", dict(clip_policy="draw")),
    # the bus model
    ("bus 220 MB/s", dict(bus_mbps=220.0)),
    ("bus 240 MB/s", dict(bus_mbps=240.0)),
    ("lead 840 B", dict(lead=840.0)),
    ("lead 1040 B", dict(lead=1040.0)),
    # other levers, for scale
    ("one call per draw: no interleave, overhead only", dict(slice_rule="floor", slice=10 ** 9)),
    ("fused removes 25 %, no interleave", dict(fused_frac=0.25, slice_rule="none")),
    ("fused removes 25 %, rest interleaved", dict(fused_frac=0.25)),
    ("fused removes 50 %, no interleave", dict(fused_frac=0.5, slice_rule="none")),
    ("fused removes 50 %, rest interleaved", dict(fused_frac=0.5)),
    ("all of W removed (ceiling of any vertex-work lever)", dict(fused_frac=1.0, slice_rule="none")),
    ("one vertex dword fewer, no interleave (../bytes)", dict(vcut=4 / 32.1, slice_rule="none")),
    ("one vertex dword fewer, with the interleave", dict(vcut=4 / 32.1)),
]
GRID_K = (5, 8, 10, 15, 20, 40)
GRID_MULT = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0)


def describe(fs, tr, rows, P, intr, split_us):
    """facts from the measured timeline (no model): the draw kinds, and what happens between draws"""
    a, c, delta = intr
    cyc_us = P.hz / 1e6
    lead_cyc = P.L / P.R
    n = len(rows)
    kinds = {}
    inter = dict(n=0, total=0.0, tail=0.0, idle=0.0, short=0, state_cpu=0.0, state_n=0)
    for row in rows:
        evs = frame_events(fs, tr, row)
        draws = segment_draws(evs, split_us * cyc_us)
        for dr in draws:
            ks = set(evs[i][5] for i in dr)
            k = "L only" if ks == {"L"} else ("L + T/F" if "L" in ks else "T/F only")
            e = kinds.setdefault(k, dict(draws=0, bytes=0, stall=0.0, tf=0))
            e["draws"] += 1
            e["bytes"] += sum(evs[i][3] for i in dr)
            e["stall"] += max(0.0, sum(evs[i][2] - (a + c * evs[i][3]) - delta
                                       for i in dr if not evs[i][4]))
            e["tf"] += sum(1 for i in dr if evs[i][5] in ("F", "T"))
        for d0, d1 in zip(draws, draws[1:]):
            end = evs[d0[-1]][1] + evs[d0[-1]][2]
            start = evs[d1[0]][1]
            gap = max(0.0, start - end)
            inter["n"] += 1
            inter["total"] += gap
            inter["tail"] += min(gap, lead_cyc)
            inter["idle"] += max(0.0, gap - lead_cyc)
            inter["short"] += 1 if gap < lead_cyc else 0
        for it in evs:
            if it[0] == "s" and it[5] in ("S", "I"):
                inter["state_cpu"] += it[2]
                inter["state_n"] += 1
    tb = sum(v["bytes"] for v in kinds.values())
    ms = lambda v: v / n / (P.hz / 1000.0)
    return {
        "draw_kinds": {k: dict(draws_per_frame=v["draws"] / n, byte_share=v["bytes"] / tb,
                               stall_measured_ms=ms(v["stall"]), tf_packets_per_frame=v["tf"] / n)
                       for k, v in kinds.items()},
        "between_draws": dict(intervals_per_frame=inter["n"] / n, total_ms=ms(inter["total"]),
                              tail_overlap_ms=ms(inter["tail"]), bus_idle_ms=ms(inter["idle"]),
                              shorter_than_lead_per_frame=inter["short"] / n,
                              lead_us=lead_cyc / cyc_us,
                              state_sessions_per_frame=inter["state_n"] / n,
                              state_session_cpu_ms=ms(inter["state_cpu"])),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--trace", default=DEF_TRACE)
    ap.add_argument("--w-ms", type=float, default=DEFAULTS["w_ms"])
    ap.add_argument("--w-exp", type=float, default=DEFAULTS["w_exp"])
    ap.add_argument("--repeat-w", type=float, default=DEFAULTS["repeat_w"])
    ap.add_argument("--slice-rule", choices=("nearest", "floor", "none"), default=DEFAULTS["slice_rule"])
    ap.add_argument("--k", type=float, default=DEFAULTS["k"], help="tested triangles a call")
    ap.add_argument("--first-k", type=float, default=DEFAULTS["first_k"])
    ap.add_argument("--slice", type=int, default=DEFAULTS["slice"], help="bytes, floor rule only")
    ap.add_argument("--first-slice", type=int, default=DEFAULTS["first_slice"])
    ap.add_argument("--overhead-call-cyc", type=float, default=DEFAULTS["overhead_call_cyc"])
    ap.add_argument("--overhead-us", type=float, default=DEFAULTS["overhead_us"],
                    help="added to the per-call overhead (the first version used 0.2, no call cycles)")
    ap.add_argument("--overhead-tri-cyc", type=float, default=DEFAULTS["overhead_tri_cyc"])
    ap.add_argument("--ovh-mult", type=float, default=DEFAULTS["ovh_mult"])
    ap.add_argument("--w-place", choices=("wgap", "largest"), default=DEFAULTS["w_place"])
    ap.add_argument("--min-bytes", type=int, default=DEFAULTS["min_bytes"])
    ap.add_argument("--split-us", type=float, default=DEFAULTS["split_us"])
    ap.add_argument("--clip-policy", choices=("tri", "draw"), default=DEFAULTS["clip_policy"])
    ap.add_argument("--fused-frac", type=float, default=DEFAULTS["fused_frac"])
    ap.add_argument("--vcut", type=float, default=DEFAULTS["vcut"],
                    help="fraction of each vertex packet's bytes past its header removed (composition only)")
    ap.add_argument("--bus-mbps", type=float, default=230.0)
    ap.add_argument("--lead", type=float, default=940.0)
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    args = ap.parse_args(argv)

    fs = load_fifosim()
    tr = fs.Trace.load(args.trace)
    rows = [r for r in tr.rows if fs.usable(tr, r) is None]

    base_cfg = dict(w_ms=args.w_ms, w_exp=args.w_exp, repeat_w=args.repeat_w,
                    slice_rule=args.slice_rule, k=args.k, first_k=args.first_k, slice=args.slice,
                    first_slice=args.first_slice, overhead_call_cyc=args.overhead_call_cyc,
                    overhead_us=args.overhead_us, overhead_tri_cyc=args.overhead_tri_cyc,
                    ovh_mult=args.ovh_mult, w_place=args.w_place, min_bytes=args.min_bytes,
                    split_us=args.split_us, clip_policy=args.clip_policy,
                    fused_frac=args.fused_frac, vcut=args.vcut)

    models = {}

    def model_for(bus, lead):
        k = (bus, lead)
        if k not in models:
            P = fs.Params(tr.h["tsc_hz"], bus_mbps=bus, lead=lead)
            a, c, ncl, delta = fs.fit_intrinsic(tr, rows, P)
            models[k] = (P, (a, c, delta), ncl, {})
        return models[k]

    P, intr, ncl, cache = model_for(args.bus_mbps, args.lead)
    a, c, delta = intr
    ref = fs.model_today(tr, rows, P, intr)
    mine = [today_closed(frame_events(fs, tr, r), r, P, a, c)[1] for r in rows]
    same = all(abs(x["model_stall"] - y) < 1e-3 for x, y in zip(ref, mine))
    sc = fs.selfcheck(ref, P, 0.25)
    cyc_ms = P.hz / 1000.0

    out = {"trace": os.path.relpath(args.trace, EV), "frames": len(rows), "tsc_hz": P.hz,
           "bus_mbps": args.bus_mbps, "lead": args.lead,
           "intrinsic": {"a": a, "c": c, "delta": delta, "clean_sessions": ncl},
           "model_today_matches_fifosim": same,
           "selfcheck": {k: sc[k] for k in ("verdict", "rel_err", "frame_err")},
           "meas_stall_ms": sc["meas_stall_cycles"] / len(rows) / cyc_ms,
           "model_stall_ms": sc["model_stall_cycles"] / len(rows) / cyc_ms,
           "body_frame_ms": BODY_FRAME_MS, "runs": []}
    L = []
    L.append(f"trace {out['trace']}: {len(rows)} usable frames, TSC {P.hz/1e6:.1f} MHz, "
             f"R {args.bus_mbps:g} MB/s, L {args.lead:.0f} B")
    L.append(f"I(B) = {a:.1f} + {c:.3f}*B cycles; this replay's closed loop == fifosim.model_today: "
             f"{same}; self-check {sc['verdict']} (measured stall {out['meas_stall_ms']:.3f}, model "
             f"{out['model_stall_ms']:.3f} ms/frame)")
    L.append(f"fps column: the gain applied to the profiled body frame of {BODY_FRAME_MS} ms "
             f"({1000/BODY_FRAME_MS:.1f} fps, perf_1221/rtmodes)")

    base = run(fs, tr, rows, P, intr, base_cfg, cache, detail=True)
    out["runs"].append(dict(base, label="default"))
    L.append(f"the default row: slices of k={base_cfg['k']:g} tested triangles (first "
             f"{base_cfg['first_k']:g}), {base['tested_tri_bytes']:.1f} B a tested triangle "
             f"(L+F bytes/frame / {ARRAY_TRIS}), cut at the nearest packet boundary "
             f"[{base_cfg['slice_rule']}]; overhead {base_cfg['overhead_call_cyc']:g} cycles a call + "
             f"{base_cfg['overhead_tri_cyc']:g} a tested triangle; W out of the "
             f"{'entry-burst gap' if base_cfg['w_place'] == 'wgap' else 'largest gap'}")
    L.append("every figure in the tables below is a model output [I]")
    L.append("")
    L.append(_hdr())
    L.append(_row("default", base))
    L.append("")
    L.append(f"replay with no change reproduces every frame exactly: {base['replay_exact']}; "
             f"read clamps in the changed replay: {base['clamps_per_frame']:.2f}/frame")
    L.append(f"draws/frame {base['draws_per_frame']:.1f} (split at a state session or a gap >= "
             f"{args.split_us:g} us); vertex bytes/frame {base['vertex_bytes_per_frame']:.0f}; "
             f"W spread {base['W_total_ms']:.3f} ms/frame; capped {base['W_capped_ms']:.3f} ms in "
             f"{base['capped_draws_per_frame']:.1f} draws/frame")
    L.append(f"draws holding an F or T packet (a clipped triangle [inferred]): "
             f"{base['clip_draws_per_frame']:.1f}/frame, {100*base['clip_byte_share']:.1f} % of the "
             f"vertex bytes, {base['clip_stall_measured_ms']:.3f} ms measured / "
             f"{base['clip_stall_model_ms']:.3f} ms modelled stall; F+T packets "
             f"{base['tf_sessions_per_frame']:.1f}/frame")
    d = describe(fs, tr, rows, P, intr, args.split_us)
    out["describe"] = d
    L.append("draw kinds (measured timeline, no model):")
    for k in ("L only", "L + T/F", "T/F only"):
        v = d["draw_kinds"].get(k)
        if v:
            L.append(f"  {k:9} {v['draws_per_frame']:6.1f} draws/frame, {100*v['byte_share']:5.1f} % of the "
                     f"vertex bytes, {v['stall_measured_ms']:.3f} ms measured stall, "
                     f"{v['tf_packets_per_frame']:.1f} F/T packets/frame")
    b = d["between_draws"]
    L.append(f"between draws (measured): {b['intervals_per_frame']:.1f} intervals/frame, "
             f"{b['total_ms']:.3f} ms in all; the previous draw's tail drains in the first "
             f"{b['lead_us']:.2f} us of each: {b['tail_overlap_ms']:.3f} ms; the bus then idles "
             f"{b['bus_idle_ms']:.3f} ms; intervals shorter than the lead "
             f"{b['shorter_than_lead_per_frame']:.1f}/frame; Glide state sessions "
             f"{b['state_sessions_per_frame']:.0f}/frame, {b['state_session_cpu_ms']:.3f} ms of CPU")
    L.append("")
    L.append("per draw size class (bytes of vertex packets), per frame:")
    L.append(f"  {'class':>12} {'draws':>6} {'KiB':>6} {'stall meas':>10} {'stall model':>11} "
             f"{'W ms':>6} {'clip draws':>10}")
    for k, v in base["classes"].items():
        L.append(f"  {k:>12} {v['draws_per_frame']:6.1f} {v['kib_per_frame']:6.1f} "
                 f"{v['stall_measured_ms']:10.3f} {v['stall_model_ms']:11.3f} {v['W_ms']:6.3f} "
                 f"{v['clip_draws_per_frame']:10.1f}")

    if args.sweep:
        L.append("")
        L.append("sensitivity: one thing moved from the default row")
        L.append(_hdr())
        for label, change in SWEEP:
            cfg = dict(base_cfg)
            bus = change.get("bus_mbps", args.bus_mbps)
            lead = change.get("lead", args.lead)
            cfg.update({k: v for k, v in change.items() if k not in ("bus_mbps", "lead")})
            P2, intr2, _, cache2 = model_for(bus, lead)
            r = run(fs, tr, rows, P2, intr2, cfg, cache2)
            r["label"] = label
            r["bus_mbps"] = bus
            r["lead"] = lead
            if (bus, lead) != (args.bus_mbps, args.lead):
                # another bus model: say whether it still explains the measured stall
                sc2 = fs.selfcheck(fs.model_today(tr, rows, P2, intr2), P2, 0.25)
                r["selfcheck"] = sc2["verdict"]
                label = f"{label} [self-check {sc2['verdict']}]"
            out["runs"].append(r)
            L.append(_row(label, r))
        L.append("")
        L.append("gain ms/frame by k (tested triangles a call, first call 5) and overhead multiple "
                 "(1 = 445 cycles a call + 15 a tested triangle) [I]")
        L.append(f"  {'k':>3} {'calls/f':>7} {'slice B':>7} {'pk/sl':>5} | " +
                 " ".join(f"x{m:<5g}" for m in GRID_MULT) + " | ovh ms at x1")
        out["grid"] = []
        for k in GRID_K:
            cells = []
            r1 = None
            for m in GRID_MULT:
                cfg = dict(base_cfg, k=k, first_k=min(5, k), ovh_mult=m)
                r = run(fs, tr, rows, P, intr, cfg, cache)
                cells.append(r["gain_ms"])
                out["grid"].append(dict(k=k, ovh_mult=m, gain_ms=r["gain_ms"],
                                        fps_gain_pct=r["fps_gain_pct"], overhead_ms=r["overhead_ms"],
                                        calls_per_frame=r["calls_per_frame"],
                                        mean_slice_bytes=r["mean_slice_bytes"],
                                        packets_per_slice=r["packets_per_slice"],
                                        stall_new_ms=r["stall_new_ms"]))
                if m == 1.0:
                    r1 = r
            L.append(f"  {k:3g} {r1['calls_per_frame']:7.0f} {r1['mean_slice_bytes']:7.0f} "
                     f"{r1['packets_per_slice']:5.2f} | " + " ".join(f"{v:6.3f}" for v in cells) +
                     f" | {r1['overhead_ms']:.3f}")

    text = "\n".join(L) + "\n"
    print(text, end="")
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "rt_interleave.txt"), "w") as f:
        f.write(text)
    with open(os.path.join(args.out, "rt_interleave.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    return 0


def _hdr():
    return (f"{'case':<50} | {'gain ms':>7} {'fps':>6} | {'bound meas/model':>16} | "
            f"{'stall ms':>13} | {'draws':>5} {'calls':>5} {'slice B':>7} {'pk/sl':>5} "
            f"{'1st B':>5} | {'ovh ms':>6} {'removed':>7}")


def _row(label, r):
    return (f"{label[:50]:<50} | {r['gain_ms']:7.3f} {r['fps_gain_pct']:+5.2f}% | "
            f"{r['bound_measured_ms']:7.3f} {r['bound_model_ms']:7.3f}  | "
            f"{r['stall_today_ms']:5.3f}->{r['stall_new_ms']:5.3f} | {r['sliced_per_frame']:5.1f} "
            f"{r['calls_per_frame']:5.0f} {r['mean_slice_bytes']:7.0f} {r['packets_per_slice']:5.2f} "
            f"{r['mean_first_slice_bytes']:5.0f} | {r['overhead_ms']:6.3f} {r['removed_ms']:7.3f}")


if __name__ == "__main__":
    sys.exit(main())
