"""Debug renders: a false-colour view from an eye/yaw, and a top-down map of spots.

  python3 -I render.py view <base> <map> <out.png> X Y Z YAW [W H]
  python3 -I render.py top <base> <out dir> <map> [marks X,Y,... ]

View colours: sky = blue, translucent first hit = cyan tint over what is behind,
opaque = grey by distance (lighter near) with a per-material tint, caulk/void = red,
no hit at all = magenta.
"""
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from buildworld import build  # noqa: E402
from world import view_dirs, SEAL, TRANSL  # noqa: E402


def view_image(w, eye, yaw, W=320, H=240, pitch=0.0):
    D = view_dirs(yaw, W, H, pitch_deg=pitch)
    r = w.rc.cast(np.array(eye, dtype=np.float64), D, mode=0)
    img = np.zeros((W * H, 3))
    t = r['ot']
    omat = r['omat']
    for i in range(W * H):
        pass
    tint = np.zeros((len(w.mt.names), 3))
    for i, n in enumerate(w.mt.names):
        h = zlib.crc32(n.encode())
        tint[i] = [(h & 255) / 255.0, ((h >> 8) & 255) / 255.0, ((h >> 16) & 255) / 255.0]
    shade = np.clip(1.0 - np.log1p(np.maximum(t, 1)) / np.log1p(8000), 0.15, 1.0)
    base = 0.6 * shade[:, None] + 0.4 * shade[:, None] * tint[np.maximum(omat, 0)]
    img[:] = base
    nohit = omat < 0
    img[nohit] = [1.0, 0.0, 1.0]
    seal = (omat >= 0) & (w.matcls[np.maximum(omat, 0)] == SEAL)
    img[seal] = [0.85, 0.1, 0.1]
    sky = (omat >= 0) & w.matsky[np.maximum(omat, 0)]
    img[sky] = [0.35, 0.55, 1.0]
    tr = (r['mat'] >= 0) & (r['cls'] == TRANSL)
    img[tr] = 0.5 * img[tr] + 0.5 * np.array([0.0, 1.0, 1.0])
    trsky = tr & sky
    img = (np.clip(img, 0, 1) * 255).astype(np.uint8).reshape(H, W, 3)
    first_sky = (r['mat'] >= 0) & w.matsky[np.maximum(r['mat'], 0)]
    return img, float(first_sky.mean()), float(sky.mean()), r


def main():
    cmd = sys.argv[1]
    if cmd == 'view':
        base, mapname, out = sys.argv[2], sys.argv[3], sys.argv[4]
        X, Y, Z, YAW = [float(v) for v in sys.argv[5:9]]
        W = int(sys.argv[9]) if len(sys.argv) > 9 else 320
        H = int(sys.argv[10]) if len(sys.argv) > 10 else 240
        w, _ = build(base, mapname, verbose=False)
        img, fs, fo, r = view_image(w, (X, Y, Z), YAW, W, H)
        Image.fromarray(img).save(out)
        print('first-hit sky %.4f, sky behind translucent %.4f' % (fs, fo))


if __name__ == '__main__':
    main()
