import sys
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np, collections, d3map, brushgeo
for path in sys.argv[2:]:
    ver, ents = d3map.parse_map(path)
    inl = [e for e in ents if e.get('inline')]
    print('==', path.split('/')[-1], 'entities with inline key:', len(inl), collections.Counter((e.get('classname'), e.get('inline')) for e in inl).most_common(5))
    # raw-plane centroid of brush entities vs origin
    dd = []; rot_nontriv = 0
    for e in ents[1:]:
        if not e.brushes: continue
        o = d3map.ent_origin(e)
        R, how = d3map.ent_axis(e)
        pts = []
        for b in e.brushes[:3]:
            for f in brushgeo.brush_faces(b.planes, 1.0):
                pts.extend(f)
        if not pts: continue
        c = np.mean(pts, 0)
        dd.append((np.linalg.norm(c), np.linalg.norm(c - o), np.linalg.norm(o)))
        if how and not np.allclose(R, np.eye(3), atol=1e-4): rot_nontriv += 1
    dd = np.array(dd)
    print('   brush entities', len(dd), '| raw centroid |c| median %.1f ; |c - origin| median %.1f ; |origin| median %.1f' % tuple(np.median(dd, 0)))
    print('   brush entities with non-identity rotation:', rot_nontriv)
    # patches of entities: raw vs origin
    pp = []
    for e in ents[1:]:
        if not e.patches: continue
        o = d3map.ent_origin(e)
        c = np.mean(e.patches[0].pts[:, :, :3].reshape(-1, 3), 0)
        pp.append((np.linalg.norm(c), np.linalg.norm(c - o), np.linalg.norm(o)))
    if pp:
        pp = np.array(pp)
        print('   patch entities', len(pp), '| raw patch centroid |c| median %.1f ; |c - origin| median %.1f ; |origin| median %.1f' % tuple(np.median(pp, 0)))
