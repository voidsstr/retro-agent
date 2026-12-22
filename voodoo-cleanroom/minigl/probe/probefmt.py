# SPDX-License-Identifier: MIT
"""probefmt - read and write mglprobe's results format 1 and its raw pixel dumps.

Part of mglx (voodoo-cleanroom/minigl), MIT licence. Python 3, standard library only.
README.md "Results format" is the reference; probe_fmt.h is the writer on the probe's side.

    parse_line(text)        -> Record     one line, with or without its CR LF
    format_line(record)     -> str        the canonical text, without CR LF
    parse_results(path|bytes) -> Results  a whole results file, grouped by case
    read_raw(path|bytes)    -> RawDump    one <out>_<case>_<k>.raw file

Formatting is canonical, so for any line the probe writes, format_line(parse_line(line)) is
the same text, and parse_line(format_line(r)) == r for any record built here. A line that
breaks the grammar raises ProbeFormatError naming the column: a parser that guessed would let
a writer bug pass as data.

Scalars come back as Python values that keep their written form:
    int        a decimal integer
    Word       a bare word (a str)
    Quoted     a quoted string, unescaped (a str; bytes 0x80-0xff come back as latin-1)
    Typed      x: e: f: d: p: h: m: - .value gives the number, float or bytes
A value is always a list of scalars; key= with nothing after it is the empty list.
"""

import hashlib
import re
import struct

__all__ = [
    "ProbeFormatError", "Word", "Quoted", "Typed", "Record", "CaseRun", "Results", "RawDump",
    "parse_line", "format_line", "format_value", "text_scalar", "parse_results", "read_raw",
    "TYPED_LEN",
]

TAG_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
KEY_RE = re.compile(r"[a-z_][a-z0-9_]*=")
WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.+-]*")
INT_RE = re.compile(r"-?(?:0|[1-9][0-9]*)")
HEX_RE = re.compile(r"[0-9a-f]*")
# the probe writes a %s argument as a word only up to this length (pf_isword), else quoted
WORD_MAX = 201

# typed scalars: their digit counts (e: is 4 to 8 with no extra leading zero, h: any even count)
TYPED_LEN = {"x": 8, "f": 8, "d": 16, "p": 8, "m": 32}


class ProbeFormatError(ValueError):
    """A line or file that breaks results format 1."""

    def __init__(self, msg, line=None, col=None, text=None):
        self.msg, self.line, self.col, self.text = msg, line, col, text
        where = ""
        if line is not None:
            where += "line %d" % line
        if col is not None:
            where += (", " if where else "") + "column %d" % (col + 1)
        super().__init__(("%s: %s" % (where, msg)) if where else msg)


class Word(str):
    """A bare word scalar."""

    __slots__ = ()

    def __repr__(self):
        return "Word(%s)" % str.__repr__(self)


class Quoted(str):
    """A quoted string scalar, unescaped."""

    __slots__ = ()

    def __repr__(self):
        return "Quoted(%s)" % str.__repr__(self)


class Typed:
    """A typed scalar: kind is one of x e f d p h m, digits its lower-case hex as written."""

    __slots__ = ("kind", "digits")

    def __init__(self, kind, digits):
        if kind not in "xefdphm" or len(kind) != 1:
            raise ProbeFormatError("unknown typed scalar %r" % kind)
        if not HEX_RE.fullmatch(digits):
            raise ProbeFormatError("%s: wants lower-case hex digits, got %r" % (kind, digits))
        n = len(digits)
        if kind in TYPED_LEN and n != TYPED_LEN[kind]:
            raise ProbeFormatError("%s: wants %d hex digits, got %d" % (kind, TYPED_LEN[kind], n))
        if kind == "e" and not (4 <= n <= 8 and (n == 4 or digits[0] != "0")):
            raise ProbeFormatError("e: wants 4 to 8 hex digits with no extra leading zero, got %r"
                                   % digits)
        if kind == "h" and n % 2:
            raise ProbeFormatError("h: wants whole bytes, got %d hex digits" % n)
        self.kind = kind
        self.digits = digits

    # constructors from values
    @classmethod
    def x(cls, v):
        return cls("x", "%08x" % (v & 0xFFFFFFFF))

    @classmethod
    def e(cls, v):
        if not 0 <= v <= 0xFFFFFFFF:
            raise ProbeFormatError("e: out of range: %r" % v)
        return cls("e", "%04x" % v)

    @classmethod
    def p(cls, v):
        return cls("p", "%08x" % (v & 0xFFFFFFFF))

    @classmethod
    def f(cls, v=None, bits=None):
        if bits is None:
            bits = struct.unpack(">I", struct.pack(">f", v))[0]
        return cls("f", "%08x" % bits)

    @classmethod
    def d(cls, v=None, bits=None):
        if bits is None:
            bits = struct.unpack(">Q", struct.pack(">d", v))[0]
        return cls("d", "%016x" % bits)

    @classmethod
    def h(cls, data):
        return cls("h", bytes(data).hex())

    @classmethod
    def m(cls, digest=None, of=None):
        if of is not None:
            digest = hashlib.md5(bytes(of)).digest()
        if len(digest) != 16:
            raise ProbeFormatError("m: wants a 16-byte digest")
        return cls("m", bytes(digest).hex())

    @property
    def bits(self):
        """The integer the hex digits spell (for f: and d:, the IEEE bits)."""
        if self.kind in "hm":
            raise TypeError("%s: is bytes, not bits" % self.kind)
        return int(self.digits, 16)

    @property
    def value(self):
        """int for x: e: p:, float for f: d: (NaN payloads are lost: use .bits), bytes for h: m:."""
        if self.kind in "xep":
            return int(self.digits, 16)
        if self.kind == "f":
            return struct.unpack(">f", bytes.fromhex(self.digits))[0]
        if self.kind == "d":
            return struct.unpack(">d", bytes.fromhex(self.digits))[0]
        return bytes.fromhex(self.digits)

    def __str__(self):
        return "%s:%s" % (self.kind, self.digits)

    def __repr__(self):
        return "Typed(%r, %r)" % (self.kind, self.digits)

    def __eq__(self, other):
        return isinstance(other, Typed) and (self.kind, self.digits) == (other.kind, other.digits)

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return hash((self.kind, self.digits))


