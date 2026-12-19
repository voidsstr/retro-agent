"""voodoo-cleanroom ICD 0.1.100: RETROGL_TEXREVAL - the validation a texture-state
update that changed nothing it reads does not repeat.

Fork retro3dfx-gl, branch retro3dfx-texgen: src/mesa/drivers/glide/fxtexreval.h,
wired in fxdd.c (fxDDUpdateDDPointers, fxtr_build_segments, the hold masks),
fxtris.c (fxRunPipeline), every texture hook in fxddtex.c (FXTR_TOUCH), fxvb.c
(fxCheckTexSizes), fxsetup.c (the switch) and fxapi.c (the log lines).

tests/native/test_icd_texreval.c proves the decision logic on a model of
fxRunPipeline as 0.1.99 ran it and as 0.1.100 runs it: long random streams of GL
calls, after every draw the three validations' outputs equal, and every piece
of the rule taken out lets some stream diverge. The model is only as good as
its premises, so this file holds them to the source:

* the pin is the fork header byte for byte;
* the trigger masks the model uses are fxdrv.h's _FX_NEW_* as Mesa's mtypes.h
  defines the bits, and its hold masks are fxdd.c's FXTR_HOLD_*;
* Mesa rewrites the texture attributes exactly under the three bits the
  update handles (main/state.c), and the copy skips exactly the planes, the
  active unit, the glPushAttrib copies and the proxies;
* every texture hook the driver registers moves the stamp before any return,
  and nothing outside a known set leaves a texture setup pending;
* fxRunPipeline and fxDDUpdateDDPointers apply the rule as the model does.

Skips loudly when no fork clone carrying fxtexreval.h exists.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
PIN = ROOT / "tests" / "native" / "fxtexreval_pin.h"
NATIVE = ROOT / "tests" / "native" / "test_icd_texreval.c"

# the hooks fxdd.c registers whose GL call changes a texture or its environment
HOOKS = {
    "TexImage2D": "fxDDTexImage2D",
    "TexSubImage2D": "fxDDTexSubImage2D",
    "CompressedTexImage2D": "fxDDCompressedTexImage2D",
    "CompressedTexSubImage2D": "fxDDCompressedTexSubImage2D",
    "TexEnv": "fxDDTexEnv",
    "TexParameter": "fxDDTexParam",
    "BindTexture": "fxDDTexBind",
    "DeleteTexture": "fxDDTexDel",
    "UpdateTexturePalette": "fxDDTexPalette",
}


def _glide_dir():
    d = next((p for p in CANDIDATES if (p / "fxtexreval.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone carrying fxtexreval.h (branch retro3dfx-texgen) - "
                    "the ICD 0.1.100 RETROGL_TEXREVAL wiring NOT checked")
    return d


def _src(name):
    return (_glide_dir() / name).read_text(encoding="latin-1")


def _mesa(name):
    return (_glide_dir().parents[1] / "main" / name).read_text(encoding="latin-1")


def _strip_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _function(text, name):
    """the body of a top-level C function definition (brace-matched)"""
    m = re.search(r"^(?:[A-Za-z_][\w \*]*?[ \*])?" + re.escape(name) + r"\s*\([^;{]*\)\s*\{",
                  text, re.M)
    assert m, name + " not found"
    i, depth = m.end(), 1
    while depth:
        c = text[i]
        depth += (c == "{") - (c == "}")
        i += 1
    return text[m.end():i - 1]


def _defines(text):
    """{name: replacement} for every object-like #define, continuations joined"""
    text = _strip_comments(text).replace("\\\n", " ")
    out = {}
    for m in re.finditer(r"^[ \t]*#[ \t]*define[ \t]+(\w+)(?!\()[ \t]+(.+)$", text, re.M):
        out[m.group(1)] = m.group(2).strip()
    return out


def _eval(expr, env, seen=()):
    """an integer #define expression of names, hex/decimal literals and | ( )"""
    def tok(m):
        name = m.group(0)
        if re.fullmatch(r"0[xX][0-9a-fA-F]+|\d+", name):
            return name
        assert name in env and name not in seen, "undefined (or recursive): " + name
        return "(%d)" % _eval(env[name], env, seen + (name,))
    py = re.sub(r"\b\w+\b", tok, expr)
    assert re.fullmatch(r"[\s()|0-9xXa-fA-F]+", py), "not a pure OR of constants: " + expr
    return eval(py)  # noqa: S307 - digits, |, parentheses only (asserted above)


