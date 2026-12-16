#!/bin/bash
# ICD 0.1.93 r8 (d72360b1, the release) on .124: r7 (29a9a2f9) draws a DOT3 draw on an UNPALETTED normal
# map untextured with the per-vertex term instead of dropping it; r8 computes that term without a cube
# lookup for a normalisation or constant cube. First two matched-frame captures - DOOM 3's DEFAULT
# normal maps (image_useNormalCompression 2: none paletted) and full bump mapping (1) - then a round:
# bump (cvar 1), default (no cvar), skip at 640x480 and bump at 1024x768 (stock DOOM3.exe, timedemo
# demo1 usecache, Low spec, cfg 5, 32-bit, one clean boot).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
while pgrep -f "[r]un_r4.sh" >/dev/null; do sleep 10; done
python3 $D/d3shots_093.py --tag r8_default --icd opengl32_retail_v0.1.93_r8.dll > $D/shots_r8.log 2>&1
python3 $D/d3shots_093.py --tag r8_bump --icd opengl32_retail_v0.1.93_r8.dll \
  --cvar image_useNormalCompression=1 >> $D/shots_r8.log 2>&1
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r8.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_r5.json --outdir $D/r5_cfg5 > $D/r5_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/r5_cfg5.log
