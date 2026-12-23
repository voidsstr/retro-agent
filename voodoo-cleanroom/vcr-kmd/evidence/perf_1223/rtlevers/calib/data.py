#!/usr/bin/env python3
"""data.py - the measured inputs of the shadow-FIFO calibration (perf_1223/rtlevers/calib), host only.

Reads, never writes, the P1 gate's evidence (perf_1223/glide094m_shadow: every cell's results.csv and
the shadow logs' at=close lines) and the two FIFOSTAT traces that cover a P1 title
(perf_1222/glide094l_fifostat/traces: RtCW x16 and Quake III x16). Writes data.json beside itself.

Per title it gives, per TIMED frame (the frames the timedemo counts):
  - the three arms' frame times (1000 / fps per run): mean, sd, standard error, and the differences
    m2 - m0 and m3 - m0 with their standard errors (independent runs);
  - the bytes B and packets D a timed frame carries. The shadow logs count the whole process: the
    level's texture upload and the frames before the demo too. For RtCW and Quake III x16 the trace
    gives those pre-demo bytes and packets exactly (the demo starts after the last frame over 2 MB);
    Quake III x32 is taken to carry x16's demo bytes [I: same demo; its extra 26.5 MB is about x16's
    texture upload again, at twice the texel size]; CS 1.6 and Quake II have no trace, so their B and D
    are ranges: from (total / swaps) - the frames outside the timed demo as heavy as the timed ones -
    or 75 % of (total / timed frames) if lower, up to (total / timed frames) [I].
  - mode 2's copy events per timed frame (cap copies and sync drains), scaled the same way [I].
"""
import csv
import glob
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EV = os.path.abspath(os.path.join(HERE, "..", "..", ".."))          # vcr-kmd/evidence
GATE = os.path.join(EV, "perf_1223", "glide094m_shadow")
TRACES = os.path.join(EV, "perf_1222", "glide094l_fifostat", "traces")
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import shadowsim_calib as S                                          # noqa: E402  (the reader only)

TITLES = {  # title: (round folder, trace or None)
    "cs": ("round_cs", None),
    "q2": ("round_q2", None),
    "q3_16": ("round_q3", "q3"),
    "q3_32": ("round_q3", "q3"),          # x16's trace: same demo [I]
    "rt16": ("round_rt", "rt"),
}
PRE_MB = 2_000_000                        # a frame over 2 MB before the demo is the level's upload


def stats(xs):
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": m, "sd": sd, "se": sd / math.sqrt(n) if n else 0.0, "min": min(xs), "max": max(xs)}


def cells(title):
    rnd = os.path.join(GATE, TITLES[title][0])
    out = {}
    for arm in ("m0", "m2", "m3"):
        runs = []
        for d in sorted(glob.glob(os.path.join(rnd, f"{title}_{arm}_*"))):
            f = os.path.join(d, "results.csv")
            if not os.path.isfile(f):
                continue
            with open(f, newline="") as fh:
                for r in csv.DictReader(fh):
                    runs.append({"cell": os.path.basename(d), "fps": float(r["avg_fps"]), "frames": int(r["frames"]),
                                 "seconds": float(r["seconds"]), "status": r.get("status")})
        out[arm] = runs
    return out


def sflog(cell):
    f = os.path.join(GATE, "sflogs", f"sf_{cell}.log")
    if not os.path.isfile(f):
        return None
    line = None
    with open(f, errors="replace") as fh:
        for ln in fh:
            if "at=close" in ln:
                line = ln.strip()
    if line is None:
        return None
    d = {}
    for k, v in re.findall(r"(\w+)=(\S+)", line):
        if "/" in v:
            a, b = v.split("/", 1)
            d[k] = int(a)
            d[k + "_bytes"] = int(b)
        else:
            try:
                d[k] = int(v)
            except ValueError:
                d[k] = v
    return d


