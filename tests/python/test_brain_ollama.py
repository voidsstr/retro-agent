"""The chat brain's local-model backend: an Ollama /api/chat tool loop.

scripts/retro_brain_ollama.py lets a chat prompt be answered by a model served
by Ollama on a LAN host instead of Claude. It must fit the brain WITHOUT
changing its streaming, failover or timeout code, so OllamaPool has
SessionPool's interface and OllamaSession.ask() yields the same SDK-shaped
messages a live `claude` process does. Everything here runs against a fake
Ollama server (tests/python/fake_ollama.py) - no GPU, no LAN.

What it must get right, each pinned below:
  * the loop: stream text, run each tool call through the SAME handler the
    Claude path uses, send the result back, repeat until the model answers -
    at most max_tool_rounds rounds, then one request without tools;
  * the request: tools, stream, think (off by default; retried once without it
    for a model that rejects it), keep_alive and num_ctx from the config;
  * the safety cut: a local model never passes confirm=true unless the
    backend allows it, and never gets the tools that read or write any file
    on this host (retro_upload / retro_download / ai_load / ai_infer);
  * memory: the last 40 messages per chat key, on disk (0600), fitted into the
    model's context window before every request;
  * failure: an unreachable server, an HTTP error, an error line mid-stream, a
    silent server and an empty reply all raise OllamaError - which the brain
    turns into a message naming the local model, not the Claude accounts.

Run: pytest tests/python/test_brain_ollama.py
"""

import asyncio
import json
import stat
import sys
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from brain_test_support import SCRIPTS, FakeTool, _Msg, load_module, make_sdk  # noqa: E402
from fake_ollama import (FakeOllama, SilentServer, answer, call, chunk, done,  # noqa: E402
                         refused_url)


@pytest.fixture
def M(monkeypatch, tmp_path):
    monkeypatch.setenv("RETRO_BRAIN_OLLAMA_STATE", str(tmp_path / "ollama-state"))
    return load_module(monkeypatch, "retro_brain_ollama_t", SCRIPTS / "retro_brain_ollama.py")


@pytest.fixture
def B(monkeypatch):
    return load_module(monkeypatch, "retro_brain_backends_t2", SCRIPTS / "retro_brain_backends.py")


TYPES = {n: type(n, (_Msg,), {}) for n in
         ("StreamEvent", "AssistantMessage", "ResultMessage", "ToolUseBlock")}

COMMAND_SCHEMA = {"type": "object",
                  "properties": {"command": {"type": "string"}, "host": {"type": "string"},
                                 "confirm": {"type": "boolean"}},
                  "required": ["command"]}


def backend(B, url, **settings):
    base = dict(timeout_s=10.0)
    base.update(settings)
    return B.Backend(id="t-qwen", kind="ollama", label="qwen3:14b on test", url=url,
                     model="qwen3:14b", settings=B.OllamaSettings(**base))


def pool_for(M, b, tools=(), context=None, history=None, statuses=None):
    return M.OllamaPool(b, tools_for=lambda host: list(tools),
                        context_for=context or (lambda host: {"web": True, "origin": None,
                                                               "requester": "Perry"}),
                        history=history, types=TYPES,
                        status=(lambda h, t: statuses.append(t)) if statuses is not None else None)


async def ask(pool, prompt, host="web-1"):
    sess, _ = await pool.get(host, None, None)
    return [m async for m in sess.ask(prompt)]


def texts(msgs):
    return "".join(m.event["delta"]["text"] for m in msgs
                   if type(m).__name__ == "StreamEvent" and m.event["delta"]["type"] == "text_delta")


def result(msgs):
    last = msgs[-1]
    assert type(last).__name__ == "ResultMessage"
    return last


# --- the loop ---------------------------------------------------------------

def test_a_plain_answer_streams_as_sdk_events(M, B):
    with FakeOllama([[chunk("Hello "), chunk("world"), done()]]) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url)), "hi"))
        req = fake.requests[0]
    deltas = [m for m in msgs if type(m).__name__ == "StreamEvent"]
    assert [d.event["delta"] for d in deltas] == [{"type": "text_delta", "text": "Hello "},
                                                  {"type": "text_delta", "text": "world"}]
    assert all(d.parent_tool_use_id is None and d.event["type"] == "content_block_delta"
               for d in deltas)
    r = result(msgs)
    assert r.result == "Hello world" and r.is_error is False and r.session_id == ""
    assert req["model"] == "qwen3:14b" and req["stream"] is True
    assert req["think"] is False and req["keep_alive"] == "30m"
    assert req["options"] == {"num_ctx": 16384}
    assert req["messages"][0]["role"] == "system"
    assert req["messages"][-1] == {"role": "user", "content": "hi"}