def _mesa_env():
    env = _defines(_mesa("mtypes.h"))
    return {k: v for k, v in env.items() if k.startswith(("_NEW_", "_DD_NEW_"))}


def test_the_native_test_pins_the_true_header_byte_for_byte():
    assert (_glide_dir() / "fxtexreval.h").read_bytes() == PIN.read_bytes(), \
        "fork fxtexreval.h differs from tests/native/fxtexreval_pin.h - copy the fork's over the pin"


def test_the_model_uses_the_icds_trigger_and_hold_masks():
    """the native model's M_NEW_* are mtypes.h's values, its TRIG_* are fxdrv.h's
    _FX_NEW_IS_IN_HARDWARE / _FX_NEW_RENDERSTATE / _FX_NEW_SETUP_FUNCTION and its
    HOLD_* are fxdd.c's FXTR_HOLD_* - a mask changed in the ICD and not in the
    model would let the model prove a rule the ICD does not run"""
    mesa = _mesa_env()
    native = _defines(NATIVE.read_text(encoding="latin-1"))
    for name, value in native.items():
        if name.startswith("M_NEW_"):
            assert _eval(value, native) == _eval(mesa["_" + name[2:]], mesa), name
    drv = dict(mesa)
    drv.update({k: v for k, v in _defines(_src("fxdrv.h")).items() if k.startswith("_FX_NEW_")})
    for model, icd in (("TRIG_IIH", "_FX_NEW_IS_IN_HARDWARE"),
                       ("TRIG_RS", "_FX_NEW_RENDERSTATE"),
                       ("TRIG_VS", "_FX_NEW_SETUP_FUNCTION")):
        assert _eval(native[model], native) == _eval(drv[icd], drv), (model, icd)
    dd = dict(mesa)
    dd.update({k: v for k, v in _defines(_src("fxdd.c")).items() if k.startswith("FXTR_HOLD_")})
    for f in ("IIH", "RS", "VS"):
        assert _eval(native["HOLD_" + f], native) == _eval(dd["FXTR_HOLD_" + f], dd), f


def test_mesa_rewrites_the_texture_attributes_under_exactly_the_three_bits():
    """main/state.c: _mesa_update_texture runs under _NEW_PROGRAM, _NEW_TEXTURE and
    _NEW_TEXTURE_MATRIX - fxDDUpdateDDPointers checks the copy under the same
    three. A Mesa that grew a fourth would leave the copy stale silently."""
    state = _strip_comments(_mesa("state.c"))
    calls = re.findall(r"if\s*\(\s*new_state\s*&\s*\(([^)]*)\)\s*\)\s*_mesa_update_texture\s*\(", state)
    assert len(calls) == 1, calls
    assert sorted(re.findall(r"\w+", calls[0])) == ["_NEW_PROGRAM", "_NEW_TEXTURE",
                                                     "_NEW_TEXTURE_MATRIX"]
    upd = _strip_comments(_function(_src("fxdd.c"), "fxDDUpdateDDPointers"))
    assert re.search(r"if\s*\(new_state & _NEW_TEXTURE\)\s*\{", upd)
    assert re.search(r"else if\s*\(new_state & \(_NEW_PROGRAM \| _NEW_TEXTURE_MATRIX\)\)\s*\{", upd)


