"""scripts/omen/omen_fan_service.py - the root owner of the OMEN 45L case-fan control.

Everything runs against fakes: an EC register file that a fake "firmware" moves
when the fake WMI transport is called, a fake /proc tree and temp sockets. No
test touches /dev/mem, /proc/acpi/call, sysfs, modprobe or systemd.
"""
import datetime
import grp
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import stat
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
OMEN = REPO / "scripts" / "omen"
INSTALLER = OMEN / "install-omen-fan-service.sh"


def _load():
    spec = importlib.util.spec_from_file_location("omen_fan_service", OMEN / "omen_fan_service.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


svc = _load()

MAX_CALLS = [(0x10, b"\x00\x00\x00\x00"), (0x2E, b"\xE0" * 6), (0x27, b"\x01\x00\x00\x00")]
AUTO_CALLS = [(0x27, b"\x00\x00\x00\x00"), (0x2E, b"\x00\x00")]
OK_REPLY = "{0x53, 0x45, 0x43, 0x55, 0x00, 0x00, 0x00, 0x00}"
TUI = {"pid": 4242, "tty": "pts/7", "kind": 1, "cmd": "/usr/bin/python3 /x/omenfan.pyz"}
FAN_NAMES = ["Rear 1", "Rear 2", "Front 1", "Front 2", "Front 3", "Fan 6"]


class FakeEC:
    """The 8D2C EC window as a register file. Its heartbeat ticks on every read."""

    def __init__(self, duty=20, rpm=800):
        self.regs = bytearray(0x400)
        self.fail = None
        self.reads = 0
        self.closed = 0
        for _, off in svc.EC_TEMPS:
            self.regs[off] = 40
        self.regs[0x100] = 52
        self.set_fans(duty, rpm)

    def set_fans(self, duty, rpm):
        duties = duty if isinstance(duty, (list, tuple)) else [duty] * 6
        rpms = rpm if isinstance(rpm, (list, tuple)) else [rpm] * 6
        for (_, r, d), du, rp in zip(svc.EC_FANS, duties, rpms):
            self.regs[d] = du
            self.regs[r], self.regs[r + 1] = rp >> 8, rp & 0xFF

    def read(self, off):
        if self.fail:
            raise self.fail
        self.reads += 1
        if off == svc.EC_HEARTBEAT:
            self.regs[off] = (self.regs[off] + 1) & 0xFF
        return self.regs[off]

    def close(self):
        self.closed += 1


FIRMWARES = []


class FakeFirmware:
    """The WMI transport, plus a firmware that moves the fake EC the way the 45L
    is reported to (commit 187e762): 6 x 0xE0 + fan-max -> every channel 100 %
    and spinning up; fan-max off + 00 00 -> back on the BIOS curve.

    It also records every call made by a thread that does NOT hold the
    controller's lock: acpi_call has one unlocked result buffer, so that is a bug
    on every path, and the autouse fixture below fails any test that sees one."""

    def __init__(self, ec, present=True, responsive=True):
        self.ec, self.is_present, self.responsive = ec, present, responsive
        self.calls, self.loads, self.load_error = [], 0, None
        self.fan_max = self.manual = False
        self.fail = []                 # per call, in order: an exception, or None = succeed
        self.inflight = self.max_inflight = 0
        self.lock_owned = None         # set by make(): the controller lock's _is_owned
        self.unlocked_calls = []
        FIRMWARES.append(self)

    def present(self):
        return self.is_present

    def load(self):
        self.loads += 1
        if self.load_error:
            return self.load_error
        self.is_present = True
        return None

    def call(self, cmd, data):
        if self.lock_owned is not None and not self.lock_owned():
            self.unlocked_calls.append((cmd, bytes(data), threading.current_thread().name))
        self.inflight += 1
        self.max_inflight = max(self.max_inflight, self.inflight)
        try:
            time.sleep(0.0003)         # widen any race the lock is there to close
            if self.fail:
                err = self.fail.pop(0)
                if err is not None:
                    raise err
            self.calls.append((cmd, bytes(data)))
            if cmd == 0x27:
                self.fan_max = bytes(data) == b"\x01\x00\x00\x00"
            if cmd == 0x2E:
                self.manual = bytes(data) == b"\xE0" * 6
            if self.responsive:
                if self.fan_max or self.manual:
                    self.ec.set_fans(100, 3000)
                else:
                    self.ec.set_fans(20, 800)
            return OK_REPLY
        finally:
            self.inflight -= 1


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, dt):
        self.t += dt


def make(board="8D2C", tui=None, present=True, responsive=True, real=False, **kw):
    ec = FakeEC()
    fw = FakeFirmware(ec, present=present, responsive=responsive)
    procs = [] if tui is None else tui
    if real:
        timing = dict(clock=time.monotonic, wall=time.time, sleep=time.sleep,
                      verify_timeout=2.0, verify_interval=0.01)
        clock = None
    else:
        clock = FakeClock()
        timing = dict(clock=clock, wall=lambda: 1_790_000_000 + clock.t, sleep=clock.sleep)
    timing.update(kw)
    ctl = svc.Controller(board, ec, fw, scan=lambda: list(procs), latch=lambda: fw.fan_max,
                         spawn=lambda fn: fn(), **timing)
    fw.lock_owned = ctl._lock._is_owned
    return SimpleNamespace(ctl=ctl, ec=ec, fw=fw, clock=clock, procs=procs)


@pytest.fixture(autouse=True)
def every_wmi_call_holds_the_lock():
    FIRMWARES.clear()
    yield
    for fw in FIRMWARES:
        assert fw.unlocked_calls == [], f"WMI calls made without the controller lock: {fw.unlocked_calls}"


def run_ticks(h, seconds, step=0.5):
    for _ in range(int(round(seconds / step))):
        h.clock.t += step
        h.ctl.tick()


@pytest.fixture
def short_tmp():
    # AF_UNIX paths max out at 108 bytes; pytest's tmp_path can be longer.
    d = tempfile.mkdtemp(prefix="omf", dir="/tmp")
    yield d
    shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------------------
# What goes on the wire: two fixed sequences, nothing from a client
# ---------------------------------------------------------------------------

def test_max_is_keepalive_then_six_E0_then_firmware_fan_max():
    h = make()
    r = h.ctl.request_set("max", 30, "web admin Perry", "render test", "uid=1000 pid=1")
    assert "error" not in r
    assert h.fw.calls == MAX_CALLS


def test_auto_is_fan_max_off_then_two_zero_bytes():
    h = make()
    h.ctl.request_set("max", 5, "a", "")
    h.fw.calls.clear()
    h.ctl.request_set("auto", None, "a", "")
    assert h.fw.calls == AUTO_CALLS
    # a single 0x00 inside a 6-byte 0x2E makes the 8D2C firmware drop the command
    for cmd, data in svc.MAX_SEQUENCE + svc.AUTO_SEQUENCE:
        assert not (cmd == 0x2E and len(data) == 6 and 0 in data)


