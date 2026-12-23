#!/bin/bash
# ICD candidate 0.1.106 on .124 (clean-room lane, 2026-12-23). NOT RUN by its author, and NOT armed:
# reviewed twice, the findings applied (README.md "After the review"), dry-run again; the coordinator
# makes it READY. Queue line (relative to perf_1221):
#     ../perf_1223/icd0106 ../perf_1223/icd0106/run_gate.sh
# It needs master's scripts/benchmarks/v56k_bench.py (3288fa10/73092078: DOOM 3 gets 60 s to close and
# its CD key is guarded); checks/benchfeat.py reads the bench's source before the box is read, and the
# gate refuses a bench without both.
# Candidate opengl32_retail_v0.1.106_8b5f1da7.dll = ICD 0.1.105 (fork voidsstr/retro3dfx-gl
# retro3dfx-0105 b42ed8d) merged with 0.1.106-quality (retro3dfx-0106-quality 455aae9) in 61e0fb9,
# plus 88d45a2: fxSetupLodBias returns at once for a TMU whose bias is the open value and that no
# bias has touched (one compare and a branch; the I4 fields moved into struct padding). Branch
# retro3dfx-0106. Nothing in it is meant to change a frame at default settings or the speed.
#   A = ICD 0.1.105 a73eb2b5 (perf_1221/icd0105, the release)   B = the candidate 8b5f1da7 (this folder)
# v56k_bench reads V56K_CLEANROOM_ICD once per process and v56k_aa_round hands its environment to every
# cell, so the arm changes between ROUNDS. Twelve rounds in ONE cfg 5 boot (4 chips, no AA), A B A per
# title group (cells and pieces from checks/mkcells.py):
#   cs_a1 A (makes the clean boot)  cs_b B  cs_a2 A                    Counter-Strike 1.6 1024x768x32
#   main_a1 A  main_b B  main_a2 A       Quake II 1024x768x32, RtCW 1024x768x16, Quake III 32 and 16
#   tse_a1 A  d3_a1 A  tse_b B  d3_b B  tse_a2 A  d3_a2 A   Serious Sam TSE 1024x768x32, DOOM 3 640x480x32
# Counter-Strike runs first, before anything the bench may force-close (the 0.1.105 gate read it 22-32 %
# slower after forced kills, FINDINGS 2026-12-22 21:15), and DOOM 3 and TSE, the titles the bench may
# force-close, run last. Warm-ups: Counter-Strike starts cold after the reboot and needs about eight runs
# (perf_1222/icd0105_rtcs), so 9 in its first round and 4 after each system-ICD swap; every other title
# 1 a round. Counted runs: 2 per A round and 4 in B (DOOM 3 and TSE: 1 and 2). Each round runs as
# PIECES, one v56k_aa_round invocation each (--only); a P piece (every Quake III 32-bit cell, every
# DOOM 3 cell) has XP's paging counters read right before and after it (pagereads.py: one `wmic ...
# PageReadsPersec,PageWritesPersec,PagesInputPersec,PagesOutputPersec /value` EXEC each; REPORTED, never
# judged), and pagereads.py --calib measures what such a read costs, after the
# Counter-Strike rounds and after the last DOOM 3 round. Counter-Strike and TSE stage no ICD: before
# each of their rounds games_gone.py and restore_icd.py install the round's arm as the system ICD (read
# back). The Quake lanes stage the arm as each game's retrogl.dll, RtCW and DOOM 3 as the system ICD;
# v56k_bench's downgrade guard refuses to stage 0.1.105 over a newer build, so exactly the steps that
# need it (checks/icdpick.py --list: main_a2's q2rt and q3_32_warm pieces, shots q3a32r q3a16r
# rta16r) run with V56K_ALLOW_ICD_DOWNGRADE=1, and the dry run checks every step against the bench's
# real guard. C:\retrogl.log is cleared before every round and fetched after it (icdlog_<round>.log).
# Then frozen frames (trishot.py through xshot.py's 60 s close, demo frame 300, no HUD, two fbshot
# --clut captures a label, each with its own C:\retrogl.log, gatebox.py alive after each: a wedged
# board stops the gate): Quake III 32 and 16 bpp and RtCW 16 bpp as A, B, A again, the control A
# against A with FX_LOD_BIAS=1 (must differ) and the I4 pair A and B both with FX_LOD_BIAS=1 (reported).
# g106sum.py decides (exit 1 on anything missing or wrong): every cell on its arm's ICD; per title B
# not slower than A beyond A's own spread (DOOM 3 and TSE timed from frames and seconds, not the one-
# decimal fps), for Quake II not slower in every pair by -0.25 % or more (the 0.1.106-quality gate's
# -0.45 % fails both), and NO Counter-Strike verdict when a CS round's first timed run is more than 3 %
# below that round's fastest run; I7 lines per process, no "lodbias:" line from A; B-specific pixels 0
# in all three triples, and the control - A, A with FX_LOD_BIAS=1, A - a triple through the same
# computation, B-specific > 0; and it reports the paging counters, from each piece's kernel ring the
# times of every DOOM 3 and TSE close (a time on a row with a FORCE note is the kill, not a close), and
# what the bench's CD-key guard said for each DOOM 3 cell.
# THE BOX GOES BACK HOWEVER THE GATE ENDS (0106q's shape, perf_1222/icd0106q/run_gate.sh). Before
# anything is written: md5 and build tag of every DLL, the plan files (mkcells.py --check), no evidence
# of an earlier run here, the box in one of the two states it can be in (box_state.py: 0.1.100 +
# 094g, or 0.1.104 + 094i), no glide3x.dll beside a game (local_glides.py), and an autodeploy hold
# under this gate's own name (perf_1221/icd0105/gatebox.py hold --by; refreshed before every step for
# that step's worst case - a piece: its cells x the 40 min cell timeout + 30 min, at least 300, at most
# deployhold's 720 - and released by that name only - deployhold.py's CLI release removes ANY hold;
# v56k_aa_round's own per-cell hold, 55 min, leaves a live hold of another name alone). put_back: games_gone.py
# waits for every game that loads the ICD to leave and asks one that stays to close with WM_CLOSE,
# never forced; restore_icd.py --local puts the ICD found back as the system ICD and every game-local
# copy (three tries); box_state.py and local_glides.py read the box. The end path runs it before it
# marks the gate CLEANED, and the EXIT trap whenever the gate ends before that, then releases the
# hold. Every step that talks to the box runs in its OWN session (run_step: setsid) with SIGINT at its
# default, so a signal to the gate's process group or terminal never reaches one: SIGINT/SIGTERM/SIGHUP
# (and USR1/USR2/ALRM: untrapped, bash would run the EXIT trap mid-step) end the running step the way
# it ends cleanly - SIGINT, which v56k_aa_round, v56k_bench and trishot take as an asyncio cancel and
# run their finally blocks for (disarm, the ring, closing the game) - wait for it (GATE_STOP_WAIT,
# default 180 s; then a second SIGINT, then SIGTERM, each said), and only then put the box back. While
# the box is being put back those six are reported and ignored: only SIGKILL stops that, and leaves the
# box as it is. Any other signal bash ends on (PIPE, XCPU, XFSZ, VTALRM, ...) makes bash run the EXIT
# trap at once, which stops the running step the same way, puts the box back and releases the hold;
# then bash ends with that signal. Run it with stdout to a FILE (a closed `| tee` ends it through
# SIGPIPE with the box not put back, as in 0106q).
# About 2 h 27 min (83 cells: 48 timed, 35 warm-ups; 11 shots; README.md). Exit 1 when a step did not
# finish, the box was not put back as found, or g106sum.py found a result missing or wrong. DRY_RUN=1:
# no box contact at all - every piece's plan through v56k_aa_round.py --dry-run and every step's ICD
# choice and downgrade guard (checks/icdpick.py) under checks/guard.py (which stops any socket, child
# process or exec), the selftests of games_gone.py and pagereads.py under the guard, g106sum.py on
# synthetic sets built from earlier gates' real data (checks/mksyn.py: good, and eleven planted faults
# = thirteen problem lines), and every box step printed instead of taken (DRY_STATE=0100|0104 picks the
# box state to plan for, DRY_OUT the scratch folder). tests/python/test_icd0106_gate.py runs this file
# with python3 replaced by a recorder.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
exec 7>&1 8>&2   # the gate's own output: a trap writes here, whatever the interrupted step's redirection
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106
EV=voodoo-cleanroom/vcr-kmd/evidence
DA=$PWD/$EV/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll
DB=$PWD/$E/opengl32_retail_v0.1.106_8b5f1da7.dll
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
HOST=192.168.1.124
CELL_MIN=40          # v56k_aa_round --cell-timeout, in minutes: a piece's hold covers every cell timing out
HOLDBY="icd0106/run_gate.sh pid $$"
HOLDWHY="ICD 0.1.106 gate (perf_1223/icd0106/run_gate.sh)"
# the steps v56k_bench's downgrade guard would refuse (0.1.105 over a 0.1.106 the box holds); only
# these set V56K_ALLOW_ICD_DOWNGRADE=1 - checks/icdpick.py --list derives the same list
ALLOW=" main_a2/q2rt main_a2/q3_32_warm shot:q3a32r shot:q3a16r shot:rta16r "
STEPS="cs_a1:A cs_b:B cs_a2:A main_a1:A main_b:B main_a2:A tse_a1:A d3_a1:A tse_b:B d3_b:B tse_a2:A d3_a2:A"
DRY=${DRY_RUN:-0}
md5is() { [ "$(md5sum < "$1" | cut -c1-8)" = "$2" ] || { echo "!!! $1 is not $2 - not run"; exit 1; }; }
for f in $DA $DB $D100 $D104; do [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }; done
md5is "$DA" a73eb2b5
md5is "$DB" 8b5f1da7
md5is "$D100" aa5b20e2
md5is "$D104" c8a1f86d
grep -a -q -F "[voodoo-cleanroom 0.1.105]" "$DA" || { echo "!!! $DA does not name 0.1.105 - not run"; exit 1; }
grep -a -q -F "[voodoo-cleanroom 0.1.106]" "$DB" || { echo "!!! $DB does not name 0.1.106 - not run"; exit 1; }
for f in $TS $XSHOT $FC $UG/icdlog.py $TG/box_state.py $RESTORE $GB $LG $GUARD $E/g106sum.py $E/pagereads.py \
         $E/games_gone.py $E/checks/icdpick.py $E/checks/mksyn.py $E/checks/mkcells.py $E/checks/benchfeat.py \
         scripts/benchmarks/v56k_aa_round.py scripts/benchmarks/v56k_bench.py scripts/fleet/deployhold.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
