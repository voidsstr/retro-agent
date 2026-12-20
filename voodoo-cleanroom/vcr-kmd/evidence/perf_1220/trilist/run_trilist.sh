#!/bin/bash
# FX_GLIDE_TRILIST A/B on .124 (2026-12-20), cfg 5, no reboot, no AA, no shots.
# ICD: 0.1.99 (b28e5e02), the deployed one. Glide: staged beside the game (the allours lanes), so
# the system32 Glide (d2c099dc) stays as it is.
#   round 1: the TRILIST candidate 63ef9874 (fork retro3dfx-094g-trilist 4fcb241), FX_GLIDE_TRILIST=0
#            (3dfx's loop) against unset (on), alternating, RtCW 1024x768x16 + 32 and Quake III
#            1024x768x32, a warm-up first per title;
#   round 2: the deployed build d2c099dc as the same game-local copy, as the reference the =0 cells
#            must match.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
GC=$PWD/$E/glide3x_h5_trilist_c_63ef9874.dll
GR=$PWD/$E/glide3x_h5_094g_c_d2c099dc.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
[ "$(md5sum < "$GC" | cut -c1-8)" = 63ef9874 ] || { echo "!!! $GC is not 63ef9874"; exit 1; }
[ "$(md5sum < "$GR" | cut -c1-8)" = d2c099dc ] || { echo "!!! $GR is not d2c099dc"; exit 1; }
echo "start $(date +%H:%M:%S)"
for r in "cand $GC" "ref $GR"; do
  set -- $r
  V56K_CLEANROOM_ICD=$D99 V56K_CLEANROOM_GLIDE=$2 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
    --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_$1.json --outdir $E/round_$1 \
    > $E/round_$1.log 2>&1 || echo "!!! round $1 rc=$?"
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_$1.log
done
for f in $(find $E/round_cand $E/round_ref -name '*.log' | sort); do
  printf '%s: %s | %s\n' "${f#$E/}" "$(grep -a -o 'glide3x[^ ]* md5 [0-9a-f]*' "$f" | tail -1)" \
    "$(grep -a -o '[0-9]* frames, [0-9.]* seconds: [0-9.]* fps' "$f" | tail -1)"
done
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
