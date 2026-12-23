#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""backtoback.py - emit_x87u.S's drain path, six vertices back to back, with and without the
FIFO's write buffers (plan F7's review, 2026-12-23, finding p5-drain-not-in-wait-slots;
clean-room lane, mglx).

    python3 backtoback.py <minigl/tools> <dis.txt> <dir of p5count.py>

For each body: the straight drain path fastpath.py follows (from the fast vertex entry, every
conditional branch falls through, so the vertex is accepted and the previous record drained,
to the indirect jump that ends the vertex), timed warm (twice to train the branch table, the
third copy counted); then six copies back to back, once with no bus and once with every MOV
store through EDI as a FIFO word at 7.56 clocks a word (two write buffers). When the two
six-copy totals are equal, no drain store waited for a write buffer. An estimate by
p5model.py's rules, not a timing."""
import re
import sys

BODIES = ("_mgl_pkt_x87_10", "_mgl_pkt_x87_a9", "_mgl_pkt_x87_a7")


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__.split("\n\n")[1])
    tools, dis, p5dir = sys.argv[1:4]
    sys.path.insert(0, tools)
    import p5model as P
    ns = {}
    src = open(p5dir + "/p5count.py").read().replace("\nmain()\n", "\n")
    exec(compile(src, "p5count.py", "exec"), ns)
    ins = P.load_disasm(open(dis).read())
    addrs = sorted(ins)
    nexta = {a: addrs[k + 1] for k, a in enumerate(addrs[:-1])}

    def fifo(i):
        return i.store and i.mn == "mov" and i.base == "edi" and i.func.startswith("_mgl_pkt_x87_")

    print("drain path, warm, and six of it back to back (p5model.py; FIFO = every MOV store through "
          "EDI, 7.56 clocks a word, two write buffers)")
    for fn in BODIES:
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
        seq, a = [], entry
        while len(seq) < 1000:
            i = ins[a]
            seq.append(a)
            if i.br == "jmpi":
                break
            if i.br == "jmp":
                a = int(i.ops[0].split()[0], 16)
                continue
            a = nexta[a]
        warm = ns["M"](ins, drain=0.0)
        warm.run(seq * 2, ())

        def counted(reps, f=None, d=0.0):
            m = ns["M"](ins, fifo_store=f, drain=d) if f else ns["M"](ins, drain=0.0)
            m.btb = dict(warm.btb)
            return m.run(seq * reps, ())

        one = counted(3)[0] - counted(2)[0]
        with_bus = counted(6, fifo, 7.56)[0]
        without = counted(6)[0]
        stores = sum(1 for x in seq if fifo(ins[x]))
        print("%-16s %3d instructions, %2d FIFO stores: warm %5.1f; six back to back %6.1f without "
              "the bus, %6.1f with it (stall %.1f)" % (fn, len(seq), stores, one, without, with_bus,
                                                       with_bus - without))


main()
