#!/usr/bin/env python3
"""boxbusy.py - is a person (or another job) using this box RIGHT NOW? Ask before an unattended run
touches it.

WHY (2026-12-23, .124). An unattended NV10 step was benchmarking DOOM 3 on .124 when a person at the
box closed the agent's console (the agent logged CTRL_CLOSE_EVENT; agentwd restarted it 70 s later)
and started Quake 2 from its desktop launcher to play. The step's put-back then waited for EVERY game
image it knew and would have sent the person's Quake 2 a WM_CLOSE after five minutes; it was stopped
by hand. The job queued behind it deploys a display driver and safe-reboots the box. Nothing in
either asked whether someone was using the machine: deployhold.py and pgrep see only the host's own
jobs, and box-owner.py reads which commands other AGENTS sent the box (its log). This asks the box.

ONE LOOK = one PROCLIST and one WINLIST on one connection (client.retro_protocol.RetroConnection, port
9898, timeouts of at least 15 s, closed gracefully). The verdict is decide(), a pure function:

  BUSY  when any process is not in BACKGROUND (below) or --extra-background, or when the window that
        has the focus (WINLIST's "foreground") is anything but
          - none: no window has the focus (a focus change, or another desktop has it);
          - the shell: Progman, WorkerW or Shell_TrayWnd, owned by explorer.exe;
          - the agent's own console, MINIMIZED: ConsoleWindowClass owned by retro_agent.exe - the
            agent itself, not a `retro_agent.exe -fav` that a running launcher batch started
            (FLEETRES's FAVAPPLY pass) - and listed in WINLIST's windows at (-32000,-32000), where
            Windows parks a minimized window. The agent minimizes it at every start without taking
            the focus from it (SW_SHOWMINNOACTIVE, agent 1.90.0+: agent/shared/consolemin.h), so it
            can hold the focus after a RESTART while minimized. One that is NOT minimized was opened
            by somebody (or the box has the ConsoleVisible opt-out): busy - on 2026-12-23 the person
            at .124 started with the agent's console, and closed it;
          - the screensaver: WindowsScreenSaverClass owned by a *.scr. It starts after 10 minutes
            with no input, so it is exactly what an idle box shows (ssstars.scr on the fleet).
  IDLE  otherwise.
  NO ANSWER when the box gave nothing that can be judged: no connection, an error status, a timeout,
        an answer that is not JSON; a process list that does not list the agent that sent it (the
        agent answers [] when Toolhelp fails - an empty list is not an idle box); a WINLIST with no
        "foreground" (an agent older than 1.91.0 cannot say what has the focus).

WHICH WAY IT ERRS: UNSURE = BUSY. BACKGROUND is an ALLOW list - putback_after_user.py's set (the
coordinator's idle test of 2026-12-23) plus what idle boxes were measured to run - never a list of
games: a process nobody listed is a person's until shown otherwise. So a new tray program makes a
box read busy; add it with --extra-background after looking at it, never by widening the idle side
on a guess. The other error - calling a box idle with a person at it - is the one that would have
closed a player's game, while a false "busy" only makes a job wait. Every doubt therefore refuses:
1 or 2, never 0.

WHAT A LOOK CANNOT SEE: a window of a BACKGROUND image that does not have the focus (a cmd.exe
prompt, an Explorer folder window, both minimized), or a person at the desktop with nothing open.
--wait takes two looks in a row, so a launcher caught between its batch and its game is seen at the
second. It is a snapshot: it cannot stop a person sitting down a second after it answered.

Windows 9x: its own processes (KERNEL32.DLL, MSGSRV32.EXE, MPREXE.EXE, SYSTRAY.EXE, WINOA386.MOD, ...)
are not in BACKGROUND and its console windows (class tty) belong to WINOA386.MOD, not to the agent, so
a 9x box reads BUSY unless they are passed with --extra-background.

Exit: 0 idle; 1 busy (prints what: the process names, the focused window's class and title); 2 no
answer; 3 bad arguments (never 0: a typo must not read as an idle box). With --wait N --every S: 0 as
soon as two looks in a row, S seconds apart, were idle; 1 when that did not happen within N s.
It prints process and window names only - never the secret.

  python3 scripts/fleet/boxbusy.py 192.168.1.124 [--json] [--extra-background a.exe,b.exe]
  python3 scripts/fleet/boxbusy.py 192.168.1.124 --wait 3600 --every 180
  python3 scripts/fleet/boxbusy.py --selftest       (no network: every decision on canned looks)
"""
import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from client.retro_protocol import RESP_ERROR, RetroConnection, RetroProtocolError  # noqa: E402

