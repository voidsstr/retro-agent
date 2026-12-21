#!/bin/bash
# .124, 2026-12-21: once after_chain.sh has ended (texround gate, cfg 7 filter round), stack-profile
# DOOM 3 (d3stk/run_d3stk.sh: cfg 5, its own clean boot, its own hold).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1221
echo "queue2 start $(date +%H:%M:%S)"
while pgrep -f "[a]fter_chain.sh" > /dev/null; do sleep 60; done
echo "after-chain ended $(date +%H:%M:%S)"
bash $P/d3stk/run_d3stk.sh > $P/d3stk/run_d3stk.log 2>&1 || echo "!!! d3stk rc=$?"
tail -30 $P/d3stk/run_d3stk.log
echo "queue2 done $(date +%H:%M:%S)"
