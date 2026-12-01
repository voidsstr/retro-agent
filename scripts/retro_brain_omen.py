"""OMEN host fan tools for the chat brain: ``omen_status`` and ``omen_set_fan``.

The dev host (192.168.1.132) is an HP OMEN 45L GT22, DMI board 8D2C. The
omenfan TUI (/home/voidsstr/development/omen-fan-control) shows its fans,
temperatures and load, and switches the six case fans between BIOS auto and
MAX. These two tools give the chat brain the same view and the same two
switches. Fleet-brain build spec, sections 5 and 7.2.

``omen_status`` - read-only, offered in every chat. It merges:

* the ROOT fan service (``scripts/omen/omen_fan_service.py``, socket
  ``/run/retro-omen-fan/omen.sock``): case-fan RPM and live duty and the EC
  temperatures (both root-only: ``/dev/mem``), plus the control state - mode,
  lease, who set it and why, the verified read-back, and whether the omenfan
  TUI is running;
* readings gathered IN THIS PROCESS, unprivileged: CPU usage, frequency, load
  and governor, memory, disks, disk IO and network from omenfan's own
  ``SensorCollector`` imported from the checkout; every hwmon temperature,
  including all four spd5118 DIMM sensors with their high/crit marks (the TUI
  keys hwmon by name and shows one); the GPU from nvidia-smi, with power
  measured against the ENFORCED cap (the TUI draws a 575 W bar while 400 W is
  in force); and the host state the dashboard collector publishes in
  ``/run/retro-dashboard/state.json`` - fleet, services, chat stack, PXE and
  the game servers.

``omen_set_fan`` - mode ``max`` (all six case fans at 100% for ``minutes``,
after which the service hands them back to the BIOS) or ``auto`` (BIOS now).
It works only when ``build_omen_tools(allow_control=True)``; otherwise it is
still listed and answers ``REFUSAL``. The answer is the service's VERIFIED
read-back, never just "sent".

Why a root service: the EC (``/dev/mem``) and the WMI path
(``/proc/acpi/call``) are root-only and the brain runs as the user. The
service is the single owner of WMI, takes only ``{"op":"status"}`` and
``{"op":"set",...}``, verifies every change against the EC, and refuses while
the omenfan TUI runs. This module only speaks that protocol. It never opens
``/proc/acpi/call`` or ``/dev/mem``, never writes sysfs, never loads a module,
and does not read the ACPI-backed hwmon fan inputs (hp-wmi, acpi_fan).

The omenfan import: the checkout is loaded under a PRIVATE package name (no
``sys.path`` change, so nothing in that directory can shadow a module the
brain imports), ``SystemCapabilities`` is built explicitly - omenfan's
``detect()`` is never called, because as root it loads kernel modules and
writes WMI probes - and ``SensorCollector`` gets an ``ECDummy`` for the EC.

Failures are soft. A missing checkout, a dead service, a missing nvidia-smi
or state file each become one line in the answer - never an exception and
never a missing tool. Without the checkout, CPU, memory, disk and network fall
back to the dashboard collector's copy in state.json, labelled with its age.

Config, read at call time:
  RETRO_OMEN_SOCKET   service socket (default /run/retro-omen-fan/omen.sock)
  RETRO_OMENFAN_PATH  omen-fan-control checkout
                      (default /home/voidsstr/development/omen-fan-control)

By hand, read-only:  python3 scripts/retro_brain_omen.py [status|service] [--json]
Tests:               tests/python/test_retro_brain_omen.py
"""

import asyncio
import dataclasses
import datetime
import glob
import hashlib
import importlib
import importlib.util
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
import types
import unicodedata

log = logging.getLogger("retro_brain_omen")

DEFAULT_SOCKET = "/run/retro-omen-fan/omen.sock"
DEFAULT_OMENFAN_PATH = "/home/voidsstr/development/omen-fan-control"

# Fixed paths and commands. Module attributes rather than constants inlined in
# the code, so a test can point every one of them at a fake.
STATE_PATH = "/run/retro-dashboard/state.json"
HWMON_ROOT = "/sys/class/hwmon"
NVIDIA_SMI = ["nvidia-smi"]
SAMPLE_INTERVAL = 1.0          # CPU, disk IO and network rates are deltas over this

REFUSAL = "Fan control is only available from the site's admin chat."

# Fully qualified names inside the brain's "retro" MCP server (for allowed_tools).
TOOL_NAMES = ["mcp__retro__omen_status", "mcp__retro__omen_set_fan"]

MAX_REQUEST_BYTES = 4096       # the service's own limit
MAX_REPLY_BYTES = 1 << 20
CONNECT_TIMEOUT = 3.0
STATUS_TIMEOUT = 8.0
SET_TIMEOUT = 40.0             # the service applies, then verifies for up to 10 s
GPU_TIMEOUT = 5.0              # a GPU that fell off the bus can hang nvidia-smi
STATE_STALE_SEC = 15.0         # the collector rewrites state.json every ~2 s

MODES = ("auto", "max")
MIN_MINUTES, MAX_MINUTES, DEFAULT_MINUTES = 1, 240, 30
MAX_REASON = 200
MAX_REQUESTED_BY = 80
DEFAULT_REQUESTED_BY = "fleet brain"

# hwmon devices whose fan inputs are firmware calls (hp-wmi asks the BIOS over
# WMI, acpi_fan evaluates ACPI _FST) and carry nothing on this board: hp-wmi's
# fan1/fan2 read 0 on 8D2C. Their TEMPERATURES are still read.
_ACPI_BACKED_FANS = frozenset({"hp", "hp_wmi", "hp-wmi", "acpi_fan"})
_DIMM_CHIPS = ("spd5118", "jc42", "ee1004")

# nvidia-smi clocks_event_reasons.active bits (nvml clocksEventReasons).
_GPU_LIMITS = (
    (0x2, "applications clock setting"), (0x4, "software power cap"),
    (0x8, "hardware slowdown"), (0x10, "sync boost"),
    (0x20, "software thermal slowdown"), (0x40, "hardware thermal slowdown"),
    (0x80, "power brake"), (0x100, "display clock setting"),
)
_GPU_FIELDS = (
    "index", "name", "temperature.gpu", "fan.speed", "utilization.gpu",
    "utilization.memory", "power.draw", "enforced.power.limit",
    "power.default_limit", "memory.used", "memory.total",
    "clocks.current.graphics", "clocks.current.memory", "clocks.max.graphics",
    "pstate", "driver_version", "clocks_event_reasons.active",
)
# Fallback for an older driver that rejects a field of the full set above
# (nvidia-smi fails the whole query on one unknown field).
_GPU_FIELDS_BASIC = (
    "index", "name", "temperature.gpu", "fan.speed", "utilization.gpu",
    "power.draw", "power.limit", "memory.used", "memory.total",
    "clocks.current.graphics", "clocks.current.memory", "pstate",
    "driver_version",
)


def socket_path():
    # RETRO_OMEN_FAN_SOCKET is the service's own override (scripts/omen/
    # omen_fan_service.py); honouring it too keeps a moved socket one setting.
    return (os.environ.get("RETRO_OMEN_SOCKET") or os.environ.get("RETRO_OMEN_FAN_SOCKET")
            or DEFAULT_SOCKET)


def omenfan_path():
    return os.environ.get("RETRO_OMENFAN_PATH") or DEFAULT_OMENFAN_PATH


def _text(s):
    return {"content": [{"type": "text", "text": s}]}


def _err(s):
    return {"content": [{"type": "text", "text": s}], "is_error": True}


# ---------------------------------------------------------------------------
# The root fan service: one JSON request per line, one JSON reply per line
# ---------------------------------------------------------------------------

class ServiceDown(Exception):
    """The fan service could not be reached; nothing was sent."""


class ServiceError(Exception):
    """A request was sent but no usable reply came back."""


async def service_request(req, timeout=STATUS_TIMEOUT):
    """Send one request to the fan service and return its JSON reply (a dict).

    Raises ServiceDown when nothing could be sent and ServiceError when the
    reply is missing or unusable - after a "set", that means the fan state is
    UNKNOWN, which is a different thing to tell the admin.
    """
    path = socket_path()
    data = (json.dumps(req, separators=(",", ":")) + "\n").encode("utf-8")
    if len(data) > MAX_REQUEST_BYTES:
        raise ValueError(f"the request is {len(data)} bytes; the fan service takes at most "
                         f"{MAX_REQUEST_BYTES}")
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_unix_connection(path, limit=MAX_REPLY_BYTES), CONNECT_TIMEOUT)
    except FileNotFoundError:
        raise ServiceDown(f"there is no socket at {path} - the fan service is not installed "
                          "or not running") from None
    except PermissionError:
        raise ServiceDown(f"permission denied on {path} - the brain's user must be in the "
                          "socket's group") from None
    except ConnectionRefusedError:
        raise ServiceDown(f"nothing is listening on {path} - the fan service is not "
                          "running") from None
    except asyncio.TimeoutError:
        raise ServiceDown(f"connecting to {path} timed out") from None
    except OSError as e:
        raise ServiceDown(f"cannot connect to {path}: {e.strerror or e}") from None
    try:
        writer.write(data)
        await asyncio.wait_for(writer.drain(), timeout)
        line = await asyncio.wait_for(reader.readline(), timeout)
    except asyncio.TimeoutError:
        raise ServiceError(f"no reply within {timeout:g} s") from None
    except ValueError:
        # StreamReader.readline: the reply line overran MAX_REPLY_BYTES
        raise ServiceError(f"the reply was larger than {MAX_REPLY_BYTES} bytes") from None
    except OSError as e:
        raise ServiceError(f"the connection failed: {e}") from None
    finally:
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), 2.0)
        except Exception:  # noqa: BLE001 - closing is best effort
            pass
    if not line.strip():
        raise ServiceError("the service closed the connection without a reply")
    try:
        reply = json.loads(line)
    except ValueError:
        raise ServiceError("the reply was not JSON") from None
    if not isinstance(reply, dict):
        raise ServiceError("the reply was not a JSON object")
    return reply


