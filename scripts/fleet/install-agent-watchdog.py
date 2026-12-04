#!/usr/bin/env python3
"""
install-agent-watchdog.py - make a fleet box restart its own retro agent.

THE GAP THIS CLOSES
-------------------
CLAUDE.md states it plainly: nothing supervises the agent. The
`HKLM\\...\\Run\\RetroAgent` value fires only at logon, so any crash takes the
machine off the network until somebody walks to it. That has cost this project
real time repeatedly - a Win9x box twice in one day reading a log, and the
Voodoo 5 6000 host three times in one afternoon, because the AmigaMerlin driver
wedges under repeated Glide context creation and takes the agent's process down
with it.

The wedge itself needs a reboot to clear. But a reboot can be issued REMOTELY
as soon as the agent is answering - so restoring the agent automatically is
what turns "walk to the machine" into "wait three minutes", and it is the
difference between a benchmark sweep that can run unattended and one that
cannot.

WHY A Run-KEY LOOP AND NOT A SCHEDULED TASK
-------------------------------------------
- A scheduled task on XP needs `/ru <user> /rp <password>` to run as the
  console account. That puts the password in argv, in the task store, and in
  every transcript of the command. The account password here is a documented
  fleet convention rather than a secret, but writing it into argv when nothing
  requires it is still gratuitous.
- The agent must run IN THE CONSOLE SESSION: it launches fullscreen games and
  drives UI automation. A loop started from the Run key is already there, with
  the right desktop and the right token, and needs no credentials at all.
- `schtasks /ru SYSTEM` avoids the password but lands the agent in a SYSTEM
  context, which is the wrong place for something that has to open a Glide
  fullscreen window.

The loop costs one `tasklist` every 30 seconds, which is free on these boxes
next to the games they exist to run.

    python3 install-agent-watchdog.py <ip> [--remove] [--check] [--simulate]
"""

import argparse
import asyncio
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from client.retro_protocol import RESP_ERROR, RetroConnection, RetroProtocolError  # noqa: E402

SECRET = "retro-agent-secret"
WD_PATH = r"C:\RETRO_AGENT\agentwd.cmd"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VAL = "RetroAgentWD"
# MINIMIZED. A bare .cmd in the Run key opens a normal console window at every
# logon - measured on .124 (2026-09-29): after a reboot the loop's window sat
# un-minimised on the desktop, over the icons, inviting the click that closes
# it (and with it the supervision). `start /min` gives the loop its own
# minimized console; no quotes needed, the path has no spaces.
RUN_DATA = r"cmd /c start /min " + WD_PATH

