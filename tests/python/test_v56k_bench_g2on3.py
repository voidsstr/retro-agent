"""
v56k_bench: a UE1 GlideDrv cell proves which Glide 3 it ran on (2026-12-22).

UT 436, Unreal Gold and Deus Ex render through GlideDrv, which binds glide2x.dll by name - on
.124 that is system32's g2on3 (md5 2902ff25, fork voidsstr/retro3dfx-glide, branch
retro3dfx-g2on3, 79983c9). g2on3 has no glide3x.dll import: it loads its Glide 3 BY FULL PATH
(glide2x/g2on3/g2on3.c, g3_open) - FX_G2ON3_GLIDE3 when set and not empty, else beside itself
(system32), never the game's folder. The bench's "<ue1>:glide+ours" lane staged the candidate in
System\\ and said the game's folder came first; it did not, so every +ours UE1 cell before this
ran system32's 0.94g under a row that named the candidate.

The fix, and what these tests hold it to:
- a GlideDrv cell's launch batch points g2on3 at its log (FX_G2ON3_LOG) and, on +ours, at the
  staged file (FX_G2ON3_GLIDE3) - unless the cell's --env sets either: the explicit value wins;
- prepare() deletes that log and proves it gone; after the close the log is read back, judged
  ("g2on3 <ver> over <path>") and the file it names is hashed on the box;
- a cell whose log is missing, or names another Glide 3, FAILS (driver-mismatch /
  driver-unverified) and the row carries the md5 of what really ran;
- loading is not drawing: a log with no successful grSstWinOpen on that Glide 3 is unverified;
- a cell's own FX_G2ON3_LOG / FX_G2ON3_GLIDE3 must name one file by an absolute drive path
  (main() refuses anything else before the box is touched, prepare() again before its del), the
  del never empties a folder, and the names are matched as cmd matches them (case-insensitive);
- the OpenGL/D3D UE1 lanes and every non-UE1 title are untouched.

The g2on3 log lines below are the shapes g2on3.c writes (g3_load / g2_unsupported); the first
is a real one, perf_1219/library_b3/h5_ugold/g2on3.log on .124.
"""

import asyncio
import hashlib
import importlib.util
import inspect
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
SYS32_G3 = r"C:\WINDOWS\system32\glide3x.dll"

# perf_1219/library_b3/h5_ugold/g2on3.log (.124, 2026-12-19), byte for byte (test_the_real_log_...)
REAL_LOG_FILE = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1219/library_b3/h5_ugold/g2on3.log"
REAL_SYS32_LOG = ("g2on3 0.1 over C:\\WINDOWS\\system32\\glide3x.dll\r\n"
                  "grSstWinOpen(hwnd 000d00d6, res 12, ref 7, cf 1, org 0, 3+1) -> ctx 6e4b3574\r\n"
                  "grSstWinClose ctx 6e4b3574\r\n"
                  "grSstWinOpen(hwnd 000d00d6, res 8, ref 7, cf 1, org 0, 2+1) -> ctx 6e4b3574\r\n")
# g2on3 writes this after EVERY grSstWinOpen once a Glide 3 is loaded (g2on3.c grSstWinOpen):
# the context the Glide 3 handed back, 00000000 when the window did not open
OPEN = "grSstWinOpen(hwnd 000d00d6, res 8, ref 7, cf 1, org 0, 2+1) -> ctx 6e4b3574\r\n"
OPEN_FAILED = "grSstWinOpen(hwnd 000d00d6, res 8, ref 7, cf 1, org 0, 2+1) -> ctx 00000000\r\n"
G2ON3_BANNER = "Init: Found Glide: 2.60.00.0415 g2on3 0.1 (glide3 3.10.00.40404)\r\n"
AM_BANNER = "Init: Found Glide: 2.70 1.00.01.0106GXP\r\n"


def _load(name):
    path = REPO / "scripts" / "benchmarks" / f"{name}.py"
    if not path.exists():
        pytest.skip(f"{path} not present")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def bench():
    return _load("v56k_bench")


UE1_KEYS = ("ut", "ut99", "unrealgold", "deusex")    # Unreal1, UT99Bench, UnrealGoldFlyby, DeusExIntro


def _over(path, ver="0.1", opened=True):
    """g2on3's load line, and (opened) the window the game then opened on that Glide 3."""
    return f"g2on3 {ver} over {path}\r\n" + (OPEN if opened else "")


def _sets(bat, name):
    return [ln for ln in bat.split("\r\n") if ln.startswith(f"set {name}=")]


class _G2Box:
    """An agent over an in-memory file table, enough for prepare(), the g2on3 check and
    run_one: every call recorded in order. `undeletable` paths survive `del`; `unreadable` ones
    are there but DOWNLOAD fails (Box.download answers None, as for a missing file); `unclear`
    ones make the existence probe answer nonsense; `folders` are directories: `if exist
    "<folder>\\*"` is true for them, and a `del /f /q "<folder>"` takes every file in them, as
    cmd's does. `on_launch` is the game: it runs at LAUNCH and may write the game log and g2on3's
    log."""

    def __init__(self, files=None):
        self.files = dict(files or {})
        self.calls = []
        self.undeletable, self.unreadable, self.unclear, self.folders = set(), set(), set(), set()
        self.on_launch = None
        self.aa = ""
        self.ip = "10.0.0.9"

    async def download(self, path):
        self.calls.append(("download", path))
        return None if path in self.unreadable else self.files.get(path)

    async def upload(self, path, data):
        self.calls.append(("upload", path))
        self.files[path] = data.encode("latin-1") if isinstance(data, str) else bytes(data)

    async def exec_(self, cmd, timeout=90):
        self.calls.append(("exec", cmd))
        m = re.search(r'if exist "([^"]+)" \(echo V56K-CFG-PRESENT\)', cmd)
        if m:
            p = m.group(1)
            if p in self.unclear:
                return "The network path was not found.\r\n"
            there = p in self.files or p in self.unreadable or p in self.folders
            return "V56K-CFG-PRESENT\r\n" if there else "V56K-CFG-ABSENT\r\n"
        m = re.search(r'if exist "([^"]+)" \(for %I', cmd)         # file_identity's size probe
        if m:
            d = self.files.get(m.group(1))
            return f"{len(d)}\r\n" if d is not None else "-\r\n"
        m = re.search(r'if exist "([^"]+)\\\*" \(echo (V56K-[A-Z0-9-]+)\) else ', cmd)
        if m and m.group(1) in self.folders:
            return m.group(2) + "\r\n"                   # cmd runs only the echo
        m = re.search(r'del /f /q "([^"]+)"', cmd)
        if m:
            p = m.group(1)
            if p in self.folders:                        # cmd's del /q on a folder: every file in it
                for f in [f for f in self.files if f.startswith(p + "\\")]:
                    del self.files[f]
            elif p not in self.undeletable:
                self.files.pop(p, None)
            return ""
        return ""

    async def text(self, cmd, timeout=60):
        self.calls.append(("text", cmd))
        if cmd.startswith("REGWRITE"):
            self.aa = cmd.split()[-1]
            return "OK"
        if cmd.startswith("REGREAD"):
            return json.dumps({"values": [{"name": "SSTH3_SLI_AA_CONFIGURATION", "data": self.aa}]})
        if cmd.startswith("LAUNCH") and self.on_launch:
            self.on_launch(self)
        return "OK"

    async def cmd(self, command, timeout=60):
        self.calls.append(("cmd", command))
        if command == "GAMESYNC STATUS":
            return 0, json.dumps({"state": "idle", "elapsed_s": 0})
        return 1, "ERR unknown"

    def touched(self, needle):
        return [c for c in self.calls if needle.lower() in c[1].lower()]


def _ini_files(t):
    return {t.ini: b"[Engine.Engine]\r\nGameRenderDevice=D3DDrv.D3DRenderDevice\r\n",
            # Deus Ex's prepare binds F10 in User.ini, UT 436's F9/F10
            rf"{t.root}\System\User.ini": b"[Engine.Input]\r\nF9=Shot\r\nF10=Cancel\r\n",
            rf"{t.root}\System\UTbench.dem": b"demo"}


# --------------------------------------------------------------------------- #
# 1. the launch environment: g2on3 is told where to log and, on +ours, what to load
# --------------------------------------------------------------------------- #

