#!/bin/bash
# run_ringcost.sh - the shadow FIFO's P0 microbench on .124 (clean-room lane, V5 6000, 2026-12-22):
# what writing a cached FIFO mirror and copying it out costs the Athlon XP 2400+ (shadow-fifo.md sec.
# 9.2's P0 row; sec. 3.1, 3.3-3.5). OUR ringcost.exe (vcr-kmd/tools/ringcost.c, built by build.sh; the
# exe ringcost.md5 names, md5-checked, with exe_check.txt's PASS for it) runs once, hidden, under EXECW:
# no Glide, no game, no mode switch, no driver, no card access. One registry value is written: the
# quiesce's AI_DISABLE sets the agent's own HKLM\Software\RetroAgent\AIEngine to 0 (off, its default).
#
# UNARMED. This folder has no READY file and perf_1221/QUEUE.txt has no line for it; README.md says how
# to arm it. It never arms itself.
#
# The run: .124's state read (box_state.py: system32 glide3x + ICD as one of the two known states,
# 094g d2c099dc + ICD 0.1.100 aa5b20e2 or 094i 877684c2 + ICD 0.1.104 c8a1f86d; local_glides.py: no
# game-local glide3x.dll) - anything else is not run; a deployhold (40 min) keeps autodeploy and the
# favourites agent off the box; ONE clean boot (safe-reboot.py - it arms the PXE hold and checks
# activation - then 150 s for XP to settle); rcstep.py clear (an earlier run's files in
# C:\RETRO_AGENT\cr deleted, proven gone), stage (the exe uploaded and read back by md5), run (v56k_bench's
# quiesce, then EXECW 600 of the exe; its JSON lines DOWNLOADed whole into this folder and read: the
# header from .124's CPU, AuthenticAMD family 6 model 8, an end line); the box put back (rcstep.py
# clear: a ringcost still running waited for, then ended - our own CPU benchmark; its files deleted
# and listed gone); box_state.py and local_glides.py read the box again (the same state as found);
# the hold released. Then, host only: rcstep.py read (summary.txt) and costs (costs.json - the file
# shadowsim.py --costs takes - and the variants costs_<...>.json). About 7 min: the reboot 2-3, the
# settle 2.5, the bench under a minute.
#
# Every step that talks to the box runs in its OWN session (run_step: setsid, SIGINT at its default),
# so a signal to this script or its process group never reaches one. All 12 of INT TERM HUP QUIT USR1
# USR2 ALRM PIPE XCPU XFSZ VTALRM PROF are trapped (retro-3dfx FINDINGS 2026-12-22 15:45: untrapped,
# bash ignores QUIT, PROF ends it with no EXIT trap, and a signal during the EXIT trap's put-back ends
# bash mid-put-back). When the script ends early, the running step is stopped first - SIGINT (Python
# runs its finally blocks), after RINGCOST_STOP_WAIT s (default 180) a second SIGINT, after
# RINGCOST_STOP_WAIT2 s (60) SIGTERM, after RINGCOST_TERM_WAIT s (20) nothing more: a step STILL running
# then leaves the box untouched and the hold held (it expires by itself), said loudly - and only then
# is the box put back. While it is put back every one of those signals is reported and ignored (PIPE
# and XFSZ silently); the step is marked clean only after its put-back. Run it with stdout to a FILE
# (the queue does).
#
# DRY_RUN=1: no box contact at all. Every box step is printed instead of taken; rcstep.py's selftest
# (every chore against a simulated box, the reader and the costs on synthetic runs), the reader on
# wine_check/'s Windows run of this exe (accepted; REFUSED as .124's numbers), costs from it into
# shadowsim.py on a generated trace (costs made with no --expect-cpu are NOT a measurement: rcstep.py
# says NOT MEASURED and shadowsim.py PROVISIONAL, with why) - each under guard.py, which stops any
# socket, child process or exec. DRY_STATE=0100|0104 picks the box state to plan for, DRY_OUT the scratch folder (default: a
# new temp dir; nothing is written into this folder).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted step's redirection
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/ringcost
SIM=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/shadowsim
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
GUARD=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094j_copyplan/checks/guard.py
HOST=192.168.1.124
CPU=AuthenticAMD:6:8          # .124's Athlon XP 2400+ (docs/fleet-inventory.md: family 6 model 8)
SETTLE=${RINGCOST_SETTLE:-150}
HOLD_MIN=40
DRY=${DRY_RUN:-0}
export PYTHONDONTWRITEBYTECODE=1

