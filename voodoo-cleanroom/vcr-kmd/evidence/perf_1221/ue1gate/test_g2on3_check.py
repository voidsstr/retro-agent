#!/usr/bin/env python3
r"""Tests for g2on3_check.py (perf_1221/ue1gate, 2026-12-22) - no box, no network.

The fault this step exists for: v56k_bench's "+ours" UE1 lane staged the candidate Glide as
<root>\System\glide3x.dll, but g2on3 (system32's glide2x.dll) loads its Glide 3 by full path -
FX_G2ON3_GLIDE3, beside itself, the system directory - so every "+ours" UE1 cell ran system32's
0.94g while its row said 094i. The checker must therefore FAIL a B cell whose g2on3 log says
"over C:\WINDOWS\system32\glide3x.dll" (what all of those cells would have logged), pass it only
over the staged path, and keep a FAILED cell out of every mean. Both the fixed and the old,
faulty outcome are asserted. A run that v56k_aa_round itself counts FAILED (timed out - though the
round still parses an fps from the partial output - a non-zero exit, a wedged board, no fps) is kept
out of every mean too and makes the report INCOMPLETE (review 2026-12-22, finding 2).

Runs as `python3 test_g2on3_check.py` beside the checker, or under pytest from tests/python/ (it
finds the checker by walking up to the repo).
"""
import contextlib
import importlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REL = Path("voodoo-cleanroom/vcr-kmd/evidence/perf_1221/ue1gate")


def _find_step():
    if (HERE / "g2on3_check.py").is_file():
        return HERE
    for up in HERE.parents:
        if (up / REL / "g2on3_check.py").is_file():
            return up / REL
    raise RuntimeError("g2on3_check.py not found")


STEP = _find_step()
REPO = STEP.parents[4]
sys.path.insert(0, str(STEP))
ck = importlib.import_module("g2on3_check")

SYS = r"C:\WINDOWS\system32\glide3x.dll"
UT = r"C:\Games\UnrealTournament436\System\glide3x.dll"


def cellraw(name, arm, base="ut99", glide=None, log=True, prefix="g2on3_t_"):
    lane = f"{base}:glide+ours" if arm == "B" else f"{base}:glide"
    extra = []
    if glide is not None:
        extra += ["--env", f"FX_G2ON3_GLIDE3={glide}"]
    elif arm == "B":
        extra += ["--env", f"FX_G2ON3_GLIDE3={ck.staged_path(base)}"]
    else:
        extra += ["--env", "FX_G2ON3_GLIDE3="]
    if log:
        extra += ["--env", f"FX_G2ON3_LOG=C:\\vcr\\{prefix}{name}.log"]
    return [name, lane, "1024x768", 16, extra]


def cell(*a, **k):
    return ck.Cell(cellraw(*a, **k), "test")


def g2log(path, refused=(), extra=()):
    lines = [f"g2on3 0.1 over {path}",
             "grSstWinOpen(hwnd 000d00d6, res 8, ref 7, cf 1, org 0, 2+1) -> ctx 6e4b3574"]
    lines += [f"REFUSED {w} (refusal #{i + 1})" for i, w in enumerate(refused)]
    lines += list(extra)
    lines.append("grSstWinClose ctx 6e4b3574")
    return "\n".join(lines) + "\n"


