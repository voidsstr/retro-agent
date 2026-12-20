#!/bin/bash
# Serious Sam TSE at its Speed preset on .124 (clean-room lane, queue H10 b, 2026-12-20): the
# published rows that beat ours here (DGv 104 no AA, 34 at 4x, 1024x768x32) were taken at
# Preferences = Speed, and every row of ours so far at the box's own preset - not like for like.
# Cells: the Speed preset (serioussam2:opengl-speed, sam_iVideoSetup 0 for the run; the bench puts
# the box's PersistentSymbols.ini back byte for byte) against the box's own preset, same boot.
# Our full stack: the system ICD (retroicd.dll 0.1.100) over system32's h5 Glide (094g d2c099dc).
#   bash run_tse.sh 5   - cfg 5 (4 chips, no AA), no reboot: runs in the boot the box is in
#   bash run_tse.sh 7   - cfg 7 (4x AA), its own clean safe-reboot boot (v56k_aa_round.py arms
#                         Diag\SliAA for this round alone and disarms it with cfg 5 in a finally)
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/tse_speed
CFG=${1:?cfg 5 or 7}
case $CFG in 5) NR=--no-reboot ;; 7) NR= ;; *) echo "cfg 5 or 7, not $CFG"; exit 2 ;; esac
echo "start cfg $CFG $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 90 "TSE Speed preset cfg $CFG (run_tse.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg $CFG $NR --no-shots \
  --cell-timeout 900 --cells-file $E/cells_cfg$CFG.json --outdir $E/round_cfg$CFG \
  > $E/round_cfg$CFG.log 2>&1; rc=$?
[ $rc = 0 ] || echo "!!! round rc=$rc"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_cfg$CFG.log
echo "done cfg $CFG $(date +%H:%M:%S)"
exit $rc
