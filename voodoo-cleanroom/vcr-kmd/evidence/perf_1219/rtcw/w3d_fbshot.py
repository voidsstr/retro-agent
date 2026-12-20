#!/usr/bin/env python3
r"""w3d_fbshot.py - what the MONITOR shows while RtCW runs on an ICD, on .124.

Made 2026-12-19 after the stats Glide reported that Wicked3D (gl/openglv5.dll) opened Glide at
1152x864 @ 60 Hz for cells the engine logged as `MODE: 6, 1024 x 768 fullscreen hz:60`, and the
miniport's ring showed the desktop switched to `mode 121: 1152x864x16@60` for every Wicked3D
session (ours: `1024x768x16@100`). An engine screenshot cannot settle what that means - it shows
the frame the ENGINE drew - so this photographs the scanout with `vcrctl fbshot --clut`.

It launches exactly as a bench cell does (v56k_bench's own title class: its prepare() keeps the
box's configs first, stages the launcher, the texture pins and r_glIgnoreWicked3D), waits for the
timedemo's fps line, lets the game sit at the menu it drops to (a still scene), then reads
`vcrctl info`, DISPLAYCFG and an fbshot, closes the game with WM_CLOSE (graceful_kill) and runs
the title's cleanup (the configs put back, read back).

    w3d_fbshot.py <label> [--lane openglv5|retrogl] [--res 1024x768] [--depth 16] [--settle 6]

Run it only in a clean cfg 5 boot with the box held off autodeploy (deployhold.py hold ...).
"""
import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import v56k_bench as b  # noqa: E402

TOOL = r"C:\vcr\vcrctl.exe"
PINS = ["r_textureMode=GL_LINEAR_MIPMAP_NEAREST", "r_ext_compressed_textures=1"]


def last_json(t):
    for ln in reversed((t or "").strip().splitlines()):
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except json.JSONDecodeError:
                return None
    return None


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--lane", default="openglv5", choices=("openglv5", "retrogl"))
    ap.add_argument("--res", default="1024x768")
    ap.add_argument("--depth", type=int, default=16)
    ap.add_argument("--settle", type=int, default=6, help="seconds at the menu before the capture")
    a = ap.parse_args()
    w, h = map(int, a.res.split("x"))
    out = HERE / "fbshot" / a.label
    out.mkdir(parents=True, exist_ok=True)
    box = b.Box(a.host)
    t = b.TITLES["rtcw"](a.lane)
    t.cvars = b.parse_cvar_args(PINS)
    rec = {"label": a.label, "lane": t.tid, "res": a.res, "depth": a.depth, "pins": PINS,
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    if a.lane == "retrogl":
        await t.identify(box)
    await t.prepare(box, w, h, a.depth, b.bench_env(5, {}))
    try:
        await b.graceful_kill(box, t.proc)
        await asyncio.sleep(2)
        await t.start(box)
        t0, parsed = time.time(), None
        await asyncio.sleep(12)
        while time.time() - t0 < 240 and not parsed:
            data = await box.download(t.log)
            if data:
                parsed = t.parse(data.decode("ascii", "replace"))
            if not parsed:
                await asyncio.sleep(3)
        rec["parsed"] = parsed
        print("timedemo:", parsed)
        await asyncio.sleep(a.settle)
        rec["info"] = last_json(await box.exec_(rf"{TOOL} info"))
        rec["displaycfg"] = (await box.text("DISPLAYCFG get")).strip()
        shot = await box.exec_(rf"{TOOL} fbshot C:\vcr\fb_{a.label}.bmp --clut", timeout=120)
        rec["fbshot"] = last_json(shot) or shot.strip()[:900]
        print("info:", json.dumps({k: (rec["info"] or {}).get(k) for k in ("cur", "mode", "width", "height", "bpp", "refresh", "flags", "exclusive_pid")}))
        print("displaycfg:", rec["displaycfg"])
        print("fbshot:", json.dumps(rec["fbshot"])[:900])
        d = await box.download(rf"C:\vcr\fb_{a.label}.bmp")
        if d and d[:2] == b"BM":
            (out / "fbshot.bmp").write_bytes(d)
            from PIL import Image
            Image.open(out / "fbshot.bmp").save(out / "fbshot.png", optimize=True)
            (out / "fbshot.bmp").unlink()
            await box.exec_(rf'cmd /c del /f /q "C:\vcr\fb_{a.label}.bmp"')
    finally:
        rec["close"] = await b.graceful_kill(box, t.proc)
        await asyncio.sleep(3)
        rec["cleanup"] = await t.cleanup(box)
        for dest in await b.unstage_local_glide(box):
            rec.setdefault("unstaged", []).append(dest)
        (out / "run.json").write_text(json.dumps(rec, indent=1, default=str))
        print("evidence ->", out)
    return 0


sys.exit(asyncio.run(main()))
