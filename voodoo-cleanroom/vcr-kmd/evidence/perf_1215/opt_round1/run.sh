#!/bin/bash
# Round 1 of the GPU-side work, Quake III 1.32c demo four 1024x768x32 cfg 5 vsync off, mipmap dithering OFF
# (registry FX_GLIDE_LOD_DITHER=0 since 2026-12-15 06:40, the user's choice). Game-local swaps only.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/opt_round1; B=$PWD/$E/bin
export V56K_ALLOW_ICD_DOWNGRADE=1          # game-local A/B between 0.1.86/87/88; system32 stays 0.1.86
arm() { n=$1; t=$2; icd=$3; shift 3
  V56K_CLEANROOM_ICD=$B/$icd V56K_CLEANROOM_GLIDE=$B/glide3x_h5_stats_04f57c2.dll \
  python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles $t --resolutions 1024x768 \
    --depths 32 --configs 5 --env FX_GLIDE_SWAPINTERVAL=0 --no-resume "$@" --outdir $E/$n > $E/$n.log 2>&1
  echo "$n $t $icd $* $(grep -h -- '-> ' $E/$n.log | tail -1)"; }
arm A0_base86          quake3:retrogl opengl32_retail_v0.1.86.dll
arm S0_statsglide_off  quake3:allours opengl32_retail_v0.1.86.dll
arm S1_statsglide_on   quake3:allours opengl32_retail_v0.1.86.dll --env 'FX_GLIDE_STATS=C:\vcr\gstats_q3.jsonl'
arm T0_icd87_off       quake3:retrogl opengl32_retail_v0.1.87.dll
arm T2_icd87_strips2   quake3:retrogl opengl32_retail_v0.1.87.dll --env RETROGL_STRIPS=2
arm T1_icd87_strips1   quake3:retrogl opengl32_retail_v0.1.87.dll --env RETROGL_STRIPS=1
arm U0_icd88_off       quake3:retrogl opengl32_retail_v0.1.88.dll
arm U1_icd88_shadow    quake3:retrogl opengl32_retail_v0.1.88.dll --env RETROGL_EXT_SHADOW=1
arm U2_icd88_eager     quake3:retrogl opengl32_retail_v0.1.88.dll --env RETROGL_EAGER_TEX=1
arm U3_icd88_both      quake3:retrogl opengl32_retail_v0.1.88.dll --env RETROGL_EXT_SHADOW=1 --env RETROGL_EAGER_TEX=1
arm A1_base86          quake3:retrogl opengl32_retail_v0.1.86.dll
