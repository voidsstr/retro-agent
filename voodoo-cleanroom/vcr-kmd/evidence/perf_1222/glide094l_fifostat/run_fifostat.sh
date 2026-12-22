#!/bin/bash
# The FIFOSTAT measurement step on .124 (clean-room lane, 2026-12-22). NOT RUN by its author and NOT
# ARMED: there is no READY file. The coordinator reviews it, places it in the queue and makes it READY.
#
# The build: OUR h5 Glide's measurement build glide3x_h5_094l_fifostat_c_448c4535.dll (fork
# voidsstr/retro3dfx-glide, branch retro3dfx-094l-fifostat a23e3d1 = 094i 2b5366c + FIFOSTAT 914cb72
# + the review's two trace fixes; the C triangle-setup build, as 094i's 877684c2 - the DLL is in this
# folder, not committed). With
# FX_GLIDE_FIFOSTAT=<file> it records every FIFO write session (start and end TSC, bytes), MakeRoom's
# waits, the FIFO wraps and the sync points (grFinish, grSstStatus, LFB, swaps) for a window of frames
# (FX_GLIDE_FIFOSTAT_FRAMES=<first>,<count>, frames counted at grBufferSwap) and per-frame totals for
# every frame; it writes the file when the window ends - and at grSstWinClose or DLL detach only if
# the window's copy was never written whole (a rewrite cut short would lose it). Unset, it
# adds one test of a flag per session (README.md: how that was checked). fifosim.py then replays each
# trace: today's write-combined path as a self-check (it must reproduce the measured stall), and
# design (b), a cached shadow FIFO trickled into the real one.
#
# The run: ONE clean cfg 5 boot (4 chips, no AA), five rounds, each a warm-up, the traced cell and an
# untraced cell (the untraced one against the traced one is the trace's own cost):
#   round_rt   RtCW 1024x768x16       rtcw:allours                     window 150+100  (the demo's 421
#              frames start at frame 75-98 of the ICD's count in perf_1221/rtmodes; the ICD swaps
#              once per Glide swap, so 150-249 is inside the demo - inferred, not measured here)
#   round_tse  TSE 1024x768x32        serioussam2:opengl-speed+ours    window 2000+100 --no-reboot
#   round_q3   Quake III 1024x768x16  quake3:allours, compressed off   window 500+100  --no-reboot
#   round_ut   UT 436 1024x768x16     ut99:glide+ours                  window 1000+100 --no-reboot
#              + FX_G2ON3_GLIDE3=<the staged file> (g2on3 never loads a game-local Glide by itself:
#                perf_1221/ue1prof2) and FX_G2ON3_LOG, read back to prove which Glide g2on3 loaded
#   round_d3   DOOM 3 640x480x32      doom3:allours                    window 500+12   --no-reboot
# Every traced cell: FX_GLIDE_FIFOSTAT=C:\RETRO_AGENT\cr\fifostat_<cell>.bin, FX_GLIDE_FIFOSTAT_MAX=
# 1048576 records (16 MB; .124 has 255 MB), FX_GLIDE_FIFOSTAT_EVCAP=8192 - all through v56k_bench's
# --env, which reaches only the game's launch batch (fifostep.py bat shows the `set` lines).
# A round runs ONE Glide: v56k_bench takes it from V56K_CLEANROOM_GLIDE (this DLL) and the ICD from
# V56K_CLEANROOM_ICD (the box's own, as box_state.py finds it). A failed round stops the rounds after
# it (its failed cell may have left the board wedged); what was traced is still fetched.
#
# Before: the box is one of the two known states (box_state.py: 094g d2c099dc + ICD 0.1.100 aa5b20e2,
# or 094i 877684c2 + ICD 0.1.104 c8a1f86d after deploy0104) with no game-local Glide (local_glides.py);
# the deployhold is taken; the box's old copies of this step's files and any fifostat.err are deleted
# and listed gone (fifostep.py clear) - a trace an earlier run left must not pass for this one's.
# After, and from the EXIT trap on any earlier exit: a game of the cells still running waited for,
# then asked to close with WM_CLOSE and never forced (fifostep.py close - a round stopped mid-cell
# leaves its game up holding the board, and a game whose window never ended writes its trace only as
# it closes); the traces, g2on3 logs
# and any fifostat.err fetched, each deleted from the box only when its copy is whole (fifostep.py
# fetch); a 448c4535 left beside a game deleted (fifostep.py unstage); the ICD put back
# (restore_icd.py --local); local_glides.py and box_state.py read the box; the hold released.
# THE RUNNING STEP IS STOPPED BEFORE ANY OF THAT (rewritten after the review, 2026-12-22; the reviewed
# file is checks/run_fifostat.pre-review.txt, whose EXIT trap fetched, restored and released the hold
# while the round it had interrupted kept driving the box). Every step that talks to the box runs in
# its OWN session (run_step: setsid) with SIGINT at its default, so a signal to this script or to its
# process group never reaches one. When the script ends early - a failed step, or SIGINT, TERM, HUP,
# QUIT, USR1, USR2, ALRM, PIPE, XCPU, XFSZ, VTALRM or PROF (all trapped: untrapped, bash ignores QUIT,
# PROF ends it outright, and the rest end it through the EXIT trap, where a second one ends it outright,
# mid-put-back - bash 5.3, measured) - the running step is asked
# to end the way it ends cleanly: SIGINT, which v56k_aa_round and v56k_bench take as an asyncio cancel
# (v56k_aa_round's finally checks the agent, disarms and saves the ring); after FIFOSTAT_STOP_WAIT s
# (default 180) a second SIGINT, after FIFOSTAT_STOP_WAIT2 s (60) SIGTERM, after FIFOSTAT_TERM_WAIT s
# (20) nothing more: a step STILL running then leaves the box untouched and the deployhold held (it
# expires by itself), said loudly. Only then is the box put back. While it is put back (from the end
# path or from the trap) each of those signals is reported and ignored - PIPE and XFSZ silently, as a
# message could raise either again. What still ends the put-back: SIGKILL, and a fault signal (ILL,
# TRAP, ABRT, FPE, BUS, SEGV, SYS - not trapped: a trapped fault in bash itself would fault forever)
# sent by hand. One during the end path's put-back makes bash run the EXIT trap, which puts the box
# back from the start (the step is marked clean only after its put-back); one during the EXIT trap's
# put-back ends bash outright (bash never re-enters a running EXIT trap) [not tested: a fault signal
# would leave a crash report]. Run it with stdout to
# a FILE (the queue does): if the log's reader goes away the step stops as at SIGTERM, and what it
# prints from then on is lost. checks/flow_test.sh runs this file with python3 replaced by a stub, a
# round that outlives the signal, a dead log reader and a put-back cut short (an unbound variable
# under set -u, in a test-only copy) included.
# Then, on the host only: fifostep.py check (each header names the fifostat build, the
# title's exe, the cell's window and mode, 4 chips), loads (every cell ran the staged 448c4535; UT
# through g2on3) and sim (fifosim.py on every trace, without --fit: README.md has the --fit command).
# About 1 h on the box. DRY_RUN=1: no box contact at all - the rounds' plans through
# v56k_aa_round.py --dry-run under the guard (which stops any socket, child process or exec), each
# traced cell's launch batch, and fifostep.py's selftest (every box chore against a simulated box,
# check/loads/sim on synthetic traces); every box step is printed instead of taken (DRY_STATE=0100|0104
# picks the box state to plan for, DRY_OUT the scratch folder).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted step's redirection
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
GUARD=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094j_copyplan/checks/guard.py
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
D104=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
GF=$PWD/$S/glide3x_h5_094l_fifostat_c_448c4535.dll
GFW=448c4535
HOST=192.168.1.124
TITLES="rt tse q3 ut d3"
CELLS=""
for t in $TITLES; do CELLS="$CELLS $S/cells_$t.json"; done
DRY=${DRY_RUN:-0}
export PYTHONDONTWRITEBYTECODE=1
for f in "$D100:aa5b20e2" "$D104:c8a1f86d" "$GF:$GFW"; do
  [ "$(md5sum < "${f%:*}" | cut -c1-8)" = "${f##*:}" ] || { echo "!!! ${f%:*} is not ${f##*:}"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
STOP_WAIT=${FIFOSTAT_STOP_WAIT:-180}     # the flow test shortens all three
STOP_WAIT2=${FIFOSTAT_STOP_WAIT2:-60}
TERM_WAIT=${FIFOSTAT_TERM_WAIT:-20}
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"

# ---- the cells, offline: every file name this step writes on the box, every window ----
if [ "$DRY" = 1 ]; then
  DRYDIR=${DRY_OUT:-$(mktemp -d)}
  mkdir -p "$DRYDIR" || exit 1
  OUT=$DRYDIR
else
  OUT=$S
  # an earlier run's results must not pass for this one's: moved aside, never overwritten (the
  # queue's own log of THIS run, run_fifostat.log, stays)
  OLD=""
  for f in traces prev $(cd $S && ls -d round_* 2>/dev/null) files.txt box_state_before.txt \
           box_state_before_not0100.txt local_glides_before.txt clear_before.txt cleanup_after.txt \
           local_glides_after.txt box_state_after.txt check.txt loads.txt sim.txt; do
    [ -e $S/$f ] && OLD="$OLD $f"
  done
  if [ -n "$OLD" ]; then
    P=$S/prev_$(date +%m%d_%H%M%S)
    mkdir -p $P && (cd $S && mv $OLD $P/) && echo "an earlier run's results moved to $P/:$OLD" \
      || { echo "!!! an earlier run's results could not be moved aside - not run"; exit 1; }
  fi
fi
python3 $GUARD $S/fifostep.py files $CELLS > $OUT/files.txt 2>&1 \
  || { cat $OUT/files.txt; echo "!!! the cells files name something this step does not own - not run"; exit 1; }
tail -2 $OUT/files.txt

# ---- the box as found: which of the two known states, and so which ICD the lanes stage ----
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
  0100) ICD=$D100; ICDW=aa5b20e2; SYSG=d2c099dc;;
  0104) ICD=$D104; ICDW=c8a1f86d; SYSG=877684c2;;
  *) echo "!!! DRY_STATE must be 0100 or 0104"; exit 1;;
