"""retro_brain_backends.py - which model answers a chat prompt (the shared registry).

The chat brain has always answered with Claude, through the Claude Agent SDK.
This module lets it ALSO answer with a local model, chosen per web admin chat:
one served by Ollama on any LAN host (kind "ollama"), or by any server that
speaks the OpenAI chat-completions API - llama.cpp's llama-server, vLLM,
SGLang, LM Studio (kind "openai"; DeepSeek on SPARK is one). **The default is
exactly today's behaviour:** with no config file there is one backend, Claude,
and it is the default.

Two processes import it:
  * scripts/retro_chat_brain.py        - picks the backend for each prompt;
  * scripts/retro_brain_web_bridge.py  - tells the LAN party site which backends
    exist and which local ones answer, so an admin can pick one per chat.

API (stdlib only; nothing here raises on a bad config file - a broken file is
logged at ERROR and the Claude-only default is used instead):

    load_backends(path=None)          -> (backends, default_id)   (the fixed backends)
    load_config(path=None)            -> BackendConfig  (+ ollama / openai / omen settings)
    backend_for(requested_id, cfg)    -> Backend        (requested if configured,
                                                         else the default)
    cfg.resolve(requested_id, refresh=True)
                                      -> Resolution     (a fixed backend, one of an
                                                         auto entry's models, or why not)
    auto_models(entry)                -> AutoList       (an auto entry's tool-capable
                                                         models, live, cached 60 s)
    default_backend_id(cfg=None)      -> str
    describe_for_site(cfg=None)       -> [{id, label, kind, reachable, detail
                                           [, group, groupLabel, model]}]
    describe_for_site_async(...)      -> the same, off the event loop
    ollama_reachable(url, model=None) -> bool           (GET /api/tags, 3 s, cached 60 s)
    openai_reachable(url, model=None, key_file="")
                                      -> bool           (GET /health + /v1/models, cached 60 s)
    backend_available(backend)        -> (ok, why)      (the same checks for ONE backend,
                                                         as the brain's fallback asks them)
    mark_unavailable(backend, why)    -> None           (a failed request: down for 60 s;
                                                         silent=True: 5 min, doubling to 30,
                                                         then a 1-token canary must answer;
                                                         an auto entry's model alone unless
                                                         server=True: the server unreachable)
    mark_answered(backend)            -> None           (it answered: forget the silence)
    cfg.names_auto(requested_id)      -> bool           (it names an auto entry - the shape
                                                         only; the bridge's reply label)
    fold_id(text)                     -> str            (an id as it is compared: ASCII
                                                         letters lower-cased)
    read_key_file(path)               -> (key, problem) (an openai backend's bearer key)
    Registry(path=None).current()     -> BackendConfig  (re-reads the file when it changes)

The file: ~/.config/retro-chat-brain/backends.json (RETRO_BRAIN_BACKENDS
overrides the path; RETRO_BRAIN_BACKEND overrides "default"). The documented
example is config/retro-chat-brain/backends.example.json:

    {"default": "spark-deepseek",
     "fallback": "claude",
     "backends": [
       {"id": "spark-deepseek", "kind": "openai", "label": "DeepSeek V4.1 Flash on SPARK",
        "group": "spark", "groupLabel": "SPARK",
        "url": "http://SPARK.attlocal.net:9931", "model": "deepseek-v4.1-flash",
        "key_file": "~/.config/retro-chat-brain/spark-llm.key"},
       {"id": "rtx5090", "kind": "ollama", "label": "RTX 5090",
        "group": "rtx5090", "groupLabel": "RTX 5090",
        "url": "http://127.0.0.1:11434", "models": "auto", "max_models": 30},
       {"id": "claude", "kind": "claude", "label": "Claude",
        "group": "claude", "groupLabel": "Claude"}],
     "ollama": {"think": false, "keep_alive": "30m", "timeout_s": 300,
                "max_tool_rounds": 12, "num_ctx": 16384,
                "allow_confirm": false, "host_file_tools": false},
     "openai": {"timeout_s": 300, "max_tool_rounds": 12, "max_tokens": 4096,
                "context_tokens": 16384, "allow_confirm": false, "host_file_tools": false},
     "omen": {"control_from_boxes": false},
     "knowledge": {"capture": true, "inject": true}}

"knowledge" switches the shared memory (scripts/knowledge/DESIGN.md §3.3):
"capture" records every finished turn for the knowledge service, "inject"
adds what other chats and the fleet records hold to a prompt. Absent = both
on; read per prompt, so an edit needs no restart. Strict like "omen": a value
that is not true/false breaks the file (Claude only, loudly) and leaves
memory ON - RETRO_BRAIN_KNOWLEDGE=0 in the brain's environment is the switch
that always turns both off.

"ollama" holds the settings of every ollama backend and "openai" those of
every openai backend; a backend entry may override any of its kind's
settings. An openai backend's key_file is a 0600 file holding the server's
bearer key. It is read when a request is made, never when the config loads,
and never logged; a missing or group/world-readable key file makes that one
backend unavailable, with the reason, and touches nothing else.

"fallback" names the backend that answers instead when a LOCAL backend (kind
ollama or openai) is not available - unreachable, refusing the key, a key
file that is missing or too open, busy, or failing before it said or did
anything (the brain decides; see retro_chat_brain.BackendRouter). Absent = no
fallback, exactly as before. It must name a configured, non-local backend
(Claude): one that names nothing, or a local model, is a WARNING and means no
fallback - never a chain of fallbacks.

Groups (2026-12-01, the site's SPARK | RTX 5090 | Claude switch): any entry
may say "group" ([a-z0-9_-]{1,40}) and "groupLabel" (one line, <= 40); the
site shows one segment per group and a model picker for a group with several
rows. Default: the group is the entry's id and its label the entry's label.

"models": "auto" on an ollama entry (instead of "model") makes its rows the
server's models, LIVE: GET /api/tags, then POST /api/show per model (cached
per name + digest), keeping only a model whose "capabilities" include "tools"
and not "embedding" - the brain needs tool calls. An Ollama too old to report
capabilities keeps every model (logged once). "include"/"exclude" are lists of
fnmatch patterns on the model name, matched case aside like the id it forms
(include also orders the rows: by the first pattern a model matches, then by
name, case aside), "max_models" caps the rows (30). A row's id is
"<entry id>:<model>" with the model's name LOWER-CASED - the site, the bridge
and the daemon take lower-case ids only - while its label and every request
to the server keep the name exactly as /api/tags lists it
("rtx5090:qwen3:4b-instruct-2507-q4_k_m" is qwen3:4b-instruct-2507-q4_K_M).
Two names that differ only in case would share one id: only one is offered
(the name already in lower case, else the first listed, among those known to
use tools), and that is logged once; when the id later moves to the other
name (the lower-case one's capabilities became known, or a re-pull lost them),
the move is logged. A name that cannot form a valid id even so (too long, or
"@" / "+") is skipped with one log line, never mangled into another model's
id. A server that does not answer, or offers no tool-capable model, is ONE
placeholder row (id = the entry's id, available false). Such an entry cannot
be the default.

    {"id": "rtx5090", "kind": "ollama", "label": "RTX 5090", "group": "rtx5090",
     "groupLabel": "RTX 5090", "url": "http://127.0.0.1:11434", "models": "auto"}

A request names one of its models as "rtx5090:<model>", in any case (a
requested id is compared with its ASCII letters lower-cased - fold_id - so the
name typed as listed works too): it resolves only to a model on the entry's
current list (re-read once on a miss), so a requested id can never reach a
model, URL or path the server did not list. While the server
is down, a model on its last list still resolves (and the fallback answers);
anything else naming the entry - its placeholder, or a model never seen - never
reaches the server at all: the brain answers with the fallback (or the
default) and says why (see Resolution and retro_chat_brain.BackendRouter). A
model whose own request fails while the server answers (HTTP 404/500, an error
in the stream, a silence) is held down ALONE - the entry's other models stay
available; a server that cannot be reached holds them all (mark_unavailable).

Ids are lower case. Every REFERENCE to one - a request, an "@group",
"default", "fallback", RETRO_BRAIN_BACKEND - is matched case aside (fold_id:
ASCII letters only), so "SPARK" names spark; an id written in upper case still
breaks the file.

Validation is strict about VALUES and lenient about KEYS: an id outside
[a-z0-9:._/-]{1,80}, an unknown kind, a duplicate id, a default that names no
backend, a URL with a path or credentials, a relative key_file, a fallback
that is not a string, a group outside [a-z0-9_-]{1,40}, "models" other than
"auto", or a setting of the wrong type makes the whole file "broken" (Claude
only, logged loudly) - a typo must never silently send prompts somewhere else.
Keys this module does not know are ignored.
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
import stat
import string
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait as _wait_futures
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.parse import urlsplit

_log = logging.getLogger("retro_brain_backends")

ENV_PATH = "RETRO_BRAIN_BACKENDS"      # path of backends.json
ENV_DEFAULT = "RETRO_BRAIN_BACKEND"    # overrides "default"

ID_RE = re.compile(r"[a-z0-9:._/-]{1,80}")
_ASCII_FOLD = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
KINDS = ("claude", "ollama", "openai")
LOCAL_KINDS = ("ollama", "openai")     # answered by retro_brain_ollama.py, not the Agent SDK
_MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,159}")
_KEEP_ALIVE_RE = re.compile(r"-?\d+(\.\d+)?(ms|s|m|h)?")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")
_KEY_RE = re.compile(r"[\x21-\x7e]{1,4096}")    # one line of printable ASCII, no spaces
KEY_FILE_MAX_BYTES = 16384

PROBE_TIMEOUT_S = 3.0
PROBE_TTL_S = 60.0
# A server that took a request and then said nothing for the whole timeout
# (hung, or every slot busy: llama-server queues such a request rather than
# answering 429/503) still answers /health and /v1/models from its HTTP thread,
# so the 60 s probe window would hand it the next prompt - and its full timeout
# again - every time (2026-12-01 review). It is held down longer instead,
# doubling on each silence in a row, and before it gets a prompt again it must
# answer a 1-token request within CANARY_TIMEOUT_S.
SILENT_HOLD_S = 300.0
SILENT_HOLD_MAX_S = 1800.0
CANARY_TIMEOUT_S = 15.0

# Groups and "models": "auto" (the site's SPARK | RTX 5090 | Claude switch).
GROUP_RE = re.compile(r"[a-z0-9_-]{1,40}")    # the site's group rule, exactly
GROUP_LABEL_MAX = 40
AUTO_MAX_MODELS = 30           # rows one auto entry offers by default
AUTO_MAX_MODELS_LIMIT = 40     # ... and at most (the site takes 40 rows in all)
AUTO_ID_MAX = 60               # an auto entry's id leaves room for "<id>:<model>" in 80
AUTO_PATTERNS_MAX = 50
AUTO_PATTERN_MAX_LEN = 200
AUTO_FORCED_REFRESH_S = 5.0    # a list re-read for a request it did not hold: at most this often
CAPS_UNKNOWN_TTL_S = 600.0     # "no capabilities field" (an old Ollama) is asked again after this
CAPS_CACHE_MAX = 4096


class ConfigError(ValueError):
    """backends.json says something this module will not guess about."""


def fold_id(text):
    """`text` the way a backend id is compared: ASCII letters lower-cased and
    nothing else touched (one character for one, so offsets still line up).

    Every id is lower case - a configured one by ID_RE, an auto entry's row by
    AutoModels.row_id, which lower-cases its model's name because the site, the
    bridge and the daemon take nothing else - so a request in any case names the
    same backend. Not str.lower(): that also folds some non-ASCII letters INTO
    ASCII (U+212A KELVIN SIGN -> "k"), so a request no client can send would
    name a model."""
    return text.translate(_ASCII_FOLD)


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
class OpenAISettings:
    """How the brain talks to an OpenAI-compatible server (global defaults in the
    config's "openai" block, per-backend overrides).

    timeout_s        - longest silence tolerated on one request. The server says
                       nothing while it reads the prompt: SPARK's DeepSeek reads
                       100-260 tokens/s, so an 18k-token prompt is ~70 s of
                       silence before the first token.
    max_tool_rounds  - tool-calling rounds per prompt before the model must answer
    max_tokens       - the most tokens one request may generate, reasoning
                       included (0 = no cap: the server's own default)
    context_tokens   - the context budget: system prompt + tools + history + this
                       prompt are fitted into this many tokens before each request
                       (the server may allow far more - SPARK 128k - but every
                       token sent is read before the answer starts)
    allow_confirm    - as for Ollama: may this model pass confirm=true? Off.
    host_file_tools  - as for Ollama: retro_upload / retro_download / ai_load /
                       ai_infer. Off.
    """
    timeout_s: float = 300.0
    max_tool_rounds: int = 12
    max_tokens: int = 4096
    context_tokens: int = 16384
    allow_confirm: bool = False
    host_file_tools: bool = False


DEFAULT_OPENAI = OpenAISettings()


@dataclass(frozen=True)
class Backend:
    id: str
    kind: str                 # "claude" | "ollama" | "openai"
    label: str
    url: str = ""             # ollama/openai: server root, e.g. http://SPARK.attlocal.net:9931
    model: str = ""           # ollama/openai: model name, e.g. qwen3:14b, deepseek-v4.1-flash
    settings: object = DEFAULT_OLLAMA   # OllamaSettings (ollama) / OpenAISettings (openai)
    key_file: str = ""        # openai: absolute path of the bearer key file ("" = no key)
    group: str = ""           # the site's group ("" = the default: this backend's id)
    group_label: str = ""     # the group's label ("" = the default: this backend's label)
    entry: str = ""           # the auto entry this is one model of ("" = a fixed entry)

    @property
    def server(self):
        """The model server's host name as written in the config ('' for Claude)."""
        return host_of(self.url)

    @property
    def is_local(self):
        """Answered by a local-model loop (retro_brain_ollama), not the Agent SDK."""
        return self.kind in LOCAL_KINDS

    @property
    def group_id(self):
        """The group this backend shows in (its own id unless the config names one)."""
        return self.group or self.id

    @property
    def group_name(self):
        """The group's label (this backend's label unless the config names one)."""
        return self.group_label or self.label

    def load_key(self):
        """-> (key, problem): the bearer key, read from key_file NOW (never cached).
        ("", "") when the backend has no key_file. The problem text never holds
        the key."""
        return read_key_file(self.key_file)

    def as_site(self):
        """The {id, label, kind} the site's poll payload carries."""
        return {"id": self.id, "label": self.label, "kind": self.kind}


CLAUDE = Backend(id="claude", kind="claude", label="Claude")


@dataclass(frozen=True)
class AutoModels:
    """An ollama entry with "models": "auto": its rows are the server's
    tool-capable models, read live (auto_models). It is not itself a backend:
    each of its models answers as backend_for(model), id "<entry id>:<model>"
    with the model's name lower-cased (row_id)."""
    id: str
    label: str
    url: str
    settings: object = DEFAULT_OLLAMA
    group: str = ""
    group_label: str = ""
    include: tuple = ()        # fnmatch patterns a model name must match (one of them)
    exclude: tuple = ()        # ... and must not match (any of them)
    max_models: int = AUTO_MAX_MODELS

    kind = "ollama"            # a class attribute, not a field
    model = ""
    key_file = ""
    is_local = True

    @property
    def server(self):
        return host_of(self.url)

    @property
    def group_id(self):
        return self.group or self.id

    @property
    def group_name(self):
        return self.group_label or self.label

    def row_id(self, model):
        """"<entry id>:<model>" with the model's name lower-cased (fold_id): the
        site takes lower-case ids only (2026-12-15: qwen3:4b-instruct-2507-q4_K_M
        and openbmb/minicpm5-2b:q4_K_M were never offered). The row's label and
        every request to the server keep the name as listed (backend_for)."""
        return f"{self.id}:{fold_id(model)}"

    def model_ok(self, model):
        """Could `model` be one of this entry's rows? The name's SHAPE only (an
        Ollama model name that also forms a valid "<entry id>:<model>" id once
        lower-cased) - nothing is read; a name that fails this is never offered
        and never routed."""
        return (isinstance(model, str) and bool(_MODEL_RE.fullmatch(model))
                and bool(ID_RE.fullmatch(self.row_id(model))))

    def backend_for(self, model):
        """The Backend that answers with `model`, one of this entry's models, named
        EXACTLY as the server lists it: that name goes into every API call and the
        label; only the id lower-cases it."""
        return Backend(id=self.row_id(model), kind="ollama", label=model, url=self.url,
                       model=model, settings=self.settings, group=self.group_id,
                       group_label=self.group_name, entry=self.id)

    def stand_in(self):
        """What a note names when this entry is asked for and none of its models
        can answer (never sent a request: it has no model)."""
        return Backend(id=self.id, kind="ollama", label=self.group_name, url=self.url,
                       settings=self.settings, group=self.group_id,
                       group_label=self.group_name, entry=self.id)


@dataclass(frozen=True)
class Resolution:
    """What a requested backend id comes to (BackendConfig.resolve).

    backend set        - it answers: a fixed backend, or one of an auto entry's
                         models (on its current list, or on its last list while
                         its server is down - then the fallback rules apply)
    entry set          - the request names an auto entry but none of its models
                         may answer: its placeholder, a model that cannot be
                         checked while the server is down, or one whose
                         capabilities could not be read. Nothing is sent to the
                         server; `reason` says why.
    neither            - not configured (the default answers, with a note)."""
    backend: object = None
    entry: object = None
    reason: str = ""


@dataclass(frozen=True)
class AutoList:
    """auto_models(): an auto entry's models, as the server lists them now.

    ok         - the server answered GET /api/tags
    models     - the tool-capable models offered (filtered, ordered, capped); when
                 not ok, those of the server's LAST list (stale=True), for routing
    unchecked  - listed and not filtered out, but capabilities unknown (an
                 /api/show that failed or is still running)
    reason     - not ok: why; ok with no models: why none"""
    ok: bool
    models: tuple = ()
    unchecked: tuple = ()
    reason: str = ""
    stale: bool = False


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
    backends: tuple = (CLAUDE,)    # the FIXED backends (each answers as configured)
    default_id: str = "claude"
    ollama: OllamaSettings = DEFAULT_OLLAMA
    openai: OpenAISettings = DEFAULT_OPENAI
    omen_control_from_boxes: bool = False
    knowledge_capture: bool = True     # "knowledge": {"capture": ..} - see the module doc
    knowledge_inject: bool = True
    path: str = ""
    error: str = ""            # non-empty: the file was broken and this is the fallback
    warnings: tuple = ()
    fallback_id: str = ""      # answers when a local backend is not available ("" = none)
    auto: tuple = ()           # AutoModels entries ("models": "auto")
    entries: tuple = ()        # every entry in config order (() = just `backends`)

    def get(self, backend_id):
        """The FIXED backend with this id, in any case (fold_id), or None (an auto
        entry's model: resolve())."""
        if not isinstance(backend_id, str):
            return None
        want = fold_id(backend_id)
        for b in self.backends:
            if b.id == want:
                return b
        return None

    @property
    def all_entries(self):
        """Every entry, fixed and auto, in config order."""
        return self.entries or self.backends

    def auto_entry(self, entry_id):
        return next((a for a in self.auto if a.id == entry_id), None)

    def auto_entry_for(self, requested):
        """-> (auto entry, model) for "<entry id>:<model>", (entry, None) for the
        entry's own id (its placeholder), else (None, None). Any case: `model` is
        the id's model part lower-cased (fold_id) - the listed name it stands for
        is found case-insensitively (_listed_as). Ids never overlap (parse_config
        refuses an id that starts with an auto entry's "<id>:")."""
        if not isinstance(requested, str):
            return None, None
        want = fold_id(requested)
        for a in self.auto:
            if want == a.id:
                return a, None
            if want.startswith(a.id + ":"):
                return a, want[len(a.id) + 1:]
        return None, None

    def names_auto(self, requested):
        """True when `requested` names an auto entry: its own id (the placeholder)
        or "<entry id>:<model>" with a model name its list COULD hold - the shape
        only, in any case, nothing is read. The web bridge labels such a reply with
        the id itself, whatever its own (separate, possibly stale) cache says: the
        brain sends a note naming the backend that answers whenever it is not that
        one, and says nothing when it is."""
        entry, model = self.auto_entry_for(requested)
        return entry is not None and (model is None or entry.model_ok(model))

    @property
    def default(self):
        return self.get(self.default_id) or self.backends[0]

    def select(self, requested=None):
        """The requested FIXED backend if it is configured, else the default (an
        auto entry's model is resolved by resolve(), which may read its list)."""
        if isinstance(requested, str) and requested.strip():
            b = self.get(requested.strip())
            if b is not None:
                return b
        return self.default

    def resolve(self, requested, refresh=True, timeout=None, ttl=None):
        """What `requested` comes to -> Resolution (see there).

        A fixed id is that backend. "<auto entry>:<model>" is that model only if
        it is on the entry's current list (refresh=True re-reads a cached list
        once when the model is not on it; refresh=False never touches the
        network); while the server is down, a model on its last list still
        resolves, and the fallback rules then apply. Either is matched in any
        case (fold_id): the backend's id is the lower-case one, its model the
        name exactly as listed. Never raises."""
        want = requested.strip() if isinstance(requested, str) else ""
        if not want:
            return Resolution()
        b = self.get(want)
        if b is not None:
            return Resolution(backend=b)
        entry, model = self.auto_entry_for(want)
        if entry is None:
            return Resolution()
        try:
            return _resolve_auto(entry, model, refresh,
                                 PROBE_TIMEOUT_S if timeout is None else timeout,
                                 PROBE_TTL_S if ttl is None else ttl)
        except Exception as e:  # noqa: BLE001 - a bug here must never cost a prompt its answer
            _log.exception("resolving %r failed", want)
            return Resolution(entry=entry, reason=f"its model list could not be read "
                                                  f"({type(e).__name__})")

    def for_group(self, group, refresh=True, timeout=None, ttl=None):
        """The backend id that answers for a GROUP (retro_chat 0.17.0+ asks for one
        by "@<group>": the user picks SPARK, RTX 5090 or Claude at start-up, the
        site's Chat tab segments), or "" when no entry is in that group.

        The first entry of the group, in config order. A fixed entry is its id;
        an auto entry is its first listed model (the list's order: "include"
        patterns, then name) - or, with no model listed, the entry's own id, its
        placeholder, which resolve() turns into the fallback with a note.
        The group is matched in any case, like an id. refresh=False never
        touches the network. Never raises."""
        if not isinstance(group, str) or not group:
            return ""
        group = fold_id(group)
        for e in self.all_entries:
            if e.group_id != group:
                continue
            if isinstance(e, AutoModels):
                try:
                    al = auto_models(e, PROBE_TIMEOUT_S if timeout is None else timeout,
                                     PROBE_TTL_S if ttl is None else ttl,
                                     cached_only=not refresh)
                except Exception:  # noqa: BLE001 - routing must never cost a prompt its answer
                    _log.exception("listing %s's models for group %r failed", e.id, group)
                    al = None
                if al is not None and al.models:
                    return e.row_id(al.models[0])
            return e.id
        return ""

    @property
    def fallback(self):
        """The configured fallback backend (always a non-local one), or None."""
        b = self.get(self.fallback_id) if self.fallback_id else None
        return b if b is not None and not b.is_local else None

    def fallback_for(self, backend):
        """The backend that answers instead when `backend` - a LOCAL one - is not
        available, or None: no fallback configured, or `backend` is not local
        (one hop only: the fallback itself never falls back)."""
        fb = self.fallback
        if fb is None or backend is None or not getattr(backend, "is_local", False):
            return None
        return fb if fb.id != backend.id else None

    def summary(self):
        """One log line: every backend, the default (and the fallback) marked."""
        parts = []
        for b in self.all_entries:
            if isinstance(b, AutoModels):
                what = f"ollama models: auto @ {b.url}, tool-capable"
                if b.include:
                    what += f", include {' '.join(b.include)}"
                if b.exclude:
                    what += f", exclude {' '.join(b.exclude)}"
                what += f", at most {b.max_models}"
                parts.append(f"{b.id} [{what}]")
                continue
            what = b.kind if b.kind == "claude" else f"{b.kind} {b.model} @ {b.url}"
            if b.kind == "openai":
                what += f", key file {b.key_file}" if b.key_file else ", no key"
            star = " (default)" if b.id == self.default_id else ""
            parts.append(f"{b.id} [{what}]{star}")
        line = "; ".join(parts)
        if self.fallback is not None:
            line += f" - a local model that is not available falls back to {self.fallback_id}"
        return line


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


def _openai_settings(raw, base, where):
    """OpenAISettings from `raw` (a dict that may hold any of its fields)."""
    changes = {}
    if "timeout_s" in raw:
        changes["timeout_s"] = _number(raw["timeout_s"], 5, 3600, f"{where}.timeout_s")
    if "max_tool_rounds" in raw:
        changes["max_tool_rounds"] = _number(raw["max_tool_rounds"], 1, 50,
                                             f"{where}.max_tool_rounds", integer=True)
    if "max_tokens" in raw:
        if raw["max_tokens"] in (None, 0):
            changes["max_tokens"] = 0
        else:
            changes["max_tokens"] = _number(raw["max_tokens"], 64, 1048576,
                                            f"{where}.max_tokens", integer=True)
    if "context_tokens" in raw:
        changes["context_tokens"] = _number(raw["context_tokens"], 4096, 1048576,
                                            f"{where}.context_tokens", integer=True)
    if "allow_confirm" in raw:
        changes["allow_confirm"] = _bool(raw["allow_confirm"], f"{where}.allow_confirm")
    if "host_file_tools" in raw:
        changes["host_file_tools"] = _bool(raw["host_file_tools"], f"{where}.host_file_tools")
    return dataclasses.replace(base, **changes) if changes else base


_URL_EXAMPLE = {"ollama": "http://host:11434", "openai": "http://host:8080"}


def _url(value, where, kind="ollama"):
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where} is required for an {kind} backend")
    try:
        u = urlsplit(value.strip())
        _ = u.port               # raises ValueError on a bad port
    except ValueError as e:
        raise ConfigError(f"{where} is not a valid URL ({e})") from None
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ConfigError(f"{where} must look like {_URL_EXAMPLE.get(kind, _URL_EXAMPLE['ollama'])}")
    if u.username or u.password:
        raise ConfigError(f"{where} must not carry credentials")
    if u.path not in ("", "/") or u.query or u.fragment:
        raise ConfigError(f"{where} must be the server root, with no path")
    return f"{u.scheme}://{u.netloc}"


def _key_file(value, where):
    """An openai backend's key_file: absent/null/"" = no key; otherwise an absolute
    path (~ expanded). The file itself is NOT read here (see read_key_file)."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ConfigError(f"{where} must be a path (a string)")
    text = value.strip()
    if not text:
        return ""
    if _CONTROL_RE.search(text):
        raise ConfigError(f"{where} must not contain control characters")
    path = os.path.expanduser(text)
    if not os.path.isabs(path):
        raise ConfigError(f"{where} must be an absolute path or start with ~/")
    return os.path.normpath(path)


_MODEL_EXAMPLE = {"ollama": "an Ollama model, e.g. qwen3:14b",
                  "openai": "the model the server serves, e.g. deepseek-v4.1-flash"}


def _group(raw, where):
    """An entry's "group": absent/null/"" = the default (its id); otherwise the
    site's rule [a-z0-9_-]{1,40} exactly - anything else would make the site
    refuse the whole backend list."""
    value = raw.get("group")
    if value is None or value == "":
        return ""
    if not isinstance(value, str) or not GROUP_RE.fullmatch(value):
        raise ConfigError(f"{where}.group must match [a-z0-9_-]{{1,40}}")
    return value


def _group_label(raw, where):
    """An entry's "groupLabel": one line, at most 40 characters ("" = its label)."""
    value = raw.get("groupLabel")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ConfigError(f"{where}.groupLabel must be a string")
    return " ".join(_CONTROL_RE.sub(" ", value).split())[:GROUP_LABEL_MAX].strip()


def _patterns(raw, key, where):
    """"include"/"exclude": a list of fnmatch patterns on the model name."""
    value = raw.get(key)
    if value is None:
        return ()
    if (not isinstance(value, list) or len(value) > AUTO_PATTERNS_MAX
            or not all(isinstance(p, str) and p.strip() and len(p) <= AUTO_PATTERN_MAX_LEN
                       and not _CONTROL_RE.search(p) for p in value)):
        raise ConfigError(f"{where}.{key} must be a list of model-name patterns, e.g. "
                          f"[\"qwen3*\", \"gemma4:*\"] (at most {AUTO_PATTERNS_MAX})")
    return tuple(p.strip() for p in value)


_AUTO_ONLY = ("include", "exclude", "max_models")


def _auto_entry(raw, where, bid, url, base_settings):
    """An ollama entry with "models": "auto"."""
    if len(bid) > AUTO_ID_MAX:
        raise ConfigError(f"{where}.id: an entry with \"models\": \"auto\" may be at most "
                          f"{AUTO_ID_MAX} characters (its rows are \"{bid[:12]}...:<model>\", "
                          f"at most 80)")
    group = _group(raw, f"{where} ({bid})")
    if not GROUP_RE.fullmatch(group or bid):
        raise ConfigError(f"{where} ({bid}): an entry with \"models\": \"auto\" needs a \"group\" "
                          f"([a-z0-9_-]{{1,40}}) - its id cannot be one, and without a group "
                          f"each of its models would be a group of its own")
    max_models = AUTO_MAX_MODELS
    if raw.get("max_models") is not None:
        max_models = _number(raw["max_models"], 1, AUTO_MAX_MODELS_LIMIT,
                             f"{where} ({bid}).max_models", integer=True)
    host = host_of(url) or url
    return AutoModels(id=bid, label=_label(raw.get("label"), f"Ollama on {host}"), url=url,
                      settings=_settings(raw, base_settings, f"{where} ({bid})"),
                      group=group, group_label=_group_label(raw, f"{where} ({bid})"),
                      include=_patterns(raw, "include", f"{where} ({bid})"),
                      exclude=_patterns(raw, "exclude", f"{where} ({bid})"),
                      max_models=max_models)


def _backend(raw, index, base_settings, base_openai=DEFAULT_OPENAI, warnings=None):
    where = f"backends[{index}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be an object")
    bid = raw.get("id")
    if not isinstance(bid, str) or not ID_RE.fullmatch(bid):
        raise ConfigError(f"{where}.id must match [a-z0-9:._/-]{{1,80}}")
    kind = raw.get("kind")
    if kind not in KINDS:
        raise ConfigError(f"{where} ({bid}): kind must be one of {', '.join(KINDS)}")
    models = raw.get("models")
    if models is not None:
        if kind != "ollama":
            raise ConfigError(f"{where} ({bid}): \"models\": \"auto\" is for an ollama entry")
        if models != "auto":
            raise ConfigError(f"{where} ({bid}).models must be \"auto\" (or leave it out and "
                              f"name one \"model\")")
        if raw.get("model") is not None:
            raise ConfigError(f"{where} ({bid}): give \"model\" or \"models\": \"auto\", not both")
        return _auto_entry(raw, where, bid, _url(raw.get("url"), f"{where} ({bid}).url", kind),
                           base_settings)
    stray = [k for k in _AUTO_ONLY if raw.get(k) is not None]
    if stray and warnings is not None:
        warnings.append(f"{where} ({bid}): {', '.join(stray)} only apply to an entry with "
                        f"\"models\": \"auto\" - ignored")
    group = _group(raw, f"{where} ({bid})")
    group_label = _group_label(raw, f"{where} ({bid})")
    if kind == "claude":
        return Backend(id=bid, kind="claude", label=_label(raw.get("label"), "Claude"),
                       group=group, group_label=group_label)
    url = _url(raw.get("url"), f"{where} ({bid}).url", kind)
    model = raw.get("model")
    if not isinstance(model, str) or not _MODEL_RE.fullmatch(model.strip()):
        raise ConfigError(f"{where} ({bid}).model must name {_MODEL_EXAMPLE[kind]}")
    model = model.strip()
    host = host_of(url) or url
    label = _label(raw.get("label"), f"{model} on {host}")
    if kind == "openai":
        return Backend(id=bid, kind="openai", label=label, url=url, model=model,
                       settings=_openai_settings(raw, base_openai, f"{where} ({bid})"),
                       key_file=_key_file(raw.get("key_file"), f"{where} ({bid}).key_file"),
                       group=group, group_label=group_label)
    return Backend(id=bid, kind="ollama", label=label, url=url, model=model,
                   settings=_settings(raw, base_settings, f"{where} ({bid})"),
                   group=group, group_label=group_label)


