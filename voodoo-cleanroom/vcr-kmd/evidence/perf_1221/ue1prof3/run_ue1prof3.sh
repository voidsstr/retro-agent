#!/bin/bash
# ue1prof3 - ue1prof2 again, corrected (clean-room lane, .124, 2026-12-22). See README.md.
# The question: did 094i's TLSFAST remove kernel32!TlsGetValue, which took 2.2-2.8 % of every UE1
# title's samples on 094g (ue1prof, ue1prof2)?
# ue1prof2 never answered it: g2on3 (system32's glide2x.dll, which GlideDrv loads) loads its Glide 3
# by full path - FX_G2ON3_GLIDE3, else beside itself, else the system directory - never from the
# game's folder, so the "+ours" lanes' staged System\glide3x.dll was not loaded and all three profiles
# were 094g's (modules_<t>.txt: system32 glide3x d2c099dc; its log says "NOT 094i's" for each).
# What changed from run_ue1prof2.sh, and nothing else:
#  - every cell carries --env FX_G2ON3_GLIDE3=<root>\System\glide3x.dll (the file the lane stages,
#    094i 877684c2) and --env FX_G2ON3_LOG=C:\vcr\g2on3_ue1prof3_<cell>.log;
#  - the logs are removed (and listed gone) before the first title, fetched after each title's
#    round and checked by ../ue1gate/g2on3_check.py: each must say g2on3 ran over that file;
#  - ue1prof.py names the profiled cell's glide3x.dll from V56K_CLEANROOM_GLIDE when the box's copy
#    is gone (v56k_bench removes it after each cell) and the module's SizeOfImage is that file's -
#    without that the module check below could never pass (ue1prof.py's docstring);
#  - system32's glide2x.dll must be g2on3 2902ff25 before anything runs; a staged copy a dead bench
#    left behind is removed at the end (only if it is 877684c2);
#  - each title ends with tlsanswer.py's verdict (tls_<t>.txt): the TlsGetValue row, kernel32.dll's
#    and glide3x.dll's module rows; a missing row is "not in the frame" only if kernel32's exports
#    were read - otherwise its samples cannot be named and the title has no answer;
#  - the script exits 1 when a title has no answer, its profile is not 094i's, or the box is not
#    as found afterwards (ue1prof2 exited 0 once past its opening checks, whatever it found).
# Review 2026-12-22:
#  - a re-run in this folder first moves EVERY output of the earlier run to prev_<stamp>/ (not only
#    g2on3/), and a title whose collect fails has no answer (exit 1): its modules_/prof_ files are not
#    read. Before, a re-run whose collect failed graded the earlier run's files and exited 0;
#  - the module check says what it can: the box's copy of the staged DLL is gone by then, so a line
#    named from V56K_CLEANROOM_GLIDE matches 094i by path and SizeOfImage, and its md5 is the local
#    file's. g2on3's log check is what proves which Glide ran;
#  - a TERM, HUP or INT ends the running round (with the bench below it, by pid: ../ue1gate/steplib.sh)
#    and leaves through finish: any UE1 game left is closed, vcrsamp is ended the safe way (collect's
#    stop file), the box is checked as found and the hold released; exit 1 ("STOPPED").
# Everything else as run_ue1prof2.sh (reviewed 12-22): one clean cfg 5 boot, per title a warm-up,
# the profiled run and an unprofiled run, vcrsamp's files removed at the end, the box left as found.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1prof3
G=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1gate
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
VS=voodoo-cleanroom/tools/vcrsamp/vcrsamp.exe
VS_MD5=ab31fa865cf313b6828cef4de112988a
H="python3 $S/ue1prof.py"
U="python3 $G/ue1step.py"
CK="python3 $G/g2on3_check.py"
LP=g2on3_ue1prof3_
CELLS="$S/cells_ut.json $S/cells_ug.json $S/cells_dx.json"
. $G/steplib.sh                            # stop_traps, stopped, bgrun, reap, kill_tree, move_aside
[ "$(md5sum < "$GC" | cut -d' ' -f1)" = 877684c2b8fd60dd92fa6a5c9699aeb0 ] || { echo "!!! $GC is not 877684c2"; exit 1; }
export V56K_CLEANROOM_GLIDE=$GC
[ "$(md5sum < $VS | cut -d' ' -f1)" = "$VS_MD5" ] || { echo "!!! $VS is not $VS_MD5, the build this script was reviewed with"; exit 1; }
grep -q "vcrsamp.exe md5 \`$VS_MD5\`" voodoo-cleanroom/tools/vcrsamp/README.md \
  || { echo "!!! voodoo-cleanroom/tools/vcrsamp/README.md names another vcrsamp.exe"; exit 1; }
