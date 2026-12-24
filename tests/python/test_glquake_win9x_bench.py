"""glquake_win9x_bench.py must keep a run that failed before it produced a
number. Measured on .243 2026-09-28: Quake II's LAUNCH was refused (agent
1.89.1, CreateProcess error 31) and the run came back as a bare {"error"}; the
CSV writer's r["asked"] then raised KeyError and the session's OTHER results
were lost with it. A failed cell is a result too - it becomes status "fail"."""
import asyncio
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "scripts" / "benchmarks"


def load():
    sys.path.insert(0, str(BENCH))
    spec = importlib.util.spec_from_file_location("glquake_win9x_bench", BENCH / "glquake_win9x_bench.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def args(**kw):
    a = dict(game="quake2", ref="gl", exe="GLQUAKE.EXE", gl_driver="3dfxgl", card="Voodoo2",
             notes="", basedir=r"C:\games\Quake2Win9x", bpp=16, timeout=5, poll=0, settle=0)
    a.update(kw)
    return types.SimpleNamespace(**a)


def refused(m, monkeypatch):
    async def fake_cmd(c, text, **kw):
        if text.startswith("LAUNCH"):
            return 0xFF, b"ERR CreateProcess failed: 31"
        return 0, b"OK"

    async def no_sleep(_):
        return None
    monkeypatch.setattr(m, "cmd", fake_cmd)
    monkeypatch.setattr(m.asyncio, "sleep", no_sleep)


def test_a_refused_quake2_launch_still_makes_a_fail_row(monkeypatch):
    m = load()
    refused(m, monkeypatch)
    a = args()
    res = asyncio.run(m.one_run_q2(None, a, 640, 480, "demo1"))
    assert res["demo"] == "demo1" and res["asked"] == "640x480x16", res
    assert "LAUNCH failed" in res["error"]
    row = m.csv_row(res, a, {}, "20260928")
    assert row["status"] == "fail" and row["res"] == "640x480" and "LAUNCH failed" in row["notes"]


def test_a_refused_glquake_launch_still_makes_a_fail_row(monkeypatch):
    m = load()
    refused(m, monkeypatch)
    a = args(game="glquake", basedir=r"C:\games\Quake1")
    res = asyncio.run(m.one_run(None, a, 640, 480, "demo2"))
    assert res["demo"] == "demo2" and res["asked"] == "640x480x16", res
    row = m.csv_row(res, a, {"os": {"product": "Windows 98", "version": "4.10.2222"}}, "20260928")
    assert row["status"] == "fail" and row["os_build"] == "Windows 98 4.10.2222"


def test_rows_appended_to_an_older_csv_land_under_their_own_columns(tmp_path):
    """append_csv writes v56k_bench.CSV_COLS rows; a results.csv started before
    a column was added (texture_mode / texture_compression, 2026-12-15) is
    migrated first. Appended under the OLD header, every field after the new
    columns would shift by one in a file that still looks well-formed."""
    import csv
    m = load()
    cols = m._csv_cols()
    old = [c for c in cols if c not in ("texture_mode", "texture_compression")]
    assert len(old) == len(cols) - 2
    path = tmp_path / "voodoo2_x" / "results.csv"
    path.parent.mkdir()
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=old)
        w.writeheader()
        w.writerow({c: "" for c in old} | {"title": "Quake II", "status": "ok", "notes": "old row"})
    m.append_csv(str(path), [{"title": "GLQuake", "status": "fail", "notes": "new row"}])
    with path.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
        fh.seek(0)
        assert next(csv.reader(fh)) == cols
    assert [(r["title"], r["status"], r["notes"]) for r in rows] == [
        ("Quake II", "ok", "old row"), ("GLQuake", "fail", "new row")]
    assert path.with_suffix(".csv.pre-migration").exists()


# ---- --stage NAME=FILE (2026-12-21): another 3dfx MiniGL beside GLQuake for one invocation --------
# The tool reads the file already there, keeps it OUTSIDE the repo (a vendor binary must never reach a
# committed results folder), stages the new bytes and reads them back, and puts the original back -
# and reads it back - in a finally. These pin each of those against a fake agent.
import json as _json
import pytest

MZ_OLD = b"MZ" + b"old MiniGL" * 10
MZ_NEW = b"MZ" + b"new MiniGL" * 10


class FakeBox:
    """DIRLIST / DOWNLOAD / UPLOAD / DELETE / PROCLIST over a dict of remote paths."""
    def __init__(self, files, corrupt=(), unreadable=()):
        self.files = {k.upper(): v for k, v in files.items()}
        self.corrupt = {x.upper() for x in corrupt}
        self.unreadable = {x.upper() for x in unreadable}
        self.log = []
        self.uploads = {}               # every UPLOAD's bytes, last per path (a file may be deleted later)
        self.undeletable = set()

    async def cmd(self, c, text, **kw):
        self.log.append(text)
        verb, _, rest = text.partition(" ")
        key = rest.upper()
        if verb == "DIRLIST":
            pre = key.rstrip("\\") + "\\"
            ents = [{"name": k[len(pre):]} for k in self.files if k.startswith(pre) and "\\" not in k[len(pre):]]
            return 0, _json.dumps({"entries": ents}).encode()
        if verb == "DOWNLOAD":
            if key in self.files and key not in self.unreadable:
                return 1, self.files[key]
            return 0xFF, b"ERR cannot open"
        if verb == "UPLOAD":
            data = kw["binary_payload"]
            self.files[key] = (data[:-1] + b"X") if key in self.corrupt else data
            self.uploads[key] = data
            return 0, b"OK"
        if verb == "DELETE":
            if key not in self.undeletable:
                self.files.pop(key, None)
            return 0, b"OK"
        if verb == "PROCLIST":
            return 0, b"[]"
        return 0, b"OK"


def fake(m, monkeypatch, box):
    monkeypatch.setattr(m, "cmd", box.cmd)


