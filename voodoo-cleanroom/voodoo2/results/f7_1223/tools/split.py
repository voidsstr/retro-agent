#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""split.py - where a layout's clocks a vertex written go, by p5model.py's rules (plan F7's WHY.md,
clean-room lane, mglx, 2026-12-23).

    python3 split.py <minigl/tools> <dis.txt> <trace> <demo1.pktrec> <dir of p5count.py>

For the 10- and 9-word layouts (and the packed 7-word twin) of each pass in a pkttime trace: the
traced calls split three ways - refused (mgl_emit_pkt returned 0: step B takes the batch), no
packet (it returned non-zero but wrote nothing: every triangle culled) and emitting - each
group's modelled clocks over the vertices written; then, over the emitting calls, least squares
clocks = a + b x written, and = a + b x written + c x (input - written). The clocks are the
model's estimate (no bus term), not a timing."""
import struct
import sys
from collections import defaultdict


def solve(X, y):
    k = len(X[0])
    A = [[sum(x[i] * x[j] for x in X) for j in range(k)] for i in range(k)]
    v = [sum(x[i] * yy for x, yy in zip(X, y)) for i in range(k)]
    for i in range(k):
        p = max(range(i, k), key=lambda q: abs(A[q][i]))
        A[i], A[p] = A[p], A[i]
        v[i], v[p] = v[p], v[i]
        for q in range(k):
            if q != i and A[i][i]:
                f = A[q][i] / A[i][i]
                A[q] = [a - f * c for a, c in zip(A[q], A[i])]
                v[q] -= f * v[i]
    return [v[i] / A[i][i] for i in range(k)]


def main():
    tools, dis, trace, rec, p5dir = sys.argv[1:6]
    sys.path.insert(0, tools)
    import p5model as P
    ns = {}
    exec(compile(open(p5dir + "/p5count.py").read().replace("\nmain()\n", "\n"), "p5count.py", "exec"), ns)
    ins = P.load_disasm(open(dis).read())
    calls = P.read_trace(open(trace, "rb").read())
    index = P.read_index(open(trace + ".idx", "rb").read())
    b = open(rec, "rb").read()
    at, nin = 64, []
    while at < len(b):
        tag, = struct.unpack_from("<I", b, at)
        at += 4
        if tag == 0x58:
            at += 4 + 132
        elif tag == 0x42:
            f = struct.unpack_from("<19I", b, at)
            at += 76
            nin.append(f[2])
            at += 48 * f[2]
        elif tag == 0x45:
            break
    passes = ("UA", "UC", "PA", "PC", "UX")
    m = ns["M"](ins, drain=0.0)
    agg = defaultdict(lambda: defaultdict(float))
    emit = defaultdict(list)
    for cid, eips in calls:
        r = index.get(cid)
        if r is None or r["pm"] not in (0xbc00, 0x2b800, 0x1000bc00):
            continue
        clk, _ = m.run(eips, ("_pt_one.isra.0", "_pt_one", "_tr_put"))
        key = (passes[r["pass_"]], r["pm"])
        cat = "refused" if r["ret"] == 0 else ("nopkt" if r["verts"] == 0 else "emit")
        a = agg[key]
        a[cat + "_calls"] += 1
        a[cat + "_clk"] += clk
        a[cat + "_in"] += nin[r["batch"]]
        a[cat + "_w"] += r["verts"]
        if cat == "emit":
            emit[key].append((r["verts"], nin[r["batch"]], clk))
    for key in sorted(agg):
        a = agg[key]
        w = a["emit_w"]
        tot = a["refused_clk"] + a["nopkt_clk"] + a["emit_clk"]
        rr = emit[key]
        y = [x[2] for x in rr]
        a1, b1 = solve([(1.0, x[0]) for x in rr], y)
        a2, b2, c2 = solve([(1.0, x[0], x[1] - x[0]) for x in rr], y)
        print("%s 0x%08x: all in %.1f a vertex written = refused %.1f (%d calls, %.1f%%) + no packet %.1f "
              "(%d calls, %d vertices in) + emitting %.1f (%d calls, %d in, %d written)"
              % (key[0], key[1], tot / w, a["refused_clk"] / w, a["refused_calls"], 100 * a["refused_clk"] / tot,
                 a["nopkt_clk"] / w, a["nopkt_calls"], a["nopkt_in"], a["emit_clk"] / w, a["emit_calls"],
                 a["emit_in"], w))
        print("    emitting calls: clocks = %.0f + %.1f x written (the call's share %.1f a vertex written); "
              "= %.0f + %.1f x written + %.1f x (input - written)"
              % (a1, b1, a1 * len(rr) / w, a2, b2, c2))


main()
