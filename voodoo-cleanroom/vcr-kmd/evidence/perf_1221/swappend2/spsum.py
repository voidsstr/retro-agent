#!/usr/bin/env python3
"""Summarise the swap-pending confirmation (perf_1221/swappend2): per title, the fps of each
FX_GLIDE_SWAPPENDINGCOUNT arm in cell order, its median, and each arm against 2 (the ICD's
default since 0.1.x - fxapi.c fx_perf_defaults). Warm-up cells are listed, never counted.
Reads round_main/round.json and round_tse/round.json; prints to stdout."""
import json, os, re, statistics, sys

here = os.path.dirname(os.path.abspath(__file__))
rows = {}
order = []
for r in ("round_main", "round_tse"):
    p = os.path.join(here, r, "round.json")
    if not os.path.exists(p):
        print(f"!!! {r}/round.json is missing")
        continue
    for c in json.load(open(p))["cells"]:
        m = re.match(r"(.+)_(warm|p(\d)[a-h])$", c["name"])
        if not m:
            print(f"!!! cell {c['name']} not understood")
            continue
        t = m.group(1)
        if t not in rows:
            rows[t] = {"warm": [], "arms": {}}
            order.append(t)
        fps = c.get("fps")
        if c.get("bench_rc", 0) != 0 or not fps:
            print(f"!!! {c['name']}: rc={c.get('bench_rc')} fps={fps} - not counted")
            continue
        if m.group(2) == "warm":
            rows[t]["warm"].append(fps)
        else:
            rows[t]["arms"].setdefault(int(m.group(3)), []).append((c["name"], fps))
bad = 0
for t in order:
    arms = rows[t]["arms"]
    print(f"== {t}  (warm-up, not counted: {rows[t]['warm']})")
    base = statistics.median(f for _, f in arms[2]) if 2 in arms else None
    for p in sorted(arms):
        fs = [f for _, f in arms[p]]
        med = statistics.median(fs)
        rel = f"{(med / base - 1) * 100:+.1f} % vs 2" if base and p != 2 else ""
        print(f"   {p}: {' / '.join(f'{f:g}' for f in fs):40s} median {med:7.2f}  {rel}")
    if 2 in arms:
        for p in sorted(arms):
            if p == 2:
                continue
            lo = min(f for _, f in arms[p]); hi2 = max(f for _, f in arms[2])
            print(f"   {p} vs 2: every {p} run above every 2 run: {'yes' if lo > hi2 else 'no'}"
                  f" (min {p} {lo:g}, max 2 {hi2:g})")
sys.exit(0)
