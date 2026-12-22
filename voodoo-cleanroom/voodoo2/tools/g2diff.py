#!/usr/bin/env python3
"""g2diff.py - compare two g2rec logs as (state, drawn triangle) sequences (plan 6.4 step 2).

    python3 g2diff.py diff  A.log B.log [--noise noise.json | --ref2 R2.log] [--json out.json]
                            [--window 3] [--offset auto|N] [--search 30] [--frames 340-365]
                            [--session N] [--strict] [--allow-alarms] [--report 20]
    python3 g2diff.py learn R1.log R2.log -o noise.json [--window 3] [--session N] [--strict]
    python3 g2diff.py show  A.log [--frame N] [--session N] [--strict]

A is the reference (332ee07b, R1), B the build under test (mglx). Each log is replayed call by
call: the Glide state is followed from the session's first call (G2REC_OUTSIDE=state, the
default, logs every state and texture call outside the frame window for exactly this), and
every draw inside the window becomes a list of ELEMENTS - one per drawn triangle, clear, LFB
access or splash - each carrying the state that can still change its pixels. Two frames are
the same when their element lists are equal.

What is left out of the comparison, and why, is g2rec/README.md "g2diff: normalisation rules".
Those rules were written before the first diff; a rule added later needs its reason written
there too (plan 6.4, review item 14). --strict turns off the masking rules (5's culling, 6, 7,
8) and compares every state value and every vertex field; placement (rules 1-4) still applies.

Frames are matched by content, never by swap number (rule 10): each frame of A is matched to
the frame of B within +-W swaps of A's number plus the offset (by default estimated from the
content) that has the most elements in common. The best must be clearly better than the second
best or the frame is AMBIGUOUS; a frame whose counterpart may lie outside B's window is an EDGE
frame and is not compared unless B holds an exact match.

Noise (rule 11): `learn` (or --ref2) compares two reference runs; element classes and global
keys that differ between them are left out of the comparison and counted.

Exit: 0 SAME; 1 DIFFERS (a frame differs, global state differs, or a log carries a '!!!' line);
2 usage, or a file that is not a g2rec log; 3 INCOMPLETE (nothing compared, a frame without a
unique match, a draw whose texture this log never saw, a cut line, or state the log cannot
know).
"""
import argparse
import collections
import difflib
import hashlib
import importlib.util
import json
import math
import mmap
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
G2REC_DIR = os.path.join(HERE, "g2rec")
SIGS = os.path.join(G2REC_DIR, "sigs.txt")

# ---- Glide 2 values (interface facts, re-declared; README "g2diff: normalisation rules") ------
KNOWN_FNS = frozenset((0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0x10))
FACTOR_FNS = frozenset((3, 4, 5, 6, 7, 8, 9, 0x10))   # multiply by the factor
OTHER_FNS = frozenset((3, 4, 5, 6, 7, 8))              # read "other"
LOCAL_FNS = frozenset((1, 4, 6, 7, 8, 9, 0x10))        # read "local"
LOCAL_ALPHA_FNS = frozenset((2, 5, 8, 0x10))           # add "local alpha"
ALL_READS = frozenset(("local", "other", "alocal", "aother", "texa", "texrgb"))
FACTOR_READS = {0: frozenset(), 1: frozenset(("local",)), 2: frozenset(("aother",)),
                3: frozenset(("alocal",)), 4: frozenset(("texa",)), 5: frozenset(("texrgb",)),
                6: ALL_READS, 7: ALL_READS}
GLIDE_TMU_FNS = frozenset((1, 2, 4, 5, 6, 7, 8, 9, 0x10))   # grTexCombine's tmuMask test
SRC_ALPHA_SF = frozenset((1, 5, 0xF))     # SRC_ALPHA, ONE_MINUS_SRC_ALPHA, ALPHA_SATURATE
SRC_ALPHA_DF = frozenset((1, 5))
EVERYTHING = ("it_rgb", "it_a", "const", "tex", "depth")
C_LOCAL = {0: ("it_rgb",), 1: ("const",)}                 # grColorCombine local
C_OTHER = {0: ("it_rgb",), 1: ("tex",), 2: ("const",)}    # grColorCombine other
A_LOCAL = {0: ("it_a",), 1: ("const",), 2: ("depth",)}    # grAlphaCombine local
A_OTHER = {0: ("it_a",), 1: ("tex",), 2: ("const",)}      # grAlphaCombine other
# guColorCombineFunction(fnc) -> grColorCombine(function, factor, local, other, invert), delta0
GU_COLOR = {0x0: ((0, 0, 1, 2, 0), 0), 0x1: ((1, 0, 1, 2, 0), 0), 0x2: ((1, 0, 0, 2, 0), 0),
            0x3: ((1, 0, 0, 2, 0), 1), 0x4: ((3, 8, 1, 1, 0), 0), 0x5: ((3, 1, 1, 1, 0), 0),
            0x6: ((3, 1, 0, 1, 0), 0), 0x7: ((3, 1, 0, 1, 0), 1), 0x8: ((5, 1, 0, 1, 0), 0),
            0x9: ((3, 3, 1, 1, 0), 0), 0xa: ((4, 3, 0, 1, 0), 0), 0xb: ((4, 8, 0, 1, 0), 0),
            0xc: ((6, 8, 0, 1, 0), 0), 0xd: ((7, 4, 1, 0, 0), 0), 0xe: ((4, 3, 0, 1, 0), 0),
            0xf: ((5, 1, 0, 1, 0), 0), 0x10: ((0, 0, 1, 2, 1), 0)}
# guAlphaSource(mode) -> grAlphaCombine(...)
GU_ALPHA = {0: (1, 0, 1, 2, 0), 1: (1, 0, 0, 2, 0), 2: (3, 8, 1, 1, 0), 3: (3, 1, 0, 1, 0)}
# gr/guTexCombineFunction(tmu, fnc) -> grTexCombine(rgb_fn, rgb_fac, a_fn, a_fac, rgb_inv, a_inv)
TEX_FN = {0x0: (0, 0, 0, 0, 0, 0), 0x1: (1, 0, 1, 0, 0, 0), 0x2: (3, 8, 3, 8, 0, 0),
          0x3: (4, 8, 4, 8, 0, 0), 0x4: (3, 1, 3, 1, 0, 0), 0x5: (6, 8, 6, 8, 0, 0),
          0x6: (7, 0xc, 7, 0xc, 0, 0), 0x7: (7, 4, 7, 4, 0, 0), 0x8: (7, 0xd, 7, 0xd, 0, 0),
          0x9: (7, 5, 7, 5, 0, 0), 0xa: (0, 0, 0, 0, 1, 1)}
RES = {0: (320, 200), 1: (320, 240), 2: (400, 256), 3: (512, 384), 4: (640, 200), 5: (640, 350),
       6: (640, 400), 7: (640, 480), 8: (800, 600), 9: (960, 720), 10: (856, 480), 11: (512, 256),
       12: (1024, 768), 13: (1280, 1024), 14: (1600, 1200), 15: (400, 300)}
F_ONE = 0x3F800000
TRI_KINDS = ("tri", "aatri", "mptri", "cliptri")
POLY_KINDS = ("planar", "aapoly", "clippoly", "line", "aaline", "point", "aapoint")
GLOBAL_CALLS = ("grGlideShamelessPlug", "grSstControl", "grSstConfigPipeline", "grSstVidMode",
                "grSstSelect")
MIN_SIM = 0.5          # a best match below this is no match
MARGIN = 0.02          # the best must beat the second best by this much
VERDICT_EXIT = {"SAME": 0, "DIFFERS": 1, "INCOMPLETE": 3}


class G2DiffError(Exception):
    """a log that cannot be read, or arguments that do not fit: exit 2"""


def load_sigs(path=SIGS):
    spec = importlib.util.spec_from_file_location("g2rec_gen", os.path.join(G2REC_DIR, "gen.py"))
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    try:
        rows = gen.load_sigs(path)
    except SystemExit as e:
        raise G2DiffError(str(e))
    return {r.name: r for r in rows}


def f32(bits):
    return struct.unpack("<f", struct.pack("<I", bits & 0xFFFFFFFF))[0]


def r32(x):
    """x rounded to a float, as C stores it in a float variable"""
    try:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError:
        return math.copysign(math.inf, x)


def px(bits):
    """a coordinate's whole pixel, for alignment only"""
    x = f32(bits)
    return int(round(x)) if math.isfinite(x) and abs(x) < 1e9 else "nf"


def split_args(s):
    """a call line's arguments: space separated, except inside s:"..." (\\" escapes)"""
    out, i, n = [], 0, len(s)
    while i < n:
        if s[i] == " ":
            i += 1
            continue
        if s.startswith('s:"', i):
            j = i + 3
            while j < n and s[j] != '"':
                j += 2 if s[j] == "\\" else 1
            j = min(j + 1, n)
            out.append(s[i:j])
            i = j
        else:
            j = s.find(" ", i)
            j = n if j < 0 else j
            out.append(s[i:j])
            i = j
    return out


def num(tok):
    """an argument as an integer: decimal, 0x hex, or a prefixed hex value (a: p: h: fn: o: f:)"""
    if ":" in tok:
        pre, v = tok.split(":", 1)
        if pre in ("a", "p", "h", "fn", "o", "f"):
            return 0 if v in ("", "null") else int(v, 16)
        raise ValueError("not a number: %r" % tok)
    if tok.startswith(("0x", "-0x")):
        return int(tok, 16)
    return int(tok)


def parse_ti(tok):
    """ti:small,large,aspect,fmt,p:XXXXXXXX -> (small, large, aspect, fmt); ti:null -> None"""
    if not tok.startswith("ti:") or tok == "ti:null":
        return None
    parts = tok[3:].split(",")
    if len(parts) < 4:
        raise ValueError("bad texinfo %r" % tok)
    return tuple(int(x) for x in parts[:4])


def norm_arg(spec, tok):
    """an argument with its placement removed (rule 1): pointers, handles, addresses, callbacks
    and out buffers keep only whether they were null"""
    t = spec.split(":")[0]
    if t in ("p", "img", "h", "fn", "out", "a"):
        try:
            return t + (":null" if num(tok) == 0 else ":*")
        except ValueError:
            return t + ":?"
    if t == "ti":
        try:
            ti = parse_ti(tok)
        except ValueError:
            return "ti:?"
        return ("ti",) + (ti or ())
    return tok


