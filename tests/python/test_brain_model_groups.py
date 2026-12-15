"""The site's model switch: SPARK | RTX 5090 (a model picker) | Claude - brain half.

The LAN party site's Chat tab (site commit 8f9b5da) shows one segment per GROUP
of the backends the web bridge advertises, a model select for a group with
several rows, and a status dot from each row's `available`. The user
(2026-12-01): "add a feature in the retro lan web app to allow the user to
switch between using the spark, using the 5090 with a specific model or using
claude". What this file pins (the bridge's half is in test_brain_web_bridge.py):

  * backends.json groups: optional "group" ([a-z0-9_-]{1,40}) and "groupLabel"
    (<= 40) on any entry, defaults = the entry's id and label; a value the site
    would refuse breaks the file (Claude only, loudly); a config WITHOUT the new
    keys parses, routes and describes exactly as before;
  * "models": "auto" on an ollama entry: its rows are the server's models, LIVE -
    GET /api/tags, then POST /api/show per model (cached per name + digest) -
    keeping only a model whose capabilities include "tools" and not "embedding";
    an Ollama too old to say keeps every model (logged once); include/exclude
    patterns (include also orders) and a cap; a row's id lower-cases the model's
    name (the site takes lower-case ids only) while its label, its model and every
    request to the server keep the name as listed - two names that differ only in
    case are ONE row (logged once); a name that cannot form a valid id even so is
    skipped with one log line, never mangled into another model; cached like
    the reachability check; a server that is down, or offers no tool-capable
    model, is ONE placeholder row (reachable False);
  * routing a web chat's "rtx5090:<tag>" (in any case): that model only when <tag>
    is on the server's current tool-capable list (re-read once on a miss, at most
    every 5 s); anything else is "not configured" (the default answers, with a note) -
    a requested id never reaches a model, URL or path the server did not list;
    the placeholder, or a model on a server that is down, falls back to Claude
    with a note; a retro PC still always gets the default; a 5090 model gets the
    local-model safety cut (fleet tools only, no host files, no confirm).

The host's own Ollama is OFF (the RTX 5090 Xid 79 work) and is never touched:
every model server here is fake_ollama.py on 127.0.0.1. The capabilities given
to the host's model names are illustrative, not measured.

Run: pytest tests/python/test_brain_model_groups.py
"""

import asyncio
import json
import logging
import os
import random
import sys
import time
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

from brain_test_support import (SCRIPTS, FakeTool, StepClock, answer, chat_text,  # noqa: E402
                                load_brain, load_module, outbox, put_prompt, run, stub_tools,
                                until)
from fake_ollama import FakeOllama, refused_url  # noqa: E402
from fake_ollama import answer as qwen_answer  # noqa: E402
from fake_openai import MODEL as DS_MODEL  # noqa: E402
from fake_openai import FakeOpenAI  # noqa: E402
from fake_openai import answer as ds_answer  # noqa: E402

BOX = "192.168.1.150"
WEB = "web-12"
KEY = "sk-spark-GROUPS-TEST-41af"
ADMIN = {"id": 3, "name": "Perry", "email": "admin@example.com"}
COMMAND_SCHEMA = {"type": "object",
                  "properties": {"command": {"type": "string"}, "host": {"type": "string"},
                                 "confirm": {"type": "boolean"}},
                  "required": ["command"]}

# The host's stored models (2026-12-01), with capabilities shaped like Ollama 0.6+
# reports them. ILLUSTRATIVE: the host's Ollama is off and was not asked.
HOST_MODELS = {
    "gemma3:12b": ["completion", "vision"],
    "gemma4:26b": ["completion", "vision", "tools", "thinking"],
    "gemma4:31b": ["completion", "vision", "tools", "thinking"],
    "granite4.2:8b": ["completion", "tools"],
    "llava:7b": ["completion", "vision"],
    "minicpm-v:latest": ["completion", "vision"],
    "muse-glimmer:30b": ["completion", "tools"],
    "nomic-embed-text:latest": ["embedding"],
    "qwen2.5-coder:7b-instruct": ["completion", "tools", "insert"],
    "qwen3:14b": ["completion", "tools", "thinking"],
    "qwen3:4b-instruct-2507-q4_K_M": ["completion", "tools"],     # upper case: a lower-case id
    "qwen3:8b": ["completion", "tools", "thinking"],
    "qwen3.5:9b": ["completion", "tools", "thinking"],
    "qwen3.6:27b": ["completion", "tools", "thinking"],
    "qwen3.8:27b": ["completion", "tools", "thinking"],
    "qwen3-vl:8b": ["completion", "vision", "tools", "thinking"],
    "openbmb/minicpm5-2b:q4_K_M": ["completion", "tools"],        # upper case: a lower-case id
    "openbmb/minicpm-v4.5:latest": ["completion", "vision", "tools"],
}
# ...of which these can be offered, in the order the picker shows them (by name, case
# aside). Each row's id is "rtx5090:" + the name LOWER-CASED; its label and model, and
# every request to the server, keep the name as listed. Until 2026-12-15 the two
# upper-case names were never offered at all (the bridge logged "is not a valid
# backend id" for both at every start).
HOST_OFFER = ["gemma4:26b", "gemma4:31b", "granite4.2:8b", "muse-glimmer:30b",
              "openbmb/minicpm5-2b:q4_K_M", "openbmb/minicpm-v4.5:latest",
              "qwen2.5-coder:7b-instruct", "qwen3-vl:8b", "qwen3.5:9b", "qwen3.6:27b",
              "qwen3.8:27b", "qwen3:4b-instruct-2507-q4_K_M", "qwen3:8b", "qwen3:14b"]
UPPER = ("qwen3:4b-instruct-2507-q4_K_M", "openbmb/minicpm5-2b:q4_K_M")


@pytest.fixture
def B(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("RETRO_BRAIN_BACKENDS", raising=False)
    monkeypatch.delenv("RETRO_BRAIN_BACKEND", raising=False)
    mod = load_module(monkeypatch, "retro_brain_backends_groups_t",
                      SCRIPTS / "retro_brain_backends.py")
    mod.clear_probe_cache()
    return mod


def write(tmp_path, obj, name="backends.json"):
    p = tmp_path / name
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj))
    return p


CLAUDE = {"id": "claude", "kind": "claude", "label": "Claude"}


def spark(url="http://SPARK.attlocal.net:9931", **kw):
    return {"id": "spark-deepseek", "kind": "openai", "label": "DeepSeek V4.1 Flash on SPARK",
            "url": url, "model": "deepseek-v4.1-flash", **kw}


def rtx(url, **kw):
    return {"id": "rtx5090", "kind": "ollama", "label": "RTX 5090", "group": "rtx5090",
            "groupLabel": "RTX 5090", "url": url, "models": "auto", **kw}


def grouped(url, spark_url=None, **auto):
    """The three-group config the orchestrator installs (SPARK, RTX 5090, Claude).
    SPARK is a port nothing listens on unless given: no test reaches the LAN."""
    return {"default": "spark-deepseek", "fallback": "claude", "backends": [
        spark(spark_url or refused_url(), group="spark", groupLabel="SPARK"),
        rtx(url, **auto),
        dict(CLAUDE, group="claude", groupLabel="Claude")]}


def rows_of(B, cfg, **kw):
    return B.describe_for_site(cfg, timeout=kw.pop("timeout", 2.0), **kw)


def expire_list(B, url):
    """The 60 s window of a server's cached /api/tags answer has passed."""
    with B._probe_lock:
        B._probe_cache.pop(url, None)


# --- a config without the new keys behaves exactly as before -------------------------

def test_a_config_without_the_new_keys_behaves_as_before(B, tmp_path):
    """The installed config (2026-12-01): SPARK's DeepSeek the default, Claude the
    fallback - no group, no "models": "auto"."""
    old = {"default": "spark-deepseek", "fallback": "claude",
           "backends": [spark(key_file="~/.config/retro-chat-brain/spark-llm.key"), CLAUDE]}
    cfg = B.load_config(write(tmp_path, old))
    assert cfg.error == "" and cfg.warnings == ()
    assert [b.id for b in cfg.backends] == ["spark-deepseek", "claude"]
    assert cfg.auto == () and cfg.entries == () and cfg.all_entries == cfg.backends
    assert cfg.default_id == "spark-deepseek" and cfg.fallback_id == "claude"
    ds, claude = cfg.backends
    assert claude == B.CLAUDE, "a plain Claude entry is the very same backend as before"
    assert (ds.group, ds.group_label, ds.entry) == ("", "", "")
    assert (ds.group_id, ds.group_name) == ("spark-deepseek", "DeepSeek V4.1 Flash on SPARK")
    for asked in ("spark-deepseek", "claude"):
        assert cfg.resolve(asked).backend is cfg.get(asked)
        assert B.backend_for(asked, cfg) is cfg.get(asked)
    for asked in ("", None, "rtx5090", "rtx5090:qwen3:14b", "nope"):
        assert cfg.resolve(asked) == B.Resolution(), asked
        assert B.backend_for(asked, cfg).id == "spark-deepseek"
    rows = rows_of(B, cfg, probe=False)
    assert [set(r) for r in rows] == [{"id", "label", "kind", "reachable", "detail"}] * 2, \
        "no group keys unless the config names them"
    assert "rtx5090" not in cfg.summary() and "models: auto" not in cfg.summary()


# --- groups ---------------------------------------------------------------------------

