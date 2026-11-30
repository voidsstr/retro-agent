#!/usr/bin/env python3
# retro-omen-fan-service: runs as root from /opt/retro-omen-fan (see install-omen-fan-service.sh)
"""retro-omen-fan: the single root owner of the HP OMEN 45L (DMI board 8D2C) case-fan control.

The fleet brain runs as an ordinary user and must never reach /dev/mem or
/proc/acpi/call itself. This stdlib-only daemon does, as root, from a root-owned
copy in /opt/retro-omen-fan. It offers exactly two operations on a Unix socket,
/run/retro-omen-fan/omen.sock (root:<brain group> 0660), one JSON object per line
each way:

  {"op":"status"}
    -> {"board", "ec":{"temps":{...}, "fans":[{"name","rpm","duty"}], "heartbeat", ...},
        "control":{"mode", "requested_by", "reason", "since", "lease_expires",
                   "verified":{"ok","detail"}, "tui_running", "last_error", ...},
        "service":{"version", "uptime_s", ...}}
  {"op":"set", "mode":"auto"|"max", "minutes":1..240 (max only, default 30),
   "requested_by":"<= 80 chars", "reason":"<= 200 chars"}
    -> the same status, after the change was applied AND read back

Anything else answers {"error": <code>, "detail": <text>}. No command id, byte or
register ever comes from a client: the only WMI traffic this file can produce is
MAX_SEQUENCE and AUTO_SEQUENCE below.

Rules (fleet brain build spec, section 7.1):
* MAX = WMI 0x10 keepalive, 0x2E with six 0xE0 bytes, 0x27 = 1; re-sent every 2 s
  while held. AUTO = 0x27 = 0, then 0x2E 00 00, sent once; then the service is
  hands-off (no keepalive in auto, and no EC write ever).
* MAX is a lease of 1-240 minutes. It reverts to AUTO at expiry, on SIGTERM,
  SIGINT or SIGHUP, on any unhandled error, and when an omenfan TUI starts. The
  start-up path sends AUTO before anything is served, so a crash cannot leave MAX
  behind (systemd restarts the service).
* Every change is read back from the EC - live duty 0x130-0x135 and the RPMs - for
  up to 10 s. "verified" reports what was seen, never what was hoped.
* While an omenfan TUI controls the fans, "set" is refused and nothing is sent.
* Fan control only on board 8D2C; on any other board the EC is not even read.
* acpi_call (out of tree; loading it taints the kernel) is modprobed only when
  control is first needed, never at start-up.

The EC read and the WMI frame are vendored from omen-fan-control
(github.com/voidsstr/omen-fan-control, main @ dff9b13); every borrowed piece cites
its omenfan/<file>.py:<line>. Nothing is imported from that checkout: it is user
writable, and this runs as root.
"""

from __future__ import annotations

import argparse
import atexit
import datetime
import grp
import json
import logging
import mmap
import os
import re
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
import unicodedata

VERSION = "1.0.0"
log = logging.getLogger("retro-omen-fan")

SUPPORTED_BOARD = "8D2C"
BOARD_PATH = "/sys/class/dmi/id/board_name"
DEFAULT_SOCKET = "/run/retro-omen-fan/omen.sock"
DEFAULT_GROUP = "voidsstr"
GROUP_ENV = "RETRO_OMEN_FAN_GROUP"
SOCKET_ENV = "RETRO_OMEN_FAN_SOCKET"
HWMON_ROOT = "/sys/class/hwmon"
MODPROBE = ("/usr/sbin/modprobe", "/sbin/modprobe")

MAX_REQUEST = 4096            # bytes per request line, newline excluded
MAX_CLIENTS = 8
CLIENT_IDLE_S = 60.0
MIN_MINUTES, MAX_MINUTES, DEFAULT_MINUTES = 1, 240, 30
MAX_REQUESTED_BY = 80
MAX_REASON = 200
TICK_S = 0.5
RESEND_S = 2.0                # MAX re-send period (omenfan re-sends every 1 s, fan.py:261-264)
TUI_SCAN_S = 2.0
VERIFY_TIMEOUT_S = 10.0
VERIFY_INTERVAL_S = 0.5
MAX_DUTY = 95                 # EC live duty (0-100) at or above this = "at the MAX level"
RESEND_FAILURES_BEFORE_RELEASE = 3
WATCHDOG_PING_S = 5.0

# --------------------------------------------------------------------------
# Vendored from omen-fan-control (main @ dff9b13)
# --------------------------------------------------------------------------

# EC window: omenfan/ec.py:245-247 (ECMS_BASE, ECMS_SIZE).
ECMS_BASE = 0xFD500000
ECMS_SIZE = 0x400
# Board 8D2C: omenfan/ec.py:156-164 - six fans, RPM big-endian 16-bit at
# 0x120-0x12B, live output duty (0-100) at 0x130-0x135, labels ec.py:161-162.
# The temperatures are omenfan's GENERIC desktop map (ec.py:22-25) and the
# heartbeat ec.py:48: their meaning on 8D2C is unverified. omenfan's perf-mode
# byte 0x133 (ec.py:46) is Front 2's duty on this board, so no perf mode is read.
EC_TEMPS = (("cpu", 0x100), ("board", 0x102), ("vrm", 0x104),
            ("dimm1", 0x106), ("dimm2", 0x108), ("dimm3", 0x10A), ("dimm4", 0x10C))
EC_FANS = (("Rear 1", 0x120, 0x130), ("Rear 2", 0x122, 0x131), ("Front 1", 0x124, 0x132),
           ("Front 2", 0x126, 0x133), ("Front 3", 0x128, 0x134), ("Fan 6", 0x12A, 0x135))
EC_HEARTBEAT = 0x0FF
EC_NOTE = ("fan RPM and duty are the 8D2C map; the board/VRM/DIMM temperature addresses are "
           "omenfan's generic desktop map and unverified here")

# HP BIOS WMI through acpi_call: omenfan/wmi.py:7-9 (path, "SECU" signature,
# gaming command type), :12/:18/:21 (command ids), :39-51 (frame and call line).
ACPI_CALL = "/proc/acpi/call"
WMI_METHOD = r"\_SB.WMID.WMAA"
WMI_SIGN = 0x55434553
WMI_COMD = 0x20008
CMD_KEEPALIVE = 0x10          # CMD_FAN_COUNT, sent as the keepalive (wmi.py:79-84)
CMD_FAN_MAX = 0x27            # uint32 1/0 (wmi.py:99-102)
CMD_FAN_SET = 0x2E            # 2-byte or 6-byte payload (wmi.py:54-76)

# The ONLY two command sequences this service can send.
# MAX: apply_max() on a desktop, omenfan/fan.py:141-152 (6 x 0xE0 per commit 187e762:
# a single 0x00 inside a 6-byte payload makes the 8D2C firmware drop the command).
MAX_SEQUENCE = ((CMD_KEEPALIVE, b"\x00\x00\x00\x00"),
                (CMD_FAN_SET, b"\xE0" * 6),
                (CMD_FAN_MAX, struct.pack("<I", 1)))
