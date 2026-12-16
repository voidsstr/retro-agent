"""knowledge/store.py: the SQLite schema and Store contract of the shared
knowledge store (scripts/knowledge/DESIGN.md §4).

Every database lives under pytest's tmp_path; the knowledge environment is
pointed there too, so nothing here can touch the live home, socket or config.
"""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import struct
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "scripts"))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from knowledge import store as kstore  # noqa: E402
from knowledge.chunk import chunk_sha  # noqa: E402
from knowledge.config import SchemaError  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RETRO_KNOWLEDGE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_SOCK", str(tmp_path / "run" / "knowledge.sock"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_STATUS", str(tmp_path / "run" / "status.json"))
    monkeypatch.setenv("RETRO_KNOWLEDGE_CONFIG", str(tmp_path / "no-override.json"))
    monkeypatch.setenv("RETRO_CHAT_ROOT", str(tmp_path / "chat"))


def mkstore(tmp_path, role="index", **kw):
    return kstore.Store(tmp_path / "db" / f"{role}.db", role=role, **kw)


def doc(ref, *, source="repo", version="v1", visibility="all", key=None, ts=None, title=None,
        corpus=None, wclass=None, trusted=None, inject=1, meta=None, turn_hash=None):
    chat = source in ("chat", "note", "digest")
    return {"ref": ref, "source": source, "corpus": corpus or ("retro-pc" if chat else "repo:retro-agent"),
            "title": title if title is not None else ref, "key": key, "ts": ts, "version": version,
            "visibility": visibility, "trusted": (0 if chat else 1) if trusted is None else trusted,
            "inject": inject, "wclass": wclass or ("chat" if chat else "repo-md"),
            "turn_hash": turn_hash, "meta": meta}


def ch(text, heading=None, **kw):
    return dict({"text": text, "heading": heading}, **kw)


def fts_ids(st, query, **kw):
    return [r["chunk_id"] for r in st.fts(query, deadline_s=None, **kw)]


def fts_ok(st):
    st._conn().execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('integrity-check', 1)")


def blob(n=4, val=0.5):
    return struct.pack(f"<{n}f", *([val] * n))


# -------------------------------------------------------------- schema / pragmas

EXPECTED_OBJECTS = {
    ("table", "meta"), ("table", "docs"), ("table", "chunks"), ("table", "chunks_fts"),
    ("table", "chunks_fts_v"), ("table", "todo"), ("table", "vecs"), ("table", "tombstones"),
    ("table", "sessions"), ("index", "docs_key"), ("index", "docs_turn"), ("index", "docs_source"),
    ("index", "chunks_doc"), ("index", "todo_prio"), ("index", "sessions_key"),
    ("trigger", "chunks_ai"), ("trigger", "chunks_ad"), ("trigger", "chunks_au"),
}


@pytest.mark.parametrize("role", ["memory", "index"])
def test_schema_objects_columns_and_pragmas(tmp_path, role):
    st = mkstore(tmp_path, role)
    c = st._conn()
    objs = {(r[0], r[1]) for r in c.execute("SELECT type, name FROM sqlite_master")}
    assert EXPECTED_OBJECTS <= objs, EXPECTED_OBJECTS - objs
    assert c.execute("PRAGMA user_version").fetchone()[0] == 1

    cols = {r[1]: (r[2], r[3], r[4], r[5]) for r in c.execute("PRAGMA table_info(docs)")}
    assert cols == {
        "id": ("INTEGER", 0, None, 1), "ref": ("TEXT", 1, None, 0), "source": ("TEXT", 1, None, 0),
        "corpus": ("TEXT", 1, None, 0), "title": ("TEXT", 0, None, 0), "key": ("TEXT", 0, None, 0),
        "ts": ("REAL", 0, None, 0), "version": ("TEXT", 1, None, 0), "visibility": ("TEXT", 1, None, 0),
        "trusted": ("INTEGER", 1, None, 0), "inject": ("INTEGER", 1, None, 0),
        "wclass": ("TEXT", 1, None, 0), "turn_hash": ("TEXT", 0, None, 0), "meta": ("TEXT", 0, None, 0)}
    cols = {r[1]: (r[2], r[3], r[4], r[5]) for r in c.execute("PRAGMA table_info(chunks)")}
    assert cols == {
        "id": ("INTEGER", 0, None, 1), "doc_id": ("INTEGER", 1, None, 0), "ord": ("INTEGER", 1, None, 0),
        "part": ("TEXT", 1, "'body'", 0), "heading": ("TEXT", 0, None, 0), "text": ("TEXT", 1, None, 0),
        "line_start": ("INTEGER", 0, None, 0), "line_end": ("INTEGER", 0, None, 0),
        "prio": ("INTEGER", 1, None, 0), "sha": ("TEXT", 1, None, 0)}
    assert [r[2] for r in c.execute("PRAGMA index_info(docs_key)")] == ["key", "ts"]
    assert [r[2] for r in c.execute("PRAGMA index_info(chunks_doc)")] == ["doc_id", "ord"]
    assert [r[2] for r in c.execute("PRAGMA index_info(todo_prio)")] == ["prio", "chunk_id"]
    fts_sql = c.execute("SELECT sql FROM sqlite_master WHERE name = 'chunks_fts'").fetchone()[0]
    for frag in ("fts5(heading, text", "content='chunks'", "content_rowid='id'",
                 "tokenize='porter unicode61 remove_diacritics 2'"):
        assert frag in fts_sql
    assert "fts5vocab(chunks_fts, 'row')" in c.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'chunks_fts_v'").fetchone()[0]
    fks = {(r[2], r[3], r[6]) for t in ("chunks", "todo", "vecs") for r in c.execute(f"PRAGMA foreign_key_list({t})")}
    assert fks == {("docs", "doc_id", "CASCADE"), ("chunks", "chunk_id", "CASCADE")}

    p = lambda name: c.execute(f"PRAGMA {name}").fetchone()[0]  # noqa: E731
    assert p("journal_mode") == "wal"
    assert p("foreign_keys") == 1
    assert p("journal_size_limit") == 64 * 1024 * 1024
    assert p("busy_timeout") == 30000
    assert p("synchronous") == (2 if role == "memory" else 1)
    if role == "memory":
        assert p("secure_delete") == 1     # index.db keeps the build's default
    st.close()


