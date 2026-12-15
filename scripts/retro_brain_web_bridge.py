#!/usr/bin/env python3
"""retro_brain_web_bridge.py - the LAN party site's admin chats -> the retro chat brain.

The site (retrogamecrew.com, an Azure Container App) has an admin-only "Fleet
brain" page. The brain (scripts/retro_chat_brain.py) runs HERE, on the dev
host, and has no network API at all: it reads prompts from files and writes
answers to files. Nothing on the internet may reach this host, so the site
never connects here - this bridge connects OUT to the site and long-polls it:

    site  <-- POST /api/brain-bridge/poll           (bearer token; claims a job)
          <-- POST /api/brain-bridge/replies/<id>   (the answer as it grows)
    bridge --> RETRO_CHAT_ROOT/inbox/web-<chatId>-<msgId>.json      (the prompt)
           <-- RETRO_CHAT_ROOT/outbox/web-<chatId>-<msgId>-<tag>.json (answer chunks)
           <-- RETRO_CHAT_ROOT/status_outbox/web-<chatId>-<ms>.json   (status line)

The file contract is the one the LAN daemon already uses for a retro PC, so one
site chat is one brain key: one FIFO worker and one resumable conversation.
The backends the site may offer (and which local ones answer) come from the
shared registry, retro_brain_backends - Claude, Ollama and OpenAI-compatible
servers alike, grouped for the site's switch (SPARK | RTX 5090 with a model
picker | Claude): each row carries its group, groupLabel, model and available,
an "models": "auto" entry's rows are its server's tool-capable models read live
(one offline placeholder when it is down), and site_backends() sanitizes every
row so the site - which refuses the WHOLE poll for one bad row - never can. A
reply names the backend that answers it: the one the chat asked for (or the
default), unless a chunk from the brain says otherwise ("backend": "<id>" - the
brain's note when its automatic fallback answered).

The rules that matter, each of which is a way this can go wrong:

  * DONE is "the job's file is in none of inbox/, inbox/queued/,
    inbox/processing/" plus 2 s with no new chunk. The brain deletes its
    processing file only after the last chunk is written; an answer with no
    text at all is reported FAILED, never as an empty success.
  * The brain must be alive: a heartbeat older than 120 s while the job has
    not started fails it with "The fleet brain service is not running on the
    host." (and the inbox file is taken back, so a brain that comes back later
    does not run something the admin was told failed).
  * ...and web-aware: a brain from before web chats touches the heartbeat
    too, so a prompt is handed over only while processor.features.json names
    the live brain process (its pid and start time).
  * The site may stop wanting an answer (cancelled, chat deleted, expired):
    a 409 on a reply -> stop forwarding, and DELETE that job's files as the
    brain keeps writing them, so they never pile up for the daemon. A 404 is
    NOT believed at once - the site sends the same 404 for a refused token
    (a rotation half done, an address shut out): the job holds its posts
    until a request sent after the 404 proves the token, and only a second
    404 then means the reply is gone.
  * Consumed files are deleted promptly: the LAN daemon re-reads every outbox
    file on each pass and moves an unclaimed key's files to failed/ after an
    hour.
  * Restart-safe: in-flight jobs (and the answer so far) are kept in a 0600
    state file, written BEFORE the chunk files it covers are deleted (and a
    save that fails deletes nothing). A
    restarted bridge carries on; after a host reboot (a new boot id) it tells
    the site at once instead of letting the reply time out 20 minutes later.
  * The token is never printed or logged, is sent only over https (plain http
    only to loopback, for tests), and a refused token backs off for minutes,
    not seconds: the site shuts out an address after 20 wrong tokens in 15
    minutes.
  * Logs carry ids, durations and sizes - never prompt or answer text.

Configuration (environment):
    LANPARTY_URL                 site root (https://retrogamecrew.com)
    LANPARTY_BRAIN_BRIDGE_TOKEN  bearer token; when absent from the environment
                                 it is read from ~/.reusable-agents/secrets.env
                                 (BRAIN_BRIDGE_SECRETS_FILE overrides the path),
                                 parsed with the deploy kit's shell quoting rules
    RETRO_CHAT_ROOT              the brain's queue root (/tmp/retro-chat)
    MAX_JOBS                     jobs at once (2)
    BRAIN_BRIDGE_STATE_DIR       ~/.retro-fleet/brain-web-bridge (jobs.json, chats.json)
    BRAIN_BRIDGE_STATUS_FILE     RETRO_CHAT_ROOT/web-bridge.status.json (read by
                                 scripts/fleet/host-duties.py)
    BRAIN_BRIDGE_LOG_LEVEL       INFO
    BRAIN_BRIDGE_ALLOW_HTTP      1 = allow a plain-http LANPARTY_URL (never needed in
                                 production; the token would cross the network in clear)
    RETRO_BRAIN_BACKENDS / RETRO_BRAIN_BACKEND   read by retro_brain_backends exactly as
                                 the brain reads them - keep both units on the same values

Run:    python3 -I scripts/retro_brain_web_bridge.py            (the systemd --user unit)
Check:  python3 -I scripts/retro_brain_web_bridge.py --check    (config, token present?)
        python3 -I scripts/retro_brain_web_bridge.py --probe    (+ one capacity-0 poll)
        python3 -I scripts/retro_brain_web_bridge.py --status   (the live status file)
Install: bash scripts/install-brain-web-bridge.sh [--start]
"""

import argparse
import asyncio
import fcntl
import hashlib
import ipaddress
import json
import logging
import os
import re
import secrets
import signal
import socket
import ssl
import sys
import time
import zlib
from dataclasses import dataclass, field, fields
from pathlib import Path
from urllib.parse import urlsplit

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    # Appended, not prepended: under `python3 -I` the script's own directory is
    # not on sys.path at all, and a file in scripts/ must never shadow stdlib.
    sys.path.append(str(_HERE))
try:  # which backends exist - a broken registry must never stop the bridge
    import retro_brain_backends as backends
    _BACKENDS_IMPORT_ERROR = ""
except Exception as _e:  # noqa: BLE001
    backends = None
    _BACKENDS_IMPORT_ERROR = f"{type(_e).__name__}: {_e}"

VERSION = "1.0.0"
log = logging.getLogger("retro_brain_web_bridge")

DEFAULT_SITE = "https://retrogamecrew.com"
TOKEN_ENV = "LANPARTY_BRAIN_BRIDGE_TOKEN"
DEFAULT_SECRETS_FILE = Path.home() / ".reusable-agents" / "secrets.env"
MIN_TOKEN_LEN = 32                  # the site turns the feature off below this

# What the site accepts (lanparty src/brain.ts). A poll that breaks any of these
# is refused whole with a 400, so the bridge never sends one that could.
SITE_ID_RE = re.compile(r"[a-z0-9:._/-]{1,80}")
SITE_BACKEND_RE = re.compile(r"[a-z0-9:._/-]{0,80}")
SITE_KIND_RE = re.compile(r"[a-z0-9_-]{1,20}")
SITE_GROUP_RE = re.compile(r"[a-z0-9_-]{1,40}")
SITE_MAX_BACKENDS = 40
SITE_MAX_LABEL = 80
SITE_MAX_GROUP_LABEL = 40
SITE_MAX_MODEL = 80
SITE_MAX_POLL_WAIT = 25
MAX_REPLY = 100_000                 # characters (code points) the site keeps
MAX_STATUS = 400
CUT_NOTE = "\n\n[... the reply was cut here: the site keeps at most 100000 characters]"
CLAUDE_ROW = {"id": "claude", "label": "Claude", "kind": "claude"}

# What the admin reads when something other than the brain ends a reply.
BRAIN_DOWN = "The fleet brain service is not running on the host."
BRAIN_TOO_OLD = ("The fleet brain on the host is too old for web chats, so this message was not "
                 "given to it: restart retro-chat-brain.")
BRAIN_STOPPED = ("The fleet brain service stopped while it was working on this, and it is "
                 "not running on the host now.")
NO_ANSWER = ("The fleet brain did not answer this message: the host rejected or lost it. "
             "Send it again.")
HOST_RESTARTED = ("The host computer restarted while the fleet brain was working on this. "
                  "It was not re-run; send it again if you still need it.")
LOST_BEFORE_BRAIN = ("The bridge restarted before it handed this message to the fleet brain. "
                     "Send it again.")
SETTINGS_CHANGED = ("The bridge's settings changed while the fleet brain was working on this, "
                    "so its answer could not be collected. Send it again.")
TOO_LONG = "The fleet brain did not finish within two hours, so the bridge stopped waiting."
BAD_JOB = "The bridge could not read this message from the site, so it was not run."
BRIDGE_ERROR = "The bridge on the host hit an internal error while forwarding this answer."
HANDED = "Handed to the fleet brain on the host"
INTERRUPTED_LINE = "Interrupted: the fleet brain restarted before it finished."
TIMEOUT_LINE = "Stopped: the fleet brain's time limit for one message was reached."

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


# ---------------------------------------------------------------------------
# small text helpers
# ---------------------------------------------------------------------------

def one_line(value):
    """Control characters -> spaces, whitespace runs collapsed (the site's lineOf)."""
    return " ".join(_CONTROL_RE.sub(" ", str(value if value is not None else "")).split())


def cut_utf16(text, limit):
    """At most `limit` UTF-16 code units, never splitting a character: the site
    measures labels with JavaScript's String.length, where an emoji counts 2."""
    out, used = [], 0
    for ch in text:
        n = 2 if ord(ch) > 0xFFFF else 1
        if used + n > limit:
            break
        out.append(ch)
        used += n
    return "".join(out)


def clean_text(text):
    """Text safe to put in JSON for Postgres: no NUL, no lone surrogate (a lone
    one cannot be encoded as UTF-8 at all)."""
    text = str(text).replace("\x00", "")
    if _SURROGATE_RE.search(text):
        text = text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return text


def status_line(text):
    return one_line(clean_text(text))[:MAX_STATUS]


def bracket(text):
    return f"[{text}]"


# ---------------------------------------------------------------------------
# the token - read like the deploy kit reads it, never printed
# ---------------------------------------------------------------------------

_ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def parse_env_value(raw):
    """A KEY=value line's value, with the quoting a POSIX shell applies.

    The same rules as the deploy kit's parser (lanparty
    vendor/affiliate-kit/deploy/lib/deploytool.py parse_env_value), because the
    kit uploads THAT reading of secrets.env to the site: a bridge that kept the
    quotes would send a token the site has never seen, and 20 of those shut
    this address out. Errors never contain the value."""
    buf = []
    i, n = 0, len(raw)
    if raw.startswith("#"):
        return ""
    while i < n:
        c = raw[i]
        if c == "'":
            j = raw.find("'", i + 1)
            if j < 0:
                raise ValueError("unterminated single quote")
            buf.append(raw[i + 1:j])
            i = j + 1
        elif c == '"':
            i += 1
            while True:
                if i >= n:
                    raise ValueError("unterminated double quote")
                c = raw[i]
                if c == '"':
                    i += 1
                    break
                if c == "\\" and i + 1 < n and raw[i + 1] in '"\\$`':
                    buf.append(raw[i + 1])
                    i += 2
                    continue
                if c in "$`":
                    raise ValueError("expansion inside double quotes")
                buf.append(c)
                i += 1
        elif c.isspace():
            rest = raw[i:].strip()
            if rest and not rest.startswith("#"):
                raise ValueError("unquoted whitespace inside the value")
            break
        elif c == "\\":
            if i + 1 >= n:
                raise ValueError("trailing backslash")
            buf.append(raw[i + 1])
            i += 2
        elif c in "$`":
            raise ValueError("expansion ($ or backquote)")
        elif c in ";&|<>()":
            raise ValueError("shell metacharacter in an unquoted value")
        else:
            buf.append(c)
            i += 1
    return "".join(buf)


def read_env_file_value(path, key):
    """KEY's value in a shell-style env file (later assignments win), or None.
    Lines for other keys are never parsed, so an odd line elsewhere is harmless."""
    value = None
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.rstrip("\r")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = _ENV_LINE.match(line)
        if not m or m.group(1) != key:
            continue
        try:
            value = parse_env_value(m.group(2))
        except ValueError as e:
            raise ValueError(f"line {lineno} ({key}): {e}") from None
    return value


def token_problem(token):
    """Why a token cannot be used (never quoting it), or None."""
    if len(token) < MIN_TOKEN_LEN:
        return f"it is shorter than {MIN_TOKEN_LEN} characters, so the site keeps the feature off"
    if any(not (0x21 <= ord(ch) <= 0x7E) for ch in token):
        return "it contains spaces or characters that cannot go in an HTTP header"
    return None


class _Redactor(logging.Filter):
    """Belt and braces: whatever a log line says, the token never reaches the journal."""

    def __init__(self):
        super().__init__()
        self.secrets = set()

    def filter(self, record):
        if self.secrets:
            try:
                msg = record.getMessage()
            except Exception:  # noqa: BLE001
                return True
            red = msg
            for s in self.secrets:
                red = red.replace(s, "[redacted]")
            if red != msg:
                record.msg, record.args = red, ()
        return True


REDACTOR = _Redactor()
log.addFilter(REDACTOR)


class TokenSource:
    """The bearer token: LANPARTY_BRAIN_BRIDGE_TOKEN from the environment, else
    from the secrets file (re-read now and then, so a token added or rotated
    there is picked up without a restart)."""

    def __init__(self, env=None, secrets_file=None, recheck_s=30.0):
        self.env = dict(os.environ if env is None else env)
        override = (self.env.get("BRAIN_BRIDGE_SECRETS_FILE") or "").strip()
        self.secrets_file = Path(secrets_file or override or DEFAULT_SECRETS_FILE).expanduser()
        self.recheck_s = recheck_s
        self._token, self._problem, self._where = None, "not read yet", ""
        self._read_at = None

    @property
    def where(self):
        return self._where

    def get(self, force=False):
        """-> (token or None, problem or None). Never raises."""
        now = time.monotonic()
        if not force and self._read_at is not None and now - self._read_at < self.recheck_s:
            return self._token, self._problem
        self._read_at = now
        token, where = (self.env.get(TOKEN_ENV) or "").strip(), f"${TOKEN_ENV}"
        if not token:
            where = str(self.secrets_file)
            try:
                token = (read_env_file_value(self.secrets_file, TOKEN_ENV) or "").strip()
            except FileNotFoundError:
                token = ""
            except (OSError, ValueError) as e:
                self._set(None, f"cannot read {TOKEN_ENV} from {where}: {e}", where)
                return self._token, self._problem
        if not token:
            self._set(None, f"no {TOKEN_ENV} in the environment or in {self.secrets_file}", "")
            return self._token, self._problem
        problem = token_problem(token)
        if problem:
            self._set(None, f"the token in {where} is not usable: {problem}", where)
        else:
            REDACTOR.secrets.add(token)
            self._set(token, None, where)
        return self._token, self._problem

    def _set(self, token, problem, where):
        self._token, self._problem, self._where = token, problem, where


# ---------------------------------------------------------------------------
# settings
# ---------------------------------------------------------------------------

class ConfigError(ValueError):
    pass


def _is_loopback(host):
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def parse_site_url(url, allow_http=False):
    """-> (scheme, host, port, base_path, display). Refuses anything the token
    must not be sent to: credentials in the URL, a query, and plain http to
    anything but loopback (unless explicitly allowed)."""
    try:
        u = urlsplit((url or "").strip())
        port = u.port
    except ValueError as e:
        raise ConfigError(f"LANPARTY_URL is not a valid URL ({e})") from None
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ConfigError("LANPARTY_URL must look like https://retrogamecrew.com")
    if u.username or u.password:
        raise ConfigError("LANPARTY_URL must not carry credentials")
    if not u.hostname.isascii():
        raise ConfigError("LANPARTY_URL's host must be ASCII (use its punycode form)")
    if u.query or u.fragment:
        raise ConfigError("LANPARTY_URL must not have a query or fragment")
    if u.scheme == "http" and not allow_http and not _is_loopback(u.hostname):
        raise ConfigError(f"refusing to send the bridge token over plain http to {u.hostname} "
                          "(use https, or set BRAIN_BRIDGE_ALLOW_HTTP=1 for a LAN test site)")
    https = u.scheme == "https"
    port = port or (443 if https else 80)
    base = u.path.rstrip("/")
    default_port = (https and port == 443) or (not https and port == 80)
    netloc = u.hostname if ":" not in u.hostname else f"[{u.hostname}]"
    if not default_port:
        netloc += f":{port}"
    return u.scheme, u.hostname, port, base, f"{u.scheme}://{netloc}{base}"


@dataclass
class Settings:
    site_url: str = DEFAULT_SITE
    root: Path = Path("/tmp/retro-chat")
    max_jobs: int = 2
    state_dir: Path = Path.home() / ".retro-fleet" / "brain-web-bridge"
    status_file: Path = None              # default: root / web-bridge.status.json
    allow_http: bool = False
    # timings (seconds) - the tests shrink them
    poll_wait_s: int = SITE_MAX_POLL_WAIT
    poll_slack_s: float = 15.0
    request_timeout_s: float = 20.0
    first_post_timeout_s: float = 10.0
    scan_interval_s: float = 0.25
    post_min_interval_s: float = 1.5
    keepalive_s: float = 30.0             # the site wants one at least every 45 s
    done_quiet_s: float = 2.0
    heartbeat_stale_s: float = 120.0
    # above the brain's own 2 h prompt cap (RETRO_BRAIN_PROMPT_TIMEOUT=7200), so
    # the brain stops a runaway prompt and says so before the bridge gives up
    job_hard_cap_s: float = 7800.0
    discard_horizon_s: float = 8700.0
    idle_poll_s: float = 20.0
    backends_refresh_s: float = 30.0
    status_write_s: float = 5.0
    final_post_deadline_s: float = 900.0
    persist_interval_s: float = 1.0
    backoff_min_s: float = 1.0
    backoff_max_s: float = 30.0
    auth_backoff_min_s: float = 60.0
    auth_backoff_max_s: float = 300.0
    token_recheck_s: float = 30.0
    min_poll_gap_s: float = 1.0
    probe_backends: bool = True

    def __post_init__(self):
        self.root = Path(self.root)
        self.state_dir = Path(self.state_dir)
        self.status_file = Path(self.status_file) if self.status_file else \
            self.root / "web-bridge.status.json"
        self.poll_wait_s = max(0, min(SITE_MAX_POLL_WAIT, int(self.poll_wait_s)))
        self.max_jobs = max(0, min(20, int(self.max_jobs)))


def settings_from_env(env=None):
    env = os.environ if env is None else env

    def num(name, default, lo, hi):
        raw = (env.get(name) or "").strip()
        if not raw:
            return default
        try:
            v = int(raw)
        except ValueError:
            raise ConfigError(f"{name} must be a whole number") from None
        if not lo <= v <= hi:
            raise ConfigError(f"{name} must be between {lo} and {hi}")
        return v

    root = Path((env.get("RETRO_CHAT_ROOT") or "/tmp/retro-chat").strip())
    state = (env.get("BRAIN_BRIDGE_STATE_DIR") or "").strip()
    status = (env.get("BRAIN_BRIDGE_STATUS_FILE") or "").strip()
    s = Settings(
        site_url=(env.get("LANPARTY_URL") or DEFAULT_SITE).strip() or DEFAULT_SITE,
        root=root,
        max_jobs=num("MAX_JOBS", 2, 0, 20),
        state_dir=Path(state).expanduser() if state else Settings.state_dir,
        status_file=Path(status).expanduser() if status else None,
        allow_http=(env.get("BRAIN_BRIDGE_ALLOW_HTTP") or "").strip() == "1",
    )
    parse_site_url(s.site_url, s.allow_http)       # fail fast on a bad URL
    return s


# ---------------------------------------------------------------------------
# a small HTTP/1.1 client on asyncio streams (stdlib only, cancellable)
# ---------------------------------------------------------------------------

class NetError(Exception):
    """The request never produced an HTTP status (connect, TLS, timeout, framing)."""


class NoToken(NetError):
    """No usable token: nothing was sent (a request without one counts against
    this address at the site)."""


MAX_RESPONSE = 4 * 1024 * 1024
_SSL_CTX = None


def _ssl_context():
    global _SSL_CTX
    if _SSL_CTX is None:
        _SSL_CTX = ssl.create_default_context()
    return _SSL_CTX


async def _read_chunked(reader, limit):
    out = bytearray()
    while True:
        line = await reader.readuntil(b"\r\n")
        try:
            size = int(line.split(b";", 1)[0].strip(), 16)
        except ValueError:
            raise NetError("bad chunk size in the response") from None
        if size == 0:
            while True:                       # trailers, up to the blank line
                if await reader.readuntil(b"\r\n") == b"\r\n":
                    return bytes(out)
        if len(out) + size > limit:
            raise NetError("the response is too large")
        out += await reader.readexactly(size)
        await reader.readexactly(2)


