#!/bin/bash
# ICD candidate RETROGL_LIGHTSPLIT revision 2 (B1; exact coverage) on .124, the gate run_lsplit.sh ran
# for revision 1: clean-room lane, cfg 5 (4 chips, no AA), 32-bit, vsync off; every DOOM 3 arm states
# RETROGL_LIGHTSPLIT (0 = 0.1.99's vertex mode, 1 = the cut).
#   round A - this DLL as the system ICD, one clean boot: DOOM 3 640x480 A-B-A-B, 1024x768 A-B;
#             Quake III / Quake II 1024x768x32 one cell each (the switch cannot reach them);
#   d3      - DOOM 3 demo1 frames 300, 600 ... 2100 with the switch 0 and 1 (d3shots_ls.py), each
#             keeping C:\retrogl.log - its `lightsplit totals:` line counts what was cut;
#   round B - 0.1.99 (b28e5e02) as the games' retrogl.dll in the same boot: Quake III / Quake II
#             against round A;
#   restore - 0.1.99 back as the system ICD (round B stages only the game-local copies, so without
#             this the candidate stays the box's system ICD - it did after revision 1's gate).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit
SP=/tmp/claude-1000/s/853737761776/scratchpad
DT=$PWD/$E/opengl32_retail_v0.1.100ls2.dll
DTM=725ed4b5
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = $DTM ] || { echo "!!! $DT is not $DTM"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$DT V56K_ALLOW_ICD_DOWNGRADE=1 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-shots --cell-timeout 2400 --cells-file $E/cells_ls.json --outdir $E/round_ls2 \
  > $E/round_ls2.log 2>&1 || echo "!!! round A rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_ls2.log
for v in 0 1; do
  python3 $E/d3shots_ls.py --tag ls2_$v --icd $DT --expect $DTM,b28e5e02 --keep $SP/box_icd_before_ls2_$v.dll \
    --waits 300,300,300,300,300,300,300 \
    --cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0 \
    --env RETROGL_LIGHTSPLIT=$v > $E/d3shots_ls2_$v.log 2>&1 || echo "!!! d3 shots $v rc=$?"
  cat $E/d3shots_ls2_$v.log
done
V56K_CLEANROOM_ICD=$D99 V56K_ALLOW_ICD_DOWNGRADE=1 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 2400 --cells-file $E/cells_099ref.json --outdir $E/round_099ref2 \
  > $E/round_099ref2.log 2>&1 || echo "!!! round B rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_099ref2.log
python3 $E/restore_icd.py --icd $D99 --want b28e5e02 || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
