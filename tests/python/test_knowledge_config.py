"""knowledge/config.py + the public policy sources.json (scripts/knowledge/
DESIGN.md §3): paths, the public/override merge, private files.

The public policy ships in a PUBLIC repository, so it is also checked here
for the one thing it must never do: name a repository outside the public set.
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kc  # noqa: E402

PUBLIC_REPOS = {"retro-agent", "retro-3dfx", "retro3dfx-gl", "retro3dfx-glide", "omen-fan-control"}
SPOOL_RE = re.compile(r"^\d+-[0-9a-z]{6}\.json$")


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    for k in ("RETRO_KNOWLEDGE_HOME", "RETRO_KNOWLEDGE_SOCK", "RETRO_KNOWLEDGE_STATUS",
              "RETRO_KNOWLEDGE_CONFIG", "RETRO_CHAT_ROOT"):
        monkeypatch.delenv(k, raising=False)


def test_public_policy_names_only_public_repositories():
    pub = json.load(open(kc.PUBLIC_CONFIG, encoding="utf-8"))
    names = {r["name"] for r in pub["sources"]["repos"]}
    assert names == PUBLIC_REPOS
    assert not any("mirror" in r for r in pub["sources"]["repos"])
    assert pub["visibility"]["default_override_repo"] == "admin"


def test_missing_override_is_public_only(tmp_path):
    cfg = kc.load_config(tmp_path / "absent.json")
    assert {r["name"] for r in cfg["sources"]["repos"]} == PUBLIC_REPOS


def test_override_merges_named_lists_by_name_and_replaces_other_lists(tmp_path, monkeypatch):
    monkeypatch.setenv("KTESTDIR", str(tmp_path / "x"))
    ov = tmp_path / "ov.json"
    ov.write_text(json.dumps({
        "search": {"max_terms": 7, "stopwords": ["only"]},
        "sources": {
            "repos": [{"name": "retro-agent", "path": "$KTESTDIR/ra", "refs": ["HEAD"]},
                      {"name": "example-private-repo", "path": "~/dev/epr", "class": "own"}],
            "opnotes": [{"name": "dev", "dir": "~/notes", "visibility": "all", "deny": ["MEMORY"]}],
        }}))
    cfg = kc.load_config(ov)
    repos = {r["name"]: r for r in cfg["sources"]["repos"]}
    assert set(repos) == PUBLIC_REPOS | {"example-private-repo"}
    assert repos["retro-agent"]["path"] == str(tmp_path / "x" / "ra")        # replaced + expanded
    assert repos["retro-agent"]["refs"] == ["HEAD"]
    assert repos["example-private-repo"]["path"] == os.path.expanduser("~/dev/epr")
    assert cfg["search"]["max_terms"] == 7 and cfg["search"]["stopwords"] == ["only"]
    assert cfg["search"]["rrf_k"] == 60                                     # untouched keys stay
    assert {o["name"] for o in cfg["sources"]["opnotes"]} >= {"dev"}


@pytest.mark.parametrize("body", ["{not json", "[]", "\"text\""])
def test_invalid_override_is_a_config_error(tmp_path, body):
    ov = tmp_path / "ov.json"
    ov.write_text(body)
    with pytest.raises(kc.ConfigError):
        kc.load_config(ov)


def test_paths_follow_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "h"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "s.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "st.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "c.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))
    assert str(kc.home()) == str(tmp_path / "h")
    assert str(kc.sock_path()) == str(tmp_path / "s.sock")
    assert str(kc.status_path()) == str(tmp_path / "st.json")
    assert str(kc.override_path()) == str(tmp_path / "c.json")
    assert str(kc.chat_root()) == str(tmp_path / "chat")
    assert str(kc.db_path("memory")) == str(tmp_path / "h" / "memory.db")
    assert str(kc.db_path("index", tmp_path / "o")) == str(tmp_path / "o" / "index.db")
    assert str(kc.spool_dir()) == str(tmp_path / "h" / "spool")


def test_runtime_dir_refuses_an_xdg_dir_owned_by_someone_else(tmp_path, monkeypatch):
    mine = tmp_path / "xdg"
    mine.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(mine))
    assert str(kc.runtime_dir()) == str(mine / "retro-knowledge")
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/")        # owned by root, not the fleet user
    if os.getuid() != 0:
        assert str(kc.runtime_dir()) == "/run/user/%d/retro-knowledge" % kc.fleet_uid()


def test_private_dir_and_files(tmp_path):
    d = kc.ensure_private_dir(tmp_path / "a" / "b")
    assert stat.S_IMODE(os.stat(d).st_mode) == 0o700 and kc.is_private(d)
    os.chmod(d, 0o755)
    assert not kc.is_private(d)
    kc.ensure_private_dir(d)
    assert kc.is_private(d)
    f = d / "x.db"
    f.write_text("x")
    os.chmod(f, 0o644)
    for suffix in ("-wal", "-shm"):
        (d / ("x.db" + suffix)).write_text("")
    kc.private_file(f)
    for p in (f, d / "x.db-wal", d / "x.db-shm"):
        assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


def test_atomic_write_is_whole_private_and_never_looks_like_a_spool_record(tmp_path, monkeypatch):
    target = tmp_path / "1700000000000-abc123.json"
    seen = []
    real_replace = os.replace

    def spy(src, dst):
        seen.append(os.path.basename(src))
        return real_replace(src, dst)

    monkeypatch.setattr(kc.os, "replace", spy)
    kc.atomic_write(target, b'{"a": 1}')
    assert target.read_bytes() == b'{"a": 1}'
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o600
    assert seen and not SPOOL_RE.match(seen[0])          # the temp name is never picked up mid-write
    kc.atomic_write(target, "text", mode=0o644)
    assert target.read_text() == "text" and stat.S_IMODE(os.stat(target).st_mode) == 0o644


def test_get_walks_dotted_paths():
    cfg = {"a": {"b": {"c": 3}}, "x": None}
    assert kc.get(cfg, "a.b.c") == 3
    assert kc.get(cfg, "a.z", "d") == "d"
    assert kc.get(cfg, "x.y", 1) == 1
