#!/bin/bash
# ICD candidate RETROGL_LIGHTSPLIT (B1; fork retro3dfx-gl branch retro3dfx-0100-lightsplit, test
# build 684ac267, tagged 0.1.100-lsplit1) on .124, clean-room lane, cfg 5 (4 chips, no AA), 32-bit,
# vsync off. Every DOOM 3 arm states RETROGL_LIGHTSPLIT (v56k_bench.py's ICD_ENV_PINS does not
# carry the new switch; 0 = 0.1.99's vertex mode, 1 = the cut).
#   round A - this DLL as the system ICD, one clean boot: DOOM 3 640x480 bump A-B-A-B, 1024x768
#             A-B; Quake III / Quake II 1024x768x32 one cell each (the switch cannot reach them);
#   d3      - DOOM 3 demo1 frames 300, 600 ... 2100 with the switch 0 and 1 (d3shots_ls.py), each
#             keeping C:\retrogl.log - its `lightsplit totals:` line counts what was cut;
#   round B - 0.1.99 (b28e5e02) in the same boot: Quake III / Quake II against round A. It puts
#             0.1.99 back as the games' retrogl.dll ONLY: the bench stages no system ICD for those
#             two, so this run left the candidate as the system ICD and it was put back by hand
#             (UPLOAD, read back b28e5e02). run_lsplit2.sh ends with restore_icd.py for that.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit
SP=/tmp/claude-1000/s/853737761776/scratchpad
DT=$PWD/$E/opengl32_retail_v0.1.100ls1.dll
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = 684ac267 ] || { echo "!!! $DT is not 684ac267"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$DT V56K_ALLOW_ICD_DOWNGRADE=1 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-shots --cell-timeout 2400 --cells-file $E/cells_ls.json --outdir $E/round_ls \
  > $E/round_ls.log 2>&1 || echo "!!! round A rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_ls.log
for v in 0 1; do
  python3 $E/d3shots_ls.py --tag ls$v --icd $DT --expect 684ac267,b28e5e02 --keep $SP/box_icd_before_ls$v.dll \
    --waits 300,300,300,300,300,300,300 \
    --cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0 \
    --env RETROGL_LIGHTSPLIT=$v > $E/d3shots_ls$v.log 2>&1 || echo "!!! d3 shots $v rc=$?"
  cat $E/d3shots_ls$v.log
done
V56K_CLEANROOM_ICD=$D99 V56K_ALLOW_ICD_DOWNGRADE=1 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 2400 --cells-file $E/cells_099ref.json --outdir $E/round_099ref \
  > $E/round_099ref.log 2>&1 || echo "!!! round B rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_099ref.log
echo "done $(date +%H:%M:%S)"
