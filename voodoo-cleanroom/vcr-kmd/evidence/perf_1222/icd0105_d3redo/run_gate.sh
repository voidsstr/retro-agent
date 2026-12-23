#!/bin/bash
# ICD 0.1.105 release gate on .124, its DOOM 3 speed step again in a clean boot of its own (clean-room
# lane, written 2026-12-22, NOT RUN).
#
# Why. In ../../perf_1221/icd0105 (the gate) the first DOOM 3 run - round doom3_105a's d3_warm, 12.5 fps -
# was still running 10 s after the bench's WM_CLOSE and was force-killed (17:38:57), and it left
# C:\Games\Doom3\base\doomkey with an EMPTY key line. A retail DOOM 3 1.3 adds no startup command without a
# valid CD key, so the next five runs (d3_r1 and d3_c1, then doom3_104's three) printed "--- Common
# Initialization Complete ---", ran neither +gfxInfo nor +timedemo, sat at the main menu, and each used up
# its 30-minute cell ("no-fps-line"). The driver was not involved: each of those runs opened the board, made
# its GL context current and initialised the game. At 19:44 the hung run was ended, the key file was put
# back from the library (byte for byte, FILECOPY from the share) and made read-only for the rest of the
# queue; the gate's doom3_105b and later steps ran with it. So the gate's DOOM 3 criteria (speed d3, doom3
# pairs, and cells / icd log for those rounds) have no 0.1.104 arm and one 0.1.105 pair.
#
# This step runs the gate's three DOOM 3 rounds again, with the gate's own cells files (cmp'd byte for
# byte), DLLs, Glide and helpers, r o r by round as the gate:
#   doom3_105a  d3_warm d3_r1 d3_c1           this step's ONE clean cfg 5 boot (safe-reboot, v56k_aa_round.py)
#   doom3_104   d3_warm d3_o1 d3_o2           same boot, 0.1.104
#   doom3_105b  d3_warm d3_c2 d3_r2 d3_proof  same boot; d3_proof is the untimed profiler run whose 60 s exit
#                                             allowance lets the ICD's exit lines reach the log
# Arms: r = 0.1.105 (a73eb2b5) as built, c = r with RETROGL_COMPACT2=0, o = 0.1.104 (c8a1f86d); our h5
# Glide 094i (877684c2) beside DOOM3.exe in every run (V56K_CLEANROOM_GLIDE), system32 keeps its own.
# Before each round d3key.py guard --readonly: the key file must be the library's AND read-only (put back
# and set if not, read back; the round is not run if that fails), because the read-only attribute is what
# keeps a forced kill from emptying it again; after each round d3key.py check, so a key file that changed
# during a round is SAID (d3key.txt). The put-back asks a DOOM3.exe still running to close (WM_CLOSE, never
# forced) before it cleans the Glide away, and ends with the same guard, so the steps after this one find
# the key right and read-only.
# The verdict: the gate's own gatesum.py on merged/ - every output of the gate, with its three DOOM 3
# rounds, their ICD logs and the put-back files (box_state_*, local_glides_*, glides_after) replaced by this
# step's - copied to summary.txt here under a header saying so; merged/ (symlinks) is removed after. The box
# is put back as found (box_state.py, local_glides.py), also from the EXIT trap, and the step's own
# deployhold is released by its holder name only. All twelve catchable terminating signals are trapped and
# quieted for the put-back (retro-3dfx FINDINGS 2026-12-22 15:45, ../glide094l_fifostat).
# About 70 min: boot 5, thirteen DOOM 3 runs about 60, restore 2. Exit 1 when a round did not finish, the
# box was not put back as found, or gatesum.py did not pass.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0105_d3redo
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
HOST=192.168.1.124
# the states the box may be in when this runs, and is put back to: "<ICD dll> <its md5> <system32 Glide md5>"
BASE_A="$D100 aa5b20e2 d2c099dc"    # as the gate leaves it when it found it so
BASE_B="$D104 c8a1f86d 877684c2"    # ../../perf_1221/deploy0104's
HOLDBY="icd0105_d3redo/run_gate.sh pid $$"
HOLDWHY="ICD 0.1.105 gate, its DOOM 3 step again (icd0105_d3redo/run_gate.sh)"
ROUNDS="doom3_105a doom3_104 doom3_105b"

md5is() { [ "$(md5sum < "$1" | cut -c1-8)" = "$2" ] || { echo "!!! $1 is not $2 - not run"; exit 1; }; }
md5is "$D105" a73eb2b5
md5is "$D104" c8a1f86d
md5is "$D100" aa5b20e2
md5is "$G094I" 877684c2
grep -a -q -F "[voodoo-cleanroom 0.1.105]" "$D105" || { echo "!!! $D105 does not name 0.1.105 - not run"; exit 1; }
grep -a -q -F "[voodoo-cleanroom 0.1.104]" "$D104" || { echo "!!! $D104 does not name 0.1.104 - not run"; exit 1; }
for f in $UG/icdlog.py $TG/box_state.py $LG $RESTORE scripts/benchmarks/v56k_aa_round.py \
         scripts/fleet/deployhold.py $G/gatebox.py $G/gatesum.py $E/d3key.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
