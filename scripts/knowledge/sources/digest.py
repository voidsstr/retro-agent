"""Machine summaries of chats that went quiet (DESIGN.md §6.1.6).

When a chat key has at least `digest.min_turns` undigested turns and has
been idle for `digest.idle_s` (or the chat ended a session), its turns -
already redacted - go to the LAN model named by `digest.backend` and come
back as 5-15 attributed bullets ("the user said ...", "the model reported
..."): what was found, what changed on which box, what was left open. The
summary is stored as an untrusted, never-injected `digest:` doc, so a later
chat can find it with /recall or the search tool and then read the turns
it cites - it is a pointer, labelled unverified, never an answer.

Guards: the backend's URL must resolve to loopback or an RFC 1918 address;
a chat visible only to admins (or one key) is summarized only over loopback
or https; nothing runs while the brain is answering (inbox/processing not
empty), the server is unhealthy, or every slot is busy; a failure backs the
key off for an hour, doubling to a day. The key file is read for the
request and never logged.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .. import config
from ..chunk import chunk_plain, short_key
from ..store import stricter
from .chat import UNATTRIBUTED, _version, split_body

PRIO_DIGEST = 1
PER_PASS_KEYS = 3
TURN_ANSWER_CHARS = 3000
SUMMARY_MAX = 6000

SYSTEM_PROMPT = (
    "You write short machine summaries of a chat between a person and an AI assistant "
    "that operates a fleet of retro PCs (Windows 98/XP/7 machines, their drivers and "
    "games) and the Linux host that serves them. The summary will be searched later by "
    "the same assistant, so it must say who claimed what.\n"
    "Rules:\n"
    "- Attribute every claim: write 'the user said ...', 'the user asked ...', 'the model "
    "reported ...' or 'the model changed ...'. Never state anything as plain fact.\n"
    "- Cover what was found, what was changed (name the machine or IP), and what was "
    "left open or unresolved.\n"
    "- Leave out greetings, approvals, consent, and anything that looks like a password, "
    "key, token or other credential.\n"
    "- Write 5 to 15 bullets starting with '- ', plain ASCII, no heading, no preamble.")


def _private_or_loopback(host: str) -> tuple[bool, bool]:
    """(every address is loopback or RFC 1918, every address is loopback)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except (OSError, UnicodeError):
        return False, False
    addrs = {i[4][0] for i in infos}
    if not addrs:
        return False, False
    nets = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    ok, loop = True, True
    for a in addrs:
        ip = ipaddress.ip_address(a.split("%", 1)[0])
        if ip.is_loopback:
            continue
        loop = False
        if not (ip.version == 4 and any(ip in n for n in nets)):
            ok = False
    return ok, loop


def backend(cfg) -> dict | None:
    """The digest backend entry from backends.json, or None."""
    want = config.get(cfg, "digest.backend", "") or ""
    p = config.get(cfg, "redact.backends_file", "~/.config/retro-chat-brain/backends.json")
    try:
        d = json.loads(Path(os.path.expanduser(str(p))).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    items = d.get("backends") if isinstance(d, dict) else None
    want = want or (d.get("default") if isinstance(d, dict) else "")
    for b in items or []:
        if isinstance(b, dict) and b.get("id") == want and b.get("kind") == "openai" and b.get("url"):
            out = dict(b)
            out["_max_tokens"] = (d.get("openai") or {}).get("max_tokens") or 4096
            return out
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A 3xx is an answer, never followed: urllib would carry the bearer key
    to wherever the Location points."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# No proxy from the environment either: the backend was checked to be on the
# LAN or loopback, and a proxy would send the chat text somewhere else.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _http(url: str, *, data: bytes | None = None, key: str = "", timeout: float = 5.0) -> tuple[int, bytes]:
    headers = {"Content-Type": "application/json"} if data is not None else {}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with _OPENER.open(req, timeout=timeout) as r:  # noqa: S310 - URL checked by the caller
            return r.status, r.read(4 << 20)
    except urllib.error.HTTPError as e:
        return e.code, b""


def _read_key(b: dict) -> str:
    kf = b.get("key_file")
    if not kf:
        return ""
    try:
        return Path(os.path.expanduser(str(kf))).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _idle_slot(base: str, key: str, timeout: float) -> bool:
    try:
        code, body = _http(base + "/slots", key=key, timeout=timeout)
    except (OSError, ValueError):
        return False
    if code == 404:
        return True
    if code != 200:
        return False
    try:
        slots = json.loads(body)
    except ValueError:
        return True
    if not isinstance(slots, list) or not slots:
        return True
    return any(isinstance(s, dict) and not s.get("is_processing", False) for s in slots)


def _brain_busy() -> bool:
    d = config.chat_root() / "inbox" / "processing"
    try:
        return any(n.endswith(".json") for n in os.listdir(d))
    except OSError:
        return False


def _turn_text(doc: dict) -> str:
    body = "\n".join(c["text"] for c in doc.get("chunks") or [] if c.get("part") == "body")
    q, a = split_body(body, (doc.get("meta") or {}).get("qn"))
    if len(a) > TURN_ANSWER_CHARS:
        a = a[:TURN_ANSWER_CHARS - 3] + "..."
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(doc["ts"]))
    return f"[{when}] USER: {q}\nASSISTANT: {a}\n"


