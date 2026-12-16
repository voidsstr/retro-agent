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

Kind "openai" (2026-12-01, DeepSeek on SPARK): an OpenAI-compatible server,
reachable when its key file is usable (0600, present), GET /health answers and
GET /v1/models accepts the key AND lists the model - cached the same way. The
key file is read when asked, never at config load, and a bad one makes that
backend unavailable, never the file broken. "fallback" names the backend that
answers when a local one cannot: it must be a configured Claude backend - one
naming nothing or a local model is a warning and no fallback, never a chain.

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
from fake_openai import FakeOpenAI  # noqa: E402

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
    """The example is the site's three groups (2026-12-01): SPARK | RTX 5090 (its
    Ollama's models, live) | Claude - see test_brain_model_groups.py."""
    cfg = B.load_config(EXAMPLE)
    assert cfg.error == "" and cfg.warnings == (), (cfg.error, cfg.warnings)
    assert [b.id for b in cfg.backends] == ["spark-deepseek", "claude"]
    assert [e.id for e in cfg.all_entries] == ["spark-deepseek", "rtx5090", "claude"]
    assert [(e.group_id, e.group_name) for e in cfg.all_entries] == [
        ("spark", "SPARK"), ("rtx5090", "RTX 5090"), ("claude", "Claude")]
    gpu = cfg.auto_entry("rtx5090")
    # include orders the rows: retro_chat's "RTX 5090" pick is the first listed
    # model, the one the site agents keep loaded (2026-12-02)
    assert (gpu.url, gpu.max_models, gpu.include, gpu.exclude) == (
        "http://127.0.0.1:11434", 30, ("qwen3.8:27b", "qwen3:14b", "*"), ())
    assert gpu.settings.num_ctx == 0, "num_ctx null: the server's own context, no reload"
    w = gpu.settings
    assert (w.think, w.keep_alive, w.timeout_s, w.max_tool_rounds) == (False, "30m", 300.0, 12)
    assert w.allow_confirm is False and w.host_file_tools is False
    assert cfg.default_id == "spark-deepseek" and cfg.fallback_id == "claude"
    spark = cfg.get("spark-deepseek")
    assert (spark.kind, spark.url, spark.model, spark.server, spark.label) == (
        "openai", "http://SPARK.attlocal.net:9931", "deepseek-v4.1-flash", "SPARK.attlocal.net",
        "DeepSeek V4.1 Flash on SPARK")
    assert spark.key_file == str(Path.home() / ".config" / "retro-chat-brain" / "spark-llm.key")
    s = spark.settings
    assert (s.timeout_s, s.max_tool_rounds, s.max_tokens, s.context_tokens) == (300.0, 12, 4096,
                                                                               16384)
    assert s.allow_confirm is False and s.host_file_tools is False
    assert cfg.fallback_for(spark).id == "claude"
    assert cfg.fallback_for(gpu.backend_for("qwen3:14b")).id == "claude"
    assert cfg.omen_control_from_boxes is False
    assert cfg.knowledge_capture is True and cfg.knowledge_inject is True
    assert "spark-qwen3-14b" not in EXAMPLE.read_text(), "SPARK no longer runs Ollama"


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
    "unknown kind": {"backends": [{"id": "gpt", "kind": "gpt"}]},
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
    "knowledge not an object": {"knowledge": "off"},
    "knowledge capture a string": {"knowledge": {"capture": "no"}},
    "knowledge inject a number": {"knowledge": {"inject": 0}},
    "openai without model": {"backends": [{"id": "x", "kind": "openai",
                                           "url": "http://h:9931"}]},
    "openai without url": {"backends": [{"id": "x", "kind": "openai", "model": "m"}]},
    "openai url with a path": {"backends": [{"id": "x", "kind": "openai", "model": "m",
                                             "url": "http://h:9931/v1"}]},
    "openai url with credentials": {"backends": [{"id": "x", "kind": "openai", "model": "m",
                                                  "url": "http://k:secret@h:9931"}]},
    "openai key_file relative": {"backends": [{"id": "x", "kind": "openai", "model": "m",
                                               "url": "http://h:9931", "key_file": "spark.key"}]},
    "openai key_file not a string": {"backends": [{"id": "x", "kind": "openai", "model": "m",
                                                   "url": "http://h:9931", "key_file": 5}]},
    "openai max_tokens a string": {"openai": {"max_tokens": "lots"}},
    "openai context too small": {"openai": {"context_tokens": 100}},
    "openai allow_confirm a string": {"backends": [{"id": "x", "kind": "openai", "model": "m",
                                                    "url": "http://h:9931",
                                                    "allow_confirm": "yes"}]},
    "openai not an object": {"openai": []},
    "fallback not a string": {"backends": [CLAUDE], "fallback": True},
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


