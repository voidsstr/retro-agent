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


def test_run_ab_quake_runs_every_step_in_order_when_all_pass(tmp_path, _need_bash_md5sum):
    rc, steps, out = _run_ab(tmp_path)
    assert rc == 0, out
    assert steps == QUAKE_ALL, steps
    assert (tmp_path / "out" / "ab_quake" / "STAGE_OK").is_file()
    calls = (tmp_path / "calls.log").read_text()
    round_line = next(ln for ln in calls.splitlines() if "v56k_aa_round.py" in ln)
    for want in ("--cfg 5", "--no-shots", "cells_ab_quake.json", "--host 192.0.2.1"):
        assert want in round_line, round_line
    assert calls.count("--top 200") == 2                      # the profile lists the rarer Glide routines too


@pytest.mark.parametrize("round_rc", [4, 6, 7, 1])
def test_run_ab_stops_after_a_failed_round_and_touches_nothing_else(tmp_path, _need_bash_md5sum, round_rc):
    """4 = the round's preflight refused (a Glide program running, SliAALive=1, ...),
    6 = the agent stopped answering, 7 = an AA session never ended: in every case
    NOTHING may launch afterwards - above all not v56k_shots --no-reboot."""
    rc, steps, out = _run_ab(tmp_path, rcs={"v56k_aa_round": round_rc})
    assert rc == round_rc, out
    assert steps == QUAKE_ALL[:3], steps
    assert "STOPPING" in out
    assert not (tmp_path / "out" / "ab_quake" / "STAGE_OK").exists()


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
    (tmp_path / "out" / "ab_quake").mkdir(parents=True)
    (tmp_path / "out" / "ab_quake" / "STAGE_OK").write_text("x\n")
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


def _clean_box(device0=True, maplog=b"old line\n", games=("quake3", "quake2")):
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
    return a


@pytest.fixture
def deployed_is_fake(monkeypatch):
    monkeypatch.setattr(AB, "DEPLOYED_C_MD5", hashlib.md5(FAKE_SYS32).hexdigest())


def _preflight(tmp_path, answers, games="quake3,quake2"):
    box = FakeBox(answers)
    rc = AB.main(["preflight", "--host", "192.0.2.1", "--out", str(tmp_path), "--games", games], box=box)
    return rc, box, json.loads((tmp_path / "preflight.json").read_text())


def test_preflight_passes_a_clean_box_and_sends_exactly_the_printed_commands(tmp_path, deployed_is_fake, capsys):
    rc, box, state = _preflight(tmp_path, _clean_box())
    assert rc == 0, state
    assert state["glide_key"] == AB.KEY_3DFXVS and state["problems"] == []
    assert (tmp_path / "maplog_before.size").read_text() == str(len(b"old line\n"))
    capsys.readouterr()
    assert AB.main(["commands", "--games", "quake3,quake2"]) == 0
    printed = [ln for ln in capsys.readouterr().out.splitlines() if ln and not ln.startswith("#")]
    assert printed == box.sent                       # what the lead is shown is what is sent
    for c in printed:                                # and none of it writes anything
        assert c.split()[0] in ("REGREAD", "DIRLIST", "DOWNLOAD") or c == f"EXEC cmd /c set {AB.SWITCH}", c
    assert any(c.startswith('REGREAD HKLM "SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment"')
               for c in printed)                     # quoted: the path has a space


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


def test_post_keeps_this_rounds_maplog_and_flags_leftovers(tmp_path, deployed_is_fake):
    cpu = ("cpu: pid=1234 AuthenticAMD family 6 model 8 stepping 1 features=0x3b os_support=0x3b -> "
           "triangles 3DNow!, triangle arrays 3DNow!, strips/fans 3DNow!, texture downloads 3DNow!+MMX, "
           "LFB copies MMX\n")
    _preflight(tmp_path, _clean_box())
    a = _clean_box(maplog=b"old line\n" + cpu.encode())
    a[f"DIRLIST {AB.GAME_DIRS['quake3']}"] = (OK_TEXT, json.dumps([{"name": "glide3x.dll"}]).encode())
    box = FakeBox(a)
    rc = AB.main(["post", "--host", "192.0.2.1", "--out", str(tmp_path), "--games", "quake3,quake2"], box=box)
    assert rc == 1                                   # the staged Glide was left behind
    assert (tmp_path / "maplog_ab.txt").read_text() == cpu
    assert len(AB.parse_cpu_lines(cpu)) == 1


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
