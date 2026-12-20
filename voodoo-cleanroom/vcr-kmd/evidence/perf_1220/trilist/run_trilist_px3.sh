#!/bin/bash
# FX_GLIDE_TRILIST pixel identity, third pass (2026-12-20). Passes 1-2: three off captures of the
# frozen Quake III frame (32 bpp) identical to each other; of three on captures one identical to
# them and two each differing in ONE row (370, then 407: a wall's horizontal triangle edge, R/B 2-6
# steps). Six more of each arm, interleaved, say whether the off arm ever varies too.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist
T=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
GC=$PWD/$E/glide3x_h5_trilist_c_63ef9874.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 63ef9874 ] || { echo "!!! $GC is not 63ef9874"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 40 "TRILIST pixel identity, pass 3 (trishot.py)" || exit 1
for n in 4 5 6 7 8 9; do
  for arm in off on; do
    l=q32_${arm}$n; extra=""; [ $arm = off ] && extra="--env FX_GLIDE_TRILIST=0"
    V56K_CLEANROOM_ICD=$D99 V56K_CLEANROOM_GLIDE=$GC TRISHOT_DIR=$PWD/$E/shots python3 $T $l $extra \
      --title quake3 --depth 32 --at 300 --lane allours > $E/trishot_$l.log 2>&1 || echo "!!! trishot $l rc=$?"
    grep -hE "^still:|Traceback|Error" $E/trishot_$l.log | head -2
  done
done
python3 scripts/fleet/deployhold.py release 192.168.1.124
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
# every capture against the first off capture (q32_off), then each arm's runs against each other
args=""; for l in q32_off2 q32_off3 q32_off4 q32_off5 q32_off6 q32_off7 q32_off8 q32_off9 \
                  q32_on q32_on2 q32_on3 q32_on4 q32_on5 q32_on6 q32_on7 q32_on8 q32_on9; do args="$args q32_off $l"; done
python3 $E/framecmp.py $E/shots $args
echo "done $(date +%H:%M:%S)"