def test_a_glidedrv_cell_points_g2on3_at_its_log_and_the_staged_glide_unless_env_says_otherwise(bench):
    """+ours: FX_G2ON3_GLIDE3 = the staged System\\glide3x.dll (title_driver_paths), the only way
    g2on3 reaches it. Every GlideDrv cell: FX_G2ON3_LOG = the title's own per-cell log. A cell's
    --env wins for either name, and a blank value stays blank (`set NAME=` unsets it: g2on3's
    own default, system32) - one line per name, never two."""
    for key in UE1_KEYS:
        ours = bench.TITLES[key]("glide+ours")
        staged = rf"{ours.root}\System\glide3x.dll"
        log = rf"{ours.root}\System\{bench.G2ON3_LOG_NAME}"
        assert bench.title_driver_paths(ours)[1] == staged, key
        bat = ours.launch_bat({"FX_GLIDE_SWAPINTERVAL": "0"})
        assert _sets(bat, "FX_G2ON3_GLIDE3") == [f"set FX_G2ON3_GLIDE3={staged}"], key
        assert _sets(bat, "FX_G2ON3_LOG") == [f"set FX_G2ON3_LOG={log}"], key
        assert "set FX_GLIDE_SWAPINTERVAL=0" in bat, key
        env, plan = ours.g2on3_plan({})
        assert plan["expected"] == staged and plan["log"] == log, key
        assert not plan["glide3_from_env"] and not plan["log_from_env"], key

        plain = bench.TITLES[key]("glide")
        bat = plain.launch_bat({})
        assert _sets(bat, "FX_G2ON3_GLIDE3") == [], key       # g2on3's own default: system32
        assert _sets(bat, "FX_G2ON3_LOG") == [f"set FX_G2ON3_LOG={log}"], key
        assert plain.g2on3_plan({})[1]["expected"] == SYS32_G3, key

        # an explicit value wins - both names, both lanes
        other = r"C:\vcr\g3cand\glide3x.dll"
        mine = r"C:\vcr\g2on3_cell7.log"
        for t in (ours, plain):
            bat = t.launch_bat({"FX_G2ON3_GLIDE3": other, "FX_G2ON3_LOG": mine})
            assert _sets(bat, "FX_G2ON3_GLIDE3") == [f"set FX_G2ON3_GLIDE3={other}"], key
            assert _sets(bat, "FX_G2ON3_LOG") == [f"set FX_G2ON3_LOG={mine}"], key
            env, plan = t.g2on3_plan({"FX_G2ON3_GLIDE3": other, "FX_G2ON3_LOG": mine})
            assert plan["expected"] == other and plan["log"] == mine, key
            assert plan["glide3_from_env"] and plan["log_from_env"], key
        # a blank FX_G2ON3_GLIDE3 unsets it: system32 is expected even on +ours (ue1gate's A cells)
        bat = ours.launch_bat({"FX_G2ON3_GLIDE3": ""})
        assert _sets(bat, "FX_G2ON3_GLIDE3") == ["set FX_G2ON3_GLIDE3="], key
        assert ours.g2on3_plan({"FX_G2ON3_GLIDE3": ""})[1]["expected"] == SYS32_G3, key


def test_the_bench_env_still_reaches_every_ue1_glide_batch(bench):
    """The cell's whole environment (BENCH_ENV and the --env knobs) is still stated in the
    batch, value for value, beside g2on3's two names."""
    extra = {"FX_GLIDE_AA_FILTER": "qx_sharp"}
    env = bench.bench_env(5, extra)
    for key in UE1_KEYS:
        for api in ("glide", "glide+ours"):
            lines = bench.TITLES[key](api).launch_bat(env).split("\r\n")
            for k, v in env.items():
                assert f"set {k}={v}" in lines, (key, api, k)


def test_the_opengl_and_d3d_ue1_lanes_and_every_other_title_are_untouched(bench):
    """g2on3 is not in the OpenGL or D3D path: those UE1 batches carry no FX_G2ON3 name and are
    the same bytes as before (asserted literally for UT 436). No other title has the check, so
    run_one's new step does nothing for it."""
    t = bench.UT99Bench("opengl")
    assert t.launch_bat({"A": "1"}) == ('@echo off\r\nset A=1\r\n'
                                        'cd /d "C:\\Games\\UnrealTournament436\\System"\r\n'
                                        'UnrealTournament.exe -log=bench.log -nosound\r\n')
    for key in UE1_KEYS:
        for api in ("opengl", "d3d", "opengl+ours", "d3d+ours"):
            t = bench.TITLES[key](api)
            assert "FX_G2ON3" not in t.launch_bat({"X": "1"}), (key, api)
            assert t.g2on3_plan({"X": "1"}) == ({"X": "1"}, None), (key, api)
            assert t.glide3x_source is None, (key, api)
    for key, make in bench.TITLES.items():
        if key in UE1_KEYS:
            continue
        t = make()
        assert getattr(t, "glide_load_check", None) is None, key
        assert getattr(t, "glide3x_source", None) is None, key
        assert asyncio.run(bench.g2on3_after_cell(_G2Box(), t, None, "s", "", "", True, {})) is None, key


# --------------------------------------------------------------------------- #
# 2. prepare(): the log goes, and is PROVEN gone, before the launch
# --------------------------------------------------------------------------- #

