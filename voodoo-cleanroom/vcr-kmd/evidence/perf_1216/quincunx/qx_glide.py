#!/usr/bin/env python3
"""Put a given glide3x.dll in .124's system32 and read it back (md5), or check what is there.

  python3 qx_glide.py check                  # md5 of system32\\glide3x.dll, games running
  python3 qx_glide.py stage <dll> [--expect-now <md5 prefix>]
  python3 qx_glide.py glideaa absent|delete  # C:\\glideaa.log: is it absent / delete it

Refuses to stage while a game is running (a loaded glide3x cannot be replaced, and
a game would be holding the board). The rounds' own tools never touch system32's Glide.
"""
import asyncio
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

HOST = "192.168.1.124"
SYS_GLIDE = r"C:\WINDOWS\system32\glide3x.dll"
GLIDEAA = r"C:\glideaa.log"
GAMES = ("quake3.exe", "quake2.exe", "doom3.exe", "unrealtournament.exe", "deusex.exe")


async def main(argv):
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        procs = json.loads(await c.command_text("PROCLIST"))
        names = {(p.get("name") or "").lower() for p in (procs if isinstance(procs, list) else procs.get("processes", []))}
        running = sorted(n for n in names if n in GAMES)
        cur = hashlib.md5(await c.command_binary(rf"DOWNLOAD {SYS_GLIDE}")).hexdigest()
        if argv[0] == "check":
            print(f"system32 glide3x md5 {cur}; games running: {running or 'none'}")
            return 0
        if argv[0] == "glideaa":
            st, d = await c.send_command(rf"DOWNLOAD {GLIDEAA}")
            present = st == 0 and len(d) > 0 and b"Cannot open file" not in d[:64]
            if argv[1] == "delete":
                await c.send_command(rf'EXEC cmd /c del /f /q "{GLIDEAA}"')
                st, d = await c.send_command(rf"DOWNLOAD {GLIDEAA}")
                present = st == 0 and len(d) > 0 and b"Cannot open file" not in d[:64]
                print("glideaa.log", "STILL PRESENT" if present else "deleted (read back absent)")
                return 1 if present else 0
            print("glideaa.log", "PRESENT" if present else "absent")
            return 1 if present else 0
        if argv[0] == "stage":
            dll = Path(argv[1]).read_bytes()
            want = hashlib.md5(dll).hexdigest()
            if "--expect-now" in argv:
                exp = argv[argv.index("--expect-now") + 1]
                if not cur.startswith(exp):
                    print(f"!!! system32 glide3x is {cur}, expected {exp}* - not staging")
                    return 2
            if running:
                print(f"!!! games running {running} - not staging")
                return 3
            if cur == want:
                print(f"system32 glide3x already {want}")
                return 0
            await c.send_command(rf"UPLOAD {SYS_GLIDE}", binary_payload=dll)
            back = hashlib.md5(await c.command_binary(rf"DOWNLOAD {SYS_GLIDE}")).hexdigest()
            print(f"system32 glide3x {cur} -> {back} ({'ok' if back == want else '!!! NOT the staged bytes'})")
            return 0 if back == want else 4
        print(__doc__)
        return 64
    finally:
        await c.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