esac
echo "box state $STATE: system32 glide3x $SYSG (never written here), ICD $ICDW (the lanes stage these same bytes)"

# ---- every box step in its own session; the running one stopped before the box is put back ----
CHILD=""      # the step running now: its pid = its process group = its session (setsid in a child)
STUCK=0       # 1 once a step outlived SIGINT, SIGINT and SIGTERM: the box is then not touched beside it
STARTING=0    # 1 from just before a step is started until CHILD names it
PREV_BG=""    # $! before that start: a trap that lands between the start and CHILD=$! finds the new
              # step in $! (bash runs a trap between two commands, and has set $! by then)
run_step() {  # run_step [VAR=value...] <command...>: waited for to its own end, whatever signal comes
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
  # the signal came between run_step's start of a step and CHILD=$!: that step is $!
  if [ -z "$pg" ] && [ "$STARTING" = 1 ] && [ "${!:-}" != "$PREV_BG" ]; then pg=$!; CHILD=$pg; fi
  [ -n "$pg" ] || return 0
  # a step started a moment ago may not have reached setsid yet (it would miss a signal to its group,
  # and SIGINT is ignored in it until env resets it): wait until it leads its own group
  t=0; while kill -0 $pg 2> /dev/null && ! kill -0 -- -$pg 2> /dev/null && [ $t -lt 100 ]; do sleep 0.05; t=$((t+1)); done
  if kill -0 -- -$pg 2> /dev/null; then
    echo "!!! $1: SIGINT to the running step (process group $pg) - v56k_aa_round and v56k_bench take it" \
         "as a cancel and run their finally blocks (the agent checked, the ring saved); waiting up to $STOP_WAIT s"
    kill -INT -- -$pg 2> /dev/null
    t=0; while kill -0 -- -$pg 2> /dev/null && [ $t -lt $STOP_WAIT ]; do sleep 1; t=$((t+1)); done
    if kill -0 -- -$pg 2> /dev/null; then
      echo "!!! still running after $STOP_WAIT s - a second SIGINT (KeyboardInterrupt: finally blocks still run)"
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
  exec 1>&7 2>&8   # a signal lands inside run_step, under the step's redirection (a round's log)
  quiet_signals
  echo "!!! SIG$1 at $(date +%H:%M:%S) - stopping the step"
  exit $2
}
# What puts the box back, from the end path and from the EXIT trap on any earlier exit (a failed
# round, a signal, v56k_aa_round's cell timeout - v56k_bench removes a cell's staged Glide only when
# its campaign ends normally, and closes its game only when a cell ends normally). The games first (a
# game still running is waited for, asked with WM_CLOSE, never forced: it holds the board, and if its
# window never ended it writes its trace only as it closes), then the box's files (fetched before
# they are deleted), then the game-local Glides, then
# the ICD, which restore_icd.py refuses to touch while a game runs.
box_cleanup() {
  local rc fc="" t
  run_step python3 $S/fifostep.py close $CELLS
  rc=$?
  [ $rc = 0 ] || echo "!!! close rc=$rc: a game of the cells may still be running (asked to close, never forced) - see above"
  if [ -n "$RAN" ]; then
    for t in $RAN; do fc="$fc $S/cells_$t.json"; done
    run_step python3 $S/fifostep.py fetch $fc $S/traces
    rc=$?
    [ $rc = 0 ] || echo "!!! fetch rc=$rc: a trace or log is missing, LEFT on the box, or a fifostat.err was found (see above)"
  fi
  run_step python3 $S/fifostep.py unstage $GFW $CELLS --wait 60
  rc=$?
  [ $rc = 0 ] || echo "!!! unstage rc=$rc: a glide3x.dll may still be beside a game, or a game still runs - see above"
  run_step python3 $RESTORE --icd $ICD --want $ICDW --local || echo "!!! restore rc=$?"
}
RAN=""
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
      echo "!!! a step is STILL running (process group $CHILD): NOTHING was fetched, unstaged or restored and" \
           "the deployhold is NOT released (it expires by itself) - stop that process, then put the box back by hand" \
           "(python3 $S/fifostep.py close/fetch/unstage, python3 $RESTORE --icd $ICD --want $ICDW --local)"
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
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $LG > $S/local_glides_before.txt  (a game-local glide3x.dll = not run)"
  echo "DRY (not run): python3 scripts/fleet/deployhold.py hold $HOST 150 ...  + traps: INT/TERM/HUP/QUIT/USR1/USR2/ALRM/PIPE/XCPU/XFSZ/VTALRM/PROF" \
       "end the step; the EXIT trap, until the end path has run, first stops the running step (SIGINT, ${STOP_WAIT} s;" \
       "SIGINT, ${STOP_WAIT2} s; SIGTERM, ${TERM_WAIT} s), then: fifostep.py close; fifostep.py fetch (the rounds that started);" \
       "fifostep.py unstage $GFW; restore_icd.py --icd $(basename $ICD) --want $ICDW --local; deployhold release"
  echo "DRY (not run): python3 $S/fifostep.py clear$CELLS --save $S/prev  (exit 1 = not run)"
