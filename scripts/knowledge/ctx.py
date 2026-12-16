"""Ctx: the one write path every ingestion pass uses (DESIGN.md §6.0, §12.1).

Routing: chat|note|digest docs go to memory.db, everything else to index.db.
Every write runs under that database's write lock (by default the Store's own
`lock`), and the chunk ids a write removed leave that database's VIndex in
the SAME locked call, so a vector search can never return a chunk whose text
is gone (invariant 6). The service's embed worker takes the same lock around
"store the vectors + add them to the VIndex" (`embed_todo` does exactly
that), so the two orders can never interleave.

Redaction is the caller's job: a Ctx stores what it is given.

Stdlib only (plus store); numpy is touched only through a VIndex the service
hands in.
"""
from __future__ import annotations

import copy
import hashlib
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable

from . import config
from .store import (MEMORY_REF_PREFIXES, ROLES, Store, role_for_ref, role_for_source)

MOUNTINFO = "/proc/self/mountinfo"
SHARE_FS_TYPES = ("cifs", "smb3")
_OCTAL_RE = re.compile(r"\\([0-7]{3})")
_hung = {"thread": None}          # a share stat still blocked from an earlier check
_hung_lock = threading.Lock()


# ------------------------------------------------------------------ the share

def _unescape(field: str) -> str:
    return _OCTAL_RE.sub(lambda m: chr(int(m.group(1), 8)), field)


def share_mounted(mountinfo_text: str, root: str) -> bool:
    """Does mountinfo show a cifs (or smb3) filesystem mounted exactly at root?
    An autofs trigger alone at that path is not a mount of the share."""
    want = os.path.normpath(str(root))
    for line in mountinfo_text.splitlines():
        fields = line.split()
        if "-" not in fields:
            continue
        sep = fields.index("-")
        if sep < 5 or sep + 1 >= len(fields):
            continue
        if fields[sep + 1] in SHARE_FS_TYPES and os.path.normpath(_unescape(fields[4])) == want:
            return True
    return False


def check_share(cfg: dict | None, *, mountinfo: str | os.PathLike = MOUNTINFO,
                stat: Callable = os.stat, timeout_s: float | None = None) -> tuple[bool, str]:
    """DESIGN.md §6.0 share precondition: a cifs mount at sources.fleet.share_root
    in mountinfo AND every share_sentinel_paths entry stat-able within
    share_timeout_s, on a worker thread (a dead CIFS server blocks stat
    indefinitely). While an earlier check's stat is still blocked, no new one
    is started. -> (ok, reason); the reason names no content."""
    fleet = config.get(cfg or {}, "sources.fleet", {}) or {}
    root = fleet.get("share_root")
    sentinels = [str(p) for p in (fleet.get("share_sentinel_paths") or []) if p]
    if not root:
        return False, "no share_root configured"
    if not sentinels:
        return False, "no share sentinel configured"
    timeout = float(timeout_s if timeout_s is not None else fleet.get("share_timeout_s", 20))
    try:
        text = Path(mountinfo).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return False, f"mountinfo unreadable ({type(e).__name__})"
    if not share_mounted(text, root):
        return False, "share not mounted"
    with _hung_lock:
        prev = _hung["thread"]
        if prev is not None and prev.is_alive():
            return False, "an earlier share check is still blocked"
        result: dict = {}

        def probe() -> None:
            for i, p in enumerate(sentinels):
                try:
                    stat(p)
                except OSError as e:
                    result["err"] = f"share sentinel {i + 1} unavailable ({type(e).__name__})"
                    return
                except Exception as e:  # noqa: BLE001 - a probe failure is a failed read
                    result["err"] = f"share sentinel {i + 1} check failed ({type(e).__name__})"
                    return
            result["ok"] = True

        t = threading.Thread(target=probe, name="knowledge-share-check", daemon=True)
        _hung["thread"] = t
        t.start()
    t.join(timeout)
    if t.is_alive():
        return False, f"share sentinel stat timed out after {timeout:g}s"
    if result.get("ok"):
        return True, "ok"
    return False, result.get("err", "share check failed")


# ------------------------------------------------------------------------ Ctx

