#!/usr/bin/env python3
"""texmodes.py - read, on .124, the texture mode each smoke title ARCHIVES in its own config
(perf_0102/deploy0107b, clean-room lane, 2027-01-02). Read-only: every file is fetched by DOWNLOAD,
never through EXEC. Writes a text report and a JSON map {title key: mode or ""} that pairsum.py
uses for a row that logs no texture_mode of its own (the bench sets none for Quake II).

Why: the 0.1.107 gate judged Quake II as a title the trilinear default does not touch, and .124's
baseq2\\config.cfg asks for GL_LINEAR_MIPMAP_LINEAR (retro-3dfx FINDINGS 2027-01-02 05:50).

  python3 texmodes.py --host 192.168.1.124 --out texmodes_before.txt --json texmodes.json
  python3 texmodes.py --selftest
"""
import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))

# key -> [(label, path, cvar)]; the FIRST file that carries the cvar gives the key's archived mode
FILES = {
    "q2": [("Quake II", r"C:\Games\Quake2Complete\baseq2\config.cfg", "gl_texturemode")],
    "q3": [("Quake III per-user", r"C:\Documents and Settings\Administrator\Application Data\Quake3\baseq3\q3config.cfg", "r_textureMode"),
           ("Quake III", r"C:\Games\Quake3-TeamArena\baseq3\q3config.cfg", "r_textureMode")],
    "rt16": [("RtCW", r"C:\Games\ReturnToCastleWolfenstein\main\wolfconfig.cfg", "r_textureMode")],
    "cs": [("Counter-Strike 1.6", r"C:\Games\CounterStrike16\cstrike\config.cfg", "gl_texturemode")],
}


def find_mode(text, cvar):
    m = None
    for ln in text.splitlines():
        mm = re.match(r'\s*(?:seta|set)?\s*' + re.escape(cvar) + r'\s+"?([A-Za-z_]+)"?', ln, re.I)
        if mm:
            m = mm.group(1)
    return m


def selftest():
    assert find_mode('set gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"\n', "gl_texturemode") == "GL_LINEAR_MIPMAP_LINEAR"
    assert find_mode('seta r_textureMode "GL_LINEAR_MIPMAP_NEAREST"\r\n', "r_textureMode") == "GL_LINEAR_MIPMAP_NEAREST"
    assert find_mode('bind w +forward\n', "gl_texturemode") is None
    assert find_mode('gl_texturemode GL_NEAREST\n', "gl_texturemode") == "GL_NEAREST"
    print("texmodes.py selftest OK")
    return 0


async def read(host):
    from client.retro_protocol import RetroConnection
    c = RetroConnection(host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    lines, out = [], {}
    try:
        for key, files in FILES.items():
            out[key] = ""
            for label, path, cvar in files:
                try:
                    data = await c.command_binary("DOWNLOAD " + path)
                except Exception as e:  # noqa: BLE001 - a missing file is a fact to report
                    lines.append(f"{label}: {path}: not read ({e})")
                    continue
                mode = find_mode(data.decode("latin1"), cvar)
                lines.append(f"{label}: {path}: " + (f'{cvar} "{mode}"' if mode else f"no {cvar} line (engine default)"))
                if mode and not out[key]:
                    out[key] = mode
    finally:
        await c.close()
    return lines, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--out")
    ap.add_argument("--json")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    lines, out = asyncio.run(read(a.host))
    text = f"texture modes archived on {a.host}, read by DOWNLOAD {time.strftime('%F %T')}\n" + "\n".join(lines) + "\n"
    print(text, end="")
    if a.out:
        Path(a.out).write_text(text)
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1) + "\n")
    return 0 if out.get("q2") is not None else 1


if __name__ == "__main__":
    sys.exit(main())
