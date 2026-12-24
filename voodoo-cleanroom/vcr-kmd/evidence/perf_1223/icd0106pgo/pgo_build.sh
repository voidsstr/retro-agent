#!/usr/bin/env bash
# pgo_build.sh - ICD 0.1.106 (retro3dfx-gl 88d45a2, DLL 8b5f1da7) as plain, LTO and PGO builds,
# for the .124 code-layout test (clean-room lane, 2026-12-23). Host only: it builds and checks
# DLLs; it never reaches a box, the share or the main tree.
#
#   pgo_build.sh plain                     re-make 0.1.106: byte-identical to 8b5f1da7, or it fails
#   pgo_build.sh lto                       -flto, one partition          tag [voodoo-cleanroom 0.1.106-lto]
#   pgo_build.sh gen                       instrumented training build   tag [voodoo-cleanroom 0.1.106-pgogen]
#   pgo_build.sh use <profile dir> [name]  -fprofile-use + LTO from that profile (a copy of the box's
#                                          C:\pgo, or the host's); name default "pgo". A build for the
#                                          box needs a name WITHOUT '-' (v56k_bench cannot read the tag
#                                          [voodoo-cleanroom 0.1.106-pgo-124h]; it reads ...-pgo124h)
#                                                                        tag [voodoo-cleanroom 0.1.106-<name>]
#   PGO_NOPROF="tnl/t_vb_texgen.c" pgo_build.sh use <dir> <name>
#                                          the same, but the named files (src/mesa-relative) compile
#                                          without the profile (pgo_cc.sh); README "Equivalence" says why
#   PGO_HOTALL=1 pgo_build.sh use <dir> <name>
#                                          the same, with every block the training executed counted hot
#                                          (--param=hot-bb-count-ws-permille=1000): the other proven fix
#   pgo_build.sh audit                     host thread audit, -finstrument-functions (never for a box)
#                                                                        tag [voodoo-cleanroom 0.1.106-thraudit]
#   pgo_build.sh --check <dll> [variant]   every DLL check against 8b5f1da7 (pgocheck.py); the variant
#                                          is read from an opengl32_retail_v0.1.106-<variant>_<md5>.dll name
#   pgo_build.sh ready                     every check a build makes before it compiles (the tree, the
#                                          clone and its branch, the tools, gcc 13, the reference DLL, the
#                                          import lib, the SDK headers), then exit 0: builds and writes
#                                          nothing. The .124 step (run_step.sh) runs it before the box is
#                                          touched, so a missing toolchain cannot waste a training run
#
# A build mode ends with two lines, "DLL <path>" and "MD5 <md5>", and exits 0 only when the DLL
# passed every check of --check. Anything else exits non-zero with a "PGO_BUILD FAILED:" line and
# leaves no new DLL in this folder: the DLL is checked under a temporary name and moved into place
# only after it passed (a failed one is kept in build/cand-pgo/failed/ for diagnosis).
#
# WHAT EACH MODE COMPILES. Every mode compiles the same 88d45a2 sources with the stock flags
# (Makefile.mgw: -O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse -DNDEBUG); a mode adds
# flags only through make's CC= and LD= (the link driver), never by editing a Makefile.
#   plain  CC=gcc                        exactly build-mesafx-retail.sh's make line
#   lto    CC=gcc -flto                  LD=gcc <codegen flags> -flto=auto -flto-partition=one
#   gen    CC=gcc -fprofile-generate=C:/pgo -fprofile-prefix-path=<src/mesa> -fprofile-update=single
#                 -frandom-seed=retrogl-0106-pgo-gen   (else gcc stamps every instrumented object with the
#                 time of day: 146 words of the DLL differ build to build; libgcov 13 merges across stamps
#                 anyway - README section 3 - so the seed buys a gen DLL whose md5 is reproducible)
#          LD=gcc -fprofile-generate=C:/pgo -Wl,--wrap=grBufferSwap@4 fxpgo.o
#   use    CC=gcc -flto <profile flags>  LD=gcc <codegen flags> -flto=auto -flto-partition=one <profile flags>
#          profile flags: -fprofile-use=<copy> -fprofile-prefix-path=<src/mesa>
#                         -fprofile-partial-training -fprofile-correction
#                         [+ --param=hot-bb-count-ws-permille=1000 with PGO_HOTALL=1]
#          it fails when gcc's log names a unit with no .gcda, a function with no record in its unit's
#          .gcda (a truncated profile), a coverage mismatch or corrupted counts; the build record counts
#          each one ("profile verdicts: missing-profile 0, missing-function 0, coverage mismatches 0, corrupted 0")
#          PGO_NOPROF=<files>: CC=pgo_cc.sh -flto <profile flags>, which drops the profile flags for
#                         those files only (README section 6, "The two fixes compared")
#   audit  CC=gcc -finstrument-functions LD=gcc fxaudit.o
# The only source the modes differ in is fxdd.c's GL_VERSION tag (the string, same line), set by
# the same sed build-mesafx-retail.sh uses. fxpgo.c (gen) and fxaudit.c (audit) are files of their
# own, committed on retro3dfx-0106-pgo, compiled only in their mode.
# SOURCE_DATE_EPOCH=1798009680 (8b5f1da7's link time) for every mode: ld stamps the COFF header and
# the export directory with it, which is what makes plain byte-identical to 8b5f1da7.
#
# WHERE IT WRITES: build/cand-pgo/ (the clone, logs, objects, profile copies) and this folder (the
# checked DLLs, MD5SUMS, builds/<variant>.txt). It refuses to run anywhere else: this file must sit
# at voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo, the tree must be that checkout's
# build/cand-pgo with the CAND_PGO_TREE marker naming this folder, and the clone must be a
# standalone clone on branch retro3dfx-0106-pgo whose only commits past 88d45a2 add fxpgo.c and
# fxaudit.c. One build at a time (flock). Our own code (MIT, as the ICD).
set -euo pipefail
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1798009680
unset MAKEFLAGS MFLAGS MAKELEVEL GNUMAKEFLAGS CFLAGS LDFLAGS CPPFLAGS GCOV_PREFIX GCOV_PREFIX_STRIP

