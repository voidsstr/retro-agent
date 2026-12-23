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
  cannot be read; a missing, empty or other key is put back with the agent's FILECOPY from the
  share, a read-only attribute kept, and read back - or the cell is refused as `cd-key-invalid`
  and never launched;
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

FAKE_KEY = b"TESTKEYNOTREAL0000"            # NOT a key - a stand-in with a key's shape (18 alnum)
OTHER_KEY = b"OTHERFAKEKEY111111"           # another stand-in of the same shape
TAIL = (b"\r\n// Do not give this file to ANYONE.\r\n"
        b"// id Software or Zenimax will NEVER ask you to send this file to them.\r\n")
GOOD = FAKE_KEY + TAIL
EMPTIED = TAIL.replace(b"\r\n", b"\n")      # what the forced close left: the text, an empty key line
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
    share does not answer) and is refused over a read-only file, as CopyFile is. `attrib` reads
    and sets `readonly`. The game is LAUNCHed from the batch: `game` "healthy" prints GL_VENDOR
    then nothing until the fps line `timedemo_s` after the launch, "stuck" sits at its menu, and
    "auto" is stuck exactly when base\\doomkey holds no FAKE_KEY at the launch (retail 1.3 with
    no key). A WM_CLOSE ends it `exit_s` later (None = never); a forced kill empties the key."""

    def __init__(self, clock, key=GOOD, share=GOOD, game="auto", exit_s=3.0, timedemo_s=400.0):
        self.clock = clock
        self.files = {} if key is None else {KEY: key}
        self.readonly = set()
        self.share = share
        self.game, self.exit_s, self.timedemo_s = game, exit_s, timedemo_s
        self.calls = []
        self.alive_game = None          # {"image", "launched", "close", "steps"}
        self.forced = 0
        self.aa = ""
        self.ip = "10.0.0.9"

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
        good = (self.files.get(KEY) or b"").split(b"\n", 1)[0].strip() == FAKE_KEY
        kind = self.game if self.game != "auto" else ("healthy" if good else "stuck")
        steps = [(8.0, START)] + ([(11.0, GFXINFO), (self.timedemo_s, END)] if kind == "healthy" else [])
        self.alive_game = {"image": "DOOM3.exe", "launched": self.clock.now, "close": None,
                           "steps": steps}
        self.last_game = self.alive_game

    def _log(self):
        g = getattr(self, "last_game", None)
        if g is None:
            return None
        text = "".join(t for at, t in g["steps"] if self.clock.now - g["launched"] >= at)
        return text.encode() if text else None

    # -- the agent -------------------------------------------------------------------------- #
    async def download(self, path):
        self.calls.append(("download", path))
        if path == LOG:
            return self._log()
        return self.files.get(path)

    async def upload(self, path, data):
        self.calls.append(("upload", path))
        self.files[path] = data.encode("latin-1") if isinstance(data, str) else bytes(data)

    async def exec_(self, cmd, timeout=90):
        self.calls.append(("exec", cmd))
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
                self.files[KEY] = EMPTIED           # the 2026-12-22 incident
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
        self.calls.append(("text", cmd))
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
        self.calls.append(("cmd", command))
        if command == "GAMESYNC STATUS":
            return 0, json.dumps({"state": "idle", "elapsed_s": 0})
        if command.startswith("FILECOPY "):
            src, dst = command[len("FILECOPY "):].split("|", 1)
            if self.share is None or src != r"\\192.168.1.122\files\Files\Games-Library\Doom3\base\doomkey":
                return 1, '{"status":"ERROR","error_code":53,"source":"x","dest":"y"}'
            if dst in self.readonly:
                return 1, '{"status":"ERROR","error_code":5,"source":"x","dest":"y"}'
            self.files[dst] = self.share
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
    # the judgement: the key line, compared without case; sizes and lengths said, never the key
    lib_line = bench.doom3_key_line(GOOD)
    assert bench.doom3_key_verdict(GOOD, lib_line)[0] is True
    assert bench.doom3_key_verdict(FAKE_KEY.lower() + TAIL, lib_line)[0] is True
    for bad in (EMPTIED, b"", None, OTHER_KEY + TAIL, FAKE_KEY[:-1] + TAIL):
        ok, said = bench.doom3_key_verdict(bad, lib_line)
        assert ok is False and FAKE_KEY.decode() not in said and OTHER_KEY.decode() not in said
    # read-only, as XP's attrib prints it
    assert bench.attrib_readonly(f"A    R       {KEY}\r\n", KEY) is True
    assert bench.attrib_readonly(f"A            {KEY.lower()}\r\n", KEY) is False
    assert bench.attrib_readonly(f"File not found - {KEY}\r\n", KEY) is None
    assert bench.attrib_readonly("", KEY) is None


@pytest.mark.parametrize("before", [EMPTIED, b"", None, OTHER_KEY + TAIL],
                         ids=["empty-key-line", "zero-bytes", "missing", "another-key"])
def test_a_doom3_launch_puts_a_missing_or_emptied_key_back(bench, lib, clock, capsys, before):
    """The 2026-12-22 state (an empty key line) and its neighbours are put back from the library
    BEFORE anything is staged, read back, and said loudly; an intact key is left alone."""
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

    box = D3Box(clock, key=GOOD)
    asyncio.run(d.prepare(box, 640, 480, 32, {}))
    assert not box.sent("FILECOPY") and not box.sent("attrib") and d.key_said == ""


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


def test_an_unreadable_library_copy_falls_back_to_the_keys_shape_and_says_so(
        bench, clock, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bench, "DOOM3_KEY_LIBRARY", tmp_path / "not-mounted" / "doomkey", raising=False)
    d = bench.Doom3()
    box = D3Box(clock, key=EMPTIED)                          # no key line at all: put back
    asyncio.run(d.prepare(box, 640, 480, 32, {}))
    assert box.files[KEY] == GOOD
    assert "BY SHAPE ONLY" in d.key_said and "put back" in d.key_said
    assert "checked BY SHAPE ONLY" in capsys.readouterr().out
    box = D3Box(clock, key=OTHER_KEY + TAIL)                  # a key's shape: kept, and said
    asyncio.run(d.prepare(box, 640, 480, 32, {}))
    assert box.files[KEY] == OTHER_KEY + TAIL and not box.sent("FILECOPY")
    assert d.key_said == r"base\doomkey checked BY SHAPE ONLY before the launch - the library's copy could not be read"
    assert "checked BY SHAPE ONLY" in capsys.readouterr().out
    box = D3Box(clock, key=b"SHORT1234\r\n")                  # under 16 letters and digits: not a key
    asyncio.run(d.prepare(box, 640, 480, 32, {}))
    assert box.files[KEY] == GOOD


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
    assert box.files[KEY] == GOOD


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
    close, refused, not put back after a cell, judged by shape - says sizes, lengths and
    match / no match only. The key is never in the run log, a row, a note, an exception, a file
    the runner writes, or a command sent to the agent (FILECOPY moves it, nothing types it)."""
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
    monkeypatch.setattr(bench, "DOOM3_KEY_LIBRARY", tmp_path / "not-mounted" / "doomkey", raising=False)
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
    assert "PUT BACK" in text and "BY SHAPE ONLY" in text          # the paths above really ran
    for k in (FAKE_KEY, OTHER_KEY):
        assert k.decode().upper() not in text, "a CD key reached a log, a row or an exception"
