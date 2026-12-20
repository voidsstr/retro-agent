#!/usr/bin/env python3
r"""localglide.py - put a candidate h5 glide3x.dll beside one game on .124, and take it away again
(clean-room lane, 2026-12-20; for the TRILIST gate's Counter-Strike 1.6 arm).

  localglide.py stage <game folder> <dll> <md5 prefix>   upload it as <folder>\glide3x.dll, read back
  localglide.py unstage <game folder>                   delete it, then list the folder to prove it

Our ICD loads glide3x.dll by name, and Windows looks in the exe's folder first, so a copy beside
hl.exe is the Glide Counter-Strike gets while system32's stays as it is. The ICD's own log names the
file it resolved ("glide3x.dll  : <path>", icdlog.py fetch), which is the check that the copy was used.

Refuses while a game that loads the ICD is running (the file would be in use), and refuses to stage
over a glide3x.dll that is already there: that one is not ours to overwrite and not ours to delete.
"""
import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6]))
from client.retro_protocol import RetroConnection, RetroProtocolError  # noqa: E402

GAMES = ("hl.exe", "doom3.exe", "quake3.exe", "quake2.exe", "wolfmp.exe", "sam2.exe", "seriousSam.exe")


async def names_in(c, folder):
    st, out = await c.send_command(f"DIRLIST {folder}", timeout=60)
    return {e["name"].lower() for e in json.loads(out.decode("latin-1", "replace"))}


async def run(a):
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    target = a.folder.rstrip("\\") + r"\glide3x.dll"
    try:
        st, d = await c.send_command("PROCLIST", timeout=60)
        live = sorted({p.get("name", "").lower() for p in json.loads(d.decode("ascii", "replace"))}
                      & {g.lower() for g in GAMES})
        if live:
            print(f"!!! {', '.join(live)} running - {target} left alone")
            return 1
        names = await names_in(c, a.folder)
        if a.what == "stage":
            data = Path(a.dll).read_bytes()
            want = hashlib.md5(data).hexdigest()
            if not want.startswith(a.md5):
                print(f"!!! {a.dll} is {want[:8]}, not {a.md5}")
                return 1
            if "glide3x.dll" in names:
                print(f"!!! {target} already exists - not ours to overwrite")
                return 1
            await c.send_command(f"UPLOAD {target}", binary_payload=data, timeout=120)
            try:
                back = hashlib.md5(await c.command_binary(f"DOWNLOAD {target}", timeout=120)).hexdigest()
            except RetroProtocolError as e:
                print(f"!!! {target}: read back failed ({e})")
                return 1
            if back != want:
                print(f"!!! {target}: read back {back[:8]}, sent {want[:8]}")
                return 1
            print(f"{target}: staged {want[:8]}, read back")
            return 0
        if "glide3x.dll" not in names:
            print(f"{target}: not there - nothing to remove")
            return 0
        await c.send_command(f'EXEC cmd /c del /f /q "{target}"', timeout=60)
        if "glide3x.dll" in await names_in(c, a.folder):
            print(f"!!! {target}: STILL THERE after the delete")
            return 1
        print(f"{target}: removed (the folder no longer lists it)")
        return 0
    finally:
        await c.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("stage", "unstage"))
    ap.add_argument("folder")
    ap.add_argument("dll", nargs="?")
    ap.add_argument("md5", nargs="?")
    ap.add_argument("--host", default="192.168.1.124")
    a = ap.parse_args()
    if a.what == "stage" and not (a.dll and a.md5):
        ap.error("stage needs the dll and its md5 prefix")
    sys.exit(asyncio.run(run(a)))


if __name__ == "__main__":
    main()
