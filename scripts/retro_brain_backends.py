"""retro_brain_backends.py - which model answers a chat prompt (the shared registry).

The chat brain has always answered with Claude, through the Claude Agent SDK.
This module lets it ALSO answer with a local model served by Ollama on any LAN
host, chosen per web admin chat. **The default is exactly today's behaviour:**
with no config file there is one backend, Claude, and it is the default.

Two processes import it:
  * scripts/retro_chat_brain.py        - picks the backend for each prompt;
  * scripts/retro_brain_web_bridge.py  - tells the LAN party site which backends
    exist and which local ones answer, so an admin can pick one per chat.

API (stdlib only; nothing here raises on a bad config file - a broken file is
logged at ERROR and the Claude-only default is used instead):

    load_backends(path=None)          -> (backends, default_id)
    load_config(path=None)            -> BackendConfig  (+ ollama / omen settings)
    backend_for(requested_id, cfg)    -> Backend        (requested if configured,
                                                         else the default)
    default_backend_id(cfg=None)      -> str
    describe_for_site(cfg=None)       -> [{id, label, kind, reachable, detail}]
    describe_for_site_async(...)      -> the same, off the event loop
    ollama_reachable(url, model=None) -> bool           (GET /api/tags, 3 s, cached 60 s)
    Registry(path=None).current()     -> BackendConfig  (re-reads the file when it changes)

The file: ~/.config/retro-chat-brain/backends.json (RETRO_BRAIN_BACKENDS
overrides the path; RETRO_BRAIN_BACKEND overrides "default"). The documented
example is config/retro-chat-brain/backends.example.json:

    {"default": "claude",
     "backends": [
       {"id": "claude", "kind": "claude", "label": "Claude"},
       {"id": "spark-qwen3-14b", "kind": "ollama", "label": "qwen3:14b on SPARK",
        "url": "http://SPARK.attlocal.net:11434", "model": "qwen3:14b"}],
     "ollama": {"think": false, "keep_alive": "30m", "timeout_s": 300,
                "max_tool_rounds": 12, "num_ctx": 16384,
                "allow_confirm": false, "host_file_tools": false},
     "omen": {"control_from_boxes": false}}

Validation is strict about VALUES and lenient about KEYS: an id outside
[a-z0-9:._/-]{1,80}, an unknown kind, a duplicate id, a default that names no
backend, an Ollama URL with a path or credentials, or a setting of the wrong
type makes the whole file "broken" (Claude only, logged loudly) - a typo must
never silently send prompts somewhere else. Keys this module does not know are
ignored.
"""

import asyncio
import dataclasses
import http.client
import json
import logging
import math
import os
import re
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

_log = logging.getLogger("retro_brain_backends")

ENV_PATH = "RETRO_BRAIN_BACKENDS"      # path of backends.json
ENV_DEFAULT = "RETRO_BRAIN_BACKEND"    # overrides "default"

ID_RE = re.compile(r"[a-z0-9:._/-]{1,80}")
KINDS = ("claude", "ollama")
_MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,159}")
_KEEP_ALIVE_RE = re.compile(r"-?\d+(\.\d+)?(ms|s|m|h)?")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")

PROBE_TIMEOUT_S = 3.0
PROBE_TTL_S = 60.0


class ConfigError(ValueError):
    """backends.json says something this module will not guess about."""


@dataclass(frozen=True)
class OllamaSettings:
    """How the brain talks to a local model (global defaults, per-backend overrides).

    think            - let a thinking model think (slower; off for snappy fleet turns)
    keep_alive       - how long the server keeps the model loaded after a request
    timeout_s        - longest silence tolerated on one request (a cold model load
                       can take a minute before the first byte)
    max_tool_rounds  - tool-calling rounds per prompt before the model must answer
    num_ctx          - context window requested from the server (0 = server default);
                       changing it makes the server reload the model
    allow_confirm    - may a LOCAL model pass confirm=true to a gated retro_command
                       (REBOOT, DELETE, 3dfx drivers ...)? Off: those are refused
                       and the user is told to use Claude for them.
    host_file_tools  - give local models retro_upload / retro_download / ai_load /
                       ai_infer, which read or write ANY file on this host. Off.
    """
    think: bool = False
    keep_alive: object = "30m"
    timeout_s: float = 300.0
    max_tool_rounds: int = 12
    num_ctx: int = 16384
    allow_confirm: bool = False
    host_file_tools: bool = False


DEFAULT_OLLAMA = OllamaSettings()