# AUTO: cleanup() on a desktop, omenfan/fan.py:284-292 (_release_wmi_max, then 2-byte 00 00).
AUTO_SEQUENCE = ((CMD_FAN_MAX, struct.pack("<I", 0)),
                 (CMD_FAN_SET, b"\x00\x00"))


def wmi_frame(cmd: int, data: bytes) -> bytes:
    """The WMAA input buffer: omenfan/wmi.py:45."""
    return struct.pack("<IIII", WMI_SIGN, WMI_COMD, cmd, len(data)) + data


def acpi_call_line(frame: bytes, method: str = WMI_METHOD) -> str:
    """What is written to /proc/acpi/call: omenfan/wmi.py:47."""
    return f"{method} 0 0x03 b{frame.hex()}"


def bios_return_code(reply):
    """acpi_call prints a Buffer as "{0x53, 0x45, ...}" (acpi_call.c:61-78); the
    kernel's hp-wmi reads the second u32 as the BIOS return code, 0 = ok. None if
    the reply is not such a buffer."""
    if not isinstance(reply, str) or not reply.startswith("{"):
        return None
    try:
        vals = [int(x, 16) for x in reply.strip("{}").split(",") if x.strip()]
    except ValueError:
        return None
    if len(vals) < 8 or any(v > 0xFF for v in vals[:8]):
        return None
    return int.from_bytes(bytes(vals[4:8]), "little")


class WmiError(Exception):
    """A WMI call did not reach the firmware (or ACPI rejected it)."""


class AcpiCallWmi:
    """WMI transport through acpi_call. omenfan/wmi.py:39-51, except that failures
    RAISE instead of being swallowed (wmi.py:50-51, :75-76 hid them). The caller
    serializes: acpi_call keeps one unlocked global result buffer
    (acpi_call.c:36), so the Controller makes every call under one lock."""

    def __init__(self, path=ACPI_CALL, method=WMI_METHOD, modprobe=MODPROBE):
        self.path = path
        self.method = method
        self.modprobe = modprobe

    def present(self) -> bool:
        return os.path.exists(self.path)

    def load(self):
        """modprobe acpi_call. Returns None on success, else the reason."""
        exe = next((p for p in self.modprobe if os.path.exists(p)), None)
        if exe is None:
            return "modprobe not found"
        try:
            r = subprocess.run([exe, "acpi_call"], capture_output=True, text=True, timeout=20,
                               env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
        except (OSError, subprocess.SubprocessError) as e:
            return f"modprobe acpi_call: {e}"
        for _ in range(20):
            if self.present():
                return None
            time.sleep(0.1)
        why = (r.stderr or r.stdout or "").strip().splitlines()
        return f"modprobe acpi_call exited {r.returncode}" + (f": {why[0][:200]}" if why else "")

    def call(self, cmd: int, data: bytes) -> str:
        line = acpi_call_line(wmi_frame(cmd, data), self.method).encode("ascii")
        try:
            fd = os.open(self.path, os.O_WRONLY)
            try:
                if os.write(fd, line) != len(line):
                    raise WmiError("short write to " + self.path)
            finally:
                os.close(fd)
            fd = os.open(self.path, os.O_RDONLY)
            try:
                out = b""
                while len(out) < 8192:
                    chunk = os.read(fd, 1024)
                    if not chunk:
                        break
                    out += chunk
            finally:
                os.close(fd)
        except OSError as e:
            raise WmiError(f"{self.path}: {e.strerror or e}") from e
        reply = out.replace(b"\x00", b"").decode("ascii", "replace").strip()
        if reply.startswith("Error"):
            raise WmiError(f"ACPI {reply[:120]}")
        return reply


class DevMemEC:
    """Read-only EC window: an mmap of /dev/mem at ECMS_BASE. omenfan/ec.py:250-284
    (ECAccess.open with writable=False, read, read16_be). There is no write path."""

    def __init__(self, base=ECMS_BASE, size=ECMS_SIZE, dev="/dev/mem"):
        self.base, self.size, self.dev = base, size, dev
        self._mm = None

    def read(self, offset: int) -> int:
        if not 0 <= offset < self.size:
            raise ValueError(f"EC offset 0x{offset:X} outside the window")
        if self._mm is None:
            fd = os.open(self.dev, os.O_RDONLY)
            try:
                self._mm = mmap.mmap(fd, self.size, mmap.MAP_SHARED, mmap.PROT_READ,
                                     offset=self.base)
            finally:
                os.close(fd)
        return self._mm[offset]

    def close(self):
        if self._mm is not None:
            self._mm.close()
            self._mm = None


def read_ec(ec) -> dict:
    """One read of every register this service reports (omenfan/sensors.py:598-627,
    8D2C subset). RPM is big-endian, as omenfan's read16_be (ec.py:283-284)."""
    return {
        "temps": {name: ec.read(off) for name, off in EC_TEMPS},
        "fans": [{"name": name, "rpm": (ec.read(rpm) << 8) | ec.read(rpm + 1), "duty": ec.read(duty)}
                 for name, rpm, duty in EC_FANS],
        "heartbeat": ec.read(EC_HEARTBEAT),
    }


# --------------------------------------------------------------------------
# Host facts (read-only)
# --------------------------------------------------------------------------

def read_board(path=BOARD_PATH) -> str:
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def read_fan_max_latch(root=HWMON_ROOT):
    """The firmware's fan-max flag (the state WMI 0x27 sets), read through the
    in-tree hp-wmi driver: its pwm1_enable reads 0 when fan-max is on and 2 when
    off. True / False, or None when there is no such reading."""
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return None
    for d in names:
        try:
            with open(os.path.join(root, d, "name")) as f:
                if f.read().strip() != "hp":
                    continue
            with open(os.path.join(root, d, "pwm1_enable")) as f:
                value = f.read().strip()
        except OSError:
            continue
        return {"0": True, "2": False}.get(value)
    return None


_LAUNCHERS = {"sudo", "doas", "pkexec", "run0"}
# launcher options whose value is the next token (sudo -u root, run0 --unit x ...)
_LAUNCHER_VALUE_OPTS = {"-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-T", "-U",
                        "--user", "--group", "--chdir", "--unit", "--prompt", "--host",
                        "--close-from", "--role", "--type", "--command-timeout", "--other-user"}
_SHELLS = {"sh", "bash", "dash", "zsh", "ksh"}
_DIRECT = {"omenfan.pyz", "omenfan-wrapper"}
_SCRIPTS = _DIRECT | {"omenfan"}       # what an interpreter runs, or a launcher starts
_MODULES = {"omenfan", "omenfan.__main__"}
_HANDS_OFF = {"--monitor-only", "--version", "-h", "--help"}
_ENV_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.S)


def _argv_name(token) -> str:
    """A token's basename, or "" for one with whitespace in it (a `bash -c`
    command string is not a program, whatever it mentions)."""
    return "" if any(c.isspace() for c in token) else os.path.basename(token)