def test_prepare_deletes_g2on3s_log_and_refuses_a_cell_whose_log_survives(bench, monkeypatch):
    """g2on3 opens its log with fopen("a"): a line left by an earlier run would read as this
    cell's. Every GlideDrv prepare deletes it right after staging (or clearing) the local Glide
    and reads the folder back; a log still there - or an agent that cannot say - stops the
    cell before anything is launched. The OpenGL lane never touches the name."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    for key in UE1_KEYS:
        for api in ("glide", "glide+ours"):
            t = bench.TITLES[key](api)
            log = rf"{t.root}\System\{bench.G2ON3_LOG_NAME}"
            box = _G2Box({**_ini_files(t), log: b"g2on3 0.1 over C:\\old\\glide3x.dll\r\n"})
            asyncio.run(t.prepare(box, 1024, 768, 16, {}))
            assert log not in box.files, (key, api)
            dels = [i for i, c in enumerate(box.calls) if c[0] == "exec" and f'del /f /q "{log}"' in c[1]]
            # one command: the del runs only when the name is not a folder
            assert [box.calls[i][1] for i in dels] == [
                f'cmd /c if exist "{log}\\*" (echo V56K-G2ON3-LOG-IS-A-FOLDER) else (del /f /q "{log}")'], (key, api)
            probes = [i for i, c in enumerate(box.calls) if c[0] == "exec" and "V56K-CFG-PRESENT" in c[1]
                      and log in c[1]]
            assert dels and probes and dels[0] < probes[0], (key, api)
            launch = [i for i, c in enumerate(box.calls) if c[0] == "upload" and c[1] == t.bat]
            assert launch and probes[0] < launch[0], (key, api)
            assert t._g2on3["log"] == log, (key, api)

            stuck = _G2Box({**_ini_files(t), log: b"x"})
            stuck.undeletable.add(log)
            with pytest.raises(bench.RetroProtocolError, match="still there"):
                asyncio.run(t.prepare(stuck, 1024, 768, 16, {}))
            assert not [c for c in stuck.calls if c[0] == "upload" and c[1] == t.bat], (key, api)
            unclear = _G2Box(_ini_files(t))
            unclear.unclear.add(log)
            with pytest.raises(RuntimeError, match="could not tell"):
                asyncio.run(t.prepare(unclear, 1024, 768, 16, {}))

        gl = bench.TITLES[key]("opengl")
        box = _G2Box(_ini_files(gl))
        asyncio.run(gl.prepare(box, 1024, 768, 16, {}))
        assert not box.touched(bench.G2ON3_LOG_NAME) and not box.touched("FX_G2ON3"), key
        assert gl._g2on3 is None, key


async def _no_stage(box, root, want):
    return "abcd1234" if want else None


def test_every_ue1_prepare_and_launch_batch_goes_through_g2on3(bench):
    """Each of the four UE1 classes has its own prepare() and launch_bat(): each must clear the
    log right after the Glide is staged and build its batch through g2on3_env."""
    for cls in (bench.Unreal1, bench.UnrealGoldFlyby, bench.DeusExIntro, bench.UT99Bench):
        prep = inspect.getsource(cls.prepare)
        assert "await self._stage_glide(box)\n        await self._g2on3_ready(box, env)" in prep, cls.__name__
        assert "self.g2on3_env(env)" in inspect.getsource(cls.launch_bat), cls.__name__


# --------------------------------------------------------------------------- #
# 3. the verdict: what g2on3's log says about the Glide 3 the cell ran on
# --------------------------------------------------------------------------- #

def test_g2on3_verdict_reads_every_shape_of_the_log(bench):
    v = bench.g2on3_verdict
    staged = r"C:\Games\UnrealTournament436\System\glide3x.dll"
    # the real system32 log: the expected Glide 3 for a plain cell, the WRONG one for +ours
    ok = v(REAL_SYS32_LOG, SYS32_G3, banner="2.60.00.0415 g2on3 0.1 (glide3 3.10.00.40404)")
    assert ok["status"] == "ok" and ok["loaded"] == SYS32_G3 and ok["version"] == "0.1"
    assert ok["refused"] == [] and ok["per_call"] == 0
    bad = v(REAL_SYS32_LOG, staged, ours=True)
    assert bad["status"] == "driver-mismatch" and bad["loaded"] == SYS32_G3
    assert SYS32_G3 in bad["why"] and staged in bad["why"]
    # the staged file, named in another case: Windows paths compare case-insensitively
    assert v(_over(staged.upper()), staged)["status"] == "ok"
    assert v(_over(staged.replace("\\", "/")), staged)["status"] == "ok"
    # g2on3 opened nothing
    nf = v("glide3x.dll NOT FOUND (beside glide2x.dll, system dir, FX_G2ON3_GLIDE3) - every call fails\r\n",
           staged)
    assert nf["status"] == "driver-mismatch" and nf["loaded"] is None and "NOT FOUND" in nf["why"]
    # g2on3 opened a file and refused to run on it
    miss = v("glide3x lacks grDrawTriangle@12\r\n"
             f"{staged}: 1 Glide 3 entry point(s) missing - refusing to run on it\r\n", staged)
    assert miss["status"] == "driver-mismatch" and miss["loaded"] is None and staged in miss["why"]
    # no log, an empty log, a log with no `over` line: nothing shows which Glide 3 ran
    for text in (None, "", "grSstWinOpen(hwnd 1, res 8, ref 7, cf 1, org 0, 3+1) -> ctx 2\r\n"):
        u = v(text, staged)
        assert u["status"] == "driver-unverified" and u["why"], repr(text)
    assert "no log" in v(None, staged)["why"]
    # two loads in one log (two processes appending): every one must be the expected file
    two = v(_over(staged) + _over(SYS32_G3), staged)
    assert two["status"] == "driver-mismatch" and two["over"] == [staged, SYS32_G3]
    # REFUSED calls and per-call lines are listed and counted - they fail nothing by themselves
    r = v(_over(SYS32_G3) + "REFUSED guTexMemReset (refusal #1)\r\n"
          "REFUSED grGlideSetState from a GrState this DLL cannot restore (refusal #2)\r\n"
          "guColorCombineFunction(5): ITRGB_DELTA0 drawn as iterated RGB\r\n"
          "grTexSource: LOD/aspect out of range (9 0 3)\r\n", SYS32_G3)
    assert r["status"] == "ok"
    assert r["refused"] == ["guTexMemReset", "grGlideSetState from a GrState this DLL cannot restore"]
    assert r["per_call"] == 2
    note = bench.g2on3_note(r)
    assert "REFUSED 2 call(s)" in note and "guTexMemReset" in note and "2 per-call line(s)" in note


def test_a_game_that_bound_another_glide2x_is_never_filed_under_the_candidate(bench):
    """AmigaMerlin's glide2x (the H8 A/B arm stages it beside the exe) never loads g2on3, so
    there is no log to read. A plain cell says so and keeps its status; a +ours cell cannot
    show it ran the candidate and fails; a g2on3 log beside another banner is a contradiction."""
    v = bench.g2on3_verdict
    staged = r"C:\Games\UnrealGold\System\glide3x.dll"
    am = "2.70 1.00.01.0106GXP"
    plain = v(None, SYS32_G3, banner=am)
    assert plain["status"] == "not-g2on3" and am in plain["why"]
    assert plain["status"] not in bench.G2ON3_FAILS
    assert v(None, staged, banner=am, ours=True)["status"] == "driver-unverified"
    assert v(_over(SYS32_G3), SYS32_G3, banner=am)["status"] == "driver-unverified"
    # g2on3's own banner, and no log: unverified, said as such
    u = v(None, SYS32_G3, banner="2.60.00.0415 g2on3 0.1 (glide3 3.10.00.40404)")
    assert u["status"] == "driver-unverified" and "bound g2on3" in u["why"]


def test_apply_g2on3_fails_the_row_and_puts_the_real_md5_on_it(bench):
    real = "0123456789abcdef0123456789abcdef"
    claimed = "fedcba9876543210fedcba9876543210"

    def row():
        return {"status": "ok", "notes": "", "glide3x_md5": claimed}

    staged = r"C:\Games\DeusEx\System\glide3x.dll"
    mm = bench.g2on3_verdict(_over(SYS32_G3), staged)
    mm["md5"] = real
    r = row()
    bench.apply_g2on3(r, mm)
    assert r["status"] == "driver-mismatch" and r["glide3x_md5"] == real
    assert "DRIVER MISMATCH" in r["notes"] and real in r["notes"]
    # the failed branch keeps its own status but still says it and carries the truth
    r = row()
    r["status"] = "no-fps-line(see raw log)"
    bench.apply_g2on3(r, mm, set_status=False)
    assert r["status"] == "no-fps-line(see raw log)" and r["glide3x_md5"] == real
    assert "DRIVER MISMATCH" in r["notes"]
    # unverified: failed, and the claim is not overwritten with a guess
    u = bench.g2on3_verdict(None, staged)
    r = row()
    bench.apply_g2on3(r, u)
    assert r["status"] == "driver-unverified" and r["glide3x_md5"] == claimed
    assert "NOT VERIFIED" in r["notes"]
    # ...even one that happens to carry an md5: only a file g2on3 NAMED replaces the claim
    r = row()
    bench.apply_g2on3(r, dict(u, md5=real))
    assert r["status"] == "driver-unverified" and r["glide3x_md5"] == claimed
    # ok: the read-back md5, status untouched
    ok = bench.g2on3_verdict(_over(staged), staged)
    ok["md5"] = real
    r = row()
    bench.apply_g2on3(r, ok)
    assert r["status"] == "ok" and r["glide3x_md5"] == real and staged in r["notes"]
    # not-g2on3: a note, nothing else
    n = bench.g2on3_verdict(None, SYS32_G3, banner="2.70 1.00.01.0106GXP")
    r = row()
    bench.apply_g2on3(r, n)
    assert r["status"] == "ok" and r["glide3x_md5"] == claimed and "2.70" in r["notes"]
    r = row()
    bench.apply_g2on3(r, None)
    assert r == row()


def test_the_run_log_line_never_hands_a_gate_script_the_claimed_md5(bench):
    """perf_1221/glide094i/run_gate.sh takes the LAST `glide3x[^ ]* md5 [0-9a-f]*` of a cell's log.
    The title's claim line comes first; the verdict line comes after it, so it must carry the
    md5 read back - or a word with no hex digit in front, so the script gets no md5 at all."""
    gate = re.compile(r"glide3x[^ ]* md5 [0-9a-f]*")
    staged = r"C:\Games\UnrealTournament436\System\glide3x.dll"
    claim = f"    ut99:glide+ours loads icd x md5 aaaa, glide3x {staged} md5 c0ffee000000"
    real = "0123456789abcdef0123456789abcdef"
    cases = []
    g = bench.g2on3_verdict(_over(staged), staged)
    g["md5"] = real
    cases.append((g, real[:12]))
    g = bench.g2on3_verdict(_over(SYS32_G3), staged)
    g["md5"] = real
    cases.append((g, real[:12]))
    cases.append((bench.g2on3_verdict("glide3x.dll NOT FOUND (x) - every call fails\r\n", staged), ""))
    cases.append((bench.g2on3_verdict(None, staged), ""))
    cases.append((bench.g2on3_verdict(None, SYS32_G3, banner="2.70 1.00.01.0106GXP"), ""))
    g = bench.g2on3_verdict(_over(staged), staged)       # ok, but its md5 could not be read
    cases.append((g, ""))
    for g, want in cases:
        last = gate.findall(claim + "\n" + bench.g2on3_line(g))[-1]
        assert last.split(" md5 ")[1] == want, (g["status"], bench.g2on3_line(g))


# --------------------------------------------------------------------------- #
# 4. glide_load_check: the log fetched, kept, judged; the named file hashed on the box
# --------------------------------------------------------------------------- #

def test_glide_load_check_reads_the_log_back_and_hashes_what_g2on3_loaded(bench, tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    t = bench.TITLES["ut99"]("glide+ours")
    staged = rf"{t.root}\System\glide3x.dll"
    log = rf"{t.root}\System\{bench.G2ON3_LOG_NAME}"
    cand, sys32 = b"candidate 094i", b"system32 094g"
    box = _G2Box({**_ini_files(t), staged: cand, SYS32_G3: sys32})
    asyncio.run(t.prepare(box, 1024, 768, 16, {}))
    md5 = hashlib.md5(cand).hexdigest()

    # it ran the staged file: ok, the md5 read back, the log kept beside the cell's game log
    box.files[log] = _over(staged).encode()
    g = asyncio.run(t.glide_load_check(box, tmp_path, "ut99-glide+ours_1024x768_16_cfg5",
                                       G2ON3_BANNER, md5))
    assert g["status"] == "ok" and g["md5"] == md5 and g["loaded"] == staged
    kept = tmp_path / "ut99-glide+ours_1024x768_16_cfg5-g2on3.txt"
    assert kept.read_bytes() == box.files[log] and g["log_saved"] == str(kept)
    assert not g["extra"]
    # it ran system32's: a mismatch, carrying system32's md5
    box.files[log] = _over(SYS32_G3).encode()
    g = asyncio.run(t.glide_load_check(box, tmp_path, "s2", G2ON3_BANNER, md5))
    assert g["status"] == "driver-mismatch" and g["md5"] == hashlib.md5(sys32).hexdigest()
    # no log at all
    del box.files[log]
    g = asyncio.run(t.glide_load_check(box, tmp_path, "s3", G2ON3_BANNER, md5))
    assert g["status"] == "driver-unverified" and "no log" in g["why"]
    assert not (tmp_path / "s3-g2on3.txt").exists()
    # there, but DOWNLOAD fails: never taken for "no log"
    box.files[log] = _over(staged).encode()
    box.unreadable.add(log)
    g = asyncio.run(t.glide_load_check(box, tmp_path, "s4", G2ON3_BANNER, md5))
    assert g["status"] == "driver-unverified" and "could not be read" in g["why"]
    box.unreadable.clear()
    # the named file cannot be read back: no md5, so not verified
    box.unreadable.add(staged)
    g = asyncio.run(t.glide_load_check(box, tmp_path, "s5", G2ON3_BANNER, md5))
    assert g["status"] == "driver-unverified" and "md5" in g["why"]
    box.unreadable.clear()
    # a game that could not be closed: no box call at all, unverified
    n = len(box.calls)
    g = asyncio.run(t.glide_load_check(box, tmp_path, "s6", G2ON3_BANNER, md5, reachable=False))
    assert g["status"] == "driver-unverified" and len(box.calls) == n
    # the file changed after the title probe: the row carries the later reading, and says so
    box.files[log] = _over(staged).encode()
    g = asyncio.run(t.glide_load_check(box, tmp_path, "s8", G2ON3_BANNER, "f" * 32))
    assert g["status"] == "ok" and g["md5"] == md5 and "later reading" in g["extra"][0]
    # a relative FX_G2ON3_GLIDE3: g2on3 names exactly that, but LoadLibrary searched for it -
    # which file it found is not known. main() and prepare() refuse such a value
    # (test_main_refuses_...); the check still judges it should one ever reach a box.
    with pytest.raises(bench.RetroProtocolError, match="not an absolute path"):
        asyncio.run(t.prepare(box, 1024, 768, 16, {"FX_G2ON3_GLIDE3": "glide3x.dll"}))
    t._g2on3 = t.g2on3_plan({"FX_G2ON3_GLIDE3": "glide3x.dll"})[1]
    box.files[log] = _over("glide3x.dll").encode()
    g = asyncio.run(t.glide_load_check(box, tmp_path, "s7", G2ON3_BANNER, md5))
    assert g["status"] == "driver-unverified" and "relative" in g["why"]


def test_glide_load_check_judges_an_explicit_env_by_its_own_value(bench, tmp_path, monkeypatch):
    """ue1gate's A cells set FX_G2ON3_GLIDE3= (blank) on a plain lane; its B cells name the staged
    file; a blank FX_G2ON3_LOG means no log - unverified, not a refusal."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    t = bench.TITLES["unrealgold"]("glide+ours")
    staged = rf"{t.root}\System\glide3x.dll"
    mine = r"C:\vcr\g2on3_ue1gate_ug_a1.log"
    box = _G2Box({**_ini_files(t), staged: b"cand", SYS32_G3: b"sys"})
    env = {"FX_G2ON3_GLIDE3": "", "FX_G2ON3_LOG": mine}
    asyncio.run(t.prepare(box, 1024, 768, 16, env))
    assert box.touched(f'del /f /q "{mine}"')
    box.files[mine] = REAL_SYS32_LOG.encode()
    g = asyncio.run(t.glide_load_check(box, tmp_path, "ug_a1", G2ON3_BANNER, hashlib.md5(b"cand").hexdigest()))
    assert g["status"] == "ok" and g["loaded"] == SYS32_G3 and g["md5"] == hashlib.md5(b"sys").hexdigest()
    assert g["glide3_from_env"] and g["log_from_env"] and "--env set FX_G2ON3_GLIDE3" in g["extra"][0]

    env = {"FX_G2ON3_LOG": ""}
    box2 = _G2Box({**_ini_files(t), staged: b"cand"})
    asyncio.run(t.prepare(box2, 1024, 768, 16, env))
    assert not box2.touched(bench.G2ON3_LOG_NAME)
    assert "set FX_G2ON3_LOG=" in t.launch_bat(env).split("\r\n")
    g = asyncio.run(t.glide_load_check(box2, tmp_path, "ug_x", G2ON3_BANNER))
    assert g["status"] == "driver-unverified" and "FX_G2ON3_LOG is blank" in g["why"]


