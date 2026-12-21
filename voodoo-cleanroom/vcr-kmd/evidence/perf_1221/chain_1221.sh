#!/bin/bash
# .124, 2026-12-21: wait for the Glide 094i no-AA gate (glide094i/run_gate.sh) to end, then the
# ICD 0.1.104 release gate in the same cfg 5 boot (icd0104/run_gate.sh), then the 094i AA gate
# (glide094i/run_gate_aa.sh: cfg 7, 6 and 8, one clean safe-reboot boot each, through
# v56k_aa_round.py). Each step releases its own deployhold before the next takes one.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1221
echo "chain start $(date +%H:%M:%S)"
while pgrep -f "[g]lide094i/run_gate.sh" > /dev/null; do sleep 60; done
echo "no-AA gate ended $(date +%H:%M:%S)"
bash $P/icd0104/run_gate.sh > $P/icd0104/run_gate.log 2>&1 || echo "!!! icd0104 gate rc=$?"
tail -25 $P/icd0104/run_gate.log
bash $P/glide094i/run_gate_aa.sh > $P/glide094i/run_gate_aa.log 2>&1 || echo "!!! 094i AA gate rc=$?"
tail -25 $P/glide094i/run_gate_aa.log
echo "chain done $(date +%H:%M:%S)"