def test_shared_memory_is_on_unless_switched_off(B, tmp_path):
    """scripts/knowledge/DESIGN.md §3.3: absent = capture and inject on; each
    switch alone; a broken file falls back with memory ON (the env switch
    RETRO_BRAIN_KNOWLEDGE=0 is the one that always turns it off)."""
    cfg = B.load_config()
    assert (cfg.knowledge_capture, cfg.knowledge_inject) == (True, True)
    assert B.load_config(write(tmp_path, {"knowledge": {}})).knowledge_capture is True
    cfg = B.load_config(write(tmp_path, {"knowledge": {"capture": False}}, "c.json"))
    assert (cfg.knowledge_capture, cfg.knowledge_inject, cfg.error) == (False, True, "")
    cfg = B.load_config(write(tmp_path, {"knowledge": {"inject": False, "extra": 1}}, "i.json"))
    assert (cfg.knowledge_capture, cfg.knowledge_inject, cfg.error) == (True, False, "")
    cfg = B.load_config(write(tmp_path, {"knowledge": {"capture": "off"}}, "bad.json"))
    assert cfg.error and (cfg.knowledge_capture, cfg.knowledge_inject) == (True, True)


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


def test_a_request_names_a_backend_in_any_case_and_every_id_stays_lower_case(B, tmp_path):
    """Every id is lower case - a configured one by ID_RE (an upper-case one breaks
    the file), an auto entry's model by row_id - so a REQUEST is compared with its
    ASCII letters lower-cased (fold_id): "SPARK" is spark. Nothing but ASCII folds,
    so a request no client can send (U+212A KELVIN SIGN, which str.lower() turns
    into "k") names nothing."""
    cfg = B.load_config(write(tmp_path, {"backends": [CLAUDE, ollama()]}))
    for asked in ("spark", "SPARK", " Spark ", "sPaRk"):
        assert B.backend_for(asked, cfg).id == "spark", asked
        assert cfg.resolve(asked).backend is cfg.get("spark"), asked
    assert cfg.get("CLAUDE") is cfg.get("claude") is cfg.select("Claude")
    assert cfg.get(None) is None and cfg.get(7) is None and cfg.get("sparkK") is None
    assert B.fold_id("RTX5090:Qwen3:4B-Q4_K_M") == "rtx5090:qwen3:4b-q4_k_m"
    for odd in ("K", "İ", "Ümlaut"):
        assert B.fold_id(odd) == odd and len(B.fold_id(odd)) == len(odd), odd
    with pytest.raises(B.ConfigError):
        B.parse_config({"backends": [CLAUDE, ollama("Spark")]})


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


