#!/bin/bash
# ICD 0.1.107 GATE on .124 (clean-room lane, 2027-01-02): RETROGL_TRILINEAR=dither as the DEFAULT.
# PREPARED, NOT RUN by its author (only DRY=1 was run: dryrun.txt). README.md has the question and the
# decision rules, written before any run; gatesum.py applies them and the run does not change them.
#
#   A = 0.1.106-pgo124h 5599d4d2  the ship candidate .124 runs as its system ICD (perf_1229/deploy0106pgo).
#                                 Not in git: $PGO_ARCHIVE (~/.retro-fleet/v5-builds/q2once-1223-full)
#   B = 0.1.107-pgo124h db0685a6  fork retro3dfx-0107-trilin 832dfc1, the SAME PGO+LTO recipe and the
#                                 SAME .124 profile (pgo_124.tar.xz) as A: the one change is the
#                                 default. Not in git: $B_DIR (~/.retro-fleet/v5-builds/icd0107trilin,
#                                 build_0107.sh pgo)
#   Z = B with RETROGL_TRILINEAR=0 (the opt-out), trilinear cells and one shot only
#
#  0. host only: every DLL by full md5 and build tag; the tools' selftests; checks/mkcells.py --check
#     (the cells files are the plan); every cells file through v56k_aa_round.py --dry-run; trishot.py
#     (through xshot.py) takes every option the shots pass
#  1. boxbusy.py --wait 7200 (nobody at .124); this step's deployhold (by name, released by name at exit)
#  2. checks/hwmhz.py: HWPROFILE cpu.mhz >= 1950, or not run (2026-12-31: 1503 MHz after a cooler failure)
#  3. the box as found, ONE of two known states - "deployed" (system32 glide3x 1a9c053b 094k + ICD
#     5599d4d2, deploy0106pgo kept) or "old" (d2c099dc 094g + 0.1.100 aa5b20e2, deploy0106pgo rolled
#     back); anything else: not run. local_glides.py: no game-local glide3x. games_gone.py --mine none.
#     system32's glide3x is never written here; the ICD found is what goes back at the end.
#  4. the pieces of pieces.txt in order (A1, B, Z, A2): before each ARM, games_gone.py + restore_icd.py
#     --icd <arm> --local (Serious Sam TSE and Counter-Strike stage no ICD: they draw with the system
#     ICD), then one v56k_aa_round.py --cfg 5 --no-shots per piece, --stop-on-cell-failure, the first
#     piece safe-reboots (one clean boot for the whole gate), every other --no-reboot; C:\retrogl.log
#     cleared before and fetched after each piece (icdlog_<piece>.log: the "trilinear:" line says which
#     mode drew). boxbusy.py one look before the reboot.
#  5. eight frozen frames (trishot.py through xshot.py, --at 300, GL_LINEAR_MIPMAP_LINEAR): Quake III
#     1024x768x32 q3_A q3_B q3_Ar q3_Z q3_Ad, RtCW 1024x768x16 rt_A rt_B rt_Ar, each with its own ICD
#     log; framecmp.py over the six pairs -> framecmp.txt
#  6. put back (also from the EXIT trap): games_gone.py, restore_icd.py --icd <the ICD found> --local
#     (three tries), box_state.py for the state found -> box_state_after.txt
#  7. gatesum.py -> gatesum.txt: RESULT INVALID / VALID NOT-PASS / VALID PASS
#
#   bash run_step.sh          the real step (touches .124; about 3 h)
#   DRY=1 bash run_step.sh    host only: step 0 and the plan printed; nothing talks to the box
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_0102/icd0107trilin
EV=voodoo-cleanroom/vcr-kmd/evidence
TG=$EV/perf_1220/trilist/gate
LG=$EV/perf_1222/glide094k/local_glides.py
GG=$EV/perf_1223/icd0106/games_gone.py
UG=$EV/perf_1220/ubcolor/gate
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
TS=$PWD/$EV/perf_1219/trilin/trishot.py
XSHOT=$PWD/$EV/perf_1221/icd0105_xstrips/xshot.py
FC=$EV/perf_1220/trilist/framecmp.py
HOST=192.168.1.124
DRY=${DRY:-0}
PGO_ARCHIVE=${PGO_ARCHIVE:-$HOME/.retro-fleet/v5-builds/q2once-1223-full}
B_DIR=${B_DIR:-$HOME/.retro-fleet/v5-builds/icd0107trilin}
DA=$PGO_ARCHIVE/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll
DB=$B_DIR/opengl32_retail_v0.1.107-pgo124h_db0685a6.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
MA=5599d4d24d7e7fbc561f6a105bb03372 MB=db0685a67f7ca526e6b4404667665b00 M100=aa5b20e20f4d8e4e973c2073b158aa31
HOLDBY="icd0107trilin run_step.sh pid $$"
IMAGES=quake2.exe,quake3.exe,wolfsp.exe,hl.exe,unrealtournament.exe,serioussam.exe
CELL_MIN=40          # v56k_aa_round --cell-timeout, in minutes (the option takes seconds)