SECRET = os.environ.get("RETRO_AGENT_SECRET", "retro-agent-secret")
PORT = 9898
MIN_CONNECT_S = 15.0          # a loaded box answers slowly: it must not read as a dead one
MIN_COMMAND_S = 30.0

MINIMIZED_AT = -32000           # GetWindowRect of a minimized top-level window: (-32000, -32000, ...).
                                # The agent's console, minimized: .124 -32000,-32000,-31840,-31969
                                # (WINLIST 2026-11-12, agent 1.100.1), .240 -32000,-32000,-31840,-31976
                                # (2026-08-31, 1.91.0)

# ---- what an idle box runs (PROCLIST names, lower case, the file name only) --------------------
# Windows XP itself (.124's PROCLIST, 2026-12-22/23), then what an idle Windows 7 adds (.186 and
# .195's PROCLISTs, 2026-11-11 and 2026-09-28)
WINDOWS = {"[system process]", "system", "smss.exe", "csrss.exe", "winlogon.exe", "services.exe",
           "lsass.exe", "svchost.exe", "spoolsv.exe", "explorer.exe", "alg.exe", "ctfmon.exe",
           "wscntfy.exe", "logonui.exe",
           "wininit.exe", "lsm.exe", "dwm.exe", "taskhost.exe", "conhost.exe", "audiodg.exe",
           "searchindexer.exe", "sppsvc.exe", "wmpnetwk.exe"}
# the retro agent and its watchdog
AGENT = {"retro_agent.exe", "agentwd.exe"}
# started for a moment: by the agent (EXEC/EXECW's cmd.exe and what it runs, vcrctl) or by Windows
# (WMI, Windows Update, COM surrogates, MSI, the IMAPI CD service)
HELPERS = {"cmd.exe", "conime.exe", "tasklist.exe", "taskkill.exe", "reg.exe", "ping.exe", "attrib.exe",
           "vcrctl.exe", "wmiprvse.exe", "wuauclt.exe", "dllhost.exe", "rundll32.exe", "msiexec.exe",
           "imapi.exe"}
# tray programs a box starts by itself at logon, with the box they were seen on
TRAYS = {"nvmixertray.exe",       # .124: NVIDIA's audio mixer tray (PROCLIST 2026-12-22, -23)
         "daemon.exe"}            # .124: DAEMON Tools' tray (PROCLIST 2026-11-12)
BACKGROUND = frozenset(WINDOWS | AGENT | HELPERS | TRAYS)
SCREENSAVER_SUFFIX = ".scr"       # the screensaver Windows starts after the idle timeout

SHELL_CLASSES = {"progman", "workerw", "shell_traywnd"}     # the desktop and the taskbar (uiguard.h)
CONSOLE_CLASSES = {"consolewindowclass"}                    # an NT console window
SCREENSAVER_CLASSES = {"windowsscreensaverclass"}           # scrnsave.lib's window class
INTERPRETERS = {"cmd.exe", "command.com"}                   # what runs a launcher batch


def norm(name):
    """PROCLIST's image name as one lower-case file name: NT says "DOOM3.exe", Windows 9x the whole
    path ("C:\\WINDOWS\\EXPLORER.EXE")."""
    return str(name or "").strip().replace("/", "\\").rsplit("\\", 1)[-1].lower()


def pid_of(value):
    """A pid as an unsigned 32-bit number: PROCLIST writes it unsigned and WINLIST signed, and a
    Windows 9x pid is above 2^31 (WINLIST -80253 is PROCLIST 4294887043)."""
    try:
        return int(value) & 0xFFFFFFFF
    except (TypeError, ValueError):
        return None


def hwnd_of(value):
    """A window handle as a number: WINLIST writes it as 8 hex digits ("0020002E"); None if it is not."""
    try:
        return int(str(value or "").strip() or "0", 16)
    except ValueError:
        return None


