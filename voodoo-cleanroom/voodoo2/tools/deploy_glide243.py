#!/usr/bin/env python3
"""Put a Glide 2 build beside a game on .243 and read it back (Voodoo 2 lane).

The deployed Glide is game-local and placed by hand: it is not in the staged library, so
GAMESYNC never writes or removes it (voodoo2/README.md "Deploy / rollback"). Since 2026-12-28
it covers every applicable Glide 2 title on the box, not only Quake II (TITLES below; the
record is results/deploy_all_1228/README.md).

  python3 tools/deploy_glide243.py out/glide2x_v2.dll --expect-now 12edd324          # Quake II
  python3 tools/deploy_glide243.py out/glide2x_v2.dll --title UnrealGold --expect-now absent
  python3 tools/deploy_glide243.py --title UnrealGold --remove --expect-now cff8df2d  # rollback
  python3 tools/deploy_glide243.py --list

--expect-now takes an md5 prefix, or `absent` (the file must not exist yet).

GLIDE2X.KEP. Two staged launchers (Unreal Gold, Carmageddon 2) delete a game-local GLIDE2X.DLL
at every start - an older library sync left nGlide there - unless GLIDE2X.KEP sits beside it
(scripts/fleet/stage-win9x.py, 2026-12-28). For those titles (marker=True) the tool writes that
marker after the DLL, and --remove deletes both. The library never ships a .KEP
(tests/python/test_win9x_voodoo.py), so every other box behaves as before.

Win9x rules (CLAUDE.md): one connection, closed gracefully; agent-internal commands only
(PROCLIST, DOWNLOAD, UPLOAD, DELETE, DIRLIST - no EXEC of a shell); refuses while the title's
game runs (the loaded DLL is in use). The file it replaces is saved on the host under
--archive (default results/deploy_<stamp>/, gitignored) with its md5. System Glide
(C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL / GLIDE3X.DLL) is never a target: .243's HKLM Run value
Voodoo2 calls the system GLIDE3X at every logon.
"""
import argparse
import asyncio
import datetime
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection, RetroProtocolError  # noqa: E402

G = "E:\\GAMES\\"
# title -> (game-local glide2x.dll path: beside the EXE that loads Glide, because the Win9x
# loader searches the exe's folder first; images that hold it loaded; marker needed)
TITLES = {
    "Quake2Win9x": (G + r"Quake2Win9x\glide2x.dll", ("QUAKE2.EXE",), False),
    "Quake2Complete": (G + r"Quake2Complete\glide2x.dll", ("QUAKE2.EXE",), False),
    "Quake1": (G + r"Quake1\VOODOO\glide2x.dll", ("GLQUAKE.EXE",), False),
    "HexenII": (G + r"HexenII\VOODOO\glide2x.dll", ("GLH2.EXE",), False),
    "HalfLife1": (G + r"HalfLife1\glide2x.dll", ("HL.EXE",), False),
    "SiNGold": (G + r"SiNGold\glide2x.dll", ("SIN.EXE",), False),
    "Kingpin": (G + r"Kingpin\glide2x.dll", ("KINGPIN.EXE",), False),
    "UnrealGold": (G + r"UnrealGold\System\glide2x.dll", ("UNREAL.EXE",), True),
    "UnrealTournament436": (G + r"UnrealTournament436\System\glide2x.dll",
                            ("UNREALTOURNAMENT.EXE",), False),
    "Carmageddon2": (G + r"Carmageddon2\glide2x.dll", ("CARMA2_HW.EXE", "CARMA2.EXE"), True),
    "DieByTheSword": (G + r"DieByTheSword\glide2x.dll", ("WINDIE.EXE",), False),
    "PODGold": (G + r"PODGold\glide2x.dll", ("WPOD3DFX.EXE",), False),
    "Motorhead": (G + r"Motorhead\glide2x.dll", ("MOTOR.EXE",), False),
    "NeedForSpeed2SE": (G + r"NeedForSpeed2SE\glide2x.dll", ("NFS2SEA.EXE",), False),
    "Starsiege": (G + r"Starsiege\glide2x.dll", ("STARSIEGE.EXE",), False),
    "WCProphecy": (G + r"WCProphecy\PROPHECY\glide2x.dll", ("PROPHECY.EXE",), False),
    "WCSecretOps": (G + r"WCProphecy\SECROPS\glide2x.dll", ("SECRETOPS.EXE",), False),
    "RogueSquadron": (G + r"RogueSquadron\ROGUE\glide2x.dll", ("ROGUE SQUADRON.EXE",), False),
}
DEFAULT = "Quake2Win9x"
SYSTEM_DIR = "C:\\WINDOWS\\SYSTEM\\"


def md5(b):
    return hashlib.md5(b).hexdigest()


def marker_of(target):
    return target.rsplit("\\", 1)[0] + "\\GLIDE2X.KEP"


