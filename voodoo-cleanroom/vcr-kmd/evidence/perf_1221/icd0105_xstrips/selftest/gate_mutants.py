#!/usr/bin/env python3
"""run_gate.sh's mutation check (part of run_selftest.sh): each mutant removes ONE safeguard from a copy
of run_gate.sh, and gate_cases.sh (the real cases, against that copy in the mock repo) must fail on it.
Writes only in temp dirs; nothing touches a box."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = (HERE.parent / "run_gate.sh").read_text()
M = [
    ("G1 a fetch keeps an older log", '  rm -f "$1"\n', ""),
    ("G2 a shot keeps an older run.json", '  rm -rf "$E/shots/$label"\n', ""),
    ("G3 no log clear before a shot",
     '  python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear (shot $label)"\n', ""),
    ("G4 trishot run directly, not through xshot.py", "python3 $E/xshot.py $TS $label", "python3 $TS $label"),
    ("G5 a shot's own log not fetched", "  fetch $E/icdlog_shot_$label.log\n", ""),
    ("G6 xssum's verdict ignored",
     '|| { echo "!!! xssum: a required result is missing or wrong"; fail=1; }', "|| true"),
    ("G7 the restore's result ignored", '|| { echo "!!! restore rc=$?"; fail=1; }', "|| true"),
    ("G8 the candidate's md5 not checked",
     '[ "$(md5sum < "$DX" | cut -c1-8)" = d8de66ed ] || { echo "!!! $DX is not d8de66ed"; exit 1; }\n', ""),
    ("G9 the box taken as found without looking",
     '  || { cat $E/box_state_before.txt; echo "!!! .124 is not as the gate expects - not run"; exit 1; }\n',
     "  || true\n"),
    ("G10 TSE run after a round that did not finish",
     "if [ $ok = 1 ]; then\n  if python3 $RESTORE --icd $DX", "if true; then\n  if python3 $RESTORE --icd $DX"),
    ("G11 the after-check ignored",
     '|| { echo "!!! .124 is NOT as the gate found it"; fail=1; }', "|| true"),
]
d = Path(tempfile.mkdtemp(prefix="xs-gate-mutants-"))
killed = 0
for name, old, new in M:
    assert SRC.count(old) == 1, (name, SRC.count(old))
    f = d / (name.split()[0] + "_run_gate.sh")
    f.write_text(SRC.replace(old, new))
    r = subprocess.run(["bash", str(HERE / "gate_cases.sh")], capture_output=True, text=True,
                       env=dict(os.environ, GATE=str(f)))
    if r.returncode == 2:
        print(f"{name}: the cases did not run - {(r.stdout + r.stderr).strip()[-200:]}")
        sys.exit(2)
    fails = [l.strip() for l in r.stdout.splitlines() if l.startswith("FAIL")]
    killed += r.returncode != 0
    print(f"{name}: {'KILLED' if r.returncode else 'SURVIVED'}" + (f"  by {fails[0][:90]}" if fails else ""))
shutil.rmtree(d, ignore_errors=True)
print(f"== {killed} of {len(M)} killed")
sys.exit(0 if killed == len(M) else 1)