def _python_target(rest):
    """('module', name), ('script', path) or (None, None) for a python argv tail."""
    i = 0
    while i < len(rest):
        t = rest[i]
        if t == "--":
            i += 1
            break
        if t.startswith("--"):
            i += 2 if t == "--check-hash-based-pycs" else 1
            continue
        if t.startswith("-") and len(t) > 1:
            body, skip = t[1:], 1
            for j, ch in enumerate(body):
                if ch == "c":                     # -c <command>: no script at all
                    return None, None
                if ch == "m":
                    mod = body[j + 1:] or (rest[i + 1] if i + 1 < len(rest) else "")
                    return "module", mod
                if ch in "WX":                    # -W/-X take the rest, or the next token
                    if j == len(body) - 1:
                        skip = 2
                    break
            i += skip
            continue
        return "script", t
    return ("script", rest[i]) if i < len(rest) else (None, None)


def _shell_script(rest):
    """The script a sh/bash argv tail runs, or None (`-c` runs a string)."""
    i = 0
    while i < len(rest):
        t = rest[i]
        if t == "--":
            i += 1
            break
        if t in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
            i += 2
            continue
        if t[:1] in ("-", "+") and len(t) > 1:
            if not t.startswith("--") and "c" in t[1:]:
                return None
            i += 1
            continue
        return t
    return rest[i] if i < len(rest) else None


def omenfan_match(argv) -> int:
    """0 = not an omenfan that can drive fans; 1 = an omenfan process;
    2 = a launcher (sudo omenfan) - the TUI is running or about to.

    Only the PROGRAM a process runs counts (2026-11-30 review): argv[0]; the
    script or `-m` module of a python interpreter; the script of a sh/bash; or
    the command a launcher (sudo, doas, pkexec, run0; `env` is looked through)
    starts. A name anywhere else is an argument - `vim omenfan-wrapper`, `less
    omenfan.pyz`, `python3 -m zipapp omenfan -o omenfan.pyz`, `git commit -m
    omenfan` - and must not veto fan control. Covers python3 .../omenfan.pyz,
    omenfan-wrapper, python3 -m omenfan, python3 .../omenfan (the ~/.local/bin
    symlink and `make install` copy), /bin/sh /usr/local/bin/omenfan and sudo
    omenfan. --monitor-only never writes WMI or the EC, so it is ignored."""
    toks = [t for t in argv if t]
    if not toks or any(t in _HANDS_OFF for t in toks):
        return 0
    i, launched = 0, False
    while i < len(toks) and _argv_name(toks[i]) in (_LAUNCHERS | {"env"}):
        launched = launched or _argv_name(toks[i]) in _LAUNCHERS
        i += 1
        while i < len(toks) and (toks[i].startswith("-") or _ENV_ASSIGN.fullmatch(toks[i])):
            if toks[i] == "--":
                i += 1
                break
            i += 2 if toks[i] in _LAUNCHER_VALUE_OPTS else 1
    if i >= len(toks):
        return 0
    prog, rest = _argv_name(toks[i]), toks[i + 1:]
    if prog in _SCRIPTS:
        hit = True
    elif prog.startswith("python"):
        kind, target = _python_target(rest)
        hit = (kind == "module" and target in _MODULES) or \
            (kind == "script" and _argv_name(target) in _SCRIPTS)
    elif prog in _SHELLS:
        script = _shell_script(rest)
        hit = script is not None and _argv_name(script) in _SCRIPTS
    else:
        hit = False
    if not hit:
        return 0
    return 2 if launched else 1


def effective_uid(proc, pid):
    """The effective uid from /proc/<pid>/status (the 2nd field of its Uid:
    line), or None when the file cannot be read (the process is gone).

    Not stat(/proc/<pid>).st_uid: a process that sets PR_SET_DUMPABLE=0 shows
    as root there. A status file with no readable Uid line counts as root, so
    a parse failure can only ever refuse control, never allow it."""
    try:
        with open(f"{proc}/{pid}/status", "rb") as f:
            text = f.read(8192).decode("ascii", "replace")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("Uid:"):
            parts = line.split()
            try:
                return int(parts[2])
            except (IndexError, ValueError):
                break
    return 0


def tty_name(tty_nr: int) -> str:
    """/proc/<pid>/stat tty_nr -> "pts/7", "tty2", ..."""
    if tty_nr <= 0:
        return "no tty"
    major = (tty_nr >> 8) & 0xFFF
    minor = (tty_nr & 0xFF) | ((tty_nr >> 12) & 0xFFF00)
    if 136 <= major <= 143:
        return f"pts/{(major - 136) * 256 + minor}"
    if major == 4:
        return f"tty{minor}" if minor < 64 else f"ttyS{minor - 64}"
    return f"tty {major}:{minor}"


def scan_omenfan(proc="/proc", self_pid=None) -> list:
    """Every running omenfan that may be driving the fans, controllers first.

    Only processes whose EFFECTIVE uid is root count: an omenfan that is not
    root cannot open /proc/acpi/call (root:root 0660) or /dev/mem, so it is
    monitor-only by construction - and counting one let any local account
    (the ollama user, a container process, `exec -a omenfan.pyz sleep
    infinity`) veto fan control and cancel a MAX lease within seconds.
    sudo/doas/pkexec run with euid 0, so `sudo omenfan` still counts."""
    found = []
    try:
        pids = [p for p in os.listdir(proc) if p.isdigit()]
    except OSError as e:
        raise RuntimeError(f"cannot list {proc}: {e}") from e
    for pid in pids:
        if self_pid is not None and int(pid) == self_pid:
            continue
        try:
            with open(f"{proc}/{pid}/cmdline", "rb") as f:
                raw = f.read(16384)
        except OSError:
            continue                       # gone, or a kernel thread
        if b"omenfan" not in raw:
            continue
        argv = [a.decode("utf-8", "replace") for a in raw.split(b"\x00")]
        kind = omenfan_match(argv)
        if not kind or any("omen_fan_service" in a for a in argv):
            continue
        if effective_uid(proc, pid) != 0:
            continue                       # gone, or not root: cannot drive the fans
        tty = "?"
        try:
            with open(f"{proc}/{pid}/stat", "rb") as f:
                fields = f.read().rsplit(b")", 1)[1].split()
            tty = tty_name(int(fields[4]))  # field 7, counted after "(comm)"
        except (OSError, IndexError, ValueError):
            pass
        found.append({"pid": int(pid), "tty": tty, "kind": kind,
                      "cmd": " ".join(a for a in argv if a)[:160]})
    found.sort(key=lambda p: (p["kind"], p["pid"]))
    return found


def describe_tui(procs) -> str:
    if not procs:
        return ""
    p = procs[0]
    text = f"pid {p['pid']} on {p['tty']}"
    return text + (f" (+{len(procs) - 1} more)" if len(procs) > 1 else "")


def unsafe_path_reason(path, lstat=os.lstat):
    """Why running PATH as root would run code a non-root user can change, else
    None: the file and every directory above it must be root-owned, not group- or
    world-writable, and not a symlink."""
    p = os.path.abspath(path)
    chain = [p]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    for comp in chain:
        try:
            st = lstat(comp)
        except OSError as e:
            return f"{comp}: {e.strerror or e}"
        if stat.S_ISLNK(st.st_mode):
            return f"{comp} is a symlink"
        if st.st_uid != 0:
            return f"{comp} is owned by uid {st.st_uid}, not root"
        if st.st_mode & 0o022:
            return f"{comp} is group- or world-writable (mode {stat.S_IMODE(st.st_mode):04o})"
    return None