def test_files_are_private_and_parent_created_private(tmp_path):
    st = mkstore(tmp_path, "memory")
    st.upsert(doc("note:aaaaaaaaaaaa", source="note", key="192.168.1.110"), [ch("hello there")])
    db = tmp_path / "db" / "memory.db"
    assert stat.S_IMODE(os.stat(tmp_path / "db").st_mode) == 0o700
    for f in (db, db.with_name("memory.db-wal"), db.with_name("memory.db-shm")):
        assert f.exists(), f
        assert stat.S_IMODE(os.stat(f).st_mode) == 0o600, f
    st.close()


def test_unknown_user_version_is_a_schema_error(tmp_path):
    path = tmp_path / "x.db"
    c = sqlite3.connect(path)
    c.execute("PRAGMA user_version=7")
    c.close()
    with pytest.raises(SchemaError):
        kstore.Store(path, role="index")
    with pytest.raises(SchemaError):
        kstore.Store(path, role="index", readonly=True)
    # tables but no version: not ours to adopt
    path2 = tmp_path / "y.db"
    c = sqlite3.connect(path2)
    c.execute("CREATE TABLE docs (x)")
    c.close()
    with pytest.raises(SchemaError):
        kstore.Store(path2, role="memory")
    with pytest.raises(ValueError):
        kstore.Store(tmp_path / "z.db", role="other")


def test_schema_creation_is_atomic(tmp_path, monkeypatch):
    bad = kstore.SCHEMA_SQL + "\nCREATE TABLE meta (k TEXT);\n"     # fails half way
    monkeypatch.setattr(kstore, "SCHEMA_SQL", bad)
    path = tmp_path / "a.db"
    with pytest.raises(sqlite3.OperationalError):
        kstore.Store(path, role="index")
    c = sqlite3.connect(path)
    assert c.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    assert c.execute("PRAGMA user_version").fetchone()[0] == 0
    c.close()
    monkeypatch.undo()
    kstore.Store(path, role="index").close()     # a later open creates it cleanly


def test_readonly_never_creates_and_cannot_write(tmp_path):
    missing = tmp_path / "nothing" / "memory.db"
    with pytest.raises(FileNotFoundError):
        kstore.Store(missing, role="memory", readonly=True)
    assert not missing.parent.exists()
    missing2 = tmp_path / "memory.db"
    with pytest.raises(FileNotFoundError):
        kstore.Store(missing2, role="memory", readonly=True)
    assert sorted(os.listdir(tmp_path)) == []

    w = mkstore(tmp_path, "index")
    w.upsert(doc("repo:retro-agent:a.md"), [ch("readable words here")])
    r = kstore.Store(tmp_path / "db" / "index.db", role="index", readonly=True, timeout=0.2)
    assert r._conn().execute("PRAGMA query_only").fetchone()[0] == 1
    assert r._conn().execute("PRAGMA busy_timeout").fetchone()[0] == 200
    assert r.doc("repo:retro-agent:a.md")["text"] == "readable words here"
    with pytest.raises(kstore.ReadOnlyStoreError):
        r.upsert(doc("repo:retro-agent:b.md"), [ch("x")])
    for fn, args in ((r.delete, ("repo:retro-agent:a.md",)), (r.meta_set, ("k", "v")),
                     (r.tombstone, ("ref", "x", "why")), (r.reset_vectors, ())):
        with pytest.raises(kstore.ReadOnlyStoreError):
            fn(*args)
    with pytest.raises(sqlite3.OperationalError):
        r._conn().execute("DELETE FROM docs")
    assert w.stats()["docs"] == 1
    r.close()
    w.close()