class Judge(unittest.TestCase):
    def test_a_over_system32_is_ok(self):
        v = ck.judge(cell("ut_a1", "A"), g2log(SYS))
        self.assertTrue(v["ok"], v["why"])

    def test_b_over_the_staged_file_is_ok(self):
        v = ck.judge(cell("ut_b1", "B"), g2log(UT))
        self.assertTrue(v["ok"], v["why"])
        self.assertEqual(v["versions"], ["0.1"])

    def test_the_old_fault_b_over_system32_FAILS(self):
        # every "+ours" UE1 cell before this step: the lane said 094i, g2on3 loaded system32
        v = ck.judge(cell("ut_b1", "B"), g2log(SYS))
        self.assertFalse(v["ok"])
        self.assertIn("system32", v["why"])

    def test_a_over_the_staged_file_FAILS(self):
        v = ck.judge(cell("ut_a1", "A"), g2log(UT))
        self.assertFalse(v["ok"])

    def test_no_log_FAILS(self):
        v = ck.judge(cell("ut_a1", "A"), None)
        self.assertFalse(v["ok"])
        self.assertIn("NO g2on3 LOG", v["why"])

    def test_empty_log_and_no_over_line_FAIL(self):
        self.assertFalse(ck.judge(cell("ut_a1", "A"), "")["ok"])
        v = ck.judge(cell("ut_a1", "A"), "grSstWinClose ctx 6e4b3574\n")
        self.assertFalse(v["ok"])
        self.assertIn("never loaded", v["why"])

    def test_not_found_FAILS(self):
        t = "glide3x.dll NOT FOUND (beside glide2x.dll, system dir, FX_G2ON3_GLIDE3) - every call fails\n"
        v = ck.judge(cell("ut_b1", "B"), t)
        self.assertFalse(v["ok"])
        self.assertIn("could not load", v["why"])

    def test_missing_entry_points_FAIL(self):
        t = ("glide3x lacks grDrawVertexArray@12\n"
             + UT + ": 1 Glide 3 entry point(s) missing - refusing to run on it\n")
        self.assertFalse(ck.judge(cell("ut_b1", "B"), t)["ok"])

    def test_a_load_failure_beside_a_good_load_still_FAILS(self):
        t = g2log(UT) + "glide3x.dll NOT FOUND (beside glide2x.dll, system dir, FX_G2ON3_GLIDE3) - every call fails\n"
        self.assertFalse(ck.judge(cell("ut_b1", "B"), t)["ok"])

    def test_two_loads_must_both_be_right(self):
        self.assertTrue(ck.judge(cell("ut_b1", "B"), g2log(UT) + g2log(UT))["ok"])
        self.assertFalse(ck.judge(cell("ut_b1", "B"), g2log(UT) + g2log(SYS))["ok"])

    def test_case_and_slashes_do_not_matter(self):
        self.assertTrue(ck.judge(cell("ut_a1", "A"), g2log(r"c:/windows/SYSTEM32/GLIDE3X.DLL"))["ok"])
        self.assertTrue(ck.judge(cell("ut_b1", "B"), g2log(UT.upper()))["ok"])

    def test_refused_and_per_call_lines_are_read(self):
        info = ck.read_log(g2log(UT, refused=["grFoo", "grBar"],
                                 extra=["grTexSource: LOD/aspect out of range (8 0 3)",
                                        "guColorCombineFunction(2): ITRGB_DELTA0 drawn as iterated RGB"]))
        self.assertEqual(info["refused"], ["grFoo", "grBar"])
        self.assertEqual(info["per_call"], 2)
        self.assertEqual(info["opens"], 1)

    def test_a_real_g2on3_log_from_the_box(self):
        # perf_1219/library_b3/h5_ugold/g2on3.log: Unreal Gold on .124, system32's g2on3 and Glide
        p = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/library_b3/h5_ugold/g2on3.log"
        if not p.is_file():
            self.skipTest(f"{p} not here")
        text = p.read_text(errors="replace")
        self.assertTrue(ck.judge(cell("ug_a1", "A", base="unrealgold"), text)["ok"])
        self.assertFalse(ck.judge(cell("ug_b1", "B", base="unrealgold"), text)["ok"])


