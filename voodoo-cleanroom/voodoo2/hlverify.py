#!/usr/bin/env python3
"""hlverify.py - is a box's Half-Life tree the library's again?  READ-ONLY (Voodoo 2 lane, .243).

Reads each file with DOWNLOAD (never EXEC type) and compares its md5 with the library's copy
through /mnt/retro-share. A file the library does not ship (opengl32.dll, glide2x.dll, a MiniGL
the runner staged, the run's cfg/demo/log, a snapshot) must be absent from the tree; names are
compared case-insensitively. SYSTEM's Glide is compared with the fleet's 3.02.02 kit and is
only reported - 3dfx drivers in SYSTEM are never changed by the runner.

    python3 voodoo-cleanroom/voodoo2/hlverify.py --out results/hl1222/verify_before.json
Exit 0 only when every check holds.
"""
import argparse
import asyncio
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)
from client.retro_protocol import RetroConnection  # noqa: E402
from v2run import Box, md5  # noqa: E402

LIB = "/mnt/retro-share/Files/Games-Library/HalfLife1"
KIT_GLIDE = "/mnt/retro-share/Files/Drivers/3DFX/Win9x/voodoo2-30202-fleet/GLIDE2X.DLL"
SAME = ("hl.exe", "hw.dll", "sw.dll", "3dfxgl.dll", "gldrv\\3dfxgl.dll", "gldrv\\drvmap.txt",
        "valve\\config.cfg", "valve\\autoexec.cfg", "HLV9X.REG", "Play Half-Life - Voodoo.bat",
        "DESKFIX9.EXE", "install.reg")
# what the runner stages or leaves, and the library never ships
ROOT_ABSENT = re.compile(r"^(opengl32|glide2x|glide3x|g2stock)\.dll$|^mgl[a-z0-9_]{0,5}\.dll$|"
                         r"^RUN\.BAT$|^fps\.txt$|^qconsole\.log$|^c0a0\d{4}\.bmp$", re.I)
MOD_ABSENT = re.compile(r"^v2hl\.cfg$|^v2post\.cfg$|^v2hl1\.dem$|^qconsole\.log$|^c0a0\d{4}\.bmp$", re.I)


def lib_path(rel):
    """the library file for a tree-relative path, matched case-insensitively per component"""
    cur = LIB
    for part in rel.split("\\"):
        if not os.path.isdir(cur):
            return None
        hit = [n for n in os.listdir(cur) if n.lower() == part.lower()]
        if not hit:
            return None
        cur = os.path.join(cur, hit[0])
    return cur


def absent_hits(names, rx, library_names):
    """names in the tree that match rx and that the library does not ship"""
    lib = {n.lower() for n in library_names}
    return sorted(n for n in names if rx.search(n) and n.lower() not in lib)


async def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="192.168.1.243")
    ap.add_argument("--port", type=int, default=9898)
    ap.add_argument("--game-dir", default=r"E:\GAMES\HalfLife1")
    ap.add_argument("--out", required=True)
    ap.add_argument("--known", action="append", default=[], metavar="REL=MD5",
                    help="a file the library does not ship that was in the tree BEFORE the runs "
                         "(e.g. valve\\qconsole.log=<md5>): accepted while its md5 still matches")
    a = ap.parse_args(argv)
    gd = a.game_dir
    known = {k.lower(): v for k, v in (kv.split("=", 1) for kv in a.known)}
    rep = {"host": a.host, "game_dir": gd, "files": {}, "problems": []}
    c = RetroConnection(a.host, a.port)
    await c.connect("retro-agent-secret", timeout=15.0)
    box = Box(c)
    try:
        for rel in SAME:
            lp = lib_path(rel)
            want = md5(open(lp, "rb").read()) if lp else None
            got_b = await box.read(gd + "\\" + rel)
            got = md5(got_b) if got_b is not None else None
            ok = (want == got)
            rep["files"][rel] = {"library": want, "tree": got, "ok": ok}
            if not ok:
                rep["problems"].append("%s: tree %s, library %s" % (rel, got, want))
        for folder, rx, libdir in ((gd, ROOT_ABSENT, LIB), (gd + "\\valve", MOD_ABSENT, os.path.join(LIB, "valve"))):
            st, d = await box.cmd("DIRLIST " + folder)
            names = [e["name"] for e in json.loads(d)]
            extra = absent_hits(names, rx, os.listdir(libdir))
            rep["files"]["%s (not in the library)" % folder] = extra
            for n in extra:
                rel = (folder[len(gd) + 1:] + "\\" + n) if folder != gd else n
                if rel.lower() in known:
                    b = await box.read(folder + "\\" + n)
                    got = md5(b) if b is not None else None
                    rep["files"]["%s (there before the runs)" % rel] = {"md5": got, "expected": known[rel.lower()],
                                                                       "ok": got == known[rel.lower()]}
                    if got == known[rel.lower()]:
                        continue
                rep["problems"].append("%s holds %s" % (folder, n))
        sysg = await box.read(r"C:\WINDOWS\SYSTEM\GLIDE2X.DLL")
        rep["system_glide2x"] = {"md5": md5(sysg) if sysg else None,
                                 "kit_md5": md5(open(KIT_GLIDE, "rb").read()) if os.path.exists(KIT_GLIDE) else None}
        rep["system_glide2x"]["is_kit"] = rep["system_glide2x"]["md5"] == rep["system_glide2x"]["kit_md5"]
        st, d = await box.cmd("PROCLIST")
        rep["hl_running"] = any(p["name"].split("\\")[-1].upper() == "HL.EXE" for p in json.loads(d))
        if rep["hl_running"]:
            rep["problems"].append("hl.exe is running")
    finally:
        try:
            await c.close()
        except Exception:  # noqa: BLE001
            pass
    rep["ok"] = not rep["problems"]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps({"ok": rep["ok"], "problems": rep["problems"], "system_glide2x": rep["system_glide2x"]}, indent=1))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
