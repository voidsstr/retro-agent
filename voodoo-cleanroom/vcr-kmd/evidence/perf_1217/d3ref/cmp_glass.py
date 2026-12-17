"""The three glass frames facesky flagged (demo1 frames 1400, 1500, 1700; regions from
perf_1216/facesky/README.md): the V5 defaults (RETROGL_CUBEMAP=skip), the V5 face mode and
the llvmpipe reference (cube maps in hardware-equivalent full GL), side by side at 2x, with
each image's mean level in the region and its mean absolute difference from the reference.
Usage: cmp_glass.py <facesky shots dir> <reference pngs dir> <out dir>"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np
FS, REF, OUT = (Path(a) for a in sys.argv[1:4])
REGIONS = {1400: (480, 176, 624, 272), 1500: (552, 148, 640, 252), 1700: (436, 164, 636, 356)}
for frame, box in REGIONS.items():
    i = frame // 100 - 1
    ims = {"V5 defaults": FS / f"fs_def_640x480_{i}.png", "V5 face": FS / f"fs_face_640x480_{i}.png",
           "llvmpipe reference": REF / f"ref_640x480_{i}.png"}
    ims = {k: Image.open(v).convert("RGB") for k, v in ims.items()}
    w, h = box[2] - box[0], box[3] - box[1]
    sheet = Image.new("RGB", (3 * 2 * w + 20, 2 * h + 18), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for k, (name, im) in enumerate(ims.items()):
        sheet.paste(im.crop(box).resize((2 * w, 2 * h), Image.NEAREST), (k * (2 * w + 10), 18))
        d.text((k * (2 * w + 10) + 4, 3), f"{name} - frame {frame}", fill=(0, 0, 0))
    sheet.save(OUT / f"glass_{frame}.png", optimize=True)
    ref = np.asarray(ims["llvmpipe reference"].crop(box), dtype=np.float32)
    for name, im in ims.items():
        a = np.asarray(im.crop(box), dtype=np.float32)
        print(f"frame {frame}  {name:18s} mean {a.mean():6.1f}  |diff from reference| {np.abs(a - ref).mean():5.1f}")
