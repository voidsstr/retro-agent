#!/usr/bin/env bash
# nv10s2_wine.sh - check ICD 0.1.107-nv10's stage S2 (fork retro3dfx-gl, branch
# retro3dfx-0107-nv10: every draw under GL_NV_register_combiners classified by
# the matcher, fxnvmatch.h, and counted; RETROGL_NV10_TRACE) off the box, under
# Wine 8 (the local retro-wine:bookworm image), over a RECORDING fake glide3x
# (tools/glide3rec_gen.py; this script patches the generated copy: grLfbLock /
# grLfbReadRegion / grLfbUnlock are counted, a read answers 0xff bytes, a lock
# fails - so a software span is seen, and writes nothing - and grGet answers
# GR_VIEWPORT with the 640x480 screen the ICD opens).
#
# S1's probe (tools/nv10_probe.c) over this build, S1's arms and S1's proofs
# (tools/nv10_wine.sh: u f n1 non nratio nfold nnospec n0 noff nbad uo fo uc fc
# ud fd u3 f3, and r rf ro r3 over ICD 0.1.105), with S2's totals line, plus:
#
#   ut      u with RETROGL_NV10_TRACE set: nothing installed, no trace file
#   ft      f with RETROGL_NV10_TRACE: the 17 draws under combiners classified
#   fot     fo (installed, not advertised) with RETROGL_NV10_TRACE
#   s1f     f over S1's DLL: S2 draws exactly what S1 drew
#
# and tools/nv10s2_probe.c (S1's probe plus a log of every call the trace
# records, the S2 cases and an LFB control):
#
#   s2t     flat, in scope, --nv, traced: the trace lists exactly the calls the
#           probe made, each draw's kind / reason / action / bits are the ones
#           expected, the classifier cache, the totals = the trace's D lines
#   s2      the same untraced: tracing changes nothing
#   s2ot    flat, out of scope (installed, not advertised), --nv, traced
#   s2s1    s2 over S1's DLL: the same Glide streams (S2 draws nothing new)
#   s2u s2r plain (no combiner call), RETROGL_NV10 unset, over this build and
#           over ICD 0.1.105: the same streams, LFB use and C:\retrogl.log
#   s2bad   RETROGL_NV10_TRACE that cannot be opened: said so, nothing traced
#   s2cap   RETROGL_NV10_TRACE_MB=1 over many frames: cut at 1 MB, one T line
#
#   bash voodoo-cleanroom/tools/nv10s2_wine.sh <icd.dll> <outdir> <ref 0.1.105 dll> <S1 dll>
#
# The container is named nv10s2-s2-$NV10S2_RUN (default 1) and removed when it
# exits. NV10S2_ARMS="s2t ft ..." runs only those arms (a development aid: the
# checker then fails on every arm left out). Exit 0 = every check of tools/nv10s2_check.py passed. Proves nothing
# about a real board, speed or the picture; S2 draws no combiner program.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
OUT="${2:-}"
REF="${3:-}"
S1="${4:-}"
RUNNO="${NV10S2_RUN:-1}"
[ -n "$ICD" ] && [ -f "$ICD" ] && [ -n "$OUT" ] && [ -f "$REF" ] && [ -f "$S1" ] || {
  echo "usage: $0 <icd.dll> <outdir> <reference 0.1.105 dll> <S1 dll>"; exit 2; }
