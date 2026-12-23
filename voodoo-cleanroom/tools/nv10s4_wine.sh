#!/usr/bin/env bash
# nv10s4_wine.sh - check ICD 0.1.107-nv10's stage S4 (fork retro3dfx-gl, branch
# retro3dfx-0107-nv10: P4, DOOM 3's specular pass, drawn in the flat mode with
# the true lobe - fxnvspec.h, fxnvsetup.h fxnv_p4_setup / fxnvSpecRenderStart)
# off the box, under Wine 8 (the local retro-wine:bookworm image), over two
# RECORDING fake glide3x builds (tools/glide3rec_gen.py):
#
#   <outdir>      S3's recorder exactly as tools/nv10s3_wine.sh patches it (its
#                 patch block is read out of that script here, not copied, so
#                 the two cannot drift), for S3's own arms, checked by S3's own
#                 tools/nv10s3_check.py - S3's results must still hold;
#   <outdir>/s4   the same plus S4's patches: every vertex's position, 1/w and
#                 texture coordinates (XY, Q, ST0, Q0, ST1, Q1 as float bits,
#                 a "w" line before its colour line) and every texture level
#                 downloaded (a "tex" line: TMU, LOD, aspect, format and an FNV
#                 of its texels, the texels themselves for ALPHA_8) - neither
#                 changes what the recorder hashes, so every CASE line's vertex
#                 and state hash is the one S3's recorder would print.
#
# Arms. S3's (tools/nv10s3_wine.sh, the same names and settings): u1 r1 u1d r1d,
# u3 r3 f3 u3d r3d f3d, s3v s3d s3vr s3dr, and the d3pal arms pu pud pf pfd pr
# prd. S4's (tools/nv10s4_probe.c, in <outdir>/s4; N = GLIDE3REC_BOARD=napalm,
# IN = RETROGL_EMULATE=all, D = RETROGL_DOT3=draw, R = RETROGL_TNL_REUSE=1
# RETROGL_VBO=1):
#
#   u4 r4 u4d r4d     unset, this build / ICD 0.1.105, vertex / draw DOT3
#   f4 f4d            RETROGL_NV10=flat, no combiner call
#   s4v s4d           flat, --nv: every case, P4 drawn with the lobe
#   s4vr s4dr         s4v s4d with R
#   s4on              RETROGL_NV10=1 (the flat mode's other name), --nv
#   s4rat s4fold s4nos   RETROGL_NV10=ratio / fold / nospec, --nv: P4 by S1's rule
#
#   bash voodoo-cleanroom/tools/nv10s4_wine.sh <icd.dll> <outdir> <ref 0.1.105 dll>
#
# The container is named nv10s4-wine-$NV10S4_RUN (default 1), runs with no
# network and is removed when it exits. NV10S4_ARMS="s4v ..." runs only those
# arms (a development aid: the checkers then fail on every arm left out).
# Then tools/nv10s3_check.py on <outdir> and tools/nv10s4_check.py on
# <outdir>/s4 (with tools/nv10s3_eval.c and tools/nv10s4_eval.c, built here for
# the host) decide. Exit 0 = both passed. Proves nothing about a real board,
# speed or the picture.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
OUT="${2:-}"
REF="${3:-}"
RUNNO="${NV10S4_RUN:-1}"
[ -n "$ICD" ] && [ -f "$ICD" ] && [ -n "$OUT" ] && [ -f "$REF" ] || {
  echo "usage: $0 <icd.dll> <outdir> <reference 0.1.105 dll>"; exit 2; }
