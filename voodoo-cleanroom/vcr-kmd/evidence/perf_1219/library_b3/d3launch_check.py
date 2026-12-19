#!/usr/bin/env python3
"""Library fix B2 (2026-12-19, clean-room lane) on a box: start DOOM 3 from the STAGED launcher
(<GamesDir>\\Doom3\\Play DOOM 3.bat, as the desktop shortcut does), read DOOM3.exe's command line
back from the box (wmic), take a screenshot, close the game with WM_CLOSE.

The launcher adds `+set image_useNormalCompression 1` only where vcrmp is RUNNING and retroicd is
the registered system ICD (our VSA-100 stack). Expect it on .124 and NOT on a box without vcr-kmd:

  python3 d3launch_check.py 192.168.1.124 --expect on
  python3 d3launch_check.py 192.168.1.240 --expect off
"""
import argparse, asyncio, io, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection
from PIL import Image

HERE = Path(__file__).resolve().parent


async def main(a):
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        st, d = await c.send_command("GAMESYNC STATUS", timeout=30)
        import json
        gd = json.loads(d.decode("ascii", "replace")).get("dest") or "C:\\Games"
        procs = json.loads(await c.command_text("PROCLIST"))
        if any(p.get("name", "").lower() == "doom3.exe" for p in procs):
            sys.exit("!!! DOOM3.exe is already running - refusing")
        bat = f"{gd}\\Doom3\\Play DOOM 3.bat"
        st, d = await c.send_command(f'LAUNCH cmd /c ""{bat}""', timeout=30)
        print("launch:", d.decode("ascii", "replace").strip()[:120])
        line, t0 = "", time.time()
        while time.time() - t0 < 90:
            await asyncio.sleep(10)
            st, d = await c.send_command(
                "EXEC wmic process where \"name='DOOM3.exe'\" get CommandLine /value", timeout=60)
            out = d.decode("ascii", "replace")
            hit = [x for x in out.splitlines() if x.strip().lower().startswith("commandline=")]
            if hit:
                line = hit[0].strip()[len("CommandLine="):]
                break
        if not line:
            sys.exit("!!! DOOM3.exe never appeared")
        flag = "+set image_useNormalCompression 1" in line
        print("DOOM3.exe command line:", line)
        await asyncio.sleep(a.settle)
        bmp = await c.command_binary("SCREENSHOT 0")
        out = HERE / f"d3launch_{a.host.split('.')[-1]}.png"
        Image.open(io.BytesIO(bmp)).save(out, optimize=True)
        print("screenshot:", out)
        # WM_CLOSE first, force only if it is still there (v56k_bench.py graceful_kill: a Glide
        # process killed with TerminateProcess leaves the display driver its register mappings)
        async def ex(cmd):
            st, d = await c.send_command(f"EXEC {cmd}", timeout=60)
            return d.decode("ascii", "replace")
        await ex('cmd /c taskkill /im "DOOM3.exe" 2>nul')
        gone = False
        for _ in range(10):
            await asyncio.sleep(2)
            if "doom3.exe" not in (await ex('cmd /c tasklist /fi "imagename eq DOOM3.exe" /nh')).lower():
                gone = True
                break
        if not gone:
            await ex('cmd /c taskkill /f /im "DOOM3.exe" 2>nul')
        print("closed with WM_CLOSE" if gone else "!!! WM_CLOSE did not close it - forced")
        want = a.expect == "on"
        print(("PASS" if flag == want else "FAIL") +
              f": image_useNormalCompression 1 {'passed' if flag else 'not passed'} "
              f"(expected {'passed' if want else 'not passed'})")
    finally:
        await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("--expect", choices=("on", "off"), required=True)
    ap.add_argument("--settle", type=int, default=40, help="seconds after the process appears")
    asyncio.run(main(ap.parse_args()))