python3 $S/test_ue1prof_staged.py > $S/selftest.txt 2>&1 && python3 $S/test_tlsanswer.py >> $S/selftest.txt 2>&1 \
  && python3 $G/test_g2on3_check.py >> $S/selftest.txt 2>&1 && python3 $G/test_ue1step.py >> $S/selftest.txt 2>&1 \
  || { tail -30 $S/selftest.txt; echo "!!! ue1prof.py, tlsanswer.py, g2on3_check.py or ue1step.py fails its own tests - not run"; exit 1; }
$CK cells $CELLS > $S/cells_check.txt 2>&1 \
  || { cat $S/cells_check.txt; echo "!!! the cells cannot prove which Glide ran - not run"; exit 1; }
# the dry run makes its --outdir (v56k_aa_round.py:1054): a scratch one, so the step folder's round_<t>/
# only ever hold a real round's files and the move-aside below never moves an empty one as "earlier"
DRY=$(mktemp -d)
for t in ut ug dx; do
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cells-file $S/cells_$t.json --outdir $DRY/round_$t --dry-run > /dev/null 2>&1 \
    || { rm -rf "$DRY"; echo "!!! cells_$t.json does not load"; exit 1; }
done
rm -rf "$DRY"
echo "start $(date +%H:%M:%S)"
GL=""
for st in "d2c099dc aa5b20e2" "877684c2 c8a1f86d"; do
  set -- $st
  if python3 $TG/box_state.py --glide $1 --icd $2 > $S/box_state_before.txt 2>&1; then GL=$1; ICD=$2; break; fi
done
[ -n "$GL" ] || { cat $S/box_state_before.txt; echo "!!! .124 is in neither reviewed state (094g+0.1.100, 094i+0.1.104) - not run"; exit 1; }
echo ".124 as found: system32 glide3x $GL, ICD $ICD"
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
$U g2on3sys 2902ff25 > $S/g2on3sys.txt 2>&1 \
  || { cat $S/g2on3sys.txt; echo "!!! the UE1 titles would not run g2on3 2902ff25 - FX_G2ON3_* would reach nothing - not run"; exit 1; }
# an earlier run's outputs: every file this script and ue1prof.py write after this point (this run's
# selftest.txt, cells_check.txt, *_before.txt and g2on3sys.txt are already written and stay). A re-run
# can then never read the earlier run's modules_<t>.txt or prof_<t>.* (review 2026-12-22, finding 1)
move_aside $S g2on3 'round_*' 'launch_*.txt' 'collect_*.txt' 'fetch_*.txt' 'clear_*.txt' 'g2on3_check*.txt' \
  'tls_*.txt' 'modules_*.txt' 'prof_*' cleanup.txt unstage.txt close.txt reboot.txt local_glides_after.txt \
  box_state_after.txt