# `start ""` so the loop does not block on the agent, and a ping-based sleep
# because XP's shell has no `timeout` command.
#
# The check is deliberately cheap and infrequent. The first version ran an
# unfiltered `tasklist` every 30 s, and on the single-core Athlon XP that was
# measurable: Quake III's CPU-bound 640x480 cell read 97.4 fps with the loop
# running and 116-117 fps with it paused (2026-09-16). A filtered `tasklist`
# enumerates far less, and 90 s between checks keeps recovery around two
# minutes while cutting the duty cycle by three quarters.
#
# IT ACTS ONLY ON POSITIVE EVIDENCE, SEEN TWICE (2026-12-04, .124). The first
# loop read "tasklist printed no retro_agent.exe line" as "the agent is gone"
# and answered with `taskkill /f` + start. That day it killed two agents it
# should have left alone:
#   - 11:02, at boot: the Run key started the agent at 11:02:31; the loop's
#     first look, at 11:02:32, found it not listening YET (it listens ~16 s
#     after it starts) and killed it. The copy it started listened at 11:02:50.
#     (The 06:55 entry is probably the same at that morning's boot; that agent
#     log has rotated away.)
#   - 11:44, during a Halo timedemo on the 255 MB box: the loop logged "gone"
#     at 11:44:07, and the copy it started at 11:44:11 found the old one's
#     single-instance mutex still held - the process tasklist had just missed
#     still existed. The forced kill took it, the copy exited on the mutex, and
#     the box had no agent for almost two minutes; the stability campaign
#     stopped with Halo still running. Whether that agent was still serving
#     is not in its log: lines batch for up to 15 s and a kill loses them, and
#     its last flushed line was 14 s before the verdict.
# So:
#   - it sleeps BEFORE its first look;
#   - a look is ok, gone (tasklist PRINTED its "No tasks" line), notlistening
#     (a real netstat listing with no :9898 LISTENING line) or unknown (a tool
#     gave no usable answer - logged, never acted on);
#   - a bad look is taken again 20 s later. Only notlistening on BOTH looks
#     kills, and after a kill it waits until the process has really gone
#     (TerminateProcess returns before it has);
#   - gone on the second look only starts one: there is nothing to kill, and
#     if tasklist was wrong, the new agent exits on the old one's mutex;
#   - every verdict but ok is logged with what the tools printed.
# Every tool writes to a file deleted first (a redirect that fails cannot leave
# a stale answer), every find reads that file through `<`, and every test is an
# exact %ERRORLEVEL%: 0 found, 1 not found, anything else is unknown. A crashed
# tool exits NEGATIVE, which `if errorlevel 1` reads as success - `find` was
# seen crashing on this box (0xC0000005, under the agent's EXEC, 2026-12-04).
# No parentheses: no blocks, so no value can close one (CLAUDE.md). The file is
# .cmd, where `set` resets ERRORLEVEL, so no errorlevel test follows a set.
# `--simulate` runs this exact text on the box with the kill and the start
# replaced by log markers - run it after ANY edit here.
WATCHDOG = "\r\n".join([
    "@echo off",
    "rem retro agent watchdog - restarts the agent when it stops SERVING, not",
    "rem merely when its process disappears.",
    "rem Installed by scripts/fleet/install-agent-watchdog.py. Read that file",
    "rem for why this is a Run-key loop rather than a scheduled task, why the",
    "rem check is 90 s apart, why it sleeps first, and why it acts only on",
    "rem POSITIVE evidence seen twice - a failed tasklist once killed a",
    "rem healthy agent here.",
    "set WD_LOG=C:\\RETRO_AGENT\\agentwd.log",
    "set WD_DIR=C:\\RETRO_AGENT",
    ":loop",
    "ping -n 91 127.0.0.1 >nul",
    "call :look 1",
    'if "%WD_STATE%"=="ok" goto loop',
    "set WD_FIRST=%WD_STATE%",
    "ping -n 21 127.0.0.1 >nul",
    "call :look 2",
    'if "%WD_STATE%"=="ok" goto falsealarm',
    'if "%WD_STATE%"=="unknown" goto unknown',
    'if "%WD_STATE%"=="gone" goto gone',
    'if not "%WD_FIRST%"=="notlistening" goto unsettled',
    "rem The agent can survive with its MAIN ACCEPT LOOP dead: measured three",
    "rem times on .124 - 9898 refused while 9897 was still bound and the",
    "rem process was still in tasklist. Listed but not listening on two looks",
    "rem 20 s apart is the only verdict that kills.",
    "echo %DATE% %TIME% listed but not listening on two looks 20 s apart - killing it >> %WD_LOG%",
    "type %WD_DIR%\\agentwd_ns2.txt >> %WD_LOG%",
    "taskkill /f /im retro_agent.exe >nul 2>&1",
    "set WD_N=0",
    ":waitgone",
    "ping -n 3 127.0.0.1 >nul",
    "del %WD_DIR%\\agentwd_tl2.txt >nul 2>&1",
    'tasklist /fi "imagename eq retro_agent.exe" /nh > %WD_DIR%\\agentwd_tl2.txt 2>&1',
    'find /i "retro_agent.exe" < %WD_DIR%\\agentwd_tl2.txt >nul',
    "if %ERRORLEVEL%==1 goto start",
    "set /a WD_N+=1",
    "if %WD_N% lss 30 goto waitgone",
    "echo %DATE% %TIME% the killed agent is still listed after 60 s - starting one anyway >> %WD_LOG%",
    "goto start",
    ":gone",
    "echo %DATE% %TIME% first look: %WD_FIRST%, second look: gone - starting it >> %WD_LOG%",
    "type %WD_DIR%\\agentwd_tl2.txt >> %WD_LOG%",
    ":start",
    'start "" C:\\RETRO_AGENT\\retro_agent.exe',
    "goto loop",
    ":falsealarm",
    "echo %DATE% %TIME% first look: %WD_FIRST%, second look 20 s later: serving - left alone >> %WD_LOG%",
    "type %WD_DIR%\\agentwd_tl1.txt >> %WD_LOG%",
    "type %WD_DIR%\\agentwd_ns1.txt >> %WD_LOG%",
    "goto loop",
    ":unknown",
    "echo %DATE% %TIME% first look: %WD_FIRST%, second look: no usable answer - left alone >> %WD_LOG%",
    "type %WD_DIR%\\agentwd_tl2.txt >> %WD_LOG%",
    "type %WD_DIR%\\agentwd_ns2.txt >> %WD_LOG%",
    "goto loop",
    ":unsettled",
    "echo %DATE% %TIME% first look: %WD_FIRST%, second look: %WD_STATE% - not the same verdict twice, left alone >> %WD_LOG%",
    "goto loop",
    "rem :look N - sets WD_STATE to ok, gone, notlistening, or unknown when a",
    "rem tool gave no usable answer. What the tools printed is kept in",
    "rem agentwd_tlN.txt / agentwd_nsN.txt for the log.",
    ":look",
    "set WD_STATE=unknown",
    "del %WD_DIR%\\agentwd_tl%1.txt >nul 2>&1",
    "del %WD_DIR%\\agentwd_ns%1.txt >nul 2>&1",
    'tasklist /fi "imagename eq retro_agent.exe" /nh > %WD_DIR%\\agentwd_tl%1.txt 2>&1',
    'find /i "retro_agent.exe" < %WD_DIR%\\agentwd_tl%1.txt >nul',
    "if %ERRORLEVEL%==0 goto looklisten",
    "if not %ERRORLEVEL%==1 goto :eof",
    'find /i "No tasks" < %WD_DIR%\\agentwd_tl%1.txt >nul',
    "if not %ERRORLEVEL%==0 goto :eof",
    "set WD_STATE=gone",
    "goto :eof",
    ":looklisten",
    "netstat -an > %WD_DIR%\\agentwd_ns%1.txt 2>&1",
    'find /i "LISTENING" < %WD_DIR%\\agentwd_ns%1.txt >nul',
    "if not %ERRORLEVEL%==0 goto :eof",
    'findstr /r /c:":9898 .*LISTENING" < %WD_DIR%\\agentwd_ns%1.txt >nul',
    "if %ERRORLEVEL%==0 goto lookok",
    "if not %ERRORLEVEL%==1 goto :eof",
    "set WD_STATE=notlistening",
    "goto :eof",
    ":lookok",
    "set WD_STATE=ok",
    "goto :eof",
    "",
])


