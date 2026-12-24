"""segcompare.py [--strict] [--list N] [--why N] A B TOOLS: compare two whole
NV10 traces of one demo, chunk by chunk. A chunk runs from one K (clear)
record to the next.

Each record loses its sequence number and its run-wide D counters (n=,
serial=, look=); without --strict it is also scrubbed as
nv10_trace_reduce.scrub scrubs a fixture (planes, matrices, constants and
current values). The chunk sequences are aligned with difflib on chunk
digests. Prints the chunks outside the alignment (at most N with --list):
record count, D count, first sequence number, and how often a chunk with the
same records occurs in the two traces. --why N: for the first N replaced
chunk pairs with equal record counts, the first record that differs and its
differing fields (a second pass over both traces). Reads the two traces
only; TOOLS is the directory of nv10_trace_reduce.py. Our own code (MIT, as
the ICD)."""
import collections
import difflib
import hashlib
import re
import sys

CNT = re.compile(r' (n|serial|look)=\d+')


def chunks(path, R, keep=()):
    """-> ([(digest, first seq, records, D records)], {chunk index: [records]} for keep)"""
    out, kept = [], {}
    h, start, n, nd, recs = hashlib.md5(), None, 0, 0, None
    with open(path, 'rb') as f:
        for raw in f:
            ln = raw.decode('ascii', 'replace').rstrip('\r\n')
            if not ln or ln[0] == '#':
                continue
            tag = ln[0]
            parts = ln.split(' ', 2)
            if tag == 'K':
                if n:
                    out.append((h.hexdigest(), start, n, nd))
                h, n, nd, start = hashlib.md5(), 0, 0, int(parts[1])
                recs = kept.setdefault(len(out), []) if len(out) in keep else None
            if start is None:
                start = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
                recs = kept.setdefault(0, []) if 0 in keep else None
            if R is not None and tag in 'SNC':
                ln = R.scrub(ln)
                parts = ln.split(' ', 2)
            body = parts[2] if len(parts) > 2 else ''
            rec = tag + ' ' + CNT.sub(lambda m: ' %s=-' % m.group(1), ' ' + body)
            h.update((rec + '\n').encode())
            if recs is not None:
                recs.append(rec)
            n += 1
            nd += tag == 'D'
    if n:
        out.append((h.hexdigest(), start, n, nd))
    return out, kept


def fields(rec):
    return rec.split(' ')


def main(argv):
    opts = {'--list': None, '--why': 0}
    rest, strict, i = [], False, 0
    while i < len(argv):
        if argv[i] == '--strict':
            strict = True
        elif argv[i] in opts:
            opts[argv[i]] = int(argv[i + 1])
            i += 1
        else:
            rest.append(argv[i])
        i += 1
    a_path, b_path, tools = rest
    R = None
    if not strict:
        sys.path.insert(0, tools)
        import nv10_trace_reduce as R   # noqa: E402
    a, _ = chunks(a_path, R)
    b, _ = chunks(b_path, R)
    print('A %s\nB %s\n%s' % (a_path, b_path, 'strict: records compared unscrubbed' if strict
                              else 'records scrubbed as a fixture is'))
    print('chunks: %d and %d; records: %d and %d; D records: %d and %d'
          % (len(a), len(b), sum(c[2] for c in a), sum(c[2] for c in b),
             sum(c[3] for c in a), sum(c[3] for c in b)))
    sm = difflib.SequenceMatcher(None, [c[0] for c in a], [c[0] for c in b], autojunk=False)
    ops = sm.get_opcodes()
    eq = sum(i2 - i1 for op, i1, i2, _, _ in ops if op == 'equal')
    seen = collections.Counter(c[0] for c in a) + collections.Counter(c[0] for c in b)
    print('chunks aligned as equal: %d of %d and %d' % (eq, len(a), len(b)))
    by = collections.Counter()
    lines, pairs = [], []
    for op, i1, i2, j1, j2 in ops:
        if op == 'equal':
            continue
        if op == 'replace' and i2 - i1 == j2 - j1:
            pairs += [(i1 + k, j1 + k) for k in range(i2 - i1) if a[i1 + k][2] == b[j1 + k][2]]
        for side, cs, lo, hi in (('A', a, i1, i2), ('B', b, j1, j2)):
            for k in range(lo, hi):
                d, start, n, nd = cs[k]
                by[(op, side)] += 1
                lines.append('  %-7s %s chunk %4d from seq %7d: %5d records, %3d D; its records '
                             'occur %dx in the two traces' % (op, side, k, start, n, nd, seen[d]))
    print('chunks outside the alignment: %s' % ', '.join(
        '%s %s %d' % (op, side, v) for (op, side), v in sorted(by.items())))
    print('replaced pairs with equal record counts: %d' % len(pairs))
    show = lines if opts['--list'] is None else lines[:opts['--list']]
    for ln in show:
        print(ln)
    if len(show) < len(lines):
        print('  ... %d more' % (len(lines) - len(show)))
    if opts['--why'] and pairs:
        pick = pairs[:opts['--why']]
        _, ka = chunks(a_path, R, {p for p, _ in pick})
        _, kb = chunks(b_path, R, {q for _, q in pick})
        print('the first differing record of the first %d such pairs:' % len(pick))
        tags = collections.Counter()
        for p, q in pick:
            for r, (x, y) in enumerate(zip(ka[p], kb[q])):
                if x != y:
                    fx, fy = fields(x), fields(y)
                    dx = [u for u, v in zip(fx, fy) if u != v]
                    dy = [v for u, v in zip(fx, fy) if u != v]
                    # a k=v field by its key; a C record's bare value by its call and target
                    names = [u.split('=')[0] if '=' in u else '%s %s value' % (fx[2], fx[3])
                             for u in dx]
                    tags[(x[0], tuple(names))] += 1
                    print('  A%d/B%d record %d (%s): %d field(s) differ: %s'
                          % (p, q, r, x[0], len(dx), ', '.join(
                              '%s -> %s' % (u[:48], v.split('=', 1)[-1][:40]) for u, v in
                              zip(dx[:4], dy[:4]))))
                    break
        print('by record type and field: %s' % '; '.join(
            '%s %s x%d' % (t, '/'.join(n), v) for (t, n), v in tags.most_common()))


if __name__ == '__main__':
    main(sys.argv[1:])
