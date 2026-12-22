#!/bin/bash
# ue1gate - the UE1 half of 094i's gate, done so that B really runs 094i (clean-room lane, .124,
# 2026-12-22). See README.md.
#
# The fault: UT 436, Unreal Gold and Deus Ex (GlideDrv) load system32's glide2x.dll - our g2on3
# (2902ff25, 79983c9) - and g2on3 loads its Glide 3 by FULL PATH: FX_G2ON3_GLIDE3, else glide3x.dll
# beside itself (system32), else the system directory (g2on3.c g3_open). It never looks in the game's
# folder, so the "+ours" lanes' staged <root>\System\glide3x.dll was never loaded: the 094i gate's UE1
# rows compared 094g with 094g, and 094i (877684c2) has never run under a UE1 title.
#
# This step: one clean cfg 5 boot; per title a warm-up, then interleaved A/B pairs, each pair's first
# arm alternating (UT and UG 3 pairs, Deus Ex 4), at 1024x768x16 like the gate's cells:
#   A = the plain lane, system32's 094g: --env FX_G2ON3_GLIDE3= (blank: the launch batch unsets it)
#   B = the "+ours" lane (v56k_bench stages V56K_CLEANROOM_GLIDE = 094i in <root>\System\) with
#       --env FX_G2ON3_GLIDE3=<root>\System\glide3x.dll, so g2on3 loads exactly that file
#   every cell, warm-ups included: --env FX_G2ON3_LOG=C:\vcr\g2on3_ue1gate_<cell>.log
# The old logs are removed (and listed gone) before the round - g2on3 APPENDS - and every log is
# fetched after it. g2on3_check.py passes a cell only when its log says g2on3 ran over the Glide its
# arm names; a FAILED cell is printed loudly and kept out of every mean. Then, only if the timed round
# ended cleanly, one untimed B cell per title with a vcrctl fbshot --clut picture.
# .124 held off autodeploy throughout; its state checked before and after (box_state.py: system32
# glide3x 094g d2c099dc + ICD 0.1.100 aa5b20e2; local_glides.py: no game-local glide3x.dll; system32
# glide2x.dll = g2on3; the AA value 5). A is system32's Glide, so this must run BEFORE deploy0104.
# Exit: g2on3_check.py report's - 0 all verified and the pass rule met, 3 verified and NOT met,
# 1 incomplete (a run FAILED in v56k_bench counts, by the round's own rule), 2 the inputs could not be
# read; a refusal before the round exits 1; 4 when the box is not as found afterwards (the gate's own
# rc is printed beside it).
# Stopping it (review 2026-12-22): a TERM, HUP or INT to this script ends the running round or picture
# helper with every process below it (steplib.sh, by pid), then leaves through finish - which closes any
# UE1 game left on the box BEFORE the unstage - and exits 1 ("STOPPED"), or 4 if the box is not as
# found. Never kill the round alone: the queue would start its next step beside it.
# A re-run in this folder first moves the earlier run's outputs to prev_<stamp>/.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1gate
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
GC_MD5=877684c2b8fd60dd92fa6a5c9699aeb0
G2_MD5=2902ff25
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
OV="python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1221/overlap/ovstep.py"
U="python3 $S/ue1step.py"
CK="python3 $S/g2on3_check.py"
LP=g2on3_ue1gate_
PP=ue1gate_pic_
CELLS=$S/cells_ue1gate.json
PICS="$S/cells_pic_ut.json $S/cells_pic_ug.json $S/cells_pic_dx.json"
declare -A DELAY=([ut]=50 [ug]=75 [dx]=90)
. $S/steplib.sh                            # stop_traps, stopped, bgrun, reap, kill_tree, move_aside
[ "$(md5sum < "$GC" | cut -d' ' -f1)" = $GC_MD5 ] || { echo "!!! $GC is not 094i $GC_MD5"; exit 1; }
export V56K_CLEANROOM_GLIDE=$GC
python3 $S/test_g2on3_check.py > $S/selftest.txt 2>&1 && python3 $S/test_ue1step.py >> $S/selftest.txt 2>&1 \
  || { tail -30 $S/selftest.txt; echo "!!! g2on3_check.py or ue1step.py fails its own tests - not run"; exit 1; }
$CK cells $CELLS $PICS > $S/cells_check.txt 2>&1 \
  || { cat $S/cells_check.txt; echo "!!! the cells cannot prove which Glide ran - not run"; exit 1; }
DRY=$(mktemp -d)
for c in $CELLS $PICS; do
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cells-file $c --outdir $DRY/$(basename $c .json) --dry-run > /dev/null 2>&1 \
    || { rm -rf "$DRY"; echo "!!! $c does not load"; exit 1; }