# --------------------------------------------------------------------------- #
# --simulate: the loop's decisions, exercised ON THE BOX in a real console
#
# A batch file's behaviour is a property of the cmd.exe that runs it, so no
# host-side test can say this loop decides correctly. The simulation takes
# WATCHDOG itself, swaps the kill and the start for log markers, shortens the
# sleeps, points each look at a real or a missing image / port / tool, and runs
# every case in one minimized console (where the real loop runs - NOT under
# EXEC, which gives a child no usable stdin). Nothing in it can touch the agent.
# --------------------------------------------------------------------------- #

SIM_DIR = r"C:\RETRO_AGENT"
GOOD, NOIMG, BADPORT = ("retro_agent.exe", "9898"), ("wdsim_noimage.exe", "9898"), \
    ("retro_agent.exe", "9896")
# name, look 1 (image, port), look 2, tasklist, netstat,
# markers that must appear in order, markers that must not appear
SIM_CASES = [
    ("healthy", GOOD, GOOD, "tasklist", "netstat", ["SIMEND"],
     ["SIM-KILL", "SIM-START", "first look"]),
    ("gone", NOIMG, NOIMG, "tasklist", "netstat",
     ["first look: gone, second look: gone - starting it", "No tasks", "SIM-START", "SIMEND"],
     ["SIM-KILL"]),
    ("notlistening", BADPORT, BADPORT, "tasklist", "netstat",
     ["listed but not listening on two looks", "LISTENING", "SIM-KILL",
      "still listed after", "SIM-START", "SIMEND"], []),
    ("tasklist_fails", GOOD, GOOD, "wdsim_notool", "netstat",
     ["first look: unknown, second look: no usable answer - left alone", "SIMEND"],
     ["SIM-KILL", "SIM-START"]),
    ("netstat_fails", GOOD, GOOD, "tasklist", "wdsim_notool",
     ["first look: unknown, second look: no usable answer - left alone", "SIMEND"],
     ["SIM-KILL", "SIM-START"]),
    ("false_alarm_gone", NOIMG, GOOD, "tasklist", "netstat",
     ["first look: gone, second look 20 s later: serving - left alone", "No tasks", "SIMEND"],
     ["SIM-KILL", "SIM-START"]),
    ("false_alarm_listen", BADPORT, GOOD, "tasklist", "netstat",
     ["first look: notlistening, second look 20 s later: serving - left alone", "SIMEND"],
     ["SIM-KILL", "SIM-START"]),
    ("gone_then_notlistening", NOIMG, BADPORT, "tasklist", "netstat",
     ["first look: gone, second look: notlistening - not the same verdict twice", "SIMEND"],
     ["SIM-KILL", "SIM-START"]),
    ("notlistening_then_gone", BADPORT, NOIMG, "tasklist", "netstat",
     ["first look: notlistening, second look: gone - starting it", "SIM-START", "SIMEND"],
     ["SIM-KILL"]),
]