def dll(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


def test_parse_stage_refuses_what_it_cannot_stage(tmp_path):
    m = load()
    good = dll(tmp_path, "mgl148.dll", MZ_NEW)
    assert m.parse_stage("opengl32.dll=" + good)[0] == "OPENGL32.DLL"
    for bad in ("OPENGL32.DLL", "OPENGL32TOOLONG.DLL=" + good, "OPENGL32.EXE=" + good,
                "..\\OPENGL32.DLL=" + good):
        with pytest.raises(ValueError):
            m.parse_stage(bad)
    with pytest.raises(ValueError):
        m.parse_stage("OPENGL32.DLL=" + dll(tmp_path, "notadll.dll", b"PK\x03\x04zip"))


def test_staging_keeps_the_original_outside_the_repo_and_puts_it_back(tmp_path, monkeypatch):
    m = load()
    box = FakeBox({r"E:\GAMES\Quake1\VOODOO\OPENGL32.DLL": MZ_OLD})
    fake(m, monkeypatch, box)
    keep = tmp_path / "keep"
    stages = [m.parse_stage("OPENGL32.DLL=" + dll(tmp_path, "mgl148.dll", MZ_NEW))]
    done = []
    asyncio.run(m.stage_files(None, r"E:\GAMES\Quake1\VOODOO", stages, done, keep_dir=str(keep)))
    assert box.files[r"E:\GAMES\QUAKE1\VOODOO\OPENGL32.DLL"] == MZ_NEW
    kept = list(keep.iterdir())
    assert len(kept) == 1 and kept[0].read_bytes() == MZ_OLD and m._md5(MZ_OLD) in kept[0].name
    assert done[0][2] == {"size": len(MZ_OLD), "md5": m._md5(MZ_OLD)}
    out = asyncio.run(m.restore_files(None, done))
    assert box.files[r"E:\GAMES\QUAKE1\VOODOO\OPENGL32.DLL"] == MZ_OLD
    assert out[r"E:\GAMES\Quake1\VOODOO\OPENGL32.DLL"] == {"after": m._md5(MZ_OLD), "ok": True}


def test_a_failure_part_way_still_restores_the_first_file(tmp_path, monkeypatch):
    """The second file reads back wrong: stage_files raises, and the FIRST file - already
    replaced - is in the caller's list, so the restore puts it back."""
    m = load()
    box = FakeBox({r"E:\G\V\OPENGL32.DLL": MZ_OLD, r"E:\G\V\GLIDE2X.DLL": MZ_OLD + b"g"},
                  corrupt=[r"E:\G\V\GLIDE2X.DLL"])
    fake(m, monkeypatch, box)
    stages = [m.parse_stage("OPENGL32.DLL=" + dll(tmp_path, "a.dll", MZ_NEW)),
              m.parse_stage("GLIDE2X.DLL=" + dll(tmp_path, "b.dll", MZ_NEW + b"g"))]
    done = []
    with pytest.raises(RuntimeError, match="did not read back"):
        asyncio.run(m.stage_files(None, r"E:\G\V", stages, done, keep_dir=str(tmp_path / "k")))
    assert len(done) == 2
    out = asyncio.run(m.restore_files(None, done))
    assert box.files[r"E:\G\V\OPENGL32.DLL"] == MZ_OLD
    assert out[r"E:\G\V\OPENGL32.DLL"]["ok"] is True


def test_an_unreadable_original_stops_before_anything_is_touched(tmp_path, monkeypatch):
    m = load()
    box = FakeBox({r"E:\G\V\OPENGL32.DLL": MZ_OLD}, unreadable=[r"E:\G\V\OPENGL32.DLL"])
    fake(m, monkeypatch, box)
    stages = [m.parse_stage("OPENGL32.DLL=" + dll(tmp_path, "a.dll", MZ_NEW))]
    with pytest.raises(RuntimeError, match="could not be read"):
        asyncio.run(m.stage_files(None, r"E:\G\V", stages, [], keep_dir=str(tmp_path / "k")))
    assert not [x for x in box.log if x.startswith(("DELETE", "UPLOAD"))]
    assert box.files[r"E:\G\V\OPENGL32.DLL"] == MZ_OLD


def test_a_file_that_was_not_there_is_removed_again(tmp_path, monkeypatch):
    m = load()
    box = FakeBox({r"E:\G\V\GLQUAKE.EXE": b"MZexe"})
    fake(m, monkeypatch, box)
    done = []
    asyncio.run(m.stage_files(None, r"E:\G\V", [m.parse_stage("GLIDE2X.DLL=" + dll(tmp_path, "g.dll", MZ_NEW))],
                              done, keep_dir=str(tmp_path / "k")))
    assert box.files[r"E:\G\V\GLIDE2X.DLL"] == MZ_NEW
    out = asyncio.run(m.restore_files(None, done))
    assert r"E:\G\V\GLIDE2X.DLL" not in box.files and out[r"E:\G\V\GLIDE2X.DLL"] == {"after": "absent", "ok": True}


def test_a_run_drawn_by_another_driver_does_not_count():
    m = load()
    assert m.renderer_check(None, "anything") is None
    assert m.renderer_check("3Dfx Interactive Voodoo^2", "3Dfx Interactive Voodoo^2(tm)") is None
    assert "another driver" in m.renderer_check("3Dfx Interactive Voodoo^2", "3Dfx Interactive Voodoo(tm)")
    assert "unknown" in m.renderer_check("3Dfx Interactive Voodoo^2", None)


def test_the_restore_runs_in_a_finally_around_the_runs():
    """Source pin: the matrix loop sits inside the try whose finally restores, so a run that raises
    (a dead agent, a KeyboardInterrupt) still puts the original back."""
    src = (BENCH / "glquake_win9x_bench.py").read_text()
    i = src.index("await stage_files(c, exedir, stages, staged")
    j = src.index("for part in a.matrix.split", i)
    k = src.index("finally:\n            if staged:\n                meta[\"game_local_after\"] = await restore_files(c, staged)", j)
    assert i < j < k


def test_hexen_ii_reads_its_log_from_data1_and_keeps_its_launcher_switches(monkeypatch):
    """Hexen II (glh2.exe) writes qconsole.log in DATA1 and its Voodoo launcher passes
    -heapsize 32768 -nocdaudio; a run that read ID1 would never see its timedemo line."""
    m = load()
    seen = []

    async def fake_cmd(c, text, **kw):
        seen.append(text)
        if text.startswith("LAUNCH"):
            return 0xFF, b"ERR stop here"
        return 0, b"OK"
    monkeypatch.setattr(m, "cmd", fake_cmd)
    a = args(game="glquake", basedir=r"E:\GAMES\HexenII", exe=r"VOODOO\GLH2.EXE", gamedir="DATA1",
             game_args="-heapsize 32768 -nocdaudio")
    asyncio.run(m.one_run(None, a, 640, 480, "demo1"))
    assert seen[0] == r"DELETE E:\GAMES\HexenII\DATA1\QCONSOLE.LOG"
    assert seen[1] == (r"LAUNCH E:\GAMES\HexenII\VOODOO\GLH2.EXE -basedir E:\GAMES\HexenII -width 640 "
                       r"-height 480 -bpp 16 -heapsize 32768 -nocdaudio -condebug +timedemo demo1")


def test_quake2s_3dfxgl_check_accepts_both_minigl_builds_and_nothing_else():
    """The library's Quake II trees carry MiniGL 1.48 since 2026-12-21; it says 'Voodoo^2(tm)'
    where the 3.20 media's build said 'Voodoo(tm)'. Accepting only the old string would turn
    every 3dfxgl run on .243 into an error; accepting anything would let 3dfx's ICD or the
    system opengl32 pass as the MiniGL."""
    m = load()
    assert m.q2_renderer_check("gl", "3dfxgl", "3Dfx Interactive Voodoo^2(tm)") is None
    assert m.q2_renderer_check("gl", "3dfxgl", "3Dfx Interactive Voodoo(tm)") is None
    assert "another driver" in m.q2_renderer_check("gl", "3dfxgl", "3Dfx/Voodoo2/Napalm-less")
    assert "another driver" in m.q2_renderer_check("gl", "3dfxgl", "GDI Generic")
    assert m.q2_renderer_check("gl", "3dfxvgl", "3Dfx/Voodoo2/Voodoo2 (tm)/2 TMUs/8 MB") is None
    assert "another driver" in m.q2_renderer_check("gl", "3dfxvgl", "3Dfx Interactive Voodoo^2(tm)")
    assert m.q2_renderer_check("soft", "3dfxgl", None) is None


# ---- --env NAME=VALUE (2026-12-24): the game's environment, set by C:\Q1B\RUN.BAT ----------------
# voodoo-cleanroom/voodoo2/plans/glq_nosound_1224.sh runs GLQuake with FX_GLIDE_SWAPINTERVAL=0.
# A LAUNCH child gets the agent's own environment, so the runner writes a batch that SETs the
# variable and starts the game. COMMAND.COM:
#   - keeps 127 characters of a batch line and drops the rest silently;
#   - expands % and redirects at < > |;
#   - deletes a variable on a SET with no value.
# Without --env the LAUNCH line must stay what it was, byte for byte.
import hashlib
import os
import re
import shlex
import shutil
import subprocess

KIT = b"MZ" + b"3dfx 3.02.02 kit" * 10
OURS = b"MZ" + b"our cvg glide2x" * 10
Q1 = r"E:\GAMES\Quake1"
Q1LOG = Q1 + r"\ID1\QCONSOLE.LOG"
SYSG = r"C:\WINDOWS\SYSTEM\GLIDE2X.DLL"
ENV0 = [("FX_GLIDE_SWAPINTERVAL", "0")]
RUN_BAT = (b"@echo off\r\n"
           b"rem written per run by glquake_win9x_bench.py\r\n"
           b"set FX_GLIDE_SWAPINTERVAL=0\r\n"
           b"E:\r\n"
           b"cd \\GAMES\\Quake1\r\n"
           b"VOODOO\\GLQUAKE.EXE -basedir E:\\GAMES\\Quake1 -width 640 -height 480 -bpp 16 -nosound -nocdaudio "
           b"-condebug +timedemo demo1\r\n")
QCONSOLE = (b"GL_VENDOR: 3Dfx\nGL_RENDERER: 3Dfx Interactive Voodoo^2(tm)\nGL_VERSION: 1.1\n"
            b"640x480x16 fullscreen\n969 frames 16.0 seconds 60.6 fps\n")
BATCH_LAUNCH = r"LAUNCH C:\WINDOWS\COMMAND.COM /E:4096 /C C:\Q1B\RUN.BAT"


async def _no_sleep(_):
    return None


def glq(**kw):
    """args() for a GLQuake run on .243's tree"""
    d = dict(game="glquake", basedir=Q1, exe=r"VOODOO\GLQUAKE.EXE", matrix="640x480:demo1,demo2")
    d.update(kw)
    return args(**d)


class GameBox(FakeBox):
    """FakeBox plus what a run needs:
    - LAUNCH writes `launch_writes` (qconsole.log);
    - PROCLIST names `procs`;
    - WINLIST answers `windows`, and fails when it is None;
    - REGREAD answers `reg` by key;
    - every PROCKILL is logged."""
    def __init__(self, files, launch_writes=None, procs=(), windows=(), reg=None, hw=None, **kw):
        super().__init__(files, **kw)
        self.hw = hw or {"agent_version": "1.106.2", "cpu": {"mhz": 166}}
        self.launch_writes = launch_writes or {}
        self.procs = list(procs)
        self.windows = windows
        self.reg = reg or {}

    async def cmd(self, c, text, **kw):
        verb = text.partition(" ")[0]
        if verb == "LAUNCH":
            self.log.append(text)
            if "DESKFIX9" not in text:
                for k, v in self.launch_writes.items():
                    self.files[k.upper()] = v
            return 0, b'{"pid": 77}'
        if verb == "PROCLIST":
            self.log.append(text)
            return 0, _json.dumps([{"name": n, "pid": p} for n, p in self.procs]).encode()
        if verb == "WINLIST":
            self.log.append(text)
            if self.windows is None:
                return 0xFF, b"ERR WINLIST failed"
            return 0, _json.dumps({"windows": list(self.windows), "foreground": {}}).encode()
        if verb == "REGREAD":
            self.log.append(text)
            key = text.split('"')[1] if '"' in text else ""
            if key in self.reg:
                return 0, _json.dumps({"root": "HKLM", "path": key, "values": self.reg[key],
                                       "subkeys": []}).encode()
            return 0xFF, b"ERR Cannot open key: error 2"
        if verb == "HWPROFILE":
            self.log.append(text)
            return 0, _json.dumps(self.hw).encode()
        return await super().cmd(c, text, **kw)


def test_parse_env_hands_set_the_name_it_stores():
    m = load()
    assert m.parse_env("FX_GLIDE_SWAPINTERVAL=0") == ("FX_GLIDE_SWAPINTERVAL", "0")
    assert m.parse_env("fx_glide_swapinterval=0") == ("FX_GLIDE_SWAPINTERVAL", "0")   # SET upper-cases it
    assert m.parse_env("A=B=C") == ("A", "B=C")
    assert m.parse_env("SST_X=a b") == ("SST_X", "a b")
    assert m.parse_env("_" + "X" * 31 + "=1") == ("_" + "X" * 31, "1")


@pytest.mark.parametrize("spec", [
    "X=a%b", "X=a<b", "X=a>b", "X=a|b", "X=a^b", "X=a&b", 'X=a"b', "X=a(b", "X=a)b",   # ENV_BAD
    "FX GLIDE=0", " X=0", "X =0", "=0", "1X=0", "X-Y=0", "X" * 33 + "=0",              # the name
    "X", "X=",                                                                          # no value
    "X= 0", "X=0 ", "X=\t0", "X=\x7f", "X=\u00e9"])                                     # the value's ends, control, non-ASCII
def test_parse_env_refuses_what_command_com_would_not_hand_the_game(spec):
    m = load()
    with pytest.raises(ValueError):
        m.parse_env(spec)


def test_env_args_refuses_before_the_box_is_touched():
    m = load()
    a = glq(game_args="-nosound -nocdaudio")
    assert m.env_args(a) == []                      # no env attribute at all: the old invocation
    a.env = ["FX_GLIDE_SWAPINTERVAL=0"]
    assert m.env_args(a) == ENV0
    a.env = ["fx_a=1", "FX_A=2"]
    with pytest.raises(SystemExit, match="twice"):
        m.env_args(a)
    a.env = ["X=a%b"]
    with pytest.raises(SystemExit, match="%"):
        m.env_args(a)
    with pytest.raises(SystemExit, match="gl_swapinterval"):
        m.env_args(args(env=["FX_GLIDE_SWAPINTERVAL=0"], matrix="640x480:demo1"))
    long = glq(game_args="-nosound -nocdaudio -heapsize 32768", env=["FX_GLIDE_SWAPINTERVAL=0"])
    with pytest.raises(SystemExit, match="COMMAND.COM keeps 127"):
        m.env_args(long)


def test_run_bat_is_these_bytes_and_passes_the_command_com_check():
    m = load()
    sys.path.insert(0, str(ROOT / "scripts" / "fleet"))
    import libmeta
    bat = m.q1_run_bat(Q1, r"VOODOO\GLQUAKE.EXE",
                       m.q1_game_args(Q1, 640, 480, 16, "-nosound -nocdaudio", "demo1"), ENV0)
    assert bat == RUN_BAT
    assert libmeta.command_com_problems(bat) == []
    assert b"\r\nE:\r\ncd \\\r\n" in m.q1_run_bat("E:", "GLQUAKE.EXE", "-x", ENV0)   # a tree at a drive root
    with pytest.raises(ValueError, match="misbehave"):
        m.q1_run_bat(r"E:\GAMES\Quake (1)", "GLQUAKE.EXE", "-x", ENV0)


def test_a_batch_line_command_com_would_cut_is_refused():
    m = load()
    exe = r"VOODOO\GLQUAKE.EXE"
    fits = "-x" + "y" * (126 - len(exe) - 1 - 2)
    assert len(exe + " " + fits) == 126
    assert (exe + " " + fits).encode() in m.q1_run_bat(Q1, exe, fits, ENV0)
    with pytest.raises(ValueError, match="COMMAND.COM keeps 127"):
        m.q1_run_bat(Q1, exe, fits + "z", ENV0)
    assert b"set V=" + b"w" * 120 + b"\r\n" in m.q1_run_bat(Q1, exe, "-x", [("V", "w" * 120)])
    with pytest.raises(ValueError, match="COMMAND.COM keeps 127"):
        m.q1_run_bat(Q1, exe, "-x", [("V", "w" * 121)])


def test_an_env_run_starts_from_its_own_batch_and_says_what_it_proves(monkeypatch):
    m = load()
    box = GameBox({}, launch_writes={Q1LOG: QCONSOLE})
    fake(m, monkeypatch, box)
    monkeypatch.setattr(m.asyncio, "sleep", _no_sleep)
    res = asyncio.run(m.one_run(None, glq(game_args="-nosound -nocdaudio", env=ENV0), 640, 480, "demo1"))
    assert box.log[:5] == ["DELETE " + Q1LOG, r"MKDIR C:\Q1B", r"UPLOAD C:\Q1B\RUN.BAT",
                           r"DOWNLOAD C:\Q1B\RUN.BAT", BATCH_LAUNCH]
    assert box.files[r"C:\Q1B\RUN.BAT"] == RUN_BAT
    assert res["fps"] == 60.6 and res["renderer"] == "3Dfx Interactive Voodoo^2(tm)" and "error" not in res
    assert res["env"] == {"FX_GLIDE_SWAPINTERVAL": "0"} and res["env_shown_by_game"] is False
    assert "not proven by the game" in res["env_proof"]
    assert not [x for x in box.log if x.startswith("PROCKILL")]


def test_a_batch_that_does_not_read_back_is_not_started(monkeypatch):
    m = load()
    box = GameBox({}, corrupt=[r"C:\Q1B\RUN.BAT"])
    fake(m, monkeypatch, box)
    res = asyncio.run(m.one_run(None, glq(env=ENV0), 640, 480, "demo1"))
    assert "did not read back" in res["error"] and res["env"] == {"FX_GLIDE_SWAPINTERVAL": "0"}
    assert not [x for x in box.log if x.startswith("LAUNCH")]


def test_an_env_run_whose_line_does_not_fit_sends_nothing(monkeypatch):
    m = load()
    box = GameBox({})
    fake(m, monkeypatch, box)
    res = asyncio.run(m.one_run(None, glq(game_args="-nosound -nocdaudio -heapsize 32768", env=ENV0),
                                640, 480, "demo1"))
    assert "COMMAND.COM keeps 127" in res["error"] and res["asked"] == "640x480x16"
    assert box.log == []


@pytest.mark.parametrize("extra,tail", [("", ""), ("-nosound -nocdaudio", " -nosound -nocdaudio")])
def test_without_env_the_glquake_launch_is_the_line_it_always_was(monkeypatch, extra, tail):
    """The whole conversation of a run without --env, against the line the runner sent before
    2026-12-24. Nothing about a batch appears."""
    m = load()
    old_line = (r"LAUNCH E:\GAMES\Quake1\VOODOO\GLQUAKE.EXE -basedir E:\GAMES\Quake1 -width 640 -height 480 "
                r"-bpp 16" + tail + " -condebug +timedemo demo1")
    monkeypatch.setattr(m.asyncio, "sleep", _no_sleep)
    for kw in ({}, {"env": []}):
        box = GameBox({}, launch_writes={Q1LOG: QCONSOLE})
        fake(m, monkeypatch, box)
        res = asyncio.run(m.one_run(None, glq(game_args=extra, **kw), 640, 480, "demo1"))
        assert box.log == ["DELETE " + Q1LOG, old_line, "DOWNLOAD " + Q1LOG,
                           "UIKEY TILDE", "UIKEY TEXT:quit", "UIKEY RETURN", "PROCLIST"], box.log
        assert res["fps"] == 60.6 and not [k for k in res if k.startswith("env")]


def _stuck(m, monkeypatch, windows):
    """a run whose game is still in PROCLIST after both quit attempts"""
    box = GameBox({}, launch_writes={Q1LOG: QCONSOLE}, procs=[("GLQUAKE.EXE", 9)], windows=windows)
    fake(m, monkeypatch, box)
    monkeypatch.setattr(m.asyncio, "sleep", _no_sleep)
    return box, asyncio.run(m.one_run(None, glq(), 640, 480, "demo1"))


def run_one(m, monkeypatch, box, a):
    """one GLQuake run against `box`, with no real sleeps"""
    fake(m, monkeypatch, box)
    monkeypatch.setattr(m.asyncio, "sleep", _no_sleep)
    return asyncio.run(m.one_run(None, a, 640, 480, "demo1"))


def q2_once(m, monkeypatch, box):
    """one Quake II run whose QUAKE2.EXE never leaves PROCLIST, with no real sleeps"""
    fake(m, monkeypatch, box)
    monkeypatch.setattr(m.asyncio, "sleep", _no_sleep)
    return asyncio.run(m.one_run_q2(None, args(timeout=0), 640, 480, "demo1"))


def test_a_game_that_will_not_quit_with_a_dialog_up_is_left_alone(monkeypatch):
    m = load()
    box, res = _stuck(m, monkeypatch, [{"hwnd": 1, "title": "GLQUAKE", "class": "#32770", "pid": 9}])
    assert res["left_running"] is True and "NOT killed" in res["note"] and "'GLQUAKE'" in res["note"]
    assert not [x for x in box.log if x.startswith("PROCKILL")]


def test_a_game_that_will_not_quit_is_left_alone_when_winlist_cannot_say(monkeypatch):
    m = load()
    box, res = _stuck(m, monkeypatch, None)
    assert res["left_running"] is True and "WINLIST could not be read" in res["note"]
    assert not [x for x in box.log if x.startswith("PROCKILL")]


def test_a_game_that_will_not_quit_with_no_dialog_up_is_killed_as_before(monkeypatch):
    m = load()
    box, res = _stuck(m, monkeypatch, [{"hwnd": 2, "title": "GLQuake", "class": "Quake", "pid": 9},
                                       {"hwnd": 3, "title": "Retro Chat", "class": "tty", "pid": 4}])
    assert res["note"] == "had to be killed" and "PROCKILL 9" in box.log and "left_running" not in res


def test_the_glide_chain_names_what_each_place_holds(monkeypatch):
    m = load()
    box = GameBox({SYSG: KIT, Q1 + r"\VOODOO\GLQUAKE.EXE": b"MZexe", Q1 + r"\VOODOO\GLIDE2X.DLL": OURS})
    fake(m, monkeypatch, box)
    batch = asyncio.run(m.glide2x_chain(None, Q1 + r"\VOODOO", Q1))
    assert batch == {"beside_exe": {"path": Q1 + r"\VOODOO\GLIDE2X.DLL", "md5": m._md5(OURS)},
                     "cwd": {"path": Q1 + r"\GLIDE2X.DLL", "md5": "absent"},
                     "system": {"path": SYSG, "md5": m._md5(KIT)}}
    box.log.clear()
    direct = asyncio.run(m.glide2x_chain(None, Q1 + r"\VOODOO", m.LAUNCH_CWD))
    assert direct["cwd"] == {"path": r"C:\GLIDE2X.DLL", "md5": "absent"}
    assert "DIRLIST C:\\" in box.log            # the root - "C:" alone is drive C's current folder
    assert not [x for x in box.log if x.upper().startswith("DIRLIST C:\\WINDOWS")]   # SYSTEM: no listing
    same = asyncio.run(m.glide2x_chain(None, Q1 + r"\VOODOO", Q1 + "\\VOODOO\\"))
    assert set(same) == {"beside_exe", "system"}
    assert m.cwd_shadow(batch) is None and m.cwd_shadow(direct) is None
    assert m.cwd_shadow(same) is None and m.cwd_shadow(None) is None
    del box.files[SYSG.upper()]
    assert asyncio.run(m.glide2x_chain(None, Q1 + r"\VOODOO", Q1))["system"]["md5"] == "not read"


def test_a_glide2x_in_the_folder_the_game_starts_in_stops_the_runs(monkeypatch):
    m = load()
    box = GameBox({Q1 + r"\GLIDE2X.DLL": OURS, r"C:\GLIDE2X.DLL": KIT}, unreadable=[r"C:\GLIDE2X.DLL"])
    fake(m, monkeypatch, box)
    for cwd, path, md5 in ((Q1, Q1 + r"\GLIDE2X.DLL", m._md5(OURS)), (m.LAUNCH_CWD, r"C:\GLIDE2X.DLL", "unreadable")):
        why = m.cwd_shadow(asyncio.run(m.glide2x_chain(None, Q1 + r"\VOODOO", cwd)))
        assert why and path in why and md5 in why and "Nothing was run" in why


def test_the_windows_left_up_are_recorded_with_what_a_title_can_carry_masked(monkeypatch):
    """The agent's console title carries its last command, NETMAP's password included: the record
    masks it as v2run does. Only DOS boxes and dialogs are kept."""
    m = load()
    box = GameBox({}, windows=[{"title": r"NETMAP \\nas\files Z: user hunter2", "class": "tty", "pid": 1},
                               {"title": "Error", "class": "#32770", "pid": 2},
                               {"title": "Program Manager", "class": "Progman", "pid": 3}])
    fake(m, monkeypatch, box)
    got = asyncio.run(m.windows_up(None))
    assert got == [{"title": "<masked>", "class": "tty", "pid": 1}, {"title": "Error", "class": "#32770", "pid": 2}]
    assert "hunter2" not in _json.dumps(got)
    box.windows = None
    assert asyncio.run(m.windows_up(None)) is None


# .243 as it read on 2026-12-22 (results/iter1222/box_final.json): gamma only in the Glide key
HW243 = {"agent_version": "1.106.2", "ram_mb": 63,
         "cpu": {"vendor": "GenuineIntel", "family": 5, "model": 2, "mhz": 165, "features": ["fpu"]}}
REG243 = {r"Software\3Dfx Interactive\Voodoo2\Glide": [
              {"name": "(Default)", "type": "REG_SZ", "data": ""},
              {"name": "SSTV2_RGAMMA", "type": "REG_SZ", "data": "1.30"},
              {"name": "SSTV2_GGAMMA", "type": "REG_SZ", "data": "1.30"},
              {"name": "SSTV2_BGAMMA", "type": "REG_SZ", "data": "1.30"}],
          r"Software\3Dfx Interactive\Voodoo2": [{"name": "(Default)", "type": "REG_SZ", "data": ""}]}


def test_the_glide_registry_read_keeps_every_value_and_tells_absent_from_unreadable():
    """Both Glides read any FX_*/SSTV2_* name from these keys (sst1InitGetenv), so every value is
    kept - an SSTV2_SCREENREFRESH there changes every arm. REGREAD's error 2 is a missing key; any
    other answer is "not read", because on Win9x the agent's error number need not be set."""
    m = load()
    box = GameBox({}, reg={r"Software\3Dfx Interactive\Voodoo2\Glide": [
        {"name": "FX_GLIDE_SWAPINTERVAL", "type": "REG_SZ", "data": "0"},
        {"name": "SST_GAMMA", "type": "REG_SZ", "data": "1.3"},
        {"name": "SSTV2_SCREENREFRESH", "type": "REG_SZ", "data": "75"}]})

    async def go():
        m.cmd = box.cmd
        return await m.glide_registry(None)
    reg = asyncio.run(go())
    assert reg[r"Software\3Dfx Interactive\Voodoo2\Glide"] == {
        "FX_GLIDE_SWAPINTERVAL": "0", "SST_GAMMA": "1.3", "SSTV2_SCREENREFRESH": "75"}
    assert reg[r"Software\3Dfx Interactive\Voodoo2"].startswith("absent: Cannot open key: error 2")

    async def odd(c, text, **kw):
        return 0xFF, b"ERR Cannot open key: error 0"
    m.cmd = odd
    assert all(v.startswith("not read: ") for v in asyncio.run(m.glide_registry(None)).values())
    assert box.log == ['REGREAD HKLM "Software\\3Dfx Interactive\\Voodoo2\\Glide"',
                       'REGREAD HKLM "Software\\3Dfx Interactive\\Voodoo2"']


KIT_PATH = Path("/mnt/retro-share/Files/Drivers/3DFX/Win9x/voodoo2-30202-fleet/GLIDE2X.DLL")
OURS_MD5 = "cff8df2dc0681bf6608c34b6b32f42da"
KIT_MD5 = "33688d39d219b8531397665d5d57e455"
ARCHIVED = Path.home() / ".retro-fleet" / "v2-evidence" / "2026-12-23" / "deploy_20261223-010734" / "glide2x_v2.dll"


@pytest.mark.parametrize("path,md5", [(KIT_PATH, KIT_MD5), (ARCHIVED, OURS_MD5)], ids=["kit", "ours"])
def test_both_glides_read_the_swap_interval_and_the_keys_the_runner_reads(path, md5):
    """The [V] behind GLIDE_REG_KEYS and --env: 3dfx's kit (on the share) and our build (archived)
    both carry FX_GLIDE_SWAPINTERVAL and these two registry keys. Skips loudly when the file is not
    on this host."""
    if not path.exists():
        pytest.skip("not on this host: %s - the strings are NOT checked" % path)
    data = path.read_bytes()
    assert hashlib.md5(data).hexdigest() == md5
    m = load()
    assert b"FX_GLIDE_SWAPINTERVAL\x00" in data
    for key in m.GLIDE_REG_KEYS:
        assert key.encode() + b"\x00" in data


def test_a_row_says_what_was_set_what_was_staged_and_that_chat_ran():
    m = load()
    a = glq(notes="glq_nosound_1224 arm 3/7 g")
    r = {"demo": "demo1", "asked": "640x480x16", "fps": 60.6, "run": 1, "env": {"FX_GLIDE_SWAPINTERVAL": "0"}}
    row = m.csv_row(r, a, {}, "20261224", chat_note="retro_chat left running",
                    staged={"GLIDE2X.DLL": m._md5(OURS)})
    assert "env FX_GLIDE_SWAPINTERVAL=0 set by RUN.BAT, not shown by the game" in row["notes"]
    assert "staged GLIDE2X.DLL=" + m._md5(OURS)[:8] in row["notes"]
    assert "retro_chat left running" in row["notes"] and "stopped" not in row["notes"]
    assert row["driver_pkg"].startswith("Glide 2 " + m._md5(OURS)[:8] + " staged as GLIDE2X.DLL")
    plain = m.csv_row({"demo": "demo1", "asked": "640x480x16", "fps": 51.5, "run": 1}, a, {}, "20261224")
    assert plain["driver_pkg"] == "3dfx Voodoo2 reference 3.02.02 (Glide 2.56)"
    assert "env FX" not in plain["notes"] and "staged" not in plain["notes"]
    opengl = m.csv_row(r, a, {}, "20261224", staged={"OPENGL32.DLL": m._md5(OURS)})
    assert opengl["driver_pkg"] == "3dfx Voodoo2 reference 3.02.02 (Glide 2.56)"


# ---- main() end to end, over a fake connection -----------------------------------------------------
class FakeConn:
    made = []

    def __init__(self, host, port):
        FakeConn.made.append((host, port))

    async def connect(self, secret, timeout=15.0):
        return None

    async def close(self):
        return None


def run_main(m, monkeypatch, tmp_path, box, argv):
    FakeConn.made = []
    monkeypatch.delenv("RETRO_AGENT_PORT", raising=False)
    monkeypatch.setattr(m, "RetroConnection", FakeConn)
    monkeypatch.setattr(m, "cmd", box.cmd)
    monkeypatch.setattr(m, "REPO", str(tmp_path))
    monkeypatch.setattr(m, "KEEP_DIR", str(tmp_path / "keep"))
    monkeypatch.setattr(m.asyncio, "sleep", _no_sleep)
    monkeypatch.setattr(sys, "argv", ["glquake_win9x_bench.py"] + argv)
    asyncio.run(m.main())
    (out,) = (tmp_path / "scripts" / "benchmarks" / "results").iterdir()
    return _json.loads((out / "results.json").read_text())


def env_argv(tmp_path, *more):
    return ["--host", "192.0.2.9", "--basedir", Q1, "--exe", r"VOODOO\GLQUAKE.EXE", "--bpp", "16",
            "--matrix", "640x480:demo1,demo2", "--runs", "1", "--game-args=-nosound -nocdaudio",
            "--env", "FX_GLIDE_SWAPINTERVAL=0", "--expect-renderer", "3Dfx Interactive Voodoo^2(tm)",
            "--csv", str(tmp_path / "r.csv"), "--timeout", "5", "--poll", "0", "--settle", "0"] + list(more)


CHAT_WINDOWS = [{"hwnd": 5, "title": "Retro Chat", "class": "tty", "pid": 123},
                {"hwnd": 6, "title": "Finished - COMMAND", "class": "tty", "pid": 88}]


def test_main_leaves_the_chat_client_running_and_closes_no_window(monkeypatch, tmp_path):
    """The rules the runner exists to respect: RETRO_CHAT.EXE is never PROCKILLed, and no window is
    closed after the runs. The DOS boxes up are recorded instead. The env, the Glide chain and the
    staged Glide land in results.json and in the CSV."""
    import csv
    m = load()
    box = GameBox({SYSG: KIT, Q1 + r"\VOODOO\GLQUAKE.EXE": b"MZexe"}, launch_writes={Q1LOG: QCONSOLE},
                  procs=[("RETRO_CHAT.EXE", 123), (r"C:\RETRO_AGENT\RETRO_AGENT.EXE", 5)],
                  windows=CHAT_WINDOWS)
    j = run_main(m, monkeypatch, tmp_path, box,
                 env_argv(tmp_path, "--stage", "GLIDE2X.DLL=" + dll(tmp_path, "ours.dll", OURS)))
    assert FakeConn.made == [("192.0.2.9", 9898)]
    assert not [x for x in box.log if x.startswith("PROCKILL")]
    assert [x for x in box.log if x.startswith("LAUNCH")] == [BATCH_LAUNCH, BATCH_LAUNCH,
                                                             r"LAUNCH E:\GAMES\Quake1\VOODOO\DESKFIX9.EXE"]
    assert sorted({x for x in box.log if x.startswith("UPLOAD")}) == [
        r"UPLOAD C:\Q1B\RUN.BAT", r"UPLOAD E:\GAMES\Quake1\VOODOO\GLIDE2X.DLL"]
    assert {x for x in box.log if x.startswith("UIKEY")} == {"UIKEY TILDE", "UIKEY TEXT:quit", "UIKEY RETURN"}
    meta = j["meta"]
    assert meta["chat_client"]["pids_before"] == [123] and meta["chat_client"]["pids_after"] == [123]
    assert meta["windows_after"] == [{"title": w["title"], "class": "tty", "pid": w["pid"]} for w in CHAT_WINDOWS]
    assert meta["env"] == {"FX_GLIDE_SWAPINTERVAL": "0"} and "not proven" in meta["env_proof"]
    assert meta["batch"] == {"path": r"C:\Q1B\RUN.BAT", "cwd": Q1, "removed": True}
    assert r"C:\Q1B\RUN.BAT" not in box.files
    assert box.log.index(r"DELETE C:\Q1B\RUN.BAT") < box.log.index(r"LAUNCH E:\GAMES\Quake1\VOODOO\DESKFIX9.EXE")
    assert meta["glide2x"]["beside_exe"]["md5"] == m._md5(OURS) and meta["glide2x"]["system"]["md5"] == m._md5(KIT)
    assert meta["glide2x"]["cwd"] == {"path": Q1 + r"\GLIDE2X.DLL", "md5": "absent"}
    assert set(meta["glide_registry"]) == set(m.GLIDE_REG_KEYS)
    assert all(v["ok"] for v in meta["game_local_after"].values())
    assert (Q1 + r"\VOODOO\GLIDE2X.DLL").upper() not in box.files
    assert [(r["demo"], r["fps"], r["env"]) for r in j["results"]] == [
        ("demo1", 60.6, {"FX_GLIDE_SWAPINTERVAL": "0"}), ("demo2", 60.6, {"FX_GLIDE_SWAPINTERVAL": "0"})]
    with open(tmp_path / "r.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 2
    for row in rows:
        assert "env FX_GLIDE_SWAPINTERVAL=0 set by RUN.BAT" in row["notes"]
        assert "staged GLIDE2X.DLL=" + m._md5(OURS)[:8] in row["notes"] and "retro_chat left running" in row["notes"]
        assert row["driver_pkg"].startswith("Glide 2 " + m._md5(OURS)[:8])


def test_main_stops_the_matrix_when_a_game_is_left_running(monkeypatch, tmp_path):
    m = load()
    box = GameBox({SYSG: KIT, Q1 + r"\VOODOO\GLQUAKE.EXE": b"MZexe"}, launch_writes={Q1LOG: QCONSOLE},
                  procs=[("GLQUAKE.EXE", 9)], windows=[{"title": "GLQUAKE", "class": "#32770", "pid": 9}])
    j = run_main(m, monkeypatch, tmp_path, box, env_argv(tmp_path))
    assert len(j["results"]) == 1 and j["results"][0]["left_running"] is True
    assert [x for x in box.log if x.startswith("LAUNCH")] == [BATCH_LAUNCH, r"LAUNCH E:\GAMES\Quake1\VOODOO\DESKFIX9.EXE"]
    assert not [x for x in box.log if x.startswith("PROCKILL")]


def test_a_batch_that_will_not_go_is_reported_and_no_batch_is_deleted_without_env(monkeypatch, tmp_path, capsys):
    m = load()
    box = GameBox({SYSG: KIT, Q1 + r"\VOODOO\GLQUAKE.EXE": b"MZexe"}, launch_writes={Q1LOG: QCONSOLE})
    box.undeletable = {r"C:\Q1B\RUN.BAT"}
    j = run_main(m, monkeypatch, tmp_path, box, env_argv(tmp_path))
    assert j["meta"]["batch"]["removed"] is False and "RUN.BAT is still on the box" in capsys.readouterr().out
    box = GameBox({SYSG: KIT, Q1 + r"\VOODOO\GLQUAKE.EXE": b"MZexe"}, launch_writes={Q1LOG: QCONSOLE})
    argv = env_argv(tmp_path)
    i = argv.index("--env")
    j = run_main(m, monkeypatch, tmp_path / "noenv", box, argv[:i] + argv[i + 2:])
    assert not [x for x in box.log if x.startswith("DELETE C:\\Q1B")] and "batch" not in j["meta"]


def test_each_run_counts_its_polls(monkeypatch):
    """polls 1 = the first DOWNLOAD of qconsole.log, --poll s after the launch, already found the
    timedemo line: no poll landed inside the timed demo"""
    m = load()
    box = GameBox({SYSG: KIT, Q1 + r"\VOODOO\GLQUAKE.EXE": b"MZexe"}, launch_writes={Q1LOG: QCONSOLE})
    a = glq(env=list(ENV0), poll=45)
    res = run_one(m, monkeypatch, box, a)
    assert res["polls"] == 1 and res["poll_s"] == 45


def test_quake2_that_will_not_quit_with_a_dialog_up_is_left_alone(monkeypatch):
    m = load()
    box = GameBox({}, procs=[("QUAKE2.EXE", 9)], windows=[{"title": "Quake 2", "class": "#32770", "pid": 9}])
    res = q2_once(m, monkeypatch, box)
    assert res["left_running"] is True and "NOT killed" in res["note"]
    assert not [x for x in box.log if x.startswith("PROCKILL")]
    box = GameBox({}, procs=[("QUAKE2.EXE", 9)], windows=None)
    res = q2_once(m, monkeypatch, box)
    assert res["left_running"] is True and "WINLIST could not be read" in res["note"]
    box = GameBox({}, procs=[("QUAKE2.EXE", 9)], windows=[])
    res = q2_once(m, monkeypatch, box)
    assert not res.get("left_running") and res["note"] == "had to be killed"


def test_main_refuses_a_bad_env_before_it_connects(monkeypatch, tmp_path):
    m = load()
    box = GameBox({})
    for bad in (["--env", "X=a%b"], ["--env", "X=1", "--env", "x=2"], ["--game", "quake2", "--env", "X=1"]):
        with pytest.raises(SystemExit):
            run_main(m, monkeypatch, tmp_path, box, ["--host", "192.0.2.9", "--basedir", Q1] + bad)
        assert FakeConn.made == [] and box.log == []
    assert not (tmp_path / "scripts").exists()


def test_main_refuses_a_glide2x_in_the_batch_folder_and_still_puts_the_stage_back(monkeypatch, tmp_path):
    m = load()
    box = GameBox({SYSG: KIT, Q1 + r"\VOODOO\GLQUAKE.EXE": b"MZexe", Q1 + r"\GLIDE2X.DLL": KIT})
    with pytest.raises(RuntimeError, match="Nothing was run"):
        run_main(m, monkeypatch, tmp_path, box,
                 env_argv(tmp_path, "--stage", "GLIDE2X.DLL=" + dll(tmp_path, "ours.dll", OURS)))
    assert [x for x in box.log if x.startswith("LAUNCH")] == [r"LAUNCH E:\GAMES\Quake1\VOODOO\DESKFIX9.EXE"]
    assert (Q1 + r"\VOODOO\GLIDE2X.DLL").upper() not in box.files


# ---- voodoo-cleanroom/voodoo2/plans/glq_nosound_1224.sh -------------------------------------------
# The plan stages our Glide 2 on .243. It must refuse any other file, keep its arm order, never use
# the main tree's out/, take its own deployhold and release only that. Its python3 is a stub on PATH
# here:
#   - a refusal must stop before any python3;
#   - --go runs against a fake runner and fake holds;
#   - the plan's own check and summary code runs for real.
PLAN = ROOT / "voodoo-cleanroom" / "voodoo2" / "plans" / "glq_nosound_1224.sh"
ARMS = "w k n g g n k k g".split()
needs_dll = pytest.mark.skipif(not ARCHIVED.exists(), reason="our Glide 2 build is not archived on this "
                               "host (%s): the plan's --go path is NOT tested" % ARCHIVED)

STUB = r'''#!@PY@
import json, os, sys
argv = sys.argv[1:]
with open(os.environ["GLQ_STUB_LOG"], "a") as fh:
    fh.write(json.dumps(argv) + "\n")
if os.environ.get("GLQ_STUB_MODE") != "go":
    sys.exit(99)                                   # the plan may not reach python3 at all
fail = os.environ.get("GLQ_STUB_FAIL", "")
if argv[:1] == ["-"] and argv[1:2] in (["check"], ["summary"]):
    os.execv("@PY@", ["@PY@"] + argv)              # the plan's own code, for real
if argv[:2] == ["-", "hold"]:
    sys.exit(1 if fail == "hold" else 0)
if argv[:2] == ["-", "release"]:
    sys.exit(0)
if argv[:1] != ["scripts/benchmarks/glquake_win9x_bench.py"]:
    sys.exit(98)
opts, i, rest = {}, 0, argv[1:]
while i < len(rest):
    if rest[i].startswith("--game-args="):
        opts["--game-args"] = [rest[i].split("=", 1)[1]]
        i += 1
        continue
    opts.setdefault(rest[i], []).append(rest[i + 1])
    i += 2
cnt = os.path.join(os.path.dirname(os.environ["GLQ_STUB_LOG"]), "runner_calls")
n = (int(open(cnt).read()) if os.path.exists(cnt) else 0) + 1
open(cnt, "w").write(str(n))
hit = lambda what: fail == "%d:%s" % (n, what)
if hit("nojson"):
    sys.exit(3)
here = "E:\\GAMES\\Quake1\\VOODOO\\GLIDE2X.DLL"
staged = [s.split("=", 1)[1] for s in opts.get("--stage", [])]
env = dict(e.split("=", 1) for e in opts.get("--env", []))
GLIDE_KEY = "Software\\3Dfx Interactive\\Voodoo2\\Glide"
reg = {GLIDE_KEY: {"(Default)": "", "SSTV2_RGAMMA": "1.30", "SSTV2_GGAMMA": "1.30", "SSTV2_BGAMMA": "1.30"},
       "Software\\3Dfx Interactive\\Voodoo2": {"(Default)": ""}}
if hit("regset"):
    reg[GLIDE_KEY]["SSTV2_SCREENREFRESH"] = "75"
if hit("regunread"):
    reg["Software\\3Dfx Interactive\\Voodoo2"] = "not read: Cannot open key: error 0"
hwp = {"agent_version": "1.106.2", "ram_mb": 128 if hit("ram") else 63,
       "cpu": {"vendor": "GenuineIntel", "family": 5, "mhz": 166, "features": ["fpu", "mmx"] if hit("mmx") else ["fpu"]}}
meta = {"env": {} if hit("env") else env, "hwprofile": hwp,
        "glide2x": {"beside_exe": {"path": here, "md5": "@OURS@" if staged or hit("beside") else "absent"},
                    "cwd": {"path": "E:\\GAMES\\Quake1\\GLIDE2X.DLL", "md5": "1" * 32 if hit("cwd") else "absent"},
                    "system": {"path": "C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL", "md5": "0" * 32 if hit("system") else "@KIT@"}},
        "glide_registry": reg,
        "windows_after": [{"title": "GLQUAKE", "class": "#32770", "pid": 9}] if hit("dialog") else []}
if staged or hit("kstaged"):
    meta["staged"] = {here: {"source": staged[0] if staged else "x", "md5": "@OURS@"}}
    meta["game_local_after"] = {here: {"after": "absent", "ok": not hit("restore")}}
fps1 = 61.0 if staged else 59.0 if "FX_GLIDE_SWAPINTERVAL" in env else 50.0
results = [{"demo": d, "asked": "640x480x16", "renderer": "3Dfx Interactive Voodoo^2(tm)",
            "env": {} if hit("runenv") else env, "run": 1, "polls": 2 if hit("polls") and d == "demo1" else 1,
            "fps": fps1 if d == "demo1" else 55.0} for d in ("demo1", "demo2")]
if hit("left"):
    results = results[:1]
    results[0].update(left_running=True, note="GLQUAKE.EXE did not quit - NOT killed")
out = os.path.join(os.environ["GLQ_STUB_OUT"], "run%d" % n)
os.makedirs(out)
json.dump({"results": results, "meta": meta}, open(os.path.join(out, "results.json"), "w"))
print("results:", out)
'''


def run_plan(tmp_path, argv, mode="refuse", fail="", plan=None):
    """(completed process, [argv of every python3 call]) for the plan, with python3 stubbed. It runs
    a copy in a throwaway repo (plan_repo), so even a broken plan cannot write into this one."""
    plan = plan or plan_repo(tmp_path)[1]
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    stub = bin_ / "python3"
    stub.write_text(STUB.replace("@PY@", sys.executable).replace("@OURS@", OURS_MD5).replace("@KIT@", KIT_MD5))
    stub.chmod(0o755)
    log = tmp_path / "calls.jsonl"
    for f in (log, tmp_path / "runner_calls"):
        if f.exists():
            f.unlink()
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(PATH=str(bin_) + os.pathsep + os.environ["PATH"], GLQ_STUB_LOG=str(log), GLQ_STUB_MODE=mode,
               GLQ_STUB_FAIL=fail, GLQ_STUB_OUT=str(tmp_path / "runner_out"))
    p = subprocess.run(["bash", str(plan)] + argv, env=env, capture_output=True, text=True, timeout=300,
                       cwd=str(tmp_path))
    calls = [_json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    return p, calls


def plan_repo(tmp_path):
    """a throwaway git repo holding only the plan, so --go writes its results there"""
    repo = tmp_path / "repo"
    if repo.exists():
        return repo, repo / "voodoo-cleanroom" / "voodoo2" / "plans" / PLAN.name
    (repo / "voodoo-cleanroom" / "voodoo2" / "plans").mkdir(parents=True)
    shutil.copy(PLAN, repo / "voodoo-cleanroom" / "voodoo2" / "plans" / PLAN.name)
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
    return repo, repo / "voodoo-cleanroom" / "voodoo2" / "plans" / PLAN.name


def test_the_plan_pins_our_glide_the_kit_the_order_and_the_conditions():
    s = PLAN.read_text()
    assert os.access(PLAN, os.X_OK)
    assert "OURS_MD5=" + OURS_MD5 in s and "KIT_MD5=" + KIT_MD5 in s
    assert '[ "$GOT" = "$OURS_MD5" ] ||' in s and "GOT=$(md5sum < \"$DLL\" | cut -d' ' -f1)" in s
    assert 'ARMS="w k n g g n k k g"' in s and s.count("ARMS=") == 1 and "TARGET=60.5" in s
    for want in ("--env FX_GLIDE_SWAPINTERVAL=0", "'--game-args=-nosound -nocdaudio'", "--matrix 640x480:demo1,demo2",
                 '--expect-renderer "$RENDERER"', "RENDERER='3Dfx Interactive Voodoo^2(tm)'", "--bpp 16",
                 "HOST=192.168.1.243", "R=voodoo-cleanroom/voodoo2/results/glq_nosound_1224/$STAMP",
                 '[ "$1" = n ] || printf \'%s\\n\' --env FX_GLIDE_SWAPINTERVAL=0', "--poll 45",
                 '--env "GLQ_PLAN_ARM=$1"', 'case $1 in w|g) printf \'%s\\n\' --stage "GLIDE2X.DLL=$DLL" ;; esac',
                 "KEEP_MIN=720", "trap - EXIT"):
        assert want in s, want
    # never the main tree's built drivers, and never a copy of ours into the repo
    assert not re.search(r"(^|[^A-Za-z_])out/", s)
    assert "/home/" not in s
    assert not re.search(r"\b(cp|mv|install|ln|rsync)\b[^\n]*\$DLL", s)
    # its own hold, released by its own name - never deployhold.py's CLI release, which lifts anyone's
    assert "deployhold.py release" not in s and "deployhold.release(ip, by=by)" in s
    assert "trap 'deploy_hold release' EXIT" in s
    assert s.index("deploy_hold hold || exit 1") < s.index("trap 'deploy_hold release' EXIT")


def test_the_plan_refuses_a_missing_or_wrong_dll_before_any_python(tmp_path):
    repo, _ = plan_repo(tmp_path)
    p, calls = run_plan(tmp_path, [])
    assert p.returncode == 2 and calls == [] and "usage" in p.stderr
    p, calls = run_plan(tmp_path, [str(tmp_path / "nope.dll")])
    assert p.returncode == 1 and "is not a file" in p.stderr and calls == []
    wrong = tmp_path / "glide2x.dll"
    wrong.write_bytes(b"MZ" + b"\0" * 100)
    for extra in ([], ["--go"]):
        p, calls = run_plan(tmp_path, [str(wrong)] + extra)
        assert p.returncode == 1 and "not our Glide 2 " + OURS_MD5 in p.stderr and calls == []
    p, calls = run_plan(tmp_path, [str(wrong), "--gogo"])
    assert p.returncode == 2 and calls == []
    assert not (repo / "voodoo-cleanroom" / "voodoo2" / "results").exists()


@needs_dll
def test_the_plan_prints_what_it_will_do_and_runs_nothing_without_go(tmp_path):
    repo, _ = plan_repo(tmp_path)
    p, calls = run_plan(tmp_path, [str(ARCHIVED)])
    assert p.returncode == 0 and calls == [] and "printed only - add --go" in p.stdout
    assert not (repo / "voodoo-cleanroom" / "voodoo2" / "results").exists()
    lines = [x for x in p.stdout.splitlines() if re.match(r"  \d [wkgn]: python3 ", x)]
    assert [x.split()[1].rstrip(":") for x in lines] == ARMS
    for x in lines:
        assert ("--stage GLIDE2X.DLL=" + str(ARCHIVED.resolve()) in x) == (x.split()[1] in ("w:", "g:"))
        assert ("--env FX_GLIDE_SWAPINTERVAL=0" in x) == (x.split()[1] != "n:")


@needs_dll
def test_the_plan_runs_its_arms_in_order_under_its_own_hold(tmp_path):
    repo, plan = plan_repo(tmp_path)
    p, calls = run_plan(tmp_path, [str(ARCHIVED), "--go"], mode="go", plan=plan)
    assert p.returncode == 0, p.stdout + p.stderr
    runner = [c for c in calls if c[:1] == ["scripts/benchmarks/glquake_win9x_bench.py"]]
    got = []
    for i, c in enumerate(runner, 1):
        note = re.search(r"arm (\d)/9 ([wkgn])$", c[c.index("--notes") + 1])
        assert note and int(note.group(1)) == i
        got.append(note.group(2))
        assert [c[j + 1] for j, x in enumerate(c) if x == "--stage"] == (
            [] if note.group(2) in "kn" else ["GLIDE2X.DLL=" + str(ARCHIVED.resolve())])
        assert [c[j + 1] for j, x in enumerate(c) if x == "--env"] == ["GLQ_PLAN_ARM=" + note.group(2)] + (
            [] if note.group(2) == "n" else ["FX_GLIDE_SWAPINTERVAL=0"])
        for k, v in (("--poll", "45"), ("--matrix", "640x480:demo1,demo2"),
                     ("--host", "192.168.1.243"), ("--basedir", Q1), ("--exe", r"VOODOO\GLQUAKE.EXE"),
                     ("--runs", "1"), ("--bpp", "16"), ("--expect-renderer", "3Dfx Interactive Voodoo^2(tm)")):
            assert c[c.index(k) + 1] == v, k
        assert "--game-args=-nosound -nocdaudio" in c
        assert c[c.index("--csv") + 1].startswith("voodoo-cleanroom/voodoo2/results/glq_nosound_1224/")
    assert got == ARMS
    holds = [c for c in calls if c[:2] == ["-", "hold"]]
    holder = holds[0][3]
    assert re.fullmatch(r"voodoo2/plans/glq_nosound_1224\.sh pid \d+", holder)
    assert len(holds) == 1 + len(ARMS) and all(h[2:] == ["192.168.1.243", holder, "45"] for h in holds)
    assert [c for c in calls if c[:2] == ["-", "release"]] == [["-", "release", "192.168.1.243", holder, "45"]]
    assert calls[-1][:2] == ["-", "release"]
    (stamp,) = (repo / "voodoo-cleanroom" / "voodoo2" / "results" / "glq_nosound_1224").iterdir()
    assert sorted(x.name for x in stamp.iterdir()) == sorted(
        ["arm%d_%s.%s" % (i, a, ext) for i, a in enumerate(ARMS, 1) for ext in ("json", "log")] + ["summary.md"])
    md = (stamp / "summary.md").read_text()
    assert "| 2 | k | 3dfx 3.02.02 kit | 59.0 | -2.5% | 55.0 | 3Dfx Interactive Voodoo^2(tm) |  |" in md
    assert "- k (3dfx 3.02.02 kit) demo1: mean 59.0 fps over 3 (59.0, 59.0, 59.0), -2.5% against 60.5\n" in md
    assert ("- n (3dfx 3.02.02 kit, no FX_GLIDE_SWAPINTERVAL) demo1: mean 50.0 fps over 2 (50.0, 50.0), "
            "-17.4% against 60.5\n") in md
    assert ("- g (ours cff8df2d) demo1: mean 61.0 fps over 3 (61.0, 61.0, 61.0), +0.8% against 60.5; "
            "above 60 fps: above the refresh the MiniGL asked for only if that refresh was 60 Hz - "
            "not recorded [I]\n") in md
    assert "- the variable's measured effect, k - n demo1: +9.0 fps (k 59.0, n 50.0), both on 3dfx's kit" in md
    assert "- the variable's measured effect, k - n demo2: +0.0 fps (k 55.0, n 55.0)" in md
    nm = md.split("## Not matched with [S2]")[1]
    for want in ("VIA MVP3", "430HX", "ram_mb 63", "GenuineIntel family 5 at 166 MHz", "MiniGL 1.48 (4cfb7da7)",
                 "0.97", "STB 12 MB at 90 MHz", "-condebug", "RETRO_CHAT.EXE left running",
                 "none - every run's first poll (45 s) found its result"):
        assert want in nm, want
    assert '"SSTV2_RGAMMA": "1.30"' in md
    assert "STOPPED" not in md and "NEEDS A PERSON" not in p.stdout


@needs_dll
@pytest.mark.parametrize("fail,arm,why,person", [
    ("1:restore", 1, "NOT PUT BACK", True),
    ("2:beside", 2, "a GLIDE2X.DLL is beside GLQUAKE.EXE", False),
    ("3:env", 3, "the env recorded is {}", False),
    ("4:system", 4, "not 3dfx's 3.02.02 kit", False),
    ("5:dialog", 5, "a dialog is up after the arm", True),
    ("6:left", 6, "NOT killed", True),
    ("7:nojson", 7, "no results.json", True),
    ("2:cwd", 2, "the batch's folder holds a GLIDE2X.DLL", False),
    ("3:kstaged", 3, "files were staged in a n arm", False),
    ("7:kstaged", 7, "files were staged in a k arm", False),
    ("8:runenv", 8, "demo1: the run's env is {}", False),
    ("4:ram", 4, "HWPROFILE's ram_mb is 128", False),
    ("2:mmx", 2, "with MMX", False),
    ("1:regset", 1, "sets SSTV2_SCREENREFRESH=75", False),
    ("6:regunread", 6, "not read: Cannot open key: error 0", False)])
def test_the_plan_stops_at_an_arm_that_is_not_what_it_says(tmp_path, fail, arm, why, person):
    repo, plan = plan_repo(tmp_path)
    p, calls = run_plan(tmp_path, [str(ARCHIVED), "--go"], mode="go", fail=fail, plan=plan)
    assert p.returncode != 0
    assert len([c for c in calls if c[:1] == ["scripts/benchmarks/glquake_win9x_bench.py"]]) == arm
    assert why in p.stdout, p.stdout
    holder = [c for c in calls if c[:2] == ["-", "hold"]][0][3]
    if person:
        # the box needs a person: the hold is kept, extended to deployhold's maximum, never released
        assert calls[-1] == ["-", "hold", "192.168.1.243", holder, "720"]
        assert not [c for c in calls if c[:2] == ["-", "release"]]
        assert "NEEDS A PERSON" in p.stdout and "GLIDE2X.DLL must be ABSENT" in p.stdout
    else:
        assert calls[-1] == ["-", "release", "192.168.1.243", holder, "45"]
        assert "NEEDS A PERSON" not in p.stdout
    (stamp,) = (repo / "voodoo-cleanroom" / "voodoo2" / "results" / "glq_nosound_1224").iterdir()
    md = (stamp / "summary.md").read_text()
    assert "!!! STOPPED: after arm %d %s" % (arm, ARMS[arm - 1]) in md
    if (stamp / ("arm%d_%s.json" % (arm, ARMS[arm - 1]))).exists():
        assert re.search(r"^\| %d \| %s \|.*NOT COUNTED - it failed the plan's check" % (arm, ARMS[arm - 1]), md, re.M)
    # the arm that failed is in no mean: k is arms 2, 7 and 8, n is 3 and 6, g is 4, 5 and 9
    k_n = len([i for i in (2, 7, 8) if i < arm])
    n_n = len([i for i in (3, 6) if i < arm])
    g_n = len([i for i in (4, 5, 9) if i < arm])
    for name, n in (("k (3dfx 3.02.02 kit)", k_n), ("n (3dfx 3.02.02 kit, no FX_GLIDE_SWAPINTERVAL)", n_n),
                    ("g (ours cff8df2d)", g_n)):
        if n:
            assert "- %s demo1: mean " % name in md and " over %d (" % n in md.split("- %s demo1: mean " % name)[1].split("\n")[0]
        else:
            assert "- %s demo1: no counted run" % name.split()[0] in md


@needs_dll
def test_a_run_whose_first_poll_missed_its_result_is_named_but_does_not_stop_the_batch(tmp_path):
    repo, plan = plan_repo(tmp_path)
    p, calls = run_plan(tmp_path, [str(ARCHIVED), "--go"], mode="go", fail="5:polls", plan=plan)
    assert p.returncode == 0, p.stdout
    assert "g demo1: 61.0 fps, +0.8% against 60.5  (polls 2: a poll may have landed inside the timed demo)" in p.stdout
    (stamp,) = (repo / "voodoo-cleanroom" / "voodoo2" / "results" / "glq_nosound_1224").iterdir()
    assert "- agent polls inside a timed demo: arm 5 g demo1: 2\n" in (stamp / "summary.md").read_text()


@needs_dll
def test_the_plan_runs_nothing_when_another_job_holds_the_box(tmp_path):
    repo, plan = plan_repo(tmp_path)
    p, calls = run_plan(tmp_path, [str(ARCHIVED), "--go"], mode="go", fail="hold", plan=plan)
    assert p.returncode == 1
    assert [c[:2] for c in calls] == [["-", "hold"]]        # no runner, and no release of a hold it never had


@needs_dll
@pytest.mark.parametrize("arm_i", [2, 3, 4], ids=["k", "n", "g"])
def test_the_runner_takes_the_plans_arguments_and_passes_the_plans_check(monkeypatch, tmp_path, arm_i):
    """The contract between the two: the arguments the plan prints, run through the real runner
    against a fake box, give a results.json that the plan's own check accepts. A g arm's file does
    not pass as a k arm."""
    p, _ = run_plan(tmp_path, [str(ARCHIVED)])
    line = [x for x in p.stdout.splitlines() if re.match(r"  %d [wkgn]: python3 " % arm_i, x)][0]
    arm = line.split()[1].rstrip(":")
    argv = shlex.split(line.split(": ", 1)[1])[2:]
    work = tmp_path / "cwd"
    work.mkdir()
    monkeypatch.chdir(work)                     # the plan's --csv is relative to the repo top
    m = load()
    box = GameBox({SYSG: KIT, Q1 + r"\VOODOO\GLQUAKE.EXE": b"MZexe"}, launch_writes={Q1LOG: QCONSOLE},
                  procs=[("RETRO_CHAT.EXE", 123)], windows=CHAT_WINDOWS, hw=HW243, reg=REG243)
    j = run_main(m, monkeypatch, tmp_path, box, argv)
    sets = b"set GLQ_PLAN_ARM=%s\r\n" % arm.encode() + (b"" if arm == "n" else b"set FX_GLIDE_SWAPINTERVAL=0\r\n")
    want = RUN_BAT.replace(b"demo1", b"demo2").replace(b"set FX_GLIDE_SWAPINTERVAL=0\r\n", sets)
    assert box.uploads[r"C:\Q1B\RUN.BAT"] == want
    assert j["meta"]["batch"]["removed"] is True
    res = tmp_path / "arm.json"
    res.write_text(_json.dumps(j))
    src = PLAN.read_text()
    check = re.search(r"check_arm\(\) \{.*?<<'EOF'\n(.*?)\nEOF\n", src, re.S).group(1)
    run = lambda as_arm: subprocess.run([sys.executable, "-", "check", as_arm, str(res), OURS_MD5,
                                         m._md5(KIT), "60.5"], input=check, capture_output=True, text=True)
    ok = run(arm)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "%s demo1: 60.6 fps, +0.2%% against 60.5" % arm in ok.stdout
    wrong = run({"k": "g", "g": "k", "n": "k"}[arm])
    assert wrong.returncode == 1 and "!!! arm" in wrong.stdout
