#!/bin/bash
# The V5 half of d3ref's cube-set comparison: DOOM 3 demo1 on .124 with ICD 0.1.97 (the LEQUAL depth fix with FXCF_SPLIT_BIAS 256) and
# RETROGL_CUBEMAP=face, once per cube set the reference harness rendered (harness/mkcubesets.py:
# faceid, uvid, black, white), 21 frames each at facesky's points (demo frames 100 ... 2100).
# Untimed screenshots in whatever clean no-AA boot the box is in (run it after a queue whose own
# post check says AA is disarmed); no reboot. d3shots_cubesets.py installs each set as
# base\zzcubeid.pk4 for its run and removes it again, checked by listing the folder.
set -u
cd "$(dirname "$0")" || exit 1
DLL=../icd097/opengl32_retail_v0.1.97.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = bfe7079fda983a3db25ebfa22f964d7f ] || { echo "!!! $DLL is not bfe7079f"; exit 1; }
md5sum -c harness/cubesets.md5 || { echo "!!! the cube-set pk4s are not the ones the reference rendered"; exit 1; }
W=$(python3 -c "print(','.join(['100'] * 21))")
echo "start $(date +%H:%M:%S)"
for set in ${SETS:-faceid uvid black white}; do
  echo "=== $set start $(date +%H:%M:%S)"
  python3 d3shots_cubesets.py --tag "cs97_$set" --icd "$DLL" --pk4 "harness/cubesets/zz$set.pk4" \
    --waits "$W" --cvar image_useNormalCompression=1 --env RETROGL_CUBEMAP=face || echo "!!! $set rc=$?"
  echo "=== $set end $(date +%H:%M:%S)"
done
echo "done $(date +%H:%M:%S)"
