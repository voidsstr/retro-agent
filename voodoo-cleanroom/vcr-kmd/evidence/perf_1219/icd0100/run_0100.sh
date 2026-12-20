#!/bin/bash
# ICD 0.1.100 (the release: revision 4's RETROGL_LIGHTSPLIT, opt-in - unset is 0.1.99's draw) on .124,
# clean-room lane, cfg 5 (4 chips, no AA), 32-bit, one clean boot. This DLL becomes the system ICD and
# stays: DOOM 3 640x480 with the switch unset, set, unset (the gate's revision-4 cells read 12.0 / 10.6
# with it 0 / 1), 1024x768 unset (9.5 with 0), then Quake III and Quake II 1024x768x32 one cell each
# (0.1.99: the same cells in the revision-4 gate). Then every game-local retrogl.dll is made this DLL
# (restore_icd.py --local), so no title keeps an older copy.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100
D100=$PWD/$E/opengl32_retail_v0.1.100.dll
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$D100 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-shots --cell-timeout 2400 --cells-file $E/cells_0100.json --outdir $E/round_0100 \
  > $E/round_0100.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_0100.log
for f in $(find $E/round_0100 -name 'd3_0100*.log' | sort); do
  printf '%s: %s\n' "${f#$E/}" "$(grep -a -o 'doom3: RETROGL_LIGHTSPLIT=[0-9][^-]*' "$f" | tail -1)"
done
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D100 --want aa5b20e2 --local \
  || echo "!!! local copies rc=$?"
echo "done $(date +%H:%M:%S)"
