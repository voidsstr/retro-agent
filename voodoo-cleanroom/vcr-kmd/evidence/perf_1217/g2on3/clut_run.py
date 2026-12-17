#!/usr/bin/env python3
r"""q3_clut_run.py - one Quake III run on .124 for the colour investigation
(colours_1214/README.md, hardware plan step B / 6).

Starts Quake III from its staged desktop launcher (FLEETRES -> ioquake3 ->
system ICD -> system32 glide3x.dll), waits for the menu, reads the colour table
the DAC uses (vcrctl clut, the miniport's read-only kind: needs Diag\\ClutRead
= 1 at boot) and fbshot --clut during play, then closes the game with WM_CLOSE
(never forced) and saves the ring. Evidence goes to <outdir>.

    q3_clut_run.py <label> [--host 192.168.1.124] [--settle 25] [--keep]
    q3_clut_run.py <label> --dir C:\Games\Quake2Complete --bat "Quake II.bat" --image quake2.exe

Any other title: --dir (its tree), --bat (the launcher from its launch.txt),
--image (the exe the launcher starts - also what WM_CLOSE goes to).
"""
import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]  # repo root (evidence/perf_1217/g2on3 is as deep as colours_1214/hw)
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

TOOL = r"C:\vcr\vcrctl.exe"


async def text(c, s, t=60):
    st, d = await c.send_command(s, timeout=t)
    return d.decode("ascii", "replace")


def last_json(t):
    for ln in reversed(t.strip().splitlines()):
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except json.JSONDecodeError:
                return None
    return None


async def running(c, image):
    p = json.loads(await text(c, "PROCLIST"))
    return [x for x in p if x["name"].lower() == image.lower()]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--settle", type=int, default=25)
    ap.add_argument("--keep", action="store_true", help="leave the game running")
    ap.add_argument("--dir", default=r"C:\Games\Quake3-TeamArena")
    ap.add_argument("--bat", default="Play Quake III Arena.bat")
    ap.add_argument("--image", default="ioquake3.x86.exe")
    a = ap.parse_args()
    out = HERE / a.label
    out.mkdir(parents=True, exist_ok=True)
    rec = {"label": a.label, "image": a.image, "bat": a.bat, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        if await running(c, a.image):
            print(f"{a.image} is already running - not starting another")
            return 2
        info = last_json(await text(c, rf"EXEC {TOOL} info"))
        rec["info_before"] = {k: info.get(k) for k in ("cur", "flags", "log_next_seq", "exclusive_pid")} if info else None
        await text(c, rf'EXEC cmd /c start "" /D "{a.dir}" "{a.bat}"')
        t0 = time.time()
        pid = None
        while time.time() - t0 < 60:
            await asyncio.sleep(3)
            q = await running(c, a.image)
            fg = json.loads(await text(c, "WINLIST")).get("foreground", {})
            if q and fg.get("pid") == q[0]["pid"]:
                pid = q[0]["pid"]
                break
        rec["pid"] = pid
        if not pid:
            print(f"{a.image} did not reach the foreground")
            return 3
        await asyncio.sleep(a.settle)
        rec["clut"] = {}
        for first, count in ((0, 16), (120, 16), (248, 8), (256, 16), (376, 16)):
            t = await text(c, rf"EXEC {TOOL} clut {first} {count}")
            rec["clut"][f"{first}+{count}"] = last_json(t) or t.strip()[:400]
            print(f"clut {first}+{count}:", json.dumps(rec["clut"][f"{first}+{count}"])[:300])
        t = await text(c, rf"EXEC {TOOL} fbshot C:\vcr\fb_{a.label}.bmp --clut", t=120)
        rec["fbshot"] = last_json(t) or t.strip()[:600]
        print("fbshot:", json.dumps(rec["fbshot"])[:900])
        st, d = await c.send_command(rf"DOWNLOAD C:\vcr\fb_{a.label}.bmp", timeout=120)
        if d[:2] == b"BM":
            (out / "fbshot.bmp").write_bytes(d)
            try:
                from PIL import Image
                Image.open(out / "fbshot.bmp").save(out / "fbshot.png", optimize=True)
                (out / "fbshot.bmp").unlink()
            except Exception as e:
                print("png:", e)
        if not a.keep:
            print(await text(c, rf'EXEC cmd /c taskkill /im "{a.image}" 2>&1'))
            for _ in range(15):
                await asyncio.sleep(2)
                if not await running(c, a.image):
                    rec["closed"] = "WM_CLOSE"
                    break
            else:
                rec["closed"] = "STILL RUNNING - not forced"
                print(rec["closed"])
            await asyncio.sleep(3)
            rec["display_after"] = await text(c, "DISPLAYCFG get")
            t = await text(c, rf"EXEC {TOOL} log", t=120)
            (out / "ring.tsv").write_text(t)
    finally:
        await c.close()
    (out / "run.json").write_text(json.dumps(rec, indent=1))
    print("evidence ->", out)
    return 0


sys.exit(asyncio.run(main()))