def test_the_game_logs_banner_decides_whether_g2on3_was_in_the_path(bench, tmp_path, monkeypatch):
    """glide_load_check takes the LAST "Found Glide:" of the cell's game log. AmigaMerlin's
    glide2x there and no g2on3 log: a plain cell is "not-g2on3" (a note), a +ours cell is
    unverified; g2on3's own banner and no log: unverified."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    for api, want in (("glide", "not-g2on3"), ("glide+ours", "driver-unverified")):
        t = bench.TITLES["deusex"](api)
        box = _G2Box(_ini_files(t))
        asyncio.run(t.prepare(box, 1024, 768, 16, {}))
        raw = G2ON3_BANNER + "Log: something\r\n" + AM_BANNER + "Log: Bound to GlideDrv.dll\r\n"
        g = asyncio.run(t.glide_load_check(box, tmp_path, "dx_" + api, raw))
        assert g["status"] == want and g["banner"] == "2.70 1.00.01.0106GXP", (api, g)
        assert "2.70 1.00.01.0106GXP" in g["why"], (api, g["why"])
    g = asyncio.run(t.glide_load_check(box, tmp_path, "dx_g", AM_BANNER + G2ON3_BANNER))
    assert g["status"] == "driver-unverified" and "no log" in g["why"]


def test_a_check_that_raises_is_an_unverified_verdict_never_a_lost_row(bench, tmp_path, capsys):
    t = bench.TITLES["ut99"]("glide+ours")
    t._g2on3 = t.g2on3_plan({})[1]

    async def broken(*a, **k):
        raise OSError("disk full")
    t.glide_load_check = broken
    versions = {}
    args = SimpleNamespace(outdir=tmp_path)
    g = asyncio.run(bench.g2on3_after_cell(_G2Box(), t, args, "stem", "", "", True, versions))
    assert g["status"] == "driver-unverified" and "OSError: disk full" in g["why"]
    assert g["expected"] == rf"{t.root}\System\glide3x.dll"
    assert versions["g2on3"]["stem"][0]["status"] == "driver-unverified"
    assert "!!! GLIDE 3 NOT VERIFIED (g2on3)" in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# 5. run_one, end to end over a fake agent
# --------------------------------------------------------------------------- #

def _game(t, g2_text, fps=True, banner=G2ON3_BANNER):
    def launch(box):
        body = banner + "Log: Bound to GlideDrv.dll\r\n" + ("Log: Avg FPS: 55.5\r\n" if fps else "")
        box.files[t.log] = body.encode()
        plan = t._g2on3
        if g2_text is not None and plan and plan["log"]:
            box.files[plan["log"]] = g2_text.encode()
    return launch


def _run(bench, t, box, tmp_path, monkeypatch, env=(), max_run=60.0, versions=None):
    monkeypatch.syspath_prepend(str(REPO / "scripts" / "benchmarks"))
    import v56k_diag

    async def no_sleep(s):
        return None

    async def no_capture(*a, **k):
        return {}
    monkeypatch.setattr(bench.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(v56k_diag, "capture", no_capture)
    args = SimpleNamespace(env=list(env), ini=None, cvar=None, engine_shot=False,
                           outdir=tmp_path, max_run=max_run, stall_after=0.0)
    return asyncio.run(bench.run_one(box, t, 1024, 768, 16, 0, r"SYSTEM\x\Glide", args, versions))


def test_run_one_fails_a_plus_ours_ue1_cell_that_ran_system32s_glide(bench, tmp_path, monkeypatch, capsys):
    """The defect itself: a +ours UE1 cell whose g2on3 loaded system32's Glide 3 used to be an
    "ok" row under the candidate's md5. It is a driver-mismatch now, carrying system32's md5,
    with the reason in the run log; the same cell that ran the staged file is ok and says so."""
    cand, sys32 = b"candidate h5 glide 094i", b"system32 0.94g"
    monkeypatch.setattr(bench, "CLEANROOM_GLIDE_H5", tmp_path / "glide3x_h5.dll")
    (tmp_path / "glide3x_h5.dll").write_bytes(cand)
    t = bench.TITLES["ut"]("glide+ours")
    staged = rf"{t.root}\System\glide3x.dll"
    cmd5, smd5 = hashlib.md5(cand).hexdigest(), hashlib.md5(sys32).hexdigest()
    versions = {"effective": {t.tid: {"glide3x": {"path": staged, "md5": cmd5}}}}
    try:
        box = _G2Box({**_ini_files(t), SYS32_G3: sys32})
        box.on_launch = _game(t, _over(SYS32_G3))
        row = _run(bench, t, box, tmp_path, monkeypatch, versions=versions)
        out = capsys.readouterr().out
        assert row["avg_fps"] == 55.5
        assert row["status"] == "driver-mismatch", row
        assert row["glide3x_md5"] == smd5 and "DRIVER MISMATCH (g2on3)" in row["notes"]
        assert "!!! DRIVER MISMATCH (g2on3)" in out and f"glide3x.dll md5 {smd5[:12]}" in out
        # the batch the box ran pointed g2on3 at the staged file
        assert f"set FX_G2ON3_GLIDE3={staged}".encode() in box.files[t.bat]
        stem = bench.run_stem(t.tid, "1024x768", 16, 0)
        assert versions["g2on3"][stem][-1]["status"] == "driver-mismatch"
        assert json.loads((tmp_path / "versions.json").read_text())["g2on3"][stem][-1]["md5"] == smd5
        assert (tmp_path / f"{stem}-g2on3.txt").read_bytes() == _over(SYS32_G3).encode()
        # nothing of the check inside the timed window: LAUNCH .. the close
        i_launch = box.calls.index(("text", f"LAUNCH {t.bat}"))
        i_close = next(i for i, c in enumerate(box.calls) if i > i_launch and c[0] == "exec"
                       and "taskkill /im" in c[1])
        window = box.calls[i_launch + 1:i_close]
        assert window == [("download", t.log)], window
        assert box.calls.index(("download", t._g2on3["log"]), i_close) > i_close

        # the same cell, on a g2on3 that did load the staged file
        box = _G2Box({**_ini_files(t), SYS32_G3: sys32})
        box.on_launch = _game(t, _over(staged))
        row = _run(bench, t, box, tmp_path, monkeypatch, versions=versions)
        out = capsys.readouterr().out
        assert row["status"] == "ok" and row["glide3x_md5"] == cmd5, row
        assert f"g2on3 0.1 ran over {staged}" in row["notes"]
        assert f"glide3x.dll md5 {cmd5[:12]} - the Glide 3 this cell expected" in out
        assert len(versions["g2on3"][stem]) == 2

        # no log at all: not verified, failed
        box = _G2Box({**_ini_files(t), SYS32_G3: sys32})
        box.on_launch = _game(t, None)
        row = _run(bench, t, box, tmp_path, monkeypatch, versions=versions)
        assert row["status"] == "driver-unverified" and row["glide3x_md5"] == cmd5, row
        assert "!!! GLIDE 3 NOT VERIFIED (g2on3)" in capsys.readouterr().out
    finally:
        bench.STAGED_LOCAL_GLIDE.discard(staged)


def test_run_one_on_a_plain_glide_cell_and_on_a_failed_cell(bench, tmp_path, monkeypatch, capsys):
    """A plain Glide cell that ran system32's Glide 3 is ok and carries its md5 read back. A cell
    with no fps line keeps its own failure status; the verdict rides in its notes."""
    sys32 = b"system32 0.94g"
    t = bench.TITLES["ut"]("glide")
    box = _G2Box({**_ini_files(t), SYS32_G3: sys32})
    box.on_launch = _game(t, REAL_SYS32_LOG)
    row = _run(bench, t, box, tmp_path, monkeypatch,
               versions={"effective": {t.tid: {"glide3x": {"md5": hashlib.md5(sys32).hexdigest()}}}})
    assert row["status"] == "ok" and row["glide3x_md5"] == hashlib.md5(sys32).hexdigest(), row
    assert f"set FX_G2ON3_LOG={t.root}\\System\\{bench.G2ON3_LOG_NAME}".encode() in box.files[t.bat]
    assert b"FX_G2ON3_GLIDE3" not in box.files[t.bat]

    box = _G2Box({**_ini_files(t), SYS32_G3: sys32})
    box.on_launch = _game(t, "glide3x.dll NOT FOUND (beside glide2x.dll, system dir, FX_G2ON3_GLIDE3) "
                             "- every call fails\r\n", fps=False)
    row = _run(bench, t, box, tmp_path, monkeypatch, max_run=0.3)
    assert row["status"] == "no-fps-line(see raw log)", row
    assert "DRIVER MISMATCH (g2on3)" in row["notes"] and "NOT FOUND" in row["notes"]
    capsys.readouterr()


def test_run_one_leaves_the_opengl_ue1_lane_as_it_was(bench, tmp_path, monkeypatch):
    """No g2on3 in the OpenGL path: no log set, deleted, read or hashed, no note, status ok."""
    t = bench.TITLES["ut"]("opengl")
    box = _G2Box(_ini_files(t))
    box.on_launch = _game(t, None, banner="")
    row = _run(bench, t, box, tmp_path, monkeypatch, versions={})
    assert row["status"] == "ok" and "g2on3" not in (row.get("notes") or "")
    assert not box.touched(bench.G2ON3_LOG_NAME) and not box.touched("FX_G2ON3")
    # the lane still clears a stray System\glide3x.dll (_stage_glide), and nothing more: no
    # Glide 3 is downloaded or sized for a verdict
    assert [c[0] for c in box.touched("glide3x.dll")] == ["exec"]
    assert not box.touched("(for %I")
    assert b"FX_G2ON3" not in box.files[t.bat]


def test_run_one_applies_the_verdict_on_both_branches_after_the_close(bench):
    run = inspect.getsource(bench.run_one)
    i_kill = run.index("await graceful_kill(box, title.proc, wait_s=wait)")
    i_art = run.index('artifacts = getattr(title, "artifacts", None)')
    i_chk = run.index("g2 = await g2on3_after_cell(")
    i_fail = run.index("    if not parsed:\n")
    assert i_kill < i_art < i_chk < i_fail
    assert "not unkillable" in run[i_chk:i_fail]
    fail = run[i_fail:run.index("    row.update(parsed)\n")]
    assert "add_note(row, shot_note)\n        apply_g2on3(row, g2, set_status=False)" in fail
    ok = run[run.index("    row.update(parsed)\n"):]
    assert ok.index('("verify_texcomp", "wrong-texture-compression")') < ok.index("apply_g2on3(row, g2)\n") \
        < ok.index("fps   [")
    assert '"driver-unverified",' in ok[ok.index("fps   ["):]


# --------------------------------------------------------------------------- #
# 6. the claim: versions.json and the run log say how the Glide 3 is chosen
# --------------------------------------------------------------------------- #

def test_the_title_claim_says_how_g2on3_chooses_and_the_false_comment_is_gone(bench, monkeypatch):
    t = bench.TITLES["deusex"]("glide+ours")
    box = _G2Box({SYS32_G3: b"s", rf"{t.root}\System\glide3x.dll": b"c"})

    async def reg(b):
        return r"C:\WINDOWS\system32\retroicd.dll", "registered: test"
    monkeypatch.setattr(bench, "registered_icd", reg)
    eff = asyncio.run(bench.collect_effective_drivers(box, t))
    assert "FX_G2ON3_GLIDE3" in eff["glide3x_source"] and eff["glide3x"]["path"].endswith(r"System\glide3x.dll")
    assert "system32" in asyncio.run(bench.collect_effective_drivers(box, bench.TITLES["deusex"]("glide")))[
        "glide3x_source"]
    for k in ("cs16", "quake3"):
        assert "glide3x_source" not in asyncio.run(bench.collect_effective_drivers(box, bench.TITLES[k]()))
    amain = inspect.getsource(bench.amain)
    assert "eff['glide3x_source']" in amain and 'eff.get("glide3x_source")' in amain
    src = inspect.getsource(bench.Unreal1.__init__)
    assert "whose glide3x.dll import resolves from the exe's folder first - so this one file" not in src
    assert "FX_G2ON3_GLIDE3" in src and "never from" in src


# --------------------------------------------------------------------------- #
# 7. loading is not drawing: the game must have opened its Glide window on it
# --------------------------------------------------------------------------- #

def test_the_real_log_fixture_is_the_evidence_file_byte_for_byte(bench):
    """The fixture claims to be .124's real log; this holds it to that (it was not: its second
    open read 3+1). Both real g2on3 logs on record judge ok, with their windows counted."""
    if not REAL_LOG_FILE.is_file():
        pytest.skip(f"{REAL_LOG_FILE} is not in this checkout - the fixture was NOT checked against it")
    assert REAL_LOG_FILE.read_bytes() == REAL_SYS32_LOG.encode()
    g = bench.g2on3_verdict(REAL_LOG_FILE.read_bytes().decode("latin-1"), SYS32_G3)
    assert g["status"] == "ok" and g["opens"] == 2 and g["ctx"] == "6e4b3574", g
    carma = REAL_LOG_FILE.parent.parent / "h5_carma2" / "g2on3.log"
    g = bench.g2on3_verdict(carma.read_bytes().decode("latin-1"), SYS32_G3)
    assert g["status"] == "ok" and g["opens"] == 1 and g["ctx"] == "6e4b3574", g


def test_a_glide_3_that_was_loaded_but_never_drawn_on_is_not_verified(bench):
    """g2on3 writes "over" when it LOADS a Glide 3 and one grSstWinOpen line per window, with the
    context (00000000: the window did not open). No window, or a last open that failed, means
    the timedemo did not draw through that Glide 3 (UE1 falls back to software and still prints
    an average) - unverified, never ok. A failed open followed by a good one is fine."""
    v = bench.g2on3_verdict
    staged = r"C:\Games\UnrealTournament436\System\glide3x.dll"
    none = v(_over(staged, opened=False), staged)
    assert none["status"] == "driver-unverified" and "never opened a Glide window" in none["why"]
    assert none["opens"] == 0 and none["ctx"] is None and none["loaded"] == staged
    failed = v(_over(staged, opened=False) + OPEN_FAILED, staged)
    assert failed["status"] == "driver-unverified" and "failed (ctx 00000000)" in failed["why"]
    assert failed["opens"] == 1 and failed["ctx"] == "00000000"
    # the LAST open decides: good then failed is unverified, failed then good is ok
    assert v(_over(staged) + OPEN_FAILED, staged)["status"] == "driver-unverified"
    ok = v(_over(staged, opened=False) + OPEN_FAILED + OPEN, staged)
    assert ok["status"] == "ok" and ok["opens"] == 2 and ok["ctx"] == "6e4b3574"
    # g2on3's own words for a re-open, and a close, are not opens
    assert v(_over(staged, opened=False) + "grSstWinOpen while open - closing the old context first\r\n"
             "grSstWinClose ctx 6e4b3574\r\n", staged)["status"] == "driver-unverified"
    # the wrong Glide 3 is still a mismatch, window or not
    assert v(_over(SYS32_G3, opened=False), staged)["status"] == "driver-mismatch"
    assert bench.g2on3_line(none).startswith("    !!! GLIDE 3 NOT VERIFIED (g2on3)")


def test_every_over_line_and_every_failure_line_counts_wherever_it_sits(bench):
    """Two processes appending, or a load and a failure, in one log: the wrong file FIRST and
    the right one last is still a mismatch; a NOT FOUND beside an over line is a mismatch."""
    v = bench.g2on3_verdict
    staged = r"C:\Games\UnrealGold\System\glide3x.dll"
    first = v(_over(SYS32_G3) + _over(staged), staged)
    assert first["status"] == "driver-mismatch" and SYS32_G3 in first["why"], first
    nf = v(_over(staged) + "glide3x.dll NOT FOUND (beside glide2x.dll, system dir, FX_G2ON3_GLIDE3) "
           "- every call fails\r\n", staged)
    assert nf["status"] == "driver-mismatch" and "NOT FOUND" in nf["why"], nf


def test_the_window_count_reaches_versions_json(bench, tmp_path, monkeypatch, capsys):
    """versions.json keeps how many windows g2on3 opened and the last context, beside the path."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    t = bench.TITLES["ut99"]("glide")
    box = _G2Box({**_ini_files(t), SYS32_G3: b"sys"})
    asyncio.run(t.prepare(box, 1024, 768, 16, {}))
    box.files[t._g2on3["log"]] = REAL_SYS32_LOG.encode()
    versions = {}
    g = asyncio.run(bench.g2on3_after_cell(box, t, SimpleNamespace(outdir=tmp_path), "st", G2ON3_BANNER,
                                           "", True, versions))
    rec = versions["g2on3"]["st"][-1]
    assert g["status"] == "ok" and rec["opens"] == 2 and rec["ctx"] == "6e4b3574", rec
    assert json.loads((tmp_path / "versions.json").read_text())["g2on3"]["st"][-1]["opens"] == 2
    capsys.readouterr()


