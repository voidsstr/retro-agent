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

    async def cmd(self, c, text, **kw):
        self.log.append(text)
        verb, _, rest = text.partition(" ")
        key = rest.upper()
        if verb == "DIRLIST":
            pre = key + "\\"
            ents = [{"name": k[len(pre):]} for k in self.files if k.startswith(pre) and "\\" not in k[len(pre):]]
            return 0, _json.dumps({"entries": ents}).encode()
        if verb == "DOWNLOAD":
            if key in self.files and key not in self.unreadable:
                return 1, self.files[key]
            return 0xFF, b"ERR cannot open"
        if verb == "UPLOAD":
            data = kw["binary_payload"]
            self.files[key] = (data[:-1] + b"X") if key in self.corrupt else data
            return 0, b"OK"
        if verb == "DELETE":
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
