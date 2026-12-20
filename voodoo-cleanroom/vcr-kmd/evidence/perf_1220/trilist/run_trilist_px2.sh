#!/bin/bash
# FX_GLIDE_TRILIST pixel identity, repeat (2026-12-20): the first pass found one 32 bpp Quake III
# row (370, 54 px, blue 2 lower with the list on) and nothing at 16 bpp or in RtCW. Two more
# captures of each arm, interleaved off/on/off/on, tell run-to-run variation of the frozen
# frame from a change the list makes: framecmp.py off2-off3, on2-on3, off-on.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist
T=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
GC=$PWD/$E/glide3x_h5_trilist_c_63ef9874.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 63ef9874 ] || { echo "!!! $GC is not 63ef9874"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 30 "TRILIST pixel identity repeat (trishot.py)" || exit 1
for v in "q32_off2 --env FX_GLIDE_TRILIST=0" "q32_on2" "q32_off3 --env FX_GLIDE_TRILIST=0" "q32_on3"; do
  set -- $v
  V56K_CLEANROOM_ICD=$D99 V56K_CLEANROOM_GLIDE=$GC TRISHOT_DIR=$PWD/$E/shots python3 $T "$@" \
    --title quake3 --depth 32 --at 300 --lane allours > $E/trishot_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$1.log | head -3
done
python3 scripts/fleet/deployhold.py release 192.168.1.124
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
python3 $E/framecmp.py $E/shots q32_off2 q32_off3 q32_on2 q32_on3 q32_off2 q32_on2 q32_off3 q32_on3 q32_off q32_off2 q32_on q32_on2
echo "done $(date +%H:%M:%S)"
