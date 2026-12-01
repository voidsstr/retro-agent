"""omen_status / omen_set_fan: the chat brain's view of the OMEN host's fans.

Fleet-brain spec, sections 5 and 7.2 (scripts/retro_brain_omen.py). Every
test runs against fakes: a fake root fan service on a temporary Unix socket,
a fake omen-fan-control checkout, a fake hwmon tree, a fake nvidia-smi and a
fake dashboard state.json. Nothing here opens /proc/acpi/call or /dev/mem,
writes sysfs, or talks to the real service. The one test that imports the
REAL checkout only reads /proc and /sys, and skips when it is absent.

Pinned:
  * a chat without fan control (a retro box) still LISTS omen_set_fan, and it
    answers exactly REFUSAL without opening the socket;
  * the request is exactly the spec's {"op":"set",...}; requested_by comes
    from the brain, never from the model's arguments; bad arguments never
    reach the service;
  * the answer is the VERIFIED read-back: not verified is an error, a running
    omenfan TUI means "quit it first", no reply means the state is UNKNOWN;
  * omen_status merges the service with the in-process readings and still
    answers with everything else when the service is down, the checkout is
    missing, or every source is gone;
  * the checkout is imported under a private name with no sys.path change,
    detect() is never called, SensorCollector gets an ECDummy and caps built
    explicitly;
  * all four spd5118 DIMM sensors are reported, not one; the GPU's power is
    measured against its enforced cap.

Run: python3 -m pytest tests/python/test_retro_brain_omen.py
"""

import asyncio
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import types
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "retro_brain_omen.py"
SERVICE = ROOT / "scripts" / "omen" / "omen_fan_service.py"
REAL_CHECKOUT = Path("/home/voidsstr/development/omen-fan-control")


