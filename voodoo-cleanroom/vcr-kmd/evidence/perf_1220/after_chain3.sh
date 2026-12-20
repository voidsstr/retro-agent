#!/bin/bash
# After after_chain2.sh (pid given) on .124 (clean-room lane, 2026-12-20):
#   asm_rtcw/run_asm_rtcw.sh - the asm h5 Glide (094g x86) against the C build in RtCW and Quake III,
#   its own clean cfg 5 boot (which also leaves the box at cfg 5 after chain2's 4x AA round).
# Runs only if chain2 reached its end ("chain2 done").
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1220
PREV=${1:?pid of after_chain2.sh}
echo "waiting for after_chain2.sh (pid $PREV) $(date +%H:%M:%S)"
while kill -0 "$PREV" 2>/dev/null; do sleep 20; done
echo "chain2 ended $(date +%H:%M:%S)"
tail -3 $P/after_chain2.log
grep -q "^chain2 done" $P/after_chain2.log || { echo "!!! chain2 did not reach its end - chain3 not run"; exit 1; }
sleep 30
bash $P/asm_rtcw/run_asm_rtcw.sh > $P/asm_rtcw/run_asm_rtcw.log 2>&1
echo "asm rtcw rc=$? $(date +%H:%M:%S)"
echo "chain3 done $(date +%H:%M:%S)"
