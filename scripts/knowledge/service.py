"""The knowledge service: the ONE writer of the shared knowledge store
(DESIGN.md §6, §8, §11).

It owns the writer lock, both databases, the redactor's literal values, the
embedders and the in-memory vector indexes, and it runs:

* every ingestion pass on its own thread and schedule (chat, fleet, repos),
  each with a deadline, its cursor persisted in `<home>/state.json`;
* the literal loader (local sources fail CLOSED: chat ingestion pauses; the
  vault is best effort) and the rescan that re-redacts stored text whenever
  the literal set changes - including at every start;
* the embedder loader ("serve first": the socket answers in keyword mode at
  once) and the embed worker, most urgent priority first, under a load gate;
* the socket server - one JSON request line per connection, one JSON
  response line - and the status writer (counts only, never text);
* the daily memory.db backup.

Nothing here logs or publishes content: logs and status.json carry refs,
counts, timings, exception classes and source names only (invariant 14).

The CLI (`scripts/retro_knowledge.py`) reuses Service.handle() in-process
through `Service.open_oneshot()` when no service answers - same code, same
lock, no threads.
"""
from __future__ import annotations

import base64
import errno
import fcntl
import json
import logging
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from . import VERSION, config
from . import embed as kembed
from . import search as ksearch
from . import vindex as kvindex
from .config import ConfigError, Pass, SchemaError
from .ctx import Ctx
from .redact import Redactor, load_local_literals, load_vault_literals
from .sources import chat as src_chat
from .sources import fleet as src_fleet
from .sources import repos as src_repos
from .store import ROLES, Store

log = logging.getLogger("retro-knowledge")

PROTO_V = 2
EXIT_USAGE = 2
EXIT_CONFIG = 3
REQ_MAX = 1 << 20
RESP_MAX = 4 << 20
READ_DEADLINE_S = 5.0
LOCK_WAIT_S = 30.0
SOCKET_WORKERS = 16
GET_DEFAULT_CHARS = ksearch.GET_DEFAULT_CHARS
RESCAN_BATCH = 1000
BIG_PASS_CHANGES = 500
NOTE_MAX_DEFAULT = 2000
_SAFE_ERR_RE = re.compile(r"[^A-Za-z0-9_.:+\-]")
_LITERAL_COUNT_KEY = "literals.count."
_IDENT_KEYS = ("embed_model", "embed_dim", "embed_ver", "ort_ver", "query_instruction")
_GROUPS = {"chat": ("spool", "history", "interrupted", "local-stores", "transcripts", "digests",
                    "chat-retention"),
           "fleet": ("fleetbook", "inventory", "library", "compat", "host", "opnotes", "hostfiles",
                     "tasks", "primer"),
           "repos": ("repos",), "mirrors": ("mirrors-fetch",)}
_CHAT_PASSES = frozenset(_GROUPS["chat"])


class StartError(Exception):
    """The service cannot start; `code` is the process exit status."""

    def __init__(self, code: int, why: str):
        super().__init__(why)
        self.code = code


def safe_err(s) -> str:
    """An error string fit for status/logs: the sources' convention is
    `<source>:<reason-or-class>`; anything else is filtered to that alphabet."""
    return _SAFE_ERR_RE.sub("_", str(s))[:80]


