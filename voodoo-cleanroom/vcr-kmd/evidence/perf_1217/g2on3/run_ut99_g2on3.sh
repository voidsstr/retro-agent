#!/bin/bash
# UT99 436 GlideDrv on .124, cfg 5 (4 chips, no AA), one boot: AmigaMerlin's glide2x.dll (system32)
# first, then our g2on3 glide2x.dll (fork retro3dfx-g2on3 79983c9) staged game-local in
# C:\Games\UnrealTournament436\System, which shadows system32. The game-local copy is deleted at the
# end and the folder is listed to prove it, so AmigaMerlin's translator is back in use.
set -u
cd "$(dirname "$0")" || exit 1
R=../../../../..
OURS=glide2x_g2on3_79983c9.dll
[ "$(md5sum < $OURS | cut -c1-32)" = 2902ff2532fad724dcc98034139682a8 ] || { echo "!!! $OURS md5"; exit 1; }
echo "start $(date +%H:%M:%S)"
( cd $R && python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cells-file voodoo-cleanroom/vcr-kmd/evidence/perf_1217/g2on3/cells_am.json \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1217/g2on3/round_am ) > round_am.log 2>&1 || echo "!!! am rc=$?"
python3 - <<PY
import asyncio, hashlib, sys
sys.path.insert(0, '$R')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    data = open('$OURS', 'rb').read()
    await c.send_command(r'UPLOAD C:\Games\UnrealTournament436\System\glide2x.dll', binary_payload=data)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\Games\UnrealTournament436\System\glide2x.dll')).hexdigest()
    print('staged game-local glide2x:', h[:8], 'ok' if h == hashlib.md5(data).hexdigest() else '!!! MISMATCH')
    await c.close()
asyncio.run(m())
PY
( cd $R && python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cells-file voodoo-cleanroom/vcr-kmd/evidence/perf_1217/g2on3/cells_g2on3.json \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1217/g2on3/round_g2on3 ) > round_g2on3.log 2>&1 || echo "!!! g2on3 rc=$?"
python3 - <<PY
import asyncio, sys, json
sys.path.insert(0, '$R')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    await c.send_command(r'DELETE C:\Games\UnrealTournament436\System\glide2x.dll')
    t = await c.command_text(r'DIRLIST C:\Games\UnrealTournament436\System')
    print('game-local glide2x after cleanup:', 'STILL THERE' if 'glide2x.dll' in t.lower() else 'gone')
    await c.close()
asyncio.run(m())
PY
grep -hE "\] +\[|STOP|REFUS|!!!|Traceback" round_am.log round_g2on3.log
echo "done $(date +%H:%M:%S)"