case "$RUNNO" in *[!0-9]*|'') echo "NV10S4_RUN must be a number"; exit 2;; esac
mkdir -p "$OUT" "$OUT/d3pal" "$OUT/s4"
for d in "$OUT" "$OUT/d3pal" "$OUT/s4"; do
  rm -f "$d"/*.out "$d"/*.icdlog "$d"/*.dump "$d"/results.txt "$d"/retrogl*.dll "$d"/*.md5 \
        "$d"/run.log "$d"/eval_in.txt "$d"/eval_out.txt
done

# ---- S3's recorder, patched by nv10s3_wine.sh's own block ----
python3 -I "$HERE/tools/glide3rec_gen.py" "$ICD" "$OUT"
awk 'f && /^PY$/ { exit } f { print } /^python3 -I - "\$OUT" <<.PY.$/ { f = 1 }' \
    "$HERE/tools/nv10s3_wine.sh" > "$OUT/s3patch.py"
grep -q 'nv10s3_wine: recorder patched' "$OUT/s3patch.py" || {
  echo "nv10s4_wine: could not read nv10s3_wine.sh's patch block"; exit 2; }
python3 -I "$OUT/s3patch.py" "$OUT"

# ---- S4's recorder: S3's plus the vertices' coordinates and the texture levels ----
cp "$OUT/glide3rec.c" "$OUT/glide3x.def" "$OUT/s4/"
python3 -I - "$OUT/s4" <<'PY'
import sys
from pathlib import Path
out = Path(sys.argv[1])
c = (out / "glide3rec.c").read_text()
REP = {}
# a "w" line per vertex, before its colour line: XY, Q, ST0, Q0, ST1, Q1 as float bits (what the
# TMUs and the rasteriser take), the same 4096-per-draw cap as the colours; mix() is untouched
REP["   if (dumpf && dverts++ < 4096) {\n"] = (
    "   if (dumpf && dverts < 4096) {\n"
    "      static const int wp[] = { 0x01, 0x04, 0x40, 0x50, 0x41, 0x51 };\n"
    "      int wj, wk;\n"
    "      unsigned ww;\n"
    "      fprintf(dumpf, \"w\");\n"
    "      for (wj = 0; wj < 6; wj++)\n"
    "         if (lay[wp[wj]].on) {\n"
    "            fprintf(dumpf, \" %x=\", wp[wj]);\n"
    "            for (wk = 0; wk < lay[wp[wj]].size / 4; wk++) {\n"
    "               memcpy(&ww, (const char *) v + lay[wp[wj]].off + 4 * wk, 4);\n"
    "               fprintf(dumpf, wk ? \",%x\" : \"%x\", ww);\n"
    "            }\n"
    "         }\n"
    "      fprintf(dumpf, \"\\n\");\n"
    "   }\n"
    "   if (dumpf && dverts++ < 4096) {\n")
# every level downloaded: TMU, start address, this LOD, the largest, aspect, format, even/odd and
# an FNV-1a (64) of its texels; the texels themselves for ALPHA_8 (the lobe's format)
TEXF = ("static void tex_note(const char *tag, int tmu, int start, int lod, int large, int aspect,\n"
        "                     int fmt, int eo, const void *data, int t0, int t1)\n"
        "{\n"
        "   int w, hh, bpt, n, i;\n"
        "   const unsigned char *b = (const unsigned char *) data;\n"
        "   dump_open();\n"
        "   if (!dumpf)\n"
        "      return;\n"
        "   w = aspect >= 0 ? 1 << lod : (1 << lod) >> -aspect;\n"
        "   hh = aspect >= 0 ? (1 << lod) >> aspect : 1 << lod;\n"
        "   if (w < 1) w = 1;\n"
        "   if (hh < 1) hh = 1;\n"
        "   bpt = fmt < 8 ? 1 : fmt < 16 ? 2 : fmt == 0x12 ? 4 : 0;\n"
        "   if (t0 >= 0) {\n"
        "      b += (size_t) t0 * w * bpt;\n"
        "      hh = t1 - t0 + 1;\n"
        "   }\n"
        "   n = w * hh * bpt;\n"
        "   fprintf(dumpf, \"%s %d %x %d %d %d %x %d %d %d\", tag, tmu, (unsigned) start, lod,\n"
        "           large, aspect, (unsigned) fmt, eo, w, hh);\n"
        "   if (!data || !bpt || n <= 0) {\n"
        "      fprintf(dumpf, \" ?\\n\");\n"
        "      return;\n"
        "   }\n"
        "   {\n"
        "      unsigned long long x = fnv(b, n);\n"
        "      fprintf(dumpf, \" %08x%08x\", (unsigned) (x >> 32), (unsigned) x);\n"
        "   }\n"
        "   if (fmt == 2) {\n"
        "      fprintf(dumpf, \" \");\n"
        "      for (i = 0; i < n; i++)\n"
        "         fprintf(dumpf, \"%02x\", b[i]);\n"
        "   }\n"
        "   fprintf(dumpf, \"\\n\");\n"
        "}\n")
# which level each TMU reads from: every grTexSource as a "src" line (TMU, start address,
# even/odd, the info's small and large LOD, aspect and format), outside the hashed state
TEXF += ("static void src_note(int tmu, int start, int eo, const int *i)\n"
         "{\n"
         "   dump_open();\n"
         "   if (dumpf && i)\n"
         "      fprintf(dumpf, \"src %d %x %d %d %d %d %x\\n\", tmu, (unsigned) start, eo, i[0], i[1],\n"
         "              i[2], (unsigned) i[3]);\n"
         "}\n")
OLD1 = ("int __stdcall grTexDownloadMipMapLevel(int a0, int a1, int a2, int a3, int a4, int a5, "
        "int a6, int a7) { return 0; }\n")
REP[OLD1] = (TEXF +
             "int __stdcall grTexDownloadMipMapLevel(int a0, int a1, int a2, int a3, int a4, int a5, "
             "int a6, int a7) { tex_note(\"tex\", a0, a1, a2, a3, a4, a5, a6, (const void *) a7, "
             "-1, -1); return 0; }\n")
OLD3 = ("int __stdcall grTexSource(int a0, int a1, int a2, int a3) { const int *i = (const int *) a3; "
        "int a[5]; (void) a1; ")
REP[OLD3] = ("int __stdcall grTexSource(int a0, int a1, int a2, int a3) { const int *i = (const int *) a3; "
             "int a[5]; src_note(a0, a1, a2, i); ")
OLD2 = ("int __stdcall grTexDownloadMipMapLevelPartial(int a0, int a1, int a2, int a3, int a4, "
        "int a5, int a6, int a7, int a8, int a9) { return 0; }\n")
REP[OLD2] = ("int __stdcall grTexDownloadMipMapLevelPartial(int a0, int a1, int a2, int a3, int a4, "
             "int a5, int a6, int a7, int a8, int a9) { tex_note(\"texp\", a0, a1, a2, a3, a4, a5, "
             "a6, (const void *) a7, a8, a9); return 0; }\n")
for old, new in REP.items():
    if c.count(old) != 1:
        sys.exit("nv10s4_wine: the S3-patched recorder has %d copies of %r" % (c.count(old), old))
    c = c.replace(old, new)
(out / "glide3rec.c").write_text(c)
print("nv10s4_wine: S4 recorder patched (every vertex's XY, Q, ST0, Q0, ST1, Q1; every texture "
      "level downloaded, ALPHA_8 by content; every texture source)")
PY

${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3rec.c" "$OUT/glide3x.def"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/s4/glide3x.dll" \
    "$OUT/s4/glide3rec.c" "$OUT/s4/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/nv10_probe.exe" "$HERE/tools/nv10_probe.c" -lgdi32 -luser32
${CROSS}gcc -O1 -Wall -o "$OUT/nv10s3_probe.exe" "$HERE/tools/nv10s3_probe.c" -lgdi32 -luser32
${CROSS}gcc -O1 -Wall -o "$OUT/s4/nv10s4_probe.exe" "$HERE/tools/nv10s4_probe.c" -lgdi32 -luser32
python3 -I "$HERE/tools/glide3pal_gen.py" "$ICD" "$OUT/d3pal"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/d3pal/glide3x.dll" \
    "$OUT/d3pal/glide3pal.c" "$OUT/d3pal/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/d3pal/d3pal_probe.exe" "$HERE/tools/d3pal_probe.c" -lgdi32 -luser32
gcc -std=c11 -O1 -Wall -I "$ROOT/tests/native" -o "$OUT/nv10s3_eval" "$HERE/tools/nv10s3_eval.c" -lm
gcc -std=c11 -O1 -Wall -I "$ROOT/tests/native" -o "$OUT/s4/nv10s4_eval" "$HERE/tools/nv10s4_eval.c" -lm
for d in "$OUT" "$OUT/d3pal" "$OUT/s4"; do
  cp "$ICD" "$d/retrogl.dll"
  cp "$REF" "$d/retrogl_ref.dll"
done
for d in "$OUT" "$OUT/s4"; do
  md5sum "$ICD" | cut -c1-32 > "$d/icd.md5"
  md5sum "$REF" | cut -c1-32 > "$d/ref.md5"
done

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds S3's recorder and probes, /w/s4 S4's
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
run() {   # run <arm> <probe exe> <icd> "<probe args>" [VAR=value ...]   (in /w)
  arm=$1; exe=$2; dll=$3; parg=$4; shift 4
  want "$arm" || return 0
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  env "$@" GLIDE3REC_DUMP="Z:\\w\\$arm.dump" timeout 900 wine $exe $dll $parg \
      > "$arm.out" 2>/dev/null < /dev/null
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
}
s4() {    # s4 <arm> <icd> "<probe args>" [VAR=value ...]   (in /w/s4: S4's recorder)
  arm=$1; dll=$2; parg=$3; shift 3
  want "$arm" || return 0
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  (cd /w/s4 && env "$@" GLIDE3REC_DUMP="Z:\\w\\s4\\$arm.dump" timeout 900 wine nv10s4_probe.exe \
      $dll $parg > "$arm.out" 2>/dev/null < /dev/null)
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "/w/s4/$arm.icdlog" 2>/dev/null \
      || echo "(no retrogl.log)" > "/w/s4/$arm.icdlog"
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
R="RETROGL_TNL_REUSE=1 RETROGL_VBO=1"
# S3's arms, as nv10s3_wine.sh runs them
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
run s3vr $P3 retrogl.dll --nv $N $IN RETROGL_NV10=flat $R
run s3dr $P3 retrogl.dll --nv $N $IN $D RETROGL_NV10=flat $R
pal pu   retrogl.dll
pal pud  retrogl.dll     $D
pal pf   retrogl.dll     RETROGL_NV10=flat
pal pfd  retrogl.dll     $D RETROGL_NV10=flat
pal pr   retrogl_ref.dll
pal prd  retrogl_ref.dll $D
# S4's arms
s4 u4     retrogl.dll     "" $N $IN
s4 r4     retrogl_ref.dll "" $N $IN
s4 u4d    retrogl.dll     "" $N $IN $D
s4 r4d    retrogl_ref.dll "" $N $IN $D
s4 f4     retrogl.dll     "" $N $IN RETROGL_NV10=flat
s4 f4d    retrogl.dll     "" $N $IN $D RETROGL_NV10=flat
s4 s4v    retrogl.dll --nv $N $IN RETROGL_NV10=flat
s4 s4d    retrogl.dll --nv $N $IN $D RETROGL_NV10=flat
s4 s4vr   retrogl.dll --nv $N $IN RETROGL_NV10=flat $R
s4 s4dr   retrogl.dll --nv $N $IN $D RETROGL_NV10=flat $R
s4 s4on   retrogl.dll --nv $N $IN RETROGL_NV10=1
s4 s4rat  retrogl.dll --nv $N $IN RETROGL_NV10=ratio
s4 s4fold retrogl.dll --nv $N $IN RETROGL_NV10=fold
s4 s4nos  retrogl.dll --nv $N $IN RETROGL_NV10=nospec
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 7200 docker run --rm --init --network none --name "nv10s4-wine-$RUNNO" \
    -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" -e ARMS="${NV10S4_ARMS:-}" -v "$OUT:/w" \
    "$IMAGE" /w/run.sh 2>&1 | tee "$OUT/run.log"

rc=0
python3 -I "$HERE/tools/nv10s3_check.py" "$OUT" || rc=1
python3 -I "$HERE/tools/nv10s4_check.py" "$OUT/s4" || rc=1
exit $rc
