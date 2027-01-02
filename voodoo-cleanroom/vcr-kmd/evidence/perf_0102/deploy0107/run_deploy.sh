#!/bin/bash
# DEPLOY ICD 0.1.107-pgo124h db0685a6 (RETROGL_TRILINEAR=dither is the default) as .124's system ICD and
# at every game-local site (clean-room lane, 2027-01-02). User decision: remaining-work item 4, trilinear
# becomes the default - an explicit 3dfx driver change. The 0.1.107 gate (../icd0107trilin) was VALID,
# NOT-PASS on a wrong premise: its S1 rule treated Quake II as a title the default does not touch, and
# .124's archived baseq2\config.cfg asks for GL_LINEAR_MIPMAP_LINEAR; ../q2attrib showed the same 7 % with
# the plain builds, i.e. the dither's own, known cost. README.md here has the decision rules, written
# before the run, with each title's floor chosen by the texture mode it really runs with
# (texmodes_before.txt, and each row's logged texture_mode).
#
#   ICD (new)      0.1.107-pgo124h db0685a6  ~/.retro-fleet/v5-builds/icd0107trilin (not in git)
#   ICD (replaced) 0.1.106-pgo124h 5599d4d2  every census site today (perf_1229/deploy0106pgo)
#   Glide          094k C 1a9c053b in system32: NEVER written by this step, checked before and after
#   rollback: every census site := its own BEFORE bytes (icd_sites.py backup, 5599d4d2 expected)
#
#  0. host: both ICDs by full md5 + build tag; the tools' selftests; cells_smoke.json through
#     v56k_aa_round.py --dry-run; smoke_check.py --selftest
#  1. boxbusy.py --wait 7200; this step's deployhold (by name, released by name at exit)
#  2. hwmhz.py: HWPROFILE cpu.mhz >= 1950, or not deployed
#  3. box_state.py --glide 1a9c053b --icd 5599d4d2; local_glides.py; icd_sites.py census + backup
#     ($BACKUP); games_gone.py --mine none
#  4. icd_sites.py deploy db0685a6 at every site, read back; box_state.py --icd db0685a6
#  5. icdlog clear; smoke round (one clean cfg 5 boot via safe-reboot.py, a warm-up + one cell per title,
#     V56K_CLEANROOM_ICD = the deployed db0685a6); icdlog fetch -> icdlog_smoke.log
#  6. smoke_check.py -> keep, or roll back (EXIT trap too): games_gone, icd_sites.py rollback, box_state
#     --icd 5599d4d2 -> box_state_after.txt
#
#   bash run_deploy.sh            the real step (touches .124)
#   DRY=1 bash run_deploy.sh      host only: step 0, the plan printed
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107
EV=voodoo-cleanroom/vcr-kmd/evidence
TG=$EV/perf_1220/trilist/gate
LG=$EV/perf_1222/glide094k/local_glides.py
GG=$EV/perf_1223/icd0106/games_gone.py
UG=$EV/perf_1220/ubcolor/gate
SITES=$EV/perf_1229/deploy0106pgo/icd_sites.py
HWMHZ=$EV/perf_0102/icd0107trilin/checks/hwmhz.py
HOST=192.168.1.124
DRY=${DRY:-0}
PGO_ARCHIVE=${PGO_ARCHIVE:-$HOME/.retro-fleet/v5-builds/q2once-1223-full}
B_DIR=${B_DIR:-$HOME/.retro-fleet/v5-builds/icd0107trilin}
BACKUP=${BACKUP:-$HOME/.retro-fleet/v5-builds/deploy0107-backup}
DNEW=$B_DIR/opengl32_retail_v0.1.107-pgo124h_db0685a6.dll
DOLD=$PGO_ARCHIVE/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll
MNEW=db0685a67f7ca526e6b4404667665b00 MOLD=5599d4d24d7e7fbc561f6a105bb03372
HOLDBY="deploy0107 run_deploy.sh pid $$"
ROUND_IMAGES=quake2.exe,quake3.exe,wolfsp.exe,hl.exe,unrealtournament.exe,serioussam.exe

for f in "$DNEW:$MNEW" "$DOLD:$MOLD"; do
  [ -f "${f%:*}" ] || { echo "!!! ${f%:*} is missing"; exit 1; }
  [ "$(md5sum < "${f%:*}" | cut -c1-32)" = "${f##*:}" ] || { echo "!!! ${f%:*} is not ${f##*:}"; exit 1; }
  echo "dll ok: ${f##*:} $(basename "${f%:*}")"
