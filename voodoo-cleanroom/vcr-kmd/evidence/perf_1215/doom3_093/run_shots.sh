#!/bin/bash
# Matched-frame captures for ICD 0.1.93 r5 (d3shots_093.py): bump on, bump skipped, bump on with
# compaction off (must equal bump on pixel for pixel). One box, one run at a time.
set -u
cd "$(dirname "$0")"
I=opengl32_retail_v0.1.93_r5.dll
python3 d3shots_093.py --tag r5_bump --icd $I --cvar image_useNormalCompression=1
python3 d3shots_093.py --tag r5_skip --icd $I --env RETROGL_DOT3=skip
python3 d3shots_093.py --tag r5_bump_nocompact --icd $I --cvar image_useNormalCompression=1 --env RETROGL_TNL_COMPACT=0