class Cells(unittest.TestCase):
    def test_good_cells_have_no_problem(self):
        cells = [cell("ut_warm", "A"), cell("ut_a1", "A"), cell("ut_b1", "B")]
        self.assertEqual(ck.cells_problems(cells), [])

    def test_an_a_cell_must_blank_the_glide(self):
        raw = cellraw("ut_a1", "A")
        raw[4] = raw[4][2:]                              # no --env FX_G2ON3_GLIDE3= at all
        probs = ck.cells_problems([ck.Cell(raw)])
        self.assertEqual(len(probs), 1)
        self.assertIn("must blank FX_G2ON3_GLIDE3", probs[0])
        probs = ck.cells_problems([cell("ut_a1", "A", glide=SYS)])
        self.assertEqual(len(probs), 1)
        self.assertIn("A is the system32 Glide", probs[0])

    def test_a_b_cell_must_name_its_own_titles_staged_file(self):
        self.assertTrue(ck.cells_problems([cell("ut_b1", "B", glide=SYS)]))
        self.assertTrue(ck.cells_problems([cell("ut_b1", "B", glide=r"C:\Games\DeusEx\System\glide3x.dll")]))

    def test_every_cell_needs_its_own_log(self):
        self.assertTrue(ck.cells_problems([cell("ut_a1", "A", log=False)]))
        a = cellraw("ut_a1", "A")
        b = cellraw("ut_a2", "A")
        b[4][-1] = a[4][-1]                              # two cells, one log file
        self.assertTrue(ck.cells_problems([ck.Cell(a), ck.Cell(b)]))
        self.assertTrue(ck.cells_problems([cell("ut_a1", "A", prefix="g2on3_x_"), cell("ut_a2", "A")]))

    def test_a_log_outside_c_vcr_or_misnamed(self):
        raw = cellraw("ut_a1", "A")
        raw[4][-1] = r"FX_G2ON3_LOG=C:\temp\g2on3_t_ut_a1.log"
        self.assertTrue(ck.cells_problems([ck.Cell(raw)]))
        raw[4][-1] = r"FX_G2ON3_LOG=C:\vcr\g2on3_t_ut_a9.log"
        self.assertTrue(ck.cells_problems([ck.Cell(raw)]))

    def test_not_a_ue1_title(self):
        self.assertTrue(ck.cells_problems([cell("q3_a1", "A", base="quake3")]))

    def test_kinds_and_arms(self):
        self.assertEqual(cell("ut_warm", "A").kind, "warm-up")
        self.assertEqual(cell("ut_pic_warm", "B").kind, "picture")
        self.assertEqual(cell("ut_a1", "A").kind, "timed")
        self.assertEqual(cell("ut_b1", "B").arm, "B")

    def test_the_steps_own_cells_files(self):
        for files in (["cells_ue1gate.json", "cells_pic_ut.json", "cells_pic_ug.json", "cells_pic_dx.json"],):
            paths = [STEP / f for f in files]
            if not all(p.is_file() for p in paths):
                self.skipTest("the step's cells files are not here")
            cells = ck.load_cells(paths)
            self.assertEqual(ck.cells_problems(cells), [])
            for t in ("ut99", "unrealgold", "deusex"):
                timed = [c for c in cells if c.base == t and c.kind == "timed"]
                self.assertEqual(sum(c.arm == "A" for c in timed), sum(c.arm == "B" for c in timed))
                self.assertGreaterEqual(len(timed), 6)
                self.assertEqual([c for c in cells if c.base == t][0].kind, "warm-up")
        prof3 = STEP.parent / "ue1prof3"
        paths = [prof3 / f"cells_{t}.json" for t in ("ut", "ug", "dx")]
        if all(p.is_file() for p in paths):
            cells = ck.load_cells(paths)
            self.assertEqual(ck.cells_problems(cells), [])
            self.assertTrue(all(c.arm == "B" for c in cells))

    def test_cell_env_matches_the_rounds_own_parse(self):
        sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
        try:
            import v56k_aa_round as ar
        except Exception as e:                       # noqa: BLE001
            self.skipTest(f"v56k_aa_round does not import here: {e}")
        for raw in (cellraw("ut_a1", "A"), cellraw("ut_b1", "B"),
                    ["x", "ut99:glide", "1024x768", 16, ["--env=FX_G2ON3_GLIDE3=", "--cvar", "a=b"]]):
            self.assertEqual(ck.cell_env(raw[4]), ar.cell_env(raw[4]))

    def test_ue1_roots_are_the_benchs(self):
        sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
        try:
            import v56k_bench as vb
        except Exception as e:                       # noqa: BLE001
            self.skipTest(f"v56k_bench does not import here: {e}")
        for base, root in ck.UE1_ROOTS.items():
            t = vb.TITLES[base]("glide+ours")
            self.assertEqual(t.root, root)
            self.assertTrue(t.local_glide)
            self.assertEqual(t.local_glide_dir + r"\glide3x.dll", ck.staged_path(base))


def rows_for(cells, fps):
    return [(c.name, fps.get(c.name), 0) for c in cells]


