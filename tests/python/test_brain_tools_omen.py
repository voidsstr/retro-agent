"""One set of fleet tools for both backends, and the OMEN fan tools wired into it.

scripts/retro_brain_tools.py was split (2026-11-30) so the SAME tool objects -
and so the same confirm gate - serve both brains: build_retro_tools(origin,
omen_control) returns them, build_retro_server() wraps that list in the MCP
server the Claude path uses, and the local-model backend calls their handlers
directly.

The OMEN tools (scripts/retro_brain_omen.py, written separately: omen_status
shows what the omenfan app shows, omen_set_fan changes the fans) join that set
when the module is present. This file uses a FAKE omen module, so it holds
whether or not the real one has landed:

  * absent -> exactly the fleet tools (eight + the three knowledge tools), nothing else changes;
  * present -> omen_status + omen_set_fan, in both backends, with
    allow_control True for a web admin chat and False for a retro PC unless
    backends.json says omen.control_from_boxes;
  * broken (import fails, builder raises, a name collides) -> logged, never
    fatal: the fleet tools still load;
  * loaded lazily - importing the tools module must not touch it, because
    other tests load the tools module on a stub whose @tool returns the bare
    function (test_3dfx_driver_guard.py, test_ipxsetup_agent.py).

Run: pytest tests/python/test_brain_tools_omen.py
"""

import asyncio
import json
import logging
import shutil
import sys
import tempfile
import types
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from brain_test_support import SCRIPTS, load_brain, load_module, make_sdk  # noqa: E402

FLEET = ["retro_list_machines", "retro_command", "retro_screenshot", "retro_upload",
         "retro_download", "ai_list", "ai_load", "ai_infer",
         "knowledge_search", "knowledge_get", "knowledge_remember"]
REFUSAL = "Fan control is only available from the site's admin chat."


def fake_omen(sdk, calls, names=("omen_status", "omen_set_fan")):
    omen = types.ModuleType("scripts.retro_brain_omen")

    def build_omen_tools(allow_control):
        calls.append(allow_control)
        out = []
        if "omen_status" in names:
            @sdk.tool("omen_status", "Everything the omenfan app shows.",
                      {"type": "object", "properties": {}})
            async def omen_status(args):
                return {"content": [{"type": "text", "text": "CPU 48C, fans 1200 rpm"}]}
            out.append(omen_status)
        for extra in names:
            if extra in ("omen_status",):
                continue
            @sdk.tool(extra, "Change the fan speed or mode like the app does.",
                      {"type": "object", "properties": {"mode": {"type": "string"}},
                       "required": ["mode"]})
            async def omen_set_fan(args):
                if not allow_control:
                    return {"content": [{"type": "text", "text": REFUSAL}], "is_error": True}
                return {"content": [{"type": "text", "text": f"fans set to {args['mode']}"}]}
            out.append(omen_set_fan)
        return out

    omen.build_omen_tools = build_omen_tools
    return omen


_BEHAVE = {"fn": None}         # what the stub `claude` does, for the tests that run one


@pytest.fixture
def sdk(monkeypatch):
    s = make_sdk(lambda acct, prompt, client: _BEHAVE["fn"](acct, prompt, client))
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", s)
    yield s
    _BEHAVE["fn"] = None


def tools_module(monkeypatch, omen=None, tag="t"):
    """The REAL retro_brain_tools on the stub SDK, with `omen` (None = absent)."""
    monkeypatch.setitem(sys.modules, "scripts.retro_brain_omen", omen)
    monkeypatch.setitem(sys.modules, "retro_brain_omen", None)
    return load_module(monkeypatch, f"retro_brain_tools_omen_{tag}", SCRIPTS / "retro_brain_tools.py")


def names(tools):
    return [t.name for t in tools]


async def call(tools, name, **args):
    tool = next(t for t in tools if t.name == name)
    out = await tool.handler(args)
    return out["content"][0]["text"]


# --- the tools module on its own --------------------------------------------

