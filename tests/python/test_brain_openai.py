"""The chat brain's openai backend: an OpenAI-compatible /v1/chat/completions loop.

Kind "openai" (scripts/retro_brain_ollama.py, OpenAISession) lets a chat prompt
be answered by any server speaking the OpenAI chat-completions API - llama.cpp's
llama-server, vLLM, SGLang, LM Studio; DeepSeek V4.1 Flash on SPARK is the one
it was built for (2026-12-01). It shares the Ollama kind's loop, safety cut and
memory, and differs only on the wire. Everything here runs against a fake
server shaped by a real SPARK stream (tests/python/fake_openai.py).

What it must get right, each pinned below:
  * the wire: POST /v1/chat/completions, stream=true, max_tokens, the bearer key
    from a 0600 key file read for every request; Server-Sent Events with
    [DONE], keep-alive comments, CRLF, events split across reads, an error
    event; tool calls assembled from fragments by index (arguments cut
    mid-JSON); reasoning_content counted, never part of the answer;
  * the loop: several tool rounds with ids that keep one stable prefix for the
    server's prompt cache, max_tool_rounds, finish_reason length;
  * the safety cut, exactly as for Ollama: fleet tools only, no confirm=true,
    malformed arguments told to the model, never run;
  * failure: 401 is "the model server refused the key" (never the key's text,
    which no log, error, history or exception may hold); 429/503 is retried once
    after a short wait; and a server that cannot be used BEFORE any answer text
    or tool raises BackendUnavailable - the brain's fallback cue - while one that
    fails after either does not;
  * a cancelled prompt closes the stream at once.

Run: pytest tests/python/test_brain_openai.py
"""

import asyncio
import json
import logging
import os
import stat
import sys
import time
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from brain_test_support import SCRIPTS, FakeTool, _Msg, load_module, make_sdk  # noqa: E402
from fake_ollama import SilentServer, refused_url  # noqa: E402
from fake_openai import (MODEL, FakeOpenAI, answer, content, finish,  # noqa: E402
                         fragments, reasoning, role, tool_reply)

KEY = "sk-spark-TESTKEY-4f9a0c1e7b2d"          # what the fake server accepts


@pytest.fixture
def M(monkeypatch, tmp_path):
    monkeypatch.setenv("RETRO_BRAIN_OLLAMA_STATE", str(tmp_path / "local-state"))
    mod = load_module(monkeypatch, "retro_brain_ollama_oa", SCRIPTS / "retro_brain_ollama.py")
    monkeypatch.setattr(mod, "BUSY_RETRY_S", 0.05)
    return mod


@pytest.fixture
def B(monkeypatch):
    return load_module(monkeypatch, "retro_brain_backends_oa", SCRIPTS / "retro_brain_backends.py")


def keyfile(tmp_path, key=KEY, mode=0o600, name="spark.key"):
    p = tmp_path / name
    p.write_text(key + "\n")
    os.chmod(p, mode)
    return p


@pytest.fixture
def kf(tmp_path):
    return keyfile(tmp_path)


TYPES = {n: type(n, (_Msg,), {}) for n in
         ("StreamEvent", "AssistantMessage", "ResultMessage", "ToolUseBlock")}

COMMAND_SCHEMA = {"type": "object",
                  "properties": {"command": {"type": "string"}, "host": {"type": "string"},
                                 "confirm": {"type": "boolean"}},
                  "required": ["command"]}


def backend(B, url, key_file, **settings):
    base = dict(timeout_s=10.0)
    base.update(settings)
    return B.Backend(id="t-deepseek", kind="openai", label="DeepSeek on test", url=url,
                     model=MODEL, settings=B.OpenAISettings(**base),
                     key_file=str(key_file) if key_file else "")


def pool_for(M, b, tools=(), history=None, statuses=None, log=None):
    return M.OllamaPool(b, tools_for=lambda host: list(tools),
                        context_for=lambda host: {"web": True, "origin": None,
                                                  "requester": "Perry"},
                        history=history, types=TYPES, log=log,
                        status=(lambda h, t: statuses.append(t)) if statuses is not None else None)


async def ask(pool, prompt, host="web-1"):
    sess, _ = await pool.get(host, None, None)
    return [m async for m in sess.ask(prompt)]


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, 30))


def texts(msgs):
    return "".join(m.event["delta"]["text"] for m in msgs
                   if type(m).__name__ == "StreamEvent" and m.event["delta"]["type"] == "text_delta")


def result(msgs):
    last = msgs[-1]
    assert type(last).__name__ == "ResultMessage"
    return last


def cmd_tool(text='{"os": "Windows XP"}'):
    return FakeTool("retro_command", COMMAND_SCHEMA,
                    lambda a: {"content": [{"type": "text", "text": text}]})


# --- the wire -----------------------------------------------------------------

def test_a_plain_answer_streams_with_the_key_and_the_settings(M, B, kf):
    with FakeOpenAI([answer("Hello world")], key=KEY) as fake:
        statuses = []
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf), statuses=statuses), "hi"))
        req, hdr = fake.requests[0], fake.headers[0]
    assert hdr["authorization"] == f"Bearer {KEY}"
    assert hdr["accept"] == "text/event-stream" and hdr["content-type"] == "application/json"
    deltas = [m.event["delta"] for m in msgs if type(m).__name__ == "StreamEvent"]
    assert deltas == [{"type": "text_delta", "text": "Hello"},
                      {"type": "text_delta", "text": " world"}]
    r = result(msgs)
    assert r.result == "Hello world" and r.is_error is False and r.session_id == ""
    assert req["model"] == MODEL and req["stream"] is True and req["max_tokens"] == 4096
    assert "tools" not in req, "no tools offered, none sent"
    assert "think" not in req and "keep_alive" not in req and "options" not in req, \
        "nothing of Ollama's dialect reaches an OpenAI server"
    assert req["messages"][0]["role"] == "system" and "retro fleet brain" in req["messages"][0]["content"]
    assert req["messages"][-1] == {"role": "user", "content": "hi"}
    assert statuses[0] == f"asking {MODEL} on 127.0.0.1..."
    assert f"{MODEL} is thinking..." in statuses


