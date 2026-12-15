"""Chat commands a retro PC sends (retro_chat 0.18.0+, after Claude Code's):
/btw answers beside the running request, /stop interrupts it, /new starts fresh.

User request 2026-12-15: "add the /btw functionality to the retro chat and add
other features that claude code has". Driven with the stub SDK of
test_chat_brain_resilience.py.
"""
import asyncio

from test_chat_brain_resilience import (HOST, answer, chat_text, load_brain, put_prompt,
                                        run, until)


def test_chat_command_parsing(tmp_path, monkeypatch):
    mod = load_brain(tmp_path, monkeypatch, lambda *a: [])
    assert mod.chat_command(HOST, "/btw what is SSE2?") == ("btw", "what is SSE2?")
    assert mod.chat_command(HOST, "  /STOP") == ("stop", "")
    assert mod.chat_command(HOST, "/new") == ("new", "")
    assert mod.chat_command(HOST, "/btwx no") is None
    assert mod.chat_command(HOST, "fix /btw in the code") is None
    assert mod.chat_command("web-42", "/btw hi") is None, "web chats keep their own rules"


def test_btw_answers_while_a_long_request_is_still_running(tmp_path, monkeypatch):
    release = asyncio.Event()

    async def behave(acct, prompt, client):
        if prompt == "long job":
            await release.wait()
            return answer(mod.sdk, "long job done\n")
        return answer(mod.sdk, "unexpected\n")

    mod = load_brain(tmp_path, monkeypatch, behave)
    seen = {}

    async def fake_btw(question, resume, acct):
        seen.update(q=question, resume=resume)
        return "SSE2 is a 2001 instruction set."

    async def go():
        brain = mod.Brain(mod.AccountManager(), mod.SessionStore(mod.SESSIONS_FILE),
                          mod.SessionPool())
        brain.ask_btw = fake_btw
        put_prompt(mod, 1, "long job")
        brain.dispatch()
        assert await until(lambda: brain.busy.get(HOST))
        put_prompt(mod, 2, "/btw what is SSE2?")
        brain.dispatch()
        assert await until(lambda: "[btw] SSE2 is a 2001" in chat_text(mod)), \
            "a /btw must not wait behind the running request"
        assert "long job done" not in chat_text(mod)
        assert not list(mod.QUEUED.glob("*")), "a /btw is never queued"
        release.set()
        assert await until(lambda: "long job done" in chat_text(mod))

    run(go())
    assert seen["q"] == "what is SSE2?"


def test_btw_options_fork_the_session_and_carry_no_tools(tmp_path, monkeypatch):
    mod = load_brain(tmp_path, monkeypatch, lambda *a: [])
    o = mod.btw_options("sid-9")
    assert o.resume == "sid-9" and o.fork_session is True, \
        "forked: the side question must never enter the box's own session"
    assert o.tools == [] and o.allowed_tools == [] and o.max_turns == 1
    assert not hasattr(mod.btw_options(None), "resume")


def test_stop_interrupts_the_running_request_and_the_queue_continues(tmp_path, monkeypatch):
    async def behave(acct, prompt, client):
        if prompt == "forever":
            await asyncio.sleep(3600)
        return answer(mod.sdk, f"re: {prompt}\n")

    mod = load_brain(tmp_path, monkeypatch, behave)

    async def go():
        brain = mod.Brain(mod.AccountManager(), mod.SessionStore(mod.SESSIONS_FILE),
                          mod.SessionPool())
        put_prompt(mod, 1, "forever")
        put_prompt(mod, 2, "next one")
        brain.dispatch()
        assert await until(lambda: HOST in brain.current)
        put_prompt(mod, 3, "/stop")
        brain.dispatch()
        assert await until(lambda: "[Stopped." in chat_text(mod))
        assert await until(lambda: "re: next one" in chat_text(mod)), \
            "the worker must survive a /stop and run what was queued"
        assert not list(mod.PROCESSING.glob("*")), "a stopped prompt is not replayed"
        put_prompt(mod, 4, "/stop")
        brain.dispatch()
        assert await until(lambda: "Nothing is running" in chat_text(mod))

    run(go())


def test_new_forgets_the_session_in_order(tmp_path, monkeypatch):
    async def behave(acct, prompt, client):
        return answer(mod.sdk, f"re: {prompt}\n", sid="sid-old")

    mod = load_brain(tmp_path, monkeypatch, behave)

    async def go():
        sessions = mod.SessionStore(mod.SESSIONS_FILE)
        brain = mod.Brain(mod.AccountManager(), sessions, mod.SessionPool())
        put_prompt(mod, 1, "hello")
        put_prompt(mod, 2, "/new")
        brain.dispatch()
        assert await until(lambda: "New conversation" in chat_text(mod))
        return sessions

    sessions = run(go())
    assert sessions.get(HOST) is None
    assert mod.SessionStore(mod.SESSIONS_FILE).get(HOST) is None, "forgotten on disk too"
    assert chat_text(mod).index("re: hello") < chat_text(mod).index("New conversation")