def iso(ts):
    if ts is None:
        return None
    return datetime.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


# --------------------------------------------------------------------------
# Verification: the one rule, as a pure function
# --------------------------------------------------------------------------

def _duties(snap):
    return [f["duty"] for f in snap["fans"]]


def _rpms(snap):
    return [f["rpm"] for f in snap["fans"]]


def judge(target, before, after, fan_max):
    """(ok, why) for one EC read-back after a change to TARGET ("auto"/"max").

    MAX: every live duty >= MAX_DUTY, and - unless the fans were already at MAX
    before the change - the total RPM rose. AUTO: the firmware's fan-max flag is
    not on, and the duties left the MAX level (at least one channel below it)."""
    duties = _duties(after)
    if target == "max":
        low = [f"{f['name']} {f['duty']}" for f in after["fans"] if f["duty"] < MAX_DUTY]
        if low:
            return False, (f"{len(low)} of {len(duties)} channels below {MAX_DUTY}% duty "
                           f"({', '.join(low)})")
        if before is None:
            return True, f"all {len(duties)} channels at >= {MAX_DUTY}% duty (no reading from before)"
        if all(d >= MAX_DUTY for d in _duties(before)):
            return True, f"all {len(duties)} channels at >= {MAX_DUTY}% duty (already at MAX before)"
        rb, ra = sum(_rpms(before)), sum(_rpms(after))
        if ra <= rb:
            return False, (f"all channels read >= {MAX_DUTY}% duty but the total RPM has not "
                           f"risen ({rb} -> {ra})")
        return True, f"all {len(duties)} channels at >= {MAX_DUTY}% duty, total RPM {rb} -> {ra}"
    if fan_max is True:
        return False, "the firmware's fan-max (WMI 0x27) still reads ON (hp-wmi pwm1_enable=0)"
    below = sum(1 for d in duties if d < MAX_DUTY)
    if not below:
        return False, f"all {len(duties)} channels still at >= {MAX_DUTY}% duty"
    return True, f"{below} of {len(duties)} channels below the MAX level ({MAX_DUTY}% duty)"


def describe_readback(before, after, fan_max, heartbeats) -> str:
    """HEARTBEATS: every EC heartbeat byte read, before the change included."""
    def fmt(snap, key):
        return "?" if snap is None else str([f[key] for f in snap["fans"]])
    latch = {True: "on", False: "off", None: "unknown"}[fan_max]
    if len(heartbeats) < 2:
        beat = "read once"
    else:
        beat = "moving" if len(set(heartbeats)) > 1 else "static (the EC may not be live)"
    return (f"duty {fmt(before, 'duty')} -> {fmt(after, 'duty')}; "
            f"rpm {fmt(before, 'rpm')} -> {fmt(after, 'rpm')}; "
            f"firmware fan-max {latch}; EC heartbeat {beat}")


# --------------------------------------------------------------------------
# The controller: all state, every WMI call, under one lock
# --------------------------------------------------------------------------

def _err(code, detail):
    return {"error": code, "detail": detail}


