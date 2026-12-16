#!/bin/bash
# ICD 0.1.93 r6 (f5dbebcc: RETROGL_DOT3=vertex, the default - per-vertex light term x per-draw bump
# ratio; r4/r5's one light direction per draw lit DOOM 3's player hand and weapon black) on .124:
# first a matched-frame capture of the vertex mode, then a round: skip, vertex, draw at 640x480 and
# vertex at 1024x768 (stock DOOM3.exe, timedemo demo1 usecache, Low spec, cfg 5, 32-bit, one boot).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
while pgrep -f "[r]un_r3.sh" >/dev/null; do sleep 10; done
python3 $D/d3shots_093.py --tag r6_bump_vertex --icd opengl32_retail_v0.1.93_r6.dll \
  --cvar image_useNormalCompression=1 > $D/shots_r6.log 2>&1
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r6.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_r4.json --outdir $D/r4_cfg5 > $D/r4_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/r4_cfg5.log