def test_groups_and_group_labels_have_defaults_and_are_described(B, tmp_path):
    cfg = B.load_config(write(tmp_path, {"default": "spark-deepseek", "backends": [
        spark(group="spark", groupLabel="  SPARK\n(DGX)  "),
        {"id": "spark-qwen", "kind": "openai", "url": "http://h:9932", "model": "qwen3-coder",
         "group": "spark", "groupLabel": "x" * 60},
        {"id": "a:b.c", "kind": "ollama", "url": "http://h:11434", "model": "m", "group": ""},
        dict(CLAUDE, group="claude")]}))
    assert cfg.error == "", cfg.error
    ds, qwen, odd, claude = cfg.backends
    assert (ds.group, ds.group_label) == ("spark", "SPARK (DGX)"), "one line"
    assert (qwen.group_id, qwen.group_name) == ("spark", "x" * 40), "a group label is cut at 40"
    assert (odd.group, odd.group_id, odd.group_name) == ("", "a:b.c", "m on h"), \
        "\"\" is the default; the default group is the id (the bridge leaves out one the " \
        "site's rule cannot take - the site then keys the row by its id, the same thing)"
    assert (claude.group_id, claude.group_name) == ("claude", "Claude")
    rows = {r["id"]: r for r in rows_of(B, cfg, probe=False)}
    assert (rows["spark-deepseek"]["group"], rows["spark-deepseek"]["groupLabel"]) == (
        "spark", "SPARK (DGX)")
    assert "group" not in rows["a:b.c"] and "groupLabel" not in rows["a:b.c"]
    assert rows["claude"]["group"] == "claude" and "groupLabel" not in rows["claude"]


GROUP_BROKEN = {
    "upper case group": {"backends": [dict(CLAUDE, group="Claude")]},
    "group with a dot": {"backends": [dict(CLAUDE, group="a.b")]},
    "group with a colon": {"backends": [dict(CLAUDE, group="rtx:5090")]},
    "group too long": {"backends": [dict(CLAUDE, group="g" * 41)]},
    "group a number": {"backends": [dict(CLAUDE, group=5090)]},
    "group a bool": {"backends": [dict(CLAUDE, group=True)]},
    "groupLabel a list": {"backends": [dict(CLAUDE, groupLabel=["SPARK"])]},
    "models not auto": {"backends": [CLAUDE, {"id": "r", "kind": "ollama", "url": "http://h:1",
                                              "models": "all"}]},
    "models a list": {"backends": [CLAUDE, {"id": "r", "kind": "ollama", "url": "http://h:1",
                                            "models": ["qwen3:14b"]}]},
    "models on openai": {"backends": [CLAUDE, {"id": "r", "kind": "openai", "url": "http://h:1",
                                               "models": "auto"}]},
    "models on claude": {"backends": [dict(CLAUDE, models="auto")]},
    "model and models": {"backends": [CLAUDE, rtx("http://h:1", model="qwen3:14b")]},
    "auto without url": {"backends": [CLAUDE, {"id": "r", "kind": "ollama", "models": "auto"}]},
    "auto url with a path": {"backends": [CLAUDE, rtx("http://h:1/api")]},
    "include not a list": {"backends": [CLAUDE, rtx("http://h:1", include="qwen3*")]},
    "include holds a number": {"backends": [CLAUDE, rtx("http://h:1", include=["qwen3*", 7])]},
    "exclude holds an empty pattern": {"backends": [CLAUDE, rtx("http://h:1", exclude=[" "])]},
    "max_models zero": {"backends": [CLAUDE, rtx("http://h:1", max_models=0)]},
    "max_models past the site's 40": {"backends": [CLAUDE, rtx("http://h:1", max_models=41)]},
    "max_models fractional": {"backends": [CLAUDE, rtx("http://h:1", max_models=2.5)]},
    "auto id is no group, none given": {"backends": [CLAUDE, dict(rtx("http://h:1"), id="rtx.5090",
                                                                  group=None)]},
    "auto id too long": {"backends": [CLAUDE, dict(rtx("http://h:1"), id="r" * 61)]},
    "a fixed id inside an auto entry's rows": {"backends": [
        CLAUDE, rtx("http://h:1"),
        {"id": "rtx5090:qwen3:14b", "kind": "ollama", "url": "http://h:2", "model": "qwen3:14b"}]},
    "an auto id inside another's rows": {"backends": [
        CLAUDE, rtx("http://h:1"), dict(rtx("http://h:2"), id="rtx5090:big", group="big")]},
    "default is an auto entry": {"default": "rtx5090", "backends": [CLAUDE, rtx("http://h:1")]},
    "default is an auto entry's model": {"default": "rtx5090:qwen3:14b",
                                         "backends": [CLAUDE, rtx("http://h:1")]},
    "only an auto entry": {"backends": [rtx("http://h:1")]},
}


@pytest.mark.parametrize("case", sorted(GROUP_BROKEN))
def test_a_value_the_site_or_the_router_cannot_use_breaks_the_file(B, tmp_path, caplog, case):
    with caplog.at_level(logging.ERROR):
        cfg = B.load_config(write(tmp_path, GROUP_BROKEN[case]))
    assert cfg.backends == (B.CLAUDE,) and cfg.auto == () and cfg.error, case
    assert any("BACKENDS CONFIG BROKEN" in r.getMessage() for r in caplog.records), case


def test_an_auto_entry_parses_with_its_settings_and_is_summarised(B, tmp_path):
    cfg = B.load_config(write(tmp_path, {
        "default": "claude", "fallback": "claude",
        "backends": [CLAUDE, rtx("http://127.0.0.1:11434/", include=["qwen3*", " gemma4:* "],
                                 exclude=["*vl*"], max_models=12, num_ctx=32768,
                                 allow_confirm=False),
                     dict(rtx("http://h:2"), id="other.box", group="other", label=None,
                          groupLabel=None)],
        "ollama": {"keep_alive": "10m"}}))
    assert cfg.error == "" and cfg.warnings == (), (cfg.error, cfg.warnings)
    assert [b.id for b in cfg.backends] == ["claude"], "an auto entry is not a fixed backend"
    assert [e.id for e in cfg.all_entries] == ["claude", "rtx5090", "other.box"]
    a = cfg.auto_entry("rtx5090")
    assert (a.kind, a.url, a.label, a.group_id, a.group_name) == (
        "ollama", "http://127.0.0.1:11434", "RTX 5090", "rtx5090", "RTX 5090")
    assert a.include == ("qwen3*", "gemma4:*") and a.exclude == ("*vl*",) and a.max_models == 12
    assert (a.settings.num_ctx, a.settings.keep_alive) == (32768, "10m"), \
        "the ollama block, overridden per entry, as for any ollama backend"
    o = cfg.auto_entry("other.box")
    assert (o.label, o.group_id, o.group_name, o.max_models) == ("Ollama on h", "other",
                                                                 "Ollama on h", 30)
    assert cfg.get("rtx5090") is None and cfg.select("rtx5090").id == "claude"
    assert cfg.fallback_for(a.backend_for("qwen3:14b")).id == "claude"
    assert "rtx5090 [ollama models: auto @ http://127.0.0.1:11434, tool-capable, include " \
           "qwen3* gemma4:*, exclude *vl*, at most 12]" in cfg.summary()
    assert cfg.auto_entry_for("rtx5090") == (a, None)
    assert cfg.auto_entry_for("rtx5090:qwen3:14b") == (a, "qwen3:14b")
    assert cfg.auto_entry_for("rtx50900") == (None, None)
    assert cfg.auto_entry_for(7) == (None, None)


def test_misplaced_or_pointless_keys_are_warnings_not_a_broken_file(B, tmp_path, caplog,
                                                                     monkeypatch):
    monkeypatch.setenv("RETRO_BRAIN_BACKEND", "rtx5090")
    with caplog.at_level(logging.WARNING):
        cfg = B.load_config(write(tmp_path, {
            "default": "claude", "fallback": "rtx5090",
            "backends": [dict(CLAUDE, include=["x"]), rtx("http://h:1")]}))
    assert cfg.error == "" and cfg.default_id == "claude" and cfg.fallback_id == ""
    text = " | ".join(cfg.warnings)
    assert "include only apply to an entry with \"models\": \"auto\" - ignored" in text
    assert "RETRO_BRAIN_BACKEND='rtx5090' has \"models\": \"auto\", which cannot be the " \
           "default" in text
    assert "fallback 'rtx5090' is a local model (ollama)" in text and "will NOT fall back" in text


# --- "models": "auto": the server's tool-capable models, live -------------------------

def test_auto_lists_only_the_models_that_can_use_tools_and_says_why_not_once(B, tmp_path,
                                                                            caplog):
    too_long = "a" * 73                  # "rtx5090:" + 73 = 81 characters
    plus = "Phi4-mini+Custom:latest"     # "+" is no id character, lower-cased or not
    models = list(HOST_MODELS) + [too_long, plus, "embed-and-tools:1b"]
    caps = dict(HOST_MODELS, **{too_long: ["completion", "tools"], plus: ["completion", "tools"],
                               "embed-and-tools:1b": ["embedding", "tools"]})
    with FakeOllama(models=models, capabilities=caps) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        with caplog.at_level(logging.INFO):
            rows = [r for r in rows_of(B, cfg, probe=True) if r["kind"] == "ollama"]
            again = [r for r in rows_of(B, cfg) if r["kind"] == "ollama"]
        assert rows == again
        assert [r["id"] for r in rows] == [f"rtx5090:{m.lower()}" for m in HOST_OFFER]
        assert rows[0] == {"id": "rtx5090:gemma4:26b", "label": "gemma4:26b", "kind": "ollama",
                           "reachable": True, "detail": "ok", "group": "rtx5090",
                           "groupLabel": "RTX 5090", "model": "gemma4:26b"}
        assert all(r["label"] == r["model"] and r["id"] == "rtx5090:" + r["model"].lower()
                   for r in rows)
        qwen4b = next(r for r in rows if r["model"] == "qwen3:4b-instruct-2507-q4_K_M")
        assert qwen4b == {"id": "rtx5090:qwen3:4b-instruct-2507-q4_k_m",
                          "label": "qwen3:4b-instruct-2507-q4_K_M", "kind": "ollama",
                          "reachable": True, "detail": "ok", "group": "rtx5090",
                          "groupLabel": "RTX 5090", "model": "qwen3:4b-instruct-2507-q4_K_M"}, \
            "upper case in a name: a lower-case id, the name kept for the label and the model"
        skipped = [r.getMessage() for r in caplog.records if "is not offered" in r.getMessage()]
        assert len(skipped) == 2, "one line per name that cannot form an id - and only once"
        assert any(too_long in m for m in skipped) and any(plus in m for m in skipped)
        assert not any(u in m for m in skipped for u in UPPER), "upper case alone is no reason"
        valid = [m for m in models if m not in (too_long, plus)]
        assert sorted(fake.shows) == sorted(valid), \
            "every valid name asked once, AS LISTED; a name that cannot be offered is not asked"
        assert fake.tag_hits == 1, "the list is cached like the reachability check"


