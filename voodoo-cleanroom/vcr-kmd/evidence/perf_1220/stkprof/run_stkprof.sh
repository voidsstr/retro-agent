#!/bin/bash
# The stack-profiling ICD on .124 (clean-room lane, 2026-12-20): where Serious Sam TSE's render
# thread really goes, frame by frame, with the call path of every sample.
# Candidate 0.1.100-stkprof1 (c5d20c52, fork retro3dfx-0100-stkprof e257237) = the deployed 0.1.100
# (aa5b20e2) plus the 0.1.101 frame gate and RETROGL_PROF_STACK - nothing else in the source changed.
# Glide d2c099dc (deployed) throughout, cfg 5 (4 chips, no AA), TSE 1024x768x32 at its Speed preset:
#   0. box_state.py: the box as found, or nothing runs
#   1. the candidate in as the system ICD (restore_icd.py, read back), then ONE clean boot (the round)
#   2. a warm-up, the profiled run (RETROGL_PROF + RETROGL_PROF_STACK=1 + RETROGL_PROF_FRAME=100),
#      and an unprofiled run - which must read the deployed ICD's 48.7 (the switch is off there)
#   3. the profile and its .stk fetched (icdprof.py --fetch; Box.download)
#   4. 0.1.100 (aa5b20e2) back as the system ICD, read back; box_state.py again
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1220
S=$P/stkprof
TG=$P/trilist/gate
DC=$PWD/$S/retroicd_0.1.100-stkprof1_c5d20c52.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GR=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
[ "$(md5sum < "$DC" | cut -c1-8)" = c5d20c52 ] || { echo "!!! $DC is not c5d20c52"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GR" | cut -c1-8)" = d2c099dc ] || { echo "!!! $GR is not d2c099dc"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 60 "stack-profiling ICD, TSE (run_stkprof.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
python3 $RESTORE --icd $DC --want c5d20c52 || { echo "!!! the candidate could not be installed - not run"; exit 1; }
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $S/cells_stkprof.json --outdir $S/round \
  > $S/round.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|-> " $S/round.log
python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_tse_stk.txt" \
  --out $S/prof_tse_stk.txt --dll retroicd.dll=$DC --dll glide3x.dll=$GR --top 60 \
  > $S/prof_tse_stk.flat.txt 2>&1 || echo "!!! icdprof rc=$?"
python3 - "$S/prof_tse_stk.txt.stk" <<'PY' || echo "!!! .stk fetch failed"
import asyncio, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
data = asyncio.run(Box("192.168.1.124").download(r"C:\RETRO_AGENT\cr\prof_tse_stk.txt.stk"))
open(sys.argv[1], "wb").write(data or b"")
print("stk", len(data or b""), "bytes")
PY
head -2 $S/prof_tse_stk.txt; grep "^# stk" $S/prof_tse_stk.txt
python3 $RESTORE --icd $D100 --want aa5b20e2 || echo "!!! restore rc=$?"
python3 $TG/box_state.py | tee $S/box_state_after.txt
echo "stkprof done $(date +%H:%M:%S)"