# --------------------------------------------------------------------------- #
# 8. what a cell's own --env may name: one file, by an absolute drive path
# --------------------------------------------------------------------------- #

GOOD_LOGS = ("", r"C:\vcr\g2on3_ue1gate_ug_a1.log", r"C:\RETRO_AGENT\cr\g2on3_fs_ut_fs.log",
             r"C:\Games\UnrealTournament436\System\V56KG2ON3.LOG", r"D:\some dir\g2on3.txt")
GOOD_G3S = ("", r"C:\Games\UnrealTournament436\System\glide3x.dll", r"C:\Games\UnrealGold\System\glide3x.dll",
            r"C:\Games\DeusEx\System\glide3x.dll", r"C:\WINDOWS\system32\glide3x.dll", r"C:\vcr\g3cand\GLIDE3X.DLL")
BAD_LOGS = {
    r"C:\vcr": "extension",                       # a folder, most likely: del /q would empty it
    "C:\\vcr\\": "ends in",
    r"C:\vcr\*.log": "wildcard",
    r"C:\vcr\g2on3_?.log": "wildcard",
    "g2on3.log": "absolute",                      # the agent and g2on3 resolve it differently
    r"System\g2on3.log": "absolute",
    r"\vcr\g2on3.log": "absolute",
    r"C:g2on3.log": "absolute",
    r"\\server\share\g2on3.log": "absolute",
    " C:\\vcr\\g2on3.log": "white space",
    "C:\\vcr\\g2on3.log ": "white space",
    "C:/vcr/g2on3.log": "backslashes",
    r"C:\vcr\a&b.log": "cmd acts on",
    'C:\\vcr\\a"b.log': "cmd acts on",
    r"C:\%TEMP%\g2on3.log": "cmd acts on",
    r"C:\vcr\a^b.log": "cmd acts on",
    r"C:\vcr (old)\g2on3.log": "cmd acts on",
    r"C:\vcr\\g2on3.log": "empty folder",
}
BAD_G3S = {r"C:\vcr\glide3x": ".dll", r"C:\vcr\glide3x.dl_": ".dll", "glide3x.dll": "absolute",
           r"C:\vcr\*.dll": "wildcard", "C:\\vcr\\": "ends in"}


