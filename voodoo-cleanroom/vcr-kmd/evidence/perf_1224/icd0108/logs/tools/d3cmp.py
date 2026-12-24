#!/usr/bin/env python3
"""d3cmp.py RUN.json REF.json: two DOOM 3 runs' S5 checker results (tools/nv10s5_trace_check.py --json),
compared on the counts it reads from retrogl.log (not from the trace, which is cut at its cap): the ratio
line (s5.ratio_line), the totals line (totals), the programs line (programs_line) and the p4 line. Each
count must be within the run-to-run tolerance S5's test accepts, max(50, n/1000) of the reference, and a
zero in the reference must be zero. Prints every field. Exit 0 = all within."""
import json, sys
run, ref = (json.load(open(p)) for p in sys.argv[1:3])
def fields(d):
    out = {}
    for k, v in sorted(((d.get("s5") or {}).get("ratio_line") or {}).items()):
        if isinstance(v, int):
            out["ratio." + k] = v
    for k, v in sorted((d.get("totals") or {}).items()):
        if isinstance(v, int):
            out["totals." + k] = v
    for k, v in sorted((d.get("programs_line") or {}).items()):
        if isinstance(v, int):
            out["programs." + k] = v
    out["p4_line"] = d.get("p4_line")
    return out
a, b = fields(run), fields(ref)
bad = 0
print(f"run {sys.argv[1]} (pass {run.get('pass')}) against ref {sys.argv[2]} (pass {ref.get('pass')})")
for k in sorted(set(a) | set(b)):
    x, y = a.get(k), b.get(k)
    if x is None or y is None:
        print(f"  {k:24s} run {x} ref {y}: MISSING"); bad += 1; continue
    tol = 0 if y == 0 else max(50, y // 1000)
    ok = abs(x - y) <= tol
    bad += 0 if ok else 1
    print(f"  {k:24s} run {x:>9} ref {y:>9} diff {x - y:>+7} tol {tol:>5} {'ok' if ok else 'OUT'}")
print(f"d3cmp: {len(set(a) | set(b))} field(s), {'all within' if not bad else '%d OUT' % bad}")
sys.exit(1 if bad else 0)
