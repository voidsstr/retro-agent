#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""icache.py - the P54C code cache against the traced calls (plan F7's WHY.md, clean-room lane, mglx,
2026-12-23). p5model.py assumes every instruction fetch hits; this asks whether that holds.

    python3 icache.py <minigl/tools> <dis.txt> <trace> <nm of pkttime.full.exe> <nm of mglx.dll.full>

The P54C's code cache: 8 KB, 2-way, 32-byte lines, so 128 sets indexed by address bits 5-11 (inside
the 4 KB page, so a linear address gives the set). pkttime times each call several times in a row
and keeps the fastest, so what matters is a call's own lines: each traced call's instruction
addresses (mgl_emit_pkt and what it calls; pkttime's own loop left out) are run twice through a
2-way LRU model and the second run's misses counted - lines that cannot all stay because three or
more of them share a set. Twice: at pkttime.exe's addresses, and moved function by function to
mglx.dll's (the same objects, linked elsewhere; a function the DLL lacks keeps its address).
Counts lines, not clocks: what a miss costs .243 (a line from its second-level cache or memory)
was not measured."""
import sys
from collections import Counter, defaultdict


def nm(path):
    out = {}
    for ln in open(path):
        f = ln.split()
        if len(f) >= 3 and f[1] in "tT":
            out.setdefault(f[2], int(f[0], 16))
    return out


def sim(seq):
    cache = defaultdict(list)
    miss = Counter()
    for rep in range(2):
        for a, fn in seq:
            line = a >> 5
            ways = cache[line & 127]
            if line in ways:
                ways.remove(line)
                ways.append(line)
            else:
                if rep:
                    miss[fn] += 1
                ways.append(line)
                if len(ways) > 2:
                    ways.pop(0)
    return miss


def main():
    tools, dis, trace, nmexe, nmdll = sys.argv[1:6]
    sys.path.insert(0, tools)
    import p5model as P
    ins = P.load_disasm(open(dis).read())
    calls = P.read_trace(open(trace, "rb").read())
    index = P.read_index(open(trace + ".idx", "rb").read())
    exe, dll = nm(nmexe), nm(nmdll)
    passes = ("UA", "UC", "PA", "PC", "UX")
    skip = ("_pt_one.isra.0", "_pt_one", "_tr_put")
    res = defaultdict(lambda: defaultdict(Counter))
    ncall, nvert, lines = Counter(), Counter(), Counter()
    for cid, eips in calls:
        r = index.get(cid)
        if r is None or r["pm"] not in (0xbc00, 0x2b800, 0x1000bc00, 0xa000):
            continue
        key = (passes[r["pass_"]], r["pm"])
        ncall[key] += 1
        nvert[key] += r["verts"]
        ev = [e for e in eips if e in ins and ins[e].func not in skip]
        lines[key] += len(set(e >> 5 for e in ev))
        for lay in ("pkttime.exe", "mglx.dll"):
            seq, last = [], None
            for e in ev:
                fn = ins[e].func
                base = fn.split(".")[0]
                a = e
                if lay == "mglx.dll" and base in dll and base in exe:
                    a = dll[base] + (e - exe[base])
                if a >> 5 != last:
                    seq.append((a, fn))
                    last = a >> 5
            res[key][lay].update(sim(seq))
    print("warm-repeat code-cache misses (2-way LRU, 128 sets of 32-byte lines), per traced call and per vertex written")
    for key in sorted(res):
        for lay in ("pkttime.exe", "mglx.dll"):
            m = res[key][lay]
            tot = sum(m.values())
            print("%s 0x%08x %-11s lines a call %5.1f  misses %5.1f a call %6.2f a vertex written  by function: %s"
                  % (key[0], key[1], lay, lines[key] / ncall[key], tot / ncall[key], tot / max(1, nvert[key]),
                     ", ".join("%s %.1f" % (f.lstrip("_"), n / ncall[key]) for f, n in m.most_common(4)) or "-"))


main()