def read_key_file(path):
    """-> (key, problem). Read an openai backend's bearer key from `path`.

    ("", "") when no key file is configured. Otherwise exactly one of the two is
    non-empty: the key (one line of printable ASCII, surrounding whitespace
    removed), or why it cannot be used - missing, not a regular file, readable or
    writable by other users (like ssh with a private key: such a key is treated
    as leaked, not used), empty, too large, or not a single-line key. NEVER
    raises, and the problem text names the path only, never anything read from
    the file."""
    if not path:
        return "", ""
    path = str(path)
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOCTTY", 0))
    except FileNotFoundError:
        return "", f"the key file {path} does not exist"
    except PermissionError:
        return "", f"the key file {path} cannot be read (permission denied)"
    except OSError as e:
        return "", f"the key file {path} cannot be read ({e.strerror or type(e).__name__})"
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return "", f"the key file {path} is not a regular file"
        if st.st_mode & 0o077:
            return "", (f"the key file {path} is open to other users (mode "
                        f"{st.st_mode & 0o777:03o}) - run: chmod 600 {path}")
        if st.st_size > KEY_FILE_MAX_BYTES:
            return "", f"the key file {path} is too large to hold a key"
        data = b""
        while len(data) <= KEY_FILE_MAX_BYTES:
            part = os.read(fd, 4096)
            if not part:
                break
            data += part
    except OSError as e:
        return "", f"the key file {path} cannot be read ({e.strerror or type(e).__name__})"
    finally:
        os.close(fd)
    if len(data) > KEY_FILE_MAX_BYTES:
        return "", f"the key file {path} is too large to hold a key"
    try:
        key = data.decode("ascii").strip()
    except UnicodeDecodeError:
        return "", f"the key file {path} does not hold a single-line key"
    if not key:
        return "", f"the key file {path} is empty"
    if not _KEY_RE.fullmatch(key):
        return "", f"the key file {path} does not hold a single-line key"
    return key, ""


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
    openai_raw = raw.get("openai")
    if openai_raw is None:
        openai = DEFAULT_OPENAI
    elif isinstance(openai_raw, dict):
        openai = _openai_settings(openai_raw, DEFAULT_OPENAI, "openai")
    else:
        raise ConfigError("openai must be an object")
    omen_raw = raw.get("omen")
    control = False
    if omen_raw is not None:
        if not isinstance(omen_raw, dict):
            raise ConfigError("omen must be an object")
        if "control_from_boxes" in omen_raw:
            control = _bool(omen_raw["control_from_boxes"], "omen.control_from_boxes")
    knowledge_raw = raw.get("knowledge")
    capture = inject = True
    if knowledge_raw is not None:
        if not isinstance(knowledge_raw, dict):
            raise ConfigError("knowledge must be an object")
        if "capture" in knowledge_raw:
            capture = _bool(knowledge_raw["capture"], "knowledge.capture")
        if "inject" in knowledge_raw:
            inject = _bool(knowledge_raw["inject"], "knowledge.inject")
    warnings = []
    if "backends" in raw:
        items = raw["backends"]
        if not isinstance(items, list) or not items:
            raise ConfigError("backends must be a non-empty list")
        found = []
        for i, item in enumerate(items):
            b = _backend(item, i, ollama, openai, warnings)
            if any(x.id == b.id for x in found):
                raise ConfigError(f"backend id {b.id!r} is listed twice")
            found.append(b)
        entries = tuple(found)
    else:
        entries = (CLAUDE,)
    autos = tuple(e for e in entries if isinstance(e, AutoModels))
    for a in autos:
        for e in entries:
            if e.id.startswith(a.id + ":"):
                raise ConfigError(f"backend id {e.id!r} collides with the models of {a.id!r} "
                                  f"(\"models\": \"auto\" - its rows are \"{a.id}:<model>\")")
    backends = tuple(e for e in entries if not isinstance(e, AutoModels))
    if not backends:
        raise ConfigError("at least one backend must be Claude or name one model - an entry "
                          "with \"models\": \"auto\" cannot be the default")
    ids = [b.id for b in backends]
    auto_ids = [a.id for a in autos]
    # "default", RETRO_BRAIN_BACKEND and "fallback" name an id in any case, as a
    # request does (fold_id); what is kept is the id itself
    default = raw.get("default")
    if default is None:
        default = "claude" if "claude" in ids else ids[0]
    elif isinstance(default, str) and fold_id(default) in auto_ids:
        raise ConfigError(f"default {default!r} has \"models\": \"auto\"; the default must be "
                          f"one fixed backend ({', '.join(ids)})")
    elif not isinstance(default, str) or fold_id(default) not in ids:
        raise ConfigError(f"default {default!r} is not one of the backends ({', '.join(ids)})")
    else:
        default = fold_id(default)
    override = (env.get(ENV_DEFAULT) or "").strip()
    if override:
        if fold_id(override) in ids:
            default = fold_id(override)
        elif fold_id(override) in auto_ids:
            warnings.append(f"{ENV_DEFAULT}={override!r} has \"models\": \"auto\", which cannot "
                            f"be the default - keeping default {default!r}")
        else:
            warnings.append(f"{ENV_DEFAULT}={override!r} names no configured backend "
                            f"- keeping default {default!r}")
    fallback = _fallback(raw.get("fallback"), entries, warnings)
    return BackendConfig(backends=backends, default_id=default, ollama=ollama, openai=openai,
                         omen_control_from_boxes=control, knowledge_capture=capture,
                         knowledge_inject=inject, path=str(path),
                         warnings=tuple(warnings), fallback_id=fallback, auto=autos,
                         entries=entries if autos else ())