def test_max_tokens_zero_leaves_the_servers_default(M, B, kf):
    with FakeOpenAI([answer("ok")], key=KEY) as fake:
        run(ask(pool_for(M, backend(B, fake.url, kf, max_tokens=0)), "hi"))
        assert "max_tokens" not in fake.requests[0]


def test_reasoning_is_counted_and_never_part_of_the_answer(M, B, kf, tmp_path):
    hist = M.OllamaHistory(tmp_path / "hist")
    reply = [role(), reasoning("SECRET-REASONING about the "), reasoning("box"),
             content("The box is up."), finish("stop"), "[DONE]"]
    with FakeOpenAI([reply], key=KEY) as fake:
        pool = pool_for(M, backend(B, fake.url, kf), history=hist)
        msgs = run(ask(pool, "is it up?"))
    assert texts(msgs) == "The box is up." and result(msgs).result == "The box is up."
    assert all(m.event["delta"]["type"] == "text_delta" for m in msgs
               if type(m).__name__ == "StreamEvent"), "no thinking deltas: the reasoning stays out"
    assert "SECRET-REASONING" not in json.dumps(hist.load("web-1"))
    assert pool._sessions["web-1"].reasoning_chars == len("SECRET-REASONING about the box")


@pytest.mark.parametrize("mode", ["chunked", "split", "crlf", "close"])
def test_every_framing_reads_the_same(M, B, kf, mode):
    with FakeOpenAI([answer("é—✓ ok")], key=KEY, mode=mode) as fake:
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))
    assert result(msgs).result == "é—✓ ok"


def test_sse_comments_crlf_split_events_and_done(M, B, kf):
    ev = lambda o: ("data: " + json.dumps(o)).encode()     # noqa: E731
    reply = [("raw", b": keep-alive\r\n\r\n"),
             ("raw", ev(role()) + b"\r\n\r\n"),
             ("raw", ev(content("Hel"))[:20]),               # one event cut across writes
             ("raw", ev(content("Hel"))[20:] + b"\r"),        # ...and inside its CRLF
             ("raw", b"\n\r\n"),
             ("raw", b"event: message\ndata: " + json.dumps(content("lo")).encode() + b"\n\n"),
             ("raw", b"id: 7\nretry: 1000\n\n"),
             ("raw", ev(finish("stop")) + b"\n\n"),
             ("raw", b"data: [DONE]\n\n"),
             ("raw", ev(content(" - never read")) + b"\n\n")]
    with FakeOpenAI([reply], key=KEY) as fake:
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))
    assert result(msgs).result == "Hello", "[DONE] ends the reply"


def test_the_sse_reader_alone():
    M = load_module_plain()
    p = M.SSEParser()
    got = p.feed(b": ping\n\ndata: {\"a\": 1}\r\n") + p.feed(b"\r\ndata: x\ndata: y\n\n")
    got += p.feed(b"error: {\"error\": {\"message\": \"boom\"}}\n\n") + p.feed(b"data: tail")
    got += p.close()
    assert got == [("message", '{"a": 1}'), ("message", "x\ny"),
                   ("error", '{"error": {"message": "boom"}}'), ("message", "tail")]


def load_module_plain():
    import importlib.util
    spec = importlib.util.spec_from_file_location("retro_brain_ollama_sse",
                                                  SCRIPTS / "retro_brain_ollama.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_non_streamed_json_reply_is_read_too(M, B, kf):
    whole = {"object": "chat.completion", "model": MODEL,
             "choices": [{"index": 0, "finish_reason": "stop",
                          "message": {"role": "assistant", "content": "One piece.",
                                      "reasoning_content": "hmm"}}]}
    with FakeOpenAI([{"json": whole}], key=KEY) as fake:
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))
    assert result(msgs).result == "One piece."


# --- tool calls ---------------------------------------------------------------

def test_tool_call_fragments_assemble_across_chunks_and_split_json(M, B, kf):
    cmd = cmd_tool()
    args = '{"command":"SYSINFO","host":"192.168.1.124"}'
    call = fragments("retro_command", args, call_id="bqoZkkdm2bA7WVQjnKA6ze2Bmjysrp8A",
                     cuts=[1, 4, 9, 13, 21, 30, 37])        # '{"', 'com', ... mid-token
    with FakeOpenAI([tool_reply(call), answer("It runs **Windows XP**.")], key=KEY,
                    mode="split") as fake:
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf), [cmd]), "os?"))
        first, second = fake.requests
    assert cmd.calls == [{"command": "SYSINFO", "host": "192.168.1.124"}]
    uses = [m for m in msgs if type(m).__name__ == "AssistantMessage"]
    assert len(uses) == 1 and uses[0].content[0].name == "mcp__retro__retro_command"
    assert uses[0].content[0].id == "bqoZkkdm2bA7WVQjnKA6ze2Bmjysrp8A"
    offered = first["tools"][0]
    assert offered["type"] == "function" and offered["function"]["name"] == "retro_command"
    assistant, tool_msg = second["messages"][-2:]
    assert assistant == {"role": "assistant", "content": "", "tool_calls": [
        {"id": "call_1", "type": "function",
         "function": {"name": "retro_command",
                      "arguments": '{"command": "SYSINFO", "host": "192.168.1.124"}'}}]}
    assert tool_msg == {"role": "tool", "tool_call_id": "call_1", "content": '{"os": "Windows XP"}'}
    assert result(msgs).result == "It runs **Windows XP**."


