#!/bin/bash
# OUR h5 Glide (clean-room lane): build an exported fork tree as build-stack.sh builds its h5 variants (the
# same make arguments, the same dual-ABI relink), with the shadow FIFO and the FIFOSTAT trace compiled OUT
# (-DGLIDE_SHADOWFIFO=0 -DGLIDE_FIFOSTAT=0). offdiff.py then compares the DLL with 094k's.
#   usage: [IMAGE_BASE=0x...] build_off.sh <tree> <c|x86> <out.dll> [nasm bin dir, for x86]
# IMAGE_BASE: link at the reference DLL's base (offdiff.py insists on it). Without it ld's auto image base
# hashes the output PATH, and a base that happens to cover a code constant (0x66666667, the /10 magic)
# reads that constant as an address in one DLL only.
# <tree> is a scratch export of the commit, built in place, e.g.
#   git -C <clone> archive <commit> glide3x/Makefile.mingw glide3x/h5/glide3/src glide3x/h5/minihwc \
#       glide3x/h5/incsrc glide3x/h5/cinit glide3x/h5/lib swlibs | tar -x -C <tree>
set -euo pipefail
T=${1:?tree}; VARIANT=${2:?c or x86}; OUTDLL=${3:?out.dll}; NASMBIN=${4:-}
ln -sfn ../swlibs "$T/glide3x/swlibs"
CROSS=i686-w64-mingw32-
HOSTFIX='HOST_CFLAGS=$(filter-out -m32 -mcpu=% -mtune=% -DFX_DLL_ENABLE -DHWC_EXT_INIT=% -march=%,$(CFLAGS))'
LDFIX='LDFLAGS=-shared -m32 -Wl,--enable-auto-image-base -Wl,--no-undefined -Wl,--add-stdcall-alias'
DTFIX='DLLTOOL_FLAGS=--as-flags=--32 -m i386'
# OFF_DEFINES: the switches; a test sets it to less to show offdiff catches a build that keeps the code
OFF_DEFINES=${OFF_DEFINES--DGLIDE_SHADOWFIFO=0 -DGLIDE_FIFOSTAT=0}
OPT="OPTFLAGS=-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse $OFF_DEFINES"
EXTRA=()
if [ "$VARIANT" = x86 ]; then
  [ -n "$NASMBIN" ] && export PATH="$NASMBIN:$PATH"
  EXTRA=(USE_X86=1 USE_3DNOW=1 USE_MMX=1 USE_SSE=1)
fi
make -C "$T/glide3x" -f Makefile.mingw CROSS="$CROSS" FX_GLIDE_HW=h5 FXGASM_CROSS=1 "$HOSTFIX" "$LDFIX" "$DTFIX" "$OPT" \
  ${EXTRA[@]+"${EXTRA[@]}"} >"$T/build_off.log" 2>&1 || { tail -30 "$T/build_off.log"; exit 1; }
D=$T/glide3x/h5
python3 - "$D/lib/glide3x.def" "$D/lib/glide3x_us.def" <<'PY'
import re,sys
src=open(sys.argv[1]).read().splitlines(); out=list(src); al=[]
for line in src:
    m=re.match(r'\s*(\w+@\d+)\s+@\d+\s*$', line)
    if m: al.append("    _%s = %s"%(m.group(1), m.group(1)))
open(sys.argv[2],"w").write("\n".join(out+al)+"\n")
PY
objs=$(find -L "$D" -name "*.o" | sort -u | tr '\n' ' ')
BASE=(-Wl,--enable-auto-image-base)
[ -n "${IMAGE_BASE:-}" ] && BASE=(-Wl,--image-base="$IMAGE_BASE")
${CROSS}gcc -shared -m32 -static-libgcc "${BASE[@]}" -Wl,--no-undefined -Wl,--add-stdcall-alias \
  -o "$OUTDLL" "$D/lib/glide3x_us.def" $objs -luser32 -lkernel32 -lddraw -lgdi32 -ldxguid -ladvapi32
md5sum "$OUTDLL"
