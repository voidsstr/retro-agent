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


def strip_blocks(text: str | None) -> str:
    """The hand-over recap and every SHARED MEMORY block removed - strip_injected
    without the '/btw ' step, for a caller that must still see the command."""
    if not text:
        return ""
    return _SHARED_RE.sub("", _RECAP_RE.sub("", text)).strip()


def strip_injected(text: str | None) -> str:
    """Remove what the brain injected into a prompt or answer: the hand-over
    recap, every SHARED MEMORY block, and a leading '/btw '. What remains is
    what the person (or the model) actually wrote."""
    return _LEADING_BTW_RE.sub("", strip_blocks(text), count=1).strip()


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
#
# Every chunker keeps len(heading) + 1 + len(text) <= max_chars (the embedder
# sees heading + "\n" + text, and bge-small reads 512 tokens), never drops
# content (an over-long line is split by characters), and is deterministic:
# the store reuses a chunk's vector when its sha is unchanged (invariant 6), so
# chunking restarts at every section boundary - an edit in one function or
# section changes only that section's chunks.

TOOL_PARTS_MAX = 12
TOOL_RESULT_CHARS = 600
TOOL_INPUT_CHARS = 300
OVERLAP_LINES = 5
OVERLAP_FRACTION = 0.15
_MIN_MAX_CHARS = 64

_MD_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"^[ \t]{0,3}(```|~~~)")


def _norm_max(max_chars) -> int:
    try:
        return max(_MIN_MAX_CHARS, int(max_chars))
    except (TypeError, ValueError):
        return 1000


def _one_line(s) -> str:
    return " ".join(str(s or "").split())


