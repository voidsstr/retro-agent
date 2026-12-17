#!/bin/bash
# Unreal Gold GlideDrv on .124 (cfg 5, 1024x768x16) through our g2on3 glide2x.dll staged game-local in
# C:\Games\UnrealGold\System, via the bench's V56KBENCH.BAT (Play Unreal Gold.bat moves a game-local
# glide2x aside when FR_GLIDE=1). AmigaMerlin's translator hung this title in its second grSstWinOpen
# (retro-3dfx FINDINGS 2026-09-28). A short cell timeout ends a run that hangs; the game-local DLL is
# deleted at the end and the folder listed.
set -u
cd "$(dirname "$0")" || exit 1
R=../../../../..
OURS=glide2x_g2on3_79983c9.dll
[ "$(md5sum < $OURS | cut -c1-32)" = 2902ff2532fad724dcc98034139682a8 ] || { echo "!!! $OURS md5"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 - <<'PY'
import asyncio, hashlib, sys
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    t = await c.command_text(r'DIRLIST C:\Games\UnrealGold\System')
    if 'glide2x.dll"' in t.lower(): print('!!! a glide2x.dll is already there - not overwriting'); await c.close(); sys.exit(1)
    data = open('glide2x_g2on3_79983c9.dll', 'rb').read()
    await c.send_command(r'UPLOAD C:\Games\UnrealGold\System\glide2x.dll', binary_payload=data)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\Games\UnrealGold\System\glide2x.dll')).hexdigest()
    print('staged game-local glide2x:', h[:8]); await c.close()
asyncio.run(m())
PY
[ $? -eq 0 ] || exit 1
( cd $R && python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cell-timeout 420 --cells-file voodoo-cleanroom/vcr-kmd/evidence/perf_1217/g2on3/cells_ug_g2on3.json \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1217/g2on3/round_ug_g2on3 ) > round_ug_g2on3.log 2>&1 || echo "!!! rc=$?"
python3 - <<'PY'
import asyncio, sys
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    p = await c.command_text('PROCLIST')
    print('Unreal.exe still running:', 'unreal.exe' in p.lower())
    await c.send_command(r'DELETE C:\Games\UnrealGold\System\glide2x.dll')
    t = await c.command_text(r'DIRLIST C:\Games\UnrealGold\System')
    print('game-local glide2x after cleanup:', 'STILL THERE' if '"glide2x.dll"' in t.lower() else 'gone'); await c.close()
asyncio.run(m())
PY
grep -hE "\] +\[|STOP|REFUS|timed out|Traceback" round_ug_g2on3.log
echo "done $(date +%H:%M:%S)"
