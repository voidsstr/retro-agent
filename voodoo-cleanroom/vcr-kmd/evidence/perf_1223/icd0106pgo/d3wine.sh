#!/bin/bash
# d3wine.sh - DOOM 3 1.3 demo1 under Wine 8 on an ICD 0.1.106 build over a RECORDING glide3x, for the
# PGO training run on the host and the call-stream equivalence of plain / LTO / PGO (clean-room lane,
# 2026-12-23). Host only: Docker, --network none; no fleet box, no share write.
#
#   d3wine.sh copy <workdir>                    the staged tree into <workdir>/d3 - tools/nv10s0e_d3wine.sh
#                                               copy, unchanged (every file md5-checked; base/doomkey's hash
#                                               is never written down)
#   d3wine.sh run <icd.dll> <workdir> <name> [pgo dir]
#
# A run:
# - checks the tree with tools/nv10s0e_d3wine.sh check (unchanged): a marked copy inside <workdir>;
# - generates the recorder from the ICD's own glide3x imports (tools/glide3rec_gen.py, patched as
#   tools/nv10s0e_d3wine.sh patches it: GR_VIEWPORT answers 640x480, LFB lock/read/unlock counted) and
#   adds, in this copy only:
#     * a per-frame line at every grBufferSwap (GLIDE3REC_FRAMES): the frame's own FNV-1a hashes of
#       the vertex stream (the vertex bytes of every enabled layout parameter + each call's kind, mode
#       and count - the recorder's h, reset per frame), of the effective state at each draw (sh, reset
#       per frame) and of every texture mip level downloaded (data bytes + tmu, address, lod, aspect,
#       format, evenOdd), with the frame's counts;
#     * GLIDE3REC_VDUMP / GLIDE3REC_VDUMP_FRAMES=<a>-<b>: every vertex word, in hex, of the frames a..b;
# - copies the ICD into the tree as opengl32.dll and the recorder as glide3x.dll, and runs DOOM3.exe
#   with the .124 bench's settings (scripts/benchmarks/v56k_bench.py Doom3: r_mode -1 + custom
#   640x480, r_swapInterval 0, com_machineSpec 0 + execMachineSpec, gfxInfo, timedemo demo1 usecache;
#   no r_renderer - the game picks ARB on 0.1.106, as on .124), r_fullscreen 0 (Xvfb cannot change
#   mode; the ICD takes its full-screen Glide path either way: FX_WINDOWED is opt-in), and the cfg
#   "wait 2300; vid_restart; wait 120; quit" (DOOM 3 1.3 under Wine hangs in a plain quit; after a
#   vid_restart it exits cleanly - perf_1222/icdnv10s2 run 71: rc 0 after 155 s);
# - [pgo dir]: a HOST directory that the Wine prefix sees as C:\pgo (a symlink drive_c/pgo -> the
#   mount), so the instrumented build's .gcda files, pgo_status.txt and thread_audit_*.txt land there
#   and a second run merges into the first run's files. RETROGL_PGO_EVERY passes through.
# D3W_CPUS=<n> runs the container with docker --cpus <n> (timing only: the same DLLs, tree and demo).
# Outputs in <workdir>/<name>/: frames.txt, run.txt, qconsole.log, retrogl.log, wine.out, gfxinfo.
# The CD key: copied by the container into its own prefix (gone with --rm), never printed. Delete the
# workdir when the runs are done. Container icdpgo-<name>. Our own code (MIT, as the ICD).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
VC="${HERE%/vcr-kmd/evidence/perf_1223/icd0106pgo}"
[ "$VC" != "$HERE" ] || { echo "refused: d3wine.sh must sit in vcr-kmd/evidence/perf_1223/icd0106pgo"; exit 2; }
HARNESS="$VC/tools/nv10s0e_d3wine.sh"
RECGEN="$VC/tools/glide3rec_gen.py"
CAND="$VC/build/cand-pgo"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine-gl:bookworm

