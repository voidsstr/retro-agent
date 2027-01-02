#!/usr/bin/env bash
# build_wbuf16.sh - ICD 0.1.106-wbuf16 (RETROGL_WBUFFER, opt-in W-buffer on a 16-bit depth /
# 16-bit colour context), clean-room lane, 2027-01-02. Host only: it never reaches a box, the
# share or the main tree.
#
#   build_wbuf16.sh ref106   re-make 0.1.106 (88d45a2) in the same tree: it must be byte-identical
#                            to 8b5f1da7, which proves the recipe and the tree
#   build_wbuf16.sh plain    0.1.106-wbuf16 plain: build-mesafx-retail.sh's make line, stock flags
#                            (-Wall -O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse)
#
# The recipe is icd0107trilin/build_0107.sh's plain mode (SOURCE_DATE_EPOCH=1798009680, the same
# import lib and SDK headers), and its checker icd0107trilin/icdcheck.py (--version) judges the DLL
# against 0.1.106 plain 8b5f1da7: same exports and imports, no SSE2 or later instruction, the
# GL_VERSION tag once, the PE fields. No PGO build: a candidate that is off by default is judged
# first on silicon against 0.1.106-pgo124h 5599d4d2 with the switch off and on (README.md here).
#
# WHERE: the tree is ~/.retro-fleet/v5-builds/icd_wbuf16/tree: a standalone clone of
# voidsstr/retro3dfx-gl on branch retro3dfx-0107-wbuf16 (tree/retro3dfx-gl), and icd0107trilin's
# glide-implib and out/sdk/include (copied, md5-checked). DLLs + MD5SUMS + records go to
# ~/.retro-fleet/v5-builds/icd_wbuf16/ (never into git).
# Ends with "DLL <path>" and "MD5 <md5>"; exit 0 only when every check passed.
# Our own code (MIT, as the ICD).
set -euo pipefail
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1798009680
unset MAKEFLAGS MFLAGS MAKELEVEL GNUMAKEFLAGS CFLAGS LDFLAGS CPPFLAGS

die() { echo "BUILD_WBUF16 FAILED: $*" >&2; exit 1; }
CROSS=i686-w64-mingw32-
BASE106=88d45a2
BRANCH=retro3dfx-0107-wbuf16
VERSION=0.1.106-wbuf16
REF_MD5=8b5f1da7c7a72098219d5c37441ffd48
IMPLIB_MD5=2bc26d1b83bcffdd7327b1862e3d5e97

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
CHECKER="$HERE/../icd0107trilin/icdcheck.py"
OUTD="${WBUF16_OUT:-$HOME/.retro-fleet/v5-builds/icd_wbuf16}"
TREE="$OUTD/tree"
GLTREE="$TREE/retro3dfx-gl"
TRI="$HOME/.retro-fleet/v5-builds/icd0107trilin"
REF="$TRI/ref/opengl32_retail_v0.1.106_8b5f1da7.dll"

MODE="${1:-}"
case "$MODE" in ref106|plain) ;; *) sed -n '2,/^# Our own code/p' "$0" | sed 's/^# \{0,1\}//'; exit 2;; esac
for t in "${CROSS}gcc" "${CROSS}dlltool" "${CROSS}windres" python3 flock md5sum; do
  command -v "$t" >/dev/null || die "missing tool: $t"
done
case "$(${CROSS}gcc -dumpversion)" in 13*) ;; *) die "0.1.106 was built with mingw gcc 13";; esac
[ -f "$CHECKER" ] || die "no checker $CHECKER"
[ -f "$REF" ] && [ "$(md5sum < "$REF" | cut -c1-32)" = $REF_MD5 ] || die "reference missing or not 8b5f1da7: $REF"

# the tree: the SDK headers and import lib 0.1.106 was linked with (from icd0107trilin's tree)
mkdir -p "$TREE/logs" "$TREE/failed" "$OUTD/builds"
if [ ! -d "$TREE/out/sdk/include" ]; then
  mkdir -p "$TREE/out/sdk" "$TREE/glide-implib"
  cp -a "$TRI/tree/out/sdk/include" "$TREE/out/sdk/"
  cp -a "$TRI/tree/glide-implib/." "$TREE/glide-implib/"
fi
[ "$(md5sum < "$TREE/glide-implib/libglide3x_h5_icd.dll.a" | cut -c1-32)" = $IMPLIB_MD5 ] || die "import lib is not 0.1.106's"
[ -d "$GLTREE/.git" ] || die "no standalone clone at $GLTREE (git clone -b $BRANCH <fork> $GLTREE)"
[ "$(git -C "$GLTREE" branch --show-current)" = "$BRANCH" ] || die "$GLTREE is not on $BRANCH"
git -C "$GLTREE" merge-base --is-ancestor "$BASE106" HEAD || die "HEAD does not descend from $BASE106"
exec 9>"$TREE/.build.lock"; flock -n 9 || die "another build_wbuf16.sh is running"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
HEADREV="$(git -C "$GLTREE" rev-parse HEAD)"
case "$MODE" in
  ref106) VER=0.1.106; SRCREV="$BASE106";;
  plain)  VER="$VERSION"; SRCREV="$HEADREV";;
