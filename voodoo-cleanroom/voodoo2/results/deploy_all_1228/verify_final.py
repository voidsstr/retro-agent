#!/usr/bin/env python3
"""Read back every target of tools/deploy_glide243.py on .243 (DIRLIST + DOWNLOAD only) and the
two launchers this deploy changed; print one line each. 2026-12-28, results/deploy_all_1228."""
import asyncio, hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", ".."))
import deploy_glide243 as d  # noqa: E402
from client.retro_protocol import RetroConnection  # noqa: E402
EXTRA = [r"E:\GAMES\UnrealGold\Play Unreal Gold - Voodoo.bat",
         r"E:\GAMES\Carmageddon2\Play Carmageddon 2 - Voodoo.bat",
         r"C:\WINDOWS\SYSTEM\GLIDE2X.DLL", r"C:\WINDOWS\SYSTEM\GLIDE3X.DLL"]
async def main():
    c = RetroConnection("192.168.1.243", 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        for t, (p, _, mk) in d.TITLES.items():
            for path in [p] + ([d.marker_of(p)] if mk else []):
                b = await d.read(c, path)
                print("%-20s %-10s %s" % (t, hashlib.md5(b).hexdigest()[:8] if b is not None else "absent", path))
        for path in EXTRA:
            b = await d.read(c, path)
            print("%-20s %-10s %s" % ("-", hashlib.md5(b).hexdigest()[:8] if b is not None else "absent", path))
    finally:
        await c.close()
asyncio.run(main())