def test_capabilities_are_cached_per_name_and_digest(B, tmp_path):
    with FakeOllama(models=["qwen3:14b", "qwen3:8b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        entry = cfg.auto_entry("rtx5090")
        assert B.auto_models(entry).models == ("qwen3:8b", "qwen3:14b")
        assert fake.show_count("qwen3:14b") == fake.show_count("qwen3:8b") == 1
        assert {"model": "qwen3:14b", "name": "qwen3:14b"} in fake.show_bodies, \
            "\"name\" too: an Ollama from before \"model\" was accepted reads only that"
        expire_list(B, fake.url)
        assert B.auto_models(entry).models == ("qwen3:8b", "qwen3:14b")
        assert fake.tag_hits == 2 and len(fake.shows) == 2, \
            "a list read again does not ask again what a known build can do"
        fake.digests["qwen3:14b"] = "sha256:repulled"
        fake.capabilities["qwen3:14b"] = ["completion"]            # the new build lost tools
        fake.models.append("qwen3:32b")
        expire_list(B, fake.url)
        assert B.auto_models(entry).models == ("qwen3:8b", "qwen3:32b")
        assert fake.show_count("qwen3:14b") == 2 and fake.show_count("qwen3:8b") == 1
        assert fake.show_count("qwen3:32b") == 1


def test_include_orders_exclude_removes_and_the_cap_cuts(B, tmp_path, caplog):
    with FakeOllama(models=list(HOST_MODELS), capabilities=HOST_MODELS) as fake:
        cfg = B.load_config(write(tmp_path, grouped(
            fake.url, include=["qwen3:14b", "qwen3*", "gemma4:*"], exclude=["*vl*"],
            max_models=5)))
        with caplog.at_level(logging.INFO):
            al = B.auto_models(cfg.auto_entry("rtx5090"))
            B.auto_models(cfg.auto_entry("rtx5090"))
        assert al.ok and al.models == ("qwen3:14b", "qwen3.5:9b", "qwen3.6:27b", "qwen3.8:27b",
                                       "qwen3:4b-instruct-2507-q4_K_M"), \
            "the first pattern a name matches, then by name"
        assert not any(n.startswith(("granite", "llava", "nomic")) for n in fake.shows), \
            "a model the patterns leave out is never asked about"
        assert "qwen3-vl:8b" not in fake.shows
        cut = [r.getMessage() for r in caplog.records if "max_models" in r.getMessage()]
        assert cut == ["rtx5090: 8 models on 127.0.0.1 can use tools - offering the first 5 "
                       "(max_models)"], "said once"


def test_an_ollama_too_old_to_report_capabilities_keeps_every_model_and_says_so_once(
        B, tmp_path, caplog):
    names = ["qwen3:14b", "nomic-embed-text:latest", "llava:7b"]
    with FakeOllama(models=names, capabilities={n: None for n in names}) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        with caplog.at_level(logging.WARNING):
            first = B.auto_models(cfg.auto_entry("rtx5090"))
            expire_list(B, fake.url)
            B.auto_models(cfg.auto_entry("rtx5090"))
    assert first.models == ("llava:7b", "nomic-embed-text:latest", "qwen3:14b")
    old = [r for r in caplog.records if "does not say what its models can do" in r.getMessage()]
    assert len(old) == 1 and old[0].levelno == logging.WARNING


def test_a_model_whose_capabilities_cannot_be_read_is_not_offered_until_they_can(B, tmp_path,
                                                                                 caplog):
    with FakeOllama(models=["qwen3:14b", "qwen3:8b"],
                    capabilities={"qwen3:8b": {"status": 500, "body": {"error": "boom"}}}) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        entry = cfg.auto_entry("rtx5090")
        with caplog.at_level(logging.WARNING):
            al = B.auto_models(entry)
            expire_list(B, fake.url)
            B.auto_models(entry)
        assert al.models == ("qwen3:14b",) and al.unchecked == ("qwen3:8b",)
        assert fake.show_count("qwen3:8b") == 1, "a failure is cached for the probe window"
        assert sum("cannot read what qwen3:8b" in r.getMessage() for r in caplog.records) == 1
        res = cfg.resolve("rtx5090:qwen3:8b", refresh=False)
        assert res.backend is None and res.entry is entry
        assert res.reason == "what qwen3:8b can do could not be read"
        del fake.capabilities["qwen3:8b"]
        with B._auto_lock:                                    # the failure's window passes
            for k in list(B._caps_cache):
                if k[1] == "qwen3:8b":
                    del B._caps_cache[k]
        assert B.auto_models(entry).models == ("qwen3:8b", "qwen3:14b")


def test_a_show_that_does_not_answer_in_time_costs_one_timeout_and_is_asked_again_later(
        B, tmp_path):
    with FakeOllama(models=["qwen3:14b", "qwen3:8b"],
                    capabilities={"qwen3:8b": ("sleep", 1.0, ["completion", "tools"])}) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        entry = cfg.auto_entry("rtx5090")
        t0 = time.monotonic()
        al = B.auto_models(entry, timeout=0.3, ttl=0.05)
        took = time.monotonic() - t0
        assert took < 0.9, f"waited {took:.1f}s for one slow /api/show"
        assert al.models == ("qwen3:14b",) and al.unchecked == ("qwen3:8b",)
        fake.capabilities["qwen3:8b"] = ["completion", "tools"]      # it answers quickly now
        time.sleep(0.1)                                               # past the window
        assert B.auto_models(entry, timeout=0.3).models == ("qwen3:8b", "qwen3:14b")
        assert fake.show_count("qwen3:8b") == 2


# --- the offline placeholder ------------------------------------------------------------

def test_a_server_that_is_down_is_one_placeholder_row(B, tmp_path):
    """The placeholder is labelled with the GROUP's label - the entry's own label
    (here deliberately different) names nothing the site shows for an auto entry."""
    cfg = B.load_config(write(tmp_path, grouped(refused_url(), label="Ollama on the host")))
    rows = rows_of(B, cfg)
    assert [r["id"] for r in rows] == ["spark-deepseek", "rtx5090", "claude"]
    ph = rows[1]
    assert ph == {"id": "rtx5090", "label": "RTX 5090", "kind": "ollama", "reachable": False,
                  "detail": "unreachable: connection refused", "group": "rtx5090",
                  "groupLabel": "RTX 5090"}
    only_label = B.load_config(write(tmp_path, {"backends": [CLAUDE, dict(
        rtx(refused_url()), label=None)]}, "nolabel.json"))
    (ph,) = [r for r in rows_of(B, only_label) if r["kind"] == "ollama"]
    assert ph["label"] == ph["groupLabel"] == "RTX 5090", \
        "an entry that names only its groupLabel (its label defaults to 'Ollama on <host>')"


@pytest.mark.parametrize("models,caps,why", [
    ([], {}, "127.0.0.1 has no models"),
    (["gemma3:12b", "nomic-embed-text:latest"], HOST_MODELS,
     "none of the models on 127.0.0.1 can use tools (the brain needs tool calls)"),
    (["Big+Model:latest", "Qwen3@sha256:abc", "b" * 73], {},
     "none of the model names on 127.0.0.1 can be offered (not valid backend ids)"),
])
def test_a_server_with_nothing_to_offer_is_the_placeholder_and_says_why(B, tmp_path, models,
                                                                        caps, why):
    with FakeOllama(models=models, capabilities=caps) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        (ph,) = [r for r in rows_of(B, cfg) if r["kind"] == "ollama"]
    assert (ph["id"], ph["reachable"], ph["detail"]) == ("rtx5090", False, why)


def test_patterns_that_leave_nothing_are_the_placeholder_too(B, tmp_path):
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url, include=["llama*"])))
        (ph,) = [r for r in rows_of(B, cfg) if r["kind"] == "ollama"]
        assert ph["detail"] == "no model on 127.0.0.1 matches its include/exclude patterns"
        assert fake.shows == []


def test_without_probing_an_auto_entry_shows_its_last_list_or_the_placeholder(B, tmp_path):
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        (ph,) = [r for r in rows_of(B, cfg, probe=False) if r["kind"] == "ollama"]
        assert (ph["id"], ph["reachable"]) == ("rtx5090", False) and fake.tag_hits == 0
        rows_of(B, cfg)                                        # one real read
        (row,) = [r for r in rows_of(B, cfg, probe=False) if r["kind"] == "ollama"]
        assert (row["id"], row["reachable"]) == ("rtx5090:qwen3:14b", None)
        assert fake.tag_hits == 1


