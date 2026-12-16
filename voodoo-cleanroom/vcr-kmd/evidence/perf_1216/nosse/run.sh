#!/bin/bash
# r07 T9a / the ReinventFX article's "SSE" item, zero code: Mesa 6.2 picks its SSE transforms on the
# Athlon XP; MESA_NO_SSE=1 falls back to the 3DNow! ones (common_x86.c). ICD 0.1.93 r8 (d72360b1),
# .124 4 chips no AA, 32-bit, one clean boot, A-B-A: DOOM 3 (stock exe, bump pass skipped, 640x480)
# and Quake III (timedemo, 1024x768, uncompressed textures).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/nosse
V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r8.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells.json --outdir $D/cfg5 > $D/cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/cfg5.log