# -------------------------------------------------------------- upsert / chunks

def test_upsert_same_version_writes_nothing(tmp_path):
    st = mkstore(tmp_path)
    d = doc("repo:retro-agent:a.md")
    r1 = st.upsert(d, [ch("alpha one"), ch("beta two")])
    assert r1["changed"] and len(r1["added"]) == 2 and r1["removed"] == []
    before = st._conn().execute("SELECT total_changes()").fetchone()[0]
    r2 = st.upsert(d, [ch("alpha one"), ch("beta two"), ch("would be new")])
    assert r2 == {"changed": False, "removed": [], "added": [], "kept": []}
    assert st._conn().execute("SELECT total_changes()").fetchone()[0] == before
    assert st.stats()["chunks"] == 2


def test_new_version_keeps_unchanged_chunks_and_their_vectors(tmp_path):
    st = mkstore(tmp_path)
    r1 = st.upsert(doc("repo:retro-agent:a.md"), [ch("first part", "a.md > One"), ch("second part", "a.md > Two"),
                                                  ch("third part", "a.md > Three")])
    a, b, c3 = r1["added"]
    assert st.put_vectors([(i, blob()) for i in (a, b, c3)]) == 3
    assert st.stats()["todo"] == 0
    # edit the second, reorder, add one, change prio and lines of a kept one
    r2 = st.upsert(doc("repo:retro-agent:a.md", version="v2"),
                   [ch("third part", "a.md > Three", prio=7, line_start=1, line_end=9),
                    ch("first part", "a.md > One"), ch("second part EDITED", "a.md > Two")])
    assert r2["changed"]
    assert sorted(r2["kept"]) == sorted([a, c3])
    assert r2["removed"] == [b]
    assert len(r2["added"]) == 1
    rows = {r["id"]: r for r in st._conn().execute("SELECT * FROM chunks")}
    assert rows[c3]["ord"] == 0 and rows[c3]["prio"] == 7 and rows[c3]["line_end"] == 9
    assert rows[a]["ord"] == 1
    assert set(st.vectors([a, b, c3])) == {a, c3}          # kept vectors stay, the edited one's is gone
    assert [cid for cid, _ in st.todo_batch(10)] == r2["added"]
    assert st.doc("repo:retro-agent:a.md")["text"] == "third part\n\nfirst part\n\nsecond part EDITED"
    fts_ok(st)


def test_duplicate_shas_are_each_matched_once(tmp_path):
    st = mkstore(tmp_path)
    r1 = st.upsert(doc("repo:retro-agent:d.md"), [ch("same"), ch("same")])
    assert len(r1["added"]) == 2
    r2 = st.upsert(doc("repo:retro-agent:d.md", version="v2"), [ch("same"), ch("same"), ch("same")])
    assert sorted(r2["kept"]) == sorted(r1["added"]) and len(r2["added"]) == 1 and r2["removed"] == []
    r3 = st.upsert(doc("repo:retro-agent:d.md", version="v3"), [ch("same")])
    assert len(r3["kept"]) == 1 and len(r3["removed"]) == 2 and r3["added"] == []
    assert st.stats()["chunks"] == 1
    fts_ok(st)


def test_doc_validation_has_no_defaults_for_trust_fields(tmp_path):
    st = mkstore(tmp_path)
    good = doc("repo:retro-agent:v.md")
    for field in ("visibility", "trusted", "inject", "source", "corpus", "version", "wclass", "ref"):
        bad = dict(good)
        bad.pop(field)
        with pytest.raises(ValueError):
            st.upsert(bad, [ch("x")])
    with pytest.raises(ValueError):
        st.upsert(dict(good, visibility="public"), [ch("x")])
    with pytest.raises(ValueError):
        st.upsert(dict(good, visibility="key", key=None), [ch("x")])
    with pytest.raises(ValueError):
        st.upsert(good, [{"text": "x", "part": "secret"}])
    assert st.stats()["docs"] == 0
    st.upsert(good, [ch("x", "h" * 500)])
    assert len(st.doc(good["ref"])["chunks"][0]["heading"]) == 160


def test_fts_stays_consistent_through_upsert_update_delete(tmp_path):
    st = mkstore(tmp_path)
    r = st.upsert(doc("repo:retro-agent:f.md"), [ch("the voodoo renders quake", "f.md > Render")])
    cid = r["added"][0]
    assert fts_ids(st, '"quake"') == [cid]
    assert fts_ids(st, '"render"') == [cid]               # heading is indexed (porter stem)
    st.upsert(doc("repo:retro-agent:f.md", version="v2"), [ch("the geforce renders unreal", "f.md > Render")])
    assert fts_ids(st, '"quake"') == []
    new = fts_ids(st, '"unreal"')
    assert len(new) == 1 and new != [cid]
    fts_ok(st)
    st.put_vectors([(new[0], blob())])
    assert st.update_text(new[0], "f.md > Render", "now about descent") is True
    assert st.update_text(new[0], "f.md > Render", "now about descent") is False     # unchanged: no write
    assert fts_ids(st, '"unreal"') == [] and fts_ids(st, '"descent"') == new
    assert st.vectors(new) == {} and [i for i, _ in st.todo_batch(5)] == new
    assert st.chunk(new[0])["text"] == "now about descent"
    fts_ok(st)
    st.delete("repo:retro-agent:f.md")
    assert fts_ids(st, '"descent"') == [] and st.stats()["chunks"] == 0
    fts_ok(st)


