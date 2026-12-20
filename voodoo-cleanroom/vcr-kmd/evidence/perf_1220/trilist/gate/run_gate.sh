#!/bin/bash
# The h5 Glide TRILIST gate on .124 (clean-room lane, 2026-12-20): the titles that reach
# grDrawVertexArray through our Glide besides Quake III and RtCW (perf_1220/trilist/README.md,
# "Status"). Candidate glide3x_h5_trilist_c_63ef9874.dll (fork retro3dfx-094g-trilist 4fcb241) staged
# BESIDE each game - system32's d2c099dc stays as it is. ICD: the deployed 0.1.100 aa5b20e2 (staging
# it is a no-op). Arms: FX_GLIDE_TRILIST=0 (the deployed code path) against unset (the list).
#   1. speed: one clean cfg 5 boot (v56k_aa_round.py), DOOM 3 640x480x32 off/on A-B-A-B (doom3:allours,
#      stock DOOM3.exe), Quake II 1024x768x32 off/on x3 (quake2:allours), a warm-up first per title;
#   2. DOOM 3 frames 300..2100, three runs an arm, interleaved (d3shots_tl.py), judged by cmp_tl.py;
#   3. Quake II frames, three runs an arm, interleaved (v56k_shots.py --stack allours), cmp_tl.py;
#   4. the box as it was: no game-local glide3x.dll, system32 glide3x d2c099dc, ICD aa5b20e2 everywhere.
# Holds .124 off autodeploy for the whole gate (the round leaves an outer hold alone).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
G=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/glide3x_h5_trilist_c_63ef9874.dll
[ "$(md5sum < "$ICD" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $ICD is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 63ef9874 ] || { echo "!!! $GC is not 63ef9874"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 300 "TRILIST gate (run_gate.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
export V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GC
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots --cell-timeout 2400 \
  --cells-file $G/cells_gate.json --outdir $G/round_gate > $G/round_gate.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $G/round_gate.log
D3="--cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0 --env RETROGL_TEXREVAL=1"
for i in 1 2 3; do
  for arm in off on; do
    x=""; [ $arm = off ] && x="--env FX_GLIDE_TRILIST=0"
    python3 $G/d3shots_tl.py --tag $arm$i --glide $GC --want-icd aa5b20e2 $D3 $x \
      > $G/d3shots_$arm$i.log 2>&1 || echo "!!! d3 shots $arm$i rc=$?"
    grep -E "!!!|staged|removed|closed|still|GL_RENDERER|system ICD after" $G/d3shots_$arm$i.log
  done
done
python3 $G/cmp_tl.py --arm off $G/shots_d3/off1_ $G/shots_d3/off2_ $G/shots_d3/off3_ \
  --arm on $G/shots_d3/on1_ $G/shots_d3/on2_ $G/shots_d3/on3_ | tee $G/cmp_d3.txt
for i in 1 2 3; do
  for arm in off on; do
    x=""; [ $arm = off ] && x="--env FX_GLIDE_TRILIST=0"
    python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 --games quake2 --res 1024x768 \
      --depth 32 --no-reboot --stack allours --env RETROGL_TEXREVAL=1 $x --outdir $G/shots_q2_$arm$i \
      > $G/shots_q2_$arm$i.log 2>&1 || echo "!!! q2 shots $arm$i rc=$?"
    tail -2 $G/shots_q2_$arm$i.log
  done
done
python3 $G/cmp_tl.py --arm off $G/shots_q2_off1 $G/shots_q2_off2 $G/shots_q2_off3 \
  --arm on $G/shots_q2_on1 $G/shots_q2_on2 $G/shots_q2_on3 | tee $G/cmp_q2.txt
for f in $(find $G/round_gate -name '*.log' | sort); do
  printf '%s: %s | %s\n' "${f#$G/}" "$(grep -a -o 'glide3x[^ ]* md5 [0-9a-f]*' "$f" | tail -1)" \
    "$(grep -a -o '[0-9]* frames, [0-9.]* seconds: [0-9.]* fps' "$f" | tail -1)"
done
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $ICD --want aa5b20e2 --local \
  || echo "!!! restore rc=$?"
python3 $G/box_state.py | tee $G/box_state_after.txt
echo "done $(date +%H:%M:%S)"
