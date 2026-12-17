"""Per-pixel first-hit classes for a DOOM 3 viewpoint at WxH (90-degree 4:3 view, pitch 0):
writes <out>_mask.png (R = first hit is sky, G = first hit translucent with sky behind it,
B = first hit translucent with something else behind) and prints the shares.
  python3 -I mask.py <base> <map> <out prefix> X Y Z YAW W H"""
import sys, os
sys.path.insert(0, '/tmp/claude-1000/s/853737761776/scratchpad/d3sky_tools')
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from PIL import Image
from buildworld import build
from world import view_dirs, TRANSL

base, mapname, out = sys.argv[1], sys.argv[2], sys.argv[3]
X, Y, Z, YAW = (float(v) for v in sys.argv[4:8]); W, H = int(sys.argv[8]), int(sys.argv[9])
w, _ = build(base, mapname, verbose=False)
D = view_dirs(YAW, W, H, pitch_deg=0.0)
r = w.rc.cast(np.array((X, Y, Z), dtype=np.float64), D, mode=0)
first, behind = r['mat'], r['omat']
sky_first = (first >= 0) & w.matsky[np.maximum(first, 0)]
transl = (first >= 0) & (r['cls'] == TRANSL)
sky_behind = transl & (behind >= 0) & w.matsky[np.maximum(behind, 0)]
other_behind = transl & ~sky_behind
img = np.zeros((H * W, 3), np.uint8)
img[sky_first, 0] = 255; img[sky_behind, 1] = 255; img[other_behind, 2] = 255
Image.fromarray(img.reshape(H, W, 3)).save(out + '_mask.png')
print(f"{os.path.basename(out)}: sky first-hit {sky_first.mean():.4f}, glass with sky behind {sky_behind.mean():.4f}, glass other {other_behind.mean():.4f}")