inside_cand() {   # PATH -> 0 when the real path is inside build/cand-pgo
  local p; p="$(cd "$1" && pwd -P)" || return 1
  case "$p" in "$CAND"/?*) return 0;; *) return 1;; esac
}

if [ "${1:-}" = copy ]; then
  WORK="${2:-}"; [ -n "$WORK" ] || { echo "usage: $0 copy <workdir>"; exit 2; }
  mkdir -p "$WORK"; inside_cand "$WORK" || { echo "refused: the workdir must be inside $CAND"; exit 2; }
  exec "$HARNESS" copy "$WORK"
fi
[ "${1:-}" = run ] || { sed -n '2,12p' "$0"; exit 2; }
ICD="${2:-}"; WORK="${3:-}"; NAME="${4:-}"; PGO="${5:-}"
[ -f "$ICD" ] && [ -d "$WORK" ] && [ -n "$NAME" ] || { echo "usage: $0 run <icd.dll> <workdir> <name> [pgo dir]"; exit 2; }
case "$NAME" in *[!a-z0-9_-]*) echo "name: [a-z0-9_-]"; exit 2;; esac
inside_cand "$WORK" || { echo "refused: the workdir must be inside $CAND"; exit 2; }
WORK="$(cd "$WORK" && pwd -P)"
"$HARNESS" check "$WORK/d3" "$WORK" >/dev/null || { echo "refused: $WORK/d3 is not a checked copy (d3wine.sh copy $WORK)"; exit 2; }
TREE="$WORK/d3"
OUT="$WORK/$NAME"
[ -e "$OUT" ] && { echo "refused: $OUT exists (a run name is used once)"; exit 2; }
PREP="$(mktemp -d "$WORK/.prep-$NAME.XXXXXX")"   # the recorder is built here; OUT appears only after
if [ -n "$PGO" ]; then
  mkdir -p "$PGO"; inside_cand "$PGO" || { echo "refused: the pgo dir must be inside $CAND"; exit 2; }
  PGO="$(cd "$PGO" && pwd -P)"
fi

# ---- the recorder ------------------------------------------------------------------------------
python3 -I "$RECGEN" "$ICD" "$PREP" > "$PREP/gen.txt"
python3 -I - "$PREP" <<'PY'
import sys
from pathlib import Path
out = Path(sys.argv[1])
c = (out / "glide3rec.c").read_text()
def sub(old, new):
    global c
    if c.count(old) != 1:
        sys.exit("d3wine: the generated recorder has %d copies of %r" % (c.count(old), old[:70]))
    c = c.replace(old, new)
# 1. tools/nv10s0e_d3wine.sh's patches, verbatim: GR_VIEWPORT 640x480, LFB lock/read/unlock counted
sub("int __stdcall grLfbLock(int a0, int a1, int a2, int a3, int a4, int a5) { return 0; }",
    "int __stdcall grLfbLock(int a0, int a1, int a2, int a3, int a4, int a5)\n"
    "{ stubrec_nlock++; return 0; }")
sub("int __stdcall grLfbReadRegion(int a0, int a1, int a2, int a3, int a4, int a5, int a6) { return 0; }",
    "int __stdcall grLfbReadRegion(int a0, int a1, int a2, int a3, int a4, int a5, int a6)\n"
    "{\n"
    "   unsigned char *d = (unsigned char *) a6;\n"
    "   long rows = a4 > 0 ? a4 : 0, row = (long) a3 * 4, stride = a5 > 0 ? a5 : row, i, k;\n"
    "   stubrec_nread++;\n"
    "   if (d && row > 0)\n"
    "      for (i = 0; i < rows; i++)\n"
    "         for (k = 0; k < row; k++)\n"
    "            d[i * stride + k] = 0xff;\n"
    "   return 0;\n"
    "}")
sub("int __stdcall grLfbUnlock(int a0, int a1) { return 0; }",
    "int __stdcall grLfbUnlock(int a0, int a1) { stubrec_nunlock++; return 0; }\n"
    "void __cdecl stubrec_lfb(unsigned long *lk, unsigned long *rd, unsigned long *ul)\n"
    "{ *lk = stubrec_nlock; *rd = stubrec_nread; *ul = stubrec_nunlock; }")