def marker_bytes(dll_md5):
    return (f"GLIDE2X.DLL here was put by voodoo-cleanroom/voodoo2/tools/deploy_glide243.py "
            f"(md5 {dll_md5}).\r\nThe Voodoo launcher keeps a game-local GLIDE2X.DLL while "
            f"this file exists. Delete both to go back to SYSTEM's Glide.\r\n").encode("ascii")


async def read(c, path):
    """bytes, or None when the file is absent (the parent is listed to tell absent from
    unreadable - a negative needs the same rigour as a positive)."""
    parent, name = path.rsplit("\\", 1)
    st, d = await c.send_command(f"DIRLIST {parent}", timeout=60)
    ents = json.loads(d.decode("latin-1"))
    if not any(e["name"].lower() == name.lower() and not e["is_dir"] for e in ents):
        return None
    return await c.command_binary(f"DOWNLOAD {path}", timeout=180)


async def main(a):
    if a.list:
        for t, (p, ims, mk) in TITLES.items():
            print(f"{t:22s} {p}  busy={','.join(ims)}{'  +GLIDE2X.KEP' if mk else ''}")
        return 0
    if a.title not in TITLES:
        print(f"!!! unknown title {a.title}; --list shows them")
        return 2
    target, images, need_marker = TITLES[a.title]
    if target.upper().startswith(SYSTEM_DIR):
        print("!!! never the system Glide")
        return 2
    if not a.remove and not a.dll:
        print("!!! give a DLL, or --remove")
        return 2
    new = Path(a.dll).read_bytes() if a.dll else None
    want = md5(new) if new else None
    c = RetroConnection(a.host, a.port)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        st, d = await c.send_command("PROCLIST", timeout=60)
        procs = json.loads(d.decode("ascii", "replace"))
        procs = procs.get("processes", procs) if isinstance(procs, dict) else procs
        names = {(p.get("name") or "").upper().rsplit("\\", 1)[-1] for p in procs}
        hit = sorted(names & {i.upper() for i in images})
        if hit:
            print(f"!!! {', '.join(hit)} is running - not deploying")
            return 3
        try:
            cur = await read(c, target)
        except (RetroProtocolError, ValueError) as e:
            print(f"!!! {target} unreadable ({e}) - not deploying")
            return 2
        now = md5(cur) if cur is not None else None
        print(f"{target} now: {now or 'absent'} ({len(cur) if cur is not None else 0} bytes)")
        if a.expect_now:
            ok = (now is None) if a.expect_now == "absent" else (now or "").startswith(a.expect_now)
            if not ok:
                print(f"!!! expected {a.expect_now} - not changing anything")
                return 2
        mk = marker_of(target)
        if a.remove:
            if cur is not None:
                keep = Path(a.archive) if a.archive else HERE.parent / "results" / (
                    "deploy_" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
                keep.mkdir(parents=True, exist_ok=True)
                (keep / f"{a.title}_glide2x_removed_{now[:8]}.dll").write_bytes(cur)
                await c.send_command(f"DELETE {target}", timeout=60)
            if need_marker:
                await c.send_command(f"DELETE {mk}", timeout=60)
            gone = await read(c, target)
            mgone = await read(c, mk)
            ok = gone is None and mgone is None
            print(f"{target}: {'removed - SYSTEM Glide loads again' if ok else '!!! STILL PRESENT'}")
            return 0 if ok else 4
        if now == want:
            print(f"already {want}")
        else:
            if cur is not None:
                keep = Path(a.archive) if a.archive else HERE.parent / "results" / (
                    "deploy_" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
                keep.mkdir(parents=True, exist_ok=True)
                (keep / f"{a.title}_glide2x_replaced_{now[:8]}.dll.original").write_bytes(cur)
                print(f"the replaced file is kept on the host: {keep}")
            await c.send_command(f"UPLOAD {target}", binary_payload=new, timeout=180)
        back = await read(c, target)
        ok = back == new
        print(f"{target}: {now or 'absent'} -> {md5(back) if back else 'unreadable'} - "
              f"{'OK' if ok else '!!! NOT the staged bytes'}")
        if ok and need_marker:
            mb = marker_bytes(want)
            await c.send_command(f"UPLOAD {mk}", binary_payload=mb, timeout=60)
            mback = await read(c, mk)
            mok = mback == mb
            print(f"{mk}: {'OK' if mok else '!!! NOT written'}")
            ok = ok and mok
        return 0 if ok else 4
    finally:
        await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dll", nargs="?")
    ap.add_argument("--title", default=DEFAULT)
    ap.add_argument("--remove", action="store_true",
                    help="delete the game-local Glide (and its marker): the rollback")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--archive", default=None, help="where a replaced/removed file is kept")
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--expect-now", dest="expect_now", default=None,
                    help="md5 prefix the deployed file must have first, or 'absent'")
    sys.exit(asyncio.run(main(ap.parse_args())))
