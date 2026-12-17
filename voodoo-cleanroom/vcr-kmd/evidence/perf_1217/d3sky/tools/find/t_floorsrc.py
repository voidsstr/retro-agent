"""What is the floor under each eye made of (brush / patch / model), and is its owner non-solid in
game ("noclipmodel" "1" or "solid" "0")?"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
base, m = sys.argv[1], sys.argv[2]
w, st = build(base, m, verbose=False)
for spec in sys.argv[3:]:
    x, y, ez = [float(v) for v in spec.split(',')]
    out = []
    for dx, dy in ((0, 0), (-16, -16), (16, -16), (-16, 16), (16, 16)):
        r = w.rc.cast(np.array([x + dx, y + dy, ez]), np.array([[0, 0, -1.0]]), mode=1, tmax=200)
        ref = int(r['ref'][0])
        if r['mat'][0] < 0:
            out.append('none'); continue
        if ref >= 0:
            e = w.ents[w.bent[ref]]; kind = 'brush'
        else:
            e = w.ents[w.tsrc[-ref - 1]]
            kind = 'patch' if not e.kv.get('model', '').lower().endswith(('.lwo', '.ase')) else 'model'
        flags = [k + '=' + e.kv[k] for k in ('noclipmodel', 'solid') if k in e.kv]
        out.append('%s %s/%s dz=%.1f %s %s' % (kind, e.kv.get('classname'), e.kv.get('name', ''), float(r['t'][0]) - 68,
                                              w.mt.names[r['mat'][0]].split('/')[-1], flags or ''))
    print(m, spec)
    for o in out:
        print('    ', o)
