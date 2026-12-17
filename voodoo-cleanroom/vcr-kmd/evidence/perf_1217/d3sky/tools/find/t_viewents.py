"""For a final view: (1) first hits that belong to a non-worldspawn entity, grouped by class, flagging
entities that spawn hidden; (2) md5/animated entities (monsters, characters, moveables) whose origin is
inside the frustum and not occluded (ray from the eye to origin+32 hits nothing nearer)."""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build
from world import view_dirs
base, m = sys.argv[1], sys.argv[2]
w, st = build(base, m, verbose=False)
for spec in sys.argv[3:]:
    x, y, z, yaw = [float(v) for v in spec.split(',')]
    eye = np.array([x, y, z])
    D = view_dirs(yaw, 64, 48)
    r = w.rc.cast(eye, D, mode=0)
    byent = {}
    for ref in r['ref']:
        if ref < -1e9:
            continue
        if ref >= 0:
            e = w.ents[w.bent[ref]]
        else:
            e = w.ents[w.tsrc[-ref - 1]]
        cls = e.kv.get('classname', '')
        if cls == 'worldspawn':
            continue
        key = (cls, e.kv.get('name', ''), e.kv.get('hide', '0'))
        byent[key] = byent.get(key, 0) + 1
    print('eye %s yaw %g: first hits on entities:' % (spec[:spec.rfind(',')], yaw),
          sorted(((round(v / len(D), 3), k) for k, v in byent.items()), reverse=True)[:6])
    yr = math.radians(yaw)
    f = np.array([math.cos(yr), math.sin(yr), 0.0]); l = np.array([-math.sin(yr), math.cos(yr), 0.0])
    vis = []
    for e in w.ents:
        cls = e.kv.get('classname', '')
        if not cls.startswith(('monster_', 'char_', 'moveable_', 'env_', 'item_', 'weapon_', 'ammo_')):
            continue
        if 'origin' not in e.kv:
            continue
        o = np.array([float(v) for v in e.kv['origin'].split()[:3]]) + [0, 0, 32.0]
        d = o - eye
        fx = d @ f
        if fx <= 16 or abs(d @ l) / fx > 1.0 or abs(d[2]) / fx > 0.75:
            continue
        dist = float(np.linalg.norm(d))
        rr = w.rc.cast(eye, (d / dist)[None, :], mode=0, tmax=dist)
        occluded = rr['omat'][0] >= 0 and rr['ot'][0] < dist - 24
        if not occluded:
            vis.append((round(dist), cls, e.kv.get('name', ''), 'hide=' + e.kv.get('hide', '0')))
    print('    unoccluded entities in frustum (md5/items not ray-cast):', sorted(vis)[:10])
