"""v56k_shots.py --stack allours: the pinned h5 Glide must still sit beside the game when the
capture launches, for Quake III as well as Quake II.

Found 2026-12-23 by the h5 Glide 094m shadow gate (voodoo-cleanroom/vcr-kmd/evidence/perf_1223/
glide094m_shadow): every `--stack allours` Quake III capture ran on system32's Glide. The
mixin staged the copy, then Quake3Cleanroom.prepare() called the base Quake3.prepare(), whose
"never a stray copy" rule deleted it because the capture class did not say it was all-ours
(`local_glide`). Quake II escaped only by order - its prepare() deletes first and stages after.
The symptom was two arms' frames byte-identical (md5 d82edbcc...) and no armed capture leaving
a shadow log, which stopped that gate as "the board is unproven".

These tests drive the REAL stage_icd() + prepare() of both capture classes against an in-memory
box (only our ICD's own staging, the box's config keep files and the put-back are stubbed) and
assert the post-condition: after prepare() the pinned copy is on the box, byte for byte. Each
test also proves it can fail - the old class, with `local_glide` taken away, loses the Quake III
copy - and that a capture whose copy is missing refuses to launch.
"""
import asyncio
import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
BENCH = REPO / "scripts" / "benchmarks"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, BENCH / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def sh():
    return _load("v56k_shots")


class FakeBox:
    """Files by lower-cased path; understands only the commands these paths send."""

    def __init__(self):
        self.files = {}
        self.log = []

    async def upload(self, remote, data):
        self.log.append(("upload", remote))
        self.files[remote.lower()] = data.encode("latin-1") if isinstance(data, str) else bytes(data)

    async def download(self, remote):
        self.log.append(("download", remote))
        return self.files.get(remote.lower())

    async def exec_(self, cmdline, timeout=90.0):
        self.log.append(("exec", cmdline))
        m = re.search(r'del /f /q "([^"]+)"', cmdline)
        if m and "*" not in m.group(1):
            self.files.pop(m.group(1).lower(), None)
        return ""


GLIDE = b"MZ...RETRO3DFX_ the pinned test Glide..." + bytes(range(256))


@pytest.fixture
def staged(sh, tmp_path, monkeypatch):
    """The pinned Glide is a temp file; our ICD's own staging, the config keep files and the
    put-back are stubbed - everything that decides whether the Glide copy stays is real."""
    g = tmp_path / "glide3x_h5_test.dll"
    g.write_bytes(GLIDE)
    monkeypatch.setattr(sh.bench, "CLEANROOM_GLIDE_H5", g)
    sh.bench.STAGED_LOCAL_GLIDE.clear()

    async def icd(self, box):
        return "0.1.test"

    async def nothing(self, box):
        return None
    monkeypatch.setattr(sh.bench._Cleanroom, "stage_icd", icd)
    monkeypatch.setattr(sh.bench.Quake3, "keep_configs", nothing, raising=False)
    monkeypatch.setattr(sh.ShotTitle, "_put_back", nothing)
    yield g
    sh.bench.STAGED_LOCAL_GLIDE.clear()


def _stage_then_prepare(t, box, depth):
    async def go():
        await t.stage_icd(box)                       # as ShotTitle.capture() does, in this order
        await t.prepare(box, 1024, 768, depth, {})
    asyncio.run(go())


@pytest.mark.parametrize("game,depth", [("quake3", 16), ("quake2", 32)])
def test_the_pinned_glide_is_beside_the_game_when_the_capture_launches(sh, staged, game, depth):
    t = sh.GAMES_ALLOURS[game]()
    assert getattr(t, "local_glide", False) is True, f"{game}: the capture class must say it is all-ours"
    box = FakeBox()
    _stage_then_prepare(t, box, depth)
    assert box.files.get(rf"{t.root}\glide3x.dll".lower()) == GLIDE, (
        f"{game}: the pinned Glide is not beside the game after prepare() - the capture would run "
        "on system32's Glide")
    assert rf"{t.root}\glide3x.dll" in sh.bench.STAGED_LOCAL_GLIDE, "the end of the run must take it away"


def test_without_local_glide_quake3_loses_the_copy_the_bug_this_guards(sh, staged, monkeypatch):
    """The test can fail: the class as it was (no `local_glide`) loses the Quake III copy, and
    the read-back in prepare() then refuses the capture instead of running it on another Glide."""
    monkeypatch.setattr(sh._AllOursShot, "local_glide", False)
    t = sh.GAMES_ALLOURS["quake3"]()
    box = FakeBox()
    with pytest.raises(sh.RetroProtocolError, match="not beside the game"):
        _stage_then_prepare(t, box, 16)
    assert rf"{t.root}\glide3x.dll".lower() not in box.files


def test_a_wrong_copy_on_the_box_refuses_the_capture(sh, staged, monkeypatch):
    """Post-condition, not return value: if other bytes sit there when the launch batch is
    written (after every staging step - Quake II's identify() re-stages, so an earlier change is
    repaired, correctly), the capture stops rather than photograph another Glide."""
    t = sh.GAMES_ALLOURS["quake2"]()
    box = FakeBox()
    real_upload = box.upload

    async def tampered(remote, data):
        await real_upload(remote, data)
        if remote.lower().endswith(".bat"):          # the launch batch: after every staging step
            box.files[rf"{t.root}\glide3x.dll".lower()] = b"MZ another glide"
    box.upload = tampered
    with pytest.raises(sh.RetroProtocolError, match="not beside the game"):
        _stage_then_prepare(t, box, 32)


def test_the_retrogl_stack_still_never_keeps_a_stray_glide(sh, staged):
    """The fix must not weaken the rule it works around: a plain `--stack retrogl` capture
    (our ICD over the box's own Glide) still deletes any game-local glide3x.dll it finds."""
    for game, depth in (("quake3", 16), ("quake2", 32)):
        t = sh.GAMES_RETROGL[game]()
        assert not getattr(t, "local_glide", False)
        box = FakeBox()
        box.files[rf"{t.root}\glide3x.dll".lower()] = b"MZ a stray copy"
        asyncio.run(t.prepare(box, 1024, 768, depth, {}))
        assert rf"{t.root}\glide3x.dll".lower() not in box.files, f"{game}: a stray Glide survived"
