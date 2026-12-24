"""counts.py NAME=CHECK.json ...: the whole-run counts of nv10_trace_check.py
--json reports side by side, and how many keys each pair differs in. Reads
the files only. Our own code (MIT, as the ICD)."""
import itertools
import json
import sys

KEYS = ('records/D', 'draws_nv1', 'kinds/spec', 'kinds/falloff', 'kinds/color',
        'light_segments_checked', 'totals/draws', 'p4_line', 'first_pending_error_seq', 'pass')


def flat(d, pre=''):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(flat(v, pre + '/' + str(k) if pre else str(k)))
    elif isinstance(d, list) and any(isinstance(x, (dict, list)) for x in d):
        for i, v in enumerate(d):
            out.update(flat(v, '%s[%d]' % (pre, i)))
    else:
        out[pre] = tuple(d) if isinstance(d, list) else d
    return out


def main(argv):
    names = [a.split('=', 1)[0] for a in argv]
    runs = []
    for a in argv:
        with open(a.split('=', 1)[1]) as f:
            runs.append(flat(json.load(f)))
    print('%-24s' % 'key' + ''.join('%14s' % n for n in names))
    for k in KEYS:
        print('%-24s' % k + ''.join('%14s' % (r.get(k),) for r in runs))
    print('spec / draws_nv1         ' + ''.join('%14.5f' % (r['kinds/spec'] / r['draws_nv1'])
                                                for r in runs))
    for (i, x), (j, y) in itertools.combinations(enumerate(runs), 2):
        diff = sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))
        print('%s vs %s: %d keys differ; totals/draws by %d, records/D by %d, spec by %d'
              % (names[i], names[j], len(diff), abs(x['totals/draws'] - y['totals/draws']),
                 abs(x['records/D'] - y['records/D']), abs(x['kinds/spec'] - y['kinds/spec'])))


if __name__ == '__main__':
    main(sys.argv[1:])
