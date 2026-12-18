#!/usr/bin/env bash
# vcrsplash_wine.sh - OFF-BOX check of OUR Glide splash plugin (3dfxspl3.dll,
# fork voidsstr/retro3dfx-glide branch retro3dfx-splash,
# glide3x/h5/glide3/splash): build it, a recording fake glide3x.dll
# (g3splrec.c, which copies gsst.c doSplash()'s calling sequence) and
# splash_smoke.exe, and run the smoke test under Wine (retro-wine:bookworm)
# twice: with the fake named glide3x.dll, and renamed g3alt.dll (the plugin
# must find Glide through its caller, not the file name).
# Proves exports, the call sequence, the drawing state, the off switches,
# buffer clean-up and unload - nothing about a Voodoo.
#
#   bash voodoo-cleanroom/tools/vcrsplash_wine/vcrsplash_wine.sh <splash source dir> [outdir]
#
# Exit 0 = both runs RESULT fail=0.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VCR="$(cd "$HERE/../.." && pwd)"
SRC="${1:-$VCR/build/retro3dfx-glide/glide3x/h5/glide3/splash}"
OUT="${2:-$VCR/out/vcrsplash_wine}"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
[ -f "$SRC/vcrsplash.c" ] || { echo "NO splash SOURCE at $SRC - nothing tested"; exit 2; }
mkdir -p "$OUT"
make -s -C "$SRC" >/dev/null
cp "$SRC/3dfxspl3.dll" "$OUT/"
${CROSS}gcc -shared -O1 -Wall -o "$OUT/glide3x.dll" "$HERE/g3splrec.c" -Wl,--add-stdcall-alias
cp "$OUT/glide3x.dll" "$OUT/g3alt.dll"
${CROSS}gcc -O1 -Wall -o "$OUT/splash_smoke.exe" "$HERE/splash_smoke.c"
cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEDLLOVERRIDES="mscoree,mshtml="
timeout 180 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w
for g in glide3x.dll g3alt.dll; do
  echo "=== $g"
  timeout 120 wine splash_smoke.exe $g 2>/dev/null
done
EOS
chmod +x "$OUT/run.sh"
rm -f "$OUT/smoke.txt"
timeout 600 docker run --rm --init -v "$OUT:/w" "$IMAGE" /w/run.sh | tr -d '\r' | tee "$OUT/smoke.txt"
n=$(grep -c '^RESULT pass=[1-9][0-9]* fail=0$' "$OUT/smoke.txt" || true)
[ "$n" = 2 ] || { echo "SMOKE TEST FAILED (see $OUT/smoke.txt)"; exit 1; }
echo "vcrsplash smoke: PASS"
