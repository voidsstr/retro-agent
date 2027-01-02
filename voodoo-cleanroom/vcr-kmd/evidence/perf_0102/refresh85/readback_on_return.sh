#!/bin/bash
# Read-only: wait (up to 48 h) for .124's agent to answer again after the 11:50 loss, settle 5 min, then
# read the stack back against stack_before.json. Writes stack_return.txt and box_state_return.txt here.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_0102/refresh85
end=$(( $(date +%s) + 48 * 3600 ))
until python3 scripts/fleet/boxbusy.py 192.168.1.124 --timeout 15 > /dev/null 2>&1 \
      || timeout 5 bash -c 'echo > /dev/tcp/192.168.1.124/9898' 2>/dev/null; do
  [ "$(date +%s)" -lt "$end" ] || { echo "$(date '+%F %T') gave up after 48 h" > $S/stack_return.txt; exit 1; }
  sleep 60
done
sleep 300
echo "agent back, read $(date '+%F %T')" > $S/stack_return.txt
PYTHONDONTWRITEBYTECODE=1 python3 $S/stack.py --compare $S/stack_before.json >> $S/stack_return.txt 2>&1
PYTHONDONTWRITEBYTECODE=1 python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate/box_state.py \
  --glide 1a9c053b --icd db0685a6 > $S/box_state_return.txt 2>&1
