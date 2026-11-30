"""The chat brain's backend registry: Claude by default, local models by config.

scripts/retro_brain_backends.py decides which model answers a chat prompt, and
is imported by both the brain and the web bridge. Its first promise is the one
the owner asked for (2026-11-30): **the default is exactly today's behaviour** -
no config file means one backend, Claude, and it is the default. Its second is
that a mistake in the file can never silently send prompts somewhere else: a
broken file (bad JSON, a bad id, a default that names nothing, a URL with a
path or credentials, a setting of the wrong type) falls back to Claude only
and logs at ERROR, while keys it does not know are ignored.

The site's model picker also asks which local backends answer: GET /api/tags
with a 3 s timeout, cached for 60 s, probed in parallel - and a backend counts
as reachable only when its server answers AND lists its model.

Run: pytest tests/python/test_brain_backends.py
"""

import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from brain_test_support import REPO, SCRIPTS, load_module  # noqa: E402
from fake_ollama import FakeOllama, SilentServer, refused_url  # noqa: E402

EXAMPLE = REPO / "config" / "retro-chat-brain" / "backends.example.json"


@pytest.fixture
def B(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("RETRO_BRAIN_BACKENDS", raising=False)
    monkeypatch.delenv("RETRO_BRAIN_BACKEND", raising=False)
    mod = load_module(monkeypatch, "retro_brain_backends_t", SCRIPTS / "retro_brain_backends.py")
    mod.clear_probe_cache()
    return mod


def write(tmp_path, obj, name="backends.json"):
    p = tmp_path / name
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj))
    return p


CLAUDE = {"id": "claude", "kind": "claude", "label": "Claude"}


def ollama(bid="spark", url="http://SPARK.attlocal.net:11434", model="qwen3:14b", **kw):
    return {"id": bid, "kind": "ollama", "url": url, "model": model, **kw}


# --- the default is today's behaviour ---------------------------------------

def test_no_file_means_claude_only_exactly_as_before(B, tmp_path):
    cfg = B.load_config()
    assert cfg.backends == (B.CLAUDE,)
    assert cfg.default_id == "claude" and cfg.default is B.CLAUDE
    assert cfg.error == "" and cfg.omen_control_from_boxes is False
    assert Path(cfg.path) == tmp_path / "home" / ".config" / "retro-chat-brain" / "backends.json"
    assert B.load_backends() == ([B.CLAUDE], "claude")
    for asked in (None, "", "claude", "spark-qwen3-14b", "anything"):
        assert B.backend_for(asked) is B.CLAUDE
    assert B.describe_for_site() == [{"id": "claude", "label": "Claude", "kind": "claude",
                                      "reachable": True,
                                      "detail": "answered by the brain's Claude accounts"}]


def test_the_documented_example_parses(B):
    cfg = B.load_config(EXAMPLE)
    assert cfg.error == "", cfg.error
    assert [b.id for b in cfg.backends] == ["claude", "spark-qwen3-14b", "whitebeast-qwen3-14b"]
    assert cfg.default_id == "claude"
    spark = cfg.get("spark-qwen3-14b")
    assert (spark.kind, spark.url, spark.model, spark.server) == (
        "ollama", "http://SPARK.attlocal.net:11434", "qwen3:14b", "SPARK.attlocal.net")
    s = spark.settings
    assert (s.think, s.keep_alive, s.timeout_s, s.max_tool_rounds) == (False, "30m", 300.0, 12)
    assert s.allow_confirm is False and s.host_file_tools is False
    assert cfg.omen_control_from_boxes is False


def test_the_path_can_be_overridden(B, tmp_path, monkeypatch):
    p = write(tmp_path, {"backends": [CLAUDE, ollama()], "default": "spark"}, "elsewhere.json")
    monkeypatch.setenv("RETRO_BRAIN_BACKENDS", str(p))
    assert B.config_path() == p
    assert B.load_config().default_id == "spark"


# --- a broken file is Claude only, loudly ------------------------------------