def test_an_auto_entry_and_a_fixed_backend_on_one_server_share_one_probe(B, tmp_path):
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, {"backends": [
            CLAUDE, {"id": "fixed", "kind": "ollama", "url": fake.url, "model": "qwen3:14b"},
            rtx(fake.url)]}))
        rows = {r["id"]: r for r in rows_of(B, cfg, ttl=0.3)}
        assert rows["fixed"]["reachable"] is True and rows["rtx5090:qwen3:14b"]["reachable"]
        assert fake.tag_hits == 1
        rows_of(B, cfg, ttl=0.3)
        assert fake.tag_hits == 1, "still cached"
        time.sleep(0.4)
        rows_of(B, cfg, ttl=0.3)
        rows_of(B, cfg, ttl=0.3)
        assert fake.tag_hits == 2, "the cache expires like the reachability check (60 s)"


# --- resolving a requested id ------------------------------------------------------------

def test_a_listed_model_resolves_to_that_model_with_the_entrys_settings(B, tmp_path):
    with FakeOllama(models=["qwen3:14b", "qwen3:8b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url, num_ctx=32768, keep_alive="5m")))
        res = cfg.resolve("rtx5090:qwen3:8b")
        b = res.backend
        assert (b.id, b.kind, b.label, b.url, b.model, b.entry) == (
            "rtx5090:qwen3:8b", "ollama", "qwen3:8b", fake.url, "qwen3:8b", "rtx5090")
        assert (b.group_id, b.group_name) == ("rtx5090", "RTX 5090") and b.is_local
        assert (b.settings.num_ctx, b.settings.keep_alive) == (32768, "5m")
        assert b.settings.allow_confirm is False and b.settings.host_file_tools is False
        assert B.backend_available(b) == (True, "")
        assert cfg.fallback_for(b).id == "claude"


def test_an_unlisted_model_is_re_read_once_and_is_then_not_configured(B, tmp_path):
    with FakeOllama(models=["qwen3:14b", "nomic-embed-text:latest"],
                    capabilities={"nomic-embed-text:latest": ["embedding"]}) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        assert cfg.resolve("rtx5090:qwen3:14b").backend is not None
        assert fake.tag_hits == 1
        assert cfg.resolve("rtx5090:llama3:70b") == B.Resolution()
        assert fake.tag_hits == 2, "a miss reads the list again, once"
        assert cfg.resolve("rtx5090:llama3:70b") == B.Resolution()
        assert fake.tag_hits == 2, "...at most every 5 s per server"
        assert cfg.resolve("rtx5090:nomic-embed-text:latest") == B.Resolution(), \
            "on the server, but it cannot use tools"
        assert "llama3:70b" not in fake.shows, "nothing is asked about a name not on the list"


def test_a_model_pulled_after_the_list_was_read_is_found_by_the_re_read(B, tmp_path):
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        assert [r["id"] for r in rows_of(B, cfg)][1] == "rtx5090:qwen3:14b"
        fake.models.append("qwen3:32b")
        assert cfg.resolve("rtx5090:qwen3:32b", refresh=False) == B.Resolution(), \
            "the cached list does not hold it yet - and refresh=False sends nothing"
        assert fake.tag_hits == 1
        assert cfg.resolve("rtx5090:qwen3:32b").backend.model == "qwen3:32b"
        assert fake.tag_hits == 2


HOSTILE = ["rtx5090:../../etc/passwd", "rtx5090:http://evil.example:80/x", "rtx5090:",
           "rtx5090:QWEN3:14B", "rtx5090:qwen3:14b ", "rtx5090::qwen3:14b",
           "rtx5090:qwen3:14b/../../x", "rtx5090:/etc/shadow", "rtx5090:" + "q" * 72,
           "rtx5090:qwen3:14b\nmodel", "rtx5090:@sha256:abc"]


@pytest.mark.parametrize("asked", HOSTILE)
def test_a_requested_id_can_never_reach_a_model_the_server_did_not_list(B, tmp_path, asked):
    with FakeOllama(models=["qwen3:14b", "qwen3:14b/../../x"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        res = cfg.resolve(asked)
        offered = B.auto_models(cfg.auto_entry("rtx5090")).models
        if res.backend is not None:
            assert res.backend.model in offered and res.backend.url == fake.url, asked
            assert res.backend.id == f"rtx5090:{res.backend.model}"
        assert set(fake.shows) <= set(fake.models), "only names the server listed reach it"


def test_the_placeholder_id_never_resolves_to_a_model(B, tmp_path):
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        res = cfg.resolve("rtx5090")
        assert res.backend is None and res.entry is cfg.auto_entry("rtx5090")
        assert res.reason == "no model was picked - choose one of its models"
    cfg = B.load_config(write(tmp_path, grouped(refused_url()), "down.json"))
    res = cfg.resolve("rtx5090")
    assert res.backend is None and res.reason == "unreachable: connection refused"


def test_while_the_server_is_down_its_last_list_still_routes_and_nothing_else_does(B, tmp_path):
    fake = FakeOllama(models=["qwen3:14b"]).__enter__()
    try:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        assert cfg.resolve("rtx5090:qwen3:14b").backend is not None
    finally:
        fake.__exit__(None, None, None)
    with B._probe_lock:
        B._probe_cache.pop(fake.url, None)                     # the 60 s window has passed
    stale = cfg.resolve("rtx5090:qwen3:14b")
    assert stale.backend is not None and stale.backend.model == "qwen3:14b", \
        "a model on the last list still resolves - and the fallback rules then apply"
    ok, why = B.backend_available(stale.backend)
    assert ok is False and why.startswith("unreachable: connection refused")
    never = cfg.resolve("rtx5090:qwen3:8b")
    assert never.backend is None and never.entry is not None
    assert never.reason == "unreachable: connection refused", \
        "a model it never listed is not sent anywhere while the server cannot say"


def test_refresh_false_never_touches_the_network(B, tmp_path):
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        res = cfg.resolve("rtx5090:qwen3:14b", refresh=False)
        assert res.backend is None and res.reason == "its models have not been listed yet"
        assert fake.tag_hits == 0 and fake.shows == []


def test_a_bug_while_resolving_is_never_a_crash(B, tmp_path, monkeypatch, caplog):
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))

        def boom(*a, **k):
            raise RuntimeError("bug")
        monkeypatch.setattr(B, "auto_models", boom)
        with caplog.at_level(logging.ERROR):
            res = cfg.resolve("rtx5090:qwen3:14b")
    assert res.backend is None and res.entry is not None
    assert res.reason == "its model list could not be read (RuntimeError)"


# --- upper case in a model's name: a lower-case id (2026-12-15) ----------------------------

def test_an_upper_case_model_is_offered_under_a_lower_case_id_and_resolves_to_its_name(B, tmp_path,
                                                                                      caplog):
    """The web bridge logged at every start "rtx5090: the model 'openbmb/minicpm5-2b:q4_K_M'
    on <host> is not offered - 'rtx5090:openbmb/minicpm5-2b:q4_K_M' is not a valid backend
    id" (the same for qwen3:4b-instruct-2507-q4_K_M): the site, the bridge and the daemon
    take lower-case ids only, and they stay that way. The id lower-cases the name; the
    label, the model and every request to the server keep the name exactly as listed."""
    with FakeOllama(models=["qwen3:14b", *UPPER]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url, num_ctx=8192)))
        with caplog.at_level(logging.WARNING):
            rows = [r for r in rows_of(B, cfg) if r["kind"] == "ollama"]
        assert [(r["id"], r["label"], r["model"], r["reachable"]) for r in rows] == [
            ("rtx5090:openbmb/minicpm5-2b:q4_k_m", "openbmb/minicpm5-2b:q4_K_M",
             "openbmb/minicpm5-2b:q4_K_M", True),
            ("rtx5090:qwen3:4b-instruct-2507-q4_k_m", "qwen3:4b-instruct-2507-q4_K_M",
             "qwen3:4b-instruct-2507-q4_K_M", True),
            ("rtx5090:qwen3:14b", "qwen3:14b", "qwen3:14b", True)]
        assert all(B.ID_RE.fullmatch(r["id"]) for r in rows), "the site's own id rule"
        assert not [r for r in caplog.records if "is not offered" in r.getMessage()]
        assert sorted(fake.shows) == sorted(["qwen3:14b", *UPPER]), "asked by the name as listed"
        b = cfg.resolve("rtx5090:qwen3:4b-instruct-2507-q4_k_m").backend
        assert (b.id, b.label, b.model, b.url, b.entry) == (
            "rtx5090:qwen3:4b-instruct-2507-q4_k_m", "qwen3:4b-instruct-2507-q4_K_M",
            "qwen3:4b-instruct-2507-q4_K_M", fake.url, "rtx5090"), \
            "the id resolves back to the EXACT name - the one the API call must carry"
        assert b.settings.num_ctx == 8192 and b.is_local and cfg.fallback_for(b).id == "claude"
        assert B.backend_available(b) == (True, ""), "/api/tags lists the name as it is"
        hits = fake.tag_hits
        mini = cfg.resolve("rtx5090:openbmb/minicpm5-2b:q4_k_m", refresh=False).backend
        assert mini.model == "openbmb/minicpm5-2b:q4_K_M" and fake.tag_hits == hits, \
            "found on the cached list - no re-read"
        assert cfg.names_auto("rtx5090:openbmb/minicpm5-2b:q4_k_m")


