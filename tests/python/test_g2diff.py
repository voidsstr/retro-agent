"""g2diff.py (voodoo-cleanroom/voodoo2/tools/g2diff.py; plan 6.4 step 2): two g2rec logs compared as
(state, drawn triangle) sequences, with the normalisation rules of tools/g2rec/README.md.

Each rule is checked both ways on synthetic logs written in g2rec's own format: the difference the
rule allows compares SAME, and the difference it must not hide compares DIFFERS (or INCOMPLETE where
the log cannot decide). The last test feeds g2diff a log the real recorder wrote, in the PE harness
of test_g2rec.py, so the parser is held to the recorder's actual output and not only to this file's
idea of it; it skips loudly without mingw and a 32-bit host toolchain.
"""
import hashlib
import importlib.util
import itertools
import json
import shutil
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "voodoo-cleanroom" / "voodoo2" / "tools" / "g2diff.py"


def load():
    spec = importlib.util.spec_from_file_location("g2diff", TOOL)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


G = load()
SIGS = G.load_sigs()
_seq = itertools.count()


def fx(x):
    """a float as the log prints it: its bits in hex, no leading zeros"""
    return "%x" % struct.unpack("<I", struct.pack("<f", x))[0]


def vert(x, y, oow=1.0, rgb=(255.0, 255.0, 255.0), a=255.0, ooz=100.0, st0=(0.0, 0.0), w0=1.0,
         st1=(0.0, 0.0), w1=1.0, z=0.0):
    """a GrVertex: x y z r g b ooz a oow s0 t0 w0 s1 t1 w1"""
    return (x, y, z) + tuple(rgb) + (ooz, a, oow) + tuple(st0) + (w0,) + tuple(st1) + (w1,)


def vline(v):
    return ".v " + " ".join(fx(x) for x in v)


def bits(v):
    """a vertex as the replay holds it: each float's bits"""
    return tuple(struct.unpack("<I", struct.pack("<f", x))[0] for x in v)


class Log:
    """a g2rec log, line by line, in the recorder's format (README "The log format")"""

    def __init__(self, frames="all", outside="state", dump=0, session=1, window=None):
        self.lines = ["# g2rec 1 session=%d pid=100 tick=5 qpf=3579545" % session,
                      "# exe C:\\QUAKE2\\quake2.exe",
                      "# dll C:\\QUAKE2\\glide2x.dll",
                      "# log E:\\g2 logs\\G2REC.LOG max=268435456 frames=%s outside=%s dump=%d flush=0"
                      % (frames, outside, dump),
                      "# sigs md5=00112233445566778899aabbccddeeff n=163"]
        self.win = window          # None: every frame
        self.frame = 1             # the recorder counts frames from 1
        self.bin = bytearray()
        if self.inwin(1):
            self.lines.append("@window 1")

    def inwin(self, f):
        return self.win is None or f in self.win

    def call(self, name, *args, cont=()):
        self.lines.append(" ".join([name] + [str(a) for a in args]))
        self.lines.extend(cont)
        return self

    def md5(self, data, note):
        """a .md5 line for these bytes; with dump=1 the bytes go into the raw dump"""
        line = ".md5 %s n=%d %s" % (hashlib.md5(data).hexdigest(), len(data), note)
        if self.dump_on():
            line += " dump=%d" % len(self.bin)
            self.bin += data
        return line

    def dump_on(self):
        return "dump=1" in self.lines[3]

    def tri(self, a, b, c, name="grDrawTriangle"):
        return self.call(name, "v", "v", "v", cont=[vline(a), vline(b), vline(c)])

    def poly(self, vs, name="grDrawPolygonVertexList"):
        return self.call(name, len(vs), "vn", cont=[vline(v) for v in vs])

    def swap(self, interval=1):
        f = self.frame                 # grBufferSwap itself is logged only as its @swap line
        self.lines.append("@swap %d interval=%d tick=0 qpc=0 qpcx=0 cw=027f calls=9" % (f, interval))
        self.frame += 1
        if self.inwin(f) and not self.inwin(f + 1):
            self.lines.append("@window-end %d" % f)
        elif not self.inwin(f) and self.inwin(f + 1):
            self.lines.append("@window %d" % (f + 1))
        return self

    def write(self, tmp):
        p = Path(tmp) / ("g2rec_%d.log" % next(_seq))
        p.write_bytes(("\r\n".join(self.lines) + "\r\n").encode("latin-1"))
        if self.bin:
            Path(str(p) + ".bin").write_bytes(bytes(self.bin))
        return str(p)


TEX = bytes(range(32))           # a 4x4 RGB 565 level (lod 6, square)
TEX2 = bytes(range(100, 132))