def _fallback(value, backends, warnings):
    """The top-level "fallback": a backend id (named in any case), or "" for none.

    Not a string -> the file is broken (strict about values). A string naming no
    configured backend, or naming a local one (a fallback answers when a LOCAL
    model cannot, so it must be Claude - and one hop only) -> a WARNING and no
    fallback, leaving everything else in the file in force. `backends` may hold
    auto entries too (they are local)."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ConfigError("fallback must be a backend id (a string), e.g. \"claude\"")
    fb = value.strip()
    if not fb:
        return ""
    target = next((b for b in backends if b.id == fold_id(fb)), None)
    if target is None:
        warnings.append(f"fallback {fb!r} names no configured backend - a local model that is "
                        "not available will NOT fall back")
        return ""
    if target.is_local:
        warnings.append(f"fallback {fb!r} is a local model ({target.kind}); a fallback must be "
                        "Claude - a local model that is not available will NOT fall back")
        return ""
    return target.id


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
        if override and fold_id(override) != "claude":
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
# Reachability (for the site's model picker, and the brain's fallback)
# ---------------------------------------------------------------------------

_probe_cache = {}               # probe key -> (expires_monotonic, ok, models-or-error)
_silent = {}                    # probe key -> {"level", "why", "canary_ok_until"} (went silent)
_probe_lock = threading.Lock()

# "models": "auto" (never held together with _probe_lock)
_caps_cache = {}                # (url, name, digest) -> (expires_monotonic, caps | None | _FAILED)
_tags_last = {}                 # url -> the _Tags the server last answered with
_forced_at = {}                 # url -> when its list was last re-read for a miss
_answers_as = {}                # (entry id, url, folded name) -> the listed name its row id
                                #   last stood for (an id that moves to another name is logged)
_logged_once = set()
_auto_lock = threading.Lock()
_FAILED = object()              # /api/show did not answer usably (asked again after the TTL)


def clear_probe_cache():
    """Forget every probe answer, every "went silent" hold and every model list
    (and capability) the auto entries read."""
    with _probe_lock:
        _probe_cache.clear()
        _silent.clear()
    with _auto_lock:
        _caps_cache.clear()
        _tags_last.clear()
        _forced_at.clear()
        _answers_as.clear()
        _logged_once.clear()


def _cache_key(backend):
    """The probe cache's key for a local backend's SERVER (None for Claude)."""
    if backend.kind == "ollama":
        return backend.url
    if backend.kind == "openai":
        return ("openai", backend.url, backend.key_file)
    return None


def _model_key(backend):
    """The key of ONE model's own failure state - only for one of an auto entry's
    models, which share their server with the entry's other models (a fixed
    backend is one model on its server: the server's key is its key, as before).
    A model the server answered for and then failed - HTTP 404/500, an error in
    the stream, a silence - is held under this key, so the server's other models
    are still offered and the canary later asks THIS model (2026-12-01 review:
    one model that could not load marked every RTX 5090 model down, and any
    model's answer cleared a hung model's hold)."""
    if backend.kind == "ollama" and getattr(backend, "entry", ""):
        return ("ollama-model", backend.url, backend.model)
    return None


def _silence_key(backend):
    """Where `backend`'s "went silent" record lives (its model's, else its server's)."""
    return _model_key(backend) or _cache_key(backend)


