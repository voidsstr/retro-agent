"""Shared stubs for the chat-brain tests that must not run the real Agent SDK.

The suite runs under the system python, which has no claude_agent_sdk (only the
brain's venv does), and a test must never spend an API call or spawn the
`claude` CLI. So the SDK is replaced by a stub whose ClaudeSDKClient / query()
replay a scripted list of messages - the same approach as
test_chat_brain_resilience.py, plus `tool` / `create_sdk_mcp_server`, so the
REAL scripts/retro_brain_tools.py can be loaded on top of it when a test needs
the real tool objects (the OMEN wiring, the confirm gate).

A scripted reply is a list of messages; an Exception instance in the list is
raised at that point (a stream that breaks mid-answer).
"""

import asyncio
import importlib.util
import itertools
import json
import sys
import time
import types
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
SCRIPTS = REPO / "scripts"
BRAIN = SCRIPTS / "retro_chat_brain.py"
_n = itertools.count()


# --- the stub Agent SDK -----------------------------------------------------

class _Msg:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def make_sdk(behave):
    """`behave(account_home, prompt, client)` -> awaitable list of messages."""
    sdk = types.ModuleType("claude_agent_sdk")

    class AssistantMessage(_Msg): pass
    class SystemMessage(_Msg): pass
    class ResultMessage(_Msg): pass
    class StreamEvent(_Msg): pass
    class TextBlock(_Msg): pass
    class ToolUseBlock(_Msg): pass

    class ClaudeAgentOptions(_Msg): pass
    class HookMatcher(_Msg): pass

    class SdkMcpTool:
        def __init__(self, name, description, input_schema, handler, annotations=None):
            self.name, self.description = name, description
            self.input_schema, self.handler = input_schema, handler

    def tool(name, description, input_schema, annotations=None):
        return lambda handler: SdkMcpTool(name, description, input_schema, handler)

    def create_sdk_mcp_server(name, version="1.0.0", tools=None):
        return {"type": "sdk", "name": name, "tools": list(tools or [])}

    async def _replay(account, prompt, client):
        for m in await behave(account, prompt, client):
            if isinstance(m, BaseException):
                raise m
            yield m

    class ClaudeSDKClient:
        instances = []

        def __init__(self, options=None):
            self.options = options
            self.connects = 0
            self.disconnected = False
            self.prompts = []
            ClaudeSDKClient.instances.append(self)

        @property
        def account(self):
            env = getattr(self.options, "env", None)
            return env.get("HOME") if env else None

        async def connect(self, prompt=None):
            self.connects += 1

        async def query(self, prompt, session_id="default"):
            async for m in prompt:
                self.prompts.append(m["message"]["content"])

        async def receive_response(self):
            async for m in _replay(self.account, self.prompts[-1], self):
                yield m

        async def disconnect(self):
            self.disconnected = True

    query_calls = []

    async def query(prompt=None, options=None):
        text = None
        async for m in prompt:
            text = m["message"]["content"]
        query_calls.append((text, options))
        env = getattr(options, "env", None)
        async for m in _replay(env.get("HOME") if env else None, text, None):
            yield m

    for name, obj in list(locals().items()):
        if isinstance(obj, type) or callable(obj):
            setattr(sdk, name, obj)
    sdk.query_calls = query_calls
    return sdk


def text_event(sdk, text, parent=None):
    return sdk.StreamEvent(parent_tool_use_id=parent,
                           event={"type": "content_block_delta",
                                  "delta": {"type": "text_delta", "text": text}})


def answer(sdk, text, sid="sid-1"):
    return [text_event(sdk, text), sdk.ResultMessage(session_id=sid, result=text, is_error=False)]


# --- stub guard / tools -----------------------------------------------------

def stub_guard():
    guard = types.ModuleType("scripts.retro_brain_guard")
    guard.calls = []

    def build_pretooluse_hook(*a, **k):
        guard.calls.append(("pretooluse", a, k))
        return lambda *x, **y: None

    def build_can_use_tool(*a, **k):
        guard.calls.append(("can_use_tool", a, k))
        return None

    guard.build_pretooluse_hook = build_pretooluse_hook
    guard.build_can_use_tool = build_can_use_tool
    return guard


class FakeTool:
    """An SdkMcpTool look-alike for local-model tests."""

    def __init__(self, name, schema=None, fn=None, description=None):
        self.name = name
        self.description = description or f"The {name} tool. It does a thing."
        self.input_schema = schema if schema is not None else {"type": "object", "properties": {}}
        self.calls = []
        self._fn = fn

    async def handler(self, args):
        self.calls.append(args)
        if self._fn is None:
            return {"content": [{"type": "text", "text": f"{self.name} ok"}]}
        out = self._fn(args)
        if asyncio.iscoroutine(out):
            out = await out
        return out


