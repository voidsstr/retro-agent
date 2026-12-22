"""voodoo-cleanroom ICD 0.1.105 candidate: RETROGL_STRIPS' EXACT rule, the switch's new default
(fork retro3dfx-gl, branch retro3dfx-0105-xstrips on ICD 0.1.104: src/mesa/drivers/glide/fxstrip.h
fxstrip_select and fxstrip_build_exact, hooks in fxtris.c, fxsetup.c, fxapi.c, fxdrv.h; clean-room
lane, 2026-12-21).

0.1.102's strips (fxstrip_build) give the chip's triangle setup a list's triangles in another
vertex order, which MAME's and 86Box's Voodoo setups do not treat alike; the exact rule sends only
fans whose triangles are the list's own triples, cut at a y tie or an area in doubt.
tests/native/test_icd_xstrips.c proves the builder and the switch (the pin
tests/native/fxstrip_exact_pin.h) under every model of the chip; this file ties the pin to the
BRANCH and the branch's hooks to what the native test assumes:

* the pin is the branch's fxstrip.h byte for byte, and the header includes nothing;
* 0.1.102's reading and builder (fxstrip_mode, fxstrip_next, fxstrip_len, fxstrip_build) are kept
  token for token, so RETROGL_STRIPS=2..64 is still 0.1.102's draw for an A/B;
* fxstrip_select reads unset / empty / "exact" as the exact rule BEFORE it asks fxstrip_mode, and
  turns everything off inside DOOM 3 after it - the switch parsing the native table checks;
* RETROGL_STRIPS is read once, through fxstrip_select, after RETROGL_EMULATE's scope and the
  image's name are known, with DOOM 3 = that scope or a doom3*.exe image;
* DOOM 3's emulated draws cannot reach the strip path: the per-draw state is FXD3S_NONE or
  fxd3_classify's answer, which is FXD3S_NONE outside the scope - and inside it fxstrip_min is 0;
* OFF IS 0.1.101: with the strip block taken out, the batched renderer is 0.1.101-cull3's (fork
  c5ffa25) token for token, and the block still runs only with fxstrip_min set and RETROGL_CULL off;
* the block builds with fxstrip_build_exact on the window coordinates Glide is sent (GrVertex x, y
  first, the XY layout at offset 0) when the selection is exact, else with 0.1.102's builder, and
  sends a fan run as GR_TRIANGLE_FAN, a strip run as GR_TRIANGLE_STRIP, a list run as GR_TRIANGLES;
* the exact builder is told the cull mode Glide holds - fxMesa->cullMode, read after
  fxRenderPrimitive has run fxSetupCull - so it can keep a triangle Glide drops out of a fan (a
  list's dropped back face costs no bytes; a fan's would be sent), and FXSTRIP_CULL_* are Glide's
  GrCullMode_t values, as fxcull.h's FXCULL_* are;
* the renderer is still installed only at raster index 0 (smooth shading, no provoking vertex);
* the selection and the totals (fans, and the fans the rule cut at a tie, an area or a cull) are
  logged;
* [xstrips3] the LAST WHOLE FRAME is counted too: fxMesaSwapBuffers - the ICD's only buffer swap -
  marks every swap while strips are on (the counters now, less those at the swap before), and the
  exit log names that frame's counts beside the process totals, so a capture of a frozen demo can
  be tied to the fans its frame sent (the xstrips2 review: the totals are the whole process's);
* fxcaps.h and fxdoom3.h are untouched (caps are declared at a release, not by a candidate).

The branch is read through git (`git show <ref>:<path>`) from the fork clone of this checkout or
the main tree's, so the clone does not have to be checked out on it. Skips LOUDLY when no clone
holds the branch (local or origin/), and per test when a base commit it compares with is missing.
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

BRANCH = "retro3dfx-0105-xstrips"
REFS = (BRANCH, "origin/" + BRANCH)
BASES = ("origin/retro3dfx-0104", "retro3dfx-0104", "372aa8a")   # ICD 0.1.104, the branch's base
CULL3 = "c5ffa25"   # ICD 0.1.101-cull3: the renderer the off path must be
CLONES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl",
          Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl"))
GL = "src/mesa/drivers/glide/"
PIN = ROOT / "tests" / "native" / "fxstrip_exact_pin.h"


@pytest.fixture(scope="module")
def br():
    """(clone root, ref) of the branch; skips loudly when no clone holds it"""
    seen = []
    for c in CLONES:
        if not (c / ".git").exists():
            seen.append(f"{c}: no clone")
            continue
        for ref in REFS:
            if fss.has_ref(c, ref):
                return c, ref
        seen.append(f"{c}: no {BRANCH}, local or origin/")
    pytest.skip(f"no fork clone holds {BRANCH} ({'; '.join(seen)}) - the ICD 0.1.105 "
                "exact-strips source checks did NOT run")


def _base(root):
    for b in BASES:
        if fss.has_ref(root, b):
            return b
    return None


def _src(br, name):
    return fss.show(br[0], br[1], GL + name)


def _code(text):
    return fss.strip_comments(text)


def _func(src, name):
    """the C function `name` (from its declaration to its closing brace at column 0)"""
    m = re.search(r"\n(?:static\s+)?(?:\w+\s+)+" + re.escape(name) + r"\s*\(", src)
    assert m, f"{name} not found"
    end = src.index("\n}\n", m.start())
    return src[m.start():end + 3]


def _tokens(src):
    return re.findall(r"[A-Za-z_]\w*|\d+\w*|\S", _code(src))


def test_the_branch_is_on_icd_0104(br):
    base = _base(br[0])
    if base is None:
        pytest.skip(f"{br[0]} has none of {BASES}: the branch's base was NOT checked")
    assert fss.is_ancestor(br[0], base, br[1]), f"{br[1]} is not on {base} (ICD 0.1.104)"


def test_the_pin_is_the_branchs_fxstrip_h_and_it_includes_nothing(br):
    header = _src(br, "fxstrip.h")
    assert header == PIN.read_bytes().decode("latin-1"), \
        f"tests/native/fxstrip_exact_pin.h is not {br[1]}'s fxstrip.h byte for byte - copy it again"
    assert not re.search(r"^\s*#\s*include", header, re.M), \
        "fxstrip.h must stay pure (the host test compiles it with no Mesa or Glide headers)"
    for name in ("fxstrip_select", "fxstrip_build_exact", "fxstrip_area_ok", "fxstrip_ytie",
                 "fxstrip_inrange", "fxstrip_culled"):
        assert re.search(r"\n" + name + r"\s*\(", header), f"{name} is missing from the branch"


def test_0102s_reading_and_builder_are_kept_token_for_token(br):
    base = _base(br[0])
    if base is None:
        pytest.skip(f"{br[0]} has none of {BASES}: 0.1.102's builder was NOT compared")
    old = fss.show(br[0], base, GL + "fxstrip.h")
    new = _src(br, "fxstrip.h")
    for name in ("fxstrip_mode", "fxstrip_next", "fxstrip_len", "fxstrip_build"):
        assert _tokens(_func(new, name)) == _tokens(_func(old, name)), \
            f"{name} must stay 0.1.102's: RETROGL_STRIPS=2..64 is its draw, for an A/B"
    for macro in ("FXSTRIP_NONE", "FXSTRIP_MIN_DEFAULT", "FXSTRIP_MIN_MAX"):
        pat = r"#define\s+" + macro + r"\s+(\S+)"
        assert re.search(pat, new).group(1) == re.search(pat, old).group(1), macro


def test_the_selection_takes_unset_to_exact_first_and_doom3_to_off_last(br):
    sel = _code(_func(_src(br, "fxstrip.h"), "fxstrip_select"))
    i_exact = sel.index('fxdm_unset(e) || fxdm_word(e, "exact")')
    i_mode = sel.index("fxstrip_mode(e, &k)")
    i_d3 = sel.index("if (in_doom3)")
    assert i_exact < i_mode < i_d3, \
        "unset/empty/\"exact\" are decided before fxstrip_mode, and DOOM 3 overrides both"
    assert re.search(r"sel\s*=\s*FXSTRIP_SEL_EXACT;\s*m\s*=\s*FXSTRIP_EXACT_MIN;", sel)
    assert re.search(r"sel\s*=\s*m\s*\?\s*FXSTRIP_SEL_OLD\s*:\s*FXSTRIP_SEL_OFF;", sel), \
        "every other value is what 0.1.102 made of it"
    assert re.search(r"if \(in_doom3\)\s*\{\s*sel\s*=\s*FXSTRIP_SEL_OFF;\s*m\s*=\s*0;\s*\}", sel), \
        "inside DOOM 3 the selection is off and the length 0 (the list path)"
    defs = dict(re.findall(r"#define\s+(FXSTRIP_SEL_\w+)\s+(\d+)", _src(br, "fxstrip.h")))
    assert defs == {"FXSTRIP_SEL_OFF": "0", "FXSTRIP_SEL_OLD": "1", "FXSTRIP_SEL_EXACT": "2"}


def test_the_switch_is_read_once_through_fxstrip_select_with_the_doom3_scope(br):
    hits = fss.files_containing(br[0], br[1], 'getenv("RETROGL_STRIPS")', ["src"])
    assert hits == [GL + "fxsetup.c"], f"RETROGL_STRIPS is read in {hits}, not once in fxsetup.c"
    setup = _code(_src(br, "fxsetup.c"))
    assert setup.count('getenv("RETROGL_STRIPS")') == 1
    assert "fxstrip_min = fxstrip_mode(" not in setup, "0.1.102's read is replaced, not doubled"
    body = _func(setup, "fxDoom3ReadSwitches")
    m_exe = re.search(r"fxem_exe_d3\s*=\s*fxem_exe_is_doom3\(fxwgl_exe_path\(\)\);", body)
    m_scope = re.search(r"fxem_scope\s*=\s*fxem_in_scope\(fxem_mode_cur,\s*fxem_exe_d3\);", body)
    m_d3 = re.search(r"fxstrip_d3\s*=\s*fxem_scope\s*\|\|\s*fxem_exe_d3\s*;", body)
    m_sel = re.search(r'fxstrip_sel\s*=\s*fxstrip_select\(getenv\("RETROGL_STRIPS"\),\s*fxstrip_d3,'
                      r"\s*&fxstrip_min,\s*&fxstrip_known\);", body)
    assert m_exe and m_scope and m_d3 and m_sel, \
        "fxDoom3ReadSwitches: DOOM 3 = RETROGL_EMULATE's scope or a doom3*.exe image, then the selection"
    assert m_exe.start() < m_scope.start() < m_d3.start() < m_sel.start(), \
        "the scope and the image are known before strips are selected"
    assert re.search(r"if \(fxem_mode_cur >= 0\)\s*return;", body), "read once per process"


def test_doom3s_emulated_draws_cannot_reach_the_strip_path(br):
    dd = _code(_src(br, "fxdd.c"))
    classify = _func(dd, "fxd3_classify")
    assert re.search(r"\*why = 0;\s*if \(!fxem_scope\)\s*return FXD3S_NONE;", classify), \
        "outside RETROGL_EMULATE's scope a draw's DOOM 3 state is FXD3S_NONE"
    sets = []
    for name in ("fxdd.c", "fxsetup.c", "fxtris.c", "fxcube.c", "fxvb.c", "fxapi.c", "fxddtex.c"):
        sets += re.findall(r"fxMesa->d3state\s*=\s*([^;=][^;]*);", _code(_src(br, name)))
    assert sets and set(s.strip() for s in sets) <= {"FXD3S_NONE", "FXD3S_SKIP", "st"}, sets
    assert re.search(r"GLuint st = fxd3_classify\(ctx, &why\);", dd), \
        "the one computed state is fxd3_classify's answer"
    # inside the scope fxstrip_select gives fxstrip_min = 0 (native test), and the block needs it
    body = _code(_func(_src(br, "fxtris.c"), "fx_render_triangles_elts_batched"))
    assert re.search(r"if\s*\(fxstrip_min && cm == FXCULL_DISABLE\)\s*\{", body)


def test_off_is_the_0101_renderer_token_for_token(br):
    if not fss.has_ref(br[0], CULL3):
        pytest.skip(f"{br[0]} has no commit {CULL3}: the off path was NOT compared with 0.1.101-cull3")
    base = _func(fss.show(br[0], CULL3, GL + "fxtris.c"), "fx_render_triangles_elts_batched")
    now = _func(_src(br, "fxtris.c"), "fx_render_triangles_elts_batched")
    start = now.index("if (fxstrip_min && cm == FXCULL_DISABLE) {")
    stop = now.index("} else if (cm == FXCULL_DISABLE) {", start)
    off = now[:start] + now[stop + len("} else "):]
    assert _tokens(off) == _tokens(base), \
        "with the strip block taken out, the batched renderer must be 0.1.101-cull3's exactly"


def test_the_block_builds_by_the_selection_and_sends_each_run_its_way(br):
    tris = _src(br, "fxtris.c")
    body = _code(_func(tris, "fx_render_triangles_elts_batched"))
    block = body[body.index("if (fxstrip_min && cm == FXCULL_DISABLE)"):
                 body.index("} else if (cm == FXCULL_DISABLE) {")]
    assert re.search(r"GrVertex \*vertptr = fxMesa->verts;", body)
    assert re.search(r"if \(fxstrip_sel == FXSTRIP_SEL_EXACT\)\s*nr = fxstrip_build_exact\(elt \+ j,"
                     r"\s*\(int\) \(n / 3\),\s*&vertptr->x,\s*\(int\) \(sizeof\(GrVertex\) / sizeof\(float\)\),"
                     r"\s*\(int\) fxMesa->cullMode,\s*FX_ELT_CHUNK,\s*sidx,\s*&nidx,\s*sruns,"
                     r"\s*&fxstrip_xties,\s*&fxstrip_xareas,\s*&fxstrip_xculls\);"
                     r"\s*else\s*nr = fxstrip_build\(elt \+ j,\s*\(int\) \(n / 3\),\s*fxstrip_min,"
                     r"\s*FX_ELT_CHUNK,\s*sidx,\s*&nidx,\s*sruns\);", block), \
        "exact: the chunk with the vertices' window coordinates and Glide's cull mode; else " \
        "0.1.102's builder as before"
    assert re.search(r"static unsigned sidx\[FX_ELT_CHUNK\];", block)
    assert re.search(r"static fxstrip_run sruns\[FX_ELT_CHUNK / 3\];", block)
    assert re.search(r"const int c = sruns\[r\]\.strip \? sruns\[r\]\.count : 3 \* sruns\[r\]\.count;",
                     block), "a fan or strip run is count vertices, a list run count triangles"
    assert re.search(r"if \(sruns\[r\]\.strip == FXSTRIP_RUN_FAN\) \{\s*grDrawVertexArray\(GR_TRIANGLE_FAN,"
                     r"\s*c,\s*ptrs\);.*?\} else if \(sruns\[r\]\.strip\) \{\s*grDrawVertexArray\("
                     r"GR_TRIANGLE_STRIP,\s*c,\s*ptrs\);.*?\} else \{\s*grDrawVertexArray\(GR_TRIANGLES,"
                     r"\s*c,\s*ptrs\);", block, re.S), "fan, strip and list runs go their own ways"
    assert "grDrawTriangle" not in block
    assert re.search(r"#define FX_ELT_CHUNK 768\b", tris), \
        "the static arrays and the pointer array are sized from FX_ELT_CHUNK"
    # the coordinates the builder judges are the ones Glide is sent: x, y first in both vertex
    # layouts, and the XY parameter at offset 0
    glw = _code(_src(br, "fxglidew.h"))
    assert len(re.findall(r"typedef struct \{\s*float x, y;", glw)) == 2
    assert len(re.findall(r"\}\s*GrVertex;", glw)) == 2
    assert len(re.findall(r"#define GR_VERTEX_X_OFFSET\s+0\b", glw)) == 2
    assert len(re.findall(r"#define GR_VERTEX_Y_OFFSET\s+1\b", glw)) == 2
    assert re.search(r"grVertexLayout\(GR_PARAM_XY, GR_VERTEX_X_OFFSET << 2, GR_PARAM_ENABLE\);",
                     _code(_src(br, "fxglidew.c")))


def test_the_exact_builder_is_told_the_cull_mode_glide_holds(br):
    body = _code(_func(_src(br, "fxtris.c"), "fx_render_triangles_elts_batched"))
    i_prim = body.index("fxRenderPrimitive( ctx, GL_TRIANGLES );")
    i_build = body.index("nr = fxstrip_build_exact(")
    assert i_prim < i_build, "the cull mode is read after fxRenderPrimitive -> fxSetupCull set it"
    assert body.count("fxMesa->cullMode") == 2, \
        "fxMesa->cullMode is read for RETROGL_CULL and for the exact builder, nowhere else here"
    setup = _code(_src(br, "fxsetup.c"))
    cull = _func(setup, "fxSetupCull")
    assert re.search(r"if \(fxMesa->cullMode != mode\) \{\s*fxMesa->cullMode = mode;\s*grCullMode\(mode\);",
                     cull), "fxMesa->cullMode is the mode last given to grCullMode"
    strip = _src(br, "fxstrip.h")
    mine = dict(re.findall(r"#define\s+FXSTRIP_CULL_(\w+)\s+(\d+)", strip))
    theirs = dict(re.findall(r"#define\s+FXCULL_(\w+)\s+(\d+)", _src(br, "fxcull.h")))
    assert mine == theirs == {"DISABLE": "0", "NEGATIVE": "1", "POSITIVE": "2"}, (mine, theirs)
    culled = _code(_func(strip, "fxstrip_culled"))
    assert re.search(r"return \(cull == FXSTRIP_CULL_NEGATIVE && s < 0\) \|\| "
                     r"\(cull == FXSTRIP_CULL_POSITIVE && s > 0\);", culled), \
        "GR_CULL_NEGATIVE drops a negative area and GR_CULL_POSITIVE a positive one (gxdraw.c)"


def test_the_renderer_is_installed_only_at_raster_index_0(br):
    tris = _src(br, "fxtris.c")
    src = _code(tris)
    assert re.search(r"fx_render_tab_elts\[GL_TRIANGLES\]\s*=\s*fx_render_triangles_elts_batched;", src)
    choose = _code(_func(tris, "fxDDChooseRenderState"))
    assert re.search(r"if \(index == 0\) \{\s*tnl->Driver\.Render\.PrimTabVerts = fx_render_tab_verts;"
                     r"\s*tnl->Driver\.Render\.PrimTabElts = fx_render_tab_elts;", choose), \
        "fx_render_tab_elts is chosen at index 0 only (no FX_FLAT_BIT)"
    sites = re.findall(r"PrimTabElts\s*=\s*fx_render_tab_elts;", src)
    assert len(sites) == 2, "a new place installs fx_render_tab_elts: is it index 0?"
    tabs0 = _code(_func(tris, "fx_tabs_index0"))
    assert "PrimTabElts = fx_render_tab_elts;" in tabs0 and "rast_tab[0]" in tabs0


def test_the_selection_and_the_totals_are_logged(br):
    api = _code(_src(br, "fxapi.c"))
    assert re.search(r'#include "fxstrip.h"', _src(br, "fxapi.c"))
    assert re.search(r'rgl_log\("strips: RETROGL_STRIPS=%d%s \(fxstrip.h\) %s - %s", fxstrip_min,', api)
    assert re.search(r'fxstrip_sel == FXSTRIP_SEL_EXACT \? "exact"\s*:\s*fxstrip_sel == FXSTRIP_SEL_OLD'
                     r' \? "0\.1\.102" : "off"', api), "the log names the builder that runs"
    assert re.search(r"!fxstrip_min && fxstrip_d3", api), "the log says when DOOM 3 turned it off"
    m = re.search(r'if \(fxstrip_min\)\s*rgl_log\("strip totals:(.*?)\);[ \t]*\n', api, re.S)
    assert m, "the totals are logged at exit whenever a builder ran"
    for var in ("fxstrip_stripped", "fxstrip_tris", "fxstrip_strips", "fxstrip_fanned", "fxstrip_fans",
                "fxstrip_lists", "fxstrip_xties", "fxstrip_xareas", "fxstrip_xculls"):
        assert re.search(r"\b" + var + r"\b", m.group(1)), f"the totals miss {var}"
    drv = _code(_src(br, "fxdrv.h"))
    assert re.search(r"extern int fxstrip_sel, fxstrip_d3;", drv)
    assert re.search(r"extern unsigned long fxstrip_fans, fxstrip_fanned, fxstrip_xties, fxstrip_xareas,"
                     r" fxstrip_xculls;", drv)
    tris = _code(_src(br, "fxtris.c"))
    assert re.search(r"\nint fxstrip_sel = FXSTRIP_SEL_OFF, fxstrip_d3 = 0;", tris)
    assert re.search(r"\nunsigned long fxstrip_fans, fxstrip_fanned, fxstrip_xties, fxstrip_xareas,"
                     r" fxstrip_xculls;", tris)


LAST_FRAME = ("strip last frame: swap %lu sent %lu of %lu listed triangles in %lu fan(s)"
              " and %lu in %lu strip(s)")
LAST_FRAME_ARGS = ["fxstrip_swaps", "fxstrip_frame.fanned", "fxstrip_frame.tris", "fxstrip_frame.fans",
                   "fxstrip_frame.stripped", "fxstrip_frame.strips"]
FRAME_FIELDS = {"tris": "fxstrip_tris", "fanned": "fxstrip_fanned", "fans": "fxstrip_fans",
                "stripped": "fxstrip_stripped", "strips": "fxstrip_strips"}


def _log_calls(code, prefix):
    """(format, [args]) of every rgl_log call whose joined format string starts with `prefix`"""
    calls = []
    for m in re.finditer(r"\brgl_log\(", code):
        i, fmt = m.end(), ""
        while True:
            lit = re.compile(r'\s*"((?:[^"\\]|\\.)*)"').match(code, i)
            if not lit:
                break
            fmt += lit.group(1)
            i = lit.end()
        if not fmt.startswith(prefix):
            continue
        end = code.index(");", i)
        args = [a.strip() for a in code[i:end].split(",")]
        assert args[0] == "", f"rgl_log({prefix}...): the format is not followed by its arguments"
        calls.append((fmt, args[1:], m.start()))
    return calls


def test_the_last_whole_frame_is_counted_at_every_swap_and_logged(br):
    """xstrips3: the gate ties each picture to the fans of the frame it shows, not to a whole process"""
    api = _code(_src(br, "fxapi.c"))
    swap = _func(api, "fxMesaSwapBuffers")
    assert re.match(r"\nvoid GLAPIENTRY\nfxMesaSwapBuffers\(void\)\s*\{\s*if \(fxstrip_min\)\s*"
                    r"fxstrip_frame_mark\(\);", swap), \
        "fxMesaSwapBuffers' first statement marks the frame while strips are on"
    assert api.count("fxstrip_frame_mark()") == 1, "the frame is marked in one place: the swap"
    # fxMesaSwapBuffers is the ICD's only buffer swap (fxg.c's trap_grBufferSwap only forwards it),
    # so no frame is closed without a mark - a swap elsewhere would merge two frames' counts
    hits = fss.files_containing(br[0], br[1], "grBufferSwap(", ["src/mesa/drivers"])
    assert set(hits) <= {GL + "fxapi.c", GL + "fxg.c"}, f"grBufferSwap( is called in {hits}"
    at = api.index(swap)
    sites = [m.start() for m in re.finditer(r"\bgrBufferSwap\(", api)]
    assert sites and all(at <= i < at + len(swap) for i in sites), \
        "every grBufferSwap in fxapi.c is inside fxMesaSwapBuffers, after the mark"
    trap = _code(_src(br, "fxg.c"))
    assert re.findall(r"\bgrBufferSwap\(", trap) == ["grBufferSwap("]
    assert re.search(r"trap_grBufferSwap \(FxU32 swap_interval\)\s*\{.*?\bgrBufferSwap\(swap_interval\);",
                     trap, re.S), "fxg.c's one call is the trap forwarding its own argument"
    assert re.search(r"typedef struct \{\s*unsigned long tris, fanned, fans, stripped, strips;\s*\}"
                     r"\s*fxstrip_count;", api)
    assert re.search(r"static fxstrip_count fxstrip_atswap, fxstrip_frame;", api)
    assert re.search(r"static unsigned long fxstrip_swaps;", api)
    mark = _func(api, "fxstrip_frame_mark")
    subs = []
    for f, counter in FRAME_FIELDS.items():
        assert re.search(r"\bnow\." + f + r" = " + counter + r";", mark), f"now.{f} is not {counter}"
        m = re.search(r"\bfxstrip_frame\." + f + r" = now\." + f + r" - fxstrip_atswap\." + f + r";", mark)
        assert m, f"fxstrip_frame.{f} is not the counter now less at the last swap"
        subs.append(m.start())
    i_keep = mark.index("fxstrip_atswap = now;")
    assert i_keep > max(subs), "the last swap's counts are replaced only after the frame is taken"
    assert "fxstrip_swaps++;" in mark, "the swaps are counted"
    clean = _func(api, "cleangraphics")
    lines = _log_calls(clean, "strip last frame:")
    assert len(lines) == 1, "the win32 exit log prints the last frame once"
    fmt, args, i_line = lines[0]
    assert fmt == LAST_FRAME, f"the last-frame line changed: {fmt!r} (the gate's xssum.py parses it)"
    assert args == LAST_FRAME_ARGS, f"its arguments changed or moved: {args}"
    assert fmt.count("%lu") == len(args)
    assert re.search(r"if \(fxstrip_min\)\s*$", clean[:i_line]), "printed only while a builder ran"
    totals = _log_calls(clean, "strip totals:")
    assert len(totals) == 1 and totals[0][2] < i_line, "beside the process totals, after them"
    assert i_line < clean.index("fxMesaDestroyContext("), "printed before the context is destroyed"


def test_the_capability_markers_are_untouched(br):
    base = _base(br[0])
    if base is None:
        pytest.skip(f"{br[0]} has none of {BASES}: fxcaps.h / fxdoom3.h were NOT compared")
    for name in ("fxcaps.h", "fxdoom3.h"):
        assert _src(br, name) == fss.show(br[0], base, GL + name), \
            f"{name} changed: a candidate declares no capability (caps are declared at a release)"
