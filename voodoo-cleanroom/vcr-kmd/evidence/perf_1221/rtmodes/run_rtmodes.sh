#!/bin/bash
# RtCW 1024x768x16 (rtcw:allours: ICD 0.1.104 c8a1f86d, h5 Glide 094i 877684c2) runs at two speeds.
# On this stack, after the warm-up, 17 of 20 runs this week read 102-106 fps and 3 read 98.6-100.0,
# side by side in one boot (perf_1221/swappend: 105.9 105.9 105.6 105.6 105.6 next to 100.0 98.6 98.7;
# swappend2: twelve runs at 103.2-105.8). A whole run ~6 % slower, on and off, is either a cost we can
# remove or noise every A/B pays for. This takes 14 runs after one clean cfg 5 boot, EACH with its own
# flat + stack profile (RETROGL_PROF_STACK, ~2.6 % overhead per perf_1221/rtstk), so a slow run can be
# compared with a fast one: which functions grow, whether the GL thread blocks more (the profile's
# idle count), and whether every frame is slower or a few are very slow (the .stk frame records).
# The box is put back as found (restore_icd.py --local, also from the EXIT trap).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/rtmodes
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
python3 scripts/fleet/deployhold.py hold 192.168.1.124 75 "RtCW two-speed profiles (perf_1221/rtmodes/run_rtmodes.sh)" || exit 1
trap 'python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"; python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
# a profile left on the box by an earlier run must not pass for this one's (perf_1221/tsestk)
python3 - <<'CLR' || { echo "!!! could not clear the old profile files - not run"; exit 1; }
import asyncio, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
async def main():
    b = Box("192.168.1.124")
    for i in range(1, 15):
        for f in (rf"C:\RETRO_AGENT\cr\prof_rtm_{i:02d}.txt", rf"C:\RETRO_AGENT\cr\prof_rtm_{i:02d}.txt.stk"):
            await b.cmd("DELETE " + f)
    st, out = await b.cmd(r"DIRLIST C:\RETRO_AGENT\cr")
    if "prof_rtm_" in out.lower():
        sys.exit("a prof_rtm_ file is still on the box")
    print("cleared: no prof_rtm_ file in C:\\RETRO_AGENT\\cr")
asyncio.run(main())
CLR
export V56K_CLEANROOM_ICD=$D104 V56K_CLEANROOM_GLIDE=$GC
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 1200 --cells-file $S/cells_rtmodes.json --outdir $S/round \
  > $S/round.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|-> " $S/round.log
for i in $(seq -w 1 14); do
  python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_rtm_$i.txt" \
    --out $S/prof_rtm_$i.txt --dll retroicd.dll=$D104 --dll glide3x.dll=$GC --top 40 \
    > $S/prof_rtm_$i.flat.txt 2>&1 || echo "!!! icdprof $i rc=$?"
  python3 - "$S/prof_rtm_$i.txt.stk" "$i" <<'PY' || echo "!!! .stk $i fetch failed"
import asyncio, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
data = asyncio.run(Box("192.168.1.124").download(rf"C:\RETRO_AGENT\cr\prof_rtm_{sys.argv[2]}.txt.stk"))
open(sys.argv[1], "wb").write(data or b"")
print("stk", sys.argv[2], len(data or b""), "bytes")
PY
  grep -q "^# mod" $S/prof_rtm_$i.txt || echo "!!! prof_rtm_$i.txt has no '# mod' lines: not 0.1.104's"
done
python3 - <<'CLR2' || echo "!!! could not delete the profile files from the box"
import asyncio, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
async def main():
    b = Box("192.168.1.124")
    for i in range(1, 15):
        for f in (rf"C:\RETRO_AGENT\cr\prof_rtm_{i:02d}.txt", rf"C:\RETRO_AGENT\cr\prof_rtm_{i:02d}.txt.stk"):
            await b.cmd("DELETE " + f)
    print("profile files deleted from the box")
asyncio.run(main())
CLR2
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
python3 $LG | tee $S/local_glides_after.txt
python3 $TG/box_state.py | tee $S/box_state_after.txt
for i in $(seq -w 1 14); do [ -s $S/prof_rtm_$i.txt.stk ] && xz -T0 -f $S/prof_rtm_$i.txt.stk; done
echo "rtmodes done $(date +%H:%M:%S)"
