#!/usr/bin/env bash
# build_0107.sh - ICD 0.1.107 (RETROGL_TRILINEAR=dither by default) built the way 0.1.106 and its
# PGO build 0.1.106-pgo124h were built (perf_1223/icd0106pgo/pgo_build.sh), clean-room lane,
# 2027-01-02. Host only: it never reaches a box, the share or the main tree.
#
#   build_0107.sh ref106          re-make 0.1.106 (88d45a2) plain in the same tree: it must be
#                                 byte-identical to 8b5f1da7, which proves the recipe and the tree
#   build_0107.sh plain           0.1.107 plain: build-mesafx-retail.sh's make line, stock flags
#   build_0107.sh pgo             0.1.107 with 0.1.106-pgo124h's recipe (PGO_HOTALL=1 use) on the
#                                 profile .124 trained for 0.1.106 (perf_1223/icd0106pgo/pgo_124.tar.xz,
#                                 md5 d0a201c8): tag [voodoo-cleanroom 0.1.107-pgo124h]
#   PGO_LENIENT=1 build_0107.sh pgo
#                                 the same, but a coverage mismatch is a warning, not an error
#                                 (-Wno-error=coverage-mismatch): gcc drops the profile for the
#                                 functions that changed and keeps it for the rest. Recorded as such
#
# Stock flags (Makefile.mgw): -Wall -O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse
# -DNDEBUG. pgo adds, as 0.1.106-pgo124h did: CC=gcc -flto P, LD=gcc <codegen> -flto=auto
# -flto-partition=one P, P = -fprofile-use=<copy> -fprofile-prefix-path=<clone>/src/mesa
# -fprofile-partial-training -fprofile-correction --param=hot-bb-count-ws-permille=1000.
# SOURCE_DATE_EPOCH=1798009680 (8b5f1da7's link time) for every mode, as pgo_build.sh.
#
# WHERE: the tree is ~/.retro-fleet/v5-builds/icd0107trilin/tree (a standalone clone of
# voidsstr/retro3dfx-gl on branch retro3dfx-0107-trilin, the glide import lib 0.1.106 linked and
# the SDK headers), DLLs and their records go to ~/.retro-fleet/v5-builds/icd0107trilin/ (never
# into git). The checks are icdcheck.py (pgocheck.py with --version) against 8b5f1da7.
# A build ends with "DLL <path>" and "MD5 <md5>" and exits 0 only when every check passed.
# Our own code (MIT, as the ICD).
set -euo pipefail
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1798009680
unset MAKEFLAGS MFLAGS MAKELEVEL GNUMAKEFLAGS CFLAGS LDFLAGS CPPFLAGS GCOV_PREFIX GCOV_PREFIX_STRIP

die() { echo "BUILD_0107 FAILED: $*" >&2; exit 1; }
CROSS=i686-w64-mingw32-
BASE106=88d45a2
BRANCH=retro3dfx-0107-trilin
REF_MD5=8b5f1da7c7a72098219d5c37441ffd48
IMPLIB_MD5=2bc26d1b83bcffdd7327b1862e3d5e97
PROF_MD5=d0a201c85de5a2c39f0b11d0a8831b0a
CODEGEN="-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="${HERE%/voodoo-cleanroom/vcr-kmd/evidence/perf_0102/icd0107trilin}"
[ "$REPO" != "$HERE" ] || die "this script must sit in voodoo-cleanroom/vcr-kmd/evidence/perf_0102/icd0107trilin"
OUTD="${ICD0107_OUT:-$HOME/.retro-fleet/v5-builds/icd0107trilin}"
TREE="$OUTD/tree"
GLTREE="$TREE/retro3dfx-gl"
REF="$OUTD/ref/opengl32_retail_v0.1.106_8b5f1da7.dll"
PROFTAR="$REPO/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/pgo_124.tar.xz"
CHECKER="$HERE/icdcheck.py"

