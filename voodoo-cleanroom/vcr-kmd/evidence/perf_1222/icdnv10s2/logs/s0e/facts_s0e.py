"""one pass over a trace: split draws (consecutive nv=1 D records with one serial), the alpha test
and the blend in force per kind under combiners"""
import collections, sys
path = sys.argv[1]
s_body = ''
prev = None
split = collections.Counter()
split_n = 0
alpha = collections.Counter()
blend = collections.Counter()
with open(path, 'rb') as f:
    for raw in f:
        t = raw[:1]
        if t == b'S':
            s_body = raw.decode('latin-1').rstrip('\r\n').split(' ', 2)[2]
            continue
        if t != b'D':
            continue
        line = raw.decode('latin-1').rstrip('\r\n')
        nv1 = ' nv=1 ' in line
        serial = line.split(' serial=')[1].split(' ', 1)[0]
        count = int(line.split(' count=')[1].split(' ', 1)[0])
        if nv1:
            kind = line.split(' kind=')[1].split(' ', 1)[0]
            st = dict(tok.split('=', 1) for tok in s_body.split(' ') if '=' in tok)
            alpha[(kind, st['alpha'].split(',')[0])] += 1
            blend[(kind, st['blend'])] += 1
            if prev is not None and prev[0] and prev[1] == serial:
                split_n += 1
                split[prev[2] + count > 3000] += 1
        prev = (nv1, serial, count)
print('%s' % path)
print('split pairs (consecutive nv=1 D records, one serial): %d; with counts summing over 3000: %d, not: %d'
      % (split_n, split[True], split[False]))
print('alpha test under combiners (kind, on/off): ' + ', '.join('%s %s %d' % (k[0], k[1], v) for k, v in sorted(alpha.items())))
print('blend under combiners (kind, blend):')
for (k, b), v in sorted(blend.items(), key=lambda kv: (kv[0][0], -kv[1])):
    print('  %-8s %-60s %d' % (k, b, v))
