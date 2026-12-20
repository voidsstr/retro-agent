"""TRILIST: a GR_TRIANGLES list goes to the Voodoo 4/5 five triangles to a packet (clean-room lane).

Fork voidsstr/retro3dfx-glide, branch retro3dfx-094g-trilist (off retro3dfx-094g cc72588, the
Glide .124 runs as system32's glide3x.dll, d2c099dc), 2026-12-20.

3dfx's grDrawVertexArray / grDrawVertexArrayContiguous send a GR_TRIANGLES list one
grDrawTriangle at a time: a thread-local GC lookup, a dispatch through the triangle setup proc,
a state check, a FIFO check and a 3-vertex packet for every triangle. On the V5 6000 that was
about a sixth of an RtCW frame (2026-12-19 profile, vcr-kmd/evidence/perf_1219/cull/README.md).
gxdraw.c's _grDrawTriangleList does the same cull test per triangle and writes the survivors
exactly as the C triangle setup (internal_trisetup) writes them, up to five to a packet, under the
setup's own packet header with the vertex count raised. FX_GLIDE_TRILIST=0 switches it off.

What these tests pin, because a mistake in any of them is silent on the screen until it is not:
* the change is ADDITIVE and GATED: deleting its marked lines and its `#if GLIDE_TRILIST` blocks
  gives cc72588's files back byte for byte;
* the list's cull test is _grTriCull's arithmetic, as text (one decision for both paths);
* the packet: the header TRI_STRIP_BEGIN(kSetupStrip, 3, ..., SSTCP_PKT3_BDDBDD) builds for
  internal_trisetup - cullStripHdr, so the chip's cull bit is what the setup sends; NOT
  triPacketHdr, which clears it, so the first draft's header differed from the deployed build's
  whenever culling was on (found in review 2026-12-20) - with the vertex count in [9:6]; the FIFO
  room checked for the whole packet; nothing written when the context is lost; the vertex words
  in the setup's order;
* both call sites fall back to 3dfx's loop for clip coordinates, and the AA path is untouched;
* the asm build cannot reach it (GLIDE_TRILIST needs the C triangle setup);
* FX_GLIDE_TRILIST: only the value "0" switches it off.

The fork is read from git objects (`git show retro3dfx-094g-trilist:<file>`, or the same branch
under origin/) in a retro3dfx-glide clone, so no checkout is needed; with no such clone or branch
the tests SKIP loudly.
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
# the GitHub branch, then a clone that only fetched it, then the name it was written under
BRANCHES = ("retro3dfx-094g-trilist", "origin/retro3dfx-094g-trilist", "retro3dfx-094g-batch")
BASE = "cc72588"
SRC = "glide3x/h5/glide3/src"
FILES = ("fxglide.h", "gxdraw.c", "distrip.c", "gpci.c")
GIT = shutil.which("git")
CC = shutil.which("gcc") or shutil.which("cc")


def _clone():
    if GIT is None:
        return None, BRANCHES[0]
    for p in (CR, MAIN_CR):
        for name in ("retro3dfx-glide", "retro3dfx-glide-batch"):
            c = p / "build" / name
            if not (c / ".git").exists():
                continue
            for ref in BRANCHES:
                ok = subprocess.run([GIT, "-C", str(c), "rev-parse", "--verify", "-q", ref + "^{commit}"],
                                    capture_output=True, text=True)
                if ok.returncode == 0:
                    return c, ref
    return None, BRANCHES[0]


CLONE, BRANCH = _clone()


def show(commit, rel):
    if CLONE is None:
        pytest.skip(f"no retro3dfx-glide clone with branch {BRANCH} - TRILIST NOT checked")
    r = subprocess.run([GIT, "-C", str(CLONE), "show", f"{commit}:{rel}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"git show {commit}:{rel} failed in {CLONE} - NOT checked")
    return r.stdout.decode("latin-1")


def branch(name):
    return show(BRANCH, f"{SRC}/{name}")


def strip_trilist(text):
    """the text without TRILIST: lines carrying its marker, and #if GLIDE_TRILIST ...
    #endif /* GLIDE_TRILIST */ blocks with the one blank line that separates each from the
    code after it"""
    out, depth, after_block = [], 0, False
    for line in text.split("\n"):
        if depth == 0 and re.match(r"#if GLIDE_TRILIST\b", line):
            depth = 1
            continue
        if depth:
            if re.match(r"#\s*if", line):
                depth += 1
            elif re.match(r"#\s*endif", line):
                depth -= 1
                after_block = depth == 0
            continue
        if after_block:
            after_block = False
            if not line.strip():
                continue
        if "[retro3dfx TRILIST]" in line:
            continue
        out.append(line)
    return "\n".join(out)


def body(text, start):
    """a C function's text from `start` to its closing brace at column 0"""
    i = text.index(start)
    j = text.index("\n}", i)
    return text[i:j + 2]


