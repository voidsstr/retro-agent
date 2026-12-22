"""COPYPLAN: the h5 Glide C triangle setup copies each vertex from a plan (clean-room lane).

Fork voidsstr/retro3dfx-glide, branch retro3dfx-094j-copyplan (off retro3dfx-094i 2b5366c, which
is 0.94g + TLSFAST + ENV-ONCE + TRILIST), 2026-12-21. Switch FX_GLIDE_COPYPLAN, on by default.

Packet-3 triangle setup sends each vertex as x, y and one 32-bit word per entry of
gc->tsuDataList (byte offsets into the vertex, ended by a 0, GR_DLIST_END). 3dfx's C code walks
that list for every float of every vertex: a load of the next offset, the copy and a
data-dependent branch. On the V5 6000 in RtCW at 1024x768x16 the three walks in
internal_trisetup were 58 % of the function's samples, about 9.8 % of the frame
(vcr-kmd/evidence/perf_1219/cull/README.md). COPYPLAN builds a plan where the list is built
(gglide.c _grRebuildDataList -> h5cpBuild, h5copyplan.h) and the C consumers copy from it
(h5cpList): gxdraw.c internal_trisetup, gxdraw.c _grDrawTriangleList (TRILIST) and gstrip.c
_grDrawVertexList in window coordinates. FX_GLIDE_COPYPLAN=0 (read once, gpci.c
_GlideInitEnvironment) leaves every plan H5CP_KIND_NONE, and each consumer then runs 3dfx's loop,
kept verbatim as that branch.

What these tests pin, because a wrong word in the FIFO is a wrong triangle (or a hung chip) and
nothing on the screen points back here:
* the pin tests/native/h5copyplan_pin.h is the fork's header byte for byte, and includes nothing;
* the change is ADDITIVE and GATED: deleting its marked lines and `#if ... [retro3dfx COPYPLAN]`
  blocks gives 2b5366c's files back byte for byte, and no other file changed;
* every tsuDataList walker in the h5 source is either converted or deliberately left, and the
  table below says which and why; a converted one keeps 3dfx's loop, unchanged, as its
  H5CP_KIND_NONE branch;
* the switch is read once, in _GlideInitEnvironment, through h5cpEnvOn: only "0" turns it off;
  the plan is built only in _grRebuildDataList, after the list's terminator is written;
* the plan exists only in the C packet-3 release build (not the asm build, not DEBUG=1, whose
  TRI_ASSERT counts every TRI_SETF), and is the GC's last field, so no other field moves;
* THE FIFO: a host harness compiles the branch's real _grRebuildDataList, internal_trisetup with
  its four _trisetup_Default_win_* wrappers, _grDrawTriangleList (with _grTriCullTest) and
  _grDrawVertexList against host stubs of the Glide macros, and drives them over every list the
  rebuild makes for three ICD/Glide 2 vertex layouts and random ones: the plan's FIFO words, packet
  headers, room requests and fifoPtr/fifoRoom equal those of the same code with the plan off at
  run time (FX_GLIDE_COPYPLAN=0) AND of the code compiled without COPYPLAN at all. It is built
  twice: at -O1 with strict aliasing off, and at -O2 with strict aliasing ON, as the DLL is
  (mingw -O2, no -fno-strict-aliasing); both give the same FIFO, layout for layout.

The fork is read from git objects (`git show retro3dfx-094j-copyplan:<file>`, or the same branch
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
BRANCHES = ("retro3dfx-094j-copyplan", "origin/retro3dfx-094j-copyplan")
BASE = "2b5366c"
SRC = "glide3x/h5/glide3/src"
INC = "glide3x/h5/incsrc"
EDITED = ("fxglide.h", "gglide.c", "gpci.c", "gstrip.c", "gxdraw.c")
NEW = "h5copyplan.h"
MARK = "[retro3dfx COPYPLAN]"
PIN = ROOT / "tests" / "native" / "h5copyplan_pin.h"
NATIVE = ROOT / "tests" / "native" / "test_glide_copyplan.c"
GIT = shutil.which("git")
CC = shutil.which("gcc") or shutil.which("cc")
# clones that may carry the branch (they share the fork's refs when they are worktrees of one)
CLONES = ("retro3dfx-glide-094i", "cand-copyplan/build/retro3dfx-glide", "retro3dfx-glide",
          "retro3dfx-glide-094h", "retro3dfx-glide-envonce")


def _clone():
    if GIT is None:
        return None, BRANCHES[0]
    for p in (CR, MAIN_CR):
        for name in CLONES:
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
        pytest.skip(f"no retro3dfx-glide clone with branch {BRANCH} - COPYPLAN NOT checked")
    r = subprocess.run([GIT, "-C", str(CLONE), "show", f"{commit}:{rel}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"git show {commit}:{rel} failed in {CLONE} - NOT checked")
    return r.stdout.decode("latin-1")


def git(*args):
    if CLONE is None:
        pytest.skip(f"no retro3dfx-glide clone with branch {BRANCH} - COPYPLAN NOT checked")
    r = subprocess.run([GIT, "-C", str(CLONE), *args], capture_output=True, text=True)
    assert r.returncode in (0, 1), r.stderr
    return r.stdout


def branch(name):
    return show(BRANCH, f"{SRC}/{name}")


def strip_copyplan(text):
    """the text without COPYPLAN: every `#if` block whose opening line carries the marker (through
    its matching #endif, nesting counted), every other line carrying the marker, and a blank line
    left doubled where a block stood between two blank lines"""
    out, depth, removed_block = [], 0, False
    for line in text.split("\n"):
        if depth:
            if re.match(r"\s*#\s*if", line):
                depth += 1
            elif re.match(r"\s*#\s*endif", line):
                depth -= 1
                removed_block = depth == 0
            continue
        if re.match(r"\s*#\s*if", line) and MARK in line:
            depth = 1
            continue
        if MARK in line:
            continue
        if removed_block and not line.strip() and out and not out[-1].strip():
            removed_block = False
            continue
        removed_block = False
        out.append(line)
    return "\n".join(out)


def body(text, start):
    """a C function's text from `start` to its closing brace at column 0"""
    i = text.index(start)
    j = text.index("\n}", i)
    return text[i:j + 2]


def region(text, start, end):
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j + len(end)]


def nocomments(text):
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.S)


def squash(s):
    return re.sub(r"\s+", " ", s).strip()


# ---- the pin and the diff --------------------------------------------------------------------

