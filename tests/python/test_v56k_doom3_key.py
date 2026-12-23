"""
v56k_bench: DOOM 3's CD key, and the runs a lost key cost (2026-12-22, .124, clean-room lane).

A DOOM 3 bench run was force-killed 10 s after WM_CLOSE and left C:\\Games\\Doom3\\base\\doomkey
with an EMPTY key line. Retail DOOM 3 1.3 with no key runs none of its start-up commands
(+gfxInfo, +timedemo): it reaches "--- Common Initialization Complete ---", prints no GL_VENDOR
line and sits at its menu. Its "making context current: succeeded" line made that silent log look
like a timedemo in progress (Doom3.up_re), so the runner waited out --max-run (30 minutes) every
time: five cells lost. The engine rewrites doomkey with DoomConfig.cfg whenever an archived cvar
changes, and 44 DOOM 3 runs had been forced 10 s after WM_CLOSE (none of the cells given 60 s).

The fix, and what these tests hold it to:
- before every DOOM 3 launch (Doom3.prepare, so Doom3Cleanroom and DOOM3_V5.exe get it too)
  base\\doomkey is compared with the library's copy - by its shape only, and said, when that
  cannot be read or holds no key; a missing, empty or other key is put back with the agent's
  FILECOPY from the share, a read-only attribute kept (set again in a finally, and owed to the
  next check by any DOOM 3 lane when the agent stops answering), and read back - or the cell is
  refused as `cd-key-invalid` and never launched;
- the key is judged the way DOOM 3 reads it: the file's first 16 BYTES, all from CDKEY_DIGITS,
  case-sensitive. The engine writes its own copy back (16 characters and its comment text, 130
  bytes) after every run where the file is writable, and that copy is valid - comparing whole
  lines with the library's 18-character line called it a lost key after every healthy run;
- after the close (said on the row) and after EVERY cell (put_back_after_cell) it is checked
  and put back again;
- a run at its menu - no GL_VENDOR after "--- Common Initialization Complete ---" - ends once its
  log has been quiet for --stall-after (`doom3-startup-commands-not-run`); a healthy timedemo,
  silent for minutes after GL_VENDOR, is still waited for;
- DOOM 3 gets 60 s to exit after WM_CLOSE; every other title keeps 10.

THE KEY IS A SECRET. These tests use obviously fake stand-in keys, and check that a key never
reaches the run log, a row, a note, an exception message or a command sent to the agent.
"""

import asyncio
import importlib.util
import inspect
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]

# Retail DOOM 3 1.3 and its key file, as these tests model them - read out of the library's
# DOOM3.exe (md5 7cd77c22..., doom3_v5patch.STOCK_MD5), not out of v56k_bench: ReadCDKey reads the
# file's first 16 BYTES (push 0x10 before f->Read at 0x451172, Copynz(cdkey, buf, 0x11) at
# 0x45118d); CDKeysAreValid (0x451490) accepts them when all 16 are in CDKEY_DIGITS, case-sensitive;
# WriteCDKey writes back Printf("%s%s", cdkey, CDKEY_TEXT) (0x451304-0x451316), and idFile::Printf
# turns every \n into \r\n (its Replace("\n", "\r\n") at 0x44076e).
DIGITS = b"TWSBJCGD7PA23RLH"                # CDKEY_DIGITS (0x755214)
ENGINE_TEXT = (b"\r\n// Do not give this file to ANYONE.\r\n"      # CDKEY_TEXT (0x755170), \r\n'd
               b"// id Software and Activision will NOT ask you to send this file to them.\r\n")

# NOT keys: stand-ins with a key's shape - 16 characters from CDKEY_DIGITS, then the two check
# characters a person types after them (the library's key line is 18), which DOOM 3 never reads
FAKE_KEY = b"AAAABBBBCCCCDDDD00"
OTHER_KEY = b"DDDDCCCCBBBBAAAA11"
TAIL = b"\r\n" + ENGINE_TEXT                # what follows the key line in the library's copy
GOOD = FAKE_KEY + TAIL                      # the library's copy: 134 bytes, an 18-character key line
ENGINE_COPY = FAKE_KEY[:16] + ENGINE_TEXT   # what DOOM 3 writes back over it: 130 bytes, 16 characters
EMPTIED = TAIL.replace(b"\r\n", b"\n")      # what the forced close left: the text, an empty key line


def engine_accepts(data):
    """Whether retail DOOM 3 1.3 runs its start-up commands with this doomkey (the model above:
    the first 16 bytes, up to a NUL, all from CDKEY_DIGITS)."""
    k = (data or b"")[:16].split(b"\0", 1)[0]
    return len(k) == 16 and all(c in DIGITS for c in k)
KEY = r"C:\Games\Doom3\base\doomkey"
LOG = r"C:\Games\Doom3\base\qconsole.log"

# the qconsole.log shapes of .124's DOOM 3 runs (perf_1217 .. perf_1221), cut to the lines that matter
START = ("log file 'qconsole.log' opened on Tue Dec 22 19:10:11 2026\n\n"
         "...PIXELFORMAT 6 selected\n"
         "...making context current: succeeded\n"
         "session initialized\n"
         "--------------------------------------\n"
         "--- Common Initialization Complete ---\n"
         "------------- Warnings ---------------\n"
         "during DOOM 3 initialization...\n"
         "WARNING: idChoiceWindow::InitVars: gui 'guis/mainmenu.gui' window 'SNDBPrimary' "
         "references undefined cvar 's_driver'\n"
         "1 warnings\n\n")
GFXINFO = ("GL_VENDOR: Brian Paul\n"
           "GL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm)\n"
           "GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.105]\n\n"
           "PIXELFORMAT: color(32-bits) Z(24-bit) stencil(8-bits)\n"
           "MODE: 3, 640 x 480 fullscreen hz:N/A\n"
           "--------- Game Map Shutdown ----------\n")
