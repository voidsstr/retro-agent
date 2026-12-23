#!/usr/bin/env python3
"""Every number in README.md that is not a trace replay: bounds for the cells with no usable
FIFOSTAT trace, the per-vertex costs of a colour-mode switch, and the Wicked3D byte check.

Inputs (all archived, read-only): vsizes.json and levermodel.json (this folder), Glide stats
(perf_1219/rtcw, perf_1215/reinventfx), the shadow-FIFO run's logs and results (perf_1223/
glide094m_shadow), the RtCW stack profile (perf_1221/rtstk) and the DOOM 3 pass table
(docs/research/v5-1222/fused-vertex-path.md, from docs/research/doom3-v5/r14).
Host-only. Writes bounds.json beside this script.
"""
import csv
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
EV = os.path.normpath(os.path.join(HERE, "..", "..", ".."))          # vcr-kmd/evidence
SH = os.path.join(EV, "perf_1223", "glide094m_shadow")
TSC = 2004542718.0
BUS = 230e6                                                           # bytes a second


def gs(path):
    with open(os.path.join(EV, path)) as f:
        d = json.loads(f.readline())
    s = d.get("steady") or d

    def g(k):
        v = s.get(k)
        return v.get("per_frame") if isinstance(v, dict) else v
    keys = ("verts", "vertex_bytes", "tri_packets", "fifo_bytes", "fifo_room_wait_ms", "swap_wait_ms",
            "validate_state", "validate_regs")
    out = {k: g(k) for k in keys}
    out["fps"] = s.get("fps")
    return out


