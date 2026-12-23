"""d3key.py - DOOM 3's CD key file on .124 against the staged library's copy (clean-room lane, 2026-12-22,
voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0105_d3redo).

The ICD 0.1.105 gate (perf_1221/icd0105) lost five DOOM 3 cells to a force-killed run that left
C:\\Games\\Doom3\\base\\doomkey with an EMPTY key line: a retail DOOM 3 1.3 adds no start-up command
without a valid key, so every later run sat at its main menu and used up its 30-minute cell. The redo
step guards the file with d3key.py before every round and at its put-back. Pinned here, against a
simulated agent (no network):

* check: 0 only when the box holds the library's bytes; 1 when they differ or the file is ABSENT (DIRLIST
  does not list it); 2 (no verdict) when the library copy is unreadable or has no plausible key line, when
  the agent does not answer (after 3 tries), or when DOWNLOAD is refused for a file DIRLIST lists or
  cannot list - an unreadable file is never "absent";
* guard: a damaged file is put back from the share; a read-only attribute is cleared first and set again
  in a finally (also when FILECOPY does not answer); the result is checked again; a library copy with no
  key line is never copied; a right file is not touched;
* guard --readonly: the file must also be read-only on return (set and read back), exit 3 when it cannot be;
* close: a running DOOM3.exe is asked with taskkill WITHOUT /f and waited for, never forced;
* the key's text never reaches the output - only sizes and the key line's length.
"""
import asyncio
import importlib.util
import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
D3KEY = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icd0105_d3redo/d3key.py"

KEY = b"QWERTYUIOPASDFGHJK"                       # a stand-in, not any real key
TEXT = b"\r\n// Do not give this file to ANYONE.\r\n// stand-in trailer\r\n"
GOOD = KEY + TEXT
EMPTY = b"\r\n" + TEXT                            # the shape .124 was left with
FORCE = re.compile(r"(?i)(?:^|\s)/f(?:\s|$)")     # taskkill's /f token (tasklist's /fi is not it)


def load():
    spec = importlib.util.spec_from_file_location("d3key_redo", D3KEY)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.RETRY_S = 0
    m.POLL_S = 0
    return m


class FakeBox:
    """The agent commands d3key.py uses: DOWNLOAD (Box.download: None when refused), DIRLIST, EXEC attrib /
    tasklist / taskkill, FILECOPY."""

    def __init__(self, m, content, readonly=False, copy_ok=True, lib=GOOD, dead=False, refuse=False,
                 dirlist="ok", ro_sticks=True, copy_hangs=False, doom3=0):
        self.m = m
        self.content = content
        self.readonly = readonly
        self.copy_ok = copy_ok
        self.lib = lib
        self.dead = dead
        self.refuse = refuse              # DOWNLOAD refused although the file is there
        self.dirlist = dirlist            # "ok", "fail" (error status) or "empty" ([])
        self.ro_sticks = ro_sticks        # attrib +r takes
        self.copy_hangs = copy_hangs      # FILECOPY never answers (the client times out)
        self.doom3 = doom3                # 0 no DOOM3.exe; n > 0 closes n polls after WM_CLOSE; -1 never
        self.asked = False
        self.log = []

    async def download(self, remote):
        self.log.append(("DOWNLOAD", remote))
        if self.dead:
            raise ConnectionRefusedError("agent gone")
        assert remote == self.m.BOX_KEY
        return None if self.refuse else self.content

    async def exec_(self, cmdline, timeout=90.0):
        self.log.append(("EXEC", cmdline))
        if self.dead:
            raise ConnectionRefusedError("agent gone")
        if cmdline.startswith("cmd /c tasklist"):
            if self.doom3 > 0 and self.asked:
                self.doom3 -= 1
                if self.doom3 == 0:
                    return "INFO: No tasks are running which match the specified criteria.\r\n"
            return ("DOOM3.exe   1424 Console  0  150,000 K\r\n" if self.doom3
                    else "INFO: No tasks are running which match the specified criteria.\r\n")
        if cmdline.startswith("cmd /c taskkill"):
            assert not FORCE.search(cmdline)
            self.asked = True
            return ""
        assert cmdline.endswith(self.m.BOX_KEY)
        if cmdline.startswith("attrib +r "):
            self.readonly = self.ro_sticks
            return ""
        if cmdline.startswith("attrib -r "):
            self.readonly = False
            return ""
        raise AssertionError(cmdline)

    async def cmd(self, command, timeout=60.0):
        self.log.append(("CMD", command))
        if self.dead:
            raise ConnectionRefusedError("agent gone")
        if command.startswith("DIRLIST "):
            assert command == f"DIRLIST {self.m.BOX_DIR}"
            if self.dirlist == "fail":
                return 1, '{"error":"no such folder"}'
            if self.dirlist == "empty":
                return 0, "[]"
            entries = [{"name": "pak000.pk4", "is_dir": False, "size": 1, "readonly": False}]
            if self.content is not None:
                entries.append({"name": "DoomKey", "is_dir": False, "size": len(self.content),
                                "readonly": self.readonly})
            return 0, json.dumps(entries)
        assert command == f"FILECOPY {self.m.SHARE_KEY}|{self.m.BOX_KEY}"
        if self.copy_hangs:
            raise asyncio.TimeoutError()
        if self.readonly or not self.copy_ok:
            return 1, '{"error":"CopyFile failed (5)"}'
        self.content = self.lib
        return 0, '{"status":"OK","bytes_copied":%d}' % len(self.lib)

    def execs(self):
        return [c for k, c in self.log if k == "EXEC"]