def test_the_copy_skips_exactly_the_planes_the_unit_the_saved_copies_and_proxies():
    """fxtr_build_segments, against mtypes.h's field order: the planes are one run
    (ObjectPlaneS..EyePlaneQ) with LodBias right after; Saved1D..SavedRect sit
    right before ColorTable; CurrentUnit is the first field, _EnabledUnits the
    second; the proxies sit between Unit[] and SharedPalette"""
    seg = _strip_comments(_function(_src("fxdd.c"), "fxtr_build_segments"))
    for pat in (r"&t->_EnabledUnits - base;\s*fxtr_segs\[n\]\.len = \(const char \*\) &t->Unit\[0\]"
                r" - \(const char \*\) &t->_EnabledUnits;",
                r"&x->Enabled - base;\s*fxtr_segs\[n\]\.len = \(const char \*\) &x->ObjectPlaneS\[0\]"
                r" - \(const char \*\) &x->Enabled;",
                r"&x->LodBias - base;\s*fxtr_segs\[n\]\.len = \(const char \*\) &x->Saved1D"
                r" - \(const char \*\) &x->LodBias;",
                r"&x->ColorTable - base;\s*fxtr_segs\[n\]\.len = \(const char \*\) \(x \+ 1\)"
                r" - \(const char \*\) &x->ColorTable;",
                r"&t->SharedPalette - base;\s*fxtr_segs\[n\]\.len = \(const char \*\) \(t \+ 1\)"
                r" - \(const char \*\) &t->SharedPalette;",
                r"units = ctx->Const\.MaxTextureUnits;",
                r"if \(units > MAX_TEXTURE_UNITS\)\s*units = MAX_TEXTURE_UNITS;"):
        assert re.search(pat, seg), pat
    assert re.search(r"static fxtr_seg fxtr_segs\[2 \+ 3 \* MAX_TEXTURE_UNITS\];",
                     _strip_comments(_src("fxdd.c")))

    mt = _strip_comments(_mesa("mtypes.h"))

    def fields(struct):
        m = re.search(r"struct " + struct + r" \{(.*?)\n\};", mt, re.S)
        assert m, struct
        return [re.sub(r"\[.*", "", f.split()[-1].lstrip("*")).rstrip(";")
                for f in (ln.strip() for ln in m.group(1).split(";")) if f]
    unit = fields("gl_texture_unit")
    i = unit.index("ObjectPlaneS")
    assert unit[i:i + 9] == ["ObjectPlaneS", "ObjectPlaneT", "ObjectPlaneR", "ObjectPlaneQ",
                             "EyePlaneS", "EyePlaneT", "EyePlaneR", "EyePlaneQ", "LodBias"], unit
    j = unit.index("Saved1D")
    assert unit[j:j + 6] == ["Saved1D", "Saved2D", "Saved3D", "SavedCubeMap", "SavedRect",
                             "ColorTable"], unit
    assert unit[0] == "Enabled", unit
    attr = fields("gl_texture_attrib")
    assert attr[:2] == ["CurrentUnit", "_EnabledUnits"], attr
    k = attr.index("Unit")
    assert attr[k:k + 7] == ["Unit", "Proxy1D", "Proxy2D", "Proxy3D", "ProxyCubeMap",
                             "ProxyRect", "SharedPalette"], attr


def test_every_texture_hook_moves_the_stamp_before_any_return():
    """FXTR_TOUCH is fxtr_stamp++; every hook fxdd.c registers for a call that
    changes a texture or its environment touches it before its first return, the
    1D hooks are the 2D ones, and the two the driver calls itself
    (fxDDTexUseGlbPalette from glEnable, fxTexInvalidate from the
    texture-compression path) touch it too"""
    drv = _strip_comments(_src("fxdrv.h"))
    assert re.search(r"#define FXTR_TOUCH\(\) \(fxtr_stamp\+\+\)", drv)
    dd = _strip_comments(_src("fxdd.c"))
    tex = _strip_comments(_src("fxddtex.c"))
    for slot, fn in HOOKS.items():
        assert re.search(r"ctx->Driver\." + slot + r" = " + fn + r";", dd), slot
    for fn in list(HOOKS.values()) + ["fxDDTexUseGlbPalette", "fxTexInvalidate"]:
        body = _function(tex, fn)
        t = body.find("FXTR_TOUCH();")
        assert t >= 0, fn + " does not move the stamp"
        r = re.search(r"\breturn\b", body)
        assert r is None or t < r.start(), fn + " can return before it moves the stamp"
    for one, two in (("fxDDTexImage1D", "fxDDTexImage2D"), ("fxDDTexSubImage1D", "fxDDTexSubImage2D")):
        assert re.search(r"ctx->Driver\." + one[4:] + r" = " + one + r";", dd)
        assert re.search(r"^\s*" + two + r"\s*\(", _function(tex, one), re.M), one


