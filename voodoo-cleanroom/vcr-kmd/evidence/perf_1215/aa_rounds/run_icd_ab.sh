#!/bin/bash
# ICD 0.1.89 vs 0.1.91 in ONE clean boot (the 0.1.91 check's), Quake III only: are the AA rounds (0.1.89)
# comparable with the clean no-AA reference (0.1.90/0.1.91)? 0.1.89 staged with the downgrade guard's override.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/aa_rounds
V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cells-file $E/cells_icd_ab.json --outdir $E/icd_ab_089 > $E/icd_ab_089.log 2>&1
V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cells-file $E/cells_icd_ab.json --outdir $E/icd_ab_091 > $E/icd_ab_091.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]" $E/icd_ab_089.log $E/icd_ab_091.log