def test_cascade_removes_todo_and_vectors(tmp_path):
    st = mkstore(tmp_path)
    r = st.upsert(doc("repo:retro-agent:c.md"), [ch("one"), ch("two")])
    st.put_vectors([(r["added"][0], blob())])
    res = st.delete("repo:retro-agent:c.md")
    assert res == {"docs": 1, "removed": sorted(r["added"])}
    s = st.stats()
    assert (s["docs"], s["chunks"], s["embedded"], s["todo"]) == (0, 0, 0, 0)


# -------------------------------------------------------------- visibility

def _vis_fixture(st):
    st.upsert(doc("note:pub000000001", source="note", key="192.168.1.110", ts=10.0), [ch("zebra public note")])
    st.upsert(doc("note:adm000000001", source="note", key="web-17", visibility="admin", ts=11.0),
              [ch("zebra admin note")])
    st.upsert(doc("note:key000000001", source="note", key="web-42", visibility="key", ts=12.0),
              [ch("zebra private note")])


def test_visibility_in_fts_and_doc(tmp_path):
    st = mkstore(tmp_path, "memory")
    _vis_fixture(st)
    refs = lambda **kw: sorted(r["ref"] for r in st.fts('"zebra"', deadline_s=None, **kw))  # noqa: E731
    assert refs() == ["note:pub000000001"]
    assert refs(audience="admin") == ["note:adm000000001", "note:pub000000001"]
    assert refs(caller_key="web-42") == ["note:key000000001", "note:pub000000001"]
    assert refs(audience="admin", caller_key="web-42") == ["note:adm000000001", "note:key000000001",
                                                           "note:pub000000001"]
    assert refs(caller_key="web-43") == ["note:pub000000001"]
    assert refs(audience="bogus") == ["note:pub000000001"]
    # get: invisible == absent
    assert st.doc("note:adm000000001") is None
    assert st.doc("note:key000000001", audience="admin") is None
    assert st.doc("note:key000000001", caller_key="web-42")["ref"] == "note:key000000001"
    assert st.doc("note:adm000000001", unfiltered=True)["visibility"] == "admin"
    assert st.doc("note:nothere00000") is None


def test_fts_filters_sources_inject_parts_refs(tmp_path):
    st = mkstore(tmp_path)
    st.upsert(doc("repo:retro-agent:x.md"), [ch("walrus body"), ch("walrus tool", part="tool")])
    st.upsert(doc("host:duties", source="host", corpus="host", wclass="host", inject=0), [ch("walrus host")])
    hits = st.fts('"walrus"', deadline_s=None)
    assert len(hits) == 3 and all(h["db"] == "index" for h in hits)
    assert {h["text"] for h in st.fts('"walrus"', sources=["host"], deadline_s=None)} == {"walrus host"}
    assert {h["text"] for h in st.fts('"walrus"', inject_only=True, deadline_s=None)} == {"walrus body", "walrus tool"}
    assert {h["text"] for h in st.fts('"walrus"', parts=("body",), deadline_s=None)} == {"walrus body", "walrus host"}
    assert {h["ref"] for h in st.fts('"walrus"', exclude_refs=("repo:retro-agent:x.md",), deadline_s=None)} == {
        "host:duties"}
    h = st.fts('"walrus"', sources=["host"], deadline_s=None)[0]
    for k in ("db", "chunk_id", "bm25", "ref", "source", "corpus", "title", "key", "ts", "version", "visibility",
              "trusted", "inject", "wclass", "turn_hash", "meta", "heading", "text", "line_start", "line_end",
              "part", "prio", "ord"):
        assert k in h, k
    assert st.fts("", deadline_s=None) == [] and st.fts("   ", deadline_s=None) == []


def test_bm25_orders_hits_and_heading_weighs_less(tmp_path):
    st = mkstore(tmp_path)
    st.upsert(doc("repo:retro-agent:1.md"), [ch("glide glide glide wrapper wrapper")])
    st.upsert(doc("repo:retro-agent:2.md"), [ch("a long text about other things " * 20 + " glide")])
    hits = st.fts('"glide"', deadline_s=None)
    assert [h["ref"] for h in hits] == ["repo:retro-agent:1.md", "repo:retro-agent:2.md"]
    assert hits[0]["bm25"] <= hits[1]["bm25"]


