#!/usr/bin/env python3
r"""Tests for ue1step.py (perf_1221/ue1gate, 2026-12-22) against a fake agent - no box, no network.

What they pin: `clear` proves every deletion by listing and, with --fetched, never deletes a log
the host does not hold; `fetch` keeps an earlier copy and says MISSING otherwise; `unstage` deletes
only this step's candidate; `g2on3sys` refuses a glide2x.dll that would shadow g2on3; `picture`
photographs only a NEW game process that is still alive; `bat` shows the set lines a cell's --env
becomes (offline, through the round's and the bench's own code); `close` ends only the UE1 games,
WM_CLOSE first and force after, and fails when one is still there (review 2026-12-22, finding 3:
the steps' cleanup runs it before the unstage a running game's held DLL would refuse).
"""
import asyncio
import contextlib
import hashlib
import importlib
import io
import json
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
REL = Path("voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1gate")


def _find_step():
    """beside this file, or (copied to tests/python) the repo's ue1gate folder"""
    here = Path(__file__).resolve().parent
    if (here / "ue1step.py").is_file():
        return here
    for up in here.parents:
        if (up / REL / "ue1step.py").is_file():
            return up / REL
    raise RuntimeError("ue1step.py not found")


HERE = _find_step()
sys.path.insert(0, str(HERE))
us = importlib.import_module("ue1step")

VCR = "C:\\vcr"
UTS = r"C:\Games\UnrealTournament436\System"
CAND = b"MZ candidate 094i bytes"


def bmp(w=4, h=2):
    """a tiny 24-bit BMP, as vcrctl fbshot writes"""
    row = (b"\x10\x80\xf0" * w).ljust((w * 3 + 3) & ~3, b"\0")
    pix = row * h
    head = struct.pack("<2sIHHI", b"BM", 54 + len(pix), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(pix), 2835, 2835, 0, 0)
    return head + info + pix


class FakeBox:
    def __init__(self, files=(), undeletable=(), procs=None, fbshot=None, running=None, closes=None,
                 immortal=(), appear=None):
        self.files = {p.lower(): (p, b) for p, b in dict(files).items()}
        self.undeletable = {u.lower() for u in undeletable}
        self.procs = list(procs or [[]])
        self.fbshot = fbshot
        self.cmds = []
        # a live process table instead of scripted PROCLIST answers: taskkill changes it
        self.running = None if running is None else [dict(p) for p in running]
        self.closes = None if closes is None else {c.lower() for c in closes}   # exit on WM_CLOSE (None: all)
        self.immortal = {i.lower() for i in immortal}                           # not even taskkill /f ends them
        self.appear = dict(appear or {})                                        # {PROCLIST call no.: [procs]}
        self.n_proclist = 0

    async def cmd(self, command, timeout=60.0):
        self.cmds.append(command)
        verb, _, arg = command.partition(" ")
        if verb == "MKDIR":
            return 0, "OK"
        if verb == "DIRLIST":
            folder = arg.rstrip("\\").lower()
            if not any(k.rsplit("\\", 1)[0] == folder for k in self.files) and folder not in (
                    VCR.lower(), UTS.lower(), r"c:\games\unrealgold\system", r"c:\games\deusex\system"):
                return 1, "path not found"
            return 0, json.dumps([{"name": p.rsplit("\\", 1)[1], "size": len(b), "is_dir": False}
                                  for k, (p, b) in self.files.items() if k.rsplit("\\", 1)[0] == folder])
        if verb == "DELETE":
            k = arg.lower()
            if k in self.undeletable:
                return 1, "Access is denied."
            if self.files.pop(k, None) is None:
                return 1, "not found"
            return 0, "OK"
        if verb == "PROCLIST":
            self.n_proclist += 1
            if self.running is not None:
                self.running += self.appear.pop(self.n_proclist, [])
                return 0, json.dumps(self.running)
            ans = self.procs.pop(0) if len(self.procs) > 1 else self.procs[0]
            return 0, json.dumps(ans)
        if verb == "EXEC" and "vcrctl.exe fbshot" in arg and self.fbshot is not None:
            path = arg.split()[2]
            self.files[path.lower()] = (path, bmp())
            return 0, "vcrctl fbshot\r\n" + json.dumps(self.fbshot) + "\r\n"
        return 1, "unknown command"

    async def text(self, command, timeout=60.0):
        st, out = await self.cmd(command, timeout)
        if st != 0:
            raise RuntimeError(out)
        return out

    async def download(self, remote):
        v = self.files.get(remote.lower())
        return None if v is None else v[1]

    async def exec_(self, cmdline, timeout=90.0):
        """taskkill and tasklist as v56k_bench.graceful_kill sends them"""
        self.cmds.append("EXEC " + cmdline)
        m = re.fullmatch(r'cmd /c taskkill (/f )?/im "([^"]+)" 2>nul', cmdline)
        if m:
            img = m.group(2).lower()
            if img not in self.immortal and (m.group(1) or self.closes is None or img in self.closes):
                self.running = [p for p in self.running if p["name"].lower() != img]
            return ""
        m = re.fullmatch(r'cmd /c tasklist /fi "imagename eq ([^"]+)" /nh', cmdline)
        if m:
            rows = [p for p in self.running if p["name"].lower() == m.group(1).lower()]
            return ("".join(f"{p['name']}   {p['pid']} Console  0  9,000 K\r\n" for p in rows)
                    or "INFO: No tasks are running which match the specified criteria.\r\n")
        return "unknown"


