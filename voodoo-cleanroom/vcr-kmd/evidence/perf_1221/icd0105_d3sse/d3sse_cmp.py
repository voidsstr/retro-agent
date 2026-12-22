#!/usr/bin/env python3
"""d3sse_cmp.py - the DOOM 3 A/B of a v56k_aa_round round, from the timedemo's own line (clean-room lane,
ICD 0.1.105 candidate RETROGL_D3PALSSE, 2026-12-21). Read-only: it reads the round's folder and prints.

round.json rounds DOOM 3's fps to 0.1, which is 0.8 % of the ~11.9 fps DOOM 3 runs at 640x480 on .124,
and this candidate is expected to be worth ~1 %. The engine's own line in each cell's game log,
"2148 frames rendered in 180.3 seconds = 11.9 fps", has the seconds to 0.1 s: 0.06 % of the run. So
this takes fps = frames / seconds from that line, per cell, and compares the arms:

  on   cells named <on prefix>N   (default d3_on: the default build, RETROGL_D3PALSSE unset = SSE)
  off  cells named <off prefix>N  (default d3_off: RETROGL_D3PALSSE=0 = 0.1.104's integer builders)

It prints every cell in round order, then per mode (the WxH_depth in the game log's name: arms are
only ever compared at one resolution) each arm's mean / min / max, the difference of the means, and
whether the arms SEPARATE (every on cell faster than every off cell, or the reverse). Exit status:
0 parsed, 2 a timed cell has no frames line, or the cells of one mode did not all play the same
number of frames (a different demo or a cut-short run - the comparison would be meaningless).

  python3 d3sse_cmp.py round_d3sse [--on d3_on] [--off d3_off]
"""
import argparse
import json
import re
import sys
from pathlib import Path

FRAMES = re.compile(r"(\d+) frames rendered in ([0-9.]+) seconds = ([0-9.]+) fps")


MODE = re.compile(r"doom3-[^_]+_(\d+x\d+_\d+)_")


def cell_line(d):
    """(mode, frames, seconds) of the last timedemo line in a cell folder's DOOM 3 log, or None."""
    hits = []
    for log in sorted(d.glob("doom3-*.log")):
        m = MODE.match(log.name)
        hits += [(m.group(1) if m else "?",) + h for h in FRAMES.findall(log.read_text("latin-1", "replace"))]
    if not hits:
        return None
    mode, n, s, _ = hits[-1]
    return mode, int(n), float(s)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("round")
    ap.add_argument("--on", default="d3_on")
    ap.add_argument("--off", default="d3_off")
    a = ap.parse_args()
    rd = Path(a.round)
    try:
        order = [c["name"] for c in json.loads((rd / "round.json").read_text())["cells"]]
    except (OSError, ValueError, KeyError):
        order = []
    names = order + sorted(p.name for p in rd.iterdir() if p.is_dir() and p.name not in order)
    arms, frames, bad = {}, {}, []
    print(f"{'cell':<12s} {'arm':<5s} {'mode':<11s} {'frames':>6s} {'seconds':>8s} {'fps':>8s}")
    for name in names:
        d = rd / name
        if not d.is_dir():
            continue
        arm = "on" if name.startswith(a.on) else "off" if name.startswith(a.off) else "-"
        got = cell_line(d)
        if got is None:
            print(f"{name:<12s} {arm:<5s} {'-':<11s} {'-':>6s} {'-':>8s} {'-':>8s}   no frames line")
            if arm != "-":
                bad.append(f"{name}: no frames line")
            continue
        mode, n, s = got
        fps = n / s
        print(f"{name:<12s} {arm:<5s} {mode:<11s} {n:>6d} {s:>8.1f} {fps:>8.4f}")
        if arm != "-":
            arms.setdefault(mode, {"on": [], "off": []})[arm].append(fps)
            frames.setdefault(mode, set()).add(n)
    for mode in sorted(arms):
        if len(frames[mode]) > 1:
            bad.append(f"{mode}: the timed cells played different frame counts {sorted(frames[mode])}")
        print(f"-- {mode}")
        for arm in ("on", "off"):
            v = arms[mode][arm]
            if v:
                print(f"{arm:<4s} n={len(v)} mean {sum(v) / len(v):.4f} fps  min {min(v):.4f}  "
                      f"max {max(v):.4f}  spread {(max(v) / min(v) - 1) * 100:.2f} %")
        on, off = arms[mode]["on"], arms[mode]["off"]
        if on and off:
            mon, moff = sum(on) / len(on), sum(off) / len(off)
            sep = ("on faster in every cell" if min(on) > max(off) else
                   "off faster in every cell" if max(on) < min(off) else "the arms overlap")
            print(f"on / off - 1 = {(mon / moff - 1) * 100:+.2f} %  ({sep})")
    for b in bad:
        print("!!!", b)
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