@pytest.fixture
def m():
    return load()


@pytest.fixture
def lib(tmp_path):
    p = tmp_path / "doomkey"
    p.write_bytes(GOOD)
    return p


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def never_the_key(capsys):
    yield
    out = capsys.readouterr()
    assert KEY.decode() not in out.out + out.err


def test_check_verdicts(m, lib):
    assert run(m.check(FakeBox(m, GOOD), lib)) == 0
    assert run(m.check(FakeBox(m, EMPTY), lib)) == 1
    assert run(m.check(FakeBox(m, None), lib)) == 1                     # absent: DIRLIST does not list it
    assert run(m.check(FakeBox(m, GOOD + b"\r\n"), lib)) == 1           # any byte off is "not the library's"
    assert run(m.check(FakeBox(m, GOOD), lib.parent / "absent")) == 2   # nothing to judge against
    box = FakeBox(m, GOOD, dead=True)
    assert run(m.check(box, lib)) == 2                                  # the agent did not answer...
    assert [k for k, _ in box.log] == ["DOWNLOAD"] * m.TRIES            # ...three times


def test_a_refused_download_is_unreadable_never_absent(m, lib):
    assert run(m.check(FakeBox(m, GOOD, refuse=True), lib)) == 2        # DIRLIST lists it
    assert run(m.check(FakeBox(m, None, dirlist="fail"), lib)) == 2     # DIRLIST failed
    assert run(m.check(FakeBox(m, None, dirlist="empty"), lib)) == 2    # an empty listing is a failed one
    box = FakeBox(m, GOOD, refuse=True)
    assert run(m.guard(box, lib)) == 2 and not any(c.startswith("FILECOPY") for k, c in box.log if k == "CMD")


def test_a_library_copy_without_a_key_line_is_never_copied(m, tmp_path):
    bad = tmp_path / "doomkey"
    bad.write_bytes(EMPTY)
    box = FakeBox(m, GOOD, lib=EMPTY)
    assert run(m.check(box, bad)) == 2
    assert run(m.guard(box, bad)) == 2
    assert box.content == GOOD and not any(c.startswith("FILECOPY") for k, c in box.log if k == "CMD")
    short = tmp_path / "short"
    short.write_bytes(b"ABC123\r\n" + TEXT)
    assert run(m.check(FakeBox(m, GOOD), short)) == 2


def test_guard_puts_a_damaged_file_back_and_keeps_read_only(m, lib, capsys):
    box = FakeBox(m, EMPTY, readonly=True)
    assert run(m.guard(box, lib)) == 0
    assert box.content == GOOD and box.readonly is True
    seq = [c for k, c in box.log if k in ("EXEC", "CMD") and not c.startswith("DIRLIST")]
    assert seq == [f"attrib -r {m.BOX_KEY}", f"FILECOPY {m.SHARE_KEY}|{m.BOX_KEY}", f"attrib +r {m.BOX_KEY}"]
    out = capsys.readouterr().out
    assert "had to be put back" in out and "read-only: yes" in out
    assert KEY.decode() not in out


