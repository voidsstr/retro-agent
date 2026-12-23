"""episodes of err=? in a trace: maximal runs of consecutive combiner C records with err=?,
with the view (count of K records with the depth bit) they fall in"""
import sys
path = sys.argv[1]
view = 0
ep = []          # [first_seq, last_seq, calls, first_view, last_view]
cur = None
tot = 0
with open(path, 'rb') as f:
    for raw in f:
        t = raw[:1]
        if t == b'K':
            parts = raw.split()
            if len(parts) >= 4 and int(parts[3], 16) & 0x100:
                view += 1
            continue
        if t != b'C':
            continue
        parts = raw.split(None, 2)
        seq = int(parts[1])
        q = b' err=? ' in raw
        if q:
            tot += 1
            if cur is None:
                cur = [seq, seq, 0, view, view]
            cur[1] = seq
            cur[2] += 1
            cur[4] = view
        elif cur is not None:
            ep.append(cur)
            cur = None
if cur is not None:
    ep.append(cur)
print('%s: err=? calls %d in %d episode(s); views seen %d' % (path, tot, len(ep), view))
for e in ep[:12]:
    print('  seq %d-%d: %d call(s), view %d-%d' % tuple(e))
if len(ep) > 12:
    print('  ... %d more; the largest:' % (len(ep) - 12))
    for e in sorted(ep, key=lambda e: -e[2])[:5]:
        print('  seq %d-%d: %d call(s), view %d-%d' % tuple(e))
