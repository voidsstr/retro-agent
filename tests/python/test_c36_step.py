"""The C36 .124 step (ICD candidate 0.1.110-c36, RETROGL_C36 0 against 1, clean-room lane, written 2026-12-25):
voodoo-cleanroom/vcr-kmd/evidence/perf_1225/c36, modelled on perf_1224/defer124 step A. NOT RUN ON SILICON:
the step was dry-run on the host only, and it is not armed.

What these tests pin, each against the old or broken value too:
- the plan (checks/mkcells_c36.py): 5 rounds, 54 pieces, 40 timed cells - RtCW x16 6 + 6 ABBA (the deciding
  title), Quake III x16 and x32 4 + 4, TSE x32 and Quake II x32 3 + 3 - the untimed FX_PROFILE round, the 10
  frames as c0 / c1 / c0r triples plus the FX_LOD_BIAS control; mkcells_c36.py --check passes on the folder
  and fails on a cells file that drifted from the plan;
- every cell states both switches (RETROGL_C36, FX_PROFILE) with its arm's values, on ONE DLL;
- checks/planenv_c36.py on the bench lines v56k_aa_round.py --dry-run really plans, and on tampered ones;
- checks/icdpick_c36.py --list, and its refusal of the box's own 0.1.100 for a C piece;
- run_step.sh's refusal patterns: the running NV10 S6 step (perf_1225/icd0108s6) and every defer124 step
  match, this step itself does not;
- c36sum.py on checks/mksyn_c36.py's four synthetic sets: RESULT, DECISION, exit, problem and note counts,
  and every line mksyn_c36.py --want names;
- run_step.sh refuses a real run without run/READY (no stub tool is even started), and no READY is here;
- put_back's decisions on stub tools, as the recorded dry run ran them;
- the recorded dry run (dryrun.txt) and MD5SUMS (the DLL line first, then every committed file).
Nothing here talks to a fleet box: every helper of the step runs under perf_1223/icd0106/checks/guard.py,
which fails a check that tries to open a connection or start a process, and run_step.sh runs only on stubs.
C36_TREE=<a tree that has this step folder> runs every test there.
"""
import collections
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
TREE = Path(os.environ["C36_TREE"]).resolve() if os.environ.get("C36_TREE") else REPO
EV = TREE / "voodoo-cleanroom" / "vcr-kmd" / "evidence"
STEPD = EV / "perf_1225" / "c36"
GUARD = EV / "perf_1223" / "icd0106" / "checks" / "guard.py"
if not (STEPD / "run_step.sh").is_file() or not GUARD.is_file():
    pytest.skip(f"SKIPPED LOUDLY: {STEPD}/run_step.sh or {GUARD} is absent - the C36 .124 step was NOT checked",
                allow_module_level=True)
RUN_STEP = (STEPD / "run_step.sh").read_text()
DLL = ("opengl32_retail_v0.1.110-c36_94245806.dll", "94245806a62c04a707e986a21d1b9cc1")
D100 = EV / "perf_1219" / "icd0100" / "opengl32_retail_v0.1.100.dll"
SWITCHES = {"RETROGL_C36", "FX_PROFILE"}
ROUND_RUNNER = TREE / "scripts" / "benchmarks" / "v56k_aa_round.py"
PGOSUM = EV / "perf_1223" / "icd0106pgo" / "pgosum.py"


def need(*paths, what):
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        pytest.skip(f"SKIPPED LOUDLY: {', '.join(missing)} absent - {what} was NOT checked")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sys.dont_write_bytecode = True
MK = _load("mkcells_c36_t", STEPD / "checks" / "mkcells_c36.py")
PE = _load("planenv_c36_t", STEPD / "checks" / "planenv_c36.py")


def _env(extra=None):
    e = {k: v for k, v in os.environ.items()
         if k not in ("V56K_CLEANROOM_ICD", "V56K_CLEANROOM_GLIDE", "V56K_ALLOW_ICD_DOWNGRADE")}
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.update(extra or {})
    return e


def _guarded(*args, env=None, timeout=300):
    """a helper of the step under guard.py: it fails anything that tries to leave the process"""
    r = subprocess.run([sys.executable, str(GUARD), *map(str, args)], cwd=TREE, capture_output=True, text=True,
                       timeout=timeout, env=_env(env))
    return r.returncode, r.stdout + r.stderr


# ------------------------------------------------------------------------------------------------ the plan


