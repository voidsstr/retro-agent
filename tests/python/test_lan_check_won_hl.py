"""lan_check.py - the WON Half-Life mods (TFC, DMC) are driven the way WON
1.1.0.8 actually behaves, measured on .124 on 2026-12-04 (notes.json
gl_tfc_soak; evidence/stability_1204/tfc_console_quit/):

- valve.rc runs autoexec.cfg and `stuffcmds`, and config.cfg runs AFTER the
  command line, so its `unbindall` wiped the binds `+exec lancheck.cfg` made.
  Every soak's first F10 was the stock `quit prompt`: a Win32 "Are you sure
  you want to quit?" box that deactivated the game and held it until the
  harness gave up (TFC and DMC 09-28, TFC 12-04 - whose close then left
  Glide's command FIFO on, G01).
- F5 is the staged config.cfg's own `snapshot`, and it writes <map>NNNN.bmp
  to the ROOT (C:\\Games\\HalfLife1\\2fort0000.bmp), not the mod directory.
- -condebug writes <mod>\\qconsole.log and only "Using secondary sound buffer"
  ever reaches it, so a shot named after the map is the proof of the map.
- `~`, quit, RETURN typed into the console closes hl.exe in ~5 s and Glide
  cleanly (HWCRLSEXCLUSIVE, FIFO off).

The simulated hl.exe below is those measurements; the harness must get a PASS
from it, must never type the console quit when no shot proves the map, and
must never type anything while another window has the focus.
"""
import argparse
import asyncio
import importlib.util
import io
import json
import sys
import time as real_time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PATH = REPO / "scripts" / "benchmarks" / "lan_check.py"
ROOT = r"C:\Games\HalfLife1"
ENV = {"FR_W": "1280", "FR_H": "960", "FR_W43": "1280", "FR_H43": "960"}