def test_two_calls_interleaved_by_index_both_run_in_order(M, B, kf):
    cmd = FakeTool("retro_command", COMMAND_SCHEMA,
                   lambda a: {"content": [{"type": "text", "text": f"out {a['command']}"}]})
    a = fragments("retro_command", {"command": "PING", "host": "h1"}, index=0, cuts=[5, 15])
    b = fragments("retro_command", {"command": "SYSINFO", "host": "h2"}, index=1, cuts=[5, 15])
    interleaved = [x for pair in zip(a, b) for x in pair]
    with FakeOpenAI([tool_reply(interleaved), answer("both done")], key=KEY) as fake:
        run(ask(pool_for(M, backend(B, fake.url, kf), [cmd]), "go"))
        msgs2 = fake.requests[1]["messages"]
    assert cmd.calls == [{"command": "PING", "host": "h1"}, {"command": "SYSINFO", "host": "h2"}]
    assert [c["id"] for c in msgs2[-3]["tool_calls"]] == ["call_1", "call_2"]
    assert [(m["tool_call_id"], m["content"]) for m in msgs2[-2:]] == [
        ("call_1", "out PING"), ("call_2", "out SYSINFO")]


def test_a_multi_round_loop_keeps_one_stable_prefix(M, B, kf):
    """Each request repeats the last one and adds to it, ids included, so the
    server's prompt cache reads only the new part (SPARK prefill is slow)."""
    cmd = cmd_tool("ok")
    replies = [tool_reply(fragments("retro_command", {"command": "PING", "host": "h"})),
               tool_reply(fragments("retro_command", {"command": "SYSINFO", "host": "h"}),
                          text="Pinged. "),
               tool_reply(fragments("retro_command", {"command": "VIDEODIAG", "host": "h"})),
               answer("All three done.")]
    with FakeOpenAI(replies, key=KEY) as fake:
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf), [cmd]), "check h"))
        reqs = fake.requests
    assert [c["command"] for c in cmd.calls] == ["PING", "SYSINFO", "VIDEODIAG"]
    for earlier, later in zip(reqs, reqs[1:]):
        n = len(earlier["messages"])
        assert later["messages"][:n] == earlier["messages"], "the prefix never changes"
    ids = [c["id"] for m in reqs[-1]["messages"] if m.get("tool_calls") for c in m["tool_calls"]]
    assert ids == ["call_1", "call_2", "call_3"]
    assert texts(msgs) == "Pinged. \nAll three done."


def test_tool_rounds_are_capped_then_the_model_must_answer(M, B, kf):
    cmd = cmd_tool("ok")
    loop = tool_reply(fragments("retro_command", {"command": "PROCLIST", "host": "h"}))
    with FakeOpenAI([loop, loop, answer("Here is what I found.")], key=KEY) as fake:
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf, max_tool_rounds=2), [cmd]), "x"))
        reqs = fake.requests
    assert len(cmd.calls) == 2 and len(reqs) == 3
    assert "tools" in reqs[0] and "tools" in reqs[1]
    assert "tools" not in reqs[2], "the last request offers no tools, so it must answer"
    assert reqs[2]["messages"][-1]["role"] == "user"
    assert "without calling any tool" in reqs[2]["messages"][-1]["content"]
    assert result(msgs).result == "Here is what I found."


# --- the safety cut (the same as Ollama's) -------------------------------------

def _load_real_tools(monkeypatch):
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", make_sdk(None))
    monkeypatch.setitem(sys.modules, "scripts.retro_brain_omen", None)
    monkeypatch.setitem(sys.modules, "retro_brain_omen", None)
    return load_module(monkeypatch, "retro_brain_tools_oa_t", SCRIPTS / "retro_brain_tools.py")


def test_a_non_fleet_tool_and_a_host_file_tool_are_refused(M, B, kf):
    names = ["retro_list_machines", "retro_command", "retro_upload", "retro_download",
             "ai_load", "ai_infer", "omen_status"]
    tools = [FakeTool(n) for n in names]
    calls = fragments("Bash", {"command": "cat ~/.config/retro-chat-brain/spark-llm.key"}, index=0) \
        + fragments("retro_download", {"remote_path": "C:\\x", "local_path": "/home/x"}, index=1)
    with FakeOpenAI([tool_reply(calls), answer("I cannot.")], key=KEY) as fake:
        run(ask(pool_for(M, backend(B, fake.url, kf), tools), "x"))
        offered = [t["function"]["name"] for t in fake.requests[0]["tools"]]
        told = [m["content"] for m in fake.requests[1]["messages"] if m["role"] == "tool"]
    assert offered == ["retro_list_machines", "retro_command", "omen_status"]
    assert told[0].startswith("ERROR: there is no tool named 'Bash'")
    assert told[1].startswith("ERROR: there is no tool named 'retro_download'")
    assert all(not t.calls for t in tools)


