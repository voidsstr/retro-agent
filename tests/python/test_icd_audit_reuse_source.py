"""voodoo-cleanroom ICD 0.1.94: source invariants for the fixes to the 0.1.93
audit's "reuse" group (RETROGL_TNL_COMPACT in tnl/t_array_api.c, the DOT3 skip
in drivers/glide/fxtris.c, the per-vertex DOT3 array in fxsetup.c) - fork
retro3dfx-gl, branch retro3dfx-094-reuse.

  - the compaction's scratch grows and the DOT3 per-vertex array never keep a
    pointer across a failed _mesa_realloc (which frees the old block even when
    it fails: a use-after-free and a double free, the audit's major finding).
    The behaviour is proven on the true code by test_icd_compact_real_mesa.py;
    this file pins the source shape, including fxsetup.c, which that harness
    does not run;
  - the compaction's sums are 64-bit (the 32-bit index sum wrapped after about
    an hour of DOOM 3), counted only for draws really compacted, declared the
    same in fxapi.c's block-scope extern (the compiler cannot check that) and
    printed as doubles, never %lu / %llu (Windows 98 / XP msvcrt);
  - the gather copies 4/8/12/16-byte elements without an out-of-line call per
    vertex;
  - a dropped DOT3/cube draw (FXD3S_SKIP) returns right after the
    classification, before fxSetupFXUnits downloads its textures, leaving the
    state bits pending for the next drawn draw;
  - the 3dfx Control Panel no longer claims a dropped draw costs no CPU work.

The compaction checks hold for each of its bodies: tnl_compact_drawelements up to
ICD 0.1.104 (and on the texround candidate); in a tree with the 0.1.105
candidate RETROGL_COMPACT2 (fork branch retro3dfx-0105-compact2) that name is a
dispatcher, and the bodies are 0.1.104's, renamed tnl_compact_drawelements_0104,
and tnl_compact2_drawelements, whose gather copies live in tnlc_gather2 - one
data grow each, so the region holds a sixth tnlc_realloc.

Which clone runs these checks is decided by the clone's git HISTORY, not by
looking for the fix (icd_fork_history.py): a clone at or after fork 6caafb4 /
56d102b (by ancestry, or a commit carrying either's subject) runs them, so a
later merge that loses tnlc_realloc FAILS here instead of skipping - the review
of 2026-12-16 found the old gate (`tnlc_realloc(` in the file) made every guard
skip when the fix was reverted. A clone before the fix (fork master, 0.1.93 r10)
skips loudly.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import icd_fork_history as ifh  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa"))
PANEL = ROOT / "scripts" / "3dfx" / "3dfxctl" / "ctl_logic.h"


def _api_text(c):
    return (c / "tnl" / "t_array_api.c").read_text(errors="replace")


def _mesa():
    c, why = ifh.pick_clone(CANDIDATES, ifh.AUDIT_FIXES,
                            exists=lambda c: (c / "tnl" / "t_array_api.c").is_file(),
                            probe=lambda c: "tnlc_realloc(" in _api_text(c))
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone is at or after {ifh.AUDIT_FIXES['name']} by its "
                    f"git history ({why}) - these checks did NOT run")
    return c


def _read(rel):
    return (_mesa() / rel).read_text(errors="replace")


def _code(src):
    """src without comments (a comment may name what the code must not do)"""
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    return re.sub(r"//[^\n]*", " ", src)


def _func_body(src, name):
    """the definition of `name` (a call is not followed by a brace)"""
    m = re.search(r"\b%s\s*\([^;{]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _bodies(api):
    """the compaction's bodies: tnl_compact_drawelements (0.1.92 .. 0.1.104, and the 0.1.105
    texround candidate), or - in a tree with the 0.1.105 candidate RETROGL_COMPACT2, where that
    name dispatches - 0.1.104's renamed tnl_compact_drawelements_0104 and
    tnl_compact2_drawelements"""
    if re.search(r"^tnl_compact2_drawelements\s*\(", api, re.M):
        return ("tnl_compact_drawelements_0104", "tnl_compact2_drawelements")
    return ("tnl_compact_drawelements",)


def test_no_scratch_grow_keeps_a_pointer_across_a_failed_mesa_realloc():
    api = _code(_read("tnl/t_array_api.c"))
    helper = _func_body(api, "tnlc_realloc")
    m = helper.index("_mesa_malloc(newsize)")
    ret = helper.index("return NULL;")
    free = helper.index("_mesa_free(old)")
    assert m < ret < free, "on a failed malloc the old block must be returned to the caller untouched"
    assert "_mesa_realloc" not in helper
    bodies = _bodies(api)
    for fn in ("tnlc_grow", "tnlc_grow_map", "tnl_compact_drawelements",
               *(b for b in bodies if b != "tnl_compact_drawelements")):
        body = _func_body(api, fn)
        assert "_mesa_realloc(" not in body, f"{fn} calls _mesa_realloc (frees the old block on failure)"
    # all the grows go through the helper: tnlc_grow's, tnlc_grow_map's two and one data grow
    # per compaction body (four grows; five with RETROGL_COMPACT2's second body)
    for fn, n in (("tnlc_grow", 1), ("tnlc_grow_map", 2), *((b, 1) for b in bodies)):
        assert _func_body(api, fn).count("tnlc_realloc(") == n, fn
    for b in bodies:
        assert re.search(r"\(GLubyte \*\) tnlc_realloc\(tnlc\.data\[\w+\], tnlc\.datasize\[\w+\], "
                         r"esz \* lim\);", _func_body(api, b)), f"{b}: its data grow"
    region = api[api.index("int tnl_compact_mode = -1;"):]
    region = region[:region.index("_tnl_DrawElements(")]
    assert region.count("tnlc_realloc(") == 4 + len(bodies), \
        "the definition and the grows (four, or five with RETROGL_COMPACT2)"


def test_the_dot3_per_vertex_array_keeps_no_freed_pointer():
    """This branch's fix keeps the _mesa_realloc call and stores what it returns
    (a NULL drops the freed block). The palette track (retro3dfx-094-palette)
    fixes the same finding by moving the grow out of fxd3PaletteForDraw
    (fxd3pal.h fxd3p_col_grow: a new block before the old one is freed - its
    own tests cover it); merged with that track, fxd3PaletteForDraw calls no
    _mesa_realloc at all, which keeps no freed pointer either. Any
    _mesa_realloc left in it must have this branch's shape."""
    pal = _code(_func_body(_read("drivers/glide/fxsetup.c"), "fxd3PaletteForDraw"))
    if "_mesa_realloc(" not in pal:
        assert "fxd3_col_data" in pal, "the per-vertex array is still fxd3PaletteForDraw's"
        return
    i = pal.index("_mesa_realloc(fxd3_col_data")
    after = pal[i:i + 600]
    assert re.search(r"fxd3_col_data\s*=\s*q;\s*fxd3_col_size\s*=\s*q\s*\?\s*want\s*:\s*0;", after), \
        "a failed grow must drop the (already freed) pointer and its size"
    assert not re.search(r"if\s*\(\s*q\s*\)\s*\{", after), "the 0.1.93 shape kept the freed block on failure"
    assert re.search(r"if\s*\(\s*fxd3_col_data\s*&&\s*count\s*<=\s*fxd3_col_size\s*\)", pal), \
        "the per-vertex term is skipped while the array is empty"