def _model_held(backend):
    """-> why, while one of an auto entry's models is held down on its own (a
    request to it failed, or went silent, while its server answered), else ''."""
    key = _model_key(backend)
    if key is None:
        return ""
    with _probe_lock:
        hit = _probe_cache.get(key)
    if hit and hit[0] > time.monotonic() and not hit[1]:
        return hit[2]
    return ""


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


class HTTPStatusError(OSError):
    """A reply other than HTTP 200 ('HTTP <status> from <host:port>')."""

    def __init__(self, status, netloc):
        super().__init__(f"HTTP {status} from {netloc}")
        self.status = status


def _http_get(url, path, timeout, headers=None, method="GET", body=None):
    """GET <url><path> -> body bytes (HTTP 200 only), all within about `timeout`.
    method="POST" with `body` (bytes, JSON) is the canary's request."""
    u = urlsplit(url)
    https = u.scheme == "https"
    port = u.port or (443 if https else 80)
    sock = _connect(u.hostname, port, timeout)
    if https:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
    conn = http.client.HTTPConnection(u.hostname, port, timeout=timeout)
    conn.sock = sock
    try:
        hdrs = {"User-Agent": "retro-chat-brain", "Host": u.netloc, **(headers or {})}
        if body is not None:
            hdrs["Content-Type"] = "application/json"
        conn.request(method, path, body=body, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read(4 * 1024 * 1024)
        if resp.status != 200:
            raise HTTPStatusError(resp.status, u.netloc)
        return data
    finally:
        conn.close()


def _scrub(text, secret):
    """`text` with every copy of `secret` replaced - an error message may quote a
    request back, and a key must never reach a log line, a chat or an exception."""
    text = str(text)
    return text.replace(secret, "[key]") if secret else text


def _net_reason(e, elapsed):
    """A short, plain reason for a failed probe (`elapsed`: how long it took)."""
    if isinstance(e, ConnectionRefusedError):
        return "connection refused"
    if isinstance(e, (TimeoutError, socket.timeout)):
        return f"no answer after {elapsed:.1f} s"
    if isinstance(e, socket.gaierror):
        return "the host name does not resolve"
    return (str(e) or type(e).__name__)[:160]


class _Tags(dict):
    """What GET /api/tags listed: model name -> digest (for `in`; both its "name"
    and "model" fields count), and .models - the server's own list, in its order,
    as (name, digest) pairs with each name once."""

    def __init__(self):
        super().__init__()
        self.models = []


def _parse_tags(data):
    """A _Tags from GET /api/tags' JSON. Raises ValueError when it is not one."""
    if not isinstance(data, dict):
        raise ValueError("not an Ollama /api/tags reply")
    tags, seen = _Tags(), set()
    listed = data.get("models")
    for m in listed if isinstance(listed, list) else []:
        if not isinstance(m, dict):
            continue
        digest = m.get("digest") if isinstance(m.get("digest"), str) else ""
        names = [m[k] for k in ("name", "model") if isinstance(m.get(k), str) and m[k]]
        for n in names:
            tags.setdefault(n, digest)
        if names and names[0] not in seen:
            seen.add(names[0])
            tags.models.append((names[0], digest))
    return tags


def _probe_tags(url, timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S):
    """-> (ok, _Tags | error text). GET <url>/api/tags, cached."""
    now = time.monotonic()
    with _probe_lock:
        hit = _probe_cache.get(url)
        if hit and hit[0] > now:
            return hit[1], hit[2]
    t0 = time.monotonic()
    try:
        data = json.loads(_http_get(url, "/api/tags", timeout).decode("utf-8", "replace"))
        result = (True, _parse_tags(data))
    except (OSError, ValueError, http.client.HTTPException) as e:
        result = (False, _net_reason(e, time.monotonic() - t0)[:160])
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


def _served_models(data):
    """The model names an OpenAI-compatible GET /v1/models lists: data[].id and
    its aliases, plus the Ollama-style models[] list llama-server adds."""
    names = set()
    if not isinstance(data, dict):
        return names
    for m in data.get("data") or []:
        if isinstance(m, dict):
            if isinstance(m.get("id"), str):
                names.add(m["id"])
            names.update(a for a in m.get("aliases") or [] if isinstance(a, str))
    for m in data.get("models") or []:
        if isinstance(m, dict):
            names.update(m[k] for k in ("name", "model", "id") if isinstance(m.get(k), str))
    return names


def _openai_probe_once(url, key, timeout):
    """-> (ok, served model names | why not). GET /health (no key), then
    GET /v1/models with the key. Nothing returned or raised ever holds the key."""
    t0 = time.monotonic()
    try:
        try:
            _http_get(url, "/health", timeout)
        except HTTPStatusError as e:
            if e.status == 503:
                return False, "the model server is still loading its model (HTTP 503)"
            if e.status != 404:          # 404: a server with no /health - /v1/models decides
                return False, f"its /health answered HTTP {e.status}"
        try:
            body = _http_get(url, "/v1/models", timeout,
                             {"Authorization": f"Bearer {key}"} if key else None)
        except HTTPStatusError as e:
            if e.status in (401, 403):
                return False, f"the model server refused the key (HTTP {e.status})"
            return False, f"its /v1/models answered HTTP {e.status}"
        return True, _served_models(json.loads(body.decode("utf-8", "replace")))
    except (OSError, ValueError, http.client.HTTPException) as e:
        return False, _scrub(f"unreachable: {_net_reason(e, time.monotonic() - t0)}", key)


def _probe_openai(url, key_file="", timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S, cached_only=False):
    """-> (ok, served model names | why not), or None (cached_only, nothing cached).

    The key file is read on EVERY call (a fixed chmod or a rotated key takes
    effect at once; a key-file problem is never cached); what the server said
    is cached for `ttl` seconds per (server, key file)."""
    key, problem = read_key_file(key_file)
    if problem:
        return False, problem
    cache_key = ("openai", url, key_file)
    now = time.monotonic()
    with _probe_lock:
        hit = _probe_cache.get(cache_key)
        if hit and hit[0] > now:
            return hit[1], hit[2]
    if cached_only:
        return None
    result = _openai_probe_once(url, key, timeout)
    with _probe_lock:
        _probe_cache[cache_key] = (time.monotonic() + ttl, result[0], result[1])
    return result


def openai_reachable(url, model=None, key_file="", timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S):
    """True when the server answers, accepts the key and serves `model` (if given)."""
    ok, info = _probe_openai(url, key_file, timeout, ttl)
    return bool(ok and (model is None or model in info))


def _not_served(b, names):
    listed = ", ".join(sorted(names)[:4]) or "nothing"
    return f"{b.model} is not served by {b.server} (it serves: {listed})"[:200]


def backend_available(backend, timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S, cached_only=False):
    """-> (True, "") or (False, why): can this backend take a prompt right now?

    The brain's fallback asks this before it hands a prompt to a local model,
    so a server that is known to be down costs nothing per prompt. Claude is
    always available here (its accounts are the brain's own business). An
    Ollama backend: GET /api/tags answers and lists the model. An openai
    backend: the key file is usable, GET /health answers, GET /v1/models
    accepts the key and lists the model. Answers are cached for `ttl` seconds
    (shared with describe_for_site and mark_unavailable). A backend that went
    silent on a real request (mark_unavailable(silent=True)) must also answer
    a 1-token request (the canary) before it is available again. One of an auto
    entry's models is also held down on its own after its own failure (see
    _model_key) - its server's other models are not.
    cached_only=True -> None when the answer is not cached (nothing is sent)."""
    if backend.kind == "ollama":
        if cached_only:
            with _probe_lock:
                hit = _probe_cache.get(backend.url)
            if not hit or hit[0] <= time.monotonic():
                return None
        ok, info = _probe_tags(backend.url, timeout, ttl)
        if not ok:
            return False, f"unreachable: {info}"
        if not _model_listed(backend.model, info):
            return False, f"{backend.model} is not on {backend.server}"
        held = _model_held(backend)
        if held:
            return False, held
        return _after_silence(backend, cached_only)
    if backend.kind == "openai":
        got = _probe_openai(backend.url, backend.key_file, timeout, ttl, cached_only)
        if got is None:
            return None
        ok, info = got
        if not ok:
            return False, info
        if backend.model not in info:
            return False, _not_served(backend, info)
        return _after_silence(backend, cached_only)
    return True, ""


def _silent_hold(level):
    """How long a backend that went silent `level` times in a row is skipped."""
    return min(SILENT_HOLD_S * 2 ** max(level - 1, 0), SILENT_HOLD_MAX_S)


def _after_silence(backend, cached_only=False, timeout=None):
    """(True, "") unless `backend` went silent on a real request and has not
    answered one since: then the canary - ONE request for one token - must
    answer within CANARY_TIMEOUT_S. A canary that passes lets prompts through
    for PROBE_TTL_S (the next real answer clears the record: mark_answered); one
    that fails holds the backend down again, for twice as long. One of an auto
    entry's models has a record of its own (_silence_key): its canary asks THAT
    model, and another model's answer does not clear it."""
    key = _silence_key(backend)
    with _probe_lock:
        rec = _silent.get(key)
        if rec is None or rec.get("canary_ok_until", 0.0) > time.monotonic():
            return True, ""
    if cached_only:
        return None
    ok, why = _canary(backend, CANARY_TIMEOUT_S if timeout is None else timeout)
    with _probe_lock:
        rec = _silent.get(key)
        if rec is None:                    # a real answer arrived meanwhile
            return True, ""
        if ok:
            rec["canary_ok_until"] = time.monotonic() + PROBE_TTL_S
            return True, ""
    mark_unavailable(backend, why, silent=True)
    return False, why


def _canary(backend, timeout):
    """-> (ok, why not). One real request through the completion path - a
    one-word prompt, at most ONE token back, not streamed - all within about
    `timeout` seconds. /health and the model list are served by a thread that
    answers even while every slot is taken or the model loop has hung; this is
    not. Nothing returned ever holds the key."""
    key = ""
    if backend.kind == "openai":
        key, problem = read_key_file(backend.key_file)
        if problem:
            return False, problem
        path = "/v1/chat/completions"
        payload = {"model": backend.model, "max_tokens": 1, "stream": False,
                   "messages": [{"role": "user", "content": "Say ok."}]}
        headers = {"Authorization": f"Bearer {key}"} if key else None
    else:
        s = backend.settings
        options = {"num_predict": 1}
        if getattr(s, "num_ctx", 0):
            options["num_ctx"] = s.num_ctx      # another num_ctx would make Ollama reload the model
        path = "/api/chat"
        payload = {"model": backend.model, "stream": False, "options": options,
                   "keep_alive": getattr(s, "keep_alive", "30m"),
                   "messages": [{"role": "user", "content": "Say ok."}]}
        headers = None
    t0 = time.monotonic()
    try:
        _http_get(backend.url, path, timeout, headers, method="POST",
                  body=json.dumps(payload).encode("utf-8"))
        return True, ""
    except HTTPStatusError as e:
        if e.status in (429, 503):
            return False, f"busy: a 1-token test request got HTTP {e.status}"
        if e.status in (401, 403):
            return False, f"the model server refused the key (HTTP {e.status})"
        return False, f"a 1-token test request got HTTP {e.status}"
    except (TimeoutError, socket.timeout):
        return False, (f"it answers its health check but not a request: a 1-token test "
                       f"request got nothing back in {time.monotonic() - t0:.1f} s")
    except (OSError, ValueError, http.client.HTTPException) as e:
        return False, _scrub(f"unreachable: {_net_reason(e, time.monotonic() - t0)}", key)


def mark_unavailable(backend, why, ttl=PROBE_TTL_S, silent=False, server=False):
    """Record that a request to `backend` just failed as unavailable, so the next
    prompts (and the site's picker in this process) see it as down for `ttl`
    seconds instead of each waiting for the same failure.

    silent=True: the request got nothing back for its whole timeout. Such a
    server's probes still answer, so it is held down for SILENT_HOLD_S - twice
    that for each silence in a row, at most SILENT_HOLD_MAX_S - and must pass
    the canary before it gets a prompt again.

    One of an auto entry's models (backend.entry set) shares its server with the
    entry's other models, so WHAT failed decides what is held: server=True - the
    server itself could not be reached (connection refused, timed out or
    dropped, the host name not resolving) - marks the server down, every model
    on it; otherwise (the default: the server answered and this model's request
    failed - HTTP 404/500, an error in the stream - or went silent) only this
    model is held, and its silence record is its own. A fixed backend is one
    model on its server and is always marked as a whole, exactly as before."""
    server_key = _cache_key(backend)
    if server_key is None:
        return
    key = server_key
    if silent or not server:
        key = _model_key(backend) or server_key
    why = " ".join(str(why).split())[:160]
    with _probe_lock:
        if silent:
            rec = _silent.setdefault(key, {"level": 0})
            rec["level"] += 1
            rec["why"] = why
            rec.pop("canary_ok_until", None)
            ttl = max(ttl, _silent_hold(rec["level"]))
        _probe_cache[key] = (time.monotonic() + ttl, False, why)


def mark_answered(backend):
    """A request to `backend` got an answer back: forget that it went silent (for
    one of an auto entry's models: that model's record only)."""
    key = _silence_key(backend)
    if key is not None:
        with _probe_lock:
            _silent.pop(key, None)


def silent_level(backend):
    """How many times in a row `backend` went silent (0: it is answering)."""
    key = _silence_key(backend)
    with _probe_lock:
        rec = _silent.get(key) if key is not None else None
        return rec["level"] if rec else 0


# ---------------------------------------------------------------------------
# "models": "auto" - an Ollama server's tool-capable models, read live
# ---------------------------------------------------------------------------

def _log_once(key, level, msg, *args):
    """Log `msg` the first time `key` is seen (a list read every minute must not
    repeat the same line every minute)."""
    with _auto_lock:
        if key in _logged_once:
            return
        if len(_logged_once) >= 2048:
            _logged_once.clear()
        _logged_once.add(key)
    _log.log(level, msg, *args)


def _natural(name):
    """A sort key that puts qwen3:8b before qwen3:14b (str and int alternate, so
    two keys always compare like with like)."""
    return [int(t) if t.isdecimal() else t for t in re.split(r"(\d+)", name)]


def _show_one(url, name, digest, timeout, ttl):
    """POST /api/show for one model -> its capabilities (a sorted tuple), None (an
    Ollama too old to report them) or _FAILED. The answer is cached HERE, so one
    that arrives after the caller stopped waiting still counts the next time."""
    t0 = time.monotonic()
    try:
        # "name" too: Ollama before "model" was accepted here reads only that one
        body = json.dumps({"model": name, "name": name}).encode("utf-8")
        data = json.loads(_http_get(url, "/api/show", timeout, method="POST", body=body)
                          .decode("utf-8", "replace"))
        if not isinstance(data, dict):
            raise ValueError("not an /api/show reply")
        caps = data.get("capabilities")
        if caps is None:
            value, life = None, CAPS_UNKNOWN_TTL_S
        elif isinstance(caps, list):
            value = tuple(sorted({c.strip().lower() for c in caps if isinstance(c, str)}))
            life = math.inf        # a digest is one build of a model: what it can do stays
        else:
            raise ValueError("its capabilities are not a list")
    except (OSError, ValueError, http.client.HTTPException) as e:
        _log_once(("show", url, name, type(e).__name__), logging.WARNING,
                  "cannot read what %s on %s can do (POST /api/show: %s) - not offered for now",
                  name, host_of(url), _net_reason(e, time.monotonic() - t0))
        value, life = _FAILED, ttl
    with _auto_lock:
        if len(_caps_cache) >= CAPS_CACHE_MAX:
            _caps_cache.clear()
        _caps_cache[(url, name, digest)] = (time.monotonic() + life, value)
    return value


def _capabilities(url, cands, fetch, timeout, ttl):
    """{name: capabilities | None} for the (name, digest) pairs in `cands` whose
    answer is known. `fetch` asks the server for the rest - in parallel, waiting
    about two timeouts at most - otherwise they are left out (unchecked)."""
    now = time.monotonic()
    out, todo = {}, []
    with _auto_lock:
        for name, digest in cands:
            hit = _caps_cache.get((url, name, digest))
            if hit and hit[0] > now:
                if hit[1] is not _FAILED:
                    out[name] = hit[1]
            else:
                todo.append((name, digest))
    if todo and fetch:
        ex = ThreadPoolExecutor(max_workers=min(4, len(todo)), thread_name_prefix="ollama-show")
        try:
            futures = {ex.submit(_show_one, url, n, d, timeout, ttl): n for n, d in todo}
            done, _ = _wait_futures(futures, timeout=2 * timeout + 1)
            for f in done:
                try:
                    value = f.result()
                except Exception:  # noqa: BLE001 - one model's answer must not cost the list
                    _log.exception("reading what %s can do failed", futures[f])
                    continue
                if value is not _FAILED:
                    out[futures[f]] = value
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    return out


def _pattern_hit(name, pattern):
    """Does the include/exclude `pattern` match the model `name`? Case aside
    (fold_id on both), like the row id the name forms: "exclude": ["qwen3:8b"]
    also leaves out Qwen3:8b, which would otherwise be offered AS
    rtx5090:qwen3:8b - the very id the operator excluded."""
    return fnmatchcase(fold_id(name), fold_id(pattern))


def _listed_as(names, model):
    """The name in `names` (as the server lists them) that `model` - a requested
    id's model part, in any case - stands for, or None. Names that differ only in
    case are one id: the one already in lower case wins, else the first listed.
    An entry's offered list holds one name per id (_one_per_id makes the same
    choice); its unchecked list may hold both."""
    want = fold_id(model)
    hits = [n for n in names if fold_id(n) == want]
    if not hits:
        return None
    return want if want in hits else hits[0]


def _one_per_id(entry, names):
    """`names` (in the server's order) with ONE name per row id. Two names that
    differ only in case would share "<entry>:<name lower-cased>"; offering both
    would give the site two rows with one id and route that id to either. The
    name already in lower case is kept, else the first listed (_listed_as), and
    the clash is logged once.

    `names` holds only the models known to use tools, so while the lower-case
    twin's /api/show is still out (or failed) the other twin answers for the id,
    and the id moves to the lower-case one once its capabilities are known - and
    back if a re-pull leaves it without tools (or unread). An id that comes to
    stand for another listed name (that, or a model re-pulled under another
    case) is logged each time it happens (_answers_as)."""
    by_id = {}
    for n in names:
        by_id.setdefault(fold_id(n), []).append(n)
    out, moved = [], []
    for key, same in by_id.items():
        kept = _listed_as(same, key)
        if len(same) > 1:
            _log_once(("case", entry.id, tuple(sorted(same))), logging.WARNING,
                      "%s: the models %s on %s differ only in case and would share the id %r "
                      "- offering %r only", entry.id, ", ".join(repr(n) for n in same),
                      entry.server, entry.row_id(kept), kept)
        out.append(kept)
    with _auto_lock:
        if len(_answers_as) >= 4096:
            _answers_as.clear()
        for kept in out:
            slot = (entry.id, entry.url, fold_id(kept))
            was = _answers_as.get(slot)
            if was is not None and was != kept:
                moved.append((was, kept))
            _answers_as[slot] = kept
    for was, kept in moved:
        _log.warning("%s: the id %r now answers with the model %r on %s (until now %r) - their "
                     "names differ only in case", entry.id, entry.row_id(kept), kept,
                     entry.server, was)
    return out


def _expand(entry, tags, fetch, timeout, ttl):
    """-> (models, unchecked, why none): what `entry` offers from one /api/tags list."""
    server = entry.server
    cands, filtered = [], 0
    for name, digest in tags.models:
        if not entry.model_ok(name):
            _log_once(("name", entry.id, name), logging.WARNING,
                      "%s: the model %r on %s is not offered - %r is not a valid backend id "
                      "(a-z 0-9 : . _ / -, at most 80 characters, the name lower-cased)",
                      entry.id, name[:100], server, entry.row_id(name)[:120])
            continue
        if entry.include and not any(_pattern_hit(name, p) for p in entry.include):
            filtered += 1
            continue
        if any(_pattern_hit(name, p) for p in entry.exclude):
            filtered += 1
            continue
        cands.append((name, digest))
    caps = _capabilities(entry.url, cands, fetch, timeout, ttl)
    keep, unchecked, old = [], [], False
    for name, _ in cands:
        if name not in caps:
            unchecked.append(name)
        elif caps[name] is None:
            old = True
            keep.append(name)
        elif "tools" in caps[name] and "embedding" not in caps[name]:
            keep.append(name)
    if old:
        _log_once(("old", entry.url), logging.WARNING,
                  "Ollama on %s does not say what its models can do (older than 0.6?) - "
                  "offering them without checking that they can use tools", server)
    keep = _one_per_id(entry, keep)
    # by name as the ids read (case aside), the listed name last only to make it total
    if entry.include:
        def rank(n):
            first = next((i for i, p in enumerate(entry.include) if _pattern_hit(n, p)), 0)
            return first, _natural(fold_id(n)), n
    else:
        def rank(n):
            return 0, _natural(fold_id(n)), n
    keep.sort(key=rank)
    if len(keep) > entry.max_models:
        _log_once(("cap", entry.id, len(keep), entry.max_models), logging.INFO,
                  "%s: %d models on %s can use tools - offering the first %d (max_models)",
                  entry.id, len(keep), server, entry.max_models)
        keep = keep[:entry.max_models]
    why = ""
    if not keep:
        if not tags.models:
            why = f"{server} has no models"
        elif not cands and filtered:
            why = f"no model on {server} matches its include/exclude patterns"
        elif not cands:
            why = f"none of the model names on {server} can be offered (not valid backend ids)"
        elif unchecked:
            why = f"what the models on {server} can do could not be read"
        else:
            why = f"none of the models on {server} can use tools (the brain needs tool calls)"
    return tuple(keep), tuple(unchecked), why


def _reread_if_up(url):
    """Drop a cached "up" /api/tags answer so the next read asks the server again -
    at most every AUTO_FORCED_REFRESH_S per server, and never a "down" one (a
    server marked down after a failed request stays down for its window)."""
    now = time.monotonic()
    with _auto_lock:
        if now - _forced_at.get(url, -math.inf) < AUTO_FORCED_REFRESH_S:
            return
        _forced_at[url] = now
    with _probe_lock:
        hit = _probe_cache.get(url)
        if hit and hit[1]:
            del _probe_cache[url]


def auto_models(entry, timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S, cached_only=False, force=False):
    """`entry`'s models -> AutoList (or None: cached_only and nothing cached).

    GET /api/tags (cached `ttl` seconds, shared with every other probe of that
    server), then POST /api/show for each model whose capabilities are not
    known yet (cached per name + digest). force=True reads a cached "up" list
    again (at most every AUTO_FORCED_REFRESH_S). While the server is down the
    models of its last list come back too (stale=True), for routing only."""
    url = entry.url
    if force and not cached_only:
        _reread_if_up(url)
    if cached_only:
        with _probe_lock:
            hit = _probe_cache.get(url)
        if not hit or hit[0] <= time.monotonic():
            return None
        ok, info = hit[1], hit[2]
    else:
        ok, info = _probe_tags(url, timeout, ttl)
    if ok and isinstance(info, _Tags):
        with _auto_lock:
            _tags_last[url] = info
        models, unchecked, why = _expand(entry, info, not cached_only, timeout, ttl)
        return AutoList(ok=True, models=models, unchecked=unchecked, reason=why)
    reason = f"unreachable: {info}" if not ok else "unreachable: not an Ollama /api/tags reply"
    with _auto_lock:
        last = _tags_last.get(url)
    if last is None:
        return AutoList(ok=False, reason=reason)
    models, unchecked, _ = _expand(entry, last, False, timeout, ttl)
    return AutoList(ok=False, models=models, unchecked=unchecked, reason=reason, stale=True)


def _why_no_model(al):
    """Why an auto entry's own id (its placeholder) cannot answer."""
    if al is None:
        return "its models have not been listed yet"
    if not al.ok or not al.models:
        return al.reason or "it offers no model"
    return "no model was picked - choose one of its models"


def _resolve_auto(entry, model, refresh, timeout, ttl):
    """BackendConfig.resolve() for an id naming `entry` (model None = the entry
    itself). `model` is matched against the list in any case, and the backend
    answers with the name exactly as listed (_listed_as)."""
    if model is None:
        return Resolution(entry=entry, reason=_why_no_model(
            auto_models(entry, timeout, ttl, cached_only=not refresh)))
    if not entry.model_ok(model):
        return Resolution()
    al = auto_models(entry, timeout, ttl, cached_only=not refresh)
    name = _listed_as(al.models, model) if al is not None else None
    if name is not None:
        return Resolution(backend=entry.backend_for(name))
    if refresh and al is not None and al.ok:
        al = auto_models(entry, timeout, ttl, force=True)       # once: the list may be old
        name = _listed_as(al.models, model)
        if name is not None:
            return Resolution(backend=entry.backend_for(name))
    if al is None:
        return Resolution(entry=entry, reason="its models have not been listed yet")
    name = _listed_as(al.unchecked, model)
    if name is not None:
        return Resolution(entry=entry, reason=f"what {name} can do could not be read")
    if al.ok:
        return Resolution()        # the server answered and does not offer it: not configured
    return Resolution(entry=entry, reason=al.reason)


def _auto_rows(entry, al, probe):
    """An auto entry's rows for the site: one per model, or ONE placeholder."""
    group = {"group": entry.group_id, "groupLabel": entry.group_name}
    if al is not None and al.ok and al.models:
        state = (True, "ok") if probe else (None, "not probed (the last list read)")
        return [{"id": entry.row_id(m), "label": m, "kind": "ollama", "reachable": state[0],
                 "detail": state[1], **group, "model": m} for m in al.models]
    if not probe and al is None:
        why = "not probed: its models are listed only when the server is asked"
    else:
        why = _why_no_model(al)
    return [{"id": entry.id, "label": entry.group_name, "kind": "ollama", "reachable": False,
             "detail": why, **group}]


def _run_parallel(jobs):
    """{key: fn(*args)} for {key: (fn, args)}, run in threads."""
    if not jobs:
        return {}
    keys = sorted(jobs, key=repr)
    with ThreadPoolExecutor(max_workers=min(8, len(keys))) as ex:
        return dict(zip(keys, ex.map(lambda k: jobs[k][0](*jobs[k][1]), keys)))


def describe_for_site(cfg=None, probe=True, timeout=PROBE_TIMEOUT_S, ttl=PROBE_TTL_S):
    """[{id, label, kind, reachable, detail [, group, groupLabel, model]}] in config order.

    Claude is always reported reachable (the brain's own accounts decide; it is
    not probed). An Ollama backend is reachable when its server answers
    GET /api/tags within `timeout` AND lists the backend's model; an openai
    backend when its key file is usable, its server answers GET /health and
    GET /v1/models accepts the key AND lists the model. Results are cached per
    server for `ttl` seconds, and the servers are probed in parallel, so a call
    costs at most about `timeout` seconds (two for an openai server that is up
    but slow, plus about two for an auto entry's /api/show calls the first time
    it sees a model). probe=False reports reachable=None for every local backend
    without touching the network.

    An entry with "models": "auto" is one row per tool-capable model it offers
    (id "<entry>:<model>" with the name lower-cased, label and model = the
    model's name as listed, with its group),
    or ONE placeholder row (id = the entry's id, label = its group label,
    reachable False) when the server does not answer or offers none. A fixed
    entry carries "group"/"groupLabel" only when the config names them (the
    defaults - its id and label - are the site's own)."""
    cfg = cfg or load_config()
    entries = cfg.all_entries
    results = {}
    if probe:
        jobs = {}
        for b in entries:
            if b.kind == "ollama":      # a fixed model or an auto entry: one /api/tags per server
                jobs.setdefault(("ollama", b.url), (_probe_tags, (b.url, timeout, ttl)))
            elif b.kind == "openai":
                jobs.setdefault(("openai", b.url, b.key_file),
                                (_probe_openai, (b.url, b.key_file, timeout, ttl)))
        results.update(_run_parallel(jobs))
        # the servers' lists are cached now: only an unseen model's /api/show goes out
        results.update(_run_parallel({("auto", a.id): (auto_models, (a, timeout, ttl))
                                      for a in cfg.auto}))
    out = []
    for b in entries:
        if isinstance(b, AutoModels):
            al = results.get(("auto", b.id)) if probe else auto_models(b, cached_only=True)
            out.extend(_auto_rows(b, al, probe))
            continue
        row = b.as_site()
        if b.kind == "claude":
            row.update(reachable=True, detail="answered by the brain's Claude accounts")
        elif not probe:
            row.update(reachable=None, detail="not probed")
        elif b.kind == "ollama":
            ok, info = results[("ollama", b.url)]
            if not ok:
                row.update(reachable=False, detail=f"unreachable: {info}")
            elif _model_listed(b.model, info):
                row.update(reachable=True, detail="ok")
            else:
                row.update(reachable=False, detail=f"{b.model} is not on {b.server}")
        else:
            ok, info = results[("openai", b.url, b.key_file)]
            if not ok:
                row.update(reachable=False, detail=info)
            elif b.model in info:
                row.update(reachable=True, detail="ok")
            else:
                row.update(reachable=False, detail=_not_served(b, info))
        if b.group:
            row["group"] = b.group
        if b.group_label:
            row["groupLabel"] = b.group_label
        out.append(row)
    return out


async def describe_for_site_async(cfg=None, probe=True, timeout=PROBE_TIMEOUT_S,
                                  ttl=PROBE_TTL_S):
    """describe_for_site() without blocking the event loop."""
    return await asyncio.to_thread(describe_for_site, cfg, probe, timeout, ttl)


__all__ = [
    "Backend", "BackendConfig", "OllamaSettings", "OpenAISettings", "Registry", "ConfigError",
    "CLAUDE", "DEFAULT_OLLAMA", "DEFAULT_OPENAI", "ENV_PATH", "ENV_DEFAULT", "ID_RE", "KINDS",
    "LOCAL_KINDS", "config_path", "load_config", "load_backends", "parse_config", "backend_for",
    "default_backend_id", "describe_for_site", "describe_for_site_async",
    "ollama_reachable", "openai_reachable", "backend_available", "mark_unavailable",
    "mark_answered", "silent_level", "read_key_file", "clear_probe_cache", "claude_only",
    "host_of", "AutoModels", "AutoList", "Resolution", "auto_models", "GROUP_RE",
    "AUTO_MAX_MODELS", "fold_id",
]