END = "stopped playing .\n2148 frames rendered in 171.3 seconds = 12.5 fps\n"
HEALTHY_LOG = REPO / ("voodoo-cleanroom/vcr-kmd/evidence/perf_1217/icd098/round_098_final/"
                      "d3_098f_warm/doom3-retrogl_640x480_32_cfg5.log")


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


class Clock:
    """The fake time run_one and graceful_kill read: asyncio.sleep moves it, nothing else does."""

    def __init__(self):
        self.now = 1_000_000.0

    def time(self):
        return self.now

    async def sleep(self, s):
        self.now += float(s)


class D3Box:
    """An agent over an in-memory file table with DOOM 3 on it; every call recorded in order.

    FILECOPY copies `share` (the library's doomkey as the box reads it from the share; None = the
    share does not answer) and is refused over a read-only file, as CopyFile is; `filecopy`
    "lies" answers OK and copies nothing, "raises" raises TimeoutError (the share or the agent too
    slow) and "raises-landed" copies and then raises (its answer lost). `dies_after_filecopy`: the
    agent stops answering after that FILECOPY - every later call raises ConnectionRefusedError -
    until revive(). `attrib` reads and sets `readonly`. The game is LAUNCHed from the batch:
    `game` "healthy" prints GL_VENDOR then nothing until the fps line `timedemo_s` after the
    launch, and writes base\\doomkey back as DOOM 3 does - the 16 bytes it read and its comment
    text - unless the file is read-only ("Couldn't write ../base/doomkey."); "stuck" sits at its
    menu; "auto" is stuck exactly when DOOM 3 would refuse the key at the launch
    (engine_accepts). A WM_CLOSE ends it `exit_s` later (None = never); a forced kill empties a
    writable key."""

    def __init__(self, clock, key=GOOD, share=GOOD, game="auto", exit_s=3.0, timedemo_s=400.0,
                 filecopy="ok", dies_after_filecopy=False):
        self.clock = clock
        self.files = {} if key is None else {KEY: key}
        self.readonly = set()
        self.share = share
        self.game, self.exit_s, self.timedemo_s = game, exit_s, timedemo_s
        self.filecopy, self.dies_after_filecopy, self.dead = filecopy, dies_after_filecopy, False
        self.calls = []
        self.alive_game = None          # {"image", "launched", "close", "steps"}
        self.forced = 0
        self.key_writes = 0             # DOOM 3's own writes of base\doomkey
        self.key_writes_refused = 0     # ... that a read-only file refused
        self.aa = ""
        self.ip = "10.0.0.9"

    def revive(self):
        """The agent answers again, and goes on answering."""
        self.dead = self.dies_after_filecopy = False

    def _call(self, kind, what):
        self.calls.append((kind, what))
        if self.dead:
            raise ConnectionRefusedError(f"[fake] {self.ip}:9898 refused")

    # -- the game --------------------------------------------------------------------------- #
    def alive(self, image):
        g = self.alive_game
        if g is None or g["image"].lower() != image.lower():
            return False
        if g["close"] is not None and self.exit_s is not None and \
                self.clock.now >= g["close"] + self.exit_s:
            self.alive_game = None          # closed itself, cleanly
            return False
        return True

    def _launch(self):
        kind = self.game if self.game != "auto" else (
            "healthy" if engine_accepts(self.files.get(KEY)) else "stuck")
        steps = [(8.0, START)] + ([(11.0, GFXINFO), (self.timedemo_s, END)] if kind == "healthy" else [])
        self.alive_game = {"image": "DOOM3.exe", "launched": self.clock.now, "close": None,
                           "steps": steps}
        self.last_game = self.alive_game
        if kind == "healthy" and KEY in self.files:
            # WriteConfiguration: the +set start-up commands change archived cvars, so DOOM 3
            # writes DoomConfig.cfg and its key once they have run - the key as it read it
            if KEY in self.readonly:
                self.key_writes_refused += 1
            else:
                self.files[KEY] = self.files[KEY][:16] + ENGINE_TEXT
                self.key_writes += 1

    def _log(self):
        g = getattr(self, "last_game", None)
        if g is None:
            return None
        text = "".join(t for at, t in g["steps"] if self.clock.now - g["launched"] >= at)
        return text.encode() if text else None

    # -- the agent -------------------------------------------------------------------------- #
    async def download(self, path):
        self._call("download", path)
        if path == LOG:
            return self._log()
        return self.files.get(path)

    async def upload(self, path, data):
        self._call("upload", path)
        self.files[path] = data.encode("latin-1") if isinstance(data, str) else bytes(data)

    async def exec_(self, cmd, timeout=90):
        self._call("exec", cmd)
        m = re.search(r'attrib ([+-])r "([^"]+)"', cmd)
        if m:
            if m.group(1) == "-":
                self.readonly.discard(m.group(2))
            elif m.group(2) in self.files:
                self.readonly.add(m.group(2))
            return ""
        m = re.search(r'attrib "([^"]+)"', cmd)
        if m:
            p = m.group(1)
            if p not in self.files:
                return f"File not found - {p}\r\n"
            return f"A    {'R' if p in self.readonly else ' '}       {p}\r\n"
        m = re.search(r'taskkill /f /im "([^"]+)"', cmd)
        if m:
            if self.alive(m.group(1)):
                self.alive_game = None
                self.forced += 1
                if KEY not in self.readonly:
                    self.files[KEY] = EMPTIED       # the 2026-12-22 incident
            return ""
        m = re.search(r'taskkill /im "([^"]+)"', cmd)
        if m:
            if self.alive(m.group(1)) and self.alive_game["close"] is None:
                self.alive_game["close"] = self.clock.now
            return ""
        m = re.search(r'tasklist /fi "imagename eq ([^"]+)"', cmd)
        if m:
            if self.alive(m.group(1)):
                return f"{m.group(1)}                   1234 Console                 0     81,234 K\r\n"
            return "INFO: No tasks are running which match the specified criteria.\r\n"
        m = re.search(r'del /f /q "([^"]+)"', cmd)
        if m:
            if m.group(1) == LOG:
                self.last_game = None
            self.files.pop(m.group(1), None)
            return ""
        return ""

    async def text(self, cmd, timeout=60):
        self._call("text", cmd)
        if cmd == "SYSINFO":
            return json.dumps({"memory": {"avail_mb": 120, "load_percent": 50}})
        if cmd.startswith("REGWRITE"):
            self.aa = cmd.split()[-1]
            return "OK"
        if cmd.startswith("REGREAD"):
            return json.dumps({"values": [{"name": "SSTH3_SLI_AA_CONFIGURATION", "data": self.aa}]})
        if cmd.startswith("LAUNCH"):
            self._launch()
        return "OK"

    async def cmd(self, command, timeout=60):
        self._call("cmd", command)
        if command == "GAMESYNC STATUS":
            return 0, json.dumps({"state": "idle", "elapsed_s": 0})
        if command.startswith("FILECOPY "):
            src, dst = command[len("FILECOPY "):].split("|", 1)
            if self.filecopy == "lies":         # says it copied, copied nothing
                return 0, '{"status":"OK","bytes_copied":134,"source":"x","dest":"y"}'
            if self.share is None or src != r"\\192.168.1.122\files\Files\Games-Library\Doom3\base\doomkey":
                return 1, '{"status":"ERROR","error_code":53,"source":"x","dest":"y"}'
            if dst in self.readonly:
                return 1, '{"status":"ERROR","error_code":5,"source":"x","dest":"y"}'
            if self.filecopy != "raises":
                self.files[dst] = self.share
            if self.dies_after_filecopy:
                self.dead = True
            if self.filecopy.startswith("raises"):
                raise TimeoutError("[fake] FILECOPY: no answer in 60 s")
            return 0, '{"status":"OK","bytes_copied":%d,"source":"x","dest":"y"}' % len(self.share)
        return 1, "ERR unknown"

    def sent(self, needle):
        return [c for c in self.calls if needle.lower() in c[1].lower()]


