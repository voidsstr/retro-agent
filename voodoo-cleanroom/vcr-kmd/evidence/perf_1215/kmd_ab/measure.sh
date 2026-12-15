#!/bin/bash
# Q3 on whichever kernel is booted: 1024x768x32 x2, 640x480x32 x1 (cfg 5, vsync off), ICD 0.1.86, Glide 0fa2da0a.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/kmd_ab; L=$1
sleep ${2:-150}
export V56K_CLEANROOM_ICD=/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/out/opengl32_retail_v0.1.86.dll
for r in 1024x768 1024x768 640x480; do
  python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles quake3:retrogl --resolutions $r --depths 32 \
    --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume --outdir $E/${L}_${r}_$(date +%H%M%S) > $E/${L}_${r}.$(date +%H%M%S).log 2>&1
  echo "$L $r $(grep -h -- "-> " $E/${L}_${r}.*.log | tail -1)"
done