else
  python3 $LG > $S/local_glides_before.txt 2>&1 \
    || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
  python3 scripts/fleet/deployhold.py hold $HOST 150 "h5 Glide 094l FIFOSTAT traces (perf_1222/glide094l_fifostat/run_fifostat.sh)" || exit 1
  trap on_exit EXIT
  trap 'on_signal INT 130' INT
  trap 'on_signal TERM 143' TERM
  trap 'on_signal HUP 129' HUP
  trap 'on_signal QUIT 131' QUIT     # untrapped, bash ignores a QUIT, and a PROF ends it at once, no EXIT trap
  trap 'on_signal USR1 138' USR1     # untrapped, the others would end bash through the EXIT trap with
  trap 'on_signal USR2 140' USR2     # no quiet_signals in force until it ran - a second one then ends
  trap 'on_signal ALRM 142' ALRM     # bash outright, mid-put-back (perf_1222/icd0106q, bash 5.3)
  trap 'on_signal PIPE 141' PIPE     # the log's reader gone (run by hand through tee, say)
  trap 'on_signal XCPU 152' XCPU
  trap 'on_signal XFSZ 153' XFSZ
  trap 'on_signal VTALRM 154' VTALRM
  trap 'on_signal PROF 155' PROF
  run_step python3 $S/fifostep.py clear $CELLS --save $S/prev > $S/clear_before.txt 2>&1
  rc=$?
  cat $S/clear_before.txt
  [ $rc = 0 ] || { echo "!!! the box's old files could not be cleared - not run"; exit 1; }
