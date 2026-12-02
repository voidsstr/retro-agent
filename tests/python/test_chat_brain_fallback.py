"""A local default with an automatic fallback to Claude, end to end through the brain.

The user's decision (2026-12-01): DeepSeek on SPARK (an OpenAI-compatible
llama-server, backend kind "openai") is the brain's DEFAULT - every retro PC's
prompt goes to it - and "add the automatic fallback to claude": with
"fallback": "claude" in backends.json, a prompt routed to a local backend that
is NOT AVAILABLE is answered by Claude, with a note at the start of the reply.

Not available = the cached reachability check fails (unreachable, refused key,
model not served, still loading), the key file is missing or too open, or the
request fails (connect error, 401/403/404/5xx, busy after a retry, silent or
dropped) BEFORE the local model streamed any answer text or ran any tool.
After either, the error is reported as before - nothing is said or done twice.
A known-down server costs nothing per prompt: the check is cached, and a
request that fails marks the backend down for the cache's window.

Claude runs on the stub Agent SDK (brain_test_support), DeepSeek on the fake
server (fake_openai.py). Nothing here spends an API call or needs SPARK.

Run: pytest tests/python/test_chat_brain_fallback.py
"""

import asyncio
import json
import logging
import os
import sys
import time
import types
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from brain_test_support import (SCRIPTS, FakeTool, StepClock, answer, chat_text,  # noqa: E402
                                load_brain, load_module, outbox, put_prompt, run, statuses,
                                stub_tools, until)
from fake_ollama import FakeOllama, refused_url  # noqa: E402
from fake_ollama import answer as qwen_answer  # noqa: E402
from fake_openai import (MODEL, UNAUTHORIZED, FakeOpenAI, completion, content,  # noqa: E402
                         fragments, hang, is_canary, role, tool_reply)
from fake_openai import answer as ds_answer  # noqa: E402

BOX = "192.168.1.150"
WEB = "web-12"
KEY = "sk-spark-FALLBACK-TEST-9d1c"
LABEL = "DeepSeek V4.1 Flash on test"
ADMIN = {"id": 3, "name": "Perry", "email": "admin@example.com"}
COMMAND_SCHEMA = {"type": "object",
                  "properties": {"command": {"type": "string"}, "host": {"type": "string"},
                                 "confirm": {"type": "boolean"}},
                  "required": ["command"]}


@pytest.fixture
def local_mod(monkeypatch, tmp_path):
    monkeypatch.setenv("RETRO_BRAIN_OLLAMA_STATE", str(tmp_path / "local-state"))
    mod = load_module(monkeypatch, "retro_brain_ollama_fb_t", SCRIPTS / "retro_brain_ollama.py")
    monkeypatch.setattr(mod, "BUSY_RETRY_S", 0.05)
    return mod


def make(tmp_path, monkeypatch, local_mod, url, *, fallback="claude", tools=(),
         key_mode=0o600, claude_says="claude answered\n", kind="openai", default="spark"):
    """A brain wired like main() wires it, with backends.json = DeepSeek (default) +
    Claude (+ the fallback), Claude answering `claude_says` on the stub SDK.
    kind="ollama": the local default is an Ollama backend instead (qwen3:14b).
    `claude_says` may be a list: one answer per Claude prompt, in order."""
    async def behave(acct, prompt, client):
        mod.claude_prompts.append(prompt)
        says = claude_says
        if isinstance(says, list):
            says = says[min(len(mod.claude_prompts), len(says)) - 1]
        return answer(mod.sdk, says)

    mod = load_brain(tmp_path, monkeypatch, behave,
                     tools=stub_tools(["mcp__retro__retro_command"], local_tools=list(tools)))
    mod.claude_prompts = []
    mod.time = StepClock()                 # status files are named by the millisecond
    kf = tmp_path / "spark.key"
    kf.write_text(KEY + "\n")
    os.chmod(kf, key_mode)
    if kind == "ollama":
        local = {"id": "spark", "kind": "ollama", "label": LABEL, "url": url,
                 "model": "qwen3:14b", "timeout_s": 5}
    else:
        local = {"id": "spark", "kind": "openai", "label": LABEL, "url": url, "model": MODEL,
                 "key_file": str(kf), "timeout_s": 5}
    cfg = {"default": default, "backends": [local, {"id": "claude", "kind": "claude",
                                                    "label": "Claude"}]}
    if fallback is not None:
        cfg["fallback"] = fallback
    path = tmp_path / "backends.json"
    path.write_text(json.dumps(cfg))
    reg = mod.backends.Registry(path, check_every_s=0)
    mod.BACKENDS = reg
    mod.backends.clear_probe_cache()
    monkeypatch.setenv("RETRO_BRAIN_WEB_STATE", str(tmp_path / "web-state"))
    monkeypatch.setenv("RETRO_BRAIN_BOX_STATE", str(tmp_path / "box-state"))
    sessions, accounts, pool = (mod.SessionStore(mod.SESSIONS_FILE), mod.AccountManager(),
                                mod.SessionPool())
    router = mod.BackendRouter(reg, (sessions, accounts, pool), ollama_module=local_mod)
    return mod, mod.Brain(accounts, sessions, pool, router=router)


