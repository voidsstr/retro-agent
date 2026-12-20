#!/usr/bin/env python3
r"""Untimed DOOM 3 capture on .124 for the h5 Glide TRILIST gate (clean-room lane, 2026-12-20).

Stock DOOM3.exe plays demo1 on the box's system ICD (retroicd.dll, which must already be the deployed
0.1.100 `aa5b20e2` - this tool stages no ICD) over the CANDIDATE h5 Glide staged beside DOOM3.exe:
the ICD's glide3x.dll import resolves from the exe's folder first, so a game-local copy is the Glide
under test while system32's stays as it is. The engine takes its own screenshots at fixed demo
frames (`+wait <frames> +screenshot`, default seven: frames 300, 600 ... 2100), so two runs compare
pixel for pixel. FX_GLIDE_TRILIST=0 (--env) is the deployed code path; unset is the list.

DOOM 3 frames drift between two runs of one build on this box (perf_1217/d3ref section 2); with one
build in both arms, frames 300, 900, 1800 and 2100 were 0.00 % changed and 600, 1200 and 1500 were not
(perf_1219/lsplit, cmp_ls1.txt). So several runs per arm, interleaved, and cmp_tl.py judges a frame
by the cross-arm changes against the same-arm ones.

The game-local glide3x.dll is removed again in a `finally`, and the run says so after listing the
folder. Run it in a clean cfg 5 boot with the box held off autodeploy (deployhold.py hold ...).

  python3 d3shots_tl.py --tag off1 --glide ../glide3x_h5_trilist_c_63ef9874.dll --want-icd aa5b20e2 \
      --cvar image_useNormalCompression=1 --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0 \
      --env RETROGL_TEXREVAL=1 --env FX_GLIDE_TRILIST=0
"""
import argparse, asyncio, hashlib, io, json, sys, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection
from PIL import Image

HOST = "192.168.1.124"
ROOT = r"C:\Games\Doom3"
SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
LOCAL_GLIDE = ROOT + r"\glide3x.dll"
HERE = Path(__file__).resolve().parent


def md5(b):
    return hashlib.md5(b).hexdigest()