BROKEN = {
    "not json": "{not json",
    "not an object": [],
    "empty backend list": {"backends": []},
    "bad id": {"backends": [{"id": "Bad Id", "kind": "claude"}]},
    "id too long": {"backends": [{"id": "x" * 81, "kind": "claude"}]},
    "unknown kind": {"backends": [{"id": "gpt", "kind": "openai"}]},
    "duplicate id": {"backends": [CLAUDE, dict(CLAUDE)]},
    "default names nothing": {"default": "spark", "backends": [CLAUDE]},
    "ollama without url": {"backends": [{"id": "x", "kind": "ollama", "model": "qwen3:14b"}]},
    "ollama without model": {"backends": [{"id": "x", "kind": "ollama",
                                           "url": "http://h:11434"}]},
    "url with a path": {"backends": [ollama(url="http://h:11434/api")]},
    "url with credentials": {"backends": [ollama(url="http://user:pw@h:11434")]},
    "url not http": {"backends": [ollama(url="ftp://h:11434")]},
    "url bad port": {"backends": [ollama(url="http://h:99999")]},
    "think not a bool": {"ollama": {"think": "no"}},
    "timeout zero": {"ollama": {"timeout_s": 0}},
    "rounds fractional": {"ollama": {"max_tool_rounds": 2.5}},
    "keep_alive a bool": {"ollama": {"keep_alive": True}},
    "allow_confirm a string": {"ollama": {"allow_confirm": "yes"}},
    "per-backend override wrong": {"backends": [ollama(num_ctx="big")]},
    "omen flag a string": {"omen": {"control_from_boxes": "yes"}},
    "omen not an object": {"omen": True},
}


@pytest.mark.parametrize("case", sorted(BROKEN))
def test_a_broken_file_falls_back_to_claude_and_says_why(B, tmp_path, caplog, case):
    p = write(tmp_path, BROKEN[case])
    with caplog.at_level(logging.ERROR):
        cfg = B.load_config(p)
    assert cfg.backends == (B.CLAUDE,) and cfg.default_id == "claude", case
    assert cfg.error, case
    assert any("BACKENDS CONFIG BROKEN" in r.getMessage() and r.levelno == logging.ERROR
               for r in caplog.records), case


def test_an_unreadable_file_falls_back_too(B, tmp_path):
    d = tmp_path / "backends.json"
    d.mkdir()                                     # a directory: read_text raises
    cfg = B.load_config(d)
    assert cfg.backends == (B.CLAUDE,) and cfg.error


def test_unknown_keys_are_ignored(B, tmp_path):
    p = write(tmp_path, {"_about": "notes", "theme": "dark",
                         "backends": [dict(CLAUDE, color="red"), ollama(colour="blue")],
                         "ollama": {"think": False, "temperature": 0.2},
                         "omen": {"control_from_boxes": False, "fans": 3}})
    cfg = B.load_config(p)
    assert cfg.error == "" and [b.id for b in cfg.backends] == ["claude", "spark"]


def test_ids_allow_the_documented_alphabet_only(B):
    for good in ("claude", "spark-qwen3-14b", "a:b.c_d/e-f", "x" * 80, "0"):
        assert B.ID_RE.fullmatch(good), good
    for bad in ("", "Claude", "has space", "x" * 81, "semi;colon", "ümlaut"):
        assert not B.ID_RE.fullmatch(bad), bad


def test_default_is_claude_when_present_else_the_first(B, tmp_path):
    assert B.load_config(write(tmp_path, {"backends": [ollama(), CLAUDE]})).default_id == "claude"
    only_local = write(tmp_path, {"backends": [ollama("a"), ollama("b")]}, "b.json")
    assert B.load_config(only_local).default_id == "a"