# ---- 0. host checks ----
for f in "$DA:$MA" "$DB:$MB" "$D100:$M100"; do
  [ -f "${f%:*}" ] || { echo "!!! ${f%:*} is missing - not run"; exit 1; }
  [ "$(md5sum < "${f%:*}" | cut -c1-32)" = "${f##*:}" ] || { echo "!!! ${f%:*} is not ${f##*:} - not run"; exit 1; }
  echo "dll ok: ${f##*:} $(basename "${f%:*}")"
done
grep -aq '\[voodoo-cleanroom 0.1.106-pgo124h\]' "$DA" || { echo "!!! $DA lacks its build tag - not run"; exit 1; }
grep -aq '\[voodoo-cleanroom 0.1.107-pgo124h\]' "$DB" || { echo "!!! $DB lacks its build tag - not run"; exit 1; }
grep -aq '\[voodoo-cleanroom 0.1.100\]' "$D100" || { echo "!!! $D100 lacks its build tag - not run"; exit 1; }
for f in $TG/box_state.py $LG $GG $UG/icdlog.py $RESTORE $TS $XSHOT $FC $S/gatesum.py $S/checks/mkcells.py \
         $S/checks/hwmhz.py $S/pieces.txt scripts/benchmarks/v56k_aa_round.py scripts/fleet/boxbusy.py \
         scripts/fleet/deployhold.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
export PYTHONDONTWRITEBYTECODE=1
python3 $S/checks/mkcells.py --check $S || { echo "!!! the cells files are not the plan - not run"; exit 1; }
python3 $S/gatesum.py --selftest > /dev/null || { python3 $S/gatesum.py --selftest; echo "!!! gatesum.py selftest failed"; exit 1; }
echo "gatesum.py selftest OK"
python3 $S/checks/hwmhz.py --selftest > /dev/null || { echo "!!! hwmhz.py selftest failed"; exit 1; }
python3 $GG --selftest > /dev/null || { echo "!!! games_gone.py selftest failed"; exit 1; }
python3 scripts/fleet/boxbusy.py --selftest > /dev/null || { echo "!!! boxbusy.py selftest failed"; exit 1; }
echo "hwmhz.py, games_gone.py, boxbusy.py selftests OK"
PIECES=$(grep -v '^#' $S/pieces.txt)
DRYTMP=$(mktemp -d)
trap 'rm -rf "$DRYTMP"' EXIT
while read -r -u 3 piece arm reboot cf; do
  python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots --cells-file $S/$cf \
    --outdir "$DRYTMP/$piece" --dry-run > "$DRYTMP/$piece.txt" 2>&1 \
    || { tail -3 "$DRYTMP/$piece.txt"; echo "!!! v56k_aa_round.py refuses $cf (--dry-run) - not run"; exit 1; }
  echo "$cf: accepted by v56k_aa_round.py --dry-run ($(grep -c 'v56k_bench.py' "$DRYTMP/$piece.txt") cells, arm $arm)"
