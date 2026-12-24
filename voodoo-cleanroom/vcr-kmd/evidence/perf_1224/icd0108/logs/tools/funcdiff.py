#!/usr/bin/env python3
"""funcdiff.py <merged> <ours> <theirs> <base>: function by function (dllcheck.py's disassembly: mnemonics and
operands, addresses and hex constants aside), is every difference of the merge from one parent a difference the
OTHER parent has from the base?  D(x, y) = the functions whose code differs between x and y, or that only one has.
  D(merged, ours)   must be within D(theirs, base): what the merge adds to ours is theirs's change;
  D(merged, theirs) must be within D(ours, base):   what the merge adds to theirs is ours's change.
For each function outside, the unified diff of its normalised code (the first 60 lines)."""
import difflib, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dllcheck as dc
merged, ours, theirs, base = [a for a in sys.argv[1:] if not a.startswith("--")][:4]
dis = {p: dc.disasm(p) for p in (merged, ours, theirs, base)}
PAD = {("nop", ""), ("xchg", "%ax,%ax"), ("lea", "0x0(%esi,%eiz,1),%esi"), ("lea", "0x0(%edi,%eiz,1),%edi"),
       ("lea", "0x0(%esi),%esi"), ("lea", "0x0(%edi),%edi"), ("lea", "0x0(%esi,%eiz,1),%esi"),
       ("nopw", "0x0(%eax,%eax,1)"), ("nopl", "0x0(%eax,%eax,1)"), ("nopl", "0x0(%eax)"), ("nopl", "(%eax)"),
       ("nopw", "%cs:0x0(%eax,%eax,1)"), ("xchg", "%eax,%eax"), ("mov", "%esi,%esi"), ("mov", "%edi,%edi")}
STRIP = "--keep-padding" not in sys.argv
def code(p, f):
    """normalised code; with padding stripped (the default), the alignment fillers gcc puts before a
    jump target or after a function (nop, xchg %ax,%ax, lea 0x0(%esi,%eiz,1),%esi, nopw/nopl ...)"""
    return [f"{i[1]} {dc.norm_ops(i[2])}" for i in dis[p].get(f, [])
            if not (STRIP and (i[1], i[2]) in PAD) and not (STRIP and i[1].startswith("nop"))]
def D(x, y):
    fx, fy = dis[x], dis[y]
    out = set(fx) ^ set(fy)
    out |= {f for f in set(fx) & set(fy) if code(x, f) != code(y, f)}
    return out
def name(p):
    return os.path.basename(p)
rc = 0
for a, b, c, d in ((merged, ours, theirs, base), (merged, theirs, ours, base)):
    dm, dp = D(a, b), D(c, d)
    out = sorted(dm - dp)
    print(f"D({name(a)}, {name(b)}) = {len(dm)} function(s); D({name(c)}, {name(d)}) = {len(dp)}; "
          f"outside: {len(out)}")
    print("   inside:", sorted(dm & dp))
    for f in out:
        print(f"   OUTSIDE {f}: {len(dis[b].get(f, []))} -> {len(dis[a].get(f, []))} instructions"
              f" (in {name(c)}: {len(dis[c].get(f, []))}, in {name(d)}: {len(dis[d].get(f, []))})")
        u = list(difflib.unified_diff(code(b, f), code(a, f), name(b), name(a), n=1, lineterm=""))
        for ln in u[:60]:
            print("      " + ln)
        if len(u) > 60:
            print(f"      ... {len(u) - 60} more diff lines")
