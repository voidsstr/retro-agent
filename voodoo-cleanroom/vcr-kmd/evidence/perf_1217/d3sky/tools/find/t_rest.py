"""Where would a 32x32 player box come to rest under a setviewpos eye (floor contact = highest
collision surface under the box footprint)? Reports the rise above the centre floor."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
base, m = sys.argv[1], sys.argv[2]
w, st = build(base, m, verbose=False)
g = np.linspace(-16, 16, 9)
for spec in sys.argv[3:]:
    x, y, ez = [float(v) for v in spec.split(',')]
    top = ez - 67.75 + 16.0          # Teleport traces 16 units down from (origin + eps)
    O = np.array([[x + a, y + b, top] for a in g for b in g])
    D = np.tile([0, 0, -1.0], (len(O), 1))
    r = w.rc.cast(O, D, mode=1, tmax=64)
    fz = np.where(r['mat'] >= 0, top - r['t'], -1e9)
    print('%s eye %s: centre floor %.2f  box rests on %.2f  (eye would be %.2f)' % (m, spec, ez - 68, fz.max(), fz.max() + 68))
