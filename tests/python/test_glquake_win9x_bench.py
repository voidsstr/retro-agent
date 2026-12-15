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
