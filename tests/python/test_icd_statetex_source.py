"""voodoo-cleanroom ICD 0.1.88: RETROGL_EXT_SHADOW=1 and RETROGL_EAGER_TEX=1.

Two opt-in switches (fork retro3dfx-gl, branch retro3dfx-statetex):

* RETROGL_EXT_SHADOW=1 skips a Napalm combine-extension call
  (grColorCombineExt, grAlphaCombineExt, the grTexAlphaCombineExt +
  grTexColorCombineExt pair of a TMU, grConstantColorValueExt) and the three
  grVertexLayout calls of FX_grHints_NoLock when the arguments repeat the last
  ones that reached Glide - every texture bind re-sent all of them, and our h5
  Glide turns each into register writes in the command FIFO at the next draw;
* RETROGL_EAGER_TEX=1 downloads a texture when it is specified instead of at
  the first bind, which inside a timedemo is a frame.

Unset (or anything but "1") the ICD must make exactly the Glide calls it made
before. tests/native/test_icd_statetex.c proves the decision logic (and, on a
model of the h5 Glide routines, that the shadow leaves Glide in the state the
unshadowed stream does); this file pins the TRUE source to that test's copy of
the header and checks the wiring around it in the fork clone: where the
switches are read, that every extended call goes through its wrapper, that a
wrapper's off path is one test then the old call, and every place the shadow
must be dropped. Skips loudly when no fork clone carrying fxstatetex.h exists.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
PIN = ROOT / "tests" / "native" / "fxstatetex_pin.h"

EXT_CALLS = ("grColorCombineExt", "grAlphaCombineExt", "grTexAlphaCombineExt",
             "grTexColorCombineExt", "grConstantColorValueExt")


def _glide_dir():
    d = next((p for p in CANDIDATES if (p / "fxstatetex.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone carrying fxstatetex.h (branch retro3dfx-statetex) - "
                    "the ICD 0.1.88 RETROGL_EXT_SHADOW / RETROGL_EAGER_TEX wiring NOT checked")
    return d


def _src(name):
    return (_glide_dir() / name).read_text(encoding="latin-1")


def _strip_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _function(text, name):
    """the body of a top-level C function definition (brace-matched)"""
    m = re.search(r"^(?:[A-Za-z_][\w \*]*?[ \*])?" + re.escape(name) + r"\s*\([^;{]*\)\s*\{", text, re.M)
    assert m, name + " not found"
    i, depth = m.end(), 1
    while depth:
        c = text[i]
        depth += (c == "{") - (c == "}")
        i += 1
    return text[m.end():i - 1]


def test_the_native_test_pins_the_true_header_byte_for_byte():
    assert (_glide_dir() / "fxstatetex.h").read_bytes() == PIN.read_bytes(), \
        "fork fxstatetex.h differs from tests/native/fxstatetex_pin.h - copy the fork's over the pin"


def test_switches_are_read_once_exactly_1_means_on():
    src = _strip_comments(_src("fxsetup.c"))
    assert re.search(r"^int fxst_on = -1;", src, re.M)
    assert re.search(r"^int fxst_eager = -1;", src, re.M)
    is1 = _function(src, "fxst_env_is_1")
    assert re.search(r"e != NULL && e\[0\] == '1' && e\[1\] == '\\0'", is1), is1
    reset = _function(src, "fxSetupShadowReset")
    assert re.search(r'if \(fxst_on < 0\) \{\s*fxst_on = fxst_env_is_1\("RETROGL_EXT_SHADOW"\);\s*'
                     r'fxst_eager = fxst_env_is_1\("RETROGL_EAGER_TEX"\);\s*\}', reset), reset
    assert "fxst_reset(&fxst);" in reset
    # nobody else reads them
    for f in ("fxsetup.c", "fxsetup.h", "fxglidew.c", "fxddtex.c", "fxapi.c", "fxtexman.c", "fxdd.c"):
        body = _strip_comments(_src(f))
        n = body.count('"RETROGL_EXT_SHADOW"') + body.count('"RETROGL_EAGER_TEX"')
        assert n == (2 if f == "fxsetup.c" else 0), (f, n)


def test_every_extended_call_goes_through_its_wrapper():
    glide = _glide_dir()
    for path in sorted(glide.glob("*.[ch]")):
        if path.name in ("fxg.c", "fxg.h", "glide3x_dxe.c", "fxstatetex.h"):
            continue          # the FX_TRAP_GLIDE shim (compiled out), DJGPP, the decisions
        text = _strip_comments(path.read_text(encoding="latin-1"))
        for call in EXT_CALLS:
            sites = [m.start() for m in re.finditer(r"Glide\." + call + r"\s*\(", text)]
            if path.name != "fxsetup.c":
                assert not sites, f"{path.name} calls {call} directly"
                continue
            assert len(sites) == 1, (call, len(sites))
            owner = text.rfind("\nfx_sh_", 0, sites[0])
            assert owner >= 0 and text.startswith("\nfx_sh_gr", owner), call
    # and the setups use the wrappers: 2 colour + 2 alpha, the pair from the env
    # and the two placement branches, the constant colour of BLEND and COMBINE
    h = _strip_comments(_src("fxsetup.h"))
    assert h.count("fx_sh_grColorCombineExt(fxMesa,") == 2
    assert h.count("fx_sh_grAlphaCombineExt(fxMesa,") == 2
    assert h.count("fx_sh_grTexCombineExtPair(fxMesa,") == 3
    assert h.count("fx_sh_grConstantColorValueExt(fxMesa, tmu,") == 2


def test_each_wrapper_is_one_test_then_the_old_call_when_off():
    src = _strip_comments(_src("fxsetup.c"))
    for name, call in (("fx_sh_grColorCombineExt", "grColorCombineExt"),
                       ("fx_sh_grAlphaCombineExt", "grAlphaCombineExt")):
        body = _function(src, name)
        assert re.match(r"\s*if \(fxst_on > 0\) \{", body), name
        tail = body[body.rindex("}"):]
        assert re.search(r"fxMesa->Glide\." + call + r"\(a, a_mode, b, b_mode, c, c_invert,\s*"
                         r"d, d_invert, shift, invert\);\s*$", tail), name
    pair = _function(src, "fx_sh_grTexCombineExtPair")
    assert re.match(r"\s*if \(fxst_on > 0\) \{", pair)
    tail = pair[pair.rindex("}"):]
    tac, tcc = tail.find("Glide.grTexAlphaCombineExt(tmu,"), tail.find("Glide.grTexColorCombineExt(tmu,")
    assert 0 <= tac < tcc, "alpha then colour, unconditionally, as every caller always did"
    ccv = _function(src, "fx_sh_grConstantColorValueExt")
    assert re.fullmatch(r"\s*if \(fxst_on > 0 && !fxst_ccv\(&fxst, \(int\) tmu, \(unsigned int\) value\)\)\s*"
                        r"return;\s*fxMesa->Glide\.grConstantColorValueExt\(tmu, value\);\s*", ccv), ccv
    hints = _function(_strip_comments(_src("fxglidew.c")), "FX_grHints_NoLock")
    assert re.search(r"case GR_HINT_STWHINT:\s*\{\s*if \(fxst_on > 0 && !fxst_hint\(&fxst, \(unsigned int\) hintMask\)\)"
                     r"\s*break;\s*if \(hintMask & GR_STWHINT_W_DIFF_TMU0\)", hints), hints


def test_the_shadow_is_dropped_wherever_glide_state_changes_behind_it():
    src = _strip_comments(_src("fxsetup.c"))
    # classic calls that reach Glide drop the extended shadow (only when on)
    tcomb = _function(src, "fx_sh_grTexCombine")
    assert re.search(r"if \(fxst_on > 0\)\s*fxst_classic_tcomb\(&fxst\);\s*grTexCombine\(", tcomb)
    for name, call in (("fx_sh_grAlphaCombine", "grAlphaCombine"), ("fx_sh_grColorCombine", "grColorCombine")):
        body = _function(src, name)
        assert re.search(r"if \(fxst_on > 0\)\s*fxst_classic_ccac\(&fxst\);\s*" + call + r"\(", body), name
    # an extended call that reaches Glide drops the classic shadows it invalidates
    for name in ("fx_sh_grColorCombineExt", "fx_sh_grAlphaCombineExt"):
        body = _function(src, name)
        assert "memset(&fxShadow.sh_ccomb, 0xff" in body and "memset(&fxShadow.sh_acomb, 0xff" in body, name
    pair = _function(src, "fx_sh_grTexCombineExtPair")
    assert "memset(&fxShadow.sh_tcomb, 0xff, sizeof(fxShadow.sh_tcomb));" in pair, \
        "an extended pair must drop the classic grTexCombine shadow of BOTH TMUs"
    # grReset + direct layout calls
    layout = _function(_strip_comments(_src("fxglidew.c")), "FX_setupGrVertexLayout")
    assert re.search(r"if \(fxst_on > 0\)\s*fxst_layout\(&fxst\);\s*END_BOARD_LOCK\(\);\s*$", layout)
    # board open and grGlideSetState: fxSetupShadowReset (which resets fxst)
    api = _strip_comments(_src("fxapi.c"))
    create = _function(api, "fxMesaCreateContext")
    assert create.index("fxSetupShadowReset();") > create.rindex("grSstWinOpen")
    make = _function(api, "fxMesaMakeCurrent")
    assert re.search(r"grGlideSetState\(\(GrState \*\) fxMesa->state\);[^;]*;\s*fxSetupShadowReset\(\);", make)
    # the only grGlideSetState in the ICD is that one
    for path in sorted(_glide_dir().glob("*.c")):
        if path.name in ("fxg.c", "glide3x_dxe.c"):
            continue
        n = len(re.findall(r"\bgrGlideSetState\s*\(", _strip_comments(path.read_text(encoding="latin-1"))))
        assert n == (1 if path.name == "fxapi.c" else 0), (path.name, n)


def test_eager_download_hooks_follow_the_invalidation_and_are_guarded():
    tex = _strip_comments(_src("fxddtex.c"))
    img = _function(tex, "fxDDTexImage2D")
    assert re.search(r"fxTexInvalidate\(ctx, texObj\);\s*if \(fxst_eager > 0\)\s*"
                     r"fxTMEagerLoad\(ctx, texObj, pixels != NULL\);\s*$", img), \
        "glTexImage: invalidate exactly as before, then (switch on) the eager download"
    cimg = _function(tex, "fxDDCompressedTexImage2D")
    assert re.search(r"fxTexInvalidate\(ctx, texObj\);\s*if \(fxst_eager > 0\)\s*"
                     r"fxTMEagerLoad\(ctx, texObj, data != NULL\);\s*$", cimg)
    param = _function(tex, "fxDDTexParam")
    assert len(re.findall(r"fxTexInvalidate\(ctx, tObj\);\s*if \(fxst_eager > 0\)\s*"
                          r"fxTMEagerLoad\(ctx, tObj, GL_TRUE\);", param)) == 3, \
        "MIN_FILTER, BASE_LEVEL and MAX_LEVEL"
    assert tex.count("fxTMEagerLoad(") == 5
    # sub-images and palettes stay lazy, as before
    assert "fxTMEagerLoad" not in _function(tex, "fxDDTexSubImage2D")
    assert "fxTMEagerLoad" not in _function(tex, "fxDDTexPalette")


def test_eager_download_never_evicts_and_leaves_the_eviction_order_alone():
    src = _strip_comments(_src("fxsetup.c"))
    load = _function(src, "fxTMEagerLoad")
    assert re.match(r"\s*fxMesaContext fxMesa = FX_CONTEXT\(ctx\);", load)
    assert "if (fxst_eager <= 0 || !fxMesa || !fxMesa->glideContext || !ti)" in load
    # the decision, then the room of the pool the download would take, BEFORE fxTMMoveInTM
    assert load.index("fxst_eager_gate(&in)") < load.index("fxTexValidate(ctx, tObj);") \
        < load.index("fx_eager_room(fxMesa, FX_TMU0)") < load.index("fxst_eager_where(&in)") \
        < load.index("fxTMMoveInTM(")
    assert "lastTimeUsed" not in load and "texBindNumber" not in load
    room = _function(src, "fx_eager_room")
    assert "if (fxMesa->HaveTexUma)\n      tmu = FX_TMU0;" in room, \
        "under UMA both TMUs allocate from TMU0's pool (fxTMFindStartAddr)"
    complete = _function(src, "fx_eager_complete")
    for field in ("Complete", "_IsPowerOfTwo", "_MaxLevel", "_MaxLambda"):
        assert re.search(r"t->" + field + r" = \w+0;", complete), f"{field} not restored"
    # fxTMFindStartAddr is what evicts; first-fit, so "largest range >= size" means it never loops
    texman = _strip_comments(_src("fxtexman.c"))
    find = _function(texman, "fxTMFindStartAddr")
    assert "if (tmp->endAddr - tmp->startAddr >= size)" in find and "fxTMFindOldestObject" in find