def text_scalar(s):
    """A string as the probe writes a %s argument: a Word when it is one, Quoted otherwise."""
    s = str(s)
    if WORD_RE.fullmatch(s) and len(s) <= WORD_MAX:
        return Word(s)
    return Quoted(s)


def _quote(s):
    out = ['"']
    for ch in s:
        c = ord(ch)
        if c > 0xFF:
            raise ProbeFormatError("a quoted string holds bytes, not %r" % ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif c < 0x20 or c > 0x7E:
            out.append("\\x%02x" % c)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _scalar_text(v):
    if isinstance(v, bool):
        raise ProbeFormatError("a bool is not a scalar: write 0 or 1")
    if isinstance(v, int):
        return str(v)
    if isinstance(v, Typed):
        return str(v)
    if isinstance(v, Quoted):
        return _quote(v)
    if isinstance(v, Word):
        if not WORD_RE.fullmatch(v):
            raise ProbeFormatError("not a word: %r" % str(v))
        return str(v)
    if isinstance(v, str):
        return _scalar_text(text_scalar(v))
    if isinstance(v, float):
        raise ProbeFormatError("floats are never written in decimal: use Typed.f() or Typed.d()")
    raise ProbeFormatError("not a scalar: %r" % (v,))


def format_value(value):
    """A value - one scalar or a list of them - as text."""
    if isinstance(value, (list, tuple)):
        return ",".join(_scalar_text(v) for v in value)
    return _scalar_text(value)


class Record:
    """One line: its tag and its items, in order. items: list of (key or None, [scalars])."""

    __slots__ = ("tag", "items", "lineno")

    def __init__(self, tag, items=(), lineno=None):
        if not TAG_RE.fullmatch(tag or ""):
            raise ProbeFormatError("not a tag: %r" % (tag,))
        self.tag = tag
        self.items = []
        for key, value in items:
            if key is not None and not KEY_RE.fullmatch(key + "="):
                raise ProbeFormatError("not a key: %r" % (key,))
            if not isinstance(value, list):
                value = list(value) if isinstance(value, tuple) else [value]
            self.items.append((key, value))
        self.lineno = lineno

    @classmethod
    def make(cls, tag, *bare, **kv):
        """Record.make("res", Word("x"), n=3, v=[1, 2]) - keyword order is kept."""
        items = [(None, b) for b in bare] + [(k, v) for k, v in kv.items()]
        return cls(tag, items)

    def keys(self):
        return [k for k, _ in self.items if k is not None]

    def bare(self):
        """The values written without a key, in order."""
        return [v for k, v in self.items if k is None]

    def __contains__(self, key):
        return any(k == key for k, _ in self.items)

    def __getitem__(self, key):
        for k, v in self.items:
            if k == key:
                return v
        raise KeyError("%s record has no %s= (line %s)" % (self.tag, key, self.lineno))

    def get(self, key, default=None):
        for k, v in self.items:
            if k == key:
                return v
        return default

    def one(self, key):
        """The single scalar of key=; a list of any other length raises."""
        v = self[key]
        if len(v) != 1:
            raise ValueError("%s %s= has %d scalars, not one (line %s)"
                             % (self.tag, key, len(v), self.lineno))
        return v[0]

    def val(self, key, default=None):
        """Like one(), with Typed and text turned into plain values (int, float, bytes, str)."""
        if key not in self:
            return default
        s = self.one(key)
        if isinstance(s, Typed):
            return s.value
        if isinstance(s, str):
            return str(s)
        return s

    def __eq__(self, other):
        return isinstance(other, Record) and (self.tag, self.items) == (other.tag, other.items)

    def __ne__(self, other):
        return not self.__eq__(other)

    def __repr__(self):
        return "Record(%r, %r)" % (self.tag, self.items)

    def __str__(self):
        return format_line(self)


def format_line(rec):
    """A record as the probe writes it, without the CR LF."""
    parts = [rec.tag]
    for key, value in rec.items:
        text = format_value(value)
        if key is None:
            parts.append(text)
        else:
            parts.append("%s=%s" % (key, text))
    return " ".join(parts)


def _parse_quoted(s, i, lineno):
    j = i + 1
    out = []
    n = len(s)
    while True:
        if j >= n:
            raise ProbeFormatError("unterminated quoted string", lineno, i)
        ch = s[j]
        if ch == '"':
            return Quoted("".join(out)), j + 1
        if ch == "\\":
            nxt = s[j + 1] if j + 1 < n else ""
            if nxt == "\\" or nxt == '"':
                out.append(nxt)
                j += 2
            elif nxt == "x" and re.fullmatch(r"[0-9a-f]{2}", s[j + 2:j + 4]):
                c = int(s[j + 2:j + 4], 16)
                if 0x20 <= c <= 0x7E:
                    raise ProbeFormatError("\\x%02x escapes a printable byte" % c, lineno, j)
                out.append(chr(c))
                j += 4
            else:
                raise ProbeFormatError("bad escape in a quoted string", lineno, j)
        elif 0x20 <= ord(ch) <= 0x7E:
            out.append(ch)
            j += 1
        else:
            raise ProbeFormatError("raw byte 0x%02x in a quoted string" % ord(ch), lineno, j)


def _parse_scalar(s, i, lineno):
    ch = s[i]
    if ch == '"':
        return _parse_quoted(s, i, lineno)
    if ch in "xefdphm" and s[i + 1:i + 2] == ":":
        m = re.compile(r"[0-9A-Za-z]*").match(s, i + 2)
        try:
            return Typed(ch, m.group(0)), m.end()
        except ProbeFormatError as e:
            raise ProbeFormatError(e.msg, lineno, i) from None
    if ch == "-" or ch.isdigit():
        m = INT_RE.match(s, i)
        if not m or m.group(0) == "-0":
            raise ProbeFormatError("bad integer", lineno, i)
        return int(m.group(0)), m.end()
    m = WORD_RE.match(s, i)
    if m:
        return Word(m.group(0)), m.end()
    raise ProbeFormatError("not a scalar: %r" % s[i:i + 12], lineno, i)


def parse_line(text, lineno=None):
    """One line of results format 1 (a trailing CR LF or LF is allowed)."""
    if isinstance(text, (bytes, bytearray)):
        try:
            text = bytes(text).decode("ascii")
        except UnicodeDecodeError as e:
            raise ProbeFormatError("a byte that is not ASCII", lineno, e.start) from None
    if text.endswith("\r\n"):
        text = text[:-2]
    elif text.endswith("\n"):
        text = text[:-1]
    for k, ch in enumerate(text):
        if not 0x20 <= ord(ch) <= 0x7E:
            raise ProbeFormatError("control or non-ASCII byte 0x%02x" % ord(ch), lineno, k)
    m = TAG_RE.match(text)
    if not m:
        raise ProbeFormatError("no tag", lineno, 0)
    tag = m.group(0)
    i = m.end()
    n = len(text)
    items = []
    if i < n and text[i] != " ":
        raise ProbeFormatError("the tag runs into %r" % text[i], lineno, i)
    while i < n:
        i += 1  # the separating space
        key = None
        km = KEY_RE.match(text, i)
        if km:
            key = km.group(0)[:-1]
            i = km.end()
        value = []
        if i < n and text[i] != " ":
            while True:
                v, i = _parse_scalar(text, i, lineno)
                value.append(v)
                if i < n and text[i] == ",":
                    i += 1
                    if i >= n or text[i] == " ":
                        raise ProbeFormatError("a list ends in a comma", lineno, i - 1)
                    continue
                break
            if i < n and text[i] != " ":
                raise ProbeFormatError("a scalar runs into %r" % text[i], lineno, i)
        items.append((key, value))
    return Record(tag, items, lineno)


class CaseRun:
    """The records of one case, from its "case" record to its "endcase" (both included)."""

    def __init__(self, cid):
        self.id = cid
        self.records = []
        self.end = None

    @property
    def status(self):
        return self.end.val("status") if self.end is not None else None

    def by_tag(self, tag):
        return [r for r in self.records if r.tag == tag]

    def res(self, **match):
        """The res records whose keys equal every given value (compared as plain text)."""
        out = []
        for r in self.records:
            if r.tag != "res":
                continue
            ok = True
            for k, want in match.items():
                v = r.get(k)
                if v is None or len(v) != 1 or str(v[0]) != str(want):
                    ok = False
                    break
            if ok:
                out.append(r)
        return out


class Results:
    """A parsed results file: every record, the header, case definitions and runs."""

    def __init__(self, records, tail=b""):
        self.records = records
        self.tail = tail  # bytes after the last CR LF: a run that died mid-line
        self.casedefs = {}
        self.cases = {}
        self.order = []
        cur = None
        for r in records:
            if r.tag == "casedef":
                self.casedefs[str(r.one("id"))] = r
            elif r.tag == "case":
                cur = CaseRun(str(r.one("id")))
                self.cases[cur.id] = cur
                self.order.append(cur.id)
            if cur is not None:
                cur.records.append(r)
                if r.tag == "end" and str(r.one("id")) == cur.id:
                    cur.end = r
                if r.tag == "endcase":
                    cur = None

    @property
    def header(self):
        return self.records[0] if self.records else None

    @property
    def done(self):
        for r in reversed(self.records):
            if r.tag == "done":
                return r
        return None

    def by_tag(self, tag):
        return [r for r in self.records if r.tag == tag]


def _bytes_of(src):
    if isinstance(src, (bytes, bytearray)):
        return bytes(src)
    with open(src, "rb") as f:
        return f.read()


def parse_results(src):
    """A whole results file (a path or its bytes). Lines end in CR LF; strict."""
    data = _bytes_of(src)
    lines = data.split(b"\r\n")
    tail = lines.pop()  # "" when the file ends with CR LF
    records = []
    for no, raw in enumerate(lines, 1):
        if b"\n" in raw or b"\r" in raw:
            raise ProbeFormatError("a bare CR or LF inside a line", no)
        records.append(parse_line(raw, no))
    if not records or records[0].tag != "MGLPROBE":
        raise ProbeFormatError("the first record is not MGLPROBE", 1)
    if records[0].bare() != [[1]]:
        raise ProbeFormatError("not results format 1: %s" % format_line(records[0]), 1)
    return Results(records, tail)


class RawDump:
    """One raw dump: the header record and the pixel bytes glReadPixels returned."""

    def __init__(self, header, data):
        self.header = header
        self.data = data
        x, y, w, h = header["rect"]
        self.x, self.y, self.w, self.h = x, y, w, h
        self.fmt = header.val("fmt")
        self.type = header.val("type")
        self.align = header.val("align")
        self.stride = header.val("stride")
        self.rowbytes = header.val("rowbytes")
        self.need = header.val("need")
        self.case = str(header.one("case"))
        self.label = str(header.one("label"))
        self.frame = header.val("frame")
        if len(data) != self.need:
            raise ProbeFormatError("raw dump holds %d bytes, its header says need=%d"
                                   % (len(data), self.need))
        if self.h > 0 and self.need != self.stride * (self.h - 1) + self.rowbytes:
            raise ProbeFormatError("need=%d is not stride*(h-1)+rowbytes" % self.need)

    @property
    def md5(self):
        return hashlib.md5(self.data).hexdigest()

    def row(self, k):
        """Row k counted from the bottom (k = 0 is window row y), rowbytes long."""
        off = k * self.stride
        return self.data[off:off + self.rowbytes]

    def pixel(self, wx, wy, bpp=3):
        """The bytes of window pixel (wx, wy); None outside the dump."""
        if not (self.x <= wx < self.x + self.w and self.y <= wy < self.y + self.h):
            return None
        off = (wy - self.y) * self.stride + (wx - self.x) * bpp
        return self.data[off:off + bpp]


def read_raw(src):
    """A <out>_<case>_<k>.raw file: one header line (CR LF), then exactly need bytes."""
    data = _bytes_of(src)
    k = data.find(b"\r\n")
    if k < 0:
        raise ProbeFormatError("raw dump has no header line")
    header = parse_line(data[:k], 1)
    if header.tag != "MGLPROBE-RAW" or header.bare() != [[1]]:
        raise ProbeFormatError("not a format-1 raw dump: %s" % format_line(header), 1)
    return RawDump(header, data[k + 2:])
