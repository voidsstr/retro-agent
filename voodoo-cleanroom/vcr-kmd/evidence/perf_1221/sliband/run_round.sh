#!/bin/bash
# SLI band height on .124 (V5 6000, 4 chips, cfg 5, no AA), clean-room lane, 2026-12-21. Research rank (b)
# in voodoo-cleanroom/docs/research/v5-1219/02-speed-aa.md R2: never measured. Our h5 Glide picks
# log2 5 (32 lines) at 768 lines or more and 4 (16) below (glide3/src/gsst.c, "Automagic SLI band height");
# FX_GLIDE_SLI_BAND_HEIGHT (log2, clamped 1..5) overrides it, and hwcGetenv reads the game's environment
# before the Glide keys. vcr-kmd programs whatever nlines the open requests (vcrmp_sli.c: 2..128, a power
# of two). Smaller bands share each frame more evenly between the four chips; larger ones keep more of a
# triangle's texels on one chip. Arms 5 (the default), 4 and 3, in the order 5 4 3 3 4 5 after a warm run,
# in Quake III 1024x768x32 and 1280x1024x32 (X86's 130.3 / the 13-15 % gap at 1280) and RtCW 1024x768x16
# (Wicked3D 118 against our 101). Then one frozen Quake III frame per arm through vcrctl fbshot --clut:
# a band height moves no pixel, only the chip that draws it, so every arm must match arm 5 (framecmp).
# Lanes: our ICD 0.1.100 (the deployed build, V56K_CLEANROOM_ICD) over system32's deployed Glide.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/sliband
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
TS=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
FC=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/framecmp.py
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
[ "$(md5sum < "$ICD" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $ICD is not aa5b20e2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $E/box_state_before.txt 2>&1 \
  || { cat $E/box_state_before.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 120 "SLI band height round (perf_1221/sliband)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
V56K_CLEANROOM_ICD=$ICD python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $E/cells_cfg5.json --outdir $E/round_cfg5 > $E/round_cfg5.log 2>&1 \
  || echo "!!! cfg 5 round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|NOT APPLIED" $E/round_cfg5.log
shot() {   # shot <label> <band log2>
  V56K_CLEANROOM_ICD=$ICD TRISHOT_DIR=$PWD/$E/shots python3 $TS $1 --depth 32 --env FX_GLIDE_SLI_BAND_HEIGHT=$2 \
    --title quake3 --lane retrogl --at 300 > $E/trishot_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$1.log | head -3
}
shot q3_b5 5
shot q3_b4 4
shot q3_b3 3
python3 $FC $E/shots q3_b5 q3_b4  q3_b5 q3_b3 | tee $E/framecmp.txt || echo "!!! framecmp rc=$?"
python3 $RESTORE --icd $ICD --want aa5b20e2 --local || echo "!!! restore_icd"
python3 $TG/box_state.py | tee $E/box_state_after.txt
echo "done $(date +%H:%M:%S)"
