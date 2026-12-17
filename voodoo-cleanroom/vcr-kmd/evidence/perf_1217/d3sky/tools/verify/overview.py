import sys, collections
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import d3map
for path in sys.argv[2:]:
    ver, ents = d3map.parse_map(path)
    nb = sum(len(e.brushes) for e in ents); npch = sum(len(e.patches) for e in ents)
    cls = collections.Counter(e.get('classname') for e in ents)
    print('==', path.split('/')[-1], 'version', ver, 'entities', len(ents), 'brushes', nb, 'patches', npch,
          'world brushes', len(ents[0].brushes), 'world patches', len(ents[0].patches))
    portal = [e for e in ents if 'portal' in (e.get('classname') or '').lower()]
    print('   portal-ish classes:', collections.Counter(e.get('classname') for e in portal))
    mats = collections.Counter()
    for e in ents:
        for b in e.brushes:
            for m in b.mats:
                if 'skies' in m.lower() or 'portal_sky' in m.lower() or 'sky' in m.lower().split('/')[-1]:
                    mats[(m, 'world' if e.index == 0 else e.get('classname'))] += 1
        for p in e.patches:
            if 'sky' in p.mat.lower():
                mats[(p.mat, 'patch ' + (e.get('classname') or ''))] += 1
    print('   sky-ish faces:', dict(mats))
    models = collections.Counter()
    for e in ents:
        m = e.get('model')
        if m:
            ext = m.rsplit('.', 1)[-1].lower() if '.' in m else ('inline' if m == e.get('name') else 'other:' + m[:20])
            models[ext] += 1
    print('   model keys:', dict(models))
    rot = sum(1 for e in ents if e.get('rotation') and (e.brushes or e.patches))
    print('   brush/patch entities with rotation key:', rot)