def listed_rect(winlist, hwnd):
    """The rect WINLIST lists for the window hwnd, or None when its "windows" do not list it (a window
    with no title is never listed, nor one past the agent's 64)."""
    want = hwnd_of(hwnd)
    wins = winlist.get("windows") if isinstance(winlist, dict) else None
    if want is None or not isinstance(wins, list):
        return None
    for w in wins:
        if isinstance(w, dict) and hwnd_of(w.get("hwnd")) == want:
            r = w.get("rect")
            return r if isinstance(r, dict) else None
    return None


def minimized(rect):
    """True only for a rect at (-32000, -32000): where Windows puts a minimized top-level window."""
    try:
        return int(rect["left"]) == MINIMIZED_AT and int(rect["top"]) == MINIMIZED_AT
    except (TypeError, KeyError, ValueError):
        return False


def parse_extra(values):
    """--extra-background a.exe,b.exe (repeatable) -> a set of lower-case names; a name with a path
    in it is refused (ValueError): the set holds file names only, as norm() makes them."""
    out = set()
    for v in values or ():
        for n in str(v).split(","):
            n = n.strip().lower()
            if not n:
                continue
            if any(c in n for c in "\\/:\t") or n in (".", ".."):
                raise ValueError(f"--extra-background takes image names (a.exe), not {n!r}")
            out.add(n)
    return out


def _answer(why, procs=0):
    return {"verdict": "no_answer", "rc": 2, "why": [why], "not_background": [],
            "foreground": None, "processes": procs}


def decide(procs, winlist, extra=()):
    """The verdict on ONE look. procs: PROCLIST's parsed answer (a list, or {"processes": [...]}),
    winlist: WINLIST's parsed answer (a dict); None = that command was not answered. Pure: no I/O.

    Returns {"verdict": "idle"|"busy"|"no_answer", "rc": 0|1|2, "why": [reasons],
    "not_background": [{"name", "pid"}], "foreground": {"kind", "class", "title", "pid", "name"},
    "processes": n}. kind is none|shell|agent_console|screensaver (all idle) or window (busy); a
    window's "note" says why a console of the agent's is not taken for the idle one."""
    if procs is None:
        return _answer("the agent did not answer PROCLIST")
    if winlist is None:
        return _answer("the agent did not answer WINLIST")
    if isinstance(procs, dict):
        procs = procs.get("processes")
    if not isinstance(procs, list) or not all(isinstance(p, dict) for p in procs):
        return _answer("PROCLIST's answer is not a process list")
    table = [{"pid": pid_of(p.get("pid")), "name": norm(p.get("name")),
              "parent": pid_of(p.get("parent_pid"))} for p in procs]
    by_pid = {p["pid"]: p for p in table if p["pid"] is not None}
    if not any(p["name"] == "retro_agent.exe" for p in table):
        return _answer(f"PROCLIST does not list the agent that sent it ({len(table)} processes): an "
                       f"incomplete list cannot show an idle box", len(table))
    fg = winlist.get("foreground") if isinstance(winlist, dict) else None
    if not isinstance(fg, dict):
        return _answer("WINLIST says nothing about the focused window (no \"foreground\": an agent older "
                       "than 1.91.0) - what has the focus cannot be read", len(table))
    allowed = BACKGROUND | {n.lower() for n in extra}

    def background(name):
        return name in allowed or name.endswith(SCREENSAVER_SUFFIX)

    others = sorted(({"name": p["name"] or "(no name)", "pid": p["pid"]} for p in table
                     if not background(p["name"])), key=lambda p: (p["name"], p["pid"] or 0))
    # the agent itself: a retro_agent.exe that no running batch started (a launcher's FAVAPPLY pass
    # runs `retro_agent.exe -fav` inside the launcher's console, and that console is the launcher's)
    agents = {p["pid"] for p in table if p["name"] == "retro_agent.exe"
              and (by_pid.get(p["parent"]) or {}).get("name") not in INTERPRETERS}
    hwnd = str(fg.get("hwnd") or "").strip()
    cls = str(fg.get("class") or "")
    title = str(fg.get("title") or "")
    try:
        none = int(hwnd or "0", 16) == 0 and not cls and not title    # the agent's answer for no window
    except ValueError:
        none = False
    fpid = pid_of(fg.get("pid"))
    owner = (by_pid.get(fpid) or {}).get("name") if fpid is not None else None
    low = cls.lower()
    note = None
    if none:
        kind = "none"
    elif low in SHELL_CLASSES and owner == "explorer.exe":
        kind = "shell"
    elif low in CONSOLE_CLASSES and fpid in agents:
        # idle only while minimized, as the agent leaves it at every start: a restored one was opened
        # by somebody - who may be reading it, or about to close it (2026-12-23)
        rect = listed_rect(winlist, hwnd)
        if minimized(rect):
            kind = "agent_console"
        else:
            kind = "window"
            note = (f"the agent's own console, NOT minimized (at {rect.get('left')},{rect.get('top')}): somebody "
                    f"opened it" if rect else
                    "the agent's own console, not in WINLIST's window list: not known to be minimized")
    elif low in SCREENSAVER_CLASSES and (owner or "").endswith(SCREENSAVER_SUFFIX):
        kind = "screensaver"
    else:
        kind = "window"
    fore = {"kind": kind, "class": cls, "title": title[:80], "pid": fpid, "name": owner}
    if note:
        fore["note"] = note
    why = []
    if others:
        why.append("not background: " + ", ".join(f"{p['name']} (pid {p['pid']})" for p in others))
    if kind == "window":
        why.append("the focus is on " + describe_window(fore))
    busy = bool(why)
    return {"verdict": "busy" if busy else "idle", "rc": 1 if busy else 0, "why": why,
            "not_background": others, "foreground": fore, "processes": len(table)}