def setup(log, tex=TEX, start="a:0", hwnd="h:00001100"):
    """what Quake II's MiniGL does first: open the window, download one texture, select it"""
    log.call("grGlideInit")
    log.call("grSstWinOpen", hwnd, 7, 0, 0, 0, 2, 1)
    log.call("grTexDownloadMipMapLevel", 0, start, 6, 6, 3, 10, 3, "p:30001000",
             cont=[log.md5(tex, "lod=6 4x4x2 rows=0-3")])
    log.call("grTexSource", 0, start, 3, "ti:6,6,3,10,p:30002000")
    log.call("grTexCombineFunction", 0, 1)            # TMU0: its own texel
    log.call("guColorCombineFunction", 4)             # DECAL: the texture, nothing else
    return log


A0, B0, C0 = vert(10, 10), vert(110, 10), vert(10, 110)


def frames(log, n=3, extra=None, shift=0):
    """n frames, each a clear and one textured triangle placed by its frame number"""
    for f in range(n):
        log.call("grBufferClear", "0x0", 0, 0xffff)
        d = 7 * (f + shift)
        log.tri(vert(10 + d, 10), vert(110 + d, 10), vert(10 + d, 110))
        if extra:
            extra(log, f)
        log.swap()
    return log


def result(tmp, a, b, **kw):
    """g2diff's answer; the logs here are a few frames long and line up one to one, so the frame
    search is +-0 unless a test is about alignment (+-3 would make every frame an edge frame)"""
    kw.setdefault("window", 0)
    return G.diff(a.write(tmp), b.write(tmp), SIGS, **kw)


def verdict(tmp, a, b, **kw):
    return result(tmp, a, b, **kw)["verdict"]


# ---- the logic underneath --------------------------------------------------------------------------
def test_combine_reads():
    # SCALE_OTHER_ADD_LOCAL (4) times a zero factor is local alone; times LOCAL_ALPHA it reads all three
    assert G.combine_reads(4, 0) == {"local"}
    assert G.combine_reads(4, 3) == {"local", "other", "alocal"}
    assert G.combine_reads(3, 0) == set()            # SCALE_OTHER times zero: nothing
    assert G.combine_reads(3, 8) == {"other"}        # times ONE (one minus zero): other only
    assert G.combine_reads(1, 4) == {"local"}        # LOCAL ignores its factor
    assert G.combine_reads(0x10, 0) == {"alocal"}    # ..._ADD_LOCAL_ALPHA with no factor
    assert G.combine_reads(0x55, 0) == set(G.ALL_READS)   # unknown: everything


def test_vertex_plan_follows_glides_vertex_layout():
    """GrVertex is x y z r g b ooz a oow, then s t w per TMU: the plan takes r g b from 3-5 and
    TMU0's s t from 9-10, its pruned w from the FBI's oow (8)"""
    log = setup(Log())
    info = G.SessionInfo(1, "x", 0, 1)
    r = G.Replay.__new__(G.Replay)
    r.info, r.strict = info, False
    r.k, r.mm, r.tex, r.tables, r.snap, r.dump, r.live_cache = {}, {}, G.TexMem(), {}, {}, None, None
    r.reset(7, 0, 2)
    r.set("cc", (1, 0, 0, 2, 0))                     # ITRGB: iterated colour
    assert r.live()[1] == (0, 1, 3, 4, 5) != (0, 1, 2, 3, 4)
    r.set("cc", (3, 8, 1, 1, 0))                     # DECAL
    r.set("t0.combine", (1, 0, 1, 0, 0, 0))
    assert r.live()[1] == (0, 1, 9, 10, 8)
    r.set("hint.0", 0x2)                             # GR_STWHINT_W_DIFF_TMU0: TMU0's own w
    assert r.live()[1] == (0, 1, 9, 10, 11)
    del log


def test_glides_cull_rule():
    r = G.Replay.__new__(G.Replay)
    r.strict = False
    r.k = {"cull": 1}                                # NEGATIVE culls a negative area
    a, b, c = bits(A0), bits(B0), bits(C0)
    ccw, cw = (a, b, c), (a, c, b)
    assert r.drawn(*ccw) and not r.drawn(*cw)
    r.k["cull"] = 2
    assert not r.drawn(*ccw) and r.drawn(*cw)
    r.k["cull"] = 0
    assert r.drawn(*ccw) and r.drawn(*cw)
    assert not r.drawn(a, b, bits(vert(210, 10)))   # zero area: never drawn


