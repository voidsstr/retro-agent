import sys, time
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import numpy as np, d3proc, d3map
for m in sys.argv[3:]:
    t0 = time.time()
    models, nodes, iaps, na = d3proc.parse_proc(sys.argv[2] + '/' + m + '.proc')
    areas = [k for k in models if k.startswith('_area')]
    ntri = sum(len(s[2]) for k in areas for s in models[k])
    ntri_inl = sum(len(s[2]) for k in models if not k.startswith('_area') for s in models[k])
    print('==', m, 'models', len(models), 'areas', len(areas), 'numAreas', na, 'area tris', ntri, 'inline tris', ntri_inl, 'nodes', len(nodes), 'iaps', len(iaps), '%.1fs' % (time.time() - t0))
    ver, ents = d3map.parse_map(sys.argv[2] + '/' + m + '.map')
    starts = [e for e in ents if e.get('classname') == 'info_player_start']
    for e in starts:
        o = d3map.ent_origin(e)
        print('   info_player_start', o, 'area at feet+1:', d3proc.point_in_area(nodes, o + [0, 0, 1]), 'eye(+68):', d3proc.point_in_area(nodes, o + [0, 0, 68]),
              'far outside:', d3proc.point_in_area(nodes, np.array([1e5, 1e5, 1e5])))
    # do inline model names match entity model keys?
    keyed = {(e.get('model') or '').lower(): e for e in ents if e.get('model')}
    inl = [k for k in models if not k.startswith('_area')]
    miss = [k for k in inl if k.lower() not in keyed]
    print('   inline models', len(inl), 'without a matching entity model key:', len(miss), miss[:5])