def test_without_the_omen_module_there_are_exactly_the_fleet_tools(sdk, monkeypatch):
    T = tools_module(monkeypatch, omen=None)
    assert names(T.build_retro_tools("192.168.1.150")) == FLEET
    assert names(T.build_retro_tools(None, omen_control=True)) == FLEET
    server = T.build_retro_server("192.168.1.150")
    assert server["name"] == "retro" and names(server["tools"]) == FLEET
    assert T.omen_tool_names() == [] and T.omen_tools(True) == []
    assert T.TOOL_NAMES == [f"mcp__retro__{n}" for n in FLEET]


def test_importing_the_tools_module_does_not_load_the_omen_tools(sdk, monkeypatch):
    calls = []
    T = tools_module(monkeypatch, omen=fake_omen(sdk, calls))
    assert calls == [], "the OMEN module is loaded on first use only"
    T.build_retro_tools(None)
    assert calls == [False]


def test_omen_tools_join_with_allow_control_passed_through(sdk, monkeypatch):
    calls = []
    T = tools_module(monkeypatch, omen=fake_omen(sdk, calls))
    web = T.build_retro_tools(None, omen_control=True)
    box = T.build_retro_tools("192.168.1.150")
    assert names(web) == names(box) == FLEET + ["omen_status", "omen_set_fan"]
    assert calls == [True, False]
    assert asyncio.run(call(web, "omen_set_fan", mode="max")) == "fans set to max"
    assert asyncio.run(call(box, "omen_set_fan", mode="max")) == REFUSAL
    assert asyncio.run(call(box, "omen_status")) == "CPU 48C, fans 1200 rpm"
    assert names(T.build_retro_server(None, omen_control=True)["tools"]) == names(web)
    assert T.omen_tool_names() == ["mcp__retro__omen_status", "mcp__retro__omen_set_fan"]


def test_a_failing_builder_is_logged_and_the_fleet_tools_still_load(sdk, monkeypatch, caplog):
    omen = types.ModuleType("scripts.retro_brain_omen")

    def build_omen_tools(allow_control):
        raise RuntimeError("no WMI on this host")
    omen.build_omen_tools = build_omen_tools
    T = tools_module(monkeypatch, omen=omen)
    with caplog.at_level(logging.WARNING):
        assert names(T.build_retro_tools(None, omen_control=True)) == FLEET
    assert any("no WMI on this host" in r.getMessage() for r in caplog.records)


def test_a_module_without_the_builder_is_logged(sdk, monkeypatch, caplog):
    T = tools_module(monkeypatch, omen=types.ModuleType("scripts.retro_brain_omen"))
    with caplog.at_level(logging.WARNING):
        assert T.omen_tools(True) == []
    assert any("has no build_omen_tools" in r.getMessage() for r in caplog.records)


def test_an_omen_module_that_cannot_import_is_logged(sdk, monkeypatch, tmp_path, caplog):
    pkg = tmp_path / "omenpkg"
    pkg.mkdir()
    (pkg / "retro_brain_omen.py").write_text("import definitely_not_installed_xyz\n")
    monkeypatch.setitem(sys.modules, "scripts.retro_brain_omen", None)
    T = load_module(monkeypatch, "retro_brain_tools_omen_imp", SCRIPTS / "retro_brain_tools.py")
    monkeypatch.delitem(sys.modules, "retro_brain_omen", raising=False)
    monkeypatch.syspath_prepend(str(pkg))
    with caplog.at_level(logging.WARNING):
        assert names(T.build_retro_tools(None, omen_control=True)) == FLEET
    assert any("definitely_not_installed_xyz" in r.getMessage() for r in caplog.records)


def test_an_omen_tool_cannot_replace_a_fleet_tool(sdk, monkeypatch, caplog):
    calls = []
    T = tools_module(monkeypatch, omen=fake_omen(sdk, calls, names=("omen_status", "retro_command")))
    with caplog.at_level(logging.WARNING):
        tools = T.build_retro_tools(None, omen_control=True)
    assert names(tools) == FLEET + ["omen_status"]
    assert any("collides" in r.getMessage() for r in caplog.records)


