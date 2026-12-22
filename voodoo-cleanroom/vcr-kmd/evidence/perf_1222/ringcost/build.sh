#!/bin/bash
# build.sh - ringcost.exe for the ring-cost step, from voodoo-cleanroom/vcr-kmd/tools/ringcost.c (ours, MIT).
# glidelab's compiler and flags (vcr-kmd/Makefile: i686-w64-mingw32-gcc, -march=i586, -static) with
# -O2 -Wall -Wextra -Werror and XP's WINVER, as vcrctl; no Glide. -march=i586 gives the compiler no
# SSE, SSE2 or MMX of its own - ringcost's MMX, PREFETCHW and FEMMS are inline asm behind CPUID bits.
# No date in the exe (the sources' md5 instead): the same source and compiler build the same bytes.
# The Makefile and out/ are not touched. Writes, in this folder:
#   ringcost_<md8>.exe   NOT committed (CLAUDE.md: never commit a binary) - rebuilt from the source
#   ringcost.md5         "<md5>  ringcost_<md8>.exe" - committed; run_ringcost.sh runs only that exe
#   exe_check.txt        exe_check.py's verdict on it - committed
# An older ringcost_*.exe here is left alone (a queued run may name it); ringcost.md5 decides.
#   bash build.sh        exit 0 = built and every exe_check holds
#   RINGCOST_OUT=<dir> bash build.sh   writes those three files into <dir> instead (the regression test
#                        rebuilds there and compares: the committed md5 must be what the sources build)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(git -C "$HERE" rev-parse --show-toplevel)
OUT=${RINGCOST_OUT:-$HERE}
mkdir -p "$OUT"
SRC=$ROOT/voodoo-cleanroom/vcr-kmd/tools/ringcost.c
CC=i686-w64-mingw32-gcc
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
LOGIC=$ROOT/voodoo-cleanroom/vcr-kmd/tools/ringcost_logic.h
SRCMD5=$(cat "$SRC" "$LOGIC" | md5sum | cut -c1-32)     # both sources, in that order
$CC -O2 -Wall -Wextra -Werror -march=i586 -DWINVER=0x0501 -D_WIN32_WINNT=0x0501 \
    -DRC_SRC_MD5="\"$SRCMD5\"" -I"$ROOT/voodoo-cleanroom/vcr-kmd/tools" \
    "$SRC" -o "$TMP/ringcost.exe" -static -Wl,--no-insert-timestamp
$CC --version | head -1 > "$TMP/cc.txt"
M=$(md5sum < "$TMP/ringcost.exe" | cut -c1-32)
NAME=ringcost_${M:0:8}.exe
python3 -B "$HERE/exe_check.py" "$TMP/ringcost.exe" > "$TMP/check.txt" 2>&1 || { cat "$TMP/check.txt"; echo "!!! exe_check failed - nothing written"; exit 1; }
cp "$TMP/ringcost.exe" "$OUT/$NAME"
echo "$M  $NAME" > "$OUT/ringcost.md5"
{ echo "# exe_check.py on $NAME (md5 $M), built by build.sh from sources md5 $SRCMD5 (ringcost.c + ringcost_logic.h) with $(cat "$TMP/cc.txt")"
  sed "s#$TMP/ringcost.exe#$NAME#" "$TMP/check.txt"; } > "$OUT/exe_check.txt"
cat "$OUT/exe_check.txt"
echo "built $OUT/$NAME"
