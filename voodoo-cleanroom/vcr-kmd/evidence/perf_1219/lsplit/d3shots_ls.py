#!/usr/bin/env python3
"""Untimed DOOM 3 capture on .124 for ICD candidate RETROGL_LIGHTSPLIT (B1): stock DOOM3.exe plays demo1
and takes the engine's own screenshots at fixed demo frames (`wait <frames>` in the command buffer,
default 300/900/1500), so two arms compare pixel for pixel. The ICD's log (C:\\retrogl.log, written
as the context closes) is kept beside the shots: its `lightsplit totals:` line is the run's count of
draws and triangles cut.

Derived from perf_1215/doom3_093/d3shots_093.py with one change that matters: the ICD put back
afterwards is the one the box HAD when this run started (read at the start, held in memory, saved
to --keep for a manual recovery), and the run refuses unless that is one of --expect. The older
scripts keep one 'box original' beside themselves forever - perf_1217/d3ref's is 0.1.94 - and
putting that back would downgrade a box on 0.1.99.

  python3 d3shots_ls.py --tag ls0 --icd opengl32_retail_v0.1.100ls1.dll \\
      --expect 684ac267,b28e5e02 --keep /path/box_icd_before.dll \\
      --waits 300,300,300,300,300,300,300 --cvar image_useNormalCompression=1 \\
      --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0 --env RETROGL_LIGHTSPLIT=0
"""
import argparse, asyncio, hashlib, io, json, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection
from PIL import Image

HOST = "192.168.1.124"
ROOT = r"C:\Games\Doom3"
SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
HERE = Path(__file__).resolve().parent


def md5(b):
    return hashlib.md5(b).hexdigest()


async def main(a):
    w, h = (int(x) for x in a.res.split("x"))
    out = HERE / "shots"
    out.mkdir(exist_ok=True)
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)

    async def ex(cmd, t=60):
        st, d = await c.send_command(f"EXEC {cmd}", timeout=t + 10)
        return d.decode("ascii", "replace")

    before = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
    expect = [x.strip().lower() for x in a.expect.split(",") if x.strip()]
    if not before or not any(md5(before).startswith(e) for e in expect):
        await c.close()
        sys.exit(f"!!! the box's system ICD is {md5(before) if before else 'unreadable'}, "
                 f"not one of {expect} - refusing (nothing staged)")
    Path(a.keep).write_bytes(before)
    print(f"box ICD before: {md5(before)} ({len(before)} bytes), kept in {a.keep}")
    icd = Path(a.icd)
    if not icd.is_absolute():
        icd = HERE / icd
    try:
        await c.send_command(rf"UPLOAD {SYS_ICD}", binary_payload=icd.read_bytes())
        back = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
        assert back == icd.read_bytes(), "the staged ICD did not read back"
        print(f"staged {icd.name} {md5(back)}")
        await ex(rf'cmd /c del /f /q "{ROOT}\base\screenshots\*.tga" 2>nul')
        await ex(rf'cmd /c del /f /q "{ROOT}\base\qconsole.log" 2>nul')
        await ex(r'cmd /c del /f /q C:\retrogl.log 2>nul')
        waits = [int(x) for x in a.waits.split(",")]
        shots = " ".join(f"+wait {n} +screenshot" for n in waits)
        sets = "".join(f"set {e}\r\n" for e in a.env)
        cvars = "".join(f"+set {k} {v} " for k, v in (x.split("=", 1) for x in a.cvar))
        bat = ("@echo off\r\nset FX_GLIDE_SWAPINTERVAL=0\r\n" + sets +
               f'cd /d "{ROOT}"\r\n'
               f'{a.exe} +set fs_basepath "{ROOT}" +set fs_savepath "{ROOT}" +set logFile 2 +set r_mode -1 '
               f"+set r_customWidth {w} +set r_customHeight {h} +set r_fullscreen 1 +set r_swapInterval 0 "
               f"+set com_machineSpec 0 +execMachineSpec {cvars}+gfxInfo +timedemo demo1 {shots}\r\n")
        await c.send_command(rf"UPLOAD {ROOT}\V56KSHOT.BAT", binary_payload=bat.encode())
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
        t1 = time.time()
        log = b""
        while time.time() - t1 < 900:
            log = await c.command_binary(rf"DOWNLOAD {ROOT}\base\qconsole.log")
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
        await asyncio.sleep(10)
        res = await ex(f'cmd /c tasklist /fi "imagename eq {a.exe}" /nh', 30)
        print("still running after WM_CLOSE" if a.exe.lower() in res.lower() else "closed cleanly")
        await asyncio.sleep(5)
        rlog = await c.command_binary(r"DOWNLOAD C:\retrogl.log")
        (out / f"{a.tag}_retrogl.log").write_bytes(rlog)
        for line in rlog.decode("latin-1").splitlines():
            if "lightsplit" in line or "RETROGL_LIGHTSPLIT" in line:
                print(line.strip())
    finally:
        await c.send_command(rf"UPLOAD {SYS_ICD}", binary_payload=before)
        back = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
        print(f"box ICD restored to {md5(before)}" if back == before else "!!! box ICD NOT restored")
        await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--icd", required=True)
    ap.add_argument("--expect", required=True, help="comma list of md5 prefixes the box's ICD may be")
    ap.add_argument("--keep", required=True, help="where to save the box's ICD before the run")
    ap.add_argument("--exe", default="DOOM3.exe")
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--waits", default="300,600,600")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL")
    ap.add_argument("--cvar", action="append", default=[], metavar="NAME=VAL")
    asyncio.run(main(ap.parse_args()))