async def _nosleep(*_a, **_k):
    return None


class Base(unittest.TestCase):
    def run_with(self, fake, coro_fn, *args):
        old_box, old_sleep = us.box, us.asyncio.sleep
        us.box = lambda: fake
        us.asyncio.sleep = _nosleep
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                rc = asyncio.run(coro_fn(*args))
        finally:
            us.box, us.asyncio.sleep = old_box, old_sleep
        return rc, out.getvalue()


class Clear(Base):
    def test_clear_removes_only_the_prefix_and_proves_it(self):
        fake = FakeBox({VCR + r"\g2on3_ue1gate_ut_a1.log": b"x", VCR + r"\g2on3_ue1gate_ut_b1.log": b"yy",
                        VCR + r"\vcrctl.exe": b"MZ", VCR + r"\g2on3_other_ut_a1.log": b"z"})
        rc, out = self.run_with(fake, us.do_clear, "g2on3_ue1gate_")
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(p for p, _ in fake.files.values()),
                         [VCR + r"\g2on3_other_ut_a1.log", VCR + r"\vcrctl.exe"])
        self.assertIn("2 deleted and listed gone", out)

    def test_a_file_that_will_not_go_is_a_failure(self):
        f = VCR + r"\g2on3_ue1gate_ut_a1.log"
        rc, out = self.run_with(FakeBox({f: b"x"}, undeletable=[f]), us.do_clear, "g2on3_ue1gate_")
        self.assertEqual(rc, 1)
        self.assertIn("STILL THERE", out)

    def test_fetched_keeps_what_the_host_does_not_hold(self):
        fake = FakeBox({VCR + r"\g2on3_ue1gate_ut_a1.log": b"abc", VCR + r"\g2on3_ue1gate_ut_b1.log": b"abcd",
                        VCR + r"\g2on3_ue1gate_ut_b2.log": b"grew since the fetch"})
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ut_a1.log").write_bytes(b"abc")
            (Path(d) / "ut_b2.log").write_bytes(b"short")
            rc, out = self.run_with(fake, us.do_clear, "g2on3_ue1gate_", d)
        self.assertEqual(rc, 1)
        left = sorted(p.rsplit("\\", 1)[1] for p, _ in fake.files.values())
        self.assertEqual(left, ["g2on3_ue1gate_ut_b1.log", "g2on3_ue1gate_ut_b2.log"])
        self.assertIn("NOT fetched", out)


class Fetch(Base):
    def cells(self, d, names):
        p = Path(d) / "cells.json"
        p.write_text(json.dumps([[n, "ut99:glide", "1024x768", 16,
                                  ["--env", "FX_G2ON3_GLIDE3=", "--env", f"FX_G2ON3_LOG=C:\\vcr\\g2on3_t_{n}.log"]]
                                 for n in names]))
        return str(p)

    def test_fetch_writes_each_log_and_says_missing(self):
        fake = FakeBox({VCR + r"\g2on3_t_ut_a1.log": b"g2on3 0.1 over x\n"})
        with tempfile.TemporaryDirectory() as d:
            c = self.cells(d, ["ut_a1", "ut_a2"])
            rc, out = self.run_with(fake, us.do_fetch, "g2on3_t_", Path(d) / "logs", [c])
            self.assertEqual(rc, 1)
            self.assertEqual((Path(d) / "logs" / "ut_a1.log").read_bytes(), b"g2on3 0.1 over x\n")
            self.assertFalse((Path(d) / "logs" / "ut_a2.log").exists())
            self.assertIn("!!! ut_a2: NO g2on3 LOG", out)
            (Path(d) / "logs" / "ut_a2.log").write_text("fetched earlier\n")
            rc, out = self.run_with(FakeBox(), us.do_fetch, "g2on3_t_", Path(d) / "logs", [c])
            self.assertEqual(rc, 0, out)
            self.assertEqual((Path(d) / "logs" / "ut_a1.log").read_bytes(), b"g2on3 0.1 over x\n")
        self.assertIn("copy fetched earlier is kept", out)

    def test_fetch_refuses_cells_that_log_elsewhere(self):
        with tempfile.TemporaryDirectory() as d:
            c = self.cells(d, ["ut_a1"])
            rc, out = self.run_with(FakeBox(), us.do_fetch, "g2on3_other_", Path(d) / "logs", [c])
        self.assertEqual(rc, 2)


