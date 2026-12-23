#!/bin/bash
# ICD 0.1.105 on .124 (V5 6000, clean-room lane, written 2026-12-22, NOT RUN): the gate's two missing verdicts
# - Counter-Strike 1.6 1024x768x32 and RtCW 1024x768x16 - in a clean boot, then a diagnosis of Counter-Strike's
# slowdown after Serious Sam TSE. README.md here has the why, the plan and how to read summary.txt.
#
# GOAL A, boot 1 (this step's clean cfg 5 boot, made by sys_105a's safe-reboot through v56k_aa_round.py; nothing
# killable runs before goal A ends in it - no TSE, no DOOM 3):
#   sys_105a  reboot     0.1.105 as the system ICD (restore_icd.py)  cs_warm..cs_warm5 cs_r1 cs_r2           7 CS
#   sys_104   same boot  0.1.104 as the system ICD                   cs_warm..cs_warm5 cs_o1..cs_o4          9 CS
#   sys_105b  same boot  0.1.105 as the system ICD                   cs_warm..cs_warm5 cs_r3 cs_r4           7 CS
#   rt_105a   same boot  0.1.105, staged by the rtcw lane            the gate's rt16_warm rt16_r1 rt16_r2    3 RtCW
#   rt_104    same boot  0.1.104 (V56K_ALLOW_ICD_DOWNGRADE=1)        rt16_warm rt16_o1..rt16_o4              5 RtCW
#   rt_105b   same boot  0.1.105                                     rt16_warm rt16_r3 rt16_r4               3 RtCW
#   The RtCW cells are the gate's own (rtcssum.py --plan compares them entry for entry): RETROGL_PROF frame
#   records on the timed runs, fetched after each round into prof/ for the demo-body fps.
# GOAL B, on 0.1.105 as the system ICD (restore_icd.py, a read-back when it is there already):
#   boot 1, continuing: snapshot S0 - b1_pre (5 CS warm-ups + cs_pre1..3) - S0T - b1_tse (ONE TSE cell, the
#     bench's normal 10 s close) - S1 - b1_post (5 CS: cs_post1_warm, cs_post2..5, all measured) - S2
#   boot 2, the control (b2_pre's safe-reboot): b2_pre - C0T - b2_tse (ONE TSE cell with FX_GLIDE_STATS set, so
#     the bench gives it 60 s to exit; nothing in this stack reads the variable) - C1 - b2_post - C2
#   A snapshot (snap.py) is read-only and taken only while no game runs. S0T and C0T are additions to the
#   asked-for S0/S1/S2 and the control's two.
# Our h5 Glide 094i (877684c2) beside every game (V56K_CLEANROOM_GLIDE); system32 keeps its own. Every round is
# v56k_aa_round.py --cfg 5 (no AA), never a bare REBOOT. A round that does not finish stops the step - no
# further launch - and a frozen box (exit 6) or a wedged board (exit 10 with THE BOARD IS WEDGED) is said. A
# snapshot that finds the agent dead or a game running stops it too.
# The box is put back as found (box_state.py, local_glides.py: the baseline found at the start, 0.1.100 + 094g
# or 0.1.104 + 094i), also from the EXIT trap; the step's deployhold is released by its holder name only; all
# twelve catchable terminating signals are trapped and quieted for the put-back. Then rtcssum.py writes
# summary.txt: goal A judged by the gate's own gatesum.py, the full 0.1.105 verdict line, and the DIAGNOSIS.
# About 80 minutes (README.md, "Time"). Exit 1 when a round did not finish, the box was not put back as
# found, or the full 0.1.105 verdict is not PASS.
#
# DRY_RUN=1: no box contact at all. The local checks run; every box step is printed "DRY (not run): ...";
# every round is planned by v56k_aa_round.py --dry-run, and snap.py and rtcssum.py by --plan, each under
# guard.py (which refuses any socket or child process); outputs go to DRY_OUT (default a mktemp folder),
# nothing is written into this folder, and no hold is taken.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0105_rtcs
EV=voodoo-cleanroom/vcr-kmd/evidence
G=$EV/perf_1221/icd0105
D105=$PWD/$G/opengl32_retail_v0.1.105_a73eb2b5.dll
D104=$PWD/$EV/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
G094I=$PWD/$EV/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
UG=$EV/perf_1220/ubcolor/gate
TG=$EV/perf_1220/trilist/gate
LG=$EV/perf_1221/glide094i/local_glides.py
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
GUARD=$EV/perf_1221/glide094j_copyplan/checks/guard.py
D3REDO=$EV/perf_1222/icd0105_d3redo/summary.txt
HOST=192.168.1.124
# the states the box may be in when this runs, and is put back to: "<ICD dll> <its md5> <system32 Glide md5>"
BASE_A="$D100 aa5b20e2 d2c099dc"    # as the gate leaves it when it found it so
BASE_B="$D104 c8a1f86d 877684c2"    # ../../perf_1221/deploy0104's
HOLDBY="icd0105_rtcs/run_gate.sh pid $$"
HOLDWHY="ICD 0.1.105: CS and RtCW verdicts, then the CS slowdown diagnosis (icd0105_rtcs/run_gate.sh)"
ROUNDS="sys_105a sys_104 sys_105b rt_105a rt_104 rt_105b b1_pre b1_tse b1_post b2_pre b2_tse b2_post"
SNAPS="S0 S0T S1 S2 C0T C1 C2"
DRY=${DRY_RUN:-0}
export PYTHONDONTWRITEBYTECODE=1    # no bytecode lands in another step's folder, scripts/ or tools/

