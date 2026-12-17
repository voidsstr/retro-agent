"""Wait until an image name is gone from .124's process list (default 240 s).

A game still shutting down after its WM_CLOSE makes the next launch on the box fail - DOOM 3 did
exactly that between two capture runs on 2026-12-16 (perf_1216/facesky/README.md). Exit 0 = gone.
    python3 wait_gone.py DOOM3.exe [--host 192.168.1.124] [--timeout 240]
"""
import argparse, asyncio, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402


async def main(a):
    t0 = time.time()
    while time.time() - t0 < a.timeout:
        c = RetroConnection(a.host, 9898)
        await c.connect("retro-agent-secret", timeout=15.0)
        alive = a.image.lower() in (await c.command_text("PROCLIST")).lower()
        await c.close()
        if not alive:
            print(f"{a.image} gone after {int(time.time() - t0)} s")
            return 0
        await asyncio.sleep(5)
    print(f"!!! {a.image} still running after {a.timeout} s")
    return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--timeout", type=int, default=240)
    sys.exit(asyncio.run(main(ap.parse_args())))
