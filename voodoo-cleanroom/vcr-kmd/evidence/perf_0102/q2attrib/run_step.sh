#!/bin/bash
# q2attrib on .124 (clean-room lane, 2027-01-02): is ICD 0.1.107-pgo124h's Quake II loss (161.2 vs
# 175.3 fps in perf_0102/icd0107trilin) the 0.1.107 SOURCE or the reused PGO profile's LAYOUT?
# README.md has the question and the decision; q2sum.py applies it. Safety steps are icd0107trilin's.
#   A  = 0.1.106-pgo124h 5599d4d2 (deployed)    P6 = 0.1.106 plain 8b5f1da7
#   P7 = 0.1.107 plain 82b30ae8                 B  = 0.1.107-pgo124h db0685a6
# pieces a1 A (safe-reboot), p6, p7, b, a2 A (--no-reboot): UT99 Glide, Quake III x16, Quake II x32,
# warm + 2 timed each. The ICD found (5599d4d2) goes back from the EXIT trap. system32 glide3x untouched.
#   bash run_step.sh  |  DRY=1 bash run_step.sh (host only)
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_0102/q2attrib
T=voodoo-cleanroom/vcr-kmd/evidence/perf_0102/icd0107trilin
EV=voodoo-cleanroom/vcr-kmd/evidence
TG=$EV/perf_1220/trilist/gate
LG=$EV/perf_1222/glide094k/local_glides.py
GG=$EV/perf_1223/icd0106/games_gone.py
UG=$EV/perf_1220/ubcolor/gate
RESTORE=$EV/perf_1219/lsplit/restore_icd.py
HOST=192.168.1.124
DRY=${DRY:-0}
PGO_ARCHIVE=${PGO_ARCHIVE:-$HOME/.retro-fleet/v5-builds/q2once-1223-full}
B_DIR=${B_DIR:-$HOME/.retro-fleet/v5-builds/icd0107trilin}
DA=$PGO_ARCHIVE/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/opengl32_retail_v0.1.106-pgo124h_5599d4d2.dll
DP6=$B_DIR/opengl32_retail_v0.1.106_8b5f1da7.dll
DP7=$B_DIR/opengl32_retail_v0.1.107_82b30ae8.dll
DB=$B_DIR/opengl32_retail_v0.1.107-pgo124h_db0685a6.dll
MA=5599d4d24d7e7fbc561f6a105bb03372 MP6=8b5f1da7c7a72098219d5c37441ffd48
MP7=82b30ae8acc5d4123d72eee3350b49c2 MB=db0685a67f7ca526e6b4404667665b00
HOLDBY="q2attrib run_step.sh pid $$"
IMAGES=quake2.exe,quake3.exe,wolfsp.exe,hl.exe,unrealtournament.exe,serioussam.exe
CELL_MIN=40

# ---- 0. host checks ----
for f in "$DA:$MA:0.1.106-pgo124h" "$DP6:$MP6:0.1.106" "$DP7:$MP7:0.1.107" "$DB:$MB:0.1.107-pgo124h"; do
  IFS=: read -r p m tag <<< "$f"
  [ -f "$p" ] || { echo "!!! $p is missing - not run"; exit 1; }
  [ "$(md5sum < "$p" | cut -c1-32)" = "$m" ] || { echo "!!! $p is not $m - not run"; exit 1; }
  grep -aq "\[voodoo-cleanroom $tag\]" "$p" || { echo "!!! $p lacks build tag $tag - not run"; exit 1; }
  echo "dll ok: $m [$tag] $(basename "$p")"
done
grep -q "^$MP6  opengl32_retail_v0.1.106_8b5f1da7.dll" $B_DIR/MD5SUMS && grep -q "^$MP7 " $B_DIR/MD5SUMS \
  && grep -q "^$MB " $B_DIR/MD5SUMS || { echo "!!! $B_DIR/MD5SUMS does not list P6/P7/B - not run"; exit 1; }
