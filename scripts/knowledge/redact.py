"""Redaction: every text is redacted BEFORE it is stored (DESIGN.md §5).

What this module guarantees, and why it is shaped the way it is:

* A pattern match becomes `<redacted:KIND>`; a literal (a known secret value)
  becomes a plain `<redacted>` - no oracle about which secret it was (§5.1).
* Matches are collected as SPANS over the original text and their UNION is
  replaced, rather than rule after rule rewriting the text. Sequential rewriting
  leaks: a rule that eats the first half of a secret can leave the other half
  looking like ordinary text to every rule that runs after it.
* redact() is idempotent - a value that is already `<redacted...>` is never
  matched again - so rescans (§5.3) can re-run it over stored text safely.
* The literal set lives in ONE immutable snapshot that set_literals() swaps;
  redact() reads the reference once. Many threads redact while the literal
  loader swaps sets, and no lock is held while text is scanned.
* Over-redaction is the safe direction and is accepted (a code line such as
  `token = parse(x)` loses its right-hand side). Under-redaction is not. The
  documented public fleet conventions (`password`, `retro-agent-secret`, the
  rcon passwords) and the things that ARE knowledge - git SHAs, hashes, UUIDs,
  IPs, MACs, paths - survive.

Values never reach a log, a file or a hash on disk. Stdlib only: the brain
imports this module.
"""
from __future__ import annotations

import fnmatch
import functools
import glob as _glob
import json
import math
import os
import re
import shlex
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, NamedTuple

from . import config as _config
from .keyshapes import find_key_shapes

TOKEN = "<redacted>"
SECRET_TOOL_DROPPED = "[secret-bearing tool call dropped]"
KINDS = ("private-key", "api-key", "token", "password", "product-key",
         "connection-string", "webhook", "email")
# When spans of different kinds overlap, the merged token names the most
# specific kind. A literal in the union always wins (plain token, §5.1).
_KIND_RANK = {k: i for i, k in enumerate(
    ("private-key", "connection-string", "webhook", "api-key", "token",
     "product-key", "password", "email"))}

# Used ONLY when the checked-in sources.json beside this module cannot be read
# (a broken install): a redactor must still construct and still redact. The
# redact values equal sources.json's and the never-read globs are the DESIGN.md
# §5.5 floor that sources.json extends - a test pins both.
_FALLBACK_REDACT = {
    "emails": True,
    "min_literal_len": 12,
    "literal_min_entropy": 3.0,
    "entropy_min_len": 32,
    "entropy_bits": 4.0,
    "public_conventions": ["retro-agent-secret", "password", "retroadmin",
                           "retro-vanilla", "retro-noblood"],
    "secrets_env_file": "~/.reusable-agents/secrets.env",
    "secrets_env_bak_globs": ["~/.reusable-agents/secrets.env.bak*"],
    "backends_file": "~/.config/retro-chat-brain/backends.json",
    "vault": {"enabled": True, "prefix": "fleet-", "timeout_s": 600},
    "keyvault_script": "~/development/retro-agent/scripts/fleet/keyvault.py",
}
_FALLBACK_NEVER_READ = {   # DESIGN.md §5.5, the floor
    "globs": [".env", ".env.*", "*.env", "*.pem", "*.key", "*.pfx", "*.p12", "*.kdbx",
              "*.ppk", "*.jks", "*.keystore", "*.creds", "id_rsa*", "id_ed25519*",
              "*credentials*", "secrets.*", ".npmrc", ".netrc", ".git-credentials",
              "deploy.env", ".fleet-sudo"],
    "path_parts": ["/xp-activation/"],
    "soft_words": [],
    "soft_exts": [],
}


@functools.lru_cache(maxsize=1)
def _public_policy() -> dict:
    """The checked-in sources.json, read once: the defaults when a caller hands
    no cfg. Never the private override - nothing here reads that implicitly."""
    try:
        with open(_config.PUBLIC_CONFIG, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _section(cfg: dict | None, name: str, fallback: dict) -> dict:
    out = dict(fallback)
    pub = _public_policy().get(name)
    if isinstance(pub, dict):
        out.update(pub)
    if cfg is not None:
        mine = cfg.get(name) if isinstance(cfg, dict) else None
        if isinstance(mine, dict):
            out.update(mine)
    return out


def redact_settings(cfg: dict | None = None) -> dict:
    """cfg['redact'] over the public policy over the fallbacks."""
    return _section(cfg, "redact", _FALLBACK_REDACT)


def never_read_settings(cfg: dict | None = None) -> dict:
    return _section(cfg, "never_read", _FALLBACK_NEVER_READ)


# ------------------------------------------------------------------ helpers

def shannon_entropy(s: str) -> float:
    """Bits per character of `s` (0.0 for an empty string)."""
    if not s:
        return 0.0
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in Counter(s).values())