def _load():
    spec = importlib.util.spec_from_file_location("retro_brain_omen_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def sock_dir():
    # AF_UNIX paths stop at 108 bytes; pytest's tmp_path can be longer.
    d = Path(tempfile.mkdtemp(prefix="omen-"))
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def omen(monkeypatch, tmp_path, sock_dir):
    """The module with EVERY host-facing seam pointed at something absent.

    A test that wants a source installs a fake for it; nothing falls through
    to the real socket, checkout, hwmon, GPU or state file by accident.
    """
    mod = _load()
    monkeypatch.setenv("RETRO_OMEN_SOCKET", str(sock_dir / "omen.sock"))
    monkeypatch.setenv("RETRO_OMENFAN_PATH", str(tmp_path / "no-checkout"))
    monkeypatch.setattr(mod, "STATE_PATH", str(tmp_path / "no-state.json"))
    monkeypatch.setattr(mod, "HWMON_ROOT", str(tmp_path / "no-hwmon"))
    monkeypatch.setattr(mod, "NVIDIA_SMI", [str(tmp_path / "no-nvidia-smi")])
    monkeypatch.setattr(mod, "SAMPLE_INTERVAL", 0.01)
    before = set(sys.modules)
    yield mod
    for name in set(sys.modules) - before:
        if name.startswith("_retro_omenfan_"):
            sys.modules.pop(name, None)


def tools_of(mod, allow, requested_by=None):
    return {t.name: t for t in mod.build_omen_tools(allow, requested_by=requested_by)}


def text_of(result):
    return "".join(c.get("text", "") for c in result["content"])


def json_block(text):
    assert "```json\n" in text, text
    return json.loads(text.rsplit("```json\n", 1)[1].rsplit("\n```", 1)[0])


# --- fakes --------------------------------------------------------------------

class FakeService:
    """The root fan service's wire protocol: one JSON line in, one line out.

    ``answer(request)`` returns a dict (sent as JSON), raw bytes (sent as
    they are), or None (never answer: wait for the client to give up).
    """

    def __init__(self, path, answer):
        self.path = str(path)
        self.answer = answer
        self.requests = []
        self.connections = 0

    async def __aenter__(self):
        self.server = await asyncio.start_unix_server(self._client, path=self.path)
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        if hasattr(self.server, "close_clients"):
            self.server.close_clients()
        await self.server.wait_closed()

    async def _client(self, reader, writer):
        self.connections += 1
        try:
            line = await reader.readline()
            if not line:
                return
            self.requests.append(json.loads(line))
            out = self.answer(self.requests[-1])
            if out is None:
                await reader.read()          # until the client hangs up
                return
            writer.write(out if isinstance(out, bytes) else (json.dumps(out) + "\n").encode())
            await writer.drain()
        finally:
            writer.close()


FANS_AUTO = [{"name": n, "rpm": r, "duty": 20} for n, r in
             (("Rear 1", 1180), ("Rear 2", 1175), ("Front 1", 990), ("Front 2", 1001),
              ("Front 3", 985), ("Fan 6", 1010))]
FANS_MAX = [dict(f, rpm=2950, duty=100) for f in FANS_AUTO]


def status_reply(mode="auto", fans=FANS_AUTO, verified=None, **control):
    """The shape scripts/omen/omen_fan_service.py's Controller.status() returns."""
    ctrl = {"mode": mode, "requested_by": "service start", "reason": "start-up AUTO",
            "since": "2026-11-30T12:12:17-05:00", "lease_expires": None,
            "lease_remaining_s": None, "verified": verified, "tui_running": False,
            "tui": None, "last_error": None, "available": True, "auto_owed": False,
            "firmware_fan_max": mode == "max", "acpi_call_loaded": True}
    ctrl.update(control)
    return {"board": "8D2C",
            "ec": {"temps": {"cpu": 51, "board": 40, "vrm": 44, "dimm1": 41, "dimm2": 42,
                             "dimm3": 41, "dimm4": 42},
                   "fans": fans, "heartbeat": 117, "ok": True, "error": None,
                   "note": "the board/VRM/DIMM temperature addresses are unverified here"},
            "control": ctrl,
            "service": {"version": "1.0.0", "uptime_s": 7380, "pid": 4242}}


def make_checkout(root, broken=False):
    pkg = root / "omenfan"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text('__version__ = "9.9.9-fake"\n')
    (pkg / "detect.py").write_text(textwrap.dedent('''
        import os
        from dataclasses import dataclass, field

        @dataclass
        class SystemCapabilities:
            board_name: str = ""
            ec_method: str = "mmap"        # NOT "none": the brain must set it
            wmi_available: bool = True
            cpu_model: str = ""
            cpu_cores: int = 0
            total_ram_gb: float = 0.0
            has_nvidia: bool = True
            hwmon_devices: dict = field(default_factory=lambda: {"spd5118": "/x"})
            network_interfaces: list = field(default_factory=list)
            block_devices: list = field(default_factory=list)
            hostname: str = ""
            kernel: str = ""
            distro: str = ""

        def detect():
            open(os.path.join(os.path.dirname(__file__), "DETECT_CALLED"), "w").close()
            raise AssertionError("detect() must never be called by the brain")
    '''))
    (pkg / "ec.py").write_text(textwrap.dedent('''
        class ECDummy:
            @property
            def method(self):
                return "none"
    '''))
    sensors = textwrap.dedent('''
        import types
        from .detect import SystemCapabilities      # relative imports must work
        from .ec import ECDummy

        class SensorCollector:
            calls = []

            def __init__(self, caps):
                assert isinstance(caps, SystemCapabilities)
                self.caps = caps
                self.n = 0
                self.cpu = self.memory = self.disk_io = self.sysinfo = None
                self.disks, self.net_interfaces = [], []

            def refresh(self, ec=None):
                SensorCollector.calls.append({"ec": type(ec).__name__,
                                              "method": getattr(ec, "method", None),
                                              "caps": dict(vars(self.caps))})
                self.n += 1
                if self.n < 2:
                    return                       # the first sample has no deltas
                ns = types.SimpleNamespace
                gib = 1048576
                self.cpu = ns(usage_pct=42.5, per_core_pct=[99.0, 3.0], freq_mhz=4100.0,
                              freq_min_mhz=800.0, freq_max_mhz=5400.0, load_1=1.5,
                              load_5=1.25, load_15=1.0, proc_running=3, proc_total=999,
                              governor="powersave")
                self.memory = ns(total_kb=64 * gib, used_kb=16 * gib, used_pct=25.0,
                                 available_kb=48 * gib, cached_kb=8 * gib, buffers_kb=0,
                                 shared_kb=0, dirty_kb=2048, swap_total_kb=8 * gib,
                                 swap_used_kb=gib, swap_used_pct=12.5)
                self.disks = [ns(mount="/", device="/dev/sda2", model="Fake Disk 4TB",
                                 total_gb=3753.4, used_gb=1702.4, used_pct=45.4, temp_c=0)]
                self.disk_io = ns(read_bytes_sec=1500.0, write_bytes_sec=2500000.0)
                self.net_interfaces = [ns(name="enp129s0", rx_bytes_sec=196000.0,
                                          tx_bytes_sec=120000.0)]
                self.sysinfo = ns(hostname="omen-fake", kernel=self.caps.kernel,
                                  distro=self.caps.distro, uptime_sec=3600.0,
                                  cpu_model=self.caps.cpu_model, cpu_cores=self.caps.cpu_cores,
                                  ram_gb=self.caps.total_ram_gb)
    ''')
    if broken:
        sensors = "import this_module_does_not_exist_anywhere\n" + sensors
    (pkg / "sensors.py").write_text(sensors)
    return root


def make_hwmon(root):
    def chip(n, name, temps=(), fans=()):
        d = root / f"hwmon{n}"
        d.mkdir(parents=True)
        (d / "name").write_text(name + "\n")
        for i, t in enumerate(temps, 1):
            (d / f"temp{i}_input").write_text(f"{t['c']}\n")
            for key in ("label", "max", "crit", "max_alarm"):
                if key in t:
                    (d / f"temp{i}_{key}").write_text(f"{t[key]}\n")
        for i, rpm in enumerate(fans, 1):
            (d / f"fan{i}_input").write_text(f"{rpm}\n")

    chip(1, "acpitz", [{"c": 47000}, {"c": 27800}])
    chip(2, "hp", fans=[4321, 4321])                  # ACPI/WMI-backed: never read
    for n, c, alarm in ((3, 44500, 0), (5, 46750, 0), (6, 55500, 1), (7, 44000, 0)):
        chip(n, "spd5118", [{"c": c, "max": 55000, "crit": 85000, "max_alarm": alarm}])
    chip(8, "coretemp", [{"c": 50000, "label": "Package id 0", "max": 95000, "crit": 115000},
                         {"c": 32000, "label": "Core 0", "max": 95000},
                         {"c": 36000, "label": "Core 1", "max": 95000}])
    chip(10, "nct6798", fans=[900])
    return root


FAKE_SMI = textwrap.dedent('''
    import sys
    if "--hang" in sys.argv:
        import time
        time.sleep(60)
    fields = [a for a in sys.argv if a.startswith("--query-gpu=")][0].split("=", 1)[1].split(",")
    if "--old" in sys.argv and "clocks_event_reasons.active" in fields:
        print('Field "clocks_event_reasons.active" is not a valid field to query.', file=sys.stderr)
        sys.exit(2)
    vals = {"index": "0", "name": "NVIDIA GeForce RTX 5090", "temperature.gpu": "64",
            "fan.speed": "33", "utilization.gpu": "100", "utilization.memory": "18",
            "power.draw": "371.20", "enforced.power.limit": "400.00", "power.limit": "400.00",
            "power.default_limit": "575.00", "memory.used": "3085", "memory.total": "32607",
            "clocks.current.graphics": "2370", "clocks.current.memory": "13801",
            "clocks.max.graphics": "3090", "pstate": "P1", "driver_version": "595.99.02",
            "clocks_event_reasons.active": "0x0000000000000004"}
    print(", ".join(vals[f] for f in fields))
''')


def make_smi(tmp_path, *extra):
    script = tmp_path / "fake_smi.py"
    script.write_text(FAKE_SMI)
    return [sys.executable, str(script), *extra]


def make_state(path, age=2.0):
    path.write_text(json.dumps({
        "ts": time.time() - age,
        "host": {"hostname": "omen-state", "distro": "Ubuntu", "kernel": "7.0.0",
                 "cpu_model": "Ultra 9 285K", "cpu_cores": 24, "ram_gb": 61.2,
                 "uptime_sec": 682175},
        "cpu": {"usage_pct": 19.5, "per_core_pct": [90.9, 14.5], "freq_mhz": 3845.0,
                "freq_max_mhz": 5400.0, "load": [4.55, 4.16, 3.98], "proc_running": 4,
                "proc_total": 4048, "governor": "powersave"},
        "memory": {"total_gb": 61.2, "used_gb": 29.1, "used_pct": 47.5, "cached_gb": 40.4,
                   "swap_total_gb": 8.0, "swap_used_pct": 95.9},
        "gpu": {"name": "NVIDIA GeForce RTX 5090", "temp_c": 60, "power_w": 300.0},
        "disks": [{"mount": "/", "model": "Fanxiang S101Q 4TB", "total_gb": 3753.4,
                   "used_gb": 1702.5, "used_pct": 45.4, "temp_c": None}],
        "disk_io": {"read_bps": 0, "write_bps": 8194},
        "net": [{"name": "enp129s0", "rx_bps": 196746, "tx_bps": 120903}],
        "fleet": {"up": 1, "total": 7, "nodes": [
            {"ip": "192.168.1.143", "label": "1GHZ", "up": True},
            {"ip": "192.168.1.243", "label": "N5R5L9", "up": False}]},
        "services": {"up": 6, "total": 7, "degraded": ["retro-pxe"]},
        "agents": {"brain": {"state": "alive"}, "daemon": {"state": "running"},
                   "runs": [], "queue": {"inbox": 0, "outbox": 0, "failed": 40}},
        "pxe": {"serving": True, "state": "active", "hold_count": 12},
        "gameindex": {"phase": "idle", "ok": True, "servers_known": 1339},
        "remote": {"crd": {"state": "connected"}, "rdp": {"state": "listening"},
                   "console": {"user": None}},
        "gameservers": {"up": 27, "total": 28, "players": 44, "humans": 2, "bots": 42,
                        "down": ["Far Cry"], "servers": [
                            {"label": "CS 1.6", "up": True, "map": "de_aztec", "players": 10,
                             "bots": 8, "max_players": 16, "port": 27015},
                            {"label": "Deus Ex", "up": True, "map": "DXMP_Cathedral",
                             "players": 3, "bots": None, "max_players": 16, "port": 7790}]},
    }))
    return path


def run(coro):
    return asyncio.run(coro)


# --- the tool list --------------------------------------------------------------

def test_both_tools_are_listed_with_json_schemas_even_without_control(omen):
    for allow in (False, True):
        tools = omen.build_omen_tools(allow)
        assert [t.name for t in tools] == ["omen_status", "omen_set_fan"]
        for t in tools:
            assert t.input_schema["type"] == "object" and "properties" in t.input_schema
            assert callable(t.handler) and t.description
    props = omen.SET_SCHEMA["properties"]
    assert props["mode"]["enum"] == ["auto", "max"]
    assert (props["minutes"]["minimum"], props["minutes"]["maximum"]) == (1, 240)
    assert props["reason"]["maxLength"] == 200
    assert omen.SET_SCHEMA["required"] == ["mode", "reason"]
    assert "requested_by" not in props, "the model must not be able to sign a change"
    assert omen.TOOL_NAMES == ["mcp__retro__omen_status", "mcp__retro__omen_set_fan"]


def test_the_sdk_tool_decorator_is_used_when_the_sdk_is_there(omen, monkeypatch):
    made = []

    def tool(name, description, input_schema, annotations=None):
        def deco(fn):
            made.append(name)
            return types.SimpleNamespace(name=name, description=description,
                                         input_schema=input_schema, handler=fn, sdk=True)
        return deco

    sdk = types.ModuleType("claude_agent_sdk")
    sdk.tool = tool
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", sdk)
    tools = omen.build_omen_tools(True)
    assert made == ["omen_status", "omen_set_fan"]
    assert all(getattr(t, "sdk", False) for t in tools)


def test_the_real_sdk_accepts_the_tools_in_an_mcp_server(omen):
    sdk = pytest.importorskip("claude_agent_sdk")
    tools = omen.build_omen_tools(True, requested_by="web admin Perry")
    assert all(isinstance(t, sdk.SdkMcpTool) for t in tools)
    sdk.create_sdk_mcp_server("retro", version="1.0.0", tools=tools)


def test_importing_the_module_loads_neither_the_sdk_nor_omenfan():
    code = textwrap.dedent(f'''
        import sys
        sys.path.insert(0, {str(SCRIPT.parent)!r})
        import retro_brain_omen
        tools = retro_brain_omen.build_omen_tools(False)
        loaded = [m for m in sys.modules if m == "omenfan" or m.startswith(("omenfan.",
                  "_retro_omenfan_"))]
        print(len(tools), loaded)
    ''')
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         timeout=60, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["2", "[]"]


# --- omen_set_fan -----------------------------------------------------------------

def test_without_control_it_refuses_and_never_opens_the_socket(omen):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: status_reply()) as svc:
            res = await tools_of(omen, False)["omen_set_fan"].handler(
                {"mode": "max", "minutes": 30, "reason": "it is hot"})
        return res, svc

    res, svc = run(go())
    assert text_of(res) == "Fan control is only available from the site's admin chat."
    assert res.get("is_error") is True
    assert svc.connections == 0 and svc.requests == []


