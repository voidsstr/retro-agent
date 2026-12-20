#!/bin/bash
# ICD candidate RETROGL_LIGHTSPLIT revision 4 (B1; revision 3's cuts, the edge set's range sized to the
# draw - revision 3's profile put 1,235 of the light split's 7,014 samples on the set's probes) on .124: clean-room
# lane, cfg 5 (4 chips, no AA), 32-bit, vsync off; every DOOM 3 arm states RETROGL_LIGHTSPLIT.
#   round  - this DLL as the system ICD, one clean boot: DOOM 3 640x480 A-B-A-B, 1024x768 A-B, then
#            640x480 off/on under the ICD's sampling profiler (RETROGL_PROF, fxprof.c); Quake III and
#            Quake II 1024x768x32 one cell each (the switch cannot reach them; revision 3's gate read
#            them with the same cells);
#   prof   - both profiles fetched and resolved against this DLL's and Glide 094 C's symbols;
#   d3     - DOOM 3 demo1 frames 300 ... 2100 with the switch 1 (d3shots_ls.py): the pictures, and
#            C:\retrogl.log's `lightsplit totals:` line;
#   restore - 0.1.99 back as the system ICD and as every game-local retrogl.dll (--local).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit
SP=/tmp/claude-1000/s/853737761776/scratchpad
DT=$PWD/$E/opengl32_retail_v0.1.100ls4.dll
DTM=${DTM:?set DTM to the DLL md5 prefix}
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
G=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = $DTM ] || { echo "!!! $DT is not $DTM"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$DT V56K_ALLOW_ICD_DOWNGRADE=1 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-shots --cell-timeout 2400 --cells-file $E/cells_ls4.json --outdir $E/round_ls4 \
  > $E/round_ls4.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_ls4.log
for t in off on; do
  python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_ls4_$t.txt" \
    --out $E/prof_ls4_$t.txt --dll retroicd.dll=$DT --dll glide3x.dll=$G --top 80 > $E/prof_ls4_$t.report.txt 2>&1 \
    || echo "!!! icdprof $t rc=$?"
  head -45 $E/prof_ls4_$t.report.txt
done
python3 $E/d3shots_ls.py --tag ls4_1 --icd $DT --expect $DTM,b28e5e02 --keep $SP/box_icd_before_ls4_1.dll \
  --waits 300,300,300,300,300,300,300 \
  --cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0 \
  --env RETROGL_LIGHTSPLIT=1 > $E/d3shots_ls4_1.log 2>&1 || echo "!!! d3 shots rc=$?"
cat $E/d3shots_ls4_1.log
python3 $E/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
