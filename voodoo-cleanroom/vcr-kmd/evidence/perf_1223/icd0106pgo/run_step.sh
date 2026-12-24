#!/bin/bash
# ICD 0.1.106 PGO step on .124 (clean-room lane, 2026-12-23): TRAIN a profile with the instrumented build,
# BUILD the PGO+LTO ICD from it on the host, GATE it against plain 0.1.106. NOT RUN by its author and NOT
# armed (no READY file): the coordinator arms it. Queue line (relative to perf_1221):
#     ../perf_1223/icd0106pgo ../perf_1223/icd0106pgo/run_step.sh
# THE QUESTION: does a PGO + LTO build of the SAME source (retro3dfx-gl 88d45a2, ICD 0.1.106 = 8b5f1da7)
# make the CPU-bound titles - Quake III 16-bit, TSE, Counter-Strike, Quake II, RtCW - faster on .124,
# with identical pictures?
# Arms: T = opengl32_retail_v0.1.106-gen_fe275ffe.dll, the instrumented training build (pgo_build.sh gen:
#           -fprofile-generate=C:/pgo + the dump hook fxpgo.c, fork branch retro3dfx-0106-pgo b71c1e2; tag
#           [voodoo-cleanroom 0.1.106-pgogen]; its fps are NOT results)
#       A = opengl32_retail_v0.1.106-plain_8b5f1da7.dll, plain 0.1.106 (byte-identical to the 0.1.106 gate's B)
#       B = the PGO+LTO build PHASE B makes: PGO_HOTALL=1 pgo_build.sh use <the box's profile> pgo124h, tag
#           [voodoo-cleanroom 0.1.106-pgo124h] (NO '-' inside the suffix: v56k_bench's tag regex reads
#           0.1.106-pgo-124h as "unknown" and every cell that checks the drawing build would refuse it);
#           its path and md5 go into b_arm.txt
# TWO clean cfg 5 boots (4 chips, no AA): the training's first piece safe-reboots, and so does the gate's
# first piece (cs_a1's) - the training force-kills TSE and DOOM 3, and after a forced kill Counter-Strike
# runs 22-32 % slower for the rest of the boot (retro-3dfx FINDINGS 2026-12-22 21:15; the review of
# 2026-12-23). Every other invocation is --no-reboot, and every one runs with --stop-on-cell-failure.
# PHASE T (train), arm T, one piece (one v56k_aa_round invocation) per cell of cells_train.json, the
# 0.1.106 gate's own rows run once each: Quake II 1024x768x32, RtCW 1024x768x16, Quake III 1024x768x32
# and x16, TSE 1024x768x32, DOOM 3 640x480x32, Counter-Strike 1.6 1024x768x32. T is installed the way the
# gate installs an arm: the bench stages it as Quake II's and Quake III's game-local retrogl.dll and as
# the system ICD for RtCW and DOOM 3; before TSE and Counter-Strike games_gone.py + restore_icd.py make it
# the system ICD (read back). First pgobox.py preflight: C:\pgo must be absent (a leftover of ours is
# fetched into pgo_leftover/ and removed; anything else there: not run). After EACH cell pgobox.py snap
# decides from C:\pgo whether that cell's counts ARRIVED (a 'first swap' and a dump line from its game in
# pgo_status.txt, runs up in main#context.gcda and drivers#glide#fxdd.gcda, fxdd's arc sum up); a cell
# whose counts did not arrive stops the step. Then: icdlog_train.log; games_gone.py; pgobox.py fetch
# pgo_124 (every file by DOWNLOAD, never EXEC type, each size-checked, FETCH_MANIFEST.txt); games_gone.py
# + restore_icd.py --local put the ICD found back (system ICD and both game-local copies) - T off the box
# BEFORE C:\pgo goes, so nothing can write a new one after the clean (the review); pgobox.py clean (each
# file DELETEd by name, C:\pgo read back EMPTY, only then the folder, C:\ read back without it);
# box_state.py + local_glides.py read the box (box_state_after_train.txt) - all BEFORE the build.
# profstat.py -> pgo_124_stat.txt, which must read PROF_GCDA (145) .gcda and PROF_FUNCS (5184) function
# records: a .gcda cut short loses records (the review). pgo_124.tar.xz keeps the profile (.gcda files are
# not committed).
# PHASE B (build, host only; the box is idle and back as found): build_b - PGO_HOTALL=1 pgo_build.sh use
# pgo_124 pgo124h (it refuses a profile with a missing unit, a function with no record - a truncated
# .gcda -, a coverage mismatch or corrupted counts), the DLL's md5 and name, its tag, the build record,
# pgo_build.sh --check (every check against 8b5f1da7, the Athlon XP's instruction set too) -> b_arm.txt; then
# checks/icdpick.py says the bench would stage B with its md5 and tag and the downgrade guard lets it. Any
# failure stops the step here.
# PHASE G (gate): the 0.1.106 gate's twelve rounds, cells, pieces and judges (perf_1223/icd0106/run_gate.sh
# and checks/mkcells.py), A B A per title group: cs_a1 cs_b cs_a2 (Counter-Strike), main_a1 main_b main_a2
# (Quake II, RtCW, Quake III 32 and 16), tse_a1 d3_a1 tse_b d3_b tse_a2 d3_a2; page reads around every
# Quake III 32-bit and DOOM 3 piece and the two calibrations; then the eleven frozen-frame shots (Quake III
# 32/16 and RtCW 16 as A B A, the FX_LOD_BIAS=1 control and the I4 pair) and framecmp.py. pgosum.py (a
# copy of g106sum.py with the training, the build and THE ANSWER added) decides, in two lists. PROBLEMS
# (the data not whole or not right: every cell on its arm, the logs and shots there and on their build,
# I7 lines per process, the training's counts, the profile and B's build) make RESULT: INVALID. ANSWER
# NOTES are the answer: B SLOWER beyond A's own spread, B FASTER only CONFIRMED (beyond 5.47x that spread,
# every B run above every A run - checks/kconfirm.py), the Quake II pair rule, no Counter-Strike verdict
# when a round's first timed run is cold, the frames; Counter-Strike's mem_avail_mb is printed beside
# each fps. ALLOW is empty: A (0.1.106) is the newest unsuffixed build the
# box ever holds and the bench's guard never compares a suffixed one (checks/icdpick.py --list).
# THE BOX GOES BACK HOWEVER THE STEP ENDS (the 0.1.106 gate's shape): put_back = games_gone.py,
# restore_icd.py --local (three tries), and - once the instrumented build has been installed -
# pgobox.py rescue (whatever is in C:\pgo fetched into pgo_left/, then removed) and pgobox.py absent;
# box_state.py and local_glides.py. The end path runs it before it marks the step CLEANED, the EXIT trap
# whenever the step ends before that; then the autodeploy hold is released BY NAME. Signals: as the 0.1.106
# gate (every box step in its own session with SIGINT at default; INT/TERM/HUP/USR1/USR2/ALRM stop the
# running step with SIGINT first, then put the box back). Run it with stdout to a FILE.
# About 2 h 32 min: training 7 cells + its reboot ~27 min (instrumented runs slower), the build ~1 min,
# the gate ~122 min with its own reboot (the 0.1.106 gate ran 06:12-08:14, its reboot included), put-back
# + table ~2 min; the hold is set to 300 min and refreshed before every step. Exit 1 when a step did not
# finish, the box was not put back as found, or pgosum.py says RESULT: INVALID; a B that is slower, draws
# a different frame or gets no verdict is the answer, not a failed step. DRY_RUN=1: no box contact at all -
# every piece (training included) planned through v56k_aa_round.py --dry-run and every step's ICD choice
# and downgrade guard (checks/icdpick.py) under checks/guard.py; B built for real by build_b from the
# FIXTURE profile (fixture_profile/host-train.tar.xz, the host's Wine training) in a scratch copy of the
# tree (mkscratch.sh, under build/cand-pgo/dryrun/, deleted at the end), after profstat reads the fixture
# whole (145 .gcda, 5184 function records); the selftests of pgobox.py, games_gone.py and pagereads.py;
# pgosum.py on synthetic sets (checks/mksyn.py: good -> RESULT VALID, exit 0; fourteen planted faults ->
# 8 problem lines and 8 answer notes, RESULT INVALID, exit 1; answers -> 7 answer notes, one CONFIRMED and
# one unconfirmed gain, RESULT VALID, exit 0) and --ring; every box step printed instead of taken. It ends
# with "DRY RUN OK" only when every check passed. DRY_STATE=0100|0104 picks the box state, DRY_OUT the
# output folder (default build/cand-pgo/dryrun/out-<pid>). tests/python/test_icd0106pgo.py runs it with
# python3 replaced by a recorder.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted step's redirection
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo
EV=voodoo-cleanroom/vcr-kmd/evidence
DT=$PWD/$E/opengl32_retail_v0.1.106-gen_fe275ffe.dll
DA=$PWD/$E/opengl32_retail_v0.1.106-plain_8b5f1da7.dll
DB="" DBM=""      # B: PHASE B writes b_arm.txt (dll, md5, tag)
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
D104=$PWD/$EV/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
TS=$PWD/$EV/perf_1219/trilin/trishot.py
XSHOT=$PWD/$EV/perf_1221/icd0105_xstrips/xshot.py
FC=$EV/perf_1220/trilist/framecmp.py
UG=$EV/perf_1220/ubcolor/gate
TG=$EV/perf_1220/trilist/gate
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
GB=$EV/perf_1221/icd0105/gatebox.py
LG=$EV/perf_1221/glide094i/local_glides.py
GUARD=$E/checks/guard.py
PB=$E/pgobox.py
HOST=192.168.1.124
CELL_MIN=40          # v56k_aa_round --cell-timeout, in minutes: a piece's hold covers every cell timing out
HOLDBY="icd0106pgo/run_step.sh pid $$"
HOLDWHY="ICD 0.1.106 PGO step (perf_1223/icd0106pgo/run_step.sh)"
B_NAME=pgo124h       # pgo_build.sh use <profile> pgo124h -> tag [voodoo-cleanroom 0.1.106-pgo124h]
B_TAG=0.1.106-$B_NAME
# a whole profile of 88d45a2 + fxpgo.c (profstat of the fixture, host-train.tar.xz; T fe275ffe is the same
# source): libgcov writes every unit and a record for every function, run or not (pgosum.py: the same two)
PROF_GCDA=145 PROF_FUNCS=5184
# the steps v56k_bench's downgrade guard would refuse: none (checks/icdpick.py --list derives the same)
ALLOW=""
STEPS="cs_a1:A cs_b:B cs_a2:A main_a1:A main_b:B main_a2:A tse_a1:A d3_a1:A tse_b:B d3_b:B tse_a2:A d3_a2:A"
DRY=${DRY_RUN:-0}
DRYROOT=$PWD/voodoo-cleanroom/build/cand-pgo/dryrun
md5is() { [ "$(md5sum < "$1" | cut -c1-8)" = "$2" ] || { echo "!!! $1 is not $2 - not run"; exit 1; }; }
for f in $DT $DA $D100 $D104; do [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }; done
md5is "$DT" fe275ffe
md5is "$DA" 8b5f1da7
md5is "$D100" aa5b20e2
md5is "$D104" c8a1f86d
grep -a -q -F "[voodoo-cleanroom 0.1.106-pgogen]" "$DT" || { echo "!!! $DT does not name 0.1.106-pgogen - not run"; exit 1; }
grep -a -q -F "[voodoo-cleanroom 0.1.106]" "$DA" || { echo "!!! $DA does not name 0.1.106 - not run"; exit 1; }
case $B_NAME in *[!a-z0-9]*|"") echo "!!! B's name $B_NAME must be [a-z0-9] (the bench's tag regex) - not run"; exit 1;; esac
for f in $TS $XSHOT $FC $UG/icdlog.py $TG/box_state.py $RESTORE $GB $LG $GUARD $PB $E/pgosum.py $E/pagereads.py \
         $E/games_gone.py $E/profstat.py $E/pgo_build.sh $E/pgo_cc.sh $E/pgocheck.py $E/mkscratch.sh \
         $E/checks/icdpick.py $E/checks/mksyn.py $E/checks/mkcells.py $E/checks/benchfeat.py \
         $E/fixture_profile/host-train.tar.xz $E/cells_train.json $E/pieces_train.txt \
         scripts/benchmarks/v56k_aa_round.py scripts/benchmarks/v56k_bench.py scripts/fleet/deployhold.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
