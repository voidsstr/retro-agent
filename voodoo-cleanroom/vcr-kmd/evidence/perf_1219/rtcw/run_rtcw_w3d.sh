#!/bin/bash
# Wicked3D (gl/openglv5.dll) over OUR system32 Glide 094 C (d2c099dc) on vcr-kmd, after run_rtcw_ab.sh, same clean cfg 5 boot:
# September's Wicked3D rows ran over AmigaMerlin's Glide AND kernel, so this separates the ICD from the rest.
# Arms: its own default (trilinear pin, uncompressed), its probable September settings (bilinear
# GL_LINEAR_MIPMAP_NEAREST + compressed) at three resolutions, 32-bit, and one of ours as the same-boot reference.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$D99 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_rtcw_w3d.json --outdir $E/round_rtcw_w3d \
  > $E/round_rtcw_w3d.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_rtcw_w3d.log
for f in $(find $E/round_rtcw_w3d -name 'rtcw*.log' | sort); do
  printf '%s: %s | %s | %s\n' "${f#$E/}" "$(grep -a -o 'texturemode: [A-Z_]*' "$f" | tail -1)" \
    "$(grep -a -o -i 'compressed textures: [a-z]*' "$f" | tail -1)" "$(grep -a -o '[0-9]* frames, [0-9.]* seconds: [0-9.]* fps' "$f" | tail -1)"
done
echo "done $(date +%H:%M:%S)"
