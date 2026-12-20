#!/bin/bash
# ICD candidate 0.1.101-cull2 on .124, cfg 5, the clean boot that carried perf_1219/rtcw and cull/:
# RETROGL_TRILINEAR=dither (fxtrilin.h: a GL_*_MIPMAP_LINEAR request drawn with the chip's LOD dither,
# as Wicked3D draws it) against unset (0.1.100: the nearest mip level).
# 1. Pictures: RtCW's bench demo frozen on its first frame (trishot.py: timedemo 0, cl_freezeDemo 1),
#    vcrctl fbshot --clut twice 3 s apart, ours unset / ours dither / Wicked3D, at 32 and 16 bpp.
# 2. Speed: RtCW 1024x768x16 trilinear A-B-A-B, the bilinear reference, a 32 bpp pair, and a Quake III
#    1024x768x32 trilinear pair.
# Then 0.1.99 goes back as the system ICD and as the games' own retrogl.dll.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin
DT=$PWD/$E/opengl32_retail_v0.1.101cull2.dll
DTM=7d7a37e3
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$DT" | cut -c1-8)" = $DTM ] || { echo "!!! $DT is not $DTM"; exit 1; }
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 40 "trilinear pictures (trishot.py)" || exit 1
for v in "ours_near32 --lane retrogl --depth 32" \
         "ours_dith32 --lane retrogl --depth 32 --env RETROGL_TRILINEAR=dither" \
         "w3d32 --lane openglv5 --depth 32" \
         "ours_near16 --lane retrogl --depth 16" \
         "ours_dith16 --lane retrogl --depth 16 --env RETROGL_TRILINEAR=dither" \
         "w3d16 --lane openglv5 --depth 16"; do
  set -- $v
  V56K_CLEANROOM_ICD=$DT python3 $E/trishot.py "$@" > $E/trishot_$1.log 2>&1 || echo "!!! trishot $1 rc=$?"
  grep -hE "^still:|^info:|Traceback|Error" $E/trishot_$1.log | head -4
done
python3 scripts/fleet/deployhold.py release 192.168.1.124
V56K_CLEANROOM_ICD=$DT python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_trilin.json --outdir $E/round_trilin \
  > $E/round_trilin.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_trilin.log
for f in $(find $E/round_trilin -name '*.log' | sort); do
  printf '%s: %s | %s\n' "${f#$E/}" "$(grep -a -o 'texturemode: [A-Z_]*' "$f" | tail -1)" \
    "$(grep -a -o '[0-9]* frames, [0-9.]* seconds: [0-9.]* fps' "$f" | tail -1)"
done
python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py --icd $D99 --want b28e5e02 --local || echo "!!! restore rc=$?"
echo "done $(date +%H:%M:%S)"
