#!/bin/bash
# Quake III 1024x768x32 cfg 5 vsync off: env-only levers (no build). A ... A.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/q3_envsweep
export V56K_CLEANROOM_ICD=/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/out/opengl32_retail_v0.1.86.dll
arm() { n=$1; shift
  python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles quake3:retrogl --resolutions 1024x768 \
    --depths 32 --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume "$@" --outdir $E/$n > $E/$n.log 2>&1
  echo "$n $* $(grep -h -- '-> ' $E/$n.log | tail -1)"; }
arm A1_base
arm B_60hz --env FX_GLIDE_REFRESH_RATE=60
arm C_swappend6 --env FX_GLIDE_SWAPPENDINGCOUNT=6
arm D_swappend1 --env FX_GLIDE_SWAPPENDINGCOUNT=1
arm E_triple --env RETROGL_COLOR_BUFFERS=3
arm A2_base
