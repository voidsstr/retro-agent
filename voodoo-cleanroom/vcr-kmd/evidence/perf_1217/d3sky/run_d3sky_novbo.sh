#!/bin/bash
# The d3sky viewpoints again with DOOM 3's vertex buffers off (r_useVertexBuffers 0: every vertex
# array a plain client pointer, so no array can be recorded against the wrong bound buffer).
# With them on (run_d3sky.sh) DOOM 3 died in our ICD in both arms reading a vertex-colour array
# past its end (shots/drwtsn32_*.log). Same box state, cvars and arms otherwise. Unattended.
set -u
cd "$(dirname "$0")"
ICD=../../perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll
COMMON="--icd $ICD --spots spots.json --res 1024x768 --settle 300 --hold 90 --timeout 2400 --cvar image_useNormalCompression=1 --cvar r_skipParticles=1 --cvar r_useVertexBuffers=0"
python3 d3shots_spots.py --tag skipnv $COMMON --env RETROGL_CUBEMAP=skip || exit 1
python3 d3shots_spots.py --tag facenv $COMMON --env RETROGL_CUBEMAP=face || exit 1
echo "d3sky novbo done"