# pgobox.py snap reads the .gcda files the box writes with gcc 13's gcov-dump; tar + xz keep the profile
for t in i686-w64-mingw32-gcov-dump-win32 tar xz; do
  command -v $t > /dev/null || { echo "!!! $t is missing here - not run"; exit 1; }
done
G0=; [ "$DRY" = 1 ] && G0=$GUARD     # a dry run runs these two checks under checks/guard.py too
python3 $G0 $E/checks/mkcells.py --check $E > /dev/null 2>&1 \
  || { python3 $G0 $E/checks/mkcells.py --check $E; echo "!!! the cells/pieces files are not the plan - not run"; exit 1; }
python3 $G0 $E/checks/benchfeat.py \
  || { echo "!!! scripts/benchmarks/v56k_bench.py is not master's: no 60 s DOOM 3 close or no CD-key guard - not run"; exit 1; }
# the build B needs must be possible BEFORE the box is touched: a missing toolchain must not waste a
# training run (pgo_build.sh ready builds and writes nothing)
bash $E/pgo_build.sh ready > /dev/null 2>&1 \
  || { bash $E/pgo_build.sh ready; echo "!!! pgo_build.sh cannot build B here - not run"; exit 1; }
STOP_WAIT=${GATE_STOP_WAIT:-180}      # tests shorten both waits
RETRY_WAIT=${GATE_RETRY_WAIT:-60}
arm_dll() { case $1 in T) echo $DT;; A) echo $DA;; B) echo $DB;; esac; }
arm_md5() { case $1 in T) echo fe275ffe;; A) echo 8b5f1da7;; B) echo $DBM;; esac; }
LEFT=""
for x in $E/round_* $E/shots $E/icdlog_*.log $E/trishot_*.log $E/pagereads.csv $E/pgosum.txt $E/framecmp.txt \
         $E/alive.txt $E/box_state_*.txt $E/local_glides_*.txt $E/train $E/train_snap_*.txt $E/pgo_124 \
         $E/pgo_124.tar.xz* $E/pgo_leftover $E/pgo_left $E/pgo_*.txt $E/b_arm.txt $E/b_pick.txt \
         $E/builds/$B_NAME.txt $E/opengl32_retail_v0.1.106-${B_NAME}_*.dll $E/pgo_build_b.log; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
if [ -n "$LEFT" ] && [ "$DRY" != 1 ]; then
  echo "!!! evidence of an earlier run of this step is here - move it aside (it is evidence) - not run:$LEFT"
  exit 1
fi
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"

