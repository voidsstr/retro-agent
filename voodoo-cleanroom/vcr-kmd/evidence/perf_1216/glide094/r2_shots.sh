#!/bin/bash
# Round 2's pictures (impl-glide094.md section 6), in the round's own boot: cfg 5, --no-reboot.
# Run only after r2_osd passed. Engine screenshots only; SCREENSHOT 0 (GDI) is never evidence here.
# ICD 0.1.94 (679f8c11), the box's system ICD since 2026-12-16 22:40; the round put it game-local too.
set -u
R=$(git rev-parse --show-toplevel); cd "$R"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094
# the bench stages exactly this ICD build (it never borrows another checkout's out/)
export V56K_CLEANROOM_ICD=$R/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll
ML='RETRO_GLIDE_MAPLOG=C:\RETRO_AGENT\cr\maplog.txt'
SHOTS="python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 --res 1024x768 --stack retrogl --no-reboot"
gone() { python3 $E/wait_gone.py "$1" || exit 1; }
for m in fps full; do
  $SHOTS --games quake2 --depth 16 --env FX_GLIDE_OSD=$m --env "$ML" --outdir $E/r2_osd/shots_q2_$m || exit 1
  gone quake2.exe
done
$SHOTS --games quake3 --depth 32 --env FX_GLIDE_OSD=full --env "$ML" --outdir $E/r2_osd/shots_q3_full || exit 1
gone quake3.exe
$SHOTS --games quake2 --depth 16 --env FX_GLIDE_OSD=full --env FX_GLIDE_OSD_POS=br --env "$ML" \
  --outdir $E/r2_osd/shots_q2_full_br || exit 1
gone quake2.exe
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
ICD=../../perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll
( cd $D && python3 d3shots_093.py --tag osd094_off --icd $ICD ) || exit 1
gone DOOM3.exe
( cd $D && python3 d3shots_093.py --tag osd094_full --icd $ICD --env FX_GLIDE_OSD=full --env "$ML" ) || exit 1
gone DOOM3.exe
mkdir -p $E/r2_osd/shots_d3
mv $D/shots/osd094_* $E/r2_osd/shots_d3/
echo "r2 shots done"