done 3<<< "$PIECES"
python3 $XSHOT $TS --help > "$DRYTMP/trishot_help.txt" 2>&1
for o in --title --depth --lane --at --env --texmode quake3 rtcw retrogl; do
  grep -q -- "$o" "$DRYTMP/trishot_help.txt" || { echo "!!! trishot.py --help does not know $o - not run"; exit 1; }
done
echo "trishot.py (through xshot.py) takes every option the shots pass"

arm_dll() { case $1 in A) echo "$DA";; B|Z) echo "$DB";; esac; }
arm_md5() { case $1 in A) echo ${MA:0:8};; B|Z) echo ${MB:0:8};; esac; }
# the shots: label arm title depth [trishot args]
SHOTS="q3_A A quake3 32
q3_B B quake3 32
q3_Ar A quake3 32
q3_Z B quake3 32 --env RETROGL_TRILINEAR=0
q3_Ad A quake3 32 --env RETROGL_TRILINEAR=dither
rt_A A rtcw 16
rt_B B rtcw 16
rt_Ar A rtcw 16"
FCPAIRS="q3_A q3_B q3_A q3_Ar q3_A q3_Z q3_Ad q3_B rt_A rt_B rt_A rt_Ar"

if [ "$DRY" = 1 ]; then
  echo "DRY (not run): boxbusy.py $HOST --wait 7200 --every 60; deployhold hold $HOST 480 by '$HOLDBY'"
  echo "DRY (not run): checks/hwmhz.py --out hwprofile.txt (cpu.mhz >= 1950 or not run)"
  echo "DRY (not run): box_state.py --glide 1a9c053b --icd 5599d4d2 (deployed) | box_state.py (old: d2c099dc / aa5b20e2)" \
       "> box_state_before.txt; local_glides.py; games_gone.py --mine none"
  last=""
  while read -r -u 3 piece arm reboot cf; do
    if [ "$arm" != "$last" ]; then
      echo "DRY (not run): arm $arm: games_gone.py --mine $IMAGES; restore_icd.py --icd $(basename "$(arm_dll $arm)") --want $(arm_md5 $arm) --local"
      last=$arm
    fi
    echo "DRY (not run): piece $piece (arm $arm$([ "$reboot" = 1 ] && echo ', safe-reboot: the clean boot' || echo ', --no-reboot')):" \
         "icdlog clear; V56K_CLEANROOM_ICD=$(basename "$(arm_dll $arm)") v56k_aa_round.py --cfg 5 --no-shots" \
         "--stop-on-cell-failure --cells-file $cf --outdir round_$piece; icdlog fetch icdlog_$piece.log"
  done 3<<< "$PIECES"
  while read -r -u 3 label arm title depth rest; do
    echo "DRY (not run): shot $label: arm $arm installed; icdlog clear; V56K_CLEANROOM_ICD=$(basename "$(arm_dll $arm)")" \
         "xshot.py trishot.py $label --title $title --depth $depth ${rest:+$rest }--lane retrogl --at 300; icdlog fetch icdlog_shot_$label.log"
  done 3<<< "$SHOTS"
  echo "DRY (not run): framecmp.py shots $FCPAIRS > framecmp.txt"
  echo "DRY (not run): put back: games_gone.py; restore_icd.py --icd <the ICD found: 5599d4d2 deployed | aa5b20e2 old> --local; box_state.py > box_state_after.txt"
  echo "DRY (not run): gatesum.py $S --state <deployed|old> > gatesum.txt"
  echo "DRY RUN OK"
  exit 0
fi

# ---- refuse to overwrite evidence ----
LEFT=""
for x in $S/round_* $S/shots $S/icdlog_*.log $S/trishot_*.log $S/framecmp.txt $S/gatesum.txt $S/hwprofile.txt \
         $S/box_state_*.txt $S/local_glides_*.txt; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
