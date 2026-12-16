"""voodoo-cleanroom ICD 0.1.93: DOOM 3-class features (fork retro3dfx-gl, branch
retro3dfx-093, src/mesa/drivers/glide/fxdoom3.h + fxcaps.h).

DOOM 3 1.3 refuses to start without GL_ARB_texture_cube_map and
GL_ARB_texture_env_dot3; the VSA-100 has neither. 0.1.93 advertises both to
doom3*.exe only (RETROGL_EMULATE), draws DOOM 3's bump pass with a per-draw
N.L palette (RETROGL_DOT3), stores cube faces for that lookup and drops other
cube draws before T&L (RETROGL_CUBEMAP), emulates GL_EXT_stencil_two_side by
walking one transform twice (RETROGL_STENCIL2S), maps a constant polygon
offset to the chip's depth bias (RETROGL_ZBIAS), stops glPrioritizeTextures
dirtying texture state with no driver hook, and declares per-value
capability markers for the 3dfx Control Panel (fxcaps.h, research r10).

tests/native/test_icd_doom3.c proves the decisions. This file ties them to
the TRUE source in the fork clone: the pinned header, every switch read by
getenv (the panel's name check), every capability marker against its parser,
the marker prefix kept out of every other literal, the scope of the
extension advertisement, the order of the call sites, and the two Mesa-core
facts the design rests on. Skips loudly when no fork clone carries fxdoom3.h.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
NATIVE = ROOT / "tests" / "native"
PIN = NATIVE / "fxdoom3_pin.h"

# variable -> the fxdoom3.h function that parses it
PARSERS = {"RETROGL_EMULATE": "fxem_mode", "RETROGL_DOT3": "fxd3_mode",
           "RETROGL_CUBEMAP": "fxcm_mode", "RETROGL_STENCIL2S": "fxdm_onoff",
           "RETROGL_ZBIAS": "fxdm_onoff", "RETROGL_TNL_COMPACT": "fxdm_onoff"}
# [0.1.94] switches read in fxDoom3ReadSwitches but parsed in their own header:
# variable -> (header, parser); checked when the clone carries that header
# (tests/python/test_icd_d3palspeed_source.py has the rest of RETROGL_DOT3PAL)
OWN_HEADER_PARSERS = {"RETROGL_DOT3PAL": ("fxd3pal.h", "fxd3p_mode")}


def _glide_dir():
    d = next((p for p in CANDIDATES if (p / "fxdoom3.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone carrying fxdoom3.h (branch retro3dfx-093) - "
                    "the ICD 0.1.93 source checks did NOT run")
    return d


def _read(name):
    return (_glide_dir() / name).read_text(errors="replace")


def _parsers():
    """variable -> (header, parser): PARSERS from fxdoom3.h, plus each
    OWN_HEADER_PARSERS switch whose header this clone carries."""
    d = _glide_dir()
    out = {var: ("fxdoom3.h", fn) for var, fn in PARSERS.items()}
    for var, (hdr, fn) in OWN_HEADER_PARSERS.items():
        if (d / hdr).is_file():
            out[var] = (hdr, fn)
    return out


def _func_body(src, name):
    m = re.search(r"\b%s\s*\([^;{]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _live(src):
    """src without its `#if 0 ... #endif` regions (not nested): the first 0.1.93
    build put the extension block inside one, and a text check passed it."""
    out, depth = [], 0
    for ln in src.splitlines(keepends=True):
        t = ln.strip()
        if depth:
            if t.startswith("#if"):
                depth += 1
            elif t.startswith("#endif"):
                depth -= 1
            continue
        if re.match(r"#\s*if\s+0\b", t):
            depth = 1
            continue
        out.append(ln)
    return "".join(out)


def _strings(src):
    """C string literals, comments removed."""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    src = re.sub(r"//[^\n]*", "", src)
    return re.findall(r'"((?:[^"\\\n]|\\.)*)"', src)


def test_the_pin_is_the_fork_header_byte_for_byte():
    d = _glide_dir()
    assert PIN.read_bytes() == (d / "fxdoom3.h").read_bytes(), \
        "tests/native/fxdoom3_pin.h differs from the fork's fxdoom3.h - copy it again"


def test_every_switch_is_read_by_getenv_once_with_the_others():
    setup = _read("fxsetup.c")
    body = _func_body(setup, "fxDoom3ReadSwitches")
    for var in list(_parsers()) + ["RETROGL_AA_LOD_BIAS"]:
        assert re.search(r'\bgetenv\s*\(\s*"%s"\s*\)' % var, body), var
    # read once, inside the first board open, before the extension list
    reset = _func_body(setup, "fxSetupShadowReset")
    assert "fxDoom3ReadSwitches()" in reset
    exts = _live(_func_body(_read("fxdd.c"), "fxDDInitExtensions"))
    assert exts.index("fxDoom3ReadSwitches()") < exts.index("if (fxem_scope)")


def test_every_capability_marker_is_a_value_its_parser_knows():
    caps = _read("fxcaps.h")
    d3 = _read("fxdoom3.h")
    parsers = _parsers()
    markers = [s for s in _strings(caps) if s.startswith("RETROGL_")]
    assert "RETROGL_CAPS 1" in markers
    seen = {}
    for m in markers:
        if m == "RETROGL_CAPS 1":
            continue
        kind, rest = m.split(":", 1)
        assert kind in ("RETROGL_CAP", "RETROGL_DEFAULT"), m
        var, val = rest.split("=", 1)
        assert re.fullmatch(r"[A-Za-z0-9_.:=*+-]+", m), f"illegal character in {m}"
        assert len(m) <= 96, m
        seen.setdefault(var, set()).add((kind, val))
        if var == "RETROGL_AA_LOD_BIAS":
            # fxaalb_bias: "auto", "0", a number in [-2, 0], or "*" (any number)
            if val not in ("auto", "0", "*"):
                assert -2.0 <= float(val) <= 0.0, m
            continue
        if var not in parsers:
            continue
        hdr, fn = parsers[var]
        body = _func_body(_read(hdr), fn)
        if fn == "fxdm_onoff":
            words = set(re.findall(r'fxdm_word\(e, "([^"]*)"\)',
                                   _func_body(d3, "fxdm_on_word") + _func_body(d3, "fxdm_off_word")))
        else:
            words = set(re.findall(r'fxdm_word\(e, "([^"]*)"\)', body))
        assert val in words, f"{m}: '{val}' is not a word {fn} reads"
    for var in list(parsers) + ["RETROGL_AA_LOD_BIAS"]:
        kinds = seen.get(var, set())
        assert any(k == "RETROGL_DEFAULT" for k, _ in kinds), f"{var}: no default marker"
        assert sum(1 for k, _ in kinds if k == "RETROGL_CAP") >= 2, f"{var}: fewer than 2 choices"


def test_the_marker_prefixes_appear_in_no_other_literal():
    d = _glide_dir()
    for p in sorted(d.glob("*.[ch]")):
        if p.name == "fxcaps.h":
            continue
        for s in _strings(p.read_text(errors="replace")):
            assert "RETROGL_CAP" not in s and "RETROGL_DEFAULT:" not in s, \
                f"{p.name}: a literal carries a capability prefix: {s[:60]!r}"


def test_the_caps_table_is_logged_at_context_creation():
    api = _read("fxapi.c")
    assert '#include "fxcaps.h"' in api
    assert re.search(r"rgl_caps\[ci\]", api), "fxapi.c no longer walks rgl_caps"


def test_the_extensions_are_advertised_only_inside_the_emulation_scope():
    exts = _live(_func_body(_read("fxdd.c"), "fxDDInitExtensions"))
    assert "if (fxem_scope)" in exts, "the extension block is compiled out (#if 0)"
    block = exts[exts.index("if (fxem_scope)"):]
    # every name must be in Mesa 6.2's table, or _mesa_enable_extension refuses it
    table = (_glide_dir().parents[1] / "main" / "extensions.c").read_text(errors="replace")
    for name in ("GL_ARB_texture_cube_map", "GL_ARB_texture_env_dot3",
                 "GL_EXT_stencil_two_side", "GL_EXT_texture_env_dot3"):
        assert f'"{name}"' in table, f"{name} is not in Mesa's extension table"
        assert exts.count(f'"{name}"') == 1, name
        assert f'"{name}"' in block, f"{name} advertised outside if (fxem_scope)"
    assert re.search(r"GL_EXT_stencil_two_side.*", block)
    assert "fxMesa->haveHwStencil" in block[:block.index('"GL_EXT_stencil_two_side"')]


def test_a_dropped_draw_never_reaches_tnl():
    tris = _read("fxtris.c")
    run = _func_body(tris, "fxRunPipeline")
    skip = run.index("FXD3S_SKIP")
    assert skip < run.index("_tnl_run_pipeline"), "the skip must come before T&L"
    assert run.index("fxMesa->new_gl_state = 0") < skip, "state must be consumed first"


def test_cube_and_dot3_units_no_longer_fall_back_unconditionally():
    chk = _func_body(_read("fxdd.c"), "fx_check_IsInHardware")
    assert "fxd3_classify" in chk
    assert chk.index("fxd3_classify") < chk.index("FX_FALLBACK_TEXTURE_MAP")
    assert "fxMesa->d3state != FXD3S_DOT3" in chk


def test_the_stencil_state_is_read_from_mesa_per_face():
    setup = _read("fxsetup.c")
    st = _func_body(setup, "fxSetupStencil")
    # the old code programmed whichever face the hooks saw last
    assert "us->stencilFailFunc" not in st and "us->stencilFunction" not in st
    assert "fxs2ProgramFace(ctx, 0)" in st
    face = _func_body(setup, "fxs2ProgramFace")
    for f in ("FailFunc", "ZFailFunc", "ZPassFunc", "Function", "Ref", "ValueMask", "WriteMask"):
        assert f"ctx->Stencil.{f}[f]" in face, f
    clear = _func_body(_read("fxdd.c"), "fxDDClear_impl")
    assert "ctx->Stencil.WriteMask[0]" in clear, "a stencil clear uses the FRONT write mask"


def test_the_cull_override_starts_at_minus_one():
    dd = _read("fxdd.c")
    # 0 is GR_CULL_DISABLE: an override left at 0 would switch culling off everywhere
    assert re.search(r"fxMesa->s2cullOverride\s*=\s*-1;", dd)
    cull = _func_body(_read("fxsetup.c"), "fxSetupCull")
    assert "fxMesa->s2cullOverride >= 0" in cull


def test_prioritize_textures_dirties_texture_state_only_for_a_driver_hook():
    texobj = (_glide_dir().parents[1] / "main" / "texobj.c").read_text(errors="replace")
    body = _func_body(texobj, "_mesa_PrioritizeTextures")
    tail = body[body.rindex("for (i = 0"):]
    m = re.search(r"if\s*\(\s*ctx->Driver\.PrioritizeTexture\s*\)\s*\n\s*ctx->NewState \|= _NEW_TEXTURE;",
                  tail)
    assert m, "the _NEW_TEXTURE in _mesa_PrioritizeTextures must be guarded by the driver hook"
    # and this driver has no hook, so DOOM 3's ~2,800 calls a frame dirty nothing
    drv = (_glide_dir().parents[0] / "common" / "driverfuncs.c").read_text(errors="replace")
    assert "driver->PrioritizeTexture = NULL;" in drv
    assert "PrioritizeTexture" not in _read("fxdd.c")


def test_drawelements_compaction_is_switchable_and_counted():
    """RETROGL_TNL_COMPACT (tnl/t_array_api.c, r07 T1): read by getenv, tried
    only when the arrays are not locked, with 0.1.92's per-index loopback as
    the path when it declines; new stamps are zeroed when the map grows (a
    garbage stamp equal to the live generation would remap a vertex wrongly);
    every array swapped for a draw is put back."""
    api = (_glide_dir().parents[1] / "tnl" / "t_array_api.c").read_text(errors="replace")
    body = _func_body(api, "tnl_compact_drawelements")
    assert "tnl_compact_mode == 0" in body, "the off switch must stop it"
    sw = _func_body(_read("fxsetup.c"), "fxDoom3ReadSwitches")
    assert re.search(r'tnl_compact_mode = fxdm_onoff\(getenv\("RETROGL_TNL_COMPACT"\)', sw)
    for guard in ("ctx->VertexProgram._Enabled", "ctx->Array.LockCount"):
        assert guard in body, guard
    grow = _func_body(api, "tnlc_grow_map")
    assert re.search(r"tnlc\.stamp\[i\] = 0;", grow), "new stamps must be cleared"
    draw = _func_body(api, "tnlc_draw")
    assert "*a[k] = saved[k];" in draw, "the swapped arrays must be restored"
    de = _func_body(api, "_tnl_DrawElements")
    assert de.index("tnl_compact_drawelements") < de.rindex("fallback_drawelements")
    assert de.index("ctx->Array.LockCount") < de.index("tnl_compact_drawelements")
    caps = _read("fxcaps.h")
    assert '"RETROGL_DEFAULT:RETROGL_TNL_COMPACT=1"' in caps


def test_an_unpaletted_dot3_draw_gets_the_per_vertex_term_untextured():
    """r7: in the vertex mode a DOT3 draw on an unpaletted normal map (DOOM 3's
    generated flat one - 12 % of the bump draws on .124 - or every one under
    image_useNormalCompression 2) is drawn UNTEXTURED with the per-vertex term
    as its alpha, not dropped: exact for a flat map. The per-draw mode still
    drops it (no per-vertex term there)."""
    dd = _read("fxdd.c")
    cl = _func_body(dd, "fxd3_classify")
    v = cl.index("return FXD3S_DOT3V;")
    assert "fxd3_mode_cur == FXD3_VERTEX" in cl[cl.rindex("if", 0, v):v]
    assert cl.index("img->Format == GL_COLOR_INDEX") < v < cl.index("*why = 2;")
    st = _func_body(_read("fxsetup.c"), "fxSetupTexture_NoLock")
    assert re.search(r"if \(fxMesa->d3state == FXD3S_DOT3V\)\s*fxSetupTextureNoneNapalm_NoLock\(ctx\);", st)
    vb = _func_body(_read("fxvb.c"), "fxCheckTexSizes")
    assert "fxMesa->d3state == FXD3S_DOT3V" in vb, "its render start must still set the per-vertex term"


def test_a_dot3_draw_emits_only_the_normal_maps_coordinates():
    """[0.1.93-fix] fxChooseVertexState picks the emitted units through
    fxdoom3.h fxd3_emit_units, fed the draw's DOT3 state. 975be02 read
    ctx->Texture._EnabledUnits directly: a DOT3 draw has units 0x3, so the
    sources were swapped and unit 1's light vector reached ST0, which the
    single-TMU normal map samples (the 0.1.93 audit, confirmed). Every raw
    _EnabledUnits test in the function is gone, so the mask cannot be bypassed."""
    body = _func_body(_live(_read("fxvb.c")), "fxChooseVertexState")
    m = re.search(r"units\s*=\s*fxd3_emit_units\s*\(\s*ctx->Texture\._EnabledUnits\s*,"
                  r"\s*fxMesa->d3state\s*==\s*FXD3S_DOT3\s*,"
                  r"\s*fxMesa->d3state\s*==\s*FXD3S_DOT3V\s*\)", body)
    assert m, "fxChooseVertexState must take its units from fxd3_emit_units(d3state)"
    rest = body[m.end():]
    assert "_EnabledUnits" not in rest, \
        "a raw _EnabledUnits read after the mask would bring the swapped sources back"
    for cond in ("units & 0x2", "units & 0x1"):
        assert cond in rest, f"tmu_source / SETUP_TMU* must be chosen from `{cond}`"
    # the scale update follows tmu_source, so the fix also gives s0scale unit 0's scale
    pipe = _func_body(_read("fxtris.c"), "fxRunPipeline")
    assert "Unit[fxMesa->tmu_source[0]]" in pipe


def test_a_cube_face_is_stored_as_four_bytes_a_texel_whatever_its_base():
    """[0.1.93-fix] fxddtex.c stores every cube face (fxcmStoreFace, and the
    cube branch of fxDDTexSubImage2D) through fxcm_store, which uses Mesa's
    32-bit store into rgba8888_rev. 975be02 called the face TexFormat's own
    StoreImage (_mesa_texstore_rgba) with the BASE format: it copies
    components_in_format(base) bytes per texel, so DOOM 3's GL_RGB8
    normalisation cube was squashed into 3/4 of every row and the last quarter
    never written (the 0.1.93 audit; verified against the real Mesa store).
    Re-specifying a face also drops the cube's cached kind."""
    src = _live(_read("fxddtex.c"))
    helper = _func_body(src, "fxcm_store")
    assert re.search(r"_mesa_texformat_rgba8888_rev\.StoreImage\s*\(\s*ctx\s*,\s*2\s*,\s*ti->Format\s*,"
                     r"\s*&_mesa_texformat_rgba8888_rev\s*,", helper), \
        "the face must be stored by the 32-bit store into rgba8888_rev (bytes R,G,B,A)"
    assert "ti->Width * 4" in helper, "the row stride is the face's own width x 4 bytes"
    for base in ("GL_RGBA", "GL_RGB", "GL_LUMINANCE", "GL_LUMINANCE_ALPHA", "GL_ALPHA", "GL_INTENSITY"):
        assert re.search(r"case\s+%s\s*:" % base, helper), f"{base} faces must be stored"
    face = _func_body(src, "fxcmStoreFace")
    assert "fxcm_store(" in face and "StoreImage" not in face, \
        "fxcmStoreFace must not call the RGBA format's own StoreImage again"
    assert re.search(r"\{\s*fxcmForget\s*\(\s*texObj\s*\)\s*;", face), \
        "a (re)specified face must drop the cube's cached kind first"
    sub = _func_body(src, "fxDDTexSubImage2D")
    cube = sub[sub.index("fxcm_is_face(target)"):]
    cube = cube[:cube.index("return;")]
    assert "fxcm_store(" in cube and "StoreImage" not in cube and "fxcmForget(texObj)" in cube
    setup = _read("fxsetup.c")
    kind = _func_body(setup, "fxcm_kind")
    assert "fxcm_kinds[fxcm_kind_val[i]]++" in kind, "every classification is counted"
    assert "fxcm_kinds[1], fxcm_kinds[2], fxcm_kinds[0]" in _read("fxapi.c"), \
        "the doom3 totals line reports the cube kinds (the r8 shortcut is visible in the log)"
