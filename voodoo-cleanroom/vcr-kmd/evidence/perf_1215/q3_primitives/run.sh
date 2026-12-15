#!/bin/bash
# Quake III 1024x768x32 cfg 5 vsync-off: r_primitives (how the engine hands geometry to GL).
# 0 = auto (here: single glDrawElements), 1 = strips through glArrayElement, 2 = single
# glDrawElements, 3 = strips through glDrawElements. Strips mean shared vertices on the bus.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/q3_primitives
export V56K_CLEANROOM_ICD=/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/out/opengl32_retail_v0.1.86.dll
b() { python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles quake3:retrogl --resolutions 1024x768 \
      --depths 32 --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume "$@"; }
for p in 0 1 3 2 0; do
  b --cvar r_primitives=$p --outdir $E/p$p-$(date +%H%M%S) > $E/p$p.$(date +%H%M%S).log 2>&1
  echo "r_primitives=$p $(grep -h -- '-> ' $E/p$p.*.log | tail -1)"
done