# ---- the box as found: which of the two known states, so which ICD goes back at the end ----
if [ "$DRY" = 1 ]; then
  STATE=${DRY_STATE:-0104}
  DRYDIR=${DRY_OUT:-$DRYROOT/out-$$}
  mkdir -p "$DRYDIR" || exit 1
  DRYDIR=$(cd "$DRYDIR" && pwd)
  export PYTHONDONTWRITEBYTECODE=1
  echo "DRY (not run): python3 $TG/box_state.py [--glide 877684c2 --icd c8a1f86d] > $E/box_state_before.txt"
  echo "DRY (not run): python3 $LG > $E/local_glides_before.txt (no glide3x.dll beside a game)"
  echo "DRY: planning for box state $STATE; output $DRYDIR"
elif python3 $TG/box_state.py > $E/box_state_before.txt 2>&1; then
  STATE=0100
else
  mv $E/box_state_before.txt $E/box_state_before_not0100.txt
  if python3 $TG/box_state.py --glide 877684c2 --icd c8a1f86d > $E/box_state_before.txt 2>&1; then
    STATE=0104
  else
    cat $E/box_state_before_not0100.txt $E/box_state_before.txt
    echo "!!! .124 is neither 094g d2c099dc + ICD 0.1.100 aa5b20e2 nor 094i 877684c2 + ICD 0.1.104 c8a1f86d - not run"
    exit 1
  fi
fi
case $STATE in
  0100) ICD=$D100; ICDW=aa5b20e2; SYSG=d2c099dc; BS="";;
  0104) ICD=$D104; ICDW=c8a1f86d; SYSG=877684c2; BS="--glide 877684c2 --icd c8a1f86d";;
  *) echo "!!! DRY_STATE must be 0100 or 0104"; exit 1;;
esac
echo "box state $STATE: system32 glide3x $SYSG (every arm runs over it; never written here), ICD $ICDW (put back after the training and at the end)"
if [ "$DRY" != 1 ]; then
  python3 $LG > $E/local_glides_before.txt 2>&1 \
    || { cat $E/local_glides_before.txt; echo "!!! a glide3x.dll is already beside a game - not run"; exit 1; }
  cat $E/local_glides_before.txt
fi

# ---- every box step in its own session; the box put back however the step ends ----
CHILD=""      # the step running now: its pid = its process group = its session (setsid in a child)
CLEANED=0     # 1 once the end path has put the box back: the EXIT trap then only releases the hold
PGO_TOUCHED=0 # 1 from the moment the instrumented build may reach the box: put_back then clears C:\pgo too
run_step() {  # run_step [VAR=value...] <command...>: waited for to its own end, whatever signal comes
  setsid env --default-signal=INT "$@" 7>&- 8>&- &
  local pid=$!
  CHILD=$pid
  # a trapped signal ends `wait` early (status > 128) with the step still running: wait again
  until wait $pid; ! kill -0 $pid 2> /dev/null; do :; done
  wait $pid                         # the step's own status, also when a signal ended the last wait
  local rc=$?
  CHILD=""
  return $rc
}
stop_child() {   # stop_child <why>: the running step asked to end the way it ends cleanly, waited for
  local pg=$CHILD t
  [ -n "$pg" ] || return 0
  if kill -0 -- -$pg 2> /dev/null; then
    echo "!!! $1: SIGINT to the running step (process group $pg) - v56k_aa_round, v56k_bench and trishot" \
         "take it as a cancel and run their finally blocks; waiting up to $STOP_WAIT s"
    kill -INT -- -$pg 2> /dev/null
    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]; do sleep 1; t=$((t+1)); done
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! still running after $STOP_WAIT s - a second SIGINT (KeyboardInterrupt: finally blocks still run)"
      kill -INT -- -$pg 2> /dev/null
      t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt 60 ]; do sleep 1; t=$((t+1)); done
    fi
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! still running 60 s later - SIGTERM (no finally blocks: what it was doing on the box is cut off)"
      kill -TERM -- -$pg 2> /dev/null
      t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt 20 ]; do sleep 1; t=$((t+1)); done
      kill -0 -- -$pg 2> /dev/null && echo "!!! process group $pg is STILL running - left as it is; the box is put back beside it"
    fi
  fi
  kill -0 $pg 2> /dev/null || wait $pg 2> /dev/null
  CHILD=""
}
quiet_signals() {   # from here on a signal only says it came
  trap 'echo "!!! a signal came while the box is being put back - ignored (only SIGKILL stops this, and leaves the box as it is)" >&7' INT TERM HUP USR1 USR2 ALRM
}
on_signal() {   # on_signal <SIG> <exit status>: end the running step cleanly, then exit (-> on_exit)
  exec 1>&7 2>&8   # a signal lands inside run_step, under the step's redirection (a round's log)
  quiet_signals
  echo "!!! SIG$1 at $(date +%H:%M:%S) - stopping the step"
  stop_child "SIG$1"
  exit $2
}
put_back() {    # no game holding the ICD, the ICD found back everywhere, no C:\pgo, the box read; 0 = as found
  local bad=0 i g
  python3 $GB hold --by "$HOLDBY" 60 "$HOLDWHY - putting the box back" > /dev/null 2>&1 \
    || echo "!!! the step's hold could not be refreshed for the put-back (it goes on)"
  for i in 1 2 3; do
    run_step python3 $E/games_gone.py --host $HOST; g=$?
    if [ $g = 0 ]; then
      run_step python3 $RESTORE --icd $ICD --want $ICDW --local && break
      echo "!!! restore_icd.py rc=$? (try $i of 3)"
    else
      echo "!!! games_gone.py rc=$g (try $i of 3): $([ $g = 1 ] && echo 'a game that loads the ICD is still running' || echo 'the agent did not answer') - the ICD is not touched while that is so"
    fi
    if [ $i = 3 ]; then
      bad=1
      echo "!!! the ICD the step found ($ICDW) was NOT put back: close the game at the box, then" \
           "python3 $RESTORE --icd $ICD --want $ICDW --local and python3 $TG/box_state.py $BS"
      [ "$PGO_TOUCHED" = 1 ] && echo "!!! a game still running the instrumented build writes C:\\pgo again when it" \
           "closes: then python3 $PB --host $HOST rescue <an empty folder> and python3 $PB --host $HOST absent"
      break
    fi
    sleep $RETRY_WAIT
  done
  if [ "$PGO_TOUCHED" = 1 ]; then   # the instrumented build's profile folder: fetched (best effort) and removed
    run_step python3 $PB --host $HOST rescue $E/pgo_left > $E/pgo_rescue.txt 2>&1 \
      || { echo "!!! pgobox.py rescue could not remove C:\\pgo (rc $?)"; bad=1; }
    sed 's/^/  /' $E/pgo_rescue.txt
    run_step python3 $PB --host $HOST absent > $E/pgo_absent.txt 2>&1 \
      || { echo "!!! C:\\pgo is still on .124, or C:\\ could not be listed (pgobox.py absent rc $?)"; bad=1; }
    sed 's/^/  /' $E/pgo_absent.txt
  fi
  run_step python3 $TG/box_state.py $BS > $E/box_state_after.txt 2>&1 || { echo "!!! .124 is NOT as the step found it"; bad=1; }
  cat $E/box_state_after.txt
  run_step python3 $LG > $E/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; bad=1; }
  cat $E/local_glides_after.txt
  return $bad
}
on_exit() {
  local rc=$?
  exec 1>&7 2>&8
  quiet_signals
  if [ "$CLEANED" != 1 ]; then
    # status 0 here can only be a signal the step does not trap (PIPE, XCPU, VTALRM, ...): bash runs this
    # trap, then ends with that signal itself - the running step is stopped and the box put back all the same
    echo "!!! the step is ending early ($([ $rc = 0 ] && echo 'a signal the step does not trap - bash ends with it after this' || echo "exit $rc")) at $(date +%H:%M:%S) - putting the box back"
    stop_child "the step is ending"
    put_back || echo "!!! the box was NOT put back as found - see above"
    [ $rc = 0 ] && rc=1
  fi
  run_step python3 $GB release --by "$HOLDBY" || echo "!!! the step's hold was not released (rc=$?)"
  exit $rc
}
SCRWORK=""
dry_cleanup() {   # a dry run's scratch tree and synthetic sets: regenerable, and large
  if [ -n "$SCRWORK" ]; then
    case "$SCRWORK" in "$DRYROOT"/b-*) rm -rf -- "$SCRWORK";; esac
  fi
  rm -rf -- "$DRYDIR/syn_good" "$DRYDIR/syn_faults" "$DRYDIR/syn_answers"
}
if [ "$DRY" = 1 ]; then
  trap dry_cleanup EXIT
  echo "DRY (not run): python3 $GB hold --by \"icd0106pgo/run_step.sh pid <pid>\" 300 \"$HOLDWHY\"" \
       "(refreshed before every step - before a piece for its cells x $CELL_MIN min + 30, 300..720; exit 3 = another job's hold is live: not run) + traps: EXIT puts the box" \
       "back unless the end path did (games_gone.py; restore_icd.py --icd $(basename $ICD) --want $ICDW --local;" \
       "once T may be on the box: pgobox.py rescue $E/pgo_left + pgobox.py absent; box_state.py${BS:+ $BS};" \
       "local_glides.py) and releases the hold by name; INT/TERM/HUP/USR1/USR2/ALRM stop the running step with" \
       "SIGINT first (any other signal bash ends on: the EXIT trap does, then bash ends with it)"
