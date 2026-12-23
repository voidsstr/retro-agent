#!/usr/bin/env python3
"""boxfile.py - the few agent-internal file steps the Apply stage needs around a recording run on
.243 (one connection, closed gracefully; DOWNLOAD only, no EXEC):
  boxfile.py ls DIR | mkdir DIR | get REMOTE LOCAL [LIMIT_BYTES] | rm REMOTE | rmdir DIR"""
import asyncio
import hashlib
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
        if cmd == "ls":
            st, d = await c.send_command("DIRLIST " + args[0])
            print(d.decode("latin-1")[:4000] if st != 0xFF else "ERR " + d.decode("latin-1"))
        elif cmd == "mkdir":
            st, d = await c.send_command("MKDIR " + args[0])
            print(st, d[:200])
        elif cmd == "get":
            # refuse a file over the limit (default 20 MB): the agent reads the whole file into one
            # buffer, and .243 runs Windows in 64 MB
            limit = int(args[2]) if len(args) > 2 else 20 * 1024 * 1024
            folder, name = args[0].rsplit("\\", 1)
            st, d = await c.send_command("DIRLIST " + folder)
            size = None
            try:
                for e in json.loads(d.decode("latin-1")):
                    if e.get("name", "").lower() == name.lower():
                        size = e.get("size")
            except ValueError:
                pass
            if size is None or size > limit:
                print("NOT DOWNLOADED", args[0], "size", size, "limit", limit)
                sys.exit(1)
            st, d = await c.send_command("DOWNLOAD " + args[0], timeout=900.0)
            if st == 0xFF or (st == 0 and d.startswith(b"ERR")):
                print("ERR", d[:200])
                sys.exit(1)
            open(args[1], "wb").write(d)
            print(json.dumps({"remote": args[0], "bytes": len(d), "md5": hashlib.md5(d).hexdigest()}))
        elif cmd in ("rm", "rmdir"):
            st, d = await c.send_command("DELETE " + args[0])
            print(st, d[:200])
    finally:
        await c.close()


asyncio.run(main())