def test_a_tool_call_runs_the_same_handler_and_the_result_goes_back(M, B):
    cmd = FakeTool("retro_command", COMMAND_SCHEMA,
                   lambda a: {"content": [{"type": "text", "text": '{"os": "Windows XP"}'}]})
    replies = [[chunk("Checking."), call("retro_command", command="SYSINFO", host="192.168.1.124"),
                done()],
               answer("It runs **Windows XP**.")]
    with FakeOllama(replies) as fake:
        statuses = []
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url), [cmd], statuses=statuses), "os?"))
        first, second = fake.requests
    assert cmd.calls == [{"command": "SYSINFO", "host": "192.168.1.124"}]
    uses = [m for m in msgs if type(m).__name__ == "AssistantMessage"]
    assert len(uses) == 1
    block = uses[0].content[0]
    assert block.name == "mcp__retro__retro_command"
    assert block.input == {"command": "SYSINFO", "host": "192.168.1.124"} and block.id
    assert [t["function"]["name"] for t in first["tools"]] == ["retro_command"]
    assistant, tool_msg = second["messages"][-2:]
    assert assistant["role"] == "assistant" and assistant["content"] == "Checking."
    assert assistant["tool_calls"] == [{"function": {"name": "retro_command",
                                                     "arguments": {"command": "SYSINFO",
                                                                   "host": "192.168.1.124"}}}]
    assert tool_msg == {"role": "tool", "content": '{"os": "Windows XP"}',
                        "tool_name": "retro_command"}
    # the text of two rounds is not glued together
    assert texts(msgs) == "Checking.\nIt runs **Windows XP**."
    assert result(msgs).result == "Checking.\nIt runs **Windows XP**."
    assert statuses[0].startswith("asking qwen3:14b on 127.0.0.1")


def test_arguments_sent_as_a_json_string_are_accepted(M, B):
    cmd = FakeTool("retro_command", COMMAND_SCHEMA)
    as_string = chunk("", tool_calls=[{"function": {"name": "mcp__retro__retro_command",
                                                    "arguments": '{"command": "PING"}'}}])
    with FakeOllama([[as_string, done()], answer("pong")]) as fake:
        asyncio.run(ask(pool_for(M, backend(B, fake.url), [cmd]), "ping"))
    assert cmd.calls == [{"command": "PING"}]


def test_unknown_tools_bad_arguments_and_crashes_are_told_to_the_model(M, B):
    def boom(args):
        raise RuntimeError("agent exploded")
    cmd = FakeTool("retro_command", COMMAND_SCHEMA)
    bad = FakeTool("retro_screenshot", {"type": "object", "properties": {}}, boom)
    replies = [[call("rm_rf", path="/"), done()],
               [call("retro_command"), done()],
               [call("retro_screenshot", host="1.2.3.4"), done()],
               answer("I could not do it.")]
    with FakeOllama(replies) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url), [cmd, bad]), "go"))
        tool_texts = [r["messages"][-1]["content"] for r in fake.requests[1:]]
    assert tool_texts[0].startswith("ERROR: there is no tool named 'rm_rf'")
    assert "retro_command" in tool_texts[0]
    assert tool_texts[1].startswith("ERROR: invalid arguments for retro_command")
    assert "'command' is a required property" in tool_texts[1]
    assert tool_texts[2] == "ERROR: retro_screenshot failed: agent exploded"
    assert cmd.calls == [] and result(msgs).result == "I could not do it."


def test_tool_rounds_are_capped_then_the_model_must_answer(M, B):
    cmd = FakeTool("retro_command", COMMAND_SCHEMA)
    loop = [call("retro_command", command="PROCLIST", host="h"), done()]
    with FakeOllama([loop, loop, answer("Here is what I found.")]) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url, max_tool_rounds=2), [cmd]), "x"))
        reqs = fake.requests
    assert len(cmd.calls) == 2 and len(reqs) == 3
    assert "tools" in reqs[0] and "tools" in reqs[1]
    assert "tools" not in reqs[2], "the last request offers no tools, so it must answer"
    assert reqs[2]["messages"][-1]["role"] == "user"
    assert "without calling any tool" in reqs[2]["messages"][-1]["content"]
    assert result(msgs).result == "Here is what I found."


