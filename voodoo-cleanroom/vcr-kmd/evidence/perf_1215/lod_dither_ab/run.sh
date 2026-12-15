#!/bin/bash
# FX_GLIDE_LOD_DITHER=1 sits in HKLM\...\3dfxvs\Device0\glide (the 3dfx Control Panel, by 12-05), where our
# Glide reads it for every session. A/B/A/B with the env override (env beats the registry in hwcGetenv).
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/lod_dither_ab
export V56K_CLEANROOM_ICD=/home/voidsstr/development/retro-agent/.claude/worktrees/v56k-bench/voodoo-cleanroom/out/opengl32_retail_v0.1.86.dll
arm() { n=$1; shift
  python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles quake3:retrogl --resolutions 1024x768 \
    --depths 32 --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume "$@" --outdir $E/$n > $E/$n.log 2>&1
  echo "$n $* $(grep -h -- '-> ' $E/$n.log | tail -1)"; }
arm A1_regdither1
arm B1_dither0 --env FX_GLIDE_LOD_DITHER=0
arm A2_regdither1
arm B2_dither0 --env FX_GLIDE_LOD_DITHER=0
