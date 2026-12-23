#!/usr/bin/env bash
# nv10s3_wine.sh - check ICD 0.1.107-nv10's stage S3 (fork retro3dfx-gl, branch
# retro3dfx-0107-nv10: P1, A and P3/P5 drawn with programs of their own, P2 as
# 0.1.105's DOT3 pass with a white primary, the record of the texture palette)
# off the box, under Wine 8 (the local retro-wine:bookworm image), over a
# RECORDING fake glide3x (tools/glide3rec_gen.py; this script patches the
# generated copy: every palette download written to the dump by content and
# counted (stubrec_pals), the colour of every vertex of a draw written after it,
# and which call set each TMU's and the frame buffer's combine last - a
# classic grTexCombine / grColorCombine / grAlphaCombine or an Ext one - and
# which texture coordinates the vertex layout carries (ST0, ST1, Q0, Q1) on
# every draw line; grGet answers GR_VIEWPORT with the 640x480 screen).
#
# Arms (tools/nv10s3_probe.c unless said; N = GLIDE3REC_BOARD=napalm,
# IN = RETROGL_EMULATE=all, as S1's and S2's):
#
#   u1 r1 u1d r1d   S1's probe (tools/nv10_probe.c), plain, RETROGL_NV10 unset,
#                   over this build and over ICD 0.1.105 (r*), vertex / draw DOT3
#   u3 r3 u3d r3d   the S3 probe's ARB cases, unset, this build / 0.1.105
#   f3 f3d          the same with RETROGL_NV10=flat (advertised, never used)
#   s3v s3d         flat, --nv: the ARB cases, every S3 kind, the palette record
#                   (RETROGL_DOT3 vertex - the default - and draw)
#   s3vr s3dr       s3v and s3d with RETROGL_TNL_REUSE=1 and RETROGL_VBO=1 (the S3
#                   review, 2026-12-23: tnl/t_reuse.h reuses a draw's transformed
#                   positions across the NV kinds - every recorded draw must be
#                   s3v's / s3d's)
#
# and in <outdir>/d3pal (tools/glide3pal_gen.py's recorder, which hashes the
# palettes as the card holds them, and tools/d3pal_probe.c):
#
#   pu pud pf pfd   this build, unset / flat, vertex / draw
#   pr prd          ICD 0.1.105
#
#   bash voodoo-cleanroom/tools/nv10s3_wine.sh <icd.dll> <outdir> <ref 0.1.105 dll>
#
# The container is named nv10s2-s3-$NV10S3_RUN (default 1) and removed when it
# exits. NV10S3_ARMS="s3v ..." runs only those arms (a development aid: the
# checker then fails on every arm left out). Then tools/nv10s3_check.py (with
# tools/nv10s3_eval.c, built here for the host) decides. Exit 0 = every check
# passed. Proves nothing about a real board, speed or the picture.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
OUT="${2:-}"
REF="${3:-}"
RUNNO="${NV10S3_RUN:-1}"
[ -n "$ICD" ] && [ -f "$ICD" ] && [ -n "$OUT" ] && [ -f "$REF" ] || {
  echo "usage: $0 <icd.dll> <outdir> <reference 0.1.105 dll>"; exit 2; }
case "$RUNNO" in *[!0-9]*|'') echo "NV10S3_RUN must be a number"; exit 2;; esac
mkdir -p "$OUT" "$OUT/d3pal"
rm -f "$OUT"/*.out "$OUT"/*.icdlog "$OUT"/*.dump "$OUT"/results.txt "$OUT"/retrogl*.dll \
      "$OUT"/*.md5 "$OUT"/run.log "$OUT"/d3pal/*.out "$OUT"/d3pal/*.icdlog \
      "$OUT"/d3pal/retrogl*.dll
python3 -I "$HERE/tools/glide3rec_gen.py" "$ICD" "$OUT"
python3 -I - "$OUT" <<'PY'
import sys
from pathlib import Path
out = Path(sys.argv[1])
c = (out / "glide3rec.c").read_text()
REP = {}
# the dump file opened once, for the palette notes as well as snap()
REP["static unsigned pal[2][256];      /* GR_TEXTABLE_PALETTE (2), _6666_EXT (3) */\n"] = (
    "static FILE *dumpf;\n"
    "static int dump_init;\n"
    "static void dump_open(void)\n"
    "{\n"
    "   if (!dump_init) {\n"
    "      const char *e = getenv(\"GLIDE3REC_DUMP\");\n"
    "      dump_init = 1;\n"
    "      if (e && *e)\n"
    "         dumpf = fopen(e, \"w\");\n"
    "   }\n"
    "}\n"
    "static unsigned long npal2, npal3, dverts;\n"
    "void __cdecl stubrec_pals(unsigned long *n2, unsigned long *n3) { *n2 = npal2; *n3 = npal3; }\n"
    "static unsigned pal[2][256];      /* GR_TEXTABLE_PALETTE (2), _6666_EXT (3) */\n")
