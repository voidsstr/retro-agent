"""voodoo-cleanroom ICD 0.1.95: the vertex-buffer guard and RETROGL_VBO, tied to
the TRUE source (fork retro3dfx-gl: src/mesa/tnl/t_vboguard.h - the decisions;
tnl/t_array_api.c - the guard at the three draw entry points; the fx driver -
fxsetup.c reads the switch, fxdd.c offers or withholds
GL_ARB_vertex_buffer_object, fxapi.c logs, fxcaps.h declares the values).

tests/native/test_icd_vboguard.c proves the decisions in t_vboguard.h and
tests/python/test_icd_vboguard_real_mesa.py runs the whole t_array_api.c over
buffers whose stores end at a PROT_NONE page. This file pins what those cannot
see: the pin is the header byte for byte; the guard runs before every array
path of every entry point and every way out puts the arrays back; the switched
arrays read Mesa's own current-value storage with the fallbacks' types
(array_cache/ac_context.c _ac_fallbacks_init), after a flush, with the
loopback's functions rebuilt; the switch is read once with the others, after
RETROGL_EMULATE's scope, and the extension is offered only behind it; the
capability markers are words the parser reads; the switch, the first event and
the totals reach C:\\retrogl.log without %llu (Windows 98 / XP msvcrt).
The 0.1.95 review (fork d966fc8) added: glDrawRangeElements' range path reads
[0, the largest index] when an array is in a buffer object and checks exactly
that; Mesa's GL_BOOLEAN edge-flag array is imported as unsigned bytes
(array_cache/ac_import.c - Mesa 6.2 called a NULL translate function for it);
a restore forgets the switched arrays; the reuse log says nothing can be keyed
while vertex buffers are withheld.

Which clone runs these is decided by its git HISTORY (icd_fork_history.py
VBOGUARD_REVIEW), so a merge that loses the guard or its review fixes FAILS
here instead of skipping.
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
PIN = ROOT / "tests" / "native" / "t_vboguard_pin.h"


def _mesa():
    d, why = ifh.pick_clone(
        CANDIDATES, ifh.VBOGUARD_REVIEW,
        exists=lambda p: (p / "tnl" / "t_array_api.c").is_file(),
        probe=lambda p: "ui_indices, &top)" in (p / "tnl" / "t_array_api.c").read_text(errors="replace"))
    if d is None:
        pytest.skip(f"no retro3dfx-gl clone carries {ifh.VBOGUARD_REVIEW['name']} by its git history "
                    f"({why}) - the ICD 0.1.95 vertex-buffer guard source checks did NOT run")
    return d


def _read(rel):
    return (_mesa() / rel).read_text(errors="replace")


def _code(src):
    """src without comments (a call named in a comment is not a call)."""
    return re.sub(r"/\*.*?\*/", "", src, flags=re.S)


def _func_body(src, name):
    m = re.search(r"\b%s\s*\([^;{]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _strings(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.findall(r'"((?:[^"\\\n]|\\.)*)"', src)


def test_the_pin_is_the_fork_header_byte_for_byte():
    assert PIN.read_bytes() == (_mesa() / "tnl" / "t_vboguard.h").read_bytes(), \
        "tests/native/t_vboguard_pin.h differs from the fork's tnl/t_vboguard.h - copy it again"


def test_the_header_is_pure_c():
    """The host tests compile it as it is: no GL header, no Mesa type."""
    hdr = _code(_read("tnl/t_vboguard.h"))
    assert not re.search(r"#\s*include", hdr)
    assert not re.search(r"\bGL[a-z]+\b|\bgl_[a-z_]+\b", hdr)


ENTRY = {"_tnl_DrawArrays": "tnlv_guard(", "_tnl_DrawRangeElements": "tnlv_guard_elts(",
         "_tnl_DrawElements": "tnlv_guard_elts("}
READS = ("fallback_drawarrays(", "fallback_drawelements(", "_tnl_draw_range_elements(",
         "_tnl_vb_bind_arrays(", "tnl_compact_drawelements(")


@pytest.mark.parametrize("fn", sorted(ENTRY))
def test_the_guard_runs_before_every_read_and_every_way_out_restores(fn):
    body = _code(_func_body(_read("tnl/t_array_api.c"), fn))
    g = body.index(ENTRY[fn])
    # a LOCKED range (glLockArraysEXT) is imported once for every draw inside it and
    # is not checked: _tnl_DrawElements' chain starts with that branch
    unlocked = body
    lk = body.find("if (ctx->Array.LockCount) {")
    if 0 <= lk < g:
        i, depth = body.index("{", lk) + 1, 1
        while depth:
            depth += {"{": 1, "}": -1}.get(body[i], 0)
            i += 1
        unlocked = body[:lk] + " " * (i - lk) + body[i:]
    for r in READS:
        i = unlocked.find(r)
        if i >= 0:
            assert g < i, f"{fn}: {r} comes before the vertex-buffer guard"
    # every return after the guard: the DROP return, or one right after a restore
    after = body[g:]
    for m in re.finditer(r"\breturn\s*;", after):
        before = after[:m.start()].rstrip()
        assert before.endswith("tnlv_restore(ctx);") or before.endswith("== TNLV_DROP)"), \
            f"{fn}: a way out after the guard does not put the arrays back:\n{before[-200:]}"
    assert body.rstrip()[:-1].rstrip().endswith("tnlv_restore(ctx);"), \
        f"{fn} must end by putting the arrays back"
    # a locked range is imported once for every draw inside it: not checked -
    # the guard is either behind !LockCount or in the else of the locked branch
    assert re.search(r"!ctx->Array\.LockCount", body[max(0, g - 200):g + 80]) or 0 <= lk < g, \
        f"{fn}: the guard is for unlocked draws"


def test_drawelements_runs_the_guard_as_a_link_of_its_chain():
    """In _tnl_DrawElements the guard sits between the locked branch and the
    compaction, so a dropped draw reaches neither the compaction nor Mesa."""
    body = _code(_func_body(_read("tnl/t_array_api.c"), "_tnl_DrawElements"))
    m = re.search(r"else if \(tnlv_guard_elts\( ctx, count, ui_indices, NULL \) == TNLV_DROP\) \{\s*\}"
                  r"\s*else if \(tnl_compact_drawelements\(", body)
    assert m, "lock -> guard (drop: nothing) -> compaction -> Mesa"


def test_drawarrays_guards_only_a_real_range():
    body = _code(_func_body(_read("tnl/t_array_api.c"), "_tnl_DrawArrays"))
    assert re.search(r"count > 0\s*&& tnlv_guard\(ctx, start < 0 \? ~0u : \(GLuint\) start "
                     r"\+ \(GLuint\) count - 1u\)", body), \
        "count 0 reads nothing; a negative start reads before any buffer"


def test_drawrangeelements_checks_what_its_path_reads():
    """The range path reads [0, top]: top = the largest index when an array is
    in a buffer object (the guard found it and checked exactly that), else
    Mesa's end (client arrays: Mesa's own path). eac2117 checked [0, max(end,
    largest index)] and so dropped a legal end past a buffer whose indices all
    lie inside it (0.1.95 review)."""
    body = _code(_func_body(_read("tnl/t_array_api.c"), "_tnl_DrawRangeElements"))
    assert re.search(r"GLuint top = end;", body), "client arrays: Mesa's [0, end]"
    assert re.search(r"tnlv_guard_elts\(ctx, count, ui_indices, &top\) == TNLV_DROP\)", body)
    assert re.search(r"else if \(start == 0 && end < ctx->Const\.MaxArrayLockSize\s*"
                     r"&& top < ctx->Const\.MaxArrayLockSize\) \{", body), \
        "a top too big for one vertex buffer takes the loopback"
    assert re.search(r"_tnl_draw_range_elements\( ctx, mode, top \+ 1, count, ui_indices,", body)
    assert "end + 1" not in body, "the unlocked range path imports [0, top]"
    elts = _func_body(_code(_read("tnl/t_array_api.c")), "tnlv_guard_elts")
    assert "GLuint hi = 0;" in elts and re.search(r"if \(top\)\s*\*top = hi;", elts), \
        "hi = the largest index alone, handed back only to glDrawRangeElements"
    assert elts.index("if (!tnlv_any(ctx))") < elts.index("*top = hi;"), \
        "with no array in a buffer object top stays Mesa's end"


def test_the_switched_arrays_read_mesas_current_values_like_the_fallbacks():
    """_ac_fallbacks_init (array_cache/ac_context.c) points a disabled array at
    the same storage with the same types; the guard must agree."""
    api = _code(_read("tnl/t_array_api.c"))
    body = _func_body(api, "tnlv_arrays")
    want = [
        (r"&ctx->Array\.Vertex, NULL, GL_FLOAT", None),
        (r"&ctx->Array\.Normal, ctx->Current\.Attrib\[VERT_ATTRIB_NORMAL\], GL_FLOAT", "Normal"),
        (r"&ctx->Array\.Color, ctx->Current\.Attrib\[VERT_ATTRIB_COLOR0\], GL_FLOAT", "Color"),
        (r"&ctx->Array\.SecondaryColor, ctx->Current\.Attrib\[VERT_ATTRIB_COLOR1\], GL_FLOAT",
         "SecondaryColor"),
        (r"&ctx->Array\.FogCoord, &ctx->Current\.Attrib\[VERT_ATTRIB_FOG\]\[0\], GL_FLOAT",
         "FogCoord"),
        (r"&ctx->Array\.Index, &ctx->Current\.Index, GL_FLOAT", "Index"),
        (r"&ctx->Array\.EdgeFlag, &ctx->Current\.EdgeFlag, GL_UNSIGNED_BYTE", "EdgeFlag"),
        (r"&ctx->Array\.TexCoord\[i\], ctx->Current\.Attrib\[VERT_ATTRIB_TEX0 \+ i\], GL_FLOAT",
         "TexCoord"),
    ]
    for rx, _ in want:
        assert re.search(r"TNLV_A\(" + rx + r"\)", body), rx
    fb = _code(_read("array_cache/ac_context.c"))
    for typ, field in (("GL_FLOAT", "Normal"), ("GL_FLOAT", "Color"), ("GL_FLOAT", "SecondaryColor"),
                       ("GL_FLOAT", "FogCoord"), ("GL_FLOAT", "Index"),
                       ("GL_UNSIGNED_BYTE", "EdgeFlag")):
        cl = re.search(r"cl = &ac->Fallback\.%s;(.*?)(?=cl = &ac->Fallback|\Z)" % field, fb, re.S)
        assert cl and f"cl->Type = {typ};" in cl.group(1), f"Mesa's fallback {field} type is {typ}"
    assert re.search(r"cl->Ptr = \(GLubyte \*\) &ctx->Current\.Index;", fb)
    assert re.search(r"cl->Ptr = \(GLubyte \*\) &ctx->Current\.EdgeFlag;", fb)


def test_a_switch_flushes_and_rebuilds_the_loopback_and_a_restore_rebuilds_again():
    api = _code(_read("tnl/t_array_api.c"))
    guard = _func_body(api, "tnlv_guard")
    for field in ("x->Ptr = cur[k];", "x->Type = type[k];", "x->Stride = 0;", "x->StrideB = 0;",
                  "x->Normalized = GL_FALSE;", "x->BufferObj = ctx->Array.NullBufferObj;"):
        assert field in guard, field
    tail = guard[guard.index("if (tnlv.n) {", guard.index("x->BufferObj")):]
    assert re.search(r"FLUSH_CURRENT\(ctx, 0\);\s*_ae_invalidate_state\(ctx, ~0u\);", tail), \
        "the current values flushed before any path reads them, then the loopback rebuilt"
    # the position is checked first: a drop leaves nothing switched
    assert re.search(r"if \(what == TNLV_DROP\) \{\s*tnlv_restore\(ctx\);", guard)
    restore = _func_body(api, "tnlv_restore")
    assert re.search(r"\*tnlv\.a\[i\] = tnlv\.saved\[i\];", restore)
    assert "_ae_invalidate_state(ctx, ~0u);" in restore
    # only buffer objects are checked, from their size NOW
    assert re.search(r"if \(!x->Enabled \|\| !b \|\| !b->Name\)\s*continue;", guard)
    assert "tnlv_check(b->Name, b->Data != NULL, (tnlv_u64) b->Size," in guard
    assert "_MaxElement" not in api.split("tnl_vboguard_n[2];", 1)[1].split("tnl_compact_mode", 1)[0], \
        "the guard must not use Mesa's stale, wrapping _MaxElement"


def test_the_switch_is_read_once_after_the_emulation_scope():
    setup = _read("drivers/glide/fxsetup.c")
    body = _func_body(setup, "fxDoom3ReadSwitches")
    m = re.search(r'fxvbo_cfg\s*=\s*tnlv_vbo_mode\(getenv\("RETROGL_VBO"\),\s*&fxvbo_known\);'
                  r'\s*fxvbo_offered\s*=\s*tnlv_vbo_advertised\(fxvbo_cfg,\s*fxem_scope\);', body)
    assert m, "the value, then whether this process is offered vertex buffers"
    assert body.index("fxem_scope = fxem_in_scope(") < m.start()
    assert re.search(r"^int fxvbo_cfg = TNLV_VBO_DOOM3;", setup, re.M)
    assert re.search(r"^int fxvbo_offered = 1;", setup, re.M)
    drv = _read("drivers/glide/fxdrv.h")
    for v in ("fxvbo_known", "fxvbo_cfg", "fxvbo_offered"):
        assert re.search(r"^extern int %s;" % v, drv, re.M), v
    assert '#include "tnl/t_vboguard.h"' in drv
    mode = _func_body(_read("tnl/t_vboguard.h"), "tnlv_vbo_mode")
    assert "int mode = TNLV_VBO_DOOM3" in mode, "an unknown value must mean the default"


def test_the_extension_is_offered_only_behind_the_switch():
    dd = _code(_read("drivers/glide/fxdd.c"))
    calls = [m.start() for m in re.finditer(r'_mesa_enable_extension\(ctx, "GL_ARB_vertex_buffer_object"\)', dd)]
    assert len(calls) == 1, "one place offers it"
    before = dd[:calls[0]].rstrip()
    assert before.endswith("if (fxvbo_offered)"), "behind RETROGL_VBO"
    init = _func_body(dd, "fxDDInitExtensions")
    assert init.index("fxDoom3ReadSwitches();") < init.index('"GL_ARB_vertex_buffer_object"'), \
        "the switch is read before it is consulted"


def test_the_capability_markers_are_values_the_parser_knows():
    caps = [s for s in _strings(_read("drivers/glide/fxcaps.h")) if "RETROGL_VBO" in s]
    assert set(caps) == {"RETROGL_CAP:RETROGL_VBO=0", "RETROGL_CAP:RETROGL_VBO=doom3",
                         "RETROGL_CAP:RETROGL_VBO=1", "RETROGL_DEFAULT:RETROGL_VBO=doom3"}, caps
    words = set(re.findall(r'tnlv_word\(e, "([^"]*)"\)',
                           _func_body(_read("tnl/t_vboguard.h"), "tnlv_vbo_mode")))
    for m in caps:
        assert m.split("=", 1)[1] in words, m


def test_the_switch_the_first_event_and_the_totals_are_logged():
    api = _read("drivers/glide/fxapi.c")
    code = _code(api)
    assert "tnl_vboguard_note = fx_vboguard_note;" in code, "the first event of each kind is named"
    assert re.search(r'rgl_log\("vbo: RETROGL_VBO=%s%s -> GL_ARB_vertex_buffer_object %s this process',
                     code)
    assert re.search(r'rgl_log\("vbo guard totals: ', code)
    note = _func_body(code, "fx_vboguard_note")
    assert "rgl_log(" in note and "%llu" not in note
    tot = code[code.index('rgl_log("vbo guard totals: '):]
    tot = tot[:tot.index(");") + 2]
    assert "%llu" not in tot and "(double) tnl_vboguard_n[0]" in tot and "(double) tnl_vboguard_n[1]" in tot, \
        "64-bit counters printed as doubles: the msvcrt of Windows 98 / XP has no %llu"
    t_api = _code(_read("tnl/t_array_api.c"))
    assert re.search(r"^unsigned long long tnl_vboguard_n\[2\];", t_api, re.M)
    hdr = _code(_read("tnl/t_vboguard.h"))
    assert re.search(r"extern unsigned long long tnl_vboguard_n\[2\];", hdr)


def test_a_restore_forgets_the_switched_arrays():
    """A restore that kept its count would copy the first draw's saved arrays
    back over the application's next pointers (review mutation; harness X3)."""
    restore = _func_body(_code(_read("tnl/t_array_api.c")), "tnlv_restore")
    assert re.search(r"tnlv\.n = 0;", restore)