@pytest.fixture
def lib(tmp_path, monkeypatch, bench):
    """The library's doomkey, on THIS host: a file holding the stand-in key."""
    path = tmp_path / "library" / "doomkey"
    path.parent.mkdir()
    path.write_bytes(GOOD)
    monkeypatch.setattr(bench, "DOOM3_KEY_LIBRARY", path, raising=False)
    return path


@pytest.fixture(autouse=True)
def _no_readonly_debt_between_tests(bench):
    """Doom3.KEY_READONLY_OWED is shared by every DOOM 3 lane of a campaign - and so by every test
    in this module, which loads v56k_bench once. (getattr: so the tests still say what fails on a
    v56k_bench without it.)"""
    owed = getattr(bench.Doom3, "KEY_READONLY_OWED", set())
    owed.clear()
    yield
    owed.clear()


@pytest.fixture
def clock(bench, monkeypatch):
    c = Clock()
    monkeypatch.setattr(bench.time, "time", c.time)
    monkeypatch.setattr(bench.asyncio, "sleep", c.sleep)
    return c


def _diag(monkeypatch, box_hangs=None):
    calls = {"hang_stacks": 0}

    async def none(*a, **k):
        return None

    async def nothing(*a, **k):
        return {}

    async def hang_stacks(*a, **k):
        calls["hang_stacks"] += 1

    async def process_alive(box, proc):
        return box.alive(proc)
    monkeypatch.setitem(sys.modules, "v56k_diag", SimpleNamespace(
        watson_fetch=none, watson_clear=none, blocking_modal=none, capture=nothing,
        hang_stacks=hang_stacks, process_alive=process_alive))
    return calls


def _run(bench, title, box, tmp_path, max_run=1800.0, stall_after=100.0):
    args = SimpleNamespace(env=[], ini=None, cvar=None, engine_shot=False, outdir=tmp_path / "out",
                           max_run=max_run, stall_after=stall_after)
    args.outdir.mkdir(exist_ok=True)
    return asyncio.run(bench.run_one(box, title, 640, 480, 32, 5, r"SYSTEM\x\Glide", args))


def _launch_time(box):
    return box.last_game["launched"]


# --------------------------------------------------------------------------- #
# A. the key, before every launch
# --------------------------------------------------------------------------- #