esac
LOG="$TREE/logs/$MODE-$STAMP.log"

git -C "$GLTREE" diff --quiet HEAD -- src Makefile.mgw || die "the clone has uncommitted source changes"
git -C "$GLTREE" checkout -q "$SRCREV" -- src Makefile.mgw
mkdir -p "$GLTREE/glide3/include" "$GLTREE/glide3/lib"
cp "$TREE/out/sdk/include/"*.h "$GLTREE/glide3/include/"
cp "$TREE/glide-implib/libglide3x_h5_icd.dll.a" "$GLTREE/glide3/lib/libglide3x.a"
sed -i 's/char rendererString\[64\];/char rendererString[96];/' "$GLTREE/src/mesa/drivers/glide/fxdrv.h"
sed -i 's/ \[voodoo-cleanroom [0-9.]*\]//' "$GLTREE/src/mesa/drivers/glide/fxapi.c"
grep -q "\[voodoo-cleanroom $VER\]" "$GLTREE/src/mesa/drivers/glide/fxdd.c" || die "the tag [voodoo-cleanroom $VER] is not in fxdd.c at $SRCREV"
sed -i 's/CFLAGS = -Wall -Werror/CFLAGS = -Wall -Wno-array-bounds -Wno-stringop-overflow -fcommon/' "$GLTREE/Makefile.mgw"
restore() { git -C "$GLTREE" checkout -q HEAD -- src Makefile.mgw; }
trap restore EXIT

MK=(make -C "$GLTREE" -f Makefile.mgw FX=1 X86=1 CPU=pentium3 TUNE=pentium4 GLIDE="$GLTREE/glide3"
    CC="${CROSS}gcc" AR="${CROSS}ar rcu" RANLIB="${CROSS}ranlib" DLLTOOL="${CROSS}dlltool"
    AS="${CROSS}gcc -c -x assembler-with-cpp" RC="${CROSS}windres")
{
  echo "build_wbuf16.sh $MODE at $STAMP"
  echo "clone $GLTREE HEAD $HEADREV, sources of $SRCREV"
  echo "gcc: $(${CROSS}gcc --version | head -1); ld: $(${CROSS}ld --version | head -1)"
  echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"
  printf 'make:'; printf ' %q' "${MK[@]}"; echo
  echo "--"
} > "$LOG"
make -C "$GLTREE" -f Makefile.mgw clean >>"$LOG" 2>&1 || true
rm -f "$GLTREE/lib/opengl32.dll"
echo "== build_wbuf16 $MODE: $VER, log $LOG"
"${MK[@]}" -j"$(nproc)" >>"$LOG" 2>&1 || { tail -30 "$LOG" >&2; die "make failed ($LOG)"; }
DLL="$GLTREE/lib/opengl32.dll"
[ -f "$DLL" ] || die "make produced no $DLL"
WARN=$(grep -c 'warning:' "$LOG" || true)

MD5="$(md5sum < "$DLL" | cut -c1-32)"; SIZE=$(stat -c %s "$DLL")
FINAL="$OUTD/opengl32_retail_v${VER}_${MD5:0:8}.dll"
CHECKOUT="$TREE/logs/$MODE-$STAMP.check.txt"
if ! python3 -B "$CHECKER" "$DLL" plain --version "$VER" --ref "$REF" > "$CHECKOUT" 2>&1; then
  cat "$CHECKOUT" >&2; cp "$DLL" "$TREE/failed/opengl32_retail_v$VER-${STAMP}_${MD5:0:8}.dll"
  die "$VER failed its checks (copy in $TREE/failed)"
fi
cp "$DLL" "$FINAL"
[ "$(md5sum < "$FINAL" | cut -c1-32)" = "$MD5" ] || die "$FINAL did not read back"
(cd "$OUTD" && md5sum opengl32_retail_v*.dll | sort -k2) > "$OUTD/MD5SUMS"
REC="$OUTD/builds/$(basename "$FINAL" .dll).txt"
{
  echo "dll $(basename "$FINAL")  md5 $MD5  size $SIZE bytes  GL_VERSION tag [voodoo-cleanroom $VER]"
  echo "built $STAMP by build_wbuf16.sh $MODE"
  echo "sources $SRCREV (clone $BRANCH HEAD $(git -C "$GLTREE" rev-parse --short=7 HEAD))"
  echo "toolchain $(${CROSS}gcc --version | head -1) / $(${CROSS}ld --version | head -1)"
  echo "SOURCE_DATE_EPOCH $SOURCE_DATE_EPOCH"
  echo "compiler warnings $WARN"
  echo "checks (icdcheck.py --version $VER, against 8b5f1da7):"; sed 's/^/  /' "$CHECKOUT"
} > "$REC"
cat "$CHECKOUT"
echo "record $REC"
echo "DLL $FINAL"
echo "MD5 $MD5"
