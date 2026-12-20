#!/usr/bin/env python3
r"""stage_glide2.py - AmigaMerlin's Glide 2 beside one UE1 game for an A/B arm, then gone again (H8, 2026-12-20).

.124's system32 glide2x.dll is our g2on3 (2902ff25) since 2026-12-18; AmigaMerlin's translator is
kept beside it as system32\glide2x_am31.dll (a0d0841a). A game-local glide2x.dll shadows system32,
so staging AmigaMerlin's copy beside the exe gives one game the other translator with nothing in
system32 changing. The game's log names which one loaded ("Found Glide: 2.70 1.00.01.0106GXP"
against "Found Glide: 2.60.00.0415 g2on3 0.1"); the bench's versions.json names only system32.

  stage_glide2.py check            system32 glide2x is ours (2902ff25) and glide2x_am31 is there
  stage_glide2.py stage   <dir>    FILECOPY glide2x_am31 -> <dir>\glide2x.dll, read back a0d0841a
  stage_glide2.py unstage <dir>    DELETE <dir>\glide2x.dll (only when it IS AmigaMerlin's), listing shows it gone

Every step refuses while a UE1 game runs (the DLL would be in use) and exits non-zero on any
mismatch, so a runner can stop rather than measure the wrong arm.
"""
import asyncio, hashlib, json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection, RetroProtocolError

HOST = "192.168.1.124"
SYS = r"C:\WINDOWS\system32"
OURS, AM = "2902ff25", "a0d0841a"
GAMES = ("unreal.exe", "deusex.exe", "unrealtournament.exe")


async def md5_of(c, path):
    try:
        return hashlib.md5(await c.command_binary(f"DOWNLOAD {path}", timeout=120)).hexdigest()[:8]
    except RetroProtocolError:
        return None


async def listing(c, d):
    st, out = await c.send_command(f"DIRLIST {d}", timeout=60)
    try:
        return {e["name"].lower() for e in json.loads(out.decode("latin-1", "replace"))}
    except ValueError:
        return None


async def main(argv):
    if not argv or argv[0] not in ("check", "stage", "unstage") or (argv[0] != "check" and len(argv) < 2):
        print(__doc__)
        return 2
    op = argv[0]
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        procs = {p.get("name", "").lower() for p in json.loads(await c.command_text("PROCLIST", timeout=30))}
        if procs & set(GAMES):
            print(f"!!! refusing: {', '.join(sorted(procs & set(GAMES)))} is running")
            return 1
        if op == "check":
            s, a = await md5_of(c, SYS + r"\glide2x.dll"), await md5_of(c, SYS + r"\glide2x_am31.dll")
            print(f"system32 glide2x.dll {s}, glide2x_am31.dll {a}")
            return 0 if (s == OURS and a == AM) else 1
        d = argv[1].rstrip("\\")
        names = await listing(c, d)
        if names is None:
            print(f"!!! {d} could not be listed")
            return 1
        local = d + r"\glide2x.dll"
        if op == "stage":
            if "glide2x.dll" in names:
                h = await md5_of(c, local)
                if h == AM:
                    print(f"{local}: already AmigaMerlin's ({AM})")
                    return 0
                print(f"!!! refusing: {local} already exists ({h}) and is not AmigaMerlin's")
                return 1
            await c.command_text(rf"FILECOPY {SYS}\glide2x_am31.dll|{local}", timeout=120)
            h = await md5_of(c, local)
            print(f"staged {local}: {h} {'ok' if h == AM else '!!! want ' + AM}")
            return 0 if h == AM else 1
        # unstage
        if "glide2x.dll" not in names:
            print(f"{local}: absent ok")
            return 0
        h = await md5_of(c, local)
        if h != AM:
            print(f"!!! refusing to delete {local}: it is {h}, not AmigaMerlin's {AM} - not ours to remove")
            return 1
        await c.send_command(f"DELETE {local}", timeout=60)
        names = await listing(c, d)
        gone = names is not None and "glide2x.dll" not in names
        print(f"removed {local}: {'gone ok' if gone else '!!! STILL THERE'}")
        return 0 if gone else 1
    finally:
        await c.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
