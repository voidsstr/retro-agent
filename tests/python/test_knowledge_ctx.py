"""knowledge/ctx.py: the write path every ingestion pass uses (scripts/
knowledge/DESIGN.md §12.1): routing to the right database, the VIndex kept
in step with every write, and the share precondition that must never hang.
"""
from __future__ import annotations

import os
import sys
import threading
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import config as kconfig  # noqa: E402
from knowledge import ctx as kctx  # noqa: E402
from knowledge.embed import HashEmbedder  # noqa: E402
from knowledge.vindex import VIndex  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))


def mk(tmp_path):
    cfg = kconfig.load_config(tmp_path / "no-override.json")
    vis = {"memory": VIndex(64, "memory"), "index": VIndex(64, "index")}
    return kctx.Ctx.make_for_tests(tmp_path / "home", cfg, redactor=None, vindexes=vis), vis


def doc(ref, source, version="v1", **kw):
    d = {"ref": ref, "source": source, "corpus": source, "title": ref, "version": version,
         "visibility": "all", "trusted": 1, "inject": 1, "wclass": "repo-md", "ts": 1.0}
    d.update(kw)
    return d


def embed_all(ctx):
    e = HashEmbedder()
    for role in ("memory", "index"):
        while ctx.embed_todo(role, e, limit=16)["batch"]:
            pass


def test_routing_chat_notes_digests_to_memory_everything_else_to_index(tmp_path):
    ctx, _ = mk(tmp_path)
    ctx.upsert(doc("chat:192.168.1.110:1", "chat", key="192.168.1.110", wclass="chat"), [{"text": "q a"}])
    ctx.upsert(doc("note:abc123abc123", "note", key="web-1", wclass="note-user"), [{"text": "n"}])
    ctx.upsert(doc("repo:retro-agent:x.md", "repo"), [{"text": "r"}])
    ctx.upsert(doc("fleet:fleetbook:recipe:1", "fleet"), [{"text": "f"}])
    assert ctx.memory.doc("chat:192.168.1.110:1") and ctx.memory.doc("note:abc123abc123")
    assert ctx.index.doc("repo:retro-agent:x.md") and ctx.index.doc("fleet:fleetbook:recipe:1")
    assert ctx.index.doc("chat:192.168.1.110:1") is None and ctx.memory.doc("repo:retro-agent:x.md") is None


def test_vindex_tracks_live_chunks_through_reupserts_deletes_and_rescans(tmp_path):
    ctx, vis = mk(tmp_path)
    for v in range(6):
        chunks = [{"text": "stable paragraph"}] + [{"text": "changing %d-%d" % (v, i)} for i in range(v % 3 + 1)]
        ctx.upsert(doc("repo:retro-agent:a.md", "repo", version="v%d" % v), chunks)
        embed_all(ctx)
        live = ctx.index.stats()
        assert len(vis["index"].ids()) == len(ctx.index.chunks_of("repo:retro-agent:a.md")), live
    stable = [c for c in ctx.index.chunks_of("repo:retro-agent:a.md") if c["text"] == "stable paragraph"]
    assert len(stable) == 1                                     # kept and never re-embedded
    cid = stable[0]["id"] if "id" in stable[0] else stable[0]["chunk_id"]
    assert ctx.update_text("index", cid, None, "rescanned text")
    assert cid not in vis["index"].ids()                       # out until re-embedded
    embed_all(ctx)
    assert cid in vis["index"].ids()
    ctx.delete("repo:retro-agent:a.md")
    assert vis["index"].ids() == []


def test_delete_prefix_must_name_one_database(tmp_path):
    ctx, _ = mk(tmp_path)
    with pytest.raises(ValueError):
        ctx.delete("*")
    with pytest.raises(ValueError):
        ctx.delete("c*")                    # could be chat: (memory) or compat: (index)
    ctx.upsert(doc("repo:r:a", "repo"), [{"text": "a"}])
    ctx.upsert(doc("repo:r:b", "repo"), [{"text": "b"}])
    assert len(ctx.delete("repo:r:*")["removed"]) == 2


