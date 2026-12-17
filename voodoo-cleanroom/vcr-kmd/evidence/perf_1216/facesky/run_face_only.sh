#!/bin/bash
# The face arm alone (the defaults arm's 21 frames were taken by run_facesky.sh's first run).
set -e
cd "$(dirname "$0")"
ICD=../icd094/opengl32_retail_v0.1.94_icd094.dll
W=$(python3 -c "print(','.join(['100']*21))")
python3 d3shots_facesky.py --tag fs_face --icd $ICD --waits $W --cvar image_useNormalCompression=1 --env RETROGL_CUBEMAP=face
