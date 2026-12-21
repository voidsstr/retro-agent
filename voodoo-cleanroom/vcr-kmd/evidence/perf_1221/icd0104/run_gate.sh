#!/bin/bash
# ICD 0.1.104 release gate on .124 (clean-room lane), cfg 5, no reboot: run in the boot the 094i
# no-AA gate leaves (../glide094i/run_gate.sh), after it has released its hold.
#
# 0.1.104 = the 0.1.103-ubcolor1 candidate (which carries RETROGL_CULL, RETROGL_TRILINEAR,
# RETROGL_STRIPS, all off unless set) + the 0.1.100-stkprof profiler (RETROGL_PROF_STACK, off
# unless set), with RETROGL_UBCOLOR ON BY DEFAULT (fork retro3dfx-gl branch retro3dfx-0104,
# 372aa8a). So the arms below are one DLL with one switch apart: the default (UBCOLOR on)
# against RETROGL_UBCOLOR=0, which is 0.1.100's float round trip.
#
#  1. main round, the game-local retrogl.dll lanes (V56K_CLEANROOM_ICD = 0.1.104): Quake III
#     1024x768 at 16 and 32 bpp, RtCW 1024x768x16 and 640x480x16 (bilinear + compressed, as
#     perf_1219/cull), Quake II (immediate mode: must be equal), DOOM 3 640x480x32. Arms
#     interleaved, each title with a warm-up that is not counted.
#  2. q3_100: three Quake III 16-bit runs on 0.1.100 itself, to tie the off arm to the release
#     it stands for.
#  3. frozen frames (trishot.py, Quake III demo four at frame 300, no HUD): 0.1.104 default,
#     0.1.104 off and 0.1.100, at 16 and 32 bpp. The copy writes the bytes the round trip wrote,
#     so all three must be the same frame (framecmp.py).
#  4. CS 1.6 and Serious Sam TSE draw through the SYSTEM ICD: 0.1.104 is installed as
#     system32\retroicd.dll for those two rounds. CS 1.6 never reaches the byte path (control);
#     TSE hands every draw a byte array.
#  5. 0.1.100 goes back as the system ICD and as each game's retrogl.dll. Deploying 0.1.104 is
#     decided from these results, not here.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104
D104=$PWD/$E/opengl32_retail_v0.1.104.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
TS=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
FC=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/framecmp.py
UG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/gate
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
[ "$(md5sum < "$D104" | cut -c1-8)" = c8a1f86d ] || { echo "!!! $D104 is not c8a1f86d"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $E/box_state_before.txt 2>&1 \
  || { cat $E/box_state_before.txt; echo "!!! .124 is not as the gate expects - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 240 "ICD 0.1.104 release gate (icd0104/run_gate.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT

round() {   # round <name> [env assignment...]
  local name=$1; shift
  env "$@" python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cell-timeout 2400 --cells-file $E/cells_$name.json --outdir $E/round_$name > $E/round_$name.log 2>&1 \
    || echo "!!! round $name rc=$?"
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_$name.log
}

python3 $UG/icdlog.py clear || echo "!!! icdlog clear (main)"
round main V56K_CLEANROOM_ICD=$D104
python3 $UG/icdlog.py fetch $E/icdlog_main.log --want-ubcolor || echo "!!! icdlog main"
grep -a -c "ubcolor: RETROGL_UBCOLOR=1" $E/icdlog_main.log | sed 's/^/blocks with UBCOLOR on: /'
grep -a -c "ubcolor: RETROGL_UBCOLOR=0" $E/icdlog_main.log | sed 's/^/blocks with UBCOLOR off: /'
round q3_100 V56K_CLEANROOM_ICD=$D100

shot() {   # shot <label> <icd> <depth> [trishot args...]
  local label=$1 icd=$2 depth=$3; shift 3
  V56K_CLEANROOM_ICD=$icd TRISHOT_DIR=$PWD/$E/shots python3 $TS $label --depth $depth "$@" \
    --title quake3 --lane retrogl --at 300 > $E/trishot_$label.log 2>&1 || echo "!!! trishot $label rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$label.log | head -3
}
shot q3_on32 $D104 32
shot q3_off32 $D104 32 --env RETROGL_UBCOLOR=0
shot q3_100_32 $D100 32
shot q3_on16 $D104 16
shot q3_off16 $D104 16 --env RETROGL_UBCOLOR=0
shot q3_100_16 $D100 16
# a frozen demo still flips: compare only the rows both labels' captures agree on
python3 $FC $E/shots q3_on32 q3_off32  q3_on32 q3_100_32  q3_on16 q3_off16  q3_on16 q3_100_16 \
  | tee $E/framecmp.txt || echo "!!! framecmp rc=$?"

if python3 $RESTORE --icd $D104 --want c8a1f86d; then
  python3 $UG/icdlog.py clear || echo "!!! icdlog clear (cs)"
  round cs
  python3 $UG/icdlog.py fetch $E/icdlog_cs.log --want-ubcolor || echo "!!! icdlog cs"
  python3 $UG/icdlog.py clear || echo "!!! icdlog clear (tse)"
  round tse
  python3 $UG/icdlog.py fetch $E/icdlog_tse.log --want-ubcolor || echo "!!! icdlog tse"
else
  echo "!!! 0.1.104 could not be installed as the system ICD - CS 1.6 and TSE not run"
fi
python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
python3 $TG/box_state.py | tee $E/box_state_after.txt
echo "done $(date +%H:%M:%S)"
