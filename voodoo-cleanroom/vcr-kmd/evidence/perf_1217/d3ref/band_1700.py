"""Frame 1700's band (facesky: 'a lighter vertical band at the pane's left edge may be a
cube-face boundary or simply that face's content'): x 430-540, y 160-360 of the V5 face mode,
the llvmpipe reference and the V5 defaults at 4x with levels x3 (band_1700_x4.png), and the
column means over rows 200-329 for x 436-499 with the three largest column-to-column steps.
Usage: band_1700.py <facesky shots dir> <reference pngs dir> <out dir>"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np
FS, REF, OUT = (Path(a) for a in sys.argv[1:4])
box = (430, 160, 540, 360)
ims = [("V5 face", Image.open(FS / "fs_face_640x480_16.png").convert("RGB")),
       ("llvmpipe", Image.open(REF / "ref_640x480_16.png").convert("RGB")),
       ("V5 defaults", Image.open(FS / "fs_def_640x480_16.png").convert("RGB"))]
w, h = box[2] - box[0], box[3] - box[1]
sheet = Image.new("RGB", (3 * (4 * w + 10), 4 * h + 16), (255, 255, 255))
d = ImageDraw.Draw(sheet)
for k, (n, im) in enumerate(ims):
    a = np.clip(np.asarray(im.crop(box), dtype=np.float32) * 3.0, 0, 255).astype(np.uint8)
    sheet.paste(Image.fromarray(a).resize((4 * w, 4 * h), Image.NEAREST), (k * (4 * w + 10), 16))
    d.text((k * (4 * w + 10) + 4, 2), f"{n} x{box[0]}-{box[2]} y{box[1]}-{box[3]} levels x3", fill=(0, 0, 0))
sheet.save(OUT / "band_1700_x4.png", optimize=True)
for n, im in ims[:2]:
    a = np.asarray(im, dtype=np.float32).mean(axis=2)[200:330, 436:500].mean(axis=0)
    g = np.abs(np.diff(a)); top = np.argsort(g)[-3:][::-1]
    print(f"{n:9s} cols 436-499:", " ".join(f"{v:4.0f}" for v in a))
    print(f"{n:9s} largest steps at x =", [int(436 + j) for j in top], "sizes", [round(float(g[j]), 1) for j in top])
