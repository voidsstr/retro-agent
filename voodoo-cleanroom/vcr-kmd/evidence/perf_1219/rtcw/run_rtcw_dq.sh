#!/bin/bash
# RtCW, the DEMO ALONE: `+set nextdemo quit` (a --cvar knob) ends the session as the 421-frame
# timedemo ends, so the ICD's profiler (it counts a sample only within 100 ms of a swap) and Glide's
# statistics no longer mix in the menu frames that followed the demo until the bench's WM_CLOSE -
# in run_rtcw.sh's session the demo was 421 of 1,763 frames and ~4.2 of the profile's 7.1 s.
# Same clean cfg 5 boot as run_rtcw_ab.sh and run_rtcw_w3d.sh. dq_ref (no quit) against dq_bic
# shows whether quitting changes the number; the profile at 640x480 against 1024x768 shows whether
# the demo is CPU-bound (the same profile) or not. dq_sp3: FX_GLIDE_SWAPPENDINGCOUNT 3, our Glide's own
# default and so what Wicked3D runs with (our ICD sets 2 when the variable is unset, fxapi.c), against 2.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw
D99=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1218/icd099/opengl32_retail_v0.1.99.dll
G=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
GS=$PWD/$E/glide3x_h5_094stats.dll
[ "$(md5sum < "$D99" | cut -c1-8)" = b28e5e02 ] || { echo "!!! $D99 is not b28e5e02"; exit 1; }
[ "$(md5sum < "$GS" | cut -c1-8)" = 6f7937a6 ] || { echo "!!! $GS is not 6f7937a6"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$D99 V56K_CLEANROOM_GLIDE=$GS python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
  --cfg 5 --no-reboot --no-shots --cell-timeout 900 --cells-file $E/cells_rtcw_dq.json --outdir $E/round_rtcw_dq \
  > $E/round_rtcw_dq.log 2>&1 || echo "!!! round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_rtcw_dq.log
for t in 16 640 32; do
  python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_rtcw${t}q.txt" \
    --out $E/prof_rtcw${t}q.txt --dll retroicd.dll=$D99 --dll glide3x.dll=$G --top 80 > $E/prof_rtcw${t}q.report.txt 2>&1 \
    || echo "!!! icdprof $t rc=$?"
  head -30 $E/prof_rtcw${t}q.report.txt
done
for t in 16 32; do
  python3 $E/fetch_file.py 'C:\RETRO_AGENT\cr\gs_rtcw'$t'q_1219.jsonl' $E/gs_rtcw${t}q.jsonl
done
for f in $(find $E/round_rtcw_dq -name 'rtcw*.log' | sort); do
  printf '%s: %s | %s | %s\n' "${f#$E/}" "$(grep -a -o 'texturemode: [A-Z_]*' "$f" | tail -1)" \
    "$(grep -a -o -i 'compressed textures: [a-z]*' "$f" | tail -1)" "$(grep -a -o '[0-9]* frames, [0-9.]* seconds: [0-9.]* fps' "$f" | tail -1)"
done
echo "done $(date +%H:%M:%S)"
