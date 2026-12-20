#!/bin/bash
# RtCW A/B after run_rtcw.sh, in the SAME clean cfg 5 boot (--no-reboot, allowed for cfg 5):
# eager texture download (RETROGL_EAGER_TEX=1) against first-use, and Wicked3D's probable
# September settings (bilinear GL_LINEAR_MIPMAP_NEAREST + compressed) at three resolutions.
# The timedemo is 421 frames (4.2 s), so a download inside the timed window weighs far more
# than in Quake III's demo four, where EAGER_TEX measured no gain (perf_1215/opt_round1).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$D99 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_rtcw_ab.json --outdir $E/round_rtcw_ab \
  > $E/round_rtcw_ab.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_rtcw_ab.log
for f in $(find $E/round_rtcw_ab -name 'rtcw*.log' | sort); do
  printf '%s: %s | %s | %s\n' "${f#$E/}" "$(grep -a -o 'texturemode: [A-Z_]*' "$f" | tail -1)" \
    "$(grep -a -o -i 'compressed textures: [a-z]*' "$f" | tail -1)" "$(grep -a -o '[0-9]* frames, [0-9.]* seconds: [0-9.]* fps' "$f" | tail -1)"
done
echo "done $(date +%H:%M:%S)"
