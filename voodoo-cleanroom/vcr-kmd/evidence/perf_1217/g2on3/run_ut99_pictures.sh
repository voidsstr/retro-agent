#!/bin/bash
# UT99 436 GlideDrv menu on .124 (cfg 5, the bench's V56KBENCH.BAT: 1024x768x16, -nosound), captured
# with vcrctl fbshot --clut (what the monitor gets), twice per arm: AmigaMerlin's system32 glide2x,
# then our g2on3 glide2x staged game-local (removed afterwards, the folder listed).
set -u
cd "$(dirname "$0")" || exit 1
ARGS=(--dir 'C:\Games\UnrealTournament436\System' --bat V56KBENCH.BAT --image UnrealTournament.exe --settle 30)
for n in 1 2; do python3 clut_run.py "pic_am_$n" "${ARGS[@]}"; sleep 10; done
python3 - <<'PY'
import asyncio, hashlib, sys
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    data = open('glide2x_g2on3_79983c9.dll', 'rb').read()
    await c.send_command(r'UPLOAD C:\Games\UnrealTournament436\System\glide2x.dll', binary_payload=data)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\Games\UnrealTournament436\System\glide2x.dll')).hexdigest()
    print('staged game-local glide2x:', h[:8]); await c.close()
asyncio.run(m())
PY
for n in 1 2; do python3 clut_run.py "pic_g2on3_$n" "${ARGS[@]}"; sleep 10; done
python3 - <<'PY'
import asyncio, sys
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    await c.send_command(r'DELETE C:\Games\UnrealTournament436\System\glide2x.dll')
    t = await c.command_text(r'DIRLIST C:\Games\UnrealTournament436\System')
    print('game-local glide2x after cleanup:', 'STILL THERE' if 'glide2x.dll' in t.lower() else 'gone'); await c.close()
asyncio.run(m())
PY
echo "done $(date +%H:%M:%S)"
