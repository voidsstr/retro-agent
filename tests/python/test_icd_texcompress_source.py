"""voodoo-cleanroom ICD 0.1.89 (+ its review fixes, shipped in 0.1.91) and
0.1.92: RETROGL_TEXCOMPRESS - the game's compressed textures honoured by default
(stored as FXT1), switchable off, and since 0.1.92 forceable ("force").

On .124 (V5 6000, Quake III demo four, 1024x768x32, 4 chips, vsync off,
2026-12-15) r_ext_compressed_textures 1 - every opaque image asked as
GL_RGB4_S3TC, which the ICD stores as FXT1 - read 114.4 / 114.9 fps against
108.2 uncompressed (+6 %; 0.1.86's opt_round1 arms read 107.8 / 108.4), and the
0.1.89 build (d1bcbea3) 116.7 against 109.7. The user: "default to
compressed, but allow me to change it in the 3dfx tool". So (fork retro3dfx-gl,
branch retro3dfx-089, src/mesa/drivers/glide/fxtexcomp.h):

* unset / "1" / "game" - the default: a compressed RGB/RGBA request from
  glTexImage is stored as FXT1 - a specific format (S3TC/DXTn, legacy S3TC,
  FXT1) as 0.1.86 stored it, and since 0.1.91 (the 0.1.89 review) the generic
  GL_COMPRESSED_RGB[A] of a 2D texture on a Voodoo4/5 too (Mesa's FX_TC_NAPALM
  block, whose macro no build ever defined; fxDDTexImage2D now makes its board
  test at run time). The other generic formats (alpha, luminance, intensity)
  and a 1D texture's generic request stay uncompressed (counted: nofxt1);
* "0" / "off" - stored uncompressed: a specific format as its base format
  GL_RGB / GL_RGBA, i.e. exactly what a plain GL_RGB / GL_RGBA request gets, a
  generic one under its own name; the compression extensions stay advertised
  and glCompressedTexImage (pre-compressed data) is untouched in both modes.
* "force" (0.1.92, branch retro3dfx-092) - game mode, and a PLAIN RGB/RGBA
  level of a 2D texture on a Voodoo4/5 is stored as FXT1 too, as an S3TC
  request is - unless the texture is updated in place: a glTexSubImage2D /
  glCopyTexSubImage2D into a forced level turns every forced level of it back
  to uncompressed BEFORE Mesa checks the call (dispatch wrappers installed only
  in this mode - Mesa refuses or mis-stores an unaligned update of a compressed
  level), as do a glCopyTexImage2D and a same-size re-upload, and the texture
  stays uncompressed while the game keeps writing it; a texture is forced
  whole or not at all, so its completeness is 0.1.91's.
* the 0.1.92 review: an update in place is writes that KEEP COMING. The first
  build marked a texture at any same-size re-upload of a forced level and
  never forced it again - and Quake II re-specifies every lightmap page at
  each map load and never deletes one, so from the second map no page was
  FXT1, and a single-level texture's turn-back was logged nowhere. Now the
  re-upload marks only within FXTC_QUICK_SWAPS SwapBuffers (rgl_swaps) of the
  level's previous one, the mark expires once the texture's last write
  (tfxMipMapLevel.fxtcWriteSwap, renewed by every specification and every
  sub-image into a marked texture) is older than that, a level forced again
  is counted (fxtc_reforced) and logged, and the re-specified level's own
  turn-back is counted and logged.

tests/native/test_icd_texcompress.c proves the decision (every format value x
mode x both inputs; game mode = the two 0.1.86 blocks with those inputs). This
file ties that test to the TRUE source in the fork clone: the pinned header,
every enum value against the GL headers, the native test's format table against
fxDDChooseTextureFormat's cases, its copies of Mesa's lists against Mesa's own
source, its 0.1.86 reference against fork commit 64f9764 (when the clone has
the history), the call site (tc_napalm = a Voodoo4/5 and a 2D texture, the
board test the extensions are advertised under) and its neighbours; and for
0.1.92 the native test's plain-format list and texel-format model against
Mesa's / fxDDChooseTextureFormat's own source, the guard on every force path
(with the switch unset no new code runs and the dispatch table is Mesa's), the
Mesa facts the design rests on (the compressed-level checks and the FXT1
store's 8x4 alignment, the decoder's addressing, the dispatch through
ctx->Exec), and the way a forced level goes back; for the review fix, where
each write time is taken and set, that the clock is wglSwapBuffers' own
counter, that the native test's model takes the ages the way fxddtex.c does,
and that its copy of the first build's decision is fork 3200a5f's. Skips
loudly when no fork clone carrying fxtexcomp.h exists.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
NATIVE = ROOT / "tests" / "native"
PIN = NATIVE / "fxtexcomp_pin.h"
NATIVE_TEST = NATIVE / "test_icd_texcompress.c"
BASELINE = "64f9764"          # ICD 0.1.86, the last build with the two old blocks
BASELINE_0191 = "841ae17"     # ICD 0.1.91, the decision force keeps as fxtc_compressed()

# the panel's own check of an environment row (tests/python/test_3dfxctl_settings.py)
ENV_READ = r'\bgetenv\s*\(\s*"{}"'

SPECIFIC = {"GL_COMPRESSED_RGB_FXT1_3DFX", "GL_COMPRESSED_RGBA_FXT1_3DFX",
            "GL_COMPRESSED_RGB_S3TC_DXT1_EXT", "GL_COMPRESSED_RGBA_S3TC_DXT1_EXT",
            "GL_COMPRESSED_RGBA_S3TC_DXT3_EXT", "GL_COMPRESSED_RGBA_S3TC_DXT5_EXT",
            "GL_RGB_S3TC", "GL_RGB4_S3TC", "GL_RGBA_S3TC", "GL_RGBA4_S3TC"}


def _glide_dir():
    d = next((p for p in CANDIDATES if (p / "fxtexcomp.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone carrying fxtexcomp.h (branch retro3dfx-089) - "
                    "the ICD 0.1.89 RETROGL_TEXCOMPRESS wiring NOT checked")
    return d


def _repo():
    return _glide_dir().parents[3]


def _src(name):
    return (_glide_dir() / name).read_text(encoding="latin-1")


def _strip_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _function(text, name):
    """the body of a C function definition (brace-matched)"""
    m = re.search(r"^(?:[A-Za-z_][\w \*]*?[ \*])?" + re.escape(name) + r"\s*\([^;{]*\)\s*\{", text, re.M)
    assert m, name + " not found"
    i, depth = m.end(), 1
    while depth:
        c = text[i]
        depth += (c == "{") - (c == "}")
        i += 1
    return text[m.end():i - 1]


def _groups(body, label=r"(\w+)", target=r"return\s+([^;]+);"):
    """{case label: what its group returns/assigns}, groups ending at `target`"""
    out, pending = {}, []
    for m in re.finditer(r"case\s+" + label + r"\s*:|" + target, body):
        if m.group(1) is not None:
            pending.append(m.group(1))
        else:
            for name in pending:
                out[name] = re.sub(r"\s+", " ", m.group(2).strip())
            pending = []
    return out


_GL = {}


def _gl():
    """{GL name: value} from the fork's own GL/gl.h + GL/glext.h"""
    if not _GL:
        inc = _repo() / "include" / "GL"
        for h in ("gl.h", "glext.h"):
            for m in re.finditer(r"^#define\s+(GL_\w+)\s+(0x[0-9A-Fa-f]+|\d+)\b",
                                 (inc / h).read_text(encoding="latin-1"), re.M):
                v = int(m.group(2), 0)
                assert _GL.get(m.group(1), v) == v, m.group(1)
                _GL[m.group(1)] = v
    return _GL


def _value(name):
    return int(name) if name.isdigit() else _gl()[name]


def _header():
    return _strip_comments(_src("fxtexcomp.h"))


