#!/usr/bin/env python3
"""smoke_check.py - keep or roll back the deploy of ICD 0.1.106-pgo124h + h5 Glide 094k on .124
(perf_1229/deploy0106pgo, clean-room lane, 2026-12-29). Written BEFORE the run; the rules below are
the decision, and the run does not change them.

Derived from perf_1221/deploy0104/smoke_check.py (never run: that deploy was held for the user's
decision). Two changes: DOOM 3 is gone (the user abandoned DOOM 3 and CS:Source on the V5 6000 on
2026-12-28), and every cell must have RUN ON THE DEPLOYED PAIR - the row's own icd_md5 / glide3x_md5
(the files the bench read on the box) - so a smoke round that ran on anything else cannot pass.

KEEP (exit 0) only when ALL of these hold; any one failing = ROLL BACK (exit 1):
  1. every cell of cells_smoke.json printed an fps line in the round log;
  2. every "_a1" cell of a title with a FLOOR reads at least that floor. FLOOR = the lowest A arm of
     the 094i no-AA gate (perf_1221/glide094i/run_gate.log, 2026-12-21 14:37-16:48) - which is the
     0.1.100 aa5b20e2 + 094g d2c099dc state this deploy replaces - less 3 %. Counter-Strike 1.6 has no
     floor: its cells climb run after run in every round (50 -> 136 in the 094i gate), so one cell
     says only that it ran;
  3. no cell's row names an ICD other than WANT_ICD (icd_md5) or a Glide other than WANT_GLIDE
     (glide3x_md5). UT99 runs Glide through g2on3 and loads no ICD: only its Glide is checked. A row
     that records no md5 is a NOTE, never a pass of rule 3 by itself - and if NO row of the round
     records the deployed ICD, or none records the deployed Glide, that is a failure (the round
     proved nothing about the deploy).

  python3 smoke_check.py <round.log> <cells_smoke.json> <round outdir>
"""
import csv
import json
import re
import sys
from pathlib import Path

WANT_ICD = "5599d4d24d7e7fbc561f6a105bb03372"      # 0.1.106-pgo124h
WANT_GLIDE = "1a9c053b882edd6bbd012b5e774d1a4d"    # h5 Glide 094k C
NO_ICD = ("ut",)                                    # Glide titles: no ICD on the row to judge
# the 094i gate's A arms (0.1.100 + 094g): min of a1..a3, then -3 %
A_MIN = {"tse": 48.6, "rt16": 90.1, "q3_16": 153.0, "q3_32": 122.0, "ut": 65.2, "q2": 173.2}
FLOOR = {t: round(v * 0.97, 1) for t, v in A_MIN.items()}
LINE = re.compile(r"\]\s+\[(\d+)/(\d+)\]\s+(\S+)\s+\S+\s+(\d+)x(\d+)x(\d+)\s+([0-9.]+) fps\s*$")
HEX = re.compile(r"^[0-9a-f]{32}$")


def last_row(path):
    try:
        rows = list(csv.DictReader(Path(path).open(newline="", errors="replace")))
    except (OSError, csv.Error):
        return None
    return rows[-1] if rows else None


def check(log_text, cells, rows):
    """rows: {label: results.csv last row (dict) or None}. Returns (got, bad, notes)."""
    want = [c[0] for c in cells]
    got = {}
    for ln in log_text.splitlines():
        m = LINE.search(ln)
        if m:
            got[m.group(3)] = float(m.group(7))
    bad, notes = [], []
    for lab in want:
        if lab not in got:
            bad.append(f"{lab}: no fps (the cell did not finish)")
    for lab, fps in sorted(got.items()):
        t, _, arm = lab.rpartition("_")
        if arm == "a1" and t in FLOOR and fps < FLOOR[t]:
            bad.append(f"{lab}: {fps} fps < floor {FLOOR[t]} (the replaced 0.1.100 + 094g state read {A_MIN[t]})")
    seen_icd = seen_glide = False
    for lab in want:
        row = rows.get(lab)
        t = lab.rpartition("_")[0]
        if row is None:
            notes.append(f"{lab}: no results.csv row")
            continue
        icd = (row.get("icd_md5") or "").strip().lower()
        gl = (row.get("glide3x_md5") or "").strip().lower()
        if t not in NO_ICD:
            if HEX.match(icd):
                if icd != WANT_ICD:
                    bad.append(f"{lab}: the row's ICD is {icd[:8]}, not the deployed {WANT_ICD[:8]}")
                else:
                    seen_icd = True
            else:
                notes.append(f"{lab}: the row records no ICD md5 ({icd or 'empty'})")
        if HEX.match(gl):
            if gl != WANT_GLIDE:
                bad.append(f"{lab}: the row's Glide is {gl[:8]}, not the deployed {WANT_GLIDE[:8]}")
            else:
                seen_glide = True
        else:
            notes.append(f"{lab}: the row records no glide3x md5 ({gl or 'empty'})")
    if not seen_icd:
        bad.append(f"no row of the round records the deployed ICD {WANT_ICD[:8]}")
    if not seen_glide:
        bad.append(f"no row of the round records the deployed Glide {WANT_GLIDE[:8]}")
    return got, bad, notes


def main(argv):
    log_text = open(argv[1], errors="replace").read()
    cells = json.load(open(argv[2]))
    outdir = Path(argv[3])
    rows = {c[0]: last_row(outdir / c[0] / "results.csv") for c in cells}
    got, bad, notes = check(log_text, cells, rows)
    print(f"  {'cell':12s} {'fps':>7s}  {'floor':>6s}  {'0.1.100+094g A min':>18s}  icd      glide3x")
    for lab in [c[0] for c in cells]:
        t = lab.rpartition("_")[0]
        r = rows.get(lab) or {}
        fl = f"{FLOOR[t]:6.1f}" if lab.endswith("_a1") and t in FLOOR else "     -"
        am = f"{A_MIN[t]:18.1f}" if lab.endswith("_a1") and t in A_MIN else " " * 17 + "-"
        print(f"  {lab:12s} {str(got.get(lab, 'MISSING')):>7s}  {fl}  {am}  "
              f"{(r.get('icd_md5') or '-')[:8]:8s} {(r.get('glide3x_md5') or '-')[:8]}")
    for n in notes:
        print("  note: " + n)
    if bad:
        print("SMOKE FAILED:")
        for b in bad:
            print("  " + b)
        return 1
    print(f"SMOKE OK: {sum(1 for c in cells if c[0] in got)} of {len(cells)} cells, every floor met, "
          f"every recorded ICD/Glide the deployed pair")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
