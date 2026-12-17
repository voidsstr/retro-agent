#!/usr/bin/env python3
"""DOOM 3 viewpoint captures on .124: load a map, teleport to fixed viewpoints and take the engine's own
screenshots there, so one arm (RETROGL_CUBEMAP=face) can be compared pixel for pixel with another (the
default, which drops cube-map draws) at places where a cube-mapped sky or reflection is in view.

The viewpoints come from a JSON list (spots.json): [{"id": "...", "map": "game/<name>",
"setviewpos": "X Y Z YAW"}, ...]. Every command goes in base\\d3spots.cfg, run with +exec - never on the
command line: id Tech 4's ParseCommandLine keeps '+' arguments in 32 console lines with no bounds check,
and more than 32 killed DOOM 3 at startup with no log (facesky, 2026-12-16).

Per map the cfg runs: map <name>; wait <settle>; god; notarget; noclip; then per spot
setviewpos X Y Z YAW; wait <hold>; screenshot - and quit at the end. The HUD and the gun are hidden
(g_showHud 0, ui_showGun 0) so the frame is the scene. Single-player cheats need no sv_cheats.

Stages the given ICD as system32\\retroicd.dll for the run and puts the box's own back afterwards (kept
once, beside this script, as retroicd_box_original.dll). Run only when no bench round is using the box.

Keeps the box awake while it waits (a SHIFT every 4 minutes; a screensaver found up is ended and
reported): XP's 10-minute screensaver came up over DOOM 3 while a map loaded and DOOM 3 stopped there.
At its time limit it photographs the screen (<tag>_timeout.png) before closing DOOM 3.

  python3 d3shots_spots.py --tag skip --icd ../../perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll \\
      --spots spots.json --cvar image_useNormalCompression=1
  python3 d3shots_spots.py --tag face ... --env RETROGL_CUBEMAP=face
"""
import argparse, asyncio, io, json, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]  # voodoo-cleanroom/vcr-kmd/evidence/<dir>/<dir> -> repo root
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection
from PIL import Image

HOST = "192.168.1.124"
ROOT = r"C:\Games\Doom3"
SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
HERE = Path(__file__).resolve().parent


def build_cfg(spots, settle, hold):
    """The command sequence, map by map in the order the spots first name them; returns (cfg, order)."""
    maps, order = {}, []
    for s in spots:
        maps.setdefault(s["map"], []).append(s)
    lines = ["set g_showHud 0", "set ui_showGun 0", "set com_showFPS 0"]
    for m, ss in maps.items():
        # a map that opens with a cutscene needs a longer settle (a spot may carry "settle": frames);
        # setviewpos during a cutscene moves the player while the camera still shows the cutscene
        st = max([settle] + [int(s.get("settle", 0)) for s in ss])
        lines += [f"map {m}", f"wait {st}", "god", "notarget", "noclip"]
        for s in ss:
            x, y, z, yaw = s["setviewpos"].split()
            lines += [f"setviewpos {x} {y} {z} {yaw}", f"wait {hold}", "screenshot"]
            order.append(s["id"])
    lines.append("quit")
    return "\n".join(lines) + "\n", order


