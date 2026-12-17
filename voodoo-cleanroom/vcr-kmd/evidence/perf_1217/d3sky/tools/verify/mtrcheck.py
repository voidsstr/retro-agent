import sys
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import d3mtr
R = sys.argv[2]
mats, dups, files = d3mtr.load_materials([R + '/pak000', R + '/pak005', R + '/pak006', R + '/pak007'])
print('materials', len(mats), 'duplicate names (first kept)', len(dups))
for nm in ['textures/skies/hellsky4', 'textures/skies/commoutside', 'textures/skies/desert', 'textures/glass/outdoor_glass1',
           'textures/common/caulk', 'textures/common/nodraw', 'textures/common/nodrawsolid', 'textures/outside/redskyroadwall',
           'textures/sfx/redskyglass', 'textures/outside/a_redskybuilding2_d01']:
    m = mats.get(nm)
    if not m:
        print(nm, 'NOT DEFINED'); continue
    print(nm, '|', m.file.split('vfy_data/')[1], 'line', m.line, '| cov', m.coverage, 'drawn', m.drawn, 'sky', m.sky,
          'cube', [(s['cube'], s['texgen'], s['blend']) for s in m.cube_stages], 'flags', sorted(m.flags)[:12])
for d in dups:
    if 'skies' in d[0] or 'glass/outdoor' in d[0]:
        print('DUP', d)
skies = sorted(n for n, m in mats.items() if m.sky)
print('all cube-sky materials:', len(skies)); print(skies)