@pytest.fixture(scope="module")
def lc():
    if not PATH.exists():
        pytest.skip(f"{PATH} not present")
    spec = importlib.util.spec_from_file_location("lan_check", PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lan_check"] = mod
    spec.loader.exec_module(mod)
    return mod


def bmp_bytes():
    from PIL import Image
    im = Image.new("RGB", (64, 48))
    im.putdata([((x * 7) % 256, (x * 13) % 256, (x * 29) % 256) for x in range(64 * 48)])
    b = io.BytesIO()
    im.save(b, "BMP")
    return b.getvalue()


# --------------------------------------------------------------------------- #
# the class itself
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("tid,mod,start", [("tfc", "tfc", "2fort"), ("dmc", "dmc", "dmc_dm2")])
def test_log_in_the_mod_dir_shots_in_the_root_and_no_cfg(lc, tid, mod, start):
    t = lc.TITLES[tid]()
    p = asyncio.run(t.paths(None))
    assert p["log"] == rf"{ROOT}\{mod}\qconsole.log"
    assert p["shots"] == ROOT, "WON writes <map>NNNN.bmp to the root"
    assert "cfg" not in p, "a cfg on the command line runs before config.cfg's unbindall"
    cmd = t.command(ENV, "soak", None)
    assert cmd.endswith(f"+map {start}") and "+exec" not in cmd


@pytest.mark.parametrize("tid", ["tfc", "dmc"])
def test_no_bound_keys_shots_are_f5_and_the_quit_is_typed_and_gated(lc, tid):
    keys = lc.TITLES[tid]().host_keys("soak", 240, 4)
    names = [k for _, k, *g in keys]
    assert "F10" not in names and "F9" not in names, "F10 is WON's stock `quit prompt`"
    assert names[:4] == ["F5"] * 4
    tail = keys[4:]
    assert [k for _, k, *g in tail] == ["?TILDE", "?TEXT:quit", "?RETURN"]
    assert all(len(k) == 3 for k in tail), "the console quit waits for a shot of the map"
    assert lc.TITLES[tid]().host_keys("timedemo", 240, 4) == []


def test_only_a_shot_named_after_the_start_map_proves_it(lc):
    tfc, dmc = lc.TITLES["tfc"](), lc.TITLES["dmc"]()
    assert tfc.shot_proves_map("2fort0000.bmp") and tfc.shot_proves_map("2FORT0012.BMP")
    assert not tfc.shot_proves_map("0000.bmp")
    assert not tfc.shot_proves_map("2fort0000.bmp.old")
    assert not tfc.shot_proves_map("dmc_dm20000.bmp")
    assert dmc.shot_proves_map("dmc_dm20003.bmp") and not dmc.shot_proves_map("2fort0000.bmp")


class DirBox:
    def __init__(self, rows):
        self.rows = rows

    async def cmd(self, command, timeout=60):
        assert command == rf"DIRLIST {ROOT}"
        return 0, json.dumps(self.rows)


def test_in_game_needs_a_new_or_rewritten_shot_of_the_map(lc):
    t = lc.TITLES["tfc"]()
    p = {"shots": ROOT}
    old = {"name": "2fort0000.bmp", "is_dir": False, "size": 3686454, "modified": "2026-12-04 21:45:24"}
    before = {"2fort0000.bmp": (3686454, "2026-12-04 21:45:24")}
    assert not asyncio.run(t.in_game(DirBox([old]), p, before)), "an OLD shot proves nothing"
    other = {"name": "0000.bmp", "is_dir": False, "size": 9, "modified": "2026-12-04 22:00:00"}
    assert not asyncio.run(t.in_game(DirBox([old, other]), p, before))
    new = {"name": "2fort0001.bmp", "is_dir": False, "size": 3686454, "modified": "2026-12-04 22:00:01"}
    assert asyncio.run(t.in_game(DirBox([old, new]), p, before))
    rewritten = dict(old, modified="2026-12-04 22:03:00")
    assert asyncio.run(t.in_game(DirBox([rewritten]), p, before))


class FgBox:
    def __init__(self, procs, winlist):
        self.procs, self.winlist = procs, winlist

    async def cmd(self, command, timeout=60):
        return 0, json.dumps(self.procs if command == "PROCLIST" else self.winlist)


HL = [{"pid": 1292, "name": "hl.exe"}, {"pid": 552, "name": "retro_agent.exe"}]
AGENT_FG = {"pid": 552, "class": "ConsoleWindowClass", "title": "Retro Remote Agent Version 1.101.0"}


def test_a_typed_key_needs_the_game_to_own_the_foreground(lc):
    own = FgBox(HL, {"windows": [], "foreground": {"pid": 1292, "class": "Half-Life"}})
    assert asyncio.run(lc.game_owns_foreground(own, "hl.exe")) == (True, "")
    ok, why = asyncio.run(lc.game_owns_foreground(FgBox(HL, {"foreground": AGENT_FG}), "hl.exe"))
    assert not ok and "Retro Remote Agent" in why
    ok, why = asyncio.run(lc.game_owns_foreground(FgBox(HL[1:], {"foreground": AGENT_FG}), "hl.exe"))
    assert not ok and why == "game gone"
    # an agent older than 1.91 answers WINLIST with a bare list: running is all we know
    ok, why = asyncio.run(lc.game_owns_foreground(FgBox(HL, [{"pid": 1292}]), "hl.exe"))
    assert ok and "running only" in why


# --------------------------------------------------------------------------- #
# a whole soak against a simulated WON hl.exe
# --------------------------------------------------------------------------- #

class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def time(self):
        return self.now

    def strftime(self, fmt, *a):
        return real_time.strftime(fmt, *a)


class WonHL:
    """hl.exe -game tfc +map 2fort as .124 ran it on 2026-12-04."""

    def __init__(self, clock, start_map="2fort", map_at=40.0, steal_focus_at=None):
        self.clock, self.map, self.map_at, self.steal_focus_at = clock, start_map, map_at, steal_focus_at
        self.running, self.t0, self.console, self.typed, self.dialog = False, None, False, "", False
        self.shots, self.got, self.wm_close = {}, [], 0

    def el(self):
        return self.clock.now - self.t0

    def foreground(self):
        if self.running and self.steal_focus_at is not None and self.el() >= self.steal_focus_at:
            return AGENT_FG
        if self.running and self.dialog:
            return {"pid": 1292, "class": "#32770", "title": "Team Fortress"}
        return {"pid": 1292, "class": "Half-Life", "title": "Team Fortress"} if self.running else AGENT_FG

    async def exec_(self, cmd, timeout=90):
        if 'imagename eq hl.exe' in cmd:
            return "hl.exe                      1292 Console    0    20,000 K\r\n" if self.running \
                else "INFO: No tasks are running which match the specified criteria.\r\n"
        if cmd.startswith("cmd /c tasklist /nh"):
            return "retro_agent.exe 552\r\n" + ("hl.exe 1292\r\n" if self.running else "")
        if cmd.startswith("cmd /c for %I in"):
            return "0\r\n"
        if cmd.startswith("cmd /c taskkill"):
            self.wm_close += 1
        return ""

    async def cmd(self, command, timeout=60):
        if command.startswith("DIRLIST "):
            if command[8:] != ROOT:
                return 0, "[]"
            return 0, json.dumps([{"name": n, "is_dir": False, "size": s, "modified": m}
                                  for n, (s, m) in self.shots.items()])
        if command == "PROCLIST":
            return 0, json.dumps([{"pid": 552, "name": "retro_agent.exe"}]
                                 + ([{"pid": 1292, "name": "hl.exe"}] if self.running else []))
        if command == "WINLIST":
            return 0, json.dumps({"windows": [], "foreground": self.foreground()})
        if command.startswith("UIKEY "):
            self.key(command[6:])
            return 0, "OK"
        return 0, ""

    async def text(self, command, timeout=60):
        assert command == rf"LAUNCH {ROOT}\LANCHECK.BAT"
        self.running, self.t0 = True, self.clock.now
        return '{"pid":1272}'

    async def upload(self, remote, data):
        pass

    async def download(self, remote):
        if remote == rf"{ROOT}\tfc\qconsole.log":
            return b"Using secondary sound buffer\r\n"
        name = remote.rsplit("\\", 1)[-1]
        return bmp_bytes() if remote.startswith(ROOT + "\\") and name in self.shots else None

    def key(self, k):
        self.got.append((round(self.el()), k))
        if not self.running or self.dialog:
            return
        if k == "F5" and self.el() >= self.map_at:           # the staged `snapshot` bind
            self.shots[f"{self.map}{len(self.shots):04d}.bmp"] = (3686454, f"t{self.clock.now}")
        elif k == "F10":                                     # the staged `quit prompt`
            self.dialog = True
        elif k == "TILDE":
            self.console = not self.console
        elif k.startswith("TEXT:") and self.console:
            self.typed += k[5:]
        elif k == "RETURN" and self.console and self.typed == "quit":
            self.running = False


@pytest.fixture
def soak(lc, monkeypatch, tmp_path):
    clock = Clock()
    real_sleep = asyncio.sleep

    async def sleep(s, *a, **k):
        clock.now += s
        await real_sleep(0)

    async def nothing(*a, **k):
        return True

    monkeypatch.setattr(lc, "time", clock)
    monkeypatch.setattr(lc.asyncio, "sleep", sleep)
    monkeypatch.setattr(lc.bench, "quiesce", nothing)
    monkeypatch.setattr(lc.bench, "agent_alive", nothing)

    def run(**kw):
        box = WonHL(clock, **kw)
        args = argparse.Namespace(soak=240, shots=4, soak_frames=0, server="192.168.1.132", max_run=600)
        rec = asyncio.run(lc.run_phase(box, lc.TITLES["tfc"](), ENV, "soak", args, tmp_path))
        return box, rec
    return run


def test_a_tfc_soak_against_won_as_measured_passes_and_quits_through_the_console(lc, soak):
    box, rec = soak()
    sent = [k for _, k in box.got]
    assert sent == ["F5"] * 4 + ["TILDE", "TEXT:quit", "RETURN"], sent
    assert not box.dialog and box.wm_close == 0 and not rec.get("hung")
    assert rec["connected"] is True and len(rec["shots"]) == 4
    assert lc.verdict(rec) == "PASS", lc.verdict(rec)
    quit_at = [t for t, k in box.got if k == "TILDE"][0]
    assert quit_at >= 240, "the console quit is the end of the soak, not part of it"


def test_no_shot_of_the_map_means_nothing_is_typed_into_the_menu(lc, soak):
    box, rec = soak(map_at=float("inf"))
    sent = [k for _, k in box.got]
    assert sent == ["F5"] * 4, f"typed into a game that never reached the map: {sent}"
    assert rec["hung"] and box.wm_close == 1
    v = lc.verdict(rec)
    assert "never entered the game" in v and "no screenshot" in v
    assert sum("never seen in the game" in s for s in rec["keys_sent"]) == 3


def test_nothing_is_typed_while_another_window_has_the_focus(lc, soak):
    box, rec = soak(steal_focus_at=200)
    sent = [k for _, k in box.got]
    assert "TILDE" not in sent and "RETURN" not in sent and not any(k.startswith("TEXT:") for k in sent)
    skipped = [s for s in rec["keys_sent"] if "foreground is Retro Remote Agent" in s]
    assert len(skipped) == 3, rec["keys_sent"]