def test_exclude_key_and_since(tmp_path):
    st = mkstore(tmp_path, "memory")
    k = "192.168.1.110"
    st.upsert(doc("chat:192.168.1.110:1", source="chat", key=k, ts=100.0), [ch("otter old turn")])
    st.upsert(doc("chat:192.168.1.110:2", source="chat", key=k, ts=300.0), [ch("otter new turn")])
    st.upsert(doc("chat:192.168.1.110:l000000000001", source="chat", key=k, ts=None), [ch("otter undated turn")])
    st.upsert(doc("note:000000000abc", source="note", key=k, ts=350.0), [ch("otter new note")])
    st.upsert(doc("chat:192.168.1.111:1", source="chat", key="192.168.1.111", ts=400.0), [ch("otter other box")])
    refs = lambda **kw: sorted(r["ref"] for r in st.fts('"otter"', deadline_s=None, **kw))  # noqa: E731
    assert refs(exclude_key=k, exclude_since=200.0) == ["chat:192.168.1.110:1", "chat:192.168.1.111:1"]
    assert refs(exclude_key=k, exclude_since=None) == ["chat:192.168.1.111:1"]     # None: the whole key
    assert len(refs()) == 5
    # a fleet doc carrying the same string as a box IP is not chat content
    ix = mkstore(tmp_path, "index")
    ix.upsert(doc("inventory:BOX110", source="fleet", corpus="inventory", wclass="fleet", key=k, ts=999.0),
              [ch("otter inventory")])
    assert [r["ref"] for r in ix.fts('"otter"', exclude_key=k, exclude_since=0.0, deadline_s=None)] == [
        "inventory:BOX110"]


def test_fts_deadline_interrupts_without_raising(tmp_path):
    st = mkstore(tmp_path)
    for i in range(60):
        st.upsert(doc(f"repo:retro-agent:big{i}.md"), [ch(f"lemur common words {j} " * 30) for j in range(20)])
    assert len(st.fts('"lemur"', limit=50, deadline_s=None)) == 50
    out = st.fts('"lemur" OR "common" OR "words"', limit=50, deadline_s=0.0)
    assert isinstance(out, list) and len(out) < 50
    df = st.term_df(["lemur", "common", "words", "absent"], deadline_s=0.0)
    assert isinstance(df, dict) and len(df) < 4
    # the handler is cleared afterwards: a normal query still completes
    assert len(st.fts('"lemur"', limit=5, deadline_s=None)) == 5
    with pytest.raises(sqlite3.OperationalError):
        st.fts('"unbalanced', deadline_s=None)       # a real syntax error is not swallowed


def test_term_hits_and_df(tmp_path):
    st = mkstore(tmp_path)
    a = st.upsert(doc("repo:retro-agent:t1.md"), [ch("rebooting the box"), ch("nothing")])["added"]
    b = st.upsert(doc("repo:retro-agent:t2.md"), [ch("reboot again, quickly")])["added"]
    assert st.term_hits("reboots", a + b) == {a[0], b[0]}       # stemmed like retrieval
    assert st.term_hits("reboot", [a[1]]) == set()
    assert st.term_hits("", a) == set() and st.term_hits("x", []) == set()
    assert st.term_df(["reboot", "quickly", "zzz"], deadline_s=None) == {"reboot": 2, "quickly": 1, "zzz": 0}
    assert st.term_df(['he said "hi"'], deadline_s=None) == {'he said "hi"': 0}      # quotes are escaped


# -------------------------------------------------------------- merge / find_turn