@dataclass(frozen=True)
class Backend:
    id: str
    kind: str                 # "claude" | "ollama"
    label: str
    url: str = ""             # ollama: server root, e.g. http://SPARK.attlocal.net:11434
    model: str = ""           # ollama: model name, e.g. qwen3:14b
    settings: OllamaSettings = DEFAULT_OLLAMA   # ollama only

    @property
    def server(self):
        """The Ollama server's host name as written in the config ('' for Claude)."""
        return host_of(self.url)

    def as_site(self):
        """The {id, label, kind} the site's poll payload carries."""
        return {"id": self.id, "label": self.label, "kind": self.kind}


CLAUDE = Backend(id="claude", kind="claude", label="Claude")


def host_of(url):
    """The host part of an http(s) URL, case kept (urlsplit().hostname lowercases)."""
    try:
        netloc = urlsplit(url or "").netloc.rsplit("@", 1)[-1]
    except ValueError:
        return ""
    if netloc.startswith("["):
        return netloc[1:netloc.find("]")] if "]" in netloc else netloc
    return netloc.split(":", 1)[0]


@dataclass(frozen=True)
class BackendConfig:
    backends: tuple = (CLAUDE,)
    default_id: str = "claude"
    ollama: OllamaSettings = DEFAULT_OLLAMA
    omen_control_from_boxes: bool = False
    path: str = ""
    error: str = ""            # non-empty: the file was broken and this is the fallback
    warnings: tuple = ()

    def get(self, backend_id):
        for b in self.backends:
            if b.id == backend_id:
                return b
        return None

    @property
    def default(self):
        return self.get(self.default_id) or self.backends[0]

    def select(self, requested=None):
        """The requested backend if it is configured, else the default."""
        if isinstance(requested, str) and requested.strip():
            b = self.get(requested.strip())
            if b is not None:
                return b
        return self.default

    def summary(self):
        """One log line: every backend, the default marked."""
        parts = []
        for b in self.backends:
            what = b.kind if b.kind == "claude" else f"ollama {b.model} @ {b.url}"
            star = " (default)" if b.id == self.default_id else ""
            parts.append(f"{b.id} [{what}]{star}")
        return "; ".join(parts)


def claude_only(path="", error="", warnings=()):
    """Today's behaviour: one backend, Claude, and it is the default."""
    return BackendConfig(path=str(path), error=error, warnings=tuple(warnings))


# ---------------------------------------------------------------------------
# Loading and validation
# ---------------------------------------------------------------------------

def config_path(env=None):
    env = os.environ if env is None else env
    explicit = (env.get(ENV_PATH) or "").strip()
    if explicit:
        return Path(explicit).expanduser()
    return Path.home() / ".config" / "retro-chat-brain" / "backends.json"


def _label(value, fallback):
    if value is None:
        return fallback
    if not isinstance(value, str):
        raise ConfigError("a label must be a string")
    text = " ".join(_CONTROL_RE.sub(" ", value).split())[:80]
    return text or fallback


def _bool(value, where):
    if not isinstance(value, bool):
        raise ConfigError(f"{where} must be true or false")
    return value


def _number(value, lo, hi, where, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{where} must be a number")
    if integer and (not float(value).is_integer()):
        raise ConfigError(f"{where} must be a whole number")
    if not (lo <= value <= hi) or (isinstance(value, float) and math.isnan(value)):
        raise ConfigError(f"{where} must be between {lo} and {hi}")
    return int(value) if integer else float(value)


def _keep_alive(value, where):
    if isinstance(value, bool):
        raise ConfigError(f"{where} must be a duration like \"30m\" or a number of seconds")
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str) and _KEEP_ALIVE_RE.fullmatch(value.strip()):
        return value.strip()
    raise ConfigError(f"{where} must be a duration like \"30m\" or a number of seconds")