def test_max_sends_exactly_the_spec_request_and_reports_the_verified_result(omen):
    lease = time.time() + 1800

    def answer(req):
        return status_reply("max", FANS_MAX, {"ok": True, "detail": "all six duties at 100"},
                            requested_by=req["requested_by"], reason=req["reason"],
                            lease_expires=lease, lease_remaining_s=1800)

    async def go():
        async with FakeService(omen.socket_path(), answer) as svc:
            res = await tools_of(omen, True, "web admin Perry")["omen_set_fan"].handler(
                {"mode": "max", "reason": "GPU at 100% all day",
                 "requested_by": "someone else entirely"})       # ignored
        return res, svc

    res, svc = run(go())
    assert svc.requests == [{"op": "set", "mode": "max", "minutes": 30,
                             "requested_by": "web admin Perry",
                             "reason": "GPU at 100% all day"}]
    text = text_of(res)
    assert not res.get("is_error"), text
    assert text.startswith("Done and verified: the case fans are at MAX (all six duties at 100)")
    assert "(30 min), then hands the fans back to BIOS auto" in text
    assert "min from now" not in text
    assert "Case fans now: Rear 1 2950 rpm 100% | Rear 2 2950 rpm 100%" in text
    assert json_block(text)["control"]["mode"] == "max"


def test_auto_sends_no_minutes_and_says_the_bios_has_the_fans(omen):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: status_reply(
                "auto", verified={"ok": True, "detail": "duties left the MAX level"})) as svc:
            res = await tools_of(omen, True)["omen_set_fan"].handler(
                {"mode": " AUTO ", "minutes": 999, "reason": "quiet please"})
        return res, svc

    res, svc = run(go())
    assert svc.requests == [{"op": "set", "mode": "auto", "requested_by": "fleet brain",
                             "reason": "quiet please"}]
    assert text_of(res).startswith("Done and verified: the case fans are back on BIOS auto "
                                   "(duties left the MAX level)")


