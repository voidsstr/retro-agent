"""The asm-vs-C h5 Glide A/B on .124: run_ab.sh and ab_check.py
(voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/, clean-room lane).

Written 2026-12-16 for the review of the asm A/B (3 majors): the first
run_ab.sh ignored v56k_aa_round.py's exit status and went on to launch Quake
III and II fullscreen (v56k_shots --no-reboot) on a board the round had just
refused to touch, and nothing checked FX_GLIDE_NO_CPU_EXTENSIONS, which
hwcGetenv also reads from the Glide registry key - a value left there turns
every asm cell into plain x86. No hardware here; pinned:

  1. run_ab.sh, run with a stub interpreter (PYTHON=) that records every call
     and fails the step named: the first failing step STOPS the script with a
     non-zero status, so after a refused or broken round nothing else runs -
     no profile fetch, no shots, no STAGE_OK - and the DOOM 3 stage refuses
     without SUPERVISED=1 and a passed quake stage;
  2. ab_check.py against a fake agent: preflight refuses on a switch value
     Glide would read (the key getRegPath() picks: REGREAD answers TEXT, status
     0, for HKLM\\...\\3dfxvs\\Device0 - the first draft tested status 1 and so
     always picked the banshee key), on a persisted-environment value, on a
     system32 Glide that is not 0fa2da0a, on a stray game-local glide3x.dll;
     `commands` prints exactly what is sent, and every command is read-only;
  3. the pure decisions: atol as GLIDE_GETENV applies it, the "cpu:" lines,
     the per-cell checks (fps, Glide md5, the demo's frame count), SUSPECT
     gains, the profile breakdown, the frame comparison;
  4. the cells files: a fair pairing, a warm-up first per title, the plain-x86
     switch only on asm cells, RETRO_GLIDE_MAPLOG where the lane does not set it.

Second review (same day), pinned here too: the round must STOP after a failed
cell (run_ab.sh passes --stop-on-cell-failure; v56k_aa_round's own behaviour is
tests/python/test_v56k_aa_round_stop.py), the ICD files the round would
overwrite are checked before and after, a stage starts from an empty
directory, STAGE_OK names the host/DLL/ICD the doom3 stage must match, the
plain-x86 cells run last, and a fetched profile must be this round's.
"""
import asyncio
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
EVID = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1216" / "asmglide"
RUN_AB = EVID / "run_ab.sh"


