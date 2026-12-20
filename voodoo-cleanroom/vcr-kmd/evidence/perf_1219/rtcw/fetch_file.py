#!/usr/bin/env python3
"""fetch_file.py <path on .124> <local file> - DOWNLOAD one file from the box's agent.

Prints the size, or a line starting "!!!" when the file could not be read (a
cell that never wrote it, for instance). Exit 0 either way: the round's script
reports, it does not stop."""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[5]))
from client.retro_protocol import RetroConnection  # noqa: E402


async def main(src, dst, host="192.168.1.124"):
    c = RetroConnection(host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        data = await c.command_binary("DOWNLOAD " + src)
        pathlib.Path(dst).write_bytes(data)
        print(f"{dst}: {len(data)} B")
    except Exception as e:                      # noqa: BLE001
        print(f"!!! {src}: {e}")
    finally:
        await c.close()


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
