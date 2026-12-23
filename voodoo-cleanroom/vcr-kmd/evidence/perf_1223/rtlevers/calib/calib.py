#!/usr/bin/env python3
"""calib.py - calibrate the shadow FIFO's costs on P1's measured speeds, then re-run P3 (host only).

Revised 2026-12-23 after the review (README.md, "After the review", lists what changed and why).

Step 1, the replays. P1 as built (mode 2 and mode 3) is replayed on the two FIFOSTAT traces that cover a
P1 title (RtCW x16, Quake III x16) by shadowsim_calib.model_p1, over a grid of the three unknowns:
  m      cycles a byte the mirror adds to Glide's packing in the game;
  beta   cycles a copy call costs. Every P1 drain fences, so this is a FENCED call;
  lead_post  the bytes a fence leaves posted beyond the CPU (None: a fence costs no bus wait).
Two baselines for an UNTRACED off frame (the trace's hook taken out):
  A' the measured traced frame, less the hook, plus the TODAY model's extra stall without the hook;
  B  the TODAY model replayed on the same shifted timeline (model_off).
A fit is compared with its own baseline everywhere (an A' fit with A', a B fit with B).

Quake III's trace window (frames 500-599) is heavier than the timed demo: 267,342 B and 1,718.8 packets a
frame against the demo's 241,963 B and 1,691.7 (data.json). Its replayed differences are carried to the demo
by a regression over the window's 100 frames, on (1, bytes, packets), evaluated at the demo's bytes and
packets ("regBD", the main transfer). Sensitivities: on bytes only ("regB"); the review's ratios (mode 2 x
bytes 0.905, mode 3 x packets 0.984: "ratio"); regBD at the trace's own demo frames ("regBD-tr": a bound
only - the trace holds the demo's first 564 frames, the timed demo has 1,260, data.json).

Step 2, the fits: per (transfer, baseline, lead_post), (m, beta) on RtCW alone, on Quake III alone, and on
both. A joint fit passes when every residual is within max(2 se, 0.05 ms).

Step 3, the titles with no trace (CS 1.6, Quake II, Quake III x32). Mode 3 from each passing fit's replay
decomposition on each traced title: the zero-cost physics and the call term scale with packets, the m term
with bytes, each at the exposure the replay found. A control predicts each traced title from the other.
Mode 2: the stall today would need (mode 2 exposes m fully, so that sum stays additive).

Step 4, P3 again: model_shadow with the calibrated costs, the copy call at 0.2 and 1.0 beta, two site rules
(min_copy 0: a site copies what it can, the design; 512: only 512 B or more), the crossing scan, a min_copy
scan and copy calls by kind.

Step 5, the m attribution: how much of m P3 pays; refits with mode 2's measured cost reduced by u (a cost P3
would not pay); the deciding runs (P1 mode 2 at FX_GLIDE_SHADOWFIFO_CAP 16384 / 4096 / 1024 / 0) with their
predictions, and how well each run set pins m and the unfenced call cost.

Writes calib.json and calib.txt beside itself.
"""
import itertools
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import shadowsim_calib as C        # noqa: E402
import data as D                   # noqa: E402

TR = os.path.join(D.EV, "perf_1222", "glide094l_fifostat", "traces")
BUS_MBPS, LEAD = 230.0, 940.0
COPY_MBPS = 3746.4                 # ringcost costs.json, mov, 896 B slices, cached destination
SITE_CYCLES = 34.9                 # ringcost's site stand-in
M_GRID = [0.0, 1.0, 2.0, 3.0]
B_GRID = [0.0, 200.0, 400.0, 600.0]
LP_GRID = [None, 684.0, 556.0, 428.0]   # lead_post: 940 less 256, 384, 512 B in the CPU (4-8 lines)
TRACE_FOR = {"rt16": "rt", "q3_16": "q3"}
ICD = {"rt": 2.04 / 9.45, "q3": 0.163, "tse": 4.5 / 20.2}
SE_FLOOR = 0.02                    # ms: what a replay of 100 frames leaves out, at the least [I]
XFORMS = ("regBD", "regB", "ratio", "regBD-tr")
XF_MAIN = "regBD"
MIN_COPY = (0.0, 512.0)            # P3 site rule: the design (0) and a batched one (512 B)
FRACS = (0.2, 1.0)                 # the P3 copy call as a share of the fitted (fenced) beta
U_GRID = (-0.1, 0.1, 0.2, 0.3)     # ms of mode-2 cost that P3 would not pay (finding 4); u < 0: a mode-2 cost the model over-counts
CAPS = (16384, 4096, 1024, 0)      # the deciding runs: FX_GLIDE_SHADOWFIFO_CAP, P1 mode 2
CALL_SCAN = (0, 100, 200, 300, 400, 500, 600, 800, 1000, 1200, 1500, 2000)
MC_SCAN = (0, 128, 256, 384, 512, 640, 768, 896, 1024)
KINDS = ("trickled", "icd", "forced", "drained", "through", "unlock_drained")
OTHER = {"A'": "B", "B": "A'"}
SE_RUN = {"q3": 0.007, "rt": 0.05}  # ms: the se of a new P1-style difference (P1's d2 se) [I]


def load(name):
    tr = C.Trace.load(os.path.join(TR, f"fifostat_{name}_fs.bin"))
    P = C.Params(tr.h["tsc_hz"], BUS_MBPS, LEAD, 0, COPY_MBPS, 0, 0)
    rows, intr, summ = C.calib_frames(tr, P)
    meas = P.ms(sum(r["cycles"] for r in rows) / len(rows))
    hook = float(tr.h["hook_cycles"])
    nh = sum(r["sessions"] + r["empty"] for r in rows) / len(rows)
    return {"tr": tr, "P": P, "rows": rows, "intr": intr, "summ": summ, "meas": meas, "hook": hook,
            "hook_ms": P.ms(hook * nh), "B": sum(r["bytes"] for r in rows) / len(rows),
            "D": sum(r["sessions"] for r in rows) / len(rows)}


def sp(hook=0.0, m=0.0, beta=0.0, lp=None, cap=16384, **kw):
    return C.ShadowParams(cap=cap, miss_cpb=m, site_cycles=kw.pop("site", 0.0), call_cycles=beta,
                          hook_cut=hook, lead_post=lp, fence_sync=True, **kw)


def baselines(t):
    """the untraced off frame, mean and per frame: A' (measured, hook out, the model's extra stall in)
    and B (the model)"""
    P = t["P"]
    off0 = C.model_off(t["tr"], t["rows"], P, t["intr"], sp())
    offh = C.model_off(t["tr"], t["rows"], P, t["intr"], sp(hook=t["hook"]))
    s0, s0h = C.mean_ms(P, off0, "stall"), C.mean_ms(P, offh, "stall")
    pfA = np.array([P.ms(r["cycles"] - t["hook"] * (r["sessions"] + r["empty"]) + (h["stall"] - o["stall"]))
                    for r, h, o in zip(t["rows"], offh, off0)])
    pfB = np.array([P.ms(h["frame_b"]) for h in offh])
    b = {"A'": t["meas"] - t["hook_ms"] + (s0h - s0), "B": C.mean_ms(P, offh),
         "model_off_traced": C.mean_ms(P, off0), "model_stall_traced": s0, "model_stall_untraced": s0h,
         "meas_traced": t["meas"], "meas_stall_traced": t["summ"]["today"]["stall_ms"], "hook_ms": t["hook_ms"],
         "per_frame_mean_check": {"A'": float(pfA.mean()), "B": float(pfB.mean())}}
    return b, {"A'": pfA, "B": pfB}