def _char_classes(s: str) -> int:
    return (any(c.islower() for c in s) + any(c.isupper() for c in s)
            + any(c.isdigit() for c in s) + any(not c.isalnum() for c in s))


_IPV4_RE = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")
_DASHED_WORD_RE = re.compile(r"[a-z]+(?:-[a-z]+)+")


def accept_literal(value: Any, *, min_len: int = 12, min_entropy: float = 3.0,
                   public: Iterable[str] = ()) -> bool:
    """The §5.3 acceptance rule: >= min_len chars, >= 2 character classes,
    Shannon entropy >= min_entropy bits/char, and not an IPv4 address, an
    all-lower-case dashed word or a documented public convention. A value
    that fails is too guessable or too ordinary to redact by exact match -
    turning it into a literal would only blank out knowledge."""
    if not isinstance(value, str):
        return False
    v = value.strip()
    if len(v) < min_len or _char_classes(v) < 2 or shannon_entropy(v) < min_entropy:
        return False
    if _IPV4_RE.fullmatch(v) or _DASHED_WORD_RE.fullmatch(v):
        return False
    return v.lower() not in {p.lower() for p in public}


def _acceptor(cfg: dict | None):
    rs = redact_settings(cfg)
    min_len = int(rs["min_literal_len"])
    min_ent = float(rs["literal_min_entropy"])
    public = tuple(rs["public_conventions"])

    def accept(values: Iterable[str]) -> list[str]:
        seen, out = set(), []
        for raw in values:
            for v in _literal_candidates(raw):
                if v not in seen and accept_literal(v, min_len=min_len, min_entropy=min_ent,
                                                    public=public):
                    seen.add(v)
                    out.append(v)
        return out
    return accept


def _literal_candidates(raw: Any) -> list[str]:
    """A value, stripped, plus each line of a multi-line value (a PEM in a key
    file is matched line by line wherever one of its lines is quoted)."""
    if not isinstance(raw, str):
        return []
    v = raw.strip()
    out = [v] if v else []
    if "\n" in v:
        out += [ln.strip() for ln in v.splitlines() if ln.strip()]
    return out


# ------------------------------------------------------------------ patterns

_NOT_TOKEN = r"(?!<redacted)"       # a value that is already a token is never re-matched

_PEM_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----"
    r".*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)", re.S | re.I)