@pytest.mark.parametrize("asked", [
    "rtx5090:qwen3:4b-instruct-2507-q4_K_M",         # the name as listed - typed into /model
    "RTX5090:QWEN3:4B-INSTRUCT-2507-Q4_K_M",
    "Rtx5090:Qwen3:4b-Instruct-2507-q4_k_M",
    "  rtx5090:qwen3:4b-instruct-2507-q4_K_M  ",
])
def test_a_request_in_any_case_resolves_to_the_listed_model(B, tmp_path, asked):
    with FakeOllama(models=["qwen3:14b", *UPPER]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        b = cfg.resolve(asked).backend
        assert (b.id, b.model, b.label) == ("rtx5090:qwen3:4b-instruct-2507-q4_k_m",
                                            "qwen3:4b-instruct-2507-q4_K_M",
                                            "qwen3:4b-instruct-2507-q4_K_M"), asked
        assert cfg.auto_entry_for(asked.strip()) == (cfg.auto_entry("rtx5090"),
                                                     "qwen3:4b-instruct-2507-q4_k_m")
        assert cfg.names_auto(asked.strip())
        assert set(fake.shows) <= set(fake.models), "only names the server listed reach it"


def test_ids_groups_and_placeholders_match_in_any_case_and_only_ascii_folds(B, tmp_path):
    with FakeOllama(models=["qwen3:14b", *UPPER]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url, include=UPPER[0:1] + ("*",))))
        assert cfg.resolve("CLAUDE").backend is cfg.get("claude") is cfg.get("Claude")
        assert cfg.resolve("Spark-DeepSeek").backend.id == "spark-deepseek"
        assert B.backend_for("CLAUDE", cfg).id == "claude"
        res = cfg.resolve("RTX5090")
        assert res.backend is None and res.entry is cfg.auto_entry("rtx5090"), "its placeholder"
        assert cfg.for_group("RTX5090") == cfg.for_group("rtx5090") == \
            "rtx5090:qwen3:4b-instruct-2507-q4_k_m", "the group's first model, by its id"
        kelvin = "rtx5090:qwen3:4b-instruct-2507-q4_K_M"     # KELVIN SIGN
        assert kelvin.lower() == "rtx5090:qwen3:4b-instruct-2507-q4_k_m", "str.lower() would match"
        assert cfg.resolve(kelvin) == B.Resolution() and not cfg.names_auto(kelvin), \
            "only ASCII letters fold: a request no client can send names nothing"


def test_two_names_that_differ_only_in_case_offer_exactly_one(B, tmp_path, caplog):
    """Both would be one id: offered twice, the id would route to either (the bridge
    keeps only the first row of an id). ONE is offered - the name already in lower
    case, else the first listed - its id routes to it in any case, and the clash is
    logged once, however often the list is read."""
    models = ["Gemma4:26B", "qwen3:4b-Q4_K_M", "GEMMA4:26b", "qwen3:4b-q4_k_m", "qwen3:14b"]
    with FakeOllama(models=models) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        with caplog.at_level(logging.WARNING):
            rows = [r for r in rows_of(B, cfg) if r["kind"] == "ollama"]
            expire_list(B, fake.url)
            again = [r for r in rows_of(B, cfg) if r["kind"] == "ollama"]
        assert rows == again and fake.tag_hits == 2
        assert [(r["id"], r["model"]) for r in rows] == [
            ("rtx5090:gemma4:26b", "Gemma4:26B"),            # neither in lower case: the first
            ("rtx5090:qwen3:4b-q4_k_m", "qwen3:4b-q4_k_m"),  # in lower case, though listed second
            ("rtx5090:qwen3:14b", "qwen3:14b")]
        clashes = [r.getMessage() for r in caplog.records if "differ only in case" in r.getMessage()]
        assert sorted(clashes) == [
            "rtx5090: the models 'Gemma4:26B', 'GEMMA4:26b' on 127.0.0.1 differ only in case and "
            "would share the id 'rtx5090:gemma4:26b' - offering 'Gemma4:26B' only",
            "rtx5090: the models 'qwen3:4b-Q4_K_M', 'qwen3:4b-q4_k_m' on 127.0.0.1 differ only in "
            "case and would share the id 'rtx5090:qwen3:4b-q4_k_m' - offering 'qwen3:4b-q4_k_m' "
            "only"], "each clash once"
        for asked, model in (("rtx5090:qwen3:4b-Q4_K_M", "qwen3:4b-q4_k_m"),
                             ("rtx5090:qwen3:4b-q4_k_m", "qwen3:4b-q4_k_m"),
                             ("rtx5090:GEMMA4:26b", "Gemma4:26B"),
                             ("rtx5090:gemma4:26b", "Gemma4:26B")):
            b = cfg.resolve(asked).backend
            assert (b.id, b.model) == (B.fold_id(asked), model), asked
        assert B.auto_models(cfg.auto_entry("rtx5090"), cached_only=True).models == (
            "Gemma4:26B", "qwen3:4b-q4_k_m", "qwen3:14b")