class Controller:
    """Owns the fan state. Lock order: _set_lock -> _lock -> _ec_lock."""

    def __init__(self, board, ec, wmi, *, scan=None, latch=read_fan_max_latch,
                 clock=time.monotonic, wall=time.time, sleep=time.sleep, spawn=None,
                 verify_timeout=VERIFY_TIMEOUT_S, verify_interval=VERIFY_INTERVAL_S,
                 resend_s=RESEND_S, tui_scan_s=TUI_SCAN_S):
        self.board = board or "unknown"
        self.supported = board == SUPPORTED_BOARD
        self.ec, self.wmi = ec, wmi
        self._scan = scan or (lambda: scan_omenfan(self_pid=os.getpid()))
        self._latch = latch
        self._clock, self._wall, self._sleep = clock, wall, sleep
        self._spawn = spawn or (lambda fn: threading.Thread(target=fn, name="verify",
                                                            daemon=True).start())
        self.verify_timeout, self.verify_interval = verify_timeout, verify_interval
        self.resend_s, self.tui_scan_s = resend_s, tui_scan_s
        self._lock = threading.RLock()     # THE lock: control state and every WMI call
        self._set_lock = threading.Lock()  # one change (apply + read-back) at a time
        self._ec_lock = threading.Lock()
        self.mode = "auto"
        self.requested_by = "service start"
        self.reason = ""
        self.since = wall()
        self.verified = {"ok": None, "detail": "no fan command sent since the service started"}
        self.last_error = None
        self._lease_deadline = None        # monotonic
        self._lease_until = None           # wall clock, for display
        self._lease_minutes = None
        self._pending = None               # None | "ours" | "startup": an AUTO still owed
        self._last_send = None
        self._last_attempt = None
        self._resend_failures = 0
        self._tui, self._tui_at = [], None
        self._tui_logged = False
        self._gen = 0
        self._started = clock()
        self.stopping = False              # set before the shutdown failsafe: no new MAX

    # ---- reads ---------------------------------------------------------
    def ec_snapshot(self):
        """(snapshot, None) or (None, reason). Never raises; a failed read closes
        the window so the next one reopens it (omenfan disabled a sensor for good
        after 3 failures, sensors.py:214-226)."""
        if not self.supported:
            return None, f"board {self.board}: EC map unknown, not read"
        with self._ec_lock:
            try:
                return read_ec(self.ec), None
            except Exception as e:  # noqa: BLE001 - reported, never fatal
                try:
                    self.ec.close()
                except Exception:  # noqa: BLE001
                    pass
                return None, f"{type(e).__name__}: {e}"

    def _read_latch(self):
        try:
            return self._latch()
        except Exception:  # noqa: BLE001 - an unknown latch is reported as unknown
            return None

    def _scan_tui(self, force=False):
        """Running omenfan controllers. A scan that FAILS counts as one running:
        an unknown answer must never let the service drive the fans."""
        with self._lock:
            now = self._clock()
            if force or self._tui_at is None or now - self._tui_at >= self.tui_scan_s:
                try:
                    self._tui = list(self._scan())
                except Exception as e:  # noqa: BLE001
                    log.error("omenfan process scan failed: %s", e)
                    self._tui = [{"pid": 0, "tty": "?", "kind": 1, "cmd": f"scan failed: {e}"}]
                self._tui_at = now
            return list(self._tui)

    def _note_error(self, msg):
        self.last_error = f"{iso(self._wall())} {msg}"
        log.error("%s", msg)

    # ---- WMI (caller holds self._lock) ----------------------------------
    def _send(self, seq):
        rcs = []
        for cmd, data in seq:
            rcs.append((cmd, bios_return_code(self.wmi.call(cmd, data))))
        self._last_send = self._clock()
        return rcs

    # ---- start-up --------------------------------------------------------
    def startup(self):
        """AUTO before anything is served, so a crashed instance cannot leave MAX
        behind. If acpi_call is not loaded, no fan command of this service can be
        in force (it never unloads the module), so nothing is sent and the module
        stays unloaded. While an omenfan TUI is in control the AUTO waits for it
        to quit."""
        if not self.supported:
            self.reason = f"fan control is disabled on board {self.board}"
            self.verified = {"ok": None, "detail": self.reason}
            log.warning("board %r is not %s: fan control disabled and the EC is not read",
                        self.board, SUPPORTED_BOARD)
            return
        if not self.wmi.present():
            self.reason = ("start-up: acpi_call is not loaded, so no fan command of this "
                           "service can be in force; nothing sent")
            log.info("%s", self.reason)
            return
        with self._lock:
            self.reason = "start-up: hand the fans to BIOS auto"
            self._pending = "startup"
            self._deliver_pending()

    def _deliver_pending(self):
        """Send an owed AUTO (caller holds self._lock). "ours" undoes a MAX this
        service held and goes out even if an omenfan TUI has started; "startup"
        is of unknown origin and waits until no TUI is in control."""
        kind = self._pending
        if kind is None:
            return
        self._last_attempt = self._clock()
        if kind == "startup":
            tui = self._scan_tui(force=True)
            if tui:
                if not self._tui_logged:
                    log.warning("start-up AUTO deferred: the omenfan TUI is in control (%s)",
                                describe_tui(tui))
                    self._tui_logged = True
                return
            self._tui_logged = False
        if not self.wmi.present():
            if kind == "startup":
                self._pending = None   # module unloaded since: nothing of ours in force
            else:
                self._note_error("AUTO owed but acpi_call is gone; retrying every "
                                 f"{self.resend_s:g} s")
            return
        before, _ = self.ec_snapshot()
        try:
            rcs = self._send(AUTO_SEQUENCE)
        except WmiError as e:
            self._note_error(f"AUTO not delivered ({e}); retrying every {self.resend_s:g} s")
            return
        self._pending = None
        self._gen += 1
        gen = self._gen
        self.verified = {"ok": None, "detail": "verifying the AUTO read-back"}
        log.warning("AUTO sent (%s: %s)", self.requested_by, self.reason)
        self._spawn(lambda: self._verify_into(gen, "auto", before, rcs))

    def _verify_into(self, gen, target, before, rcs):
        result = self._verify(target, before, rcs)
        with self._lock:
            if gen == self._gen:
                self.verified = result
        log.info("verified %s: ok=%s - %s", target.upper(), result["ok"], result["detail"])

    # ---- the hold loop ---------------------------------------------------
    def tick(self):
        """Called every TICK_S by the control thread: keep MAX alive, end it at
        lease expiry or when an omenfan TUI starts, deliver an owed AUTO."""
        with self._lock:
            if self.stopping:
                return
            now = self._clock()
            if self.mode == "max":
                if now >= self._lease_deadline:
                    self._release_max("lease", f"the {self._lease_minutes}-minute MAX lease expired")
                else:
                    tui = self._scan_tui()
                    if tui:
                        self._release_max("omenfan TUI", f"the omenfan TUI started "
                                          f"({describe_tui(tui)}); MAX released, the TUI is in control")
                    elif self._last_send is None or now - self._last_send >= self.resend_s:
                        try:
                            self._send(MAX_SEQUENCE)
                            self._resend_failures = 0
                        except WmiError as e:
                            self._last_send = now          # keep the 2 s cadence
                            self._resend_failures += 1
                            self._note_error(f"MAX re-send failed ({e})")
                            if self._resend_failures >= RESEND_FAILURES_BEFORE_RELEASE:
                                self._release_max("service", "MAX re-sends kept failing; fans "
                                                  "handed back to BIOS auto")
            if self._pending and (self._last_attempt is None
                                  or now - self._last_attempt >= self.resend_s):
                self._deliver_pending()

    def _release_max(self, by, reason):
        """End a MAX this service holds: AUTO now (caller holds self._lock)."""
        self.mode = "auto"
        self.requested_by, self.reason, self.since = by, reason, self._wall()
        self._lease_deadline = self._lease_until = self._lease_minutes = None
        self._pending = "ours"
        self._last_attempt = None
        log.warning("releasing MAX: %s", reason)
        self._deliver_pending()

    # ---- requests --------------------------------------------------------
    def request_set(self, mode, minutes, requested_by, reason, peer=""):
        if not self.supported:
            return _err("unsupported_board", f"board {self.board}: fan control is only enabled "
                        f"on {SUPPORTED_BOARD}")
        if not self._set_lock.acquire(blocking=False):
            return _err("busy", "another fan change is being applied and verified; ask again "
                        "in a few seconds")
        try:
            tui = self._scan_tui(force=True)
            if tui:
                log.warning("set %s by %r refused: the omenfan TUI is in control (%s); nothing sent",
                            mode, requested_by, describe_tui(tui))
                return _err("omenfan_tui_running", describe_tui(tui))
            if not self.wmi.present() and mode == "auto" and self.mode != "max" \
                    and self._pending is None:
                idle = self._nothing_to_undo()
                if idle is not None:
                    with self._lock:
                        self._gen += 1             # a stale verify thread must not overwrite it
                        self.verified = {"ok": True, "detail": idle}
                    log.warning("set auto requested_by=%r reason=%r peer=%s -> %s",
                                requested_by, reason, peer or "-", idle)
                    return self.status()
            if not self.wmi.present():
                log.warning("loading acpi_call (first fan control since start; it is an "
                            "out-of-tree module and taints the kernel)")
                problem = self.wmi.load()
                if problem:
                    self._note_error(f"acpi_call unavailable: {problem}")
                    return _err("wmi_unavailable", problem)
                log.warning("acpi_call loaded")
            if mode == "max":
                minutes = minutes or DEFAULT_MINUTES
            before, _ = self.ec_snapshot()
            with self._lock:
                if self.stopping:
                    return _err("stopping", "the fan service is shutting down; nothing sent")
                try:
                    rcs = self._send(MAX_SEQUENCE if mode == "max" else AUTO_SEQUENCE)
                except WmiError as e:
                    # never leave a half-applied MAX: owe an AUTO, delivered by the hold loop
                    self.mode = "auto"
                    self.requested_by, self.since = "service", self._wall()
                    self.reason = f"{mode.upper()} requested by {requested_by} failed: {e}"
                    self._lease_deadline = self._lease_until = self._lease_minutes = None
                    self._pending = "ours"
                    self._last_attempt = self._clock()
                    self._note_error(f"set {mode} by {requested_by!r} failed: {e}")
                    return _err("wmi_failed", str(e))
                now, wall = self._clock(), self._wall()
                self.mode, self.requested_by, self.reason, self.since = mode, requested_by, reason, wall
                if mode == "max":
                    self._lease_minutes = minutes
                    self._lease_deadline = now + minutes * 60
                    self._lease_until = wall + minutes * 60
                else:
                    self._lease_deadline = self._lease_until = self._lease_minutes = None
                self._pending = None
                self._resend_failures = 0
                self.last_error = None
                self._gen += 1
                gen = self._gen
                self.verified = {"ok": None, "detail": f"verifying (up to {self.verify_timeout:g} s)"}
            result = self._verify(mode, before, rcs)
            with self._lock:
                if gen == self._gen:
                    self.verified = result
            log.warning("set %s%s requested_by=%r reason=%r peer=%s -> verified ok=%s: %s",
                        mode, f" for {minutes} min" if mode == "max" else "", requested_by,
                        reason, peer or "-", result["ok"], result["detail"])
            return self.status()
        finally:
            self._set_lock.release()

    def _nothing_to_undo(self):
        """Why an AUTO request needs nothing sent, or None when it might.

        With acpi_call not loaded no fan command of this service can be in
        force (it never unloads the module), so loading an out-of-tree module -
        which taints the kernel, a fact that matters when triaging the host's
        Xid 79 / MCE events - would buy a no-op. Only when the EC is READ and
        shows it: the firmware fan-max flag not on, and not every duty at the
        MAX level (fan-max could have been set some other way, e.g. hp-wmi's
        pwm1_enable). Anything unread or unknown answers None: load and send."""
        snap, _ = self.ec_snapshot()
        if snap is None:
            return None
        latch = self._read_latch()
        if latch is True or all(d >= MAX_DUTY for d in _duties(snap)):
            return None
        ok, why = judge("auto", None, snap, latch)
        if not ok:
            return None
        state = {True: "on", False: "off", None: "unknown"}[latch]
        return ("nothing to undo, nothing sent: acpi_call is not loaded, so no fan command of "
                f"this service is in force, and the fans are on the BIOS curve ({why}); "
                f"duty {_duties(snap)}; rpm {_rpms(snap)}; firmware fan-max {state}")

    def _verify(self, target, before, rcs):
        """Poll the EC for up to verify_timeout until judge() agrees. Never claims
        success without a read-back."""
        bad = [f"0x{c:02X}={rc}" for c, rc in rcs if rc not in (0, None)]
        rc_note = f"; BIOS return codes {', '.join(bad)}" if bad else ""
        deadline = self._clock() + self.verify_timeout
        beats = [before["heartbeat"]] if before is not None else []
        while True:
            after, problem = self.ec_snapshot()
            if after is None:
                return {"ok": False, "detail": f"cannot verify: EC not readable ({problem}){rc_note}"}
            beats.append(after["heartbeat"])
            latch = self._read_latch()
            ok, why = judge(target, before, after, latch)
            if ok or self._clock() >= deadline:
                head = "" if ok else f"not confirmed within {self.verify_timeout:g} s: "
                return {"ok": ok, "detail": f"{head}{why}; "
                                            f"{describe_readback(before, after, latch, beats)}{rc_note}"}
            self._sleep(self.verify_interval)

    # ---- failsafe --------------------------------------------------------
    def failsafe(self, why, verify=False) -> bool:
        """Hand a MAX this service holds (or an AUTO it owes) back to the BIOS.
        Idempotent and never raises: called on signals, at exit and on errors.
        If AUTO cannot be sent it stays owed, so the hold loop retries it - it
        never goes back to re-sending MAX."""
        got = self._lock.acquire(timeout=10)
        try:
            if self.mode != "max" and self._pending != "ours":
                return False
            if not got:
                log.error("failsafe: the control lock is stuck; sending AUTO without it")
            self.mode = "auto"
            self.requested_by, self.reason, self.since = "failsafe", why, self._wall()
            self._lease_deadline = self._lease_until = self._lease_minutes = None
            self._pending = "ours"
            before = self.ec_snapshot()[0] if verify else None
            try:
                rcs = self._send(AUTO_SEQUENCE)
            except Exception as e:  # noqa: BLE001
                self._last_attempt = self._clock()
                self._note_error(f"failsafe ({why}): AUTO not delivered ({e}); still owed")
                return False
            self._pending = None
            self._gen += 1
            gen = self._gen
            log.warning("failsafe (%s): AUTO sent - fans handed back to the BIOS", why)
            if verify:
                self.verified = {"ok": None, "detail": "verifying the failsafe AUTO"}
                self._spawn(lambda: self._verify_into(gen, "auto", before, rcs))
            else:
                self.verified = {"ok": None, "detail": f"AUTO sent by the failsafe ({why}); "
                                                       "not read back (the service was stopping)"}
            return True
        finally:
            if got:
                self._lock.release()

    def release_once(self, by, reason):
        """One guarded AUTO and its read-back, for --release (the service is not
        running). Never loads acpi_call; never acts while an omenfan TUI runs."""
        if not self.supported:
            return _err("unsupported_board", f"board {self.board}: nothing to release")
        if not self.wmi.present():
            return {"sent": False, "detail": "acpi_call is not loaded: no fan command of this "
                                             "service can be in force; nothing sent"}
        tui = self._scan_tui(force=True)
        if tui:
            return {"sent": False, "detail": f"the omenfan TUI is in control ({describe_tui(tui)}); "
                                             "nothing sent"}
        before, _ = self.ec_snapshot()
        with self._lock:
            try:
                rcs = self._send(AUTO_SEQUENCE)
            except WmiError as e:
                return _err("wmi_failed", str(e))
        log.warning("AUTO sent (%s: %s)", by, reason)
        return {"sent": True, "verified": self._verify("auto", before, rcs)}

    # ---- status ------------------------------------------------------------
    def status(self) -> dict:
        out = {"board": self.board}
        if self.supported:
            snap, problem = self.ec_snapshot()
            ec = snap or {"temps": {}, "fans": [], "heartbeat": None}
            ec.update(ok=snap is not None, error=problem, note=EC_NOTE)
            latch = self._read_latch()
        else:
            out["unsupported"] = (f"board {self.board} is not {SUPPORTED_BOARD}: no fan control, "
                                  "and the EC is not read")
            ec = {"ok": False, "error": out["unsupported"], "temps": {}, "fans": [], "heartbeat": None}
            latch = None
        out["ec"] = ec
        tui = self._scan_tui(force=True)
        with self._lock:
            now = self._clock()
            remaining = (max(0, int(self._lease_deadline - now))
                         if self._lease_deadline is not None else None)
            out["control"] = {
                "mode": self.mode,
                "requested_by": self.requested_by,
                "reason": self.reason,
                "since": iso(self.since),
                "lease_expires": iso(self._lease_until),
                "lease_remaining_s": remaining,
                "verified": dict(self.verified),
                "tui_running": bool(tui),
                "tui": describe_tui(tui) or None,
                "last_error": self.last_error,
                "available": self.supported,
                "auto_owed": self._pending is not None,
                "firmware_fan_max": latch,
                "acpi_call_loaded": self.wmi.present(),
            }
            out["service"] = {"version": VERSION, "uptime_s": int(now - self._started),
                              "pid": os.getpid()}
        return out


