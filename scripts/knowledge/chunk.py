"""Chunkers and text normalization for the shared knowledge store.

DESIGN.md §6.1.3 (normalization), §6.3 (chunking) and §12.3 (this module's
contract). Stdlib only: the brain imports this module.

Every chunker returns list[dict] with keys: heading, text, line_start,
line_end, part ('body' | 'tool'). `max_chars` bounds len(heading) + 1 +
len(text), so no chunk passes bge-small's 512-token window.
"""
from __future__ import annotations

import hashlib
import re

HEADING_MAX = 160

# ------------------------------------------------------------- shared helpers

_RECAP_START = "[Earlier in this chat, these turns were answered by another model"
# The recap ends with a line "[The <who>'s new message:]" (retro_chat_brain.WebMemory.recap).
_RECAP_RE = re.compile(
    re.escape(_RECAP_START) + r".*?^\[The [^\]\n]{1,40}'s new message:\][ \t]*\n?",
    re.S | re.M)
# A SHARED MEMORY block: a line starting "[SHARED MEMORY" through "[END SHARED MEMORY]",
# or to the end of the text when the block is unterminated.
_SHARED_RE = re.compile(r"^[ \t]*\[SHARED MEMORY.*?(?:\[END SHARED MEMORY\][ \t]*\n?|\Z)",
                        re.S | re.M)
_LEADING_BTW_RE = re.compile(r"^\s*/btw\s+", re.I)
_WS_RE = re.compile(r"\s+")


def strip_injected(text: str | None) -> str:
    """Remove what the brain injected into a prompt or answer: the hand-over
    recap, every SHARED MEMORY block, and a leading '/btw '. What remains is
    what the person (or the model) actually wrote."""
    if not text:
        return ""
    out = _RECAP_RE.sub("", text)
    out = _SHARED_RE.sub("", out)
    out = _LEADING_BTW_RE.sub("", out, count=1)
    return out.strip()


def normalize_prompt(text: str | None) -> str:
    """strip_injected, whitespace collapsed, lower-cased - the form turn_hash hashes."""
    return _WS_RE.sub(" ", strip_injected(text)).strip().lower()


def turn_hash(prompt: str | None) -> str:
    return hashlib.sha1(normalize_prompt(prompt).encode("utf-8")).hexdigest()


def chunk_sha(heading: str | None, text: str) -> str:
    """sha1(heading + "\\n" + text) - the identity that lets a re-upsert keep
    an unchanged chunk and its vector."""
    return hashlib.sha1(((heading or "") + "\n" + (text or "")).encode("utf-8")).hexdigest()


_IPV4_RE = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")


def short_key(key: str | None) -> str:
    """A chat key as people say it: '.110' for 192.168.1.110, 'web chat 17'
    for web-17, 'unattributed chat' / 'unattributed web chat', 'operator'."""
    if not key or key == "unknown":
        return "unattributed chat"
    if key == "web-unknown":
        return "unattributed web chat"
    if key == "operator":
        return "operator"
    m = _IPV4_RE.match(key)
    if m:
        return "." + m.group(4) if key.startswith("192.168.1.") else key
    if key.startswith("web-"):
        return "web chat " + key[4:]
    return key


# ------------------------------------------------------------------ chunkers
# Implemented per DESIGN.md §6.3 / §12.3.

def chunk_markdown(text: str, *, heading_prefix: str, max_chars: int = 1000) -> list[dict]:
    raise NotImplementedError


def chunk_code(text: str, *, heading_prefix: str, lang: str | None = None,
               max_chars: int = 1000) -> list[dict]:
    raise NotImplementedError


def chunk_plain(text: str, *, heading_prefix: str, max_chars: int = 1000) -> list[dict]:
    raise NotImplementedError


def chunk_for_path(path: str, text: str, *, heading_prefix: str,
                   max_chars: int = 1000) -> list[dict]:
    raise NotImplementedError


def chunk_turn(prompt: str, answer: str, tools: list[dict], *, title: str,
               max_chars: int = 1000) -> list[dict]:
    raise NotImplementedError
