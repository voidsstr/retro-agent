"""A fake Ollama server for the chat brain's local-model tests (no GPU, no LAN).

    with FakeOllama([reply, reply, ...], models=["qwen3:14b"]) as fake:
        fake.url            # http://127.0.0.1:<port>
        fake.requests       # every POST body, parsed, in order
        fake.tag_hits       # how many GET /api/tags arrived

POST /api/chat answers with the next scripted reply:
    [obj, obj, ...]                 NDJSON objects, streamed in order
    [..., ("sleep", 1.5), ...]      a pause in the middle of the stream
    {"status": 404, "body": {...}}  an error reply
    callable(body) -> any of these
GET /api/tags lists `models`.

`mode` picks the framing, because a real server may use any of them:
    "chunked" (Ollama's own), "split" (every line cut across two chunks),
    "length" (Content-Length), "close" (read until the server closes).
"""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def done(content="", reason="stop", **message):
    return {"model": "qwen3:14b", "message": {"role": "assistant", "content": content, **message},
            "done": True, "done_reason": reason}


def chunk(content="", **message):
    return {"model": "qwen3:14b", "message": {"role": "assistant", "content": content, **message},
            "done": False}


def call(name, **arguments):
    """One streamed line carrying a tool call (Ollama sends arguments as an object)."""
    return chunk("", tool_calls=[{"function": {"name": name, "arguments": arguments}}])


def answer(text):
    """A whole reply: the text in two pieces, then done."""
    half = len(text) // 2
    return [chunk(text[:half]), chunk(text[half:]), done()]


class FakeOllama:
    def __init__(self, replies=(), models=("qwen3:14b",), mode="chunked"):
        self.replies = list(replies)
        self.models = list(models)
        self.mode = mode
        self.requests = []
        self.tag_hits = 0
        self.lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _send(self, status, obj):
                data = json.dumps(obj).encode()
                self.close_connection = True
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass                  # the client gave up first (a timeout)

            def do_GET(self):
                if self.path != "/api/tags":
                    return self._send(404, {"error": "not found"})
                with fake.lock:
                    fake.tag_hits += 1
                self._send(200, {"models": [{"name": m, "model": m} for m in fake.models]})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                with fake.lock:
                    fake.requests.append(body)
                    reply = fake.replies.pop(0) if fake.replies else [done("(no reply scripted)")]
                if callable(reply):
                    reply = reply(body)
                if isinstance(reply, dict):
                    return self._send(reply.get("status", 500), reply.get("body", {}))
                self._stream(reply)

            def _stream(self, items):
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                mode = fake.mode
                if mode in ("chunked", "split"):
                    self.send_header("Transfer-Encoding", "chunked")
                elif mode == "length":
                    data = b"".join(json.dumps(o).encode() + b"\n"
                                    for o in items if not isinstance(o, tuple))
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                else:
                    self.send_header("Connection", "close")
                    self.close_connection = True
                self.end_headers()
                try:
                    for item in items:
                        if isinstance(item, tuple) and item[0] == "sleep":
                            time.sleep(item[1])
                            continue
                        line = json.dumps(item).encode() + b"\n"
                        pieces = [line[:len(line) // 2], line[len(line) // 2:]] \
                            if mode == "split" else [line]
                        for piece in pieces:
                            if mode == "close":
                                self.wfile.write(piece)
                            else:
                                self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
                            self.wfile.flush()
                    if mode != "close":
                        self.wfile.write(b"0\r\n\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    pass                  # the client hung up (a cancelled prompt)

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


def refused_url():
    """http://127.0.0.1:<a port nothing listens on>."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return f"http://127.0.0.1:{port}"


class SilentServer:
    """Accepts TCP connections and never answers (a hung server)."""

    def __enter__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}"
        return self

    def __exit__(self, *exc):
        self.sock.close()