def test_the_pin_is_the_fork_header_byte_for_byte():
    fork = show(BRANCH, f"{SRC}/{NEW}").encode("latin-1")
    assert PIN.read_bytes() == fork, "tests/native/h5copyplan_pin.h is not the fork's h5copyplan.h"
    # pure C: the native test compiles it with nothing else
    assert not re.search(r"^\s*#\s*include", fork.decode("latin-1"), re.M)
    # and the native test reads the true source first, the pin second
    t = NATIVE.read_text()
    assert ('__has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/'
            'h5copyplan.h")') in t
    assert '#  include "h5copyplan_pin.h"' in t


def test_copyplan_changes_only_its_files():
    changed = set(git("diff", "--name-only", BASE, BRANCH).split())
    assert changed == {f"{SRC}/{n}" for n in EDITED + (NEW,)}, sorted(changed)
    r = subprocess.run([GIT, "-C", str(CLONE), "cat-file", "-e", f"{BASE}:{SRC}/{NEW}"],
                       capture_output=True)
    assert r.returncode != 0, "h5copyplan.h already existed at the base"


def test_copyplan_is_additive_and_gated():
    for name in EDITED:
        new, old = branch(name), show(BASE, f"{SRC}/{name}")
        assert new != old, f"{name}: COPYPLAN changed nothing here"
        assert strip_copyplan(new) == old, f"{name}: COPYPLAN changed a line it does not mark"
        # every COPYPLAN #if block is closed by an #endif that names GLIDE_COPYPLAN
        for m in re.finditer(r"^#if .*\[retro3dfx COPYPLAN\].*$", new, re.M):
            rest = new[m.end():]
            assert "#endif /* GLIDE_COPYPLAN */" in rest, (name, m.group(0))


# ---- the walkers -----------------------------------------------------------------------------

# Every file in glide3x/h5/glide3/src that names gc->tsuDataList, with the number of lines that
# do at 2b5366c, and what COPYPLAN does with it. A new reference, or a new file, fails
# test_every_tsudatalist_walker_is_converted_or_left_on_purpose until it is classified here.
WALKERS = {
    "gxdraw.c": (22, "CONVERTED: _grDrawTriangleList (TRILIST) and internal_trisetup's packet-3 C "
                     "path (its three per-vertex loops). LEFT: internal_trisetup's non-packet-3 "
                     "#else (built only without GLIDE_PACKET3_TRI_SETUP; this build sets it 1) "
                     "and a comment."),
    "gstrip.c": (3, "CONVERTED: _grDrawVertexList in window coordinates. LEFT: its clip-coordinate "
                    "branch (TRI_VP_SETFS: every word is computed from 1/w, not copied) and a "
                    "comment."),
    "gdraw.c": (29, "LEFT: _grDrawPoints and _grDrawLineStrip (points and lines: each vertex is "
                    "expanded to a quad's corners) and _grDrawTriangles_Default (the AA path's "
                    "drawTrianglesProc, and _vptrisetup_cull's in clip coordinates) - not the "
                    "profiled path."),
    "gaa.c": (39, "LEFT: the antialiasing paths (edge vertices are computed, not copied)."),
    "fxcmd.h": (24, "LEFT: the clip-coordinate macros (TRI_VP_SETFS and friends): each word is "
                    "scaled by 1/w, not copied."),
    "gglide.c": (39, "NOT A WALKER: the list's writer, _grRebuildDataList (COPYPLAN builds the "
                     "plan there)."),
    "fxglide.h": (2, "NOT A WALKER: the field (two GC variants)."),
    "fxgasm.c": (1, "NOT A WALKER: its offset for the asm build."),
    "distrip.c": (1, "NOT A WALKER: a comment."),
    "gxdraw_ppc.c": (2, "LEFT: PowerPC, not built."),
    "gstrip_ppc.c": (3, "LEFT: PowerPC, not built."),
    "ppcdraw2.inc": (6, "LEFT: PowerPC asm, not built."),
    "xdrawppc.inc": (6, "LEFT: PowerPC asm, not built."),
    "xdraw2.inc": (3, "LEFT: the asm build (USE_X86); COPYPLAN needs GLIDE_USE_C_TRISETUP."),
    "xdraw3.asm": (151, "LEFT: the asm build (USE_X86); COPYPLAN needs GLIDE_USE_C_TRISETUP."),
}
# the loops that walk to GR_DLIST_END, per file, at 2b5366c (a line count; gxdraw.c: TRILIST's
# loop and internal_trisetup's three; gstrip.c: the window-coordinate loop)
DLIST_END_LINES = {"fxglide.h": 1, "gaa.c": 19, "gdraw.c": 14, "gstrip.c": 1, "gstrip_ppc.c": 2,
                   "gxdraw.c": 4, "gxdraw_ppc.c": 2, "xdraw3.asm": 11}


def _line_counts(rev, pattern, extra=()):
    out = git("grep", "-c", *extra, pattern, rev, "--", SRC)
    counts = {}
    for line in out.splitlines():
        path, n = line.rsplit(":", 1)
        counts[path.split("/")[-1]] = int(n)
    return counts


def test_every_tsudatalist_walker_is_converted_or_left_on_purpose():
    base = _line_counts(BASE, "tsuDataList", ("-w",))
    assert base == {f: n for f, (n, _) in WALKERS.items()}, base
    assert _line_counts(BASE, "GR_DLIST_END") == DLIST_END_LINES
    # on the branch: no reference and no loop added or removed outside COPYPLAN's own lines
    # (a file COPYPLAN did not edit is 2b5366c's, test_copyplan_changes_only_its_files)
    br = _line_counts(BRANCH, "tsuDataList", ("-w",))
    assert set(br) - set(WALKERS) == {NEW, "gpci.c"}, set(br) - set(WALKERS)
    for name in EDITED:
        stripped = strip_copyplan(branch(name))
        n = sum(1 for line in stripped.split("\n") if re.search(r"\btsuDataList\b", line))
        assert n == WALKERS.get(name, (0,))[0], (name, n)
        assert sum(1 for line in stripped.split("\n") if "GR_DLIST_END" in line) == \
            DLIST_END_LINES.get(name, 0), name