# (text in WATCHDOG, its simulation) - each MUST occur in WATCHDOG, or the
# simulation would silently stop exercising (or stop disarming) that line.
SIM_SUBS = [
    ("taskkill /f /im retro_agent.exe >nul 2>&1", "echo SIM-KILL >> %WD_LOG%"),
    ('start "" C:\\RETRO_AGENT\\retro_agent.exe', "echo SIM-START >> %WD_LOG%"),
    ("set WD_LOG=C:\\RETRO_AGENT\\agentwd.log",
     "set WD_LOG=C:\\RETRO_AGENT\\wdsim_%1.log\r\nset WD_IT=0"),
    ("ping -n 91 127.0.0.1 >nul",
     "set /a WD_IT+=1\r\nif %WD_IT% gtr 1 goto simend\r\nping -n 2 127.0.0.1 >nul"),
    ("ping -n 21 127.0.0.1 >nul", "ping -n 2 127.0.0.1 >nul"),
    ("ping -n 3 127.0.0.1 >nul", "ping -n 2 127.0.0.1 >nul"),
    ("if %WD_N% lss 30 goto waitgone", "if %WD_N% lss 3 goto waitgone"),
    ("call :look 1", "set WD_IMG=%WD_IMG1%\r\nset WD_PORT=%WD_PORT1%\r\ncall :look 1"),
    ("call :look 2", "set WD_IMG=%WD_IMG2%\r\nset WD_PORT=%WD_PORT2%\r\ncall :look 2"),
    ('"retro_agent.exe"', '"%WD_IMG%"'),
    ('"imagename eq retro_agent.exe"', '"imagename eq %WD_IMG%"'),
    (":9898 ", ":%WD_PORT% "),
    ("tasklist /fi", "%WD_TL% /fi"),
    ("netstat -an", "%WD_NS% -an"),
    ("agentwd_", "wdsim_"),
]


def simulation_script():
    """WATCHDOG with every effect disarmed and every input made a variable."""
    sim = WATCHDOG
    for old, new in SIM_SUBS:
        if old not in sim:
            raise ValueError(f"simulation substitution no longer matches WATCHDOG: {old!r}")
        sim = sim.replace(old, new)
    sim += "\r\n".join([":simend", "echo SIMEND >> %WD_LOG%", "goto :eof", ""])
    for armed in ("taskkill", 'start ""', "agentwd", "retro_agent.exe\"", "ping -n 91"):
        if armed in sim:
            raise ValueError(f"simulation still contains {armed!r}")
    return sim


def simulation_driver():
    lines = ["@echo off", f"del {SIM_DIR}\\wdsim_*.log >nul 2>&1",
             f"del {SIM_DIR}\\wdsim_done.txt >nul 2>&1"]
    for name, (i1, p1), (i2, p2), tl, ns, _, _ in SIM_CASES:
        lines += [f"set WD_IMG1={i1}", f"set WD_PORT1={p1}", f"set WD_IMG2={i2}",
                  f"set WD_PORT2={p2}", f"set WD_TL={tl}", f"set WD_NS={ns}",
                  f"call {SIM_DIR}\\wdsim.cmd {name}"]
    lines += [f"echo done > {SIM_DIR}\\wdsim_done.txt", "exit", ""]
    return "\r\n".join(lines)


