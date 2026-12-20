#!/usr/bin/env python3
"""h9_spl2.py - AmigaMerlin removal step 2 on .124: retire system32\\3dfxSpl2.dll.

Clean-room lane, hand-driven (CLAUDE.md: 3dfx drivers are never changed
automatically; this is the explicit, user-requested AmigaMerlin removal,
voodoo-cleanroom/docs/amigamerlin-removal.md section 4, research queue H9).

  h9_spl2.py check     read-only: md5 of every AmigaMerlin file still in
                       system32 (3dfxSpl2.dll, 3dfxSpl3_am31.dll,
                       glide3x_am31.dll, glide2x_am31.dll, 3dfxOGL.dll) against
                       the R11 package's MD5SUMS, and `tasklist /m` for each
                       of them - which running process has it loaded.
  h9_spl2.py retire    3dfxSpl2.dll -> 3dfxSpl2_am31.dll: refuses while any
                       process has it loaded; FILECOPY, the copy's md5 read
                       back equal to the original's BEFORE the original is
                       deleted, then both names read back (the original gone,
                       the copy present). Touches nothing else.
  h9_spl2.py rollback  3dfxSpl2_am31.dll -> 3dfxSpl2.dll by FILECOPY, md5
                       read back. No reboot is needed (nothing loads it).

Never touches 3dfxOGL.dll, 3dfxvs.dll, 3dfxvsm.sys or a service key: those are
step 3 (a harness fix and a user decision) and step 5 (the user's).

Every mode writes <outdir>/h9_<mode>.json and prints RESULT: OK / FAIL.
"""
import argparse
import asyncio
import hashlib
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from client.retro_protocol import RetroConnection  # noqa: E402

SYS32 = r"C:\WINDOWS\system32"
# AmigaMerlin 3.1 R11's driver2k files, from the published package's MD5SUMS
# (Utility\Drivers\AmigaMerlin-3.1-R11-xp-x86\, 2026-12-19).
R11 = {
    "3dfxSpl2.dll": "b453996bc7985e7d1a8b48831daa7a7d",
    "3dfxSpl3_am31.dll": "28cb18687ca97f0bc9ccd19770e49065",
    "glide3x_am31.dll": "8c376063b95fa9a4d05a03626a2a1e5c",
    "glide2x_am31.dll": "a0d0841a178acda0dfc200ef9e31f5db",
    "3dfxOGL.dll": "8912a1388a15a8f6b3a75b6a1a344ee9",
}
SPL2 = SYS32 + r"\3dfxSpl2.dll"
SPL2_KEPT = SYS32 + r"\3dfxSpl2_am31.dll"


async def md5_of(c, path):
    try:
        data = await c.command_binary("DOWNLOAD " + path)
    except Exception as e:                  # noqa: BLE001 - absent is an answer
        return None, str(e)[:120]
    return hashlib.md5(data).hexdigest(), len(data)


async def loaded_by(c, dll):
    """Image names `tasklist /m <dll>` lists; [] when no process has it."""
    out = await c.command_text(f"EXEC tasklist /m {dll}")
    if "No tasks" in out:
        return [], out.strip()[:200]
    names = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1].isdigit():
            names.append(parts[0])
    return names, out.strip()[:400]


async def check(c, rec):
    files, ok = {}, True
    for name, want in R11.items():
        h, n = await md5_of(c, SYS32 + "\\" + name)
        users, raw = await loaded_by(c, name)
        files[name] = {"md5": h, "size_or_error": n, "r11": want,
                       "matches_r11": bool(h and h.startswith(want)),
                       "loaded_by": users, "tasklist": raw}
        print(f"  {name:20s} md5 {h or '-':32s} r11 {'yes' if files[name]['matches_r11'] else 'NO'}"
              f"  loaded by: {', '.join(users) or 'nothing'}")
    rec["files"] = files
    return ok


async def retire(c, rec):
    users, raw = await loaded_by(c, "3dfxSpl2.dll")
    rec["loaded_by_before"] = users
    if users:
        rec["refused"] = f"3dfxSpl2.dll is loaded by {', '.join(users)}"
        print("REFUSED:", rec["refused"])
        return False
    h0, n0 = await md5_of(c, SPL2)
    rec["original"] = {"md5": h0, "size_or_error": n0}
    if not h0:
        rec["refused"] = f"{SPL2} cannot be read: {n0}"
        print("REFUSED:", rec["refused"])
        return False
    hk, _ = await md5_of(c, SPL2_KEPT)
    if hk and hk != h0:
        rec["refused"] = f"{SPL2_KEPT} already exists with a different md5 {hk}"
        print("REFUSED:", rec["refused"])
        return False
    if not hk:
        await c.command_text(f"FILECOPY {SPL2}|{SPL2_KEPT}")
        hk, nk = await md5_of(c, SPL2_KEPT)
        rec["copy"] = {"md5": hk, "size_or_error": nk}
        if hk != h0:
            rec["refused"] = f"the copy reads {hk}, not {h0}: the original is left alone"
            print("FAIL:", rec["refused"])
            return False
    else:
        rec["copy"] = {"md5": hk, "note": "already present, identical"}
    await c.command_text(f"DELETE {SPL2}")
    h1, n1 = await md5_of(c, SPL2)
    hk2, _ = await md5_of(c, SPL2_KEPT)
    rec["after"] = {"original_md5": h1, "original_read": n1, "kept_md5": hk2}
    gone = h1 is None
    kept = hk2 == h0
    print(f"  {SPL2}: {'gone' if gone else 'STILL THERE ' + str(h1)}")
    print(f"  {SPL2_KEPT}: {hk2} ({'= the original' if kept else 'MISMATCH'})")
    return gone and kept


async def rollback(c, rec):
    hk, nk = await md5_of(c, SPL2_KEPT)
    rec["kept"] = {"md5": hk, "size_or_error": nk}
    if not hk:
        print("FAIL: no kept copy to restore:", nk)
        return False
    await c.command_text(f"FILECOPY {SPL2_KEPT}|{SPL2}")
    h1, n1 = await md5_of(c, SPL2)
    rec["restored"] = {"md5": h1, "size_or_error": n1}
    print(f"  {SPL2}: {h1} ({'= the kept copy' if h1 == hk else 'MISMATCH'})")
    return h1 == hk


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("check", "retire", "rollback"))
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--outdir", default=str(pathlib.Path(__file__).resolve().parent))
    a = ap.parse_args()
    rec = {"mode": a.mode, "host": a.host, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    c = RetroConnection(a.host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        ok = await {"check": check, "retire": retire, "rollback": rollback}[a.mode](c, rec)
    finally:
        await c.close()
    rec["ok"] = ok
    out = pathlib.Path(a.outdir) / f"h9_{a.mode}.json"
    out.write_text(json.dumps(rec, indent=1) + "\n")
    print(f"RESULT: {'OK' if ok else 'FAIL'}  ({out})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