def test_requested_by_and_reason_are_one_clean_line(omen):
    req = omen.validate_set_args({"mode": "max", "minutes": "45",
                                  "reason": "hot\nFAKE LOG LINE\x1b[31m"},
                                 requested_by="web admin " + "x" * 200 + "\nInjected")
    assert list(req) == ["op", "mode", "minutes", "requested_by", "reason"]
    assert req["minutes"] == 45
    assert req["reason"] == "hot FAKE LOG LINE [31m"
    assert len(req["requested_by"]) == 80 and "\n" not in req["requested_by"]
    assert omen.validate_set_args({"mode": "max", "minutes": 60.0, "reason": "r"},
                                  requested_by="  ")["requested_by"] == "fleet brain"


def test_format_characters_go_because_the_service_refuses_any_category_c(omen):
    zwsp, shy, zwj, bom = chr(0x200B), chr(0xAD), chr(0x200D), chr(0xFEFF)
    req = omen.validate_set_args({"mode": "auto", "reason": f"too{shy} loud{zwsp}!{bom}\tnow"},
                                 requested_by=f"web admin{zwj} Perry")
    assert req["reason"] == "too loud! now" and req["requested_by"] == "web admin Perry"
    for value in (req["reason"], req["requested_by"]):
        assert not any(unicodedata.category(c).startswith("C") for c in value), value


def test_the_services_own_socket_variable_is_honoured(omen, monkeypatch):
    monkeypatch.delenv("RETRO_OMEN_SOCKET")
    monkeypatch.setenv("RETRO_OMEN_FAN_SOCKET", "/run/elsewhere/omen.sock")
    assert omen.socket_path() == "/run/elsewhere/omen.sock"
    monkeypatch.delenv("RETRO_OMEN_FAN_SOCKET")
    assert omen.socket_path() == "/run/retro-omen-fan/omen.sock"


@pytest.mark.parametrize("args", [
    {"reason": "no mode"},
    {"mode": "medium", "reason": "r"},
    {"mode": 5, "reason": "r"},
    {"mode": "max", "minutes": 0, "reason": "r"},
    {"mode": "max", "minutes": 241, "reason": "r"},
    {"mode": "max", "minutes": -1, "reason": "r"},
    {"mode": "max", "minutes": True, "reason": "r"},
    {"mode": "max", "minutes": "abc", "reason": "r"},
    {"mode": "max", "minutes": 1.5, "reason": "r"},
    {"mode": "max", "minutes": chr(0xB2), "reason": "r"},   # a digit int() refuses
    {"mode": "max"},
    {"mode": "max", "reason": "   \n "},
    {"mode": "max", "reason": 42},
    {"mode": "max", "reason": "x" * 201},
    ["max"],
])
def test_bad_arguments_never_reach_the_service(omen, args):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: status_reply()) as svc:
            res = await tools_of(omen, True)["omen_set_fan"].handler(args)
        return res, svc

    res, svc = run(go())
    assert res.get("is_error") is True
    assert text_of(res).startswith("Not sent:"), text_of(res)
    assert svc.requests == []


@pytest.mark.parametrize("verified,expect", [
    ({"ok": False, "detail": "Front 2 duty stayed at 20"}, "could NOT be verified (Front 2 duty"),
    (None, "was not verified (the service reported no read-back)"),
])
def test_a_change_without_a_good_read_back_is_an_error(omen, verified, expect):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: status_reply("max", verified=verified)):
            return await tools_of(omen, True)["omen_set_fan"].handler(
                {"mode": "max", "minutes": 5, "reason": "r"})

    res = run(go())
    assert res.get("is_error") is True
    assert expect in text_of(res) and "Do not tell the admin the fans changed" in text_of(res)


def test_a_reply_in_the_wrong_mode_says_the_change_did_not_take(omen):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: status_reply(
                "auto", verified={"ok": True, "detail": "x"})):
            return await tools_of(omen, True)["omen_set_fan"].handler(
                {"mode": "max", "reason": "r"})

    res = run(go())
    assert res.get("is_error") is True
    assert "reports mode AUTO, not MAX: the change did not take" in text_of(res)


def test_the_omenfan_tui_in_control_means_quit_it_first(omen):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: {
                "error": "omenfan_tui_running", "detail": "pid 3281298 on pts/7"}):
            return await tools_of(omen, True)["omen_set_fan"].handler(
                {"mode": "max", "reason": "r"})

    res = run(go())
    text = text_of(res)
    assert res.get("is_error") is True
    assert text.startswith("Nothing was changed: the omenfan TUI is in control "
                           "(pid 3281298 on pts/7). Quit it first")


def test_any_other_refusal_is_passed_on(omen):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: {"error": "unsupported_board",
                                                              "detail": "board 1234"}):
            return await tools_of(omen, True)["omen_set_fan"].handler(
                {"mode": "max", "reason": "r"})

    res = run(go())
    assert res.get("is_error") is True
    assert "did not apply MAX: unsupported_board (board 1234)" in text_of(res)


def test_a_stopped_service_changes_nothing(omen):
    res = run(tools_of(omen, True)["omen_set_fan"].handler({"mode": "max", "reason": "r"}))
    assert res.get("is_error") is True
    assert text_of(res).startswith("Nothing was changed: there is no socket at ")
    assert "not installed or not running" in text_of(res)


@pytest.mark.parametrize("answer,expect", [
    (lambda r: None, "no reply within 0.3 s"),
    (lambda r: b"this is not json\n", "the reply was not JSON"),
    (lambda r: b"", "closed the connection without a reply"),
])
def test_no_usable_reply_leaves_the_fan_state_unknown(omen, monkeypatch, answer, expect):
    monkeypatch.setattr(omen, "SET_TIMEOUT", 0.3)

    async def go():
        async with FakeService(omen.socket_path(), answer):
            return await tools_of(omen, True)["omen_set_fan"].handler(
                {"mode": "max", "reason": "r"})

    res = run(go())
    assert res.get("is_error") is True
    assert expect in text_of(res) and "UNKNOWN" in text_of(res)


def test_an_oversized_request_is_never_sent(omen):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: status_reply()) as svc:
            with pytest.raises(ValueError):
                await omen.service_request({"op": "status", "pad": "x" * 5000})
        return svc

    assert run(go()).connections == 0