def test_texture_memory_by_layout_and_overlap():
    t = G.TexMem()
    t.write_level(0, 0, 6, 6, 3, 10, 3, 0, 3, "m1", TEX)
    assert t.ident(0, 0, 6, 6, 3, 10, 3) == (("L", "m1"),)
    # the same address read with another layout is not that texture
    assert t.ident(0, 0, 6, 6, 3, 0xB, 3) == (("?",),)
    # a download over its bytes in another layout overwrites it; one beside it does not
    t.write_level(0, 0x20, 6, 6, 3, 10, 3, 0, 3, "m2", TEX2)
    assert t.ident(0, 0, 6, 6, 3, 10, 3) == (("L", "m1"),)
    t.write_level(0, 0x10, 7, 7, 3, 10, 3, 0, 1, "m3", TEX2[:8])
    assert t.ident(0, 0, 6, 6, 3, 10, 3) == (("X",),)
    # a whole rewrite makes it known again
    t.write_level(0, 0, 6, 6, 3, 10, 3, 0, 3, "m4", TEX)
    assert t.ident(0, 0, 6, 6, 3, 10, 3) == (("L", "m4"),)
    # rows written over it: by their bytes when the dump has them, else by the updates
    t.write_level(0, 0, 6, 6, 3, 10, 3, 1, 2, "m5", TEX2[8:24])
    want = hashlib.md5(TEX[:8] + TEX2[8:24] + TEX[24:]).hexdigest()
    assert t.ident(0, 0, 6, 6, 3, 10, 3) == (("L", want),)
    u = G.TexMem()
    u.write_level(0, 0, 6, 6, 3, 10, 3, 0, 3, "m4", None)
    u.write_level(0, 0, 6, 6, 3, 10, 3, 1, 2, "m5", None)
    assert u.ident(0, 0, 6, 6, 3, 10, 3)[0][0] == "U"
    v = G.TexMem()                                   # partial rows over bytes never seen
    v.write_level(0, 0, 6, 6, 3, 10, 3, 1, 2, "m5", None)
    assert v.ident(0, 0, 6, 6, 3, 10, 3)[0][0] == "U?"


# ---- whole logs: SAME where a rule allows the difference, DIFFERS where it must not -----------------
def test_a_log_is_the_same_as_itself(tmp_path):
    a = frames(setup(Log()))
    res = result(tmp_path, a, a)
    assert res["verdict"] == "SAME" and res["summary"] == {"same": 3}
    assert [r["b"] for r in res["frames"]] == [1, 2, 3]
    assert G.main(["diff", a.write(tmp_path), a.write(tmp_path)]) == 0


def test_rule1_placement_is_not_compared_but_content_is(tmp_path):
    a = frames(setup(Log()))
    b = frames(setup(Log(), start="a:40000", hwnd="h:00002200"))
    assert verdict(tmp_path, a, b) == "SAME"
    c = frames(setup(Log(), tex=TEX2, start="a:40000"))
    res = result(tmp_path, a, c)
    assert res["verdict"] == "DIFFERS" and res["frames"][0]["first"]["what"] == "state"
    assert "t0.tex" in res["frames"][0]["first"]["keys"]


def test_rule2_chain_or_levels_need_the_raw_dump(tmp_path):
    chain = bytes(range(40))                         # lod 6 (32 bytes) then lod 7 (8 bytes)

    def as_chain(log, data=chain):
        log.call("grGlideInit").call("grSstWinOpen", "h:1", 7, 0, 0, 0, 2, 1)
        log.call("grTexDownloadMipMap", 0, "a:0", 3, "ti:7,6,3,10,p:30002000",
                 cont=[log.md5(data, "mip lods=6-7 aspect=3 fmt=10")])
        return log

    def as_levels(log, data=chain):
        log.call("grGlideInit").call("grSstWinOpen", "h:1", 7, 0, 0, 0, 2, 1)
        log.call("grTexDownloadMipMapLevel", 0, "a:800", 6, 6, 3, 10, 3, "p:1",
                 cont=[log.md5(data[:32], "lod=6 4x4x2 rows=0-3")])
        log.call("grTexDownloadMipMapLevel", 0, "a:800", 7, 6, 3, 10, 3, "p:2",
                 cont=[log.md5(data[32:], "lod=7 2x2x2 rows=0-1")])
        return log

    def draw(log, start):
        log.call("grTexSource", 0, start, 3, "ti:7,6,3,10,p:30002000")
        log.call("grTexCombineFunction", 0, 1).call("guColorCombineFunction", 4)
        return frames(log)

    a = draw(as_chain(Log(dump=1)), "a:0")
    b = draw(as_levels(Log(dump=1)), "a:800")
    assert verdict(tmp_path, a, b) == "SAME"
    wrong = bytes(range(40))[:39] + b"\xff"          # one texel of the small level differs
    c = draw(as_levels(Log(dump=1), wrong), "a:800")
    assert verdict(tmp_path, a, c) == "DIFFERS"
    # without the dump the two downloads cannot be compared texel for texel: INCOMPLETE, never SAME
    # and never a phantom DIFFERS
    a2, b2 = draw(as_chain(Log()), "a:0"), draw(as_levels(Log()), "a:800")
    res = result(tmp_path, a2, b2)
    assert res["verdict"] == "INCOMPLETE"
    assert "record with G2REC_DUMP=1" in " ".join(res["frames"][0]["why"])


