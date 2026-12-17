#!/bin/bash
# ICD 0.1.97 against 0.1.94 on .124 in one boot (cfg 5, no AA, unattended), the 0.1.95 method
# (../d3sky/run_095.sh): 0.1.97's timedemo cells - DOOM 3 demo1 with bump mapping at 640x480 (x2)
# and 1024x768 with the defaults, the same three with RETROGL_CUBEMAP=face (for the face-as-default
# decision), Quake III 1024x768x32 (x2) - then 0.1.94's, DOOM 3 included this time (the 0.1.95
# reference timed only Quake III). The 0.1.94 round is run with the downgrade allowed, which puts
# 0.1.94 back everywhere 0.1.97 was staged; the system ICD is then read back.
set -u
cd "$(dirname "$0")"
ROOT=$(git rev-parse --show-toplevel)
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1217/icd097
DLL=$ROOT/$E/opengl32_retail_v0.1.97.dll
ICD094=$ROOT/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = bfe7079fda983a3db25ebfa22f964d7f ] || { echo "!!! $DLL is not bfe7079f"; exit 1; }
[ "$(md5sum < "$ICD094" | cut -c1-32)" = 679f8c11698314beb68d59cc5643b8fb ] || { echo "!!! $ICD094 is not 679f8c11"; exit 1; }
echo "start $(date +%H:%M:%S)"
cd "$ROOT"
V56K_CLEANROOM_ICD=$DLL python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
  --no-reboot --no-shots --cell-timeout 2400 --cells-file $E/cells_097.json --outdir $E/round_097 \
  > $E/round_097.log 2>&1 || echo "!!! round_097 rc=$?"
V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$ICD094 python3 scripts/benchmarks/v56k_aa_round.py \
  --host 192.168.1.124 --cfg 5 --no-reboot --no-shots --cell-timeout 2400 \
  --cells-file $E/cells_097_ref094.json --outdir $E/round_097_ref094 > $E/round_097_ref094.log 2>&1 \
  || echo "!!! round_097_ref094 rc=$?"
grep -hE "fps|STOP|REFUSED|!!!|Traceback" $E/round_097.log $E/round_097_ref094.log | tail -40
python3 - <<'PY'
import asyncio, hashlib, sys
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\WINDOWS\system32\retroicd.dll')).hexdigest()
    print('system ICD after the rounds:', h[:8], '(0.1.94)' if h.startswith('679f8c11') else '!!! not 0.1.94')
    await c.close()
asyncio.run(m())
PY
echo "run_097 done $(date +%H:%M:%S)"
