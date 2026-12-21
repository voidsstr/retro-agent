#!/bin/bash
# .124, 2026-12-21: once chain_1221.sh has ended (094i no-AA gate, ICD 0.1.104 gate, 094i AA gate), run the
# ICD 0.1.105 texround gate (icd0105tr/run_gate.sh: cfg 5, its own clean boot) and then the cfg-7 overlay
# filter / LOD dither round (aafilt/run_round.sh: its own clean boot). Each takes and releases its own hold.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1221
echo "after-chain start $(date +%H:%M:%S)"
while pgrep -f "[c]hain_1221.sh" > /dev/null; do sleep 60; done
echo "chain ended $(date +%H:%M:%S)"
bash $P/icd0105tr/run_gate.sh > $P/icd0105tr/run_gate.log 2>&1 || echo "!!! texround gate rc=$?"
tail -30 $P/icd0105tr/run_gate.log
bash $P/aafilt/run_round.sh > $P/aafilt/run_round.log 2>&1 || echo "!!! aafilt round rc=$?"
tail -40 $P/aafilt/run_round.log
echo "after-chain done $(date +%H:%M:%S)"