# --------------------------------------------------------------------------
# Requests
# --------------------------------------------------------------------------

class RequestError(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code, self.detail = code, detail


_FIELDS = {"status": {"op"}, "set": {"op", "mode", "minutes", "requested_by", "reason"}}


def _no_duplicates(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key")
    return dict(pairs)


def _no_constant(name):
    raise ValueError(f"{name} is not allowed")


def _text_field(req, key, limit, required):
    value = req.get(key, "")
    if not isinstance(value, str):
        raise RequestError("bad_field", f"{key} must be a string")
    value = value.strip()
    if required and not value:
        raise RequestError("bad_field", f"{key} is required")
    if len(value) > limit:
        raise RequestError("bad_field", f"{key} is {len(value)} characters; the limit is {limit}")
    # no control/format characters and no line or paragraph separators: these
    # strings go to the journal, one line per change
    if any(unicodedata.category(c)[0] == "C" or unicodedata.category(c) in ("Zl", "Zp")
           for c in value):
        raise RequestError("bad_field", f"{key} contains control characters or line breaks")
    return value


def parse_request(line: bytes) -> dict:
    """Validate one request line. Returns a normalized request or raises
    RequestError. Unknown fields are refused, so nothing raw can ride along."""
    if len(line) > MAX_REQUEST:
        raise RequestError("request_too_large", f"a request is at most {MAX_REQUEST} bytes")
    try:
        text = line.decode("utf-8")
        req = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except UnicodeDecodeError:
        raise RequestError("bad_request", "the request is not UTF-8") from None
    except (ValueError, RecursionError) as e:
        raise RequestError("bad_request", f"the request is not valid JSON ({str(e)[:80]})") from None
    if not isinstance(req, dict):
        raise RequestError("bad_request", "the request must be a JSON object")
    op = req.get("op")
    if not isinstance(op, str) or op not in _FIELDS:
        raise RequestError("unknown_op", 'op must be "status" or "set"')
    extra = sorted(str(k)[:40] for k in set(req) - _FIELDS[op])
    if extra:
        raise RequestError("bad_field", f"unexpected field(s) for {op}: {', '.join(extra[:5])}")
    if op == "status":
        return {"op": "status"}
    mode = req.get("mode")
    if not isinstance(mode, str) or mode not in ("auto", "max"):
        raise RequestError("bad_field", 'mode must be "auto" or "max"')
    minutes = None
    if mode == "auto":
        if "minutes" in req:
            raise RequestError("bad_field", "minutes is only valid with mode max")
    else:
        minutes = req.get("minutes", DEFAULT_MINUTES)
        if type(minutes) is not int or not MIN_MINUTES <= minutes <= MAX_MINUTES:
            raise RequestError("bad_field", f"minutes must be a whole number from {MIN_MINUTES} "
                                            f"to {MAX_MINUTES}")
    return {"op": "set", "mode": mode, "minutes": minutes,
            "requested_by": _text_field(req, "requested_by", MAX_REQUESTED_BY, True),
            "reason": _text_field(req, "reason", MAX_REASON, False)}


def handle_line(ctl, line: bytes, peer="") -> dict:
    try:
        req = parse_request(line)
    except RequestError as e:
        return _err(e.code, e.detail)
    try:
        if req["op"] == "status":
            return ctl.status()
        return ctl.request_set(req["mode"], req["minutes"], req["requested_by"],
                               req["reason"], peer)
    except Exception:  # noqa: BLE001 - spec: any unhandled error reverts MAX to AUTO
        log.exception("unhandled error while handling a %s request", req["op"])
        ctl.failsafe(f"unhandled error while handling a {req['op']} request", verify=True)
        return _err("internal", "the fan service hit an internal error; MAX (if held) was "
                                "handed back to BIOS auto - see its journal")


# --------------------------------------------------------------------------
# Socket server
# --------------------------------------------------------------------------

def _peer(conn) -> str:
    try:
        pid, uid, gid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                            struct.calcsize("3i")))
        return f"uid={uid} pid={pid}"
    except (OSError, AttributeError, struct.error):
        return "?"


