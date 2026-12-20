#!/usr/bin/env python3
r"""Catch our vcrsplash animation on the V5 6000 (.124) while a title starts: a box-side batch
runs `vcrctl fbshot` back to back (PLAIN reads: no --clut, so no colour-table read can race
Glide's gamma load at open; refused by vcrctl itself under multi-chip AA, and cfg 5 has none),
then b3_title_check.py launches the title from its staged launcher as usual. Afterwards the
frames whose JSON says the overlay layer was scanned out are downloaded, the rest deleted.

    splash_loop.py <label> --dir ... --bat ... --image ... [--n 40]   (b3_title_check's args)

The splash plays for about 1.6 s straight after grSstWinOpen (perf_1218/splash); on 2026-12-18
the first capture after the board opened (2.6 s) was already past it.
"""
import argparse, asyncio, json, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402
from PIL import Image  # noqa: E402

D = r"C:\vcr\spl"


async def text(c, cmd, timeout=60):
    st, d = await c.send_command(cmd, timeout=timeout)
    return d.decode("latin-1", "replace")


async def start_loop(host, n):
    c = RetroConnection(host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        await text(c, f'EXEC cmd /c rd /s /q "{D}" 2>nul & mkdir "{D}"')
        bat = ("@echo off\r\nset n=0\r\n:loop\r\nif exist " + D + "\\stop goto end\r\n"
               "set /a n+=1\r\necho t %TIME% n %n% >> " + D + "\\log.txt\r\n"
               "C:\\vcr\\vcrctl.exe fbshot " + D + "\\s%n%.bmp >> " + D + "\\log.txt 2>&1\r\n"
               f"if %n% lss {n} goto loop\r\n:end\r\necho done >> " + D + "\\log.txt\r\n")
        await c.send_command(rf"UPLOAD {D}\loop.bat", binary_payload=bat.encode("latin-1"))
        await text(c, rf'EXEC cmd /c start "" /min "{D}\loop.bat"')
    finally:
        await c.close()


async def collect(host, out):
    c = RetroConnection(host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    got = []
    try:
        await c.send_command(rf"UPLOAD {D}\stop", binary_payload=b"stop\r\n")
        for _ in range(40):
            await asyncio.sleep(2)
            log = (await c.command_binary(rf"DOWNLOAD {D}\log.txt")).decode("latin-1", "replace")
            if log.rstrip().endswith("done"):
                break
        (out / "loop_log.txt").write_text(log)
        n, t = None, None
        for line in log.splitlines():
            if line.startswith("t "):
                parts = line.split()
                t, n = parts[1], parts[3]
            elif line.startswith("{") and n:
                try:
                    j = json.loads(line)
                except ValueError:
                    continue
                got.append({"n": int(n), "time": t, "w": j.get("w"), "h": j.get("h"),
                            "layer": j.get("layer"), "ok": j.get("ok"), "flips": j.get("flips"),
                            "mean_luma": j.get("mean_luma")})
        # the overlay frames, plus the desktop frame just before the first one
        ov = [g for g in got if g.get("layer") == "overlay"]
        keep = set(g["n"] for g in ov[:12])
        if ov:
            keep.add(ov[0]["n"] - 1)
        for g in got:
            if g["n"] in keep:
                # a read that STOPPED (e.g. "the SLI units changed during the read", the board
                # opening) writes no file - 2026-12-20's frame 8. Note it and go on, or the folder
                # is never removed from the box.
                try:
                    b = await c.command_binary(rf"DOWNLOAD {D}\s{g['n']}.bmp", timeout=120)
                except Exception as e:
                    g["png"] = None
                    g["missing"] = f"{type(e).__name__}: {e}"[:120]
                    continue
                if b[:2] == b"BM":
                    tmp = out / "x.bmp"
                    tmp.write_bytes(b)
                    g["png"] = f"loop_{g['n']:02d}_{g['w']}x{g['h']}.png"
                    Image.open(tmp).convert("RGB").save(out / g["png"])
                    tmp.unlink()
    finally:
        try:
            await text(c, f'EXEC cmd /c rd /s /q "{D}"')
        except Exception as e:
            print(f"!!! could not remove {D} from the box: {e} - delete it by hand")
        await c.close()
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--bat", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--log", default="")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--n", type=int, default=40)
    a = ap.parse_args()
    out = HERE / a.label
    out.mkdir(exist_ok=True)
    asyncio.run(start_loop(a.host, a.n))
    time.sleep(2)
    cmd = [sys.executable, str(HERE / "b3_title_check.py"), a.label, "--dir", a.dir, "--bat", a.bat,
           "--image", a.image, "--host", a.host] + (["--log", a.log] if a.log else [])
    rc = subprocess.call(cmd, cwd=HERE)
    got = asyncio.run(collect(a.host, out))
    (out / "loop.json").write_text(json.dumps(got, indent=1))
    for g in got:
        print(g)
    print("b3_title_check rc", rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
