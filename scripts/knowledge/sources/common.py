"""What every index.db source shares (scripts/knowledge/DESIGN.md §6.0):
redact before writing, skip what has not changed, and delete only after a
complete listing - never from an empty one, never more than the deletion
floor of a source's refs in one pass (refused and reported instead).
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from .. import config

PRIO = {"note": 0, "chat": 1, "digest": 1, "fleet": 2, "superseded": 8, "md": 3, "code": 4,
        "own": 6, "mirror": 7}
TEXT_PROBE = 8000


def doc(ref: str, *, source: str, corpus: str, title: str, wclass: str, key: str | None = None,
        ts: float | None = None, visibility: str = "all", trusted: int = 0, inject: int = 1,
        meta: dict | None = None) -> dict:
    return {"ref": ref, "source": source, "corpus": corpus, "title": title, "key": key, "ts": ts,
            "visibility": visibility, "trusted": int(trusted), "inject": int(inject), "wclass": wclass,
            "turn_hash": None, "meta": meta or {}}


def version_of(d: dict, chunks: list[dict]) -> str:
    """Everything a reader could see: title, chunks, meta and the attributes
    search filters on. Same version = nothing to write."""
    h = hashlib.sha1()
    for k in ("title", "key", "visibility", "trusted", "inject", "wclass", "corpus"):
        h.update(f"{k}={d.get(k)!r}\0".encode("utf-8"))
    h.update(f"ts={round(d['ts'], 3) if d.get('ts') is not None else None}\0".encode())
    h.update(json.dumps(d.get("meta") or {}, sort_keys=True, default=str).encode("utf-8"))
    for c in chunks:
        h.update(b"\0" + str(c.get("part", "body")).encode() + b"\0" + str(c.get("prio")).encode()
                 + b"\0" + (c.get("heading") or "").encode("utf-8") + b"\n" + c["text"].encode("utf-8"))
    return h.hexdigest()[:24]


def finish(ctx, d: dict, chunks: list[dict], *, prio: int, entropy: bool = False) -> tuple[dict, list[dict]]:
    """Redact title, headings, text and meta; set prio and the version."""
    red = ctx.redactor
    d = dict(d)
    d["title"] = red.redact(d.get("title") or "")[0] or d["ref"]
    d["meta"] = red.redact_obj(d.get("meta") or {}, entropy=False)[0]
    out = []
    for c in chunks:
        c = dict(c)
        c["heading"] = red.redact(c.get("heading") or "")[0]
        c["text"] = red.redact(c.get("text") or "", entropy=entropy)[0]
        c.setdefault("prio", prio)
        if c["text"].strip():
            out.append(c)
    d["version"] = version_of(d, out)
    return d, out


def new_out(**extra) -> dict:
    out = {"upserted": 0, "skipped": 0, "deleted": 0, "errors": []}
    out.update(extra)
    return out


class Sync:
    """One source's writes in one pass: put() each doc, then close() with
    whether the listing was complete. Deletion is decided only in close()."""

    def __init__(self, ctx, prefix: str, out: dict, *, role: str = "index", floor: float | None = None):
        self.ctx, self.prefix, self.out = ctx, prefix, out
        # None = config deletion_floor. The CLI's `ingest --force-deletes` runs the
        # pass on a Ctx view carrying force_floor = 1.0 (Service.run_pass with force=True).
        self.floor = floor if floor is not None else getattr(ctx, "force_floor", None)
        self.store = ctx.memory if role == "memory" else ctx.index
        self.existing = self.store.refs(prefix)
        self.seen: set[str] = set()
        self.failed = False

    def keep(self, ref: str) -> None:
        """A ref that is still there but was not re-read this pass (unchanged
        by its cursor, or a per-item read that failed and keeps its doc)."""
        self.seen.add(ref)

    def put(self, d: dict, chunks: list[dict], *, prio: int, entropy: bool = False) -> bool:
        d, chunks = finish(self.ctx, d, chunks, prio=prio, entropy=entropy)
        self.seen.add(d["ref"])
        if self.existing.get(d["ref"]) == d["version"]:
            self.out["skipped"] += 1
            return True
        try:
            res = self.ctx.upsert(d, chunks)
        except sqlite3.OperationalError as e:
            self.out["errors"].append(f"{self.prefix.rstrip(':')}:{type(e).__name__}")
            self.failed = True
            return False
        self.out["upserted" if res.get("changed") else "skipped"] += 1
        return True

    def close(self, *, complete: bool) -> None:
        if not complete or self.failed or self.ctx.stop.is_set():
            return
        stale = sorted(r for r in self.existing if r not in self.seen)
        if not stale:
            return
        name = self.prefix.rstrip(":")
        if not self.seen:
            self.out["errors"].append(f"{name}:empty-listing")
            self.out["refused_deletes"] = self.out.get("refused_deletes", 0) + len(stale)
            return
        floor = self.floor if self.floor is not None else float(config.get(self.ctx.cfg, "deletion_floor", 0.2) or 0.2)
        allowed = max(1, int(floor * len(self.existing)))
        if len(stale) > allowed:
            self.out["errors"].append(f"{name}:deletion-floor")
            self.out["refused_deletes"] = self.out.get("refused_deletes", 0) + len(stale)
            return
        for r in stale:
            try:
                self.out["deleted"] += self.ctx.delete(r).get("docs", 0)
            except sqlite3.OperationalError as e:
                self.out["errors"].append(f"{name}:{type(e).__name__}")
                return


def read_text(path, *, max_bytes: int = 1 << 20) -> str | None:
    """A text file's content, or None when it is too big or binary (a NUL in
    the first 8000 bytes). OSError propagates: the caller decides whether it
    abandons the source."""
    p = Path(path)
    if p.stat().st_size > max_bytes:
        return None
    with open(p, "rb") as fh:
        data = fh.read(max_bytes + 1)
    if len(data) > max_bytes or b"\0" in data[:TEXT_PROBE]:
        return None
    return data.decode("utf-8", errors="replace")


def sig(st: os.stat_result) -> list:
    return [st.st_mtime_ns, st.st_size]


def local_ts(s) -> float | None:
    """'YYYY-MM-DD HH:MM:SS' (local time, as fleetbook writes) -> epoch."""
    if not isinstance(s, str) or not s.strip():
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return time.mktime(time.strptime(s.strip()[:19], fmt))
        except ValueError:
            continue
    return None


def day(ts: float | None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else "unknown date"
