#!/bin/bash
# ICD 0.1.93 r5 (e725ddca) regression round on .124: Quake II and Quake III (timedemo, 1024x768x32,
# 4 chips no AA, uncompressed Q3 textures), the defaults against RETROGL_ZBIAS=0 + RETROGL_TNL_COMPACT=0
# (the two 0.1.93 changes that are on in EVERY process) in one boot, A-B-A. 0.1.92's rows on the same
# arms: Quake II 174.3, Quake III 121.6 (perf_1215/forcefxt1, another boot).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
while pgrep -f "[r]un_shots.sh" >/dev/null; do sleep 10; done
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r5.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 900 --cells-file $D/cells_r3.json --outdir $D/r3_cfg5 > $D/r3_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/r3_cfg5.log
