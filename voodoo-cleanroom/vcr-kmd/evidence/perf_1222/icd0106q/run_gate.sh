#!/bin/bash
# ICD candidate 0.1.106-quality on .124 (clean-room lane, 2026-12-22). NOT RUN by its author: the
# coordinator reviews it and makes it READY. Candidate opengl32_retail_v0.1.106-quality_7cc87709.dll
# = ICD 0.1.104 (fork voidsstr/retro3dfx-gl retro3dfx-0104 372aa8a) + eight commits on branch
# retro3dfx-0106-quality: 18e4f5d I5, 2e8d051 I8, aad56e2 I10, 4ee3ce5 FXT1, 48e89ad I4, aeb95f4 the
# build tag, de2357b (two comments), 455aae9 the review's I4 finding (built from 455aae9). None is
# meant to change the speed. I5, I7, I8, I10 and the FXT1 fetch row
# change no frame drawn on this path (FXT1 touches only the software fallback and glGetTexImage).
# I4 changes a frame only where the APPLICATION sets GL_TEXTURE_LOD_BIAS_EXT itself (the candidate
# then logs "lodbias: ..." once per unit) or FX_LOD_BIAS / RETROGL_AA_LOD_BIAS force one (the bench
# blanks both): those passes' multitextured TMUs get each unit's own bias, not the last one written.
# With no bias asked for, 455aae9 leaves every TMU at the bias its board's Glide opened it with (0.5
# on the h5 Voodoo 4/5, 0.0 on cvg/h3) and writes none: the default configuration sends 0.1.104's
# Glide calls (tests/python/test_icd_lodbias_real.py; the 9d55b460 build before it wrote 0.5 after
# every shadow reset, which on the V5 is the open value again but on a V2/V3 is a blurrier mip).
#   A = ICD 0.1.104 c8a1f86d (perf_1221/icd0104, the release)   B = the candidate 7cc87709 (this folder)
# v56k_bench reads V56K_CLEANROOM_ICD once per process and v56k_aa_round hands its environment to every
# cell, so the arm changes between ROUNDS: A B B A at round level, nine rounds in ONE cfg 5 boot
# (cells from checks/mkcells.py):
#   main_a1 A (makes the clean boot)  d3_a1 A  tse_a1 A | main_b B  d3_b B  tse_b B | main_a2 A  d3_a2 A  tse_a2 A
#   main = Quake II 1024x768x32, RtCW 1024x768x16 (bilinear + compressed), Quake III 1024x768x32 and
#   x16 (compression off), each a warm-up + 2 (A) or + 4 (B); Quake III 16-bit last, so the ICD log
#   the round leaves is a timedemo of known length. DOOM 3 640x480x32 and Serious Sam TSE 1024x768x32,
#   each a warm-up + 1 (A) or + 2 (B). The Quake lanes stage the arm as each game's retrogl.dll, RtCW
#   and DOOM 3 as the system ICD; TSE stages nothing, so restore_icd.py installs the round's arm as
#   the system ICD before each TSE round (read back). C:\retrogl.log is cleared before every round and
#   fetched after it (icdlog_<round>.log).
# Then frozen frames (trishot.py through xshot.py's 60 s close, demo frame 300, no HUD, two
# fbshot --clut captures a label, each with its own C:\retrogl.log): Quake III 32 and 16 bpp and
# RtCW 16 bpp as A, B, A again (the repeat tells launch noise from B), plus the control A against A
# with FX_LOD_BIAS=1 (the comparison must see a LOD-bias change) and the I4 pair A and B both with
# FX_LOD_BIAS=1 (reported). framecmp.py prints the earlier gates' comparison; q106sum.py decides:
# B-specific pixels (B differs from BOTH A shots where they agree, over rows exactly stable in all
# three) must be 0 unless B's own log says "lodbias:". Then the box as found (put_back below), and
# q106sum.py prints the table (cells on the right ICD, speed pairs, I7 lines per process, I4 lines,
# frames).
# THE BOX GOES BACK HOWEVER THE GATE ENDS (rewritten after the review, 2026-12-22; the reviewed file is
# checks/run_gate.pre-review.txt). put_back: games_gone.py waits for every game that loads the ICD to
# leave (an interrupted round or shot leaves its game running, and restore_icd.py refuses while one
# runs), asks a game that stays to close with WM_CLOSE and never forces it; then restore_icd.py --local
# puts the ICD found back as the system ICD and every game-local copy (three tries); then box_state.py
# reads the box. The end path runs it before it marks the gate CLEANED, and the EXIT trap runs it
# whenever the gate ends before that - after a failed round, a signal, anything - and then releases
# the deployhold. Every step that talks to the box runs in its OWN session (run_step: setsid) with
# SIGINT at its default, so a signal to the gate's process group or terminal never reaches one:
# SIGINT/SIGTERM/SIGHUP (and USR1/USR2/ALRM: untrapped, bash would run the EXIT trap mid-step) to
# the gate (or its group) ends the running step the way that step ends
# cleanly - SIGINT, which v56k_aa_round, v56k_bench and trishot take as an asyncio cancel and run their
# finally blocks for (disarm, the ring, closing the game) - waits for it (GATE_STOP_WAIT, default 180
# s; then a second SIGINT, then SIGTERM, each said), and only then puts the box back. While the box is
# being put back those six are reported and ignored: only SIGKILL stops that, and leaves the box as it is.
# Any other signal bash ends on (PIPE, XCPU, XFSZ, VTALRM, ...) makes bash run the EXIT trap at once,
# which stops the running step the same way (mid put-back too: the put-back then starts over), puts
# the box back and releases the hold; then bash ends with that signal (measured, bash 5.3).
# Run it with stdout to a FILE. A reader that goes away (a closed `| tee`) is not handled: the next
# echo ends the gate through SIGPIPE, the EXIT trap's own first echo ends that, and the box is not
# put back (the Python steps would fail too, on their first print).
# About 2 h 15 min (58 timed cells, 11 shots). Exit 1 when a round did not finish, the box was not
# put back as found, or q106sum.py found a result missing or wrong; the deployhold is released either
# way. DRY_RUN=1: no box contact at all - every round's plan through v56k_aa_round.py --dry-run and
# the bench's ICD choice (checks/icdpick.py) under checks/guard.py (which stops any socket, child
# process or exec), games_gone.py's selftest under the guard, q106sum.py on synthetic sets built from
# earlier gates' real data (checks/mksyn.py, good and with seven planted faults), and every box step
# printed instead of taken (DRY_STATE=0100|0104 picks the box state to plan for, DRY_OUT the scratch
# folder). tests/python/test_icd0106q_gate.py runs this file with python3 replaced by a recorder.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
exec 7>&1 8>&2   # the gate's own output: a trap writes here, whatever the interrupted step's redirection
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0106q
EV=voodoo-cleanroom/vcr-kmd/evidence
DA=$PWD/$EV/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
DB=$PWD/$E/opengl32_retail_v0.1.106-quality_7cc87709.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
TS=$PWD/$EV/perf_1219/trilin/trishot.py
XSHOT=$PWD/$EV/perf_1221/icd0105_xstrips/xshot.py
FC=$EV/perf_1220/trilist/framecmp.py
UG=$EV/perf_1220/ubcolor/gate
TG=$EV/perf_1220/trilist/gate
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
GUARD=$E/checks/guard.py
HOST=192.168.1.124
DRY=${DRY_RUN:-0}
for f in "$DA:c8a1f86d" "$DB:7cc87709" "$D100:aa5b20e2"; do
  [ "$(md5sum < "${f%:*}" | cut -c1-8)" = "${f##*:}" ] || { echo "!!! ${f%:*} is not ${f##*:}"; exit 1; }
