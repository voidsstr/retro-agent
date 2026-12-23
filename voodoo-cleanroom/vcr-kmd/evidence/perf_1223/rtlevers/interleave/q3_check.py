#!/usr/bin/env python3
"""q3_check.py - a rough check of the gate's Quake III expectation for the interleave (B) and call deferral (D).

It replays the Quake III 1024x768x16 FIFOSTAT trace (perf_1222/glide094l_fifostat/traces/fifostat_q3_fs.bin,
self-check PASS in that folder's README.md:13) with the same code as interleave_sim.py and defer_sim.py. It is
not a Quake III model:

- W is not profiled for Quake III here. It is RtCW's W per vertex byte (0.750 ms over RtCW's vertex bytes,
  results/rt_interleave.json) scaled to Quake III's vertex bytes [I].
- A tested triangle is RtCW's bytes of L+F packets a tested triangle (results/rt_interleave.json,
  tested_tri_bytes) [I]: Quake III's triangle counters are not on disk here.
- The overhead is the design's 445 cycles a call + 15 a tested triangle, then x2 and x3.
- Percentages use Quake III x16's untraced frame, 1000 / 154.43 ms: the mean of the three "off" runs
  154.3 / 154.5 / 154.5 in perf_1223/glide094m_shadow/README.md:41.

Every figure it prints is a model output [I] unless marked measured. It writes results/q3_check.txt and
results/q3_check.json and nothing else. Run: python3 -B q3_check.py
"""
import importlib.util
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("defer_sim_q3", os.path.join(HERE, "defer_sim.py"))
dsim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dsim)
ils = dsim.ils                                   # the interleave_sim instance defer_sim uses

Q3_FPS_OFF = (154.3, 154.5, 154.5)               # perf_1223/glide094m_shadow/README.md:41, arm "off"


def main():
    rt = json.load(open(os.path.join(HERE, "results", "rt_interleave.json")))
    rt0 = rt["runs"][0]
    tri_b, vb_rt, w_rt = rt0["tested_tri_bytes"], rt0["vertex_bytes_per_frame"], rt0["w_ms"]

    fs = ils.load_fifosim()
    path = os.path.join(ils.FSDIR, "traces", "fifostat_q3_fs.bin")
    tr = fs.Trace.load(path)
    rows = [r for r in tr.rows if fs.usable(tr, r) is None]
    P = fs.Params(tr.h["tsc_hz"], bus_mbps=230.0, lead=940.0)
    a, c, ncl, delta = fs.fit_intrinsic(tr, rows, P)
    intr = (a, c, delta)
    cyc_ms = P.hz / 1000.0
    ref = fs.model_today(tr, rows, P, intr)
    sc = fs.selfcheck(ref, P, 0.25)
    meas = sc["meas_stall_cycles"] / len(rows) / cyc_ms
    model = sc["model_stall_cycles"] / len(rows) / cyc_ms

    frame_ms = 1000.0 / (sum(Q3_FPS_OFF) / len(Q3_FPS_OFF))
    ils.BODY_FRAME_MS = frame_ms                 # the % columns, in both modules' shared instance
    bdesign = dict(ils.DEFAULTS)
    pre = ils.prepare(fs, tr, rows, P, bdesign["split_us"])
    lf = ils.tested_tri_bytes(pre) * ils.ARRAY_TRIS     # Quake III's L+F bytes a frame
    ils.ARRAY_TRIS = lf / tri_b                          # so a tested triangle is RtCW's bytes
    probe = ils.run(fs, tr, rows, P, intr, dict(bdesign, w_ms=0.0), {})
    vb = probe["vertex_bytes_per_frame"]
    bdesign["w_ms"] = w_rt * vb / vb_rt

    sites = [dsim.frame_sites(fs, tr, row) for row in rows]
    ctx = dict(fs=fs, tr=tr, rows=rows, P=P, intr=intr, pre=pre, sites=sites, bdesign=bdesign)
    out = {"trace": os.path.relpath(path, ils.EV), "frames": len(rows), "selfcheck": sc["verdict"],
           "measured_stall_ms": meas, "model_stall_ms": model, "frame_ms": frame_ms,
           "vertex_bytes_per_frame": vb, "lf_bytes_per_frame": lf, "tested_triangles_per_frame": ils.ARRAY_TRIS,
           "w_ms": bdesign["w_ms"], "rows": []}
    L = [f"trace {out['trace']}: {len(rows)} usable frames; I(B) = {a:.1f} + {c:.3f}*B cycles; "
         f"self-check {sc['verdict']} (measured stall {meas:.3f}, model {model:.3f} ms/frame)",
         f"Quake III x16 untraced frame {frame_ms:.3f} ms (mean of {Q3_FPS_OFF} fps); vertex bytes/frame "
         f"{vb:.0f} (RtCW {vb_rt:.0f}); W scaled by bytes = {bdesign['w_ms']:.3f} ms; "
         f"{ils.ARRAY_TRIS:.0f} tested triangles/frame at RtCW's {tri_b:.1f} B",
         "every figure below is a model output [I]", "",
         f"{'case':<44} | {'gain ms':>7} {'%':>6} | {'stall ms':>13} | {'sliced':>6} {'calls':>5} {'ovh ms':>6}"]

    def add(label, r, b=None):
        b = b or {}
        out["rows"].append(dict(label=label, gain_ms=r["gain_ms"], pct=r["fps_gain_pct"],
                                stall_today_ms=r["stall_today_ms"], stall_new_ms=r["stall_new_ms"],
                                sliced_per_frame=b.get("sliced_per_frame", 0.0),
                                calls_per_frame=b.get("calls_per_frame", 0.0),
                                overhead_ms=b.get("overhead_ms", 0.0)))
        L.append(f"{label:<44} | {r['gain_ms']:7.3f} {r['fps_gain_pct']:+5.2f}% | "
                 f"{r['stall_today_ms']:5.3f}->{r['stall_new_ms']:5.3f} | {b.get('sliced_per_frame', 0.0):6.1f} "
                 f"{b.get('calls_per_frame', 0.0):5.0f} {b.get('overhead_ms', 0.0):6.3f}")

    for mult in (0.0, 1.0, 2.0, 3.0):
        cfg = dict(bdesign, ovh_mult=mult)
        b = ils.run(fs, tr, rows, P, intr, cfg, {})
        add(f"B, overhead x{mult:g}", b, b)
    d940 = dict(tail=940, place="site", ovh_us=0.2, min_bytes=1880)
    add("D alone, tail >= 940 B, 0.2 us a deferral", dsim.run_case(ctx, None, d940))
    add("D alone, tail >= 940 B, 1.0 us a deferral", dsim.run_case(ctx, None, dict(d940, ovh_us=1.0)))
    b1 = ils.run(fs, tr, rows, P, intr, bdesign, {})
    add("B + D (940), overhead x1", dsim.run_case(ctx, bdesign, d940), b1)

    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "q3_check.txt"), "w") as f:
        f.write("\n".join(L) + "\n")
    with open(os.path.join(HERE, "results", "q3_check.json"), "w") as f:
        json.dump(out, f, indent=1)
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
