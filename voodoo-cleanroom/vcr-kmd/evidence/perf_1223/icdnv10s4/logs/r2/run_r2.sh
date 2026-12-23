#!/bin/bash
# the S4 review's R2 runs: the instrumented DLL (scratch, never committed) on DOOM 3 demo1,
# flat without the trace (run 41), then our ICD with RETROGL_NV10 unset and r_renderer arb (run 42)
set -u
F=/tmp/claude-1000/s/853737761776/scratchpad/nv10s4/finish
DLL=$F/r2/build/icd.dll
for spec in "41 icdnt" "42 icdarb"; do
  set -- $spec
  echo "== run $1 arm $2 start $(date -u +%T)"
  NV10S0E_ARM=$2 NV10S0E_CFG='wait 2300;vid_restart;wait 120;quit' \
    bash $F/r2/d3wine.sh $DLL $F/d3w/d3 $F/d3w $1 2300 1000
  echo "== run $1 arm $2 end $(date -u +%T) rc=$?"
done
