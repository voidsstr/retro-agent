#!/bin/bash
# ICD candidate 0.1.101-cull1 on .124, cfg 5, in the clean boot that carried perf_1219/rtcw:
# RETROGL_CULL (fxcull.h: drop a back face in the ICD when Glide would and the sign is beyond doubt)
# A-B-A-B in Quake III and RtCW 1024x768x16 (bilinear + compressed + nextdemo quit), RtCW at 640x480
# and at 32 bpp, then two frame-gated profiles (RETROGL_PROF_FRAME=30: a frame's samples count only if
# it took <= 30 ms, so loading screens drop out). The last cell is the cull-on profile, so the
# C:\retrogl.log the bench leaves holds its "cull totals:" line. Afterwards 0.1.99 goes back as the
# system ICD and as the games' own retrogl.dll.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/cull
DT=$PWD/$E/opengl32_retail_v0.1.101cull1.dll
DTM=2feaecd3
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
G=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = $DTM ] || { echo "!!! $DT is not $DTM"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$DT python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_cull.json --outdir $E/round_cull \
  > $E/round_cull.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_cull.log
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw/fetch_file.py 'C:\retrogl.log' $E/retrogl_c_profc.log || echo "!!! fetch log"
grep -a -E "cull|fxprof" $E/retrogl_c_profc.log | head -8
for t in c16_ref c16_cull; do
  python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_$t.txt" \
    --out $E/prof_$t.txt --dll retroicd.dll=$DT --dll glide3x.dll=$G --top 80 > $E/prof_$t.report.txt 2>&1 \
    || echo "!!! icdprof $t rc=$?"
  head -3 $E/prof_$t.txt; head -45 $E/prof_$t.report.txt
done
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