done
rm -rf "$DRY"
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py --glide d2c099dc --icd aa5b20e2 > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not in the gate's state (system32 glide3x 094g d2c099dc + ICD 0.1.100 aa5b20e2) - not run. A is system32's Glide: this step must run before deploy0104"; exit 1; }
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
$U g2on3sys $G2_MD5 > $S/g2on3sys.txt 2>&1 \
  || { cat $S/g2on3sys.txt; echo "!!! the UE1 titles would not run g2on3 $G2_MD5 - FX_G2ON3_* would reach nothing - not run"; exit 1; }
AA0=$($OV aa 2> $S/aa_before.txt) || { cat $S/aa_before.txt; echo "!!! the AA value could not be read - not run"; exit 1; }
echo "$AA0" >> $S/aa_before.txt
[ "$AA0" = 5 ] || { echo "!!! SSTH3_SLI_AA_CONFIGURATION is '$AA0', not 5 - not run"; exit 1; }
echo ".124 as found: system32 glide3x d2c099dc, ICD aa5b20e2, glide2x g2on3 $G2_MD5, no game-local Glide, AA value 5"
# an earlier run's outputs, every one this script or its tools write after this point (this run's
# selftest.txt, cells_check.txt, *_before.txt and g2on3sys.txt are already written and stay)
move_aside $S g2on3 round round.log 'round_pic_*' 'pic_*' 'fetch*.txt' 'clear_*.txt' 'g2on3_check*.txt' \
  unstage.txt close.txt aa_after.txt local_glides_after.txt box_state_after.txt reboot.txt
mkdir -p $S/g2on3
stop_traps                                 # from here a TERM/HUP/INT is a stop request (steplib.sh)
python3 scripts/fleet/deployhold.py hold 192.168.1.124 240 "UE1 094i gate, g2on3 pinned (perf_1221/ue1gate/run_ue1gate.sh)" || exit 1
RC=1
finish() {
  local rc=$RC stop=$STOP_REQ ra rl rb ru rf rp rk
  # a game a stopped round left running holds <root>\System\glide3x.dll: closed first, or the
  # unstage below cannot delete it (the bench's own WM_CLOSE-then-force, ue1step.py close)
  $U close > $S/close.txt 2>&1; rk=$?; cat $S/close.txt
  $U fetch $LP $S/g2on3 $CELLS $PICS > $S/fetch_exit.txt 2>&1
  $U clear $LP --fetched $S/g2on3 >> $S/fetch_exit.txt 2>&1; rf=$?
  tail -1 $S/fetch_exit.txt
  $U clear $PP > $S/pic_clear.txt 2>&1; rp=$?; cat $S/pic_clear.txt
  $U unstage 877684c2 > $S/unstage.txt 2>&1; ru=$?; cat $S/unstage.txt
  $OV aa-ensure 5 > $S/aa_after.txt 2>&1; ra=$?; cat $S/aa_after.txt
  python3 $LG > $S/local_glides_after.txt 2>&1; rl=$?; cat $S/local_glides_after.txt
  python3 $TG/box_state.py --glide d2c099dc --icd aa5b20e2 > $S/box_state_after.txt 2>&1; rb=$?
  cat $S/box_state_after.txt
  if [ $rk = 0 ] && [ $ra = 0 ] && [ $rl = 0 ] && [ $rb = 0 ] && [ $ru = 0 ] && [ $rf = 0 ] && [ $rp = 0 ]; then
    echo ".124 is as found (no UE1 game running, glide3x d2c099dc, ICD aa5b20e2, no game-local Glide, AA value 5, no log of this step left in C:\\vcr)"
  else
    echo "!!! .124 is NOT as found after the run (close rc=$rk, aa rc=$ra, local_glides rc=$rl, box_state rc=$rb, unstage rc=$ru, logs rc=$rf, pictures rc=$rp) - see above"
    echo "!!! exit 4 instead of the gate's rc=$rc: the box comes first"
    rc=4
  fi
  if [ -n "$stop" ]; then
    echo "!!! ue1gate was STOPPED on request ($stop) - no verdict from this run"
    [ $rc = 4 ] || rc=1
  fi
  python3 scripts/fleet/deployhold.py release 192.168.1.124
  echo "ue1gate done $(date +%H:%M:%S) rc=$rc"
  exit $rc
}
trap finish EXIT
stopped && exit 1
python3 scripts/fleet/safe-reboot.py 192.168.1.124 > $S/reboot.txt 2>&1 \
  || { tail -8 $S/reboot.txt; echo "!!! safe-reboot refused or the box did not come back - not run"; exit 1; }
stopped && exit 1
echo "rebooted $(date +%H:%M:%S); settling 150 s"
bgrun /dev/null sleep 150
stopped && exit 1
$U clear $LP > $S/clear_before.txt 2>&1 \
  || { cat $S/clear_before.txt; echo "!!! an old g2on3 log could not be removed - g2on3 appends, so a cell's log could hold two runs - not run"; exit 1; }
$U clear $PP >> $S/clear_before.txt 2>&1 \
  || { cat $S/clear_before.txt; echo "!!! an old picture could not be removed - not run"; exit 1; }