# which call set a combine last (the Napalm procs sit above the recorder)
REP["static void st_set(int fn, int key, int n, const int *a);\n"] = (
    "static void st_set(int fn, int key, int n, const int *a);\n"
    "/* which call set a combine last: 1 classic, 2 Ext ([tmu][0 colour, 1 alpha], fbi) */\n"
    "static int last_tmu[2][2], last_fbi[2];\n")
REP["   if ((type != 2 && type != 3) || !d)\n      return;\n"] = (
    "   if ((type != 2 && type != 3) || !d)\n      return;\n"
    "   if (type == 2) npal2++; else npal3++;\n")
REP["   x = fnv(pal[t], sizeof(pal[t]));\n"] = (
    "   dump_open();\n"
    "   if (dumpf) {\n"
    "      fprintf(dumpf, \"pal %d %d %d\", type, first, last);\n"
    "      for (i = 0; i < 256; i++)\n"
    "         fprintf(dumpf, \" %x\", pal[t][i]);\n"
    "      fprintf(dumpf, \"\\n\");\n"
    "   }\n"
    "   x = fnv(pal[t], sizeof(pal[t]));\n")
REP["   static FILE *dumpf;\n   static int init;\n   int i, k;\n   if (!init) {\n"
    "      const char *e = getenv(\"GLIDE3REC_DUMP\");\n      init = 1;\n"
    "      if (e && *e)\n         dumpf = fopen(e, \"w\");\n   }\n"] = (
    "   int i, k;\n   dump_open();\n")
REP["      fprintf(dumpf, st_full ? \" FULL\\n\" : \"\\n\");\n"] = (
    "      fprintf(dumpf, \" L%d%d%d%d%d%d\", last_tmu[0][0], last_tmu[0][1], last_tmu[1][0],\n"
    "              last_tmu[1][1], last_fbi[0], last_fbi[1]);\n"
    "      fprintf(dumpf, \" Y%d%d%d%d\", lay[0x40].on, lay[0x41].on, lay[0x50].on,\n"
    "              lay[0x51].on);\n"
    "      fprintf(dumpf, st_full ? \" FULL\\n\" : \"\\n\");\n")
# the colour of every vertex (PARGB, or the RGB and A floats as bits), at most
# 4096 per draw
REP["         mix((const char *) v + lay[p].off, lay[p].size);\n   }\n   nverts++;\n"] = (
    "         mix((const char *) v + lay[p].off, lay[p].size);\n   }\n   nverts++;\n"
    "   if (dumpf && dverts++ < 4096) {\n"
    "      static const int cp[] = { 0x30, 0x20, 0x10 };\n"
    "      int j, w;\n"
    "      fprintf(dumpf, \"v\");\n"
    "      for (i = 0; i < 3; i++)\n"
    "         if (lay[cp[i]].on) {\n"
    "            fprintf(dumpf, \" %x=\", cp[i]);\n"
    "            for (j = 0; j < lay[cp[i]].size / 4; j++) {\n"
    "               memcpy(&w, (const char *) v + lay[cp[i]].off + 4 * j, 4);\n"
    "               fprintf(dumpf, j ? \",%x\" : \"%x\", (unsigned) w);\n"
    "            }\n"
    "         }\n"
    "      fprintf(dumpf, \"\\n\");\n"
    "   }\n")
