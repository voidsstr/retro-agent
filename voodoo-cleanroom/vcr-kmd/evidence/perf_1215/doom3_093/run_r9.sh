#!/bin/bash
# ICD 0.1.93 r9 (44a125ab) = r8 + the DOT3 emit fix (fxvb.c fxChooseVertexState through fxdoom3.h
# fxd3_emit_units): a palette DOT3 draw emits unit 0's st only, so the normal map is sampled at its own
# coordinates - r1..r8 sampled it at unit 1's light vector x a stale scale (the 0.1.93 audit). On .124,
# 4 chips no AA, 32-bit, after the 4x-AA round has ended: one clean boot (cfg 5 round reboots), r9 cells,
# then r8 reference cells in the same boot, then matched-frame shots r9 bump (vertex) / r9 draw.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
while pgrep -f "[a]a_lodbias/run.sh" >/dev/null; do sleep 20; done
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r9.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_r9.json --outdir $D/r9_cfg5 > $D/r9_cfg5.log 2>&1
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r8.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_r9_r8ref.json --outdir $D/r9_r8ref_cfg5 > $D/r9_r8ref_cfg5.log 2>&1
python3 $D/d3shots_093.py --tag r9_bump --icd opengl32_retail_v0.1.93_r9.dll \
  --cvar image_useNormalCompression=1 > $D/shots_r9.log 2>&1
python3 $D/d3shots_093.py --tag r9_draw --icd opengl32_retail_v0.1.93_r9.dll \
  --cvar image_useNormalCompression=1 --env RETROGL_DOT3=draw >> $D/shots_r9.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/r9_cfg5.log $D/r9_r8ref_cfg5.log
cat $D/shots_r9.log