def test_default_fallback_and_the_env_override_name_a_backend_in_any_case(B, tmp_path,
                                                                         monkeypatch, caplog):
    """A REFERENCE to an id - "default", "fallback", RETRO_BRAIN_BACKEND - is matched
    case aside like a request (fold_id), and what is kept is the id itself. Until
    2026-12-15 "default": "SPARK" broke the whole file (Claude only),
    "fallback": "Claude" meant no fallback, and RETRO_BRAIN_BACKEND=SPARK logged
    "names no configured backend" - while a request for "SPARK" reached spark."""
    cfg = B.load_config(write(tmp_path, {"default": "SPARK", "fallback": " Claude ",
                                         "backends": [CLAUDE, ollama()]}))
    assert cfg.error == "" and cfg.warnings == (), (cfg.error, cfg.warnings)
    assert cfg.default_id == "spark" and cfg.default is cfg.get("spark")
    assert cfg.fallback_id == "claude" and cfg.fallback is cfg.get("claude")
    assert cfg.fallback_for(cfg.get("spark")).id == "claude"
    assert "spark [ollama qwen3:14b @ http://SPARK.attlocal.net:11434] (default)" in cfg.summary()
    assert cfg.summary().endswith("falls back to claude")
    plain = write(tmp_path, {"backends": [CLAUDE, ollama()]}, "plain.json")
    for override in ("SPARK", " Spark "):
        monkeypatch.setenv("RETRO_BRAIN_BACKEND", override)
        cfg = B.load_config(plain)
        assert cfg.default_id == "spark" and cfg.warnings == (), override
    monkeypatch.setenv("RETRO_BRAIN_BACKEND", "Claude")
    with caplog.at_level(logging.WARNING):
        cfg = B.load_config(tmp_path / "absent.json")            # no file: Claude only
    assert cfg.default_id == "claude" and cfg.warnings == ()
    assert not any("names no configured backend" in r.getMessage() for r in caplog.records)
    for broken in ({"default": "SPARKY", "backends": [CLAUDE, ollama()]},
                   {"default": "RTX5090", "backends": [CLAUDE, {"id": "rtx5090", "kind": "ollama",
                                                               "url": "http://h:1",
                                                               "models": "auto",
                                                               "group": "rtx5090"}]}):
        with pytest.raises(B.ConfigError):
            B.parse_config(broken, env={})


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


# --- kind "openai" (2026-12-01: DeepSeek on SPARK's llama-server) ------------------

KEY = "sk-spark-TESTKEY-77aa01"


def openai(bid="spark-ds", url="http://SPARK.attlocal.net:9931", model="deepseek-v4.1-flash",
           **kw):
    return {"id": bid, "kind": "openai", "url": url, "model": model, **kw}


def keyfile(tmp_path, key=KEY, mode=0o600, name="spark.key"):
    p = tmp_path / name
    p.write_text(key + "\n")
    os.chmod(p, mode)
    return p


def test_an_openai_backend_parses_with_its_own_settings(B, tmp_path, monkeypatch):
    p = write(tmp_path, {"default": "spark-ds", "backends": [
        CLAUDE,
        openai(key_file="~/.config/retro-chat-brain/spark-llm.key", max_tokens=2048),
        openai("open", url="https://lmstudio.lan:1234/", model="qwen/qwen3-14b", max_tokens=None)],
        "openai": {"timeout_s": 600, "context_tokens": 32768, "max_tool_rounds": 6}})
    cfg = B.load_config(p)
    assert cfg.error == "", cfg.error
    ds, op = cfg.get("spark-ds"), cfg.get("open")
    assert ds.kind == "openai" and ds.is_local and not cfg.get("claude").is_local
    assert ds.key_file == str(tmp_path / "home" / ".config" / "retro-chat-brain" / "spark-llm.key"), \
        "~ is expanded, the file is NOT read at load"
    assert (ds.settings.timeout_s, ds.settings.max_tool_rounds, ds.settings.max_tokens,
            ds.settings.context_tokens) == (600.0, 6, 2048, 32768)
    assert op.url == "https://lmstudio.lan:1234" and op.key_file == "" and op.settings.max_tokens == 0
    assert ds.settings.allow_confirm is False and ds.settings.host_file_tools is False
    assert op.label == "qwen/qwen3-14b on lmstudio.lan"
    assert "openai deepseek-v4.1-flash @ http://SPARK.attlocal.net:9931" in cfg.summary()
    assert cfg.ollama == B.DEFAULT_OLLAMA, "the ollama block is untouched by an openai one"


