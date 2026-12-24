"""driver-bench's run_bench.py and benchmarks/ingest.py name the driver build a row was measured on.

T1 of voodoo-cleanroom/docs/research/v5-1219/03-cleanup.md, fixed 2026-12-24. Both read the build
from `[retro3dfx X]` in GL_RENDERER. Since ICD 0.1.83 our build tag is `[voodoo-cleanroom 0.1.N]`
and it sits in GL_VERSION (id Tech 3 and Torque reset their graphics whenever GL_RENDERER
changes), so every current build was recorded as "unknown" (run_bench) or "unversioned" (ingest).
Now both read GL_VERSION first, then GL_RENDERER, and accept either tag. `[retro3dfx X]` stays
valid: older MesaFX builds carried it, and the vintage SGL ICD still does (0.2.x and later).

Both modules resolve the specpicks DSN when they are imported. The tests set
SPECPICKS_DATABASE_URL to a dummy first, so no credential file is read and no database is touched.
"""
import ast
import importlib.util
import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
RUN_BENCH = REPO / ".claude" / "skills" / "driver-bench" / "run_bench.py"
INGEST = REPO / "benchmarks" / "ingest.py"

OLD = re.compile(r"\[retro3dfx ([0-9.]+)\]")        # what both files searched until 2026-12-24
RENDERER = "Mesa Glide v0.62 Voodoo5 (tm) 64MB"
VERSION = "1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.106]"
RUNNERS = ("timedemo", "cs16_timedemo", "quake2_timedemo", "ut_timedemo", "rtcw_timedemo",
           "mohaa_timedemo")


def _load(path, name, monkeypatch):
    monkeypatch.setenv("SPECPICKS_DATABASE_URL", "postgresql://test.invalid/none")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def rb(monkeypatch):
    return _load(RUN_BENCH, "run_bench_t1", monkeypatch)


@pytest.fixture
def ingest(monkeypatch):
    return _load(INGEST, "ingest_t1", monkeypatch)


def test_a_current_build_is_read_from_gl_version(rb):
    gl = rb.gl_ident(RENDERER, VERSION)
    assert rb.gl_build_version(gl) == "0.1.106"
    # the old reading: GL_RENDERER carries no tag since 0.1.83, so the row said "unknown"
    assert OLD.search(RENDERER) is None
    assert OLD.search(VERSION) is None


def test_older_builds_and_the_vintage_lane_still_read(rb):
    assert rb.gl_build_version("Mesa Glide v0.62 Voodoo3 [retro3dfx 0.1.50]") == "0.1.50"
    assert rb.gl_build_version(rb.gl_ident("3Dfx/Voodoo5 [retro3dfx 0.3.7]", "1.1.0")) == "0.3.7"
    assert rb.gl_build_version(None) is None
    assert rb.gl_build_version(rb.gl_ident(RENDERER, "1.2 Mesa 6.2.2")) is None


def test_the_renderer_is_still_stored_as_the_renderer(rb):
    gl = rb.gl_ident(RENDERER, VERSION)
    assert gl == RENDERER
    assert json.dumps({"gl_renderer": gl}) == json.dumps({"gl_renderer": RENDERER})
    assert gl.version == VERSION
    assert rb.gl_ident(None, VERSION) is None
    plain = rb.gl_ident(RENDERER, None)
    assert plain == RENDERER and not hasattr(plain, "version")


def test_every_runner_reads_gl_version_and_hands_it_back(rb):
    """Each of the six runners takes the GL_VERSION line of the log it reads, and returns
    the renderer carrying it, so ver_of() and the row's gl_version see it."""
    tree = ast.parse(RUN_BENCH.read_text())
    fns = {n.name: n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)}
    for name in RUNNERS:
        src = ast.unparse(fns[name])
        assert "glv = None" in src, name
        assert "'GL_VERSION'" in src, name
        rets = [n for n in ast.walk(fns[name]) if isinstance(n, ast.Return) and n.value is not None]
        assert rets and all("gl_ident(gl, glv)" in ast.unparse(r.value) for r in rets), name


def test_rows_record_gl_version(rb):
    src = RUN_BENCH.read_text()
    assert src.count('"gl_version": getattr(gl, "version", None)') == 6
    assert '"gl_version": r.get("gl_version")' in src


def test_ingest_reads_gl_version_first(ingest):
    data = {"driver": {"gl_renderer": RENDERER, "gl_version": VERSION}}
    assert ingest.driver_version(data, ["ingest.py", "x.json"]) == "0.1.106"
    # the old reading: gl_renderer only, `[retro3dfx X]` only
    assert OLD.search(data["driver"]["gl_renderer"]) is None


def test_ingest_keeps_the_explicit_flag_and_the_old_tags(ingest):
    data = {"driver": {"gl_renderer": "Mesa Glide v0.62 Voodoo3 [retro3dfx 0.1.2]"}}
    assert ingest.driver_version(data, ["ingest.py", "x.json"]) == "0.1.2"
    assert ingest.driver_version(data, ["ingest.py", "x.json", "--driver-version", "9.9"]) == "9.9"
    assert ingest.driver_version({}, ["ingest.py", "x.json"]) == "unversioned"
