"""In-memory vector index over one Store's embedded chunks (DESIGN.md §6.5).

A preallocated, capacity-doubling float32 matrix plus parallel attribute
arrays (chunk id, source, visibility, key, ts, trusted, inject, part, wclass).
Removal only masks a row; the arrays are compacted once more than a quarter
of the rows are dead.

Readers never take the lock: `snapshot()` hands out an immutable view. Rows
below a snapshot's length are never written again in place - an append
writes past it, growth and compaction build new arrays, and the alive mask
and attribute arrays are copied (copy-on-write) before the first in-place
change that follows a snapshot. So a search that started before an upsert,
a removal or a compaction keeps a consistent picture.

Every search filter is applied as -inf BEFORE the top-k cut: a filtered row
can never push a visible one out of the candidate list.
"""
from __future__ import annotations

import threading

import numpy as np

VIS_ALL, VIS_ADMIN, VIS_KEY, VIS_NONE = 0, 1, 2, 3
_VIS = {"all": VIS_ALL, "admin": VIS_ADMIN, "key": VIS_KEY}
PART_BODY, PART_TOOL = 0, 1
_PART = {"body": PART_BODY, "tool": PART_TOOL}
CHAT_DERIVED = ("chat", "note", "digest")
COMPACT_DEAD_FRACTION = 0.25
MIN_CAPACITY = 64

_ATTR_DTYPES = {
    "source": np.int32, "vis": np.int8, "key": np.int32, "ts": np.float64,
    "trusted": np.int8, "inject": np.int8, "part": np.int8, "wclass": np.int32,
}


def to_blob(vec) -> bytes:
    """A vector as stored in vecs.v: float32 little-endian."""
    return np.asarray(vec, dtype="<f4").reshape(-1).tobytes()


def from_blob(blob, dim: int | None = None) -> np.ndarray:
    v = np.frombuffer(bytes(blob), dtype="<f4").astype(np.float32)
    if dim is not None and v.size != dim:
        raise ValueError("vector blob has the wrong dimension")
    return v


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


class _Interner:
    """str -> small int code; codes are never reused or removed."""

    def __init__(self):
        self.codes: dict[str, int] = {}

    def code(self, s) -> int:
        if s is None:
            return -1
        s = str(s)
        c = self.codes.get(s)
        if c is None:
            c = self.codes[s] = len(self.codes)
        return c