def _hdr_value(fxtc_name):
    m = re.search(r"^#define\s+" + fxtc_name + r"\s+(0x[0-9A-Fa-f]+)u", _header(), re.M)
    assert m, fxtc_name
    return int(m.group(1), 16)


def _native():
    return NATIVE_TEST.read_text()


def _native_formats():
    return [(n, int(v, 0)) for n, v in
            re.findall(r'\{\s*"(\w+)",\s*(0x[0-9A-Fa-f]+|\d+)u\s*\}', _native())]


def test_the_native_test_pins_the_true_header_byte_for_byte():
    assert (_glide_dir() / "fxtexcomp.h").read_bytes() == PIN.read_bytes(), \
        "fork fxtexcomp.h differs from tests/native/fxtexcomp_pin.h - copy the fork's over the pin"


def test_every_enum_in_the_header_is_the_gl_headers_value():
    defs = re.findall(r"^#define\s+FXTC_(GL_\w+)\s+(0x[0-9A-Fa-f]+)u", _header(), re.M)
    assert len(defs) == 32, defs     # 18 up to 0.1.91, + 14 sized plain formats (0.1.92)
    for name, v in defs:
        assert _gl()[name] == int(v, 16), name


def test_the_native_format_table_is_every_case_of_choose_texture_format():
    """the native test walks FORMATS[]: it must be fxDDChooseTextureFormat's
    whole case list, each with its GL value"""
    table = _native_formats()
    names = {n for n, _ in table}
    for n, v in table:
        assert _value(n) == v, (n, hex(v))
    choose = _function(_strip_comments(_src("fxddtex.c")), "fxDDChooseTextureFormat")
    cases = set(re.findall(r"case\s+(\w+)\s*:", choose))
    assert len(cases) > 60, cases
    assert cases == names, (sorted(cases - names), sorted(names - cases))


def test_the_specific_list_is_mesas_is_compressed_format():
    teximage = _strip_comments((_repo() / "src/mesa/main/teximage.c").read_text(encoding="latin-1"))
    mesa = _groups(_function(teximage, "is_compressed_format"))
    mesa_true = {n for n, r in mesa.items() if r == "GL_TRUE"}
    assert mesa_true == SPECIFIC, mesa_true
    hdr = _groups(_function(_header(), "fxtc_specific"), label=r"FXTC_(\w+)")
    assert {n for n, r in hdr.items() if r == "1"} == SPECIFIC, hdr
    # and the native test's literal copy (its 0.1.86 reference reads it)
    copy = _function(_native(), "mesa_is_compressed_format")
    vals = {int(v, 16) for v in re.findall(r"case\s+(0x[0-9A-Fa-f]+)u\s*:", copy)}
    assert vals == {_gl()[n] for n in SPECIFIC}
    for v, n in re.findall(r"case\s+(0x[0-9A-Fa-f]+)u\s*:\s*/\*\s*(GL_\w+)", copy):
        assert _gl()[n] == int(v, 16), n


def test_the_base_formats_are_mesas():
    teximage = _strip_comments((_repo() / "src/mesa/main/teximage.c").read_text(encoding="latin-1"))
    mesa = _groups(_function(teximage, "_mesa_base_tex_format"))
    hdr = _groups(_function(_header(), "fxtc_base"), label=r"FXTC_(\w+)")
    hdr = {n: r.replace("FXTC_", "") for n, r in hdr.items() if r != "0"}
    assert set(hdr) == SPECIFIC | {"GL_COMPRESSED_RGB", "GL_COMPRESSED_RGBA"}, sorted(hdr)
    for n, base in hdr.items():
        assert mesa[n] == base, (n, mesa[n], base)
    native = _function(_native(), "base_of")
    for group, base in re.findall(r"((?:case\s+0x[0-9A-Fa-f]+u\s*:\s*)+)return\s+(0x[0-9A-Fa-f]+)u;", native):
        for v in re.findall(r"0x[0-9A-Fa-f]+", group):
            name = next(n for n in hdr if _gl()[n] == int(v, 16))
            assert _gl()[hdr[name]] == int(base, 16), name


def test_the_generic_list_is_mesas_arb_texture_compression_formats():
    """fxtc_generic() - the requests counted nofxt1 when FXT1 cannot take
    them - is exactly the generic list Mesa accepts under
    ARB_texture_compression, and so is the native test's generic6()"""
    teximage = _strip_comments((_repo() / "src/mesa/main/teximage.c").read_text(encoding="latin-1"))
    base = _function(teximage, "_mesa_base_tex_format")
    block = re.search(r"if \(ctx->Extensions\.ARB_texture_compression\) \{\s*switch \(internalFormat\) \{"
                      r"(.*?)default:", base, re.S)
    assert block, "Mesa's ARB_texture_compression block not found"
    mesa = set(re.findall(r"case\s+(GL_\w+)\s*:", block.group(1)))
    assert mesa == {"GL_COMPRESSED_ALPHA", "GL_COMPRESSED_LUMINANCE", "GL_COMPRESSED_LUMINANCE_ALPHA",
                    "GL_COMPRESSED_INTENSITY", "GL_COMPRESSED_RGB", "GL_COMPRESSED_RGBA"}, mesa
    hdr = _groups(_function(_header(), "fxtc_generic"), label=r"FXTC_(\w+)")
    assert {n for n, r in hdr.items() if r == "1"} == mesa, hdr
    native = _function(_native(), "generic6")
    vals = {int(v, 16) for v in re.findall(r"case\s+(0x[0-9A-Fa-f]+)u\s*:", native)}
    assert vals == {_gl()[n] for n in mesa}
    for v, n in re.findall(r"case\s+(0x[0-9A-Fa-f]+)u\s*:\s*/\*\s*(GL_\w+)", native):
        assert _gl()[n] == int(v, 16), n


def test_game_mode_reference_is_what_64f9764_did():
    """the native test proves game mode == ref_0186_teximage() for every
    format value; this proves ref_0186_teximage() is the 0.1.86 source"""
    r = subprocess.run(["git", "-C", str(_repo()), "show",
                        BASELINE + ":src/mesa/drivers/glide/fxddtex.c"],
                       capture_output=True, text=True, encoding="latin-1")
    if r.returncode != 0:
        pytest.skip(f"{_repo()} has no commit {BASELINE}: the native test's 0.1.86 reference "
                    "is NOT checked against the old source")
    old = _function(_strip_comments(r.stdout), "fxDDTexImage2D")
    hack = re.search(r"#if FX_COMPRESS_S3TC_AS_FXT1_HACK(.*?)#endif", old, re.S).group(1)
    assert "if (texImage->IsCompressed) {" in hack and "texImage->IntFormat = internalFormat;" in hack
    old_hack = _groups(hack, target=r"internalFormat\s*=\s*(\w+);")
    napalm = re.search(r"#if FX_TC_NAPALM(.*?)#endif", old, re.S).group(1)
    assert "if (fxMesa->type >= GR_SSTTYPE_Voodoo4) {" in napalm
    old_napalm = dict(re.findall(r"internalFormat == (\w+)\) \{\s*texNapalm = (\w+);", napalm))
    assert re.search(r"texImage->IntFormat = internalFormat = texNapalm;\s*"
                     r"texImage->IsCompressed = GL_TRUE;", napalm)
    want_hack = {_gl()[n]: _gl()[t] for n, t in old_hack.items()}
    want_napalm = {_gl()[n]: _gl()[t] for n, t in old_napalm.items()}
    assert len(want_hack) == 8 and len(want_napalm) == 2

    ref = _function(_native(), "ref_0186_teximage")
    got_hack = {int(n, 16): int(t, 16) for n, t in
                _groups(ref, label=r"(0x[0-9A-Fa-f]+)u",
                        target=r"internalFormat\s*=\s*(0x[0-9A-Fa-f]+)u;").items()}
    got_napalm = {int(n, 16): int(t, 16) for n, t in
                  re.findall(r"internalFormat == (0x[0-9A-Fa-f]+)u\)\s*(?:/\*.*?\*/)?\s*"
                             r"texNapalm = (0x[0-9A-Fa-f]+)u;", ref)}
    assert got_hack == want_hack
    assert got_napalm == want_napalm
    # the gates around them: the hack only for what Mesa marked compressed,
    # the napalm block only on a Voodoo4/5
    assert re.search(r"if \(s3tc_as_fxt1_hack\) \{\s*/\*.*?\*/\s*if \(IsCompressed\) \{", ref)
    assert re.search(r"if \(fx_tc_napalm\) \{\s*/\*.*?\*/\s*if \(voodoo4\) \{", ref)
    # the blocks are gone from today's function (the decision replaced them)
    now = _function(_strip_comments(_src("fxddtex.c")), "fxDDTexImage2D")
    assert "#if FX_COMPRESS_S3TC_AS_FXT1_HACK" not in now and "texNapalm" not in now