# Whole-match rules: (regex, kind). Self-delimiting prefixed tokens and URLs.
_WHOLE_RULES = [
    (re.compile(p, f), kind) for p, f, kind in (
        (r"\bsk-ant-[A-Za-z0-9_\-]{16,}", 0, "api-key"),
        (r"\bsk-(?!ant-)[A-Za-z0-9_\-]{29,}", 0, "api-key"),            # >= 32 in all
        (r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", 0, "token"),
        (r"\bxox[abeoprs]-[A-Za-z0-9\-]{10,}", 0, "token"),
        (r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", 0, "api-key"),
        (r"\bAIza[0-9A-Za-z_\-]{35,}", 0, "api-key"),
        (r"\bGOCSPX-[A-Za-z0-9_\-]{10,}", 0, "api-key"),
        (r"\bhf_[A-Za-z0-9]{20,}", 0, "api-key"),
        (r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{10,}", 0, "api-key"),
        (r"\bwhsec_[A-Za-z0-9+/=]{16,}", 0, "token"),
        (r"\bnpm_[A-Za-z0-9]{30,}", 0, "api-key"),
        (r"\bglpat-[A-Za-z0-9_\-]{20,}", 0, "api-key"),
        (r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}", 0, "api-key"),
        (r"\beyJ[A-Za-z0-9_\-]{5,}\.eyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]*", 0, "token"),
        (r"https?://hooks\.slack\.com/services/[A-Za-z0-9/_\-]+", re.I, "webhook"),
        (r"https?://(?:[a-z0-9\-]+\.)?discord(?:app)?\.com/api/webhooks/[0-9]+/[A-Za-z0-9_\-]+",
         re.I, "webhook"),
    )
]

_NAME_KW = (r"(?P<kw>secret|token|passw(?:or)?d|passphrase|pwd|api[_-]?key|private[_-]?key"
            r"|access[_-]?key|client[_-]?secret)")
# Value forms after `name = ` / `name: `: a quoted value may hold spaces; a bare
# one runs to whitespace, a quote, a comma or a semicolon (the §5.2 rule).
_VALUE = (r"(?:\"(?P<dq>" + _NOT_TOKEN + r"[^\"\n]{6,200})\""
          r"|'(?P<sq>" + _NOT_TOKEN + r"[^'\n]{6,200})'"
          r"|[\"']?(?P<bare>" + _NOT_TOKEN + r"[^\s\"',;]{6,}))")

# The §5.2 name rule. Its `\b[\w.-]*` prefix only extends the KEPT name to the
# left; the replaced value is the same whether or not the prefix is matched,
# so the scan starts at the keyword (no quadratic backtracking over long words).
_NAME_RE = re.compile(_NAME_KW + r"[\w.-]*[\"']?\s*[:=]\s*" + _VALUE, re.I)
# `pass=` / `pass:` as a whole name (the keyword list above needs `password`).
# "pass" is also an ordinary word here - "the resolution pass: detect the
# monitor", "driver update pass: disabled by DriverUpdate=0" - so the COLON
# form with a bare all-lowercase word is prose. `pass=` stays strict, and so do
# `password:`/`pwd:` and any value with a digit, capital or symbol.
_PASS_RE = re.compile(r"(?<![\w.-])(?P<kw>pass)[\"']?\s*(?P<sep>[:=])\s*" + _VALUE, re.I)
_PASS_PROSE_RE = re.compile(r"[a-z]+")
# --password X, --token=X on a command line.
_FLAG_RE = re.compile(
    r"(?<![\w-])--?(?P<kw>password|passwd|pass|pwd|passphrase|token|secret|api-?key"
    r"|access-?key|client-?secret)(?:\s+|=)[\"']?(?P<bare>" + _NOT_TOKEN
    + r"(?!-)[^\s\"';|&]{6,})", re.I)

# Group rules: (regex, group, kind, skip_prose). Only the group is replaced.
_GROUP_RULES = [
    (re.compile(r"\b(?:AccountKey|SharedAccessKey)\s*=\s*(" + _NOT_TOKEN
                + r"[A-Za-z0-9+/=]{16,})", re.I), 1, "connection-string", False),
    (re.compile(r"\bSharedAccessSignature[=\s]+(" + _NOT_TOKEN + r"[^\s;\"']{8,})", re.I),
     1, "connection-string", False),
    (re.compile(r"[?&;]sig=(" + _NOT_TOKEN + r"[A-Za-z0-9%+/=_\-]{10,})", re.I),
     1, "connection-string", False),
    # URL credentials scheme://user:PASS@ - the password only; host and user stay.
    (re.compile(r"\b[a-z][a-z0-9+.\-]{0,15}://[^\s:/@]*:(" + _NOT_TOKEN + r"[^\s@/]+)@", re.I),
     1, "password", False),
    (re.compile(r"\bauthorization[\"']?\s*[:=]\s*[\"']?(?:(?:bearer|basic|token|digest)\s+)?("
                + _NOT_TOKEN + r"[^\s\"',;]{8,})", re.I), 1, "token", True),
    (re.compile(r"\b(?:bearer|basic)\s+(" + _NOT_TOKEN + r"[A-Za-z0-9._~+/=\-]{8,})", re.I),
     1, "token", True),
]

_EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+\-])(?P<local>[A-Za-z0-9][A-Za-z0-9._%+\-]*)@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}(?![A-Za-z0-9\-])")
_EMAIL_NOT = {"git"}         # git@host:owner/repo is an SSH user, not a person

_ENTROPY_TOKEN_RE = re.compile(r"[A-Za-z0-9+/=_\-]+")
_HEXISH_RE = re.compile(r"[0-9a-fA-F\-]+")                 # hex, git/md5/sha, UUIDs
_HASH_FORM_RE = re.compile(r"(?:sha(?:1|224|256|384|512)|md5)[-_=]", re.I)
_PROSE_WORD_RE = re.compile(r"[A-Za-z][a-z]+")   # "basic authentication", "Bearer Tokens"


def _kind_for_keyword(kw: str) -> str:
    k = kw.lower()
    if k.startswith("pass") or k == "pwd":
        return "password"
    if k.startswith("private"):
        return "private-key"
    if k.startswith(("api", "access")):
        return "api-key"
    return "token"


def _path_like(tok: str) -> bool:
    """A slash-separated token that is a path, not a base64 secret. Measured on
    every path in this repo and on 200k random keys (2026-12-15): mixed-case
    paths score 4.1-4.4 bits/char, above the entropy threshold, so without
    this the rule would blank them. Standard base64 never holds `_` or `-` and
    URL-safe base64 never holds `/`, so a mix is a path; otherwise a path's
    letters are mostly lower case with English-like vowels. 0.12 % of random
    standard-base64 keys pass as paths - this rule is a backstop behind the
    literals, the name rule and the prefixes, not the only line."""
    if "/" not in tok or "+" in tok or "=" in tok:
        return False
    if len([s for s in tok.split("/") if s]) < 2:
        return False
    if "_" in tok or "-" in tok:
        return True
    letters = [c for c in tok if c.isalpha()]
    if not letters:
        return True
    upper = sum(c.isupper() for c in letters) / len(letters)
    vowels = sum(c in "aeiouAEIOU" for c in letters) / len(letters)
    return upper <= 0.35 and vowels >= 0.25


