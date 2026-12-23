"""pktdiff.py - mglx's step B against its step C, as one canonical per-frame triangle list
(voodoo-cleanroom/voodoo2/tools/pktdiff.py; WP8 step C of voodoo-cleanroom/docs/v2-minigl-plan.md,
clean-room lane, 2026-12-22).

Two made-up g2rec logs of one frame: B holds the frame as Glide calls (grDrawTriangle,
grDrawPolygonVertexList with their GrVertex words, as a MGLX_TRANSPORT=0 run logs them), C the
same frame as packet 3 (as g2rec's fake decodes a step C run): a strip whose triangle 2 was
culled, so that it starts again at triangle 3 (odd) with the cull-sign bit flipped; a fan; two
independent triangles; a line and a state call between them. B's calls go through the fork's
packet oracle, fork_pktref_seq, built from the fork checkout and RUN AS A BLACK BOX (its output
is data; no fork source is read); those tests SKIP LOUDLY without the fork checkout (or set
PKTREF_SEQ to a built one). The unroller and the stream comparison need no oracle.

The frames here are in the PACKED colour form (one ARGB word, paramMask bit 28), so the oracle
is built packed by voodoo2/tools/pktref_build.sh, which proves the form it built - from any fork
checkout that carries the oracle with its one colour define (26b5243 or 2c02e4c; 2c02e4c's own
"build.sh check" builds the unpacked form). A given PKTREF_SEQ must answer the packed mask too.

PKTDIFF_PY=<a copy of pktdiff.py> runs every test against that copy (how the checks were shown
to fail against a broken tool).
"""
import importlib.util
import json
import os
import struct
import subprocess
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TOOL = os.environ.get("PKTDIFF_PY") or os.path.join(ROOT, "voodoo-cleanroom", "voodoo2", "tools",
                                                     "pktdiff.py")
FORK = os.environ.get("PKTREF_FORK") or os.path.join(ROOT, "voodoo-cleanroom", "build", "v2fork-xport2")
PKTREF = os.path.join("glide2x", "cvg", "glide", "pktref", "build.sh")
BUILD = os.path.join(ROOT, "voodoo-cleanroom", "voodoo2", "tools", "pktref_build.sh")

spec = importlib.util.spec_from_file_location("pktdiff_under_test", TOOL)
pd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd)

BASE = 0x1200bc03           # paramIndex 0x2f, cull disable: NOPP | pmask | 3
PM = 0x1000bc00             # X Y packed-ARGB Z Wb S0 T0
LAYOUT = ("@xport layout serial=7 paramIndex=0x2f paramMask=0x%08x cullStripHdr=0x%08x "
          "vertexBytes=28" % (PM, BASE))


