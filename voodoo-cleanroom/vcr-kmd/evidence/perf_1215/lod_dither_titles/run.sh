#!/bin/bash
# FX_GLIDE_LOD_DITHER: registry (=1) vs env 0, per title, 1024x768, cfg 5, vsync off. Warm-up = the first arm per title.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/lod_dither_titles
export V56K_CLEANROOM_ICD=/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/out/opengl32_retail_v0.1.86.dll
arm() { n=$1; t=$2; d=$3; shift 3
  python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles $t --resolutions 1024x768 \
    --depths $d --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume "$@" --outdir $E/$n > $E/$n.log 2>&1
  echo "$n $t ${d}bit $* $(grep -h -- '-> ' $E/$n.log | tail -1)"; }
for t in rtcw:retrogl ut99:glide quake2:retrogl serioussam2 cs16; do
  d=32; [ "$t" = "ut99:glide" ] && d=16
  n=${t//:/-}
  arm ${n}_warm $t $d
  arm ${n}_dither1 $t $d
  arm ${n}_dither0 $t $d --env FX_GLIDE_LOD_DITHER=0
done