def _merge(text: str, spans: list[tuple[int, int, str | None]]) -> tuple[str, int]:
    """Replace the union of the spans; one token per merged run."""
    spans = [s for s in spans if s[0] < s[1]]
    if not spans:
        return text, 0
    spans.sort(key=lambda s: (s[0], -s[1]))
    out, n, pos = [], 0, 0
    cur_s = cur_e = -1
    kinds: list[str | None] = []

    def emit():
        nonlocal n
        out.append(text[pos:cur_s])
        if any(k is None for k in kinds):
            out.append(TOKEN)
        else:
            out.append("<redacted:%s>" % min(kinds, key=lambda k: _KIND_RANK.get(k, 99)))
        n += 1

    for s, e, k in spans:
        if cur_e >= 0 and s <= cur_e:
            cur_e = max(cur_e, e)
            kinds.append(k)
            continue
        if cur_e >= 0:
            emit()
            pos = cur_e
        cur_s, cur_e, kinds = s, e, [k]
    emit()
    out.append(text[cur_e:])
    return "".join(out), n


class _Literals(NamedTuple):
    generation: int
    rx: re.Pattern | None
    by_source: dict          # source -> tuple of accepted values (never logged)
    match: frozenset         # every string the regex matches


# ------------------------------------------------------------------ Redactor

