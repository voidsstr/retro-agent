#!/bin/bash
# FX_GLIDE_SWAPPENDINGCOUNT, second look (clean-room lane, 2026-12-22). The first sweep
# (../swappend) put RtCW 1024x768x16 at 105.9 / 105.6 with 1 and 105.9 / 105.6 with 4, but
# 100.0 / 98.7 with 2, the ICD's default (fxapi.c fx_perf_defaults). No other round has seen
# 2 above 103.6. Yet RtCW's stack profile (../rtstk, at 2) has the swap wait under 0.2 % of the
# demo's samples, and Glide's only use of the value is that wait (gglide.c grBufferSwap), so
# the difference may be run-to-run noise on a title that already swings between ~98 and ~106.
# This round settles it: 1, 2 and 4 interleaved in balanced orders, RtCW 16-bit 4 times each,
# RtCW 32-bit, Quake III 16-bit, Quake II 32-bit and Serious Sam TSE 32-bit twice each.
# ICD 0.1.104 c8a1f86d (installed as the system ICD before the TSE round, which the bench does
# not stage), h5 Glide 094i 877684c2 beside each game, one clean cfg 5 boot, then the box put
# back as found. The value is an environment variable read at run time: no reboot between cells.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/swappend2
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
D104=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
[ "$(md5sum < "$D104" | cut -c1-8)" = c8a1f86d ] || { echo "!!! $D104 is not c8a1f86d"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 877684c2 ] || { echo "!!! $GC is not 877684c2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 120 "swap-pending, second look (perf_1221/swappend2/run_round.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
export V56K_CLEANROOM_ICD=$D104 V56K_CLEANROOM_GLIDE=$GC
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $S/cells_main.json --outdir $S/round_main \
  > $S/round_main.log 2>&1 || echo "!!! round main rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|-> " $S/round_main.log
if python3 $RESTORE --icd $D104 --want c8a1f86d; then
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cell-timeout 2400 --cells-file $S/cells_tse.json --outdir $S/round_tse \
    > $S/round_tse.log 2>&1 || echo "!!! round tse rc=$?"
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|-> |loads icd" $S/round_tse.log
else
  echo "!!! 0.1.104 could not be installed as the system ICD - TSE not run"
fi
python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
python3 $LG | tee $S/local_glides_after.txt
python3 $TG/box_state.py | tee $S/box_state_after.txt
python3 $S/spsum.py | tee $S/spsum.txt
echo "swappend2 done $(date +%H:%M:%S)"
