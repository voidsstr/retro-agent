import sys, json
sys.path.insert(0, sys.argv[1]); sys.path.append("/home/voidsstr/.local/lib/python3.14/site-packages")
import d3mtr
R = sys.argv[2]
mats, dups, files = d3mtr.load_materials([R + '/pak000', R + '/pak005', R + '/pak006', R + '/pak007'])
quotes = json.load(open(sys.argv[3]))
def norm(s):
    return s.replace('\r\n', '\n').replace('\r', '\n')
def ws(s):
    return ' '.join(norm(s).split())
for label, name, q in quotes:
    m = mats[name]
    raw = norm(m.raw)
    exact = norm(q) in raw or norm(q).strip() == raw.strip()
    print('%-28s %-32s def %s:%d  exact-substring %s  whitespace-insensitive %s' % (label, name, m.file.split('vfy_data/')[1], m.line, exact, ws(q) in ws(raw)))
    if not exact:
        # show first differing position
        a, b = norm(q), raw
        i = 0
        while i < min(len(a), len(b)) and a[i] == b[i]: i += 1
        print('   first diff at', i, repr(a[max(0,i-20):i+20]), 'vs', repr(b[max(0,i-20):i+20]))
