#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""pktdiff.py - mglx's step B against its step C: two g2rec logs reduced to one canonical
per-frame triangle list (WP8 of voodoo-cleanroom/docs/v2-minigl-plan.md, 2026-12-22).

    python3 pktdiff.py tris   B.log C.log --oracle PKTREF [--ignore-winding] [--triangles-only]
                              [--exact] [--allow-alarms] [--frames LIST] [--json out.json]
    python3 pktdiff.py stream C1.log C2.log [--from-frame N] [--json out.json]
    python3 pktdiff.py show   LOG --oracle PKTREF [--frame N] [--session N] [--ignore-winding]

B.log is a run of mglx with MGLX_TRANSPORT=0 (step B: its triangles are Glide calls, logged with
every vertex); C.log a run over the transport (step C: mglx writes packet 3 into Glide's FIFO
itself, and g2rec's fake decodes every committed packet into "@pkt3" and "@pv" lines). Both are
logged by g2rec's FAKE glide2x (tools/g2rec, fake mode) over the same frames (G2REC_FRAMES).
PKTREF is the fork's packet oracle, fork_pktref_seq (below).

tris - every frame inside g2rec's window (--frames: only those of the list, which each log's
window must hold) becomes a list of ITEMS, in the order mglx sent them:

  TRIANGLE  the layout's parameter mask and the packet words of its three vertices, in GL's
            winding, rotated to start at its smallest vertex (--ignore-winding: sorted).
  CALL      every other Glide call as logged - state, textures, clears, the LFB, lines and
            points with their vertices - with pointers and handles masked ("p:X", "h:X"), and
            without the texel hashes (".md5"): texture content is not this tool's subject, and
            Quake II's dynamic lightmap carries uninitialised bytes that differ in every run
            (q2wine.sh). --triangles-only leaves the calls out.

  Step B's grDrawTriangle and grDrawPolygonVertexList (and those a step C run falls back to)
  become packet words through the ORACLE: fork_pktref_seq, built from our Glide 2 fork
  (glide2x/cvg/glide/pktref: Glide's own _grRebuildDataList, C triangle setup and
  grDrawPolygonVertexList over a memory FIFO), run as a black box through the input and output
  its README defines. Each call is converted with the layout in force, which is what g2rec's
  fake logs on every "@xport layout" line (in a step B run too): paramIndex, and the cull mode
  read from its cullStripHdr (0x02000000 disable, 0x01800000 negative, 0x00800000 positive).
  The oracle's own "layout" line must give the same paramMask and cullStripHdr. fork_pktref_seq
  and not fork_pktref: the shipped code's packed colour takes G and B from R's sum (the
  oracle's README, "Packed colour"); _seq packs each component on its own, as the packet
  format defines the word (A<<24 | R<<16 | G<<8 | B) and as mglx does. Why this is not
  circular: the words on the B side are computed by Glide's code from the GrVertex floats mglx
  handed Glide; the words on the C side were written by mglx's emitters. Neither side sees
  the other's words. What both sides share is the layout, and that is g2rec's own reading of
  the state calls (tools/g2rec/g2rec_xport.h, until observed): a wrong layout would be wrong
  on both sides alike, and test_g2rec_xport.py checks its paramIndex-to-header half against the
  oracle.

  Then both sides' packets are unrolled the same way, by the spec (11.3.6 and 5.69):
    command 0  (BDDBDD) every three vertices are a triangle;
    command 1  a strip (vertices t, t+1, t+2) or, with the FAN bit (22), a fan (0, t+1, t+2);
    command 2  continues the strip or fan before it. A continuation with no start before it,
               or after a Glide call, is an ERROR item: the setup unit has nothing to continue.
  GL's winding: a strip's odd triangles swap their first two vertices. Odd is counted from the
  start packet, plus one when the start's cull-sign bit (24) differs from the layout's
  cullStripHdr: mglx flips that bit when a strip starts again at an odd triangle (after culled
  ones), so that the setup unit's ping-pong sign test still culls GL's back faces. The same
  flip, on a fan or a BDDBDD packet, reverses all of its triangles.
  A packet with the cull-enable bit (23) is culled as the setup unit culls: the sign of
  (x1-x0)(y2-y0)-(x2-x0)(y1-y0), in the order sent, negated for a strip's odd triangles unless
  the no-ping-pong bit (25) is set, culls when negative with the sign bit set and when positive
  without it. That sign convention is calibrated on the oracle (Glide's cull=negative removes a
  triangle whose area so computed is negative); mglx's default, software culling, never sets
  the bit. A triangle whose area, computed exactly, is zero draws no pixel: it is left out on
  both sides and counted. Glide's triangle setup drops those itself (the oracle writes no word
  for them); a step C packet may still carry one.

  One difference in the lists is by design and is accepted (--exact refuses it too): step C's
  fallback in the middle of a fan or polygon. When a vertex cannot be sent (an outcode, the W
  test, R8), mglx sends the triangles before it as packets and hands the rest of the primitive
  - vertex 0, then the last vertex sent onwards - to step B, which clips it (minigl/src/vtx.c,
  vtx_resume). Step B on its own clips the WHOLE primitive and draws the clipper's polygon as a
  fan from its first vertex. Same polygon, different inner edges. So where the lists part, the
  shortest pair of groups is looked for in which B's items are Glide draws and C's are packet
  triangles followed by Glide draws, all triangles of one parameter mask and ONE orientation
  (the sign of their area, as sent; --ignore-winding: each turned to positive), whose
  BOUNDARIES are equal: every edge of every triangle in a group, directed by its winding, with
  an edge and its reverse cancelling. Two sets of triangles with one boundary cover the plane
  the same number of times, counted with the orientation's sign (their difference would be a
  closed surface, and the plane holds none); with one orientation throughout, that count is
  the number of times the rasteriser covers a point. So the pixels covered match, and so do the
  words of every boundary vertex. What may differ is inside: the inner edges, so the
  interpolation's last bits. Such a REGION is counted and the first one reported; matching
  resumes after it.
  A polygon that is not convex on screen (GL leaves its rendering undefined) does not pass this
  test when mglx culls in software: it culls each fan triangle on its own, so which triangles
  survive depends on the fan's first vertex, and step C's (GL's vertex 0) is not step B's (the
  clipper's first vertex).

  Where the lists part and no region explains it, the difference is counted, the lists are
  brought back in step (the shortest skip on each side after which 8 items, or both ends,
  agree) and the comparison goes on, so that every differing region of a frame is listed. When
  B's side of a differing region is one clipped polygon (grDrawPolygonVertexList calls that
  share their first vertex: step B's runs of kept fan triangles), its outline is rebuilt from
  them and its turns are computed exactly: "not convex on screen" names the vertices where it
  turns the other way. (A vertex that only culled triangles touched is missing from that
  outline.) The class is information; the region still differs.

  SAME when every frame's item list is equal, up to re-triangulated regions; otherwise DIFFERS,
  with the first difference and the g2rec line on each side, and the count of differing regions.

stream - the two logs' packet streams ("@pkt3" and "@pv" lines, in order) word for word: two
step C runs that must write the same packets (MGLX_EMIT=c against the x87 bodies). Read one
line at a time, so a log of every frame of a demo is fine. --from-frame N leaves out the
packets of the frames before N (each session's frames count from 1): in Quake II the frames
before the timedemo's first are the console's, which draws its cursor by the wall clock
(q2pkt.sh), so two identical runs differ there. On a difference it lists the frames whose
packets differ and the first differing line.

show - one log's canonical items, frame by frame (--frame N: that frame only).

Exit: 0 SAME; 1 DIFFERS (or a '!!!' line in a log, unless --allow-alarms); 2 usage, or a file
that is not a g2rec log; 3 INCOMPLETE (no frame compared, the frame sets differ, a draw the
oracle could not convert, a cut log, or no packet line for a stream).
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

PC = 1 << 28
PMASK = (0xFFF << 10) | PC
P_RGB, P_A, P_Z, P_WB, P_W0, P_ST0, P_W1, P_ST1 = (1 << b for b in range(10, 18))
FAN, CULL, NEG, NOPP = 1 << 22, 1 << 23, 1 << 24, 1 << 25
RETRI_WINDOW = 256            # the most triangles a re-triangulated region may hold on one side
RESYNC_WINDOW = 256           # the most items skipped on one side to bring the lists back in step
RESYNC_AGREE = 8              # the items that must agree after such a skip
CULL_BY_BITS = {NOPP: "disable", CULL | NEG: "negative", CULL: "positive"}
# GrVertex's 15 floats, in g2rec's ".v" order, under the oracle's field names
GRVERTEX = ("x", "y", "z", "r", "g", "b", "ooz", "a", "oow", "s0", "t0", "w0", "s1", "t1", "w1")
DRAWS = ("grDrawTriangle", "grDrawPolygonVertexList")
PTR_RE = re.compile(r"\b([ph]):[0-9A-Fa-f]{8}\b")
LAYOUT_RE = re.compile(r"^@xport layout serial=\d+ paramIndex=0x([0-9a-f]+) paramMask=0x([0-9a-f]+) "
                       r"cullStripHdr=0x([0-9a-f]+) vertexBytes=(\d+)")
PKT_RE = re.compile(r"^@pkt3 hdr=0x([0-9a-f]{8}) cmd=(\w+) k=(\d+) words=(\d+) pmask=0x([0-9a-f]{8})")
VERDICT_EXIT = {"SAME": 0, "DIFFERS": 1, "INCOMPLETE": 3}


class PktDiffError(Exception):
    """a log that cannot be read, an oracle that cannot run, or arguments that do not fit"""


def vwords(pm):
    """the words of one vertex for a header's parameter mask (spec 11.3.6; g2rec's xp_vwords)"""
    n = 2
    if pm & PC:
        n += 1 if pm & (P_RGB | P_A) else 0
    else:
        n += (3 if pm & P_RGB else 0) + (1 if pm & P_A else 0)
    n += sum(1 for b in (P_Z, P_WB, P_W0, P_W1) if pm & b)
    n += sum(2 for b in (P_ST0, P_ST1) if pm & b)
    return n


def fx(w):
    """a float's bits -> the exact value in units of 2**-149 (every float is a whole number of
    them); None for an infinity or a NaN"""
    e, m = (w >> 23) & 0xFF, w & 0x7FFFFF
    if e == 0xFF:
        return None
    v = m if e == 0 else (m | 0x800000) << (e - 1)
    return -v if w >> 31 else v


def area2(a, b, c):
    """(x1-x0)(y2-y0) - (x2-x0)(y1-y0) of three vertices' X and Y words, exactly (scaled by
    2**298, sign and zero exact); None when a coordinate is not finite"""
    p = [fx(a[0]), fx(a[1]), fx(b[0]), fx(b[1]), fx(c[0]), fx(c[1])]
    if None in p:
        return None
    x0, y0, x1, y1, x2, y2 = p
    return (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)


class Stats:
    def __init__(self):
        self.triangles = self.zero_area = self.hw_culled = self.packets = 0
        self.draws = self.draw_words = self.glide_culled = self.calls = self.errors = 0

    def as_dict(self):
        return dict(self.__dict__)


class Frame:
    def __init__(self, session, frame):
        self.session, self.frame = session, frame
        self.elements = []           # ("P", hdr, base, verts, line) / ("D", ...) / ("C", text, line)
        self.complete = False


class Draw:
    def __init__(self, kind, pi, cull, pm, base, verts, line):
        self.kind, self.pi, self.cull, self.pm, self.base = kind, pi, cull, pm, base
        self.verts, self.line = verts, line
        self.packets = None          # [(hdr, [vertex word tuples])] from the oracle
        self.words = 0
        self.error = None


class Log:
    def __init__(self, path):
        self.path = path
        self.frames = {}             # (session, frame) -> Frame
        self.order = []              # the keys in log order
        self.draws = []
        self.alarms = []
        self.notes = []
        self.sessions = 0
        self.capped = False


def parse_frame_list(text):
    """g2rec's frame list ("300-303,400,500-503") -> a set of frame numbers"""
    out = set()
    for part in text.split(","):
        m = re.match(r"^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$", part)
        if not m:
            raise PktDiffError("--frames %r: not a frame list (N or N-M, comma-separated)" % text)
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        if b < a or b - a > 1000000:
            raise PktDiffError("--frames %r: %d-%d is not a range" % (text, a, b))
        out.update(range(a, b + 1))
    return out


def parse_log(path, want_session=None, want_frames=None):
    """one g2rec log -> Log: the frames inside the window (and in want_frames, a set of frame
    numbers, when given), each as elements in log order"""
    log = Log(path)
    try:
        fh = open(path, "rb")
    except OSError as e:
        raise PktDiffError("%s: %s" % (path, e))
    session, cur, inwin = 0, 1, False
    layout = None                    # (pi, pm, base)
    frame = None
    pending = None                   # a call: [name, text, line, conts]
    pkt = None                       # [hdr, base, verts, line, k, nw]

    def flush_pending():
        nonlocal pending
        if pending is None:
            return
        name, text, line, conts = pending
        pending = None
        if frame is None:
            return
        if name in DRAWS and not text.endswith(" +trunc"):
            verts = [tuple(int(t, 16) for t in c.split()[1:]) for c in conts if c.startswith(".v ")]
            try:
                n = 3 if name == "grDrawTriangle" else int(text.split()[1])
            except (IndexError, ValueError):
                n = -1
            if layout is None:
                d = Draw(name, 0, "disable", 0, 0, verts, line)
                d.error = "no @xport layout line before it"
            else:
                d = Draw(name, layout[0], CULL_BY_BITS.get(layout[2] & (CULL | NEG | NOPP), "?"),
                         layout[1], layout[2], verts, line)
                if len(verts) != n or any(len(v) != 15 for v in verts):
                    d.error = "%d vertex line(s) of 15 words, the call names %d" % (len(verts), n)
                elif d.cull == "?":
                    d.error = "cullStripHdr 0x%08x has no cull mode" % layout[2]
            log.draws.append(d)
            frame.elements.append(("D", d))
            return
        if text.endswith(" +trunc"):
            frame.elements.append(("E", "%s is cut (+trunc)" % name, line))
            return
        body = PTR_RE.sub(r"\1:X", text)
        extra = [PTR_RE.sub(r"\1:X", c) for c in conts if not c.startswith(".md5 ")]
        frame.elements.append(("C", "\n".join([body] + extra), line))

    def flush_pkt():
        nonlocal pkt
        if pkt is None:
            return
        hdr, base, verts, line, k, nw = pkt
        pkt = None
        if frame is None:
            return
        if len(verts) != k or any(len(v) != nw for v in verts):
            frame.elements.append(("E", "@pkt3 0x%08x: %d @pv line(s), k=%d" % (hdr, len(verts), k), line))
        else:
            frame.elements.append(("P", hdr, base, verts, line))

    with fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.decode("latin-1").rstrip("\r\n")
            if not line:
                continue
            c0 = line[0]
            if c0 == ".":
                if pending is not None:
                    pending[3].append(line)
                continue
            if line.startswith("@pv "):
                if pkt is not None:
                    pkt[2].append(tuple(int(t, 16) for t in line.split()[1:]))
                continue
            flush_pending()
            flush_pkt()
            if line.startswith("# g2rec "):
                session += 1
                log.sessions = session
                cur, inwin, frame, layout = 1, False, None, None
                continue
            if c0 == "#":
                continue
            if want_session is not None and session != want_session:
                continue
            if line.startswith("!!!"):
                log.alarms.append("%s:%d: %s" % (path, lineno, line))
                continue
            if c0 == "@":
                w = line.split(" ", 2)
                tag = w[0]
                if tag == "@pkt3":
                    m = PKT_RE.match(line)
                    if not m:
                        raise PktDiffError("%s:%d: not an @pkt3 line g2rec writes: %r" % (path, lineno, line[:80]))
                    hdr = int(m.group(1), 16)
                    if layout is None:
                        raise PktDiffError("%s:%d: a packet before any @xport layout line" % (path, lineno))
                    pkt = [hdr, layout[2], [], lineno, int(m.group(3)), int(m.group(4))]
                    continue
                if tag == "@xport":
                    m = LAYOUT_RE.match(line)
                    if m:
                        layout = (int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16))
                    continue
                if tag == "@swap":
                    n = int(w[1])
                    if frame is not None:
                        frame.complete = True
                    cur = n + 1
                    frame = None
                    if inwin and (want_frames is None or cur in want_frames):
                        frame = new_frame(log, session, cur)
                    continue
                if tag == "@window":
                    inwin = True
                    if want_frames is None or cur in want_frames:
                        frame = new_frame(log, session, cur)
                    continue
                if tag == "@window-end":
                    inwin = False
                    if frame is not None and not frame.elements:
                        drop_frame(log, frame)
                    frame = None
                    continue
                if tag == "@cap":
                    log.capped = True
                    if frame is not None:
                        frame.complete = False
                    frame, inwin = None, False
                    continue
                continue
            name = line.split(" ", 1)[0]
            pending = [name, line, lineno, []]
    flush_pending()
    flush_pkt()
    if not log.sessions:
        raise PktDiffError("%s: no '# g2rec' session in the file - not a g2rec log" % path)
    for key in list(log.order):
        f = log.frames[key]
        if not f.complete:
            log.notes.append("session %d frame %d: no @swap ended it - not compared" % key)
            drop_frame(log, f)
    return log


def new_frame(log, session, n):
    f = Frame(session, n)
    log.frames[(session, n)] = f
    log.order.append((session, n))
    return f


def drop_frame(log, f):
    key = (f.session, f.frame)
    if key in log.frames:
        del log.frames[key]
        log.order.remove(key)


# ---- the oracle ----------------------------------------------------------------------------
def run_oracle(oracle, draws):
    """every draw -> its packets, through fork_pktref_seq (one process for the whole log)"""
    todo = [d for d in draws if d.error is None]
    if not todo:
        return
    if not oracle or not os.path.isfile(oracle) or not os.access(oracle, os.X_OK):
        raise PktDiffError("no oracle at %r: build it with voodoo2/tools/pktref_build.sh <fork checkout> "
                           "<unpacked|packed> <dir> (fork_pktref_seq, in the logs' colour form)" % oracle)
    out, cur = [], None
    for d in todo:
        if (d.pi, d.cull) != cur:
            cur = (d.pi, d.cull)
            out.append("state paramIndex=0x%02x cull=%s" % cur)
        for v in d.verts:
            out.append("v @%08x @%08x " % (v[0], v[1]) +
                       " ".join("%s=@%08x" % (GRVERTEX[j], v[j]) for j in range(2, 15)))
        out.append("tri" if d.kind == "grDrawTriangle" else "poly")
    r = subprocess.run([oracle], input="\n".join(out) + "\n", capture_output=True, text=True)
    if r.returncode != 0:
        raise PktDiffError("the oracle failed (exit %d): %s" % (r.returncode, r.stderr.strip()[:400]))
    i, words, layout = -1, None, None
    for ln in r.stdout.splitlines():
        if ln.startswith("word "):
            words.append(int(ln[5:], 16))
        elif ln.startswith("draw "):
            i += 1
            words = []
        elif ln.startswith("done "):
            d = todo[i]
            d.words = len(words)
            if layout != (d.pm, d.base):
                d.error = ("the oracle's layout (paramMask 0x%08x, cullStripHdr 0x%08x) is not "
                           "g2rec's (0x%08x, 0x%08x)" % (layout + (d.pm, d.base)))
            else:
                d.packets, err = split_packets(words)
                if err:
                    d.error = "the oracle's words: " + err
        elif ln.startswith("layout "):
            f = dict(t.split("=", 1) for t in ln.split()[1:])
            layout = (int(f["paramMask"], 16), int(f["cullStripHdr"], 16))
        elif ln.startswith("makeroom "):
            continue
    if i + 1 != len(todo):
        raise PktDiffError("the oracle reported %d draws for %d" % (i + 1, len(todo)))


def split_packets(words):
    """FIFO words -> [(hdr, [vertex tuples])], or an error"""
    out, p = [], 0
    while p < len(words):
        h = words[p]
        cmd, k, pm = (h >> 3) & 7, (h >> 6) & 15, h & PMASK
        if h & 7 != 3 or cmd > 2 or k == 0:
            return out, "word %d (0x%08x) is not a packet 3 header" % (p, h)
        nw = vwords(pm)
        n = 1 + k * nw + (h >> 29)
        if p + n > len(words):
            return out, "a header counts %d words, %d are left" % (n, len(words) - p)
        out.append((h, [tuple(words[p + 1 + j * nw:p + 1 + (j + 1) * nw]) for j in range(k)]))
        p += n
    return out, None


# ---- canonical items -----------------------------------------------------------------------
def canon(tri, ignore_winding):
    if ignore_winding:
        return tuple(sorted(tri))
    j = min(range(3), key=lambda i: tri[i])
    return tri[j:] + tri[:j]


class Unroller:
    """packets -> triangles, the setup unit's way (module docstring)"""

    def __init__(self, items, stats, ignore_winding):
        self.items, self.stats, self.iw = items, stats, ignore_winding
        self.run = None
        self.src = "pkt"             # where the triangles come from: "pkt" (a step C packet) or "draw"

    def end_run(self):
        self.run = None

    def emit(self, hdr, pm, hw, t, strip, flip0, where):
        a, b, c = hw
        ar = area2(a, b, c)
        if ar == 0:
            self.stats.zero_area += 1
            return
        if hdr & CULL and ar is not None:
            s = 1 if ar > 0 else -1
            if strip and not hdr & NOPP and t & 1:
                s = -s
            if (s < 0) if hdr & NEG else (s > 0):
                self.stats.hw_culled += 1
                return
        odd = ((t if strip else 0) + flip0) & 1
        tri = (b, a, c) if odd else (a, b, c)
        self.stats.triangles += 1
        self.items.append((("T", pm, canon(tri, self.iw)), where, self.src))

    def packet(self, hdr, base, verts, where):
        cmd, k, pm = (hdr >> 3) & 7, (hdr >> 6) & 15, hdr & PMASK
        flip = ((hdr ^ base) >> 24) & 1
        self.stats.packets += 1
        if cmd == 0:
            self.end_run()
            if k % 3:
                self.error("a BDDBDD packet of %d vertices" % k, where)
            for j in range(0, k - k % 3, 3):
                self.emit(hdr, pm, verts[j:j + 3], 0, False, flip, where)
        elif cmd == 1:
            fan = bool(hdr & FAN)
            self.run = {"fan": fan, "pm": pm, "flip": flip, "t": 0, "v": list(verts[:1])}
            for v in verts[1:]:
                self.add(hdr, pm, v, where)
        elif cmd == 2:
            if self.run is None:
                self.error("a continuation with no strip or fan start before it (or a Glide "
                           "call between)", where)
                return
            if self.run["pm"] != pm or bool(hdr & FAN) != self.run["fan"]:
                self.error("a continuation's mask or FAN bit is not its start's", where)
                self.end_run()
                return
            for v in verts:
                self.add(hdr, pm, v, where)
        else:
            self.error("command %d" % cmd, where)

    def add(self, hdr, pm, v, where):
        r = self.run
        vs = r["v"]
        if r["fan"]:
            if len(vs) >= 2:
                self.emit(hdr, pm, (vs[0], vs[-1], v), 0, False, r["flip"], where)
                vs[-1] = v
            else:
                vs.append(v)
        else:
            if len(vs) >= 2:
                self.emit(hdr, pm, (vs[0], vs[1], v), r["t"], True, r["flip"], where)
                r["t"] += 1
                vs[0], vs[1] = vs[1], v
            else:
                vs.append(v)

    def error(self, msg, where):
        self.stats.errors += 1
        self.items.append((("E", msg), where, "err"))


def frame_items(f, stats, ignore_winding, triangles_only):
    """a frame's elements -> [(item, g2rec line, source)]; the source is pkt, draw, call or err"""
    items = []
    u = Unroller(items, stats, ignore_winding)
    for el in f.elements:
        kind = el[0]
        if kind == "P":
            u.src = "pkt"
            u.packet(el[1], el[2], el[3], el[4])
        elif kind == "D":
            d = el[1]
            u.end_run()
            stats.draws += 1
            if d.error:
                u.error("%s at line %d: %s" % (d.kind, d.line, d.error), d.line)
                continue
            stats.draw_words += d.words
            if not d.packets:
                stats.glide_culled += 1
            u.src = "draw"
            for hdr, verts in d.packets:
                u.packet(hdr, d.base, verts, d.line)
            u.end_run()
        elif kind == "C":
            u.end_run()
            stats.calls += 1
            if not triangles_only:
                items.append((("C", el[1]), el[2], "call"))
        else:
            u.end_run()
            u.error(el[1], el[2])
    return items


def prefix_boundaries(items, start, iw):
    """the boundary of items[start:start+n] for n = 1, 2, ... while they are triangles of one mask
    and one orientation (the module docstring) -> (mask, sign, [boundary as a frozenset of
    (directed edge, count)])"""
    sigs, cnt, pm, sign = [], {}, None, 0
    for n in range(start, min(len(items), start + RETRI_WINDOW)):
        it = items[n][0]
        if it[0] != "T" or (pm is not None and it[1] != pm):
            break
        a, b, c = it[2]
        ar = area2(a, b, c)
        if not ar:
            break                    # never listed (zero area), or not finite
        s = 1 if ar > 0 else -1
        if iw and s < 0:
            a, b, s = b, a, 1        # --ignore-winding: the positive turn of the same triangle
        if sign and s != sign:
            break
        pm, sign = it[1], s
        for u, v in ((a, b), (b, c), (c, a)):
            if cnt.get((v, u)):
                cnt[(v, u)] -= 1
                if not cnt[(v, u)]:
                    del cnt[(v, u)]
            else:
                cnt[(u, v)] = cnt.get((u, v), 0) + 1
        sigs.append(frozenset(cnt.items()))
    return pm, sign, sigs


def retriangulation(ib, i, ic, j, iw):
    """step C's fallback inside a fan or polygon at ib[i] / ic[j] -> (a, b), the shortest groups
    ib[i:i+a] (Glide draws) and ic[j:j+b] (packet triangles, then Glide draws) with equal
    boundaries; None when there are none"""
    if ic[j][2] != "pkt":
        return None
    pmb, sgb, sb = prefix_boundaries(ib, i, iw)
    pmc, sgc, sc = prefix_boundaries(ic, j, iw)
    if pmb is None or pmb != pmc or sgb != sgc:
        return None
    first, fell_back = {}, False
    for b in range(1, len(sc) + 1):
        src = ic[j + b - 1][2]
        if src == "draw":
            fell_back = True
        elif fell_back or src != "pkt":
            break                    # a packet after the fallback: not one primitive's
        if fell_back:
            first.setdefault(sc[b - 1], b)
    best = None
    for a in range(1, len(sb) + 1):
        if ib[i + a - 1][2] != "draw":
            break
        b = first.get(sb[a - 1])
        if b is not None and (best is None or a + b < sum(best)):
            best = (a, b)
    return best


def resync(ib, i, ic, j):
    """after a difference at ib[i] / ic[j]: the shortest skips (a, b) after which RESYNC_AGREE
    items agree (or both lists end); (len - i, len - j) when there are none"""
    for total in range(1, 2 * RESYNC_WINDOW + 1):
        for a in range(max(0, total - RESYNC_WINDOW), min(total, RESYNC_WINDOW) + 1):
            b = total - a
            if i + a > len(ib) or j + b > len(ic):
                continue
            n = 0
            while n < RESYNC_AGREE and i + a + n < len(ib) and j + b + n < len(ic) and \
                    ib[i + a + n][0] == ic[j + b + n][0]:
                n += 1
            if n == RESYNC_AGREE or (i + a + n == len(ib) and j + b + n == len(ic)):
                return a, b
    return len(ib) - i, len(ic) - j


def match_items(ib, ic, iw, exact):
    """two frames' items -> ([(B index, C index, a, b, is a re-triangulated region)] of the
    regions that differ, [(B index, C index, a, b)] of the re-triangulated regions accepted)"""
    i = j = 0
    regions, diffs = [], []
    while i < len(ib) and j < len(ic):
        if ib[i][0] == ic[j][0]:
            i += 1
            j += 1
            continue
        g = retriangulation(ib, i, ic, j, iw)
        if g is not None and not exact:
            regions.append((i, j) + g)
        elif g is not None:
            diffs.append((i, j) + g + (True,))
        else:
            g = resync(ib, i, ic, j)
            diffs.append((i, j) + g + (False,))
        i += g[0]
        j += g[1]
    if i < len(ib) or j < len(ic):
        diffs.append((i, j, len(ib) - i, len(ic) - j, False))
    return diffs, regions


def b_polygon(lines, draws):
    """B's side of a differing region -> its clipped polygon's outline and turns, or None when it
    is not one polygon's runs (the module docstring)"""
    poly = None
    for ln in lines:
        d = draws.get(ln)
        if d is None or d.kind != "grDrawPolygonVertexList" or d.error or len(d.verts) < 3:
            return None
        vs = [v[:2] for v in d.verts]
        if poly is None:
            poly = list(vs)
        elif vs[0] != poly[0]:
            return None
        else:
            poly += [v for v in vs[1:] if v not in poly]
    if not poly or len(poly) < 3:
        return None
    n = len(poly)
    turns = [area2(poly[k], poly[(k + 1) % n], poly[(k + 2) % n]) for k in range(n)]
    if None in turns:
        return None
    pos = sum(1 for t in turns if t > 0)
    neg = sum(1 for t in turns if t < 0)
    minority = -1 if pos >= neg else 1
    other = [{"x": fval(poly[(k + 1) % n][0]), "y": fval(poly[(k + 1) % n][1]),
              "turn": t / 2.0 ** 298}
             for k, t in enumerate(turns) if t and (t > 0) == (minority > 0)]
    return {"vertices": n, "turns": "".join("+" if t > 0 else "-" if t < 0 else "0" for t in turns),
            "convex": not (pos and neg), "other_way": other}


def fval(w):
    import struct
    return struct.unpack("<f", struct.pack("<I", w))[0]


def describe(item):
    if item is None:
        return "(nothing: the frame ends)"
    if item[0] == "T":
        return "triangle mask 0x%08x: %s" % (item[1], " | ".join(" ".join("%08x" % w for w in v)
                                                                   for v in item[2]))
    if item[0] == "C":
        return "call: " + item[1].replace("\n", " / ")
    return "ERROR: " + item[1]


def load(path, oracle, session=None, frames=None):
    log = parse_log(path, session, frames)
    if log.draws:
        run_oracle(oracle, log.draws)
    return log


# ---- the commands --------------------------------------------------------------------------
def cmd_tris(a):
    want = parse_frame_list(a.frames) if a.frames else None
    logs = [load(p, a.oracle, None, want) for p in (a.b_log, a.c_log)]
    res = {"verdict": None, "b": a.b_log, "c": a.c_log, "frames": 0, "notes": [], "alarms": [],
           "stats": {}, "first_difference": None, "per_frame": [], "exact": a.exact,
           "retriangulated": 0, "first_retriangulated": None, "differing_regions": []}
    for side, lg in zip("bc", logs):
        res["notes"] += ["%s: %s" % (side, n) for n in lg.notes]
        res["alarms"] += lg.alarms
    kb, kc = logs[0].order, logs[1].order
    incomplete = []
    if kb != kc:
        incomplete.append("the frames differ: B %s, C %s" % (fmt_keys(kb), fmt_keys(kc)))
    if not kb or not kc:
        incomplete.append("no frame inside a window in %s" % (a.b_log if not kb else a.c_log))
    if logs[0].capped or logs[1].capped:
        incomplete.append("a log reached its size cap (@cap)")
    sb, sc = Stats(), Stats()
    first = None
    bdraws = {d.line: d for d in logs[0].draws}
    for key in kb:
        if key not in logs[1].frames:
            continue
        ib = frame_items(logs[0].frames[key], sb, a.ignore_winding, a.triangles_only)
        ic = frame_items(logs[1].frames[key], sc, a.ignore_winding, a.triangles_only)
        res["frames"] += 1
        nb = sum(1 for it in ib if it[0][0] == "T")
        nc = sum(1 for it in ic if it[0][0] == "T")
        diffs, regions = match_items(ib, ic, a.ignore_winding, a.exact)
        res["retriangulated"] += len(regions)
        for i, j, na, nc_, retri in diffs:
            bl = sorted({x[1] for x in ib[i:i + na]})
            res["differing_regions"].append({
                "session": key[0], "frame": key[1], "item_b": i, "item_c": j, "items_b": na,
                "items_c": nc_, "retriangulation": retri, "b_lines": bl,
                "c_lines": sorted({x[1] for x in ic[j:j + nc_]}),
                "b_polygon": b_polygon(bl, bdraws)})
        if regions and res["first_retriangulated"] is None:
            i, j, na, nc_ = regions[0]
            res["first_retriangulated"] = {
                "session": key[0], "frame": key[1], "item_b": i, "item_c": j, "triangles_b": na,
                "triangles_c": nc_, "b_lines": sorted({x[1] for x in ib[i:i + na]}),
                "c_lines": sorted({x[1] for x in ic[j:j + nc_]})}
        res["per_frame"].append({"session": key[0], "frame": key[1], "triangles_b": nb,
                                 "triangles_c": nc, "items_b": len(ib), "items_c": len(ic),
                                 "same": not diffs, "retriangulated": len(regions),
                                 "differing_regions": len(diffs)})
        if diffs and first is None:
            n, m, _, _, retri = diffs[0]
            eb = ib[n] if n < len(ib) else (None, None)
            ec = ic[m] if m < len(ic) else (None, None)
            prev = describe(ib[n - 1][0]) if n else "(the frame's start)"
            first = {"session": key[0], "frame": key[1], "item": n, "item_c": m, "after": prev,
                     "b": describe(eb[0]), "b_line": eb[1], "c": describe(ec[0]), "c_line": ec[1],
                     "retriangulation": retri}
    res["stats"] = {"b": sb.as_dict(), "c": sc.as_dict()}
    res["first_difference"] = first
    if first is not None or (res["alarms"] and not a.allow_alarms):
        res["verdict"] = "DIFFERS"
    elif incomplete or not res["frames"] or sb.errors or sc.errors:
        res["verdict"] = "INCOMPLETE"
        if sb.errors or sc.errors:
            incomplete.append("ERROR items: B %d, C %d" % (sb.errors, sc.errors))
    else:
        res["verdict"] = "SAME"
    res["incomplete"] = incomplete
    print_tris(res, a)
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(res, fh, indent=1)
    return VERDICT_EXIT[res["verdict"]]


def fmt_keys(keys):
    return ",".join("%d:%d" % k for k in keys) if len(keys) < 40 else "%d frames" % len(keys)


def print_tris(res, a):
    sb, sc = res["stats"]["b"], res["stats"]["c"]
    print("pktdiff tris: B %s" % res["b"])
    print("              C %s" % res["c"])
    print("frames compared: %d (%s)" % (res["frames"], ", ".join(
        "%d:%d" % (p["session"], p["frame"]) for p in res["per_frame"])))
    print("B: %d Glide draws through the oracle -> %d words, %d packets; %d removed by Glide's "
          "own triangle setup (no word); %d calls" % (sb["draws"], sb["draw_words"], sb["packets"],
                                                      sb["glide_culled"], sb["calls"]))
    print("C: %d packets, %d Glide draws (the fallback) through the oracle; %d calls"
          % (sc["packets"], sc["draws"], sc["calls"]))
    print("triangles: B %d, C %d; zero area (left out): B %d, C %d; culled by the cull bit: "
          "B %d, C %d" % (sb["triangles"], sc["triangles"], sb["zero_area"], sc["zero_area"],
                          sb["hw_culled"], sc["hw_culled"]))
    print("winding: %s; calls: %s" % ("ignored (sorted vertices)" if a.ignore_winding else "GL's, compared",
                                      "left out" if a.triangles_only else "compared"))
    r = res["first_retriangulated"]
    print("re-triangulated regions: %d%s" % (res["retriangulated"], (
        " (step C sent a fan's or polygon's first triangles as packets and the clipped rest through "
        "Glide; step B clipped the whole primitive: the same boundary, other inner edges)" if r else "")))
    if r:
        print("  first: session %d frame %d, B item %d (%d triangles, line %s), C item %d (%d triangles, "
              "lines %s)" % (r["session"], r["frame"], r["item_b"], r["triangles_b"],
                             ",".join(map(str, r["b_lines"])), r["item_c"], r["triangles_c"],
                             ",".join(map(str, r["c_lines"]))))
    if a.exact:
        print("--exact: a re-triangulated region counts as a difference")
    for n in res["notes"][:10]:
        print("note: " + n)
    for al in res["alarms"][:10]:
        print("ALARM: " + al)
    for p in res["per_frame"]:
        if not p["same"]:
            print("frame %d:%d DIFFERS in %d region(s) (B %d triangles in %d items, C %d in %d)" % (
                p["session"], p["frame"], p["differing_regions"], p["triangles_b"], p["items_b"],
                p["triangles_c"], p["items_c"]))
    dr = res["differing_regions"]
    if dr:
        nc = sum(1 for d in dr if d["b_polygon"] and not d["b_polygon"]["convex"])
        print("differing regions: %d (B's side a polygon not convex on screen: %d)" % (len(dr), nc))
        for d in dr[:12]:
            bp = d["b_polygon"]
            if d["retriangulation"]:
                what = "re-triangulated (--exact)"
            elif bp is None:
                what = "B's side is not one clipped polygon"
            elif bp["convex"]:
                what = "B's polygon (%d vertices) is convex" % bp["vertices"]
            else:
                what = "B's polygon (%d vertices) is not convex on screen: turns %s, the other way at %s" % (
                    bp["vertices"], bp["turns"], ", ".join("(%.3f, %.3f) by %.3g" % (o["x"], o["y"], o["turn"])
                                                          for o in bp["other_way"][:3]))
            print("  frame %d:%d B items %d-%d (lines %s), C items %d-%d (lines %s): %s" % (
                d["session"], d["frame"], d["item_b"], d["item_b"] + d["items_b"] - 1,
                ",".join(map(str, d["b_lines"][:6])), d["item_c"], d["item_c"] + d["items_c"] - 1,
                ",".join(map(str, d["c_lines"][:6])), what))
        if len(dr) > 12:
            print("  ... %d more in the JSON" % (len(dr) - 12))
    f = res["first_difference"]
    if f:
        print("first difference: session %d frame %d item %d (C item %d), after %s" % (
            f["session"], f["frame"], f["item"], f["item_c"], f["after"]))
        if f["retriangulation"]:
            print("  (a re-triangulated region: the same boundary, refused by --exact)")
        print("  B (line %s): %s" % (f["b_line"], f["b"]))
        print("  C (line %s): %s" % (f["c_line"], f["c"]))
    for i in res["incomplete"]:
        print("incomplete: " + i)
    print("VERDICT %s" % res["verdict"])


def packet_lines(path, from_frame=1):
    """the @pkt3 and @pv lines of a g2rec log, in frames >= from_frame of every session ->
    (line number, (session, frame), text), one at a time"""
    session, frame, seen = 0, 1, 0
    try:
        with open(path, "rb") as fh:
            for lineno, raw in enumerate(fh, 1):
                if raw.startswith(b"@pkt3 ") or raw.startswith(b"@pv "):
                    if frame >= from_frame:
                        yield lineno, (session, frame), raw.decode("latin-1").rstrip("\r\n")
                elif raw.startswith(b"@swap "):
                    try:
                        frame = int(raw.split()[1]) + 1
                    except (IndexError, ValueError):
                        raise PktDiffError("%s:%d: not a @swap line g2rec writes" % (path, lineno))
                elif raw.startswith(b"# g2rec "):
                    session, frame, seen = session + 1, 1, seen + 1
    except OSError as e:
        raise PktDiffError("%s: %s" % (path, e))
    if not seen:
        raise PktDiffError("%s: no '# g2rec' session in the file - not a g2rec log" % path)


def stream_digest(path, from_frame):
    """-> (lines, packets, md5 of every line, {(session, frame): md5 of its lines}, frames
    skipped before from_frame that held packets)"""
    total, per, cur, h = hashlib.md5(), {}, None, None
    lines = packets = 0
    for _, key, text in packet_lines(path, from_frame):
        if key != cur:
            if cur is not None:
                per[cur] = h.hexdigest()
            cur, h = key, hashlib.md5()
        b = text.encode("latin-1") + b"\n"
        total.update(b)
        h.update(b)
        lines += 1
        packets += text.startswith("@pkt3")
    if cur is not None:
        per[cur] = h.hexdigest()
    return lines, packets, total.hexdigest(), per


def cmd_stream(a):
    if a.from_frame < 1:
        raise PktDiffError("--from-frame %d: frames count from 1" % a.from_frame)
    d1, d2 = stream_digest(a.log1, a.from_frame), stream_digest(a.log2, a.from_frame)
    res = {"log1": a.log1, "log2": a.log2, "from_frame": a.from_frame, "lines": [d1[0], d2[0]],
           "md5": [d1[2], d2[2]], "packets": [d1[1], d2[1]],
           "frames": [len(d1[3]), len(d2[3])], "differing_frames": [], "first_difference": None}
    keys = sorted(set(d1[3]) | set(d2[3]))
    res["differing_frames"] = [list(k) for k in keys if d1[3].get(k) != d2[3].get(k)]
    if not d1[0] or not d2[0]:
        res["verdict"] = "INCOMPLETE"
    elif d1[2] == d2[2] and d1[0] == d2[0] and not res["differing_frames"]:
        res["verdict"] = "SAME"
    else:
        g1, g2 = packet_lines(a.log1, a.from_frame), packet_lines(a.log2, a.from_frame)
        n = 0
        while True:
            e1, e2 = next(g1, None), next(g2, None)
            if e1 is None or e2 is None or e1[1:] != e2[1:]:
                break
            n += 1
        res["first_difference"] = {
            "index": n, "line1": e1[0] if e1 else None, "frame1": list(e1[1]) if e1 else None,
            "text1": e1[2] if e1 else None, "line2": e2[0] if e2 else None,
            "frame2": list(e2[1]) if e2 else None, "text2": e2[2] if e2 else None}
        res["verdict"] = "DIFFERS"
    print("pktdiff stream: 1 %s" % a.log1)
    print("                2 %s" % a.log2)
    if a.from_frame > 1:
        print("from frame %d of each session (the frames before it are not compared)" % a.from_frame)
    for i in (0, 1):
        print("%d: %d lines (%d packets) in %d frame(s), md5 %s" % (
            i + 1, res["lines"][i], res["packets"][i], res["frames"][i], res["md5"][i]))
    f = res["first_difference"]
    if f:
        df = res["differing_frames"]
        print("frames that differ: %d (%s%s)" % (len(df), ", ".join("%d:%d" % tuple(k) for k in df[:20]),
                                                 ", ..." if len(df) > 20 else ""))
        print("first difference: packet-stream line %d" % f["index"])
        print("  1 (line %s, frame %s): %s" % (f["line1"], f["frame1"] and "%d:%d" % tuple(f["frame1"]), f["text1"]))
        print("  2 (line %s, frame %s): %s" % (f["line2"], f["frame2"] and "%d:%d" % tuple(f["frame2"]), f["text2"]))
    if res["verdict"] == "INCOMPLETE":
        print("incomplete: a log has no @pkt3 line (a step B run, or nothing logged in a window)")
    print("VERDICT %s" % res["verdict"])
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(res, fh, indent=1)
    return VERDICT_EXIT[res["verdict"]]


def cmd_show(a):
    lg = load(a.log, a.oracle, a.session)
    st = Stats()
    for key in lg.order:
        if a.frame is not None and key[1] != a.frame:
            continue
        print("== session %d frame %d" % key)
        for it, line, src in frame_items(lg.frames[key], st, a.ignore_winding, False):
            print("%7s %-4s %s" % (line, src, describe(it)))
    print("# %s" % json.dumps(st.as_dict()))
    for al in lg.alarms[:10]:
        print("ALARM: " + al)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tris")
    t.add_argument("b_log")
    t.add_argument("c_log")
    t.add_argument("--oracle", default=os.environ.get("PKTREF_SEQ"))
    t.add_argument("--ignore-winding", action="store_true")
    t.add_argument("--triangles-only", action="store_true")
    t.add_argument("--exact", action="store_true",
                   help="a re-triangulated region (step C's fallback inside a fan or polygon) differs")
    t.add_argument("--allow-alarms", action="store_true")
    t.add_argument("--frames", help="compare only these frames (g2rec's list: 300-303,400); "
                   "each must be in both logs' windows")
    t.add_argument("--json")
    s = sub.add_parser("stream")
    s.add_argument("log1")
    s.add_argument("log2")
    s.add_argument("--from-frame", type=int, default=1,
                   help="compare the packets of frames N and on (each session's frames count from 1)")
    s.add_argument("--json")
    w = sub.add_parser("show")
    w.add_argument("log")
    w.add_argument("--oracle", default=os.environ.get("PKTREF_SEQ"))
    w.add_argument("--frame", type=int)
    w.add_argument("--session", type=int)
    w.add_argument("--ignore-winding", action="store_true")
    a = ap.parse_args(argv)
    try:
        return {"tris": cmd_tris, "stream": cmd_stream, "show": cmd_show}[a.cmd](a)
    except PktDiffError as e:
        print("pktdiff: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
