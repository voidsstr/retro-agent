#!/bin/bash
# uvid, white and black on the 0.1.98 FXT1-encoder test ICD (fork retro3dfx-098-fxt1 5dbd112, DLL
# 44e5ba3d), face mode, textures stored as FXT1 (the default). Question: does the new encoder remove
# the green deficit that 0.1.97 showed (-0.026 on t) while RETROGL_TEXCOMPRESS=0 showed none?
set -u
cd "$(dirname "$0")" || exit 1
DLL=../icd098/opengl32_retail_v0.1.98-fxt1test.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = 44e5ba3d5d10f77c7316c4dc979566a0 ] || { echo "!!! $DLL is not 44e5ba3d"; exit 1; }
md5sum -c harness/cubesets.md5 || exit 1
W=$(python3 -c "print(','.join(['100'] * 21))")
for set in ${SETS:-uvid white black}; do
  echo "=== $set start $(date +%H:%M:%S)"
  python3 d3shots_cubesets.py --tag "cs98e_$set" --icd "$DLL" --pk4 "harness/cubesets/zz$set.pk4" \
    --waits "$W" --cvar image_useNormalCompression=1 --env RETROGL_CUBEMAP=face || echo "!!! $set rc=$?"
done
echo "done $(date +%H:%M:%S)"