fi

# ---- the rounds: one clean cfg 5 boot, then --no-reboot ----
DRYBAD=0
round() {   # round <t> [--no-reboot]; returns the round's rc
  local t=$1; shift
  local cells=$S/cells_$t.json
  echo "== round_$t $(date +%H:%M:%S): V56K_CLEANROOM_GLIDE=$(basename $GF) ($(md5sum < $GF | cut -c1-8))," \
       "V56K_CLEANROOM_ICD=$(basename $ICD) ($ICDW), $(basename $cells)${1:+ $*}"
  if [ "$DRY" = 1 ]; then
    local want n rc v
    V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GF python3 $GUARD scripts/benchmarks/v56k_aa_round.py \
      --host $HOST --cfg 5 --no-shots --cell-timeout 2400 --cells-file $cells --outdir $DRYDIR/round_$t "$@" \
      --dry-run > $DRYDIR/round_$t.plan 2>&1
    rc=$?
    cut -c1-240 $DRYDIR/round_$t.plan
    want=$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))))" $cells)
    n=$(grep -c "v56k_bench.py --host $HOST " $DRYDIR/round_$t.plan)
    if [ $rc != 0 ] || [ "$n" != "$want" ] || ! grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/round_$t.plan; then
      echo "!!! DRY round_$t: rc $rc, $n planned bench run(s) of $want"; DRYBAD=1
    else
      echo "DRY round_$t: plan ok - $n bench runs = $want cells, nothing left the process"
    fi
    # the traced cell's launch batch (v56k_bench's own launch_bat) sets every trace variable;
    # the untraced cells' set none
    python3 $GUARD $S/fifostep.py bat $cells ${t}_fs > $DRYDIR/bat_${t}_fs.txt 2>&1 || DRYBAD=1
    for v in "FX_GLIDE_FIFOSTAT=C:\\RETRO_AGENT\\cr\\fifostat_${t}_fs.bin" FX_GLIDE_FIFOSTAT_FRAMES= \
             FX_GLIDE_FIFOSTAT_MAX=1048576 FX_GLIDE_FIFOSTAT_EVCAP=8192; do
      grep -qF "set $v" $DRYDIR/bat_${t}_fs.txt || { echo "!!! DRY ${t}_fs: its launch batch has no 'set $v'"; DRYBAD=1; }
    done
    for c in ${t}_warm ${t}_t; do
      python3 $GUARD $S/fifostep.py bat $cells $c > $DRYDIR/bat_$c.txt 2>&1 || DRYBAD=1
      ! grep -q "FX_GLIDE_FIFOSTAT" $DRYDIR/bat_$c.txt || { echo "!!! DRY $c: an untraced cell's batch sets FX_GLIDE_FIFOSTAT"; DRYBAD=1; }
    done
    if [ $t = ut ]; then
      for c in ut_warm ut_fs ut_t; do
        grep -qiF 'set FX_G2ON3_GLIDE3=C:\Games\UnrealTournament436\System\glide3x.dll' $DRYDIR/bat_$c.txt \
          || { echo "!!! DRY $c: its batch does not point g2on3 at the staged Glide"; DRYBAD=1; }
      done
    fi
    grep -hE "^set FX_G" $DRYDIR/bat_${t}_fs.txt | sed "s/^/  ${t}_fs batch: /"
    return 0
  fi
  run_step V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GF python3 scripts/benchmarks/v56k_aa_round.py \
    --host $HOST --cfg 5 --no-shots --cell-timeout 2400 --cells-file $cells --outdir $S/round_$t "$@" \
    > $S/round_$t.log 2>&1
  local rc=$?
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT|-> " $S/round_$t.log
  [ $rc = 0 ] || echo "!!! round_$t rc=$rc"
  return $rc
}
NEXT=""
FAILED=""
for t in $TITLES; do
  RAN="$RAN $t"              # before the round: a step that dies in it still fetches what it traced
  round $t $NEXT || { FAILED="$FAILED round_$t"; echo "!!! round_$t failed: the rounds after it were NOT run (its failed cell may have left the board wedged)"; break; }
  NEXT=--no-reboot