# ---- the exe: the one ringcost.md5 names, whole, and exe_check.py's PASS for it ----
read -r EXEMD5 EXENAME < $S/ringcost.md5 || { echo "!!! $S/ringcost.md5 cannot be read - not run"; exit 1; }
EXE=$S/$EXENAME
[ -f $EXE ] || { echo "!!! $EXE is missing (not committed: bash $S/build.sh rebuilds the same bytes) - not run"; exit 1; }
[ "$(md5sum < $EXE | cut -c1-32)" = "$EXEMD5" ] || { echo "!!! $EXE is not $EXEMD5 - not run"; exit 1; }
grep -q "^$EXENAME: .*; PASS$" $S/exe_check.txt || { echo "!!! $S/exe_check.txt has no PASS for $EXENAME - not run"; exit 1; }
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
STOP_WAIT=${RINGCOST_STOP_WAIT:-180}
STOP_WAIT2=${RINGCOST_STOP_WAIT2:-60}
TERM_WAIT=${RINGCOST_TERM_WAIT:-20}
echo "start $(date +%H:%M:%S): $EXENAME ($EXEMD5)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"

if [ "$DRY" = 1 ]; then
  DRYDIR=${DRY_OUT:-$(mktemp -d)}
  mkdir -p "$DRYDIR" || exit 1
else
  # an earlier run's results must not pass for this one's: moved aside, never overwritten
  OLD=""
  for f in box_state_before.txt box_state_before_not0100.txt local_glides_before.txt reboot.txt settle.txt \
           clear_before.txt stage.txt run.txt run_stdout.txt ringcost.jsonl ringcost_partial.jsonl \
           cleanup_after.txt local_glides_after.txt box_state_after.txt summary.txt costs.json \
           costs_warm_hook.json costs_warm_block.json costs_polluted.json costs_cold.json costs_movq.json \
           leftover prev_box; do
    [ -e $S/$f ] && OLD="$OLD $f"
  done
  if [ -n "$OLD" ]; then
    P=prev_$(date +%m%d_%H%M%S)   # a name inside $S: the mv below runs from $S (S is relative to the repo top)
    mkdir -p $S/$P && (cd $S && mv $OLD $P/) && echo "an earlier run's results moved to $S/$P/:$OLD" \
      || { echo "!!! an earlier run's results could not be moved aside - not run"; exit 1; }
  fi
fi

# ---- the box as found: one of the two known states ----
if [ "$DRY" = 1 ]; then
  STATE=${DRY_STATE:-0100}
  echo "DRY (not run): python3 $TG/box_state.py [--glide 877684c2 --icd c8a1f86d] > $S/box_state_before.txt"
  echo "DRY: planning for box state $STATE; scratch $DRYDIR"
elif python3 $TG/box_state.py > $S/box_state_before.txt 2>&1; then
  STATE=0100
else
  mv $S/box_state_before.txt $S/box_state_before_not0100.txt
  if python3 $TG/box_state.py --glide 877684c2 --icd c8a1f86d > $S/box_state_before.txt 2>&1; then
    STATE=0104
  else
    cat $S/box_state_before_not0100.txt $S/box_state_before.txt
    echo "!!! .124 is neither 094g d2c099dc + ICD 0.1.100 aa5b20e2 nor 094i 877684c2 + ICD 0.1.104 c8a1f86d - not run"
    exit 1
  fi
fi
case $STATE in
  0100) ICDW=aa5b20e2; SYSG=d2c099dc;;
  0104) ICDW=c8a1f86d; SYSG=877684c2;;
  *) echo "!!! DRY_STATE must be 0100 or 0104"; exit 1;;
esac
echo "box state $STATE: system32 glide3x $SYSG, ICD $ICDW - this step writes neither, and reads both again at its end"

# ---- every box step in its own session; the running one stopped before the box is put back ----
CHILD=""      # the step running now: its pid = its process group = its session (setsid in a child)
STUCK=0       # 1 once a step outlived SIGINT, SIGINT and SIGTERM: the box is then not touched beside it
STARTING=0    # 1 from just before a step is started until CHILD names it
PREV_BG=""    # $! before that start: a trap that lands between the start and CHILD=$! finds the new
              # step in $! (bash runs a trap between two commands, and has set $! by then)