def _settings(raw, base, where):
    """OllamaSettings from `raw` (a dict that may hold any of its fields)."""
    changes = {}
    if "think" in raw:
        changes["think"] = _bool(raw["think"], f"{where}.think")
    if "keep_alive" in raw:
        changes["keep_alive"] = _keep_alive(raw["keep_alive"], f"{where}.keep_alive")
    if "timeout_s" in raw:
        changes["timeout_s"] = _number(raw["timeout_s"], 5, 3600, f"{where}.timeout_s")
    if "max_tool_rounds" in raw:
        changes["max_tool_rounds"] = _number(raw["max_tool_rounds"], 1, 50,
                                             f"{where}.max_tool_rounds", integer=True)
    if "num_ctx" in raw:
        if raw["num_ctx"] is None:
            changes["num_ctx"] = 0
        else:
            changes["num_ctx"] = _number(raw["num_ctx"], 2048, 1048576,
                                         f"{where}.num_ctx", integer=True)
    if "allow_confirm" in raw:
        changes["allow_confirm"] = _bool(raw["allow_confirm"], f"{where}.allow_confirm")
    if "host_file_tools" in raw:
        changes["host_file_tools"] = _bool(raw["host_file_tools"], f"{where}.host_file_tools")
    return dataclasses.replace(base, **changes) if changes else base


def _url(value, where):
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where} is required for an ollama backend")
    try:
        u = urlsplit(value.strip())
        _ = u.port               # raises ValueError on a bad port
    except ValueError as e:
        raise ConfigError(f"{where} is not a valid URL ({e})") from None
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ConfigError(f"{where} must look like http://host:11434")
    if u.username or u.password:
        raise ConfigError(f"{where} must not carry credentials")
    if u.path not in ("", "/") or u.query or u.fragment:
        raise ConfigError(f"{where} must be the server root, with no path")
    return f"{u.scheme}://{u.netloc}"


def _backend(raw, index, base_settings):
    where = f"backends[{index}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be an object")
    bid = raw.get("id")
    if not isinstance(bid, str) or not ID_RE.fullmatch(bid):
        raise ConfigError(f"{where}.id must match [a-z0-9:._/-]{{1,80}}")
    kind = raw.get("kind")
    if kind not in KINDS:
        raise ConfigError(f"{where} ({bid}): kind must be one of {', '.join(KINDS)}")
    if kind == "claude":
        return Backend(id=bid, kind="claude", label=_label(raw.get("label"), "Claude"))
    url = _url(raw.get("url"), f"{where} ({bid}).url")
    model = raw.get("model")
    if not isinstance(model, str) or not _MODEL_RE.fullmatch(model.strip()):
        raise ConfigError(f"{where} ({bid}).model must name an Ollama model, e.g. qwen3:14b")
    model = model.strip()
    host = host_of(url) or url
    return Backend(id=bid, kind="ollama",
                   label=_label(raw.get("label"), f"{model} on {host}"),
                   url=url, model=model,
                   settings=_settings(raw, base_settings, f"{where} ({bid})"))


def parse_config(raw, path="", env=None):
    """BackendConfig from parsed JSON. Raises ConfigError on anything broken."""
    env = os.environ if env is None else env
    if not isinstance(raw, dict):
        raise ConfigError("the file must hold a JSON object")
    ollama_raw = raw.get("ollama")
    if ollama_raw is None:
        ollama = DEFAULT_OLLAMA
    elif isinstance(ollama_raw, dict):
        ollama = _settings(ollama_raw, DEFAULT_OLLAMA, "ollama")
    else:
        raise ConfigError("ollama must be an object")
    omen_raw = raw.get("omen")
    control = False
    if omen_raw is not None:
        if not isinstance(omen_raw, dict):
            raise ConfigError("omen must be an object")
        if "control_from_boxes" in omen_raw:
            control = _bool(omen_raw["control_from_boxes"], "omen.control_from_boxes")
    if "backends" in raw:
        items = raw["backends"]
        if not isinstance(items, list) or not items:
            raise ConfigError("backends must be a non-empty list")
        found = []
        for i, item in enumerate(items):
            b = _backend(item, i, ollama)
            if any(x.id == b.id for x in found):
                raise ConfigError(f"backend id {b.id!r} is listed twice")
            found.append(b)
        backends = tuple(found)
    else:
        backends = (CLAUDE,)
    ids = [b.id for b in backends]
    default = raw.get("default")
    if default is None:
        default = "claude" if "claude" in ids else ids[0]
    elif not isinstance(default, str) or default not in ids:
        raise ConfigError(f"default {default!r} is not one of the backends ({', '.join(ids)})")
    warnings = []
    override = (env.get(ENV_DEFAULT) or "").strip()
    if override:
        if override in ids:
            default = override
        else:
            warnings.append(f"{ENV_DEFAULT}={override!r} names no configured backend "
                            f"- keeping default {default!r}")
    return BackendConfig(backends=backends, default_id=default, ollama=ollama,
                         omen_control_from_boxes=control, path=str(path),
                         warnings=tuple(warnings))


