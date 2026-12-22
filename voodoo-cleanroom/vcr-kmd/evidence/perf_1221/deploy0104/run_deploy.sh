#!/bin/bash
# DEPLOY ICD 0.1.104 + h5 Glide 094i (C build) on .124 (clean-room lane, 2026-12-21) - the step after
# every gate. Runs LAST in QUEUE.txt: every earlier step expects, and puts back, 0.1.100 + 094g.
#
#   ICD 0.1.104   c8a1f86d  fork retro3dfx-gl    retro3dfx-0104 372aa8a  (icd0104/: Quake III 16 bpp +2.8 %,
#                           TSE +1.8 %, every other title equal; frames identical at 32 bpp)
#   Glide 094i C  877684c2  fork retro3dfx-glide retro3dfx-094i 2b5366c  (glide094i/: TSE +6.0 %, DOOM 3
#                           +1.7 %, Quake III 16 bpp +1.1 %, no-AA and AA cfg 7/6/8 equal elsewhere)
#
#  1. the box as the gates leave it (094g d2c099dc, ICD 0.1.100 aa5b20e2, no game-local Glide)
#  2. system32\glide3x.dll := 877684c2, read back (qx_glide.py stage --expect-now d2c099dc)
#  3. system32\retroicd.dll and Quake II/III's retrogl.dll := c8a1f86d, read back (restore_icd.py --local)
#  4. a smoke round on the DEPLOYED lanes (nothing staged beside a game; V56K_CLEANROOM_ICD is the same
#     0.1.104, so the lanes' own staging writes the bytes already there): one clean cfg 5 boot, a warm-up
#     and one cell per title. smoke_check.py: every cell has a number, no title below the replaced
#     state's lowest A arm less 3 %.
#  5. a failed smoke rolls BOTH back with the same tools (094g d2c099dc, ICD 0.1.100 aa5b20e2) and says so.
# Both are user-mode DLLs read at the next game start: no reboot for the deploy itself.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/deploy0104
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
LG=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/local_glides.py
QG=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/quincunx/qx_glide.py
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
D104=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/opengl32_retail_v0.1.104.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i/glide3x_h5_094i_c_877684c2.dll
G94G=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
for f in "$D104:c8a1f86d" "$D100:aa5b20e2" "$GC:877684c2" "$G94G:d2c099dc"; do
  [ "$(md5sum < "${f%:*}" | cut -c1-8)" = "${f##*:}" ] || { echo "!!! ${f%:*} is not ${f##*:}"; exit 1; }
done
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $S/box_state_before.txt 2>&1 \
  || { cat $S/box_state_before.txt; echo "!!! .124 is not as the gates leave it - not deployed"; exit 1; }
python3 $LG > $S/local_glides_before.txt 2>&1 \
  || { cat $S/local_glides_before.txt; echo "!!! a game-local glide3x.dll is there - not deployed"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 120 "deploy ICD 0.1.104 + Glide 094i (perf_1221/deploy0104)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT

rollback() {
  echo "!!! ROLLING BACK: $1"
  python3 $QG stage "$G94G" || echo "!!! system32 Glide NOT rolled back - put d2c099dc back by hand"
  python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! ICD NOT rolled back - put aa5b20e2 back by hand"
  python3 $TG/box_state.py | tee $S/box_state_after_rollback.txt
  echo "ROLLED BACK $(date +%H:%M:%S)"
  exit 1
}

python3 $QG stage "$GC" --expect-now d2c099dc | tee $S/deploy_glide.log
grep -q -- "-> 877684c2" $S/deploy_glide.log || rollback "system32 glide3x.dll did not read back 877684c2"
python3 $RESTORE --icd $D104 --want c8a1f86d --local | tee $S/deploy_icd.log
[ "${PIPESTATUS[0]}" = 0 ] || rollback "the ICD did not read back c8a1f86d everywhere"
python3 $TG/box_state.py --glide 877684c2 --icd c8a1f86d | tee $S/box_state_deployed.txt
[ "${PIPESTATUS[0]}" = 0 ] || rollback "box_state.py does not see the deployed pair"

export V56K_CLEANROOM_ICD=$D104
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $S/cells_smoke.json --outdir $S/round_smoke \
  > $S/round_smoke.log 2>&1 || echo "!!! smoke round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $S/round_smoke.log
python3 $S/smoke_check.py $S/round_smoke.log $S/cells_smoke.json | tee $S/smoke_check.txt
[ "${PIPESTATUS[0]}" = 0 ] || rollback "the smoke round did not pass (smoke_check.txt)"

python3 $LG | tee $S/local_glides_after.txt
python3 $TG/box_state.py --glide 877684c2 --icd c8a1f86d | tee $S/box_state_after.txt
[ "${PIPESTATUS[0]}" = 0 ] || echo "!!! the smoke round changed the deployed state - read box_state_after.txt"
echo "DEPLOYED $(date +%H:%M:%S): system32 glide3x 877684c2 (094i C), ICD c8a1f86d (0.1.104) everywhere"
