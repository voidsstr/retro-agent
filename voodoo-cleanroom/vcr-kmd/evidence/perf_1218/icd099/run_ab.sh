#!/bin/bash
# ICD 0.1.99 (DOOM 3 gets RETROGL_CUBEMAP=face by default) against 0.1.98 (skip by default), one boot,
# the bench's defaults (RETROGL_CUBEMAP unset in both arms). 0.1.98 first, 0.1.99 last so it stays.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099
D98=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1217/icd098/opengl32_retail_v0.1.98.dll
D99=$PWD/$E/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$D98" | cut -c1-8)" = c5816ebb ] || exit 1
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || exit 1
echo "start $(date +%H:%M:%S)"
for arm in 098 099; do
  D=$D98; [ $arm = 099 ] && D=$D99
  V56K_CLEANROOM_ICD=$D V56K_ALLOW_ICD_DOWNGRADE=1 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
    --no-reboot --no-shots --cell-timeout 2400 --cells-file $E/cells_$arm.json --outdir $E/round_$arm \
    > $E/round_$arm.log 2>&1 || echo "!!! $arm rc=$?"
  grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_$arm.log
done
echo "done $(date +%H:%M:%S)"