md5is() { [ "$(md5sum < "$1" | cut -c1-8)" = "$2" ] || { echo "!!! $1 is not $2 - not run"; exit 1; }; }
md5is "$D105" a73eb2b5
md5is "$D104" c8a1f86d
md5is "$D100" aa5b20e2
md5is "$G094I" 877684c2
grep -a -q -F "[voodoo-cleanroom 0.1.105]" "$D105" || { echo "!!! $D105 does not name 0.1.105 - not run"; exit 1; }
grep -a -q -F "[voodoo-cleanroom 0.1.104]" "$D104" || { echo "!!! $D104 does not name 0.1.104 - not run"; exit 1; }
for f in $UG/icdlog.py $TG/box_state.py $LG $RESTORE $GUARD scripts/benchmarks/v56k_aa_round.py \
         scripts/fleet/deployhold.py $G/gatebox.py $G/gatesum.py $E/snap.py $E/rtcssum.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
for r in $ROUNDS; do
  [ -f $E/cells_$r.json ] || { echo "!!! $E/cells_$r.json is missing - not run"; exit 1; }
done
[ -f $D3REDO ] || echo "!!! $D3REDO is not there: the full 0.1.105 verdict line will say NOT PASSED (it builds on its 14 PASS)"

if [ "$DRY" = 1 ]; then
  OUT=${DRY_OUT:-$(mktemp -d)}
  mkdir -p "$OUT"
  echo "DRY RUN: no box contact; outputs in $OUT; nothing is written into $E"
  python3 $GUARD $E/rtcssum.py --plan $PWD/$E > $OUT/plan.txt 2>&1 \
    && grep -q "GUARD: nothing tried to leave the process (rc 0)" $OUT/plan.txt \
    || { cat $OUT/plan.txt; echo "!!! rtcssum.py --plan: the cells files are not the plan, or it reached out - not run"; exit 1; }
  grep -h "^PLAN" $OUT/plan.txt
  python3 $GUARD $E/snap.py --plan > $OUT/snap_plan.txt 2>&1 \
    && grep -q "GUARD: nothing tried to leave the process (rc 0)" $OUT/snap_plan.txt \
    || { cat $OUT/snap_plan.txt; echo "!!! snap.py --plan failed, or it reached out - not run"; exit 1; }
  grep -h "^SNAP PLAN" $OUT/snap_plan.txt
