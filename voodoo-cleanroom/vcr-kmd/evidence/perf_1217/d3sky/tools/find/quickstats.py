import sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np
from mapparse import parse_map, ent_transform
base = sys.argv[1]
for name in sys.argv[2:]:
    t0 = time.time()
    ents = parse_map(os.path.join(base, 'pak000/maps/game/%s.map' % name))
    nb = sum(len(e.brushes) for e in ents); npt = sum(len(e.patches) for e in ents)
    sky = {}
    for e in ents:
        for b in e.brushes:
            for s in b:
                if s[4].lower().startswith('textures/skies/'):
                    k = (s[4], e.kv.get('classname'))
                    sky[k] = sky.get(k, 0) + 1
        for p in e.patches:
            if p[0].lower().startswith('textures/skies/'):
                k = ('PATCH ' + p[0], e.kv.get('classname'))
                sky[k] = sky.get(k, 0) + 1
    rot = sum(1 for e in ents if ('rotation' in e.kv or 'angle' in e.kv) and (e.brushes or e.patches))
    print(name, 'ents', len(ents), 'brushes', nb, 'patches', npt, 'rotated brush ents', rot, 'parse %.1fs' % (time.time() - t0))
    for k, v in sorted(sky.items()):
        print('   ', k, v)