[ -z "$LEFT" ] || { echo "!!! evidence of an earlier run is here - move it aside (it is evidence) - not run:$LEFT"; exit 1; }
exec > >(tee -a $S/run_step.log) 2>&1
echo "start $(date '+%F %T')"

# ---- 1. nobody at the box; the hold ----
python3 scripts/fleet/boxbusy.py $HOST --wait 7200 --every 60 > $S/boxbusy_before.txt 2>&1 \
  || { cat $S/boxbusy_before.txt; echo "!!! .124 was not idle (or did not answer) for 2 h - not run"; exit 1; }
tail -2 $S/boxbusy_before.txt
hold() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
r=d.hold('$HOST', $1, '$HOLDBY', why='ICD 0.1.107 trilinear-default gate (perf_0102/icd0107trilin)'); print('held until', r['until_text'])"; }
hold 480 || { echo "!!! no deployhold - not run"; exit 1; }
release() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
print('hold released' if d.release('$HOST', by='$HOLDBY') else '!!! this step held nothing at exit')"; }
trap 'rm -rf "$DRYTMP"; release' EXIT

# ---- 2. the clock ----
python3 $S/checks/hwmhz.py --host $HOST --out $S/hwprofile.txt \
  || { echo "!!! .124's CPU clock is not the one the baselines knew (or HWPROFILE did not answer) - not run"; exit 1; }

# ---- 3. the box as found ----
if python3 $TG/box_state.py --glide 1a9c053b --icd 5599d4d2 > $S/box_state_before.txt 2>&1; then
  STATE=deployed FOUND=$DA FOUNDM=5599d4d2 BS="--glide 1a9c053b --icd 5599d4d2"
else
  mv $S/box_state_before.txt $S/box_state_before_notdeployed.txt
  if python3 $TG/box_state.py > $S/box_state_before.txt 2>&1; then
    STATE=old FOUND=$D100 FOUNDM=aa5b20e2 BS=""
  else
    cat $S/box_state_before_notdeployed.txt $S/box_state_before.txt
    echo "!!! .124 is neither 094k 1a9c053b + ICD 5599d4d2 nor 094g d2c099dc + ICD 0.1.100 aa5b20e2 - not run"
    exit 1
  fi
fi
cat $S/box_state_before.txt
echo "box state $STATE: every arm runs over its system32 glide3x (never written here); ICD $FOUNDM goes back at the end"
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is there - not run"; exit 1; }
python3 $GG --host $HOST --mine none > $S/games_gone_before.txt 2>&1 \
  || { cat $S/games_gone_before.txt; echo "!!! a game runs on .124 - not run"; exit 1; }

TOUCHED=0
put_back() {
  [ "$TOUCHED" = 1 ] || return 0
  echo "== put back $(date +%H:%M:%S): ICD $FOUNDM"
  python3 $GG --host $HOST --mine $IMAGES || echo "!!! a game still runs - the put-back may fail on its file"
  local i
  for i in 1 2 3; do
    python3 $RESTORE --host $HOST --icd "$FOUND" --want $FOUNDM --local && break
    echo "!!! restore_icd.py try $i failed"; sleep 60
  done
  python3 $TG/box_state.py $BS > $S/box_state_after.txt 2>&1 \
    && echo "box back as found ($STATE)" \
    || { cat $S/box_state_after.txt; echo "!!! .124 is NOT back as found - put ICD $FOUNDM back by hand ($FOUND)"; }
  TOUCHED=0
}
trap 'put_back; rm -rf "$DRYTMP"; release' EXIT
trap 'echo "!!! interrupted"; exit 130' INT TERM

