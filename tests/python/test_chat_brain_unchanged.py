"""A retro PC's chat is exactly what it was before web chats and backends existed.

The 2026-11-30 change (web admin chats from the LAN party site, a choice of
Claude or local Ollama models, the OMEN fan tools) made one hard promise: a
retro PC's prompts, and the default Claude path, are unchanged in every way.

This file checks that promise by DIFFERENCE, not by description. It loads the
brain as it was at BASELINE - the last commit before that change, read with
`git show` - beside the working tree's brain, wired the way the new main()
wires it (a backend registry with no backends.json, a BackendRouter), runs the
same scripted conversations through both, and compares everything a retro PC,
the daemon or the journal can observe:

  * the ClaudeAgentOptions handed to the SDK - system prompt, tools, the retro
    server call, hooks, cwd, resume, env - for every `claude` process started;
  * every outbox file, by name and payload, and every status line, in order;
  * the persisted session ids, the accounts' failover state, the queue dirs;
  * the brain's log lines.

The scenarios cover what the brain's earlier fixes pinned: streaming with
thinking, tool calls, subagent noise and Unicode folding; the one-shot path;
account failover; every account failing (auth, and not auth); a failure
mid-answer; a dead session; a queued prompt and the 15-minute cap; restart
recovery.

It SKIPS (loudly) when git or the baseline commit is unavailable, e.g. in a
shallow clone. When the Claude path is changed ON PURPOSE later, move BASELINE
to the commit that changed it.

Run: pytest tests/python/test_chat_brain_unchanged.py
"""

import asyncio
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from brain_test_support import (REPO, StepClock, load_brain, make_sdk, put_prompt,  # noqa: E402
                                run, stub_guard, stub_tools, text_event, until)

BASELINE = "cfe1d69eb6de47b28f708af442fad3343c0b9895"   # the shared-memory change (2026-12-15), the last deliberate
                                                         # change to the Claude path; f64e6be1 before it
HOST = "192.168.1.150"
SIBLINGS = ["/x/retro-agent-private", "/x/nsc-assistant"]