def test_the_key_is_compared_with_the_library_and_put_back_from_the_share(bench):
    """Where the reference lives (the host's read-only mount) and where FILECOPY takes it from
    (the same file, as the box sees the share); the box's file follows the title's own root."""
    assert bench.DOOM3_KEY_LIBRARY == Path("/mnt/retro-share/Files/Games-Library/Doom3/base/doomkey")
    assert bench.DOOM3_KEY_SHARE == r"\\192.168.1.122\files\Files\Games-Library\Doom3\base\doomkey"
    assert bench.Doom3().key_path == KEY
    assert bench.Doom3(root=r"D:\G\Doom3").key_path == r"D:\G\Doom3\base\doomkey"
    # the judgement, as DOOM 3 reads the file: its first 16 BYTES, compared exactly with the
    # library's 16 (the library's line is 18 characters: the key and two check characters the
    # engine never reads); sizes and lengths said, never the key
    lib_line = bench.doom3_key_line(GOOD)
    assert len(GOOD) == 134 and len(lib_line) == 18 and len(ENGINE_COPY) == 130   # as measured
    secret = [k.decode() for k in (FAKE_KEY, FAKE_KEY[:16], OTHER_KEY, OTHER_KEY[:16])]
    for good in (GOOD, ENGINE_COPY,                     # the library's copy; DOOM 3's own rewrite
                 FAKE_KEY[:-1] + TAIL,                  # 17 characters: the same 16 first
                 FAKE_KEY[:16] + b"\r\n",
                 FAKE_KEY[:16] + b"XYZ" + TAIL):        # whatever follows the 16 on the line
        assert engine_accepts(good)
        ok, said = bench.doom3_key_verdict(good, lib_line)
        assert ok is True and "matches" in said and not any(s in said for s in secret), said
    assert "130 bytes, key line 16 characters" in bench.doom3_key_verdict(ENGINE_COPY, lib_line)[1]
    for bad in (EMPTIED, b"", None, FAKE_KEY[:15] + TAIL,
                b" " + GOOD,                            # DOOM 3 reads the space: not a key
                FAKE_KEY.lower() + TAIL,                # CDKeysAreValid is case-sensitive
                FAKE_KEY[:8] + b"\0" + FAKE_KEY[9:] + TAIL,
                OTHER_KEY + TAIL):                      # a key DOOM 3 would take - but another one
        ok, said = bench.doom3_key_verdict(bad, lib_line)
        assert ok is False and not any(s in said for s in secret), said
        assert bad == OTHER_KEY + TAIL or not engine_accepts(bad)
    # with no library key to compare with, a key's shape as DOOM 3 checks it: 16 characters from
    # CDKEY_DIGITS - not merely 16 letters and digits
    for good in (GOOD, ENGINE_COPY, OTHER_KEY + TAIL):
        ok, said = bench.doom3_key_verdict(good, None, "the library's copy could not be read")
        assert ok is True and "checked BY SHAPE ONLY" in said and not any(s in said for s in secret)
    for bad in (EMPTIED, None, b"0000111122223333\r\n", FAKE_KEY.lower() + TAIL, b" " + GOOD,
                FAKE_KEY[:15] + TAIL):
        assert not engine_accepts(bad)
        assert bench.doom3_key_verdict(bad, None, "why")[0] is False
    # read-only, as XP's attrib prints it
    assert bench.attrib_readonly(f"A    R       {KEY}\r\n", KEY) is True
    assert bench.attrib_readonly(f"A            {KEY.lower()}\r\n", KEY) is False
    assert bench.attrib_readonly(f"File not found - {KEY}\r\n", KEY) is None
    assert bench.attrib_readonly("", KEY) is None


@pytest.mark.parametrize("before", [EMPTIED, b"", None, OTHER_KEY + TAIL, FAKE_KEY.lower() + TAIL],
                         ids=["empty-key-line", "zero-bytes", "missing", "another-key", "lower-case"])
def test_a_doom3_launch_puts_a_missing_or_emptied_key_back(bench, lib, clock, capsys, before):
    """The 2026-12-22 state (an empty key line) and its neighbours are put back from the library
    BEFORE anything is staged, read back, and said loudly; an intact key - the library's copy or
    DOOM 3's own rewrite of it - is left alone."""
    box = D3Box(clock, key=before)
    d = bench.Doom3()
    asyncio.run(d.prepare(box, 640, 480, 32, {}))
    assert box.files[KEY] == GOOD
    copies = box.sent("FILECOPY")
    assert [c[1] for c in copies] == [rf"FILECOPY {bench.DOOM3_KEY_SHARE}|{KEY}"]
    staged = [c[1] for c in box.calls if c[0] == "upload"]
    assert box.calls.index(copies[0]) < box.calls.index(("upload", staged[0]))
    assert r"C:\Games\Doom3\V56KBENCH.BAT" in staged        # and then it is launched as before
    assert d.key_said == r"base\doomkey had no valid CD key before the launch - put back from the library"
    out = capsys.readouterr().out
    assert "DOOM 3 CD KEY BEFORE THE LAUNCH" in out and "DOOM 3 CD KEY PUT BACK" in out

    for intact in (GOOD, ENGINE_COPY):
        box = D3Box(clock, key=intact)
        asyncio.run(d.prepare(box, 640, 480, 32, {}))
        assert box.files[KEY] == intact
        assert not box.sent("FILECOPY") and not box.sent("attrib") and d.key_said == ""
    assert "CD KEY" not in capsys.readouterr().out


def test_a_read_only_key_is_put_back_and_stays_read_only(bench, lib, clock):
    """.124's key was made read-only as a stop-gap: CopyFile cannot replace a read-only file, so
    the attribute is cleared for the copy and set again after it."""
    box = D3Box(clock, key=EMPTIED)
    box.readonly.add(KEY)
    asyncio.run(bench.Doom3().prepare(box, 640, 480, 32, {}))
    assert box.files[KEY] == GOOD and KEY in box.readonly
    order = [c[1] for c in box.calls if "attrib" in c[1] or "FILECOPY" in c[1]]
    assert order == [f'cmd /c attrib "{KEY}"', f'cmd /c attrib -r "{KEY}"',
                     f"FILECOPY {bench.DOOM3_KEY_SHARE}|{KEY}",
                     f'cmd /c attrib +r "{KEY}"', f'cmd /c attrib "{KEY}"']
    # a key that was not read-only is not made read-only
    box = D3Box(clock, key=EMPTIED)
    asyncio.run(bench.Doom3().prepare(box, 640, 480, 32, {}))
    assert box.files[KEY] == GOOD and KEY not in box.readonly and not box.sent("attrib +r")