REP["   int w[3];\n   snap();\n"] = "   int w[3];\n   snap();\n   dverts = 0;\n"
REP["int __stdcall grTexCombine(int a0, int a1, int a2, int a3, int a4, int a5, int a6) { "] = (
    "int __stdcall grTexCombine(int a0, int a1, int a2, int a3, int a4, int a5, int a6) { "
    "if (a0 == 0 || a0 == 1) last_tmu[a0][0] = last_tmu[a0][1] = 1; ")
REP["static void __stdcall r_grTexColorCombineExt(int a0, int a1, int a2, int a3, int a4, int a5, "
    "int a6, int a7, int a8, int a9, int a10) { "] = (
    "static void __stdcall r_grTexColorCombineExt(int a0, int a1, int a2, int a3, int a4, int a5, "
    "int a6, int a7, int a8, int a9, int a10) { if (a0 == 0 || a0 == 1) last_tmu[a0][0] = 2; ")
REP["static void __stdcall r_grTexAlphaCombineExt(int a0, int a1, int a2, int a3, int a4, int a5, "
    "int a6, int a7, int a8, int a9, int a10) { "] = (
    "static void __stdcall r_grTexAlphaCombineExt(int a0, int a1, int a2, int a3, int a4, int a5, "
    "int a6, int a7, int a8, int a9, int a10) { if (a0 == 0 || a0 == 1) last_tmu[a0][1] = 2; ")
REP["int __stdcall grColorCombine(int a0, int a1, int a2, int a3, int a4) { "] = (
    "int __stdcall grColorCombine(int a0, int a1, int a2, int a3, int a4) { last_fbi[0] = 1; ")
REP["int __stdcall grAlphaCombine(int a0, int a1, int a2, int a3, int a4) { "] = (
    "int __stdcall grAlphaCombine(int a0, int a1, int a2, int a3, int a4) { last_fbi[1] = 1; ")
REP["static void __stdcall r_grColorCombineExt(int a0, int a1, int a2, int a3, int a4, int a5, "
    "int a6, int a7, int a8, int a9) { "] = (
    "static void __stdcall r_grColorCombineExt(int a0, int a1, int a2, int a3, int a4, int a5, "
    "int a6, int a7, int a8, int a9) { last_fbi[0] = 2; ")
REP["static void __stdcall r_grAlphaCombineExt(int a0, int a1, int a2, int a3, int a4, int a5, "
    "int a6, int a7, int a8, int a9) { "] = (
    "static void __stdcall r_grAlphaCombineExt(int a0, int a1, int a2, int a3, int a4, int a5, "
    "int a6, int a7, int a8, int a9) { last_fbi[1] = 2; ")
GET = ("unsigned __stdcall grGet(unsigned pname, unsigned plength, int *params)\n"
       "{\n   int v = 0;\n")
REP[GET] = (GET + "   if (pname == 0x26 && params && plength >= 16) {   /* GR_VIEWPORT */\n"
            "      params[0] = 0; params[1] = 0; params[2] = 640; params[3] = 480;\n"
            "      return 16;\n   }\n")
for old, new in REP.items():
    if c.count(old) != 1:
        sys.exit("nv10s3_wine: the generated recorder has %d copies of %r" % (c.count(old), old))
    c = c.replace(old, new)
# snap() runs before the vertices of its call: forward-declare what it uses
(out / "glide3rec.c").write_text(c)
d = (out / "glide3x.def").read_text()
if "stubrec_state" not in d or "stubrec_pals" in d:
    sys.exit("nv10s3_wine: unexpected glide3x.def")
(out / "glide3x.def").write_text(d.rstrip("\n") + "\n  stubrec_pals\n")
print("nv10s3_wine: recorder patched (palettes by content and counted, vertex colours, "
      "last combine call per unit, the layout's texture coordinates; GR_VIEWPORT "
      "answers 640x480)")
PY
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3rec.c" "$OUT/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/nv10_probe.exe" "$HERE/tools/nv10_probe.c" -lgdi32 -luser32
${CROSS}gcc -O1 -Wall -o "$OUT/nv10s3_probe.exe" "$HERE/tools/nv10s3_probe.c" -lgdi32 -luser32
python3 -I "$HERE/tools/glide3pal_gen.py" "$ICD" "$OUT/d3pal"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/d3pal/glide3x.dll" \
    "$OUT/d3pal/glide3pal.c" "$OUT/d3pal/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/d3pal/d3pal_probe.exe" "$HERE/tools/d3pal_probe.c" -lgdi32 -luser32
