#!/bin/bash
# check_lines.txt from batch3's run folders (scratch, deleted afterwards): per run, how many of its
# icdlogs carry lever D's FXDF_CHECK line (every one the candidate DLL wrote) and the ones that do
# not (the probes' reference-DLL arms: 0.1.105, S4's 0.1.107-nv10, 0.1.106 - by design), then
# every check line, counted.  usage: bash checklines.sh <folder holding X1 X2 M1 X1t X2t M1t>
W=${1:?usage: checklines.sh <run folder parent>}
P='RETROGL_DEFER check'
for n in X1 X2 M1 X1t X2t M1t; do
  all=$(find "$W/$n" -name '*.icdlog' | wc -l)
  with=$(grep -rl "$P (FXDF_CHECK" "$W/$n" --include='*.icdlog' | wc -l)
  echo "== $n: $all icdlog(s), $with with the check line; without it (reference-DLL arms):"
  for f in $(find "$W/$n" -name '*.icdlog' | sort); do
    grep -q "$P (FXDF_CHECK" "$f" || echo "   ${f#$W/}"
  done
  grep -rh "$P" "$W/$n" --include='*.icdlog' | sort | uniq -c
done