def test_an_openai_model_cannot_confirm_a_gated_command(M, B, kf, monkeypatch):
    T = _load_real_tools(monkeypatch)
    tools = T.build_retro_tools(None)
    call = fragments("retro_command", {"command": "REBOOT", "host": "192.168.1.124",
                                       "confirm": True})
    with FakeOpenAI([tool_reply(call), answer("That needs Claude.")], key=KEY) as fake:
        pool = M.OllamaPool(backend(B, fake.url, kf), tools_for=lambda h: list(tools),
                            types=TYPES, gate=T.gate_reason)
        msgs = run(ask(pool, "reboot .124"))
        offered = {t["function"]["name"]: t["function"]["parameters"]
                   for t in fake.requests[0]["tools"]}
        refusal = fake.requests[1]["messages"][-1]["content"]
    assert "confirm" not in offered["retro_command"]["properties"]
    assert refusal.startswith("ERROR: BLOCKED by fleet-safety guardrail: REBOOT is irreversible")
    assert "cannot confirm gated actions" in refusal and "confirm=true" not in refusal
    assert result(msgs).result == "That needs Claude."


def test_malformed_arguments_are_told_to_the_model_and_never_run(M, B, kf):
    cmd = cmd_tool()
    bad = fragments("retro_command", '{"command": "PING", "host": ', cuts=[7])
    wrong = fragments("retro_command", {"host": "h"}, index=1)          # no command
    with FakeOpenAI([tool_reply(bad + wrong), answer("Sorry.")], key=KEY) as fake:
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf), [cmd]), "x"))
        second = fake.requests[1]["messages"]
    assert cmd.calls == []
    told = [m["content"] for m in second if m["role"] == "tool"]
    assert told[0] == "ERROR: the arguments for retro_command must be a JSON object."
    assert told[1].startswith("ERROR: invalid arguments for retro_command")
    assert second[-3]["tool_calls"][0]["function"]["arguments"] == "{}", \
        "what goes back is valid JSON - a server parses it to render the template"
    assert result(msgs).result == "Sorry."


# --- finish reasons -----------------------------------------------------------

def test_a_cut_off_answer_says_so(M, B, kf):
    reply = [role(), content("Partial"), finish("length"), "[DONE]"]
    with FakeOpenAI([reply], key=KEY) as fake:
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))
    assert result(msgs).result.startswith("Partial") and "cut off" in result(msgs).result


def test_reasoning_that_eats_the_whole_budget_is_a_clear_error(M, B, kf):
    reply = [role(), reasoning("thinking " * 50), finish("length"), "[DONE]"]
    with FakeOpenAI([reply], key=KEY) as fake:
        with pytest.raises(M.OllamaError, match="whole reply budget.*max_tokens 512") as ei:
            run(ask(pool_for(M, backend(B, fake.url, kf, max_tokens=512)), "q"))
    assert not isinstance(ei.value, M.BackendUnavailable), \
        "the server answered: this is the budget's fault, not a reason to fall back"


def test_an_empty_reply_is_an_error(M, B, kf):
    with FakeOpenAI([[role(), finish("stop"), "[DONE]"]], key=KEY) as fake:
        with pytest.raises(M.OllamaError, match="empty reply"):
            run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))


# --- the key ------------------------------------------------------------------

def test_a_wrong_key_is_401_and_says_so_without_any_key(M, B, tmp_path):
    wrong = keyfile(tmp_path, "sk-WRONG-key-material-1234", name="wrong.key")
    with FakeOpenAI([answer("never")], key=KEY) as fake:
        with pytest.raises(M.BackendUnavailable) as ei:
            run(ask(pool_for(M, backend(B, fake.url, wrong)), "q"))
        assert fake.refused == 1 and len(fake.requests) == 1, "a 401 is not retried"
    e = ei.value
    assert str(e) == f"the model server on {fake.url[7:]} refused the key (HTTP 401)"
    assert e.status == 401 and "refused the key" in e.fallback_reason
    for text in (str(e), repr(e), e.fallback_reason):
        assert "sk-WRONG" not in text and KEY not in text


def test_the_key_never_reaches_a_log_an_error_the_history_or_a_status(M, B, kf, tmp_path,
                                                                     caplog):
    def echo(body, headers):             # a server that quotes the request back
        return {"status": 500, "body": {"error": {"message": "upstream said: "
                                                  + headers["authorization"], "code": 500}}}
    hist = M.OllamaHistory(tmp_path / "hist")
    statuses = []
    with FakeOpenAI([answer("first"), echo], key=KEY) as fake:
        pool = pool_for(M, backend(B, fake.url, kf), history=hist, statuses=statuses,
                        log=logging.getLogger("oa-test"))
        with caplog.at_level(logging.DEBUG):
            run(ask(pool, "hello"))
            with pytest.raises(M.BackendUnavailable) as ei:
                run(ask(pool, "again"))
    e = ei.value
    assert "upstream said: Bearer [key]" in str(e), str(e)
    seen = [str(e), repr(e), e.fallback_reason, str(e.__context__ or ""),
            json.dumps(hist.load("web-1")), (tmp_path / "hist" / "web-1.json").read_text(),
            *statuses, *[r.getMessage() for r in caplog.records]]
    assert not any(KEY in s for s in seen)


@pytest.mark.parametrize("problem,mode,match", [
    ("missing", 0o600, "does not exist"),
    ("loose", 0o644, r"open to other users \(mode 644\) - run: chmod 600"),
    ("group", 0o640, r"open to other users \(mode 640\)"),
    ("empty", 0o600, "is empty"),
])
def test_an_unusable_key_file_sends_nothing(M, B, tmp_path, problem, mode, match):
    p = tmp_path / "spark.key"
    if problem != "missing":
        p.write_text("" if problem == "empty" else KEY)
        os.chmod(p, mode)
    with FakeOpenAI([answer("never")], key=KEY) as fake:
        with pytest.raises(M.BackendUnavailable, match=match) as ei:
            run(ask(pool_for(M, backend(B, fake.url, p)), "q"))
        assert fake.requests == [], "no request is sent with a key that cannot be trusted"
    assert KEY not in str(ei.value)