def test_the_converted_consumers_keep_3dfx_s_loop_as_the_none_branch():
    gx, gs = branch("gxdraw.c"), branch("gstrip.c")
    ogx, ogs = show(BASE, f"{SRC}/gxdraw.c"), show(BASE, f"{SRC}/gstrip.c")

    # _grDrawTriangleList: after the header word, the plan; else 3dfx's loop, as it was
    lst, olst = body(gx, "void FX_CSTYLE\n_grDrawTriangleList("), body(ogx, "void FX_CSTYLE\n_grDrawTriangleList(")
    old_loop = region(olst, "        for (k = 0; k < nv; k++) {", "        GR_INC_SIZE(nv * vSize);")
    assert old_loop.count("GR_DLIST_END") == 1
    want = ("        SET_FIFO(*tPackPtr++, hdr | (nv << SSTCP_PKT3_NUMVERTEX_SHIFT));\n"
            "#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] the nv vertices from the plan; H5CP_KIND_NONE runs 3dfx's loop */\n"
            "        if (gc->copyPlan.kind != H5CP_KIND_NONE)\n"
            "          tPackPtr = (FxU32 *)h5cpList(&gc->copyPlan, (h5cpWord *)tPackPtr, v, nv);\n"
            "        else\n"
            "#endif /* GLIDE_COPYPLAN */\n" + old_loop)
    assert want in lst
    # the room check, header and fifoPtr/fifoRoom bookkeeping are 3dfx's own, around it
    assert lst.index("GR_SET_EXPECTED_SIZE(nv * vSize, 1);") < lst.index("if (gc->copyPlan.kind")
    assert lst.index("if (gc->copyPlan.kind") < lst.index("gc->cmdTransportInfo.fifoPtr = tPackPtr;")
    assert "const void *v[15];" in lst            # what h5cpList reads: the gathered survivors

    # internal_trisetup's packet-3 C path: a, b, c from the plan, else the three loops
    st = body(gx, "static FxI32 \ninternal_trisetup(")
    ost = body(ogx, "static FxI32 \ninternal_trisetup(")
    o_c = ost.split("#else /* !FAST_C_CLIP */", 1)[1].split("#endif /* !FAST_C_CLIP */", 1)[0]
    old_loops = region(o_c, "      TRI_SETF(FARRAY(a, 0));", "        i = gc->tsuDataList[dataElem];\n      }\n"
                       "      TRI_END;")
    old_loops = old_loops[:-len("      TRI_END;")]
    assert old_loops.count("GR_DLIST_END") == 3
    want = ("    TRI_STRIP_BEGIN(kSetupStrip, 3, gc->curVertexSize, SSTCP_PKT3_BDDBDD);\n"
            "    {\n"
            "#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] a, b, c from the plan; H5CP_KIND_NONE runs 3dfx's loops below */\n"
            "      if (gc->copyPlan.kind != H5CP_KIND_NONE) {\n"
            "        const void *abc[3];\n"
            "        abc[0] = a;\n"
            "        abc[1] = b;\n"
            "        abc[2] = c;\n"
            "        tPackPtr = (FxU32 *)h5cpList(&gc->copyPlan, (h5cpWord *)tPackPtr, abc, 3);\n"
            "        GR_INC_SIZE(gc->curTriSize);\n"
            "      } else {\n"
            "#endif /* GLIDE_COPYPLAN */\n" + old_loops +
            "#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] */\n"
            "      }\n"
            "#endif /* GLIDE_COPYPLAN */\n"
            "      TRI_END;\n")
    assert want in st
    # FAST_C_CLIP and the non-packet-3 path have no plan
    assert "copyPlan" not in st.split("#else /* !FAST_C_CLIP */", 1)[0]
    assert "copyPlan" not in st.split("#endif /* !FAST_C_CLIP */", 1)[1]

    # _grDrawVertexList: window coordinates only; the clip branch is 3dfx's
    vl, ovl = body(gs, "void FX_CSTYLE\n_grDrawVertexList("), body(ogs, "void FX_CSTYLE\n_grDrawVertexList(")
    win, clip = vl.split("  else {\n    /*\n     * first cut of clip space coordinate code", 1)
    assert "copyPlan" not in clip
    assert clip == ovl.split("  else {\n    /*\n     * first cut of clip space coordinate code", 1)[1]
    old_loop = region(ovl, "      for (k = 0; k < vcount; k++) {\n        FxI32 i;", "      TRI_END;")
    old_loop = old_loop[:-len("      TRI_END;")]
    assert old_loop.count("GR_DLIST_END") == 1
    want = ("#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] the vcount vertices from the plan; H5CP_KIND_NONE runs 3dfx's loop */\n"
            "      if (gc->copyPlan.kind != H5CP_KIND_NONE) {\n"
            "        const void *vl[15];\n"
            "        for (k = 0; k < vcount; k++) {\n"
            "          float *vPtr = pointers;\n"
            "          if (mode)\n"
            "            vPtr = *(float **)vPtr;\n"
            "          pointers = (float *)pointers + stride;\n"
            "          vl[k] = vPtr;\n"
            "        }\n"
            "        tPackPtr = (FxU32 *)h5cpList(&gc->copyPlan, (h5cpWord *)tPackPtr, vl, (unsigned int)vcount);\n"
            "        GR_INC_SIZE(vcount * vSize);\n"
            "      } else\n"
            "#endif /* GLIDE_COPYPLAN */\n" + old_loop)
    assert want in win
    # the walk of `pointers` is 3dfx's, statement for statement
    for stmt in ("vPtr = pointers;", "if (mode)", "vPtr = *(float **)vPtr;",
                 "pointers = (float *)pointers + stride;"):
        assert stmt in old_loop
    # ... and a packet holds at most 15 vertices, which is vl's size
    assert "FxI32 k, vcount = count >= 15 ? 15 : count;" in win
    # no consumer elsewhere: the plan is read (its kind tested, h5cpList called) only here
    uses = {}
    for name in _files_naming("h5cpList", "copyPlan"):
        if name == NEW:
            continue
        code = nocomments(branch(name))
        uses[name] = (len(re.findall(r"\bh5cpList\s*\(", code)), code.count("gc->copyPlan.kind"))
    assert uses == {"gxdraw.c": (2, 2), "gstrip.c": (1, 1), "gglide.c": (0, 0), "fxglide.h": (0, 0)}, uses


# ---- the gate, the GC field, the switch --------------------------------------------------------