def grid(t, keep_pf=False):
    """{(lp, mode, m, beta): P1 frame ms, the hook taken out}; per-frame arrays too when asked"""
    P = t["P"]
    out, pf = {}, {}
    for lp, mode, m, b in itertools.product(LP_GRID, (2, 3), M_GRID, B_GRID):
        fr = C.model_p1(t["tr"], t["rows"], P, t["intr"], sp(t["hook"], m, b, lp), mode)
        out[(lp, mode, m, b)] = C.mean_ms(P, fr)
        if keep_pf:
            pf[(lp, mode, m, b)] = np.array([P.ms(f["frame_b"]) for f in fr])
        if m == 0.0 and b == 0.0:
            out[("parts", lp, mode)] = {k: C.mean_ms(P, fr, k) for k in
                                        ("stall", "copy", "fence_stall", "read_wait", "mr_extra", "removed",
                                         "hook")}
            out[("parts", lp, mode)]["events"] = {k: sum(f[k] for f in fr) / len(fr) for k in
                                                  ("forced_n", "packet_n", "drain_n", "fence_n")}
    return out, pf


class Xfer:
    """Quake III's window -> the timed demo. Each transfer is linear in the per-frame differences, so it
    is a weight vector over the window's frames (and commutes with the grid's interpolation)."""

    def __init__(self, t, demo_log, demo_trace):
        self.Bf = np.array([r["bytes"] for r in t["rows"]], float)
        self.Df = np.array([r["sessions"] for r in t["rows"]], float)
        self.Bw, self.Dw = float(self.Bf.mean()), float(self.Df.mean())
        one = np.ones_like(self.Bf)
        self.X2 = np.column_stack([one, self.Bf, self.Df])
        self.X1 = np.column_stack([one, self.Bf])
        p2, p1 = np.linalg.pinv(self.X2), np.linalg.pinv(self.X1)
        (Bd, Dd), (Bt, Dt) = demo_log, demo_trace
        n = len(self.Bf)
        self.w = {"regBD": np.array([1.0, Bd, Dd]) @ p2,
                  "regB": np.array([1.0, Bd]) @ p1,
                  "regBD-tr": np.array([1.0, Bt, Dt]) @ p2,
                  ("ratio", 2): np.full(n, Bd / self.Bw / n),
                  ("ratio", 3): np.full(n, Dd / self.Dw / n)}

    def weights(self, xf, mode):
        return self.w[(xf, mode)] if xf == "ratio" else self.w[xf]

    def __call__(self, d, xf, mode):
        return float(self.weights(xf, mode) @ d)

    def rms(self, d):
        """the regressions' residual rms (ms) on one per-frame difference"""
        out = {}
        for k, X in (("regBD", self.X2), ("regB", self.X1)):
            c = np.linalg.lstsq(X, d, rcond=None)[0]
            out[k] = float(np.sqrt(np.mean((d - X @ c) ** 2)))
        return out


def interp(g, lp, mode, m, b):
    """bilinear in (m, beta) on the grid; linear extrapolation past its ends"""
    def bracket(xs, x):
        i = max(0, min(len(xs) - 2, sum(1 for v in xs if v <= x) - 1))
        return xs[i], xs[i + 1]
    m0, m1 = bracket(M_GRID, m)
    b0, b1 = bracket(B_GRID, b)
    fm = (m - m0) / (m1 - m0)
    fb = (b - b0) / (b1 - b0)
    v = lambda mm, bb: g[(lp, mode, mm, bb)]
    return ((1 - fm) * (1 - fb) * v(m0, b0) + fm * (1 - fb) * v(m1, b0) + (1 - fm) * fb * v(m0, b1)
            + fm * fb * v(m1, b1))


def interp_arr(g, lp, mode, ms, bs):
    """interp on arrays: ms (I,) x bs (J,) -> (I, J), the same brackets and extrapolation"""
    MG, BG = np.array(M_GRID), np.array(B_GRID)
    V = np.array([[g[(lp, mode, mm, bb)] for bb in B_GRID] for mm in M_GRID])
    im = np.clip(np.searchsorted(MG, ms, side="right") - 1, 0, len(MG) - 2)
    ib = np.clip(np.searchsorted(BG, bs, side="right") - 1, 0, len(BG) - 2)
    fm = ((ms - MG[im]) / (MG[im + 1] - MG[im]))[:, None]
    fb = ((bs - BG[ib]) / (BG[ib + 1] - BG[ib]))[None, :]
    return ((1 - fm) * (1 - fb) * V[np.ix_(im, ib)] + fm * (1 - fb) * V[np.ix_(im + 1, ib)]
            + (1 - fm) * fb * V[np.ix_(im, ib + 1)] + fm * fb * V[np.ix_(im + 1, ib + 1)])


class Model:
    """the fitted quantities: rt's grid less its baseline; Quake III's grid transferred to the demo"""

    def __init__(self, G, GQ, base):
        self.G, self.GQ, self.base = G, GQ, base
        self.rt = {bk: {k: v - base["rt"][bk] for k, v in G["rt"].items() if k[0] != "parts"} for bk in ("A'", "B")}

    def g(self, title, xf, bk):
        return self.rt[bk] if title == "rt16" else self.GQ[(xf, bk)]

    def predict(self, xf, bk, lp, m, b):
        out = {}
        for title in TRACE_FOR:
            g = self.g(title, xf, bk)
            for md in (2, 3):
                out[(title, md)] = interp(g, lp, md, m, b)
        return out

    def solve(self, xf, bk, lp, meas, titles):
        """least squares over (m, beta): a coarse grid (m 0-4 by 0.05, beta 0-1000 by 10), then a local
        refinement"""
        ms = np.arange(0, 81) * 0.05
        bs = np.arange(0, 101) * 10.0
        cost = np.zeros((len(ms), len(bs)))
        for title in titles:
            g = self.g(title, xf, bk)
            for md in (2, 3):
                mu, se = meas[title][md]
                cost += ((interp_arr(g, lp, md, ms, bs) - mu) / se) ** 2
        i, j = np.unravel_index(np.argmin(cost), cost.shape)
        c, m, b = float(cost[i, j]), float(ms[i]), float(bs[j])

        def cf(mm, bb):
            p = self.predict(xf, bk, lp, mm, bb)
            return sum(((p[(t, md)] - meas[t][md][0]) / meas[t][md][1]) ** 2 for t in titles for md in (2, 3))
        for step_m, step_b in ((0.025, 5.0), (0.0125, 2.5)):
            for _ in range(3):
                for dm, db in itertools.product((-step_m, 0, step_m), (-step_b, 0, step_b)):
                    mm, bb = max(0.0, m + dm), max(0.0, b + db)
                    cc = cf(mm, bb)
                    if cc < c:
                        c, m, b = cc, mm, bb
        return c, m, b


def within(resid, meas):
    return all(abs(v) <= max(2 * meas[k.split()[0]][int(k[-1])][1], 0.05) for k, v in resid.items())


def fmt_c(x):
    return x if isinstance(x, str) else f"{x:.0f}"