def test_a_rotated_key_takes_effect_on_the_next_request(M, B, tmp_path):
    p = keyfile(tmp_path, "sk-old-rotated-out-0000")
    with FakeOpenAI([answer("a"), answer("b")], key=KEY) as fake:
        pool = pool_for(M, backend(B, fake.url, p))
        with pytest.raises(M.BackendUnavailable):
            run(ask(pool, "q"))
        p.write_text(KEY)
        assert result(run(ask(pool, "q"))).result == "a"


# --- busy, down, dropped -------------------------------------------------------

def test_a_busy_server_is_asked_once_more_after_a_short_wait(M, B, kf):
    busy = {"status": 503, "body": {"error": {"code": 503, "message": "Loading model",
                                              "type": "unavailable_error"}}}
    with FakeOpenAI([busy, answer("ready now")], key=KEY) as fake:
        statuses = []
        msgs = run(ask(pool_for(M, backend(B, fake.url, kf), statuses=statuses), "q"))
        assert len(fake.requests) == 2
    assert result(msgs).result == "ready now"
    assert any("is busy - asking again" in s for s in statuses)


def test_busy_twice_is_a_clear_unavailable_error(M, B, kf):
    slots = {"status": 429, "body": {"error": {"message": "all slots busy"}},
             "headers": {"Retry-After": "0.1"}}
    busy = {"status": 503, "body": {"error": {"message": "busy"}}}
    with FakeOpenAI([slots, busy, answer("too late")], key=KEY) as fake:
        t0 = time.monotonic()
        with pytest.raises(M.BackendUnavailable, match=r"is busy \(HTTP 503.*asked twice"):
            run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))
        assert len(fake.requests) == 2, "exactly one retry"
    assert time.monotonic() - t0 < 5


def test_unreachable_silent_and_server_errors_are_unavailable(M, B, kf):
    with pytest.raises(M.BackendUnavailable, match="cannot reach") as ei:
        run(ask(pool_for(M, backend(B, refused_url(), kf)), "q"))
    assert ei.value.fallback_reason.startswith("connection refused")
    with SilentServer() as hung:
        with pytest.raises(M.BackendUnavailable, match="went silent"):
            run(ask(pool_for(M, backend(B, hung.url, kf, timeout_s=0.3)), "q"))
    for status in (404, 500, 502):
        with FakeOpenAI([{"status": status, "body": {"error": {"message": "nope"}}}],
                        key=KEY) as fake:
            with pytest.raises(M.BackendUnavailable, match=f"HTTP {status}.*nope"):
                run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))


def test_a_bad_request_is_not_a_reason_to_fall_back(M, B, kf):
    bad = {"status": 400, "body": {"error": {"message": "tools: unsupported schema"}}}
    with FakeOpenAI([bad], key=KEY) as fake:
        with pytest.raises(M.OllamaError, match="HTTP 400.*unsupported schema") as ei:
            run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))
    assert not isinstance(ei.value, M.BackendUnavailable)


def test_an_error_event_or_a_drop_before_any_output_is_unavailable(M, B, kf):
    err = [role(), reasoning("hm"), {"error": {"code": 500, "message": "out of memory"}}]
    drop = [role(), reasoning("hm"), ("drop",)]
    old = [role(), ("raw", b'error: {"error": {"code": 500, "message": "kv cache full"}}\n\n')]
    for reply, match in ((err, "out of memory"), (drop, "ended (mid-stream|before)|dropped"),
                         (old, "kv cache full")):
        with FakeOpenAI([reply], key=KEY) as fake:
            with pytest.raises(M.BackendUnavailable, match=match):
                run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))


def test_after_answer_text_a_failure_is_never_a_fallback_cue(M, B, kf):
    reply = [role(), content("Half an ans"), {"error": {"code": 500, "message": "crashed"}}]
    with FakeOpenAI([reply], key=KEY) as fake:
        with pytest.raises(M.OllamaError, match="crashed") as ei:
            run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))
    assert not isinstance(ei.value, M.BackendUnavailable)


def test_whitespace_alone_does_not_count_as_an_answer(M, B, kf):
    reply = [role(), content("\n\n"), ("drop",)]
    with FakeOpenAI([reply], key=KEY) as fake:
        with pytest.raises(M.BackendUnavailable):
            run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))


def test_after_a_tool_ran_a_failure_is_never_a_fallback_cue(M, B, kf):
    cmd = cmd_tool()
    replies = [tool_reply(fragments("retro_command", {"command": "PING", "host": "h"})),
               {"status": 500, "body": {"error": {"message": "died"}}}]
    with FakeOpenAI(replies, key=KEY) as fake:
        with pytest.raises(M.OllamaError, match="died") as ei:
            run(ask(pool_for(M, backend(B, fake.url, kf), [cmd]), "q"))
    assert cmd.calls == [{"command": "PING", "host": "h"}]
    assert not isinstance(ei.value, M.BackendUnavailable)


def test_a_cancelled_prompt_stops_the_stream_at_once(M, B, kf):
    slow = [role(), content("start"), ("sleep", 3.0), content(" late"), finish(), "[DONE]"]
    with FakeOpenAI([slow], key=KEY) as fake:
        async def go():
            loop = asyncio.get_running_loop()
            t0 = loop.time()
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.5):
                    await ask(pool_for(M, backend(B, fake.url, kf)), "q")
            return loop.time() - t0
        assert run(go()) < 2.0
        deadline = time.monotonic() + 5
        while fake.disconnects == 0 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert fake.disconnects == 1, "the server saw the client go (it stops generating)"


