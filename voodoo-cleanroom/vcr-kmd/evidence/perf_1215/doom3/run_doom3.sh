#!/bin/bash
# DOOM 3 1.3 baseline on the V5 6000 (.124): `timedemo demo1 usecache` (Low spec), our ICD 0.1.91 as the
# SYSTEM ICD over system32's glide3x, 4 chips no AA (cfg 5), in the current clean boot.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3
V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_doom3_baseline.json --outdir $D/baseline_cfg5 > $D/baseline_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/baseline_cfg5.log