def test_g2on3_value_problem_takes_one_file_by_an_absolute_drive_path(bench):
    """Every value the queued cells use is taken (perf_1221/perf_1222: blank, the three staged
    System\\glide3x.dll, C:\\vcr\\g2on3_<step>_<cell>.log, C:\\RETRO_AGENT\\cr\\g2on3_fs_<cell>.log);
    a folder, a wildcard, a relative path or a character cmd acts on is not."""
    p = bench.g2on3_value_problem
    for v in GOOD_LOGS:
        assert p("FX_G2ON3_LOG", v) is None, v
    for v in GOOD_G3S:
        assert p("FX_G2ON3_GLIDE3", v) is None, v
    for v, why in BAD_LOGS.items():
        got = p("FX_G2ON3_LOG", v)
        assert got and why in got, (v, got)
    for v, why in BAD_G3S.items():
        got = p("FX_G2ON3_GLIDE3", v)
        assert got and why in got, (v, got)
    # the name is cmd's, case and all
    assert p("fx_g2on3_glide3", r"C:\vcr\glide3x") and p("Fx_G2on3_Log", r"C:\vcr")


def test_g2on3_names_are_matched_as_cmd_matches_them(bench):
    """cmd's names are case-insensitive: `set fx_g2on3_log=X` IS FX_G2ON3_LOG. A cell spelling a
    name its own way must not get a second line from the bench (cmd would take the bench's, the
    last), and the plan must use the cell's value."""
    assert bench.cmd_env_value({"a": "1", "B": "2", "A": "3"}, "A") == (["a", "A"], "3")
    assert bench.cmd_env_value({}, "A") == ([], None)
    mine, other = r"C:\vcr\g2on3_x.log", r"C:\vcr\g3cand\glide3x.dll"
    for key in UE1_KEYS:
        t = bench.TITLES[key]("glide+ours")
        env = {"fx_g2on3_log": mine, "Fx_G2on3_Glide3": other}
        bat = t.launch_bat(env).split("\r\n")
        sets = [ln for ln in bat if ln.lower().startswith(("set fx_g2on3_log=", "set fx_g2on3_glide3="))]
        assert sets == [f"set fx_g2on3_log={mine}", f"set Fx_G2on3_Glide3={other}"], (key, sets)
        plan = t.g2on3_plan(env)[1]
        assert plan["log"] == mine and plan["expected"] == other, (key, plan)
        assert plan["log_from_env"] and plan["glide3_from_env"], key
        # a blank, in any case, unsets: system32 expected, nothing added
        plan = t.g2on3_plan({"fx_g2on3_glide3": ""})[1]
        assert plan["expected"] == SYS32_G3 and plan["glide3_from_env"], key
        assert not [ln for ln in t.launch_bat({"fx_g2on3_glide3": ""}).split("\r\n")
                    if ln.startswith("set FX_G2ON3_GLIDE3=")], key
        # the same name twice, in two spellings: refused (which one the cell meant is not known)
        probs = t.g2on3_env_problems({"FX_G2ON3_LOG": mine, "fx_g2on3_log": mine})
        assert probs and "set 2 times" in probs[0], (key, probs)


