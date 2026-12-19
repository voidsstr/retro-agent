#!/bin/bash
# ICD 0.1.100 (RETROGL_TEXREVAL, fork retro3dfx-texgen c4bbd9e, test build 49bc99d3) on .124,
# clean-room lane, cfg 5 (4 chips, no AA), 32-bit, vsync off. Every arm states RETROGL_TEXREVAL
# (v56k_bench.py's ICD_ENV_PINS does not carry the new switch).
#   round A - this DLL as the system ICD, one clean boot: DOOM 3 640x480 bump A-B-A-B (0 = 0.1.99's
#             validations, 1 = the skip), 1024x768 A-B; Quake III 1024x768x32 compressed A-B-A-B;
#             Quake II 1024x768x32 A-B-A-B;
#   shots   - Quake III / Quake II 1024x768x32 with the switch 0 and 1 (v56k_shots.py, same boot);
#   d3      - DOOM 3 frames 300/900/1500 with the switch 0 and 1 (d3shots_100.py), each keeping
#             C:\retrogl.log - its `texreval totals:` line counts the validations run and not run;
#   round B - 0.1.99 (b28e5e02) in the same boot: the reference, and it puts 0.1.99 back as the
#             box's system ICD and the games' retrogl.dll.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd100
SP=/tmp/claude-1000/s/853737761776/scratchpad
DT=$PWD/$E/opengl32_retail_v0.1.100t.dll
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = 49bc99d3 ] || { echo "!!! $DT is not 49bc99d3"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$DT V56K_ALLOW_ICD_DOWNGRADE=1 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-shots --cell-timeout 2400 --cells-file $E/cells_100.json --outdir $E/round_100 \
  > $E/round_100.log 2>&1 || echo "!!! round A rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_100.log
for v in 0 1; do
  python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 --games quake3,quake2 \
    --res 1024x768 --depth 32 --no-reboot --outdir $E/shots_q_$v --env RETROGL_TEXREVAL=$v \
    --env RETROGL_TNL_REUSE=0 > $E/shots_q_$v.log 2>&1 || echo "!!! shots $v rc=$?"
  tail -4 $E/shots_q_$v.log
done
for v in 0 1; do
  python3 $E/d3shots_100.py --tag tr$v --icd $DT --expect 49bc99d3,b28e5e02 --keep $SP/box_icd_before_tr$v.dll \
    --cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0 \
    --env RETROGL_TEXREVAL=$v > $E/d3shots_tr$v.log 2>&1 || echo "!!! d3 shots $v rc=$?"
  cat $E/d3shots_tr$v.log
done
V56K_CLEANROOM_ICD=$D99 V56K_ALLOW_ICD_DOWNGRADE=1 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 2400 --cells-file $E/cells_099ref.json --outdir $E/round_099ref \
  > $E/round_099ref.log 2>&1 || echo "!!! round B rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_099ref.log
echo "done $(date +%H:%M:%S)"
