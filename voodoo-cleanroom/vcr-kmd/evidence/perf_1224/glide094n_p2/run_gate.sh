#!/bin/bash
# The shadow command FIFO's P2 step on .124 (V5 6000, 4 chips, vcr-kmd; clean-room lane, OUR h5 Glide 3).
# Written 2026-12-24, host-tested only - UNARMED: THIS SCRIPT DOES NOTHING until a file named READY exists in its
# folder (the coordinator writes it after review); without one it says so and exits 0, touching nothing. It never
# runs while another holder holds .124: its first step is gatebox.py hold (a host file, no box contact), which exits
# 3 on another job's live hold, and the step stops there before it opens an agent connection. README.md here has the why, the plan, the judges and how to read summary.txt.
#
# THE BUILD. glide3x_h5_094n_p2_c_415b3dda.dll (beside this script, not committed; archived in
# ~/.retro-fleet/v5-builds/glide094n/) = 094m (7b4d28e) + the shadow FIFO's P2 (185e733, + 6d23793's log fields: FX_GLIDE_SHADOWFIFO=1,
# the trickle at Glide's own room checks, every copy ending on a packet end, no fence per slice), fork
# voidsstr/retro3dfx-glide branch retro3dfx-094n-trickle, the C triangle setup (BUILT_FROM.txt). ONE Glide for every
# cell, staged BESIDE each game by the lanes (V56K_CLEANROOM_GLIDE); system32 is never written. The ICD is the
# box's own, as box_state.py finds it - and the lanes stage those same bytes.
# THE ARMS are each cell's own process environment (v56k_bench --env), ABBA pair by pair (mkcells.py):
#   m0  FX_GLIDE_SHADOWFIFO=0   off - said explicitly, so no value in a Glide key can arm it
#   m1  FX_GLIDE_SHADOWFIFO=1   the shadow and the trickle (P2); the defaults (L 940, BW 230, slice 896, cap 16 KB,
#                               the aliased mirror) except Unreal Gold: ALIAS=0 CAP=0x40000 in both of its arms
# and every cell FX_GLIDE_SHADOWFIFO_LOG=C:\RETRO_AGENT\cr\sf_<cell>.log, which the DLL writes only when the switch
# asks for the shadow: sfstep.py judge reads it to prove each arm ran (a v2 line, mode=1, armed, its knobs, a
# measured TSC, at least one trickle copy) and that no off cell armed. sfstep.py regcheck reads first (REGREAD,
# read-only) that no FX_GLIDE_SHADOWFIFO* value is stored where Glide or a reboot's environment would hand it on.
# THE ROUNDS, v56k_aa_round.py --cfg 5 (4 chips, no AA) --stop-on-cell-failure in ONE clean boot (rt's
# safe-reboot), the speed titles first and the titles a close can force last:
#   rt   reboot     RtCW 1024x768x16 (rtcw:allours, 094k's cvars)       warm + 5 pairs              11 cells
#   q3   same boot  Quake III 1024x768x16 (quake3:allours)              warm + 3 pairs               7
#   frames          Quake II 1024x768x32, v56k_shots.py --stack allours, 3 an arm (m0 m1 m1 m0 m0 m1):
#                   cmp_tl.py and q2diff.py, off against m1                                          6
#   tse  same boot  Serious Sam TSE 1024x768x32 (opengl-speed+ours)     warm + 3 pairs               7
#   ue1  same boot  Unreal Gold 1024x768x16, GlideDrv through g2on3 onto ours (glide+ours), a plain mirror
#                   with a 256 KB cap so its texture bursts fit         warm + 2 pairs               5
# No AA round (this step is cfg 5 only); mode 1 takes the eligibility test modes 2 and 3 take (refused aa: host-
# proven, the glue harness's refuse_aa; P1's AA round never ran). After each round: its shadow logs
# DOWNLOADed into sflogs/ and deleted on the box (sfstep.py fetch), and the Glide logs read for error lines
# (sfstep.py glidelog). A round that does not finish stops the step - no further launch. An ARMED cell forced
# closed, wedged or unkillable stops the step after its round (sfstep.py forced). After each capture: a wedged
# board, a failed capture, or an armed capture whose shadow log has no at=close line stops it (sfstep.py closed).
# THE JUDGES (summary.txt): sfstep.py judge (every arm proven by its log line, every row ok with an fps, glide3x
# 415b3dda loaded, no forced close, frame counts equal per fixed-demo title); cmp_tl.py and q2diff.py (Quake II's
# frames: no pixel the switch changes where each arm's runs agree); sfstep.py glidelog (no Glide error line);
# sfstep.py p2 (per title the measured change, the simulator's prediction for this build - results/
# predictions.json - the split of the bytes at sites against forced inside the calibrations' range +- 2 points, the
# bytes a frame against P1's mode-2 cells, the trickle's per-copy cost; for RtCW which world the ABBA pairs support:
# central -> P3, the NO-GO calibrations -> close the line, or undecided);
# box_state.py and local_glides.py (the box put back). Speed is reported, never judged.
# THE PUT-BACK, also from the EXIT trap and never under a running game (P1's): putback.py waits for this step's own
# v56k processes, WM_CLOSEs any game on the box (never /f); when one still runs nothing is swapped and the hold is
# KEPT (720 min). Else TSE's PersistentSymbols.ini is put back as found, unstage_glides.py --arm 415b3dda takes every
# staged copy away (listed gone), restore_icd.py --local reads the ICD back, and box_state.py + local_glides.py read
# the box. All twelve catchable terminating signals are trapped and quieted for the put-back. The hold is released
# by its holder name only. About 1 h 15 min (README.md, "Time"). Exit 1 when a round did not finish, a judge failed,
# a Glide error line appeared, a split was beyond its prediction, or the box was not put back as found.
#
# Queue line (when READY): ../perf_1224/glide094n_p2 ../perf_1224/glide094n_p2/run_gate.sh
#
# DRY_RUN=1: no box contact at all, READY or not. The local checks run; every box step is printed "DRY (not run):
# ..."; every round is planned by v56k_aa_round.py --dry-run, and sfstep.py, putback.py, unstage_glides.py,
# cmp_tl.py, q2diff.py and v56k_shots.py --help run on old or synthetic data, each under guard.py (which refuses any
# socket, child process or exec); outputs go to DRY_OUT (default a mktemp folder); nothing is written into this
# folder; no hold is taken. DRY_STATE=0100|0104 picks the box state to plan for.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1224/glide094n_p2
EV=voodoo-cleanroom/vcr-kmd/evidence
GM=$PWD/$E/glide3x_h5_094n_p2_c_415b3dda.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
D104=$PWD/$EV/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
TG=$EV/perf_1220/trilist/gate                  # box_state.py, cmp_tl.py, and its Quake II frames for the dry run
K=$EV/perf_1222/glide094k                      # local_glides.py, unstage_glides.py (generic: --arm <dll>), q2diff.py
GB=$EV/perf_1221/icd0105/gatebox.py            # hold / release by holder
PB=$EV/perf_1222/icd0105_rtcs/putback.py       # local / running / close / tse save|check (same TSE title spec)
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
GUARD=$EV/perf_1221/glide094j_copyplan/checks/guard.py
SF=$E/sfstep.py
HOST=192.168.1.124
BASE_A="$D100 aa5b20e2 d2c099dc"    # ICD 0.1.100 everywhere + system32 094g: as icd0105_rtcs left the box
BASE_B="$D104 c8a1f86d 877684c2"    # ../../perf_1221/deploy0104's
HOLDBY="glide094n_p2/run_gate.sh pid $$"
HOLDWHY="h5 Glide 094n shadow FIFO P2 step (perf_1224/glide094n_p2/run_gate.sh)"
ROUNDS="rt q3 tse ue1"
DRY=${DRY_RUN:-0}
# UNARMED until READY: no box contact, no hold, nothing written (DRY_RUN=1 is host-only and runs without it)
if [ "$DRY" != 1 ] && [ ! -f "$E/READY" ]; then
  echo "UNARMED: $E/READY does not exist - this step does nothing until the coordinator writes it (README.md)"
  exit 0
