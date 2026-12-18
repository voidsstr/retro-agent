#!/usr/bin/env python3
"""UT 436 from its Voodoo launcher with system32 3dfxSpl3.dll = <arm>: fbshot --clut at fixed times
after the overlay appears, plus `tasklist /m` to show which splash module is loaded. Usage:
splash_ab.py <label> <md5 prefix of 3dfxSpl3.dll>"""
import asyncio, hashlib, json, os, sys, time
sys.path.insert(0, '../../../../../..')
from client.retro_protocol import RetroConnection
from PIL import Image
label, want = sys.argv[1], sys.argv[2]; os.makedirs(label, exist_ok=True)
rec = {"label": label, "shots": []}
async def m():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\WINDOWS\system32\3dfxSpl3.dll')).hexdigest(); rec["spl3"] = h
    assert h.startswith(want), h
    assert 'unrealtournament.exe' not in (await c.command_text('PROCLIST')).lower()
    await c.command_text(r'EXEC cmd /c start "" /D "C:\Games\UnrealTournament436" "Play Unreal Tournament 436 - Voodoo.bat"')
    t0 = time.time(); ov = None; n = 0
    while time.time() - t0 < 30 and ov is None:
        st, d = await c.send_command(r'EXEC C:\vcr\vcrctl.exe info', timeout=60)
        if b'"sli_active":1' in d: ov = time.time()
    rec["overlay_at_s"] = round(ov - t0, 1) if ov else None
    rec["modules"] = (await c.command_text('EXEC tasklist /m 3dfxspl3.dll')).strip()
    for target in (4, 8, 12, 25):
        while ov and time.time() - ov < target: await asyncio.sleep(0.3)
        st, d = await c.send_command(r'EXEC C:\vcr\vcrctl.exe fbshot C:\vcr\ab.bmp --clut', timeout=60)
        js = [l for l in d.decode('latin-1').splitlines() if l.startswith('{')]
        j = json.loads(js[-1]) if js else {}
        b = await c.command_binary(r'DOWNLOAD C:\vcr\ab.bmp')
        f = f'{label}/ov{target:02d}s.png'
        if b[:2] == b'BM':
            open('x.bmp', 'wb').write(b); im = Image.open('x.bmp').convert('RGB'); im.save(f); os.remove('x.bmp')
            px = list(im.get_flattened_data()); mean = [round(sum(p[i] for p in px) / len(px), 1) for i in range(3)]
        else: mean = None
        rec["shots"].append({"t_after_overlay": target, "w": j.get('w'), "clut": j.get('tc_clut_kind'), "mean_rgb": mean})
        print(rec["shots"][-1])
    await c.command_text(r'EXEC cmd /c taskkill /im UnrealTournament.exe 2>&1')
    for i in range(30):
        await asyncio.sleep(2)
        if 'unrealtournament.exe' not in (await c.command_text('PROCLIST')).lower(): rec["closed_s"] = 2 * (i + 1); break
    await c.close()
asyncio.run(m())
json.dump(rec, open(f'{label}/run.json', 'w'), indent=1); print(rec["modules"][:300]); print('overlay at', rec["overlay_at_s"], 'closed', rec.get("closed_s"))
