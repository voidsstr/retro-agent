#!/usr/bin/env python3
"""Untimed DOOM 3 capture on .124 for ICD 0.1.93: the STOCK DOOM3.exe (cube map + DOT3 + two-sided
stencil advertised to doom3*.exe), plays demo1 and takes the engine's own screenshots (glReadPixels of
the frame it draws - no AA, so the read-back is the image) at fixed points of the demo via the command
buffer's `wait <frames>`, then downloads them as PNGs named <tag>_<n>.png. The same waits on every run
give matched frames, so two arms (bump on / off, compaction on / off) can be compared pixel for pixel.

Stages the given ICD as system32\\retroicd.dll for the run and puts the box's own back afterwards
(kept once, beside this script, as retroicd_box_original.dll). Run only when no bench round is using
the box. The demo's result box is closed (taskkill without /f, i.e. WM_CLOSE) only after the demo has
ended - a WM_CLOSE sent while it still played was ignored (2026-12-15, doom3/d3shots.py).

  python3 d3shots_093.py --tag bump --icd opengl32_retail_v0.1.93_r5.dll \\
      --cvar image_useNormalCompression=1
  python3 d3shots_093.py --tag skip --icd ... --env RETROGL_DOT3=skip
"""
import argparse, asyncio, io, json, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]  # voodoo-cleanroom/vcr-kmd/evidence/perf_1216/facesky -> repo root
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection
from PIL import Image

HOST = "192.168.1.124"
ROOT = r"C:\Games\Doom3"
SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
HERE = Path(__file__).resolve().parent


async def main(a):
    w, h = (int(x) for x in a.res.split("x"))
    out = HERE / "shots"
    out.mkdir(exist_ok=True)
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)

    async def ex(cmd, t=60):
        st, d = await c.send_command(f"EXEC {cmd}", timeout=t + 10)
        return d.decode("ascii", "replace")

    orig = HERE / "retroicd_box_original.dll"
    if not orig.exists():
        orig.write_bytes(await c.command_binary(rf"DOWNLOAD {SYS_ICD}"))
    icd = Path(a.icd)
    if not icd.is_absolute():
        icd = HERE / icd
    await c.send_command(rf"UPLOAD {SYS_ICD}", binary_payload=icd.read_bytes())
    back = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
    assert back == icd.read_bytes(), "the staged ICD did not read back"
    try:
        res = await ex(f'cmd /c tasklist /fi "imagename eq {a.exe}" /nh', 30)
        if a.exe.lower() in res.lower():
            raise SystemExit(f"!!! {a.exe} is already running on the box - not launching another")
        await ex(rf'cmd /c del /f /q "{ROOT}\base\screenshots\*.tga" 2>nul')
        await ex(rf'cmd /c del /f /q "{ROOT}\base\qconsole.log" 2>nul')
        waits = [int(x) for x in a.waits.split(",")]
        # The wait/screenshot pairs go in a cfg the demo execs, NOT on the command line: id Tech 4's
        # ParseCommandLine keeps the '+' commands in a fixed array of 32 console lines with no bounds
        # check (MAX_CONSOLE_LINES), and 21 pairs + the 13 other lines (55) killed DOOM 3 at startup
        # with no log and no dialog (facesky run 1, 2026-12-16).
        cfg = "".join(f"wait {n}\nscreenshot\n" for n in waits)
        await c.send_command(rf"UPLOAD {ROOT}\base\facesky.cfg", binary_payload=cfg.encode())
        shots = "+exec facesky.cfg"
        sets = "".join(f"set {e}\r\n" for e in a.env)
        cvars = "".join(f"+set {k} {v} " for k, v in (x.split("=", 1) for x in a.cvar))
        bat = ("@echo off\r\nset FX_GLIDE_SWAPINTERVAL=0\r\n" + sets +
               f'cd /d "{ROOT}"\r\n'
               f'{a.exe} +set fs_basepath "{ROOT}" +set fs_savepath "{ROOT}" +set logFile 2 +set r_mode -1 '
               f"+set r_customWidth {w} +set r_customHeight {h} +set r_fullscreen 1 +set r_swapInterval 0 "
               f"+set com_machineSpec 0 +execMachineSpec {cvars}+gfxInfo +timedemo demo1 {shots}\r\n")
        await c.send_command(rf"UPLOAD {ROOT}\V56KSHOT.BAT", binary_payload=bat.encode())
        wl = json.loads(await c.command_text("WINLIST"))
        fg = wl.get("foreground") or {}
        if fg.get("class") == "WindowsScreenSaverClass" and fg.get("pid"):
            await c.send_command(f"PROCKILL {fg['pid']}")
            print("ended the screensaver (pid", fg["pid"], ")")
            await asyncio.sleep(3)
        await c.send_command(rf"LAUNCH {ROOT}\V56KSHOT.BAT")
        t0, got = time.time(), []
        while time.time() - t0 < 1500 and len(got) < len(waits):
            await asyncio.sleep(20)
            st, d = await c.send_command(rf"DIRLIST {ROOT}\base\screenshots")
            try:
                got = sorted(x["name"] for x in json.loads(d.decode("ascii", "replace") or "[]")
                             if x["name"].lower().endswith(".tga"))
            except Exception:
                got = []
            if not got and time.time() - t0 > 300 and a.exe.lower() not in (await c.command_text("PROCLIST")).lower():
                print("!!!", a.exe, "is not running after", int(time.time() - t0), "s and took no screenshot")
                break
        t1 = time.time()
        log = b""
        while time.time() - t1 < 900:
            try:
                log = await c.command_binary(rf"DOWNLOAD {ROOT}\base\qconsole.log")
            except Exception as e:  # no log yet - or the game never started (see the cfg note above)
                print("qconsole.log not readable:", e)
                log = b""
                if a.exe.lower() not in (await c.command_text("PROCLIST")).lower():
                    print("!!!", a.exe, "is not running and wrote no qconsole.log - giving up on this run")
                    break
            if log and b"frames rendered in" in log:
                break
            await asyncio.sleep(15)
        (out / f"{a.tag}_qconsole.log").write_bytes(log or b"")
        await asyncio.sleep(5)
        for i, n in enumerate(got):
            data = await c.command_binary(rf"DOWNLOAD {ROOT}\base\screenshots\{n}")
            img = Image.open(io.BytesIO(data))
            dst = out / f"{a.tag}_{w}x{h}_{i}.png"
            img.save(dst, optimize=True)
            print(dst.name, img.size)
        await ex(f'cmd /c taskkill /im "{a.exe}" 2>nul', 30)
        # DOOM 3 takes its time to shut down after the WM_CLOSE (facesky run 2: still alive after
        # 10 s, and the NEXT run's launch then failed while it lived). Wait for it to really go.
        for _ in range(24):
            await asyncio.sleep(5)
            res = await ex(f'cmd /c tasklist /fi "imagename eq {a.exe}" /nh', 30)
            if a.exe.lower() not in res.lower():
                break
        print("still running 120 s after WM_CLOSE" if a.exe.lower() in res.lower() else "closed cleanly")
        # the ICD's own account of the run (its totals are written as the context closes)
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
    ap.add_argument("--exe", default="DOOM3.exe")
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--waits", default="300,600,600")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL")
    ap.add_argument("--cvar", action="append", default=[], metavar="NAME=VAL")
    asyncio.run(main(ap.parse_args()))
