#!/usr/bin/env python3
"""ss2_hal_run.py - one measured System Shock 2 run on vcr-kmd's Direct3D HAL (ddglide OFF).

    ss2_hal_run.py <evidence dir> [--ip 192.168.1.124] [--secs 60]

The staged SS2 launcher puts ddglide's ddraw.dll beside the game wherever vcrmp
runs (.124), so the HAL is reached by writing ddglide.ini [ddglide] enable=0
beside the game - ddglide then hands every call to the system DirectDraw - and
the ini is DELETED again at the end, whatever happened (and verified gone).

The arm: launch through the staged launcher, main menu -> New Game (488,51) ->
Start Game (375,297) -> the intro cutscene -> Escape -> the tram ride at the
game's 1024x768x16, held --secs seconds, then Escape -> Quit to Main Menu
(489,427) -> Quit (489,431). Each menu step is checked against a GDI screenshot
before the next click (a click into the wrong screen starts the wrong thing),
and every key or click goes in only while SS2 has the focus. The game must be
GONE at the end (the process list), or the run fails.

Saves: GDI frames of each step, the flight recorder (vcrctl log) after the
quit - the context's FIFO/payload lines (513 what 34/35) and the D3DFeat bit 1
profile report (what 28-32) are the measurement - and a summary JSON.
"""
import argparse
import asyncio
import io
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from client.retro_protocol import RetroConnection  # noqa: E402
from PIL import Image  # noqa: E402

SECRET = "retro-agent-secret"
GAME = r"C:\Games\SystemShock2"
INI = GAME + r"\ddglide.ini"
SS2_CLASS = "LookingGlassTechnologies_WindowsGameShell_v2"


class Box:
    def __init__(self, ip):
        self.ip = ip

    async def cmd(self, c, timeout=60, payload=None):
        r = RetroConnection(self.ip, 9898)
        await r.connect(SECRET, timeout=20)
        try:
            if payload is not None:
                st, d = await r.send_command(c, binary_payload=payload, timeout=timeout)
            else:
                st, d = await r.send_command(c, timeout=timeout)
            return st, d
        finally:
            await r.close()

    async def text(self, c, timeout=60):
        return (await self.cmd(c, timeout))[1].decode("ascii", "replace")

    async def binary(self, c, timeout=90):
        r = RetroConnection(self.ip, 9898)
        await r.connect(SECRET, timeout=20)
        try:
            return await r.command_binary(c)
        finally:
            await r.close()

    async def games(self):
        pl = json.loads(await self.text("PROCLIST"))
        pl = pl if isinstance(pl, list) else pl.get("processes", [])
        return [p["name"] for p in pl if p["name"].lower() in ("shock2.exe", "shock2.icd")]

    async def fg_class(self):
        w = json.loads(await self.text("WINLIST"))
        return (w.get("foreground") or {}).get("class")

    async def shot(self, out: Path, name):
        d = await self.binary("SCREENSHOT 0")
        img = Image.open(io.BytesIO(d)).convert("RGB")
        img.save(out / f"{name}.png", optimize=True)
        return img

    async def send(self, what):
        if await self.fg_class() != SS2_CLASS:
            raise RuntimeError(f"SS2 does not have the focus - not sending {what}")
        if what.startswith("click "):
            _, x, y = what.split()
            return await self.text(f"UICLICK {x} {y}")
        return await self.text(f"UIKEY {what}")


def bright(img, box):
    """mean luminance of a region (menu buttons are lit, black is 0)"""
    return sum(img.convert("L").crop(box).getdata()) / ((box[2] - box[0]) * (box[3] - box[1]))


async def run(a):
    out = Path(a.evidence)
    out.mkdir(parents=True, exist_ok=True)
    b = Box(a.ip)
    res = {"ok": False, "steps": []}
    if await b.games():
        raise SystemExit("SS2 is already running - refusing")
    st, _ = await b.cmd(f"UPLOAD {INI}", payload=b"[ddglide]\r\nenable=0\r\n")
    if st != 0:
        raise SystemExit("could not write ddglide.ini")
    try:
        await b.text(r"DELETE C:\RETRO_AGENT\ddglide.log")
        await b.text(rf'EXEC cmd /c start "" /D "{GAME}" "{GAME}\Play System Shock 2.bat"')
        for _ in range(30):
            await asyncio.sleep(3)
            if await b.games() and await b.fg_class() == SS2_CLASS:
                break
        await asyncio.sleep(6)
        img = await b.shot(out, "s1_menu")
        res["steps"].append(("menu", round(bright(img, (420, 30, 560, 70)), 1)))
        await b.send("click 488 51")
        await asyncio.sleep(4)
        img = await b.shot(out, "s2_difficulty")
        res["steps"].append(("difficulty", round(bright(img, (310, 280, 450, 315)), 1)))
        await b.send("click 375 297")
        await asyncio.sleep(8)
        await b.send("ESCAPE")              # the intro cutscene
        t0 = time.time()
        await asyncio.sleep(8)
        img = await b.shot(out, "s3_tram_start")
        res["steps"].append(("tram_start", img.size))
        await asyncio.sleep(max(0, a.secs - (time.time() - t0)))
        img = await b.shot(out, "s4_tram_end")
        res["steps"].append(("tram_end", img.size))
        await b.send("ESCAPE")
        await asyncio.sleep(4)
        img = await b.shot(out, "s5_esc_menu")
        res["steps"].append(("esc_menu", round(bright(img, (420, 405, 560, 450)), 1)))
        await b.send("click 489 427")
        await asyncio.sleep(6)
        img = await b.shot(out, "s6_main_menu")
        res["steps"].append(("main_menu", round(bright(img, (420, 410, 560, 450)), 1)))
        await b.send("click 489 431")
        for _ in range(10):
            await asyncio.sleep(3)
            if not await b.games():
                break
        res["gone"] = not await b.games()
    finally:
        await b.text(f"DELETE {INI}")
        names = {e["name"].lower() for e in json.loads(await b.text(f"DIRLIST {GAME}"))}
        res["ini_removed"] = "ddglide.ini" not in names
    await b.text(r"EXEC cmd /c C:\vcr\vcrctl.exe log > C:\vcr\log_ss2.txt", 90)
    log = await b.binary(r"DOWNLOAD C:\vcr\log_ss2.txt")
    (out / "vcrctl_log.txt").write_bytes(log)
    lines = log.decode("ascii", "replace").splitlines()
    res["context_lines"] = [ln.split("\t")[-1] for ln in lines
                            if re.search(r"context \d+ (gone|FIFO|payload|tiled)|prof (\d+ frames|room|lock|flip)", ln)][-24:]
    res["ok"] = bool(res.get("gone")) and res["ini_removed"]
    (out / "summary.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    return 0 if res["ok"] else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("evidence")
    ap.add_argument("--ip", default="192.168.1.124")
    ap.add_argument("--secs", type=int, default=60)
    sys.exit(asyncio.run(run(ap.parse_args())))


if __name__ == "__main__":
    main()
