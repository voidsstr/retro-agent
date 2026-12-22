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
import subprocess
import sys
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
# [0.1.94] switches read in fxDoom3ReadSwitches whose parser lives in another
# header: variable -> (that header, relative to the glide dir; the parser; the
# word matcher it calls). A clone that predates a switch has no such header
# (ICD 0.1.93 = fork master 26d6ee5 has fxdoom3.h but no tnl/t_reuse.h): its
# checks apply only to a clone that carries the switch (_other_parsers) - a
# missing header is a clone of an earlier release, not a regression. Whether a
# GIT clone carries it is read from its history (icd_fork_history.py), so a
# clone at or after the switch's commit that LOST the header still runs - and
# fails - its checks; a plain copy of a few files (the trees built below) is
# judged by the header alone.
OTHER_PARSERS = {"RETROGL_TNL_REUSE": ("../../tnl/t_reuse.h", "tnlr_mode", "tnlr_word")}
OTHER_CHANGES = {"RETROGL_TNL_REUSE": "REUSE"}       # icd_fork_history change per switch


def _other_parsers(d):
    """OTHER_PARSERS restricted to the switches this clone carries (d = its glide
    dir): its parser header is there, or the clone's history is at or after the
    switch's commit (RETROGL_TNL_REUSE: fork 08ba675, branch retro3dfx-094-reuse
    only - an experiment that measured no gain)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import icd_fork_history as ifh

    def carries(var, ent):
        return (d / ent[0]).is_file() or bool(
            ifh.at_or_after(d, getattr(ifh, OTHER_CHANGES[var])))
    return {var: ent for var, ent in OTHER_PARSERS.items() if carries(var, ent)}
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
    """The pin is the clone's fxdoom3.h - or, while the fork branch it was copied from is
    pending (fork_source_support.PENDING_ICD_PIN_REF) and the clone's checkout is behind
    it, that branch's: test_icd_caps_source.py's rule for its pin."""
    d = _glide_dir()
    pin = PIN.read_bytes()
    if pin == (d / "fxdoom3.h").read_bytes():
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fork_source_support as fss

    root = d.parents[3]                     # <clone>/src/mesa/drivers/glide
    ref = fss.pending_icd_ref(root)
    assert ref, "tests/native/fxdoom3_pin.h differs from the fork's fxdoom3.h - copy it again"
    assert fss.show(root, ref, "src/mesa/drivers/glide/fxdoom3.h") == pin.decode("latin-1"), \
        f"tests/native/fxdoom3_pin.h is neither the clone's fxdoom3.h nor {ref}'s - copy it again"


def test_every_switch_is_read_by_getenv_once_with_the_others():
    setup = _read("fxsetup.c")
    body = _func_body(setup, "fxDoom3ReadSwitches")
    for var in list(_parsers()) + ["RETROGL_AA_LOD_BIAS"] + list(_other_parsers(_glide_dir())):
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
    others = _other_parsers(_glide_dir())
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
        if var in others:
            hdr, fn, word = others[var]
            body = _func_body((_glide_dir() / hdr).read_text(errors="replace"), fn)
            words = set(re.findall(r'%s\(e, "([^"]*)"\)' % word, body))
            assert val in words, f"{m}: '{val}' is not a word {fn} reads"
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
    for var in list(parsers) + ["RETROGL_AA_LOD_BIAS"] + list(others):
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
    # [0.1.94] the whole table on ONE line through fxrlog.h rgl_log_list (no buffer):
    # 0.1.93 joined it into char caps[1024] and left the loop with `break` at the
    # first marker that did not fit - 7 of 38 never reached C:\retrogl.log, unsaid
    body = _func_body(api, "fxMesaCreateContext")
    assert re.search(r'rgl_log_list\(\s*"caps: "\s*,\s*rgl_caps\s*\)', body), \
        "fxapi.c must log the caps table through rgl_log_list"
    assert not re.search(r"char\s+caps\s*\[", api), "a fixed caps buffer is back in fxapi.c"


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
    """The skip comes before T&L in every release. Where it sits relative to the
    unit setup changed in 0.1.94 (before fxSetupFXUnits, the state left pending:
    test_icd_audit_reuse_source.py pins that order); 0.1.93 consumed the state
    first. This check holds for both, so it runs against either clone."""
    tris = _read("fxtris.c")
    run = _func_body(tris, "fxRunPipeline")
    skip = run.index("FXD3S_SKIP")
    assert skip < run.index("_tnl_run_pipeline"), "the skip must come before T&L"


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


def _compaction_bodies(api):
    """the compaction's bodies: tnl_compact_drawelements (0.1.92 .. 0.1.104, and the 0.1.105
    texround candidate), or - in a tree with the 0.1.105 candidate RETROGL_COMPACT2 (fork branch
    retro3dfx-0105-compact2), where that name dispatches - 0.1.104's renamed
    tnl_compact_drawelements_0104 and tnl_compact2_drawelements"""
    if re.search(r"^tnl_compact2_drawelements\s*\(", api, re.M):
        return ("tnl_compact_drawelements_0104", "tnl_compact2_drawelements")
    return ("tnl_compact_drawelements",)


def test_drawelements_compaction_is_switchable_and_counted():
    """RETROGL_TNL_COMPACT (tnl/t_array_api.c, r07 T1): read by getenv, tried
    only when the arrays are not locked, with 0.1.92's per-index loopback as
    the path when it declines; new stamps are zeroed when the map grows (a
    garbage stamp equal to the live generation would remap a vertex wrongly);
    every array swapped for a draw is put back. Under the 0.1.105 candidate
    RETROGL_COMPACT2 each of its two bodies is switched off and guarded, the
    dispatcher sends 0 to 0.1.104's, and the candidate puts back the enabled
    arrays it swapped (tnlc_put_back) after its rebase and its gather."""
    api = (_glide_dir().parents[1] / "tnl" / "t_array_api.c").read_text(errors="replace")
    bodies = _compaction_bodies(api)
    code = re.sub(r"/\*.*?\*/", " ", api, flags=re.S)
    for b in bodies:
        body = _func_body(code, b)
        assert "tnl_compact_mode == 0" in body, f"{b}: the off switch must stop it"
        for guard in ("ctx->VertexProgram._Enabled", "ctx->Array.LockCount"):
            assert guard in body, (b, guard)
    sw = _func_body(_read("fxsetup.c"), "fxDoom3ReadSwitches")
    assert re.search(r'tnl_compact_mode = fxdm_onoff\(getenv\("RETROGL_TNL_COMPACT"\)', sw)
    grow = _func_body(api, "tnlc_grow_map")
    assert re.search(r"tnlc\.stamp\[i\] = 0;", grow), "new stamps must be cleared"
    draw = _func_body(api, "tnlc_draw")
    assert "*a[k] = saved[k];" in draw, "the swapped arrays must be restored"
    if len(bodies) == 2:
        disp = re.sub(r"\s+", " ", _func_body(code, "tnl_compact_drawelements"))
        assert ("if (tnl_compact2_mode == 0) return tnl_compact_drawelements_0104(ctx, mode, "
                "count, ind); return tnl_compact2_drawelements(ctx, mode, count, ind); }") in disp
        assert "*ea[e] = saved[e];" in _func_body(code, "tnlc_put_back")
        c2 = _func_body(code, "tnl_compact2_drawelements")
        assert c2.count("tnlc_put_back(ea, saved, ne);") == 2, "after the rebase and the gather"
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


# ===========================================================================
# [0.1.94] the 0.1.93 audit's "auditfix" group (fork retro3dfx-093-fixes2).
# The decisions are in fxdoom3.h (tests/native/test_icd_doom3.c); the two-sided
# walk and the per-primitive bias RUN in test_icd_auditfix_walk_real.py, the
# stencil pop in test_icd_stencil_popattrib_real.py. These tie the call sites.
# ===========================================================================

def _rgl_log_list_body():
    return _func_body(_read("fxrlog.h"), "rgl_log_list")


def _code(src):
    """src without its comments (a comment may quote the old code)"""
    return re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", src, flags=re.S))


def _ctx_func(src, name):
    """a function taking a GLcontext - fxtris.c's one-line definitions, never the
    RASTERIZE macro's call"""
    m = re.search(r"\bvoid\s+%s\s*\(\s*GLcontext[^;{)]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def test_the_caps_logger_has_no_buffer_to_cut():
    """fxrlog.h rgl_log_list writes every item of the NULL-ended list, with no
    fixed-size array and no early exit: nothing can be cut, however long the
    table grows (0.1.93's 1 KB buffer dropped 7 of 38 markers)."""
    body = _rgl_log_list_body()
    assert not re.search(r"char\s+\w+\s*\[\s*\d+\s*\]", body), "rgl_log_list must not use a fixed buffer"
    assert "break" not in body and "return" not in body.split("fopen", 1)[1].split("if (!f)", 1)[1][20:]
    assert re.search(r"for\s*\(\s*i\s*=\s*0\s*;\s*items\[i\]\s*;\s*i\+\+\s*\)", body)
    assert "fputs(items[i], f)" in body and "fputc('\\n', f)" in body


def test_the_whole_caps_table_reaches_the_log_on_one_line(tmp_path):
    """rgl_log_list RUN natively over the true fxcaps.h table: one line, every
    marker; and 0.1.93's loop over the same table shown to drop markers."""
    import shutil
    import subprocess
    cc = shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - the caps logger was NOT run")
    d = _glide_dir()
    log = tmp_path / "retrogl.log"
    src = tmp_path / "caps.c"
    src.write_text("#include <stdio.h>\n#define RGL_LOGFILE \"%s\"\n#include \"%s\"\n%s\n"
                   "int main(void) { rgl_log_list(\"caps: \", rgl_caps); return 0; }\n"
                   % (log, d / "fxcaps.h", "static void __attribute__((unused))\n" + _rgl_log_list_body()))
    exe = tmp_path / "caps"
    r = subprocess.run([cc, "-O0", "-w", str(src), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert subprocess.run([str(exe)]).returncode == 0
    markers = [m for m in _strings(_read("fxcaps.h")) if m.startswith("RETROGL_")]
    lines = log.read_text().splitlines()
    assert lines == ["caps: " + " ".join(markers)], lines
    assert lines[0].endswith(markers[-1])
    # 0.1.93's loop (char caps[1024], `if (used + n + 2 >= sizeof(caps)) break;`)
    used, kept = 0, []
    for m in markers:
        if used + len(m) + 2 >= 1024:
            break
        used += (1 if used else 0) + len(m)
        kept.append(m)
    assert len(kept) < len(markers), "the old 1 KB loop would keep the whole table - no defect to see"


def test_the_aa_lod_bias_line_reports_the_decision_fxForcedLodBias_takes():
    """FX_LOD_BIAS=0 (the panel's 'Neutral - 0') is the same as unset: it does
    not win over RETROGL_AA_LOD_BIAS (fxsetup.c fxForcedLodBias returns the AA
    bias under AA). 0.1.93's line said 'FX_LOD_BIAS is set and wins' whenever
    the variable existed. The behaviour is kept; the line now follows it."""
    body = _code(_func_body(_read("fxapi.c"), "fxMesaCreateContext"))
    i = body.index('"aa lod bias: ')
    block = body[body.rindex("{", 0, i):body.index(";", body.index("does not win", i)) + 1]
    assert "fxForcedLodBias(NULL)" in block, "the 'wins' branch must be decided by fxForcedLodBias(NULL)"
    assert '"FX_LOD_BIAS is set and wins"' not in body, "0.1.93's literal"
    assert '"a non-zero FX_LOD_BIAS is set and wins"' in block
    assert not re.search(r'getenv\("FX_LOD_BIAS"\)\s*\?\s*"', body), \
        "the variable's existence must not decide the 'wins' branch"
    reader = _func_body(_read("fxsetup.c"), "fxForcedLodBias")
    assert re.search(r"if \(lodbias != 0\.0f\)\s*return lodbias;", reader), \
        "the precedence the line reports: a NON-ZERO FX_LOD_BIAS wins"


def test_the_zbias_takes_triangles_only_and_never_a_scaled_bias():
    """RETROGL_ZBIAS (0.1.94): the level reaches triangles only (fxSetupZBias at
    every raster primitive change); stippled/smooth polygons keep the template;
    a 16-bit context Glide promoted to 32 bpp (bias x256) keeps the template -
    read back from Glide after the open (GR_BITS_DEPTH), counted."""
    tris = _read("fxtris.c")
    choose = _func_body(tris, "fxDDChooseRenderState")
    zb = choose[choose.index("fxzb_applies("):choose.index("fxSetupZBias(ctx);") + 18]
    assert "(flags & TRI_FALLBACK) != 0" in zb, "stipple/smooth must reach fxzb_applies (soft_tris)"
    assert re.search(r"if \(fxMesa->zbiasExact\)\s*\{\s*zb = GL_TRUE;", zb)
    assert "fxzb_inexact++" in zb
    assert re.search(r"fxMesa->zbiasOn = zb;\s*fxMesa->zbiasWant = zb \? \(FxI32\) zlevel : 0;\s*"
                     r"fxSetupZBias\(ctx\);", zb)
    raster = _ctx_func(tris, "fxRasterPrimitive")
    assert raster.index("fxSetupCull(ctx)") < raster.index("fxSetupZBias(ctx)")
    assert re.search(r"if \(fxMesa->s2pass == 1 \|\| fxMesa->s2pass == 3\)\s*fxs2ProgramForPrim\(ctx\);",
                     raster)
    setz = _func_body(_read("fxsetup.c"), "fxSetupZBias")
    assert re.search(r"fxzb_level_for\(fxMesa->zbiasOn,\s*fxMesa->raster_primitive == GL_TRIANGLES",
                     setz)
    api = _func_body(_read("fxapi.c"), "fxMesaCreateContext")
    m = re.search(r"FxI32 gbits = FX_grGetInteger\(GR_BITS_DEPTH\);\s*"
                  r"fxMesa->zbiasExact = \(GLboolean\) fxzb_exact\(\(int\) depthSize, \(int\) gbits\);", api)
    assert m, "zbiasExact must come from Glide's own depth after the open"
    assert api.index("glideContext=%lu windowed=%d (0 == open FAILED)") < m.start(), \
        "decided after the board open"
    assert m.start() < api.index("fxDDInitFxMesaContext(fxMesa)")
    init = _func_body(_read("fxdd.c"), "fxDDInitFxMesaContext")
    assert "zbiasExact" not in init.replace("(zbiasExact: fxapi.c", ""), \
        "fxDDInitFxMesaContext must not reset what fxapi.c decided"
    assert "fxMesa->zbiasOn = GL_FALSE" in init and "fxMesa->zbiasWant = 0" in init


def test_the_dot3_classifier_drops_what_it_does_not_reproduce():
    """[0.1.94] fxd3_classify asks fxdoom3.h fxd3_state_served (unit 0's env,
    lighting, R/G/B writes) before BOTH ways of drawing a DOOM 3-shaped DOT3
    draw; a refused one is dropped with its own reason (FXD3_WHY_D3_UNSERVED:
    the track used 4, which the cube track's FXD3_WHY_CF_NOTREADY also took -
    the 0.1.94 integration gave it its own code) and counted. The primary colour
    is per draw: counted at the render start before the vertex mode replaces
    the colour array."""
    cl = _func_body(_read("fxdd.c"), "fxd3_classify")
    gate = cl.index("fxd3_state_served(")
    assert gate < cl.index("return FXD3S_DOT3;") and gate < cl.index("return FXD3S_DOT3V;")
    call = cl[gate:cl.index(";", cl.index("*why = FXD3_WHY_D3_UNSERVED", gate))]
    for need in ("u0->EnvMode", "ctx->Color.ColorMask[RCOMP]", "ctx->Color.ColorMask[GCOMP]",
                 "ctx->Color.ColorMask[BCOMP]", "ctx->Light.Enabled", "fxd3_mode_cur"):
        assert need in call, need
    assert cl.index("FXD3_SKIP") < gate, "RETROGL_DOT3=skip still decides first"
    drv = _read("fxdrv.h")
    mask = drv[drv.index("#define _FX_NEW_IS_IN_HARDWARE"):drv.index("#define _FX_NEW_RENDERSTATE")]
    for flag in ("_NEW_TEXTURE", "_NEW_COLOR", "_NEW_LIGHT"):
        assert flag in mask, f"the gate's inputs must re-run it: {flag}"
    run = _func_body(_read("fxtris.c"), "fxRunPipeline")
    assert re.search(r"else if \(fxMesa->d3why == FXD3_WHY_D3_UNSERVED\)\s*fxd3_unserved\+\+;", run)
    pal = _func_body(_read("fxsetup.c"), "fxd3PaletteForDraw")
    assert pal.index("fxd3_primary_white(VB->ColorPtr[0], VB->Count)") < pal.index("VB->ColorPtr[0] = &fxd3_col")
    totals = _func_body(_read("fxapi.c"), "fxMesaDestroyContext")
    assert "fxd3_vonly,\n              fxd3_unserved, fxd3_tinted," in totals


def test_subtract_and_add_signed_take_both_operands_from_one_decision():
    """[0.1.94] fxsetup.h's GL_SUBTRACT / GL_ADD_SIGNED cases (RGB and alpha)
    take both operand modes and the output inversion from fxdoom3.h
    fxcb_sub_addsigned (0.1.93 forced Arg1's mode whatever its operand); the
    state with no setting goes to software in fx_check_IsInHardware."""
    sh = _read("fxsetup.h")
    assert "? GR_FUNC_MODE_NEGATIVE_X : GR_FUNC_MODE_X_MINUS_HALF" not in sh, "0.1.93's forced Arg1 mode"
    for comb, mode, ops, shift in (("colorComb", "ModeRGB", "OperandRGB", "ScaleShiftRGB"),
                                   ("alphaComb", "ModeA", "OperandA", "ScaleShiftA")):
        pat = (r"fxcb_sub_addsigned\(texUnit->Combine\.%s == GL_SUBTRACT_ARB,\s*"
               r"TEXENV_OPERAND_INVERTED\(texUnit->Combine\.%s\[0\]\),\s*"
               r"TEXENV_OPERAND_INVERTED\(texUnit->Combine\.%s\[1\]\),\s*"
               r"texUnit->Combine\.%s, &ma, &mb, &inv\);" % (mode, ops, ops, shift))
        m = re.search(pat, sh)
        assert m, f"{comb}: the decision call"
        case = sh[m.end():sh.index("break;", m.end())]
        for need in ("%s.ModeA = fxcb_grmode(ma);" % comb, "%s.ModeB = fxcb_grmode(mb);" % comb,
                     "%s.Invert = inv ? FXTRUE : FXFALSE;" % comb):
            assert need in case, need
    grmode = _func_body(sh, "fxcb_grmode")
    for a, b in (("FXCB_ONE_MINUS", "GR_FUNC_MODE_ONE_MINUS_X"), ("FXCB_NEG", "GR_FUNC_MODE_NEGATIVE_X"),
                 ("FXCB_MINUS_HALF", "GR_FUNC_MODE_X_MINUS_HALF")):
        assert re.search(r"case %s:\s*return %s;" % (a, b), grmode), a
    assert re.search(r"default:\s*return GR_FUNC_MODE_X;", grmode)
    top = _func_body(sh, "fxSetupTextureEnvNapalm_NoLock")
    assert top.index("colorComb.Invert  = FXFALSE;") < top.index("switch (texUnit->EnvMode)"), \
        "the inversion is reset for every setup, so it cannot carry over"
    chk = _func_body(_read("fxdd.c"), "fx_check_IsInHardware")
    m = re.search(r"if \(fxMesa->HaveCmbExt\s*&& \(!fxcb_unit_served\(&ctx->Texture\.Unit\[0\]\)\s*"
                  r"\|\| \(fxMesa->haveTwoTMUs && !fxcb_unit_served\(&ctx->Texture\.Unit\[1\]\)\)\)\)\s*\{\s*"
                  r"fxcb_soft\+\+;\s*return FX_FALLBACK_TEXTURE_ENV;", chk)
    assert m, "the unserved combine goes to software, counted"
    served = _func_body(_read("fxdd.c"), "fxcb_unit_served")
    for need in ("c->ModeRGB == GL_SUBTRACT_ARB", "c->ModeA == GL_SUBTRACT_ARB", "c->ScaleShiftRGB",
                 "c->ScaleShiftA", "FXCB_INVERTED(c->OperandRGB[1])", "FXCB_INVERTED(c->OperandA[1])"):
        assert need in served, need


def test_the_two_sided_split_programs_the_face_per_raster_primitive():
    """[0.1.94] fxs2Begin decides s2pass first and then programs the state of
    the raster primitive in force (fxs2ProgramForPrim) - never the back state
    for the whole walk, as 0.1.93 did; a point or a line writes nothing in
    walk 1 (write mask 0) and takes the front state in the only walk."""
    setup = _read("fxsetup.c")
    begin = _func_body(setup, "fxs2Begin")
    assert "fxs2ProgramFace(ctx, 1)" not in begin, "0.1.93's back state for the whole walk"
    # [0.1.94 review] ... and only when the draw's first primitive is the class
    # in force: otherwise its notify programs (and counts) it, and programming
    # the previous draw's class here counted a point/line run that never was
    first = r"if \(fxs2_first_class\(ctx\) == \(GLint\) fxMesa->raster_primitive\)\s*"
    assert re.search(r"fxMesa->s2pass = 3;\s*" + first + r"fxs2ProgramForPrim\(ctx\);\s*return;", begin)
    assert re.search(r"fxMesa->s2pass = 1;\s*" + first + r"fxs2ProgramForPrim\(ctx\);\s*\}\s*$", begin)
    assert len(re.findall(r"fxs2ProgramForPrim\(ctx\);", begin)) == 2, \
        "every fxs2ProgramForPrim of the render start is behind the first-class test"
    fc = _func_body(setup, "fxs2_first_class")
    assert "VB->Primitive[i].count" in fc and "PRIM_MODE_MASK" in fc and "return -1;" in fc, \
        "the first NON-EMPTY primitive's class, -1 (never GL_NONE = GL_POINTS) for none"
    prim = _func_body(setup, "fxs2ProgramForPrim")
    assert "fxs2_prim_face(fxMesa->s2pass, fxMesa->raster_primitive == GL_TRIANGLES)" in prim
    assert re.search(r"if \(pf == FXS2_PF_NONE\)\s*\{\s*fxMesa->Glide\.grStencilMaskExt\(0\);", prim)
    assert "fxs2ProgramFace(ctx, pf == FXS2_PF_BACK ? 1 : 0)" in prim
    two = _func_body(setup, "fxMultipass_TwoSide")
    assert re.search(r"if \(fxMesa->s2pass == 1 && pass == 1\)\s*\{\s*fxs2ProgramFace\(ctx, 0\);", two), \
        "walk 2 programs the front state (its write mask too) for every primitive class"
    totals = _func_body(_read("fxapi.c"), "fxMesaDestroyContext")
    assert "fxs2_draws, fxs2_prims, fxs2_soft, fxzb_states, fxzb_inexact" in totals


def test_the_stencil_hooks_raise_every_change_once_two_sided_stencil_is_on():
    """[0.1.94] fxDDStencilFunc / Mask / Op compared with the LAST call, which
    with GL_EXT_stencil_two_side may have been for the other face; with the
    extension every call raises FX_NEW_STENCIL (Mesa calls a hook only on a
    change). Without it: the old test, call for call."""
    setup = _read("fxsetup.c")
    for hook in ("fxDDStencilFunc", "fxDDStencilMask", "fxDDStencilOp"):
        body = _func_body(setup, hook)
        cond = body[body.index("if"):body.index("{", body.index("if"))]
        assert "ctx->Extensions.EXT_stencil_two_side" in cond, hook
        assert "fxMesa->new_state |= FX_NEW_STENCIL" in body, hook
    pop = _live((_glide_dir().parents[1] / "main" / "attrib.c").read_text(errors="replace"))
    assert "XXX stencil two side" not in pop
    assert re.search(r"if \(ctx->Extensions\.EXT_stencil_two_side\) \{\s*/\*", pop)
# ---------------------------------------------------------------------------
# [0.1.94] The checks above run against WHICHEVER clone is found first - this
# checkout's, or the main tree's shared one, which may still be at ICD 0.1.93
# (fork master 26d6ee5, r10) when a later release's tests land on master first.
# Run the two checks that know 0.1.94's switches against real trees, built
# from the fork's history: 0.1.93 must pass (a switch its clone predates is
# not its failure), and a 0.1.94 tree that LOST the switch's getenv must still
# fail (the gate on the header must not hide a real regression).
# ---------------------------------------------------------------------------
REL_093 = "26d6ee5"          # fork master = ICD 0.1.93 r10: fxdoom3.h, no tnl/t_reuse.h
CHECKED_FILES = ("src/mesa/drivers/glide/fxsetup.c", "src/mesa/drivers/glide/fxdd.c",
                 "src/mesa/drivers/glide/fxcaps.h", "src/mesa/drivers/glide/fxdoom3.h",
                 "src/mesa/drivers/glide/fxd3pal.h",      # [0.1.94 integration] RETROGL_DOT3PAL's parser
                 "src/mesa/tnl/t_reuse.h")


def _tree_at(dest, rev):
    """CHECKED_FILES at fork revision rev (None = the clone's working tree)
    under dest; returns dest's glide dir. A file the revision lacks is left
    out. Skips loudly when the clone's git history does not hold rev."""
    d = _glide_dir()
    mesa_root = d.parents[3]          # .../retro3dfx-gl
    for rel in CHECKED_FILES:
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if rev is None:
            src = mesa_root / rel
            if src.is_file():
                out.write_bytes(src.read_bytes())
            continue
        r = subprocess.run(["git", "-C", str(mesa_root), "show", f"{rev}:{rel}"],
                           capture_output=True)
        if r.returncode == 0:
            out.write_bytes(r.stdout)
        elif b"does not exist" not in r.stderr and b"exists on disk, but not in" not in r.stderr:
            pytest.skip(f"the clone's git history has no {rev} ({r.stderr.decode()[:80]!r}) - "
                        "the 0.1.93-clone check did NOT run")
    return dest / "src/mesa/drivers/glide"


def _run_the_switch_checks(monkeypatch, glide):
    monkeypatch.setattr(sys.modules[__name__], "_glide_dir", lambda: glide)
    test_every_switch_is_read_by_getenv_once_with_the_others()
    test_every_capability_marker_is_a_value_its_parser_knows()


def test_a_093_clone_passes_the_checks_that_know_later_switches(tmp_path, monkeypatch):
    glide = _tree_at(tmp_path / "rel093", REL_093)
    assert (glide / "fxdoom3.h").is_file(), "0.1.93 carries fxdoom3.h"
    assert not (glide / "../../tnl/t_reuse.h").is_file(), "0.1.93 predates tnl/t_reuse.h"
    assert _other_parsers(glide) == {}, "no 0.1.94 switch applies to a 0.1.93 clone"
    _run_the_switch_checks(monkeypatch, glide)


def test_a_clone_that_lost_a_later_switch_still_fails(tmp_path, monkeypatch):
    if "RETROGL_TNL_REUSE" not in _other_parsers(_glide_dir()):
        pytest.skip("this checkout's clone does not carry RETROGL_TNL_REUSE by its history "
                    "or files (ICD 0.1.93, or a 0.1.94 built from retro3dfx-094-compactfix) - "
                    "the lost-switch check did NOT run")
    glide = _tree_at(tmp_path / "head", None)
    assert (glide / "../../tnl/t_reuse.h").is_file(), \
        "the clone's history carries RETROGL_TNL_REUSE (fork 08ba675) but tnl/t_reuse.h is gone"
    assert set(_other_parsers(glide)) == {"RETROGL_TNL_REUSE"}
    _run_the_switch_checks(monkeypatch, glide)          # the clone as it is: passes
    setup = glide / "fxsetup.c"
    src = setup.read_text(errors="replace")
    assert 'getenv("RETROGL_TNL_REUSE")' in src
    setup.write_text(src.replace('getenv("RETROGL_TNL_REUSE")', 'getenv("RETROGL_TNL_RE_USE")'))
    with pytest.raises(AssertionError, match="RETROGL_TNL_REUSE"):
        _run_the_switch_checks(monkeypatch, glide)