class Unstage(Base):
    def test_deletes_only_the_candidate(self):
        want = hashlib.md5(CAND).hexdigest()[:8]
        fake = FakeBox({UTS + r"\glide3x.dll": CAND, r"C:\Games\DeusEx\System\glide3x.dll": b"MZ foreign"})
        rc, out = self.run_with(fake, us.do_unstage, want)
        self.assertEqual(rc, 1)
        self.assertNotIn((UTS + r"\glide3x.dll").lower(), fake.files)
        self.assertIn(r"c:\games\deusex\system\glide3x.dll", fake.files)
        self.assertIn("LEFT", out)
        rc, out = self.run_with(FakeBox(), us.do_unstage, want)
        self.assertEqual(rc, 0, out)


class G2on3Sys(Base):
    G2 = b"MZ g2on3"

    def test_g2on3_and_an_nglide_wrapper_pass(self):
        want = hashlib.md5(self.G2).hexdigest()[:8]
        fake = FakeBox({us.SYS_G2: self.G2, UTS + r"\glide2x.dll": b"n" * us.NGLIDE_BYTES})
        rc, out = self.run_with(fake, us.do_g2on3sys, want)
        self.assertEqual(rc, 0, out)

    def test_another_glide2x_or_a_wrong_system32_one_fails(self):
        want = hashlib.md5(self.G2).hexdigest()[:8]
        rc, out = self.run_with(FakeBox({us.SYS_G2: self.G2, UTS + r"\glide2x.dll": b"MZ 3dfx"}),
                                us.do_g2on3sys, want)
        self.assertEqual(rc, 1)
        self.assertIn("shadows", out)
        rc, out = self.run_with(FakeBox({us.SYS_G2: b"MZ amigamerlin"}), us.do_g2on3sys, want)
        self.assertEqual(rc, 1)


class Picture(Base):
    UT = {"name": "UnrealTournament.exe", "pid": 42}
    SHOT = {"ok": True, "w": 1024, "h": 768, "flips": 29, "tc_clut_applied": True,
            "tc_clut_kind": "ramp", "mean_luma": 30.1, "layer": "overlay"}

    def test_waits_for_a_new_process_then_takes_and_fetches_it(self):
        old = {"name": "UnrealTournament.exe", "pid": 7}
        fake = FakeBox({VCR + r"\vcrctl.exe": b"MZ"}, procs=[[old], [old], [old, self.UT], [old, self.UT]],
                       fbshot=self.SHOT)
        with tempfile.TemporaryDirectory() as d:
            ready = Path(d) / "ready"
            rc, out = self.run_with(fake, us.do_picture, "ut", 50, d, 60, "ue1gate_pic_", str(ready))
            self.assertEqual(rc, 0, out)
            self.assertIn("[7]", ready.read_text())        # the game already running before the round
            self.assertTrue((Path(d) / "pic_ut.png").is_file())
            self.assertEqual(json.loads((Path(d) / "pic_ut.json").read_text())["tc_clut_kind"], "ramp")
            self.assertFalse((Path(d) / "pic_ut.bmp").exists())
        self.assertNotIn(VCR.lower() + r"\ue1gate_pic_ut.bmp", fake.files)
        self.assertIn("pid 42", out)

    def test_no_picture_when_the_game_has_ended(self):
        fake = FakeBox({VCR + r"\vcrctl.exe": b"MZ"}, procs=[[], [self.UT], []], fbshot=self.SHOT)
        with tempfile.TemporaryDirectory() as d:
            rc, out = self.run_with(fake, us.do_picture, "ut", 50, d, 60, "ue1gate_pic_")
        self.assertEqual(rc, 1)
        self.assertFalse(any("fbshot" in c for c in fake.cmds))

    def test_unverified_colours_fail(self):
        shot = dict(self.SHOT, tc_clut_applied=False)
        fake = FakeBox({VCR + r"\vcrctl.exe": b"MZ"}, procs=[[], [self.UT]], fbshot=shot)
        with tempfile.TemporaryDirectory() as d:
            rc, out = self.run_with(fake, us.do_picture, "ut", 50, d, 60, "ue1gate_pic_")
        self.assertEqual(rc, 1)
        self.assertIn("UNVERIFIED", out)


