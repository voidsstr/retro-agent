#!/bin/bash
# nv10s0e_d3wine.sh - NV10 stage S0e, the live fixture (clean-room lane, ICD 0.1.107-nv10).
#
# DOOM 3 (the staged tree's DOOM3.exe: 1.3 or 1.3.1, the two builds in EXES below) plays demo1 under
# Wine 8 on OUR ICD over the recording fake glide3x (tools/glide3rec_gen.py, patched exactly as
# tools/nv10s2_wine.sh patches it: GR_VIEWPORT answers 640x480, LFB lock/read/unlock counted), with
# RETROGL_NV10=flat and RETROGL_NV10_TRACE, and +set r_renderer nv10 +set image_useNormalCompression 1
# on facesky's command line (perf_1217/d3ref/harness/run_ref.sh: 640x480 windowed, r_swapInterval 0,
# r_useVertexBuffers 0, com_machineSpec 0 + execMachineSpec, logFile 2, gfxInfo).
#
#   nv10s0e_d3wine.sh copy <workdir> [staged tree]
#   nv10s0e_d3wine.sh check <workdir>/d3 <workdir>
#   nv10s0e_d3wine.sh <icd.dll> <workdir>/d3 <workdir> <run no> [frames] [trace MB]
#
# - copy: DOOM3.exe, version.inf and the files of base\ from the staged tree (default
#   /mnt/retro-share/Files/Games-Library/Doom3, read only) to <workdir>/d3, after a free-space
#   check; every file md5-equal to its source (<workdir>/tree_md5.txt: base/doomkey's hash is not
#   written down, DOOM3.exe's line names its version), then the marker <workdir>/d3/NV10S0E_TREE,
#   whose first line names the workdir.
#   A copy that fails is deleted. base/doomkey is the CD key file: never print it, and delete the
#   workdir when the runs are done.
# - EXES: copy, check and a run take a DOOM3.exe whose md5 is one of these two, and refuse any
#   other exe before anything is written. run.txt and tree_md5.txt name the version.
#     1.3    7cd77c22b38c223ef1047083e374875a  5,832,704 B  the library's until 2026-12-23
#     1.3.1  aeb70394c2fb93a8d16b727c66fcaf38  5,836,800 B  the library's since 2026-12-23 (a748a8b3)
#   No copy of the 1.3 exe is left on the host or the share, but a workdir copied from it still
#   runs. tools/nvxref.py KNOWN_EXES holds the same two builds (test_nv10_trace.py checks it).
# - THE TREE: a run changes it (it copies the ICD and the recorder in, or removes them for the
#   mesa arm) and mounts it read-write into a root container, so a run, and check, accept only a
#   copy made by "copy" for this workdir: inside <workdir> (symlinks resolved), with the marker
#   naming <workdir>. Any other tree - a share path, another session's copy - is refused before
#   anything is written (S0e review F5).
# - The ICD is loaded AS opengl32.dll: DOOM3.exe IMPORTS all 352 of its gl*/wgl* functions from
#   OPENGL32.dll (r_glDriver only makes it LoadLibrary a DLL, perf_1217/d3ref/harness/d3noq.c), so
#   the ICD is copied into the tree as opengl32.dll and the recorder as glide3x.dll - the
#   application directory comes first in the DLL search - and WINEDLLOVERRIDES opengl32=n,b makes
#   Wine take that native one. Wine's gdi32 ChoosePixelFormat / SetPixelFormat / SwapBuffers reach
#   the opengl32.dll already loaded, i.e. ours; the ICD's own log shows it.
# - The tree must be a LOCAL copy, checked by md5 (a run that read the tree from the NAS died on
#   "Couldn't reopen Z:\d3\base\pak001.pk4", perf_1217/d3ref). Refused under /mnt and /run/user.
# - frames: demo frames before a clean quit (a cfg of "wait <frames>" then "quit"); 0 =
#   "timeDemoQuit demo1" (DOOM3.exe's help: "times a demo and quits"). A clean quit destroys the GL
#   context, which writes the ICD's "nv10 totals" line and the trace's "X destroy" record and
#   flushes the trace; a run ended by wineserver -k has neither.
# - trace MB: RETROGL_NV10_TRACE_MB (1..4000, default 256); the trace ends with a T line there.
# - The CD key: DOOM 3 reads <fs_savepath>/base/doomkey; the container copies it from the tree
#   into its own Wine prefix, which goes with the container (--rm). Nothing here prints it, and
#   nothing is written outside <workdir>: copy writes d3/ and tree_md5.txt, a run rec/, run<no>/
#   and the tree's two DLLs.
# - NV10S0E_ARM=mesa: the CONTROL arm - no ICD and no recorder in the tree, no override, Wine's
#   own opengl32 on the image's Mesa llvmpipe, +set r_renderer arb, no RETROGL_* variable; the
#   same command line and cfg otherwise. NV10S0E_CFG replaces the cfg: its ';'-separated commands,
#   one per line (e.g. "wait 100;vid_restart;wait 30;quit"). DOOM 3 1.3 under Wine 8 HANGS in its
#   quit (both arms, measured: S0e's run 1 on the ICD, run 2 on Mesa; 1.3.1 not measured), so a run that must have the totals
#   line ends its cfg with vid_restart, which destroys the GL context (fxnvDestroy writes the totals
#   and flushes the trace), before the quit. NV10S0E_QUITWAIT: seconds after the demo's timing line
#   before a process still running is declared hung, its threads' backtraces saved and killed (90).
# - Container nv10s2-s0e-<run no>, image retro-wine-gl:bookworm (perf_1217/d3ref/harness/Dockerfile),
#   --network none. Outputs in <workdir>/run<no>/: nv10.trace, retrogl.log (C:\retrogl.log),
#   qconsole.log, wine.out, run.txt (exit, timing). No fleet box is touched.
# Our own code (MIT, as the ICD).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine-gl:bookworm
MARKER=NV10S0E_TREE
exe_version() {   # FILE -> the DOOM 3 version of a known DOOM3.exe (EXES above); nothing for any other
  case "$(md5sum < "$1" | cut -c1-32)" in
    7cd77c22b38c223ef1047083e374875a) echo 1.3;;
    aeb70394c2fb93a8d16b727c66fcaf38) echo 1.3.1;;
  esac
}
need_known_exe() {   # FILE -> sets VER, or exits 2 naming the file's md5
  [ -f "$1" ] || { echo "refused: no $1"; exit 2; }
  VER=$(exe_version "$1")
  [ -n "$VER" ] || {
    echo "refused: $1 is not a DOOM 3 exe this harness knows (md5 $(md5sum < "$1" | cut -c1-32); it takes 1.3's 7cd77c22b38c223ef1047083e374875a or 1.3.1's aeb70394c2fb93a8d16b727c66fcaf38)"
    exit 2; }
}