@pytest.fixture(scope="module")
def baseline_source():
    git = shutil.which("git")
    if not git:
        pytest.skip("git is not available - the pre-change brain cannot be compared")
    r = subprocess.run([git, "-C", str(REPO), "show", f"{BASELINE}:scripts/retro_chat_brain.py"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"baseline {BASELINE[:10]} is not in this clone - NOT compared")
    return r.stdout


class Script:
    """The SDK's behaviour for one scenario; `state` is reset between the brains."""

    def __init__(self):
        self.fn = None
        self.state = {}

    async def __call__(self, account, prompt, client):
        return await self.fn(account, prompt, client)


def load_pair(tmp_path, monkeypatch, baseline_source, persistent=True):
    script = Script()
    sdk = make_sdk(script)
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", sdk)
    base_file = tmp_path / "base-repo" / "scripts" / "retro_chat_brain.py"
    base_file.parent.mkdir(parents=True)
    base_file.write_text(baseline_source)
    base = load_brain(tmp_path, monkeypatch, sdk=sdk, path=base_file, tag="base",
                      tools=stub_tools(["mcp__retro__retro_command"]), guard=stub_guard(),
                      persistent=persistent)
    new = load_brain(tmp_path, monkeypatch, sdk=sdk, tag="new",
                     tools=stub_tools(["mcp__retro__retro_command"]), guard=stub_guard(),
                     persistent=persistent)
    for m in (base, new):
        monkeypatch.setattr(m, "EXTRA_DIRS", list(SIBLINGS))
        m.time = StepClock()
    # the new brain as main() wires it: a registry, no backends.json
    new.BACKENDS = new.backends.Registry(tmp_path / "no-such-backends.json")
    return sdk, script, base, new


def make_brain(mod, accounts, pool="default", **kw):
    sessions = mod.SessionStore(mod.SESSIONS_FILE)
    if pool == "default":
        pool = mod.SessionPool() if mod.PERSISTENT else None
    if hasattr(mod, "BackendRouter"):
        kw["router"] = mod.BackendRouter(mod.BACKENDS, (sessions, accounts, pool))
    return mod.Brain(accounts, sessions, pool, **kw)


def norm_options(mod, opts):
    d = dict(vars(opts))
    repo = str(mod._REPO)
    d["cwd"] = d["cwd"].replace(repo, "<REPO>")
    d["hooks"] = {k: [(m.matcher, len(m.hooks)) for m in v] for k, v in d["hooks"].items()}
    d["mcp_servers"] = {k: (v["args"], v["kwargs"]) for k, v in d["mcp_servers"].items()}
    d["allowed_tools"] = list(d["allowed_tools"])
    return d


def norm_guard_calls(mod):
    repo = str(mod._REPO)
    return [(kind, tuple(a.replace(repo, "<REPO>") if isinstance(a, str) else type(a).__name__
                         for a in args), sorted(kw)) for kind, args, kw in mod.stub_guard.calls]


def observe(mod, clients, logs):
    out = [(p.name, json.loads(p.read_text())) for p in sorted(mod.OUTBOX.glob("*.json"))]
    st = [json.loads(p.read_text()) for p in sorted(mod.STATUS_OUTBOX.glob("*.json"))]
    sessions = mod.SESSIONS_FILE.read_text() if mod.SESSIONS_FILE.exists() else None
    dirs = {name: sorted(p.name for p in getattr(mod, name).glob("*.json"))
            for name in ("INBOX", "QUEUED", "PROCESSING", "INTERRUPTED")}
    return {"outbox": out, "status": st, "sessions": sessions, "dirs": dirs,
            "clients": [(norm_options(mod, c.options), c.prompts, c.connects, c.disconnected)
                        for c in clients],
            "tools_calls": mod.stub_tools.calls, "guard_calls": norm_guard_calls(mod),
            "log": logs}


def compare(tmp_path, monkeypatch, caplog, baseline_source, scenario, persistent=True):
    """Run `scenario(mod, sdk, script)` on the baseline brain, then on the new one."""
    sdk, script, base, new = load_pair(tmp_path, monkeypatch, baseline_source, persistent)
    seen = {}
    for name, mod in (("base", base), ("new", new)):
        script.state = {}
        before = len(sdk.ClaudeSDKClient.instances)
        q_before = len(sdk.query_calls)
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="retro_chat_brain"):
            run(scenario(mod, sdk, script))
        logs = [r.getMessage() for r in caplog.records if r.name == "retro_chat_brain"]
        obs = observe(mod, sdk.ClaudeSDKClient.instances[before:], logs)
        obs["queries"] = [(t, norm_options(mod, o)) for t, o in sdk.query_calls[q_before:]]
        seen[name] = obs
    for key in seen["base"]:
        assert seen["new"][key] == seen["base"][key], f"a retro PC would see a different {key}"
    return seen["new"]


# --- the scenarios ------------------------------------------------------------

def rich_reply(sdk, sid):
    def delta(d, parent=None):
        return sdk.StreamEvent(parent_tool_use_id=parent,
                               event={"type": "content_block_delta", "delta": d})
    return [
        sdk.SystemMessage(subtype="init", data={"session_id": sid}),
        sdk.StreamEvent(parent_tool_use_id=None,
                        event={"type": "content_block_start", "content_block": {"type": "thinking"}}),
        delta({"type": "thinking_delta",
               "thinking": "The “.124” box — it’s a GeForce… let me check its SYSINFO first"}),
        sdk.AssistantMessage(content=[sdk.ToolUseBlock(name="mcp__retro__retro_command",
                                                       input={"command": "SYSINFO", "host": "192.168.1.124"})]),
        sdk.AssistantMessage(content=[sdk.ToolUseBlock(name="Bash", input={"command": "ls -la\n/tmp"}),
                                      sdk.TextBlock(text="ignored")]),
        sdk.AssistantMessage(content=[sdk.ToolUseBlock(name="mcp__retro__retro_screenshot",
                                                       input={"host": "192.168.1.124"})]),
        delta({"type": "text_delta", "text": "subagent chatter"}, parent="toolu_1"),
        text_event(sdk, "The box “.124” runs Windows XP — ✓ fine…\nDetails: "),
        text_event(sdk, "x" * 170),
        text_event(sdk, " and a tail with no newline ≥ 2 → done"),
        sdk.ResultMessage(session_id=sid, result="(final)", is_error=False),
    ]