async def _read_to_eof(reader, limit):
    out = bytearray()
    while True:
        part = await reader.read(65536)
        if not part:
            return bytes(out)
        out += part
        if len(out) > limit:
            raise NetError("the response is too large")


def _decode_body(body, encoding):
    encoding = (encoding or "identity").strip().lower()
    if encoding in ("", "identity"):
        return body
    try:
        if encoding == "gzip":
            return zlib.decompress(body, 16 + zlib.MAX_WBITS)
        if encoding == "deflate":
            try:
                return zlib.decompress(body)
            except zlib.error:
                return zlib.decompress(body, -zlib.MAX_WBITS)
    except zlib.error as e:
        raise NetError(f"cannot decode a {encoding} response ({e})") from None
    raise NetError(f"the response uses an unknown encoding {encoding!r}")


async def http_post_json(site, path, payload, token, timeout):
    """POST JSON to the site -> (status, parsed JSON body or None).

    Raises NetError when no HTTP status came back. Redirects are NOT followed:
    the bearer token is never sent anywhere the operator did not configure."""
    scheme, host, port, base, _ = site
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
    netloc = host if ":" not in host else f"[{host}]"
    if (scheme == "https" and port != 443) or (scheme == "http" and port != 80):
        netloc += f":{port}"
    head = (f"POST {base}{path} HTTP/1.1\r\n"
            f"Host: {netloc}\r\n"
            f"User-Agent: retro-brain-web-bridge/{VERSION}\r\n"
            f"Authorization: Bearer {token}\r\n"
            "Content-Type: application/json\r\n"
            "Accept: application/json\r\n"
            "Accept-Encoding: identity\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n").encode("latin-1")
    writer = None
    try:
        async with asyncio.timeout(timeout):
            kw = {}
            if scheme == "https":
                kw = {"ssl": _ssl_context(), "server_hostname": host}
            reader, writer = await asyncio.open_connection(
                host, port, happy_eyeballs_delay=0.25, limit=256 * 1024, **kw)
            writer.write(head + body)
            await writer.drain()
            raw = await reader.readuntil(b"\r\n\r\n")
            lines = raw.decode("latin-1").split("\r\n")
            parts = lines[0].split(" ", 2)
            if len(parts) < 2 or not parts[0].startswith("HTTP/") or not parts[1].isdigit():
                raise NetError("the site did not answer with HTTP")
            status = int(parts[1])
            headers = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            if status in (204, 304) or 100 <= status < 200:
                data = b""
            elif "chunked" in headers.get("transfer-encoding", "").lower():
                data = await _read_chunked(reader, MAX_RESPONSE)
            elif "content-length" in headers:
                try:
                    n = int(headers["content-length"])
                except ValueError:
                    raise NetError("bad Content-Length in the response") from None
                if n < 0 or n > MAX_RESPONSE:
                    raise NetError("the response is too large")
                data = await reader.readexactly(n)
            else:
                data = await _read_to_eof(reader, MAX_RESPONSE)
            data = _decode_body(data, headers.get("content-encoding"))
    except TimeoutError:
        raise NetError(f"no answer within {timeout:.0f} s") from None
    except (OSError, ssl.SSLError, asyncio.IncompleteReadError, asyncio.LimitOverrunError,
            UnicodeError) as e:
        raise NetError(f"{type(e).__name__}: {e}"[:200]) from None
    finally:
        if writer is not None:
            writer.close()
            try:
                async with asyncio.timeout(2):
                    await writer.wait_closed()
            except BaseException as e:  # noqa: BLE001 - a lingering TLS close is not our problem
                if isinstance(e, asyncio.CancelledError) and asyncio.current_task().cancelling():
                    raise
    parsed = None
    if data:
        try:
            parsed = json.loads(data.decode("utf-8", "replace"))
        except ValueError:
            parsed = None
    return status, parsed


def site_error_code(data):
    """The site's {error, message} as a short, safe phrase for a log line."""
    if not isinstance(data, dict):
        return ""
    err = one_line(data.get("error") or "")[:40]
    msg = one_line(data.get("message") or "")[:160]
    return f"{err}: {msg}" if err and msg else (err or msg)


# ---------------------------------------------------------------------------
# backends the site may offer (the shared registry)
# ---------------------------------------------------------------------------

def _site_line(value, limit):
    """One line of text the site's lineOf() accepts as it is: no control
    characters, no lone surrogate, whitespace runs collapsed, at most `limit`
    UTF-16 units (its own normalisation can only shorten it further). '' when
    `value` is not text."""
    if not isinstance(value, str):
        return ""
    text = one_line(clean_text(value))
    if len(text) > limit // 2 and len(text.encode("utf-16-le")) // 2 > limit:
        text = cut_utf16(text, limit - 1).rstrip() + "\u2026"
    return text.strip()


def _site_group(row):
    """The row's group key as the site keys it (its group, else its id)."""
    return row.get("group") or row["id"]


def _trim_rows(out, default_id, limit):
    """At most `limit` rows, taken from the END of the biggest group first (an auto
    entry's long model list), never a group's last row and never the default -
    a blunt cut at `limit` could drop Claude, listed last, entirely."""
    dropped = 0
    while len(out) > limit:
        sizes = {}
        for r in out:
            sizes[_site_group(r)] = sizes.get(_site_group(r), 0) + 1
        victim = None
        for g in sorted(sizes, key=lambda g: -sizes[g]):
            if sizes[g] < 2:
                break
            idx = [i for i, r in enumerate(out) if _site_group(r) == g and r["id"] != default_id]
            if idx:
                victim = idx[-1]
                break
        if victim is None:                 # every group is one row: the last that is not the default
            idx = [i for i, r in enumerate(out) if r["id"] != default_id]
            victim = idx[-1]
        del out[victim]
        dropped += 1
    if dropped:
        log.warning("%d backend row(s) left out: the site shows at most %d", dropped, limit)
    return out


def site_backends(rows, default_id):
    """The poll's {backends, defaultBackend}, sanitized to exactly what the site
    accepts (src/brain.ts backendsOf - it refuses the WHOLE poll for one bad row):
    id 1-80 of [a-z0-9:._/-], kind 1-20 of [a-z0-9_-], label one line <= 80 UTF-16
    units; group [a-z0-9_-]{1,40} (default: the id, when it fits - otherwise none,
    which the site reads as the same thing); groupLabel one line <= 40 (default:
    the label); model one line <= 80 (display only); available a real boolean
    (from `reachable`; absent when unknown). A row whose id or kind cannot be sent
    is left out. Rows come grouped, groups in first-appearance order, at most 40."""
    out, seen = [], set()
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        bid, kind = r.get("id"), r.get("kind")
        if not (isinstance(bid, str) and SITE_ID_RE.fullmatch(bid)
                and isinstance(kind, str) and SITE_KIND_RE.fullmatch(kind)):
            log.warning("backend %r cannot be offered to the site (id or kind)",
                        bid if isinstance(bid, str) and len(bid) <= 100 else type(bid).__name__)
            continue
        if bid in seen:
            continue
        seen.add(bid)
        label = _site_line(r.get("label"), SITE_MAX_LABEL) or bid
        row = {"id": bid, "label": label, "kind": kind}
        group = r.get("group")
        if not (isinstance(group, str) and SITE_GROUP_RE.fullmatch(group)):
            group = bid if SITE_GROUP_RE.fullmatch(bid) else None
        if group is not None:
            row["group"] = group
        group_label = (_site_line(r.get("groupLabel"), SITE_MAX_GROUP_LABEL)
                       or _site_line(label, SITE_MAX_GROUP_LABEL))
        if group_label:
            row["groupLabel"] = group_label
        model = _site_line(r.get("model"), SITE_MAX_MODEL)
        if model:
            row["model"] = model
        available = r.get("available", r.get("reachable"))
        if isinstance(available, bool):
            row["available"] = available
        out.append(row)
    if not out:
        out = [dict(CLAUDE_ROW)]
    first = {}
    for i, row in enumerate(out):
        first.setdefault(_site_group(row), i)
    out.sort(key=lambda row: first[_site_group(row)])      # stable: a group's rows keep their order
    ids = [b["id"] for b in out]
    default = default_id if default_id in ids else ids[0]
    out = _trim_rows(out, default, SITE_MAX_BACKENDS)
    return out, default


_DEFAULT_REGISTRY = object()


class BackendsView:
    """What the poll advertises, refreshed in the background (the registry
    caches reachability - and an auto entry's model list - per server for 60 s;
    a probe costs at most ~3 s, plus ~2 s of /api/show the first time a model is
    seen). registry=None means none at all: Claude only."""

    def __init__(self, registry=_DEFAULT_REGISTRY, probe=True, env=None):
        self.probe = probe
        self.registry = registry
        if registry is _DEFAULT_REGISTRY:
            self.registry = backends.Registry(env=env) if backends is not None else None
        self.rows, self.default_id = [dict(CLAUDE_ROW)], "claude"
        self.cfg = None
        self._warned = None

    def _config(self):
        if self.registry is None:
            return None
        return self.registry.current()

    async def refresh(self):
        try:
            cfg = self._config()
            if cfg is None:
                self._warn_once(f"the backend registry cannot load ({_BACKENDS_IMPORT_ERROR}); "
                                "advertising Claude only")
                self.rows, self.default_id = [dict(CLAUDE_ROW)], "claude"
                return
            self.cfg = cfg
            raw = await backends.describe_for_site_async(cfg, probe=self.probe)
            self.rows, self.default_id = site_backends(raw, cfg.default_id)
        except Exception as e:  # noqa: BLE001 - keep the last good list
            self._warn_once(f"backend list refresh failed ({type(e).__name__}: {e}); "
                            "keeping the last one")

    def _warn_once(self, msg):
        if msg != self._warned:
            self._warned = msg
            log.warning(msg)

    def effective(self, requested):
        """The backend that will answer a chat asking for `requested` - the first
        label the reply gets. The brain's note relabels it whenever ANOTHER backend
        answers (the fallback, or the default for a model that is not configured)
        and says nothing when the requested one does - so a guess of the default
        here would stand on a reply the requested model gave.

        An id naming an auto entry - one of its models, or its placeholder - is
        therefore its own label whenever its SHAPE could be one of the entry's
        rows, whatever this view holds: the bridge is another process with its
        own cache, which may still say the RTX 5090 is down a minute after the
        operator started it while the brain sees it up and answers (2026-12-01
        review), or may predate a model pulled since. Nothing here reads a model
        list or the network (this runs on the event loop)."""
        want = requested.strip() if isinstance(requested, str) else ""
        ids = [r["id"] for r in self.rows]
        try:
            cfg = self._config()
            if cfg is not None:
                if want and cfg.get(want) is None:
                    names_auto = getattr(cfg, "names_auto", None)
                    if want in ids or (names_auto is not None and names_auto(want)):
                        return want
                return cfg.select(want).id
        except Exception:  # noqa: BLE001
            pass
        return want if want in ids else self.default_id