fi
export PYTHONDONTWRITEBYTECODE=1    # no bytecode lands in another step's folder, scripts/ or tools/

md5is() { [ "$(md5sum < "$1" | cut -c1-8)" = "$2" ] || { echo "!!! $1 is not $2 - not run"; exit 1; }; }
md5is "$GM" 415b3dda
md5is "$D100" aa5b20e2
md5is "$D104" c8a1f86d
for s in FX_GLIDE_SHADOWFIFO_LOG FX_GLIDE_SHADOWFIFO_LEAD FX_GLIDE_SHADOWFIFO_BW bytes_trickle "h5shadow v"; do
  grep -a -q -F "$s" "$GM" || { echo "!!! $GM does not carry \"$s\" - not the P2 build - not run"; exit 1; }
done
for f in $TG/box_state.py $TG/cmp_tl.py $K/q2diff.py $K/local_glides.py $K/unstage_glides.py $GB $PB $RESTORE $GUARD $SF \
         $E/mkcells.py $E/results/predictions.json $E/golden_lines.txt scripts/benchmarks/v56k_aa_round.py \
         scripts/benchmarks/v56k_shots.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
python3 $E/mkcells.py --check || { echo "!!! the cells files are not mkcells.py's - not run"; exit 1; }
CELLS=""
for r in $ROUNDS; do CELLS="$CELLS $E/cells_$r.json"; done
python3 $SF files $CELLS $E/shots.json \
  || { echo "!!! a cell's arm or log path is wrong - not run"; exit 1; }