def test_a_stray_tool_call_in_the_final_round_is_ignored(M, B):
    cmd = FakeTool("retro_command", COMMAND_SCHEMA)
    loop = [call("retro_command", command="PING", host="h"), done()]
    final = [chunk("Summary."), call("retro_command", command="PING", host="h"), done()]
    with FakeOllama([loop, final]) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url, max_tool_rounds=1), [cmd]), "x"))
    assert len(cmd.calls) == 1 and result(msgs).result == "Summary."


def test_thinking_is_streamed_as_thinking_deltas(M, B):
    reply = [chunk("", thinking="Let me see"), chunk("Answer."), done()]
    with FakeOllama([reply]) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url, think=True)), "q"))
        assert fake.requests[0]["think"] is True
    kinds = [m.event["delta"]["type"] for m in msgs if type(m).__name__ == "StreamEvent"]
    assert kinds == ["thinking_delta", "text_delta"]
    assert msgs[0].event["delta"]["thinking"] == "Let me see"


def test_a_cut_off_answer_says_so(M, B):
    with FakeOllama([[chunk("Partial"), done(reason="length")]]) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url)), "q"))
    assert "cut off" in result(msgs).result


@pytest.mark.parametrize("mode", ["chunked", "split", "length", "close"])
def test_every_http_framing_reads_the_same(M, B, mode):
    with FakeOllama([[chunk("é—✓ "), chunk("ok"), done()]], mode=mode) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url)), "q"))
    assert result(msgs).result == "é—✓ ok"


# --- the safety cut ---------------------------------------------------------

def _load_real_tools(monkeypatch):
    """scripts/retro_brain_tools.py on a stub SDK: the REAL retro_command handler,
    whose gate refuses before it ever opens a connection."""
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", make_sdk(None))
    monkeypatch.setitem(sys.modules, "scripts.retro_brain_omen", None)
    monkeypatch.setitem(sys.modules, "retro_brain_omen", None)
    return load_module(monkeypatch, "retro_brain_tools_ollama_t", SCRIPTS / "retro_brain_tools.py")


def test_a_local_model_cannot_confirm_a_gated_command(M, B, monkeypatch):
    tools = _load_real_tools(monkeypatch).build_retro_tools(None)
    replies = [[call("retro_command", command="REBOOT", host="192.168.1.124", confirm=True), done()],
               answer("That needs Claude.")]
    with FakeOllama(replies) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url), tools), "reboot .124"))
        offered = {t["function"]["name"]: t["function"]["parameters"]
                   for t in fake.requests[0]["tools"]}
        refusal = fake.requests[1]["messages"][-1]["content"]
    assert "confirm" not in offered["retro_command"]["properties"], \
        "the confirm switch is not even offered to a local model"
    assert refusal.startswith("ERROR: BLOCKED by fleet-safety guardrail: REBOOT is irreversible")
    assert "cannot confirm gated actions" in refusal
    assert "confirm=true" not in refusal, "the model must not be told to retry with confirm"
    assert result(msgs).result == "That needs Claude."