for f in $TG/box_state.py $LG $GG $UG/icdlog.py $RESTORE $S/q2sum.py $T/checks/hwmhz.py $S/pieces.txt \
         scripts/benchmarks/v56k_aa_round.py scripts/fleet/boxbusy.py scripts/fleet/deployhold.py; do
  [ -f "$f" ] || { echo "!!! $f is missing - not run"; exit 1; }
done
export PYTHONDONTWRITEBYTECODE=1
python3 $S/q2sum.py --selftest > /dev/null || { python3 $S/q2sum.py --selftest; echo "!!! q2sum.py selftest failed"; exit 1; }
python3 $T/checks/hwmhz.py --selftest > /dev/null || { echo "!!! hwmhz.py selftest failed"; exit 1; }
python3 $GG --selftest > /dev/null || { echo "!!! games_gone.py selftest failed"; exit 1; }
python3 scripts/fleet/boxbusy.py --selftest > /dev/null || { echo "!!! boxbusy.py selftest failed"; exit 1; }
echo "q2sum.py, hwmhz.py, games_gone.py, boxbusy.py selftests OK"
PIECES=$(grep -v '^#' $S/pieces.txt)
DRYTMP=$(mktemp -d)
trap 'rm -rf "$DRYTMP"' EXIT
while read -r -u 3 piece arm reboot cf; do
  python3 scripts/benchmarks/v56k_aa_round.py --host $HOST --cfg 5 --no-shots --cells-file $S/$cf \
    --outdir "$DRYTMP/$piece" --dry-run > "$DRYTMP/$piece.txt" 2>&1 \
    || { tail -3 "$DRYTMP/$piece.txt"; echo "!!! v56k_aa_round.py refuses $cf (--dry-run) - not run"; exit 1; }
  echo "$cf: accepted by v56k_aa_round.py --dry-run ($(grep -c 'v56k_bench.py' "$DRYTMP/$piece.txt") cells, arm $arm)"
done 3<<< "$PIECES"

arm_dll() { case $1 in A) echo "$DA";; P6) echo "$DP6";; P7) echo "$DP7";; B) echo "$DB";; esac; }
arm_md5() { case $1 in A) echo ${MA:0:8};; P6) echo ${MP6:0:8};; P7) echo ${MP7:0:8};; B) echo ${MB:0:8};; esac; }

if [ "$DRY" = 1 ]; then
  echo "DRY (not run): boxbusy.py $HOST --wait 7200 --every 60; deployhold hold $HOST by '$HOLDBY'"
  echo "DRY (not run): hwmhz.py --out hwprofile.txt (cpu.mhz >= 1950 or not run)"
  echo "DRY (not run): box_state.py --glide 1a9c053b --icd 5599d4d2 (deployed, else not run); local_glides.py; games_gone.py --mine none"
  while read -r -u 3 piece arm reboot cf; do
    echo "DRY (not run): arm $arm: games_gone.py --mine $IMAGES; restore_icd.py --icd $(basename "$(arm_dll $arm)") --want $(arm_md5 $arm) --local"
    echo "DRY (not run): piece $piece ($([ "$reboot" = 1 ] && echo 'safe-reboot: the clean boot' || echo '--no-reboot')):" \
         "icdlog clear; V56K_CLEANROOM_ICD=$(basename "$(arm_dll $arm)") v56k_aa_round.py --cfg 5 --no-shots" \
         "--stop-on-cell-failure --cells-file $cf --outdir round_$piece; icdlog fetch icdlog_$piece.log"
  done 3<<< "$PIECES"
  echo "DRY (not run): put back: games_gone.py; restore_icd.py --icd $(basename "$DA") --want 5599d4d2 --local; box_state.py > box_state_after.txt"
  echo "DRY (not run): q2sum.py $S > q2sum.txt"
  echo "DRY RUN OK"
  exit 0
fi

LEFT=""
for x in $S/round_* $S/icdlog_*.log $S/q2sum.txt $S/hwprofile.txt $S/box_state_*.txt $S/local_glides_*.txt; do
  [ -e "$x" ] && LEFT="$LEFT $x"