done
grep -aq '\[voodoo-cleanroom 0.1.107-pgo124h\]' "$DNEW" || { echo "!!! $DNEW lacks its build tag"; exit 1; }
grep -aq '\[voodoo-cleanroom 0.1.106-pgo124h\]' "$DOLD" || { echo "!!! $DOLD lacks its build tag"; exit 1; }
for f in $TG/box_state.py $LG $GG $UG/icdlog.py $SITES $HWMHZ $S/smoke_check.py $S/cells_smoke.json \
         $S/texmodes_before.txt scripts/benchmarks/v56k_aa_round.py scripts/fleet/boxbusy.py scripts/fleet/deployhold.py; do
  [ -f "$f" ] || { echo "!!! $f is missing"; exit 1; }
done
export PYTHONDONTWRITEBYTECODE=1
python3 $SITES --selftest > /dev/null || { echo "!!! icd_sites.py selftest failed"; exit 1; }
python3 $GG --selftest > /dev/null || { echo "!!! games_gone.py selftest failed"; exit 1; }
python3 scripts/fleet/boxbusy.py --selftest > /dev/null || { echo "!!! boxbusy.py selftest failed"; exit 1; }
python3 $HWMHZ --selftest > /dev/null || { echo "!!! hwmhz.py selftest failed"; exit 1; }
python3 $S/smoke_check.py --selftest || { echo "!!! smoke_check.py selftest failed"; exit 1; }
echo "selftests OK: icd_sites, games_gone, boxbusy, hwmhz, smoke_check"
DRYTMP=$(mktemp -d)
python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots --cells-file $S/cells_smoke.json \
  --outdir "$DRYTMP/r" --dry-run > "$DRYTMP/r.txt" 2>&1 \
  || { tail -3 "$DRYTMP/r.txt"; echo "!!! v56k_aa_round.py refuses cells_smoke.json (--dry-run)"; exit 1; }
echo "cells_smoke.json: accepted by v56k_aa_round.py --dry-run ($(python3 -c "import json;print(len(json.load(open('$S/cells_smoke.json'))))") cells)"
rm -rf "$DRYTMP"

if [ "$DRY" = 1 ]; then
  echo "DRY (not run): boxbusy.py $HOST --wait 7200 --every 60; deployhold hold $HOST 240 by '$HOLDBY'"
  echo "DRY (not run): hwmhz.py --out hwprofile.txt (cpu.mhz >= 1950 or not deployed)"
  echo "DRY (not run): box_state.py --glide 1a9c053b --icd 5599d4d2 > box_state_before.txt; local_glides.py"
  echo "DRY (not run): icd_sites.py census --out census_before.json --backup $BACKUP (every site must be 5599d4d2)"
  echo "DRY (not run): games_gone.py --mine none; icd_sites.py deploy --icd $(basename $DNEW) --want db0685a6"
  echo "DRY (not run): box_state.py --glide 1a9c053b --icd db0685a6 > box_state_deployed.txt"
  echo "DRY (not run): icdlog clear; V56K_CLEANROOM_ICD=$(basename $DNEW) v56k_aa_round.py --cfg 5 --no-shots --cells-file cells_smoke.json --outdir round_smoke; icdlog fetch icdlog_smoke.log"
  echo "DRY (not run): smoke_check.py round_smoke.log cells_smoke.json round_smoke icdlog_smoke.log -> keep, or icd_sites.py rollback (5599d4d2)"
  echo "DRY RUN OK"
  exit 0
fi

LEFT=""
for x in $S/round_smoke $S/census_before.json $S/box_state_*.txt $S/smoke_check.txt $S/icdlog_smoke.log; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
[ -z "$LEFT" ] || { echo "!!! evidence of an earlier run is here - move it aside - not deployed:$LEFT"; exit 1; }
echo "start $(date '+%F %T')"
python3 scripts/fleet/boxbusy.py $HOST --wait 7200 --every 60 > $S/boxbusy_before.txt 2>&1 \
  || { cat $S/boxbusy_before.txt; echo "!!! .124 was not idle (or did not answer) for 2 h - not deployed"; exit 1; }
tail -2 $S/boxbusy_before.txt
hold() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
r=d.hold('$HOST', $1, '$HOLDBY', why='deploy ICD 0.1.107-pgo124h (perf_0102/deploy0107)'); print('held until', r['until_text'])"; }
release() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
print('hold released' if d.release('$HOST', by='$HOLDBY') else '!!! this step held nothing at exit')"; }
hold 240 || { echo "!!! no deployhold - not deployed"; exit 1; }
trap 'release' EXIT

python3 $HWMHZ --host $HOST --out $S/hwprofile.txt \
  || { echo "!!! .124's CPU clock is below 1950 MHz (or HWPROFILE did not answer) - not deployed"; exit 1; }
