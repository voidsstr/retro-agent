#!/bin/bash
# ICD 0.1.92 force vs default UNDER AA - 2x (cfg 6) then 4x (cfg 7), each its own clean boot with SliAA
# armed for that round only (v56k_aa_round.py); runs after the no-AA round.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/forcefxt1
while pgrep -f "[r]un_force_noaa.sh" >/dev/null; do sleep 15; done
export V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.92.dll
for c in 6:cfg6_2x 7:cfg7_4x; do
  n=${c%%:*}; d=${c#*:}
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg $n --no-shots \
    --cell-timeout 1500 --cells-file $D/cells_force_aa.json --outdir $D/force_$d > $D/force_$d.log 2>&1
done
echo "force aa done"
