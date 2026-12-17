#!/bin/bash
# FXT1 encoder A/B on the host: Mesa 6.2's encoder vs the 0.1.98 fxt1e encoder,
# both from ONE retro3dfx-gl clone (the old one is the same file built with
# -DFXT1_MESA_ENCODER), decoded by Mesa's decoder; i686 mingw build run under
# wine, because the fork's codec assumes a 32-bit `unsigned long`.
#
#   bash voodoo-cleanroom/tools/fxt1bench/run.sh [OUTDIR]
#
# Writes OUTDIR/metrics_{best,fast,mesa}.txt (RETROGL_FXT1ENC unset/fast/mesa)
# and OUTDIR/xcheck.txt (the host pin tests/native/fxt1_mesa_pin.h against the
# fork's own decoder and old encoder). Real textures are read READ-ONLY from
# the share (/mnt/retro-share, DOOM 3 pk4 + Quake III pk3) into OUTDIR/raw.
# Needs: i686-w64-mingw32-gcc, docker image retro-wine:bookworm, python3 + Pillow.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
F="${F:-$REPO/voodoo-cleanroom/build/retro3dfx-gl}"
OUT="$(mkdir -p "${1:-/tmp/fxt1bench}" && cd "${1:-/tmp/fxt1bench}" && pwd)"
CC=i686-w64-mingw32-gcc
INC="-I$F/include -I$F/src/mesa -I$F/src/mesa/main -I$F/src/mesa/glapi -I$F/src/mesa/math"
OPT="-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse"   # the ICD's flags
grep -q FXT1E-BEGIN "$F/src/mesa/main/texcompress_fxt1.c" || { echo "FATAL: $F has no fxt1e encoder"; exit 1; }
mkdir -p "$OUT/raw" "$OUT/bin"
python3 -I "$HERE/prep_tex.py" "$OUT/raw" > "$OUT/textures.txt"
B="$OUT/bin"
$CC $OPT $INC -w -c "$F/src/mesa/main/texcompress_fxt1.c" -o "$B/new.o"
$CC $OPT $INC -w -DFXT1_MESA_ENCODER -Dfxt1_encode=fxt1_encode_old -Dfxt1_decode_1=fxt1_decode_1_old \
    -D_mesa_init_texture_fxt1=_old_init -D_mesa_texformat_rgb_fxt1=_old_a -D_mesa_texformat_rgba_fxt1=_old_b \
    -c "$F/src/mesa/main/texcompress_fxt1.c" -o "$B/old.o"
$CC -O2 -c "$HERE/stubs.c" -o "$B/stubs.o"
$CC -O2 -c "$HERE/metrics.c" -o "$B/metrics.o"
$CC $OPT -w -I"$REPO/tests/native" -c "$HERE/xcheck.c" -o "$B/xcheck.o"   # same FP flags as old.o
$CC "$B/metrics.o" "$B/new.o" "$B/old.o" "$B/stubs.o" -o "$B/metrics.exe" -lm
$CC "$B/xcheck.o" "$B/new.o" "$B/old.o" "$B/stubs.o" -o "$B/xcheck.exe" -lm
ARGS=$(awk '{printf " /o/raw/%s.raw:%s:%s", $1, $2, $3}' "$OUT/textures.txt")
for m in best fast mesa; do
  e=""; [ "$m" = best ] || e="$m"
  docker run --rm -e "RETROGL_FXT1ENC=$e" -v "$OUT:/o" -w /o/bin retro-wine:bookworm \
    wine metrics.exe $ARGS 2>/dev/null > "$OUT/metrics_$m.txt"
done
docker run --rm -v "$OUT:/o" -w /o/bin retro-wine:bookworm wine xcheck.exe $ARGS 2>/dev/null > "$OUT/xcheck.txt"
cat "$OUT/metrics_best.txt" "$OUT/xcheck.txt"