def offset_clock(monkeypatch, backends_mod):
    """backends' monotonic clock, movable: returns a list whose [0] is seconds added
    (the time a user takes to read an answer and type the next prompt)."""
    real, offset = time.monotonic, [0.0]
    clock = types.SimpleNamespace(**{k: getattr(time, k) for k in dir(time)
                                     if not k.startswith("_")})
    clock.monotonic = lambda: real() + offset[0]
    monkeypatch.setattr(backends_mod, "time", clock)
    return offset


def key_fragment_in(text, n=8):
    """Does `text` hold any n characters of the key in a row? (A key cut in two by a
    truncation no longer matches the whole key, and is still a leak.)"""
    return any(KEY[i:i + n] in text for i in range(len(KEY) - n + 1))


async def answered(mod, host, text, timeout=10.0):
    return await until(lambda: text in chat_text(mod, host)
                       and not list(mod.PROCESSING.glob(f"{host}-*.json")), timeout)


def ask_box(mod, b, seq, text):
    put_prompt(mod, BOX, seq, text)
    b.dispatch()


def ask_web(mod, b, seq, text, backend=""):
    put_prompt(mod, WEB, seq, text, source="web", admin=ADMIN, backend=backend)
    b.dispatch()


def note(reason):
    return f"[{LABEL} is not answering right now ({reason}) - answering with Claude.]\n"


def no_key_anywhere(mod, caplog=None):
    texts = [p.read_text() for d in (mod.OUTBOX, mod.STATUS_OUTBOX) for p in d.glob("*.json")]
    if caplog is not None:
        texts += [r.getMessage() for r in caplog.records]
    assert not any(KEY in t for t in texts)


# --- a local default -------------------------------------------------------------

def test_an_openai_default_answers_retro_pcs_and_a_web_chat_may_pick_claude(tmp_path, monkeypatch,
                                                                         local_mod, caplog):
    with FakeOpenAI([ds_answer("DeepSeek here."), ds_answer("Default again.")], key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)
        r = b.router
        chosen, (sessions, accounts, pool), n = r.pick(BOX)
        assert (chosen.id, chosen.kind, n) == ("spark", "openai", None)
        assert pool.session_class is local_mod.OpenAISession and accounts.order_for(BOX) == [None]
        # retro_chat 0.17.0+ may pick at start-up; with no pick (above) the default answers
        assert r.pick(BOX, "claude")[1] == r.claude_route
        assert r.pick(WEB, "claude")[1] == r.claude_route

        async def go():
            ask_box(mod, b, 1, "is the fleet up?")
            assert await answered(mod, BOX, "DeepSeek here.")
            ask_web(mod, b, 2, "hello", backend="claude")
            assert await answered(mod, WEB, "claude answered\n")
            ask_web(mod, b, 3, "and you?")                    # "" = the default
            assert await answered(mod, WEB, "Default again.")

        with caplog.at_level(logging.INFO):
            run(go())
        assert len(fake.requests) == 2, "the explicit Claude pick never touched DeepSeek"
        assert fake.headers[0]["authorization"] == f"Bearer {KEY}"
    assert chat_text(mod, BOX) == "DeepSeek here."
    assert mod.claude_prompts == ["hello"]
    assert len(mod.sdk.ClaudeSDKClient.instances) == 1
    assert (fake.health_hits, fake.models_hits) == (1, 1), "checked once, then cached"
    no_key_anywhere(mod, caplog)


