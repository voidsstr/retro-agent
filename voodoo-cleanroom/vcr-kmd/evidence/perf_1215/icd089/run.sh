#!/bin/bash
# ICD 0.1.89 (state shadow on by default, RETROGL_TEXCOMPRESS) on .124, 4 chips cfg 5, vsync off, 2026-12-15.
# Same stack as matrix_noaa except the ICD: vcr-kmd f8364ee6/a47e964c, Glide 0fa2da0a, mipmap dithering off.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/icd089
cell() { n=$1; t=$2; r=$3; d=$4; shift 4
  python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles $t --resolutions $r --depths $d \
    --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume "$@" --outdir $E/$n > $E/$n.log 2>&1
  echo "$n $t ${r}x$d $* $(grep -h -- '-> ' $E/$n.log | tail -1 | sed 's/.*-> //' | cut -c1-60)"; }
cell q3_warm        quake3:retrogl 1024x768 32 --cvar r_ext_compressed_textures=0
cell q3_1024x32     quake3:retrogl 1024x768 32 --cvar r_ext_compressed_textures=0
cell q3_1024x32_tc  quake3:retrogl 1024x768 32 --cvar r_ext_compressed_textures=1
cell q3_1024x32_shoff quake3:retrogl 1024x768 32 --cvar r_ext_compressed_textures=0 --env RETROGL_EXT_SHADOW=0
cell q2_1024x32     quake2:retrogl 1024x768 32