class Redactor:
    """Thread-safe: redact() and redact_obj() may run on many threads while
    set_literals() swaps the literal set."""

    def __init__(self, *, emails: bool = True, min_literal_len: int = 12,
                 cfg: dict | None = None):
        rs = redact_settings(cfg)
        self.emails = bool(emails)
        self.min_literal_len = int(min_literal_len)
        self._literal_min_entropy = float(rs["literal_min_entropy"])
        self._entropy_min_len = int(rs["entropy_min_len"])
        self._entropy_bits = float(rs["entropy_bits"])
        self._public = frozenset(str(v).lower() for v in rs["public_conventions"])
        self._lock = threading.Lock()
        self._lits = _Literals(0, None, {}, frozenset())

    @classmethod
    def from_config(cls, cfg: dict | None) -> "Redactor":
        """emails and min_literal_len from cfg['redact'] (public policy below it)."""
        rs = redact_settings(cfg)
        return cls(emails=bool(rs["emails"]), min_literal_len=int(rs["min_literal_len"]),
                   cfg=cfg)

    # ---- literals
    @property
    def generation(self) -> int:
        return self._lits.generation

    def set_literals(self, source: str, values) -> int:
        """Replace `source`'s literal set; returns how many values were kept
        (after the acceptance rule and de-duplication). The generation bumps
        only when the set of matched strings actually changes."""
        if isinstance(values, BaseException):
            # A failed load handed straight through would silently DROP the
            # source's literals - the fail-open this API must not allow.
            raise TypeError("set_literals needs values, not a failed load (%s)"
                            % type(values).__name__)
        if isinstance(values, str):
            values = [values]          # never iterate a secret character by character
        kept: list[str] = []
        seen = set()
        for raw in values or ():
            for v in _literal_candidates(raw):
                if v not in seen and accept_literal(
                        v, min_len=self.min_literal_len, min_entropy=self._literal_min_entropy,
                        public=self._public):
                    seen.add(v)
                    kept.append(v)
        with self._lock:
            old = self._lits
            by_source = dict(old.by_source)
            if kept:
                by_source[source] = tuple(kept)
            else:
                by_source.pop(source, None)
            match = set()
            for vals in by_source.values():
                for v in vals:
                    match.add(v)
                    bare = v.replace("-", "")
                    # a key quoted without its dashes is the same key
                    if bare != v and len(bare) >= self.min_literal_len:
                        match.add(bare)
            match = frozenset(match)
            if match == old.match:
                self._lits = _Literals(old.generation, old.rx, by_source, old.match)
            else:
                ordered = sorted(match, key=lambda s: (-len(s), s))   # longest first
                rx = re.compile("|".join(re.escape(s) for s in ordered)) if ordered else None
                self._lits = _Literals(old.generation + 1, rx, by_source, match)
        return len(kept)

    def literal_counts(self) -> dict[str, int]:
        return {src: len(vals) for src, vals in self._lits.by_source.items()}

    def literal_hit(self, text: str) -> bool:
        rx = self._lits.rx
        return bool(rx is not None and text and rx.search(text))

    # ---- redaction
    def redact(self, text: str, *, entropy: bool = False) -> tuple[str, int]:
        """-> (redacted text, number of tokens inserted). entropy=True adds the
        bare high-entropy token rule (tool results and meta only)."""
        if text is None:
            return "", 0
        if not isinstance(text, str):
            text = str(text)
        if not text:
            return text, 0
        lits = self._lits                      # one read of the shared snapshot
        spans: list[tuple[int, int, str | None]] = []
        if lits.rx is not None:
            pos = 0
            while True:                        # every start, so overlapping literals all go
                m = lits.rx.search(text, pos)
                if m is None:
                    break
                spans.append((m.start(), m.end(), None))
                pos = m.start() + 1
        spans += self._pattern_spans(text)
        out, n = _merge(text, spans)
        # Second phase on the first phase's output: an e-mail rule run over
        # `scheme://user:<redacted:password>@host` must not eat the host.
        spans2: list[tuple[int, int, str | None]] = []
        if self.emails:
            spans2 += self._email_spans(out)
        if entropy:
            spans2 += self._entropy_spans(out)
        if spans2:
            out, n2 = _merge(out, spans2)
            n += n2
        return out, n

    def redact_obj(self, obj: Any, *, entropy: bool = True) -> tuple[Any, int]:
        """Every STRING VALUE in a JSON-like value (dicts, lists, tuples),
        recursively; keys, numbers, booleans and None untouched. Returns a new
        object and the total token count; the input is not modified."""
        total = 0

        def walk(o: Any) -> Any:
            nonlocal total
            if isinstance(o, str):
                t, n = self.redact(o, entropy=entropy)
                total += n
                return t
            if isinstance(o, dict):
                return {k: walk(v) for k, v in o.items()}
            if isinstance(o, list):
                return [walk(v) for v in o]
            if isinstance(o, tuple):
                return tuple(walk(v) for v in o)
            return o

        return walk(obj), total

    # ---- span collectors
    def _is_public(self, value: str) -> bool:
        return value.strip().strip("\"'").lower() in self._public

    def _pattern_spans(self, text: str) -> list[tuple[int, int, str | None]]:
        spans: list[tuple[int, int, str | None]] = []
        if "PRIVATE KEY" in text.upper():
            for m in _PEM_RE.finditer(text):
                spans.append((m.start(), m.end(), "private-key"))
        for s, e, _label in find_key_shapes(text):
            spans.append((s, e, "product-key"))
        for rx, kind in _WHOLE_RULES:
            for m in rx.finditer(text):
                spans.append((m.start(), m.end(), kind))
        for rx, grp, kind, skip_prose in _GROUP_RULES:
            for m in rx.finditer(text):
                v = m.group(grp)
                if self._is_public(v) or (skip_prose and _PROSE_WORD_RE.fullmatch(v)):
                    continue
                spans.append((m.start(grp), m.end(grp), kind))
        for rx in (_NAME_RE, _PASS_RE, _FLAG_RE):
            for m in rx.finditer(text):
                grp = next(g for g in ("dq", "sq", "bare") if g in m.re.groupindex
                           and m.group(g) is not None)
                if self._is_public(m.group(grp)):
                    continue
                if (rx is _PASS_RE and m.group("sep") == ":" and grp == "bare"
                        and _PASS_PROSE_RE.fullmatch(m.group(grp))):
                    continue
                spans.append((m.start(grp), m.end(grp), _kind_for_keyword(m.group("kw"))))
        return spans

    def _email_spans(self, text: str) -> list[tuple[int, int, str | None]]:
        if "@" not in text:
            return []
        return [(m.start(), m.end(), "email") for m in _EMAIL_RE.finditer(text)
                if m.group("local").lower() not in _EMAIL_NOT]

    def _entropy_spans(self, text: str) -> list[tuple[int, int, str | None]]:
        spans: list[tuple[int, int, str | None]] = []
        for m in _ENTROPY_TOKEN_RE.finditer(text):
            tok = m.group(0)
            if len(tok) < self._entropy_min_len or _HEXISH_RE.fullmatch(tok):
                continue
            if _HASH_FORM_RE.match(tok):
                continue
            if not (any(c.isupper() for c in tok) and any(c.islower() for c in tok)
                    and any(c.isdigit() for c in tok)):
                continue
            if shannon_entropy(tok) < self._entropy_bits or _path_like(tok):
                continue
            spans.append((m.start(), m.end(), "token"))
        return spans


# ------------------------------------------------------------- env parsing

def parse_env_value(raw: str) -> str:
    """A KEY=value line's value, with the quoting a POSIX shell applies.

    The SAME rules as retro_brain_web_bridge.parse_env_value (copied, not
    imported: the bridge is a service with its own startup; a parity test pins
    the two together). A literal read with different quoting from the value
    the secret's owner actually uses would never match it - the quotes would
    be part of the "secret" and the real value would go unredacted.
    Errors never contain the value."""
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


_ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def _lenient_env_value(raw: str) -> str:
    """For a line parse_env_value refuses: the raw text with one pair of outer
    quotes and an unquoted trailing comment removed. Redaction prefers a
    slightly wrong literal to none - the secret is in that text somewhere."""
    v = raw.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    if v[:1] in ("'", '"'):
        return v[1:]
    return re.split(r"\s+#", v, maxsplit=1)[0]