GET = "unsigned __stdcall grGet(unsigned pname, unsigned plength, int *params)\n{\n   int v = 0;\n"
sub(GET, GET + "   if (pname == 0x26 && params && plength >= 16) {   /* GR_VIEWPORT */\n"
               "      params[0] = 0; params[1] = 0; params[2] = 640; params[3] = 480;\n"
               "      return 16;\n   }\n")
head = "static unsigned long stubrec_nlock, stubrec_nread, stubrec_nunlock;\n"
sub("#include <string.h>\n", "#include <string.h>\n" + head)
# 2. per-frame hashes: fh follows h, fsh follows sh, both reset at every swap
sub("   while (n--) { h ^= *b++; h *= 1099511628211ULL; }\n",
    "   while (n--) { h ^= *b; h *= 1099511628211ULL; fh ^= *b++; fh *= 1099511628211ULL; }\n")
sub("   while (n--) { sh ^= *b++; sh *= 1099511628211ULL; }\n",
    "   while (n--) { sh ^= *b; sh *= 1099511628211ULL; fsh ^= *b++; fsh *= 1099511628211ULL; }\n")
# 3. the vertex dump: every enabled parameter's words of every vertex of frames a..b
sub("      if (lay[p].on)\n         mix((const char *) v + lay[p].off, lay[p].size);\n",
    "      if (lay[p].on) {\n"
    "         mix((const char *) v + lay[p].off, lay[p].size);\n"
    "         if (vd_on) {\n"
    "            const unsigned *w = (const unsigned *) ((const char *) v + lay[p].off);\n"
    "            int k;\n"
    "            fprintf(vdumpf, \" %x:\", p);\n"
    "            for (k = 0; k < lay[p].size / 4; k++)\n"
    "               fprintf(vdumpf, k ? \",%08x\" : \"%08x\", w[k]);\n"
    "         }\n"
    "      }\n")
sub("   nverts++;\n}\n",
    "   if (vd_on)\n      fprintf(vdumpf, \"\\n\");\n   nverts++;\n}\n")
sub("   w[0] = kind; w[1] = mode; w[2] = count;\n   mix(w, sizeof(w));\n",
    "   w[0] = kind; w[1] = mode; w[2] = count;\n   mix(w, sizeof(w));\n"
    "   if (vd_on) {\n"
    "      int i, k;\n"
    "      fprintf(vdumpf, \"C %lu %lu %d %d %d\\nS\", fr + 1, ncalls, kind, mode, count);\n"
    "      for (i = 0; i < nst; i++) {\n"
    "         fprintf(vdumpf, \" %d/%d:\", st[i].fn, st[i].key);\n"
    "         for (k = 0; k < st[i].n; k++)\n"
    "            fprintf(vdumpf, k ? \",%x\" : \"%x\", (unsigned) st[i].a[k]);\n"
    "      }\n"
    "      fprintf(vdumpf, st_full ? \" FULL\\n\" : \"\\n\");\n"
    "   }\n")