run_step() {  # run_step <command...>: waited for to its own end, whatever signal comes
  PREV_BG=${!:-}
  STARTING=1
  setsid env --default-signal=INT "$@" 7>&- 8>&- &
  CHILD=$!
  STARTING=0
  local pid=$CHILD
  # a trapped signal ends `wait` early (status > 128) with the step still running: wait again
  until wait $pid; ! kill -0 $pid 2> /dev/null; do :; done
  wait $pid                         # the step's own status, also when a signal ended the last wait
  local rc=$?
  CHILD=""
  return $rc
}
stop_child() {   # stop_child <why>: the running step asked to end the way it ends cleanly, waited for
  local pg=$CHILD t
  if [ -z "$pg" ] && [ "$STARTING" = 1 ] && [ "${!:-}" != "$PREV_BG" ]; then pg=$!; CHILD=$pg; fi
  [ -n "$pg" ] || return 0
  # a step started a moment ago may not lead its own group yet (setsid not reached): wait until it does
  t=0; while kill -0 $pg 2> /dev/null && ! kill -0 -- -$pg 2> /dev/null && [ $t -lt 100 ]; do sleep 0.05; t=$((t+1)); done
  if kill -0 -- -$pg 2> /dev/null; then
    echo "!!! $1: SIGINT to the running step (process group $pg) - Python takes it as KeyboardInterrupt and" \
         "runs its finally blocks; waiting up to $STOP_WAIT s"
    kill -INT -- -$pg 2> /dev/null
    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]; do sleep 1; t=$((t+1)); done
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! still running after $STOP_WAIT s - a second SIGINT"
      kill -INT -- -$pg 2> /dev/null
      t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT2 ]; do sleep 1; t=$((t+1)); done
    fi
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! still running $STOP_WAIT2 s later - SIGTERM (no finally blocks: what it was doing on the box is cut off)"
      kill -TERM -- -$pg 2> /dev/null
      t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $TERM_WAIT ]; do sleep 1; t=$((t+1)); done
    fi
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! process group $pg is STILL running $TERM_WAIT s after SIGTERM - it may still be driving the box"
      STUCK=1
      return 1
    fi
  fi
  kill -0 $pg 2> /dev/null || wait $pg 2> /dev/null
  CHILD=""
}
quiet_signals() {   # from here on a signal only says it came - PIPE and XFSZ not even that: a message
                    # about either could raise it again (the log's reader gone, a file-size limit)
  trap 'echo "!!! a signal came while the box is being put back - ignored (SIGKILL would stop this, and leave the box as it is)" >&7' INT TERM HUP QUIT USR1 USR2 ALRM XCPU VTALRM PROF
  trap '' PIPE XFSZ
}
on_signal() {   # on_signal <SIG> <exit status>: say it, then exit - the EXIT trap stops the step first
  exec 1>&7 2>&8   # a signal lands inside run_step, under the step's redirection
  quiet_signals
  echo "!!! SIG$1 at $(date +%H:%M:%S) - stopping the step"
  exit $2
}
# What puts the box back, from the end path and from the EXIT trap on any earlier exit (a refused
# reboot, a failed stage or run, a signal): rcstep.py clear waits for the agent (a put-back may come
# while the box reboots), waits for a ringcost still running (an interrupted EXECW goes on without its
# caller) and then ends it, saves a .jsonl not yet fetched, deletes this step's files and lists them
# gone. Nothing else on the box was changed but the agent's AIEngine switch, which the quiesce set to
# 0 (off, its default): no driver, no Glide, no game.
box_cleanup() {
  run_step python3 $S/rcstep.py clear --save $S/leftover --wait-agent 300
  local rc=$?
  [ $rc = 0 ] || echo "!!! clear rc=$rc: a file of this step or a ringcost process may be LEFT on .124 - see above"
}
CLEANED=0     # 1 once the end path has put the box back: the EXIT trap then only releases the hold
RELEASED=0
on_exit() {
  local rc=$?
  exec 1>&7 2>&8
  quiet_signals
  if [ "$CLEANED" != 1 ]; then
    echo "== the step is ending before its end path (exit $rc) at $(date +%H:%M:%S)"
    [ "$STUCK" = 1 ] || stop_child "the step is ending"
    if [ "$STUCK" = 1 ]; then
      echo "!!! a step is STILL running (process group $CHILD): NOTHING was cleared and the deployhold is NOT" \
           "released (it expires by itself) - stop that process, then put the box back by hand" \
           "(python3 $S/rcstep.py clear --save $S/leftover)"
      [ $rc = 0 ] && rc=1
      exit $rc
    fi
    echo "== putting the box back"
    box_cleanup > $S/cleanup_after.txt 2>&1
    cat $S/cleanup_after.txt
    run_step python3 $LG > $S/local_glides_after.txt 2>&1
    cat $S/local_glides_after.txt
    run_step python3 $TG/box_state.py --glide $SYSG --icd $ICDW > $S/box_state_after.txt 2>&1
    cat $S/box_state_after.txt
    echo "!!! the step did NOT finish: read cleanup_after.txt, local_glides_after.txt and box_state_after.txt"
    [ $rc = 0 ] && rc=1
  fi
  [ "$RELEASED" = 1 ] || run_step python3 scripts/fleet/deployhold.py release $HOST || echo "!!! deployhold release rc=$?"
  exit $rc
}

