"""The NV10 S6 step on .124, ICD 0.1.108-int (clean-room lane, written 2026-12-25):
voodoo-cleanroom/vcr-kmd/evidence/perf_1225/icd0108s6. Design: voodoo-cleanroom/docs/research/doom3-v5/
impl-nv10-design.md section 7 ("The .124 gate (S6)"), arms A-E. NOT RUN ON SILICON: the step was dry-run on the
host only, and it is not armed.

What these tests pin, each against the old or broken value too:
- the plan: cells_s6.json and pieces_s6.txt are mkcells_s6.py's (18 cells: the warm-up, A-E alternating x3, the
  two profiled cells last), every cell carries its arm's RETROGL_NV10, r_renderer and r_skipSpecular; --check
  fails on a cells file that drifted (E run with specular on);
- the DLL: run_step.sh, icdpick_s6.py, d3shots_s6.py and cmp_s6.py name the same FULL md5 and tag, and a
  prefix-only md5 match is refused (d3shots_s6.py's selftest);
- run_step.sh refuses a real run without READY (no stub tool is even started), and no READY is here;
- put_back puts BOTH DoomConfig cvars back (r_skipSpecular is arm E's archived +set), and reads the kernel pair
  after the step;
- the recorded dry run (dryrun.txt) and MD5SUMS (the DLL first, then every committed file).
Nothing here talks to a fleet box: the helpers run under perf_1223/icd0106/checks/guard.py, which fails anything
that tries to open a connection or start a process, and run_step.sh runs only on stub tools.
"""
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
EV = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence"
STEPD = EV / "perf_1225" / "icd0108s6"
GUARD = EV / "perf_1223" / "icd0106" / "checks" / "guard.py"
if not (STEPD / "run_step.sh").is_file() or not GUARD.is_file():
    pytest.skip(f"SKIPPED LOUDLY: {STEPD}/run_step.sh or {GUARD} is absent - the NV10 S6 step was NOT checked",
                allow_module_level=True)
RUN_STEP = (STEPD / "run_step.sh").read_text()
DLL = "opengl32_retail_v0.1.108-int_2a627af5.dll"
MD5 = "2a627af581df26de0f240320f9d9705a"
TAG = "0.1.108-int"
KNOBS = {"A": ("", "arb", "0"), "B": ("flat", "arb", "0"), "C": ("flat", "nv10", "0"),
         "D": ("ratio", "nv10", "0"), "E": ("ratio", "nv10", "1"), "W": ("", "arb", "0"),
         "P": ("flat", "nv10", "0"), "Q": ("ratio", "nv10", "0")}

sys.dont_write_bytecode = True


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _env(extra=None):
    e = {k: v for k, v in os.environ.items()
         if k not in ("V56K_CLEANROOM_ICD", "V56K_CLEANROOM_GLIDE", "V56K_ALLOW_ICD_DOWNGRADE")}
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.update(extra or {})
    return e


def _guarded(*args, env=None, timeout=300):
    r = subprocess.run([sys.executable, str(GUARD), *map(str, args)], cwd=REPO, capture_output=True, text=True,
                       timeout=timeout, env=_env(env))
    return r.returncode, r.stdout + r.stderr


def _func(src, name):
    m = re.search(rf"^{name}\(\) \{{.*?^}}", src, re.S | re.M)
    assert m, name
    return m.group(0)


# ------------------------------------------------------------------------------------------------ the plan


def _knobs(cell):
    args = cell[4]
    env = dict(args[i + 1].split("=", 1) for i, x in enumerate(args) if x == "--env")
    cv = dict(args[i + 1].split("=", 1) for i, x in enumerate(args) if x == "--cvar")
    return env, cv


def test_the_plan_is_the_cells_file():
    pieces = [ln.split() for ln in (STEPD / "pieces_s6.txt").read_text().splitlines() if ln.strip()]
    cells = json.loads((STEPD / "cells_s6.json").read_text())
    assert [c[0] for c in cells] == [p[0] for p in pieces]
    order = [p[0] for p in pieces]
    assert order == (["d3_warm"] + [f"{a}{r}" for r in (1, 2, 3) for a in "abcde"] + ["c_prof", "d_prof"])
    assert len(cells) == 18
    arms = {p[0]: p[1] for p in pieces}
    assert arms["d3_warm"] == "W" and arms["c_prof"] == "P" and arms["d_prof"] == "Q"
    for cell in cells:
        arm = arms[cell[0]]
        env, cv = _knobs(cell)
        nv10, ren, skip = KNOBS[arm]
        assert env.get("RETROGL_NV10") == nv10, cell[0]
        assert cv.get("r_renderer") == ren and cv.get("r_skipSpecular") == skip, cell[0]
        assert ("RETROGL_PROF" in env) == (arm in "PQ"), cell[0]
        assert "--max-run" in cell[4] and cell[4][cell[4].index("--max-run") + 1] == "1800"
        assert cv.get("image_useNormalCompression") == "1"
    prof = {c[0]: _knobs(c)[0]["RETROGL_PROF"] for c in cells if "RETROGL_PROF" in _knobs(c)[0]}
    assert prof == {"c_prof": "C:\\RETRO_AGENT\\cr\\prof_s6_c.txt", "d_prof": "C:\\RETRO_AGENT\\cr\\prof_s6_d.txt"}
    rc, out = _guarded(STEPD / "mkcells_s6.py", "--check")
    assert rc == 0, out