mkdir -p $S/g2on3
CUR_T=""                                   # the title whose vcrsamp may still run (launched, not yet collected)
stop_traps                                 # from here a TERM/HUP/INT is a stop request (../ue1gate/steplib.sh)
python3 scripts/fleet/deployhold.py hold 192.168.1.124 120 "UE1 vcrsamp profiles on 094i, g2on3 pinned (perf_1221/ue1prof3/run_ue1prof3.sh)" || exit 1
finish() {
  local rc=$? stop=$STOP_REQ rl rb bad=0
  # a game a stopped round left running holds <root>\System\glide3x.dll: closed first, or the unstage
  # below cannot delete it (the bench's own WM_CLOSE-then-force, ../ue1gate/ue1step.py close)
  $U close > $S/close.txt 2>&1 || bad=1
  cat $S/close.txt
  if [ -n "$CUR_T" ]; then
    # vcrsamp is never ended while it may hold the game's thread: collect waits for its .done, writes
    # its stop file, and ends it only once its game is gone
    echo "stopped while $CUR_T's vcrsamp may still run: ue1prof.py collect $CUR_T takes what it wrote and ends it the safe way (collect_stop_$CUR_T.txt)"
    $H collect $CUR_T > $S/collect_stop_$CUR_T.txt 2>&1; tail -3 $S/collect_stop_$CUR_T.txt
  fi
  $H cleanup >> $S/cleanup.txt 2>&1 || { echo "!!! cleanup rc=$? (see $S/cleanup.txt)"; bad=1; }
  $U fetch $LP $S/g2on3 $CELLS > $S/fetch_exit.txt 2>&1
  $U clear $LP --fetched $S/g2on3 >> $S/fetch_exit.txt 2>&1 || { echo "!!! a g2on3 log is left in C:\\vcr (see $S/fetch_exit.txt)"; bad=1; }
  $U unstage 877684c2 > $S/unstage.txt 2>&1 || { cat $S/unstage.txt; echo "!!! a glide3x.dll is left in a UE1 System folder"; bad=1; }
  if [ -n "$stop" ]; then                  # the main body's own as-found check was not reached
    python3 $LG > $S/local_glides_after.txt 2>&1; rl=$?; cat $S/local_glides_after.txt
    python3 $TG/box_state.py --glide $GL --icd $ICD > $S/box_state_after.txt 2>&1; rb=$?; cat $S/box_state_after.txt
    if [ $rl = 0 ] && [ $rb = 0 ]; then
      echo ".124 is as found (glide3x $GL, ICD $ICD, no game-local Glide)"
    else
      echo "!!! .124 is NOT as found after the run (local_glides rc=$rl, box_state rc=$rb) - put it back by hand"; bad=1
    fi
    echo "!!! ue1prof3 was STOPPED on request ($stop) - no answer from this run"
    rc=1
  fi
  if [ $bad = 1 ] && [ $rc = 0 ]; then
    echo "!!! exit 1: the cleanup above left .124 not as found"; rc=1
  fi
  python3 scripts/fleet/deployhold.py release 192.168.1.124
  exit $rc
}
trap finish EXIT
stopped && exit 1
python3 scripts/fleet/safe-reboot.py 192.168.1.124 > $S/reboot.txt 2>&1 \
  || { tail -8 $S/reboot.txt; echo "!!! safe-reboot refused or the box did not come back - not run"; exit 1; }
stopped && exit 1
echo "rebooted $(date +%H:%M:%S); settling 150 s (the round's own settle after a reboot)"
bgrun /dev/null sleep 150
stopped && exit 1
$H upload || { echo "!!! vcrsamp.exe did not reach C:\\vcr intact - not run"; exit 1; }
$U clear $LP > $S/clear_before.txt 2>&1 \
  || { cat $S/clear_before.txt; echo "!!! an old g2on3 log could not be removed - g2on3 appends, so a cell's log could hold two runs - not run"; exit 1; }
