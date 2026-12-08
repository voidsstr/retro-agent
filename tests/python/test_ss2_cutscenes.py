"""System Shock 2's cutscenes: the AVIs must sit BESIDE shock2.exe in the staged tree.

Measured 2026-12-08 with ddglide's API trace (apitrace=1) inside the game on
.124: pressing Intro probes `cs1.avi` in the current folder, then a CD path the
engine rewrites from install.cfg's movie_path - it swaps the first three
characters for its CD drive's root, so ".\\cutscenes" became "d:\\utscenes" -
then the exe folder. It never looks in cutscenes\\, so with the AVIs there no
movie ever started on any box (.124 on both display paths, .110 on its stock
driver). The disc form "d:\\shock\\cutscenes" fails too: on .110 the engine took
the first CD drive (a Win98 disc in D:), not the one holding SS2. With the AVIs
beside the exe, the intro played on .110 (evidence/run20_movie_path_110) and
through ddglide on .124 (evidence/run19_movie_routing).
"""
import json
import os
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SPEC = REPO / "provisioning" / "discmount" / "specs" / "SystemShock2.json"
TREE = Path("/mnt/retro-share/Files/Games-Library/SystemShock2")
AVIS = ["CREDITS.AVI", "Cs2.avi", "Cs3.avi", "Intro.avi", "cs1.avi", "landing.avi", "shuttle1.avi",
        "shuttle2.avi", "shuttle3.avi", "starport.avi"]


def test_the_launcher_removes_a_stale_cutscenes_copy_only_when_all_ten_are_beside_the_exe():
    pre = json.loads(SPEC.read_text())["prelaunch"]
    line = [ln for ln in pre.splitlines() if 'rd /s /q "%~dp0cutscenes"' in ln]
    assert len(line) == 1, "exactly one cleanup line"
    conds = re.findall(r'if exist "%~dp0([^"]+)"', line[0])
    # every AVI beside the exe, and the old copy actually there, before anything is removed:
    # a box mid-sync (or one given a single test copy, as .124 was) keeps cutscenes\
    assert sorted(c.lower() for c in conds if "\\" not in c) == sorted(a.lower() for a in AVIS)
    assert "cutscenes\\cs1.avi" in conds
    assert "(" not in line[0] and ")" not in line[0]          # CLAUDE.md: no parentheses in generated .bat text


def _mounted():
    return TREE.is_dir() and (TREE / "shock2.exe").is_file()


def test_the_staged_tree_ships_every_cutscene_beside_shock2_exe():
    if not _mounted():
        pytest.skip("SKIPPED LOUDLY: /mnt/retro-share is not mounted - the SS2 tree was NOT checked")
    names = {p.name.lower(): p for p in TREE.iterdir()}
    # the sizes the installer's full list (ILIST.F) gives for its cutscenes##<name> entries
    ilist = (TREE / "ILIST.F").read_text(encoding="latin-1")
    sizes = {m.group(1).lower(): int(m.group(2)) for m in re.finditer(r"cutscenes##([^=\s]+)=(\d+)", ilist)}
    assert sorted(sizes) == sorted(a.lower() for a in AVIS)
    for a in AVIS:
        p = names.get(a.lower())
        assert p is not None, "%s is not beside shock2.exe" % a
        assert p.stat().st_size == sizes[a.lower()], a
    # the engine never reads cutscenes\ - a copy there is 130 MB on every box for nothing
    assert "cutscenes" not in names, "the staged tree still carries cutscenes\\"
