#!/bin/bash
# After after_h8.sh (pid given) on .124, in order (clean-room lane, 2026-12-20):
#   1. ubcolor/run_ubcolor.sh  - ICD 0.1.103-ubcolor1: RETROGL_UBCOLOR, RETROGL_STRIPS=2 and both,
#                                 cfg 5, no reboot (the boot the TRILIST gate left), then pictures;
#                                 puts 0.1.100 back
#   2. tse_speed/run_tse.sh 5  - Serious Sam TSE, Speed preset against the box's own, cfg 5, no reboot
#                                 (queue H10 b)
#   3. the asm Glide 094g quake stage (perf_1216/glide094/run_ab_094g.sh quake, queue H10 c): its own
#      clean boot; results in asmquake/ab_quake (OUTROOT), STAGE_OK only if every check passed
#   4. tse_speed/run_tse.sh 7  - TSE at 4x AA, its own clean boot (queue H10 b)
# Any step that reports a failed round stops the chain: the next step would only meet a refused or
# stuck board. Each step holds .124 off autodeploy itself.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1220
PREV=${1:?pid of after_h8.sh}
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
echo "waiting for after_h8.sh (pid $PREV) $(date +%H:%M:%S)"
while kill -0 "$PREV" 2>/dev/null; do sleep 20; done
echo "after_h8 ended $(date +%H:%M:%S)"
tail -3 $P/after_h8.log
if ! grep -q "^gate rc=0" $P/after_h8.log; then echo "!!! the TRILIST gate did not end rc=0 - chain stopped"; exit 1; fi
if grep -q "!!! round rc=" $P/trilist/gate/run_gate.log; then echo "!!! the gate's round failed - chain stopped"; exit 1; fi
sleep 30
bash $P/ubcolor/run_ubcolor.sh > $P/ubcolor/run_ubcolor.log 2>&1
echo "ubcolor rc=$? $(date +%H:%M:%S)"
if grep -q "!!! round rc=" $P/ubcolor/run_ubcolor.log; then echo "!!! ubcolor round failed - chain stopped"; exit 1; fi
sleep 30
bash $P/tse_speed/run_tse.sh 5 > $P/tse_speed/run_tse5.log 2>&1; rc=$?
echo "tse cfg 5 rc=$rc $(date +%H:%M:%S)"
[ $rc = 0 ] || { echo "!!! tse cfg 5 failed - chain stopped"; exit 1; }
sleep 30
ICD=$ICD OUTROOT=$PWD/$P/asmquake bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/run_ab_094g.sh quake \
  > $P/asmquake/ab_quake.out 2>&1; rc=$?
echo "asm quake stage rc=$rc $(date +%H:%M:%S)"
tail -4 $P/asmquake/ab_quake.out
[ $rc = 0 ] || { echo "!!! asm quake stage failed - chain stopped (read asmquake/ab_quake.out before anything else touches the box)"; exit 1; }
sleep 30
bash $P/tse_speed/run_tse.sh 7 > $P/tse_speed/run_tse7.log 2>&1; rc=$?
echo "tse cfg 7 rc=$rc $(date +%H:%M:%S)"
echo "chain2 done $(date +%H:%M:%S)"