# 4. the texture downloads: the data bytes of every level, and the arguments
TEXSIZE = r'''
static unsigned long long fh = 1469598103934665603ULL, fsh = 1469598103934665603ULL,
                          fth = 1469598103934665603ULL;
static unsigned long fr, ftex, ftexb, fpart, fcmp, vd_a, vd_b, vd_on;
static FILE *vdumpf;
static unsigned long tex_bytes(int lod, int aspect, int fmt, int *ok)
{
   unsigned long big = 1UL << (lod & 15), w = big, hh = big;
   *ok = 1;
   if (aspect > 0) hh = big >> aspect; else if (aspect < 0) w = big >> -aspect;
   if (!w) w = 1;
   if (!hh) hh = 1;
   if (fmt >= 0 && fmt <= 0x7) return w * hh;
   if (fmt >= 0x8 && fmt <= 0xf) return w * hh * 2;
   switch (fmt) {
   case 0x12: case 0x15: return w * hh * 4;              /* ARGB_8888, AYUV_444 */
   case 0x13: case 0x14: return w * hh * 2;              /* YUYV, UYVY */
   case 0x11: return ((w + 7) / 8) * ((hh + 3) / 4) * 16; /* FXT1: 8x4 blocks of 16 bytes */
   case 0x16: return ((w + 3) / 4) * ((hh + 3) / 4) * 8;  /* DXT1 */
   case 0x17: case 0x18: case 0x19: case 0x1a: return ((w + 3) / 4) * ((hh + 3) / 4) * 16;
   }
   *ok = 0;
   return 0;
}
static void tmix(const void *p, unsigned long n)
{
   const unsigned char *b = (const unsigned char *) p;
   while (n--) { fth ^= *b++; fth *= 1099511628211ULL; }
}
'''
sub("/* ---- the recorder ---- */\n", "/* ---- the recorder ---- */\n" + TEXSIZE)
sub("int __stdcall grTexDownloadMipMapLevel(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7) { return 0; }",
    "int __stdcall grTexDownloadMipMapLevel(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7)\n"
    "{\n"
    "   int a[7] = {a0, a1, a2, a3, a4, a5, a6}, ok;\n"
    "   unsigned long n = tex_bytes(a2, a4, a5, &ok);\n"
    "   tmix(a, sizeof(a));\n"
    "   if (ok && a7) { tmix((const void *) a7, n); ftexb += n; } else fcmp++;\n"
    "   ftex++;\n"
    "   return 0;\n"
    "}")
sub("int __stdcall grTexDownloadMipMapLevelPartial(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7, int a8, int a9) { return 0; }",
    "int __stdcall grTexDownloadMipMapLevelPartial(int a0, int a1, int a2, int a3, int a4, int a5, int a6, int a7, int a8, int a9)\n"
    "{\n"
    "   int a[9] = {a0, a1, a2, a3, a4, a5, a6, a8, a9}, ok;\n"
    "   unsigned long big = 1UL << (a2 & 15), w = a4 < 0 ? big >> -a4 : big, n;\n"
    "   tmix(a, sizeof(a));\n"
    "   tex_bytes(a2, a4, a5, &ok);\n"
    "   if (!w) w = 1;\n"
    "   /* rows a8..a9 of an uncompressed level; data = the first of them (or the level: either way\n"
    "      inside it) - a compressed partial download is counted, not hashed */\n"
    "   n = a5 <= 0x7 ? 1 : a5 <= 0xf ? 2 : (a5 == 0x13 || a5 == 0x14) ? 2 : (a5 == 0x12 || a5 == 0x15) ? 4 : 0;\n"
    "   if (ok && a7 && n && a9 >= a8) {\n"
    "      n *= (unsigned long) (a9 - a8 + 1) * w;\n"
    "      tmix((const void *) a7, n); ftexb += n;\n"
    "   } else fcmp++;\n"
    "   fpart++;\n"
    "   return 0;\n"
    "}")
# 5. the frame line at every swap
sub("int __stdcall grBufferSwap(int a0) { return 0; }",
    "int __stdcall grBufferSwap(int a0)\n"
    "{\n"
    "   static FILE *ff;\n"
    "   static int init;\n"
    "   static unsigned long pv, pc, pd;\n"
    "   (void) a0;\n"
    "   if (!init) {\n"
    "      const char *e = getenv(\"GLIDE3REC_FRAMES\");\n"
    "      init = 1;\n"
    "      if (e && *e) ff = fopen(e, \"w\");\n"
    "   }\n"
    "   fr++;\n"
    "   if (ff) {\n"
    "      fprintf(ff, \"F %lu v %lu c %lu d %lu t %lu tb %lu tp %lu tu %lu %016llx %016llx %016llx\\n\",\n"
    "              fr, nverts - pv, ncalls - pc, ndraws - pd, ftex, ftexb, fpart, fcmp, fh, fsh, fth);\n"
    "      fflush(ff);\n"
    "   }\n"
    "   pv = nverts; pc = ncalls; pd = ndraws;\n"
    "   fh = fsh = fth = 1469598103934665603ULL;\n"
    "   ftex = ftexb = fpart = fcmp = 0;\n"
    "   if (vdumpf) vd_on = fr + 1 >= vd_a && fr + 1 <= vd_b;\n"
    "   return 0;\n"
    "}\n"
    "static void __attribute__((constructor)) vdump_init(void)\n"
    "{\n"
    "   const char *e = getenv(\"GLIDE3REC_VDUMP\"), *r = getenv(\"GLIDE3REC_VDUMP_FRAMES\");\n"
    "   if (e && *e && r && sscanf(r, \"%lu-%lu\", &vd_a, &vd_b) == 2 && (vdumpf = fopen(e, \"w\")))\n"
    "      vd_on = vd_a <= 1 && vd_b >= 1;\n"
    "}")
