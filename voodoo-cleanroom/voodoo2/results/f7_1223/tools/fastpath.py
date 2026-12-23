#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""fastpath.py - the x87 bodies' straight-line fast path, timed by p5model.py's rules (plan F7's
WHY.md, clean-room lane, mglx, 2026-12-23).

    python3 fastpath.py <minigl/tools> <dis.txt> <dir of p5count.py> [--list <body>]

For each body: from its fast vertex entry (the first `mov eax,<address inside the body>` - the
VTXU fast-path continuation the prologue stores) follow the straight line - every conditional
branch falls through, so the vertex is accepted, the previous record drained, nothing culled -
to the indirect jump that ends the vertex; then time that sequence warm (twice to train the
branch table, a third time counted) and print its counters. "sink" takes the first JAE (the
drain-to-sink branch of a vertex with no previous record) instead. --list prints the drain
path of one body with each instruction's modelled issue clock. An estimate, not a timing."""
import re
import sys


def main():
    tools, dis, p5dir = sys.argv[1:4]
    listing = sys.argv[5] if len(sys.argv) > 5 and sys.argv[4] == "--list" else None
    sys.path.insert(0, tools)
    import p5model as P
    ns = {}
    src = open(p5dir + "/p5count.py").read().replace("\nmain()\n", "\n")
    exec(compile(src, "p5count.py", "exec"), ns)
    ins = P.load_disasm(open(dis).read())
    addrs = sorted(ins)
    nexta = {a: addrs[k + 1] for k, a in enumerate(addrs[:-1])}
    bodies = ("_mgl_pkt_x87_10", "_mgl_pkt_x87_a9", "_mgl_pkt_x87_a7", "_mgl_pkt_x87_9", "_mgl_pkt_x87_7")
    for fn in bodies:
        fa = [a for a in addrs if ins[a].func == fn]
        if not fa:
            print("%s: not in the disassembly" % fn)
            continue
        lo, hi = fa[0], fa[-1]
        entry = None
        for a in fa:
            m = re.fullmatch(r"mov\s+eax,0x([0-9a-f]+)", ins[a].text)
            if m and lo <= int(m.group(1), 16) <= hi:
                entry = int(m.group(1), 16)
                break
        for path in ("drain", "sink"):
            seq, a = [], entry
            while len(seq) < 1000:
                i = ins[a]
                seq.append(a)
                if i.br == "jmpi":
                    break
                if i.br == "jmp":
                    a = int(i.ops[0].split()[0], 16)
                    continue
                if i.br == "jcc" and path == "sink" and len(seq) < 10 and i.mn == "jae":
                    a = int(i.ops[0].split()[0], 16)
                    continue
                a = nexta[a]

            def counted(reps, btb):
                m = ns["M"](ins, drain=0.0)
                m.btb = dict(btb)
                return m.run(seq * reps, ())
            warm = ns["M"](ins, drain=0.0)
            warm.run(seq * 2, ())
            c3, s3 = counted(3, warm.btb)
            c2, s2 = counted(2, warm.btb)
            d = {}
            for g in set(s3) | set(s2):
                for k in set(s3.get(g, {})) | set(s2.get(g, {})):
                    d[k] = d.get(k, 0) + s3.get(g, {}).get(k, 0) - s2.get(g, {}).get(k, 0)
            fp = sum(1 for x in seq if ins[x].fp is not None)
            print("%-16s %-5s instructions %3d (x87 %3d, integer %3d) clocks %5.1f  %s" % (
                fn, path, len(seq), fp, len(seq) - fp, c3 - c2,
                " ".join("%s=%.0f" % (k, v) for k, v in sorted(d.items()) if v and k != "clocks")))
            if listing == fn and path == "drain":
                base = counted(2, warm.btb)[0]
                last = base
                rows = []
                for j in range(1, len(seq) + 1):
                    m = ns["M"](ins, drain=0.0)
                    m.btb = dict(warm.btb)
                    clk = m.run(seq * 2 + seq[:j], ())[0]
                    rows.append("%6.1f %+5.1f  %s" % (clk - base, clk - last, ins[seq[j - 1]].text))
                    last = clk
                lst = rows
    if listing:
        print("\n%s, drain path: issue clock, clocks it added, instruction" % listing)
        print("\n".join(lst))


main()
