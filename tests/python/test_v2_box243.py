"""voodoo-cleanroom/voodoo2/tools/box243.py (clean-room lane, Voodoo 2, .243): the read-only
check before a night with no reboot and between its steps (workflow v2-mglx-m1-243, 2026-12-23).
Against a fake agent: no hardware.

What is pinned:
- it sends PING, SYSINFO, PROCLIST, WINLIST, GAMESYNC STATUS, DIRLIST and DOWNLOAD only, on one
  connection it always closes;
- "nothing Glide ran in this boot" is PROVEN only from the agent's own log after the last
  "boot:   AGENTRUN.BAT starting" line - a Glide LAUNCH there (read whole, quotes and all)
  disproves it, a log that lost the line or a different agent build cannot prove it, and so
  does a write in the Quake II folder after the boot began (a game run from the desktop leaves
  no line in the agent's log); pkttime is not Glide; a Glide run in an EARLIER boot does not count;
- a person at the box, between steps: a new window, a new dialog, a new unknown process, the
  agent or the chat client gone or restarted, a lower uptime or a new "console control event"
  each stop it; Windows' own helpers, the screensaver and the job's own DOS box do not;
- the morning's real .243 state (2026-12-23 06:50) would have stopped it: the chat client's DOS
  VM orphaned by a PROCKILL, the one that kept Windows from restarting at 07:07;
- no live deployhold is a stop; the raw logs go outside the repo and the JSON masks credentials.
"""
import asyncio
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "voodoo-cleanroom" / "voodoo2" / "tools" / "box243.py"
spec = importlib.util.spec_from_file_location("box243", TOOL)
b243 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b243)
deployhold = sys.modules["deployhold"]