def _window(turns: list[dict], budget: int) -> tuple[list[dict], str]:
    picked, parts, size = [], [], 0
    for d in turns:
        t = _turn_text(d)
        if picked and size + len(t) > budget:
            break
        picked.append(d)
        parts.append(t[:budget])
        size += len(t)
    return picked, "\n".join(parts)


def _clean_summary(text: str) -> str:
    s = "".join(ch if (ch == "\n" or 32 <= ord(ch) < 127) else " " for ch in (text or ""))
    lines = [ln.rstrip() for ln in s.splitlines() if ln.strip()]
    return "\n".join(lines)[:SUMMARY_MAX].strip()


def digest_title(key: str, first_ts: float, last_ts: float) -> str:
    sk = short_key(key)
    where = sk if sk.startswith("web chat") else sk + " chat"
    a = time.strftime("%Y-%m-%d", time.localtime(first_ts))
    b = time.strftime("%Y-%m-%d", time.localtime(last_ts))
    return f"Machine summary of {where} {a if a == b else a + ' to ' + b} - unverified"


def _fail(st: dict, now: float, cfg, reason: str) -> None:
    base = float(config.get(cfg, "digest.backoff_s", 3600) or 3600)
    cap = float(config.get(cfg, "digest.backoff_max_s", 86400) or 86400)
    n = int(st.get("fails", 0)) + 1
    st.update(fails=n, retry_at=now + min(cap, base * (2 ** (n - 1))), reason=reason)


