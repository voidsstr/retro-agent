#!/bin/bash
# Third picture round (2026-12-20): Quake III demo four frozen after 300 timedemo frames
# (trishot.py --title quake3 --at 300: no HUD, a stone floor receding), our ICD candidate
# 0.1.101-cull2 with RETROGL_TRILINEAR unset (nearest mip) and =dither, at 32 and 16 bpp, into
# shots3/. RtCW's bench demo is a spectator's and keeps the scoreboard up (shots/, shots2/).
# Then 0.1.99 goes back as the system ICD.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin
DT=$PWD/$E/opengl32_retail_v0.1.101cull2.dll
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = 7d7a37e3 ] || { echo "!!! $DT is not 7d7a37e3"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 25 "trilinear pictures, Quake III (trishot.py)" || exit 1
for v in "q3_near32 --depth 32" "q3_dith32 --depth 32 --env RETROGL_TRILINEAR=dither" \
         "q3_near16 --depth 16" "q3_dith16 --depth 16 --env RETROGL_TRILINEAR=dither"; do
  set -- $v
  V56K_CLEANROOM_ICD=$DT TRISHOT_DIR=shots3 python3 $E/trishot.py "$@" --title quake3 --lane retrogl --at 300 \
    > $E/trishot3_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot3_$1.log | head -3
done
python3 scripts/fleet/deployhold.py release 192.168.1.124
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
