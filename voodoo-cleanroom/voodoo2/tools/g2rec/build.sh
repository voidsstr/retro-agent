#!/usr/bin/env bash
# build.sh - g2rec, the recording glide2x.dll (README.md), in both modes:
#
#   bash voodoo-cleanroom/voodoo2/tools/g2rec/build.sh [outdir]     (default tools/g2rec/out/)
#     -> <outdir>/glide2x.dll       proxy: logs, then forwards to G2NEXT.DLL
#     -> <outdir>/fake/glide2x.dll  fake:  logs, then answers itself (no Voodoo)
#
# One signature table (sigs.txt) serves both. Fails the build (audit.py) if a DLL:
#   - holds an instruction a P54C lacks (CMOV, MMX/SSE registers, FCOMI, SYSENTER) - .243 is one;
#   - holds any x87 instruction but the stubs' fnstcw (and, in fake mode, the one flds of
#     guFogTableIndexToW's canned answer);
#   - does not export exactly ../g2shot/exports.txt (3dfx's glide2x 3.02.02 list) plus the
#     fork's private _fxV2XGetTransport@4 (g2rec_xport.h: forwarded in proxy mode, a memory
#     FIFO in fake mode - never imported from G2NEXT.DLL, so 3dfx's glide2x still loads);
#   - imports from anything but G2NEXT.DLL (proxy only: exactly the list), KERNEL32 and USER32.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$(mkdir -p "${1:-$HERE/out}" && cd "${1:-$HERE/out}" && pwd)"
X=i686-w64-mingw32-
LIST="$HERE/../g2shot/exports.txt"
mkdir -p "$OUT/fake"
python3 "$HERE/gen.py" g2rec "$HERE/sigs.txt" "$LIST" "$OUT"
${X}dlltool -m i386 -d "$OUT/g2next.def" -l "$OUT/libg2next.a"
# plan section 5.2: P54C code, no C runtime. -fno-tree-loop-distribute-patterns: a loop must
# never become a memset/memcpy call (there is no C runtime to provide one).
CFLAGS=(-O2 -march=pentium -mtune=pentium -Wall -Wextra -Wno-unused-parameter -fno-builtin
        -fno-tree-loop-distribute-patterns -fno-stack-protector -fno-asynchronous-unwind-tables
        -I"$HERE")
${X}gcc "${CFLAGS[@]}" -c "$OUT/g2rec.c" -o "$OUT/g2rec.o"
${X}gcc "${CFLAGS[@]}" -DG2REC_FAKE -c "$OUT/g2rec.c" -o "$OUT/fake/g2rec.o"
${X}as --32 "$OUT/stubs.s" -o "$OUT/stubs.o"
${X}as --32 "$OUT/fakestubs.s" -o "$OUT/fakestubs.o"
# a fixed base: --enable-auto-image-base hashes the output path, so the bytes would depend on
# where the DLL was built
LDFLAGS=(-shared -nostdlib -Wl,--no-insert-timestamp -Wl,--image-base,0x62a00000 -e _DllMain@12)
${X}gcc "${LDFLAGS[@]}" -o "$OUT/glide2x.dll" "$OUT/g2rec.o" "$OUT/stubs.o" "$OUT/g2rec.def" \
    -L"$OUT" -lg2next -lkernel32 -luser32
${X}gcc "${LDFLAGS[@]}" -o "$OUT/fake/glide2x.dll" "$OUT/fake/g2rec.o" "$OUT/stubs.o" \
    "$OUT/fakestubs.o" "$OUT/g2rec.def" -lkernel32 -luser32
SOURCE_DATE_EPOCH=0 ${X}strip -s "$OUT/glide2x.dll" "$OUT/fake/glide2x.dll"

python3 "$HERE/audit.py" "$OUT/glide2x.dll" --exports "$LIST" --extra _fxV2XGetTransport@4 \
    --imports G2NEXT.DLL,KERNEL32.dll,USER32.dll --next G2NEXT.DLL --x87 fnstcw
python3 "$HERE/audit.py" "$OUT/fake/glide2x.dll" --exports "$LIST" --extra _fxV2XGetTransport@4 \
    --imports KERNEL32.dll,USER32.dll --x87 fnstcw,flds
md5sum "$OUT/glide2x.dll" "$OUT/fake/glide2x.dll"