@pytest.mark.parametrize("filecopy", ["raises", "raises-landed"], ids=["not-landed", "landed"])
def test_a_filecopy_that_raises_still_sets_the_read_only_attribute_again(bench, lib, clock, capsys,
                                                                       filecopy):
    """The copy clears the read-only attribute first (CopyFile cannot replace a read-only file).
    A FILECOPY that raises - its answer lost, the share slower than 60 s - must not leave the file
    writable: the attribute is set again in a finally and read back, and the FILECOPY's own
    exception goes on (the campaign files the cell as an error and checks the key after it)."""
    box = D3Box(clock, key=EMPTIED, filecopy=filecopy)
    box.readonly.add(KEY)
    with pytest.raises(TimeoutError):
        asyncio.run(bench.Doom3().prepare(box, 640, 480, 32, {}))
    assert KEY in box.readonly
    order = [c[1] for c in box.calls if "attrib" in c[1] or "FILECOPY" in c[1]]
    assert order == [f'cmd /c attrib "{KEY}"', f'cmd /c attrib -r "{KEY}"',
                     f"FILECOPY {bench.DOOM3_KEY_SHARE}|{KEY}",
                     f'cmd /c attrib +r "{KEY}"', f'cmd /c attrib "{KEY}"']
    assert box.files[KEY] == (GOOD if filecopy == "raises-landed" else EMPTIED)
    assert not [c for c in box.calls if c[0] == "upload"] and not box.sent("LAUNCH")
    assert "NOT restored" not in capsys.readouterr().out


@pytest.mark.parametrize("filecopy", ["raises", "raises-landed"], ids=["not-landed", "landed"])
@pytest.mark.parametrize("next_lane", ["same", "doom3v5"])
def test_a_read_only_attribute_that_could_not_be_set_again_is_said_and_set_at_the_next_check(
        bench, lib, clock, capsys, filecopy, next_lane):
    """The agent stops answering right after the FILECOPY, so the finally cannot set the attribute
    again. That is said loudly, the FILECOPY's exception goes on (not the dead agent's), and the
    next check of that box's key - the campaign's after the cell, or the other DOOM 3 lane's,
    which shares the file - sets it again, whether the key is then intact (the copy landed) or
    has to be put back once more. Another box owes nothing."""
    box = D3Box(clock, key=EMPTIED, filecopy=filecopy, dies_after_filecopy=True)
    box.readonly.add(KEY)
    d = bench.Doom3()
    with pytest.raises(TimeoutError):           # the FILECOPY's - not a ConnectionRefusedError
        asyncio.run(d.prepare(box, 640, 480, 32, {}))
    out = capsys.readouterr().out
    assert "!!! DOOM 3 CD KEY: read-only attribute NOT restored" in out and KEY in out
    assert KEY not in box.readonly                                  # the loss is real, and was said
    assert bench.Doom3.KEY_READONLY_OWED == {(box.ip, KEY)}
    other = D3Box(clock)                                            # another box: nothing owed
    other.ip = "10.0.0.10"
    assert asyncio.run(bench.put_back_after_cell(other, d)) == "" and not other.sent("attrib")
    box.revive()
    box.filecopy = "ok"
    nxt = d if next_lane == "same" else bench.Doom3(exe="DOOM3_V5.exe")
    assert nxt.key_path == KEY
    asyncio.run(bench.put_back_after_cell(box, nxt))
    assert KEY in box.readonly and box.files[KEY] == GOOD and not bench.Doom3.KEY_READONLY_OWED
    out = capsys.readouterr().out
    assert "read-only again" in out
    if filecopy == "raises":                    # put back once more: cleared and set again
        assert "DOOM 3 CD KEY PUT BACK" in out
    # owed once, set once: the check after that finds nothing to do
    n = len(box.calls)
    asyncio.run(bench.put_back_after_cell(box, d))
    assert not [c for c in box.calls[n:] if "attrib" in c[1]] and KEY in box.readonly


def test_a_key_that_cannot_be_put_back_refuses_the_cell_instead_of_a_30_minute_wait(
        bench, lib, clock, tmp_path, monkeypatch):
    """The share does not answer: the cell is `cd-key-invalid`, names base\\doomkey, and nothing
    is staged or launched - not a run that sits at its menu until --max-run."""
    _diag(monkeypatch)
    box = D3Box(clock, key=EMPTIED, share=None)
    t0 = clock.now
    row = _run(bench, bench.Doom3(), box, tmp_path)
    assert row["status"] == "cd-key-invalid"
    assert KEY in row["notes"] and "not launched" in row["notes"]
    assert not box.sent("LAUNCH") and not [c for c in box.calls if c[0] == "upload"]
    assert clock.now - t0 < 60
    # every DOOM 3 lane gets the same guard: it lives in Doom3.prepare, before anything else
    async def staged(*a, **k):
        return "0.1.105"
    monkeypatch.setattr(bench, "_stage_local_glide", staged)
    monkeypatch.setattr(bench, "glide_label", staged)
    for tid, api in (("doom3", None), ("doom3", "retrogl"), ("doom3", "allours"),
                     ("doom3v5", None), ("doom3v5", "retrogl"), ("doom3v5", "allours")):
        t = bench.TITLES[tid](api)
        if hasattr(t, "stage_icd"):
            monkeypatch.setattr(t, "stage_icd", staged)
        box = D3Box(clock, key=EMPTIED, share=None)
        with pytest.raises(bench.CellRefused) as e:
            asyncio.run(t.prepare(box, 640, 480, 32, {}))
        assert e.value.status == "cd-key-invalid" and KEY in e.value.note, (tid, api)
        assert not [c for c in box.calls if c[0] == "upload"], (tid, api)


