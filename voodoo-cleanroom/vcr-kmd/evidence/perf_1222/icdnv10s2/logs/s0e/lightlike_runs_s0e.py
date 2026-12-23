"""What the review's new check, lightlike, would say about runs 1, 3 and 4 (S0e review F2).

Their traces are deleted (run 3's was 4.2 GB), so the checker cannot be re-run on them. Their
reports (check_run*.txt, made by the checker before the review, md5 50f0bcad) list every draw with
combiners off that has ANY texgen on unit 0 or unit 1, whatever its colour mask: the table
"combiners off with texgen (named | u0 | texgen | u1 | texgen | blend | depth)". lightlike can
report only such a draw, and only one with object- or eye-linear texgen (the checker's
LINEAR_TEXGEN) that is neither a blend light nor a fog light: a row with no such mode cannot hold
one. The fixture's row is read from check_fixture.txt, made by today's checker, as a cross-check.
2026-12-23, clean-room lane. Our own code (MIT, as the ICD).

    python3 -I lightlike_runs_s0e.py > lightlike_runs.txt"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, *(['..'] * 7)))
spec = importlib.util.spec_from_file_location(
    'nv10_trace_check', os.path.join(REPO, 'voodoo-cleanroom/tools/nv10_trace_check.py'))
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)

HEAD = 'combiners off with texgen (named | u0 | texgen | u1 | texgen | blend | depth):'


def rows(path):
    """the table's rows as (count, named, u0, modes u0, u1, modes u1, blend, depth)"""
    out = []
    with open(path) as f:
        lines = f.read().splitlines()
    i = lines.index(HEAD)
    for line in lines[i + 1:]:
        if not line.startswith(' '):
            break
        n, rest = line.split(None, 1)
        f7 = rest.split(' | ')
        assert len(f7) == 7, line
        named, u0, g0, u1, g1, blend, depth = f7
        modes = lambda g: [t.split(':', 1)[1] for t in g.split()]
        out.append((int(n), named, u0, modes(g0), u1, modes(g1), blend, depth))
    return out


def main():
    print('LINEAR_TEXGEN (the modes lightlike looks for): %s' % (C.LINEAR_TEXGEN,))
    bad = 0
    for name in ('check_run1.txt', 'check_run3.txt', 'check_run4.txt', 'check_fixture.txt'):
        rs = rows(os.path.join(HERE, name))
        draws = sum(r[0] for r in rs)
        cand = [r for r in rs if any(m in C.LINEAR_TEXGEN for m in r[3] + r[5])
                and r[1] not in ('blend_light', 'fog_light', 'shadow')]
        modes = sorted(set(m for r in rs for m in r[3] + r[5]))
        print('%-18s rows %d, draws %d, texgen modes %s; rows lightlike could report: %d '
              '(draws %d)' % (name, len(rs), draws, ','.join(modes) or '-', len(cand),
                              sum(r[0] for r in cand)))
        bad += len(cand)
    print('lightlike candidates in the recorded tables: %d' % bad)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
