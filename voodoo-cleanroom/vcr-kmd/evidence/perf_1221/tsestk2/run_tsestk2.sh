#!/bin/bash
# Serious Sam TSE 1024x768x32 Speed (serioussam2:opengl-speed+ours: ICD 0.1.104 c8a1f86d as the system
# ICD, h5 Glide 094i 877684c2 beside SeriousSam.exe) - the row with the widest gap to the published
# numbers (49-52 here against DGv 104 on a faster CPU). perf_1220/tse_prof was a FLAT profile and not
# frame-gated (0.1.100 ignored RETROGL_PROF_FRAME): game 41 %, our ICD 20.6 %, our Glide 18.2 %, and
# our Glide's biggest entry WAITING for the board (__grSstStatus 5.0 %, MakeRoom 1.2 %,
# BufferNumPending 0.6 %). This takes the same row with every sample's call stack
# (RETROGL_PROF_STACK) and the 0.1.101+ frame gate (RETROGL_PROF_FRAME=60: keep a frame's samples
# only when it took at most 60 ms; TSE runs ~20 ms a frame, its loading screens far longer), to name
# who calls grSstStatus and where the ICD's fifth goes. One clean cfg 5 boot, a warm-up, the profiled
# run, an unprofiled run (the profiler's cost), then the box put back as found.
# tsestk2 (2026-12-22) repeats ../tsestk, which profiled ICD 0.1.100 by mistake: TSE's bench lane
# stages no ICD, so the box's own aa5b20e2 ran - not frame-gated, and with no `# mod` lines, so its
# stack records cannot be placed (Glide moved between loads). This one installs 0.1.104 as the
# system ICD first (restore_icd.py, read back) and puts 0.1.100 back at the end.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/tsestk2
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
python3 scripts/fleet/deployhold.py hold 192.168.1.124 75 "TSE stack profile on 0.1.104 (perf_1221/tsestk2/run_tsestk2.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
export V56K_CLEANROOM_ICD=$D104 V56K_CLEANROOM_GLIDE=$GC
# ../tsestk fetched a .stk that perf_1220/stkprof had left on the box (same bytes), so this run's
# files are deleted first and checked absent: a file the run does not write is then a visible failure.
python3 - <<'CLR' || { echo "!!! could not clear the old profile files - not run"; exit 1; }
import asyncio, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
async def main():
    b = Box("192.168.1.124")
    for f in (r"C:\RETRO_AGENT\cr\prof_tse2_stk.txt", r"C:\RETRO_AGENT\cr\prof_tse2_stk.txt.stk"):
        st, out = await b.cmd("DELETE " + f)
        print("DELETE", f, "->", st, out.strip()[:60])
    st, out = await b.cmd(r"DIRLIST C:\RETRO_AGENT\cr")
    if "prof_tse2_stk" in out.lower():
        sys.exit("a prof_tse2_stk file is still on the box")
    print("cleared: no prof_tse2_stk file in C:\\RETRO_AGENT\\cr")
asyncio.run(main())
CLR
python3 $RESTORE --icd $D104 --want c8a1f86d || { echo "!!! 0.1.104 could not be installed as the system ICD - not run"; python3 $RESTORE --icd $D100 --want aa5b20e2 --local; exit 1; }
trap 'python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"; python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $S/cells_tsestk2.json --outdir $S/round \
  > $S/round.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|-> " $S/round.log
python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_tse2_stk.txt" \
  --out $S/prof_tse2_stk.txt --dll retroicd.dll=$D104 --dll glide3x.dll=$GC --top 60 \
  > $S/prof_tse2_stk.flat.txt 2>&1 || echo "!!! icdprof rc=$?"
python3 - "$S/prof_tse2_stk.txt.stk" <<'PY' || echo "!!! .stk fetch failed"
import asyncio, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
data = asyncio.run(Box("192.168.1.124").download(r"C:\RETRO_AGENT\cr\prof_tse2_stk.txt.stk"))
open(sys.argv[1], "wb").write(data or b"")
print("stk", len(data or b""), "bytes")
PY
head -2 $S/prof_tse2_stk.txt; grep "^# stk" $S/prof_tse2_stk.txt
# 0.1.101+ writes "# mod" lines; 0.1.100 (the box's own ICD) does not, and Glide 094i loads at 63040000
grep -q "^# mod" $S/prof_tse2_stk.txt || echo "!!! the profile has no '# mod' lines: it is not 0.1.104's"
grep "^# mod" $S/prof_tse2_stk.txt | grep -i -e glide3x -e retroicd
grep "^# mod" $S/prof_tse2_stk.txt | grep -i glide3x | grep -qi "63040000" || echo "!!! Glide 094i is not at 63040000 in this profile"
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
python3 $LG | tee $S/local_glides_after.txt
python3 $TG/box_state.py | tee $S/box_state_after.txt
echo "tsestk2 done $(date +%H:%M:%S)"
