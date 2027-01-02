#!/bin/bash
# DEPLOY ICD 0.1.107-pgo124h db0685a6 (RETROGL_TRILINEAR=dither is the default), second try, PAIRED in one
# clean boot (clean-room lane, 2027-01-02). User decision: remaining-work item 4 (trilinear becomes the
# default), an explicit 3dfx driver change. The first try (../deploy0107) rolled back when two bilinear cells
# came 0.1 fps under floors of 1 % below the lower of two runs from an EARLIER boot (Quake III x16 162.7 vs
# 162.8, RtCW x16 101.7 vs 101.8). This step measures its own baseline in the same boot: A1 B1 A2 B2.
# README.md has the decision rules, written before the run; pairsum.py applies them.
#
#   A  0.1.106-pgo124h 5599d4d2  every census site today; $PGO_ARCHIVE (not in git)
#   B  0.1.107-pgo124h db0685a6  ~/.retro-fleet/v5-builds/icd0107trilin (not in git)
#   Glide 094k C 1a9c053b in system32: NEVER written by this step, checked before and after
#   rollback: every census site := its own BEFORE bytes (icd_sites.py backup, 5599d4d2 expected)
#
#  0. host: both ICDs by full md5 + build tag; the tools' selftests; every cells file through
#     v56k_aa_round.py --dry-run
#  1. boxbusy.py --wait 7200; this step's deployhold (by name, released by name at exit)
#  2. hwmhz.py: HWPROFILE cpu.mhz >= 1950, or not run
#  3. box_state.py --glide 1a9c053b --icd 5599d4d2; local_glides.py; texmodes.py (DOWNLOAD only) ->
#     texmodes_before.txt + texmodes.json; icd_sites.py census + backup ($BACKUP); games_gone.py --mine none
#  4. the rounds of pieces.txt in order, each with every census site set to its arm's ICD and read back:
#     a1 (A, safe-reboot: the one clean boot), b1 (B), a2 (A), b2 (B), all cfg 5 --no-shots, each cell
#     warm + r1 + r2; C:\retrogl.log cleared before and fetched after each round (icdlog_<round>.log)
#  5. pairsum.py -> pairsum.txt. PASS: every site stays db0685a6 (b2 left it there), checked.
#     Anything else (or an early end, from the EXIT trap): icd_sites.py rollback -> 5599d4d2, checked.
#
#   bash run_deploy.sh            the real step (touches .124; about 3 h)
#   DRY=1 bash run_deploy.sh      host only: step 0, the plan printed
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107c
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
BACKUP=${BACKUP:-$HOME/.retro-fleet/v5-builds/deploy0107c-backup}
DNEW=$B_DIR/opengl32_retail_v0.1.107-pgo124h_db0685a6.dll
DOLD=$PGO_ARCHIVE/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll
MNEW=db0685a67f7ca526e6b4404667665b00 MOLD=5599d4d24d7e7fbc561f6a105bb03372
HOLDBY="deploy0107c run_deploy.sh pid $$"
ROUND_IMAGES=quake2.exe,quake3.exe,wolfsp.exe,hl.exe,unrealtournament.exe,serioussam.exe
CELL_MIN=40

for f in "$DNEW:$MNEW" "$DOLD:$MOLD"; do
  [ -f "${f%:*}" ] || { echo "!!! ${f%:*} is missing"; exit 1; }
  [ "$(md5sum < "${f%:*}" | cut -c1-32)" = "${f##*:}" ] || { echo "!!! ${f%:*} is not ${f##*:}"; exit 1; }
  echo "dll ok: ${f##*:} $(basename "${f%:*}")"
done
grep -aq '\[voodoo-cleanroom 0.1.107-pgo124h\]' "$DNEW" || { echo "!!! $DNEW lacks its build tag"; exit 1; }
grep -aq '\[voodoo-cleanroom 0.1.106-pgo124h\]' "$DOLD" || { echo "!!! $DOLD lacks its build tag"; exit 1; }
for f in $TG/box_state.py $LG $GG $UG/icdlog.py $SITES $HWMHZ $S/pairsum.py $S/texmodes.py $S/pieces.txt \
         scripts/benchmarks/v56k_aa_round.py scripts/fleet/boxbusy.py scripts/fleet/deployhold.py; do
  [ -f "$f" ] || { echo "!!! $f is missing"; exit 1; }