def test_the_call_site_decides_before_the_format_choice_and_the_allocation():
    tex = _strip_comments(_src("fxddtex.c"))
    img = _function(tex, "fxDDTexImage2D")
    assert re.search(r"const int tcNapalm = \(fxMesa->type >= GR_SSTTYPE_Voodoo4 && target == GL_TEXTURE_2D\);\s*"
                     r"const struct gl_texture_format \*fxtcPlain = NULL;\s*"
                     r"fxtc_lvl fxtcLv;\s*"
                     r"const fxtc_lvl \*fxtcForce = \(fxtc_mode_cur == FXTC_FORCE && "
                     r"fxMesa->type >= GR_SSTTYPE_Voodoo4\)\s*"
                     r"\? fxtc_force_inputs\(ctx, texObj, level, internalFormat, format, type, mml,\s*"
                     r"fxtcWas, fxtcOldW, fxtcOldH, &fxtcLv, &fxtcPlain\)\s*: NULL;\s*"
                     r"const fxtc_store tc = fxtc_teximage\(fxtc_mode_cur, \(unsigned int\) internalFormat,\s*"
                     r"FX_COMPRESS_S3TC_AS_FXT1_HACK, tcNapalm, fxtcForce\);\s*"
                     r"if \(fxtcForce\)\s*fxtc_force_apply\(ctx, texObj, level, mml, &tc, fxtcForce, fxtcWas, "
                     r"internalFormat,\s*format, type, fxtcPlain\);\s*"
                     r"if \(tc\.format != \(unsigned int\) internalFormat\)\s*"
                     r"texImage->IntFormat = internalFormat = \(GLint\) tc\.format;\s*"
                     r"texImage->IsCompressed = tc\.compressed \? GL_TRUE : GL_FALSE;\s*"
                     r"if \(!tc\.compressed\)\s*texImage->CompressedSize = 0;", img), \
        "the decision must set IntFormat, the local internalFormat, IsCompressed and CompressedSize"
    order = [img.index("mml->height = height * mml->hScale;"),
             img.index("fxtc_teximage("),
             img.index("(*ctx->Driver.ChooseTextureFormat)(ctx,"),
             img.index("if (texImage->IsCompressed) {"),
             img.index("_mesa_TexImage2D(target, ++level, internalFormat,")]
    assert order == sorted(order), order
    # the format choice gets the decided format, and so does the allocation's size math
    assert re.search(r"\(\*ctx->Driver\.ChooseTextureFormat\)\(ctx,\s*internalFormat, format, type\);", img)
    assert re.search(r"_mesa_compressed_texture_size\(ctx,\s*mml->width,\s*mml->height,\s*1,\s*"
                     r"internalFormat\);", img)
    # one decision, in one place
    glide = _glide_dir()
    for path in sorted(glide.glob("*.[ch]")):
        if path.name == "fxtexcomp.h":
            continue
        n = len(re.findall(r"\bfxtc_teximage\s*\(", _strip_comments(path.read_text(encoding="latin-1"))))
        assert n == (1 if path.name == "fxddtex.c" else 0), (path.name, n)
    # 1D goes through the 2D path, so through the decision - with its own
    # target, GL_TEXTURE_1D, which tcNapalm excludes (FXT1 is 2D; Mesa refuses
    # a SPECIFIC compressed format for 1D before the driver runs), so a 1D
    # level is never stored compressed
    assert re.search(r"fxDDTexImage2D\(ctx, target, level,\s*internalFormat, width, 1, border,",
                     _function(tex, "fxDDTexImage1D"))


def test_the_build_constants_the_default_relies_on():
    """game mode stores S3TC/DXTn as FXT1 because the hack is 1. FX_TC_NAPALM,
    the macro that hid the generic GL_COMPRESSED_RGB[A] path from every build
    up to 0.1.90, is gone from the code (0.1.91): its board test is made
    at run time - so no build can switch the generic path off (or on) again by
    a define, and none defines it"""
    assert re.search(r"^#define FX_COMPRESS_S3TC_AS_FXT1_HACK 1\b", _src("fxdrv.h"), re.M)
    for path in sorted(_glide_dir().glob("*.[ch]")):
        code = _strip_comments(path.read_text(encoding="latin-1"))
        assert not re.search(r"\bFX_TC_NAPALM\b", code), path.name
    repo = _repo()
    files = [p for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts and
             (p.suffix in (".c", ".h") or p.name.lower().startswith("makefile"))]
    for p in files:
        t = p.read_text(encoding="latin-1", errors="replace")
        assert not re.search(r"#\s*define\s+FX_TC_NAPALM\b|-DFX_TC_NAPALM\b", t), p


def test_precompressed_uploads_and_the_format_choice_are_untouched():
    tex = _strip_comments(_src("fxddtex.c"))
    for fn in ("fxDDCompressedTexSubImage2D", "fxDDChooseTextureFormat", "fxDDTexSubImage2D"):
        assert "fxtc_" not in _function(tex, fn), fn
    # glCompressedTexImage2D stores its data as it arrives in every mode; its
    # 0.1.92 lines run only under force: the level is no longer forced, its
    # write is timed ([0.1.92 review]: a specification is a write) and the
    # texture's other forced levels go back (a texture is never left mixed)
    comp = _function(tex, "fxDDCompressedTexImage2D")
    m = re.search(r"if \(fxtc_mode_cur == FXTC_FORCE\) \{\s*mml->fxtcForced = GL_FALSE;\s*"
                  r"mml->fxtcWriteSwap = rgl_swaps;\s*"
                  r"fxtc_unforce_object\(ctx, texObj, level, GL_FALSE, 0, \"[^\"]+\"\);\s*\}", comp)
    assert m, "the force-only block of fxDDCompressedTexImage2D moved or grew"
    assert "fxtc" not in comp[:m.start()] + comp[m.end():], "fxtc_ outside the force-only block"
    choose = _function(tex, "fxDDChooseTextureFormat")
    # glCompressedTexImage2D still gets a compressed texel format for each
    for pat in (r"case GL_COMPRESSED_RGB_S3TC_DXT1_EXT:\s*case GL_RGB_S3TC:\s*case GL_RGB4_S3TC:\s*"
                r"return &_mesa_texformat_rgb_dxt1;",
                r"case GL_COMPRESSED_RGBA_S3TC_DXT1_EXT:\s*return &_mesa_texformat_rgba_dxt1;",
                r"case GL_COMPRESSED_RGBA_S3TC_DXT3_EXT:\s*case GL_RGBA_S3TC:\s*case GL_RGBA4_S3TC:\s*"
                r"return &_mesa_texformat_rgba_dxt3;",
                r"case GL_COMPRESSED_RGBA_S3TC_DXT5_EXT:\s*return &_mesa_texformat_rgba_dxt5;",
                r"case GL_COMPRESSED_RGB_FXT1_3DFX:\s*return &_mesa_texformat_rgb_fxt1;",
                r"case GL_COMPRESSED_RGBA_FXT1_3DFX:\s*return &_mesa_texformat_rgba_fxt1;"):
        assert re.search(pat, choose), pat
    assert re.search(r"texImage->TexFormat = \(\*ctx->Driver\.ChooseTextureFormat\)\(ctx,\s*"
                     r"internalFormat, -1, -1\);", _function(tex, "fxDDCompressedTexImage2D"))