class Call:
    __slots__ = ("name", "tok", "cont", "frame", "lineno", "trunc", "sig", "full")

    def __init__(self, name, tok, frame, full, lineno, trunc, sig):
        self.name, self.tok, self.frame, self.full = name, tok, frame, full
        self.lineno, self.trunc, self.sig, self.cont = lineno, trunc, sig, []

    def arg(self, name):
        for k, a in enumerate(self.sig.args):
            if a[0] == name:
                return self.tok[k]
        raise KeyError(name)

    def i(self, name):
        return num(self.arg(name))

    def lines(self, prefix):
        return [c for c in self.cont if c.startswith(prefix)]


# ---- the log file -------------------------------------------------------------------------------
LOG_RE = re.compile(r"^# log (.*) max=(\d+) frames=(\S+) outside=(\S+) dump=(\d+) flush=(\d+)")


class SessionInfo:
    def __init__(self, num_, path, offset, lineno):
        self.num, self.path, self.offset, self.lineno = num_, path, offset, lineno
        self.header, self.alarms, self.notes = [], [], []
        self.frames_spec, self.outside, self.dump = "all", "state", 0
        self.capped = None
        self.swaps = 0
        self.windows = 0
        self.complete = set()          # frames ended by a @swap
        self.full = set()              # frames logged in full (inside a window, or outside=all)
        self.intervals = collections.Counter()
        self.first_window = None
        self.state_unknown = False


def scan_sessions(path):
    """-> [SessionInfo] with the byte offset of each '# g2rec' header; counts swaps and windows"""
    out = []
    try:
        fh = open(path, "rb")
    except OSError as e:
        raise G2DiffError("%s: %s" % (path, e))
    with fh:
        off, lineno = 0, 0
        for raw in fh:
            lineno += 1
            if raw.startswith(b"# g2rec "):
                m = re.search(rb"session=(\d+)", raw)
                out.append(SessionInfo(int(m.group(1)) if m else len(out) + 1, path, off, lineno))
            elif out:
                if raw.startswith(b"@swap "):
                    out[-1].swaps += 1
                elif raw.startswith(b"@window "):
                    out[-1].windows += 1
            elif raw.strip():
                raise G2DiffError("%s:%d: not a g2rec log (no '# g2rec' header before %r)"
                                  % (path, lineno, raw[:60].decode("latin-1")))
            off += len(raw)
    if not out:
        raise G2DiffError("%s: no '# g2rec' session in the file" % path)
    return out


def pick_session(sessions, want, path):
    if want is not None:
        for s in sessions:
            if s.num == want:
                return s
        raise G2DiffError("%s: no session %d (it holds %s)" % (path, want, [x.num for x in sessions]))
    if len(sessions) == 1:
        return sessions[0]
    live = [s for s in sessions if s.swaps and s.windows]
    if len(live) == 1:
        return live[0]
    raise G2DiffError("%s holds %d sessions (%s), %d with swaps in a window: name one with "
                      "--session" % (path, len(sessions),
                                     ", ".join("%d: %d swaps" % (s.num, s.swaps) for s in sessions),
                                     len(live)))


def stream_session(info, sigs, sink):
    """feed one session's calls, in order and with their continuation lines, to sink(call)"""
    pending = None
    cur, inwin = 1, False              # the recorder counts frames from 1 (rec_rt.h rt_frame)
    with open(info.path, "rb") as fh:
        fh.seek(info.offset)
        lineno = info.lineno - 1
        first = True
        for raw in fh:
            lineno += 1
            line = raw.decode("latin-1").rstrip("\r\n")
            if line.startswith("# g2rec "):
                if not first:
                    break
                first = False
                info.header.append(line)
                continue
            if not line:
                continue
            if line.startswith("#"):
                info.header.append(line)
                m = LOG_RE.match(line)
                if m:
                    info.frames_spec, info.outside, info.dump = m.group(3), m.group(4), int(m.group(5))
                continue
            if line.startswith("!!!"):
                info.alarms.append(line)
                continue
            if line.startswith("."):
                if pending is not None:
                    pending.cont.append(line)
                continue
            if line.startswith("@"):
                w = line.split()
                if w[0] in ("@swap", "@window", "@window-end", "@cap") and pending is not None:
                    sink(pending)
                    pending = None
                if w[0] == "@swap":
                    n = int(w[1])
                    if n != cur:
                        info.notes.append("line %d: @swap %d where frame %d was expected" % (lineno, n, cur))
                    info.complete.add(n)
                    if inwin or info.outside == "all":
                        info.full.add(n)
                        for p in w[2:]:
                            if p.startswith("interval="):
                                info.intervals[p[9:]] += 1
                    cur = n + 1
                elif w[0] == "@window":
                    inwin = True
                    if info.first_window is None:
                        info.first_window = int(w[1])
                    if int(w[1]) != cur:
                        info.notes.append("line %d: @window %s in frame %d" % (lineno, w[1], cur))
                elif w[0] == "@window-end":
                    inwin = False
                elif w[0] == "@cap":
                    info.capped = line
                continue
            trunc = line.endswith(" +trunc")
            if trunc:
                line = line[:-len(" +trunc")]
            tok = split_args(line)
            if pending is not None:
                sink(pending)
                pending = None
            sig = sigs.get(tok[0]) if tok else None
            if sig is None:
                info.notes.append("line %d: %r is not a Glide call in sigs.txt" % (lineno, line[:40]))
                continue
            if len(tok) - 1 != len(sig.args) and not trunc:
                info.notes.append("line %d: %s has %d argument(s), its signature %d"
                                  % (lineno, tok[0], len(tok) - 1, len(sig.args)))
                trunc = True
            pending = Call(tok[0], tok[1:], cur, inwin or info.outside == "all", lineno, trunc, sig)
        if pending is not None:
            sink(pending)


# ---- texture memory, by content (rule 2) --------------------------------------------------------
def tex_dims(lod, aspect, fmt):
    """(w, h, bytes per texel) of a level: lod 0 is 256 wide, aspect 3 is square"""
    if not (0 <= lod <= 8 and 0 <= aspect <= 6 and 0 <= fmt <= 15):
        return None
    s = 256 >> lod
    w = h = s
    if aspect < 3:
        h = s >> (3 - aspect)
    elif aspect > 3:
        w = s >> (aspect - 3)
    return max(w, 1), max(h, 1), (1 if fmt < 8 else 2)


def level_in(lod, evenodd):
    """GR_MIPMAPLEVELMASK_EVEN (1) holds lods 0, 2, 4...; ODD (2) the others; BOTH (3) all"""
    if evenodd == 1:
        return lod % 2 == 0
    if evenodd == 2:
        return lod % 2 == 1
    return True


def level_offset(large, lod, aspect, fmt, evenodd):
    """the byte offset of `lod` in a chain that starts at `large`: the minimal footprint (no
    alignment between levels; rule 2)"""
    off = 0
    for l in range(large, lod):
        if level_in(l, evenodd):
            d = tex_dims(l, aspect, fmt)
            off += d[0] * d[1] * d[2]
    return off


class Level:
    """one level's content: the updates since the last whole write, and its bytes when the raw
    dump holds them"""
    __slots__ = ("h", "rowbytes", "updates", "data", "covered")

    def __init__(self, h, rowbytes):
        self.h, self.rowbytes = h, rowbytes
        self.updates, self.data, self.covered = [], None, None

    def write(self, t, max_t, md5, data):
        whole = t == 0 and max_t == self.h - 1
        if whole:
            self.updates = [(t, max_t, md5)]
        else:
            self.updates.append((t, max_t, md5))
        if data is None or len(data) != (max_t - t + 1) * self.rowbytes:
            self.data = self.covered = None          # bytes unknown from here on
            return
        if whole or self.data is None:
            self.data = bytearray(self.h * self.rowbytes)
            self.covered = bytearray(self.h)
        self.data[t * self.rowbytes:(max_t + 1) * self.rowbytes] = data
        for r in range(t, max_t + 1):
            self.covered[r] = 1

    def ident(self):
        """("L", md5) the level's bytes; ("C", ...) one level of a chain hashed whole (no dump);
        ("U", updates) a whole write and the partial ones since; ("U?", updates) partial writes
        over bytes this log never saw; ("?", why) content the recorder does not hash"""
        first = self.updates[0][2] if self.updates else ""
        if first.startswith("rle-unhashed"):
            return ("?", first)
        if len(self.updates) == 1 and self.updates[0][:2] == (0, self.h - 1):
            return ("C", first) if first.startswith("chain:") else ("L", first)
        if self.data is not None and all(self.covered):
            return ("L", hashlib.md5(bytes(self.data)).hexdigest())
        whole_first = self.updates[0][:2] == (0, self.h - 1)
        return ("U" if whole_first else "U?", tuple(self.updates))


class TexMem:
    """what lives where. A slot is (tmu, start, large, aspect, fmt, evenOdd) - one chain layout
    at one address - holding {lod: Level}; each level's byte range is indexed in 64 KB buckets,
    so that a download over another slot's bytes marks that level overwritten"""

    def __init__(self):
        self.slots = {}
        self.buckets = {}

    def write_level(self, tmu, start, lod, large, aspect, fmt, evenodd, t, max_t, md5, data):
        d = tex_dims(lod, aspect, fmt)
        if d is None or lod < large or not (0 <= t <= max_t < d[1]) or not level_in(lod, evenodd):
            return False
        w, h, bpp = d
        key = (tmu, start, large, aspect, fmt, evenodd)
        slot = self.slots.get(key)
        if slot is None:
            slot = self.slots[key] = {"lods": {}, "ranges": {}, "clobbered": set()}
        lv = slot["lods"].get(lod)
        if lv is None:
            lv = slot["lods"][lod] = Level(h, w * bpp)
        lv.write(t, max_t, md5, data)
        if t == 0 and max_t == h - 1:
            slot["clobbered"].discard(lod)
        if lod not in slot["ranges"]:
            lo = start + level_offset(large, lod, aspect, fmt, evenodd)
            slot["ranges"][lod] = (lo, lo + w * h * bpp)
            for b in range(lo >> 16, ((lo + w * h * bpp - 1) >> 16) + 1):
                self.buckets.setdefault((tmu, b), set()).add((key, lod))
        lo = slot["ranges"][lod][0]
        self._clobber(key, tmu, lo + t * w * bpp, lo + (max_t + 1) * w * bpp)
        return True

    def write_chain(self, tmu, start, small, large, aspect, fmt, evenodd, md5, data):
        """grTexDownloadMipMap: every level large..small is in the data; the TMU keeps those its
        evenOdd mask names. Per level from the dump; without it, one identity for the chain"""
        off = 0
        for l in range(large, small + 1):
            d = tex_dims(l, aspect, fmt)
            if d is None:
                return
            n = d[0] * d[1] * d[2]
            part = data[off:off + n] if data is not None else None
            off += n
            if not level_in(l, evenodd):
                continue
            if part is not None and len(part) == n:
                self.write_level(tmu, start, l, large, aspect, fmt, evenodd, 0, d[1] - 1,
                                 hashlib.md5(part).hexdigest(), part)
            else:
                self.write_level(tmu, start, l, large, aspect, fmt, evenodd, 0, d[1] - 1,
                                 "chain:%s:%d" % (md5, l), None)

    def _clobber(self, key, tmu, lo, hi):
        if hi <= lo:
            return
        seen = set()
        for b in range(lo >> 16, ((hi - 1) >> 16) + 1):
            for entry in self.buckets.get((tmu, b), ()):
                k2, lod = entry
                if k2 == key or entry in seen:
                    continue
                seen.add(entry)
                a, z = self.slots[k2]["ranges"][lod]
                if a < hi and lo < z:
                    self.slots[k2]["clobbered"].add(lod)

    def ident(self, tmu, start, small, large, aspect, fmt, evenodd):
        slot = self.slots.get((tmu, start, large, aspect, fmt, evenodd))
        out = []
        for l in range(large, small + 1):
            if not level_in(l, evenodd):
                continue
            if slot is None or l not in slot["lods"]:
                out.append(("?",))
            elif l in slot["clobbered"]:
                out.append(("X",))
            else:
                out.append(slot["lods"][l].ident())
        return tuple(out)