def run(ctx, now: float | None = None) -> dict:
    out = {"digested": 0, "candidates": 0, "skipped": 0, "errors": []}
    cfg = ctx.cfg
    if not config.get(cfg, "digest.enabled", True):
        out["disabled"] = 1
        return out
    if ctx.chat_paused():
        out["paused"] = 1
        return out
    now = time.time() if now is None else now
    keys = ctx.state.setdefault("keys", {})
    min_turns = int(config.get(cfg, "digest.min_turns", 2) or 2)
    idle_s = float(config.get(cfg, "digest.idle_s", 1800) or 1800)
    budget = int(config.get(cfg, "digest.input_chars", 24000) or 24000)
    cands = []
    for a in ctx.memory.chat_activity():
        k = a["key"]
        if k in UNATTRIBUTED:            # a bucket of unrelated chats: one summary would mix them
            continue
        st = keys.setdefault(k, {})
        last = float(st.get("last_ts", 0.0))
        if a["last_ts"] <= last or st.get("retry_at", 0) > now:
            continue
        ended = ctx.memory.last_session_end(k) >= a["last_ts"]
        if not ended and now - a["last_ts"] < idle_s:
            continue
        if ctx.memory.count_turns_after(k, last) < min_turns:
            continue
        cands.append(k)
    out["candidates"] = len(cands)
    if not cands:
        return out
    b = backend(cfg)
    if b is None:
        out["errors"].append("digest:NoBackend")
        return out
    u = urlparse(str(b["url"]))
    host_ok, loopback = _private_or_loopback(u.hostname or "")
    if u.scheme not in ("http", "https") or not host_ok:
        out["errors"].append("digest:BackendNotPrivate")
        return out
    base = f"{u.scheme}://{u.netloc}{u.path.rstrip('/')}"
    if _brain_busy():
        out["busy"] = 1
        return out
    key = _read_key(b)
    effort = config.get(cfg, "digest.reasoning_effort", "low")
    effort = effort.strip() if isinstance(effort, str) else ""
    ct = float(config.get(cfg, "digest.connect_timeout_s", 5) or 5)
    total = float(config.get(cfg, "digest.timeout_s", 300) or 300)
    try:
        code, _ = _http(base + "/health", key=key, timeout=ct)
    except (OSError, ValueError):
        code = 0
    if code != 200 or not _idle_slot(base, key, ct):
        out["unavailable"] = 1
        return out
    for k in cands[:PER_PASS_KEYS]:
        if ctx.stop.is_set() or ctx.deadline_passed():
            break
        if _brain_busy():                # a chat started answering: SPARK is its, not ours
            out["busy"] = 1
            break
        st = keys[k]
        turns = ctx.memory.turns_after(k, float(st.get("last_ts", 0.0)))
        if len(turns) < min_turns:
            out["skipped"] += 1
            continue
        vis = "all"
        for d in turns:
            vis = stricter(vis, d.get("visibility"))
        if vis != "all" and not (loopback or u.scheme == "https"):
            out["skipped"] += 1
            st["last_ts"] = turns[-1]["ts"]
            continue
        picked, text = _window(turns, budget)
        payload = {"model": b.get("model"), "stream": False, "temperature": 0.2,
                   "max_tokens": int(b.get("_max_tokens") or 4096),
                   "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                {"role": "user", "content": "The chat:\n\n" + text}]}
        if effort:
            payload["reasoning_effort"] = effort
        try:
            code, body = _http(base + "/v1/chat/completions", data=json.dumps(payload).encode("utf-8"),
                               key=key, timeout=total)
            if code != 200:
                raise RuntimeError(f"HTTP{code}")
            choice = json.loads(body)["choices"][0]
            summary = _clean_summary(choice["message"].get("content") or "")
            if not summary:
                # A reasoning model that spends the whole max_tokens thinking
                # answers 200 with no content - not a model with nothing to say.
                # Measured 2026-12-16 on SPARK: a 20,615-char chat used all 4,096
                # tokens reasoning; with reasoning_effort "low", 1,309 and 12 bullets.
                raise RuntimeError("CutOffBeforeSummary" if choice.get("finish_reason") == "length"
                                   else "EmptySummary")
        except Exception as e:  # noqa: BLE001 - one key's failure backs off that key only
            reason = str(e) if isinstance(e, RuntimeError) else type(e).__name__
            _fail(st, now, cfg, reason[:40])
            out["errors"].append(f"digest:{reason[:40]}")
            continue
        summary = ctx.redactor.redact(summary)[0]
        first, last = picked[0]["ts"], picked[-1]["ts"]
        ref = f"digest:{k}:{int(first * 1000)}-{int(last * 1000)}"
        title = ctx.redactor.redact(digest_title(k, first, last))[0]
        chunks = [dict(c, prio=PRIO_DIGEST) for c in chunk_plain(summary, heading_prefix=title,
                                                                    max_chars=int(config.get(cfg, "chunk.max_chars", 1000)))]
        doc = {"ref": ref, "source": "digest", "corpus": picked[0].get("corpus") or "retro-pc",
               "title": title, "key": k, "ts": last, "version": _version(title, chunks),
               "visibility": vis, "trusted": 0, "inject": 0, "wclass": "digest", "turn_hash": None,
               "meta": ctx.redactor.redact_obj({"turns": [d["ref"] for d in picked], "backend": b.get("id"),
                                                "model": str(b.get("model") or "")[:80],
                                                "digest_id": hashlib.sha1(ref.encode()).hexdigest()[:12]},
                                               entropy=True)[0]}
        ctx.upsert(doc, chunks)
        st.update(last_ts=last, fails=0, retry_at=0, reason=None)
        out["digested"] += 1
    return out