def test_rule2_unseen_and_overwritten_texels_are_incomplete(tmp_path):
    a = frames(setup(Log()))
    b = Log()
    b.call("grGlideInit").call("grSstWinOpen", "h:1", 7, 0, 0, 0, 2, 1)
    b.call("grTexSource", 0, "a:0", 3, "ti:6,6,3,10,p:1")    # never downloaded
    b.call("grTexCombineFunction", 0, 1).call("guColorCombineFunction", 4)
    frames(b)
    res = result(tmp_path, a, b)
    assert res["verdict"] == "INCOMPLETE" and res["frames"][0]["unknown_textures_b"] == 1
    c = setup(Log())
    c.call("grTexDownloadMipMapLevel", 0, "a:10", 7, 7, 3, 10, 3, "p:1",
           cont=[c.md5(TEX2[:8], "lod=7 2x2x2 rows=0-1")])  # over the first texture's bytes
    frames(c)
    res = result(tmp_path, c, c)
    assert res["verdict"] == "INCOMPLETE" and res["frames"][0]["overwritten_textures_a"] == 1
    d = setup(Log())
    d.call("grTexDownloadMipMapLevel", 0, "a:20", 7, 7, 3, 10, 3, "p:1",
           cont=[d.md5(TEX2[:8], "lod=7 2x2x2 rows=0-1")])  # beside it
    frames(d)
    assert verdict(tmp_path, d, d) == "SAME"


def test_rule3_state_is_compared_at_the_draw_not_as_calls(tmp_path):
    a = frames(setup(Log()))
    # the same state at every draw, reached through repeated and reordered state calls
    b = setup(Log())
    for f in range(3):
        b.call("grAlphaBlendFunction", 4, 0, 4, 0)          # Glide's default, set again
        b.call("grBufferClear", "0x0", 0, 0xffff)
        b.call("guColorCombineFunction", 4)                 # the same combine, again
        b.call("grTexCombineFunction", 0, 1)
        d = 7 * f
        b.tri(vert(10 + d, 10), vert(110 + d, 10), vert(10 + d, 110))
        b.call("grAlphaBlendFunction", 1, 5, 4, 0)          # changed AFTER the draw: reads nothing
        b.call("grAlphaBlendFunction", 4, 0, 4, 0)          # and back before the next
        b.swap()
    assert verdict(tmp_path, a, b) == "SAME"
    # a state that IS in force at a draw is compared
    c = frames(setup(Log()).call("grAlphaBlendFunction", 1, 5, 4, 0))
    res = result(tmp_path, a, c)
    assert res["verdict"] == "DIFFERS" and "blend" in res["frames"][0]["first"]["keys"]


def test_rule4_gu_calls_and_their_gr_equivalents(tmp_path):
    a = frames(setup(Log()))
    b = setup(Log())
    b.call("grColorCombine", 3, 8, 1, 1, 0)          # what guColorCombineFunction(DECAL) sets
    frames(b)
    assert verdict(tmp_path, a, b) == "SAME"
    c = setup(Log())
    c.call("grColorCombine", 3, 8, 1, 2, 0)          # other = CONSTANT, not the texture
    frames(c)
    assert verdict(tmp_path, a, c) == "DIFFERS"