@pytest.mark.parametrize("mode,why", [(0o644, "open to other users (mode 644)"),
                                      (0o640, "open to other users (mode 640)"),
                                      (0o604, "open to other users (mode 604)")])
def test_a_loose_key_file_makes_the_backend_unavailable_not_the_file_broken(B, tmp_path, mode,
                                                                         why):
    kf = keyfile(tmp_path, mode=mode)
    cfg = B.load_config(write(tmp_path, {"backends": [CLAUDE, openai(key_file=str(kf))]}))
    assert cfg.error == "", "a key file problem never breaks the config"
    ok, detail = B.backend_available(cfg.get("spark-ds"))
    assert ok is False and why in detail and f"chmod 600 {kf}" in detail
    assert KEY not in detail
    row = B.describe_for_site(cfg)[1]
    assert row["reachable"] is False and why in row["detail"]


def test_read_key_file_says_what_is_wrong_and_never_quotes_the_key(B, tmp_path):
    assert B.read_key_file("") == ("", "")
    good = keyfile(tmp_path)
    assert B.read_key_file(str(good)) == (KEY, "")
    missing, _ = str(tmp_path / "nope.key"), None
    cases = {missing: "does not exist"}
    two = keyfile(tmp_path, "line-one\nline-two", name="two.key")
    cases[str(two)] = "single-line key"
    spaced = keyfile(tmp_path, "has a space", name="space.key")
    cases[str(spaced)] = "single-line key"
    empty = keyfile(tmp_path, "", name="empty.key")
    cases[str(empty)] = "is empty"
    d = tmp_path / "dir.key"
    d.mkdir()
    cases[str(d)] = "not a regular file"
    for path, why in cases.items():
        key, problem = B.read_key_file(path)
        assert key == "" and why in problem, (path, problem)
        assert "line-one" not in problem and "has a space" not in problem


def test_the_key_file_is_read_when_asked_not_at_load(B, tmp_path):
    kf = tmp_path / "later.key"
    cfg = B.load_config(write(tmp_path, {"backends": [CLAUDE, openai(key_file=str(kf))]}))
    b = cfg.get("spark-ds")
    assert b.load_key() == ("", f"the key file {kf} does not exist")
    keyfile(tmp_path, name="later.key")
    assert b.load_key() == (KEY, "")


def test_openai_reachability_needs_health_the_key_and_the_model(B, tmp_path):
    kf = keyfile(tmp_path)
    wrong = keyfile(tmp_path, "sk-wrong-0000", name="wrong.key")
    with FakeOpenAI(key=KEY, models=["deepseek-v4.1-flash"]) as fake:
        cfg = B.load_config(write(tmp_path, {"backends": [
            CLAUDE,
            openai("a", url=fake.url, key_file=str(kf)),
            openai("b", url=fake.url, key_file=str(kf), model="gpt-4o"),
            openai("c", url=fake.url, key_file=str(wrong)),
            openai("d", url=refused_url(), key_file=str(kf))]}))
        rows = {r["id"]: r for r in B.describe_for_site(cfg, timeout=2.0)}
        assert rows["a"]["reachable"] is True and rows["a"]["detail"] == "ok"
        assert rows["b"]["reachable"] is False
        assert rows["b"]["detail"].startswith("gpt-4o is not served by 127.0.0.1 (it serves: "
                                              "deepseek-v4.1-flash")
        assert rows["c"]["reachable"] is False
        assert rows["c"]["detail"] == "the model server refused the key (HTTP 401)"
        assert rows["d"]["reachable"] is False and rows["d"]["detail"].startswith("unreachable")
        assert set(rows["a"]) == {"id", "label", "kind", "reachable", "detail"}
        assert (fake.health_hits, fake.models_hits) == (2, 2), \
            "one probe per (server, key file): a and b share theirs"
        B.describe_for_site(cfg)
        assert (fake.health_hits, fake.models_hits) == (2, 2), "probes are cached (60 s)"
        assert B.openai_reachable(fake.url, "deepseek-v4.1-flash", str(kf))
        assert not B.openai_reachable(fake.url, "gpt-4o", str(kf))
        assert B.backend_available(cfg.get("a")) == (True, "")
        assert B.backend_available(cfg.get("c")) == (False, "the model server refused the "
                                                            "key (HTTP 401)")


