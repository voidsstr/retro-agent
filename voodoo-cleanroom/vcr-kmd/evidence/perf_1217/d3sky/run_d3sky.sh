#!/bin/bash
# DOOM 3 at five viewpoints with the cube-mapped sky (and env-reflecting glass) in view, found and
# independently verified from the map data (spots.json): the default RETROGL_CUBEMAP=skip, then face.
# .124: ICD 0.1.94 (679f8c11) as the system ICD, Glide 094 C d2c099dc, cfg 5 (4 chips, no AA), 1024x768x32,
# bump mapping on (image_useNormalCompression 1), particles off in both arms (r_skipParticles 1: the dust
# drifts differently between runs and veils the sky). Unattended.
set -u
cd "$(dirname "$0")"
ICD=../../perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll
COMMON="--icd $ICD --spots spots.json --res 1024x768 --settle 300 --hold 90 --timeout 2400 --cvar image_useNormalCompression=1 --cvar r_skipParticles=1"
python3 d3shots_spots.py --tag skip $COMMON --env RETROGL_CUBEMAP=skip || exit 1
python3 d3shots_spots.py --tag face $COMMON --env RETROGL_CUBEMAP=face || exit 1
echo "d3sky done"
