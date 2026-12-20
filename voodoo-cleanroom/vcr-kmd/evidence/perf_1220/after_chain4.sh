#!/bin/bash
# After after_chain3.sh (pid given) on .124 (clean-room lane, 2026-12-20):
#   tlsfast/run_tlsfast.sh - the h5 Glide TLSFAST candidate (926b4a46) against FX_GLIDE_TLSFAST=0 and
#   the deployed d2c099dc, RtCW and Quake III at 1024x768x16, its own clean cfg 5 boot.
# Runs only if chain3 reached its end ("chain3 done").
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1220
PREV=${1:?pid of after_chain3.sh}
echo "waiting for after_chain3.sh (pid $PREV) $(date +%H:%M:%S)"
while kill -0 "$PREV" 2>/dev/null; do sleep 20; done
echo "chain3 ended $(date +%H:%M:%S)"
tail -3 $P/after_chain3.log
grep -q "^chain3 done" $P/after_chain3.log || { echo "!!! chain3 did not reach its end - chain4 not run"; exit 1; }
sleep 30
bash $P/tlsfast/run_tlsfast.sh > $P/tlsfast/run_tlsfast.log 2>&1
echo "tlsfast rc=$? $(date +%H:%M:%S)"
echo "chain4 done $(date +%H:%M:%S)"
