"""Does the player box at a setviewpos eye position overlap any trigger brush?
  python3 -I t_triggers.py <base> <map> X,Y,EYEZ ...
Player box: origin = eye - (68 - 0.25) (Cmd_SetViewpos_f), bounds x/y +-16, z 0..74."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
base, m = sys.argv[1], sys.argv[2]
w, st = build(base, m, verbose=False)
trig = [(bi, w.ents[e]) for bi, e in enumerate(w.bent) if w.ents[e].kv.get('classname', '').startswith('trigger_')]
print(m, 'trigger brushes:', len(trig))
gx = np.linspace(-16, 16, 5)
gz = np.linspace(0, 74, 9)
for spec in sys.argv[3:]:
    x, y, ez = [float(v) for v in spec.split(',')]
    org = np.array([x, y, ez - 67.75])
    P = np.array([[org[0] + a, org[1] + b, org[2] + c] for a in gx for b in gx for c in gz])
    hits = {}
    near = []
    for bi, e in trig:
        Pw = w.brush_planes[bi]
        V = w.brush_verts[bi]
        c = V.mean(axis=0)
        inside = np.all(P @ Pw[:, :3].T + Pw[:, 3] <= 0.0, axis=1)
        if inside.any():
            hits[e.kv.get('name', '?')] = (e.kv.get('classname'), {k: v for k, v in e.kv.items() if k.startswith('target') or k in ('call', 'wait')})
        d = np.linalg.norm(np.clip(org + [0, 0, 37], V.min(axis=0), V.max(axis=0)) - (org + [0, 0, 37]))
        if d < 192:
            near.append((round(float(d)), e.kv.get('classname'), e.kv.get('name')))
    print(' eye %s: inside %d trigger(s) %s' % (spec, len(hits), hits))
    print('    triggers within 192u of the box:', sorted(set(near))[:8])
