"""A fake OpenAI-compatible chat-completions server for the chat brain's tests.

Shaped by a real stream from SPARK's llama-server (b12833, DeepSeek V4.1 Flash,
2026-12-01): every event is `data: {chat.completion.chunk}` and a blank line; the
first delta is {"role": "assistant", "content": null}; reasoning arrives as
delta.reasoning_content; a tool call's first fragment carries index, id, type
and name with the start of the arguments, and the arguments then come in
pieces cut anywhere (`{"`, `command":"`, `ping`, ...); the last chunk has the
finish_reason and llama-server's `timings`; then `data: [DONE]`.

    with FakeOpenAI([reply, reply, ...], key="sk-...") as fake:
        fake.url            # http://127.0.0.1:<port>
        fake.requests       # every chat POST body, parsed, in order
        fake.headers        # the headers of every chat POST (lower-case keys), in order
        fake.health_hits, fake.models_hits, fake.refused

POST /v1/chat/completions answers with the next scripted reply:
    [item, ...]                       streamed as Server-Sent Events:
        dict                            data: <json>
        "[DONE]"                        data: [DONE]
        ("raw", b"...")                 exactly these bytes (comments, CRLF, error lines)
        ("sleep", 1.5)                  a pause in the middle of the stream
        ("drop",)                       the connection is cut right here
    {"status": 503, "body": {...}, "headers": {...}}   an error reply
    {"status": 500, "raw": b"..."}    an error reply with exactly these bytes as its body
    {"json": {...}}                   one non-streamed chat.completion object (completion())
    callable(body, headers) -> any of these (hang(): silence first, as a busy or
                                      hung llama-server)
With `key` set, a request whose Authorization is not "Bearer <key>" gets
llama-server's own 401 (chat and /v1/models; /health needs no key).

GET /health -> {"status": "ok"} (health_status=503 says it is still loading,
404 that there is no such endpoint); GET /v1/models -> llama-server's list.

`mode` picks the framing: "chunked" (llama-server's), "split" (every event cut
into 5-byte pieces, so an event, a JSON value or a CRLF straddles reads),
"crlf" (CRLF line ends), "close" (no length: read until the server closes).
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "deepseek-v4.1-flash"
TIMINGS = {"cache_n": 27, "prompt_n": 309, "prompt_ms": 1924.655,
           "prompt_per_token_ms": 6.2286, "prompt_per_second": 160.548,
           "predicted_n": 251, "predicted_ms": 12729.955,
           "predicted_per_token_ms": 50.9198, "predicted_per_second": 19.6387}
UNAUTHORIZED = {"error": {"message": "Invalid API Key", "type": "authentication_error",
                          "code": 401}}


def chunk(delta=None, finish=None, **extra):
    """One chat.completion.chunk exactly as llama-server sends it."""
    obj = {"choices": [{"finish_reason": finish, "index": 0, "delta": delta or {}}],
           "created": 1796139156, "id": "chatcmpl-9Af9zLKAAvYMPzTTkkOpG9flk7CSkM0I",
           "model": MODEL, "system_fingerprint": "b12833-31b1752ed",
           "object": "chat.completion.chunk"}
    obj.update(extra)
    return obj


def role():
    return chunk({"role": "assistant", "content": None})


def reasoning(text):
    return chunk({"reasoning_content": text})


def content(text):
    return chunk({"content": text})


def finish(reason="stop"):
    return chunk({}, finish=reason, timings=dict(TIMINGS))


def fragments(name, arguments, index=0, call_id=None, cuts=None):
    """One tool call as llama-server streams it: the first fragment carries the
    id, type, name and the start of the arguments; the rest of the arguments
    follow in pieces. `arguments` is an object or a raw string (it may be
    invalid JSON on purpose); `cuts` are the offsets to cut it at."""
    text = arguments if isinstance(arguments, str) else json.dumps(arguments,
                                                                   separators=(",", ":"))
    if cuts is None:
        step = max(1, len(text) // 4)
        cuts = list(range(1, len(text), step))
    bounds = [0] + [c for c in cuts if 0 < c < len(text)] + [len(text)]
    pieces = [text[a:b] for a, b in zip(bounds, bounds[1:])] or [""]
    cid = call_id or f"call-{name}-{index}"
    out = [chunk({"tool_calls": [{"index": index, "id": cid, "type": "function",
                                  "function": {"name": name, "arguments": pieces[0]}}]})]
    out += [chunk({"tool_calls": [{"index": index, "function": {"arguments": p}}]})
            for p in pieces[1:]]
    return out


def answer(text, think="The user wants an answer. Let me write it."):
    """A whole streamed answer: role, reasoning, the text in two pieces, stop, [DONE]."""
    half = len(text) // 2
    out = [role()]
    if think:
        out += [reasoning(think[:9]), reasoning(think[9:])]
    out += [content(text[:half]), content(text[half:]), finish("stop"), "[DONE]"]
    return out


def completion(text="ok", finish_reason="length"):
    """One non-streamed chat.completion (what a 1-token canary request gets back)."""
    return {"json": {"object": "chat.completion", "model": MODEL, "id": "chatcmpl-canary",
                     "choices": [{"index": 0, "finish_reason": finish_reason,
                                  "message": {"role": "assistant", "content": text}}]}}


def hang(seconds, then=None):
    """A reply that says NOTHING for `seconds` - not even the HTTP head, as current
    llama-server does for a request waiting for a slot or stuck in a hung loop -
    and then sends `then` (if the client is still there)."""
    def reply(body, headers):
        time.sleep(seconds)
        return then if then is not None else completion()
    return reply


def is_canary(body):
    """Is this chat POST the brain's 1-token availability check?"""
    return body.get("max_tokens") == 1 and body.get("stream") is False


