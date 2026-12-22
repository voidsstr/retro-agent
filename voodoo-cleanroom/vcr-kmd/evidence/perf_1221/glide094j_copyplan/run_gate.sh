#!/bin/bash
# The h5 Glide 094j COPYPLAN gate on .124 (clean-room lane, 2026-12-21). NOT RUN by its author: the
# coordinator reviews it and makes it READY (perf_1221/QUEUE.txt). Candidate
# glide3x_h5_094j_copyplan_c_71b714bf.dll = 094i (877684c2's source, fork 2b5366c) + COPYPLAN, fork
# voidsstr/retro3dfx-glide branch retro3dfx-094j-copyplan de073c8, C triangle-setup build (not
# committed). COPYPLAN copies each packet-3 vertex from a plan built with tsuDataList instead of
# walking the list per float (internal_trisetup, the TRILIST list, _grDrawVertexList in window
# coordinates); the FIFO words are unchanged (tests/native/test_glide_copyplan.c,
# tests/python/test_h5_glide_copyplan.py), so this gate is about speed only.
#   off = FX_GLIDE_COPYPLAN=0 on the SAME DLL (3dfx's loops - 094i's code path)
#   on  = unset (the plan, the default)
# The candidate is staged BESIDE each exe (allours / +ours lanes) in both arms; system32 untouched.
# One clean cfg 5 boot (4 chips, no AA, v56k_aa_round.py), a warm-up then off/on interleaved per title:
# RtCW 16 bpp x5 (the profiled cell), TSE, Quake III 16 and 32, CS 1.6, Quake II x3, UT99 (g2on3, the
# GENERIC plan), DOOM 3 x2. ab_summary.py checks every cell loaded 71b714bf and that only the off cells
# carry the switch, and prints the table. After: every staged copy proven gone (local_glides.py), the
# ICD and box as found (box_state.py).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
G=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094j_copyplan
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/$G/glide3x_h5_094j_copyplan_c_71b714bf.dll
[ "$(md5sum < "$ICD" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $ICD is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 71b714bf ] || { echo "!!! $GC is not 71b714bf"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $G/box_state_before.txt 2>&1 \
  || { cat $G/box_state_before.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 $G/local_glides.py > $G/local_glides_before.txt 2>&1 \
  || { cat $G/local_glides_before.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 300 "h5 Glide 094j COPYPLAN gate (perf_1221/glide094j_copyplan/run_gate.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
export V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GC
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots --cell-timeout 2400 \
  --cells-file $G/cells_094j.json --outdir $G/round > $G/round.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $G/round.log
for f in $(find $G/round -name '*.log' | sort); do
  printf '%s: %s | %s\n' "${f#$G/}" "$(grep -a -o 'glide3x[^ ]* md5 [0-9a-f]*' "$f" | tail -1)" \
    "$(grep -a -oE '[0-9]+ frames, [0-9.]+ seconds: [0-9.]+ fps|Avg [0-9.]+ fps|[0-9.]+ fps' "$f" | tail -1)"
done
python3 $G/ab_summary.py $G/round > $G/ab_summary.txt 2>&1 || echo "!!! ab_summary rc=$? (see ab_summary.txt)"
cat $G/ab_summary.txt
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $ICD --want aa5b20e2 --local \
  || echo "!!! restore rc=$?"
python3 $G/local_glides.py | tee $G/local_glides_after.txt
python3 $TG/box_state.py | tee $G/box_state_after.txt
echo "done $(date +%H:%M:%S)"