def test_a_filecopy_that_says_ok_but_lands_nothing_is_not_believed(bench, lib, clock, tmp_path,
                                                                    monkeypatch):
    """The file is read back after the FILECOPY: an OK that landed nothing is a key that could
    not be put back - refused as `cd-key-invalid`, never launched to sit at its menu."""
    _diag(monkeypatch)
    box = D3Box(clock, key=EMPTIED, filecopy="lies")
    row = _run(bench, bench.Doom3(), box, tmp_path)
    assert row["status"] == "cd-key-invalid" and "not launched" in row["notes"]
    assert box.sent("FILECOPY") and not box.sent("LAUNCH") and box.files[KEY] == EMPTIED
    state, said, _ = asyncio.run(bench.Doom3().ensure_key(D3Box(clock, key=EMPTIED, filecopy="lies"),
                                                          "IN THE TEST"))
    assert state == "failed" and "could not be put back" in said


def test_an_unreadable_library_copy_falls_back_to_the_keys_shape_and_says_so(
        bench, clock, tmp_path, monkeypatch, capsys):
    missing = tmp_path / "not-mounted" / "doomkey"
    monkeypatch.setattr(bench, "DOOM3_KEY_LIBRARY", missing, raising=False)
    d = bench.Doom3()
    box = D3Box(clock, key=EMPTIED)                          # no key line at all: put back
    asyncio.run(d.prepare(box, 640, 480, 32, {}))
    assert box.files[KEY] == GOOD
    assert "BY SHAPE ONLY" in d.key_said and "put back" in d.key_said
    assert "checked BY SHAPE ONLY" in capsys.readouterr().out
    for kept in (OTHER_KEY + TAIL, ENGINE_COPY):              # a key's shape: kept, and said
        box = D3Box(clock, key=kept)
        asyncio.run(d.prepare(box, 640, 480, 32, {}))
        assert box.files[KEY] == kept and not box.sent("FILECOPY")
        assert d.key_said == (r"base\doomkey checked BY SHAPE ONLY before the launch - the library's "
                              f"copy {missing} could not be read (FileNotFoundError)")
        assert "checked BY SHAPE ONLY" in capsys.readouterr().out
    for not_a_key in (b"SHORT1234\r\n",                       # under 16 characters
                      b"0000111122223333\r\n"):               # 16, none from DOOM 3's key alphabet
        box = D3Box(clock, key=not_a_key)
        asyncio.run(d.prepare(box, 640, 480, 32, {}))
        assert box.files[KEY] == GOOD


@pytest.mark.parametrize("library", [EMPTIED, b"AAAABBBB\r\n" + ENGINE_TEXT, b"0000111122223333\r\n"],
                         ids=["empty-key-line", "short-key-line", "not-the-key-alphabet"])
def test_a_library_copy_with_no_key_in_it_is_never_the_reference(bench, lib, clock, capsys, library):
    """A library doomkey that has itself lost its key is no reference: the box's key is judged by
    its shape only, and that is said in the log and on the row. An emptied key on the box does
    not 'match' it: it is put back from the share - which holds the same broken copy - and the
    cell is refused instead of launched to sit at its menu."""
    lib.write_bytes(library)
    d = bench.Doom3()
    box = D3Box(clock, key=GOOD, share=library)
    asyncio.run(d.prepare(box, 640, 480, 32, {}))
    assert box.files[KEY] == GOOD and not box.sent("FILECOPY")
    assert d.key_said.startswith(r"base\doomkey checked BY SHAPE ONLY before the launch - "
                                 f"the library's copy {lib} ({len(library)} bytes, key line ")
    assert d.key_said.endswith("holds no CD key DOOM 3 would accept")
    out = capsys.readouterr().out
    assert "checked BY SHAPE ONLY" in out and "holds no CD key DOOM 3 would accept" in out
    box = D3Box(clock, key=EMPTIED, share=library)
    with pytest.raises(bench.CellRefused) as e:
        asyncio.run(d.prepare(box, 640, 480, 32, {}))
    assert e.value.status == "cd-key-invalid" and "BY SHAPE ONLY" in e.value.note
    assert not [c for c in box.calls if c[0] == "upload"]


# --------------------------------------------------------------------------- #
# B. the key, after the close and after every cell
# --------------------------------------------------------------------------- #

def test_a_close_that_empties_the_key_is_put_back_and_said_on_the_row(bench, lib, clock, tmp_path,
                                                                     monkeypatch):
    """A game that will not take WM_CLOSE is forced after its 60 s, and the forced kill empties
    the key (the incident): run_one puts the library's copy back and the row says so."""
    _diag(monkeypatch)
    box = D3Box(clock, exit_s=None)
    row = _run(bench, bench.Doom3(), box, tmp_path)
    assert row["status"] == "ok" and box.forced == 1
    assert box.files[KEY] == GOOD
    assert "DOOM3.exe was still running 60 s after WM_CLOSE and was FORCE-killed" in row["notes"]
    assert r"the close left base\doomkey without its CD key - put back from the library" in row["notes"]


