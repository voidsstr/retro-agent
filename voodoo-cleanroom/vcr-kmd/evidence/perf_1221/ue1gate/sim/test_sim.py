"""The slow lane: both steps run end to end through run_sim.sh, offline, one case per scratch tree.

    python3 test_sim.py            (about 3 minutes; no box, no network: sitecustomize.py refuses sockets)

The steps' own selftests do NOT run this file (they run the unit tests only). Each case builds a scratch
copy of the repo with run_sim.sh in its own tempfile.mkdtemp() and deletes it afterwards (rm -rf removes
the symlinks into this worktree and never follows them).

It covers the outcomes the READMEs list, and the four findings of review 2026-12-22 it can reach:
  1. ue1prof3 re-run in the same folder whose collect fails: before, the earlier run's modules_/prof_
     files were graded and the step said 0 (the reviewer's repro: --again with SIM_NOPROF=dx);
  2. a cell v56k_bench failed or timed out is kept out of the means (SIM_BENCH_RC);
  3. a TERM, HUP or INT to the step's bash, or to its whole process group, ends the round with it, the
     game is closed before the unstage, the hold is released, the step says STOPPED - and no process
     whose working directory is in the scratch tree outlives it;
  4. a re-run leaves no file of the earlier run outside prev_<stamp>/ (ue1gate's pic_<t>.* before).
Finding 5 (wording) and 6 (the README's cell count) are checked by test_ue1prof_staged.py and by eye.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_SIM = HERE / "run_sim.sh"
PERF = HERE.parents[1]                                   # .../perf_1221
REAL_STEPS = [PERF / "ue1gate", PERF / "ue1prof3"]
SOURCES = re.compile(r".*\.(py|sh)$|cells.*\.json$|README\.md$|run_.*\.log$")


def snapshot(folders):
    """every file under the real step folders, with size and mtime - the sim must change none of them"""
    out = {}
    for f in folders:
        for p in f.rglob("*"):
            if p.is_file() or p.is_symlink():
                st = p.lstat()
                out[str(p)] = (st.st_size, st.st_mtime_ns)
    return out


def left_behind(w):
    """pids (other than ours) whose working directory is inside the scratch tree w: what a step left"""
    w, me, out = os.path.realpath(w), os.getpid(), []
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == me:
            continue
        try:
            cwd = os.readlink(f"/proc/{d}/cwd")
        except OSError:
            continue
        if cwd == w or cwd.startswith(w + os.sep):
            try:
                cmd = Path(f"/proc/{d}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            except OSError:
                cmd = "?"
            out.append(f"{d}: {cmd.strip()[:160]}")
    return out


class Sim(unittest.TestCase):
    """run_sim.sh for one case: rc, the step's output, run_sim's own lines, the fake box afterwards"""

    @classmethod
    def setUpClass(cls):
        cls.before = snapshot(REAL_STEPS)

    @classmethod
    def tearDownClass(cls):
        after = snapshot(REAL_STEPS)
        changed = sorted(k for k in set(cls.before) | set(after) if cls.before.get(k) != after.get(k))
        assert not changed, f"the sim changed the real step folders: {changed[:10]}"
        caches = [str(p) for f in REAL_STEPS for p in f.rglob("__pycache__")]
        assert not caches, f"bytecode written into the real tree: {caches}"

    def setUp(self):
        self.w = tempfile.mkdtemp(prefix="ue1sim_")
        self.addCleanup(shutil.rmtree, self.w, True)

    def sim(self, step, *knobs, again=False, timeout=600):
        argv = ["bash", str(RUN_SIM)] + (["--again"] if again else []) + [step] + list(knobs)
        p = subprocess.run(argv, cwd="/tmp", env=dict(os.environ, SIM_DIR=self.w), capture_output=True,
                           text=True, timeout=timeout)
        m = re.search(rf"^\[sim\] {step} rc=(\d+) - output (\S+)", p.stdout, re.M)
        self.assertIsNotNone(m, f"run_sim.sh gave no rc line:\n{p.stdout[-3000:]}\n{p.stderr[-2000:]}")
        box = re.search(r"^\[sim\] box: (.*)$", p.stdout, re.M)
        return int(m.group(1)), Path(m.group(2)).read_text(), p.stdout, json.loads(box.group(1))

    def step_dir(self, step):
        return Path(self.w) / "repo/voodoo-cleanroom/vcr-kmd/evidence/perf_1221" / step

    def assertClean(self, box):
        self.assertEqual(box["procs"], [], "a process is left on the fake box")
        self.assertEqual(box["staged"], [], "a staged glide3x.dll is left on the fake box")
        self.assertEqual(box["vcr"], ["vcrctl.exe"], "a file of the step is left in C:\\vcr")
        self.assertIsNone(box["vcrsamp"])

    def assertStopped(self, step, out, sim, box, rc=1):
        self.assertIn("sent to the step", sim)
        self.assertNotIn("ORPHAN", sim)
        self.assertNotIn("STUCK", sim)
        self.assertIn("had ended when the step did", sim)
        self.assertEqual(left_behind(self.w), [], "a process of the step outlived it")
        self.assertRegex(out, rf"{step} was STOPPED on request \((TERM|HUP|INT)\)")
        self.assertIn("deployhold (sim) ['release', '192.168.1.124']", out)
        self.assertEqual(self._rc, rc)

    def fresh_after(self, step, t0):
        """files of the step folder written before t0 that are not sources and not under prev_*"""
        d, old = self.step_dir(step), []
        for p in d.rglob("*"):
            rel = p.relative_to(d)
            if rel.parts[0].startswith("prev_") or not p.is_file() or SOURCES.fullmatch(p.name):
                continue
            if p.stat().st_mtime < t0:
                old.append(str(rel))
        return sorted(old)


class Ue1gate(Sim):
    def test_all_right(self):
        rc, out, sim, box = self.sim("ue1gate")
        self.assertEqual(rc, 0, out[-3000:])
        self.assertIn("UE1 094i gate: every cell ran the Glide its arm names; the pass rule is met", out)
        self.assertEqual(len(re.findall(r"^  fbshot: ok=True", out, re.M)), 3)
        self.assertIn("23 cells (20 timed, 3 warm-ups", out)
        self.assertIn(".124 is as found", out)
        self.assertNotIn("moved to", out)                  # a first run moves nothing aside
        self.assertClean(box)

    def test_the_old_fault(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_FAULT=old")
        self.assertEqual(rc, 1)
        self.assertIn("INCOMPLETE", out)
        self.assertRegex(out, r"ut_b1 .*FAILED")

    def test_b_slower(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_B_DELTA=-3")
        self.assertEqual(rc, 3)
        self.assertIn("the pass rule is NOT met", out)

    def test_refused_only_in_b(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_REFUSE_B=1")
        self.assertEqual(rc, 3)

    def test_two_logs_missing(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_NOLOG=ut_a2,dx_b3")
        self.assertEqual(rc, 1)
        self.assertIn("INCOMPLETE", out)
        self.assertIn("ut_a2", out)
        self.assertIn("dx_b3", out)

    def test_a_stale_log_on_the_box(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_OLD_LOG=1")
        self.assertEqual(rc, 0)
        self.assertIn("1 file(s), 1 deleted and listed gone", out)

    def test_wrong_box_state(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_BOXSTATE_RC=1")
        self.assertEqual(rc, 1)
        self.assertNotIn("['hold'", out)

    def test_failed_reboot(self):
        rc, out, _, box = self.sim("ue1gate", "SIM_REBOOT_RC=1")
        self.assertEqual(rc, 1)
        self.assertIn(".124 is as found", out)
        self.assertIn("['release'", out)
        self.assertClean(box)

    def test_no_vcrctl(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_NOVCRCTL=1")
        self.assertEqual(rc, 0)
        self.assertEqual(len(re.findall(r"(?m)^!!! no picture for (ut|ug|dx): ", out)), 3)

    def test_box_state_wrong_afterwards(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_BOXSTATE_AFTER_RC=1")
        self.assertEqual(rc, 4)
        self.assertIn("NOT as found", out)
        self.assertIn("instead of the gate's rc=0", out)

    # review 2026-12-22, finding 2
    def test_a_timed_out_cell_is_not_in_the_mean(self):
        rc, out, *_ = self.sim("ue1gate", "SIM_BENCH_RC=ut_b2=None,dx_a3=2")
        self.assertEqual(rc, 1)
        self.assertIn("2 run(s) FAILED in v56k_bench", out)
        self.assertRegex(out, r"the cell timed out: ut_b2 - not in the mean")
        self.assertRegex(out, r"v56k_bench exit 2: dx_a3 - not in the mean")
        b = re.search(r"^      B: (.*)$", out, re.M).group(1)          # ut99's B row: ut_b2 not in it
        self.assertNotIn("ut_b2", b)

    # review 2026-12-22, finding 4
    def test_a_re_run_leaves_nothing_of_the_earlier_run(self):
        rc, *_ = self.sim("ue1gate")
        self.assertEqual(rc, 0)
        old = self.step_dir("ue1gate")
        self.assertTrue(list(old.glob("pic_*.png")))
        time.sleep(1.1)
        t0 = time.time() - 0.5
        rc, out, *_ = self.sim("ue1gate", "SIM_NOVCRCTL=1", again=True)
        self.assertEqual(rc, 0)
        self.assertRegex(out, r"an earlier run's outputs \(\d+\) moved to .*/prev_\d{4}_\d{6}/")
        self.assertEqual(self.fresh_after("ue1gate", t0), [])
        self.assertEqual(list(old.glob("pic_*.png")), [])                 # the no-picture run has none
        self.assertTrue(list(old.glob("prev_*/pic_ut.png")))

    # review 2026-12-22, finding 3
    def stop(self, *knobs, rc=1):
        self._rc, out, sim, box = self.sim("ue1gate", *knobs)
        self.assertStopped("ue1gate", out, sim, box, rc=rc)
        return out, box

    def test_term_in_a_timed_cell(self):
        out, box = self.stop("SIM_SIGNAL=TERM", "SIM_HANG=ut_b2")
        self.assertIn("UnrealTournament.exe: closed by WM_CLOSE", out)
        self.assertIn("the staged 877684c2 deleted, listed gone", out)
        self.assertIn("STOPPED on request (TERM) - the table above holds only what ran; no verdict", out)
        self.assertClean(box)

    def test_hup_to_the_whole_group_in_a_timed_cell(self):
        out, box = self.stop("SIM_SIGNAL=HUP", "SIM_SIGNAL_GROUP=1", "SIM_HANG=dx_a1")
        self.assertIn("DeusEx.exe: closed by WM_CLOSE", out)
        self.assertClean(box)

    def test_ctrl_c_to_the_whole_group_in_a_picture_cell(self):
        out, box = self.stop("SIM_SIGNAL=INT", "SIM_SIGNAL_GROUP=1", "SIM_HANG=ug_pic_warm")
        self.assertIn("Unreal.exe: closed by WM_CLOSE", out)
        self.assertClean(box)

    def test_a_round_that_takes_time_to_end_is_waited_for(self):
        # the round lives 15 s after its TERM (blocked in a call no signal interrupts, or cleaning up on a
        # signal): the step waits for it (steplib.sh reap) before its cleanup, so the queue never starts
        # its next step beside it and the cleanup never runs beside a live round
        t0 = time.time()
        out, box = self.stop("SIM_SIGNAL=TERM", "SIM_HANG=ut_b2", "SIM_SLOW_DEATH=15")
        self.assertGreaterEqual(time.time() - t0, 15)
        self.assertIn("UnrealTournament.exe: closed by WM_CLOSE", out)
        self.assertIn("the staged 877684c2 deleted, listed gone", out)
        self.assertClean(box)

    def test_a_game_that_ignores_wm_close_is_forced(self):
        out, box = self.stop("SIM_SIGNAL=TERM", "SIM_HANG=ug_a1", "SIM_IGNORE_CLOSE=1")
        self.assertIn("Unreal.exe: still there 10 s after WM_CLOSE - taskkill /f sent", out)
        self.assertClean(box)

    def test_a_game_left_running_makes_it_not_as_found(self):
        rc, out, _, box = self.sim("ue1gate", "SIM_LEAVE_GAME=dx_a4", "SIM_IMMORTAL=1")
        self.assertEqual(rc, 4)
        self.assertIn("STILL RUNNING after 3 pass(es): ['DeusEx.exe']", out)
        self.assertIn("NOT as found after the run (close rc=1,", out)
        self.assertIn("exit 4 instead of the gate's rc=0", out)

    def test_a_game_that_will_not_end_is_reported_not_hidden(self):
        out, box = self.stop("SIM_SIGNAL=TERM", "SIM_HANG=ut_b1", "SIM_IMMORTAL=1", rc=4)
        self.assertIn("STILL RUNNING after 3 pass(es)", out)
        self.assertIn("Access is denied", out)
        self.assertIn("NOT as found", out)
        self.assertEqual([p["name"] for p in box["procs"]], ["UnrealTournament.exe"])
        self.assertEqual(len(box["staged"]), 1)


class Ue1prof3(Sim):
    def test_all_right(self):
        rc, out, sim, box = self.sim("ue1prof3")
        self.assertEqual(rc, 0, out[-3000:])
        for t in ("ut", "ug", "dx"):
            self.assertIn(f"{t}: the profiled System\\glide3x.dll matches 094i 877684c2 by path and "
                          f"SizeOfImage (md5 of the local file; the box's copy was gone)", out)
            self.assertRegex(out, rf"(?m)^{t}: kernel32!TlsGetValue: ")
        self.assertNotIn("moved to", out)
        self.assertClean(box)

    def test_the_old_fault(self):
        rc, out, *_ = self.sim("ue1prof3", "SIM_FAULT=old")
        self.assertEqual(rc, 1)
        self.assertEqual(len(re.findall(r"this profile is NOT 094i's", out)), 3)

    def test_kernel32_not_fetchable(self):
        rc, out, *_ = self.sim("ue1prof3", "SIM_K32=0")
        self.assertEqual(rc, 1)
        self.assertEqual(len(re.findall(r"NOT an answer", out)), 3)

    def test_box_state_wrong_afterwards(self):
        rc, out, *_ = self.sim("ue1prof3", "SIM_BOXSTATE_AFTER_RC=1")
        self.assertEqual(rc, 1)
        self.assertIn("NOT as found", out)

    # review 2026-12-22, finding 1
    def test_no_profile_is_no_answer(self):
        rc, out, *_ = self.sim("ue1prof3", "SIM_NOPROF=ug")
        self.assertEqual(rc, 1)
        self.assertIn("!!! ug: collect rc=1 - no profile collected and named (collect_ug.txt): NO ANSWER for ug", out)
        self.assertNotRegex(out, r"(?m)^ug: (the profiled|kernel32!)")
        self.assertRegex(out, r"(?m)^dx: kernel32!TlsGetValue: ")       # the other titles still answer

    def test_the_reviewers_re_run(self):
        rc, *_ = self.sim("ue1prof3")
        self.assertEqual(rc, 0)
        time.sleep(1.1)
        t0 = time.time() - 0.5
        rc, out, *_ = self.sim("ue1prof3", "SIM_NOPROF=dx", again=True)
        self.assertEqual(rc, 1)
        self.assertRegex(out, r"an earlier run's outputs \(\d+\) moved to .*/prev_\d{4}_\d{6}/")
        self.assertIn("NO ANSWER for dx", out)
        self.assertNotRegex(out, r"(?m)^dx: (the profiled|kernel32!)")
        self.assertNotIn("dx: kernel32!TlsGetValue", out)
        self.assertEqual(self.fresh_after("ue1prof3", t0), [])
        d = self.step_dir("ue1prof3")
        self.assertFalse((d / "modules_dx.txt").exists())
        self.assertTrue(list(d.glob("prev_*/modules_dx.txt")))

    # review 2026-12-22, finding 3
    def stop(self, *knobs, rc=1):
        self._rc, out, sim, box = self.sim("ue1prof3", *knobs)
        self.assertStopped("ue1prof3", out, sim, box, rc=rc)
        return out, box

    def test_term_while_vcrsamp_waits(self):
        out, box = self.stop("SIM_SIGNAL=TERM", "SIM_HANG=ut_warm")
        self.assertIn("stopped while ut's vcrsamp may still run", out)
        self.assertIn("ended by its stop file", out)
        self.assertIn("UnrealTournament.exe: closed by WM_CLOSE", out)
        self.assertIn(".124 is as found", out)
        self.assertClean(box)

    def test_hup_to_the_whole_group_in_the_profiled_cell(self):
        out, box = self.stop("SIM_SIGNAL=HUP", "SIM_SIGNAL_GROUP=1", "SIM_HANG=ug_stk")
        self.assertIn("Unreal.exe: closed by WM_CLOSE", out)
        self.assertClean(box)

    def test_a_game_left_running_makes_it_exit_1(self):
        rc, out, _, box = self.sim("ue1prof3", "SIM_LEAVE_GAME=dx_t", "SIM_IMMORTAL=1")
        self.assertEqual(rc, 1)
        self.assertRegex(out, r"(?m)^dx: kernel32!TlsGetValue: ")       # every title answered
        self.assertIn("STILL RUNNING after 3 pass(es): ['DeusEx.exe']", out)
        self.assertIn("!!! a glide3x.dll is left in a UE1 System folder", out)
        self.assertIn("!!! exit 1: the cleanup above left .124 not as found", out)

    def test_a_game_that_will_not_end_is_reported_not_hidden(self):
        out, box = self.stop("SIM_SIGNAL=TERM", "SIM_HANG=dx_warm", "SIM_IMMORTAL=1")
        self.assertIn("STILL RUNNING after 3 pass(es)", out)
        self.assertIn("!!! a glide3x.dll is left in a UE1 System folder", out)
        self.assertEqual([p["name"] for p in box["procs"]], ["DeusEx.exe"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
