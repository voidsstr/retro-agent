#!/bin/bash
# DEPLOY ICD 0.1.106-pgo124h + h5 Glide 094k as .124's system drivers (clean-room lane, 2026-12-29).
# User decision 2026-12-29, remaining-work "Waiting on you" items 1 and 15: "make [them] the system
# drivers of the Voodoo 5 6000 on .124" - an explicit 3dfx driver change (CLAUDE.md, drvsafe).
# Adapted from perf_1221/deploy0104/run_deploy.sh (never run; held for that decision). README.md here has
# the decision rules, written before the run.
#
#   ICD   0.1.106-pgo124h 5599d4d2  perf_1223/icd0106pgo B arm (PGO trained on .124 + LTO; in-sample:
#                                   DOOM 3 +9.28 %, Quake III x16 +4.17 %, TSE +4.15 %). Not in git:
#                                   from $PGO_ARCHIVE (~/.retro-fleet/v5-builds/q2once-1223-full)
#   Glide 094k C          1a9c053b  perf_1222/glide094k (094i + the H9 PARTIALROW-32BIT fix; gate PASSED
#                                   2026-12-22). Not in git: from $GLIDE_ARCHIVE (~/.retro-fleet/v5-builds/glide094k)
#   rollback: ICD = each site's own BEFORE bytes (icd_sites.py census backup; 0.1.100 aa5b20e2 expected),
#             Glide = 094g C d2c099dc (perf_1216/glide094, tracked)
#
#  0. the four DLLs by full md5 (and the ICD's build tag)
#  1. boxbusy.py --wait 7200: nobody at .124, two idle looks in a row, or the step does not start
#  2. this step's deployhold (by name; released by name at exit)
#  3. the box as the last job left it: box_state.py (system32 glide3x d2c099dc, ICD aa5b20e2 in system32
#     and beside Quake II/III, no game-local glide3x in the three folders), local_glides.py (nine folders)
#  4. icd_sites.py census: EVERY copy of our ICD in a games folder or as the system ICD, each one's bytes
#     backed up outside git ($BACKUP); OpenGLDrivers read
#  5. games_gone.py --mine none (no game runs: someone else's game is never closed - exit 4 waits/refuses)
#  6. system32\glide3x.dll := 1a9c053b (qx_glide.py stage --expect-now d2c099dc), read back
#  7. every census site := 5599d4d2 (icd_sites.py deploy), read back; box_state.py and icd_sites.py check
#  8. smoke round: one clean cfg 5 boot (v56k_aa_round.py: safe-reboot.py = activation check + PXE hold),
#     one warm-up and one cell per title on the DEPLOYED lanes (V56K_CLEANROOM_ICD = the same 5599d4d2,
#     so a lane's own staging writes the bytes already there). boxbusy.py one look first.
#  9. smoke_check.py (README "Decision"): keep, or roll BOTH back (step 10)
# 10. roll back: games_gone.py --mine <the round's images>, qx_glide.py stage 094g, icd_sites.py rollback,
#     box_state.py (must be the before state again)
# Both are user-mode DLLs read at each game start: the deploy itself needs no reboot.
#
#   bash run_deploy.sh            the real step (touches .124)
#   DRY=1 bash run_deploy.sh      host only: steps 0 and the tools' selftests, the plan printed
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1229/deploy0106pgo
EV=voodoo-cleanroom/vcr-kmd/evidence
TG=$EV/perf_1220/trilist/gate
LG=$EV/perf_1222/glide094k/local_glides.py
QG=$EV/perf_1216/quincunx/qx_glide.py
GG=$EV/perf_1223/icd0106/games_gone.py
SITES=$S/icd_sites.py
HOST=192.168.1.124
DRY=${DRY:-0}
PGO_ARCHIVE=${PGO_ARCHIVE:-$HOME/.retro-fleet/v5-builds/q2once-1223-full}
GLIDE_ARCHIVE=${GLIDE_ARCHIVE:-$HOME/.retro-fleet/v5-builds/glide094k}
BACKUP=${BACKUP:-$HOME/.retro-fleet/v5-builds/deploy0106pgo-backup}
DPGO=$PGO_ARCHIVE/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll
GK=$GLIDE_ARCHIVE/glide3x_h5_094k_c_1a9c053b.dll
D100=$PWD/$EV/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
G94G=$PWD/$EV/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
WICD=5599d4d24d7e7fbc561f6a105bb03372 WGL=1a9c053b882edd6bbd012b5e774d1a4d
HOLDBY="deploy0106pgo run_deploy.sh pid $$"
ROUND_IMAGES=quake2.exe,quake3.exe,wolfsp.exe,hl.exe,unrealtournament.exe,serioussam.exe

