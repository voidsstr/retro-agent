#!/usr/bin/env python3
"""Untimed DOOM 3 capture run on .124: DOOM3_V5.exe (doom3_v5patch.py), our system ICD, plays demo1 and
takes the engine's own screenshots (glReadPixels of the frame it draws - no AA, so the read-back is the
image) at a few points of the demo, via the command buffer's `wait <frames>`. Downloads them as PNGs.
Run only when no bench round is using the box. The demo's result box is closed with WM_CLOSE."""
import asyncio, io, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
from client.retro_protocol import RetroConnection
from PIL import Image

HOST = "192.168.1.124"
ROOT = r"C:\Games\Doom3"
OUT = Path(__file__).resolve().parent / "shots"

async def main(res=(640, 480), waits=(300, 600, 600)):
    w, h = res
    OUT.mkdir(exist_ok=True)
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    async def ex(cmd, t=60):
        st, d = await c.send_command(f"EXEC {cmd}", timeout=t + 10)
        return d.decode("ascii", "replace")
    await ex(rf'cmd /c del /f /q "{ROOT}\base\screenshots\*.tga" 2>nul')
    shots = " ".join(f"+wait {n} +screenshot" for n in waits)
    bat = ("@echo off\r\nset FX_GLIDE_SWAPINTERVAL=0\r\n"
           f'cd /d "{ROOT}"\r\n'
           f'DOOM3_V5.exe +set fs_basepath "{ROOT}" +set fs_savepath "{ROOT}" +set logFile 2 +set r_mode -1 '
           f"+set r_customWidth {w} +set r_customHeight {h} +set r_fullscreen 1 +set r_swapInterval 0 "
           f"+set com_machineSpec 0 +execMachineSpec +gfxInfo +timedemo demo1 {shots}\r\n")
    await c.send_command(rf"UPLOAD {ROOT}\V56KSHOT.BAT", binary_payload=bat.encode())
    await c.send_command(rf"LAUNCH {ROOT}\V56KSHOT.BAT")
    t0, got = time.time(), []
    while time.time() - t0 < 1500 and len(got) < len(waits):
        await asyncio.sleep(20)
        st, d = await c.send_command(rf"DIRLIST {ROOT}\base\screenshots")
        import json
        try:
            got = sorted(x["name"] for x in json.loads(d.decode("ascii", "replace") or "[]") if x["name"].lower().endswith(".tga"))
        except Exception:
            got = []
    # close ONLY once the demo has ended: a WM_CLOSE sent while the demo still played was ignored
    # (2026-12-15) and the game then ignored every later one too, at its result box. The bench's
    # close, sent after the fps line, works (the profiled cell wrote its profile at exit).
    t1 = time.time()
    while time.time() - t1 < 900:
        log = await c.command_binary(rf"DOWNLOAD {ROOT}\base\qconsole.log")
        if log and b"frames rendered in" in log:
            break
        await asyncio.sleep(15)
    await asyncio.sleep(5)
    for n in got:
        data = await c.command_binary(rf"DOWNLOAD {ROOT}\base\screenshots\{n}")
        img = Image.open(io.BytesIO(data))
        dst = OUT / f"doom3v5_{w}x{h}_{Path(n).stem}.png"
        img.save(dst, optimize=True)
        print(dst.name, img.size)
    await ex('cmd /c taskkill /im "DOOM3_V5.exe" 2>nul', 30)
    await asyncio.sleep(10)
    out = await ex('cmd /c tasklist /fi "imagename eq DOOM3_V5.exe" /nh', 30)
    print("still running after WM_CLOSE" if "doom3_v5" in out.lower() else "closed cleanly")
    await c.close()

asyncio.run(main())