def test_the_compaction_sums_are_64_bit_and_printed_without_lu():
    api = _code(_read("tnl/t_array_api.c"))
    assert re.search(r"^unsigned long long tnl_compact_n\[5\];", api, re.M)
    assert re.search(r"^unsigned long long tnl_compact_idx, tnl_compact_uniq, tnl_compact_range;",
                     api, re.M)
    fxapi = _code(_read("drivers/glide/fxapi.c"))
    assert "extern unsigned long long tnl_compact_n[5];" in fxapi
    assert "extern unsigned long long tnl_compact_idx, tnl_compact_uniq, tnl_compact_range;" in fxapi
    assert not re.search(r"extern unsigned long tnl_compact", fxapi), "a 32-bit extern of a 64-bit counter"
    i = fxapi.index('rgl_log("tnl compact totals:')
    call = fxapi[i:fxapi.index(");", i)]
    fmt = "".join(re.findall(r'"((?:[^"\\\n]|\\.)*)"', call[:call.index("tnl_compact_mode,")]))
    assert "%lu" not in fmt and "%llu" not in fmt and "%I64" not in fmt
    assert fmt.count("%.0f") == 8, fmt
    for v in ("tnl_compact_n[0]", "tnl_compact_n[1]", "tnl_compact_n[2]", "tnl_compact_n[4]",
              "tnl_compact_n[3]", "tnl_compact_idx", "tnl_compact_uniq", "tnl_compact_range"):
        assert f"(double) {v}" in call, v


