"""Claude transcript backfill (DESIGN.md §6.1.5.1): the turns the chat brain
answered through Claude, read from Claude Code's own session files.

Those files sit beside the OPERATOR's Claude Code sessions in the same
project directory, so the first job is to tell them apart without reading the
operator's: a file is classified once per (device, inode) from its first 64 KB
- an operator (`cli`) session is rejected for good and never read further -
and a brain (`sdk-py`) session is accepted only when one of the brain's system
prompt markers appears in its first 2 MB.

An accepted file is read from a byte cursor. Its new user/assistant records
are first copied to transcripts-archive/<label>/<sid>.jsonl (Claude Code
deletes old sessions; the archive keeps only user/assistant records and drops
any record that carries the account's e-mail), then the turns are parsed from
the archive and ingested through chat.ingest_turn, which merges them with the
same turn from the spool or the daemon history.

The chat a session belongs to is found from, in order: a stored turn of that
Claude session, brain-sessions.json, an "origin (this chat): <ip>" line the
brain's fleet tool printed, the same prompt already stored under a key within
10 minutes, and the brain's journal. Failing all of them the turns are stored
as an unattributed chat.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sqlite3
import subprocess
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from .. import config
from ..chunk import normalize_prompt, strip_blocks, turn_hash
from ..redact import is_never_read
from .chat import (KEY_RE, UNATTRIBUTED, Turn, _count, chat_cfg, clean_prompt, ingest_turn,
                   window_s)

ARCHIVE_KEEP_TYPES = ("user", "assistant")
READ_BUDGET = 64 << 20            # bytes of one transcript read in one pass
SPILL_READ = 4000
ORIGIN_RE = re.compile(r"origin \(this chat\): ((?:\d{1,3}\.){3}\d{1,3})")
SPILL_RE = re.compile(r"(?:saved to:?|Output has been saved to)\s+(\S+?\.txt)\b")
PREVIEW_RE = re.compile(r"Preview \(first [^)]*\):\n", re.I)
JOURNAL_RE = re.compile(r"host=(\S+) seq=(\d+): (.*)")
WEB_LEN_RE = re.compile(r"^web prompt \((\d+) chars\)")
SYNTHETIC_PREFIXES = ("[Request interrupted", "[Request cancelled")


def _iso(ts) -> float | None:
    if not isinstance(ts, str):
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _label(path: str) -> str:
    m = re.search(r"/claude-pool/(profile-[A-Za-z0-9_-]+)/", path)
    return m.group(1) if m else "main"


# ----------------------------------------------------------- classification

def _lines(buf: bytes):
    """The complete lines of buf, parsed; a line that is not JSON is skipped."""
    end = buf.rfind(b"\n")
    if end < 0:
        return
    for raw in buf[:end].split(b"\n"):
        if not raw.strip():
            continue
        try:
            yield json.loads(raw)
        except ValueError:
            continue


def classify(path: str, size: int, cfg: dict) -> tuple[str, str | None]:
    """-> (rejected|accepted|pending, marker kind retro|admin|None). Reads at
    most cli_classify_max_bytes until the entrypoint is known, so an operator
    session is never read past it; a brain session's marker scan reads at
    most marker_scan_bytes."""
    cc = chat_cfg(cfg)
    cli_max = int(cc.get("cli_classify_max_bytes", 65536))
    scan_max = int(cc.get("marker_scan_bytes", 2 << 20))
    with open(path, "rb") as fh:
        head = fh.read(cli_max)
    ep = None
    for r in _lines(head):
        if isinstance(r, dict) and isinstance(r.get("entrypoint"), str):
            ep = r["entrypoint"]
            break
    if ep is None:
        return ("rejected", None) if size > cli_max else ("pending", None)
    if ep != "sdk-py":
        return "rejected", None
    with open(path, "rb") as fh:
        buf = fh.read(scan_max)
    markers = [m.encode("utf-8") for m in cc.get("brain_markers") or ()]
    web = (cc.get("web_marker") or "answering an ADMIN").encode("utf-8")
    if web in buf:
        return "accepted", "admin"
    if any(m in buf for m in markers):
        return "accepted", "retro"
    if size >= scan_max or any(isinstance(r, dict) and r.get("type") == "assistant" for r in _lines(buf)):
        return "rejected", None
    return "pending", None


# ------------------------------------------------------------------ archive

def _archive_path(ctx, label: str, sid: str) -> Path:
    return ctx.home / "transcripts-archive" / label / f"{sid}.jsonl"


def drop_substrings(cfg) -> list[bytes]:
    """The configured substrings and their bare words: `"userEmail"` is a JSON
    key in the records that carry the account's address, and the same word
    escaped inside a string must not slip through either."""
    out: list[bytes] = []
    for s in chat_cfg(cfg).get("archive_drop_substrings") or ():
        for v in (str(s), str(s).strip('"')):
            b = v.encode("utf-8")
            if b and b not in out:
                out.append(b)
    return out


def _keep_for_archive(raw: bytes, rec, drop_subs) -> bool:
    if not isinstance(rec, dict) or rec.get("type") not in ARCHIVE_KEEP_TYPES:
        return False
    return not any(s in raw for s in drop_subs)


def _append_archive(path: Path, lines: list[bytes], *, replace: bool = False) -> None:
    """Append records to the archive; `replace` (a read from the start of the
    source file) rewrites it, so reading a file again never duplicates it."""
    if not lines and not (replace and path.exists()):
        return
    config.ensure_private_dir(path.parent.parent)
    config.ensure_private_dir(path.parent)
    data = b"".join(ln + b"\n" for ln in lines)
    if replace or not path.exists():
        config.atomic_write(path, data, 0o600)
        return
    fd = os.open(path, os.O_WRONLY | os.O_APPEND)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)


# ------------------------------------------------------------------ parsing

def _block_text(content) -> str:
    """A tool_result's content as text: strings joined, images dropped."""
    if isinstance(content, str):
        return content
    out = []
    for b in content or []:
        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
            out.append(b["text"])
    return "\n".join(out)


