#!/bin/bash
# LOD-bias A/B on .124 (one boot): the ICD's default FX_LOD_BIAS (-0.5) against 0, all-ours stack
# (our MesaFX ICD + our h5 Glide + vcr-kmd), 4 chips (cfg 5), vsync OFF for the arms (published
# numbers are vsync off). Order A1 (default), B (0), A2 (default) to see drift.
cd "$(dirname "$0")"/../../../../..
O=voodoo-cleanroom/vcr-kmd/evidence/perf_1205/lodbias_ab
for arm in A1:default B:zero A2:default; do
  tag=${arm%%:*}; kind=${arm##*:}
  extra=""; [ "$kind" = zero ] && extra="--env FX_LOD_BIAS=0"
  timeout 2400 python3 -u scripts/benchmarks/v56k_bench.py --host 192.168.1.124 \
    --titles rtcw:allours,quake3:allours --resolutions 1024x768 --depths 32 --configs 5 \
    --env FX_GLIDE_SWAPINTERVAL=0 $extra --outdir $O/arm_$tag > $O/arm_$tag.log 2>&1
  echo "arm $tag rc=$?" >> $O/progress.log
done
echo "rc=done" >> $O/progress.log