def _counted(rnd):
    return [c for c in dict(MK.ROUNDS)[rnd] if not c[0].endswith("_warm")]


def _order(rnd, key):
    return [c[2] for c in _counted(rnd) if c[1] == key]


def test_plan_is_the_steps():
    assert [r for r, _ in MK.ROUNDS] == ["p", "r", "q", "t", "q2"]
    assert sum(len(c) for _, c in MK.ROUNDS) == 54
    assert sum(1 for _, cells in MK.ROUNDS for c in cells if c[0].endswith("_warm")) == 8
    assert MK.TIMED == {"r": 12, "q": 16, "t": 6, "q2": 6} and sum(MK.TIMED.values()) == 40
    for rnd, n in MK.TIMED.items():
        assert len(_counted(rnd)) == n, rnd
    # RtCW, the deciding title: 6 + 6 ABBA, c0 first and last (the old 4 + 4 would not reach the +1.5 % rule's
    # every-run-above-the-median clause with any margin)
    assert _order("r", "rt16") == ["c0", "c1", "c1", "c0"] * 3
    assert collections.Counter(_order("r", "rt16")) == {"c0": 6, "c1": 6}
    for key in ("q3_16", "q3_32"):
        assert _order("q", key) == ["c0", "c1", "c1", "c0"] * 2
    assert _order("t", "tse") == _order("q2", "q2_32") == ["c0", "c1", "c1", "c0", "c1", "c0"]
    # round p: untimed counter cells, a warm-up + p0 + p1 a title
    assert [(c[1], c[2]) for c in _counted("p")] == [("rt16", "p0"), ("rt16", "p1"), ("q3_16", "p0"),
                                                     ("q3_16", "p1"), ("q3_32", "p0"), ("q3_32", "p1")]
    assert MK.COUNTERS == {"p"} and "p" not in MK.TIMED
    # ONE DLL: every piece is the candidate's
    assert {c[3] for _, cells in MK.ROUNDS for c in cells} == {"C"}
    assert MK.DLL["C"][:2] == DLL
    # the frames: three TRIPLES c0 / c1 / c0r and the control - 10 frames, not "1 + 1" pairs (6), whose pair
    # would read two runs' noise as C36's
    assert len(MK.SHOTS) == 10 and len(MK.TRIPLES) == 3 and len(MK.SHOTS) != 2 * len(MK.TRIPLES)
    arm = {s[0]: s[3] for s in MK.SHOTS}
    for _, a1, b, a2 in MK.TRIPLES:
        assert (arm[a1], arm[b], arm[a2]) == ("c0", "c1", "c0")
    assert MK.CONTROL == ("s_q3_16_c0", "s_q3_16_c0L", "s_q3_16_c0r")
    assert MK.shot_env("s_q3_16_c0L", "c0") == {**MK.ENV["c0"], "FX_LOD_BIAS": "1"}
    assert "FX_LOD_BIAS" not in MK.shot_env("s_q3_16_c0", "c0")
    lines = MK.list_lines()
    assert (sum(x.startswith("piece ") for x in lines), sum(x.startswith("shot ") for x in lines)) == (54, 10)
    assert [x for x in lines if x.startswith("piece ") and x.endswith(" 1")] == \
        ["piece t tse_warm C serioussam.exe 1"]                     # the one TSE system-ICD install
    rc, out = _guarded(STEPD / "checks" / "mkcells_c36.py", "--check")
    assert rc == 0 and "plan: 5 rounds, 54 pieces (40 timed cells), 10 frames - ok" in out, out


def test_check_catches_a_cells_file_that_drifted_from_the_plan(tmp_path):
    dst = tmp_path / "c36"
    for sub in ("checks", "run"):
        shutil.copytree(STEPD / sub, dst / sub, ignore=shutil.ignore_patterns("dryrun", "__pycache__", "READY"))
    rc, out = _guarded(dst / "checks" / "mkcells_c36.py", "--check")
    assert rc == 0 and out.count("!!! ") == 0, out
    f = dst / "run" / "cells_r.json"
    text = f.read_text()
    assert text.count("RETROGL_C36=1") == 6
    f.write_text(text.replace("RETROGL_C36=1", "RETROGL_C36=0", 1))      # a c1 cell run as c0
    rc, out = _guarded(dst / "checks" / "mkcells_c36.py", "--check")
    assert rc == 1 and "!!! run/cells_r.json is not the plan's" in out, out
    f.write_text(text)
    (dst / "run" / "cells_z.json").write_text("[]\n")                     # a round the plan has not
    rc, out = _guarded(dst / "checks" / "mkcells_c36.py", "--check")
    assert rc == 1 and "!!! run/cells_z.json is in no round of the plan" in out, out