# --- omen_status --------------------------------------------------------------------

def _install_sources(omen, monkeypatch, tmp_path, checkout=True, state=True):
    if checkout:
        monkeypatch.setenv("RETRO_OMENFAN_PATH", str(make_checkout(tmp_path / "checkout")))
    monkeypatch.setattr(omen, "HWMON_ROOT", str(make_hwmon(tmp_path / "hwmon")))
    monkeypatch.setattr(omen, "NVIDIA_SMI", make_smi(tmp_path))
    if state:
        monkeypatch.setattr(omen, "STATE_PATH", str(make_state(tmp_path / "state.json")))


def test_status_merges_the_service_with_the_local_readings(omen, monkeypatch, tmp_path):
    _install_sources(omen, monkeypatch, tmp_path)
    reply = status_reply("max", FANS_MAX, {"ok": True, "detail": "all six at 100"},
                         requested_by="web admin Perry", reason="hot",
                         lease_expires=time.time() + 600)

    async def go():
        async with FakeService(omen.socket_path(), lambda r: reply) as svc:
            res = await tools_of(omen, False)["omen_status"].handler({})
        return res, svc

    res, svc = run(go())
    text = text_of(res)
    assert not res.get("is_error"), text
    assert svc.requests == [{"op": "status"}]
    for want in ("Fan service (root, ", "v1.0.0", "board 8D2C",
                 "Control: MAX - all six case fans at 100%", "min from now), then back to "
                 "BIOS auto", 'set by web admin Perry: "hot"',
                 "Last change verified: OK - all six at 100",
                 "Firmware fan-max (WMI 0x27, read through hp-wmi): ON",
                 "Case fans (EC duty 0-100): Rear 1 2950 rpm 100% | Rear 2 2950 rpm 100%",
                 "EC temps C: cpu 51, board 40, vrm 44, dimm1 41, dimm2 42, dimm3 41, dimm4 42 "
                 "(the board/VRM/DIMM temperature addresses are unverified here)",
                 "EC heartbeat: 117",
                 "42.5% busy", "governor powersave", "busiest cores #0 99%",
                 "Memory: 16.0/64.0 GB used (25%)",
                 "GPU 0 NVIDIA GeForce RTX 5090: 64 C, fan 33%",
                 "371 W of the 400 W cap (93%; stock 575 W)",
                 "clocks limited by: software power cap",
                 "Disks: / 1702/3753 GB (45%) Fake Disk 4TB",
                 "Network: enp129s0 rx 196.0 KB/s tx 120.0 KB/s",
                 "retro boxes answering 1/7 (1GHZ 192.168.1.143)",
                 "host services 6/7 up - DOWN: retro-pxe",
                 "Game servers: 27/28 up, 44 players (2 humans, 42 bots) - DOWN: Far Cry",
                 "humans on: CS 1.6 2 on de_aztec",
                 "Fan control from this chat: no - Fan control is only available"):
        assert want in text, want
    assert "Deus Ex 3" not in text, "a server with no bot count claims no humans"
    data = json_block(text)
    assert data["fan_service"]["up"] is True and data["fan_service"]["status"] == reply
    assert data["sources"]["sensors"].startswith("omenfan 9.9.9-fake SensorCollector")
    assert data["gpu"][0]["power_cap_w"] == 400 and data["errors"] == []


def test_status_with_control_says_the_chat_can_change_the_fans(omen, monkeypatch, tmp_path):
    res = run(tools_of(omen, True)["omen_status"].handler({}))
    assert "Fan control from this chat: yes - omen_set_fan" in text_of(res)


def test_a_stopped_service_still_gets_everything_else(omen, monkeypatch, tmp_path):
    _install_sources(omen, monkeypatch, tmp_path)
    res = run(tools_of(omen, True)["omen_status"].handler({}))
    text = text_of(res)
    assert not res.get("is_error"), text
    assert "Fan service: NOT AVAILABLE (there is no socket at" in text
    assert "everything below is still live" in text
    for want in ("42.5% busy", "GPU 0 NVIDIA GeForce RTX 5090", "DIMMs (spd5118 x4)",
                 "Game servers: 27/28 up"):
        assert want in text, want
    data = json_block(text)
    assert data["fan_service"]["up"] is False and data["fan_service"]["status"] is None


def test_a_service_error_reply_is_shown_not_trusted(omen, monkeypatch, tmp_path):
    async def go():
        async with FakeService(omen.socket_path(), lambda r: {"error": "ec_read_failed",
                                                              "detail": "mmap: EPERM"}):
            return await tools_of(omen, False)["omen_status"].handler({})

    text = text_of(run(go()))
    assert ("Fan service: running, but it answered the status request with an error: "
            "ec_read_failed (mmap: EPERM). No case-fan or EC readings this time") in text
    assert "install-omen-fan-service.sh" not in text, "it IS installed; do not send them to sudo"
    assert json_block(text)["fan_service"]["up"] is False


def test_status_shows_the_tui_an_owed_hand_back_and_a_pending_check(omen):
    reply = status_reply(tui_running=True, tui="pid 3281298 on pts/7", auto_owed=True,
                         verified={"ok": None, "detail": "verifying (up to 10 s)"},
                         last_error="2026-11-30T12:40:00-05:00 AUTO not delivered (EIO)")
    text = "\n".join(omen._service_lines({"socket": "/s", "status": reply}))
    for want in ("Control: the omenfan TUI is running (pid 3281298 on pts/7) and drives the "
                 "fans itself; the service will not change the fans until it quits.",
                 # a delivery error is a real failure even with the TUI up: keep the WARNING
                 "WARNING: a hand-back to BIOS auto is owed and not yet delivered",
                 "Last change verified: pending - verifying (up to 10 s)",
                 "Last error: 2026-11-30T12:40:00-05:00 AUTO not delivered (EIO)",
                 "Firmware fan-max (WMI 0x27, read through hp-wmi): off"):
        assert want in text, want