# --- the fallback ------------------------------------------------------------------

def test_an_unreachable_default_is_answered_by_claude_with_a_note(tmp_path, monkeypatch,
                                                                  local_mod, caplog):
    mod, b = make(tmp_path, monkeypatch, local_mod, refused_url())

    async def go():
        ask_box(mod, b, 1, "is the fleet up?")
        assert await answered(mod, BOX, "claude answered\n")
        ask_web(mod, b, 2, "how is .124?")
        assert await answered(mod, WEB, "claude answered\n")

    with caplog.at_level(logging.INFO):
        run(go())
    why = "unreachable: connection refused"
    assert chat_text(mod, BOX) == note(why) + "claude answered\n"
    assert chat_text(mod, WEB) == note(why) + "claude answered\n"
    box_files = sorted(outbox(mod, BOX))
    assert box_files == [f"{BOX}-1-000001.json", f"{BOX}-1-000002.json"], \
        "the note is the answer's first chunk"
    web = outbox(mod, WEB)
    assert web[f"{WEB}-2-000001.json"]["backend"] == "claude", \
        "the web bridge is told who answered, so the site labels the reply right"
    assert "backend" not in outbox(mod, BOX)[f"{BOX}-1-000001.json"]
    assert mod.claude_prompts == ["is the fleet up?", "how is .124?"]
    lines = [r.getMessage() for r in caplog.records]
    assert f"host={BOX} seq=1: spark is not available ({why}) - answering with claude" in lines
    assert f"host={WEB} seq=2: web prompt (12 chars) -> claude" in lines
    # a retro PC's fallback turn is kept for the local model, which had no part in it
    hist = json.loads((tmp_path / "local-state" / f"{BOX}.json").read_text())["messages"]
    assert hist == [{"role": "user", "content": "is the fleet up?"},
                    {"role": "assistant", "content": "claude answered\n"}]
    assert not (tmp_path / "local-state" / f"{WEB}.json").exists(), \
        "a web chat's turns travel through WebMemory instead"
    assert statuses(mod, BOX)[-1] == ""


def test_a_down_server_is_not_probed_again_inside_the_cache_window(tmp_path, monkeypatch,
                                                                   local_mod):
    with FakeOpenAI([ds_answer("never")], key=KEY, health_status=503) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

        async def go():
            for seq in (1, 2, 3):
                ask_box(mod, b, seq, f"q{seq}")
                assert await until(lambda: chat_text(mod, BOX).count("claude answered") == seq
                                   and not list(mod.PROCESSING.glob("*.json")))

        run(go())
        assert fake.health_hits == 1 and fake.models_hits == 0 and fake.requests == []
    assert chat_text(mod, BOX).count(note("the model server is still loading its model "
                                          "(HTTP 503)")) == 3


@pytest.mark.parametrize("problem", ["loose", "missing"])
def test_an_unusable_key_file_falls_back_without_a_request(tmp_path, monkeypatch, local_mod,
                                                           problem):
    with FakeOpenAI([ds_answer("never")], key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url,
                      key_mode=0o644 if problem == "loose" else 0o600)
        kf = tmp_path / "spark.key"
        if problem == "missing":
            kf.unlink()

        async def go():
            ask_box(mod, b, 1, "q")
            assert await answered(mod, BOX, "claude answered\n")

        run(go())
        assert fake.health_hits == 0 and fake.requests == []
    text = chat_text(mod, BOX)
    want = "open to other users (mode 644)" if problem == "loose" else "does not exist"
    assert text.startswith(f"[{LABEL} is not answering right now (the key file {kf}")
    assert want in text and text.endswith("answering with Claude.]\nclaude answered\n")


