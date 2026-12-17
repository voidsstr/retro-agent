import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from PIL import Image
from buildworld import build
from render import view_image
from skyfind import refine
base, outdir, m = sys.argv[1], sys.argv[2], sys.argv[3]
w, st = build(base, m, verbose=False)
imgs = []
for k, spec in enumerate(sys.argv[4:]):
    x, y, z, yaw = [float(v) for v in spec.split(',')]
    eye = np.array([x, y, z + 68.0])
    v, yy, r, sf, so = refine(w, eye, yaw, span=14, step=2)
    img, fs, fo, rr = view_image(w, eye, yy, 320, 240)
    print('%d %s: eye %s yaw %.0f  64x48 sky %.3f  | 320x240 sky %.3f' % (k, spec, eye.tolist(), yy, v, fs))
    imgs.append(img)
n = len(imgs); cols = 3; rows = (n + cols - 1) // cols
sheet = np.zeros((rows * 244, cols * 324, 3), np.uint8)
for i, im in enumerate(imgs):
    r_, c_ = divmod(i, cols)
    sheet[r_*244:r_*244+240, c_*324:c_*324+320] = im
Image.fromarray(sheet).save(os.path.join(outdir, '%s_sheet.png' % m))
