#!/bin/bash
# ICD 0.1.93 r4 (r2 = the extension block out of its #if 0 - r1 advertised nothing; r3 + RETROGL_AA_LOD_BIAS; r4 + RETROGL_TNL_COMPACT, glDrawElements without the per-index loopback) on .124,
# round 2: the STOCK DOOM3.exe (cube map + DOT3 + two-sided stencil advertised to doom3*.exe),
# timedemo demo1 usecache, Low spec, 4 chips no AA (cfg 5), 32-bit, one clean boot. Arms at 640x480:
# DOT3 skip (no bump pass) / bump on (image_useNormalCompression 1: paletted normal maps, the
# per-draw DOT3 palette) / each again with r_useTwoSidedStencil 0 (two-sided stencil isolated);
# compaction off (RETROGL_TNL_COMPACT=0) for skip and bump at 640; at 1024x768: skip and bump.
set -u
cd "$(git rev-parse --show-toplevel)"
while pgrep -f "[r]un_r1.sh" >/dev/null; do sleep 10; done
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r4.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_r2.json --outdir $D/r2_cfg5 > $D/r2_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/r2_cfg5.log
