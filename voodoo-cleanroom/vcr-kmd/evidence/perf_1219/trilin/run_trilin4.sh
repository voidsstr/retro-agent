#!/bin/bash
# Fourth trilinear round (2026-12-20): ICD candidate 0.1.101-cull3 (36a5455b), whose
# RETROGL_TRILINEAR=dither also turns on GR_ALLOW_MIPMAP_DITHER - the -cull2 candidate did not,
# so its dither was drawn as nearest mip (README). Pictures first (Quake III demo four frozen after
# 300 timedemo frames, unset against dither, 32 and 16 bpp; RtCW's first frame, both, 16 bpp),
# into shots4/; then speed, A-B-A-B (cells_trilin4.json). Then 0.1.99 goes back everywhere.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin
DT=$PWD/$E/opengl32_retail_v0.1.101cull3.dll
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = 36a5455b ] || { echo "!!! $DT is not 36a5455b"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 30 "trilinear pictures, cull3 (trishot.py)" || exit 1
for v in "q3_near32 --title quake3 --depth 32 --at 300" \
         "q3_dith32 --title quake3 --depth 32 --at 300 --env RETROGL_TRILINEAR=dither" \
         "q3_near16 --title quake3 --depth 16 --at 300" \
         "q3_dith16 --title quake3 --depth 16 --at 300 --env RETROGL_TRILINEAR=dither" \
         "r_near16 --title rtcw --depth 16" \
         "r_dith16 --title rtcw --depth 16 --env RETROGL_TRILINEAR=dither"; do
  set -- $v
  V56K_CLEANROOM_ICD=$DT TRISHOT_DIR=shots4 python3 $E/trishot.py "$@" --lane retrogl \
    > $E/trishot4_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot4_$1.log | head -3
done
python3 scripts/fleet/deployhold.py release 192.168.1.124
V56K_CLEANROOM_ICD=$DT python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_trilin4.json --outdir $E/round_trilin4 \
  > $E/round_trilin4.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_trilin4.log
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
