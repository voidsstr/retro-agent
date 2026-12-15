#!/bin/bash
# ReinventFX's published Serious Sam benchmark on OUR stack: The First Encounter, Demos\auto-demoMP0001,
# Quality preset, 1024x768x16 (their setting) and x32; 4 chips no AA, ICD 0.1.91 (system ICD), our h5 Glide.
# Runs after the DOOM 3 follow-up releases the box. Context only - a different card (5500 vs 6000) and CPU.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/reinventfx
while pgrep -f "[r]un_doom3v5_followup.sh" >/dev/null; do sleep 10; done
V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 1500 --cells-file $D/cells_tfe_mp1.json --outdir $D/tfe_mp1_cfg5 > $D/tfe_mp1_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/tfe_mp1_cfg5.log