else
  OUT=$E
  python3 $E/rtcssum.py --plan $PWD/$E || { echo "!!! the cells files are not this step's plan - not run"; exit 1; }
  for x in $E/round_* $E/snap_* $E/prof $E/prof_*.txt $E/summary.txt $E/rtcssum.log $E/icdlog_*.log \
           $E/box_state_*.txt $E/local_glides_*.txt $E/glides_after.txt; do
    [ -e "$x" ] && { echo "!!! $x is from an earlier run of this step - move it aside (it is evidence) - not run"; exit 1; }
  done
fi

START=$(date +%H:%M:%S)
echo "start $START"
FOUND_DLL= FOUND_ICD= FOUND_GLIDE=
if [ "$DRY" = 1 ]; then
  echo "DRY (not run): box_state.py against $BASE_A / $BASE_B (which baseline .124 is in); local_glides.py;"
  echo "DRY (not run):   gatebox.py hold --by \"$HOLDBY\" 240"
else
  : > $E/box_state_before.txt
  for base in "$BASE_A" "$BASE_B"; do   # read-only: which baseline is the box in?
    read -r dll icd glide <<< "$base"
    echo "== baseline ICD $icd, system32 Glide $glide:" >> $E/box_state_before.txt
    if python3 $TG/box_state.py --glide $glide --icd $icd >> $E/box_state_before.txt 2>&1; then
      FOUND_DLL=$dll FOUND_ICD=$icd FOUND_GLIDE=$glide
      break
    fi
  done
  if [ -z "$FOUND_ICD" ]; then
    cat $E/box_state_before.txt
    echo "!!! .124 is in neither baseline (0.1.100 + 094g, or 0.1.104 + 094i), or could not be read - not run"
    exit 1
  fi
  echo "BASELINE: ICD $FOUND_ICD everywhere, system32 Glide $FOUND_GLIDE - put back at the end" >> $E/box_state_before.txt
  cat $E/box_state_before.txt
  python3 $LG > $E/local_glides_before.txt 2>&1 \
    || { cat $E/local_glides_before.txt; echo "!!! a glide3x.dll is already beside a game - not run"; exit 1; }
  cat $E/local_glides_before.txt
  python3 $G/gatebox.py hold --by "$HOLDBY" 240 "$HOLDWHY" \
    || { echo "!!! .124 could not be held off autodeploy for this step - not run"; exit 1; }
fi

