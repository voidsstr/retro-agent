"""scripts/models/llm_chat.py - the terminal client for SPARK's llama-server.

A fake OpenAI-compatible server stands in for llama-server (no GPU, no LAN).
These pin what the CLI sends (thinking off by default, the bearer key, the
history) and that it reads a streamed answer and a refused key correctly.
"""

import importlib.util
import io
import json
import os
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "..", "scripts", "models", "llm_chat.py")
spec = importlib.util.spec_from_file_location("llm_chat", SCRIPT)
llm_chat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(llm_chat)

KEY = "test-key-123"


class FakeLlama:
    """POST /v1/chat/completions streams `reasoning` then `content` deltas."""

    def __init__(self, content="Hello there.", reasoning=""):
        self.requests, self.auth = [], []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _deny(self):
                if self.headers.get("Authorization") != "Bearer " + KEY:
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b'{"error":"bad key"}')
                    return True
                return False

            def do_GET(self):
                if self.path == "/health":
                    body = b'{"status":"ok"}'
                elif self._deny():
                    return
                else:
                    body = b'{"data":[{"id":"deepseek-v4.1-flash"}]}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                outer.auth.append(self.headers.get("Authorization"))
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append(body)
                if self._deny():
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                deltas = [{"reasoning_content": r} for r in reasoning.split("|") if r]
                deltas += [{"content": c} for c in content.split("|")]
                for d in deltas:
                    ev = {"choices": [{"delta": d}]}
                    self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                last = {"choices": [], "timings": {"predicted_per_second": 24.0, "prompt_n": 7}}
                self.wfile.write(f"data: {json.dumps(last)}\n\ndata: [DONE]\n\n".encode())

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def __enter__(self):
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.srv.shutdown()


@pytest.fixture
def keyfile(tmp_path):
    p = tmp_path / "key"
    p.write_text("# comment line\n" + KEY + "\n")
    return str(p)


def test_one_shot_streams_answer_with_fast_mode(keyfile, capsys):
    with FakeLlama("Hel|lo|.") as fake:
        rc = llm_chat.main(["--url", fake.url, "--key-file", keyfile, "--fast", "say", "hi"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Hello." in out and "24.0 tok/s" in out
    body = fake.requests[0]
    assert fake.auth == ["Bearer " + KEY]          # comment line skipped, key sent
    assert body["messages"] == [{"role": "user", "content": "say hi"}]
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["stream"] is True


def test_thinking_is_on_by_default_without_forcing_an_effort(keyfile):
    # accuracy first: the pruned model invents facts with thinking off
    with FakeLlama("ok") as fake:
        llm_chat.main(["--url", fake.url, "--key-file", keyfile, "q"])
    assert fake.requests[0]["chat_template_kwargs"] == {"enable_thinking": True}


def test_effort_is_passed_and_reasoning_is_hidden(keyfile, capsys):
    with FakeLlama("42", reasoning="let me|think") as fake:
        llm_chat.main(["--url", fake.url, "--key-file", keyfile, "--effort", "30", "q"])
    kw = fake.requests[0]["chat_template_kwargs"]
    assert kw == {"enable_thinking": True, "reasoning_effort": 30}
    out = capsys.readouterr().out
    assert "42" in out and "let me" not in out      # hidden unless --show-thinking
    assert "(thinking...)" in out


def test_show_thinking_prints_reasoning(keyfile, capsys):
    with FakeLlama("42", reasoning="let me|think") as fake:
        llm_chat.main(["--url", fake.url, "--key-file", keyfile,
                       "--show-thinking", "q"])
    assert "let methink" in capsys.readouterr().out


def test_session_keeps_history_and_system_prompt(keyfile):
    with FakeLlama("A1") as fake:
        args = llm_chat.main.__globals__["argparse"].Namespace(
            model=None, think=True, effort=None, max_tokens=None,
            system="be brief", show_thinking=False)
        s = llm_chat.Session(llm_chat.Client(fake.url, KEY), args)
        s.printer.out = io.StringIO()
        s.send("first")
        s.send("second")
    msgs = fake.requests[1]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert msgs[0]["content"] == "be brief" and msgs[2]["content"] == "A1"


def test_failed_request_does_not_leave_a_dangling_user_turn():
    with FakeLlama() as fake:
        args = llm_chat.main.__globals__["argparse"].Namespace(
            model=None, think=True, effort=None, max_tokens=None,
            system=None, show_thinking=False)
        s = llm_chat.Session(llm_chat.Client(fake.url, "wrong-key"), args)
        with pytest.raises(urllib.error.HTTPError) as e:
            s.send("hi")
    assert e.value.code == 401
    assert s.history == []


def test_health_reports_a_refused_key(capsys):
    with FakeLlama() as fake:
        rc = llm_chat.health(llm_chat.Client(fake.url, "wrong-key"))
    out = capsys.readouterr().out
    assert rc == 1 and "health ok" in out and "401" in out and "bad or missing key" in out


def test_iter_sse_ignores_noise_and_stops_at_done():
    lines = [b": keepalive", b"", b'data: {"a": 1}', b"data: not-json",
             b"data: [DONE]", b'data: {"b": 2}']
    assert list(llm_chat.iter_sse(lines)) == [{"a": 1}]


def test_load_key_prefers_explicit_file_and_skips_comments(keyfile):
    assert llm_chat.load_key(keyfile) == KEY
