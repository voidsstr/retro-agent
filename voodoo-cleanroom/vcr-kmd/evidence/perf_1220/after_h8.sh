#!/bin/bash
# After H8 (run_h8.sh, pid given) on .124, in order (clean-room lane, 2026-12-20):
#   1. tris/run_tris.sh   - glidelab tris: what a triangle costs to send (list vs strips), cfg 0 and 5
#   2. strips/run_strips.sh - ICD 0.1.102-strips1 A-B in Quake III and RtCW, cfg 5, no reboot, then
#                           frozen-frame pictures strips off/on; puts 0.1.100 back
#   3. trilist/gate/run_gate.sh - the h5 Glide TRILIST gate (its own clean cfg 5 boot)
# Each step holds .124 off autodeploy itself. A tris session that could not confirm glidelab gone
# (a wedge) stops the chain: the next steps would only meet a stuck board.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1220
H8=${1:?pid of run_h8.sh}
echo "waiting for H8 (pid $H8) $(date +%H:%M:%S)"
while kill -0 "$H8" 2>/dev/null; do sleep 20; done
echo "H8 ended $(date +%H:%M:%S)"
sleep 30
bash $P/tris/run_tris.sh > $P/tris/run_tris.log 2>&1; rc=$?
echo "tris rc=$rc $(date +%H:%M:%S)"
if grep -q '"wedged": true' $P/tris/run_tris.log $P/tris/*.log 2>/dev/null; then
  echo "!!! a tris session left glidelab unconfirmed - chain stopped"; exit 1
fi
sleep 30
bash $P/strips/run_strips.sh > $P/strips/run_strips.log 2>&1
echo "strips rc=$? $(date +%H:%M:%S)"
sleep 30
bash $P/trilist/gate/run_gate.sh > $P/trilist/gate/run_gate.log 2>&1
echo "gate rc=$? $(date +%H:%M:%S)"
echo "chain done $(date +%H:%M:%S)"
