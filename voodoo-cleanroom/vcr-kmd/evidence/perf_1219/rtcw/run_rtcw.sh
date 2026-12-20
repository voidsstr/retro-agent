#!/bin/bash
# H10a / R3: RtCW on our stack at cfg 5 (4 chips, no AA), ICD 0.1.99 over Glide 094 C, vcr-kmd, one
# clean boot. The research queue's "-27 % at 1024x768x32" compares our 32-bit render with Wicked3D's
# 91.9, and Wicked3D renders 16-bit colour at every requested depth (perf_1205/reports/oglglide.md);
# its September rows very probably also stored compressed textures (RtCW's own default). So:
#   16-bit 1024x768 / 800x600 / 640x480 against Wicked3D's 117.9 / 113.3 / 128.4 (AmigaMerlin Glide,
#   2026-09-16..24), compressed against uncompressed at both depths, 32-bit with 16-bit textures, a
#   repeat of the 1024x768x16 cell for drift, then both depths under the ICD's sampling profiler.
# Wicked3D over OUR Glide is deliberately not here: it has never run on this stack and could wedge
# the box; it is a separate, last round.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
G=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$D99 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-shots --cell-timeout 1200 --cells-file $E/cells_rtcw.json --outdir $E/round_rtcw \
  > $E/round_rtcw.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-" $E/round_rtcw.log
for t in 16 32; do
  python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_rtcw$t.txt" \
    --out $E/prof_rtcw$t.txt --dll retroicd.dll=$D99 --dll glide3x.dll=$G --top 80 > $E/prof_rtcw$t.report.txt 2>&1 \
    || echo "!!! icdprof $t rc=$?"
  head -40 $E/prof_rtcw$t.report.txt
done
for f in $(find $E/round_rtcw -name 'rtcw*.log' | sort); do
  printf '%s: %s | %s | %s\n' "${f#$E/}" "$(grep -a -o 'texture bits: [0-9]*' "$f" | tail -1)" \
    "$(grep -a -o -i 'compressed textures: [a-z]*' "$f" | tail -1)" "$(grep -a -o 'GL_VENDOR: .*' "$f" | tail -1)"
done
echo "done $(date +%H:%M:%S)"
