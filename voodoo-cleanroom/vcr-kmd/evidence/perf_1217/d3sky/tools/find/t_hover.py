import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
from skyfind import refine
base, m = sys.argv[1], sys.argv[2]
w, st = build(base, m, verbose=False)
for spec in sys.argv[3:]:
    x, y, z, yaw = [float(v) for v in spec.split(',')]
    out = []
    for dh in (0, 32, 64, 128, 192):
        v, yy, r, sf, so = refine(w, np.array([x, y, z + dh]), yaw, span=20, step=2)
        out.append('+%d: %.3f@%.0f' % (dh, v, yy))
    print(spec, ' '.join(out))
