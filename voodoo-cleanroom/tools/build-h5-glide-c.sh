#!/usr/bin/env bash
# build-h5-glide-c.sh <retro3dfx-glide tree> <out dll> [extra make args...]
#
# Builds ONE glide3x.dll for the Voodoo 4/5 (h5) with the C triangle setup,
# exactly the way build-stack.sh builds out/glide3x_h5.dll (the build .124 runs:
# fork 104fa84 = md5 0fa2da0a, "C triangle setup, build-stack.sh flags"):
#   FX_GLIDE_HW=h5 FXGASM_CROSS=1, OPTFLAGS -O2 -ffast-math -march=pentium3
#   -mtune=pentium3 -mfpmath=sse, the HOSTFIX/LDFIX/DTFIX overrides, then the
#   dual-ABI relink (grFoo@N AND _grFoo@N exports) with -static-libgcc.
# Serial make on purpose: a parallel make races on the generated fxbldno.h.
# The tree is cleaned before and after, so it never mixes objects of two
# variants (the Makefile tracks no headers).
set -euo pipefail
GTREE="$(cd "$1" && pwd)"; OUTDLL="$2"; shift 2
CROSS=i686-w64-mingw32-
command -v ${CROSS}gcc >/dev/null || { echo "FATAL: ${CROSS}gcc missing"; exit 1; }
unset MAKEFLAGS MFLAGS MAKELEVEL || true
ln -sfn ../swlibs "$GTREE/glide3x/swlibs"
HOSTFIX='HOST_CFLAGS=$(filter-out -m32 -mcpu=% -mtune=% -DFX_DLL_ENABLE -DHWC_EXT_INIT=% -march=%,$(CFLAGS))'
GLIDEOPT='OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse'
LDFIX='LDFLAGS=-shared -m32 -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias'
DTFIX='DLLTOOL_FLAGS=--as-flags=--32 -m i386'
H5ARGS=(CROSS="$CROSS" FX_GLIDE_HW=h5 FXGASM_CROSS=1 "$HOSTFIX" "$LDFIX" "$DTFIX" "$GLIDEOPT" "$@")
LOG="$(mktemp)"
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" clean >/dev/null 2>&1 || true
if ! make -j1 -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" >"$LOG" 2>&1; then
  echo "BUILD FAILED"; tail -40 "$LOG"; exit 1
fi
grep -E "warning:" "$LOG" | grep -iE "ghsr|hsr" || true
# dual_abi_relink, as build-stack.sh does it
D="$GTREE/glide3x/h5"; def="$D/lib/glide3x.def"; us="$D/lib/glide3x_us.def"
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
  -o "$D/lib/glide3x.dll" "$us" $objs \
  -luser32 -lkernel32 -lddraw -lgdi32 -ldxguid -ladvapi32 >"$LOG" 2>&1 \
  || { echo "dual_abi relink FAILED"; cat "$LOG"; exit 1; }
mkdir -p "$(dirname "$OUTDLL")"
cp "$D/lib/glide3x.dll" "$OUTDLL"
make -C "$GTREE/glide3x" -f Makefile.mingw "${H5ARGS[@]}" clean >/dev/null 2>&1 || true
rm -f "$LOG"
md5sum "$OUTDLL"