class Report(unittest.TestCase):
    def setUp(self):
        self.cells = [cell(n, n.split("_")[1][0].upper() if n != "ut_warm" else "A")
                      for n in ("ut_warm", "ut_a1", "ut_b1", "ut_b2", "ut_a2", "ut_a3", "ut_b3")]
        self.logs = {c.name: g2log(SYS if c.arm == "A" else UT) for c in self.cells}
        self.fps = {"ut_warm": 60.0, "ut_a1": 65.0, "ut_b1": 66.0, "ut_b2": 66.4,
                    "ut_a2": 65.6, "ut_a3": 65.3, "ut_b3": 66.2}

    def test_all_verified_and_the_rule_met(self):
        text, rc = ck.report(self.cells, self.logs, rows_for(self.cells, self.fps))
        self.assertEqual(rc, 0, text)
        self.assertIn("65.30", text)                  # A mean of 65.0, 65.6, 65.3 - not the warm-up
        self.assertIn("66.20", text)                  # B mean of 66.0, 66.4, 66.2

    def test_a_failed_cell_is_kept_out_of_the_mean_and_said(self):
        self.logs["ut_b2"] = g2log(SYS)               # the old fault, in one cell
        self.fps["ut_b2"] = 99.0
        text, rc = ck.report(self.cells, self.logs, rows_for(self.cells, self.fps))
        self.assertEqual(rc, 1)
        self.assertIn("!!! 1 CELL(S) FAILED", text)
        self.assertIn("66.10", text)                  # B mean of 66.0 and 66.2 - 99.0 left out
        self.assertNotIn("ut_b2=99.0", text)

    def test_a_missing_log_or_unrun_cell_makes_it_incomplete(self):
        del self.logs["ut_a3"]
        text, rc = ck.report(self.cells, self.logs, rows_for(self.cells, self.fps))
        self.assertEqual(rc, 1)
        logs = {c.name: g2log(SYS if c.arm == "A" else UT) for c in self.cells}
        text, rc = ck.report(self.cells, logs, rows_for(self.cells[:-1], self.fps))
        self.assertEqual(rc, 1)
        self.assertIn("never ran: ut_b3", text)

    def test_no_fps_makes_it_incomplete(self):
        self.fps["ut_a2"] = None
        text, rc = ck.report(self.cells, self.logs, rows_for(self.cells, self.fps))
        self.assertEqual(rc, 1)
        self.assertIn("no fps: ut_a2", text)

    def test_b_slower_than_a_by_more_than_the_spread(self):
        self.fps.update(ut_b1=63.0, ut_b2=63.2, ut_b3=63.1)     # A 65.0-65.6: spread 0.6, floor 64.7
        text, rc = ck.report(self.cells, self.logs, rows_for(self.cells, self.fps))
        self.assertEqual(rc, 3, text)
        self.assertIn("NOT MET", text)

    def test_b_slower_within_the_spread_meets_it(self):
        self.fps.update(ut_b1=65.0, ut_b2=64.9, ut_b3=64.8)     # mean 64.9 >= 65.3 - 0.6
        text, rc = ck.report(self.cells, self.logs, rows_for(self.cells, self.fps))
        self.assertEqual(rc, 0, text)

    def test_a_refusal_only_in_b(self):
        self.logs["ut_b1"] = g2log(UT, refused=["grTexDownloadMipMapLevelPartial"])
        text, rc = ck.report(self.cells, self.logs, rows_for(self.cells, self.fps))
        self.assertEqual(rc, 3, text)
        self.assertIn("REFUSED only in B", text)

    def test_a_refusal_in_both_arms_is_not_bs(self):
        for c in self.cells:
            self.logs[c.name] = g2log(SYS if c.arm == "A" else UT, refused=["grLfbConstantDepth"])
        text, rc = ck.report(self.cells, self.logs, rows_for(self.cells, self.fps))
        self.assertEqual(rc, 0, text)
        self.assertIn("no REFUSED line only in B", text)

    def test_a_timed_out_or_failed_bench_run_is_kept_out_of_the_mean(self):
        # review 2026-12-22, finding 2: ut_b1 timed out (bench_rc None) though the round parsed 80.0
        # from its partial output, and ut_a2's bench exited 5 (an ini knob not put back)
        rows = [(n, 80.0, None) if n == "ut_b1" else (n, f, 5) if n == "ut_a2" else (n, f, rc)
                for n, f, rc in rows_for(self.cells, self.fps)]
        text, rc = ck.report(self.cells, self.logs, rows)
        self.assertEqual(rc, 1, text)
        self.assertIn("THE TABLE IS INCOMPLETE", text)
        self.assertIn("2 run(s) FAILED in v56k_bench", text)
        self.assertIn("v56k_bench run FAILED: the cell timed out", text)
        self.assertIn("v56k_bench run FAILED: v56k_bench exit 5", text)
        self.assertNotIn("ut_b1=80.0", text)
        self.assertNotIn("ut_a2=65.6", text)
        self.assertIn("66.30", text)                  # B mean of ut_b2 66.4 and ut_b3 66.2
        self.assertIn("65.15", text)                  # A mean of ut_a1 65.0 and ut_a3 65.3
        self.assertNotIn("70.87", text)               # the old outcome: 80.0 in B's mean, rc 0
        self.assertIn("the cell timed out: ut_b1 - not in the mean", text)

    def test_a_failed_warm_up_run_makes_it_incomplete_too(self):
        rows = [(n, f, None if n == "ut_warm" else rc) for n, f, rc in rows_for(self.cells, self.fps)]
        text, rc = ck.report(self.cells, self.logs, rows)
        self.assertEqual(rc, 1, text)
        self.assertIn("!!!   ut_warm: the cell timed out", text)
        self.assertIn("65.30", text)                  # the timed cells' means are untouched
        self.assertIn("66.20", text)

    def test_round_rows_reads_the_bench_output_beside_round_json(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "round.json").write_text(json.dumps({"cells": [
                {"name": "ut_a1", "fps": 65.0, "bench_rc": 4}, {"name": "ut_b1", "fps": 66.0, "bench_rc": 0},
                {"name": "ut_b2", "fps": 66.1}, {"name": "ut_a2", "fps": 61.0, "bench_rc": 0}]}))
            (d / "ut_a1.log").write_text("    !! error\nTHE BOARD IS WEDGED - Glide will not initialise at all.\n")
            (d / "ut_a2.log").write_text("-> 61.0 fps\nTHE BOARD IS WEDGED - Glide will not initialise at all.\n")
            rows = ck.round_rows([d / "round.json"])
        self.assertEqual([r[0] for r in rows], ["ut_a1", "ut_b1", "ut_b2", "ut_a2"])
        self.assertEqual(ck.bench_failures(rows), {
            "ut_a1": "v56k_bench: THE BOARD IS WEDGED (exit 4)",
            "ut_b2": "round.json gives no bench_rc for this run",
            "ut_a2": "v56k_bench: THE BOARD IS WEDGED (exit 0)"})

    def test_bench_failure_is_the_rounds_own_rule(self):
        sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
        try:
            import v56k_aa_round as ar
        except Exception as e:                       # noqa: BLE001
            self.skipTest(f"v56k_aa_round does not import here: {e}")
        self.assertEqual(ck.WEDGED_TEXT, ar.WEDGED_TEXT)
        for rc, out, fps in [(0, "-> 65.3 fps\n", 65.3), (None, "-> 80.0 fps\n[v56k_aa_round: cell timed out]", 80.0),
                             (None, "", None), (5, "-> 70.1 fps\n", 70.1), (3, None, None), (1, "", 0.0),
                             (4, "THE BOARD IS WEDGED - Glide will not initialise at all.", None),
                             (0, "THE BOARD IS WEDGED", 60.0), (0, "", None), (0, None, None), (-9, "x", 1.0)]:
            self.assertEqual(ck.bench_failure(rc, out, fps), ar.cell_failure(rc, out, fps), (rc, out, fps))

    def test_cli_on_files(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "cells.json").write_text(json.dumps([cellraw(c.name, c.arm) for c in self.cells]))
            (d / "logs").mkdir()
            for n, t in self.logs.items():
                (d / "logs" / f"{n}.log").write_text(t)
            (d / "round.json").write_text(json.dumps(
                {"cells": [{"name": n, "fps": f, "bench_rc": 0} for n, f in self.fps.items()]}))
            argv = [str(d / "cells.json"), "--logs", str(d / "logs")]
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(ck.main(["cells", str(d / "cells.json")]), 0)
                self.assertEqual(ck.main(["verify"] + argv), 0)
                self.assertEqual(ck.main(["report"] + argv + ["--round", str(d / "round.json")]), 0)
                (d / "logs" / "ut_b3.log").write_text(g2log(SYS))
                self.assertEqual(ck.main(["verify"] + argv), 1)
                self.assertEqual(ck.main(["report"] + argv + ["--round", str(d / "round.json")]), 1)
            self.assertIn("!!! 1 of 7 cell(s) FAILED", out.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=1)
