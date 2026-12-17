import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
base, m = sys.argv[1], sys.argv[2]
w, st = build(base, m, verbose=False)
for e in w.ents:
    cls = e.kv.get('classname', '')
    if not (cls.startswith('monster_') or cls.startswith('item_') or cls.startswith('ammo_') or cls == 'info_player_start'):
        continue
    if cls.startswith('monster_flying') or 'origin' not in e.kv: continue
    o = np.array([float(v) for v in e.kv['origin'].split()[:3]])
    r = w.rc.cast(o + [0, 0, 2.0], np.array([[0, 0, -1.0]]), mode=1, tmax=512)
    ref = r['ref'][0]; t = r['t'][0]
    if r['mat'][0] < 0 or ref >= 0: continue
    src = w.ents[w.tsrc[-ref - 1]]
    mod = src.kv.get('model', '')
    if not mod.lower().endswith('.ase'): continue
    # also: what does a ray from 64 above hit going down (all hits)
    ht, hn, hr = w.rc.allhits(o + [0, 0, 64.0], np.array([0, 0, -1.0]), tmax=256)
    def nm(rf):
        if rf >= 0:
            return 'brush:' + w.ents[w.bent[rf]].kv.get('classname', '')
        s2 = w.ents[w.tsrc[-rf - 1]]
        return ('tri:' + s2.kv.get('model', s2.kv.get('classname', '')).split('/')[-1]) + ':' + w.mt.names[w.tmat[-rf - 1]].split('/')[-1]
    print('%-28s %-22s dz %7.2f  model %s  floor-mat %s' % (e.kv.get('name', '')[:28], cls[:22], t - 2, mod.split('/')[-1], w.mt.names[r['mat'][0]]))
    print('      all hits below +64:', [(round(float(a) - 64, 1), nm(int(b))) for a, b in zip(ht[:6], hr[:6])])
