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

WHY A NATIVE PROGRAM, NOT THE BATCH LOOP (2026-12-05)
-----------------------------------------------------
Until 2026-12-05 the watchdog was a batch loop, agentwd.cmd. Every 90 s it
started six processes - ping (its sleep), tasklist (which wakes WMI), find,
netstat, find, findstr. On .124's single-core Athlon XP that is a few seconds
of stutter in every game, every 90 s: hitchprobe (a CPU-bound spinner, as a
game is) lost 15-23 ms slices for 2-5 s at each tick - 47 gaps over 4 ms, 17
over 10 ms, max 22.8 ms in 200 s with the loop running, ONE gap of 4.8 ms with
it stopped. It was found chasing "Unreal Tournament stutters once in a while"
(evidence: voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ut99/).

agent/tools/agentwd.c asks the same two questions in-process - a Toolhelp
process snapshot and the TCP table - starts nothing to look, and shows no
window (GUI subsystem, no console to close by accident). It runs at IDLE
priority, but that is not zero cost: while a CPU-bound game runs, XP's
balance-set manager runs each look ~4 s late at priority 15 for the few ms it
takes - hitchprobe measures what is left. The rules are the batch loop's,
unchanged, and live in agent/shared/agentwd.h, where tests/native/test_agentwd.c
pins every pair of looks and every way a Win32 answer is classified. It is NT
only: on Windows 9x a kill orphans the console's DOS VM, and Windows will then
not shut down (install refuses a 9x box; the program exits on one).

WHY A Run-KEY PROGRAM AND NOT A SCHEDULED TASK
----------------------------------------------
- A scheduled task on XP needs `/ru <user> /rp <password>` to run as the
  console account. That puts the password in argv, in the task store, and in
  every transcript of the command. The account password here is a documented
  fleet convention rather than a secret, but writing it into argv when nothing
  requires it is still gratuitous.
- The agent must run IN THE CONSOLE SESSION: it launches fullscreen games and
  drives UI automation. A program started from the Run key is already there,
  with the right desktop and the right token, and needs no credentials at all.
- `schtasks /ru SYSTEM` avoids the password but lands the agent in a SYSTEM
  context, which is the wrong place for something that has to open a Glide
  fullscreen window.

THE RULES (2026-12-04, kept by the native program)
--------------------------------------------------
The first loop read "tasklist printed no retro_agent.exe line" as "the agent is
gone" and answered with `taskkill /f` + start. On .124 it killed two agents it
should have left alone:
  - 11:02, at boot: the Run key started the agent at 11:02:31; the loop's first
    look, at 11:02:32, found it not listening YET (it listens ~16 s after it
    starts) and killed it;
  - 11:44, during a Halo timedemo on the 255 MB box: the loop logged "gone" and
    the copy it started found the old one's single-instance mutex still held -
    the process tasklist had just missed still existed. The box had no agent
    for almost two minutes and the stability campaign stopped.
So:
  - it sleeps BEFORE its first look;
  - a look is ok, gone (a COMPLETE process listing without the agent),
    notlistening (the agent listed, a real TCP table with listeners, none on
    9898) or unknown (a question got no usable answer - logged, never acted on);
  - a bad look is taken again 20 s later. Only notlistening on BOTH looks
    kills, and after a kill it waits until the process has really gone
    (TerminateProcess returns before it has);
  - gone on the second look only starts one: there is nothing to kill, and if
    the listing was wrong, the new agent exits on the old one's mutex;
  - every verdict but ok is logged with what the look saw and how long it took;
  - an ARMED run (no -sim) refuses a look override, -iterations, or a timing
    under the floors in agentwd.h, and says so in its log (exit 2).
The agent it starts gets NORMAL priority explicitly (a child of an IDLE-class
process inherits IDLE) and a minimized, NON-ACTIVATED console, so a restart
mid-game cannot take the focus from a fullscreen game. The watchdog is the
first process Windows closes at shutdown, so it never restarts an agent a
shutdown is closing.

`--simulate` runs the shipped program on the box in its disarmed `-sim` mode
(kill and start replaced by log lines; each look pointed at a real or a
missing image / port, or with one Win32 answer failed AT THE API BOUNDARY, so
the box runs the real branch that reads it), plus the refusals an ARMED run
must make, each judged by its exit code AND its REFUSED line. `install` runs
it first and refuses on any failure; run it again after an install - only
then can the one-copy guard be checked.

    python3 install-agent-watchdog.py <ip> [--remove] [--check] [--simulate]
    python3 install-agent-watchdog.py --build      rebuild agent/tools/agentwd.exe
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RESP_ERROR, RetroConnection, RetroProtocolError  # noqa: E402

SECRET = "retro-agent-secret"
WD_EXE = r"C:\RETRO_AGENT\agentwd.exe"
WD_AGENT = r"C:\RETRO_AGENT\retro_agent.exe"    # what the program starts: its own folder's agent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VAL = "RetroAgentWD"
# The program itself, with NO arguments - the armed defaults are what runs. It
# is a GUI-subsystem exe with no window, so there is no console to minimize
# (the batch loop needed `cmd /c start /min`, and before that its window sat
# over the desktop icons one click from closing).
RUN_DATA = WD_EXE
# What the batch-loop watchdog left on a box: its file, the per-look tool
# output it kept for its log, and the Run data that started it (a failed
# install puts that back, so the box is never left unsupervised).
OLD_CMD = r"C:\RETRO_AGENT\agentwd.cmd"
OLD_RUN_DATA = r"cmd /c start /min C:\RETRO_AGENT\agentwd.cmd"
OLD_FILES = [OLD_CMD] + [rf"C:\RETRO_AGENT\agentwd_{k}{n}.txt" for k in ("tl", "ns") for n in (1, 2)]
WD_LOG = r"C:\RETRO_AGENT\agentwd.log"
WD_VERSION = "2.1"