done
RCELLS=""
for t in $RAN; do RCELLS="$RCELLS $S/cells_$t.json"; done

# ---- the box put back, then the host-side checks ----
if [ "$DRY" = 1 ]; then
  python3 $GUARD $S/fifostep.py selftest > $DRYDIR/selftest.txt 2>&1
  rc=$?
  grep -E "FAIL|SELFTEST|GUARD" $DRYDIR/selftest.txt
  [ $rc = 0 ] && grep -q "GUARD: nothing tried to leave the process (rc 0)" $DRYDIR/selftest.txt \
    && echo "DRY: fifostep.py's chores decide every simulated case right, and check/loads/sim run on synthetic traces" \
    || { echo "!!! DRY: fifostep.py selftest rc=$rc"; DRYBAD=1; }
  for f in $LG $TG/box_state.py $RESTORE scripts/fleet/deployhold.py $S/fifostep.py $S/fifosim.py; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  echo "DRY (not run): signals reported and ignored from here; box_cleanup > $S/cleanup_after.txt: fifostep.py close ...;" \
       "fifostep.py fetch$RCELLS $S/traces; fifostep.py unstage $GFW ... --wait 60; restore_icd.py --icd $(basename $ICD) --want $ICDW --local"
  echo "DRY (not run): python3 $LG > $S/local_glides_after.txt"
  echo "DRY (not run): python3 $TG/box_state.py --glide $SYSG --icd $ICDW > $S/box_state_after.txt; then CLEANED=1"
  echo "DRY (not run): python3 scripts/fleet/deployhold.py release $HOST"
  echo "DRY (not run): fifostep.py check$RCELLS $S/traces > $S/check.txt;" \
       "fifostep.py loads $S/round_<t> $S/cells_<t>.json --md5 $GFW --g2on3 $S/traces > $S/loads.txt;" \
       "fifostep.py sim$RCELLS $S/traces > $S/sim.txt"
  echo "DRY RESULT: $([ $DRYBAD = 0 ] && echo 'every step planned, nothing talked to the box' || echo 'PROBLEMS above')"
  echo "done $(date +%H:%M:%S)"
  exit $DRYBAD
fi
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
python3 $S/fifostep.py check $RCELLS $S/traces 2>&1 | tee $S/check.txt
[ ${PIPESTATUS[0]} = 0 ] || FAILED="$FAILED check"
lrc=0
for t in $RAN; do
  echo "round_$t:"
  python3 $S/fifostep.py loads $S/round_$t $S/cells_$t.json --md5 $GFW --g2on3 $S/traces || lrc=1
done > $S/loads.txt 2>&1
cat $S/loads.txt
[ $lrc = 0 ] || FAILED="$FAILED loads"
python3 $S/fifostep.py sim $RCELLS $S/traces 2>&1 | tee $S/sim.txt
[ ${PIPESTATUS[0]} = 0 ] || FAILED="$FAILED sim"
echo "RESULT: $([ -z "$FAILED" ] && echo "every round ran, the box is put back, every trace is this build's and every model ran" || echo "!!! FAILED:$FAILED")"
echo "done $(date +%H:%M:%S)"
[ -z "$FAILED" ]