def _cell_env(cell):
    args = cell[4]
    envs = [args[i + 1] for i, x in enumerate(args) if x == "--env"]
    keys = collections.Counter(e.partition("=")[0] for e in envs)
    assert all(n == 1 for n in keys.values()), (cell[0], keys)
    return dict(e.split("=", 1) for e in envs)


def test_every_cell_states_both_switches():
    for rnd, cells in MK.ROUNDS:
        data = json.loads((STEPD / "run" / f"cells_{rnd}.json").read_text())
        assert [d[0] for d in data] == [c[0] for c in cells], rnd
        for d, (name, _key, arm, _dll) in zip(data, cells):
            got = _cell_env(d)
            assert SWITCHES <= set(got) and {k: got[k] for k in SWITCHES} == MK.ENV[arm], (rnd, name, got)
            assert not {k for k in got if PE.VARIED.match(k)} - SWITCHES, (rnd, name, got)
    assert MK.ENV == {"c0": {"RETROGL_C36": "0", "FX_PROFILE": ""}, "c1": {"RETROGL_C36": "1", "FX_PROFILE": ""},
                      "p0": {"RETROGL_C36": "0", "FX_PROFILE": "1"}, "p1": {"RETROGL_C36": "1", "FX_PROFILE": "1"}}
    # the old value: a defer124 cell states lever D's switches and no RETROGL_C36, so its bench line is no arm's
    old = EV / "perf_1224" / "defer124" / "a" / "cells_a3.json"
    if not old.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {old} absent - the old cells were NOT compared")
    line = "v56k_bench.py --host 192.168.1.124 --titles x " + " ".join(json.loads(old.read_text())[1][4])
    bad = PE.judge(MK.ENV["c1"], PE.planned(line))
    assert "RETROGL_C36=1 is not on the bench line" in bad
    assert any("RETROGL_DEFER=" in b and "is not one of the arm's switches" in b for b in bad), bad


# ------------------------------------------------------------------------------- planenv on real plans


def _plan(rnd, cell, out_dir):
    rc, out = _guarded(ROUND_RUNNER, "--host", "192.168.1.124", "--cfg", "5", "--no-reboot",
                       "--stop-on-cell-failure", "--no-shots", "--cell-timeout", "2400",
                       "--cells-file", STEPD / "run" / f"cells_{rnd}.json", "--only", cell,
                       "--outdir", out_dir / cell, "--dry-run")
    assert rc == 0 and "GUARD: nothing tried to leave the process (rc 0)" in out, out
    assert sum("v56k_bench.py --host 192.168.1.124 " in ln for ln in out.splitlines()) == 1, out
    return out


def _planenv(tmp_path, rnd, cell, text):
    f = tmp_path / f"{rnd}.{cell}.{abs(hash(text)) % 10**8}.plan"
    f.write_text(text)
    return _guarded(STEPD / "checks" / "planenv_c36.py", rnd, cell, f)


def test_planenv_on_real_plans_and_on_tampered_ones(tmp_path):
    need(ROUND_RUNNER, what="planenv_c36.py on the round runner's plans")
    plans = {}
    for rnd, cell in (("r", "rt16_c1_1"), ("r", "rt16_c0_1"), ("p", "q3_16_p1_1"), ("t", "tse_c1_1"),
                      ("q2", "q2_32_c0_1")):
        plans[cell] = _plan(rnd, cell, tmp_path / "out")
        rc, out = _planenv(tmp_path, rnd, cell, plans[cell])
        assert rc == 0 and f"planenv {rnd}/{cell}: ok - the bench line carries the arm's 2 switch(es)" in out, out
    p = plans["rt16_c1_1"]
    assert p.count("--env RETROGL_C36=1 ") == 1
    # the old value: c0's bench line under a c1 cell's name - the two arms the same, nothing to say so
    rc, out = _planenv(tmp_path, "r", "rt16_c1_1", plans["rt16_c0_1"])
    assert rc == 1 and "RETROGL_C36='0' on the bench line, the arm's is '1'" in out, out
    tampered = {
        "dropped": (p.replace(" --env RETROGL_C36=1", "", 1), "RETROGL_C36=1 is not on the bench line"),
        "doubled": (p.replace("--env RETROGL_C36=1 ", "--env RETROGL_C36=1 --env RETROGL_C36=1 ", 1),
                    "RETROGL_C36 is on the bench line 2 times"),
        "extra": (p.replace("--env RETROGL_C36=1 ", "--env RETROGL_C36=1 --env FX_LOD_BIAS=1 ", 1),
                  "FX_LOD_BIAS=1 on the bench line is not one of the arm's switches"),
        "profile": (p.replace("--env FX_PROFILE= ", "--env FX_PROFILE=1 ", 1),
                    "FX_PROFILE='1' on the bench line, the arm's is ''"),
    }
    for what, (text, want) in tampered.items():
        assert text != p, what
        rc, out = _planenv(tmp_path, "r", "rt16_c1_1", text)
        assert rc == 1 and want in out, (what, out)
    rc, out = _planenv(tmp_path, "r", "rt16_c1_99", p)
    assert rc == 2 and "has no such cell" in out, out
    rc, out = _planenv(tmp_path, "r", "rt16_c1_1", "[11:00:00] AA round cfg 5\n")
    assert rc == 2 and "no v56k_bench.py line" in out, out