def env_file_values(path: str | os.PathLike) -> list[str]:
    """Every value assigned in a shell-style env file (`export` allowed, POSIX
    quoting, a quoted value may continue over several lines). Raises OSError
    when the file cannot be read; a bad line never fails the file."""
    lines = Path(path).read_text(encoding="utf-8", errors="replace").split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\r")
        i += 1
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = _ENV_LINE.match(line)
        if not m:
            continue
        raw = m.group(2)
        try:
            val = parse_env_value(raw)
        except ValueError as e:
            val = None
            if "unterminated" in str(e):
                joined, j = raw, i
                while j < len(lines) and j - i < 200:
                    joined += "\n" + lines[j].rstrip("\r")
                    j += 1
                    try:
                        val = parse_env_value(joined)
                        i = j
                        break
                    except ValueError:
                        continue
            if val is None:
                val = _lenient_env_value(raw)
        if val:
            out.append(val)
    return out


# ------------------------------------------------------------- literal loads

class LiteralSourceError(RuntimeError):
    """A literal source failed for a reason this module stated itself (the
    message holds no value)."""


def _clean_exc(e: BaseException) -> Exception:
    """An exception safe to keep and report: class and file name, never the
    content that was being read. A JSONDecodeError carries the whole document
    in `.doc`, a ValueError's message can quote the value it choked on, and a
    traceback pins the frames that hold values - so only OSErrors (errno and
    file name) and this module's own errors keep their text."""
    if isinstance(e, OSError):                 # TimeoutError included
        e.__traceback__ = None
        e.__context__ = e.__cause__ = None
        return e
    if isinstance(e, LiteralSourceError):
        e.__traceback__ = None
        return e
    if isinstance(e, json.JSONDecodeError):
        return ValueError("not valid JSON (line %d)" % e.lineno)
    if isinstance(e, UnicodeError):
        return ValueError("not valid text")
    if isinstance(e, subprocess.TimeoutExpired):
        return TimeoutError("timed out")
    if isinstance(e, ValueError):
        return ValueError(type(e).__name__)
    return RuntimeError(type(e).__name__)


def _guard(fn) -> list[str] | Exception:
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - returned, never raised (§5.3)
        return _clean_exc(e)


def _path_or_none(p: Any) -> Path | None:
    if not p or not isinstance(p, (str, os.PathLike)):
        return None
    return _config.expand(p)


_INLINE_SECRET_KEYS = {"key", "api_key", "apikey", "api-key", "token", "access_token",
                       "secret", "client_secret", "password", "bearer", "authorization"}


