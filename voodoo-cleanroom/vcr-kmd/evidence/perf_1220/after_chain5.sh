#!/bin/bash
# After after_chain4.sh (pid given) on .124 (clean-room lane, 2026-12-20):
#   ubcolor/gate/run_ubgate.sh - the ICD UBCOLOR / STRIPS=2 gate in Quake II, DOOM 3, Counter-Strike 1.6
#   and Serious Sam TSE, Quake II pictures, then the TRILIST gate's Counter-Strike 1.6 arm. Its own
#   clean cfg 5 boot (the first round's safe-reboot).
# Runs only if chain4 reached its end ("chain4 done") and its TLSFAST stage exited 0.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1220
PREV=${1:?pid of after_chain4.sh}
echo "waiting for after_chain4.sh (pid $PREV) $(date +%H:%M:%S)"
while kill -0 "$PREV" 2>/dev/null; do sleep 20; done
echo "chain4 ended $(date +%H:%M:%S)"
tail -3 $P/after_chain4.log
grep -q "^chain4 done" $P/after_chain4.log || { echo "!!! chain4 did not reach its end - chain5 not run"; exit 1; }
grep -q "^tlsfast rc=0" $P/after_chain4.log || { echo "!!! the TLSFAST stage did not exit 0 - chain5 not run"; exit 1; }
sleep 30
bash $P/ubcolor/gate/run_ubgate.sh > $P/ubcolor/gate/run_ubgate.log 2>&1
echo "ubgate rc=$? $(date +%H:%M:%S)"
echo "chain5 done $(date +%H:%M:%S)"
