#!/bin/bash
# ICD candidate 0.1.102-strips1 on .124, cfg 5, no reboot (after H8's clean boot): RETROGL_STRIPS
# (fxstrip.h: an indexed GL_TRIANGLES list sent as Glide strips where it chains). A-B-A-B in Quake
# III and RtCW 1024x768x16 (RtCW bilinear + compressed + nextdemo quit, as perf_1219/cull), chain
# lengths 2/4/8, RtCW at 640x480 and at 32 bpp. The last cell is strips-on, so the C:\retrogl.log
# it leaves holds the "strip totals:" line. Then the frozen-frame pictures: Quake III demo four at
# frame 300 (trishot.py, no HUD) strips off and on at 16 and 32 bpp - a strip triangle is a rotation
# of its list triangle, so the frames should match pixel for pixel. Afterwards 0.1.100 goes back as
# the system ICD and as the games' own retrogl.dll.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/strips
DT=$PWD/$E/opengl32_retail_v0.1.102strips1.dll
DTM=98837d9c
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
TS=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
[ "$(md5sum < "$DT" | cut -c1-8)" = $DTM ] || { echo "!!! $DT is not $DTM"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 90 "RETROGL_STRIPS A-B (run_strips.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
V56K_CLEANROOM_ICD=$DT python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_strips.json --outdir $E/round_strips \
  > $E/round_strips.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_strips.log
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw/fetch_file.py 'C:\retrogl.log' $E/retrogl_c_s4_log.log || echo "!!! fetch log"
grep -a -E "strip|cull:" $E/retrogl_c_s4_log.log | head -6
for v in "q3_off32 --depth 32" "q3_s4_32 --depth 32 --env RETROGL_STRIPS=4" \
         "q3_off16 --depth 16" "q3_s4_16 --depth 16 --env RETROGL_STRIPS=4"; do
  set -- $v
  V56K_CLEANROOM_ICD=$DT TRISHOT_DIR=$PWD/$E/shots python3 $TS "$@" --title quake3 --lane retrogl --at 300 \
    > $E/trishot_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$1.log | head -3
done
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