# ---------------------------------------------------------------------------
# small persistent state
# ---------------------------------------------------------------------------

def write_json_atomic(path, obj, mode=0o600):
    """Write a file so no reader ever sees half of it (tmp + fsync + rename).
    The temp name ends in .tmp<pid>, so it never matches a *.json glob."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp{os.getpid()}")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def boot_id():
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def proc_starttime(pid):
    """A process's start time (/proc/<pid>/stat field 22, in clock ticks since
    boot), or None when it is not running. With the pid it names ONE process:
    a recycled pid has a different start time. retro_chat_brain.py records its
    own in processor.features.json the same way."""
    try:
        raw = Path(f"/proc/{pid}/stat").read_bytes()
        return int(raw.rsplit(b")", 1)[1].split()[19])
    except (OSError, IndexError, ValueError):
        return None


def proc_runs_brain(pid):
    """True when /proc/<pid>/cmdline names retro_chat_brain.py."""
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return False
    return any(os.path.basename(a.decode("utf-8", "replace")) == "retro_chat_brain.py"
               for a in raw.split(b"\x00") if a)


def token_fingerprint(token):
    """Which token a request carried, for comparing - never the token itself."""
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()[:16] if token else ""


class ChatKeys:
    """Which brain key a site chat uses: web-<chatId>, or web-<chatId>_<n> when the
    site's ids started again.

    The brain resumes a key's conversation forever (Claude sessions, local-model
    history). If the site's tables were ever recreated, a NEW chat would get an
    old chat's id - and with it someone else's conversation. The site marks
    the first message of a chat newChat; a newChat for an id this bridge has
    seen before is that collision, and gets a fresh key - ALWAYS, even when
    the first message id repeats too (2026-11-30 review): a reset restarts
    both identity sequences, so the first chat after one is chat 1 / message 1
    exactly like the old database's first chat. Nothing legitimate sends
    newChat twice for one id: accept() refuses an in-flight replyId again, and
    the site re-sends a job only when the bridge never received it."""

    MAX_ENTRIES = 20000

    def __init__(self, path):
        self.path = Path(path)
        self.map = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("chats"), dict):
                self.map = {str(k): v for k, v in raw["chats"].items() if isinstance(v, dict)}
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            log.error("chat key map %s is unreadable (%s); starting a new one", self.path, e)

    def key_for(self, chat_id, msg_id, new_chat):
        k = str(chat_id)
        ent = self.map.get(k)
        if ent is not None and (not isinstance(ent.get("gen", 0), int)
                                or isinstance(ent.get("gen", 0), bool) or ent.get("gen", 0) < 0):
            log.error("chat key map entry for chat %s is damaged; starting it again", chat_id)
            ent = None
        gen = ent.get("gen", 0) if ent else 0
        if new_chat:
            if ent is None:
                ent = {"first": msg_id, "gen": 0}
            else:
                gen += 1
                log.warning("chat %s is new on the site, but the bridge has seen that id before: "
                            "starting a fresh brain conversation (generation %d)", chat_id, gen)
                ent = {"first": msg_id, "gen": gen}
        elif ent is None:
            ent = {"first": None, "gen": 0}
        ent["seen"] = int(time.time())
        self.map[k] = ent
        if len(self.map) > self.MAX_ENTRIES:
            for old in sorted(self.map, key=lambda x: self.map[x].get("seen", 0))[
                    :len(self.map) - self.MAX_ENTRIES]:
                del self.map[old]
        try:
            write_json_atomic(self.path, {"version": 1, "chats": self.map})
        except OSError as e:
            log.error("cannot save the chat key map %s (%s)", self.path, e)
        gen = int(ent.get("gen", 0))
        return f"web-{chat_id}" if gen == 0 else f"web-{chat_id}_{gen}"


# ---------------------------------------------------------------------------
# jobs
# ---------------------------------------------------------------------------

class BadJob(ValueError):
    def __init__(self, reason, reply_id=None):
        super().__init__(reason)
        self.reply_id = reply_id


_MAX_ID = 10 ** 18                 # the site's ids are identity bigints, far below this


def _pos_int(v):
    """A positive whole number below 10^18 (it ends up in file names), or None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    elif isinstance(v, str) and v.isdigit() and len(v) <= 18:
        v = int(v)
    if isinstance(v, int) and 0 < v < _MAX_ID:
        return v
    return None


# Fields kept in jobs.json; everything else on a Job is runtime-only. The prompt
# and the admin's details are NOT kept: once the inbox file is written the
# bridge has no further use for them.
_PERSISTED = ("reply_id", "chat_id", "seq", "key", "prompt_chars", "backend_req",
              "backend_eff", "admin_id", "new_chat", "claimed_at", "phase", "started",
              "inbox_written", "content", "truncated", "max_tag", "named_tags", "flags",
              "chunks", "status", "final_state", "final_content", "final_status",
              "discard_after", "posts")


@dataclass
class Job:
    reply_id: int
    chat_id: int
    seq: int
    key: str = ""
    prompt: str = ""
    prompt_chars: int = 0
    backend_req: str = ""
    backend_eff: str = ""
    admin: dict = field(default_factory=dict)
    admin_id: str = ""
    new_chat: bool = False
    claimed_at: float = 0.0
    # new -> active -> finishing -> (discarding) -> done ; or dropped
    phase: str = "new"
    started: bool = False
    inbox_written: bool = False
    content: str = ""
    truncated: bool = False
    max_tag: int = -1                 # highest numbered chunk taken
    named_tags: list = field(default_factory=list)   # named chunks taken (interrupted, timeout)
    flags: list = field(default_factory=list)        # how the brain ended it: interrupted, timeout
    chunks: int = 0
    status: str = ""
    final_state: str = ""
    final_content: str = ""
    final_status: str = ""
    discard_after: bool = False       # after the last POST, keep deleting what the brain writes
    posts: int = 0
    # runtime only
    outcome: str = ""
    t0: float = 0.0
    last_chunk_at: float = 0.0
    gone_since: float = None
    status_seen: tuple = ()
    acked_content: str = None
    acked_status: str = None
    last_post_at: float = -1e9
    next_post_at: float = 0.0
    post_backoff: float = 0.0
    brain_busy: bool = True
    to_delete: list = field(default_factory=list)
    auth_hold: float = None           # monotonic time of a 404 that may be a refused token

    @property
    def inbox_name(self):
        return f"{self.key}-{self.seq}.json"

    def state(self):
        d = {k: getattr(self, k) for k in _PERSISTED}
        d["named_tags"] = sorted(set(self.named_tags))
        d["flags"] = sorted(set(self.flags))
        return d

    @classmethod
    def from_state(cls, d):
        """A saved job, every field type-checked (raises ValueError): the file is
        ours, but a hand edit or a half-written disk must not crash a job later."""
        if not isinstance(d, dict):
            raise ValueError("not an object")
        types = {f.name: type(f.default) if f.default is not None else None
                 for f in fields(cls) if f.name in _PERSISTED}
        kw = {}
        for name in _PERSISTED:
            if name not in d:
                continue
            v = d[name]
            if name in ("reply_id", "chat_id", "seq"):
                if _pos_int(v) is None and not (name != "reply_id" and v == 0):
                    raise ValueError(f"{name} is not an id")
                kw[name] = int(v)
            elif name in ("named_tags", "flags"):
                if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                    raise ValueError(f"{name} is not a list of names")
                kw[name] = list(v)
            elif name == "claimed_at":
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    raise ValueError("claimed_at is not a time")
                kw[name] = float(v)
            else:
                want = types.get(name)
                if want in (int, float, bool, str) and (
                        type(v) is not want and not (want is float and type(v) is int)):
                    raise ValueError(f"{name} has the wrong type")
                kw[name] = v
        for name in ("reply_id", "chat_id", "seq"):
            if name not in kw:
                raise ValueError(f"{name} is missing")
        if kw.get("key") and not re.fullmatch(r"web-[A-Za-z0-9][A-Za-z0-9_-]{0,63}", kw["key"]):
            raise ValueError("key is not a web chat key")
        if kw.get("phase", "new") not in ("new", "active", "finishing", "discarding", "done",
                                          "dropped"):
            raise ValueError("unknown phase")
        return cls(**kw)

    def add_text(self, text):
        if self.truncated or not text:
            return
        room = MAX_REPLY - len(self.content)
        if len(text) <= room:
            self.content += text
            return
        keep = MAX_REPLY - len(CUT_NOTE)
        self.content = (self.content + text)[:keep] + CUT_NOTE
        self.truncated = True


def parse_job(raw):
    """A site job -> Job. Raises BadJob (with the reply id when it is readable,
    so the site can still be told)."""
    if not isinstance(raw, dict):
        raise BadJob("the job is not an object")
    reply_id = _pos_int(raw.get("replyId"))
    if reply_id is None:
        raise BadJob("replyId is not a positive whole number")
    chat_id = _pos_int(raw.get("chatId"))
    seq = _pos_int(raw.get("userMessageId"))
    if chat_id is None or seq is None:
        raise BadJob("chatId or userMessageId is not a positive whole number", reply_id)
    prompt = raw.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise BadJob("the prompt is missing", reply_id)
    backend = raw.get("backend")
    if backend is None:
        backend = ""
    if not isinstance(backend, str) or not SITE_BACKEND_RE.fullmatch(backend):
        log.warning("job reply=%s: unusable backend id - using the default", reply_id)
        backend = ""
    a = raw.get("admin") if isinstance(raw.get("admin"), dict) else {}
    admin = {"id": a.get("id") if isinstance(a.get("id"), (int, str)) and
             not isinstance(a.get("id"), bool) else "",
             "name": one_line(a.get("name") or "")[:80],
             "email": one_line(a.get("email") or "")[:120]}
    prompt = clean_text(prompt)
    return Job(reply_id=reply_id, chat_id=chat_id, seq=seq, prompt=prompt,
               prompt_chars=len(prompt), backend_req=backend, admin=admin,
               admin_id=str(admin["id"])[:20], new_chat=raw.get("newChat") is True,
               claimed_at=time.time())


def _tag_order(tag):
    """Chunk order: numbered chunks by number (-000000 is the backend note),
    then the brain's named notices (-interrupted, -timeout) by name."""
    return (0, int(tag), "") if tag.isdigit() else (1, 0, tag)


# ---------------------------------------------------------------------------
# the bridge
# ---------------------------------------------------------------------------

