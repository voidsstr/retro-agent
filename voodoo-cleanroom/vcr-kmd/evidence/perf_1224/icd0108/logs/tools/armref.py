#!/usr/bin/env python3
"""armref.py <ref arms_md5.txt> <ref run> <new arms_md5.txt> <new run>: lever D's check against the
integration phase's own recordings (clean-room lane, our code, MIT as the ICD). Both files are armsum.py
output; every arm of <ref run> must be in <new run> with the same out-without-ICD md5 and the same dump
md5 (the vertex AND state hashes the probe printed, and the recorder's per-draw state).
Exit 0 = every arm equal."""
import sys
def load(p):
    d = {}
    for l in open(p):
        f = l.split()
        run, arm = f[0].split("/", 1)
        d[(run, arm)] = (f[4], f[6])   # out-without-ICD, dump
    return d
ref, rr, new, nr = load(sys.argv[1]), sys.argv[2], load(sys.argv[3]), sys.argv[4]
arms = sorted(a for (r, a) in ref if r == rr)
bad = [a for a in arms if new.get((nr, a)) != ref[(rr, a)]]
for a in arms:
    print(f"{a}: {'EQUAL' if a not in bad else 'DIFFERS'} out-without-ICD {ref[(rr, a)][0]} dump {ref[(rr, a)][1]}")
print(f"armref: {nr} against {rr}: {len(arms) - len(bad)}/{len(arms)} arm(s) equal"
      f"{'' if not bad else '; DIFFER: ' + ' '.join(bad)}")
sys.exit(1 if bad or not arms else 0)
