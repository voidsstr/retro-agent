#!/bin/bash
# The 85 Hz refresh A/B on .124 (clean-room lane, 2027-01-02): remaining-work item 6, unattended by the
# user's decision of 2027-01-02. README.md has the arms, cells and decision rules, written before the run;
# refsum.py applies them.
#
#   A  the games' environment leaves FX_GLIDE_REFRESH_RATE unset: our ICD asks Glide for the highest rate
#      the driver lists at the mode - 1024x768 @100 Hz on .124's CPD-G200 (what the box does today)
#   B  FX_GLIDE_REFRESH_RATE=85 in each game's PROCESS environment (the bench's launch batch, one cell at a
#      time): our ICD asks for 85 Hz, a rate the driver lists at 1024x768 (its modes 153 and 85)
#   Nothing on the box is written by this step: no driver binary, no registry value, no config. The stack
#   (stack.py) and the census sites are read before and after and must read as found.
#
#  0. host: the ICD build the bench stages (db0685a6, the bytes the box already runs) by full md5 + tag;
#     the tools' selftests; every cells file through v56k_aa_round.py --dry-run
#  1. boxbusy.py --wait 7200; this step's deployhold (by name, released by name at exit)
#  2. hwmhz.py: HWPROFILE cpu.mhz >= 1950, or not run
#  3. stack.py --expect (stack_before.json); box_state.py; local_glides.py; icd_sites.py census
#     (census_before.json, every site db0685a6); games_gone.py --mine none
#  4. the rounds of pieces.txt in order: a1 (A, safe-reboot: the one clean boot), b1 (B), a2 (A), b2 (B),
#     all cfg 5 --no-shots, each cell warm + r1 + r2; C:\retrogl.log cleared before, fetched after
#  5. refsum.py -> refsum.txt; then stack.py --compare (stack_after.json), box_state.py, icd_sites.py
#     check, local_glides.py: the box must read as found
#
#   bash run_ab.sh            the real step (touches .124; about 2.5 h)
#   DRY=1 bash run_ab.sh      host only: step 0, the plan printed
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_0102/refresh85
EV=voodoo-cleanroom/vcr-kmd/evidence
TG=$EV/perf_1220/trilist/gate
LG=$EV/perf_1222/glide094k/local_glides.py
GG=$EV/perf_1223/icd0106/games_gone.py
UG=$EV/perf_1220/ubcolor/gate
SITES=$EV/perf_1229/deploy0106pgo/icd_sites.py
HWMHZ=$EV/perf_0102/icd0107trilin/checks/hwmhz.py
HOST=192.168.1.124
DRY=${DRY:-0}
ICDB=${ICDB:-$HOME/.retro-fleet/v5-builds/icd0107trilin/opengl32_retail_v0.1.107-pgo124h_db0685a6.dll}
MICD=db0685a67f7ca526e6b4404667665b00
BACKUP=${BACKUP:-$HOME/.retro-fleet/v5-builds/refresh85-census}
HOLDBY="refresh85 run_ab.sh pid $$"
ROUND_IMAGES=quake2.exe,quake3.exe,wolfsp.exe,unrealtournament.exe
CELL_MIN=40

[ -f "$ICDB" ] || { echo "!!! $ICDB is missing"; exit 1; }
[ "$(md5sum < "$ICDB" | cut -c1-32)" = "$MICD" ] || { echo "!!! $ICDB is not $MICD"; exit 1; }
grep -aq '\[voodoo-cleanroom 0.1.107-pgo124h\]' "$ICDB" || { echo "!!! $ICDB lacks its build tag"; exit 1; }
grep -aq 'FX_GLIDE_REFRESH_RATE' "$ICDB" || { echo "!!! $ICDB does not read FX_GLIDE_REFRESH_RATE"; exit 1; }
echo "icd ok: $MICD $(basename "$ICDB") (reads FX_GLIDE_REFRESH_RATE)"
for f in $TG/box_state.py $LG $GG $UG/icdlog.py $SITES $HWMHZ $S/refsum.py $S/stack.py $S/pieces.txt \
         scripts/benchmarks/v56k_aa_round.py scripts/fleet/boxbusy.py scripts/fleet/deployhold.py; do
  [ -f "$f" ] || { echo "!!! $f is missing"; exit 1; }