def test_prepare_refuses_an_unusable_g2on3_value_before_it_deletes_anything(bench, monkeypatch):
    """Defense behind main(): a cell whose own FX_G2ON3_LOG / FX_G2ON3_GLIDE3 cannot be used never
    reaches the del, nor the launch; the OpenGL and D3D lanes, where no g2on3 reads the names,
    pass them through as before."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    for key in UE1_KEYS:
        for api in ("glide", "glide+ours"):
            t = bench.TITLES[key](api)
            for env in ({"FX_G2ON3_LOG": r"C:\vcr"}, {"FX_G2ON3_LOG": r"C:\vcr\*.log"},
                        {"fx_g2on3_log": "g2on3.log"}, {"FX_G2ON3_GLIDE3": "glide3x.dll"}):
                box = _G2Box({**_ini_files(t), r"C:\vcr\keep.log": b"keep"})
                t._g2on3 = {"stale": True}
                with pytest.raises(bench.RetroProtocolError, match="nothing deleted"):
                    asyncio.run(t.prepare(box, 1024, 768, 16, env))
                assert not [c for c in box.calls if c[0] == "exec" and "del " in c[1]], (key, api, env)
                assert not [c for c in box.calls if c[0] == "upload" and c[1] == t.bat], (key, api, env)
                assert t._g2on3 is None and box.files[r"C:\vcr\keep.log"] == b"keep", (key, api, env)
        for api in ("opengl", "d3d"):
            t = bench.TITLES[key](api)
            assert t.g2on3_env_problems({"FX_G2ON3_LOG": r"C:\vcr"}) == [], (key, api)


def test_prepare_never_empties_a_folder_named_as_the_log(bench, monkeypatch):
    """A log path that passes every check here can still be a FOLDER on the box (a folder named
    x.log). `del /f /q <folder>` would delete every file in it without asking: the del runs in
    the same command as a folder test, and the cell stops with the folder's files untouched."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    for key in UE1_KEYS:
        t = bench.TITLES[key]("glide")
        log = rf"{t.root}\System\{bench.G2ON3_LOG_NAME}"
        box = _G2Box({**_ini_files(t), log + r"\inside.txt": b"keep"})
        box.folders.add(log)
        with pytest.raises(bench.RetroProtocolError, match="is a folder on the box"):
            asyncio.run(t.prepare(box, 1024, 768, 16, {}))
        assert box.files[log + r"\inside.txt"] == b"keep", key
        assert not [c for c in box.calls if c[0] == "upload" and c[1] == t.bat], key


def test_main_refuses_unusable_g2on3_values_before_the_box_is_touched(bench, monkeypatch, capsys):
    """amain quiesces the box before it reads --env, so main() refuses: a KEY with no '=' (it
    crashed amain after the quiesce), and a UE1 Glide cell's unusable FX_G2ON3_* value (prepare()
    deletes the log on the box). Other titles and the UE1 OpenGL/D3D lanes pass as before, and
    every value the queued cells use is taken."""
    ran = []

    async def fake_amain(args):
        ran.append(args)
        return 0
    monkeypatch.setattr(bench, "amain", fake_amain)

    def main(*argv):
        monkeypatch.setattr(sys, "argv", ["v56k_bench.py", "--host", "192.0.2.1", *argv])
        n = len(ran)
        with pytest.raises(SystemExit) as e:
            bench.main()
        return e.value.code, len(ran) > n, capsys.readouterr().err

    refused = [
        ("--titles", "ut99:glide+ours", "--env", r"FX_G2ON3_LOG=C:\vcr"),
        ("--titles", "deusex", "--env", "fx_g2on3_glide3=glide3x.dll"),
        ("--titles", "quake3,unrealgold:glide", "--env", r"FX_G2ON3_LOG=C:\vcr\*.log"),
        ("--titles", "ut", "--env", r"FX_G2ON3_LOG=C:\a.log", "--env", r"fx_g2on3_log=C:\b.log"),
        ("--titles", "ut99:glide", "--env", "FX_GLIDE_SWAPINTERVAL"),
        ("--titles", "quake3", "--env", "NOEQUALS"),
    ]
    for argv in refused:
        code, reached, err = main(*argv)
        assert code == 2 and not reached, (argv, code, err)
        assert ("FX_G2ON3" in err.upper()) or ("KEY=VAL" in err), (argv, err)
    taken = [
        ("--titles", "quake3", "--env", r"FX_G2ON3_LOG=C:\vcr"),           # not a UE1 title
        ("--titles", "ut:opengl,deusex:d3d", "--env", r"FX_G2ON3_LOG=C:\vcr"),
        ("--titles", "ut99:glide+ours", "--env", r"FX_G2ON3_GLIDE3=C:\Games\UnrealTournament436\System\glide3x.dll",
         "--env", r"FX_G2ON3_LOG=C:\RETRO_AGENT\cr\g2on3_fs_ut_fs.log"),
        ("--titles", "unrealgold:glide+ours", "--env", "FX_G2ON3_GLIDE3=", "--env",
         r"FX_G2ON3_LOG=C:\vcr\g2on3_ue1gate_ug_a1.log"),
        ("--titles", "ut99:glide", "--env", "FX_GLIDE_SWAPINTERVAL=0"),
    ]
    for argv in taken:
        code, reached, err = main(*argv)
        assert code == 0 and reached, (argv, code, err)


def test_main_checks_exactly_the_titles_that_build_an_unreal1(bench):
    """main() builds only UE1_TIDS to check them: a new UE1 title missing from that list would
    reach the box with an unchecked log path."""
    ue1 = set()
    for key, make in bench.TITLES.items():
        for api in (None, "glide", "glide+ours", "opengl", "d3d"):
            try:
                t = make(api) if api else make()
            except (Exception, SystemExit):
                continue
            if isinstance(t, bench.Unreal1):
                ue1.add(key)
    assert ue1 == set(bench.UE1_TIDS) == set(UE1_KEYS)
    probs = bench.ue1_g2on3_env_problems([(k, None) for k in bench.TITLES], {"FX_G2ON3_LOG": r"C:\vcr"})
    assert len(probs) == len(UE1_KEYS) and all("FX_G2ON3_LOG" in p for p in probs), probs
    # a spec that cannot be built is left to amain, as before
    assert bench.ue1_g2on3_env_problems([("ut", "nosuchapi")], {"FX_G2ON3_LOG": r"C:\vcr"}) == []