die() { echo "PGO_BUILD FAILED: $*" >&2; exit 1; }
CROSS=i686-w64-mingw32-
BASE=88d45a2
BASE_FULL=88d45a2                     # resolved to the full hash by the tree check
REF_MD5=8b5f1da7c7a72098219d5c37441ffd48
IMPLIB_MD5=2bc26d1b83bcffdd7327b1862e3d5e97
CODEGEN="-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse"
VER=0.1.106

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
case "$HERE" in
  */voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo) ;;
  *) die "refused: this script must sit in voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo (it is in $HERE)";;
esac
VC="${HERE%/vcr-kmd/evidence/perf_1223/icd0106pgo}"
CAND="$VC/build/cand-pgo"
GLTREE="$CAND/build/retro3dfx-gl"
REF="$VC/vcr-kmd/evidence/perf_1223/icd0106/opengl32_retail_v0.1.106_8b5f1da7.dll"
CHECKER="$HERE/pgocheck.py"

usage() { sed -n '2,/^# A build mode ends/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 2; }

# ---- --check: no build, no tree needed ---------------------------------------------------------
run_check() {   # DLL VARIANT
  command -v python3 >/dev/null || die "python3 missing"
  [ -f "$REF" ] || die "the reference DLL is missing: $REF"
  python3 -B "$CHECKER" "$1" "$2" --ref "$REF"
}
if [ "${1:-}" = --check ]; then
  DLL="${2:-}"; VAR="${3:-}"
  [ -f "$DLL" ] || die "--check: no such DLL: ${DLL:-(none)}"
  if [ -z "$VAR" ]; then
    VAR="$(basename "$DLL" | sed -n 's/^opengl32_retail_v0\.1\.106-\(.*\)_[0-9a-f]\{8\}\.dll$/\1/p')"
    [ -n "$VAR" ] || die "--check: give the variant (plain, lto, gen, audit or a use name); $DLL's name does not say it"
  fi
  run_check "$DLL" "$VAR" || die "--check: $DLL failed (variant $VAR)"
  exit 0
fi

MODE="${1:-}"
case "$MODE" in plain|lto|gen|use|audit|ready) ;; *) usage;; esac
NOPROF="$(echo ${PGO_NOPROF:-})"
unset PGO_CC_LOG
[ -z "$NOPROF" ] || [ "$MODE" = use ] || die "PGO_NOPROF is for use mode only (it is set to '$NOPROF')"
HOTALL="${PGO_HOTALL:-0}"
case "$HOTALL" in 0|1) ;; *) die "PGO_HOTALL: 0 or 1 (it is set to '$HOTALL')";; esac
[ "$HOTALL" = 0 ] || [ "$MODE" = use ] || die "PGO_HOTALL is for use mode only"

