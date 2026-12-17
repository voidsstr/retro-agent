"""Model placement check independent of the claims: designer-placed pickups should rest on (or just above)
the surface under them. Distance down from item origin to the first scene surface, and up to the first one."""
import sys, collections
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
import scene, d3map
scene.ROOT = sys.argv[2]
mapname = sys.argv[3]; cx, cy, rad = float(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6])
sc = scene.proc_scene(mapname)
T = sc.T
mn = T.min(1); mx = T.max(1)
def ray(p, d):
    sel = np.where((mn[:, 0] <= p[0] + 1) & (mx[:, 0] >= p[0] - 1) & (mn[:, 1] <= p[1] + 1) & (mx[:, 1] >= p[1] - 1))[0]
    A = T[sel]; e1 = A[:, 1] - A[:, 0]; e2 = A[:, 2] - A[:, 0]
    pv = np.cross(d, e2); det = np.einsum('ij,ij->i', e1, pv); ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0); s = p - A[:, 0]
    u = np.einsum('ij,ij->i', s, pv) * inv; q = np.cross(s, e1); v = (q @ d) * inv; t = np.einsum('ij,ij->i', e2, q) * inv
    hit = ok & (u >= 0) & (u <= 1) & (v >= 0) & (u + v <= 1) & (t > 1e-4)
    if not hit.any(): return None, None
    k = np.argmin(np.where(hit, t, np.inf)); return float(t[k]), sc.src[sel[k]]
rows = []
for e in sc.ents:
    cn = e.get('classname') or ''
    if not cn.startswith(('item_', 'ammo_', 'weapon_', 'powerup_')): continue
    o = d3map.ent_origin(e)
    if (o[0] - cx) ** 2 + (o[1] - cy) ** 2 > rad ** 2: continue
    dn, sdn = ray(o, np.array([0, 0, -1.0])); upd, sup = ray(o, np.array([0, 0, 1.0]))
    rows.append((e.get('name'), o.tolist(), None if dn is None else round(dn, 2), (sdn or '')[:55], None if upd is None else round(upd, 1), (sup or '')[:60]))
for r in rows: print(r)
d = [r[2] for r in rows if r[2] is not None]
print('items', len(rows), 'down-distance median', np.median(d) if d else None, 'max', max(d) if d else None,
      'on models:', sum(1 for r in rows if r[3].startswith('model:')))
