#!/bin/bash
# Chain 6 on .124 (clean-room lane, 2026-12-20), after the UBCOLOR gate (after_chain5.sh).
#   1. DOOM 3 640x480x32 with RETROGL_UBCOLOR and RETROGL_STRIPS=2 each ALONE. The gate ran only off
#      against both on, and both read 11.5 fps against 11.9 twice, while its ICD log said 23,312 draws
#      sent their colours to the emit as bytes - so which one costs DOOM 3 the 3.4 %? One clean cfg 5
#      boot; off / ub / s2, twice, a warm-up first; the candidate b8beea1c (0.1.103-ubcolor1) staged by
#      the class, as in the gate's DOOM 3 round; the ICD log fetched after (the last run's, d3_s2_b).
#      Then 0.1.100 (aa5b20e2) back as the system ICD and the games' retrogl.dll, read back.
#   2. Serious Sam TSE 1024x768x32 at its Speed preset on the deployed stack (ICD 0.1.100, system32
#      Glide d2c099dc), cfg 5: a timed run, one frame-gated RETROGL_PROF profile, a timed run - where
#      the CPU-bound frame goes (perf_1220/tse_speed: 49.1 fps against DGv's 104 on a faster Athlon).
#   3. box_state.py: the box as the TRILIST gate leaves it, or the chain says so.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1220
TG=$P/trilist/gate
G=$P/ubcolor/gate
DT=$PWD/$P/ubcolor/opengl32_retail_v0.1.103ubcolor1.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GR=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
PREV=${1:?pid of after_chain5.sh}
echo "waiting for after_chain5.sh (pid $PREV) $(date +%H:%M:%S)"
while kill -0 "$PREV" 2>/dev/null; do sleep 20; done
echo "chain5 ended $(date +%H:%M:%S)"
tail -3 $P/after_chain5.log
grep -q "^chain5 done" $P/after_chain5.log || { echo "!!! chain5 did not reach its end - chain6 not run"; exit 1; }
grep -q "^ubgate rc=0" $P/after_chain5.log || { echo "!!! the UBCOLOR gate did not exit 0 - chain6 not run"; exit 1; }
[ "$(md5sum < "$DT" | cut -c1-8)" = b8beea1c ] || { echo "!!! $DT is not b8beea1c"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GR" | cut -c1-8)" = d2c099dc ] || { echo "!!! $GR is not d2c099dc"; exit 1; }
sleep 30
python3 $TG/box_state.py > $P/d3split/box_state_before.txt 2>&1 \
  || { cat $P/d3split/box_state_before.txt; echo "!!! .124 is not as the gate left it - chain6 not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 150 "DOOM 3 UBCOLOR/STRIPS split + TSE profile (after_chain6.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
# 1: DOOM 3, one clean boot
V56K_CLEANROOM_ICD=$DT python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $P/d3split/cells_d3split.json --outdir $P/d3split/round \
  > $P/d3split/round.log 2>&1 || echo "!!! d3split round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $P/d3split/round.log
python3 $G/icdlog.py fetch $P/d3split/icdlog_d3split.log || echo "!!! icdlog d3split"
python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
echo "d3split done $(date +%H:%M:%S)"
# 2: TSE on the deployed stack, profiled
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $P/tse_prof/cells_tse_prof.json --outdir $P/tse_prof/round \
  > $P/tse_prof/round.log 2>&1 || echo "!!! tse_prof round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $P/tse_prof/round.log
python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_tse.txt" \
  --out $P/tse_prof/prof_tse.txt --dll retroicd.dll=$D100 --dll glide3x.dll=$GR --top 80 \
  > $P/tse_prof/prof_tse.report.txt 2>&1 || echo "!!! icdprof tse rc=$?"
head -3 $P/tse_prof/prof_tse.txt; sed -n 1,40p $P/tse_prof/prof_tse.report.txt
echo "tse_prof done $(date +%H:%M:%S)"
# 3
python3 $TG/box_state.py | tee $P/tse_prof/box_state_after.txt
echo "chain6 done $(date +%H:%M:%S)"