# ---- the run ----
FAILED=""
if [ "$DRY" = 1 ]; then
  DRYBAD=0
  echo "DRY (not run): python3 $LG > $S/local_glides_before.txt  (a game-local glide3x.dll = not run)"
  echo "DRY (not run): python3 scripts/fleet/deployhold.py hold $HOST $HOLD_MIN ...  + traps: INT/TERM/HUP/QUIT/USR1/USR2/ALRM/PIPE/XCPU/XFSZ/VTALRM/PROF" \
       "end the step; the EXIT trap, until the end path has run, first stops the running step (SIGINT, ${STOP_WAIT} s;" \
       "SIGINT, ${STOP_WAIT2} s; SIGTERM, ${TERM_WAIT} s), then: rcstep.py clear --save $S/leftover --wait-agent 300;" \
       "local_glides.py; box_state.py --glide $SYSG --icd $ICDW; deployhold release"
  echo "DRY (not run): python3 scripts/fleet/safe-reboot.py $HOST > $S/reboot.txt  (refused or not back = not run)"
  echo "DRY (not run): sleep $SETTLE  (XP settles after the agent answers)"
  echo "DRY (not run): python3 $S/rcstep.py clear --save $S/prev_box > $S/clear_before.txt  (exit 1 = not run)"
  echo "DRY (not run): python3 $S/rcstep.py stage $EXE > $S/stage.txt  (exit 1 = not run)"
  echo "DRY (not run): python3 $S/rcstep.py run $EXE --out $S --expect-cpu $CPU > $S/run.txt"
  python3 $GUARD $S/rcstep.py selftest > $DRYDIR/selftest.txt 2>&1
  rc=$?
  grep -E "FAIL|SELFTEST|GUARD" $DRYDIR/selftest.txt
  if [ $rc = 0 ] && grep -q "^SELFTEST: all ok" $DRYDIR/selftest.txt \
     && grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/selftest.txt; then
    echo "DRY: rcstep.py's chores decide every simulated case right; the reader and the costs hold on synthetic runs"
  else
    echo "!!! DRY: rcstep.py selftest rc=$rc"; DRYBAD=1
  fi
  # the reader on this exe's own Windows run (wine_check.sh): accepted, and REFUSED as .124's numbers
  python3 $GUARD $S/rcstep.py read $S/wine_check/wine.jsonl > $DRYDIR/read_wine.txt 2>&1 \
    && grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/read_wine.txt \
    && echo "DRY: wine_check/wine.jsonl (this exe on Windows, the dev host's CPU) reads whole" \
    || { echo "!!! DRY: rcstep.py read wine_check/wine.jsonl failed"; DRYBAD=1; }
  python3 $GUARD $S/rcstep.py read $S/wine_check/wine.jsonl --expect-cpu $CPU > $DRYDIR/read_wine_cpu.txt 2>&1
  [ $? = 1 ] && grep -q "not that machine" $DRYDIR/read_wine_cpu.txt \
    && echo "DRY: ... and is REFUSED as .124's numbers (--expect-cpu $CPU)" \
    || { echo "!!! DRY: the CPU guard did not refuse the Wine run"; DRYBAD=1; }
  grep -q "sources md5 $(grep -o 'sources md5 [0-9a-f]*' $S/exe_check.txt | cut -d' ' -f3)" $S/wine_check/wine.jsonl \
    && echo "DRY: wine_check/wine.jsonl came from the sources exe_check.txt names" \
    || { echo "!!! DRY: wine_check/wine.jsonl is another source's run (bash $S/wine_check.sh)"; DRYBAD=1; }
  # the chain to the simulator: costs from that run into shadowsim on a generated trace
  python3 $GUARD $S/rcstep.py costs $S/wine_check/wine.jsonl --out $DRYDIR/costs.json > $DRYDIR/costs.txt 2>&1 \
    && python3 $GUARD $SIM/gentrace.py demo rtcw $DRYDIR/rtcw.bin > $DRYDIR/gentrace.txt 2>&1 \
    && python3 $GUARD $SIM/shadowsim.py $DRYDIR/rtcw.bin --costs $DRYDIR/costs.json > $DRYDIR/shadowsim.txt 2>&1
  rc=$?
  if [ $rc = 0 ] && grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/shadowsim.txt \
     && grep -q "^NOT MEASURED (rcstep.py costs ran without --expect-cpu" $DRYDIR/costs.txt \
     && grep -q "^GO/NO-GO overall: .*PROVISIONAL: costs UNMEASURED" $DRYDIR/shadowsim.txt \
     && grep -q "^  UNMEASURED: rcstep.py costs ran without --expect-cpu" $DRYDIR/shadowsim.txt; then
    echo "DRY: rcstep.py costs -> shadowsim.py --costs runs; the Wine run's costs (no --expect-cpu) are NOT a" \
         "measurement and shadowsim.py says PROVISIONAL, and why; $(grep -m1 'GO/NO-GO overall' $DRYDIR/shadowsim.txt | cut -c1-160)"
  else
    echo "!!! DRY: the costs -> shadowsim chain rc=$rc"; DRYBAD=1
  fi
  for f in $LG $TG/box_state.py scripts/fleet/deployhold.py scripts/fleet/safe-reboot.py $S/rcstep.py $S/exe_check.py \
           $SIM/shadowsim.py $SIM/gentrace.py scripts/benchmarks/v56k_bench.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  echo "DRY (not run): signals reported and ignored from here; box_cleanup > $S/cleanup_after.txt: rcstep.py clear --save $S/leftover --wait-agent 300"
  echo "DRY (not run): python3 $LG > $S/local_glides_after.txt"
  echo "DRY (not run): python3 $TG/box_state.py --glide $SYSG --icd $ICDW > $S/box_state_after.txt; then CLEANED=1"
  echo "DRY (not run): python3 scripts/fleet/deployhold.py release $HOST"
  echo "DRY (not run): rcstep.py read $S/ringcost.jsonl --expect-cpu $CPU > $S/summary.txt;" \
       "rcstep.py costs ... --out $S/costs.json (warm, no PREFETCHW, mov, slice 896) and costs_{warm_hook,warm_block,cold,polluted,movq}.json"
  echo "DRY RESULT: $([ $DRYBAD = 0 ] && echo 'every step planned, nothing talked to the box' || echo 'PROBLEMS above')"
  echo "done $(date +%H:%M:%S)"
  exit $DRYBAD