def test_the_frame_and_call_line_are_omenfans():
    # omenfan/wmi.py:45-47, re-derived here independently
    frame = svc.wmi_frame(0x2E, b"\xE0" * 6)
    assert frame == struct.pack("<IIII", 0x55434553, 0x20008, 0x2E, 6) + b"\xE0" * 6
    assert frame.hex().startswith("53454355" "08000200" "2e000000" "06000000")
    assert svc.acpi_call_line(frame) == "\\_SB.WMID.WMAA 0 0x03 b" + frame.hex()


def test_the_real_transport_writes_exactly_that_line(tmp_path):
    proc_file = tmp_path / "call"
    proc_file.write_bytes(b"")
    reply = svc.AcpiCallWmi(path=str(proc_file)).call(0x27, b"\x01\x00\x00\x00")
    want = svc.acpi_call_line(svc.wmi_frame(0x27, b"\x01\x00\x00\x00"))
    assert proc_file.read_text() == want
    assert reply == want                       # a plain file reads back what was written


def test_the_real_transport_raises_instead_of_swallowing(tmp_path):
    with pytest.raises(svc.WmiError):
        svc.AcpiCallWmi(path=str(tmp_path / "absent")).call(0x10, b"\x00\x00\x00\x00")
    # acpi_call answers "Error: AE_..." when ACPI rejects a call; a method name that
    # starts with "Error" makes a plain file read back exactly such a line
    proc_file = tmp_path / "call"
    proc_file.write_bytes(b"")
    with pytest.raises(svc.WmiError, match="ACPI Error"):
        svc.AcpiCallWmi(path=str(proc_file), method="Error: AE_NOT_FOUND").call(0x10, b"\0\0\0\0")


@pytest.mark.parametrize("reply,rc", [
    ("{0x53, 0x45, 0x43, 0x55, 0x00, 0x00, 0x00, 0x00}", 0),
    ("{0x53, 0x45, 0x43, 0x55, 0x05, 0x00, 0x00, 0x00, 0x01}", 5),
    ("{0x53, 0x45,", None), ("0x0", None), ("", None), (None, None), ("{zz}", None),
])
def test_the_bios_return_code_is_read_from_the_reply(reply, rc):
    assert svc.bios_return_code(reply) == rc


def test_nothing_a_client_sends_ever_reaches_the_wire():
    h = make()
    hostile = [
        {"op": "set", "mode": "max", "requested_by": "x", "cmd": 0x29},
        {"op": "set", "mode": "max", "requested_by": "x", "data": "e0e0e0e0e0e0"},
        {"op": "set", "mode": "max", "requested_by": "x", "bytes": [255] * 6},
        {"op": "set", "mode": "max", "requested_by": "x", "payload": "00"},
        {"op": "set", "mode": "max", "requested_by": "x", "duty": 10},
        {"op": "raw", "cmd": 0x2E, "data": "00"},
        {"op": "set", "mode": "0x2E", "requested_by": "x"},
    ]
    for req in hostile:
        assert "error" in svc.handle_line(h.ctl, json.dumps(req).encode()), req
    assert h.fw.calls == []
    for req in ({"op": "set", "mode": "max", "minutes": 3, "requested_by": "x"},
                {"op": "set", "mode": "auto", "requested_by": "x"},
                {"op": "set", "mode": "max", "minutes": 1, "requested_by": "x"}):
        assert "error" not in svc.handle_line(h.ctl, json.dumps(req).encode())
    run_ticks(h, 70)                           # re-sends, then the lease ends
    assert h.fw.calls
    assert set(h.fw.calls) <= set(svc.MAX_SEQUENCE) | set(svc.AUTO_SEQUENCE)


# ---------------------------------------------------------------------------
# Holding MAX, the lease, and hands-off AUTO
# ---------------------------------------------------------------------------

def test_max_is_re_sent_every_2_s_and_auto_is_hands_off():
    h = make()
    h.ctl.request_set("max", 30, "a", "")
    sends = []
    for _ in range(40):                        # 20 s
        h.clock.t += 0.5
        n = len(h.fw.calls)
        h.ctl.tick()
        if len(h.fw.calls) > n:
            assert h.fw.calls[n:] == MAX_CALLS
            sends.append(h.clock.t)
    assert len(sends) == 10
    assert all(abs((b - a) - 2.0) < 1e-9 for a, b in zip(sends, sends[1:]))
    h.ctl.request_set("auto", None, "a", "")
    n = len(h.fw.calls)
    run_ticks(h, 300)                          # five minutes on BIOS auto
    assert len(h.fw.calls) == n                # no keepalive, nothing at all


def test_lease_expiry_hands_the_fans_back_to_auto():
    h = make()
    h.ctl.request_set("max", 1, "web admin Perry", "test")
    run_ticks(h, 59.5)
    assert h.ctl.mode == "max"
    run_ticks(h, 0.5)                          # the 60th second
    assert h.ctl.mode == "auto"
    assert h.fw.calls[-2:] == AUTO_CALLS
    ctl = h.ctl.status()["control"]
    assert ctl["requested_by"] == "lease" and "1-minute MAX lease expired" in ctl["reason"]
    assert ctl["verified"]["ok"] is True and ctl["lease_expires"] is None
    n = len(h.fw.calls)
    run_ticks(h, 10)
    assert len(h.fw.calls) == n


def test_a_renewed_max_restarts_the_lease():
    h = make()
    h.ctl.request_set("max", 1, "a", "")
    run_ticks(h, 50)
    st = h.ctl.request_set("max", 2, "b", "longer")
    assert st["control"]["verified"]["ok"] is True       # "already at MAX before"
    assert "already at MAX" in st["control"]["verified"]["detail"]
    run_ticks(h, 60)
    assert h.ctl.mode == "max"                           # the first lease would have ended
    run_ticks(h, 60)
    assert h.ctl.mode == "auto"


def test_max_re_sends_that_keep_failing_end_in_auto():
    h = make()
    h.ctl.request_set("max", 30, "a", "")
    h.fw.fail = [svc.WmiError("ACPI Error: AE_TIME")] * 3
    run_ticks(h, 6)                            # failures at +2, +4 and +6 s
    assert h.ctl.mode == "auto" and h.ctl.requested_by == "service"
    assert h.fw.calls[-2:] == AUTO_CALLS
    assert "MAX re-send failed" in h.ctl.last_error


# ---------------------------------------------------------------------------
# Signals, errors and exits always end MAX
# ---------------------------------------------------------------------------