# --- memory and context ---------------------------------------------------------

def test_history_is_kept_in_the_shared_shape_and_converted_on_the_way_out(M, B, kf, tmp_path):
    hist = M.OllamaHistory(tmp_path / "hist")
    cmd = cmd_tool("pong")
    replies = [tool_reply(fragments("retro_command", {"command": "PING", "host": "h"})),
               answer("It answered."), answer("Still fine.")]
    with FakeOpenAI(replies, key=KEY) as fake:
        pool = pool_for(M, backend(B, fake.url, kf), [cmd], history=hist)
        run(ask(pool, "ping h"))
        run(ask(pool, "and now?"))
        third = fake.requests[2]["messages"]
    stored = hist.load("web-1")
    assert [m["role"] for m in stored] == ["user", "assistant", "tool", "assistant",
                                           "user", "assistant"]
    assert stored[1]["tool_calls"] == [{"function": {"name": "retro_command",
                                                     "arguments": {"command": "PING",
                                                                   "host": "h"}}}]
    assert stored[2] == {"role": "tool", "content": "pong", "tool_name": "retro_command"}
    assert stat.S_IMODE((tmp_path / "hist" / "web-1.json").stat().st_mode) == 0o600
    assert [m["role"] for m in third] == ["system", "user", "assistant", "tool", "assistant",
                                          "user"]
    assert third[2]["tool_calls"][0]["id"] == third[3]["tool_call_id"] == "call_1"


def test_an_ollama_shaped_history_converts(M):
    msgs = [{"role": "system", "content": "S"},
            {"role": "tool", "content": "orphan", "tool_name": "x"},     # history cut mid-turn
            {"role": "user", "content": "q"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "a", "arguments": {"k": 1}}},
                {"function": {"name": "b", "arguments": "not a dict"}}]},
            {"role": "tool", "content": "ra", "tool_name": "a"},
            {"role": "tool", "content": "rb", "tool_name": "b"},
            {"role": "tool", "content": "extra", "tool_name": "c"},
            {"role": "assistant", "content": "done"}]
    out = M.to_openai_messages(msgs)
    assert out == [
        {"role": "system", "content": "S"},
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "a", "arguments": '{"k": 1}'}},
            {"id": "call_2", "type": "function", "function": {"name": "b", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call_1", "content": "ra"},
        {"role": "tool", "tool_call_id": "call_2", "content": "rb"},
        {"role": "assistant", "content": "done"}]


def test_the_prompt_is_fitted_to_context_tokens(M, B, kf, tmp_path):
    hist = M.OllamaHistory(tmp_path / "hist")
    old = []
    for i in range(18):
        old += [{"role": "user", "content": f"old question {i} " + "q" * 1500},
                {"role": "assistant", "content": "a" * 1500}]
    hist.save("web-1", old)
    with FakeOpenAI([answer("fits")], key=KEY) as fake:
        run(ask(pool_for(M, backend(B, fake.url, kf, context_tokens=8192), history=hist), "now"))
        sent = fake.requests[0]["messages"]
    assert sum(len(m["content"]) for m in sent) <= 8192 * M.CHARS_PER_TOKEN
    assert sent[-1] == {"role": "user", "content": "now"} and sent[1]["role"] == "user"
    assert 2 < len(sent) < 2 + 36, "the oldest turns went, whole turns at a time"


def test_with_the_real_sdk_the_events_are_real_sdk_messages(M, B, kf):
    sdk = pytest.importorskip("claude_agent_sdk")
    if getattr(sdk, "__file__", None) is None:
        pytest.skip("only a stub claude_agent_sdk is loaded - run under scripts/.brain-venv")
    cmd = cmd_tool()
    replies = [tool_reply(fragments("retro_command", {"command": "PING", "host": "h"})),
               answer("pong")]
    with FakeOpenAI(replies, key=KEY) as fake:
        pool = M.OllamaPool(backend(B, fake.url, kf), tools_for=lambda h: [cmd], types=None)
        msgs = run(ask(pool, "ping"))
    assert {type(m) for m in msgs} == {sdk.StreamEvent, sdk.AssistantMessage, sdk.ResultMessage}
    assert msgs[-1].result == "pong"


# --- a key quoted back across a cut (2026-12-01 review) -----------------------------

def key_fragment_in(text, key=KEY, n=8):
    """Does `text` hold any n characters of the key in a row? A key cut in two by a
    truncation no longer matches the whole key - and is still a leak."""
    return any(key[i:i + n] in text for i in range(len(key) - n + 1))


def test_a_key_straddling_a_cut_is_scrubbed_before_the_cut(M, B, kf, caplog):
    """The server's text is cut (300 characters for an error, 80 for an event that
    is not JSON) and the key used to be scrubbed AFTER the cut: one straddling it
    survived as a prefix no scrub matched - in the exception, and through the
    fallback reason into the chat. Every offset across each cut is tried."""
    echo = " Bearer " + KEY
    replies, cases = [], []
    for pad in range(270, 302, 2):                       # HTTP error body, cut at 300
        replies.append({"status": 500, "body": {"error": {"message": "x" * pad + echo,
                                                          "code": 500}}})
        cases.append("http")
    for pad in range(270, 302, 3):                       # ...one that is not an error object
        replies.append({"status": 502, "body": "p" * pad + echo})
        cases.append("http-text")
    escaped = "".join(f"\\u{ord(c):04x}" for c in KEY)   # the key spelled in JSON escapes
    for pad in range(275, 302, 3):
        replies.append({"status": 500, "raw": ('{"error": {"message": "' + "e" * pad
                                               + " Bearer " + escaped + '"}}').encode()})
        cases.append("http-escaped")
    for pad in range(270, 302, 4):                       # an error event mid-stream
        replies.append([role(), {"error": {"code": 500, "message": "y" * pad + echo}}])
        cases.append("event")
    for pad in range(50, 82, 2):                         # an event that is not JSON, cut at 80
        replies.append([role(), ("raw", b"data: " + b"z" * pad + echo.encode() + b"\n\n")])
        cases.append("not-json")
    errors = []
    with FakeOpenAI(replies, key=KEY) as fake:
        pool = pool_for(M, backend(B, fake.url, kf), log=logging.getLogger("oa-scrub"))
        with caplog.at_level(logging.DEBUG):
            for _ in replies:
                with pytest.raises(M.BackendUnavailable) as ei:
                    run(ask(pool, "q"))
                errors.append(ei.value)
    for case, e in zip(cases, errors):
        seen = [str(e), repr(e), e.fallback_reason, pool.all_failed_message(e)]
        assert not any(key_fragment_in(s) for s in seen), (case, str(e))
    assert sum("Bearer [" in str(e) for e in errors) >= len(errors) // 2, \
        "the echo really reached the cut (the test is not vacuous)"
    assert not any(key_fragment_in(r.getMessage()) for r in caplog.records)


def test_a_reply_that_is_not_http_never_shows_the_key(M, B, kf):
    """The first line of a reply that is not HTTP is quoted (60 characters)."""
    import socket
    import threading
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)

    def serve():
        for pad in (40, 50):
            c, _ = srv.accept()
            c.recv(65536)
            c.sendall(b"q" * pad + b" Bearer " + KEY.encode() + b"\r\n\r\n")
            c.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    url = f"http://127.0.0.1:{srv.getsockname()[1]}"
    try:
        for _ in (40, 50):
            with pytest.raises(M.BackendUnavailable, match="not an HTTP reply") as ei:
                run(ask(pool_for(M, backend(B, url, kf)), "q"))
            assert not key_fragment_in(str(ei.value)) and not key_fragment_in(repr(ei.value))
    finally:
        srv.close()


