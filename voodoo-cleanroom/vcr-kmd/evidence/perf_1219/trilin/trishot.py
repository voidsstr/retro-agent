#!/usr/bin/env python3
r"""trishot.py - what the MONITOR shows of a trilinear request in RtCW, frozen on one frame, on .124.

Made 2026-12-19 for ICD candidate RETROGL_TRILINEAR (fork fxtrilin.h). Wicked3D GL draws a
GL_LINEAR_MIPMAP_LINEAR request with the chip's LOD dither (GR_MIPMAP_NEAREST_DITHER, read from its
code); our ICD draws it from the nearest mip level on a Voodoo 4/5. To compare the two pictures the
scene must not move, so this starts the bench's RtCW demo NOT as a timedemo but frozen on its first
frame (`+set timedemo 0 +set cl_freezeDemo 1 +demo wolfbench`): the engine keeps rendering that one
frame. Two `vcrctl fbshot --clut` captures 3 s apart must be pixel-identical, or the scene moved -
except single rows: a row read while the chips flip comes from the other buffer (CLAUDE.md, fbshot
limits), so `still_rows` counts a pair whose only differences are isolated rows as still.

The bench demo opens on RtCW's scoreboard, which covers most of the ground the mip levels are
judged on, and `cg_draw2D 0` does not take it away (2026-12-20, shots2/). So `--at N` freezes a
LATER frame: the demo runs as a timedemo, where every frame advances it exactly 50 ms whatever the
frame rate, and after N frames `timedemo 0` and `cl_freezeDemo 1` stop it there (bare cvar
commands: the command line's `+set` lines are applied once at startup and never reach the
command buffer that `wait` delays). The same N stops every ICD on the same demo frame.

`--title quake3` does the same in Quake III's `demo four`, whose cgame does honour `cg_draw2D 0`:
its bench.cfg (v56k_bench Quake3.bench_cfg) is replaced by one that plays the timedemo, waits N
frames and freezes it, with the FPS counter and the 2D layer off. Wicked3D is RtCW-only, so the
Quake III pictures compare our two trilinear treatments with each other.
Wicked3D's frame on vcr-kmd is a 1152x864 screen with the game's 1024x768 in its lower-left
(perf_1219/rtcw/README.md finding 5); `game.png` beside fb1.png is that 1024x768.

It launches as a bench cell does (v56k_bench's own title class: prepare() keeps the box's configs
first, stages the launcher, the texture pins and r_glIgnoreWicked3D), closes the game with WM_CLOSE
(graceful_kill) and runs the title's cleanup.

    trishot.py <label> [--lane retrogl|openglv5|allours] [--res 1024x768] [--depth 32] [--env K=V ...]
                       [--texmode GL_LINEAR_MIPMAP_LINEAR] [--wait 35]

The ICD a retrogl run uses is V56K_CLEANROOM_ICD (staged as the system ICD; put 0.1.99 back after).
Run it only in a clean cfg 5 boot with the box held off autodeploy (deployhold.py hold ...).
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import v56k_bench as b  # noqa: E402

TOOL = r"C:\vcr\vcrctl.exe"
TIMEDEMO = "+set timedemo 1 +demo wolfbench"
FROZEN = "+set timedemo 0 +set cl_freezeDemo 1 +demo wolfbench"
FROZEN_AT = "+set timedemo 1 +demo wolfbench +wait {n} +timedemo 0 +cl_freezeDemo 1"


def last_json(t):
    for ln in reversed((t or "").strip().splitlines()):
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except json.JSONDecodeError:
                return None
    return None


async def shot(box, label, n, out):
    """one fbshot --clut -> out/fb<n>.png; returns (json, md5 of the BMP's pixels)"""
    r = await box.exec_(rf"{TOOL} fbshot C:\vcr\fb_{label}_{n}.bmp --clut", timeout=120)
    j = last_json(r) or r.strip()[:900]
    d = await box.download(rf"C:\vcr\fb_{label}_{n}.bmp")
    md5 = None
    if d and d[:2] == b"BM":
        bmp = out / f"fb{n}.bmp"
        bmp.write_bytes(d)
        from PIL import Image
        im = Image.open(bmp)
        md5 = hashlib.md5(im.tobytes()).hexdigest()
        im.save(out / f"fb{n}.png", optimize=True)
        bmp.unlink()
        await box.exec_(rf'cmd /c del /f /q "C:\vcr\fb_{label}_{n}.bmp"')
    return j, md5


def isolated_rows(a, b):
    """(rows that differ, True when no two of them are adjacent) for two same-size RGB images"""
    w, h = a.size
    pa, pb = a.tobytes(), b.tobytes()
    rows = [y for y in range(h) if pa[y * w * 3:(y + 1) * w * 3] != pb[y * w * 3:(y + 1) * w * 3]]
    return len(rows), all(r2 - r1 > 1 for r1, r2 in zip(rows, rows[1:]))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--title", default="rtcw", choices=("rtcw", "quake3"))
    ap.add_argument("--lane", default="retrogl", choices=("openglv5", "retrogl", "allours"),
                    help="allours: our ICD AND the Glide V56K_CLEANROOM_GLIDE names, staged beside the game")
    ap.add_argument("--res", default="1024x768")
    ap.add_argument("--depth", type=int, default=32)
    ap.add_argument("--texmode", default="GL_LINEAR_MIPMAP_LINEAR")
    ap.add_argument("--env", action="append", default=[], help="K=V for the game's environment")
    ap.add_argument("--wait", type=int, default=35, help="seconds from the start to the first capture")
    ap.add_argument("--hud", action="store_true", help="keep the 2D layer (scoreboard, HUD)")
    ap.add_argument("--at", type=int, default=0, help="freeze the demo after N timedemo frames (50 ms each)")
    ap.add_argument("--cvar", action="append", default=[], help="NAME=VAL, one more +set")
    a = ap.parse_args()
    w, h = map(int, a.res.split("x"))
    env = dict(e.split("=", 1) for e in a.env)
    out = HERE / os.environ.get("TRISHOT_DIR", "shots") / a.label
    out.mkdir(parents=True, exist_ok=True)
    box = b.Box(a.host)
    if a.title == "quake3" and a.lane == "openglv5":
        raise SystemExit("--title quake3 runs our ICD only (Wicked3D GL is RtCW's)")
    t = b.TITLES[a.title](a.lane)
    pins = [f"r_textureMode={a.texmode}", "r_ext_compressed_textures=1"]
    if not a.hud:
        pins.append("cg_draw2D=0")
    pins += a.cvar
    t.cvars = b.parse_cvar_args(pins)
    plain = t.launch_bat

    frozen = FROZEN_AT.format(n=a.at) if a.at else FROZEN

    def frozen_bat(*args, **kw):
        s = plain(*args, **kw)
        if TIMEDEMO not in s:
            raise SystemExit("the RtCW launch line no longer ends in the timedemo this script replaces")
        return s.replace(TIMEDEMO, frozen)

    def frozen_q3cfg():
        return "\r\n".join(['// trishot.py: demo four frozen after %d timedemo frames' % (a.at or 300),
                             'seta com_maxfps "0"', 'seta r_swapInterval "0"', 'seta r_finish "0"',
                             'seta cg_drawFPS "0"', 'seta cg_draw2D "0"', 'seta timedemo "1"',
                             'demo four', 'wait %d' % (a.at or 300), 'timedemo 0', 'cl_freezeDemo 1', ''])
    if a.title == "quake3":
        frozen = "bench.cfg: " + frozen_q3cfg().replace("\r\n", " ; ")
        t.bench_cfg = frozen_q3cfg
    else:
        t.launch_bat = frozen_bat
    rec = {"label": a.label, "lane": t.tid, "res": a.res, "depth": a.depth, "pins": pins, "env": env,
           "launch": frozen, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    if a.lane in ("retrogl", "allours"):
        await t.identify(box)
    await t.prepare(box, w, h, a.depth, b.bench_env(5, env))
    if a.lane == "allours":
        rec["glide"] = await b.glide_label(box, t.root)
    try:
        await b.graceful_kill(box, t.proc)
        await asyncio.sleep(2)
        await t.start(box)
        await asyncio.sleep(a.wait)
        rec["info"] = last_json(await box.exec_(rf"{TOOL} info"))
        rec["displaycfg"] = (await box.text("DISPLAYCFG get")).strip()
        j1, m1 = await shot(box, a.label, 1, out)
        await asyncio.sleep(3)
        j2, m2 = await shot(box, a.label, 2, out)
        rec["fbshot"] = [j1, j2]
        rec["pixels_md5"] = [m1, m2]
        rec["still"] = bool(m1 and m1 == m2)
        rec["still_rows"] = rec["still"]
        if m1 and m2 and not rec["still"]:
            from PIL import Image
            n, iso = isolated_rows(Image.open(out / "fb1.png").convert("RGB"),
                                   Image.open(out / "fb2.png").convert("RGB"))
            rec["rows_differing"], rec["still_rows"] = n, iso
        if isinstance(j1, dict) and (j1.get("w"), j1.get("h")) != (w, h) and m1:
            from PIL import Image
            im = Image.open(out / "fb1.png")
            if im.size[0] >= w and im.size[1] >= h:
                rec["game_crop"] = [0, im.size[1] - h, w, im.size[1]]
                im.crop(tuple(rec["game_crop"])).save(out / "game.png", optimize=True)
        print("info:", json.dumps({k: (rec["info"] or {}).get(k) for k in ("cur", "mode", "width", "height", "bpp", "refresh", "flags", "exclusive_pid")}))
        print("displaycfg:", rec["displaycfg"])
        print("fbshot 1:", json.dumps(j1)[:700])
        print("still:", rec["still"], "still_rows:", rec["still_rows"], rec.get("rows_differing"), m1, m2)
    finally:
        rec["close"] = await b.graceful_kill(box, t.proc)
        await asyncio.sleep(3)
        log = await box.download(t.log)
        if log:
            (out / "game.log").write_bytes(log)
        rec["cleanup"] = await t.cleanup(box)
        for dest in await b.unstage_local_glide(box):
            rec.setdefault("unstaged", []).append(dest)
        (out / "run.json").write_text(json.dumps(rec, indent=1, default=str))
        print("evidence ->", out)
    return 0


sys.exit(asyncio.run(main()))
