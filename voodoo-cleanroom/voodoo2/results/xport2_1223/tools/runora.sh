#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# runora.sh <oracle> <input> <tag> <outdir> - the oracle's stdout with " serial=+N" removed:
# md5, line count and the count of each directive it prints
set -uo pipefail
ora=$1 in=$2 tag=$3 out=$4
"$ora" < "$in" 2>"$out/$tag.err" | sed -E 's/ serial=\+[0-9]+$//' |
    tee >(md5sum | cut -c1-32 > "$out/$tag.md5") |
    awk '{c[$1]++} END {for (k in c) printf "%s %d\n", k, c[k]}' | sort > "$out/$tag.counts"
echo "${PIPESTATUS[0]}" > "$out/$tag.rc"