G0=; [ "$DRY" = 1 ] && G0=$GUARD     # a dry run runs these two checks under checks/guard.py too
python3 $G0 $E/checks/mkcells.py --check $E > /dev/null 2>&1 \
  || { python3 $G0 $E/checks/mkcells.py --check $E; echo "!!! the cells/pieces files are not the plan - not run"; exit 1; }
# the bench must give DOOM 3 its 60 s close and guard its CD key (master's 3288fa10/73092078): its source
# is read, nothing of it runs
python3 $G0 $E/checks/benchfeat.py \
  || { echo "!!! scripts/benchmarks/v56k_bench.py is not master's: no 60 s DOOM 3 close or no CD-key guard - not run"; exit 1; }
STOP_WAIT=${GATE_STOP_WAIT:-180}      # tests shorten both waits
RETRY_WAIT=${GATE_RETRY_WAIT:-60}
arm_dll() { case $1 in A) echo $DA;; B) echo $DB;; esac; }
arm_md5() { case $1 in A) echo a73eb2b5;; B) echo 8b5f1da7;; esac; }
LEFT=""
for x in $E/round_* $E/shots $E/icdlog_*.log $E/trishot_*.log $E/pagereads.csv $E/g106sum.txt $E/framecmp.txt \
         $E/alive.txt $E/box_state_*.txt $E/local_glides_*.txt; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
