#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""branches.py - which branches the P5 model mispredicts, per branch instruction, for one pass
and layout of pkttime's trace (plan F7's WHY.md, clean-room lane, mglx, 2026-12-23).

    python3 branches.py <minigl/tools> <dis.txt> <demo1u.trace> <pass> <pmask> [<func prefix>...]

The prediction rule is p5model.py's (and p5count.py's), applied the same way: one branch target
buffer for the whole trace in trace order, an entry per branch address (unbounded), a 2-bit
counter for a conditional jump, the last target for any other jump; a miss costs 3 clocks, 4 in
the V pipe. Branch outcomes do not depend on timing, so this needs no clock model. For every
branch in the named functions (all, when none is named) it prints how often it ran and how often
it was mispredicted, per vertex written by the pass and layout's traced calls, and how many
distinct branch instructions one call takes (every function). Model counts: an
estimate of what the P54C's BTB does, not a measurement of it."""
import sys
from collections import defaultdict

sys.path.insert(0, sys.argv[1])
import p5model as P

PASSES = ("UA", "UC", "PA", "PC", "UX")


def main():
    tools, dis, trace, want_pass, want_pm = sys.argv[1:6]
    prefixes = tuple(sys.argv[6:])
    want_pm = int(want_pm, 16)
    ins = P.load_disasm(open(dis).read())
    calls = P.read_trace(open(trace, "rb").read())
    index = P.read_index(open(trace + ".idx", "rb").read())
    btb = {}
    runs = defaultdict(int)
    miss = defaultdict(int)
    verts = 0
    ncalls = 0
    distinct = []
    for cid, eips in calls:
        r = index.get(cid)
        mine = r is not None and PASSES[r["pass_"]] == want_pass and r["pm"] == want_pm
        if mine:
            verts += r["verts"]
            ncalls += 1
        n = len(eips)
        seen = set()
        for k in range(n - 1):
            eip = eips[k]
            i = ins.get(eip)
            if i is None or i.br is None:
                continue
            nxt = eips[k + 1]
            taken = nxt != eip + i.size
            e = btb.get(eip)
            if i.br == "jcc":
                pred_taken = e is not None and e[0] >= 2
                m = pred_taken != taken or (taken and e is not None and e[1] != nxt)
                cnt = 3 if e is None else (min(3, e[0] + 1) if taken else max(0, e[0] - 1))
                if taken or e is not None:
                    btb[eip] = (cnt, nxt if taken else (e[1] if e else None))
            else:
                m = e is None or e[1] != nxt
                btb[eip] = (3, nxt)
            if taken:
                seen.add(eip)
            if mine and (not prefixes or i.func.startswith(prefixes)):
                runs[eip] += 1
                miss[eip] += m
        if mine:
            distinct.append(len(seen))
    print("pass %s layout 0x%08x: %d traced calls, %d vertices written; per vertex written:" % (want_pass, want_pm, ncalls, verts))
    print("   address   runs  mispredicted  instruction")
    tr = tm = 0.0
    for eip in sorted(runs):
        i = ins[eip]
        tr += runs[eip] / verts
        tm += miss[eip] / verts
        print("  %8x  %5.2f  %5.2f  %s  %s" % (eip, runs[eip] / verts, miss[eip] / verts, i.func, i.text if hasattr(i, "text") else i.mn))
    print("  total     %5.2f  %5.2f" % (tr, tm))
    distinct.sort()
    print("distinct branch instructions TAKEN in one call (every function; the P5's BTB holds an "
          "entry only for a branch once taken, 256 entries): min %d, median %d, max %d"
          % (distinct[0], distinct[len(distinct) // 2], distinct[-1]))


main()