SOURCE = REPO / "agent" / "tools" / "agentwd.c"
HEADER = REPO / "agent" / "shared" / "agentwd.h"
BUILT = REPO / "agent" / "tools" / "agentwd.exe"
TOOLCHAIN = BUILT.with_name(BUILT.name + ".toolchain")   # the compiler that built BUILT
NATIVE_TEST = REPO / "tests" / "native" / "test_agentwd.c"
CC = "i686-w64-mingw32-gcc"
# Fixed flags, no timestamp: the same source always builds the same bytes, so
# the committed exe can be checked against its source (tests do). -Werror: a
# warning in this program (a fall-through, an unused result) is a defect in
# something that kills processes.
CFLAGS = ["-O2", "-s", "-mwindows", "-march=i586", "-Wall", "-Wextra", "-Werror",
          "-fno-stack-protector", "-Wl,--no-insert-timestamp"]
ALLOWED_IMPORTS = {"kernel32.dll", "msvcrt.dll"}
# Every FUNCTION the exe imports, by DLL. The Run key starts it at every logon,
# and an import XP lacks is a loader dialog there, not a log line - so a new
# name fails build() until it is checked. test_v56k_bench checks this list
# against XP SP3's own kernel32/msvcrt (XP_REF) when they are on the host.
KNOWN_IMPORTS = {
    "kernel32.dll": {
        "CloseHandle", "CreateFileA", "CreateMutexA", "CreateProcessA", "CreateToolhelp32Snapshot",
        "DeleteCriticalSection", "EnterCriticalSection", "FreeLibrary", "GetCurrentProcess",
        "GetCurrentProcessId", "GetLastError", "GetLocalTime", "GetModuleFileNameA", "GetModuleHandleA",
        "GetProcAddress", "GetProcessHeap", "GetStartupInfoA", "GetTickCount", "GetVersion", "HeapAlloc",
        "HeapFree", "InitializeCriticalSection", "LeaveCriticalSection", "LoadLibraryA", "OpenProcess",
        "Process32First", "Process32Next", "SetFilePointer", "SetPriorityClass",
        "SetUnhandledExceptionFilter", "Sleep", "TerminateProcess", "TlsGetValue", "VirtualProtect",
        "VirtualQuery", "WriteFile", "lstrcpynA",
    },
    "msvcrt.dll": {
        "__getmainargs", "__p___argc", "__p___argv", "__p___initenv", "__p__acmdln", "__p__commode",
        "__p__fmode", "__p__iob", "__set_app_type", "__setusermatherr", "_amsg_exit", "_cexit",
        "_initterm", "_ismbblead", "_snprintf", "_vsnprintf", "abort", "atexit", "calloc", "exit",
        "fprintf", "free", "malloc", "memcpy", "signal", "strchr", "strcmp", "strlen", "strncmp",
        "strrchr", "strtoul", "vfprintf",
    },
}
XP_REF = Path.home() / ".retro-fleet" / "ss2-newdark" / "xpsp3_ref"


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #

def _pe_layout(data):
    """(data directories, rva->file offset) for a PE32 image."""
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not a PE file")
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    optsz = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    if struct.unpack_from("<H", data, opt)[0] != 0x10B:
        raise ValueError("not a PE32 image")
    ndirs = struct.unpack_from("<I", data, opt + 92)[0]
    dirs = [struct.unpack_from("<II", data, opt + 96 + 8 * i) for i in range(min(ndirs, 16))]
    secs = []
    for i in range(nsec):
        s = opt + optsz + 40 * i
        vsize, va, rawsize, rawptr = struct.unpack_from("<IIII", data, s + 8)
        secs.append((va, max(vsize, rawsize), rawptr))

    def off(rva):
        for va, sz, raw in secs:
            if va <= rva < va + sz:
                return raw + rva - va
        raise ValueError(f"rva {rva:#x} not in a section")
    return dirs, off


def _cstr(data, o):
    return data[o:data.index(b"\0", o)].decode("ascii")


def pe_import_functions(data):
    """{dll (lower-cased): [function names]} for every import; an import by
    ordinal reads '#<n>'. An image with no import directory imports nothing."""
    dirs, off = _pe_layout(data)
    out = {}
    if len(dirs) < 2 or not dirs[1][0]:
        return out
    d = off(dirs[1][0])
    while True:
        ilt, _, _, name_rva, iat = struct.unpack_from("<IIIII", data, d)
        if not name_rva:
            break
        funcs = out.setdefault(_cstr(data, off(name_rva)).lower(), [])
        t = off(ilt or iat)
        while True:
            e = struct.unpack_from("<I", data, t)[0]
            if not e:
                break
            funcs.append(f"#{e & 0xFFFF}" if e & 0x80000000 else _cstr(data, off(e) + 2))
            t += 4
        d += 20
    return out


def pe_imports(data):
    """Lower-cased DLL names a PE imports."""
    return list(pe_import_functions(data))