AGENT, CHAT, CHAT_VM, AGENT_VM = 4294787963, 4294836000, 4294836100, 4294787719
PROCS = [  # .243's PROCLIST of 2026-12-23 06:50 (results/mglx1223/state/pre_065032.json), the
    # orphan and DDHELP left out, the chat client and its DOS VM added as a fresh boot has them
    {"pid": 4293895895, "name": "C:\\WINDOWS\\SYSTEM\\KERNEL32.DLL", "parent_pid": 2124358911},
    {"pid": 4294938983, "name": "C:\\WINDOWS\\SYSTEM\\MSGSRV32.EXE", "parent_pid": 4293895895},
    {"pid": 4294961143, "name": "C:\\WINDOWS\\SYSTEM\\MPREXE.EXE", "parent_pid": 4294938983},
    {"pid": 4294839383, "name": "C:\\WINDOWS\\SYSTEM\\mmtask.tsk", "parent_pid": 4294938983},
    {"pid": 4294838727, "name": "C:\\WINDOWS\\SYSTEM\\MSTASK.EXE", "parent_pid": 4294961143},
    {"pid": 4294843367, "name": "C:\\WINDOWS\\EXPLORER.EXE", "parent_pid": 4294938983},
    {"pid": 4294867335, "name": "C:\\WINDOWS\\TASKMON.EXE", "parent_pid": 4294843367},
    {"pid": 4294899795, "name": "C:\\WINDOWS\\SYSTEM\\SYSTRAY.EXE", "parent_pid": 4294843367},
    {"pid": AGENT, "name": "C:\\RETRO_AGENT\\RETRO_AGENT.EXE", "parent_pid": 4294780459},
    {"pid": AGENT_VM, "name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "parent_pid": AGENT},
    {"pid": CHAT, "name": "C:\\RETRO_AGENT\\RETRO_CHAT.EXE", "parent_pid": 4294843367},
    {"pid": CHAT_VM, "name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "parent_pid": CHAT},
]


def signed(pid):
    return pid - (1 << 32)


WINS = [{"hwnd": "00000190", "title": "Retro Remote Agent Version 1.106.2", "class": "tty", "pid": signed(AGENT)},
        {"hwnd": "000001A0", "title": "Retro Chat", "class": "tty", "pid": signed(CHAT)},
        {"hwnd": "00000104", "title": "Program Manager", "class": "Progman", "pid": -123929}]
OLD_BOOT = ["boot:   AGENTRUN.BAT starting ",
            "[23:46:43][MAIN ] Retro Remote Agent Version 1.106.2 starting (mode=console)",
            '[23:50:01][MAIN ] [0] CMD: "LAUNCH C:\\WINDOWS\\COMMAND.COM /E:4096 /C C:\\V2\\RUN.BAT" (51 bytes)',
            '[07:07:40][MAIN ] REBOOT: initiating via "rundll32.exe shell32.dll,SHExitWindowsEx 6" (pid 5)']
THIS_BOOT = ["boot:   AGENTRUN.BAT starting ", "boot:   share via W: ", "boot:   share version: ", "1.106.2 ",
             "boot:   already on the share's version ", "boot:   starting the agent - minimized ",
             "--- log opened (raw win32) ---",
             "[19:42:31][MAIN ] Retro Remote Agent Version 1.106.2 starting (mode=console)",
             '[22:05:01][MAIN ] [0] CMD: "PROCLIST" (8 bytes)']
LOG_MTIME = "2026-12-23 22:10:00"     # the box's clock; the uptime puts the boot at 19:42:00
UPTIME = 8880
TOP = [("3dfxgl.dll", "2026-12-22 23:10:04"), ("glide2x.dll", "2026-12-22 23:10:02"),
       ("ref_gl.dll", "2001-12-01 10:00:00"), ("quake2.exe", "2001-12-01 10:00:00"),
       ("Play Quake II - Voodoo.bat", "2026-11-20 10:00:00")]
BASEQ2 = [("config.cfg", "2026-12-22 23:09:58"), ("autoexec.cfg", "2026-11-20 10:00:00"),
          ("fleetres.cfg", "2026-12-21 18:00:00"), ("FLEETKEY.CFG", "2026-12-23 19:43:10"),
          ("pak0.pak", "1997-12-01 10:00:00")]
DLL = {"glide2x.dll": b"g2" * 9, "3dfxgl.dll": b"gl" * 9}


def lines(*parts):
    return ("\r\n".join(x for p in parts for x in p) + "\r\n").encode("latin-1")


class Fake:
    def __init__(self, procs=PROCS, wins=WINS, log0=None, log1=None, uptime=UPTIME, version="1.106.2",
                 hostname="N5R5L9", top=TOP, baseq2=BASEQ2, gs="done", log_mtime=LOG_MTIME, dll=DLL):
        self.procs, self.wins, self.uptime, self.version, self.hostname = procs, wins, uptime, version, hostname
        self.log0 = lines(THIS_BOOT) if log0 is None else log0
        self.log1 = lines(OLD_BOOT) if log1 is None else log1
        self.top, self.baseq2, self.gs, self.log_mtime, self.dll = top, baseq2, gs, log_mtime, dll
        self.cmds, self.closed = [], False

    async def send_command(self, cmd, binary_payload=None):
        self.cmds.append(cmd)
        j = lambda o: (0, json.dumps(o).encode())  # noqa: E731
        if cmd == "PING":
            return 0, b"PONG"
        if cmd == "SYSINFO":
            return j({"hostname": self.hostname, "agent_version": self.version, "uptime_seconds": self.uptime})
        if cmd == "PROCLIST":
            return j(self.procs)
        if cmd == "WINLIST":
            return j({"windows": self.wins, "foreground": self.wins[1] if len(self.wins) > 1 else {}})
        if cmd == "GAMESYNC STATUS":
            return j({"state": self.gs, "failed_files": 0})
        if cmd == "DIRLIST E:\\GAMES\\Quake2Win9x":
            return j([{"name": "baseq2", "is_dir": True}]
                     + [{"name": n, "is_dir": False, "size": 1, "modified": m} for n, m in self.top])
        if cmd == "DIRLIST E:\\GAMES\\Quake2Win9x\\baseq2":
            return j([{"name": n, "is_dir": False, "size": 1, "modified": m} for n, m in self.baseq2])
        if cmd == "DIRLIST C:\\RETRO_AGENT":
            ent = [{"name": "agent.log", "is_dir": False, "modified": self.log_mtime}]
            if self.log1 is not False:
                ent.append({"name": "agent.log.1", "is_dir": False, "modified": "2026-12-23 07:07:41"})
            return j(ent)
        if cmd == "DOWNLOAD C:\\RETRO_AGENT\\agent.log":
            return 1, self.log0
        if cmd == "DOWNLOAD C:\\RETRO_AGENT\\agent.log.1":
            return 1, self.log1
        m = re.match(r"DOWNLOAD E:\\GAMES\\Quake2Win9x\\(\S+)$", cmd)
        if m and m.group(1).lower() in self.dll:
            return 1, self.dll[m.group(1).lower()]
        return 0xFF, b"ERR unknown"

    async def close(self, graceful=True):
        self.closed = True


def held(tmp_path):
    d = tmp_path / "holds"
    deployhold.hold(b243.HOST, 60, by="deployhold.py (test)", why="v2-mglx-m1-243", hold_dir=str(d))
    return str(d)


def run(tmp_path, fake, what="pre", hold=True, extra=()):
    hold_dir = held(tmp_path) if hold else str(tmp_path / "noholds")

    async def connect(h, p):
        return fake
    out, ev = tmp_path / "state", tmp_path / "evidence"
    had = set(out.glob("*.json")) if out.exists() else set()
    rc = b243.main([what, "--out", str(out), "--evidence", str(ev), "--hold-dir", hold_dir] + list(extra),
                   connect=connect)
    new = sorted(set(out.glob("*.json")) - had) if out.exists() else []
    assert len(new) <= 1, new
    return rc, (json.loads(new[0].read_text()) if new else None)


def pre_json(tmp_path, fake=None):
    rc, st = run(tmp_path, fake or Fake())
    assert rc == 0, st["stop"]
    p = tmp_path / "base.json"
    p.write_text(json.dumps(st))
    return p


# --- what it sends -----------------------------------------------------------------------------

def test_tonights_state_is_go_and_it_only_reads(tmp_path):
    fake = Fake()
    rc, st = run(tmp_path, fake)
    assert rc == 0 and st["stop"] == []
    assert st["boot"]["verdict"] == "PROVEN"
    assert st["boot"]["boot_began"] == "2026-12-23 19:42:00"
    assert [w["kind"] for w in st["windows"]] == ["agent", "chat", "shell"]
    assert fake.closed
    assert all(c.split(" ")[0] in ("PING", "SYSINFO", "PROCLIST", "WINLIST", "GAMESYNC", "DIRLIST", "DOWNLOAD")
               for c in fake.cmds), fake.cmds
    assert "GAMESYNC STATUS" in fake.cmds and not any(c.startswith("GAMESYNC ") and c != "GAMESYNC STATUS"
                                                      for c in fake.cmds)


def test_the_source_sends_nothing_but_reads():
    """one way to the wire (cmd), and every call of it, or of text(), names a read"""
    src = TOOL.read_text()
    assert len(re.findall(r"send_command\(", src)) == 1 and "c.send_command(text)" in src
    allowed = {"PING", "SYSINFO", "PROCLIST", "WINLIST", "GAMESYNC STATUS", "DIRLIST", "DOWNLOAD"}
    calls = re.findall(r"(?<!def )\b(?:cmd|text)\(([^)]*)\)", src)
    assert len(calls) >= 9, calls
    for arg in calls:
        lit = re.match(r'\s*"([^"]*)"', arg)
        assert arg.strip() == "t" or (lit and lit.group(1).strip() in allowed), arg


def test_the_connection_is_closed_when_a_read_fails(tmp_path):
    fake = Fake()
    fake.send_command_real = fake.send_command

    async def broken(cmd, binary_payload=None):
        if cmd == "WINLIST":
            return 0xFF, b"ERR busy"
        return await fake.send_command_real(cmd)
    fake.send_command = broken
    rc, st = run(tmp_path, fake)
    assert rc == 2 and st is None and fake.closed


def test_an_unreachable_box_writes_nothing(tmp_path):
    async def connect(h, p):
        raise OSError("connection refused")
    out = tmp_path / "state"
    assert b243.main(["pre", "--out", str(out), "--hold-dir", held(tmp_path)], connect=connect) == 2
    assert not out.exists()


# --- nothing Glide in this boot ----------------------------------------------------------------

def test_a_glide_launch_in_this_boot_disproves_it(tmp_path):
    log0 = lines(THIS_BOOT, ['[20:10:00][MAIN ] [0] CMD: "LAUNCH C:\\WINDOWS\\COMMAND.COM /E:4096 /C C:\\V2\\RUN.BAT" (51 bytes)'])
    rc, st = run(tmp_path, Fake(log0=log0))
    assert rc == 1 and st["boot"]["verdict"] == "DISPROVEN"
    assert any("boot DISPROVEN" in s and "C:\\V2\\RUN.BAT" in s for s in st["stop"])


def test_a_command_with_quotes_in_it_is_read_whole(tmp_path):
    """the agent quotes the command, which may quote its own path: `[^"]*` would read 'LAUNCH '"""
    log0 = lines(THIS_BOOT, ['[20:10:00][MAIN ] [0] CMD: "LAUNCH "E:\\GAMES\\Quake2Win9x\\quake2.exe" +set vid_ref gl" (64 bytes)'])
    rc, st = run(tmp_path, Fake(log0=log0))
    assert st["boot"]["verdict"] == "DISPROVEN", st["boot"]
    assert "quake2.exe" in st["boot"]["glide_commands"][0]


def test_a_truncated_command_is_still_read(tmp_path):
    long = "LAUNCH C:\\RETRO_AGENT\\GLRESET9.EXE " + "x" * 60
    log0 = lines(THIS_BOOT, ['[20:10:00][MAIN ] [0] CMD: "%s"... (140 bytes)' % long[:80]])
    rc, st = run(tmp_path, Fake(log0=log0))
    assert st["boot"]["verdict"] == "DISPROVEN"


@pytest.mark.parametrize("cmd, verdict", [
    ("LAUNCH C:\\BENCH\\J0R0.BAT", "DISPROVEN"),          # dos_win9x_bench.py: a game, named nowhere else
    ("EXEC dir E:\\GAMES\\Quake2Win9x", "UNPROVEN"),
    ("EXEC mem /c", "UNPROVEN"),
    ("CLICKSHOT 40 60 dbl", "UNPROVEN"),                   # a double-click on a desktop icon starts a game
    ("UIKEY RETURN", "UNPROVEN"),
    ('LAUNCH C:\\RETRO_AGENT\\WINKEY9X.EXE "Retro Chat" CLOSE', "UNPROVEN"),
    ("LAUNCH C:\\PKTTIME\\RUN.BAT 660d4ebc & C:\\V2\\X.EXE", "DISPROVEN"),
    ("LAUNCH C:\\PKTTIME\\RUN.BAT 660d4ebc C:\\X.EXE", "UNPROVEN"),
])
def test_only_a_command_known_to_run_no_glide_clears_the_boot(tmp_path, cmd, verdict):
    log0 = lines(THIS_BOOT, ['[20:10:00][MAIN ] [0] CMD: "%s" (%d bytes)' % (cmd, len(cmd))])
    rc, st = run(tmp_path, Fake(log0=log0))
    assert rc == 1 and st["boot"]["verdict"] == verdict, st["boot"]


def test_pkttime_is_not_glide(tmp_path):
    log0 = lines(THIS_BOOT, ['[22:20:00][MAIN ] [0] CMD: "LAUNCH C:\\PKTTIME\\RUN.BAT 660d4ebc" (35 bytes)',
                             '[22:21:00][MAIN ] [0] CMD: "LAUNCH C:\\RETRO_AGENT\\WINTEXT9.EXE" (34 bytes)'])
    rc, st = run(tmp_path, Fake(log0=log0))
    assert rc == 0 and st["boot"]["verdict"] == "PROVEN" and len(st["boot"]["cleared_commands"]) == 2


def test_a_glide_run_in_an_earlier_boot_does_not_count(tmp_path):
    rc, st = run(tmp_path, Fake(log1=lines(OLD_BOOT)))
    assert st["boot"]["verdict"] == "PROVEN" and st["boot"]["glide_commands"] == []


def test_the_boot_line_may_be_in_the_rotated_log(tmp_path):
    rc, st = run(tmp_path, Fake(log1=lines(OLD_BOOT, THIS_BOOT[:6]), log0=lines(THIS_BOOT[6:])))
    assert rc == 0 and st["boot"]["verdict"] == "PROVEN"


def test_a_log_that_lost_the_boot_line_proves_nothing(tmp_path):
    rc, st = run(tmp_path, Fake(log1=False, log0=lines(THIS_BOOT[7:])))
    assert rc == 1 and st["boot"]["verdict"] == "UNPROVEN"
    assert "this boot's start is not in the log" in st["boot"]["why"]


def test_another_agent_build_proves_nothing(tmp_path):
    rc, st = run(tmp_path, Fake(version="1.106.3"))
    assert rc == 1 and st["boot"]["verdict"] == "UNPROVEN" and "SYSINFO says 1.106.3" in st["boot"]["why"]


def test_a_reboot_asked_after_the_boot_line_proves_nothing(tmp_path):
    log0 = lines(THIS_BOOT, ['[21:00:00][MAIN ] REBOOT: initiating via "rundll32.exe shell32.dll,SHExitWindowsEx 6" (pid 9)'])
    rc, st = run(tmp_path, Fake(log0=log0))
    assert st["boot"]["verdict"] == "UNPROVEN" and "reboot or shutdown" in st["boot"]["why"]


def test_quake2_written_after_the_boot_began_is_unproven(tmp_path):
    """a person who played from the desktop: Quake II wrote config.cfg at its quit"""
    q2 = [(n, "2026-12-23 20:15:12" if n == "config.cfg" else m) for n, m in BASEQ2]
    rc, st = run(tmp_path, Fake(baseq2=q2))
    assert rc == 1 and st["boot"]["verdict"] == "UNPROVEN"
    assert st["boot"]["tree_written_after_boot"] == ["baseq2\\config.cfg 2026-12-23 20:15:12"]


def test_the_agents_own_fleetkey_write_is_not_a_game_run(tmp_path):
    rc, st = run(tmp_path, Fake())          # FLEETKEY.CFG was written at 19:43:10, after the boot
    assert st["boot"]["verdict"] == "PROVEN" and st["boot"]["tree_written_after_boot"] == []


def test_a_boot_time_it_cannot_read_proves_nothing(tmp_path):
    rc, st = run(tmp_path, Fake(log_mtime=None))
    assert rc == 1 and st["boot"]["verdict"] == "UNPROVEN" and "boot time could not be read" in st["boot"]["why"]


# --- the box as the job must find it -----------------------------------------------------------

def test_the_mornings_real_state_would_have_stopped_it(tmp_path):
    """06:50 on 2026-12-23: the chat client's DOS VM, orphaned by v2run's PROCKILL, is what kept
    Windows from restarting at 07:07 - the agent console titled TIMER9X is the agent's"""
    morning = json.loads((ROOT / "voodoo-cleanroom" / "voodoo2" / "results" / "mglx1223" / "state"
                          / "pre_065032.json").read_text())
    fake = Fake(procs=morning["proclist"], wins=morning["winlist"]["windows"])
    rc, st = run(tmp_path, fake)
    assert rc == 1
    assert [w["kind"] for w in st["windows"]] == ["agent", "shell"]
    assert any("WINOA386.MOD pid 4294887043" in s and "will not shut down" in s for s in st["stop"])


def test_no_live_hold_is_a_stop(tmp_path):
    rc, st = run(tmp_path, Fake(), hold=False)
    assert rc == 1 and any("no live deployhold" in s for s in st["stop"])


@pytest.mark.parametrize("change, words", [
    (dict(wins=WINS + [{"hwnd": "9", "title": "Quake 2", "class": "#32770", "pid": -5}]), "dialog 'Quake 2'"),
    (dict(wins=WINS + [{"hwnd": "9", "title": "MS-DOS Prompt", "class": "tty", "pid": -5}]), "MS-DOS Prompt"),
    (dict(procs=PROCS + [{"pid": 77, "name": "E:\\GAMES\\Quake2Win9x\\quake2.exe", "parent_pid": 4294843367}]),
     "running: QUAKE2.EXE"),
    (dict(gs="copying"), "GAMESYNC is copying"),
    (dict(hostname="DELL2-PC"), "the wrong machine"),
    (dict(log0=lines(THIS_BOOT, ["[21:00:00][MAIN ] console control event 2 (power_pending=0)"])),
     "console had a control event"),
])
def test_pre_stops_on_what_the_job_did_not_leave(tmp_path, change, words):
    rc, st = run(tmp_path, Fake(**change))
    assert rc == 1 and any(words in s for s in st["stop"]), st["stop"]


def test_pre_judges_the_game_folder_against_the_plan(tmp_path):
    plan = json.loads((ROOT / "voodoo-cleanroom" / "voodoo2" / "plans" / "xport2_inert.json").read_text())
    fin = plan["box_final"]
    p = tmp_path / "plan.json"
    p.write_text(json.dumps({"common": plan.get("common", []), "cells": plan["cells"][:1],
                             "box_final": dict(fin, **{"glide2x.dll": __import__("hashlib").md5(DLL["glide2x.dll"]).hexdigest(),
                                                       "3dfxgl.dll": __import__("hashlib").md5(DLL["3dfxgl.dll"]).hexdigest()})}))
    rc, st = run(tmp_path, Fake(), extra=["--plan", str(p)])
    assert rc == 0, st["stop"]
    p.write_text(json.dumps({"common": plan.get("common", []), "cells": plan["cells"][:1], "box_final": fin}))
    rc, st = run(tmp_path, Fake(), extra=["--plan", str(p)])
    assert rc == 1 and any("not as the plan expects" in s and fin["glide2x.dll"] in s for s in st["stop"])


# --- between the steps -------------------------------------------------------------------------

AFTER = THIS_BOOT + ['[22:40:00][MAIN ] [0] CMD: "LAUNCH C:\\WINDOWS\\COMMAND.COM /E:4096 /C C:\\V2\\RUN.BAT" (51 bytes)']


def test_after_a_quiet_step_it_is_go(tmp_path):
    base = pre_json(tmp_path)
    procs = PROCS + [{"pid": 4294785455, "name": "C:\\WINDOWS\\SYSTEM\\DDHELP.EXE", "parent_pid": 4294791543},
                     {"pid": 88, "name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "parent_pid": AGENT}]
    wins = WINS + [{"hwnd": "7", "title": "Finished - COMMAND", "class": "tty", "pid": 88 - (1 << 32)}]
    q2 = [(n, "2026-12-23 22:41:00" if n == "config.cfg" else m) for n, m in BASEQ2]
    rc, st = run(tmp_path, Fake(procs=procs, wins=wins, log0=lines(AFTER), uptime=UPTIME + 3600, baseq2=q2),
                 what="check", extra=["--base", str(base), "--label", "after_xport2_inert"])
    assert rc == 0, st["stop"]
    assert st["boot"]["verdict"] == "DISPROVEN"          # Glide ran: expected after a Glide step
    assert any("job window 'Finished - COMMAND'" in n for n in st["notes"])
    assert any("new DDHELP.EXE" in n for n in st["notes"])


def test_the_screensaver_is_not_a_person(tmp_path):
    base = pre_json(tmp_path)
    procs = PROCS + [{"pid": 99, "name": "C:\\WINDOWS\\SYSTEM\\SSSTARS.SCR", "parent_pid": 4294843367}]
    wins = WINS + [{"hwnd": "8", "title": "Screen Saver", "class": "WindowsScreenSaverClass", "pid": 99}]
    rc, st = run(tmp_path, Fake(procs=procs, wins=wins, uptime=UPTIME + 60), what="check",
                 extra=["--base", str(base)])
    assert rc == 0, st["stop"]
    assert any(n.startswith("screensaver window") for n in st["notes"])


def _chat_restarted():
    return [dict(p, pid=CHAT + 5) if p["pid"] == CHAT else (dict(p, parent_pid=CHAT + 5) if p["pid"] == CHAT_VM else p)
            for p in PROCS]


@pytest.mark.parametrize("change, words", [
    (dict(wins=WINS + [{"hwnd": "9", "title": "MS-DOS Prompt", "class": "tty", "pid": -5}]),
     "a new window 'MS-DOS Prompt'"),
    (dict(wins=WINS + [{"hwnd": "9", "title": "Windows - Wrong Volume", "class": "#32770", "pid": -5}]),
     "dialog 'Windows - Wrong Volume'"),
    (dict(procs=PROCS + [{"pid": 66, "name": "C:\\WINDOWS\\DEFRAG.EXE", "parent_pid": 4294838727}]),
     "a new process DEFRAG.EXE"),
    (dict(procs=[p for p in PROCS if p["pid"] not in (CHAT, CHAT_VM)], wins=WINS[:1] + WINS[2:]),
     "RETRO_CHAT.EXE was pid [%d] and is not running now" % CHAT),
    (dict(procs=_chat_restarted()), "RETRO_CHAT.EXE was pid [%d] and is [%d] now" % (CHAT, CHAT + 5)),
    (dict(uptime=60), "the box restarted"),
    (dict(log0=lines(THIS_BOOT, ["[23:00:00][MAIN ] console control event 2 (power_pending=0)"])),
     "a new console control event"),
    (dict(procs=PROCS + [{"pid": 55, "name": "C:\\WINDOWS\\SYSTEM\\WINOA386.MOD", "parent_pid": 4294791855}]),
     "WINOA386.MOD pid 55"),
])
def test_check_stops_on_a_person_or_a_box_that_is_not_quiet(tmp_path, change, words):
    base = pre_json(tmp_path)
    kw = dict(dict(uptime=UPTIME + 600), **change)
    rc, st = run(tmp_path, Fake(**kw), what="check", extra=["--base", str(base)])
    assert rc == 1 and any(words in s for s in st["stop"]), st["stop"]


def test_before_the_first_glide_step_the_check_can_require_the_boot_proof(tmp_path):
    base = pre_json(tmp_path)
    f7 = lines(THIS_BOOT, ['[22:20:00][MAIN ] [0] CMD: "LAUNCH C:\\PKTTIME\\RUN.BAT 660d4ebc" (35 bytes)'])
    rc, st = run(tmp_path, Fake(log0=f7, uptime=UPTIME + 300), what="check",
                 extra=["--base", str(base), "--require-boot-proven", "--label", "after_f7"])
    assert rc == 0 and st["boot"]["verdict"] == "PROVEN", st["stop"]
    rc, st = run(tmp_path, Fake(log0=lines(AFTER), uptime=UPTIME + 300), what="check",
                 extra=["--base", str(base), "--require-boot-proven", "--label", "after_x"])
    assert rc == 1 and any(s.startswith("boot DISPROVEN") for s in st["stop"])
    rc, st = run(tmp_path, Fake(log0=lines(AFTER), uptime=UPTIME + 300), what="check",
                 extra=["--base", str(base), "--label", "after_y"])
    assert rc == 0, st["stop"]                    # without it, Glide in this boot is only reported


def test_the_check_judges_the_game_folder_when_given_the_plan(tmp_path):
    base = pre_json(tmp_path)
    plan = json.loads((ROOT / "voodoo-cleanroom" / "voodoo2" / "plans" / "mglx_gate.json").read_text())
    p = tmp_path / "plan.json"
    p.write_text(json.dumps({"common": plan.get("common", []), "cells": plan["cells"][:1],
                             "box_final": plan["box_final"]}))
    top = TOP + [("mglx.dll", "2026-12-24 01:00:00")]
    rc, st = run(tmp_path, Fake(top=top, uptime=UPTIME + 300), what="check",
                 extra=["--base", str(base), "--plan", str(p), "--label", "put_back"])
    assert rc == 1 and any("not as the plan expects" in s and "mglx.dll is in the game folder" in s
                           for s in st["stop"]), st["stop"]


def test_check_needs_its_base():
    with pytest.raises(SystemExit):
        b243.main(["check", "--out", "/nonexistent"])


# --- what it keeps -----------------------------------------------------------------------------

def test_raw_logs_go_to_the_evidence_folder_and_credentials_are_masked(tmp_path):
    log0 = lines(THIS_BOOT, ['[20:00:00][MAIN ] [0] CMD: "EXEC net use Z: \\\\192.168.1.122\\files s3cretpw /user:bob" (55 bytes)'])
    rc, st = run(tmp_path, Fake(log0=log0))
    text = json.dumps(st)
    assert "s3cretpw" not in text and "<masked>" in text
    ev = Path(st["evidence"])
    assert ev.parent == tmp_path / "evidence" and (ev / "agent.log").read_bytes() == log0
    assert not str(ev).startswith(str(tmp_path / "state"))
    assert b243.EVIDENCE.startswith(str(Path.home() / ".retro-fleet"))