# --------------------------------------------------------------------------------------- the ICD pick


def _dll():
    for d in (STEPD, Path(os.environ.get("C36_ARCHIVE") or Path.home() / ".retro-fleet" / "v5-builds" / "icd0110c36")):
        f = d / DLL[0]
        if f.is_file() and hashlib.md5(f.read_bytes()).hexdigest() == DLL[1]:
            return f
    pytest.skip(f"SKIPPED LOUDLY: {DLL[0]} is neither in {STEPD} nor in the build archive (DLLs are never"
                " committed) - the ICD pick was NOT checked")


def test_icdpick_lists_the_plan_and_refuses_the_wrong_dll():
    rc, out = _guarded(STEPD / "checks" / "icdpick_c36.py", "--list")
    assert rc == 0 and "ICD PICK: ok - every step stages its DLL with the bench's guard on" in out, out
    c = _dll()
    rc, out = _guarded(STEPD / "checks" / "icdpick_c36.py", "r/rt16_c0_1", "C", env={"V56K_CLEANROOM_ICD": str(c)})
    assert rc == 0, out
    rc, out = _guarded(STEPD / "checks" / "icdpick_c36.py", "r/rt16_c0_1", "C", env={"V56K_CLEANROOM_ICD": str(D100)})
    assert rc == 1 and "want C 94245806" in out, out
    rc, out = _guarded(STEPD / "checks" / "icdpick_c36.py", "r/rt16_c0_1", "C",
                       env={"V56K_CLEANROOM_ICD": str(c), "V56K_ALLOW_ICD_DOWNGRADE": "1"})
    assert rc == 1 and "no stage needs it" in out, out


# --------------------------------------------------------------------------------- the refusal patterns


def _patterns():
    m = re.search(r"^host_jobs\(\) \{.*?^}", RUN_STEP, re.S | re.M)
    assert m
    return re.findall(r"'(\^[^']+)'", m.group(0))


def test_the_refusal_patterns_name_the_s6_step_and_never_this_one():
    pats = [re.compile(p) for p in _patterns()]
    assert len(pats) == 9

    def hit(cmd):
        return [p.pattern for p in pats if p.search(cmd)]
    for cmd in ("bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6/run_step.sh",
                "/usr/bin/bash /x/perf_1225/icd0108s6/run_step.sh",
                "bash voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/run_step.sh A",
                "bash voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124/run_b.sh",
                "python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5"):
        assert hit(cmd), cmd
    for cmd in ("bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/c36/run_step.sh",
                "bash voodoo-cleanroom/vcr-kmd/evidence/perf_1225/c36/run.sh",
                "/usr/bin/pgrep -f ^([^ ]*/)?bash ([^ ]*/)?[^ ]*icd0108s6/run_step\\.sh( |$)",
                "python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.143 --cfg 5"):
        assert not hit(cmd), (cmd, hit(cmd))
    # the old value: defer124's own list had no S6 step, so it would have started beside the running one
    old = EV / "perf_1224" / "defer124" / "run_step.sh"
    if old.is_file():
        assert "icd0108s6" not in old.read_text()


# ---------------------------------------------------------------------------------- c36sum's synthetic sets