def _spill(text: str, tdir: Path, sid: str, cfg) -> str:
    """A result Claude Code spilled to tool-results/*.txt: the preview it
    kept, or the first SPILL_READ characters of the file - only from this
    session's own tool-results directory, and never a never-read path."""
    if "saved to" not in text:
        return text
    m = PREVIEW_RE.search(text)
    if m:
        return text[m.end():]
    m = SPILL_RE.search(text)
    if not m:
        return text
    p = Path(m.group(1))
    allowed = (tdir / sid / "tool-results").resolve()
    try:
        rp = p.resolve()
        if rp.parent != allowed or is_never_read(str(rp), cfg=cfg):
            return text
        with open(rp, "rb") as fh:
            return fh.read(SPILL_READ).decode("utf-8", errors="replace")
    except OSError:
        return text


def parse_turns(records, *, tdir: Path, sid: str, cfg) -> list[dict]:
    """Archive records -> [{prompt, answer, tools, ts, ts_end, uuid, off}],
    off = the archive offset of the prompt record (records carry "_off")."""
    turns: list[dict] = []
    cur = None
    by_id: dict = {}
    for rec in records:
        t = rec.get("type")
        msg = rec.get("message") if isinstance(rec.get("message"), dict) else {}
        content = msg.get("content")
        if t == "user":
            if rec.get("isMeta") or rec.get("isCompactSummary"):
                continue
            prompt = None
            if isinstance(content, str):
                prompt = content
            elif isinstance(content, list):
                results = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"]
                if results:
                    for b in results:
                        tool = by_id.get(b.get("tool_use_id"))
                        if tool is not None:
                            tool["result"] = _spill(_block_text(b.get("content")), tdir, sid, cfg)
                    continue
                texts = [b.get("text") for b in content if isinstance(b, dict) and b.get("type") == "text"
                         and isinstance(b.get("text"), str)]
                if texts:
                    prompt = "\n".join(texts)
            if prompt is None or prompt.lstrip().startswith(SYNTHETIC_PREFIXES):
                continue
            uid = re.sub(r"[^0-9a-f]", "", str(rec.get("uuid") or "").lower())[:12] or None
            cur = {"prompt": prompt, "answer": [], "tools": [], "ts": _iso(rec.get("timestamp")),
                   "ts_end": None, "uuid": uid, "off": rec.get("_off", 0)}
            by_id = {}
            turns.append(cur)
        elif t == "assistant" and cur is not None:
            if rec.get("isApiErrorMessage"):
                continue
            for b in content if isinstance(content, list) else []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and isinstance(b.get("text"), str) and b["text"].strip():
                    cur["answer"].append(b["text"].strip())
                elif b.get("type") == "tool_use" and isinstance(b.get("name"), str):
                    tool = {"name": b["name"], "input": b.get("input"), "result": None}
                    cur["tools"].append(tool)
                    if b.get("id"):
                        by_id[b["id"]] = tool
            ts = _iso(rec.get("timestamp"))
            if ts is not None:
                cur["ts_end"] = ts
    for t in turns:
        t["answer"] = "\n\n".join(t["answer"])
    return turns


