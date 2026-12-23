#!/usr/bin/env python3
"""hledge.py RESULTS_DIR ref=DIR B=DIR A=DIR other=DIR > out.json - the right edge (x 608-639) of Half-Life
frames 419-421 in detail: per frame and per run (B, A, other) against ref, the pixels whose largest channel
gap is > 8, split per channel into darker / brighter, the largest gap, the mean signed difference over those
pixels, how many of B's are also A's, and the columns and rows they span. iter1222 Measure stage."""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image

X0, X1 = 608, 640


def main(res, sets):
    res = Path(res)
    load = lambda k, f: np.asarray(Image.open(res / sets[k] / ("shot_%04d.png" % f)).convert("RGB"), dtype=np.int16)
    out = {"sets": sets, "box": "x %d-%d, all rows" % (X0, X1 - 1), "frames": {}}
    for f in (419, 420, 421):
        ref = load("ref", f)[:, X0:X1]
        fr = {}
        masks = {}
        for k in ("B", "A", "other"):
            d = load(k, f)[:, X0:X1] - ref
            m = (np.abs(d) > 8).any(axis=2)
            masks[k] = m
            e = {"px_gt8": int(m.sum()), "max_gap": int(np.abs(d).max())}
            if m.any():
                e["darker_gt8_RGB"] = [int((d[..., c][m] < -8).sum()) for c in range(3)]
                e["brighter_gt8_RGB"] = [int((d[..., c][m] > 8).sum()) for c in range(3)]
                e["mean_diff_over_gt8_RGB"] = [round(float(d[..., c][m].mean()), 2) for c in range(3)]
                e["mean_run_over_gt8_RGB"] = [round(float((ref + d)[..., c][m].mean()), 1) for c in range(3)]
                e["mean_ref_over_gt8_RGB"] = [round(float(ref[..., c][m].mean()), 1) for c in range(3)]
                ys, xs = np.nonzero(m)
                e["rows"] = [int(ys.min()), int(ys.max())]
                e["cols"] = [int(xs.min()) + X0, int(xs.max()) + X0]
                e["px_per_col"] = {str(int(x) + X0): int(n) for x, n in zip(*np.unique(xs, return_counts=True))}
            e["box_mean_diff_RGB"] = [round(float(d[..., c].mean()), 3) for c in range(3)]
            fr[k] = e
        fr["B_and_A_both_gt8"] = int((masks["B"] & masks["A"]).sum())
        fr["B_and_other_both_gt8"] = int((masks["B"] & masks["other"]).sum())
        out["frames"][str(f)] = fr
    json.dump(out, sys.stdout, indent=1)
    sys.stdout.write("\n")


if __name__ == "__main__":
    kv = dict(a.split("=", 1) for a in sys.argv[2:])
    main(sys.argv[1], kv)
