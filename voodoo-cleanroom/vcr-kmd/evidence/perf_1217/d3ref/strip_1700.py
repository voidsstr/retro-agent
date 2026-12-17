#!/usr/bin/env python3
"""Frame 1700's pane, column by column (means over rows 200-329, x 440-498): the V5 defaults and
face mode (facesky, ICD 0.1.94), the reference with every cube face black (no reflection at all) and
with DOOM 3's own cube maps, and the reference's reflection alone with the faceid set (faceid - black:
-X cyan, +Y green ... see harness/mkcubesets.py). A column where the V5 face frame sits below the
reference but its defaults frame sits on the black one is a column where face mode adds less
reflection than full OpenGL does.
Usage: strip_1700.py <facesky shots dir> <reference pngs dir> <cube-set pngs dir>"""
import sys
from pathlib import Path
from PIL import Image
import numpy as np
FS, REF, CS = (Path(a) for a in sys.argv[1:4])
ld = lambda p: np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
i = 16
dflt, face = ld(FS / f"fs_def_640x480_{i}.png"), ld(FS / f"fs_face_640x480_{i}.png")
ref, blk, fid = ld(REF / f"ref_640x480_{i}.png"), ld(CS / f"ref_black_640x480_{i}.png"), ld(CS / f"ref_faceid_640x480_{i}.png")
rows = slice(200, 330)
print("  x   V5 def  V5 face  ref black   ref   V5 face-def  ref-black   ref faceid-black (R, G, B)")
for x in range(440, 500, 2):
    c = (fid - blk)[rows, x].mean(axis=0)
    m = lambda a: a[rows, x].mean()
    print(f"{x:4d} {m(dflt):7.1f} {m(face):8.1f} {m(blk):10.1f} {m(ref):6.1f} {m(face) - m(dflt):11.1f} {m(ref) - m(blk):10.1f}"
          f"   ({c[0]:5.1f}, {c[1]:5.1f}, {c[2]:5.1f})")