install_arm() {   # install_arm <arm>: the arm's DLL as the system ICD and beside Quake II/III, read back
  python3 $GG --host $HOST --mine $IMAGES > /dev/null 2>&1 || { echo "!!! a game still runs before arm $1"; return 1; }
  TOUCHED=1
  python3 $RESTORE --host $HOST --icd "$(arm_dll $1)" --want $(arm_md5 $1) --local \
    || { echo "!!! arm $1 could not be installed"; return 1; }
}

# ---- 4. the pieces ----
ok=1 last=""
while read -r -u 3 piece arm reboot cf; do
  [ $ok = 1 ] || break
  if [ "$arm" != "$last" ]; then install_arm $arm || { ok=0; break; }; last=$arm; fi
  n=$(python3 -c "import json; print(len(json.load(open('$S/$cf'))))")
  m=$(( n * CELL_MIN + 30 )); [ $m -gt 720 ] && m=720      # deployhold's ceiling is 12 h
  hold $m > /dev/null || echo "!!! the hold could not be refreshed"
  flags="--no-reboot"
  if [ "$reboot" = 1 ]; then
    flags=""
    python3 scripts/fleet/boxbusy.py $HOST > $S/boxbusy_reboot.txt 2>&1 \
      || { cat $S/boxbusy_reboot.txt; echo "!!! someone is at .124 before the reboot - stopped"; ok=0; break; }
  fi
  echo "== piece $piece $(date +%H:%M:%S): arm $arm $(arm_md5 $arm) ${flags:-(safe-reboot)}"
  python3 $UG/icdlog.py --host $HOST clear > /dev/null || echo "!!! icdlog clear ($piece)"
  V56K_CLEANROOM_ICD=$(arm_dll $arm) python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots \
    $flags --stop-on-cell-failure --cell-timeout $((CELL_MIN * 60)) --cells-file $S/$cf --outdir $S/round_$piece \
    > $S/round_$piece.log 2>&1 || { echo "!!! piece $piece rc=$?"; ok=0; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $S/round_$piece.log
  python3 $UG/icdlog.py --host $HOST fetch $S/icdlog_$piece.log > /dev/null 2>&1 || echo "!!! icdlog fetch ($piece)"
  grep -h "trilinear:" $S/icdlog_$piece.log 2>/dev/null | sort | uniq -c
done 3<<< "$PIECES"

# ---- 5. the frames ----
if [ $ok = 1 ]; then
  mkdir -p $S/shots
  while read -r -u 3 label arm title depth rest; do
    install_arm $arm || { ok=0; break; }
    hold 480 > /dev/null || echo "!!! the hold could not be refreshed"
    echo "== shot $label $(date +%H:%M:%S): arm $arm $title ${depth}bpp $rest"
    python3 $UG/icdlog.py --host $HOST clear > /dev/null || echo "!!! icdlog clear (shot $label)"
    # shellcheck disable=SC2086
    V56K_CLEANROOM_ICD=$(arm_dll $arm) TRISHOT_DIR=$PWD/$S/shots python3 $XSHOT $TS $label --title $title \
      --depth $depth $rest --lane retrogl --at 300 > $S/trishot_$label.log 2>&1 || echo "!!! trishot $label rc=$?"
    grep -hE "^still:|Traceback|Error" $S/trishot_$label.log | head -3
    python3 $UG/icdlog.py --host $HOST fetch $S/icdlog_shot_$label.log > /dev/null 2>&1 || echo "!!! icdlog fetch (shot $label)"
  done 3<<< "$SHOTS"
  # shellcheck disable=SC2086
  python3 $FC $S/shots $FCPAIRS > $S/framecmp.txt 2>&1 || echo "!!! framecmp.py rc=$?"
  cat $S/framecmp.txt
fi

# ---- 6 + 7 ----
put_back
python3 $LG > $S/local_glides_after.txt 2>&1 || echo "!!! a game-local glide3x.dll is there after the gate"
python3 $S/gatesum.py $S --state $STATE > $S/gatesum.txt 2>&1
rc=$?
cat $S/gatesum.txt
echo "end $(date '+%F %T') (gatesum rc $rc)"
exit $rc