class Table:
    """a palette (256 entries) or an NCC table (one 112-byte unit): content by its updates"""
    __slots__ = ("updates", "data", "covered")

    def __init__(self):
        self.updates, self.data, self.covered = [], None, None

    def write(self, start, end, md5, data, size, unit):
        whole = start == 0 and end == size - 1
        if whole:
            self.updates = [(start, end, md5)]
        else:
            self.updates.append((start, end, md5))
        if data is None or len(data) != (end - start + 1) * unit:
            self.data = self.covered = None
            return
        if whole or self.data is None:
            self.data = bytearray(size * unit)
            self.covered = bytearray(size)
        self.data[start * unit:(end + 1) * unit] = data
        for k in range(start, end + 1):
            self.covered[k] = 1

    def ident(self, size):
        if len(self.updates) == 1 and self.updates[0][:2] == (0, size - 1):
            return ("T", self.updates[0][2])
        if self.data is not None and all(self.covered):
            return ("T", hashlib.md5(bytes(self.data)).hexdigest())
        return ("U" if self.updates[0][:2] == (0, size - 1) else "U?", tuple(self.updates))


# ---- what a combine unit reads (rules 6, 7) -------------------------------------------------------
def combine_reads(fn, fac):
    """the inputs one combine unit reads under Glide 2's function and factor: 'local', 'other',
    'alocal' (local alpha), 'aother' (other alpha), 'texa'/'texrgb' (a factor from the texture:
    in a TMU, the detail factor and the LOD fraction). An unknown function reads everything."""
    if fn not in KNOWN_FNS:
        return set(ALL_READS)
    r = set()
    if fn in LOCAL_ALPHA_FNS:
        r.add("alocal")
    if fn in FACTOR_FNS and fac == 0:         # a zero factor: factor * (...) vanishes
        if fn in (4, 7, 9):                    # ... + local
            r.add("local")
        return r
    if fn in LOCAL_FNS:
        r.add("local")
    if fn in OTHER_FNS:
        r.add("other")
    if fn in FACTOR_FNS:
        r |= FACTOR_READS[fac & 7]
    return r


def canon_combine(cmb, reads):
    """a colour/alpha combine with the fields its function does not read set to None"""
    fn, fac, loc, oth, inv = cmb
    return (fn, fac if fn in FACTOR_FNS or fn not in KNOWN_FNS else None,
            loc if "local" in reads else None, oth if "other" in reads else None, inv)


def canon_tex_combine(tc):
    rf, rfac, af, afac, ri, ai = tc

    def keep(f, fac):
        return fac if f in FACTOR_FNS or f not in KNOWN_FNS else None
    return (rf, keep(rf, rfac), af, keep(af, afac), ri, ai)


def tmu_reads(tc):
    return combine_reads(tc[0], tc[1]) | combine_reads(tc[2], tc[3])