def test_rule5_polygons_are_fans_and_culled_triangles_are_not_drawn(tmp_path):
    quad = [vert(10, 10), vert(110, 10), vert(110, 110), vert(10, 110)]

    def as_poly(log, f):
        log.poly(quad)

    def as_fan(log, f):
        log.tri(quad[0], quad[1], quad[2]).tri(quad[0], quad[2], quad[3])

    def other_diagonal(log, f):
        log.tri(quad[0], quad[1], quad[3]).tri(quad[1], quad[2], quad[3])

    a = frames(setup(Log()), extra=as_poly)
    assert verdict(tmp_path, a, frames(setup(Log()), extra=as_fan)) == "SAME"
    assert verdict(tmp_path, a, frames(setup(Log()), extra=other_diagonal)) == "DIFFERS"

    def back(log, f):
        log.tri(A0, C0, B0)                          # negative area

    b = setup(Log()).call("grCullMode", 1)
    c = setup(Log()).call("grCullMode", 1)
    frames(b)
    frames(c, extra=back)
    assert verdict(tmp_path, b, c) == "SAME"
    assert verdict(tmp_path, b, c, strict=True) == "DIFFERS"
    d = setup(Log()).call("grCullMode", 2)           # POSITIVE: that triangle IS drawn
    e = setup(Log()).call("grCullMode", 2)
    frames(d)
    frames(e, extra=back)
    assert verdict(tmp_path, d, e) == "DIFFERS"


def test_rule6_dead_state_is_not_compared(tmp_path):
    a = frames(setup(Log()))
    b = setup(Log()).call("grAlphaTestReferenceValue", 99).call("grFogColorValue", "0xff00ff")
    frames(b)
    assert verdict(tmp_path, a, b) == "SAME"          # alpha test ALWAYS, fog off: unread
    assert verdict(tmp_path, a, b, strict=True) == "DIFFERS"
    c = setup(Log()).call("grAlphaTestFunction", 4).call("grAlphaTestReferenceValue", 99)
    d = setup(Log()).call("grAlphaTestFunction", 4).call("grAlphaTestReferenceValue", 98)
    frames(c)
    frames(d)
    assert verdict(tmp_path, c, d) == "DIFFERS"       # GREATER: the reference decides pixels


def test_rule7_dead_vertex_fields_and_the_pruned_w(tmp_path):
    a = frames(setup(Log()))

    def tinted(log, f):
        log.tri(vert(300, 10, rgb=(1.0, 2.0, 3.0), w0=7.0), vert(400, 10), vert(300, 110))

    def plain(log, f):
        log.tri(vert(300, 10), vert(400, 10), vert(300, 110))

    p = frames(setup(Log()), extra=plain)
    t = frames(setup(Log()), extra=tinted)
    assert verdict(tmp_path, p, t) == "SAME"          # DECAL reads no colour; w0 is not sent
    assert verdict(tmp_path, p, t, strict=True) == "DIFFERS"
    h1 = frames(setup(Log()).call("grHints", 0, "0x2"), extra=plain)   # TMU0's own w is sent
    h2 = frames(setup(Log()).call("grHints", 0, "0x2"), extra=tinted)
    res = result(tmp_path, h1, h2)
    assert res["verdict"] == "DIFFERS"
    assert {f["field"] for f in res["frames"][0]["first"]["fields"]} == {"w0"}
    g1 = frames(setup(Log()).call("guColorCombineFunction", 2), extra=plain)   # ITRGB
    g2 = frames(setup(Log()).call("guColorCombineFunction", 2), extra=tinted)
    assert verdict(tmp_path, g1, g2) == "DIFFERS"
    del a


def test_rule8_the_stw_hint_by_its_effect_not_its_value(tmp_path):
    def plain(log, f):
        log.tri(vert(300, 10), vert(400, 10), vert(300, 110))

    def own_w(log, f):
        log.tri(vert(300, 10, w0=2.0), vert(400, 10, w0=2.0), vert(300, 110, w0=2.0))

    # ST_DIFF_TMU0 (0x4) changes nothing with one TMU sampled: the mask differs, the pixels cannot
    h0 = frames(setup(Log()).call("grHints", 0, "0x0"), extra=plain)
    h4 = frames(setup(Log()).call("grHints", 0, "0x4"), extra=plain)
    assert verdict(tmp_path, h0, h4) == "SAME"
    assert verdict(tmp_path, h0, h4, strict=True) == "DIFFERS"      # compared as a value
    # W_DIFF_TMU0 (0x2) makes TMU 0 read its own w: the same pixels while w0 == oow ...
    h2 = frames(setup(Log()).call("grHints", 0, "0x2"), extra=plain)
    assert verdict(tmp_path, h0, h2) == "SAME"
    # ... and different ones when they differ, which the hint's effect must expose
    w0 = frames(setup(Log()).call("grHints", 0, "0x0"), extra=own_w)
    w2 = frames(setup(Log()).call("grHints", 0, "0x2"), extra=own_w)
    res = result(tmp_path, w0, w2)
    assert res["verdict"] == "DIFFERS"
    assert {f["field"] for f in res["frames"][0]["first"]["fields"]} == {"w0"}


