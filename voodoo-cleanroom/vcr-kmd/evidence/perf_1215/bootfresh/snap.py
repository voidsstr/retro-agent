#!/usr/bin/env python3
"""snap.py <out.json> - vcrctl snapshot + info + clock get from .124 (no title running)."""
import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from client.retro_protocol import RetroConnection

async def main(out):
    c = RetroConnection("192.168.1.124", 9898)
    await c.connect("retro-agent-secret", timeout=20)
    rec = {}
    try:
        p = json.loads((await c.send_command("PROCLIST"))[1].decode())
        rec["procs"] = sorted(x["name"] for x in p)
        for k, cmd in (("snapshot", "snapshot"), ("info", "info"), ("clock", "clock get")):
            st, d = await c.send_command(rf"EXEC C:\vcr\vcrctl.exe {cmd}", timeout=90)
            t = d.decode("ascii", "replace").strip().splitlines()
            rec[k] = json.loads(t[-1]) if t and t[-1].startswith("{") else t
    finally:
        await c.close()
    Path(out).write_text(json.dumps(rec, indent=1))

asyncio.run(main(sys.argv[1]))
