#!/bin/bash
# 094i under multi-chip AA on .124 (clean-room lane, 2026-12-21): the same A/B as run_gate.sh, only on
# the title x AA pairs recorded as working: cfg 7 (4x) Quake III, CS 1.6, UT99 Glide, Quake II; cfg 6 (2x)
# Quake II; cfg 8 (8x) Quake III, UT99, Quake II.
# Each AA setting gets its own clean boot through v56k_aa_round.py (it arms Diag\SliAA for that round
# only and disarms with cfg 5 in a finally - CLAUDE.md "AA may run UNATTENDED ... only through
# v56k_aa_round.py"). Game-local 094i beside each exe; system32 untouched; checked after.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
G=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/glide094i
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GC=$PWD/$G/glide3x_h5_094i_c_877684c2.dll
[ "$(md5sum < "$ICD" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $ICD is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 877684c2 ] || { echo "!!! $GC is not 877684c2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $G/box_state_before_aa.txt 2>&1 \
  || { cat $G/box_state_before_aa.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 $G/local_glides.py > $G/local_glides_before_aa.txt 2>&1 \
  || { cat $G/local_glides_before_aa.txt; echo "!!! a game-local glide3x.dll is already there - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 240 "h5 Glide 094i AA gate (perf_1221/glide094i/run_gate_aa.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
export V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$GC
for cfg in 7 6 8; do
  cells=$G/cells_094i_aa_cfg$cfg.json
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg $cfg --no-shots --cell-timeout 2400 \
    --cells-file $cells --outdir $G/round_aa$cfg > $G/round_aa$cfg.log 2>&1 || echo "!!! cfg $cfg round rc=$?"
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $G/round_aa$cfg.log
  python3 $G/local_glides.py > $G/local_glides_after_aa$cfg.txt 2>&1 || { cat $G/local_glides_after_aa$cfg.txt; echo "!!! staged copy left after cfg $cfg"; }
done
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $ICD --want aa5b20e2 --local \
  || echo "!!! restore rc=$?"
python3 $G/local_glides.py | tee $G/local_glides_after_aa.txt
python3 $TG/box_state.py | tee $G/box_state_after_aa.txt
echo "done $(date +%H:%M:%S)"