SRC = (STEPD / "checks" / "mksyn_c36.py").read_text()
SETS = [("good", 0, 0, 0, "VALID", "PASS"),
        ("faults", 1, int(re.search(r"^EXPECTED_FAULT_LINES = (\d+)", SRC, re.M).group(1)), 1, "INVALID", "NOT-PASS"),
        ("nogo", 0, 0, 5, "VALID", "NO-GO"), ("between", 0, 0, 1, "VALID", "NOT-PASS")]


@pytest.mark.parametrize("name,rc_want,problems,notes,result,decision", SETS, ids=[s[0] for s in SETS])
def test_c36sum_on_the_synthetic_sets(tmp_path, name, rc_want, problems, notes, result, decision):
    need(PGOSUM, what=f"c36sum.py on the synthetic {name} set")
    if name == "faults":
        assert problems == 13
    rc, out = _guarded(STEPD / "checks" / "mksyn_c36.py", tmp_path / "syn", name)
    assert rc == 0, out
    rc, out = _guarded(STEPD / "c36sum.py", tmp_path / "syn", "--glide", "d2c099dc")
    lines = out.splitlines()
    got = (rc, sum(ln.startswith("  !!! ") for ln in lines), sum(ln.startswith("  >>> ") for ln in lines))
    assert got == (rc_want, problems, notes), out[-3000:]
    assert any(ln.startswith(f"RESULT: {result}") for ln in lines), out[-2000:]
    assert f"DECISION: {decision}" in lines, out[-2000:]
    assert f"GUARD: nothing tried to leave the process (rc {rc_want})" in out
    # the other values: a faults set never VALID, the others never INVALID; only good PASSes
    other = "VALID" if result == "INVALID" else "INVALID"
    assert not any(ln.startswith(f"RESULT: {other}") for ln in lines)
    assert ("DECISION: PASS" in lines) == (name == "good")
    (tmp_path / "c36sum.txt").write_text(out)
    rc, want = _guarded(STEPD / "checks" / "mksyn_c36.py", "--want", name, tmp_path / "c36sum.txt")
    assert rc == 0, want


# ------------------------------------------------------------------------------------------- run_step.sh


def _stub_path(tmp_path):
    stub = tmp_path / "bin"
    stub.mkdir()
    called = tmp_path / "called.txt"
    for name in ("python3", "python", "pgrep", "ps", "md5sum", "xz", "setsid", "nohup", "ssh", "curl", "nc",
                 "smbclient"):
        p = stub / name
        p.write_text(f'#!/bin/sh\necho "STUB {name} $*" >> "{called}"\nexit 97\n')
        p.chmod(0o755)
    (tmp_path / "home").mkdir()
    return {"PATH": f"{stub}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "LC_ALL": "C"}, called


def _run_step(script, env, *args):
    return subprocess.run(["bash", str(script), *args], capture_output=True, text=True, timeout=60, env=env)


def test_a_real_run_refuses_without_ready(tmp_path):
    assert not (STEPD / "run" / "READY").exists(), "run/READY is here: the step is ARMED"
    assert "READY" in (STEPD / ".gitignore").read_text().split("\n")
    env, called = _stub_path(tmp_path)
    r = _run_step(STEPD / "run_step.sh", env)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "run/READY is missing: the step is not armed" in r.stdout, r.stdout + r.stderr
    assert not called.exists(), called.read_text()                        # no tool was started at all
    r = _run_step(STEPD / "run_step.sh", env, "A")
    assert r.returncode == 2 and "usage: run_step.sh (no argument" in r.stdout
    # the other value: READY opens the check. In a scratch repository holding only run_step.sh and a stand-in
    # for the DLL (never the step's folder), the script goes on to its first tool - the stub md5sum, which
    # answers nothing, so the DLL check refuses and nothing else runs
    sd = tmp_path / "repo" / STEPD.relative_to(TREE)
    (sd / "run").mkdir(parents=True)
    shutil.copy(STEPD / "run_step.sh", sd / "run_step.sh")
    (sd / DLL[0]).write_bytes(b"a stand-in, not a DLL\n")
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True, env=env)
    r = _run_step(sd / "run_step.sh", env)
    assert r.returncode == 1 and "run/READY is missing" in r.stdout and not called.exists(), r.stdout + r.stderr
    (sd / "run" / "READY").write_text("")
    r = _run_step(sd / "run_step.sh", env)
    assert r.returncode == 1 and "READY is missing" not in r.stdout, r.stdout + r.stderr
    assert f"is , not {DLL[1]} - not run" in r.stdout, r.stdout + r.stderr
    assert called.read_text().splitlines() == ["STUB md5sum "], called.read_text()


