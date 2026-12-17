import sys, json
for l in sys.stdin:
    if not l.startswith('{'):
        print(l.rstrip()); continue
    d = json.loads(l)
    print(d['map'], d['setviewpos'], 'fan', d['fan_64x48'], '\n   640:', d['grid_640x480'], '\n   hits', d['hits_64x48'][:6], '\n   floor', d['floor_material'], d['floor_dz'], 'head', d['headroom'], '\n   near', d['gameplay_entities_within_768'][:5], '\n   emit', d['emitters_in_view'][:4], '\n   png', d['render'])
