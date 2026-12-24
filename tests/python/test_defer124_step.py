"""Lever D's two .124 steps (ICD candidate 0.1.108-defer, clean-room lane, 2026-12-24):
voodoo-cleanroom/vcr-kmd/evidence/perf_1224/defer124. Contract: perf_1223/rtlevers/README.md section 3.2 test 6
(the gate's dry run under checks/guard.py) and sections 3.3-3.4. NOT RUN ON SILICON: the steps were dry-run on
the host only, and neither is armed.

What these tests pin, each against the old or broken value too:
- the plan (checks/mkcells_def.py): the contract's 83 timed cells round by round, each round's arms, the 10
  frames as d0 / d940 / d0 triples plus the FX_LOD_BIAS control (not the contract's "1 + 1", 6 frames, which
  would read run-to-run noise as D's), step B's five arms 4 runs each at one mean position in time;
  mkcells_def.py --check passes on the folder and fails on a cells file that drifted from the plan;
- every step-A cell states all four ICD switches with its arm's values (a 0.1.106 gate cell, which states
  none, is refused), every step-B cell its arm's shadow-FIFO switches and no ICD switch;
- checks/planenv_def.py on the bench lines v56k_aa_round.py --dry-run really plans, and on tampered ones;
- checks/icdpick_def.py --list for both steps, and its refusal of L's DLL for a C piece;
- defsum.py on checks/mksyn_def.py's six synthetic sets: RESULT, exit, problem and note counts, and every
  line mksyn_def.py --want names;
- run_step.sh's keep_rings: the kernel rings AND step B's Glide map logs kept as .xz, read back (the
  rings-only loop it had before left the map logs plain);
- run_step.sh refuses a real run without READY (no stub tool is even started), and no READY is here;
- the recorded dry runs, dryrun_a.txt and dryrun_b.txt, and MD5SUMS.
Nothing here talks to a fleet box: every helper of the step runs under perf_1223/icd0106/checks/guard.py, which
fails a check that tries to open a connection or start a process, and run_step.sh runs only on stub tools.

The step needs tools that came to master after the icd0108 worktree's base (perf_1223/icd0106pgo/pgosum.py,
perf_1223/icd0106pgo_oos/, scripts/fleet/boxbusy.py). A test that needs one skips LOUDLY and names it.
DEFER124_TREE=<a tree that has them and this step folder> runs every test there.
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
TREE = Path(os.environ["DEFER124_TREE"]).resolve() if os.environ.get("DEFER124_TREE") else REPO
EV = TREE / "voodoo-cleanroom" / "vcr-kmd" / "evidence"
STEPD = EV / "perf_1224" / "defer124"
GUARD = EV / "perf_1223" / "icd0106" / "checks" / "guard.py"
if not (STEPD / "run_step.sh").is_file() or not GUARD.is_file():
    pytest.skip(f"SKIPPED LOUDLY: {STEPD}/run_step.sh or {GUARD} is absent - lever D's .124 steps were NOT checked",
                allow_module_level=True)
RUN_STEP = (STEPD / "run_step.sh").read_text()
DLLS = (("opengl32_retail_v0.1.108-defer_171734cf.dll", "171734cf0ecc54e0d6f1af1066cc3512"),
        ("opengl32_retail_v0.1.105_a73eb2b5.dll", "a73eb2b53d134e16d83e492016f6dbf2"),
        ("glide3x_h5_094m_shadow_c_f202aa9a.dll", "f202aa9ae2aad657577af63222a3388e"))
GLARG = {"A": "d2c099dc", "B": "f202aa9a"}          # run_step.sh GLARG: the box's Glide (A), P1's 094m (B)
ICD_SWITCHES = {"RETROGL_DEFER", "RETROGL_TEST_WDEPTH", "RETROGL_TEST_WHITE", "FX_PROFILE"}
ROUND_RUNNER = TREE / "scripts" / "benchmarks" / "v56k_aa_round.py"
PGOSUM = EV / "perf_1223" / "icd0106pgo" / "pgosum.py"
SFSTEP = EV / "perf_1223" / "glide094m_shadow" / "sfstep.py"


def need(*paths, what):
    missing = [str(p.relative_to(TREE)) if p.is_relative_to(TREE) else str(p) for p in paths if not p.exists()]
    if missing:
        pytest.skip(f"SKIPPED LOUDLY: {', '.join(missing)} absent in {TREE} (master's tools: rebase onto master,"
                    f" or set DEFER124_TREE) - {what} was NOT checked")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sys.dont_write_bytecode = True
MK = _load("mkcells_def_t124", STEPD / "checks" / "mkcells_def.py")
PE = _load("planenv_def_t124", STEPD / "checks" / "planenv_def.py")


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


def _func(src, name):
    m = re.search(rf"^{name}\(\) \{{.*?^}}", src, re.S | re.M)
    assert m, name
    return m.group(0)


# ------------------------------------------------------------------------------------------------ the plan

CONTRACT_TIMED = {"A3": 13, "A4": 16, "A5": 4, "A6": 8, "A7": 18, "A8": 24}   # section 3.3: "83 timed cells"


def _counted(rnd):
    return [c for c in dict(MK.ROUNDS["A"])[rnd] if not c[0].endswith("_warm")]


def _arms(rnd, key):
    return collections.Counter(c[2] for c in _counted(rnd) if c[1] == key)


def test_plan_is_the_contracts_with_the_frames_as_triples():
    by_row = {"A3": len(_counted("a3")) + 1,     # the contract counts A3's warm-up: "6 + 6", "1 warm-up" = 13
              "A4": len(_counted("a4")), "A5": len(_counted("a5")),
              "A6": len(_counted("a6q")) + len(_counted("a6d")),
              "A7": len(_counted("a7m")) + len(_counted("a7t")), "A8": len(_counted("a8"))}
    assert by_row == CONTRACT_TIMED and sum(by_row.values()) == 83 == sum(MK.TIMED.values())
    assert [r for r, _ in MK.ROUNDS["A"]] == ["a0", "a3", "a4", "a8", "a7m", "a6q", "a5", "a7t", "a6d"]
    # 82 counted runs + 13 warm-ups + A0's 4 counter cells
    assert sum(len(c) for _, c in MK.ROUNDS["A"]) == 99
    assert sum(1 for _, cells in MK.ROUNDS["A"] for c in cells if c[0].endswith("_warm")) == 13
    assert _arms("a3", "rt16") == {"d0": 6, "d940": 6}
    assert _arms("a4", "q3_16") == _arms("a4", "q3_32") == {"d0": 4, "d940": 4}
    assert _arms("a5", "tse") == {"d0": 2, "d940": 2}
    assert _arms("a6q", "q2_32") == {"d0": 3, "d940": 3} and _arms("a6d", "d3") == {"d0": 1, "d940": 1}
    for key in ("rt16", "q3_16"):
        assert _arms("a7m", key) == {"L": 4, "C": 2}
        assert _arms("a8", key) == {"off": 3, "W": 3, "white": 3, "both": 3}
        assert [c[3] for c in _counted("a7m") if c[1] == key] == ["L", "L", "C", "C", "L", "L"]
    assert _arms("a7t", "tse") == {"L": 4, "C": 2}
    assert [(c[1], c[2]) for c in _counted("a0")] == [("rt16", "c0"), ("rt16", "c940"), ("q3_16", "c0"),
                                                      ("q3_16", "c940")]
    # A2: three TRIPLES d0 / d940 / d0 and the control - 10 frames, not the contract's "1 + 1" (6), whose pair
    # would read two runs' noise (0 to 111 px at this frame) as D's
    shots = MK.SHOTS["A"]
    old_pairs = 2 * len(MK.TRIPLES)
    assert len(shots) == 10 and len(MK.TRIPLES) == 3 and old_pairs == 6 and len(shots) != old_pairs
    arm = {s[0]: s[3] for s in shots}
    for _, a1, b, a2 in MK.TRIPLES:
        assert (arm[a1], arm[b], arm[a2]) == ("d0", "d940", "d0")
    assert MK.CONTROL == ("a2_q3_16_d0", "a2_q3_16_d0L", "a2_q3_16_d0r")
    assert MK.shot_env("a2_q3_16_d0L", "d0") == {**MK.ENV["d0"], "FX_LOD_BIAS": "1"}
    assert "FX_LOD_BIAS" not in MK.shot_env("a2_q3_16_d0", "d0")
    assert MK.SHOTS["B"] == []
    # B1: a warm-up, then five arms 4 runs each (the contract: "3 or more"), every arm at one mean position
    b1 = MK.ROUNDS["B"][0][1]
    assert b1[0][0] == "q3_16_warm" and len(b1) == 21 and {c[3] for c in b1} == {"P"}
    assert collections.Counter(c[2] for c in b1[1:]) == {"m0": 4, "k16384": 4, "k4096": 4, "k1024": 4, "k0": 4}
    pos = collections.defaultdict(list)
    for i, c in enumerate(b1[1:]):
        pos[c[2]].append(i)
    assert {sum(v) for v in pos.values()} == {38}
    # the step's own list: 99 pieces and 10 frames (A), 21 pieces (B)
    la, lb = MK.list_lines("A"), MK.list_lines("B")
    assert (sum(x.startswith("piece ") for x in la), sum(x.startswith("shot ") for x in la)) == (99, 10)
    assert (len(lb), all(x.startswith("piece ") for x in lb)) == (21, True)
    assert sum(x.endswith(" 1") for x in la if x.startswith("piece ")) == 4      # the TSE system-ICD installs
    rc, out = _guarded(STEPD / "checks" / "mkcells_def.py", "--check")
    assert rc == 0, out
    assert "plan: step A 9 rounds, 99 pieces (83 timed cells), 10 frames; step B 1 round, 21 pieces - ok" in out


def test_check_catches_a_cells_file_that_drifted_from_the_plan(tmp_path):
    dst = tmp_path / "defer124"
    for sub in ("checks", "a", "b"):
        shutil.copytree(STEPD / sub, dst / sub, ignore=shutil.ignore_patterns("dryrun", "__pycache__", "READY"))
    rc, out = _guarded(dst / "checks" / "mkcells_def.py", "--check")
    assert rc == 0 and out.count("!!! ") == 0, out              # the copy as it is: the plan
    f = dst / "a" / "cells_a3.json"
    text = f.read_text()
    assert text.count("RETROGL_DEFER=940") == 6
    f.write_text(text.replace("RETROGL_DEFER=940", "RETROGL_DEFER=0", 1))   # a d940 cell run as d0
    rc, out = _guarded(dst / "checks" / "mkcells_def.py", "--check")
    assert rc == 1 and "!!! a/cells_a3.json is not the plan's" in out, out
    f.write_text(text)
    (dst / "b" / "cells_b9.json").write_text("[]\n")                         # a round the plan has not
    rc, out = _guarded(dst / "checks" / "mkcells_def.py", "--check")
    assert rc == 1 and "!!! b/cells_b9.json is in no round of the plan" in out, out


def _cell_env(cell):
    args = cell[4]
    envs = [args[i + 1] for i, x in enumerate(args) if x == "--env"]
    keys = collections.Counter(e.partition("=")[0] for e in envs)
    assert all(n == 1 for n in keys.values()), (cell[0], keys)
    return dict(e.split("=", 1) for e in envs)


def test_every_cell_states_its_arms_switches():
    for step, folder in (("A", STEPD / "a"), ("B", STEPD / "b")):
        for rnd, cells in MK.ROUNDS[step]:
            data = json.loads((folder / f"cells_{rnd}.json").read_text())
            assert [d[0] for d in data] == [c[0] for c in cells], rnd
            for d, (name, key, arm, _dll) in zip(data, cells):
                got = _cell_env(d)
                if step == "A":
                    assert set(got) == ICD_SWITCHES and got == MK.ENV[arm], (rnd, name, got)
                else:
                    assert not ICD_SWITCHES & set(got) and got == MK.b_env(arm, name), (rnd, name, got)
    assert MK.ENV["d940"]["RETROGL_DEFER"] == "940" and MK.ENV["d0"]["RETROGL_DEFER"] == "0"
    assert MK.ENV["d0"]["FX_PROFILE"] == "" and MK.ENV["c0"]["FX_PROFILE"] == "1"
    assert MK.b_env("k0", "q3_16_k0_m2_1") == {"FX_GLIDE_SHADOWFIFO": "2", "FX_GLIDE_SHADOWFIFO_CAP": "0",
                                               "FX_GLIDE_SHADOWFIFO_LOG": "C:\\RETRO_AGENT\\cr\\sf_q3_16_k0_m2_1.log"}
    # the old value: a cell of the 0.1.106 gate states no ICD switch, so its bench line is not any arm's
    old = sorted((EV / "perf_1223" / "icd0106").glob("cells_main_*.json"))
    if not old:
        pytest.skip("SKIPPED LOUDLY: perf_1223/icd0106/cells_main_*.json absent - the old cells were NOT compared")
    cell = json.loads(old[0].read_text())[0]
    assert not ICD_SWITCHES & set(_cell_env(cell))
    line = "v56k_bench.py --host 192.168.1.124 --titles x " + " ".join(cell[4])
    bad = PE.judge(MK.ENV["d940"], PE.planned(line))
    assert len(bad) == 4 and all("is not on the bench line" in b for b in bad), bad


# ------------------------------------------------------------------------------- planenv on real plans


def _plan(step, rnd, cell, out_dir):
    rc, out = _guarded(ROUND_RUNNER, "--host", "192.168.1.124", "--cfg", "5", "--no-reboot",
                       "--stop-on-cell-failure", "--no-shots", "--cell-timeout", "2400",
                       "--cells-file", STEPD / step.lower() / f"cells_{rnd}.json", "--only", cell,
                       "--outdir", out_dir / cell, "--dry-run")
    assert rc == 0 and "GUARD: nothing tried to leave the process (rc 0)" in out, out
    assert sum("v56k_bench.py --host 192.168.1.124 " in ln for ln in out.splitlines()) == 1, out
    return out


def _planenv(tmp_path, step, rnd, cell, text):
    f = tmp_path / f"{rnd}.{cell}.{abs(hash(text)) % 10**8}.plan"
    f.write_text(text)
    return _guarded(STEPD / "checks" / "planenv_def.py", step, rnd, cell, f)


def test_planenv_on_real_plans_and_on_tampered_ones(tmp_path):
    need(ROUND_RUNNER, what="planenv_def.py on the round runner's plans")
    cases = [("A", "a3", "rt16_d940_1", 4), ("A", "a3", "rt16_d0_1", 4), ("A", "a0", "q3_16_c940_1", 4),
             ("A", "a8", "rt16_both_2", 4), ("A", "a7m", "q3_16_L_1", 4), ("B", "b1", "q3_16_m0_1", 2),
             ("B", "b1", "q3_16_k0_m2_1", 3)]
    plans = {}
    for step, rnd, cell, n in cases:
        plans[cell] = _plan(step, rnd, cell, tmp_path / "out")
        rc, out = _planenv(tmp_path, step, rnd, cell, plans[cell])
        assert rc == 0 and f"planenv {rnd}/{cell}: ok - the bench line carries the arm's {n} switch(es)" in out, out
    p = plans["rt16_d940_1"]
    assert p.count("--env RETROGL_DEFER=940 ") == 1
    # the old value: d0's bench line under a d940 cell's name - the two arms the same build, nothing to say so
    rc, out = _planenv(tmp_path, "A", "a3", "rt16_d940_1", plans["rt16_d0_1"])
    assert rc == 1 and "RETROGL_DEFER='0' on the bench line, the arm's is '940'" in out, out
    tampered = {
        "dropped": (p.replace(" --env RETROGL_TEST_WHITE=0", "", 1), "RETROGL_TEST_WHITE=0 is not on the bench line"),
        "doubled": (p.replace("--env RETROGL_DEFER=940 ", "--env RETROGL_DEFER=940 --env RETROGL_DEFER=940 ", 1),
                    "RETROGL_DEFER is on the bench line 2 times"),
        "extra": (p.replace("--env RETROGL_DEFER=940 ", "--env RETROGL_DEFER=940 --env FX_LOD_BIAS=1 ", 1),
                  "FX_LOD_BIAS=1 on the bench line is not one of the arm's switches"),
        "unset": (p.replace("--env FX_PROFILE= ", "--env FX_PROFILE=1 ", 1),
                  "FX_PROFILE='1' on the bench line, the arm's is ''"),
    }
    for what, (text, want) in tampered.items():
        assert text != p, what
        rc, out = _planenv(tmp_path, "A", "a3", "rt16_d940_1", text)
        assert rc == 1 and want in out, (what, out)
    k0 = plans["q3_16_k0_m2_1"].replace("FX_GLIDE_SHADOWFIFO_CAP=0 ", "FX_GLIDE_SHADOWFIFO_CAP=4096 ", 1)
    rc, out = _planenv(tmp_path, "B", "b1", "q3_16_k0_m2_1", k0)
    assert rc == 1 and "FX_GLIDE_SHADOWFIFO_CAP='4096' on the bench line, the arm's is '0'" in out, out
    rc, out = _planenv(tmp_path, "B", "b1", "q3_16_m0_1", plans["q3_16_k0_m2_1"])      # an armed line for m0
    assert rc == 1 and "FX_GLIDE_SHADOWFIFO='2' on the bench line, the arm's is '0'" in out, out
    rc, out = _planenv(tmp_path, "A", "a3", "rt16_d940_99", p)
    assert rc == 2 and "has no such cell" in out, out
    rc, out = _planenv(tmp_path, "A", "a3", "rt16_d940_1", "[11:00:00] AA round cfg 5\n")
    assert rc == 2 and "no v56k_bench.py line" in out, out


# --------------------------------------------------------------------------------------- the ICD pick


def _dll(name, md5):
    for d in (STEPD, Path(os.environ.get("DEFER_ARCHIVE") or Path.home() / ".retro-fleet" / "v5-builds" / "icd0108")):
        f = d / name
        if f.is_file() and hashlib.md5(f.read_bytes()).hexdigest() == md5:
            return f
    pytest.skip(f"SKIPPED LOUDLY: {name} ({md5[:8]}) is neither in {STEPD} nor in the build archive (DLLs are"
                " never committed) - the ICD pick's wrong-DLL refusal was NOT checked")


def test_icdpick_lists_both_steps_and_refuses_the_wrong_dll():
    for step in ("A", "B"):
        rc, out = _guarded(STEPD / "checks" / "icdpick_def.py", "--list", step)
        assert rc == 0 and "ICD PICK: ok - every step stages its DLL with the bench's guard on" in out, out
    c, l = _dll(*DLLS[0]), _dll(*DLLS[1])
    rc, out = _guarded(STEPD / "checks" / "icdpick_def.py", "A", "a3/rt16_d0_1", "C",
                       env={"V56K_CLEANROOM_ICD": str(c)})
    assert rc == 0 and "md5 171734cf  build tag 0.1.108-defer" in out, out
    rc, out = _guarded(STEPD / "checks" / "icdpick_def.py", "A", "a3/rt16_d0_1", "C",
                       env={"V56K_CLEANROOM_ICD": str(l)})
    assert rc == 1 and "want C 171734cf" in out, out


# ---------------------------------------------------------------------------------- defsum's synthetic sets

SETS = [("A", "good", 0, 0, 0, "VALID"), ("A", "faults", 1, 16, 1, "INVALID"), ("A", "answers", 0, 0, 8, "VALID"),
        ("B", "good", 0, 0, 0, "VALID"), ("B", "faults", 1, 11, 0, "INVALID"), ("B", "answers", 0, 0, 2, "VALID")]


@pytest.mark.parametrize("step,name,rc_want,problems,notes,result", SETS,
                         ids=[f"{s}-{n}" for s, n, *_ in SETS])
def test_defsum_on_the_synthetic_sets(tmp_path, step, name, rc_want, problems, notes, result):
    need(PGOSUM, SFSTEP, what=f"defsum.py on the synthetic {step} {name} set")
    src = (STEPD / "checks" / "mksyn_def.py").read_text()
    expected = {k: int(v) for k, v in re.findall(rf"^EXPECTED_([A-Z_]+)_{step} = (\d+)", src, re.M)}
    if name == "faults":       # the counts the dry run takes from mksyn_def.py are the ones pinned here
        assert (expected["FAULT_LINES"], expected["FAULT_NOTES"]) == (problems, notes)
    if name == "answers":
        assert expected["ANSWER_NOTES"] == notes
    rc, out = _guarded(STEPD / "checks" / "mksyn_def.py", step, tmp_path / "syn", name)
    assert rc == 0, out
    rc, out = _guarded(STEPD / "defsum.py", step, tmp_path / "syn", "--glide", GLARG[step])
    lines = out.splitlines()
    got = (rc, sum(ln.startswith("  !!! ") for ln in lines), sum(ln.startswith("  >>> ") for ln in lines))
    assert got == (rc_want, problems, notes), out[-3000:]
    assert any(ln.startswith(f"RESULT: {result}") for ln in lines), out[-2000:]
    assert f"GUARD: nothing tried to leave the process (rc {rc_want})" in out
    # the other value: a faults set must never read VALID, a good or answers set never INVALID
    other = "VALID" if result == "INVALID" else "INVALID"
    assert not any(ln.startswith(f"RESULT: {other}") for ln in lines)
    (tmp_path / "defsum.txt").write_text(out)
    rc, want = _guarded(STEPD / "checks" / "mksyn_def.py", step, "--want", name, tmp_path / "defsum.txt")
    assert rc == 0, want


# ------------------------------------------------------------------------------------------- run_step.sh


def _bash(script, env=None, timeout=60):
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=timeout, env=env)


def _plant(g):
    files = [g / "round_b1" / "q3_16_m0_1" / "ring_cfg5.txt", g / "glidelog" / "maplog_before.txt",
             g / "glidelog" / "maplog_q3_16_m0_1.txt", g / "glidelog" / "maplog.txt.last"]
    for i, f in enumerate(files):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join(f"line {i} {n} grDrawVertexArray\n" for n in range(2000)))
    (g / "glidelog" / "retrogl_q3_16_m0_1.log").write_text("an ICD log stays plain\n")
    return files


def test_keep_rings_keeps_the_rings_and_step_bs_map_logs(tmp_path):
    if not shutil.which("xz"):
        pytest.skip("SKIPPED LOUDLY: no xz here - run_step.sh's keep_rings was NOT checked")
    fn = _func(RUN_STEP, "keep_rings")
    g = tmp_path / "b"
    files = _plant(g)
    r = _bash(f"G={g}\n{fn}\nkeep_rings\nkeep_rings\n")
    assert r.returncode == 0 and "!!!" not in r.stdout + r.stderr, r.stdout + r.stderr
    for f in files:
        x = f.with_name(f.name + ".xz")
        assert f.is_file() and x.is_file(), f
        assert subprocess.run(["xz", "-t", str(x)]).returncode == 0
        assert subprocess.run(["xz", "-dc", str(x)], capture_output=True).stdout == f.read_bytes()
    assert not (g / "glidelog" / "retrogl_q3_16_m0_1.log.xz").exists()
    # the old value: the loop over the rings alone left step B's map logs plain - 1.5 MB each, uncommitted
    old = fn.replace(" $G/glidelog/maplog_*.txt $G/glidelog/maplog.txt.last", "")
    assert old != fn
    g2 = tmp_path / "b_old"
    files2 = _plant(g2)
    assert _bash(f"G={g2}\n{old}\nkeep_rings\n").returncode == 0
    assert [f.with_name(f.name + ".xz").exists() for f in files2] == [True, False, False, False]
    gi = (STEPD / ".gitignore").read_text().split("\n")
    assert {"ring_cfg5.txt", "b/glidelog/maplog_*.txt", "b/glidelog/maplog.txt.last"} <= set(gi)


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


def _run_step(script, step, env):
    return subprocess.run(["bash", str(script)] + ([step] if step else []), capture_output=True, text=True,
                          timeout=60, env=env)


def test_a_real_run_refuses_without_ready(tmp_path):
    for s in ("a", "b"):
        assert not (STEPD / s / "READY").exists(), f"{s}/READY is here: the step is ARMED"
    assert "READY" in (STEPD / ".gitignore").read_text().split("\n")
    env, called = _stub_path(tmp_path)
    for step in ("A", "B"):
        r = _run_step(STEPD / "run_step.sh", step, env)
        assert r.returncode == 1, r.stdout + r.stderr
        assert f"{step.lower()}/READY is missing: step {step} is not armed" in r.stdout, r.stdout + r.stderr
        assert not called.exists(), called.read_text()                    # no tool was started at all
    r = _run_step(STEPD / "run_step.sh", None, env)
    assert r.returncode == 2 and "usage: run_step.sh A|B" in r.stdout
    # the other value: READY opens the check. In a scratch repository holding only run_step.sh and a stand-in
    # for C's DLL (never the step's folder), the same script then goes on to its first tool - the stub md5sum,
    # which answers nothing, so the DLL check refuses and nothing else runs
    sd = tmp_path / "repo" / STEPD.relative_to(TREE)
    (sd / "a").mkdir(parents=True)
    shutil.copy(STEPD / "run_step.sh", sd / "run_step.sh")
    (sd / DLLS[0][0]).write_bytes(b"a stand-in, not a DLL\n")
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True, env=env)
    r = _run_step(sd / "run_step.sh", "A", env)
    assert r.returncode == 1 and "a/READY is missing" in r.stdout and not called.exists(), r.stdout + r.stderr
    (sd / "a" / "READY").write_text("")
    r = _run_step(sd / "run_step.sh", "A", env)
    assert r.returncode == 1 and "READY is missing" not in r.stdout, r.stdout + r.stderr
    assert f"is , not {DLLS[0][1]} - not run" in r.stdout, r.stdout + r.stderr
    assert called.read_text().splitlines() == ["STUB md5sum "], called.read_text()


# --------------------------------------------------------------------------------- the recorded dry runs

DRY = {"A": (109, 99, 10, [("good", "VALID", 0, 0, 0, 12), ("faults", "INVALID", 1, 16, 1, 18),
                           ("answers", "VALID", 0, 0, 8, 13)]),
       "B": (21, 21, 0, [("good", "VALID", 0, 0, 0, 9), ("faults", "INVALID", 1, 11, 0, 12),
                         ("answers", "VALID", 0, 0, 2, 6)])}


@pytest.mark.parametrize("step", ["A", "B"])
def test_the_recorded_dry_run(step):
    f = STEPD / f"dryrun_{step.lower()}.txt"
    if not f.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {f} absent - the recorded dry run was NOT checked")
    t = f.read_text(errors="replace")
    lines = t.splitlines()
    n, planenv, frames, sets = DRY[step]
    assert lines[-1] == "DRY RUN OK"
    assert "DRY RESULT: every step planned and every check passed; nothing talked to the box, no hold was written" in t
    assert f"plan: {n} step(s) - {n - frames} piece(s), {frames} frame(s) (checks/mkcells_def.py --list {step})" in t
    old_frames = 6 if step == "A" else 0                 # the contract's 1 + 1 would have planned 6 frames
    assert (step == "B") or f"piece(s), {old_frames} frame(s)" not in t
    assert f"DRY: the step's {n} steps are icdpick_def.py --list's plan in its order" in t
    ok = re.findall(r"^DRY planenv (\S+): ok - the bench line carries the arm's", t, re.M)
    assert len(ok) == planenv == len(set(ok))
    assert not re.search(r"^!!! DRY", t, re.M)
    for name, res, rc, p, m, w in sets:
        assert (f"DRY: defsum.py on the synthetic {name} set: RESULT: {res}, exit {rc}, {p} problem line(s), {m} answer"
                f" note(s), and the {w} lines mksyn_def.py --want {name} names") in t
    assert "DRY put_back + end_hold on stub tools: ok - 20 cases" in t
    assert "DRY end_hold (the real gatebox.py + deployhold.py, a scratch hold folder): ok" in t
    assert "bench: v56k_bench.py f8fe9477 (the one this step was dry-run with)" in t
    # the preflight ran for real: it found .124 taken (the NV10 S6a waiter) and said a real run would refuse
    assert "DRY: the preflight would REFUSE a real run now" in t and "putback_after_user.py" in t
    assert "start " in t and " - DRY RUN: nothing below talks to the box" in t


def test_md5sums_cover_every_file_and_hold(tmp_path):
    f = STEPD / "MD5SUMS"
    if not f.is_file():
        pytest.skip(f"SKIPPED LOUDLY: {f} absent - the step folder's MD5SUMS was NOT checked")
    entries = [ln.split("  ", 1) for ln in f.read_text().splitlines()]
    assert entries[:3] == [[md5, name] for name, md5 in DLLS]
    listed = {name for _, name in entries[3:]}
    r = subprocess.run(["git", "-C", str(TREE), "ls-files", "--cached", "--others", "--exclude-standard", "--",
                        str(STEPD)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"SKIPPED LOUDLY: {TREE} is not a git work tree - MD5SUMS' coverage was NOT checked")
    rel = STEPD.relative_to(TREE).as_posix() + "/"
    files = {ln[len(rel):] for ln in r.stdout.splitlines() if ln.startswith(rel)}
    assert files - {"MD5SUMS"} == listed, (files ^ listed)
    r = subprocess.run(["md5sum", "-c", "--ignore-missing", "MD5SUMS"], cwd=STEPD, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.count(": OK") >= len(listed), r.stdout + r.stderr
    # the other value: one changed byte fails the check
    work = tmp_path / "defer124"
    shutil.copytree(STEPD, work, ignore=shutil.ignore_patterns("*.dll", "dryrun", "__pycache__"))
    readme = work / "README.md"
    readme.write_bytes(readme.read_bytes().replace(b"NOT RUN", b"NOT RAN", 1))
    r = subprocess.run(["md5sum", "-c", "--ignore-missing", "MD5SUMS"], cwd=work, capture_output=True, text=True)
    assert r.returncode == 1 and "README.md: FAILED" in r.stdout, r.stdout
