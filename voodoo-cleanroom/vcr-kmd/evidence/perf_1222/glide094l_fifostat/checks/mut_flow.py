"""Mutation check of checks/flow_test.sh (clean-room lane, perf_1222/glide094l_fifostat): plant a fault
in a temporary copy of run_fifostat.sh, run the flow test against it (FLOW_SCRIPT), expect a scenario
to go wrong. Host only: the flow test's python3 is a stub, nothing reaches a box.

Rewritten after the review (2026-12-22) for the rewritten step: the old mutants with their new text,
and the faults the review's finding is about (the running round not stopped before the box is put
back, the round in the foreground again, no session of its own, SIGINT ignored in it, the windows
run_step and stop_child close, signals during the put-back).

    python3 checks/mut_flow.py     (output: checks/mut_flow.txt)
"""
import os, subprocess, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
STEP = HERE / "run_fifostat.sh"
FLOW = HERE / "checks/flow_test.sh"

MUTS = [
    # ---- the flow as before the review ----
    ("no EXIT trap", "  trap on_exit EXIT\n", "\n"),
    ("RAN set after the round (a killed round's trace not fetched)",
     "  RAN=\"$RAN $t\"              # before the round: a step that dies in it still fetches what it traced\n"
     "  round $t $NEXT || {",
     "  round $t $NEXT && RAN=\"$RAN $t\" || {"),
    ("rounds go on after a failed one", "round_$t failed: the rounds after it were NOT run (its failed cell may have left the board wedged)\"; break; }",
     "round_$t failed: the rounds after it were NOT run (its failed cell may have left the board wedged)\"; }"),
    ("every round reboots", "  NEXT=--no-reboot\n", "  NEXT=\"\"\n"),
    ("no round reboots", "NEXT=\"\"\nFAILED=\"\"\n", "NEXT=--no-reboot\nFAILED=\"\"\n"),
    ("0104 stages 0.1.100", "  0104) ICD=$D104; ICDW=c8a1f86d; SYSG=877684c2;;", "  0104) ICD=$D100; ICDW=aa5b20e2; SYSG=877684c2;;"),
    ("an unknown box state runs anyway", "    echo \"!!! .124 is neither 094g d2c099dc + ICD 0.1.100 aa5b20e2 nor 094i 877684c2 + ICD 0.1.104 c8a1f86d - not run\"\n    exit 1",
     "    echo \"!!! .124 is neither 094g d2c099dc + ICD 0.1.100 aa5b20e2 nor 094i 877684c2 + ICD 0.1.104 c8a1f86d - not run\"\n    STATE=0100"),
    ("a failed clear runs anyway", "  [ $rc = 0 ] || { echo \"!!! the box's old files could not be cleared - not run\"; exit 1; }",
     "  [ $rc = 0 ] || echo \"!!! the box's old files could not be cleared - not run\""),
    ("cleanup stops at a failed fetch", "    [ $rc = 0 ] || echo \"!!! fetch rc=$rc",
     "    [ $rc = 0 ] || return 1\n    [ $rc = 0 ] || echo \"!!! fetch rc=$rc"),
    ("a failed round still exits 0", "round $t $NEXT || { FAILED=\"$FAILED round_$t\";", "round $t $NEXT || { FAILED=\"$FAILED\";"),
    ("a failed cleanup still exits 0", "grep -q \"^!!!\" $S/cleanup_after.txt && FAILED=\"$FAILED cleanup\"", "true"),
    ("released twice", "RELEASED=1\ntrap - INT TERM", "RELEASED=0\ntrap - INT TERM"),
    ("the hold never released by the trap",
     "  [ \"$RELEASED\" = 1 ] || run_step python3 scripts/fleet/deployhold.py release $HOST || echo \"!!! deployhold release rc=$?\"\n  exit $rc\n}",
     "  exit $rc\n}"),
    ("restore before unstage",
     "  run_step python3 $S/fifostep.py unstage $GFW $CELLS --wait 60\n  rc=$?\n"
     "  [ $rc = 0 ] || echo \"!!! unstage rc=$rc: a glide3x.dll may still be beside a game, or a game still runs - see above\"\n"
     "  run_step python3 $RESTORE --icd $ICD --want $ICDW --local || echo \"!!! restore rc=$?\"\n",
     "  run_step python3 $RESTORE --icd $ICD --want $ICDW --local || echo \"!!! restore rc=$?\"\n"
     "  run_step python3 $S/fifostep.py unstage $GFW $CELLS --wait 60\n  rc=$?\n"
     "  [ $rc = 0 ] || echo \"!!! unstage rc=$rc: a glide3x.dll may still be beside a game, or a game still runs - see above\"\n"),
    # ---- the games closed first ----
    ("no close in the put-back", "  run_step python3 $S/fifostep.py close $CELLS\n  rc=$?\n", "  rc=0\n"),
    ("close after fetch",
     "  run_step python3 $S/fifostep.py close $CELLS\n  rc=$?\n"
     "  [ $rc = 0 ] || echo \"!!! close rc=$rc: a game of the cells may still be running (asked to close, never forced) - see above\"\n"
     "  if [ -n \"$RAN\" ]; then\n    for t in $RAN; do fc=\"$fc $S/cells_$t.json\"; done\n"
     "    run_step python3 $S/fifostep.py fetch $fc $S/traces\n    rc=$?\n",
     "  if [ -n \"$RAN\" ]; then\n    for t in $RAN; do fc=\"$fc $S/cells_$t.json\"; done\n"
     "    run_step python3 $S/fifostep.py fetch $fc $S/traces\n    rc=$?\n"
     "  fi\n  run_step python3 $S/fifostep.py close $CELLS\n  rc=$?\n"
     "  [ $rc = 0 ] || echo \"!!! close rc=$rc: a game of the cells may still be running (asked to close, never forced) - see above\"\n"
     "  if true; then\n"),
    ("a failed close is not a failure",
     "  [ $rc = 0 ] || echo \"!!! close rc=$rc: a game of the cells may still be running (asked to close, never forced) - see above\"\n",
     "  [ $rc = 0 ] || echo \"close rc=$rc\"\n"),
    # ---- the review's finding: the running step stopped before the box is touched ----
    ("the trap does not stop the running step", "    [ \"$STUCK\" = 1 ] || stop_child \"the step is ending\"\n", ""),
    ("the round in the foreground again (the reviewed shape)",
     "  run_step V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GF python3 scripts/benchmarks/v56k_aa_round.py \\\n",
     "  V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GF python3 scripts/benchmarks/v56k_aa_round.py \\\n"),
    ("no session of its own (no setsid)", "  setsid env --default-signal=INT \"$@\" 7>&- 8>&- &\n",
     "  env --default-signal=INT \"$@\" 7>&- 8>&- &\n"),
    ("SIGINT left ignored in the step (no --default-signal)", "  setsid env --default-signal=INT \"$@\" 7>&- 8>&- &\n",
     "  setsid env \"$@\" 7>&- 8>&- &\n"),
    ("SIGTERM first, no SIGINT", "    kill -INT -- -$pg 2> /dev/null\n    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]",
     "    kill -TERM -- -$pg 2> /dev/null\n    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]"),
    ("no second SIGINT", "      kill -INT -- -$pg 2> /dev/null\n      t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT2 ]",
     "      t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT2 ]"),
    ("no SIGTERM", "      kill -TERM -- -$pg 2> /dev/null\n", ""),
    ("a step that outlives SIGTERM is not marked stuck", "      STUCK=1\n      return 1\n", "      return 1\n"),
    ("the box put back beside a stuck step",
     "           \"(python3 $S/fifostep.py close/fetch/unstage, python3 $RESTORE --icd $ICD --want $ICDW --local)\"\n"
     "      [ $rc = 0 ] && rc=1\n      exit $rc\n",
     "           \"(python3 $S/fifostep.py close/fetch/unstage, python3 $RESTORE --icd $ICD --want $ICDW --local)\"\n"
     "      [ $rc = 0 ] && rc=1\n"),
    ("no $! fallback (a signal before CHILD=$! stops nothing)",
     "  if [ -z \"$pg\" ] && [ \"$STARTING\" = 1 ] && [ \"${!:-}\" != \"$PREV_BG\" ]; then pg=$!; CHILD=$pg; fi\n", ""),
    ("no wait for the step to lead its group",
     "  t=0; while kill -0 $pg 2> /dev/null && ! kill -0 -- -$pg 2> /dev/null && [ $t -lt 100 ]; do sleep 0.05; t=$((t+1)); done\n", ""),
    ("run_step returns at the first interrupted wait",
     "  until wait $pid; ! kill -0 $pid 2> /dev/null; do :; done\n", ""),
    ("SIGINT/TERM/HUP not trapped",
     "  trap 'on_signal INT 130' INT\n  trap 'on_signal TERM 143' TERM\n  trap 'on_signal HUP 129' HUP\n", ""),
    ("SIGUSR1 not trapped", "  trap 'on_signal USR1 138' USR1", "  true"),
    ("signals not quiet in the end path's put-back",
     "# ending here leaves CLEANED at 0, so the EXIT trap puts the box back itself\nquiet_signals\n",
     "# ending here leaves CLEANED at 0, so the EXIT trap puts the box back itself\n"),
    ("signals not quiet in the trap's put-back",
     "  local rc=$?\n  exec 1>&7 2>&8\n  quiet_signals\n", "  local rc=$?\n  exec 1>&7 2>&8\n"),
    ("CLEANED set before the put-back (the reviewed order)",
     "quiet_signals\nbox_cleanup > $S/cleanup_after.txt 2>&1\n", "quiet_signals\nCLEANED=1\nbox_cleanup > $S/cleanup_after.txt 2>&1\n"),
    # ---- the widened traps (found by the mutant above surviving, 2026-12-22) ----
    ("SIGQUIT not trapped", "  trap 'on_signal QUIT 131' QUIT", "  true"),
    ("SIGPIPE not trapped", "  trap 'on_signal PIPE 141' PIPE", "  true"),
    ("SIGXCPU not trapped", "  trap 'on_signal XCPU 152' XCPU\n", ""),
    ("SIGXFSZ not trapped", "  trap 'on_signal XFSZ 153' XFSZ\n", ""),
    ("SIGVTALRM not trapped", "  trap 'on_signal VTALRM 154' VTALRM\n", ""),
    ("SIGPROF not trapped", "  trap 'on_signal PROF 155' PROF", "  true"),
    ("QUIT, XCPU, VTALRM and PROF not quiet in the put-back (the old list)",
     ">&7' INT TERM HUP QUIT USR1 USR2 ALRM XCPU VTALRM PROF\n", ">&7' INT TERM HUP USR1 USR2 ALRM\n"),
    ("PIPE and XFSZ keep their stopping traps in the put-back", "  trap '' PIPE XFSZ\n", ""),
    ("PIPE and XFSZ reported in the put-back, not ignored",
     ">&7' INT TERM HUP QUIT USR1 USR2 ALRM XCPU VTALRM PROF\n  trap '' PIPE XFSZ\n",
     ">&7' INT TERM HUP QUIT USR1 USR2 ALRM XCPU VTALRM PROF PIPE XFSZ\n"),
]