def describe_window(f):
    """The focused window for a log line: its title, class and owner."""
    if f is None or f["kind"] == "none":
        return "no window"
    if f["name"]:
        owner = f"{f['name']} pid {f['pid']}"
    elif f["pid"] is not None:
        owner = f"pid {f['pid']}, not in PROCLIST"
    else:
        owner = "no pid"
    return (f"window \"{f['title']}\" (class {f['class'] or '(none)'}, {owner})"
            + (f" - {f['note']}" if f.get("note") else ""))


def judge(proc_text, win_text, extra=()):
    """decide() on the two answers as text (None = not answered); an answer that is not JSON is
    no answer at all."""
    def parse(text, what):
        if text is None:
            return None, None
        try:
            return json.loads(text), None
        except ValueError:
            return None, f"{what}'s answer is not JSON ({len(text)} bytes)"
    procs, bad = parse(proc_text, "PROCLIST")
    if bad:
        return _answer(bad)
    win, bad = parse(win_text, "WINLIST")
    if bad:
        return _answer(bad)
    return decide(procs, win, extra)


def summary(v):
    """One line for a log."""
    if v["verdict"] == "no_answer":
        return "NO ANSWER - " + "; ".join(v["why"])
    if v["verdict"] == "busy":
        return "BUSY - " + "; ".join(v["why"])
    f = v.get("foreground") or {}
    kind = f.get("kind")
    if kind == "shell":
        where = f"the focus is on the desktop ({f.get('class')})"
    elif kind == "agent_console":
        where = "the focus is on the agent's own console, minimized"
    elif kind == "screensaver":
        where = f"the screensaver runs ({f.get('name')})"
    elif kind == "none":
        where = "no window has the focus"
    else:
        where = f"the focus: {kind}"
    return f"IDLE - {v.get('processes')} processes, every one background; {where}"


# ---- the look: one connection, PROCLIST then WINLIST ---------------------------------------------
async def _connect(host, port, secret, timeout, conn_factory, sleep):
    """Connect and authenticate, or raise. A refused connect is usually a full listen backlog, not a
    dead agent (box-owner.py, 2026-08-30): it is tried again after a pause; an authentication
    error is final."""
    last = None
    for i, t in enumerate((timeout, timeout, timeout * 2)):
        c = conn_factory(host, port)
        try:
            await c.connect(secret, timeout=t)
            return c
        except RetroProtocolError:
            await _close(c)
            raise
        except Exception as e:                      # noqa: BLE001 - refused, timed out, reset
            last = e
            await _close(c)
            if i < 2:
                await sleep(1.5 * (i + 1))
    raise last


async def _close(c):
    try:
        await c.close()
    except Exception:                               # noqa: BLE001
        pass


