#!/bin/bash
# The h5 Glide's SLI read toggles, ENV-ONCE (clean-room lane, 2026-12-20), A/B on .124.
# The stack profile (../stkprof) put 4.9 % of Serious Sam TSE's demo frame in hwcGetenv: 3dfx's
# hwcSLIReadEnable/Disable ask GETENV("FX_GLIDE_A0_READ_ABORT") on every toggle - four per LFB read
# lock + unlock on a board in SLI - and GETENV is getenv plus two registry opens. Candidate 539da38f
# (fork retro3dfx-094g-envcache, cc72588f + the read-once change; nothing else in the source moved:
# cc72588f rebuilt unchanged reproduces d2c099dc's code and data, relocdiff.py).
#   A = serioussam2:opengl-speed       system32 glide3x = d2c099dc (deployed 0.94g C)
#   B = serioussam2:opengl-speed+ours  the candidate staged beside Bin\SeriousSam.exe (md5 checked)
# Both arms run on the dormant-profiler ICD c5d20c52 (identical to the deployed aa5b20e2 unless
# RETROGL_PROF is set), cfg 5 (4 chips, no AA), 1024x768x32, Speed preset, ONE clean boot:
#   warm-up, A B A B A B, then B profiled (RETROGL_PROF + RETROGL_PROF_STACK=1 + RETROGL_PROF_FRAME=100)
# then the profile and its .stk fetched, aa5b20e2 back, Bin\glide3x.dll proven absent, box_state.py.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1220
S=$P/envonce
TG=$P/trilist/gate
DC=$PWD/$P/stkprof/retroicd_0.1.100-stkprof1_c5d20c52.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GR=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
GB=$PWD/$S/glide3x_h5_094g_envonce_c_539da38f.dll
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
[ "$(md5sum < "$DC" | cut -c1-8)" = c5d20c52 ] || { echo "!!! $DC is not c5d20c52"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GR" | cut -c1-8)" = d2c099dc ] || { echo "!!! $GR is not d2c099dc"; exit 1; }
[ "$(md5sum < "$GB" | cut -c1-8)" = 539da38f ] || { echo "!!! $GB is not 539da38f"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 75 "h5 Glide ENV-ONCE A/B, TSE (run_envonce.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
python3 $RESTORE --icd $DC --want c5d20c52 || { echo "!!! the profiling ICD could not be installed - not run"; exit 1; }
V56K_CLEANROOM_GLIDE=$GB python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $S/cells_envonce.json --outdir $S/round \
  > $S/round.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|-> " $S/round.log
python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_tse_envonce.txt" \
  --out $S/prof_tse_envonce.txt --dll retroicd.dll=$DC --dll glide3x.dll=$GB --top 60 \
  > $S/prof_tse_envonce.flat.txt 2>&1 || echo "!!! icdprof rc=$?"
python3 - "$S/prof_tse_envonce.txt.stk" <<'PY' || echo "!!! .stk fetch failed"
import asyncio, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
data = asyncio.run(Box("192.168.1.124").download(r"C:\RETRO_AGENT\cr\prof_tse_envonce.txt.stk"))
open(sys.argv[1], "wb").write(data or b"")
print("stk", len(data or b""), "bytes")
PY
head -2 $S/prof_tse_envonce.txt; grep "^# stk" $S/prof_tse_envonce.txt
python3 $RESTORE --icd $D100 --want aa5b20e2 || echo "!!! restore rc=$?"
python3 - <<'PY' | tee $S/tse_local_glide_after.txt
import asyncio, json, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
async def main():
    b = Box("192.168.1.124")
    names = {(it.get("name") or "").lower() for it in json.loads(await b.text(r"DIRLIST C:\Games\SeriousSamSecondEncounter\Bin") or "[]")}
    print(r"C:\Games\SeriousSamSecondEncounter\Bin\glide3x.dll:", "PRESENT - delete it" if "glide3x.dll" in names else "absent ok")
asyncio.run(main())
PY
python3 $TG/box_state.py | tee $S/box_state_after.txt
echo "envonce done $(date +%H:%M:%S)"