def load_config(path=None, env=None, log=None):
    """The backend configuration. NEVER raises.

    No file -> Claude only (today's behaviour). A broken file -> Claude only,
    with `error` set and an ERROR line in the log saying exactly why."""
    env = os.environ if env is None else env
    log = log or _log
    path = Path(path) if path else config_path(env)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        cfg = claude_only(path)
        override = (env.get(ENV_DEFAULT) or "").strip()
        if override and override != "claude":
            msg = (f"{ENV_DEFAULT}={override!r} names no configured backend "
                   f"(no {path}) - using claude")
            log.warning(msg)
            cfg = claude_only(path, warnings=[msg])
        return cfg
    except OSError as e:
        msg = f"cannot read {path} ({e})"
        log.error("BACKENDS CONFIG BROKEN: %s - every prompt uses Claude", msg)
        return claude_only(path, error=msg)
    try:
        cfg = parse_config(json.loads(text), path, env)
    except (ValueError, ConfigError) as e:   # JSONDecodeError is a ValueError
        msg = f"{path}: {e}"
        log.error("BACKENDS CONFIG BROKEN: %s - every prompt uses Claude", msg)
        return claude_only(path, error=msg)
    for w in cfg.warnings:
        log.warning(w)
    return cfg


def load_backends(path=None, env=None):
    """-> (backends, default_id). The list always holds at least Claude-or-whatever
    the file configures; with no file it is exactly [Claude] and 'claude'."""
    cfg = load_config(path, env)
    return list(cfg.backends), cfg.default_id


def backend_for(requested_id, cfg=None):
    """The backend that answers a prompt asking for `requested_id`: that one if it
    is configured, else the default."""
    return (cfg or load_config()).select(requested_id)


def default_backend_id(cfg=None):
    return (cfg or load_config()).default_id


class Registry:
    """The current configuration, re-read when backends.json changes.

    current() costs one stat() at most every `check_every_s` seconds, so the
    brain can call it for every prompt and an edited file takes effect without
    a restart (a restart would interrupt the prompts that are running)."""

    def __init__(self, path=None, env=None, log=None, check_every_s=2.0):
        self.env = env
        self.path = Path(path) if path else config_path(os.environ if env is None else env)
        self.log = log or _log
        self.check_every_s = check_every_s
        self._cfg = None
        self._sig = None
        self._checked = -math.inf
        self._lock = threading.Lock()

    def _signature(self):
        try:
            st = self.path.stat()
            return (st.st_mtime_ns, st.st_size, st.st_ino)
        except OSError:
            return None

    def reload(self):
        with self._lock:
            self._sig = self._signature()
            self._cfg = load_config(self.path, self.env, self.log)
            self._checked = time.monotonic()
            return self._cfg

    def current(self):
        with self._lock:
            now = time.monotonic()
            if self._cfg is not None and now - self._checked < self.check_every_s:
                return self._cfg
            self._checked = now
            sig = self._signature()
            if self._cfg is not None and sig == self._sig:
                return self._cfg
            first = self._cfg is None
            self._sig = sig
            self._cfg = load_config(self.path, self.env, self.log)
            if not first:
                self.log.info("backends config reloaded: %s", self._cfg.summary())
            return self._cfg


# ---------------------------------------------------------------------------
# Reachability (for the site's model picker)
# ---------------------------------------------------------------------------

_probe_cache = {}               # url -> (expires_monotonic, ok, models-or-error)
_probe_lock = threading.Lock()


def clear_probe_cache():
    with _probe_lock:
        _probe_cache.clear()


def _connect(host, port, timeout):
    """A TCP socket to host:port, IPv4 addresses first, all within `timeout`.

    The LAN's DNS (the AT&T gateway) answers a host name with several IPv6
    addresses BEFORE its IPv4 one, and an Ollama bound to 0.0.0.0 never
    answers on IPv6: urllib, trying them in that order with the full timeout
    each, timed out on the first IPv6 address of SPARK.attlocal.net and never
    reached the IPv4 one (measured 2026-11-30)."""
    deadline = time.monotonic() + timeout
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    infos.sort(key=lambda info: info[0] != socket.AF_INET)    # stable: IPv4 first
    last = None
    for family, socktype, proto, _, addr in infos:
        left = deadline - time.monotonic()
        if left <= 0.05:
            break
        sock = socket.socket(family, socktype, proto)
        sock.settimeout(min(left, max(timeout / 2, 0.5)))
        try:
            sock.connect(addr)
            sock.settimeout(max(deadline - time.monotonic(), 0.1))
            return sock
        except OSError as e:
            last = e
            sock.close()
    raise last or TimeoutError(f"no address of {host} answered within {timeout:.0f} s")