def judge_simulation(name, log_text, want, never):
    """'' when the case's log shows exactly the expected path, else why not."""
    pos = 0
    for w in want:
        i = log_text.find(w, pos)
        if i < 0:
            return f"missing {w!r} (in order)"
        pos = i + len(w)
    bad = [n for n in never if n in log_text]
    return f"unexpected {bad}" if bad else ""


async def cmd(ip, c, timeout=90):
    con = RetroConnection(ip, 9898)
    await con.connect(SECRET, timeout=20.0)
    try:
        st, d = await con.send_command(c, timeout=timeout)
        return st, d.decode("ascii", errors="replace")
    finally:
        await con.close()


async def upload(ip, remote, text):
    con = RetroConnection(ip, 9898)
    await con.connect(SECRET, timeout=20.0)
    try:
        st, d = await con.send_command(
            f"UPLOAD {remote}", binary_payload=text.encode("ascii"), timeout=90)
        if st != 0:
            raise RetroProtocolError(d.decode("ascii", errors="replace"))
    finally:
        await con.close()


async def check(ip):
    st, run = await cmd(ip, f"REGREAD HKLM {RUN_KEY}")
    installed = RUN_VAL in run
    st, ps = await cmd(ip, 'EXEC cmd /c tasklist | find /i "cmd.exe"')
    st, ex = await cmd(ip, f'EXEC cmd /c if exist {WD_PATH} (echo yes) else (echo no)')
    st, lg = await cmd(ip, r'EXEC cmd /c if exist C:\RETRO_AGENT\agentwd.log '
                           r'(type C:\RETRO_AGENT\agentwd.log) else (echo "(no restarts logged)")')
    print(f"  Run value {RUN_VAL}: {'present' if installed else 'ABSENT'}")
    print(f"  {WD_PATH}: {ex.strip()}")
    print(f"  watchdog log:\n    " + "\n    ".join(
        l for l in lg.replace("\r", "").splitlines()[-6:] if l.strip()))
    return installed


def run_data_of(regread_text):
    """RUN_VAL's data from a REGREAD answer, or None when the value is absent."""
    import json
    try:
        vals = json.loads(regread_text).get("values", [])
    except (ValueError, AttributeError):
        return None
    for v in vals:
        if str(v.get("name", "")).lower() == RUN_VAL.lower():
            return v.get("data")
    return None


async def loop_pids(ip):
    """PIDs of running watchdog loops: cmd.exe processes whose command line
    names agentwd.cmd. A second loop would double every restart."""
    st, out = await cmd(ip, "EXEC wmic process where \"name='cmd.exe'\" get CommandLine,ProcessId")
    pids = []
    for line in out.replace("\r", "").splitlines():
        m = re.search(r"(\d+)\s*$", line)
        if m and "agentwd.cmd" in line.lower():
            pids.append(int(m.group(1)))
    return pids


async def stop_loops(ip):
    """Stop every running loop BY PID, before its file is rewritten. cmd.exe
    re-reads a batch file at a saved byte offset for every line, so a loop
    sleeping in `ping` when its file changes resumes in the middle of the NEW
    text - which can be its `taskkill` line. Never /t: the agent is a child of
    the loop that last started it, and a tree kill takes it too."""
    pids = await loop_pids(ip)
    for pid in pids:
        await cmd(ip, f"EXEC taskkill /f /pid {pid}")
    left = await loop_pids(ip)
    if left:
        raise RuntimeError(f"watchdog loop(s) still running after taskkill: {left}")
    return pids


