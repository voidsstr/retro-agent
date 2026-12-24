#!/usr/bin/env python3
"""fdiff2.py NEW OLD: the functions whose code differs between two builds of the ICD, with funcdiff.py's
normalisation (dllcheck.py's disassembly, addresses and hex constants aside, alignment padding stripped),
and for each the unified diff of its normalised code (the first 40 lines)."""
import difflib, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dllcheck as dc
PAD = {("nop", ""), ("xchg", "%ax,%ax"), ("lea", "0x0(%esi,%eiz,1),%esi"), ("lea", "0x0(%edi,%eiz,1),%edi"),
       ("lea", "0x0(%esi),%esi"), ("lea", "0x0(%edi),%edi"), ("nopw", "0x0(%eax,%eax,1)"),
       ("nopl", "0x0(%eax,%eax,1)"), ("nopl", "0x0(%eax)"), ("nopl", "(%eax)"), ("nopw", "%cs:0x0(%eax,%eax,1)"),
       ("xchg", "%eax,%eax"), ("mov", "%esi,%esi"), ("mov", "%edi,%edi")}
new, old = sys.argv[1:3]
dn, do = dc.disasm(new), dc.disasm(old)
def code(d, f):
    return [f"{i[1]} {dc.norm_ops(i[2])}" for i in d.get(f, []) if (i[1], i[2]) not in PAD and not i[1].startswith("nop")]
only_new, only_old = sorted(set(dn) - set(do)), sorted(set(do) - set(dn))
diff = sorted(f for f in set(dn) & set(do) if code(dn, f) != code(do, f))
print(f"NEW {os.path.basename(new)}\nOLD {os.path.basename(old)}")
print(f"functions only in NEW: {only_new}\nfunctions only in OLD: {only_old}")
print(f"functions whose code differs (padding stripped, addresses aside): {len(diff)} {diff}")
for f in diff:
    u = list(difflib.unified_diff(code(do, f), code(dn, f), "OLD", "NEW", n=1, lineterm=""))
    print(f"--- {f}: {len(code(do, f))} -> {len(code(dn, f))} instructions")
    for ln in u[:40]:
        print("   " + ln)
    if len(u) > 40:
        print(f"   ... {len(u) - 40} more diff lines")
