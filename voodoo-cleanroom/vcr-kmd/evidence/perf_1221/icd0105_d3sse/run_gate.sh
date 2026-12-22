#!/bin/bash
# ICD 0.1.105 candidate RETROGL_D3PALSSE on .124 (clean-room lane, 2026-12-21). One DLL, one switch:
# the default - DOOM 3's DOT3 lighting palettes built four entries at a time with SSE1 + MMX, where
# CPUID reports SSE and MMX (the Athlon XP 2400+ does) - against RETROGL_D3PALSSE=0, which is 0.1.104's
# integer builders, one entry at a time (fork retro3dfx-gl retro3dfx-0105-d3sse 23cec7e sources +
# 3e1020c build tag, built 68ab24f1). Bit-exact on the host (README.md): the palettes, so the pictures,
# cannot change; only the time spent building them can. Expected: DOOM 3 640x480 +1.0-1.2 %.
#
#  1. round d3sse, cfg 5 WITH a clean safe-reboot boot: DOOM 3 640x480x32 with image_useNormalCompression 1
#     (the paletted normal maps these palettes are built for), a warm-up, then off on on off off on, then
#     the same demo once per arm under the ICD's sampling profiler (d3p_off, d3p_on: RETROGL_PROF,
#     RETROGL_PROF_FRAME=1000 - not counted in the A/B).
#     DOOM 3 is opengl32-linked, so the bench (Doom3Cleanroom -> RTCWCleanroom.stage_icd) stages
#     V56K_CLEANROOM_ICD as the SYSTEM ICD, system32\retroicd.dll, md5 read back after the upload; it
#     stays there until step 4 puts the release back.
#  2. d3sse_cmp.py: fps = frames / seconds from each cell's own "N frames rendered in S seconds" line.
#     round.json rounds the fps to 0.1 (0.8 % at 11.9 fps); the seconds are to 0.1 s (0.06 %).
#  3. the two profiles, fetched and resolved against this DLL's and system32's Glide's symbols
#     (icdprof.py), and d3sse_prof.py: the palette code's samples with and without SSE on the box's own
#     CPU (off: _fxd3_ensure, the integer builders inlined in it; on: _fxd3_ensure + _fxd3s_build_ratio
#     + _fxd3s_build). The dev host is no model of the Athlon XP for this code (README), so this is the
#     number that says what the SSE builders are worth there, whether or not the fps moves.
#  4. the ICD log of the LAST cell, d3p_on (the bench deletes C:\retrogl.log at every cell, so it is the
#     only block left): its d3palsse: line must say the palettes are built with SSE, and its
#     "d3palsse totals:" must count palettes built with SSE - the SSE path ran on the box's own CPU.
#  5. the deployed 0.1.100 back as the system ICD and as every game-local retrogl.dll that exists (also
#     on any early exit, from the EXIT trap), then box_state.py: ICD aa5b20e2 and system32's Glide
#     d2c099dc, as the gate found the box.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105_d3sse
D105=$PWD/$E/opengl32_retail_v0.1.105-d3sse_68ab24f1.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
UG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/gate
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
G094=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
[ "$(md5sum < "$D105" | cut -c1-8)" = 68ab24f1 ] || { echo "!!! $D105 is not 68ab24f1"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$G094" | cut -c1-8)" = d2c099dc ] || { echo "!!! $G094 is not d2c099dc"; exit 1; }
grep -aq "\[voodoo-cleanroom 0.1.105-d3sse\]" "$D105" || { echo "!!! $D105 carries no 0.1.105-d3sse tag"; exit 1; }
for f in $E/cells_d3sse.json $E/d3sse_cmp.py $E/d3sse_prof.py $UG/icdlog.py $TG/box_state.py $RESTORE \
         scripts/benchmarks/icdprof.py; do
  [ -f "$f" ] || { echo "!!! $f is missing"; exit 1; }
done
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py --glide d2c099dc --icd aa5b20e2 > $E/box_state_before.txt 2>&1 \
  || { cat $E/box_state_before.txt; echo "!!! .124 is not as the gate expects - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 150 "ICD 0.1.105 d3sse gate (icd0105_d3sse/run_gate.sh)" || exit 1
restored=0
restore() {   # the release back as the system ICD and beside every game that has a retrogl.dll
  [ "$restored" = 1 ] && return 0
  restored=1
  python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
}
trap 'restore; python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT

python3 $UG/icdlog.py clear || echo "!!! icdlog clear"
V56K_CLEANROOM_ICD=$D105 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $E/cells_d3sse.json --outdir $E/round_d3sse > $E/round_d3sse.log 2>&1 \
  || echo "!!! round d3sse rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_d3sse.log

python3 $E/d3sse_cmp.py $E/round_d3sse > $E/d3sse_cmp.txt 2>&1; rc=$?
cat $E/d3sse_cmp.txt
[ "$rc" = 0 ] || echo "!!! d3sse_cmp rc=$rc"

for t in off on; do
  grep -aq "frames rendered in" $E/round_d3sse/d3p_$t/doom3-*.log 2>/dev/null \
    || echo "!!! d3p_$t did not finish its demo: its profile on the box may be absent or an older run's"
  python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_d3sse_$t.txt" \
    --out $E/prof_d3sse_$t.txt --dll retroicd.dll=$D105 --dll glide3x.dll=$G094 --top 400 \
    > $E/prof_d3sse_$t.report.txt 2>&1 || echo "!!! icdprof $t rc=$?"
  head -12 $E/prof_d3sse_$t.report.txt
done
python3 $E/d3sse_prof.py $E/prof_d3sse_off.report.txt $E/prof_d3sse_on.report.txt > $E/d3sse_prof.txt 2>&1; rc=$?
cat $E/d3sse_prof.txt
[ "$rc" = 0 ] || echo "!!! d3sse_prof rc=$rc"

python3 $UG/icdlog.py fetch $E/icdlog_d3sse.log > /dev/null || echo "!!! icdlog fetch"
grep -a "d3palsse" $E/icdlog_d3sse.log | sed 's/^/last cell: /'
grep -aq "d3palsse: RETROGL_D3PALSSE=1 (fxd3psse.h) - each palette's entries four at a time with SSE" \
  $E/icdlog_d3sse.log || echo "!!! the last cell's ICD did not build its palettes with SSE"
grep -aqE "d3palsse totals: RETROGL_D3PALSSE=1 - [1-9][0-9]* of the [0-9]+ palette" $E/icdlog_d3sse.log \
  || echo "!!! the last cell's totals count no palette built with SSE"

restore
python3 $TG/box_state.py --glide d2c099dc --icd aa5b20e2 > $E/box_state_after.txt 2>&1; rc=$?
cat $E/box_state_after.txt
[ "$rc" = 0 ] || echo "!!! .124 is NOT as the gate found it (box_state rc=$rc)"
echo "done $(date +%H:%M:%S)"
