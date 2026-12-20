#!/bin/bash
# R2 (a): Quake III's 32-bit fill gap - r_texturebits 32 against 16 at 1024x768x32 (A-B-A-B) and
# 1280x1024x32 (A-B) on .124, clean-room lane: ICD 0.1.99 over Glide 094 C, cfg 5 (4 chips, no AA),
# uncompressed textures, one clean boot. Since 593be5df the bench gives a --cvar r_texturebits knob
# to both routes (fleetres.cfg and +set) and refuses a row whose log says another depth
# (wrong-texture-depth); the depth each cell ran with is printed from its log at the end.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/texbits
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$D99 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-shots --cells-file $E/cells_tb.json --outdir $E/round_tb \
  > $E/round_tb.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-texture" $E/round_tb.log
for f in $(find $E/round_tb -name 'quake3*.log' | sort); do
  printf '%s: %s\n' "${f#$E/}" "$(grep -a -o 'texture bits: [0-9]*' "$f" | tail -1)"
done
echo "done $(date +%H:%M:%S)"
