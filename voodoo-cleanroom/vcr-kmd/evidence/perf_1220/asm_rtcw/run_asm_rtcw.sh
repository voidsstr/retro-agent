#!/bin/bash
# The asm h5 Glide (094g x86: 3dfx's triangle setup in assembly, 3DNow! on .124's Athlon XP) in
# RtCW, where the C build's _internal_trisetup is 16.9 % of the frame (perf_1219/cull). Clean-room
# lane, 2026-12-20. One clean cfg 5 boot (v56k_aa_round.py --cfg 5): RtCW 1024x768x16 (bilinear +
# compressed + nextdemo quit, as perf_1219/cull) C / asm x3, 640x480 and 32 bpp once each, one
# frame-gated profile an arm (RETROGL_PROF_FRAME=30), then Quake III 1024x768x16 C / asm x2.
#   C   = the rtcw:retrogl / quake3:retrogl lanes: system32\glide3x.dll, 094g C d2c099dc
#   asm = the :allours lanes: glide3x_h5_094g_x86_dfc09847.dll staged beside the game by
#         v56k_bench (md5 read back) and removed when the cell list finishes
# Both run the deployed ICD 0.1.100 aa5b20e2 (staging it is a no-op).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/asm_rtcw
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
GX=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_x86_dfc09847.dll
[ "$(md5sum < "$ICD" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $ICD is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = d2c099dc ] || { echo "!!! $GC is not d2c099dc"; exit 1; }
[ "$(md5sum < "$GX" | cut -c1-8)" = dfc09847 ] || { echo "!!! $GX is not dfc09847"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 90 "asm Glide in RtCW (run_asm_rtcw.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GX python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-shots --cell-timeout 900 --stop-on-cell-failure --cells-file $E/cells_asm_rtcw.json \
  --outdir $E/round_asm_rtcw > $E/round_asm_rtcw.log 2>&1; rc=$?
[ $rc = 0 ] || echo "!!! round rc=$rc"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|Found|glide" $E/round_asm_rtcw.log | head -60
for t in C asm; do
  g=$GC; [ $t = asm ] && g=$GX
  python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_c16_$t.txt" \
    --out $E/prof_c16_$t.txt --dll retroicd.dll=$ICD --dll glide3x.dll=$g --top 80 > $E/prof_c16_$t.report.txt 2>&1 \
    || echo "!!! icdprof $t rc=$?"
  head -3 $E/prof_c16_$t.txt; sed -n 1,30p $E/prof_c16_$t.report.txt
done
echo "done $(date +%H:%M:%S)"
exit $rc