# ---- the tree: this checkout's cand-pgo, its marker, its clone, its branch -----------------------
[ -d "$CAND" ] || die "refused: no $CAND"
[ "$(cd "$CAND" && pwd -P)" = "$CAND" ] || die "refused: $CAND is reached through a symlink"
[ -f "$CAND/CAND_PGO_TREE" ] && [ "$(head -n 1 "$CAND/CAND_PGO_TREE")" = "cand-pgo for $HERE" ] \
  || die "refused: $CAND/CAND_PGO_TREE does not name $HERE"
[ -d "$GLTREE/.git" ] || die "refused: $GLTREE is not a standalone clone (a worktree of the shared clone has a .git FILE)"
[ "$(git -C "$GLTREE" rev-parse --show-toplevel)" = "$GLTREE" ] || die "refused: $GLTREE is not its own repository"
[ "$(git -C "$GLTREE" branch --show-current)" = retro3dfx-0106-pgo ] || die "refused: $GLTREE is not on branch retro3dfx-0106-pgo"
BASE_FULL="$(git -C "$GLTREE" rev-parse --verify -q "$BASE^{commit}")" || die "refused: no commit $BASE in $GLTREE"
git -C "$GLTREE" merge-base --is-ancestor "$BASE_FULL" HEAD || die "refused: HEAD does not descend from $BASE"
added="$(git -C "$GLTREE" diff --name-only "$BASE_FULL" HEAD | sort | tr '\n' ' ')"
[ "$added" = "src/mesa/drivers/glide/fxaudit.c src/mesa/drivers/glide/fxpgo.c " ] \
  || die "refused: the branch changes more than fxpgo.c and fxaudit.c past $BASE: $added"
for t in "${CROSS}gcc" "${CROSS}gcc-ar" "${CROSS}gcc-ranlib" "${CROSS}dlltool" "${CROSS}windres" \
         "${CROSS}objdump" "${CROSS}nm" "${CROSS}gcov-dump-win32" python3 flock md5sum; do
  command -v "$t" >/dev/null || die "missing tool: $t"
done
GCCVER="$(${CROSS}gcc -dumpversion)"
case "$GCCVER" in 13*) ;; *) die "this was proven with mingw gcc 13 (13-win32); ${CROSS}gcc is $GCCVER";; esac
[ -f "$REF" ] && [ "$(md5sum < "$REF" | cut -c1-32)" = $REF_MD5 ] || die "the reference DLL is missing or not 8b5f1da7: $REF"
[ "$(md5sum < "$CAND/glide-implib/libglide3x_h5_icd.dll.a" | cut -c1-32)" = $IMPLIB_MD5 ] \
  || die "$CAND/glide-implib/libglide3x_h5_icd.dll.a is not the import lib 0.1.106 linked ($IMPLIB_MD5)"
[ -d "$CAND/out/sdk/include" ] || die "no $CAND/out/sdk/include (copy it from cand-0106)"

