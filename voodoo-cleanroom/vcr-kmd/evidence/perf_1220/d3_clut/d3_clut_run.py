#!/usr/bin/env python3
r"""d3_clut_run.py - what the monitor gets from DOOM 3 on the V5 6000 (queue H1 part b, 2026-12-20).

The question: does the ICD's gamma reach the monitor, or does DOOM 3's own GDI gamma ramp
win? An engine screenshot cannot answer it, and neither can fbshot without --clut: both read the
frame BEFORE the colour table the DAC uses. This script reads the table itself (`vcrctl clut`) and
an `fbshot --clut` while DOOM 3 sits at its main menu (a mostly still scene) at 32 bpp, where
`tc_clut_exact` can be true.

- DOOM 3 is started the way v56k_bench starts it: `.124`'s C:\Games\Doom3 is the benchmark
  campaign's own tree, with no library launcher. Same fs paths, the same `config.spec` marker (so
  the engine's first-run machine spec cannot force r_mode 3), and the bump rows' game setting
  `image_useNormalCompression 1`. There is no timedemo: the game stays at its menu.
- The launch batch is our own `V56KCLUT.BAT`, never the bench's V56KBENCH.BAT, and is deleted at
  the end.
- Reads, in order:
  - `vcrctl info`: flags must carry 0x2000 (`Diag\ClutRead`), or no colour verdict;
  - `vcrctl clut` over both banks;
  - `fbshot --clut`, converted to PNG here;
  - DOOM 3's own log, for the mode it opened.
- WM_CLOSE (never forced): id Tech 4 turns it into a clean quit.
- A deployhold keeps retro-autodeploy off the box for the run.

    d3_clut_run.py <label> [--host 192.168.1.124] [--res 1024x768] [--settle 40]
                   [--gamma 1.6] [--brightness 1.3]   (DOOM 3's own gamma cvars)
"""
import argparse
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

TOOL = r"C:\vcr\vcrctl.exe"
ROOT = r"C:\Games\Doom3"
BAT = ROOT + r"\V56KCLUT.BAT"
IMAGE = "DOOM3.exe"
CLUTREAD = 0x2000
SPEC_MARKER = ("// written by v56k_bench.py before every DOOM 3 run: its presence stops the\r\n"
               "// engine's first-run machine-spec detection from setting r_mode 3 before R_Init\r\n")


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


async def running(c):
    return [x for x in json.loads(await text(c, "PROCLIST")) if x["name"].lower() == IMAGE.lower()]


def launch_bat(w, h, extra=""):
    return "\r\n".join([
        "@echo off",
        f'cd /d "{ROOT}"',
        (f'{IMAGE} +set fs_basepath "{ROOT}" +set fs_savepath "{ROOT}" +set logFile 2 '
         f"+set r_mode -1 +set r_customWidth {w} +set r_customHeight {h} +set r_fullscreen 1 "
         f"+set r_swapInterval 0 +set com_machineSpec 0 +execMachineSpec "
         f"+set image_useNormalCompression 1 {extra}+gfxInfo"),
    ]) + "\r\n"


def hold(ip, minutes, why):
    return subprocess.run([sys.executable, str(REPO / "scripts/fleet/deployhold.py"), "hold", ip, str(minutes), why],
                          check=False).returncode


def release(ip):
    subprocess.run([sys.executable, str(REPO / "scripts/fleet/deployhold.py"), "release", ip], check=False)