# ---- the replay ---------------------------------------------------------------------------------------
class Replay:
    """follows the Glide state through one session and turns every draw of a fully logged frame
    into elements: (kind, state, payload)"""

    def __init__(self, info, sigs, strict=False):
        self.info, self.strict = info, strict
        self.frames = collections.OrderedDict()      # frame -> [element]
        self.dropped = collections.Counter()          # frame -> triangles Glide does not draw
        self.unknown = collections.Counter()          # frame -> draws sampling unseen texels
        self.clobbered = collections.Counter()        # frame -> draws sampling overwritten texels
        self.cut = collections.Counter()              # frame -> draws the log does not hold whole
        self.inexact = collections.Counter()          # frame -> draws whose texels are known by
                                                      # their downloads, not their bytes
        self.globals = []                             # (key, value) in order
        self.snap = {}
        self.tex = TexMem()
        self.tables = {}
        self.mm = {}
        self.k = {}
        self.live_cache = None
        self.dump = None
        self._open_dump()
        self.reset(7, 0, 2)
        stream_session(info, sigs, self)
        if info.dump and self.dump is None:
            info.notes.append("the log names a raw dump but %s.bin is missing or empty: texture "
                              "identity falls back to the downloads as logged (rule 2)" % info.path)
        for f in list(self.frames):
            if f not in info.full or f not in info.complete:
                del self.frames[f]
        for f in sorted(info.full & info.complete):
            self.frames.setdefault(f, [])
        self.frames = collections.OrderedDict(sorted(self.frames.items()))
        if info.outside == "none" and info.frames_spec != "all" and (info.first_window or 0) > 0:
            info.notes.append("the log holds no state before frame %d (G2REC_OUTSIDE=none): the "
                              "state at its draws is not known" % info.first_window)
            info.state_unknown = True

    def _open_dump(self):
        p = self.info.path + ".bin"
        if not os.path.exists(p):
            return
        try:
            with open(p, "rb") as fh:
                self.dump = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        except (OSError, ValueError):
            self.dump = None

    def dumped(self, line):
        """the bytes a .md5 line hashed, from the raw dump, checked against the md5"""
        if self.dump is None or " dump=" not in line:
            return None
        w = line.split()
        try:
            off = int(w[-1].split("=")[1])
            n = int(w[2].split("=")[1])
        except (IndexError, ValueError):
            return None
        b = self.dump[off:off + n]
        if len(b) != n or hashlib.md5(b).hexdigest() != w[1]:
            self.info.notes.append("the raw dump disagrees with the log at offset %d: dump "
                                   "ignored from here on" % off)
            self.dump = None
            return None
        return b

    # -- the sink stream_session feeds --
    def __call__(self, c):
        try:
            self.call(c)
        except (KeyError, ValueError, IndexError, TypeError) as e:
            self.info.notes.append("line %d: %s not understood (%s)" % (c.lineno, c.name, e))
            if c.sig.cls == "draw" and c.full:
                self.cut[c.frame] += 1
                self.emit(c.frame, ("cut", None, (c.name,)))
            elif c.sig.cls in ("state", "tex"):
                self.set("cut", c.name)

    # -- state --
    def reset(self, res, origin, ncol):
        """the state grSstWinOpen leaves (gsst.c; rule 4); texture memory itself is not reset"""
        w, h = RES.get(res, (640, 480))
        k = {"origin": origin, "blend": (4, 0, 4, 0), "atest": 7, "aref": 0, "chroma": 0,
             "chromaval": 0, "cc_const": 0xFFFFFFFF, "cc_const4": None, "clip": (0, 0, w, h),
             "delta0": 0, "cc": (3, 8, 0, 0, 0), "ac": (3, 8, 1, 2, 0), "rgbwr": 1,
             "alphabuf": 0, "zawr": 0, "ncol": ncol, "cull": 0, "zbias": 0, "zmode": 0,
             "zfunc": 1, "dither": 2, "fog": 0, "fogcolor": 0, "fogtable": None, "hint.0": 0,
             "itrgb_light": 0, "rbuf": 1, "lfb_fmt": 0, "lfb_swizzle": (0, 0), "lfb_alpha": 0xFF,
             "lfb_depth": 0, "restored": None, "mp": None, "cut": None}
        for t in (0, 1):
            k["t%d.clamp" % t] = (1, 1)
            k["t%d.detail" % t] = (0, 1, F_ONE)
            k["t%d.filter" % t] = (0, 0)
            k["t%d.lodbias" % t] = 0
            k["t%d.mipmap" % t] = (0, 0)
            k["t%d.combine" % t] = (0, 0, 0, 0, 0, 0)
            k["t%d.src" % t] = None
            k["t%d.ncc" % t] = 0
            k["t%d.multibase" % t] = 0
        self.k = k
        self.mm = {}
        self.live_cache = None

    def set(self, key, value):
        self.k[key] = value
        self.live_cache = None

    def call(self, c):
        n = c.name
        cls = c.sig.cls
        if c.trunc and cls in ("draw", "state", "tex", "lfb"):
            self.info.notes.append("line %d: %s was cut short (+trunc)" % (c.lineno, n))
            if cls == "draw":
                if c.full:
                    self.cut[c.frame] += 1
                    self.emit(c.frame, ("cut", None, (n,)))
            else:
                self.set("cut", n)     # the state from here on is not known
            return
        h = getattr(self, "on_" + n, None)
        if h is not None:
            h(c)
        elif cls == "draw":
            self.draw(c)
        elif cls == "lfb":
            self.lfb(c)
        elif n in GLOBAL_CALLS:
            self.globals.append((n, tuple(norm_arg(a[1], t) for a, t in zip(c.sig.args, c.tok))))
        elif cls in ("state", "tex"):
            self.info.notes.append("line %d: %s has no rule in g2diff; compared as its arguments"
                                   % (c.lineno, n))
            self.set("raw." + n, tuple(norm_arg(a[1], t) for a, t in zip(c.sig.args, c.tok)))

    def tmu_key(self, c, what):
        t = c.i("tmu")
        return "t%d.%s" % (t if t in (0, 1) else 9, what)

    def on_grSstWinOpen(self, c):
        self.reset(c.i("res"), c.i("origin"), c.i("ncol"))
        self.globals.append(("grSstWinOpen", tuple(c.tok[1:])))

    def on_grGammaCorrectionValue(self, c):
        self.globals.append(("gamma", c.arg("value")))

    def on_grHints(self, c):
        t = c.i("type")
        if t == 0:
            self.set("hint.0", c.i("mask"))
        else:
            self.globals.append(("hint.%d" % t, c.i("mask")))

    def on_grSplash(self, c):
        if c.full:
            self.emit(c.frame, ("splash", None, tuple(c.tok)))

    def on_grAlphaBlendFunction(self, c):
        self.set("blend", tuple(num(t) for t in c.tok))

    def on_grAlphaCombine(self, c):
        self.set("ac", tuple(num(t) for t in c.tok))

    def on_grColorCombine(self, c):
        self.set("cc", tuple(num(t) for t in c.tok))

    def on_guColorCombineFunction(self, c):
        cc, d0 = GU_COLOR.get(c.i("fnc"), ((99, 99, 99, 99, 0), 0))
        self.set("cc", cc)
        self.set("delta0", d0)

    def on_guAlphaSource(self, c):
        self.set("ac", GU_ALPHA.get(c.i("mode"), (99, 99, 99, 99, 0)))

    def on_grAlphaControlsITRGBLighting(self, c):
        self.set("itrgb_light", c.i("enable"))

    def on_grAlphaTestFunction(self, c):
        self.set("atest", c.i("function"))

    def on_grAlphaTestReferenceValue(self, c):
        self.set("aref", c.i("value"))

    def on_grChromakeyMode(self, c):
        self.set("chroma", c.i("mode"))

    def on_grChromakeyValue(self, c):
        self.set("chromaval", c.i("value"))

    def on_grClipWindow(self, c):
        self.set("clip", tuple(num(t) for t in c.tok))

    def on_grColorMask(self, c):
        # Glide: the RGB write bit follows rgb; the alpha buffer and the aux write bit follow
        # alpha only while depth buffering is off and the window is not triple buffered
        self.set("rgbwr", 1 if c.i("rgb") else 0)
        if self.k["zmode"] == 0 and self.k["ncol"] != 3:
            a = 1 if c.i("alpha") else 0
            self.set("alphabuf", a)
            self.set("zawr", a)

    def on_grConstantColorValue(self, c):
        self.set("cc_const", c.i("value"))

    def on_grConstantColorValue4(self, c):
        self.set("cc_const4", tuple(num(t) for t in c.tok))

    def on_grCullMode(self, c):
        self.set("cull", c.i("mode"))

    def on_grDepthBiasLevel(self, c):
        self.set("zbias", c.i("level"))

    def on_grDepthBufferFunction(self, c):
        self.set("zfunc", c.i("function"))

    def on_grDepthBufferMode(self, c):
        self.set("zmode", c.i("mode"))

    def on_grDepthMask(self, c):
        self.set("zawr", 1 if c.i("mask") else 0)

    def on_grDisableAllEffects(self, c):
        for key, v in (("blend", (4, 0, 4, 0)), ("atest", 7), ("chroma", 0), ("zbias", 0),
                       ("zmode", 0), ("fog", 0)):
            self.set(key, v)

    def on_grDitherMode(self, c):
        self.set("dither", c.i("mode"))

    def on_grFogColorValue(self, c):
        self.set("fogcolor", c.i("color"))

    def on_grFogMode(self, c):
        self.set("fog", c.i("mode"))

    def on_grFogTable(self, c):
        h = c.lines(".hex ")
        self.set("fogtable", h[0].split()[1] if h and h[0] != ".hex null" else ("unseen", c.lineno))

    def on_grGlideGetState(self, c):
        for m in c.lines(".md5 "):
            if m.split()[1] not in ("skipped", "null"):
                self.snap[m.split()[1]] = dict(self.k)

    def on_grGlideSetState(self, c):
        m = [x for x in c.lines(".md5 ") if x.split()[1] not in ("skipped", "null")]
        key = m[0].split()[1] if m else None
        if key in self.snap:
            self.k = dict(self.snap[key])
            self.live_cache = None
        else:
            self.set("restored", key)       # rule 13

    def on_grLfbConstantAlpha(self, c):
        self.set("lfb_alpha", c.i("alpha"))

    def on_grLfbConstantDepth(self, c):
        self.set("lfb_depth", c.i("depth"))

    def on_grLfbWriteColorFormat(self, c):
        self.set("lfb_fmt", c.i("format"))

    def on_grLfbWriteColorSwizzle(self, c):
        self.set("lfb_swizzle", (c.i("swizzle"), c.i("swap")))

    def on_grRenderBuffer(self, c):
        self.set("rbuf", c.i("buffer"))

    def on_grSstOrigin(self, c):
        self.set("origin", c.i("origin"))

    def on_grTexClampMode(self, c):
        self.set(self.tmu_key(c, "clamp"), (c.i("s"), c.i("t")))

    def on_grTexCombine(self, c):
        self.set(self.tmu_key(c, "combine"), tuple(num(t) for t in c.tok[1:]))

    def on_grTexCombineFunction(self, c):
        self.set(self.tmu_key(c, "combine"), TEX_FN.get(c.i("fnc"), (99, 99, 99, 99, 0, 0)))

    on_guTexCombineFunction = on_grTexCombineFunction

    def on_grTexDetailControl(self, c):
        self.set(self.tmu_key(c, "detail"), (c.i("lod_bias"), c.i("scale"), c.i("max")))

    def on_grTexFilterMode(self, c):
        self.set(self.tmu_key(c, "filter"), (c.i("min"), c.i("mag")))

    def on_grTexLodBiasValue(self, c):
        self.set(self.tmu_key(c, "lodbias"), c.i("bias"))

    def on_grTexMipMapMode(self, c):
        self.set(self.tmu_key(c, "mipmap"), (c.i("mode"), c.i("lod_blend")))

    def on_grTexMultibase(self, c):
        self.set(self.tmu_key(c, "multibase"), c.i("enable"))

    def on_grTexMultibaseAddress(self, c):
        self.set(self.tmu_key(c, "mbaddr.%d" % c.i("range")),
                 ("gr", c.i("tmu"), c.i("start"), c.i("evenOdd"), parse_ti(c.arg("info"))))

    def on_grTexNCCTable(self, c):
        self.set(self.tmu_key(c, "ncc"), c.i("table"))

    def on_grTexSource(self, c):
        self.set(self.tmu_key(c, "src"),
                 ("gr", c.i("tmu"), c.i("start"), c.i("evenOdd"), parse_ti(c.arg("info"))))

    def on_guTexSource(self, c):
        mmid = c.i("mmid")
        mm = self.mm.get(mmid)
        if mm is None:
            self.info.notes.append("line %d: guTexSource of an mmid this log never allocated"
                                   % c.lineno)
            return
        t = mm["tmu"] if mm["tmu"] in (0, 1) else 9
        self.set("t%d.src" % t, ("gu", mmid, mm["gen"]))
        self.set("t%d.clamp" % t, (mm["s_clamp"], mm["t_clamp"]))
        self.set("t%d.filter" % t, (mm["min"], mm["mag"]))
        self.set("t%d.mipmap" % t, (mm["mm_mode"], mm["trilinear"]))
        self.set("t%d.lodbias" % t, mm["lod_bias"])

    def on_guMPInit(self, c):
        self.set("mp", ("init",))

    def on_guMPTexCombineFunction(self, c):
        self.set("mp", ("combine", c.i("fnc"), self.k["mp"]))

    def on_guMPTexSource(self, c):
        mm = self.mm.get(c.i("mmid"))
        self.set("mp", ("source", c.i("tmu"), self.mm_ident(mm) if mm else None, self.k["mp"]))

    # -- textures (rule 2) --
    def md5_line(self, c, what):
        for line in c.cont:
            if line.startswith(".md5 ") and what in line:
                w = line.split()
                if w[1] in ("skipped", "null"):
                    return None, None
                return w[1], self.dumped(line)
        return None, None

    def on_grTexDownloadMipMap(self, c):
        ti = parse_ti(c.arg("info"))
        md5, data = self.md5_line(c, " mip ")
        if ti is None or md5 is None:
            self.info.notes.append("line %d: grTexDownloadMipMap without its content" % c.lineno)
            return
        self.tex.write_chain(c.i("tmu"), c.i("start"), ti[0], ti[1], ti[2], ti[3],
                             c.i("evenOdd"), md5, data)
        self.live_cache = None

    def _level(self, c, partial):
        md5, data = self.md5_line(c, " lod=")
        if md5 is None:
            self.info.notes.append("line %d: %s without its content" % (c.lineno, c.name))
            return
        lod, aspect, fmt = c.i("thisLod"), c.i("aspect"), c.i("fmt")
        d = tex_dims(lod, aspect, fmt)
        if d is None:
            return
        t, max_t = (c.i("t"), c.i("max_t")) if partial else (0, d[1] - 1)
        if not self.tex.write_level(c.i("tmu"), c.i("start"), lod, c.i("largeLod"), aspect, fmt,
                                    c.i("evenOdd"), t, max_t, md5, data):
            self.info.notes.append("line %d: %s with a level its arguments cannot hold"
                                   % (c.lineno, c.name))
        self.live_cache = None

    def on_grTexDownloadMipMapLevel(self, c):
        self._level(c, False)

    def on_grTexDownloadMipMapLevelPartial(self, c):
        self._level(c, True)

    def _table(self, c, partial):
        tmu, typ = c.i("tmu"), c.i("type")
        if typ == 2:
            size, unit, what = 256, 4, " pal "
        else:
            size, unit, what = 1, 112, " ncc"
        md5, data = self.md5_line(c, what)
        if md5 is None:
            self.info.notes.append("line %d: %s without its content" % (c.lineno, c.name))
            return
        start, end = (c.i("start"), c.i("end")) if partial and typ == 2 else (0, size - 1)
        self.tables.setdefault((tmu, typ), Table()).write(start, end, md5, data, size, unit)
        self.live_cache = None

    def on_grTexDownloadTable(self, c):
        self._table(c, False)

    def on_grTexDownloadTablePartial(self, c):
        self._table(c, True)

    def on_guTexAllocateMemory(self, c):
        r = c.lines(".ret ")
        if not r:
            return
        mmid = num(r[0].split()[1])
        if mmid < 0:
            return
        self.mm[mmid] = {"tmu": c.i("tmu"), "mask": c.i("mask"), "fmt": c.i("fmt"),
                         "mm_mode": c.i("mm_mode"), "small": c.i("small_lod"),
                         "large": c.i("large_lod"), "aspect": c.i("aspect"),
                         "s_clamp": c.i("s_clamp"), "t_clamp": c.i("t_clamp"), "min": c.i("min"),
                         "mag": c.i("mag"), "lod_bias": c.i("lod_bias"),
                         "trilinear": c.i("trilinear"), "tex": TexMem(), "gen": c.lineno}

    def on_guTexChangeAttributes(self, c):
        r = c.lines(".ret ")
        mm = self.mm.get(c.i("mmid"))
        if not r or mm is None or r[0].split()[1] == "0":
            return
        for key, arg in (("fmt", "fmt"), ("mm_mode", "mm_mode"), ("small", "small_lod"),
                         ("large", "large_lod"), ("aspect", "aspect"), ("s_clamp", "s_clamp"),
                         ("t_clamp", "t_clamp"), ("min", "min"), ("mag", "mag")):
            mm[key] = c.i(arg)
        self.live_cache = None

    def on_guTexDownloadMipMap(self, c):
        mm = self.mm.get(c.i("mmid"))
        md5, data = self.md5_line(c, " mip ")
        if mm is None or md5 is None:
            self.info.notes.append("line %d: guTexDownloadMipMap without its mmid or content"
                                   % c.lineno)
            return
        mm["tex"].write_chain(0, 0, mm["small"], mm["large"], mm["aspect"], mm["fmt"], 3, md5, data)
        self.live_cache = None

    def on_guTexDownloadMipMapLevel(self, c):
        mm = self.mm.get(c.i("mmid"))
        md5, data = self.md5_line(c, " lod=")
        if mm is None or md5 is None:
            self.info.notes.append("line %d: guTexDownloadMipMapLevel without its mmid or "
                                   "content" % c.lineno)
            return
        lod = c.i("lod")
        d = tex_dims(lod, mm["aspect"], mm["fmt"])
        if d:
            mm["tex"].write_level(0, 0, lod, mm["large"], mm["aspect"], mm["fmt"], 3,
                                  0, d[1] - 1, md5, data)
        self.live_cache = None

    def on_guTexMemReset(self, c):
        self.mm = {}
        self.live_cache = None

    def on_ConvertAndDownloadRle(self, c):
        lod, aspect, fmt = c.i("thisLod"), c.i("aspect"), c.i("fmt")
        d = tex_dims(lod, aspect, fmt)
        if d:
            self.tex.write_level(c.i("tmu"), c.i("start"), lod, c.i("largeLod"), aspect, fmt,
                                 c.i("evenOdd"), 0, d[1] - 1, "rle-unhashed@%d" % c.lineno, None)
        self.live_cache = None

    # -- what a draw depends on --
    def mm_ident(self, mm):
        return ("tex", mm["small"], mm["large"], mm["aspect"], mm["fmt"], 3,
                mm["tex"].ident(0, 0, mm["small"], mm["large"], mm["aspect"], mm["fmt"], 3))

    def addr_ident(self, src):
        """a texture source by content (rule 1, 2): never its address or handle"""
        if src is None:
            return ("none",)
        if src[0] == "gu":
            mm = self.mm.get(src[1])
            return self.mm_ident(mm) if mm is not None and mm["gen"] == src[2] else ("mmid-freed",)
        _, tmu, start, evenodd, ti = src
        if ti is None:
            return ("ti:null",)
        small, large, aspect, fmt = ti
        return ("tex", small, large, aspect, fmt, evenodd,
                self.tex.ident(tmu, start, small, large, aspect, fmt, evenodd))

    def table_ident(self, t, typ):
        tab = self.tables.get((t, typ))
        return tab.ident(256 if typ == 2 else 1) if tab else ("none",)

    def tex_state(self, n):
        k = self.k
        ident = self.addr_ident(k["t%d.src" % n])
        fmt = ident[4] if ident[0] == "tex" else None
        tex = [ident, k["t%d.clamp" % n], k["t%d.filter" % n], k["t%d.mipmap" % n],
               k["t%d.lodbias" % n], k["t%d.detail" % n], k["t%d.multibase" % n]]
        if k["t%d.multibase" % n]:
            tex.append(tuple(self.addr_ident(k.get("t%d.mbaddr.%d" % (n, r))) for r in range(4)))
        if fmt in (5, 0xE):
            tex.append(("pal", self.table_ident(n, 2)))
        if fmt in (1, 9):
            tex.append(("ncc", k["t%d.ncc" % n], self.table_ident(n, k["t%d.ncc" % n])))
        return tuple(tex)

    def live(self):
        """(state, vertex plan, layout): the state that can change the pixels of the next draw
        and which of the vertex's 15 floats reach them, in a fixed order (rules 6-8)"""
        if self.live_cache is None:
            self.live_cache = self.strict_state() if self.strict else self.live_state()
        return self.live_cache

    def strict_state(self):
        k = self.k
        items = [(key, k[key]) for key in sorted(k)
                 if not key.endswith(".src") and ".mbaddr." not in key]
        for n in (0, 1):
            items.append(("t%d.src" % n, self.addr_ident(k["t%d.src" % n])))
            for r in range(4):
                if k.get("t%d.mbaddr.%d" % (n, r)) is not None:
                    items.append(("t%d.mbaddr.%d" % (n, r),
                                  self.addr_ident(k["t%d.mbaddr.%d" % (n, r)])))
            for typ in (0, 1, 2):
                items.append(("t%d.table%d" % (n, typ), self.table_ident(n, typ)))
        return tuple(items), tuple(range(15)), ("strict",)

    def live_state(self):
        k = self.k
        cc, ac = k["cc"], k["ac"]
        ccf, ccfac, ccl, cco, cci = cc
        acf, acfac, acl, aco, aci = ac
        alpha_writes = bool(k["zawr"] and k["alphabuf"])
        depth_writes = bool(k["zawr"] and not k["alphabuf"])
        blend = k["blend"]
        alpha_used = (k["atest"] != 7 or blend[0] in SRC_ALPHA_SF or blend[1] in SRC_ALPHA_DF
                      or alpha_writes)
        cr = combine_reads(ccf, ccfac)
        ar = combine_reads(acf, acfac) if alpha_used else set()
        src = set()
        if "local" in cr:
            src.update(C_LOCAL.get(ccl, EVERYTHING))
        if "other" in cr:
            src.update(C_OTHER.get(cco, EVERYTHING))
        alocal = bool("alocal" in cr or "local" in ar or "alocal" in ar)
        aother = bool("aother" in cr or "other" in ar or "aother" in ar)
        if alocal:
            src.update(A_LOCAL.get(acl, EVERYTHING))
        if aother:
            src.update(A_OTHER.get(aco, EVERYTHING))
        if (cr | ar) & {"texa", "texrgb"}:
            src.add("tex")
        if k["itrgb_light"] and "local" in cr:
            src.update(("it_rgb", "const", "tex"))
        delta0 = bool(k["delta0"])
        zmode, zfunc = k["zmode"], k["zfunc"]
        depth_live = (zmode != 0 and zfunc != 7) or depth_writes
        fog = k["fog"] & 0xFF
        it_rgb = "it_rgb" in src and not delta0
        it_a = "it_a" in src or fog == 1
        ooz = "depth" in src or fog == 3 or (depth_live and zmode not in (2, 4))
        oow = fog == 2 or (depth_live and zmode in (2, 4))
        # the TMU chain as the pixels see it
        t0, t1 = k["t0.combine"], k["t1.combine"]
        reaches = [("tex" in src), False]
        samples = [False, False]
        if reaches[0]:
            r0 = tmu_reads(t0)
            samples[0] = bool(r0 & {"local", "alocal", "texa", "texrgb"})
            reaches[1] = bool(r0 & {"other", "aother"})
            if reaches[1]:
                samples[1] = bool(tmu_reads(t1) & {"local", "alocal", "texa", "texrgb"})
        # what Glide sends for each TMU, and so where a TMU's s, t and w come from (rule 7)
        g_tex = (ccfac & 7) in (4, 5) or cco == 1 or (acfac & 7) == 4 or aco == 1
        st_sent, w_sent = [False, False], [False, False]
        if g_tex:
            for n, tc in ((0, t0), (1, t1)):
                if (tc[0] in GLIDE_TMU_FNS or tc[2] in GLIDE_TMU_FNS or (tc[1] & 7) in (1, 3)
                        or (tc[3] & 7) in (1, 3)):
                    st_sent[n] = w_sent[n] = True
            hints = k["hint.0"]
            if w_sent[0] and not hints & 0x2:
                w_sent[0] = False
            if st_sent[0] and st_sent[1] and not hints & 0x10:
                st_sent[1] = False
            if w_sent[1] and not hints & 0x8:
                w_sent[1] = False
        plan, layout = [0, 1], ["xy"]
        if it_rgb:
            plan += [3, 4, 5]
            layout.append("rgb")
        if it_a:
            plan.append(7)
            layout.append("a")
        if ooz:
            plan.append(6)
            layout.append("z")
        if oow:
            plan.append(8)
            layout.append("w")
        for n in (0, 1):
            if samples[n]:
                base = 9 + 3 * n
                s_idx = 9 if (n == 1 and not st_sent[1] and st_sent[0]) else base
                plan += [s_idx, s_idx + 1, base + 2 if w_sent[n] else 8]
                layout.append("tmu%d" % n)
        aux = ("alpha" if k["alphabuf"] else "depth") if k["zawr"] else None
        st = [("layout", tuple(layout)), ("write", (k["rgbwr"], aux)),
              ("blend", (blend[0], blend[1]) + (tuple(blend[2:]) if alpha_writes else (None, None))),
              ("atest", k["atest"]), ("zmode", zmode), ("rbuf", k["rbuf"]), ("clip", k["clip"]),
              ("origin", k["origin"]), ("dither", k["dither"]), ("cc", canon_combine(cc, cr)),
              ("chroma", k["chroma"]), ("fog", k["fog"])]
        if alpha_used:
            st.append(("ac", canon_combine(ac, ar)[:2] + (aci,)))
        if alocal:
            st.append(("ac.local", acl))
        if aother:
            st.append(("ac.other", aco))
        if k["atest"] not in (0, 7):
            st.append(("aref", k["aref"]))
        if k["chroma"]:
            st.append(("chromaval", k["chromaval"]))
        if zmode:
            st.append(("zfunc", zfunc))
            if depth_live:
                st.append(("zbias", k["zbias"]))
        if fog:
            st.append(("fogcolor", k["fogcolor"]))
            if fog == 2:
                st.append(("fogtable", k["fogtable"]))
        if "const" in src:
            st.append(("cc_const", k["cc_const"]))
        if delta0 and "it_rgb" in src:
            v4 = k["cc_const4"]
            st.append(("cc_const4", tuple(v4[1:]) if v4 else None))
        if k["itrgb_light"]:
            st.append(("itrgb_light", 1))
        for n in (0, 1):
            if reaches[n]:
                st.append(("t%d.combine" % n, canon_tex_combine(k["t%d.combine" % n])))
            if samples[n]:
                st.append(("t%d.tex" % n, self.tex_state(n)))
        for key in ("restored", "mp", "cut"):
            if k[key] is not None:
                st.append((key, k[key]))
        for key in sorted(x for x in k if x.startswith("raw.")):
            st.append((key, k[key]))
        return tuple(st), tuple(plan), tuple(layout)

    # -- draws (rule 5) --
    def emit(self, frame, el):
        self.frames.setdefault(frame, []).append(el)

    def verts(self, c):
        out = []
        for line in c.cont:
            if line.startswith(".v ") or line == ".v":
                w = line.split()
                if len(w) == 16:
                    try:
                        out.append(tuple(int(x, 16) for x in w[1:]))
                    except ValueError:
                        out.append("bad")
                else:
                    out.append("bad")
        return out

    def drawn(self, a, b, c):
        """False for a triangle Glide does not draw: zero area, or culled (rule 5)"""
        if self.strict:
            return True
        ax, ay, bx, by, cx, cy = (f32(a[0]), f32(a[1]), f32(b[0]), f32(b[1]), f32(c[0]), f32(c[1]))
        dxab, dxbc, dyab, dybc = r32(ax - bx), r32(bx - cx), r32(ay - by), r32(by - cy)
        area = r32(dxab * dybc - dxbc * dyab)
        if area == 0:
            return False
        cull = self.k["cull"]
        if cull == 1 and area < 0:
            return False
        if cull == 2 and area > 0:
            return False
        return True

    def tex_flags(self, st, frame):
        """count a draw whose sampled texels this log cannot vouch for: never downloaded, partly
        written over unseen bytes, not hashed by the recorder, or overwritten since (rule 2)"""
        marks = collections.Counter()
        for key, v in st:
            if key in ("t0.tex", "t1.tex") or (self.strict and (key.endswith(".src")
                                                                  or ".mbaddr." in key)):
                ident_marks(v, marks)
        missing = 0 if self.strict else marks["none"] + marks["ti:null"] + marks["mmid-freed"]
        if marks["?"] or marks["U?"] or missing:
            self.unknown[frame] += 1
        elif marks["X"]:
            self.clobbered[frame] += 1
        elif marks["C"] or marks["U"]:
            self.inexact[frame] += 1

    def draw(self, c):
        if not c.full:
            return
        n, f = c.name, c.frame
        if n == "grBufferClear":
            self.clear(c)
            return
        vs = self.verts(c)
        if not vs or any(v == "bad" for v in vs):
            self.cut[f] += 1
            self.emit(f, ("cut", None, (n, "a null, bad or unlogged vertex")))
            return
        st, plan, _ = self.live()
        self.tex_flags(st, f)

        def pv(v):
            return tuple(v[i] for i in plan)

        if n in ("grDrawTriangle", "guDrawTriangleWithClip", "guAADrawTriangleWithClip",
                 "guMPDrawTriangle", "grAADrawTriangle"):
            if len(vs) != 3:
                self.cut[f] += 1
                self.emit(f, ("cut", None, (n, "%d vertices" % len(vs))))
                return
            kind = {"grAADrawTriangle": "aatri", "guAADrawTriangleWithClip": "aatri",
                    "guMPDrawTriangle": "mptri", "guDrawTriangleWithClip": "cliptri"}.get(n, "tri")
            if kind == "tri":
                if self.drawn(*vs):
                    self.emit(f, ("tri", st, (pv(vs[0]), pv(vs[1]), pv(vs[2]))))
                else:
                    self.dropped[f] += 1
            else:
                extra = (c.i("ab_aa"), c.i("bc_aa"), c.i("ca_aa")) if n == "grAADrawTriangle" else ()
                self.emit(f, (kind, st + (("cull", self.k["cull"]),),
                              (pv(vs[0]), pv(vs[1]), pv(vs[2])) + extra))
        elif n in ("grDrawPolygon", "grDrawPolygonVertexList"):
            for j in range(1, len(vs) - 1):
                if self.drawn(vs[0], vs[j], vs[j + 1]):
                    self.emit(f, ("tri", st, (pv(vs[0]), pv(vs[j]), pv(vs[j + 1]))))
                else:
                    self.dropped[f] += 1
        elif n in ("guDrawPolygonVertexListWithClip", "grAADrawPolygon",
                   "grAADrawPolygonVertexList", "grDrawPlanarPolygon",
                   "grDrawPlanarPolygonVertexList"):
            kind = "clippoly" if n == "guDrawPolygonVertexListWithClip" else (
                "aapoly" if "AA" in n else "planar")
            self.emit(f, (kind, st + (("cull", self.k["cull"]),), tuple(pv(v) for v in vs)))
        elif n in ("grDrawLine", "grAADrawLine", "grDrawPoint", "grAADrawPoint"):
            kind = {"grDrawLine": "line", "grAADrawLine": "aaline", "grDrawPoint": "point"}.get(n, "aapoint")
            self.emit(f, (kind, st, tuple(pv(v) for v in vs)))
        else:
            self.emit(f, ("draw:" + n, st, tuple(norm_arg(a[1], t)
                                                 for a, t in zip(c.sig.args, c.tok)) + tuple(vs)))

    def clear(self, c):
        """grBufferClear: colour while RGB writes are on; the aux value Glide writes (alpha with
        an alpha buffer, else depth with depth buffering) while aux writes are on (gglide.c)"""
        k = self.k
        aux = ("alpha" if k["alphabuf"] else "depth" if k["zmode"] else None) if k["zawr"] else None
        if self.strict:
            st, pay = self.live()[0], (c.i("color"), c.i("alpha"), c.i("depth"))
        else:
            st = (("write", (k["rgbwr"], aux)), ("clip", k["clip"]), ("origin", k["origin"]),
                  ("rbuf", k["rbuf"]), ("dither", k["dither"]))
            pay = (c.i("color") if k["rgbwr"] else None, c.i("alpha") if aux == "alpha" else None,
                   c.i("depth") if aux == "depth" else None)
        self.emit(c.frame, ("clear", st, pay))

    def lfb(self, c):
        if not c.full:
            return
        k = self.k
        st = (("lfb_fmt", k["lfb_fmt"]), ("lfb_swizzle", k["lfb_swizzle"]),
              ("lfb_alpha", k["lfb_alpha"]), ("lfb_depth", k["lfb_depth"]),
              ("origin", k["origin"]), ("rbuf", k["rbuf"]))
        if c.name == "grLfbLock" and c.i("pipeline"):
            st = st + (("pipeline", self.live()[0]),)
        args = tuple(norm_arg(a[1], t) for a, t in zip(c.sig.args, c.tok))
        content = tuple(x.split()[1] for x in c.cont if x.startswith(".md5 "))
        ret = tuple(x for x in c.cont if x.startswith(".ret "))
        self.emit(c.frame, ("lfb:" + c.name, st, args + content + ret))


