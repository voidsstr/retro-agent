#!/usr/bin/env python3
r"""box_state.py - read-only: is .124 back as the TRILIST gate found it? (2026-12-20)

The gate stages its candidate Glide beside each game, never in system32, and the deployed ICD
everywhere. Afterwards: no game-local glide3x.dll in the three game folders the lanes use, system32's
glide3x.dll still the deployed 094g C build, and the system ICD and each existing game-local
retrogl.dll the deployed 0.1.100. Prints one line per file and a verdict; exits 1 when anything differs.

  python3 box_state.py [--glide d2c099dc] [--icd aa5b20e2]
"""
import argparse, asyncio, hashlib, json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection, RetroProtocolError

HOST = "192.168.1.124"
FOLDERS = (r"C:\Games\Doom3", r"C:\Games\Quake2Complete", r"C:\Games\Quake3-TeamArena")


async def main(a):
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    bad = []

    async def md5_of(path):
        try:
            return hashlib.md5(await c.command_binary(f"DOWNLOAD {path}", timeout=120)).hexdigest()[:8]
        except RetroProtocolError:
            return None

    try:
        for path, want in ((r"C:\WINDOWS\system32\glide3x.dll", a.glide),
                           (r"C:\WINDOWS\system32\retroicd.dll", a.icd)):
            h = await md5_of(path)
            ok = h == want
            print(f"{path}: {h or 'unreadable'} {'ok' if ok else '!!! want ' + want}")
            bad += [] if ok else [path]
        for d in FOLDERS:
            st, out = await c.send_command(f"DIRLIST {d}", timeout=60)
            try:
                names = {e["name"].lower() for e in json.loads(out.decode("latin-1", "replace"))}
            except ValueError:
                print(f"{d}: !!! could not be listed")
                bad.append(d)
                continue
            if "glide3x.dll" in names:
                print(f"{d}\\glide3x.dll: !!! STILL THERE")
                bad.append(d + r"\glide3x.dll")
            else:
                print(f"{d}\\glide3x.dll: absent ok")
            if "retrogl.dll" in names:
                h = await md5_of(d + r"\retrogl.dll")
                ok = h == a.icd
                print(f"{d}\\retrogl.dll: {h or 'unreadable'} {'ok' if ok else '!!! want ' + a.icd}")
                bad += [] if ok else [d + r"\retrogl.dll"]
    finally:
        await c.close()
    print("BOX STATE: " + ("as found" if not bad else f"{len(bad)} difference(s): " + ", ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--glide", default="d2c099dc", help="md5 prefix system32's glide3x.dll must be")
    ap.add_argument("--icd", default="aa5b20e2", help="md5 prefix of the system ICD and game-local retrogl.dll")
    sys.exit(asyncio.run(main(ap.parse_args())))
