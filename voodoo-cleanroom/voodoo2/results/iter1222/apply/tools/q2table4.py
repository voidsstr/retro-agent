#!/usr/bin/env python3
"""q2table4.py CMP_DIR > q2_fixed_table.md - the iter1222 Apply stage's fixed-clock Quake II table, from
shotcmp.py's JSON (dither1222/measure/tools/shotcmp.py), everything against THIS stage's 3dfx run 1:
  B2 cff8df2d (the candidate), A f469ceea (the deployed build; its frames from the Measure stage's run),
  B2 against 3dfx run 2, 3dfx run 2 against run 1, and this stage's 3dfx run 1 against the Measure
  stage's (the same Glide, the same demo, two sessions).
Gate (b): B2 median 0 and at most 11 pixels > 8 off; and B2's 'any' below A's in every frame."""
import json, os, statistics, sys

d = sys.argv[1]
L = lambda n: json.load(open(os.path.join(d, n + ".json")))["per_frame"]
B2, A, B2r2, S, X = (L("ap_q2_B2_vs_3dfx1"), L("ap_q2_A_vs_3dfx1"), L("ap_q2_B2_vs_3dfx2"),
                     L("ap_q2_3dfx2_vs_3dfx1"), L("ap_q2_3dfx1_vs_measure3dfx1"))
print("| our frame | 3dfx frame | **B2 cff8df2d: > 8** | B2: any | B2 max gap | A f469ceea: > 8 | A: any "
      "| B2 any < A any? | B2 vs 3dfx run 2: any | 3dfx run 2 vs run 1: any | 3dfx run 1 vs Measure's: any |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
below = []
for n in sorted(B2, key=int):
    b, a, r2 = B2[n], A[n], B2r2[n]
    f3 = str(int(n) + b["offset"])
    s, x = S.get(f3), X.get(f3)
    ok = b["px_any"] < a["px_any"]
    below.append(ok)
    print("| %s | %s | **%d** | %d | %d | %d | %d | %s | %d | %s | %s |" % (
        n, f3, b["px_gt8"], b["px_any"], b["max_gap"], a["px_gt8"], a["px_any"], "yes" if ok else "**NO**",
        r2["px_any"], s["px_any"] if s else "-", x["px_any"] if x else "-"))
med = statistics.median
gb = [v["px_gt8"] for v in B2.values()]; ab = [v["px_any"] for v in B2.values()]
ga = [v["px_gt8"] for v in A.values()]; aa = [v["px_any"] for v in A.values()]
print("| **median / max** | | **%s / %d** | %s / %d | %d | %s / %d | %s / %d | %d of %d | %d | %s / %d (%d frames) | %s / %d (%d frames) |" % (
    med(gb), max(gb), med(ab), max(ab), max(v["max_gap"] for v in B2.values()), med(ga), max(ga), med(aa), max(aa),
    sum(below), len(below), max(v["px_any"] for v in B2r2.values()),
    med([v["px_any"] for v in S.values()]), max(v["px_any"] for v in S.values()), len(S),
    med([v["px_any"] for v in X.values()]), max(v["px_any"] for v in X.values()), len(X)))
gate = med(gb) == 0 and max(gb) <= 11 and all(below)
print()
print("Gate (b): B2 median %s (bar 0), max %d (bar 11), any below A's in %d of %d frames -> %s" % (
    med(gb), max(gb), sum(below), len(below), "PASS" if gate else "FAIL"))
