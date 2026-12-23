"""NV10 stage-2 integration (2026-12-23, clean-room lane): every FAIL line S1's and S2's Wine
checkers print against the final DLL (65630394, fork 7e8a6e2), put in a class whose cause is S3's
design - S3 draws P1, P2, A and P3/P5 with programs of their own, where S1's and S2's checkers
expect S1's rule (zero or drop). A line no class explains is counted as UNEXPLAINED.

    python3 -I wine_fail_classes.py <wine_s1_harness.txt> <wine_s2_harness.txt> <wine_s3_harness.txt>
                                    <S2's s2t.trace> <the final DLL's s2t.trace>

The last two are the probe's trace of the s2t arm: S2's (logs/wine/s2t.trace, from 16d935a0) and
this run's. S2's checker walks a trace and stops after 25 problems, then reports every record after
where it stopped as 'after the probe's last call'; the two traces are compared here line by line.
Our own code (MIT, as the ICD)."""
import ast, re, sys

PROG = {'p1', 'p2', 'p2v', 'a', 'av', 'p35'}
CLASSES = [
    ('s1-rgb', "S1's checker: an RGB-writing draw under combiners was drawn (S3 draws P3/P5 by "
               "its program p35)", re.compile(r"\(RGB, or feedback\) added \d+ draw\(s\)$")),
    ('s1-zero', "S1's checker: a draw was not S1's zero setup (S3 draws P1, P2 and A by programs)",
     re.compile(r"drawn, but not with source alpha 0 and alpha writes only$")),
    ('s1-totals', "S1's checker reads S1's totals line; S3's is another", re.compile(r": 0 'nv10 totals' lines$")),
    ('s2-drop', "S2's checker: a colour draw S2 dropped was drawn (S3: p35)",
     re.compile(r"\(drop\) added \d+ Glide draw\(s\)$")),
    ('s2-zero', "S2's checker: a draw S2 drew with source alpha 0 was drawn by a program",
     re.compile(r": not drawn with source alpha 0 and alpha writes only$")),
    ('s2-logline', "S2's checker wants S2's log line; the DLL prints S3's",
     re.compile(r"nv10 line is not S2's: GL_NV_register_combiners ADVERTISED\. S3: ")),
    ('s2-totals', "S2's checker reads S2's totals line; S3's names S3",
     re.compile(r": 0 S2 'nv10 totals' lines$|: totals \[\], \d+ draws in the cut trace$")),
    ('s2-act', "S2's checker: a D line's act and d3 are a program's (p1 6, p2v 3, av 8, p35 9)",
     re.compile(r": D \d+ \([^)]*\): (act=(p1|p2|p2v|a|av|p35), expected (zero|drop)|d3=(1|3|6|7|8|9) for act (zero|drop))$")),
    ('s2-unnamed', "S2's checker does not name S3's acts", re.compile(
        r": \d+ D line\(s\) under combiners with a value the ICD does not name \(unclassified\?\), "
        r"first \[(\(\d+, 'act=(p1|p2|p2v|a|av|p35)'\)(, )?)+\]$")),
    ('s2-steps', "S1's DLL and S3's draw A ambient differently (S3: program av); only that step",
     re.compile(r"(s1f vs f|s2s1 vs s2) \([^)]*\): step \d+ '(B|F0) A ambient' differs: "
                r"\('6f8a415c85512592', 6257, 521, '3eb34bce67c06164', 521\) vs "
                r"\('b7970262c0cb36fe', 6257, 521, '814d0307b229a784', 521\)$")),
    ('s2-drawlines', "the same: the DRAW lines of s2s1 and s2 differ", re.compile(r"s2s1 vs s2: the DRAW lines differ$")),
    ('s2-walk', "S2's trace walk stops after 25 problems; what follows is the rest of the trace "
                "(compared below)", re.compile(r": \(more problems not listed\)$|"
                                              r": \d+ trace record\(s\) after the probe's last call, first \('C', \d+\)$")),
]


def classify(path):
    counts, unexplained = {}, []
    for raw in open(path, encoding='latin-1'):
        line = raw.rstrip('\n')
        if not line.lstrip().startswith('FAIL '):
            continue      # 'RESULT: FAIL' is the verdict, not a problem line
        body = line.strip()[len('FAIL '):]
        if body == '':
            continue
        if ': the draws under combiners were classified ' in body:
            m = re.search(r'classified (\[.*\]), expected (\[.*\])$', body)
            got, exp = ast.literal_eval(m.group(1)), ast.literal_eval(m.group(2))
            ok = len(got) == len(exp) and all(
                g[:3] == e[:3] and g[4:] == e[4:] and (g[3] == e[3] or (g[3] in PROG and e[3] in ('zero', 'drop')))
                for g, e in zip(got, exp))
            if ok:
                counts['ft-acts'] = counts.get('ft-acts', 0) + 1
                continue
        for name, _, rx in CLASSES:
            if rx.search(body):
                counts[name] = counts.get(name, 0) + 1
                break
        else:
            unexplained.append(body)
    return counts, unexplained


def traces(old, new):
    a = open(old, encoding='latin-1').read().splitlines()
    b = open(new, encoding='latin-1').read().splitlines()
    strip = lambda s: re.sub(r' act=\S+| d3=\S+', '', s)
    same = sum(x == y for x, y in zip(a, b))
    actonly = sum(x != y and strip(x) == strip(y) for x, y in zip(a, b))
    other = [(x, y) for x, y in zip(a, b) if strip(x) != strip(y)]
    return len(a), len(b), same, actonly, other


def main(s1, s2, s3, old, new):
    total_unexp = 0
    names = dict((n, d) for n, d, _ in CLASSES)
    names['ft-acts'] = ("S2's checker: the ft arm's classification; kind, variant, why, raw bits "
                        "and soft are S2's, and only the act is a program's")
    for label, path in (("S1's nv10_wine.sh", s1), ("S2's nv10s2_wine.sh", s2), ("S3's nv10s3_wine.sh", s3)):
        counts, unexp = classify(path)
        n = sum(counts.values()) + len(unexp)
        print('%s: %d FAIL line(s) besides RESULT, %d explained, %d UNEXPLAINED'
              % (label, n, n - len(unexp), len(unexp)))
        for k in sorted(counts, key=lambda k: -counts[k]):
            print('  %5d  %-12s %s' % (counts[k], k, names.get(k, '')))
        for u in unexp:
            print('  UNEXPLAINED: %s' % u[:300])
        total_unexp += len(unexp)
    la, lb, same, actonly, other = traces(old, new)
    print("s2t's trace (the probe's s2t arm): S2's DLL %d lines, the final DLL %d lines; %d equal, "
          "%d differ in act= and d3= alone, %d differ otherwise:" % (la, lb, same, actonly, len(other)))
    for x, y in other:
        print('  S2:    %s\n  final: %s' % (x, y))
    print('UNEXPLAINED FAIL lines: %d' % total_unexp)
    return 1 if total_unexp else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:6]))