def test_a_server_still_loading_or_without_a_health_endpoint(B, tmp_path):
    kf = keyfile(tmp_path)
    with FakeOpenAI(key=KEY, health_status=503) as loading:
        b = B.load_config(write(tmp_path, {"backends": [
            openai(url=loading.url, key_file=str(kf))]})).get("spark-ds")
        assert B.backend_available(b) == (False, "the model server is still loading its model "
                                                 "(HTTP 503)")
        assert loading.models_hits == 0, "a server that is loading is not asked for its models"
    B.clear_probe_cache()
    with FakeOpenAI(key=KEY, health_status=404) as lmstudio:     # no /health at all
        b = B.load_config(write(tmp_path, {"backends": [
            openai(url=lmstudio.url, key_file=str(kf))]}, "b.json")).get("spark-ds")
        assert B.backend_available(b) == (True, ""), "/v1/models decides"


def test_the_brains_check_is_cached_and_a_failure_marks_a_backend_down(B, tmp_path):
    kf = keyfile(tmp_path)
    with FakeOpenAI(key=KEY) as fake:
        b = B.load_config(write(tmp_path, {"backends": [
            openai(url=fake.url, key_file=str(kf))]})).get("spark-ds")
        assert B.backend_available(b, cached_only=True) is None, "nothing cached: nothing sent"
        assert fake.health_hits == 0
        assert B.backend_available(b) == (True, "")
        assert B.backend_available(b, cached_only=True) == (True, "")
        B.mark_unavailable(b, "connection refused at 127.0.0.1:1")
        assert B.backend_available(b, cached_only=True) == (False,
                                                            "connection refused at 127.0.0.1:1")
        assert B.backend_available(b) == (False, "connection refused at 127.0.0.1:1")
        assert fake.health_hits == 1, "a backend marked down is not probed inside the window"
        B.mark_unavailable(b, "x", ttl=0.05)
        time.sleep(0.1)
        assert B.backend_available(b) == (True, "") and fake.health_hits == 2


def test_an_unusable_key_file_is_never_cached(B, tmp_path):
    kf = tmp_path / "spark.key"
    with FakeOpenAI(key=KEY) as fake:
        b = B.load_config(write(tmp_path, {"backends": [
            openai(url=fake.url, key_file=str(kf))]})).get("spark-ds")
        assert B.backend_available(b)[0] is False and fake.health_hits == 0
        keyfile(tmp_path)
        assert B.backend_available(b) == (True, ""), "fixing the key file takes effect at once"


# --- the fallback ------------------------------------------------------------------

def test_the_fallback_names_a_claude_backend_for_local_ones(B, tmp_path):
    cfg = B.load_config(write(tmp_path, {"default": "spark-ds", "fallback": "claude",
                                         "backends": [openai(), CLAUDE, ollama()]}))
    assert cfg.error == "" and cfg.warnings == ()
    assert cfg.fallback_id == "claude" and cfg.fallback is cfg.get("claude")
    assert cfg.fallback_for(cfg.get("spark-ds")).id == "claude"
    assert cfg.fallback_for(cfg.get("spark")).id == "claude", "an Ollama backend falls back too"
    assert cfg.fallback_for(cfg.get("claude")) is None, "one hop: Claude never falls back"
    assert cfg.fallback_for(None) is None
    assert "falls back to claude" in cfg.summary()