def test_streaming_tools_thinking_and_unicode(tmp_path, monkeypatch, caplog, baseline_source):
    async def behave(account, prompt, client):
        return rich_reply(sdk_holder[0], f"sid-{prompt}")

    sdk_holder = []

    async def scenario(mod, sdk, script):
        sdk_holder[:] = [sdk]
        script.fn = behave
        b = make_brain(mod, mod.AccountManager())
        put_prompt(mod, HOST, 1, "first")
        b.dispatch()
        assert await until(lambda: not list(mod.PROCESSING.glob("*.json"))
                           and list(mod.OUTBOX.glob("*.json")))
        assert await until(lambda: not b.busy.get(HOST))
        put_prompt(mod, HOST, 2, "second")
        b.dispatch()
        assert await until(lambda: len({p.name.split("-")[1] for p in mod.OUTBOX.glob("*.json")}) == 2
                           and not b.busy.get(HOST))
        for s in list(b.tasks.values()):
            s.cancel()

    seen = compare(tmp_path, monkeypatch, caplog, baseline_source, scenario)
    text = "".join("".join(p["chunks"]) for _, p in seen["outbox"])
    assert text.isascii() and "subagent chatter" not in text
    assert seen["clients"][0][0]["mcp_servers"] == {"retro": ((HOST,), {})}


def test_the_one_shot_path(tmp_path, monkeypatch, caplog, baseline_source):
    async def scenario(mod, sdk, script):
        async def behave(account, prompt, client):
            return rich_reply(sdk, "sid-q")
        script.fn = behave
        await mod.run_prompt(HOST, 3, "hi", mod.SessionStore(mod.SESSIONS_FILE),
                             mod.AccountManager(), None)

    seen = compare(tmp_path, monkeypatch, caplog, baseline_source, scenario, persistent=False)
    assert seen["queries"] and not seen["clients"]


def _two_accounts(mod, tmp_path):
    accounts = mod.AccountManager()
    accounts.homes = [None, str(tmp_path / "acct2")]
    accounts.labels = {None: "default", str(tmp_path / "acct2"): "two"}
    return accounts


def test_failover_to_a_second_account(tmp_path, monkeypatch, caplog, baseline_source):
    async def scenario(mod, sdk, script):
        async def behave(account, prompt, client):
            if account is None:
                return [sdk.ResultMessage(session_id=None, is_error=True,
                                          result="Invalid API key - Please run /login")]
            return [text_event(sdk, "from account two\n"),
                    sdk.ResultMessage(session_id="sid-two", result="x", is_error=False)]
        script.fn = behave
        accounts = _two_accounts(mod, tmp_path)
        await mod.run_prompt(HOST, 4, "hi", mod.SessionStore(mod.SESSIONS_FILE), accounts,
                             mod.SessionPool())
        assert None in accounts.bad and accounts.pin[HOST] == str(tmp_path / "acct2")

    compare(tmp_path, monkeypatch, caplog, baseline_source, scenario)


@pytest.mark.parametrize("error", ["Not logged in - Please run /login",
                                   "can_use_tool callback requires streaming mode"])
def test_every_account_failing(tmp_path, monkeypatch, caplog, baseline_source, error):
    async def scenario(mod, sdk, script):
        async def behave(account, prompt, client):
            if "streaming" in error:
                raise RuntimeError(error)
            return [sdk.ResultMessage(session_id=None, is_error=True, result=error)]
        script.fn = behave
        await mod.run_prompt(HOST, 5, "hi", mod.SessionStore(mod.SESSIONS_FILE),
                             _two_accounts(mod, tmp_path), mod.SessionPool())

    seen = compare(tmp_path, monkeypatch, caplog, baseline_source, scenario)
    text = "".join("".join(p["chunks"]) for _, p in seen["outbox"])
    assert ("No Claude account" in text) == ("logged in" in error)