def test_off_hands_the_format_choice_a_plain_rgb_or_rgba():
    """"off" stores a specific format as GL_RGB / GL_RGBA and a generic one
    under its own name; a generic one FXT1 has no form for is stored as asked
    in either mode (nofxt1): the choice for all of those must be the
    uncompressed one a plain request gets"""
    choose = _function(_strip_comments(_src("fxddtex.c")), "fxDDChooseTextureFormat")
    assert re.search(r"case GL_COMPRESSED_RGB:\s*case 3:\s*case GL_RGB:", choose), \
        "GL_COMPRESSED_RGB must fall through to GL_RGB"
    assert re.search(r"case GL_COMPRESSED_RGBA:\s*case 4:\s*case GL_RGBA:", choose), \
        "GL_COMPRESSED_RGBA must fall through to GL_RGBA"
    for start, end in (("case GL_RGB:", "case GL_RGBA2:"), ("case GL_RGBA:", "case GL_INTENSITY:")):
        seg = choose[choose.index(start):choose.index(end)]
        rets = re.findall(r"return\s+([^;]+);", seg)
        assert rets and all("dxt" not in x and "fxt1" not in x for x in rets), (start, rets)
    groups = _groups(choose)
    for name, plain in (("GL_COMPRESSED_ALPHA", "&_mesa_texformat_a8"),
                        ("GL_COMPRESSED_LUMINANCE", "&_mesa_texformat_l8"),
                        ("GL_COMPRESSED_LUMINANCE_ALPHA", "&_mesa_texformat_al88"),
                        ("GL_COMPRESSED_INTENSITY", "&_mesa_texformat_i8")):
        assert groups.get(name) == plain, (name, groups.get(name))


def test_the_extensions_stay_advertised_whatever_the_switch():
    dd = _strip_comments(_src("fxdd.c"))
    assert re.search(r"if \(fxMesa->type >= GR_SSTTYPE_Voodoo4\) \{\s*"
                     r'_mesa_enable_extension\(ctx, "GL_ARB_texture_compression"\);\s*'
                     r'_mesa_enable_extension\(ctx, "GL_3DFX_texture_compression_FXT1"\);\s*'
                     r'_mesa_enable_extension\(ctx, "GL_EXT_texture_compression_s3tc"\);\s*'
                     r'_mesa_enable_extension\(ctx, "GL_S3_s3tc"\);', dd)
    assert "fxtc_" not in dd


def test_generic_compression_is_honoured_exactly_where_it_is_advertised():
    """GL_ARB_texture_compression is advertised on a Voodoo4/5 (fxdd.c); the
    call site honours its generic RGB/RGBA formats with the SAME board test -
    0.1.89 and 0.1.90 advertised them and stored them uncompressed"""
    dd = _strip_comments(_src("fxdd.c"))
    ext = re.search(r"if \((fxMesa->type >= GR_SSTTYPE_Voodoo4)\) \{\s*"
                    r'_mesa_enable_extension\(ctx, "GL_ARB_texture_compression"\);', dd)
    assert ext, "the extension block moved"
    img = _function(_strip_comments(_src("fxddtex.c")), "fxDDTexImage2D")
    site = re.search(r"const int tcNapalm = \((.*?) && target == GL_TEXTURE_2D\);", img)
    assert site and site.group(1) == ext.group(1), (site and site.group(1), ext.group(1))
    # and nothing else in the driver decides it
    assert img.count("tcNapalm") == 2, img.count("tcNapalm")


def test_read_once_from_the_environment_and_nobody_else_reads_it():
    setup = _strip_comments(_src("fxsetup.c"))
    assert re.search(r"^int fxtc_mode_cur = -1;", setup, re.M)
    reset = _function(setup, "fxSetupShadowReset")
    assert re.search(r"if \(fxst_on < 0\) \{[^}]*"
                     r'fxtc_mode_cur = fxtc_mode\(getenv\("RETROGL_TEXCOMPRESS"\), &fxtc_known\);[^}]*\}',
                     reset), reset
    # the 3dfx Control Panel's checker of an environment row finds the read
    assert re.search(ENV_READ.format("RETROGL_TEXCOMPRESS"), setup)
    for path in sorted(_glide_dir().glob("*.[ch]")):
        body = _strip_comments(path.read_text(encoding="latin-1"))
        n = body.count('"RETROGL_TEXCOMPRESS"')
        m = len(re.findall(r"\bfxtc_mode\s*\(", body))
        assert n == (1 if path.name == "fxsetup.c" else 0), (path.name, n)
        if path.name != "fxtexcomp.h":
            assert m == (1 if path.name == "fxsetup.c" else 0), (path.name, m)


def test_the_log_says_which_mode_ran_and_what_it_did():
    api = _strip_comments(_src("fxapi.c"))
    create = _function(api, "fxMesaCreateContext")
    at = create.index('"texcompress: RETROGL_TEXCOMPRESS=%s%s')
    assert create.index("fxSetupShadowReset();") < at
    assert "fxtc_known ?" in create, "an unrecognised value must be named in the log"
    # below a Voodoo4 nothing is advertised: the line says n/a, not a mode
    line = create[at:create.index('the default applies]");', at)]   # the call ends there
    assert re.search(r'fxMesa->type < GR_SSTTYPE_Voodoo4\s*\?\s*"n/a - ', line), line
    assert line.index("n/a - ") < line.index('"off - ') < line.index('"force - ') < \
        line.index('"game - '), line
    assert re.search(r'fxtc_mode_cur == FXTC_FORCE\s*\?\s*"force - ', line), line
    assert "GL_COMPRESSED_RGB[A]" in line and "generic alpha/luminance/intensity stay" in line, \
        "game mode's line must name the generic formats it stores, and the ones it does not"
    assert "back to uncompressed" in line, "force's line must say what an in-place update does"
    assert "[the variable holds none of 0/off/1/game/force: the default applies]" in create
    destroy = _function(api, "fxMesaDestroyContext")
    # the other modes' totals line is 0.1.91's, under 0.1.91's condition
    assert re.search(r"\}\s*else if \(fxtc_stored \|\| fxtc_kept \|\| fxtc_nofxt1\)\s*"
                     r"rgl_log\(\"texcompress totals: RETROGL_TEXCOMPRESS=%s: %lu glTexImage level\(s\) stored \"",
                     destroy)
    tot = destroy[destroy.index('"texcompress totals: RETROGL_TEXCOMPRESS=%s:'):]
    assert re.search(r"fxtc_mode_cur == FXTC_OFF \? \"off\" : \"game\", fxtc_stored, fxtc_kept, fxtc_nofxt1\);",
                     tot[:tot.index(";") + 1]), tot[:600]
    # force's line counts forced, kept (by reason) and converted back
    ft = destroy[destroy.index("if (fxtc_mode_cur == FXTC_FORCE) {"):destroy.index('"texcompress totals: RETROGL_TEXCOMPRESS=%s:')]
    assert '"texcompress totals: RETROGL_TEXCOMPRESS=force: %lu plain RGB/RGBA' in ft
    for var in ("fxtc_forced", "fxtc_fkept[FXTC_WHY_INPLACE]", "fxtc_fkept[FXTC_WHY_COPY]",
                "fxtc_fkept[FXTC_WHY_RESPEC]", "fxtc_fkept[FXTC_WHY_MIXED]", "fxtc_fkept[FXTC_WHY_TARGET]",
                "fxtc_fkept[FXTC_WHY_SIZE]", "fxtc_unforced", "fxtc_unforced_tex", "fxtc_unforce_fail",
                "fxtc_stored", "fxtc_nofxt1", "fxtc_reforced", "FXTC_QUICK_SWAPS"):
        assert var in ft, var
    # [review] the context line names the window - the header's own number
    window = int(re.search(r"#define FXTC_QUICK_SWAPS (\d+)ul", _header()).group(1))
    assert f" one specified anew more than {window} swaps after its" in line, line
    tex = _function(_strip_comments(_src("fxddtex.c")), "fxDDTexImage2D")
    # a forced level is counted as forced, never as a compressed request stored
    assert re.search(r"if \(tc\.kept\)\s*fxtc_kept\+\+;\s*else if \(tc\.forced\)\s*fxtc_forced\+\+;"
                     r"\s*else if \(tc\.compressed\)\s*fxtc_stored\+\+;"
                     r"\s*else if \(tc\.nofxt1\)\s*fxtc_nofxt1\+\+;", tex)
    # the counters exist once, as the header's comments say
    setup = _strip_comments(_src("fxsetup.c"))
    for var in ("fxtc_stored", "fxtc_kept", "fxtc_nofxt1", "fxtc_forced", "fxtc_unforced",
                "fxtc_unforced_tex", "fxtc_unforce_fail", "fxtc_reforced"):
        assert len(re.findall(r"^unsigned long " + var + r";", setup, re.M)) == 1, var
    assert len(re.findall(r"^unsigned long fxtc_fkept\[FXTC_WHY_N\];", setup, re.M)) == 1