def _send_json(conn, obj):
    conn.sendall(json.dumps(obj, separators=(",", ":")).encode("utf-8") + b"\n")


class SocketServer:
    """Line-oriented JSON over a Unix stream socket: root:<group> 0660."""

    accept_retry_s = 0.5               # after a failed accept()
    accept_give_up = 20                # failed accept()s in a row before the service exits

    def __init__(self, ctl, path, gid=None, max_clients=MAX_CLIENTS, idle_s=CLIENT_IDLE_S):
        self.ctl, self.path, self.max_clients, self.idle_s = ctl, path, max_clients, idle_s
        self._active = 0
        self._count = threading.Lock()
        if os.path.lexists(path):
            if not stat.S_ISSOCK(os.lstat(path).st_mode):
                raise RuntimeError(f"{path} exists and is not a socket; refusing to replace it")
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                probe.settimeout(1.0)
                probe.connect(path)
                raise RuntimeError(f"another instance is already serving {path}")
            except OSError:
                os.unlink(path)            # stale socket of a dead instance
            finally:
                probe.close()
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o177)              # born 0600: nobody else connects before the chown
        try:
            self.sock.bind(path)
        finally:
            os.umask(old)
        if gid is not None:
            os.chown(path, 0, gid)
        os.chmod(path, 0o660)
        self.sock.listen(16)
        self.sock.settimeout(0.5)

    def serve(self, stop):
        failures = 0
        while not stop.is_set():
            try:
                conn, _ = self.sock.accept()
                failures = 0
            except socket.timeout:
                continue
            except OSError as e:
                if stop.is_set():
                    break
                # a transient error (EMFILE, ...) must not end the service - that
                # would end a MAX hold; a persistent one does, and systemd restarts it
                failures += 1
                log.error("accept failed (%s), %d in a row", e, failures)
                if failures >= self.accept_give_up:
                    raise
                stop.wait(self.accept_retry_s)
                continue
            with self._count:
                full = self._active >= self.max_clients
                if not full:
                    self._active += 1
            if full:
                try:
                    _send_json(conn, _err("busy", "too many connections"))
                except OSError:
                    pass
                conn.close()
                continue
            threading.Thread(target=self._client, args=(conn,), name="client", daemon=True).start()

    def _client(self, conn):
        try:
            conn.settimeout(self.idle_s)
            peer = _peer(conn)
            buf = b""
            while True:
                nl = buf.find(b"\n")
                if nl < 0:
                    if len(buf) > MAX_REQUEST:
                        _send_json(conn, _err("request_too_large",
                                              f"a request is at most {MAX_REQUEST} bytes"))
                        return
                    chunk = conn.recv(4096)
                    if not chunk:
                        if buf.strip():            # last request without a newline
                            _send_json(conn, handle_line(self.ctl, buf.strip(), peer))
                        return
                    buf += chunk
                    continue
                line, buf = buf[:nl].strip(), buf[nl + 1:]
                if line:
                    _send_json(conn, handle_line(self.ctl, line, peer))
        except (OSError, socket.timeout):
            pass
        finally:
            conn.close()
            with self._count:
                self._active -= 1

    def close(self):
        try:
            self.sock.close()
        finally:
            try:
                if os.path.exists(self.path) and stat.S_ISSOCK(os.lstat(self.path).st_mode):
                    os.unlink(self.path)
            except OSError:
                pass


# --------------------------------------------------------------------------
# systemd glue and the main loop
# --------------------------------------------------------------------------

def sd_notify(msg: str, env=None) -> bool:
    """Tell systemd READY / WATCHDOG / STOPPING (Type=notify, WatchdogSec)."""
    addr = (env if env is not None else os.environ).get("NOTIFY_SOCKET")
    if not addr:
        return False
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.connect(addr)
            s.sendall(msg.encode("utf-8"))
        return True
    except OSError:
        return False