for f in "$DPGO:$WICD" "$GK:$WGL" "$D100:aa5b20e20f4d8e4e973c2073b158aa31" "$G94G:d2c099dcec69fad30b6aace6d3eecf5f"; do
  [ -f "${f%:*}" ] || { echo "!!! ${f%:*} is missing"; exit 1; }
  [ "$(md5sum < "${f%:*}" | cut -c1-32)" = "${f##*:}" ] || { echo "!!! ${f%:*} is not ${f##*:}"; exit 1; }
  echo "dll ok: ${f##*:} $(basename "${f%:*}")"
done
grep -aq '\[voodoo-cleanroom 0.1.106-pgo124h\]' "$DPGO" || { echo "!!! $DPGO lacks its build tag"; exit 1; }
grep -aq '\[voodoo-cleanroom 0.1.100\]' "$D100" || { echo "!!! $D100 lacks its build tag"; exit 1; }
python3 $SITES --selftest || exit 1
python3 $GG --selftest > /dev/null || { echo "!!! games_gone.py selftest failed"; exit 1; }
python3 scripts/fleet/boxbusy.py --selftest > /dev/null || { echo "!!! boxbusy.py selftest failed"; exit 1; }
python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots --cells-file $S/cells_smoke.json \
  --outdir "$(mktemp -d)" --dry-run > /dev/null 2>&1 \
  || { echo "!!! v56k_aa_round.py refuses cells_smoke.json (--dry-run)"; exit 1; }
echo "cells_smoke.json: accepted by v56k_aa_round.py --dry-run ($(python3 -c "import json;print(len(json.load(open('$S/cells_smoke.json'))))") cells)"

if [ "$DRY" = 1 ]; then
  echo "DRY (not run): boxbusy.py $HOST --wait 7200 --every 60"
  echo "DRY (not run): deployhold hold $HOST 240 by '$HOLDBY'"
  echo "DRY (not run): box_state.py (d2c099dc / aa5b20e2) > box_state_before.txt; local_glides.py > local_glides_before.txt"
  echo "DRY (not run): icd_sites.py census --out census_before.json --backup $BACKUP"
  echo "DRY (not run): games_gone.py --mine none; qx_glide.py stage $GK --expect-now d2c099dc"
  echo "DRY (not run): icd_sites.py deploy --icd $DPGO --want 5599d4d2; box_state.py --glide 1a9c053b --icd 5599d4d2"
  echo "DRY (not run): V56K_CLEANROOM_ICD=$DPGO v56k_aa_round.py --cfg 5 --no-shots --cells-file cells_smoke.json"
  echo "DRY (not run): smoke_check.py round_smoke.log cells_smoke.json round_smoke -> keep, or rollback (094g + census backup)"
  echo "DRY RUN OK"
  exit 0
fi

echo "start $(date '+%F %T')"
python3 scripts/fleet/boxbusy.py $HOST --wait 7200 --every 60 > $S/boxbusy_before.txt 2>&1 \
  || { cat $S/boxbusy_before.txt; echo "!!! .124 was not idle (or did not answer) for 2 h - not deployed"; exit 1; }
tail -3 $S/boxbusy_before.txt
hold() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
r=d.hold('$HOST', $1, '$HOLDBY', why='deploy ICD 0.1.106-pgo124h + Glide 094k (perf_1229/deploy0106pgo)'); print('held until', r['until_text'])"; }
hold 240 || { echo "!!! no deployhold - not deployed"; exit 1; }
trap 'python3 -c "import sys; sys.path.insert(0,\"scripts/fleet\"); import deployhold as d; print(\"hold released\" if d.release(\"$HOST\", by=\"$HOLDBY\") else \"!!! this step held nothing at exit\")"' EXIT

