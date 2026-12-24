#!/usr/bin/env python3
"""The staged Halo 2 title must stay ABLE TO PLAY ONLINE.

WHY THIS EXISTS. Halo 2's online play is Project Cartographer, and two of its
preconditions are silent when broken - the game still starts, still renders,
still reaches a menu, and simply has no online in it:

  1. CARTOGRAPHER ACCEPTS ONE BUILD, 1.00.00.11122, AND NOTHING ELSE. Its
     xlive.dll reads the host process's own version resource and exits with
     "loaded into unsupported game version". The tree shipped 11081 until
     2026-12-24 and therefore had no online for its whole staged life. Anyone
     restoring a disc-version halo2.exe here puts it straight back, and the
     only symptom is a missing menu.

  2. CARTOGRAPHER IS VISTA+ ONLY AND MUST NOT SHIP UNDER ITS ACTIVE NAME. Its
     xlive.dll statically imports dwmapi.dll and the Vista-only kernel32
     SRW-lock / condition-variable calls, and a game-local DLL SHADOWS the one
     in system32 - so an xlive.dll staged active is a load-time kill on every
     XP box, before main, with nothing on screen. It ships as
     xlive.dll.cartographer and the launcher puts it in place on Vista+ only.
     This is the same trap dwmapi.dll.xpshim already exists for, which is why
     it is worth a test rather than a comment.

It SKIPS, loudly, when the share is not mounted.
"""
import os
import re
import struct
import unittest

LIB = "/mnt/retro-share/Files/Games-Library/Halo2"
WANT_VERSION = "1.00.00.11122"


def product_version(path):
    """The ProductVersion string out of a PE's version resource."""
    with open(path, "rb") as f:
        d = f.read()
    m = re.search(re.escape("ProductVersion".encode("utf-16-le")), d)
    if not m:
        return None
    tail = d[m.end():m.end() + 80].decode("utf-16-le", "replace")
    return tail.strip("\x00").split("\x00")[0].strip()


def imports(path):
    """({dll}, {(dll, function)}) from a PE32's import table.

    The DLL set is kept SEPARATELY from the named functions on purpose: this
    xlive.dll imports dwmapi.dll BY ORDINAL ONLY, so a set keyed on function
    names does not contain it at all and the dependency reads as absent."""
    with open(path, "rb") as f:
        d = f.read()
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    nsec = struct.unpack_from("<H", d, pe + 6)[0]
    opt = pe + 24
    base = opt + struct.unpack_from("<H", d, pe + 20)[0]
    secs = []
    for i in range(nsec):
        o = base + i * 40
        vs, va, rs, raw = struct.unpack_from("<IIII", d, o + 8)
        secs.append((va, max(vs, rs), raw))

    def r2o(r):
        for va, sz, raw in secs:
            if va <= r < va + sz:
                return raw + (r - va)
        return None

    dlls, out = set(), set()
    i = r2o(struct.unpack_from("<I", d, opt + 96 + 8)[0])
    while True:
        ot, _ts, _fc, nm, fa = struct.unpack_from("<IIIII", d, i)
        if nm == 0:
            break
        o = r2o(nm)
        dll = d[o:d.index(b"\0", o)].decode().lower()
        dlls.add(dll)
        t = r2o(ot or fa)
        while True:
            e = struct.unpack_from("<I", d, t)[0]
            if e == 0:
                break
            if not e & 0x80000000:
                no = r2o(e) + 2
                out.add((dll, d[no:d.index(b"\0", no)].decode()))
            t += 4
        i += 20
    return dlls, out


@unittest.skipUnless(os.path.isdir(LIB),
                     "SKIPPED LOUDLY: %s is not mounted - the staged Halo 2 "
                     "title was NOT checked" % LIB)
class StagedHalo2PlaysOnline(unittest.TestCase):

    def test_halo2_exe_is_the_one_build_cartographer_accepts(self):
        v = product_version(os.path.join(LIB, "halo2.exe"))
        self.assertEqual(
            v, WANT_VERSION,
            "staged halo2.exe is %r. Project Cartographer accepts ONLY %s and "
            "exits on anything else, so online play is gone - silently, with a "
            "game that still starts. The disc build is 1.00.00.11081."
            % (v, WANT_VERSION))

    def test_cartographer_ships_inactive_so_it_cannot_load_on_xp(self):
        self.assertTrue(
            os.path.isfile(os.path.join(LIB, "xlive.dll.cartographer")),
            "xlive.dll.cartographer is missing - there is no online play")
        self.assertFalse(
            os.path.exists(os.path.join(LIB, "xlive.dll")),
            "an ACTIVE xlive.dll is staged. Cartographer's is Vista+ only and a "
            "game-local DLL shadows system32, so every XP box would die at load "
            "before main. It must stay xlive.dll.cartographer.")

    def test_that_inactive_name_is_not_mere_caution_it_really_needs_vista(self):
        """If this ever stops being true the rule above can be revisited."""
        dlls, imp = imports(os.path.join(LIB, "xlive.dll.cartographer"))
        self.assertIn("dwmapi.dll", dlls,
                      "expected the dwmapi.dll dependency XP does not have")
        vista = {f for d, f in imp if d == "kernel32.dll"
                 and f in ("AcquireSRWLockExclusive", "SleepConditionVariableSRW",
                           "GetLocaleInfoEx", "TryAcquireSRWLockExclusive")}
        self.assertTrue(vista, "expected Vista-only kernel32 imports")

    def test_the_launcher_installs_it_on_vista_and_removes_it_on_xp(self):
        bat = open(os.path.join(LIB, "Play Halo 2.bat"),
                   "rb").read().decode("ascii", "replace")
        xp = bat[bat.index(":xp"):bat.index(":vistaplus")]
        vp = bat[bat.index(":vistaplus"):bat.index(":checklive")]
        self.assertIn("xlive.dll.cartographer", vp,
                      "the Vista+ branch never puts Cartographer in place")
        self.assertRegex(vp, r'copy /y "%~dp0xlive\.dll\.cartographer" "%~dp0xlive\.dll"')
        self.assertRegex(xp, r'del /q "%~dp0xlive\.dll"',
                         "the XP branch must delete a stale xlive.dll - a box "
                         "that was once Vista+ would otherwise die at load")
        self.assertNotIn("xlive.dll.cartographer", xp,
                         "the XP branch must never install Cartographer")

    def test_the_payload_cartographer_needs_is_staged(self):
        for rel in ("xinput9_1_0.dll",
                    "mods/maps/carto_shared.map",
                    "mods/maps/mainmenu_bitmaps.map",
                    "maps/derelict.map",
                    "maps/highplains.map"):
            p = os.path.join(LIB, *rel.split("/"))
            self.assertTrue(os.path.isfile(p), "missing from the staged tree: " + rel)


if __name__ == "__main__":
    unittest.main()