def squash(s):
    return re.sub(r"\s+", " ", s).strip()


def test_trilist_is_additive_and_gated():
    for name in FILES:
        new, old = branch(name), show(BASE, f"{SRC}/{name}")
        assert new != old, f"{name}: TRILIST changed nothing here"
        assert strip_trilist(new) == old, f"{name}: TRILIST changed a line it does not mark"


def test_trilist_needs_the_c_triangle_setup():
    h = branch("fxglide.h")
    m = re.search(r"#if (.*?) /\* \[retro3dfx TRILIST\] \*/\n#define GLIDE_TRILIST 1", h)
    assert m, "the GLIDE_TRILIST gate moved"
    gate = m.group(1)
    for need in ("GLIDE_USE_C_TRISETUP", "GLIDE_HW_TRI_SETUP", "GLIDE_PACKET3_TRI_SETUP",
                 "!defined(FAST_C_CLIP)"):
        assert need in gate, (need, gate)
    assert "#define GLIDE_TRILIST 0" in h
    # USE_X86=1 (the asm build) is what turns GLIDE_USE_C_TRISETUP off
    mk = show(BRANCH, f"{SRC}/Makefile.mingw")
    blk = mk.split("ifeq ($(USE_X86),1)", 2)
    assert "-DGLIDE_USE_C_TRISETUP" in blk[1].split("else", 1)[1].split("endif", 1)[0]


def test_the_list_cull_test_is_grtricull_s_arithmetic():
    g = branch("gxdraw.c")
    old = body(g, "static FxI32\n_grTriCull(const void* a, const void* b, const void* c)")
    new = body(g, "static __inline FxI32\n_grTriCullTest(const GrGC* gc, const void* a, const void* b, const void* c)")
    # 3dfx's _grTriCull is untouched
    assert old == body(show(BASE, f"{SRC}/gxdraw.c"),
                       "static FxI32\n_grTriCull(const void* a, const void* b, const void* c)")

    def arith(fn):
        a = fn.index("const FxI32")
        b = fn.index("return 1;")
        t = fn[a:b]
        t = re.sub(r"GDBG_INFO\(291,.*?\);", "", t, flags=re.S)
        return squash(t)
    assert arith(old) == arith(new)
    # the list path decides with it, and only where culling is on
    lst = body(g, "void FX_CSTYLE\n_grDrawTriangleList(")
    assert "if (cullP && (_grTriCullTest(gc, a, b, c) <= 0)) continue;" in lst
    assert "const FxBool cullP = (gc->state.cull_mode != GR_CULL_DISABLE);" in lst


def test_the_packet_is_grdrawtriangle_s_with_more_vertices():
    g = branch("gxdraw.c")
    lst = body(g, "void FX_CSTYLE\n_grDrawTriangleList(")
    # the header: TRI_STRIP_BEGIN's packetVal without its vertex count, never triPacketHdr
    hdr = squash(lst[lst.index("const FxU32 hdr ="):lst.index(";", lst.index("const FxU32 hdr ="))])
    assert hdr == ("const FxU32 hdr = ((kSetupStrip << SSTCP_PKT3_SMODE_SHIFT) | SSTCP_PKT3_BDDBDD | "
                   "gc->cmdTransportInfo.cullStripHdr)"), hdr
    assert "triPacketHdr" not in lst
    assert "SET_FIFO(*tPackPtr++, hdr | (nv << SSTCP_PKT3_NUMVERTEX_SHIFT));" in lst
    # ... which is what TRI_STRIP_BEGIN builds (fxcmd.h) and what the C setup calls it with
    cmd = show(BRANCH, f"{SRC}/fxcmd.h")
    tsb = cmd[cmd.index("#define TRI_STRIP_BEGIN(__setupMode, __nVertex, __vertexSize, __cmd)"):]
    tsb = squash(re.sub(r"/\*.*?\*/", "", tsb[:tsb.index("SET_FIFO")], flags=re.S)).replace("\\ ", "")
    assert ("const FxU32 packetVal = (((__setupMode) << SSTCP_PKT3_SMODE_SHIFT) | "
            "((__nVertex) << SSTCP_PKT3_NUMVERTEX_SHIFT) | (__cmd) | gc->cmdTransportInfo.cullStripHdr);") in tsb, tsb
    # at most 15 vertices (a packet-3 vertex count is 4 bits), whole triangles only
    assert "const void *v[15];" in lst and "(nv < 15)" in lst
    assert lst.count("v[nv++] =") == 3
    # state first, then the FIFO room for the WHOLE packet, written only with a live context
    assert lst.index("GR_FLUSH_STATE();") < lst.index("GR_SET_EXPECTED_SIZE(nv * vSize, 1);")
    assert "const FxU32 vSize = gc->curVertexSize;" in lst
    assert lst.index("GR_SET_EXPECTED_SIZE(nv * vSize, 1);") < lst.index("if (gc->contextP) {")
    assert lst.index("if (gc->contextP) {") < lst.index("SET_FIFO(*tPackPtr++, hdr")
    # the FIFO bookkeeping TRI_END does
    assert ("gc->cmdTransportInfo.fifoRoom -= ((unsigned long)tPackPtr - "
            "(unsigned long)gc->cmdTransportInfo.fifoPtr);") in lst
    assert "gc->cmdTransportInfo.fifoPtr = tPackPtr;" in lst
    # each vertex: x, y, then the setup's data list up to GR_DLIST_END - internal_trisetup's order
    vtx = lst[lst.index("for (k = 0; k < nv; k++) {"):]
    assert vtx.index("SET_FIFO(*tPackPtr++, vp[0]);") < vtx.index("SET_FIFO(*tPackPtr++, vp[1]);")
    assert "FxU32 dataElem = 0, i = gc->tsuDataList[0];" in vtx
    assert "while (i != GR_DLIST_END) {" in vtx
    assert "i = gc->tsuDataList[++dataElem];" in vtx
    setup = body(g, "static FxI32 \ninternal_trisetup(")
    c_path = setup.split("#else /* !FAST_C_CLIP */", 1)[1]
    assert "TRI_STRIP_BEGIN(kSetupStrip, 3, gc->curVertexSize, SSTCP_PKT3_BDDBDD);" in c_path
    assert "GR_SET_EXPECTED_SIZE(gc->curTriSize, 1);" in c_path
    assert "TRI_SETF(FARRAY(a, 0));" in c_path and "TRI_SETF(FARRAY(a, sizeof(float)));" in c_path
    assert "i = gc->tsuDataList[dataElem];" in c_path
    # the OSD counts every triangle offered, culled or not, as grDrawTriangle does
    assert lst.index("GR_OSD_TRI(gc);") < lst.index("_grTriCullTest(")