python3 $TG/box_state.py --glide 1a9c053b --icd 5599d4d2 > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not 094k 1a9c053b + ICD 5599d4d2 - not deployed"; exit 1; }
cat $S/box_state_before.txt
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is there - not deployed"; exit 1; }
python3 $SITES census --out $S/census_before.json --backup "$BACKUP" | tee $S/census_before.txt
[ "${PIPESTATUS[0]}" = 0 ] || { echo "!!! the census was refused - not deployed"; exit 1; }
python3 -c "
import json,sys; s=json.load(open('$S/census_before.json'))['sites']
bad=[x['path'] for x in s if not x['md5'].startswith('5599d4d2')]
sys.exit('!!! census sites not 5599d4d2: %s' % bad if bad else 0)" || { echo "!!! not deployed"; exit 1; }
python3 $GG --host $HOST --mine none > $S/games_gone_before.txt 2>&1 \
  || { cat $S/games_gone_before.txt; echo "!!! a game runs on .124 - not deployed"; exit 1; }

TOUCHED=0 DONE=0
rollback() {
  echo "!!! ROLLING BACK: $1"
  python3 $GG --host $HOST --mine $ROUND_IMAGES || echo "!!! a game still runs - the rollback may fail on its file"
  local i ok=0
  for i in 1 2 3; do
    python3 $SITES rollback --census $S/census_before.json --backup "$BACKUP" | tee $S/rollback_icd.log
    [ "${PIPESTATUS[0]}" = 0 ] && { ok=1; break; }
    echo "!!! icd_sites.py rollback try $i failed"; sleep 60
  done
  [ $ok = 1 ] || echo "!!! ICD NOT rolled back everywhere - census_before.json + $BACKUP hold the bytes"
  python3 $TG/box_state.py --glide 1a9c053b --icd 5599d4d2 > $S/box_state_after.txt 2>&1 \
    && echo "box back on 5599d4d2" || { cat $S/box_state_after.txt; echo "!!! .124 is NOT back on 5599d4d2"; }
  python3 $SITES check --census $S/census_before.json --want 5599d4d2 | tee $S/sites_after.txt
  echo "ROLLED BACK $(date '+%F %T')"
  TOUCHED=0
  exit 1
}
trap '[ "$TOUCHED" = 1 ] && [ "$DONE" = 0 ] && rollback "the step ended early"; release' EXIT
trap 'echo "!!! interrupted"; exit 130' INT TERM

TOUCHED=1
python3 $SITES deploy --census $S/census_before.json --icd "$DNEW" --want db0685a6 | tee $S/deploy_icd.log
[ "${PIPESTATUS[0]}" = 0 ] || rollback "the ICD did not read back db0685a6 at every site"
python3 $TG/box_state.py --glide 1a9c053b --icd db0685a6 | tee $S/box_state_deployed.txt
[ "${PIPESTATUS[0]}" = 0 ] || rollback "box_state.py does not see db0685a6 + 1a9c053b"

python3 scripts/fleet/boxbusy.py $HOST > $S/boxbusy_smoke.txt 2>&1 \
  || { cat $S/boxbusy_smoke.txt; rollback "someone is at .124 before the smoke round (it reboots the box)"; }
python3 $UG/icdlog.py --host $HOST clear > /dev/null || echo "!!! icdlog clear failed"
export V56K_CLEANROOM_ICD=$DNEW
python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $S/cells_smoke.json --outdir $S/round_smoke \
  > $S/round_smoke.log 2>&1 || echo "!!! smoke round rc=$?"
hold 240 > /dev/null || echo "!!! the hold could not be refreshed"
python3 $UG/icdlog.py --host $HOST fetch $S/icdlog_smoke.log > /dev/null 2>&1 || echo "!!! icdlog fetch failed"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $S/round_smoke.log
python3 $S/smoke_check.py $S/round_smoke.log $S/cells_smoke.json $S/round_smoke $S/icdlog_smoke.log | tee $S/smoke_check.txt
[ "${PIPESTATUS[0]}" = 0 ] || rollback "the smoke round did not pass (smoke_check.txt)"

python3 $LG | tee $S/local_glides_after.txt
python3 $TG/box_state.py --glide 1a9c053b --icd db0685a6 > $S/box_state_after.txt 2>&1
BSRC=$?; cat $S/box_state_after.txt
python3 $SITES check --census $S/census_before.json --want db0685a6 | tee $S/sites_after.txt
SRC=${PIPESTATUS[0]}
[ $BSRC = 0 ] && [ $SRC = 0 ] || rollback "after the round a site or system32 is not the deployed pair"
DONE=1
echo "DEPLOYED $(date '+%F %T'): ICD db0685a6 (0.1.107-pgo124h) at every census site, system32 glide3x 1a9c053b untouched"
