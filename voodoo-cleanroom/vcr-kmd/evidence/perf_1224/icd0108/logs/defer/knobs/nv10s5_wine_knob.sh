#!/usr/bin/env bash
# nv10s5_wine.sh - check ICD 0.1.107-nv10s5's stage S5 (fork retro3dfx-gl,
# branch retro3dfx-0108-nv10s5: P4, DOOM 3's specular pass, in the ratio mode -
# fxnvratio.h, fxnvsetup.h, fxnvdraw.c) off the box, under Wine 8 (the local
# retro-wine:bookworm image), over the RECORDING fake glide3x as
# tools/nv10s4_wine.sh patches it (S3's patches and S4's).
#
#   bash voodoo-cleanroom/tools/nv10s5_wine.sh <icd.dll> <outdir> <S4's dll> <ref 0.1.105 dll>
#
# Two parts:
#
#   <outdir>/s4h  S4's harness, unchanged, on this DLL: every arm of
#                 tools/nv10s4_wine.sh (S3's, the d3pal ones and S4's, the
#                 unset ones against 0.1.105's DLL), judged by S3's and S4's
#                 own checkers with NV10_ICD_TAG=0.1.107-nv10s5 (the build tag
#                 they read off the ICD line) and NV10_STAGE=s5 (S4's checker
#                 then leaves s4rat to this harness: RETROGL_NV10=ratio no
#                 longer draws P4 by S1's rule). It runs from a copy of that
#                 script made here (HERE fixed, the container renamed
#                 nv10s5-s4arms-$NV10S5_RUN); nothing else in it changes.
#   <outdir>/s5   S5's arms, tools/nv10s5_probe.c over S4's recorder, in the
#                 container nv10s5-wine-$NV10S5_RUN (N = GLIDE3REC_BOARD=napalm,
#                 IN = RETROGL_EMULATE=all, D = RETROGL_DOT3=draw,
#                 R = RETROGL_TNL_REUSE=1 RETROGL_VBO=1):
#                   r5 r5d r5r  this DLL, RETROGL_NV10=ratio, --nv (D, R)
#                   o5          S4's DLL, the same: the old value
#                   f5 of5      this DLL and S4's, RETROGL_NV10=flat, --nv
#                   u5 ou5      both, unset, no --nv
#                 judged by tools/nv10s5_check.py (with tools/nv10s5_eval.c,
#                 built here for the host).
#
# NV10S5_RUN (default 1) numbers the containers; both run with no network and
# are removed when they exit. NV10S5_PARTS="s5" runs only S5's arms (a
# development aid: a pass then says nothing about S4's arms). Exit 0 = every
# checker passed. Proves nothing about a real board, speed or the picture.
# Our own code (MIT, as the ICD).
set -euo pipefail
HERE="/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom"
ROOT="$(cd "$HERE/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
OUT="${2:-}"
S4DLL="${3:-}"
REF="${4:-}"
RUNNO="${NV10S5_RUN:-1}"
PARTS="${NV10S5_PARTS:-s4 s5}"
TAG="${ICD_TAG:?set ICD_TAG}"
[ -n "$ICD" ] && [ -f "$ICD" ] && [ -n "$OUT" ] && [ -f "$S4DLL" ] && [ -f "$REF" ] || {
  echo "usage: $0 <icd.dll> <outdir> <S4's dll> <reference 0.1.105 dll>"; exit 2; }
case "$RUNNO" in *[!0-9]*|'') echo "NV10S5_RUN must be a number"; exit 2;; esac
ICD="$(cd "$(dirname "$ICD")" && pwd)/$(basename "$ICD")"
S4DLL="$(cd "$(dirname "$S4DLL")" && pwd)/$(basename "$S4DLL")"
REF="$(cd "$(dirname "$REF")" && pwd)/$(basename "$REF")"
mkdir -p "$OUT/s5"
OUT="$(cd "$OUT" && pwd)"
grep -aq "\[voodoo-cleanroom $TAG\]" "$ICD" || {
  echo "nv10s5_wine: $ICD carries no [voodoo-cleanroom $TAG] tag"; exit 2; }
rc=0

# ---- 1. S4's harness's arms on this DLL ----
case " $PARTS " in *" s4 "*)
  W="$HERE/tools/nv10s4_wine.sh"
  python3 -I - "$W" "$OUT/nv10s4_wine_s5.sh" "$HERE" <<'PY'
import sys
from pathlib import Path
src, dst, here = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
s = src.read_text()
REP = {'HERE="$(cd "$(dirname "$0")/.." && pwd)"\n': 'HERE="%s"\n' % here,
       '--name "nv10s4-wine-$RUNNO"': '--name "icd0108k-s4arms-$RUNNO" -e RETROGL_DEFER -e GLIDE3REC_FLAT -e FX_PROFILE -e RETROGL_TEST_WDEPTH -e RETROGL_TEST_WHITE'}
for old, new in REP.items():
    if s.count(old) != 1:
        sys.exit("nv10s5_wine: nv10s4_wine.sh has %d copies of %r" % (s.count(old), old))
    s = s.replace(old, new)