def _backend_key_values(backends_file: Path) -> list[str]:
    with open(backends_file, encoding="utf-8") as f:
        data = json.load(f)
    key_files: list[Path] = []
    inline: list[str] = []

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "key_file" and isinstance(v, str) and v.strip():
                    p = _config.expand(v.strip())
                    key_files.append(p if p.is_absolute() else backends_file.parent / p)
                elif isinstance(k, str) and k.lower() in _INLINE_SECRET_KEYS \
                        and isinstance(v, str):
                    inline.append(v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    values = list(inline)
    for kf in key_files:              # a named key file that cannot be read fails closed
        values.append(kf.read_text(encoding="utf-8", errors="replace"))
    return values


def load_local_literals(cfg: dict | None) -> dict[str, list[str] | Exception]:
    """The local literal sources (§5.3), each a list of accepted values or the
    Exception that stopped it - returned, never raised, so one bad source
    cannot hide another. A glob that matches nothing is an empty list; a
    configured file that is missing or unreadable, or a backends.json that is
    not JSON, is an Exception: the service fails closed on it."""
    rs = redact_settings(cfg)
    accept = _acceptor(cfg)

    def secrets_env() -> list[str]:
        p = _path_or_none(rs.get("secrets_env_file"))
        return accept(env_file_values(p)) if p is not None else []

    def secrets_env_bak() -> list[str]:
        globs = rs.get("secrets_env_bak_globs") or []
        if isinstance(globs, str):
            globs = [globs]
        matches = sorted({m for g in globs if g for m in _glob.glob(str(_config.expand(g)))})
        values: list[str] = []
        for m in matches:
            if os.path.isfile(m):
                values += env_file_values(m)
        return accept(values)

    def backend_keys() -> list[str]:
        p = _path_or_none(rs.get("backends_file"))
        return accept(_backend_key_values(p)) if p is not None else []

    return {"secrets_env": _guard(secrets_env),
            "secrets_env_bak": _guard(secrets_env_bak),
            "backend_keys": _guard(backend_keys)}


def _vault_names(out: str, prefix: str) -> list[str]:
    """Names from `keyvault.py list --json`, or from its plain table (name,
    padding, content type) when the output is not JSON."""
    names: list[str] = []
    try:
        rows = json.loads(out)
        if isinstance(rows, list):
            names = [r.get("name") for r in rows if isinstance(r, dict)]
    except ValueError:
        names = [ln.split()[0] for ln in out.splitlines() if ln.strip()]
    return sorted({n for n in names if isinstance(n, str) and n.startswith(prefix)})


def load_vault_literals(cfg: dict | None, timeout_s: float | None = None) -> list[str] | Exception:
    """Every `<prefix>*` secret's value from the vault, through
    cfg redact.keyvault_script run by this python: `list` once, then `get` per
    name, all inside ONE deadline (timeout_s, default cfg redact.vault.timeout_s).
    Best effort (§5.3): any failure is returned as an Exception, never raised;
    one secret that cannot be read is skipped. Values are never logged."""
    rs = redact_settings(cfg)
    vault = rs.get("vault") if isinstance(rs.get("vault"), dict) else {}
    if not vault.get("enabled", True):
        return []
    prefix = str(vault.get("prefix") or "fleet-")
    if timeout_s is None:
        timeout_s = float(vault.get("timeout_s") or 600)
    deadline = time.monotonic() + float(timeout_s)
    accept = _acceptor(cfg)

    def left() -> float:
        r = deadline - time.monotonic()
        if r <= 0:
            raise TimeoutError("the vault read ran past its deadline")
        return r

    def run(args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script)] + args, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=left())

    def body() -> list[str]:
        nonlocal script
        script = _path_or_none(rs.get("keyvault_script"))
        if script is None:
            raise FileNotFoundError("no keyvault script is configured")
        if not script.is_file():
            raise FileNotFoundError(2, "No such file or directory", str(script))
        listing = run(["list", "--json", "--prefix", prefix])
        if listing.returncode != 0:
            raise RuntimeError("keyvault list failed (exit %d)" % listing.returncode)
        names = _vault_names(listing.stdout or "", prefix)
        values: list[str] = []
        failed = 0
        for name in names:
            got = run(["get", name, "--no-newline"])
            if got.returncode != 0 or not got.stdout:
                failed += 1
                continue
            values.append(got.stdout)
        if names and failed == len(names):
            raise RuntimeError("no vault secret could be read (%d tried)" % failed)
        return accept(values)

    script = None
    return _guard(body)


# ------------------------------------------------------------- never read

def is_never_read(path: Any, cfg: dict | None = None) -> bool:
    """§5.5: basename globs (case-insensitive), path parts, and the soft rule
    (a basename holding a soft word - secret, token, password ... - whose
    extension is one of soft_exts, "" meaning none)."""
    if path is None:
        return False
    p = str(path).replace("\\", "/").strip()
    if not p:
        return False
    nr = never_read_settings(cfg)
    low = p.lower()
    probe = (low if low.startswith("/") else "/" + low) + ("" if low.endswith("/") else "/")
    for part in nr.get("path_parts") or ():
        if part and str(part).lower() in probe:
            return True
    base = low.rstrip("/").rsplit("/", 1)[-1]
    for g in nr.get("globs") or ():
        gl = str(g).lower()
        if "/" in gl:
            if fnmatch.fnmatchcase(low, gl) or fnmatch.fnmatchcase(low, "*/" + gl.lstrip("/")):
                return True
        elif fnmatch.fnmatchcase(base, gl):
            return True
    exts = {str(e).lower() for e in nr.get("soft_exts") or ()}
    if os.path.splitext(base)[1] in exts:
        if any(str(w).lower() in base for w in nr.get("soft_words") or () if w):
            return True
    return False


# ------------------------------------------------------- secret tool calls

_SECRET_MENTION_RE = re.compile(
    r"keyvault\.py\b[^\n;|&]*?\b(?:get|show|set)\b"
    r"|\baz\s+keyvault\s+secret\b"
    r"|secrets\.env"
    r"|\.fleet-sudo"
    r"|\bsudo\s+(?:-[a-z]+\s+(?:[a-z0-9_.\-]+\s+)?)*?(?:-[a-z]*s[a-z]*|--stdin)\b"
    r"|\.credentials\.json"
    r"|cifs-retro-share\.creds"
    r"|/etc/cifs-"
    r"|id_rsa|id_ed25519"
    r"|(?:^|[\s\"'=:/~])\.azure(?:[/\\\"'\s]|$)"     # the ~/.azure directory, not *.azure.com
    r"|\.git-credentials"
    r"|\.netrc\b"
    # beyond the §5.4 list: other ways to print a credential or the environment
    r"|get-access-token"
    r"|\bgh\s+auth\s+token\b"
    r"|\bgit\s+credential\b"
    r"|/environ\b"
    r"|show-environment"
    r"|\bos\.environ(?:\.(?:items|values)\b|(?!\s*[.\[\w]))"
    r"|\bprocess\.env\b(?!\s*[.\[\w])"
    r"|\b(?:gci|get-childitem|dir|ls)\s+env:",
    re.I | re.M)