async def look(host, port=PORT, secret=SECRET, timeout=MIN_CONNECT_S, extra=(),
               conn_factory=RetroConnection, sleep=asyncio.sleep):
    """One look at the box: the decide() verdict, or NO ANSWER with why (no secret in it)."""
    t_conn = max(MIN_CONNECT_S, float(timeout))
    t_cmd = max(MIN_COMMAND_S, float(timeout))
    try:
        c = await _connect(host, port, secret, t_conn, conn_factory, sleep)
    except Exception as e:                          # noqa: BLE001
        return _answer(f"no connection to {host}:{port} ({type(e).__name__}{': ' + str(e)[:100] if str(e) else ''})")
    texts = {}
    try:
        for cmd in ("PROCLIST", "WINLIST"):
            try:
                st, data = await c.send_command(cmd, timeout=t_cmd)
            except Exception as e:                  # noqa: BLE001
                return _answer(f"{cmd} got no answer ({type(e).__name__})")
            text = (data or b"").decode("ascii", "replace")
            if st == RESP_ERROR:
                return _answer(f"{cmd} answered an error: {text.strip()[:100]}")
            texts[cmd] = text
    finally:
        await _close(c)
    return judge(texts["PROCLIST"], texts["WINLIST"], extra)


async def wait_idle(look_once, wait_s, every_s, need=2, clock=time.monotonic, sleep=asyncio.sleep,
                    say=print):
    """Look every every_s seconds until `need` looks IN A ROW are idle (-> 0) or wait_s has passed
    without that (-> 1). Any look that is not idle - busy or no answer - starts the count again.
    Returns (rc, the last look, looks taken)."""
    t0 = clock()
    run = n = 0
    last = said = None
    while True:
        last = await look_once()
        n += 1
        run = run + 1 if last["verdict"] == "idle" else 0
        line = summary(last)
        if last["verdict"] == "idle":
            say(f"look {n}: idle ({run} of {need} in a row)")
        elif line != said:
            say(f"look {n}: {line}")
        said = line if last["verdict"] != "idle" else None
        if run >= need:
            return 0, last, n
        if clock() - t0 + every_s > wait_s:
            say(f"!!! not idle {need} looks in a row within {wait_s:.0f} s ({n} look(s), every {every_s:.0f} s)")
            return 1, last, n
        await sleep(every_s)


# ---- the selftest: every decision on canned looks, no network -----------------------------------
def _p(pid, name, parent=0):
    return {"pid": pid, "name": name, "threads": 1, "parent_pid": parent}


# .124 idle, 2026-12-22 (perf_1222/icd0105_rtcs/snap_S1/proclist.json)
IDLE_124 = [_p(0, "[System Process]"), _p(4, "System"), _p(584, "smss.exe", 4), _p(648, "csrss.exe", 584),
            _p(680, "winlogon.exe", 584), _p(724, "services.exe", 680), _p(740, "lsass.exe", 680),
            _p(924, "svchost.exe", 724), _p(1008, "svchost.exe", 724), _p(1116, "svchost.exe", 724),
            _p(1572, "spoolsv.exe", 724), _p(1172, "explorer.exe", 1096), _p(1612, "retro_agent.exe", 1172),
            _p(1640, "NvMixerTray.exe", 1172), _p(1652, "agentwd.exe", 1172), _p(1688, "wscntfy.exe", 1116),
            _p(1740, "alg.exe", 724), _p(744, "wmiprvse.exe", 924)]


def _win(cls, title, pid, hwnd="0001007A"):
    return {"windows": [], "foreground": {"hwnd": hwnd, "pid": pid, "class": cls, "title": title}}


DESKTOP = _win("Progman", "Program Manager", 1172)


def _console(pid, title, rect=(-32000, -32000, -31840, -31969), hwnd="0020002E", listed=True):
    """The focus on a console window that WINLIST lists (rect None: not listed); minimized by default,
    as the agent leaves its own at every start (.124's WINLIST, 2026-11-12)"""
    w = _win("ConsoleWindowClass", title, pid, hwnd)
    if listed and rect is not None:
        w["windows"] = [{"hwnd": hwnd, "title": title, "class": "ConsoleWindowClass", "visible": True, "pid": pid,
                         "rect": dict(zip(("left", "top", "right", "bottom"), rect))}]
    return w