def test_the_scrub_knows_the_keys_escaped_spellings(M):
    key = 'sk-"odd\\key\'material-77'
    text = json.dumps({"m": "got " + key}) + " / " + repr(key) + " / " + key
    out = M._scrub(text, key)
    assert out.count("[key]") == 3
    for form in (key, json.dumps(key)[1:-1], repr(key)[1:-1]):
        assert not any(form[i:i + 8] in out for i in range(len(form) - 7)), out
    assert M._scrub("nothing here", key) == "nothing here" and M._scrub("x", "") == "x"


# --- one prefix for the server's prompt cache, past the window and the budget ----------

def first_diff(a, b):
    """Index of the first message that differs between two requests' messages."""
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def test_the_history_window_steps_so_prompts_keep_one_prefix(M, B, kf, tmp_path):
    """Once the window (40 messages) was full, dropping the oldest turn on EVERY
    prompt changed the message right after the system prompt, and llama-server read
    the whole history again for each prompt (SPARK: 100-260 tokens/s). It now steps
    down to half in one go: one such prompt, then a stable prefix again."""
    hist = M.OllamaHistory(tmp_path / "hist")
    cmd = cmd_tool("pong " + "p" * 300)
    prompts = 16                                   # 4 messages each: full after 10
    replies = []
    for i in range(prompts):
        replies += [tool_reply(fragments("retro_command", {"command": "PING", "host": f"h{i}"})),
                    answer(f"Answer {i}.")]
    with FakeOpenAI(replies, key=KEY) as fake:
        pool = pool_for(M, backend(B, fake.url, kf), [cmd], history=hist)
        for i in range(prompts):
            run(ask(pool, f"question {i}"))
        firsts = [r["messages"] for r in fake.requests[0::2]]
    restarts = [i for i, (a, b) in enumerate(zip(firsts, firsts[1:]), start=1)
                if first_diff(a, b) <= 1]
    assert len(restarts) == 1, f"the prefix restarted at prompts {restarts}"
    assert len(hist.load("web-1")) <= M.MAX_HISTORY
    stored = hist.load("web-1")
    assert stored[0]["role"] == "user" and stored[-1] == {"role": "assistant",
                                                         "content": f"Answer {prompts - 1}."}


def test_over_budget_a_prompt_shrinks_older_output_at_once_and_keeps_it_shrunk(M, B, kf):
    """Past the budget, one more tool output shrank per round, each further in, so
    every round changed an early message and the server re-read ~14k tokens. Now
    the first round past the budget shrinks ALL older output, and each round after
    changes only the output the round before showed in full."""
    big = cmd_tool("v" * 5000)
    rounds = 10
    replies = [tool_reply(fragments("retro_command", {"command": "VIDEODIAG",
                                                      "host": f"192.168.1.{100 + i}"}))
               for i in range(rounds)] + [answer("Here is the list.")]
    with FakeOpenAI(replies, key=KEY) as fake:
        run(ask(pool_for(M, backend(B, fake.url, kf, context_tokens=8192, max_tool_rounds=12),
                         [big]), "check every video driver"))
        reqs = [r["messages"] for r in fake.requests]
    sizes = []
    for a, b in zip(reqs, reqs[1:]):
        k = first_diff(a, b)
        sizes.append(sum(len(m.get("content") or "") for m in b[k:]))
    big_rereads = [i for i, s in enumerate(sizes) if s > 2 * M.LIVE_TOOL_RESULT_CHARS]
    assert len(big_rereads) <= 1, f"re-read sizes per round: {sizes}"
    assert any(len(m["content"]) < 500 for m in reqs[-1] if m["role"] == "tool"), \
        "the budget was really reached"
    total = sum(len(m.get("content") or "") for m in reqs[-1])
    assert total <= 8192 * M.CHARS_PER_TOKEN