def test_only_known_paths_leave_a_texture_setup_pending():
    """the model's pending setup comes from the hooks, glEnable, glShadeModel, the
    cube binner's render finish and the classifier's re-setup - a new setter of
    FX_NEW_TEXTURING elsewhere must be looked at against fxtr_pipeline_clean"""
    known = {"fxcube.c": {"fxcfRenderFinish"},
             "fxddtex.c": {"fxTexInvalidate", "fxDDTexBind", "fxDDTexEnv", "fxDDTexParam",
                           "fxDDTexPalette", "fxDDTexUseGlbPalette"},
             "fxsetup.c": {"fxDDEnable", "fxDDShadeModel"},
             "fxtris.c": {"fxCheckIsInHardware"}}
    found = {}
    for path in sorted(_glide_dir().glob("fx*.c")):
        text = _strip_comments(path.read_text(encoding="latin-1"))
        for m in re.finditer(r"new_state \|= FX_NEW_TEXTURING", text):
            fn = None
            for d in re.finditer(r"^(?:[A-Za-z_][\w \*]*?[ \*])?(\w+)\s*\([^;{]*\)\s*\{", text[:m.start()], re.M):
                fn = d.group(1)
            found.setdefault(path.name, set()).add(fn)
    assert found == known, found


def test_the_pipeline_applies_the_rule_as_the_model_does():
    tris = _strip_comments(_src("fxtris.c"))
    run = _function(tris, "fxRunPipeline")
    assert re.search(r"const int trClean = fxtr_pipeline_clean\(\(new_gl_state & _NEW_TEXTURE\) != 0,"
                     r"\s*fxMesa->trDirty,\s*fxMesa->trStamp != fxtr_stamp,"
                     r"\s*\(fxMesa->new_state & FX_NEW_TEXTURING\) != 0\);", run), run[:600]
    assert re.search(r"const int trSkip = trClean && fxtr_mode > 0;", run)
    calls = re.findall(r"fxtr_runs\(new_gl_state, (\w+), _NEW_TEXTURE, trSkip,\s*fxMesa->trHolds, (\w+), (\w+)\)", run)
    assert calls == [("_FX_NEW_IS_IN_HARDWARE", "FXTR_IIH", "0"),
                     ("_FX_NEW_RENDERSTATE", "FXTR_RS", "trIIH"),
                     ("_FX_NEW_SETUP_FUNCTION", "FXTR_VS", "trIIH")], calls
    # the classifier's early return keeps the bits and the dirty mark for the next draw
    skip = re.search(r"if \(fxMesa->d3state == FXD3S_SKIP && !fxMesa->fallback\) \{(.*?)\breturn;", run, re.S)
    assert skip, "the classifier's early return"
    assert "fxtr_holds_after(fxMesa->trHolds, trIIH, 0, 0, fxMesa->fallback)" in skip.group(1)
    assert "trDirty" not in skip.group(1) and "new_gl_state = 0" not in skip.group(1)
    tail = run[skip.end():]
    a = tail.find("fxMesa->trHolds = fxtr_holds_after(fxMesa->trHolds, trIIH, trRS, trVS, fxMesa->fallback);")
    b = tail.find("fxMesa->new_gl_state = 0;")
    c = tail.find("fxMesa->trDirty = 0;")
    assert 0 <= a < b < c, (a, b, c)
    # the choosers run only out of fallback, as before
    assert re.search(r"if \(!fxMesa->fallback\) \{\s*if \(fxtr_runs\(new_gl_state, _FX_NEW_RENDERSTATE", tail)