def test_put_back_restores_the_box_icd_and_never_the_candidate():
    m = re.search(r"^put_back\(\) \{.*?^}", RUN_STEP, re.S | re.M)
    assert m
    body = m.group(0)
    assert "python3 $RESTORE --icd $D100 --want $ICDW --local" in body
    assert re.search(r"^P_MD5=aa5b20e20f4d8e4e973c2073b158aa31 ", RUN_STEP, re.M)
    assert re.search(r"^D100=\$PWD/\$EV/perf_1219/icd0100/opengl32_retail_v0\.1\.100\.dll$", RUN_STEP, re.M)
    assert "$DC" not in body                      # the old/broken value: putting the candidate back
    assert "KEEP_MIN" in body or "KEEP_HOLD" in body


# --------------------------------------------------------------------------------- the recorded dry run


def test_the_recorded_dry_run():
    f = STEPD / "dryrun.txt"
    if not f.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {f} absent - the recorded dry run was NOT checked")
    t = f.read_text(errors="replace")
    lines = t.splitlines()
    assert lines[-1] == "DRY RUN OK"
    assert "DRY RESULT: every step planned and every check passed; nothing talked to the box, no hold was written" in t
    assert "plan: 64 step(s) - 54 piece(s), 10 frame(s) (checks/mkcells_c36.py --list)" in t
    assert "DRY: the step's 64 steps are icdpick_c36.py --list's plan in its order" in t
    ok = re.findall(r"^DRY planenv (\S+): ok - the bench line carries the arm's 2 switch", t, re.M)
    assert len(ok) == 54 == len(set(ok))
    assert not re.search(r"^!!! DRY", t, re.M)
    for name, rc, p, m, res, dec in SETS:
        assert (f"DRY: c36sum.py on the synthetic {name} set: RESULT: {res}, DECISION: {dec}, exit {rc}, {p} problem"
                f" line(s), {m} answer note(s)") in t, name
    assert "DRY put_back + end_hold on stub tools: ok - 14 cases" in t
    assert "DRY end_hold (the real gatebox.py + deployhold.py, a scratch hold folder): ok" in t
    assert "DRY icdpick_c36.py refuses the box's own 0.1.100 for a C piece: ok" in t
    # the preflight ran for real while the NV10 S6 step held .124: it said a real run would refuse, naming it
    assert "DRY: the preflight would REFUSE a real run now" in t and "icd0108s6/run_step.sh" in t
    assert " - DRY RUN: nothing below talks to the box" in t


def test_md5sums_cover_every_file_and_hold(tmp_path):
    f = STEPD / "MD5SUMS"
    if not f.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {f} absent - the step folder's MD5SUMS was NOT checked")
    entries = [ln.split("  ", 1) for ln in f.read_text().splitlines()]
    assert entries[0] == [DLL[1], DLL[0]]
    listed = {name for _, name in entries[1:]}
    r = subprocess.run(["git", "-C", str(TREE), "ls-files", "--cached", "--others", "--exclude-standard", "--",
                        str(STEPD)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"SKIPPED LOUDLY: {TREE} is not a git work tree - MD5SUMS' coverage was NOT checked")
    rel = STEPD.relative_to(TREE).as_posix() + "/"
    files = {ln[len(rel):] for ln in r.stdout.splitlines() if ln.startswith(rel)}
    assert files - {"MD5SUMS"} == listed, (files ^ listed)
    assert not any(n.endswith((".dll", ".exe", ".tga", ".bmp")) for n in listed)
    r = subprocess.run(["md5sum", "-c", "--ignore-missing", "MD5SUMS"], cwd=STEPD, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.count(": OK") >= len(listed), r.stdout + r.stderr
    # the other value: one changed byte fails the check
    work = tmp_path / "c36"
    shutil.copytree(STEPD, work, ignore=shutil.ignore_patterns("*.dll", "dryrun", "__pycache__"))
    readme = work / "README.md"
    readme.write_bytes(readme.read_bytes().replace(b"NOT RUN", b"NOT RAN", 1))
    r = subprocess.run(["md5sum", "-c", "--ignore-missing", "MD5SUMS"], cwd=work, capture_output=True, text=True)
    assert r.returncode == 1 and "README.md: FAILED" in r.stdout, r.stdout
