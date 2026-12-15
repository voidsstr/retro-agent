#!/usr/bin/env python3
"""Summarise the VSA-100 pixel counters (our h5 Glide FX_GLIDE_STATS, fork retro3dfx-pixstats b187da7).

For each gstats_*.jsonl: the session lines' `steady.pixels` block (the longest download-free stretch -
the timed demo). The two numbers that bound what a hidden-geometry culler could save on this card:
  depth_complexity = pixels_in per screen sample per frame (1.000 = every sample drawn once),
  z_fail_ratio     = depth-test rejects / pixels_in (the VSA-100 has no early Z: each cost full fill).
Trust a block only with wrap_unsure == 0 and app_resets == 0; in 4-chip SLI without AA, by_chip
pixels_in should split ~evenly (each chip draws its own line bands) - if every chip reports ~a whole
frame, depth_complexity is 4x too high. Stencil-test rejects are NOT counted by any of the five
counters (the chip's sixth counter is not read), so a stencil-heavy title (DOOM 3) under-reports fails.

    pixstats_report.py <dir with gstats_*.jsonl>
"""
import json
import sys
from pathlib import Path


def blocks(path):
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            j = json.loads(line)
        except ValueError:
            continue
        yield j


def fmt(v, n=3):
    return "-" if v is None else (f"{v:.{n}f}" if isinstance(v, float) else str(v))


def main(d):
    d = Path(d)
    for p in sorted(d.glob("gstats_*.jsonl")):
        for j in blocks(p):
            px = (j.get("steady") or {}).get("pixels") or {}
            top = j.get("pixels") or {}
            if not px and not top:
                continue
            by = top.get("by_chip") or []
            split = [c.get("pixels_in") for c in by]
            tot_in = sum(x for x in split if isinstance(x, (int, float))) or None
            share = [round(x / tot_in, 3) for x in split] if tot_in else []
            pf = lambda k: (px.get(k) or {}).get("per_frame")
            print(f"{p.name}: {j.get('width')}x{j.get('height')} frames {j.get('frames')} "
                  f"end {j.get('end')} | steady: depth_complexity {fmt(px.get('depth_complexity'))} "
                  f"z_fail_ratio {fmt(px.get('z_fail_ratio'), 4)} | per frame in {fmt(pf('pixels_in'), 0)} "
                  f"z_fail {fmt(pf('z_fail'), 0)} a_fail {fmt(pf('a_fail'), 0)} out {fmt(pf('pixels_out'), 0)} "
                  f"| wrap_unsure {px.get('wrap_unsure')} app_resets {px.get('app_resets')} "
                  f"| chips {top.get('chips')} pixels_in share {share}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent / "pixstats_cfg5")
