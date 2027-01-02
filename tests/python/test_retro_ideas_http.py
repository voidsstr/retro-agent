"""scripts/retro_ideas_http.py: the idea builder's LAN web pages, static only.

Run: pytest tests/python/test_retro_ideas_http.py
"""
import importlib.util
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("retro_ideas_http", ROOT / "scripts" / "retro_ideas_http.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)


def tree(tmp_path):
    root = tmp_path / "serve"
    (root / "idea-1-x").mkdir(parents=True)
    (root / "idea-1-x" / "index.html").write_text("<h1>x</h1>")
    (root / "idea-1-x" / "app.py").write_text("print(1)")
    (root / "idea-1-x" / ".secret.html").write_text("no")
    (tmp_path / "outside.html").write_text("no")
    (root / "idea-1-x" / "link.html").symlink_to(tmp_path / "outside.html")
    (root / "linkdir").symlink_to(tmp_path)
    return root.resolve()


def test_only_plain_static_files_inside_the_root_resolve(tmp_path):
    root = tree(tmp_path)
    assert h.resolve(root, "/idea-1-x/") == root / "idea-1-x" / "index.html"
    assert h.resolve(root, "/idea-1-x/index.html") == root / "idea-1-x" / "index.html"
    for bad in ["/idea-1-x/app.py", "/idea-1-x/.secret.html", "/idea-1-x/link.html", "/linkdir/outside.html",
                "/../outside.html", "/idea-1-x/%2e%2e/%2e%2e/outside.html", "/idea-1-x/..%5c..%5coutside.html", "/nope/"]:
        assert h.resolve(root, bad) is None, bad


def test_the_server_answers_with_a_csp_and_404s_the_rest(tmp_path):
    root = tree(tmp_path)
    h.Handler.root = root
    srv = h.Server(("127.0.0.1", 0), h.Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        r = urllib.request.urlopen(base + "/idea-1-x/")
        assert r.read() == b"<h1>x</h1>"
        assert "default-src 'self'" in r.headers["Content-Security-Policy"]
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert b"idea-1-x" in urllib.request.urlopen(base + "/").read()
        for bad in ["/idea-1-x/app.py", "/idea-1-x/link.html"]:
            try:
                urllib.request.urlopen(base + bad)
                raise AssertionError(bad)
            except urllib.error.HTTPError as e:
                assert e.code == 404
        req = urllib.request.Request(base + "/idea-1-x/", method="POST", data=b"x")
        try:
            urllib.request.urlopen(req)
            raise AssertionError("POST")
        except urllib.error.HTTPError as e:
            assert e.code == 501
    finally:
        srv.shutdown()
        srv.server_close()
