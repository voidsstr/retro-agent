#!/bin/bash
# ICD candidate 0.1.103-ubcolor1 on .124, cfg 5, no reboot (run after the after_h8.sh chain, in
# the clean boot the TRILIST gate leaves): RETROGL_UBCOLOR (fxubcol.h: a GL_UNSIGNED_BYTE colour
# array goes into the Glide vertex as its own bytes instead of float and back), and with it
# RETROGL_STRIPS=2 (strips of 2+: perf_1220/strips found 4 neutral, one 2-cell +3 %) alone and
# combined. Interleaved in Quake III and RtCW 1024x768x16 (RtCW bilinear + compressed + nextdemo
# quit, as perf_1219/cull), RtCW at 640x480, both at 32 bpp. The last cell is both on, so the
# C:\retrogl.log it leaves holds the "ubcolor totals:" and "strip totals:" lines. Then the frozen-frame
# pictures: Quake III demo four at frame 300 (trishot.py, no HUD) off and on at 16 and 32 bpp - the
# copy writes the bytes the round trip wrote, so each pair must be the same frame (framecmp.py). The DLL
# also carries RETROGL_STRIPS (off unless a cell says). Afterwards 0.1.100 goes back as the system ICD and as
# the games' own retrogl.dll.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor
DT=$PWD/$E/opengl32_retail_v0.1.103ubcolor1.dll
DTM=b8beea1c
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
TS=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
[ "$(md5sum < "$DT" | cut -c1-8)" = $DTM ] || { echo "!!! $DT is not $DTM"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 90 "RETROGL_UBCOLOR A-B (run_ubcolor.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
V56K_CLEANROOM_ICD=$DT python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_ubcolor.json --outdir $E/round_ubcolor \
  > $E/round_ubcolor.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_ubcolor.log
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw/fetch_file.py 'C:\retrogl.log' $E/retrogl_c_ub_log.log || echo "!!! fetch log"
grep -a -E "ubcolor|strips:|strip totals" $E/retrogl_c_ub_log.log | head -8
for v in "q3_off32 --depth 32" "q3_ub32 --depth 32 --env RETROGL_UBCOLOR=1" \
         "q3_s2_32 --depth 32 --env RETROGL_STRIPS=2" \
         "q3_off16 --depth 16" "q3_ub16 --depth 16 --env RETROGL_UBCOLOR=1"; do
  set -- $v
  V56K_CLEANROOM_ICD=$DT TRISHOT_DIR=$PWD/$E/shots python3 $TS "$@" --title quake3 --lane retrogl --at 300 \
    > $E/trishot_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$1.log | head -3
done
# a frozen demo still flips, so a row that differs between a label's own two captures is a flip race:
# compare only the rows both labels' captures agree on (framecmp.py); "0 pixel(s) differ" = the same frame
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/framecmp.py $E/shots \
  q3_off32 q3_ub32  q3_off32 q3_s2_32  q3_off16 q3_ub16 | tee $E/framecmp.txt || echo "!!! framecmp rc=$?"
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