def test_merge_turn_rules(tmp_path):
    st = mkstore(tmp_path, "memory")
    ref = "chat:192.168.1.110:55"
    st.upsert(doc(ref, source="chat", key="192.168.1.110", ts=200.0, title="retro PC chat .110 - answered by A",
                  meta={"seq": 55, "backend": "a", "claude_session": None, "sources": ["spool"]},
                  turn_hash="h1"), [ch("Q: hi\nA: short", "t"), ch("tool(x) -> y", part="tool", prio=5)])
    incoming = doc(ref, source="chat", key="unknown", corpus="web-unknown", ts=150.0, visibility="admin",
                   title="retro PC chat .110 - answered by B",
                   meta={"seq": 99, "claude_session": "sid-1", "uuid": "u1", "sources": ["transcript", "spool"]},
                   turn_hash="h1", version="v2")
    r = st.merge_turn(ref, incoming, [ch("Q: hi\nA: short", "t"), ch("tool(x) -> y", part="tool", prio=5),
                                      ch("tool(z) -> w", part="tool", prio=5)])
    assert r["changed"] and len(r["kept"]) == 2 and len(r["added"]) == 1 and r["removed"] == []
    d = st.doc(ref, unfiltered=True)
    assert d["ts"] == 150.0                                       # earliest
    assert d["key"] == "192.168.1.110" and d["corpus"] == "retro-pc"      # identity stays
    assert d["visibility"] == "admin"                             # the stricter
    assert d["title"] == "retro PC chat .110 - answered by B"     # incoming title
    assert d["meta"]["seq"] == 55 and d["meta"]["backend"] == "a"         # never overwritten
    assert d["meta"]["claude_session"] == "sid-1" and d["meta"]["uuid"] == "u1"   # filled where missing
    assert d["meta"]["sources"] == ["spool", "transcript"]       # union
    # the same input again writes nothing
    again = st.merge_turn(ref, incoming, [ch("Q: hi\nA: short", "t"), ch("tool(x) -> y", part="tool", prio=5),
                                          ch("tool(z) -> w", part="tool", prio=5)])
    assert again == {"changed": False, "removed": [], "added": [], "kept": []}
    # a less strict, later record keeps the stricter visibility and earlier ts
    r3 = st.merge_turn(ref, dict(incoming, visibility="all", ts=500.0, meta={"sources": ["history"]}),
                       [ch("Q: hi\nA: a much longer answer now", "t")])
    d = st.doc(ref, unfiltered=True)
    assert d["visibility"] == "admin" and d["ts"] == 150.0 and d["meta"]["sources"] == ["spool", "transcript",
                                                                                        "history"]
    assert len(r3["removed"]) == 3 and len(r3["added"]) == 1
    # merging into a missing ref creates it
    r4 = st.merge_turn("chat:192.168.1.110:56", dict(incoming, ref="ignored"), [ch("Q: x\nA: y")])
    assert r4["changed"] and st.doc("chat:192.168.1.110:56", unfiltered=True)["key"] == "unknown"
    fts_ok(st)


def test_merge_turn_inject_is_kept_by_the_richer_record(tmp_path):
    st = mkstore(tmp_path, "memory")
    ref = "chat:web-17:9"
    st.upsert(doc(ref, source="chat", key="web-17", ts=1.0, inject=1), [ch("Q: a\nA: b")])
    st.merge_turn(ref, doc(ref, source="chat", key="web-17", ts=1.0, inject=0, version="v9"), [ch("Q: a\nA: b")])
    assert st.doc(ref)["inject"] == 1


def test_find_turn_variants(tmp_path):
    st = mkstore(tmp_path, "memory")
    mk = lambda ref, key, ts, meta=None: st.upsert(  # noqa: E731
        doc(ref, source="chat", key=key, ts=ts, turn_hash="hh", meta=meta), [ch(f"Q: q\nA: {ref}")])
    mk("chat:192.168.1.110:1", "192.168.1.110", 1000.0, {"uuid": "abc"})
    mk("chat:192.168.1.110:2", "192.168.1.110", 1300.0)
    mk("chat:192.168.1.110:3", "192.168.1.110", 5000.0)
    mk("chat:web-17:1", "web-17", 1100.0)
    st.upsert(doc("chat:192.168.1.110:4", source="chat", key="192.168.1.110", ts=1010.0, turn_hash="other"),
              [ch("Q: z\nA: z")])
    f = st.find_turn
    assert f("192.168.1.110", "hh", 1050.0)["ref"] == "chat:192.168.1.110:1"            # nearest
    assert f("192.168.1.110", "hh", 1050.0, unmatched_field="uuid")["ref"] == "chat:192.168.1.110:2"
    assert f("192.168.1.110", "hh", 3000.0) is None                                       # outside 600 s
    assert f("192.168.1.110", "hh", 3000.0, window_s=2000)["ref"] == "chat:192.168.1.110:2"
    assert f("192.168.1.110", "hh", 4000.0, window_s=2000)["ref"] == "chat:192.168.1.110:3"
    assert f(None, "hh", 1120.0)["ref"] == "chat:web-17:1"                                # any key
    assert f("192.168.1.110", "hh", None, before=2000.0)["ref"] == "chat:192.168.1.110:2"  # newest <= before
    assert f("192.168.1.110", "hh", None)["ref"] == "chat:192.168.1.110:3"                # newest
    assert f("192.168.1.111", "hh", 1000.0) is None
    got = f("192.168.1.110", "hh", 1000.0)
    assert got["chunks"] and got["meta"]["uuid"] == "abc"
    assert st.docs_by_meta("uuid", "abc")[0]["ref"] == "chat:192.168.1.110:1"
    assert st.docs_by_meta("uuid", "abc", source="note") == []
    assert st.docs_by_meta('we"ird', "x") == []


# -------------------------------------------------------------- tombstones / sessions / delete