(out / "glide3rec.c").write_text(c)
d = (out / "glide3x.def").read_text()
if "stubrec_state" not in d or "stubrec_lfb" in d:
    sys.exit("d3wine: unexpected glide3x.def")
(out / "glide3x.def").write_text(d.rstrip("\n") + "\n  stubrec_lfb\n")
PY
# built from inside PREP with a constant -o string: mingw ld derives a DLL's ImageBase from the literal
# -o path (auto image base), so "-o $PREP/glide3x.dll" from a random mktemp dir gave every run's
# recorder a different base and different bytes (measured: 5 runs, 5 bases). Same source, same bytes now.
( cd "$PREP" && SOURCE_DATE_EPOCH=1798009680 ${CROSS}gcc -shared -static-libgcc -O1 -Wall -Wno-unused-parameter -Werror \
    -o glide3x.dll glide3rec.c glide3x.def )
# the prefix has no mingw runtime: the recorder may import only what every Windows has
dlls="$(${CROSS}objdump -p "$PREP/glide3x.dll" | awk '/DLL Name:/ {print tolower($3)}' | sort -u | tr '\n' ' ')"
[ "$dlls" = "kernel32.dll msvcrt.dll " ] || { echo "refused: the recorder imports $dlls"; exit 1; }
mkdir "$OUT"
mv "$PREP" "$OUT/rec"
cp "$ICD" "$TREE/opengl32.dll"
cp "$OUT/rec/glide3x.dll" "$TREE/glide3x.dll"
{
  echo "icd $(md5sum < "$ICD" | cut -c1-32) $(stat -c %s "$ICD") $ICD"
  echo "opengl32.dll in the tree $(md5sum < "$TREE/opengl32.dll" | cut -c1-32)"
  echo "glide3x.dll (recorder) $(md5sum < "$OUT/rec/glide3x.dll" | cut -c1-32), source $(md5sum < "$OUT/rec/glide3rec.c" | cut -c1-32)"
  echo "DOOM3.exe $(md5sum < "$TREE/DOOM3.exe" | cut -c1-32)"
  echo "image $IMAGE $(docker image inspect -f '{{.Id}}' "$IMAGE" | cut -c8-19), container icdpgo-$NAME"
  echo "pgo dir ${PGO:-(none)}, RETROGL_PGO_EVERY ${RETROGL_PGO_EVERY:-(unset)}, vdump ${D3W_VDUMP:-(none)}"
  echo "demo ${D3W_DEMO:-+timedemo demo1 usecache}"
} > "$OUT/run.txt"

