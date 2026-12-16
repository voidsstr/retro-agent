#!/usr/bin/env bash
# compare_commits.sh <fork-clone> <base-commit> <head-commit> <workdir> [c|asm ...]
#
# Evidence tool (2026-12-16, asmglide review fixes): which Glide OBJECTS change
# between two fork commits, for one or both h5 variants - so "the A/B DLL is the
# reviewed 104fa84 asm build plus exactly these commits" is a listing, not a
# claim.
#
# Both commits are built in ONE temporary directory, one after the other, each
# exported there with `git archive` (read-only on the clone: no worktree entry
# is ever added to it - an interrupted run used to leave a stale one behind)
# (same path, same flags: the objects differ only where the source does; the
# release build has no -g, and __LINE__ shifts show up as differing objects of
# the files that were edited, nothing else). Per variant and commit the objects
# are copied to <workdir>/<commit>/<variant>/ and relinked by relink_at_base.sh's
# recipe at a FORCED base (0x66cc0000, the base of this directory's DLLs), so
# each DLL can also be compared with the committed evidence copy by
# tools/glide_dll_check.py --same-code.
#
# Flags: build-stack.sh is the source of truth; this copy is pinned to it by
# tests/python/test_h5_glide_asm_build.py. Prints the report; exit 0.
set -euo pipefail
FORK=$1; BASEC=$2; HEADC=$3; WORK=$4; shift 4
if [ $# -gt 0 ]; then VARIANTS=("$@"); else VARIANTS=(c asm); fi
CROSS=i686-w64-mingw32-
HOSTFIX='HOST_CFLAGS=$(filter-out -m32 -mcpu=% -mtune=% -DFX_DLL_ENABLE -DHWC_EXT_INIT=% -march=%,$(CFLAGS))'
GLIDEOPT='OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse'
LDFIX='LDFLAGS=-shared -m32 -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias'
DTFIX='DLLTOOL_FLAGS=--as-flags=--32 -m i386'
H5ARGS=(CROSS="$CROSS" FX_GLIDE_HW=h5 FXGASM_CROSS=1 "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT")
IMAGE_BASE=0x66cc0000
unset MAKEFLAGS MFLAGS MAKELEVEL || true
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd)
TREE="$WORK/tree"          # the ONE path both commits are built at

build_one(){   # commit variant
  local C=$1 V=$2 EXTRA=() D out
  [ "$V" = asm ] && EXTRA=(USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1)
  rm -rf "$TREE"; mkdir -p "$TREE"
  git -C "$FORK" archive "$C" | tar -x -C "$TREE"
  ln -sfn ../swlibs "$TREE/glide3x/swlibs"
  make -C "$TREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" clean >/dev/null 2>&1 || true
  make -j1 -C "$TREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" "${EXTRA[@]}" >/dev/null 2>"$WORK/make_${C}_${V}.log"
  D="$TREE/glide3x/h5"; out="$WORK/$C/$V"
  mkdir -p "$out/obj"
  (cd "$D" && find -L . -name "*.o" | sort -u | while read -r o; do
     mkdir -p "$out/obj/$(dirname "$o")"; cp "$o" "$out/obj/$o"; done)
  python3 - "$D/lib/glide3x.def" "$out/glide3x_us.def" <<'PY'
import re,sys
src=open(sys.argv[1]).read().splitlines(); out=list(src); al=[]
for line in src:
    m=re.match(r'\s*(\w+@\d+)\s+@\d+\s*$', line)
    if m: al.append("    _%s = %s"%(m.group(1), m.group(1)))
open(sys.argv[2],"w").write("\n".join(out+al)+"\n")
PY
  # shellcheck disable=SC2046
  ${CROSS}gcc -shared -m32 -static-libgcc -Wl,--enable-auto-image-base -Wl,--no-undefined \
    -Wl,--add-stdcall-alias -Wl,--image-base="$IMAGE_BASE" -o "$out/glide3x.dll" "$out/glide3x_us.def" \
    $(find -L "$D" -name "*.o" | sort -u) -luser32 -lkernel32 -lddraw -lgdi32 -ldxguid -ladvapi32
  rm -rf "$TREE"
}

for V in "${VARIANTS[@]}"; do
  for C in "$BASEC" "$HEADC"; do build_one "$C" "$V"; done
done

echo "== compare_commits.sh $BASEC -> $HEADC ($(git -C "$FORK" rev-parse --short "$BASEC") -> $(git -C "$FORK" rev-parse --short "$HEADC"))"
echo "== source: git diff --stat"
git -C "$FORK" diff --stat "$BASEC" "$HEADC" | sed 's/^/   /'
echo "== commits"
git -C "$FORK" log --oneline "$BASEC..$HEADC" | sed 's/^/   /'
for V in "${VARIANTS[@]}"; do
  A="$WORK/$BASEC/$V/obj"; B="$WORK/$HEADC/$V/obj"
  n=$(cd "$A" && find . -name "*.o" | wc -l)
  echo "== variant $V: $n objects at $BASEC"
  ( cd "$A" && find . -name "*.o" | sort ) > "$WORK/a.lst"
  ( cd "$B" && find . -name "*.o" | sort ) > "$WORK/b.lst"
  comm -23 "$WORK/a.lst" "$WORK/b.lst" | sed 's/^/   only at base: /'
  comm -13 "$WORK/a.lst" "$WORK/b.lst" | sed 's/^/   only at head: /'
  # nasm stamps the build time into each object's COFF header (TimeDateStamp,
  # bytes 4-7); gas writes 0. The linker drops it, so it is masked here and
  # counted separately.
  python3 - "$A" "$B" "$WORK/a.lst" "$WORK/b.lst" <<'PY'
import sys
from pathlib import Path
A, B = Path(sys.argv[1]), Path(sys.argv[2])
common = sorted(set(Path(sys.argv[3]).read_text().split()) & set(Path(sys.argv[4]).read_text().split()))
same, stamp, diff = 0, 0, []
for o in common:
    a, b = (A / o).read_bytes(), (B / o).read_bytes()
    if a == b:
        same += 1
    elif len(a) == len(b) and a[:4] + a[8:] == b[:4] + b[8:]:
        stamp += 1
    else:
        diff.append(o)
print(f"   identical: {same}; identical but for nasm's COFF timestamp: {stamp}; differ: {len(diff)}")
for o in diff:
    print(f"   DIFFERS: {o}")
PY
  for C in "$BASEC" "$HEADC"; do
    echo "   $C $V DLL (base $IMAGE_BASE): $(md5sum < "$WORK/$C/$V/glide3x.dll" | cut -c1-32)"
  done
done