def test_rule12_calls_that_draw_nothing_are_not_elements(tmp_path):
    a = frames(setup(Log()))

    def busy(log, f):
        log.call("grSstScreenWidth", cont=[".ret 640"])
        log.call("grTexCalcMemRequired", 6, 6, 3, 10, cont=[".ret 32"])
        log.call("guFogGenerateExp", "o:0012ff00", "f:" + fx(0.5))
        log.call("grTexDownloadMipMapLevel", 0, "a:80000", 6, 6, 3, 10, 3, "p:30003000",
                 cont=[log.md5(TEX2, "lod=6 4x4x2 rows=0-3")])     # memory no draw samples

    b = frames(setup(Log()), extra=busy)
    res = result(tmp_path, a, b)
    assert res["verdict"] == "SAME"
    assert [r["elements_a"] for r in res["frames"]] == [r["elements_b"] for r in res["frames"]] == [2, 2, 2]

    def drawn(log, f):
        log.call("grDrawLine", "v", "v", cont=[vline(A0), vline(B0)])

    c = frames(setup(Log()), extra=drawn)        # a draw is an element, however small
    res = result(tmp_path, a, c)
    assert res["verdict"] == "DIFFERS" and res["frames"][0]["elements_b"] == 3


def test_clears_compare_only_what_they_write(tmp_path):
    def clear_frames(log, color, depth):
        for f in range(2):
            log.call("grBufferClear", color, 0, depth)
            log.tri(A0, B0, C0)
            log.swap()
        return log

    off = setup(Log()).call("grColorMask", 0, 0)
    off2 = setup(Log()).call("grColorMask", 0, 0)
    assert verdict(tmp_path, clear_frames(off, "0x0", 1), clear_frames(off2, "0x404040", 2)) == "SAME"
    on, on2 = setup(Log()), setup(Log())
    assert verdict(tmp_path, clear_frames(on, "0x0", 1), clear_frames(on2, "0x404040", 1)) == "DIFFERS"
    z, z2 = setup(Log()), setup(Log())
    assert verdict(tmp_path, clear_frames(z, "0x0", 1), clear_frames(z2, "0x0", 2)) == "SAME"
    for log in (z, z2):
        pass
    zz = setup(Log()).call("grDepthBufferMode", 1).call("grDepthMask", 1)
    zz2 = setup(Log()).call("grDepthBufferMode", 1).call("grDepthMask", 1)
    assert verdict(tmp_path, clear_frames(zz, "0x0", 1), clear_frames(zz2, "0x0", 2)) == "DIFFERS"


def test_rule10_frames_are_matched_by_content(tmp_path):
    a = frames(setup(Log()), n=6)
    b = setup(Log())
    b.call("grSplash", fx(0), fx(0), fx(640), fx(480), 0)
    b.swap()                                         # one more frame first: the splash
    frames(b, n=6)
    res = result(tmp_path, a, b)
    assert res["verdict"] == "SAME" and res["offset"] == 1
    assert [r["b"] for r in res["frames"]] == [2, 3, 4, 5, 6, 7]
    res = result(tmp_path, a, b, window=3)
    assert res["verdict"] == "SAME" and res["offset"] == 1
    assert verdict(tmp_path, a, b, offset=0, window=3) == "SAME"   # found inside +-3 anyway
    assert verdict(tmp_path, a, b, offset=0, window=0) == "DIFFERS"


def test_rule10_edges_and_ambiguity():
    t = lambda x: ("tri", None, (bits((10.0 * x, 0.0)),))
    fa = {5: [t(1), t(2)]}
    fb = {2: [], 3: [], 4: [t(1), t(3)], 5: [], 6: [t(1), t(4)], 7: [], 8: []}
    st, g, best, second, note = G.align(fa, fb, 3, 0)[5]
    # no frame of B equals A's: whichever is its counterpart, it differs - the closest is
    # compared and the match is flagged as a near tie
    assert (st, best, second, note) == ("matched", 0.5, 0.5, "ambiguous")
    fb[6] = [t(9)]
    assert G.align(fa, fb, 3, 0)[5][4] == ""
    fb[7] = [t(1), t(2)]                             # an exact match wins outright
    assert G.align(fa, fb, 3, 0)[5][:2] == ("matched", 7)
    # at B's edge the counterpart may be a frame B did not log: not compared...
    del fb[8], fb[7]
    assert G.align(fa, fb, 3, 0)[5][0] == "edge"
    # ...and a frame whose counterpart is past B's window has none
    assert G.align(fa, {1: [], 2: []}, 3, 0)[5][0] == "outside"