def test_status_with_the_tui_holding_the_fans_does_not_headline_the_services_auto(omen):
    """Seen live 2026-12-01, minutes after the install: the service's start-up AUTO was
    deferred because the omenfan TUI was up and held all six fans at 100%, and the status
    led with "Control: AUTO - the BIOS fan curve" plus a WARNING that it "keeps retrying"
    - both untrue for what the fans were doing. The TUI must be the headline, the
    service's mode is only its setting, and a deferral by design is not a warning."""
    reply = status_reply(mode="auto", fans=FANS_MAX, tui_running=True,
                         tui="pid 3281298 on pts/7 (+2 more)",
                         auto_owed=True, last_error=None,
                         requested_by="service start",
                         reason="start-up: hand the fans to BIOS auto",
                         verified={"ok": None,
                                   "detail": "no fan command sent since the service started"})
    lines = omen._service_lines({"socket": "/s", "status": reply})
    text = "\n".join(lines)
    control = [ln for ln in lines if ln.strip().startswith("Control:")]
    assert control == ["  Control: the omenfan TUI is running (pid 3281298 on pts/7 (+2 more)) "
                       "and drives the fans itself; the service will not change the fans until "
                       "it quits. The case-fan readings below are live."], control
    assert "Control: AUTO" not in text
    assert "  Service setting: AUTO - the BIOS fan curve" in text
    assert "Owed: a hand-back to BIOS auto, sent once the omenfan TUI quits" in text
    assert "WARNING" not in text and "keeps retrying" not in text
    # the old separate TUI line is folded into the headline, not repeated
    assert text.count("omenfan TUI is running") == 1


def test_status_without_the_tui_still_headlines_control(omen):
    reply = status_reply(mode="auto", tui_running=False, auto_owed=True, last_error=None)
    text = "\n".join(omen._service_lines({"socket": "/s", "status": reply}))
    assert "  Control: AUTO - the BIOS fan curve" in text
    assert "Service setting" not in text
    # with no TUI in the way an owed AUTO that has not gone out IS the retry loop
    assert "WARNING: a hand-back to BIOS auto is owed and not yet delivered" in text


def test_status_on_another_board_says_there_is_no_fan_control(omen):
    why = "board 1234 is not 8D2C: no fan control, and the EC is not read"
    reply = dict(status_reply(available=False, firmware_fan_max=None), board="1234",
                 unsupported=why,
                 ec={"ok": False, "error": why, "temps": {}, "fans": [], "heartbeat": None})
    text = "\n".join(omen._service_lines({"socket": "/s", "status": reply}))
    assert f"Fan control: NOT available on this board - {why}" in text
    assert f"EC: no readings - {why}" in text
    assert "Case fans" not in text and "Firmware fan-max" not in text


def test_without_the_checkout_the_collector_copy_is_used_and_labelled(omen, monkeypatch, tmp_path):
    _install_sources(omen, monkeypatch, tmp_path, checkout=False)
    text = text_of(run(tools_of(omen, False)["omen_status"].handler({})))
    assert "19.5% busy" in text and "Memory: 29.1/61.2 GB used" in text
    data = json_block(text)
    assert data["sources"]["sensors"].startswith("dashboard collector state.json")
    assert any(e.startswith("omenfan sensors: no omenfan package in") for e in data["errors"])
    assert "Not available this time: omenfan sensors: no omenfan package" in text


def test_with_every_source_gone_it_still_answers(omen):
    res = run(tools_of(omen, False)["omen_status"].handler(None))
    text = text_of(res)
    assert not res.get("is_error"), text
    for want in ("Fan service: NOT AVAILABLE", "GPU: unavailable - ",
                 "Temperatures (hwmon): none readable", "Host state: unavailable - ",
                 "retro-dashboard-collector is not running"):
        assert want in text, want
    errors = json_block(text)["errors"]
    assert [e.split(":")[0] for e in errors] == ["omenfan sensors", "gpu", "host state"]


def test_the_gpu_falls_back_to_a_fresh_collector_copy(omen, monkeypatch, tmp_path):
    monkeypatch.setattr(omen, "STATE_PATH", str(make_state(tmp_path / "state.json")))
    data = run(omen.gather_status())
    assert data["gpu"][0]["note"] == "from the dashboard collector"
    monkeypatch.setattr(omen, "STATE_PATH", str(make_state(tmp_path / "old.json", age=600)))
    data = run(omen.gather_status())
    assert "gpu" not in data and "not installed" in data["gpu_error"]
    assert data["host"]["stale"] is True


def test_the_status_tool_never_raises(omen, monkeypatch):
    async def boom():
        raise RuntimeError("kaboom")

    monkeypatch.setattr(omen, "gather_status", boom)
    res = run(tools_of(omen, False)["omen_status"].handler({}))
    assert res.get("is_error") is True and "kaboom" in text_of(res)


# --- the omenfan checkout ---------------------------------------------------------

def test_the_checkout_is_imported_privately_and_detect_is_never_called(omen, tmp_path):
    checkout = make_checkout(tmp_path / "checkout")
    path_before = list(sys.path)
    snap = omen.sample_sensors(str(checkout))
    assert sys.path == path_before
    assert "omenfan" not in sys.modules
    assert not (checkout / "omenfan" / "DETECT_CALLED").exists()
    calls = omen.load_omenfan(str(checkout)).SensorCollector.calls
    assert len(calls) == 2, "two refreshes: the rates are deltas"
    assert {(c["ec"], c["method"]) for c in calls} == {("ECDummy", "none")}
    caps = calls[0]["caps"]
    assert caps["ec_method"] == "none" and caps["wmi_available"] is False
    assert caps["has_nvidia"] is False and caps["hwmon_devices"] == {}
    assert caps["cpu_cores"] == (os.cpu_count() or 0) and caps["kernel"] == os.uname().release
    assert snap["cpu"]["usage_pct"] == 42.5 and snap["memory"]["total_gb"] == 64.0
    assert snap["source"] == f"omenfan 9.9.9-fake SensorCollector ({checkout.resolve()})"


def test_a_broken_checkout_is_reported_and_forgotten(omen, tmp_path):
    checkout = make_checkout(tmp_path / "checkout", broken=True)
    with pytest.raises(ImportError):
        omen.load_omenfan(str(checkout))
    assert not [m for m in sys.modules if m.startswith("_retro_omenfan_")]


def test_the_real_checkout_matches_the_caps_the_brain_builds(omen):
    if not (REAL_CHECKOUT / "omenfan" / "sensors.py").is_file():
        pytest.skip("omen-fan-control is not checked out on this host")
    snap = omen.sample_sensors(str(REAL_CHECKOUT))      # reads /proc and /sys only
    assert snap["source"].startswith("omenfan ")
    assert len(snap["cpu"]["per_core_pct"]) == (os.cpu_count() or 0)
    assert snap["memory"]["total_gb"] > 0 and snap["system"]["kernel"] == os.uname().release


