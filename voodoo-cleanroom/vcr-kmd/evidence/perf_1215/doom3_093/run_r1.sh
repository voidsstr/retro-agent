#!/bin/bash
# ICD 0.1.93 (fxdoom3.h) on .124, round 1: the stock DOOM3.exe now starts (cube map + DOT3 advertised
# to doom3*.exe), timedemo demo1 usecache, Low spec, 4 chips no AA (cfg 5), 640x480x32, one clean boot.
# Arms: DOT3 skip (no bump pass) / DOT3 draw with paletted normal maps (bump on) / skip with
# r_useTwoSidedStencil 0 (two-sided stencil isolated) / the bypass exe with RETROGL_EMULATE=0 (the
# 0.1.92 path plus the z-bias and glPrioritizeTextures changes) / the same with RETROGL_ZBIAS=0.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r1.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_r1.json --outdir $D/r1_cfg5 > $D/r1_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/r1_cfg5.log
