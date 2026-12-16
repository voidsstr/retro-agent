#!/bin/bash
# 4x AA (cfg 7, 4 chips, one clean boot): ICD 0.1.93 r8 (d72360b1). Quake III timedemo 1024x768x32
# uncompressed: RETROGL_AA_LOD_BIAS none / auto (-0.5) / -1.0 / none again - the cost of the AA
# texture-LOD bias (the article's "LOD -1/-2 with Quincunx Smoother" costs -9 %/-20 %). DOOM 3 1.3
# stock exe under 4x AA: full bump (vertex mode) and bump skipped at 640x480, full bump at 1024x768.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/aa_lodbias
V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r8.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 7 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells.json --outdir $D/cfg7 > $D/cfg7.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/cfg7.log