cat > "$OUT/run.sh" <<'EOS'
#!/bin/bash
# d3wine.sh's container half (written by it). /d3 = the local Doom3 tree, /o = the run's folder.
export WINEDEBUG=-all HOME=/tmp/home
export WINEDLLOVERRIDES="opengl32=n,b;mscoree,mshtml="
export GLIDE3REC_BOARD=napalm GLIDE3REC_FRAMES='Z:\o\frames.txt'
[ -n "$PGOEVERY" ] && export RETROGL_PGO_EVERY=$PGOEVERY
if [ -n "$VDUMP" ]; then export GLIDE3REC_VDUMP='Z:\o\vdump.txt' GLIDE3REC_VDUMP_FRAMES=$VDUMP; fi
mkdir -p /tmp/home
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?" >> /o/run.txt
C=$WINEPREFIX/drive_c
[ -d /pgo ] && ln -s /pgo $C/pgo
S=$C/d3save/base
mkdir -p $S
cp /d3/base/doomkey $S/doomkey
printf 'wait 2300\nvid_restart\nwait 120\nquit\n' > $S/pgo.cfg
cd /d3
t0=$(date +%s)
wine DOOM3.exe +set fs_basepath 'Z:\d3' +set fs_savepath 'C:\d3save' +set fs_cdpath '' \
  +set logFile 2 +set r_mode -1 +set r_customWidth 640 +set r_customHeight 480 \
  +set r_fullscreen 0 +set r_swapInterval 0 \
  +set com_machineSpec 0 +execMachineSpec +gfxInfo $DEMOARGS +exec pgo.cfg > /o/wine.out 2>&1 &
WPID=$!
st="?"; tq=0
while :; do
  sleep 5
  el=$(( $(date +%s) - t0 ))
  if ! kill -0 $WPID 2>/dev/null; then wait $WPID; st="exited rc=$? after ${el}s"; break; fi
  if [ $tq = 0 ] && grep -q "frames rendered in" $S/qconsole.log 2>/dev/null; then tq=$el; fi
  if [ $tq != 0 ] && [ $((el - tq)) -gt "$QUITWAIT" ]; then
    kill -9 $WPID 2>/dev/null
    st="HUNG AT QUIT: still running $((el - tq))s after the demo's timing line (t=${el}s) - killed"; break
  fi
  if [ $el -gt "$LIMIT" ]; then kill -9 $WPID 2>/dev/null; st="TIMEOUT after ${el}s - killed"; break; fi
done
k=0
while pgrep -f "DOOM3.ex[e]" >/dev/null && [ $k -lt 120 ]; do sleep 1; k=$((k+1)); done
pgrep -f "DOOM3.ex[e]" >/dev/null && st="$st; DOOM3.exe STILL RUNNING ${k}s later"
echo "doom3: $st" >> /o/run.txt
cp $S/qconsole.log /o/ 2>/dev/null || echo "(no qconsole.log)" >> /o/run.txt
cp $C/retrogl.log /o/ 2>/dev/null || echo "(no C:\\retrogl.log)" >> /o/run.txt
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /o
[ -d /pgo ] && chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /pgo
exit 0
EOS
chmod +x "$OUT/run.sh"
PGOARGS=()
[ -n "$PGO" ] && PGOARGS=(-v "$PGO:/pgo")
# D3W_CPUS=<n>: docker --cpus, to change the game's timing (and nothing else) for a variance test
if [ -n "${D3W_CPUS:-}" ]; then
  [[ "$D3W_CPUS" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "D3W_CPUS: a number of CPUs"; exit 2; }
  PGOARGS+=(--cpus "$D3W_CPUS")
  echo "docker --cpus $D3W_CPUS" >> "$OUT/run.txt"
fi
t0=$(date +%s)
docker run --rm --init --network none --name "icdpgo-$NAME" \
  -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" -e QUITWAIT="${D3W_QUITWAIT:-300}" -e LIMIT="${D3W_LIMIT:-5400}" \
  -e PGOEVERY="${RETROGL_PGO_EVERY:-}" -e VDUMP="${D3W_VDUMP:-}" -e DEMOARGS="${D3W_DEMO:-+timedemo demo1 usecache}" \
  -v "$TREE:/d3" -v "$OUT:/o" "${PGOARGS[@]}" "$IMAGE" /o/run.sh
echo "wall $(( $(date +%s) - t0 )) s (container)" >> "$OUT/run.txt"
grep -h "frames rendered in" "$OUT/qconsole.log" >> "$OUT/run.txt" 2>/dev/null || true
echo "frames logged: $(grep -c '^F ' "$OUT/frames.txt" 2>/dev/null || echo 0)" >> "$OUT/run.txt"
cat "$OUT/run.txt"