# ---- copy: the staged tree to <workdir>/d3, every file checked, the marker last ----------------
if [ "${1:-}" = copy ]; then
  WORK="${2:-}"; SRC="${3:-/mnt/retro-share/Files/Games-Library/Doom3}"
  [ -n "$WORK" ] && [ -d "$SRC" ] || { echo "usage: $0 copy <workdir> [staged tree]"; exit 2; }
  mkdir -p "$WORK"
  WORK="$(cd "$WORK" && pwd -P)"
  DST="$WORK/d3"
  if [ -e "$DST" ] || [ -L "$DST" ]; then
    echo "refused: $DST exists (delete it, or copy into another workdir)"; exit 2; fi
  need_known_exe "$SRC/DOOM3.exe"
  [ -f "$SRC/base/doomkey" ] || { echo "refused: no base/doomkey in $SRC"; exit 2; }
  FILES="DOOM3.exe version.inf $(cd "$SRC" && find base -maxdepth 1 -type f | sort | tr '\n' ' ')"
  need=$(cd "$SRC" && du -ck $FILES | tail -1 | cut -f1)
  have=$(df -Pk "$WORK" | awk 'NR == 2 {print $4}')
  [ "$have" -gt $((need + 1048576)) ] || {
    echo "refused: $WORK has $have KB free; the copy needs $need KB and the run 1 GB more"; exit 2; }
  failcopy() { rm -rf "$DST" "$WORK/tree_md5.txt"; echo "COPY FAILED: $1 - the partial copy was deleted"; exit 1; }
  mkdir -p "$DST/base"
  : > "$WORK/tree_md5.txt"
  for f in $FILES; do
    cp "$SRC/$f" "$DST/$f" 2>/dev/null || failcopy "$f could not be copied"
    a=$(md5sum < "$SRC/$f" | cut -c1-32) || failcopy "$f could not be read back from $SRC"
    b=$(md5sum < "$DST/$f" | cut -c1-32) || failcopy "$f could not be read back from $DST"
    [ "$a" = "$b" ] || failcopy "$f differs from $SRC/$f"
    if [ "$f" = base/doomkey ]; then
      printf '%-34s %s (equal to the source)\n' '(not recorded)' "$f" >> "$WORK/tree_md5.txt"
    elif [ "$f" = DOOM3.exe ]; then
      [ "$(exe_version "$DST/$f")" = "$VER" ] || failcopy "$f changed while it was copied (it is not DOOM 3 $VER's now)"
      printf '%s   %s (equal to the source; DOOM 3 %s)\n' "$a" "$f" "$VER" >> "$WORK/tree_md5.txt"
    else
      printf '%s   %s (equal to the source)\n' "$a" "$f" >> "$WORK/tree_md5.txt"
    fi
  done
  {
    echo "nv10s0e copy for workdir $WORK"
    echo "made by $(basename "$0") copy on $(date -u '+%Y-%m-%d %H:%M:%S UTC') from $SRC: $(echo $FILES | wc -w) files, each md5-equal to its source (../tree_md5.txt)."
    echo "A run changes this tree's opengl32.dll and glide3x.dll. base/doomkey is the CD key file: delete the workdir when the runs are done."
  } > "$DST/$MARKER"
  echo "nv10s0e: copied $(echo $FILES | wc -w) files to $DST, each equal to its source; marker $MARKER written; DOOM3.exe is DOOM 3 $VER's"
  exit 0