MODE="${1:-}"
case "$MODE" in ref106|plain|pgo) ;; *) sed -n '2,/^# Our own code/p' "$0" | sed 's/^# \{0,1\}//'; exit 2;; esac
LENIENT="${PGO_LENIENT:-0}"
case "$LENIENT" in 0|1) ;; *) die "PGO_LENIENT: 0 or 1";; esac
[ "$LENIENT" = 0 ] || [ "$MODE" = pgo ] || die "PGO_LENIENT is for pgo only"

for t in "${CROSS}gcc" "${CROSS}gcc-ar" "${CROSS}gcc-ranlib" "${CROSS}dlltool" "${CROSS}windres" python3 flock md5sum xz tar; do
  command -v "$t" >/dev/null || die "missing tool: $t"
done
case "$(${CROSS}gcc -dumpversion)" in 13*) ;; *) die "0.1.106 was built with mingw gcc 13";; esac
[ -d "$GLTREE/.git" ] || die "no standalone clone at $GLTREE"
[ "$(git -C "$GLTREE" branch --show-current)" = "$BRANCH" ] || die "$GLTREE is not on $BRANCH"
git -C "$GLTREE" merge-base --is-ancestor "$BASE106" HEAD || die "HEAD does not descend from $BASE106"
[ -f "$REF" ] && [ "$(md5sum < "$REF" | cut -c1-32)" = $REF_MD5 ] || die "reference missing or not 8b5f1da7: $REF"
[ "$(md5sum < "$TREE/glide-implib/libglide3x_h5_icd.dll.a" | cut -c1-32)" = $IMPLIB_MD5 ] || die "import lib is not 0.1.106's"
[ -d "$TREE/out/sdk/include" ] || die "no $TREE/out/sdk/include"
mkdir -p "$TREE/logs" "$TREE/failed" "$TREE/profiles" "$OUTD/builds"
exec 9>"$TREE/.build.lock"; flock -n 9 || die "another build_0107.sh is running"