def _ab():
    spec = importlib.util.spec_from_file_location("ab_check", EVID / "ab_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _ab()


# --- 1. run_ab.sh stops at the first failed step --------------------------------
FAKE_PY = r'''#!/bin/bash
# stub interpreter for run_ab.sh: record the call, answer with FAKE_RC_<step>
echo "$*" >> "$FAKE_LOG"
script=$(basename "$1")
case "$script" in
  ab_check.py) key="ab_check_$2" ;;
  *) key="${script%.py}" ;;
esac
var="FAKE_RC_$key"
[ "$key" = ab_check_commands ] && echo 'REGREAD HKLM "SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"'
exit "${!var:-0}"
'''


def _run_ab(tmp_path, stage="quake", rcs=None, extra_env=None):
    """run_ab.sh with the stub interpreter; returns (exit status, [called step], output)"""
    stub = tmp_path / "fakepy"
    stub.write_text(FAKE_PY)
    stub.chmod(0o755)
    log = tmp_path / "calls.log"
    log.write_text("")
    env = {k: v for k, v in os.environ.items() if not k.startswith("FAKE_RC_")}
    env.update({"PYTHON": str(stub), "FAKE_LOG": str(log), "OUTROOT": str(tmp_path / "out"),
                "HOST": "192.0.2.1",                       # TEST-NET: nothing real is ever addressed
                "ICD": str(EVID / "glide3x_h5.dll")})      # any existing file: the stub never reads it
    env.pop("SUPERVISED", None)
    for k, v in (rcs or {}).items():
        env[f"FAKE_RC_{k}"] = str(v)
    env.update(extra_env or {})
    r = subprocess.run(["bash", str(RUN_AB), stage], cwd=str(REPO), env=env,
                       capture_output=True, text=True, timeout=120)
    steps = []
    for ln in log.read_text().splitlines():
        parts = ln.split()
        name = Path(parts[0]).name
        steps.append(f"{name} {parts[1]}" if name == "ab_check.py" else name)
    return r.returncode, steps, r.stdout + r.stderr


@pytest.fixture(autouse=False)
def _need_bash_md5sum():
    if shutil.which("bash") is None or shutil.which("md5sum") is None:
        pytest.skip("bash/md5sum absent - run_ab.sh NOT exercised")


QUAKE_ALL = ["ab_check.py commands", "ab_check.py preflight", "v56k_aa_round.py", "ab_check.py post",
             "ab_check.py report", "icdprof.py", "icdprof.py", "v56k_shots.py", "v56k_shots.py",
             "ab_check.py post", "ab_check.py report"]


ICD_FILE = EVID / "glide3x_h5.dll"                 # _run_ab's ICD: any existing file


def _md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def _stage_ok(path, **over):
    """a quake STAGE_OK as run_ab.sh writes it for _run_ab's host, DLL and ICD"""
    kv = {"stage": "quake", "host": "192.0.2.1", "asm_glide_md5": _md5(EVID / "glide3x_h5_x86.dll"),
          "icd": str(ICD_FILE), "icd_md5": _md5(ICD_FILE), "when": "2026-12-16T00:00:00+00:00"}
    kv.update(over)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{k}={v}\n" for k, v in kv.items()))


def test_run_ab_quake_runs_every_step_in_order_when_all_pass(tmp_path, _need_bash_md5sum):
    rc, steps, out = _run_ab(tmp_path)
    assert rc == 0, out
    assert steps == QUAKE_ALL, steps
    ok = (tmp_path / "out" / "ab_quake" / "STAGE_OK").read_text().splitlines()
    calls = (tmp_path / "calls.log").read_text()
    round_line = next(ln for ln in calls.splitlines() if "v56k_aa_round.py" in ln)
    for want in ("--cfg 5", "--no-shots", "cells_ab_quake.json", "--host 192.0.2.1",
                 "--stop-on-cell-failure"):           # a failed cell stops the round itself (review 2)
        assert want in round_line, round_line
    assert calls.count("--top 200") == 2                      # the profile lists the rarer Glide routines too
    # every box check knows the ICD the round stages and the cells' profile paths
    for ln in calls.splitlines():
        if " preflight " in f" {ln} " or " post " in f" {ln} ":
            assert f"--icd {ICD_FILE}" in ln and "--cells " in ln, ln
            assert "--allow-icd-restage" not in ln, ln
    # STAGE_OK names what passed: the doom3 stage compares all three
    assert "host=192.0.2.1" in ok and "stage=quake" in ok, ok
    assert f"asm_glide_md5={_md5(EVID / 'glide3x_h5_x86.dll')}" in ok, ok
    assert f"icd_md5={_md5(ICD_FILE)}" in ok, ok


def test_run_ab_allow_icd_restage_reaches_the_preflight_only(tmp_path, _need_bash_md5sum):
    rc, steps, out = _run_ab(tmp_path, extra_env={"ALLOW_ICD_RESTAGE": "1"})
    assert rc == 0, out
    lines = (tmp_path / "calls.log").read_text().splitlines()
    assert [ln for ln in lines if "--allow-icd-restage" in ln] == [ln for ln in lines if " preflight " in ln]


@pytest.mark.parametrize("round_rc", [4, 6, 7, 10, 1])
def test_run_ab_stops_after_a_failed_round_and_touches_nothing_else(tmp_path, _need_bash_md5sum, round_rc):
    """4 = the round's preflight refused (a Glide program running, SliAALive=1, ...),
    6 = the agent stopped answering, 7 = an AA session never ended, 10 = a CELL
    failed (v56k_bench exit 4 = THE BOARD IS WEDGED, a timeout, no fps): in every
    case NOTHING may launch afterwards - above all not v56k_shots --no-reboot."""
    rc, steps, out = _run_ab(tmp_path, rcs={"v56k_aa_round": round_rc})
    assert rc == round_rc, out
    assert steps == QUAKE_ALL[:3], steps
    assert "STOPPING" in out and "Safe-reboot" in out
    assert not (tmp_path / "out" / "ab_quake" / "STAGE_OK").exists()


def test_run_ab_starts_each_attempt_from_an_empty_directory(tmp_path, _need_bash_md5sum):
    """review 2: a re-run reused OUT - v56k_bench appends to results.csv and a failed
    capture leaves the last attempt's PNG, so the report compared this attempt's C
    frame with an earlier attempt's asm frame and passed. The earlier attempt is
    moved aside, whole, and the new run starts empty."""
    out = tmp_path / "out" / "ab_quake"
    rc, _, log = _run_ab(tmp_path, rcs={"ab_check_report": 3})       # attempt 1 stops at a SUSPECT
    assert rc != 0, log
    (out / "shots_allours").mkdir(parents=True)
    (out / "shots_allours" / "q3_640.png").write_bytes(b"attempt 1's frame")
    (out / "q3_c_640").mkdir()
    (out / "q3_c_640" / "results.csv").write_text("attempt 1 row\n")
    rc, steps, log = _run_ab(tmp_path)
    assert rc == 0 and steps == QUAKE_ALL, log
    assert not (out / "shots_allours").exists() and not (out / "q3_c_640").exists()
    prev = sorted(p for p in out.parent.iterdir() if p.name.startswith("ab_quake.prev-"))
    assert len(prev) == 1 and (prev[0] / "shots_allours" / "q3_640.png").read_bytes() == b"attempt 1's frame"
    assert "moved aside" in log
    assert ":" not in prev[0].name                       # a Windows-safe name (test_repo_paths_windows_safe)


@pytest.mark.parametrize("step,rc_in,stopped_after", [
    ("ab_check_commands", 1, 1),
    ("ab_check_preflight", 2, 2),
    ("ab_check_post", 1, 4),
    ("ab_check_report", 1, 5),
    ("ab_check_report", 3, 5),             # SUSPECT stops too: look before believing
    ("icdprof", 1, 6),
    ("v56k_shots", 1, 8),
])
def test_run_ab_stops_at_the_first_failed_check(tmp_path, _need_bash_md5sum, step, rc_in, stopped_after):
    rc, steps, out = _run_ab(tmp_path, rcs={step: rc_in})
    assert rc != 0, out
    assert steps == QUAKE_ALL[:stopped_after], (steps, out)
    assert "v56k_aa_round.py" not in steps or "ab_check.py preflight" in steps
    assert not (tmp_path / "out" / "ab_quake" / "STAGE_OK").exists()


def test_run_ab_doom3_stage_needs_supervision_and_a_passed_quake_stage(tmp_path, _need_bash_md5sum):
    rc, steps, out = _run_ab(tmp_path, stage="doom3")
    assert rc != 0 and steps == [] and "SUPERVISED=1" in out
    rc, steps, out = _run_ab(tmp_path, stage="doom3", extra_env={"SUPERVISED": "1"})
    assert rc != 0 and steps == [] and "quake stage has not passed" in out
    ok = tmp_path / "out" / "ab_quake" / "STAGE_OK"
    # review 2: STAGE_OK was a bare timestamp - a pass with another DLL, ICD or host unlocked
    # the first DOOM 3 run on an asm Glide. Each must match exactly.
    for field, other in (("host", "192.0.2.99"), ("asm_glide_md5", "0" * 32), ("icd_md5", "f" * 32)):
        _stage_ok(ok, **{field: other})
        rc, steps, out = _run_ab(tmp_path, stage="doom3", extra_env={"SUPERVISED": "1"})
        assert rc != 0 and steps == [] and f"not {field}=" in out and "re-run the quake stage" in out, (field, out)
    ok.write_text("x\n")                                       # the old timestamp-only file
    rc, steps, out = _run_ab(tmp_path, stage="doom3", extra_env={"SUPERVISED": "1"})
    assert rc != 0 and steps == [] and "no host" in out, out
    _stage_ok(ok)
    rc, steps, out = _run_ab(tmp_path, stage="doom3", extra_env={"SUPERVISED": "1"})
    assert rc == 0, out
    assert steps == ["ab_check.py commands", "ab_check.py preflight", "v56k_aa_round.py",
                     "ab_check.py post", "ab_check.py report"], steps
    calls = (tmp_path / "calls.log").read_text()
    assert "cells_ab_doom3.json" in calls and "--games doom3v5" in calls
    assert (tmp_path / "out" / "ab_doom3" / "STAGE_OK").is_file()


def test_run_ab_refuses_dlls_that_are_not_the_ones_described(tmp_path, _need_bash_md5sum):
    """MD5SUMS is checked before anything runs - and it names the README's builds"""
    sums = dict(reversed(ln.split()) for ln in (EVID / "MD5SUMS").read_text().splitlines() if ln.strip())
    readme = (EVID / "README.md").read_text()
    assert set(sums) == {"glide3x_h5_x86.dll", "glide3x_h5.dll"}
    for name, md5 in sums.items():
        assert hashlib.md5((EVID / name).read_bytes()).hexdigest() == md5, name
        assert md5 in readme, name
    assert "md5sum -c --quiet MD5SUMS" in RUN_AB.read_text()
    assert AB.hashlib.md5(AB.ASM_DLL.read_bytes()).hexdigest() == sums["glide3x_h5_x86.dll"]


# --- 2. ab_check.py against a fake agent ------------------------------------------
OK_TEXT, OK_BIN, ERR = AB.RESP_OK_TEXT, AB.RESP_OK_BINARY, AB.RESP_ERROR
FAKE_SYS32 = b"MZ fake system32 glide3x.dll"


def _regread(path, values=(), subkeys=()):
    return (OK_TEXT, json.dumps({"root": "HKLM", "path": path, "subkeys": list(subkeys),
                                 "values": [{"name": n, "type": t, "data": d} for n, t, d in values]}).encode())


class FakeBox:
    """answers agent commands from a table; anything else as the agent answers a
    missing key/file; records what was sent"""

    def __init__(self, answers):
        self.answers, self.sent = answers, []

    async def cmd(self, c, timeout=90):
        self.sent.append(c)
        return self.answers.get(c, (ERR, b"Cannot open key: error 2"))

    async def text(self, c, timeout=90):
        st, d = await self.cmd(c, timeout)
        return d.decode("latin-1", "replace")

    async def download(self, path):
        st, d = await self.cmd(f"DOWNLOAD {path}", 180)
        return d if st == OK_BIN else None


FAKE_ICD = b"MZ fake ICD build [voodoo-cleanroom 0.1.93]"


def _clean_box(device0=True, maplog=b"old line\n", games=("quake3", "quake2"), icd=FAKE_ICD):
    a = {}
    if device0:
        a[AB.regread_cmd("HKLM", AB.KEY_3DFXVS_DEV)] = _regread(AB.KEY_3DFXVS_DEV, subkeys=("glide",))
    a[AB.regread_cmd("HKLM", AB.KEY_3DFXVS)] = _regread(AB.KEY_3DFXVS, values=[("FX_GLIDE_TRACE", "REG_SZ", "0")])
    a[f"EXEC cmd /c set {AB.SWITCH}"] = (OK_TEXT, f"Environment variable {AB.SWITCH} not defined\r\n".encode())
    a[f"DOWNLOAD {AB.SYSTEM32_GLIDE}"] = (OK_BIN, FAKE_SYS32)
    for g in games:
        a[f"DIRLIST {AB.GAME_DIRS[g]}"] = (OK_TEXT, json.dumps(
            [{"name": "quake3.exe" if g == "quake3" else "quake2.exe", "is_dir": False, "size": 1}]).encode())
    a[f"DOWNLOAD {AB.MAPLOG}"] = (OK_BIN, maplog)
    for g in games:                                   # the box already runs the ICD the round is given
        a[f"DOWNLOAD {AB.ICD_PATHS[g]}"] = (OK_BIN, icd)
    return a


@pytest.fixture
def deployed_is_fake(monkeypatch):
    monkeypatch.setattr(AB, "DEPLOYED_C_MD5", hashlib.md5(FAKE_SYS32).hexdigest())


QUAKE_CELLS = str(EVID / "cells_ab_quake.json")


def _icd_file(tmp_path, data=FAKE_ICD):
    f = tmp_path / "icd_under_test.dll"
    f.write_bytes(data)
    return str(f)


def _preflight(tmp_path, answers, games="quake3,quake2", extra=()):
    box = FakeBox(answers)
    rc = AB.main(["preflight", "--host", "192.0.2.1", "--out", str(tmp_path), "--games", games,
                  "--icd", _icd_file(tmp_path), "--cells", QUAKE_CELLS, *extra], box=box)
    return rc, box, json.loads((tmp_path / "preflight.json").read_text())


def test_preflight_passes_a_clean_box_and_sends_exactly_the_printed_commands(tmp_path, deployed_is_fake, capsys):
    rc, box, state = _preflight(tmp_path, _clean_box())
    assert rc == 0, state
    assert state["glide_key"] == AB.KEY_3DFXVS and state["problems"] == []
    assert (tmp_path / "maplog_before.size").read_text() == str(len(b"old line\n"))
    capsys.readouterr()
    assert AB.main(["commands", "--games", "quake3,quake2", "--cells", QUAKE_CELLS]) == 0
    printed = [ln for ln in capsys.readouterr().out.splitlines() if ln and not ln.startswith("#")]
    assert printed == box.sent                       # what the lead is shown is what is sent
    for c in printed:                                # and none of it writes anything
        assert c.split()[0] in ("REGREAD", "DIRLIST", "DOWNLOAD") or c == f"EXEC cmd /c set {AB.SWITCH}", c
    assert any(c.startswith('REGREAD HKLM "SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment"')
               for c in printed)                     # quoted: the path has a space
    # review 2: the lanes' ICD files and the profiled cells' RETROGL_PROF files are read too
    for g in ("quake3", "quake2"):
        assert f"DOWNLOAD {AB.ICD_PATHS[g]}" in printed, g
    assert {f"DOWNLOAD {p}" for p in AB.profile_paths(AB.load_cells(QUAKE_CELLS)).values()} <= set(printed)
    assert state["icd_on_box"] == {"quake3": state["icd_md5"], "quake2": state["icd_md5"]}
    assert set(state["profiles_before"].values()) == {None}             # none on this box yet


def test_preflight_refuses_the_switch_in_the_glide_key_device0_decides(tmp_path, deployed_is_fake):
    """HKLM\\...\\3dfxvs\\Device0 exists (REGREAD answers TEXT, status 0): the 3dfxvs key
    is the one Glide reads, so a "1" there refuses. (The first draft tested status
    1 for Device0, chose the banshee key and only WARNED here.)"""
    a = _clean_box()
    a[AB.regread_cmd("HKLM", AB.KEY_3DFXVS)] = _regread(AB.KEY_3DFXVS, values=[(AB.SWITCH, "REG_SZ", "1")])
    rc, _, state = _preflight(tmp_path, a)
    assert rc == 2 and state["glide_key"] == AB.KEY_3DFXVS
    assert any(AB.SWITCH in p and "plain x86" in p for p in state["problems"]), state
    # without Device0 Glide reads the banshee key: the same value is not read
    a = _clean_box(device0=False)
    a[AB.regread_cmd("HKLM", AB.KEY_3DFXVS)] = _regread(AB.KEY_3DFXVS, values=[(AB.SWITCH, "REG_SZ", "1")])
    rc, _, state = _preflight(tmp_path, a)
    assert rc == 0 and state["glide_key"] == AB.KEY_BANSHEE
    assert any("not the key Glide reads" in w for w in state["warnings"]), state
    a[AB.regread_cmd("HKCU", AB.KEY_BANSHEE)] = _regread(AB.KEY_BANSHEE, values=[(AB.SWITCH, "REG_SZ", " 7")])
    rc, _, state = _preflight(tmp_path, a)
    assert rc == 2, state                            # HKCU's banshee value is read, and atol(" 7") = 7


@pytest.mark.parametrize("hive,key", AB.ENV_KEYS)
def test_preflight_refuses_the_switch_in_the_persisted_environment(tmp_path, deployed_is_fake, hive, key):
    """the round reboots: every cell inherits the persisted environment, which
    hwcGetenv reads BEFORE any registry key"""
    a = _clean_box()
    a[AB.regread_cmd(hive, key)] = _regread(key, values=[(AB.SWITCH, "REG_SZ", "1")])
    rc, _, state = _preflight(tmp_path, a)
    assert rc == 2 and any("inherits it" in p for p in state["problems"]), state


def test_preflight_refuses_the_switch_in_the_agents_environment(tmp_path, deployed_is_fake):
    a = _clean_box()
    a[f"EXEC cmd /c set {AB.SWITCH}"] = (OK_TEXT, f"{AB.SWITCH}=1\r\n".encode())
    rc, _, state = _preflight(tmp_path, a)
    assert rc == 2 and any("agent's environment" in p for p in state["problems"]), state


def test_preflight_refuses_a_foreign_system32_glide_and_a_stray_game_local_one(tmp_path, deployed_is_fake):
    a = _clean_box()
    a[f"DOWNLOAD {AB.SYSTEM32_GLIDE}"] = (OK_BIN, b"another glide")
    a[f"DIRLIST {AB.GAME_DIRS['quake2']}"] = (OK_TEXT, json.dumps(
        [{"name": "quake2.exe"}, {"name": "GLIDE3X.DLL"}]).encode())
    rc, _, state = _preflight(tmp_path, a)
    assert rc == 2
    assert any("not the deployed C build" in p for p in state["problems"])
    assert any("Quake2Complete\\glide3x.dll exists" in p for p in state["problems"])


def test_preflight_warns_when_a_game_directory_lists_nothing(tmp_path, deployed_is_fake):
    a = _clean_box()
    a[f"DIRLIST {AB.GAME_DIRS['quake3']}"] = (OK_TEXT, b"[]")      # the agent's answer for a missing path
    rc, _, state = _preflight(tmp_path, a)
    assert rc == 0 and any("listed nothing" in w for w in state["warnings"]), state


def _post(tmp_path, answers, games="quake3,quake2"):
    return AB.main(["post", "--host", "192.0.2.1", "--out", str(tmp_path), "--games", games,
                    "--icd", _icd_file(tmp_path), "--cells", QUAKE_CELLS], box=FakeBox(answers))


def test_post_keeps_this_rounds_maplog_and_flags_leftovers(tmp_path, deployed_is_fake):
    cpu = ("cpu: pid=1234 AuthenticAMD family 6 model 8 stepping 1 features=0x3b os_support=0x3b -> "
           "triangles 3DNow!, triangle arrays 3DNow!, strips/fans 3DNow!, texture downloads 3DNow!+MMX, "
           "LFB copies MMX\n")
    _preflight(tmp_path, _clean_box())
    a = _clean_box(maplog=b"old line\n" + cpu.encode())
    assert _post(tmp_path, a) == 0                   # a clean round
    a[f"DIRLIST {AB.GAME_DIRS['quake3']}"] = (OK_TEXT, json.dumps([{"name": "glide3x.dll"}]).encode())
    assert _post(tmp_path, a) == 1                   # the staged Glide was left behind
    assert (tmp_path / "maplog_ab.txt").read_text() == cpu
    assert len(AB.parse_cpu_lines(cpu)) == 1


# --- review 2: the ICD the round would overwrite -------------------------------------
@pytest.mark.parametrize("games,path", [("quake3,quake2", "quake2"), ("doom3v5", "doom3v5")])
def test_preflight_refuses_an_icd_the_round_would_overwrite(tmp_path, deployed_is_fake, games, path):
    """v56k_bench stages V56K_CLEANROOM_ICD over each lane's ICD whenever the md5
    differs - Quake II/III's game-local retrogl.dll, DOOM 3's system32\\retroicd.dll
    (every OpenGL title's) - and its downgrade guard cannot tell 0.1.93 r1 from r10.
    So a box file that is not the given ICD refuses; ALLOW_ICD_RESTAGE turns it
    into a warning; an ABSENT file is refused the same way."""
    gl = tuple(games.split(","))
    a = _clean_box(games=gl)
    a[f"DOWNLOAD {AB.ICD_PATHS[path]}"] = (OK_BIN, b"MZ another 0.1.93 build [voodoo-cleanroom 0.1.93]")
    rc, box, state = _preflight(tmp_path, a, games=games)
    assert rc == 2 and any(AB.ICD_PATHS[path] in p and "OVERWRITE" in p for p in state["problems"]), state
    assert f"DOWNLOAD {AB.ICD_PATHS[path]}" in box.sent
    if path == "doom3v5":
        assert AB.ICD_PATHS[path] == r"C:\WINDOWS\system32\retroicd.dll"
    rc, _, state = _preflight(tmp_path, a, games=games, extra=("--allow-icd-restage",))
    assert rc == 0 and any(AB.ICD_PATHS[path] in w for w in state["warnings"]), state
    del a[f"DOWNLOAD {AB.ICD_PATHS[path]}"]          # absent: the agent's error answer
    rc, _, state = _preflight(tmp_path, a, games=games)
    assert rc == 2 and any("ABSENT" in p for p in state["problems"]), state


def test_post_requires_every_lane_to_hold_the_given_icd(tmp_path, deployed_is_fake):
    _preflight(tmp_path, _clean_box())
    a = _clean_box()
    a[f"DOWNLOAD {AB.ICD_PATHS['quake3']}"] = (OK_BIN, b"MZ something else")
    assert _post(tmp_path, a) == 1
    post = json.loads((tmp_path / "post.json").read_text())
    assert any("after the round" in p and AB.ICD_PATHS["quake3"] in p for p in post["problems"]), post


def test_the_icd_paths_are_where_the_lanes_stage_it():
    """the lanes ab_check reads are the lanes v56k_bench writes"""
    bench = (REPO / "scripts" / "benchmarks" / "v56k_bench.py").read_text()
    assert 'dest = rf"{self.root}\\{self.icd_name}.dll"' in bench and 'icd_name = "retrogl"' in bench
    assert 'SYSTEM_ICD_DLL = r"C:\\WINDOWS\\system32\\retroicd.dll"' in bench
    assert "return await RTCWCleanroom.stage_icd(self, box)" in bench          # Doom3Cleanroom
    assert AB.ICD_PATHS == {"quake3": AB.GAME_DIRS["quake3"] + "\\retrogl.dll",
                            "quake2": AB.GAME_DIRS["quake2"] + "\\retrogl.dll",
                            "doom3v5": r"C:\WINDOWS\system32\retroicd.dll"}


# --- 3. the pure decisions ------------------------------------------------------------
@pytest.mark.parametrize("text,value", [("1", 1), ("0", 0), (" 1", 1), ("0x1", 0), ("+3", 3), ("-1", -1),
                                        ("", 0), ("yes", 0), ("12abc", 12), ("\t\n 2", 2)])
def test_atol_is_glide_getenvs(text, value):
    assert AB.atol(text) == value


def test_regread_ok_wants_text_status_and_a_json_object():
    assert AB.regread_ok(OK_TEXT, b'{"root": "HKLM", "values": []}')
    assert not AB.regread_ok(OK_BIN, b'{"root": "HKLM", "values": []}')   # the first draft's test
    assert not AB.regread_ok(ERR, b"Cannot open key: error 2")
    assert not AB.regread_ok(OK_TEXT, b"[]")


def test_switch_findings_follow_hwcgetenv():
    k3, kb = ("HKLM", AB.KEY_3DFXVS), ("HKCU", AB.KEY_3DFXVS)
    v = lambda val, typ="REG_SZ": json.dumps({"values": [{"name": AB.SWITCH, "type": typ, "data": val}]})
    # HKCU's REG_SZ is read before HKLM's: an HKCU "0" hides an HKLM "1"
    p, w = AB.switch_findings({kb: v("0"), k3: v("1")}, True)
    assert p == [] and any("shadowed" in x for x in w)
    # REG_DWORD is ignored by hwcGetenv
    p, w = AB.switch_findings({k3: v(1, "REG_DWORD")}, True)
    assert p == [] and any("REG_SZ only" in x for x in w)
    # the name is case-insensitive in the registry
    low = json.dumps({"values": [{"name": AB.SWITCH.lower(), "type": "REG_SZ", "data": "1"}]})
    assert AB.switch_findings({k3: low}, True)[0]
    assert AB.switch_findings({}, True) == ([], [])


def test_agent_env_value():
    assert AB.agent_env_value(f"{AB.SWITCH}=1\r\n") == "1"
    assert AB.agent_env_value(f"{AB.SWITCH}_OTHER=1\r\n") is None
    assert AB.agent_env_value(f"Environment variable {AB.SWITCH} not defined\r\n") is None


def test_new_maplog():
    assert AB.new_maplog(4, b"abcdefg") == (b"efg", "")
    assert AB.new_maplog(None, b"abc")[0] == b"abc"
    assert AB.new_maplog(10, b"abc")[0] == b"abc"


AUTO = ("cpu: pid=1 AuthenticAMD family 6 model 8 stepping 1 features=0x3b os_support=0x3b -> triangles 3DNow!, "
        "triangle arrays 3DNow!, strips/fans 3DNow!, texture downloads 3DNow!+MMX, LFB copies MMX")
NOEXT = ("cpu: pid=2 AuthenticAMD family 6 model 8 stepping 1 features=0x0 os_support=0x0 FX_GLIDE_NO_CPU_EXTENSIONS "
         "(no MMX/3DNow!/SSE routine) -> triangles x86 asm, triangle arrays C, strips/fans x86 asm, "
         "texture downloads C, LFB copies x87")


def test_cpu_lines_are_checked_per_launch():
    lines = AB.parse_cpu_lines(AUTO + "\n" + NOEXT + "\nmap: something else\n")
    assert len(lines) == 2 and lines[1]["noext"]
    assert AB.check_cpu_lines(lines, 1, 1) == []
    assert AB.check_cpu_lines(lines, 2, 1)           # a missing 3DNow! line
    assert AB.check_cpu_lines(lines, 1, 2)           # a missing plain-x86 line
    sse = AB.parse_cpu_lines(AUTO.replace("triangles 3DNow!", "triangles SSE"))
    assert any("not the 3DNow! routines" in p for p in AB.check_cpu_lines(sse, 1, 0))
    assert any("not all 3DNow!" in p for p in AB.check_cpu_lines(AB.parse_cpu_lines(NOEXT), 0, 0))


def _cells():
    return AB.load_cells(EVID / "cells_ab_quake.json")


def test_analyze_pairs_the_arms_and_flags_what_does_not_hold():
    cells = _cells()
    asm_md5 = "a" * 32
    fps = {c[0]: 100.0 for c in cells}
    md5s = {c[0]: [AB.DEPLOYED_C_MD5 if c[1].endswith(":retrogl") else asm_md5] for c in cells}
    frames = {c[0]: ["1260" if c[1].startswith("quake3") else "688"] for c in cells}
    lines, problems, suspects = AB.analyze(cells, fps, md5s, asm_md5, frames=frames)
    assert problems == [] and suspects == [], (problems, suspects)
    assert "quake3: every cell played 1260 frames" in lines
    # a failed cell, a wrong Glide, a cut-short demo
    bad_fps = dict(fps, q3_x86_640=None)
    assert any("q3_x86_640: no fps" in p for p in AB.analyze(cells, bad_fps, md5s, asm_md5, frames=frames)[1])
    bad_md5 = dict(md5s, q2_c_640=[asm_md5])
    assert any("q2_c_640: glide3x_md5" in p for p in AB.analyze(cells, fps, bad_md5, asm_md5, frames=frames)[1])
    bad_fr = dict(frames, q2_x86_640_b=["400"])
    p = AB.analyze(cells, fps, md5s, asm_md5, frames=bad_fr)[1]
    assert any("quake2: the cells played different numbers of frames" in x and "q2_x86_640_b" in x for x in p), p
    # an asm cell far ahead of its C pair is SUSPECT (a lost context reads as a speed-up)
    fast = dict(fps, q3_x86_640=110.0)
    assert any("q3_x86_640" in s and "SUSPECT" in s for s in AB.analyze(cells, fast, md5s, asm_md5, frames=frames)[2])


PROF_C = """top 200 functions:
   29.3 %    26877  quake3.exe!?
    7.0 %     6179  glide3x.dll!_internal_trisetup.isra.0
    1.8 %     1101  glide3x.dll!_grDrawTriangle@12
    1.4 %      524  glide3x.dll!_grDrawVertexArray@12
    1.3 %      472  glide3x.dll!__grTexDownload_Default_16_WideS
    0.2 %       99  glide3x.dll!_grLfbReadRegionOrigin.isra.0
"""
PROF_X86 = """top 200 functions:
    4.0 %     3000  glide3x.dll!__trisetup_3DNow_win_cull_valid@12
    0.5 %      300  glide3x.dll!__trisetup_3DNow_win_nocull_valid@12
    1.2 %      900  glide3x.dll!_grDrawTriangle@12
    1.0 %      700  glide3x.dll!__grDrawTriangles_3DNow@12
    0.9 %      600  glide3x.dll!__grTexDownload_3DNow_MMX@24
    0.1 %       80  glide3x.dll!_grLfbReadRegionOrigin.isra.0
"""


def test_profiles_name_the_routines_and_break_down_every_difference():
    assert AB.check_profiles(PROF_C, PROF_X86) == []
    assert AB.check_profiles(PROF_X86, PROF_C)        # arms swapped: both directions caught
    text = "\n".join(AB.prof_breakdown(PROF_C, PROF_X86))
    assert "triangle setup" in text and "C   7.0 %   asm   4.5 %" in text, text
    assert "LFB reads" in text and "C   0.2 %   asm   0.1 %" in text, text
    assert "texture downloads      C   1.3 %   asm   0.9 %" in text, text


PROF_RAW = ("# retrogl fxprof v1 samples=1200 idle=3 dropped=0\n"
            "66cc1234 700 66cc0000 C:\\Games\\Quake3-TeamArena\\glide3x.dll\n"
            "00401000 500 00400000 C:\\Games\\Quake3-TeamArena\\quake3.exe\n").encode()


def test_profile_problems_reject_absent_empty_sampleless_and_stale():
    """review 2: icdprof.py --fetch writes an EMPTY file and exits 0 when the box has
    none, and the box keeps an earlier attempt's prof_q3_*.txt - so a profiled cell
    that wrote nothing was fetched as the old profile and believed."""
    assert AB.profile_problems("c", PROF_RAW, None) == []
    assert AB.profile_problems("c", PROF_RAW, "0" * 32) == []
    assert "absent" in AB.profile_problems("c", None, None)[0]
    assert "EMPTY" in AB.profile_problems("c", b"", None)[0]
    assert any("no fxprof header" in p for p in AB.profile_problems("c", b"66cc1234 700 66cc0000 g.dll\n", None))
    assert any("no samples" in p for p in
               AB.profile_problems("c", b"# retrogl fxprof v1 samples=0 idle=0 dropped=0\n", None))
    assert any("BEFORE this round" in p for p in
               AB.profile_problems("x86", PROF_RAW, hashlib.md5(PROF_RAW).hexdigest()))
    # the header is icdprof.py's own
    spec = importlib.util.spec_from_file_location("icdprof_t", REPO / "scripts" / "benchmarks" / "icdprof.py")
    icdprof = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(icdprof)
    assert AB.PROF_HDR.pattern == icdprof._HDR.pattern
    hdr, rows = icdprof.parse_profile(PROF_RAW.decode())
    assert hdr["samples"] == 1200 and sum(r[1] for r in rows) == 1200


def test_the_profile_paths_are_the_ones_run_ab_fetches():
    """run_ab.sh fetches C:\\RETRO_AGENT\\cr\\prof_q3_<arm>.txt for arms c and x86; the
    cells file's RETROGL_PROF must name exactly those (preflight records them)"""
    paths = AB.profile_paths(AB.load_cells(QUAKE_CELLS))
    assert paths == {"c": r"C:\RETRO_AGENT\cr\prof_q3_c.txt", "x86": r"C:\RETRO_AGENT\cr\prof_q3_x86.txt"}
    run = RUN_AB.read_text()
    assert 'for arm in c x86; do' in run and '"C:\\\\RETRO_AGENT\\\\cr\\\\prof_q3_$arm.txt"' in run
    assert AB.profile_paths(AB.load_cells(EVID / "cells_ab_doom3.json")) == {}


def _fake_round(d, before=None):
    """a passing quake round directory as run_ab.sh leaves it before `report --prof`"""
    cells = AB.load_cells(QUAKE_CELLS)
    asm = _md5(EVID / "glide3x_h5_x86.dll")
    d.mkdir(parents=True, exist_ok=True)
    (d / "round.json").write_text(json.dumps({"cells": [{"name": c[0], "fps": 100.0} for c in cells]}))
    for c in cells:
        (d / c[0]).mkdir(exist_ok=True)
        md5 = AB.DEPLOYED_C_MD5 if c[1].endswith(":retrogl") else asm
        frames = "1260" if c[1].startswith("quake3") else "688"
        (d / c[0] / "results.csv").write_text(f"glide3x_md5,frames\n{md5},{frames}\n")
    n_auto = sum(1 for c in cells if c[1].endswith(":allours") and AB.cell_kind(c) != "noext")
    n_noext = sum(1 for c in cells if AB.cell_kind(c) == "noext")
    (d / "maplog_ab.txt").write_text("\n".join([AUTO] * n_auto + [NOEXT] * n_noext) + "\n")
    for arm, rep in (("c", PROF_C), ("x86", PROF_X86)):
        (d / f"prof_q3_{arm}.txt").write_bytes(PROF_RAW)
        (d / f"prof_q3_{arm}.report.txt").write_text(rep)
    paths = AB.profile_paths(cells)
    (d / "preflight.json").write_text(json.dumps(
        {"profiles_before": before if before is not None else {p: None for p in paths.values()}}))
    return paths


def _report(d):
    return AB.main(["report", "--out", str(d), "--cells", QUAKE_CELLS, "--prof", str(d)])


def test_report_prof_believes_only_this_rounds_profiles(tmp_path, capsys):
    d = tmp_path / "ab_quake"
    paths = _fake_round(d)
    assert _report(d) == 0, (d / "ab_report.txt").read_text()
    # an earlier attempt's profile still on the box, fetched again: identical to preflight's copy
    _fake_round(d, before={paths["c"]: None, paths["x86"]: hashlib.md5(PROF_RAW).hexdigest()})
    assert _report(d) == 1
    assert "prof_q3_x86.txt is byte-identical to the file the box held BEFORE" in (d / "ab_report.txt").read_text()
    # icdprof wrote an empty file (the box had none)
    _fake_round(d)
    (d / "prof_q3_c.txt").write_bytes(b"")
    assert _report(d) == 1 and "prof_q3_c.txt is EMPTY" in (d / "ab_report.txt").read_text()
    # no record of what the box held: unproven, so refused
    _fake_round(d)
    (d / "preflight.json").write_text("{}")
    assert _report(d) == 1 and "has no profiles_before" in (d / "ab_report.txt").read_text()


def test_compare_shots(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    a, b = tmp_path / "shots_retrogl", tmp_path / "shots_allours"
    a.mkdir()
    b.mkdir()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(a / "q3_640.png")
    Image.new("RGB", (8, 8), (10, 20, 30)).save(b / "q3_640.png")
    lines, problems = AB.compare_shots(a, b)
    assert problems == [] and "0 pixel(s) differ" in lines[0]
    im = Image.new("RGB", (8, 8), (10, 20, 30))
    im.putpixel((3, 4), (11, 20, 30))
    im.save(b / "q3_640.png")
    lines, problems = AB.compare_shots(a, b)
    assert problems and "1 pixel(s) differ" in problems[0]
    (b / "q3_640.png").unlink()
    assert AB.compare_shots(a, b)[1]                  # not one matched set


# --- 4. the cells files ------------------------------------------------------------------
@pytest.mark.parametrize("fname,titles", [("cells_ab_quake.json", {"quake3", "quake2"}),
                                          ("cells_ab_doom3.json", {"doom3v5"})])
def test_the_ab_cells_are_a_fair_pairing(fname, titles):
    """every asm (allours) cell has a C (retrogl) cell of the same title, size and
    arguments; the plain-x86 switch only on asm cells; the profiled cells apart; a
    warm-up first per title (v56k_aa_round.load_cells refuses a list without)"""
    cells = AB.load_cells(EVID / fname)
    names = [c[0] for c in cells]
    assert len(names) == len(set(names))
    first = {}
    for name, title, res, depth, extra in cells:
        first.setdefault(title.split(":")[0], name)
        assert depth == 32 and title.split(":")[1] in ("retrogl", "allours"), name
        assert ("FX_GLIDE_NO_CPU_EXTENSIONS=1" in extra) == ("noext" in name), name
        assert ("FX_GLIDE_NO_CPU_EXTENSIONS=1" not in extra) or title.endswith(":allours"), name
        assert any("RETROGL_PROF=" in x for x in extra) == name.endswith("_prof"), name
    assert all(n.endswith("_warm") for n in first.values()), first
    assert set(first) == titles
    c_arms = [AB.pair_key(c) for c in cells if c[1].endswith(":retrogl") and AB.cell_kind(c) == "c"]
    asm = [c for c in cells if AB.cell_kind(c) == "asm"]
    assert asm and all(AB.pair_key(c) in c_arms for c in asm), [c[0] for c in asm if AB.pair_key(c) not in c_arms]


def test_every_asm_launch_writes_the_cpu_line():
    """v56k_bench's Quake II/III all-ours lanes set RETRO_GLIDE_MAPLOG for every
    launch (_AllOursLog); its DOOM 3 lane does not, so the DOOM 3 asm cells set it"""
    bench = (REPO / "scripts" / "benchmarks" / "v56k_bench.py").read_text()
    assert 'ALLOURS_MAPLOG = r"C:\\RETRO_AGENT\\cr\\maplog.txt"' in bench and AB.MAPLOG == r"C:\RETRO_AGENT\cr\maplog.txt"
    assert "class Quake2AllOurs(_AllOursLog, Quake2Cleanroom):" in bench
    assert "class Quake3AllOurs(_AllOursLog, Quake3Cleanroom):" in bench
    assert "class Doom3Cleanroom(Doom3):" in bench
    for c in AB.load_cells(EVID / "cells_ab_doom3.json"):
        if c[1].endswith(":allours"):
            assert f"RETRO_GLIDE_MAPLOG={AB.MAPLOG}" in c[4], c[0]
    # and the game directories the checks list are where the lanes stage the Glide
    for g, d in AB.GAME_DIRS.items():
        assert f'root=r"{d}"' in bench, (g, d)