fail=0 ok=1 restored=0 planned=0
exec 7>&1 8>&2   # the step's own output: a trap writes here, whatever the interrupted command's redirection
quiet_signals() {   # from the put-back on, a signal only says it came - PIPE and XFSZ not even that: a message
                    # about either could raise it again (the log's reader gone, a file-size limit)
  trap 'echo "!!! a signal came while the box is being put back - ignored (SIGKILL would stop this, and leave the box as it is)" >&7' INT TERM HUP QUIT USR1 USR2 ALRM XCPU VTALRM PROF
  trap '' PIPE XFSZ
}
restore() {   # put the box back as found, once; from the end of the script or the EXIT trap
  [ $restored = 1 ] && return 0
  quiet_signals   # before the flag: no signal can end bash between here and the put-back's last line
  restored=1
  echo "restore $(date +%H:%M:%S)"
  python3 $G/gatebox.py hold --by "$HOLDBY" 30 "$HOLDWHY - putting the box back" \
    || echo "!!! the step's hold could not be refreshed for the restore (it goes on)"
  python3 $G/gatebox.py glides --clean > $E/glides_after.txt 2>&1 || fail=1
  cat $E/glides_after.txt
  if ! python3 $RESTORE --icd $FOUND_DLL --want $FOUND_ICD --local; then
    echo "!!! $FOUND_ICD is NOT back on .124 - once no game runs there:"
    echo "!!!   python3 $RESTORE --icd $FOUND_DLL --want $FOUND_ICD --local"
    fail=1
  fi
  python3 $TG/box_state.py --glide $FOUND_GLIDE --icd $FOUND_ICD > $E/box_state_after.txt 2>&1 \
    || { echo "!!! .124 is NOT as this step found it"; fail=1; }
  cat $E/box_state_after.txt
  python3 $LG > $E/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; fail=1; }
  cat $E/local_glides_after.txt
}
on_signal() {   # on_signal <SIG> <exit status>: said, then exit - the EXIT trap puts the box back
  exec 1>&7 2>&8
  quiet_signals
  echo "!!! SIG$1 at $(date +%H:%M:%S) - ending the step (a round already running finishes first: bash runs a"
  echo "!!! trap only once its foreground command has ended; to stop sooner, SIGINT that round's python)"
  exit $2
}
if [ "$DRY" != 1 ]; then
  # all twelve (retro-3dfx FINDINGS 2026-12-22 15:45, measured on bash 5.3): untrapped, bash IGNORES a QUIT
  # and a PROF ends it at once with no EXIT trap; the rest end it through the EXIT trap, where a second one
  # would end it mid-put-back unless the put-back has quieted them (restore and on_signal do, first)
  trap 'restore; python3 $G/gatebox.py release --by "$HOLDBY"' EXIT
  trap 'on_signal INT 130' INT
  trap 'on_signal TERM 143' TERM
  trap 'on_signal HUP 129' HUP
  trap 'on_signal QUIT 131' QUIT
  trap 'on_signal USR1 138' USR1
  trap 'on_signal USR2 140' USR2
  trap 'on_signal ALRM 142' ALRM
  trap 'on_signal PIPE 141' PIPE
  trap 'on_signal XCPU 152' XCPU
  trap 'on_signal XFSZ 153' XFSZ
  trap 'on_signal VTALRM 154' VTALRM
  trap 'on_signal PROF 155' PROF