done
export PYTHONDONTWRITEBYTECODE=1
python3 $SITES --selftest > /dev/null || { echo "!!! icd_sites.py selftest failed"; exit 1; }
python3 $GG --selftest > /dev/null || { echo "!!! games_gone.py selftest failed"; exit 1; }
python3 scripts/fleet/boxbusy.py --selftest > /dev/null || { echo "!!! boxbusy.py selftest failed"; exit 1; }
python3 $HWMHZ --selftest > /dev/null || { echo "!!! hwmhz.py selftest failed"; exit 1; }
python3 $S/pairsum.py --selftest || { echo "!!! pairsum.py selftest failed"; exit 1; }
python3 $S/texmodes.py --selftest || { echo "!!! texmodes.py selftest failed"; exit 1; }
echo "selftests OK: icd_sites, games_gone, boxbusy, hwmhz, pairsum, texmodes"
PIECES=$(grep -v '^#' $S/pieces.txt)
DRYTMP=$(mktemp -d)
while read -r -u 3 rnd arm reboot cf; do
  python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots --cells-file $S/$cf \
    --outdir "$DRYTMP/$rnd" --dry-run > "$DRYTMP/$rnd.txt" 2>&1 \
    || { tail -3 "$DRYTMP/$rnd.txt"; echo "!!! v56k_aa_round.py refuses $cf (--dry-run)"; rm -rf "$DRYTMP"; exit 1; }
  echo "$cf: accepted by v56k_aa_round.py --dry-run ($(python3 -c "import json;print(len(json.load(open('$S/$cf'))))") cells, arm $arm)"
done 3<<< "$PIECES"
rm -rf "$DRYTMP"
arm_dll() { case $1 in A) echo "$DOLD";; B) echo "$DNEW";; esac; }
arm_md5() { case $1 in A) echo 5599d4d2;; B) echo db0685a6;; esac; }

if [ "$DRY" = 1 ]; then
  echo "DRY (not run): boxbusy.py $HOST --wait 7200 --every 60; deployhold hold $HOST 300 by '$HOLDBY'"
  echo "DRY (not run): hwmhz.py --out hwprofile.txt (cpu.mhz >= 1950 or not run)"
  echo "DRY (not run): box_state.py --glide 1a9c053b --icd 5599d4d2 > box_state_before.txt; local_glides.py"
  echo "DRY (not run): texmodes.py --out texmodes_before.txt --json texmodes.json (DOWNLOAD only)"
  echo "DRY (not run): icd_sites.py census --out census_before.json --backup $BACKUP (every site must be 5599d4d2); games_gone.py --mine none"
  while read -r -u 3 rnd arm reboot cf; do
    echo "DRY (not run): round $rnd: games_gone.py --mine $ROUND_IMAGES; icd_sites.py deploy --icd $(basename "$(arm_dll $arm)") --want $(arm_md5 $arm);" \
         "icdlog clear; V56K_CLEANROOM_ICD=$(basename "$(arm_dll $arm)") v56k_aa_round.py --cfg 5 --no-shots" \
         "$([ "$reboot" = 1 ] && echo '(safe-reboot: the clean boot)' || echo '--no-reboot') --stop-on-cell-failure --cells-file $cf --outdir round_$rnd;" \
         "icdlog fetch icdlog_$rnd.log"
  done 3<<< "$PIECES"
  echo "DRY (not run): pairsum.py $S > pairsum.txt -> PASS: icd_sites.py check --want db0685a6 + box_state --icd db0685a6 | else icd_sites.py rollback (5599d4d2)"
  echo "DRY RUN OK"
  exit 0
fi

LEFT=""
for x in $S/round_* $S/census_before.json $S/box_state_*.txt $S/pairsum.txt $S/icdlog_*.log $S/texmodes.json; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
[ -z "$LEFT" ] || { echo "!!! evidence of an earlier run is here - move it aside - not run:$LEFT"; exit 1; }
echo "start $(date '+%F %T')"
python3 scripts/fleet/boxbusy.py $HOST --wait 7200 --every 60 > $S/boxbusy_before.txt 2>&1 \
  || { cat $S/boxbusy_before.txt; echo "!!! .124 was not idle (or did not answer) for 2 h - not run"; exit 1; }
tail -2 $S/boxbusy_before.txt
hold() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
r=d.hold('$HOST', $1, '$HOLDBY', why='deploy ICD 0.1.107-pgo124h, paired (perf_0102/deploy0107c)'); print('held until', r['until_text'])"; }
release() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
print('hold released' if d.release('$HOST', by='$HOLDBY') else '!!! this step held nothing at exit')"; }
hold 300 || { echo "!!! no deployhold - not run"; exit 1; }
trap 'release' EXIT

python3 $HWMHZ --host $HOST --out $S/hwprofile.txt \
  || { echo "!!! .124's CPU clock is below 1950 MHz (or HWPROFILE did not answer) - not run"; exit 1; }