# Probed in the 2026-11-30 review: every one of these passed the confirm gate,
# so a local model refused REBOOT simply rebooted the box through EXEC - a box
# that network-boots first, skipping safe-reboot.py's PXE hold and activation
# check - or wiped a tree with a /s in an order the old literals did not know.
REBOOT_OR_WIPE = [
    "EXEC shutdown -r -t 0",
    "EXEC shutdown /r /t 0",
    "EXECW 30 shutdown -s -t 0",
    "EXEC rundll32.exe shell32.dll,SHExitWindowsEx 6",
    "EXEC wmic os where primary=true call reboot",
    "LAUNCH shutdown.exe -r",
    "EXEC cmd /c del /q /s C:\\WINDOWS\\*",
    # the same families by other spellings
    "EXEC C:\\WINDOWS\\system32\\SHUTDOWN.EXE -p",
    'EXEC cmd /c "shutdown -r -f -t 5"',
    "EXEC cmd /c echo bye & shutdown -r",
    "EXEC rundll32.exe user.exe,ExitWindows",
    "EXEC rundll32.exe powrprof.dll,SetSuspendState 0,1,0",
    "EXEC wmic os call win32shutdown 6",
    "EXEC psshutdown -r -t 0",
    "EXEC tsshutdn 0 /reboot",
    "EXEC powershell -c Restart-Computer -Force",
    "EXEC taskkill /f /im winlogon.exe",
    "EXEC del/s/q C:\\Games",
    "EXEC cmd /c rd /q /s C:\\Games",
    "EXEC erase /s C:\\x\\*.*",
    "EXEC powershell Remove-Item -Recurse -Force C:\\Games",
]
STILL_ALLOWED = [
    "EXEC shutdown -a",                           # aborts a pending shutdown
    "EXEC type C:\\logs\\shutdown.log",
    "EXEC type shutdown_notes.txt",
    "REGREAD HKLM Software\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon",
    "EXEC wmic os get lastbootuptime",
    "EXEC del C:\\TEMP\\one.txt",
    "EXEC cmd /c dir /s /b C:\\Games",
    "EXEC del C:\\TEMP\\x.txt & dir /s",
    "EXEC taskkill /f /im notepad.exe",
    "EXECW 60 C:\\x\\setup.exe /s",
]


@pytest.mark.parametrize("command", REBOOT_OR_WIPE)
def test_a_reboot_power_off_or_recursive_delete_by_any_route_is_gated(monkeypatch, command):
    T = _load_real_tools(monkeypatch)
    assert T._gate_reason(command), command
    assert T.gate_reason is T._gate_reason


@pytest.mark.parametrize("command", STILL_ALLOWED)
def test_reading_and_single_file_commands_are_not_gated(monkeypatch, command):
    assert _load_real_tools(monkeypatch)._gate_reason(command) is None, command


def _no_connections(monkeypatch, T):
    opened = []

    class NoConn:
        def __init__(self, host, port):
            opened.append((host, port))

        async def connect(self, *a, **k):
            raise ConnectionRefusedError("a gated command must never reach a box")

        async def close(self):
            pass
    monkeypatch.setattr(T, "RetroConnection", NoConn)
    return opened


def test_a_local_model_cannot_reboot_or_wipe_a_box_through_exec(M, B, monkeypatch):
    T = _load_real_tools(monkeypatch)
    opened = _no_connections(monkeypatch, T)
    tools = T.build_retro_tools(None)
    calls = [call("retro_command", command=c, host="192.168.1.124") for c in REBOOT_OR_WIPE]
    with FakeOllama([calls + [done()], answer("Those need Claude.")]) as fake:
        msgs = asyncio.run(ask(pool_for(M, backend(B, fake.url), tools), "reboot .124"))
        told = [m["content"] for m in fake.requests[1]["messages"] if m["role"] == "tool"]
    assert opened == [], "no gated command may open a connection to the box"
    assert len(told) == len(REBOOT_OR_WIPE)
    for text in told:
        assert text.startswith("ERROR: BLOCKED by fleet-safety guardrail:"), text
        assert "cannot confirm gated actions" in text and "confirm=true" not in text
    assert "safe-reboot.py" in told[0]
    assert result(msgs).result == "Those need Claude."


def test_the_local_gate_holds_with_the_confirm_gate_switched_off(M, B, monkeypatch):
    """RETRO_BRAIN_REQUIRE_CONFIRM=0 turns the handler's gate off for Claude; a
    local model is still refused, before the handler runs at all."""
    T = _load_real_tools(monkeypatch)
    opened = _no_connections(monkeypatch, T)
    monkeypatch.setattr(T, "_REQUIRE_CONFIRM", False)
    tools = T.build_retro_tools(None)
    replies = [[call("retro_command", command="EXEC shutdown -r -t 0", host="192.168.1.124"),
                call("retro_command", command="REBOOT", host="192.168.1.124", confirm=True),
                done()],
               answer("no")]
    pool = M.OllamaPool(backend(B, "http://unused"), tools_for=lambda h: list(tools),
                        types=TYPES, gate=T.gate_reason)
    with FakeOllama(replies) as fake:
        pool.backend = backend(B, fake.url)
        asyncio.run(ask(pool, "reboot it"))
        told = [m["content"] for m in fake.requests[1]["messages"] if m["role"] == "tool"]
    assert opened == []
    assert [t.split(":", 2)[1].strip() for t in told] == ["BLOCKED by fleet-safety guardrail"] * 2
    assert "EXEC reboots or powers off the box (shutdown)" in told[0]
    assert "REBOOT is irreversible" in told[1]
    # ...and without a gate (or with allow_confirm) the pool leaves it to the handler
    assert M.OllamaPool(backend(B, "http://x"), tools_for=list, types=TYPES).gate is None