def _http_get(url, path, timeout):
    """GET <url><path> -> body bytes (HTTP 200 only), all within about `timeout`."""
    u = urlsplit(url)
    https = u.scheme == "https"
    port = u.port or (443 if https else 80)
    sock = _connect(u.hostname, port, timeout)
    if https:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
    conn = http.client.HTTPConnection(u.hostname, port, timeout=timeout)
    conn.sock = sock
    try:
        conn.request("GET", path, headers={"User-Agent": "retro-chat-brain",
                                           "Host": u.netloc})
        resp = conn.getresponse()
        body = resp.read(4 * 1024 * 1024)
        if resp.status != 200:
            raise OSError(f"HTTP {resp.status} from {u.netloc}")
        return body
    finally:
        conn.close()


def _probe_tags(url, timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S):
    """-> (ok, set of model names | error text). GET <url>/api/tags, cached."""
    now = time.monotonic()
    with _probe_lock:
        hit = _probe_cache.get(url)
        if hit and hit[0] > now:
            return hit[1], hit[2]
    try:
        data = json.loads(_http_get(url, "/api/tags", timeout).decode("utf-8", "replace"))
        names = set()
        for m in data.get("models") or []:
            for k in ("name", "model"):
                if isinstance(m, dict) and isinstance(m.get(k), str):
                    names.add(m[k])
        result = (True, names)
    except (OSError, ValueError, http.client.HTTPException) as e:
        result = (False, (str(e) or type(e).__name__)[:160])
    with _probe_lock:
        _probe_cache[url] = (time.monotonic() + ttl, result[0], result[1])
    return result


def _model_listed(model, names):
    if model in names:
        return True
    if ":" not in model and f"{model}:latest" in names:
        return True
    if model.endswith(":latest") and model[:-len(":latest")] in names:
        return True
    return False


def ollama_reachable(url, model=None, timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S):
    """True when the server answers /api/tags (and lists `model`, if given)."""
    ok, info = _probe_tags(url, timeout, ttl)
    return bool(ok and (model is None or _model_listed(model, info)))


def describe_for_site(cfg=None, probe=True, timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S):
    """[{id, label, kind, reachable, detail}] in config order.

    Claude is always reported reachable (the brain's own accounts decide; it is
    not probed). An Ollama backend is reachable when its server answers
    GET /api/tags within `timeout` AND lists the backend's model. Results are
    cached per server for `ttl` seconds, and the servers are probed in
    parallel, so a call costs at most `timeout` seconds. probe=False reports
    reachable=None for every Ollama backend without touching the network."""
    cfg = cfg or load_config()
    urls = sorted({b.url for b in cfg.backends if b.kind == "ollama"}) if probe else []
    results = {}
    if urls:
        with ThreadPoolExecutor(max_workers=min(8, len(urls))) as ex:
            for u, r in zip(urls, ex.map(lambda u: _probe_tags(u, timeout, ttl), urls)):
                results[u] = r
    out = []
    for b in cfg.backends:
        row = b.as_site()
        if b.kind == "claude":
            row.update(reachable=True, detail="answered by the brain's Claude accounts")
        elif not probe:
            row.update(reachable=None, detail="not probed")
        else:
            ok, info = results[b.url]
            if not ok:
                row.update(reachable=False, detail=f"unreachable: {info}")
            elif _model_listed(b.model, info):
                row.update(reachable=True, detail="ok")
            else:
                row.update(reachable=False, detail=f"{b.model} is not on {b.server}")
        out.append(row)
    return out


async def describe_for_site_async(cfg=None, probe=True, timeout=PROBE_TIMEOUT_S,
                                  ttl=PROBE_TTL_S):
    """describe_for_site() without blocking the event loop."""
    return await asyncio.to_thread(describe_for_site, cfg, probe, timeout, ttl)


__all__ = [
    "Backend", "BackendConfig", "OllamaSettings", "Registry", "ConfigError",
    "CLAUDE", "DEFAULT_OLLAMA", "ENV_PATH", "ENV_DEFAULT", "ID_RE",
    "config_path", "load_config", "load_backends", "parse_config", "backend_for",
    "default_backend_id", "describe_for_site", "describe_for_site_async",
    "ollama_reachable", "clear_probe_cache", "claude_only", "host_of",
]