fi

# ---- the tree a run or check accepts: a marked copy inside its workdir --------------------------
check_tree() {   # TREE WORK -> sets TREE and WORK to their real paths, or exits 2
  [ -d "$WORK" ] || { echo "refused: no workdir $WORK (make the tree with: $0 copy <workdir>)"; exit 2; }
  WORK="$(cd "$WORK" && pwd -P)"
  TREE="$(cd "$TREE" && pwd -P)"
  case "$TREE" in /mnt/*|/run/user/*) echo "refused: $TREE is not a local copy"; exit 2;; esac
  case "$TREE" in "$WORK"/?*) ;; *)
    echo "refused: $TREE is not inside the workdir $WORK (make the tree with: $0 copy $WORK)"
    exit 2;; esac
  [ -f "$TREE/$MARKER" ] || {
    echo "refused: $TREE has no $MARKER marker (make the tree with: $0 copy $WORK)"; exit 2; }
  [ "$(head -n 1 "$TREE/$MARKER")" = "nv10s0e copy for workdir $WORK" ] || {
    echo "refused: $TREE/$MARKER was not written for the workdir $WORK"; exit 2; }
  need_known_exe "$TREE/DOOM3.exe"
  [ -f "$TREE/base/doomkey" ] || { echo "refused: no base/doomkey in $TREE"; exit 2; }
}
if [ "${1:-}" = check ]; then
  TREE="${2:-}"; WORK="${3:-}"
  [ -d "$TREE" ] && [ -n "$WORK" ] || { echo "usage: $0 check <workdir>/d3 <workdir>"; exit 2; }
  check_tree
  echo "nv10s0e: $TREE is a checked copy for the workdir $WORK (DOOM 3 $VER)"
  exit 0
fi

ICD="${1:-}"; TREE="${2:-}"; WORK="${3:-}"; RUNNO="${4:-}"
FRAMES="${5:-100}"; TRACEMB="${6:-256}"
[ -f "$ICD" ] && [ -d "$TREE" ] && [ -n "$WORK" ] && [ -n "$RUNNO" ] || {
  echo "usage: $0 <icd.dll> <workdir>/d3 <workdir> <run no> [frames] [trace MB]"; exit 2; }
case "$RUNNO$FRAMES$TRACEMB" in *[!0-9]*) echo "run no, frames and trace MB are numbers"; exit 2;; esac
check_tree
OUT="$WORK/run$RUNNO"
REC="$WORK/rec"
rm -rf "$OUT"
mkdir -p "$OUT" "$REC"

# ---- the recorder, generated from the ICD's own glide3x imports, patched as S2 patched it --------
python3 -I "$HERE/tools/glide3rec_gen.py" "$ICD" "$REC" > "$REC/gen.txt"
python3 -I - "$REC" <<'PY'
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
        sys.exit("nv10s0e: the generated recorder has %d copies of %r" % (c.count(old), old))
    c = c.replace(old, new)
head = "static unsigned long stubrec_nlock, stubrec_nread, stubrec_nunlock;\n"
c = c.replace("#include <string.h>\n", "#include <string.h>\n" + head, 1)
if head not in c:
    sys.exit("nv10s0e: no #include <string.h> in the generated recorder")
(out / "glide3rec.c").write_text(c)
d = (out / "glide3x.def").read_text()
if "stubrec_state" not in d or "stubrec_lfb" in d:
    sys.exit("nv10s0e: unexpected glide3x.def")
(out / "glide3x.def").write_text(d.rstrip("\n") + "\n  stubrec_lfb\n")
PY
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$REC/glide3x.dll" \
    "$REC/glide3rec.c" "$REC/glide3x.def"
ARM="${NV10S0E_ARM:-icd}"
case "$ARM" in
  icd)  cp "$ICD" "$TREE/opengl32.dll"; cp "$REC/glide3x.dll" "$TREE/glide3x.dll";;
  mesa) rm -f "$TREE/opengl32.dll" "$TREE/glide3x.dll";;
  *) echo "NV10S0E_ARM is icd or mesa"; exit 2;;
esac
CFG="${NV10S0E_CFG:-}"
{
  echo "icd $(md5sum < "$ICD" | cut -c1-32) $(stat -c %s "$ICD") $ICD"
  echo "arm $ARM, cfg ${CFG:-wait $FRAMES;quit}"
  [ "$ARM" = icd ] && echo "opengl32.dll in the tree $(md5sum < "$TREE/opengl32.dll" | cut -c1-32)"
  echo "glide3x.dll (recorder) $(md5sum < "$REC/glide3x.dll" | cut -c1-32)"
  echo "DOOM3.exe $(md5sum < "$TREE/DOOM3.exe" | cut -c1-32) (DOOM 3 $VER)"
  echo "frames $FRAMES, trace MB $TRACEMB, image $IMAGE $(docker image inspect -f '{{.Id}}' "$IMAGE" | cut -c8-19)"
  echo "quitwait ${NV10S0E_QUITWAIT:-90} s, MESA_DEBUG ${NV10S0E_MESADEBUG:-0}"
} > "$OUT/run.txt"

# ---- inside the container ---------------------------------------------------------------------
cat > "$OUT/run.sh" <<'EOS'
#!/bin/bash
# nv10s0e_d3wine.sh's container half (written by it). /d3 = the local Doom3 tree, /o = run<no>.
export WINEDEBUG=-all HOME=/tmp/home
if [ "$ARM" = icd ]; then
  export WINEDLLOVERRIDES="opengl32=n,b;mscoree,mshtml="
  export RETROGL_NV10=flat RETROGL_NV10_TRACE='Z:\o\nv10.trace' RETROGL_NV10_TRACE_MB=$TRACEMB
  export GLIDE3REC_BOARD=napalm
  # NV10S0E_MESADEBUG=1: Mesa prints "Mesa: User error: <error> in <call>" for every GL error to
  # stderr (wine.out), which names the call that raised a pending error (a trace C record err=?).
  if [ "$MESADEBUG" = 1 ]; then export MESA_DEBUG=1; fi
  REND=nv10
else
  export WINEDLLOVERRIDES="mscoree,mshtml="
  REND=arb
fi
mkdir -p /tmp/home
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?" >> /o/run.txt
C=$WINEPREFIX/drive_c
S=$C/d3save/base
mkdir -p $S
cp /d3/base/doomkey $S/doomkey
if [ -n "$CFG" ]; then
  printf '%s\n' "$CFG" | tr ';' '\n' > $S/s0e.cfg
  DEMO="+timedemo demo1 +exec s0e.cfg"
elif [ "$FRAMES" -gt 0 ]; then
  printf 'wait %d\nquit\n' "$FRAMES" > $S/s0e.cfg
  DEMO="+timedemo demo1 +exec s0e.cfg"
else
  DEMO="+timeDemoQuit demo1"
fi
cd /d3
t0=$(date +%s)
wine DOOM3.exe +set fs_basepath 'Z:\d3' +set fs_savepath 'C:\d3save' +set fs_cdpath '' \
  +set logFile 2 +set r_mode -1 +set r_customWidth 640 +set r_customHeight 480 \
  +set r_fullscreen 0 +set r_swapInterval 0 +set r_renderer $REND \
  +set r_useVertexBuffers 0 \
  +set com_machineSpec 0 +execMachineSpec +set image_useNormalCompression 1 \
  +gfxInfo $DEMO > /o/wine.out 2>&1 &
WPID=$!
st="?"
tq=0
hung_bt() {   # every DOOM3.exe thread's backtrace and the module map, for the record
  wp=$(printf 'info proc\nquit\n' | timeout 60 winedbg 2>/dev/null | awk '/DOOM3.exe/ {print $1; exit}')
  [ -n "$wp" ] && printf 'attach 0x%s\ninfo share\nbt all\ndetach\nquit\n' "$wp" \
    | timeout 150 winedbg > /o/hang_bt.txt 2>&1
}
while :; do
  sleep 5
  el=$(( $(date +%s) - t0 ))
  if ! kill -0 $WPID 2>/dev/null; then wait $WPID; st="exited rc=$? after ${el}s"; break; fi
  # the demo's timing line is printed as the quit begins: QUITWAIT s later the process must be gone
  if [ $tq = 0 ] && grep -q "frames rendered in" $S/qconsole.log 2>/dev/null; then tq=$el; fi
  if [ $tq != 0 ] && [ $((el - tq)) -gt "${QUITWAIT:-90}" ]; then
    hung_bt
    kill -9 $WPID 2>/dev/null
    st="HUNG AT QUIT: still running $((el - tq))s after the demo's timing line (t=${el}s) - backtraces in hang_bt.txt, killed"
    break
  fi
  if [ $el -gt "$LIMIT" ]; then hung_bt; kill -9 $WPID 2>/dev/null; st="TIMEOUT after ${el}s - killed, no clean quit"; break; fi
done
# the wine launcher can return before DOOM3.exe has gone: wait for the process itself
k=0
while pgrep -f "DOOM3.ex[e]" >/dev/null && [ $k -lt 120 ]; do sleep 1; k=$((k+1)); done
pgrep -f "DOOM3.ex[e]" >/dev/null && st="$st; DOOM3.exe STILL RUNNING ${k}s later - killed"
echo "doom3: $st" >> /o/run.txt
cp $S/qconsole.log /o/ 2>/dev/null || echo "(no qconsole.log)" >> /o/run.txt
cp $C/retrogl.log /o/ 2>/dev/null || echo "(no C:\\retrogl.log)" >> /o/run.txt
ls -la $S >> /o/run.txt 2>&1
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /o
exit 0
EOS
chmod +x "$OUT/run.sh"
LIMIT=$(( FRAMES > 0 ? 900 + FRAMES * 2 : 7200 ))
docker run --rm --init --network none --name "nv10s2-s0e-$RUNNO" \
  -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" -e FRAMES="$FRAMES" -e TRACEMB="$TRACEMB" \
  -e ARM="$ARM" -e CFG="$CFG" -e QUITWAIT="${NV10S0E_QUITWAIT:-90}" \
  -e LIMIT="$LIMIT" -e MESADEBUG="${NV10S0E_MESADEBUG:-0}" \
  -v "$TREE:/d3" -v "$OUT:/o" "$IMAGE" /o/run.sh
echo "nv10s0e: run $RUNNO done:"
cat "$OUT/run.txt" | grep -v '^[-d]r' || true
ls -la "$OUT"