else
  python3 $GB hold --by "$HOLDBY" 300 "$HOLDWHY" || { echo "!!! .124 could not be held off autodeploy for the step - not run"; exit 1; }
  trap on_exit EXIT
  trap 'on_signal INT 130' INT
  trap 'on_signal TERM 143' TERM
  trap 'on_signal HUP 129' HUP
  trap 'on_signal USR1 138' USR1     # untrapped, these three would end bash through the EXIT trap
  trap 'on_signal USR2 140' USR2     # without stopping the step first - and, during that trap's
  trap 'on_signal ALRM 142' ALRM     # own put-back, end bash outright (measured, bash 5.3)
fi

ok=1 fail=0
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the step is skipped"; }
refresh() {   # refresh <before what> [minutes]: the step's hold, 300 min (or more) from now; false (and the step stops) if not
  [ "$DRY" = 1 ] && return 0
  local out
  out=$(python3 $GB hold --by "$HOLDBY" ${2:-300} "$HOLDWHY" 2>&1) \
    || { echo "$out"; stop "the step's autodeploy hold could not be refreshed before $1"; return 1; }
}
hold_min() {   # hold_min <cells>: a piece's worst case - every cell to its timeout - plus 30 min, in 300..720
  local m=$(( $1 * CELL_MIN + 30 ))
  [ $m -lt 300 ] && m=300
  [ $m -gt 720 ] && m=720
  echo $m
}
DRYBAD=0
dry_check() {   # dry_check <what> <plan file> <rc> [<want bench runs>]
  local what=$1 plan=$2 rc=$3 want=${4:-} n
  if [ -n "$want" ]; then
    n=$(grep -c "v56k_bench.py --host $HOST " "$plan")
  else
    n=$want
  fi
  if [ "$rc" != 0 ] || [ "$n" != "$want" ] || ! grep -q "GUARD: nothing tried to leave the process (rc 0)" "$plan"; then
    echo "!!! DRY $what: rc $rc${want:+, $n planned bench run(s) of $want}"; DRYBAD=1
    grep "!!!" "$plan" | head -3 | sed 's/^/    /'
  else
    echo "DRY $what: ok${want:+ - $n bench runs = $want cells}, nothing left the process"
  fi
}
allowed() { case "$ALLOW" in *" $1 "*) return 0;; esac; return 1; }
fetch() {   # fetch <local log>: C:\retrogl.log now, never an older copy left from an earlier run
  rm -f "$1"
  run_step python3 $UG/icdlog.py fetch "$1" > /dev/null 2>&1 || echo "!!! icdlog fetch $(basename "$1")"
  [ -f "$1" ] && echo "  $(basename "$1"): $(grep -a -c 'DllMain PROCESS_ATTACH' "$1") process(es)," \
    "$(wc -l < "$1") lines, $(grep -a -c 'lodbias:' "$1") 'lodbias:' line(s)"
}
pagereads() {   # pagereads <round/piece> before|after: XP's hard page-read counter (reported only)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $E/pagereads.py --out $E/pagereads.csv --step $1 --when $2"
    return 0
  fi
  run_step python3 $E/pagereads.py --out $E/pagereads.csv --step $1 --when $2 > $E/pagereads_now.txt 2>&1 \
    || echo "!!! pagereads.py rc=$? ($1 $2) - reported only, the step goes on"
  tail -1 $E/pagereads_now.txt | sed 's/^/  /'
  rm -f $E/pagereads_now.txt
}
calib() {   # calib <label>: what one page-counter read costs (pagereads.py --calib; reported only)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $E/pagereads.py --out $E/pagereads.csv --calib $1"
    return 0
  fi
  refresh "the page-read calibration $1" || return 1
  run_step python3 $E/pagereads.py --out $E/pagereads.csv --calib $1 > $E/pagereads_now.txt 2>&1 \
    || echo "!!! pagereads.py --calib rc=$? - reported only, the step goes on"
  sed 's/^/  /' $E/pagereads_now.txt
  rm -f $E/pagereads_now.txt
}
sysicd() {   # sysicd <arm>: no game holding the ICD, then the arm as the SYSTEM ICD, read back
  local dll; dll=$(arm_dll $1)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $E/games_gone.py --host $HOST; python3 $RESTORE --icd $(basename $dll) --want $(arm_md5 $1)"
    return 0
  fi
  run_step python3 $E/games_gone.py --host $HOST || { echo "!!! games_gone.py rc=$? - the system ICD is not touched"; return 1; }
  run_step python3 $RESTORE --icd $dll --want $(arm_md5 $1)
}
round() {   # round <name> <arm> [--no-reboot]: its pieces in order; returns the first failed piece's status
  local name=$1 arm=$2 rc=0 nr=${3:-} line piece pr cells n hm
  local dll; dll=$(arm_dll $arm)
  local -a pieces
  mapfile -t pieces < $E/pieces_$name.txt
  echo "== round_$name $(date +%H:%M:%S): arm $arm, V56K_CLEANROOM_ICD=$(basename $dll) ($(arm_md5 $arm))${nr:+ $nr}," \
       "${#pieces[@]} piece(s)$([ $arm = T ] && echo ' - INSTRUMENTED: its fps are not results')"
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): icdlog.py clear"
  else
    run_step python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear ($name)"
    mkdir -p $E/round_$name
  fi
  for line in "${pieces[@]}"; do
    read -r piece pr cells <<< "$line"
    n=$(awk -F, '{print NF}' <<< "$cells")
    hm=$(hold_min $n)
    local allow=""; allowed "$name/$piece" && allow=V56K_ALLOW_ICD_DOWNGRADE=1
    [ "$DRY" = 1 ] && echo "$name/$piece" >> $DRYDIR/steps.txt
    refresh "round_$name/$piece" $hm || return 1
    # the training round's TSE and Counter-Strike cells stage no ICD: T goes in as the system ICD first
    if [ $name = train ]; then
      case $piece in
        ttse_warm|tcs_warm)
          sysicd T || { echo "!!! the T ICD could not be installed as the system ICD for $piece"; rc=1; break; } ;;
      esac
    fi
    [ "$pr" = P ] && pagereads "$name/$piece" before
    if [ "$DRY" = 1 ]; then
      env $allow V56K_CLEANROOM_ICD=$dll python3 $GUARD $E/checks/icdpick.py $name/$piece $arm --state $STATE \
        > $DRYDIR/$name.$piece.pick 2>&1
      rc=$?
      dry_check "$name/$piece ICD choice and downgrade guard${allow:+ (with $allow)}" $DRYDIR/$name.$piece.pick $rc
      env $allow V56K_CLEANROOM_ICD=$dll python3 $GUARD scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
        --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_$name.json \
        --only $cells --outdir $DRYDIR/round_$name/$piece --dry-run > $DRYDIR/round_$name.$piece.plan 2>&1
      rc=$?
      local what="round_$name/$piece plan (hold $hm min${nr:+, $nr})"; [ "$pr" = P ] && what="$what, page reads around it"
      dry_check "$what" $DRYDIR/round_$name.$piece.plan $rc $n
      [ $name = train ] && echo "DRY (not run): python3 $PB --host $HOST snap $E/train --cell $cells --cells $E/cells_train.json" \
                                "(its counts must have arrived in C:\\pgo, or the step stops)"
      rc=0
    else
      echo "  piece $piece $(date +%H:%M:%S): $n cell(s), hold $hm min${allow:+, $allow}"
      run_step $allow V56K_CLEANROOM_ICD=$dll python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
        --stop-on-cell-failure --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_$name.json \
        --only $cells --outdir $E/round_$name/$piece > $E/round_$name/$piece.log 2>&1 || { rc=$?; echo "!!! round $name piece $piece rc=$rc"; }
      grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT" $E/round_$name/$piece.log
      if [ $rc = 0 ] && [ $name = train ]; then
        # did this cell's counts arrive in C:\pgo? (its fps above are instrumented, not results)
        run_step python3 $PB --host $HOST snap $E/train --cell $cells --cells $E/cells_train.json \
          > $E/train_snap_$piece.txt 2>&1 || { rc=$?; echo "!!! pgobox.py snap $cells rc=$rc"; }
        sed 's/^/  /' $E/train_snap_$piece.txt
      fi
    fi
    [ "$pr" = P ] && pagereads "$name/$piece" after
    [ $rc = 0 ] || break
    nr=--no-reboot          # a round reboots before its first piece at most (the training's; cs_a1's in PHASE G)
  done
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): icdlog.py fetch $E/icdlog_$name.log"
  else
    fetch $E/icdlog_$name.log
  fi
  return $rc
}
train_done() {   # after the training round: the profile off the box, the ICD found back, C:\pgo gone - before the build
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $E/games_gone.py --host $HOST; python3 $PB --host $HOST fetch $E/pgo_124" \
         "(every file by DOWNLOAD, size-checked, FETCH_MANIFEST.txt); python3 $E/games_gone.py; python3 $RESTORE" \
         "--icd $(basename $ICD) --want $ICDW --local (T off the box first); python3 $PB --host $HOST clean (each" \
         "file DELETEd by name, C:\\pgo read back empty, then the folder, C:\\ read back without it);" \
         "python3 $TG/box_state.py${BS:+ $BS} > $E/box_state_after_train.txt; python3 $LG >" \
         "$E/local_glides_after_train.txt; profstat.py -> pgo_124_stat.txt (must read $PROF_GCDA .gcda and" \
         "$PROF_FUNCS function records); tar cJf pgo_124.tar.xz"
    return 0
  fi
  refresh "fetching the profile" || return 1
  echo "== after the training $(date +%H:%M:%S): the profile off the box, ICD $ICDW put back, C:\\pgo removed"
  run_step python3 $E/games_gone.py --host $HOST || { echo "!!! games_gone.py rc=$? - a game is still running the instrumented build"; return 1; }
  run_step python3 $PB --host $HOST fetch $E/pgo_124 > $E/pgo_fetch.txt 2>&1 \
    || { sed 's/^/  /' $E/pgo_fetch.txt; echo "!!! pgobox.py fetch: the profile did not come off the box whole"; return 1; }
  sed 's/^/  /' $E/pgo_fetch.txt
  # T off the box BEFORE C:\pgo goes: once the ICD found is back, nothing the box loads can write a new C:\pgo
  run_step python3 $E/games_gone.py --host $HOST || { echo "!!! games_gone.py rc=$? - the ICD is not touched"; return 1; }
  run_step python3 $RESTORE --icd $ICD --want $ICDW --local || { echo "!!! restore_icd.py rc=$? after the training"; return 1; }
  run_step python3 $PB --host $HOST clean > $E/pgo_clean.txt 2>&1 \
    || { sed 's/^/  /' $E/pgo_clean.txt; echo "!!! pgobox.py clean: C:\\pgo was not removed"; return 1; }
  sed 's/^/  /' $E/pgo_clean.txt
  run_step python3 $TG/box_state.py $BS > $E/box_state_after_train.txt 2>&1 \
    || { cat $E/box_state_after_train.txt; echo "!!! .124 is not as the step found it after the training"; return 1; }
  cat $E/box_state_after_train.txt
  run_step python3 $LG > $E/local_glides_after_train.txt 2>&1 \
    || { cat $E/local_glides_after_train.txt; echo "!!! a glide3x.dll is beside a game after the training"; return 1; }
  python3 $E/profstat.py $E/pgo_124 > $E/pgo_124_stat.txt 2>&1 || { cat $E/pgo_124_stat.txt; echo "!!! profstat.py cannot read the profile"; return 1; }
  sed 's/^/  /' $E/pgo_124_stat.txt
  grep -q ": $PROF_GCDA \.gcda, runs \[[0-9, ]*\], $PROF_FUNCS function records, " $E/pgo_124_stat.txt \
    || { echo "!!! the profile is not whole: profstat must read $PROF_GCDA .gcda and $PROF_FUNCS function records (a .gcda cut short loses records)"; return 1; }
  tar -cJf $E/pgo_124.tar.xz -C $E --sort=name --owner=0 --group=0 --numeric-owner pgo_124 \
    && md5sum $E/pgo_124.tar.xz | sed "s|$E/||" > $E/pgo_124.tar.xz.md5 \
    || { echo "!!! the profile could not be archived"; return 1; }
  echo "  pgo_124.tar.xz $(stat -c %s $E/pgo_124.tar.xz) bytes (the .gcda files themselves are not committed: .gitignore)"
}
build_b() {   # build_b <pgo_build.sh> <profile dir> <b_arm.txt> <log>: B = PGO_HOTALL=1 pgo_build.sh use <profile> pgo124h,
              # checked - the DLL, its md5 and name, its tag, the build record, pgo_build.sh --check - then b_arm.txt
  local pb=$1 prof=$2 out=$3 log=$4 dll md5 rec chk
  chk=${log%.log}_check.txt
  rm -f "$out"
  echo "  PGO_HOTALL=1 bash $pb use $prof $B_NAME"
  PGO_HOTALL=1 bash "$pb" use "$prof" $B_NAME > "$log" 2>&1 \
    || { tail -4 "$log" | sed 's/^/    /'; echo "!!! pgo_build.sh use failed (log $log)"; return 1; }
  dll=$(sed -n 's/^DLL //p' "$log" | tail -1)
  md5=$(sed -n 's/^MD5 //p' "$log" | tail -1)
  if ! [[ "$md5" =~ ^[0-9a-f]{32}$ ]] || [ ! -f "$dll" ]; then
    echo "!!! pgo_build.sh named no DLL and MD5 (log $log)"; return 1
  fi
  [ "$(md5sum < "$dll" | cut -c1-32)" = "$md5" ] || { echo "!!! $dll is not the md5 the build printed ($md5)"; return 1; }
  [ "$(basename "$dll")" = "opengl32_retail_v0.1.106-${B_NAME}_${md5:0:8}.dll" ] \
    || { echo "!!! $(basename "$dll") is not opengl32_retail_v0.1.106-${B_NAME}_${md5:0:8}.dll"; return 1; }
  grep -a -q -F "[voodoo-cleanroom $B_TAG]" "$dll" || { echo "!!! $dll does not name $B_TAG"; return 1; }
  rec=$(dirname "$pb")/builds/$B_NAME.txt
  { grep -q "^profile verdicts: missing-profile 0, missing-function 0, coverage mismatches 0, corrupted 0$" "$rec" \
      && grep -q "md5 $md5, ALL PASS$" "$rec"; } 2> /dev/null \
    || { echo "!!! the build record $rec does not say the profile was used whole and every check passed"; return 1; }
  bash "$pb" --check "$dll" > "$chk" 2>&1 && grep -q "md5 $md5, ALL PASS$" "$chk" \
    || { tail -3 "$chk" | sed 's/^/    /'; echo "!!! pgo_build.sh --check did not pass $dll"; return 1; }
  printf 'dll %s\nmd5 %s\ntag %s\n' "$dll" "$md5" "$B_TAG" > "$out"
  echo "  B = $(basename "$dll"): md5 ${md5:0:8}, tag $B_TAG, $(grep -c '^PASS' "$chk") pgocheck checks PASS," \
       "the profile used whole ($(grep -o '[0-9]* \.gcda' "$rec" | head -1); 0 missing units, 0 missing functions," \
       "0 mismatched, 0 corrupted)"
}
b_ready() {   # b_ready <b_arm.txt> <out>: the bench would stage B (its md5 and tag) and its guard let it - no box contact
  DB=$(sed -n 's/^dll //p' "$1"); DBM=$(sed -n 's/^md5 //p' "$1" | cut -c1-8)
  ICDPGO_B_ARM=$1 V56K_CLEANROOM_ICD=$DB python3 $GUARD $E/checks/icdpick.py main_b/q2rt B --state $STATE > "$2" 2>&1
}
probe() {   # probe <after what>: does the agent answer, and does the board still bring Glide up?
  local rc=0 last
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $GB alive >> $E/alive.txt (exit 1 = agent gone or board wedged: the step stops)"
    return 0
  fi
  run_step python3 $GB alive > $E/alive_now.txt 2>&1 || rc=$?
  { echo "== after $1 $(date +%H:%M:%S) (exit $rc)"; cat $E/alive_now.txt; } >> $E/alive.txt
  last=$(tail -1 $E/alive_now.txt)
  rm -f $E/alive_now.txt
  echo "  $last"
  case $rc in
    0) ;;
    2) echo "!!! after $1 the board's health could not be determined - going on, as the bench does" ;;
    *) stop "after $1: $last" ;;
  esac
}
shot() {   # shot <label> <arm> <title> <depth> [trishot args...]: one frozen frame, with its own ICD log
  local label=$1 arm=$2 title=$3 depth=$4; shift 4
  [ $ok = 1 ] || return 0
  local dll; dll=$(arm_dll $arm)
  local allow=""; allowed "shot:$label" && allow=V56K_ALLOW_ICD_DOWNGRADE=1
  if [ "$DRY" = 1 ]; then
    echo "shot:$label" >> $DRYDIR/steps.txt
    env $allow V56K_CLEANROOM_ICD=$dll python3 $GUARD $E/checks/icdpick.py shot:$label $arm $title --state $STATE \
      > $DRYDIR/shot_$label.pick 2>&1
    local rc=$?
    dry_check "shot $label ICD choice and downgrade guard${allow:+ (with $allow)}" $DRYDIR/shot_$label.pick $rc
    echo "DRY (not run): icdlog clear; ${allow:+$allow }V56K_CLEANROOM_ICD=$(basename $dll) TRISHOT_DIR=$E/shots" \
         "python3 xshot.py trishot.py $label --title $title --depth $depth $* --lane retrogl --at 300;" \
         "icdlog fetch icdlog_shot_$label.log; gatebox.py alive"
    return 0
  fi
  refresh "shot $label" || return 0
  echo "== shot $label $(date +%H:%M:%S): arm $arm $title ${depth}bpp $*${allow:+ ($allow)}"
  rm -rf "$E/shots/$label"
  run_step python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear (shot $label)"
  run_step $allow V56K_CLEANROOM_ICD=$dll TRISHOT_DIR=$PWD/$E/shots python3 $XSHOT $TS $label --title $title \
    --depth $depth "$@" --lane retrogl --at 300 > $E/trishot_$label.log 2>&1 || echo "!!! trishot $label rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$label.log | head -3
  fetch $E/icdlog_shot_$label.log
  probe "shot $label"
}

