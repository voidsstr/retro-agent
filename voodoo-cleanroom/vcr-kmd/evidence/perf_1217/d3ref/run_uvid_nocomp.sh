#!/bin/bash
# uvid on ICD 0.1.97 face mode with RETROGL_TEXCOMPRESS=0 (textures stored uncompressed): whether
# the V5's green deficit in the cube faces (out/st_swap_1700_097.txt: -0.026 on G, on either axis)
# comes from the FXT1 store of DOOM 3's S3TC images.
set -u
cd "$(dirname "$0")" || exit 1
DLL=../icd097/opengl32_retail_v0.1.97.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = bfe7079fda983a3db25ebfa22f964d7f ] || { echo "!!! $DLL is not bfe7079f"; exit 1; }
md5sum -c harness/cubesets.md5 || exit 1
W=$(python3 -c "print(','.join(['100'] * 21))")
for set in ${SETS:-uvid white black faceid}; do
  echo "=== $set start $(date +%H:%M:%S)"
  python3 d3shots_cubesets.py --tag "cs97nc_$set" --icd "$DLL" --pk4 "harness/cubesets/zz$set.pk4" \
    --waits "$W" --cvar image_useNormalCompression=1 --env RETROGL_CUBEMAP=face --env RETROGL_TEXCOMPRESS=0 || echo "!!! $set rc=$?"
done
echo "done $(date +%H:%M:%S)"