if [ -n "$LEFT" ] && [ "$DRY" != 1 ]; then
  echo "!!! evidence of an earlier run of this gate is here - move it aside (it is evidence) - not run:$LEFT"
  exit 1
fi
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"

# ---- the box as found: which of the two known states, so which ICD goes back at the end ----
if [ "$DRY" = 1 ]; then
  STATE=${DRY_STATE:-0104}
  DRYDIR=${DRY_OUT:-$(mktemp -d)}
  mkdir -p "$DRYDIR" || exit 1
  export PYTHONDONTWRITEBYTECODE=1
  echo "DRY (not run): python3 $TG/box_state.py [--glide 877684c2 --icd c8a1f86d] > $E/box_state_before.txt"
  echo "DRY (not run): python3 $LG > $E/local_glides_before.txt (no glide3x.dll beside a game)"
  echo "DRY: planning for box state $STATE; scratch $DRYDIR"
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
echo "box state $STATE: system32 glide3x $SYSG (both arms run over it; never written here), ICD $ICDW (put back at the end)"
if [ "$DRY" != 1 ]; then
  python3 $LG > $E/local_glides_before.txt 2>&1 \
    || { cat $E/local_glides_before.txt; echo "!!! a glide3x.dll is already beside a game - not run"; exit 1; }
  cat $E/local_glides_before.txt
