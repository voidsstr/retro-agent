import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from buildworld import build, get_lib
from mapparse import ent_transform
base, m = sys.argv[1], sys.argv[2]
w, st = build(base, m)
lib = get_lib(base)
for e in w.ents:
    mod = e.kv.get('model', '')
    if 'outdoors' in mod.lower() or 'skybox' in mod.lower() or 'terrain' in mod.lower():
        T, names = lib.get(mod)
        o, M = ent_transform(e)
        Tw = T @ M.T + o
        P = Tw.reshape(-1, 3)
        un = {}
        for n in names: un[n] = un.get(n, 0) + 1
        print(e.kv.get('classname'), e.kv.get('name'), mod, 'origin', o, 'rot' if 'rotation' in e.kv else '', 'tris', len(T))
        print('    local bounds', np.round(T.reshape(-1,3).min(0)), np.round(T.reshape(-1,3).max(0)), ' world', np.round(P.min(0)), np.round(P.max(0)))
        print('    materials', sorted(un.items(), key=lambda kv: -kv[1])[:6])
# sky faces bounds
from world import face_polygon, poly_area
sk = []
for bi, P in enumerate(w.brush_planes):
    s = w.pstart[bi]
    for k in range(len(P)):
        if w.matsky[w.pmat[s+k]]:
            poly = face_polygon(P, w.brush_verts[bi], k)
            if poly is not None:
                sk.append((poly.min(0), poly.max(0), P[k,:3], poly_area(poly)))
mn = np.min([a for a,_,_,_ in sk], axis=0); mx = np.max([b for _,b,_,_ in sk], axis=0)
print('sky faces', len(sk), 'bounds', mn, mx, 'area', sum(a for *_, a in sk))
down = sum(a for _,_,n,a in sk if n[2] < -0.7); up = sum(a for _,_,n,a in sk if n[2] > 0.7); side = sum(a for _,_,n,a in sk if abs(n[2]) <= 0.7)
print('  area facing down (ceiling) %.0f, up (floor) %.0f, sideways %.0f' % (down, up, side))