case "$RUNNO" in *[!0-9]*|'') echo "NV10S2_RUN must be a number"; exit 2;; esac
mkdir -p "$OUT"
rm -f "$OUT"/*.out "$OUT"/*.icdlog "$OUT"/*.dump "$OUT"/*.trace "$OUT"/results.txt \
      "$OUT"/retrogl*.dll "$OUT"/*.md5 "$OUT"/run.log
python3 -I "$HERE/tools/glide3rec_gen.py" "$ICD" "$OUT"

# the LFB counters and the screen size, in the GENERATED copy only (each stub
# replaced exactly once): the generated grGet writes params[0] only, so the
# ICD's FX_grSstScreenWidth/Height (grGet(GR_VIEWPORT), result[2] and [3])
# read stack garbage - "Voodoo Screen: 6811492x2" under MESA_FX_INFO - and
# swrast clipped every span of a software draw to that height: no software
# draw ever reached the LFB, so "no LFB use" proved nothing. GR_VIEWPORT
# (0x26) answers the 640x480 screen the ICD opens.
python3 -I - "$OUT" <<'PY'
import sys
from pathlib import Path
out = Path(sys.argv[1])
c = (out / "glide3rec.c").read_text()
STUBS = {
    "int __stdcall grLfbLock(int a0, int a1, int a2, int a3, int a4, int a5) { return 0; }":
        "int __stdcall grLfbLock(int a0, int a1, int a2, int a3, int a4, int a5)\n"
        "{ stubrec_nlock++; return 0; }",
    "int __stdcall grLfbReadRegion(int a0, int a1, int a2, int a3, int a4, int a5, int a6) "
    "{ return 0; }":
        "int __stdcall grLfbReadRegion(int a0, int a1, int a2, int a3, int a4, int a5, int a6)\n"
        "{\n"
        "   /* 0xff bytes, the same in every run: one row of n pixels of at most 4 bytes\n"
        "    * is all the ICD's span reads ask for */\n"
        "   unsigned char *d = (unsigned char *) a6;\n"
        "   long rows = a4 > 0 ? a4 : 0, row = (long) a3 * 4, stride = a5 > 0 ? a5 : row, i, k;\n"
        "   stubrec_nread++;\n"
        "   if (d && row > 0)\n"
        "      for (i = 0; i < rows; i++)\n"
        "         for (k = 0; k < row; k++)\n"
        "            d[i * stride + k] = 0xff;\n"
        "   return 0;\n"
        "}",
    "int __stdcall grLfbUnlock(int a0, int a1) { return 0; }":
        "int __stdcall grLfbUnlock(int a0, int a1) { stubrec_nunlock++; return 0; }\n"
        "void __cdecl stubrec_lfb(unsigned long *lk, unsigned long *rd, unsigned long *ul)\n"
        "{ *lk = stubrec_nlock; *rd = stubrec_nread; *ul = stubrec_nunlock; }",
}
GET = ("unsigned __stdcall grGet(unsigned pname, unsigned plength, int *params)\n"
       "{\n   int v = 0;\n")
STUBS[GET] = (GET + "   if (pname == 0x26 && params && plength >= 16) {   /* GR_VIEWPORT */\n"
              "      params[0] = 0; params[1] = 0; params[2] = 640; params[3] = 480;\n"
              "      return 16;\n   }\n")
for old, new in STUBS.items():
    if c.count(old) != 1:
        sys.exit("nv10s2_wine: the generated recorder has %d copies of %r" % (c.count(old), old))
    c = c.replace(old, new)
head = "static unsigned long stubrec_nlock, stubrec_nread, stubrec_nunlock;\n"
c = c.replace("#include <string.h>\n", "#include <string.h>\n" + head, 1)
if head not in c:
    sys.exit("nv10s2_wine: no #include <string.h> in the generated recorder")
(out / "glide3rec.c").write_text(c)
d = (out / "glide3x.def").read_text()
if "stubrec_state" not in d or "stubrec_lfb" in d:
    sys.exit("nv10s2_wine: unexpected glide3x.def")
(out / "glide3x.def").write_text(d.rstrip("\n") + "\n  stubrec_lfb\n")
print("nv10s2_wine: recorder patched (LFB lock / read / unlock counted, stubrec_lfb; "
      "GR_VIEWPORT answers 640x480)")