def test_doom3s_own_rewrite_of_the_key_is_left_alone_after_a_healthy_run(bench, lib, clock, tmp_path,
                                                                        monkeypatch, capsys):
    """Once base\\doomkey is writable - the redo's last step clears .124's stop-gap read-only
    attribute, and before 2026-12-22 it was - DOOM 3 writes its own copy over the library's in
    every run (with DoomConfig.cfg, once the start-up commands have changed archived cvars): the
    16 characters it read and its comment text, 130 bytes, a 16-character key line. That is a
    valid key. No put-back, no FILECOPY, nothing on the row, nothing after the cell - and the
    next cell runs on it."""
    _diag(monkeypatch)
    box = D3Box(clock, exit_s=5.0)
    row = _run(bench, bench.Doom3(), box, tmp_path)
    assert box.key_writes == 1 and box.files[KEY] == ENGINE_COPY        # DOOM 3 rewrote it
    assert row["status"] == "ok" and box.forced == 0
    assert not box.sent("FILECOPY") and not box.sent("attrib")
    assert "doomkey" not in row["notes"] and "CD key" not in row["notes"]
    assert asyncio.run(bench.put_back_after_cell(box, bench.Doom3())) == ""
    row = _run(bench, bench.Doom3(), box, tmp_path)                    # the next cell
    assert row["status"] == "ok" and float(row["avg_fps"]) == 12.5 and box.key_writes == 2
    assert box.files[KEY] == ENGINE_COPY and not box.sent("FILECOPY") and "doomkey" not in row["notes"]
    out = capsys.readouterr().out
    assert "CD KEY" not in out and "PUT BACK" not in out
    # read-only, DOOM 3 cannot write it ("Couldn't write ../base/doomkey."): the library's copy stays
    box = D3Box(clock, exit_s=5.0)
    box.readonly.add(KEY)
    row = _run(bench, bench.Doom3(), box, tmp_path)
    assert row["status"] == "ok" and box.key_writes_refused == 1 and box.key_writes == 0
    assert box.files[KEY] == GOOD and KEY in box.readonly and not box.sent("FILECOPY")


def test_put_back_after_cell_restores_doom3s_key_after_any_cell(bench, lib, clock, capsys):
    """The campaign loop's after-every-cell hook (also after a cell that raised, a failed launch,
    a game that would not die): the key goes back, or the failure is said - with DOOM 3's own
    next step, not the id Tech 3 keep-file advice - and the campaign goes on."""
    d = bench.Doom3()
    box = D3Box(clock, key=EMPTIED)
    said = asyncio.run(bench.put_back_after_cell(box, d))
    assert "put back from the library" in said and box.files[KEY] == GOOD
    capsys.readouterr()
    assert asyncio.run(bench.put_back_after_cell(box, d)) == ""        # intact: silent
    assert "DOOM 3 CD KEY" not in capsys.readouterr().out
    box = D3Box(clock, key=EMPTIED, share=None)
    line = asyncio.run(bench.put_back_after_cell(box, d))
    assert line.startswith("!! GAME CONFIG NOT PUT BACK for DOOM 3: RuntimeError: ") and KEY in line
    out = capsys.readouterr().out
    assert "the next DOOM 3 cell checks it before its launch" in out and ".v56kkeep" not in out


# --------------------------------------------------------------------------- #
# C. a run at its menu ends; a quiet timedemo does not
# --------------------------------------------------------------------------- #

def test_a_run_stuck_at_its_menu_ends_after_stall_after(bench, lib, clock, tmp_path, monkeypatch):
    """No GL_VENDOR after "--- Common Initialization Complete ---" and a log quiet for
    --stall-after: the start-up commands never ran. The cell ends with a status that names the
    cause and a note pointing at base\\doomkey - not "no-fps-line" after a 30-minute max_run."""
    diag = _diag(monkeypatch)
    box = D3Box(clock, game="stuck")
    row = _run(bench, bench.Doom3(), box, tmp_path, max_run=1800.0, stall_after=100.0)
    assert row["status"] == "doom3-startup-commands-not-run"
    assert r"base\doomkey" in row["notes"] and "quiet for 100 s" in row["notes"]
    waited = clock.now - _launch_time(box)
    assert 100 < waited < 200, waited                     # stall_after, not max_run (1800)
    assert diag["hang_stacks"] == 0 and box.forced == 0   # not a hang: closed with WM_CLOSE


def test_a_healthy_timedemo_silent_after_gl_vendor_is_waited_for_and_closed_cleanly(
        bench, lib, clock, tmp_path, monkeypatch):
    """GL_VENDOR (from +gfxInfo) right after the warnings block, then six minutes of nothing
    while the timed demo plays: still waited for, measured, and closed with WM_CLOSE - the game
    takes 25 s to exit, which the old 10 s allowance turned into a forced kill."""
    _diag(monkeypatch)
    box = D3Box(clock, exit_s=25.0, timedemo_s=400.0)
    row = _run(bench, bench.Doom3(), box, tmp_path, max_run=1800.0, stall_after=100.0)
    assert row["status"] == "ok" and float(row["avg_fps"]) == 12.5
    assert row["gl_vendor"] == "Brian Paul"
    assert clock.now - _launch_time(box) >= 400
    assert box.forced == 0 and not box.sent("taskkill /f")
    assert "FORCE-killed" not in row["notes"] and "doomkey" not in row["notes"]
    assert box.files[KEY] == ENGINE_COPY and not box.sent("FILECOPY")   # DOOM 3's own copy, left alone


def test_the_menu_detector_reads_the_real_logs(bench):
    """On a real healthy run (perf_1217): the full log, and the log cut anywhere after GL_VENDOR,
    are not stuck; the same log cut where the 2026-12-22 runs stopped - right after the warnings
    block - is. A refused start (ERROR) keeps its own path (Doom3.up_re)."""
    if not HEALTHY_LOG.exists():
        pytest.skip(f"{HEALTHY_LOG} not present")
    raw = HEALTHY_LOG.read_text(errors="replace")
    d = bench.Doom3()
    cut = raw.index("GL_VENDOR:")
    assert d.stuck_at_menu(raw) is None
    assert d.stuck_at_menu(raw[:raw.index("--- Common Initialization Complete ---")]) is None
    st = d.stuck_at_menu(raw[:cut])
    assert st and st[0] == "doom3-startup-commands-not-run" and KEY in st[1]
    assert d.stuck_at_menu(raw[:cut].replace("\n", "\r\n")) is not None
    assert d.stuck_at_menu(raw[:cut + 40]) is None
    assert d.stuck_at_menu(raw[:cut] + "ERROR: Couldn't load demo1\n") is None
    assert not re.search(d.up_re, raw[:cut] + "ERROR: Couldn't load demo1\n")


