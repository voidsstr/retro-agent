#!/usr/bin/env python3
"""cmp_tl.py - does a switch change any pixel, judged against the runs' own spread (2026-12-20).

One run of a frame proves nothing on .124: DOOM 3 frames drift between two runs of one build
(perf_1217/d3ref section 2), and a frozen Quake III frame differs in a few rows in about a third of
runs with nothing changed (perf_1220/trilist/README.md). So each arm is several runs, and a frame
is judged by its CROSS-arm differences against its SAME-arm ones:

  same     the largest share of pixels changed by more than --thresh between two runs of ONE arm
  cross    the smallest and largest share changed between a run of one arm and a run of the other
  verdict  identical      - every pair, in and across the arms, is pixel-identical
           same           - nothing above --thresh anywhere (sub-threshold noise only)
           within spread  - cross max <= same max: the switch moves nothing the runs do not
           CHANGED        - a frame no arm drifts on (same 0) differs across the arms
           beyond spread  - cross max > same max on a frame that does drift: look at the frames

A run is a directory (every PNG under it, keyed by its path below it) or a path prefix
(`shots_d3/off1_` = the PNGs in shots_d3 whose names start with off1_, keyed by the rest).

  cmp_tl.py --arm off shots_d3/off1_ shots_d3/off2_ shots_d3/off3_ \\
            --arm on  shots_d3/on1_  shots_d3/on2_  shots_d3/on3_
"""
import argparse
import itertools
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def frames(run):
    p = Path(run)
    if p.is_dir():
        return {str(f.relative_to(p)): f for f in sorted(p.rglob("*.png"))}
    d, pre = p.parent, p.name
    return {f.name[len(pre):]: f for f in sorted(d.glob(pre + "*.png"))}


def load(f):
    return np.asarray(Image.open(f).convert("RGB"), dtype=np.int16)


def changed(a, b, thresh):
    """(share of pixels whose largest channel difference is above thresh, any difference at all)"""
    if a.shape != b.shape:
        return 1.0, True
    d = np.abs(a - b).max(axis=2)
    return float((d > thresh).mean()), bool(d.any())


def judge(same, cross, same_any, cross_any):
    if not same_any and not cross_any:
        return "identical"
    if max(same + cross, default=0.0) == 0.0:
        return "same"
    s = max(same, default=0.0)
    c = max(cross, default=0.0)
    if s == 0.0 and c > 0.0:
        return "CHANGED"
    if c <= s:
        return "within spread"
    return "beyond spread"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", nargs="+", action="append", required=True, metavar=("NAME", "RUN"),
                    help="an arm's name, then its runs")
    ap.add_argument("--thresh", type=int, default=8, help="levels a channel must move to count (8)")
    a = ap.parse_args(argv)
    if len(a.arm) != 2 or any(len(x) < 2 for x in a.arm):
        ap.error("two --arm, each a name and at least one run")
    (na, *ra), (nb, *rb) = a.arm
    fa = [frames(r) for r in ra]
    fb = [frames(r) for r in rb]
    keys = sorted(set().union(*(f.keys() for f in fa + fb)))
    print(f"arms: {na} x{len(ra)}, {nb} x{len(rb)}; a pixel counts when a channel moves more than "
          f"{a.thresh} levels")
    print(f"{'frame':40s} {'same max':>9s} {'cross min':>9s} {'cross max':>9s}  verdict")
    worst = []
    for k in keys:
        have_a = [f[k] for f in fa if k in f]
        have_b = [f[k] for f in fb if k in f]
        if len(have_a) < len(fa) or len(have_b) < len(fb):
            print(f"{k:40s} (missing in {len(fa) - len(have_a)} {na} run(s), "
                  f"{len(fb) - len(have_b)} {nb} run(s))")
            if not have_a or not have_b:
                worst.append("missing")
                continue
        A = [load(x) for x in have_a]
        B = [load(x) for x in have_b]
        same, same_any, cross, cross_any = [], False, [], False
        for arm in (A, B):
            for x, y in itertools.combinations(arm, 2):
                s, anyd = changed(x, y, a.thresh)
                same.append(s)
                same_any |= anyd
        for x, y in itertools.product(A, B):
            s, anyd = changed(x, y, a.thresh)
            cross.append(s)
            cross_any |= anyd
        v = judge(same, cross, same_any, cross_any)
        worst.append(v)
        sm = f"{100 * max(same):8.3f}%" if same else "        -"
        print(f"{k:40s} {sm} {100 * min(cross):8.3f}% {100 * max(cross):8.3f}%  {v}")
    bad = [v for v in worst if v in ("CHANGED", "beyond spread", "missing")]
    print("RESULT: " + ("no frame the switch changes beyond the runs' own spread" if not bad
                        else f"{len(bad)} frame(s) to look at: {', '.join(sorted(set(bad)))}"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
