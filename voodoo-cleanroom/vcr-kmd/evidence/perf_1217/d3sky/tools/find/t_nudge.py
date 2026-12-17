"""Search a small neighbourhood of a spot for a flat, clear 32x32 footprint (every footprint sample's
collision floor within +-2 units of the centre, nothing solid inside the 74-unit box) and report the
best view there.  python3 -I t_nudge.py <base> <map> X,Y,EYEZ,YAW[,through] RADIUS STEP"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
from skyfind import refine, glass_cube_hits
base, m, spec, R, S = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
parts = spec.split(',')
x0, y0, ez0, yaw0 = [float(v) for v in parts[:4]]
through = len(parts) > 4 and parts[4] == 'through'
w, st = build(base, m, verbose=False)
g = np.linspace(-16, 16, 9)
rows = []
for dx in np.arange(-R, R + 1e-6, S):
    for dy in np.arange(-R, R + 1e-6, S):
        x, y = x0 + dx, y0 + dy
        top = ez0 + 40.0
        O = np.array([[x + a, y + b, top] for a in g for b in g])
        r = w.rc.cast(O, np.tile([0, 0, -1.0], (len(O), 1)), mode=1, tmax=200)
        if (r['mat'] < 0).any():
            continue
        fz = top - r['t']
        if fz.max() - fz.min() > 4.0:
            continue
        floor = float(fz.max())
        eye = np.array([x, y, floor + 68.0])
        # head clearance: nothing solid between floor+1 and floor+74 over the footprint
        O2 = np.array([[x + a, y + b, floor + 1.0] for a in g for b in g])
        r2 = w.rc.cast(O2, np.tile([0, 0, 1.0], (len(O2), 1)), mode=1, tmax=73)
        if (r2['mat'] >= 0).any():
            continue
        v, yy, rr, sf, so = refine(w, eye, yaw0, span=12, step=2, through=through)
        gf, gn = glass_cube_hits(w, rr)
        rows.append((float(so.mean()) if through else float(sf.mean()), gf, x, y, floor + 68.0, yy))
rows.sort(reverse=True)
for r_ in rows[:6]:
    print('eye %.0f %.0f %.2f yaw %.0f  score %.3f  cube-glass %.3f' % (r_[2], r_[3], r_[4], r_[5], r_[0], r_[1]))