[ "$DRY" = 1 ] && : > $DRYDIR/steps.txt
# ---- PHASE T: the instrumented build on the box, one cell a piece; the step's one clean boot ----
echo "== PHASE T $(date +%H:%M:%S): training with arm T ($(basename $DT)), $(wc -l < $E/pieces_train.txt) cell(s)"
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $PB --host $HOST preflight $E/pgo_leftover (C:\\pgo must be absent; a leftover of" \
       "ours is fetched there and removed; anything else in it, or C:\\pgo a file: not run)"
elif refresh "the C:\\pgo preflight"; then
  run_step python3 $PB --host $HOST preflight $E/pgo_leftover > $E/pgo_preflight.txt 2>&1 \
    || stop "C:\\pgo on .124 is not the profile's own or could not be cleared (pgobox.py preflight rc $?): $(tail -1 $E/pgo_preflight.txt)"
  sed 's/^/  /' $E/pgo_preflight.txt
fi
if [ $ok = 1 ]; then
  PGO_TOUCHED=1     # from here the instrumented build may be on the box, and C:\pgo with it
  [ "$DRY" = 1 ] || mkdir -p $E/train
  round train T || stop "the training round did not finish (or a cell's counts did not arrive)"
fi
if [ $ok = 1 ]; then train_done || stop "the profile could not be taken off the box, or the ICD put back, after the training"; fi