@pytest.mark.parametrize("fallback", [None, ""])
def test_no_fallback_key_means_no_fallback(B, tmp_path, fallback):
    raw = {"default": "spark-ds", "backends": [openai(), CLAUDE]}
    if fallback is not None:
        raw["fallback"] = fallback
    cfg = B.load_config(write(tmp_path, raw))
    assert cfg.error == "" and cfg.fallback_id == "" and cfg.fallback is None
    assert cfg.fallback_for(cfg.get("spark-ds")) is None and cfg.warnings == ()


@pytest.mark.parametrize("target,why", [("gpt-5", "names no configured backend"),
                                        ("spark", "is a local model (ollama)"),
                                        ("spark-ds", "is a local model (openai)")])
def test_a_fallback_to_nothing_or_to_a_local_model_is_a_warning_and_no_fallback(B, tmp_path,
                                                                            caplog, target,
                                                                            why):
    raw = {"default": "spark-ds", "fallback": target, "backends": [openai(), CLAUDE, ollama()]}
    with caplog.at_level(logging.WARNING):
        cfg = B.load_config(write(tmp_path, raw))
    assert cfg.error == "", "the rest of the file stays in force"
    assert cfg.default_id == "spark-ds" and cfg.fallback_id == ""
    assert cfg.fallback_for(cfg.get("spark-ds")) is None
    assert any(why in w and "will NOT fall back" in w for w in cfg.warnings), cfg.warnings
    assert any(why in r.getMessage() for r in caplog.records)


# --- an Ollama backend through the same checks (2026-12-01 review) -----------------

def test_an_ollama_backends_availability_is_cached_and_can_be_marked_down(B, tmp_path):
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, {"backends": [
            CLAUDE, ollama("wb", url=fake.url), ollama("other", url=fake.url, model="llama3:8b")]}))
        wb, other = cfg.get("wb"), cfg.get("other")
        assert B.backend_available(wb, cached_only=True) is None, "nothing cached: nothing sent"
        assert fake.tag_hits == 0
        assert B.backend_available(wb) == (True, "")
        assert B.backend_available(wb, cached_only=True) == (True, "") and fake.tag_hits == 1
        assert B.backend_available(other) == (False, f"llama3:8b is not on 127.0.0.1"), \
            "a server that does not list the model: no request is sent to it"
        assert fake.tag_hits == 1, "one probe per server"
        B.mark_unavailable(wb, "HTTP 502 from 127.0.0.1: bad gateway")
        assert B.backend_available(wb, cached_only=True) == (
            False, "unreachable: HTTP 502 from 127.0.0.1: bad gateway")
        assert not B.ollama_reachable(fake.url), \
            "marked under the key the probe uses: the site's picker sees it down too"
        assert fake.tag_hits == 1
        B.mark_unavailable(wb, "x", ttl=0.05)
        time.sleep(0.1)
        assert B.backend_available(wb) == (True, "") and fake.tag_hits == 2


# --- a backend that went SILENT (2026-12-01 review) ------------------------------

class Clock:
    """backends' monotonic clock, movable."""

    def __init__(self, B, monkeypatch):
        import types
        self.offset = 0.0
        real = time.monotonic
        ns = types.SimpleNamespace(**{k: getattr(time, k) for k in dir(time)
                                      if not k.startswith("_")})
        ns.monotonic = lambda: real() + self.offset
        monkeypatch.setattr(B, "time", ns)