# --- wired into the brain ---------------------------------------------------

def brain_with_real_tools(tmp_path, monkeypatch, sdk, omen):
    T = tools_module(monkeypatch, omen=omen)
    monkeypatch.setitem(sys.modules, "scripts.retro_brain_tools", T)
    return load_brain(tmp_path, monkeypatch, sdk=sdk, tools=T)


def test_the_claude_path_lists_and_serves_the_omen_tools_per_chat(sdk, monkeypatch, tmp_path):
    calls = []
    mod = brain_with_real_tools(tmp_path, monkeypatch, sdk, fake_omen(sdk, calls))
    web = mod.options_for("web-3", None)
    box = mod.options_for("192.168.1.150", None)
    for opts in (web, box):
        assert "mcp__retro__omen_status" in opts.allowed_tools
        assert "mcp__retro__omen_set_fan" in opts.allowed_tools
        assert names(opts.mcp_servers["retro"]["tools"]) == FLEET + ["omen_status", "omen_set_fan"]
    assert asyncio.run(call(web.mcp_servers["retro"]["tools"], "omen_set_fan", mode="quiet")) \
        == "fans set to quiet"
    assert asyncio.run(call(box.mcp_servers["retro"]["tools"], "omen_set_fan", mode="quiet")) \
        == REFUSAL, "a retro PC gets read-only OMEN status by default"
    assert "omen_set_fan" in web.system_prompt["append"]
    assert box.system_prompt["append"] == mod.SYSTEM_APPEND


def test_the_config_flag_gives_retro_pcs_fan_control(sdk, monkeypatch, tmp_path):
    calls = []
    mod = brain_with_real_tools(tmp_path, monkeypatch, sdk, fake_omen(sdk, calls))
    cfg = tmp_path / "backends.json"
    cfg.write_text(json.dumps({"omen": {"control_from_boxes": True}}))
    mod.BACKENDS = mod.backends.Registry(cfg)
    box = mod.options_for("192.168.1.150", None)
    assert asyncio.run(call(box.mcp_servers["retro"]["tools"], "omen_set_fan", mode="max")) \
        == "fans set to max"
    assert asyncio.run(call(mod.local_model_tools("192.168.1.150"), "omen_set_fan", mode="max")) \
        == "fans set to max"


def test_the_local_model_backend_gets_the_same_omen_policy(sdk, monkeypatch, tmp_path):
    calls = []
    mod = brain_with_real_tools(tmp_path, monkeypatch, sdk, fake_omen(sdk, calls))
    web = mod.local_model_tools("web-3")
    box = mod.local_model_tools("192.168.1.150")
    assert names(web) == names(box) == FLEET + ["omen_status", "omen_set_fan"]
    assert asyncio.run(call(web, "omen_set_fan", mode="max")) == "fans set to max"
    assert asyncio.run(call(box, "omen_set_fan", mode="max")) == REFUSAL


def test_without_the_omen_module_the_brain_is_unchanged(sdk, monkeypatch, tmp_path):
    mod = brain_with_real_tools(tmp_path, monkeypatch, sdk, None)
    box = mod.options_for("192.168.1.150", None)
    assert box.allowed_tools == mod.BUILTIN_TOOLS + [f"mcp__retro__{n}" for n in FLEET]
    assert names(box.mcp_servers["retro"]["tools"]) == FLEET
    assert "omen_set_fan" not in mod.options_for("web-3", None).system_prompt["append"]


def test_the_requester_reaches_a_builder_that_takes_it(sdk, monkeypatch):
    seen = []
    omen = types.ModuleType("scripts.retro_brain_omen")

    def build_omen_tools(allow_control=False, requested_by=None):
        seen.append((allow_control, requested_by))
        return []
    omen.build_omen_tools = build_omen_tools
    T = tools_module(monkeypatch, omen=omen)
    T.build_retro_tools(None, omen_control=True, omen_requested_by="web admin Perry (site user #3)")
    T.build_retro_tools("192.168.1.150")
    assert seen == [(True, "web admin Perry (site user #3)"), (False, None)]


