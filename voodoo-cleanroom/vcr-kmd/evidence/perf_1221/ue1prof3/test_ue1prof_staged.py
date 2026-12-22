#!/usr/bin/env python3
r"""Tests for ue1prof3's one change to ue1prof.py (2026-12-22) - no box, no network.

v56k_bench removes a +ours lane's staged <root>\System\glide3x.dll after each cell, so collect cannot
download the module the profiled cell ran. ue1prof2's fetch_modules then wrote "could not be fetched"
(no md5, no symbols) - its module check could never pass. ue1prof3's copy names such a module from
V56K_CLEANROOM_GLIDE, only when the module line's path is a UE1 System folder's glide3x.dll and its
mapped size is that file's SizeOfImage. Both the fixed and the old outcome are asserted, on 094i
(877684c2, SizeOfImage 0x1e7000) against 094g's size (0x1e3000, ue1prof2/modules_*.txt).
"""
import asyncio
import importlib.util
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True     # loading ../ue1prof2/ue1prof.py must not write into that step's folder
REL = Path("voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1prof3")


def _find_step():
    """beside this file, or (copied to tests/python) the repo's ue1prof3 folder"""
    here = Path(__file__).resolve().parent
    if (here / "ue1prof.py").is_file() and here.name == "ue1prof3":
        return here
    for up in here.parents:
        if (up / REL / "ue1prof.py").is_file():
            return up / REL
    raise RuntimeError("ue1prof3/ue1prof.py not found")


HERE = _find_step()
PROF2 = HERE.parent / "ue1prof2" / "ue1prof.py"
GC = HERE.parent / "glide094i" / "glide3x_h5_094i_c_877684c2.dll"
UT = r"C:\Games\UnrealTournament436\System\glide3x.dll"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


new = load(HERE / "ue1prof.py", "ue1prof3_ue1prof")
old = load(PROF2, "ue1prof2_ue1prof") if PROF2.is_file() else None


def fake_pe(size_of_image, pad=b""):
    """the smallest bytes size_of_image() reads: MZ, e_lfanew, PE signature, COFF, SizeOfImage"""
    d = bytearray(0x200)
    d[0:2] = b"MZ"
    struct.pack_into("<I", d, 0x3C, 0x80)
    d[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<I", d, 0x80 + 24 + 56, size_of_image)
    return bytes(d) + pad


class Box:
    """download() answers None for every path in gone, else fixed bytes"""
    def __init__(self, gone=(), have=b"MZ-box-copy"):
        self.gone, self.have = {g.lower() for g in gone}, have

    async def download(self, path):
        return None if path.lower() in self.gone else self.have


def prof_text(path, size):
    # one module line and one sample row in it, in vcrsamp's format (icdprof.parse_profile reads rows
    # as "<eip> <count> <base> <path>")
    base = 0x6E440000
    return f"{base + 0x1000:08x} 10 {base:08x} {path}\n# mod {base:08x} {size:08x} {path}\n"


class StagedCandidate(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.cand = Path(self.d.name) / "cand.dll"
        self.cand.write_bytes(fake_pe(0x1E7000, b"candidate"))
        self._env = os.environ.get("V56K_CLEANROOM_GLIDE")
        os.environ["V56K_CLEANROOM_GLIDE"] = str(self.cand)

    def tearDown(self):
        if self._env is None:
            os.environ.pop("V56K_CLEANROOM_GLIDE", None)
        else:
            os.environ["V56K_CLEANROOM_GLIDE"] = self._env
        self.d.cleanup()

    def test_size_of_image(self):
        self.assertEqual(new.size_of_image(fake_pe(0x1E7000)), 0x1E7000)
        self.assertIsNone(new.size_of_image(b"not a PE"))
        self.assertIsNone(new.size_of_image(b"MZ" + b"\0" * 0x3A + b"\xff\xff\xff\x7f"))

    def test_the_real_builds_sizes(self):
        # 094i and 094g differ in SizeOfImage, which is what makes the match mean something
        if not GC.is_file():
            self.skipTest(f"{GC} not here")
        self.assertEqual(new.size_of_image(GC.read_bytes()), 0x1E7000)
        g = HERE.parents[4] / "voodoo-cleanroom" / "out" / "glide3x_h5.dll"
        if g.is_file() and new.md5(g.read_bytes()).startswith("d2c099dc"):
            self.assertEqual(new.size_of_image(g.read_bytes()), 0x1E3000)

    def test_matches_only_a_ue1_system_glide3x_of_the_candidates_size(self):
        self.assertIsNotNone(new.staged_candidate(UT, 0x1E7000))
        self.assertIsNotNone(new.staged_candidate(r"c:/games/deusex/SYSTEM/GLIDE3X.DLL", 0x1E7000))
        self.assertIsNone(new.staged_candidate(UT, 0x1E3000))            # 094g's size: not the candidate
        self.assertIsNone(new.staged_candidate(r"C:\WINDOWS\system32\glide3x.dll", 0x1E7000))
        self.assertIsNone(new.staged_candidate(r"C:\Games\Quake2Complete\glide3x.dll", 0x1E7000))
        self.assertIsNone(new.staged_candidate(r"C:\Games\DeusEx\System\glide2x.dll", 0x1E7000))
        os.environ.pop("V56K_CLEANROOM_GLIDE")
        self.assertIsNone(new.staged_candidate(UT, 0x1E7000))

    def run_fetch(self, mod, path, size, box):
        text = prof_text(path, size)
        with tempfile.TemporaryDirectory() as tmp:
            return asyncio.run(mod.fetch_modules(box, text, None, Path(tmp)))

    def test_fetch_names_the_removed_staged_copy(self):
        out = self.run_fetch(new, UT, 0x1E7000, Box(gone=[UT]))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["md5"], new.md5(self.cand.read_bytes()))
        self.assertEqual(out[0]["local"], self.cand)
        self.assertIn("V56K_CLEANROOM_GLIDE", out[0]["note"])
        # review 2026-12-22, finding 5: the md5 is the local file's - the line must not pass it off
        # as one measured on the box (run_ue1prof3.sh words its module check from this note)
        self.assertIn("named from V56K_CLEANROOM_GLIDE", out[0]["note"])
        self.assertIn("by path and SizeOfImage 0x1e7000", out[0]["note"])
        self.assertIn("the md5 is that LOCAL file's, not read on the box", out[0]["note"])

    def test_the_old_file_left_it_unnamed(self):
        if old is None:
            self.skipTest("ue1prof2/ue1prof.py not here")
        out = self.run_fetch(old, UT, 0x1E7000, Box(gone=[UT]))
        self.assertNotIn("md5", out[0])
        self.assertEqual(out[0]["note"], "could not be fetched")

    def test_a_wrong_size_stays_unnamed(self):
        out = self.run_fetch(new, UT, 0x1E3000, Box(gone=[UT]))
        self.assertNotIn("md5", out[0])
        self.assertEqual(out[0]["note"], "could not be fetched")

    def test_a_copy_still_on_the_box_is_hashed_from_the_box(self):
        out = self.run_fetch(new, UT, 0x1E7000, Box(have=b"the box's own bytes"))
        self.assertEqual(out[0]["md5"], new.md5(b"the box's own bytes"))
        self.assertNotIn("note", out[0])


if __name__ == "__main__":
    unittest.main(verbosity=1)