# ---- comparing frames ----------------------------------------------------------------------------
IDENT_KINDS = frozenset(("L", "C", "U", "U?", "?", "X", "T", "none", "ti:null", "mmid-freed"))
INEXACT = frozenset(("C", "U", "U?", "?", "X"))   # an identity that is not the bytes themselves


def ident_marks(obj, out):
    """count the texture identities inside a state value by kind"""
    if isinstance(obj, tuple):
        if obj and isinstance(obj[0], str) and obj[0] in IDENT_KINDS:
            out[obj[0]] += 1
            return
        for x in obj:
            ident_marks(x, out)


def ident_kind(x):
    return x[0] if isinstance(x, tuple) and x and isinstance(x[0], str) and x[0] in IDENT_KINDS else None


def cmp_obj(x, y):
    """0 equal; 1 undecidable (they differ only where one side's texture identity is not its
    bytes - rule 2); 2 different"""
    if x == y:
        return 0
    kx, ky = ident_kind(x), ident_kind(y)
    if kx or ky:
        return 1 if kx in INEXACT or ky in INEXACT else 2
    if isinstance(x, tuple) and isinstance(y, tuple) and len(x) == len(y):
        worst = 0
        for a, b in zip(x, y):
            r = cmp_obj(a, b)
            if r == 2:
                return 2
            worst = max(worst, r)
        return worst
    return 2