async def run(a, out, rec):
    w, h = (int(x) for x in a.res.split("x"))
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        if await running(c):
            print(f"!!! {IMAGE} is already running - not starting another")
            return 2
        info = last_json(await text(c, rf"EXEC {TOOL} info"))
        rec["info_before"] = {k: info.get(k) for k in ("cur", "flags", "log_next_seq", "exclusive_pid")} if info else None
        flags = int(str((info or {}).get("flags", "0")), 0) if info else 0
        rec["clutread_armed"] = bool(flags & CLUTREAD)
        print("vcrctl info:", json.dumps(rec["info_before"]), "ClutRead armed:", rec["clutread_armed"])
        st, _ = await c.send_command(rf"UPLOAD {ROOT}\base\config.spec", binary_payload=SPEC_MARKER.encode("ascii"))
        extra = (f"+set r_gamma {a.gamma} " if a.gamma else "") + \
            (f"+set r_brightness {a.brightness} " if a.brightness else "")
        rec["gamma_args"] = extra.strip()
        st, _ = await c.send_command(f"UPLOAD {BAT}", binary_payload=launch_bat(w, h, extra).encode("ascii"))
        await text(c, rf'EXEC cmd /c del /f /q "{ROOT}\base\qconsole.log"')
        await text(c, f'EXEC cmd /c start "" /D "{ROOT}" "{BAT}"')
        t0, pid = time.time(), None
        while time.time() - t0 < 180:
            await asyncio.sleep(5)
            q = await running(c)
            fg = json.loads(await text(c, "WINLIST")).get("foreground", {})
            if q and fg.get("pid") == q[0]["pid"]:
                pid = q[0]["pid"]
                break
        rec["pid"] = pid
        rec["foreground_after_s"] = round(time.time() - t0)
        if not pid:
            print(f"!!! {IMAGE} did not reach the foreground in 180 s")
            return 3
        await asyncio.sleep(a.settle)
        # which OpenGL/Glide DLLs the game really loaded - the verdict belongs to that stack
        mods = await text(c, f'EXEC cmd /c tasklist /m /fi "imagename eq {IMAGE}"', t=60)
        rec["modules"] = sorted({m.strip(",").lower() for m in mods.replace("\r", " ").split()
                                 if m.lower().strip(",").endswith(".dll")
                                 and any(k in m.lower() for k in ("opengl", "glide", "retro", "3dfx", "gdi32"))})
        print("modules:", rec["modules"])
        rec["clut"] = {}
        for first, count in ((0, 16), (120, 16), (248, 8), (256, 16), (376, 16), (504, 8)):
            t = await text(c, rf"EXEC {TOOL} clut {first} {count}")
            rec["clut"][f"{first}+{count}"] = last_json(t) or t.strip()[:400]
            print(f"clut {first}+{count}:", json.dumps(rec["clut"][f"{first}+{count}"])[:300])
        for n in (1, 2):
            t = await text(c, rf"EXEC {TOOL} fbshot C:\vcr\fb_{a.label}_{n}.bmp --clut", t=120)
            shot = last_json(t) or t.strip()[:600]
            rec[f"fbshot_{n}"] = shot
            print(f"fbshot {n}:", json.dumps(shot)[:900])
            st, d = await c.send_command(rf"DOWNLOAD C:\vcr\fb_{a.label}_{n}.bmp", timeout=120)
            if d[:2] == b"BM":
                bmp = out / f"fbshot_{n}.bmp"
                bmp.write_bytes(d)
                from PIL import Image
                Image.open(bmp).save(out / f"fbshot_{n}.png", optimize=True)
                bmp.unlink()
                await c.send_command(rf"DELETE C:\vcr\fb_{a.label}_{n}.bmp", timeout=30)
            await asyncio.sleep(5)
        print(await text(c, f'EXEC cmd /c taskkill /im "{IMAGE}" 2>&1'))
        for _ in range(30):
            await asyncio.sleep(2)
            if not await running(c):
                rec["closed"] = "WM_CLOSE"
                break
        else:
            rec["closed"] = "STILL RUNNING - not forced"
            print("!!!", rec["closed"])
        await asyncio.sleep(3)
        rec["display_after"] = await text(c, "DISPLAYCFG get")
        st, d = await c.send_command(rf"DOWNLOAD {ROOT}\base\qconsole.log", timeout=60)
        if st != 0xFF and d:     # a file comes back with the BINARY status, not 0
            (out / "qconsole.log").write_bytes(d.replace(b"\r\n", b"\n"))
        (out / "ring.tsv").write_text(await text(c, rf"EXEC {TOOL} log", t=120))
        await c.send_command(f"DELETE {BAT}", timeout=30)
    finally:
        await c.close()
    return 0


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--res", default="1024x768")
    ap.add_argument("--settle", type=int, default=40)
    ap.add_argument("--gamma", default="", help="r_gamma for the run (default: the game's own)")
    ap.add_argument("--brightness", default="", help="r_brightness for the run")
    a = ap.parse_args()
    out = HERE / a.label
    out.mkdir(parents=True, exist_ok=True)
    rec = {"label": a.label, "res": a.res, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    if hold(a.host, 30, f"H1b DOOM 3 fbshot --clut ({a.label})") != 0:
        print("!!! could not take the deploy hold")
        return 1
    try:
        rc = await run(a, out, rec)
    finally:
        release(a.host)
        (out / "run.json").write_text(json.dumps(rec, indent=1))
        print("evidence ->", out)
    return rc


sys.exit(asyncio.run(main()))