# ---- 0.1.92: "force" ---------------------------------------------------------

def _drop_src_shortcuts(body):
    """fxDDChooseTextureFormat with its `if ( srcFormat ...` shortcuts taken
    out (brace-matched): what it answers for a source in GL_RGBA /
    GL_UNSIGNED_BYTE"""
    out, i = [], 0
    while True:
        m = re.search(r"if\s*\(\s*srcFormat\b", body[i:])
        if not m:
            out.append(body[i:])
            return "".join(out)
        start = i + m.start()
        out.append(body[i:start])
        depth = 1                       # the condition's own parentheses
        k = body.index("(", start) + 1
        while depth:
            depth += (body[k] == "(") - (body[k] == ")")
            k += 1
        rest = body[k:].lstrip()
        k += len(body[k:]) - len(rest)
        if rest.startswith("{"):
            depth, k = 1, k + 1
            while depth:
                depth += (body[k] == "{") - (body[k] == "}")
                k += 1
        else:
            k = body.index(";", k) + 1
        i = k


_T_NAMES = {"T_ARGB8888": "argb8888", "T_RGB565": "rgb565", "T_ARGB4444": "argb4444",
            "T_ARGB1555": "argb1555", "T_I8": "i8", "T_L8": "l8", "T_A8": "a8", "T_CI8": "ci8",
            "T_AL88": "al88", "T_RGB_DXT1": "rgb_dxt1", "T_RGBA_DXT1": "rgba_dxt1",
            "T_RGBA_DXT3": "rgba_dxt3", "T_RGBA_DXT5": "rgba_dxt5", "T_RGB_FXT1": "rgb_fxt1",
            "T_RGBA_FXT1": "rgba_fxt1"}


def test_the_0191_decision_is_kept_intact_as_fxtc_compressed():
    """fxtc_compressed() - what fxtc_teximage() answers in every mode but
    force, and with no force input - is 0.1.91's fxtc_teximage() body (fork
    841ae17) statement for statement; the only new lines zero the force fields"""
    r = subprocess.run(["git", "-C", str(_repo()), "show", BASELINE_0191 + ":src/mesa/drivers/glide/fxtexcomp.h"],
                       capture_output=True, text=True, encoding="latin-1")
    if r.returncode != 0:
        pytest.skip(f"{_repo()} has no commit {BASELINE_0191}: the 0.1.91 decision is NOT compared")
    old = _function(_strip_comments(r.stdout), "fxtc_teximage")
    new = _function(_header(), "fxtc_compressed")
    new = re.sub(r"\n\s*s\.(forced|fkept|why|unforce|mark|expire|again) = 0;", "", new)
    norm = lambda t: re.sub(r"\s+", " ", t).strip()
    assert norm(new) == norm(old), (norm(old), norm(new))
    # and fxtc_teximage() returns it untouched outside force
    dec = _function(_header(), "fxtc_teximage")
    assert re.search(r"fxtc_store s = fxtc_compressed\(mode, f, s3tc_as_fxt1, tc_napalm\);", dec)
    first = dec.index("if (mode != FXTC_FORCE || !lv)\n      return s;")
    assert "s." not in dec[:first].split("fxtc_compressed(", 1)[1].split(";", 1)[1], \
        "nothing touches the answer before the force-mode return"


def test_the_native_texel_format_model_is_choose_texture_format():
    """the completeness model in the native test (choose_0191) gives, for every
    format, fxDDChooseTextureFormat's answer on a Voodoo4/5 (allow32bpt) for a
    GL_RGBA / GL_UNSIGNED_BYTE source"""
    choose = _drop_src_shortcuts(_function(_strip_comments(_src("fxddtex.c")), "fxDDChooseTextureFormat"))
    want = {}
    for name, ret in _groups(choose).items():
        ret = re.sub(r"\(allow32bpt\)\s*\?\s*(&\w+)\s*:\s*&\w+", r"\1", ret)   # 32-bit textures
        m = re.fullmatch(r"&_mesa_texformat_(\w+)", ret)
        assert m, (name, ret)
        want[_value(name)] = m.group(1)
    model = _function(_native(), "choose_0191")
    got = {}
    for group, t in re.findall(r"((?:case\s+(?:0x[0-9A-Fa-f]+|\d+)u\s*:\s*)+)(?:/\*.*?\*/\s*)?"
                               r"return\s+(T_\w+);", model, re.S):
        for v in re.findall(r"case\s+(0x[0-9A-Fa-f]+|\d+)u", group):
            got[int(v, 0)] = _T_NAMES[t]
    assert got == want, sorted(set(got.items()) ^ set(want.items()))


def test_the_plain_formats_are_mesas_rgb_and_rgba_groups():
    """fxtc_plain_base() - the requests "force" may store as FXT1 - and the
    native test's copy are exactly the GL_RGB and GL_RGBA groups of the
    unconditional switch in Mesa's _mesa_base_tex_format() (3 and 4 included):
    no alpha, luminance, intensity, colour-index, depth or compressed format"""
    teximage = _strip_comments((_repo() / "src/mesa/main/teximage.c").read_text(encoding="latin-1"))
    base = _function(teximage, "_mesa_base_tex_format")
    first = base[:base.index("default:")]
    groups = _groups(first)
    mesa = {n: r for n, r in groups.items() if r in ("GL_RGB", "GL_RGBA")}
    assert len(mesa) == 18, mesa
    hdr = _groups(_function(_header(), "fxtc_plain_base"), label=r"(FXTC_\w+|\d+u)")
    hdr = {re.sub(r"^FXTC_", "", n).rstrip("u") if n[0] != "F" else n[5:]: r.replace("FXTC_", "")
           for n, r in hdr.items() if r != "0"}
    assert hdr == mesa, (hdr, mesa)
    native = _function(_native(), "plain_rgb_rgba")
    got = {}
    for group, b in re.findall(r"((?:case\s+(?:0x[0-9A-Fa-f]+|\d+)u\s*:\s*(?:/\*.*?\*/\s*)?)+)"
                               r"return\s+(0x[0-9A-Fa-f]+)u;", native, re.S):
        for v in re.findall(r"case\s+(0x[0-9A-Fa-f]+|\d+)u", group):
            got[int(v, 0)] = int(b, 16)
    assert got == {_value(n): _gl()[r] for n, r in mesa.items()}, got
    for v, n in re.findall(r"case\s+(0x[0-9A-Fa-f]+)u\s*:\s*/\*\s*(GL_\w+)", native):
        assert _gl()[n] == int(v, 16), n


