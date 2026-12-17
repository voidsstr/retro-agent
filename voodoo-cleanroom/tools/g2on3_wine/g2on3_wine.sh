#!/usr/bin/env bash
# g2on3_wine.sh - OFF-BOX check of our Glide 2 -> Glide 3 layer (fork
# voidsstr/retro3dfx-glide, glide2x/g2on3): build glide2x.dll, a recording fake
# glide3x.dll generated from the DLL's own G3_FUNCS table (gen_g3rec.py), and
# g2on3_smoke.exe, then run the smoke test under Wine (retro-wine:bookworm).
# Proves exports/ABI, zero-copy vertices and every translation the smoke
# test checks - nothing about a Voodoo.
#
#   bash voodoo-cleanroom/tools/g2on3_wine/g2on3_wine.sh [glide fork dir] [outdir]
#
# Exit 0 = RESULT fail=0.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VCR="$(cd "$HERE/../.." && pwd)"
FORK="${1:-$VCR/build/retro3dfx-glide}"
OUT="${2:-$VCR/out/g2on3_wine}"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
[ -f "$FORK/glide2x/g2on3/g2on3.c" ] || { echo "NO g2on3 SOURCE at $FORK/glide2x/g2on3 - nothing tested"; exit 2; }
mkdir -p "$OUT"
make -s -C "$FORK/glide2x/g2on3"
cp "$FORK/glide2x/g2on3/glide2x.dll" "$OUT/"
python3 "$HERE/gen_g3rec.py" "$FORK/glide2x/g2on3/g2on3.c" "$OUT/g3rec.c"
${CROSS}gcc -shared -O1 -Wall -o "$OUT/glide3x.dll" "$OUT/g3rec.c" -Wl,--add-stdcall-alias
${CROSS}gcc -O1 -Wall -o "$OUT/g2on3_smoke.exe" "$HERE/g2on3_smoke.c"
cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEDLLOVERRIDES="mscoree,mshtml="
timeout 180 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w && FX_G2ON3_LOG='Z:\w\g2on3.log' timeout 120 wine g2on3_smoke.exe glide2x.dll 2>/dev/null
EOS
chmod +x "$OUT/run.sh"
rm -f "$OUT/smoke.txt" "$OUT/g2on3.log"
timeout 600 docker run --rm --init -v "$OUT:/w" "$IMAGE" /w/run.sh | tr -d '\r' | tee "$OUT/smoke.txt"
grep -q '^RESULT pass=[1-9][0-9]* fail=0$' "$OUT/smoke.txt" || { echo "SMOKE TEST FAILED (see $OUT/smoke.txt)"; exit 1; }
echo "g2on3 smoke: PASS"