class Close(Base):
    UT = {"name": "UnrealTournament.exe", "pid": 42}
    DX = {"name": "DeusEx.exe", "pid": 43}
    OTHER = [{"name": "vcrsamp.exe", "pid": 50}, {"name": "explorer.exe", "pid": 9}]

    def close(self, fake, wait_s=10):
        try:
            import v56k_bench  # noqa: F401 - close goes through its graceful_kill
        except ImportError as e:
            self.skipTest(f"the bench does not import here: {e}")
        return self.run_with(fake, us.do_close, wait_s)

    def test_nothing_running_only_lists(self):
        fake = FakeBox(running=self.OTHER)
        rc, out = self.close(fake)
        self.assertEqual(rc, 0, out)
        self.assertIn("no UE1 game runs", out)
        self.assertFalse(any("taskkill" in c for c in fake.cmds))

    def test_a_game_that_takes_wm_close_is_closed_and_nothing_else_is_touched(self):
        fake = FakeBox(running=[self.UT] + self.OTHER)
        rc, out = self.close(fake)
        self.assertEqual(rc, 0, out)
        self.assertIn("UnrealTournament.exe: closed by WM_CLOSE", out)
        self.assertEqual(fake.running, self.OTHER)
        self.assertFalse(any("taskkill /f" in c for c in fake.cmds))
        self.assertTrue(all('/im "UnrealTournament.exe"' in c for c in fake.cmds if "taskkill" in c))

    def test_one_that_ignores_wm_close_is_forced(self):
        fake = FakeBox(running=[self.DX] + self.OTHER, closes=[])
        rc, out = self.close(fake, wait_s=0)
        self.assertEqual(rc, 0, out)
        self.assertIn("DeusEx.exe: still there 0 s after WM_CLOSE - taskkill /f sent", out)
        self.assertIn('EXEC cmd /c taskkill /f /im "DeusEx.exe" 2>nul', fake.cmds)
        self.assertEqual(fake.running, self.OTHER)

    def test_a_game_a_dying_bench_still_launched_is_closed_on_the_next_pass(self):
        fake = FakeBox(running=[self.UT], appear={2: [{"name": "Unreal.exe", "pid": 77}]})
        rc, out = self.close(fake)
        self.assertEqual(rc, 0, out)
        self.assertIn("Unreal.exe: closed by WM_CLOSE", out)
        self.assertIn("(2 pass(es))", out)
        self.assertEqual(fake.running, [])

    def test_one_that_will_not_go_is_a_failure(self):
        fake = FakeBox(running=[self.UT, self.DX], immortal=["DeusEx.exe"])
        rc, out = self.close(fake, wait_s=0)
        self.assertEqual(rc, 1, out)
        self.assertIn("!!! STILL RUNNING after 3 pass(es): ['DeusEx.exe']", out)
        self.assertEqual(fake.running, [self.DX])


class Bat(unittest.TestCase):
    def bat(self, name):
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                rc = us.do_bat(str(HERE / "cells_ue1gate.json"), name, 5)
        except ImportError as e:
            self.skipTest(f"the bench does not import here: {e}")
        self.assertEqual(rc, 0, out.getvalue())
        return out.getvalue().replace("\r", "").splitlines()

    def test_a_b_cell_sets_the_staged_glide_and_its_log(self):
        lines = self.bat("ut_b1")
        self.assertIn(r"set FX_G2ON3_GLIDE3=C:\Games\UnrealTournament436\System\glide3x.dll", lines)
        self.assertIn(r"set FX_G2ON3_LOG=C:\vcr\g2on3_ue1gate_ut_b1.log", lines)
        self.assertLess(lines.index(r"set FX_G2ON3_LOG=C:\vcr\g2on3_ue1gate_ut_b1.log"),
                        next(i for i, s in enumerate(lines) if s.startswith("UnrealTournament.exe")))

    def test_an_a_cell_unsets_the_glide(self):
        lines = self.bat("dx_a1")
        self.assertIn("set FX_G2ON3_GLIDE3=", lines)
        self.assertIn(r"set FX_G2ON3_LOG=C:\vcr\g2on3_ue1gate_dx_a1.log", lines)


if __name__ == "__main__":
    unittest.main(verbosity=1)