def test_rule11_noise_learnt_from_two_reference_runs(tmp_path):
    def particles(log, f, at):
        log.call("grAlphaBlendFunction", 4, 4, 4, 0)       # additive
        log.tri(vert(at, 200), vert(at + 5, 200), vert(at, 205))
        log.call("grAlphaBlendFunction", 4, 0, 4, 0)

    r1 = frames(setup(Log()), extra=lambda log, f: particles(log, f, 300))
    r2 = frames(setup(Log()), extra=lambda log, f: particles(log, f, 300 + 2 * f))
    m = frames(setup(Log()), extra=lambda log, f: particles(log, f, 400))
    p1, p2, pm = r1.write(tmp_path), r2.write(tmp_path), m.write(tmp_path)
    noise = tmp_path / "noise.json"
    W0 = ["--window", "0"]
    assert G.main(["learn", p1, p2, "-o", str(noise)] + W0) == 0
    learnt = json.loads(noise.read_text())
    assert learnt["frames"] == {"1": "clean", "2": "noisy", "3": "noisy"}
    assert len(learnt["classes"]) == 1
    assert G.main(["diff", p1, pm, "--noise", str(noise)] + W0) == 0
    assert G.main(["diff", p1, pm] + W0) == 1
    assert G.main(["diff", p1, pm, "--ref2", p2] + W0) == 0
    w = frames(setup(Log()), extra=lambda log, f: log.tri(vert(400, 200), vert(405, 200), vert(400, 205)))
    assert G.main(["diff", p1, w.write(tmp_path), "--noise", str(noise)] + W0) == 1   # not that class


def test_globals_compared(tmp_path):
    a = frames(setup(Log()).call("grGammaCorrectionValue", "f:" + fx(1.3)))
    b = frames(setup(Log()).call("grGammaCorrectionValue", "f:" + fx(1.3)))
    c = frames(setup(Log()).call("grGammaCorrectionValue", "f:" + fx(1.0)))
    assert verdict(tmp_path, a, b) == "SAME"
    res = result(tmp_path, a, c)
    assert res["verdict"] == "DIFFERS" and res["reasons"] == ["global state differs"]


def test_rule13_get_and_set_state(tmp_path):
    a = setup(Log()).call("grCullMode", 1)
    a.call("grGlideGetState", "o:30003000", cont=[".md5 %s n=312 state" % ("ab" * 16)])
    a.call("grCullMode", 2)
    a.call("grGlideSetState", "p:30003000", cont=[".md5 %s n=312 state" % ("ab" * 16)])
    b = setup(Log()).call("grCullMode", 1)
    back = lambda log, f: log.tri(A0, C0, B0)
    assert verdict(tmp_path, frames(a, extra=back), frames(b, extra=back)) == "SAME"
    c = setup(Log()).call("grCullMode", 1)
    c.call("grGlideSetState", "p:30003000", cont=[".md5 %s n=312 state" % ("cd" * 16)])
    res = result(tmp_path, frames(c, extra=back), frames(setup(Log()).call("grCullMode", 1), extra=back))
    assert res["verdict"] == "DIFFERS" and "restored" in res["frames"][0]["first"]["keys"]


def test_failures_are_visible(tmp_path):
    a = frames(setup(Log()))
    b = frames(setup(Log()))
    b.lines.insert(6, "!!! cw changed 027f -> 007f in grDrawTriangle")
    pa, pb = a.write(tmp_path), b.write(tmp_path)
    assert G.main(["diff", pa, pb]) == 1
    assert G.main(["diff", pa, pb, "--allow-alarms"]) == 0
    c = frames(setup(Log()))
    i = next(k for k, l in enumerate(c.lines) if l.startswith("grDrawTriangle"))
    c.lines[i] += " +trunc"
    res = result(tmp_path, a, c)
    assert res["verdict"] == "INCOMPLETE" and res["frames"][0]["cut_b"] == 1
    junk = tmp_path / "junk.log"
    junk.write_text("not a log\n")
    assert G.main(["diff", str(junk), pa]) == 2
    assert G.main(["diff", pa, str(tmp_path / "missing.log")]) == 2
    two = Path(pa).read_bytes() + Path(pa).read_bytes().replace(b"session=1", b"session=2")
    (tmp_path / "two.log").write_bytes(two)
    assert G.main(["diff", str(tmp_path / "two.log"), pa]) == 2
    assert G.main(["diff", str(tmp_path / "two.log"), pa, "--session", "2"]) == 2   # pa has no 2
    assert G.main(["diff", str(tmp_path / "two.log"), pa, "--session", "2", "--session-b", "1"]) == 0