# --- hwmon and the GPU --------------------------------------------------------------

def test_every_dimm_sensor_is_reported_with_its_marks_and_alarm(omen, tmp_path):
    chips = omen.read_hwmon(str(make_hwmon(tmp_path / "hwmon")))
    t = omen._temps_summary(chips)
    assert [(d["hwmon"], d["c"]) for d in t["dimms"]] == [
        ("hwmon3", 44.5), ("hwmon5", 46.8), ("hwmon6", 55.5), ("hwmon7", 44.0)]
    assert all(d["high"] == 55.0 and d["crit"] == 85.0 for d in t["dimms"])
    assert [d.get("alarm", False) for d in t["dimms"]] == [False, False, True, False]
    assert t["cpu_package_c"] == 50.0 and t["cpu_cores_c"]["max"] == 36.0
    assert [(f["chip"], f["rpm"]) for f in t["fans"]] == [("nct6798", 900)], \
        "the hp-wmi fan inputs are firmware calls and are never read"
    text = "\n".join(omen._temps_lines(t))
    assert "DIMMs (spd5118 x4): 44.5 / 46.8 / 55.5 / 44 C (high 55, crit 85)" in text
    assert "ALERT: spd5118 hwmon6 temp1 at 55.5 C - alarm (high mark 55 C)" in text


def test_a_sensor_near_its_high_mark_is_flagged(omen, tmp_path):
    d = tmp_path / "hwmon" / "hwmon0"
    d.mkdir(parents=True)
    (d / "name").write_text("spd5118\n")
    (d / "temp1_input").write_text("53500\n")
    (d / "temp1_max").write_text("55000\n")
    t = omen._temps_summary(omen.read_hwmon(str(tmp_path / "hwmon")))
    assert t["alerts"] == ["spd5118 hwmon0 temp1 at 53.5 C is within 2 C of its 55 C high mark"]


def test_gpu_power_is_measured_against_the_enforced_cap(omen, monkeypatch, tmp_path):
    monkeypatch.setattr(omen, "NVIDIA_SMI", make_smi(tmp_path))
    g = run(omen.read_gpus())[0]
    assert (g["power_w"], g["power_cap_w"], g["power_default_w"]) == (371.2, 400, 575)
    assert g["clock_limits"] == ["software power cap"]
    assert "371 W of the 400 W cap (93%; stock 575 W)" in omen._gpu_line(g)


def test_an_older_driver_gets_the_basic_query(omen, monkeypatch, tmp_path):
    monkeypatch.setattr(omen, "NVIDIA_SMI", make_smi(tmp_path, "--old"))
    g = run(omen.read_gpus())[0]
    assert g["power_cap_w"] == 400 and "power_default_w" not in g and "clock_limits" not in g


def test_a_missing_nvidia_smi_is_an_error_not_a_crash(omen):
    with pytest.raises(RuntimeError, match="not installed"):
        run(omen.read_gpus())


# --- a GPU that fell off the bus must not eat the brain's threads (2026-11-30 review) --

class _UnkillableProc:
    """An nvidia-smi stuck in the driver: it never answers and SIGKILL does
    nothing until the driver call returns (D state)."""

    def __init__(self):
        self.pid, self.returncode, self.kills = 4242, None, 0

    async def communicate(self):
        await asyncio.Event().wait()

    def kill(self):
        self.kills += 1


