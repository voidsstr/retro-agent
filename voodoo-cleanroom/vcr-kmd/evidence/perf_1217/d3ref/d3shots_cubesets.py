#!/usr/bin/env python3
r"""DOOM 3 demo1 on .124 with DOOM 3's cube maps replaced, for the cube-map lookup the V5 draws in
RETROGL_CUBEMAP=face: d3ref's reference harness (harness/run_ref.sh) renders the same frames on Mesa
llvmpipe with the same cube sets, so the two can be compared face by face and texel by texel.

A copy of perf_1216/facesky/d3shots_facesky.py (the same command line, the same waits, the same
screenshots: the engine's own glReadPixels of each frame, no AA) plus --pk4: the given pk4 goes in
as base\zzcubeid.pk4 for the run. id Tech 4 searches a game folder's pk4s before its loose files and
the later-sorting pk4s first (FileSystem.cpp, AddGameDirectory), and on the box the base and save
paths are the same folder, so only a pk4 that sorts after pak000 can replace env/*.tga there -
proved on the reference first (the pk4 frame equals the loose-file one, mean |difference| 0.39).
The pk4 is deleted again whatever happens, and its absence is checked by listing the folder.

Stages the given ICD as system32\retroicd.dll for the run and puts the box's own back afterwards
(kept once, beside this script, as retroicd_box_original.dll - never commit it). Run only when no
bench round or queue is using the box.

  python3 d3shots_cubesets.py --tag cs95_faceid --icd ../icd095/opengl32_retail_v0.1.95.dll \
      --pk4 harness/cubesets/zzfaceid.pk4 --waits 100,100,... \
      --cvar image_useNormalCompression=1 --env RETROGL_CUBEMAP=face
"""
import argparse, asyncio, io, json, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]  # voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3ref -> repo root
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection
from PIL import Image

HOST = "192.168.1.124"
ROOT = r"C:\Games\Doom3"
SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
HERE = Path(__file__).resolve().parent


async def main(a):
    w, h = (int(x) for x in a.res.split("x"))
    out = HERE / "v5"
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
    pk4 = Path(a.pk4)
    if not pk4.is_absolute():
        pk4 = HERE / pk4
    PK4 = rf"{ROOT}\base\zzcubeid.pk4"
    try:
        await c.send_command(rf"UPLOAD {PK4}", binary_payload=pk4.read_bytes())
        assert await c.command_binary(rf"DOWNLOAD {PK4}") == pk4.read_bytes(), "the cube-set pk4 did not read back"
        print("cube set", pk4.name, "in place as", PK4)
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
        # the cube set out again - a game folder left holding it would draw solid-colour reflections
        await c.send_command(rf"DELETE {PK4}")
        st, d = await c.send_command(rf"DIRLIST {ROOT}\base")
        left = [x["name"] for x in json.loads(d.decode("ascii", "replace") or "[]")
                if x["name"].lower() == "zzcubeid.pk4"]
        print("!!! zzcubeid.pk4 is STILL in the game folder" if left else "cube set removed (base listed: no zzcubeid.pk4)")
        await c.send_command(rf"UPLOAD {SYS_ICD}", binary_payload=orig.read_bytes())
        back = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
        print("box ICD restored" if back == orig.read_bytes() else "!!! box ICD NOT restored")
        await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--icd", required=True)
    ap.add_argument("--pk4", required=True, help="cube set, installed as base\\zzcubeid.pk4 for the run")
    ap.add_argument("--exe", default="DOOM3.exe")
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--waits", default="300,600,600")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL")
    ap.add_argument("--cvar", action="append", default=[], metavar="NAME=VAL")
    asyncio.run(main(ap.parse_args()))