def test_settings_have_global_defaults_and_per_backend_overrides(B, tmp_path):
    p = write(tmp_path, {"backends": [CLAUDE, ollama("fast"),
                                      ollama("big", num_ctx=32768, think=True,
                                             keep_alive=600, allow_confirm=True)],
                         "ollama": {"timeout_s": 120, "max_tool_rounds": 4, "num_ctx": None}})
    cfg = B.load_config(p)
    fast, big = cfg.get("fast").settings, cfg.get("big").settings
    assert (fast.timeout_s, fast.max_tool_rounds, fast.num_ctx, fast.think) == (120.0, 4, 0, False)
    assert (big.timeout_s, big.max_tool_rounds, big.num_ctx, big.think) == (120.0, 4, 32768, True)
    assert big.keep_alive == 600 and big.allow_confirm is True and fast.allow_confirm is False
    assert cfg.get("fast").label == "qwen3:14b on SPARK.attlocal.net"


def test_omen_control_from_boxes_is_off_unless_set(B, tmp_path):
    assert B.load_config(write(tmp_path, {"omen": {}})).omen_control_from_boxes is False
    p = write(tmp_path, {"omen": {"control_from_boxes": True}}, "on.json")
    assert B.load_config(p).omen_control_from_boxes is True


# --- selection --------------------------------------------------------------

def test_selection_uses_a_configured_request_else_the_default(B, tmp_path):
    cfg = B.load_config(write(tmp_path, {"backends": [CLAUDE, ollama()]}))
    assert B.backend_for("spark", cfg).id == "spark"
    assert B.backend_for(" spark ", cfg).id == "spark"
    for asked in (None, "", "   ", "nope", 7):
        assert B.backend_for(asked, cfg).id == "claude", asked


def test_the_env_override_moves_the_default(B, tmp_path, monkeypatch, caplog):
    p = write(tmp_path, {"backends": [CLAUDE, ollama()]})
    monkeypatch.setenv("RETRO_BRAIN_BACKEND", "spark")
    assert B.load_config(p).default_id == "spark"
    monkeypatch.setenv("RETRO_BRAIN_BACKEND", "nope")
    with caplog.at_level(logging.WARNING):
        cfg = B.load_config(p)
    assert cfg.default_id == "claude" and cfg.warnings
    assert any("nope" in r.getMessage() for r in caplog.records)
    with caplog.at_level(logging.WARNING):                 # no file at all
        cfg = B.load_config(tmp_path / "absent.json")
    assert cfg.default_id == "claude" and cfg.warnings


# --- reachability for the site ----------------------------------------------

def test_reachability_needs_the_server_and_its_model(B, tmp_path):
    with FakeOllama(models=["qwen3:14b", "llama3:latest"]) as fake:
        dead = refused_url()
        cfg = B.load_config(write(tmp_path, {"backends": [
            CLAUDE,
            ollama("a", url=fake.url, model="qwen3:14b"),
            ollama("b", url=fake.url, model="gemma3:12b"),
            ollama("c", url=fake.url, model="llama3"),        # ':latest' is implied
            ollama("d", url=dead, model="qwen3:14b")]}))
        rows = {r["id"]: r for r in B.describe_for_site(cfg, timeout=2.0)}
        assert [r["id"] for r in B.describe_for_site(cfg)] == ["claude", "a", "b", "c", "d"]
        assert rows["claude"]["reachable"] is True
        assert rows["a"]["reachable"] is True and rows["a"]["detail"] == "ok"
        assert rows["b"]["reachable"] is False and "gemma3:12b is not on" in rows["b"]["detail"]
        assert rows["c"]["reachable"] is True
        assert rows["d"]["reachable"] is False and rows["d"]["detail"].startswith("unreachable")
        assert set(rows["a"]) == {"id", "label", "kind", "reachable", "detail"}
        assert fake.tag_hits == 1, "backends on one server share one probe"
        B.describe_for_site(cfg)
        assert fake.tag_hits == 1, "a probe is cached (60 s)"
        B.clear_probe_cache()
        assert B.ollama_reachable(fake.url) and B.ollama_reachable(fake.url, "qwen3:14b")
        assert not B.ollama_reachable(fake.url, "nope")
        assert fake.tag_hits == 2


def test_the_cache_expires(B, tmp_path):
    with FakeOllama() as fake:
        cfg = B.load_config(write(tmp_path, {"backends": [ollama(url=fake.url)]}))
        B.describe_for_site(cfg, ttl=0.05)
        time.sleep(0.1)
        B.describe_for_site(cfg, ttl=0.05)
        assert fake.tag_hits == 2


