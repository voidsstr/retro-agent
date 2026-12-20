#!/bin/bash
# FX_GLIDE_TRILIST pixel identity on .124 (2026-12-20): the same frozen frame with the TRILIST
# candidate (63ef9874) staged beside the game, FX_GLIDE_TRILIST=0 against unset, in Quake III
# (demo four after 300 timedemo frames) at 32 and 16 bpp and RtCW (wolfbench's first frame) at
# 16 bpp; trishot.py's fbshot --clut, twice each. The ICD is 0.1.99, the deployed one.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist
T=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
GC=$PWD/$E/glide3x_h5_trilist_c_63ef9874.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 63ef9874 ] || { echo "!!! $GC is not 63ef9874"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 30 "TRILIST pixel identity (trishot.py)" || exit 1
for v in "q32_off --title quake3 --depth 32 --at 300 --env FX_GLIDE_TRILIST=0" \
         "q32_on --title quake3 --depth 32 --at 300" \
         "q16_off --title quake3 --depth 16 --at 300 --env FX_GLIDE_TRILIST=0" \
         "q16_on --title quake3 --depth 16 --at 300" \
         "r16_off --title rtcw --depth 16 --env FX_GLIDE_TRILIST=0" \
         "r16_on --title rtcw --depth 16"; do
  set -- $v
  V56K_CLEANROOM_ICD=$D99 V56K_CLEANROOM_GLIDE=$GC TRISHOT_DIR=$PWD/$E/shots python3 $T "$@" --lane allours \
    > $E/trishot_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$1.log | head -3
done
python3 scripts/fleet/deployhold.py release 192.168.1.124
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