def test_an_upper_case_model_pulled_after_the_list_was_read_is_found_by_the_re_read(B, tmp_path):
    """The forced re-read maps the lower-case id to the listed name too: within the
    60 s window a model pulled a minute ago, with upper case in its name, is found
    by the one re-read a miss earns - not "not configured" (the default answering
    with a note that the model does not exist)."""
    with FakeOllama(models=["qwen3:14b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        assert [r["id"] for r in rows_of(B, cfg)][1] == "rtx5090:qwen3:14b"
        fake.models.append("Qwen3:4B")
        assert cfg.resolve("rtx5090:qwen3:4b", refresh=False) == B.Resolution(), \
            "the cached list does not hold it yet - and refresh=False sends nothing"
        assert fake.tag_hits == 1
        b = cfg.resolve("rtx5090:qwen3:4b").backend
        assert b is not None, "found by the re-read"
        assert (b.id, b.model, b.label) == ("rtx5090:qwen3:4b", "Qwen3:4B", "Qwen3:4B")
        assert fake.tag_hits == 2 and fake.shows.count("Qwen3:4B") == 1


def test_an_upper_case_model_whose_capabilities_cannot_be_read_falls_back_with_the_reason(
        B, tmp_path):
    """The unchecked list is searched case aside too: an id naming a listed model
    whose /api/show failed is the entry's (fallback + note naming why), never
    "not configured"."""
    with FakeOllama(models=["qwen3:14b", "Qwen3:4B"],
                    capabilities={"Qwen3:4B": {"status": 500, "body": {"error": "boom"}}}) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        entry = cfg.auto_entry("rtx5090")
        al = B.auto_models(entry)
        assert al.models == ("qwen3:14b",) and al.unchecked == ("Qwen3:4B",)
        for asked, refresh in (("rtx5090:qwen3:4b", False), ("rtx5090:Qwen3:4B", False),
                               ("RTX5090:QWEN3:4B", True)):
            res = cfg.resolve(asked, refresh=refresh)
            assert res.backend is None and res.entry is entry, asked
            assert res.reason == "what Qwen3:4B can do could not be read", asked
        assert fake.show_count("Qwen3:4B") == 1, "the failure is cached for the probe window"


@pytest.mark.parametrize("auto", [{}, {"include": ["*"]}], ids=["no-include", "include"])
def test_rows_sort_by_name_case_aside_and_a_group_pick_gets_the_first(B, tmp_path, auto):
    """By name as the ids read: alpha:2b, Mid:3b, Zeta:1b - sorted as listed, every
    capitalised name would come first ("Z" < "a"). The order also decides what
    "@rtx5090" (a retro PC's pick, for_group) answers with: the first row."""
    with FakeOllama(models=["Zeta:1b", "alpha:2b", "Mid:3b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url, **auto)))
        rows = [r for r in rows_of(B, cfg) if r["kind"] == "ollama"]
        assert [r["model"] for r in rows] == ["alpha:2b", "Mid:3b", "Zeta:1b"]
        assert [r["id"] for r in rows] == ["rtx5090:alpha:2b", "rtx5090:mid:3b", "rtx5090:zeta:1b"]
        assert cfg.for_group("rtx5090") == "rtx5090:alpha:2b"


def test_include_and_exclude_match_a_name_case_aside_like_the_id_it_forms(B, tmp_path):
    """A row's id is the name lower-cased, so a pattern is matched case aside too:
    "exclude": ["qwen3:8b"] also leaves out Qwen3:8b - offered, it would be the row
    rtx5090:qwen3:8b, the very id the operator excluded. "GRANITE*" leaves out
    granite4.2:8b, and "GEMMA4:*" puts Gemma4:26B first."""
    models = ["Qwen3:8b", "qwen3:14b", "Gemma4:26B", "granite4.2:8b", "alpha:1b"]
    with FakeOllama(models=models) as fake:
        cfg = B.load_config(write(tmp_path, grouped(
            fake.url, include=["GEMMA4:*", "*"], exclude=["qwen3:8b", "GRANITE*"])))
        al = B.auto_models(cfg.auto_entry("rtx5090"))
        assert al.models == ("Gemma4:26B", "alpha:1b", "qwen3:14b"), \
            "the first pattern a name matches (case aside), then by name"
        assert sorted(fake.shows) == ["Gemma4:26B", "alpha:1b", "qwen3:14b"], \
            "a name the patterns leave out is never asked about"
        for asked in ("rtx5090:qwen3:8b", "rtx5090:Qwen3:8b", "rtx5090:granite4.2:8b"):
            assert cfg.resolve(asked) == B.Resolution(), asked
        assert cfg.resolve("rtx5090:gemma4:26b").backend.model == "Gemma4:26B"
        only = B.load_config(write(tmp_path, grouped(fake.url, include=["QWEN3:1*", "ALPHA:*"]),
                                   "upper.json"))
        assert B.auto_models(only.auto_entry("rtx5090")).models == ("qwen3:14b", "alpha:1b"), \
            "an include pattern in capitals keeps the lower-case names it matches"


def test_an_id_that_moves_to_the_other_name_says_so_each_time(B, tmp_path, caplog):
    """Only names known to use tools are offered, so while the lower-case twin's
    /api/show fails the other one answers for the shared id; once the lower-case
    twin can be read the id moves to it - and back if a re-pull loses its tools.
    Each move is logged when it happens (a list read again with no change says
    nothing), so an id never quietly starts answering with another model."""
    with FakeOllama(models=["Qwen3:8b", "qwen3:8b", "qwen3:14b"],
                    capabilities={"qwen3:8b": {"status": 500, "body": {"error": "boom"}}}) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        entry = cfg.auto_entry("rtx5090")

        def moves():
            return [r.getMessage() for r in caplog.records if "now answers with" in r.getMessage()]

        with caplog.at_level(logging.WARNING):
            assert B.auto_models(entry).models == ("Qwen3:8b", "qwen3:14b")
            assert cfg.resolve("rtx5090:qwen3:8b", refresh=False).backend.model == "Qwen3:8b"
            assert moves() == [], "the first list moves nothing"
            del fake.capabilities["qwen3:8b"]                 # it can be read now
            with B._auto_lock:
                for k in [k for k in B._caps_cache if k[1] == "qwen3:8b"]:
                    del B._caps_cache[k]
            expire_list(B, fake.url)
            assert B.auto_models(entry).models == ("qwen3:8b", "qwen3:14b")
            assert cfg.resolve("rtx5090:qwen3:8b", refresh=False).backend.model == "qwen3:8b"
            assert moves() == [
                "rtx5090: the id 'rtx5090:qwen3:8b' now answers with the model 'qwen3:8b' on "
                "127.0.0.1 (until now 'Qwen3:8b') - their names differ only in case"]
            expire_list(B, fake.url)
            B.auto_models(entry)
            assert len(moves()) == 1, "no change, no line"
            fake.digests["qwen3:8b"] = "sha256:repulled"      # a re-pull without tools
            fake.capabilities["qwen3:8b"] = ["completion"]
            expire_list(B, fake.url)
            assert B.auto_models(entry).models == ("Qwen3:8b", "qwen3:14b")
            assert moves()[1:] == [
                "rtx5090: the id 'rtx5090:qwen3:8b' now answers with the model 'Qwen3:8b' on "
                "127.0.0.1 (until now 'qwen3:8b') - their names differ only in case"]
        clashes = [r for r in caplog.records
                   if "differ only in case and would share" in r.getMessage()]
        assert len(clashes) == 1, "the clash itself is still said once"


# --- routing through the brain -------------------------------------------------------------

@pytest.fixture
def local_mod(monkeypatch, tmp_path):
    monkeypatch.setenv("RETRO_BRAIN_OLLAMA_STATE", str(tmp_path / "local-state"))
    mod = load_module(monkeypatch, "retro_brain_ollama_groups_t",
                      SCRIPTS / "retro_brain_ollama.py")
    monkeypatch.setattr(mod, "BUSY_RETRY_S", 0.05)
    return mod


def make_brain(tmp_path, monkeypatch, local_mod, cfg, *, tools=(), claude_says="claude answered\n"):
    """A brain wired like main() wires it, Claude answering `claude_says` on the stub SDK."""
    async def behave(acct, prompt, client):
        mod.claude_prompts.append(prompt)
        return answer(mod.sdk, claude_says)

    mod = load_brain(tmp_path, monkeypatch, behave,
                     tools=stub_tools(["mcp__retro__retro_command"], local_tools=list(tools)))
    mod.claude_prompts = []
    mod.time = StepClock()
    kf = tmp_path / "spark.key"
    kf.write_text(KEY + "\n")
    os.chmod(kf, 0o600)
    for b in cfg["backends"]:
        if b.get("kind") == "openai":
            b.setdefault("key_file", str(kf))
            b.setdefault("timeout_s", 5)
        if b.get("models") == "auto":
            b.setdefault("timeout_s", 5)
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


def ask_web(mod, b, seq, text, backend=""):
    put_prompt(mod, WEB, seq, text, source="web", admin=ADMIN, backend=backend)
    b.dispatch()


def ask_box(mod, b, seq, text):
    put_prompt(mod, BOX, seq, text)
    b.dispatch()


async def answered(mod, host, text, timeout=10.0):
    return await until(lambda: text in chat_text(mod, host)
                       and not list(mod.PROCESSING.glob(f"{host}-*.json")), timeout)


def test_a_web_chat_asking_for_a_5090_model_gets_that_model_with_the_local_safety_cut(
        tmp_path, monkeypatch, local_mod, caplog):
    cmd = FakeTool("retro_command", COMMAND_SCHEMA,
                   lambda a: {"content": [{"type": "text", "text": "PONG"}]})
    upload = FakeTool("retro_upload")
    with FakeOllama([qwen_answer("The 5090 says hi.")], models=["qwen3:14b", "qwen3:8b"]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url, num_ctx=8192),
                            tools=[cmd, upload])

        async def go():
            ask_web(mod, b, 1, "hello", backend="rtx5090:qwen3:8b")
            assert await answered(mod, WEB, "The 5090 says hi.")

        with caplog.at_level(logging.INFO):
            run(go())
        (req,) = fake.requests
    assert req["model"] == "qwen3:8b" and req["options"]["num_ctx"] == 8192
    assert [t["function"]["name"] for t in req["tools"]] == ["retro_command"], \
        "fleet tools only: no host-file tools for a 5090 model"
    assert "confirm" not in req["tools"][0]["function"]["parameters"]["properties"], \
        "a 5090 model is not offered confirm=true"
    assert chat_text(mod, WEB) == "The 5090 says hi." and mod.claude_prompts == []
    assert all("backend" not in c for c in outbox(mod, WEB).values()), \
        "no note: the bridge keeps labelling the reply rtx5090:qwen3:8b"
    lines = [r.getMessage() for r in caplog.records]
    assert f"host={WEB} seq=1: web prompt (5 chars) -> rtx5090:qwen3:8b" in lines


def test_an_unlisted_5090_model_is_not_configured_and_the_default_answers(tmp_path, monkeypatch,
                                                                         local_mod):
    with FakeOpenAI([ds_answer("DeepSeek here.")], key=KEY) as ds, \
            FakeOllama([qwen_answer("never")], models=["qwen3:14b"]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url, ds.url))

        async def go():
            ask_web(mod, b, 1, "q", backend="rtx5090:llama3:70b")
            assert await answered(mod, WEB, "DeepSeek here.")

        run(go())
        assert fake.requests == [] and "llama3:70b" not in fake.shows
    assert chat_text(mod, WEB) == ("[The model 'rtx5090:llama3:70b' is not configured on the "
                                   "fleet brain - answering with DeepSeek V4.1 Flash on SPARK.]\n"
                                   "DeepSeek here.")
    note = outbox(mod, WEB)[f"{WEB}-1-000000.json"]
    assert note["backend"] == "spark-deepseek", "the bridge relabels the reply"


@pytest.mark.parametrize("asked", ["rtx5090", "rtx5090:qwen3:14b"])
def test_the_placeholder_or_a_model_on_a_down_server_falls_back_to_claude_with_a_note(
        tmp_path, monkeypatch, local_mod, caplog, asked):
    """The note names the GROUP (groupLabel), not the entry's own label."""
    mod, b = make_brain(tmp_path, monkeypatch, local_mod,
                        grouped(refused_url(), label="Ollama on the host"))

    async def go():
        ask_web(mod, b, 1, "q", backend=asked)
        assert await answered(mod, WEB, "claude answered\n")

    with caplog.at_level(logging.WARNING):
        run(go())
    assert chat_text(mod, WEB) == ("[RTX 5090 is not answering right now (unreachable: connection "
                                   "refused) - answering with Claude.]\nclaude answered\n")
    assert outbox(mod, WEB)[f"{WEB}-1-000000.json"]["backend"] == "claude"
    assert mod.claude_prompts == ["q"]
    assert any(f"host={WEB}: rtx5090 has no model that can answer (unreachable: connection "
               "refused) - answering with claude" in r.getMessage() for r in caplog.records)


def test_a_listed_model_whose_server_went_down_falls_back_like_any_local_model(
        tmp_path, monkeypatch, local_mod):
    fake = FakeOllama([qwen_answer("First, from the 5090.")], models=["qwen3:14b"]).__enter__()
    try:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url))

        async def go():
            ask_web(mod, b, 1, "q1", backend="rtx5090:qwen3:14b")
            assert await answered(mod, WEB, "First, from the 5090.")
            await asyncio.to_thread(fake.__exit__, None, None, None)
            with mod.backends._probe_lock:
                mod.backends._probe_cache.pop(fake.url, None)   # the 60 s window has passed
            ask_web(mod, b, 2, "q2", backend="rtx5090:qwen3:14b")
            assert await answered(mod, WEB, "claude answered\n")

        run(go())
    finally:
        fake.server.server_close()
    text = chat_text(mod, WEB)
    assert text.startswith("First, from the 5090.")
    assert ("[qwen3:14b is not answering right now (unreachable: connection refused) - "
            "answering with Claude.]\nclaude answered\n") in text
    (to_claude,) = mod.claude_prompts
    assert "qwen3:14b: First, from the 5090." in to_claude, "Claude is handed what the 5090 said"


# --- one model's failure is that model's, not its server's (2026-12-01 review) -------------

GEMMA_500 = {"status": 500, "body": {"error": "llama runner process has terminated: error "
                                              "loading model: unknown model architecture: 'gemma4'"}}