# ---- PHASE B: the PGO+LTO build, on the host (the box is idle and back as found) ----
if [ $ok = 1 ]; then
  echo "== PHASE B $(date +%H:%M:%S): building B from the box's profile"
  if [ "$DRY" = 1 ]; then
    SCRWORK=$DRYROOT/b-$$-$(date +%s)
    if bash $E/mkscratch.sh "$SCRWORK" > $DRYDIR/mkscratch.txt 2>&1; then
      SCR=$(sed -n 's/^SCRATCH //p' $DRYDIR/mkscratch.txt)
      PROF=$(sed -n 's/^PROFILE //p' $DRYDIR/mkscratch.txt)
      grep -E "^fixture:" $DRYDIR/mkscratch.txt | sed 's/^/  /'
      # the check train_done makes on the box's profile, on the fixture (profstat needs gcov-dump: no guard)
      python3 $E/profstat.py $PROF > $DRYDIR/fixture_stat.txt 2>&1
      rc=$?
      sed 's/^/  /' $DRYDIR/fixture_stat.txt | tail -1
      if [ $rc = 0 ] && grep -q ": $PROF_GCDA \.gcda, runs \[[0-9, ]*\], $PROF_FUNCS function records, " $DRYDIR/fixture_stat.txt; then
        echo "DRY train_done's whole-profile check on the fixture: ok - $PROF_GCDA .gcda, $PROF_FUNCS function records"
      else
        echo "!!! DRY train_done's whole-profile check on the fixture: rc $rc, not $PROF_GCDA .gcda and $PROF_FUNCS records"; DRYBAD=1
      fi
      echo "DRY: B is built for real, from the FIXTURE profile (the host's Wine training), in the scratch copy $SCRWORK"
      if build_b $SCR/pgo_build.sh $PROF $DRYDIR/b_arm.txt $DRYDIR/pgo_build_b.log; then
        export ICDPGO_B_ARM=$DRYDIR/b_arm.txt
        b_ready $DRYDIR/b_arm.txt $DRYDIR/b_pick.txt
        dry_check "B ($(basename $DB)) as main_b's first stage: md5, tag and the bench's guard" $DRYDIR/b_pick.txt $?
      else
        echo "!!! DRY: build_b failed on the fixture profile"; DRYBAD=1; stop "B could not be built"
      fi
    else
      sed 's/^/  /' $DRYDIR/mkscratch.txt | tail -3
      echo "!!! DRY: mkscratch.sh failed"; DRYBAD=1; stop "no scratch tree for B"
    fi
    echo "DRY (not run): the real step builds B from $E/pgo_124 in place: PGO_HOTALL=1 bash $E/pgo_build.sh use" \
         "$PWD/$E/pgo_124 $B_NAME > $E/pgo_build_b.log -> b_arm.txt -> icdpick.py main_b/q2rt B > $E/b_pick.txt"
  elif refresh "the build of B"; then
    if build_b $E/pgo_build.sh $PWD/$E/pgo_124 $E/b_arm.txt $E/pgo_build_b.log; then
      b_ready $E/b_arm.txt $E/b_pick.txt \
        || { sed 's/^/  /' $E/b_pick.txt | tail -4; stop "the bench would not stage B ($(basename "$DB")) as built"; }
    else
      stop "B could not be built from the box's profile"
    fi
  fi