def main():
    vs = json.load(open(os.path.join(HERE, "vsizes.json")))
    lm = json.load(open(os.path.join(HERE, "levermodel.json")))
    out = {}

    # ---- 1. Wicked3D sends the same bytes a vertex as we do (RtCW 1024x768x16, 094g stats) ----
    ours = gs("perf_1219/rtcw/gs_rtcw16q.jsonl")
    w3 = gs("perf_1219/rtcw/gs_w3o16q.jsonl")
    for name, d in (("ours", ours), ("wicked3d", w3)):
        d["bytes_per_vertex_no_headers"] = (d["vertex_bytes"] - 4 * d["tri_packets"]) / d["verts"]
    out["wicked3d_check"] = {"ours": ours, "wicked3d": w3,
                             "frame_ms_gap": 1000 / ours["fps"] - 1000 / w3["fps"]}

    # ---- 2. the marginal time a removed byte buys, from the replays (W lever) ----
    per_byte = {k: o["levers"]["W"]["total_ms"] / o["levers"]["W"]["bytes_per_frame"] for k, o in lm.items()}
    pb_lo, pb_hi = min(per_byte.values()), max(per_byte.values())
    w_share = [vs[k]["levers"]["W"]["share_of_fifo_bytes"] for k in ("rt", "q3", "tse")]
    out["per_byte_ms"] = per_byte
    out["w_share_traced"] = w_share

    # ---- 3. RtCW x32: the same bytes, but the card is the limit ----
    rt32 = gs("perf_1219/rtcw/gs_rtcw32q.jsonl")
    out["rtcw32"] = {"x16": {k: ours[k] for k in ("fps", "fifo_room_wait_ms", "vertex_bytes")},
                     "x32": {k: rt32[k] for k in ("fps", "fifo_room_wait_ms", "vertex_bytes")}}

    # ---- 4. Quake III x32: same geometry; how much of a CPU change shows at x32 (shadow run) ----
    sp = {}
    for line in open(os.path.join(SH, "speed.txt")):
        f = line.split()
        if f and f[0] in ("cs", "q2", "q3_16", "q3_32", "rt16"):
            groups, i = [], 1            # "a / b / c" groups: m0, m2, m3
            while len(groups) < 3:
                g = [float(f[i])]
                i += 1
                while i < len(f) and f[i] == "/":
                    g.append(float(f[i + 1]))
                    i += 2
                groups.append(g)
            sp[f[0]] = {"m0": groups[0], "m2": groups[1], "m3": groups[2]}
    mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
    add_ms = {k: 1000 / mean(v["m2"]) - 1000 / mean(v["m0"]) for k, v in sp.items()}
    vis = add_ms["q3_32"] / add_ms["q3_16"]
    q3x16 = lm["q3"]["levers"]
    q3_32_fps = mean(sp["q3_32"]["m0"])
    out["q3_32"] = {"shadow_m2_added_ms": {k: add_ms[k] for k in ("q3_16", "q3_32")},
                    "visible_share": vis, "fps_m0": q3_32_fps,
                    "gstats_1215": gs("perf_1215/reinventfx/pixstats_cfg5/gstats_q3_1024x32.jsonl"),
                    "levers": {}}
    for lv in ("W", "C36", "W+C36", "W+Call"):
        ms = q3x16[lv]["total_ms"] * vis
        out["q3_32"]["levers"][lv] = {"ms_at_most": ms, "fps_at_most": 1000 / (1000 / q3_32_fps - ms)}

    # ---- 5. Counter-Strike 1.6 and Quake II: whole-process bytes over the demo's frames ----
    def sflog_bytes(pat):
        vals = []
        for p in glob.glob(os.path.join(SH, "sflogs", pat)):
            for line in open(p):
                # every byte goes through a site or, in mode 2, is forced past the mirror
                m = re.search(r"at=close .*bytes_sites=(\d+) bytes_forced=(\d+)", line)
                if m:
                    vals.append(int(m.group(1)) + int(m.group(2)))
        return vals

    def demo_frames(cell):
        rows = list(csv.DictReader(open(os.path.join(SH, cell, "results.csv"))))
        return int(rows[0]["frames"])

    cal = {}
    for key, pat, cell in (("q3", "sf_q3_16_m*_*.log", "round_q3/q3_16_m3_1"),
                           ("rt", "sf_rt16_m*_*.log", "round_rt/rt16_m3_1")):
        b = sflog_bytes(pat)
        cal[key] = {"whole_process_bytes_mean": mean(b), "runs": len(b), "demo_frames": demo_frames(cell),
                    "trace_bytes_per_frame": vs[key]["fifo_bytes_per_frame"]}
        cal[key]["ratio"] = cal[key]["whole_process_bytes_mean"] / cal[key]["demo_frames"] / \
            cal[key]["trace_bytes_per_frame"]
    out["calibration"] = cal
    for key, pat, cell, sk in (("cs", "sf_cs_m*_*.log", "round_cs/cs_m3_1", "cs"),
                               ("q2", "sf_q2_m*_*.log", "round_q2/q2_m3_1", "q2")):
        b = sflog_bytes(pat)
        fr = demo_frames(cell)
        bpf = mean(b) / fr
        f0 = mean(sp[sk]["m0"])
        lo_b, hi_b = bpf * min(w_share), bpf * max(w_share)
        lo_ms, hi_ms = lo_b * pb_lo, hi_b * pb_hi
        out[key] = {"whole_process_bytes_mean": mean(b), "runs": len(b), "demo_frames": fr,
                    "bytes_per_frame_at_most": bpf, "fps_m0": f0,
                    "W_bytes_at_most": [lo_b, hi_b], "W_ms_at_most": [lo_ms, hi_ms],
                    "W_pct_at_most": [100 * lo_ms * f0 / 1000, 100 * hi_ms * f0 / 1000],
                    "W_fps_at_most": [1000 / (1000 / f0 - lo_ms), 1000 / (1000 / f0 - hi_ms)]}

    # ---- 6. DOOM 3 640x480x32: no in-game trace; the pass table bounds it ----
    d3_fps = 12.2                       # perf_1221/d3stk/README.md, unprofiled
    tris = {"depth fill": 19189, "shadows": 40026, "other": 3636, "interactions": 65408}
    d3 = {"fps": d3_fps, "frame_ms": 1000 / d3_fps, "tris_per_frame": tris}
    for name, tri, why in (("W_interactions", tris["interactions"], "textured: OOZ goes, OOW stays"),
                           ("C_shadows_colour_masked", tris["shadows"],
                            "colour writes off: PARGB carries nothing, IF those vertices carry it today")):
        b_all = tri * 3 * 4
        for frac, tag in ((1.0, "every triangle sent"), (0.5, "half culled by Glide before sending")):
            b = b_all * frac
            ms = (b * pb_lo, b * pb_hi)
            d3[f"{name} ({tag})"] = {"bytes": b, "ms": ms, "pct": [100 * m / d3["frame_ms"] for m in ms],
                                    "why": why}
    out["doom3"] = d3

    # ---- 7. the colour-mode switch: what one costs and what a vertex saves ----
    prof = {"samples": 2080, "frames": 421, "seconds": 4.1,
            "self_samples": {"__grValidateTMUState": 10, "_fxSetupDoubleTMU_NoLock": 7,
                             "_fx_sh_grTexCombineExtPair": 6, "_fxSetupSingleTMU_NoLock": 5,
                             "__grValidateState (not in the top 40, so at most)": 4}}
    ms_per_sample = prof["seconds"] * 1000 / prof["samples"]
    us_frame = {k: v * ms_per_sample * 1000 / prof["frames"] for k, v in prof["self_samples"].items()}
    vals = ours["validate_state"]
    per_val = {k: v / vals for k, v in us_frame.items()}
    switch_us = sum(per_val.values())
    out["switch"] = {"profile": "perf_1221/rtstk/prof_rt_stk.report.txt", "us_per_frame": us_frame,
                     "validations_per_frame": vals, "us_per_validation": per_val,
                     "full_switch_us": switch_us, "breakeven_vertices": {}}
    for k, o in lm.items():
        c = o["levers"]["C36"]
        ns_per_vertex = c["total_ms"] / c["bytes_per_frame"] * 4 * 1e6
        out["switch"]["breakeven_vertices"][k] = {
            "ns_saved_per_vertex": ns_per_vertex,
            **{f"{t:.1f}us": t * 1000 / ns_per_vertex for t in (1.0, switch_us, 4.0)}}
    # vertices in a dual-texture list draw: 36-B TRILIST vertices over the 36-B partial packets
    out["draws"] = {}
    for k in ("rt", "q3", "tse"):
        v36 = vs[k]["by_path"]["trilist"].get("36", 0)
        p36 = vs[k]["trilist_partial_packets_per_frame"].get("36", 0)
        v28 = vs[k]["by_path"]["trilist"].get("28", 0)
        p28 = vs[k]["trilist_partial_packets_per_frame"].get("28", 0)
        out["draws"][k] = {"dual_list_draws_from_below": p36, "vertices_per_dual_draw_at_most": v36 / p36,
                           "single_list_draws_from_below": p28, "vertices_per_single_draw_at_most": v28 / p28}

    with open(os.path.join(HERE, "bounds.json"), "w") as f:
        json.dump(out, f, indent=1)

    # ---- print ----
    o = out["wicked3d_check"]
    print("1. Wicked3D vs ours, RtCW 1024x768x16 (094g stats):")
    for n in ("ours", "wicked3d"):
        d = o[n]
        print(f"   {n:9s} {d['fps']:.1f} fps, {d['verts']:.0f} vertices, {d['bytes_per_vertex_no_headers']:.2f} B a "
              f"vertex without packet headers, validations {d['validate_state']}, registers {d['validate_regs']}")
    print(f"   frame gap {o['frame_ms_gap']:.3f} ms")
    print("2. time a removed byte buys (W replays):", {k: f"{v * 1e6:.2f} ns" for k, v in per_byte.items()})
    r = out["rtcw32"]
    print(f"3. RtCW x32: {r['x32']['fps']:.1f} fps, FIFO room waits {r['x32']['fifo_room_wait_ms']:.3f} ms/frame "
          f"(x16: {r['x16']['fps']:.1f} fps, {r['x16']['fifo_room_wait_ms']:.3f} ms)")
    q = out["q3_32"]
    print(f"4. Q3 x32: shadow m2 added {q['shadow_m2_added_ms']['q3_32']:.3f} ms at x32 against "
          f"{q['shadow_m2_added_ms']['q3_16']:.3f} at x16 -> visible share {q['visible_share']:.2f}; "
          f"room waits {q['gstats_1215']['fifo_room_wait_ms']} swap waits {q['gstats_1215']['swap_wait_ms']} ms/frame")
    for lv, d in q["levers"].items():
        print(f"   {lv:7s} at most {d['ms_at_most']:.3f} ms -> {q['fps_m0']:.1f} to {d['fps_at_most']:.1f} fps")
    for k, c in out["calibration"].items():
        print(f"5. calibration {k}: whole process {c['whole_process_bytes_mean'] / c['demo_frames']:.0f} B per demo "
              f"frame against the trace's {c['trace_bytes_per_frame']:.0f} -> ratio {c['ratio']:.2f}")
    for k in ("cs", "q2"):
        d = out[k]
        print(f"   {k}: at most {d['bytes_per_frame_at_most']:.0f} B/frame ({d['runs']} runs, {d['demo_frames']} frames); "
              f"W at most {d['W_bytes_at_most'][0]:.0f}-{d['W_bytes_at_most'][1]:.0f} B -> "
              f"{d['W_ms_at_most'][0]:.3f}-{d['W_ms_at_most'][1]:.3f} ms = {d['W_pct_at_most'][0]:.2f}-"
              f"{d['W_pct_at_most'][1]:.2f} % -> {d['fps_m0']:.1f} to {d['W_fps_at_most'][0]:.1f}-"
              f"{d['W_fps_at_most'][1]:.1f} fps")
    print(f"6. DOOM 3 ({d3_fps} fps, {1000 / d3_fps:.1f} ms):")
    for k, v in out["doom3"].items():
        if isinstance(v, dict) and "bytes" in v:
            print(f"   {k}: {v['bytes'] / 1024:.0f} KiB -> {v['ms'][0]:.2f}-{v['ms'][1]:.2f} ms = "
                  f"{v['pct'][0]:.1f}-{v['pct'][1]:.1f} %")
    s = out["switch"]
    print(f"7. switch: {s['validations_per_frame']} validations/frame; us/frame {', '.join(f'{k} {v:.1f}' for k, v in s['us_per_frame'].items())}")
    print(f"   per validation: {', '.join(f'{k} {v:.2f}' for k, v in s['us_per_validation'].items())}; "
          f"full switch ~{s['full_switch_us']:.2f} us")
    for k, v in s["breakeven_vertices"].items():
        print(f"   {k}: a vertex saves {v['ns_saved_per_vertex']:.1f} ns; break-even "
              + ", ".join(f"{kk} -> {vv:.0f} vertices" for kk, vv in v.items() if kk.endswith("us")))
    for k, v in out["draws"].items():
        print(f"   {k}: >= {v['dual_list_draws_from_below']:.0f} dual-texture list draws/frame, <= "
              f"{v['vertices_per_dual_draw_at_most']:.0f} vertices each; >= {v['single_list_draws_from_below']:.0f} "
              f"single-texture list draws, <= {v['vertices_per_single_draw_at_most']:.0f} vertices each")


if __name__ == "__main__":
    main()