class VIndex:
    def __init__(self, dim: int, db: str, *, capacity: int = 1024):
        self.dim = int(dim)
        if self.dim <= 0:
            raise ValueError("a VIndex needs a positive dimension")
        self.db = db
        self._lock = threading.Lock()
        cap = max(MIN_CAPACITY, int(capacity))
        self._mat = np.zeros((cap, self.dim), dtype=np.float32)
        self._ids = np.zeros(cap, dtype=np.int64)
        self._alive = np.zeros(cap, dtype=bool)
        self._a = {k: np.zeros(cap, dtype=t) for k, t in _ATTR_DTYPES.items()}
        self._n = 0
        self._dead = 0
        self._pos: dict[int, int] = {}
        self._src = _Interner()
        self._keys = _Interner()
        self._wc = _Interner()
        self._shared = False      # a snapshot holds the current alive/attr arrays
        self.load_skipped = 0

    # ------------------------------------------------------------ internals

    def _vec(self, v) -> np.ndarray:
        if isinstance(v, (bytes, bytearray, memoryview)):
            v = from_blob(v)
        v = np.asarray(v, dtype=np.float32).reshape(-1)
        if v.size != self.dim:
            raise ValueError(f"vector of dimension {v.size} for a {self.dim}-d index")
        return _unit(v)

    def _encode(self, attrs: dict, out: dict, row: int) -> None:
        if "source" in attrs:
            out["source"][row] = self._src.code(attrs.get("source"))
        if "visibility" in attrs:
            out["vis"][row] = _VIS.get(attrs.get("visibility"), VIS_NONE)
        if "key" in attrs:
            out["key"][row] = self._keys.code(attrs.get("key"))
        if "ts" in attrs:
            ts = attrs.get("ts")
            out["ts"][row] = np.nan if ts is None else float(ts)
        if "trusted" in attrs:
            out["trusted"][row] = 1 if attrs.get("trusted") else 0
        if "inject" in attrs:
            out["inject"][row] = 1 if attrs.get("inject") else 0
        if "part" in attrs:
            out["part"][row] = _PART.get(attrs.get("part") or "body", PART_BODY)
        if "wclass" in attrs:
            out["wclass"][row] = self._wc.code(attrs.get("wclass"))

    def _cow(self) -> None:
        """Copy the arrays a snapshot may still be reading before changing a
        row in place."""
        if self._shared:
            self._alive = self._alive.copy()
            self._a = {k: v.copy() for k, v in self._a.items()}
            self._shared = False

    def _reserve(self, need: int) -> None:
        cap = self._mat.shape[0]
        if need <= cap:
            return
        new = max(need, cap * 2)
        n = self._n
        mat = np.zeros((new, self.dim), dtype=np.float32)
        mat[:n] = self._mat[:n]
        ids = np.zeros(new, dtype=np.int64)
        ids[:n] = self._ids[:n]
        alive = np.zeros(new, dtype=bool)
        alive[:n] = self._alive[:n]
        attrs = {}
        for k, arr in self._a.items():
            a = np.zeros(new, dtype=arr.dtype)
            a[:n] = arr[:n]
            attrs[k] = a
        self._mat, self._ids, self._alive, self._a = mat, ids, alive, attrs
        self._shared = False

    def _remove_locked(self, chunk_ids) -> int:
        rows = []
        for cid in chunk_ids:
            r = self._pos.pop(int(cid), None)
            if r is not None:
                rows.append(r)
        if rows:
            self._cow()
            self._alive[rows] = False
            self._dead += len(rows)
        return len(rows)

    def _maybe_compact(self) -> None:
        if self._n == 0 or self._dead <= COMPACT_DEAD_FRACTION * self._n:
            return
        keep = np.flatnonzero(self._alive[:self._n])
        k = int(keep.size)
        cap = max(MIN_CAPACITY, 2 * k)
        mat = np.zeros((cap, self.dim), dtype=np.float32)
        mat[:k] = self._mat[keep]
        ids = np.zeros(cap, dtype=np.int64)
        ids[:k] = self._ids[keep]
        alive = np.zeros(cap, dtype=bool)
        alive[:k] = True
        attrs = {}
        for name, arr in self._a.items():
            a = np.zeros(cap, dtype=arr.dtype)
            a[:k] = arr[keep]
            attrs[name] = a
        self._mat, self._ids, self._alive, self._a = mat, ids, alive, attrs
        self._pos = {int(cid): i for i, cid in enumerate(ids[:k])}
        self._n, self._dead = k, 0
        self._shared = False

    # ---------------------------------------------------------------- API

    def add(self, rows) -> None:
        """rows: [(chunk_id, vector (ndarray or float32 blob), attrs dict)].
        An id already present is replaced (its old row is masked)."""
        prepared: dict[int, tuple[np.ndarray, dict]] = {}
        for cid, vec, attrs in rows:
            prepared[int(cid)] = (self._vec(vec), dict(attrs or {}))
        if not prepared:
            return
        with self._lock:
            again = [cid for cid in prepared if cid in self._pos]
            if again:
                self._remove_locked(again)
            self._reserve(self._n + len(prepared))
            row = self._n
            full = dict.fromkeys(("source", "visibility", "key", "ts", "trusted", "inject", "part", "wclass"))
            for cid, (v, attrs) in prepared.items():
                self._mat[row] = v
                self._ids[row] = cid
                self._alive[row] = True
                self._encode({**full, **attrs}, self._a, row)
                self._pos[cid] = row
                row += 1
            self._n = row
            self._maybe_compact()

    def remove(self, chunk_ids) -> None:
        with self._lock:
            if self._remove_locked(chunk_ids):
                self._maybe_compact()

    def set_attrs(self, chunk_ids, attrs: dict) -> None:
        """Update the given attribute fields (only those present in attrs) of
        rows already in the index - a re-upsert that kept a chunk but changed
        its doc's visibility, inject flag or ts."""
        with self._lock:
            rows = [self._pos[int(c)] for c in chunk_ids if int(c) in self._pos]
            if not rows:
                return
            self._cow()
            for r in rows:
                self._encode(attrs, self._a, r)

    def snapshot(self) -> "Snap":
        with self._lock:
            self._shared = True
            n = self._n
            return Snap(
                db=self.db, dim=self.dim, n=n, live=n - self._dead,
                ids=self._ids[:n], mat=self._mat[:n], alive=self._alive[:n],
                attrs={k: v[:n] for k, v in self._a.items()},
                src_codes=dict(self._src.codes), key_codes=dict(self._keys.codes))

    def __len__(self) -> int:
        return self._n - self._dead

    def __contains__(self, chunk_id) -> bool:
        return int(chunk_id) in self._pos

    def ids(self) -> list[int]:
        with self._lock:
            return sorted(self._pos)

    @property
    def capacity(self) -> int:
        return self._mat.shape[0]

    @property
    def rows_used(self) -> int:
        """Rows occupied including masked ones (what compaction reclaims)."""
        return self._n


def load(store, dim: int, *, db: str | None = None, batch: int = 2000) -> VIndex:
    """A VIndex holding every stored vector of a Store (service start-up),
    read through Store.vector_rows(). A blob of another dimension is skipped
    and counted in `load_skipped`: after the embedder identity check there
    are none, and if there were they must never be mixed in."""
    vi = VIndex(dim, db or getattr(store, "role", "?"))
    rows: list = []
    for cid, blob, attrs in store.vector_rows():
        if len(blob) != 4 * vi.dim:
            vi.load_skipped += 1
            continue
        rows.append((cid, blob, attrs))
        if len(rows) >= batch:
            vi.add(rows)
            rows = []
    if rows:
        vi.add(rows)
    return vi


