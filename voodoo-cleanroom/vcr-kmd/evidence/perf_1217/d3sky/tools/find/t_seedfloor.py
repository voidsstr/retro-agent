"""Model placement check: gameplay entities placed by the designers stand on floors.
For each item/monster origin, cast a collision ray down from origin+2 and report how far
below the floor is and whether it is a brush, a patch or a static model triangle."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
base = sys.argv[1]
for m in sys.argv[2:]:
    w, st = build(base, m, verbose=False)
    rows = []
    for e in w.ents:
        cls = e.kv.get('classname', '')
        if not (cls.startswith('monster_') or cls.startswith('item_') or cls.startswith('ammo_') or cls == 'info_player_start'):
            continue
        if cls.startswith('monster_flying') or 'origin' not in e.kv: continue
        o = np.array([float(v) for v in e.kv['origin'].split()[:3]])
        r = w.rc.cast(o + [0, 0, 2.0], np.array([[0, 0, -1.0]]), mode=1, tmax=512)
        ref = r['ref'][0]; t = r['t'][0]
        if r['mat'][0] < 0: rows.append(('none', 999)); continue
        if ref >= 0: kind = 'brush'
        else:
            ti = -ref - 1; src = w.ents[w.tsrc[ti]]
            mod = src.kv.get('model', '')
            kind = 'model:' + mod.split('.')[-1].lower() if mod.lower().endswith(('.lwo', '.ase')) else 'patch'
        rows.append((kind, t - 2.0))
    print(m)
    for kind in sorted(set(k for k, _ in rows)):
        dz = np.array([d for k, d in rows if k == kind])
        print('   %-10s n=%3d  |dz|<=1: %3d  1<|dz|<=8: %3d  >8: %3d   median %.2f' % (kind, len(dz), (np.abs(dz) <= 1).sum(), ((np.abs(dz) > 1) & (np.abs(dz) <= 8)).sum(), (np.abs(dz) > 8).sum(), np.median(dz)))
