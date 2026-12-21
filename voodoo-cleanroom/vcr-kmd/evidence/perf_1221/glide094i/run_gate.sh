#!/bin/bash
# The h5 Glide 094i gate on .124 (clean-room lane, 2026-12-21). 094i = the deployed 0.94g (d2c099dc,
# fork cc72588f) + TLSFAST (a4b432b) + ENV-ONCE (7283c45) + TRILIST (4fcb241), fork branch
# retro3dfx-094i 2b5366c, C triangle-setup build 877684c2 (not committed). Each was measured alone
# (TSE +4.9 %, Quake III +0.8 %, RtCW 16 bpp +2.3 %); this is the one gate for the combination, on
# every title the clean-room stack runs:
#   A = the deployed state (system32 glide3x d2c099dc; ICD 0.1.100 aa5b20e2 in system32 and beside Q2/Q3)
#   B = 094i staged BESIDE each exe (allours / +ours lanes); system32 untouched.
# One clean cfg 5 boot (4 chips, no AA, v56k_aa_round.py), a warm-up then A B interleaved per title.
# After: every staged copy proven gone (local_glides.py), the ICD and box as found (box_state.py).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
G=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/$G/glide3x_h5_094i_c_877684c2.dll
[ "$(md5sum < "$ICD" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $ICD is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 877684c2 ] || { echo "!!! $GC is not 877684c2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $G/box_state_before.txt 2>&1 \
  || { cat $G/box_state_before.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 $G/local_glides.py > $G/local_glides_before.txt 2>&1 \
  || { cat $G/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 300 "h5 Glide 094i gate (perf_1221/glide094i/run_gate.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
export V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GC
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots --cell-timeout 2400 \
  --cells-file $G/cells_094i.json --outdir $G/round > $G/round.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $G/round.log
for f in $(find $G/round -name '*.log' | sort); do
  printf '%s: %s | %s\n' "${f#$G/}" "$(grep -a -o 'glide3x[^ ]* md5 [0-9a-f]*' "$f" | tail -1)" \
    "$(grep -a -oE '[0-9]+ frames, [0-9.]+ seconds: [0-9.]+ fps|Avg [0-9.]+ fps|[0-9.]+ fps' "$f" | tail -1)"
done
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $ICD --want aa5b20e2 --local \
  || echo "!!! restore rc=$?"
python3 $G/local_glides.py | tee $G/local_glides_after.txt
python3 $TG/box_state.py | tee $G/box_state_after.txt
echo "done $(date +%H:%M:%S)"