class Snap:
    """An immutable view of a VIndex at one moment; safe to read without a
    lock while the index keeps changing."""

    def __init__(self, *, db, dim, n, live, ids, mat, alive, attrs, src_codes, key_codes):
        self.db = db
        self.dim = dim
        self.n = n
        self.live = live
        self.ids = ids
        self.mat = mat
        self.alive = alive
        self.attrs = attrs
        self._src_codes = src_codes
        self._key_codes = key_codes

    def __len__(self) -> int:
        return self.live

    def _q(self, qvec) -> np.ndarray:
        q = np.asarray(qvec, dtype=np.float32).reshape(-1)
        if q.size != self.dim:
            raise ValueError(f"query vector of dimension {q.size} for a {self.dim}-d index")
        return _unit(q)

    def mask(self, *, audience: str = "all", caller_key: str | None = None, sources=None,
             inject_only: bool = False, parts=("body", "tool"), exclude_key: str | None = None,
             exclude_since: float | None = None, exclude_chunk_ids=()) -> np.ndarray:
        """The rows every filter admits (visibility predicate of DESIGN.md §4
        and the purpose filters of §7.5)."""
        a = self.attrs
        m = self.alive.copy()
        vis = a["vis"]
        allowed = vis == VIS_ALL
        if audience == "admin":
            allowed |= vis == VIS_ADMIN
        if caller_key is not None:
            kc = self._key_codes.get(str(caller_key))
            if kc is not None:
                allowed |= (vis == VIS_KEY) & (a["key"] == kc)
        m &= allowed
        if sources:
            codes = [self._src_codes[s] for s in sources if s in self._src_codes]
            m &= np.isin(a["source"], np.asarray(codes, dtype=np.int32))
        if inject_only:
            m &= a["inject"] == 1
        if parts:
            want = [_PART[p] for p in parts if p in _PART]
            if len(want) < len(_PART):
                m &= np.isin(a["part"], np.asarray(want, dtype=np.int8))
        if exclude_key is not None:
            kc = self._key_codes.get(str(exclude_key))
            if kc is not None:
                chat = [self._src_codes[s] for s in CHAT_DERIVED if s in self._src_codes]
                drop = (a["key"] == kc) & np.isin(a["source"], np.asarray(chat, dtype=np.int32))
                if exclude_since is not None:
                    ts = a["ts"]
                    with np.errstate(invalid="ignore"):
                        drop &= np.isnan(ts) | (ts > float(exclude_since))
                m &= ~drop
        if exclude_chunk_ids is not None and len(exclude_chunk_ids):
            m &= ~np.isin(self.ids, np.asarray(list(exclude_chunk_ids), dtype=np.int64))
        return m

    def topk(self, qvec, k: int, *, audience: str = "all", caller_key: str | None = None,
             sources=None, inject_only: bool = False, parts=("body", "tool"),
             exclude_key: str | None = None, exclude_since: float | None = None,
             exclude_chunk_ids=()) -> list[tuple[int, float]]:
        """[(chunk_id, cosine)] best first, at most k, every filter applied as
        -inf before argpartition."""
        if self.n == 0 or k <= 0:
            return []
        q = self._q(qvec)
        m = self.mask(audience=audience, caller_key=caller_key, sources=sources,
                      inject_only=inject_only, parts=parts, exclude_key=exclude_key,
                      exclude_since=exclude_since, exclude_chunk_ids=exclude_chunk_ids)
        if not m.any():
            return []
        scores = self.mat @ q
        m &= np.isfinite(scores)
        valid = int(m.sum())
        if valid == 0:
            return []
        scores[~m] = -np.inf
        kk = min(int(k), valid)
        if kk < scores.size:
            cut = np.argpartition(-scores, kk - 1)[:kk]
            # every row tied with the k-th score competes, so ties at the
            # boundary resolve by chunk id, not by argpartition's whim
            idx = np.flatnonzero(m & (scores >= scores[cut].min()))
        else:
            idx = np.flatnonzero(m)
        order = np.lexsort((self.ids[idx], -scores[idx]))[:kk]
        idx = idx[order]
        return [(int(self.ids[i]), float(scores[i])) for i in idx]

    def cos_many(self, chunk_ids, qvec) -> dict[int, float]:
        """chunk id -> cosine with qvec, for the ids alive in this snapshot."""
        want = np.asarray([int(c) for c in chunk_ids], dtype=np.int64)
        if self.n == 0 or want.size == 0:
            return {}
        q = self._q(qvec)
        hit = np.flatnonzero(np.isin(self.ids, want) & self.alive)
        if hit.size == 0:
            return {}
        sims = self.mat[hit] @ q
        return {int(self.ids[i]): float(s) for i, s in zip(hit, sims)}

    def cos(self, chunk_id, qvec) -> float | None:
        return self.cos_many([chunk_id], qvec).get(int(chunk_id))
