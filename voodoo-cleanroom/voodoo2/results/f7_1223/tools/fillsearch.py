#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""fillsearch.py - how much the code-cache placement of emit_x87u.S's bodies depends on the NOP
fill before them (plan F7's review, 2026-12-23, finding p5-a9-c2-placement; clean-room lane, mglx).

    python3 fillsearch.py <minigl/tools> <dis.txt> <demo1u.trace> <nm of pkttime.full.exe> \
        <nm of mglx.dll.full> <Q from> <Q to> <P from> <P to>

For every traced call of pass UX on the 10- and 9-word layouts, the code lines it runs are
listed in order, once as placed in pkttime.exe and once as placed in mglx.dll (a function's
offset is kept, its base taken from the symbol file). Then, for every Q in [Q from, Q to) and
P in [P from, P to), every address at or after _mgl_pkt_x87_10 moves Q lines of 32 bytes and
every address at or after _mgl_pkt_x87_a9 moves P lines more: that is what Q more lines of
fill before x87_10 and P more before a9 would do to the link (a negative number is less fill).
Each call is run twice through a 2-way LRU cache of 128 sets of 32-byte lines, and the second
run's misses are counted, as tools/icache.py counts them. Q = P = 0 is the build as it is.
An estimate by a cache model, not a timing."""
import sys
from collections import defaultdict, Counter

tools, dis, trace, nmexe, nmdll = sys.argv[1:6]
QS = range(int(sys.argv[6]), int(sys.argv[7]))
PS = range(int(sys.argv[8]), int(sys.argv[9]))
sys.path.insert(0, tools)
import p5model as P  # noqa: E402


def nm(path):
    out = {}
    for ln in open(path):
        f = ln.split()
        if len(f) >= 3 and f[1] in "tT":
            out.setdefault(f[2], int(f[0], 16))
    return out


ins = P.load_disasm(open(dis).read())
calls = P.read_trace(open(trace, "rb").read())
index = P.read_index(open(trace + ".idx", "rb").read())
exe, dll = nm(nmexe), nm(nmdll)
skip = ("_pt_one.isra.0", "_pt_one", "_tr_put")
passes = ("UA", "UC", "PA", "PC", "UX")
c10 = {"exe": exe["_mgl_pkt_x87_10"], "dll": dll["_mgl_pkt_x87_10"]}
c9 = {"exe": exe["_mgl_pkt_x87_a9"], "dll": dll["_mgl_pkt_x87_a9"]}
seqs = {}   # (binary, pass, layout) -> Counter of line sequences
for cid, eips in calls:
    r = index.get(cid)
    if r is None:
        continue
    key = (passes[r["pass_"]], r["pm"])
    if key[0] != "UX" or key[1] not in (0xbc00, 0x2b800):
        continue
    for lay in ("exe", "dll"):
        ev = []
        last = None
        for e in eips:
            if e not in ins or ins[e].func in skip:
                continue
            a = e
            base = ins[e].func.split(".")[0]
            if lay == "dll" and base in dll and base in exe:
                a = dll[base] + (e - exe[base])
            reg = 2 if a >= c9[lay] else 1 if a >= c10[lay] else 0
            item = (a >> 5, reg)
            if item != last:
                ev.append(item)
                last = item
        seqs.setdefault((lay,) + key, Counter())[tuple(ev)] += 1


def misses(evs, q, p):
    cache = defaultdict(list)
    miss = 0
    for rep in range(2):
        for line, reg in evs:
            line += (q if reg >= 1 else 0) + (p if reg == 2 else 0)
            ways = cache[line & 127]
            if ways and ways[-1] == line:
                continue
            if line in ways:
                ways.remove(line)
                ways.append(line)
            else:
                if rep:
                    miss += 1
                ways.append(line)
                if len(ways) > 2:
                    ways.pop(0)
    return miss


def row(key, q, p):
    c = seqs[key]
    n = sum(c.values())
    return sum(misses(s, q, p) * k for s, k in c.items()) / n


keys = sorted(seqs)
print("warm-repeat code-cache misses a call (2-way LRU, 128 sets of 32-byte lines), pass UX, with "
      "Q more lines of fill before _mgl_pkt_x87_10 and P more before _mgl_pkt_x87_a9 "
      "(Q = P = 0: this build)")
print("traced calls:", ", ".join("%s %s 0x%08x %d" % (k[0], k[1], k[2], sum(seqs[k].values()))
                                 for k in keys))
print("Q P " + " ".join("%s:%x" % (k[0], k[2]) for k in keys))
for q in QS:
    for p in PS:
        print("%d %d %s" % (q, p, " ".join("%.2f" % row(k, q, p) for k in keys)), flush=True)