if [ "$MODE" = ready ]; then   # every check above passed: say so, and build and write nothing
  [ -x "$HERE/pgo_cc.sh" ] || die "ready: no executable $HERE/pgo_cc.sh"
  [ -f "$CHECKER" ] || die "ready: no $CHECKER"
  echo "PGO_BUILD READY: $CAND; clone $(git -C "$GLTREE" rev-parse --short=7 HEAD) on retro3dfx-0106-pgo"\
       "(past $BASE: fxpgo.c, fxaudit.c); ${CROSS}gcc $GCCVER; reference 8b5f1da7; import lib ${IMPLIB_MD5:0:8}"
  exit 0
fi
mkdir -p "$CAND/logs" "$CAND/obj" "$CAND/failed" "$CAND/profiles" "$HERE/builds"
exec 9>"$CAND/.pgo_build.lock"
flock -n 9 || die "another pgo_build.sh is running on $CAND"

SRC="$(cd "$GLTREE/src/mesa" && pwd -P)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

# ---- per mode: the tag suffix, make's CC and LD ----------------------------------------------------
NAME="$MODE"; PROFDIR=""; PROFCOPY=""
case "$MODE" in
  plain) SUFFIX="";          MCC="${CROSS}gcc"; MLD=""
         MAR="${CROSS}ar rcu"; MRANLIB="${CROSS}ranlib";;
  lto)   SUFFIX="-lto";      MCC="${CROSS}gcc -flto"
         MLD="${CROSS}gcc $CODEGEN -flto=auto -flto-partition=one"
         MAR="${CROSS}gcc-ar rcu"; MRANLIB="${CROSS}gcc-ranlib";;
  gen)   SUFFIX="-pgogen"
         MCC="${CROSS}gcc -fprofile-generate=C:/pgo -fprofile-prefix-path=$SRC -fprofile-update=single -frandom-seed=retrogl-0106-pgo-gen"
         MLD="${CROSS}gcc -fprofile-generate=C:/pgo -Wl,--wrap=grBufferSwap@4 $CAND/obj/fxpgo.o"
         MAR="${CROSS}ar rcu"; MRANLIB="${CROSS}ranlib";;
  audit) SUFFIX="-thraudit"; MCC="${CROSS}gcc -finstrument-functions"
         MLD="${CROSS}gcc $CAND/obj/fxaudit.o"
         MAR="${CROSS}ar rcu"; MRANLIB="${CROSS}ranlib";;
  use)   PROFDIR="${2:-}"; NAME="${3:-pgo}"
         [ -n "$PROFDIR" ] && [ -d "$PROFDIR" ] || die "use: give the profile directory (a copy of C:\\pgo)"
         case "$NAME" in plain|lto|gen|audit|*[!a-z0-9-]*|-*|"") die "use: the name must be [a-z0-9-] and not plain/lto/gen/audit (got '$NAME')";; esac
         [ ${#NAME} -le 16 ] || die "use: keep the name to 16 characters (it goes into GL_VERSION)"
         SUFFIX="-$NAME"
         # v56k_bench reads a build's tag with \[voodoo-cleanroom (\d+\.\d+\.\d+(?:-[A-Za-z0-9._]+)?)\]:
         # no '-' inside the suffix, so a name like pgo-124h reads as "unknown" there and every cell
         # that checks the drawing build (RtCW, DOOM 3, Quake II/III) would refuse it. Host-only builds
         # may keep a hyphen; a build meant for the box must not have one (the .124 step uses pgo124h)
         case "$NAME" in *-*) echo "NOTE: name '$NAME' holds a '-': v56k_bench cannot read the tag"\
           "[voodoo-cleanroom 0.1.106-$NAME] - this build is NOT for the box (host only)" >&2;; esac
         if [ -n "$NOPROF" ]; then
           for f in $NOPROF; do
             [[ "$f" =~ ^[a-z0-9_]+(/[a-z0-9_]+)*\.c$ ]] || die "PGO_NOPROF: '$f' is not a src/mesa-relative .c path"
             [ -f "$SRC/$f" ] || die "PGO_NOPROF: no $SRC/$f"
           done
           [ -z "$(tr ' ' '\n' <<<"$NOPROF" | sort | uniq -d)" ] || die "PGO_NOPROF names a file twice"
           [ -x "$HERE/pgo_cc.sh" ] || die "PGO_NOPROF needs $HERE/pgo_cc.sh"
         fi
         n=$(find "$PROFDIR" -maxdepth 1 -name '*.gcda' -type f | wc -l)
         [ "$n" -gt 0 ] || die "use: no .gcda files in $PROFDIR"
         PROFCOPY="$CAND/profiles/$NAME-$STAMP"
         mkdir -p "$PROFCOPY"
         find "$PROFDIR" -maxdepth 1 -name '*.gcda' -type f -exec cp -p {} "$PROFCOPY/" \;
         [ "$(find "$PROFCOPY" -name '*.gcda' | wc -l)" -eq "$n" ] || die "use: the profile copy is incomplete"
         (cd "$PROFDIR" && md5sum *.gcda | sort -k2) > "$PROFCOPY.src.md5"
         (cd "$PROFCOPY" && md5sum *.gcda | sort -k2) | cmp -s - "$PROFCOPY.src.md5" \
           || die "use: the profile copy differs from $PROFDIR"
         PFLAGS="-fprofile-use=$PROFCOPY -fprofile-prefix-path=$SRC -fprofile-partial-training -fprofile-correction"
         # every executed block hot: gcc then optimizes no executed block for size, so it keeps the fast-math
         # expansions (1/sqrtf -> rsqrtss + Newton-Raphson) plain has there; on compile AND link (LTO decides there)
         [ "$HOTALL" = 0 ] || PFLAGS="$PFLAGS --param=hot-bb-count-ws-permille=1000"
         MCC="${CROSS}gcc -flto $PFLAGS"
         if [ -n "$NOPROF" ]; then
           export PGO_NOPROF="$NOPROF" PGO_CC_LOG="$CAND/logs/$NAME-$STAMP.noprof"
           : > "$PGO_CC_LOG"
           MCC="$HERE/pgo_cc.sh -flto $PFLAGS"
         fi
         MLD="${CROSS}gcc $CODEGEN -flto=auto -flto-partition=one $PFLAGS"
         MAR="${CROSS}gcc-ar rcu"; MRANLIB="${CROSS}gcc-ranlib";;
esac
DRVVER="$VER$SUFFIX"
LOG="$CAND/logs/$NAME-$STAMP.log"

# ---- the sources: 88d45a2's, the tag set as build-mesafx-retail.sh sets it ---------------------
mkdir -p "$GLTREE/glide3/include" "$GLTREE/glide3/lib"
cp "$CAND/out/sdk/include/"*.h "$GLTREE/glide3/include/"
cp "$CAND/glide-implib/libglide3x_h5_icd.dll.a" "$GLTREE/glide3/lib/libglide3x.a"
for f in src/mesa/drivers/glide/fxdrv.h src/mesa/drivers/glide/fxapi.c src/mesa/drivers/glide/fxdd.c Makefile.mgw; do
  git -C "$GLTREE" show "$BASE_FULL:$f" > "$GLTREE/$f.pgo_tmp" && mv "$GLTREE/$f.pgo_tmp" "$GLTREE/$f"
done
sed -i 's/char rendererString\[64\];/char rendererString[96];/' "$GLTREE/src/mesa/drivers/glide/fxdrv.h"
sed -i 's/ \[voodoo-cleanroom [0-9.]*\]//' "$GLTREE/src/mesa/drivers/glide/fxapi.c"
! grep -q "voodoo-cleanroom" "$GLTREE/src/mesa/drivers/glide/fxapi.c" || die "a build tag is still in fxapi.c"
sed -i "s/\[voodoo-cleanroom [0-9.]*\]/[voodoo-cleanroom $DRVVER]/" "$GLTREE/src/mesa/drivers/glide/fxdd.c"
grep -q "\[voodoo-cleanroom $DRVVER\]" "$GLTREE/src/mesa/drivers/glide/fxdd.c" || die "version inject failed (fxdd.c)"
sed -i 's/CFLAGS = -Wall -Werror/CFLAGS = -Wall -Wno-array-bounds -Wno-stringop-overflow -fcommon/' "$GLTREE/Makefile.mgw"
# every source file must be 88d45a2's, but for that tag line (and plain has none to differ)
changed="$(git -C "$GLTREE" diff --name-only "$BASE_FULL" -- \
  $(git -C "$GLTREE" ls-tree -r --name-only "$BASE_FULL" | grep -E '\.(c|h|S|s|def|rc|mgw)$|(^|/)sources$|(^|/)Makefile') | tr '\n' ' ')"
if [ -n "$SUFFIX" ]; then
  [ "$changed" = "src/mesa/drivers/glide/fxdd.c " ] || die "sources differ from $BASE beyond fxdd.c's tag: $changed"
  nl="$(git -C "$GLTREE" diff -U0 "$BASE_FULL" -- src/mesa/drivers/glide/fxdd.c | grep -c '^[-+][^-+]')"
  [ "$nl" = 2 ] || die "fxdd.c differs from $BASE in more than its tag line ($nl changed lines)"
else
  [ -z "$changed" ] || die "sources differ from $BASE: $changed"
fi
# untracked C or asm in the build directories would not be compiled (make lists its sources), but say so
extra="$(git -C "$GLTREE" ls-files --others --exclude-standard -- src include | grep -E '\.(c|h|S|s)$' || true)"
[ -z "$extra" ] || die "untracked sources in the clone: $extra"

# ---- the mode's own object ------------------------------------------------------------------------
if [ "$MODE" = gen ]; then
  ${CROSS}gcc -c $CODEGEN -DNDEBUG -Wall -Werror -DRETROGL_PGO_GEN \
    -o "$CAND/obj/fxpgo.o" "$GLTREE/src/mesa/drivers/glide/fxpgo.c" || die "fxpgo.c did not compile"
  syms="$(${CROSS}nm "$CAND/obj/fxpgo.o")"
  for s in "T ___wrap_grBufferSwap@4" "U ___real_grBufferSwap@4" "U ___gcov_dump" "U ___gcov_reset"; do
    grep -q " $s\$" <<<"$syms" || die "fxpgo.o lacks '$s'"
  done
elif [ "$MODE" = audit ]; then
  ${CROSS}gcc -c $CODEGEN -DNDEBUG -Wall -Werror -DRETROGL_THREAD_AUDIT \
    -o "$CAND/obj/fxaudit.o" "$GLTREE/src/mesa/drivers/glide/fxaudit.c" || die "fxaudit.c did not compile"
  syms="$(${CROSS}nm "$CAND/obj/fxaudit.o")"
  for s in "T ___cyg_profile_func_enter" "T ___cyg_profile_func_exit" "U _fxMesaSwapBuffers@0"; do
    grep -q " $s\$" <<<"$syms" || die "fxaudit.o lacks '$s'"
  done
fi

# ---- build ---------------------------------------------------------------------------------------------
echo "== pgo_build $NAME: $DRVVER, log $LOG"
MK=(make -C "$GLTREE" -f Makefile.mgw FX=1 X86=1 CPU=pentium3 TUNE=pentium4 GLIDE="$GLTREE/glide3"
    CC="$MCC" AR="$MAR" RANLIB="$MRANLIB" DLLTOOL="${CROSS}dlltool"
    AS="${CROSS}gcc -c -x assembler-with-cpp" RC="${CROSS}windres")
[ -n "$MLD" ] && MK+=(LD="$MLD")
{
  echo "pgo_build.sh $MODE ${PROFDIR:+$PROFDIR }$NAME at $STAMP"
  echo "clone $GLTREE HEAD $(git -C "$GLTREE" rev-parse HEAD) base $BASE_FULL"
  echo "gcc: $(${CROSS}gcc --version | head -1); ld: $(${CROSS}ld --version | head -1)"
  echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"
  printf 'make:'; printf ' %q' "${MK[@]}"; echo
  echo "PGO_NOPROF=${NOPROF:-(none)} PGO_HOTALL=$HOTALL"
} > "$LOG"
make -C "$GLTREE" -f Makefile.mgw clean >>"$LOG" 2>&1 || true
rm -f "$GLTREE/lib/opengl32.dll"
t0=$(date +%s.%N)
"${MK[@]}" -j"$(nproc)" >>"$LOG" 2>&1 || { tail -30 "$LOG" >&2; die "make failed ($LOG)"; }
t1=$(date +%s.%N)
SECS=$(python3 -c "print(round($t1 - $t0, 1))")
DLL="$GLTREE/lib/opengl32.dll"
[ -f "$DLL" ] || die "make produced no $DLL"

# ---- the log's verdicts -----------------------------------------------------------------------------
WARN=$(grep -c 'warning:' "$LOG" || true)
TYPEMM=$(grep -c 'lto-type-mismatch\|-Wodr' "$LOG" || true)
grep -q 'does not start with profile prefix' "$LOG" && die "a source path is outside -fprofile-prefix-path ($LOG)"
if [ "$MODE" = use ]; then
  MISSING=$(grep -c 'profile count data file not found' "$LOG" || true)
  # -Wmissing-profile's other form: a unit's .gcda is there but holds no record for a function. libgcov
  # writes a record for EVERY function of a unit, so a whole profile never gives it; a .gcda cut short (a
  # dump killed mid-write, a full disk) does, and gcc then builds those functions with no counts and only
  # warns (the review, 2026-12-23: a truncated copy of the host profile, 5156 of 5184 records, gave 260
  # such warnings and passed every other verdict)
  MISSINGFN=$(grep -c 'not found in profile data' "$LOG" || true)
  MISMATCH=$(grep -c 'coverage-mismatch\|control flow checksum\|profile data .* does not match\|source locations for function' "$LOG" || true)
  CORRUPT=$(grep -c 'corrupted profile info' "$LOG" || true)
  [ "$MISSING" = 0 ] || die "$MISSING translation unit(s) found no .gcda in the profile - wrong profile or mapping ($LOG)"
  [ "$MISSINGFN" = 0 ] || die "$MISSINGFN function(s) have no record in their unit's .gcda - a truncated or partial profile ($LOG)"
  [ "$MISMATCH" = 0 ] || die "$MISMATCH coverage mismatch(es): the profile was not made by this source ($LOG)"
  [ "$CORRUPT" = 0 ] || die "corrupted profile info ($LOG)"
fi
# the commands make ran (the log's header lines are ours)
RAN="$(sed -n '7,$p' "$LOG")"
case "$MODE" in
  plain|gen|audit) ! grep -q -- '-flto' <<<"$RAN" || die "-flto in the $MODE build ($LOG)";;
  *) grep -qE -- "(${CROSS}gcc|/pgo_cc\.sh) -flto" <<<"$RAN" || die "no -flto compile in the $MODE build ($LOG)";;