done
for f in $TS $XSHOT $FC $UG/icdlog.py $TG/box_state.py $RESTORE $GUARD $E/q106sum.py $E/checks/icdpick.py \
         $E/checks/mksyn.py $E/games_gone.py scripts/fleet/deployhold.py scripts/benchmarks/v56k_aa_round.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
# run_step needs both: a step in its own session, with SIGINT at its default (an asynchronous child of
# a non-interactive shell starts with SIGINT ignored, and Python then never installs its handler)
command -v setsid > /dev/null && env --default-signal=INT true 2> /dev/null \
  || { echo "!!! setsid or env --default-signal is missing here - not run"; exit 1; }
STOP_WAIT=${GATE_STOP_WAIT:-180}      # tests shorten both waits
RETRY_WAIT=${GATE_RETRY_WAIT:-60}
ROUNDS="main_a1 d3_a1 tse_a1 main_b d3_b tse_b main_a2 d3_a2 tse_a2"
for r in $ROUNDS; do [ -f $E/cells_$r.json ] || { echo "!!! $E/cells_$r.json is missing - not run"; exit 1; }; done
arm_dll() { case $1 in A) echo $DA;; B) echo $DB;; esac; }
arm_md5() { case $1 in A) echo c8a1f86d;; B) echo 7cc87709;; esac; }
arm_tag() { case $1 in A) echo 0.1.104;; B) echo 0.1.106-quality;; esac; }
echo "start $(date +%H:%M:%S)$([ "$DRY" = 1 ] && echo ' - DRY RUN: nothing below talks to the box')"