async def main(a):
    w, h = (int(x) for x in a.res.split("x"))
    out = HERE / "shots_d3"
    out.mkdir(exist_ok=True)
    glide = Path(a.glide)
    if not glide.is_absolute():
        glide = HERE / glide
    gdata = glide.read_bytes()
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)

    async def ex(cmd, t=60):
        st, d = await c.send_command(f"EXEC {cmd}", timeout=t + 10)
        return d.decode("ascii", "replace")

    async def names(path):
        st, d = await c.send_command(f"DIRLIST {path}", timeout=60)
        try:
            return [x["name"] for x in json.loads(d.decode("ascii", "replace") or "[]")]
        except ValueError:
            return None

    icd = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
    if not icd or not md5(icd).startswith(a.want_icd):
        await c.close()
        sys.exit(f"!!! the box's system ICD is {md5(icd) if icd else 'unreadable'}, not {a.want_icd} "
                 f"- refusing (nothing staged)")
    print(f"system ICD {md5(icd)[:8]} (unchanged by this run)")
    if any(n.lower() == "glide3x.dll" for n in (await names(ROOT) or [])):
        await c.close()
        sys.exit(f"!!! {LOCAL_GLIDE} is already there - not ours to replace (nothing staged)")
    try:
        await c.send_command(rf"UPLOAD {LOCAL_GLIDE}", binary_payload=gdata)
        back = await c.command_binary(rf"DOWNLOAD {LOCAL_GLIDE}")
        assert back == gdata, "the staged glide3x.dll did not read back"
        print(f"staged {glide.name} {md5(back)[:8]} beside DOOM3.exe")
        await ex(rf'cmd /c del /f /q "{ROOT}\base\screenshots\*.tga" 2>nul')
        await ex(rf'cmd /c del /f /q "{ROOT}\base\qconsole.log" 2>nul')
        waits = [int(x) for x in a.waits.split(",")]
        shots = " ".join(f"+wait {n} +screenshot" for n in waits)
        sets = "".join(f"set {e}\r\n" for e in a.env)
        cvars = "".join(f"+set {k} {v} " for k, v in (x.split("=", 1) for x in a.cvar))
        bat = ("@echo off\r\nset FX_GLIDE_SWAPINTERVAL=0\r\n" + sets +
               f'cd /d "{ROOT}"\r\n'
               f'DOOM3.exe +set fs_basepath "{ROOT}" +set fs_savepath "{ROOT}" +set logFile 2 +set r_mode -1 '
               f"+set r_customWidth {w} +set r_customHeight {h} +set r_fullscreen 1 +set r_swapInterval 0 "
               f"+set com_machineSpec 0 +execMachineSpec {cvars}+gfxInfo +timedemo demo1 {shots}\r\n")
        await c.send_command(rf"UPLOAD {ROOT}\V56KTL.BAT", binary_payload=bat.encode())
        await c.send_command(rf"LAUNCH {ROOT}\V56KTL.BAT")
        t0, got = time.time(), []
        while time.time() - t0 < 1500 and len(got) < len(waits):
            await asyncio.sleep(20)
            got = sorted(n for n in (await names(rf"{ROOT}\base\screenshots") or []) if n.lower().endswith(".tga"))
        t1 = time.time()
        log = b""
        while time.time() - t1 < 900:
            log = await c.command_binary(rf"DOWNLOAD {ROOT}\base\qconsole.log")
            if log and b"frames rendered in" in log:
                break
            await asyncio.sleep(15)
        (out / f"{a.tag}_qconsole.log").write_bytes(log or b"")
        txt = (log or b"").decode("latin-1", "replace")
        who = [l.strip() for l in txt.splitlines() if "GL_RENDERER" in l or "GL_VERSION" in l]
        print("\n".join(who[-2:]) or "!!! no GL strings in the console log")
        await asyncio.sleep(5)
        for i, n in enumerate(got):
            data = await c.command_binary(rf"DOWNLOAD {ROOT}\base\screenshots\{n}")
            img = Image.open(io.BytesIO(data))
            dst = out / f"{a.tag}_{w}x{h}_{i}.png"
            img.save(dst, optimize=True)
            print(dst.name, img.size)
        if len(got) < len(waits):
            print(f"!!! {len(got)} of {len(waits)} screenshots")
        await ex('cmd /c taskkill /im "DOOM3.exe" 2>nul', 30)
        await asyncio.sleep(10)
        res = await ex('cmd /c tasklist /fi "imagename eq DOOM3.exe" /nh', 30)
        if "doom3.exe" in res.lower():
            print("still running 10 s after WM_CLOSE - forcing it")
            await ex('cmd /c taskkill /f /im "DOOM3.exe" 2>nul', 30)
            await asyncio.sleep(10)
        else:
            print("closed cleanly")
    finally:
        await ex(rf'cmd /c if exist "{LOCAL_GLIDE}" del /f /q "{LOCAL_GLIDE}"', 30)
        await ex(rf'cmd /c del /f /q "{ROOT}\V56KTL.BAT" 2>nul', 30)
        left = await names(ROOT)
        if left is None or any(n.lower() == "glide3x.dll" for n in left):
            print(f"!!! {LOCAL_GLIDE} is STILL THERE (or the folder could not be listed) - delete it by hand")
        else:
            print(f"removed {LOCAL_GLIDE} (folder listed: gone)")
        icd2 = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
        print(f"system ICD after: {md5(icd2)[:8] if icd2 else 'unreadable'}")
        await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--glide", required=True, help="the h5 glide3x.dll to stage beside DOOM3.exe")
    ap.add_argument("--want-icd", required=True, help="md5 prefix the box's system ICD must already be")
    ap.add_argument("--res", default="640x480")
    ap.add_argument("--waits", default="300,300,300,300,300,300,300")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL")
    ap.add_argument("--cvar", action="append", default=[], metavar="NAME=VAL")
    asyncio.run(main(ap.parse_args()))