def test_tombstones_sessions_and_notes_since(tmp_path):
    st = mkstore(tmp_path, "memory")
    st.tombstone("ref", "note:000000000001", "user")
    st.tombstone("key", "web-17", "site")
    st.tombstone("key_turn", "192.168.1.110|abc", "user")
    assert st.is_tombstoned(ref="note:000000000001")
    assert st.is_tombstoned(key="web-17") and not st.is_tombstoned(key="web-18")
    assert st.is_tombstoned(ref="note:x", key_turn="192.168.1.110|abc")
    assert not st.is_tombstoned() and not st.is_tombstoned(ref="key")
    assert st.tombstone_info("key", "web-17")["why"] == "site"
    with pytest.raises(ValueError):
        st.tombstone("doc", "x", "y")
    assert st.last_new("web-17") == 0.0
    st.add_session_end("web-17", 100.0, "new")
    st.add_session_end("web-17", 300.0, "idle")
    st.add_session_end("web-17", 200.0, "new")
    st.add_session_end("web-18", 900.0, "new")
    assert st.last_new("web-17") == 200.0
    st.upsert(doc("note:000000000002", source="note", key="web-17", ts=150.0), [ch("a")])
    st.upsert(doc("note:000000000003", source="note", key="web-17", ts=250.0), [ch("b")])
    st.upsert(doc("chat:web-17:1", source="chat", key="web-17", ts=260.0), [ch("c")])
    assert st.notes_since("web-17", 200.0) == 1 and st.notes_since("web-17", 0.0) == 2


def test_delete_prefix_is_a_range_and_refs(tmp_path):
    st = mkstore(tmp_path)
    for r in ("repo:a:x", "repo:a:y", "repo:ab:z", "repo:a%:q", "repo:b:x"):
        st.upsert(doc(r, version=r + "-v"), [ch("content " + r)])
    assert st.refs("repo:a:") == {"repo:a:x": "repo:a:x-v", "repo:a:y": "repo:a:y-v"}
    assert set(st.refs("repo:a")) == {"repo:a:x", "repo:a:y", "repo:ab:z", "repo:a%:q"}
    assert len(st.refs("")) == 5
    res = st.delete("repo:a:*")
    assert res["docs"] == 2 and len(res["removed"]) == 2
    assert sorted(st.refs("repo:")) == ["repo:a%:q", "repo:ab:z", "repo:b:x"]
    assert st.delete("repo:nothing") == {"docs": 0, "removed": []}
    with pytest.raises(ValueError):
        st.delete("*")
    fts_ok(st)


def test_delete_key(tmp_path):
    st = mkstore(tmp_path, "memory")
    st.upsert(doc("chat:web-17:1", source="chat", key="web-17", ts=1.0), [ch("a"), ch("b")])
    st.upsert(doc("note:000000000009", source="note", key="web-17", ts=2.0), [ch("c")])
    st.upsert(doc("chat:web-18:1", source="chat", key="web-18", ts=3.0), [ch("d")])
    res = st.delete_key("web-17")
    assert res["docs"] == 2 and len(res["removed"]) == 3
    assert list(st.refs("")) == ["chat:web-18:1"]


# -------------------------------------------------------------- vectors / todo / meta

def test_put_vectors_skips_vanished_and_changed_chunks(tmp_path):
    st = mkstore(tmp_path)
    ids = st.upsert(doc("repo:retro-agent:v.md"), [ch("one", "h"), ch("two", "h")])["added"]
    assert st.put_vectors([(ids[0], blob()), (999999, blob())]) == 1
    assert [i for i, _ in st.todo_batch(10)] == [ids[1]]
    # a vector embedded from text that changed meanwhile is refused
    assert st.store_vectors([(ids[1], blob(), chunk_sha("h", "stale text"))]) == []
    assert st.store_vectors([(ids[1], blob(), chunk_sha("h", "two"))]) == [ids[1]]
    assert st.stats()["todo"] == 0
    st.meta_set("embed_dim", "4")
    with pytest.raises(ValueError):
        st.put_vectors([(ids[0], blob(8))])           # never mixes dimensions
    with pytest.raises(ValueError):
        st.put_vectors([(ids[0], "not bytes")])
    st.reset_vectors()
    s = st.stats()
    assert s["embedded"] == 0 and s["todo"] == 2


def test_todo_batch_order_and_text(tmp_path):
    st = mkstore(tmp_path)
    a = st.upsert(doc("repo:retro-agent:p.md"), [ch("low prio", "H1", prio=6), ch("no heading", prio=6)])["added"]
    b = st.upsert(doc("note:000000000010", source="note", key="web-1"), [ch("a note", prio=0)])["added"]
    batch = st.todo_batch(10)
    assert [cid for cid, _ in batch] == [b[0], a[0], a[1]]
    assert dict(batch)[a[0]] == "H1\nlow prio" and dict(batch)[a[1]] == "\nno heading"
    assert st.todo_batch(1) == batch[:1]