esac
if [ -n "$NOPROF" ]; then
  for f in $NOPROF; do
    [ "$(grep -cx "noprof $f" "$PGO_CC_LOG")" = 1 ] || die "PGO_NOPROF: $f was not compiled exactly once without the profile ($PGO_CC_LOG)"
  done
  [ "$(wc -l < "$PGO_CC_LOG")" = "$(wc -w <<<"$NOPROF")" ] || die "PGO_NOPROF: unexpected lines in $PGO_CC_LOG"
fi
grep -E -- "${CROSS}(gcc-)?(ar|ranlib)( |\$)" <<<"$RAN" >/dev/null && ARCHIVES=yes || ARCHIVES=no

# ---- check under a temporary name, then into place ------------------------------------------------------
MD5="$(md5sum < "$DLL" | cut -c1-32)"
SIZE=$(stat -c %s "$DLL")
FINAL="$HERE/opengl32_retail_v$VER-${NAME}_${MD5:0:8}.dll"
TMP="$HERE/.incoming-$NAME-$STAMP.dll"
cp "$DLL" "$TMP"
[ "$(md5sum < "$TMP" | cut -c1-32)" = "$MD5" ] || { rm -f "$TMP"; die "the copy into $HERE did not read back"; }
CHECKOUT="$CAND/logs/$NAME-$STAMP.check.txt"
if ! python3 -B "$CHECKER" "$TMP" "$NAME" --ref "$REF" --json "$CAND/logs/$NAME-$STAMP.check.json" > "$CHECKOUT" 2>&1; then
  cat "$CHECKOUT" >&2
  mv "$TMP" "$CAND/failed/opengl32_retail_v$VER-${NAME}_${MD5:0:8}.dll"
  die "$NAME failed its checks; the DLL is in $CAND/failed/, not here"
