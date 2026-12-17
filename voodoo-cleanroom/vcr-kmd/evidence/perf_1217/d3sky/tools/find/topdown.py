"""Top-down debug map: sky faces (blue), standing spots (grey), reachable (green),
reachable with sky in the coarse search (yellow->white by score), marks (red)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from PIL import Image, ImageDraw
from buildworld import build
from world import face_polygon
base, outdir, m = sys.argv[1], sys.argv[2], sys.argv[3]
marks = [tuple(float(v) for v in s.split(',')) for s in sys.argv[4:]]
w, st = build(base, m, verbose=False)
spots = np.load(os.path.join(outdir, '%s_spots.npy' % m))
rs = np.load(os.path.join(outdir, '%s_reach_scores.npy' % m))
polys = []
for bi, P in enumerate(w.brush_planes):
    s = w.pstart[bi]
    for k in range(len(P)):
        if w.matsky[w.pmat[s+k]]:
            poly = face_polygon(P, w.brush_verts[bi], k)
            if poly is not None:
                polys.append((poly, P[k, :3]))
allp = np.concatenate([p for p, _ in polys] + [spots[:, :3]])
mn, mx = allp.min(0) - 64, allp.max(0) + 64
S = 1400.0 / max(mx[0]-mn[0], mx[1]-mn[1])
Wd, Hd = int((mx[0]-mn[0])*S)+1, int((mx[1]-mn[1])*S)+1
img = Image.new('RGB', (Wd, Hd), (0, 0, 0))
d = ImageDraw.Draw(img)
X = lambda x: (x - mn[0]) * S
Y = lambda y: Hd - 1 - (y - mn[1]) * S
for poly, n in polys:
    col = (40, 60, 200) if abs(n[2]) > 0.7 else (90, 140, 255)
    d.polygon([(X(p[0]), Y(p[1])) for p in poly], outline=col)
for p in spots:
    c = (70, 70, 70) if p[3] < 0.5 else (0, 120, 0)
    d.point((X(p[0]), Y(p[1])), fill=c)
for p in rs:
    if p[3] > 0:
        v = min(1.0, p[3] / 0.4)
        d.point((X(p[0]), Y(p[1])), fill=(255, int(160 + 95 * v), int(255 * v)))
for e in w.ents:
    cls = e.kv.get('classname', '')
    if cls == 'info_player_start' and 'origin' in e.kv:
        o = [float(v) for v in e.kv['origin'].split()]
        d.ellipse((X(o[0])-5, Y(o[1])-5, X(o[0])+5, Y(o[1])+5), outline=(255, 0, 255))
for mk in marks:
    d.ellipse((X(mk[0])-6, Y(mk[1])-6, X(mk[0])+6, Y(mk[1])+6), outline=(255, 0, 0), width=2)
img.save(os.path.join(outdir, '%s_top.png' % m))
print('scale %.4f px/unit, origin %s' % (S, mn[:2]))