# env / printenv / set (and the export/declare listings) as a COMMAND WORD: at
# the start of a command, after a separator, or behind a runner such as sudo,
# the agent's EXEC/EXECW or `cmd /c`.
_CMD_WORD_RE = re.compile(
    r"(?:^|[;&|(){}`]|\$\(|\bexecw?\s+(?:\d+\s+)?|\b(?:cmd(?:\.exe)?|command\.com)\s+/[ck]\s+)\s*"
    r"(?:\w+=\S*\s+)*"                                           # FOO=1 env
    r"(?:(?:sudo|doas|exec|nohup|time|command|builtin|nice|xargs)\s+(?:-\S+\s+(?:\w+\s+)?)*)*"
    r"(env|printenv|set|export|declare|typeset)(?=[\s;&|)`]|$)([^;&|\n`)]*)",
    re.I | re.M)
_COMMAND_KEYS = {"command", "cmd", "commands", "script", "args", "argv"}
_PATH_KEYS = {"file_path", "path", "paths", "notebook_path", "filename", "file", "files",
              "glob", "directory", "dir"}


def _strings(obj: Any, key: str | None = None):
    """(key, string) for every string in a JSON-like value."""
    if isinstance(obj, str):
        yield key, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _strings(v, k if isinstance(k, str) else key)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v, key)


def _runs_env_listing(cmd: str) -> bool:
    for m in _CMD_WORD_RE.finditer(cmd):
        word, args = m.group(1).lower(), m.group(2).strip()
        if word in ("env", "printenv"):
            return True
        if word == "set":
            # bare `set` (or `set NAME` in cmd.exe) prints variables; `set -e`
            # and `set X=1` do not.
            if not args or (args[0] not in "-+" and "=" not in args):
                return True
        elif not args or args.split()[0] in ("-p", "-x", "-px", "-xp"):
            return True
    return False


def _command_paths(cmd: str) -> list[str]:
    try:
        toks = shlex.split(cmd, posix=True)
    except ValueError:
        toks = cmd.split()
    out = []
    for t in toks:
        t = t.strip("\"'`;,()<>|&")
        if t and ("/" in t or "." in t or "\\" in t or t.startswith("~")):
            out.append(t)
    return out


def is_secret_tool_call(name: str, tool_input: Any, *, extra_paths: Iterable[Any] = (),
                        cfg: dict | None = None) -> bool:
    """§5.4: True when a tool call's input mentions a secret store or reads a
    never-read path - its input AND result are then replaced by
    SECRET_TOOL_DROPPED at capture and at backfill. extra_paths: the key_file
    paths backends.json names. Over-dropping is the safe direction."""
    if tool_input is None:
        return False
    if isinstance(tool_input, (dict, list, tuple)):
        try:
            flat = json.dumps(tool_input, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            flat = str(tool_input)
    else:
        flat = str(tool_input)
    low = flat.lower()
    if _SECRET_MENTION_RE.search(flat):
        return True
    for p in extra_paths or ():
        if not p:
            continue
        forms = {str(p), str(_config.expand(p))}
        exp = str(_config.expand(p))
        home = str(Path.home())
        if exp.startswith(home + os.sep):
            forms.add("~" + exp[len(home):])
        if any(f and f.lower() in low for f in forms):
            return True
    if isinstance(tool_input, str):
        pairs = [("command", tool_input)]
    else:
        pairs = list(_strings(tool_input))
    for key, s in pairs:
        k = (key or "").lower()
        if k in _COMMAND_KEYS:
            if _runs_env_listing(s):
                return True
            if any(is_never_read(t, cfg) for t in _command_paths(s)):
                return True
        elif k in _PATH_KEYS and is_never_read(s, cfg):
            return True
    return False


def scrub_tools(tools: Iterable[dict] | None, *, extra_paths: Iterable[Any] = (),
                cfg: dict | None = None) -> list[dict]:
    """Copies of the tool dicts, with input and result of every secret-bearing
    call replaced by SECRET_TOOL_DROPPED (the name is kept: knowing that a
    secret was looked up is not the secret)."""
    out: list[dict] = []
    for t in tools or ():
        if not isinstance(t, dict):
            continue
        t2 = dict(t)
        if is_secret_tool_call(str(t.get("name") or ""), t.get("input"),
                               extra_paths=extra_paths, cfg=cfg):
            t2["input"] = SECRET_TOOL_DROPPED
            t2["result"] = SECRET_TOOL_DROPPED
        out.append(t2)
    return out