fi

# ---- PHASE G: the 0.1.106 gate's rounds, A = plain 0.1.106, B = the PGO+LTO build ----
# The gate's first piece (cs_a1's first) safe-reboots: the gate runs in a clean cfg 5 boot of its own, as
# the 0.1.106 gate did - the training force-killed TSE and DOOM 3, and after a forced kill Counter-Strike
# runs 22-32 % slower for the rest of the boot (FINDINGS 2026-12-22 21:15). Every later piece is
# --no-reboot. A round that does not finish (refused, preflight, a failed cell, a frozen or wedged board)
# ends the step - a wedged board must be rebooted before anything else is launched. The box is still put
# back and checked (put_back).
nr=""
for step in $STEPS; do
  [ $ok = 1 ] || break
  name=${step%:*} arm=${step#*:}
  case $name in
    cs_*|tse_*)
      refresh "the system ICD for round $name" || break
      sysicd $arm || { stop "the $arm ICD could not be installed as the system ICD for round $name"; break; } ;;
  esac
  round $name $arm $nr || stop "round $name did not finish"
  nr=--no-reboot
  if [ $name = cs_a2 ] && [ $ok = 1 ]; then calib after_cs; fi
done
if [ $ok = 1 ]; then calib after_d3; fi

if [ $ok = 1 ]; then
  RT="--texmode GL_LINEAR_MIPMAP_NEAREST"
  shot q3a32 A quake3 32
  shot q3b32 B quake3 32
  shot q3a32r A quake3 32
  shot q3a16 A quake3 16
  shot q3b16 B quake3 16
  shot q3a16r A quake3 16
  shot rta16 A rtcw 16 $RT
  shot rtb16 B rtcw 16 $RT
  shot rta16r A rtcw 16 $RT
  shot q3a32L A quake3 32 --env FX_LOD_BIAS=1
  shot q3b32L B quake3 32 --env FX_LOD_BIAS=1
  if [ "$DRY" = 1 ]; then
    python3 $GUARD $XSHOT $TS --help > $DRYDIR/trishot_help.txt 2>&1
    rc=$?
    for o in --title --depth --lane --at --env --texmode quake3 rtcw retrogl; do
      grep -q -- "$o" $DRYDIR/trishot_help.txt || { echo "!!! DRY: trishot.py --help does not know $o"; DRYBAD=1; }
    done
    dry_check "trishot.py (through xshot.py) takes every option the shots pass" $DRYDIR/trishot_help.txt $rc
  fi
  # earlier gates' comparison, for continuity; pgosum.py decides
  PAIRS="q3a32 q3b32  q3a32 q3a32r  q3a16 q3b16  q3a16 q3a16r  rta16 rtb16  rta16 rta16r  q3a32 q3a32L  q3a32L q3b32L"
  if [ "$DRY" = 1 ]; then
    X=$EV/perf_1221/icd0105_xstrips/shots
    python3 $GUARD $FC $X q3o32 q3x32  q3o32 q3o32b > $DRYDIR/framecmp.txt 2>&1
    rc=$?
    sed 's/^/  /' $DRYDIR/framecmp.txt | head -2
    dry_check "framecmp.py on the xstrips gate's real frames" $DRYDIR/framecmp.txt $rc
    echo "DRY (not run): python3 $FC $E/shots $PAIRS > $E/framecmp.txt"
  elif [ $ok = 1 ]; then
    python3 $FC $E/shots $PAIRS > $E/framecmp.txt 2>&1 || echo "!!! framecmp rc=$?"
    cat $E/framecmp.txt
  fi
fi