dst.write_text(s)
print("nv10s5_wine: S4's harness copied (HERE=%s, container nv10s5-s4arms-<n>; nothing else "
      "changed)" % here)
PY
  NV10_ICD_TAG=$TAG NV10_STAGE=s5 NV10S4_RUN=$RUNNO \
      bash "$OUT/nv10s4_wine_s5.sh" "$ICD" "$OUT/s4h" "$REF" || rc=1
  ;;
esac

# ---- 2. S5's arms ----
case " $PARTS " in *" s5 "*)
  S="$OUT/s5"
  rm -f "$S"/*.out "$S"/*.icdlog "$S"/*.dump "$S"/results.txt "$S"/retrogl*.dll "$S"/*.md5 \
        "$S"/run.log "$S"/eval_in.txt "$S"/eval_out.txt
  # S4's recorder (S3's patches and S4's), built from this DLL's exports by S4's own steps
  python3 -I "$HERE/tools/glide3rec_gen.py" "$ICD" "$S"
  awk 'f && /^PY$/ { exit } f { print } /^python3 -I - "\$OUT" <<.PY.$/ { f = 1 }' \
      "$HERE/tools/nv10s3_wine.sh" > "$S/s3patch.py"
  awk 'f && /^PY$/ { exit } f { print } /^python3 -I - "\$OUT\/s4" <<.PY.$/ { f = 1 }' \
      "$HERE/tools/nv10s4_wine.sh" > "$S/s4patch.py"
  grep -q 'nv10s3_wine: recorder patched' "$S/s3patch.py" && \
  grep -q 'nv10s4_wine: S4 recorder patched' "$S/s4patch.py" || {
    echo "nv10s5_wine: could not read nv10s3_wine.sh's or nv10s4_wine.sh's patch block"; exit 2; }
  python3 -I "$S/s3patch.py" "$S"
  python3 -I "$S/s4patch.py" "$S"
  ${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$S/glide3x.dll" \
      "$S/glide3rec.c" "$S/glide3x.def"
  ${CROSS}gcc -O1 -Wall -o "$S/nv10s5_probe.exe" "$HERE/tools/nv10s5_probe.c" -lgdi32 -luser32
  gcc -std=c11 -O1 -Wall -I "$ROOT/tests/native" -o "$S/nv10s5_eval" "$HERE/tools/nv10s5_eval.c" -lm
  cp "$ICD" "$S/retrogl.dll"
  cp "$S4DLL" "$S/retrogl_s4.dll"
  md5sum "$ICD" | cut -c1-32 > "$S/icd.md5"
  md5sum "$S4DLL" | cut -c1-32 > "$S/s4.md5"
  cat > "$S/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds S4's recorder, S5's probe and the two DLLs
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
export DISPLAY=:7 WINEPREFIX=/tmp/wp7
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
s5() {    # s5 <arm> <icd> "<probe args>" [VAR=value ...]
  arm=$1; dll=$2; parg=$3; shift 3
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  env "$@" GLIDE3REC_DUMP="Z:\\w\\$arm.dump" timeout 900 wine nv10s5_probe.exe $dll $parg \
      > "$arm.out" 2>/dev/null < /dev/null
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
}
N="GLIDE3REC_BOARD=napalm"
IN="RETROGL_EMULATE=all"
D="RETROGL_DOT3=draw"
R="RETROGL_TNL_REUSE=1 RETROGL_VBO=1"
s5 r5  retrogl.dll    --nv $N $IN RETROGL_NV10=ratio
s5 r5d retrogl.dll    --nv $N $IN $D RETROGL_NV10=ratio
s5 r5r retrogl.dll    --nv $N $IN RETROGL_NV10=ratio $R
s5 o5  retrogl_s4.dll --nv $N $IN RETROGL_NV10=ratio
s5 f5  retrogl.dll    --nv $N $IN RETROGL_NV10=flat
s5 of5 retrogl_s4.dll --nv $N $IN RETROGL_NV10=flat
s5 u5  retrogl.dll    "" $N $IN
s5 ou5 retrogl_s4.dll "" $N $IN
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
  chmod +x "$S/run.sh"
  timeout 3600 docker run --rm --init --network none --name "icd0108k-s5-$RUNNO" -e RETROGL_DEFER -e GLIDE3REC_FLAT -e FX_PROFILE -e RETROGL_TEST_WDEPTH -e RETROGL_TEST_WHITE \
      -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" -v "$S:/w" \
      "$IMAGE" /w/run.sh 2>&1 | tee "$S/run.log"
  # s4rat's ratio line too, where S4's arms ran
  case " $PARTS " in
    *" s4 "*) python3 -I "$HERE/tools/nv10s5_check.py" "$S" "$OUT/s4h/s4" || rc=1;;
    *) python3 -I "$HERE/tools/nv10s5_check.py" "$S" || rc=1;;
  esac
  ;;
esac
exit $rc
