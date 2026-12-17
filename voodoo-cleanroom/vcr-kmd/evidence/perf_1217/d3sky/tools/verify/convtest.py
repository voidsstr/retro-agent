import sys
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np, random, d3map, brushgeo
path = sys.argv[2]
ver, ents = d3map.parse_map(path)
world = ents[0]
random.seed(7)
sample = random.sample(world.brushes, min(1500, len(world.brushes)))
res = {}
for sign in (1.0, -1.0):
    closed = 0; allfaces = 0; empty = 0; unbounded = 0
    for b in sample:
        faces = brushgeo.brush_faces(b.planes, sign)
        nonempty = [f for f in faces if len(f) >= 3]
        if not nonempty:
            empty += 1; continue
        pts = np.array([p for f in nonempty for p in f])
        if np.abs(pts).max() > brushgeo.BIG * 0.5:
            unbounded += 1; continue
        # closure: sum of area vectors ~ 0
        s = sum(brushgeo.poly_area_vec(f) for f in nonempty)
        tot = sum(np.linalg.norm(brushgeo.poly_area_vec(f)) for f in nonempty)
        if np.linalg.norm(s) < 1e-3 * max(tot, 1):
            closed += 1
        if len(nonempty) == len(faces):
            allfaces += 1
    res[sign] = (closed, allfaces, empty, unbounded)
    print('convention', 'a.x+d<=0 inside' if sign > 0 else 'a.x+d>=0 inside', ': closed', closed, 'every-plane-has-face', allfaces,
          'empty', empty, 'unbounded', unbounded, 'of', len(sample))
# outward-normal check under sign=+1: area vector of each face should point along +n
agree = 0; tot = 0
for b in sample[:300]:
    faces = brushgeo.brush_faces(b.planes, 1.0)
    for f, p in zip(faces, b.planes):
        if len(f) < 3: continue
        av = brushgeo.poly_area_vec(f); tot += 1
        # centroid of brush vs face: outward means centroid is on negative side
    pts = np.array([q for f in faces if len(f) >= 3 for q in f])
    c = pts.mean(0)
    for p in b.planes:
        agree += (np.dot(p[:3], c) + p[3] < 0)
print('brush centroid on negative side of its planes:', agree, 'of', sum(len(b.planes) for b in sample[:300]))