def test_a_model_the_server_does_not_serve_falls_back(tmp_path, monkeypatch, local_mod):
    with FakeOpenAI([], key=KEY, models=["qwen3-coder"]) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

        async def go():
            ask_box(mod, b, 1, "q")
            assert await answered(mod, BOX, "claude answered\n")

        run(go())
        assert fake.requests == []
    assert chat_text(mod, BOX).startswith(
        note(f"{MODEL} is not served by 127.0.0.1 (it serves: qwen3-coder)"))


def test_a_401_before_any_output_falls_back_and_marks_the_server_down(tmp_path, monkeypatch,
                                                                      local_mod, caplog):
    with FakeOpenAI([{"status": 401, "body": UNAUTHORIZED}], key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

        async def go():
            ask_box(mod, b, 1, "first")
            assert await answered(mod, BOX, "claude answered\n")
            ask_box(mod, b, 2, "second")
            assert await until(lambda: chat_text(mod, BOX).count("claude answered") == 2
                               and not list(mod.PROCESSING.glob("*.json")))

        with caplog.at_level(logging.INFO):
            run(go())
        assert len(fake.requests) == 1, "marked down: the second prompt did not try again"
        assert (fake.health_hits, fake.models_hits) == (1, 1), "...nor probe again"
    refused = f"the model server on {fake.url[7:]} refused the key (HTTP 401)"
    assert chat_text(mod, BOX) == (note(refused) + "claude answered\n"
                                   + note(refused) + "claude answered\n")
    assert sorted(outbox(mod, BOX)) == [f"{BOX}-1-000001.json", f"{BOX}-1-000002.json",
                                        f"{BOX}-2-000001.json", f"{BOX}-2-000002.json"]
    lines = [r.getMessage() for r in caplog.records]
    assert f"host={BOX} seq=1: spark is not available ({refused}) - answering with claude" in lines
    no_key_anywhere(mod, caplog)


def test_a_connect_error_before_the_first_token_falls_back(tmp_path, monkeypatch, local_mod):
    fake = FakeOpenAI([ds_answer("up and running")], key=KEY).__enter__()
    mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

    async def go():
        ask_box(mod, b, 1, "q1")
        assert await answered(mod, BOX, "up and running")
        # The server goes away, but the cached check (60 s) still says it is up:
        # the request itself fails to connect, before any output - Claude answers.
        await asyncio.to_thread(fake.__exit__, None, None, None)
        ask_box(mod, b, 2, "q2")
        assert await answered(mod, BOX, "claude answered\n")

    try:
        run(go())
    finally:
        fake.server.server_close()
    text = chat_text(mod, BOX)
    assert text.startswith("up and running")
    assert note(f"connection refused at {fake.url[7:]}") + "claude answered\n" in text
    (to_claude,) = mod.claude_prompts
    assert to_claude.startswith(f"[Earlier in this chat, these turns were answered by another "
                                f"model ({LABEL})"), "Claude is told what DeepSeek said"
    assert to_claude.endswith(f"User: q1\n{LABEL}: up and running\n\n[The user's new message:]\nq2")


def test_no_fallback_after_the_model_streamed_text(tmp_path, monkeypatch, local_mod):
    reply = [role(), content("Checking the boxes now. "),
             {"error": {"code": 500, "message": "the server crashed"}}]
    with FakeOpenAI([reply], key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

        async def go():
            ask_box(mod, b, 1, "q")
            assert await answered(mod, BOX, "mid-answer")

        run(go())
    text = chat_text(mod, BOX)
    assert text.startswith("Checking the boxes now. ")
    assert "[The request hit an error mid-answer: the server reported an error: the server " \
           "crashed" in text
    assert mod.claude_prompts == [] and "answering with Claude" not in text


def test_no_fallback_after_a_tool_ran(tmp_path, monkeypatch, local_mod):
    cmd = FakeTool("retro_command", COMMAND_SCHEMA,
                   lambda a: {"content": [{"type": "text", "text": "PONG"}]})
    replies = [tool_reply(fragments("retro_command", {"command": "PING", "host": "192.168.1.124"})),
               {"status": 500, "body": {"error": {"message": "died reading the result"}}}]
    with FakeOpenAI(replies, key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url, tools=[cmd])

        async def go():
            ask_box(mod, b, 1, "ping .124")
            assert await answered(mod, BOX, "mid-answer")

        run(go())
    assert cmd.calls == [{"command": "PING", "host": "192.168.1.124"}], "run once, never again"
    assert mod.claude_prompts == []
    assert "died reading the result" in chat_text(mod, BOX)


def test_without_a_fallback_a_down_default_reports_its_error_as_before(tmp_path, monkeypatch,
                                                                       local_mod):
    with FakeOpenAI([{"status": 500, "body": {"error": {"message": "boom"}}}], key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url, fallback=None)

        async def go():
            ask_box(mod, b, 1, "q")
            assert await answered(mod, BOX, "did not answer")

        run(go())
        assert fake.health_hits == 0, "no fallback, no pre-check: exactly the old path"
        assert len(fake.requests) == 1
    assert chat_text(mod, BOX) == (
        f"[The local model {LABEL} did not answer: HTTP 500 from {fake.url[7:]}: boom. Check "
        f"that the model server on 127.0.0.1 is up and serving {MODEL}, or use Claude.]\n")
    assert mod.claude_prompts == []


def test_a_web_chat_keeps_one_memory_across_a_fallback(tmp_path, monkeypatch, local_mod):
    """Claude, then DeepSeek failing at run time (after its hand-over), then DeepSeek
    again: each model sees every turn exactly once."""
    replies = [{"status": 502, "body": {"error": {"message": "bad gateway"}}},
               ds_answer("Third, from DeepSeek.")]
    with FakeOpenAI(replies, key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

        async def go():
            ask_web(mod, b, 1, "what is wrong with .124?", backend="claude")
            assert await answered(mod, WEB, "claude answered\n")
            ask_web(mod, b, 2, "roll it back")
            assert await until(lambda: chat_text(mod, WEB).count("claude answered") == 2
                               and not list(mod.PROCESSING.glob("*.json")))
            mod.backends.clear_probe_cache()          # the 60 s window has passed
            ask_web(mod, b, 3, "did that work?")
            assert await answered(mod, WEB, "Third, from DeepSeek.")

        run(go())
        failed, third = fake.requests
    assert [m["role"] for m in failed["messages"]] == ["system", "user", "assistant", "user"], \
        "DeepSeek got Claude's first turn handed over before it failed"
    assert [(m["role"], m["content"]) for m in third["messages"][1:]] == [
        ("user", "what is wrong with .124?"), ("assistant", "claude answered\n"),
        ("user", "roll it back"), ("assistant", "claude answered\n"),
        ("user", "did that work?")], "no turn twice, none missing"
    assert mod.claude_prompts == ["what is wrong with .124?", "roll it back"], \
        "Claude had seen turn 1 itself, so it got no recap"
    assert chat_text(mod, WEB).count("is not answering right now (HTTP 502 from") == 1
    web = outbox(mod, WEB)
    assert web[f"{WEB}-2-000001.json"]["chunks"][0].startswith(f"[{LABEL} is not answering")
    assert web[f"{WEB}-2-000001.json"]["backend"] == "claude", \
        "a RUN-TIME fallback is labelled with who answered too, not only a known-down one"
    assert "backend" not in web[f"{WEB}-3-000001.json"], "DeepSeek's own reply needs no label"


def test_a_router_without_a_registry_or_a_claude_default_never_checks(tmp_path, monkeypatch,
                                                                      local_mod):
    mod, b = make(tmp_path, monkeypatch, local_mod, refused_url())
    r = b.router
    claude = r.registry.current().get("claude")
    assert r.fallback_for(claude) is None, "Claude never falls back"
    assert r.fallback_for(None) is None
    bare = mod.BackendRouter(None, ("s", "a", "p"))
    assert bare.pick(BOX) == (None, ("s", "a", "p"), None)
    assert bare.fallback_for(r.registry.current().get("spark")) is None


def test_a_fallback_never_rewrites_a_chunk_the_local_model_already_wrote(tmp_path, monkeypatch,
                                                                         local_mod):
    """Whitespace is not an answer (so it may still fall back), but it was written as
    chunk 1: the fallback's note and answer must come after it, never over it - a
    consumer that took chunk 1 would skip a new chunk 1 as already read."""
    with FakeOpenAI([[role(), content("\n\n"), ("drop",)]], key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

        async def go():
            ask_box(mod, b, 1, "q")
            assert await answered(mod, BOX, "claude answered\n")

        run(go())
    files = outbox(mod, BOX)
    assert sorted(files) == [f"{BOX}-1-000001.json", f"{BOX}-1-000002.json",
                             f"{BOX}-1-000003.json"]
    assert files[f"{BOX}-1-000001.json"]["chunks"] == ["\n\n"]
    assert files[f"{BOX}-1-000002.json"]["chunks"][0].startswith(f"[{LABEL} is not answering")
    assert files[f"{BOX}-1-000003.json"]["chunks"] == ["claude answered\n"]


# --- a retro PC's fallback is told what the local model said (2026-12-01 review) --------

GATED_ASK = "REBOOT is gated. Shall I reboot .124? Reply yes to confirm.\n"


@pytest.mark.parametrize("how", ["known-down", "fails-at-run-time"])
def test_a_retro_pc_fallback_hands_claude_the_local_turns_and_consent_does_not_carry(
        tmp_path, monkeypatch, local_mod, how):
    """Claude's resumed session for a box held none of the turns the local default
    answered since Claude last spoke. Its last turn asked "shall I reboot .124?";
    the user declined that to DeepSeek; a later fallback "yes" then reached Claude
    ALONE - its own question, answered. Now the turns it missed come in front of
    the prompt, saying a yes there is not confirmation of a gated action."""
    replies = [ds_answer("OK, I will leave .124 alone.")]
    if how == "fails-at-run-time":
        replies.append({"status": 502, "body": {"error": {"message": "bad gateway"}}})
    with FakeOpenAI(replies, key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url,
                      claude_says=[GATED_ASK, "Not rebooting anything.\n"])
        spark = b.router.registry.current().get("spark")

        async def go():
            mod.backends.mark_unavailable(spark, "down for the test")   # 1: Claude answers
            ask_box(mod, b, 1, "reboot .124")
            assert await answered(mod, BOX, "Shall I reboot .124?")
            mod.backends.clear_probe_cache()                             # 2: DeepSeek is back
            ask_box(mod, b, 2, "no, never mind")
            assert await answered(mod, BOX, "leave .124 alone")
            if how == "known-down":                                      # 3: down again
                mod.backends.mark_unavailable(spark, "down again")
            ask_box(mod, b, 3, "yes")
            assert await answered(mod, BOX, "Not rebooting anything.")

        run(go())
    first, third = mod.claude_prompts
    assert first == "reboot .124", "nothing was missed before Claude's first turn"
    assert len(mod.sdk.ClaudeSDKClient.instances) == 1, "the same Claude session resumed"
    assert third.startswith(f"[Earlier in this chat, these turns were answered by another "
                            f"model ({LABEL}), so they are not in your own history.")
    assert "Consent does not carry across them" in third
    assert "do not take it as confirmation of a gated action (confirm=true)" in third
    assert ("User: no, never mind\n"
            f"{LABEL}: OK, I will leave .124 alone.\n\n[The user's new message:]\nyes") in third
    assert third.endswith("[The user's new message:]\nyes")
    assert "User: reboot .124" not in third, "Claude's own turn is in its session already"
    # the local model still has Claude's turn (and its own) in its history
    hist = json.loads((tmp_path / "local-state" / f"{BOX}.json").read_text())["messages"]
    assert [m["content"] for m in hist if m["role"] == "user"] == ["reboot .124",
                                                                   "no, never mind", "yes"]


def test_consecutive_fallback_turns_send_claude_the_bare_prompt(tmp_path, monkeypatch,
                                                                local_mod):
    """No local turn in between: Claude's own question IS the last turn, so the
    user's "yes" answers it - the confirm flow keeps working during an outage."""
    mod, b = make(tmp_path, monkeypatch, local_mod, refused_url(),
                  claude_says=[GATED_ASK, "Rebooting .124 now.\n"])

    async def go():
        ask_box(mod, b, 1, "reboot .124")
        assert await answered(mod, BOX, "Shall I reboot .124?")
        ask_box(mod, b, 2, "yes")
        assert await answered(mod, BOX, "Rebooting .124 now.")

    run(go())
    assert mod.claude_prompts == ["reboot .124", "yes"]


def test_a_claude_default_after_local_turns_still_gets_them(tmp_path, monkeypatch, local_mod):
    """The operator switches the default back to Claude: its first prompt for the
    box carries what the local model said meanwhile (once)."""
    with FakeOpenAI([ds_answer("All four boxes are up.")], key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

        async def go():
            ask_box(mod, b, 1, "is the fleet up?")
            assert await answered(mod, BOX, "All four boxes are up.")
            cfg = json.loads((tmp_path / "backends.json").read_text())
            cfg["default"] = "claude"
            (tmp_path / "backends.json").write_text(json.dumps(cfg))
            ask_box(mod, b, 2, "and .124?")
            assert await answered(mod, BOX, "claude answered\n")
            ask_box(mod, b, 3, "thanks")
            assert await until(lambda: chat_text(mod, BOX).count("claude answered") == 2
                               and not list(mod.PROCESSING.glob("*.json")))

        run(go())
    second, third = mod.claude_prompts
    assert second.endswith(f"User: is the fleet up?\n{LABEL}: All four boxes are up.\n\n"
                           "[The user's new message:]\nand .124?")
    assert third == "thanks", "handed over once"


def test_a_retro_pc_that_only_talks_to_claude_writes_no_hand_over(tmp_path, monkeypatch,
                                                                   local_mod):
    mod, b = make(tmp_path, monkeypatch, local_mod, refused_url(), default="claude")

    async def go():
        for seq in (1, 2):
            ask_box(mod, b, seq, f"q{seq}")
            assert await until(lambda: chat_text(mod, BOX).count("claude answered") == seq
                               and not list(mod.PROCESSING.glob("*.json")))

    run(go())
    assert mod.claude_prompts == ["q1", "q2"]
    assert not (tmp_path / "box-state").exists() and not (tmp_path / "local-state").exists()


# --- the Ollama kind falls back the same way --------------------------------------

def test_an_unreachable_ollama_default_falls_back_with_a_note(tmp_path, monkeypatch, local_mod):
    mod, b = make(tmp_path, monkeypatch, local_mod, refused_url(), kind="ollama")

    async def go():
        ask_box(mod, b, 1, "is the fleet up?")
        assert await answered(mod, BOX, "claude answered\n")

    run(go())
    assert chat_text(mod, BOX).startswith(f"[{LABEL} is not answering right now (unreachable: ")
    assert chat_text(mod, BOX).endswith(" - answering with Claude.]\nclaude answered\n")
    assert mod.claude_prompts == ["is the fleet up?"]


def test_an_ollama_502_at_run_time_falls_back_and_marks_it_down(tmp_path, monkeypatch,
                                                                local_mod):
    with FakeOllama([{"status": 502, "body": {"error": "bad gateway"}},
                     qwen_answer("never asked")]) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url, kind="ollama")

        async def go():
            ask_box(mod, b, 1, "first")
            assert await answered(mod, BOX, "claude answered\n")
            ask_box(mod, b, 2, "second")
            assert await until(lambda: chat_text(mod, BOX).count("claude answered") == 2
                               and not list(mod.PROCESSING.glob("*.json")))

        run(go())
        assert len(fake.requests) == 1, "marked down: the second prompt sent no request"
        assert fake.tag_hits == 1, "...and was not probed again inside the window"
    text = chat_text(mod, BOX)
    assert text.count(f"[{LABEL} is not answering right now (") == 2
    assert f"HTTP 502 from {fake.url[7:]}: bad gateway" in text
    assert mod.claude_prompts == ["first", "second"]


# --- a server that goes SILENT costs its timeout once (2026-12-01 review) -------------

def test_a_silent_default_costs_its_timeout_once_then_a_canary_decides(tmp_path, monkeypatch,
                                                                       local_mod, caplog):
    """llama-server answers /health and /v1/models from its HTTP thread even while
    every slot is busy (it QUEUES a request then - no 429/503) or its loop has hung,
    so the 60 s probe window handed it the next prompt, and its full timeout again,
    almost every time. Now: one timeout; then skipped for 5 minutes; then a
    1-token request must answer before it gets a prompt again."""
    replies = [hang(7.0, ds_answer("late")),        # prompt 1: silent for its whole timeout
               hang(2.0),                           # the canary after the hold: still silent
               completion(),                        # the next canary: it answers
               ds_answer("Back again.")]            # and so does the real request
    with FakeOpenAI(replies, key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)
        monkeypatch.setattr(mod.backends, "CANARY_TIMEOUT_S", 0.3)
        offset = offset_clock(monkeypatch, mod.backends)
        spark = b.router.registry.current().get("spark")
        waits = []

        async def ask(seq, until_text, count=1):
            t0 = time.monotonic()
            ask_box(mod, b, seq, f"q{seq}")
            assert await until(lambda: chat_text(mod, BOX).count(until_text) == count
                               and not list(mod.PROCESSING.glob("*.json")), 20)
            waits.append(time.monotonic() - t0)

        async def go():
            await ask(1, "claude answered", 1)
            assert mod.backends.silent_level(spark) == 1
            offset[0] += 61                      # the probe window has passed: still held
            await ask(2, "claude answered", 2)
            offset[0] += 300                     # past the hold: the canary runs - silent
            await ask(3, "claude answered", 3)
            assert mod.backends.silent_level(spark) == 2, "held again, twice as long"
            offset[0] += 500                     # inside the doubled hold (600 s)
            await ask(4, "claude answered", 4)
            offset[0] += 110                     # past it: the canary answers
            await ask(5, "Back again.")
            assert mod.backends.silent_level(spark) == 0, "a real answer clears the record"

        with caplog.at_level(logging.INFO):
            run(go(), timeout=90)
        chats = [r for r in fake.requests if not is_canary(r)]
        canaries = [r for r in fake.requests if is_canary(r)]
    assert len(chats) == 2, "the silent prompt and the last one: nothing in between"
    assert len(canaries) == 2 and canaries[0]["max_tokens"] == 1
    assert fake.health_hits == 3, "probed once at the start, then once after each hold"
    assert 5.0 <= waits[0] < 7.0, "the first prompt paid the timeout"
    assert max(waits[1:4]) < 2.0, f"nobody paid it again: {waits}"
    text = chat_text(mod, BOX)
    assert note(f"127.0.0.1:{fake.url.rsplit(':', 1)[1]} went silent for 5 s") in text
    assert "it answers its health check but not a request" in text
    assert text.endswith("Back again.")
    lines = [r.getMessage() for r in caplog.records]
    assert any("spark is not available" in l and "went silent" in l for l in lines)



# --- a key a server quotes back never reaches the chat, cut or not ---------------------

def test_a_key_echoed_in_a_broken_event_never_reaches_the_chat_or_the_journal(
        tmp_path, monkeypatch, local_mod, caplog):
    """The server's text is cut (80 characters for an event that is not JSON) - the
    key used to be scrubbed AFTER the cut, so one straddling it survived as a
    prefix no scrub recognised, inside the fallback note and the journal."""
    replies = []
    for pad in range(55, 75, 3):                 # the key straddles the cut at every offset
        replies.append([role(), ("raw", b"data: " + b"y" * pad + b" Bearer " + KEY.encode()
                                 + b"\n\n")])
    with FakeOpenAI(replies, key=KEY) as fake:
        mod, b = make(tmp_path, monkeypatch, local_mod, fake.url)

        async def go():
            for seq in range(1, len(replies) + 1):
                mod.backends.clear_probe_cache()           # not marked down: ask it again
                ask_box(mod, b, seq, f"q{seq}")
                assert await until(lambda: chat_text(mod, BOX).count("claude answered") == seq
                                   and not list(mod.PROCESSING.glob("*.json")))

        with caplog.at_level(logging.DEBUG):
            run(go())
    text = chat_text(mod, BOX)
    assert text.count("not JSON") == len(replies) and "[key]" in text
    seen = [text] + [p.read_text() for p in mod.STATUS_OUTBOX.glob("*.json")] \
        + [r.getMessage() for r in caplog.records] \
        + [p.read_text() for d in ("local-state", "box-state")
           for p in (tmp_path / d).glob("*.json")]
    assert not any(key_fragment_in(s) for s in seen)