def test_both_array_entries_fall_back_for_clip_coordinates_and_keep_the_aa_path():
    d = branch("distrip.c")
    old = show(BASE, f"{SRC}/distrip.c")
    for entry, mode, rest in (("GR_DIENTRY(grDrawVertexArray,", "GR_VTX_PTR_ARRAY", "pointers, 0);"),
                              ("GR_DIENTRY(grDrawVertexArrayContiguous,", "GR_VTX_PTR", "pointers, stride);")):
        fn = d[d.index(entry):]
        fn = fn[:fn.index("#undef FN_NAME")]
        tri = fn[fn.index("case GR_TRIANGLES:"):]
        aa, rest_ = tri.split("    else {", 1)
        assert "_grAADrawTriangles(" in aa and "_grAAVpDrawTriangles(" in aa
        assert "_grDrawTriangleList" not in aa
        call = (f"      if (_grTriList && (gc->state.grCoordinateSpaceArgs.coordinate_space_mode "
                f"== GR_WINDOW_COORDS))\n        _grDrawTriangleList({mode}, Count, {rest}\n      else\n")
        assert call in rest_, entry
        # the fallback is 3dfx's loop, unchanged
        assert rest_.index("_grDrawTriangleList") < rest_.index("while ((int)Count >= 3) {")
        assert "grDrawTriangle(" in rest_.split("while ((int)Count >= 3) {", 1)[1]
    # strip/fan/polygon/points/lines are not touched (the additive test covers it; say why)
    assert d.count("_grDrawTriangleList(") == 2 and old.count("_grDrawTriangleList(") == 0


def test_fx_glide_trilist_only_zero_switches_it_off():
    p = branch("gpci.c")
    m = re.search(r'const char \*trilist = GETENV\("FX_GLIDE_TRILIST"\);\n\s*(_grTriList = .*?;)\n', p)
    assert m, "the FX_GLIDE_TRILIST read moved"
    assert "FxU32 _grTriList = 1;" in p
    if not CC:
        pytest.skip("no host C compiler - the FX_GLIDE_TRILIST parse NOT run")
    expr = m.group(1)
    drv = r"""
#include <stdio.h>
static unsigned _grTriList;
static void parse(const char *trilist) { %s }
int main(void) {
  const char *v[] = {NULL, "0", "1", "00", "", "0 ", "2"};
  int k;
  for (k = 0; k < 7; k++) { _grTriList = 77; parse(v[k]); printf("%%u", _grTriList); }
  printf("\n");
  return 0;
}
""" % expr
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "t.c"
        c.write_text(drv)
        exe = Path(d) / "t"
        r = subprocess.run([CC, "-O1", "-Wall", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout.strip()
    assert out == "1011111"     # unset on; "0" off; anything else on