def test_one_5090_models_failure_holds_that_model_and_not_its_server(B, tmp_path):
    """An auto entry's models share ONE server, so what failed decides what is held:
    the server answered and this model's request failed (HTTP 404/500, an error in
    the stream) -> that model alone, with its own reason; the server could not be
    reached (server=True) -> every model on it. A fixed backend is one model on its
    server and is marked as a whole, exactly as before."""
    with FakeOllama(models=["gemma4:31b", "qwen3:8b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        gemma = cfg.resolve("rtx5090:gemma4:31b").backend
        qwen = cfg.resolve("rtx5090:qwen3:8b").backend
        why = "HTTP 500 from 127.0.0.1: llama runner process has terminated"
        B.mark_unavailable(gemma, why)
        assert B.backend_available(gemma, cached_only=True) == (False, why), \
            "held, with its own reason - not 'unreachable'"
        assert B.backend_available(qwen, cached_only=True) == (True, ""), "its siblings stay"
        assert B.auto_models(cfg.auto_entry("rtx5090"), cached_only=True).ok, "the server is up"
        assert cfg.resolve("rtx5090:gemma4:31b", refresh=False).backend == gemma, \
            "still routed: the brain's note then names gemma4:31b and its own error"
        B.mark_unavailable(qwen, "connection refused at 127.0.0.1:11434", server=True)
        for b in (gemma, qwen):
            assert B.backend_available(b, cached_only=True) == (
                False, "unreachable: connection refused at 127.0.0.1:11434"), b.id
        B.clear_probe_cache()
        fixed = B.load_config(write(tmp_path, {"backends": [CLAUDE, {
            "id": "fixed", "kind": "ollama", "url": fake.url, "model": "qwen3:8b"}]},
            "fixed.json")).get("fixed")
        B.mark_unavailable(fixed, "HTTP 502 from 127.0.0.1: bad gateway")
        assert B.backend_available(fixed, cached_only=True) == (
            False, "unreachable: HTTP 502 from 127.0.0.1: bad gateway"), "a fixed backend: as before"


def test_a_5090_model_that_went_silent_is_held_alone_and_only_its_own_canary_frees_it(B, tmp_path):
    """The silence hold was the SERVER's: any 5090 model's answer cleared a hung model's
    record (so it never escalated and cost its full timeout_s again), and the canary
    asked whichever model came next. The record is the model's own now."""
    with FakeOllama([{"status": 500, "body": {"error": "still hung"}}],
                    models=["gemma4:31b", "qwen3:8b"]) as fake:
        cfg = B.load_config(write(tmp_path, grouped(fake.url)))
        gemma = cfg.resolve("rtx5090:gemma4:31b").backend
        qwen = cfg.resolve("rtx5090:qwen3:8b").backend
        B.mark_unavailable(gemma, "127.0.0.1:11434 went silent for 300 s", silent=True)
        assert (B.silent_level(gemma), B.silent_level(qwen)) == (1, 0)
        assert B.backend_available(qwen) == (True, ""), "its siblings are not held"
        assert B.backend_available(gemma, cached_only=True) == (
            False, "127.0.0.1:11434 went silent for 300 s")
        B.mark_answered(qwen)                         # another model answers meanwhile
        assert B.silent_level(gemma) == 1, "another model's answer does not free it"
        assert fake.requests == []
        key = B._model_key(gemma)
        with B._probe_lock:                           # its 5-minute hold runs out
            _, ok, w = B._probe_cache[key]
            B._probe_cache[key] = (time.monotonic() - 1, ok, w)
        assert B.backend_available(gemma) == (False, "a 1-token test request got HTTP 500")
        (canary,) = fake.requests
        assert canary["model"] == "gemma4:31b" and canary["options"]["num_predict"] == 1, \
            "the canary asks the model that went silent"
        assert (B.silent_level(gemma), B.silent_level(qwen)) == (2, 0), "held again, twice as long"
        assert B.backend_available(qwen) == (True, "")
        B.mark_answered(gemma)
        assert B.silent_level(gemma) == 0, "its own answer clears it"


def test_a_5090_model_that_cannot_load_does_not_take_the_others_down(tmp_path, monkeypatch,
                                                                      local_mod):
    """/api/show reports "tools" from a model's metadata whether or not the installed
    Ollama can load it (a new family on an older build answers HTTP 500). Claude
    answers for THAT model with a note naming it and its own error; another 5090 model
    picked next is answered by the 5090 (it used to get Claude, with a note blaming it
    for the first model's error); the broken one is held for its window."""
    def by_model(body):
        return GEMMA_500 if body.get("model") == "gemma4:31b" else qwen_answer("qwen3:8b answers.")

    with FakeOllama([by_model] * 4, models=["gemma4:31b", "qwen3:8b"]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url))

        async def go():
            ask_web(mod, b, 1, "q1", backend="rtx5090:gemma4:31b")
            assert await answered(mod, WEB, "claude answered\n")
            ask_web(mod, b, 2, "q2", backend="rtx5090:qwen3:8b")
            assert await answered(mod, WEB, "qwen3:8b answers.")
            ask_web(mod, b, 3, "q3", backend="rtx5090:gemma4:31b")
            assert await until(lambda: chat_text(mod, WEB).count("claude answered") == 2
                               and not list(mod.PROCESSING.glob(f"{WEB}-*.json")), 10.0)

        run(go())
        models = [r["model"] for r in fake.requests]
        netloc = fake.url[len("http://"):]
    assert models == ["gemma4:31b", "qwen3:8b"], \
        "qwen3:8b was asked (and answered); gemma4:31b was held, not asked again"
    note = (f"[gemma4:31b is not answering right now (HTTP 500 from {netloc}: llama runner "
            "process has terminated: error loading model: unknown model architecture: 'gemma4') "
            "- answering with Claude.]\n")
    text = chat_text(mod, WEB)
    assert text.count(note) == 2 and "qwen3:8b answers." in text
    assert "qwen3:8b is not answering" not in text
    for seq, label in ((1, "claude"), (3, "claude")):
        notes = [c for n, c in outbox(mod, WEB).items() if n.startswith(f"{WEB}-{seq}-")
                 and "backend" in c]
        assert notes and all(c["backend"] == label for c in notes), seq
    assert not any("backend" in c for n, c in outbox(mod, WEB).items()
                   if n.startswith(f"{WEB}-2-")), "the 5090's own reply carries no note"


def test_a_5090_server_that_cannot_be_reached_is_down_for_every_model(tmp_path, monkeypatch,
                                                                       local_mod):
    """A refused connection is the SERVER's failure: every model on it is held, so
    the next 5090 model asked is answered by Claude at once instead of failing too."""
    fake = FakeOllama([], models=["gemma4:31b", "qwen3:8b"]).__enter__()
    try:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url))
        assert run(b.router.pick_async(WEB, "rtx5090:gemma4:31b"))[0].id == "rtx5090:gemma4:31b"
    finally:
        fake.__exit__(None, None, None)    # Ollama stops; its list ("up") is still cached
    netloc = fake.url[len("http://"):]

    async def go():
        ask_web(mod, b, 1, "q1", backend="rtx5090:gemma4:31b")
        assert await answered(mod, WEB, "claude answered\n")

    run(go())
    assert chat_text(mod, WEB) == (f"[gemma4:31b is not answering right now (connection refused "
                                   f"at {netloc}) - answering with Claude.]\nclaude answered\n")
    qwen = mod.BACKENDS.current().resolve("rtx5090:qwen3:8b", refresh=False).backend
    assert qwen is not None, "on the last list"
    assert mod.backends.backend_available(qwen, cached_only=True) == (
        False, f"unreachable: connection refused at {netloc}"), "the whole server is down"


def test_without_a_fallback_the_placeholder_is_answered_by_the_default_with_a_note(
        tmp_path, monkeypatch, local_mod):
    cfg = grouped(refused_url(), label="Ollama on the host")
    cfg.pop("fallback")
    cfg["default"] = "claude"
    mod, b = make_brain(tmp_path, monkeypatch, local_mod, cfg)

    async def go():
        ask_web(mod, b, 1, "q", backend="rtx5090")
        assert await answered(mod, WEB, "claude answered\n")

    run(go())
    assert chat_text(mod, WEB) == ("[RTX 5090 is not answering right now (unreachable: connection "
                                   "refused) - answering with Claude.]\nclaude answered\n")


def test_a_retro_pc_without_a_pick_gets_the_default(tmp_path, monkeypatch, local_mod):
    """An older retro_chat sends no pick (no "backend" in the inbox file): the
    default answers and nothing else is even looked up."""
    with FakeOpenAI([ds_answer("DeepSeek for the box.")], key=KEY) as ds, \
            FakeOllama([], models=["qwen3:14b"]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url, ds.url))

        async def go():
            ask_box(mod, b, 1, "is the fleet up?")
            assert await answered(mod, BOX, "DeepSeek for the box.")

        run(go())
        assert fake.requests == [] and fake.tag_hits == 0
        assert ds.requests[0]["model"] == DS_MODEL


def ask_box_with(mod, b, seq, text, backend):
    """A retro_chat 0.17.0+ prompt: the daemon put the start-up pick in "backend"."""
    put_prompt(mod, BOX, seq, text, backend=backend)
    b.dispatch()


def test_a_retro_pc_picking_the_5090_group_gets_its_first_listed_model(
        tmp_path, monkeypatch, local_mod):
    with FakeOpenAI([], key=KEY) as ds, \
            FakeOllama([qwen_answer("5090 for the box.")],
                       models=["qwen3:8b", "qwen3:14b"]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod,
                            grouped(fake.url, ds.url, include=["qwen3:14b", "*"]))
        r = b.router
        got = run(r.pick_async(BOX, "@rtx5090"))[0]
        assert (got.id, got.model) == ("rtx5090:qwen3:14b", "qwen3:14b")

        async def go():
            ask_box_with(mod, b, 1, "hi", "@rtx5090")
            assert await answered(mod, BOX, "5090 for the box.")

        run(go())
        assert ds.requests == [] and fake.requests[0]["model"] == "qwen3:14b"