fi

python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
# The EXIT trap is set only once the hold is ours: before that, an exit must neither put the box back (another
# job may be on it) nor release a hold - deployhold.py's CLI release removes whatever hold names the box.
# A signal between the two lines leaves our own hold, which expires by itself ($HOLD_MIN min).
python3 scripts/fleet/deployhold.py hold $HOST $HOLD_MIN "shadow FIFO P0 ring-cost microbench (perf_1222/ringcost/run_ringcost.sh)" \
  || { echo "!!! the deployhold was not taken (another job may hold .124: deployhold.py says why above) - not run"; exit 1; }
trap on_exit EXIT
trap 'on_signal INT 130' INT
trap 'on_signal TERM 143' TERM
trap 'on_signal HUP 129' HUP
trap 'on_signal QUIT 131' QUIT     # untrapped, bash ignores a QUIT, and a PROF ends it at once, no EXIT trap
trap 'on_signal USR1 138' USR1     # untrapped, the others would end bash through the EXIT trap with
trap 'on_signal USR2 140' USR2     # no quiet_signals in force until it ran - a second one then ends
trap 'on_signal ALRM 142' ALRM     # bash outright, mid-put-back
trap 'on_signal PIPE 141' PIPE     # the log's reader gone (run by hand through tee, say)
trap 'on_signal XCPU 152' XCPU
trap 'on_signal XFSZ 153' XFSZ
trap 'on_signal VTALRM 154' VTALRM
trap 'on_signal PROF 155' PROF
echo "== clean boot $(date +%H:%M:%S)"
run_step python3 scripts/fleet/safe-reboot.py $HOST > $S/reboot.txt 2>&1 \
  || { tail -8 $S/reboot.txt; echo "!!! safe-reboot refused or the box did not come back - not run"; exit 1; }