def selftest():
    fails = []
    n = [0]

    def check(name, got_rc, want_rc, cond=True, detail=""):
        n[0] += 1
        ok = got_rc == want_rc and cond
        print(f"  {'ok  ' if ok else 'FAIL'} {name}: rc {got_rc}{' ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    def d(procs, win, extra=()):
        return decide(procs, win, extra)

    v = d(IDLE_124, DESKTOP)
    check(".124 idle, the desktop has the focus", v["rc"], 0, v["foreground"]["kind"] == "shell")
    v = d(IDLE_124 + [_p(2104, "quake2.exe", 1172)], DESKTOP)
    check("a game runs (12-23: Quake 2 from its launcher)", v["rc"], 1,
          v["not_background"] == [{"name": "quake2.exe", "pid": 2104}], summary(v)[:90])
    v = d(IDLE_124 + [_p(2316, "taskmgr.exe", 1172)],
          _win("#32770", "Windows Task Manager", 2316, "0006014A"))
    check("Task Manager in the focus (a person; recorded on an XP box 2026-12-16)", v["rc"], 1,
          v["foreground"]["kind"] == "window" and len(v["why"]) == 2)
    v = d(IDLE_124, _win("CabinetWClass", "C:\\Games\\CallOfDuty", 1172))
    check("an Explorer folder window in the focus (explorer.exe is background, the window is not)",
          v["rc"], 1, v["not_background"] == [])
    v = d(IDLE_124 + [_p(1900, "notepad.exe", 1172)], DESKTOP)
    check("a process nobody listed reads busy", v["rc"], 1)
    v = d(IDLE_124, _console(1612, "Retro Remote Agent Version 1.106.2"))
    check("the agent's own console in the focus, minimized (after a RESTART)", v["rc"], 0,
          v["foreground"]["kind"] == "agent_console")
    v = d(IDLE_124, _console(1612, "Retro Remote Agent Version 1.106.2", rect=(123, 70, 791, 401)))
    check("the agent's own console in the focus, RESTORED (somebody opened it) reads busy", v["rc"], 1,
          "NOT minimized" in summary(v), summary(v)[:90])
    v = d(IDLE_124, _console(1612, "Retro Remote Agent Version 1.106.2", rect=None))
    check("the agent's console in the focus but not in WINLIST's list: its state unknown, busy", v["rc"], 1)
    v = d(IDLE_124 + [_p(2200, "cmd.exe", 1172)], _console(2200, "C:\\WINDOWS\\system32\\cmd.exe"))
    check("a console a person (or a desktop launcher) opened, in the focus (even minimized)", v["rc"], 1)
    v = d(IDLE_124 + [_p(2200, "cmd.exe", 1172), _p(2210, "retro_agent.exe", 2200)],
          _console(2210, "Play Quake II"))
    check("a launcher's `retro_agent.exe -fav` console is not the agent's", v["rc"], 1)
    v = d(IDLE_124 + [_p(2400, "ssstars.scr", 1172)], _win("WindowsScreenSaverClass", "", 2400))
    check("the screensaver (10 min with no input) reads idle", v["rc"], 0, v["foreground"]["kind"] == "screensaver")
    v = d(IDLE_124, _win("WindowsScreenSaverClass", "", 1900))
    check("a 'screensaver' window no .scr owns reads busy", v["rc"], 1)
    v = d(IDLE_124, _win("", "", 0, "00000000"))
    check("no window has the focus", v["rc"], 0, v["foreground"]["kind"] == "none")
    v = d(IDLE_124, _win("Progman", "Program Manager", 3333))
    check("a 'Program Manager' window explorer.exe does not own reads busy", v["rc"], 1)
    v = d(IDLE_124 + [_p(2500, "retro_chat.exe", 1172)], DESKTOP, extra={"retro_chat.exe"})
    check("--extra-background takes a box's own harmless process", v["rc"], 0)
    v = d([], DESKTOP)
    check("an empty PROCLIST (Toolhelp failed) is no answer, not idle", v["rc"], 2)
    v = d(IDLE_124, {"windows": []})
    check("a WINLIST with no foreground (agent < 1.91.0) is no answer", v["rc"], 2)
    v = d(None, DESKTOP)
    check("PROCLIST not answered", v["rc"], 2)
    v = judge("[{not json", json.dumps(DESKTOP))
    check("an answer that is not JSON", v["rc"], 2)
    v = d([_p(4294787963, "C:\\RETRO_AGENT\\RETRO_AGENT.EXE", 4294780459),
           _p(4294843367, "C:\\WINDOWS\\EXPLORER.EXE", 1)], _win("Progman", "Program Manager", -123929))
    check("Win9x: full paths and signed WINLIST pids are read (-123929 = 4294843367)", v["rc"], 0)

    async def fake_sleep(s):
        t[0] += s
    for name, seq, want, want_looks in (
            ("--wait: two idle looks in a row", ["idle", "idle"], 0, 2),
            ("--wait: busy, then two idle looks", ["busy", "idle", "idle"], 0, 3),
            ("--wait: an interruption starts the count again", ["idle", "busy", "idle", "no_answer", "idle", "idle"], 0, 6),
            ("--wait: never two in a row - exit 1 at the deadline", ["idle", "busy"], 1, 7)):
        t = [0.0]
        looks = iter(seq + [seq[-1]] * 100)

        async def one():
            k = next(looks)
            return {"verdict": k, "rc": {"idle": 0, "busy": 1, "no_answer": 2}[k], "why": [k],
                    "not_background": [], "foreground": {"kind": "shell", "class": "Progman", "title": "",
                                                         "pid": 1, "name": "explorer.exe"}, "processes": 9}
        rc, last, nl = asyncio.run(wait_idle(one, 600, 100, clock=lambda: t[0], sleep=fake_sleep,
                                             say=lambda s: None))
        check(name, rc, want, nl == want_looks, f"{nl} looks, {t[0]:.0f} s simulated")
    print(f"SELFTEST {'ok' if not fails else 'FAILED: ' + '; '.join(fails)} ({n[0]} checks)")
    return 1 if fails else 0


class _Parser(argparse.ArgumentParser):
    def error(self, message):                       # never 2 (= no answer) for a typo
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        sys.exit(3)


def main(argv=None):
    ap = _Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("host", nargs="?", help="the box, e.g. 192.168.1.124")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--timeout", type=float, default=MIN_CONNECT_S,
                    help=f"connect timeout (at least {MIN_CONNECT_S:.0f} s; commands at least {MIN_COMMAND_S:.0f} s)")
    ap.add_argument("--extra-background", action="append", default=[], metavar="A.EXE,B.EXE",
                    help="this box's own harmless processes, as PROCLIST names them (repeatable)")
    ap.add_argument("--wait", type=float, default=0.0, metavar="N",
                    help="wait up to N s for two idle looks in a row (exit 1 if they never come)")
    ap.add_argument("--every", type=float, default=60.0, metavar="S", help="seconds between looks with --wait")
    ap.add_argument("--json", action="store_true", help="one JSON object on stdout (progress on stderr)")
    ap.add_argument("--selftest", action="store_true", help="every decision on canned looks; no network")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.host:
        ap.error("the box to ask is missing (e.g. 192.168.1.124)")
    try:
        extra = parse_extra(a.extra_background)
    except ValueError as e:
        ap.error(str(e))
    if a.wait < 0 or (a.wait and a.every < 5):
        ap.error("--wait must be >= 0 and --every >= 5 s")
    if a.wait and a.wait < a.every:
        ap.error(f"--wait {a.wait:.0f} leaves room for one look only: two looks in a row need --wait >= --every")
    out = sys.stderr if a.json else sys.stdout

    def one():
        return look(a.host, a.port, SECRET, a.timeout, extra)
    if a.wait:
        rc, v, n = asyncio.run(wait_idle(one, a.wait, a.every,
                                         say=lambda s: print(f"{time.strftime('%H:%M:%S')} {a.host}: {s}",
                                                             file=out, flush=True)))
    else:
        v = asyncio.run(one())
        rc, n = v["rc"], 1
    if a.json:
        if a.wait:
            rec = {"host": a.host, "rc": rc, "verdict": "idle" if rc == 0 else "not_idle", "looks": n,
                   "wait_s": a.wait, "every_s": a.every, "last": v}
        else:
            rec = {"host": a.host, "looks": 1, **v}
        print(json.dumps(rec, indent=1))
    else:
        print(f"{a.host}: {summary(v)}" if not a.wait else
              f"{a.host}: {'IDLE (two looks in a row)' if rc == 0 else 'NOT IDLE'} - last look: {summary(v)}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