def test_the_update_applies_the_rule_as_the_model_does():
    upd = _strip_comments(_function(_src("fxdd.c"), "fxDDUpdateDDPointers"))
    for pat in (r"const int pending = \(fxMesa->new_state & FX_NEW_TEXTURING\) != 0;",
                r"const int moved = fxMesa->trStamp != fxtr_stamp;",
                r"const int same = valid && !pending && !moved\s*&& fxtr_same\(fxMesa->trSnap,",
                r"if \(fxtr_update_clean\(valid, pending, moved, same\)\)\s*fxtr_clean\+\+;",
                r"fxMesa->trDirty = GL_TRUE;\s*if \(fxMesa->trSnap\) \{\s*fxtr_take\(",
                r"fxMesa->trStamp = fxtr_stamp;",
                r"if \(fxtr_derived_drops_copy\(valid, valid\s*&& fxtr_same\(",
                r"fxMesa->trValid = GL_FALSE;\s*fxMesa->trDirty = GL_TRUE;",
                r"fxMesa->trHolds = fxtr_holds_raise\(fxMesa->trHolds, new_state,\s*"
                r"FXTR_HOLD_IIH, FXTR_HOLD_RS, FXTR_HOLD_VS\);"):
        assert re.search(pat, upd), pat
    # the derived branch drops the copy - it never retakes it or the stamp
    i = upd.find("else if (new_state & (_NEW_PROGRAM | _NEW_TEXTURE_MATRIX))")
    assert i >= 0, "the program / texture-matrix branch"
    derived = upd[i:]
    derived = derived[:derived.index("fxMesa->trHolds = fxtr_holds_raise")]
    assert "fxtr_take" not in derived and "trStamp" not in derived, derived
    # all of it before the bits are handed to the pipeline
    assert upd.index("fxtr_holds_raise") < upd.index("fxMesa->new_gl_state |= new_state;")
    init = _strip_comments(_src("fxdd.c"))
    for pat in (r"fxtr_build_segments\(ctx\);\s*fxMesa->trSnap = \(unsigned char \*\) "
                r"MALLOC\(fxtr_snap_size\(fxtr_segs, fxtr_nsegs\)\);\s*fxMesa->trValid = GL_FALSE;"
                r"\s*fxMesa->trDirty = GL_TRUE;\s*fxMesa->trHolds = 0;\s*fxMesa->trStamp = fxtr_stamp;",
                r"if \(fxMesa->trSnap\)\s*FREE\(fxMesa->trSnap\);\s*fxMesa->trSnap = NULL;"):
        assert re.search(pat, init), pat


def test_the_projective_format_holds_the_vertex_state():
    """fxCheckTexSizes switches the vertex format to the projective one; only
    fxChooseVertexState takes it off again, and 0.1.99 ran that at every
    texture bit - so the switch holds it"""
    chk = _strip_comments(_function(_src("fxvb.c"), "fxCheckTexSizes"))
    i = chk.find("fxMesa->SetupIndex |= (SETUP_PTEX|SETUP_RGBA);")
    j = chk.find("fxMesa->trHolds |= FXTR_BIT(FXTR_VS);")
    assert 0 <= i < j, (i, j)


def test_the_switch_and_the_log_lines():
    """RETROGL_TEXREVAL is read once, through fxst_shadow_switch (on unless
    0/off/false/no), beside RETROGL_EXT_SHADOW; the ICD logs it at context
    creation and its totals at teardown"""
    setup = _strip_comments(_src("fxsetup.c"))
    assert re.search(r"^int fxtr_mode = -1;", setup, re.M)
    assert re.search(r"^int fxtr_known = 1;", setup, re.M)
    reset = _function(setup, "fxSetupShadowReset")
    assert re.search(r"if \(fxst_on < 0\) \{[^}]*fxtr_mode = fxst_shadow_switch\(getenv\(\"RETROGL_TEXREVAL\"\), "
                     r"&fxtr_known\);", reset), reset
    api = _src("fxapi.c")
    assert 'rgl_log("texreval: RETROGL_TEXREVAL=%d%s%s (fxtexreval.h)"' in api
    assert '"texreval totals: RETROGL_TEXREVAL=%d - %lu texture-state update(s), "' in api
    m = re.search(r'rgl_log\("texreval totals:.*?\]\);', api, re.S)
    assert m, "the totals log call"
    args = re.sub(r"\s+", "", m.group(0).split('",')[-1])
    assert args == ("fxtr_mode>0,fxtr_updates,fxtr_clean,fxtr_dropped,"
                    "fxtr_ran[FXTR_IIH],fxtr_saved[FXTR_IIH],fxtr_ran[FXTR_RS],fxtr_saved[FXTR_RS],"
                    "fxtr_ran[FXTR_VS],fxtr_saved[FXTR_VS]);"), args
