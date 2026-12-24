"""shifts.py OLD NEW: pair two nvxref.py listings line by line, show that
every line has the same shape once its addresses are masked, and group the
address changes by shift. Values below 0x10000 (enums, offsets) must be
equal. Reads the files only. Our own code (MIT, as the ICD)."""
import collections
import re
import sys

HEX = re.compile(r'0x[0-9a-f]+')
SKIP = ('$ ', 'rc=', 'fixture matches', 'fixture written', '  build:')


def lines(path):
    with open(path) as f:
        return [ln for ln in f.read().split('\n') if ln.strip() and not ln.startswith(SKIP)]


def main(old, new):
    a, b = lines(old), lines(new)
    print('listing lines: %d and %d' % (len(a), len(b)))
    bad = [(x, y) for x, y in zip(a, b) if HEX.sub('#', x) != HEX.sub('#', y)]
    print('lines whose shape differs with addresses masked: %d' % len(bad))
    for x, y in bad:
        print('  < %s\n  > %s' % (x.strip(), y.strip()))
    small, shift = 0, collections.defaultdict(set)
    for x, y in zip(a, b):
        for p, q in zip(HEX.findall(x), HEX.findall(y)):
            p, q = int(p, 16), int(q, 16)
            if p < 0x10000 and q < 0x10000:
                small += p != q
                continue
            shift[q - p].add(p)
    print('small values (enums, offsets) that differ: %d' % small)
    for k in sorted(shift):
        v = sorted(shift[k])
        print('shift %+#7x: %3d distinct addresses, old %#x-%#x' % (k, len(v), v[0], v[-1]))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
