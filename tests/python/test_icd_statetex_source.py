"""voodoo-cleanroom ICD 0.1.88/0.1.89/0.1.91: RETROGL_EXT_SHADOW and RETROGL_EAGER_TEX.

Two switches (fork retro3dfx-gl, branch retro3dfx-statetex; carried into 0.1.89
on branch retro3dfx-089):

* RETROGL_EXT_SHADOW skips a Napalm combine-extension call
  (grColorCombineExt, grAlphaCombineExt, the grTexAlphaCombineExt +
  grTexColorCombineExt pair of a TMU, grConstantColorValueExt) and the three
  grVertexLayout calls of FX_grHints_NoLock when the arguments repeat the last
  ones that reached Glide - every texture bind re-sent all of them, and our h5
  Glide turns each into register writes in the command FIFO at the next draw.
  0.1.88 made it opt-in (exactly "1"); 0.1.89 turns it ON BY DEFAULT (Quake III
  108.0 -> 109.7 fps on .124) and "0" / "off" turns it off; 0.1.91 (the
  0.1.89 review) adds "false" / "no" and names a value it does not know;
* RETROGL_EAGER_TEX=1 downloads a texture once its specification is done (the
  hooks only note it; the download is decided when the application binds or
  specifies another texture or swaps) instead of at the first bind, which
  inside a timedemo is a frame. Still opt-in: exactly "1".

Off, the ICD must make exactly the Glide calls it made before.
tests/native/test_icd_statetex.c proves the decision logic (the shadow's
default; on a model of the h5 Glide routines, that the shadow leaves Glide in the state the
unshadowed stream does; on a model of the texture manager, that the eager path
coalesces, never evicts and never sends a level without texels); this file
pins the TRUE source to that test's copy of the header and checks the wiring
around it in the fork clone: where the switches are read, that the off path
makes 0.1.86's extended calls argument for argument, that every extended call
goes through its wrapper, every place the shadow must be dropped, and every
eager hook. Skips loudly when no fork clone carrying fxstatetex.h exists.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
PIN = ROOT / "tests" / "native" / "fxstatetex_pin.h"

EXT_CALLS = ("grColorCombineExt", "grAlphaCombineExt", "grTexAlphaCombineExt",
             "grTexColorCombineExt", "grConstantColorValueExt")

# ICD 0.1.86 (fork 64f9764): the extended calls fxsetup.h made, in source
# order, argument for argument (whitespace removed). With RETROGL_EXT_SHADOW
# unset the wrappers must make exactly these.
BASELINE = "64f9764"
CCV = ("(((GLuint)(envColor[0]*255.0f)))|(((GLuint)(envColor[1]*255.0f))<<8)|"
       "(((GLuint)(envColor[2]*255.0f))<<16)|(((GLuint)(envColor[3]*255.0f))<<24)")
FIELDS = ("SourceA", "ModeA", "SourceB", "ModeB", "SourceC", "InvertC", "SourceD",
          "InvertD", "Shift", "Invert")
_ZP = ["GR_CMBX_ZERO", "GR_FUNC_MODE_ZERO", "GR_CMBX_ZERO", "GR_FUNC_MODE_ZERO",
       "GR_CMBX_ZERO", "FXTRUE", "GR_CMBX_ZERO", "FXFALSE", "0", "FXFALSE"]
STREAM_0186 = [
    ("grConstantColorValueExt", ["tmu", CCV]),                       # GL_BLEND
    ("grConstantColorValueExt", ["tmu", CCV]),                       # GL_COMBINE
    ("grColorCombineExt", ["GR_CMBX_TEXTURE_RGB", "GR_FUNC_MODE_X", "GR_CMBX_ZERO",
                           "GR_FUNC_MODE_X", "GR_CMBX_ZERO", "FXTRUE", "GR_CMBX_ZERO",
                           "FXFALSE", "0", "FXFALSE"]),
    ("grAlphaCombineExt", ["GR_CMBX_TEXTURE_ALPHA", "GR_FUNC_MODE_X", "GR_CMBX_ZERO",
                           "GR_FUNC_MODE_X", "GR_CMBX_ZERO", "FXTRUE", "GR_CMBX_ZERO",
                           "FXFALSE", "0", "FXFALSE"]),
    ("grTexAlphaCombineExt", ["tmu"] + ["alphaComb." + f for f in FIELDS]),
    ("grTexColorCombineExt", ["tmu"] + ["colorComb." + f for f in FIELDS]),
    ("grTexAlphaCombineExt", ["FX_TMU1"] + _ZP),                      # disable tex1
    ("grTexColorCombineExt", ["FX_TMU1"] + _ZP),
    ("grTexAlphaCombineExt", ["FX_TMU0", "GR_CMBX_OTHER_TEXTURE_ALPHA", "GR_FUNC_MODE_X",
                              "GR_CMBX_ZERO", "GR_FUNC_MODE_X", "GR_CMBX_ZERO", "FXTRUE",
                              "GR_CMBX_ZERO", "FXFALSE", "0", "FXFALSE"]),  # compiled out
    ("grTexColorCombineExt", ["FX_TMU0", "GR_CMBX_OTHER_TEXTURE_RGB", "GR_FUNC_MODE_X",
                              "GR_CMBX_ZERO", "GR_FUNC_MODE_X", "GR_CMBX_ZERO", "FXTRUE",
                              "GR_CMBX_ZERO", "FXFALSE", "0", "FXFALSE"]),
    ("grColorCombineExt", ["GR_CMBX_ITRGB", "GR_FUNC_MODE_X", "GR_CMBX_ZERO",
                           "GR_FUNC_MODE_ZERO", "GR_CMBX_ZERO", "FXTRUE", "GR_CMBX_ZERO",
                           "FXFALSE", "0", "FXFALSE"]),            # no texture
    ("grAlphaCombineExt", ["GR_CMBX_ITALPHA", "GR_FUNC_MODE_X", "GR_CMBX_ZERO",
                           "GR_FUNC_MODE_ZERO", "GR_CMBX_ZERO", "FXTRUE", "GR_CMBX_ZERO",
                           "FXFALSE", "0", "FXFALSE"]),
]
WRAPPERS = ("fx_sh_grColorCombineExt", "fx_sh_grAlphaCombineExt",
            "fx_sh_grTexCombineExtPair", "fx_sh_grConstantColorValueExt")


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


def _signature(text, name):
    m = re.search(r"^" + re.escape(name) + r"\s*\(([^;{]*)\)\s*\{", text, re.M)
    assert m, name + " signature not found"
    return [re.findall(r"(\w+)\s*$", p.strip())[0] for p in m.group(1).split(",")]


def _calls(text, pattern):
    """[(callee, [args whitespace-removed], start offset)] for every match, in order"""
    out = []
    for m in re.finditer(pattern, text):
        i = j = m.end()
        depth = 1
        while depth:
            c = text[j]
            depth += (c == "(") - (c == ")")
            j += 1
        parts, cur, d = [], "", 0
        for c in text[i:j - 1]:
            if c == "," and d == 0:
                parts.append(cur)
                cur = ""
                continue
            d += (c == "(") - (c == ")")
            cur += c
        parts.append(cur)
        out.append((m.group(1), [re.sub(r"\s+", "", p) for p in parts], m.start()))
    return out


def _off_path_stream(setup_c, setup_h):
    """fxsetup.h's wrapper call sites with each wrapper's Glide calls inlined -
    what the ICD sends with RETROGL_EXT_SHADOW unset"""
    inline = {}
    for w in WRAPPERS:
        body = _function(setup_c, w)
        params = _signature(setup_c, w)
        glide = _calls(body, r"fxMesa->Glide\.(gr\w+)\s*\(")
        assert glide, w
        inline[w] = (params, [(callee, args) for callee, args, _ in glide])
    stream = []
    for wrapper, args, pos in _calls(setup_h, r"\b(" + "|".join(WRAPPERS) + r")\s*\("):
        params, body_calls = inline[wrapper]
        assert len(args) == len(params), (wrapper, args)
        bind = dict(zip(params, args))
        assert bind["fxMesa"] == "fxMesa", (wrapper, args)
        before = setup_h[:pos]

        def value(expr):
            m = re.fullmatch(r"(\w+)->(\w+)", expr)
            if not m:
                return bind.get(expr, expr)
            struct = bind[m.group(1)]
            assert struct.startswith("&"), (wrapper, struct)
            name, field = struct[1:], m.group(2)
            # a struct whose fields are each set exactly once right here is a
            # literal; alphaComb / colorComb are read as the old calls read them
            sets = re.findall(r"\b" + name + r"\." + field + r"\s*=\s*([^;]+);", before)
            if name not in ("alphaComb", "colorComb") and sets:
                return re.sub(r"\s+", "", sets[-1])
            return name + "." + field

        for callee, cargs in body_calls:
            stream.append((callee, [value(a) for a in cargs]))
    return stream


def test_the_native_test_pins_the_true_header_byte_for_byte():
    assert (_glide_dir() / "fxstatetex.h").read_bytes() == PIN.read_bytes(), \
        "fork fxstatetex.h differs from tests/native/fxstatetex_pin.h - copy the fork's over the pin"


def test_switches_are_read_once_shadow_by_default_eager_only_for_exactly_1():
    """0.1.89: the shadow is read through fxst_shadow_switch (on unless one of
    the off words "0" / "off" / "false" / "no"; a value that is none of its
    words is reported in fxst_known; the native test pins every value against
    0.1.88's exactly-"1" rule), from a plain getenv() of the literal name, so
    the 3dfx Control Panel's checker sees the ICD read it; RETROGL_EAGER_TEX
    keeps 0.1.88's exactly-"1" rule; RETROGL_TEXCOMPRESS is read in the same
    once-block (tests/python/test_icd_texcompress_source.py)"""
    src = _strip_comments(_src("fxsetup.c"))
    assert re.search(r"^int fxst_on = -1;", src, re.M)
    assert re.search(r"^int fxst_known = 1;", src, re.M)
    assert re.search(r"^int fxst_eager = -1;", src, re.M)
    is1 = _function(src, "fxst_env_is_1")
    assert re.search(r"e != NULL && e\[0\] == '1' && e\[1\] == '\\0'", is1), is1
    reset = _function(src, "fxSetupShadowReset")
    assert re.search(r'if \(fxst_on < 0\) \{\s*'
                     r'fxst_on = fxst_shadow_switch\(getenv\("RETROGL_EXT_SHADOW"\), &fxst_known\);\s*'
                     r'fxst_eager = fxst_env_is_1\("RETROGL_EAGER_TEX"\);\s*'
                     r'fxtc_mode_cur = fxtc_mode\(getenv\("RETROGL_TEXCOMPRESS"\), &fxtc_known\);\s*'
                     # ICD 0.1.93 reads its fxdoom3.h switches in the same once-only block
                     r'(?:fxDoom3ReadSwitches\(\);[^\n]*\s*)?\}',
                     reset), reset
    assert "fxst_reset(&fxst);" in reset
    assert 'fxst_env_is_1("RETROGL_EXT_SHADOW")' not in src, "0.1.88's opt-in read is back"
    # the default lives in the header the native test compiles: unset is ON
    # (and known), only the off words turn it off
    sw = _function(_strip_comments(_src("fxstatetex.h")), "fxst_shadow_switch")
    assert re.search(r'off_w\[4\] = \{ "0", "off", "false", "no" \};', sw), sw
    assert re.search(r'on_w\[5\] = \{ "", "1", "on", "true", "yes" \};', sw), sw
    assert re.search(r"int i, on = 1, k = \(e == 0\);", sw), "unset must be ON and known"
    # nobody else reads them
    for f in ("fxsetup.c", "fxsetup.h", "fxglidew.c", "fxddtex.c", "fxapi.c", "fxtexman.c", "fxdd.c"):
        body = _strip_comments(_src(f))
        n = body.count('"RETROGL_EXT_SHADOW"') + body.count('"RETROGL_EAGER_TEX"')
        assert n == (2 if f == "fxsetup.c" else 0), (f, n)


def test_an_unrecognised_shadow_value_is_named_and_the_off_switch_too():
    """0.1.89 review (shipped in 0.1.91): 0.1.88 read every value but "1" as OFF and 0.1.89 reads
    every value but the off words as ON, so a value the switch does not know
    must not flip it unnoticed - the context's statetex line names it, as the
    texcompress line does for its own switch; and an ON line names the off
    switch, the one step that rules the shadow out of a mis-render"""
    create = _function(_strip_comments(_src("fxapi.c")), "fxMesaCreateContext")
    at = create.index('"statetex: RETROGL_EXT_SHADOW=%d%s%s RETROGL_EAGER_TEX=%d')
    line = create[at:create.index("fxst_eager > 0);", at)]   # the call ends there
    assert re.search(r'fxst_known \? "" : " \[the variable holds none of 0/off/false/no/1/on/true/yes:"\s*'
                     r'" the default \(on\) applies\]"', line), line
    assert re.search(r'fxst_on > 0 \? " \(on by default; 0/off/false/no = the 0\.1\.86 combine path\)"', line), line
    assert create.index("fxSetupShadowReset();") < at, "the switch is read before it is logged"


def test_the_two_word_matchers_stay_one_matcher():
    """fxst_word (fxstatetex.h) and fxtc_word (fxtexcomp.h) are the same
    trim-and-case-fold matcher; each header is compiled on its own by its host
    test (and pinned as its own copy), so the duplicate is kept identical here
    rather than shared"""
    st = _function(_strip_comments(_src("fxstatetex.h")), "fxst_word")
    tc_dir = _glide_dir()
    tc_path = tc_dir / "fxtexcomp.h"
    if not tc_path.is_file():
        pytest.skip("no fxtexcomp.h beside fxstatetex.h (pre-0.1.89 clone): matcher twin NOT checked")
    tc = _function(_strip_comments(tc_path.read_text(encoding="latin-1")), "fxtc_word")
    norm = lambda s: re.sub(r"\s+", " ", s).strip()
    assert norm(st) == norm(tc), "fxst_word and fxtc_word differ - change both or neither"


def test_the_off_path_makes_the_0186_calls_argument_for_argument():
    """every wrapper's Glide calls, inlined at every fxsetup.h call site, must
    be 0.1.86's stream - so an argument swapped inside a wrapper (al-> for co->)
    or a constant changed at a call site fails here"""
    setup_c = _strip_comments(_src("fxsetup.c"))
    setup_h = _strip_comments(_src("fxsetup.h"))
    got = _off_path_stream(setup_c, setup_h)
    assert len(got) == len(STREAM_0186), [c for c, _ in got]
    for i, (have, want) in enumerate(zip(got, STREAM_0186)):
        assert have == want, (i, have, want)
    # and the pair always sends the alpha half first, then the colour half,
    # each with ITS OWN struct: tmu, then the ten fields in Glide's order
    pair = _function(setup_c, "fx_sh_grTexCombineExtPair")
    calls = [(c, a) for c, a, _ in _calls(pair, r"fxMesa->Glide\.(gr\w+)\s*\(")]
    assert calls == [("grTexAlphaCombineExt", ["tmu"] + ["al->" + f for f in FIELDS]),
                     ("grTexColorCombineExt", ["tmu"] + ["co->" + f for f in FIELDS])], calls


def test_the_baseline_stream_is_what_64f9764_really_sent():
    """when the clone has the history, the embedded 0.1.86 stream is checked
    against the fork commit itself (else the embedded list is the reference)"""
    repo = _glide_dir().parents[3]
    r = subprocess.run(["git", "-C", str(repo), "show",
                        BASELINE + ":src/mesa/drivers/glide/fxsetup.h"],
                       capture_output=True, text=True, encoding="latin-1")
    if r.returncode != 0:
        pytest.skip(f"{repo} has no commit {BASELINE}: the embedded 0.1.86 stream is the reference")
    old = _strip_comments(r.stdout)
    got = [(c, a) for c, a, _ in _calls(old, r"fxMesa->Glide\.(gr\w*CombineExt|grConstantColorValueExt)\s*\(")]
    assert got == STREAM_0186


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
        assert _signature(src, name) == ["fxMesa", "a", "a_mode", "b", "b_mode", "c", "c_invert",
                                         "d", "d_invert", "shift", "invert"], name
    pair = _function(src, "fx_sh_grTexCombineExtPair")
    assert re.match(r"\s*if \(fxst_on > 0\) \{", pair)
    tail = pair[pair.rindex("}"):]
    assert re.fullmatch(
        r"\}\s*fxMesa->Glide\.grTexAlphaCombineExt\(tmu, al->SourceA, al->ModeA,\s*al->SourceB, al->ModeB,"
        r"\s*al->SourceC, al->InvertC,\s*al->SourceD, al->InvertD,\s*al->Shift, al->Invert\);"
        r"\s*fxMesa->Glide\.grTexColorCombineExt\(tmu, co->SourceA, co->ModeA,\s*co->SourceB, co->ModeB,"
        r"\s*co->SourceC, co->InvertC,\s*co->SourceD, co->InvertD,\s*co->Shift, co->Invert\);\s*", tail), tail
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


def _guarded_sites(text, call):
    """every call site of `call` and whether `if (fxst_eager > 0)` is the statement around it"""
    out = []
    for m in re.finditer(r"\b" + re.escape(call) + r"\s*\(", text):
        head = text[max(0, m.start() - 200):m.start()]
        out.append(bool(re.search(r"if \(fxst_eager > 0[^;{}]*\)\s*$", head)))
    return out


def test_eager_hooks_only_note_flush_or_forget_and_are_guarded():
    tex = _strip_comments(_src("fxddtex.c"))
    img = _function(tex, "fxDDTexImage2D")
    assert re.search(r"fxTexInvalidate\(ctx, texObj\);\s*if \(fxst_eager > 0\)\s*"
                     r"fxTMEagerNote\(ctx, texObj\);\s*$", img), \
        "glTexImage: invalidate exactly as before, then (switch on) note the texture"
    cimg = _function(tex, "fxDDCompressedTexImage2D")
    assert re.search(r"fxTexInvalidate\(ctx, texObj\);\s*if \(fxst_eager > 0\)\s*"
                     r"fxTMEagerNote\(ctx, texObj\);\s*$", cimg)
    param = _function(tex, "fxDDTexParam")
    assert re.search(r"fxTexInvalidate\(ctx, tObj\);\s*if \(fxst_eager > 0\)\s*fxTMEagerNote\(ctx, tObj\);"
                     r"\s*break;\s*case GL_TEXTURE_MAG_FILTER:", param), "MIN_FILTER"
    for case in ("GL_TEXTURE_BASE_LEVEL", "GL_TEXTURE_MAX_LEVEL"):
        assert re.search(r"case " + case + r":\s*fxTexInvalidate\(ctx, tObj\);\s*if \(fxst_eager > 0\)\s*"
                         r"fxTMEagerNote\(ctx, tObj\);\s*break;", param), case
    # the application moved on: any glBindTexture of another texture (BEFORE the
    # 1D/2D early return), SwapBuffers after the swap
    bind = _function(tex, "fxDDTexBind")
    assert re.search(r"if \(fxst_eager > 0\)\s*fxTMEagerFlush\(ctx, tObj\);\s*"
                     r"if \(\(target != GL_TEXTURE_1D\) && \(target != GL_TEXTURE_2D\)\)\s*return;", bind), bind
    api = _strip_comments(_src("fxapi.c"))
    swap = _function(api, "fxMesaSwapBuffers")
    assert re.search(r"grBufferSwap\(fxMesaCurrentCtx->swapInterval\);.*fxMesaCurrentCtx->stats\.swapBuffer\+\+;"
                     r"\s*\}\s*if \(fxst_eager > 0\)\s*fxTMEagerFlush\(fxMesaCurrentCtx->glCtx, NULL\);\s*\}\s*$",
                     swap, re.S), "SwapBuffers: after the swap, inside if (fxMesaCurrentCtx)"
    # never a pointer to a freed texture: deletion forgets it before freeing it,
    # a lazy download forgets it, a context destroy drops it before the teardown
    dele = _function(tex, "fxDDTexDel")
    assert dele.index("fxTMEagerForget(tObj);") < dele.index("if (!ti)") < dele.index("FREE(ti);")
    movein = _function(_strip_comments(_src("fxtexman.c")), "fxTMMoveInTM_NoLock")
    assert re.search(r"if \(fxst_eager > 0\)\s*fxTMEagerForget\(tObj\);\s*fxMesa->stats\.reqTexUpload\+\+;", movein)
    destroy = _function(api, "fxMesaDestroyContext")
    assert re.search(r"if \(fxst_eager > 0\)\s*fxst_pend_drop\(&fxst_pend\);", destroy)
    assert destroy.index("fxst_pend_drop(&fxst_pend);") < destroy.index("grSstWinClose(") \
        < destroy.index("_mesa_destroy_context(")
    # where each lives, and every call site is guarded (off = one test, nothing else)
    sites = {"fxTMEagerNote": {"fxddtex.c": 5}, "fxTMEagerFlush": {"fxddtex.c": 1, "fxapi.c": 1},
             "fxTMEagerForget": {"fxddtex.c": 1, "fxtexman.c": 1}, "fxTMEagerLoad": {}}
    for f in ("fxddtex.c", "fxapi.c", "fxtexman.c", "fxsetup.h", "fxglidew.c", "fxdd.c", "fxtris.c",
              "fxvb.c", "fxwgl.c"):
        if not (_glide_dir() / f).is_file():
            continue
        text = _strip_comments(_src(f))
        for call, where in sites.items():
            guards = _guarded_sites(text, call)
            assert len(guards) == where.get(f, 0), (f, call, len(guards))
            assert all(guards), f"{f}: a {call} call without `if (fxst_eager > 0)` around it"
    # sub-images and palettes never schedule a download (they stay lazy)
    assert "fxTMEagerNote" not in _function(tex, "fxDDTexSubImage2D")
    assert "fxTMEagerNote" not in _function(tex, "fxDDCompressedTexSubImage2D")
    assert "fxTMEagerNote" not in _function(tex, "fxDDTexPalette")


def test_a_level_holds_texels_only_when_it_was_given_them():
    """fxstTexels: cleared by every (re)specification, set only once texels
    were stored - never by an allocate-only call - and touched only when the
    switch is on"""
    tex = _strip_comments(_src("fxddtex.c"))
    writes = list(re.finditer(r"mml->fxstTexels = (GL_TRUE|GL_FALSE);", tex))
    assert len(writes) == 6, len(writes)
    for m in writes:
        head = tex[max(0, m.start() - 260):m.start()]
        assert re.search(r"if \(fxst_eager > 0[^;{}]*\)\s*$", head), head[-120:]
    img = _function(tex, "fxDDTexImage2D")
    assert re.search(r"mml = FX_MIPMAP_DATA\(texImage\);\s*if \(fxst_eager > 0\)\s*mml->fxstTexels = GL_FALSE;", img)
    stored = img.index("mml->fxstTexels = GL_TRUE;")
    assert img.index("if (pixels != NULL) {") < img.index("StoreImage(") < stored \
        < img.index("if (level == texObj->BaseLevel && texObj->GenerateMipmap)"), \
        "inside if (pixels != NULL), after the store, before the generate-mipmap loop re-points mml"
    ratio = img.index("adjust2DRatio(")
    assert ratio < img.index("return;", ratio) < stored, "set after the store that can fail, not before"
    sub = _function(tex, "fxDDTexSubImage2D")
    assert re.search(r"if \(fxst_eager > 0 && pixels != NULL && xoffset == 0 && yoffset == 0 &&\s*"
                     r"width == \(GLsizei\) texImage->Width && height == \(GLsizei\) texImage->Height\)\s*"
                     r"mml->fxstTexels = GL_TRUE;", sub), "only a sub-image covering the whole level"
    assert sub.index("mml->fxstTexels") < sub.index("if (level == texObj->BaseLevel && texObj->GenerateMipmap)"), \
        "before the generate-mipmap loop re-points mml"
    cimg = _function(tex, "fxDDCompressedTexImage2D")
    assert re.search(r"mml = FX_MIPMAP_DATA\(texImage\);\s*if \(fxst_eager > 0\)\s*mml->fxstTexels = GL_FALSE;", cimg)
    assert re.search(r"MEMCPY\(texImage->Data, data, texImage->CompressedSize\);\s*\}\s*"
                     r"if \(fxst_eager > 0 && data != NULL\)\s*mml->fxstTexels = GL_TRUE;", cimg)
    csub = _function(tex, "fxDDCompressedTexSubImage2D")
    assert re.search(r"if \(fxst_eager > 0 && data != NULL && xoffset == 0 && yoffset == 0 &&\s*"
                     r"width == \(GLsizei\) texImage->Width && height == \(GLint\) texImage->Height\)\s*"
                     r"mml->fxstTexels = GL_TRUE;\s*for \(i = 0; i < rows; i\+\+\)", csub)
    # read in one place: the eager decision's level walk
    for f in ("fxsetup.c", "fxsetup.h", "fxapi.c", "fxtexman.c", "fxdd.c"):
        n = len(re.findall(r"fxstTexels", _strip_comments(_src(f))))
        assert n == (1 if f == "fxsetup.c" else 0), (f, n)
    # appended, so every existing tfxMipMapLevel field keeps its offset (0.1.92
    # appends RETROGL_TEXCOMPRESS=force's fields after it, the same way, and its
    # review fix one more - the level's write time: only those may follow, in
    # that order, and only after it)
    drv = _strip_comments(_src("fxdrv.h"))
    mml = re.search(r"typedef struct\s*\{([^}]*)\}\s*tfxMipMapLevel;", drv).group(1)
    m = re.search(r"GLsizei width, height;\s*GLint wScale, hScale;\s*GrTextureFormat_t glideFormat;\s*"
                  r"GLboolean fxstTexels;", mml)
    assert m and m.start() == len(mml) - len(mml.lstrip()), mml
    tail = mml[m.end():]
    assert not tail.strip() or re.fullmatch(
        r"\s*GLboolean fxtcForced;\s*GLint fxtcAsked;\s*GLenum fxtcSrcFormat, fxtcSrcType;\s*"
        r"GLuint fxtcPlain;\s*(?:unsigned long fxtcWriteSwap;\s*)?", tail), tail


def test_eager_decides_with_the_header_and_never_evicts():
    src = _strip_comments(_src("fxsetup.c"))
    load = _function(src, "fxTMEagerLoad")
    assert re.search(r"^static void\s*fxTMEagerLoad\(", src, re.M), "only the note/flush paths reach it"
    assert re.match(r"\s*fxMesaContext fxMesa = FX_CONTEXT\(ctx\);", load)
    assert "if (fxst_eager <= 0 || !fxMesa || !fxMesa->glideContext || !ti)" in load
    # the decision, then the room of the pool the download would take, BEFORE fxTMMoveInTM
    assert load.index("fx_eager_levels(fxMesa, tObj, &in);") < load.index("fxst_eager_gate(&in)") \
        < load.index("fxTexValidate(ctx, tObj);") < load.index("fx_eager_room(fxMesa, FX_TMU0)") \
        < load.index("fxst_eager_where(&in)") < load.index("fxTMMoveInTM(")
    assert "lastTimeUsed" not in load and "texBindNumber" not in load
    assert len(re.findall(r"\bfxTMEagerLoad\(ctx, prev\);", src)) == 2
    note = _function(src, "fxTMEagerNote")
    assert re.search(r"if \(fxst_eager <= 0 \|\| !tObj \|\| !tObj->DriverData\)\s*return;\s*"
                     r"prev = \(struct gl_texture_object \*\) fxst_pend_note\(&fxst_pend, tObj\);\s*"
                     r"if \(prev\)\s*fxTMEagerLoad\(ctx, prev\);\s*$", note), note
    flush = _function(src, "fxTMEagerFlush")
    assert re.search(r"if \(fxst_eager <= 0\)\s*return;\s*"
                     r"prev = \(struct gl_texture_object \*\) fxst_pend_flush\(&fxst_pend, keep\);\s*"
                     r"if \(prev\)\s*fxTMEagerLoad\(ctx, prev\);\s*$", flush), flush
    forget = _function(src, "fxTMEagerForget")
    assert re.fullmatch(r"\s*if \(fxst_eager > 0\)\s*fxst_pend_forget\(&fxst_pend, tObj\);\s*", forget), forget
    # the level walk feeds fxst_eager_levels exactly what fxTexValidate reads
    levels = _function(src, "fx_eager_levels")
    for pat in (r"const struct gl_texture_image \*im = t->Image\[0\]\[l\];",
                r"lv\[l\]\.data = \(im->Data != NULL\);", r"lv\[l\]\.max_log2 = \(int\) im->MaxLog2;",
                r"lv\[l\]\.texels = mml->fxstTexels;", r"lv\[l\]\.width = mml->width;",
                r"lv\[l\]\.height = mml->height;",
                r"fxst_eager_levels\(in, lv, MAX_TEXTURE_LEVELS, t->BaseLevel, t->MaxLevel,\s*"
                r"\(t->MinFilter != GL_NEAREST\) && \(t->MinFilter != GL_LINEAR\),\s*"
                r"fxMesa->textureMaxLod, FX_RESCALE_BIG_TEXURES_HACK\);"):
        assert re.search(pat, levels), pat
    validate = _function(src, "fxTexValidate")
    assert "maxl = ti->maxLevel = MIN2(tObj->MaxLevel, tObj->Image[0][0]->MaxLog2);" in validate, \
        "fxst_eager_levels mirrors fxTexValidate's maxl (level 0's MaxLog2)"
    assert re.search(r"#define FX_RESCALE_BIG_TEXURES_HACK\s+1", _src("fxdrv.h"))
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
    # the lazy placement eager copies: TMU0, else (two TMUs, no room in TMU0) TMU1
    single = _function(src, "fxSetupSingleTMU_NoLock")
    assert re.search(r"if \(fxMesa->haveTwoTMUs\) \{\s*if \(fxTMCheckStartAddr\(fxMesa, FX_TMU0, ti\)\) \{\s*"
                     r"fxTMMoveInTM_NoLock\(fxMesa, tObj, FX_TMU0\);\s*\}\s*else \{\s*"
                     r"fxTMMoveInTM_NoLock\(fxMesa, tObj, FX_TMU1\);", single)
    check = _function(texman, "fxTMCheckStartAddr")
    assert re.search(r"if \(fxMesa->HaveTexUma\) \{\s*return FXTRUE;", check)