cat $S/clear_before.txt
stopped && exit 1
echo "timed round: 23 cells (20 timed, 3 warm-ups; UT 7, UG 7, DX 9), about 95 min - start $(date +%H:%M:%S)"
bgrun $S/round.log python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot \
  --no-shots --cell-timeout 1500 --cells-file $CELLS --outdir $S/round
RR=$?
[ $RR = 0 ] || echo "!!! the timed round rc=$RR"
grep -hE "\] +\[|STOP|REFUSED|PREFLIGHT|Traceback|wrong-|FORCE" $S/round.log
$U fetch $LP $S/g2on3 $CELLS > $S/fetch.txt 2>&1 || echo "!!! not every timed cell has a g2on3 log (fetch.txt)"
cat $S/fetch.txt
$U clear $LP --fetched $S/g2on3 > $S/clear_after.txt 2>&1 || echo "!!! a log could not be removed from C:\\vcr (clear_after.txt)"
cat $S/clear_after.txt
if [ $RR = 0 ] && ! stopped; then
  PRAN=""                                  # the picture cells whose rounds ran: only those are checked
  for t in ut ug dx; do
    stopped && break
    echo "== picture $t: one untimed B cell, fbshot --clut ${DELAY[$t]} s after its game starts - $(date +%H:%M:%S)"
    rm -f $S/pic_ready_$t
    PYTHONUNBUFFERED=1 $U picture $t ${DELAY[$t]} $S --prefix $PP --ready $S/pic_ready_$t > $S/pic_$t.txt 2>&1 &
    pp=$!
    BG_SIDE=$pp                            # a stop request ends it too (steplib.sh)
    stopped && kill_tree $pp
    # the round starts only once the helper has noted the games already running (else it could count
    # this round's own game as old and wait for another); a helper that ends first has no picture to take
    for i in $(seq 120); do [ -f $S/pic_ready_$t ] && break; kill -0 $pp 2> /dev/null || break; stopped && break; sleep 1; done
    if stopped || [ ! -f $S/pic_ready_$t ]; then
      kill -0 $pp 2> /dev/null && kill $pp; reap $pp; BG_SIDE=""; cat $S/pic_$t.txt
      stopped && break
      echo "!!! no picture for $t: the helper could not start (pic_$t.txt) - its round not run"
      continue
    fi
    rm -f $S/pic_ready_$t
    PRAN="$PRAN $S/cells_pic_$t.json"
    bgrun $S/round_pic_$t.log python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
      --no-reboot --no-shots --cell-timeout 1500 --cells-file $S/cells_pic_$t.json --outdir $S/round_pic_$t \
      || echo "!!! picture round $t rc=$?"
    grep -hE "\] +\[|STOP|REFUSED|PREFLIGHT|Traceback|wrong-|FORCE" $S/round_pic_$t.log
    for i in $(seq 30); do kill -0 $pp 2> /dev/null || break; stopped && break; sleep 1; done
    if kill -0 $pp 2> /dev/null; then
      kill $pp; stopped || echo "!!! $t: the picture helper still ran 30 s after its round - ended (its own pid $pp)"
    fi
    reap $pp; echo "picture $t rc=$?"
    BG_SIDE=""
    cat $S/pic_$t.txt
  done
  if [ -n "$PRAN" ]; then
    $U fetch $LP $S/g2on3 $PRAN > $S/fetch_pic.txt 2>&1 || echo "!!! not every picture cell that ran has a g2on3 log"
    cat $S/fetch_pic.txt
    $U clear $LP --fetched $S/g2on3 >> $S/clear_after.txt 2>&1 || echo "!!! a picture cell's log could not be removed"
    $CK verify --logs $S/g2on3 $PRAN > $S/g2on3_check_pic.txt 2>&1 \
      || echo "!!! a picture cell did not run 094i - its picture is not 094i's"
    cat $S/g2on3_check_pic.txt
  else
    echo "!!! no picture round ran"
  fi
elif stopped; then
  echo "!!! no pictures: stopped on request ($STOP_REQ)"
else
  echo "!!! no pictures: the timed round did not end cleanly (rc=$RR)"
fi
$CK report --logs $S/g2on3 --round $S/round/round.json $CELLS > $S/g2on3_check.txt 2>&1
RC=$?
cat $S/g2on3_check.txt
if stopped; then
  echo "!!! UE1 094i gate: STOPPED on request ($STOP_REQ) - the table above holds only what ran; no verdict"
  RC=1
else
  case $RC in
    0) echo "UE1 094i gate: every cell ran the Glide its arm names; the pass rule is met for UT, UG and DX" ;;
    3) echo "!!! UE1 094i gate: every cell verified, the pass rule is NOT met - information for deploy0104" ;;
    *) echo "!!! UE1 094i gate: INCOMPLETE (rc=$RC) - a cell failed its g2on3 check, never ran, FAILED in v56k_bench or has no fps; no verdict" ;;
  esac
fi
