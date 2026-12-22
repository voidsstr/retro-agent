#!/usr/bin/env python3
"""tlsanswer.py (ue1prof3, clean-room lane, 2026-12-22): which profiles answer "is kernel32!TlsGetValue
in the frame on 094i", and which only look as if they did. Fixtures: ue1prof2's real UT profile
(094g: TlsGetValue 2.8 %, kernel32 exports read) and edits of it. Runs offline, no box."""
import sys
sys.dont_write_bytecode = True                       # no __pycache__ beside the step's files
import importlib.util
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REL = "voodoo-cleanroom/vcr-kmd/evidence/perf_1221"


def _step(name):
    """beside this file, or (copied to tests/python) the repo's step folder"""
    if HERE.name == name and (HERE / "tlsanswer.py").is_file():
        return HERE
    for d in HERE.parents:
        for c in (d / name, d / REL / name):
            if (c / "tlsanswer.py").is_file():
                return c
    raise FileNotFoundError(name)


STEP = _step("ue1prof3")
PROF2 = STEP.parent / "ue1prof2"
_spec = importlib.util.spec_from_file_location("tlsanswer", STEP / "tlsanswer.py")
ta = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ta)

K32_READ = r"7c800000 000f6000 c24b983d211c34da8fcc1ac38477971d system --exports    C:\WINDOWS\system32\kernel32.dll"
K32_GONE = r"7c800000 000f6000 -                                system -            C:\WINDOWS\system32\kernel32.dll  could not be fetched"


class Answer(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.tmp = Path(self.d.name)
        self.flat = (PROF2 / "prof_ut.flat.txt").read_text()
        self.mods = (PROF2 / "modules_ut.txt").read_text()

    def tearDown(self):
        self.d.cleanup()

    def run_on(self, flat, mods):
        f, m = self.tmp / "prof_ut.flat.txt", self.tmp / "modules_ut.txt"
        if flat is not None:
            f.write_text(flat)
        if mods is not None:
            m.write_text(mods)
        lines, rc = ta.answer("ut", f, m)
        return "\n".join(lines), rc

    def without_tls(self, flat, named="kernel32.dll!?"):
        return "\n".join(l.replace("kernel32.dll!~TlsGetValue", named) for l in flat.splitlines()) + "\n"

    def test_ue1prof2_ut_names_the_row(self):
        out, rc = self.run_on(self.flat, self.mods)
        self.assertEqual(rc, 0, out)
        self.assertIn("kernel32!TlsGetValue: 2.8 % (779 samples", out)
        self.assertIn("STILL IN THE FRAME", out)
        self.assertIn("glide3x.dll module:   15.0 %     4192", out)
        self.assertIn("kernel32.dll module:   2.8 %      789", out)

    def test_every_ue1prof2_title_names_the_row(self):
        for t, pct in (("ut", "2.8"), ("ug", "2.2"), ("dx", "2.8")):
            lines, rc = ta.answer(t, PROF2 / f"prof_{t}.flat.txt", PROF2 / f"modules_{t}.txt")
            self.assertEqual(rc, 0, lines)
            self.assertIn(f"kernel32!TlsGetValue: {pct} %", "\n".join(lines))

    def test_unread_exports_are_not_an_answer(self):
        """the simulated run's case: kernel32 not fetched, every kernel32 sample 'kernel32.dll!?'"""
        k32 = [l for l in self.mods.splitlines() if "kernel32.dll" in l.lower()]
        self.assertEqual(k32, [K32_READ])                 # the fixture is what this test edits
        out, rc = self.run_on(self.without_tls(self.flat), self.mods.replace(K32_READ, K32_GONE))
        self.assertEqual(rc, 1, out)
        self.assertIn("NOT an answer", out)
        self.assertNotIn("NOT IN THE FRAME", out)
        self.assertIn("could not be fetched", out)

    def test_no_kernel32_line_is_not_an_answer(self):
        mods = "\n".join(l for l in self.mods.splitlines() if "kernel32.dll" not in l.lower()) + "\n"
        out, rc = self.run_on(self.without_tls(self.flat), mods)
        self.assertEqual(rc, 1, out)
        self.assertIn("has no kernel32.dll line", out)

    def test_missing_modules_file_is_not_an_answer(self):
        out, rc = self.run_on(self.without_tls(self.flat), None)
        self.assertEqual(rc, 1, out)

    def test_gone_with_exports_read_is_bounded(self):
        out, rc = self.run_on(self.without_tls(self.flat, "kernel32.dll!~GetTickCount"), self.mods)
        self.assertEqual(rc, 0, out)
        self.assertIn("NOT IN THE FRAME - absent from the top 60 functions", out)
        self.assertIn("md5 c24b983d", out)
        self.assertIn("kernel32.dll as a whole has 2.8 %", out)
        last = [l for l in self.flat.split("top 60 functions:")[1].splitlines() if l.strip()][-1]
        self.assertIn(f"the last listed has {float(last.split()[0]):.1f} %", out)

    def test_no_kernel32_sample_at_all(self):
        flat = "\n".join(l for l in self.flat.splitlines() if "kernel32.dll" not in l) + "\n"
        mods = "\n".join(l for l in self.mods.splitlines() if "kernel32.dll" not in l.lower()) + "\n"
        out, rc = self.run_on(flat, mods)
        self.assertEqual(rc, 0, out)
        self.assertIn("kernel32.dll has no sample at all", out)

    def test_no_flat_file(self):
        out, rc = self.run_on(None, self.mods)
        self.assertEqual(rc, 1, out)
        self.assertIn("no prof_ut.flat.txt", out)

    def test_flat_without_module_table(self):
        out, rc = self.run_on("samples 0\n\ntop 60 functions:\n", self.mods)
        self.assertEqual(rc, 1, out)

    def test_another_modules_tls_is_not_kernel32s(self):
        self.assertFalse(ta.is_tls("glide3x.dll!TlsGetValue"))
        self.assertTrue(ta.is_tls("kernel32.dll!~TlsGetValue"))
        self.assertTrue(ta.is_tls("KERNEL32.DLL!TlsGetValue"))
        self.assertFalse(ta.is_tls("kernel32.dll!~TlsGetValueEx"))

    def test_rows_after_the_function_table_are_not_functions(self):
        flat = self.without_tls(self.flat) + "\ncallers:\n    9.9 %     999  kernel32.dll!~TlsGetValue\n"
        out, rc = self.run_on(flat, self.mods)
        self.assertNotIn("STILL IN THE FRAME", out)

    def test_cli(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ta.main(["ut", str(PROF2 / "prof_ut.flat.txt"), str(PROF2 / "modules_ut.txt")])
        self.assertEqual(rc, 0)
        self.assertIn("TlsGetValue", buf.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ta.main(["ut"]), 2)


if __name__ == "__main__":
    unittest.main()
