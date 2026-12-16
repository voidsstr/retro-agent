"""Key shapes: the ONE definition of what a CD key / product key looks like.

Two readers share it, which is the point of the module (DESIGN.md §5.2,
security-2):

* tests/python/test_no_committed_secrets.py scans every tracked file with
  KEY_SHAPES exactly as compiled here - case-sensitive, because a committed
  key is written the way the box printed it, and lower-case kebab words in
  prose must never fail the suite;
* the knowledge redactor (redact.py) applies the SAME shapes case-insensitively,
  because people type keys into a chat in lower case. A case-insensitive match
  then counts only when key_shape_counts() says so, which keeps words such as
  `retro-agent-local-cache` (a 4x5 shape made of letters) out of it.

Moving a pattern means both guards move together; a second copy anywhere is
exactly the drift this file exists to prevent. Stdlib only - the brain imports
the redactor.
"""
from __future__ import annotations

import re

# (label, pattern source). Each shape was chosen because the fleet actually
# owns a key of that shape; each is anchored with \b so a longer run of the
# same characters (a hash, a GUID group) cannot reach it.
_SHAPE_SOURCES: tuple[tuple[str, str], ...] = (
    # Microsoft product key: five groups of five. A GUID is 8-4-4-4-12 and a
    # hash has no dashes, so neither can reach this.
    ("Microsoft product key (5x5)",
     r"\b[A-Z0-9]{5}-[A-Z0-9]{5}-[A-Z0-9]{5}-[A-Z0-9]{5}-[A-Z0-9]{5}\b"),
    # Unreal Engine CD key (UT2004): four groups of five.
    ("Unreal-engine CD key (4x5)",
     r"\b[A-Z0-9]{5}-[A-Z0-9]{5}-[A-Z0-9]{5}-[A-Z0-9]{5}\b"),
    # Sierra/Gearbox-style serial (Opposing Force): five groups of four.
    ("Sierra-style serial (5x4)",
     r"\b[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}\b"),
    # WON Half-Life CD key: 4-5-4 digits. Distinctive enough not to collide
    # with a date, a version or a phone number.
    ("WON Half-Life CD key (4-5-4 digits)",
     r"\b\d{4}-\d{5}-\d{4}\b"),
)

# What test_no_committed_secrets.py scans committed files with (case-sensitive).
KEY_SHAPES: list[tuple[str, re.Pattern]] = [
    (label, re.compile(src)) for label, src in _SHAPE_SOURCES
]

# The same shapes, case-insensitive: what the redactor matches chat text with.
# A match from these counts only when key_shape_counts() accepts it.
KEY_SHAPES_CI: list[tuple[str, re.Pattern]] = [
    (label, re.compile(src, re.IGNORECASE)) for label, src in _SHAPE_SOURCES
]

_LOWER = re.compile(r"[a-z]")
_DIGIT = re.compile(r"[0-9]")
_LETTER = re.compile(r"[A-Za-z]")


def key_shape_counts(lit: str) -> bool:
    """Does a case-insensitive key-shape match count as a key?

    Yes when it carries at least one digit AND one letter (a key typed in lower
    case still has its digits), or when it has no lower-case letter at all -
    exactly what the case-sensitive test pattern accepts, the all-digit 4-5-4
    WON key included. The only thing this rejects is lower-case letters with no
    digit: ordinary dashed words like `retro-agent-local-cache`, which a
    redactor that ate them would turn every path and unit name into noise."""
    if _DIGIT.search(lit) and _LETTER.search(lit):
        return True
    return not _LOWER.search(lit)


def find_key_shapes(text: str) -> list[tuple[int, int, str]]:
    """Every counting key-shape match as (start, end, label), INCLUDING matches
    that overlap one another.

    Overlaps are the reason this is not a plain finditer: matched
    case-insensitively, `sales-notes-` in front of a real key forms a 5x5 with
    the key's first three groups, and a scan that resumed after that match
    would leave the key's last two groups standing. So every start position
    that begins a counting match is reported (each search restarts one
    character after the previous match began) and the caller redacts the union
    of the spans."""
    out: list[tuple[int, int, str]] = []
    if not text:
        return out
    for label, rx in KEY_SHAPES_CI:
        pos = 0
        while True:
            m = rx.search(text, pos)
            if m is None:
                break
            if key_shape_counts(m.group(0)):
                out.append((m.start(), m.end(), label))
            pos = m.start() + 1
    out.sort()
    return out
