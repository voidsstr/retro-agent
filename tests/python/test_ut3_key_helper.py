#!/usr/bin/env python3
"""FLEETUT3.EXE - Unreal Tournament 3's CD key, encrypted per box at launch.

WHY THIS EXISTS
---------------
UT3 2.1 keeps its CD key as EncryptedProductKey= in the per-user
My Games\\Unreal Tournament 3\\UTGame\\Config\\UTEngine.ini: a DPAPI blob
written three decimal digits per byte, protected with 8 bytes of entropy built
from the FIRST network adapter's MAC (UT3.exe 0xb6af60 -> GetAdaptersInfo)
XORed with 0x004a6f65 / 0x47726166. Measured 2026-12-19: a blob captured on
.186 (Win7) put the CD Key screen back up on .123 (XP). So no staged constant
can carry the key; provisioning/ut3key/fleetut3.c encrypts it on each box, and
the staged launcher runs it before UT3.exe. Verified on .186 and .123 from a
wiped user profile: straight to LOGIN, no key prompt, in a match on both.

These tests pin the facts the helper depends on, and the two ways it would
silently break: a key literal in the (public) source, or the helper dropped
from the staged launcher.
"""
import os
import re
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SRC = os.path.join(REPO, 'provisioning', 'ut3key', 'fleetut3.c')
LIB = '/mnt/retro-share/Files/Games-Library/UnrealTournament3'


class HelperSource(unittest.TestCase):
    def setUp(self):
        with open(SRC) as f:
            self.src = f.read()

    def test_entropy_matches_ut3_exe(self):
        # the two constants UT3.exe 2.1 XORs into the MAC (0xb6b052 / 0xb6b064)
        self.assertIn('0x004a6f65', self.src)
        self.assertIn('0x47726166', self.src)
        self.assertIn('GetAdaptersInfo', self.src)

    def test_flags_and_encoding(self):
        # CRYPTPROTECT_UI_FORBIDDEN (push 1 before the call), 3 digits per byte
        self.assertIn('CRYPTPROTECT_UI_FORBIDDEN', self.src)
        self.assertIn('"%03u"', self.src)

    def test_reseeds_a_stale_user_ini(self):
        # UT3 rebuilds UTEngine.ini (and drops the key) when [IniVersion]
        # no longer matches Base/DefaultEngine.ini's mtimes
        self.assertIn('[IniVersion]', self.src)
        self.assertIn('BaseEngine.ini', self.src)
        self.assertIn('DefaultEngine.ini', self.src)

    def test_no_key_literal_in_the_source(self):
        # the key is read from the staged FleetCDKey.txt; this repo is public
        self.assertIn('FleetCDKey.txt', self.src)
        self.assertIsNone(re.search(r'\b[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}\b', self.src))


@unittest.skipUnless(os.path.isdir(LIB), 'share not mounted - UnrealTournament3 NOT CHECKED')
class StagedTree(unittest.TestCase):
    def test_launcher_runs_the_helper_before_the_game(self):
        with open(os.path.join(LIB, 'Play Unreal Tournament 3.bat'), 'rb') as f:
            bat = f.read().decode('latin1')
        h, g = bat.find('FLEETUT3.EXE"'), bat.find('UT3.exe"')
        self.assertGreater(h, 0)
        self.assertGreater(g, h)
        # UE3 ignores a bare ResX=; it needs the dash
        self.assertIn('-ResX=%FR_W% -ResY=%FR_H%', bat)

    def test_tree_has_the_helper_inputs(self):
        for rel in ('FLEETUT3.EXE', 'UTGame/Config/FleetCDKey.txt',
                    'UTGame/Config/FleetUserEngine.ini'):
            self.assertTrue(os.path.isfile(os.path.join(LIB, rel)), rel)

    def test_template_carries_no_machine_state(self):
        with open(os.path.join(LIB, 'UTGame/Config/FleetUserEngine.ini'), 'rb') as f:
            ini = f.read().decode('latin1')
        # per-box detection and Windows accessibility state that UT3 restores
        # on exit must be measured on each box, never shipped from one
        self.assertNotIn('[AppCompat]', ini)
        self.assertNotIn('[WinDrv.Accessibility]', ini)
        self.assertIn('EncryptedProductKey=NotForShip', ini)

    def test_default_engine_ini_is_stock(self):
        with open(os.path.join(LIB, 'UTGame/Config/DefaultEngine.ini'), 'rb') as f:
            self.assertIn(b'EncryptedProductKey=NotForShip', f.read())


if __name__ == '__main__':
    unittest.main()