async def simulate(ip, wait_s=240, verbose=False):
    """Run every SIM_CASES case through the real WATCHDOG text on the box."""
    sim, drv = simulation_script(), simulation_driver()
    await upload(ip, SIM_DIR + r"\wdsim.cmd", sim)
    await upload(ip, SIM_DIR + r"\wdsim_all.cmd", drv)
    await cmd(ip, f"DELETE {SIM_DIR}\\wdsim_done.txt")      # a stale one would end the wait at once
    await cmd(ip, f"LAUNCH cmd /c start /min {SIM_DIR}\\wdsim_all.cmd")
    t0 = time.time()
    while time.time() - t0 < wait_s:
        await asyncio.sleep(10)
        # A DOWNLOAD that worked answers RESP_OK_BINARY (1), not 0: test for the error.
        st, _ = await cmd(ip, f"DOWNLOAD {SIM_DIR}\\wdsim_done.txt")
        if st != RESP_ERROR:
            break
    else:
        print(f"FAILED: the simulation did not finish in {wait_s} s")
        return 2
    fails = 0
    for name, _, _, _, _, want, never in SIM_CASES:
        st, data = await cmd(ip, f"DOWNLOAD {SIM_DIR}\\wdsim_{name}.log")
        text = data if st != RESP_ERROR else f"(no log: {data})"
        why = judge_simulation(name, text, want, never)
        fails += bool(why)
        print(f"  {'PASS' if not why else 'FAIL'}  {name:24s} {why}")
        if why or verbose:
            print("        " + "\n        ".join(text.replace("\r", "").splitlines()[:40]))
    await cmd(ip, f"EXEC cmd /c del {SIM_DIR}\\wdsim*.cmd {SIM_DIR}\\wdsim*.log "
                  f"{SIM_DIR}\\wdsim*.txt")
    print(f"  {len(SIM_CASES) - fails}/{len(SIM_CASES)} simulation cases decided correctly")
    return 1 if fails else 0


async def install(ip):
    # Stop the running loop FIRST - see stop_loops() for why rewriting the
    # file under it is not safe.
    stopped = await stop_loops(ip)
    if stopped:
        print(f"  stopped the running watchdog loop(s) by pid: {stopped}")
    await upload(ip, WD_PATH, WATCHDOG)
    st, back = await cmd(ip, f"DOWNLOAD {WD_PATH}")
    if st == RESP_ERROR or back != WATCHDOG:
        print(f"FAILED: {WD_PATH} does not read back as written")
        return 2
    st, out = await cmd(ip, f"REGWRITE HKLM {RUN_KEY} {RUN_VAL} REG_SZ {RUN_DATA}")
    # Never trust the OK: REGWRITE answers OK for a write that made a subkey.
    # Read the DATA back, not just the name - the old value (a bare path) is
    # still "present".
    st, run = await cmd(ip, f"REGREAD HKLM {RUN_KEY}")
    got = run_data_of(run)
    if got != RUN_DATA:
        print(f"FAILED: the Run value reads {got!r}, not {RUN_DATA!r}")
        return 2
    await cmd(ip, f"LAUNCH {RUN_DATA}")
    await asyncio.sleep(5)
    pids = await loop_pids(ip)
    if len(pids) != 1:
        print(f"FAILED: {len(pids)} watchdog loop(s) running after the start, not 1: {pids}")
        return 2
    print(f"  installed and started (minimized): {WD_PATH}, loop pid {pids[0]}")
    print(f"  Run value {RUN_VAL} set (survives reboots via auto-login)")
    return 0


async def remove(ip):
    # A VALUE: `reg delete /v`. The agent's REGDELETE deletes KEYS - pointed at
    # Run\RetroAgentWD it found no such key and the value stayed (CLAUDE.md).
    await cmd(ip, f'EXEC reg delete "HKLM\\{RUN_KEY}" /v {RUN_VAL} /f')
    st, run = await cmd(ip, f"REGREAD HKLM {RUN_KEY}")
    print(f"  Run value {RUN_VAL}: "
          f"{'STILL PRESENT' if run_data_of(run) is not None else 'removed'}")
    print("  note: the running loop keeps going until the next reboot or a "
          "taskkill of its cmd.exe")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ip")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--simulate", action="store_true",
                    help="run the loop's decisions on the box with the kill and the start "
                         "disarmed (changes nothing; run after any edit to WATCHDOG)")
    ap.add_argument("--verbose", action="store_true", help="--simulate: print every case's log")
    a = ap.parse_args()
    if a.simulate:
        raise SystemExit(asyncio.run(simulate(a.ip, verbose=a.verbose)))
    if a.check:
        raise SystemExit(asyncio.run(check(a.ip)) is False)
    if a.remove:
        raise SystemExit(asyncio.run(remove(a.ip)))
    raise SystemExit(asyncio.run(install(a.ip)))


if __name__ == "__main__":
    main()