SRC="$(cd "$GLTREE/src/mesa" && pwd -P)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
HEADREV="$(git -C "$GLTREE" rev-parse HEAD)"
PFLAGS=""; PROFCOPY=""
case "$MODE" in
  ref106) VER=0.1.106; NAME=plain; SRCREV="$BASE106"; MCC="${CROSS}gcc"; MLD=""
          MAR="${CROSS}ar rcu"; MRANLIB="${CROSS}ranlib";;
  plain)  VER=0.1.107; NAME=plain; SRCREV="$HEADREV"; MCC="${CROSS}gcc"; MLD=""
          MAR="${CROSS}ar rcu"; MRANLIB="${CROSS}ranlib";;
  pgo)    VER=0.1.107; NAME=pgo124h; SRCREV="$HEADREV"
          [ -f "$PROFTAR" ] && [ "$(md5sum < "$PROFTAR" | cut -c1-32)" = $PROF_MD5 ] || die "no profile $PROFTAR (md5 $PROF_MD5)"
          PROFCOPY="$TREE/profiles/pgo124h-$STAMP"; mkdir -p "$PROFCOPY.x"
          tar -C "$PROFCOPY.x" -xJf "$PROFTAR"
          src="$(dirname "$(find "$PROFCOPY.x" -name '*.gcda' | head -1)")"
          mkdir -p "$PROFCOPY"; cp -p "$src"/*.gcda "$PROFCOPY/"; rm -rf "$PROFCOPY.x"
          [ "$(ls "$PROFCOPY"/*.gcda | wc -l)" = 145 ] || die "the profile should hold 145 .gcda (0.1.106-pgo124h's)"
          (cd "$PROFCOPY" && md5sum *.gcda) > "$PROFCOPY.md5"
          PFLAGS="-fprofile-use=$PROFCOPY -fprofile-prefix-path=$SRC -fprofile-partial-training -fprofile-correction --param=hot-bb-count-ws-permille=1000"
          [ "$LENIENT" = 0 ] || PFLAGS="$PFLAGS -Wno-error=coverage-mismatch"
          MCC="${CROSS}gcc -flto $PFLAGS"
          MLD="${CROSS}gcc $CODEGEN -flto=auto -flto-partition=one $PFLAGS"
          MAR="${CROSS}gcc-ar rcu"; MRANLIB="${CROSS}gcc-ranlib";;
esac
SUFFIX=""; [ "$NAME" = plain ] || SUFFIX="-$NAME"
DRVVER="$VER$SUFFIX"
LX=""; [ "$LENIENT" = 0 ] || LX="-lenient"
LOG="$TREE/logs/$MODE$LX-$STAMP.log"

# ---- the sources: SRCREV's, with build-mesafx-retail.sh's edits (the tag, rendererString, CFLAGS) ----
git -C "$GLTREE" diff --quiet HEAD -- src Makefile.mgw || die "the clone has uncommitted source changes"
git -C "$GLTREE" checkout -q "$SRCREV" -- src Makefile.mgw
mkdir -p "$GLTREE/glide3/include" "$GLTREE/glide3/lib"
cp "$TREE/out/sdk/include/"*.h "$GLTREE/glide3/include/"
cp "$TREE/glide-implib/libglide3x_h5_icd.dll.a" "$GLTREE/glide3/lib/libglide3x.a"
sed -i 's/char rendererString\[64\];/char rendererString[96];/' "$GLTREE/src/mesa/drivers/glide/fxdrv.h"
sed -i 's/ \[voodoo-cleanroom [0-9.]*\]//' "$GLTREE/src/mesa/drivers/glide/fxapi.c"
sed -i "s/\[voodoo-cleanroom [0-9.]*\]/[voodoo-cleanroom $DRVVER]/" "$GLTREE/src/mesa/drivers/glide/fxdd.c"
grep -q "\[voodoo-cleanroom $DRVVER\]" "$GLTREE/src/mesa/drivers/glide/fxdd.c" || die "version inject failed"
sed -i 's/CFLAGS = -Wall -Werror/CFLAGS = -Wall -Wno-array-bounds -Wno-stringop-overflow -fcommon/' "$GLTREE/Makefile.mgw"
restore() { git -C "$GLTREE" checkout -q HEAD -- src Makefile.mgw; }
trap restore EXIT

MK=(make -C "$GLTREE" -f Makefile.mgw FX=1 X86=1 CPU=pentium3 TUNE=pentium4 GLIDE="$GLTREE/glide3"
    CC="$MCC" AR="$MAR" RANLIB="$MRANLIB" DLLTOOL="${CROSS}dlltool"
    AS="${CROSS}gcc -c -x assembler-with-cpp" RC="${CROSS}windres")
[ -n "$MLD" ] && MK+=(LD="$MLD")
{
  echo "build_0107.sh $MODE at $STAMP (PGO_LENIENT=$LENIENT)"
  echo "clone $GLTREE HEAD $HEADREV, sources of $SRCREV"
  echo "gcc: $(${CROSS}gcc --version | head -1); ld: $(${CROSS}ld --version | head -1)"
  echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"
  printf 'make:'; printf ' %q' "${MK[@]}"; echo
  echo "--"
} > "$LOG"
make -C "$GLTREE" -f Makefile.mgw clean >>"$LOG" 2>&1 || true
rm -f "$GLTREE/lib/opengl32.dll"
echo "== build_0107 $MODE: $DRVVER, log $LOG"
"${MK[@]}" -j"$(nproc)" >>"$LOG" 2>&1 || { tail -30 "$LOG" >&2; die "make failed ($LOG)"; }
DLL="$GLTREE/lib/opengl32.dll"
[ -f "$DLL" ] || die "make produced no $DLL"

WARN=$(grep -c 'warning:' "$LOG" || true)
if [ "$MODE" = pgo ]; then
  MISSING=$(grep -c 'profile count data file not found' "$LOG" || true)
  MISSINGFN=$(grep -c 'not found in profile data' "$LOG" || true)
  MISMATCH=$(grep -c 'coverage-mismatch\|control flow checksum\|does not match its profile data\|source locations for function' "$LOG" || true)
  CORRUPT=$(grep -c 'corrupted profile info' "$LOG" || true)
  grep -E 'coverage-mismatch|does not match its profile data|source locations for function|not found in profile data|profile count data file not found' "$LOG" \
    | sed "s|$SRC/||" | sort -u > "$TREE/logs/pgo-verdicts-$STAMP.txt" || true
  [ "$MISSING" = 0 ] || die "$MISSING unit(s) found no .gcda ($LOG)"
  [ "$CORRUPT" = 0 ] || die "corrupted profile info ($LOG)"
  if [ "$LENIENT" = 0 ]; then
    [ "$MISSINGFN" = 0 ] || die "$MISSINGFN function(s) have no record in the profile ($LOG)"
    [ "$MISMATCH" = 0 ] || die "$MISMATCH coverage mismatch(es) ($LOG; list $TREE/logs/pgo-verdicts-$STAMP.txt)"
  fi
fi

MD5="$(md5sum < "$DLL" | cut -c1-32)"; SIZE=$(stat -c %s "$DLL")
FINAL="$OUTD/opengl32_retail_v$DRVVER${LX}_${MD5:0:8}.dll"
CHECKOUT="$TREE/logs/$MODE-$STAMP.check.txt"
if ! python3 -B "$CHECKER" "$DLL" "$NAME" --version "$VER" --ref "$REF" > "$CHECKOUT" 2>&1; then
  cat "$CHECKOUT" >&2; cp "$DLL" "$TREE/failed/opengl32_retail_v$DRVVER-${STAMP}_${MD5:0:8}.dll"
  die "$DRVVER failed its checks (copy in $TREE/failed)"
fi
cp "$DLL" "$FINAL"
[ "$(md5sum < "$FINAL" | cut -c1-32)" = "$MD5" ] || die "$FINAL did not read back"
(cd "$OUTD" && md5sum opengl32_retail_v*.dll | sort -k2) > "$OUTD/MD5SUMS"
REC="$OUTD/builds/$(basename "$FINAL" .dll).txt"
{
  echo "dll $(basename "$FINAL")  md5 $MD5  size $SIZE bytes  GL_VERSION tag [voodoo-cleanroom $DRVVER]"
  echo "built $STAMP by build_0107.sh $MODE (PGO_LENIENT=$LENIENT)"
  echo "sources $SRCREV (clone $BRANCH HEAD $(git -C "$GLTREE" rev-parse --short=7 HEAD))"
  echo "toolchain $(${CROSS}gcc --version | head -1) / $(${CROSS}ld --version | head -1)"
  echo "SOURCE_DATE_EPOCH $SOURCE_DATE_EPOCH"
  echo "make CC=$MCC"; echo "make LD=${MLD:-(the Makefile default)}"; echo "make AR=$MAR RANLIB=$MRANLIB"
  echo "compiler warnings $WARN"
  if [ "$MODE" = pgo ]; then
    echo "profile $PROFTAR (md5 $PROF_MD5) -> $PROFCOPY (145 .gcda)"
    echo "profile verdicts: missing-profile $MISSING, missing-function $MISSINGFN, coverage mismatches $MISMATCH, corrupted $CORRUPT"
    echo "verdict lines: $TREE/logs/pgo-verdicts-$STAMP.txt"
    sed 's/^/  /' "$TREE/logs/pgo-verdicts-$STAMP.txt"
  fi
  echo "checks (icdcheck.py --version $VER, against 8b5f1da7):"; sed 's/^/  /' "$CHECKOUT"
} > "$REC"
cat "$CHECKOUT"
echo "record $REC"
echo "DLL $FINAL"
echo "MD5 $MD5"