def code_rev(root: Path | None = None) -> str:
    """The checkout's HEAD (12 chars), read without taking any git lock."""
    root = root or Path(__file__).resolve().parents[2]
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    try:
        p = subprocess.run(["git", "-C", str(root), "rev-parse", "--short=12", "HEAD"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return p.stdout.strip() if p.returncode == 0 and p.stdout.strip() else "unknown"


def acquire_writer_lock(path: Path, wait_s: float) -> int:
    """flock(LOCK_EX) on `<home>/writer.lock`, retried for wait_s seconds.
    -> the fd (held for the process' life). StartError(3) when still held."""
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    end = time.monotonic() + max(0.0, float(wait_s))
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError as e:
            if e.errno not in (errno.EAGAIN, errno.EACCES):
                os.close(fd)
                raise StartError(EXIT_CONFIG, f"writer lock failed ({type(e).__name__})") from None
            if time.monotonic() >= end:
                os.close(fd)
                raise StartError(EXIT_CONFIG, "the writer lock is held by another process") from None
            time.sleep(0.2)


def _loadavg1() -> float:
    try:
        return os.getloadavg()[0]
    except OSError:
        return 0.0


def _probe_blob(vec) -> str:
    import numpy as np
    return base64.b64encode(np.asarray(vec, dtype="<f4").tobytes()).decode("ascii")


def _probe_cos(blob_b64: str | None, vec) -> float:
    if not blob_b64:
        return -1.0
    import numpy as np
    try:
        a = np.frombuffer(base64.b64decode(blob_b64), dtype="<f4")
    except (ValueError, TypeError):
        return -1.0
    b = np.asarray(vec, dtype="<f4")
    if a.shape != b.shape:
        return -1.0
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return -1.0
    return float(np.dot(a, b) / (na * nb))


class _CountingEmbedder:
    """The bulk embedder, counting inputs longer than the model reads
    (embedder.truncated in status)."""

    def __init__(self, inner):
        self.inner = inner
        self.truncated = 0
        self.embedded = 0

    def embed(self, texts):
        try:
            self.truncated += int(self.inner.count_truncated(texts))
        except Exception:  # noqa: BLE001 - a count must never stop embedding
            pass
        out = self.inner.embed(texts)
        self.embedded += len(texts)
        return out

    def __getattr__(self, name):
        return getattr(self.inner, name)


# What `status` reports of the last digests pass (sources/digest.py run()):
# the counts, and which of its early stops (all ints, 1 when set) it hit.
DIGEST_COUNTS = ("digested", "candidates", "skipped", "busy", "unavailable", "paused", "disabled")


class Service:
    """See the module docstring. `handle()` is the socket op dispatcher and
    is testable without a socket; `start()`/`stop()` run the daemon;
    `open_oneshot()` gives the CLI the same handlers in-process."""

    def __init__(self, cfg: dict, *, home=None, embedder_factory: Callable | None = None,
                 passes: list[Pass] | None = None, allow_test_embedder: bool = False,
                 clock: Callable[[], float] = time.time, sock=None, status_file=None,
                 lock_wait_s: float = LOCK_WAIT_S, vault_loader: Callable | None = None,
                 local_loader: Callable | None = None):
        self.cfg = cfg
        self.home = Path(home) if home is not None else config.home()
        self.embedder_factory = embedder_factory
        self._passes_override = passes
        self.allow_test_embedder = bool(allow_test_embedder)
        self.clock = clock
        self.sock_path = Path(sock) if sock is not None else config.sock_path()
        self.status_file = Path(status_file) if status_file is not None else config.status_path()
        self.lock_wait_s = float(lock_wait_s)
        self.vault_loader = vault_loader or load_vault_literals
        self.local_loader = local_loader or load_local_literals
        self.stop_ev = threading.Event()
        self.phase = "starting"
        self.started: float | None = None
        self.code_rev = "unknown"
        self.ctx: Ctx | None = None
        self.redactor: Redactor | None = None
        self._lock_fd: int | None = None
        self._threads: list[threading.Thread] = []
        self._running = False                 # daemon threads (vs the CLI's oneshot)
        self._passes: dict[str, Pass] = {}
        self._triggers: dict[str, threading.Event] = {}
        self._force: set[str] = set()
        self._force_lock = threading.Lock()
        self._pass_status: dict[str, dict] = {}
        self._state_lock = threading.Lock()
        self._state_json: dict[str, str] = {}
        self._repo_status: dict = {}
        self._mirror_status: dict = {}
        self._digest_status: dict = {}
        # redaction
        self._lit_lock = threading.Lock()
        self._local_ok = False                # every local source loaded at least once
        self._local_problems: dict[str, str] = {}
        self._vault_state = "loading"
        self._vault_count = 0
        self._rescan_ev = threading.Event()
        self._literal_ev = threading.Event()  # refresh requested
        self._rescan_status = {"runs": 0, "changed": 0, "running": False, "last_s": None}
        # embedder
        self.emb_state = "loading"
        self.emb_reason: str | None = None
        self.emb_model: str | None = None
        self.bulk: _CountingEmbedder | None = None
        self.query_emb = None
        self.last_embed_ts: float | None = None   # the last batch that stored a vector
        # socket
        self._listener: socket.socket | None = None
        self._sock_ino: tuple | None = None
        self._pool: ThreadPoolExecutor | None = None
        self._sock_stats = {"requests": 0, "errors": 0, "ok": False}
        self._sock_lock = threading.Lock()

    # ================================================================ start

    def _open(self, *, lock_wait_s: float) -> None:
        """Lock, stores, redactor, state, Ctx - shared by start() and the CLI."""
        try:
            config.ensure_private_dir(self.home)
        except OSError as e:
            raise StartError(EXIT_CONFIG, f"knowledge home unusable ({type(e).__name__})") from None
        self._lock_fd = acquire_writer_lock(self.home / "writer.lock", lock_wait_s)
        opened: list[Store] = []
        try:
            for role in ROLES:
                opened.append(Store(config.db_path(role, self.home), role=role))
        except Exception as e:  # noqa: BLE001 - an unopenable DB is a config error
            for st in opened:
                st.close()
            self._release_lock()
            why = str(e) if isinstance(e, SchemaError) else f"database open failed ({type(e).__name__})"
            raise StartError(EXIT_CONFIG, why) from None
        memory, index = opened
        self.redactor = Redactor.from_config(self.cfg)
        state = self._load_state()
        self.ctx = Ctx(memory, index, self.redactor, self.cfg, log, self.home, self.stop_ev, state,
                       vindexes={}, pause_check=self._pause_reason)
        self.code_rev = code_rev()

    def open_oneshot(self, *, vault: bool = False) -> "Service":
        """The CLI's in-process writer: the lock WITHOUT waiting (refused when
        a service holds it), local literals (fail-closed like the service),
        optionally the vault; no threads, no embedder."""
        self._open(lock_wait_s=0.0)
        self._load_local_literals()
        if vault:
            self._load_vault_literals()
        self._passes = {p.name: p for p in self._all_passes()}
        self.phase = "oneshot"
        return self

    def start(self) -> None:
        self.started = self.clock()
        self._open(lock_wait_s=self.lock_wait_s)
        self._running = True
        self._load_local_literals()
        self._rescan_ev.set()                       # §5.3: rescan at every start
        passes = self._all_passes()
        for p in passes:                            # keys exist before any pass thread runs
            self.ctx.state.setdefault(p.name, {})
            self._passes[p.name] = p
            self._triggers[p.name] = threading.Event()
            self._pass_status[p.name] = {"last_ok": None, "last_error": None, "last_pass_s": None,
                                         "running_since": None, "errors": 0, "runs": 0,
                                         "every_s": float(p.every_s)}
        self._start_socket()
        self._spawn("knowledge-status", self._status_loop)
        self._spawn("knowledge-literals", self._literal_loop)
        self._spawn("knowledge-embedder", self._embedder_loop)
        for p in passes:
            self._spawn(f"knowledge-pass-{p.name}", self._pass_loop, p)
        self._update_phase()
        log.info("service started: %d passes, socket %s, code %s", len(passes),
                 "up" if self._sock_stats["ok"] else "DOWN", self.code_rev)

    def _spawn(self, name: str, fn, *args) -> None:
        t = threading.Thread(target=self._guarded, args=(name, fn) + args, name=name, daemon=True)
        self._threads.append(t)
        t.start()

    def _guarded(self, name: str, fn, *args) -> None:
        try:
            fn(*args)
        except Exception as e:  # noqa: BLE001 - one thread's death is reported, not fatal
            log.error("thread %s died (%s)", name, type(e).__name__)

    def _all_passes(self) -> list[Pass]:
        if self._passes_override is not None:
            return list(self._passes_override)
        out = list(src_chat.passes(self.cfg)) + list(src_fleet.passes(self.cfg)) \
            + list(src_repos.passes(self.cfg))

        def every(name, default):
            return float(config.get(self.cfg, f"intervals.{name}", default) or default)

        out.append(Pass("backup", every("backup_s", 86400), self._run_backup,
                        first_delay_s=3600.0, deadline_s=1800.0))
        out.append(Pass("literals-vault", every("literals_vault_s", 21600), self._run_vault_pass,
                        first_delay_s=every("literals_vault_s", 21600), deadline_s=900.0))
        return out

    # ================================================================= stop

    def stop(self, *, join_s: float = 20.0) -> None:
        self.stop_ev.set()
        for t in self._triggers.values():
            t.set()
        self._literal_ev.set()
        self._rescan_ev.set()
        self._close_socket()
        end = time.monotonic() + join_s
        for t in self._threads:
            t.join(max(0.0, end - time.monotonic()))
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
        if self.ctx is not None:
            self._save_state()
            for role in ROLES:
                st = self.ctx.memory if role == "memory" else self.ctx.index
                try:
                    with self.ctx.locks[role]:
                        st.checkpoint("TRUNCATE")
                except Exception:  # noqa: BLE001 - a busy checkpoint is not an error
                    pass
            if self._running:
                self.phase = "stopped"          # host-duties: a stopped service is DOWN at once
                self._write_status()
            self.ctx.close()
        self._release_lock()
        self._running = False
        log.info("service stopped")

    def close_oneshot(self) -> None:
        if self.ctx is not None:
            self._save_state()
            self.ctx.close()
        self._release_lock()

    def _release_lock(self) -> None:
        if self._lock_fd is not None:
            try:
                os.close(self._lock_fd)
            except OSError:
                pass
            self._lock_fd = None

    # ================================================================ state

    def _state_path(self) -> Path:
        return self.home / "state.json"

    def _load_state(self) -> dict:
        try:
            raw = json.loads(self._state_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        state = {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, dict)}
        self._state_json = {k: json.dumps(v, sort_keys=True) for k, v in state.items()}
        return state

    def _remember_state(self, name: str) -> None:
        """Called by the pass's own thread after its run: only that thread
        mutates its cursor dict, so serializing it here never races."""
        try:
            blob = json.dumps(self.ctx.state.get(name, {}), sort_keys=True)
        except (TypeError, ValueError):
            log.warning("pass %s: cursor is not JSON-serializable; not persisted", name)
            return
        with self._state_lock:
            if self._state_json.get(name) == blob:
                return
            self._state_json[name] = blob
        self._save_state()

    def _save_state(self) -> None:
        with self._state_lock:
            body = "{" + ",".join(f"{json.dumps(k)}:{v}" for k, v in sorted(self._state_json.items())) + "}"
            try:
                config.atomic_write(self._state_path(), body + "\n", mode=0o600)
            except OSError as e:
                log.warning("state.json not written (%s)", type(e).__name__)

    # ============================================================ literals

    def _pause_reason(self) -> str | None:
        with self._lit_lock:
            if self._local_problems:
                return "redaction literal source " + ", ".join(
                    f"{k} {v}" for k, v in sorted(self._local_problems.items()))
            if not self._local_ok:
                return "redaction literals not loaded"
        return None

    def _load_local_literals(self, *, accept: bool = False) -> None:
        """§5.3 fail-closed: a configured local source that fails, or whose
        count drops below the last good count (until `literals --accept`),
        pauses chat/note/digest ingestion. Counts - never values - persist."""
        got = self.local_loader(self.cfg)
        problems: dict[str, str] = {}
        for src, vals in sorted(got.items()):
            if isinstance(vals, BaseException):
                problems[src] = f"failed ({type(vals).__name__})"
                continue
            n = self.redactor.set_literals(src, vals)
            key = _LITERAL_COUNT_KEY + src
            last = self.ctx.memory.meta_get(key)
            try:
                last_n = int(last) if last is not None else None
            except ValueError:
                last_n = None
            if last_n is not None and n < last_n and not accept:
                problems[src] = f"count dropped ({last_n} -> {n})"
            elif last_n != n:
                with self.ctx.locks["memory"]:
                    self.ctx.memory.meta_set(key, str(n))
        with self._lit_lock:
            self._local_problems = problems
            # True once a load had no FAILED source; a count drop alone still
            # pauses through _local_problems.
            self._local_ok = self._local_ok or not any(v.startswith("failed") for v in problems.values())
        if problems:
            log.warning("redaction PAUSED chat ingestion: %s",
                        ", ".join(f"{k} {v}" for k, v in sorted(problems.items())))
        self._update_phase()

    def _load_vault_literals(self) -> None:
        got = self.vault_loader(self.cfg)       # its deadline comes from redact.vault.timeout_s
        if isinstance(got, BaseException):
            self._vault_state = f"unavailable ({type(got).__name__})"
            log.warning("vault literals unavailable (%s) - pattern redaction continues", type(got).__name__)
        else:
            self._vault_count = self.redactor.set_literals("vault", got)
            self._vault_state = "ok"
        self._update_phase()

    def _literal_loop(self) -> None:
        """Start: rescan with the local literals (loaded before any pass ran),
        then the vault (best effort, can take minutes), then rescan again if
        it moved the literal set. Later: refresh requests and rescans."""
        gen_seen = -1
        vault_due = True
        while not self.stop_ev.is_set():
            if self._literal_ev.is_set():
                self._literal_ev.clear()
                self._load_local_literals()
                vault_due = True
            gen = self.redactor.generation
            if gen != gen_seen or self._rescan_ev.is_set():
                self._rescan_ev.clear()
                gen_seen = gen
                self.rescan()
                continue                         # the generation may have moved meanwhile
            if vault_due:
                vault_due = False
                self._load_vault_literals()
                continue
            self._literal_ev.wait(5.0)

    def _run_vault_pass(self, ctx) -> dict:
        """Scheduled vault refresh: hand the work to the literal thread so a
        rescan follows on the same thread."""
        self._literal_ev.set()
        return {"upserted": 0, "skipped": 0, "deleted": 0, "errors": []}

    def rescan(self) -> dict:
        """§5.3: every chunk heading/text, doc title and meta in both DBs is
        checked against the current literals; hits are re-redacted in place,
        their vectors dropped and re-queued. Counts only."""
        red = self.redactor
        t0 = time.monotonic()
        changed = {"chunks": 0, "docs": 0}
        self._rescan_status["running"] = True
        try:
            for role in ROLES:
                store = self.ctx.memory if role == "memory" else self.ctx.index
                after = 0
                while not self.stop_ev.is_set():
                    rows = store.scan_chunks(after, RESCAN_BATCH)
                    if not rows:
                        break
                    for cid, heading, text in rows:
                        after = cid
                        if red.literal_hit(text) or (heading and red.literal_hit(heading)):
                            nh = red.redact(heading)[0] if heading else heading
                            nt = red.redact(text)[0]
                            if self.ctx.update_text(role, cid, nh, nt):
                                changed["chunks"] += 1
                after = 0
                while not self.stop_ev.is_set():
                    rows = store.scan_docs(after, RESCAN_BATCH)
                    if not rows:
                        break
                    for d in rows:
                        after = d["id"]
                        title, meta = d.get("title"), d.get("meta")
                        meta_s = json.dumps(meta, ensure_ascii=False) if meta else ""
                        t_hit = bool(title) and red.literal_hit(title)
                        m_hit = bool(meta_s) and red.literal_hit(meta_s)
                        if not (t_hit or m_hit):
                            continue
                        kw = {}
                        if t_hit:
                            kw["title"] = red.redact(title)[0]
                        if m_hit:
                            kw["meta"] = red.redact_obj(meta, entropy=True)[0]
                        with self.ctx.locks[role]:
                            if store.update_doc_fields(d["ref"], **kw):
                                changed["docs"] += 1
        finally:
            self._rescan_status.update(running=False, runs=self._rescan_status["runs"] + 1,
                                       last_s=round(time.monotonic() - t0, 1),
                                       changed=self._rescan_status["changed"] + changed["chunks"]
                                       + changed["docs"])
        if changed["chunks"] or changed["docs"]:
            log.warning("rescan re-redacted %d chunk(s) and %d doc(s)", changed["chunks"], changed["docs"])
        else:
            log.info("rescan: nothing to re-redact (%.1fs)", time.monotonic() - t0)
        return changed

    # ============================================================ embedder

    def _make_embedder(self, role: str):
        if self.embedder_factory is not None:
            return self.embedder_factory(role)
        return kembed.FastEmbedder.from_config(self.cfg, cache_dir=self.home / "models", role=role)

    def _embedder_loop(self) -> None:
        self.load_embedder()
        if self.emb_state == "ready":
            self._embed_worker()

    def load_embedder(self) -> None:
        """Serve first: until this finishes, searches run in keyword mode. A
        failure leaves vecs and meta untouched (invariant 10)."""
        self.emb_state, self.emb_reason = "loading", None
        try:
            bulk = self._make_embedder("bulk")
            query = self._make_embedder("query")
        except Exception as e:  # noqa: BLE001 - keyword mode is the fallback
            self.emb_state, self.emb_reason = "unavailable", type(e).__name__
            log.warning("embedder unavailable (%s): keyword-only search", type(e).__name__)
            self._update_phase()
            return
        if not self.allow_test_embedder and not (kembed.is_production(bulk) and kembed.is_production(query)):
            self.emb_state, self.emb_reason = "unavailable", "test-embedder-refused"
            log.error("refusing a non-production embedder outside tests")
            self._update_phase()
            return
        if not (kembed.is_usable(bulk) and kembed.is_usable(query)):
            self.emb_state, self.emb_reason = "unavailable", "keyword-only"
            self._update_phase()
            return
        try:
            probe = bulk.embed([kembed.PROBE_TEXT])[0]
        except Exception as e:  # noqa: BLE001
            self.emb_state, self.emb_reason = "unavailable", type(e).__name__
            self._update_phase()
            return
        ident = kembed.identity(bulk)
        min_cos = float(config.get(self.cfg, "embed.probe_min_cos", 0.999) or 0.999)
        for role in ROLES:
            store = self.ctx.memory if role == "memory" else self.ctx.index
            with self.ctx.locks[role]:
                same = (store.meta_get("embed_model") == ident["embed_model"]
                        and store.meta_get("embed_dim") == ident["embed_dim"]
                        and _probe_cos(store.meta_get("embed_probe"), probe) >= min_cos)
                if not same:
                    had = store.meta_get("embed_model") is not None
                    store.reset_vectors()
                    for k in _IDENT_KEYS:
                        store.meta_set(k, ident[k])
                    store.meta_set("embed_probe", _probe_blob(probe))
                    if had:
                        log.warning("%s.db: embedder identity changed - every chunk re-embeds", role)
                else:
                    for k in ("embed_ver", "ort_ver", "query_instruction"):
                        if store.meta_get(k) != ident[k]:
                            store.meta_set(k, ident[k])
                vi = kvindex.load(store, int(ident["embed_dim"]), db=role)
                self.ctx.vindexes[role] = vi
        self.bulk = _CountingEmbedder(bulk)
        self.query_emb = query
        self.emb_model = ident["embed_model"]
        self.emb_state = "ready"
        self._update_phase()
        log.info("embedder ready (%s, dim %s); vector index %d + %d rows", ident["embed_model"],
                 ident["embed_dim"], len(self.ctx.vindexes["memory"]), len(self.ctx.vindexes["index"]))

    def _pick_role(self) -> str | None:
        best = None
        for role in ROLES:
            store = self.ctx.memory if role == "memory" else self.ctx.index
            p = store.todo_min_prio()
            if p is not None and (best is None or p < best[0]):
                best = (p, role)
        return None if best is None else best[1]

    def embed_step(self) -> dict:
        """One worker step: the database whose queue holds the most urgent
        priority. -> embed_todo's counts, or {} when nothing waits."""
        role = self._pick_role()
        if role is None:
            return {}
        batch = int(config.get(self.cfg, "embed.batch", 32) or 32)
        res = self.ctx.embed_todo(role, self.bulk, limit=batch)
        res["role"] = role
        if res.get("embedded"):
            self.last_embed_ts = self.clock()
        return res

    def _embed_worker(self) -> None:
        gate = float(config.get(self.cfg, "embed.load_gate", 32) or 32)
        gate_sleep = float(config.get(self.cfg, "embed.load_gate_sleep_s", 30) or 30)
        while not self.stop_ev.is_set():
            if _loadavg1() > gate:
                self.stop_ev.wait(gate_sleep)
                continue
            try:
                res = self.embed_step()
            except Exception as e:  # noqa: BLE001
                log.warning("embed step failed (%s)", type(e).__name__)
                self.stop_ev.wait(10.0)
                continue
            if not res or not res.get("batch"):
                self.stop_ev.wait(2.0)

    def reembed(self) -> dict:
        """Drop every vector; the worker re-embeds everything (a fresh VIndex
        replaces the old one under the same lock)."""
        out = {}
        for role in ROLES:
            store = self.ctx.memory if role == "memory" else self.ctx.index
            with self.ctx.locks[role]:
                store.reset_vectors()
                vi = self.ctx.vindexes.get(role)
                if vi is not None:
                    self.ctx.vindexes[role] = kvindex.VIndex(vi.dim, role)
                out[role] = store.stats()["todo"]
        return out

    # ============================================================== passes

    def _pass_loop(self, p: Pass) -> None:
        trig = self._triggers[p.name]
        trig.wait(max(0.0, float(p.first_delay_s)))
        while not self.stop_ev.is_set():
            trig.clear()
            self.run_pass(p.name)
            if self.stop_ev.is_set():
                return
            trig.wait(max(0.5, float(p.every_s)))

    def run_pass(self, name: str, *, force: bool | None = None) -> dict:
        """Run one pass now on the calling thread (the pass's own thread in the
        daemon, the CLI's thread in oneshot mode). -> its counts."""
        p = self._passes[name]
        st = self._pass_status.setdefault(name, {"last_ok": None, "last_error": None, "last_pass_s": None,
                                                 "running_since": None, "errors": 0, "runs": 0,
                                                 "every_s": float(p.every_s)})
        with self._force_lock:
            if force is None:
                force = name in self._force
            self._force.discard(name)
        view = self.ctx.for_pass(name, p.deadline_s)
        if force:
            view.force_floor = 1.0
        st["running_since"] = self.clock()
        t0 = time.monotonic()
        try:
            out = p.run(view) or {}
            if not isinstance(out, dict):
                out = {}
        except Exception as e:  # noqa: BLE001 - a pass failure is counted, never raised
            out = {"errors": [f"{name}:{type(e).__name__}"]}
        dt = time.monotonic() - t0
        errs = [safe_err(x) for x in (out.get("errors") or [])]
        st.update(running_since=None, last_pass_s=round(dt, 2), runs=st["runs"] + 1)
        for k in ("upserted", "skipped", "deleted", "applied", "merged", "digested", "paused"):
            if isinstance(out.get(k), int):
                st[k] = out[k]
        if errs:
            st["errors"] = st["errors"] + len(errs)
            st["last_error"] = errs[0]
            st["last_error_ts"] = self.clock()
        elif not out.get("paused"):
            st["last_ok"] = self.clock()
        if isinstance(out.get("repos"), dict):
            self._repo_status = {safe_err(k): {kk: (safe_err(vv) if isinstance(vv, str) else vv)
                                               for kk, vv in v.items()} for k, v in out["repos"].items()
                                 if isinstance(v, dict)}
        if isinstance(out.get("mirrors"), dict):
            self._mirror_status = {safe_err(k): v for k, v in out["mirrors"].items() if isinstance(v, dict)}
        if name == "digests":
            self._digest_status = {k: out[k] for k in DIGEST_COUNTS if isinstance(out.get(k), int)}
        self._remember_state(name)
        changes = int(out.get("upserted") or 0) + int(out.get("deleted") or 0)
        if changes >= BIG_PASS_CHANGES and self._running:
            for role in ROLES:
                st_ = self.ctx.memory if role == "memory" else self.ctx.index
                try:
                    with self.ctx.locks[role]:
                        st_.checkpoint("TRUNCATE")
                except Exception:  # noqa: BLE001
                    pass
        if errs or changes or name not in ("spool",):
            # spool counts what it applied and digests what it digested; a
            # digest is one upserted doc (until 2026-12-16 the line said
            # upserted=0 for a digests pass that had written one).
            log.info("pass %s: %.1fs upserted=%s skipped=%s deleted=%s errors=%d%s", name, dt,
                     out.get("upserted", out.get("applied", out.get("digested", 0))), out.get("skipped", 0),
                     out.get("deleted", 0), len(errs), " (forced)" if force else "")
        return out

    def resolve_passes(self, source: str) -> list[str]:
        source = str(source or "").strip()
        if source == "all":
            return list(self._passes)
        if source in _GROUPS:
            return [n for n in _GROUPS[source] if n in self._passes]
        return [source] if source in self._passes else []

    def _run_backup(self, ctx) -> dict:
        """Daily: a full copy of memory.db (sqlite backup API, 0600), keep N."""
        d = config.ensure_private_dir(self.home / "backups")
        day = time.strftime("%Y-%m-%d", time.localtime(self.clock()))
        dest = d / f"memory-{day}.db"
        tmp = d / f".memory-{day}.db.tmp{os.getpid()}"
        try:
            self.ctx.memory.backup_to(tmp)
            os.replace(tmp, dest)
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass
        keep = int(config.get(self.cfg, "retention.backups_keep", 7) or 7)
        olds = sorted(p for p in d.glob("memory-*.db") if p.is_file())
        removed = 0
        for p in olds[:-keep] if len(olds) > keep else []:
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
        return {"upserted": 0, "skipped": 0, "deleted": removed, "errors": []}

    # ============================================================== status

    def _update_phase(self) -> None:
        if self.phase in ("oneshot", "stopped"):
            return
        if not self._running:
            return
        if self._pause_reason():
            self.phase = "paused"
        elif self.emb_state == "unavailable" or self._vault_state.startswith("unavailable"):
            self.phase = "degraded"
        elif not self._sock_stats.get("ok"):
            self.phase = "degraded"
        else:
            self.phase = "ready"

    def status(self) -> dict:
        """status.json (DESIGN.md §11.3): counts, states, classes - never text."""
        dbs = {}
        total = {"docs": 0, "chunks": 0, "embedded": 0, "todo": 0}
        by_source: dict[str, dict] = {}
        for role in ROLES:
            store = self.ctx.memory if role == "memory" else self.ctx.index
            try:
                s = store.stats()
            except Exception as e:  # noqa: BLE001
                dbs[role] = {"error": type(e).__name__}
                continue
            dbs[role] = {k: s[k] for k in ("docs", "chunks", "embedded", "todo", "tombstones")}
            for k in total:
                total[k] += int(s.get(k, 0))
            for src, v in (s.get("sources") or {}).items():
                by_source[safe_err(src)] = v
        # dict()/list() copy in C under the GIL: a pass thread updating its
        # entry meanwhile cannot break the iteration.
        sources = {name: dict(st) for name, st in list(self._pass_status.items())}
        pct = round(100.0 * total["embedded"] / total["chunks"], 1) if total["chunks"] else 100.0
        with self._lit_lock:
            red_state = "paused" if (not self._local_ok or self._local_problems) else "ok"
            problems = dict(self._local_problems)
        return {
            "v": 1, "ts": self.clock(), "phase": self.phase, "pid": os.getpid(), "started": self.started,
            "code_rev": self.code_rev, "knowledge_v": VERSION,
            "home_private": config.is_private(self.home),
            "sources": sources, "docs_by_source": by_source, "dbs": dbs,
            "docs": total["docs"], "chunks": total["chunks"], "embedded": total["embedded"],
            "todo": total["todo"], "embedded_pct": pct,
            "embedder": {"state": self.emb_state, "model": self.emb_model, "reason": self.emb_reason,
                         "truncated": self.bulk.truncated if self.bulk else 0,
                         "embedded_since_start": self.bulk.embedded if self.bulk else 0,
                         "last_embed_ts": self.last_embed_ts},
            "spool": dict(src_chat.spool_counts(self.home, now=self.clock()),
                          dir=str(config.spool_dir(self.home))),
            "redaction": {"state": red_state, "problems": problems,
                          "literals": self.redactor.literal_counts() if self.redactor else {},
                          "vault": self._vault_state, "rescan": dict(self._rescan_status)},
            "digests": dict(self._digest_status), "repos": dict(self._repo_status),
            "mirrors": dict(self._mirror_status),
            "socket": {"ok": bool(self._sock_stats.get("ok")), "requests": self._sock_stats["requests"],
                       "errors": self._sock_stats["errors"]},
            "writer": {"lock": "held" if self._lock_fd is not None else "free"},
        }

    def _write_status(self) -> None:
        try:
            self.status_file.parent.mkdir(parents=True, exist_ok=True)
            body = json.dumps(self.status(), sort_keys=True)
            config.atomic_write(self.status_file, body + "\n", mode=0o644)
        except Exception as e:  # noqa: BLE001 - status is best effort
            log.warning("status.json not written (%s)", type(e).__name__)

    def _status_loop(self) -> None:
        every = float(config.get(self.cfg, "intervals.status_s", 30) or 30)
        while not self.stop_ev.is_set():
            self._update_phase()
            self._write_status()
            self.stop_ev.wait(every)

    # ============================================================== socket

    def _start_socket(self) -> None:
        """Bind in a private temp dir, chmod 0600, rename into place: the
        socket is never reachable with a wider mode for any instant."""
        path = self.sock_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() or path.is_symlink():
                path.unlink()                        # we hold the writer lock: it is stale
            tmpd = Path(tempfile.mkdtemp(prefix=".ks-", dir=str(path.parent)))
            tmp = tmpd / "s"
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.bind(str(tmp))
            os.chmod(tmp, 0o600)
            os.rename(tmp, path)
            tmpd.rmdir()
            s.listen(64)
            s.settimeout(0.5)
            st = path.stat()
            self._sock_ino = (st.st_dev, st.st_ino)
        except OSError as e:
            log.error("socket not bound (%s) - the brain falls back to direct keyword reads",
                      type(e).__name__)
            self._sock_stats["ok"] = False
            return
        self._listener = s
        self._pool = ThreadPoolExecutor(max_workers=SOCKET_WORKERS, thread_name_prefix="knowledge-conn")
        self._sock_stats["ok"] = True
        self._spawn("knowledge-accept", self._accept_loop)

    def _close_socket(self) -> None:
        s, self._listener = self._listener, None
        if s is not None:
            try:
                s.close()
            except OSError:
                pass
        if self._sock_ino is not None:
            try:
                st = self.sock_path.stat()
                if (st.st_dev, st.st_ino) == self._sock_ino:
                    self.sock_path.unlink()
            except OSError:
                pass
            self._sock_ino = None
        self._sock_stats["ok"] = False

    def _accept_loop(self) -> None:
        while not self.stop_ev.is_set():
            s = self._listener
            if s is None:
                return
            try:
                conn, _ = s.accept()
            except socket.timeout:
                continue
            except OSError:
                if self.stop_ev.is_set():
                    return
                time.sleep(0.2)
                continue
            try:
                self._pool.submit(self._serve_conn, conn)
            except RuntimeError:
                conn.close()
                return

    @staticmethod
    def _peer_ok(conn: socket.socket) -> bool:
        try:
            raw = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            _pid, uid, _gid = struct.unpack("3i", raw)
        except OSError:
            return False
        return uid in (os.getuid(), 0)

    def _serve_conn(self, conn: socket.socket) -> None:
        with conn:
            with self._sock_lock:
                self._sock_stats["requests"] += 1
            if not self._peer_ok(conn):
                self._count_sock_error()
                return
            end = time.monotonic() + READ_DEADLINE_S
            buf = bytearray()
            try:
                while b"\n" not in buf and len(buf) <= REQ_MAX:
                    left = end - time.monotonic()
                    if left <= 0:
                        raise socket.timeout()
                    conn.settimeout(left)
                    got = conn.recv(65536)
                    if not got:
                        break
                    buf += got
            except (socket.timeout, OSError):
                self._count_sock_error()
                return
            line = bytes(buf).split(b"\n", 1)[0]
            if len(line) > REQ_MAX:
                resp = {"ok": False, "error": "request too large"}
            else:
                try:
                    req = json.loads(line.decode("utf-8"))
                    resp = self.handle(req) if isinstance(req, dict) else {"ok": False, "error": "bad request"}
                except (ValueError, UnicodeDecodeError):
                    resp = {"ok": False, "error": "bad request"}
            data = (json.dumps(resp, ensure_ascii=False, default=str) + "\n").encode("utf-8")
            if len(data) > RESP_MAX:
                data = b'{"ok":false,"error":"response too large"}\n'
            if not resp.get("ok"):
                self._count_sock_error()
            try:
                conn.settimeout(READ_DEADLINE_S)
                conn.sendall(data)
            except OSError:
                self._count_sock_error()

    def _count_sock_error(self) -> None:
        with self._sock_lock:
            self._sock_stats["errors"] += 1

    # ================================================================== ops

    def handle(self, req: dict) -> dict:
        """The socket op dispatcher (DESIGN.md §8). Errors name a class or a
        short reason - never content."""
        op = req.get("op") if isinstance(req, dict) else None
        fn = {"ping": self._op_ping, "search": self._op_search, "get": self._op_get,
              "status": self._op_status, "note": self._op_note, "forget": self._op_forget,
              "ingest": self._op_ingest, "reembed": self._op_reembed, "mirrors": self._op_mirrors,
              "literals": self._op_literals}.get(op)
        if fn is None:
            return {"ok": False, "error": "unknown op"}
        try:
            return fn(req)
        except src_chat.RecordError as e:
            return {"ok": False, "error": f"refused ({e.reason})" if hasattr(e, "reason") else "refused"}
        except Exception as e:  # noqa: BLE001
            log.warning("op %s failed (%s)", op, type(e).__name__)
            return {"ok": False, "error": type(e).__name__}

    def _op_ping(self, req) -> dict:
        return {"ok": True, "v": PROTO_V, "code_rev": self.code_rev, "phase": self.phase,
                "embedder": self.emb_state}

    def _op_status(self, req) -> dict:
        return {"ok": True, "status": self.status()}

    @staticmethod
    def _caller(req) -> tuple[str, str | None]:
        audience = "admin" if req.get("audience") == "admin" else "all"
        ck = req.get("caller_key")
        return audience, (str(ck)[:200] if isinstance(ck, (str, int)) and str(ck) else None)

    def _op_search(self, req) -> dict:
        audience, caller_key = self._caller(req)
        sources = req.get("sources")
        if sources is not None:
            sources = [str(s) for s in sources if isinstance(s, str)][:16] if isinstance(sources, list) else None
        exclude_since = req.get("exclude_since")
        if not (exclude_since is None or exclude_since == "last_new" or isinstance(exclude_since, (int, float))):
            exclude_since = None
        exclude_refs = [str(r) for r in (req.get("exclude_refs") or []) if isinstance(r, str)][:200]
        exclude_key = req.get("exclude_key")
        exclude_key = str(exclude_key)[:200] if isinstance(exclude_key, str) and exclude_key else None
        ready = self.emb_state == "ready" and self.query_emb is not None
        stores = {"memory": self.ctx.memory, "index": self.ctx.index}
        res = ksearch.search(stores, self.ctx.vindexes if ready else None, self.query_emb if ready else None,
                             str(req.get("q") or "")[:20000], k=req.get("k"), audience=audience,
                             caller_key=caller_key, sources=sources, exclude_key=exclude_key,
                             exclude_since=exclude_since, exclude_refs=exclude_refs,
                             purpose=str(req.get("purpose") or "tool"), cfg=self.cfg,
                             deadline_s=float(config.get(self.cfg, "search.deadline_s", 1.5) or 1.5))
        for h in res.get("hits") or []:
            self._scrub_out(h)
        res["ok"] = True
        return res

    def _scrub_out(self, d: dict) -> None:
        """Defense in depth (§5.3): a literal added after this text was stored
        is masked on the way out, before the rescan has reached it."""
        red = self.redactor
        if red is None or not isinstance(d, dict):
            return
        for f in ("text", "heading", "label", "title"):
            v = d.get(f)
            if isinstance(v, str) and v and red.literal_hit(v):
                d[f] = red.redact(v)[0]

    def get_doc(self, ref: str, *, audience: str, caller_key: str | None,
                max_chars: int = GET_DEFAULT_CHARS, around: str | None = None) -> dict | None:
        """knowledge_get (DESIGN.md §9.4) through search.split_ref/render_doc -
        the same code the brain's direct fallback runs. None for a missing OR
        invisible ref (indistinguishable on purpose)."""
        ref, ref_around = ksearch.split_ref(ref)
        if not ref:
            return None
        doc = self.ctx.store_for(ref=ref).doc(ref, audience=audience, caller_key=caller_key)
        if doc is None:
            return None
        return ksearch.render_doc(doc, around=around or ref_around, max_chars=max_chars)

    def _op_get(self, req) -> dict:
        audience, caller_key = self._caller(req)
        try:
            mc = int(req.get("max_chars") or GET_DEFAULT_CHARS)
        except (TypeError, ValueError):
            mc = GET_DEFAULT_CHARS
        d = self.get_doc(str(req.get("ref") or ""), audience=audience, caller_key=caller_key,
                         max_chars=mc, around=req.get("around") if isinstance(req.get("around"), str) else None)
        if d is None:
            return {"ok": False, "error": "not found"}
        self._scrub_out(d)
        return {"ok": True, "doc": d}

    def _op_note(self, req) -> dict:
        """The operator's `remember` (CLI). Chat notes arrive through the spool."""
        if req.get("by", "operator") != "operator" or req.get("key", "operator") != "operator":
            return {"ok": False, "error": "notes over the socket are the operator's only"}
        if self._pause_reason():
            return {"ok": False, "error": "paused (redaction literals)"}
        text = str(req.get("text") or "").strip()
        limit = int(config.get(self.cfg, "remember.max_chars", NOTE_MAX_DEFAULT) or NOTE_MAX_DEFAULT)
        if not text:
            return {"ok": False, "error": "empty note"}
        if len(text) > limit:
            return {"ok": False, "error": f"note longer than {limit} chars"}
        tags = [str(t) for t in (req.get("tags") or []) if isinstance(t, str)][:10]
        nid = uuid.uuid4().hex[:12]
        res = src_chat.upsert_note(self.ctx, nid=nid, key="operator", text=text, by="operator",
                                   ts=self.clock(), tags=tags)
        return {"ok": res != "skipped", "ref": f"note:{nid}", "result": res}

    def _op_forget(self, req) -> dict:
        if req.get("ref"):
            res = src_chat.forget_ref(self.ctx, str(req["ref"]), key=None, why="operator")
            return {"ok": True, "removed": res}
        if req.get("key"):
            res = src_chat.purge_key(self.ctx, str(req["key"]), "operator")
            return {"ok": True, "removed": res}
        return {"ok": False, "error": "forget needs ref or key"}

    def _op_ingest(self, req) -> dict:
        names = self.resolve_passes(str(req.get("source") or ""))
        if not names:
            return {"ok": False, "error": "unknown source"}
        force = bool(req.get("force"))
        if not self._running:                   # the CLI's oneshot: run them here and now
            outs = {}
            for n in names:
                out = self.run_pass(n, force=force)
                outs[n] = {k: v for k, v in out.items()
                           if k in ("upserted", "skipped", "deleted", "applied", "merged", "paused")}
                outs[n]["errors"] = [safe_err(e) for e in out.get("errors") or []]
            return {"ok": True, "ran": outs}
        for n in names:
            if force:
                with self._force_lock:
                    self._force.add(n)
            self._triggers[n].set()
        return {"ok": True, "queued": names, "force": force}

    def _op_reembed(self, req) -> dict:
        return {"ok": True, "queued": self.reembed()}

    def _op_mirrors(self, req) -> dict:
        if req.get("action", "fetch") != "fetch":
            return {"ok": False, "error": "mirrors action must be fetch"}
        return self._op_ingest({"source": "mirrors"})

    def _op_literals(self, req) -> dict:
        action = req.get("action", "refresh")
        if action == "accept":
            self._load_local_literals(accept=True)
            self._rescan_ev.set()
        elif action == "refresh":
            if self._running:
                self._literal_ev.set()
            else:
                self._load_local_literals()
                self.rescan()
        else:
            return {"ok": False, "error": "literals action must be refresh or accept"}
        with self._lit_lock:
            problems = dict(self._local_problems)
        return {"ok": True, "literals": self.redactor.literal_counts(), "problems": problems,
                "paused": bool(self._pause_reason())}


# ===================================================================== main

def _setup_logging() -> None:
    root = logging.getLogger()
    if not root.handlers:
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(h)
    root.setLevel(logging.INFO)


def main(argv=None) -> int:
    """`serve` - the systemd unit's entry point (DESIGN.md §11.1). Exit 2 =
    usage; 3 = config/schema error or the writer lock still held after 30 s
    (RestartPreventExitStatus=2 3: neither restart-loops)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv != ["serve"]:
        print("usage: python -m knowledge.service serve", file=sys.stderr)
        return EXIT_USAGE
    _setup_logging()
    try:
        cfg = config.load_config()
    except ConfigError as e:
        log.error("config error: %s", e)
        return EXIT_CONFIG
    svc = Service(cfg, lock_wait_s=LOCK_WAIT_S)

    def on_signal(signum, frame):  # noqa: ARG001
        svc.stop_ev.set()

    # Installed before start() (a stop during the initial load is graceful),
    # restored on the way out (main() also runs inside tests).
    old = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    for s in old:
        signal.signal(s, on_signal)
    try:
        try:
            svc.start()
        except StartError as e:
            log.error("not started: %s", e)
            return e.code
        try:
            while not svc.stop_ev.wait(1.0):
                pass
        finally:
            svc.stop()
        return 0
    finally:
        for s, h in old.items():
            signal.signal(s, h)


if __name__ == "__main__":
    sys.exit(main())