def test_delete_key_takes_chat_docs_but_not_fleet_docs(tmp_path):
    ctx, vis = mk(tmp_path)
    k = "192.168.1.124"
    ctx.upsert(doc("chat:%s:1" % k, "chat", key=k, wclass="chat"), [{"text": "turn"}])
    ctx.upsert(doc("note:aaaaaaaaaaaa", "note", key=k, wclass="note-user"), [{"text": "note"}])
    ctx.upsert(doc("inventory:%s" % k, "fleet", key=k), [{"text": "box record"}])
    embed_all(ctx)
    ctx.delete_key(k)
    assert ctx.memory.doc("chat:%s:1" % k) is None and ctx.memory.doc("note:aaaaaaaaaaaa") is None
    assert ctx.index.doc("inventory:%s" % k) is not None
    assert vis["memory"].ids() == []


def test_embed_step_skips_a_chunk_that_vanished_meanwhile(tmp_path):
    ctx, vis = mk(tmp_path)
    ctx.upsert(doc("repo:r:a", "repo"), [{"text": "one"}, {"text": "two"}])
    emb = HashEmbedder()
    real = emb.embed

    def racing(texts):
        ctx.upsert(doc("repo:r:a", "repo", version="v2"), [{"text": "two"}])     # "one" vanishes
        return real(texts)

    emb.embed = racing
    res = ctx.embed_todo("index", emb, limit=10)
    assert res["batch"] == 2 and res["embedded"] == 1 and res["skipped"] == 1
    assert len(vis["index"].ids()) == 1


def test_for_pass_has_its_own_state_and_deadline(tmp_path):
    ctx, _ = mk(tmp_path)
    a = ctx.for_pass("repos", deadline_s=0.01)
    b = ctx.for_pass("fleet")
    a.state["cursor"] = 5
    assert ctx.state["repos"] == {"cursor": 5} and b.state == {}
    time.sleep(0.02)
    assert a.deadline_passed() and not b.deadline_passed()
    assert a.memory is ctx.memory and a.vindexes is ctx.vindexes


def _share_cfg(tmp_path, sentinels):
    return {"sources": {"fleet": {"share_root": "/mnt/retro-share", "share_sentinel_paths": sentinels,
                                  "share_timeout_s": 0.3}}}


MOUNTS = ("36 25 0:45 / /mnt/retro-share rw,relatime shared:1 - cifs //192.168.1.122/files rw\n"
          "37 25 0:46 / /home rw - ext4 /dev/sda2 rw\n")


def test_share_check_needs_a_cifs_mount_and_every_sentinel(tmp_path):
    mi = tmp_path / "mountinfo"
    mi.write_text(MOUNTS)
    ok, why = kctx.check_share(_share_cfg(tmp_path, ["/s1", "/s2"]), mountinfo=mi, stat=lambda p: None)
    assert ok and why == "ok"
    mi.write_text(MOUNTS.replace("cifs", "ext4"))
    assert kctx.check_share(_share_cfg(tmp_path, ["/s1"]), mountinfo=mi, stat=lambda p: None) == (False, "share not mounted")

    def missing(p):
        if p == "/s2":
            raise FileNotFoundError(p)

    mi.write_text(MOUNTS)
    ok, why = kctx.check_share(_share_cfg(tmp_path, ["/s1", "/s2"]), mountinfo=mi, stat=missing)
    assert not ok and "sentinel 2" in why and "/s2" not in why


def test_a_hung_share_times_out_and_is_not_probed_again_while_hung(tmp_path):
    mi = tmp_path / "mountinfo"
    mi.write_text(MOUNTS)
    release = threading.Event()
    t0 = time.monotonic()
    ok, why = kctx.check_share(_share_cfg(tmp_path, ["/s"]), mountinfo=mi, stat=lambda p: release.wait(5))
    assert not ok and "timed out" in why and time.monotonic() - t0 < 2
    ok, why = kctx.check_share(_share_cfg(tmp_path, ["/s"]), mountinfo=mi, stat=lambda p: None)
    assert not ok and "still blocked" in why
    release.set()
    time.sleep(0.1)
    assert kctx.check_share(_share_cfg(tmp_path, ["/s"]), mountinfo=mi, stat=lambda p: None)[0]


def test_ctx_share_ok_uses_the_injected_check(tmp_path):
    ctx, _ = mk(tmp_path)
    ctx.share_check = lambda: (False, "share not mounted")
    assert ctx.share_ok() == (False, "share not mounted")