# ---- the box as found: which of the two known states, so which ICD goes back at the end ----
if [ "$DRY" = 1 ]; then
  STATE=${DRY_STATE:-0104}
  DRYDIR=${DRY_OUT:-$(mktemp -d)}
  mkdir -p "$DRYDIR" || exit 1
  export PYTHONDONTWRITEBYTECODE=1
  echo "DRY (not run): python3 $TG/box_state.py [--glide 877684c2 --icd c8a1f86d] > $E/box_state_before.txt"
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
  0104) ICD=$DA; ICDW=c8a1f86d; SYSG=877684c2; BS="--glide 877684c2 --icd c8a1f86d";;
  *) echo "!!! DRY_STATE must be 0100 or 0104"; exit 1;;
esac
echo "box state $STATE: system32 glide3x $SYSG (both arms run over it; never written here), ICD $ICDW (put back at the end)"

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
  run_step python3 scripts/fleet/deployhold.py release $HOST || echo "!!! deployhold release rc=$?"
  exit $rc
}
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): python3 scripts/fleet/deployhold.py hold $HOST 300 ...  + traps: EXIT puts the box back" \
       "unless the end path did (games_gone.py; restore_icd.py --icd $(basename $ICD) --want $ICDW --local;" \
       "box_state.py${BS:+ $BS}) and releases the hold; INT/TERM/HUP/USR1/USR2/ALRM stop the running step with SIGINT first" \
       "(any other signal bash ends on: the EXIT trap does, then bash ends with it)"
else
  python3 scripts/fleet/deployhold.py hold $HOST 300 "ICD 0.1.106-quality gate (perf_1222/icd0106q/run_gate.sh)" || exit 1
  trap on_exit EXIT
  trap 'on_signal INT 130' INT
  trap 'on_signal TERM 143' TERM
  trap 'on_signal HUP 129' HUP
  trap 'on_signal USR1 138' USR1     # untrapped, these three would end bash through the EXIT trap
  trap 'on_signal USR2 140' USR2     # without stopping the step first - and, during that trap's
  trap 'on_signal ALRM 142' ALRM     # own put-back, end bash outright (measured, bash 5.3)
