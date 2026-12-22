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

# perf_1219/library_b3/h5_ugold/g2on3.log (.124, 2026-12-19), byte for byte
REAL_SYS32_LOG = ("g2on3 0.1 over C:\\WINDOWS\\system32\\glide3x.dll\r\n"
                  "grSstWinOpen(hwnd 000d00d6, res 12, ref 7, cf 1, org 0, 3+1) -> ctx 6e4b3574\r\n"
                  "grSstWinClose ctx 6e4b3574\r\n"
                  "grSstWinOpen(hwnd 000d00d6, res 8, ref 7, cf 1, org 0, 3+1) -> ctx 6e4b3574\r\n")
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


def _over(path, ver="0.1"):
    return f"g2on3 {ver} over {path}\r\n"


def _sets(bat, name):
    return [ln for ln in bat.split("\r\n") if ln.startswith(f"set {name}=")]


class _G2Box:
    """An agent over an in-memory file table, enough for prepare(), the g2on3 check and
    run_one: every call recorded in order. `undeletable` paths survive `del`; `unreadable` ones
    are there but DOWNLOAD fails (Box.download answers None, as for a missing file); `unclear`
    ones make the existence probe answer nonsense. `on_launch` is the game: it runs at LAUNCH and
    may write the game log and g2on3's log."""

    def __init__(self, files=None):
        self.files = dict(files or {})
        self.calls = []
        self.undeletable, self.unreadable, self.unclear = set(), set(), set()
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
            there = p in self.files or p in self.unreadable
            return "V56K-CFG-PRESENT\r\n" if there else "V56K-CFG-ABSENT\r\n"
        m = re.search(r'if exist "([^"]+)" \(for %I', cmd)         # file_identity's size probe
        if m:
            d = self.files.get(m.group(1))
            return f"{len(d)}\r\n" if d is not None else "-\r\n"
        m = re.search(r'del /f /q "([^"]+)"', cmd)
        if m:
            if m.group(1) not in self.undeletable:
                self.files.pop(m.group(1), None)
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
    # which file it found is not known
    asyncio.run(t.prepare(box, 1024, 768, 16, {"FX_G2ON3_GLIDE3": "glide3x.dll"}))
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
