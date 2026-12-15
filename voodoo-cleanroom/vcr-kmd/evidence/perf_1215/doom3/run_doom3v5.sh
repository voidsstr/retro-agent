#!/bin/bash
# DOOM 3 1.3 with the cube-map/DOT3 start check bypassed (DOOM3_V5.exe, doom3_v5patch.py, made on the box
# from its own stock exe): the ARB back end without bump mapping, `timedemo demo1 usecache` (Low spec),
# our ICD 0.1.91 as the SYSTEM ICD over system32's glide3x, 4 chips no AA (cfg 5). Runs after the vanilla
# round (run_doom3.sh) has released the box.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3
while pgrep -f "[r]un_doom3.sh" >/dev/null; do sleep 10; done
V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_doom3v5.json --outdir $D/v5_cfg5 > $D/v5_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/v5_cfg5.log
