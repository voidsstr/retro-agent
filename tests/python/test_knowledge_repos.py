"""knowledge/sources/repos.py: repositories are read from git OBJECTS only
(scripts/knowledge/DESIGN.md §6.3). What must hold: nothing in the repo is
written; the selection rules (generic, never-read, include / changed-since /
exclude / exclude_except, '**/' matching zero directories); the newest ref
wins unless the refs diverged; a linked worktree is never read; incremental
by blob sha; a failed read keeps the previous doc; deletes only after a
complete listing and within the floor; a failed mirror fetch keeps its docs.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import ctx as kctx  # noqa: E402
from knowledge.sources import repos  # noqa: E402

GENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
            GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def g(repo, *args, date=None):
    env = dict(GENV)
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env).stdout.decode()


def commit(repo, files: dict, msg="c", date=None, delete=()):
    for rel, content in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content)
    for rel in delete:
        (repo / rel).unlink()
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", msg, date=date)
    return g(repo, "rev-parse", "HEAD").strip()


BASE = {
    "README.md": "# Project\n\nThe retro fleet's tools.\n\n## Build\n\nRun make.\n",
    "src/agent.c": "int main(void) {\n    return 0;\n}\n",
    "src/util.py": "def helper():\n    return 1\n",
    "node_modules/x/index.js": "module.exports = 1;\n",
    "package-lock.json": "{}\n",
    "web/app.min.js": "var a=1;\n",
    "data/shots.csv": "a,b\n1,2\n",
    "big.txt": "x" * (1 << 20) + "y\n",
    "logo.dat": "binary-ish\n",
    "blob.c": b"\x00\x01\x02 not text",
    ".env": "TOKEN=abc\n",
    "notes/password-list.txt": "hunter2\n",
    "evidence/run1/log.c": "/* raw evidence */\n",
    "evidence/run1/README.md": "# What run1 showed\n",
    "deep/a/evidence-2/b/summary.md": "# deep evidence summary\n",
    "legacy.c": "/* caf\xe9 */\n".encode("cp1252"),
    "crlf.c": b"int a;\r\nint b;\r\n",
}


def mkrepo(tmp_path, name="proj", files=None):
    repo = tmp_path / name
    repo.mkdir()
    g(repo, "init", "-q", "-b", "master")
    commit(repo, files or BASE, date="2026-01-01T00:00:00")
    g(repo, "update-ref", "refs/remotes/origin/master", "HEAD")
    return repo


def mkctx(tmp_path, repo_entries):
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    cfg["sources"]["repos"] = repo_entries
    return kctx.Ctx.make_for_tests(tmp_path / "home", cfg)


def entry(repo, **kw):
    e = {"name": "proj", "path": str(repo), "refs": ["origin/master", "HEAD"], "class": "retro", "visibility": "all"}
    e.update(kw)
    return e


def tree_state(repo):
    """Everything git could have touched: the index, refs, HEAD, config, the
    object store listing and the working tree."""
    h = hashlib.sha1()
    for root, dirs, files in os.walk(repo):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(root, f)
            st = os.stat(p)
            h.update(f"{os.path.relpath(p, repo)}:{st.st_size}:{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def test_selection_rules_and_nothing_written(tmp_path):
    repo = mkrepo(tmp_path)
    before = tree_state(repo)
    ctx = mkctx(tmp_path, [entry(repo, exclude=["**/evidence*/**"], exclude_except=["**/evidence*/**/*.md"])])
    out = repos.run(ctx)
    assert out["errors"] == [] and out["repos"]["proj"]["status"] == "ok"
    got = sorted(r.split(":", 2)[2] for r in ctx.index.refs("repo:proj:"))
    assert got == ["README.md", "crlf.c", "deep/a/evidence-2/b/summary.md", "evidence/run1/README.md",
                   "legacy.c", "src/agent.c", "src/util.py"]
    assert tree_state(repo) == before                  # no index refresh, no lock, no write of any kind
    d = ctx.index.doc("repo:proj:README.md", unfiltered=True)
    assert d["wclass"] == "repo-md" and d["trusted"] == 1 and d["inject"] == 1 and d["visibility"] == "all"
    assert d["title"] == "proj:README.md" and d["ts"] is None
    assert ctx.index.doc("repo:proj:src/agent.c", unfiltered=True)["wclass"] == "repo-code"
    assert "café" in ctx.index.doc("repo:proj:legacy.c", unfiltered=True)["text"]
    assert "\r" not in ctx.index.doc("repo:proj:crlf.c", unfiltered=True)["text"]


def test_include_and_changed_since(tmp_path):
    repo = mkrepo(tmp_path)
    since = g(repo, "rev-parse", "HEAD").strip()
    commit(repo, {"src/agent.c": "int main(void) { return 1; }\n", "other/new.py": "x = 1\n"})
    g(repo, "update-ref", "refs/remotes/origin/master", "HEAD")
    ctx = mkctx(tmp_path, [entry(repo, include=["README.md"], include_changed_since=since)])
    repos.run(ctx)
    assert sorted(r.split(":", 2)[2] for r in ctx.index.refs("repo:proj:")) == ["README.md", "other/new.py",
                                                                              "src/agent.c"]


def test_a_bad_changed_since_indexes_what_it_can_and_deletes_nothing(tmp_path):
    repo = mkrepo(tmp_path)
    ctx = mkctx(tmp_path, [entry(repo)])
    repos.run(ctx)
    n = len(ctx.index.refs("repo:proj:"))
    # Every file but crlf.c by glob: one stale doc, inside the floor - so only the rule keeps it.
    inc = ["README.md", "src/**", "legacy.c", "blob.c", "evidence/**", "deep/**"]
    ctx.cfg["sources"]["repos"] = [entry(repo, include=inc, include_changed_since="0" * 40)]
    out = repos.run(ctx)
    assert any("changed-since" in e for e in out["errors"]) and out["deleted"] == 0
    assert len(ctx.index.refs("repo:proj:")) == n == 8    # the partial selection deleted nothing


def test_incremental_by_blob_then_change_and_delete(tmp_path):
    repo = mkrepo(tmp_path)
    ctx = mkctx(tmp_path, [entry(repo)])
    first = repos.run(ctx)
    assert first["upserted"] == 8                     # 9 selected, one of them binary
    again = repos.run(ctx)
    assert again["upserted"] == 0 and again["skipped"] == 8
    commit(repo, {"src/util.py": "def helper():\n    return 2\n"}, delete=["crlf.c"])
    g(repo, "update-ref", "refs/remotes/origin/master", "HEAD")
    out = repos.run(ctx)
    assert out["upserted"] == 1 and out["deleted"] == 1
    assert "return 2" in ctx.index.doc("repo:proj:src/util.py", unfiltered=True)["text"]


def test_a_mass_disappearance_is_refused_unless_forced(tmp_path):
    repo = mkrepo(tmp_path)
    ctx = mkctx(tmp_path, [entry(repo)])
    repos.run(ctx)
    commit(repo, {}, delete=["src/agent.c", "src/util.py", "legacy.c"])
    g(repo, "update-ref", "refs/remotes/origin/master", "HEAD")
    out = repos.run(ctx)
    assert out["deleted"] == 0 and "repo:proj:deletion-floor" in out["errors"]
    forced = repos.run(ctx, floor=1.0)
    assert forced["deleted"] == 3


def test_newest_ref_wins_and_diverged_falls_back_to_the_first(tmp_path):
    repo = mkrepo(tmp_path)
    commit(repo, {"local.md": "# unpushed\n"}, date="2026-02-01T00:00:00")   # HEAD ahead of origin/master
    ctx = mkctx(tmp_path, [entry(repo)])
    out = repos.run(ctx)
    assert out["repos"]["proj"]["ref"] == "HEAD" and out["repos"]["proj"]["status"] == "ok"
    assert ctx.index.doc("repo:proj:local.md", unfiltered=True) is not None
    # origin/master moves on elsewhere: the refs have diverged; what was pushed wins.
    g(repo, "checkout", "-q", "-b", "other", "origin/master")
    commit(repo, {"pushed.md": "# pushed\n"}, date="2026-01-15T00:00:00")
    g(repo, "update-ref", "refs/remotes/origin/master", "HEAD")
    g(repo, "checkout", "-q", "master")
    out = repos.run(ctx)
    assert out["repos"]["proj"]["ref"] == "origin/master" and out["repos"]["proj"]["status"] == "diverged"
    assert ctx.index.doc("repo:proj:pushed.md", unfiltered=True) is not None


def test_a_linked_worktree_is_never_read(tmp_path):
    repo = mkrepo(tmp_path)
    wt = tmp_path / "elsewhere" / "topic"
    g(repo, "worktree", "add", "-q", "-b", "topic", str(wt))
    ctx = mkctx(tmp_path, [entry(wt)])
    out = repos.run(ctx)
    assert out["repos"]["proj"]["status"] == "linked-worktree" and ctx.index.refs("repo:proj:") == {}
    marked = tmp_path / "x" / ".claude" / "worktrees" / "t"
    g(repo, "clone", "-q", str(repo), str(marked))
    out = repos.run(mkctx(tmp_path, [entry(marked)]))
    assert out["repos"]["proj"]["status"] == "linked-worktree-path"


def test_a_failed_read_keeps_the_previous_doc(tmp_path, monkeypatch):
    repo = mkrepo(tmp_path)
    ctx = mkctx(tmp_path, [entry(repo)])
    repos.run(ctx)
    commit(repo, {"src/agent.c": "int main(void) { return 9; }\n"})
    g(repo, "update-ref", "refs/remotes/origin/master", "HEAD")
    real = repos.CatFile.get

    def flaky(self, sha):
        if sha == g(repo, "rev-parse", "HEAD:src/agent.c").strip():
            raise repos.GitError("cat-file: timed out")
        return real(self, sha)
    monkeypatch.setattr(repos.CatFile, "get", flaky)
    out = repos.run(ctx)
    assert out["repos"]["proj"]["failed_reads"] == 1 and out["deleted"] == 0
    assert "return 0" in ctx.index.doc("repo:proj:src/agent.c", unfiltered=True)["text"]
    monkeypatch.setattr(repos.CatFile, "get", real)
    assert repos.run(ctx)["upserted"] == 1             # retried next pass: the cursor was not advanced


def test_an_unreadable_repo_deletes_nothing(tmp_path):
    repo = mkrepo(tmp_path)
    ctx = mkctx(tmp_path, [entry(repo)])
    repos.run(ctx)
    ctx.cfg["sources"]["repos"] = [entry(repo, refs=["origin/nope"])]
    out = repos.run(ctx)
    assert out["repos"]["proj"]["status"] == "unreadable" and out["deleted"] == 0
    assert len(ctx.index.refs("repo:proj:")) == 8


def test_visibility_and_class_defaults(tmp_path):
    repo = mkrepo(tmp_path)
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    cfg["sources"]["repos"] = [{"name": "retro-agent", "path": str(repo)}, {"name": "private-thing", "path": str(repo)},
                               {"name": "mine", "path": str(repo), "class": "own"},
                               {"name": "gh", "mirror": "someone/gh"}]
    es = {e["name"]: e for e in repos.entries(cfg, tmp_path / "home")}
    assert es["retro-agent"]["visibility"] == "all" and es["private-thing"]["visibility"] == "admin"
    assert es["gh"]["visibility"] == "admin" and es["gh"]["class"] == "mirror" and es["gh"]["refs"] == ["HEAD"]
    assert es["gh"]["gitdir"] == str(tmp_path / "home" / "mirrors" / "gh.git")
    assert repos.doc_class(es["mine"], "a.md") == ("repo-own", 6)
    assert repos.doc_class(es["gh"], "a.c") == ("mirror", 7)
    assert repos.doc_class(es["retro-agent"], "a.md") == ("repo-md", 3)


def test_the_eval_labels_are_never_indexed(tmp_path):
    """scripts/knowledge/eval.json holds the eval's own questions and expected
    answers. Indexed, it was FTS rank 1 for its own queries (CmosIde2Type,
    eval case 23's "640x480 ... win98") - test data posing as knowledge and
    pushing every real chunk down. The public policy excludes it."""
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    e = next(x for x in cfg["sources"]["repos"] if x["name"] == "retro-agent")
    assert not repos.selected("scripts/knowledge/eval.json", 20000, e, cfg, None)
    for kept in ("scripts/knowledge/sources.json", "scripts/knowledge/search.py", "scripts/README-knowledge.md"):
        assert repos.selected(kept, 20000, e, cfg, None), kept


def test_glob_double_star_matches_zero_directories():
    assert repos.glob_match("evidence/x.md", ["**/evidence*/**/*.md"])
    assert repos.glob_match("a/b/evidence-1/c/d.md", ["**/evidence*/**/*.md"])
    assert not repos.glob_match("a/evidence/x.c", ["**/evidence*/**/*.md"])
    assert repos.glob_match("3dfx Driver Code/H5/GLIDE3/src/a.c", ["3dfx Driver Code/H5/GLIDE3/**"])
    assert not repos.glob_match("Src/a.c", ["src/**"])                       # git paths: case-sensitive


def test_mirror_fetch_records_ok_and_error_and_keeps_docs(tmp_path):
    origin = mkrepo(tmp_path, "upstream")
    home = tmp_path / "home"
    mdir = home / "mirrors" / "gh.git"
    mdir.parent.mkdir(parents=True)
    g(tmp_path, "clone", "-q", "--bare", str(origin), str(mdir))
    g(mdir, "config", "remote.origin.fetch", "+refs/heads/*:refs/heads/*")
    ctx = mkctx(tmp_path, [{"name": "gh", "mirror": "someone/gh", "visibility": "admin"}])
    out = repos.run_mirrors_fetch(ctx)
    assert out["errors"] == [] and out["mirrors"]["gh"]["last_ok"]
    idx = repos.run(ctx)
    assert idx["repos"]["gh"]["status"] == "ok" and len(ctx.index.refs("repo:gh:")) == 8
    assert ctx.index.doc("repo:gh:README.md", unfiltered=True)["wclass"] == "mirror"
    os.rename(origin, tmp_path / "gone")
    out = repos.run_mirrors_fetch(ctx)
    assert out["mirrors"]["gh"]["last_error"] and out["errors"] == ["mirror:gh:fetch: rc 128"]
    assert repos.run(ctx)["deleted"] == 0 and len(ctx.index.refs("repo:gh:")) == 8


def test_a_doc_removed_from_the_store_comes_back_although_its_blob_is_unchanged(tmp_path):
    repo = mkrepo(tmp_path)
    ctx = mkctx(tmp_path, [entry(repo)])
    repos.run(ctx)
    ctx.delete("repo:proj:README.md")
    out = repos.run(ctx)
    assert out["upserted"] == 1 and ctx.index.doc("repo:proj:README.md", unfiltered=True) is not None


def test_a_binary_blob_is_not_indexed_and_not_fetched_again(tmp_path, monkeypatch):
    repo = mkrepo(tmp_path)
    ctx = mkctx(tmp_path, [entry(repo)])
    repos.run(ctx)
    assert ctx.index.doc("repo:proj:blob.c", unfiltered=True) is None
    fetched = []
    real = repos.CatFile.get
    monkeypatch.setattr(repos.CatFile, "get", lambda self, sha: fetched.append(sha) or real(self, sha))
    assert repos.run(ctx)["upserted"] == 0 and fetched == []