def _read_archive(path: Path, start: int) -> list[dict]:
    """Records of the archive from byte `start`, each with its "_off"."""
    out = []
    try:
        with open(path, "rb") as fh:
            fh.seek(start)
            data = fh.read()
    except OSError:
        return out
    pos = start
    for raw in data.split(b"\n"):
        if raw.strip():
            try:
                rec = json.loads(raw)
                if isinstance(rec, dict):
                    rec["_off"] = pos
                    out.append(rec)
            except ValueError:
                pass
        pos += len(raw) + 1
    return out


# -------------------------------------------------------------- attribution

def _sessions_map(cfg) -> dict:
    p = chat_cfg(cfg).get("sessions_file")
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8")) if p else {}
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in (d.items() if isinstance(d, dict) else ()):
        sid = v if isinstance(v, str) else (v.get("session") or v.get("sid") if isinstance(v, dict) else None)
        if isinstance(sid, str) and isinstance(k, str) and KEY_RE.match(k):
            out[sid] = k
    return out


class Journal:
    """The brain's journal prompt lines, read once per pass when needed."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.rows: list[tuple[float, str, str]] | None = None

    def load(self, since: float) -> list:
        if self.rows is not None:
            return self.rows
        self.rows = []
        unit = chat_cfg(self.ctx.cfg).get("journal_unit") or "retro-chat-brain"
        try:
            cp = subprocess.run(["journalctl", "--user", "-u", unit, "-o", "json", "--no-pager",
                                 "--since", f"@{int(max(0, since))}"],
                                capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.SubprocessError):
            return self.rows
        for line in cp.stdout.splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            m = r.get("MESSAGE")
            if isinstance(m, list):
                m = bytes(m).decode("utf-8", errors="replace")
            if not isinstance(m, str):
                continue
            mm = JOURNAL_RE.search(m)
            if not mm or not KEY_RE.match(mm.group(1)):
                continue
            try:
                ts = int(r.get("__REALTIME_TIMESTAMP")) / 1e6
            except (TypeError, ValueError):
                continue
            self.rows.append((ts, mm.group(1), mm.group(3)))
        return self.rows

    def key_for(self, prompt: str, ts: float | None, win: float) -> str | None:
        if ts is None or not self.rows:
            return None
        norm = normalize_prompt(prompt)[:60]
        plen = len(strip_blocks(prompt))
        for jts, host, rest in self.rows:
            if abs(jts - ts) > win:
                continue
            m = WEB_LEN_RE.match(rest)
            if m:
                if host.startswith("web-") and abs(int(m.group(1)) - plen) <= 2:
                    return host
                continue
            if norm and " ".join(rest.split()).lower()[:60] == norm:
                return host
        return None


def attribute(ctx, entry: dict, sid: str, turns: list[dict], records, journal: Journal) -> str | None:
    """The chat key of a Claude session (module docstring), or None."""
    for d in ctx.memory.docs_by_meta("claude_session", sid, source="chat", limit=5):
        if d.get("key") and d["key"] not in UNATTRIBUTED:
            return d["key"]
    k = _sessions_map(ctx.cfg).get(sid)
    if k:
        return k
    for rec in records:
        msg = rec.get("message") if isinstance(rec.get("message"), dict) else {}
        content = msg.get("content")
        if rec.get("type") != "user" or not isinstance(content, list):
            continue
        for b in content:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                m = ORIGIN_RE.search(_block_text(b.get("content")))
                if m:
                    return m.group(1)
    win = window_s(ctx.cfg)
    votes: Counter = Counter()
    for t in turns:
        cl = clean_prompt(t["prompt"])
        if cl is None or t["ts"] is None:
            continue
        d = ctx.memory.find_turn(None, turn_hash(ctx.redactor.redact(cl[0])[0]), t["ts"], window_s=win)
        if d is not None and d.get("key") not in UNATTRIBUTED:
            votes[d["key"]] += 1
    if not votes:
        tss = [t["ts"] for t in turns if t["ts"] is not None]
        if tss:
            journal.load(min(tss) - win)
            for t in turns:
                k = journal.key_for(t["prompt"], t["ts"], win)
                if k:
                    votes[k] += 1
    if votes:
        return votes.most_common(1)[0][0]
    return None


# --------------------------------------------------------------------- pass

def _ingest_file(ctx, path: str, entry: dict, out: dict, journal: Journal) -> None:
    cfg = ctx.cfg
    cc = chat_cfg(cfg)
    sid = Path(path).stem
    label = entry.setdefault("label", _label(path))
    arch = _archive_path(ctx, label, sid)
    size = os.path.getsize(path)
    off = int(entry.get("off", 0))
    if size < off:                       # replaced or truncated: start again (idempotent)
        off = 0
        entry["turn_off"] = 0
    # 1. new complete records -> the archive (the cursor moves with the archive)
    if size > off and not entry.get("stopped"):
        with open(path, "rb") as fh:
            fh.seek(off)
            buf = fh.read(min(size - off, READ_BUDGET))
        end = buf.rfind(b"\n")
        if end >= 0:
            drop_subs = drop_substrings(cfg)
            keep: list[bytes] = []
            consumed = 0
            for raw in buf[:end + 1].split(b"\n")[:-1]:
                consumed += len(raw) + 1
                if not raw.strip():
                    continue
                try:
                    rec = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(rec, dict) and rec.get("entrypoint") == "cli":
                    entry["stopped"] = True      # an operator resumed this session: stop here
                    consumed -= len(raw) + 1
                    break
                if _keep_for_archive(raw, rec, drop_subs):
                    keep.append(raw)
            _append_archive(arch, keep, replace=(off == 0))
            out["archived"] += len(keep)
            entry["off"] = off + consumed
    # 2. parse from the start of the last (possibly unfinished) turn
    turn_off = int(entry.get("turn_off", 0))
    try:
        ast = arch.stat()
    except FileNotFoundError:
        return
    # A key purge deletes the archive; a new one starts again at 0.
    if ast.st_ino != entry.get("arch_ino") or ast.st_size < turn_off:
        turn_off = 0
        entry["arch_ino"] = ast.st_ino
    records = _read_archive(arch, turn_off)
    turns = parse_turns(records, tdir=Path(path).parent, sid=sid, cfg=cfg)
    if not turns:
        return
    key = entry.get("key")
    if not key:
        key = attribute(ctx, entry, sid, turns, records, journal)
        if key:
            entry["key"] = key
    if not key:
        key = "web-unknown" if entry.get("marker") == "admin" else "unknown"
    for t in turns:
        if ctx.stop.is_set() or ctx.deadline_passed():
            return
        r = ingest_turn(ctx, Turn(key=key, prompt=t["prompt"], answer=t["answer"], origin="transcript",
                                  ts=t["ts"], ts_end=t["ts_end"], tools=t["tools"], uuid=t["uuid"],
                                  claude_session=sid, answered_by="Claude", backend="claude"))
        _count(out, r)
    entry["turn_off"] = turns[-1]["off"]


def run(ctx) -> dict:
    out = {"files": 0, "accepted": 0, "rejected": 0, "pending": 0, "archived": 0, "upserted": 0,
           "merged": 0, "unchanged": 0, "skipped": 0, "errors": []}
    if ctx.chat_paused():
        out["paused"] = 1
        return out
    cc = chat_cfg(ctx.cfg)
    files = ctx.state.setdefault("files", {})
    journal = Journal(ctx)
    seen = set()
    for pat in cc.get("transcript_globs") or []:
        for path in sorted(glob.glob(os.path.expanduser(str(pat)))):
            if ctx.stop.is_set() or ctx.deadline_passed():
                return out
            try:
                st = os.stat(path)
            except OSError:
                continue
            fid = f"{st.st_dev}:{st.st_ino}"
            seen.add(fid)
            out["files"] += 1
            entry = files.setdefault(fid, {"path": path})
            entry["path"] = path
            if entry.get("cls") == "rejected":
                out["rejected"] += 1
                continue
            if entry.get("cls") != "accepted":
                try:
                    cls, marker = classify(path, st.st_size, ctx.cfg)
                except OSError as e:
                    out["errors"].append(f"transcripts:{type(e).__name__}")
                    continue
                entry["cls"] = cls
                if marker:
                    entry["marker"] = marker
                if cls != "accepted":
                    out[cls] += 1
                    continue
            out["accepted"] += 1
            try:
                _ingest_file(ctx, path, entry, out, journal)
            except sqlite3.OperationalError as e:
                out["errors"].append(f"transcripts:{type(e).__name__}")
                return out
            except Exception as e:  # noqa: BLE001 - one bad file never stops the others
                out["errors"].append(f"transcripts:{type(e).__name__}")
    for fid in [f for f in files if f not in seen]:
        if not os.path.exists(files[fid].get("path", "")):
            del files[fid]
    return out


def retention(ctx, now: float | None = None) -> dict:
    """Archive files untouched for retention.archive_days are deleted (their
    turns stay in memory.db)."""
    now = time.time() if now is None else now
    days = int(config.get(ctx.cfg, "retention.archive_days", 180) or 180)
    out = {"archive": 0}
    for p in (ctx.home / "transcripts-archive").glob("*/*.jsonl"):
        try:
            if now - p.stat().st_mtime > days * 86400:
                p.unlink()
                out["archive"] += 1
        except OSError:
            pass
    return out
