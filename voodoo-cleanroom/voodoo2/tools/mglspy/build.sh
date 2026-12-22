#!/usr/bin/env bash
# build.sh - mglspy, the GL shim that logs what a game asks of its MiniGL (../g2rec/README.md):
#
#   bash voodoo-cleanroom/voodoo2/tools/mglspy/build.sh [outdir]   (default tools/mglspy/out/)
#     -> <outdir>/mglspy.dll
#
# The recorder runtime and the generator are g2rec's (../g2rec/rec_rt.h, rec_core.h, gen.py);
# this directory holds only the GL signature table (glsigs.txt, from mkglsigs.py) and the
# GL-specific hooks. Fails the build (../g2rec/audit.py) if the DLL:
#   - holds an instruction a P54C lacks, or any x87 instruction but the stubs' fnstcw;
#   - does not export exactly minigl/exports.txt's 368 names, each at its ordinal;
#   - imports from anything but KERNEL32 and USER32 (the MiniGL is loaded at the first call).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REC="$HERE/../g2rec"
OUT="$(mkdir -p "${1:-$HERE/out}" && cd "${1:-$HERE/out}" && pwd)"
X=i686-w64-mingw32-
LIST="$HERE/../../../minigl/exports.txt"
mkdir -p "$OUT"
python3 "$REC/gen.py" mglspy "$HERE/glsigs.txt" "$LIST" "$OUT"
CFLAGS=(-O2 -march=pentium -mtune=pentium -Wall -Wextra -Wno-unused-parameter -fno-builtin
        -fno-tree-loop-distribute-patterns -fno-stack-protector -fno-asynchronous-unwind-tables
        -I"$HERE" -I"$REC")
${X}gcc "${CFLAGS[@]}" -c "$OUT/mglspy.c" -o "$OUT/mglspy.o"
${X}as --32 "$OUT/stubs.s" -o "$OUT/stubs.o"
# a fixed base: --enable-auto-image-base hashes the output path (the bytes would depend on it)
${X}gcc -shared -nostdlib -Wl,--no-insert-timestamp -Wl,--image-base,0x62c00000 -e _DllMain@12 \
    -o "$OUT/mglspy.dll" "$OUT/mglspy.o" "$OUT/stubs.o" "$OUT/mglspy.def" -lkernel32 -luser32
SOURCE_DATE_EPOCH=0 ${X}strip -s "$OUT/mglspy.dll"
python3 "$REC/audit.py" "$OUT/mglspy.dll" --exports "$LIST" --ordinals \
    --imports KERNEL32.dll,USER32.dll --x87 fnstcw
md5sum "$OUT/mglspy.dll"