def cmp_lists(ia, ib):
    if len(ia) != len(ib):
        return 2
    worst = 0
    for a, b in zip(ia, ib):
        r = cmp_obj(a, b)
        if r == 2:
            return 2
        worst = max(worst, r)
    return worst


def el_textures(st):
    if not st:
        return ()
    out = []
    for key, v in st:
        if key in ("t0.tex", "t1.tex"):
            out.append(v[0])
        elif key in ("t0.src", "t1.src"):
            out.append(v)
    return tuple(out)


def coarse(el):
    """what alignment looks at: kind, textures, and the vertices' whole pixels"""
    kind, st, pay = el
    if kind not in TRI_KINDS + POLY_KINDS:
        return (kind,)
    xy = tuple((px(v[0]), px(v[1])) for v in pay if isinstance(v, tuple) and len(v) >= 2)
    return (kind, el_textures(st), xy)


def noise_class(el):
    """an element's class for the noise list: kind, textures, blend function, writes"""
    kind, st, _ = el
    if not st:
        return repr((kind,))
    d = dict(st)
    return repr((kind, el_textures(st), d.get("blend"), d.get("write", d.get("zawr"))))


def similarity(ca, cb):
    na, nb = sum(ca.values()), sum(cb.values())
    if na == 0 and nb == 0:
        return 1.0
    return sum((ca & cb).values()) / float(max(na, nb))


def counters(frames):
    return {f: collections.Counter(coarse(e) for e in els) for f, els in frames.items()}