fi
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the step is skipped (no further launch)"; }
step() {   # step <name>: false once the step has stopped; else the step's hold, 240 min from now
  [ $ok = 1 ] || return 1
  [ "$DRY" = 1 ] && return 0
  local out
  out=$(python3 $G/gatebox.py hold --by "$HOLDBY" 240 "$HOLDWHY" 2>&1) \
    || { echo "$out"; stop "the step's autodeploy hold could not be refreshed before $1"; return 1; }
}
box() {   # box <command...>: a command that talks to .124 - run, or under DRY_RUN=1 only said
  if [ "$DRY" = 1 ]; then echo "DRY (not run): $*"; return 0; fi
  "$@"
}
rcwhy() {   # rcwhy <v56k_aa_round exit> <its log>: what the exit means
  case $1 in
    2) echo "safe-reboot refused (activation, or the PXE boot hold could not be armed)" ;;
    3) echo "the box did not come back after the reboot" ;;
    4) echo "its preflight refused (a Glide program running, or the box not as expected)" ;;
    6) echo "THE BOX STOPPED ANSWERING after a cell - it has probably FROZEN (it needs its power cut)" ;;
    7) echo "SliAALive stayed 1 with no Glide program running" ;;
    10) if grep -q "THE BOARD IS WEDGED" "$2" 2>/dev/null; then echo "THE BOARD IS WEDGED (v56k_bench's board check)"
        else echo "a cell failed and stopped the round"; fi ;;
    11) echo "a GAMESYNC is running on the box" ;;
    *) echo "exit $1" ;;
  esac
}
round() {   # round <name> <reboot|same-boot> [env assignment...]; returns the round's exit status
  local name=$1 boot=$2 rc=0; shift 2
  local nr=--no-reboot; [ "$boot" = reboot ] && nr=
  echo "round $name $(date +%H:%M:%S)"
  if [ "$DRY" = 1 ]; then
    env "$@" python3 $GUARD scripts/benchmarks/v56k_aa_round.py --dry-run --host $HOST --cfg 5 $nr --no-shots \
      --cell-timeout 2400 --cells-file $E/cells_$name.json --outdir $OUT/round_$name > $OUT/round_$name.log 2>&1 \
      || rc=$?
    local want got
    want=$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))))" $E/cells_$name.json)
    got=$(grep -c "v56k_bench.py --host $HOST " $OUT/round_$name.log)
    if [ $rc = 0 ] && [ "$got" = "$want" ] && grep -q "GUARD: nothing tried to leave the process (rc 0)" $OUT/round_$name.log; then
      planned=$((planned + 1))
      echo "DRY (planned, not run): round $name - $got cell(s), ${nr:-with its safe-reboot}${@:+, env $*}"
    else
      cat $OUT/round_$name.log
      [ $rc = 0 ] && rc=1
      echo "!!! DRY: round $name was not planned cleanly (exit $rc, $got of $want cells)"
    fi
    return $rc
  fi
  env "$@" python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr --no-shots \
    --cell-timeout 2400 --cells-file $E/cells_$name.json --outdir $E/round_$name > $E/round_$name.log 2>&1 \
    || { rc=$?; echo "!!! round $name rc=$rc: $(rcwhy $rc $E/round_$name.log)"; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE-killed|hung-unkillable|WEDGED|frozen" $E/round_$name.log
  return $rc
}
switches() {   # switches <icd log>: its processes and the 0.1.105 switch lines they printed
  grep -a -c "DllMain PROCESS_ATTACH" "$1" | sed 's/^/  processes: /'
  grep -a -c "DllMain PROCESS_DETACH" "$1" | sed 's/^/  exits: /'
  grep -a -E "^(texround|d3palsse|compact2|ubcolor): RETROGL_[A-Z0-9]+=[0-9]" "$1" | cut -c1-90 | sort | uniq -c
}
fetch() {   # fetch <round>: C:\retrogl.log into icdlog_<round>.log, never an older copy left from an earlier run
  local f=$OUT/icdlog_$1.log
  [ "$DRY" = 1 ] && { echo "DRY (not run): python3 $UG/icdlog.py fetch $f"; return 0; }
  rm -f "$f"
  python3 $UG/icdlog.py fetch "$f" > /dev/null || echo "!!! icdlog fetch $(basename "$f")"
  [ -f "$f" ] && { echo "$(basename "$f"):"; switches "$f"; }
}
clearlog() {   # clearlog <round>: C:\retrogl.log emptied, so the round's fetch holds that round's processes only
  [ "$DRY" = 1 ] && { echo "DRY (not run): python3 $UG/icdlog.py clear"; return 0; }
  python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear ($1)"
}
prof() {   # prof <round>: that round's profiles off the box into prof/ (and deleted there)
  [ "$DRY" = 1 ] && { echo "DRY (not run): python3 $G/gatebox.py proffetch $OUT/prof $E/cells_$1.json"; return 0; }
  python3 $G/gatebox.py proffetch $E/prof $E/cells_$1.json > $E/prof_$1.txt 2>&1 \
    || echo "!!! profiles of round $1: see prof_$1.txt"
  grep -h "!!!" $E/prof_$1.txt | head -4
}
sysicd() {   # sysicd <dll> <md5 prefix>: that build as the system ICD (restore_icd.py reads it back)
  box python3 $RESTORE --icd $1 --want $2 || { stop "the $2 build could not be installed as the system ICD"; return 1; }
}
sysround() {   # sysround <round> <reboot|same-boot> <dll> <md5 prefix>: Counter-Strike on that system ICD
  step $1 || return 0
  sysicd $3 $4 || return 0
  clearlog $1
  round $1 $2 || stop "round $1 did not finish ($(rcwhy $? $OUT/round_$1.log))"
  fetch $1
}
rtround() {   # rtround <round> [env assignment...]: RtCW; the rtcw lane stages the system ICD itself
  local name=$1; shift
  step $name || return 0
  clearlog $name
  round $name same-boot "$@" || stop "round $name did not finish ($(rcwhy $? $OUT/round_$name.log))"
  fetch $name
  prof $name
}
bround() {   # bround <round> <reboot|same-boot>: a goal-B round on the system ICD (0.1.105), with its ICD log
  step $1 || return 0
  clearlog $1
  round $1 $2 || stop "round $1 did not finish ($(rcwhy $? $OUT/round_$1.log))"
  fetch $1
}
snapshot() {   # snapshot <tag>: snap.py into snap_<tag>/; exit 1 (an item unreadable) goes on, any other stops
  step "snapshot $1" || return 0
  [ "$DRY" = 1 ] && { echo "DRY (not run): python3 $E/snap.py $OUT/snap_$1 $1 --host $HOST"; return 0; }
  local rc=0
  echo "snapshot $1 $(date +%H:%M:%S)"
  python3 $E/snap.py $E/snap_$1 $1 --host $HOST || rc=$?
  case $rc in
    0) ;;
    1) echo "!!! snapshot $1: an item could not be read (snap_$1/snap.json) - going on" ;;
    2) stop "snapshot $1: the agent did not answer - the box may have FROZEN" ;;
    3) stop "snapshot $1: a game is running, or PROCLIST could not say (snap_$1/snap.json)" ;;
    *) stop "snapshot $1 exit $rc (snap_$1/snap.json)" ;;
  esac
}

