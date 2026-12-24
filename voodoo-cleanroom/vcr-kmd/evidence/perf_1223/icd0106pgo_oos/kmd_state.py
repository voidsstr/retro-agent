#!/usr/bin/env python3
r"""kmd_state.py - read-only: which kernel driver pair (vcr-kmd: the display DLL vcrdd.dll and the miniport
vcrmp.sys) does .124 have on disk? For the out-of-sample PGO step (clean-room lane, 2026-12-24), before
and after its cells: the step REPORTS the pair, it requires no value - the A/B compares two ICDs on one
kernel, so what matters is that the pair did not change during the step (oossum.py compares the two
reads and every cell's versions.json). Written in box_state.py's manner (perf_1220/trilist/gate): one
connection, DOWNLOAD and md5, nothing written.

  python3 kmd_state.py [--host 192.168.1.124]

Prints one line per file, "<path>: <md5> <size> B" (or "<path>: unreadable"), then "KMD STATE: read"
(exit 0) or "KMD STATE: NOT read - ..." (exit 2: the agent did not answer, or a file could not be read).
"""
import argparse
import asyncio
import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection, RetroProtocolError  # noqa: E402

HOST = "192.168.1.124"
# v56k_bench VERSION_FILES' vcr_display and vcr_miniport
FILES = (r"C:\WINDOWS\system32\vcrdd.dll", r"C:\WINDOWS\system32\drivers\vcrmp.sys")


def line_of(path, data):
    """the line kmd_state.py prints for one file (oossum.py reads it back)"""
    if not data:
        return f"{path}: unreadable"
    return f"{path}: {hashlib.md5(data).hexdigest()} {len(data)} B"


async def main(a):
    try:
        c = RetroConnection(a.host, 9898)
        await c.connect("retro-agent-secret", timeout=15.0)
    except Exception as e:                      # noqa: BLE001 - any failure to connect is "not read"
        print(f"KMD STATE: NOT read - the agent on {a.host} did not answer ({type(e).__name__}: {e})")
        return 2
    bad = 0
    try:
        for path in FILES:
            try:
                data = await c.command_binary(f"DOWNLOAD {path}", timeout=120)
            except RetroProtocolError:
                data = None
            print(line_of(path, data))
            bad += not data
    finally:
        await c.close()
    print("KMD STATE: " + ("read" if not bad else f"NOT read - {bad} file(s) unreadable"))
    return 2 if bad else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=HOST)
    sys.exit(asyncio.run(main(ap.parse_args())))