def trace_split(name):
    """the trace's frames before the demo and the demo's own frames: bytes and packets"""
    tr = S.Trace.load(os.path.join(TRACES, f"fifostat_{name}_fs.bin"))
    rows = tr.rows
    big = [r["frame"] for r in rows if r["bytes"] > PRE_MB]
    start = (max(big) + 1) if big else 0
    pre = [r for r in rows if r["frame"] < start]
    demo = [r for r in rows if r["frame"] >= start]
    use = [r for r in rows if S.usable(tr, r) is None]
    hz = tr.h["tsc_hz"]
    return {
        "trace": f"perf_1222/glide094l_fifostat/traces/fifostat_{name}_fs.bin",
        "rows": len(rows), "demo_start_frame": start,
        "pre_bytes": sum(r["bytes"] for r in pre), "pre_sessions": sum(r["sessions"] for r in pre),
        "pre_frames": len(pre),
        "demo_frames_in_trace": len(demo),
        "demo_bytes_mean": sum(r["bytes"] for r in demo) / len(demo),
        "demo_sessions_mean": sum(r["sessions"] for r in demo) / len(demo),
        "demo_bytes_min": min(r["bytes"] for r in demo), "demo_bytes_max": max(r["bytes"] for r in demo),
        "window_frames": len(use),
        "window_bytes_mean": sum(r["bytes"] for r in use) / len(use),
        "window_sessions_mean": sum(r["sessions"] for r in use) / len(use),
        "window_ms_mean": sum(r["cycles"] for r in use) / len(use) * 1e3 / hz,
        "hook_cycles": tr.h["hook_cycles"], "tsc_hz": hz,
    }