done
export PYTHONDONTWRITEBYTECODE=1
python3 $SITES --selftest > /dev/null || { echo "!!! icd_sites.py selftest failed"; exit 1; }
python3 $GG --selftest > /dev/null || { echo "!!! games_gone.py selftest failed"; exit 1; }
python3 scripts/fleet/boxbusy.py --selftest > /dev/null || { echo "!!! boxbusy.py selftest failed"; exit 1; }
python3 $HWMHZ --selftest > /dev/null || { echo "!!! hwmhz.py selftest failed"; exit 1; }
python3 $S/refsum.py --selftest || { echo "!!! refsum.py selftest failed"; exit 1; }
python3 $S/stack.py --selftest || { echo "!!! stack.py selftest failed"; exit 1; }
echo "selftests OK: icd_sites, games_gone, boxbusy, hwmhz, refsum, stack"
PIECES=$(grep -v '^#' $S/pieces.txt)
DRYTMP=$(mktemp -d)
while read -r -u 3 rnd arm reboot cf; do
  python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots --cells-file $S/$cf \
    --outdir "$DRYTMP/$rnd" --dry-run > "$DRYTMP/$rnd.txt" 2>&1 \
    || { tail -3 "$DRYTMP/$rnd.txt"; echo "!!! v56k_aa_round.py refuses $cf (--dry-run)"; rm -rf "$DRYTMP"; exit 1; }
  want=$([ "$arm" = B ] && echo "FX_GLIDE_REFRESH_RATE=85" || echo "FX_GLIDE_REFRESH_RATE= ")
  n=$(grep -c -- "--env $want" "$DRYTMP/$rnd.txt")
  [ "$n" = 15 ] || { echo "!!! $cf: $n of 15 cells carry '--env $want'"; rm -rf "$DRYTMP"; exit 1; }
  echo "$cf: accepted by v56k_aa_round.py --dry-run (15 cells, arm $arm, every one '--env ${want% }')"
done 3<<< "$PIECES"
rm -rf "$DRYTMP"

if [ "$DRY" = 1 ]; then
  echo "DRY (not run): boxbusy.py $HOST --wait 7200 --every 60; deployhold hold $HOST 300 by '$HOLDBY'"
  echo "DRY (not run): hwmhz.py --out hwprofile.txt (cpu.mhz >= 1950 or not run)"
  echo "DRY (not run): stack.py --expect --out stack_before.json; box_state.py --glide 1a9c053b --icd db0685a6; local_glides.py"
  echo "DRY (not run): icd_sites.py census --out census_before.json --backup $BACKUP (every site db0685a6); games_gone.py --mine none"
  while read -r -u 3 rnd arm reboot cf; do
    echo "DRY (not run): round $rnd (arm $arm): games_gone.py --mine $ROUND_IMAGES; icdlog clear;" \
         "V56K_CLEANROOM_ICD=$(basename "$ICDB") v56k_aa_round.py --cfg 5 --no-shots" \
         "$([ "$reboot" = 1 ] && echo '(safe-reboot: the clean boot)' || echo '--no-reboot') --stop-on-cell-failure --cells-file $cf --outdir round_$rnd;" \
         "icdlog fetch icdlog_$rnd.log"
  done 3<<< "$PIECES"
  echo "DRY (not run): refsum.py $S > refsum.txt; stack.py --compare stack_before.json; box_state.py; icd_sites.py check --want db0685a6; local_glides.py"
  echo "DRY RUN OK"
  exit 0
fi

LEFT=""
for x in $S/round_* $S/census_before.json $S/stack_*.json $S/box_state_*.txt $S/refsum.txt $S/icdlog_*.log; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
[ -z "$LEFT" ] || { echo "!!! evidence of an earlier run is here - move it aside - not run:$LEFT"; exit 1; }
echo "start $(date '+%F %T')"
python3 scripts/fleet/boxbusy.py $HOST --wait 7200 --every 60 > $S/boxbusy_before.txt 2>&1 \
  || { cat $S/boxbusy_before.txt; echo "!!! .124 was not idle (or did not answer) for 2 h - not run"; exit 1; }
tail -2 $S/boxbusy_before.txt
hold() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
r=d.hold('$HOST', $1, '$HOLDBY', why='85 Hz refresh A/B (perf_0102/refresh85)'); print('held until', r['until_text'])"; }
release() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
print('hold released' if d.release('$HOST', by='$HOLDBY') else '!!! this step held nothing at exit')"; }
hold 300 || { echo "!!! no deployhold - not run"; exit 1; }
trap 'release' EXIT

python3 $HWMHZ --host $HOST --out $S/hwprofile.txt \
  || { echo "!!! .124's CPU clock is below 1950 MHz (or HWPROFILE did not answer) - not run"; exit 1; }
