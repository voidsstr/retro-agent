"""Sanity checks of the brushDef3 plane convention on a map.

1. With inside = (a x + b y + c z + d <= 0) every brush is a closed polyhedron
   (all its planes contribute a face); with the flipped sign almost none is.
2. info_player_start (origin = feet) is outside every brush under the chosen
   convention, a floor lies just under it, and a ray fired horizontally from the eye
   hits a wall face; a point 2 units past that hit is INSIDE the brush that was hit
   and a point 2 units before it is outside.
3. func_static brushes are stored relative to the entity origin (local frame):
   their raw-plane vertices sit around (0,0,0), while after the transform they sit
   at the entity origin.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from world import World, brush_verts, view_dirs
from mapparse import ent_transform

base, mapname = sys.argv[1], sys.argv[2]
w = World(base, mapname)

# 1. closed polyhedra under both sign conventions (worldspawn brushes, first 2000)
ws = [e for e in w.ents if e.kv.get('classname') == 'worldspawn'][0]
good = flip_good = tot = 0
for sides in ws.brushes[:2000]:
    P = np.array([s[:4] for s in sides])
    tot += 1
    V = brush_verts(P)
    if len(V) >= 4:
        d = V @ P[:, :3].T + P[:, 3]
        if np.all((np.abs(d) < 0.1).sum(axis=0) >= 3):
            good += 1
    Pf = -P
    Vf = brush_verts(Pf)
    if len(Vf) >= 4:
        d = Vf @ Pf[:, :3].T + Pf[:, 3]
        if np.all((np.abs(d) < 0.1).sum(axis=0) >= 3):
            flip_good += 1
print('closed brushes, inside<=0: %d/%d   flipped sign: %d/%d' % (good, tot, flip_good, tot))

# 2. player start
starts = [e for e in w.ents if e.kv.get('classname') == 'info_player_start']
for s in starts:
    o = np.array([float(x) for x in s.kv['origin'].split()])
    ang = float(s.kv.get('angle', '0'))
    pts = np.array([o + [0, 0, 1], o + [0, 0, 36], o + [0, 0, 68]])
    print('info_player_start', o, 'angle', ang)
    print('  inside any brush (render|collision mask) at feet+1, +36, +68:', w.rc.points(pts, mask=3).tolist())
    flipped_inside = 0
    for P in w.brush_planes:
        if np.all(-(P[:, :3] @ pts[1]) - P[:, 3] <= 0):
            flipped_inside += 1
    print('  brushes containing the start under the FLIPPED sign:', flipped_inside, 'of', len(w.brush_planes))
    r = w.rc.cast(o + [0, 0, 8], np.array([[0, 0, -1.0]]), mode=1)
    print('  floor below feet: dz = %.2f, normal %s, material %s' % (
        8 - r['t'][0], np.round(r['n'][0], 3), w.mt.names[r['mat'][0]] if r['mat'][0] >= 0 else None))
    eye = o + [0, 0, 68]
    for yaw in (ang, ang + 90, ang + 180, ang + 270):
        d = view_dirs(yaw, W=1, H=1)
        r = w.rc.cast(eye, d, mode=1)
        t = r['t'][0]
        b = r['ref'][0]
        inside_after = w.rc.points(eye + d[0] * (t + 2.0), mask=2)[0]
        inside_before = w.rc.points(eye + d[0] * (t - 2.0), mask=2)[0]
        print('  yaw %6.1f: wall at %.1f units, brush %d (%s), point 2u past hit inside brush %d, 2u before -> %d' % (
            yaw, t, b, w.mt.names[r['mat'][0]], inside_after, inside_before))

# 3. func_static local frame
n = 0
for e in w.ents:
    if e.kv.get('classname') == 'func_static' and e.brushes and 'origin' in e.kv and 'rotation' not in e.kv:
        P = np.array([s[:4] for s in e.brushes[0]])
        V = brush_verts(P)
        o, M = ent_transform(e)
        print('func_static %s origin %s raw-plane brush centre %s -> world centre %s' % (
            e.kv.get('name'), o, np.round(V.mean(axis=0), 1), np.round(V.mean(axis=0) @ M.T + o, 1)))
        n += 1
        if n >= 3:
            break
