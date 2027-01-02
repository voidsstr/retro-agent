#!/usr/bin/env python3
"""retro_ideas_http.py - serves the idea builder's web pages on the LAN, static only.

The idea builder (retro_idea_builder.py) copies a build's web folder, once its
safety review has cleared it, to ~/retro-ideas-serve/<idea label>/. This serves
that root on http://<host>:8182/, and nothing else:

  * GET and HEAD only; no CGI, no directory listings except the root's index of
    ideas, no uploads.
  * Only regular files inside the root: a symlink, a dot-path or a path that
    leaves the root is a 404 (the builder never copies links, this re-checks).
  * Every response carries a Content-Security-Policy that keeps a page on this
    host (no outside scripts, frames or form posts), plus nosniff.

    python3 scripts/retro_ideas_http.py [--root ~/retro-ideas-serve] [--port 8182]
    systemctl --user status retro-ideas-http
"""
import argparse
import html
import http.server
import os
import socketserver
from pathlib import Path
from urllib.parse import unquote, urlsplit

DEFAULT_ROOT = Path.home() / "retro-ideas-serve"
DEFAULT_PORT = 8182
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
TYPES = {".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".css": "text/css",
         ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json",
         ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8", ".svg": "image/svg+xml",
         ".csv": "text/plain; charset=utf-8", ".xml": "text/plain; charset=utf-8"}


def resolve(root, url_path):
    """URL path -> a regular file inside root, or None."""
    parts = [p for p in unquote(urlsplit(url_path).path).split("/") if p]
    if any(p.startswith(".") or "\\" in p or "\0" in p for p in parts):
        return None
    p = root.joinpath(*parts) if parts else root
    cur = root
    for part in parts:  # no link anywhere on the way
        cur = cur / part
        if cur.is_symlink():
            return None
    if p.is_dir():
        p = p / "index.html"
        if p.is_symlink():
            return None
    try:
        rp = p.resolve(strict=True)
    except OSError:
        return None
    if root != rp and root not in rp.parents:
        return None
    if not rp.is_file() or rp.suffix.lower() not in TYPES:
        return None
    return rp


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "retro-ideas-http/1"
    sys_version = ""
    root = DEFAULT_ROOT

    def _send(self, code, body, ctype, head=False):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _index(self):
        items = sorted(d.name for d in self.root.iterdir()
                       if d.is_dir() and not d.is_symlink() and not d.name.startswith(".") and (d / "index.html").is_file())
        lis = "".join(f'<li><a href="/{html.escape(n)}/">{html.escape(n)}</a></li>' for n in items) or "<li>Nothing yet.</li>"
        return (f"<!doctype html><meta charset=utf-8><title>Retro ideas</title>"
                f"<h1>Retro ideas</h1><p>Web pages the fleet's idea builder made from LAN party ideas.</p><ul>{lis}</ul>").encode()

    def do_GET(self, head=False):  # noqa: N802
        path = urlsplit(self.path).path
        if path in ("", "/"):
            return self._send(200, self._index(), TYPES[".html"], head)
        f = resolve(self.root, path)
        if f is None:
            return self._send(404, b"not found\n", TYPES[".txt"], head)
        if (self.root / path.strip("/")).is_dir() and not path.endswith("/"):
            self.send_response(301)
            self.send_header("Location", path + "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        return self._send(200, f.read_bytes(), TYPES[f.suffix.lower()], head)

    def do_HEAD(self):  # noqa: N802
        self.do_GET(head=True)

    def log_message(self, fmt, *args):  # one line per request, no query strings
        print(f"{self.address_string()} {self.command} {urlsplit(self.path).path} -> {args[1] if len(args) > 1 else ''}",
              flush=True)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--bind", default="0.0.0.0")
    a = ap.parse_args(argv)
    root = Path(a.root).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    Handler.root = root.resolve()
    with Server((a.bind, a.port), Handler) as srv:
        print(f"serving {Handler.root} on http://{a.bind}:{a.port}/", flush=True)
        srv.serve_forever()


if __name__ == "__main__":
    main()