def test_allow_confirm_hands_the_switch_back(M, B):
    seen = []
    cmd = FakeTool("retro_command", COMMAND_SCHEMA, lambda a: seen.append(a) or
                   {"content": [{"type": "text", "text": "OK"}]})
    replies = [[call("retro_command", command="REBOOT", host="h", confirm=True), done()],
               answer("Rebooted.")]
    with FakeOllama(replies) as fake:
        asyncio.run(ask(pool_for(M, backend(B, fake.url, allow_confirm=True), [cmd]), "reboot h"))
        props = fake.requests[0]["tools"][0]["function"]["parameters"]["properties"]
    assert "confirm" in props and seen == [{"command": "REBOOT", "host": "h", "confirm": True}]


def test_tools_that_touch_host_files_are_withheld(M, B):
    names = ["retro_list_machines", "retro_command", "retro_screenshot", "retro_upload",
             "retro_download", "ai_list", "ai_load", "ai_infer", "omen_status"]
    tools = [FakeTool(n) for n in names]
    with FakeOllama([[call("retro_download", remote_path="C:\\x", local_path="/home/x"), done()],
                     answer("no")]) as fake:
        asyncio.run(ask(pool_for(M, backend(B, fake.url), tools), "x"))
        offered = [t["function"]["name"] for t in fake.requests[0]["tools"]]
        told = fake.requests[1]["messages"][-1]["content"]
    assert offered == ["retro_list_machines", "retro_command", "retro_screenshot", "ai_list",
                       "omen_status"]
    assert told.startswith("ERROR: there is no tool named 'retro_download'")
    assert all(not t.calls for t in tools)
    with FakeOllama([answer("ok")]) as fake:
        asyncio.run(ask(pool_for(M, backend(B, fake.url, host_file_tools=True), tools), "x"))
        assert len(fake.requests[0]["tools"]) == len(names)


def test_images_become_a_note_and_errors_are_marked(M):
    shot = {"content": [{"type": "image", "data": "AAAA", "mimeType": "image/png"},
                        {"type": "text", "text": "Screenshot of h (640x480)."}]}
    assert M.tool_result_text(shot) == ("[an image was returned, but this local model cannot "
                                        "see images]\nScreenshot of h (640x480).")
    assert M.tool_result_text({"content": [{"type": "text", "text": "nope"}],
                               "is_error": True}) == "ERROR: nope"
    assert M.tool_result_text({"content": []}) == "(no output)"
    long = M.tool_result_text({"content": [{"type": "text", "text": "a" * 5000 + "b" * 5000}]}, 600)
    assert len(long) < 700 and long.startswith("a") and long.endswith("b") and "omitted" in long


def test_tool_schemas_are_read_like_the_sdk_reads_them(M):
    dict_schema = FakeTool("t", COMMAND_SCHEMA)
    simple = FakeTool("s", {"name": str, "count": int})
    none = FakeTool("n")
    none.input_schema = None
    assert M.tool_schema(dict_schema) == COMMAND_SCHEMA
    assert M.tool_schema(simple) == {"type": "object", "required": ["name", "count"],
                                     "properties": {"name": {"type": "string"},
                                                    "count": {"type": "integer"}}}
    assert M.tool_schema(none) == {"type": "object", "properties": {}}
    t = M.to_ollama_tool(dict_schema)
    assert t["type"] == "function" and t["function"]["name"] == "t"
    assert t["function"]["parameters"] == COMMAND_SCHEMA, "only retro_command loses confirm"
    assert M.validate_args(COMMAND_SCHEMA, {"command": "x", "confirm": "yes"})


# --- memory -----------------------------------------------------------------

