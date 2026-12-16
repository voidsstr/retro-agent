"""knowledge/sources/digest.py: machine summaries of chats that went quiet
(scripts/knowledge/DESIGN.md §6.1.6), against a stub model server on
loopback. What must hold: a summary is stored untrusted, never injected and
labelled unverified; nothing is sent while the brain is answering or the
server is busy; a chat only admins may see never goes to a LAN server in
clear; the bearer key reaches the server and nothing else; no proxy and no
redirect can carry the request off the LAN.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import ctx as kctx  # noqa: E402
from knowledge.sources import chat, digest  # noqa: E402

KEY = "stub-bearer-" + "Kq7Zp2Xw9Lm4"
GH_TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
SUMMARY = "- the user asked whether the CS server was up\n- the model reported it running on 27015"


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))


class Stub:
    """/health, /slots and /v1/chat/completions, recording every request."""

    def __init__(self):
        self.requests: list[tuple] = []
        self.health = 200
        self.slots: tuple = (200, [{"id": 0, "is_processing": False}])
        self.completion: tuple = (200, {"choices": [{"message": {"role": "assistant", "content": SUMMARY}}]})
        self.location: str | None = None
        self.url = ""

    def posts(self):
        return [r for r in self.requests if r[0] == "POST"]

    def handler(self):
        stub = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                if stub.location and 300 <= code < 400:
                    self.send_header("Location", stub.location)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                stub.requests.append(("GET", self.path, dict(self.headers), None))
                if self.path == "/health":
                    self._send(stub.health, {"status": "ok"})
                elif self.path == "/slots":
                    self._send(*stub.slots)
                else:
                    self._send(404, {})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                stub.requests.append(("POST", self.path, dict(self.headers), json.loads(self.rfile.read(n))))
                self._send(*stub.completion)
        return H


def _serve():
    s = Stub()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), s.handler())
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    s.url = f"http://127.0.0.1:{srv.server_address[1]}"
    return s, srv


@pytest.fixture
def stub():
    s, srv = _serve()
    yield s
    srv.shutdown()
    srv.server_close()


def mkctx(tmp_path, url, web_chats="all", **digest_over):
    tmp_path.mkdir(parents=True, exist_ok=True)
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    kf = tmp_path / "spark.key"
    kf.write_text(KEY + "\n")
    bf = tmp_path / "backends.json"
    bf.write_text(json.dumps({"default": "spark-deepseek", "backends": [
        {"id": "spark-deepseek", "kind": "openai", "url": url, "model": "test-model", "key_file": str(kf)},
        {"id": "claude", "kind": "claude"}], "openai": {"max_tokens": 777}}))
    cfg["redact"]["backends_file"] = str(bf)
    cfg["visibility"]["web_chats"] = web_chats
    cfg["digest"].update(digest_over)
    return kctx.Ctx.make_for_tests(tmp_path / "home", cfg)


def add_turns(ctx, key="192.168.1.110", n=3, start=None, gap=60):
    start = time.time() - 4000 if start is None else start
    for i in range(n):
        r = chat.ingest_turn(ctx, chat.Turn(key=key, prompt=f"question {i} about the cs server",
                                            answer=f"answer {i}", seq=100 + i, ts=start + i * gap,
                                            answered_by="Claude", backend="claude", outcome="ok"))
        assert r.status == "created"
    return [start + i * gap for i in range(n)]


def digests(ctx):
    return sorted(ctx.memory.refs("digest:"))


def all_text(db_path) -> str:
    con = sqlite3.connect(db_path)
    out = []
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        if t.startswith("chunks_fts_"):
            continue
        for row in con.execute(f"SELECT * FROM {t}"):
            out.extend(str(v) for v in row if v is not None and not isinstance(v, bytes))
    con.close()
    return "\n".join(out)


def test_a_quiet_chat_is_summarized_into_an_untrusted_never_injected_doc(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url)
    ts = add_turns(ctx)
    out = digest.run(ctx)
    assert out["digested"] == 1 and out["errors"] == []
    [post] = stub.posts()
    assert post[1] == "/v1/chat/completions" and post[2]["Authorization"] == f"Bearer {KEY}"
    body = post[3]
    assert body["model"] == "test-model" and body["max_tokens"] == 777 and body["stream"] is False
    assert body["reasoning_effort"] == "low"            # a reasoning model must leave room to answer
    assert body["messages"][0]["content"] == digest.SYSTEM_PROMPT
    assert "USER: question 0 about the cs server\nASSISTANT: answer 0" in body["messages"][1]["content"]
    [ref] = digests(ctx)
    assert ref == f"digest:192.168.1.110:{int(ts[0] * 1000)}-{int(ts[-1] * 1000)}"
    d = ctx.memory.doc(ref, unfiltered=True)
    assert d["trusted"] == 0 and d["inject"] == 0 and d["wclass"] == "digest" and d["visibility"] == "all"
    assert d["title"].startswith("Machine summary of .110 chat ") and d["title"].endswith(" - unverified")
    assert "the model reported it running on 27015" in d["text"]
    assert d["meta"]["turns"] == [f"chat:192.168.1.110:{100 + i}" for i in range(3)]
    again = digest.run(ctx)                              # nothing new: no candidate, no request
    assert again["candidates"] == 0 and len(stub.requests) == 3


def test_an_active_chat_waits_and_a_session_end_releases_it(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url)
    ts = add_turns(ctx, start=time.time() - 200)
    assert digest.run(ctx)["candidates"] == 0 and stub.requests == []
    ctx.session_end("192.168.1.110", ts[-1] + 5, "new")
    assert digest.run(ctx)["digested"] == 1


def test_one_turn_is_not_enough_and_costs_the_server_nothing(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx, n=1)
    out = digest.run(ctx)
    assert out["candidates"] == 0 and stub.requests == []


def test_unattributed_buckets_are_never_summarized(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx, key="unknown")
    add_turns(ctx, key="web-unknown")
    assert digest.run(ctx)["candidates"] == 0 and stub.requests == []


def test_a_long_chat_is_digested_in_consecutive_windows(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url, input_chars=160)
    ts = add_turns(ctx, n=5)
    digest.run(ctx)
    digest.run(ctx)
    assert digest.run(ctx)["candidates"] == 0            # one turn left over: below min_turns
    ms = [int(t * 1000) for t in ts]
    assert digests(ctx) == sorted([f"digest:192.168.1.110:{ms[0]}-{ms[1]}",
                                   f"digest:192.168.1.110:{ms[2]}-{ms[3]}"])


def test_nothing_is_sent_while_the_brain_is_answering(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx)
    busy = tmp_path / "chat" / "inbox" / "processing"
    busy.mkdir(parents=True)
    (busy / "192.168.1.110-0001.json").write_text("{}")
    out = digest.run(ctx)
    assert out.get("busy") == 1 and stub.requests == []
    assert ctx.state["keys"]["192.168.1.110"].get("fails", 0) == 0   # waiting is not a failure


@pytest.mark.parametrize("health,slots,sent", [
    (503, (200, []), False),
    (200, (200, [{"id": 0, "is_processing": True}]), False),
    (200, (404, {}), True),                              # a server without /slots: check skipped
])
def test_an_unhealthy_or_busy_server_is_left_alone(tmp_path, stub, health, slots, sent):
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx)
    stub.health, stub.slots = health, slots
    out = digest.run(ctx)
    assert bool(stub.posts()) is sent and out["digested"] == int(sent)
    if not sent:
        assert out.get("unavailable") == 1 and ctx.state["keys"]["192.168.1.110"].get("fails", 0) == 0


def test_a_failure_backs_the_key_off_doubling_to_a_day(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx)
    stub.completion = (500, {"error": "boom"})
    now = time.time()
    assert digest.run(ctx, now=now)["errors"] == ["digest:HTTP500"]
    st = ctx.state["keys"]["192.168.1.110"]
    assert st["fails"] == 1 and st["retry_at"] == pytest.approx(now + 3600) and st["reason"] == "HTTP500"
    assert digest.run(ctx, now=now + 100)["candidates"] == 0
    digest.run(ctx, now=now + 3601)
    assert st["fails"] == 2 and st["retry_at"] == pytest.approx(now + 3601 + 7200)
    delays = []
    for _ in range(6):
        t = st["retry_at"] + 1
        digest.run(ctx, now=t)
        delays.append(st["retry_at"] - t)
    assert delays == pytest.approx([14400, 28800, 57600, 86400, 86400, 86400])   # capped at a day
    stub.completion = (200, {"choices": [{"message": {"content": SUMMARY}}]})
    assert digest.run(ctx, now=st["retry_at"] + 1)["digested"] == 1
    assert st["fails"] == 0 and st["retry_at"] == 0


def test_an_empty_answer_is_a_failure_not_an_empty_digest(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx)
    stub.completion = (200, {"choices": [{"message": {"content": "", "reasoning_content": "thinking..."}}]})
    assert digest.run(ctx)["errors"] == ["digest:EmptySummary"] and digests(ctx) == []


def test_a_reply_cut_off_while_reasoning_says_so(tmp_path, stub):
    """SPARK, 2026-12-16: a 20,615-char chat spent all 4,096 tokens reasoning
    and answered 200 with no content - three keys backed off as EmptySummary."""
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx)
    stub.completion = (200, {"choices": [{"finish_reason": "length",
                                          "message": {"content": "", "reasoning_content": "x" * 500}}]})
    now = time.time()
    assert digest.run(ctx, now=now)["errors"] == ["digest:CutOffBeforeSummary"] and digests(ctx) == []
    st = ctx.state["keys"]["192.168.1.110"]
    assert st["reason"] == "CutOffBeforeSummary" and st["retry_at"] == pytest.approx(now + 3600)


@pytest.mark.parametrize("effort", ["", "  ", None, False, 0])
def test_reasoning_effort_can_be_left_out(tmp_path, stub, effort):
    ctx = mkctx(tmp_path, stub.url, reasoning_effort=effort)
    add_turns(ctx)
    assert digest.run(ctx)["digested"] == 1
    [post] = stub.posts()
    assert "reasoning_effort" not in post[3]


def test_reasoning_effort_is_passed_as_configured(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url, reasoning_effort=" medium ")
    add_turns(ctx)
    assert digest.run(ctx)["digested"] == 1
    assert stub.posts()[0][3]["reasoning_effort"] == "medium"


def test_a_backend_off_the_lan_is_refused_before_anything_is_sent(tmp_path, stub):
    ctx = mkctx(tmp_path, "http://203.0.113.5:9931")     # TEST-NET-3: routable nowhere
    add_turns(ctx)
    assert digest.run(ctx)["errors"] == ["digest:BackendNotPrivate"]


def test_an_admin_only_chat_is_not_sent_to_a_lan_server_in_clear(tmp_path, stub, monkeypatch):
    ctx = mkctx(tmp_path, stub.url, web_chats="admin")
    add_turns(ctx, key="web-17")
    monkeypatch.setattr(digest, "_private_or_loopback", lambda host: (True, False))   # "a LAN host"
    out = digest.run(ctx)
    assert out["skipped"] == 1 and stub.posts() == [] and digests(ctx) == []
    assert digest.run(ctx)["candidates"] == 0            # decided once, not retried every pass


def test_an_admin_only_chat_over_loopback_keeps_its_visibility(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url, web_chats="admin")
    add_turns(ctx, key="web-17")
    assert digest.run(ctx)["digested"] == 1
    [ref] = digests(ctx)
    d = ctx.memory.doc(ref, unfiltered=True)
    assert d["visibility"] == "admin" and d["title"].startswith("Machine summary of web chat 17 ")
    assert ctx.memory.doc(ref, audience="all") is None


def test_the_summary_is_cleaned_and_redacted(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx)
    stub.completion = (200, {"choices": [{"message": {"content":
                       "- the model reported a token " + GH_TOKEN + "\n\n\n- café — done\x07"}}]})
    digest.run(ctx)
    [ref] = digests(ctx)
    text = ctx.memory.doc(ref, unfiltered=True)["text"]
    assert GH_TOKEN not in text and "<redacted:" in text
    assert all(ch == "\n" or 32 <= ord(ch) < 127 for ch in text) and "\n\n" not in text


def test_no_proxy_and_no_redirect_can_take_the_request_off_the_lan(tmp_path, stub, monkeypatch):
    for v in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY"):
        monkeypatch.setenv(v, "http://127.0.0.1:9")    # nothing listens there
    for v in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(v, raising=False)
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx)
    assert digest.run(ctx)["digested"] == 1              # straight to the stub, proxy ignored
    other, srv = _serve()
    try:
        ctx2 = mkctx(tmp_path / "2", stub.url)
        add_turns(ctx2)
        stub.completion = (302, {})                    # urllib follows a POST's 302 as a GET, headers and all
        stub.location = other.url + "/v1/chat/completions"
        assert digest.run(ctx2)["errors"] == ["digest:HTTP302"]
        assert other.requests == []                     # the key and the chat never went there
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_key_is_sent_to_the_server_and_written_nowhere_else(tmp_path, stub, caplog):
    caplog.set_level(logging.DEBUG)
    ctx = mkctx(tmp_path, stub.url)
    add_turns(ctx)
    stub.completion = (500, {})
    out1 = digest.run(ctx)
    stub.completion = (200, {"choices": [{"message": {"content": SUMMARY}}]})
    out2 = digest.run(ctx, now=time.time() + 4000)
    assert out2["digested"] == 1
    for blob in (caplog.text, json.dumps(out1), json.dumps(out2), json.dumps(ctx.state),
                 all_text(tmp_path / "home" / "memory.db")):
        assert KEY not in blob


def test_disabled_and_paused(tmp_path, stub):
    ctx = mkctx(tmp_path, stub.url, enabled=False)
    add_turns(ctx)
    assert digest.run(ctx).get("disabled") == 1
    ctx2 = kctx.Ctx.make_for_tests(tmp_path / "home2", ctx.cfg, pause_check=lambda: "secrets_env")
    ctx2.cfg["digest"]["enabled"] = True
    assert digest.run(ctx2).get("paused") == 1 and stub.requests == []
