#!/bin/bash
# glidelab overlap, second sweep, on .124 (clean-room lane, 2026-12-22): the CPU's real lead over
# the V5 6000's bus. The first sweep (../overlap/README.md) found the lead at least 920 B - the
# most its 4 us spins could show - with 1.8 KB and 3.5 KB groups hiding the whole spin. This one
# sweeps groups that are always bigger than the lead and spins long enough to outlast it, so
# hidden_bytes levels off AT the lead:
#   K 16,32,64,128,256,512,1536 triangles a group (1.8 KB to 168 KB, 112 B each with RtCW's vertex)
#   S 0,2,4,8,16,32,64,100 us of register-only spin after each group
#   5 rounds x 30 batches of 1536 triangles (glidelab_run.py bounds the work at 54.7 s, timeout 180 s)
# Two sessions with the system32 Glide (094g C d2c099dc), nothing staged:
#   1. c0_sys: cfg 0 (one chip);   2. c5_sys: cfg 5 (4-chip SLI, the benchmark config).
# The lead is the CPU's, the chipset's and the bridge's, not the Glide's - the first sweep's 094i
# row agreed with the system Glide within 0.05 us - so no candidate is staged.
# One clean boot (safe-reboot.py); .124 held off autodeploy throughout; its state checked before
# and after (box_state.py: system32 glide3x 094g d2c099dc and ICD 0.1.100 aa5b20e2;
# local_glides.py: no game-local glide3x.dll); the AA value (5 before) is 5 after - the last row
# writes it, and the exit trap puts it back if a row failed before that. The glidelab.exe is the
# first sweep's committed build, checked by md5 before anything connects.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/overlap2
D1=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/overlap
T=voodoo-cleanroom/vcr-kmd/tools
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
EXE=$D1/glidelab_overlap_b736d0ba.exe
EXE_MD5=b736d0ba1cc1322d3090095eb474de44
SYS='C:\WINDOWS\system32\glide3x.dll'
OV="python3 $D1/ovstep.py"
CELLS=(--ov-k 16,32,64,128,256,512,1536 --ov-spin 0,2,4,8,16,32,64,100 --tris-batches 30 --tris-rounds 5)
[ "$(md5sum < $EXE | cut -d' ' -f1)" = $EXE_MD5 ] || { echo "!!! $EXE is not $EXE_MD5"; exit 1; }
[ "$(cut -d' ' -f1 $D1/glidelab.md5)" = $EXE_MD5 ] || { echo "!!! $D1/glidelab.md5 names another build"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py --glide d2c099dc --icd aa5b20e2 > $D/box_state_before.txt 2>&1 \
  || { cat $D/box_state_before.txt; echo "!!! .124 is not in the gates' state (094g d2c099dc + ICD 0.1.100 aa5b20e2) - not run"; exit 1; }
python3 $LG > $D/local_glides_before.txt 2>&1 \
  || { cat $D/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
AA0=$($OV aa 2> $D/aa_before.txt) || { cat $D/aa_before.txt; echo "!!! the AA value could not be read - not run"; exit 1; }
echo "$AA0" >> $D/aa_before.txt
[ "$AA0" = 5 ] || { echo "!!! SSTH3_SLI_AA_CONFIGURATION is '$AA0', not 5 (the benchmark state every step leaves) - not run"; exit 1; }
echo ".124 as found: system32 glide3x d2c099dc, ICD aa5b20e2, no game-local Glide, AA value 5"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 60 "glidelab overlap2 (perf_1221/overlap2/run_overlap2.sh)" || exit 1
finish() {
  local rc=$? ra rl rb
  $OV aa-ensure 5 > $D/aa_after.txt 2>&1; ra=$?; cat $D/aa_after.txt
  python3 $LG > $D/local_glides_after.txt 2>&1; rl=$?; cat $D/local_glides_after.txt
  python3 $TG/box_state.py --glide d2c099dc --icd aa5b20e2 > $D/box_state_after.txt 2>&1; rb=$?
  cat $D/box_state_after.txt
  if [ $ra = 0 ] && [ $rl = 0 ] && [ $rb = 0 ]; then
    echo ".124 is as found (glide3x d2c099dc, ICD aa5b20e2, no game-local Glide, AA value 5)"
  else
    echo "!!! .124 is NOT as found after the run (aa rc=$ra, local_glides rc=$rl, box_state rc=$rb) - put it back by hand"
  fi
  python3 scripts/fleet/deployhold.py release 192.168.1.124
  echo "overlap2 done $(date +%H:%M:%S) rc=$rc"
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
    --json-out $D/overlap2.jsonl "$@" > $D/$tag.log 2>&1
  local rc=$?
  grep -E "plan:|glide |glidelab.exe:|REFUSED|refuse|banner|BANNER|!!!" $D/$tag.log | cut -c1-300
  $OV table $D/$tag.log
  [ $rc = 0 ] || { echo "!!! $tag rc=$rc - stopping"; exit 1; }
  sleep 10
}
run c0_sys --cfg 0 --glide "$SYS" "${CELLS[@]}"
run c5_sys --cfg 5 --glide "$SYS" "${CELLS[@]}"
