#!/usr/bin/env python3
"""mut_step.py - break one rule of run_ringcost.sh at a time and confirm tests/python/test_ringcost_step.py
catches it (clean-room lane, 2026-12-22).

Each mutant is a copy of the script in a temporary folder with ONE change; the test file runs against it
through RINGCOST_SCRIPT (the scratch-repo flow tests, the static checks and the dry run all take the
mutant). The script itself is never edited. A mutation whose text is not found exactly once is BAD (the
table is stale); one no test catches is SURVIVED, and the run exits 1. Offline: the tests reach no box.

    python3 -B checks/mut_step.py        (about a minute; output: checks/mut_step.txt)
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parents[4]
SCRIPT = HERE / "run_ringcost.sh"
TEST = ROOT / "tests/python/test_ringcost_step.py"
W = Path(tempfile.mkdtemp())
src = SCRIPT.read_text()
M = [
 ("no PROF trap", "trap 'on_signal PROF 155' PROF\n", ""),
 ("CLEANED before the put-back", "quiet_signals\nbox_cleanup > $S/cleanup_after.txt 2>&1\n", "quiet_signals\nCLEANED=1\nbox_cleanup > $S/cleanup_after.txt 2>&1\n"),
 ("no quiet_signals in the end path", "\nquiet_signals\nbox_cleanup > $S/cleanup_after.txt", "\nbox_cleanup > $S/cleanup_after.txt"),
 ("on_exit does not stop the step", '    [ "$STUCK" = 1 ] || stop_child "the step is ending"\n', ""),
 ("release twice", '  [ "$RELEASED" = 1 ] || run_step python3 scripts/fleet/deployhold.py release $HOST', '  run_step python3 scripts/fleet/deployhold.py release $HOST'),
 ("selftest outside the guard", "python3 $GUARD $S/rcstep.py selftest", "python3 $S/rcstep.py selftest"),
 ("no CPU check on the run", "run_step python3 $S/rcstep.py run $EXE --out $S --expect-cpu $CPU", "run_step python3 $S/rcstep.py run $EXE --out $S"),
 ("no CPU check on the read", "rcstep.py read $S/ringcost.jsonl --expect-cpu $CPU 2>&1", "rcstep.py read $S/ringcost.jsonl 2>&1"),
 ("the hold never released at the end", "run_step python3 scripts/fleet/deployhold.py release $HOST || echo \"!!! deployhold release rc=$?\"\nRELEASED=1", "RELEASED=1"),
 ("0104 checked against 0100's ICD", "0104) ICDW=c8a1f86d;", "0104) ICDW=aa5b20e2;"),
 ("no md5 check", '[ "$(md5sum < $EXE | cut -c1-32)" = "$EXEMD5" ] || { echo "!!! $EXE is not $EXEMD5 - not run"; exit 1; }', ':'),
 ("SIGINT not at its default in a step", "  setsid env --default-signal=INT \"$@\" 7>&- 8>&- &", "  setsid \"$@\" 7>&- 8>&- &"),
 ("a step not in its own session", "  setsid env --default-signal=INT \"$@\" 7>&- 8>&- &", "  env --default-signal=INT \"$@\" 7>&- 8>&- &"),
 ("put-back skips box_state", "    run_step python3 $TG/box_state.py --glide $SYSG --icd $ICDW > $S/box_state_after.txt 2>&1\n    cat $S/box_state_after.txt\n", ""),
 # the review of dee260df (2026-12-22)
 ("no quiet_signals in on_exit", "  local rc=$?\n  exec 1>&7 2>&8\n  quiet_signals\n", "  local rc=$?\n  exec 1>&7 2>&8\n"),
 ("no CPU check on the costs", "python3 $S/rcstep.py costs $S/ringcost.jsonl --expect-cpu $CPU ${v%%:*}",
  "python3 $S/rcstep.py costs $S/ringcost.jsonl ${v%%:*}"),
 ("the dry chain takes the Wine run's costs as a measurement",
  'grep -q "^NOT MEASURED (rcstep.py costs ran without --expect-cpu" $DRYDIR/costs.txt',
  '! grep -q "^NOT MEASURED (rcstep.py costs ran without --expect-cpu" $DRYDIR/costs.txt'),
]
bad = 0
bad_n = 0
for name, a, b in M:
    n = src.count(a)
    if n != 1:
        print(f"BAD      {name}: found {n} times"); bad = 1; bad_n += 1; continue
    m = W / "run_ringcost.sh"
    m.write_text(src.replace(a, b, 1))
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                        str(TEST)], capture_output=True, text=True,
                       env=dict(os.environ, RINGCOST_SCRIPT=str(m), PYTHONDONTWRITEBYTECODE="1"), timeout=900,
                       cwd=str(ROOT))
    first = next((l for l in r.stdout.splitlines() if l.startswith("FAILED")), "")
    print(("caught  " if r.returncode else "SURVIVED") + f" {name}: {first[:150]}")
    if r.returncode == 0:
        bad = 1
        bad_n += 1
shutil.rmtree(W, ignore_errors=True)
print(f"{len(M)} mutations, {len(M) - bad_n} caught" if not bad else "!!! a mutation was not caught, or the table is stale")
sys.exit(bad)