if [ "$DRY" = 1 ]; then
  OUT=${DRY_OUT:-$(mktemp -d)}
  mkdir -p "$OUT" || exit 1
  echo "DRY RUN: no box contact; outputs in $OUT; nothing is written into $E"
else
  OUT=$E
  for x in $E/round_* $E/sflogs $E/glidelog $E/shots $E/summary.txt $E/judge*.txt $E/speed.txt $E/cmp_*.txt \
           $E/q2diff_* $E/regcheck.txt $E/forced_*.txt $E/box_state_*.txt $E/local_glides_*.txt $E/putback_*.txt \
           $E/tse_persist_before* $E/unstage_*.txt $E/restore_*.txt $E/p2.txt; do
    [ -e "$x" ] && { echo "!!! $x is from an earlier run of this gate - move it aside (it is evidence) - not run"; exit 1; }
  done
fi

START=$(date +%H:%M:%S)
echo "start $START"
FOUND_DLL= FOUND_ICD= FOUND_GLIDE=
if [ "$DRY" = 1 ]; then
  case ${DRY_STATE:-0100} in
    0100) read -r FOUND_DLL FOUND_ICD FOUND_GLIDE <<< "$BASE_A" ;;
    0104) read -r FOUND_DLL FOUND_ICD FOUND_GLIDE <<< "$BASE_B" ;;
    *) echo "!!! DRY_STATE must be 0100 or 0104"; exit 1 ;;
  esac
  echo "DRY (not run): gatebox.py hold --by \"$HOLDBY\" 240 FIRST (a host file; exit 3 = another job holds .124: stop before any box contact)"
  echo "DRY (not run):   box_state.py against $BASE_A / $BASE_B (which baseline .124 is in); planning for ICD $FOUND_ICD"
  echo "DRY (not run):   local_glides.py (a game-local glide3x.dll = not run); putback.py running (nothing may run)"
  echo "DRY (not run):   any of them failing: stop; the hold's own EXIT trap runs gatebox.py release --by \"$HOLDBY\""
else
  # The hold FIRST (review 2026-12-24): it writes only ~/.retro-fleet/autodeploy-holds on this host and exits 3 on
  # another job's live hold, so a step that finds .124 held stops before it opens one agent connection. Until the
  # put-back's EXIT trap is set below, an EXIT trap of its own releases this step's hold (never another job's:
  # release --by) - on an early stop and on a signal alike.
  python3 $GB hold --by "$HOLDBY" 240 "$HOLDWHY" \
    || { echo "!!! .124 could not be held off autodeploy for this gate (exit 3: another job holds it) - not run"; exit 1; }
  trap 'python3 $GB release --by "$HOLDBY" || echo "!!! the gate'"'"'s hold could not be released (it expires)"' EXIT
  early_stop() { exit 1; }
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
    early_stop
  fi
  echo "BASELINE: ICD $FOUND_ICD everywhere, system32 Glide $FOUND_GLIDE - put back at the end" >> $E/box_state_before.txt
  cat $E/box_state_before.txt
  python3 $K/local_glides.py > $E/local_glides_before.txt 2>&1 \
    || { cat $E/local_glides_before.txt; echo "!!! a glide3x.dll is already beside a game - not run"; early_stop; }
  cat $E/local_glides_before.txt
  python3 $PB running --host $HOST > $E/putback_start.txt 2>&1 \
    || { cat $E/putback_start.txt; echo "!!! a game or a vcr-kmd tool runs on .124, or it could not be asked - not run"; early_stop; }
  cat $E/putback_start.txt
fi

