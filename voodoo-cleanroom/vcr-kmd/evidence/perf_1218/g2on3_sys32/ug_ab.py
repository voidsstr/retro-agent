#!/usr/bin/env python3
"""Unreal Gold from 'Play Unreal Gold - Voodoo.bat' on .124 with system32 glide2x = <arm>; watched
for 90 s with nothing else touching the box, fbshot --clut at 60 s, WM_CLOSE at 90 s (never forced),
then Unreal.log. Usage: ug_ab.py <label> <expected glide2x md5 prefix>"""
import asyncio, hashlib, json, os, sys, time
sys.path.insert(0, '../../../../..')
from client.retro_protocol import RetroConnection
from PIL import Image
label, want = sys.argv[1], sys.argv[2]
os.makedirs(label, exist_ok=True)
rec = {"label": label, "timeline": []}
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\WINDOWS\system32\glide2x.dll')).hexdigest()
    rec["glide2x"] = h
    if not h.startswith(want): print("!!! glide2x is", h); return
    if 'unreal.exe' in (await c.command_text('PROCLIST')).lower(): print("!!! Unreal already running"); return
    await c.command_text(r'EXEC cmd /c start "" /D "C:\Games\UnrealGold" "Play Unreal Gold - Voodoo.bat"')
    t0 = time.time(); shot = False
    while time.time() - t0 < 90:
        await asyncio.sleep(5)
        p = json.loads(await c.command_text('PROCLIST'))
        u = [x for x in p if x['name'].lower() == 'unreal.exe']
        w = json.loads(await c.command_text('WINLIST'))
        titles = [x.get('title') for x in w.get('windows', []) if x.get('pid') == (u[0]['pid'] if u else -1) and x.get('title')]
        e = {"t": round(time.time() - t0), "running": bool(u), "fg": w.get('foreground', {}).get('title'), "windows": titles}
        rec["timeline"].append(e); print(e)
        if 'Critical Error' in titles: break
        if not shot and time.time() - t0 >= 60 and u:
            st, d = await c.send_command(rf'EXEC C:\vcr\vcrctl.exe fbshot C:\vcr\fb_{label}.bmp --clut', timeout=120)
            js = [l for l in d.decode('latin-1').splitlines() if l.startswith('{')]
            rec["fbshot"] = json.loads(js[-1]) if js else d.decode('latin-1')[:300]
            b = await c.command_binary(rf'DOWNLOAD C:\vcr\fb_{label}.bmp')
            if b[:2] == b'BM':
                open(f'{label}/fb.bmp', 'wb').write(b); Image.open(f'{label}/fb.bmp').save(f'{label}/fbshot.png'); os.remove(f'{label}/fb.bmp')
            shot = True
    p = (await c.command_text('PROCLIST')).lower()
    if 'unreal.exe' in p:
        w = json.loads(await c.command_text('WINLIST'))
        if any(x.get('title') == 'Critical Error' for x in w.get('windows', [])):
            b = await c.command_binary('SCREENSHOT 0'); open(f'{label}/dialog.bmp', 'wb').write(b)
            Image.open(f'{label}/dialog.bmp').save(f'{label}/dialog.png'); os.remove(f'{label}/dialog.bmp')
            rec["close"] = "Critical Error dialog - left for the operator script"
        else:
            await c.command_text(r'EXEC cmd /c taskkill /im Unreal.exe 2>&1')
            for i in range(30):
                await asyncio.sleep(2)
                if 'unreal.exe' not in (await c.command_text('PROCLIST')).lower():
                    rec["close"] = f"WM_CLOSE, gone after {2*(i+1)} s"; break
            else: rec["close"] = "STILL RUNNING after WM_CLOSE + 60 s"
    else:
        rec["close"] = "exited by itself"
    st, d = await c.send_command(r'DOWNLOAD C:\Games\UnrealGold\System\Unreal.log', timeout=60)
    open(f'{label}/Unreal.log', 'wb').write(d)
    rec["display_after"] = await c.command_text('DISPLAYCFG get')
    await c.close()
asyncio.run(m())
json.dump(rec, open(f'{label}/run.json', 'w'), indent=1)
print("close:", rec.get("close"))