async def main(a):
    w, h = (int(x) for x in a.res.split("x"))
    spots = json.loads(Path(a.spots).read_text())
    cfg, order = build_cfg(spots, a.settle, a.hold)
    out = HERE / "shots"
    out.mkdir(exist_ok=True)
    (out / f"{a.tag}_d3spots.cfg").write_text(cfg)
    if a.dry_run:
        print(cfg)
        return
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)

    async def ex(cmd, t=60):
        st, d = await c.send_command(f"EXEC {cmd}", timeout=t + 10)
        return d.decode("ascii", "replace")

    async def running():
        res = await ex(f'cmd /c tasklist /fi "imagename eq {a.exe}" /nh', 30)
        return a.exe.lower() in res.lower()

    orig = HERE / "retroicd_box_original.dll"
    if not orig.exists():
        orig.write_bytes(await c.command_binary(rf"DOWNLOAD {SYS_ICD}"))
    icd = Path(a.icd)
    if not icd.is_absolute():
        icd = HERE / icd
    if await running():
        raise SystemExit(f"!!! {a.exe} is already running on the box - not launching another")
    await c.send_command(rf"UPLOAD {SYS_ICD}", binary_payload=icd.read_bytes())
    back = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
    assert back == icd.read_bytes(), "the staged ICD did not read back"
    try:
        await ex(rf'cmd /c del /f /q "{ROOT}\base\screenshots\*.tga" 2>nul')
        await ex(rf'cmd /c del /f /q "{ROOT}\base\qconsole.log" 2>nul')
        await c.send_command(rf"UPLOAD {ROOT}\base\d3spots.cfg", binary_payload=cfg.encode())
        sets = "".join(f"set {e}\r\n" for e in a.env)
        cvars = "".join(f"+set {k} {v} " for k, v in (x.split("=", 1) for x in a.cvar))
        bat = ("@echo off\r\nset FX_GLIDE_SWAPINTERVAL=0\r\n" + sets +
               f'cd /d "{ROOT}"\r\n'
               f'{a.exe} +set fs_basepath "{ROOT}" +set fs_savepath "{ROOT}" +set logFile 2 +set r_mode -1 '
               f"+set r_customWidth {w} +set r_customHeight {h} +set r_fullscreen 1 +set r_swapInterval 0 "
               f"+set com_machineSpec 0 +execMachineSpec {cvars}+gfxInfo +exec d3spots.cfg\r\n")
        await c.send_command(rf"UPLOAD {ROOT}\V56KSPOT.BAT", binary_payload=bat.encode())
        wl = json.loads(await c.command_text("WINLIST"))
        fg = wl.get("foreground") or {}
        if fg.get("class") == "WindowsScreenSaverClass" and fg.get("pid"):
            await c.send_command(f"PROCKILL {fg['pid']}")
            print("ended the screensaver (pid", fg["pid"], ")")
            await asyncio.sleep(3)
        await c.send_command(rf"LAUNCH {ROOT}\V56KSPOT.BAT")
        t0, got, alive, woke = time.time(), [], True, time.time()
        while time.time() - t0 < a.timeout and len(got) < len(order):
            await asyncio.sleep(20)
            # Keep the box awake: the screensaver (Starfield, 10 min) started over DOOM 3 while delta1
            # loaded and DOOM 3 stopped there, its `wait` never finishing (novbo face arm, 2026-12-17
            # 02:26, shots/facenv_screen_0226_screensaver.png). A SHIFT every 4 minutes resets the idle
            # timer (gpu_ab.py wake()); a screensaver up anyway is ended and said, as at the launch.
            if time.time() - woke >= 240:
                woke = time.time()
                try:
                    await c.command_text("UIKEY SHIFT")
                except Exception as e:
                    print(f"UIKEY SHIFT at {int(time.time() - t0)} s: {e}")
            try:
                fg = json.loads(await c.command_text("WINLIST")).get("foreground") or {}
                if fg.get("class") == "WindowsScreenSaverClass" and fg.get("pid"):
                    await c.send_command(f"PROCKILL {fg['pid']}")
                    print(f"!!! the screensaver was up at {int(time.time() - t0)} s - ended (pid {fg['pid']})")
            except Exception as e:
                print(f"WINLIST at {int(time.time() - t0)} s: {e}")
            st, d = await c.send_command(rf"DIRLIST {ROOT}\base\screenshots")
            try:
                got = sorted(x["name"] for x in json.loads(d.decode("ascii", "replace") or "[]")
                             if x["name"].lower().endswith(".tga"))
            except Exception:
                got = []
            if time.time() - t0 > 300 and not await running():
                alive = False
                print("!!!", a.exe, "exited after", int(time.time() - t0), "s with", len(got), "of",
                      len(order), "screenshots")
                break
        print(f"{len(got)} of {len(order)} screenshots after {int(time.time() - t0)} s")
        if alive and len(got) < len(order):
            # timed out with the game still up: photograph what it shows (GDI reads an XP fullscreen
            # surface) - a slideshow, a cutscene and a stuck frame look the same from the shot count
            try:
                bmp = await c.command_binary("SCREENSHOT 0")
                Image.open(io.BytesIO(bmp)).save(out / f"{a.tag}_timeout.png", optimize=True)
                print(f"{a.tag}_timeout.png: the screen at the timeout")
            except Exception as e:
                print("no timeout screenshot:", e)
        await asyncio.sleep(5)
        try:
            log = await c.command_binary(rf"DOWNLOAD {ROOT}\base\qconsole.log")
        except Exception as e:
            print("qconsole.log not readable:", e)
            log = b""
        (out / f"{a.tag}_qconsole.log").write_bytes(log)
        for n, sid in zip(got, order):
            data = await c.command_binary(rf"DOWNLOAD {ROOT}\base\screenshots\{n}")
            img = Image.open(io.BytesIO(data))
            dst = out / f"{a.tag}_{sid}.png"
            img.save(dst, optimize=True)
            print(dst.name, img.size)
        if alive and await running():
            await ex(f'cmd /c taskkill /im "{a.exe}" 2>nul', 30)
        # DOOM 3 can outlive a 10 s wait after WM_CLOSE (facesky run 2); wait for it to really go
        for _ in range(48):
            if not await running():
                break
            await asyncio.sleep(5)
        print("!!! still running 240 s after WM_CLOSE" if await running() else "closed cleanly")
        (out / f"{a.tag}_retrogl.log").write_bytes(await c.command_binary(r"DOWNLOAD C:\retrogl.log"))
    finally:
        await c.send_command(rf"UPLOAD {SYS_ICD}", binary_payload=orig.read_bytes())
        back = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
        print("box ICD restored" if back == orig.read_bytes() else "!!! box ICD NOT restored")
        await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--icd", required=True)
    ap.add_argument("--spots", required=True)
    ap.add_argument("--exe", default="DOOM3.exe")
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--settle", type=int, default=300, help="frames to wait after each map load")
    ap.add_argument("--hold", type=int, default=90, help="frames to wait at each viewpoint")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL")
    ap.add_argument("--cvar", action="append", default=[], metavar="NAME=VAL")
    ap.add_argument("--dry-run", action="store_true", help="print the cfg and stop")
    asyncio.run(main(ap.parse_args()))
