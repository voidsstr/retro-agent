"""knowledge/service.py + scripts/retro_knowledge.py: the shared knowledge
service (scripts/knowledge/DESIGN.md §8, §11) and its operator CLI (§12.8).

What is pinned here, each a way the shared memory could quietly fail:
* the socket ops work in-process and over a real socket (0600), and a slow or
  malformed request is dropped without stalling anyone;
* one writer: a second service (or the CLI) is refused while one holds the
  lock - exit 3, never a restart loop;
* status / logs carry counts, never content (a canary in a note never shows);
* the scheduler runs passes, persists their cursors, counts errors by class,
  and `ingest --force-deletes` lifts the deletion floor for ONE run only;
* the embedder: test embedders are refused outside tests, a failed load
  leaves vectors and identity alone, an identity change re-embeds everything;
* redaction fails CLOSED: a failed or shrunken local literal source pauses
  chat-derived writes until accepted, and a newly added literal is masked on
  the way out at once and re-redacted in storage by the rescan;
* backups keep N; the shareable export holds only visibility='all' rows.

Secret-shaped values are assembled at run time (test_no_committed_secrets.py).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import socket
import sqlite3
import stat
import sys
import tempfile
import time
from types import SimpleNamespace

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import embed as kembed  # noqa: E402
from knowledge import redact as kredact  # noqa: E402
from knowledge import search as ksearch  # noqa: E402
from knowledge import service as ksvc  # noqa: E402
from knowledge.chunk import chunk_for_path  # noqa: E402
from knowledge.config import Pass  # noqa: E402
from knowledge.sources import chat as kchat  # noqa: E402
from knowledge.sources import common as kcommon  # noqa: E402

import retro_knowledge as cli  # noqa: E402

pytest.importorskip("numpy")

CANARY = "zebra" + "umbrella" + "canary"


def lit(n: int) -> str:
    """A value the literal acceptance rule keeps (never a real secret)."""
    v = "".join(["Qz", str(n), "Wv", str(n * 7919 % 9973), "Lk", "Pm", str(n * 31)])
    assert kredact.accept_literal(v)
    return v


class Lits:
    """A local literal loader the test can change between loads."""

    def __init__(self, **src):
        self.src = {"secrets_env": [], "secrets_env_bak": [], "backend_keys": []}
        self.src.update(src)

    def __call__(self, cfg):
        return dict(self.src)


@pytest.fixture
def env(tmp_path, monkeypatch):
    short = tempfile.mkdtemp(prefix="ks")       # AF_UNIX paths are capped at 108 bytes
    run = os.path.join(short, "run")
    ns = SimpleNamespace(tmp=tmp_path, home=tmp_path / "home", sock=os.path.join(run, "k.sock"),
                         status=os.path.join(run, "status.json"), override=tmp_path / "override.json")
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(ns.home))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", ns.sock)
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", ns.status)
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(ns.override))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))
    yield ns
    shutil.rmtree(short, ignore_errors=True)


def mkcfg(env, **over):
    cfg = kconfig.load_config(env.override)
    cfg.setdefault("embed", {})["load_gate"] = 10_000      # never wait on the host's load here
    cfg.setdefault("visibility", {})["web_chats"] = "admin"
    for k, v in over.items():
        cfg[k] = v
    return cfg


def mksvc(env, *, literals=None, vault=None, passes=(), factory=None, allow_test=True,
          lock_wait=0.2, clock=time.time, cfg=None):
    return ksvc.Service(
        cfg or mkcfg(env), home=env.home, sock=env.sock, status_file=env.status,
        embedder_factory=factory or (lambda role: kembed.HashEmbedder()),
        allow_test_embedder=allow_test, passes=list(passes), lock_wait_s=lock_wait, clock=clock,
        local_loader=literals or Lits(), vault_loader=vault or (lambda cfg: []))


def opened(env, **kw):
    """A service with its stores, redactor and literals - no threads."""
    svc = mksvc(env, **kw)
    svc._open(lock_wait_s=0)
    svc._load_local_literals()
    svc._passes = {p.name: p for p in svc._all_passes()}
    return svc


def wait_for(pred, timeout=15.0, step=0.05):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = pred()
        if v:
            return v
        time.sleep(step)
    raise AssertionError("condition not met in time")


def ask(path, obj, timeout=10.0):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(str(path))
        s.sendall((json.dumps(obj) + "\n").encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            got = s.recv(65536)
            if not got:
                break
            buf += got
    return json.loads(buf.split(b"\n", 1)[0]) if buf else None


def put_repo_doc(svc, ref, text, *, visibility="admin", path="tool.py"):
    d = kcommon.doc(ref, source="repo", corpus="code", title=ref, wclass="repo-code",
                    visibility=visibility, trusted=1, inject=0)
    chunks = chunk_for_path(path, text, heading_prefix=ref, max_chars=1000)
    d, chunks = kcommon.finish(svc.ctx, d, chunks, prio=5)
    with svc.ctx.locks["index"]:
        svc.ctx.upsert(d, chunks)


# ====================================================== in-process ops

def test_ping_and_unknown_op(env):
    svc = opened(env)
    try:
        r = svc.handle({"op": "ping"})
        assert r["ok"] and r["v"] == ksvc.PROTO_V and r["embedder"] == "loading"
        assert svc.handle({"op": "nope"}) == {"ok": False, "error": "unknown op"}
        assert svc.handle({"op": "get", "ref": "note:absent"}) == {"ok": False, "error": "not found"}
    finally:
        svc.close_oneshot()


def test_operator_note_is_searchable_gettable_and_forgettable(env):
    svc = opened(env)
    try:
        r = svc.handle({"op": "note", "text": "The Compaq Deskpro needs PCIRESCAN for its Voodoo 2 "
                                             "after every cold boot", "tags": ["voodoo2"]})
        assert r["ok"] and r["ref"].startswith("note:") and r["result"] == "created"
        res = svc.handle({"op": "search", "q": "Compaq PCIRESCAN Voodoo", "audience": "all"})
        assert res["ok"] and res["mode"] == "keyword"
        assert [h["ref"] for h in res["hits"]][:1] == [r["ref"]]
        got = svc.handle({"op": "get", "ref": r["ref"], "audience": "all"})
        assert got["ok"] and "PCIRESCAN" in got["doc"]["text"] and got["doc"]["trusted"] == 1
        f = svc.handle({"op": "forget", "ref": r["ref"]})
        assert f["ok"]
        assert svc.handle({"op": "get", "ref": r["ref"], "audience": "admin"})["ok"] is False
        res = svc.handle({"op": "search", "q": "Compaq PCIRESCAN Voodoo", "audience": "admin"})
        assert r["ref"] not in [h["ref"] for h in res["hits"]]
        # a forgotten note never comes back under the same ref
        assert kchat.upsert_note(svc.ctx, nid=r["ref"][5:], key="operator", text="again",
                                 by="operator", ts=time.time()) == "skipped"
    finally:
        svc.close_oneshot()


def test_socket_notes_are_the_operators_only(env):
    svc = opened(env)
    try:
        assert svc.handle({"op": "note", "text": "x y z", "by": "chat"})["ok"] is False
        assert svc.handle({"op": "note", "text": "x y z", "key": "192.168.1.110"})["ok"] is False
        assert svc.handle({"op": "note", "text": "   "})["error"] == "empty note"
        assert "longer than" in svc.handle({"op": "note", "text": "w " * 5000})["error"]
    finally:
        svc.close_oneshot()


def test_a_failed_local_literal_source_pauses_chat_writes(env):
    svc = opened(env, literals=Lits(secrets_env=RuntimeError("unreadable")))
    try:
        assert "secrets_env failed" in svc._pause_reason()
        r = svc.handle({"op": "note", "text": "the cs server map is de_dust2 tonight"})
        assert r == {"ok": False, "error": "paused (redaction literals)"}
        assert svc.ctx.memory.stats()["docs"] == 0
    finally:
        svc.close_oneshot()


def test_a_shrunken_literal_source_pauses_until_accepted(env):
    three = Lits(secrets_env=[lit(1), lit(2), lit(3)])
    svc = opened(env, literals=three)
    assert svc._pause_reason() is None
    assert svc.ctx.memory.meta_get("literals.count.secrets_env") == "3"
    svc.close_oneshot()

    two = Lits(secrets_env=[lit(1), lit(2)])
    svc = opened(env, literals=two)
    try:
        assert "count dropped (3 -> 2)" in svc._pause_reason()
        r = svc.handle({"op": "literals", "action": "accept"})
        assert r["ok"] and r["paused"] is False and r["literals"]["secrets_env"] == 2
        assert svc.ctx.memory.meta_get("literals.count.secrets_env") == "2"
        # literal VALUES are never persisted anywhere - only counts
        con = sqlite3.connect(kconfig.db_path("memory", env.home))
        dump = "\n".join(con.iterdump())
        con.close()
        assert lit(1) not in dump and lit(3) not in dump
    finally:
        svc.close_oneshot()
    svc = opened(env, literals=two)
    try:
        assert svc._pause_reason() is None
    finally:
        svc.close_oneshot()


def test_a_new_literal_is_masked_at_once_and_re_redacted_by_the_rescan(env):
    word = "Blue" + "horizon" + "7742"
    lits = Lits()
    svc = opened(env, literals=lits)
    try:
        r = svc.handle({"op": "note", "text": f"the build vm share word is {word} for now"})
        assert r["ok"]
        assert word in svc.get_doc(r["ref"], audience="all", caller_key=None)["text"]
        lits.src["secrets_env"] = [word]
        svc.redactor.set_literals("secrets_env", [word])
        # before any rescan: the way out is already masked
        got = svc.handle({"op": "get", "ref": r["ref"], "audience": "all"})
        assert word not in json.dumps(got)
        res = svc.handle({"op": "search", "q": "build vm share word", "audience": "all"})
        assert res["hits"] and word not in json.dumps(res)
        # the rescan fixes storage itself
        changed = svc.rescan()
        assert changed["chunks"] >= 1
        stored = svc.ctx.memory.doc(r["ref"], unfiltered=True)["text"]
        assert word not in stored and "build vm share word" in stored
        assert svc.rescan() == {"chunks": 0, "docs": 0}        # idempotent
    finally:
        svc.close_oneshot()


def test_a_second_writer_is_refused_with_exit_3(env):
    a = opened(env)
    try:
        b = mksvc(env, lock_wait=0.3)
        with pytest.raises(ksvc.StartError) as ei:
            b.open_oneshot()
        assert ei.value.code == ksvc.EXIT_CONFIG
    finally:
        a.close_oneshot()
    b = mksvc(env)
    b.open_oneshot()
    b.close_oneshot()


def test_get_window_visibility_and_truncation(env):
    svc = opened(env)
    try:
        body = "\n".join(f"def step_{i}():\n    return {i}\n" for i in range(400))
        put_repo_doc(svc, "repo:privrepo:tool.py", body)
        assert svc.get_doc("repo:privrepo:tool.py", audience="all", caller_key=None) is None
        assert svc.handle({"op": "get", "ref": "repo:privrepo:tool.py"})["ok"] is False
        full = svc.handle({"op": "get", "ref": "repo:privrepo:tool.py", "audience": "admin",
                           "max_chars": 500})["doc"]
        assert full["truncated"] and len(full["text"]) < 700
        w = svc.handle({"op": "get", "ref": "repo:privrepo:tool.py#L600-610", "audience": "admin",
                        "max_chars": 20000})["doc"]
        assert w["line_start"] <= 580 + 20 and w["line_end"] >= 610
        assert "def step_200" in w["text"] or "return 200" in w["text"]
        assert "def step_0()" not in w["text"]
        assert ksearch.split_ref("repo:a:b.py#L5") == ("repo:a:b.py", "#L5")
    finally:
        svc.close_oneshot()


def test_ingest_resolves_names_groups_and_force(env):
    seen = []

    def fake(view):
        seen.append(getattr(view, "force_floor", None))
        view.state["n"] = view.state.get("n", 0) + 1
        return kcommon.new_out(upserted=1)

    svc = opened(env, passes=[Pass("fake", 60.0, fake)])
    try:
        assert svc.handle({"op": "ingest", "source": "nope"}) == {"ok": False, "error": "unknown source"}
        r = svc.handle({"op": "ingest", "source": "fake", "force": True})
        assert r["ok"] and r["ran"]["fake"]["upserted"] == 1
        svc.handle({"op": "ingest", "source": "all"})
        assert seen == [1.0, None]                  # forced for ONE run only
        assert svc.resolve_passes("chat") == []      # no chat passes in this service
    finally:
        svc.close_oneshot()
    assert json.loads((env.home / "state.json").read_text())["fake"] == {"n": 2}


def test_a_digests_pass_reports_what_it_digested(env, caplog, capsys, monkeypatch):
    """A digests pass counts in `digested`, not `upserted`: until 2026-12-16 the
    journal said upserted=0 for every digests pass, including the one that wrote
    the first digest after a fix, and `status` never showed what a pass did."""
    caplog.set_level(logging.INFO)
    outs = [{"digested": 1, "candidates": 2, "skipped": 1, "errors": []},
            {"digested": 0, "candidates": 3, "skipped": 0, "errors": [], "unavailable": 1}]
    svc = opened(env, passes=[Pass("digests", 60.0, lambda view: outs.pop(0))])
    try:
        assert svc.handle({"op": "ingest", "source": "digests"})["ok"]
        assert "pass digests:" in caplog.text and "upserted=1 skipped=1 " in caplog.text
        st = svc.handle({"op": "status"})["status"]
        assert st["digests"] == {"digested": 1, "candidates": 2, "skipped": 1}
        monkeypatch.setattr(cli, "sock_request", lambda req, timeout=10.0: {"ok": True, "status": st})
        cli.main(["status"])
        line = next(x for x in capsys.readouterr().out.splitlines() if x.strip().startswith("digests"))
        assert line.endswith("last pass: digested 1 of 2 chat(s) due, 1 skipped")
        assert svc.handle({"op": "ingest", "source": "digests"})["ok"]
        st = svc.handle({"op": "status"})["status"]
        assert st["digests"] == {"digested": 0, "candidates": 3, "skipped": 0, "unavailable": 1}
        cli.main(["status"])
        line = next(x for x in capsys.readouterr().out.splitlines() if x.strip().startswith("digests"))
        assert line.endswith("last pass: digested 0 of 3 chat(s) due - stopped: the model server did not answer")
    finally:
        svc.close_oneshot()


# ============================================================ embedder

def _embed_all(svc):
    while svc.embed_step().get("batch"):
        pass


def test_the_embedder_fills_the_vector_index_and_search_goes_hybrid(env):
    svc = opened(env)
    try:
        r = svc.handle({"op": "note", "text": "The Compaq Deskpro needs PCIRESCAN for its Voodoo 2"})
        svc.load_embedder()
        assert svc.emb_state == "ready"
        _embed_all(svc)
        assert len(svc.ctx.vindexes["memory"]) >= 1
        assert svc.ctx.memory.stats()["todo"] == 0
        res = svc.handle({"op": "search", "q": "Voodoo 2 PCIRESCAN Compaq", "audience": "all"})
        assert res["mode"] == "hybrid" and r["ref"] in [h["ref"] for h in res["hits"]]
        assert svc.ctx.memory.meta_get("embed_model") == "hash-test"
        assert svc.ctx.memory.meta_get("embed_probe")
    finally:
        svc.close_oneshot()


def test_an_embedder_identity_change_re_embeds_everything(env):
    svc = opened(env)
    svc.handle({"op": "note", "text": "GAMESYNC never deletes a file the library stops shipping"})
    svc.load_embedder()
    _embed_all(svc)
    assert svc.ctx.memory.stats()["embedded"] >= 1
    svc.close_oneshot()

    svc = opened(env, factory=lambda role: kembed.HashEmbedder(dim=32))
    try:
        svc.load_embedder()
        st = svc.ctx.memory.stats()
        assert svc.ctx.memory.meta_get("embed_dim") == "32"
        assert st["embedded"] == 0 and st["todo"] >= 1
        _embed_all(svc)
        assert all(len(blob) == 4 * 32 for _, blob, _ in svc.ctx.memory.vector_rows())
    finally:
        svc.close_oneshot()

    svc = opened(env, factory=lambda role: kembed.HashEmbedder(dim=32))
    try:
        before = svc.ctx.memory.stats()["embedded"]
        svc.load_embedder()                       # same identity: nothing is dropped
        assert svc.ctx.memory.stats()["embedded"] == before >= 1
    finally:
        svc.close_oneshot()


def test_a_failed_embedder_leaves_vectors_and_identity_alone(env):
    svc = opened(env)
    svc.handle({"op": "note", "text": "Win98 closes a DOS box on exit only when its screen is empty"})
    svc.load_embedder()
    _embed_all(svc)
    keys = ksvc._IDENT_KEYS + ("embed_probe",)
    meta = {k: svc.ctx.memory.meta_get(k) for k in keys}
    vecs = svc.ctx.memory.stats()["embedded"]
    svc.close_oneshot()

    def broken(role):
        raise RuntimeError("no model files")

    svc = opened(env, factory=broken)
    try:
        svc.load_embedder()
        assert (svc.emb_state, svc.emb_reason) == ("unavailable", "RuntimeError")
        assert {k: svc.ctx.memory.meta_get(k) for k in keys} == meta
        assert svc.ctx.memory.stats()["embedded"] == vecs
        assert svc.handle({"op": "search", "q": "DOS box screen empty", "audience": "all"})["mode"] == "keyword"
    finally:
        svc.close_oneshot()


def test_a_test_embedder_is_refused_outside_tests(env):
    svc = opened(env, allow_test=False)
    try:
        svc.handle({"op": "note", "text": "the monitor never sleeps on a fleet box"})
        svc.load_embedder()
        assert (svc.emb_state, svc.emb_reason) == ("unavailable", "test-embedder-refused")
        assert svc.ctx.memory.meta_get("embed_model") is None
        assert svc.ctx.memory.stats()["embedded"] == 0
    finally:
        svc.close_oneshot()


# ============================================================== daemon

def test_the_daemon_serves_over_a_private_socket_and_reports_no_content(env, caplog):
    caplog.set_level(logging.DEBUG)
    svc = mksvc(env)
    svc.start()
    try:
        assert stat.S_IMODE(os.stat(env.sock).st_mode) == 0o600
        assert ask(env.sock, {"op": "ping"})["ok"]
        r = ask(env.sock, {"op": "note", "text": f"remember the {CANARY} rule for the voodoo box"})
        assert r["ok"]
        wait_for(lambda: svc.emb_state == "ready")
        wait_for(lambda: svc.status()["embedded"] == svc.status()["chunks"] >= 1)
        res = ask(env.sock, {"op": "search", "q": f"{CANARY} voodoo rule", "audience": "all"})
        assert res["mode"] == "hybrid" and r["ref"] in [h["ref"] for h in res["hits"]]
        assert ask(env.sock, {"op": "get", "ref": r["ref"]})["doc"]["text"].count(CANARY) == 1
        st = ask(env.sock, {"op": "status"})["status"]
        assert st["phase"] == "ready" and st["docs"] >= 1 and CANARY not in json.dumps(st)
        wait_for(lambda: os.path.exists(env.status))
        assert stat.S_IMODE(os.stat(env.status).st_mode) == 0o644
        assert CANARY not in open(env.status, encoding="utf-8").read()
    finally:
        svc.stop()
    assert not os.path.exists(env.sock)
    assert CANARY not in caplog.text
    # the writer lock is free again
    again = mksvc(env)
    again.open_oneshot()
    again.close_oneshot()


def test_slow_and_malformed_requests_are_dropped(env, monkeypatch):
    monkeypatch.setattr(ksvc, "READ_DEADLINE_S", 0.5)
    svc = mksvc(env)
    svc.start()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(5)
            s.connect(env.sock)
            s.sendall(b'{"op": ')                       # never finishes the line
            assert s.recv(100) == b""                   # closed, no reply
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(5)
            s.connect(env.sock)
            s.sendall(b"this is not json\n")
            assert json.loads(s.recv(1000).split(b"\n")[0]) == {"ok": False, "error": "bad request"}
        assert ask(env.sock, {"op": "ping"})["ok"]     # nobody else was stalled
        assert svc.status()["socket"]["errors"] >= 2
    finally:
        svc.stop()


def test_the_scheduler_runs_passes_persists_cursors_and_counts_errors(env):
    calls = {"good": 0, "bad": 0, "floors": []}

    def good(view):
        calls["good"] += 1
        calls["floors"].append(getattr(view, "force_floor", None))
        view.state["n"] = view.state.get("n", 0) + 1
        return kcommon.new_out(upserted=1)

    def bad(view):
        calls["bad"] += 1
        raise ValueError(f"exploded near {CANARY}")

    svc = mksvc(env, passes=[Pass("good", 0.2, good), Pass("bad", 0.2, bad)])
    svc.start()
    try:
        wait_for(lambda: calls["good"] >= 2 and calls["bad"] >= 2)
        r = ask(env.sock, {"op": "ingest", "source": "good", "force": True})
        assert r == {"ok": True, "queued": ["good"], "force": True}
        wait_for(lambda: 1.0 in calls["floors"])
        n = calls["floors"].index(1.0)
        wait_for(lambda: len(calls["floors"]) >= n + 2)
        assert calls["floors"][n + 1] is None              # one forced run only
        st = svc.status()["sources"]
        assert st["good"]["runs"] >= 3 and st["good"]["last_ok"] and st["good"]["errors"] == 0
        assert st["bad"]["errors"] >= 2 and st["bad"]["last_error"] == "bad:ValueError"
        assert CANARY not in json.dumps(svc.status())
    finally:
        svc.stop()
    state_file = env.home / "state.json"
    assert stat.S_IMODE(state_file.stat().st_mode) == 0o600
    assert json.loads(state_file.read_text())["good"]["n"] >= 3


def test_a_second_service_is_refused_while_one_runs(env):
    a = mksvc(env)
    a.start()
    try:
        b = mksvc(env, lock_wait=0.3)
        with pytest.raises(ksvc.StartError) as ei:
            b.start()
        assert ei.value.code == ksvc.EXIT_CONFIG
        assert ask(env.sock, {"op": "ping"})["ok"]       # the running socket is untouched
    finally:
        a.stop()


def test_main_exit_codes(env, monkeypatch):
    assert ksvc.main([]) == ksvc.EXIT_USAGE
    assert ksvc.main(["serve", "now"]) == ksvc.EXIT_USAGE
    holder = mksvc(env)
    holder.open_oneshot()
    try:
        monkeypatch.setattr(ksvc, "LOCK_WAIT_S", 0.2)
        assert ksvc.main(["serve"]) == ksvc.EXIT_CONFIG
    finally:
        holder.close_oneshot()
    env.override.write_text("{ not json", encoding="utf-8")
    assert ksvc.main(["serve"]) == ksvc.EXIT_CONFIG


# =========================================================== backups

def test_backups_keep_seven_and_are_private(env):
    fixed = time.mktime((2026, 12, 15, 12, 0, 0, 0, 0, -1))
    svc = opened(env, clock=lambda: fixed)
    try:
        svc.handle({"op": "note", "text": "a note so the backup has something in it"})
        bd = kconfig.ensure_private_dir(env.home / "backups")
        for d in range(1, 10):
            (bd / f"memory-2026-11-{d:02d}.db").write_bytes(b"old")
        out = svc._run_backup(None)
        names = sorted(p.name for p in bd.glob("memory-*.db"))
        assert len(names) == 7 and names[-1] == "memory-2026-12-15.db" and out["deleted"] == 3
        assert not list(bd.glob(".memory-*"))
        newest = bd / names[-1]
        assert stat.S_IMODE(newest.stat().st_mode) == 0o600
        con = sqlite3.connect(newest)
        assert con.execute("SELECT count(*) FROM docs").fetchone()[0] == 1
        con.close()
    finally:
        svc.close_oneshot()


# ============================================================= export

def test_the_shareable_export_holds_only_shareable_rows(env):
    svc = opened(env)
    try:
        pub = svc.handle({"op": "note", "text": "everyone may read this fleet note about Quake binds"})
        kchat.upsert_note(svc.ctx, nid="adminonly1", key="web-abc123", by="chat", ts=time.time(),
                          text=f"an admin web chat note mentioning {CANARY}")
        svc.ctx.memory.add_session_end("web-abc123", time.time(), "clear")
        svc.ctx.memory.add_session_end("operator", time.time(), "clear")
        svc.load_embedder()
        _embed_all(svc)
        assert svc.ctx.memory.doc("note:adminonly1", unfiltered=True)["visibility"] == "admin"
        svc.ctx.memory.checkpoint("TRUNCATE")
    finally:
        svc.close_oneshot()
    dest = env.tmp / "share-copy.db"
    r = cli.export_shareable(kconfig.db_path("memory", env.home), dest)
    assert r == {"docs": 1, "chunks": r["chunks"], "dropped_docs": 1} and r["chunks"] >= 1
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    assert CANARY.encode() not in dest.read_bytes()
    con = sqlite3.connect(dest)
    try:
        assert [x[0] for x in con.execute("SELECT ref FROM docs")] == [pub["ref"]]
        assert con.execute("SELECT count(*) FROM vecs").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM todo").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM meta").fetchone()[0] == 0
        assert [x[0] for x in con.execute("SELECT key FROM sessions")] == ["operator"]
        hits = con.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH 'admin'").fetchall()
        assert hits == []
    finally:
        con.close()
    assert not [p for p in env.tmp.iterdir() if p.name.startswith(".knowledge-share-")]


# ================================================================ CLI

def _cli_files(env, *values):
    """The real local literal sources, as files the override points at."""
    sec = env.tmp / "secrets.env"
    sec.write_text("".join(f"K{i}={v}\n" for i, v in enumerate(values)), encoding="utf-8")
    back = env.tmp / "backends.json"
    back.write_text(json.dumps({"backends": [{"name": "x", "kind": "openai"}]}), encoding="utf-8")
    env.override.write_text(json.dumps({
        "redact": {"secrets_env_file": str(sec), "secrets_env_bak_globs": [str(env.tmp / "secrets.env.bak*")],
                   "backends_file": str(back), "vault": {"enabled": False}},
        "embed": {"load_gate": 10_000}}), encoding="utf-8")


def test_cli_works_without_a_service(env, capsys):
    _cli_files(env, lit(5))
    assert cli.main(["status"]) == 1                       # no service, no status file
    assert "no service answers" in capsys.readouterr().out
    assert cli.main(["remember", "The", "Win98", "build", "VM", "answers", "on", "19930",
                     "--tags", "vm,win98"]) == 0
    ref = capsys.readouterr().out.strip().rsplit(" ", 1)[-1]
    assert ref.startswith("note:")
    assert cli.main(["search", "Win98 build VM 19930", "--audience", "all"]) == 0
    out = capsys.readouterr().out
    assert "keyword-direct" in out and ref in out
    assert cli.main(["list", "--key", "operator"]) == 0
    assert ref in capsys.readouterr().out
    assert cli.main(["get", ref]) == 0
    assert "19930" in capsys.readouterr().out
    out_file = env.tmp / "export.jsonl"
    assert cli.main(["export", "--key", "operator", "--out", str(out_file)]) == 0
    rows = [json.loads(x) for x in out_file.read_text().splitlines()]
    assert [x["ref"] for x in rows] == [ref] and stat.S_IMODE(out_file.stat().st_mode) == 0o600
    capsys.readouterr()
    assert cli.main(["forget"]) == 2
    assert cli.main(["forget", "--ref", ref, "--key", "operator"]) == 2
    assert cli.main(["forget", "--ref", ref]) == 0
    assert cli.main(["get", ref]) == 1


def test_cli_refuses_writes_while_another_writer_holds_the_lock(env, capsys):
    _cli_files(env, lit(6))
    holder = mksvc(env)
    holder.open_oneshot()
    try:
        assert cli.main(["remember", "this", "must", "not", "land"]) == 1
        assert "writer lock is held" in capsys.readouterr().out
    finally:
        holder.close_oneshot()


def test_cli_goes_through_a_running_service(env, capsys):
    _cli_files(env, lit(7))
    svc = mksvc(env, cfg=kconfig.load_config(env.override))
    svc.start()
    try:
        assert cli.main(["remember", "Halo", "allows", "one", "player", "per", "CD", "key"]) == 0
        ref = capsys.readouterr().out.strip().rsplit(" ", 1)[-1]
        assert svc.ctx.memory.doc(ref, unfiltered=True) is not None
        wait_for(lambda: os.path.exists(env.status))
        assert cli.main(["status"]) == 0
        assert "phase" in capsys.readouterr().out
        assert cli.main(["ingest", "nope"]) == 1
    finally:
        svc.stop()


def test_cli_audit_finds_a_stored_literal(env, capsys):
    word = "Red" + "sunrise" + "4419"
    _cli_files(env, lit(8))
    svc = opened(env)
    try:
        svc.handle({"op": "note", "text": f"the old vm login word was {word} last year"})
    finally:
        svc.close_oneshot()
    assert cli.main(["audit", "--no-vault"]) == 0
    capsys.readouterr()
    _cli_files(env, lit(8), word)
    assert cli.main(["audit", "--no-vault", "--json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["findings"] >= 1 and word not in json.dumps(out)