class StopFlag(threading.Event):
    reason = ""


def install_signal_handlers(stop):
    def handler(signum, _frame):
        stop.reason = signal.Signals(signum).name
        stop.set()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, handler)


def control_loop(ctl, stop, tick_s=TICK_S, notify=sd_notify, clock=time.monotonic):
    """The hold loop. It also pings the systemd watchdog, so if it ever hangs
    systemd kills the service and the restart sends AUTO."""
    last_ping = None
    while not stop.wait(tick_s):
        try:
            ctl.tick()
        except Exception:  # noqa: BLE001 - spec: any unhandled error reverts MAX to AUTO
            log.exception("unhandled error in the control loop")
            with ctl._lock:
                ctl._note_error("unhandled error in the control loop (see the journal)")
            ctl.failsafe("unhandled error in the control loop", verify=True)
            stop.wait(RESEND_S)
        now = clock()
        if last_ping is None or now - last_ping >= WATCHDOG_PING_S:
            notify("WATCHDOG=1")
            last_ping = now


def run(ctl, make_server, stop, notify=sd_notify, tick_s=TICK_S) -> int:
    """Start-up AUTO, serve until stopped, then the failsafe. Every way out of
    here - a signal, an exception, a clean stop - passes the failsafe."""
    server = None
    rc = 0
    try:
        ctl.startup()                     # AUTO first, before anything is served
        server = make_server()
        threading.Thread(target=control_loop, args=(ctl, stop),
                         kwargs={"notify": notify, "tick_s": tick_s},
                         name="control", daemon=True).start()
        notify("READY=1")
        server.serve(stop)
    except Exception:  # noqa: BLE001
        log.exception("the service failed")
        rc = 1
    finally:
        why = stop.reason or ("error" if rc else "exit")
        stop.set()
        notify("STOPPING=1")
        ctl.stopping = True
        ctl.failsafe(f"service stopping ({why})")
        if server is not None:
            server.close()
        log.info("retro-omen-fan stopped (%s)", why)
    return rc


def run_service(args) -> int:
    board = read_board()
    ctl = Controller(board, DevMemEC(), AcpiCallWmi())
    stop = StopFlag()
    install_signal_handlers(stop)
    atexit.register(ctl.failsafe, "process exit")
    previous_hook = threading.excepthook

    def thread_hook(hook_args):
        previous_hook(hook_args)
        ctl.failsafe(f"unhandled error in thread {getattr(hook_args.thread, 'name', '?')}",
                     verify=True)
    threading.excepthook = thread_hook

    gid = None
    try:
        gid = grp.getgrnam(args.group).gr_gid
    except KeyError:
        log.error("group %r does not exist: the socket stays root-only until it does", args.group)
    log.info("retro-omen-fan %s starting: board %r, fan control %s, socket %s (group %s)",
             VERSION, board, "enabled" if ctl.supported else "DISABLED", args.socket, args.group)
    return run(ctl, lambda: SocketServer(ctl, args.socket, gid), stop)


# --------------------------------------------------------------------------
# CLI: the service, a read-only check, a guarded release, and a tiny client
# --------------------------------------------------------------------------

def client_request(req, path, timeout=45.0) -> dict:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(path)
        s.sendall(json.dumps(req).encode("utf-8") + b"\n")
        buf = b""
        while b"\n" not in buf and len(buf) < (1 << 20):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    return json.loads(buf.decode("utf-8"))


class _JournalFormatter(logging.Formatter):
    """Under systemd, prefix each line with its syslog priority (<3> error ...)."""
    PRI = {logging.CRITICAL: 2, logging.ERROR: 3, logging.WARNING: 4, logging.INFO: 6}

    def format(self, record):
        text = super().format(record)
        if not os.environ.get("JOURNAL_STREAM"):
            return text
        pri = self.PRI.get(record.levelno, 7)
        return "\n".join(f"<{pri}>{line}" for line in text.splitlines())


def _setup_logging():
    if not log.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(_JournalFormatter("%(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False


def _refuse_unsafe_root_run() -> bool:
    """As root, refuse to run code a non-root user could change (this file, its
    directories, or the interpreter)."""
    if os.geteuid() != 0:
        return False
    for path in (os.path.abspath(__file__), os.path.realpath(sys.executable)):
        why = unsafe_path_reason(path)
        if why:
            log.error("refusing to run as root: %s - install a root-owned copy with "
                      "install-omen-fan-service.sh", why)
            return True
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--socket", default=os.environ.get(SOCKET_ENV) or DEFAULT_SOCKET)
    ap.add_argument("--group", default=os.environ.get(GROUP_ENV) or DEFAULT_GROUP,
                    help="group allowed to use the socket (default: %(default)s)")
    what = ap.add_mutually_exclusive_group()
    what.add_argument("--check", action="store_true",
                      help="print the status this service would report, read-only; sends nothing")
    what.add_argument("--release", action="store_true",
                      help="send AUTO once, without the service (it must not be running); never "
                           "loads acpi_call, never acts while an omenfan TUI runs")
    what.add_argument("--status", action="store_true", help="client: ask the running service")
    what.add_argument("--set", choices=("auto", "max"), help="client: ask the service to change mode")
    ap.add_argument("--minutes", type=int, help="client --set max: lease in minutes (1-240)")
    ap.add_argument("--reason", default="", help="client --set: why")
    ap.add_argument("--requested-by", default="", help="client --set: who (default: user@host)")
    args = ap.parse_args(argv)
    _setup_logging()

    if args.status or args.set:
        req = {"op": "status"}
        if args.set:
            who = args.requested_by or f"{os.environ.get('USER') or os.getuid()}@{socket.gethostname()} (cli)"
            req = {"op": "set", "mode": args.set, "requested_by": who[:MAX_REQUESTED_BY],
                   "reason": args.reason}
            if args.set == "max" and args.minutes is not None:
                req["minutes"] = args.minutes
        try:
            reply = client_request(req, args.socket)
        except OSError as e:
            print(f"cannot reach the fan service at {args.socket}: {e.strerror or e}", file=sys.stderr)
            return 2
        except ValueError:
            print(f"the fan service at {args.socket} did not answer with JSON", file=sys.stderr)
            return 2
        print(json.dumps(reply, indent=2))
        return 1 if "error" in reply else 0

    if _refuse_unsafe_root_run():
        return 2
    if args.check:
        ctl = Controller(read_board(), DevMemEC(), AcpiCallWmi())
        st = ctl.status()
        st["check"] = {"note": "read-only check: nothing was sent", "euid": os.geteuid(),
                       "socket_present": os.path.exists(args.socket)}
        print(json.dumps(st, indent=2))
        return 0
    if args.release:
        if os.path.exists(args.socket):
            try:
                client_request({"op": "status"}, args.socket, timeout=3)
                print("the fan service is running: use --set auto instead", file=sys.stderr)
                return 1
            except (OSError, ValueError):
                pass
        ctl = Controller(read_board(), DevMemEC(), AcpiCallWmi())
        result = ctl.release_once("release", "--release (service not running)")
        print(json.dumps(result, indent=2))
        return 1 if "error" in result else 0
    return run_service(args)


if __name__ == "__main__":
    sys.exit(main())
