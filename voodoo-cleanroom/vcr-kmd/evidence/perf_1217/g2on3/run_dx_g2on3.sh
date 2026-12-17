#!/bin/bash
# Deus Ex GlideDrv on .124 (cfg 5, 1024x768x16) through our g2on3 glide2x.dll staged game-local in
# C:\Games\DeusEx\System, via the bench's V56KBENCH.BAT (Play Unreal Gold.bat moves a game-local
# glide2x aside). A short cell timeout ends the run (UE1's -benchmark does not exit); fbshot --clut
# is taken 150 s in; the game is closed with WM_CLOSE; the game-local DLL is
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
    t = await c.command_text(r'DIRLIST C:\Games\DeusEx\System')
    if 'glide2x.dll"' in t.lower(): print('!!! a glide2x.dll is already there - not overwriting'); await c.close(); sys.exit(1)
    data = open('glide2x_g2on3_79983c9.dll', 'rb').read()
    await c.send_command(r'UPLOAD C:\Games\DeusEx\System\glide2x.dll', binary_payload=data)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\Games\DeusEx\System\glide2x.dll')).hexdigest()
    print('staged game-local glide2x:', h[:8]); await c.close()
asyncio.run(m())
PY
[ $? -eq 0 ] || exit 1
( sleep 150; python3 - <<'PY'
import asyncio, json, os, sys
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
from PIL import Image
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    st, d = await c.send_command(r'EXEC C:\vcr\vcrctl.exe fbshot C:\vcr\fb_dx_g2on3.bmp --clut', timeout=120)
    t = d.decode('latin-1'); js = [l for l in t.splitlines() if l.startswith('{')]
    open('dx_g2on3_fbshot.json', 'w').write(js[-1] if js else t)
    b = await c.command_binary(r'DOWNLOAD C:\vcr\fb_dx_g2on3.bmp')
    if b[:2] == b'BM':
        open('dx_g2on3_fbshot.bmp', 'wb').write(b); Image.open('dx_g2on3_fbshot.bmp').save('dx_g2on3_fbshot.png', optimize=True); os.remove('dx_g2on3_fbshot.bmp')
    print('fbshot taken'); await c.close()
asyncio.run(m())
PY
) &
( cd $R && python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
    --cell-timeout 300 --cells-file voodoo-cleanroom/vcr-kmd/evidence/perf_1217/g2on3/cells_dx_g2on3.json \
    --outdir voodoo-cleanroom/vcr-kmd/evidence/perf_1217/g2on3/round_dx_g2on3 ) > round_dx_g2on3.log 2>&1 || echo "!!! rc=$?"
python3 - <<'PY'
import asyncio, sys
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    print((await c.command_text(r'EXEC cmd /c taskkill /im DeusEx.exe 2>&1')).strip())
    for i in range(20):
        await asyncio.sleep(2)
        if 'deusex.exe' not in (await c.command_text('PROCLIST')).lower(): print('closed after', 2*(i+1), 's'); break
    else: print('STILL RUNNING - not forced')
    b = await c.command_binary(r'DOWNLOAD C:\Games\DeusEx\System\DeusEx.log')
    open('dx_g2on3_DeusEx.log', 'wb').write(b)
    await c.send_command(r'DELETE C:\Games\DeusEx\System\glide2x.dll')
    t = await c.command_text(r'DIRLIST C:\Games\DeusEx\System')
    print('game-local glide2x after cleanup:', 'STILL THERE' if '"glide2x.dll"' in t.lower() else 'gone'); await c.close()
asyncio.run(m())
PY
wait; grep -hE "\] +\[|STOP|REFUS|timed out|Traceback" round_dx_g2on3.log
echo "done $(date +%H:%M:%S)"