def test_a_silent_openai_backend_is_held_down_then_a_canary_decides(B, tmp_path, monkeypatch):
    """Its /health and /v1/models answer while it cannot serve a request (llama-server
    queues one it has no slot for), so a silence holds it down for 5 minutes,
    doubling to 30, and then ONE 1-token request must answer before it is used."""
    from fake_openai import completion, hang, is_canary
    monkeypatch.setattr(B, "CANARY_TIMEOUT_S", 0.3)
    clock = Clock(B, monkeypatch)
    kf = keyfile(tmp_path)
    with FakeOpenAI([hang(1.5), completion()], key=KEY) as fake:
        b = B.load_config(write(tmp_path, {"backends": [
            openai(url=fake.url, key_file=str(kf))]})).get("spark-ds")
        B.mark_unavailable(b, "127.0.0.1:9931 went silent for 300 s", silent=True)
        assert B.silent_level(b) == 1
        assert B.backend_available(b, cached_only=True) == (
            False, "127.0.0.1:9931 went silent for 300 s")
        clock.offset = 299
        assert B.backend_available(b) == (False, "127.0.0.1:9931 went silent for 300 s")
        assert fake.health_hits == 0 and fake.requests == [], "held: nothing is sent"
        clock.offset = 301
        assert B.backend_available(b, cached_only=True) is None, "the canary is not cached"
        ok, why = B.backend_available(b)
        assert ok is False and why.startswith("it answers its health check but not a request")
        assert (fake.health_hits, fake.models_hits, len(fake.requests)) == (1, 1, 1)
        assert is_canary(fake.requests[0]) and fake.headers[0]["authorization"] == f"Bearer {KEY}"
        assert fake.requests[0]["model"] == "deepseek-v4.1-flash"
        assert B.silent_level(b) == 2
        clock.offset = 301 + 590
        assert B.backend_available(b) == (False, why), "held again, twice as long (600 s)"
        clock.offset = 301 + 610
        assert B.backend_available(b) == (True, ""), "the canary answered"
        assert len(fake.requests) == 2 and B.silent_level(b) == 2, "on probation"
        assert B.backend_available(b) == (True, "") and len(fake.requests) == 2, \
            "a passed canary is not asked again inside the probe window"
        B.mark_answered(b)
        assert B.silent_level(b) == 0, "a real answer clears the record"
    for n, hold in [(1, 300), (2, 600), (3, 1200), (4, 1800), (5, 1800), (9, 1800)]:
        assert B._silent_hold(n) == hold


def test_a_silent_ollama_backends_canary_keeps_its_context_size(B, tmp_path):
    """Another num_ctx would make Ollama reload the model just to answer the canary."""
    with FakeOllama([[{"model": "qwen3:14b", "done": True, "done_reason": "length",
                       "message": {"role": "assistant", "content": "ok"}}]]) as fake:
        b = B.load_config(write(tmp_path, {"backends": [ollama("wb", url=fake.url)],
                                           "ollama": {"num_ctx": 16384, "keep_alive": "30m"}})
                          ).get("wb")
        B.mark_unavailable(b, "went silent", silent=True, ttl=0)
        B.mark_unavailable(b, "went silent", ttl=0)            # the probe window passes
        assert B.backend_available(b) == (True, "")
        (canary,) = fake.requests
    assert canary["stream"] is False and canary["model"] == "qwen3:14b"
    assert canary["options"] == {"num_predict": 1, "num_ctx": 16384}
    assert canary["keep_alive"] == "30m" and "think" not in canary


def test_a_refused_or_failed_request_is_not_held_like_a_silent_one(B, tmp_path):
    kf = keyfile(tmp_path)
    with FakeOpenAI(key=KEY) as fake:
        b = B.load_config(write(tmp_path, {"backends": [
            openai(url=fake.url, key_file=str(kf))]})).get("spark-ds")
        B.mark_unavailable(b, "HTTP 502 from 127.0.0.1: bad gateway", ttl=0.05)
        assert B.silent_level(b) == 0
        time.sleep(0.1)
        assert B.backend_available(b) == (True, "") and fake.requests == [], \
            "no canary for a server that answered with an error"