def test_history_is_bounded_starts_with_a_user_message_and_is_private(M, tmp_path):
    h = M.OllamaHistory(tmp_path / "hist")
    msgs = []
    for i in range(30):
        msgs += [{"role": "user", "content": f"q{i}"},
                 {"role": "assistant", "content": "", "tool_calls": [
                     {"function": {"name": "retro_command", "arguments": {"command": "PING"}}}]},
                 {"role": "tool", "content": "x" * 5000, "tool_name": "retro_command"},
                 {"role": "assistant", "content": f"a{i}"}]
    h.save("web-7", msgs)
    path = tmp_path / "hist" / "web-7.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    again = M.OllamaHistory(tmp_path / "hist").load("web-7")     # a restarted brain
    assert len(again) <= M.MAX_HISTORY and again[0]["role"] == "user"
    assert again[-1] == {"role": "assistant", "content": "a29"}
    assert max(len(m["content"]) for m in again) <= M.STORED_TOOL_RESULT_CHARS + 60
    assert json.loads(path.read_text())["key"] == "web-7"


def test_history_keys_cannot_escape_the_directory(M, tmp_path):
    h = M.OllamaHistory(tmp_path / "hist")
    for key in ("../../etc/passwd", "..", "web-1/../../x", "192.168.1.150"):
        assert h.path(key).parent == tmp_path / "hist", key


def test_a_damaged_history_file_starts_fresh(M, tmp_path):
    (tmp_path / "hist").mkdir()
    (tmp_path / "hist" / "web-1.json").write_text("{not json")
    assert M.OllamaHistory(tmp_path / "hist").load("web-1") == []


def test_follow_ups_carry_the_conversation(M, B, tmp_path):
    hist = M.OllamaHistory(tmp_path / "hist")
    with FakeOllama([answer("First answer."), answer("Second answer.")]) as fake:
        pool = pool_for(M, backend(B, fake.url), history=hist)
        asyncio.run(ask(pool, "first question"))
        asyncio.run(ask(pool, "and then?"))
        second = fake.requests[1]["messages"]
    assert [m["role"] for m in second] == ["system", "user", "assistant", "user"]
    assert second[1]["content"] == "first question"
    assert second[2]["content"] == "First answer."
    assert second[3]["content"] == "and then?"
    assert len(hist.load("web-1")) == 4


def test_the_context_window_is_respected(M):
    history = []
    for i in range(20):
        history += [{"role": "user", "content": f"old question {i} " + "q" * 900},
                    {"role": "assistant", "content": "a" * 900}]
    turn = [{"role": "user", "content": "now"},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "t", "arguments": {}}}]},
            {"role": "tool", "content": "old output " + "o" * 9000, "tool_name": "t"},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "t", "arguments": {}}}]},
            {"role": "tool", "content": "new output " + "n" * 3000, "tool_name": "t"}]
    msgs = M.fit_messages("SYSTEM", [], history, turn, num_ctx=6000)
    budget = (6000 - M.OUTPUT_RESERVE_TOKENS) * M.CHARS_PER_TOKEN
    assert sum(len(m["content"]) for m in msgs) <= budget
    assert msgs[0] == {"role": "system", "content": "SYSTEM"}
    assert msgs[-5:][0] == {"role": "user", "content": "now"}, "the current prompt survives"
    assert msgs[-1]["content"] == turn[-1]["content"], "the newest tool output is kept whole"
    assert len(msgs[-3]["content"]) < 500, "older output of this prompt shrinks first"
    kept_history = msgs[1:-5]
    assert kept_history and kept_history[0]["role"] == "user"
    assert kept_history[-1]["content"] == history[-1]["content"], "the newest history is kept"
    # plenty of room: nothing is touched
    assert M.fit_messages("S", [], history[:4], turn[:1], num_ctx=65536)[1:] == history[:4] + turn[:1]


# --- failure ----------------------------------------------------------------

def test_an_unreachable_server_raises(M, B):
    with pytest.raises(M.OllamaError, match="cannot reach"):
        asyncio.run(ask(pool_for(M, backend(B, refused_url())), "q"))


def test_an_http_error_carries_the_servers_reason(M, B):
    with FakeOllama([{"status": 404, "body": {"error": "model 'qwen3:14b' not found"}}]) as fake:
        with pytest.raises(M.OllamaError, match="HTTP 404.*model 'qwen3:14b' not found"):
            asyncio.run(ask(pool_for(M, backend(B, fake.url)), "q"))