python3 $TG/box_state.py > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not 094g d2c099dc + ICD 0.1.100 aa5b20e2 - not deployed"; exit 1; }
cat $S/box_state_before.txt
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is there - not deployed"; exit 1; }
python3 $SITES census --out $S/census_before.json --backup "$BACKUP" | tee $S/census_before.txt
[ "${PIPESTATUS[0]}" = 0 ] || { echo "!!! the census was refused - not deployed"; exit 1; }
python3 $GG --host $HOST --mine none > $S/games_gone_before.txt 2>&1 \
  || { cat $S/games_gone_before.txt; echo "!!! a game runs on .124 - not deployed"; exit 1; }

rollback() {
  echo "!!! ROLLING BACK: $1"
  python3 $GG --host $HOST --mine $ROUND_IMAGES || echo "!!! a game still runs - the rollback may fail on its file"
  python3 $QG stage "$G94G" | tee $S/rollback_glide.log
  grep -q -- "-> d2c099dc" $S/rollback_glide.log || grep -q "already" $S/rollback_glide.log \
    || echo "!!! system32 Glide NOT rolled back - put d2c099dc back by hand ($G94G)"
  python3 $SITES rollback --census $S/census_before.json --backup "$BACKUP" | tee $S/rollback_icd.log
  [ "${PIPESTATUS[0]}" = 0 ] || echo "!!! ICD NOT rolled back everywhere - census_before.json + $BACKUP hold the bytes"
  python3 $TG/box_state.py | tee $S/box_state_after_rollback.txt
  echo "ROLLED BACK $(date '+%F %T')"
  exit 1
}

python3 $QG stage "$GK" --expect-now d2c099dc | tee $S/deploy_glide.log
grep -q -- "-> 1a9c053b" $S/deploy_glide.log || rollback "system32 glide3x.dll did not read back 1a9c053b"
python3 $SITES deploy --census $S/census_before.json --icd "$DPGO" --want 5599d4d2 | tee $S/deploy_icd.log
[ "${PIPESTATUS[0]}" = 0 ] || rollback "the ICD did not read back 5599d4d2 at every site"
python3 $TG/box_state.py --glide 1a9c053b --icd 5599d4d2 | tee $S/box_state_deployed.txt
[ "${PIPESTATUS[0]}" = 0 ] || rollback "box_state.py does not see the deployed pair"

python3 scripts/fleet/boxbusy.py $HOST > $S/boxbusy_smoke.txt 2>&1 \
  || { cat $S/boxbusy_smoke.txt; rollback "someone is at .124 before the smoke round (it reboots the box)"; }
export V56K_CLEANROOM_ICD=$DPGO
python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $S/cells_smoke.json --outdir $S/round_smoke \
  > $S/round_smoke.log 2>&1 || echo "!!! smoke round rc=$?"
hold 240 > /dev/null || echo "!!! the hold could not be refreshed"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $S/round_smoke.log
python3 $S/smoke_check.py $S/round_smoke.log $S/cells_smoke.json $S/round_smoke | tee $S/smoke_check.txt
[ "${PIPESTATUS[0]}" = 0 ] || rollback "the smoke round did not pass (smoke_check.txt)"

python3 $LG | tee $S/local_glides_after.txt
python3 $TG/box_state.py --glide 1a9c053b --icd 5599d4d2 | tee $S/box_state_after.txt
[ "${PIPESTATUS[0]}" = 0 ] || echo "!!! the smoke round changed the deployed state - read box_state_after.txt"
python3 $SITES check --census $S/census_before.json --want 5599d4d2 | tee $S/sites_after.txt
[ "${PIPESTATUS[0]}" = 0 ] || echo "!!! a census site is not 5599d4d2 after the round - read sites_after.txt"
echo "DEPLOYED $(date '+%F %T'): system32 glide3x 1a9c053b (094k C), ICD 5599d4d2 (0.1.106-pgo124h) at every census site"
