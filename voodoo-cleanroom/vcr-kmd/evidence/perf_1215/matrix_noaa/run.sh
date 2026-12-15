#!/bin/bash
# Like-for-like non-AA matrix against the published V5 6000 cells (perf_1205/TARGETS.md), 2026-12-15.
# Stack: vcr-kmd f8364ee6/a47e964c, Glide 0fa2da0a (samemode), ICD 0.1.86; mipmap dithering OFF (registry);
# textures uncompressed (Quake III's default); 4 chips cfg 5; vsync off. A warm-up run per title is discarded.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/matrix_noaa
export V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/opt_round1/bin/opengl32_retail_v0.1.86.dll
cell() { n=$1; t=$2; r=$3; d=$4; shift 4
  python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles $t --resolutions $r --depths $d \
    --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume "$@" --outdir $E/$n > $E/$n.log 2>&1
  echo "$n $t ${r}x$d $(grep -h -- '-> ' $E/$n.log | tail -1 | sed 's/.*-> //' | cut -c1-60)"; }
cell q3_warm      quake3:retrogl 1024x768 32 --cvar r_ext_compressed_textures=0
cell q3_640x32    quake3:retrogl 640x480 32 --cvar r_ext_compressed_textures=0
cell q3_800x32    quake3:retrogl 800x600 32 --cvar r_ext_compressed_textures=0
cell q3_1024x16   quake3:retrogl 1024x768 16 --cvar r_ext_compressed_textures=0
cell q3_1024x32   quake3:retrogl 1024x768 32 --cvar r_ext_compressed_textures=0
cell q3_1280x32   quake3:retrogl 1280x1024 32 --cvar r_ext_compressed_textures=0
cell q3_1600x16   quake3:retrogl 1600x1200 16 --cvar r_ext_compressed_textures=0
cell q3_1600x32   quake3:retrogl 1600x1200 32 --cvar r_ext_compressed_textures=0
cell q2_warm      quake2:retrogl 1024x768 32
cell q2_640x16    quake2:retrogl 640x480 16
cell q2_1024x32   quake2:retrogl 1024x768 32
cell q2_1280x32   quake2:retrogl 1280x960 32
cell q2_1600x16   quake2:retrogl 1600x1200 16
cell rtcw_warm    rtcw:retrogl 1024x768 32
cell rtcw_1024x32 rtcw:retrogl 1024x768 32
cell ut_warm      ut99:glide 1024x768 16
cell ut_1024x16   ut99:glide 1024x768 16
cell tse_warm     serioussam2 1024x768 32
cell tse_1024x32  serioussam2 1024x768 32
cell cs_warm      cs16 1024x768 32
cell cs_1024x32_a cs16 1024x768 32
cell cs_1024x32_b cs16 1024x768 32
cell cs_1024x32_c cs16 1024x768 32