cat $S/clear_before.txt
BAD=0
for t in ut ug dx; do
  stopped && exit 1
  $H launch $t > $S/launch_$t.txt 2>&1 || { cat $S/launch_$t.txt; echo "!!! $t: vcrsamp did not start - round not run"; BAD=1; continue; }
  CUR_T=$t
  tail -1 $S/launch_$t.txt
  stopped && exit 1
  bgrun $S/round_$t.log python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot \
    --no-shots --cell-timeout 1500 --cells-file $S/cells_$t.json --outdir $S/round_$t || echo "!!! $t round rc=$?"
  stopped && exit 1
  grep -hE "\] +\[|STOP|REFUSED|PREFLIGHT|Traceback|wrong-|FORCE" $S/round_$t.log
  $H collect $t > $S/collect_$t.txt 2>&1
  COL=$?
  CUR_T=""
  cat $S/collect_$t.txt
  $U fetch $LP $S/g2on3 $S/cells_$t.json > $S/fetch_$t.txt 2>&1 || echo "!!! $t: not every cell has a g2on3 log"
  cat $S/fetch_$t.txt
  $U clear $LP --fetched $S/g2on3 > $S/clear_$t.txt 2>&1 || { cat $S/clear_$t.txt; echo "!!! $t: a g2on3 log could not be removed from C:\\vcr"; }
  if $CK verify --logs $S/g2on3 $S/cells_$t.json > $S/g2on3_check_$t.txt 2>&1; then
    echo "$t: g2on3 ran over System\\glide3x.dll in every cell"
  else
    cat $S/g2on3_check_$t.txt
    echo "!!! $t: a cell did not run over the staged System\\glide3x.dll - these rows are NOT all 094i's"; BAD=1
  fi
  if [ $COL != 0 ]; then
    # collect returns 1 before analyse() when there is no profile, and analyse() is the only writer of
    # modules_<t>.txt and prof_<t>.flat.txt: nothing of this title is graded (review 2026-12-22, finding 1)
    echo "!!! $t: collect rc=$COL - no profile collected and named (collect_$t.txt): NO ANSWER for $t"; BAD=1
    continue
  fi
  ML=$(grep -i "877684c2" $S/modules_$t.txt | grep -iF 'System\glide3x.dll')
  if [ -z "$ML" ]; then
    echo "!!! $t: modules_$t.txt names no 094i glide3x.dll in System\\ - this profile is NOT 094i's"; BAD=1
    grep -i "glide3x" $S/modules_$t.txt
  elif echo "$ML" | grep -q "named from V56K_CLEANROOM_GLIDE"; then
    # the box's copy was gone (v56k_bench removes it after each cell): the line matches 094i by path and
    # SizeOfImage, and its md5 is the LOCAL file's - g2on3's check above is the proof of what ran
    echo "$t: the profiled System\\glide3x.dll matches 094i 877684c2 by path and SizeOfImage (md5 of the local file; the box's copy was gone) - with g2on3's check above, 094i's"
  else
    echo "$t: the profiled System\\glide3x.dll was read from the box: md5 877684c2, 094i"
  fi
  # the answer: a missing TlsGetValue row counts only if kernel32's exports were read (tlsanswer.py)
  python3 $S/tlsanswer.py $t $S/prof_$t.flat.txt $S/modules_$t.txt > $S/tls_$t.txt 2>&1 || BAD=1
  cat $S/tls_$t.txt
done
$CK verify --logs $S/g2on3 $CELLS > $S/g2on3_check.txt 2>&1; rv=$?; cat $S/g2on3_check.txt
$H cleanup > $S/cleanup.txt 2>&1; cat $S/cleanup.txt
python3 $LG > $S/local_glides_after.txt 2>&1; rl=$?; cat $S/local_glides_after.txt
python3 $TG/box_state.py --glide $GL --icd $ICD > $S/box_state_after.txt 2>&1; rb=$?; cat $S/box_state_after.txt
[ $rl = 0 ] && [ $rb = 0 ] && echo ".124 is as found (glide3x $GL, ICD $ICD, no game-local Glide)" \
  || echo "!!! .124 is NOT as found after the run (local_glides rc=$rl, box_state rc=$rb) - put it back by hand"
[ $rv = 0 ] || echo "!!! ue1prof3: not every cell ran 094i through g2on3 (g2on3_check.txt) - read the profiles with that in mind"
echo "ue1prof3 done $(date +%H:%M:%S)"
stopped && exit 1                          # a stop request that came during the last checks: finish says so
[ $rv = 0 ] && [ $BAD = 0 ] && [ $rl = 0 ] && [ $rb = 0 ]   # exit 1: a title has no 094i answer, or the box is not as found
