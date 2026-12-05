"""lan_check.py - a disc-checked title gets its disc mounted the way its
launcher mounts it, and the disc is known by its MARKER file, not its label.

SoF's 12-04 soak stopped at "Please insert the SOF CD and try again." and
photographed a black screen: no SoF level loads, single player included,
without the mounted retail image (the library's requires.json, proven
2026-11-12), every SoF launcher mounts it, and lan_check did not.

The marker, not the label: the staged launchers' first test was
`vol | find /i "<VOLID>"`, a case-insensitive SUBSTRING, and SoF 2's disc label
'sofii_1' contains SoF's VOLID 'SOF'; JKA's label is 'JEDIACAD_1', not its
VOLID then, 'JEDIACAD' (JEDIACAD_1 since 12-04; both labels read from the
images' ISO 9660 PVDs on 12-04). The
template's test has matched the WHOLE label since 12-04 (validate-staged-
library.py label_test_accepts), but the harness still keys on the marker: the
label vol prints is the Joliet one when a disc has it (Max Payne: PVD
MAX_PAYNE, shown as 'Max Payne'), and a marker file does not care.
"""
import asyncio
import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PATH = REPO / "scripts" / "benchmarks" / "lan_check.py"
LIBRARY = Path("/mnt/retro-share/Files/Games-Library")


@pytest.fixture(scope="module")
def lc():
    if not PATH.exists():
        pytest.skip(f"{PATH} not present")
    spec = importlib.util.spec_from_file_location("lan_check", PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lan_check"] = mod
    spec.loader.exec_module(mod)
    return mod


class FakeBox:
    """Drives -> the files on their roots; the mounter adds `mounts` drives."""

    def __init__(self, drives, mounter=True, mounts=None):
        self.drives, self.mounter, self.mounts, self.cmds = dict(drives), mounter, mounts or {}, []

    async def exec_(self, cmd, timeout=60):
        self.cmds.append(cmd)
        m = re.search(r'if exist "%d:\\(.+?)" echo DISC %d:', cmd)
        if m:
            return "".join(f"DISC {d}:\r\n" for d, files in sorted(self.drives.items())
                           if m.group(1).lower() in (f.lower() for f in files))
        if cmd.startswith("cmd /c for %I in"):
            return "151552\r\n" if self.mounter else "ECHO is on.\r\n"
        if "batchmnt" in cmd:
            self.drives.update(self.mounts)
        return ""


@pytest.fixture
def run(lc, monkeypatch):
    real = asyncio.sleep

    async def fast(*a, **k):
        await real(0)
    monkeypatch.setattr(lc.asyncio, "sleep", fast)
    return lambda coro: asyncio.run(coro)


def mounts(box):
    return [c for c in box.cmds if "batchmnt" in c and "/wait" in c]


def test_a_mounted_sof2_disc_is_not_taken_for_sofs(lc, run):
    box = FakeBox({"F": [r"BIN\SOF2.DBD"]}, mounts={"G": [r"BIN\SOF.DBD"]})
    assert run(lc.mount_disc(box, r"C:\Games\SoldierOfFortune\_disc\sof.cue", r"BIN\SOF.DBD")) is None
    assert len(mounts(box)) == 1, "SoF's own disc must be mounted"
    assert mounts(box)[0] == ('cmd /c ""C:\\Program Files\\WinCDEmu\\batchmnt.exe" '
                              '"C:\\Games\\SoldierOfFortune\\_disc\\sof.cue" /wait"')


def test_a_disc_already_there_is_not_mounted_again(lc, run):
    box = FakeBox({"E": [r"BIN\SOF.DBD"]})
    assert run(lc.mount_disc(box, "sof.cue", r"BIN\SOF.DBD")) is None
    assert mounts(box) == []


def test_no_mounter_and_a_mount_that_never_appears_say_so(lc, run):
    box = FakeBox({}, mounter=False)
    why = run(lc.mount_disc(box, "sof.cue", r"BIN\SOF.DBD"))
    assert "no disc mounter" in why and mounts(box) == []
    box = FakeBox({})
    why = run(lc.mount_disc(box, "sof.cue", r"BIN\SOF.DBD"))
    assert "no drive carries" in why and len(mounts(box)) == 1


@pytest.mark.parametrize("cls, title, image", [
    ("SoF", "SoldierOfFortune", r"C:\Games\SoldierOfFortune\_disc\sof.cue"),
    ("JediAcademyMP", "JediAcademy", r"C:\Games\JediAcademy\_disc\JediAcademy_CD1.iso"),
])
def test_the_harness_mounts_what_the_launcher_mounts(lc, cls, title, image):
    t = getattr(lc, cls)()
    assert t.image == image
    assert hasattr(t, "prepare")
    bat = LIBRARY / title / f"Play {'Soldier of Fortune' if title == 'SoldierOfFortune' else 'Jedi Academy'}.bat"
    if not bat.exists():
        pytest.skip(f"SKIPPED LOUDLY: the share is not mounted ({bat}) - marker not compared with the launcher")
    text = bat.read_text(encoding="latin-1")
    marker = re.search(r'^set "MARKER=([^"]*)"', text, re.M).group(1)
    assert t.disc_marker.lower() == marker.lower()
    assert re.search(r'^set "IMAGE=%~dp0([^"]*)"', text, re.M).group(1).lower() == \
        image.split(title + "\\", 1)[1].lower()