def test_a_window_without_the_state_before_it_is_incomplete(tmp_path):
    def windowed(outside):
        log = Log(frames="2-3", outside=outside, window={2, 3})
        log.call("grGlideInit").call("grSstWinOpen", "h:1", 7, 0, 0, 0, 2, 1)
        if outside != "none":
            log.call("grTexDownloadMipMapLevel", 0, "a:0", 6, 6, 3, 10, 3, "p:1",
                     cont=[log.md5(TEX, "lod=6 4x4x2 rows=0-3")])
            log.call("grTexSource", 0, "a:0", 3, "ti:6,6,3,10,p:2")
            log.call("grTexCombineFunction", 0, 1).call("guColorCombineFunction", 4)
        return frames(log, n=5)

    res = result(tmp_path, windowed("state"), windowed("state"))
    assert res["verdict"] == "SAME" and [r["a"] for r in res["frames"]] == [2, 3]
    res = result(tmp_path, windowed("none"), windowed("none"))
    assert res["verdict"] == "INCOMPLETE"
    assert any("no state before" in r for r in res["reasons"])


def test_show_prints_the_normalised_frames(tmp_path):
    p = frames(setup(Log()), n=1).write(tmp_path)
    out = G.show(p, SIGS)
    assert "frame 1: 2 element(s)" in out and "clear" in out and "tri" in out
    assert "t0.tex" in out and "layout" in out


# ---- the recorder's own output ------------------------------------------------------------------
def test_a_log_the_recorder_wrote(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import recorder_support as R
    miss = R.missing_tools()
    if miss or not shutil.which("gcc") or not shutil.which("ld"):
        pytest.skip("!!! g2diff NOT checked against a real g2rec log: missing %s"
                    % ", ".join(miss or ["gcc/ld"]))
    out = tmp_path / "build"
    text, rc = R.build("g2rec", out)
    assert rc == 0, text[-3000:]
    rows, _, _ = R.gen().build_model("g2rec", str(R.G2REC / "sigs.txt"), str(R.G2LIST))
    by = {r.name: r for r in rows}

    def c(name, *a):
        return R.call(by[name].export, by[name].pop, list(a))

    def scenario(pool, texels, start):
        d = pool.put(texels)
        ti = pool.put(struct.pack("<5I", 6, 6, 3, 10, d))
        tris = []
        for f in range(3):
            vs = [pool.put(struct.pack("<15f", *vert(x + 7 * f, y))) for x, y in ((10, 10), (110, 10), (10, 110))]
            tris.append(vs)
        calls = [c("grGlideInit"), c("grSstWinOpen", 0x1100, 7, 0, 0, 0, 2, 1),
                 c("grTexDownloadMipMapLevel", 0, start, 6, 6, 3, 10, 3, d),
                 c("grTexSource", 0, start, 3, ti), c("grTexCombineFunction", 0, 1),
                 c("guColorCombineFunction", 4)]
        for f in range(3):
            calls += [c("grBufferClear", 0, 0, 0xffff), c("grDrawTriangle", *tris[f]),
                      c("grBufferSwap", 1)]
        return calls + [c("grGlideShutdown")]

    pool = R.Pool()
    env = ["G2REC_LOG=C:\\LOGS\\G2REC.LOG", "G2REC_DUMP=1"]
    S = [dict(name="a", env=env, calls=scenario(pool, TEX, 0x0)),
         dict(name="b", env=env, calls=scenario(pool, TEX, 0x20000)),
         dict(name="c", env=env, calls=scenario(pool, TEX2, 0x0))]
    hdr = R.header((out / "fake" / "glide2x.dll").read_bytes(), "glide2x.dll", [], S, pool, b"\0\0")
    try:
        exe = R.compile_harness(hdr, tmp_path / "h")
    except RuntimeError as e:
        pytest.skip("!!! g2diff NOT checked against a real g2rec log: no 32-bit host toolchain (%s)"
                    % str(e)[:200])
    paths = {}
    for name in ("a", "b", "c"):
        run = R.run(exe, name)
        p = tmp_path / ("real_%s.log" % name)
        p.write_bytes(run.log.encode("latin-1"))
        Path(str(p) + ".bin").write_bytes(run.bin)
        paths[name] = str(p)
    res = G.diff(paths["a"], paths["a"], SIGS, window=0)
    assert res["verdict"] == "SAME" and res["summary"] == {"same": 3}, G.text_report(res)
    assert res["a"]["dump"] and not res["a"]["notes"], res["a"]["notes"]
    assert [r["elements_a"] for r in res["frames"]] == [2, 2, 2]
    assert G.diff(paths["a"], paths["b"], SIGS, window=0)["verdict"] == "SAME"      # another address
    assert G.diff(paths["a"], paths["c"], SIGS, window=0)["verdict"] == "DIFFERS"   # other texels