fi

# ---- every box step in its own session; the box put back however the gate ends ----
CHILD=""      # the step running now: its pid = its process group = its session (setsid in a child)
CLEANED=0     # 1 once the end path has put the box back: the EXIT trap then only releases the hold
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
  echo "!!! SIG$1 at $(date +%H:%M:%S) - stopping the gate"
  stop_child "SIG$1"
  exit $2
}
put_back() {    # no game holding the ICD, the ICD found back everywhere, the box read; 0 = as found
  local bad=0 i g
  python3 $GB hold --by "$HOLDBY" 60 "$HOLDWHY - putting the box back" > /dev/null 2>&1 \
    || echo "!!! the gate's hold could not be refreshed for the put-back (it goes on)"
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
      echo "!!! the ICD the gate found ($ICDW) was NOT put back: close the game at the box, then" \
           "python3 $RESTORE --icd $ICD --want $ICDW --local and python3 $TG/box_state.py $BS"
      break
    fi
    sleep $RETRY_WAIT
  done
  run_step python3 $TG/box_state.py $BS > $E/box_state_after.txt 2>&1 || { echo "!!! .124 is NOT as the gate found it"; bad=1; }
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
    # status 0 here can only be a signal the gate does not trap (PIPE, XCPU, VTALRM, ...): bash runs this
    # trap, then ends with that signal itself - the step is stopped and the box put back all the same
    echo "!!! the gate is ending early ($([ $rc = 0 ] && echo 'a signal the gate does not trap - bash ends with it after this' || echo "exit $rc")) at $(date +%H:%M:%S) - putting the box back"
    stop_child "the gate is ending"
    put_back || echo "!!! the box was NOT put back as found - see above"
    [ $rc = 0 ] && rc=1
  fi
  run_step python3 $GB release --by "$HOLDBY" || echo "!!! the gate's hold was not released (rc=$?)"
  exit $rc
}
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 $GB hold --by \"icd0106/run_gate.sh pid <pid>\" 300 \"$HOLDWHY\"" \
       "(refreshed before every step - before a piece for its cells x $CELL_MIN min + 30, 300..720; exit 3 = another job's hold is live: not run) + traps: EXIT puts the box" \
       "back unless the end path did (games_gone.py; restore_icd.py --icd $(basename $ICD) --want $ICDW --local;" \
       "box_state.py${BS:+ $BS}; local_glides.py) and releases the hold by name; INT/TERM/HUP/USR1/USR2/ALRM stop" \
       "the running step with SIGINT first (any other signal bash ends on: the EXIT trap does, then bash ends with it)"
else
  python3 $GB hold --by "$HOLDBY" 300 "$HOLDWHY" || { echo "!!! .124 could not be held off autodeploy for the gate - not run"; exit 1; }
  trap on_exit EXIT
  trap 'on_signal INT 130' INT
  trap 'on_signal TERM 143' TERM
  trap 'on_signal HUP 129' HUP
  trap 'on_signal USR1 138' USR1     # untrapped, these three would end bash through the EXIT trap
  trap 'on_signal USR2 140' USR2     # without stopping the step first - and, during that trap's
  trap 'on_signal ALRM 142' ALRM     # own put-back, end bash outright (measured, bash 5.3)
fi

