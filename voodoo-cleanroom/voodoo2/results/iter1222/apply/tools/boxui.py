#!/usr/bin/env python3
"""boxui.py - look at .243's screen and press a dialog's own button (one connection, closed
gracefully; no EXEC, no PROCKILL):
  boxui.py winlist | procs | shot OUT.png | click X Y"""
import asyncio
import io
import json
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.cache/v2iter-apply/x2"))
from client.retro_protocol import RetroConnection  # noqa: E402


async def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    c = RetroConnection("192.168.1.243", 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        if cmd == "winlist":
            st, d = await c.send_command("WINLIST")
            print(d.decode("latin-1")[:6000])
        elif cmd == "procs":
            st, d = await c.send_command("PROCLIST")
            try:
                print(sorted({p.get("name") for p in json.loads(d.decode("latin-1"))}))
            except ValueError:
                print(d[:2000])
        elif cmd == "shot":
            from PIL import Image
            st, d = await c.send_command("SCREENSHOT 0", timeout=60.0)
            Image.open(io.BytesIO(d)).save(args[0])
            print("saved", args[0], len(d))
        elif cmd == "click":
            st, d = await c.send_command("UICLICK %d %d" % (int(args[0]), int(args[1])))
            print(st, d[:200])
    finally:
        await c.close()


asyncio.run(main())