# ---------------------------------------------------------------------------
# omen_set_fan: argument validation and the answer in plain words
# ---------------------------------------------------------------------------

_WHOLE_NUMBER = re.compile(r"\d{1,6}", re.ASCII)


def _clean(text):
    """One line with no Unicode "other" (category C) characters.

    These strings reach the service's journal, and the service refuses a
    requested_by or reason holding ANY category-C character - controls, but
    also format characters such as a zero-width joiner or a soft hyphen - so
    they are taken out here rather than costing the admin a refused request.
    A control (a newline, a tab) becomes a space; the rest are dropped, so a
    soft hyphen does not split its word. str.split() also breaks on U+2028/
    U+2029 and the other line separators.
    """
    out = []
    for c in str(text):
        cat = unicodedata.category(c)
        if cat == "Cc":
            out.append(" ")
        elif not cat.startswith("C"):
            out.append(c)
    return " ".join("".join(out).split())


def _parse_minutes(value):
    bad = ValueError(f"minutes must be a whole number from {MIN_MINUTES} to {MAX_MINUTES} "
                     f"(default {DEFAULT_MINUTES})")
    if value is None:
        return DEFAULT_MINUTES
    if isinstance(value, bool):
        raise bad
    if isinstance(value, int):
        n = value
    elif isinstance(value, float) and value.is_integer():
        n = int(value)
    elif isinstance(value, str) and _WHOLE_NUMBER.fullmatch(value.strip()):
        n = int(value.strip())
    else:
        raise bad
    if not MIN_MINUTES <= n <= MAX_MINUTES:
        raise bad
    return n


def validate_set_args(args, requested_by=None):
    """The model's arguments -> the service's "set" request. ValueError if bad.

    ``requested_by`` comes from the brain (the chat's origin), never from the
    model's arguments, so a prompt cannot sign a change with someone else's
    name. ``minutes`` is sent only for MAX; AUTO has no lease.
    """
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ValueError("the arguments must be an object")
    mode = args.get("mode")
    mode = mode.strip().lower() if isinstance(mode, str) else None
    if mode not in MODES:
        raise ValueError('mode must be "auto" (hand the case fans back to the BIOS) or "max" '
                         "(all six at 100% for a while); other speeds are not supported")
    reason = _clean(args.get("reason")) if isinstance(args.get("reason"), str) else ""
    if not reason:
        raise ValueError("reason is required: one short sentence on why (the fan service "
                         "logs it)")
    if len(reason) > MAX_REASON:
        raise ValueError(f"reason is {len(reason)} characters; the fan service takes at most "
                         f"{MAX_REASON}")
    req = {"op": "set", "mode": mode}
    if mode == "max":
        req["minutes"] = _parse_minutes(args.get("minutes"))
    who = _clean(requested_by or "")[:MAX_REQUESTED_BY].strip()
    req["requested_by"] = who or DEFAULT_REQUESTED_BY
    req["reason"] = reason
    return req


def _fan_list(ec):
    fans = (ec or {}).get("fans") if isinstance(ec, dict) else None
    return [f for f in fans if isinstance(f, dict)] if isinstance(fans, list) else []


def _fans_line(ec):
    """"Rear 1 1180 rpm 20% | ..." - the EC's live output duty is 0-100."""
    parts = []
    for f in _fan_list(ec):
        bit = f"{f.get('name') or '?'} {_num(f.get('rpm'))} rpm"
        duty = f.get("duty", f.get("duty_pct"))
        if isinstance(duty, (int, float)) and not isinstance(duty, bool) and 0 <= duty <= 100:
            bit += f" {_num(duty)}%"
        elif duty is not None:
            bit += f" duty {duty}"
        parts.append(bit)
    return " | ".join(parts)


def describe_set_result(req, resp):
    """(text, is_error) for the service's reply to a "set" request."""
    mode = req["mode"]
    word = mode.upper()
    err = resp.get("error")
    if err:
        detail = _clean(resp.get("detail") or "")
        if err == "omenfan_tui_running":
            return ("Nothing was changed: the omenfan TUI is in control"
                    + (f" ({detail})" if detail else "") + ". Quit it first - its q key hands "
                    "the fans back to BIOS auto - then ask again. The fan service never drives "
                    "the fans while the TUI runs."), True
        return (f"The fan service did not apply {word}: {_clean(err)}"
                + (f" ({detail})" if detail else "")
                + ". Check omen_status for the current state."), True

    ctrl = resp.get("control") if isinstance(resp.get("control"), dict) else {}
    got = str(ctrl.get("mode") or "").strip().lower()
    ver = ctrl.get("verified") if isinstance(ctrl.get("verified"), dict) else None
    detail = _clean((ver or {}).get("detail") or "")
    fans = _fans_line(resp.get("ec"))
    evidence = f"\nCase fans now: {fans}." if fans else ""
    if ctrl.get("last_error"):
        evidence += f"\nThe service's last error: {_clean(ctrl['last_error'])}."
    raw = "\n\nService reply:\n```json\n" + json.dumps(resp, separators=(",", ":"),
                                                         default=str) + "\n```"

    if got and got != mode:
        return (f"The fan service answered, but it reports mode {got.upper()}, not {word}: the "
                "change did not take." + evidence + raw), True
    if not ver or ver.get("ok") is not True:
        why = (f"could NOT be verified ({detail or 'no detail'})" if ver and ver.get("ok") is False
               else "was not verified (the service reported no read-back)")
        return (f"The fan service sent {word} but the change {why}. Do not tell the admin the fans "
                "changed - check omen_status." + evidence + raw), True
    if mode == "max":
        until = ctrl.get("lease_expires")
        left = ctrl.get("lease_remaining_s")
        mins = (round(left / 60) if isinstance(left, (int, float)) and not isinstance(left, bool)
                else req.get("minutes", DEFAULT_MINUTES))
        hold = (f"until {_fmt_when(until, relative=False)} ({mins} min)" if until
                else f"for {mins} min")
        text = (f"Done and verified: the case fans are at MAX ({detail or 'read back from the EC'}). "
                f"The service holds MAX {hold}, then hands the fans back to BIOS auto; ask for "
                "auto to end it sooner.")
    else:
        text = ("Done and verified: the case fans are back on BIOS auto "
                f"({detail or 'read back from the EC'}).")
    return text + evidence + raw, False


# ---------------------------------------------------------------------------
# omenfan's SensorCollector, imported from the checkout under a private name
# ---------------------------------------------------------------------------

_OMENFAN_LOCK = threading.Lock()


def _forget_package(name):
    for key in [k for k in sys.modules if k == name or k.startswith(name + ".")]:
        sys.modules.pop(key, None)


def load_omenfan(path):
    """Import the sensor stack from the omen-fan-control checkout at ``path``.

    Returns a namespace with SensorCollector, SystemCapabilities and ECDummy.
    The package is loaded as ``_retro_omenfan_<hash of its path>``: no
    ``sys.path`` entry is added, so nothing in the checkout can shadow a module
    the brain imports, and two checkouts never collide. Importing it runs only
    definitions (omenfan's modules have no import-time side effects);
    ``detect()`` is never called. Raises ImportError (or the module's own
    error) when the checkout is missing or broken.
    """
    pkg_dir = os.path.realpath(os.path.join(path, "omenfan"))
    init = os.path.join(pkg_dir, "__init__.py")
    if not os.path.isfile(init):
        raise ImportError(f"no omenfan package in {path}")
    name = "_retro_omenfan_" + hashlib.sha1(pkg_dir.encode("utf-8")).hexdigest()[:12]
    with _OMENFAN_LOCK:
        try:
            pkg = sys.modules.get(name)
            if pkg is None:
                spec = importlib.util.spec_from_file_location(
                    name, init, submodule_search_locations=[pkg_dir])
                if spec is None or spec.loader is None:
                    raise ImportError(f"cannot load {init}")
                pkg = importlib.util.module_from_spec(spec)
                sys.modules[name] = pkg
                spec.loader.exec_module(pkg)
            sensors = importlib.import_module(name + ".sensors")
            detect = importlib.import_module(name + ".detect")
            ec = importlib.import_module(name + ".ec")
            return types.SimpleNamespace(
                SensorCollector=sensors.SensorCollector,
                SystemCapabilities=detect.SystemCapabilities,
                ECDummy=ec.ECDummy,
                version=str(getattr(pkg, "__version__", "") or ""),
                path=os.path.dirname(pkg_dir),
            )
        except BaseException:
            _forget_package(name)
            raise