done
[ -z "$LEFT" ] || { echo "!!! evidence of an earlier run is here - move it aside - not run:$LEFT"; exit 1; }
exec > >(tee -a $S/run_step.log) 2>&1
echo "start $(date '+%F %T')"

python3 scripts/fleet/boxbusy.py $HOST --wait 7200 --every 60 > $S/boxbusy_before.txt 2>&1 \
  || { cat $S/boxbusy_before.txt; echo "!!! .124 was not idle (or did not answer) for 2 h - not run"; exit 1; }
tail -2 $S/boxbusy_before.txt
hold() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
r=d.hold('$HOST', $1, '$HOLDBY', why='ICD 0.1.107 Quake II attribution (perf_0102/q2attrib)'); print('held until', r['until_text'])"; }
hold 240 || { echo "!!! no deployhold - not run"; exit 1; }
release() { python3 -c "import sys; sys.path.insert(0,'scripts/fleet'); import deployhold as d; \
print('hold released' if d.release('$HOST', by='$HOLDBY') else '!!! this step held nothing at exit')"; }
trap 'rm -rf "$DRYTMP"; release' EXIT

python3 $T/checks/hwmhz.py --host $HOST --out $S/hwprofile.txt \
  || { echo "!!! .124's CPU clock is not the baselines' (or HWPROFILE did not answer) - not run"; exit 1; }

python3 $TG/box_state.py --glide 1a9c053b --icd 5599d4d2 > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not 094k 1a9c053b + ICD 5599d4d2 (deployed) - not run"; exit 1; }
cat $S/box_state_before.txt
BS="--glide 1a9c053b --icd 5599d4d2"
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is there - not run"; exit 1; }
python3 $GG --host $HOST --mine none > $S/games_gone_before.txt 2>&1 \
  || { cat $S/games_gone_before.txt; echo "!!! a game runs on .124 - not run"; exit 1; }

TOUCHED=0
put_back() {
  [ "$TOUCHED" = 1 ] || return 0
  echo "== put back $(date +%H:%M:%S): ICD 5599d4d2"
  python3 $GG --host $HOST --mine $IMAGES || echo "!!! a game still runs - the put-back may fail on its file"
  local i
  for i in 1 2 3; do
    python3 $RESTORE --host $HOST --icd "$DA" --want 5599d4d2 --local && break
    echo "!!! restore_icd.py try $i failed"; sleep 60
  done
  python3 $TG/box_state.py $BS > $S/box_state_after.txt 2>&1 \
    && echo "box back as found (deployed)" \
    || { cat $S/box_state_after.txt; echo "!!! .124 is NOT back as found - put ICD 5599d4d2 back by hand ($DA)"; }
  TOUCHED=0
}
trap 'put_back; rm -rf "$DRYTMP"; release' EXIT
trap 'echo "!!! interrupted"; exit 130' INT TERM

install_arm() {
  python3 $GG --host $HOST --mine $IMAGES > /dev/null 2>&1 || { echo "!!! a game still runs before arm $1"; return 1; }
  TOUCHED=1
  python3 $RESTORE --host $HOST --icd "$(arm_dll $1)" --want $(arm_md5 $1) --local \
    || { echo "!!! arm $1 could not be installed"; return 1; }
}

ok=1 last=""
while read -r -u 3 piece arm reboot cf; do
  [ $ok = 1 ] || break
  if [ "$arm" != "$last" ]; then install_arm $arm || { ok=0; break; }; last=$arm; fi
  hold 240 > /dev/null || echo "!!! the hold could not be refreshed"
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

put_back
python3 $LG > $S/local_glides_after.txt 2>&1 || echo "!!! a game-local glide3x.dll is there after the step"
python3 $S/q2sum.py $S > $S/q2sum.txt 2>&1
rc=$?
cat $S/q2sum.txt
echo "end $(date '+%F %T') (q2sum rc $rc)"
exit $rc
