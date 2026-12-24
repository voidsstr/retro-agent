"""windiff.py A B I J: diff window I of reduced trace A against window J of
reduced trace B (1-based), each normalised as fxcompare.py normalises it.
Reads the files only. Our own code (MIT, as the ICD)."""
import difflib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fxcompare as F   # noqa: E402


def main(a_path, b_path, i, j):
    _, _, wa, _ = F.norm(a_path)
    _, _, wb, _ = F.norm(b_path)
    (la, ra), (lb, rb) = wa[int(i) - 1], wb[int(j) - 1]
    print('A%s %s (%d records) against B%s %s (%d records)' % (i, la, len(ra), j, lb, len(rb)))
    d = list(difflib.unified_diff(ra, rb, lineterm='', n=0))[2:]
    print('  %d record(s) differ' % sum(1 for x in d if x.startswith('-')))
    for x in d:
        print('   ' + x[:200])


if __name__ == '__main__':
    main(*sys.argv[1:5])
