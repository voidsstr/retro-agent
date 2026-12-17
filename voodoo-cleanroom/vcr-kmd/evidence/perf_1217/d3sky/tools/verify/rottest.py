import sys
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np, collections, d3map
for path in sys.argv[2:]:
    ver, ents = d3map.parse_map(path)
    c = collections.Counter()
    ex = []
    for e in ents[1:]:
        if not (e.brushes or e.patches): continue
        R, how = d3map.ent_axis(e)
        nontriv = how is not None and not np.allclose(R, np.eye(3), atol=1e-4)
        c[(how, nontriv, bool(e.brushes), bool(e.patches))] += 1
        if nontriv and len(ex) < 4: ex.append((e.get('name'), e.get('classname'), e.get('rotation') or e.get('angle'), e.get('origin')))
    print('==', path.split('/')[-1], dict(c)); print('   e.g.', ex)