def test_vector_rows_attrs_meta_and_stats(tmp_path):
    st = mkstore(tmp_path, "memory")
    ids = st.upsert(doc("note:000000000011", source="note", key="web-5", visibility="key", ts=7.0, inject=0,
                        wclass="note-user", title="canarytitlezz"),
                    [ch("canarytextzz"), ch("y", part="tool")])["added"]
    st.put_vectors([(i, blob(4, 0.25)) for i in ids])
    rows = list(st.vector_rows())
    assert [r[0] for r in rows] == ids and rows[0][1] == blob(4, 0.25)
    assert rows[0][2] == {"source": "note", "visibility": "key", "key": "web-5", "ts": 7.0, "trusted": 0,
                          "inject": 0, "part": "body", "wclass": "note-user"}
    assert st.attrs(ids + [424242])[ids[1]]["part"] == "tool" and 424242 not in st.attrs([424242])
    assert st.meta_get("nope") is None
    st.meta_set("embed_model", "m")
    assert st.meta_get("embed_model") == "m"
    s = st.stats()
    assert (s["docs"], s["chunks"], s["embedded"], s["todo"]) == (1, 2, 2, 0)
    assert s["sources"] == {"note": {"docs": 1, "chunks": 2}}
    assert "canary" not in json.dumps(s)                                             # counts only


def test_doc_text_parts_and_chunks_of(tmp_path):
    st = mkstore(tmp_path, "memory")
    st.upsert(doc("chat:192.168.1.110:7", source="chat", key="192.168.1.110", ts=1.0),
              [ch("Q: why\nA: because", "title"), ch("more answer", "Q: why"),
               ch("tool(a) -> b", part="tool", prio=5)])
    d = st.doc("chat:192.168.1.110:7")
    assert d["text"] == "Q: why\nA: because\n\nmore answer\n\ntool(a) -> b"
    body = st.doc("chat:192.168.1.110:7", parts=("body",))
    assert [c["part"] for c in body["chunks"]] == ["body", "body"] and "tool(a)" not in body["text"]
    assert [c["text"] for c in st.chunks_of("chat:192.168.1.110:7", parts=("body",), limit=1)] == ["Q: why\nA: because"]
    assert st.chunks_of("chat:none:1") == []
    ids = st.chunk_ids("chat:192.168.1.110:7")
    assert len(ids) == 3 and set(st.chunks(ids)) == set(ids)
    assert st.chunk(ids[0])["ref"] == "chat:192.168.1.110:7" and st.chunk(10 ** 9) is None
    assert [r[0] for r in st.scan_chunks(0, 2)] == ids[:2]
    assert st.scan_docs(0, 5)[0]["ref"] == "chat:192.168.1.110:7"
    assert st.update_doc_fields("chat:192.168.1.110:7", title="new title", meta={"a": 1}) is True
    assert st.doc("chat:192.168.1.110:7")["title"] == "new title"
    assert st.update_doc_fields("chat:none:1", title="x") is False


def test_concurrent_writers_and_readers(tmp_path):
    st = mkstore(tmp_path)
    errors = []
    stop = threading.Event()

    def writer(n):
        try:
            for i in range(25):
                st.upsert(doc(f"repo:retro-agent:w{n}-{i}.md"), [ch(f"heron {n} {i}"), ch(f"egret {i}")])
                if i % 5 == 0:
                    st.delete(f"repo:retro-agent:w{n}-{i}.md")
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    def reader():
        try:
            while not stop.is_set():
                st.fts('"heron"', deadline_s=None)
                st.stats()
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(4)]
    readers = [threading.Thread(target=reader) for _ in range(3)]
    for t in readers + threads:
        t.start()
    for t in threads:
        t.join(60)
    stop.set()
    for t in readers:
        t.join(60)
    assert errors == []
    s = st.stats()
    assert s["docs"] == 4 * 20 and s["chunks"] == 4 * 20 * 2
    fts_ok(st)
    st.close()
    with pytest.raises(sqlite3.ProgrammingError):
        st.stats()


def test_ids_are_never_reused(tmp_path):
    st = mkstore(tmp_path)
    a = st.upsert(doc("repo:retro-agent:r.md"), [ch("x")])["added"][0]
    st.delete("repo:retro-agent:r.md")
    b = st.upsert(doc("repo:retro-agent:r.md"), [ch("x")])["added"][0]
    assert b > a


def test_role_helpers():
    assert kstore.role_for_source("chat") == "memory" and kstore.role_for_source("digest") == "memory"
    assert kstore.role_for_source("repo") == "index" and kstore.role_for_source("task") == "index"
    assert kstore.role_for_ref("note:abc") == "memory" and kstore.role_for_ref("fleetbook:recipe:x") == "index"
    assert kstore.stricter("all", "admin") == "admin" and kstore.stricter("key", "admin") == "key"
    assert kstore.stricter("all", "all") == "all" and kstore.stricter("weird", "all") == "key"
    assert kstore.visible("all", None, "all", None)
    assert not kstore.visible("admin", None, "all", None) and kstore.visible("admin", None, "admin", None)
    assert kstore.visible("key", "k", "all", "k") and not kstore.visible("key", None, "all", None)
    assert not kstore.visible("other", "k", "admin", "k")
