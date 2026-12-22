#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# run.sh - mglx's smoke test under Wine (plan section 6.3, WP9). Part of mglx
# (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
#
# Builds mglx.dll (make dll: no .buildnum bump), g2rec's FAKE glide2x.dll (it logs every
# Glide call and answers it itself: no Voodoo) and mglsmoke.exe, then runs mglsmoke's three
# modes in docker image retro-wine-gl:bookworm (Wine 8, Xvfb inside the container, no
# network). Everything lands in the output folder and stays there: the two logs of each
# mode, smoke_<mode>.txt and run.txt (what the container printed).
#
#   bash voodoo-cleanroom/minigl/wine/run.sh [outdir]       (default: minigl/out/wine, gitignored)
#   MGLX_DLL=<a built mglx.dll> bash .../run.sh              test that DLL instead of building one
#
# Exit 0 = "main rc=0" with RESULT pass=N fail=0, "strict rc=3" (MGLX_STRICT=1 ended the
# process at the first stub) and "strictcheck rc=0" with RESULT pass=N fail=0.
# Exit 2 = a tool is missing (docker, the image, mingw): NOTHING was tested, and it says so.
# Touches no fleet machine, no VM and no X display of the host.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MGL="$(cd "$HERE/.." && pwd)"
VCR="$(cd "$MGL/.." && pwd)"
OUT="$(mkdir -p "${1:-$MGL/out/wine}" && cd "${1:-$MGL/out/wine}" && pwd)"
IMAGE="${MGLX_WINE_IMAGE:-retro-wine-gl:bookworm}"
CROSS=i686-w64-mingw32-
export PYTHONDONTWRITEBYTECODE=1

command -v "${CROSS}gcc" >/dev/null || { echo "NO ${CROSS}gcc - mglsmoke NOT built, NOT run"; exit 2; }
command -v docker >/dev/null || { echo "NO docker - mglsmoke NOT run under Wine"; exit 2; }
docker image inspect "$IMAGE" >/dev/null 2>&1 ||
    { echo "NO docker image $IMAGE - mglsmoke NOT run under Wine"; exit 2; }

rm -f "$OUT"/*.log "$OUT"/smoke_*.txt "$OUT/run.txt" "$OUT/mglsmoke.exe" "$OUT/mglx.dll" \
      "$OUT/glide2x.dll" "$OUT/exports.txt" "$OUT/container.sh"
if [ -n "${MGLX_DLL:-}" ]; then
    cp "$MGLX_DLL" "$OUT/mglx.dll"
    echo "mglx: $MGLX_DLL (given)" >"$OUT/build.txt"
else
    make -s -C "$MGL" dll OUT="$OUT/mglx" >"$OUT/build.txt" 2>&1 ||
        { cat "$OUT/build.txt"; echo "mglx did NOT build - nothing run"; exit 1; }
    cp "$OUT/mglx/mglx.dll" "$OUT/mglx.dll"
fi
bash "$VCR/voodoo2/tools/g2rec/build.sh" "$OUT/g2rec" >>"$OUT/build.txt" 2>&1 ||
    { cat "$OUT/build.txt"; echo "g2rec did NOT build - nothing run"; exit 1; }
cp "$OUT/g2rec/fake/glide2x.dll" "$OUT/glide2x.dll"
"${CROSS}gcc" -std=gnu99 -O1 -Wall -Wextra -Wno-unused-parameter -Wno-missing-field-initializers \
    -o "$OUT/mglsmoke.exe" "$HERE/mglsmoke.c" -lgdi32 -luser32 >>"$OUT/build.txt" 2>&1 ||
    { cat "$OUT/build.txt"; echo "mglsmoke did NOT build - nothing run"; exit 1; }
cp "$MGL/exports.txt" "$OUT/exports.txt"
{
    echo "mglx.dll    $(md5sum <"$OUT/mglx.dll" | cut -d' ' -f1) $(stat -c %s "$OUT/mglx.dll") B"
    echo "glide2x.dll $(md5sum <"$OUT/glide2x.dll" | cut -d' ' -f1) $(stat -c %s "$OUT/glide2x.dll") B (g2rec fake)"
} | tee -a "$OUT/build.txt"

# the container's side: Xvfb on its own display inside the container, a fresh 32-bit prefix
cat >"$OUT/container.sh" <<'EOS'
#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32 DISPLAY=:7
mkdir -p /tmp/home/wp32
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
sleep 2
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w
run() { name=$1; shift; timeout 600 wine mglsmoke.exe "$@"; echo "$name rc=$?"; }
run main main
run strict strict
run strictcheck strictcheck
EOS
chmod +x "$OUT/container.sh"
NAME="mglsmoke-$$-$(date +%s)"
rc=0
timeout 1500 docker run --rm --init --network none --name "$NAME" --user "$(id -u):$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/container.sh 2>&1 | tr -d '\r' | tee "$OUT/run.txt" || rc=$?
if [ "$rc" -ne 0 ]; then
    docker rm -f "$NAME" >/dev/null 2>&1 || true   # ours, by the name we gave it
    echo "the container did not finish (rc $rc) - see $OUT/run.txt"
fi

ok=1
grep -qx 'main rc=0' "$OUT/run.txt" || { echo "FAIL: main did not exit 0"; ok=0; }
grep -qE '^RESULT pass=[1-9][0-9]* fail=0$' "$OUT/smoke_main.txt" 2>/dev/null ||
    { echo "FAIL: smoke_main.txt has no RESULT ... fail=0"; ok=0; }
grep -qx 'strict rc=3' "$OUT/run.txt" || { echo "FAIL: MGLX_STRICT=1 did not end the run with exit code 3"; ok=0; }
grep -qx 'strictcheck rc=0' "$OUT/run.txt" || { echo "FAIL: strictcheck did not exit 0"; ok=0; }
grep -qE '^RESULT pass=[1-9][0-9]* fail=0$' "$OUT/smoke_strictcheck.txt" 2>/dev/null ||
    { echo "FAIL: smoke_strictcheck.txt has no RESULT ... fail=0"; ok=0; }
if [ "$ok" = 1 ]; then
    echo "mglsmoke under Wine: PASS ($(grep -c '^ok ' "$OUT/smoke_main.txt") main checks," \
         "$(grep -c '^ok ' "$OUT/smoke_strictcheck.txt") strict checks; logs in $OUT)"
    exit 0
fi
grep -h '^FAIL' "$OUT"/smoke_*.txt 2>/dev/null | head -40 || true
echo "mglsmoke under Wine: FAILED (logs in $OUT)"
exit 1
