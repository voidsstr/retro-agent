"""_priority.txt must put every title inside the bytes the agent reads.

WHY. GAMESYNC orders its copies from <library>\\_priority.txt, and the agent
reads only the first 8191 bytes of it (agent/src/gamesync.c, the ReadFile in
gs_run). The notes at the top of that file grew past 8 KB, so EVERY title line
fell outside the read: no box logged "_priority.txt ordered ...", and the copy
order the file documents had been applied nowhere - silently. Found on .252
2026-12-05; fixed by moving the list above the notes (the first sync after it
logged "ordered the first 54 of 118 title(s)").

validate-staged-library.py's check_priority_file() FAILs that layout. These
tests pin both directions on synthetic files, plus the agent's read size.
"""
import importlib.util
import os
import re
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(REPO, "scripts", "validate-staged-library.py")
GAMESYNC = os.path.join(REPO, "agent", "src", "gamesync.c")

spec = importlib.util.spec_from_file_location("validate_staged_library", SRC)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

TITLES = ["Quake1", "Halo", "Doom3"]


def _check(body):
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "_priority.txt"), "wb") as f:
        f.write(body)
    return {(p.severity, p.check) for p in v.check_priority_file(d, TITLES)}


def test_list_at_the_top_passes():
    body = b"# order\r\nQuake1\r\nHalo\r\nDoom3\r\n" + b"# note\r\n" * 3000
    assert _check(body) == set()


def test_list_below_8k_of_notes_fails():
    """The 2026-12-05 layout: notes first, list past byte 8191."""
    body = b"# note\r\n" * 2000 + b"Quake1\r\nHalo\r\nDoom3\r\n"
    assert ("fail", "priority-read") in _check(body)


def test_a_line_cut_by_the_read_does_not_count_as_read():
    head = b"Quake1\r\nHalo\r\n"
    pad = b"#" * (v.PRIORITY_READ_BYTES - len(head) - 4) + b"\r\n"
    body = head + pad + b"Doom3\r\n"        # the read ends inside "Doom3"
    assert body.index(b"Doom3") < v.PRIORITY_READ_BYTES < body.index(b"Doom3") + 5
    assert ("fail", "priority-read") in _check(body)


def test_misspelt_title_fails_and_unlisted_only_warns():
    got = _check(b"Quake1\r\nhalo\r\n")
    assert ("fail", "priority-name") in got          # names are exact
    assert ("warn", "priority-unlisted") in got      # Halo, Doom3 still sync


def test_window_matches_the_agent():
    src = open(GAMESYNC, encoding="utf-8", errors="replace").read()
    m = re.search(r'_priority\.txt".*?ReadFile\(ph, buf, (\d+),', src, re.S)
    assert m, "gamesync.c no longer reads _priority.txt the way this test expects"
    assert int(m.group(1)) == v.PRIORITY_READ_BYTES