def _clip_heading(h, max_chars: int) -> str:
    """One line, <= HEADING_MAX and <= a third of the chunk, keeping the first
    and last parts of a "a > b > c" path when it has to shorten."""
    h = _one_line(h)
    limit = min(HEADING_MAX, max(8, max_chars // 3))
    if len(h) <= limit:
        return h
    parts = h.split(" > ")
    if len(parts) > 2:
        cand = parts[0] + " > ... > " + parts[-1]
        if len(cand) <= limit:
            return cand
    return h[:limit - 3] + "..."


def _lines(text) -> list[tuple[int, str]]:
    return [(i, ln.rstrip()) for i, ln in enumerate(str(text or "").splitlines(), 1)]


def _chunk(heading: str, text: str, start, end, part: str = "body") -> dict:
    return {"heading": heading, "text": text, "line_start": start, "line_end": end, "part": part}


def _pack_lines(lines, budget) -> list[tuple]:
    """Greedy: consecutive lines joined by "\n" while they fit `budget` (an int,
    or a function of the output chunk's index). An over-long line is split
    into pieces by characters. Returns (line_start, line_end, text)."""
    bud = budget if callable(budget) else (lambda _k: budget)
    out: list[tuple] = []
    cur: list[str] = []
    size = 0
    start = end = None

    def flush():
        nonlocal cur, size, start, end
        if cur:
            out.append((start, end, "\n".join(cur)))
        cur, size, start, end = [], 0, None, None

    for no, line in lines:
        b = max(1, bud(len(out)))
        add = len(line) + (1 if cur else 0)
        if cur and size + add > b:
            flush()
            b = max(1, bud(len(out)))
            add = len(line)
        if len(line) > b:
            flush()
            i = 0
            while i < len(line):
                b = max(1, bud(len(out)))
                out.append((no, no, line[i:i + b]))
                i += b
            continue
        if not cur:
            start = no
        cur.append(line)
        size += add
        end = no
    flush()
    return out


def _paragraphs(lines) -> list[list[tuple]]:
    """Blank-line separated paragraphs; a fenced code block stays one paragraph."""
    paras: list[list[tuple]] = []
    cur: list[tuple] = []
    fence = False
    for no, line in lines:
        if _FENCE.match(line):
            fence = not fence
            cur.append((no, line))
            continue
        if not fence and not line.strip():
            if cur:
                paras.append(cur)
                cur = []
            continue
        cur.append((no, line))
    if cur:
        paras.append(cur)
    return paras


def _pack_paragraphs(lines, budget: int) -> list[tuple]:
    """Whole paragraphs packed greedily (joined by a blank line); a paragraph
    larger than the budget is packed by lines."""
    out: list[tuple] = []
    cur: list[str] = []
    size = 0
    start = end = None
    for para in _paragraphs(lines):
        text = "\n".join(ln for _, ln in para)
        if len(text) > budget:
            if cur:
                out.append((start, end, "\n\n".join(cur)))
                cur, size = [], 0
            out.extend(_pack_lines(para, budget))
            continue
        add = len(text) + (2 if cur else 0)
        if cur and size + add > budget:
            out.append((start, end, "\n\n".join(cur)))
            cur, size = [], 0
            add = len(text)
        if not cur:
            start = para[0][0]
        cur.append(text)
        size += add
        end = para[-1][0]
    if cur:
        out.append((start, end, "\n\n".join(cur)))
    return out


def _window_lines(lines, budget: int, *, overlap_lines: int = OVERLAP_LINES,
                  overlap_fraction: float = OVERLAP_FRACTION) -> list[tuple]:
    """Windows of whole lines, each <= budget, overlapping min(overlap_lines,
    15 %) of the previous window and always advancing >= half of it."""
    out: list[tuple] = []
    i, n = 0, len(lines)
    while i < n:
        j, size = i, 0
        while j < n:
            add = len(lines[j][1]) + (1 if j > i else 0)
            if size + add > budget:
                break
            size += add
            j += 1
        if j == i:                       # one line longer than the budget
            out.extend(_pack_lines([lines[i]], budget))
            i += 1
            continue
        out.append((lines[i][0], lines[j - 1][0], "\n".join(ln for _, ln in lines[i:j])))
        if j >= n:
            break
        count = j - i
        ov = min(overlap_lines, int(count * overlap_fraction))
        i += max(count - ov, (count + 1) // 2, 1)
    return out


def _join_heading(prefix: str, *parts) -> str:
    return " > ".join(p for p in [prefix, *parts] if p)


def _emit(out: list, heading: str, packed, part: str = "body") -> None:
    for start, end, text in packed:
        if text.strip():
            out.append(_chunk(heading, text, start, end, part))


def chunk_markdown(text: str, *, heading_prefix: str, max_chars: int = 1000) -> list[dict]:
    """Sections by heading (outside code fences), then paragraphs. The heading
    is heading_prefix > the section's heading path."""
    max_chars = _norm_max(max_chars)
    sections: list[tuple[list[str], list[tuple]]] = []
    path: list[str] = []
    body: list[tuple] = []
    fence = False
    for no, line in _lines(text):
        if _FENCE.match(line):
            fence = not fence
        elif not fence:
            m = _MD_HEADING.match(line)
            if m:
                sections.append((list(path), body))
                body = []
                level = len(m.group(1))
                path = path[:level - 1] + [_one_line(m.group(2))]
                continue
        body.append((no, line))
    sections.append((list(path), body))
    out: list[dict] = []
    for spath, lines in sections:
        if not any(ln.strip() for _, ln in lines):
            continue
        heading = _clip_heading(_join_heading(heading_prefix, *spath), max_chars)
        _emit(out, heading, _pack_paragraphs(lines, max_chars - len(heading) - 1))
    return out


def chunk_plain(text: str, *, heading_prefix: str, max_chars: int = 1000) -> list[dict]:
    """Paragraphs, then lines, then characters."""
    max_chars = _norm_max(max_chars)
    heading = _clip_heading(heading_prefix, max_chars)
    out: list[dict] = []
    _emit(out, heading, _pack_paragraphs(_lines(text), max_chars - len(heading) - 1))
    return out


# Top-level definitions per language: (regex for a definition line, group 1 = name).
_DEFS: dict[str, list[re.Pattern]] = {
    "python": [re.compile(r"^(?:async[ \t]+def|def|class)[ \t]+([A-Za-z_]\w*)")],
    "js": [
        re.compile(r"^(?:export[ \t]+)?(?:default[ \t]+)?(?:async[ \t]+)?(?:function\*?|class)[ \t]+([A-Za-z_$][\w$]*)"),
        re.compile(r"^(?:export[ \t]+)?(?:const|let|var)[ \t]+([A-Za-z_$][\w$]*)[ \t]*=[ \t]*(?:async[ \t]*)?(?:function\b|\(|[A-Za-z_$][\w$]*[ \t]*=>)"),
        re.compile(r"^(?:export[ \t]+)?(?:declare[ \t]+)?(?:interface|type|enum)[ \t]+([A-Za-z_$][\w$]*)"),
    ],
    "sh": [
        re.compile(r"^function[ \t]+([A-Za-z_][\w:.-]*)"),
        re.compile(r"^([A-Za-z_][\w:.-]*)[ \t]*\(\)[ \t]*(?:\{|$)"),
    ],
    "go": [re.compile(r"^func[ \t]+(?:\([^)]*\)[ \t]*)?([A-Za-z_]\w*)"),
           re.compile(r"^type[ \t]+([A-Za-z_]\w*)")],
    "rust": [re.compile(r"^(?:pub(?:\([^)]*\))?[ \t]+)?(?:async[ \t]+)?(?:unsafe[ \t]+)?"
                        r"(?:fn|struct|enum|trait|impl|mod|macro_rules!)[ \t]*([A-Za-z_][\w]*)")],
    "c": [
        re.compile(r"^(?:typedef[ \t]+)?(?:struct|union|enum|class|namespace|interface)[ \t]+([A-Za-z_]\w*)[^;]*$"),
        re.compile(r"^(?!(?:if|for|while|switch|return|else|do|case|default|sizeof)\b)"
                   r"(?:[A-Za-z_][\w \t\*&:<>,~\[\]]*?[ \t\*&])?([A-Za-z_~][\w:~]*)[ \t]*\([^;]*$"),
    ],
}
# Comment / decorator lines directly above a definition belong to it.
_LEAD = {
    "python": re.compile(r"^(?:@|#)"),
    "js": re.compile(r"^(?://|/\*|\*|@)"),
    "sh": re.compile(r"^#"),
    "go": re.compile(r"^//"),
    "rust": re.compile(r"^(?://|#\[)"),
    "c": re.compile(r"^(?://|/\*|\*|\*/)"),
}
_LANG_BY_EXT = {
    ".py": "python", ".pyw": "python",
    ".c": "c", ".h": "c", ".cc": "c", ".cpp": "c", ".cxx": "c", ".hpp": "c", ".hh": "c",
    ".inl": "c", ".java": "c", ".cs": "c", ".m": "c",
    ".js": "js", ".mjs": "js", ".cjs": "js", ".jsx": "js", ".ts": "js", ".tsx": "js",
    ".sh": "sh", ".bash": "sh", ".zsh": "sh", ".ksh": "sh",
    ".go": "go", ".rs": "rust",
}
_MARKDOWN_EXT = {".md", ".markdown", ".mdx"}
_PLAIN_EXT = {".txt", ".rst", ".text", ".log", ".nfo", ".csv"}


def _sections(lines, lang: str | None) -> list[tuple[str | None, list[tuple]]]:
    pats = _DEFS.get(lang or "", [])
    lead = _LEAD.get(lang or "")
    if not pats:
        return [(None, lines)]
    sections: list[tuple[str | None, list[tuple]]] = [(None, [])]
    for no, line in lines:
        name = None
        if line[:1] not in ("", " ", "\t", "{", "}"):
            for rx in pats:
                m = rx.match(line)
                if m:
                    name = m.group(1).strip()
                    break
        if name is None:
            sections[-1][1].append((no, line))
            continue
        moved: list[tuple] = []
        prev = sections[-1][1]
        while prev and lead is not None and prev[-1][1] and lead.match(prev[-1][1]):
            moved.insert(0, prev.pop())
        sections.append((name, moved + [(no, line)]))
    return [(n, ls) for n, ls in sections if any(ln.strip() for _, ln in ls)]


def chunk_code(text: str, *, heading_prefix: str, lang: str | None = None,
               max_chars: int = 1000) -> list[dict]:
    """One chunk per top-level definition when it fits, else overlapping
    windows of its lines; a language with no definition patterns (or code
    outside any definition) is windowed the same way."""
    max_chars = _norm_max(max_chars)
    out: list[dict] = []
    for name, lines in _sections(_lines(text), lang):
        heading = _clip_heading(_join_heading(heading_prefix, name or ""), max_chars)
        budget = max_chars - len(heading) - 1
        # trim blank lines at both ends of the section
        while lines and not lines[0][1].strip():
            lines = lines[1:]
        while lines and not lines[-1][1].strip():
            lines = lines[:-1]
        whole = "\n".join(ln for _, ln in lines)
        if len(whole) <= budget:
            _emit(out, heading, [(lines[0][0], lines[-1][0], whole)] if lines else [])
        else:
            _emit(out, heading, _window_lines(lines, budget))
    return out


def lang_for_path(path: str) -> str | None:
    name = str(path or "").replace("\\", "/").rsplit("/", 1)[-1]
    dot = name.rfind(".")
    return _LANG_BY_EXT.get(name[dot:].lower()) if dot > 0 else None


def chunk_for_path(path: str, text: str, *, heading_prefix: str,
                   max_chars: int = 1000) -> list[dict]:
    """Markdown for .md, plain prose for .txt/.rst, code (with definitions
    where the language is known, windows otherwise) for everything else."""
    name = str(path or "").replace("\\", "/").rsplit("/", 1)[-1]
    dot = name.rfind(".")
    ext = name[dot:].lower() if dot > 0 else ""
    if ext in _MARKDOWN_EXT:
        return chunk_markdown(text, heading_prefix=heading_prefix, max_chars=max_chars)
    if ext in _PLAIN_EXT:
        return chunk_plain(text, heading_prefix=heading_prefix, max_chars=max_chars)
    return chunk_code(text, heading_prefix=heading_prefix, lang=_LANG_BY_EXT.get(ext),
                      max_chars=max_chars)


def _input_summary(value, limit: int = TOOL_INPUT_CHARS) -> str:
    if isinstance(value, dict):
        parts = []
        for k in sorted(value, key=str):
            v = value[k]
            sv = v if isinstance(v, str) else json_dumps(v)
            parts.append("%s=%s" % (k, _one_line(sv)[:120]))
        s = ", ".join(parts)
    elif isinstance(value, str):
        s = _one_line(value)
    elif value is None:
        s = ""
    else:
        s = _one_line(json_dumps(value))
    return s if len(s) <= limit else s[:limit - 3] + "..."


def json_dumps(v) -> str:
    import json
    try:
        return json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return str(v)


def chunk_turn(prompt: str, answer: str, tools: list[dict], *, title: str,
               max_chars: int = 1000) -> list[dict]:
    """A chat turn: body chunks "Q: <prompt>\nA: <answer>" (the first headed by
    the title, the rest by "Q: <first 120 chars>"), nothing of the prompt or
    answer lost; then up to TOOL_PARTS_MAX part='tool' chunks
    "<name>(<input summary>) -> <result clipped to TOOL_RESULT_CHARS>"."""
    max_chars = _norm_max(max_chars)
    prompt = str(prompt or "")
    answer = str(answer or "")
    out: list[dict] = []
    first_h = _clip_heading(title or "chat turn", max_chars)
    cont_h = _clip_heading("Q: " + _one_line(prompt)[:120], max_chars)
    if prompt.strip() or answer.strip():
        body = "Q: " + prompt.strip() + "\nA: " + answer.strip()
        lines = [(None, ln.rstrip()) for ln in body.split("\n")]
        packed = _pack_lines(lines, lambda k: max_chars - len(first_h if k == 0 else cont_h) - 1)
        for k, (_s, _e, text) in enumerate(packed):
            if text.strip() or k == 0:
                out.append(_chunk(first_h if k == 0 else cont_h, text, None, None, "body"))
    budget = max_chars - len(cont_h) - 1
    for t in list(tools or [])[:TOOL_PARTS_MAX]:
        if not isinstance(t, dict):
            continue
        name = _one_line(t.get("name"))
        if not name:
            continue
        res = t.get("result")
        res = res if isinstance(res, str) else ("" if res is None else json_dumps(res))
        res = _one_line(res)
        if len(res) > TOOL_RESULT_CHARS:
            res = res[:TOOL_RESULT_CHARS - 3] + "..."
        text = "%s(%s) -> %s" % (name, _input_summary(t.get("input")), res)
        if len(text) > budget:
            text = text[:budget - 3] + "..."
        out.append(_chunk(cont_h, text, None, None, "tool"))
    return out