def test_probe_false_touches_no_network(B, tmp_path):
    with FakeOllama() as fake:
        cfg = B.load_config(write(tmp_path, {"backends": [CLAUDE, ollama(url=fake.url)]}))
        rows = B.describe_for_site(cfg, probe=False)
        assert rows[1]["reachable"] is None and fake.tag_hits == 0


def test_a_hung_server_costs_one_timeout_not_more(B, tmp_path):
    with SilentServer() as hung:
        cfg = B.load_config(write(tmp_path, {"backends": [
            ollama("a", url=hung.url), ollama("b", url=hung.url, model="qwen3:8b")]}))
        t0 = time.monotonic()
        rows = B.describe_for_site(cfg, timeout=0.3)
        assert time.monotonic() - t0 < 2.0
        assert [r["reachable"] for r in rows] == [False, False]


def test_the_async_form_does_not_block_the_loop(B, tmp_path):
    with FakeOllama() as fake:
        cfg = B.load_config(write(tmp_path, {"backends": [CLAUDE, ollama(url=fake.url)]}))
        rows = asyncio.run(B.describe_for_site_async(cfg))
        assert [r["reachable"] for r in rows] == [True, True]


# --- the registry follows the file ------------------------------------------

def test_the_registry_rereads_an_edited_file_only(B, tmp_path, caplog):
    p = write(tmp_path, {"backends": [CLAUDE, ollama()]})
    reg = B.Registry(p, check_every_s=0)
    assert reg.current().default_id == "claude"
    loads = []
    real = B.load_config
    B.load_config = lambda *a, **k: loads.append(1) or real(*a, **k)
    try:
        reg.current()
        reg.current()
        assert loads == [], "an unchanged file is not re-read"
        p.write_text(json.dumps({"default": "spark", "backends": [CLAUDE, ollama()]}))
        os.utime(p, ns=(time.time_ns(), time.time_ns() + 10**9))
        with caplog.at_level(logging.INFO):
            assert reg.current().default_id == "spark"
        assert loads == [1]
        assert any("reloaded" in r.getMessage() for r in caplog.records)
        p.unlink()
        assert reg.current().backends == (B.CLAUDE,), "a deleted file is today's default again"
    finally:
        B.load_config = real


def test_the_registry_checks_the_disk_at_most_every_few_seconds(B, tmp_path):
    p = write(tmp_path, {"backends": [CLAUDE]})
    reg = B.Registry(p, check_every_s=60)
    first = reg.current()
    p.write_text(json.dumps({"backends": [CLAUDE, ollama()], "default": "spark"}))
    assert reg.current() is first
    assert reg.reload().default_id == "spark"


# --- the LAN's DNS lists IPv6 first, and Ollama only answers on IPv4 ---------

def ipv6_first_resolver(monkeypatch, name="ollama.test"):
    """Make `name` resolve like SPARK.attlocal.net does here (2026-11-30): an
    IPv6 address that never answers (2001:db8::/32 is documentation space)
    BEFORE the IPv4 address that works."""
    import socket
    real = socket.getaddrinfo

    def fake(host, port, *args, **kwargs):
        if host != name:
            return real(host, port, *args, **kwargs)
        return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:db8::1", int(port), 0, 0)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", int(port)))]
    monkeypatch.setattr(socket, "getaddrinfo", fake)


def test_the_probe_reaches_an_ipv4_server_behind_ipv6_first_dns(B, tmp_path, monkeypatch):
    with FakeOllama() as fake:
        port = fake.url.rsplit(":", 1)[1]
        ipv6_first_resolver(monkeypatch)
        cfg = B.load_config(write(tmp_path, {"backends": [
            ollama(url=f"http://ollama.test:{port}")]}))
        t0 = time.monotonic()
        rows = B.describe_for_site(cfg, timeout=3.0)
        took = time.monotonic() - t0
    assert rows[0]["reachable"] is True, rows
    assert took < 1.0, f"took {took:.1f}s - the IPv6 address was tried first"
