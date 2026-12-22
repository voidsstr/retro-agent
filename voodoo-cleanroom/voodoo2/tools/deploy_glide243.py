#!/usr/bin/env python3
"""Put a Glide build beside Quake II on .243 (E:\\GAMES\\Quake2Win9x\\glide2x.dll) and read it back.

Voodoo 2 lane. The deployed Glide is game-local and placed by hand: it is not in the staged
library, so GAMESYNC never writes or removes it (voodoo2/README.md "Deploy / rollback").

  python3 tools/deploy_glide243.py out/glide2x_v2.dll --expect-now 12edd324
  python3 tools/deploy_glide243.py out/deployed-12edd324/glide2x_v2.dll --expect-now 79b8644c   # rollback

Win9x rules (CLAUDE.md): one connection, closed gracefully; agent-internal commands only (PROCLIST,
DOWNLOAD, UPLOAD, no EXEC of a shell); refuses while QUAKE2.EXE runs (the loaded DLL is in use).
The file it replaces is saved on the host under results/deploy_<stamp>/ with its md5.
"""
import argparse
import asyncio
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection, RetroProtocolError  # noqa: E402

TARGET = r"E:\GAMES\Quake2Win9x\glide2x.dll"


def md5(b):
    return hashlib.md5(b).hexdigest()


async def main(a):
    new = Path(a.dll).read_bytes()
    want = md5(new)
    c = RetroConnection(a.host, a.port)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        st, d = await c.send_command("PROCLIST", timeout=60)
        procs = json.loads(d.decode("ascii", "replace"))
        procs = procs.get("processes", procs) if isinstance(procs, dict) else procs
        names = {(p.get("name") or "").upper() for p in procs}
        if "QUAKE2.EXE" in names:
            print("!!! QUAKE2.EXE is running - not deploying")
            return 3
        try:
            cur = await c.command_binary(rf"DOWNLOAD {TARGET}", timeout=120)
        except RetroProtocolError as e:
            print(f"!!! {TARGET} unreadable ({e}) - not deploying")
            return 2
        now = md5(cur) if cur else None
        print(f"{TARGET} now: {now or 'absent'} ({len(cur) if cur else 0} bytes)")
        if a.expect_now and not (now or "").startswith(a.expect_now):
            print(f"!!! expected {a.expect_now}* - not deploying")
            return 2
        if now == want:
            print(f"already {want}")
            return 0
        if cur:
            keep = HERE.parent / "results" / ("deploy_" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
            keep.mkdir(parents=True, exist_ok=True)
            (keep / f"glide2x_replaced_{now[:8]}.dll.original").write_bytes(cur)
            print(f"the replaced file is kept on the host: {keep}")
        await c.send_command(rf"UPLOAD {TARGET}", binary_payload=new, timeout=120)
        back = await c.command_binary(rf"DOWNLOAD {TARGET}", timeout=120)
        ok = back == new
        print(f"{TARGET}: {now} -> {md5(back) if back else 'unreadable'} - {'OK' if ok else '!!! NOT the staged bytes'}")
        return 0 if ok else 4
    finally:
        await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dll")
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--expect-now", dest="expect_now", default=None,
                    help="md5 prefix the deployed file must have first")
    sys.exit(asyncio.run(main(ap.parse_args())))