def test_a_one_argument_builder_still_works_when_a_requester_is_given(sdk, monkeypatch):
    calls = []
    T = tools_module(monkeypatch, omen=fake_omen(sdk, calls))       # build_omen_tools(allow_control)
    tools = T.build_retro_tools(None, omen_control=True, omen_requested_by="web admin Perry")
    assert names(tools) == FLEET + ["omen_status", "omen_set_fan"] and calls == [True]


def test_the_brain_names_the_requester_without_an_email(sdk, monkeypatch, tmp_path):
    seen = []
    omen = types.ModuleType("scripts.retro_brain_omen")

    def build_omen_tools(allow_control=False, requested_by=None):
        seen.append((allow_control, requested_by))
        return []
    omen.build_omen_tools = build_omen_tools
    mod = brain_with_real_tools(tmp_path, monkeypatch, sdk, omen)
    mod.WEB_ADMINS["web-3"] = {"id": "3", "name": "Perry", "email": "admin@example.com"}
    mod.options_for("web-3", None)
    mod.local_model_tools("web-3")
    mod.options_for("192.168.1.150", None)
    assert (True, "web admin #3 Perry") in seen
    assert all("@" not in (who or "") for _, who in seen)
    assert (False, None) in seen, "a retro PC without control passes no requester"


# --- 2026-11-30 review: the box policy is LIVE, and the local gate is wired ----------

class _FanService:
    """The root fan service's protocol on a temp socket: records every request."""

    def __init__(self, path):
        self.path, self.requests = str(path), []

    async def __aenter__(self):
        self.server = await asyncio.start_unix_server(self._client, path=self.path)
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        await self.server.wait_closed()

    async def _client(self, reader, writer):
        try:
            line = await reader.readline()
            if line:
                req = json.loads(line)
                self.requests.append(req)
                reply = {"board": "8D2C", "ec": {"fans": []},
                         "control": {"mode": req.get("mode", "auto"),
                                     "verified": {"ok": True, "detail": "fake read-back"}}}
                writer.write((json.dumps(reply) + "\n").encode())
                await writer.drain()
        finally:
            writer.close()


@pytest.fixture
def real_omen_brain(sdk, monkeypatch, tmp_path):
    """The REAL brain + tools + OMEN module, every OMEN host seam on a fake."""
    sock_dir = Path(tempfile.mkdtemp(prefix="omenpol-"))      # AF_UNIX paths stop at 108 bytes
    monkeypatch.setenv("RETRO_OMEN_SOCKET", str(sock_dir / "omen.sock"))
    monkeypatch.setenv("RETRO_OMENFAN_PATH", str(tmp_path / "no-checkout"))
    omen = load_module(monkeypatch, "scripts.retro_brain_omen", SCRIPTS / "retro_brain_omen.py")
    for attr, value in (("STATE_PATH", tmp_path / "no-state.json"),
                        ("HWMON_ROOT", tmp_path / "no-hwmon")):
        monkeypatch.setattr(omen, attr, str(value))
    monkeypatch.setattr(omen, "NVIDIA_SMI", [str(tmp_path / "no-nvidia-smi")])
    monkeypatch.setitem(sys.modules, "retro_brain_omen", None)
    T = load_module(monkeypatch, "retro_brain_tools_omenpol", SCRIPTS / "retro_brain_tools.py")
    monkeypatch.setitem(sys.modules, "scripts.retro_brain_tools", T)
    mod = load_brain(tmp_path, monkeypatch, sdk=sdk, tools=T)
    cfg = tmp_path / "backends.json"
    mod.BACKENDS = mod.backends.Registry(cfg, check_every_s=0)
    yield mod, cfg, sock_dir / "omen.sock", T
    shutil.rmtree(sock_dir, ignore_errors=True)


def _set_policy(cfg, on):
    cfg.write_text(json.dumps({"omen": {"control_from_boxes": on}}))


def _fan(tools):
    return next(t for t in tools if t.name == "omen_set_fan")


