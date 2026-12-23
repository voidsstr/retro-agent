#!/bin/sh
# SPDX-License-Identifier: MIT
# build.sh <outdir> - pkttime.exe and the recorder DLL, from ONE `make dll` of mglx.
# Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../../README.md.
#
#   <outdir>/mglx/                 `make -C minigl dll OUT=<outdir>/mglx`: mglx.dll and its objects
#   <outdir>/pkttime.exe           pkttime.c + the DLL's own emit_pkt.c.o, emit_x87.S.o, xform.c.o
#                                  and mem.c.o (the same files, not a rebuild), and emit_x87u.S.o
#                                  when the tree has it (F7); .full: with symbols
#   <outdir>/mglx_rec.dll          the DLL's objects with mgl_emit_pkt renamed mgl_emit_pkt_real in
#                                  a copy of emit_pkt.c.o, and pktrec.o: records the batches
#                                  (MGLX_PKTREC); for a Wine run only, never for a fleet box
#   <outdir>/build.txt             the md5s and the flags
#
# pkttime.c and pktrec.c take the DLL's CFLAGS from the Makefile itself (make --eval), so the
# two cannot drift. Exit 0 built, 1 failed.
set -eu
[ $# -ge 1 ] || { echo "usage: build.sh <outdir>"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
MGL=$(cd "$HERE/../.." && pwd)
mkdir -p "$1"
OUT=$(cd "$1" && pwd)
CROSS=${CROSS:-i686-w64-mingw32-}
CC=${CROSS}gcc
OBJCOPY=${CROSS}objcopy
STRIP=${CROSS}strip
B="$OUT/mglx"
O="$B/obj"

make -s -C "$MGL" dll OUT="$B" >"$OUT/make.txt" 2>&1 || { cat "$OUT/make.txt"; echo "mglx did NOT build"; exit 1; }
mk() { make -s --no-print-directory -C "$MGL" OUT="$B" --eval "pkt-print: ; @echo $1" pkt-print; }
CFLAGS=$(mk '$(CFLAGS)')
LDFLAGS=$(mk '$(LDFLAGS)')
GIT=$(mk '$(GIT_HASH)$(GIT_DIRTY)')
[ -n "$CFLAGS" ] && [ -n "$LDFLAGS" ] || { echo "could not read the Makefile's flags"; exit 1; }
for o in emit_pkt.c.o emit_x87.S.o xform.c.o mem.c.o; do
    [ -f "$O/$o" ] || { echo "no $O/$o - the DLL was built without step C's asm?"; exit 1; }
done
# plan F7: emit_x87u.S's opt-in bodies (pass UX, MGLX_EMIT=asmu), when the tree has them
XU=""
[ -f "$O/emit_x87u.S.o" ] && XU="$O/emit_x87u.S.o"

# shellcheck disable=SC2086
$CC $CFLAGS -DPT_X87U=$([ -n "$XU" ] && echo 1 || echo 0) -I"$MGL/src" -I"$HERE" -c "$HERE/pkttime.c" \
    -o "$OUT/pkttime.o"
# shellcheck disable=SC2086
$CC -nostdlib -mconsole -e _pkt_start@0 -Wl,--no-insert-timestamp \
    -Wl,--major-subsystem-version,4 -Wl,--minor-subsystem-version,0 \
    -Wl,--major-os-version,4 -Wl,--minor-os-version,0 \
    -o "$OUT/pkttime.full.exe" "$OUT/pkttime.o" "$O/emit_pkt.c.o" "$O/emit_x87.S.o" $XU \
    "$O/xform.c.o" "$O/mem.c.o" -lkernel32 -luser32 -lgcc
SOURCE_DATE_EPOCH=0 $STRIP -s -o "$OUT/pkttime.exe" "$OUT/pkttime.full.exe"

# the recorder: every object of the DLL, emit_pkt.c.o's entry renamed
mkdir -p "$OUT/rec"
$OBJCOPY --redefine-sym _mgl_emit_pkt=_mgl_emit_pkt_real "$O/emit_pkt.c.o" "$OUT/rec/emit_pkt_real.o"
# shellcheck disable=SC2086
$CC $CFLAGS -DMGLX_GIT="\"$GIT\"" -I"$MGL/src" -I"$HERE" -c "$HERE/pktrec.c" -o "$OUT/rec/pktrec.o"
OBJS=""
for f in "$O"/*.o; do
    [ "$(basename "$f")" = emit_pkt.c.o ] && continue
    OBJS="$OBJS $f"
done
# linked from inside the DLL's own OUT, as the Makefile links mglx.dll
# shellcheck disable=SC2086
(cd "$B" && $CC $LDFLAGS -o "$OUT/mglx_rec.dll.full" $OBJS "$OUT/rec/emit_pkt_real.o" \
    "$OUT/rec/pktrec.o" mglx.def -lgcc -lkernel32 -luser32 libglide2x.a)
SOURCE_DATE_EPOCH=0 $STRIP -s -o "$OUT/mglx_rec.dll" "$OUT/mglx_rec.dll.full"

{
    echo "mglx $(md5sum <"$B/mglx.dll" | cut -d' ' -f1) $B/mglx.dll (git $GIT)"
    echo "pkttime $(md5sum <"$OUT/pkttime.exe" | cut -d' ' -f1) $OUT/pkttime.exe"
    echo "recorder $(md5sum <"$OUT/mglx_rec.dll" | cut -d' ' -f1) $OUT/mglx_rec.dll"
    echo "cflags $CFLAGS"
} >"$OUT/build.txt"
cat "$OUT/build.txt"