fi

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
  else
    echo "DRY $what: ok${want:+ - $n bench runs = $want cells}, nothing left the process"
  fi
}
fetch() {   # fetch <local log>: C:\retrogl.log now, never an older copy left from an earlier run
  rm -f "$1"
  run_step python3 $UG/icdlog.py fetch "$1" > /dev/null 2>&1 || echo "!!! icdlog fetch $(basename "$1")"
  [ -f "$1" ] && echo "  $(basename "$1"): $(grep -a -c 'DllMain PROCESS_ATTACH' "$1") process(es)," \
    "$(wc -l < "$1") lines, $(grep -a -c 'lodbias:' "$1") 'lodbias:' line(s)"
}
round() {   # round <name> <arm> [--no-reboot]; returns the round's exit status
  local name=$1 arm=$2 rc=0; shift 2
  local dll; dll=$(arm_dll $arm)
  echo "== round_$name $(date +%H:%M:%S): arm $arm, V56K_CLEANROOM_ICD=$(basename $dll) ($(arm_md5 $arm))${1:+ $*}"
  if [ "$DRY" = 1 ]; then
    V56K_CLEANROOM_ICD=$dll python3 $GUARD $E/checks/icdpick.py $(arm_md5 $arm) $(arm_tag $arm) > $DRYDIR/$name.pick 2>&1
    rc=$?
    sed 's/^/  /' $DRYDIR/$name.pick | head -3
    dry_check "$name ICD choice" $DRYDIR/$name.pick $rc
    V56K_CLEANROOM_ICD=$dll python3 $GUARD scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots \
      --cell-timeout 2400 --cells-file $E/cells_$name.json --outdir $DRYDIR/round_$name "$@" --dry-run \
      > $DRYDIR/round_$name.plan 2>&1
    rc=$?
    dry_check "round_$name plan" $DRYDIR/round_$name.plan $rc \
      "$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))))" $E/cells_$name.json)"
    echo "DRY (not run): icdlog.py clear; the round; icdlog.py fetch $E/icdlog_$name.log"
    return 0
  fi
  run_step python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear ($name)"
  run_step V56K_CLEANROOM_ICD=$dll python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots \
    --cell-timeout 2400 --cells-file $E/cells_$name.json --outdir $E/round_$name "$@" > $E/round_$name.log 2>&1 \
    || { rc=$?; echo "!!! round $name rc=$rc"; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|PREFLIGHT" $E/round_$name.log
  fetch $E/icdlog_$name.log
  return $rc
}
sysicd() {   # sysicd <arm>: the arm as the SYSTEM ICD (TSE stages none), read back
  local dll; dll=$(arm_dll $1)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $RESTORE --icd $(basename $dll) --want $(arm_md5 $1)"
    return 0
  fi
  run_step python3 $RESTORE --icd $dll --want $(arm_md5 $1)
}
shot() {   # shot <label> <arm> <title> <depth> [trishot args...]: one frozen frame, with its own ICD log
  local label=$1 arm=$2 title=$3 depth=$4; shift 4
  local dll; dll=$(arm_dll $arm)
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): icdlog clear; V56K_CLEANROOM_ICD=$(basename $dll) TRISHOT_DIR=$E/shots python3 xshot.py" \
         "trishot.py $label --title $title --depth $depth $* --lane retrogl --at 300; icdlog fetch icdlog_shot_$label.log"
    return 0
  fi
  rm -rf "$E/shots/$label"
  run_step python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear (shot $label)"
  run_step V56K_CLEANROOM_ICD=$dll TRISHOT_DIR=$PWD/$E/shots python3 $XSHOT $TS $label --title $title \
    --depth $depth "$@" --lane retrogl --at 300 > $E/trishot_$label.log 2>&1 || echo "!!! trishot $label rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$label.log | head -3
  fetch $E/icdlog_shot_$label.log
}

# A round that does not finish (refused reboot, preflight, a frozen or wedged board) ends the gate:
# every later round runs in this boot (--no-reboot), and a wedged board must be rebooted before
# anything else is launched. The box is still put back and checked (put_back, below).
ok=1 fail=0
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the gate is skipped"; }
round main_a1 A || stop "round main_a1 (the gate's clean cfg 5 boot) did not finish"
for step in "d3_a1 A" "tse_a1 A" "main_b B" "d3_b B" "tse_b B" "main_a2 A" "d3_a2 A" "tse_a2 A"; do
  [ $ok = 1 ] || break
  set -- $step
  if [ "${1#tse}" != "$1" ]; then
    sysicd $2 || { stop "the $2 ICD could not be installed as the system ICD for round $1"; break; }
  fi
  round $1 $2 --no-reboot || stop "round $1 did not finish"
