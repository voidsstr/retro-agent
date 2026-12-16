"""Chat ingestion (DESIGN.md §6.1): everything said in the retro chat and the
web admin chat, into memory.db, so one chat can recall what another learned.

* `spool` (every 2 s): the records the brain writes after every answer,
  note, forget and session end (§6.1.1) - the live path.
* Backfill of what already exists on this host, each on its own cursor:
  `history` (the chat daemon's per-box prompt/response files), `interrupted`
  (prompts that were running when the brain restarted), `local-stores` (the
  local-model and hand-over conversation stores) and `transcripts` (the
  brain's Claude transcripts, transcripts.py).
* `digests` (digest.py): machine summaries of chats that went quiet.

One turn can reach this module from up to four places (the spool, the daemon
history, a Claude transcript, a local store); §6.1.4 decides when they are the
same turn and how they merge, so a turn is stored once.

Every pass follows §6.0: idempotent, redacted before any write, tombstones
checked, and it returns and logs counts only - never a prompt, an answer or a
title.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from .. import config
from ..chunk import (chunk_plain, chunk_turn, json_dumps, short_key, strip_blocks,
                     strip_injected, turn_hash)
from ..config import Pass
from ..redact import SECRET_TOOL_DROPPED, scrub_tools

SPOOL_NAME_RE = re.compile(r"^\d+-[0-9a-z]{6}\.json$")
_OCTET = r"(?:25[0-5]|2[0-4]\d|1?\d?\d)"
IP_RE = re.compile(rf"^{_OCTET}(?:\.{_OCTET}){{3}}$")
KEY_RE = re.compile(rf"^(?:{_OCTET}(?:\.{_OCTET}){{3}}|web-[A-Za-z0-9_-]{{1,40}}|unknown)$")
UNATTRIBUTED = ("unknown", "web-unknown")
NOTE_ID_RE = re.compile(r"^[0-9a-f]{12}$")
ADMIN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
SKIP_CMD_RE = re.compile(r"^\s*/(?:stop|new|remember|recall|forget)\b", re.I)
BTW_RE = re.compile(r"^\s*/btw\b", re.I)
KNOWLEDGE_TOOL_RE = re.compile(r"(?:^|__)knowledge_(search|get|remember)$")
REF_RE = re.compile(r"\b(?:chat|note|digest|fleetbook|inventory|library|compat|host|opnote|hostfile|"
                    r"task|repo):[^\s\]\)\"',;]+")
KINDS = ("turn", "note", "forget", "forget_key", "session_end")
OUTCOMES = frozenset({"ok", "timeout", "cancelled", "error", "interrupted"})
SESSION_WHYS = frozenset({"new", "idle", "evicted", "fresh"})
FORGET_KEY_WHYS = frozenset({"user", "site"})
ORIGINS = ("spool", "transcript", "history", "local", "interrupted")

SPOOL_MAX_BYTES = 4 << 20
PROMPT_MAX = 32000            # characters kept of one prompt
ANSWER_MAX = 120000           # ... of one answer (several merged copies included)
TOOLS_MAX = 12                # DESIGN.md §6.1.2
TOOL_INPUT_MAX = 2000
TOOL_RESULT_MAX = 4000
LABEL_MAX = 60
PRIO_BODY, PRIO_TOOL, PRIO_NOTE = 1, 5, 0
HISTORY_PROMPT_MAX_BYTES = 256 << 10
HISTORY_RESPONSE_MAX_BYTES = 1 << 20
LOCAL_STORE_MAX_BYTES = 16 << 20
SETTLE_S = 90                 # a response file this fresh may still be growing
NO_ANSWER_WAIT_S = 1800       # a prompt with no response file yet: wait this long


class RecordError(Exception):
    """A spool record that goes to bad/: reason in json|schema|untrusted|rate|size."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# ------------------------------------------------------------------ helpers