fi
mv "$TMP" "$FINAL"
[ "$(md5sum < "$FINAL" | cut -c1-32)" = "$MD5" ] || die "$FINAL did not read back"
(cd "$HERE" && md5sum opengl32_retail_v*.dll | sort -k2) > "$HERE/MD5SUMS.tmp" && mv "$HERE/MD5SUMS.tmp" "$HERE/MD5SUMS"

# ---- the record ---------------------------------------------------------------------------------------------
REC="$HERE/builds/$NAME.txt"
{
  echo "variant $NAME  ($MODE)  GL_VERSION tag [voodoo-cleanroom $DRVVER]"
  echo "dll $(basename "$FINAL")  md5 $MD5  size $SIZE bytes"
  echo "built $STAMP by pgo_build.sh $MODE${PROFDIR:+ $PROFDIR} $([ "$MODE" = use ] && echo "$NAME")"
  echo "clone HEAD $(git -C "$GLTREE" rev-parse --short=7 HEAD) (base $BASE)"
  echo "toolchain $(${CROSS}gcc --version | head -1) / $(${CROSS}ld --version | head -1)"
  echo "SOURCE_DATE_EPOCH $SOURCE_DATE_EPOCH (8b5f1da7's link time)"
  echo "make CC=$MCC"
  if [ -n "$MLD" ]; then echo "make LD=$MLD"; else echo "make LD=(the Makefile default, LD = \$(CC))"; fi
  echo "make AR=$MAR RANLIB=$MRANLIB (archives made: $ARCHIVES)"
  echo "stock CFLAGS (Makefile.mgw): -Wall $CODEGEN -DNDEBUG + Mesa's -D/-I flags"
  echo "make wall time ${SECS} s (-j$(nproc)); compiler warnings $WARN; lto-type-mismatch/odr warnings $TYPEMM"
  if [ "$MODE" = use ]; then
    echo "profile $PROFDIR -> $PROFCOPY ($(ls "$PROFCOPY" | wc -l) .gcda, md5 list $PROFCOPY.src.md5)"
    echo "profile verdicts: missing-profile $MISSING, missing-function $MISSINGFN, coverage mismatches $MISMATCH, corrupted $CORRUPT"
    echo "compiled without the profile (PGO_NOPROF, via pgo_cc.sh): ${NOPROF:-(none)}"
    echo "every executed block counted hot (PGO_HOTALL=1, --param=hot-bb-count-ws-permille=1000): $([ "$HOTALL" = 1 ] && echo yes || echo no)"
  fi
  echo "checks (pgocheck.py):"
  sed 's/^/  /' "$CHECKOUT"
} > "$REC"
cat "$CHECKOUT"
echo "record $REC"
echo "DLL $FINAL"
echo "MD5 $MD5"
