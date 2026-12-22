#!/bin/bash
# .124, 2026-12-21: once chain_1221_never.sh has ended, run the steps QUEUE.txt lists, one at a time, in its
# order, each only once its folder holds READY. The list is re-read before every step, so a step can be
# added or made READY while this runs. Ends when every listed step is done, or when none has been
# runnable for 3 hours (the rest are still waiting on a review).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
P=voodoo-cleanroom/vcr-kmd/evidence/perf_1221
touch $P/QUEUE.done
echo "queue-main-c start $(date +%H:%M:%S)"
while pgrep -f "[c]hain_1221.sh" > /dev/null; do sleep 60; done
echo "chain ended $(date +%H:%M:%S)"
idle=0
while :; do
  next=""; pending=0
  while read -r dir script; do
    case "$dir" in ''|'#'*) continue;; esac
    grep -qx "$dir" $P/QUEUE.done && continue
    pending=$((pending + 1))
    if [ -z "$next" ] && [ -f "$P/$dir/READY" ] && [ -f "$P/$script" ]; then next="$dir $script"; fi
  done < $P/QUEUE.txt
  [ "$pending" = 0 ] && break
  if [ -z "$next" ]; then
    [ "$idle" -ge 10800 ] && { echo "nothing runnable for 3 h; $pending step(s) not READY"; break; }
    sleep 300; idle=$((idle + 300)); continue
  fi
  idle=0
  set -- $next
  log=$P/${2%.sh}.log
  echo "== $1 start $(date +%H:%M:%S)"
  bash "$P/$2" > "$log" 2>&1 || echo "!!! $1 rc=$?"
  tail -30 "$log"
  echo "$1" >> $P/QUEUE.done
  echo "== $1 end $(date +%H:%M:%S)"
done
echo "queue-main-c done $(date +%H:%M:%S)"