def _num(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def _wsfree(s: str | None) -> str:
    return "".join((s or "").split())


def _one_line(s, limit: int) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= limit else s[:limit - 3] + "..."


def _cfg_int(cfg, dotted: str, default: int) -> int:
    try:
        return int(config.get(cfg, dotted, default))
    except (TypeError, ValueError):
        return default


def chat_cfg(cfg) -> dict:
    return config.get(cfg, "sources.chat", {}) or {}


def window_s(cfg) -> float:
    return float(chat_cfg(cfg).get("attribution_window_s", 600) or 600)


def max_chars(cfg) -> int:
    return _cfg_int(cfg, "chunk.max_chars", 1000)


def is_web_key(key: str | None) -> bool:
    return bool(key) and key.startswith("web-")


def corpus_for(key: str) -> str:
    if key == "web-unknown":
        return "web-unknown"
    return "web" if is_web_key(key) else "retro-pc"


def visibility_for(cfg, key: str) -> str:
    """DESIGN.md §6.1.2: retro chats are visible to every chat; web chats and
    the unattributed web transcripts follow visibility.web_chats."""
    if not is_web_key(key):
        return "all"
    v = config.get(cfg, "visibility.web_chats", "admin")
    return v if v in ("all", "admin") else "admin"


def _when(ts: float | None) -> str:
    if ts is None:
        return "(date unknown)"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def turn_title(key: str, ts: float | None, answered_by: str | None) -> str:
    """Generated, never user text (§6.1.2): 'Retro PC chat .110 2026-12-05
    14:02 - answered by Claude', 'Admin web chat 17 ...', 'Retro PC
    unattributed chat (date unknown) - ...'."""
    sk = short_key(key)
    phrase = sk if (sk.startswith("web chat") or sk.startswith("unattributed")) else "chat " + sk
    who = "Admin" if is_web_key(key) else "Retro PC"
    ab = _one_line(answered_by, LABEL_MAX) or "an unknown model"
    return f"{who} {phrase} {_when(ts)} - answered by {ab}"


def note_title(key: str, by: str, ts: float | None) -> str:
    who = "a user" if by == "user" else "the model"
    sk = short_key(key)
    where = sk if (sk.startswith("web chat") or sk.startswith("unattributed")) else "chat " + sk
    return f"Note by {who} in {where}, {_when(ts)}"


def clean_prompt(raw: str | None) -> tuple[str, bool] | None:
    """§6.1.3: (prompt, btw), or None for a chat command that is not a turn
    (/stop /new /remember /recall /forget) or an empty prompt. The injected
    recap and SHARED MEMORY blocks are removed first, so a command behind a
    recap is still seen."""
    t = strip_blocks(raw or "")
    if SKIP_CMD_RE.match(t):
        return None
    btw = bool(BTW_RE.match(t))
    t = strip_injected(t)
    return (t, btw) if t else None


def qn(prompt: str) -> int:
    """Non-whitespace characters of the 'Q: <prompt>' part of a turn's body -
    how a merge finds where the stored answer begins (chunking only ever
    changes whitespace)."""
    return 2 + len(_wsfree(prompt))


def split_body(text: str, q_chars: int | None) -> tuple[str, str]:
    """(prompt, answer) back out of the joined body chunks of a turn."""
    if q_chars:
        n, cut = 0, len(text)
        for i, ch in enumerate(text):
            if not ch.isspace():
                n += 1
                if n >= q_chars:
                    cut = i + 1
                    break
        q, rest = text[:cut], text[cut:].lstrip()
    else:
        i = text.find("\nA:")
        q, rest = (text, "") if i < 0 else (text[:i], text[i + 1:])
    q = q.strip()
    if q.startswith("Q:"):
        q = q[2:]
    if rest.startswith("A:"):
        rest = rest[2:]
    return q.strip(), rest.strip()


def merge_answers(stored: str, incoming: str) -> str:
    """§6.1.4: keep the longer; when both say something and neither contains
    the other (whitespace ignored - the daemon's copy joins text blocks with
    nothing, a transcript with blank lines), keep both."""
    if not (stored or "").strip():
        return incoming or ""
    if not (incoming or "").strip():
        return stored
    a, b = _wsfree(stored), _wsfree(incoming)
    if a == b:
        return incoming if len(incoming) > len(stored) else stored
    if b in a:
        return stored
    if a in b:
        return incoming
    first, second = (stored, incoming) if len(stored) >= len(incoming) else (incoming, stored)
    return (first + "\n\nA (other copy): " + second)[:ANSWER_MAX]


def _tool_key(text: str) -> str:
    return text.split(" -> ", 1)[0]


def _clip_json(v, limit: int):
    """A tool input or result, kept small: a string clipped, anything else
    dumped and clipped when it is too big to keep as a structure."""
    if v is None or isinstance(v, (bool, int, float)):
        return v
    if isinstance(v, str):
        return v if len(v) <= limit else v[:limit - 3] + "..."
    s = json_dumps(v)
    return v if len(s) <= limit else s[:limit - 3] + "..."


def tool_entries(tools, cfg) -> list[dict]:
    """§6.1.3/§5.4: secret-bearing calls lose input and result; the knowledge
    tools keep only their query/ref and the refs they returned (never the
    retrieved text - invariant 15); everything else is clipped. At most 12."""
    out: list[dict] = []
    for t in scrub_tools([x for x in (tools or []) if isinstance(x, dict)], cfg=cfg):
        name = _one_line(t.get("name"), 120)
        if not name:
            continue
        inp, res = t.get("input"), t.get("result")
        m = KNOWLEDGE_TOOL_RE.search(name)
        if m and inp != SECRET_TOOL_DROPPED:
            res_s = res if isinstance(res, str) else ("" if res is None else json_dumps(res))
            refs = []
            for r in REF_RE.findall(res_s):
                if r not in refs:
                    refs.append(r)
            if m.group(1) == "remember":
                inp = {}
            else:
                d = inp if isinstance(inp, dict) else {"q": inp}
                arg = d.get("query") or d.get("q") or d.get("ref") or ""
                inp = {("ref" if m.group(1) == "get" else "q"): _one_line(arg, 300)}
            res = "refs [" + ", ".join(refs[:12]) + "]"
        out.append({"name": name, "input": _clip_json(inp, TOOL_INPUT_MAX),
                    "result": _clip_json(res, TOOL_RESULT_MAX)})
        if len(out) >= TOOLS_MAX:
            break
    return out


def _version(title: str, chunks: list[dict]) -> str:
    h = hashlib.sha1(title.encode("utf-8"))
    for c in chunks:
        h.update(b"\0" + c.get("part", "body").encode() + b"\0"
                 + (c.get("heading") or "").encode("utf-8") + b"\n" + c["text"].encode("utf-8"))
    return h.hexdigest()[:20]


# -------------------------------------------------------------------- turns

@dataclass
class Turn:
    """One prompt and its answer, from any chat source. Text is raw here;
    ingest_turn normalizes and redacts it."""
    key: str
    prompt: str
    answer: str = ""
    origin: str = "spool"            # spool|transcript|history|local|interrupted
    seq: int | None = None
    ts: float | None = None
    ts_end: float | None = None
    backend: str | None = None
    answered_by: str | None = None
    outcome: str | None = None
    btw: bool = False
    tools: list = field(default_factory=list)
    claude_session: str | None = None
    admin_id: str | None = None
    error: str | None = None
    uuid: str | None = None          # transcript: the prompt record's uuid, 12 hex
    local: str | None = None         # local store: the match id
    before: float | None = None      # local store: the file's mtime


@dataclass
class TurnResult:
    status: str                      # created|merged|unchanged|skipped
    ref: str | None = None
    why: str | None = None           # for skipped: command|tombstone|empty


def _turn_tombstoned(ctx, key: str, th: str, ts: float | None) -> bool:
    """§6.1.4/§6.1.7 (a forgotten REF is checked once the turn's ref is
    known). A purged key or a forgotten prompt hash blocks what was said up
    to that moment - a box that keeps chatting after a purge, or asks the
    same thing again next week, is new content (a record with no time is
    assumed old)."""
    st = ctx.memory
    for scope, value in (("key", key), ("key_turn", f"{key}|{th}")):
        info = st.tombstone_info(scope, value)
        if info is not None and (ts is None or ts <= float(info["ts"]) + 1.0):
            return True
    return False


def _stored_turn(doc: dict) -> tuple[str, str, list[dict]]:
    chunks = doc.get("chunks") or []
    body = "\n".join(c["text"] for c in chunks if c.get("part") == "body")
    q, a = split_body(body, (doc.get("meta") or {}).get("qn"))
    tools = [dict(heading=c.get("heading"), text=c["text"], part="tool", prio=PRIO_TOOL,
                  line_start=None, line_end=None) for c in chunks if c.get("part") == "tool"]
    return q, a, tools


def _find_target(ctx, t: Turn, key: str, th: str) -> tuple[str, dict | None]:
    """§6.1.4: the ref this turn is stored under, and the stored doc to merge
    into (None = create)."""
    st = ctx.memory
    win = window_s(ctx.cfg)

    def full(ref):
        return st.doc(ref, unfiltered=True)

    def by_meta(fieldname, value, same_key=True):
        for d in st.docs_by_meta(fieldname, value, source="chat", limit=5):
            if not same_key or d.get("key") == key:
                return d["ref"], full(d["ref"])
        return None

    if t.seq is not None:
        ref = f"chat:{key}:{t.seq}"
        doc = full(ref)
        if doc is not None:
            return ref, doc
        hit = by_meta("seq", t.seq)
        if hit:
            return hit
        if t.ts is not None:
            d = st.find_turn(key, th, t.ts, window_s=win, unmatched_field="seq")
            if d is not None:
                return d["ref"], d
        return ref, None
    if t.uuid is not None:
        hit = by_meta("uuid", t.uuid, same_key=False)
        if hit:
            return hit
        if t.ts is not None:
            d = st.find_turn(None if key in UNATTRIBUTED else key, th, t.ts, window_s=win,
                             unmatched_field="uuid")
            if d is not None:
                return d["ref"], d
        return f"chat:{key}:u{t.uuid}", None
    if t.local is not None:
        hit = by_meta("local", t.local)
        if hit:
            return hit
        d = st.find_turn(key, th, before=t.before, unmatched_field="local") if t.before else None
        if d is not None:
            return d["ref"], d
        return f"chat:{key}:l{t.local}", None
    # A record with neither (a spool turn the brain could not number): its own ref.
    h = hashlib.sha1(f"{key}|{th}|{t.ts}".encode()).hexdigest()[:12]
    return f"chat:{key}:b{h}", None


def ingest_turn(ctx, t: Turn) -> TurnResult:
    """Normalize, redact, find the turn's identity (§6.1.4) and create or
    merge it - the one entry point every chat source uses."""
    cl = clean_prompt(t.prompt)
    if cl is None:
        return TurnResult("skipped", why="command")
    prompt, btw = cl
    btw = btw or bool(t.btw)
    red = ctx.redactor
    prompt = red.redact(prompt[:PROMPT_MAX])[0]
    answer = red.redact(strip_injected(t.answer or "")[:ANSWER_MAX])[0]
    tools = red.redact_obj(tool_entries(t.tools, ctx.cfg), entropy=True)[0]
    th = turn_hash(prompt)
    key = t.key
    mc = max_chars(ctx.cfg)
    with ctx.lock("memory"):
        if _turn_tombstoned(ctx, key, th, t.ts):
            return TurnResult("skipped", why="tombstone")
        ref, stored = _find_target(ctx, t, key, th)
        if ctx.memory.is_tombstoned(ref=ref):
            return TurnResult("skipped", ref=ref, why="tombstone")
        smeta = (stored or {}).get("meta") or {}
        if stored is not None:
            sp, sa, stools = _stored_turn(stored)
            prompt = sp or prompt
            answer = merge_answers(sa, answer)
            tss = [x for x in (stored.get("ts"), t.ts) if x is not None]
            ts = min(tss) if tss else None
            doc_key = stored.get("key") or key
        else:
            stools, ts, doc_key = [], t.ts, key
        answered_by = smeta.get("answered_by") or (_one_line(t.answered_by, LABEL_MAX) or None)
        title = red.redact(turn_title(doc_key, ts, answered_by))[0]
        fresh = chunk_turn(prompt, answer, tools, title=title, max_chars=mc)
        body = [dict(c, prio=PRIO_BODY) for c in fresh if c["part"] == "body"]
        seen = {_tool_key(c["text"]) for c in stools}
        tool_chunks = list(stools)
        for c in fresh:
            if c["part"] == "tool" and _tool_key(c["text"]) not in seen and len(tool_chunks) < TOOLS_MAX:
                seen.add(_tool_key(c["text"]))
                tool_chunks.append(dict(c, prio=PRIO_TOOL))
        chunks = body + tool_chunks[:TOOLS_MAX]
        outcome = smeta.get("outcome") or t.outcome
        inject = 0 if (not answer.strip() or outcome in ("error", "interrupted")) else 1
        meta = {"seq": t.seq, "ts_end": t.ts_end, "backend": _one_line(t.backend, 80) or None,
                "answered_by": answered_by, "outcome": t.outcome, "btw": btw,
                "claude_session": t.claude_session, "admin_id": t.admin_id,
                "error": _one_line(t.error, 120) or None,
                "tools": [x["name"] for x in tools] or None, "sources": [t.origin],
                "qn": qn(prompt), "uuid": t.uuid, "local": t.local}
        meta = red.redact_obj({k: v for k, v in meta.items() if v is not None}, entropy=True)[0]
        doc = {"ref": ref, "source": "chat", "corpus": corpus_for(key), "title": title, "key": key,
               "ts": ts, "version": _version(title, chunks), "visibility": visibility_for(ctx.cfg, key),
               "trusted": 0, "inject": inject, "wclass": "chat", "turn_hash": turn_hash(prompt),
               "meta": meta}
        res = ctx.merge_turn(ref, doc, chunks)
    if stored is None:
        return TurnResult("created", ref=ref)
    return TurnResult("merged" if res["changed"] else "unchanged", ref=ref)


def _count(out: dict, r: TurnResult) -> None:
    k = {"created": "upserted", "merged": "merged", "unchanged": "unchanged"}.get(r.status, "skipped")
    out[k] = out.get(k, 0) + 1


# -------------------------------------------------------------------- notes

def upsert_note(ctx, *, nid: str, key: str, text: str, by: str, ts: float, tags=(),
                backend: str | None = None) -> str:
    """A remembered note (spool or CLI). -> created|unchanged|skipped."""
    ref = f"note:{nid}"
    red = ctx.redactor
    text = red.redact(text)[0]
    tags = [red.redact(_one_line(x, 40))[0] for x in tags][:10]
    with ctx.lock("memory"):
        if ctx.memory.is_tombstoned(ref=ref):
            return "skipped"
        info = ctx.memory.tombstone_info("key", key)
        if info is not None and ts <= float(info["ts"]) + 1.0:
            return "skipped"
        title = red.redact(note_title(key, by, ts))[0]
        body = text + ("\n[tags: " + ", ".join(tags) + "]" if tags else "")
        chunks = [dict(c, prio=PRIO_NOTE) for c in chunk_plain(body, heading_prefix=title,
                                                                 max_chars=max_chars(ctx.cfg))]
        meta = red.redact_obj({k: v for k, v in {"by": by, "tags": tags or None,
                                                 "backend": _one_line(backend, 80) or None}.items()
                               if v is not None}, entropy=True)[0]
        doc = {"ref": ref, "source": "note", "corpus": corpus_for(key) if key != "operator" else "operator",
               "title": title, "key": key, "ts": ts, "version": _version(title, chunks),
               "visibility": visibility_for(ctx.cfg, key), "trusted": 1 if by == "operator" else 0,
               "inject": 1, "wclass": f"note-{by}", "turn_hash": None, "meta": meta}
        res = ctx.upsert(doc, chunks)
    return "created" if res["changed"] else "unchanged"


# ------------------------------------------------------------ forget, purge

def forget_ref(ctx, ref: str, *, key: str | None, why: str) -> dict:
    """§6.1.7. key = the asking chat's key (spool), None for the operator's
    CLI. A key may forget only its own turns and notes: anything else raises
    RecordError('untrusted'). 'last' = the key's newest turn."""
    st = ctx.memory
    with ctx.lock("memory"):
        if ref == "last":
            if key is None:
                raise RecordError("schema")
            doc = st.newest_turn(key)
            if doc is None:
                return {"found": 0, "ref": None}
            ref = doc["ref"]
        elif ref.startswith("note:"):
            if not NOTE_ID_RE.match(ref[5:]):
                raise RecordError("schema")
            doc = st.doc(ref, unfiltered=True)
        elif ref.startswith("chat:"):
            parts = ref.split(":", 2)
            if len(parts) != 3 or not KEY_RE.match(parts[1]):
                raise RecordError("schema")
            if key is not None and parts[1] != key:
                raise RecordError("untrusted")
            doc = st.doc(ref, unfiltered=True)
            if doc is None and parts[2].isdigit():
                for d in st.docs_by_meta("seq", int(parts[2]), source="chat", limit=5):
                    if d.get("key") == parts[1]:
                        doc = st.doc(d["ref"], unfiltered=True)
                        break
        else:
            raise RecordError("schema")
        if doc is not None and key is not None and doc.get("key") != key:
            raise RecordError("untrusted")
        if doc is None:
            # A turn ref names its key, so it can be blocked before it arrives
            # (a backfill would otherwise bring it back); a missing note cannot
            # be checked against the asker's key, so it is only reported.
            if ref.startswith("chat:"):
                ctx.tombstone("ref", ref, why)
            return {"found": 0, "ref": ref}
        res = ctx.delete(doc["ref"])
        ctx.tombstone("ref", doc["ref"], why)
        if ref != doc["ref"]:
            ctx.tombstone("ref", ref, why)
        if doc.get("source") == "chat" and doc.get("turn_hash"):
            ctx.tombstone("key_turn", f"{doc.get('key')}|{doc['turn_hash']}", why)
    return {"found": 1, "ref": doc["ref"], "chunks": len(res.get("removed", []))}


def _key_of_spool_file(p: Path) -> str | None:
    try:
        with open(p, "rb") as fh:
            d = json.loads(fh.read(SPOOL_MAX_BYTES).decode("utf-8"))
        k = d.get("key") if isinstance(d, dict) else None
        return k if isinstance(k, str) else None
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def purge_key(ctx, key: str, why: str) -> dict:
    """§6.1.7 key purge: every doc of the key (turns, notes, digests), a key
    tombstone (what was said up to now never returns), the key's spool
    done/bad files, the archived transcripts of its Claude sessions and the
    brain's local conversation stores for it; then FTS optimize + checkpoint
    so the freed pages are zeroed (secure_delete) and compacted."""
    out = {"docs": 0, "chunks": 0, "spool": 0, "archive": 0, "local": 0}
    sids = [s for s in ctx.memory.meta_values("claude_session", key) if isinstance(s, str)]
    with ctx.lock("memory"):
        res = ctx.delete_key(key)
        out["docs"], out["chunks"] = res.get("docs", 0), len(res.get("removed", []))
        ctx.tombstone("key", key, why)
    sd = config.spool_dir(ctx.home)
    for sub in ("done", "bad"):
        d = sd / sub
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            p = d / n
            if _key_of_spool_file(p) == key:
                try:
                    p.unlink()
                    out["spool"] += 1
                except OSError:
                    pass
    arch = ctx.home / "transcripts-archive"
    for sid in sids:
        if not re.match(r"^[0-9a-f-]{8,64}$", sid):
            continue
        for p in arch.glob(f"*/{sid}.jsonl"):
            try:
                p.unlink()
                out["archive"] += 1
            except OSError:
                pass
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", key)[:120]
    for d in chat_cfg(ctx.cfg).get("local_store_dirs") or []:
        p = Path(d) / f"{safe}.json"
        try:
            p.unlink()
            out["local"] += 1
        except FileNotFoundError:
            pass
        except OSError:
            pass
    with ctx.lock("memory"):
        ctx.memory.optimize_fts()
        ctx.memory.checkpoint("TRUNCATE")
    ctx.log.info("chat: purged key %s (%d docs, %d spool, %d archive, %d local files)",
                 short_key(key), out["docs"], out["spool"], out["archive"], out["local"])
    return out


# -------------------------------------------------------------------- spool

def _spool_key(v) -> str:
    if not isinstance(v, str) or not KEY_RE.match(v) or v in UNATTRIBUTED:
        raise RecordError("schema")
    return v


def _admin_id(v) -> str | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        raise RecordError("schema")
    s = str(v)
    if not ADMIN_ID_RE.match(s):
        raise RecordError("schema")
    return s


def _opt_str(rec, name, limit) -> str | None:
    v = rec.get(name)
    if v is None:
        return None
    if not isinstance(v, str):
        raise RecordError("schema")
    return v[:limit]


def _source_matches(rec, key):
    src = rec.get("source")
    if src not in ("retro", "web") or (src == "web") != is_web_key(key):
        raise RecordError("schema")
    return src


def apply_record(ctx, rec) -> dict:
    """Validate and apply one spool record (§6.1.1). -> an ids-only stub
    {"kind","ref","key","ts"}. Raises RecordError for bad/."""
    if not isinstance(rec, dict) or rec.get("v") != 1 or rec.get("kind") not in KINDS:
        raise RecordError("schema")
    if rec.get("by") == "operator" or rec.get("source") == "cli":
        raise RecordError("untrusted")
    kind = rec["kind"]
    key = _spool_key(rec.get("key"))
    ts = _num(rec.get("ts"))
    if ts is None:
        raise RecordError("schema")
    stub = {"kind": kind, "ref": None, "key": key, "ts": ts}
    if kind == "turn":
        _source_matches(rec, key)
        seq = rec.get("seq")
        if seq is not None and (isinstance(seq, bool) or not isinstance(seq, int) or seq < 0):
            raise RecordError("schema")
        prompt, answer = rec.get("prompt"), rec.get("answer", "")
        if not isinstance(prompt, str) or not isinstance(answer, (str, type(None))):
            raise RecordError("schema")
        outcome = rec.get("outcome", "ok")
        if outcome not in OUTCOMES:
            raise RecordError("schema")
        tools = rec.get("tools") or []
        if not isinstance(tools, list) or not all(isinstance(x, dict) for x in tools):
            raise RecordError("schema")
        btw = rec.get("btw", False)
        if not isinstance(btw, bool):
            raise RecordError("schema")
        t = Turn(key=key, prompt=prompt, answer=answer or "", origin="spool", seq=seq, ts=ts,
                 ts_end=_num(rec.get("ts_end")), backend=_opt_str(rec, "backend", 80),
                 answered_by=_opt_str(rec, "answered_by", 120), outcome=outcome, btw=btw,
                 tools=tools[:50], claude_session=_opt_str(rec, "claude_session", 64),
                 admin_id=_admin_id(rec.get("admin_id")), error=_opt_str(rec, "error", 200))
        r = ingest_turn(ctx, t)
        stub.update(ref=r.ref, status=r.status)
        return stub
    if kind == "note":
        _source_matches(rec, key)
        nid, text, by = rec.get("id"), rec.get("text"), rec.get("by")
        if not isinstance(nid, str) or not NOTE_ID_RE.match(nid) or by not in ("user", "model"):
            raise RecordError("schema")
        limit = _cfg_int(ctx.cfg, "remember.max_chars", 2000)
        if not isinstance(text, str) or not text.strip() or len(text) > limit:
            raise RecordError("schema")
        tags = rec.get("tags") or []
        if not isinstance(tags, list) or len(tags) > 10 or not all(isinstance(x, str) for x in tags):
            raise RecordError("schema")
        ref = f"note:{nid}"
        with ctx.lock("memory"):
            exists = ctx.memory.doc(ref, unfiltered=True) is not None
            if not exists:
                cap = _cfg_int(ctx.cfg, "remember.per_key_per_hour", 10)
                if ctx.memory.notes_since(key, ts - 3600) >= cap:
                    raise RecordError("rate")
            status = upsert_note(ctx, nid=nid, key=key, text=text.strip(), by=by, ts=ts, tags=tags,
                                 backend=_opt_str(rec, "backend", 80))
        stub.update(ref=ref, status=status)
        return stub
    if kind == "forget":
        ref = rec.get("ref")
        if not isinstance(ref, str) or not ref:
            raise RecordError("schema")
        res = forget_ref(ctx, ref, key=key, why="user")
        stub.update(ref=res.get("ref"), status="forgotten" if res.get("found") else "not-found")
        return stub
    if kind == "forget_key":
        why = rec.get("why")
        if why not in FORGET_KEY_WHYS:
            raise RecordError("schema")
        purge_key(ctx, key, f"forget_key:{why}")
        stub.update(status="purged")
        return stub
    why = rec.get("why")
    if why not in SESSION_WHYS:
        raise RecordError("schema")
    ctx.session_end(key, ts, why)
    stub.update(status="recorded")
    return stub


def _fsync_dir(d: Path) -> None:
    try:
        fd = os.open(d, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _to_bad(sd: Path, name: str, raw: bytes, reason: str) -> None:
    reason = re.sub(r"[^a-z0-9-]", "", reason.lower())[:40] or "error"
    bad = config.ensure_private_dir(sd / "bad")
    config.atomic_write(bad / f"{name[:-5]}.{reason}.json", raw, 0o600)
    try:
        (sd / name).unlink()
    except FileNotFoundError:
        pass
    _fsync_dir(sd)


def run_spool(ctx) -> dict:
    """§6.1.1: apply every complete spool file, oldest first. Applied -> an
    ids-only stub in done/; a bad record -> bad/ with its reason; a database
    or disk error -> left in place for the next pass."""
    out = {"applied": 0, "bad": 0, "retry": 0, "pending": 0, "errors": [], "bad_reasons": {}}
    if ctx.chat_paused():
        out["paused"] = 1
        return out
    sd = config.spool_dir(ctx.home)
    try:
        names = [n for n in os.listdir(sd) if SPOOL_NAME_RE.match(n)]
    except FileNotFoundError:
        return out
    except OSError as e:
        out["errors"].append(f"spool:{type(e).__name__}")
        return out
    names.sort(key=lambda n: (int(n.split("-", 1)[0]), n))
    for i, name in enumerate(names):
        if ctx.stop.is_set() or ctx.deadline_passed():
            out["pending"] = len(names) - i
            break
        p = sd / name
        try:
            raw = p.read_bytes()
        except FileNotFoundError:
            continue
        except OSError as e:
            out["retry"] += 1
            out["errors"].append(f"spool:{type(e).__name__}")
            continue
        reason = None
        stub = None
        if len(raw) > SPOOL_MAX_BYTES:
            reason = "size"
        else:
            try:
                rec = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                reason = "json"
            else:
                try:
                    stub = apply_record(ctx, rec)
                except RecordError as e:
                    reason = e.reason
                except (sqlite3.OperationalError, OSError) as e:
                    out["retry"] += 1
                    out["errors"].append(f"spool:{type(e).__name__}")
                    out["pending"] = len(names) - i
                    break
                except Exception as e:  # noqa: BLE001 - a record must never stall the spool
                    reason = "error-" + type(e).__name__.lower()
                    out["errors"].append(f"spool:{type(e).__name__}")
        try:
            if reason is not None:
                _to_bad(sd, name, raw, reason)
                out["bad"] += 1
                out["bad_reasons"][reason] = out["bad_reasons"].get(reason, 0) + 1
                continue
            stub = {"id": name[:-5], **{k: stub.get(k) for k in ("kind", "ref", "key", "ts")}}
            done = config.ensure_private_dir(sd / "done")
            config.atomic_write(done / name, json.dumps(stub, sort_keys=True), 0o600)
            p.unlink()
            _fsync_dir(sd)
            out["applied"] += 1
        except OSError as e:
            out["retry"] += 1
            out["errors"].append(f"spool:{type(e).__name__}")
    if out["applied"] or out["bad"]:
        ctx.log.info("chat spool: %d applied, %d bad, %d retry", out["applied"], out["bad"], out["retry"])
    return out


def spool_counts(home: Path, now: float | None = None) -> dict:
    """{"pending","bad","done","oldest_s"} for status.json: file counts and the
    age of the oldest pending record (None when nothing waits) - host-duties
    reads a record older than 10 min as turns the service is not taking in."""
    sd = config.spool_dir(home)
    out = {"pending": 0, "bad": 0, "done": 0, "oldest_s": None}
    now = time.time() if now is None else now
    try:
        oldest = None
        for n in os.listdir(sd):
            if not SPOOL_NAME_RE.match(n):
                continue
            out["pending"] += 1
            try:
                m = os.stat(sd / n).st_mtime
            except OSError:
                continue
            oldest = m if oldest is None else min(oldest, m)
        if oldest is not None:
            out["oldest_s"] = round(max(0.0, now - oldest), 1)
    except OSError:
        pass
    for sub in ("bad", "done"):
        try:
            out[sub] = len(os.listdir(sd / sub))
        except OSError:
            pass
    return out


# ---------------------------------------------------------- daemon history

def _read_text(p: Path, limit: int) -> str:
    with open(p, "rb") as fh:
        return fh.read(limit).decode("utf-8", errors="replace")


def run_history(ctx) -> dict:
    """§6.1.5.2: the chat daemon's prompt-<seq>.txt / response-<seq>.txt per
    box. ts = the prompt file's mtime, ts_end = the response's (never the
    seq: the daemon seeds it once from the clock and counts up). A pair is
    re-read when either file changed; a response still growing waits."""
    out = {"upserted": 0, "merged": 0, "unchanged": 0, "skipped": 0, "deferred": 0, "errors": []}
    if ctx.chat_paused():
        out["paused"] = 1
        return out
    root = Path(chat_cfg(ctx.cfg).get("history_dir") or (config.chat_root() / "history"))
    sigs = ctx.state.setdefault("sig", {})
    now = time.time()
    try:
        hosts = sorted(d for d in os.listdir(root) if IP_RE.match(d))
    except FileNotFoundError:
        return out
    except OSError as e:
        out["errors"].append(f"history:{type(e).__name__}")
        return out
    for ip in hosts:
        d = root / ip
        try:
            names = os.listdir(d)
        except OSError as e:
            out["errors"].append(f"history:{type(e).__name__}")
            continue
        seqs = sorted(int(m.group(1)) for m in (re.match(r"^prompt-(\d+)\.txt$", n) for n in names) if m)
        for seq in seqs:
            if ctx.stop.is_set() or ctx.deadline_passed():
                return out
            pp = d / f"prompt-{seq:04d}.txt"
            if not pp.exists():
                pp = d / f"prompt-{seq}.txt"
            rp = d / f"response-{seq:04d}.txt"
            if not rp.exists():
                rp = d / f"response-{seq}.txt"
            try:
                ps = pp.stat()
                rs = rp.stat() if rp.exists() else None
            except OSError:
                continue
            sig = [ps.st_mtime_ns, ps.st_size, rs.st_mtime_ns if rs else 0, rs.st_size if rs else -1]
            sk = f"{ip}:{seq}"
            if sigs.get(sk) == sig:
                continue
            if rs is None and now - ps.st_mtime < NO_ANSWER_WAIT_S:
                out["deferred"] += 1
                continue
            if rs is not None and now - rs.st_mtime < SETTLE_S:
                out["deferred"] += 1
                continue
            try:
                prompt = _read_text(pp, HISTORY_PROMPT_MAX_BYTES)
                answer = _read_text(rp, HISTORY_RESPONSE_MAX_BYTES) if rs else ""
                r = ingest_turn(ctx, Turn(key=ip, prompt=prompt, answer=answer, origin="history",
                                          seq=seq, ts=ps.st_mtime, ts_end=rs.st_mtime if rs else None))
            except sqlite3.OperationalError as e:
                out["errors"].append(f"history:{type(e).__name__}")
                return out
            except Exception as e:  # noqa: BLE001
                out["errors"].append(f"history:{type(e).__name__}")
                continue
            _count(out, r)
            sigs[sk] = sig
    return out


# ------------------------------------------------------ interrupted prompts

def run_interrupted(ctx) -> dict:
    """§6.1.5.4: prompts that were running when the brain restarted (it moves
    the inbox file to interrupted/ and tells the machine to resend). A turn
    with outcome interrupted, the prompt only, inject 0; an admin's id only -
    never a name or an address."""
    out = {"upserted": 0, "merged": 0, "unchanged": 0, "skipped": 0, "errors": []}
    if ctx.chat_paused():
        out["paused"] = 1
        return out
    root = Path(chat_cfg(ctx.cfg).get("interrupted_dir") or (config.chat_root() / "interrupted"))
    done = ctx.state.setdefault("done", {})
    try:
        names = sorted(n for n in os.listdir(root) if n.endswith(".json"))
    except FileNotFoundError:
        return out
    except OSError as e:
        out["errors"].append(f"interrupted:{type(e).__name__}")
        return out
    for name in names:
        if ctx.stop.is_set() or ctx.deadline_passed():
            break
        p = root / name
        try:
            st = p.stat()
        except OSError:
            continue
        if done.get(name) == st.st_mtime_ns:
            continue
        try:
            data = json.loads(_read_text(p, SPOOL_MAX_BYTES))
            key, seq, prompt = data.get("host"), data.get("seq"), data.get("prompt")
            if (not isinstance(key, str) or not KEY_RE.match(key) or key in UNATTRIBUTED
                    or not isinstance(prompt, str)):
                out["skipped"] += 1
                done[name] = st.st_mtime_ns
                continue
            seq = int(seq) if isinstance(seq, int) or (isinstance(seq, str) and seq.isdigit()) else None
            admin = data.get("admin") if isinstance(data.get("admin"), dict) else {}
            try:
                aid = _admin_id(admin.get("id"))
            except RecordError:
                aid = None
            ts = _num(data.get("timestamp")) or _num(data.get("ts")) or st.st_mtime
            r = ingest_turn(ctx, Turn(key=key, prompt=prompt, origin="interrupted", seq=seq, ts=ts,
                                      outcome="interrupted", admin_id=aid,
                                      backend=data.get("backend") if isinstance(data.get("backend"), str)
                                      else None))
        except sqlite3.OperationalError as e:
            out["errors"].append(f"interrupted:{type(e).__name__}")
            break
        except Exception as e:  # noqa: BLE001
            out["errors"].append(f"interrupted:{type(e).__name__}")
            continue
        _count(out, r)
        done[name] = st.st_mtime_ns
    return out


# ---------------------------------------------------------- local stores

def local_id(key: str, prompt: str, answer: str) -> str:
    """The identity of a local-store turn. The same turn sits in more than one
    store (the local model's own memory and the hand-over copy, which clips
    long answers), so the store is not part of it and only the first 2000
    non-blank characters of the answer are."""
    return hashlib.sha1(f"{key}|{turn_hash(prompt)}|{_wsfree(answer)[:2000]}".encode("utf-8")).hexdigest()[:12]


def _ollama_turns(messages) -> list[dict]:
    """OpenAI-shaped messages -> [{prompt, answer, tools}]: a user message,
    then the assistant text and tool calls (paired with the tool messages that
    answered them, in order) up to the next user message."""
    turns: list[dict] = []
    cur = None
    pending: list[dict] = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role, content = m.get("role"), m.get("content")
        if role == "user" and isinstance(content, str):
            cur = {"prompt": content, "answer": [], "tools": []}
            turns.append(cur)
            pending = []
        elif cur is None:
            continue
        elif role == "assistant":
            if isinstance(content, str) and content.strip():
                cur["answer"].append(content.strip())
            for c in m.get("tool_calls") or []:
                fn = c.get("function") if isinstance(c, dict) else None
                if isinstance(fn, dict) and isinstance(fn.get("name"), str):
                    t = {"name": fn["name"], "input": fn.get("arguments") or {}, "result": None}
                    cur["tools"].append(t)
                    pending.append(t)
        elif role == "tool":
            if pending:
                pending.pop(0)["result"] = content if isinstance(content, str) else None
    return [{"prompt": t["prompt"], "answer": "\n\n".join(t["answer"]), "tools": t["tools"]} for t in turns]


def _handover_turns(turns) -> list[dict]:
    out = []
    for t in turns or []:
        if isinstance(t, dict) and isinstance(t.get("q"), str):
            out.append({"prompt": t["q"], "answer": t.get("a") if isinstance(t.get("a"), str) else "",
                        "tools": [], "answered_by": t.get("label") if isinstance(t.get("label"), str) else None,
                        "backend": t.get("by") if isinstance(t.get("by"), str) else None})
    return out


def run_local_stores(ctx) -> dict:
    """§6.1.5.3: the local-model conversation stores (brain-ollama) and the
    hand-over stores (brain-web, brain-handover). They carry no time and no
    seq: a turn merges into the newest matching turn of the same key from
    before the file was written (§6.1.4), else stands alone with ts NULL."""
    out = {"upserted": 0, "merged": 0, "unchanged": 0, "skipped": 0, "errors": []}
    if ctx.chat_paused():
        out["paused"] = 1
        return out
    sigs = ctx.state.setdefault("sig", {})
    for d in chat_cfg(ctx.cfg).get("local_store_dirs") or []:
        d = Path(d)
        kind = d.name
        try:
            names = sorted(n for n in os.listdir(d) if n.endswith(".json"))
        except FileNotFoundError:
            continue
        except OSError as e:
            out["errors"].append(f"local:{type(e).__name__}")
            continue
        for name in names:
            if ctx.stop.is_set() or ctx.deadline_passed():
                return out
            p = d / name
            try:
                st = p.stat()
            except OSError:
                continue
            sig = [st.st_mtime_ns, st.st_size]
            sk = f"{kind}/{name}"
            if sigs.get(sk) == sig:
                continue
            if st.st_size > LOCAL_STORE_MAX_BYTES:
                out["skipped"] += 1
                sigs[sk] = sig
                continue
            try:
                data = json.loads(_read_text(p, LOCAL_STORE_MAX_BYTES))
                key = data.get("key") if isinstance(data, dict) else None
                if not isinstance(key, str) or not KEY_RE.match(key) or key in UNATTRIBUTED:
                    out["skipped"] += 1
                    sigs[sk] = sig
                    continue
                if isinstance(data.get("messages"), list):
                    turns = _ollama_turns(data["messages"])
                else:
                    turns = _handover_turns(data.get("turns"))
                for t in turns:
                    cl = clean_prompt(t["prompt"])
                    if cl is None:
                        out["skipped"] += 1
                        continue
                    lid = local_id(key, cl[0], strip_injected(t["answer"]))
                    r = ingest_turn(ctx, Turn(key=key, prompt=t["prompt"], answer=t["answer"], origin="local",
                                              tools=t.get("tools") or [], local=lid, before=st.st_mtime,
                                              answered_by=t.get("answered_by"), backend=t.get("backend")))
                    _count(out, r)
            except sqlite3.OperationalError as e:
                out["errors"].append(f"local:{type(e).__name__}")
                return out
            except Exception as e:  # noqa: BLE001
                out["errors"].append(f"local:{type(e).__name__}")
                continue
            sigs[sk] = sig
    return out


# ---------------------------------------------------------------- retention

def retention(ctx, now: float | None = None) -> dict:
    """Daily: spool done/ stubs after retention.spool_done_days, bad/ records
    after spool_bad_days (DESIGN.md §6.1.1)."""
    now = time.time() if now is None else now
    out = {"done": 0, "bad": 0}
    sd = config.spool_dir(ctx.home)
    for sub, days in (("done", _cfg_int(ctx.cfg, "retention.spool_done_days", 14)),
                      ("bad", _cfg_int(ctx.cfg, "retention.spool_bad_days", 7))):
        d = sd / sub
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            p = d / n
            try:
                if now - p.stat().st_mtime > days * 86400:
                    p.unlink()
                    out[sub] += 1
            except OSError:
                pass
    return out


def run_retention(ctx) -> dict:
    from . import transcripts
    out = retention(ctx)
    out.update(transcripts.retention(ctx))
    return out


# ------------------------------------------------------------------- passes

def passes(cfg: dict) -> list[Pass]:
    """The chat passes, in the order a first run should take them: the
    numbered sources (spool, history, interrupted) before the ones that merge
    into them by time and prompt (local stores, transcripts)."""
    from . import digest, transcripts

    def every(name, default):
        return float(config.get(cfg, f"intervals.{name}", default) or default)

    backfill = every("chat_backfill_s", 600)
    return [
        Pass("spool", every("spool_s", 2), run_spool, first_delay_s=0.0, deadline_s=60.0),
        Pass("history", backfill, run_history, first_delay_s=5.0, deadline_s=600.0),
        Pass("interrupted", backfill, run_interrupted, first_delay_s=10.0, deadline_s=300.0),
        Pass("local-stores", backfill, run_local_stores, first_delay_s=20.0, deadline_s=600.0),
        Pass("transcripts", backfill, transcripts.run, first_delay_s=40.0, deadline_s=1500.0),
        Pass("digests", every("digest_s", 600), digest.run, first_delay_s=600.0, deadline_s=900.0),
        Pass("chat-retention", every("retention_s", 86400), run_retention, first_delay_s=1800.0,
             deadline_s=600.0),
    ]