for r in $ROUNDS; do
  [ -f $E/cells_$r.json ] || { echo "!!! $E/cells_$r.json is missing - not run"; exit 1; }
  cmp -s $E/cells_$r.json $G/cells_$r.json || { echo "!!! $E/cells_$r.json is not the gate's - not run"; exit 1; }
done
[ -f $G/summary.txt ] || { echo "!!! the gate has not finished (no $G/summary.txt) - not run"; exit 1; }
python3 $G/gatesum.py --plan $PWD/$G || { echo "!!! the gate's cells files are not its plan - not run"; exit 1; }
for x in $E/round_* $E/prof $E/summary.txt $E/gatesum.log $E/merged $E/d3key.txt $E/icdlog_*.log; do
  [ -e "$x" ] && { echo "!!! $x is from an earlier run of this step - move it aside (it is evidence) - not run"; exit 1; }
done

START=$(date +%H:%M:%S)
echo "start $START"
FOUND_DLL= FOUND_ICD= FOUND_GLIDE=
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

fail=0 ok=1 restored=0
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
  echo "== put-back $(date +%H:%M:%S)" >> $E/d3key.txt
  python3 $E/d3key.py close >> $E/d3key.txt 2>&1 \
    || echo "!!! a DOOM3.exe could not be closed (d3key.txt) - the Glide beside it cannot be cleaned while it runs"
  grep -h "D3KEY" $E/d3key.txt | tail -1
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
  echo "== at the end $(date +%H:%M:%S)" >> $E/d3key.txt
  local k=0
  python3 $E/d3key.py guard --readonly >> $E/d3key.txt 2>&1 || k=$?
  grep -h "D3KEY" $E/d3key.txt | tail -1
  if [ $k != 0 ]; then
    echo "!!! DOOM 3's CD key file is not the library's and read-only at the end ($(keywhy $k); d3key.txt) -"
    echo "!!!   every later DOOM 3 cell would sit at the menu: python3 $E/d3key.py guard --readonly"
    fail=1
  fi
}
keywhy() {   # keywhy <d3key.py exit>: what it means
  case $1 in
    1) echo "not the library's copy, and it could not be put back" ;;
    2) echo "no verdict: the library's copy or the box's file could not be read" ;;
    3) echo "the library's bytes, but it could not be made read-only" ;;
    *) echo "d3key.py exit $1" ;;
  esac
}
on_signal() {   # on_signal <SIG> <exit status>: said, then exit - the EXIT trap puts the box back
  exec 1>&7 2>&8
  quiet_signals
  echo "!!! SIG$1 at $(date +%H:%M:%S) - ending the step (a round already running finishes first: bash runs a"
  echo "!!! trap only once its foreground command has ended; to stop sooner, SIGINT that round's python)"
  exit $2
}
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
stop() { ok=0; fail=1; echo "!!! $1 - the rest of the step is skipped"; }
step() {   # step <name>: false once the step has stopped; else the step's hold, 240 min from now
  [ $ok = 1 ] || return 1
  local out
  out=$(python3 $G/gatebox.py hold --by "$HOLDBY" 240 "$HOLDWHY" 2>&1) \
    || { echo "$out"; stop "the step's autodeploy hold could not be refreshed before $1"; return 1; }
}
round() {   # round <name> <reboot|same-boot> [env assignment...]; returns the round's exit status
  local name=$1 boot=$2 rc=0; shift 2
  local nr=--no-reboot; [ "$boot" = reboot ] && nr=
  echo "round $name $(date +%H:%M:%S)"
  env "$@" python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 $nr --no-shots \
    --cell-timeout 2400 --cells-file $E/cells_$name.json --outdir $E/round_$name > $E/round_$name.log 2>&1 \
    || { rc=$?; echo "!!! round $name rc=$rc"; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_$name.log
  return $rc
}
switches() {   # switches <icd log>: its processes and the 0.1.105 switch lines they printed
  grep -a -c "DllMain PROCESS_ATTACH" "$1" | sed 's/^/  processes: /'
  grep -a -c "DllMain PROCESS_DETACH" "$1" | sed 's/^/  exits: /'
  grep -a -E "^(texround|d3palsse|compact2|ubcolor): RETROGL_[A-Z0-9]+=[0-9]" "$1" | cut -c1-90 | sort | uniq -c
  grep -a -E "^(compact2|d3palsse) totals:" "$1" | cut -c1-200
}
fetch() {   # fetch <local log>: C:\retrogl.log, never an older copy left from an earlier run
  rm -f "$1"
  python3 $UG/icdlog.py fetch "$1" > /dev/null || echo "!!! icdlog fetch $(basename "$1")"
  [ -f "$1" ] && { echo "$(basename "$1"):"; switches "$1"; }
}
clearlog() { python3 $UG/icdlog.py clear > /dev/null || echo "!!! icdlog clear ($1)"; }
prof() {   # prof <round>: that round's profiles off the box into prof/ (and deleted there)
  python3 $G/gatebox.py proffetch $E/prof $E/cells_$1.json > $E/prof_$1.txt 2>&1 \
    || echo "!!! profiles of round $1: see prof_$1.txt"
  grep -h "!!!" $E/prof_$1.txt | head -4
}
d3round() {   # d3round <name> <reboot|same-boot> [env assignment...]: key guard, the round ("$@" = round's
              # own arguments), its ICD log, key check
  local name=$1 k=0
  step $name || return 0
  echo "== before $name $(date +%H:%M:%S)" >> $E/d3key.txt
  python3 $E/d3key.py guard --readonly >> $E/d3key.txt 2>&1 || k=$?
  grep -h "D3KEY" $E/d3key.txt | tail -1
  [ $k = 0 ] || { stop "DOOM 3's CD key file before round $name: $(keywhy $k) (d3key.txt)"; return 0; }
  clearlog $name
  round "$@" || stop "round $name did not finish"
  fetch $E/icdlog_$name.log
  [ $name = doom3_105b ] && prof $name
  echo "== after $name $(date +%H:%M:%S)" >> $E/d3key.txt
  python3 $E/d3key.py check >> $E/d3key.txt 2>&1 \
    || echo "!!! DOOM 3's CD key file is not the library's after round $name (d3key.txt) - the next guard, or the put-back's, puts it back"
}
OWN="round_doom3_105a round_doom3_104 round_doom3_105b round_doom3_105a.log round_doom3_104.log round_doom3_105b.log
     icdlog_doom3_105a.log icdlog_doom3_104.log icdlog_doom3_105b.log box_state_before.txt box_state_after.txt
     local_glides_before.txt local_glides_after.txt glides_after.txt"
merge() {   # merged/: every output of the gate, with its three DOOM 3 rounds, their ICD logs and the put-back's
            # files replaced by this step's (gatesum.py's "box restored" then judges THIS step's put-back)
  local m=$E/merged x b o skip
  rm -rf $m
  mkdir -p $m
  for x in $G/*; do
    b=$(basename "$x") skip=0
    for o in $OWN summary.txt gatesum.log; do [ "$b" = "$o" ] && skip=1; done
    [ $skip = 1 ] || ln -s "$PWD/$x" "$m/$b"
  done
  for b in $OWN; do
    [ -e "$E/$b" ] && ln -s "$PWD/$E/$b" "$m/$b"
  done
}

# d3_proof's profile is named after its cell: none may be left from the gate's run, or it would pass for this one's
step profclear && { python3 $G/gatebox.py profclear $E/cells_doom3_105b.json || stop "old profiles could not be cleared off the box"; }
export V56K_CLEANROOM_GLIDE=$G094I

d3round doom3_105a reboot V56K_CLEANROOM_ICD=$D105
d3round doom3_104 same-boot V56K_CLEANROOM_ICD=$D104 V56K_ALLOW_ICD_DOWNGRADE=1
d3round doom3_105b same-boot V56K_CLEANROOM_ICD=$D105

restore
merge
python3 $G/gatesum.py $PWD/$E/merged > $E/gatesum.log 2>&1 \
  || { echo "!!! gatesum.py: the gate with this step's DOOM 3 rounds did not pass"; fail=1; }
if [ -f $E/merged/summary.txt ]; then
  { echo "icd0105_d3redo (started $START): the ICD 0.1.105 gate's verdict with its three DOOM 3 rounds (doom3_105a,"
    echo "doom3_104, doom3_105b), their ICD logs and the put-back replaced by this step's, which ran them in a clean"
    echo "boot of its own. Every other row is the gate's, from its own boot (../../perf_1221/icd0105, from 16:50);"
    echo "the gate's own put-back is judged in ../../perf_1221/icd0105/summary.txt."
    echo
    cat $E/merged/summary.txt; } > $E/summary.txt
else
  echo "!!! gatesum.py wrote no summary.txt (gatesum.log)"
fi
rm -rf $E/merged
cat $E/summary.txt 2>/dev/null || cat $E/gatesum.log
echo "done $(date +%H:%M:%S) (exit $fail)"
exit $fail