def main():
    t0 = time.time()
    dd = D.build()
    T = dd["titles"]
    traced = {n: load(n) for n in ("rt", "q3")}
    base, base_pf = {}, {}
    for n, t in traced.items():
        base[n], base_pf[n] = baselines(t)
    G, Gpf = {}, {}
    for n, t in traced.items():
        G[n], Gpf[n] = grid(t, keep_pf=(n == "q3"))
    demo_log = (T["q3_16"]["B"]["mid"], T["q3_16"]["D"]["mid"])
    demo_tr = (T["q3_16"]["B"]["trace_demo_mean"], T["q3_16"]["D"]["trace_demo_mean"])
    X = Xfer(traced["q3"], demo_log, demo_tr)
    GQ = {}
    for xf, bk in itertools.product(XFORMS, ("A'", "B")):
        GQ[(xf, bk)] = {k: X(v - base_pf["q3"][bk], xf, k[1]) for k, v in Gpf["q3"].items()}
    M = Model(G, GQ, base)
    meas = {t: {2: (T[t]["d2_ms"], max(T[t]["d2_se"], SE_FLOOR)), 3: (T[t]["d3_ms"], max(T[t]["d3_se"], SE_FLOOR))}
            for t in T}
    spread = {t: max(1000.0 / f for f in T[t]["fps"]["m0"]) - min(1000.0 / f for f in T[t]["fps"]["m0"]) for t in T}
    hz = traced["rt"]["P"].hz
    res = {"inputs": {"bus_mbps": BUS_MBPS, "lead": LEAD, "copy_mbps": COPY_MBPS, "m_grid": M_GRID,
                      "beta_grid": B_GRID, "lead_post_grid": LP_GRID, "xforms": XFORMS, "xf_main": XF_MAIN,
                      "min_copy": MIN_COPY, "fracs": FRACS, "se_floor_ms": SE_FLOOR, "demo_log": demo_log,
                      "demo_trace": demo_tr, "window": (X.Bw, X.Dw)},
           "baselines": base, "physics": {}, "fits": [], "untraced": {}, "p3": []}
    lines = []
    w = lines.append
    w("# calib.txt - generated by calib.py (host only; no box contact). Revised after the review, 2026-12-23.")
    w(f"bus {BUS_MBPS:.0f} MB/s, lead {LEAD:.0f} B, copy {COPY_MBPS} MB/s, tsc {hz / 1e6:.2f} MHz")
    w("")
    w("## Measured (P1 gate, perf_1223/glide094m_shadow; frame ms = 1000/fps per run)")
    w("title   m0 ms (sd)        m2-m0 (se)       m3-m0 (se)       m0 spread ms  B/frame            D/frame")
    for t, e in T.items():
        w(f"{t:6s}  {e['frame_ms']['m0']['mean']:.3f} ({e['frame_ms']['m0']['sd']:.3f})  "
          f"{e['d2_ms']:+.3f} ({e['d2_se']:.3f})  {e['d3_ms']:+.3f} ({e['d3_se']:.3f})  {spread[t]:.3f}       "
          f"{e['B']['lo']:.0f}-{e['B']['hi']:.0f}  {e['D']['lo']:.0f}-{e['D']['hi']:.0f}")
    w("")
    w("## Baselines (untraced off frame, ms)")
    for n, b in base.items():
        w(f"{n}: measured traced {b['meas_traced']:.4f} (stall {b['meas_stall_traced']:.4f}); hook {b['hook_ms']:.4f}; "
          f"model stall traced {b['model_stall_traced']:.4f} -> untraced {b['model_stall_untraced']:.4f}; "
          f"A' {b[chr(65) + chr(39)]:.4f}, B {b['B']:.4f} (per-frame means {b['per_frame_mean_check'][chr(65) + chr(39)]:.4f}, "
          f"{b['per_frame_mean_check']['B']:.4f})")
    # ---- the Quake III transfer
    w("")
    w("## Quake III: the trace window carried to the timed demo")
    bd = X.Bf / X.Df
    w(f"window means {X.Bw:.1f} B, {X.Dw:.2f} packets ({X.Bw / X.Dw:.1f} B a packet); per frame {X.Bf.min():.0f}-"
      f"{X.Bf.max():.0f} B, {X.Df.min():.0f}-{X.Df.max():.0f} packets; corr(B, D) {np.corrcoef(X.Bf, X.Df)[0, 1]:.3f}; "
      f"B/D per frame {bd.min():.1f}-{bd.max():.1f} (10th-90th pct {np.percentile(bd, 10):.1f}-{np.percentile(bd, 90):.1f})")
    w(f"demo (logs) {demo_log[0]:.0f} B, {demo_log[1]:.1f} packets ({demo_log[0] / demo_log[1]:.1f} B a packet): "
      f"ratios {demo_log[0] / X.Bw:.3f} (bytes), {demo_log[1] / X.Dw:.3f} (packets)")
    w(f"demo (the trace's own demo frames: its {dd['trace_splits']['q3']['demo_frames_in_trace']} frames are the start "
      f"of the timed demo's {T['q3_16']['frames_timed']} only, a bound) {demo_tr[0]:.0f} B, {demo_tr[1]:.1f} packets: ratios "
      f"{demo_tr[0] / X.Bw:.3f}, {demo_tr[1] / X.Dw:.3f}")
    w("demo / window mean of the replayed difference, at four grid nodes (lp, mode, m, beta), each transfer:")
    nodes = ((556.0, 2, 1.0, 400.0), (556.0, 3, 1.0, 400.0), (None, 3, 1.0, 600.0), (428.0, 3, 2.0, 600.0))
    tdiag = {}
    for xf, bk in itertools.product(XFORMS, ("A'", "B")):
        r = []
        for key in nodes:
            d = Gpf["q3"][key] - base_pf["q3"][bk]
            r.append(GQ[(xf, bk)][key] / float(d.mean()))
        tdiag[f"{xf} {bk}"] = r
        w(f"  {xf:8s} {bk:2s}: " + "  ".join(f"m{k[1]} lp{k[0]} m{k[2]:g} b{k[3]:g}: {v:.3f}" for k, v in zip(nodes, r)))
    rr = {bk: [X.rms(Gpf["q3"][key] - base_pf["q3"][bk]) for key in nodes] for bk in ("A'", "B")}
    for bk in ("A'", "B"):
        w(f"  regression residual rms (ms) {bk:2s}: " + "  ".join(
            f"m{k[1]}: bytes+packets {v['regBD']:.4f}, bytes only {v['regB']:.4f}" for k, v in zip(nodes, rr[bk])))
    res["q3_transfer"] = {"ratio_at_nodes": tdiag, "nodes": [list(map(str, k)) for k in nodes],
                          "rms": {bk: v for bk, v in rr.items()}, "bd_pct10_90": [float(np.percentile(bd, 10)),
                                                                                  float(np.percentile(bd, 90))]}
    # ---- physics
    w("")
    w("## Physics: P1 replayed with zero mirror costs (m = 0, beta = 0), difference from each baseline, ms")
    w("   (rt: the trace's frames; q3: the window as replayed, then carried to the demo by regBD)")
    for n in traced:
        for lp in LP_GRID:
            for mode in (2, 3):
                v = G[n][(lp, mode, 0.0, 0.0)]
                parts = G[n][("parts", lp, mode)]
                key = f"{n} m{mode} lead_post {lp}"
                e = {"A'": v - base[n]["A'"], "B": v - base[n]["B"], "parts": parts}
                extra = ""
                if n == "q3":
                    e["demo_regBD"] = {bk: GQ[("regBD", bk)][(lp, mode, 0.0, 0.0)] for bk in ("A'", "B")}
                    extra = f"  demo (regBD) A' {e['demo_regBD'][chr(65) + chr(39)]:+.3f}  B {e['demo_regBD']['B']:+.3f}"
                res["physics"][key] = e
                w(f"{key:28s} A' {e[chr(65) + chr(39)]:+.3f}  B {e['B']:+.3f}{extra}   (stall {parts['stall']:.3f}, "
                  f"copy {parts['copy']:.3f}, fence {parts['fence_stall']:.3f}, removed {parts['removed']:.3f}; "
                  f"copies/frame forced {parts['events']['forced_n']:.1f}, packet {parts['events']['packet_n']:.0f}, "
                  f"sync {parts['events']['drain_n']:.1f})")
    # ---- step 2: the fits
    w("")
    w("## Fits of (m cycles/B, beta cycles/call); residual = predicted - measured (ms). A fit uses its own baseline.")
    w("xform    base lead_post fit_on         m     beta  | resid rt m2   rt m3   q3 m2   q3 m3 (ms) | held-out max |sigma| | pass")
    for xf, bk, lp in itertools.product(XFORMS, ("A'", "B"), LP_GRID):
        for fit_on in (("rt16",), ("q3_16",), ("rt16", "q3_16")):
            c, m, b = M.solve(xf, bk, lp, meas, fit_on)
            p = M.predict(xf, bk, lp, m, b)
            resid = {f"{t} m{md}": p[(t, md)] - meas[t][md][0] for t in TRACE_FOR for md in (2, 3)}
            sig = {k: v / meas[k.split()[0]][int(k[-1])][1] for k, v in resid.items()}
            held = [k for k in resid if k.split()[0] not in fit_on]
            ent = {"xform": xf, "baseline": bk, "lead_post": lp, "fit_on": list(fit_on), "m": m, "beta": b,
                   "chi2": c, "pred": {f"{t} m{md}": v for (t, md), v in p.items()}, "resid": resid,
                   "resid_sigma": sig, "held_out": held,
                   "held_out_max_sigma": max((abs(sig[k]) for k in held), default=None),
                   "all_max_abs_ms": max(abs(v) for v in resid.values()),
                   "pass": len(fit_on) == 2 and within(resid, meas), "beta_at_edge": b >= 1000.0}
            res["fits"].append(ent)
            r = resid
            w(f"{xf:8s} {bk:2s}  {str(lp):5s}  {'+'.join(fit_on):12s} {m:5.2f} {b:6.0f}  | {r['rt16 m2']:+.3f} "
              f"{r['rt16 m3']:+.3f} {r['q3_16 m2']:+.3f} {r['q3_16 m3']:+.3f} | "
              f"{('%.1f' % ent['held_out_max_sigma']) if ent['held_out_max_sigma'] is not None else '-':>5s} | "
              f"{'pass' if ent['pass'] else ''}")
    passing = {xf: [e for e in res["fits"] if e["xform"] == xf and e["pass"]] for xf in XFORMS}
    res["passing_joint_fits"] = {xf: [{k: e[k] for k in ("xform", "baseline", "lead_post", "m", "beta")} for e in v]
                                 for xf, v in passing.items()}
    w("")
    for xf in XFORMS:
        w(f"{xf}: {len(passing[xf])} of 8 joint fits pass: " + "; ".join(
            f"{e['baseline']} lp {e['lead_post']}: m {e['m']:.2f}, beta {e['beta']:.0f}" for e in passing[xf]))
    # hold-out summary
    w("")
    w("## Hold-out: fit on one title (an exact fit), the other title's residuals (ms), ranges over lead_post")
    hold = {}
    for xf, bk in itertools.product(XFORMS, ("A'", "B")):
        for on, other in (("rt16", "q3_16"), ("q3_16", "rt16")):
            es = [e for e in res["fits"] if e["xform"] == xf and e["baseline"] == bk and e["fit_on"] == [on]]
            r2 = [e["resid"][f"{other} m2"] for e in es]
            r3 = [e["resid"][f"{other} m3"] for e in es]
            hold[f"{xf} {bk} fit {on}"] = {"m2": [min(r2), max(r2)], "m3": [min(r3), max(r3)]}
            w(f"  {xf:8s} {bk:2s} fit on {on:5s} -> {other:5s}: m2 {min(r2):+.3f} .. {max(r2):+.3f}, "
              f"m3 {min(r3):+.3f} .. {max(r3):+.3f}")
    res["holdout_summary"] = hold
    main_fits = passing[XF_MAIN] or [min((e for e in res["fits"] if e["xform"] == XF_MAIN and len(e["fit_on"]) == 2),
                                         key=lambda e: e["chi2"])]
    # ---- step 3: the untraced titles
    w("")
    w("## Titles with no trace. Mode 3: each passing (regBD) fit's replay decomposition, per traced title n,")
    w("## scaled by the title's packets (physics + call term) and bytes (m term): (phys_n + call_n) * D/D_n + mterm_n * B/B_n")
    dec_traces = {"rt": (traced["rt"]["B"], traced["rt"]["D"]), "q3": demo_log}

    def decomp(e):
        out = {}
        for n, title in (("rt", "rt16"), ("q3", "q3_16")):
            g = M.g(title, XF_MAIN, e["baseline"])
            lp = e["lead_post"]
            phys = interp(g, lp, 3, 0.0, 0.0)
            mt = interp(g, lp, 3, e["m"], 0.0) - phys
            ct = interp(g, lp, 3, e["m"], e["beta"]) - interp(g, lp, 3, e["m"], 0.0)
            Bn, Dn = dec_traces[n]
            out[n] = {"phys": phys, "mterm": mt, "callterm": ct, "B": Bn, "D": Dn,
                      "m_exposed": mt / (e["m"] * Bn * 1e3 / hz) if e["m"] else None,
                      "call_exposed": ct / (e["beta"] * Dn * 1e3 / hz) if e["beta"] else None,
                      "m2_m_exposed": ((interp(g, lp, 2, e["m"], 0.0) - interp(g, lp, 2, 0.0, 0.0))
                                       / (e["m"] * Bn * 1e3 / hz)) if e["m"] else None,
                      "m2_call_exposed": ((interp(g, lp, 2, e["m"], e["beta"]) - interp(g, lp, 2, e["m"], 0.0))
                                          / (e["beta"] * Dn * 1e3 / hz)) if e["beta"] else None}
        return out

    def from_dec(dc, Bt, Dt):
        return (dc["phys"] + dc["callterm"]) * Dt / dc["D"] + dc["mterm"] * Bt / dc["B"]

    res["exposure"] = []
    for e in main_fits:
        dc = decomp(e)
        tag = f"{e['baseline']} lp {e['lead_post']} m {e['m']:.2f} beta {e['beta']:.0f}"
        res["exposure"].append({"fit": tag, "dec": dc})
        w(f"  fit {tag}:")
        for n in ("rt", "q3"):
            d_ = dc[n]
            w(f"    {n}: phys {d_['phys']:+.3f}, m term {d_['mterm']:+.3f} ({100 * d_['m_exposed']:.0f} % of m*B; "
              f"mode 2: {100 * d_['m2_m_exposed']:.0f} %), call term {d_['callterm']:+.3f} ({100 * d_['call_exposed']:.0f} % "
              f"of beta*D; mode 2: {100 * d_['m2_call_exposed']:.0f} %)")
        # control: each traced title from the other
        crt = from_dec(dc["q3"], T["rt16"]["B"]["mid"], T["rt16"]["D"]["mid"])
        cq3 = from_dec(dc["rt"], *demo_log)
        w(f"    control: RtCW from Quake III's terms {crt:+.3f} (measured {T['rt16']['d3_ms']:+.3f}, "
          f"{crt - T['rt16']['d3_ms']:+.3f}); Quake III from RtCW's {cq3:+.3f} (measured {T['q3_16']['d3_ms']:+.3f}, "
          f"{cq3 - T['q3_16']['d3_ms']:+.3f})")
        # the old additive formula on the traced titles, for the record (finding 2)
        pp = [dc[n]["phys"] / dc[n]["D"] for n in ("rt", "q3")]
        add = {title: (min(pp) * Dt + (e["m"] * Bt + e["beta"] * Dt) * 1e3 / hz,
                       max(pp) * Dt + (e["m"] * Bt + e["beta"] * Dt) * 1e3 / hz)
               for title, (Bt, Dt) in (("rt16", (T["rt16"]["B"]["mid"], T["rt16"]["D"]["mid"])), ("q3_16", demo_log))}
        w(f"    the pre-review additive formula on the traced titles: RtCW {add['rt16'][0]:+.3f}..{add['rt16'][1]:+.3f}, "
          f"Quake III {add['q3_16'][0]:+.3f}..{add['q3_16'][1]:+.3f}")
        res["exposure"][-1].update({"control": {"rt16_from_q3": crt, "q3_16_from_rt": cq3}, "additive_old": add})
        for t in ("cs", "q2", "q3_32"):
            Bt, Dt = T[t]["B"], T[t]["D"]
            vals = [from_dec(dc[n], Bt[k], Dt[k]) for n in ("rt", "q3") for k in ("lo", "hi")]
            lo, hi = min(vals), max(vals)
            ev = T[t]["m2_events_per_frame"]
            per = T[t]["m2_bytes_per_event"]

            def s0_needed(Bx):
                # mode 2 [I]: a copy of n >= L bytes leaves L hidden behind the CPU, so the copies stall about
                # (B - N L) / R, N the copies of L or more a frame (cap copies scale with B, sync drains stay);
                # mode 2 exposes m fully in both replays, so m2 - m0 = that + m B - S0, S0 today's stall
                nn = ev.get("d_cap", 0.0) * Bx / Bt["mid"] + sum(v for k, v in ev.items()
                                                                 if k != "d_cap" and per[k] >= LEAD)
                ser = max(0.0, Bx - nn * LEAD) / (BUS_MBPS * 1e3)
                return ser + e["m"] * Bx * 1e3 / hz - T[t]["d2_ms"]
            s_lo, s_hi = s0_needed(Bt["lo"]), s0_needed(Bt["hi"])
            key = f"{t} ({tag})"
            res["untraced"][key] = {"m3_pred": [lo, hi], "m3_meas": T[t]["d3_ms"], "m3_se": T[t]["d3_se"],
                                    "m2_today_stall_needed": [min(s_lo, s_hi), max(s_lo, s_hi)],
                                    "m2_meas": T[t]["d2_ms"]}
            w(f"    {t:6s} m3 predicted {lo:+.3f} .. {hi:+.3f}, measured {T[t]['d3_ms']:+.3f} ({T[t]['d3_se']:.3f}); "
              f"m2: today's stall would have to be {min(s_lo, s_hi):+.3f} to {max(s_lo, s_hi):+.3f} ms")
    # ---- step 4: P3
    w("")
    w("## P3 with the calibrated costs (aliased mirror, the design's 16 KB cap). Rates against the fit's OWN")
    w("## baseline ('own'); the other baseline in brackets. Copy calls a frame by kind; mean bytes a call.")
    sites_cache = {}
    tr3 = dict(traced)
    tr3["tse"] = load("tse")
    base["tse"], base_pf["tse"] = baselines(tr3["tse"])

    def sites(name, pl):
        if pl == "P2":
            return None
        if (name, pl) not in sites_cache:
            t = tr3[name]
            sites_cache[(name, pl)] = C.placement_sites(t["tr"], t["rows"], t["P"], pl, ICD[name])[0]
        return sites_cache[(name, pl)]

    def p3(name, m, call, lp, mc, pl, orig=False):
        t = tr3[name]
        P = t["P"]
        S = C.ShadowParams(cap=16384, miss_cpb=m, site_cycles=SITE_CYCLES, call_cycles=call, hook_cut=t["hook"],
                           lead_post=lp, fence_sync=not orig, min_copy=mc)
        fr = C.model_shadow(t["tr"], t["rows"], P, t["intr"], S, sites(name, pl))
        n = len(fr)
        cnt = {k: sum(x["n_" + k] for x in fr) / n for k in KINDS}
        byt = {k: sum(x[k] for x in fr) / n for k in KINDS}
        return {"frame_ms": C.mean_ms(P, fr), "calls_n": cnt, "bytes": byt,
                "parts": {k: C.mean_ms(P, fr, k) for k in ("stall", "copy", "miss", "book", "calls", "fence_stall",
                                                            "read_wait", "mr_extra", "removed", "hook")}}

    def rate(name, bk, f):
        return 100.0 * (base[name][bk] / f - 1.0)

    def fit_sets(fits_, cls):
        out = []
        for e in fits_:
            for frac in FRACS:
                for mc in MIN_COPY:
                    out.append({"cls": cls, "xform": e["xform"], "baseline": e["baseline"], "lp": e["lead_post"],
                                "m": e["m"], "beta": e["beta"], "frac": frac, "call": frac * e["beta"], "mc": mc})
        return out
    seen = {(e["baseline"], e["lead_post"], round(e["m"], 3), round(e["beta"], 1)) for e in main_fits}
    sens_fits = []
    for xf in XFORMS[1:]:
        for e in passing[xf]:
            k = (e["baseline"], e["lead_post"], round(e["m"], 3), round(e["beta"], 1))
            if k not in seen:
                seen.add(k)
                sens_fits.append(e)
    jobs = []
    for s in fit_sets(main_fits, "main"):
        for pl in ("P2", "sparse", "spread:2", "spread:4", "spread:8"):
            jobs.append(("rt", pl, s))
        for name in ("q3", "tse"):
            jobs.append((name, "sparse", s))
    for s in fit_sets(sens_fits, "sens"):
        jobs.append(("rt", "sparse", s))
    for name, pls in (("rt", ("P2", "sparse", "spread:2", "spread:4", "spread:8")), ("q3", ("sparse",)),
                      ("tse", ("sparse",))):
        for pl in pls:
            jobs.append((name, pl, {"cls": "orig", "xform": "-", "baseline": "-", "lp": None, "m": 0.0195,
                                    "beta": 0.0, "frac": 0.0, "call": 0.0, "mc": 0.0}))
    w("trace cls  xform    base lp    m     call  min  placement  frame ms  rate own (other)  | calls: trickle icd forced "
      "drain (B a call: trickle icd) | stall copy miss calls fence")
    for name, pl, s in jobs:
        r = p3(name, s["m"], s["call"], s["lp"], s["mc"], pl, orig=(s["cls"] == "orig"))
        f = r["frame_ms"]
        if s["cls"] == "orig":
            ro, rx = rate(name, "A'", f), rate(name, "B", f)
        else:
            ro, rx = rate(name, s["baseline"], f), rate(name, OTHER[s["baseline"]], f)
        ent = dict(s, trace=name, placement=pl, frame_ms=f, rate_own=ro, rate_other=rx,
                   rate_A=rate(name, "A'", f), rate_B=rate(name, "B", f), **{k: r[k] for k in ("calls_n", "bytes", "parts")})
        res["p3"].append(ent)
        cn, by, pa = r["calls_n"], r["bytes"], r["parts"]
        bpc = lambda k: by[k] / cn[k] if cn[k] else 0.0
        w(f"{name:3s}   {s['cls']:4s} {s['xform']:8s} {s['baseline']:2s} {str(s['lp']):5s} {s['m']:.2f} {s['call']:5.0f} "
          f"{s['mc']:4.0f} {pl:9s} {f:8.3f}  {ro:+6.1f} ({rx:+6.1f})  | {cn['trickled']:6.0f} {cn['icd']:5.0f} "
          f"{cn['forced']:5.1f} {cn['drained'] + cn['unlock_drained'] + cn['through']:5.1f} ({bpc('trickled'):4.0f} "
          f"{bpc('icd'):4.0f}) | {pa['stall']:.3f} {pa['copy']:.3f} {pa['miss']:.3f} {pa['calls']:.3f} {pa['fence_stall']:.3f}")
    w("")
    w("## P3 summary: rate ranges over the fits (own baseline; other baseline in brackets)")
    groups = {}
    for e in res["p3"]:
        groups.setdefault((e["trace"], e["placement"], e["cls"], e["frac"], e["mc"]), []).append(e)
    summ = {}
    for (tn, pl, cls, frac, mc), es in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2], kv[0][3],
                                                                            kv[0][4])):
        ro = [e["rate_own"] for e in es]
        rx = [e["rate_other"] for e in es]
        ncall = [sum(e["calls_n"].values()) for e in es]
        key = f"{tn} {pl} {cls} call{frac:g} min{mc:g}"
        summ[key] = {"own": [min(ro), max(ro)], "other": [min(rx), max(rx)], "n": len(es),
                     "calls": [min(ncall), max(ncall)], "baselines": sorted({e["baseline"] for e in es})}
        w(f"  {key:38s} n {len(es):2d} ({'/'.join(summ[key]['baselines'])})  own {min(ro):+5.1f} .. {max(ro):+5.1f} %  "
          f"(other {min(rx):+5.1f} .. {max(rx):+5.1f})  calls/frame {min(ncall):.0f}-{max(ncall):.0f}")
    res["p3_summary"] = summ
    # crossing scan
    w("")
    w("## RtCW P3 sparse: the copy call cost (cycles) at which the rate crosses +3 % (own baseline; other in")
    w("## brackets), for each fit and site rule; linear between the scanned call costs")
    cross = []

    def crossing(pts, j):
        for a, b in zip(pts, pts[1:]):
            if (a[j] - 3.0) * (b[j] - 3.0) <= 0 and a[j] != b[j]:
                return a[0] + (3.0 - a[j]) * (b[0] - a[0]) / (b[j] - a[j])
        return "above all" if min(p[j] for p in pts) > 3.0 else "below all"
    for e in main_fits + sens_fits:
        for mc in MIN_COPY:
            pts = []
            for call in CALL_SCAN:
                r = p3("rt", e["m"], call, e["lead_post"], mc, "sparse")
                f = r["frame_ms"]
                pts.append((call, rate("rt", e["baseline"], f), rate("rt", OTHER[e["baseline"]], f),
                            sum(r["calls_n"].values())))
            ent = {"fit": {k: e[k] for k in ("xform", "baseline", "lead_post", "m", "beta")}, "min_copy": mc,
                   "points": pts, "cross_own": crossing(pts, 1), "cross_other": crossing(pts, 2)}
            cross.append(ent)
            w(f"  {e['xform']:8s} {e['baseline']:2s} lp {str(e['lead_post']):5s} m {e['m']:.2f} beta {e['beta']:4.0f} "
              f"min {mc:3.0f}: +3 % at call {fmt_c(ent['cross_own'])} ({fmt_c(ent['cross_other'])}) cycles; rate at "
              f"call 0 / 500 / 1000: {pts[0][1]:+.1f} / {pts[5][1]:+.1f} / {pts[8][1]:+.1f} %; calls/frame "
              f"{pts[5][3]:.0f} at 500")
    res["rt_sparse_cross3"] = cross
    # min_copy scan
    w("")
    w("## RtCW P3 sparse: the site rule's minimum copy (B), main fits, own baseline")
    mcs = []
    for e in main_fits:
        for frac in FRACS:
            for mc in MC_SCAN:
                r = p3("rt", e["m"], frac * e["beta"], e["lead_post"], float(mc), "sparse")
                f = r["frame_ms"]
                ent = {"fit": {k: e[k] for k in ("baseline", "lead_post", "m", "beta")}, "frac": frac, "min_copy": mc,
                       "rate_own": rate("rt", e["baseline"], f), "rate_other": rate("rt", OTHER[e["baseline"]], f),
                       "calls_n": r["calls_n"], "bytes": r["bytes"], "parts": r["parts"]}
                mcs.append(ent)
                cn = r["calls_n"]
                w(f"  {e['baseline']:2s} lp {str(e['lead_post']):5s} call {frac:g}b min {mc:4d}: rate {ent['rate_own']:+5.1f} "
                  f"({ent['rate_other']:+5.1f}) %; calls/frame {sum(cn.values()):5.0f} (trickle {cn['trickled']:.0f}, icd "
                  f"{cn['icd']:.0f}, forced {cn['forced']:.1f}); stall {r['parts']['stall']:.3f} ms")
    res["rt_sparse_min_copy_scan"] = mcs
    # ---- step 5: the m attribution
    w("")
    w("## m attribution (finding 4)")
    w("### P3's exposure to m: d(frame)/d(m) over m * B (RtCW sparse, the fit's own point, call beta and 0.2 beta)")
    expo = []
    for e in main_fits:
        for mc in MIN_COPY:
            for frac in FRACS:
                f0 = p3("rt", e["m"], frac * e["beta"], e["lead_post"], mc, "sparse")["frame_ms"]
                f1 = p3("rt", e["m"] + 0.25, frac * e["beta"], e["lead_post"], mc, "sparse")["frame_ms"]
                x = (f1 - f0) / (0.25 * traced["rt"]["B"] * 1e3 / hz)
                expo.append({"fit": f"{e['baseline']} lp {e['lead_post']}", "min_copy": mc, "frac": frac, "exposed": x})
                w(f"  {e['baseline']:2s} lp {str(e['lead_post']):5s} min {mc:3.0f} call {frac:g}b: {100 * x:.0f} % of m*B "
                  f"({(f1 - f0) / 0.25:.3f} ms per cycle/B)")
    res["p3_m_exposure"] = expo
    w("")
    w("### Refits with mode 2's measured cost reduced by u (a mode-2 cost P3 would not pay), regBD; P3 RtCW sparse")
    w("### flat: u on both titles; bytes: u on RtCW, u x B_q3/B_rt on Quake III")
    f00 = [e for e in res["fits"] if e["xform"] == XF_MAIN and len(e["fit_on"]) == 2]
    w("  u 0 (the main fits) chi2 by lead_post (None/684/556/428): " + "; ".join(
        f"{bk} " + "/".join(f"{e['chi2']:.2f}" for e in f00 if e["baseline"] == bk) for bk in ("A'", "B")))
    urefit = []
    for variant in ("flat", "bytes"):
        for u in U_GRID:
            mu = {t: dict(v) for t, v in meas.items()}
            uq = u if variant == "flat" else u * demo_log[0] / T["rt16"]["B"]["mid"]
            mu["rt16"][2] = (meas["rt16"][2][0] - u, meas["rt16"][2][1])
            mu["q3_16"][2] = (meas["q3_16"][2][0] - uq, meas["q3_16"][2][1])
            fits_u = []
            for bk, lp in itertools.product(("A'", "B"), LP_GRID):
                c, m, b = M.solve(XF_MAIN, bk, lp, mu, ("rt16", "q3_16"))
                p = M.predict(XF_MAIN, bk, lp, m, b)
                resid = {f"{t} m{md}": p[(t, md)] - mu[t][md][0] for t in TRACE_FOR for md in (2, 3)}
                fits_u.append({"baseline": bk, "lead_post": lp, "m": m, "beta": b, "chi2": c, "resid": resid,
                               "pass": within(resid, mu), "xform": XF_MAIN})
            use = [e for e in fits_u if e["pass"]]
            note = "passing"
            if not use:
                use = [min((e for e in fits_u if e["baseline"] == bk), key=lambda e: e["chi2"]) for bk in ("A'", "B")]
                note = "NONE pass: the best fit per baseline"
            rates = []
            for e in use:
                for frac in FRACS:
                    for mc in MIN_COPY:
                        f = p3("rt", e["m"], frac * e["beta"], e["lead_post"], mc, "sparse")["frame_ms"]
                        rates.append({"baseline": e["baseline"], "lp": e["lead_post"], "m": e["m"], "beta": e["beta"],
                                      "frac": frac, "mc": mc, "rate_own": rate("rt", e["baseline"], f)})
            urefit.append({"variant": variant, "u": u, "u_q3": uq, "fits": fits_u, "used": note, "p3": rates})
            w(f"  {variant:5s} u {u:.1f} (Quake III {uq:.3f}): {sum(e['pass'] for e in fits_u)} of 8 pass ({note}); "
              + "; ".join(f"{e['baseline']} lp {e['lead_post']} m {e['m']:.2f} b {e['beta']:.0f}" for e in use))
            w("      chi2 by lead_post (None/684/556/428): " + "; ".join(
                f"{bk} " + "/".join(f"{e['chi2']:.2f}" for e in fits_u if e["baseline"] == bk) for bk in ("A'", "B")))
            for frac in FRACS:
                for mc in MIN_COPY:
                    rs = [r["rate_own"] for r in rates if r["frac"] == frac and r["mc"] == mc]
                    w(f"      P3 sparse call {frac:g}b min {mc:3.0f}: own {min(rs):+.1f} .. {max(rs):+.1f} %")
    res["u_refits"] = urefit
    w("")
    w("### RtCW P3 sparse under the u fits: the call cost (cycles) at +3 %, own baseline (other in brackets),")
    w("### for the lowest-chi2 passing fit per (u, baseline), flat u")
    ucross = []
    for u, bk in ((-0.1, "A'"), (-0.1, "B"), (0.1, "A'"), (0.1, "B"), (0.2, "A'"), (0.2, "B")):
        ur = next(x for x in urefit if x["variant"] == "flat" and abs(x["u"] - u) < 1e-9)
        cands = [e for e in ur["fits"] if e["baseline"] == bk and e["pass"]]
        if not cands:
            w(f"  u {u:.1f} {bk}: no passing fit")
            continue
        e = min(cands, key=lambda e: e["chi2"])
        for mc in MIN_COPY:
            pts = []
            for call in CALL_SCAN:
                f = p3("rt", e["m"], call, e["lead_post"], mc, "sparse")["frame_ms"]
                pts.append((call, rate("rt", bk, f), rate("rt", OTHER[bk], f), 0.0))
            ent = {"u": u, "fit": {k: e[k] for k in ("baseline", "lead_post", "m", "beta", "chi2")}, "min_copy": mc,
                   "points": pts, "cross_own": crossing(pts, 1), "cross_other": crossing(pts, 2)}
            ucross.append(ent)
            w(f"  u {u:.1f} {bk:2s} lp {str(e['lead_post']):5s} m {e['m']:.2f} beta {e['beta']:.0f} (chi2 {e['chi2']:.2f}) "
              f"min {mc:3.0f}: +3 % at call {fmt_c(ent['cross_own'])} ({fmt_c(ent['cross_other'])}); rate at call = beta "
              f"{rate('rt', bk, p3('rt', e['m'], e['beta'], e['lead_post'], mc, 'sparse')['frame_ms']):+.1f} %")
    res["u_cross3"] = ucross
    # the deciding runs: P1 mode 2 at several caps (the existing build's FX_GLIDE_SHADOWFIFO_CAP)
    w("")
    w("### The deciding runs: P1 mode 2 with FX_GLIDE_SHADOWFIFO_CAP = 16384 / 4096 / 1024 / 0, existing build.")
    w("### Cap 0 copies every packet at the next packet's room check, with no packet fence. Predicted mode 2 - m0")
    w("### (ms; Quake III at the demo by regBD), the cap copy's call at f x beta. H1: a held-command cost u x cap/16384")
    w("### (u 0.2 ms at the measured cap, flat) that P3 would not pay, with m and beta refitted for it [I].")

    def p1_delta(name, cap, m, call, lp, bk, mode=2):
        t = traced[name]
        P = t["P"]
        fr = C.model_p1(t["tr"], t["rows"], P, t["intr"], sp(t["hook"], m, call, lp, cap=cap), mode)
        pf = np.array([P.ms(f["frame_b"]) for f in fr])
        ev = {k: sum(f[k] for f in fr) / len(fr) for k in ("forced_n", "drain_n", "packet_n")}
        if name == "q3":
            return X(pf - base_pf["q3"][bk], XF_MAIN, mode), ev
        return float(pf.mean() - base["rt"][bk]), ev
    u_h1 = 0.2
    h1 = next(x for x in urefit if x["variant"] == "flat" and abs(x["u"] - u_h1) < 1e-9)
    h1_pass = [e for e in h1["fits"] if e["pass"]] or \
        [min((e for e in h1["fits"] if e["baseline"] == bk), key=lambda e: e["chi2"]) for bk in ("A'", "B")]
    decider = []
    for e in main_fits:
        e1 = next((x for x in h1_pass if x["baseline"] == e["baseline"] and x["lead_post"] == e["lead_post"]),
                  min((x for x in h1["fits"] if x["baseline"] == e["baseline"] and x["lead_post"] == e["lead_post"]),
                      key=lambda x: x["chi2"]))
        row = {"fit": {k: e[k] for k in ("baseline", "lead_post", "m", "beta")},
               "h1_fit": {k: e1[k] for k in ("m", "beta", "pass")}, "runs": {}}
        w(f"  fit {e['baseline']} lp {e['lead_post']} m {e['m']:.2f} beta {e['beta']:.0f}  (H1 refit: m {e1['m']:.2f}, "
          f"beta {e1['beta']:.0f}{'' if e1['pass'] else ', fails'})")
        for name in ("q3", "rt"):
            for cap in CAPS:
                vals = {}
                for f in (0.2, 0.5, 1.0):
                    d0, ev = p1_delta(name, cap, e["m"], f * e["beta"], e["lead_post"], e["baseline"])
                    d1, _ = p1_delta(name, cap, e1["m"], f * e1["beta"], e["lead_post"], e["baseline"])
                    vals[f"f{f:g}"] = {"H0": d0, "H1": d1 + u_h1 * cap / 16384.0}
                row["runs"][f"{name} cap {cap}"] = {"pred": vals, "copies": ev}
                w(f"    {name:2s} cap {cap:5d}: H0 f0.2 {vals['f0.2']['H0']:+.3f}  f0.5 {vals['f0.5']['H0']:+.3f}  "
                  f"f1 {vals['f1']['H0']:+.3f}  |  H1 f0.2 {vals['f0.2']['H1']:+.3f}  f0.5 {vals['f0.5']['H1']:+.3f}  "
                  f"f1 {vals['f1']['H1']:+.3f}   (cap copies/frame {ev['forced_n']:.0f}, sync {ev['drain_n']:.1f})")
        decider.append(row)
    res["decider_cap_sweep"] = decider
    # how well each run set pins (m, c_u, u): the Jacobian at the first main fit, se per run [I]
    w("")
    w("### How well each run set pins m (cycles/B), the unfenced call c_u (cycles) and u (ms): 1-sigma from the")
    w(f"### runs' noise alone (se: Quake III {SE_RUN['q3']} ms, RtCW {SE_RUN['rt']} ms a difference), Jacobian at")
    w("### the first main fit with c_u = 0.5 beta. The model's own error (hold-out: tenths of a ms) is not in it.")
    e = main_fits[0]
    cu0 = 0.5 * e["beta"]
    jac = {}
    for name in ("q3", "rt"):
        for cap in CAPS:
            dm = (p1_delta(name, cap, e["m"] + 0.25, cu0, e["lead_post"], e["baseline"])[0]
                  - p1_delta(name, cap, e["m"] - 0.25, cu0, e["lead_post"], e["baseline"])[0]) / 0.5
            dc = (p1_delta(name, cap, e["m"], cu0 + 100.0, e["lead_post"], e["baseline"])[0]
                  - p1_delta(name, cap, e["m"], cu0 - 100.0, e["lead_post"], e["baseline"])[0]) / 200.0
            jac[(name, cap)] = (dm, dc, cap / 16384.0)
            w(f"  d/dm, d/dc_u (per 100 cycles), d/du for {name} cap {cap:5d}: {dm:+.4f}, {100 * dc:+.4f}, {cap / 16384.0:.3f}")
    designs = {
        "two titles, cap 0 (the old no-fence idea)": [("q3", 0), ("rt", 0)],
        "Quake III cap 16384 + cap 0": [("q3", 16384), ("q3", 0)],
        "Quake III caps 16384, 4096, 1024, 0 (m, c_u, u)": [("q3", c) for c in CAPS],
        "Quake III 4 caps + RtCW caps 16384, 0 (m, c_u, u)": [("q3", c) for c in CAPS] + [("rt", 16384), ("rt", 0)],
    }
    cond = {}
    for dname, rows_ in designs.items():
        k = 3 if "(m, c_u, u)" in dname else 2
        J = np.array([jac[r][:k] for r in rows_])
        Wt = np.diag([1.0 / SE_RUN[r[0]] ** 2 for r in rows_])
        cov = np.linalg.inv(J.T @ Wt @ J)
        sd = np.sqrt(np.diag(cov))
        Js = J * np.array([1.0, 100.0, 1.0][:k])          # d/dc per 100 cycles: comparable units
        Jn = Js / np.linalg.norm(Js, axis=1, keepdims=True)
        cond[dname] = {"sd_m": float(sd[0]), "sd_cu": float(sd[1]), "sd_u": float(sd[2]) if k == 3 else None,
                       "cond": float(np.linalg.cond(J * np.array([1.0, 100.0, 1.0][:k])))}
        extra = f", u +/- {sd[2]:.3f} ms" if k == 3 else ""
        cos = abs(float(Jn[0] @ Jn[1])) if len(rows_) == 2 else None
        w(f"  {dname:52s}: m +/- {sd[0]:.3f} c/B, c_u +/- {sd[1]:.0f} cycles{extra}"
          + (f"; the two rows' cosine {cos:.4f} (d/dc per 100 cycles)" if cos is not None else ""))
    res["decider_conditioning"] = {"fit": {k: e[k] for k in ("baseline", "lead_post", "m", "beta")}, "cu0": cu0,
                                   "jacobian": {f"{a} {b}": v for (a, b), v in jac.items()}, "designs": cond}
    # sensitivity: RtCW's mode-3 runs drift (92.3, 94.7, 96.1, 96.3, 96.5 fps); refit without run 1
    w("")
    w("## Sensitivity: the joint fits (regBD) with RtCW mode 3 from runs 2-5 only")
    f3 = [1000.0 / x for x in T["rt16"]["fps"]["m3"][1:]]
    f0 = [1000.0 / x for x in T["rt16"]["fps"]["m0"]]

    def mse(xs):
        mu_ = sum(xs) / len(xs)
        sd_ = math.sqrt(sum((x - mu_) ** 2 for x in xs) / (len(xs) - 1))
        return mu_, sd_ / math.sqrt(len(xs))
    (mu3, se3), (mu0, se0) = mse(f3), mse(f0)
    meas_s = {t: dict(v) for t, v in meas.items()}
    meas_s["rt16"][3] = (mu3 - mu0, max(math.hypot(se3, se0), SE_FLOOR))
    w(f"RtCW m3 - m0 from runs 2-5: {mu3 - mu0:+.3f} ms (se {math.hypot(se3, se0):.3f}); all five runs: "
      f"{meas['rt16'][3][0]:+.3f} ({T['rt16']['d3_se']:.3f})")
    sens = []
    for bk, lp in itertools.product(("A'", "B"), LP_GRID):
        c, m, b = M.solve(XF_MAIN, bk, lp, meas_s, ("rt16", "q3_16"))
        p_ = M.predict(XF_MAIN, bk, lp, m, b)
        resid = {f"{t} m{md}": p_[(t, md)] - meas_s[t][md][0] for t in TRACE_FOR for md in (2, 3)}
        passes = within(resid, meas_s)
        sens.append({"baseline": bk, "lead_post": lp, "m": m, "beta": b, "pass": passes, "resid": resid})
        w(f"  {bk:2s} lp {str(lp):5s}: m {m:.2f} beta {b:4.0f}  resid rt m2 {resid['rt16 m2']:+.3f} "
          f"m3 {resid['rt16 m3']:+.3f} q3 m2 {resid['q3_16 m2']:+.3f} m3 {resid['q3_16 m3']:+.3f}  "
          f"{'pass' if passes else 'FAIL'}")
    res["sensitivity_rt_m3_runs2to5"] = {"d3": mu3 - mu0, "se": math.hypot(se3, se0), "fits": sens}
    res["grid"] = {"rt": [[str(k[0]), k[1], k[2], k[3], v] for k, v in G["rt"].items() if k[0] != "parts"],
                   "q3_window": [[str(k[0]), k[1], k[2], k[3], v] for k, v in G["q3"].items() if k[0] != "parts"],
                   "q3_demo_regBD": {bk: [[str(k[0]), k[1], k[2], k[3], v] for k, v in GQ[("regBD", bk)].items()]
                                     for bk in ("A'", "B")}}
    res["elapsed_s"] = time.time() - t0
    with open(os.path.join(HERE, "calib.json"), "w") as f:
        json.dump(res, f, separators=(",", ":"), default=str)
    with open(os.path.join(HERE, "calib.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"[{res['elapsed_s']:.0f} s]")


if __name__ == "__main__":
    main()