def test_a_retro_pc_picking_claude_or_a_model_id_gets_it(tmp_path, monkeypatch, local_mod):
    with FakeOpenAI([], key=KEY) as ds, FakeOllama([], models=["qwen3:14b"]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url, ds.url))
        r = b.router
        assert r.pick(BOX, "@claude")[1] == r.claude_route
        assert run(r.pick_async(BOX, "@spark"))[0].id == "spark-deepseek"
        assert run(r.pick_async(BOX, "rtx5090:qwen3:14b"))[0].id == "rtx5090:qwen3:14b"
        chosen, _, note = r.pick(BOX, "@nosuchgroup")
        assert chosen.id == "spark-deepseek" and "not configured" in note

        async def go():
            ask_box_with(mod, b, 1, "hello", "@claude")
            assert await answered(mod, BOX, "claude answered\n")

        run(go())
        assert ds.requests == [] and fake.requests == []


def test_an_upper_case_model_answers_a_retro_pc_and_a_web_chat_by_its_listed_name(
        tmp_path, monkeypatch, local_mod, caplog):
    """A retro PC sends the lower-case id (retro_chat and the daemon take nothing
    else); the brain itself takes any case (a web chat here asks with the name as
    listed). Both are answered by that model, asked for by its EXACT name, with no
    "not configured" note."""
    with FakeOpenAI([], key=KEY) as ds, \
            FakeOllama([qwen_answer("The 5090 answered."), qwen_answer("The 5090 answered.")],
                       models=["qwen3:14b", *UPPER]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url, ds.url))

        async def go():
            ask_box_with(mod, b, 1, "hi", "rtx5090:qwen3:4b-instruct-2507-q4_k_m")
            ask_web(mod, b, 1, "hello", backend="rtx5090:openbmb/minicpm5-2b:q4_K_M")
            assert await answered(mod, BOX, "The 5090 answered.")
            assert await answered(mod, WEB, "The 5090 answered.")

        with caplog.at_level(logging.INFO):
            run(go())
        asked = sorted(r["model"] for r in fake.requests)
    assert asked == sorted(UPPER), "the API call carries the name as the server lists it"
    assert ds.requests == [] and mod.claude_prompts == []
    assert "not configured" not in chat_text(mod, BOX) + chat_text(mod, WEB)
    assert all("backend" not in c for c in outbox(mod, WEB).values()), \
        "no note: the bridge's own label (the lower-case id) stands"
    lines = [r.getMessage() for r in caplog.records]
    assert f"host={WEB} seq=1: web prompt (5 chars) -> rtx5090:openbmb/minicpm5-2b:q4_k_m" in lines


def test_a_retro_pc_picking_the_5090_while_it_is_down_gets_the_fallback_with_a_note(
        tmp_path, monkeypatch, local_mod):
    with FakeOpenAI([], key=KEY) as ds:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(refused_url(), ds.url))

        async def go():
            ask_box_with(mod, b, 1, "hi", "@rtx5090")
            assert await answered(mod, BOX, "claude answered\n")

        run(go())
        text = chat_text(mod, BOX)
        assert "RTX 5090" in text and "answering with Claude" in text

def test_the_router_reads_the_list_off_the_event_loop_and_pick_alone_never_does(
        tmp_path, monkeypatch, local_mod):
    with FakeOllama([], models=["qwen3:14b"]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url))
        r = b.router
        chosen, _, note = r.pick(WEB, "rtx5090:qwen3:14b")
        assert fake.tag_hits == 0, "pick() never touches the network (it runs on the loop)"
        assert chosen.id == "claude" and "have not been listed yet" in note, \
            "unread list: the fallback answers - never a guess at the model"
        calls = []
        real = mod.backends.auto_models

        def spy(*a, **k):
            import threading
            calls.append((threading.current_thread() is threading.main_thread(),
                          k.get("cached_only", False)))
            return real(*a, **k)
        monkeypatch.setattr(mod.backends, "auto_models", spy)
        chosen, route, note = run(r.pick_async(WEB, "rtx5090:qwen3:14b"))
        assert chosen.id == "rtx5090:qwen3:14b" and note is None
        assert isinstance(route[2], local_mod.OllamaPool) and route[2].backend.model == "qwen3:14b"
        reads = [on_main for on_main, cached_only in calls if not cached_only]
        assert reads and not any(reads), "every read of the server ran in a thread"
        assert r.pick(WEB, "rtx5090:qwen3:14b")[0].id == "rtx5090:qwen3:14b", "cached now"
        assert run(r.pick_async(WEB, "rtx5090:qwen3:14b"))[2] is None
        assert r.pick(WEB, "rtx5090:qwen3:14b")[1][2] is route[2], "one pool per model"


def test_a_router_bug_while_resolving_answers_with_the_default(tmp_path, monkeypatch, local_mod,
                                                              caplog):
    with FakeOllama([], models=["qwen3:14b"]) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url))
        cfg = b.router.registry.current()

        class Broken:
            def __getattr__(self, name):
                return getattr(cfg, name)

            def resolve(self, *a, **k):
                raise RuntimeError("router bug")
        monkeypatch.setattr(b.router.registry, "current", lambda: Broken())
        with caplog.at_level(logging.ERROR):
            chosen, _, note = run(b.router.pick_async(WEB, "rtx5090:qwen3:14b"))
    assert chosen.id == "spark-deepseek"
    assert note.startswith("[The model 'rtx5090:qwen3:14b' is not configured")
    assert any("resolving backend" in r.getMessage() for r in caplog.records)


# --- a config without the new keys: the brain routes exactly as before ------------------

def test_a_brain_with_the_old_config_routes_as_before(tmp_path, monkeypatch, local_mod):
    with FakeOpenAI([ds_answer("DeepSeek here.")], key=KEY) as ds:
        old = {"default": "spark-deepseek", "fallback": "claude",
               "backends": [spark(ds.url), CLAUDE]}
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, old)
        r = b.router
        assert r.pick(WEB, "spark-deepseek")[0].id == "spark-deepseek"
        assert r.pick(WEB, "claude")[0].id == "claude"
        chosen, _, note = run(r.pick_async(WEB, "rtx5090:qwen3:14b"))
        assert chosen.id == "spark-deepseek"
        assert note == ("[The model 'rtx5090:qwen3:14b' is not configured on the fleet brain - "
                        "answering with DeepSeek V4.1 Flash on SPARK.]\n")
        assert r.pick(BOX)[0].id == "spark-deepseek"


# --- the brain and the registry agree on every id the bridge can advertise -----------------

def test_every_row_the_site_is_offered_routes_to_that_row(tmp_path, monkeypatch, local_mod, B):
    """Whatever describe_for_site() lists, the brain answers with: a model row with
    that model, the placeholder with the fallback (never a model), Claude with Claude."""
    with FakeOllama([], models=list(HOST_MODELS), capabilities=HOST_MODELS) as fake:
        cfg_json = grouped(fake.url)
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, json.loads(json.dumps(cfg_json)))
        rows = B.describe_for_site(B.load_config(write(tmp_path, cfg_json, "same.json")),
                                   timeout=2.0)
        r = b.router
        for row in rows:
            chosen, _, note = run(r.pick_async(WEB, row["id"]))
            if row["kind"] == "ollama":
                assert chosen.id == row["id"] and chosen.model == row["model"] and note is None
            else:
                assert chosen.id == row["id"]
        assert [row["id"] for row in rows][1:-1] == [f"rtx5090:{m.lower()}" for m in HOST_OFFER]


def test_random_requested_ids_never_select_an_unlisted_model(tmp_path, monkeypatch, local_mod):
    """Requests in ANY case (an id is compared lower-cased): a hit is only ever a
    listed model, its id the request lower-cased, its model the name as listed."""
    rnd = random.Random(5090)
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:._/-"
    models = ["qwen3:14b", "qwen3:8b", "qwen3:4b-Q4_K_M"]
    with FakeOllama([], models=models) as fake:
        mod, b = make_brain(tmp_path, monkeypatch, local_mod, grouped(fake.url))
        r = b.router
        listed = {"rtx5090:qwen3:14b", "rtx5090:qwen3:8b", "rtx5090:qwen3:4b-q4_k_m"}
        assert run(r.pick_async(WEB, "rtx5090:qwen3:8b"))[0].id == "rtx5090:qwen3:8b"
        hits = 0
        for _ in range(600):
            tail = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 20)))
            asked = rnd.choice(["rtx5090:", "rtx5090", "rtx5090:qwen3", "rtx5090:qwen3:1",
                                "RTX5090:QWEN3:", "Rtx5090:Qwen3:4b-q4_", "rtx5090:qwen3:4B-Q"]) + tail
            chosen, _, _ = r.pick(WEB, asked)
            assert chosen.id in listed | {"spark-deepseek", "claude"}, asked
            if chosen.id in listed:
                assert asked.lower() == chosen.id and chosen.model in models, asked
                hits += 1
        assert set(fake.shows) <= set(models)
        assert r.pick(WEB, "rtx5090:qwen3:14b")[0].id == "rtx5090:qwen3:14b"
        for asked in ("rtx5090:qwen3:4b-q4_k_m", "rtx5090:qwen3:4b-Q4_K_M", "RTX5090:QWEN3:4B-Q4_K_M"):
            chosen = r.pick(WEB, asked)[0]
            assert (chosen.id, chosen.model) == ("rtx5090:qwen3:4b-q4_k_m", "qwen3:4b-Q4_K_M"), asked