fail=0 ok=1 restored=0 planned=0 keep_hold=0 dryok=1
exec 7>&1 8>&2   # the gate's own output: a trap writes here, whatever the interrupted command's redirection
quiet_signals() {   # from the put-back on, a signal only says it came - PIPE and XFSZ not even that
  trap 'echo "!!! a signal came while the box is being put back - ignored (SIGKILL would stop this, and leave the box as it is)" >&7' INT TERM HUP QUIT USR1 USR2 ALRM XCPU VTALRM PROF
  trap '' PIPE XFSZ
}
restore() {   # put the box back as found, once; from the end of the script or the EXIT trap
  [ $restored = 1 ] && return 0
  quiet_signals   # before the flag: no signal can end bash between here and the put-back's last line
  restored=1
  echo "restore $(date +%H:%M:%S)"
  python3 $GB hold --by "$HOLDBY" 30 "$HOLDWHY - putting the box back" \
    || echo "!!! the gate's hold could not be refreshed for the restore (it goes on)"
  # nothing is swapped under a running game: this gate's own round or bench on this host may still talk to the
  # box (a round ended by a signal can leave its bench), and a game may still run there (WM_CLOSE only)
  local quiet=1 rc=0
  python3 $PB local $PWD/$E > $E/putback_local.txt 2>&1 || quiet=0
  cat $E/putback_local.txt
  if [ $quiet = 1 ]; then
    python3 $PB close --host $HOST > $E/putback_close.txt 2>&1 || rc=$?
    cat $E/putback_close.txt
    case $rc in
      0) ;;
      3) keep_hold=1 fail=1
         echo "!!! a vcr-kmd tool still runs on .124 (it may be stuck in the kernel): the files are put back, the hold is KEPT" ;;
      *) quiet=0 ;;
    esac
  fi
  if [ $quiet = 1 ] && [ -f $E/tse_persist_before.ini.json ]; then
    rc=0
    python3 $PB tse check $E/tse_persist_before.ini --host $HOST > $E/putback_tse.txt 2>&1 || rc=$?
    cat $E/putback_tse.txt
    if [ $rc != 0 ]; then
      fail=1
      echo "!!! TSE's settings are NOT known to be as found (putback_tse.txt) - once no game runs there:"
      echo "!!!   python3 $PB tse check $E/tse_persist_before.ini --host $HOST"
      [ $rc = 3 ] && quiet=0    # Serious Sam runs again: nothing is swapped under it either
    fi
  fi
  if [ $quiet = 1 ]; then
    rc=0
    python3 $K/unstage_glides.py --arm $GM > $E/unstage_after.txt 2>&1 || rc=$?
    cat $E/unstage_after.txt
    case $rc in
      0) ;;
      3) fail=1; echo "!!! a renamed copy of 415b3dda a game held is still on the box (it loads nowhere) - delete it by hand" ;;
      *) fail=1; echo "!!! unstage rc=$rc: a game-local glide3x.dll may still load in place of system32's" ;;
    esac
    if ! python3 $RESTORE --icd $FOUND_DLL --want $FOUND_ICD --local > $E/restore_icd.txt 2>&1; then
      cat $E/restore_icd.txt
      echo "!!! $FOUND_ICD is NOT back on .124 - once no game runs there:"
      echo "!!!   python3 $RESTORE --icd $FOUND_DLL --want $FOUND_ICD --local"
      fail=1
    fi
  else
    keep_hold=1 fail=1
    echo "!!! something still runs (putback_local.txt, putback_close.txt, putback_tse.txt): the ICD and the Glide copies"
    echo "!!! are NOT swapped back under it, and .124's hold is KEPT (720 min). Once it has ended, from the repo root:"
    echo "!!!   python3 $PB local $PWD/$E && python3 $PB close --host $HOST"
    [ -f $E/tse_persist_before.ini.json ] && echo "!!!   python3 $PB tse check $E/tse_persist_before.ini --host $HOST"
    echo "!!!   python3 $K/unstage_glides.py --arm $GM"
    echo "!!!   python3 $RESTORE --icd $FOUND_DLL --want $FOUND_ICD --local"
    echo "!!!   python3 $TG/box_state.py --glide $FOUND_GLIDE --icd $FOUND_ICD; python3 $K/local_glides.py"
    echo "!!!   python3 $GB release --by \"$HOLDBY\""
  fi
  python3 $TG/box_state.py --glide $FOUND_GLIDE --icd $FOUND_ICD > $E/box_state_after.txt 2>&1 \
    || { echo "!!! .124 is NOT as this gate found it"; fail=1; }
  cat $E/box_state_after.txt
  python3 $K/local_glides.py > $E/local_glides_after.txt 2>&1 || { echo "!!! a glide3x.dll is left beside a game"; fail=1; }
  cat $E/local_glides_after.txt
  if [ $keep_hold = 1 ]; then
    python3 $GB hold --by "$HOLDBY" 720 "$HOLDWHY - NOT put back: see the gate's log" \
      || echo "!!! .124's hold could not be extended - autodeploy may reach a box that is not put back"
  fi
}
on_signal() {   # on_signal <SIG> <exit status>: said, then exit - the EXIT trap puts the box back
  exec 1>&7 2>&8
  quiet_signals
  echo "!!! SIG$1 at $(date +%H:%M:%S) - ending the gate (a round already running finishes first: bash runs a"
  echo "!!! trap only once its foreground command has ended; to stop sooner, SIGINT that round's python)"
  exit $2
}
if [ "$DRY" != 1 ]; then
  # all twelve (retro-3dfx FINDINGS 2026-12-22 15:45, measured on bash 5.3): untrapped, bash IGNORES a QUIT and a
  # PROF ends it at once with no EXIT trap; the rest end it through the EXIT trap, where a second one would end it
  # mid-put-back unless the put-back has quieted them (restore and on_signal do, first)
  trap 'restore; [ "$keep_hold" = 1 ] || python3 $GB release --by "$HOLDBY"' EXIT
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
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the gate is skipped (no further launch)"; }
step() {   # step <name>: false once the gate has stopped; else the gate's hold, 240 min from now
  [ $ok = 1 ] || return 1
  [ "$DRY" = 1 ] && return 0
  local out
  out=$(python3 $GB hold --by "$HOLDBY" 240 "$HOLDWHY" 2>&1) \
    || { echo "$out"; stop "the gate's autodeploy hold could not be refreshed before $1"; return 1; }
}
box() {   # box <command...>: a command that talks to .124 - run, or under DRY_RUN=1 only said
  if [ "$DRY" = 1 ]; then echo "DRY (not run): $*"; return 0; fi
  "$@"
}
guarded() {   # guarded <log> <python args...>: DRY_RUN's local check - exit 0 AND the guard's line
  local log=$1; shift
  python3 $GUARD "$@" > "$log" 2>&1
  local rc=$?
  if [ $rc = 0 ] && grep -q "GUARD: nothing tried to leave the process (rc 0)" "$log"; then return 0; fi
  tail -5 "$log"
  echo "!!! DRY: $* - exit $rc, or it reached out (log $log)"
  dryok=0
  return 1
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
glidelog() {   # glidelog <tag>: sfstep.py glidelog into glidelog/<tag>.verdict; returns its exit
  if [ "$DRY" = 1 ]; then echo "DRY (not run): python3 $SF glidelog $OUT/glidelog $1 --host $HOST"; return 0; fi
  local rc=0
  mkdir -p $OUT/glidelog
  python3 $SF glidelog $OUT/glidelog $1 --host $HOST > $OUT/glidelog/$1.verdict 2>&1 < /dev/null || rc=$?
  cat $OUT/glidelog/$1.verdict
  return $rc
}
afterround() {   # afterround <tag> <cells file>: the round's shadow logs off the box, its Glide error lines
  local rc=0
  box python3 $SF fetch $OUT/sflogs --host $HOST $2 < /dev/null || rc=$?
  [ $rc = 0 ] || { echo "!!! shadow logs of $1: fetch exit $rc (see above) - its cells will say so"; fail=1; }
  rc=0
  glidelog $1 || rc=$?
  case $rc in
    0) ;;
    1) fail=1; echo "!!! $1: a Glide error line in the ICD's log or our Glide's maplog (glidelog/)" ;;
    *) fail=1; echo "!!! $1: the Glide logs could not be read (glidelog exit $rc)" ;;
  esac
}
round() {   # round <name> <reboot|same-boot> [cfg]: one v56k_aa_round.py; stops the gate unless it finished
  local name=$1 boot=$2 cfg=${3:-5} rc=0
  step "round $name" || return 0
  local nr=--no-reboot; [ "$boot" = reboot ] && nr=
  echo "round $name $(date +%H:%M:%S): cfg $cfg, $([ -n "$nr" ] && echo "same boot" || echo "with its safe-reboot")"
  if [ "$DRY" = 1 ]; then
    V56K_CLEANROOM_ICD=$FOUND_DLL V56K_CLEANROOM_GLIDE=$GM python3 $GUARD scripts/benchmarks/v56k_aa_round.py \
      --dry-run --host $HOST --cfg $cfg $nr --no-shots --cell-timeout 2400 --stop-on-cell-failure \
      --cells-file $E/cells_$name.json --outdir $OUT/round_$name > $OUT/round_$name.log 2>&1 || rc=$?
    local want got
    want=$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))))" $E/cells_$name.json)
    got=$(grep -c "v56k_bench.py --host $HOST " $OUT/round_$name.log)
    if [ $rc = 0 ] && [ "$got" = "$want" ] && grep -q "GUARD: nothing tried to leave the process (rc 0)" $OUT/round_$name.log \
       && [ "$(grep -c -- "--configs $cfg " $OUT/round_$name.log)" = "$want" ]; then
      planned=$((planned + 1))
      echo "DRY (planned, not run): round $name - $got cell(s) at cfg $cfg, $([ -n "$nr" ] && echo "$nr" || echo "with its safe-reboot")"
    else
      cat $OUT/round_$name.log
      dryok=0
      echo "!!! DRY: round $name was not planned cleanly (exit $rc, $got of $want cells)"
    fi
    afterround $name $E/cells_$name.json
    guarded $OUT/forced_$name.txt $SF forced $OUT $E/cells_$name.json && tail -1 $OUT/forced_$name.txt
    return 0
  fi
  # --stop-on-cell-failure: ANY failed cell stops the round (exit 10), not only a wedged board (review 1)
  V56K_CLEANROOM_ICD=$FOUND_DLL V56K_CLEANROOM_GLIDE=$GM python3 scripts/benchmarks/v56k_aa_round.py --host $HOST \
    --cfg $cfg $nr --no-shots --cell-timeout 2400 --stop-on-cell-failure --cells-file $E/cells_$name.json \
    --outdir $E/round_$name > $E/round_$name.log 2>&1 || rc=$?
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE-killed|hung-unkillable|WEDGED|frozen" $E/round_$name.log
  afterround $name $E/cells_$name.json
  # an ARMED cell forced closed, wedged or unkillable: the bench went on to the next cell (a forced close is an ok
  # row), but no further round may - the board after a forced end is not proven (review 1). Files only.
  local frc=0
  python3 $SF forced $E $E/cells_$name.json > $E/forced_$name.txt 2>&1 || frc=$?
  cat $E/forced_$name.txt
  [ $rc = 0 ] || { stop "round $name did not finish (rc $rc: $(rcwhy $rc $E/round_$name.log))"; return 0; }
  [ $frc = 0 ] || stop "round $name: an armed cell was forced closed, wedged or unkillable (forced_$name.txt); the board is unproven - safe-reboot .124 before any other Glide program"
}
shots() {   # shots <game>: v56k_shots.py runs of one game in shots.json's order, each its own arm and log
  local game=$1 name g depth arm env rc
  step "frames $game" || return 0
  while IFS=$'\t' read -r name g depth arm env; do
    [ "$g" = "$game" ] || continue
    [ $ok = 1 ] || return 0
    echo "shot $name $(date +%H:%M:%S): $env"
    if [ "$DRY" = 1 ]; then
      echo "DRY (not run): V56K_CLEANROOM_ICD=$(basename $FOUND_DLL) V56K_CLEANROOM_GLIDE=$(basename $GM) python3" \
           "scripts/benchmarks/v56k_shots.py --host $HOST --configs 5 --games $game --res 1024x768 --depth $depth" \
           "--no-reboot --stack allours $env --outdir $OUT/shots/$name; one capture or stop; putback.py running;" \
           "sfstep.py fetch + closed $name"
      continue
    fi
    mkdir -p $E/shots
    rc=0
    # shellcheck disable=SC2086 # $env is the cell's --env K=V words, none with a space
    V56K_CLEANROOM_ICD=$FOUND_DLL V56K_CLEANROOM_GLIDE=$GM python3 scripts/benchmarks/v56k_shots.py --host $HOST \
      --configs 5 --games $game --res 1024x768 --depth $depth --no-reboot --stack allours $env \
      --outdir $E/shots/$name > $E/shots/$name.log 2>&1 < /dev/null || rc=$?
    tail -2 $E/shots/$name.log
    # v56k_shots probes the board before each capture (glideprobe --noopen) and skips a wedged one; it exits 0
    # whatever its capture did. So: exactly one capture, or the gate stops - no further launch (review 1)
    [ $rc = 0 ] || { stop "shot $name: v56k_shots exit $rc (shots/$name.log)"; return 0; }
    grep -q "] 1 capture(s) of 1 attempted" $E/shots/$name.log \
      || { stop "shot $name: no capture (BOARD WEDGED, or the capture FAILED: shots/$name.log)"; return 0; }
    # a capture that left its game running, or a box that stopped answering, ends the gate here: the next launch
    # would go on top of it
    python3 $PB running --host $HOST > /dev/null 2>&1 < /dev/null \
      || { stop "after shot $name a game or a vcr-kmd tool still runs on .124, or it did not answer (putback.py running)"; return 0; }
    # its shadow log now: an ARMED capture that left no at=close line ended without closing Glide (v56k_shots
    # forces a game that ignores WM_CLOSE and does not say so)
    python3 $SF fetch $E/sflogs --host $HOST $E/shots.json > $E/shots/$name.fetch.txt 2>&1 < /dev/null \
      || { cat $E/shots/$name.fetch.txt; stop "shot $name: its shadow log could not be fetched"; return 0; }
    python3 $SF closed $E/sflogs $name $E/shots.json \
      || { stop "shot $name: an armed capture did not close Glide - the board is unproven: safe-reboot .124 before any other Glide program"; return 0; }
  done < <(python3 -c '
import json, sys
for n, g, d, a, env in json.load(open(sys.argv[1])):
    print("\t".join([n, g, str(d), a, " ".join(env)]))' $E/shots.json)
  afterround shots_$game $E/shots.json
}

# no FX_GLIDE_SHADOWFIFO* value stored in .124's Glide keys or environment (review 2): the cells pass only the
# mode and the log path, so a stored CAP, SLICE or ALIAS would reach every armed cell. Read-only; a value found is
# deleted by a person, never by this gate
step "stored shadow knobs" && { rc=0
  if [ "$DRY" = 1 ]; then
    echo "DRY (not run): python3 $SF regcheck --host $HOST"
  else
    python3 $SF regcheck --host $HOST > $E/regcheck.txt 2>&1 < /dev/null || rc=$?
    cat $E/regcheck.txt
  fi
  case $rc in
    0) ;;
    1) stop "a FX_GLIDE_SHADOWFIFO* value is stored on .124 (regcheck.txt) - delete it by hand, then run the gate" ;;
    *) stop "the Glide keys could not be read (regcheck.txt, exit $rc) - not known to hold no shadow knob" ;;
  esac; }
