"""fxcompare.py A B: compare two reduced NV10 traces (nv10_trace_reduce.py's
output) window by window.

Each window's records are made window-relative: the sequence number, and a
D record's run-wide counters n=, serial= and look= (each against its first
value in the window). Prints the body lines that still differ, the header
lines that differ, and for each window of B the window of A with the same
records, if any (the window label, which names a view by its number, is not
compared). Reads the two files only. Our own code (MIT, as the ICD)."""
import hashlib
import re
import sys

COUNTERS = ('n', 'serial', 'look')   # run-wide counters a D record carries
WIN = re.compile(r'# window: seq (\d+)-(\d+), (.*)$')
REC = re.compile(r'([A-Z]) (\d+)( .*)?$')


def norm(path):
    """-> (body lines, header lines, [(label, records)], raw text)"""
    with open(path, newline='') as f:
        text = f.read()
    body, head, wins = [], [], []
    base, first = None, {}
    for ln in text.split('\n'):
        m = WIN.match(ln)
        if m:
            base, first = int(m.group(1)), {}
            body.append('# window: +0-+%d, %s' % (int(m.group(2)) - base, m.group(3)))
            wins.append((m.group(3), []))
            continue
        if ln.startswith('#'):
            head.append(ln)
            continue
        m = REC.match(ln)
        if not m or base is None:
            body.append(ln)
            continue
        rest = m.group(3) or ''
        for key in COUNTERS:
            mk = re.search(r' %s=(\d+) ' % key, rest)
            if mk:
                first.setdefault(key, int(mk.group(1)))
                rest = rest.replace(mk.group(0), ' %s=+%d ' % (key, int(mk.group(1)) - first[key]), 1)
        line = '%s +%d%s' % (m.group(1), int(m.group(2)) - base, rest)
        body.append(line)
        if m.group(1) != 'T':           # the truncation line closes the file, not a window
            wins[-1][1].append(line)
    return body, head, wins, text


def digest(lines):
    return hashlib.md5('\n'.join(lines).encode()).hexdigest()


def main(a_path, b_path):
    a, ha, wa, ta = norm(a_path)
    b, hb, wb, tb = norm(b_path)
    print('A %s\nB %s' % (a_path, b_path))
    print('lines: %d and %d; CRLF: %s and %s' % (len(a), len(b), '\r\n' in ta, '\r\n' in tb))
    d = [(i, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y]
    print('body lines that differ once seq and the D counters %s are window-relative: %d'
          % ('/'.join(COUNTERS), len(d)))
    for i, x, y in d[:10]:
        print('  line %d\n    < %s\n    > %s' % (i + 1, x[:200], y[:200]))
    print('header lines: %d and %d; differing (1-based): %s'
          % (len(ha), len(hb), [k + 1 for k, (x, y) in enumerate(zip(ha, hb)) if x != y]))
    da = {}
    for k, (label, recs) in enumerate(wa):
        da.setdefault(digest(recs), (k + 1, label))
    print('windows: %d and %d; each window of B against A:' % (len(wa), len(wb)))
    for k, (label, recs) in enumerate(wb):
        hit = da.get(digest(recs))
        print('  B%d (%d records) %s: %s' % (k + 1, len(recs), label,
              'the same records as A%d (%s)' % hit if hit else 'NOT a window of A'))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
