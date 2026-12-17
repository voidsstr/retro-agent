#!/usr/bin/env python3
"""Which cube face and which texel each pixel's reflection samples, recovered from four renders of
one frame with the cube sets of harness/mkcubesets.py. DOOM 3's glass adds src x dst_alpha, so
<set> - black is the reflection alone, and dividing by white - black removes the vertex colour and
the destination alpha:
  face = 5 x B(uvid) / B(white)  (uvid's blue is 51 x the face index: +X 0, -X 1, +Y 2, -Y 3, +Z 4, -Z 5)
  s = R(uvid) / R(white), t = G(uvid) / G(white)  (uvid's R = s, G = t inside the face)
A pixel where white - black is under 12 in any channel carries too little reflection to divide and
prints '-'; where the white frame clips at 255 the ratios read high (s or t above 1).
PATTERN names the frames with {set} and {i}, e.g. cubesets/ref_{set}_640x480_{i}.png or
v5/cs95_{set}_640x480_{i}.png.
Usage: cubemap_st.py <PATTERN> <frame index> <x0> <x1> <y0> <y1> [step]"""
import sys
from PIL import Image
import numpy as np
pat, i = sys.argv[1], int(sys.argv[2])
x0, x1, y0, y1 = (int(v) for v in sys.argv[3:7])
step = int(sys.argv[7]) if len(sys.argv) > 7 else 4
MIN = 12.0
ld = lambda s: np.asarray(Image.open(pat.format(set=s, i=i)).convert("RGB"), dtype=np.float32)
blk, wht, uv = ld("black"), ld("white"), ld("uvid")
w, u = wht - blk, uv - blk
NAMES = ["+X", "-X", "+Y", "-Y", "+Z", "-Z"]
for y in range(y0, y1, step):
    cells = []
    for x in range(x0, x1, step):
        if w[y, x].min() < MIN:
            cells.append("    -    ")
            continue
        k = int(round(5 * u[y, x, 2] / w[y, x, 2]))
        s, t = u[y, x, 0] / w[y, x, 0], u[y, x, 1] / w[y, x, 1]
        cells.append(f"{NAMES[k] if 0 <= k < 6 else '??'} {s:.2f},{t:.2f}")
    print(f"y{y:3d} " + " ".join(cells))
print("x:   " + " ".join(f"{x:^9d}" for x in range(x0, x1, step)))
