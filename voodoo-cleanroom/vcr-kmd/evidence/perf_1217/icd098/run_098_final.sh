#!/bin/bash
# The 0.1.98 release build (fork master c52be77, built c5816ebb) made .124's system ICD through one
# short round (DOOM 3 warm-up + bump 640x480, Quake III 1024x768x32 with compressed textures x3), then read back.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1217/icd098
DLL=$PWD/$E/opengl32_retail_v0.1.98.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = c5816ebb3d69f3bc59a238b8bd827423 ] || { echo "!!! $DLL is not c5816ebb"; exit 1; }
echo "start $(date +%H:%M:%S)"
V56K_CLEANROOM_ICD=$DLL python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
  --no-reboot --no-shots --cell-timeout 2400 --cells-file $E/cells_098_final.json --outdir $E/round_098_final \
  > $E/round_098_final.log 2>&1 || echo "!!! rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback" $E/round_098_final.log
python3 - <<'PY'
import asyncio, hashlib, sys
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\WINDOWS\system32\retroicd.dll')).hexdigest()
    print('system ICD now:', h[:8], '(0.1.98)' if h.startswith('c5816ebb') else '!!! not 0.1.98'); await c.close()
asyncio.run(m())
PY
echo "done $(date +%H:%M:%S)"