ok=1 fail=0
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the gate is skipped"; }
refresh() {   # refresh <before what> [minutes]: the gate's hold, 300 min (or more) from now; false (and the gate stops) if not
  [ "$DRY" = 1 ] && return 0
  local out
  out=$(python3 $GB hold --by "$HOLDBY" ${2:-300} "$HOLDWHY" 2>&1) \
    || { echo "$out"; stop "the gate's autodeploy hold could not be refreshed before $1"; return 1; }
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
    || echo "!!! pagereads.py rc=$? ($1 $2) - reported only, the gate goes on"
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
    || echo "!!! pagereads.py --calib rc=$? - reported only, the gate goes on"
  sed 's/^/  /' $E/pagereads_now.txt
  rm -f $E/pagereads_now.txt
}
round() {   # round <name> <arm> [--no-reboot]: its pieces in order; returns the first failed piece's status
  local name=$1 arm=$2 rc=0 nr=${3:-} line piece pr cells n hm
  local dll; dll=$(arm_dll $arm)
  local -a pieces
  mapfile -t pieces < $E/pieces_$name.txt
  echo "== round_$name $(date +%H:%M:%S): arm $arm, V56K_CLEANROOM_ICD=$(basename $dll) ($(arm_md5 $arm))${nr:+ $nr}," \
       "${#pieces[@]} piece(s)"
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
    [ "$pr" = P ] && pagereads "$name/$piece" before
    if [ "$DRY" = 1 ]; then
      env $allow V56K_CLEANROOM_ICD=$dll python3 $GUARD $E/checks/icdpick.py $name/$piece $arm --state $STATE \
        > $DRYDIR/$name.$piece.pick 2>&1
      rc=$?
      dry_check "$name/$piece ICD choice and downgrade guard${allow:+ (with $allow)}" $DRYDIR/$name.$piece.pick $rc
      env $allow V56K_CLEANROOM_ICD=$dll python3 $GUARD scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
        --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_$name.json --only $cells \
        --outdir $DRYDIR/round_$name/$piece --dry-run > $DRYDIR/round_$name.$piece.plan 2>&1
      rc=$?
      local what="round_$name/$piece plan (gate hold $hm min)"; [ "$pr" = P ] && what="$what, page reads around it"
      dry_check "$what" $DRYDIR/round_$name.$piece.plan $rc $n
      rc=0
    else
      echo "  piece $piece $(date +%H:%M:%S): $n cell(s), gate hold $hm min${allow:+, $allow}"
      run_step $allow V56K_CLEANROOM_ICD=$dll python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr \
        --no-shots --cell-timeout $((CELL_MIN * 60)) --cells-file $E/cells_$name.json --only $cells \
        --outdir $E/round_$name/$piece > $E/round_$name/$piece.log 2>&1 || { rc=$?; echo "!!! round $name piece $piece rc=$rc"; }
      grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT" $E/round_$name/$piece.log
    fi
    [ "$pr" = P ] && pagereads "$name/$piece" after
    [ $rc = 0 ] || break
    nr=--no-reboot          # one clean boot: only the gate's first piece may reboot
  done
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): icdlog.py fetch $E/icdlog_$name.log"
  else
    fetch $E/icdlog_$name.log
  fi
  return $rc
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
probe() {   # probe <after what>: does the agent answer, and does the board still bring Glide up?
  local rc=0 last
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $GB alive >> $E/alive.txt (exit 1 = agent gone or board wedged: the gate stops)"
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

# ---- the rounds: A round that does not finish (refused reboot, preflight, a frozen or wedged board)
# ends the gate - every later piece runs in this boot (--no-reboot), and a wedged board must be
# rebooted before anything else is launched. The box is still put back and checked (put_back).
[ "$DRY" = 1 ] && : > $DRYDIR/steps.txt
first=1
for step in $STEPS; do
  [ $ok = 1 ] || break
  name=${step%:*} arm=${step#*:}
  case $name in
    cs_*|tse_*)
      refresh "the system ICD for round $name" || break
      sysicd $arm || { stop "the $arm ICD could not be installed as the system ICD for round $name"; break; } ;;
  esac
  if [ $first = 1 ]; then
    round $name $arm || stop "round $name (the gate's clean cfg 5 boot) did not finish"
    first=0
  else
    round $name $arm --no-reboot || stop "round $name did not finish"
  fi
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
  # earlier gates' comparison, for continuity (its flip-row test is on the LUMA of the difference, so a
  # row that changed only in blue by a few steps counts as stable); g106sum.py decides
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
       "python3 $TG/box_state.py${BS:+ $BS} > $E/box_state_after.txt; python3 $LG > $E/local_glides_after.txt;" \
       "then CLEANED=1"
  if [ -n "$LEFT" ]; then
    echo "!!! DRY: evidence of an earlier run is in the folder - the real run would refuse:$LEFT"; DRYBAD=1
  else
    echo "DRY: no evidence of an earlier run in the folder"
  fi
  python3 $GUARD $E/checks/icdpick.py --list --state $STATE > $DRYDIR/icdpick_list.txt 2>&1
  rc=$?
  if [ $rc = 0 ] && diff <(awk '{print $1}' $DRYDIR/icdpick_list.txt | grep -v '^GUARD:') $DRYDIR/steps.txt > /dev/null \
     && [ "$(grep NEEDS $DRYDIR/icdpick_list.txt | awk '{print $1}' | tr '\n' ' ')" = "${ALLOW# }" ]; then
    echo "DRY: the gate's $(wc -l < $DRYDIR/steps.txt) steps are icdpick.py's plan in its order, and ALLOW is" \
         "exactly the steps the bench's guard would refuse:$ALLOW"
  else
    echo "!!! DRY: the gate's steps or ALLOW differ from icdpick.py --list (rc $rc)"; DRYBAD=1
    diff <(awk '{print $1}' $DRYDIR/icdpick_list.txt | grep -v '^GUARD:') $DRYDIR/steps.txt | head -5
  fi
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
    && python3 $GUARD $E/g106sum.py $DRYDIR/syn_good --glide d2c099dc > $DRYDIR/g106sum_good.txt 2>&1
  rc=$?
  grep -E "^  (cs |d3 |tse |q2_32|Quake|RtCW|CONTROL|d3_a2/d3_warm)|^PROBLEMS" $DRYDIR/g106sum_good.txt | cut -c1-200
  dry_check "g106sum.py on a synthetic good set (exit 0 wanted)" $DRYDIR/g106sum_good.txt $rc
  python3 $GUARD $E/checks/mksyn.py $DRYDIR/syn_faults faults > $DRYDIR/mksyn_faults.txt 2>&1 \
    && python3 $GUARD $E/g106sum.py $DRYDIR/syn_faults --glide d2c099dc > $DRYDIR/g106sum_faults.txt 2>&1
  rc=$?
  grep "!!!" $DRYDIR/g106sum_faults.txt | cut -c1-200
  n=$(grep -c "!!!" $DRYDIR/g106sum_faults.txt)
  if [ $rc = 1 ] && [ "$n" = 13 ] && grep -q "GUARD: nothing tried to leave the process (rc 1)" $DRYDIR/g106sum_faults.txt; then
    echo "DRY: g106sum.py reports all eleven planted faults (thirteen problem lines) and exits 1"
  else
    echo "!!! DRY: g106sum.py on the planted faults: rc $rc, $n problem line(s) of 13"; DRYBAD=1
  fi
  python3 $GUARD $E/g106sum.py --ring $EV/perf_1222/icd0105_d3redo/round_doom3_105b/ring_cfg5.txt \
    > $DRYDIR/g106sum_ring.txt 2>&1
  rc=$?
  tail -2 $DRYDIR/g106sum_ring.txt | head -1 | cut -c1-160 | sed 's/^/  /'
  grep -q "released +9.94 s" $DRYDIR/g106sum_ring.txt || rc=1
  dry_check "g106sum.py --ring on the d3redo ring (FINDINGS 23:40: the last clean close released 9.94 s after)" \
    $DRYDIR/g106sum_ring.txt $rc
  for f in $UG/icdlog.py $TG/box_state.py $RESTORE $GB $LG scripts/fleet/deployhold.py $FC $TS $XSHOT; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  echo "DRY (not run): python3 $E/g106sum.py $E --glide $SYSG > $E/g106sum.txt"
  echo "DRY (not run): the EXIT trap - python3 $GB release --by \"icd0106/run_gate.sh pid <pid>\""
  echo "DRY RESULT: $([ $DRYBAD = 0 ] && echo 'every step planned, nothing talked to the box' || echo 'PROBLEMS above')"
  echo "done $(date +%H:%M:%S)"
  exit $DRYBAD
fi
# the box as found BEFORE the gate is marked clean: a signal now is reported and ignored, and an
# ending here leaves CLEANED at 0, so the EXIT trap puts the box back itself
quiet_signals
put_back || fail=1
CLEANED=1
python3 $E/g106sum.py $E --glide $SYSG > $E/g106sum.txt 2>&1 || { echo "!!! g106sum: a required result is missing or wrong"; fail=1; }
cat $E/g106sum.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