def test_check_catches_a_cells_file_that_drifted(tmp_path):
    work = tmp_path / "icd0108s6"
    shutil.copytree(STEPD, work, ignore=shutil.ignore_patterns("*.dll", "dryrun", "__pycache__", "READY"))
    rc, out = _guarded(work / "mkcells_s6.py", "--check")
    assert rc == 0, out
    f = work / "cells_s6.json"
    text = f.read_text()
    assert text.count("r_skipSpecular=1") == 3
    f.write_text(text.replace("r_skipSpecular=1", "r_skipSpecular=0", 1))     # E with specular on: D twice
    rc, out = _guarded(work / "mkcells_s6.py", "--check")
    assert rc != 0, out


# ---------------------------------------------------------------------------------------------- the DLL


def test_every_tool_names_the_same_full_md5_and_tag():
    assert f"DI_MD5={MD5} DI_TAG={TAG}" in RUN_STEP
    assert f"DI=$PWD/$E/{DLL}" in RUN_STEP
    for name in ("icdpick_s6.py", "d3shots_s6.py", "cmp_s6.py"):
        src = (STEPD / name).read_text()
        assert MD5 in src, name
    # the old value: S6a's DLL (0.1.107-nv10) is named nowhere as the step's own
    assert "0.1.107-nv10_" not in RUN_STEP
    assert "V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD" in RUN_STEP     # only in the dry run's refusal check
    assert not re.search(r"^\s*export V56K_ALLOW_ICD_DOWNGRADE", RUN_STEP, re.M)


def test_the_selftests_pass_under_the_guard(tmp_path):
    for script, want in (("d3shots_s6.py", "SELFTEST ok (0 problem(s); 11 simulated runs)"),
                         ("d3cfg.py", "SELFTEST ok (0 problem(s))"),
                         ("cmp_s6.py", "SELFTEST ok (0 problem(s); a good set and 19 planted faults)")):
        args = ["--selftest"] + (["--work", tmp_path / script] if script != "d3cfg.py" else [])
        rc, out = _guarded(STEPD / script, *args)
        assert rc == 0 and want in out, (script, out[-2000:])


def _archive_dll():
    for d in (STEPD, Path(os.environ.get("S6_ARCHIVE") or Path.home() / ".retro-fleet" / "v5-builds" / "icd0108")):
        f = d / DLL
        if f.is_file() and hashlib.md5(f.read_bytes()).hexdigest() == MD5:
            return f
    pytest.skip(f"SKIPPED LOUDLY: {DLL} is neither in {STEPD} nor in the build archive (DLLs are never committed)"
                " - icdpick_s6.py was NOT run on it")


def test_icdpick_stages_the_dll_with_the_guard_on():
    dll = _archive_dll()
    rc, out = _guarded(STEPD / "icdpick_s6.py", env={"V56K_CLEANROOM_ICD": str(dll)})
    assert rc == 0 and "ICD PICK: ok" in out and "18 pieces" in out, out[-2000:]
    rc, out = _guarded(STEPD / "icdpick_s6.py", env={"V56K_CLEANROOM_ICD": str(dll), "V56K_ALLOW_ICD_DOWNGRADE": "1"})
    assert rc != 0, out[-2000:]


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


def test_a_real_run_refuses_without_ready(tmp_path):
    assert not (STEPD / "READY").exists(), "READY is here: the step is ARMED"
    assert "READY" in (STEPD / ".gitignore").read_text().split("\n")
    env, called = _stub_path(tmp_path)
    r = subprocess.run(["bash", str(STEPD / "run_step.sh")], capture_output=True, text=True, timeout=60, env=env)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "READY is missing: the step is not armed" in r.stdout, r.stdout + r.stderr
    assert not called.exists(), called.read_text()
    # the other value: READY opens the check. A scratch repository holding only run_step.sh: the same script then
    # goes on, finds no DLL and no archive copy, and refuses - still no tool started
    sd = tmp_path / "repo" / STEPD.relative_to(REPO)
    sd.mkdir(parents=True)
    shutil.copy(STEPD / "run_step.sh", sd / "run_step.sh")
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True, env=env)
    r = subprocess.run(["bash", str(sd / "run_step.sh")], capture_output=True, text=True, timeout=60, env=env)
    assert r.returncode == 1 and "READY is missing" in r.stdout and not called.exists(), r.stdout + r.stderr
    (sd / "READY").write_text("")
    r = subprocess.run(["bash", str(sd / "run_step.sh")], capture_output=True, text=True, timeout=60,
                       env={**env, "S6_ARCHIVE": str(tmp_path / "no-archive")})
    assert r.returncode == 1 and "READY is missing" not in r.stdout, r.stdout + r.stderr
    assert f"holds no copy its MD5SUMS names as \"{MD5}  {DLL}\" - not run" in r.stdout, r.stdout + r.stderr
    assert not called.exists(), called.read_text()