def build():
    out = {"sources": {"gate": "perf_1223/glide094m_shadow (round_*/<cell>/results.csv, sflogs/)",
                       "traces": "perf_1222/glide094l_fifostat/traces"}, "titles": {}}
    splits = {n: trace_split(n) for n in ("rt", "q3")}
    out["trace_splits"] = splits
    for t, (rnd, trn) in TITLES.items():
        c = cells(t)
        frames_timed = c["m0"][0]["frames"]
        ft = {arm: stats([1000.0 / r["fps"] for r in runs]) for arm, runs in c.items()}
        fps = {arm: [r["fps"] for r in runs] for arm, runs in c.items()}
        d2 = ft["m2"]["mean"] - ft["m0"]["mean"]
        d3 = ft["m3"]["mean"] - ft["m0"]["mean"]
        se2 = math.hypot(ft["m2"]["se"], ft["m0"]["se"])
        se3 = math.hypot(ft["m3"]["se"], ft["m0"]["se"])
        logs = {arm: [sflog(r["cell"]) for r in c[arm]] for arm in ("m2", "m3")}
        for arm in logs:
            logs[arm] = [x for x in logs[arm] if x]

        def avg(arm, key):
            xs = [x.get(key, 0) for x in logs[arm]]
            return sum(xs) / len(xs) if xs else None

        tot_b3 = avg("m3", "bytes_sites")
        tot_d3 = avg("m3", "d_packet")
        swaps = avg("m2", "d_swap")
        m2keys = [k for k in ("d_cap", "d_room", "d_wrap", "d_swap", "d_flush", "d_pending", "d_lock",
                              "d_unlock", "d_state", "d_get", "d_status", "d_busy", "d_gamma", "d_hwptr")
                  if any(k in x for x in logs["m2"])]
        m2 = {k: avg("m2", k) for k in m2keys}
        m2b = {k: avg("m2", k + "_bytes") for k in m2keys}
        ent = {"frames_timed": frames_timed, "fps": fps, "frame_ms": ft,
               "d2_ms": d2, "d2_se": se2, "d3_ms": d3, "d3_se": se3,
               "m0_spread_pct": 100.0 * (max(fps["m0"]) - min(fps["m0"])) / (sum(fps["m0"]) / len(fps["m0"])),
               "rate2_pct": 100.0 * (ft["m0"]["mean"] / ft["m2"]["mean"] - 1.0),
               "rate3_pct": 100.0 * (ft["m0"]["mean"] / ft["m3"]["mean"] - 1.0),
               "log_totals": {"bytes": tot_b3, "packets_m3": tot_d3, "fences_m3": avg("m3", "fences"),
                              "swaps_m2": swaps, "m2_counts": m2, "m2_bytes": m2b,
                              "maxbacklog_m2": max(x.get("maxbacklog", 0) for x in logs["m2"]),
                              "maxpacket": max(x.get("maxpacket", 0) for x in logs["m2"] + logs["m3"]),
                              "fences_m2": avg("m2", "fences"), "bytes_forced_m2": avg("m2", "bytes_forced"),
                              "bytes_sites_m2": avg("m2", "bytes_sites"), "runs_m2": len(logs["m2"]),
                              "runs_m3": len(logs["m3"])}}
        if trn is not None:
            sp = splits[trn]
            if t == "q3_32":
                # the demo bytes and packets are x16's [I]; check: x32's extra total vs x16's upload
                b16 = out["titles"]["q3_16"]
                ent["B"] = dict(b16["B"])
                ent["D"] = dict(b16["D"])
                ent["B"]["how"] = "x16's demo bytes [I: same demo]"
                ent["D"]["how"] = "x16's demo packets [I: same demo]"
                ent["x32_extra_total_bytes"] = tot_b3 - b16["log_totals"]["bytes"]
                ent["x16_pre_bytes"] = splits["q3"]["pre_bytes"]
            else:
                b = (tot_b3 - sp["pre_bytes"]) / frames_timed
                dd = (tot_d3 - sp["pre_sessions"]) / frames_timed
                ent["B"] = {"lo": b, "mid": b, "hi": b,
                            "how": f"(log total {tot_b3:.0f} - the trace's pre-demo {sp['pre_bytes']}) / {frames_timed} [V]",
                            "trace_demo_mean": sp["demo_bytes_mean"], "trace_window_mean": sp["window_bytes_mean"]}
                ent["D"] = {"lo": dd, "mid": dd, "hi": dd,
                            "how": f"(m3 log packets {tot_d3:.0f} - the trace's pre-demo sessions {sp['pre_sessions']}) / "
                                   f"{frames_timed} [V]",
                            "trace_demo_mean": sp["demo_sessions_mean"],
                            "trace_window_mean": sp["window_sessions_mean"]}
            share = (tot_b3 - (ent["B"]["mid"] * frames_timed)) / tot_b3
        else:
            hi_b, hi_d = tot_b3 / frames_timed, tot_d3 / frames_timed
            lo_b = min(tot_b3 / swaps, 0.75 * hi_b)
            lo_d = min(tot_d3 / swaps, 0.75 * hi_d)
            ent["B"] = {"lo": lo_b, "mid": 0.5 * (lo_b + hi_b), "hi": hi_b,
                        "how": "no trace: from min(total / swaps, 0.75 x total / timed frames) to total / timed "
                               "frames [I]"}
            ent["D"] = {"lo": lo_d, "mid": 0.5 * (lo_d + hi_d), "hi": hi_d, "how": ent["B"]["how"]}
            share = None
        ent["demo_share_of_log"] = None if share is None else 1.0 - share
        # mode 2's copy events per timed frame [I]: the cap copies scale with the demo's bytes, the sync
        # drains with the frames (swaps)
        fb = ent["B"]["mid"] * frames_timed / tot_b3
        ev = {}
        for k, v in m2.items():
            ev[k] = (v * fb / frames_timed) if k in ("d_cap", "d_wrap") else (v / swaps)
        ent["m2_events_per_frame"] = ev
        ent["m2_bytes_per_event"] = {k: (m2b[k] / m2[k] if m2[k] else 0.0) for k in m2}
        out["titles"][t] = ent
    return out


def main():
    d = build()
    with open(os.path.join(HERE, "data.json"), "w") as f:
        json.dump(d, f, indent=1)
    for t, e in d["titles"].items():
        ft = e["frame_ms"]
        print(f"{t:6s} frames {e['frames_timed']:5d}  m0 {ft['m0']['mean']:.3f} (sd {ft['m0']['sd']:.3f}) "
              f"m2 {ft['m2']['mean']:.3f} m3 {ft['m3']['mean']:.3f} ms;  d2 {e['d2_ms']:+.3f} +- {e['d2_se']:.3f}  "
              f"d3 {e['d3_ms']:+.3f} +- {e['d3_se']:.3f}  rates {e['rate2_pct']:+.2f} {e['rate3_pct']:+.2f} %")
        print(f"       B {e['B']['lo']:.0f}..{e['B']['hi']:.0f}  D {e['D']['lo']:.0f}..{e['D']['hi']:.0f}  "
              f"m2 events/frame " + ", ".join(f"{k[2:]} {v:.2f}" for k, v in e["m2_events_per_frame"].items()))
    for n, sp in d["trace_splits"].items():
        print(n, {k: (round(v, 1) if isinstance(v, float) else v) for k, v in sp.items()})


if __name__ == "__main__":
    main()
