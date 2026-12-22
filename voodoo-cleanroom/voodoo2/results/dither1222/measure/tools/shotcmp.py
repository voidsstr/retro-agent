#!/usr/bin/env python3
"""Compare two runs' frames by content: each frame of X against Y's frames n-W..n+W (closest kept,
ties in the order 0, +1, -1, +2, ...). Per frame: the offset, the pixels whose largest channel gap is
> 8 (the lane metric, q1shots.py THRESH) and the pixels that differ at all.
usage: shotcmp.py X_dir Y_dir [--window 3] [--json out.json] [--label "X vs Y"]"""
import argparse, json, os, statistics, sys
from PIL import Image, ImageChops

def load(folder):
    got = {}
    for n in os.listdir(folder):
        if n.startswith("shot_") and n.endswith(".png"):
            got[int(n[5:-4])] = Image.open(os.path.join(folder, n)).convert("RGB")
    return got

def gap(a, b):
    r, g, bb = ImageChops.difference(a, b).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), bb).histogram()

def offsets(w):
    out = [0]
    for k in range(1, w + 1):
        out += [k, -k]
    return out

def compare(X, Y, window=3, thresh=8):
    per = {}
    for n, img in sorted(X.items()):
        cand = []
        for rank, k in enumerate(offsets(window)):
            if n + k in Y:
                h = gap(img, Y[n + k])
                cand.append((sum(h[thresh + 1:]), rank, k, sum(h[1:]), max(i for i, v in enumerate(h) if v) if any(h[1:]) else 0))
        if cand:
            px, _r, k, exact, maxgap = min(cand)
            per[n] = {"offset": k, "px_gt8": px, "px_any": exact, "max_gap": maxgap}
    return per

def summarize(per, total=307200):
    if not per:
        return {"frames": 0}
    offs = [v["offset"] for v in per.values()]
    dom = max(set(offs), key=offs.count)
    inn = {n: v for n, v in per.items() if v["offset"] == dom}
    def stats(d):
        g = [v["px_gt8"] for v in d.values()]
        a = [v["px_any"] for v in d.values()]
        return {"frames": len(d), "median_gt8": statistics.median(g), "max_gt8": max(g),
                "max_gt8_frame": max(d, key=lambda n: d[n]["px_gt8"]),
                "median_any": statistics.median(a), "max_any": max(a)}
    return {"of_px": total, "dominant_offset": dom,
            "offsets": {str(k): offs.count(k) for k in sorted(set(offs))},
            "all": stats(per), "at_dominant_offset": stats(inn),
            "bar": "median 0 and max <= 11 of 307,200 (> 8 in a channel)",
            "within_bar_all": stats(per)["median_gt8"] == 0 and stats(per)["max_gt8"] <= 11,
            "within_bar_dominant": stats(inn)["median_gt8"] == 0 and stats(inn)["max_gt8"] <= 11}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("x"); ap.add_argument("y")
    ap.add_argument("--window", type=int, default=3)
    ap.add_argument("--json")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    per = compare(load(a.x), load(a.y), a.window)
    out = {"label": a.label, "x": a.x, "y": a.y, "window": a.window, "summary": summarize(per),
           "per_frame": {str(n): v for n, v in sorted(per.items())}}
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)
    s = out["summary"]
    print(a.label, json.dumps(s))
    for n, v in sorted(per.items()):
        print("  %4d  off %+d  >8 %6d  any %6d  maxgap %3d" % (n, v["offset"], v["px_gt8"], v["px_any"], v["max_gap"]))