def test_the_plan_needs_the_c_packet3_setup_and_a_release_build():
    h = branch("fxglide.h")
    m = re.search(r"#if (.*?) /\* \[retro3dfx COPYPLAN\] \*/\n(?:/\*.*\*/\n)*#define GLIDE_COPYPLAN 1", h)
    assert m, "the GLIDE_COPYPLAN gate moved"
    gate = m.group(1)
    for need in ("GLIDE_USE_C_TRISETUP", "GLIDE_HW_TRI_SETUP", "GLIDE_PACKET3_TRI_SETUP",
                 "!defined(FAST_C_CLIP)", "!defined(GDBG_INFO_ON)"):
        assert need in gate, (need, gate)
    assert "#define GLIDE_COPYPLAN 0 /* [retro3dfx COPYPLAN] */" in h
    assert '#include "h5copyplan.h" /* [retro3dfx COPYPLAN] */' in h
    # the gate sits before the GC, so the GC can carry the plan
    assert h.index("#define GLIDE_COPYPLAN 1") < h.index("typedef struct GrGC_s")
    mk = show(BRANCH, f"{SRC}/Makefile.mingw")
    # USE_X86=1 (the asm build) is what turns GLIDE_USE_C_TRISETUP off ...
    blk = mk.split("ifeq ($(USE_X86),1)", 2)
    assert "-DGLIDE_USE_C_TRISETUP" in blk[1].split("else", 1)[1].split("endif", 1)[0]
    # ... and DEBUG=1 is what defines GDBG_INFO_ON (TRI_ASSERT counts every TRI_SETF there)
    assert re.search(r"CDEFS \+= -DGDBG_INFO_ON .*-DGLIDE_SANITY_SIZE", mk)
    cmd = show(BRANCH, f"{SRC}/fxcmd.h")
    assert "GR_ASSERT(pCount == (nVertex * (sVertex >> 2)));" in cmd


def test_the_plan_is_the_gc_s_last_field():
    h = branch("fxglide.h")
    gc = region(h, "typedef struct GrGC_s\n{", "} GrGC;")
    tail = ("#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] last, so no other GC field moves */\n"
            "  h5CopyPlan copyPlan; /* [retro3dfx COPYPLAN] tsuDataList as a copy plan, rebuilt with it */\n"
            "#endif /* GLIDE_COPYPLAN */\n"
            "} GrGC;")
    assert gc.endswith(tail)
    assert gc.count("copyPlan") == 1


def _files_naming(*words):
    out = git("grep", "-l", *[a for w in words for a in ("-e", w)], BRANCH, "--", SRC)
    return sorted({line.split("/")[-1] for line in out.splitlines()})


