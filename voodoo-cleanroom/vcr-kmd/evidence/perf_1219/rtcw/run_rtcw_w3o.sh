#!/bin/bash
# Wicked3D (gl/openglv5.dll) over OUR h5 Glide STATS build (6f7937a6) staged beside WolfMP.exe:
# the new rtcw:openglv5ours lane. Purpose: COUNT how Wicked3D submits the demo (triangles by entry
# point, packets, vertex bytes, culls, FIFO waits) against the same counters under our ICD
# (gs_rtcw16q/32q.jsonl, run_rtcw_dq.sh), after Wicked3D over our system32 Glide ran 118.0 fps
# where our ICD runs 101 (run_rtcw_w3d.sh). Same clean cfg 5 boot. Demo only (nextdemo quit).
# w3o_bic / w3o_bic_b: Wicked3D's speed over the stats build with no stats file (is it the same
# 118?); w3o_gs16/32: the counts; w3o_gstri: the count under its default trilinear pin (does it
# add passes?); ours_bic: our ICD in the same session.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
GS=$PWD/$E/glide3x_h5_094stats.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
[ "$(md5sum < "$GS" | cut -c1-8)" = 6f7937a6 ] || { echo "!!! $GS is not 6f7937a6"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$D99 V56K_CLEANROOM_GLIDE=$GS python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_rtcw_w3o.json --outdir $E/round_rtcw_w3o \
  > $E/round_rtcw_w3o.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_rtcw_w3o.log
for n in gs_w3o16q gs_w3o32q gs_w3otri; do
  python3 $E/fetch_file.py 'C:\RETRO_AGENT\cr\'$n'_1219.jsonl' $E/$n.jsonl
done
for f in $(find $E/round_rtcw_w3o -name 'rtcw*.log' | sort); do
  printf '%s: %s | %s | %s | %s\n' "${f#$E/}" "$(grep -a -o 'texturemode: [A-Z_]*' "$f" | tail -1)" \
    "$(grep -a -o -i 'compressed textures: [a-z]*' "$f" | tail -1)" "$(grep -a -o '[0-9]* frames, [0-9.]* seconds: [0-9.]* fps' "$f" | tail -1)" \
    "$(grep -a -m1 -o 'GL_VENDOR: .*' "$f" | cut -c1-40)"
done
echo "done $(date +%H:%M:%S)"