# --------------------------------------------------------------------------- #
# 9. the check's edges: a raising check, a foreign Glide 2 end to end, an earlier attempt's log
# --------------------------------------------------------------------------- #

def test_a_check_that_raises_still_reads_the_game_logs_banner(bench, tmp_path, capsys):
    """The exception path judges as glide_load_check would without a log: a plain cell whose game
    bound AmigaMerlin's glide2x had no g2on3 in its path - a note, not a failure; a +ours cell, or
    one that bound g2on3, is unverified and says why."""
    for api, raw, want in (("glide", AM_BANNER, "not-g2on3"), ("glide+ours", AM_BANNER, "driver-unverified"),
                           ("glide", G2ON3_BANNER, "driver-unverified")):
        t = bench.TITLES["ut99"](api)
        t._g2on3 = t.g2on3_plan({})[1]

        async def broken(*a, **k):
            raise OSError("disk full")
        t.glide_load_check = broken
        g = asyncio.run(bench.g2on3_after_cell(_G2Box(), t, SimpleNamespace(outdir=tmp_path), "st", raw,
                                               "", True, {}))
        assert g["status"] == want, (api, raw, g)
        assert "OSError: disk full" in bench.g2on3_note(g), (api, g)
        row = {"status": "ok", "notes": "", "glide3x_md5": ""}
        bench.apply_g2on3(row, g)
        assert row["status"] == ("ok" if want == "not-g2on3" else want), (api, row)
    capsys.readouterr()


def test_run_one_files_a_plain_cell_that_bound_another_glide2x_as_ok_with_a_note(bench, tmp_path,
                                                                                 monkeypatch, capsys):
    """The H8 A/B arm stages AmigaMerlin's glide2x beside the exe: the game never loads g2on3, so
    there is no g2on3 log. A plain cell is still an ok row, noted; the game log's banner is what
    says so (run_one hands the check the raw game log)."""
    t = bench.TITLES["ut"]("glide")
    claim = hashlib.md5(b"system32 0.94g").hexdigest()
    box = _G2Box({**_ini_files(t), SYS32_G3: b"system32 0.94g"})
    box.on_launch = _game(t, None, banner=AM_BANNER)
    row = _run(bench, t, box, tmp_path, monkeypatch,
               versions={"effective": {t.tid: {"glide3x": {"md5": claim}}}})
    assert row["status"] == "ok" and row["avg_fps"] == 55.5, row
    assert "not g2on3" in row["notes"] and "2.70 1.00.01.0106GXP" in row["notes"], row["notes"]
    assert row["glide3x_md5"] == claim
    assert "(no g2on3 in this cell:" in capsys.readouterr().out


def test_an_empty_log_beside_another_glide2x_on_plus_ours_is_unverified(bench, tmp_path, monkeypatch):
    """The data path: g2on3's log was fetched and is EMPTY, and the game bound AmigaMerlin's
    glide2x. A +ours cell cannot show it ran the candidate - unverified, never a plain note."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    t = bench.TITLES["deusex"]("glide+ours")
    box = _G2Box(_ini_files(t))
    asyncio.run(t.prepare(box, 1024, 768, 16, {}))
    box.files[t._g2on3["log"]] = b""
    g = asyncio.run(t.glide_load_check(box, tmp_path, "dx_empty", AM_BANNER))
    assert g["status"] == "driver-unverified" and g["log_saved"], g


def test_an_earlier_attempts_g2on3_log_never_stands_under_this_cells_name(bench, tmp_path, monkeypatch, capsys):
    """<stem>-g2on3.txt is THIS attempt's log or nothing: an earlier attempt's is moved into
    diag/ before the check, so a check that reads nothing (the game could not be closed) leaves
    no stale lines under the cell's name, and a second earlier one in the same second is kept
    beside the first, not over it."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    monkeypatch.setattr(bench.time, "strftime", lambda *a, **k: "120000")
    t = bench.TITLES["ut99"]("glide+ours")
    box = _G2Box(_ini_files(t))
    asyncio.run(t.prepare(box, 1024, 768, 16, {}))
    args = SimpleNamespace(outdir=tmp_path)
    kept = tmp_path / "st-g2on3.txt"
    kept.write_bytes(b"attempt 1")
    g = asyncio.run(bench.g2on3_after_cell(box, t, args, "st", G2ON3_BANNER, "", False, {}))
    assert g["status"] == "driver-unverified" and not kept.exists()
    assert (tmp_path / "diag" / "st-g2on3-earlier-120000.txt").read_bytes() == b"attempt 1"
    kept.write_bytes(b"attempt 2")
    box.files[t._g2on3["log"]] = b"attempt 3 " + _over(r"C:\x\glide3x.dll").encode()
    asyncio.run(bench.g2on3_after_cell(box, t, args, "st", G2ON3_BANNER, "", True, {}))
    assert kept.read_bytes().startswith(b"attempt 3")
    assert (tmp_path / "diag" / "st-g2on3-earlier-120000.txt").read_bytes() == b"attempt 1"
    assert (tmp_path / "diag" / "st-g2on3-earlier-120000-2.txt").read_bytes() == b"attempt 2"
    assert "kept as diag/st-g2on3-earlier-120000-2.txt" in capsys.readouterr().out
    # off the Glide lane there is no check, and nothing is moved
    gl = bench.TITLES["ut99"]("opengl")
    (tmp_path / "gl-g2on3.txt").write_bytes(b"x")
    assert asyncio.run(bench.g2on3_after_cell(box, gl, args, "gl", "", "", True, {})) is None
    assert (tmp_path / "gl-g2on3.txt").exists()


def test_an_earlier_attempts_versions_entry_follows_its_log_into_diag(bench, tmp_path, monkeypatch, capsys):
    """A retried cell keeps both attempts in versions.json, each naming its saved log by path.
    When the earlier attempt's log is moved into diag/, its entry follows it there - and says
    None once the log had to be deleted - so no entry names a file that holds another attempt's
    lines (or nothing)."""
    monkeypatch.setattr(bench, "_stage_local_glide", _no_stage)
    monkeypatch.setattr(bench.time, "strftime", lambda *a, **k: "120000")
    t = bench.TITLES["ut99"]("glide")
    box = _G2Box({**_ini_files(t), SYS32_G3: b"sys"})
    asyncio.run(t.prepare(box, 1024, 768, 16, {}))
    args, versions = SimpleNamespace(outdir=tmp_path), {}
    kept = tmp_path / "st-g2on3.txt"

    def attempt(text, reachable=True):
        if text is not None:
            box.files[t._g2on3["log"]] = text.encode()
        return asyncio.run(bench.g2on3_after_cell(box, t, args, "st", G2ON3_BANNER, "", reachable,
                                                  versions))

    g1 = attempt(REAL_SYS32_LOG)
    assert g1["status"] == "ok" and versions["g2on3"]["st"][0]["log_saved"] == str(kept)
    attempt(None, reachable=False)                      # the game could not be closed: no log read
    first, second = versions["g2on3"]["st"]
    moved = tmp_path / "diag" / "st-g2on3-earlier-120000.txt"
    assert first["log_saved"] == str(moved) and moved.read_bytes() == REAL_SYS32_LOG.encode()
    assert second["log_saved"] is None and not kept.exists()
    on_disk = json.loads((tmp_path / "versions.json").read_text())["g2on3"]["st"]
    assert on_disk[0]["log_saved"] == str(moved), on_disk
    # a third attempt reads its log; a fourth finds the third's could not be moved, only deleted
    attempt(REAL_SYS32_LOG)
    assert versions["g2on3"]["st"][2]["log_saved"] == str(kept)

    def no_rename(self, target):
        raise OSError("no rename here")
    monkeypatch.setattr(type(kept), "rename", no_rename)
    attempt(None, reachable=False)
    st = versions["g2on3"]["st"]
    assert st[2]["log_saved"] is None and not kept.exists(), st
    assert st[0]["log_saved"] == str(moved)              # the first attempt's entry is left alone
    assert "could not be kept" in capsys.readouterr().out
