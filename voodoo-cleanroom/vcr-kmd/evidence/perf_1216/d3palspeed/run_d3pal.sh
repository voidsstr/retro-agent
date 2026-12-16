#!/bin/bash
# ICD 0.1.94 d3palspeed (fork retro3dfx-094-palette c1395e9 on 0.1.93 r10 26d6ee5, built d473a9a6) on
# .124 - NOT RUN by the agent that wrote it (no hardware access); the lead runs it.
# RETROGL_DOT3PAL: fast (the default: cached normals, integer builders bit-exact to 0.1.93's, flat
# palettes keyed without their texel, no resend of a palette the table holds at 6666 precision),
# 0 (0.1.93's builders and download policy, for the A/B - with the stale-table fix), nodl
# (MEASUREMENT: no download while a DOT3 palette is in the table - a WRONG picture). Every mode has the
# cheaper per-vertex loop (exact) and the audit fixes (a stride-0 light, the scratch's grow).
# First matched-frame captures of fast / 0 / nodl, then one clean-boot round A with this ICD (A-B-A-B
# at 640x480, nodl, the default normal maps, A-B at 1024x768), then round B with the r10 ICD in the
# same boot (bump on, default maps: the per-vertex loop's own gain). Stock DOOM3.exe, timedemo demo1
# usecache, Low spec, cfg 5, 32-bit. Design and what to look at:
# voodoo-cleanroom/docs/research/doom3-v5/impl-d3palspeed.md.
# BEFORE running: add "RETROGL_DOT3PAL": "" to scripts/benchmarks/v56k_bench.py ICD_ENV_PINS.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/d3palspeed
R10=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/d3shots_093.py
DLL=$PWD/$D/opengl32_retail_v0.1.94_d3pal.dll
python3 $S --tag d3pal_fast --icd "$DLL" --cvar image_useNormalCompression=1 > $D/shots.log 2>&1
python3 $S --tag d3pal_ref --icd "$DLL" --cvar image_useNormalCompression=1 \
  --env RETROGL_DOT3PAL=0 >> $D/shots.log 2>&1
python3 $S --tag d3pal_nodl --icd "$DLL" --cvar image_useNormalCompression=1 \
  --env RETROGL_DOT3PAL=nodl >> $D/shots.log 2>&1
V56K_CLEANROOM_ICD=$DLL \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_d3pal.json --outdir $D/round_cfg5 > $D/round_cfg5.log 2>&1
V56K_CLEANROOM_ICD=$PWD/$R10 \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_d3pal_r10ref.json --outdir $D/round_r10ref_cfg5 \
  > $D/round_r10ref_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/round_cfg5.log $D/round_r10ref_cfg5.log