def test_a_hung_nvidia_smi_pins_no_thread_and_is_never_started_twice(omen, monkeypatch):
    """subprocess.run(timeout=) waits for a killed child WITHOUT a bound, so each
    omen_status call used to pin one more executor thread; after 28 the brain's
    getaddrinfo (every Ollama backend's connect) queued behind them for good."""
    procs = []

    async def fake_exec(*cmd, **kw):
        procs.append(_UnkillableProc())
        return procs[-1]
    monkeypatch.setattr(omen.asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(omen, "GPU_TIMEOUT", 0.05)

    async def go():
        errors = []
        for _ in range(35):                         # more calls than the executor has threads
            data = await omen.gather_status()
            errors.append(data.get("gpu_error") or "")
        loop = asyncio.get_running_loop()
        await asyncio.wait_for(loop.getaddrinfo("localhost", 80), 2.0)   # the executor is free
        procs[0].returncode = -9                    # the driver let go at last
        again = await omen._in_task(omen.read_gpus(), 1.0)
        return errors, again

    errors, again = run(go())
    assert errors[0].startswith("nvidia-smi did not answer within 0.05 s and was killed (pid 4242")
    assert all("still stuck in the driver, so no new one was started" in e for e in errors[1:]), \
        errors[1:3]
    assert len(procs) == 2 and procs[0].kills == 1, "one stuck nvidia-smi, then one new one"
    assert again[0] is None and "did not answer" in again[1]


def test_a_timed_out_nvidia_smi_is_killed_and_the_next_call_runs(omen, monkeypatch, tmp_path):
    monkeypatch.setattr(omen, "GPU_TIMEOUT", 0.5)

    async def go():
        monkeypatch.setattr(omen, "NVIDIA_SMI", make_smi(tmp_path, "--hang"))
        t = time.monotonic()
        first = await omen._in_task(omen.read_gpus(), 5.0)
        took = time.monotonic() - t
        proc = omen._GPU_STUCK[0]
        for _ in range(200):                        # SIGKILL works on a plain sleeper
            if proc.returncode is not None:
                break
            await asyncio.sleep(0.01)
        monkeypatch.setattr(omen, "NVIDIA_SMI", make_smi(tmp_path))
        return first, took, proc.returncode, await omen.read_gpus()

    first, took, rc, gpus = run(go())
    assert first[0] is None and "killed" in first[1] and took < 3
    assert rc is not None, "the killed nvidia-smi is reaped by the event loop"
    assert gpus[0]["power_cap_w"] == 400 and omen._GPU_STUCK is None


def test_a_stuck_thread_source_is_not_started_again(omen):
    gate, calls = threading.Event(), []

    def hwmon_read():
        calls.append(1)
        gate.wait(10)
        return ["ok"]

    async def go():
        first = await omen._in_thread(hwmon_read, timeout=0.1)
        second = await omen._in_thread(hwmon_read, timeout=0.1)
        gate.set()
        for _ in range(200):
            if "hwmon_read" not in omen._THREAD_BUSY:
                break
            await asyncio.sleep(0.01)
        third = await omen._in_thread(hwmon_read, timeout=2)
        return first, second, third

    first, second, third = run(go())
    assert first == (None, "no answer within 0.1 s")
    assert second[0] is None and "still running" in second[1]
    assert third == (["ok"], None)
    assert len(calls) == 2, "the stuck read pinned one thread, not one per call"


def test_a_hung_lsblk_is_abandoned_not_waited_for(omen, monkeypatch):
    made = []

    class StuckPopen:
        def __init__(self, args, **kw):
            self.args, self.pid, self.returncode = args, 777, None
            made.append(self)

        def communicate(self, timeout=None):
            raise subprocess.TimeoutExpired(self.args, timeout)

        def kill(self):
            pass

        def wait(self, timeout=None):
            raise subprocess.TimeoutExpired(self.args, timeout)

        def poll(self):
            return None

    monkeypatch.setattr(omen.subprocess, "Popen", StuckPopen)
    t = time.monotonic()
    first, second = omen._block_devices(), omen._block_devices()
    assert time.monotonic() - t < 2, "the wait after a kill is bounded"
    assert len(made) == 1, "a stuck lsblk is not started a second time"
    assert omen._stuck("lsblk") == 777
    assert isinstance(first, list) and isinstance(second, list)   # /sys/block instead


def test_a_callable_policy_is_asked_at_every_call(omen):
    """A retro PC's live chat keeps its tools for up to 30 idle minutes: turning
    omen.control_from_boxes off must reach the very next omen_set_fan call."""
    policy = {"allow": True}
    tools = {t.name: t for t in omen.build_omen_tools(lambda: policy["allow"],
                                                      requested_by="retro PC 192.168.1.124")}
    assert "Use it only when the admin explicitly asks" in tools["omen_set_fan"].description

    async def go():
        async with FakeService(omen.socket_path(), lambda r: status_reply()) as svc:
            policy["allow"] = False
            refused = await tools["omen_set_fan"].handler({"mode": "max", "reason": "hot"})
            status = await tools["omen_status"].handler({})
        return svc, refused, status

    svc, refused, status = run(go())
    assert refused == {"content": [{"type": "text", "text": omen.REFUSAL}], "is_error": True}
    assert svc.requests == [{"op": "status"}], "nothing but the status read reached the service"
    assert "Fan control from this chat: no" in text_of(status)

    def broken():
        raise RuntimeError("config unreadable")
    t = {x.name: x for x in omen.build_omen_tools(broken)}
    res = run(t["omen_set_fan"].handler({"mode": "auto", "reason": "x"}))
    assert text_of(res) == omen.REFUSAL, "a policy that cannot be read never grants control"
    assert omen.ACCEPTS_CONTROL_CALLABLE is True


# --- small things that render ---------------------------------------------------------

def test_times_render_from_epoch_or_iso(omen):
    soon = time.time() + 30 * 60
    assert "min from now)" in omen._fmt_when(soon)
    assert omen._fmt_when("not a time") == "not a time"
    assert omen._when("2026-11-30T12:12:17-05:00") is not None
    assert omen._when("2026-11-30T17:12:17Z") == omen._when("2026-11-30T12:12:17-05:00")
    assert omen._fmt_dur(682689) == "7d21h" and omen._fmt_dur(7380) == "2h03m"


# --- the contract with the real root service (scripts/omen/omen_fan_service.py) --------
#
# The two halves are written separately; these tests put this module's requests
# through the service's own parser and its own socket server, with a stand-in
# controller (no EC, no WMI). They skip only when the service file is not in the
# tree at all - a renamed function fails here on purpose, because that is drift.

def _load_service():
    if not SERVICE.is_file():
        pytest.skip("scripts/omen/omen_fan_service.py is not in this tree")
    spec = importlib.util.spec_from_file_location("omen_fan_service_contract", SERVICE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_request_the_brain_builds_passes_the_services_parser(omen):
    svc = _load_service()
    odd = "zwj" + chr(0x200D) + " soft" + chr(0xAD) + "\tend" + chr(0xFEFF)
    built = [
        omen.validate_set_args({"mode": "max", "reason": "hot"}, "web admin Perry"),
        omen.validate_set_args({"mode": "max", "minutes": 240, "reason": "x" * 200}, "w" * 300),
        omen.validate_set_args({"mode": "max", "minutes": "1", "reason": odd}, odd),
        omen.validate_set_args({"mode": "auto", "minutes": 30, "reason": "quiet"}),
    ]
    for req in built:
        parsed = svc.parse_request(json.dumps(req, separators=(",", ":")).encode("utf-8"))
        assert (parsed["mode"], parsed["requested_by"], parsed["reason"]) == \
            (req["mode"], req["requested_by"], req["reason"])
        assert parsed["minutes"] == req.get("minutes")
    assert svc.parse_request(b'{"op":"status"}') == {"op": "status"}


def test_the_client_and_the_real_socket_server_agree(omen):
    svc = _load_service()

    class Controller:                       # stands in for the real one: no EC, no WMI
        def __init__(self):
            self.sets = []

        def status(self):
            return status_reply()

        def request_set(self, mode, minutes, requested_by, reason, peer=""):
            self.sets.append((mode, minutes, requested_by, reason))
            return status_reply(mode, FANS_MAX if mode == "max" else FANS_AUTO,
                                {"ok": True, "detail": "fake read-back"},
                                requested_by=requested_by, reason=reason,
                                lease_remaining_s=(minutes or 0) * 60 or None)

    ctl = Controller()
    server = svc.SocketServer(ctl, omen.socket_path())
    stop = threading.Event()
    thread = threading.Thread(target=server.serve, args=(stop,), daemon=True)
    thread.start()
    try:
        tools = tools_of(omen, True, "web admin Perry")
        done = run(tools["omen_set_fan"].handler({"mode": "max", "minutes": 15, "reason": "hot"}))
        back = run(tools["omen_set_fan"].handler({"mode": "auto", "reason": "done"}))
        status = run(tools["omen_status"].handler({}))
    finally:
        stop.set()
        thread.join(5)
        server.close()
    assert ctl.sets == [("max", 15, "web admin Perry", "hot"),
                        ("auto", None, "web admin Perry", "done")]
    assert text_of(done).startswith("Done and verified: the case fans are at MAX (fake read-back)")
    assert "for 15 min" in text_of(done)
    assert text_of(back).startswith("Done and verified: the case fans are back on BIOS auto")
    assert "Fan service (root, " in text_of(status) and "v1.0.0" in text_of(status)