class Ctx:
    """What a pass receives: the two Stores, the redactor, the config, the
    logger, the knowledge home, the stop event and its own state (cursor)
    dict. Thread-safe: several passes, the spool thread and the embed worker
    share one Ctx (each pass through its own for_pass view)."""

    def __init__(self, memory: Store, index: Store, redactor=None, cfg: dict | None = None,
                 log: logging.Logger | None = None, home: Path | None = None,
                 stop: threading.Event | None = None, state: dict | None = None, *,
                 vindexes: dict | None = None, locks: dict | None = None,
                 deadline: float | None = None, share_check: Callable | None = None,
                 pause_check: Callable | None = None):
        self.memory = memory
        self.index = index
        self.redactor = redactor
        self.cfg = cfg if cfg is not None else {}
        self.log = log or logging.getLogger("retro-knowledge")
        self.home = Path(home) if home is not None else config.home()
        self.stop = stop if stop is not None else threading.Event()
        self.state = state if state is not None else {}
        self.vindexes = dict(vindexes or {})
        self.locks = {r: (locks or {}).get(r) or getattr(self._store(r), "lock", None) or threading.RLock()
                      for r in ROLES}
        self.deadline = deadline          # time.monotonic() value, or None
        self.share_check = share_check
        # -> None, or the reason chat/note/digest ingestion must wait (a local
        # literal source failed: DESIGN.md §5.3 fail-closed). Records then stay
        # in the spool and backfill cursors do not move.
        self.pause_check = pause_check
        self.pass_name: str | None = None

    # ------------------------------------------------------------ plumbing

    @classmethod
    def make_for_tests(cls, home, cfg: dict | None = None, *, redactor=..., vindexes=None,
                       share_check=None, pause_check=None) -> "Ctx":
        """Real Stores under home (memory.db, index.db), no VIndex unless given,
        a Redactor built from cfg unless one (or None) is passed."""
        home = config.ensure_private_dir(home)
        if cfg is None:
            cfg = config.load_config(home / "no-override.json")
        if redactor is ...:
            from .redact import Redactor
            redactor = Redactor.from_config(cfg)
        return cls(Store(config.db_path("memory", home), role="memory"),
                   Store(config.db_path("index", home), role="index"),
                   redactor, cfg, logging.getLogger("retro-knowledge.test"), home,
                   threading.Event(), {}, vindexes=vindexes, share_check=share_check,
                   pause_check=pause_check)

    def for_pass(self, name: str, deadline_s: float | None = None) -> "Ctx":
        """A view sharing everything but `state` (this pass's cursor dict,
        kept in the parent's state under the pass name) and the deadline."""
        view = copy.copy(self)
        view.state = self.state.setdefault(name, {})
        view.deadline = None if deadline_s is None else time.monotonic() + float(deadline_s)
        view.pass_name = name
        return view

    def close(self) -> None:
        for st in (self.memory, self.index):
            if st is not None:
                st.close()

    def _store(self, role: str) -> Store:
        return self.memory if role == "memory" else self.index

    def store_for(self, *, source: str | None = None, ref: str | None = None) -> Store:
        return self._store(role_for_source(source) if source is not None else role_for_ref(ref))

    def lock(self, role: str):
        return self.locks[role]

    def vindex(self, role: str):
        return self.vindexes.get(role)

    def _vremove(self, role: str, chunk_ids) -> None:
        vi = self.vindexes.get(role)
        if vi is not None and chunk_ids:
            vi.remove(chunk_ids)

    def _vrefresh(self, role: str, store: Store, chunk_ids) -> None:
        """A changed doc may have changed the attributes (visibility, inject,
        ts, ...) of the chunks it kept: copy them into the VIndex."""
        vi = self.vindexes.get(role)
        if vi is None or not chunk_ids:
            return
        live = [c for c in chunk_ids if c in vi]
        if not live:
            return
        groups: dict[tuple, list[int]] = {}
        for cid, attrs in store.attrs(live).items():
            groups.setdefault(tuple(sorted(attrs.items())), []).append(cid)
        for items, ids in groups.items():
            vi.set_attrs(ids, dict(items))

    # -------------------------------------------------------------- writes

    def upsert(self, doc: dict, chunks: list[dict]) -> dict:
        """Store.upsert in the doc's database; the removed chunk ids leave its
        VIndex and the kept ones get the doc's current attributes, under the
        database's write lock."""
        role = role_for_source(doc.get("source"))
        store = self._store(role)
        with self.locks[role]:
            res = store.upsert(doc, chunks)
            if res["changed"]:
                self._vremove(role, res["removed"])
                self._vrefresh(role, store, res.get("kept", ()))
        return res

    def merge_turn(self, ref: str, doc: dict, chunks: list[dict]) -> dict:
        role = role_for_source(doc.get("source")) if doc.get("source") else role_for_ref(ref)
        store = self._store(role)
        with self.locks[role]:
            res = store.merge_turn(ref, doc, chunks)
            if res["changed"]:
                self._vremove(role, res["removed"])
                self._vrefresh(role, store, res.get("kept", ()))
        return res

    def delete(self, ref: str) -> dict:
        """One ref, or every ref with a prefix (`<prefix>*`). A prefix that
        could match refs in both databases is refused."""
        ref = str(ref)
        if ref.endswith("*"):
            prefix = ref[:-1]
            if any(p.startswith(prefix) and p != prefix for p in MEMORY_REF_PREFIXES) or not prefix:
                raise ValueError("a delete prefix must name one database's refs")
        role = role_for_ref(ref)
        with self.locks[role]:
            res = self._store(role).delete(ref)
            self._vremove(role, res["removed"])
        return res

    def delete_key(self, key: str) -> dict:
        """Every chat-derived doc (turns, notes, digests) of a chat key. Fleet
        docs that carry the same string as a box IP are NOT chat content and
        stay."""
        with self.locks["memory"]:
            res = self.memory.delete_key(key)
            self._vremove("memory", res["removed"])
        return res

    def update_text(self, role: str, chunk_id: int, heading, text: str) -> bool:
        """Rescans: Store.update_text + the chunk leaves the VIndex until the
        embed worker re-embeds it. -> whether anything changed."""
        with self.locks[role]:
            changed = self._store(role).update_text(chunk_id, heading, text)
            if changed:
                self._vremove(role, [chunk_id])
        return changed

    def tombstoned(self, *, ref=None, key=None, key_turn=None) -> bool:
        return self.memory.is_tombstoned(ref=ref, key=key, key_turn=key_turn)

    def tombstone(self, scope: str, value: str, why: str) -> None:
        with self.locks["memory"]:
            self.memory.tombstone(scope, value, why)

    def session_end(self, key: str, ts: float, why: str) -> None:
        with self.locks["memory"]:
            self.memory.add_session_end(key, ts, why)

    def embed_todo(self, role: str, embedder, *, limit: int = 32) -> dict:
        """One embed-worker step (DESIGN.md §6.4): todo_batch and embed with no
        lock held, then - under the write lock - store the vectors (refusing
        any whose chunk changed or vanished meanwhile) and add exactly the
        stored ones to the VIndex. -> {"batch", "embedded", "skipped"}."""
        store = self._store(role)
        batch = store.todo_batch(limit)
        if not batch:
            return {"batch": 0, "embedded": 0, "skipped": 0}
        vecs = embedder.embed([text for _, text in batch])
        from .vindex import to_blob
        items = [(cid, to_blob(vecs[i]), hashlib.sha1(text.encode("utf-8")).hexdigest())
                 for i, (cid, text) in enumerate(batch)]
        with self.locks[role]:
            stored = store.store_vectors(items)
            vi = self.vindexes.get(role)
            if vi is not None and stored:
                attrs = store.attrs(stored)
                pos = {cid: i for i, (cid, _) in enumerate(batch)}
                vi.add([(cid, vecs[pos[cid]], attrs[cid]) for cid in stored if cid in attrs])
        return {"batch": len(batch), "embedded": len(stored), "skipped": len(batch) - len(stored)}

    # ------------------------------------------------------------ checks

    def deadline_passed(self) -> bool:
        return self.deadline is not None and time.monotonic() >= self.deadline

    def share_ok(self) -> tuple[bool, str]:
        if self.share_check is not None:
            got = self.share_check()
            if isinstance(got, tuple):
                return bool(got[0]), str(got[1]) if len(got) > 1 else ""
            return bool(got), "ok" if got else "share check failed"
        return check_share(self.cfg)

    def chat_paused(self) -> str | None:
        """The reason chat-derived ingestion is paused, or None. A failing
        check counts as paused: redaction that cannot be confirmed safe is
        treated as unsafe."""
        if self.pause_check is None:
            return None
        try:
            got = self.pause_check()
        except Exception as e:  # noqa: BLE001
            return f"pause check failed ({type(e).__name__})"
        return str(got) if got else None