def tool_reply(*calls, think="I need to look that up with a tool.", text=None):
    """A streamed tool-call reply: role, reasoning, (text,) the call fragments,
    finish_reason tool_calls, [DONE]. Each of `calls` is a fragments() list."""
    out = [role()]
    if think:
        out.append(reasoning(think))
    if text:
        out.append(content(text))
    for frags in calls:
        out += frags
    return out + [finish("tool_calls"), "[DONE]"]


class FakeOpenAI:
    def __init__(self, replies=(), key=None, models=(MODEL,), mode="chunked",
                 health_status=200):
        self.replies = list(replies)
        self.key = key
        self.models = list(models)
        self.mode = mode
        self.health_status = health_status
        self.requests, self.headers = [], []
        self.health_hits = self.models_hits = self.refused = 0
        self.disconnects = 0
        self.lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _send(self, status, obj, headers=None, raw=None):
                data = raw if raw is not None else json.dumps(obj).encode()
                self.close_connection = True
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    for k, v in (headers or {}).items():
                        self.send_header(k, str(v))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    with fake.lock:
                        fake.disconnects += 1     # the client gave up first (a timeout)

            def _authorized(self):
                if fake.key is None:
                    return True
                ok = self.headers.get("Authorization") == f"Bearer {fake.key}"
                if not ok:
                    with fake.lock:
                        fake.refused += 1
                return ok

            def do_GET(self):
                if self.path == "/health":
                    with fake.lock:
                        fake.health_hits += 1
                    if fake.health_status == 200:
                        return self._send(200, {"status": "ok"})
                    if fake.health_status == 503:
                        return self._send(503, {"error": {"code": 503, "message": "Loading model",
                                                          "type": "unavailable_error"}})
                    return self._send(fake.health_status, {"error": "not found"})
                if self.path == "/v1/models":
                    with fake.lock:
                        fake.models_hits += 1
                    if not self._authorized():
                        return self._send(401, UNAUTHORIZED)
                    return self._send(200, {
                        "models": [{"name": m, "model": m, "type": "model"} for m in fake.models],
                        "object": "list",
                        "data": [{"id": m, "aliases": [m], "object": "model",
                                  "owned_by": "llamacpp"} for m in fake.models]})
                self._send(404, {"error": {"code": 404, "message": "File Not Found",
                                           "type": "not_found_error"}})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) or b"{}"
                if self.path != "/v1/chat/completions":
                    return self._send(404, {"error": {"code": 404, "message": "File Not Found",
                                                      "type": "not_found_error"}})
                body = json.loads(raw)
                headers = {k.lower(): v for k, v in self.headers.items()}
                with fake.lock:
                    fake.requests.append(body)
                    fake.headers.append(headers)
                if not self._authorized():
                    return self._send(401, UNAUTHORIZED)
                with fake.lock:
                    reply = fake.replies.pop(0) if fake.replies else answer("(no reply scripted)")
                if callable(reply):
                    reply = reply(body, headers)
                if isinstance(reply, dict) and "json" in reply:
                    return self._send(200, reply["json"])
                if isinstance(reply, dict) and "raw" in reply:
                    return self._send(reply.get("status", 500), None, raw=reply["raw"])
                if isinstance(reply, dict):
                    return self._send(reply.get("status", 500), reply.get("body", {}),
                                      reply.get("headers"))
                self._stream(reply)

            def _event(self, item):
                if item == "[DONE]":
                    text = "data: [DONE]\n\n"
                else:
                    text = "data: " + json.dumps(item, separators=(",", ":")) + "\n\n"
                if fake.mode == "crlf":
                    text = text.replace("\n", "\r\n")
                return text.encode()

            def _write(self, data):
                mode = fake.mode
                pieces = [data[i:i + 5] for i in range(0, len(data), 5)] \
                    if mode == "split" else [data]
                for piece in pieces:
                    if mode == "close":
                        self.wfile.write(piece)
                    else:
                        self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
                    self.wfile.flush()

            def _stream(self, items):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                if fake.mode == "close":
                    self.send_header("Connection", "close")
                    self.close_connection = True
                else:
                    self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                try:
                    for item in items:
                        if isinstance(item, tuple) and item[0] == "sleep":
                            time.sleep(item[1])
                            continue
                        if isinstance(item, tuple) and item[0] == "drop":
                            self.close_connection = True
                            self.wfile.flush()
                            self.connection.close()
                            return
                        data = item[1] if isinstance(item, tuple) and item[0] == "raw" \
                            else self._event(item)
                        self._write(data)
                    if fake.mode != "close":
                        self.wfile.write(b"0\r\n\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    with fake.lock:
                        fake.disconnects += 1     # the client hung up (a cancelled prompt)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
