"""cropsheet.py OUT.png SCALE X0 Y0 W H LABEL3DFX DIR3DFX FRAME3DFX [LABEL DIR FRAME]... : panels of one crop,
nearest-neighbour scaled, each labelled; the last panel is a difference mask of the LAST image against the
first (yellow = any channel differs, red = a channel differs by > 8)."""
import sys
import numpy as np
from PIL import Image, ImageDraw
out, scale, x0, y0, w, h = sys.argv[1], int(sys.argv[2]), *map(int, sys.argv[3:7])
rest = sys.argv[7:]
items = [(rest[i], rest[i + 1], int(rest[i + 2])) for i in range(0, len(rest), 3)]
imgs = []
for label, d, n in items:
    im = Image.open('%s/shot_%04d.png' % (d, n)).convert('RGB').crop((x0, y0, x0 + w, y0 + h))
    imgs.append((label + ' (frame %d)' % n, im))
ref = np.asarray(imgs[0][1]).astype(int)
last = np.asarray(imgs[-1][1]).astype(int)
dd = np.abs(last - ref).max(-1)
mask = (ref // 3).astype(np.uint8)
mask[dd > 0] = (255, 255, 0)
mask[dd > 8] = (255, 0, 0)
imgs.append(('%s vs %s: %d px differ, %d by > 8' % (items[-1][0], items[0][0], int((dd > 0).sum()), int((dd > 8).sum())),
             Image.fromarray(mask)))
pw, ph = w * scale, h * scale
cols = 2 if len(imgs) == 4 else len(imgs)
rows = (len(imgs) + cols - 1) // cols
sheet = Image.new('RGB', (cols * pw, rows * (ph + 16)), (0, 0, 0))
dr = ImageDraw.Draw(sheet)
for i, (label, im) in enumerate(imgs):
    cx, cy = (i % cols) * pw, (i // cols) * (ph + 16)
    sheet.paste(im.resize((pw, ph), Image.NEAREST), (cx, cy + 16))
    dr.text((cx + 4, cy + 2), label, fill=(255, 255, 255))
sheet.save(out, optimize=True)
print(out, sheet.size)