def test_turning_box_fan_control_off_reaches_tools_already_built(real_omen_brain):
    """A box's live claude session keeps the MCP server it was built with for up
    to 30 idle minutes; the tool it holds must ask the policy at call time."""
    mod, cfg, sock, T = real_omen_brain
    _set_policy(cfg, True)
    held_claude = mod.options_for("192.168.1.124", None).mcp_servers["retro"]["tools"]
    held_local = mod.local_model_tools("192.168.1.124")

    async def go():
        async with _FanService(sock) as svc:
            _set_policy(cfg, False)                    # the operator turns it back off
            outs = [await _fan(held_claude).handler({"mode": "max", "reason": "x"}),
                    await _fan(held_local).handler({"mode": "max", "reason": "x"})]
            _set_policy(cfg, True)
            allowed = await _fan(held_claude).handler({"mode": "max", "minutes": 5, "reason": "x"})
            return svc.requests, outs, allowed

    reqs, outs, allowed = asyncio.run(asyncio.wait_for(go(), 20))
    for out in outs:
        assert out["is_error"] and out["content"][0]["text"] == REFUSAL
    assert [r["op"] for r in reqs] == ["set"], "only the call made while it was on reached it"
    assert reqs[0]["requested_by"] == "retro PC 192.168.1.124" and not allowed.get("is_error")


def test_a_box_session_is_rebuilt_when_its_fan_policy_changes(real_omen_brain, sdk):
    """Both ways: off -> on gives the next prompt control, on -> off takes it."""
    mod, cfg, sock, T = real_omen_brain
    results = []

    async def behave(acct, prompt, client):
        tools = client.options.mcp_servers["retro"]["tools"]
        results.append(await _fan(tools).handler({"mode": "auto", "reason": prompt}))
        return [sdk.StreamEvent(parent_tool_use_id=None,
                                event={"type": "content_block_delta",
                                       "delta": {"type": "text_delta", "text": f"{prompt} ok\n"}}),
                sdk.ResultMessage(session_id="sid-1", result="ok", is_error=False)]

    _BEHAVE["fn"] = behave
    sdk.ClaudeSDKClient.instances.clear()

    async def go():
        async with _FanService(sock) as svc:
            pool = mod.SessionPool()
            sessions, accounts = mod.SessionStore(mod.SESSIONS_FILE), mod.AccountManager()
            for prompt, on in (("first", False), ("second", True), ("third", False)):
                _set_policy(cfg, on)
                await mod.run_prompt("192.168.1.124", len(results) + 1, prompt, sessions,
                                     accounts, pool)
            await pool.discard("192.168.1.124", None)
            return svc.requests

    reqs = asyncio.run(asyncio.wait_for(go(), 30))
    assert [r.get("is_error", False) for r in results] == [True, False, True]
    assert [r["reason"] for r in reqs] == ["second"]
    assert len(sdk.ClaudeSDKClient.instances) == 3, "one claude per policy the box ran under"
    assert all(c.disconnected for c in sdk.ClaudeSDKClient.instances)


def test_the_local_model_route_carries_the_tools_gate(real_omen_brain, monkeypatch, tmp_path):
    mod, cfg, sock, T = real_omen_brain
    cfg.write_text(json.dumps({"backends": [
        {"id": "claude", "kind": "claude", "label": "Claude"},
        {"id": "local", "kind": "ollama", "label": "q", "url": "http://127.0.0.1:9",
         "model": "qwen3:14b"}]}))
    monkeypatch.setenv("RETRO_BRAIN_OLLAMA_STATE", str(tmp_path / "ollama-state"))
    ollama = load_module(monkeypatch, "retro_brain_ollama_gate_t", SCRIPTS / "retro_brain_ollama.py")
    r = mod.BackendRouter(mod.BACKENDS, ("s", "a", "p"), ollama_module=ollama)
    pool = r.pick("web-3", "local")[1][2]
    assert pool.gate is T.gate_reason
    assert pool.gate("EXEC shutdown -r -t 0") and pool.gate("SYSINFO") is None