def fb(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


# the scene: (x, y, r, g, b, a) - whole colour values, so the packed word is unambiguous
STRIP = [(10, 10, 10, 20, 30, 255), (10, 50, 11, 21, 31, 255), (50, 10, 12, 22, 32, 255),
         (50, 50, 13, 23, 33, 255), (90, 10, 14, 24, 34, 255), (90, 50, 15, 25, 35, 255)]
FAN = [(300, 300, 40, 50, 60, 200), (360, 300, 41, 51, 61, 201), (340, 340, 42, 52, 62, 202),
       (300, 360, 43, 53, 63, 203), (260, 340, 44, 54, 64, 204)]
TRIS = [(100, 200, 70, 80, 90, 255), (140, 200, 71, 81, 91, 255), (100, 240, 72, 82, 92, 255),
        (200, 200, 73, 83, 93, 128), (240, 200, 74, 84, 94, 128), (200, 240, 75, 85, 95, 128)]
LINE = [(5, 400, 1, 2, 3, 255), (600, 400, 4, 5, 6, 255)]


def gv(v):
    """a g2rec '.v' line: GrVertex's 15 floats (x y z r g b ooz a oow s0 t0 w0 s1 t1 w1)"""
    x, y, r, g, b, a = v
    f = [x, y, 0.0, r, g, b, 32767.5, a, 1.0, x / 64.0, y / 64.0, 1.0, 0.0, 0.0, 0.0]
    return ".v " + " ".join("%x" % fb(t) for t in f)


def pv(v):
    """the packet words of a vertex in layout 0x2f: X Y ARGB Z(ooz) Wb(oow) S0 T0"""
    x, y, r, g, b, a = v
    return "@pv " + " ".join("%08x" % w for w in (fb(x), fb(y), a << 24 | r << 16 | g << 8 | b,
                                                   fb(32767.5), fb(1.0), fb(x / 64.0), fb(y / 64.0)))


def pkt(hdr, verts):
    k = (hdr >> 6) & 15
    head = ("@pkt3 hdr=0x%08x cmd=%s k=%d words=7 pmask=0x%08x pc=1 fan=%d cull=%d neg=%d nopp=%d"
            % (hdr, ("tris", "start", "cont")[(hdr >> 3) & 7], k, hdr & pd.PMASK, hdr >> 22 & 1,
               hdr >> 23 & 1, hdr >> 24 & 1, hdr >> 25 & 1))
    return [head] + [pv(v) for v in verts]


def draw_tri(*vs):
    return ["grDrawTriangle v v v"] + [gv(v) for v in vs]


def draw_poly(vs):
    return ["grDrawPolygonVertexList %d vn" % len(vs)] + [gv(v) for v in vs]


def head():
    return ["# g2rec 1 session=1 pid=7 tick=100 qpf=0000000000989680",
            "# log Z:\\w\\g2rec.log max=268435456 frames=2 outside=state dump=0 flush=1",
            "grGlideInit", "grSstWinOpen h:00030056 7 0 0 0 2 1", "grDepthBufferMode 1",
            LAYOUT, "@swap 1 interval=1 tick=1 qpc=00000425ded6f761 qpcx=00000425ded6f762 cw=007f calls=3",
            "@window 2", "grTexSource 0 a:8000 1 p:00cde028",
            "grTexDownloadMipMapLevelPartial 1 a:28000 1 1 3 10 0x3 p:00ccdb88 0 14",
            ".md5 0dfcd7a3cbeaa5dd1bd21ce49b836154 n=3840 lod=1 128x128x2 rows=0-14"]


def tail(n=2):
    return ["grBufferSwap 1", "@swap %d interval=1 tick=2 qpc=00000425ded6f861 qpcx=00000425ded6f862 "
            "cw=007f calls=40" % n, "@window-end %d" % n, "grSstWinClose", "grGlideShutdown",
            "@end at=grGlideShutdown frame=3 calls=50 lines=60 capped=0 popbad=0",
            "@count grDrawTriangle 5"]


S = STRIP


def b_frame():
    """step B: the strip's triangles 0, 1 and 3 in GL's winding (2 culled), the fan as a
    polygon, the two triangles, a line, a state call"""
    return (draw_tri(S[0], S[1], S[2]) + draw_tri(S[2], S[1], S[3]) + draw_tri(S[4], S[3], S[5]) +
            ["grAlphaBlendFunction 4 0 4 0"] + draw_poly(FAN) +
            draw_tri(*TRIS[0:3]) + draw_tri(*TRIS[3:6]) +
            ["grDrawLine v v", gv(LINE[0]), gv(LINE[1])])


def c_frame(restart_hdr=0x1300bccb, fan_hdr=0x1240bd4b, tris=None, extra=()):
    """step C: a strip start of 4 (triangles 0, 1), a start of 3 at triangle 3 (odd: the sign
    bit flipped), a fan start of 5, a BDDBDD packet of 6 - each drained at the next call"""
    t = TRIS if tris is None else tris
    return (pkt(0x1200bd0b, S[0:4]) + pkt(restart_hdr, S[3:6]) + ["grAlphaBlendFunction 4 0 4 0"] +
            pkt(fan_hdr, FAN) + pkt(0x1200bc03 | len(t) << 6, t) + list(extra) +
            ["grDrawLine v v", gv(LINE[0]), gv(LINE[1])])


def write(tmp_path, name, lines):
    p = tmp_path / name
    p.write_bytes(("\r\n".join(lines) + "\r\n").encode())       # g2rec writes CRLF
    return str(p)


def rgb_mask(seq):
    """the paramMask the oracle answers for RGB alone: 0x10000400 packed, 0x00000400 unpacked"""
    r = subprocess.run([seq], input="state paramIndex=0x01 cull=disable\n", capture_output=True,
                       text=True, timeout=60)
    for line in r.stdout.splitlines():
        if line.startswith("layout ") and "paramMask=0x" in line:
            return line.split("paramMask=0x", 1)[1][:8]
    return None


@pytest.fixture(scope="module")
def oracle(tmp_path_factory):
    seq = os.environ.get("PKTREF_SEQ")
    if seq:
        got = rgb_mask(seq)
        if got != "10000400":
            pytest.fail("PKTREF_SEQ=%s answers paramMask 0x%s for RGB, not the packed 0x10000400 "
                        "these frames are in" % (seq, got))
        return seq
    if not os.path.isfile(os.path.join(FORK, PKTREF)):
        pytest.skip("!!! step B NOT turned into packet words: no fork checkout with the packet "
                    "oracle at %s (PKTREF_FORK, or PKTREF_SEQ=<a built fork_pktref_seq>)" % FORK)
    out = str(tmp_path_factory.mktemp("pktref"))
    b = subprocess.run(["sh", BUILD, FORK, "packed", out], capture_output=True, text=True, timeout=600)
    seq = os.path.join(out, "fork_pktref_seq")
    if b.returncode != 0 or not os.path.isfile(seq) or "colour=packed" not in b.stdout:
        pytest.fail("the fork's packet oracle did not build packed: %s" % (b.stdout + b.stderr)[-2000:])
    return seq


def tris(tmp_path, oracle, b_lines, c_lines, *extra):
    b = write(tmp_path, "b.log", b_lines)
    c = write(tmp_path, "c.log", c_lines)
    j = str(tmp_path / "out.json")
    r = subprocess.run([sys.executable, TOOL, "tris", b, c, "--oracle", oracle, "--json", j] + list(extra),
                       capture_output=True, text=True, timeout=120)
    res = json.load(open(j)) if os.path.exists(j) else None
    if os.path.exists(j):
        os.remove(j)
    return r, res


def frame(lines):
    return head() + lines + tail()


# ---------------------------------------------------------------------------------------------
# tris, through the oracle

def test_the_same_frame_as_calls_and_as_packets_is_same(tmp_path, oracle):
    r, res = tris(tmp_path, oracle, frame(b_frame()), frame(c_frame()))
    assert r.returncode == 0 and res["verdict"] == "SAME", r.stdout + r.stderr
    sb, sc = res["stats"]["b"], res["stats"]["c"]
    # 3 strip triangles, 3 fan triangles, 2 independent ones, on each side
    assert sb["triangles"] == sc["triangles"] == 8
    assert sb["draws"] == 6 and sb["glide_culled"] == 0 and sc["packets"] == 4 and sc["draws"] == 0
    # the calls compared: the texture source, the download (its hash left out), the blend, the
    # line with its vertices, the swap
    assert sb["calls"] == sc["calls"] == 5
    assert res["frames"] == 1 and res["per_frame"][0]["frame"] == 2


def test_one_word_differs(tmp_path, oracle):
    c = c_frame()
    i = c.index(pv(FAN[2]))
    c[i] = c[i].replace("%02x%02x%02x%02x" % (202, 42, 52, 62), "%02x%02x%02x%02x" % (202, 42, 52, 63))
    r, res = tris(tmp_path, oracle, frame(b_frame()), frame(c))
    assert r.returncode == 1 and res["verdict"] == "DIFFERS", r.stdout
    f = res["first_difference"]
    # items: source, download, strip x3, blend, then the fan's first triangle (0, 1, 2)
    assert f["frame"] == 2 and f["item"] == 6 and "ca2a343f" in f["c"] and "ca2a343e" in f["b"]
    assert "DIFFERS" in r.stdout and "first difference" in r.stdout


def test_the_odd_restart_without_the_sign_flip_is_a_winding_difference(tmp_path, oracle):
    c = frame(c_frame(restart_hdr=0x1200bccb))
    r, res = tris(tmp_path, oracle, frame(b_frame()), c)
    assert res["verdict"] == "DIFFERS" and res["first_difference"]["item"] == 4, r.stdout
    r, res = tris(tmp_path, oracle, frame(b_frame()), c, "--ignore-winding")
    assert res["verdict"] == "SAME", r.stdout


def test_a_fan_sent_as_a_strip_differs(tmp_path, oracle):
    # the first triangle of both is (0 1 2); the strip's second is (2 1 3), the fan's (0 2 3)
    r, res = tris(tmp_path, oracle, frame(b_frame()), frame(c_frame(fan_hdr=0x1200bd4b)))
    assert res["verdict"] == "DIFFERS" and res["first_difference"]["item"] == 7, r.stdout


def test_a_missing_packet_differs(tmp_path, oracle):
    c = c_frame()
    start = c.index(pkt(0x1200bd83, TRIS)[0])
    del c[start:start + 7]
    r, res = tris(tmp_path, oracle, frame(b_frame()), frame(c))
    assert res["verdict"] == "DIFFERS" and res["stats"]["c"]["triangles"] == 6, r.stdout


def test_zero_area_triangles_draw_nothing_on_either_side(tmp_path, oracle):
    flat = [(400, 100, 1, 1, 1, 255), (420, 100, 2, 2, 2, 255), (440, 100, 3, 3, 3, 255)]
    # C carries one in its BDDBDD packet; B hands one to grDrawTriangle, whose setup drops it
    b = b_frame()
    b[b.index("grDrawLine v v"):b.index("grDrawLine v v")] = draw_tri(*flat)
    r, res = tris(tmp_path, oracle, frame(b), frame(c_frame(tris=TRIS + flat)))
    assert res["verdict"] == "SAME", r.stdout
    assert res["stats"]["c"]["zero_area"] == 1 and res["stats"]["b"]["glide_culled"] == 1
    assert res["stats"]["b"]["zero_area"] == 0     # the oracle wrote no word for it


def test_a_continuation_after_a_glide_call_is_an_error(tmp_path, oracle):
    extra = pkt(0x1200bc53, [S[0]])                 # command 2, k=1, after the tris packet
    c = c_frame(extra=["grColorMask 1 0"] + extra)
    b = b_frame()
    b[b.index("grDrawLine v v"):b.index("grDrawLine v v")] = ["grColorMask 1 0"]
    r, res = tris(tmp_path, oracle, frame(b), frame(c))
    assert res["verdict"] == "DIFFERS" and "continuation" in res["first_difference"]["c"], r.stdout
    assert res["stats"]["c"]["errors"] == 1


def test_an_alarm_line_is_a_difference_unless_allowed(tmp_path, oracle):
    c = frame(c_frame(extra=["!!! XPORT hole: word 3 of a 22-word packet was never written"]))
    r, res = tris(tmp_path, oracle, frame(b_frame()), c)
    assert res["verdict"] == "DIFFERS" and res["alarms"], r.stdout
    r, res = tris(tmp_path, oracle, frame(b_frame()), c, "--allow-alarms")
    assert res["verdict"] == "SAME", r.stdout


def test_a_state_call_differs_unless_triangles_only(tmp_path, oracle):
    c = [ln.replace("grAlphaBlendFunction 4 0 4 0", "grAlphaBlendFunction 4 0 4 1") for ln in c_frame()]
    r, res = tris(tmp_path, oracle, frame(b_frame()), frame(c))
    assert res["verdict"] == "DIFFERS" and "grAlphaBlendFunction 4 0 4 1" in res["first_difference"]["c"]
    r, res = tris(tmp_path, oracle, frame(b_frame()), frame(c), "--triangles-only")
    assert res["verdict"] == "SAME", r.stdout


def test_pointers_handles_and_texel_hashes_are_not_compared(tmp_path, oracle):
    c = [ln.replace("p:00cde028", "p:11111111").replace("h:00030056", "h:22222222")
         .replace("0dfcd7a3cbeaa5dd1bd21ce49b836154", "0" * 32) for ln in frame(c_frame())]
    r, res = tris(tmp_path, oracle, frame(b_frame()), c)
    assert res["verdict"] == "SAME", r.stdout
    # but a line's vertex is
    c2 = frame(c_frame())
    c2[c2.index(gv(LINE[1]))] = gv((600, 401, 4, 5, 6, 255))
    r, res = tris(tmp_path, oracle, frame(b_frame()), c2)
    assert res["verdict"] == "DIFFERS" and "grDrawLine" in res["first_difference"]["c"]


def test_frames_that_do_not_match_are_incomplete(tmp_path, oracle):
    c = head() + c_frame() + tail(3)            # C's window frame is 3 where B's is 2
    c[c.index("@swap 1 interval=1 tick=1 qpc=00000425ded6f761 qpcx=00000425ded6f762 cw=007f calls=3") + 1:
      c.index("@window 2")] = []
    c = [ln.replace("@window 2", "@swap 2 interval=1 tick=1 qpc=0 qpcx=0 cw=007f calls=1\r\n@window 3".replace("\r\n", "\n"))
         for ln in c]
    c = "\n".join(c).split("\n")
    r, res = tris(tmp_path, oracle, frame(b_frame()), c)
    assert r.returncode == 3 and res["verdict"] == "INCOMPLETE", r.stdout
    assert any("the frames differ" in i for i in res["incomplete"])


def test_the_oracles_layout_must_be_g2recs(tmp_path, oracle):
    # a layout line whose paramMask is not what paramIndex 0x2f gives: the draw is an ERROR
    bad = [ln.replace("paramMask=0x1000bc00", "paramMask=0x1000bd00") for ln in frame(b_frame())]
    r, res = tris(tmp_path, oracle, bad, frame(c_frame()))
    assert res["verdict"] in ("DIFFERS", "INCOMPLETE") and res["stats"]["b"]["errors"] == 6, r.stdout


def test_no_oracle_says_so(tmp_path):
    b = write(tmp_path, "b.log", frame(b_frame()))
    c = write(tmp_path, "c.log", frame(c_frame()))
    r = subprocess.run([sys.executable, TOOL, "tris", b, c, "--oracle", str(tmp_path / "none")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 2 and "no oracle" in r.stderr


# ---------------------------------------------------------------------------------------------
# re-triangulated regions, differing regions, --frames

# a convex hexagon, counter-clockwise in window coordinates (every turn positive)
HEX = [(200, 100, 1, 2, 3, 255), (260, 120, 4, 5, 6, 255), (280, 180, 7, 8, 9, 255),
       (240, 230, 10, 11, 12, 255), (180, 210, 13, 14, 15, 255), (170, 150, 16, 17, 18, 255)]
FAN3 = 0x1240bccb             # BASE | FAN | k=3 | command 1 (a fan start)


def h(i):
    return HEX[i % 6]


def region_c(words=None):
    """step C's fallback in the middle of the hexagon: the fan from GL's vertex 0 (here HEX[2])
    sent as one packet, then vertex 0 and the rest through Glide as a polygon - which Glide
    fans from its first vertex"""
    poly = [h(2), h(4), h(5), h(0), h(1)]
    if words is not None:
        poly[2] = words
    return pkt(FAN3, [h(2), h(3), h(4)]) + draw_poly(poly)


def after():
    return ["grDrawLine v v", gv(LINE[0]), gv(LINE[1])]


def test_a_re_triangulated_polygon_is_same_and_counted(tmp_path, oracle):
    b = frame(draw_poly(HEX) + after())                 # step B: the whole polygon, from HEX[0]
    r, res = tris(tmp_path, oracle, b, frame(region_c() + after()))
    assert res["verdict"] == "SAME" and r.returncode == 0, r.stdout
    assert res["retriangulated"] == 1 and res["first_retriangulated"]["triangles_b"] == 4
    assert res["first_retriangulated"]["triangles_c"] == 4 and "re-triangulated regions: 1" in r.stdout
    r, res = tris(tmp_path, oracle, b, frame(region_c() + after()), "--exact")
    assert res["verdict"] == "DIFFERS" and res["differing_regions"][0]["retriangulation"], r.stdout


def test_a_re_triangulated_polygon_with_one_word_changed_differs(tmp_path, oracle):
    b = frame(draw_poly(HEX) + after())
    moved = (171, 150, 16, 17, 18, 255)                 # HEX[5] one pixel right, in C only
    r, res = tris(tmp_path, oracle, b, frame(region_c(moved) + after()))
    assert res["verdict"] == "DIFFERS" and res["retriangulated"] == 0, r.stdout
    assert len(res["differing_regions"]) == 1


def test_the_same_outline_all_in_packets_is_not_a_fallback(tmp_path, oracle):
    # a different fan of the same hexagon, but no Glide draw after it: not step C's fallback
    c = pkt(0x1240bd8b, [h(2), h(3), h(4), h(5), h(0), h(1)]) + after()       # a fan start, k=6
    r, res = tris(tmp_path, oracle, frame(draw_poly(HEX) + after()), frame(c))
    assert res["verdict"] == "DIFFERS" and res["retriangulated"] == 0, r.stdout
    assert res["stats"]["c"]["errors"] == 0 and res["stats"]["c"]["triangles"] == 4


def test_one_boundary_with_mixed_orientation_is_not_the_same_coverage(tmp_path, oracle):
    # B draws A B C; C draws D A B, D B C (a fan from D) and D C A, with D outside the triangle:
    # the signed boundaries are equal (A-B, B-C, C-A) but D A B turns the other way, so C
    # covers the triangle and the sliver D A B twice more - it must not be accepted
    A, B_, C_, D = ((100, 100, 1, 1, 1, 255), (200, 100, 2, 2, 2, 255), (150, 200, 3, 3, 3, 255),
                    (150, 50, 4, 4, 4, 255))
    c = pkt(0x1240bd0b, [D, A, B_, C_]) + draw_tri(D, C_, A) + after()
    r, res = tris(tmp_path, oracle, frame(draw_tri(A, B_, C_) + after()), frame(c))
    assert res["verdict"] == "DIFFERS" and res["retriangulated"] == 0, r.stdout


def test_every_differing_region_is_listed(tmp_path, oracle):
    # the scene twice; the strip's vertex 1 moved in the first copy, a triangle's vertex in the
    # second: two regions, with 16 equal items between them (8 bring the lists back in step)
    c1, c2 = c_frame(), c_frame()
    c1[c1.index(pv(S[1]))] = pv((10, 51, 11, 21, 31, 255))
    c2[c2.index(pv(TRIS[4]))] = pv((241, 200, 74, 84, 94, 128))
    r, res = tris(tmp_path, oracle, frame(b_frame() + b_frame()), frame(c1 + c2))
    assert res["verdict"] == "DIFFERS" and len(res["differing_regions"]) == 2, r.stdout
    d0, d1 = res["differing_regions"]
    assert (d0["item_b"], d0["items_b"], d0["item_c"], d0["items_c"]) == (2, 2, 2, 2)
    assert (d1["item_b"], d1["items_b"]) == (20, 1)
    assert "differing regions: 2" in r.stdout and res["per_frame"][0]["differing_regions"] == 2


def test_a_differing_polygon_that_is_not_convex_is_named(tmp_path, oracle):
    # a dart, its turn at (200, 140) the other way. Step B fans it from its first vertex (both
    # triangles turn left); a fan from vertex 1 has (1 2 3) turning right, which mglx's software
    # cull drops, so step C sends (1 3 0) alone - what Quake II's clipped slivers do
    dart = [(100, 100, 1, 1, 1, 255), (300, 100, 2, 2, 2, 255), (200, 140, 3, 3, 3, 255),
            (200, 300, 4, 4, 4, 255)]
    c = pkt(0x1240bccb, [dart[1], dart[3], dart[0]]) + after()
    r, res = tris(tmp_path, oracle, frame(draw_poly(dart) + after()), frame(c))
    assert res["verdict"] == "DIFFERS", r.stdout
    bp = res["differing_regions"][0]["b_polygon"]
    assert bp and not bp["convex"] and bp["vertices"] == 4 and "not convex on screen" in r.stdout
    assert [(o["x"], o["y"]) for o in bp["other_way"]] == [(200.0, 140.0)]


def two_frames(f2, f3):
    """a log whose window holds frames 2 and 3"""
    swap2 = "@swap 2 interval=1 tick=2 qpc=00000425ded6f861 qpcx=00000425ded6f862 cw=007f calls=40"
    t = tail(3)
    return head() + f2 + ["grBufferSwap 1", swap2] + f3 + t


def test_frames_picks_the_frames_compared(tmp_path, oracle):
    b = frame(b_frame())                                # B's window: frame 2
    c = two_frames(c_frame(), c_frame())                # C's window: frames 2 and 3
    r, res = tris(tmp_path, oracle, b, c)
    assert res["verdict"] == "INCOMPLETE" and r.returncode == 3, r.stdout
    r, res = tris(tmp_path, oracle, b, c, "--frames", "2")
    assert res["verdict"] == "SAME" and res["frames"] == 1, r.stdout
    r, res = tris(tmp_path, oracle, b, c, "--frames", "2-3")
    assert res["verdict"] == "INCOMPLETE", r.stdout
    r, res = tris(tmp_path, oracle, b, c, "--frames", "2,x")
    assert r.returncode == 2 and "not a frame list" in r.stderr


def test_the_frame_list_reads_as_g2recs():
    assert pd.parse_frame_list("300-303,400, 500-501") == {300, 301, 302, 303, 400, 500, 501}
    for bad in ("", "3-1", "a", "1-2-3"):
        with pytest.raises(pd.PktDiffError):
            pd.parse_frame_list(bad)


# ---------------------------------------------------------------------------------------------
# the unroller, with no oracle

def X(x, y):
    return (fb(x), fb(y))


def unroll(packets, base=BASE, ignore_winding=False):
    items, st = [], pd.Stats()
    u = pd.Unroller(items, st, ignore_winding)
    for hdr, verts in packets:
        u.packet(hdr, base, verts, 1)
    return [t[0] for t in items], st


def tri(*vs):
    return ("T", PM & 0, pd.canon(tuple(vs), False))


def test_a_strip_unrolls_in_gls_winding():
    v = [X(0, 0), X(0, 10), X(10, 0), X(10, 10), X(20, 0)]
    items, st = unroll([(0x0200014b & ~0x3c00 | 0x0000000b, v)], base=0x02000003)
    # strip of 5 in layout 0 (X Y): (0 1 2), (2 1 3), (2 3 4)
    want = [("T", 0, pd.canon((v[0], v[1], v[2]), False)), ("T", 0, pd.canon((v[2], v[1], v[3]), False)),
            ("T", 0, pd.canon((v[2], v[3], v[4]), False))]
    assert items == want and st.triangles == 3


def test_a_flipped_start_and_its_continuation_keep_gls_parity():
    v = [X(0, 0), X(0, 10), X(10, 0), X(10, 10), X(20, 0)]
    start = 0x02000003 | 3 << 6 | 1 << 3 | pd.NEG          # an odd start: (1 0 2) first
    cont = 0x02000003 | 2 << 6 | 2 << 3 | pd.NEG
    items, _ = unroll([(start, v[:3]), (cont, v[3:])], base=0x02000003)
    assert items == [("T", 0, pd.canon((v[1], v[0], v[2]), False)),
                     ("T", 0, pd.canon((v[1], v[2], v[3]), False)),
                     ("T", 0, pd.canon((v[3], v[2], v[4]), False))]


def test_a_fan_and_its_continuation():
    v = [X(0, 0), X(10, 0), X(10, 10), X(0, 10), X(-10, 5)]
    start = 0x02000003 | pd.FAN | 3 << 6 | 1 << 3
    cont = 0x02000003 | pd.FAN | 2 << 6 | 2 << 3
    items, _ = unroll([(start, v[:3]), (cont, v[3:])], base=0x02000003)
    assert items == [("T", 0, pd.canon((v[0], v[1], v[2]), False)),
                     ("T", 0, pd.canon((v[0], v[2], v[3]), False)),
                     ("T", 0, pd.canon((v[0], v[3], v[4]), False))]


def test_the_cull_bit_culls_as_the_setup_unit_would():
    ccw = [X(10, 30), X(20, 10), X(30, 20)]           # area (x1-x0)(y2-y0)-(x2-x0)(y1-y0) = +300
    cw = [X(30, 20), X(20, 10), X(10, 30)]            # -300
    neg = 0x00000003 | pd.CULL | pd.NEG | 3 << 6       # BDDBDD, cull negative
    pos = 0x00000003 | pd.CULL | 3 << 6
    for hdr, keep in ((neg, ccw), (pos, cw)):
        items, st = unroll([(hdr, ccw), (hdr, cw)], base=hdr & ~(15 << 6))
        assert items == [("T", 0, pd.canon(tuple(keep), False))] and st.hw_culled == 1
    # a strip with ping-pong: the odd triangle's sign is negated before the test
    v = [X(0, 0), X(10, 0), X(0, 10), X(10, 10)]       # (0 1 2): +100; (1 2 3) as sent: -100
    strip = 0x00000003 | pd.CULL | pd.NEG | 4 << 6 | 1 << 3
    items, st = unroll([(strip, v)], base=0x00000003 | pd.CULL | pd.NEG)
    assert st.hw_culled == 0 and len(items) == 2
    items, st = unroll([(strip | pd.NOPP, v)], base=0x00000003 | pd.CULL | pd.NEG | pd.NOPP)
    assert st.hw_culled == 1 and len(items) == 1


def test_a_zero_area_triangle_is_counted_not_listed():
    items, st = unroll([(0x02000003 | 3 << 6, [X(0, 0), X(1, 1), X(2, 2)])], base=0x02000003)
    assert items == [] and st.zero_area == 1
    # exactly: a sliver far below float precision of its coordinates still has area
    items, st = unroll([(0x02000003 | 3 << 6, [X(0, 0), X(1e-20, 0), X(0, 1e-20)])], base=0x02000003)
    assert len(items) == 1 and st.zero_area == 0
    assert pd.area2(X(1e30, 1e30), X(1e30 + 2 ** 76, 1e30), X(1e30, 1e30 + 2 ** 76)) > 0


def test_the_vertex_words_follow_the_mask():
    assert pd.vwords(0) == 2 and pd.vwords(0x1000bc00) == 7 and pd.vwords(0x0002b800) == 9
    assert pd.vwords(0x1003fc00) == 11 and pd.vwords(0x00000c00) == 6 and pd.vwords(0x10000c00) == 3


# ---------------------------------------------------------------------------------------------
# stream

def stream(tmp_path, a, b, *extra):
    p1, p2 = write(tmp_path, "1.log", a), write(tmp_path, "2.log", b)
    return subprocess.run([sys.executable, TOOL, "stream", p1, p2] + list(extra), capture_output=True,
                          text=True, timeout=60)


def test_stream_compares_the_packet_lines_only(tmp_path):
    a = frame(c_frame())
    b = [ln.replace("p:00cde028", "p:99999999").replace("tick=1 ", "tick=5 ") for ln in a]
    r = stream(tmp_path, a, b)
    assert r.returncode == 0 and "VERDICT SAME" in r.stdout and "(4 packets)" in r.stdout, r.stdout
    c = list(a)
    c[c.index(pv(TRIS[4]))] = pv((240, 200, 74, 84, 94, 129))
    r = stream(tmp_path, a, c)
    assert r.returncode == 1 and "VERDICT DIFFERS" in r.stdout and "@pv" in r.stdout, r.stdout
    r = stream(tmp_path, frame(b_frame()), frame(b_frame()))
    assert r.returncode == 3 and "VERDICT INCOMPLETE" in r.stdout


def test_stream_from_frame_leaves_the_earlier_frames_out(tmp_path):
    # two runs that differ only in frame 2 (as Quake II's console frames do)
    f2b = [ln.replace(pv(FAN[1]), pv((361, 300, 41, 51, 61, 201))) for ln in c_frame()]
    a, b = two_frames(c_frame(), c_frame()), two_frames(f2b, c_frame())
    r = stream(tmp_path, a, b, "--json", str(tmp_path / "s.json"))
    res = json.load(open(tmp_path / "s.json"))
    assert r.returncode == 1 and res["differing_frames"] == [[1, 2]], r.stdout
    assert res["first_difference"]["frame1"] == [1, 2] and "frames that differ: 1 (1:2)" in r.stdout
    r = stream(tmp_path, a, b, "--from-frame", "3", "--json", str(tmp_path / "s.json"))
    res = json.load(open(tmp_path / "s.json"))
    assert r.returncode == 0 and res["verdict"] == "SAME" and res["frames"] == [1, 1], r.stdout
    assert res["packets"] == [4, 4] and "from frame 3" in r.stdout
    # a difference in frame 3 is still found
    c = two_frames(c_frame(), f2b)
    r = stream(tmp_path, a, c, "--from-frame", "3")
    assert r.returncode == 1 and "frames that differ: 1 (1:3)" in r.stdout, r.stdout
    r = stream(tmp_path, a, b, "--from-frame", "0")
    assert r.returncode == 2


def test_not_a_g2rec_log(tmp_path):
    p = tmp_path / "x.log"
    p.write_text("hello\n")
    r = subprocess.run([sys.executable, TOOL, "stream", str(p), str(p)], capture_output=True, text=True)
    assert r.returncode == 2 and "not a g2rec log" in r.stderr