def test_the_sums_count_only_draws_that_were_compacted():
    api = _code(_read("tnl/t_array_api.c"))
    for b in _bodies(api):                      # each compaction body counts its own draws
        body = _func_body(api, b)
        adds = [m.start() for m in re.finditer(r"tnl_compact_idx \+=", body)]
        assert len(adds) == 2, f"{b}: one add in the rebase, one in the gather"
        rebase, gather = body.index("tnl_compact_n[1]++"), body.index("tnl_compact_n[2]++")
        assert rebase < adds[0] < gather < adds[1], b
        assert "return GL_FALSE" not in body[adds[1]:], \
            f"{b}: a gather that declines after the add was counted"
        assert body.rindex("return GL_FALSE", 0, gather) < gather, b


def test_the_gather_copies_without_a_call_per_vertex():
    api = _code(_read("tnl/t_array_api.c"))
    bodies = _bodies(api)
    if "tnl_compact2_drawelements" in bodies:
        # RETROGL_COMPACT2's gather copies in tnlc_gather2, block by block, with its own macro
        c2 = _func_body(api, "tnl_compact2_drawelements")
        assert c2.count("tnlc_gather2(") == 2 and "_mesa_memcpy(" not in c2, \
            "the candidate's gathers go through tnlc_gather2"
        g = _func_body(api, "tnlc_gather2")
        sw = g[g.index("switch (esz)"):]
        for n in (4, 8, 12, 16):
            assert re.search(r"case %d:\s*TNLC_GATHER2\(%d\);\s*break;" % (n, n), sw), n
        assert "_mesa_memcpy(" in sw[sw.index("default:"):], "other sizes keep the call"
        assert sw.count("_mesa_memcpy(") == 1, "only the default case calls"
        assert ("__builtin_memcpy(dst + j * (N), base + (GLsizeiptr) src[j] * sb, (N))"
                in g[g.index("#define TNLC_GATHER2(N)"):g.index("switch (esz)")])
        assert "#undef TNLC_GATHER2" in g
    body = _func_body(api, bodies[0])           # 0.1.104's gather (the _0104 body under COMPACT2)
    sw = body[body.index("switch (esz)"):]
    sw = sw[:sw.index("a[k]->Ptr = tnlc.data[k];")]
    for n in (4, 8, 12, 16):
        assert re.search(r"case %d:\s*TNLC_GATHER\(%d\);\s*break;" % (n, n), sw), n
    default = sw[sw.index("default:"):]
    assert "_mesa_memcpy(" in default, "other sizes keep the call"
    assert sw.count("_mesa_memcpy(") == 1, "only the default case calls"
    raw = _read("tnl/t_array_api.c")
    macro = raw[raw.index("#define TNLC_GATHER(N)"):]
    macro = macro[:macro.index("switch (esz)")]
    assert "__builtin_memcpy(dst + j * (N), base + (GLsizeiptr) tnlc.src[j] * sb, (N))" in macro
    assert "#undef TNLC_GATHER" in raw


def test_a_dropped_draw_is_dropped_before_its_units_are_set_up():
    run = _code(_func_body(_read("drivers/glide/fxtris.c"), "fxRunPipeline"))
    hw = run.index("fxCheckIsInHardware(ctx)")
    skip = run.index("fxMesa->d3state == FXD3S_SKIP")
    units = run.index("fxSetupFXUnits(ctx)")
    consumed = run.index("fxMesa->new_gl_state = 0")
    tnl = run.index("_tnl_run_pipeline")
    assert hw < skip < units < consumed < tnl, \
        "classify, drop, then set the units up, consume the state, and run T&L"
    block = run[skip:run.index("return;", skip)]
    assert "new_gl_state" not in block and "new_state" not in block, \
        "a dropped draw must leave the state pending for the next drawn draw"
    for c in ("fxd3_skipped++", "fxd3_nopal++", "fxcm_skipped++"):
        assert c in block, c


def test_the_panel_says_what_a_dropped_draw_still_costs():
    panel = PANEL.read_text(errors="replace")
    assert "before any CPU work" not in panel and "costs no CPU time" not in panel
    assert "Skip drops the bump pass before it is transformed or drawn" in panel
    assert "it is dropped before it is transformed." in panel