def test_the_failsafe_acts_only_on_a_max_this_service_holds():
    h = make()
    assert h.ctl.failsafe("exit") is False and h.fw.calls == []
    h.ctl.request_set("max", 30, "a", "")
    assert h.ctl.failsafe("SIGTERM") is True
    assert h.fw.calls[-2:] == AUTO_CALLS
    assert h.ctl.mode == "auto" and h.ctl.requested_by == "failsafe"
    n = len(h.fw.calls)
    assert h.ctl.failsafe("atexit") is False and len(h.fw.calls) == n     # idempotent


def test_a_failsafe_that_cannot_send_owes_auto_and_never_resumes_max():
    h = make()
    h.ctl.request_set("max", 30, "a", "")
    h.fw.fail = [svc.WmiError("gone")]
    assert h.ctl.failsafe("SIGHUP") is False
    assert h.ctl.mode == "auto" and h.ctl.status()["control"]["auto_owed"] is True
    n = len(h.fw.calls)
    run_ticks(h, 2)
    assert h.fw.calls[n:] == AUTO_CALLS        # the owed AUTO, and no MAX re-send
    assert h.ctl.status()["control"]["auto_owed"] is False


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_signal_while_max_is_held_hands_the_fans_back(sig, short_tmp):
    h = make(real=True)
    path = os.path.join(short_tmp, "omen.sock")
    stop = svc.StopFlag()
    notes, result = [], []
    saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    try:
        svc.install_signal_handlers(stop)
        t = threading.Thread(target=lambda: result.append(
            svc.run(h.ctl, lambda: svc.SocketServer(h.ctl, path), stop,
                    notify=notes.append, tick_s=0.05)), daemon=True)
        t.start()
        deadline = time.time() + 10
        while not os.path.exists(path) and time.time() < deadline:
            time.sleep(0.01)
        reply = svc.client_request({"op": "set", "mode": "max", "minutes": 5,
                                    "requested_by": "test", "reason": "signal test"}, path, 10)
        assert reply["control"]["mode"] == "max" and reply["control"]["verified"]["ok"] is True
        os.kill(os.getpid(), sig)              # the real handler, in this (main) thread
        deadline = time.time() + 10
        while t.is_alive() and time.time() < deadline:
            t.join(0.05)
        assert not t.is_alive()
    finally:
        for s, handler in saved.items():
            signal.signal(s, handler)
    assert result == [0] and stop.reason == sig.name
    assert h.fw.calls[:2] == AUTO_CALLS        # start-up sends AUTO before serving
    assert h.fw.calls[-2:] == AUTO_CALLS       # and the signal ended MAX
    assert h.ctl.mode == "auto" and h.ctl.requested_by == "failsafe" and sig.name in h.ctl.reason
    assert "READY=1" in notes and "STOPPING=1" in notes
    assert notes.index("READY=1") < notes.index("STOPPING=1")
    assert not os.path.exists(path)


def test_an_unhandled_error_in_the_hold_loop_hands_max_back():
    h = make()
    h.ctl.request_set("max", 30, "a", "")
    h.clock.t += 3                             # a re-send is due
    h.fw.fail = [RuntimeError("a bug, not a WMI failure")]
    stop, notes = svc.StopFlag(), []
    t = threading.Thread(target=svc.control_loop, args=(h.ctl, stop),
                         kwargs={"tick_s": 0.01, "notify": notes.append}, daemon=True)
    t.start()
    deadline = time.time() + 5
    while h.ctl.mode == "max" and time.time() < deadline:
        time.sleep(0.01)
    stop.set()
    t.join(5)
    assert h.ctl.mode == "auto" and h.ctl.requested_by == "failsafe"
    assert h.fw.calls[-2:] == AUTO_CALLS
    assert h.ctl.verified["ok"] is True        # the failsafe AUTO was read back too
    assert "control loop" in h.ctl.last_error and "WATCHDOG=1" in notes


def test_an_unhandled_error_while_answering_hands_max_back(monkeypatch):
    h = make()
    h.ctl.request_set("max", 30, "a", "")

    def broken():
        raise ZeroDivisionError("bug")
    monkeypatch.setattr(h.ctl, "status", broken)
    reply = svc.handle_line(h.ctl, b'{"op":"status"}')
    assert reply["error"] == "internal"
    assert h.ctl.mode == "auto" and h.fw.calls[-2:] == AUTO_CALLS


def test_a_set_that_arrives_while_stopping_sends_nothing():
    h = make()
    h.ctl.stopping = True
    assert h.ctl.request_set("max", 30, "a", "")["error"] == "stopping"
    h.ctl.tick()
    assert h.fw.calls == []


# ---------------------------------------------------------------------------
# Never while an omenfan TUI is in control
# ---------------------------------------------------------------------------

def test_set_is_refused_and_nothing_sent_while_the_omenfan_tui_runs():
    h = make(tui=[TUI], present=False)
    for mode, minutes in (("max", 30), ("auto", None)):
        assert h.ctl.request_set(mode, minutes, "web admin", "x") == {
            "error": "omenfan_tui_running", "detail": "pid 4242 on pts/7"}
    assert h.fw.calls == [] and h.fw.loads == 0     # not even acpi_call is loaded
    st = h.ctl.status()                             # status still works (EC reads only)
    assert st["control"]["tui_running"] is True and st["control"]["tui"] == "pid 4242 on pts/7"
    assert st["ec"]["ok"] is True and len(st["ec"]["fans"]) == 6


def test_a_tui_that_starts_during_max_gets_the_fans_back_once():
    h = make()
    h.ctl.request_set("max", 30, "a", "")
    h.procs.append(TUI)
    run_ticks(h, 10)
    assert h.ctl.mode == "auto" and h.ctl.requested_by == "omenfan TUI"
    assert "pid 4242 on pts/7" in h.ctl.reason
    assert h.fw.calls == MAX_CALLS + AUTO_CALLS     # one AUTO, then hands off


def test_startup_auto_waits_for_the_tui_to_quit():
    h = make(tui=[TUI])
    h.ctl.startup()
    run_ticks(h, 10)
    assert h.fw.calls == []
    h.procs.clear()                                 # the owner quits the TUI
    run_ticks(h, 2)
    assert h.fw.calls == AUTO_CALLS


def test_a_process_scan_that_fails_counts_as_a_running_tui():
    h = make()

    def broken():
        raise RuntimeError("cannot list /proc")
    h.ctl._scan = broken
    assert h.ctl.request_set("max", 30, "a", "")["error"] == "omenfan_tui_running"
    assert h.fw.calls == []