echo "rebooted $(date +%H:%M:%S); settling $SETTLE s"
run_step sleep $SETTLE
run_step python3 $S/rcstep.py clear --save $S/prev_box > $S/clear_before.txt 2>&1
rc=$?
cat $S/clear_before.txt
[ $rc = 0 ] || { echo "!!! the box's old files could not be cleared - not run"; exit 1; }
run_step python3 $S/rcstep.py stage $EXE > $S/stage.txt 2>&1
rc=$?
cat $S/stage.txt
[ $rc = 0 ] || { echo "!!! $EXENAME could not be staged - not run"; exit 1; }
echo "== ringcost $(date +%H:%M:%S)"
run_step python3 $S/rcstep.py run $EXE --out $S --expect-cpu $CPU > $S/run.txt 2>&1
rc=$?
cat $S/run.txt
[ $rc = 0 ] || { FAILED="$FAILED run"; echo "!!! ringcost rc=$rc"; }

# the box put back BEFORE the step is marked clean: a signal now is reported and ignored, and an
# ending here leaves CLEANED at 0, so the EXIT trap puts the box back itself
quiet_signals
box_cleanup > $S/cleanup_after.txt 2>&1
cat $S/cleanup_after.txt
grep -q "^!!!" $S/cleanup_after.txt && FAILED="$FAILED cleanup"
run_step python3 $LG > $S/local_glides_after.txt 2>&1 || FAILED="$FAILED local_glides_after"
cat $S/local_glides_after.txt
run_step python3 $TG/box_state.py --glide $SYSG --icd $ICDW > $S/box_state_after.txt 2>&1 || FAILED="$FAILED box_state_after"
cat $S/box_state_after.txt
CLEANED=1
run_step python3 scripts/fleet/deployhold.py release $HOST || echo "!!! deployhold release rc=$?"
RELEASED=1
trap - INT TERM HUP QUIT USR1 USR2 ALRM PIPE XCPU XFSZ VTALRM PROF   # the host only from here: a signal may stop it
echo "== the box is put back $(date +%H:%M:%S); the host only from here"
if [ -f $S/ringcost.jsonl ]; then
  python3 $S/rcstep.py read $S/ringcost.jsonl --expect-cpu $CPU 2>&1 | tee $S/summary.txt
  [ ${PIPESTATUS[0]} = 0 ] || FAILED="$FAILED read"
  V=(":costs.json" "--temp cold:costs_cold.json" "--temp polluted:costs_polluted.json" "--insn movq:costs_movq.json")
  # the PREFETCHW variants only where ringcost ran them (CPUID: 3DNow! or PRFCHW - .124 has 3DNow!)
  grep -Eq '"prefetchw" ?: ?1[,}]' $S/ringcost.jsonl && V+=("--pfw hook:costs_warm_hook.json" "--pfw block:costs_warm_block.json")
  for v in "${V[@]}"; do
    python3 $S/rcstep.py costs $S/ringcost.jsonl --expect-cpu $CPU ${v%%:*} --out $S/${v##*:} || FAILED="$FAILED ${v##*:}"
  done
else
  FAILED="$FAILED no-jsonl"
fi
echo "RESULT: $([ -z "$FAILED" ] && echo "ringcost ran on .124's Athlon XP, the box is put back, costs.json is ready for shadowsim.py --costs" || echo "!!! FAILED:$FAILED")"
echo "done $(date +%H:%M:%S)"
[ -z "$FAILED" ]