def pe_delay_imports(data):
    """True when the image has a delay-import directory (imports the import
    table does not show, resolved on first call - after the checks here)."""
    dirs, _ = _pe_layout(data)
    return len(dirs) > 13 and dirs[13][0] != 0


def pe_exports(data):
    """Names a PE exports."""
    dirs, off = _pe_layout(data)
    if not dirs or not dirs[0][0]:
        return set()
    e = off(dirs[0][0])
    n_names = struct.unpack_from("<I", data, e + 24)[0]
    names = off(struct.unpack_from("<I", data, e + 32)[0])
    return {_cstr(data, off(struct.unpack_from("<I", data, names + 4 * i)[0])) for i in range(n_names)}


def pe_subsystem(data):
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    return struct.unpack_from("<H", data, pe + 24 + 68)[0]      # 2 = GUI, 3 = console


def check_imports(data):
    """Raise unless every import is a known, XP-checked function of an allowed DLL."""
    funcs = pe_import_functions(data)
    extra = set(funcs) - ALLOWED_IMPORTS
    if extra:
        raise RuntimeError(f"agentwd.exe imports {sorted(extra)} - only {sorted(ALLOWED_IMPORTS)} allowed")
    if pe_delay_imports(data):
        raise RuntimeError("agentwd.exe has a delay-import directory - its imports cannot be checked here")
    new = sorted(f"{d}!{f}" for d, fs in funcs.items() for f in fs if f not in KNOWN_IMPORTS.get(d, ()))
    if new:
        raise RuntimeError(f"agentwd.exe imports {new}, not yet checked against Windows XP SP3: confirm XP "
                           f"SP3's own DLL exports each (test_v56k_bench does, from {XP_REF}) and add it "
                           f"to KNOWN_IMPORTS")


def host_cc():
    for c in (os.environ.get("HOSTCC"), "gcc", "cc", "clang"):
        if c and shutil.which(c):
            return c
    return None