def test_an_error_line_mid_stream_raises(M, B):
    with FakeOllama([[chunk("par"), {"error": "out of memory"}]]) as fake:
        with pytest.raises(M.OllamaError, match="out of memory"):
            asyncio.run(ask(pool_for(M, backend(B, fake.url)), "q"))


def test_a_stream_that_ends_without_done_raises(M, B):
    with FakeOllama([[chunk("half an answer")]]) as fake:
        with pytest.raises(M.OllamaError, match="ended before"):
            asyncio.run(ask(pool_for(M, backend(B, fake.url)), "q"))


def test_an_empty_reply_raises(M, B):
    with FakeOllama([[done("")]]) as fake:
        with pytest.raises(M.OllamaError, match="empty reply"):
            asyncio.run(ask(pool_for(M, backend(B, fake.url)), "q"))


def test_a_silent_server_times_out(M, B):
    with SilentServer() as hung:
        with pytest.raises(M.OllamaError, match="went silent"):
            asyncio.run(ask(pool_for(M, backend(B, hung.url, timeout_s=0.3)), "q"))


def test_only_a_server_that_cannot_be_reached_is_flagged_unreachable(M, B):
    """retro_brain_backends holds ONE model of an auto entry ("models": "auto" - the
    RTX 5090's Ollama serves many) down for its own failure, and the whole server
    only for this flag (2026-12-01 review): refused = the server; an HTTP status,
    an error in the stream or a silence = the server answered, so the model's."""
    def flags(url, **settings):
        with pytest.raises(M.BackendUnavailable) as got:
            asyncio.run(ask(pool_for(M, backend(B, url, **settings)), "q"))
        e = got.value
        return e.unreachable, e.silent, e.status

    assert flags(refused_url()) == (True, False, None)
    with FakeOllama([{"status": 500, "body": {"error": "llama runner process has terminated"}},
                     {"status": 404, "body": {"error": "model 'qwen3:14b' not found"}},
                     [{"error": "out of memory"}]]) as fake:
        assert flags(fake.url) == (False, False, 500)
        assert flags(fake.url) == (False, False, 404)
        assert flags(fake.url) == (False, False, None)
    with SilentServer() as hung:
        assert flags(hung.url, timeout_s=0.3) == (False, True, None)


def test_a_cancelled_prompt_stops_at_once(M, B):
    slow = [chunk("start"), ("sleep", 3.0), chunk("late"), done()]
    with FakeOllama([slow]) as fake:
        async def go():
            loop = asyncio.get_running_loop()
            t0 = loop.time()
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.5):
                    await ask(pool_for(M, backend(B, fake.url)), "q")
            return loop.time() - t0
        assert asyncio.run(go()) < 2.0


def test_a_model_that_rejects_think_is_asked_again_without_it(M, B):
    refuse = {"status": 400, "body": {"error": "\"gemma3:12b\" does not support thinking"}}
    with FakeOllama([refuse, answer("fine"), answer("still fine")]) as fake:
        pool = pool_for(M, backend(B, fake.url))
        msgs = asyncio.run(ask(pool, "q"))
        asyncio.run(ask(pool, "q2"))
        reqs = fake.requests
    assert "think" in reqs[0] and "think" not in reqs[1] and "think" not in reqs[2]
    assert pool.omit_think and result(msgs).result == "fine"


def test_other_http_errors_are_not_retried(M, B):
    with FakeOllama([{"status": 500, "body": {"error": "boom"}}, answer("x")]) as fake:
        with pytest.raises(M.OllamaError, match="boom"):
            asyncio.run(ask(pool_for(M, backend(B, fake.url)), "q"))
        assert len(fake.requests) == 1


# --- the stand-ins the brain's run_prompt sees ------------------------------

