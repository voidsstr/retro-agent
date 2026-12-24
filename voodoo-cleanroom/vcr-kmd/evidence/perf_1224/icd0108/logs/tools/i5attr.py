#!/usr/bin/env python3
"""i5attr.py <merged> <ours = f4cc1a6b> <merged without I5>: the merge built again with I5's fxsetup.c hunks
(18e4f5d) reverted in the working tree. Which functions differ from ours with and without I5 (padding stripped,
as funcdiff.py)? If the two Ext combine wrappers equal ours once I5 is reverted, I5 alone is their difference."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dllcheck as dc
m, ours, x5 = sys.argv[1:4]
dis = {p: dc.disasm(p) for p in (m, ours, x5)}
def code(p, f):
    return [f"{i[1]} {dc.norm_ops(i[2])}" for i in dis[p].get(f, [])
            if not (i[1].startswith("nop") or (i[1], i[2]) in {("xchg", "%ax,%ax"), ("xchg", "%eax,%eax"),
                    ("lea", "0x0(%esi,%eiz,1),%esi"), ("lea", "0x0(%edi,%eiz,1),%edi"), ("lea", "0x0(%esi),%esi"),
                    ("lea", "0x0(%edi),%edi"), ("mov", "%esi,%esi"), ("mov", "%edi,%edi")})]
def D(x, y):
    fx, fy = dis[x], dis[y]
    return (set(fx) ^ set(fy)) | {f for f in set(fx) & set(fy) if code(x, f) != code(y, f)}
a, b, c = D(m, ours), D(x5, ours), D(m, x5)
n = os.path.basename
print(f"D({n(m)}, {n(ours)}) = {len(a)}; D({n(x5)}, {n(ours)}) = {len(b)}; D({n(m)}, {n(x5)}) = {len(c)}")
print("  only with I5 :", sorted(a - b))
print("  only without :", sorted(b - a))
print("  D(merged, merged without I5):", sorted(c))
for fn in ("_fx_sh_grAlphaCombineExt", "_fx_sh_grColorCombineExt", "_fx_sh_grTexCombineExtPair"):
    print(f"  {fn}: without I5 == {n(ours)}: {code(x5, fn) == code(ours, fn)}; merged == {n(ours)}: "
          f"{code(m, fn) == code(ours, fn)}")
