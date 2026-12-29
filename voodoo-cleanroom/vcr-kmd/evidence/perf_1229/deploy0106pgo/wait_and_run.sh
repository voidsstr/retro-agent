#!/bin/bash
# Run run_deploy.sh once .124 answers (it is powered on demand). Polls the agent with a protocol PING
# (a TCP connect proves nothing: CLAUDE.md) every 2 min for up to $WAIT_H hours (default 24), and
# does not start while another job holds the box (deployhold.py show). run_deploy.sh itself then waits
# for two idle boxbusy looks. Started detached (setsid) so it outlives the session that armed it:
#   setsid nohup bash wait_and_run.sh > wait_and_run.log 2>&1 < /dev/null &
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1229/deploy0106pgo
WAIT_H=${WAIT_H:-24}
end=$(( $(date +%s) + WAIT_H * 3600 ))
echo "waiting for .124 from $(date '+%F %T'), until $(date -d @$end '+%F %T')"
while [ "$(date +%s)" -lt "$end" ]; do
  if python3 -c "
import asyncio, sys
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    try:
        return (await c.command_text('PING', timeout=20)).strip() == 'PONG'
    finally:
        await c.close()
try:
    sys.exit(0 if asyncio.run(m()) else 1)
except Exception:
    sys.exit(1)
" 2>/dev/null; then
    held=$(python3 scripts/fleet/deployhold.py show 192.168.1.124)
    case "$held" in
      *"held by"*) echo "$(date '+%T') .124 answers but $held - waiting";;
      *) echo "$(date '+%T') .124 answers: running run_deploy.sh"
         ts=$(date +%m%d_%H%M%S)
         bash $S/run_deploy.sh > $S/run_deploy_$ts.log 2>&1; rc=$?
         echo "run_deploy.sh rc=$rc ($S/run_deploy_$ts.log)"; tail -5 $S/run_deploy_$ts.log
         exit $rc;;
    esac
  fi
  sleep 120
done
echo "gave up $(date '+%F %T'): .124 never answered (or stayed held) in $WAIT_H h"
exit 3