# the RtCW runs' profiles are named after their cells (the gate's names): none may be left from an earlier
# run, or it would pass for this one's
step profclear && { box python3 $G/gatebox.py profclear $E/cells_rt_105a.json $E/cells_rt_104.json \
  $E/cells_rt_105b.json || stop "old profiles could not be cleared off the box"; }
export V56K_CLEANROOM_GLIDE=$G094I

# GOAL A - boot 1: Counter-Strike first (no title that can be force-killed runs before it), then RtCW
sysround sys_105a reboot $D105 a73eb2b5
sysround sys_104 same-boot $D104 c8a1f86d
sysround sys_105b same-boot $D105 a73eb2b5
rtround rt_105a V56K_CLEANROOM_ICD=$D105
rtround rt_104 V56K_CLEANROOM_ICD=$D104 V56K_ALLOW_ICD_DOWNGRADE=1
rtround rt_105b V56K_CLEANROOM_ICD=$D105

# GOAL B - boot 1, continuing: Counter-Strike around ONE TSE run with the bench's normal close
step "goal B, boot 1" && sysicd $D105 a73eb2b5
snapshot S0
bround b1_pre same-boot
snapshot S0T
bround b1_tse same-boot
snapshot S1
bround b1_post same-boot
snapshot S2
# GOAL B - boot 2, the control: the same around ONE TSE run given 60 s to exit
step "goal B, boot 2" && sysicd $D105 a73eb2b5
bround b2_pre reboot
snapshot C0T
bround b2_tse same-boot
snapshot C1
bround b2_post same-boot
snapshot C2

if [ "$DRY" = 1 ]; then
  echo "DRY (not run): the put-back - gatebox.py glides --clean; restore_icd.py --icd <the baseline found> --local;"
  echo "DRY (not run):   box_state.py; local_glides.py; gatebox.py release --by \"$HOLDBY\""
  echo "DRY (not run): python3 $E/rtcssum.py $PWD/$E (summary.txt, the full 0.1.105 verdict, the DIAGNOSIS)"
  n=$(echo $ROUNDS | wc -w)
  if [ $ok = 1 ] && [ $planned = $n ]; then
    echo "DRY RUN OK: $planned of $n rounds planned, $(echo $SNAPS | wc -w) snapshots, no box contact (outputs in $OUT)"
    exit 0
  fi
  echo "!!! DRY RUN: $planned of $n rounds planned"
  exit 1
fi

restore
python3 $E/rtcssum.py $PWD/$E > $E/rtcssum.log 2>&1 \
  || { echo "!!! rtcssum.py: the full ICD 0.1.105 verdict is not PASS (summary.txt)"; fail=1; }
cat $E/summary.txt 2>/dev/null || cat $E/rtcssum.log
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