# ---- the box as found, then the table ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): put_back - gatebox.py hold (60 min); python3 $E/games_gone.py --host $HOST (wait, WM_CLOSE," \
       "never forced); python3 $RESTORE --icd $(basename $ICD) --want $ICDW --local (up to 3 tries);" \
       "python3 $PB --host $HOST rescue $E/pgo_left; python3 $PB --host $HOST absent;" \
       "python3 $TG/box_state.py${BS:+ $BS} > $E/box_state_after.txt; python3 $LG > $E/local_glides_after.txt;" \
       "then CLEANED=1"
  if [ -n "$LEFT" ]; then
    echo "!!! DRY: evidence of an earlier run is in the folder - the real run would refuse:$LEFT"; DRYBAD=1
  else
    echo "DRY: no evidence of an earlier run in the folder"
  fi
  [ $ok = 1 ] || { echo "!!! DRY: the plan stopped early (above)"; DRYBAD=1; }
  python3 $GUARD $E/checks/icdpick.py --list --state $STATE > $DRYDIR/icdpick_list.txt 2>&1
  rc=$?
  if [ $rc = 0 ] && diff <(awk '{print $1}' $DRYDIR/icdpick_list.txt | grep -v '^GUARD:') $DRYDIR/steps.txt > /dev/null \
     && [ "$(grep NEEDS $DRYDIR/icdpick_list.txt | awk '{print $1}' | tr '\n' ' ')" = "${ALLOW# }" ]; then
    echo "DRY: the step's $(wc -l < $DRYDIR/steps.txt) steps are icdpick.py's plan in its order, and ALLOW is" \
         "exactly the steps the bench's guard would refuse: ${ALLOW:-none}"
  else
    echo "!!! DRY: the step's steps or ALLOW differ from icdpick.py --list (rc $rc)"; DRYBAD=1
    diff <(awk '{print $1}' $DRYDIR/icdpick_list.txt | grep -v '^GUARD:') $DRYDIR/steps.txt | head -5
  fi
  python3 $GUARD $PB --selftest > $DRYDIR/pgobox_selftest.txt 2>&1
  rc=$?
  grep -E "^SELFTEST" $DRYDIR/pgobox_selftest.txt | sed 's/^/  /'
  grep -q "^SELFTEST ok" $DRYDIR/pgobox_selftest.txt || rc=1
  dry_check "pgobox.py --selftest (preflight, snap's counted/not-counted decisions, fetch, clean, rescue, absent; simulated box)" \
    $DRYDIR/pgobox_selftest.txt $rc
  python3 $GUARD $E/games_gone.py --selftest > $DRYDIR/games_gone_selftest.txt 2>&1
  rc=$?
  grep -E "^SELFTEST" $DRYDIR/games_gone_selftest.txt | sed 's/^/  /'
  grep -q "^SELFTEST ok" $DRYDIR/games_gone_selftest.txt || rc=1
  dry_check "games_gone.py --selftest (every wait/close decision, simulated box)" $DRYDIR/games_gone_selftest.txt $rc
  python3 $GUARD $E/pagereads.py --selftest > $DRYDIR/pagereads_selftest.txt 2>&1
  rc=$?
  grep -E "^SELFTEST" $DRYDIR/pagereads_selftest.txt | sed 's/^/  /'
  grep -q "^SELFTEST ok" $DRYDIR/pagereads_selftest.txt || rc=1
  dry_check "pagereads.py --selftest (the parser, the rows, the calibration order, the fallback)" $DRYDIR/pagereads_selftest.txt $rc
  python3 $GUARD $E/checks/mksyn.py $DRYDIR/syn_good good > $DRYDIR/mksyn_good.txt 2>&1 \
    && python3 $GUARD $E/pgosum.py $DRYDIR/syn_good --glide d2c099dc > $DRYDIR/pgosum_good.txt 2>&1
  rc=$?
  grep -E "^  (t[a-z0-9_]+_warm |cs |d3 |tse |q2_32|q3_|rt16|B:|builds/|Quake|RtCW|CONTROL|\* |  [A-Z])|^PROBLEMS|^RESULT" \
    $DRYDIR/pgosum_good.txt | cut -c1-200
  grep -q "^RESULT: VALID" $DRYDIR/pgosum_good.txt && ! grep -q "^  >>> " $DRYDIR/pgosum_good.txt || rc=1
  dry_check "pgosum.py on a synthetic good set (RESULT: VALID, no answer note, exit 0 wanted)" $DRYDIR/pgosum_good.txt $rc
  # the counts the planted sets must give: mksyn.py's own constants
  wantp=$(sed -n 's/^EXPECTED_FAULT_LINES = \([0-9]*\).*/\1/p' $E/checks/mksyn.py)
  wantn=$(sed -n 's/^EXPECTED_FAULT_NOTES = \([0-9]*\).*/\1/p' $E/checks/mksyn.py)
  wanta=$(sed -n 's/^EXPECTED_ANSWER_NOTES = \([0-9]*\).*/\1/p' $E/checks/mksyn.py)
  python3 $GUARD $E/checks/mksyn.py $DRYDIR/syn_faults faults > $DRYDIR/mksyn_faults.txt 2>&1 \
    && python3 $GUARD $E/pgosum.py $DRYDIR/syn_faults --glide d2c099dc > $DRYDIR/pgosum_faults.txt 2>&1
  rc=$?
  grep "^  !!! \|^  >>> " $DRYDIR/pgosum_faults.txt | cut -c1-200
  n=$(grep -c "^  !!! " $DRYDIR/pgosum_faults.txt) m=$(grep -c "^  >>> " $DRYDIR/pgosum_faults.txt)
  if [ $rc = 1 ] && [ -n "$wantp" ] && [ "$n" = "$wantp" ] && [ "$m" = "$wantn" ] \
     && grep -q "^RESULT: INVALID" $DRYDIR/pgosum_faults.txt \
     && grep -q "GUARD: nothing tried to leave the process (rc 1)" $DRYDIR/pgosum_faults.txt; then
    echo "DRY: pgosum.py reports all fourteen planted faults ($n problem lines, $m answer notes), RESULT: INVALID, exit 1"
  else
    echo "!!! DRY: pgosum.py on the planted faults: rc $rc, $n problem line(s) of ${wantp:-?}, $m answer note(s) of ${wantn:-?}"; DRYBAD=1
  fi
  python3 $GUARD $E/checks/mksyn.py $DRYDIR/syn_answers answers > $DRYDIR/mksyn_answers.txt 2>&1 \
    && python3 $GUARD $E/pgosum.py $DRYDIR/syn_answers --glide d2c099dc > $DRYDIR/pgosum_answers.txt 2>&1
  rc=$?
  grep -E "^  (\*| ) (Quake III 1024x768x32|Serious Sam)|^RESULT" $DRYDIR/pgosum_answers.txt | cut -c1-200
  n=$(grep -c "^  !!! " $DRYDIR/pgosum_answers.txt) m=$(grep -c "^  >>> " $DRYDIR/pgosum_answers.txt)
  if [ $rc = 0 ] && [ "$n" = 0 ] && [ -n "$wanta" ] && [ "$m" = "$wanta" ] && grep -q "^RESULT: VALID" $DRYDIR/pgosum_answers.txt \
     && grep -q "Quake III 1024x768x32 .*B FASTER, confirmed" $DRYDIR/pgosum_answers.txt \
     && grep -q "Serious Sam TSE .*faster, NOT confirmed" $DRYDIR/pgosum_answers.txt \
     && grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/pgosum_answers.txt; then
    echo "DRY: pgosum.py on the answers set: $m answer notes, no problem, one CONFIRMED and one unconfirmed gain, RESULT: VALID, exit 0"
  else
    echo "!!! DRY: pgosum.py on the answers set: rc $rc, $n problem line(s) of 0, $m answer note(s) of ${wanta:-?}"; DRYBAD=1
  fi
  python3 $GUARD $E/pgosum.py --ring $EV/perf_1222/icd0105_d3redo/round_doom3_105b/ring_cfg5.txt \
    > $DRYDIR/pgosum_ring.txt 2>&1
  rc=$?
  tail -2 $DRYDIR/pgosum_ring.txt | head -1 | cut -c1-160 | sed 's/^/  /'
  grep -q "released +9.94 s" $DRYDIR/pgosum_ring.txt || rc=1
  dry_check "pgosum.py --ring on the d3redo ring (FINDINGS 23:40: the last clean close released 9.94 s after)" \
    $DRYDIR/pgosum_ring.txt $rc
  for f in $UG/icdlog.py $TG/box_state.py $RESTORE $GB $LG scripts/fleet/deployhold.py $FC $TS $XSHOT $PB \
           $E/profstat.py $E/pgocheck.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  bash -n $E/pgo_build.sh && bash -n $E/mkscratch.sh || { echo "!!! DRY: a build script does not parse"; DRYBAD=1; }
  echo "DRY (not run): python3 $E/pgosum.py $E --glide $SYSG > $E/pgosum.txt"
  echo "DRY (not run): the EXIT trap - python3 $GB release --by \"icd0106pgo/run_step.sh pid <pid>\""
  echo "DRY RESULT: $([ $DRYBAD = 0 ] && echo 'every step planned, B built from the fixture, nothing talked to the box' || echo 'PROBLEMS above')"
  echo "done $(date +%H:%M:%S)"
  [ $DRYBAD = 0 ] && echo "DRY RUN OK"
  exit $DRYBAD
fi
# the box as found BEFORE the step is marked clean: a signal now is reported and ignored, and an
# ending here leaves CLEANED at 0, so the EXIT trap puts the box back itself
quiet_signals
put_back || fail=1
CLEANED=1
python3 $E/pgosum.py $E --glide $SYSG > $E/pgosum.txt 2>&1 \
  || { echo "!!! pgosum: RESULT INVALID - a cell, a log, a shot, the training or the build is missing or wrong (the answer does not stand)"; fail=1; }
cat $E/pgosum.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
