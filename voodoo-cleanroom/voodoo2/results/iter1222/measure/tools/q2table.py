#!/usr/bin/env python3
"""q2table.py CMP_DIR > q2_fixed_table.md - the fixed-clock Quake II per-frame table of the iter1222
Measure stage from shotcmp.py's JSON (dither1222/measure/tools/shotcmp.py): A and B against 3dfx run 1,
and 3dfx run 2 against run 1."""
import json, os, statistics, sys

d = sys.argv[1]
B = json.load(open(os.path.join(d, "q2_fixed_B_vs_3dfx1.json")))["per_frame"]
A = json.load(open(os.path.join(d, "q2_fixed_A_vs_3dfx1.json")))["per_frame"]
S = json.load(open(os.path.join(d, "q2_fixed_3dfx2_vs_3dfx1.json")))["per_frame"]
B2 = json.load(open(os.path.join(d, "q2_fixed_B_vs_3dfx2.json")))["per_frame"]
print("| our frame | 3dfx frame | A f469ceea: > 8 | A: any | A max gap | **B 593e9493: > 8** | B: any | B max gap "
      "| B vs 3dfx run 2: any | 3dfx run 2 vs run 1 (same frame): any |")
print("|---|---|---|---|---|---|---|---|---|---|")
for n in sorted(B, key=int):
    b, a, b2 = B[n], A[n], B2[n]
    s = S.get(str(int(n) + b["offset"]))
    print("| %s | %d | %d | %d | %d | **%d** | %d | %d | %d | %s |" % (
        n, int(n) + b["offset"], a["px_gt8"], a["px_any"], a["max_gap"], b["px_gt8"], b["px_any"], b["max_gap"],
        b2["px_any"], s["px_any"] if s else "-"))
med = lambda xs: statistics.median(xs)
ga = [v["px_gt8"] for v in A.values()]; aa = [v["px_any"] for v in A.values()]
gb = [v["px_gt8"] for v in B.values()]; ab = [v["px_any"] for v in B.values()]
ss = [v["px_any"] for v in S.values()]
print("| **median / max** | | **%s / %d** | %s / %d | %d | **%s / %d** | %s / %d | %d | %d | %s / %d (32 frames) |" % (
    med(ga), max(ga), med(aa), max(aa), max(v["max_gap"] for v in A.values()), med(gb), max(gb), med(ab), max(ab),
    max(v["max_gap"] for v in B.values()), max(v["px_any"] for v in B2.values()), med(ss), max(ss)))
