#!/bin/sh
# SPDX-License-Identifier: MIT
# pktref_build.sh <fork checkout> <unpacked|packed> <outdir> - build the fork's packet oracle
# (fork_pktref and fork_pktref_seq: glide2x/cvg/glide/pktref/build.sh of our Glide 2 fork,
# GPL, run as a black box) in ONE colour form, and prove which form it built.
#
#   unpacked  the fork compiled with GLIDE_PACKED_RGB=0: R, G, B and A each a float word, no
#             packed-colour bit - what 3184842/e2706dd ship (results/iter1222) and what the
#             transport build on top of them (xport2) sends. build.sh's "native" target.
#   packed    GLIDE_PACKED_RGB=1, one ARGB word: the first transport branch (26b5243). Its
#             "check" target: the oracle's own examples are packed and are compared too.
#
# The fork's build.sh names its defines in one line and finds its sources from its own path
# ($0). It is run from its own text with that one define set to the form asked for and $0
# pointing at the real file, so NOTHING is written into the fork checkout and nothing of its
# source is copied here. The define must appear exactly once, or this refuses (exit 2).
# Then the post-condition: the built fork_pktref_seq is asked for paramIndex 0x01 (RGB only)
# and must answer paramMask 0x00000400 (unpacked) or 0x10000400 (packed); anything else is a
# failure (exit 1), never a silently wrong oracle.
#
# Prints "oracle <outdir>/fork_pktref_seq colour=<form> fork=<short hash or 'export'>".
# Exit 0 built and proven; 1 the build or the proof failed; 2 usage, or no fork checkout.
set -eu
FORK=${1:-}
FORM=${2:-}
OUT=${3:-}
case $FORM in unpacked) WANT=0 PM=00000400 TARGET=native ;;
              packed) WANT=1 PM=10000400 TARGET=check ;;
              *) echo "usage: pktref_build.sh <fork checkout> <unpacked|packed> <outdir>" >&2; exit 2 ;; esac
[ -n "$OUT" ] || { echo "usage: pktref_build.sh <fork checkout> <unpacked|packed> <outdir>" >&2; exit 2; }
B="$FORK/glide2x/cvg/glide/pktref/build.sh"
[ -f "$B" ] || { echo "NO fork checkout with the packet oracle at $FORK ($B)" >&2; exit 2; }
B=$(cd "$(dirname "$B")" && pwd)/build.sh
n=$(grep -o -- '-DGLIDE_PACKED_RGB=[01]' "$B" | wc -l | tr -d ' ')
[ "$n" = 1 ] || { echo "$B names -DGLIDE_PACKED_RGB= $n times, not once - NOT built" >&2; exit 2; }
SCRIPT=$(sed "s/-DGLIDE_PACKED_RGB=[01]/-DGLIDE_PACKED_RGB=$WANT/" "$B")
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
sh -c "$SCRIPT" "$B" "$TARGET" "$OUT" >"$OUT/build.txt" 2>&1 ||
    { cat "$OUT/build.txt" >&2; echo "the fork's packet oracle did NOT build ($FORM)" >&2; exit 1; }
SEQ="$OUT/fork_pktref_seq"
[ -x "$SEQ" ] || { echo "no $SEQ after the build" >&2; exit 1; }
got=$(printf 'state paramIndex=0x01 cull=disable\n' | "$SEQ" |
      sed -n 's/^layout .*paramMask=0x\([0-9a-f]*\).*/\1/p' | head -1)
[ "$got" = "$PM" ] ||
    { echo "the oracle built as $FORM answers paramMask 0x$got for RGB, not 0x$PM" >&2; exit 1; }
echo "oracle $SEQ colour=$FORM fork=$(git -C "$FORK" rev-parse --short HEAD 2>/dev/null || echo export)"