def test_guard_sets_read_only_again_when_filecopy_never_answers(m, lib):
    box = FakeBox(m, EMPTY, readonly=True, copy_hangs=True)
    assert run(m.guard(box, lib)) == 1                                  # the read-back decides: not copied
    assert box.readonly is True
    assert box.execs()[-1] == f"attrib +r {m.BOX_KEY}"


def test_guard_leaves_a_writable_file_writable(m, lib):
    box = FakeBox(m, None, readonly=False)
    assert run(m.guard(box, lib)) == 0
    assert box.content == GOOD and box.readonly is False
    assert not any(c.startswith("attrib") for c in box.execs())


def test_guard_readonly_makes_a_right_writable_file_read_only(m, lib):
    box = FakeBox(m, GOOD, readonly=False)
    assert run(m.guard(box, lib, readonly=True)) == 0
    assert box.readonly is True and box.content == GOOD
    assert box.execs() == [f"attrib +r {m.BOX_KEY}"]
    assert not any(c.startswith("FILECOPY") for k, c in box.log if k == "CMD")


def test_guard_readonly_after_a_put_back(m, lib):
    box = FakeBox(m, EMPTY, readonly=False)
    assert run(m.guard(box, lib, readonly=True)) == 0
    assert box.content == GOOD and box.readonly is True


def test_guard_readonly_exit_3_when_the_attribute_does_not_take(m, lib, capsys):
    box = FakeBox(m, GOOD, readonly=False, ro_sticks=False)
    assert run(m.guard(box, lib, readonly=True)) == 3
    assert "NOT read-only" in capsys.readouterr().out
    box = FakeBox(m, GOOD, readonly=False, dirlist="fail")
    assert run(m.guard(box, lib, readonly=True)) == 3                   # attributes unreadable: not "fine"


def test_guard_touches_nothing_when_the_file_is_right(m, lib):
    box = FakeBox(m, GOOD, readonly=True)
    assert run(m.guard(box, lib)) == 0
    assert [k for k, _ in box.log] == ["DOWNLOAD"]
    box = FakeBox(m, GOOD, readonly=True)
    assert run(m.guard(box, lib, readonly=True)) == 0
    assert box.execs() == []                                            # read, never written


def test_guard_reports_a_copy_that_failed(m, lib, capsys):
    box = FakeBox(m, EMPTY, copy_ok=False)
    assert run(m.guard(box, lib)) == 1
    assert box.content == EMPTY
    assert "FILECOPY FAILED" in capsys.readouterr().out


def test_guard_never_copies_without_a_library_verdict(m, lib):
    box = FakeBox(m, EMPTY)
    assert run(m.guard(box, lib.parent / "absent")) == 2
    assert not any(c.startswith("FILECOPY") for k, c in box.log if k == "CMD")


def test_close_asks_and_waits_and_never_forces(m):
    box = FakeBox(m, GOOD, doom3=0)
    assert run(m.close_doom3(box)) == 0
    assert not any("taskkill" in c for c in box.execs())               # nothing running: nothing asked
    box = FakeBox(m, GOOD, doom3=3)
    assert run(m.close_doom3(box)) == 0
    assert any(c.startswith('cmd /c taskkill /im "DOOM3.exe"') for c in box.execs())
    box = FakeBox(m, GOOD, doom3=-1)
    assert run(m.close_doom3(box)) == 1                                 # still running: said, not forced
    assert not any(c.startswith("cmd /c taskkill") and FORCE.search(c) for c in box.execs())
    assert run(m.close_doom3(FakeBox(m, GOOD, dead=True))) == 2


def test_shape_never_carries_the_key(m):
    s = m.shape(GOOD)
    assert KEY.decode() not in s and f"key line {len(KEY)}" in s
    assert m.shape(EMPTY).endswith("key line 0 character(s)")
    assert m.shape(None) == "no file"
    assert m.plausible(GOOD) and not m.plausible(EMPTY) and not m.plausible(b"ABC-DEF-GHI-JKL-MNO\r\n")
