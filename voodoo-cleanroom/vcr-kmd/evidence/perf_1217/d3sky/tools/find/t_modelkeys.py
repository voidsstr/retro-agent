import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
from mapparse import parse_map
base = sys.argv[1]
for m in sys.argv[2:]:
    ents = parse_map(os.path.join(base, 'pak000/maps/game/%s.map' % m))
    other = {}
    for e in ents:
        mod = e.kv.get('model')
        if not mod: continue
        low = mod.lower()
        if low.endswith(('.lwo', '.ase')): continue
        if mod == e.kv.get('name'): continue
        key = (e.kv.get('classname'), low.rsplit('.', 1)[-1] if '.' in low else 'DEF:' + mod)
        other[key] = other.get(key, 0) + 1
    print(m, sorted(other.items(), key=lambda kv: -kv[1])[:25])