src = STEP.read_text()
ok = True
for name, old, new in MUTS:
    if src.count(old) != 1:
        print(f"SETUP {name}: pattern found {src.count(old)} times")
        ok = False
        continue
    with tempfile.TemporaryDirectory(prefix="flow_mut_") as d:
        m = Path(d) / "run_fifostat.sh"
        m.write_text(src.replace(old, new))
        r = subprocess.run(["bash", str(FLOW)], capture_output=True, text=True, timeout=900,
                           env=dict(os.environ, FLOW_SCRIPT=str(m)))
    wrong = [l.strip() for l in r.stdout.splitlines() if "!!! WRONG" in l]
    if r.returncode != 0 and wrong:
        print(f"KILLED {name}: {wrong[0][:140]}")
    elif r.returncode != 0:
        print(f"KILLED? {name}: rc {r.returncode} {r.stdout.strip().splitlines()[-1:]}")
    else:
        print(f"SURVIVED {name}")
        ok = False
r = subprocess.run(["bash", str(FLOW)], capture_output=True, text=True, timeout=900)
print(f"UNMUTATED: rc {r.returncode} {[l for l in r.stdout.splitlines() if l.startswith('FLOW')]}")
ok = ok and r.returncode == 0
print("ALL MUTANTS KILLED" if ok else "SOME MUTANTS SURVIVED (or the unmutated script failed)")