# TSE's Scripts\PersistentSymbols.ini (the player's settings) and the bench's own files of the title, as the
# gate finds them: the put-back checks them, and puts them back when a TSE run was not cleaned up
step "TSE's settings" && { box python3 $PB tse save $OUT/tse_persist_before.ini --host $HOST \
  || stop "TSE's settings could not be recorded before any run"; }
# no earlier run's shadow log may pass for this one's (the folder is made when it is missing)
step "shadow logs" && { box python3 $SF clear --host $HOST $CELLS $E/shots.json \
  || stop "old shadow logs could not be cleared off the box"; }
# the Glide logs as found: what they hold now is not this gate's (exit 1 = an old error line, said only)
step "Glide logs" && { rc=0; glidelog before || rc=$?
  [ $rc = 2 ] && stop "the Glide logs could not be read before the rounds"
  [ $rc = 1 ] && echo "(the Glide error lines above were on the box before this gate - not counted)"; }

round rt reboot
round q3 same-boot
shots quake2
round tse same-boot
round ue1 same-boot

if [ "$DRY" = 1 ]; then
  echo "== DRY: the local tools, under the guard"
  guarded $OUT/sf_plan.txt $SF --plan && grep -h "^PLAN" $OUT/sf_plan.txt
  guarded $OUT/sf_selftest.txt $SF selftest && grep -h "^SELFTEST" $OUT/sf_selftest.txt
  guarded $OUT/putback_plan.txt $PB --plan && grep -h "^PUTBACK PLAN" $OUT/putback_plan.txt | head -3
  guarded $OUT/unstage_selftest.txt $K/unstage_glides.py --selftest && tail -2 $OUT/unstage_selftest.txt | head -1
  guarded $OUT/shots_help.txt scripts/benchmarks/v56k_shots.py --help
  for o in --host --configs --games --res --depth --no-reboot --stack --env --outdir allours; do
    grep -q -- "$o" $OUT/shots_help.txt || { echo "!!! DRY: v56k_shots.py --help does not know $o"; dryok=0; }
  done
  # the frame comparison end to end, on the TRILIST gate's real Quake II frames (two arms, three runs each)
  guarded $OUT/cmp_dry.txt $TG/cmp_tl.py --arm m0 $TG/shots_q2_off1 $TG/shots_q2_off2 $TG/shots_q2_off3 \
    --arm m1 $TG/shots_q2_on1 $TG/shots_q2_on2 $TG/shots_q2_on3 && tail -2 $OUT/cmp_dry.txt
  guarded $OUT/q2diff_dry.txt $K/q2diff.py --arm m0 $TG/shots_q2_off1 $TG/shots_q2_off2 $TG/shots_q2_off3 \
    --arm m1 $TG/shots_q2_on1 $TG/shots_q2_on2 $TG/shots_q2_on3 --out $OUT/q2diff_dry \
    && grep -c "CHANGED:\|no pixel differs" $OUT/q2diff_dry.txt | sed 's/^/q2diff dry: frames judged: /'
  for f in $TG/box_state.py $K/local_glides.py $RESTORE $GB; do
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" $f || { echo "!!! DRY: $f does not parse"; dryok=0; }
  done
  echo "DRY (not run): python3 $SF judge $OUT/sflogs $OUT <cells> shots.json > judge.txt; p2 > p2.txt;"
  echo "DRY (not run):   cmp_tl.py and q2diff.py, m0 against m1 (3 runs an arm), for quake2"
  echo "DRY (not run): the put-back - putback.py local $PWD/$E; putback.py close (WM_CLOSE, never /f);"
  echo "DRY (not run):   putback.py tse check $E/tse_persist_before.ini; unstage_glides.py --arm $(basename $GM);"
  echo "DRY (not run):   restore_icd.py --icd $(basename $FOUND_DLL) --want $FOUND_ICD --local; box_state.py; local_glides.py;"
  echo "DRY (not run):   gatebox.py release --by \"$HOLDBY\" - or, when something still runs, no swap and a 720 min hold"
  n=$(echo $ROUNDS | wc -w)
  if [ $ok = 1 ] && [ $dryok = 1 ] && [ $planned = $n ]; then
    echo "DRY RUN OK: $planned of $n rounds planned, every local tool ran under the guard, no box contact (outputs in $OUT)"
    exit 0
  fi
  echo "!!! DRY RUN: $planned of $n rounds planned; a check above failed"
  exit 1
