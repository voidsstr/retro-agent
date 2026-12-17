"""Every facesky frame (demo1 frames 100 ... 2100) against the llvmpipe reference: the mean
absolute difference over the whole 640x480 frame, V5 defaults and V5 face mode, and the share
of pixels where face mode is nearer the reference than the defaults by more than 8 levels
(and the reverse). Usage: cmp_frames.py <facesky shots dir> <reference pngs dir>"""
import sys
from pathlib import Path
from PIL import Image
import numpy as np
FS, REF = Path(sys.argv[1]), Path(sys.argv[2])
print("frame   |def-ref|  |face-ref|  face nearer  defaults nearer   (whole frame; nearer = by more than 8 levels)")
for i in range(21):
    ld = lambda p: np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
    d, f, r = ld(FS / f"fs_def_640x480_{i}.png"), ld(FS / f"fs_face_640x480_{i}.png"), ld(REF / f"ref_640x480_{i}.png")
    ed, ef = np.abs(d - r).mean(axis=2), np.abs(f - r).mean(axis=2)
    print(f"{(i + 1) * 100:5d}   {ed.mean():8.2f}  {ef.mean():9.2f}  {((ed - ef) > 8).mean() * 100:9.2f} %  {((ef - ed) > 8).mean() * 100:12.2f} %")
