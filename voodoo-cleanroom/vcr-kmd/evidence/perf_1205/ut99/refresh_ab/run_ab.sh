#!/bin/bash
# UT99 436 on .124 (V5 6000, 4 chips cfg 5, our h5 Glide via GlideXP 2.70), UTbench.dem 1024x768x16.
# "UT lags / stutters once in a while and doesn't seem as fast as it should be" (2026-12-05):
# the box plays Glide with FX_GLIDE_SWAPINTERVAL=1 (system env), UT asks Glide for 60 Hz,
# double-buffered, CacheSizeMegs=4. One knob added per arm; arms share one outdir (the resume
# key carries the knobs). Stops at the first non-zero exit.
cd "$(dirname "$0")/../../../../../.." || exit 9
O=voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ut99/refresh_ab
B="python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles ut99:glide --resolutions 1024x768 --depths 16 --configs 5 --outdir $O"
R=GlideDrv.GlideRenderDevice:RefreshRate=100Hz
C=Engine.GameEngine:CacheSizeMegs=32
set -o pipefail
run() { echo "=== arm $1: ${*:2}"; $B "${@:2}" 2>&1 | tee -a "$O/arm_$1.log"; rc=$?; echo "=== arm $1 rc=$rc"; [ $rc -eq 0 ] || exit $rc; }
run A --env FX_GLIDE_SWAPINTERVAL=1
run B --env FX_GLIDE_SWAPINTERVAL=1 --ini $R
run C --env FX_GLIDE_SWAPINTERVAL=1 --env FX_GLIDE_ALLOC_COLOR=3 --ini $R
run D --env FX_GLIDE_SWAPINTERVAL=1 --env FX_GLIDE_ALLOC_COLOR=3 --ini $R --ini $C
run E --env FX_GLIDE_SWAPINTERVAL=0 --ini $C
run F --env FX_GLIDE_SWAPINTERVAL=0
echo "=== all arms done"