# --------------------------------------------------------------------------- #
# D. DOOM 3's 60 s to exit
# --------------------------------------------------------------------------- #

def test_doom3_gets_60_s_to_exit_and_every_other_title_keeps_10(bench):
    for tid, make in bench.TITLES.items():
        for api in ((None, "retrogl", "allours") if tid.startswith("doom3") else (None,)):
            t = make(api) if api else make()
            want = 60 if tid.startswith("doom3") else 10
            assert bench.close_wait_s(None, t) == want, (tid, api)
            assert bench.close_wait_s({}, t) == want, (tid, api)
            # a cell that asks for an exit file still gets EXIT_FILE_WAIT_S, whatever the title
            assert bench.close_wait_s({"RETROGL_PROF": r"C:\p.txt"}, t) == max(want, bench.EXIT_FILE_WAIT_S)
    assert bench.close_wait_s({}) == 10 and bench.close_wait_s(None) == 10
    # every close of a DOOM 3 honours it: after the run, before the launch, after a cell that raised
    run = inspect.getsource(bench.run_one)
    assert "wait = close_wait_s(env, title)" in run
    assert "await graceful_kill(box, title.proc, wait_s=close_wait_s(None, title))" in run
    assert "await graceful_kill(box, t.proc, wait_s=close_wait_s(None, t))" in inspect.getsource(bench.amain)
    prep = inspect.getsource(bench.Doom3.prepare)
    assert prep.index("await graceful_kill(box, self.proc, wait_s=self.close_allowance_s)") < \
        prep.index("await self.ensure_key(box,")


# --------------------------------------------------------------------------- #
# the key is a secret
# --------------------------------------------------------------------------- #

def test_the_key_never_reaches_a_log_a_row_an_exception_or_the_agent(bench, lib, clock, tmp_path,
                                                                    monkeypatch, capsys):
    """Every path that handles the key - put back before the launch, put back after a forced
    close, refused, an OK that landed nothing, a read-only attribute not set again, not put back
    after a cell, judged by shape (no library copy; a library copy with no key) - says sizes,
    lengths and match / no match only. The key - the whole line or the 16 characters DOOM 3
    reads - is never in the run log, a row, a note, an exception, a file the runner writes, or a
    command sent to the agent (FILECOPY moves it, nothing types it)."""
    _diag(monkeypatch)
    said, boxes = [], []
    box = D3Box(clock, key=OTHER_KEY + TAIL, exit_s=None)        # wrong before, emptied by the close
    boxes.append(box)
    row = _run(bench, bench.Doom3(), box, tmp_path)
    assert row["status"] == "ok" and box.files[KEY] == GOOD
    assert "put back from the library" in row["notes"] and "the close left" in row["notes"]
    said += [str(v) for v in row.values()]
    box = D3Box(clock, key=EMPTIED, share=None)
    boxes.append(box)
    row = _run(bench, bench.Doom3(), box, tmp_path)
    assert row["status"] == "cd-key-invalid"
    said += [str(v) for v in row.values()]
    with pytest.raises(bench.CellRefused) as e:
        asyncio.run(bench.Doom3().prepare(box, 640, 480, 32, {}))
    said.append(str(e.value))
    with pytest.raises(RuntimeError) as e:
        asyncio.run(bench.Doom3().put_back_configs(box))
    said.append(str(e.value))
    said.append(asyncio.run(bench.put_back_after_cell(box, bench.Doom3())))
    box = D3Box(clock, key=OTHER_KEY + TAIL, filecopy="lies")     # an OK that landed nothing
    boxes.append(box)
    row = _run(bench, bench.Doom3(), box, tmp_path)
    assert row["status"] == "cd-key-invalid"
    said += [str(v) for v in row.values()]
    box = D3Box(clock, key=OTHER_KEY + TAIL, filecopy="raises", dies_after_filecopy=True)
    box.readonly.add(KEY)                                         # the attribute not set again
    boxes.append(box)
    with pytest.raises(TimeoutError) as e:
        asyncio.run(bench.Doom3().prepare(box, 640, 480, 32, {}))
    said.append(str(e.value))
    for library in (tmp_path / "not-mounted" / "doomkey", tmp_path / "broken" / "doomkey"):
        if library.parent.name == "broken":                       # a library copy with no key
            library.parent.mkdir()
            library.write_bytes(EMPTIED)
        monkeypatch.setattr(bench, "DOOM3_KEY_LIBRARY", library, raising=False)
        box = D3Box(clock, key=OTHER_KEY + TAIL)
        boxes.append(box)
        d = bench.Doom3()
        asyncio.run(d.prepare(box, 640, 480, 32, {}))
        said.append(d.key_said)
    cap = capsys.readouterr()
    said += [cap.out, cap.err]
    said += [p.read_bytes().decode("latin-1") for p in (tmp_path / "out").rglob("*") if p.is_file()]
    said += [c[1] for b in boxes for c in b.calls]
    text = "\n".join(said).upper()
    for ran in ("PUT BACK", "BY SHAPE ONLY", "NOT RESTORED", "COULD NOT BE READ",
                "HOLDS NO CD KEY"):                               # the paths above really ran
        assert ran in text, ran
    for k in (FAKE_KEY, FAKE_KEY[:16], OTHER_KEY, OTHER_KEY[:16]):
        assert k.decode().upper() not in text, "a CD key reached a log, a row or an exception"
