import sys
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import d3map
out = set()
for path in sys.argv[2:]:
    ver, ents = d3map.parse_map(path)
    for e in ents:
        m = e.get('model')
        if m and m.lower().rsplit('.', 1)[-1] in ('lwo', 'ase'):
            out.add(m.replace('\\', '/').lower())
for m in sorted(out):
    print(m)
