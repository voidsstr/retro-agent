#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""offpath.py - how much of an x87 body's work runs off its straight-line fast path (plan F7's
WHY.md, clean-room lane, mglx, 2026-12-23).

    python3 offpath.py <minigl/tools> <dis.txt> <trace>

The fast path is fastpath.py's drain path (every conditional branch falls through: the vertex is
accepted and the previous record drained; it ends at the indirect jump to the next step). Over the
emitting calls of pass UX (MGLX_EMIT=asmu) for the 10- and 9-word layouts: the body's executed
instructions a vertex written, on that path and off it, and the 32-byte stretches of the body
that run most off it (a triangle's cull test and bookkeeping, a packet's end and the back-to-back
flush of the records not yet drained, the call's prologue). Instruction counts from the trace."""
import re
import sys
from collections import Counter


def main():
    tools, dis, trace = sys.argv[1:4]
    sys.path.insert(0, tools)
    import p5model as P
    ins = P.load_disasm(open(dis).read())
    calls = P.read_trace(open(trace, "rb").read())
    index = P.read_index(open(trace + ".idx", "rb").read())
    addrs = sorted(ins)
    nexta = {a: addrs[k + 1] for k, a in enumerate(addrs[:-1])}

    def fast(fn):
        fa = [a for a in addrs if ins[a].func == fn]
        lo, hi = fa[0], fa[-1]
        entry = None
        for a in fa:
            m = re.fullmatch(r"mov\s+eax,0x([0-9a-f]+)", ins[a].text)
            if m and lo <= int(m.group(1), 16) <= hi:
                entry = int(m.group(1), 16)
                break
        seq, a = [], entry
        while len(seq) < 1000:
            i = ins[a]
            seq.append(a)
            if i.br == "jmpi":
                break
            a = int(i.ops[0].split()[0], 16) if i.br == "jmp" else nexta[a]
        return set(seq), lo

    for fn, pm in (("_mgl_pkt_x87_10", 0xbc00), ("_mgl_pkt_x87_a9", 0x2b800)):
        fp, lo = fast(fn)
        on = off = w = 0
        reg = Counter()
        for cid, eips in calls:
            r = index.get(cid)
            if r is None or r["pass_"] != 4 or r["pm"] != pm or r["verts"] == 0:
                continue
            w += r["verts"]
            for e in eips:
                if e in ins and ins[e].func == fn:
                    if e in fp:
                        on += 1
                    else:
                        off += 1
                        reg[(e - lo) >> 5 << 5] += 1
        print("%s, pass UX emitting calls (%d vertices written): %.1f instructions a vertex written on the fast path"
              " (%d instructions long), %.1f off it" % (fn, w, on / w, len(fp), off / w))
        for o, n in sorted(reg.items(), key=lambda x: -x[1])[:12]:
            txt = [ins[a].text for a in addrs if ins[a].func == fn and o <= a - lo < o + 32][:3]
            print("   +0x%04x..+0x%04x %5.2f a vertex: %s" % (o, o + 31, n / w, " | ".join(txt)))


main()
