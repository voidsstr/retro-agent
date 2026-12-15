#!/usr/bin/env python3
"""Copy the staged DOOM 3 1.3 tree's benchmark subset onto .124 (NOT a GAMESYNC: the capability
gate refuses Doom 3 there, and .124 is frozen against GAMESYNC for the V5 6000 campaign).
Copies DOOM3.exe, base\\ (pk4s, gamex86.dll, doomkey) and pb\\ from the library with xcopy, then
verifies EVERY file's size on the box against the library (the post-condition, not xcopy's word)."""
import asyncio, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from client.retro_protocol import RetroConnection

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.124"
LIB = Path("/mnt/retro-share/Files/Games-Library/Doom3")
SRC = r"Z:\Files\Games-Library\Doom3"
DST = r"C:\Games\Doom3"
PARTS = ["base", "pb"]

def want():
    w = {"DOOM3.exe": (LIB / "DOOM3.exe").stat().st_size}
    for part in PARTS:
        for p in (LIB / part).rglob("*"):
            if p.is_file():
                w[str(p.relative_to(LIB)).replace("/", "\\")] = p.stat().st_size
    return w

async def main():
    w = want()
    print(f"library subset: {len(w)} files, {sum(w.values())/1048576:.1f} MB", flush=True)
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    st, out = await c.send_command(f'EXEC cmd /c mkdir "{DST}" 2>nul & copy /Y "{SRC}\\DOOM3.exe" "{DST}\\DOOM3.exe" < nul')
    print(out.decode("ascii", "replace").strip()[-200:], flush=True)
    for part in PARTS:
        st, out = await c.send_command(
            f'EXECW 900 cmd /c xcopy "{SRC}\\{part}" "{DST}\\{part}\\" /E /I /H /K /Y < nul', timeout=960)
        txt = out.decode("ascii", "replace")
        print(f"[{part}] {txt.strip()[-300:]}", flush=True)
    bad = []
    dirs = {}
    for rel, size in sorted(w.items()):
        d = rel.rsplit("\\", 1)[0] if "\\" in rel else ""
        if d not in dirs:
            st, out = await c.send_command(f'DIRLIST {DST}\\{d}' if d else f'DIRLIST {DST}')
            items = json.loads(out.decode("ascii", "replace") or "[]")
            dirs[d] = {(it.get("name") or "").lower(): it.get("size") for it in items}
        have = dirs[d].get(rel.rsplit("\\", 1)[-1].lower())
        if have != size:
            bad.append((rel, size, have))
    await c.close()
    if bad:
        print("!!! COPY INCOMPLETE:", flush=True)
        for b in bad:
            print("   ", b, flush=True)
        sys.exit(1)
    print(f"verified: all {len(w)} files present at the library's size", flush=True)

asyncio.run(main())