def test_history_dropped_for_the_budget_stays_dropped_for_the_prompt(M, B, kf, tmp_path):
    """A prompt whose history does not fit drops it to a low-water mark once, not
    one turn more on every round."""
    hist = M.OllamaHistory(tmp_path / "hist")
    old = []
    for i in range(18):
        old += [{"role": "user", "content": f"old question {i} " + "q" * 600},
                {"role": "assistant", "content": "a" * 600}]
    hist.save("web-1", old)
    cmd = cmd_tool("w" * 3000)
    replies = [tool_reply(fragments("retro_command", {"command": "PING", "host": f"h{i}"}))
               for i in range(6)] + [answer("done")]
    with FakeOpenAI(replies, key=KEY) as fake:
        run(ask(pool_for(M, backend(B, fake.url, kf, context_tokens=8192), [cmd],
                         history=hist), "now"))
        starts = {r["messages"][1]["content"][:20] for r in fake.requests}
        reqs = [r["messages"] for r in fake.requests]
    assert len(starts) <= 2, f"the history start moved on every round: {starts}"
    for r in reqs:
        assert sum(len(m.get("content") or "") for m in r) <= 8192 * M.CHARS_PER_TOKEN


def test_a_stepped_fit_never_restores_output_it_shrank(M):
    """The round that drops history for the budget also shrank an older output;
    on the next round the turn would fit again with that output whole - and
    restoring it would change a message the server already has. It stays shrunk,
    and the dropped history stays dropped: only the newest output changes."""
    hist = []
    for i in range(6):
        hist += [{"role": "user", "content": f"u{i} " + "u" * 700},
                 {"role": "assistant", "content": "a" * 700}]

    def call(i):
        return {"role": "assistant", "content": "",
                "tool_calls": [{"function": {"name": "t", "arguments": {"i": i}}}]}

    def out(i):
        return {"role": "tool", "content": f"o{i} " + "o" * 1200, "tool_name": "t"}

    state = {}
    turn = [{"role": "user", "content": "q"}, call(1), out(1), call(2), out(2)]
    k = M.fit_messages("S", [], hist, turn, num_ctx=3000, reserve=0, state=state)
    assert state["start"] > 0 and len(k[-3]["content"]) < 500, "this round dropped AND shrank"
    k1 = M.fit_messages("S", [], hist, turn + [call(3), out(3)], num_ctx=3000, reserve=0,
                        state=state)
    assert k1[:len(k) - 1] == k[:-1], "everything before the last round's output is unchanged"
    assert len(k1[-3]["content"]) < 500 and len(k1[-1]["content"]) > 1200


def test_the_ollama_kind_keeps_cutting_just_enough(M):
    """Unchanged for kind ollama (state=None): the next oldest output shrinks."""
    turn = [{"role": "user", "content": "q"}]
    for i in range(4):
        turn += [{"role": "assistant", "content": "", "tool_calls": [
                     {"function": {"name": "t", "arguments": {"i": i}}}]},
                 {"role": "tool", "content": "o" * 3000, "tool_name": "t"}]
    old = M.fit_messages("S", [], [], turn, num_ctx=5000)
    stepped = M.fit_messages("S", [], [], turn, num_ctx=5000, state={})
    shrunk_old = [len(m["content"]) < 500 for m in old if m["role"] == "tool"]
    shrunk_new = [len(m["content"]) < 500 for m in stepped if m["role"] == "tool"]
    assert shrunk_old[:3] != [True, True, True] and shrunk_old[-1] is False
    assert shrunk_new == [True, True, True, False], "stepped: every older output at once"


# --- silence and liveness -------------------------------------------------------

def test_silence_is_flagged_and_other_failures_are_not(M, B, kf):
    with SilentServer() as hung:
        with pytest.raises(M.BackendUnavailable) as ei:
            run(ask(pool_for(M, backend(B, hung.url, kf, timeout_s=0.3)), "q"))
    assert ei.value.silent is True, "took the request and said nothing: held down longer"
    with pytest.raises(M.BackendUnavailable) as ei:
        run(ask(pool_for(M, backend(B, refused_url(), kf)), "q"))
    assert ei.value.silent is False
    with FakeOpenAI([{"status": 500, "body": {"error": {"message": "x"}}}], key=KEY) as fake:
        with pytest.raises(M.BackendUnavailable) as ei:
            run(ask(pool_for(M, backend(B, fake.url, kf)), "q"))
    assert ei.value.silent is False


def test_the_pool_reports_the_server_alive_once_per_prompt(M, B, kf):
    seen = []
    cmd = cmd_tool()
    with FakeOpenAI([tool_reply(fragments("retro_command", {"command": "PING", "host": "h"})),
                     answer("ok"), {"status": 500, "body": {"error": {"message": "x"}}}],
                    key=KEY) as fake:
        b = backend(B, fake.url, kf)
        pool = M.OllamaPool(b, tools_for=lambda h: [cmd], types=TYPES, on_alive=seen.append)
        run(ask(pool, "two rounds"))
        assert seen == [b], "once, though two requests answered"
        with pytest.raises(M.BackendUnavailable):
            run(ask(pool, "fails"))
    assert seen == [b], "a failed request is not a sign of life"