def estimate_offset(ca, cb, search):
    """the frame offset (B's number - A's) that lines the two windows up best by content"""
    best, best_s = 0, -1.0
    need = max(1, min(5, len(ca) // 2))
    for d in sorted(range(-search, search + 1), key=abs):
        pairs = [f for f in ca if f + d in cb]
        if len(pairs) < need:
            continue
        s = sum(similarity(ca[f], cb[f + d]) for f in pairs) / len(pairs)
        if s > best_s + 1e-9:
            best, best_s = d, s
    return best, best_s


def align(fa, fb, window, offset):
    """match each frame of A to a frame of B by content (rule 10): among B's frames within
    +-window of (n + offset), an exact match if there is one, else the most similar.
    -> {a: (status, b, best, second, note)}
      matched  b is A's counterpart: compare them
      edge     no exact match, and part of the +-window range lies outside B's frames, so the
               counterpart may be one B's log does not hold: not compared, and not a pass
      outside  n + offset itself lies outside B's frames: A's frame has no counterpart in B's
               window (the splash frame NO_SPLASH removes, the frames past a window's end)
    note (a match that is not exact): 'ambiguous' when the second best is within MARGIN of the
    best, 'far' when the best shares less than MIN_SIM of its elements. Neither changes the
    verdict: no candidate equals A's frame, so A's frame differs from every frame it could be;
    they only say how meaningful the reported first difference is."""
    ca, cb = counters(fa), counters(fb)
    out = {}
    if not fb:
        return {f: ("outside", None, 0.0, 0.0, "") for f in fa}
    bmin, bmax = min(fb), max(fb)
    for f in fa:
        want = f + offset
        lo, hi = want - window, want + window
        cands = [g for g in range(lo, hi + 1) if g in fb]
        exact = [g for g in cands if fa[f] == fb[g]]
        if exact:
            g = min(exact, key=lambda x: (abs(x - want), x))
            out[f] = ("matched", g, 1.0, 1.0, "")
            continue
        if not (bmin <= want <= bmax):
            out[f] = ("outside", None, 0.0, 0.0, "")
            continue
        scored = sorted(((similarity(ca[f], cb[g]), -abs(g - want), -g, g) for g in cands),
                        reverse=True)
        best, g = scored[0][0], scored[0][3]
        second = max((x[0] for x in scored[1:] if fb[x[3]] != fb[g]), default=0.0)
        note = "far" if best < MIN_SIM else "ambiguous" if best - second < MARGIN else ""
        complete = lo >= bmin and hi <= bmax and len(cands) == hi - lo + 1
        out[f] = ("matched" if complete else "edge", g, best, second, note)
    return out


def field_names(layout):
    names = []
    for g in layout:
        names += {"xy": ["x", "y"], "rgb": ["r", "g", "b"], "a": ["a"], "z": ["ooz"],
                  "w": ["oow"], "tmu0": ["s0", "t0", "w0"], "tmu1": ["s1", "t1", "w1"],
                  "strict": ["x", "y", "z", "r", "g", "b", "ooz", "a", "oow", "s0", "t0",
                             "w0", "s1", "t1", "w1"]}.get(g, [g])
    return names


def ulps(a, b):
    if not (isinstance(a, int) and isinstance(b, int)):
        return None

    def key(x):
        x &= 0xFFFFFFFF
        return 0x80000000 - (x & 0x7FFFFFFF) if x & 0x80000000 else 0x80000000 + x
    return abs(key(a) - key(b))


def short(v, n=160):
    s = v if isinstance(v, str) else repr(v)
    return s if len(s) <= n else s[:n - 3] + "..."


def describe_diff(ea, eb):
    """the first difference between two elements, in words"""
    if ea is None or eb is None:
        return {"what": "missing in " + ("A" if ea is None else "B"),
                "a": short(ea and (ea[0], ea[2]), 200), "b": short(eb and (eb[0], eb[2]), 200)}
    if ea[0] != eb[0]:
        return {"what": "kind", "a": ea[0], "b": eb[0]}
    if ea[1] != eb[1]:
        da, db = dict(ea[1] or ()), dict(eb[1] or ())
        return {"what": "state", "keys": {k: [short(da.get(k)), short(db.get(k))]
                                          for k in sorted(set(da) | set(db), key=str)
                                          if da.get(k) != db.get(k)}}
    out = {"what": "vertices", "fields": []}
    names = field_names(dict(ea[1] or ()).get("layout", ("strict",)))
    for vi, (va, vb) in enumerate(zip(ea[2], eb[2])):
        if va == vb:
            continue
        if not (isinstance(va, tuple) and isinstance(vb, tuple)):
            out["fields"].append({"vertex": vi, "a": short(va), "b": short(vb)})
            continue
        for fi, (xa, xb) in enumerate(zip(va, vb)):
            if xa != xb:
                out["fields"].append({"vertex": vi, "field": names[fi] if fi < len(names) else fi,
                                      "a": "%08x" % xa if isinstance(xa, int) else xa,
                                      "b": "%08x" % xb if isinstance(xb, int) else xb,
                                      "ulps": ulps(xa, xb)})
    if len(ea[2]) != len(eb[2]):
        out["fields"].append({"payload_length": [len(ea[2]), len(eb[2])]})
    return out


def compare_frames(ea, eb, noise):
    ia = [e for e in ea if noise_class(e) not in noise] if noise else ea
    ib = [e for e in eb if noise_class(e) not in noise] if noise else eb
    res = {"elements_a": len(ea), "elements_b": len(eb), "noise_a": len(ea) - len(ia),
           "noise_b": len(eb) - len(ib)}
    if ia == ib:
        res.update(equal=True, differing=0)
        return res
    res["equal"] = False
    res["undecidable"] = cmp_lists(ia, ib) == 1
    first = next((k for k, (x, y) in enumerate(zip(ia, ib)) if x != y), min(len(ia), len(ib)))
    res["first_index"] = first
    res["first"] = describe_diff(ia[first] if first < len(ia) else None,
                                 ib[first] if first < len(ib) else None)
    if len(ia) + len(ib) <= 20000:
        sm = difflib.SequenceMatcher(None, [hash(e) for e in ia], [hash(e) for e in ib],
                                     autojunk=False)
        ops = [o for o in sm.get_opcodes() if o[0] != "equal"]
        same = sum(b.size for b in sm.get_matching_blocks())
        res["differing"] = (len(ia) - same) + (len(ib) - same)
        res["classes"] = sorted({noise_class(ia[i]) for _, i1, i2, _, _ in ops for i in range(i1, i2)}
                                | {noise_class(ib[j]) for _, _, _, j1, j2 in ops for j in range(j1, j2)})
    else:
        d = collections.Counter(map(hash, ia))
        d.subtract(collections.Counter(map(hash, ib)))
        res["differing"] = sum(abs(v) for v in d.values())
        res["classes"] = sorted({noise_class(e) for e in ia + ib})
    return res


class Run:
    def __init__(self, path, sigs, session, strict):
        self.info = pick_session(scan_sessions(path), session, path)
        self.replay = Replay(self.info, sigs, strict=strict)
        self.frames = self.replay.frames
        self.path = path
        self.md5 = file_md5(path)


_RUNS = {}


def run_log(path, sigs, session=None, strict=False):
    key = (os.path.abspath(path), session, strict)
    if key not in _RUNS:
        _RUNS[key] = Run(path, sigs, session, strict)
    return _RUNS[key]


def file_md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_frames(spec):
    if not spec:
        return None
    out = set()
    for part in spec.split(","):
        a, _, b = part.partition("-")
        try:
            lo, hi = int(a), int(b or a)
        except ValueError:
            raise G2DiffError("--frames %r is not a list of frames (a-b,c,...)" % spec)
        out.update(range(lo, hi + 1))
    return out


def frame_flags(run, f):
    r = run.replay
    return {"unknown_textures": r.unknown.get(f, 0), "overwritten_textures": r.clobbered.get(f, 0),
            "cut": r.cut.get(f, 0), "culled": r.dropped.get(f, 0),
            "textures_by_download": r.inexact.get(f, 0)}


def hashable(kv):
    k, v = kv
    return (k, json.dumps(v, sort_keys=True, default=repr))


def learn(r1, r2, sigs, window=3, session=None, strict=False, search=30, session_b=None):
    A = run_log(r1, sigs, session, strict)
    B = run_log(r2, sigs, session if session_b is None else session_b, strict)
    offset, _ = estimate_offset(counters(A.frames), counters(B.frames), search)
    al = align(A.frames, B.frames, window, offset)
    classes = collections.Counter()
    frames = {}
    for f, (status, g, best, second, note) in al.items():
        if status != "matched":
            frames[str(f)] = status
            continue
        r = compare_frames(A.frames[f], B.frames[g], None)
        frames[str(f)] = "clean" if r["equal"] else "noisy"
        for cl in r.get("classes", []):
            classes[cl] += 1
    ga, gb = [hashable(x) for x in A.replay.globals], [hashable(x) for x in B.replay.globals]
    gkeys = sorted({k for k, _ in set(ga) ^ set(gb)} | ({k for k, _ in ga} ^ {k for k, _ in gb}))
    if ga != gb and not gkeys:              # the same pairs in another order
        gkeys = sorted({k for k, _ in ga})
    return {"version": 1, "strict": strict, "window": window, "offset": offset,
            "r1": {"path": r1, "md5": A.md5, "session": A.info.num},
            "r2": {"path": r2, "md5": B.md5, "session": B.info.num},
            "classes": dict(sorted(classes.items())), "global_keys": gkeys, "frames": frames,
            "alarms": A.info.alarms + B.info.alarms}


def diff(a, b, sigs, window=3, offset="auto", session=None, strict=False, noise=None,
         report=20, frames=None, allow_alarms=False, search=30, session_b=None):
    A = run_log(a, sigs, session, strict)
    B = run_log(b, sigs, session if session_b is None else session_b, strict)
    classes = set(noise["classes"]) if noise else set()
    noisy_globals = set(noise.get("global_keys", [])) if noise else set()
    ref_frames = noise.get("frames", {}) if noise and noise.get("r1", {}).get("md5") == A.md5 else {}
    fa = collections.OrderedDict((f, els) for f, els in A.frames.items()
                                 if frames is None or f in frames)
    if offset == "auto":
        off, off_score = estimate_offset(counters(fa), counters(B.frames), search)
        off_how = "estimated, mean similarity %.3f" % off_score if off_score >= 0 else "none fits"
    else:
        off, off_how = int(offset), "given"
    al = align(fa, B.frames, window, off)
    rows, counts = [], collections.Counter()
    for f in fa:
        status, g, best, second, note = al[f]
        row = {"a": f, "b": g, "status": status, "score": round(best, 4), "second": round(second, 4)}
        if note:
            row["match"] = note
        row.update({k + "_a": v for k, v in frame_flags(A, f).items()})
        if status == "matched":
            r = compare_frames(fa[f], B.frames[g], classes)
            row.update(r)
            row.update({k + "_b": v for k, v in frame_flags(B, g).items()})
            if ref_frames.get(str(f)) == "noisy":
                row["reference_noisy"] = True
            why = [k for k in ("unknown_textures", "overwritten_textures", "cut")
                   if row[k + "_a"] or row[k + "_b"]]
            if not r["equal"] and r["undecidable"]:
                row["status"] = "incomplete"
                row["why"] = ["they differ only in texture content one log knows only by its "
                              "downloads, or not at all (record with G2REC_DUMP=1)"]
            elif not r["equal"] and (row["cut_a"] or row["cut_b"]):
                row["status"] = "incomplete"
                row["why"] = ["cut"]
            elif not r["equal"]:
                row["status"] = "differs"
            else:
                row["status"] = "incomplete" if why else "same"
                if why:
                    row["why"] = why
        counts[row["status"]] += 1
        rows.append(row)
    ga = [kv for kv in A.replay.globals if kv[0] not in noisy_globals]
    gb = [kv for kv in B.replay.globals if kv[0] not in noisy_globals]
    gsame = [hashable(x) for x in ga] == [hashable(x) for x in gb]
    reasons = []
    alarms = {"a": A.info.alarms, "b": B.info.alarms}
    if counts["differs"]:
        reasons.append("%d frame(s) differ" % counts["differs"])
    if not gsame:
        reasons.append("global state differs")
    if (alarms["a"] or alarms["b"]) and not allow_alarms:
        reasons.append("a log carries '!!!' alarm lines")
    if reasons:
        verdict = "DIFFERS"
    else:
        for side, run in (("A", A), ("B", B)):
            if run.info.state_unknown:
                reasons.append("%s's log holds no state before its window" % side)
            if run.info.capped:
                reasons.append("%s's log stopped at its size cap (%s): the frames after it are "
                               "missing" % (side, run.info.capped))
        if not counts["same"]:
            reasons.append("no frame was compared")
        if counts["incomplete"]:
            reasons.append("%d frame(s) cannot be decided from the logs" % counts["incomplete"])
        if counts["edge"]:
            reasons.append("%d frame(s) at the window's edge without an exact match (their "
                           "counterpart may lie outside B's window: compare the interior with "
                           "--frames, or log B with a wider window)" % counts["edge"])
        verdict = "INCOMPLETE" if reasons else "SAME"

    def side(run):
        return {"path": run.path, "md5": run.md5, "session": run.info.num,
                "full_frames": len(run.frames), "capped": run.info.capped,
                "outside": run.info.outside, "dump": run.replay.dump is not None,
                "swap_intervals": dict(run.info.intervals), "notes": run.info.notes[:50]}
    return {"verdict": verdict, "reasons": reasons, "a": side(A), "b": side(B), "window": window,
            "offset": off, "offset_how": off_how, "strict": strict,
            "noise": {"classes": len(classes), "global_keys": sorted(noisy_globals),
                      "reference_frames_known": bool(ref_frames)},
            "globals": {"a": [list(x) for x in ga], "b": [list(x) for x in gb], "equal": gsame},
            "alarms": alarms, "summary": dict(counts), "frames": rows, "report": report}


def text_report(res):
    out = []
    for s in ("a", "b"):
        r = res[s]
        out.append("g2diff %s=%s (session %d, %d frame(s) logged in full%s)" % (
            s.upper(), r["path"], r["session"], r["full_frames"], ", raw dump" if r["dump"] else ""))
    out.append("rules: %s; frames matched by content within +-%d of A's number %+d (%s)" % (
        "STRICT (placement only)" if res["strict"] else "g2rec/README.md rules 1-13",
        res["window"], res["offset"], res["offset_how"]))
    if res["noise"]["classes"] or res["noise"]["global_keys"]:
        out.append("noise: %d element class(es) and global key(s) %s left out (rule 11)"
                   % (res["noise"]["classes"], res["noise"]["global_keys"] or "none"))
    for s in ("a", "b"):
        for line in res["alarms"][s]:
            out.append("!!! %s's log: %s" % (s.upper(), line))
        if res[s]["capped"]:
            out.append("!!! %s's log stopped at its size cap: %s" % (s.upper(), res[s]["capped"]))
    shown = 0
    for row in res["frames"]:
        st = row["status"]
        if st == "same":
            line = "frame A%d = B%d: same (%d element(s), %d culled%s)" % (
                row["a"], row["b"], row["elements_a"], row["culled_a"],
                ", %d+%d noise" % (row["noise_a"], row["noise_b"]) if row["noise_a"] or row["noise_b"] else "")
        elif st == "differs":
            line = "frame A%d = B%d: DIFFERS - %d element(s) differ (%d/%d); first at #%d: %s%s%s" % (
                row["a"], row["b"], row["differing"], row["elements_a"], row["elements_b"],
                row["first_index"], short(row["first"], 500),
                " (the reference runs differ here too)" if row.get("reference_noisy") else "",
                " [no frame of B is close: best %.2f]" % row["score"] if row.get("match") == "far" else
                " [B%d is only marginally the closest]" % row["b"] if row.get("match") == "ambiguous" else "")
        elif st == "incomplete":
            line = "frame A%d = B%d: INCOMPLETE - %s %s" % (
                row["a"], row["b"], "elements equal but" if row["equal"] else "not decidable:",
                ", ".join(row["why"]))
        elif st == "edge":
            line = ("frame A%d: EDGE - no exact match, and its counterpart may lie outside B's "
                    "window; not compared" % row["a"])
        else:
            line = "frame A%d: outside - A%d%+d is not in B's window; not compared" % (
                row["a"], row["a"], res["offset"])
        if st in ("same", "outside") or shown < res["report"]:
            out.append(line)
        if st not in ("same", "outside"):
            shown += 1
    if shown > res["report"]:
        out.append("... %d more frame line(s) in --json" % (shown - res["report"]))
    if not res["globals"]["equal"]:
        out.append("GLOBAL state differs: A %s / B %s" % (short(res["globals"]["a"], 300),
                                                          short(res["globals"]["b"], 300)))
    for s in ("a", "b"):
        for n in res[s]["notes"][:10]:
            out.append("note (%s): %s" % (s.upper(), n))
    out.append("summary: %s" % (", ".join("%s %d" % kv for kv in sorted(res["summary"].items()))
                                or "no frames"))
    out.append("VERDICT: %s%s" % (res["verdict"],
                                  " - " + "; ".join(res["reasons"]) if res["reasons"] else ""))
    return "\n".join(out)


def show(path, sigs, session=None, strict=False, frame=None):
    run = run_log(path, sigs, session, strict)
    out = ["%s: session %d, %d frame(s) logged in full" % (path, run.info.num, len(run.frames))]
    ids = {}
    for f, els in run.frames.items():
        if frame is not None and f != frame:
            continue
        flags = frame_flags(run, f)
        out.append("frame %d: %d element(s); %s" % (f, len(els),
                                                    ", ".join("%s %d" % kv for kv in flags.items())))
        for kind, st, pay in els:
            sid = ids.setdefault(st, "s%d" % len(ids))
            out.append("  %-8s %-4s %s" % (kind, sid, short(pay, 400)))
    out.append("states:")
    for st, sid in ids.items():
        out.append("  %s = %s" % (sid, short(st, 4000)))
    for n in run.info.notes[:20]:
        out.append("note: %s" % n)
    out.extend(run.info.alarms)
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="g2diff.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    d = sub.add_parser("diff")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--noise")
    d.add_argument("--ref2")
    d.add_argument("--json")
    d.add_argument("--report", type=int, default=20)
    d.add_argument("--offset", default="auto")
    d.add_argument("--frames")
    d.add_argument("--allow-alarms", action="store_true")
    l = sub.add_parser("learn")
    l.add_argument("r1")
    l.add_argument("r2")
    l.add_argument("-o", "--out", required=True)
    s = sub.add_parser("show")
    s.add_argument("a")
    s.add_argument("--frame", type=int)
    for p in (d, l, s):
        p.add_argument("--window", type=int, default=3)
        p.add_argument("--search", type=int, default=30)
        p.add_argument("--session", type=int, help="the session to read (both logs)")
        p.add_argument("--strict", action="store_true")
    for p in (d, l):
        p.add_argument("--session-b", type=int, help="the second log's session, if not --session")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if not a.cmd:
        ap.print_help(sys.stderr)
        return 2
    try:
        sigs = load_sigs()
        if a.cmd == "learn":
            res = learn(a.r1, a.r2, sigs, a.window, a.session, a.strict, a.search, a.session_b)
            with open(a.out, "w") as fh:
                json.dump(res, fh, indent=1, sort_keys=True)
            noisy = sum(1 for v in res["frames"].values() if v == "noisy")
            print("g2diff learn: %d frame(s), %d noisy, %d element class(es), global keys %s, "
                  "offset %+d -> %s" % (len(res["frames"]), noisy, len(res["classes"]),
                                        res["global_keys"] or "none", res["offset"], a.out))
            for line in res["alarms"]:
                print("!!! reference log: %s" % line)
            return 1 if res["alarms"] else 0
        if a.cmd == "show":
            print(show(a.a, sigs, a.session, a.strict, a.frame))
            return 0
        if a.noise and a.ref2:
            raise G2DiffError("give --noise or --ref2, not both")
        if a.offset != "auto":
            try:
                int(a.offset)
            except ValueError:
                raise G2DiffError("--offset is auto or a whole number, not %r" % a.offset)
        noise = None
        if a.noise:
            try:
                with open(a.noise) as fh:
                    noise = json.load(fh)
            except (OSError, ValueError) as e:
                raise G2DiffError("%s: %s" % (a.noise, e))
            if noise.get("version") != 1:
                raise G2DiffError("%s is not a g2diff noise file" % a.noise)
            if bool(noise.get("strict")) != a.strict:
                raise G2DiffError("%s was learnt %s --strict; diff the same way"
                                  % (a.noise, "with" if noise.get("strict") else "without"))
        elif a.ref2:
            noise = learn(a.a, a.ref2, sigs, a.window, a.session, a.strict, a.search)
        res = diff(a.a, a.b, sigs, a.window, a.offset, a.session, a.strict, noise, a.report,
                   parse_frames(a.frames), a.allow_alarms, a.search, a.session_b)
    except (G2DiffError, OSError) as e:
        print("g2diff: %s" % e, file=sys.stderr)
        return 2
    print(text_report(res))
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(res, fh, indent=1, sort_keys=True, default=repr)
    return VERDICT_EXIT[res["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