def test_a_failure_mid_answer(tmp_path, monkeypatch, caplog, baseline_source):
    async def scenario(mod, sdk, script):
        async def behave(account, prompt, client):
            return [text_event(sdk, "partial answer"), RuntimeError("stream broke")]
        script.fn = behave
        await mod.run_prompt(HOST, 6, "hi", mod.SessionStore(mod.SESSIONS_FILE),
                             mod.AccountManager(), mod.SessionPool())

    seen = compare(tmp_path, monkeypatch, caplog, baseline_source, scenario)
    assert "hit an error mid-answer" in "".join("".join(p["chunks"]) for _, p in seen["outbox"])


def test_a_dead_session_is_recreated(tmp_path, monkeypatch, caplog, baseline_source):
    async def scenario(mod, sdk, script):
        async def behave(account, prompt, client):
            script.state["n"] = script.state.get("n", 0) + 1
            if script.state["n"] == 2:
                raise ConnectionError("claude CLI exited")
            return [text_event(sdk, f"answer {script.state['n']}\n"),
                    sdk.ResultMessage(session_id="sid-d", result="x", is_error=False)]
        script.fn = behave
        pool, sessions, accounts = (mod.SessionPool(), mod.SessionStore(mod.SESSIONS_FILE),
                                    mod.AccountManager())
        await mod.run_prompt(HOST, 7, "one", sessions, accounts, pool)
        await mod.run_prompt(HOST, 8, "two", sessions, accounts, pool)

    compare(tmp_path, monkeypatch, caplog, baseline_source, scenario)


def test_a_queued_prompt_and_the_wall_clock_cap(tmp_path, monkeypatch, caplog, baseline_source):
    async def scenario(mod, sdk, script):
        async def behave(account, prompt, client):
            if prompt == "forever":
                await asyncio.sleep(3600)
            return [text_event(sdk, f"{prompt} works\n"),
                    sdk.ResultMessage(session_id="sid-t", result="x", is_error=False)]
        script.fn = behave
        b = make_brain(mod, mod.AccountManager(), prompt_timeout=0.4)
        put_prompt(mod, HOST, 9, "forever")
        b.dispatch()
        assert await until(lambda: b.busy.get(HOST))
        put_prompt(mod, HOST, 10, "after")
        b.dispatch()
        assert await until(lambda: any("after works" in "".join(json.loads(p.read_text())["chunks"])
                                       for p in mod.OUTBOX.glob("*.json")) and not b.busy.get(HOST))
        for s in list(b.tasks.values()):
            s.cancel()

    seen = compare(tmp_path, monkeypatch, caplog, baseline_source, scenario)
    assert any(name.endswith("-timeout.json") for name, _ in seen["outbox"])


def test_restart_recovery(tmp_path, monkeypatch, caplog, baseline_source):
    async def scenario(mod, sdk, script):
        (mod.PROCESSING / f"{HOST}-11.json").write_text(
            json.dumps({"host": HOST, "seq": 11, "prompt": "REBOOT .143"}))
        (mod.QUEUED / f"{HOST}-12.json").write_text(
            json.dumps({"host": HOST, "seq": 12, "prompt": "what time is it"}))
        assert mod.recover_after_restart() == (1, 1)

    compare(tmp_path, monkeypatch, caplog, baseline_source, scenario)


@pytest.mark.parametrize("account_home", [None, "/home/x/.reusable-agents/claude-pool/profile-2"])
@pytest.mark.parametrize("resume", [None, "sid-resume"])
def test_the_options_for_a_retro_pc(tmp_path, monkeypatch, baseline_source, account_home, resume):
    _, _, base, new = load_pair(tmp_path, monkeypatch, baseline_source)
    assert norm_options(new, new.options_for(HOST, resume, account_home)) == \
        norm_options(base, base.options_for(HOST, resume, account_home))
    assert new.stub_tools.calls == base.stub_tools.calls == [("server", (HOST,), {})]
    assert norm_guard_calls(new) == norm_guard_calls(base)
    assert new.SYSTEM_APPEND == base.SYSTEM_APPEND and new.ALLOWED_TOOLS == base.ALLOWED_TOOLS
    assert new.ascii_clean("“x” — ✓…") == base.ascii_clean("“x” — ✓…")
