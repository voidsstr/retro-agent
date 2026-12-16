#!/usr/bin/env bash
# relink_at_base.sh <glide-tree> <outdir> <imagebase> [c|asm]
#
# Evidence tool (2026-12-16, asmglide): rebuild ONE h5 variant's objects exactly
# as voodoo-cleanroom/build-stack.sh does (same H5ARGS; the asm variant adds
# USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1), then relink them exactly as its
# dual_abi_relink does, but at a FORCED image base and into <outdir>, so the
# result can be byte-compared with a DLL that was linked at another path.
#
# Why: the relink runs with --enable-auto-image-base, and ld derives that base
# from a hash of the OUTPUT PATH, so two links of the same objects in two
# checkouts differ in every relocated address. Forcing the other DLL's base
# leaves only the link time (COFF header + export directory) and the PE
# checksum - see relink_vs_deployed.txt (9 bytes, all three fields).
#
# build-stack.sh is the source of truth for the flags; this copy is pinned to it
# by tests/python/test_h5_glide_asm_build.py. Serial make (fxbldno.h is
# generated), cleaned before and after; the tracked glide.res that `make clean`
# deletes is restored.
set -euo pipefail
GTREE=$1; OUTD=$2; BASE=$3; VAR=${4:-c}
CROSS=i686-w64-mingw32-
HOSTFIX='HOST_CFLAGS=$(filter-out -m32 -mcpu=% -mtune=% -DFX_DLL_ENABLE -DHWC_EXT_INIT=% -march=%,$(CFLAGS))'
GLIDEOPT='OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse'
LDFIX='LDFLAGS=-shared -m32 -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias'
DTFIX='DLLTOOL_FLAGS=--as-flags=--32 -m i386'
H5ARGS=(CROSS="$CROSS" FX_GLIDE_HW=h5 FXGASM_CROSS=1 "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT")
EXTRA=(); [ "$VAR" = asm ] && EXTRA=(USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1)
unset MAKEFLAGS MFLAGS MAKELEVEL || true
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" clean >/dev/null 2>&1 || true
make -j1 -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" "${EXTRA[@]}" >/dev/null 2>&1
D="$GTREE/glide3x/h5"; def="$D/lib/glide3x.def"; us="$OUTD/glide3x_us.def"
mkdir -p "$OUTD"
python3 - "$def" "$us" <<'PY'
import re,sys
src=open(sys.argv[1]).read().splitlines(); out=list(src); al=[]
for line in src:
    m=re.match(r'\s*(\w+@\d+)\s+@\d+\s*$', line)
    if m: al.append("    _%s = %s"%(m.group(1), m.group(1)))
open(sys.argv[2],"w").write("\n".join(out+al)+"\n")
PY
objs=$(find -L "$D" -name "*.o" | sort -u | tr '\n' ' ')
# shellcheck disable=SC2086
${CROSS}gcc -shared -m32 -static-libgcc -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias \
  -Wl,--image-base="$BASE" -o "$OUTD/glide3x.dll" "$us" $objs \
  -luser32 -lkernel32 -lddraw -lgdi32 -ldxguid -ladvapi32
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" clean >/dev/null 2>&1 || true
git -C "$GTREE" checkout -- glide3x/h5/glide3/src/glide.res 2>/dev/null || true
md5sum "$OUTD/glide3x.dll"