def test_fx_glide_copyplan_is_read_once_and_only_zero_turns_it_off():
    env, var, build = [], [], []
    for name in _files_naming("FX_GLIDE_COPYPLAN", "_grCopyPlan", "h5cpBuild"):
        code = nocomments(branch(name))
        env += [name] * code.count('"FX_GLIDE_COPYPLAN"')
        var += [name] * len(re.findall(r"\b_grCopyPlan\b", code))
        if name != NEW:
            build += [name] * len(re.findall(r"\bh5cpBuild\s*\(", code))
    assert env == ["gpci.c"], env
    assert sorted(var) == ["fxglide.h", "gglide.c", "gpci.c", "gpci.c"], var
    assert build == ["gglide.c"], build
    p = branch("gpci.c")
    init = body(p, "void\n_GlideInitEnvironment(void)")
    assert '  _grCopyPlan = h5cpEnvOn(GETENV("FX_GLIDE_COPYPLAN"));\n' in init
    assert "FxU32 _grCopyPlan = 1;" in p            # a plan before the read is still exact
    assert len(re.findall(r"^\s*_grCopyPlan\s*=", nocomments(p), re.M)) == 1
    # _GlideInitEnvironment runs once (grGlideInit); gpci.c says it must not run twice
    assert branch("diglide.c").count("_GlideInitEnvironment();") == 1
    assert "_GlideInitEnvironment() must not be called multiple times" in p
    # the plan is built from the finished list: after its terminator and the sizes
    g = branch("gglide.c")
    rb = region(g, "GR_DDFUNC(_grRebuildDataList, void, (void))", "} /* _grRebuildDataList */")
    call = "  h5cpBuild(&gc->copyPlan, gc->tsuDataList, _grCopyPlan);\n"
    assert rb.count(call) == 1
    assert rb.index("  gc->tsuDataList[curTriSize]   = 0;\n") < rb.index(call)
    assert rb.index("gc->curTriSize = (gc->curVertexSize << 1) + gc->curVertexSize;") < rb.index(call)
    after = rb[rb.index(call):]
    # ... and nothing after it changes the list's words up to its first 0: the one store left is
    # GLIDE_FP_CLAMP_TEX's second 0 past the terminator (Mac only; not defined in this build)
    clamp = region(after, "#if GLIDE_FP_CLAMP_TEX\n", "#endif /* GLIDE_FP_CLAMP_TEX */")
    assert re.findall(r"gc->tsuDataList\[[^\]]*\]\s*=\s*[^;]*;", clamp) == \
        ["gc->tsuDataList[++curTriSize]   = 0;"]
    assert not re.search(r"gc->tsuDataList\[[^\]]*\]\s*=", after.replace(clamp, "")), \
        "the list is written after the plan is built"
    assert "GLIDE_FP_CLAMP_TEX" not in show(BRANCH, f"{SRC}/Makefile.mingw")
    # nothing but _grRebuildDataList writes the list: no element store and no block copy
    # elsewhere (a GC struct copy carries the plan with the list - it is a member)
    store = r"tsuDataList\[[^\]]*\]\s*=[^=]"
    block = r"mem(?:cpy|set|move)\s*\([^,;]*tsuDataList"
    for name in _files_naming("tsuDataList"):
        if name.endswith((".c", ".h")) and name != "gglide.c":
            code = nocomments(branch(name))
            assert not re.search(store, code) and not re.search(block, code), name
    assert len(re.findall(store, nocomments(g))) == len(re.findall(store, nocomments(rb))) > 0
    assert not re.search(block, nocomments(g))
    # h5cpEnvOn, from the branch: unset on, "0" off, anything else on
    if not CC:
        pytest.skip("no host C compiler - h5cpEnvOn NOT run")
    drv = r"""
#include <stdio.h>
#include "h5copyplan.h"
int main(void) {
  const char *v[] = {NULL, "0", "1", "00", "", "0 ", "2", " 0", "off"};
  int k;
  for (k = 0; k < 9; k++) printf("%u", h5cpEnvOn(v[k]));
  printf("\n");
  return 0;
}
"""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / NEW).write_text(branch(NEW))
        c = Path(d) / "t.c"
        c.write_text(drv)
        exe = Path(d) / "t"
        r = subprocess.run([CC, "-O1", "-Wall", "-I", d, str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout.strip()
    assert out == "101111111"


# ---- the FIFO, from the real consumers ---------------------------------------------------------

HARNESS_STUBS = r"""
/* host stubs of the Glide macros, release build (no GDBG_INFO_ON, no GLIDE_SANITY_SIZE) */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
typedef uint32_t FxU32;
typedef int32_t FxI32;
typedef uint16_t FxU16;
typedef uint8_t FxU8;
typedef int FxBool;
typedef float FxFloat;
#define FXTRUE 1
#define FXFALSE 0
#define FX_CSTYLE
#define FX_CALL
#define FXBIT(i) (1 << (i))
#define BIT(n) (1UL << (n))

/* Makefile.mingw's C triangle setup build (no USE_X86) */
#define GLIDE3 1
#define GLIDE3_ALPHA 1
#define GLIDE_HW_TRI_SETUP 1
#define GLIDE_PACKET3_TRI_SETUP 1
#define GLIDE_PACKED_RGB 0
#define GLIDE_USE_C_TRISETUP 1
#define GLIDE_TRILIST 1
#ifndef HARNESS_NO_COPYPLAN
#define GLIDE_COPYPLAN 1
#include "h5copyplan.h"
FxU32 _grCopyPlan = 1;
#else
#define GLIDE_COPYPLAN 0
#endif

@CONSTANTS@

typedef struct { FxU32 dummy; } SstRegs;
typedef struct { FxI32 mode; FxI32 offset; } h_param;
typedef struct GrGC_s {
  int myLevel;
  FxBool contextP;
  SstRegs *sstRegs;
  int tsuDataList[47];
  FxU32 curVertexSize, curTriSize;
  struct { FxU32 *fifoPtr; long fifoRoom; FxU32 cullStripHdr, triPacketHdr, paramMask; } cmdTransportInfo;
  struct {
    FxU32 paramIndex, cull_mode;
    struct { FxU32 fbzMode; } shadow;
    struct { FxI32 coordinate_space_mode; } grCoordinateSpaceArgs;
    struct {
      FxI32 vSize, vStride, colorType;
      h_param vertexInfo, rgbInfo, pargbInfo, aInfo, zInfo, qInfo, wInfo, fogInfo, q0Info, q1Info,
              st0Info, st1Info;
    } vData;
    struct { float hwidth, hheight, ox, oy; } Viewport;
  } state;
#if GLIDE_COPYPLAN
  h5CopyPlan copyPlan;
#endif
} GrGC;

static GrGC h_gcs;
static GrGC *const h_gc = &h_gcs;
#define FIFO_N 6144
static FxU32 h_fifo[FIFO_N];
static FxU32 h_rooms[512][2];
static int h_nroom;
static unsigned long h_flushes;
static void h_room(FxU32 n, FxU32 p)
{
  if (h_nroom < 512) { h_rooms[h_nroom][0] = n; h_rooms[h_nroom][1] = p; }
  h_nroom++;
}
/* the real ones set the packet headers from the parameter mask and the cull mode */
static void _grUpdateTriPacketHdr(FxU32 paramMask, FxU32 cullMode)
{
  h_gc->cmdTransportInfo.cullStripHdr = paramMask | (cullMode ? (1UL << 29) : 0) | 3;
  h_gc->cmdTransportInfo.triPacketHdr = paramMask | 0x40 | 3;
}

#define GR_DDFUNC(name, type, args) type name args
#define GR_DCL_GC GrGC *gc = h_gc
#define GR_DCL_HW SstRegs *hw = gc->sstRegs
#define SST_CHIP(hw, n) (hw)
#define GR_BEGIN_NOFIFOCHECK(name, level) GrGC *gc = h_gc
#define GR_BEGIN_NOFIFOCHECK_RET(name, level) GrGC *gc = h_gc
#define GR_END() ((void)0)
#define GR_FLUSH_STATE() (h_flushes++)
#define GDBG_INFO(...) ((void)0)
#define GDBG_INFO_MORE(...) ((void)0)
#define GR_OSD_TRI(gc) ((void)0)
/* release fxcmd.h: GR_SET_EXPECTED_SIZE is GR_CHECK_FOR_ROOM - recorded here */
#define GR_SET_EXPECTED_SIZE(n, p) h_room((FxU32)(n), (FxU32)(p))
#define GR_INC_SIZE(n)
#define GR_CHECK_SIZE()
#define FIFO_ASSERT()
#define TRI_ASSERT_DECL(__nVerts, __vertSize, __packetHdr)
#define TRI_ASSERT()
#define SETF_DUMP(__val)
#define SET_DUMP(__val)
/* incsrc/fxhal.h, x86 */
#define SET(d, s) d = s
#define SETF(d, s) (*(float *)&(d)) = s
#define SET_FIFO(d, s) SET(d, s)
#define SETF_FIFO(d, s) SETF(d, s)
/* the clip-coordinate branch's per-parameter macro: not what is tested; harmless */
#define TRI_VP_SETFS(vPtr, oow) do { (void)(vPtr); (void)(oow); } while (0)
enum { kSetupStrip = 0x00, kSetupFan = 0x01 };

/* fxcmd.h, the branch's own */
@MACROS@
"""

HARNESS_DRIVER = r"""
/* ---- the driver --------------------------------------------------------------------------- */
#define NPOOL 56
#define VBYTES 256
static unsigned char h_pool[NPOOL * VBYTES] __attribute__((aligned(16)));
static void *h_ptrs[64];
static uint32_t h_rng;
static uint32_t h_rnd(void) { h_rng ^= h_rng << 13; h_rng ^= h_rng >> 17; h_rng ^= h_rng << 5; return h_rng; }
static const uint32_t h_special[] = { 0x7FC00000u, 0x7F800001u, 0xFF800001u, 0xFFFFFFFFu, 0x7F800000u,
                                      0x00000001u, 0x807FFFFFu, 0x80000000u, 0x00000000u, 0x3F800000u };

typedef struct { FxU32 kind_none, kinds[8], stale, nwords_bad; } h_counts;
static h_counts hc;

static uint64_t h_hash;
static void h_mix(uint32_t w) { h_hash = (h_hash ^ w) * 1099511628211ULL; }
static uint64_t h_layout_hash;

static FxI32 h_rets[64];
static int h_nret;

static void h_begin(void)
{
  int k;
  for (k = 0; k < FIFO_N; k++) h_fifo[k] = 0xA5A5F00Du;
  h_gc->cmdTransportInfo.fifoPtr = h_fifo + 1;
  h_gc->cmdTransportInfo.fifoRoom = 1L << 20;
  h_nroom = 0;
  h_nret = 0;
  h_flushes = 0;
}

/* one scene: every consumer, over the pool, with each cull mode */
static void h_scene(unsigned s)
{
  static const FxU32 culls[3] = { GR_CULL_DISABLE, GR_CULL_NEGATIVE, GR_CULL_POSITIVE };
  unsigned c;
  const FxU32 keep = h_gc->state.cull_mode;
  for (c = 0; c < 3; c++) {
    h_gc->state.cull_mode = culls[c];
#define V(i) ((const void *)(h_pool + (((i) + s) % NPOOL) * VBYTES))
    h_rets[h_nret++] = _trisetup_Default_win_nocull_valid(V(0), V(1), V(2));
    h_rets[h_nret++] = _trisetup_Default_win_nocull_invalid(V(3), V(5), V(3));
    h_rets[h_nret++] = _trisetup_Default_win_cull_valid(V(7), V(11), V(13));
    h_rets[h_nret++] = _trisetup_Default_win_cull_invalid(V(17), V(19), V(23));
  }
  h_gc->state.cull_mode = culls[s % 2];
  _grDrawTriangleList(GR_VTX_PTR, 3 + (s % 45), h_pool + (s % 3) * VBYTES, VBYTES);
  _grDrawTriangleList(GR_VTX_PTR_ARRAY, 47 - (s % 45), h_ptrs, 0);
  h_gc->state.cull_mode = culls[2];
  _grDrawTriangleList(GR_VTX_PTR_ARRAY, 15 + (s % 7), h_ptrs + 3, 0);
  h_gc->state.cull_mode = keep;
  /* strips and fans: the window-coordinate branch (the clip branch has no plan, and its
   * TRI_VP_SETFS is stubbed here) */
  if (h_gc->state.grCoordinateSpaceArgs.coordinate_space_mode == GR_WINDOW_COORDS) {
    h_gc->state.vData.vStride = VBYTES / sizeof(float);
    _grDrawVertexList(SSTCP_PKT3_BDDDDD, kSetupStrip, 0, 1 + (s % 47), h_pool + (s % 5) * VBYTES);
    _grDrawVertexList(SSTCP_PKT3_BDDDDD, kSetupFan, 1, 47 - (s % 47), h_ptrs + 1);
    _grDrawVertexList(SSTCP_PKT3_DDDDDD, kSetupStrip, 1, 15, h_ptrs + 40);
  }
}

/* what a scene left, as one digest: the FIFO up to and past what it wrote, the pointer and the
 * room, every room request, every state flush, every return value */
static uint64_t h_observe(FxU32 *save)
{
  const long n = h_gc->cmdTransportInfo.fifoPtr - h_fifo;
  long k;
  if (save) memcpy(save, h_fifo, sizeof h_fifo);
  h_hash = 1469598103934665603ULL;
  for (k = 0; k < n + 32 && k < FIFO_N; k++) h_mix(h_fifo[k]);
  h_mix((uint32_t)n); h_mix((uint32_t)h_gc->cmdTransportInfo.fifoRoom);
  h_mix((uint32_t)h_nroom); h_mix((uint32_t)h_flushes);
  for (k = 0; k < h_nroom && k < 512; k++) { h_mix(h_rooms[k][0]); h_mix(h_rooms[k][1]); }
  for (k = 0; k < h_nret; k++) h_mix((uint32_t)h_rets[k]);
  for (k = n + 32; k < FIFO_N; k++) if (h_fifo[k] != 0xA5A5F00Du) { h_mix(0xBADu); break; }
  return h_hash;
}

typedef struct { int rgb, a, pargb, z, q, w, fog, q0, q1, st0, st1; } h_layout;
/* the ICD (retro3dfx-gl fxglidew.h, FX_PACKEDCOLOR), its specular pass, Glide 2's GrVertex (g2on3) */
static const h_layout h_named[3] = {
  { 52, 56, 16, 8, 12, 12, 44, 28, 40, 20, 32 },
  { 52, 56, 48, 8, 12, 12, 44, 28, 40, 20, 32 },
  { 12, 28, 12, 24, 32, 32, 60, 44, 56, 36, 48 } };

#define SEEN 8192
static int h_seen[SEEN][50];
static unsigned h_seen_gen[SEEN], h_gen;
static int h_seen_before(void)
{
  int key[50], n = 0, j;
  uint32_t h = 2166136261u;
  while (n < 47 && h_gc->tsuDataList[n]) { key[n + 3] = h_gc->tsuDataList[n]; n++; }
  key[0] = n; key[1] = (int)h_gc->curVertexSize; key[2] = (int)h_gc->cmdTransportInfo.cullStripHdr;
  for (j = 0; j < n + 3; j++) h = (h ^ (uint32_t)key[j]) * 16777619u;
  for (;; h++) {
    unsigned slot = h & (SEEN - 1);
    if (h_seen_gen[slot] != h_gen) {
      h_seen_gen[slot] = h_gen;
      memcpy(h_seen[slot], key, sizeof(int) * (size_t)(n + 3));
      return 0;
    }
    if (h_seen[slot][0] == n && memcmp(h_seen[slot], key, sizeof(int) * (size_t)(n + 3)) == 0) return 1;
  }
}

static FxU32 h_save[FIFO_N];

int main(int argc, char **argv)
{
  const int nlayouts = 3 + 8;
  long mismatches = 0, scenes_all = 0;
  int L;
  (void)argc; (void)argv;
  for (L = 0; L < nlayouts; L++) {
    h_layout o;
    unsigned st, scenes = 0, w;
    h_rng = 0x9E3779B9u ^ (uint32_t)(L * 7919);
    if (L < 3) o = h_named[L];
    else {
#define ROFF() ((h_rnd() & 7u) == 0 ? 0 : (int)(4u * (h_rnd() % ((VBYTES - 12) / 4))))
      o.rgb = ROFF(); o.a = ROFF(); o.pargb = ROFF(); o.z = ROFF(); o.q = ROFF(); o.w = ROFF();
      o.fog = ROFF(); o.q0 = ROFF(); o.q1 = ROFF(); o.st0 = ROFF(); o.st1 = ROFF();
    }
    for (w = 0; w < NPOOL * VBYTES / 4; w++) {
      uint32_t x = h_rnd();
      if ((x & 7u) == 0) x = h_special[(x >> 3) % (sizeof h_special / sizeof h_special[0])];
      if ((w % (VBYTES / 4)) < 2) {
        /* x and y finite, so the cull tests decide alike whatever order a build multiplies in */
        float f = (float)((int)(h_rnd() % 8192u) - 4096) * 0.5f;
        memcpy(&x, &f, 4);
      }
      memcpy(h_pool + w * 4, &x, 4);
    }
    for (w = 0; w < 64; w++) h_ptrs[w] = h_pool + (h_rnd() % NPOOL) * VBYTES;
    memset(&h_gcs, 0, sizeof h_gcs);
    h_gc->contextP = 1;
    h_gc->state.vData.vertexInfo.offset = 0;
    h_gc->state.vData.rgbInfo.offset = o.rgb;   h_gc->state.vData.aInfo.offset = o.a;
    h_gc->state.vData.pargbInfo.offset = o.pargb; h_gc->state.vData.zInfo.offset = o.z;
    h_gc->state.vData.qInfo.offset = o.q;       h_gc->state.vData.wInfo.offset = o.w;
    h_gc->state.vData.fogInfo.offset = o.fog;   h_gc->state.vData.q0Info.offset = o.q0;
    h_gc->state.vData.q1Info.offset = o.q1;     h_gc->state.vData.st0Info.offset = o.st0;
    h_gc->state.vData.st1Info.offset = o.st1;
    h_gc->state.Viewport.hwidth = 320.0f; h_gc->state.Viewport.hheight = -240.0f;
    h_gc->state.Viewport.ox = 320.0f;     h_gc->state.Viewport.oy = 240.0f;
    h_layout_hash = 1469598103934665603ULL;
    h_gen++;
    for (st = 0; st < 256u * 64u; st++) {
      uint64_t d_on;
      h_gc->state.paramIndex = st & 0xFFu;
      h_gc->state.vData.colorType = ((st >> 8) & 1) ? GR_FLOAT : GR_U8;
      h_gc->state.shadow.fbzMode = ((st >> 9) & 1) ? SST_DEPTH_FLOAT_SEL : 0;
      h_gc->state.grCoordinateSpaceArgs.coordinate_space_mode = ((st >> 10) & 1) ? GR_CLIP_COORDS : GR_WINDOW_COORDS;
      h_gc->state.vData.fogInfo.mode = ((st >> 11) & 1) ? GR_PARAM_ENABLE : GR_PARAM_DISABLE;
      h_gc->state.vData.q0Info.mode = ((st >> 12) & 1) ? GR_PARAM_ENABLE : GR_PARAM_DISABLE;
      h_gc->state.vData.q1Info.mode = ((st >> 13) & 1) ? GR_PARAM_ENABLE : GR_PARAM_DISABLE;
      h_gc->state.cull_mode = ((st >> 3) & 1) ? GR_CULL_NEGATIVE : GR_CULL_DISABLE;
#if GLIDE_COPYPLAN
      /* the plan (the default), rebuilt straight over the previous state's list, as a game
       * changes state: whatever that longer list left past this one's end must not reach it */
      h_gc->copyPlan.kind = 77; h_gc->copyPlan.nWords = 77;   /* what the rebuild must replace */
      _grCopyPlan = 1;
      _grRebuildDataList();
      if (h_seen_before()) continue;
      if (h_gc->copyPlan.kind == H5CP_KIND_NONE) hc.kind_none++;
      else hc.kinds[h_gc->copyPlan.kind & 7u]++;
      { unsigned n = 0; while (h_gc->tsuDataList[n]) n++;
        if (h_gc->copyPlan.nWords != n + 2) hc.nwords_bad++; }
      h_begin(); h_scene(st);
      d_on = h_observe(h_save);
      /* FX_GLIDE_COPYPLAN=0 at run time: no plan, 3dfx's loops, the same scene */
      _grCopyPlan = 0;
      _grRebuildDataList();
      if (h_gc->copyPlan.kind != H5CP_KIND_NONE) hc.stale++;
      h_begin(); h_scene(st);
      if (h_observe(NULL) != d_on || memcmp(h_save, h_fifo, sizeof h_fifo) != 0)
        mismatches++;
#else
      /* COPYPLAN compiled out: 3dfx's code as it was */
      _grRebuildDataList();
      if (h_seen_before()) continue;
      h_begin(); h_scene(st);
      d_on = h_observe(NULL);
#endif
      h_layout_hash = (h_layout_hash ^ d_on) * 1099511628211ULL;
      scenes++;
    }
    scenes_all += scenes;
    printf("layout %d scenes %u fifo %016llx\n", L, scenes, (unsigned long long)h_layout_hash);
  }
#if GLIDE_COPYPLAN
  printf("plans generic %u icd_t1 %u icd_t1q %u icd_t1f %u icd_t2 %u none %u stale %u nwords_bad %u\n",
         hc.kinds[H5CP_KIND_GENERIC], hc.kinds[H5CP_KIND_ICD_T1], hc.kinds[H5CP_KIND_ICD_T1Q],
         hc.kinds[H5CP_KIND_ICD_T1F], hc.kinds[H5CP_KIND_ICD_T2], hc.kind_none, hc.stale, hc.nwords_bad);
  printf("mismatches %ld of %ld\n", mismatches, scenes_all);
#endif
  return 0;
}
"""

# the constants the harness takes from the branch's own headers: (file, names)
HARNESS_CONSTANTS = (
    (f"{SRC}/fxglide.h", ("GR_DLIST_END", "GR_VTX_PTR", "GR_VTX_PTR_ARRAY", "GR_COLOR_OFFSET_GREEN",
                          "GR_COLOR_OFFSET_BLUE", "GR_TEXTURE_OFFSET_T", "STATE_REQUIRES_IT_DRGB",
                          "STATE_REQUIRES_IT_ALPHA", "STATE_REQUIRES_OOZ", "STATE_REQUIRES_OOW_FBI",
                          "STATE_REQUIRES_W_TMU0", "STATE_REQUIRES_ST_TMU0", "STATE_REQUIRES_W_TMU1",
                          "STATE_REQUIRES_ST_TMU1")),
    (f"{SRC}/glide.h", ("GR_CULL_DISABLE", "GR_CULL_NEGATIVE", "GR_CULL_POSITIVE", "GR_WINDOW_COORDS",
                        "GR_CLIP_COORDS", "GR_FLOAT", "GR_U8", "GR_PARAM_DISABLE", "GR_PARAM_ENABLE")),
    (f"{INC}/h3gdefs.h", ("SSTCP_PKT_SIZE", "SSTCP_PKT3", "SSTCP_PKT3_CMD_SHIFT", "SSTCP_PKT3_BDDBDD",
                          "SSTCP_PKT3_BDDDDD", "SSTCP_PKT3_DDDDDD", "SSTCP_PKT3_NUMVERTEX_SHIFT",
                          "SSTCP_PKT3_PMASK_SHIFT", "SSTCP_PKT3_SMODE_SHIFT", "SSTCP_PKT3_PACKEDCOLOR")),
    (f"{INC}/h3defs.h", ("SST_DEPTH_FLOAT_SEL", "SST_SETUP_RGB", "SST_SETUP_A", "SST_SETUP_Z",
                         "SST_SETUP_Wfbi", "SST_SETUP_W0", "SST_SETUP_ST0", "SST_SETUP_W1",
                         "SST_SETUP_ST1")),
)


def _define(text, name):
    m = re.search(rf"^[ \t]*#[ \t]*define[ \t]+{name}\b(\([^)]*\))?[ \t]+(.*?)[ \t]*(?:/\*.*)?$", text, re.M)
    assert m, f"{name} is not #defined where the harness looks for it"
    return f"#define {name}{m.group(1) or ''} {m.group(2)}"


def _macro(text, head):
    """one #define with its continuation lines"""
    assert text.count(head) == 1, head
    lines = []
    for line in text[text.index(head):].split("\n"):
        lines.append(line)
        if not line.rstrip().endswith("\\"):
            break
    return "\n".join(lines)


def harness_sources(gx, gs, gg, cmd, fxglide_h, headers):
    """the harness's C text from the branch's (or a mutated) gxdraw.c, gstrip.c, gglide.c,
    fxcmd.h, and the constants' headers {path: text}"""
    consts = [_define(fxglide_h if path.endswith("fxglide.h") else headers[path], n)
              for path, names in HARNESS_CONSTANTS for n in names]
    consts.append(_define(fxglide_h, "FARRAY"))
    macros = [_macro(cmd, "#define TRI_STRIP_BEGIN(__setupMode, __nVertex, __vertexSize, __cmd)"),
              _macro(cmd, "#define TRI_SETF(__val)"),
              _macro(cmd, "#define TRI_END")]
    text = HARNESS_STUBS.replace("@CONSTANTS@", "\n".join(consts)).replace("@MACROS@", "\n".join(macros))
    text += "\n/* ---- gglide.c, the branch's own _grRebuildDataList ---- */\n"
    text += region(gg, "GR_DDFUNC(_grRebuildDataList, void, (void))", "} /* _grRebuildDataList */")
    text += "\n/* ---- gxdraw.c, the branch's own C triangle setup ---- */\n"
    text += region(gx, "#if GLIDE_USE_C_TRISETUP\n", "#endif /* GLIDE_USE_C_TRISETUP */")
    text += "\n/* ---- gstrip.c, the branch's own _grDrawVertexList ---- */\n"
    text += region(gs, "#if GLIDE_USE_C_TRISETUP || __POWERPC__\n", "} /* _grDrawVertexList */\n#endif")
    return text + "\n" + HARNESS_DRIVER


def run_harness(texts, workdir):
    """build the harness with the plan and without COPYPLAN; run both. texts: gxdraw.c, gstrip.c,
    gglide.c, fxcmd.h, fxglide.h, h5copyplan.h and the constants' headers, by repo path."""
    d = Path(workdir)
    (d / NEW).write_text(texts[f"{SRC}/{NEW}"])
    src = harness_sources(texts[f"{SRC}/gxdraw.c"], texts[f"{SRC}/gstrip.c"], texts[f"{SRC}/gglide.c"],
                          texts[f"{SRC}/fxcmd.h"], texts[f"{SRC}/fxglide.h"], texts)
    (d / "harness.c").write_text(src)
    outs = {}
    # "plan"/"noplan": -O1, strict aliasing off. "*_o2": -O2 with strict aliasing ON, as the DLL is
    # built (Makefile.mingw -O2, no -fno-strict-aliasing), so a copy that strict aliasing could
    # reorder shows up. -ffp-contract=off in both: _grTriCull's float test then rounds alike.
    o1 = ["-O1", "-fno-strict-aliasing", "-ffp-contract=off"]
    o2 = ["-O2", "-ffp-contract=off"]
    for tag, opt, extra in (("plan", o1, []), ("noplan", o1, ["-DHARNESS_NO_COPYPLAN"]),
                            ("plan_o2", o2, []), ("noplan_o2", o2, ["-DHARNESS_NO_COPYPLAN"])):
        exe = d / f"harness_{tag}"
        r = subprocess.run([CC, "-std=gnu11", *opt, "-w",
                            "-Werror=implicit-function-declaration", "-Werror=incompatible-pointer-types",
                            "-I", str(d), *extra, str(d / "harness.c"), "-o", str(exe)],
                           capture_output=True, text=True)
        assert r.returncode == 0, f"harness ({tag}) did not build:\n{r.stderr[-4000:]}"
        r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stderr
        outs[tag] = r.stdout
    return outs


def branch_texts():
    paths = [f"{SRC}/{n}" for n in ("gxdraw.c", "gstrip.c", "gglide.c", "fxcmd.h", "fxglide.h", NEW)]
    paths += [p for p, _ in HARNESS_CONSTANTS if p not in paths]
    return {p: show(BRANCH, p) for p in paths}


def _check_pair(plan, noplan):
    lay = [l for l in plan.splitlines() if l.startswith("layout ")]
    assert len(lay) == 11, plan
    # the plan's FIFO, scene for scene, is the FIFO of the code compiled without COPYPLAN
    assert lay == [l for l in noplan.splitlines() if l.startswith("layout ")], (plan, noplan)
    m = re.search(r"^mismatches (\d+) of (\d+)$", plan, re.M)
    assert m and int(m.group(1)) == 0, plan          # ... and of the plan switched off at run time
    assert int(m.group(2)) > 5000, plan
    k = dict(re.findall(r"(\w+) (\d+)", plan.split("plans ", 1)[1].splitlines()[0]))
    k = {a: int(b) for a, b in k.items()}
    assert k["stale"] == 0 and k["nwords_bad"] == 0 and k["none"] == 0, k
    for kind in ("generic", "icd_t1", "icd_t1q", "icd_t1f", "icd_t2"):
        assert k[kind] > 0, (kind, k)               # every copy ran through the real consumers
    return lay, k


def check_harness(outs):
    lay, k = _check_pair(outs["plan"], outs["noplan"])
    lay2, k2 = _check_pair(outs["plan_o2"], outs["noplan_o2"])
    # -O2 with strict aliasing on writes the very FIFO the -O1 build writes, layout for layout
    assert lay2 == lay, (outs["plan"], outs["plan_o2"])
    assert k2 == k, (k, k2)
    return k


def test_the_real_consumers_write_the_same_fifo_words():
    if not CC:
        pytest.skip("no host C compiler - the COPYPLAN FIFO harness NOT run")
    texts = branch_texts()
    with tempfile.TemporaryDirectory() as d:
        outs = run_harness(texts, d)
    check_harness(outs)
