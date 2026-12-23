#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""reweight.py - the P5 model's clocks a vertex for the WHOLE recording, not just the traced
sample, and the factor .243's measurement is above it (plan F7's WHY.md, clean-room lane, mglx,
2026-12-23).

    python3 reweight.py <minigl/tools> <dis.txt> <trace> <demo1.pktrec> <dir of p5count.py> [<243_time.txt>]

pkttime's trace mode traces every 50th call, and the sample's calls are not the recording's:
for the 10-word layout it has 5.73 vertices written a call where the recording has 5.17, so a
per-call cost weighs less in it. Here each traced call's modelled clocks (p5model.py, no bus) are
fitted per pass and layout and per kind of call - refused (mgl_emit_pkt returned 0), no packet
(it returned non-zero and wrote nothing: every triangle culled), emitting - as
  refused, no packet:  clocks = a + b x input vertices
  emitting:            clocks = a + b x written + c x (input - written)
(the mean a call when a kind has fewer than 3 distinct sizes in the sample), and the fits are
summed over every call of that layout in the recording, from its recorded n, return and count.
With 243_time.txt (plan c's report from .243) each row also gets the measured rate and the
measured / model factor. Model clocks are estimates, not timings."""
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
        if abs(A[i][i]) < 1e-9:
            return None
        for q in range(k):
            if q != i:
                f = A[q][i] / A[i][i]
                A[q] = [a - f * c for a, c in zip(A[q], A[i])]
                v[q] -= f * v[i]
    return [v[i] / A[i][i] for i in range(k)]


def kind(ret, written):
    return "refused" if ret == 0 else ("nopkt" if written == 0 else "emit")


def main():
    tools, dis, trace, rec, p5dir = sys.argv[1:6]
    report = sys.argv[6] if len(sys.argv) > 6 else None
    sys.path.insert(0, tools)
    import p5model as P
    ns = {}
    exec(compile(open(p5dir + "/p5count.py").read().replace("\nmain()\n", "\n"), "p5count.py", "exec"), ns)
    ins = P.load_disasm(open(dis).read())
    calls = P.read_trace(open(trace, "rb").read())
    index = P.read_index(open(trace + ".idx", "rb").read())
    # the recording: every batch's layout (as recorded: unpacked), n, return and vertices written
    b = open(rec, "rb").read()
    at, batches = 64, []
    while at < len(b):
        tag, = struct.unpack_from("<I", b, at)
        at += 4
        if tag == 0x58:
            at += 4 + 132
        elif tag == 0x42:
            f = struct.unpack_from("<19I", b, at)
            at += 76
            ret = f[14] - (1 << 32) if f[14] >= 1 << 31 else f[14]
            batches.append((f[10], f[2], ret, f[16]))
            at += 48 * f[2]
        elif tag == 0x45:
            break
        else:
            raise SystemExit("unknown record 0x%x at %d" % (tag, at - 4))
    passes = ("UA", "UC", "PA", "PC", "UX")
    twin = {0xbc00: 0x1000bc00}
    m = ns["M"](ins, drain=0.0)
    sample = defaultdict(lambda: defaultdict(list))
    for cid, eips in calls:
        r = index.get(cid)
        if r is None:
            continue
        clk, _ = m.run(eips, ("_pt_one.isra.0", "_pt_one", "_tr_put"))
        n_in = batches[r["batch"]][1]
        sample[(passes[r["pass_"]], r["pm"])][kind(r["ret"], r["verts"])].append((n_in, r["verts"], clk))
    measured = {}
    if report:
        import re
        t = open(report).read().replace("\r", "")
        for mm in re.finditer(r"^layout (\w+) pmask=(\S+) .*?vertices=(\d+) .*?clocks_min=(\d+)", t, re.M):
            if int(mm.group(3)):
                measured[(mm.group(1), int(mm.group(2), 16))] = int(mm.group(4)) / int(mm.group(3))
    print("pass layout       sample: calls v/call  model/v | recording: calls v/call  model/v (refused, no packet, emitting a call)"
          + ("  | .243/v  factor (sample, recording)" if report else ""))
    for key in sorted(sample):
        p, pm = key
        recpm = 0xbc00 if pm == 0x1000bc00 else pm
        full = [x for x in batches if x[0] == recpm]
        if not full:
            continue
        fits, mean = {}, {}
        for k, rows in sample[key].items():
            mean[k] = sum(r[2] for r in rows) / len(rows)
            if k == "emit":
                X = [(1.0, r[1], r[0] - r[1]) for r in rows]
                ok = len(set((r[1], r[0] - r[1]) for r in rows)) >= 4
            else:
                X = [(1.0, r[0]) for r in rows]
                ok = len(set(r[0] for r in rows)) >= 3
            fits[k] = solve(X, [r[2] for r in rows]) if ok else None
        tot, w_full, per = 0.0, 0, defaultdict(lambda: [0, 0.0])
        for _, n_in, ret, wr in full:
            k = kind(ret, wr)
            if k not in mean:
                k = "emit" if wr else min(mean, key=lambda q: q != "nopkt")
            f = fits.get(k)
            if f is None:
                c = mean[k]
            elif k == "emit":
                c = f[0] + f[1] * wr + f[2] * (n_in - wr)
            else:
                c = f[0] + f[1] * n_in
            tot += c
            w_full += wr
            per[k][0] += 1
            per[k][1] += c
        s_calls = sum(len(v) for v in sample[key].values())
        s_w = sum(r[1] for v in sample[key].values() for r in v)
        s_clk = sum(r[2] for v in sample[key].values() for r in v)
        line = ("%s   0x%08x  %5d  %5.2f  %6.1f  | %5d  %5.2f  %6.1f  (%s)" % (
            p, pm, s_calls, s_w / s_calls, s_clk / s_w, len(full), w_full / len(full), tot / w_full,
            ", ".join("%s %d x %.0f" % (k, per[k][0], per[k][1] / per[k][0]) for k in ("refused", "nopkt", "emit") if per[k][0])))
        if key in measured:
            line += "  | %6.1f  x%.3f, x%.3f" % (measured[key], measured[key] / (s_clk / s_w), measured[key] / (tot / w_full))
        print(line)


main()
