"""hell1_b: the V5's flat red quad against the llvmpipe reference. Counts the pixels of exactly
(199, 0, 10) in each, how many of them coincide, and how far the frames differ outside the quad
(skip and face against the reference: face should match the sky, skip leaves it black).
Usage: cmp_hell1_b.py <d3sky shots dir> <reference png>"""
import sys
from PIL import Image
import numpy as np
D, REF = sys.argv[1], sys.argv[2]
ld = lambda p: np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)
r = ld(REF)
quad_r = np.all(r == (199, 0, 10), axis=2)
print(f"reference: {quad_r.sum():,} pixels of exactly (199, 0, 10)")
for n in ("skip95", "face95", "skip", "face", "skipnv", "facenv"):
    try: v = ld(f"{D}/{n}_hell1_b.png")
    except FileNotFoundError: continue
    q = np.all(v == (199, 0, 10), axis=2)
    out = ~(q | quad_r)
    print(f"{n:7s}: {q.sum():,} quad pixels, {(q & quad_r).sum():,} in the same places as the reference "
          f"({(q ^ quad_r).sum():,} differ); outside the quad mean |V5 - reference| {np.abs(v - r)[out].mean():.1f}")