def test_put_back_restores_both_cvars_and_reads_the_kernel_pair():
    pb = _func(RUN_STEP, "put_back")
    assert "for cv in r_renderer r_skipSpecular; do" in pb
    assert 'd3cfg.py put "$val" --cvar $cv' in pb
    assert "python3 $KS > $E/kmd_after.txt" in pb and "cmp -s $E/kmd_before.txt $E/kmd_after.txt" in pb
    assert "restore_icd" not in pb or "--icd $D100 --want $ICDW --local" in pb
    # the preflight reads both cvars and refuses when either is unreadable
    assert "d3cfg.py get --cvar r_skipSpecular" in RUN_STEP
    assert 'D3SKIP=$(sed -n' in RUN_STEP
    # the old value (S6a's put_back): only r_renderer, so arm E's archived r_skipSpecular 1 would stay
    old = (EV / "perf_1223" / "icdnv10s6a" / "run_step.sh")
    if old.is_file():
        assert "r_skipSpecular" not in _func(old.read_text(), "put_back")


def test_redact_replaces_every_guid_line(tmp_path):
    fn = _func(RUN_STEP, "redact")
    f = tmp_path / "doom3.log"
    f.write_bytes(b"a\r\nguid set to Abc\\d9\r\nb\r\n")
    r = subprocess.run(["bash", "-c", f"{fn}\nredact {tmp_path}\nredact {tmp_path}\n"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f.read_bytes() == b"a\r\nguid set to <redacted>\r\nb\r\n"


# --------------------------------------------------------------------------------- the recorded dry run


def test_the_recorded_dry_run():
    f = STEPD / "dryrun.txt"
    t = f.read_text(errors="replace")
    lines = t.splitlines()
    assert lines[-1] == "DRY RUN OK"
    assert "DRY RESULT: every step planned and every check passed; nothing talked to the box, no hold was written" in t
    assert ("DRY: the steps run in the plan's order: d3_warm a1 b1 c1 d1 e1 a2 b2 c2 d2 e2 a3 b3 c3 d3 e3"
            " shots:a shots:c shots:d c_prof d_prof") in t
    assert len(re.findall(r"^DRY piece \S+ plan .*: ok - 1 bench run = 1 cell, nothing left the process$", t, re.M)) == 18
    assert "DRY put_back + end_hold on stub tools: ok - 17 cases" in t
    assert "DRY end_hold (the real gatebox.py + deployhold.py, a scratch hold folder): ok" in t
    assert "DRY redact_all on planted DOOM 3 logs" in t and ": ok - every guid line replaced" in t
    assert "SELFTEST ok (0 problem(s); a good set and 19 planted faults)" in t
    assert "--cvar r_skipSpecular=1" in t
    assert not re.search(r"^!!! DRY", t, re.M)
    assert "guid set to" not in t.replace("guid set to <redacted>", "").replace("'guid set to'", "")


def test_md5sums_cover_every_file(tmp_path):
    entries = [ln.split("  ", 1) for ln in (STEPD / "MD5SUMS").read_text().splitlines()]
    assert entries[0] == [MD5, DLL]
    listed = {name for _, name in entries[1:]}
    r = subprocess.run(["git", "-C", str(REPO), "ls-files", "--cached", "--others", "--exclude-standard", "--",
                        str(STEPD)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"SKIPPED LOUDLY: {REPO} is not a git work tree - MD5SUMS' coverage was NOT checked")
    rel = STEPD.relative_to(REPO).as_posix() + "/"
    files = {ln[len(rel):] for ln in r.stdout.splitlines() if ln.startswith(rel)}
    assert files - {"MD5SUMS"} == listed, (files ^ listed)
    r = subprocess.run(["md5sum", "-c", "--ignore-missing", "MD5SUMS"], cwd=STEPD, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.count(": OK") >= len(listed), r.stdout + r.stderr
    work = tmp_path / "icd0108s6"
    shutil.copytree(STEPD, work, ignore=shutil.ignore_patterns("*.dll", "dryrun", "__pycache__"))
    readme = work / "README.md"
    readme.write_bytes(readme.read_bytes().replace(b"NOT RUN", b"NOT RAN", 1))
    r = subprocess.run(["md5sum", "-c", "--ignore-missing", "MD5SUMS"], cwd=work, capture_output=True, text=True)
    assert r.returncode == 1 and "README.md: FAILED" in r.stdout, r.stdout
