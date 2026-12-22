#!/bin/bash
# glidelab overlap on .124 (clean-room lane, 2026-12-22): how far the CPU runs ahead of the
# V5 6000's bus. Our Glide sends commands as write-combined CPU stores into a FIFO in card
# memory over PCI-66 (~230 MB/s, perf_1220/tris) and the chip cannot fetch them itself
# (docs/research/v5-1221/host-fifo.md), so the transfer can only be hidden under CPU work done
# while the stores drain - as far as the CPU's lead allows. This measures that lead
# (glidelab.c do_overlap; README.md here says how to read it). Three sessions, each the
# default sweep - K 1,2,4,8,16,32 triangles a group (grDrawTriangle, 112 B each with RtCW's
# vertex) x S 0,0.5,1,2,4 us of register-only spin after each group, 5 rounds x 100 batches
# of 1536 triangles - at 640x480 (one paced open and close each, glidelab_run.py gates it):
#   1. c0_sys:  system32 Glide (094g C d2c099dc), cfg 0 (one chip);
#   2. c5_sys:  the same Glide at cfg 5 (4-chip SLI, the benchmark config);
#   3. c5_094i: the 094i candidate (877684c2), staged beside glidelab, cfg 5.
# One clean boot (safe-reboot.py); .124 held off autodeploy throughout; its state checked
# before and after (box_state.py: system32 glide3x 094g d2c099dc and ICD 0.1.100 aa5b20e2;
# local_glides.py: no game-local glide3x.dll); the AA value (5 before) is 5 after - the last
# row writes it, and the exit trap puts it back if a row failed before that. The glidelab.exe
# is the committed build named in glidelab.md5, checked by md5 before anything connects.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/overlap
T=voodoo-cleanroom/vcr-kmd/tools
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
EXE=$D/glidelab_overlap_b736d0ba.exe
EXE_MD5=b736d0ba1cc1322d3090095eb474de44
G94I=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
SYS='C:\WINDOWS\system32\glide3x.dll'
STAGED='C:\vcr\glidelab\g094i\glide3x.dll'
OV="python3 $D/ovstep.py"
[ "$(md5sum < $EXE | cut -d' ' -f1)" = $EXE_MD5 ] || { echo "!!! $EXE is not $EXE_MD5"; exit 1; }
[ "$(cut -d' ' -f1 $D/glidelab.md5)" = $EXE_MD5 ] || { echo "!!! $D/glidelab.md5 names another build"; exit 1; }
[ "$(md5sum < $G94I | cut -c1-8)" = 877684c2 ] || { echo "!!! $G94I is not 877684c2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py --glide d2c099dc --icd aa5b20e2 > $D/box_state_before.txt 2>&1 \
  || { cat $D/box_state_before.txt; echo "!!! .124 is not in the gates' state (094g d2c099dc + ICD 0.1.100 aa5b20e2) - not run"; exit 1; }
python3 $LG > $D/local_glides_before.txt 2>&1 \
  || { cat $D/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
AA0=$($OV aa 2> $D/aa_before.txt) || { cat $D/aa_before.txt; echo "!!! the AA value could not be read - not run"; exit 1; }
echo "$AA0" >> $D/aa_before.txt
[ "$AA0" = 5 ] || { echo "!!! SSTH3_SLI_AA_CONFIGURATION is '$AA0', not 5 (the benchmark state every step leaves) - not run"; exit 1; }
echo ".124 as found: system32 glide3x d2c099dc, ICD aa5b20e2, no game-local Glide, AA value 5"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 60 "glidelab overlap (perf_1221/overlap/run_overlap.sh)" || exit 1
staged=0
finish() {
  local rc=$? ru=0 ra rl rb
  if [ $staged = 1 ]; then $OV unstage > $D/unstage.txt 2>&1; ru=$?; cat $D/unstage.txt; fi
  $OV aa-ensure 5 > $D/aa_after.txt 2>&1; ra=$?; cat $D/aa_after.txt
  python3 $LG > $D/local_glides_after.txt 2>&1; rl=$?; cat $D/local_glides_after.txt
  python3 $TG/box_state.py --glide d2c099dc --icd aa5b20e2 > $D/box_state_after.txt 2>&1; rb=$?
  cat $D/box_state_after.txt
  if [ $ru = 0 ] && [ $ra = 0 ] && [ $rl = 0 ] && [ $rb = 0 ]; then
    echo ".124 is as found (glide3x d2c099dc, ICD aa5b20e2, no game-local Glide, AA value 5, nothing staged)"
  else
    echo "!!! .124 is NOT as found after the run (unstage rc=$ru, aa rc=$ra, local_glides rc=$rl, box_state rc=$rb) - put it back by hand"
  fi
  python3 scripts/fleet/deployhold.py release 192.168.1.124
  echo "overlap done $(date +%H:%M:%S) rc=$rc"
}
trap finish EXIT
python3 scripts/fleet/safe-reboot.py 192.168.1.124 > $D/reboot.txt 2>&1 \
  || { tail -8 $D/reboot.txt; echo "!!! safe-reboot refused or the box did not come back - not run"; exit 1; }
echo "rebooted $(date +%H:%M:%S); settling 150 s"
sleep 150
run() {   # tag, then glidelab_run.py arguments
  local tag=$1; shift
  echo "== $tag: $*"
  # the previous row's log gone first: a session that never starts must read "no RESULT"
  $OV rmlog || { echo "!!! $tag: the old overlap.log could not be removed - stopping"; exit 1; }
  python3 $T/glidelab_run.py 192.168.1.124 overlap --res 640x480 --exe $EXE \
    --json-out $D/overlap.jsonl "$@" > $D/$tag.log 2>&1
  local rc=$?
  grep -E "plan:|glide |glidelab.exe:|REFUSED|refuse|banner|BANNER|!!!" $D/$tag.log | cut -c1-300
  $OV table $D/$tag.log
  [ $rc = 0 ] || { echo "!!! $tag rc=$rc - stopping"; exit 1; }
  sleep 10
}
run c0_sys --cfg 0 --glide "$SYS"
run c5_sys --cfg 5 --glide "$SYS"
staged=1
$OV stage $G94I || { echo "!!! staging the 094i candidate failed"; exit 1; }
run c5_094i --cfg 5 --glide "$STAGED"
