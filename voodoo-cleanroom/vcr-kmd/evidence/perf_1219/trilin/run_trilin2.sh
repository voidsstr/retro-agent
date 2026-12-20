#!/bin/bash
# Second picture round (2026-12-20), the same six captures as run_trilin.sh's first half with the 2D
# layer off (trishot.py: cg_draw2D 0 - the first round's frames were RtCW's scoreboard over the
# ground) into shots2/; one retry for a run whose demo dropped (round 1: ours_near16 "Disconnected
# from server"). Then 0.1.99 goes back as the system ICD.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin
DT=$PWD/$E/opengl32_retail_v0.1.101cull2.dll
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = 7d7a37e3 ] || { echo "!!! $DT is not 7d7a37e3"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 30 "trilinear pictures, 2D off (trishot.py)" || exit 1
for v in "ours_near32 --lane retrogl --depth 32" \
         "ours_dith32 --lane retrogl --depth 32 --env RETROGL_TRILINEAR=dither" \
         "w3d32 --lane openglv5 --depth 32" \
         "ours_near16 --lane retrogl --depth 16" \
         "ours_dith16 --lane retrogl --depth 16 --env RETROGL_TRILINEAR=dither" \
         "w3d16 --lane openglv5 --depth 16"; do
  set -- $v
  for try in 1 2; do
    V56K_CLEANROOM_ICD=$DT TRISHOT_DIR=shots2 python3 $E/trishot.py "$@" > $E/trishot2_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
    grep -hE "^still:|Traceback|Error" $E/trishot2_$1.log | head -3
    grep -aq "Disconnected from server" $E/shots2/$1/game.log 2>/dev/null || break
    echo "!!! $1: the demo dropped (Disconnected from server) - try $try"
  done
done
python3 scripts/fleet/deployhold.py release 192.168.1.124
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