PY
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3rec.c" "$OUT/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/nv10_probe.exe" "$HERE/tools/nv10_probe.c" -lgdi32 -luser32
${CROSS}gcc -O1 -Wall -o "$OUT/nv10s2_probe.exe" "$HERE/tools/nv10s2_probe.c" -lgdi32 -luser32
cp "$ICD" "$OUT/retrogl.dll"
cp "$REF" "$OUT/retrogl_ref.dll"
cp "$S1" "$OUT/retrogl_s1.dll"
md5sum "$ICD" | cut -c1-32 > "$OUT/icd.md5"
md5sum "$REF" | cut -c1-32 > "$OUT/ref.md5"
md5sum "$S1" | cut -c1-32 > "$OUT/s1.md5"

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds the DLLs, the recording glide3x.dll, both probes
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
export DISPLAY=:7 WINEPREFIX=/tmp/wp7
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
run() {   # run <arm> <probe exe> <icd> "<probe args>" [VAR=value ...]
  arm=$1; exe=$2; dll=$3; parg=$4; shift 4
  if [ -n "$ARMS" ]; then
    case " $ARMS " in *" $arm "*) ;; *) return 0;; esac
  fi
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  env "$@" GLIDE3REC_DUMP="Z:\\w\\$arm.dump" timeout 600 wine $exe $dll $parg \
      > "$arm.out" 2>/dev/null < /dev/null
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
}
P1=nv10_probe.exe
P2=nv10s2_probe.exe
N="GLIDE3REC_BOARD=napalm"
IN="RETROGL_EMULATE=all"
# S1's probe, S1's arms
run u       $P1 retrogl.dll ""   $N $IN
run f       $P1 retrogl.dll --nv $N $IN RETROGL_NV10=flat
run n1      $P1 retrogl.dll --nv $N $IN RETROGL_NV10=1
run non     $P1 retrogl.dll --nv $N $IN RETROGL_NV10=on
run nratio  $P1 retrogl.dll --nv $N $IN RETROGL_NV10=ratio
run nfold   $P1 retrogl.dll --nv $N $IN RETROGL_NV10=fold
run nnospec $P1 retrogl.dll --nv $N $IN RETROGL_NV10=nospec
run n0      $P1 retrogl.dll ""   $N $IN RETROGL_NV10=0
run noff    $P1 retrogl.dll ""   $N $IN RETROGL_NV10=off
run nbad    $P1 retrogl.dll ""   $N $IN RETROGL_NV10=bogus
run uo      $P1 retrogl.dll ""   $N
run fo      $P1 retrogl.dll --nv $N RETROGL_NV10=flat
run uc      $P1 retrogl.dll ""   $N $IN RETROGL_CUBEMAP=0
run fc      $P1 retrogl.dll --nv $N $IN RETROGL_CUBEMAP=0 RETROGL_NV10=flat
run ud      $P1 retrogl.dll ""   $N $IN RETROGL_DOT3=0
run fd      $P1 retrogl.dll --nv $N $IN RETROGL_DOT3=0 RETROGL_NV10=flat
run u3      $P1 retrogl.dll ""   $IN
run f3      $P1 retrogl.dll --nv $IN RETROGL_NV10=flat
# S1's probe, traced
run ut      $P1 retrogl.dll ""   $N $IN "RETROGL_NV10_TRACE=Z:\\w\\ut.trace"
run ft      $P1 retrogl.dll --nv $N $IN RETROGL_NV10=flat "RETROGL_NV10_TRACE=Z:\\w\\ft.trace"
run fot     $P1 retrogl.dll --nv $N RETROGL_NV10=flat "RETROGL_NV10_TRACE=Z:\\w\\fot.trace"
# S1's probe over S1's DLL and over ICD 0.1.105
run s1f     $P1 retrogl_s1.dll --nv $N $IN RETROGL_NV10=flat
run r       $P1 retrogl_ref.dll "" $N $IN
run rf      $P1 retrogl_ref.dll "" $N $IN RETROGL_NV10=flat
run ro      $P1 retrogl_ref.dll "" $N
run r3      $P1 retrogl_ref.dll "" $IN
# the S2 probe
run s2t     $P2 retrogl.dll --nv $N $IN RETROGL_NV10=flat "RETROGL_NV10_TRACE=Z:\\w\\s2t.trace"
run s2      $P2 retrogl.dll --nv $N $IN RETROGL_NV10=flat
run s2ot    $P2 retrogl.dll --nv $N RETROGL_NV10=flat "RETROGL_NV10_TRACE=Z:\\w\\s2ot.trace"
run s2s1    $P2 retrogl_s1.dll --nv $N $IN RETROGL_NV10=flat
run s2u     $P2 retrogl.dll ""   $N $IN
run s2r     $P2 retrogl_ref.dll "" $N $IN
run s2bad   $P2 retrogl.dll --nv $N $IN RETROGL_NV10=flat "RETROGL_NV10_TRACE=Z:\\w\\nodir\\s2bad.trace"
run s2cap   $P2 retrogl.dll "--nv --frames 60" $N $IN RETROGL_NV10=flat \
            "RETROGL_NV10_TRACE=Z:\\w\\s2cap.trace" RETROGL_NV10_TRACE_MB=1
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 5400 docker run --rm --init --name "nv10s2-s2-$RUNNO" -e HOSTUID="$(id -u)" \
    -e HOSTGID="$(id -g)" -e ARMS="${NV10S2_ARMS:-}" -v "$OUT:/w" "$IMAGE" /w/run.sh 2>&1 \
    | tee "$OUT/run.log"

python3 -I "$HERE/tools/nv10s2_check.py" "$OUT"