def run_native_test():
    """tests/native/test_agentwd.c - the decision table the exe is built on. A
    header that fails it never becomes a binary."""
    cc = host_cc()
    if not cc:
        raise RuntimeError("no host C compiler (HOSTCC/gcc/cc/clang) - cannot run "
                           "tests/native/test_agentwd.c, so the watchdog is not built")
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "test_agentwd"
        r = subprocess.run([cc, "-std=c11", "-O0", "-Wall", "-Wextra", "-o", str(exe), str(NATIVE_TEST)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"tests/native/test_agentwd.c does not build:\n{r.stderr}")
        r = subprocess.run([str(exe)], capture_output=True, text=True)
    if r.returncode != 0:
        bad = [l.strip() for l in r.stdout.splitlines() if "[FAIL]" in l]
        raise RuntimeError("tests/native/test_agentwd.c FAILS - the decision table is broken:\n  "
                           + "\n  ".join(bad or [r.stdout[-400:]]))


def toolchain():
    r = subprocess.run([CC, "--version"], capture_output=True, text=True)
    return r.stdout.splitlines()[0].strip() if r.returncode == 0 and r.stdout else "unknown"


def build():
    """Run the decision test, compile agentwd.c, and check the result: only
    XP-checked imports, GUI subsystem. Returns the exe's bytes."""
    if not shutil.which(CC):
        raise RuntimeError(f"{CC} not found - the watchdog cannot be built on this host")
    run_native_test()
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "agentwd.exe"
        r = subprocess.run([CC, *CFLAGS, "-o", str(out), str(SOURCE)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"build failed:\n{r.stderr}")
        data = out.read_bytes()
    check_imports(data)
    if pe_subsystem(data) != 2:
        raise RuntimeError("agentwd.exe is not a GUI-subsystem program (it would open a console)")
    return data


def _git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True)


def shipped_exe(require_committed=False):
    """The committed exe, after proving it IS the source: a fresh build must
    reproduce it byte for byte. With `require_committed` (an install), the
    source, header, test and exe must also be committed unchanged - a binary
    whose source lives only in a worktree must never reach a box."""
    fresh = build()
    if not BUILT.exists():
        raise RuntimeError(f"{BUILT} is missing - run with --build and commit it")
    if BUILT.read_bytes() != fresh:
        was = TOOLCHAIN.read_text().strip() if TOOLCHAIN.exists() else "unrecorded"
        now = toolchain()
        why = (f"the toolchain changed ({was!r} -> {now!r})" if was != now
               else f"it is not a build of this {SOURCE.name}")
        raise RuntimeError(f"{BUILT} does not match a fresh build: {why} - run with --build and commit it")
    if require_committed:
        rel = [str(p.relative_to(REPO)) for p in (SOURCE, HEADER, BUILT, NATIVE_TEST)]
        r = _git("ls-files", "--error-unmatch", *rel)
        if r.returncode != 0:
            raise RuntimeError(f"not committed: {r.stderr.strip()} - commit (and push) the watchdog first")
        if _git("diff", "--quiet", "HEAD", "--", *rel).returncode != 0:
            raise RuntimeError(f"{rel} differ from HEAD - commit (and push) the watchdog first")
    return fresh


def head_commit():
    """(short HEAD, whether any remote branch contains it)."""
    return (_git("rev-parse", "--short", "HEAD").stdout.strip(),
            bool(_git("branch", "-r", "--contains", "HEAD").stdout.strip()))


# --------------------------------------------------------------------------- #
# talking to the box
# --------------------------------------------------------------------------- #

async def cmd(ip, c, timeout=90):
    con = RetroConnection(ip, 9898)
    await con.connect(SECRET, timeout=20.0)
    try:
        st, d = await con.send_command(c, timeout=timeout)
        return st, d.decode("ascii", errors="replace")
    finally:
        await con.close()


async def upload(ip, remote, data):
    con = RetroConnection(ip, 9898)
    await con.connect(SECRET, timeout=20.0)
    try:
        st, d = await con.send_command(f"UPLOAD {remote}", binary_payload=data, timeout=90)
        if st != 0:
            raise RetroProtocolError(d.decode("ascii", errors="replace"))
    finally:
        await con.close()


async def download(ip, remote):
    """The file's bytes, or None when the box says it cannot be read."""
    con = RetroConnection(ip, 9898)
    await con.connect(SECRET, timeout=20.0)
    try:
        st, d = await con.send_command(f"DOWNLOAD {remote}", timeout=90)
        return None if st == RESP_ERROR else d
    finally:
        await con.close()


def run_data_of(regread_text):
    """RUN_VAL's data from a REGREAD answer, or None when the value is absent."""
    try:
        vals = json.loads(regread_text).get("values", [])
    except (ValueError, AttributeError):
        return None
    for v in vals:
        if str(v.get("name", "")).lower() == RUN_VAL.lower():
            return v.get("data")
    return None


async def proclist(ip):
    st, out = await cmd(ip, "PROCLIST")
    try:
        return json.loads(out)
    except ValueError:
        raise RuntimeError(f"PROCLIST unparsable: {out[:120]!r}")


def _base(name):
    return str(name or "").lower().rsplit("\\", 1)[-1]


async def native_pids(ip):
    """PIDs of running agentwd.exe processes (PROCLIST: no process is started
    to ask, and its names are matched case-insensitively)."""
    return sorted(int(p["pid"]) for p in await proclist(ip) if _base(p.get("name")) == "agentwd.exe")


async def live_cmd_parent(ip, pid):
    """'cmd.exe pid N' when `pid`'s parent is a live cmd.exe - a cmd that stays
    attached to the agent's console for the watchdog's whole life - else None."""
    procs = await proclist(ip)
    me = [p for p in procs if int(p["pid"]) == pid]
    if not me:
        return None
    ppid = int(me[0].get("parent_pid") or 0)
    par = [p for p in procs if int(p["pid"]) == ppid and _base(p.get("name")) == "cmd.exe"]
    return f"cmd.exe pid {ppid}" if par else None


def parse_wmic_rows(status, out):
    """[(command line, pid)] from an answer to `wmic process where
    name='cmd.exe' get CommandLine,ProcessId`. Only a REAL answer counts - a
    header naming both columns, or wmic's own 'No Instance(s) Available'. A
    failed EXEC, a wmic killed at EXEC's limit, WMI not answering, or a row
    with no pid raises: "no loop" is never assumed."""
    text = (out or "").replace("\r", "")
    if status != 0:
        raise RuntimeError(f"cannot tell whether a batch watchdog loop runs - EXEC failed: {text[:120]!r}")
    if "No Instance(s) Available" in text:
        return []
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines or "CommandLine" not in lines[0] or "ProcessId" not in lines[0]:
        raise RuntimeError(f"cannot tell whether a batch watchdog loop runs - wmic said {text[:160]!r}")
    rows = []
    for line in lines[1:]:
        m = re.search(r"(\d+)\s*$", line)
        if not m:
            raise RuntimeError(f"cannot tell whether a batch watchdog loop runs - a wmic row has no pid: {line!r}")
        rows.append((line[:m.start()].strip(), int(m.group(1))))
    return rows


def parse_loop_pids(status, out):
    """PIDs of batch loops (cmd.exe running agentwd.cmd) in a wmic answer."""
    return [pid for line, pid in parse_wmic_rows(status, out) if "agentwd.cmd" in line.lower()]


def wmic_misses(rows, procs_before, procs_after):
    """cmd.exe PIDs PROCLIST showed both before AND after the wmic call - so
    alive throughout it - that wmic's table does not have. Non-empty means the
    table is incomplete, and a loop could be hiding in what it left out.
    (cmd.exe processes come and go every second on a box running the batch
    loop - its `for /f` starts one per tool - so only the stable ones count.)"""
    def cmds(ps):
        return {int(p["pid"]) for p in ps if _base(p.get("name")) == "cmd.exe"}
    return sorted((cmds(procs_before) & cmds(procs_after)) - {pid for _, pid in rows})


async def loop_pids(ip):
    """PIDs of running BATCH watchdog loops: cmd.exe processes whose command
    line names agentwd.cmd (what the pre-2026-12-05 watchdog ran as). Raises
    unless wmic gave a real, complete answer."""
    before = await proclist(ip)
    st, out = await cmd(ip, "EXEC wmic process where \"name='cmd.exe'\" get CommandLine,ProcessId")
    rows = parse_wmic_rows(st, out)
    missed = wmic_misses(rows, before, await proclist(ip))
    if missed:
        raise RuntimeError(f"cannot tell whether a batch watchdog loop runs - wmic's table lacks cmd.exe "
                           f"pid(s) {missed} that PROCLIST shows before and after it")
    return [pid for line, pid in rows if "agentwd.cmd" in line.lower()]


async def stop_loops(ip):
    """Stop every batch loop BY PID. Never /t: the agent is a child of the loop
    that last started it, and a tree kill takes it too."""
    pids = await loop_pids(ip)
    for pid in pids:
        await cmd(ip, f"EXEC taskkill /f /pid {pid}")
    for _ in range(10):
        left = await loop_pids(ip)
        if not left:
            return pids
        await asyncio.sleep(1)
    raise RuntimeError(f"batch watchdog loop(s) still running after taskkill: {left}")


async def stop_native(ip):
    """Stop every running agentwd.exe BY PID, before its file is replaced (a
    running exe cannot be overwritten). Never /t, for the same reason."""
    pids = await native_pids(ip)
    for pid in pids:
        await cmd(ip, f"EXEC taskkill /f /pid {pid}")
    for _ in range(10):
        left = await native_pids(ip)
        if not left:
            return pids
        await asyncio.sleep(1)
    raise RuntimeError(f"agentwd.exe still running after taskkill: {left}")


async def platform_is_nt(ip):
    st, out = await cmd(ip, "SYSINFO")
    try:
        return int(json.loads(out)["os"]["platform_id"]) == 2
    except (ValueError, KeyError, TypeError):
        raise RuntimeError(f"SYSINFO unparsable: {out[:120]!r}")


async def agent_exe_path(ip):
    """The running agent's ExecutablePath, lower-cased - the program the
    watchdog must start when it is gone."""
    st, out = await cmd(ip, "EXEC wmic process where \"name='retro_agent.exe'\" get ExecutablePath")
    lines = [l.strip() for l in out.replace("\r", "").splitlines() if l.strip()]
    if st != 0 or not lines or lines[0] != "ExecutablePath":
        raise RuntimeError(f"cannot read the running agent's path: {out[:160]!r}")
    paths = sorted({l.lower() for l in lines[1:]})
    if len(paths) != 1:
        raise RuntimeError(f"expected one running agent, wmic lists {paths}")
    return paths[0]


# --------------------------------------------------------------------------- #
# --simulate: the shipped program's decisions, exercised ON THE BOX
#
# The decision table is pinned on the host by tests/native/test_agentwd.c; what
# only the box can show is the Win32 half - that a Toolhelp snapshot finds (or
# does not find) an image, that the TCP table shows (or does not show) a port,
# and that a failed question reads as unknown. The simulation runs the SAME
# exe in -sim mode, where the kill and the start are log lines, the looks are
# pointed at a real or a missing image / port (or made to fail), and no
# single-instance mutex is taken, so it runs beside the armed watchdog.
# --------------------------------------------------------------------------- #

SIM_EXE = r"C:\RETRO_AGENT\wdsim.exe"
SIM_DIR = r"C:\RETRO_AGENT"
GOOD, NOIMG, BADPORT = "retro_agent.exe:9898", "wdsim_noimage.exe:9898", "retro_agent.exe:9896"
# Each knob fails ONE Win32 answer at the API boundary, so the box runs the real
# branch that classifies it (agentwd.c; the classification is agentwd.h's).
NOSNAP, NOWALK = GOOD + ":failsnap", GOOD + ":failwalk"
NOTCP, EMPTYTCP = GOOD + ":failtcp", GOOD + ":emptytable"
SIM_ARGS = "-firstlook 0 -period 1000 -recheck 1000 -gonewait 3000 -gonepoll 1000 -iterations 1"
# name, look 1, look 2 (None = no override: the program's own default), markers
# that must appear in order, markers that must not
SIM_CASES = [
    ("defaults", None, None, ["SIMEND"], ["SIM-KILL", "SIM-START", "first look"]),
    ("healthy", GOOD, GOOD, ["SIMEND"], ["SIM-KILL", "SIM-START", "first look"]),
    ("gone", NOIMG, NOIMG,
     ["first look: gone, second look: gone - starting it",
      "process listing: no wdsim_noimage.exe among", "SIM-START", "the looks took", "SIMEND"],
     ["SIM-KILL"]),
    ("notlistening", BADPORT, BADPORT,
     ["listed but not listening on two looks", "listening ports:", "SIM-KILL",
      "still listed after", "SIM-START", "the looks took", "SIMEND"], []),
    ("listing_fails", NOSNAP, NOSNAP,
     ["first look: unknown, second look: no usable answer - left alone",
      "process listing: no usable answer (error 50, 0 listed)", "SIMEND"], ["SIM-KILL", "SIM-START"]),
    ("walk_ends_early", NOWALK, NOWALK,
     ["first look: unknown, second look: no usable answer - left alone",
      "process listing: no usable answer (error 8, 5 listed)", "SIMEND"], ["SIM-KILL", "SIM-START"]),
    ("tcptable_fails", NOTCP, NOTCP,
     ["first look: unknown, second look: no usable answer - left alone",
      "TCP table: no usable answer (error 50)", "SIMEND"], ["SIM-KILL", "SIM-START"]),
    ("tcptable_empty", EMPTYTCP, EMPTYTCP,
     ["first look: unknown, second look: no usable answer - left alone",
      "TCP table: no usable answer (no LISTEN row at all)", "SIMEND"], ["SIM-KILL", "SIM-START"]),
    ("false_alarm_gone", NOIMG, GOOD,
     ["first look: gone, second look 1 s later: serving - left alone",
      "process listing: no wdsim_noimage.exe among", "SIMEND"], ["SIM-KILL", "SIM-START"]),
    ("false_alarm_listen", BADPORT, GOOD,
     ["first look: notlistening, second look 1 s later: serving - left alone", "SIMEND"],
     ["SIM-KILL", "SIM-START"]),
    ("gone_then_notlistening", NOIMG, BADPORT,
     ["first look: gone, second look: notlistening - not the same verdict twice", "SIMEND"],
     ["SIM-KILL", "SIM-START"]),
    ("unknown_then_notlistening", NOTCP, BADPORT,
     ["first look: unknown, second look: notlistening - not the same verdict twice", "SIMEND"],
     ["SIM-KILL", "SIM-START"]),
    ("notlistening_then_gone", BADPORT, NOIMG,
     ["first look: notlistening, second look: gone - starting it", "SIM-START", "SIMEND"],
     ["SIM-KILL"]),
]
# What an ARMED run (no -sim) must refuse, with POSITIVE evidence: exit code 2
# and the REFUSED line naming the reason - never "no log appeared", which an
# armed run that exits on the installed watchdog's mutex produces too. Each
# probe is harmless even if the guard breaks: a 1-hour first look (EXECW's
# 30 s limit ends it before any look), or default looks at a healthy agent.
# name, arguments, the reason its REFUSED line must carry
REFUSAL_CASES = [
    ("armed_look_override", f"-firstlook 3600000 -look1 {BADPORT} -look2 {BADPORT}",
     "may not override a look or set -iterations"),
    ("armed_iterations", "-firstlook 3600000 -iterations 1", "may not override a look or set -iterations"),
    ("armed_first_look_at_once", "-firstlook 0", "first look under 30 s"),
    ("armed_recheck_in_ms", "-firstlook 3600000 -recheck 20", "recheck under 20 s"),
    ("bad_number", "-sim -firstlook 3600000 -period 20s", "-period 20s is not a millisecond count"),
    ("unknown_argument", "-sim -firstlook 3600000 -bogus 1", "unknown argument -bogus"),
]


def judge_simulation(log_text, want, never):
    """'' when the case's log shows exactly the expected path, else why not."""
    pos = 0
    for w in want:
        i = log_text.find(w, pos)
        if i < 0:
            return f"missing {w!r} (in order)"
        pos = i + len(w)
    bad = [n for n in never if n in log_text]
    return f"unexpected {bad}" if bad else ""


def judge_refusal(exec_out, log_text, reason, rc_want=2):
    """'' when the run exited `rc_want` and logged exactly one REFUSED line
    carrying `reason`, without starting; else why not."""
    m = re.findall(r"rc=(\d+)", exec_out or "")
    if not m:
        return f"no exit code in the EXEC output {exec_out[:80]!r}"
    if int(m[-1]) != rc_want:
        return f"exit code {m[-1]}, not {rc_want}"
    refused = [l for l in log_text.splitlines() if "REFUSED: " in l]
    if len(refused) != 1 or reason not in refused[0]:
        return f"no REFUSED line carrying {reason!r}: {refused}"
    if " started (pid " in log_text:
        return "it STARTED"
    return ""


def armed_exec(args, log):
    """EXECW line for one armed probe that reports the program's exit code:
    cmd /c waits for a GUI child, and delayed expansion reads errorlevel AFTER
    it (a plain %errorlevel% is expanded when the line is parsed)."""
    return f'EXECW 30 cmd /v:on /c "{SIM_EXE} {args} -log {log} & echo rc=!errorlevel!"'


async def simulate(ip, verbose=False, quiet=False, exe=None):
    """Run every SIM_CASES case through the shipped exe's -sim mode on the box,
    every REFUSAL_CASES probe armed, and - when an installed watchdog holds the
    one-copy mutex - a second armed copy, which must exit 4. `quiet` prints
    only failures and the total (install runs it that way)."""
    exe = exe or shipped_exe()
    await upload(ip, SIM_EXE, exe)
    back = await download(ip, SIM_EXE)
    if back != exe:
        print("FAILED: wdsim.exe does not read back as uploaded")
        return 2
    fails = total = 0
    for name, l1, l2, want, never in SIM_CASES:
        log = rf"{SIM_DIR}\wdsim_{name}.log"
        await cmd(ip, f"DELETE {log}")
        looks = "".join(f" -look{n} {l}" for n, l in ((1, l1), (2, l2)) if l)
        await cmd(ip, f"EXECW 60 {SIM_EXE} -sim -log {log}{looks} {SIM_ARGS}", timeout=120)
        data = await download(ip, log)
        text = data.decode("ascii", errors="replace") if data is not None else "(no log)"
        why = judge_simulation(text, want, never)
        total += 1
        fails += bool(why)
        if why or not quiet:
            print(f"  {'PASS' if not why else 'FAIL'}  {name:26s} {why}")
        if why or verbose:
            print("        " + "\n        ".join(text.replace("\r", "").splitlines()[:20]))
        await cmd(ip, f"DELETE {log}")
    probes = [(n, a, r, 2) for n, a, r in REFUSAL_CASES]
    if await native_pids(ip):
        probes.append(("one_copy_guard", "", "another agentwd already runs", 4))
    elif not quiet:
        print("  SKIP  one_copy_guard             no installed watchdog holds the mutex - "
              "run --simulate again after the install")
    for name, args, reason, rc_want in probes:
        log = rf"{SIM_DIR}\wdsim_{name}.log"
        await cmd(ip, f"DELETE {log}")
        st, out = await cmd(ip, armed_exec(args, log), timeout=60)
        data = await download(ip, log)
        text = data.decode("ascii", errors="replace") if data is not None else ""
        if rc_want == 4:     # the one-copy guard logs its own line, not REFUSED
            m = re.findall(r"rc=(\d+)", out)
            why = ("" if m and int(m[-1]) == 4 and reason in text and " started (pid " not in text
                   else f"exit {m[-1] if m else '?'}, log {text[:160]!r}")
        else:
            why = judge_refusal(out, text, reason, rc_want)
        total += 1
        fails += bool(why)
        if why or not quiet:
            print(f"  {'PASS' if not why else 'FAIL'}  {name:26s} {why}")
        if why or verbose:
            print("        " + "\n        ".join(text.replace("\r", "").splitlines()[:6] or ["(no log)"]))
        await cmd(ip, f"DELETE {log}")
    # a probe whose guard failed may still be running past EXECW (it is never
    # supposed to): stop it by PID, never by name
    for p in await proclist(ip):
        if _base(p.get("name")) == "wdsim.exe":
            print(f"  stopping a leftover wdsim.exe pid {p['pid']}")
            await cmd(ip, f"EXEC taskkill /f /pid {int(p['pid'])}")
    await cmd(ip, f"DELETE {SIM_EXE}")
    print(f"  {total - fails}/{total} simulation cases decided correctly")
    return 1 if fails else 0


# --------------------------------------------------------------------------- #
# install / remove / check
# --------------------------------------------------------------------------- #

START_RE = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d (agentwd \S+ started \(pid (\d+)\).*)$")


def expected_start_line(pid):
    """The start line of an ARMED watchdog on the defaults - what the Run key
    runs. Every parameter is in it, so an install proves the defaults."""
    return (f"agentwd {WD_VERSION} started (pid {pid}): watching retro_agent.exe:9898; "
            f"first look in 90 s, then every 90 s; recheck 20 s; gone-wait 60 s; agent {WD_AGENT}")


async def wait_start_line(ip, after, seconds=30):
    """(line, pid) of the first start line written to WD_LOG past byte `after`,
    polled for `seconds` (the program logs it before it drops to IDLE, but the
    box may be busy)."""
    for _ in range(seconds):
        await asyncio.sleep(1)
        log = (await download(ip, WD_LOG) or b"")[after:]
        for line in log.decode("ascii", errors="replace").replace("\r", "").splitlines():
            m = START_RE.match(line)
            if m:
                return m.group(1), int(m.group(2))
    return None, None


async def _install_after_stop(ip, exe):
    """The install steps after the old supervisor is stopped: '' on success,
    else why not."""
    await upload(ip, WD_EXE, exe)
    if await download(ip, WD_EXE) != exe:
        return f"{WD_EXE} does not read back as uploaded"
    await cmd(ip, f"REGWRITE HKLM {RUN_KEY} {RUN_VAL} REG_SZ {RUN_DATA}")
    # Never trust the OK: REGWRITE answers OK for a write that made a subkey.
    # Read the DATA back, not just the name - the old value is still "present".
    st, run = await cmd(ip, f"REGREAD HKLM {RUN_KEY}")
    got = run_data_of(run)
    if got != RUN_DATA:
        return f"the Run value reads {got!r}, not {RUN_DATA!r}"
    before = len(await download(ip, WD_LOG) or b"")
    # `start` returns at once, so no cmd.exe stays attached to the agent's
    # console for the watchdog's whole life (LAUNCH runs `cmd.exe /c <line>`)
    await cmd(ip, f'LAUNCH start "" {RUN_DATA}')
    line, pid = await wait_start_line(ip, before)
    if not pid:
        return f"{WD_LOG} records no start within 30 s"
    if line != expected_start_line(pid):
        return f"the start line is not the armed defaults:\n    {line}\n    {expected_start_line(pid)} (wanted)"
    pids = await native_pids(ip)
    if pids != [pid]:
        return f"agentwd.exe processes {pids}, not exactly the one that logged its start ({pid})"
    parent = await live_cmd_parent(ip, pid)
    if parent:
        return f"agentwd.exe (pid {pid}) has a live parent {parent}, attached to the agent's console"
    if await loop_pids(ip):
        return "a batch watchdog loop is running beside the program"
    return ""


async def restore_supervision(ip):
    """After a failed install: leave the box supervised by SOMETHING - the
    native watchdog if it runs, else the batch loop put back - and say so
    loudly when neither could be."""
    try:
        if len(await native_pids(ip)) == 1:
            print("  the native watchdog is running despite the failure - the box is supervised")
            return True
        if await download(ip, OLD_CMD) is not None:
            await cmd(ip, f"REGWRITE HKLM {RUN_KEY} {RUN_VAL} REG_SZ {OLD_RUN_DATA}")
            await cmd(ip, f"LAUNCH {OLD_RUN_DATA}")
            await asyncio.sleep(5)
            st, run = await cmd(ip, f"REGREAD HKLM {RUN_KEY}")
            if len(await loop_pids(ip)) == 1 and run_data_of(run) == OLD_RUN_DATA:
                print("  ROLLED BACK: the batch watchdog loop runs again, and the Run value starts it")
                return True
    except Exception as e:      # noqa: BLE001 - the banner below must still print
        print(f"  rollback failed: {type(e).__name__}: {e}")
    msg = f"NO WATCHDOG IS RUNNING ON {ip} - the agent is unsupervised"
    print("  " + "#" * (len(msg) + 4) + f"\n  # {msg} #\n  " + "#" * (len(msg) + 4))
    return False


async def install(ip):
    exe = shipped_exe(require_committed=True)
    commit, pushed = head_commit()
    if not pushed:
        print(f"  NOTE: commit {commit} is on no remote branch yet - push it (a deployed build must be pushed)")
    if not await platform_is_nt(ip):
        print("REFUSED: not a Windows NT box - the native watchdog is NT-only "
              "(on 9x a kill orphans the agent's console DOS VM and Windows then will not shut down)")
        return 2
    agent = await agent_exe_path(ip)
    if agent != WD_AGENT.lower():
        print(f"REFUSED: the running agent is {agent}, but the watchdog starts {WD_AGENT}")
        return 2
    # The exe's decisions, on THIS box, with the kill and the start disarmed -
    # before anything is stopped, so a failure leaves the box as it was.
    print("  simulating the shipped program's decisions on the box first...")
    if await simulate(ip, quiet=True, exe=exe):
        print("REFUSED: the simulation failed on this box - nothing was changed")
        return 2
    # Stop what runs FIRST: a running exe cannot be overwritten, and a batch
    # loop must not survive beside the program that replaces it. From here
    # on, any failure restores supervision before returning.
    old = await stop_loops(ip)
    if old:
        print(f"  stopped the batch watchdog loop(s) by pid: {old}")
    try:
        prev = await stop_native(ip)
        if prev:
            print(f"  stopped the running agentwd.exe by pid: {prev}")
        why = await _install_after_stop(ip, exe)
    except Exception as e:      # noqa: BLE001 - every failure must restore supervision
        why = f"{type(e).__name__}: {e}"
    if why:
        print(f"FAILED: {why}")
        await restore_supervision(ip)
        return 2
    for f in OLD_FILES:                 # the batch loop's leftovers; inert now, but report them
        await cmd(ip, f"DELETE {f}")
    left = [f for f in OLD_FILES if await download(ip, f) is not None]
    if left:
        print(f"  WARNING: could not delete the batch watchdog's files {left} (nothing starts them now)")
    pids = await native_pids(ip)
    print(f"  installed and started: {WD_EXE} {WD_VERSION} (commit {commit}, md5 "
          f"{hashlib.md5(exe).hexdigest()}), pid {pids}")
    print(f"  Run value {RUN_VAL} = {RUN_DATA} (survives reboots via auto-login)")
    return 0


async def remove(ip):
    # A VALUE: `reg delete /v`. The agent's REGDELETE deletes KEYS - pointed at
    # Run\RetroAgentWD it found no such key and the value stayed (CLAUDE.md).
    await cmd(ip, f'EXEC reg delete "HKLM\\{RUN_KEY}" /v {RUN_VAL} /f')
    st, run = await cmd(ip, f"REGREAD HKLM {RUN_KEY}")
    present = run_data_of(run) is not None
    print(f"  Run value {RUN_VAL}: {'STILL PRESENT' if present else 'removed'}")
    stopped = await stop_native(ip) + await stop_loops(ip)
    print(f"  stopped by pid: {stopped or 'nothing was running'}")
    left = await native_pids(ip) + await loop_pids(ip)
    if left:
        print(f"  STILL RUNNING: {left}")
    return 2 if present or left else 0


async def check(ip):
    st, run = await cmd(ip, f"REGREAD HKLM {RUN_KEY}")
    data = run_data_of(run)
    on_box = await download(ip, WD_EXE)
    try:
        want = hashlib.md5(shipped_exe()).hexdigest()
    except RuntimeError as e:
        want = f"(cannot build here: {e})"
    have = hashlib.md5(on_box).hexdigest() if on_box is not None else "ABSENT"
    pids, loops = await native_pids(ip), await loop_pids(ip)
    log = await download(ip, WD_LOG)
    print(f"  Run value {RUN_VAL}: {data!r}{'' if data == RUN_DATA else '  <- NOT the program'}")
    print(f"  {WD_EXE}: md5 {have}{'' if have == want else f'  <- the source builds {want}'}")
    print(f"  running: agentwd.exe pids {pids}, batch loops {loops}")
    print("  watchdog log:\n    " + "\n    ".join(
        l for l in (log or b"(no log)").decode("ascii", errors="replace").replace("\r", "").splitlines()[-6:]
        if l.strip()))
    return data == RUN_DATA and have == want and len(pids) == 1 and not loops


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ip", nargs="?")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--build", action="store_true",
                    help="rebuild agent/tools/agentwd.exe from its source (then commit it)")
    ap.add_argument("--simulate", action="store_true",
                    help="run the shipped program's decisions on the box with the kill and the "
                         "start disarmed (changes nothing; run after any edit to agentwd.c)")
    ap.add_argument("--verbose", action="store_true", help="--simulate: print every case's log")
    a = ap.parse_args()
    if a.build:
        data = build()
        BUILT.write_bytes(data)
        TOOLCHAIN.write_text(toolchain() + "\n")
        print(f"  built {BUILT} ({len(data)} bytes, md5 {hashlib.md5(data).hexdigest()}, "
              f"imports {pe_imports(data)}, {toolchain()})")
        return
    if not a.ip:
        ap.error("an ip is required")
    if a.simulate:
        raise SystemExit(asyncio.run(simulate(a.ip, verbose=a.verbose)))
    if a.check:
        raise SystemExit(asyncio.run(check(a.ip)) is False)
    if a.remove:
        raise SystemExit(asyncio.run(remove(a.ip)))
    raise SystemExit(asyncio.run(install(a.ip)))


if __name__ == "__main__":
    main()
