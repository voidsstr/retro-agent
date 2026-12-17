#!/bin/bash
# Two untimed DOOM 3 demo1 runs on .124 (ICD 0.1.94 679f8c11 as the system ICD, cfg 5, no AA,
# bump mapping on): screenshots every 100 frames (100..2100 of 2,148), the defaults vs
# RETROGL_CUBEMAP=face - to find the frames where face mode draws sky or reflections.
set -e
cd "$(dirname "$0")"
ICD=../icd094/opengl32_retail_v0.1.94_icd094.dll
python3 d3shots_facesky.py --tag fs_def  --icd $ICD --waits 100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100 --cvar image_useNormalCompression=1 --env RETROGL_CUBEMAP=skip
python3 d3shots_facesky.py --tag fs_face --icd $ICD --waits 100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100,100 --cvar image_useNormalCompression=1 --env RETROGL_CUBEMAP=face