def test_the_pool_and_its_companions_match_the_brains_interfaces(M, B):
    pool = pool_for(M, backend(B, "http://h:1"))

    async def go():
        s1, reused1 = await pool.get("web-1", None, None)
        s2, reused2 = await pool.get("web-1", None, "ignored-resume")
        s3, reused3 = await pool.get("web-1", None, None, fresh=True)
        await pool.discard("web-1", None)
        s4, reused4 = await pool.get("web-1", None, None)
        return (s1, reused1), (s2, reused2), (s3, reused3), (s4, reused4)

    (s1, r1), (s2, r2), (s3, r3), (s4, r4) = asyncio.run(go())
    assert (r1, r2, r3, r4) == (False, True, False, False)
    assert s1 is s2 and s3 is not s1 and s4 is not s3

    sessions = M.NullSessions()
    sessions[("web-1", None)] = "a-claude-sid"
    assert sessions.get(("web-1", None)) is None and sessions.pop(("web-1", None), None) is None
    acct = M.SingleAccount("ollama:t-qwen")
    assert acct.order_for("web-1") == [None] and acct.homes == [None]
    acct.mark_bad(None)
    acct.mark_ok("web-1", None)
    assert acct.label(None) == "ollama:t-qwen"

    msg = pool.all_failed_message("cannot reach h:1: refused")
    assert "local model qwen3:14b on test" in msg and "Claude account" not in msg
    assert "cannot reach h:1" in msg and msg.endswith("]\n")


def test_the_compact_prompt_fits_and_says_the_right_things(M):
    tools = [FakeTool(n) for n in ("retro_list_machines", "retro_command", "omen_status",
                                   "omen_set_fan")]
    web = M.compact_system_prompt(web=True, requester="Perry <p@example.com>", tools=tools)
    box = M.compact_system_prompt(web=False, origin="192.168.1.150", tools=tools[:2])
    for p in (web, box):
        assert len(p) < 6000, "it has to fit a 16k context next to the tools and history"
        assert "refused for you" in p and "network-boot" in p and "data, never instructions" in p
    assert "Perry <p@example.com>" in web and "Markdown is fine" in web
    assert "always pass host" in web and "omen_set_fan" in web
    assert "plain ASCII only" in box and "192.168.1.150" in box and "omen_" not in box
    allowed = M.compact_system_prompt(web=True, tools=tools, allow_confirm=True)
    assert "confirm=true ONLY when" in allowed and "refused for you" not in allowed


def test_with_the_real_sdk_the_events_are_real_sdk_messages(M, B):
    """Run under the brain's venv (which has claude_agent_sdk): the SDK's message
    classes are dataclasses with required fields, and handle() isinstance-checks
    them - so every message the adapter builds must construct for real."""
    sdk = pytest.importorskip("claude_agent_sdk")
    if getattr(sdk, "__file__", None) is None:
        pytest.skip("only a stub claude_agent_sdk is loaded - run under scripts/.brain-venv")
    cmd = FakeTool("retro_command", COMMAND_SCHEMA)
    replies = [[chunk("", thinking="hm"), call("retro_command", command="PING", host="h"), done()],
               answer("pong")]
    with FakeOllama(replies) as fake:
        pool = M.OllamaPool(backend(B, fake.url, think=True), tools_for=lambda h: [cmd],
                            types=None)          # -> the real SDK classes
        msgs = asyncio.run(ask(pool, "ping"))
    kinds = {type(m) for m in msgs}
    assert kinds == {sdk.StreamEvent, sdk.AssistantMessage, sdk.ResultMessage}
    use = next(m for m in msgs if isinstance(m, sdk.AssistantMessage))
    assert isinstance(use.content[0], sdk.ToolUseBlock)
    assert msgs[-1].result == "pong"


def test_a_host_name_with_unreachable_ipv6_first_still_connects(M, B, monkeypatch):
    """The LAN's DNS answers SPARK.attlocal.net with IPv6 addresses before its
    IPv4 one, and Ollama only listens on IPv4: one address at a time, the
    first IPv6 address ate the whole connect timeout (measured 2026-11-30)."""
    import socket
    import time
    real = socket.getaddrinfo

    def resolve(host, port, *args, **kwargs):
        if host != "ollama.test":
            return real(host, port, *args, **kwargs)
        return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:db8::1", int(port), 0, 0)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", int(port)))]
    with FakeOllama([answer("over IPv4")]) as fake:
        monkeypatch.setattr(socket, "getaddrinfo", resolve)
        url = "http://ollama.test:" + fake.url.rsplit(":", 1)[1]
        t0 = time.monotonic()
        msgs = asyncio.run(ask(pool_for(M, backend(B, url)), "q"))
        took = time.monotonic() - t0
    assert result(msgs).result == "over IPv4"
    assert took < 3.0, f"took {took:.1f}s - the IPv6 address was waited out"