def stub_tools(tool_names=None, local_tools=None, omen_names=()):
    """A scripts.retro_brain_tools stand-in that records how it was called.

    Without `local_tools`/`omen_names` it has exactly the surface the old stub
    in test_chat_brain_resilience.py has (TOOL_NAMES + build_retro_server(host))."""
    tools = types.ModuleType("scripts.retro_brain_tools")
    tools.TOOL_NAMES = list(tool_names or [])
    tools.calls = []

    def build_retro_server(*a, **k):
        tools.calls.append(("server", a, k))
        return {"type": "sdk", "name": "retro", "args": a, "kwargs": k}

    tools.build_retro_server = build_retro_server
    if local_tools is not None:
        def build_retro_tools(*a, **k):
            tools.calls.append(("tools", a, k))
            return list(local_tools)
        tools.build_retro_tools = build_retro_tools
    if omen_names:
        tools.omen_tool_names = lambda: list(omen_names)
    return tools


# --- loading ----------------------------------------------------------------

def load_module(monkeypatch, name, path):
    """Import `path` as module `name` (registered in sys.modules for the test)."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, mod)
    spec.loader.exec_module(mod)
    return mod


def load_brain(tmp_path, monkeypatch, behave=None, *, sdk=None, tools=None, guard=None,
               path=BRAIN, tag="new", persistent=True):
    """Load a brain module (the working tree's, or any other source file) with a
    stub SDK/tools/guard, its queue dirs under tmp_path/<tag>-chat."""
    if sdk is None:
        sdk = make_sdk(behave)
        monkeypatch.setitem(sys.modules, "claude_agent_sdk", sdk)
    tools = tools if tools is not None else stub_tools()
    guard = guard if guard is not None else stub_guard()
    monkeypatch.setitem(sys.modules, "scripts.retro_brain_tools", tools)
    monkeypatch.setitem(sys.modules, "scripts.retro_brain_guard", guard)
    monkeypatch.setattr(sys, "path", list(sys.path))        # the brain prepends its repo
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / f"{tag}-chat"))
    monkeypatch.setenv("RETRO_BRAIN_SESSIONS", str(tmp_path / f"{tag}-state" / "brain-sessions.json"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_POOL_ROOT", str(tmp_path / "no-pool"))
    monkeypatch.setenv("RETRO_BRAIN_PERSISTENT", "1" if persistent else "0")
    monkeypatch.delenv("RETRO_BRAIN_BACKENDS", raising=False)
    monkeypatch.delenv("RETRO_BRAIN_BACKEND", raising=False)
    # Shared memory off unless a test turns it on - and never the real store or
    # the real service's socket (RETRO_KNOWLEDGE_SOCK defaults to the runtime dir).
    monkeypatch.setenv("RETRO_BRAIN_KNOWLEDGE", "0")
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / f"{tag}-knowledge"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / f"{tag}-knowledge" / "none.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / f"{tag}-knowledge" / "status.json"))
    spec = importlib.util.spec_from_file_location(f"retro_chat_brain_{tag}_{next(_n)}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for d in (mod.ROOT, mod.INBOX, mod.OUTBOX, mod.STATUS_OUTBOX, mod.QUEUED,
              mod.PROCESSING, mod.INTERRUPTED):
        d.mkdir(parents=True, exist_ok=True)
    mod.sdk = sdk
    mod.stub_tools = tools
    mod.stub_guard = guard
    return mod


class StepClock:
    """time.time() that moves 2 ms per call, so status files (named by the
    millisecond) never collide and two runs name them identically."""

    def __init__(self, start=1_800_000_000.0):
        self.t = start

    def time(self):
        self.t += 0.002
        return self.t

    def __getattr__(self, name):
        return getattr(time, name)


# --- reading a brain's output -----------------------------------------------

def outbox(mod, host=None):
    """{filename: payload} of every outbox file (of one host, if given)."""
    pat = f"{host}-*.json" if host else "*.json"
    return {p.name: json.loads(p.read_text()) for p in sorted(mod.OUTBOX.glob(pat))}


def chat_text(mod, host):
    files = sorted(mod.OUTBOX.glob(f"{host}-*.json"),
                   key=lambda p: (json.loads(p.read_text())["seq"], p.name))
    return "".join("".join(json.loads(p.read_text())["chunks"]) for p in files)


def statuses(mod, host=None):
    pat = f"{host}-*.json" if host else "*.json"
    return [json.loads(p.read_text())["text"] for p in sorted(mod.STATUS_OUTBOX.glob(pat))]


def put_prompt(mod, host, seq, text, **extra):
    (mod.INBOX / f"{host}-{seq}.json").write_text(
        json.dumps({"host": host, "seq": seq, "prompt": text, **extra}))


async def until(pred, timeout=5.0):
    for _ in range(int(timeout / 0.01)):
        if pred():
            return True
        await asyncio.sleep(0.01)
    return pred()


def run(coro, timeout=30):
    return asyncio.run(asyncio.wait_for(coro, timeout))
