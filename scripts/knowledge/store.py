"""SQLite storage for the shared knowledge store (DESIGN.md §4).

Two databases share ONE schema: memory.db (chat turns, notes, digests - the
irreplaceable part) and index.db (repos, fleet, host, tasks - rebuildable).
`role_for_source` / `role_for_ref` route between them; the tombstone and
session tables exist in both but only memory.db uses them.

Threads. A Store hands every thread its OWN connection (opened on first use,
closed by `close()`, or pruned once its thread has exited), so the service's
socket threads read without queueing behind ingestion: WAL lets readers run
while a write transaction is open. Every write method takes `Store.lock`
(an RLock) for one short transaction; `Ctx` holds the same lock around a
write plus the matching VIndex update, so the two never disagree.

Read-only mode opens `file:...?mode=ro` with `PRAGMA query_only=1` and never
creates the database file. (SQLite itself may create the `-wal`/`-shm`
sidecars of an existing WAL database when no writer has them open; they take
the database file's 0600 permissions.)

Stdlib only: the brain imports this module for its direct keyword fallback.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator

from . import config
from .chunk import HEADING_MAX, chunk_sha
from .config import SchemaError

SCHEMA_VERSION = 1

# DESIGN.md §4, verbatim. Applied statement by statement inside one
# transaction (sqlite3.executescript would commit half-way).
SCHEMA_SQL = """
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE docs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ref TEXT NOT NULL UNIQUE,            -- §4.1
  source TEXT NOT NULL,                -- chat|note|digest|fleet|host|opnote|hostfile|task|repo
  corpus TEXT NOT NULL,                -- retro-pc|web|web-unknown|fleetbook|inventory|inventory-vm|
                                       --   library|compat|host|opnote|hostfile:<name>|task|repo:<name>
  title TEXT,                          -- generated for chat|note|digest|task; redacted always
  key TEXT,                            -- chat key for chat-derived docs; box IP for fleet docs
  ts REAL,                             -- event time; NULL = unknown (no recency boost)
  version TEXT NOT NULL,               -- content hash / blob sha; same version = skip
  visibility TEXT NOT NULL,            -- 'all' | 'admin' | 'key' (no default: the writer decides)
  trusted INTEGER NOT NULL,            -- §1.1
  inject INTEGER NOT NULL,             -- §7.5
  wclass TEXT NOT NULL,                -- weight class, §7.3 (weights live in config)
  turn_hash TEXT,                      -- chat only
  meta TEXT                            -- JSON; every string value redacted
);
CREATE INDEX docs_key ON docs(key, ts);
CREATE INDEX docs_turn ON docs(turn_hash);
CREATE INDEX docs_source ON docs(source, corpus);
CREATE TABLE chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  doc_id INTEGER NOT NULL REFERENCES docs(id) ON DELETE CASCADE,
  ord INTEGER NOT NULL,
  part TEXT NOT NULL DEFAULT 'body',   -- 'body' | 'tool'
  heading TEXT,                        -- <= 160 chars
  text TEXT NOT NULL,                  -- REDACTED
  line_start INTEGER, line_end INTEGER,
  prio INTEGER NOT NULL,               -- embedding order, §6.4
  sha TEXT NOT NULL                    -- sha1(heading + "\\n" + text): reuse on re-upsert
);
CREATE INDEX chunks_doc ON chunks(doc_id, ord);
CREATE VIRTUAL TABLE chunks_fts USING fts5(heading, text, content='chunks', content_rowid='id',
                                           tokenize='porter unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE chunks_fts_v USING fts5vocab(chunks_fts, 'row');
CREATE TRIGGER chunks_ai AFTER INSERT ON chunks BEGIN
  INSERT INTO chunks_fts(rowid, heading, text) VALUES (new.id, new.heading, new.text); END;
CREATE TRIGGER chunks_ad AFTER DELETE ON chunks BEGIN
  INSERT INTO chunks_fts(chunks_fts, rowid, heading, text) VALUES ('delete', old.id, old.heading, old.text); END;
CREATE TRIGGER chunks_au AFTER UPDATE OF heading, text ON chunks BEGIN
  INSERT INTO chunks_fts(chunks_fts, rowid, heading, text) VALUES ('delete', old.id, old.heading, old.text);
  INSERT INTO chunks_fts(rowid, heading, text) VALUES (new.id, new.heading, new.text); END;
CREATE TABLE todo (chunk_id INTEGER PRIMARY KEY REFERENCES chunks(id) ON DELETE CASCADE,
                   prio INTEGER NOT NULL);
CREATE INDEX todo_prio ON todo(prio, chunk_id);
CREATE TABLE vecs (chunk_id INTEGER PRIMARY KEY REFERENCES chunks(id) ON DELETE CASCADE,
                   v BLOB NOT NULL);   -- float32 little-endian, L2-normalized, dim = meta.embed_dim
CREATE TABLE tombstones (scope TEXT NOT NULL, value TEXT NOT NULL, ts REAL NOT NULL, why TEXT,
                         PRIMARY KEY (scope, value));      -- scope: ref | key | key_turn
CREATE TABLE sessions (key TEXT NOT NULL, ts REAL NOT NULL, why TEXT NOT NULL);
CREATE INDEX sessions_key ON sessions(key, ts);
"""

ROLES = ("memory", "index")
MEMORY_SOURCES = ("chat", "note", "digest")
MEMORY_REF_PREFIXES = ("chat:", "note:", "digest:")
VISIBILITIES = ("all", "admin", "key")
STRICTNESS = {"all": 0, "admin": 1, "key": 2}
TOMBSTONE_SCOPES = ("ref", "key", "key_turn")
PARTS = ("body", "tool")
DEFAULT_PRIO = 4
JOURNAL_SIZE_LIMIT = 64 * 1024 * 1024
PROGRESS_STEPS = 500          # VM instructions between deadline checks
DF_CAP = 10000                # term_df stops counting here: beyond it a term is simply common
_IN_BATCH = 500               # ids per IN (...) list
_SCAN_BATCH = 2000

DOC_FIELDS = ("ref", "source", "corpus", "title", "key", "ts", "version", "visibility",
              "trusted", "inject", "wclass", "turn_hash", "meta")
ATTR_FIELDS = ("source", "visibility", "key", "ts", "trusted", "inject", "part", "wclass")
_DOC_COLS = ", ".join(f"d.{f}" for f in DOC_FIELDS)
_CHUNK_COLS = "c.id AS chunk_id, c.ord, c.part, c.heading, c.text, c.line_start, c.line_end, c.prio"
_ATTR_COLS = "d.source, d.visibility, d.key, d.ts, d.trusted, d.inject, c.part, d.wclass"
_UNSET = object()


class ReadOnlyStoreError(PermissionError):
    """A write was attempted on a Store opened read-only."""


# ----------------------------------------------------------------- predicates

def role_for_source(source: str | None) -> str:
    """chat|note|digest live in memory.db; everything else in index.db."""
    return "memory" if source in MEMORY_SOURCES else "index"


def role_for_ref(ref: str | None) -> str:
    return "memory" if str(ref or "").startswith(MEMORY_REF_PREFIXES) else "index"


def stricter(a: str | None, b: str | None) -> str:
    """The stricter of two visibilities (key > admin > all); unknown counts as key."""
    sa, sb = STRICTNESS.get(a or "", 2), STRICTNESS.get(b or "", 2)
    if sa == sb:
        return a if a in STRICTNESS else "key"
    winner = a if sa > sb else b
    return winner if winner in STRICTNESS else "key"


def visible(visibility: str | None, key: str | None, audience: str, caller_key: str | None) -> bool:
    """The visibility predicate of DESIGN.md §4, in Python (the SQL form lives in
    Store._filter_sql, the numpy form in vindex.Snap.topk). An unknown
    visibility is visible to nobody."""
    if visibility == "all":
        return True
    if visibility == "admin":
        return audience == "admin"
    if visibility == "key":
        return caller_key is not None and key is not None and key == caller_key
    return False


def row_passes(row: dict, *, audience: str = "all", caller_key: str | None = None,
               sources=None, inject_only: bool = False, parts=PARTS,
               exclude_key: str | None = None, exclude_since: float | None = None,
               exclude_refs=()) -> bool:
    """Every read filter (visibility, sources, inject, parts, the exclusion of a
    key's own chat-derived docs, excluded refs) applied to one row dict - the
    same rules Store.fts applies in SQL, used on rows fetched by id."""
    if not visible(row.get("visibility"), row.get("key"), audience, caller_key):
        return False
    if sources and row.get("source") not in sources:
        return False
    if inject_only and not row.get("inject"):
        return False
    if parts and (row.get("part") or "body") not in parts:
        return False
    if (exclude_key is not None and row.get("source") in MEMORY_SOURCES
            and row.get("key") == exclude_key):
        ts = row.get("ts")
        if exclude_since is None or ts is None or ts > exclude_since:
            return False
    if exclude_refs and row.get("ref") in exclude_refs:
        return False
    return True


# -------------------------------------------------------------------- helpers

def _schema_statements(sql: str) -> list[str]:
    out, buf = [], ""
    for line in sql.splitlines(keepends=True):
        buf += line
        if sqlite3.complete_statement(buf):
            if buf.strip():
                out.append(buf.strip())
            buf = ""
    if buf.strip():
        raise SchemaError("schema text ends inside a statement")
    return out


def _is_interrupt(e: BaseException) -> bool:
    return (getattr(e, "sqlite_errorname", "") == "SQLITE_INTERRUPT"
            or "interrupt" in str(e).lower())


def _prefix_upper(prefix: str) -> str | None:
    """The smallest string greater than every string starting with prefix, or
    None when the last character cannot be incremented (a range query then
    falls back to substr)."""
    if not prefix:
        return None
    cp = ord(prefix[-1]) + 1
    if cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
        return None
    return prefix[:-1] + chr(cp)


def _chunks_of_list(seq: list, n: int = _IN_BATCH) -> Iterator[list]:
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _qs(n: int) -> str:
    return ",".join("?" * n)


def _dump_meta(meta) -> str | None:
    if meta is None:
        return None
    if not isinstance(meta, dict):
        raise TypeError("doc meta must be a dict or None")
    return json.dumps(meta, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _load_meta(raw) -> dict:
    if not raw:
        return {}
    try:
        v = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def _clip_heading(h) -> str | None:
    if h is None:
        return None
    h = str(h)
    return h[:HEADING_MAX]


def _opt_int(v) -> int | None:
    if v is None:
        return None
    return int(v)


def _norm_doc(doc: dict) -> dict:
    """Validate a doc dict and bring it to column form. No defaults for
    visibility/trusted/inject: the writer decides (DESIGN.md §4)."""
    if not isinstance(doc, dict):
        raise TypeError("doc must be a dict")
    out = {}
    for f in ("ref", "source", "corpus", "version", "wclass"):
        v = doc.get(f)
        if not isinstance(v, str) or not v:
            raise ValueError(f"doc field {f!r} must be a non-empty string")
        out[f] = v
    vis = doc.get("visibility")
    if vis not in VISIBILITIES:
        raise ValueError("doc visibility must be one of all|admin|key")
    out["visibility"] = vis
    key = doc.get("key")
    if key is not None and not isinstance(key, str):
        raise ValueError("doc key must be a string or None")
    if vis == "key" and not key:
        raise ValueError("a key-visibility doc needs a key")
    out["key"] = key
    for f in ("trusted", "inject"):
        if doc.get(f) is None:
            raise ValueError(f"doc field {f!r} is required")
        out[f] = 1 if doc.get(f) else 0
    ts = doc.get("ts")
    if ts is not None:
        ts = float(ts)
        if not math.isfinite(ts):
            raise ValueError("doc ts must be finite or None")
    out["ts"] = ts
    title = doc.get("title")
    out["title"] = None if title is None else str(title)
    th = doc.get("turn_hash")
    out["turn_hash"] = None if th is None else str(th)
    meta = doc.get("meta")
    _dump_meta(meta)                     # validates JSON-serializability
    out["meta"] = dict(meta) if isinstance(meta, dict) else None
    return out


def _norm_chunks(chunks) -> list[dict]:
    rows = []
    for ch in chunks or ():
        if not isinstance(ch, dict):
            raise TypeError("each chunk must be a dict")
        text = ch.get("text")
        if not isinstance(text, str):
            raise ValueError("chunk text must be a string")
        heading = _clip_heading(ch.get("heading"))
        part = ch.get("part") or "body"
        if part not in PARTS:
            raise ValueError("chunk part must be body|tool")
        prio = ch.get("prio")
        rows.append({
            "heading": heading, "text": text, "part": part,
            "prio": DEFAULT_PRIO if prio is None else int(prio),
            "line_start": _opt_int(ch.get("line_start")),
            "line_end": _opt_int(ch.get("line_end")),
            "sha": chunk_sha(heading, text),
        })
    return rows


def _union(a, b) -> list:
    out = []
    for seq in (a, b):
        if seq is None:
            continue
        if isinstance(seq, (str, bytes)) or not isinstance(seq, (list, tuple)):
            seq = [seq]
        for x in seq:
            if x not in out:
                out.append(x)
    return out


def _merge_docs(stored: dict, inc: dict) -> dict:
    """DESIGN.md §6.1.4 metadata merge. ts = earliest non-NULL; meta = stored
    plus the incoming keys it lacks (None counts as lacking), meta['sources']
    the union; visibility the stricter; title the incoming one when it has
    one. source, corpus, key and wclass stay the stored ones (the ref - and
    so the key - is the doc's identity: an unattributed transcript turn that
    merges into a keyed turn must not relabel it); inject is the OR of both
    (the merged text keeps the better answer) and trusted the AND; version
    follows the incoming doc."""
    m = dict(inc)
    for f in ("source", "corpus", "key", "wclass"):
        if stored.get(f) is not None:
            m[f] = stored[f]
    ts = [t for t in (stored.get("ts"), inc.get("ts")) if t is not None]
    m["ts"] = min(ts) if ts else None
    meta = dict(stored.get("meta") or {})
    for k, v in (inc.get("meta") or {}).items():
        if k == "sources":
            continue
        if meta.get(k) is None and v is not None:
            meta[k] = v
    srcs = _union((stored.get("meta") or {}).get("sources"), (inc.get("meta") or {}).get("sources"))
    if srcs:
        meta["sources"] = srcs
    m["meta"] = meta or None
    m["visibility"] = stricter(stored.get("visibility"), inc.get("visibility"))
    m["title"] = inc.get("title") or stored.get("title")
    if m["visibility"] == "key" and not m["key"]:
        m["key"] = inc.get("key")
    m["inject"] = 1 if (stored.get("inject") or inc.get("inject")) else 0
    m["trusted"] = 1 if (stored.get("trusted") and inc.get("trusted")) else 0
    m["turn_hash"] = inc.get("turn_hash") or stored.get("turn_hash")
    return m


# ---------------------------------------------------------------------- Store

class Store:
    """One knowledge database (role 'memory' or 'index'). See the module
    docstring for the threading model and DESIGN.md §4 for the contract."""

    def __init__(self, path, *, role: str, readonly: bool = False, timeout: float = 30.0):
        if role not in ROLES:
            raise ValueError(f"unknown database role {role!r}")
        self.path = Path(path)
        self.role = role
        self.readonly = bool(readonly)
        self.timeout = float(timeout)
        self.lock = threading.RLock()       # THE write lock of this database
        self._tl = threading.local()
        self._reg = threading.Lock()
        self._conns: list[tuple[threading.Thread, sqlite3.Connection]] = []
        self._closed = False
        if self.readonly:
            if not self.path.is_file():
                raise FileNotFoundError(f"no {role} database to open read-only")
        else:
            self._precreate()
        c = self._conn()
        try:
            self._check_schema(c)
        except BaseException:
            self.close()
            raise
        if not self.readonly:
            config.private_file(self.path)

    # ---------------------------------------------------------- connections

    def _precreate(self) -> None:
        """Create the file 0600 BEFORE SQLite opens it, so it is never
        world-readable for a moment (the sidecars inherit its mode)."""
        if not self.path.parent.exists():
            config.ensure_private_dir(self.path.parent)
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
        except FileExistsError:
            pass

    def _open(self) -> sqlite3.Connection:
        if self.readonly:
            target = self.path.absolute().as_uri() + "?mode=ro"
            c = sqlite3.connect(target, uri=True, timeout=self.timeout,
                                isolation_level=None, check_same_thread=False)
        else:
            c = sqlite3.connect(str(self.path), timeout=self.timeout,
                                isolation_level=None, check_same_thread=False)
        try:
            c.row_factory = sqlite3.Row
            c.execute(f"PRAGMA busy_timeout={max(0, int(self.timeout * 1000))}")
            c.execute("PRAGMA foreign_keys=ON")
            c.execute(f"PRAGMA journal_size_limit={JOURNAL_SIZE_LIMIT}")
            if self.role == "memory":
                c.execute("PRAGMA synchronous=FULL")
                c.execute("PRAGMA secure_delete=ON")
            else:
                c.execute("PRAGMA synchronous=NORMAL")
            if self.readonly:
                c.execute("PRAGMA query_only=1")
            else:
                mode = c.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if str(mode).lower() != "wal":
                    raise sqlite3.OperationalError(f"cannot switch {self.role}.db to WAL")
        except BaseException:
            c.close()
            raise
        return c

    def _conn(self) -> sqlite3.Connection:
        c = getattr(self._tl, "c", None)
        if c is not None:
            return c
        if self._closed:
            raise sqlite3.ProgrammingError("the Store is closed")
        c = self._open()
        with self._reg:
            if self._closed:
                c.close()
                raise sqlite3.ProgrammingError("the Store is closed")
            alive = []
            for t, cc in self._conns:
                if t.is_alive():
                    alive.append((t, cc))
                else:
                    try:
                        cc.close()
                    except sqlite3.Error:
                        pass
            alive.append((threading.current_thread(), c))
            self._conns = alive
        self._tl.c = c
        return c

    def close(self) -> None:
        with self._reg:
            self._closed = True
            conns, self._conns = self._conns, []
        for _, c in conns:
            try:
                c.close()
            except sqlite3.Error:
                pass
        self._tl = threading.local()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _check_schema(self, c: sqlite3.Connection) -> None:
        v = c.execute("PRAGMA user_version").fetchone()[0]
        if v == SCHEMA_VERSION:
            return
        if self.readonly or v != 0:
            raise SchemaError(f"{self.role}.db has schema version {v}; this code knows {SCHEMA_VERSION}")
        with self.lock:
            c.execute("BEGIN IMMEDIATE")
            try:
                v = c.execute("PRAGMA user_version").fetchone()[0]
                if v == 0:
                    if c.execute("SELECT count(*) FROM sqlite_master WHERE name = 'docs'").fetchone()[0]:
                        raise SchemaError(f"{self.role}.db has tables but no schema version")
                    for stmt in _schema_statements(SCHEMA_SQL):
                        c.execute(stmt)
                    c.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                elif v != SCHEMA_VERSION:
                    raise SchemaError(f"{self.role}.db has schema version {v}; this code knows {SCHEMA_VERSION}")
                c.execute("COMMIT")
            except BaseException:
                self._rollback(c)
                raise

    @staticmethod
    def _rollback(c: sqlite3.Connection) -> None:
        try:
            if c.in_transaction:
                c.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def _writable(self) -> None:
        if self.readonly:
            raise ReadOnlyStoreError(f"{self.role}.db is open read-only")

    @contextmanager
    def _txn(self):
        """One short write transaction on this thread's connection; the
        caller holds self.lock."""
        c = self._conn()
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
        except BaseException:
            self._rollback(c)
            raise
        else:
            c.execute("COMMIT")

    @contextmanager
    def _read(self):
        """A consistent snapshot across several SELECTs (WAL read transaction)."""
        c = self._conn()
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN")
        try:
            yield c
        finally:
            self._rollback(c)

    @contextmanager
    def _deadline(self, c: sqlite3.Connection, deadline_s: float | None):
        if deadline_s is None:
            yield
            return
        end = time.monotonic() + max(0.0, float(deadline_s))
        c.set_progress_handler(lambda: 1 if time.monotonic() >= end else 0, PROGRESS_STEPS)
        try:
            yield
        finally:
            c.set_progress_handler(None, 0)

    # ------------------------------------------------------------- row forms

    def _doc_dict(self, row) -> dict:
        d = {f: row[f] for f in DOC_FIELDS}
        d["meta"] = _load_meta(d["meta"])
        d["db"] = self.role
        return d

    def _hit_dict(self, row) -> dict:
        d = dict(row)
        d["meta"] = _load_meta(d.get("meta"))
        d["db"] = self.role
        return d

    @staticmethod
    def _chunk_dict(row) -> dict:
        return {"chunk_id": row["id"], "ord": row["ord"], "part": row["part"],
                "heading": row["heading"], "text": row["text"],
                "line_start": row["line_start"], "line_end": row["line_end"],
                "prio": row["prio"], "sha": row["sha"]}

    def _doc_chunks(self, c, doc_id: int, parts=None, limit: int | None = None) -> list[dict]:
        sql = "SELECT * FROM chunks WHERE doc_id = ?"
        params: list = [doc_id]
        if parts:
            parts = tuple(parts)
            sql += f" AND part IN ({_qs(len(parts))})"
            params += list(parts)
        sql += " ORDER BY ord, id"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        return [self._chunk_dict(r) for r in c.execute(sql, params)]

    def _full_doc(self, c, row, parts=PARTS) -> dict:
        d = self._doc_dict(row)
        chunks = self._doc_chunks(c, row["id"], parts)
        d["chunks"] = chunks
        d["text"] = "\n\n".join(ch["text"] for ch in chunks)
        return d

    # ------------------------------------------------------------- writes

    def _write_doc(self, c, d: dict, doc_id: int | None) -> int:
        vals = (d["source"], d["corpus"], d["title"], d["key"], d["ts"], d["version"],
                d["visibility"], d["trusted"], d["inject"], d["wclass"], d["turn_hash"],
                _dump_meta(d["meta"]))
        if doc_id is None:
            cur = c.execute(
                "INSERT INTO docs(ref, source, corpus, title, key, ts, version, visibility,"
                " trusted, inject, wclass, turn_hash, meta) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (d["ref"],) + vals)
            return cur.lastrowid
        c.execute(
            "UPDATE docs SET source=?, corpus=?, title=?, key=?, ts=?, version=?, visibility=?,"
            " trusted=?, inject=?, wclass=?, turn_hash=?, meta=? WHERE id=?",
            vals + (doc_id,))
        return doc_id

    def _sync_chunks(self, c, doc_id: int, rows: list[dict]) -> tuple[list, list, list]:
        """Keep every stored chunk whose sha matches an incoming one (its FTS
        row and vector stay), delete the rest, insert the new ones with a
        todo row. Duplicate shas are each matched once."""
        pool: dict[str, list] = {}
        for r in c.execute("SELECT id, sha, ord, part, line_start, line_end, prio FROM chunks"
                           " WHERE doc_id = ? ORDER BY ord, id", (doc_id,)):
            pool.setdefault(r["sha"], []).append(r)
        keep, new = [], []
        for ordn, ch in enumerate(rows):
            cands = pool.get(ch["sha"])
            if cands:
                keep.append((cands.pop(0), ordn, ch))
            else:
                new.append((ordn, ch))
        removed = [r["id"] for lst in pool.values() for r in lst]
        for part in _chunks_of_list(removed):
            c.execute(f"DELETE FROM chunks WHERE id IN ({_qs(len(part))})", part)
        kept = []
        for old, ordn, ch in keep:
            kept.append(old["id"])
            if (old["ord"], old["part"], old["line_start"], old["line_end"], old["prio"]) != \
                    (ordn, ch["part"], ch["line_start"], ch["line_end"], ch["prio"]):
                c.execute("UPDATE chunks SET ord=?, part=?, line_start=?, line_end=?, prio=?"
                          " WHERE id=?", (ordn, ch["part"], ch["line_start"], ch["line_end"],
                                          ch["prio"], old["id"]))
                if old["prio"] != ch["prio"]:
                    c.execute("UPDATE todo SET prio=? WHERE chunk_id=?", (ch["prio"], old["id"]))
        added = []
        for ordn, ch in new:
            cur = c.execute(
                "INSERT INTO chunks(doc_id, ord, part, heading, text, line_start, line_end, prio, sha)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (doc_id, ordn, ch["part"], ch["heading"], ch["text"], ch["line_start"],
                 ch["line_end"], ch["prio"], ch["sha"]))
            added.append(cur.lastrowid)
            c.execute("INSERT INTO todo(chunk_id, prio) VALUES (?, ?)", (cur.lastrowid, ch["prio"]))
        return removed, added, kept

    def upsert(self, doc: dict, chunks: list[dict]) -> dict:
        """-> {"changed", "removed", "added", "kept"}. The same ref + version
        writes nothing. Otherwise the doc row is replaced and the chunks are
        synced by sha (unchanged chunks keep their vectors - invariant 6)."""
        self._writable()
        d = _norm_doc(doc)
        rows = _norm_chunks(chunks)
        with self.lock:
            c = self._conn()
            cur = c.execute("SELECT id, version FROM docs WHERE ref = ?", (d["ref"],)).fetchone()
            if cur is not None and cur["version"] == d["version"]:
                return {"changed": False, "removed": [], "added": [], "kept": []}
            with self._txn() as c:
                cur = c.execute("SELECT id, version FROM docs WHERE ref = ?", (d["ref"],)).fetchone()
                if cur is not None and cur["version"] == d["version"]:
                    return {"changed": False, "removed": [], "added": [], "kept": []}
                doc_id = self._write_doc(c, d, cur["id"] if cur is not None else None)
                removed, added, kept = self._sync_chunks(c, doc_id, rows)
        return {"changed": True, "removed": removed, "added": added, "kept": kept}

    def merge_turn(self, ref: str, doc: dict, chunks: list[dict]) -> dict:
        """Like upsert, but merging into an existing turn (DESIGN.md §6.1.4):
        see _merge_docs for the column rules. The chunks are replaced by the
        given list (the caller computes the merged text), kept by sha. Merging
        the same input twice writes nothing the second time."""
        self._writable()
        inc = _norm_doc(dict(doc, ref=ref))
        rows = _norm_chunks(chunks)
        with self.lock, self._txn() as c:
            cur = c.execute(f"SELECT d.id, {_DOC_COLS} FROM docs d WHERE d.ref = ?", (ref,)).fetchone()
            if cur is None:
                doc_id = self._write_doc(c, inc, None)
                removed, added, kept = self._sync_chunks(c, doc_id, rows)
                return {"changed": True, "removed": removed, "added": added, "kept": kept}
            stored = self._doc_dict(cur)
            merged = _merge_docs(stored, inc)
            doc_changed = any(
                (merged[f] or None) != (stored[f] or None) if f == "meta" else merged[f] != stored[f]
                for f in DOC_FIELDS)
            existing = [(r["sha"], r["part"], r["line_start"], r["line_end"], r["prio"])
                        for r in c.execute("SELECT sha, part, line_start, line_end, prio FROM chunks"
                                           " WHERE doc_id = ? ORDER BY ord, id", (cur["id"],))]
            incoming = [(r["sha"], r["part"], r["line_start"], r["line_end"], r["prio"]) for r in rows]
            if not doc_changed and existing == incoming:
                return {"changed": False, "removed": [], "added": [], "kept": []}
            if doc_changed:
                self._write_doc(c, merged, cur["id"])
            if existing == incoming:
                kept = [r[0] for r in c.execute("SELECT id FROM chunks WHERE doc_id = ? ORDER BY ord, id",
                                                (cur["id"],))]
                return {"changed": True, "removed": [], "added": [], "kept": kept}
            removed, added, kept = self._sync_chunks(c, cur["id"], rows)
        return {"changed": True, "removed": removed, "added": added, "kept": kept}

    def _delete_doc_ids(self, c, doc_ids: list[int]) -> list[int]:
        removed: list[int] = []
        for part in _chunks_of_list(doc_ids):
            removed += [r[0] for r in c.execute(
                f"SELECT id FROM chunks WHERE doc_id IN ({_qs(len(part))}) ORDER BY id", part)]
            # Chunks first and explicitly: the FTS 'delete' trigger needs the old row.
            c.execute(f"DELETE FROM chunks WHERE doc_id IN ({_qs(len(part))})", part)
            c.execute(f"DELETE FROM docs WHERE id IN ({_qs(len(part))})", part)
        return removed

    def _ref_where(self, ref: str) -> tuple[str, list]:
        if ref.endswith("*"):
            prefix = ref[:-1]
            if not prefix:
                raise ValueError("refusing to match every ref with a bare '*'")
            hi = _prefix_upper(prefix)
            if hi is None:
                return "ref >= ? AND substr(ref, 1, ?) = ?", [prefix, len(prefix), prefix]
            return "ref >= ? AND ref < ?", [prefix, hi]
        return "ref = ?", [ref]

    def delete(self, ref: str) -> dict:
        """-> {"docs": n, "removed": [chunk ids]}. A ref ending '*' deletes
        every ref with that prefix (a range query, never LIKE)."""
        self._writable()
        where, params = self._ref_where(str(ref))
        with self.lock, self._txn() as c:
            ids = [r[0] for r in c.execute(f"SELECT id FROM docs WHERE {where}", params)]
            removed = self._delete_doc_ids(c, ids) if ids else []
        return {"docs": len(ids), "removed": removed}

    def delete_key(self, key: str) -> dict:
        """Every doc of this database carrying that key."""
        self._writable()
        with self.lock, self._txn() as c:
            ids = [r[0] for r in c.execute("SELECT id FROM docs WHERE key = ?", (key,))]
            removed = self._delete_doc_ids(c, ids) if ids else []
        return {"docs": len(ids), "removed": removed}

    def update_text(self, chunk_id: int, heading, text: str) -> bool:
        """Rescans: replace a chunk's (re-redacted) heading and text in place;
        its vector is dropped and the chunk queued for embedding again. The
        caller removes the chunk from the VIndex (Ctx.update_text does).
        -> False (nothing written) when the chunk is gone or unchanged."""
        self._writable()
        if not isinstance(text, str):
            raise ValueError("chunk text must be a string")
        heading = _clip_heading(heading)
        sha = chunk_sha(heading, text)
        with self.lock, self._txn() as c:
            row = c.execute("SELECT prio, sha FROM chunks WHERE id = ?", (int(chunk_id),)).fetchone()
            if row is None or row["sha"] == sha:
                return False
            c.execute("UPDATE chunks SET heading=?, text=?, sha=? WHERE id=?",
                      (heading, text, sha, int(chunk_id)))
            c.execute("DELETE FROM vecs WHERE chunk_id = ?", (int(chunk_id),))
            c.execute("INSERT OR REPLACE INTO todo(chunk_id, prio) VALUES (?, ?)", (int(chunk_id), row["prio"]))
        return True

    def update_doc_fields(self, ref: str, *, title=_UNSET, meta=_UNSET) -> bool:
        """Rescans: replace a doc's (re-redacted) title and/or meta without
        touching its chunks or version. -> False when the ref is absent."""
        self._writable()
        sets, params = [], []
        if title is not _UNSET:
            sets.append("title = ?")
            params.append(None if title is None else str(title))
        if meta is not _UNSET:
            sets.append("meta = ?")
            params.append(_dump_meta(meta))
        if not sets:
            return False
        with self.lock, self._txn() as c:
            cur = c.execute(f"UPDATE docs SET {', '.join(sets)} WHERE ref = ?", params + [ref])
            return cur.rowcount > 0

    def tombstone(self, scope: str, value: str, why: str) -> None:
        self._writable()
        if scope not in TOMBSTONE_SCOPES:
            raise ValueError("tombstone scope must be ref|key|key_turn")
        with self.lock, self._txn() as c:
            c.execute("INSERT OR REPLACE INTO tombstones(scope, value, ts, why) VALUES (?,?,?,?)",
                      (scope, str(value), time.time(), why))

    def add_session_end(self, key: str, ts: float, why: str) -> None:
        self._writable()
        with self.lock, self._txn() as c:
            c.execute("INSERT INTO sessions(key, ts, why) VALUES (?,?,?)", (key, float(ts), str(why)))

    def store_vectors(self, items: Iterable) -> list[int]:
        """put_vectors, returning the ids actually stored. An item is
        (chunk_id, blob) or (chunk_id, blob, sha1_of_the_embedded_text): with
        the sha, a vector embedded from text that has changed since
        (update_text, re-upsert) is refused - todo_batch's text is exactly
        heading + "\\n" + text, so its sha1 equals chunk.chunk_sha()."""
        self._writable()
        items = [tuple(it) for it in items]
        if not items:
            return []
        dim = self.meta_get("embed_dim")
        want = 4 * int(dim) if dim else None
        for it in items:
            blob = it[1]
            if not isinstance(blob, (bytes, bytearray, memoryview)):
                raise ValueError("a vector must be bytes (float32 little-endian)")
            n = len(blob)
            if n == 0 or n % 4 or (want is not None and n != want):
                raise ValueError("a vector has the wrong length for this database's embed_dim")
        stored = []
        with self.lock, self._txn() as c:
            for it in items:
                cid = int(it[0])
                sha = it[2] if len(it) > 2 else None
                row = c.execute("SELECT sha FROM chunks WHERE id = ?", (cid,)).fetchone()
                if row is None or (sha is not None and row["sha"] != sha):
                    continue
                c.execute("INSERT OR REPLACE INTO vecs(chunk_id, v) VALUES (?, ?)", (cid, bytes(it[1])))
                c.execute("DELETE FROM todo WHERE chunk_id = ?", (cid,))
                stored.append(cid)
        return stored

    def put_vectors(self, items: list[tuple]) -> int:
        """ONE transaction: insert the vectors, delete their todo rows; ids
        whose chunk vanished meanwhile are skipped. -> how many were stored."""
        return len(self.store_vectors(items))

    def reset_vectors(self) -> None:
        """Drop every vector and queue every chunk for embedding (embedder
        identity changed)."""
        self._writable()
        with self.lock, self._txn() as c:
            c.execute("DELETE FROM vecs")
            c.execute("INSERT OR REPLACE INTO todo(chunk_id, prio) SELECT id, prio FROM chunks")

    def optimize_fts(self) -> None:
        self._writable()
        with self.lock, self._txn() as c:
            c.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('optimize')")

    def checkpoint(self, mode: str = "TRUNCATE") -> tuple:
        """PRAGMA wal_checkpoint(<mode>) after large passes and purges."""
        self._writable()
        mode = str(mode).upper()
        if mode not in ("PASSIVE", "FULL", "RESTART", "TRUNCATE"):
            raise ValueError("unknown checkpoint mode")
        with self.lock:
            return tuple(self._conn().execute(f"PRAGMA wal_checkpoint({mode})").fetchone())

    def backup_to(self, dest) -> None:
        """A consistent full copy (sqlite backup API) at dest, mode 0600."""
        dest = Path(dest)
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.close(fd)
        dst = sqlite3.connect(str(dest))
        try:
            self._conn().backup(dst)
        finally:
            dst.close()
        config.private_file(dest)

    def meta_set(self, k: str, v: str) -> None:
        self._writable()
        with self.lock, self._txn() as c:
            c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES (?, ?)", (str(k), None if v is None else str(v)))

    # -------------------------------------------------------------- reads

    def meta_get(self, k: str) -> str | None:
        row = self._conn().execute("SELECT v FROM meta WHERE k = ?", (str(k),)).fetchone()
        return None if row is None else row[0]

    def refs(self, prefix: str) -> dict[str, str]:
        """ref -> version for every ref starting with prefix (range query)."""
        prefix = str(prefix or "")
        c = self._conn()
        if not prefix:
            return {r[0]: r[1] for r in c.execute("SELECT ref, version FROM docs")}
        where, params = self._ref_where(prefix + "*")
        return {r[0]: r[1] for r in c.execute(f"SELECT ref, version FROM docs WHERE {where}", params)}

    def is_tombstoned(self, *, ref=None, key=None, key_turn=None) -> bool:
        conds, params = [], []
        for scope, value in (("ref", ref), ("key", key), ("key_turn", key_turn)):
            if value is not None:
                conds.append("(scope = ? AND value = ?)")
                params += [scope, str(value)]
        if not conds:
            return False
        row = self._conn().execute(f"SELECT 1 FROM tombstones WHERE {' OR '.join(conds)} LIMIT 1",
                                   params).fetchone()
        return row is not None

    def tombstone_info(self, scope: str, value: str) -> dict | None:
        """{"ts", "why"} of one tombstone, or None - lets a pass compare a
        record's time with when its key was purged."""
        row = self._conn().execute("SELECT ts, why FROM tombstones WHERE scope = ? AND value = ?",
                                   (scope, str(value))).fetchone()
        return None if row is None else {"ts": row[0], "why": row[1]}

    def last_new(self, key: str) -> float:
        """ts of the key's last session_end why='new', else 0.0."""
        row = self._conn().execute("SELECT max(ts) FROM sessions WHERE key = ? AND why = 'new'",
                                   (key,)).fetchone()
        return float(row[0]) if row and row[0] is not None else 0.0

    def notes_since(self, key: str, since: float) -> int:
        row = self._conn().execute("SELECT count(*) FROM docs WHERE source = 'note' AND key = ?"
                                   " AND ts > ?", (key, float(since))).fetchone()
        return int(row[0])

    def doc(self, ref: str, *, audience: str = "all", caller_key: str | None = None,
            parts=PARTS, unfiltered: bool = False) -> dict | None:
        """The doc dict plus "chunks" (in ord order, filtered by parts) and
        "text" (those chunks joined). None when absent OR not visible to
        (audience, caller_key) - indistinguishable on purpose. unfiltered=True
        is for the service's own reads."""
        with self._read() as c:
            row = c.execute(f"SELECT d.id, {_DOC_COLS} FROM docs d WHERE d.ref = ?", (ref,)).fetchone()
            if row is None:
                return None
            if not unfiltered and not visible(row["visibility"], row["key"], audience, caller_key):
                return None
            return self._full_doc(c, row, tuple(parts) if parts else PARTS)

    def find_turn(self, key: str | None, turn_hash: str, ts: float | None = None, *,
                  window_s: float = 600, unmatched_field: str | None = None,
                  before: float | None = None) -> dict | None:
        """The nearest chat doc with that turn_hash (DESIGN.md §6.1.4), as
        doc(ref, unfiltered=True) returns it. key None = any key. With ts: the
        doc nearest to ts within window_s. With before: the newest with
        ts <= before. unmatched_field: only docs whose meta lacks that field
        (absent or null). Neither ts nor before: the newest."""
        sql = f"SELECT d.id, {_DOC_COLS} FROM docs d WHERE d.source = 'chat' AND d.turn_hash = ?"
        params: list = [turn_hash]
        if key is not None:
            sql += " AND d.key = ?"
            params.append(key)
        if unmatched_field:
            sql += " AND json_extract(d.meta, ?) IS NULL"
            params.append(_json_path(unmatched_field))
        if before is not None:
            sql += " AND d.ts IS NOT NULL AND d.ts <= ?"
            params.append(float(before))
        if ts is not None:
            sql += " AND d.ts IS NOT NULL AND abs(d.ts - ?) <= ? ORDER BY abs(d.ts - ?), d.id LIMIT 1"
            params += [float(ts), float(window_s), float(ts)]
        else:
            sql += " ORDER BY d.ts IS NULL, d.ts DESC, d.id DESC LIMIT 1"
        with self._read() as c:
            row = c.execute(sql, params).fetchone()
            return None if row is None else self._full_doc(c, row)

    def docs_by_meta(self, field: str, value, *, source: str | None = None, limit: int = 10) -> list[dict]:
        """Docs whose meta[field] == value, newest first (e.g. a Claude session
        id -> its chat key). Doc dicts without chunks."""
        sql = f"SELECT d.id, {_DOC_COLS} FROM docs d WHERE json_extract(d.meta, ?) = ?"
        params: list = [_json_path(field), value]
        if source is not None:
            sql += " AND d.source = ?"
            params.append(source)
        sql += " ORDER BY d.ts IS NULL, d.ts DESC, d.id DESC LIMIT ?"
        params.append(int(limit))
        return [self._doc_dict(r) for r in self._conn().execute(sql, params)]

    def newest_turn(self, key: str) -> dict | None:
        """The key's newest chat turn (by ts; a turn of unknown time counts as
        oldest), as doc(ref, unfiltered=True) returns it - /forget last."""
        with self._read() as c:
            row = c.execute(f"SELECT d.id, {_DOC_COLS} FROM docs d WHERE d.source = 'chat' AND d.key = ?"
                            " ORDER BY d.ts IS NULL, d.ts DESC, d.id DESC LIMIT 1", (key,)).fetchone()
            return None if row is None else self._full_doc(c, row)

    def list_docs(self, *, source: str | None = None, key: str | None = None, since: float | None = None,
                  prefix: str | None = None, limit: int = 200) -> list[dict]:
        """Doc rows WITHOUT chunk text, newest first (unknown time last) - the
        CLI's list/export. Unfiltered: the operator's own tool."""
        sql = f"SELECT d.id, {_DOC_COLS} FROM docs d WHERE 1=1"
        params: list = []
        if source:
            sql += " AND d.source = ?"
            params.append(str(source))
        if key:
            sql += " AND d.key = ?"
            params.append(str(key))
        if since is not None:
            sql += " AND d.ts IS NOT NULL AND d.ts >= ?"
            params.append(float(since))
        if prefix:
            upper = _prefix_upper(prefix)
            if upper:
                sql += " AND d.ref >= ? AND d.ref < ?"
                params += [prefix, upper]
            else:
                sql += " AND substr(d.ref, 1, ?) = ?"
                params += [len(prefix), prefix]
        sql += " ORDER BY d.ts IS NULL, d.ts DESC, d.id DESC LIMIT ?"
        params.append(max(1, int(limit)))
        with self._read() as c:
            return [self._doc_dict(r) for r in c.execute(sql, params)]

    def chat_activity(self) -> list[dict]:
        """Per chat key with timed turns: {"key", "n", "last_ts"} (digests)."""
        rows = self._conn().execute(
            "SELECT key, count(*), max(ts) FROM docs WHERE source = 'chat' AND key IS NOT NULL"
            " AND ts IS NOT NULL GROUP BY key").fetchall()
        return [{"key": r[0], "n": int(r[1]), "last_ts": float(r[2])} for r in rows]

    def count_turns_after(self, key: str, after_ts: float) -> int:
        """How many timed chat turns of the key have ts > after_ts."""
        row = self._conn().execute("SELECT count(*) FROM docs WHERE source = 'chat' AND key = ?"
                                   " AND ts IS NOT NULL AND ts > ?", (key, float(after_ts))).fetchone()
        return int(row[0])

    def turns_after(self, key: str, after_ts: float, limit: int = 200) -> list[dict]:
        """The key's timed chat turns with ts > after_ts, oldest first, as
        doc(ref, unfiltered=True) returns them."""
        with self._read() as c:
            rows = c.execute(f"SELECT d.id, {_DOC_COLS} FROM docs d WHERE d.source = 'chat' AND d.key = ?"
                             " AND d.ts IS NOT NULL AND d.ts > ? ORDER BY d.ts, d.id LIMIT ?",
                             (key, float(after_ts), int(limit))).fetchall()
            return [self._full_doc(c, r) for r in rows]

    def last_session_end(self, key: str) -> float:
        """ts of the key's newest session_end of any kind, else 0.0."""
        row = self._conn().execute("SELECT max(ts) FROM sessions WHERE key = ?", (key,)).fetchone()
        return float(row[0]) if row and row[0] is not None else 0.0

    def meta_values(self, field: str, key: str) -> list:
        """The distinct non-null meta[field] values of a key's docs (a key purge
        collects its Claude session ids before the docs go)."""
        rows = self._conn().execute("SELECT DISTINCT json_extract(meta, ?) FROM docs WHERE key = ?"
                                    " AND json_extract(meta, ?) IS NOT NULL",
                                    (_json_path(field), key, _json_path(field))).fetchall()
        return [r[0] for r in rows]

    def _filter_sql(self, *, audience, caller_key, sources, inject_only, parts,
                    exclude_key, exclude_since, exclude_refs) -> tuple[str, list]:
        audience = "admin" if audience == "admin" else "all"
        w = ["(d.visibility = 'all' OR (d.visibility = 'admin' AND ? = 'admin')"
             " OR (d.visibility = 'key' AND ? IS NOT NULL AND d.key IS ?))"]
        p: list = [audience, caller_key, caller_key]
        if sources:
            src = [str(s) for s in sources]
            w.append(f"d.source IN ({_qs(len(src))})")
            p += src
        if inject_only:
            w.append("d.inject = 1")
        parts = tuple(parts) if parts else PARTS
        if set(parts) != set(PARTS):
            w.append(f"c.part IN ({_qs(len(parts))})")
            p += list(parts)
        if exclude_key is not None:
            mem = ",".join(f"'{s}'" for s in MEMORY_SOURCES)
            if exclude_since is None:
                w.append(f"NOT (d.key IS ? AND d.source IN ({mem}))")
                p.append(exclude_key)
            else:
                w.append(f"NOT (d.key IS ? AND d.source IN ({mem}) AND (d.ts IS NULL OR d.ts > ?))")
                p += [exclude_key, float(exclude_since)]
        if exclude_refs:
            refs = [str(r) for r in exclude_refs]
            w.append(f"d.ref NOT IN ({_qs(len(refs))})")
            p += refs
        return " AND ".join(w), p

    def fts(self, query: str, *, limit: int = 50, audience: str = "all", caller_key: str | None = None,
            sources=None, inject_only: bool = False, parts=PARTS, exclude_key: str | None = None,
            exclude_since: float | None = None, exclude_refs=(), deadline_s: float | None = 0.4) -> list[dict]:
        """FTS5 candidates for a MATCH string built by search.py, best first
        (bm25(chunks_fts, 0.5, 1.0), lower = better) -> [{"db", "chunk_id",
        "bm25", doc fields..., chunk fields...}]. The deadline interrupts the
        query through a progress handler; an interrupted query returns what
        it has (usually nothing - the rows are sorted) and never raises."""
        if not query or not str(query).strip():
            return []
        where, params = self._filter_sql(
            audience=audience, caller_key=caller_key, sources=sources, inject_only=inject_only,
            parts=parts, exclude_key=exclude_key, exclude_since=exclude_since, exclude_refs=exclude_refs)
        sql = (f"SELECT {_CHUNK_COLS}, bm25(chunks_fts, 0.5, 1.0) AS bm25, {_DOC_COLS}"
               " FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid"
               " JOIN docs d ON d.id = c.doc_id"
               f" WHERE chunks_fts MATCH ? AND {where} ORDER BY bm25, c.id LIMIT ?")
        out: list[dict] = []
        c = self._conn()
        with self._deadline(c, deadline_s):
            try:
                for row in c.execute(sql, [str(query)] + params + [int(limit)]):
                    out.append(self._hit_dict(row))
            except sqlite3.OperationalError as e:
                if not _is_interrupt(e):
                    raise
        return out

    @staticmethod
    def _phrase(term: str) -> str:
        return '"' + str(term).replace('"', '""') + '"'

    def term_hits(self, term: str, chunk_ids) -> set[int]:
        """The chunk ids among chunk_ids that match one query term (an FTS5
        phrase, porter-stemmed exactly like retrieval)."""
        ids = [int(i) for i in chunk_ids]
        if not ids or not str(term).strip():
            return set()
        c = self._conn()
        out: set[int] = set()
        for part in _chunks_of_list(ids):
            out.update(r[0] for r in c.execute(
                f"SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? AND rowid IN ({_qs(len(part))})",
                [self._phrase(term)] + part))
        return out

    def term_df(self, terms, *, deadline_s: float | None = 0.4) -> dict[str, int]:
        """term -> number of chunks matching it, counted up to DF_CAP (a MATCH
        count per quoted term, so a term is stemmed and split exactly as
        retrieval does it - chunks_fts_v holds stemmed tokens, which a raw
        query term cannot be looked up by). Terms not counted before the
        deadline are absent from the result."""
        out: dict[str, int] = {}
        c = self._conn()
        with self._deadline(c, deadline_s):
            for t in terms:
                if not str(t).strip():
                    continue
                try:
                    row = c.execute("SELECT count(*) FROM (SELECT 1 FROM chunks_fts WHERE chunks_fts MATCH ?"
                                    " LIMIT ?)", (self._phrase(t), DF_CAP)).fetchone()
                except sqlite3.OperationalError as e:
                    if _is_interrupt(e):
                        break
                    raise
                out[t] = int(row[0])
        return out

    def chunks(self, chunk_ids) -> dict[int, dict]:
        """chunk id -> the row an fts() hit carries (minus bm25), unfiltered.
        Vanished ids are simply absent."""
        ids = [int(i) for i in chunk_ids]
        out: dict[int, dict] = {}
        if not ids:
            return out
        with self._read() as c:
            for part in _chunks_of_list(ids):
                for row in c.execute(f"SELECT {_CHUNK_COLS}, {_DOC_COLS} FROM chunks c"
                                     f" JOIN docs d ON d.id = c.doc_id WHERE c.id IN ({_qs(len(part))})",
                                     part):
                    out[row["chunk_id"]] = self._hit_dict(row)
        return out

    def chunk(self, chunk_id: int) -> dict | None:
        return self.chunks([chunk_id]).get(int(chunk_id))

    def chunk_ids(self, refs) -> list[int]:
        """Chunk ids of one ref or several (exact refs)."""
        if isinstance(refs, str):
            refs = [refs]
        refs = [str(r) for r in refs]
        out: list[int] = []
        c = self._conn()
        for part in _chunks_of_list(refs):
            out += [r[0] for r in c.execute(
                f"SELECT c.id FROM chunks c JOIN docs d ON d.id = c.doc_id WHERE d.ref IN ({_qs(len(part))})"
                " ORDER BY c.id", part)]
        return out

    def chunks_of(self, ref: str, *, parts=None, limit: int | None = None) -> list[dict]:
        """A doc's chunks in ord order (unfiltered), optionally only some parts
        and at most limit of them."""
        with self._read() as c:
            row = c.execute("SELECT id FROM docs WHERE ref = ?", (ref,)).fetchone()
            return [] if row is None else self._doc_chunks(c, row["id"], parts, limit)

    def vectors(self, chunk_ids) -> dict[int, bytes]:
        ids = [int(i) for i in chunk_ids]
        out: dict[int, bytes] = {}
        c = self._conn()
        for part in _chunks_of_list(ids):
            for r in c.execute(f"SELECT chunk_id, v FROM vecs WHERE chunk_id IN ({_qs(len(part))})", part):
                out[r[0]] = bytes(r[1])
        return out

    def todo_min_prio(self) -> int | None:
        """The most urgent queued embedding priority (todo_prio index), or None
        when nothing waits - the embed worker serves the database whose queue
        holds the lower number first (DESIGN.md §6.4)."""
        row = self._conn().execute("SELECT min(prio) FROM todo").fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def todo_batch(self, limit: int) -> list[tuple[int, str]]:
        """(chunk_id, heading + "\\n" + text) by prio, then id."""
        rows = self._conn().execute(
            "SELECT t.chunk_id, c.heading, c.text FROM todo t JOIN chunks c ON c.id = t.chunk_id"
            " ORDER BY t.prio, t.chunk_id LIMIT ?", (int(limit),)).fetchall()
        return [(r[0], (r[1] or "") + "\n" + r[2]) for r in rows]

    @staticmethod
    def _attrs(row) -> dict:
        return {f: row[f] for f in ATTR_FIELDS}

    def vector_rows(self) -> Iterator[tuple[int, bytes, dict]]:
        """(chunk_id, vector blob, attrs) for every embedded chunk, read in
        short id-ordered batches (no long-lived transaction)."""
        last = 0
        while True:
            rows = self._conn().execute(
                f"SELECT v.chunk_id, v.v, {_ATTR_COLS} FROM vecs v JOIN chunks c ON c.id = v.chunk_id"
                " JOIN docs d ON d.id = c.doc_id WHERE v.chunk_id > ? ORDER BY v.chunk_id LIMIT ?",
                (last, _SCAN_BATCH)).fetchall()
            if not rows:
                return
            for r in rows:
                yield r["chunk_id"], bytes(r["v"]), self._attrs(r)
            last = rows[-1]["chunk_id"]

    def attrs(self, chunk_ids) -> dict[int, dict]:
        """chunk id -> {source, visibility, key, ts, trusted, inject, part,
        wclass} (the VIndex attributes) for the ids that still exist."""
        ids = [int(i) for i in chunk_ids]
        out: dict[int, dict] = {}
        c = self._conn()
        for part in _chunks_of_list(ids):
            for r in c.execute(f"SELECT c.id AS chunk_id, {_ATTR_COLS} FROM chunks c"
                               f" JOIN docs d ON d.id = c.doc_id WHERE c.id IN ({_qs(len(part))})", part):
                out[r["chunk_id"]] = self._attrs(r)
        return out

    def scan_chunks(self, after_id: int = 0, limit: int = 1000) -> list[tuple[int, str | None, str]]:
        """(chunk_id, heading, text) with id > after_id, ascending - for
        rescans and the audit, which walk everything in short reads."""
        return [(r[0], r[1], r[2]) for r in self._conn().execute(
            "SELECT id, heading, text FROM chunks WHERE id > ? ORDER BY id LIMIT ?",
            (int(after_id), int(limit)))]

    def scan_docs(self, after_id: int = 0, limit: int = 1000) -> list[dict]:
        """{"id", "ref", "title", "meta"} with id > after_id, ascending."""
        return [{"id": r[0], "ref": r[1], "title": r[2], "meta": _load_meta(r[3])}
                for r in self._conn().execute(
                    "SELECT id, ref, title, meta FROM docs WHERE id > ? ORDER BY id LIMIT ?",
                    (int(after_id), int(limit)))]

    def stats(self) -> dict:
        """Counts only - never text."""
        with self._read() as c:
            def one(sql: str) -> int:
                return int(c.execute(sql).fetchone()[0])
            by_source = {}
            for r in c.execute("SELECT d.source, count(DISTINCT d.id), count(c.id) FROM docs d"
                               " LEFT JOIN chunks c ON c.doc_id = d.id GROUP BY d.source"):
                by_source[r[0]] = {"docs": int(r[1]), "chunks": int(r[2])}
            return {
                "role": self.role,
                "docs": one("SELECT count(*) FROM docs"),
                "chunks": one("SELECT count(*) FROM chunks"),
                "embedded": one("SELECT count(*) FROM vecs"),
                "todo": one("SELECT count(*) FROM todo"),
                "tombstones": one("SELECT count(*) FROM tombstones"),
                "sessions": one("SELECT count(*) FROM sessions"),
                "sources": by_source,
            }


def _json_path(field: str) -> str:
    """A JSON path naming one top-level meta key, quoted so any key works."""
    return '$."' + str(field).replace("\\", "\\\\").replace('"', '\\"') + '"'
