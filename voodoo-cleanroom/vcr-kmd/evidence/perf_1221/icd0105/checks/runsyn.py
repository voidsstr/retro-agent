#!/usr/bin/env python3
r"""runsyn.py - every synthetic case of mksyn.py through a gatesum.py, against what it must say
(clean-room lane, ICD 0.1.105 release gate, 2026-12-22). Host only: nothing here talks to a box.

    runsyn.py [--gatesum <file>] [--work <dir>] [case ...]

--gatesum runs another copy of gatesum.py (the reviewed one: checks/gatesum.pre-review.txt) from a
scratch tree that sees the same sibling folders (perf_1220/trilist/gate, perf_1221/rtmodes) through
symlinks. Prints one line per case, OK or MISMATCH with what differed; exit 0 only when every case
is as expected. tests/python/test_icd0105_gate.py runs the same table.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent            # icd0105/checks
GATE = HERE.parent                                 # icd0105
EVID = GATE.parents[1]                             # vcr-kmd/evidence
P, F, N = "PASS", "FAIL", "NO VERDICT"
# (case, mutations, {criterion text prefix: verdict} - "*": every criterion, deciding or not -, gate passes)
CASES = (
    ("base", "", {"*": P}, True),
    ("nod3", "nod3", {"doom3 frames": N}, False),
    ("offon", "offon", {"doom3 frames": N, "compact2 on the card": F}, False),
    ("outlier", "outlier", {"speed q3_16": N}, False),
    ("notag", "notag", {"cells": F, "speed q3_16": N}, False),
    ("d3short", "d3short", {"doom3 frames": N}, False),
    ("d3pairnoise", "d3pairnoise", {"doom3 pairs": N}, False),
    ("d3pairslow", "d3pairslow", {"doom3 pairs": F}, False),
    ("d3pairtiny", "d3pairtiny", {"doom3 pairs": N}, False),
    ("rtgame", "rtnoprof", {"speed rt16": P}, True),
    ("rtgamewide", "rtnoprof,rtgamewide", {"speed rt16": N}, False),
    ("c2missing", "c2missing", {"compact2 on the card": F}, False),
    ("c2off", "c2off", {"compact2 on the card": F}, False),
    ("c2sum", "c2sum", {"compact2 on the card": F}, False),
    ("c2chunked", "c2chunked", {"compact2 on the card": N}, False),
    ("c2quiet", "c2quiet", {"compact2 on the card": N, "doom3 exit": N}, False),
    ("baseB", "baseB", {"*": P}, True),
    ("q3slow", "q3slow", {"speed q3_16": F}, False),
    ("d3pair", "d3pair", {"doom3 pairs": N}, False),
    ("csclimb", "csclimb", {"speed cs": N}, False),
    ("badicd", "badicd", {"cells": F}, False),
    ("obad", "obad", {"icd log, timed rounds": F, "compact2 on the card": F}, False),
    ("sysextra", "sysextra", {"icd log, timed rounds": F}, False),
    ("pic32", "pic32", {"pictures 32 bpp": F}, False),
    ("noise32", "noise32", {"pictures 32 bpp": P}, True),
    ("pic16same", "pic16same", {"pictures 16 bpp: 0.1.105 != 0.1.104": F}, False),
    ("pic16noise", "pic16noise", {"pictures 16 bpp: 0.1.105 != 0.1.104": F}, False),
    ("t16bad", "t16bad", {"pictures 16 bpp: RETROGL_TEXROUND=0": N}, False),
    ("d3drift", "d3drift", {"doom3 frames": N}, True),
    ("d3changed", "d3changed", {"doom3 frames": F}, False),
    ("proofkill", "proofkill", {"doom3 exit": N, "compact2 on the card": P}, True),
    ("box", "box", {"box restored": F}, False),
)
VERDICT = re.compile(r"^(PASS|FAIL|NO VERDICT) +(.*)$")


def runtime(work, gatesum_text):
    """a scratch evidence tree whose gatesum.py is this text and whose siblings are the real ones"""
    ev = work / "ev"
    if ev.exists():
        shutil.rmtree(ev)
    (ev / "perf_1221" / "icd0105").mkdir(parents=True)
    (ev / "perf_1220").symlink_to(EVID / "perf_1220")
    (ev / "perf_1221" / "rtmodes").symlink_to(EVID / "perf_1221" / "rtmodes")
    p = ev / "perf_1221" / "icd0105" / "gatesum.py"
    p.write_text(gatesum_text)
    return p


def judge(gatesum, syn):
    """({criterion text: verdict}, gate passed, gatesum's output)"""
    r = subprocess.run([sys.executable, str(gatesum), str(syn)], capture_output=True, text=True, timeout=300)
    got = {}
    for line in r.stdout.splitlines():
        m = VERDICT.match(line)
        if m:
            got[m.group(2)] = m.group(1)
    passed = "== GATE: PASS" in r.stdout
    if passed != (r.returncode == 0):
        got["(exit status)"] = f"exit {r.returncode} with gate {'PASS' if passed else 'not passed'}"
    return got, passed, r.stdout + r.stderr


def build(case, work):
    """the case's synthetic gate folder, work/<case> (mksyn.py; built again every call)"""
    name, mut = case[0], case[1]
    syn = work / name
    subprocess.run([sys.executable, str(HERE / "mksyn.py"), str(GATE), str(syn)] + ([mut] if mut else []),
                   check=True, capture_output=True, timeout=300)
    return syn


def compare(case, got, passed):
    """what differs from the case's expectations (empty: as expected)"""
    _, _, want, gate_pass = case
    bad = []
    if len([t for t in got if t != "(exit status)"]) != 17:
        bad.append(f"{len(got)} criteria printed, not 17")
    for prefix, v in want.items():
        hit = [(t, gv) for t, gv in got.items() if t.startswith(prefix) or (prefix == "*" and t != "(exit status)")]
        if not hit:
            bad.append(f"no criterion starts '{prefix}'")
        bad += [f"{t[:60]}: {gv}, want {v}" for t, gv in hit if gv != v]
    if passed != gate_pass:
        bad.append(f"gate {'PASSED' if passed else 'not passed'}, want {'PASS' if gate_pass else 'not passed'}")
    if "(exit status)" in got:
        bad.append(got["(exit status)"])
    return bad


def check(case, gatesum, work):
    got, passed, out = judge(gatesum, build(case, work))
    return compare(case, got, passed), out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gatesum", help="another gatesum.py text to run (default: this folder's)")
    ap.add_argument("--work", help="where the synthetic runs go (default: a temporary folder)")
    ap.add_argument("cases", nargs="*")
    a = ap.parse_args()
    work = Path(a.work) if a.work else Path(tempfile.mkdtemp(prefix="icd0105syn_"))
    work.mkdir(parents=True, exist_ok=True)
    gatesum = runtime(work, Path(a.gatesum).read_text()) if a.gatesum else GATE / "gatesum.py"
    n_bad = 0
    for case in CASES:
        if a.cases and case[0] not in a.cases:
            continue
        bad, _ = check(case, gatesum, work)
        n_bad += bool(bad)
        print(f"{case[0]:<12s} {'OK' if not bad else 'MISMATCH: ' + '; '.join(bad)}")
    print(f"{'ALL AS EXPECTED' if not n_bad else f'{n_bad} case(s) NOT as expected'} ({gatesum})")
    return 1 if n_bad else 0


if __name__ == "__main__":
    sys.exit(main())