python3 $S/stack.py --expect --out $S/stack_before.json > $S/stack_before.txt 2>&1 \
  || { cat $S/stack_before.txt; echo "!!! .124 is not the expected stack, or a refresh variable is set - not run"; exit 1; }
cat $S/stack_before.txt
python3 $TG/box_state.py --glide 1a9c053b --icd db0685a6 > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not 094k 1a9c053b + ICD db0685a6 - not run"; exit 1; }
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is there - not run"; exit 1; }
python3 $SITES census --out $S/census_before.json --backup "$BACKUP" > $S/census_before.txt 2>&1
[ $? = 0 ] || { cat $S/census_before.txt; echo "!!! the census was refused - not run"; exit 1; }
python3 -c "
import json,sys; s=json.load(open('$S/census_before.json'))['sites']
bad=[x['path'] for x in s if not x['md5'].startswith('db0685a6')]
sys.exit('!!! census sites not db0685a6: %s' % bad if bad else 0)" || { echo "!!! not run"; exit 1; }
python3 $GG --host $HOST --mine none > $S/games_gone_before.txt 2>&1 \
  || { cat $S/games_gone_before.txt; echo "!!! a game runs on .124 - not run"; exit 1; }

STARTED=0 FINISHED=0
after() {
  python3 $GG --host $HOST --mine $ROUND_IMAGES > $S/games_gone_after.txt 2>&1 \
    || { cat $S/games_gone_after.txt; echo "!!! a game still runs after the step"; }
  python3 $S/stack.py --compare $S/stack_before.json --out $S/stack_after.json > $S/stack_after.txt 2>&1
  cat $S/stack_after.txt
  python3 $TG/box_state.py --glide 1a9c053b --icd db0685a6 > $S/box_state_after.txt 2>&1; cat $S/box_state_after.txt
  python3 $SITES check --census $S/census_before.json --want db0685a6 > $S/sites_after.txt 2>&1; cat $S/sites_after.txt
  python3 $LG > $S/local_glides_after.txt 2>&1; tail -1 $S/local_glides_after.txt
}
trap '[ "$STARTED" = 1 ] && [ "$FINISHED" = 0 ] && { echo "!!! the step ended early - reading the box back"; after; }; release' EXIT
trap 'echo "!!! interrupted"; exit 130' INT TERM

STARTED=1
ok=1
while read -r -u 3 rnd arm reboot cf; do
  python3 $GG --host $HOST --mine $ROUND_IMAGES > /dev/null 2>&1 || { echo "!!! a game still runs before round $rnd"; ok=0; break; }
  n=$(python3 -c "import json; print(len(json.load(open('$S/$cf'))))")
  hold $(( n * 5 + 60 )) > /dev/null || echo "!!! the hold could not be refreshed"
  flags="--no-reboot"
  if [ "$reboot" = 1 ]; then
    flags=""
    python3 scripts/fleet/boxbusy.py $HOST > $S/boxbusy_reboot.txt 2>&1 \
      || { cat $S/boxbusy_reboot.txt; echo "!!! someone is at .124 before the reboot - stopped"; ok=0; break; }
  fi
  echo "== round $rnd $(date +%H:%M:%S): arm $arm ${flags:-(safe-reboot)}"
  python3 $UG/icdlog.py --host $HOST clear > /dev/null || echo "!!! icdlog clear ($rnd)"
  V56K_CLEANROOM_ICD=$ICDB python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots \
    $flags --stop-on-cell-failure --cell-timeout $((CELL_MIN * 60)) --cells-file $S/$cf --outdir $S/round_$rnd \
    > $S/round_$rnd.log 2>&1 || { echo "!!! round $rnd rc=$?"; ok=0; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $S/round_$rnd.log
  python3 $UG/icdlog.py --host $HOST fetch $S/icdlog_$rnd.log > /dev/null 2>&1 || echo "!!! icdlog fetch ($rnd)"
  grep -h "fxBestRefresh" $S/icdlog_$rnd.log 2>/dev/null | sort | uniq -c
  [ $ok = 1 ] || break
done 3<<< "$PIECES"

python3 $S/refsum.py $S | tee $S/refsum.txt
after
FINISHED=1
grep -q "STACK: as found" $S/stack_after.txt && grep -q "BOX STATE: as found" $S/box_state_after.txt \
  && echo "BOX: as found $(date '+%F %T')" || echo "!!! BOX NOT AS FOUND - see stack_after.txt / box_state_after.txt"
[ $ok = 1 ] || echo "!!! a round did not finish"