def _fake_proc(root, procs):
    """(pid, argv, tty_nr[, euid]) per process; euid defaults to root, and None
    leaves the status file out (a process that exited mid-scan)."""
    for entry in procs:
        pid, argv, tty_nr = entry[:3]
        euid = entry[3] if len(entry) > 3 else 0
        d = root / str(pid)
        d.mkdir()
        (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
        (d / "stat").write_bytes(f"{pid} (odd ) name) S 1 {pid} {pid} {tty_nr} -1 0".encode())
        if euid is not None:
            (d / "status").write_text(f"Name:\tx\nUmask:\t0022\nState:\tS (sleeping)\n"
                                      f"Uid:\t1000\t{euid}\t{euid}\t{euid}\nGid:\t1000\t0\t0\t0\n")
    (root / "self").mkdir(exist_ok=True)
    (root / "acpi").mkdir(exist_ok=True)
    return str(root)


def test_the_scan_finds_every_way_omenfan_runs(tmp_path):
    procs = [
        (102, ["sudo", "omenfan"], 34823),
        (101, ["/usr/bin/python3", "/home/u/omen-fan-control/omenfan.pyz"], 34823),
        (103, ["python3", "-m", "omenfan", "--max"], 34816),
        (104, ["/usr/bin/python3", "/home/u/.local/bin/omenfan"], 1025),
        (105, ["python3", "/home/u/omen-fan-control/omenfan-wrapper", "--aggro"], 0),
        (106, ["/usr/bin/python3", "/usr/local/bin/omenfan", "--dump-ec"], 0),
    ]
    found = svc.scan_omenfan(proc=_fake_proc(tmp_path, procs))
    assert sorted(p["pid"] for p in found) == [101, 102, 103, 104, 105, 106]
    assert found[0]["pid"] == 101 and found[0]["tty"] == "pts/7"   # the TUI before its sudo
    assert svc.describe_tui(found) == "pid 101 on pts/7 (+5 more)"


def test_the_scan_ignores_monitor_only_mentions_and_the_service_itself(tmp_path):
    procs = [
        (201, ["sudo", "omenfan", "--monitor-only"], 0),
        (202, ["/usr/bin/python3", "/x/omenfan.pyz", "--monitor-only"], 0),
        (203, ["/bin/bash", "-c", "python3 /x/omenfan.pyz; echo done"], 0),
        (204, ["git", "log", "--", "omenfan"], 0),
        (205, ["vim", "omenfan/fan.py"], 0),
        (206, ["/usr/bin/python3", "-I", "-S", "-B", "/opt/retro-omen-fan/omen_fan_service.py"], 0),
        (207, ["grep", "-r", "omenfan.pyz.bak"], 0),
        (208, ["python3", "/x/omenfan.pyz"], 0),        # this process itself
    ]
    assert svc.scan_omenfan(proc=_fake_proc(tmp_path, procs), self_pid=208) == []


# 2026-11-30 review: every one of these vetoed fan control (and cancelled a
# MAX lease within ~2.5 s) because a name ANYWHERE in argv counted, whoever
# owned the process.
@pytest.mark.parametrize("argv,kind", [
    (["omenfan.pyz", "infinity"], 1),                  # exec -a: the program position
    (["vim", "/home/u/omen-fan-control/omenfan-wrapper"], 0),
    (["less", "dist/omenfan.pyz"], 0),
    (["python3", "-m", "zipapp", "omenfan", "-o", "omenfan.pyz"], 0),
    (["git", "diff", "omenfan-wrapper"], 0),
    (["git", "commit", "-m", "omenfan"], 0),
    (["sudo", "vim", "omenfan"], 0),
    (["sudo", "cp", "omenfan.pyz", "/usr/local/bin/omenfan"], 0),
    (["python3", "-c", "import omenfan"], 0),
    (["bash", "-c", "python3 /x/omenfan.pyz"], 0),
    (["/bin/sh", "/usr/local/bin/omenfan"], 1),        # the installed launcher script
    (["/usr/bin/python3", "/home/u/omen-fan-control/omenfan.pyz"], 1),
    (["python3", "-I", "-m", "omenfan"], 1),
    (["python3", "-Im", "omenfan"], 1),
    (["python3", "-X", "dev", "/x/omenfan-wrapper"], 1),
    (["env", "FOO=1", "python3", "-m", "omenfan"], 1),
    (["sudo", "-u", "root", "python3", "-m", "omenfan"], 2),
    (["sudo", "-E", "omenfan"], 2),
])
def test_only_the_program_a_process_runs_counts(argv, kind):
    assert svc.omenfan_match(argv) == kind


def test_a_process_that_is_not_root_cannot_veto_fan_control(tmp_path):
    """A non-root omenfan cannot open /proc/acpi/call (root:root 0660) or
    /dev/mem: it is monitor-only by construction. Counting one let any local
    account - the ollama user, a container process - stop the service."""
    procs = [
        (301, ["omenfan.pyz", "infinity"], 0, 65534),          # nobody, exec -a
        (302, ["/usr/bin/python3", "/x/omenfan.pyz"], 34823, 1000),   # the owner, not sudo
        (303, ["python3", "-m", "omenfan"], 0, None),           # exited during the scan
        (304, ["sudo", "omenfan"], 34823, 0),                  # sudo runs with euid 0
        (305, ["/usr/bin/python3", "/x/omenfan.pyz"], 34823, 0),
    ]
    found = svc.scan_omenfan(proc=_fake_proc(tmp_path, procs))
    assert [p["pid"] for p in found] == [305, 304]
    assert svc.effective_uid(str(tmp_path), 302) == 1000
    assert svc.effective_uid(str(tmp_path), 303) is None


def test_a_non_root_impostor_does_not_end_a_max_lease(tmp_path):
    proc = Path(_fake_proc(tmp_path, []))
    h = make()
    h.ctl._scan = lambda: svc.scan_omenfan(proc=str(proc))
    assert h.ctl.request_set("max", 30, "web admin #3 Perry", "render")["control"]["mode"] == "max"
    d = proc / "999"                                # `exec -a omenfan.pyz sleep infinity` as nobody
    d.mkdir()
    (d / "cmdline").write_bytes(b"omenfan.pyz\0infinity\0")
    (d / "stat").write_bytes(b"999 (sleep) S 1 999 999 0 -1 0")
    (d / "status").write_text("Name:\tsleep\nUid:\t65534\t65534\t65534\t65534\n")
    run_ticks(h, 10)
    assert h.ctl.mode == "max" and h.ctl.status()["control"]["tui_running"] is False
    assert h.ctl.request_set("auto", None, "web admin #3 Perry", "done")["control"]["mode"] == "auto"


@pytest.mark.parametrize("nr,name", [(34823, "pts/7"), (34816, "pts/0"), (35072, "pts/256"),
                                     (1025, "tty1"), (1088, "ttyS0"), (0, "no tty")])
def test_tty_names(nr, name):
    assert svc.tty_name(nr) == name


# ---------------------------------------------------------------------------
# Board check, acpi_call loading, start-up
# ---------------------------------------------------------------------------

def test_other_boards_get_no_control_and_their_ec_is_never_read():
    h = make(board="8A15")
    h.ctl.startup()
    assert h.ctl.request_set("max", 30, "a", "")["error"] == "unsupported_board"
    st = h.ctl.status()
    assert st["control"]["available"] is False and st["ec"]["ok"] is False
    assert "8A15" in st["unsupported"]
    run_ticks(h, 5)
    assert h.ctl.ec_snapshot()[0] is None and h.ctl.release_once("t", "t")["error"] == "unsupported_board"
    assert h.ec.reads == 0 and h.fw.calls == [] and h.fw.loads == 0
    assert make(board="").ctl.board == "unknown"


def test_the_board_is_read_from_dmi(tmp_path):
    p = tmp_path / "board_name"
    p.write_text("8D2C\n")
    assert svc.read_board(str(p)) == "8D2C"
    assert svc.read_board(str(tmp_path / "missing")) == ""


def test_startup_sends_auto_first_when_acpi_call_is_loaded():
    h = make()
    h.ctl.startup()
    assert h.fw.calls == AUTO_CALLS and h.fw.loads == 0
    assert h.ctl.verified["ok"] is True


def test_startup_never_loads_acpi_call():
    h = make(present=False)
    h.ctl.startup()
    run_ticks(h, 5)
    h.ctl.status()
    assert h.fw.calls == [] and h.fw.loads == 0
    assert "not loaded" in h.ctl.reason


def test_acpi_call_is_loaded_only_when_control_is_first_needed():
    h = make(present=False)
    h.ctl.status()
    h.ctl.tick()
    assert h.fw.loads == 0
    h.ctl.request_set("max", 30, "a", "")
    assert h.fw.loads == 1 and h.fw.calls == MAX_CALLS
    h.ctl.request_set("auto", None, "a", "")
    assert h.fw.loads == 1


def test_auto_with_nothing_to_undo_loads_no_module_and_sends_nothing():
    """2026-11-30 review: start-up already refuses to send AUTO when acpi_call is
    not loaded (nothing of this service can be in force), yet a plain `set auto`
    - the brain's ordinary "fans to auto" after a reboot - modprobed the
    out-of-tree module (a kernel taint, O+E) for a no-op."""
    h = make(present=False)
    reply = h.ctl.request_set("auto", None, "web admin #3 Perry", "quiet please")
    assert h.fw.loads == 0 and h.fw.calls == []
    ver = reply["control"]["verified"]
    assert ver["ok"] is True and ver["detail"].startswith("nothing to undo, nothing sent")
    assert "duty [20, 20, 20, 20, 20, 20]" in ver["detail"]
    assert reply["control"]["mode"] == "auto" and reply["control"]["acpi_call_loaded"] is False


@pytest.mark.parametrize("why", ["firmware fan-max on", "every duty at MAX", "EC unreadable"])
def test_auto_still_loads_and_sends_when_something_may_be_in_force(why):
    h = make(present=False)
    if why == "firmware fan-max on":
        h.fw.fan_max = True                     # e.g. set through hp-wmi's pwm1_enable
    elif why == "every duty at MAX":
        h.ec.set_fans(100, 3000)
    else:
        h.ec.fail = OSError("EC window gone")
    h.ctl.request_set("auto", None, "a", "")
    assert h.fw.loads == 1 and h.fw.calls == AUTO_CALLS, why


def test_a_failed_modprobe_is_reported_and_nothing_is_sent():
    h = make(present=False)
    h.fw.load_error = "modprobe acpi_call exited 1: FATAL: Module acpi_call not found"
    reply = h.ctl.request_set("max", 30, "a", "")
    assert reply["error"] == "wmi_unavailable" and "FATAL" in reply["detail"]
    assert h.fw.calls == [] and "acpi_call unavailable" in h.ctl.last_error


def test_a_wmi_failure_during_max_owes_auto_instead_of_a_half_max():
    h = make()
    h.fw.fail = [None, svc.WmiError("ACPI Error: AE_AML_BUFFER_LIMIT")]   # 0x10 ok, 0x2E fails
    reply = h.ctl.request_set("max", 30, "web admin", "x")
    assert reply["error"] == "wmi_failed"
    assert h.ctl.mode == "auto" and h.ctl.status()["control"]["auto_owed"] is True
    run_ticks(h, 2)
    assert h.fw.calls[-2:] == AUTO_CALLS
    assert h.ctl.status()["control"]["auto_owed"] is False


def test_a_second_change_while_one_is_being_verified_is_busy():
    h = make()
    assert h.ctl._set_lock.acquire(blocking=False)     # a change in flight
    try:
        assert h.ctl.request_set("auto", None, "a", "")["error"] == "busy"
        assert h.fw.calls == []
    finally:
        h.ctl._set_lock.release()


def test_every_wmi_call_is_serialized_under_one_lock():
    # Every sender at once: sets (MAX and AUTO), the hold loop, status reads and
    # the failsafe. The autouse fixture checks each call held the lock; this also
    # checks that no two calls were ever inside the transport together.
    h = make(real=True, verify_timeout=0.02, verify_interval=0.001)
    done = threading.Event()
    errors = []

    def setter(mode):
        while not done.is_set():
            try:
                h.ctl.request_set(mode, 1 if mode == "max" else None, "t", "")
            except Exception as e:  # noqa: BLE001
                errors.append(e)

    def ticker():
        while not done.is_set():
            h.ctl.tick()
            h.ctl.status()

    def failsafer():
        while not done.is_set():
            h.ctl.failsafe("test")
            time.sleep(0.002)
    threads = [threading.Thread(target=f, args=a) for f, a in
               ((setter, ("max",)), (setter, ("auto",)), (setter, ("max",)),
                (ticker, ()), (ticker, ()), (failsafer, ()))]
    for t in threads:
        t.start()
    deadline = time.time() + 5
    while len(h.fw.calls) < 30 and time.time() < deadline:
        time.sleep(0.01)
    done.set()
    for t in threads:
        t.join(10)
    assert not errors and len(h.fw.calls) >= 30
    assert h.fw.max_inflight == 1              # acpi_call's single result buffer stays safe


# ---------------------------------------------------------------------------
# Request validation
# ---------------------------------------------------------------------------

GOOD = {"op": "set", "mode": "max", "minutes": 30, "requested_by": "web admin Perry",
        "reason": "GPU render"}


@pytest.mark.parametrize("raw,code", [
    (b"not json", "bad_request"),
    (b"[1, 2]", "bad_request"),
    (b'"status"', "bad_request"),
    (b"\xff\xfe{}", "bad_request"),
    (b'{"op":"status","op":"set"}', "bad_request"),
    (b'{"op":"set","mode":"max","minutes":NaN,"requested_by":"a"}', "bad_request"),
    (b"[" * 3000 + b"]" * 3000, "request_too_large"),
    (b"[" * 2000 + b"]" * 2000, "bad_request"),
    (b'{"op":"reboot"}', "unknown_op"),
    (b'{"op":1}', "unknown_op"),
    (b"{}", "unknown_op"),
    (b'{"op":"status","verbose":true}', "bad_field"),
])
def test_malformed_requests_are_refused(raw, code):
    with pytest.raises(svc.RequestError) as e:
        svc.parse_request(raw)
    assert e.value.code == code


@pytest.mark.parametrize("patch", [
    {"mode": "MAX"}, {"mode": "turbo"}, {"mode": 1}, {"mode": None}, {"mode": ["max"]},
    {"minutes": 0}, {"minutes": 241}, {"minutes": "30"}, {"minutes": 30.0}, {"minutes": True},
    {"minutes": None}, {"minutes": -5},
    {"requested_by": ""}, {"requested_by": "   "}, {"requested_by": "x" * 81},
    {"requested_by": "a\nb"}, {"requested_by": 7},
    {"reason": "r" * 201}, {"reason": "red\x1b[31m"}, {"reason": "a b"}, {"reason": None},
    {"cmd": 46}, {"data": "e0e0e0e0e0e0"},
])
def test_bad_set_fields_are_refused(patch):
    with pytest.raises(svc.RequestError) as e:
        svc.parse_request(json.dumps(dict(GOOD, **patch)).encode())
    assert e.value.code == "bad_field"


def test_more_set_rules():
    for req in ({k: v for k, v in GOOD.items() if k != "requested_by"},
                {"op": "set", "mode": "auto", "minutes": 30, "requested_by": "a"}):
        with pytest.raises(svc.RequestError) as e:
            svc.parse_request(json.dumps(req).encode())
        assert e.value.code == "bad_field"


def test_valid_requests_are_normalized():
    assert svc.parse_request(b'  {"op": "status"}  ') == {"op": "status"}
    assert svc.parse_request(b'{"op":"set","mode":"max","requested_by":" web admin "}') == {
        "op": "set", "mode": "max", "minutes": 30, "requested_by": "web admin", "reason": ""}
    auto = svc.parse_request(json.dumps({"op": "set", "mode": "auto", "requested_by": "a",
                                         "reason": "cool down"}).encode())
    assert auto["minutes"] is None and auto["reason"] == "cool down"
    edge = svc.parse_request(json.dumps(dict(GOOD, minutes=240, requested_by="é" * 80,
                                             reason="r" * 200)).encode())
    assert edge["minutes"] == 240
    assert svc.parse_request(json.dumps(dict(GOOD, minutes=1)).encode())["minutes"] == 1
    padded = b'{"op":"status"' + b" " * (svc.MAX_REQUEST - 15) + b"}"
    assert len(padded) == svc.MAX_REQUEST and svc.parse_request(padded) == {"op": "status"}
    with pytest.raises(svc.RequestError) as e:
        svc.parse_request(padded + b" ")
    assert e.value.code == "request_too_large"


# ---------------------------------------------------------------------------
# Verification: never claim what was not read back
# ---------------------------------------------------------------------------

def snap(duties, rpms=None):
    rpms = rpms or [800] * 6
    return {"temps": {}, "heartbeat": 0,
            "fans": [{"name": n, "rpm": r, "duty": d} for n, d, r in zip(FAN_NAMES, duties, rpms)]}


@pytest.mark.parametrize("target,before,after,latch,ok", [
    ("max", snap([20] * 6), snap([100] * 6, [3000] * 6), True, True),
    ("max", snap([20] * 6), snap([100] * 5 + [40], [3000] * 6), True, False),   # Fan 6 stayed low
    ("max", snap([20] * 6), snap([100] * 6, [800] * 6), True, False),          # no spin-up
    ("max", snap([100] * 6, [3000] * 6), snap([100] * 6, [3000] * 6), True, True),  # renewal
    ("max", None, snap([100] * 6), None, True),
    ("max", snap([20] * 6), snap([95] * 6, [2900] * 6), None, True),           # the threshold
    ("max", snap([20] * 6), snap([94] * 6, [2900] * 6), None, False),
    ("auto", snap([100] * 6), snap([20] * 6), False, True),
    ("auto", snap([100] * 6), snap([100] * 6), False, False),                  # still all at MAX
    ("auto", snap([100] * 6), snap([20] * 6), True, False),                    # fan-max latched
    ("auto", snap([100] * 6), snap([100] * 4 + [30, 30]), None, True),
    ("auto", None, snap([20] * 6), None, True),
])
def test_the_verification_rule(target, before, after, latch, ok):
    assert svc.judge(target, before, after, latch)[0] is ok


def test_max_is_verified_from_the_ec_with_before_and_after_recorded():
    h = make()
    st = h.ctl.request_set("max", 30, "web admin Perry", "x")
    v = st["control"]["verified"]
    assert v["ok"] is True
    assert "duty [20, 20, 20, 20, 20, 20] -> [100, 100, 100, 100, 100, 100]" in v["detail"]
    assert "rpm [800, 800, 800, 800, 800, 800] -> [3000, 3000, 3000, 3000, 3000, 3000]" in v["detail"]
    assert "firmware fan-max on" in v["detail"] and "EC heartbeat moving" in v["detail"]
    assert st["control"]["mode"] == "max" and st["control"]["lease_remaining_s"] == 1800
    assert datetime.datetime.fromisoformat(st["control"]["lease_expires"])


def test_a_change_the_fans_never_follow_is_reported_as_not_verified():
    h = make(responsive=False)
    t0 = h.clock.t
    st = h.ctl.request_set("max", 30, "a", "")
    v = st["control"]["verified"]
    assert v["ok"] is False and v["detail"].startswith("not confirmed within 10 s")
    assert h.clock.t - t0 >= 10               # it kept reading for the whole window
    assert st["control"]["mode"] == "max"     # MAX is held; it is only unconfirmed


def test_auto_is_not_verified_while_firmware_fan_max_still_reads_on():
    h = make()
    h.ctl.request_set("max", 30, "a", "")
    h.ctl._latch = lambda: True               # the firmware ignored 0x27 = 0
    v = h.ctl.request_set("auto", None, "a", "")["control"]["verified"]
    assert v["ok"] is False and "fan-max (WMI 0x27) still reads ON" in v["detail"]


def test_an_unreadable_ec_is_never_called_verified():
    h = make()
    h.ec.fail = PermissionError(13, "Permission denied")
    st = h.ctl.request_set("max", 30, "a", "")
    assert st["control"]["verified"]["ok"] is False
    assert "cannot verify" in st["control"]["verified"]["detail"]
    assert st["ec"]["ok"] is False and "Permission denied" in st["ec"]["error"]
    h.ec.fail = None                          # the window reopens: no sensor dies for good
    assert h.ctl.status()["ec"]["ok"] is True and h.ec.closed >= 1


def test_the_firmware_fan_max_reader(tmp_path):
    hw = tmp_path / "hwmon"
    for node, name, pwm in (("hwmon0", "acpitz", None), ("hwmon2", "hp", "2")):
        (hw / node).mkdir(parents=True)
        (hw / node / "name").write_text(name + "\n")
        if pwm is not None:
            (hw / node / "pwm1_enable").write_text(pwm + "\n")
    assert svc.read_fan_max_latch(str(hw)) is False
    (hw / "hwmon2" / "pwm1_enable").write_text("0\n")
    assert svc.read_fan_max_latch(str(hw)) is True
    (hw / "hwmon2" / "pwm1_enable").write_text("1\n")
    assert svc.read_fan_max_latch(str(hw)) is None
    assert svc.read_fan_max_latch(str(tmp_path / "absent")) is None


def test_rpm_is_big_endian_as_omenfan_reads_it():
    ec = FakeEC()
    ec.regs[0x120], ec.regs[0x121] = 0x04, 0xB0
    assert svc.read_ec(ec)["fans"][0] == {"name": "Rear 1", "rpm": 0x04B0, "duty": 20}


def test_status_carries_the_contract_fields():
    h = make()
    st = h.ctl.status()
    json.dumps(st)
    assert st["board"] == "8D2C"
    assert [f["name"] for f in st["ec"]["fans"]] == FAN_NAMES
    assert all(set(f) == {"name", "rpm", "duty"} for f in st["ec"]["fans"])
    assert st["ec"]["temps"]["cpu"] == 52 and isinstance(st["ec"]["heartbeat"], int)
    assert set(st["control"]) >= {"mode", "requested_by", "reason", "since", "lease_expires",
                                  "verified", "tui_running", "last_error"}
    assert set(st["control"]["verified"]) == {"ok", "detail"}
    assert st["control"]["mode"] == "auto" and st["control"]["tui_running"] is False
    assert datetime.datetime.fromisoformat(st["control"]["since"])
    assert set(st["service"]) >= {"version", "uptime_s"}


# ---------------------------------------------------------------------------
# The socket
# ---------------------------------------------------------------------------

def _serve(ctl, path):
    stop = svc.StopFlag()
    server = svc.SocketServer(ctl, path, idle_s=5)
    t = threading.Thread(target=server.serve, args=(stop,), daemon=True)
    t.start()
    return server, stop, t


def _talk(path, payload, timeout=15):
    buf = b""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(path)
        try:
            s.sendall(payload)
            s.shutdown(socket.SHUT_WR)
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        except (ConnectionResetError, BrokenPipeError):
            # the server hung up on an oversized request with input still unread:
            # Linux then resets the peer - after the reply it already queued
            pass
    return [json.loads(line) for line in buf.splitlines() if line.strip()]


def test_the_socket_protocol_round_trip(short_tmp):
    h = make(real=True)
    path = os.path.join(short_tmp, "omen.sock")
    server, stop, t = _serve(h.ctl, path)
    try:
        st = os.stat(path)
        assert stat.S_ISSOCK(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o660
        lines = [b'{"op":"status"}',
                 json.dumps({"op": "set", "mode": "max", "minutes": 2,
                             "requested_by": "web admin Perry", "reason": "test"}).encode(),
                 b'{"op":"set","mode":"auto","requested_by":"web admin Perry"}',
                 b'{"op":"nope"}',
                 b"not json",
                 b"",
                 b'{"op":"status"}']               # the last one without a newline
        replies = _talk(path, b"\n".join(lines))
        assert len(replies) == 6
        assert replies[0]["control"]["mode"] == "auto" and len(replies[0]["ec"]["fans"]) == 6
        assert replies[1]["control"]["mode"] == "max"
        assert replies[1]["control"]["verified"]["ok"] is True
        assert replies[1]["control"]["requested_by"] == "web admin Perry"
        assert replies[2]["control"]["mode"] == "auto"
        assert replies[2]["control"]["verified"]["ok"] is True
        assert replies[3]["error"] == "unknown_op" and replies[4]["error"] == "bad_request"
        assert replies[5]["control"]["mode"] == "auto"
        assert h.fw.calls == MAX_CALLS + AUTO_CALLS
        assert svc.client_request({"op": "status"}, path)["board"] == "8D2C"
    finally:
        stop.set()
        t.join(5)
        server.close()
    assert not os.path.exists(path)


def test_the_socket_refuses_a_request_over_4_KB(short_tmp):
    h = make(real=True)
    path = os.path.join(short_tmp, "omen.sock")
    server, stop, t = _serve(h.ctl, path)
    try:
        big = json.dumps({"op": "status", "pad": "x" * 5000}).encode() + b"\n"
        replies = _talk(path, big)
        assert len(replies) == 1 and replies[0]["error"] == "request_too_large"
        no_newline = b"{" + b" " * 9000
        assert _talk(path, no_newline)[0]["error"] == "request_too_large"
        at_limit = b'{"op":"status"' + b" " * (svc.MAX_REQUEST - 15) + b"}\n"
        assert "control" in _talk(path, at_limit)[0]
        assert h.fw.calls == []
    finally:
        stop.set()
        t.join(5)
        server.close()


def test_a_stale_socket_is_replaced_but_never_a_file_or_a_live_one(short_tmp):
    h = make(real=True)
    path = os.path.join(short_tmp, "omen.sock")
    dead = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    dead.bind(path)
    dead.close()                                   # a crashed instance's leftover
    server, stop, t = _serve(h.ctl, path)
    try:
        with pytest.raises(RuntimeError, match="already serving"):
            svc.SocketServer(h.ctl, path)
    finally:
        stop.set()
        t.join(5)
        server.close()
    Path(path).write_text("not a socket")
    with pytest.raises(RuntimeError, match="not a socket"):
        svc.SocketServer(h.ctl, path)
    assert Path(path).read_text() == "not a socket"


def test_a_transient_accept_error_does_not_end_the_service(short_tmp):
    # ending the service would end a MAX hold; only a persistent failure may
    h = make(real=True)
    path = os.path.join(short_tmp, "omen.sock")

    class Flaky:
        def __init__(self, real, failures):
            self.real, self.failures = real, failures

        def accept(self):
            if self.failures:
                self.failures -= 1
                raise OSError(24, "Too many open files")
            return self.real.accept()

        def close(self):
            self.real.close()

    server = svc.SocketServer(h.ctl, path)
    server.accept_retry_s = 0.01
    server.sock = Flaky(server.sock, 3)
    stop = svc.StopFlag()
    t = threading.Thread(target=server.serve, args=(stop,), daemon=True)
    t.start()
    try:
        assert svc.client_request({"op": "status"}, path, 10)["board"] == "8D2C"
    finally:
        stop.set()
        t.join(5)
        server.close()

    server = svc.SocketServer(h.ctl, path)
    server.accept_retry_s, server.accept_give_up = 0.001, 5
    server.sock = Flaky(server.sock, 10 ** 6)
    with pytest.raises(OSError):
        server.serve(svc.StopFlag())
    server.close()


def test_sd_notify_reaches_systemd(short_tmp):
    path = os.path.join(short_tmp, "notify")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as rx:
        rx.bind(path)
        rx.settimeout(2)
        assert svc.sd_notify("READY=1", env={"NOTIFY_SOCKET": path}) is True
        assert rx.recv(100) == b"READY=1"
    assert svc.sd_notify("READY=1", env={}) is False
    name = f"omen-fan-test-{os.getpid()}"
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as rx:
        rx.bind("\0" + name)                       # systemd may hand out an abstract socket
        rx.settimeout(2)
        assert svc.sd_notify("WATCHDOG=1", env={"NOTIFY_SOCKET": "@" + name}) is True
        assert rx.recv(100) == b"WATCHDOG=1"


# ---------------------------------------------------------------------------
# Root safety: never run code a user can change; the unit and the installer
# ---------------------------------------------------------------------------

def _lstat(table):
    def fake(path):
        mode, uid = table.get(path, (stat.S_IFDIR | 0o755, 0))
        return SimpleNamespace(st_mode=mode, st_uid=uid)
    return fake


def test_root_refuses_code_a_user_could_change():
    target = "/opt/retro-omen-fan/omen_fan_service.py"
    good = _lstat({target: (stat.S_IFREG | 0o644, 0)})
    assert svc.unsafe_path_reason(target, good) is None
    assert "uid 1000" in svc.unsafe_path_reason(
        "/home/voidsstr/x/omen_fan_service.py", _lstat({"/home/voidsstr": (stat.S_IFDIR | 0o750, 1000)}))
    assert "writable" in svc.unsafe_path_reason(
        target, _lstat({"/opt/retro-omen-fan": (stat.S_IFDIR | 0o775, 0)}))
    assert "writable" in svc.unsafe_path_reason(target, _lstat({target: (stat.S_IFREG | 0o646, 0)}))
    assert "symlink" in svc.unsafe_path_reason(target, _lstat({target: (stat.S_IFLNK | 0o777, 0)}))
    # the checkout this test runs from is exactly what root must refuse
    assert svc.unsafe_path_reason(str(OMEN / "omen_fan_service.py")) is not None


def _unit_lines():
    return [ln.strip() for ln in (OMEN / "retro-omen-fan.service").read_text().splitlines()]


def test_the_unit_runs_the_root_owned_copy_isolated_and_restarts_forever():
    lines = _unit_lines()
    execs = [ln for ln in lines if ln.startswith("Exec")]
    assert execs == ["ExecStart=/usr/bin/python3 -I -S -B /opt/retro-omen-fan/omen_fan_service.py"]
    for want in ("Type=notify", "Restart=always", "StartLimitIntervalSec=0", "User=root",
                 "RuntimeDirectory=retro-omen-fan", "ProtectHome=yes", "WatchdogSec=30",
                 "DeviceAllow=/dev/mem r", "EnvironmentFile=-/etc/retro-omen-fan/omen-fan.env"):
        assert want in lines, want
    # each of these would break it: /proc/acpi/call, modprobe, /dev/mem, the /proc scan
    for bad in ("ProtectKernelTunables=yes", "ProtectKernelModules=yes", "PrivateDevices=yes",
                "ProtectProc=invisible", "ProcSubset=pid"):
        assert bad not in lines, bad


def test_the_installer_checks_what_the_files_really_say():
    sh = INSTALLER.read_text()
    exec_line = next(ln for ln in _unit_lines() if ln.startswith("ExecStart="))
    assert f'EXEC_LINE="{exec_line}"' in sh
    marker = (OMEN / "omen_fan_service.py").read_text().splitlines()[1]
    assert f'MARKER="{marker}"' in sh
    assert "/opt/retro-omen-fan" in sh and "--uninstall" in sh


def test_the_installer_never_runs_checkout_code_as_root():
    code = "\n".join(ln for ln in INSTALLER.read_text().splitlines()
                     if not ln.lstrip().startswith("#"))
    assert not re.search(r"(\$PY|python3?)\b[^\n]*\$HERE", code)     # no Python on the checkout
    assert not re.search(r"(^|[;&|]\s*)(source|\.)\s", code, re.M)  # nothing sourced
    assert not re.search(r"\b(ba)?sh\s+[\"']?\$HERE", code)         # no checkout script run
    runs = [line for line in code.splitlines() if re.search(r'\$PY"?\s+-I', line)]
    assert len(runs) >= 4                      # the parse, --status, --set auto, --release
    for line in runs:
        assert "$DEST/$SVC" in line or "ast.parse" in line, line
    # files land as root-owned 0600 temp copies, are checked, and only then go live
    assert 'install -o root -g root -m 0600 -- "$src" "$tmp"' in code


def test_the_installer_parses():
    r = subprocess.run(["bash", "-n", str(INSTALLER)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(os.geteuid() == 0, reason="keeps the suite unprivileged")
def test_the_installer_dry_run_plans_and_changes_nothing():
    group = grp.getgrgid(os.getgid()).gr_name

    def dry(*extra):
        return subprocess.run(["bash", str(INSTALLER), "--dry-run", "--group", group, *extra],
                              capture_output=True, text=True, timeout=60)
    r = dry()
    assert r.returncode == 0, r.stderr
    assert re.search(r"would: install -o root -g root -m 0644 \S+/omen_fan_service\.py "
                     r"/opt/retro-omen-fan/omen_fan_service\.py", r.stdout) or \
        "unchanged: /opt/retro-omen-fan/omen_fan_service.py" in r.stdout
    assert "Dry run: nothing was changed" in r.stdout
    assert not re.search(r"^  \+ ", r.stdout, re.M)      # nothing was executed
    sha = hashlib.sha256((OMEN / "omen_fan_service.py").read_bytes()).hexdigest()
    assert dry("--expect-sha256", sha).returncode == 0
    bad = dry("--expect-sha256", "0" * 64)
    assert bad.returncode != 0 and "not" in bad.stderr
    r = dry("--uninstall")
    assert r.returncode == 0 and not re.search(r"^  \+ ", r.stdout, re.M)
    r = subprocess.run(["bash", str(INSTALLER)], capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "sudo" in r.stderr     # the real thing needs root
    assert dry("--group", "no such group!").returncode != 0
