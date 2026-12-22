#!/usr/bin/env python3
"""smoke_check.py - did the deploy's smoke round run every cell, and does no title read below the
state it replaced? (perf_1221/deploy0104, 2026-12-21)

Reads the v56k_aa_round.py log: one line per cell, "[hh:mm:ss]   [n/N] <label> <lane> <WxHxD> <fps> fps".
Every cell of cells_smoke.json must have a number. Each "_a1" cell must read at least its FLOOR: the
lowest A-arm (= the 0.1.100 + 094g state being replaced) of the 094i no-AA gate, less 3 %. CS 1.6 has
no floor: its cells climb run after run in every round (50 -> 136 in the 094i gate), so one cell
says only that it ran. Exit 0 = keep the deploy, 1 = roll back.

  python3 smoke_check.py <round.log> <cells_smoke.json>
"""
import json
import re
import sys

# the 094i gate's A arms (glide094i/run_gate.log, 14:37-16:48): min of a1..a3, then -3 %
A_MIN = {"tse": 48.6, "rt16": 90.1, "q3_16": 153.0, "q3_32": 122.0, "ut": 65.2, "q2": 173.2, "d3": 12.1}
FLOOR = {t: round(v * 0.97, 1) for t, v in A_MIN.items()}
LINE = re.compile(r"\]\s+\[(\d+)/(\d+)\]\s+(\S+)\s+\S+\s+(\d+)x(\d+)x(\d+)\s+([0-9.]+) fps\s*$")


def check(log_text, cells):
    want = [c[0] for c in cells]
    got = {}
    for ln in log_text.splitlines():
        m = LINE.search(ln)
        if m:
            got[m.group(3)] = float(m.group(7))
    bad = []
    for lab in want:
        if lab not in got:
            bad.append(f"{lab}: no fps (the cell did not finish)")
    for lab, fps in sorted(got.items()):
        t, _, arm = lab.rpartition("_")
        if arm != "a1" or t not in FLOOR:
            continue
        if fps < FLOOR[t]:
            bad.append(f"{lab}: {fps} fps < floor {FLOOR[t]} (the replaced state read {A_MIN[t]})")
    return got, bad


def main(argv):
    log_text = open(argv[1], errors="replace").read()
    cells = json.load(open(argv[2]))
    got, bad = check(log_text, cells)
    for lab in [c[0] for c in cells]:
        t = lab.rpartition("_")[0]
        fl = f"  floor {FLOOR[t]}" if lab.endswith("_a1") and t in FLOOR else ""
        print(f"  {lab:12s} {got.get(lab, 'MISSING')}{fl}")
    if bad:
        print("SMOKE FAILED:")
        for b in bad:
            print("  " + b)
        return 1
    print(f"SMOKE OK: {sum(1 for c in cells if c[0] in got)} of {len(cells)} cells, every floor met")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