python3 $TG/box_state.py --glide 1a9c053b --icd 5599d4d2 > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not 094k 1a9c053b + ICD 5599d4d2 - not run"; exit 1; }
cat $S/box_state_before.txt
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is there - not run"; exit 1; }
python3 $S/texmodes.py --host $HOST --out $S/texmodes_before.txt --json $S/texmodes.json \
  || { echo "!!! the archived texture modes could not be read - not run"; exit 1; }
python3 $SITES census --out $S/census_before.json --backup "$BACKUP" | tee $S/census_before.txt
[ "${PIPESTATUS[0]}" = 0 ] || { echo "!!! the census was refused - not run"; exit 1; }
python3 -c "
import json,sys; s=json.load(open('$S/census_before.json'))['sites']
bad=[x['path'] for x in s if not x['md5'].startswith('5599d4d2')]
sys.exit('!!! census sites not 5599d4d2: %s' % bad if bad else 0)" || { echo "!!! not run"; exit 1; }
python3 $GG --host $HOST --mine none > $S/games_gone_before.txt 2>&1 \
  || { cat $S/games_gone_before.txt; echo "!!! a game runs on .124 - not run"; exit 1; }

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
  python3 $LG > $S/local_glides_after.txt 2>&1 || cat $S/local_glides_after.txt
  echo "ROLLED BACK $(date '+%F %T')"
  TOUCHED=0
  exit 1
}
trap '[ "$TOUCHED" = 1 ] && [ "$DONE" = 0 ] && rollback "the step ended early"; release' EXIT
trap 'echo "!!! interrupted"; exit 130' INT TERM

TOUCHED=1
ok=1
while read -r -u 3 rnd arm reboot cf; do
  python3 $GG --host $HOST --mine $ROUND_IMAGES > /dev/null 2>&1 || { echo "!!! a game still runs before round $rnd"; ok=0; break; }
  python3 $SITES deploy --census $S/census_before.json --icd "$(arm_dll $arm)" --want $(arm_md5 $arm) > $S/deploy_$rnd.log 2>&1 \
    || { cat $S/deploy_$rnd.log; echo "!!! round $rnd: the sites did not read back $(arm_md5 $arm)"; ok=0; break; }
  n=$(python3 -c "import json; print(len(json.load(open('$S/$cf'))))")
  hold $(( n * 5 + 60 )) > /dev/null || echo "!!! the hold could not be refreshed"
  flags="--no-reboot"
  if [ "$reboot" = 1 ]; then
    flags=""
    python3 scripts/fleet/boxbusy.py $HOST > $S/boxbusy_reboot.txt 2>&1 \
      || { cat $S/boxbusy_reboot.txt; echo "!!! someone is at .124 before the reboot - stopped"; ok=0; break; }
  fi
  echo "== round $rnd $(date +%H:%M:%S): arm $arm $(arm_md5 $arm) ${flags:-(safe-reboot)}"
  python3 $UG/icdlog.py --host $HOST clear > /dev/null || echo "!!! icdlog clear ($rnd)"
  V56K_CLEANROOM_ICD=$(arm_dll $arm) python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots \
    $flags --stop-on-cell-failure --cell-timeout $((CELL_MIN * 60)) --cells-file $S/$cf --outdir $S/round_$rnd \
    > $S/round_$rnd.log 2>&1 || { echo "!!! round $rnd rc=$?"; ok=0; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $S/round_$rnd.log
  python3 $UG/icdlog.py --host $HOST fetch $S/icdlog_$rnd.log > /dev/null 2>&1 || echo "!!! icdlog fetch ($rnd)"
  grep -h "trilinear:" $S/icdlog_$rnd.log 2>/dev/null | sort | uniq -c
  [ $ok = 1 ] || break
done 3<<< "$PIECES"

python3 $S/pairsum.py $S | tee $S/pairsum.txt
PRC=${PIPESTATUS[0]}
[ $ok = 1 ] || rollback "a round did not finish (see above)"
[ $PRC = 0 ] || rollback "pairsum.py: $(tail -1 $S/pairsum.txt)"

python3 $GG --host $HOST --mine $ROUND_IMAGES > /dev/null 2>&1 || echo "!!! a game still runs after b2"
python3 $SITES check --census $S/census_before.json --want db0685a6 | tee $S/sites_after.txt
SRC=${PIPESTATUS[0]}
python3 $TG/box_state.py --glide 1a9c053b --icd db0685a6 > $S/box_state_after.txt 2>&1
BSRC=$?; cat $S/box_state_after.txt
python3 $LG | tee $S/local_glides_after.txt
[ $BSRC = 0 ] && [ $SRC = 0 ] || rollback "after b2 a site or system32 is not the deployed pair"
DONE=1
echo "DEPLOYED $(date '+%F %T'): ICD db0685a6 (0.1.107-pgo124h) at every census site, system32 glide3x 1a9c053b untouched"
