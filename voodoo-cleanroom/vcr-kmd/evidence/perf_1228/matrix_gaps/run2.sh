#!/bin/bash
# Follow-up to run.sh: the cfg 5 (no AA) TSE cells that the first cfg 5 round could not set -
# 1600x1200x16 asked for the launcher's persisted 100 Hz (DISP_CHANGE_BADMODE, recovery mode,
# refused as wrong-mode). Now with --cvar gap_iRefreshRate=0 (v56k_bench 2026-12-28), on a clean
# boot, plus a 1024x768x32 pair (persisted rate vs 0) to show the rate does not move the fps
# with vsync off, and 1280x1024x16 at rate 0 as the cfg 6-8 rounds ran it.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1228/matrix_gaps
export V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
if ! python3 scripts/fleet/boxbusy.py 192.168.1.124; then echo "STOPPING: .124 is not idle"; exit 20; fi
python3 scripts/fleet/deployhold.py hold 192.168.1.124 90 "matrix_gaps TSE cfg 5 follow-up" >/dev/null 2>&1 || true
echo "=== $(date +%T) cfg 5 TSE follow-up"
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --cells-file $E/cells_tse_cfg5.json \
    --no-shots --outdir $E/cfg5_tse_hz0 > $E/cfg5_tse_hz0.log 2>&1
rc=$?
echo "=== $(date +%T) exit $rc"; tail -12 $E/cfg5_tse_hz0.log
exit $rc
