#!/usr/bin/env python3
"""Column by column across a region, the cube-map lookup of the reference and of the V5, from the four
cube sets (harness/mkcubesets.py): the face most of the column's pixels sample and its share, the
mean (s, t) on that face, and the reflection's weight (white - black, mean of R, G, B). A pixel is
counted only where white - black is at least 12 in every channel and the white frame is not clipped
(cmp_cubesets.py). Reference frames: cubesets/ref_<set>_640x480_<i>.png; V5: v5/cs95_<set>_640x480_<i>.png.
Usage: [V5TAG=cs96] strip_lookup.py <frame index> <x0> <x1> <y0> <y1> [step]"""
import sys
from pathlib import Path
from PIL import Image
import numpy as np
import os

HERE = Path(__file__).resolve().parent
i = int(sys.argv[1]); x0, x1, y0, y1 = (int(v) for v in sys.argv[2:6])
step = int(sys.argv[6]) if len(sys.argv) > 6 else 2
MIN = 12.0
FACES = np.array([(1, 0, 0), (0, 1, 1), (0, 1, 0), (1, 0, 1), (0, 0, 1), (1, 1, 0)], np.float32)
NAMES = ["+X", "-X", "+Y", "-Y", "+Z", "-Z"]
PAT = {"ref": "cubesets/ref_{s}_640x480_{i}.png", "V5": "v5/" + os.environ.get("V5TAG", "cs95") + "_{s}_640x480_{i}.png"}


def lookup(side):
    f = {s: np.asarray(Image.open(HERE / PAT[side].format(s=s, i=i)).convert("RGB"), dtype=np.float32)
         for s in ("faceid", "uvid", "black", "white")}
    w = f["white"] - f["black"]
    ok = (w.min(axis=2) >= MIN) & (f["white"].max(axis=2) < 250)
    with np.errstate(divide="ignore", invalid="ignore"):
        col = (f["faceid"] - f["black"]) / np.maximum(w, 1e-3)
        st = (f["uvid"] - f["black"]) / np.maximum(w, 1e-3)
    face = np.argmin(((col[..., None, :] - FACES[None, None]) ** 2).sum(axis=3), axis=2)
    return w.mean(axis=2), ok, face, st


L = {k: lookup(k) for k in PAT}
print(f"frame {(i + 1) * 100}, rows {y0}-{y1 - 1}: per column, the face most pixels sample (share), mean s, t on it, mean weight")
print("   x  | " + " | ".join(f"{k:^27s}" for k in L))
for x in range(x0, x1, step):
    cells = []
    for k, (w, ok, face, st) in L.items():
        c = ok[y0:y1, x]
        if not c.any():
            cells.append(f"{'-':^9s} weight {w[y0:y1, x].mean():5.1f}    ")
            continue
        fc = face[y0:y1, x][c]
        top = np.bincount(fc, minlength=6).argmax()
        sel = c.copy(); sel[c] = fc == top
        s_, t_ = st[y0:y1, x, 0][sel].mean(), st[y0:y1, x, 1][sel].mean()
        cells.append(f"{NAMES[top]} {100 * (fc == top).mean():3.0f}% {s_:4.2f},{t_:4.2f} w {w[y0:y1, x][c].mean():5.1f}")
    print(f"{x:5d} | " + " | ".join(cells))
