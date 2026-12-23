#!/bin/bash
# build.sh - build cswarm's two box tools, check them, and leave them here as <tool>_<md5 8>.exe
# (cswarm step, .124, clean-room lane, 2026-12-23). Host only; no box, no share.
#
#   bash build.sh            build twice (the second build must give the same bytes), check, name, list
#
# Build line (README.md records it with the source md5s):
#   i686-w64-mingw32-gcc -O2 -march=pentium3 -mtune=pentium4 -Wall -Wextra -o <tool>.exe <tool>.c \
#       -s -Wl,--no-insert-timestamp
# -s strips the symbol table; --no-insert-timestamp keeps the PE header free of the build time, so the
# same source gives the same md5 on every rebuild (checked below). Every exe is then put through
# exechk.py (XP SP3 imports, subsystem version, no SSE2 / MMX, its own version format string "<tool> v%d").
# The exes are NEVER committed: .gitignore here ignores *.exe.
set -u
cd "$(dirname "$0")" || exit 2
HERE=$(pwd)
CC=i686-w64-mingw32-gcc
FLAGS=(-O2 -march=pentium3 -mtune=pentium4 -Wall -Wextra)
LINK=(-s -Wl,--no-insert-timestamp)
# scratch: $TMPDIR when set, else .tmp/ in this folder (gitignored) - never anywhere else
T0=${TMPDIR:-$HERE/.tmp}
mkdir -p "$T0" || exit 2
W=$(mktemp -d "$T0/cswarm-build.XXXXXX") || exit 2
trap 'rm -rf "$W"' EXIT
rc=0
echo "compiler: $($CC --version | head -1)"
echo "objdump:  $(i686-w64-mingw32-objdump --version | head -1)"
for t in cpuloop memtrim; do
    src_md5=$(md5sum < "$t.c" | cut -c1-32)
    for n in 1 2; do
        if ! $CC "${FLAGS[@]}" -o "$W/${t}_$n.exe" "$t.c" "${LINK[@]}" 2> "$W/${t}_$n.err"; then
            echo "!!! $t: the build failed"; cat "$W/${t}_$n.err"; rc=1; continue 2
        fi
    done
    if [ -s "$W/${t}_1.err" ]; then echo "!!! $t: the compiler warned:"; cat "$W/${t}_1.err"; rc=1; fi
    m1=$(md5sum < "$W/${t}_1.exe" | cut -c1-32)
    m2=$(md5sum < "$W/${t}_2.exe" | cut -c1-32)
    if [ "$m1" != "$m2" ]; then echo "!!! $t: two builds differ ($m1 / $m2): not reproducible"; rc=1; fi
    if ! python3 exechk.py "$W/${t}_1.exe" --expect "$t v%d"; then rc=1; continue; fi
    out="${t}_${m1:0:8}.exe"
    for old in "${t}"_????????.exe; do
        [ -e "$old" ] && [ "$old" != "$out" ] && echo "    (an older build is here: $old - left alone)"
    done
    cp "$W/${t}_1.exe" "$out"
    [ "$(md5sum < "$out" | cut -c1-32)" = "$m1" ] || { echo "!!! $out: copy differs"; rc=1; }
    echo "$t: source $src_md5 -> $HERE/$out  md5 $m1  $(stat -c %s "$out") bytes"
done
[ $rc = 0 ] && echo "BUILD OK" || echo "BUILD FAILED"
exit $rc
