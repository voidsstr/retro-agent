#!/usr/bin/env python3
"""logdelta.py <dirA> <armA> <dirB> <armB> <dirC> <armC> <dirD> <armD>: is what C:\\retrogl.log of A says
and B's does not (and the reverse) exactly what C's says and D's does not?  Used with A = the merge's unset
arm, B = 0.1.106's (8b5f1da7), C = S5's DLL (f4cc1a6b), D = 0.1.105's (a73eb2b5): the merge's log is
0.1.106's plus exactly the lines (and capability markers) the NV10 line adds to 0.1.105's.
Lines are masked as armcmp.py masks them; a "caps:" line is compared marker by marker."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from armcmp import norm  # noqa: E402  (the same masking)
def load(d, a):
    return norm((Path(d) / (a + ".icdlog")).read_text(encoding="latin-1"))
def delta(x, y):
    lx, ly = load(*x), load(*y)
    cx = [l for l in lx if l.startswith("caps:")]
    cy = [l for l in ly if l.startswith("caps:")]
    ox = sorted(set(l for l in lx if not l.startswith("caps:")) - set(ly))
    oy = sorted(set(l for l in ly if not l.startswith("caps:")) - set(lx))
    assert len(cx) == len(cy) == 1, (x, y, len(cx), len(cy))
    tx, ty = cx[0].split(), cy[0].split()
    return {"lines only in the first": ox, "lines only in the second": oy,
            "caps markers only in the first": sorted(set(tx) - set(ty)),
            "caps markers only in the second": sorted(set(ty) - set(tx)),
            "caps marker order kept": [t for t in tx if t in ty] == [t for t in ty if t in tx]}
a = sys.argv[1:9]
d1 = delta((a[0], a[1]), (a[2], a[3]))
d2 = delta((a[4], a[5]), (a[6], a[7]))
for k in d1:
    print("%-34s %s" % (k + ":", d1[k]))
same = d1 == d2
print("the same as %s/%s against %s/%s: %s" % (a[4], a[5], a[6], a[7], same))
if not same:
    for k in d1:
        if d1[k] != d2[k]:
            print("  differs in %s: %s vs %s" % (k, d1[k], d2[k]))
sys.exit(0 if same else 1)
