"""Entities that the triangle scenes do not contain (md5 actors, particles, items, hidden entities):
are they inside the 90x73.74 view and in line of sight?"""
import sys, math, collections
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
import scene, d3map
scene.ROOT = sys.argv[2]
mapname = sys.argv[3]; x, y, z, yaw = map(float, sys.argv[4:8])
sc = scene.proc_scene(mapname)
T = sc.T
cls = np.array([scene.classify(m, c, 'proc')[0] & 3 for m, c in zip(sc.mats, sc.ctx)])
opq = T[cls == 0]
def first_opaque(o, d, maxd):
    e1 = opq[:, 1] - opq[:, 0]; e2 = opq[:, 2] - opq[:, 0]
    pv = np.cross(d, e2); det = np.einsum('ij,ij->i', e1, pv)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
    s = o - opq[:, 0]; u = np.einsum('ij,ij->i', s, pv) * inv
    q = np.cross(s, e1); v = (q @ d) * inv; t = np.einsum('ij,ij->i', e2, q) * inv
    hit = ok & (u >= 0) & (u <= 1) & (v >= 0) & (u + v <= 1) & (t > 1e-3) & (t < maxd)
    return float(t[hit].min()) if hit.any() else None
eye = np.array([x, y, z]); cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
fw = np.array([cy, sy, 0]); lf = np.array([-sy, cy, 0]); up = np.array([0, 0, 1.0])
rows = []
for e in sc.ents[1:]:
    cn = (e.get('classname') or '')
    m = (e.get('model') or '')
    hidden = (e.get('hide') or '0') not in ('0', '')
    raycast = (not hidden) and (m.lower().endswith(('.lwo', '.ase')) or m == e.get('name')) and scene.visible_entity(e)
    if raycast:
        continue
    if cn.startswith(('info_', 'path_', 'target_', 'trigger_', 'func_aas', 'func_clipmodel', 'speaker', 'ai_', 'func_portal')):
        continue
    if cn == 'light' and not m:
        continue
    o = d3map.ent_origin(e)
    v = o - eye; dist = np.linalg.norm(v)
    if dist < 1: continue
    f = v @ fw; 
    if f <= 0: continue
    sx = -(v @ lf) / f; syy = (v @ up) / f
    # nominal bounds: monsters 48 radius, others 16
    rad = 48.0 if cn.startswith(('monster_', 'char_')) else 24.0
    margin = rad / f
    if abs(sx) > 1 + margin or abs(syy) > 0.75 + margin:
        continue
    d = v / dist
    t = first_opaque(eye, d, dist)
    los = t is None or t > dist - rad
    px = (sx + 1) / 2 * 640; py = (1 - syy / 0.75) / 2 * 480
    ang = math.degrees(2 * math.atan(rad / dist))
    rows.append((dist, e.get('name'), cn, m[-40:], hidden, los, round(px), round(py), round(ang, 1), None if t is None else round(t)))
rows.sort()
for r in rows[:60]:
    print('dist %6.0f  %-34s %-28s %-40s hidden=%-5s LOS=%-5s px=(%d,%d) ~%.1f deg  firstOpaqueAt=%s' % r)
print('total listed', len(rows))