done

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
  # earlier gates' comparison, for continuity (its flip-row test is on the LUMA of the difference, so
  # a row that changed only in blue by a few steps counts as stable: README.md); q106sum.py decides
  PAIRS="q3a32 q3b32  q3a32 q3a32r  q3a16 q3b16  q3a16 q3a16r  rta16 rtb16  rta16 rta16r  q3a32 q3a32L  q3a32L q3b32L"
  if [ "$DRY" = 1 ]; then
    X=$EV/perf_1221/icd0105_xstrips/shots
    python3 $GUARD $FC $X q3o32 q3x32  q3o32 q3o32b > $DRYDIR/framecmp.txt 2>&1
    rc=$?
    sed 's/^/  /' $DRYDIR/framecmp.txt | head -2
    dry_check "framecmp.py on the xstrips gate's real frames" $DRYDIR/framecmp.txt $rc
    echo "DRY (not run): python3 $FC $E/shots $PAIRS > $E/framecmp.txt"
  else
    python3 $FC $E/shots $PAIRS > $E/framecmp.txt 2>&1 || echo "!!! framecmp rc=$?"
    cat $E/framecmp.txt
  fi
fi

# ---- the box as found, then the table ----
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): put_back - python3 $E/games_gone.py --host $HOST (wait, WM_CLOSE, never forced);" \
       "python3 $RESTORE --icd $(basename $ICD) --want $ICDW --local (up to 3 tries);" \
       "python3 $TG/box_state.py${BS:+ $BS} > $E/box_state_after.txt; then CLEANED=1"
  python3 $GUARD $E/games_gone.py --selftest > $DRYDIR/games_gone_selftest.txt 2>&1
  rc=$?
  grep -E "^SELFTEST" $DRYDIR/games_gone_selftest.txt | sed 's/^/  /'
  grep -q "^SELFTEST ok" $DRYDIR/games_gone_selftest.txt || rc=1
  dry_check "games_gone.py --selftest (every wait/close decision, simulated box)" $DRYDIR/games_gone_selftest.txt $rc
  python3 $GUARD $E/checks/mksyn.py $DRYDIR/syn_good good > $DRYDIR/mksyn_good.txt 2>&1 \
    && python3 $GUARD $E/q106sum.py $DRYDIR/syn_good --glide d2c099dc > $DRYDIR/q106sum_good.txt 2>&1
  rc=$?
  grep -E "^  (Quake|RtCW|CONTROL|I4)|^PROBLEMS" $DRYDIR/q106sum_good.txt | cut -c1-200
  dry_check "q106sum.py on a synthetic good set (exit 0 wanted)" $DRYDIR/q106sum_good.txt $rc
  python3 $GUARD $E/checks/mksyn.py $DRYDIR/syn_faults faults > $DRYDIR/mksyn_faults.txt 2>&1 \
    && python3 $GUARD $E/q106sum.py $DRYDIR/syn_faults --glide d2c099dc > $DRYDIR/q106sum_faults.txt 2>&1
  rc=$?
  grep "!!!" $DRYDIR/q106sum_faults.txt | cut -c1-200
  n=$(grep -c "!!!" $DRYDIR/q106sum_faults.txt)
  if [ $rc = 1 ] && [ "$n" = 7 ] && grep -q "GUARD: nothing tried to leave the process (rc 1)" $DRYDIR/q106sum_faults.txt; then
    echo "DRY: q106sum.py reports all seven planted faults and exits 1"
  else
    echo "!!! DRY: q106sum.py on the planted faults: rc $rc, $n problem line(s) of 7"; DRYBAD=1
  fi
  for f in $UG/icdlog.py $TG/box_state.py $RESTORE scripts/fleet/deployhold.py $FC $TS $XSHOT; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; DRYBAD=1; }
  done
  echo "DRY (not run): python3 $E/q106sum.py $E --glide $SYSG > $E/q106sum.txt"
  echo "DRY (not run): the EXIT trap - python3 scripts/fleet/deployhold.py release $HOST"
  echo "DRY RESULT: $([ $DRYBAD = 0 ] && echo 'every step planned, nothing talked to the box' || echo 'PROBLEMS above')"
  echo "done $(date +%H:%M:%S)"
  exit $DRYBAD
fi
# the box as found BEFORE the gate is marked clean: a signal now is reported and ignored, and an
# ending here leaves CLEANED at 0, so the EXIT trap puts the box back itself
quiet_signals
put_back || fail=1
CLEANED=1
python3 $E/q106sum.py $E --glide $SYSG > $E/q106sum.txt 2>&1 || { echo "!!! q106sum: a required result is missing or wrong"; fail=1; }
cat $E/q106sum.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
