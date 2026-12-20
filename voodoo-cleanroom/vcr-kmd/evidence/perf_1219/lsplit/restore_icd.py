#!/usr/bin/env python3
"""Put a known ICD back as .124's system ICD (C:\\WINDOWS\\system32\\retroicd.dll) at the end of a gate,
and say what the games' own retrogl.dll copies are. The v56k bench's clean-room lane stages only the
game-local retrogl.dll for Quake III / Quake II, so after a DOOM 3 round (which stages the system ICD)
the candidate stays the box's system ICD until something puts the release back - the lsplit1 gate
left it there (2026-12-19). Refuses while a game that loads the ICD is running (the file is in use).
--local puts the same ICD back as each game-local retrogl.dll that EXISTS (never creates one), read
back: a round whose last Quake cell ran a candidate leaves that candidate beside the game - the lsplit3
gate left Quake2Complete on the revision-3 test build (2026-12-19), where the lsplit2 gate's closing
0.1.99 round had put the release back by chance.

  python3 restore_icd.py --icd ../../perf_1218/icd099/opengl32_retail_v0.1.99.dll --want b28e5e02 [--local]
"""
import argparse, asyncio, hashlib, json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection

SYS_ICD = r"C:\WINDOWS\system32\retroicd.dll"
GAMES = ("doom3.exe", "quake3.exe", "quake2.exe", "ioquake3.x86.exe", "hl.exe", "unrealtournament.exe")
# Quake III is C:\Games\Quake3-TeamArena on .124 (v56k_bench Quake3.root); C:\Games\Quake3 does not
# exist there, which read back as "unreadable (error 3)" until 2026-12-20 and left the Quake III
# copy holding whatever the last round staged
LOCAL = (r"C:\Games\Quake3-TeamArena\retrogl.dll", r"C:\Games\Quake2Complete\retrogl.dll")


def md5(b):
    return hashlib.md5(b).hexdigest()


async def main(a):
    icd = Path(a.icd).read_bytes()
    if not md5(icd).startswith(a.want):
        sys.exit(f"!!! {a.icd} is {md5(icd)}, not {a.want}")
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        st, d = await c.send_command("PROCLIST")
        procs = json.loads(d.decode("ascii", "replace"))
        procs = procs.get("processes", procs) if isinstance(procs, dict) else procs
        running = sorted({p.get("name", "").lower() for p in procs} & set(GAMES))
        if running:
            sys.exit(f"!!! {', '.join(running)} running - not touching the system ICD")
        before = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
        print(f"system ICD before: {md5(before) if before else 'unreadable'}")
        if before != icd:
            await c.send_command(rf"UPLOAD {SYS_ICD}", binary_payload=icd)
        back = await c.command_binary(rf"DOWNLOAD {SYS_ICD}")
        ok = back == icd
        print(f"system ICD now:    {md5(back) if back else 'unreadable'} - {'OK' if ok else '!!! NOT the wanted ICD'}")
        for p in LOCAL:
            try:
                b = await c.command_binary(rf"DOWNLOAD {p}")
            except Exception as e:
                print(f"{p}: unreadable ({e})")
                continue
            if not b:
                print(f"{p}: absent")
                continue
            if a.local and b != icd:
                await c.send_command(rf"UPLOAD {p}", binary_payload=icd)
                b2 = await c.command_binary(rf"DOWNLOAD {p}")
                good = b2 == icd
                ok = ok and good
                print(f"{p}: {md5(b)} -> {md5(b2) if b2 else 'unreadable'} - "
                      f"{'OK' if good else '!!! NOT the wanted ICD'}")
            else:
                print(f"{p}: {md5(b)}")
        return 0 if ok else 1
    finally:
        await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--icd", required=True)
    ap.add_argument("--want", required=True, help="md5 prefix the ICD must have")
    ap.add_argument("--local", action="store_true",
                    help="also put it back as each game-local retrogl.dll that exists")
    sys.exit(asyncio.run(main(ap.parse_args())))