def test_the_fxt1_codec_facts_the_design_rests_on():
    """what makes an in-place update of an FXT1 level wrong in Mesa 6.2, and
    the decoder addressing fxtc_fxt1_row_width() corrects (the native test's
    mesa_fxt1_block() is a literal copy)"""
    fxt1 = _strip_comments((_repo() / "src/mesa/main/texcompress_fxt1.c").read_text(encoding="latin-1"))
    for fn in ("texstore_rgb_fxt1", "texstore_rgba_fxt1"):
        body = _function(fxt1, fn)
        # whole 8x4 blocks from the sub-image's own origin; the check that would
        # catch a misaligned one is an ASSERT, compiled out of this build
        assert "ASSERT(dstXoffset % 8 == 0);" in body and "ASSERT(dstYoffset % 4 == 0);" in body, fn
        assert "_mesa_compressed_image_address(dstXoffset, dstYoffset, 0," in body, fn
    # Mesa's ASSERT is nothing unless DEBUG (or a SNAP CHECKED build) - and
    # this build defines neither
    glh = (_repo() / "src/mesa/main/glheader.h").read_text(encoding="latin-1")
    assert re.search(r"#elif defined\(DEBUG\)\s*\n#\s*define ASSERT\(X\)\s+assert\(X\)\s*\n#else\s*\n"
                     r"#\s*define ASSERT\(X\)\s*\n#endif", glh), "Mesa's ASSERT is DEBUG-only"
    for mk in (_repo() / "Makefile.mgw", _repo() / "src/mesa/Makefile.mgw"):
        t = mk.read_text(encoding="latin-1")
        assert not re.search(r"-DDEBUG\b|-DCHECKED\b|-DBUILD_FOR_SNAP\b", t), mk
    assert re.search(r"CFLAGS \+= -O2 .*-DNDEBUG", (_repo() / "Makefile.mgw").read_text(encoding="latin-1"))
    dec = _function(fxt1, "fxt1_decode_1")
    assert re.search(r"\(\(j / 4\) \* \(width / 8\) \+ \(i / 8\)\) \* 16;", dec)
    native = _function(_native(), "mesa_fxt1_block")
    assert re.search(r"return \(\(j / 4\) \* \(width / 8\) \+ \(i / 8\)\);", native)
    enc = _function(fxt1, "fxt1_encode")
    assert re.search(r"if \(width < 8 \|\| height < 4\) \{", enc), "the encoder pads a level smaller than a block"
    assert re.search(r"for \(x = 0; x < width; x \+= 8\)", enc)


def test_mesa_refuses_an_unaligned_update_of_a_compressed_level_before_the_driver():
    """the reason the wrappers act BEFORE Mesa: subtexture_error_check and
    copytexsubimage_error_check refuse an update of a compressed level whose
    offsets are not multiples of 4, and both run before Driver.TexSubImage2D /
    Driver.CopyTexSubImage2D"""
    teximage = _strip_comments((_repo() / "src/mesa/main/teximage.c").read_text(encoding="latin-1"))
    chk = _function(teximage, "subtexture_error_check")
    assert re.search(r"if \(destTex->IsCompressed\) \{.*?if \(\(xoffset & 3\) \|\| \(yoffset & 3\)\)", chk, re.S)
    cchk = _function(teximage, "copytexsubimage_error_check")
    assert re.search(r"if \(teximage->IsCompressed\) \{.*?if \(\(xoffset & 3\) \|\| \(yoffset & 3\)\)", cchk, re.S)
    sub = _function(teximage, "_mesa_TexSubImage2D")
    assert sub.index("subtexture_error_check(") < sub.index("(*ctx->Driver.TexSubImage2D)(")
    csub = _function(teximage, "_mesa_CopyTexSubImage2D")
    assert csub.index("copytexsubimage_error_check(") < csub.index("(*ctx->Driver.CopyTexSubImage2D)(")


def test_the_dispatch_the_wrappers_sit_in_is_what_every_caller_goes_through():
    """the wrappers replace three entries of ctx->Exec: the table Mesa makes
    current (context.c), display-list execution calls (dlist.c), and Mesa
    fills with its own functions (state.c); a glCopyTexImage2D reaches the
    driver's TexImage2D through swrast"""
    main = _repo() / "src/mesa/main"
    ctxc = _strip_comments((main / "context.c").read_text(encoding="latin-1"))
    assert "ctx->CurrentDispatch = ctx->Exec;" in ctxc
    assert "_glapi_set_dispatch(newCtx->CurrentDispatch);" in ctxc
    state = _strip_comments((main / "state.c").read_text(encoding="latin-1"))
    for fn in ("TexSubImage2D", "CopyTexSubImage2D", "CopyTexImage2D"):
        assert f"exec->{fn} = _mesa_{fn};" in state, fn
    dl = _strip_comments((main / "dlist.c").read_text(encoding="latin-1"))
    for fn in ("TexSubImage2D", "CopyTexSubImage2D", "CopyTexImage2D"):
        assert f"(*ctx->Exec->{fn})(" in dl, fn
    sw = _strip_comments((_repo() / "src/mesa/swrast/s_texstore.c").read_text(encoding="latin-1"))
    assert "(*ctx->Driver.TexImage2D)(ctx, target, level, internalFormat," in \
        _function(sw, "_swrast_copy_teximage2d")
    assert "(*ctx->Driver.TexSubImage2D)(ctx, target, level," in _function(sw, "_swrast_copy_texsubimage2d")
    drv = _strip_comments((_repo() / "src/mesa/drivers/common/driverfuncs.c").read_text(encoding="latin-1"))
    assert "driver->CopyTexImage2D = _swrast_copy_teximage2d;" in drv
    assert "driver->CopyTexSubImage2D = _swrast_copy_texsubimage2d;" in drv
    # completeness compares texel formats level against base level - why a
    # texture is forced whole or not at all
    tobj = _strip_comments((main / "texobj.c").read_text(encoding="latin-1"))
    assert "if (t->Image[0][i]->TexFormat != t->Image[0][baseLevel]->TexFormat) {" in tobj


_C_KEYWORDS = {"if", "for", "while", "switch", "return", "sizeof", "do", "else"}


def _defs(code):
    """[(name, body_start, body_end)] of every function definition in C text:
    a name at the start of a line (Mesa's style - the return type on the line
    before, or before it on the same line), its parameter list, then `{`"""
    out = []
    for m in re.finditer(r"^(?:[A-Za-z_][\w \*]*?[ \*])?([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*\{", code, re.M):
        if m.group(1) in _C_KEYWORDS:
            continue
        i, depth = m.end(), 1
        while depth:
            depth += (code[i] == "{") - (code[i] == "}")
            i += 1
        out.append((m.group(1), m.end(), i - 1))
    return out


def _calls(name):
    """{file: sorted [the function each use of `name` - a call or a pointer to
    it - sits in]} over the driver's .c files, its own definition excluded"""
    out = {}
    for path in sorted(_glide_dir().glob("*.c")):
        code = _strip_comments(path.read_text(encoding="latin-1"))
        defs = _defs(code)
        for m in re.finditer(r"\b" + re.escape(name) + r"\b", code):
            owner = [d for d in defs if d[1] <= m.start() < d[2]]
            if not owner:
                continue                # the definition's own name, a prototype, a declaration
            out.setdefault(path.name, []).append(owner[-1][0])
    return {k: sorted(v) for k, v in out.items()}


