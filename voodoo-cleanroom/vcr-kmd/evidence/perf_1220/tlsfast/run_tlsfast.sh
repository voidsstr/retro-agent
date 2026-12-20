#!/bin/bash
# h5 Glide TLSFAST A/B on .124 (clean-room lane, 2026-12-20). GR_DCL_GC reads the thread-local GC
# straight out of the TEB (fork retro3dfx-094g-tlsfast a4b432b, C build 926b4a46) instead of calling
# TlsGetValue, which was 3.4 % of an RtCW 1024x768x16 frame (perf_1219/cull).
# ICD: the deployed 0.1.100 (aa5b20e2). Glide: staged beside the game (the allours lanes), so the
# system32 Glide (d2c099dc) stays as it is.
#   round cand: one clean cfg 5 boot; the candidate with FX_GLIDE_TLSFAST=0 (TlsGetValue, the old
#               lookup, behind one extra test) against unset (on), alternating: RtCW 1024x768x16 x3
#               (bilinear + compressed + nextdemo quit, as perf_1219/cull and asm_rtcw), 640x480x16
#               once, one frame-gated profile an arm, then Quake III 1024x768x16 x2; a warm-up first
#               per title;
#   round ref:  no reboot; the deployed build d2c099dc as the same game-local copy - the reference
#               the =0 cells must match.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/tlsfast
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
GT=$PWD/$E/glide3x_h5_tlsfast_c_926b4a46.dll
GR=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/glide3x_h5_094g_c_d2c099dc.dll
[ "$(md5sum < "$ICD" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $ICD is not aa5b20e2"; exit 1; }
[ "$(md5sum < "$GT" | cut -c1-8)" = 926b4a46 ] || { echo "!!! $GT is not 926b4a46"; exit 1; }
[ "$(md5sum < "$GR" | cut -c1-8)" = d2c099dc ] || { echo "!!! $GR is not d2c099dc"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 scripts/fleet/deployhold.py hold 192.168.1.124 90 "TLSFAST Glide A/B (run_tlsfast.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
rc=0
for r in "cand $GT" "ref $GR"; do
  set -- $r
  nr=""; [ $1 = ref ] && nr="--no-reboot"
  V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$2 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 \
    --cfg 5 $nr --no-shots --cell-timeout 900 --stop-on-cell-failure --cells-file $E/cells_$1.json \
    --outdir $E/round_$1 > $E/round_$1.log 2>&1 || { rc=$?; echo "!!! round $1 rc=$rc"; }
  grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|Found" $E/round_$1.log
  [ $rc = 0 ] || break
done
# which Glide each cell really ran, and its timedemo line
for f in $(find $E/round_cand $E/round_ref -name '*.log' 2>/dev/null | sort); do
  printf '%s: %s | %s\n' "${f#$E/}" "$(grep -a -o 'glide3x[^ ]* md5 [0-9a-f]*' "$f" | tail -1)" \
    "$(grep -a -o '[0-9]* frames, [0-9.]* seconds: [0-9.]* fps' "$f" | tail -1)"
done
if [ $rc = 0 ]; then
  for t in off on; do
    python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_tls_$t.txt" \
      --out $E/prof_tls_$t.txt --dll retroicd.dll=$ICD --dll glide3x.dll=$GT --top 80 > $E/prof_tls_$t.report.txt 2>&1 \
      || echo "!!! icdprof $t rc=$?"
    head -3 $E/prof_tls_$t.txt; sed -n 1,30p $E/prof_tls_$t.report.txt
  done
fi
echo "done $(date +%H:%M:%S)"
exit $rc