def test_an_edge_flag_array_of_mesas_gl_boolean_is_imported_as_bytes():
    """glEdgeFlagPointer stores Mesa's private GL_BOOLEAN (0x9999, main/varray.c);
    the import asks for GL_UNSIGNED_BYTE, and _math_trans_1ub's table has no
    entry at TYPE_IDX(0x9999) = 9: Mesa 6.2 called a NULL function for every
    edge-flag array drawn unfilled. tests/native/harness/icd_edgeflag_real.c
    runs the true file."""
    varray = _code(_read("main/varray.c"))
    assert re.search(r"#define GL_BOOLEAN 0x9999", _read("main/varray.c"))
    assert re.search(r"sizeof\(GLboolean\), 1, GL_BOOLEAN, stride", varray), \
        "the type glEdgeFlagPointer stores"
    reset = _func_body(_code(_read("array_cache/ac_import.c")), "reset_edgeflag")
    m = re.search(r"ac->Raw\.EdgeFlag = ctx->Array\.EdgeFlag;\s*"
                  r"if \(ac->Raw\.EdgeFlag\.Type == 0x9999\)\s*"
                  r"ac->Raw\.EdgeFlag\.Type = GL_UNSIGNED_BYTE;\s*"
                  r"STRIDE_ARRAY\(ac->Raw\.EdgeFlag, ac->start\);", reset)
    assert m, "the copy is retyped (never the application's own array), before the stride"
    hdr = _code(_read("tnl/t_vboguard.h"))
    assert re.search(r"case 0x9999u: return 1;", _func_body(hdr, "tnlv_type_size")), \
        "and the guard sizes it a byte"


def test_the_creation_log_says_which_way_vertex_buffers_went_and_what_reuse_can_do():
    """With vertex buffers withheld RETROGL_TNL_REUSE keys nothing (it keys
    only buffer-object vertices): the log must not say it is simply on
    (review M9: no test looked at the direction of either line)."""
    code = _code(_read("drivers/glide/fxapi.c"))
    assert re.search(r'fxvbo_offered \? "OFFERED to" : "WITHHELD from"', code)
    reuse = code[code.index('rgl_log("tnl reuse: RETROGL_TNL_REUSE='):]
    reuse = reuse[:reuse.index(");\n") + 2]
    i = reuse.index("tnl_reuse_mode > 0 && !fxvbo_offered")
    assert "nothing can be keyed" in reuse[i:] and \
        reuse.index("nothing can be keyed") < reuse.index("reuses that"), \
        "withheld first, then on, then off"
