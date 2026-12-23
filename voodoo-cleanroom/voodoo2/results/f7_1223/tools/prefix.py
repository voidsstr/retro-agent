#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""prefix.py - prefixed instructions in the traced calls (plan F7's WHY.md, clean-room lane, mglx,
2026-12-23). On the P54C every prefix but the 0F of a near Jcc costs a decode clock, which
p5model.py does not charge; this counts how many there are.

    python3 prefix.py <minigl/tools> <dis.txt> <trace>

Per pass and layout, per vertex written: instructions, 0F-prefixed ones other than near Jcc,
operand-size / segment / repeat prefixes, near Jcc."""
import re
import sys
from collections import Counter, defaultdict


def main():
    tools, dis, trace = sys.argv[1:4]
    sys.path.insert(0, tools)
    import p5model as P
    raw = {}
    for line in open(dis):
        m = re.match(r"^\s*([0-9a-f]+):\t((?:[0-9a-f]{2} )+)\s*\t?(.*)$", line)
        if m:
            raw[int(m.group(1), 16)] = (m.group(2).split(), m.group(3).strip())
    calls = P.read_trace(open(trace, "rb").read())
    index = P.read_index(open(trace + ".idx", "rb").read())
    passes = ("UA", "UC", "PA", "PC", "UX")
    agg = defaultdict(Counter)
    for cid, eips in calls:
        r = index.get(cid)
        if r is None:
            continue
        a = agg[(passes[r["pass_"]], r["pm"])]
        a["verts"] += r["verts"]
        for e in eips:
            if e not in raw:
                continue
            b, text = raw[e]
            a["ins"] += 1
            k = 0
            while k < len(b) and b[k] in ("66", "67", "f2", "f3", "26", "2e", "36", "3e", "64", "65"):
                k += 1
            if k:
                a["prefix"] += 1
            if k < len(b) and b[k] == "0f":
                if k + 1 < len(b) and 0x80 <= int(b[k + 1], 16) <= 0x8f:
                    a["jcc"] += 1
                else:
                    a["0f"] += 1
                    a["0f:" + text.split()[0]] += 1
    for key in sorted(agg):
        a = agg[key]
        v = a["verts"] or 1
        top = sorted(((k[3:], n) for k, n in a.items() if k.startswith("0f:")), key=lambda x: -x[1])[:4]
        print("%s 0x%08x: instructions %.1f, 0F (not Jcc) %.2f, other prefixes %.2f, near Jcc %.2f a vertex written; 0F ops: %s"
              % (key[0], key[1], a["ins"] / v, a["0f"] / v, a["prefix"] / v, a["jcc"] / v,
                 ", ".join("%s %.2f" % (o, n / v) for o, n in top) or "-"))


main()