def test_with_the_switch_unset_no_force_code_runs_and_the_dispatch_is_mesas():
    """every way into the force machinery is guarded by fxtc_mode_cur ==
    FXTC_FORCE (and, where a board is opened, a Voodoo4/5): with the switch
    unset - or 1/game/0/off - fxDDTexImage2D passes NULL to fxtc_teximage (whose
    answer is then 0.1.91's, field for field: the native test), no level or
    texture flag is ever written, and the context's execute table is the one
    Mesa built"""
    tex = _strip_comments(_src("fxddtex.c"))
    api = _strip_comments(_src("fxapi.c"))
    img = _function(tex, "fxDDTexImage2D")
    # the inputs: built only under the guard
    assert re.search(r"const fxtc_lvl \*fxtcForce = \(fxtc_mode_cur == FXTC_FORCE && "
                     r"fxMesa->type >= GR_SSTTYPE_Voodoo4\)\s*\? fxtc_force_inputs\(", img)
    assert re.search(r"if \(fxtc_mode_cur == FXTC_FORCE\) \{\s*fxtcWas = mml->fxtcForced;\s*"
                     r"fxtcOldW = mml->width;\s*fxtcOldH = mml->height;\s*\}", img)
    # the installer: only under the guard, after Mesa built the table
    create = _function(api, "fxMesaCreateContext")
    m = re.search(r"if \(fxtc_mode_cur == FXTC_FORCE && fxMesa->type >= GR_SSTTYPE_Voodoo4\)\s*"
                  r"fxtcForceInstall\(ctx\);", create)
    assert m and create.index("_mesa_create_context(") < m.start() and \
        create.index("fxDDInitFxMesaContext(fxMesa)") < m.start()
    # who uses what: every force function is reached only from the guarded
    # sites above, the wrappers only through the installer
    assert _calls("fxtc_force_inputs") == {"fxddtex.c": ["fxDDTexImage2D"]}
    assert _calls("fxtc_force_apply") == {"fxddtex.c": ["fxDDTexImage2D"]}
    assert _calls("fxtcForceInstall") == {"fxapi.c": ["fxMesaCreateContext"]}
    assert _calls("fxtc_unforce_object") == \
        {"fxddtex.c": ["fxDDCompressedTexImage2D", "fxtc_before_subimage", "fxtc_force_apply"]}
    assert _calls("fxtc_before_subimage") == \
        {"fxddtex.c": ["fxtc_CopyTexSubImage2D", "fxtc_TexSubImage2D"]}
    assert _calls("fxtc_unforce_level") == {"fxddtex.c": ["fxtc_unforce_object"]}
    for w in ("fxtc_TexSubImage2D", "fxtc_CopyTexSubImage2D", "fxtc_CopyTexImage2D"):
        assert _calls(w) == {"fxddtex.c": ["fxtcForceInstall", "fxtcForceInstall"]}, w
    assert re.search(r"if \(fxtcForce\)\s*fxtc_force_apply\(", img)
    inst = _function(tex, "fxtcForceInstall")
    # nobody else in the driver touches a dispatch table
    for path in sorted(_glide_dir().glob("*.[ch]")):
        code = _strip_comments(path.read_text(encoding="latin-1"))
        n = len(re.findall(r"->Exec\b", code))
        assert n == (1 if path.name == "fxddtex.c" else 0), (path.name, n)
    assert "struct _glapi_table *exec = ctx->Exec;" in inst
    # the flags: written only by the force functions (and the force-only block
    # of fxDDCompressedTexImage2D)
    for flag, writers in (("fxtcForced", {"fxtc_unforce_level", "fxtc_force_apply", "fxDDCompressedTexImage2D"}),
                          ("fxtcInplace", {"fxtc_unforce_object", "fxtc_force_apply"}),
                          ("fxtcWriteSwap", {"fxtc_force_apply", "fxtc_before_subimage",
                                             "fxDDCompressedTexImage2D"}),
                          ("fxtc_reforced", {"fxtc_force_apply"}),
                          ("fxtc_copying", {"fxtc_CopyTexImage2D"})):
        found = {name for name, a, b in _defs(tex)
                 if re.search(r"\b" + flag + r"\s*(=[^=]|\+\+|--)", tex[a:b])}
        assert found == writers, (flag, found)


def test_a_forced_level_goes_back_as_0191_would_have_stored_it():
    """fxtc_unforce_level: fxDDChooseTextureFormat's choice for the recorded
    request (internal format, source format/type), the FXT1 texels decoded with
    the block-rounded width, stored once more without the pixel transfer
    operations they already went through, and every field a plain level of
    0.1.91 carries; fxtc_unforce_object takes the texture out of texture memory
    and has Mesa re-test its completeness"""
    tex = _strip_comments(_src("fxddtex.c"))
    lvl = _function(tex, "fxtc_unforce_level")
    assert re.search(r"plain = \(\*ctx->Driver\.ChooseTextureFormat\)\(ctx, mml->fxtcAsked,\s*"
                     r"mml->fxtcSrcFormat, mml->fxtcSrcType\);", lvl)
    assert "const GLint bw = (GLint) fxtc_fxt1_row_width((unsigned int) w);" in lvl
    assert "fxt1_decode_1(img->Data, bw, x, y, t);" in lvl
    assert re.search(r"xfer = ctx->_ImageTransferState;\s*ctx->_ImageTransferState = 0;\s*"
                     r"plain->StoreImage\(ctx, 2, img->Format, plain, data,.*?"
                     r"GL_RGBA, GL_UNSIGNED_BYTE, rgba, &ctx->DefaultPacking\);\s*"
                     r"ctx->_ImageTransferState = xfer;", lvl, re.S)
    for field in ("img->Data = data;", "img->IntFormat = mml->fxtcAsked;", "img->IsCompressed = GL_FALSE;",
                  "img->CompressedSize = 0;", "img->TexFormat = plain;",
                  "img->FetchTexelc = fxFetchFunction(plain->MesaFormat);",
                  "img->FetchTexelf = plain->FetchTexel2Df;",
                  "mml->glideFormat = fxGlideFormat(plain->MesaFormat);", "mml->fxtcForced = GL_FALSE;"):
        assert field in lvl, field
    obj = _function(tex, "fxtc_unforce_object")
    for step in ("ti->info.format = glideFormat;", "tObj->Complete = GL_FALSE;", "fxTexInvalidate(ctx, tObj);",
                 "ctx->NewState |= _NEW_TEXTURE;"):
        assert step in obj, step
    # the force record is what fxtc_unforce_level reads back
    app = _function(tex, "fxtc_force_apply")
    for field in ("mml->fxtcAsked = internalFormat;", "mml->fxtcSrcFormat = format;",
                  "mml->fxtcSrcType = type;"):
        assert field in app, field
    # a forced level is one force stored AND still holds FXT1
    forced = _function(tex, "fxtc_level_forced")
    for cond in ("mml->fxtcForced", "img->IsCompressed", "&_mesa_texformat_rgb_fxt1",
                 "&_mesa_texformat_rgba_fxt1"):
        assert cond in forced, cond
    # the wrappers act only on a forced level of the bound 2D texture, outside
    # glBegin/glEnd, and flush what was drawn with it first
    before = _function(tex, "fxtc_before_subimage")
    assert re.search(r"target != GL_TEXTURE_2D \|\| level < 0 \|\| level >= MAX_TEXTURE_LEVELS \|\|\s*"
                     r"width <= 0 \|\| height <= 0 \|\|\s*"
                     r"ctx->Driver\.CurrentExecPrimitive != PRIM_OUTSIDE_BEGIN_END\)", before)
    assert re.search(r"FLUSH_VERTICES\(ctx, _NEW_TEXTURE\);\s*fxtc_unforce_object\(ctx, tObj, -1, GL_TRUE, 0,\s*"
                     r"\"updated in place \(glTexSubImage2D/glCopyTexSubImage2D\)\"\);", before)
    # what force did is on disk as it happens (a force-killed game writes no
    # totals): the first forced level, and the first textures turned back
    app = _function(tex, "fxtc_force_apply")
    assert re.search(r"if \(!fxtc_forced\)\s*rgl_log_x\(\"texcompress: force: the first plain level", app)
    assert re.search(r"if \(fxtc_unforced_tex <= 16 \|\| \(fxtc_unforced_tex & 255\) == 0\)\s*rgl_log_x\(", obj)
    wgl = _strip_comments(_src("fxwgl.c"))
    assert re.search(r"_vsnprintf\(buf, sizeof\(buf\) - 1, fmt, ap\);.*?rgl_log\(\"%s\", buf\);",
                     _function(wgl, "rgl_log_x"), re.S)


