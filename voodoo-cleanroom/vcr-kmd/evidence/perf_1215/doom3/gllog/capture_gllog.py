#!/usr/bin/env python3
"""One DOOM 3 frame's OpenGL call log on .124 (r_logFile -> renderlog_N.txt): DOOM3_V5.exe (the 2-byte
start-check bypass; doom3_v5patch.py), our ICD as the system ICD, 640x480, timedemo demo1; ~300 frames in
`set r_logFile 1` logs the next frame, then the game quits ITSELF (+quit), so the run ends cleanly."""
import asyncio, json, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection
HOST, ROOT = "192.168.1.124", r"C:\Games\Doom3"
OUT = Path(__file__).resolve().parent

async def main(frame=300):
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    async def ex(cmd, t=60):
        st, d = await c.send_command(f"EXEC {cmd}", timeout=t + 15)
        return d.decode("ascii", "replace")
    tl = (await ex('cmd /c tasklist /nh', 30)).lower()
    busy = [p for p in ("doom3", "quake", "serioussam", "hl.exe", "wolf", "unrealtournament") if p in tl]
    if busy:
        print("a game is running - refusing:", busy); return 2
    await ex(rf'cmd /c del /f /q "{ROOT}\renderlog_*.txt" "{ROOT}\base\renderlog_*.txt" "{ROOT}\base\qconsole.log" 2>nul')
    bat = ("@echo off\r\nset FX_GLIDE_SWAPINTERVAL=0\r\n"
           f'cd /d "{ROOT}"\r\n'
           f'DOOM3_V5.exe +set fs_basepath "{ROOT}" +set fs_savepath "{ROOT}" +set logFile 2 +set r_mode -1 '
           f"+set r_customWidth 640 +set r_customHeight 480 +set r_fullscreen 1 +set r_swapInterval 0 "
           f"+set com_machineSpec 0 +execMachineSpec +gfxInfo +timedemo demo1 +wait {frame} +set r_logFile 1 "
           f"+wait 120 +quit\r\n")
    await c.send_command(rf"UPLOAD {ROOT}\V56KGLLOG.BAT", binary_payload=bat.encode())
    await c.send_command(rf"LAUNCH {ROOT}\V56KGLLOG.BAT")
    t0 = time.time()
    await asyncio.sleep(30)
    while time.time() - t0 < 900:
        if "doom3_v5" not in (await ex('cmd /c tasklist /fi "imagename eq DOOM3_V5.exe" /nh', 30)).lower():
            break
        await asyncio.sleep(15)
    else:
        print("DOOM3_V5.exe still running after 15 min - left alone (no force kill)"); return 3
    got = []
    for d in (ROOT, ROOT + r"\base"):
        st, out = await c.send_command(f"DIRLIST {d}")
        for it in json.loads(out.decode("ascii", "replace") or "[]"):
            n = it.get("name") or ""
            if n.lower().startswith("renderlog_"):
                data = await c.command_binary(rf"DOWNLOAD {d}\{n}")
                (OUT / n).write_bytes(data); got.append((n, len(data)))
    q = await c.command_binary(rf"DOWNLOAD {ROOT}\base\qconsole.log")
    (OUT / "qconsole.log").write_bytes(q or b"")
    await c.close()
    print("exited after", int(time.time() - t0), "s; logs:", got)
    return 0

sys.exit(asyncio.run(main()))