fi

restore
# the verdicts, from files only
python3 $SF judge $E/sflogs $E $CELLS $E/shots.json > $E/judge.txt 2>&1 || fail=1
python3 $SF p2 $E/sflogs $E $CELLS > $E/p2.txt 2>&1 || fail=1
# the frames: cmp_tl.py against the off runs' own spread, and q2diff.py (any pixel where each arm's three runs agree
# and the arms differ: the shadow carries the same commands, so it may change none)
for g in quake2; do
  for m in m1; do
    python3 $TG/cmp_tl.py --arm m0 $E/shots/shot_${g}_m0_1 $E/shots/shot_${g}_m0_2 $E/shots/shot_${g}_m0_3 \
      --arm $m $E/shots/shot_${g}_${m}_1 $E/shots/shot_${g}_${m}_2 $E/shots/shot_${g}_${m}_3 \
      > $E/cmp_${g}_$m.txt 2>&1 || fail=1
    rc=0
    python3 $K/q2diff.py --arm m0 $E/shots/shot_${g}_m0_1 $E/shots/shot_${g}_m0_2 $E/shots/shot_${g}_m0_3 \
      --arm $m $E/shots/shot_${g}_${m}_1 $E/shots/shot_${g}_${m}_2 $E/shots/shot_${g}_${m}_3 \
      --out $E/q2diff_${g}_$m > $E/q2diff_${g}_$m.txt 2>&1 || rc=$?
    if [ $rc != 0 ] || grep -q "CHANGED:" $E/q2diff_${g}_$m.txt; then
      fail=1; echo "!!! frames $g m0 against $m: q2diff exit $rc or a CHANGED pixel (q2diff_${g}_$m.txt, q2diff_${g}_$m/)"
    fi
  done
done
{
  echo "h5 Glide 094n shadow FIFO P2 step - $START to $(date +%H:%M:%S); exit $fail"
  echo "== the cells (sfstep.py judge)"; cat $E/judge.txt
  echo "== P2: the change, the prediction, the split, RtCW's world (sfstep.py p2)"; cat $E/p2.txt
  echo "== frames quake2, m0 against m1 (cmp_tl.py)"; cat $E/cmp_quake2_m1.txt
  echo "== frames quake2, m0 against m1 (q2diff.py: a CHANGED line fails)"; cat $E/q2diff_quake2_m1.txt
  echo "== armed cells forced, wedged or unkillable (sfstep.py forced, after each round)"; cat $E/forced_*.txt 2>/dev/null
  echo "== stored shadow knobs (sfstep.py regcheck)"; cat $E/regcheck.txt 2>/dev/null
  echo "== Glide error lines (sfstep.py glidelog: before the rounds, then after each)"; cat $E/glidelog/*.verdict 2>/dev/null
  echo "== the box after the put-back"; cat $E/box_state_after.txt $E/local_glides_after.txt
} > $E/summary.txt 2>&1
cat $E/summary.txt
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