# ---- the 0.1.92 review: a reload is not an update in place --------------------

BASELINE_0192A = "3200a5f"    # the first 0.1.92 build, whose decision ref_0192a_teximage() copies


def test_a_reload_is_told_from_an_update_in_place_by_the_swap_clock():
    """[0.1.92 review] where fxddtex.c takes the ages the decision reads and
    where it records each write, so a texture's mark lives only while the
    writes keep coming: fxtc_force_inputs takes the texture's newest write
    (this level's previous one and every level holding an image) and this
    level's previous specification from rgl_swaps, BEFORE fxtc_force_apply
    stamps the level; fxtc_force_apply clears an expired mark before it acts,
    counts the re-specified level's own turn-back with the others, and counts
    and logs a level forced again; the wrapper stamps a write into a marked
    texture or a forced level before it turns anything back; and the clock is
    wglSwapBuffers' own counter, which nothing in the texture code writes"""
    tex = _strip_comments(_src("fxddtex.c"))
    inp = _function(tex, "fxtc_force_inputs")
    assert "unsigned long newest = rgl_swaps - mml->fxtcWriteSwap;" in inp
    assert re.search(r"if \(peer\[i\]\.holds && rgl_swaps - m->fxtcWriteSwap < newest\)\s*"
                     r"newest = rgl_swaps - m->fxtcWriteSwap;", inp)
    assert "lv->inplace_age = lv->inplace ? newest : 0;" in inp
    assert "lv->respec_age = lv->respec ? rgl_swaps - mml->fxtcWriteSwap : 0;" in inp
    assert "fxtcWriteSwap =" not in inp, "the inputs read the clock, they never stamp it"
    img = _function(tex, "fxDDTexImage2D")
    assert img.index("fxtc_force_inputs(") < img.index("fxtc_teximage(") < img.index("fxtc_force_apply(")
    assert re.search(r"fxtc_force_apply\(ctx, texObj, level, mml, &tc, fxtcForce, fxtcWas, internalFormat,\s*"
                     r"format, type, fxtcPlain\);", img)
    app = _function(tex, "fxtc_force_apply")
    expire = app.index("if (tc->expire && ti)\n      ti->fxtcInplace = GL_FALSE;")
    unforce = app.index("fxtc_unforce_object(ctx, texObj, level, tc->mark ? GL_TRUE : GL_FALSE,")
    stamp = app.index("mml->fxtcWriteSwap = rgl_swaps;")
    assert expire < unforce < stamp, "the mark is cleared, then acted on, then the level stamped"
    assert re.search(r"fxtc_unforce_object\(ctx, texObj, level, tc->mark \? GL_TRUE : GL_FALSE,\s*"
                     r"\(tc->mark && wasForced\) \? 1 : 0,", app), "the level's own turn-back counts"
    assert re.search(r"if \(tc->again\) \{\s*fxtc_reforced\+\+;\s*"
                     r"if \(fxtc_reforced <= 16 \|\| \(fxtc_reforced & 255\) == 0\)\s*rgl_log_x\(", app)
    assert app.index("if (tc->forced) {") < app.index("if (tc->again) {"), "again is counted with forced"
    obj = _function(tex, "fxtc_unforce_object")
    assert re.search(r"if \(n \+ self\) \{\s*fxtc_unforced \+= n \+ self;\s*fxtc_unforced_tex\+\+;\s*"
                     r"if \(fxtc_unforced_tex <= 16 \|\| \(fxtc_unforced_tex & 255\) == 0\)\s*rgl_log_x\(", obj)
    assert re.search(r"if \(n\) \{\s*ti->info\.format = glideFormat;", obj), \
        "only levels really turned back change the texture's Glide format"
    before = _function(tex, "fxtc_before_subimage")
    m = re.search(r"forced = fxtc_level_forced\(img\);\s*if \(forced \|\| \(ti && ti->fxtcInplace\)\)\s*"
                  r"FX_MIPMAP_DATA\(img\)->fxtcWriteSwap = rgl_swaps;\s*if \(!forced\)\s*return;\s*"
                  r"FLUSH_VERTICES\(ctx, _NEW_TEXTURE\);", before)
    assert m, "a write into a marked texture or a forced level is stamped, before any turn-back"
    # the clock: wglSwapBuffers' counter, defined once, written only there
    for path in sorted(_glide_dir().glob("*.[ch]")):
        code = _strip_comments(path.read_text(encoding="latin-1"))
        writes = re.findall(r"\brgl_swaps\s*(?:\+\+|--|[-+]?=[^=])", code)
        assert len(writes) == (1 if path.name == "fxwgl.c" else 0), (path.name, writes)
    wgl = _strip_comments(_src("fxwgl.c"))
    assert "rgl_swaps++;" in _function(wgl, "wglSwapBuffers")
    assert re.search(r"^unsigned long rgl_swaps;", wgl, re.M)


def test_the_native_model_takes_the_ages_as_the_driver_does():
    """the native test's texture model (sim_teximage / sim_subimage /
    sim_compressed / sim_unforce) stamps and reads the write times where
    fxddtex.c does - its Quake II, window, CPU-bound and random-lives tests
    stand for the driver only if it does"""
    nat = _strip_comments(_native())
    sim = _function(nat, "sim_teximage")
    assert "unsigned long newest = sim_now - t->l[level].write;" in sim
    assert re.search(r"if \(i != level && t->l\[i\]\.holds && sim_now - t->l\[i\]\.write < newest\)\s*"
                     r"newest = sim_now - t->l\[i\]\.write;", sim)
    assert "lv.inplace_age = lv.inplace ? newest : 0;" in sim
    assert "lv.respec_age = lv.respec ? sim_now - t->l[level].write : 0;" in sim
    assert sim.index("if (tc.expire)") < sim.index("sim_unforce(t, level, tc.mark, tc.mark && was);") < \
        sim.index("t->l[level].write = sim_now;")
    sub = _function(nat, "sim_subimage")
    assert re.search(r"if \(forced \|\| t->inplace\)\s*t->l\[level\]\.write = sim_now;\s*"
                     r"if \(forced\)\s*sim_unforce\(t, -1, 1, 0\);", sub)
    comp = _function(nat, "sim_compressed")
    assert "t->l[level].write = sim_now;" in comp and "sim_unforce(t, level, 0, 0);" in comp
    unf = _function(nat, "sim_unforce")
    assert re.search(r"if \(n \+ self\) \{.*?t->unforced_tex\+\+;", unf, re.S)


def test_the_first_0192_build_copy_is_fork_3200a5f():
    """ref_0192a_teximage() in the native test - against which a frozen swap
    counter must answer field for field - is fork 3200a5f's fxtc_teximage()
    body, statement for statement"""
    r = subprocess.run(["git", "-C", str(_repo()), "show", BASELINE_0192A + ":src/mesa/drivers/glide/fxtexcomp.h"],
                       capture_output=True, text=True, encoding="latin-1")
    if r.returncode != 0:
        pytest.skip(f"{_repo()} has no commit {BASELINE_0192A}: the first 0.1.92 decision is NOT compared")
    norm = lambda t: re.sub(r"\s+", " ", _strip_comments(t)).strip()
    old = _function(r.stdout, "fxtc_teximage")
    copy = _function(_native(), "ref_0192a_teximage")
    assert norm(copy) == norm(old), (norm(old), norm(copy))
    # and the fix reads the ages only through fxtc_quick(), the one window
    dec = _function(_header(), "fxtc_teximage")
    assert re.findall(r"lv->(?:inplace|respec)_age", dec) == ["lv->inplace_age", "lv->respec_age"]
    assert "inplace = lv->inplace && fxtc_quick(lv->inplace_age);" in dec
    assert "respec = lv->respec && fxtc_quick(lv->respec_age);" in dec
    assert re.search(r"return age <= FXTC_QUICK_SWAPS;", _function(_header(), "fxtc_quick"))