def _read(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return default


def _read_int(path):
    try:
        return int(_read(path, "x"))
    except ValueError:
        return None


_SKIP_BLOCK = ("loop", "ram", "zram", "dm-")
LSBLK = ["lsblk"]
LSBLK_TIMEOUT = 3.0
# Children that would not die after a timeout and a SIGKILL (stuck in the
# kernel: a hung disk under lsblk, a GPU off the bus under nvidia-smi). Kept
# referenced, never waited for without a bound, and never started twice.
_ABANDONED = []


def _run_bounded(cmd, timeout):
    """(returncode, stdout, stderr) of `cmd`, bounded for real.

    subprocess.run(timeout=) kills a timed-out child and then waits for it
    WITHOUT a bound, so a child stuck in uninterruptible sleep pins the caller
    for good. Here the wait after the kill is one second; a child that is
    still alive then is abandoned (and remembered) and TimeoutExpired raised."""
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            _ABANDONED.append(proc)
        raise
    return proc.returncode, out, err


def _stuck(name):
    """The pid of a still-living abandoned `name` child, else None."""
    for p in list(_ABANDONED):
        if p.poll() is not None:
            _ABANDONED.remove(p)
        elif os.path.basename(str(p.args[0] if isinstance(p.args, (list, tuple)) else p.args)) \
                == name:
            return p.pid
    return None


def _block_devices():
    """[(name, size, model)] the way omenfan's detect() gets them: lsblk.

    /sys/block is the fallback - its SCSI model field stops at 16 characters
    ("Fanxiang S101Q 4" for the 4 TB disk). SensorCollector matches a mount's
    device by stripping trailing digits and 'p', which turns nvme0n1p2 into
    "nvme0n", so that alias is listed too, or an NVMe disk never gets a model.
    """
    rows = []
    try:
        if _stuck(os.path.basename(LSBLK[0])) is not None:
            raise OSError("an earlier lsblk is still stuck")     # straight to /sys/block
        rc, out, _ = _run_bounded(list(LSBLK) + ["-d", "-n", "-o", "NAME,SIZE,MODEL"],
                                  LSBLK_TIMEOUT)
        if rc == 0:
            for line in out.splitlines():
                parts = line.split(None, 2)
                if len(parts) >= 2 and not parts[0].startswith(_SKIP_BLOCK):
                    rows.append((parts[0], parts[1], parts[2].strip() if len(parts) > 2 else ""))
    except (OSError, subprocess.SubprocessError):
        rows = []
    if not rows:
        try:
            devs = sorted(os.listdir("/sys/block"))
        except OSError:
            devs = []
        for dev in devs:
            if not dev.startswith(_SKIP_BLOCK):
                sectors = _read_int(f"/sys/block/{dev}/size") or 0
                rows.append((dev, f"{sectors * 512 / 1024 ** 3:.0f}G",
                             _read(f"/sys/block/{dev}/device/model")))
    out = list(rows)
    for dev, size, model in rows:
        alias = dev.rstrip("0123456789p")
        if alias and alias != dev:
            out.append((alias, size, model))
    return out


def build_caps(of):
    """omenfan's SystemCapabilities, built explicitly - detect() is never called.

    EC "none" (the EC is the root service's business), WMI unavailable, no
    hwmon fans, and has_nvidia False because the GPU is read once, with its
    power cap, by read_gpus(). Only fields this checkout's dataclass actually
    has are set, so a newer omenfan with extra fields still loads.
    """
    caps = of.SystemCapabilities()
    uname = os.uname()
    model = ""
    for line in _read("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            model = line.split(":", 1)[1].strip()
            break
    ram_gb = 0.0
    for line in _read("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            ram_gb = round(int(line.split()[1]) / 1048576, 1)
            break
    distro = ""
    for line in _read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            distro = line.split("=", 1)[1].strip().strip('"')
    try:
        nets = [n for n in sorted(os.listdir("/sys/class/net"))
                if n != "lo" and not n.startswith(("veth", "br-", "docker", "virbr", "vnet"))]
    except OSError:
        nets = []
    product = _read("/sys/class/dmi/id/product_name")
    values = {
        "product_name": product,
        "board_name": _read("/sys/class/dmi/id/board_name"),
        "is_omen": "OMEN" in product.upper(),
        "ec_method": "none",
        "wmi_available": False,
        "wmi_path": "",
        "fan_count": 0,
        "cpu_model": model,
        "cpu_cores": os.cpu_count() or 0,
        "total_ram_gb": ram_gb,
        "has_nvidia": False,
        "nvidia_name": "",
        "hwmon_devices": {},
        "hwmon_fans": [],
        "has_hwmon_fans": False,
        "network_interfaces": nets,
        "block_devices": _block_devices(),
        "has_battery": bool(glob.glob("/sys/class/power_supply/BAT*")),
        "hostname": _read("/etc/hostname") or uname.nodename,
        "kernel": uname.release,
        "distro": distro,
    }
    for key, value in values.items():
        if hasattr(caps, key):
            setattr(caps, key, value)
    return caps


def _r(value, nd=1):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if f != f or f in (float("inf"), float("-inf")):
        return None
    return round(f, nd) if nd else int(round(f))


def _collector_snapshot(sc):
    """A SensorCollector's latest readings as plain JSON-able dicts."""
    out = {}
    si = getattr(sc, "sysinfo", None)
    if si is not None:
        out["system"] = {
            "hostname": getattr(si, "hostname", ""), "kernel": getattr(si, "kernel", ""),
            "distro": getattr(si, "distro", ""), "uptime_s": _r(getattr(si, "uptime_sec", None), 0),
            "cpu_model": getattr(si, "cpu_model", ""), "cpu_cores": getattr(si, "cpu_cores", None),
            "ram_gb": _r(getattr(si, "ram_gb", None), 1),
        }
    cpu = getattr(sc, "cpu", None)
    if cpu is not None:
        out["cpu"] = {
            "usage_pct": _r(getattr(cpu, "usage_pct", None), 1),
            "per_core_pct": [_r(x, 0) for x in (getattr(cpu, "per_core_pct", None) or [])],
            "freq_avg_mhz": _r(getattr(cpu, "freq_mhz", None), 0),
            "freq_min_mhz": _r(getattr(cpu, "freq_min_mhz", None), 0),
            "freq_max_mhz": _r(getattr(cpu, "freq_max_mhz", None), 0),
            "load": [_r(getattr(cpu, k, None), 2) for k in ("load_1", "load_5", "load_15")],
            "procs_running": getattr(cpu, "proc_running", None),
            "procs_total": getattr(cpu, "proc_total", None),
            "governor": getattr(cpu, "governor", ""),
        }
    mem = getattr(sc, "memory", None)
    if mem is not None:
        kb = 1048576.0

        def gb(attr):
            v = getattr(mem, attr, None)
            return _r(v / kb, 1) if isinstance(v, (int, float)) else None

        out["memory"] = {
            "total_gb": gb("total_kb"), "used_gb": gb("used_kb"),
            "used_pct": _r(getattr(mem, "used_pct", None), 1),
            "available_gb": gb("available_kb"), "cached_gb": gb("cached_kb"),
            "buffers_gb": gb("buffers_kb"), "shared_gb": gb("shared_kb"),
            "dirty_mb": _r((getattr(mem, "dirty_kb", 0) or 0) / 1024.0, 0),
            "swap_total_gb": gb("swap_total_kb"), "swap_used_gb": gb("swap_used_kb"),
            "swap_used_pct": _r(getattr(mem, "swap_used_pct", None), 1),
        }
    disks = getattr(sc, "disks", None) or []
    out["disks"] = [{
        "mount": getattr(d, "mount", ""), "device": getattr(d, "device", ""),
        "model": getattr(d, "model", ""), "total_gb": _r(getattr(d, "total_gb", None), 1),
        "used_gb": _r(getattr(d, "used_gb", None), 1), "used_pct": _r(getattr(d, "used_pct", None), 1),
        "temp_c": getattr(d, "temp_c", None) or None,
    } for d in disks]
    dio = getattr(sc, "disk_io", None)
    if dio is not None:
        out["disk_io"] = {"read_Bps": _r(getattr(dio, "read_bytes_sec", None), 0),
                          "write_Bps": _r(getattr(dio, "write_bytes_sec", None), 0)}
    out["net"] = [{"name": getattr(n, "name", ""),
                   "rx_Bps": _r(getattr(n, "rx_bytes_sec", None), 0),
                   "tx_Bps": _r(getattr(n, "tx_bytes_sec", None), 0)}
                  for n in (getattr(sc, "net_interfaces", None) or [])]
    bat = getattr(sc, "battery", None)
    if bat is not None:
        out["battery"] = {"capacity_pct": getattr(bat, "capacity_pct", None),
                          "status": getattr(bat, "status", ""),
                          "power_w": _r(getattr(bat, "power_w", None), 1)}
    return out


def sample_sensors(path):
    """Two SensorCollector refreshes SAMPLE_INTERVAL apart (rates are deltas).

    A fresh collector per call: omenfan disables a sensor for good after three
    failures, which a long-lived collector in the brain would inherit forever.
    Blocking - run it in a thread. Returns the readings plus "source".
    """
    of = load_omenfan(path)
    sc = of.SensorCollector(build_caps(of))
    ec = of.ECDummy()
    sc.refresh(ec)
    time.sleep(SAMPLE_INTERVAL)
    sc.refresh(ec)
    snap = _collector_snapshot(sc)
    snap["source"] = f"omenfan {of.version or '?'} SensorCollector ({of.path})"
    return snap


def snapshot_from_state(state):
    """The dashboard collector's copy of the same readings (it runs omenfan too)."""
    out = {}
    h = state.get("host") if isinstance(state.get("host"), dict) else None
    if h:
        out["system"] = {"hostname": h.get("hostname", ""), "kernel": h.get("kernel", ""),
                         "distro": h.get("distro", ""), "uptime_s": h.get("uptime_sec"),
                         "cpu_model": h.get("cpu_model", ""), "cpu_cores": h.get("cpu_cores"),
                         "ram_gb": h.get("ram_gb")}
    c = state.get("cpu") if isinstance(state.get("cpu"), dict) else None
    if c:
        load = c.get("load") if isinstance(c.get("load"), list) else []
        out["cpu"] = {"usage_pct": c.get("usage_pct"), "per_core_pct": c.get("per_core_pct") or [],
                      "freq_avg_mhz": c.get("freq_mhz"), "freq_max_mhz": c.get("freq_max_mhz"),
                      "load": load, "procs_running": c.get("proc_running"),
                      "procs_total": c.get("proc_total"), "governor": c.get("governor", "")}
    m = state.get("memory") if isinstance(state.get("memory"), dict) else None
    if m:
        out["memory"] = {k: m.get(k) for k in ("total_gb", "used_gb", "used_pct", "cached_gb",
                                                 "swap_total_gb", "swap_used_pct")}
    if isinstance(state.get("disks"), list):
        out["disks"] = [{k: d.get(k) for k in ("mount", "model", "total_gb", "used_gb",
                                                "used_pct", "temp_c")}
                        for d in state["disks"] if isinstance(d, dict)]
    if isinstance(state.get("disk_io"), dict):
        out["disk_io"] = {"read_Bps": state["disk_io"].get("read_bps"),
                          "write_Bps": state["disk_io"].get("write_bps")}
    if isinstance(state.get("net"), list):
        out["net"] = [{"name": n.get("name"), "rx_Bps": n.get("rx_bps"), "tx_Bps": n.get("tx_bps")}
                      for n in state["net"] if isinstance(n, dict)]
    return out


# ---------------------------------------------------------------------------
# hwmon temperatures (every sensor) and the GPU
# ---------------------------------------------------------------------------

def _natural(path):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", os.path.basename(path))]


def _milli(path):
    v = _read_int(path)
    return None if v is None else round(v / 1000.0, 1)


def read_hwmon(root=None):
    """Every hwmon temperature with its label, high/crit marks and alarm.

    Each device separately, so the four spd5118 DIMM sensors stay four (the
    TUI keys hwmon by name and shows one). Fan inputs are read too, except on
    the ACPI-backed devices (see _ACPI_BACKED_FANS).
    """
    root = root or HWMON_ROOT
    chips = []
    for path in sorted(glob.glob(os.path.join(root, "hwmon*")), key=_natural):
        name = _read(os.path.join(path, "name")) or os.path.basename(path)
        temps = []
        for f in sorted(glob.glob(os.path.join(path, "temp*_input")), key=_natural):
            c = _milli(f)
            if c is None:
                continue
            base = f[: -len("_input")]
            t = {"label": _read(base + "_label") or os.path.basename(base), "c": c}
            for key, suffix in (("high", "_max"), ("crit", "_crit")):
                mark = _milli(base + suffix)
                if mark is not None and 0 < mark < 250:
                    t[key] = mark
            flagged = any(_read_int(base + s) == 1 for s in ("_alarm", "_max_alarm", "_crit_alarm"))
            if flagged or ("high" in t and c >= t["high"]):
                t["alarm"] = True
            temps.append(t)
        fans = []
        if name not in _ACPI_BACKED_FANS:
            for f in sorted(glob.glob(os.path.join(path, "fan*_input")), key=_natural):
                rpm = _read_int(f)
                if rpm is not None:
                    base = f[: -len("_input")]
                    fans.append({"label": _read(base + "_label") or os.path.basename(base),
                                 "rpm": rpm})
        if temps or fans:
            chips.append({"hwmon": os.path.basename(path), "name": name,
                          "temps": temps, "fans": fans})
    return chips


def _gpu_value(raw):
    s = raw.strip()
    if not s or s.startswith("[") or s.upper() in ("N/A", "NOT SUPPORTED"):
        return None
    try:
        f = float(s)
    except ValueError:
        return s
    return int(f) if f.is_integer() else f


def _parse_gpu_csv(out, fields):
    gpus = []
    for line in out.splitlines():
        if not line.strip():
            continue
        vals = [_gpu_value(p) for p in line.split(",")]
        if len(vals) < len(fields):
            continue
        row = dict(zip(fields, vals))
        if len(vals) > len(fields):           # a comma inside the name
            extra = len(vals) - len(fields)
            row["name"] = ",".join(str(v) for v in vals[1:2 + extra])
            row.update(zip(fields[2:], vals[2 + extra:]))
        cap = row.get("enforced.power.limit") or row.get("power.limit")
        g = {
            "index": row.get("index"), "name": row.get("name"),
            "temp_c": row.get("temperature.gpu"), "fan_pct": row.get("fan.speed"),
            "util_pct": row.get("utilization.gpu"), "mem_util_pct": row.get("utilization.memory"),
            "power_w": row.get("power.draw"), "power_cap_w": cap,
            "power_default_w": row.get("power.default_limit"),
            "vram_used_mb": row.get("memory.used"), "vram_total_mb": row.get("memory.total"),
            "clock_core_mhz": row.get("clocks.current.graphics"),
            "clock_mem_mhz": row.get("clocks.current.memory"),
            "clock_core_max_mhz": row.get("clocks.max.graphics"),
            "pstate": row.get("pstate"), "driver": row.get("driver_version"),
        }
        reasons = row.get("clocks_event_reasons.active")
        if isinstance(reasons, str):
            try:
                bits = int(reasons, 16)
                g["clock_limits"] = [n for b, n in _GPU_LIMITS if bits & b]
            except ValueError:
                pass
        gpus.append({k: v for k, v in g.items() if v is not None})
    return gpus


# An nvidia-smi that timed out and would not die: (process, started, its loop).
_GPU_STUCK = None


async def read_gpus():
    """nvidia-smi, the full field set first and a basic set on an older driver.

    Run on the event loop, never in an executor thread (2026-11-30 review):
    subprocess.run(timeout=) kills a timed-out child and then waits for it
    without a bound, and an nvidia-smi stuck in the driver - a GPU that fell
    off the bus, the very case the timeout is for (host-issues-log 11-18: a
    Xid 79 inside a poller's ioctl) - never dies. Every omen_status call then
    pinned one more default-executor thread, and after 28 of them the brain's
    executor, and with it getaddrinfo for every Ollama backend, was full. Now a
    timed-out nvidia-smi is killed and LEFT to the loop's child watcher, and
    while it lingers no second one is started."""
    global _GPU_STUCK
    loop = asyncio.get_running_loop()
    if _GPU_STUCK is not None:
        proc, since, owner = _GPU_STUCK
        if proc.returncode is None and owner is loop:
            raise RuntimeError(f"an earlier nvidia-smi (pid {proc.pid}, started "
                               f"{time.time() - since:.0f} s ago) is still stuck in the driver, "
                               "so no new one was started (has the GPU fallen off the bus?)")
        _GPU_STUCK = None
    last = "nvidia-smi returned nothing"
    for fields in (_GPU_FIELDS, _GPU_FIELDS_BASIC):
        cmd = list(NVIDIA_SMI) + ["--query-gpu=" + ",".join(fields),
                                  "--format=csv,noheader,nounits"]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except FileNotFoundError:
            raise RuntimeError("nvidia-smi is not installed") from None
        except OSError as e:
            raise RuntimeError(f"nvidia-smi cannot start: {e.strerror or e}") from None
        try:
            out, err = await asyncio.wait_for(proc.communicate(), GPU_TIMEOUT)
        except (asyncio.TimeoutError, asyncio.CancelledError) as e:
            try:
                proc.kill()            # not awaited: a child stuck in the driver cannot die
            except ProcessLookupError:
                pass
            if proc.returncode is None:
                _GPU_STUCK = (proc, time.time(), loop)
            if isinstance(e, asyncio.CancelledError):
                raise
            raise RuntimeError(f"nvidia-smi did not answer within {GPU_TIMEOUT:g} s and was "
                               f"killed (pid {proc.pid}; has the GPU fallen off the bus?)") from None
        out = out.decode("utf-8", "replace")
        err = err.decode("utf-8", "replace")
        if proc.returncode == 0:
            gpus = _parse_gpu_csv(out, fields)
            if gpus:
                return gpus
            last = "nvidia-smi listed no GPU"
        else:
            last = (err or out or "").strip().splitlines()[-1:] or [f"exit {proc.returncode}"]
            last = f"nvidia-smi failed: {last[0][:160]}"
    raise RuntimeError(last)


def read_state(path=None):
    """The dashboard collector's state.json and its age in seconds."""
    path = path or STATE_PATH
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
    except FileNotFoundError:
        raise RuntimeError(f"{path} is missing - retro-dashboard-collector is not "
                           "running") from None
    except (OSError, ValueError) as e:
        raise RuntimeError(f"{path} is unreadable: {e}") from None
    if not isinstance(state, dict):
        raise RuntimeError(f"{path} is not a JSON object")
    try:
        age = max(0.0, time.time() - float(state.get("ts") or 0))
    except (TypeError, ValueError):
        age = None
    return state, age


# ---------------------------------------------------------------------------
# omen_status: gather everything, then text + JSON
# ---------------------------------------------------------------------------

async def _service_status():
    try:
        return await service_request({"op": "status"}, STATUS_TIMEOUT), None
    except (ServiceDown, ServiceError) as e:
        return None, str(e)


# Thread sources whose last call has not returned: name -> monotonic start.
_THREAD_BUSY = {}
_THREAD_LOCK = threading.Lock()


async def _in_thread(fn, *args, timeout=15.0):
    """(result, None) or (None, why). Bounded: a hung sysfs read costs this one
    source, not the whole answer.

    A timed-out thread cannot be stopped - it keeps its executor worker until
    the read returns - so a source whose previous call is still running is not
    started again: one stuck read pins one thread, never one per omen_status
    call (28 of them fill the brain's default executor, and getaddrinfo for
    every Ollama backend queues behind them)."""
    name = getattr(fn, "__name__", "source")
    state = {"started": False, "abandoned": False}
    with _THREAD_LOCK:
        since = _THREAD_BUSY.get(name)
        if since is not None:
            return None, (f"an earlier {name} call is still running "
                          f"({time.monotonic() - since:.0f} s), so no new one was started")
        _THREAD_BUSY[name] = time.monotonic()

    def run():
        with _THREAD_LOCK:
            if state["abandoned"]:
                return None
            state["started"] = True
        try:
            return fn(*args)
        finally:
            with _THREAD_LOCK:
                _THREAD_BUSY.pop(name, None)

    try:
        return await asyncio.wait_for(asyncio.to_thread(run), timeout), None
    except asyncio.TimeoutError:
        return None, f"no answer within {timeout:g} s"
    except Exception as e:  # noqa: BLE001 - every source fails soft
        return None, str(e) or type(e).__name__
    finally:
        with _THREAD_LOCK:
            if not state["started"]:          # never ran (cancelled in the queue)
                state["abandoned"] = True
                _THREAD_BUSY.pop(name, None)


async def _in_task(coro, timeout):
    """(result, None) or (None, why) for a coroutine source, bounded."""
    try:
        return await asyncio.wait_for(coro, timeout), None
    except asyncio.TimeoutError:
        return None, f"no answer within {timeout:g} s"
    except Exception as e:  # noqa: BLE001 - every source fails soft
        return None, str(e) or type(e).__name__


def _host_summary(state, age):
    out = {"age_s": _r(age, 0), "stale": age is None or age > STATE_STALE_SEC}
    fl = state.get("fleet")
    if isinstance(fl, dict):
        nodes = [n for n in fl.get("nodes") or [] if isinstance(n, dict)]
        out["fleet"] = {"up": fl.get("up"), "total": fl.get("total"),
                        "boxes": [{"label": n.get("label"), "ip": n.get("ip"), "up": n.get("up")}
                                  for n in nodes]}
    sv = state.get("services")
    if isinstance(sv, dict):
        out["services"] = {"up": sv.get("up"), "total": sv.get("total"),
                           "degraded": sv.get("degraded") or []}
    ag = state.get("agents")
    if isinstance(ag, dict):
        out["chat"] = {"daemon": (ag.get("daemon") or {}).get("state"),
                       "brain": (ag.get("brain") or {}).get("state"),
                       "queue": ag.get("queue") or {}, "runs": len(ag.get("runs") or [])}
    px = state.get("pxe")
    if isinstance(px, dict):
        out["pxe"] = {"serving": px.get("serving"), "state": px.get("state"),
                      "holds": px.get("hold_count")}
    gi = state.get("gameindex")
    if isinstance(gi, dict):
        out["favourites"] = {"phase": gi.get("phase"), "ok": gi.get("ok"),
                             "servers_known": gi.get("servers_known")}
    rm = state.get("remote")
    if isinstance(rm, dict):
        who = [k for k, label in (("crd", "Chrome RD"), ("rdp", "RDP"))
               if (rm.get(k) or {}).get("state") == "connected"]
        out["remote"] = {"connected": who, "console_user": (rm.get("console") or {}).get("user")}
    sites = state.get("sites")
    if isinstance(sites, dict) and len(json.dumps(sites, default=str)) <= 1500:
        out["sites"] = sites
    return out


def _gameservers_summary(state):
    g = state.get("gameservers")
    if not isinstance(g, dict):
        return None
    servers = [s for s in g.get("servers") or [] if isinstance(s, dict)]
    return {
        "up": g.get("up"), "total": g.get("total"), "players": g.get("players"),
        "humans": g.get("humans"), "bots": g.get("bots"), "down": g.get("down") or [],
        "error": g.get("error"), "stale_s": g.get("stale_sec"),
        "servers": [{"label": s.get("label"), "up": s.get("up"), "map": s.get("map"),
                     "players": s.get("players"), "bots": s.get("bots"),
                     "max": s.get("max_players"), "port": s.get("port")} for s in servers],
    }


def _temps_summary(chips):
    """Grouped view of read_hwmon(): CPU package/cores, DIMMs, the rest, alerts."""
    out = {"cpu_package_c": None, "cpu_cores_c": None, "dimms": [], "other": [], "alerts": []}
    cores = []
    for chip in chips:
        name = chip["name"]
        for t in chip["temps"]:
            label = t["label"]
            if name in ("coretemp", "k10temp", "zenpower"):
                if label.startswith(("Package", "Tctl", "Tdie")) and out["cpu_package_c"] is None:
                    out["cpu_package_c"] = t["c"]
                    out["cpu_high_c"] = t.get("high")
                elif label.startswith("Core"):
                    cores.append((t["c"], label))
                else:
                    out["other"].append({"chip": name, "hwmon": chip["hwmon"], **t})
            elif name.startswith(_DIMM_CHIPS):
                out["dimms"].append({"chip": name, "hwmon": chip["hwmon"], **t})
            else:
                out["other"].append({"chip": name, "hwmon": chip["hwmon"], **t})
            high = t.get("high")
            where = f"{name} {chip['hwmon']} {label}"
            if t.get("alarm"):
                out["alerts"].append(f"{where} at {t['c']:g} C - alarm"
                                     + (f" (high mark {high:g} C)" if high else ""))
            elif high and high - t["c"] <= 2.0:
                out["alerts"].append(f"{where} at {t['c']:g} C is within 2 C of its "
                                     f"{high:g} C high mark")
    if cores:
        hot = max(cores)
        out["cpu_cores_c"] = {"min": min(c for c, _ in cores), "max": hot[0], "hottest": hot[1],
                              "avg": round(sum(c for c, _ in cores) / len(cores), 1)}
    out["fans"] = [{"chip": chip["name"], "hwmon": chip["hwmon"], **f}
                   for chip in chips for f in chip["fans"]]
    return out


async def gather_status():
    """Everything omen_status reports, as one JSON-able dict. Never raises."""
    errors = []
    (svc, svc_err), (sens, sens_err), (gpus, gpu_err), (chips, hw_err), (st, st_err) = \
        await asyncio.gather(_service_status(),
                             _in_thread(sample_sensors, omenfan_path(),
                                        timeout=SAMPLE_INTERVAL + 10.0),
                             _in_task(read_gpus(), timeout=2 * GPU_TIMEOUT + 2.0),
                             _in_thread(read_hwmon, timeout=10.0),
                             _in_thread(read_state, timeout=5.0))
    state, age = st if st else (None, None)
    fresh = state is not None and age is not None and age <= STATE_STALE_SEC
    data = {"generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "fan_service": {"socket": socket_path(), "up": svc is not None and not svc.get("error"),
                            "error": svc_err or (svc or {}).get("error"), "status": svc},
            "sources": {}}

    if sens is not None:
        data.update({k: v for k, v in sens.items() if k != "source"})
        data["sources"]["sensors"] = sens.get("source")
    else:
        errors.append(f"omenfan sensors: {sens_err}")
        if state is not None:
            data.update(snapshot_from_state(state))
            data["sources"]["sensors"] = (f"dashboard collector state.json ({_r(age, 0)} s old) - "
                                          f"the omenfan import failed: {sens_err}")
        else:
            data["sources"]["sensors"] = f"unavailable: {sens_err}"

    if gpus is not None:
        data["gpu"] = gpus
        data["sources"]["gpu"] = "nvidia-smi"
    else:
        errors.append(f"gpu: {gpu_err}")
        if fresh and isinstance(state.get("gpu"), dict):
            data["gpu"] = [dict(state["gpu"], note="from the dashboard collector")]
            data["sources"]["gpu"] = f"dashboard collector ({gpu_err})"
        else:
            data["gpu_error"] = gpu_err

    if chips is not None:
        data["temps"] = _temps_summary(chips)
        data["sources"]["temps"] = f"hwmon ({len(chips)} devices)"
    else:
        errors.append(f"hwmon: {hw_err}")

    if state is not None:
        data["host"] = _host_summary(state, age)
        data["gameservers"] = _gameservers_summary(state)
        data["sources"]["host"] = f"{STATE_PATH} ({_r(age, 0)} s old)"
    else:
        errors.append(f"host state: {st_err}")
        data["host_error"] = st_err

    if not data.get("system", {}).get("board"):
        data.setdefault("system", {})["board"] = _read("/sys/class/dmi/id/board_name")
    data["errors"] = errors
    return data


# --- text ---------------------------------------------------------------------

def _num(v, nd=0):
    if v is None:
        return "?"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"{v:.{nd}f}" if nd else f"{round(v):d}"
    return str(v)


def _fmt_rate(bps):
    if not isinstance(bps, (int, float)):
        return "?"
    for unit, div in (("GB/s", 1e9), ("MB/s", 1e6), ("KB/s", 1e3)):
        if bps >= div:
            return f"{bps / div:.1f} {unit}"
    return f"{bps:.0f} B/s"


def _fmt_dur(sec):
    if not isinstance(sec, (int, float)):
        return "?"
    s = int(sec)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if d:
        return f"{d}d{h:02d}h"
    if h:
        return f"{h}h{m:02d}m"
    return f"{m}m{s:02d}s" if m else f"{s}s"


def _when(value):
    """Epoch seconds or ISO-8601 -> an aware local datetime, else None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.datetime.fromtimestamp(float(value)).astimezone()
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str) and value.strip():
        s = value.strip()
        try:
            dt = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            try:
                return _when(float(s))
            except ValueError:
                return None
        return dt.astimezone()
    return None


def _fmt_when(value, relative=True):
    dt = _when(value)
    if dt is None:
        return str(value) if value not in (None, "") else "?"
    now = datetime.datetime.now().astimezone()
    text = dt.strftime("%H:%M:%S") if dt.date() == now.date() else dt.strftime("%Y-%m-%d %H:%M")
    mins = (dt - now).total_seconds() / 60.0
    if relative and mins > 0.5:
        text += f" ({mins:.0f} min from now)"
    return text


def _service_lines(fs):
    path = fs.get("socket")
    st = fs.get("status")
    if st is None:
        return [f"Fan service: NOT AVAILABLE ({fs.get('error') or 'no answer'}). The case-fan "
                "RPMs, fan duty and EC temperatures come only from it; everything below is still "
                "live. It is installed with scripts/omen/install-omen-fan-service.sh (needs sudo)."]
    if st.get("error"):
        detail = _clean(st.get("detail") or "")
        return [f"Fan service: running, but it answered the status request with an error: "
                f"{_clean(st['error'])}" + (f" ({detail})" if detail else "")
                + ". No case-fan or EC readings this time; everything below is still live."]
    svc = st.get("service") if isinstance(st.get("service"), dict) else {}
    lines = [f"Fan service (root, {path}): v{svc.get('version') or '?'}, up "
             f"{_fmt_dur(svc.get('uptime_s'))}, board {st.get('board') or '?'}"]
    ctrl = st.get("control") if isinstance(st.get("control"), dict) else {}
    if ctrl.get("available") is False or st.get("unsupported"):
        lines.append("  Fan control: NOT available on this board"
                     + (f" - {_clean(st['unsupported'])}" if st.get("unsupported") else ""))
    mode = str(ctrl.get("mode") or "?").lower()
    what = {"max": "MAX - all six case fans at 100%", "auto": "AUTO - the BIOS fan curve"}
    tui_on = bool(ctrl.get("tui_running"))
    if tui_on:
        # While the omenfan TUI runs it drives the fans itself, so the service's own mode is
        # only what it last set or still owes - not what the fans are doing. Seen live
        # 2026-12-01: a headline "Control: AUTO" while the TUI held all six fans at 100%.
        tui = _clean(ctrl.get("tui") or "")
        lines.append("  Control: the omenfan TUI is running" + (f" ({tui})" if tui else "")
                     + " and drives the fans itself; the service will not change the fans "
                     "until it quits. The case-fan readings below are live.")
    line = f"  {'Service setting' if tui_on else 'Control'}: {what.get(mode, mode.upper())}"
    if ctrl.get("since"):
        line += f", since {_fmt_when(ctrl['since'])}"
    if mode == "max":
        left = ctrl.get("lease_remaining_s")
        if ctrl.get("lease_expires"):
            line += f"; held until {_fmt_when(ctrl['lease_expires'])}"
        elif isinstance(left, (int, float)):
            line += f"; held {left / 60:.0f} more min"
        line += ", then back to BIOS auto"
    if ctrl.get("requested_by"):
        line += f"; set by {_clean(ctrl['requested_by'])}"
        if ctrl.get("reason"):
            line += f': "{_clean(ctrl["reason"])}"'
    lines.append(line)
    ver = ctrl.get("verified") if isinstance(ctrl.get("verified"), dict) else None
    if ver is not None:
        ok = {True: "OK", False: "NOT OK"}.get(ver.get("ok"), "pending")
        lines.append(f"  Last change verified: {ok}"
                     + (f" - {_clean(ver['detail'])}" if ver.get("detail") else ""))
    if ctrl.get("firmware_fan_max") is not None:
        lines.append("  Firmware fan-max (WMI 0x27, read through hp-wmi): "
                     + ("ON" if ctrl["firmware_fan_max"] else "off"))
    if ctrl.get("auto_owed"):
        if tui_on and not ctrl.get("last_error"):
            # The service's start-up AUTO waits for the TUI by design; nothing is failing.
            lines.append("  Owed: a hand-back to BIOS auto, sent once the omenfan TUI quits (the "
                         "TUI normally hands the fans back to BIOS auto itself when it exits).")
        else:
            lines.append("  WARNING: a hand-back to BIOS auto is owed and not yet delivered; the "
                         "service keeps retrying it.")
    if ctrl.get("last_error"):
        lines.append(f"  Last error: {_clean(ctrl['last_error'])}")
    ec = st.get("ec") if isinstance(st.get("ec"), dict) else None
    if ec is None or ec.get("ok") is False:
        why = (ec or {}).get("error") or "no EC data in the reply"
        lines.append(f"  EC: no readings - {_clean(why)}")
        return lines
    fans = _fans_line(ec)
    if fans:
        lines.append(f"  Case fans (EC duty 0-100): {fans}")
    temps = ec.get("temps") if isinstance(ec.get("temps"), dict) else {}
    if temps:
        bits = []
        for k, v in temps.items():
            vals = v if isinstance(v, list) else [v]
            bits.append(f"{k} " + "/".join(_num(x) for x in vals))
        note = _clean(ec.get("note") or "only the fan registers are verified on this board")
        lines.append("  EC temps C: " + ", ".join(bits) + f" ({note})")
    if ec.get("heartbeat") is not None:
        lines.append(f"  EC heartbeat: {ec['heartbeat']}")
    return lines


def _gpu_line(g):
    line = f"GPU {g.get('index', 0)} {g.get('name') or '?'}: {_num(g.get('temp_c'))} C"
    if g.get("fan_pct") is not None:
        line += f", fan {_num(g['fan_pct'])}%"
    line += f", util {_num(g.get('util_pct'))}%"
    if g.get("mem_util_pct") is not None:
        line += f" (memory {_num(g['mem_util_pct'])}%)"
    p, cap = g.get("power_w"), g.get("power_cap_w")
    if isinstance(p, (int, float)):
        line += f", {p:.0f} W"
        if isinstance(cap, (int, float)) and cap:
            line += f" of the {cap:.0f} W cap ({100 * p / cap:.0f}%"
            d = g.get("power_default_w")
            line += f"; stock {d:.0f} W)" if isinstance(d, (int, float)) and d != cap else ")"
    if g.get("clock_core_mhz") is not None:
        line += f", core {_num(g['clock_core_mhz'])}"
        if g.get("clock_core_max_mhz"):
            line += f"/{_num(g['clock_core_max_mhz'])}"
        line += " MHz"
    if g.get("clock_mem_mhz") is not None:
        line += f", memory {_num(g['clock_mem_mhz'])} MHz"
    if g.get("vram_total_mb"):
        line += f", VRAM {_num(g.get('vram_used_mb'))}/{_num(g['vram_total_mb'])} MiB"
    if g.get("pstate"):
        line += f", {g['pstate']}"
    if g.get("driver"):
        line += f", driver {g['driver']}"
    if g.get("clock_limits"):
        line += f"; clocks limited by: {', '.join(g['clock_limits'])}"
    if g.get("note"):
        line += f" [{g['note']}]"
    return line


def _temps_lines(t):
    parts = []
    if t.get("cpu_package_c") is not None:
        bit = f"CPU package {t['cpu_package_c']:g} C"
        if t.get("cpu_high_c"):
            bit += f" (high {t['cpu_high_c']:g})"
        parts.append(bit)
    cores = t.get("cpu_cores_c")
    if cores:
        parts.append(f"cores {cores['min']:g}-{cores['max']:g} C (hottest {cores['hottest']})")
    if t.get("dimms"):
        d = t["dimms"]
        marks = []
        if d[0].get("high"):
            marks.append(f"high {d[0]['high']:g}")
        if d[0].get("crit"):
            marks.append(f"crit {d[0]['crit']:g}")
        parts.append(f"DIMMs ({d[0]['chip']} x{len(d)}): " + " / ".join(f"{x['c']:g}" for x in d)
                     + " C" + (f" ({', '.join(marks)})" if marks else ""))
    others = {}
    for o in t.get("other") or []:
        others.setdefault(o["chip"], []).append(f"{o['c']:g}")
    parts.extend(f"{chip} {'/'.join(v)} C" for chip, v in others.items())
    lines = ["Temperatures (hwmon): " + (" | ".join(parts) if parts else "none readable")]
    lines.extend(f"  ALERT: {a}" for a in t.get("alerts") or [])
    fans = [f for f in t.get("fans") or [] if f.get("rpm")]
    if fans:
        lines.append("hwmon fans: " + ", ".join(f"{f['chip']} {f['label']} {f['rpm']} rpm"
                                                for f in fans))
    return lines


def _host_lines(h, gs):
    lines = []
    head = f"Host state (dashboard collector, {_num(h.get('age_s'))} s old"
    head += ", STALE - the collector may have stopped):" if h.get("stale") else "):"
    bits = []
    fl = h.get("fleet")
    if fl:
        up = [b for b in fl.get("boxes") or [] if b.get("up")]
        bit = f"retro boxes answering {_num(fl.get('up'))}/{_num(fl.get('total'))}"
        bit += (" (" + ", ".join(f"{b.get('label')} {b.get('ip')}" for b in up) + ")" if up
                else " (the fleet is powered on demand; all off is normal)")
        bits.append(bit)
    sv = h.get("services")
    if sv:
        bit = f"host services {_num(sv.get('up'))}/{_num(sv.get('total'))} up"
        if sv.get("degraded"):
            bit += f" - DOWN: {', '.join(map(str, sv['degraded']))}"
        bits.append(bit)
    ch = h.get("chat")
    if ch:
        q = ch.get("queue") or {}
        bits.append(f"chat daemon {ch.get('daemon') or '?'}, brain {ch.get('brain') or '?'}, "
                    f"queue in {_num(q.get('inbox'))}/out {_num(q.get('outbox'))}/failed "
                    f"{_num(q.get('failed'))}")
    px = h.get("pxe")
    if px:
        bits.append("PXE " + ("serving" if px.get("serving") else str(px.get("state") or "?")))
    fv = h.get("favourites")
    if fv:
        bits.append(f"favourites agent {fv.get('phase') or '?'}"
                    + (f" ({_num(fv.get('servers_known'))} live servers known)"
                       if fv.get("servers_known") is not None else ""))
    rm = h.get("remote")
    if rm and rm.get("connected"):
        bits.append("remote session: " + " + ".join(
            {"crd": "Chrome RD", "rdp": "RDP"}.get(k, k) for k in rm["connected"]))
    lines.append(head)
    lines.extend(f"  {b}" for b in bits)
    if gs:
        if gs.get("error"):
            lines.append(f"Game servers: watchdog error: {_clean(gs['error'])}")
        else:
            line = (f"Game servers: {_num(gs.get('up'))}/{_num(gs.get('total'))} up, "
                    f"{_num(gs.get('players'))} players ({_num(gs.get('humans'))} humans, "
                    f"{_num(gs.get('bots'))} bots)")
            if gs.get("down"):
                line += " - DOWN: " + ", ".join(map(str, gs["down"]))
            busy = []
            for s in gs.get("servers") or []:
                # Bots are not players: a server whose reply carries no bot
                # count cannot say anyone is there, so it is not listed.
                p, b = s.get("players"), s.get("bots")
                if isinstance(p, int) and isinstance(b, int) and p - b > 0:
                    busy.append(f"{s.get('label')} {p - b} on {s.get('map')}")
            if busy:
                line += "; humans on: " + ", ".join(busy)
            lines.append(line)
    return lines


def render_status(data, allow_control=False):
    """omen_status's answer: compact readable text, then the data as JSON."""
    sys_ = data.get("system") or {}
    lines = [f"OMEN host - the dev host computer, not a retro PC: {sys_.get('hostname') or '?'}, "
             f"board {sys_.get('board') or '?'}, at {data.get('generated_at', '?')}"]
    lines += _service_lines(data.get("fan_service") or {})
    cpu = data.get("cpu")
    if cpu:
        line = (f"CPU {sys_.get('cpu_model') or ''} x{_num(sys_.get('cpu_cores'))}: "
                f"{_num(cpu.get('usage_pct'), 1)}% busy")
        if cpu.get("freq_avg_mhz"):
            line += f", avg {_num(cpu['freq_avg_mhz'])} MHz"
            if cpu.get("freq_min_mhz") is not None:
                line += f" ({_num(cpu.get('freq_min_mhz'))}-{_num(cpu.get('freq_max_mhz'))})"
        if cpu.get("governor"):
            line += f", governor {cpu['governor']}"
        load = [x for x in cpu.get("load") or [] if x is not None]
        if load:
            line += ", load " + "/".join(f"{x:g}" for x in load)
        if cpu.get("procs_total"):
            line += f", procs {_num(cpu.get('procs_running'))}/{_num(cpu['procs_total'])}"
        cores = [(c, i) for i, c in enumerate(cpu.get("per_core_pct") or []) if c is not None]
        busiest = sorted(cores, reverse=True)[:3]
        if busiest and busiest[0][0] >= 50:
            line += "; busiest cores " + ", ".join(f"#{i} {c}%" for c, i in busiest if c >= 50)
        lines.append(line)
    mem = data.get("memory")
    if mem:
        line = (f"Memory: {_num(mem.get('used_gb'), 1)}/{_num(mem.get('total_gb'), 1)} GB used "
                f"({_num(mem.get('used_pct'))}%)")
        if mem.get("cached_gb") is not None:
            line += f", cache {_num(mem['cached_gb'], 1)} GB"
        if mem.get("swap_total_gb"):
            line += f"; swap {_num(mem.get('swap_used_pct'))}% of {_num(mem['swap_total_gb'], 1)} GB"
        lines.append(line)
    for g in data.get("gpu") or []:
        lines.append(_gpu_line(g))
    if data.get("gpu_error"):
        lines.append(f"GPU: unavailable - {data['gpu_error']}")
    if data.get("temps"):
        lines += _temps_lines(data["temps"])
    disks = data.get("disks") or []
    if disks:
        line = "Disks: " + "; ".join(
            f"{d.get('mount')} {_num(d.get('used_gb'))}/{_num(d.get('total_gb'))} GB "
            f"({_num(d.get('used_pct'))}%)" + (f" {d['model']}" if d.get("model") else "")
            + (f" {d['temp_c']} C" if d.get("temp_c") else "")
            for d in disks if (d.get("total_gb") or 0) >= 1)
        dio = data.get("disk_io")
        if dio:
            line += (f"; IO read {_fmt_rate(dio.get('read_Bps'))}, write "
                     f"{_fmt_rate(dio.get('write_Bps'))}")
        lines.append(line)
    nets = data.get("net") or []
    if nets:
        lines.append("Network: " + "; ".join(
            f"{n.get('name')} rx {_fmt_rate(n.get('rx_Bps'))} tx {_fmt_rate(n.get('tx_Bps'))}"
            for n in nets))
    if sys_.get("uptime_s") is not None or sys_.get("kernel"):
        lines.append(f"Uptime {_fmt_dur(sys_.get('uptime_s'))}, kernel {sys_.get('kernel') or '?'}"
                     f", {sys_.get('distro') or '?'}")
    if data.get("host"):
        lines += _host_lines(data["host"], data.get("gameservers"))
    elif data.get("host_error"):
        lines.append(f"Host state: unavailable - {data['host_error']}")
    if data.get("errors"):
        lines.append("Not available this time: " + "; ".join(data["errors"]))
    lines.append("Fan control from this chat: "
                 + ("yes - omen_set_fan (auto, or max for 1-240 minutes)" if allow_control
                    else "no - " + REFUSAL))
    blob = json.dumps(data, separators=(",", ":"), default=str)
    return "\n".join(lines) + "\n\n```json\n" + blob + "\n```"


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class LocalTool:
    """The SDK's SdkMcpTool shape, for a process without claude_agent_sdk."""

    name: str
    description: str
    input_schema: dict
    handler: object
    annotations: object = None


def _local_tool(name, description, input_schema, annotations=None):
    def decorator(handler):
        return LocalTool(name, description, input_schema, handler, annotations)
    return decorator


_warned_no_sdk = False


def _tool_decorator():
    global _warned_no_sdk
    try:
        from claude_agent_sdk import tool
        return tool
    except Exception:  # noqa: BLE001 - ImportError, or a broken SDK install
        if not _warned_no_sdk:
            _warned_no_sdk = True
            log.warning("claude_agent_sdk is not importable: omen tools are built as plain "
                        "objects with the same fields")
        return _local_tool


STATUS_SCHEMA = {"type": "object", "properties": {}}
SET_SCHEMA = {
    "type": "object",
    "properties": {
        "mode": {"type": "string", "enum": list(MODES),
                 "description": '"max" = all six case fans at 100% for `minutes`, then back to '
                                'BIOS auto; "auto" = hand the fans back to the BIOS now.'},
        "minutes": {"type": "integer", "minimum": MIN_MINUTES, "maximum": MAX_MINUTES,
                    "description": f"max only: how long to hold MAX ({MIN_MINUTES}-{MAX_MINUTES}, "
                                   f"default {DEFAULT_MINUTES}). The service reverts to BIOS auto "
                                   "when it runs out."},
        "reason": {"type": "string", "maxLength": MAX_REASON,
                   "description": "Why, in one short sentence (logged by the fan service)."},
    },
    "required": ["mode", "reason"],
}


# retro_brain_tools passes a CALLABLE allow_control only to a builder that says
# it evaluates one per call; any other builder would read a function as True.
ACCEPTS_CONTROL_CALLABLE = True


def build_omen_tools(allow_control=False, requested_by=None):
    """``[omen_status, omen_set_fan]`` as SDK tools (the @tool style of retro_brain_tools).

    allow_control: True only for a site-admin web chat (key "web-...") or when
        the backends config sets "omen": {"control_from_boxes": true}. False
        keeps omen_set_fan listed, answering REFUSAL. It may also be a
        zero-argument callable, asked at EVERY call: a retro PC's live chat
        session then loses fan control the moment the operator turns
        omen.control_from_boxes off again. A callable that raises means False.
    requested_by: who the fan service logs for a change, e.g. "web admin
        Perry"; DEFAULT_REQUESTED_BY ("fleet brain") when not given. Never
        taken from the model's arguments.

    Never raises and never touches the checkout or the socket: everything
    happens when a tool is called, so a missing checkout or a stopped service
    cannot cost the brain its tool list.
    """
    tool = _tool_decorator()
    if callable(allow_control):
        policy = allow_control

        def allowed():
            try:
                return bool(policy())
            except Exception:  # noqa: BLE001 - an unreadable policy never grants control
                log.exception("the OMEN fan-control policy check failed - refusing")
                return False
    else:
        fixed = bool(allow_control)

        def allowed():
            return fixed
    allow = allowed()                 # the description reflects the policy at build time
    who = requested_by

    @tool(
        "omen_status",
        "Status of the HOST computer this brain runs on (the HP OMEN 45L dev host, "
        "192.168.1.132 - not a retro PC): everything the omenfan app shows. Case-fan RPMs, "
        "fan duty, EC temperatures and the fan control state (auto or max, lease, who set "
        "it, the verified read-back, whether the omenfan TUI is running) from the root fan "
        "service; CPU usage/frequency/load, memory, disks, disk IO, network; every hwmon "
        "temperature including each DIMM sensor; the RTX 5090 (temperature, fan, "
        "utilisation, power against its enforced cap, clocks, VRAM); host services, fleet, "
        "chat stack and game servers. Read-only. Returns a summary plus a JSON block.",
        STATUS_SCHEMA,
    )
    async def omen_status(args):
        del args
        try:
            data = await gather_status()
            return _text(render_status(data, allow_control=allowed()))
        except Exception as e:  # noqa: BLE001 - a status tool must answer
            log.exception("omen_status failed")
            return _err(f"omen_status failed unexpectedly: {e}")

    if allow:
        set_desc = (
            "Change the HOST computer's case fans (the HP OMEN 45L dev host, not a retro PC), "
            "like the omenfan app: mode \"max\" runs all six case fans at 100% for `minutes` "
            f"({MIN_MINUTES}-{MAX_MINUTES}, default {DEFAULT_MINUTES}), then the root fan "
            "service hands them back to the BIOS; mode \"auto\" hands them back now. No other "
            "speeds. Use it only when the admin explicitly asks to change the fans, with a "
            "short reason. The answer is the service's VERIFIED read-back from the EC fan "
            "registers - report it as given; if it says not verified, the fans did not "
            "demonstrably change. It refuses while the omenfan TUI is running: the admin "
            "must quit the TUI first.")
    else:
        set_desc = ("Change the host computer's case fans (auto, or max for a while). Not "
                    "available in this chat - it answers: " + REFUSAL + " Use omen_status "
                    "to read the fans.")

    @tool("omen_set_fan", set_desc, SET_SCHEMA)
    async def omen_set_fan(args):
        if not allowed():
            return _err(REFUSAL)
        try:
            req = validate_set_args(args, who)
        except ValueError as e:
            return _err(f"Not sent: {e}.")
        # One log line per request: mode, lease and outcome. Not the requester
        # or the reason - the root service journals those - so no name or
        # address of a site admin lands in the brain's log.
        what = req["mode"] + (f" {req['minutes']} min" if "minutes" in req else "")
        started = time.monotonic()
        try:
            resp = await service_request(req, SET_TIMEOUT)
        except ServiceDown as e:
            log.info("omen_set_fan %s: fan service down", what)
            return _err(f"Nothing was changed: {e}. The fan service runs as root "
                        "(retro-omen-fan.service; installed with "
                        "scripts/omen/install-omen-fan-service.sh, which needs sudo).")
        except ServiceError as e:
            log.warning("omen_set_fan %s: no usable reply (%s)", what, e)
            return _err(f"After sending the {req['mode'].upper()} request to the fan service: "
                        f"{e}. The fan state is UNKNOWN - check omen_status before saying "
                        "anything changed.")
        except ValueError as e:
            return _err(f"Not sent: {e}.")
        except Exception as e:  # noqa: BLE001
            log.exception("omen_set_fan %s failed", what)
            return _err(f"omen_set_fan failed unexpectedly, fan state UNKNOWN: {e}")
        text, is_error = describe_set_result(req, resp)
        log.info("omen_set_fan %s: %s in %.1f s", what,
                 _clean(resp.get("error") or ("NOT verified" if is_error else "verified")),
                 time.monotonic() - started)
        return _err(text) if is_error else _text(text)

    return [omen_status, omen_set_fan]


# ---------------------------------------------------------------------------
# By hand: read-only
# ---------------------------------------------------------------------------

def main(argv=None):
    import argparse

    p = argparse.ArgumentParser(
        description="Read-only check of the OMEN brain tools. 'status' prints what "
                    "omen_status returns; 'service' asks the root fan service for its "
                    "status only. Neither changes anything.")
    p.add_argument("what", nargs="?", choices=("status", "service"), default="status")
    p.add_argument("--json", action="store_true", help="print the data as JSON only")
    a = p.parse_args(argv)
    if a.what == "service":
        try:
            reply = asyncio.run(service_request({"op": "status"}, STATUS_TIMEOUT))
        except (ServiceDown, ServiceError) as e:
            print(f"fan service: {e}", file=sys.stderr)
            return 1
        print(json.dumps(reply, indent=2))
        return 0
    data = asyncio.run(gather_status())
    print(json.dumps(data, indent=2, default=str) if a.json else render_status(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