gcc -std=c11 -O1 -Wall -I "$ROOT/tests/native" -o "$OUT/nv10s3_eval" "$HERE/tools/nv10s3_eval.c" -lm
cp "$ICD" "$OUT/retrogl.dll"
cp "$REF" "$OUT/retrogl_ref.dll"
cp "$ICD" "$OUT/d3pal/retrogl.dll"
cp "$REF" "$OUT/d3pal/retrogl_ref.dll"
md5sum "$ICD" | cut -c1-32 > "$OUT/icd.md5"
md5sum "$REF" | cut -c1-32 > "$OUT/ref.md5"

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds the DLLs, the recording glide3x.dll, the probes
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
export DISPLAY=:7 WINEPREFIX=/tmp/wp7
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
want() {
  [ -z "$ARMS" ] && return 0
  case " $ARMS " in *" $1 "*) return 0;; esac
  return 1
}
run() {   # run <arm> <probe exe> <icd> "<probe args>" [VAR=value ...]
  arm=$1; exe=$2; dll=$3; parg=$4; shift 4
  want "$arm" || return 0
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  env "$@" GLIDE3REC_DUMP="Z:\\w\\$arm.dump" timeout 900 wine $exe $dll $parg \
      > "$arm.out" 2>/dev/null < /dev/null
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
}
pal() {   # pal <arm> <icd> [VAR=value ...]   (in /w/d3pal: glide3pal's recorder)
  arm=$1; dll=$2; shift 2
  want "$arm" || return 0
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  (cd /w/d3pal && env RETROGL_EMULATE=all "$@" timeout 300 wine d3pal_probe.exe $dll \
      > "$arm.out" 2>/dev/null < /dev/null)
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "/w/d3pal/$arm.icdlog" 2>/dev/null \
      || echo "(no retrogl.log)" > "/w/d3pal/$arm.icdlog"
}
P1=nv10_probe.exe
P3=nv10s3_probe.exe
N="GLIDE3REC_BOARD=napalm"
IN="RETROGL_EMULATE=all"
D="RETROGL_DOT3=draw"
run u1   $P1 retrogl.dll     "" $N $IN
run r1   $P1 retrogl_ref.dll "" $N $IN
run u1d  $P1 retrogl.dll     "" $N $IN $D
run r1d  $P1 retrogl_ref.dll "" $N $IN $D
run u3   $P3 retrogl.dll     "" $N $IN
run r3   $P3 retrogl_ref.dll "" $N $IN
run f3   $P3 retrogl.dll     "" $N $IN RETROGL_NV10=flat
run u3d  $P3 retrogl.dll     "" $N $IN $D
run r3d  $P3 retrogl_ref.dll "" $N $IN $D
run f3d  $P3 retrogl.dll     "" $N $IN $D RETROGL_NV10=flat
run s3v  $P3 retrogl.dll --nv $N $IN RETROGL_NV10=flat
run s3d  $P3 retrogl.dll --nv $N $IN $D RETROGL_NV10=flat
R="RETROGL_TNL_REUSE=1 RETROGL_VBO=1"
run s3vr $P3 retrogl.dll --nv $N $IN RETROGL_NV10=flat $R
run s3dr $P3 retrogl.dll --nv $N $IN $D RETROGL_NV10=flat $R
pal pu   retrogl.dll
pal pud  retrogl.dll     $D
pal pf   retrogl.dll     RETROGL_NV10=flat
pal pfd  retrogl.dll     $D RETROGL_NV10=flat
pal pr   retrogl_ref.dll
pal prd  retrogl_ref.dll $D
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 5400 docker run --rm --init --name "nv10s2-s3-$RUNNO" -e HOSTUID="$(id -u)" \
    -e HOSTGID="$(id -g)" -e ARMS="${NV10S3_ARMS:-}" -v "$OUT:/w" "$IMAGE" /w/run.sh 2>&1 \
    | tee "$OUT/run.log"

python3 -I "$HERE/tools/nv10s3_check.py" "$OUT"
