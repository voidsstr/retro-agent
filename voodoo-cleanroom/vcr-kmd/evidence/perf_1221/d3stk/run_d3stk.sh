#!/bin/bash
# DOOM 3's unattributed kernel time (research v5-doom3 P2, 2026-12-21): stack-profile one
# timedemo on ICD 0.1.104 (c8a1f86d, which carries RETROGL_PROF_STACK) as the system ICD,
# h5 Glide 094i (877684c2) beside DOOM3.exe, 640x480x32. One clean cfg 5 boot, a warm-up,
# the profiled run, an unprofiled run (the profiler's cost), then the box put back as found.
# RETROGL_PROF_FRAME=1000: DOOM 3's frames run near 80 ms, so the profiler's default 100 ms
# rule would drop its slowest frames - the ones that matter. The .stk keeps every frame and
# the reader picks them (--frames steady:400).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/d3stk
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
D104=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
[ "$(md5sum < "$D104" | cut -c1-8)" = c8a1f86d ] || { echo "!!! $D104 is not c8a1f86d"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 877684c2 ] || { echo "!!! $GC is not 877684c2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 90 "DOOM 3 stack profile (perf_1221/d3stk/run_d3stk.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
export V56K_CLEANROOM_ICD=$D104 V56K_CLEANROOM_GLIDE=$GC
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $S/cells_d3stk.json --outdir $S/round \
  > $S/round.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|-> " $S/round.log
python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_d3_stk.txt" \
  --out $S/prof_d3_stk.txt --dll retroicd.dll=$D104 --dll glide3x.dll=$GC --top 60 \
  > $S/prof_d3_stk.flat.txt 2>&1 || echo "!!! icdprof rc=$?"
python3 - "$S/prof_d3_stk.txt.stk" <<'PY' || echo "!!! .stk fetch failed"
import asyncio, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
data = asyncio.run(Box("192.168.1.124").download(r"C:\RETRO_AGENT\cr\prof_d3_stk.txt.stk"))
open(sys.argv[1], "wb").write(data or b"")
print("stk", len(data or b""), "bytes")
PY
head -2 $S/prof_d3_stk.txt; grep "^# stk" $S/prof_d3_stk.txt
python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
python3 $LG | tee $S/local_glides_after.txt
python3 $TG/box_state.py | tee $S/box_state_after.txt
echo "d3stk done $(date +%H:%M:%S)"