class Bridge:
    def __init__(self, settings=None, tokens=None, backends_view=None, keys=None):
        self.s = settings or Settings()
        self.site = parse_site_url(self.s.site_url, self.s.allow_http)
        self.tokens = tokens or TokenSource(recheck_s=self.s.token_recheck_s)
        self.backends = backends_view or BackendsView(probe=self.s.probe_backends)
        root = self.s.root
        self.inbox = root / "inbox"
        self.queued = self.inbox / "queued"
        self.processing = self.inbox / "processing"
        self.interrupted = root / "interrupted"
        self.outbox = root / "outbox"
        self.status_outbox = root / "status_outbox"
        self.heartbeat = root / "processor.heartbeat"
        self.features = root / "processor.features.json"
        self.jobs_file = self.s.state_dir / "jobs.json"
        self.keys = keys or ChatKeys(self.s.state_dir / "chats.json")
        self.bridge_id = cut_utf16(
            one_line(f"{socket.gethostname()}-{secrets.token_hex(4)}"), 80)
        self.jobs = {}
        self.tasks = {}
        self.counts = {"done": 0, "failed": 0, "dropped": 0, "lost": 0}
        self.started_at = time.time()
        self.site_state, self.site_detail = "starting", "not polled yet"
        self.site_ok_at = None
        self.last_error, self.last_error_at = None, None
        self._err_streak, self._err_logged_at = 0, -1e9
        self._persist_at = -1e9
        self._persist_dirty = False
        self._persist_ok = True
        self._persist_err_at = -1e9
        self._auth_ok = None                  # (token fingerprint, monotonic SEND time) of the
                                              # newest request answered 200/409
        self._brain_problem = None
        self._auth_backoff = self.s.auth_backoff_min_s
        self._stop = None
        self._slot = None
        self._bg = []

    # --- small helpers ------------------------------------------------------

    def heartbeat_age(self):
        try:
            return max(0.0, time.time() - self.heartbeat.stat().st_mtime)
        except OSError:
            return float("inf")

    def brain_alive(self):
        return self.heartbeat_age() <= self.s.heartbeat_stale_s

    def brain_web_problem(self):
        """Why the running brain cannot take a web chat, or None when it can.

        The heartbeat says only that SOME brain runs - a brain from before web
        chats touches it too, and it would take inbox/web-<chatId>-*.json like
        a retro PC's prompt: the retro-PC system prompt, its text folded to
        ASCII, the fleet tools aimed at a host named web-<chatId>, and the
        first 80 characters of the admin's prompt in its log (2026-11-30
        review). A web-aware brain declares itself at start-up in
        processor.features.json with its pid and that process's start time;
        the declaration counts only while that very process runs."""
        try:
            d = json.loads(self.features.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return f"no {self.features.name}: the running brain predates web chats"
        except (OSError, ValueError) as e:
            return f"{self.features.name} is unreadable ({type(e).__name__})"
        if not isinstance(d, dict) or d.get("web") != 1:
            return f"{self.features.name} does not declare web chats"
        pid = d.get("pid")
        if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
            return f"{self.features.name} names no brain process"
        start = d.get("starttime")
        if isinstance(start, int) and not isinstance(start, bool):
            if proc_starttime(pid) != start:
                return f"the brain that declared web chats (pid {pid}) is no longer running"
        elif not proc_runs_brain(pid):
            return f"pid {pid} from {self.features.name} is not a running retro_chat_brain.py"
        return None

    def _note_brain_problem(self, problem):
        if problem != self._brain_problem:
            self._brain_problem = problem
            if problem:
                log.error("refusing web chats: %s - restart retro-chat-brain on the web-aware "
                          "code", problem)
            else:
                log.info("the running brain takes web chats again")

    # --- is the token good? ------------------------------------------------------
    # The site answers 404 to a missing or wrong token, to a feature switched off,
    # to an address shut out after 20 wrong tokens AND to a reply that does not
    # exist. Only a 200 or a 409 (sent after the token check passed) proves the
    # token, so a reply's 404 is believed only once a request SENT after it, with
    # the same token, has been accepted. The send time is what counts: the site
    # checks the token as a request arrives, and a long poll sent before the
    # 404 may answer 200 after it without proving anything about the 404.

    def _auth_proven(self, fp, sent):
        if fp and (self._auth_ok is None or sent >= self._auth_ok[1]):
            self._auth_ok = (fp, sent)

    def _token_proven_since(self, since, fp=None):
        """Has a request with token `fp` (default: the current one) been accepted
        after the monotonic time `since`?"""
        if fp is None:
            token, _ = self.tokens.get()
            fp = token_fingerprint(token)
        ok = self._auth_ok
        return bool(fp) and ok is not None and ok[0] == fp and ok[1] > since

    async def _await_token_proof(self, job):
        """Wait, posting nothing, until a request proves the token after the job's
        404. -> True when proven; False when stopping or the job is too old."""
        while not self.stopping:
            if self._token_proven_since(job.auth_hold):
                return True
            if time.time() - job.claimed_at > self.s.discard_horizon_s:
                return False
            await self._sleep(max(self.s.scan_interval_s, 0.2))
        return False

    def capacity(self):
        holding = sum(1 for j in self.jobs.values() if self._holds_slot(j))
        return max(0, self.s.max_jobs - holding)

    @staticmethod
    def _holds_slot(job):
        if job.phase in ("new", "active"):
            return True
        return job.phase == "discarding" and job.brain_busy

    def _free_slot(self):
        if self._slot is not None:
            self._slot.set()

    async def _sleep(self, seconds):
        """Sleep, but wake at once on shutdown."""
        if self._stop is None:
            await asyncio.sleep(seconds)
            return
        try:
            async with asyncio.timeout(max(0.0, seconds)):
                await self._stop.wait()
        except TimeoutError:
            pass

    @property
    def stopping(self):
        return self._stop is not None and self._stop.is_set()

    def stop(self):
        if self._stop is not None:
            self._stop.set()

    def _site_ok(self):
        if self._err_streak:
            log.info("the site answers again (after %d failed request(s))", self._err_streak)
        self._err_streak = 0
        self.site_ok_at = time.time()
        if self.site_state != "ok":
            self.site_state, self.site_detail = "ok", "polling"
            self.write_status()

    def _site_error(self, state, detail):
        self._err_streak += 1
        self.last_error, self.last_error_at = detail, time.time()
        changed = (state, detail) != (self.site_state, self.site_detail)
        self.site_state, self.site_detail = state, detail
        now = time.monotonic()
        if changed or now - self._err_logged_at >= 60:
            self._err_logged_at = now
            log.warning("site %s: %s", self.site[4], detail)
        if changed:
            self.write_status()

    # --- status file (scripts/fleet/host-duties.py reads it) ---------------

    def status_payload(self):
        phases = {}
        for j in self.jobs.values():
            phases[j.phase] = phases.get(j.phase, 0) + 1
        hb = self.heartbeat_age()
        return {
            "pid": os.getpid(), "version": VERSION, "bridgeId": self.bridge_id,
            "site": self.site[4], "startedAt": self.started_at, "updatedAt": time.time(),
            "state": self.site_state, "detail": self.site_detail,
            "siteOkAt": self.site_ok_at, "lastError": self.last_error,
            "lastErrorAt": self.last_error_at, "maxJobs": self.s.max_jobs,
            "capacity": self.capacity(),
            "jobs": {"running": phases.get("new", 0) + phases.get("active", 0),
                     "finishing": phases.get("finishing", 0),
                     "discarding": phases.get("discarding", 0), **self.counts},
            "brainHeartbeatAgeS": None if hb == float("inf") else round(hb, 1),
            "brainWebProblem": self._brain_problem,
            "backends": [r["id"] for r in self.backends.rows],
            "offlineBackends": [r["id"] for r in self.backends.rows if r.get("available") is False],
            "defaultBackend": self.backends.default_id,
        }

    def write_status(self):
        try:
            write_json_atomic(self.s.status_file, self.status_payload(), mode=0o644)
        except OSError as e:
            log.debug("cannot write the status file %s (%s)", self.s.status_file, e)

    async def _status_loop(self):
        while not self.stopping:
            try:
                if self.brain_alive():         # a dead brain is BRAIN_DOWN's business
                    self._note_brain_problem(self.brain_web_problem())
                self.write_status()
            except Exception:  # noqa: BLE001
                log.exception("status file update failed")
            await self._sleep(self.s.status_write_s)

    async def _backends_loop(self):
        while not self.stopping:
            await self._sleep(self.s.backends_refresh_s)
            if not self.stopping:
                try:
                    await self.backends.refresh()
                except Exception:  # noqa: BLE001
                    log.exception("backend list refresh failed")

    # --- persistence ----------------------------------------------------------

    def persist(self, force=False):
        """Save every in-flight job, then delete the chunk files the save covers.
        -> True when the saved state is current (this save worked, or there was
        nothing new to save after one that did), False when the save failed.

        In that order, and the deletes only after a save that WORKED: a crash
        between the two leaves files the saved state already counts as consumed
        (skipped and deleted after a restart), never text that is neither in the
        state nor on disk. A failed save (a full disk, an unwritable state dir)
        keeps every queued delete for the next save that works (2026-11-30
        review: it used to delete them anyway, and a restart then posted an
        answer with its middle missing - over the fuller one the site had)."""
        now = time.monotonic()
        if not force and (not self._persist_dirty or now - self._persist_at < self.s.persist_interval_s):
            return self._persist_ok
        self._persist_at, self._persist_dirty = now, False
        live = [j for j in self.jobs.values() if j.phase not in ("done", "dropped")]
        try:
            if live:
                write_json_atomic(self.jobs_file, {"version": 1, "bootId": boot_id(),
                                                   "root": str(self.s.root), "savedAt": time.time(),
                                                   "jobs": [j.state() for j in live]})
            else:
                self.jobs_file.unlink(missing_ok=True)
        except OSError as e:
            self._persist_dirty = True        # try again at the next chance
            if self._persist_ok or now - self._persist_err_at >= 60:
                self._persist_err_at = now
                log.error("cannot save the bridge's jobs to %s (%s): the answer chunks it covers "
                          "are kept on disk until a save works", self.jobs_file, e)
            self._persist_ok = False
            return False
        if not self._persist_ok:
            log.info("the bridge's jobs are saved again (%s)", self.jobs_file)
        self._persist_ok = True
        for j in self.jobs.values():
            for p in j.to_delete:
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass
            j.to_delete.clear()
        return True

    def _dirty(self):
        self._persist_dirty = True

    def recover(self):
        """Pick up the jobs a previous run of the bridge left in flight.

        Never raises: this runs before the supervised loops, so an exception here
        ended the process - and under Restart=always that was a crash loop every
        5 s, a bridge that never polled, until someone fixed the file by hand."""
        try:
            raw = json.loads(self.jobs_file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("jobs", []), list):
                raise ValueError("it is not {\"jobs\": [...]}")
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as e:
            log.error("the bridge's job file %s is unreadable (%s); its jobs are lost "
                      "(the site times them out)", self.jobs_file, e)
            try:
                self.jobs_file.rename(self.jobs_file.with_name(self.jobs_file.name + ".broken"))
            except OSError:
                pass
            return []
        same_boot = not raw.get("bootId") or not boot_id() or raw.get("bootId") == boot_id()
        same_root = raw.get("root") == str(self.s.root)
        out = []
        for d in raw.get("jobs") or []:
            try:
                job = Job.from_state(d)
            except (TypeError, ValueError):
                log.error("dropping an unreadable saved job: %r", str(d)[:120])
                continue
            if job.reply_id in self.jobs or job.phase in ("done", "dropped"):
                continue
            job.t0 = time.monotonic()
            if job.phase == "discarding" and not same_boot:
                job.phase, job.outcome = "done", "dropped"    # its files died with the reboot
            elif job.phase in ("new", "active", "discarding"):
                if not same_boot:
                    self._set_final(job, "failed", HOST_RESTARTED, HOST_RESTARTED, discard=False)
                elif not same_root:
                    self._set_final(job, "failed", SETTINGS_CHANGED, SETTINGS_CHANGED,
                                    discard=False)
                elif job.phase == "new" and not job.inbox_written:
                    self._set_final(job, "failed", LOST_BEFORE_BRAIN, LOST_BEFORE_BRAIN,
                                    discard=False)
                elif job.phase == "new":
                    job.phase = "active"
            elif job.phase == "finishing" and not same_boot:
                job.discard_after = False
            job.post_backoff = self.s.backoff_min_s
            self.jobs[job.reply_id] = job
            out.append(job)
            log.info("job reply=%s chat=%s msg=%s: picked up again after a bridge restart (%s)",
                     job.reply_id, job.chat_id, job.seq, job.phase)
        self._dirty()
        return out

    # --- talking to the site ------------------------------------------------

    async def _request(self, path, payload, timeout):
        """-> (HTTP status, parsed body, fingerprint of the token it carried).
        A 200 or 409 is recorded as proof the token works (see _auth_proven)."""
        token, problem = self.tokens.get()
        if not token:
            raise NoToken(problem or "no token")
        sent = time.monotonic()
        code, data = await http_post_json(self.site, path, payload, token, timeout)
        fp = token_fingerprint(token)
        if code in (200, 409):
            self._auth_proven(fp, sent)
        return code, data, fp

    async def post_reply(self, job, state, content=None, status=None, timeout=None):
        """-> 'ok' | 'gone' | 'held' | 'retry' | 'bad'.

        'gone' = stop forwarding: a 409 (the site sends it only past the token
        check: the reply was cancelled, deleted or timed out), or a 404 for a job
        already held for one, with a token the site has accepted SINCE.
        'held' = a first 404: the site sends the same 404 for a refused token, a
        switched-off feature or a shut-out address as for a deleted reply - and
        a token rotated in secrets.env before the site's new revision is live
        did exactly that to every job in flight, which then dropped its answer
        (2026-11-30 review). A held job posts nothing more (each post would be
        one more miss towards the site's 20-per-15-minutes lockout) until a
        request proves the token, then tries once more."""
        body = {"state": state, "backend": job.backend_eff or ""}
        if content is not None:
            body["content"] = clean_text(content)
        if status is not None:
            body["statusLine"] = status_line(status)
        job.posts += 1
        try:
            code, data, fp = await self._request(f"/api/brain-bridge/replies/{job.reply_id}",
                                                 body, timeout or self.s.request_timeout_s)
        except NoToken as e:
            self._site_error("no_token", str(e))
            return "retry"
        except NetError as e:
            self._site_error("network", f"cannot reach the site: {e}")
            return "retry"
        if code == 200:
            self._site_ok()
            if job.auth_hold is not None:
                log.info("job reply=%s: the site accepts this reply's updates again", job.reply_id)
            job.auth_hold = None
            return "ok"
        if code == 409:
            log.info("job reply=%s: the site no longer wants this reply (%s %s)",
                     job.reply_id, code, site_error_code(data) or "")
            return "gone"
        if code == 404:
            if job.auth_hold is not None and self._token_proven_since(job.auth_hold, fp):
                log.info("job reply=%s: 404 again with a token the site accepts - the reply "
                         "or its chat is gone", job.reply_id)
                return "gone"
            job.auth_hold = time.monotonic()
            log.warning("job reply=%s: the site answered 404, which is also its answer to a "
                        "refused token - this reply posts nothing more until a request proves "
                        "the token", job.reply_id)
            self.tokens.get(force=True)        # a rotated token is picked up here
            return "held"
        if code == 429 or code >= 500:
            self._site_error("http", f"the site answered {code} {site_error_code(data)}".strip())
            return "retry"
        log.error("job reply=%s: the site refused an update with %s %s", job.reply_id, code,
                  site_error_code(data))
        return "bad"

    def poll_body(self, capacity):
        return {"bridgeId": self.bridge_id, "version": VERSION,
                "backends": self.backends.rows, "defaultBackend": self.backends.default_id,
                "capacity": capacity,
                "waitSeconds": self.s.poll_wait_s if capacity > 0 else 0}

    async def _poll_loop(self):
        """Poll for jobs until stopped. An unexpected error is logged and backed
        off from - a poll loop that died would leave a running service that
        never takes another job, with nothing saying so."""
        backoff = self.s.backoff_min_s
        while not self.stopping:
            try:
                backoff = await self._poll_once(backoff)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("poll loop error; carrying on")
                self.last_error, self.last_error_at = "bridge poll loop error", time.time()
                await self._sleep(backoff)
                backoff = min(backoff * 2, self.s.backoff_max_s)

    async def _poll_once(self, backoff):
        """One poll and what follows it. -> the next network-error backoff."""
        token, problem = self.tokens.get()
        if not token:                          # never send a request without it
            self._site_error("no_token", problem or "no token")
            await self._sleep(self.s.token_recheck_s)
            return backoff
        cap = self.capacity()
        t = time.monotonic()
        try:
            code, data, _ = await self._request("/api/brain-bridge/poll", self.poll_body(cap),
                                                self.s.poll_wait_s + self.s.poll_slack_s)
        except NetError as e:
            self._site_error("network", f"cannot reach the site: {e}")
            await self._sleep(backoff)
            return min(backoff * 2, self.s.backoff_max_s)
        if code == 200:
            self._site_ok()
            self._auth_backoff = self.s.auth_backoff_min_s
            job = data.get("job") if isinstance(data, dict) else None
            if job is not None:
                self.accept(job)
            elif cap == 0:
                await self._wait_for_slot(self.s.idle_poll_s)
            elif time.monotonic() - t < self.s.min_poll_gap_s:
                await self._sleep(self.s.min_poll_gap_s)   # a site that answers at once
            return self.s.backoff_min_s
        if code in (401, 403, 404):
            # The site shuts an address out after 20 wrong tokens in 15 minutes
            # (the right token too, then): minutes between tries, never seconds.
            self._site_error("refused", f"the site answered {code}: the bridge API is off "
                             "there, the token is wrong, or this address is shut out after "
                             "wrong tokens")
            self.tokens.get(force=True)        # a rotated token is picked up here
            wait = self._auth_backoff
            self._auth_backoff = min(wait * 2, self.s.auth_backoff_max_s)
            await self._sleep(wait)
            return backoff
        self._site_error("http", f"the site answered the poll with {code} "
                         f"{site_error_code(data)}".strip())
        await self._sleep(backoff)
        return min(backoff * 2, self.s.backoff_max_s)

    async def _wait_for_slot(self, timeout):
        self._slot.clear()
        if self.capacity() > 0:
            return
        waiter = asyncio.ensure_future(self._slot.wait())
        stopper = asyncio.ensure_future(self._stop.wait())
        try:
            await asyncio.wait({waiter, stopper}, timeout=timeout,
                               return_when=asyncio.FIRST_COMPLETED)
        finally:
            waiter.cancel()
            stopper.cancel()

    # --- jobs -----------------------------------------------------------------

    def accept(self, raw):
        try:
            job = parse_job(raw)
        except BadJob as e:
            log.warning("the site sent a job the bridge cannot read: %s", e)
            if e.reply_id is not None and e.reply_id not in self.jobs:
                job = Job(reply_id=e.reply_id, chat_id=0, seq=0, claimed_at=time.time())
                self._set_final(job, "failed", BAD_JOB, BAD_JOB, discard=False)
                self._start_task(job)
            return None
        if job.reply_id in self.jobs:
            log.warning("job reply=%s arrived twice; ignoring the second", job.reply_id)
            return None
        try:
            job.key = self.keys.key_for(job.chat_id, job.seq, job.new_chat)
        except Exception:  # noqa: BLE001 - the map is a refinement; the job must still run
            log.exception("job reply=%s: chat key map failed; using web-%s", job.reply_id,
                          job.chat_id)
            job.key = f"web-{job.chat_id}"
        job.backend_eff = self.backends.effective(job.backend_req)
        self._start_task(job)
        return job

    def _start_task(self, job):
        job.t0 = time.monotonic()
        job.post_backoff = self.s.backoff_min_s
        self.jobs[job.reply_id] = job
        self._dirty()
        self.tasks[job.reply_id] = asyncio.create_task(self._run_job(job),
                                                       name=f"job-{job.reply_id}")

    def _set_final(self, job, state, content_note, status, discard):
        """Move a job to 'finishing': what the last POST will say."""
        content = job.content
        if content_note:
            content = f"{content}\n\n{bracket(content_note)}" if content.strip() else content_note
        if not content.strip() and state == "failed":
            content = status or content       # a failed reply always says why
        job.final_state, job.final_content, job.final_status = state, content, status
        job.phase = "finishing"
        job.discard_after = discard
        self._dirty()

    async def _run_job(self, job):
        """new -> active -> finishing -> (discarding) -> done. A job the bridge
        stops in the middle of stays saved in jobs.json for the next run."""
        if job.post_backoff <= 0:
            job.post_backoff = self.s.backoff_min_s
        try:
            if job.phase == "new":
                await self._start(job)
            if job.phase == "active":
                await self._watch(job)
            if job.phase == "finishing":
                await self._finish(job)
            if job.phase == "discarding":
                await self._discard(job)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - one job's bug must not take the bridge down
            log.exception("job reply=%s: bridge error", job.reply_id)
            try:
                if job.phase in ("new", "active"):
                    self._set_final(job, "failed", BRIDGE_ERROR, BRIDGE_ERROR, discard=True)
                    await self._finish(job)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("job reply=%s: could not report the bridge error", job.reply_id)
            if not self.stopping and job.phase not in ("done", "dropped"):
                job.outcome = job.outcome or "lost"
                job.phase = "done"
        if job.phase in ("done", "dropped"):
            self._end(job)

    def _end(self, job):
        outcome = job.outcome or ("dropped" if job.phase == "dropped" else "lost")
        if job.phase != "dropped":
            job.phase = "done"
        self.counts[outcome if outcome in self.counts else "lost"] += 1
        self._cleanup_files(job, final=True)
        self.jobs.pop(job.reply_id, None)
        self.tasks.pop(job.reply_id, None)
        self._dirty()
        self.persist(force=True)
        self._free_slot()
        took = time.time() - job.claimed_at if job.claimed_at else 0.0
        log.info("job reply=%s chat=%s msg=%s key=%s backend=%s: %s after %.1fs "
                 "(prompt %d chars; answer %d chars in %d chunk(s); %d post(s))",
                 job.reply_id, job.chat_id, job.seq, job.key or "-", job.backend_eff or "-",
                 outcome, took, job.prompt_chars, len(str(job.final_content or job.content)),
                 job.chunks, job.posts)
        self.write_status()

    async def _start(self, job):
        """Check the brain, tell the site we have it, then hand it to the brain."""
        if not self.brain_alive():
            self._set_final(job, "failed", BRAIN_DOWN, BRAIN_DOWN, discard=False)
            return
        problem = self.brain_web_problem()
        self._note_brain_problem(problem)
        if problem:                            # an old brain: never give it the file
            self._set_final(job, "failed", BRAIN_TOO_OLD, BRAIN_TOO_OLD, discard=False)
            return
        waited = False
        while True:
            res = await self.post_reply(job, "working", "", HANDED,
                                        timeout=self.s.first_post_timeout_s)
            job.last_post_at = time.monotonic()
            if res != "held":
                break
            # A 404 that may be a refused token: the prompt stays with the bridge
            # (never written for the brain) until a request proves the token.
            waited = True
            if not await self._await_token_proof(job):
                if not self.stopping:          # waited past the horizon: the site long gave up
                    job.phase, job.outcome = "dropped", "lost"
                return                         # stopping: saved, inbox never written
        if res == "gone":                      # cancelled or deleted before it began
            job.phase, job.outcome = "dropped", "dropped"
            return
        if waited:                             # the brain may have changed meanwhile
            problem = None if self.brain_alive() else BRAIN_DOWN
            if problem is None and self.brain_web_problem():
                problem = BRAIN_TOO_OLD
            if problem:
                self._set_final(job, "failed", problem, problem, discard=False)
                return
        if res == "ok":
            job.acked_content, job.acked_status = "", status_line(HANDED)
        job.status = HANDED
        # Saved BEFORE the file exists: a crash in between then reads as "handed
        # over but never answered" (reported as such), never as a prompt the
        # brain runs while the bridge believes it never left.
        job.inbox_written = True
        self._dirty()
        self.persist(force=True)
        entry = {"host": job.key, "seq": job.seq, "prompt": job.prompt,
                 "timestamp": time.time(), "source": "web",
                 "admin": {"id": job.admin.get("id", ""), "name": job.admin.get("name", ""),
                           "email": job.admin.get("email", "")},
                 "backend": job.backend_req}
        try:
            self.inbox.mkdir(parents=True, exist_ok=True)
            write_json_atomic(self.inbox / job.inbox_name, entry)
        except OSError as e:
            log.error("job reply=%s: cannot write the brain's inbox file (%s)", job.reply_id, e)
            msg = "The bridge could not hand this message to the fleet brain on the host."
            self._set_final(job, "failed", msg, msg, discard=False)
            return
        job.prompt, job.admin = "", {}          # nothing else needs them; never saved
        job.phase = "active"
        self._dirty()

    # --- reading the brain's files ------------------------------------------

    def _where(self, job):
        """Where the job's inbox file is, checked in the order the brain moves it
        (inbox -> queued -> processing), so a file in motion is never missed."""
        name = job.inbox_name
        if (self.inbox / name).exists() or (self.queued / name).exists():
            return "pending"
        if (self.processing / name).exists():
            return "running"
        if (self.interrupted / name).exists():
            return "interrupted"
        return "gone"

    def _chunk_files(self, job):
        pat = re.compile(rf"{re.escape(job.key)}-{job.seq}-([A-Za-z0-9_]+)\.json")
        out = []
        try:
            with os.scandir(self.outbox) as it:
                for e in it:
                    m = pat.fullmatch(e.name)
                    if m:
                        out.append((m.group(1), Path(e.path)))
        except OSError:
            return []
        out.sort(key=lambda x: _tag_order(x[0]))
        return out

    def _consumed(self, job, tag):
        return int(tag) <= job.max_tag if tag.isdigit() else tag in job.named_tags

    def scan(self, job, keep=True):
        """Take new answer chunks (in order) and the newest status line.
        keep=False (a discarded job) deletes them unread. -> True if anything new."""
        new = False
        for tag, path in self._chunk_files(job):
            if self._consumed(job, tag) or not keep:
                job.to_delete.append(path)
                if not keep:
                    self._mark_consumed(job, tag)
                    self._dirty()
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as e:
                try:
                    young = time.time() - path.stat().st_mtime < 2.0
                except OSError:
                    continue
                if young:
                    break                     # keep order: wait for it, take nothing after it
                log.warning("job reply=%s: unreadable answer chunk %s (%s)", job.reply_id,
                            path.name, type(e).__name__)
                job.add_text("\n[bridge: a piece of this answer could not be read]\n")
                self._mark_consumed(job, tag)
                job.to_delete.append(path)
                new = True
                continue
            if not isinstance(data, dict) or data.get("host") != job.key \
                    or str(data.get("seq")) != str(job.seq):
                continue                      # not this job's, whatever its name says
            chunks = data.get("chunks")
            text = "".join(str(c) for c in chunks) if isinstance(chunks, list) \
                else str(data.get("response") or "")
            job.add_text(clean_text(text))
            job.chunks += 1
            answered_by = data.get("backend")   # the brain's note when another backend answers
            if (isinstance(answered_by, str) and answered_by and SITE_BACKEND_RE.fullmatch(answered_by)
                    and answered_by != job.backend_eff):
                log.info("job reply=%s: answered by backend %s, not %s", job.reply_id,
                         answered_by, job.backend_eff or "-")
                job.backend_eff = answered_by
            if tag in ("interrupted", "timeout") and tag not in job.flags:
                job.flags.append(tag)
            self._mark_consumed(job, tag)
            job.to_delete.append(path)
            job.started = True
            job.last_chunk_at = time.monotonic()
            new = True
        if new:
            self._dirty()
        if keep:
            new = self._scan_status(job) or new
        return new

    @staticmethod
    def _mark_consumed(job, tag):
        if tag.isdigit():
            job.max_tag = max(job.max_tag, int(tag))
        elif tag not in job.named_tags:
            job.named_tags.append(tag)

    def _status_files(self, key):
        pat = re.compile(rf"{re.escape(key)}-(\d+)\.json")
        out = []
        try:
            with os.scandir(self.status_outbox) as it:
                for e in it:
                    m = pat.fullmatch(e.name)
                    if m:
                        out.append((int(m.group(1)), Path(e.path)))
        except OSError:
            return []
        out.sort()
        return out

    def _scan_status(self, job):
        """The newest status line of the job's chat. A status file older than
        the job belongs to an earlier message of the same chat - skipped."""
        files = self._status_files(job.key)
        if not files:
            return False
        for _, older in files[:-1]:            # superseded: only the newest counts
            try:
                older.unlink(missing_ok=True)
            except OSError:
                pass
        ms, newest = files[-1]
        if ms < (job.claimed_at - 2.0) * 1000:
            return False
        try:
            data = json.loads(newest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict) or data.get("host") != job.key:
            return False
        text = status_line(data.get("text") or "")
        seen = (newest.name, text)
        if seen == job.status_seen:
            return False
        job.status_seen = seen
        job.status = text
        return True

    def _cleanup_files(self, job, final=False):
        """Delete what is left of this job: consumed chunks, and - once no other
        job of the same chat is in flight - its status files."""
        if not job.key:
            return
        for _, path in self._chunk_files(job):
            if final or self._consumed(job, _):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
        for p in job.to_delete:
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass
        job.to_delete.clear()
        if final and not any(j is not job and j.key == job.key for j in self.jobs.values()):
            for _, p in self._status_files(job.key):
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass

    def _take_back(self, job):
        """Remove a job's prompt from the brain's queue (only while the brain is
        down: a running brain already holds a queued prompt in memory)."""
        for d in (self.queued, self.inbox):
            try:
                (d / job.inbox_name).unlink(missing_ok=True)
            except OSError:
                pass

    # --- the job phases -------------------------------------------------------

    async def _watch(self, job):
        while not self.stopping:
            now = time.monotonic()
            self.scan(job)
            where = self._where(job)
            if where == "running":
                job.started = True
            if where == "interrupted" and "interrupted" not in job.flags:
                job.flags.append("interrupted")
            stale = not self.brain_alive()
            if stale and where == "pending":
                # Never started by the brain that is running now (a queued
                # prompt is re-run after a restart): take it back, so a brain
                # that returns later does not run what the admin was told failed.
                self._take_back(job)
                self._set_final(job, "failed", BRAIN_DOWN, BRAIN_DOWN, discard=False)
                return
            if stale and where in ("pending", "running"):
                self._set_final(job, "failed", BRAIN_STOPPED, BRAIN_STOPPED, discard=True)
                return
            if where in ("gone", "interrupted"):
                if job.gone_since is None:
                    job.gone_since = now
                if now - max(job.gone_since, job.last_chunk_at) >= self.s.done_quiet_s:
                    self.scan(job)
                    self._complete(job)
                    return
            else:
                job.gone_since = None
            if time.time() - job.claimed_at > self.s.job_hard_cap_s:
                self._set_final(job, "failed", TOO_LONG, TOO_LONG, discard=True)
                return
            await self._maybe_post(job)
            if job.phase != "active":
                return
            self.persist()
            await self._sleep(self.s.scan_interval_s)

    def _complete(self, job):
        """The brain is done with it: decide what the final POST says."""
        if "interrupted" in job.flags:
            self._set_final(job, "failed", None, INTERRUPTED_LINE, discard=False)
        elif "timeout" in job.flags:
            self._set_final(job, "failed", None, TIMEOUT_LINE, discard=False)
        elif not job.content.strip():
            self._set_final(job, "failed", NO_ANSWER, NO_ANSWER, discard=False)
        else:
            self._set_final(job, "done", None, "", discard=False)

    async def _maybe_post(self, job):
        now = time.monotonic()
        # Held by a 404: nothing until a request proves the token, then one post
        # at once, with everything collected meanwhile.
        if job.auth_hold is not None and not self._token_proven_since(job.auth_hold):
            return
        if now < job.next_post_at:
            return
        content_new = job.content != job.acked_content
        status_new = status_line(job.status) != job.acked_status
        due = (content_new or status_new) and now - job.last_post_at >= self.s.post_min_interval_s
        if job.auth_hold is None and not due and now - job.last_post_at < self.s.keepalive_s:
            return
        content = job.content if content_new else None
        status = job.status if status_new else None
        job.last_post_at = now
        res = await self.post_reply(job, "working", content, status)
        if res == "ok":
            if content is not None:
                job.acked_content = content
            if status is not None:
                job.acked_status = status_line(status)
            job.post_backoff = self.s.backoff_min_s
        elif res == "gone":
            job.phase, job.outcome = "discarding", "dropped"
            self._dirty()
        elif res == "held":
            pass                               # waits for a proof (above), not a backoff
        else:
            job.next_post_at = now + job.post_backoff
            job.post_backoff = min(job.post_backoff * 2, self.s.backoff_max_s)

    async def _finish(self, job):
        """The last POST, retried until the site has it (or no longer wants it).

        Time spent held by a 404 (a refused token looks exactly like a deleted
        reply) does not count against final_post_deadline_s: a token being
        rotated must not cost a finished answer."""
        saved = self.persist(force=True)
        deadline = time.monotonic() + self.s.final_post_deadline_s
        backoff = self.s.backoff_min_s
        shrunk = False
        while not self.stopping:
            if job.auth_hold is not None and not self._token_proven_since(job.auth_hold):
                held_from = time.monotonic()
                if not await self._await_token_proof(job):
                    if not self.stopping:
                        log.error("job reply=%s: the site never accepted the token again; the "
                                  "final answer is lost", job.reply_id)
                        job.outcome = "lost"
                    break
                deadline += time.monotonic() - held_from
            res = await self.post_reply(job, job.final_state, job.final_content, job.final_status)
            if res == "ok":
                job.outcome = job.final_state
                break
            if res == "gone":
                job.outcome = "dropped"
                break
            if res == "held":
                continue
            if res == "bad" and not shrunk:
                shrunk = True                  # one more try, as small as it can be
                job.final_content = (job.final_content[:20000] + CUT_NOTE) \
                    if len(job.final_content) > 20000 else job.final_content
                job.final_status = ""
                continue
            if res == "bad" or time.monotonic() > deadline:
                log.error("job reply=%s: the final answer could not be delivered to the site",
                          job.reply_id)
                job.outcome = "lost"
                break
            await self._sleep(backoff)
            backoff = min(backoff * 2, self.s.backoff_max_s)
        if self.stopping and not job.outcome:
            return                             # saved; the next run posts it
        if saved:                              # never delete text no save holds
            self._cleanup_files(job)
        if getattr(job, "discard_after", False) and self._where(job) in ("pending", "running"):
            outcome = job.outcome
            job.phase = "discarding"
            job.outcome = outcome
        else:
            job.phase = "done"
        self._dirty()

    async def _discard(self, job):
        """The site no longer wants this answer, but the brain may still be
        writing it: delete its files as they appear, until the brain is done."""
        outcome = job.outcome or "dropped"
        job.gone_since = None
        while not self.stopping:
            self.scan(job, keep=False)
            where = self._where(job)
            if where == "pending":
                # Not started: a prompt still in inbox/ has not reached the brain,
                # so take it back. A queued one is already in a running brain's
                # memory - only while the brain is down is that copy taken too.
                if self.brain_alive():
                    try:
                        (self.inbox / job.inbox_name).unlink(missing_ok=True)
                    except OSError:
                        pass
                else:
                    self._take_back(job)
                where = self._where(job)
            job.brain_busy = where in ("pending", "running") and self.brain_alive()
            if not job.brain_busy:
                self._free_slot()
            now = time.monotonic()
            if where in ("gone", "interrupted"):
                if job.gone_since is None:
                    job.gone_since = now
                if now - job.gone_since >= self.s.done_quiet_s:
                    self.scan(job, keep=False)
                    break
            else:
                job.gone_since = None
            if time.time() - job.claimed_at > self.s.discard_horizon_s:
                break
            self.persist()
            await self._sleep(max(self.s.scan_interval_s, 0.5))
        if not self.stopping:
            job.outcome = outcome
            job.phase = "done"

    # --- running --------------------------------------------------------------

    async def run(self, install_signals=False):
        self._stop = asyncio.Event()
        self._slot = asyncio.Event()
        if install_signals:
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                try:
                    loop.add_signal_handler(sig, self.stop)
                except (NotImplementedError, RuntimeError):
                    pass
        for job in self.recover():
            self.tasks[job.reply_id] = asyncio.create_task(self._run_job(job),
                                                           name=f"job-{job.reply_id}")
        try:
            async with asyncio.timeout(5):
                await self.backends.refresh()
        except TimeoutError:
            log.warning("the backend list took too long; advertising Claude only for now")
        log.info("bridge %s %s up: site %s, brain root %s, max %d job(s), backends %s "
                 "(default %s)", self.bridge_id, VERSION, self.site[4], self.s.root,
                 self.s.max_jobs, ", ".join(r["id"] for r in self.backends.rows),
                 self.backends.default_id)
        self.write_status()
        loops = {"poll": self._poll_loop, "status": self._status_loop,
                 "backends": self._backends_loop}
        self._bg = [asyncio.create_task(fn(), name=name) for name, fn in loops.items()]
        stopper = asyncio.ensure_future(self._stop.wait())
        try:
            # Supervise: a loop that ends while the bridge runs is a bug - say so
            # and start it again, rather than leave a live process that no longer
            # polls (the site would just show the brain "offline").
            while not self._stop.is_set():
                done, _ = await asyncio.wait(set(self._bg) | {stopper},
                                             return_when=asyncio.FIRST_COMPLETED)
                if self._stop.is_set():
                    break
                for t in done:
                    if t is stopper or t not in self._bg:
                        continue
                    err = None if t.cancelled() else t.exception()
                    log.error("the bridge's %s loop ended unexpectedly (%r) - restarting it",
                              t.get_name(), err)
                    self._bg.remove(t)
                    self._bg.append(asyncio.create_task(loops[t.get_name()](),
                                                        name=t.get_name()))
                await self._sleep(1.0)
        finally:
            stopper.cancel()
            await self.shutdown()

    async def shutdown(self):
        """Stop taking jobs; save the in-flight ones for the next run."""
        if self._stop is not None:
            self._stop.set()
        everything = list(self._bg) + list(self.tasks.values())
        for t in everything:
            t.cancel()
        if everything:
            await asyncio.gather(*everything, return_exceptions=True)
        self._bg = []
        self._dirty()
        self.persist(force=True)
        self.site_state, self.site_detail = "stopped", "the bridge is stopped"
        self.write_status()
        if self.jobs:
            log.info("stopped with %d job(s) in flight; they are saved in %s",
                     len(self.jobs), self.jobs_file)


# ---------------------------------------------------------------------------
# command line
# ---------------------------------------------------------------------------

def single_instance(state_dir):
    """Hold an exclusive lock on <state_dir>/bridge.lock for the process's life,
    or return None: two bridges sharing one jobs.json would each overwrite the
    other's in-flight jobs."""
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(state_dir / "bridge.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    os.ftruncate(fd, 0)
    os.write(fd, f"{os.getpid()}\n".encode())
    return fd


def setup_logging(level="INFO"):
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    handler.addFilter(REDACTOR)
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(getattr(logging, str(level).upper(), logging.INFO))


def _describe(settings, tokens):
    token, problem = tokens.get(force=True)
    lines = [f"site:        {parse_site_url(settings.site_url, settings.allow_http)[4]}",
             f"brain root:  {settings.root}",
             f"max jobs:    {settings.max_jobs}",
             f"state dir:   {settings.state_dir}",
             f"status file: {settings.status_file}",
             f"token:       {'present (' + tokens.where + ')' if token else 'MISSING - ' + problem}"]
    return token, "\n".join(lines)


async def _probe(bridge):
    bridge._stop = asyncio.Event()
    await bridge.backends.refresh()
    token, problem = bridge.tokens.get(force=True)
    if not token:
        return f"no request sent: {problem}"
    try:
        code, data, _ = await bridge._request("/api/brain-bridge/poll", bridge.poll_body(0),
                                              bridge.s.request_timeout_s)
    except NetError as e:
        return f"cannot reach the site: {e}"
    if code == 200:
        return f"the site accepted the token (backends: {', '.join(r['id'] for r in bridge.backends.rows)})"
    return f"the site answered {code} {site_error_code(data)}".strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="print the configuration and exit")
    ap.add_argument("--probe", action="store_true",
                    help="--check, plus one capacity-0 poll to see the site accept the token")
    ap.add_argument("--status", action="store_true", help="print the running bridge's status file")
    a = ap.parse_args(argv)
    os.umask(0o077)       # inbox files hold an admin's prompt: owner-only
    try:
        settings = settings_from_env()
    except ConfigError as e:
        print(f"retro_brain_web_bridge: {e}", file=sys.stderr)
        return 2
    setup_logging(os.environ.get("BRAIN_BRIDGE_LOG_LEVEL", "INFO"))
    if a.status:
        try:
            print(settings.status_file.read_text(encoding="utf-8"))
            return 0
        except OSError as e:
            print(f"no status: {e}", file=sys.stderr)
            return 1
    tokens = TokenSource(recheck_s=settings.token_recheck_s)
    if a.check or a.probe:
        token, text = _describe(settings, tokens)
        print(text)
        if a.probe:
            print("probe:       " + asyncio.run(_probe(Bridge(settings, tokens))))
        return 0 if token else 1
    lock = single_instance(settings.state_dir)
    if lock is None:
        log.error("another bridge is already running with %s - not starting a second one",
                  settings.state_dir)
        return 3
    bridge = Bridge(settings, tokens)
    try:
        asyncio.run(bridge.run(install_signals=True))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
