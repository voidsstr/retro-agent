"""voodoo-cleanroom ICD 0.1.89 (+ its review fixes, shipped in 0.1.91):
RETROGL_TEXCOMPRESS - the game's compressed textures honoured by default
(stored as FXT1), switchable off.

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

tests/native/test_icd_texcompress.c proves the decision (every format value x
mode x both inputs; game mode = the two 0.1.86 blocks with those inputs). This
file ties that test to the TRUE source in the fork clone: the pinned header,
every enum value against the GL headers, the native test's format table against
fxDDChooseTextureFormat's cases, its copies of Mesa's lists against Mesa's own
source, its 0.1.86 reference against fork commit 64f9764 (when the clone has
the history), the call site (tc_napalm = a Voodoo4/5 and a 2D texture, the
board test the extensions are advertised under) and its neighbours. Skips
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
    assert len(defs) == 18, defs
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
                     r"const fxtc_store tc = fxtc_teximage\(fxtc_mode_cur, \(unsigned int\) internalFormat,\s*"
                     r"FX_COMPRESS_S3TC_AS_FXT1_HACK, tcNapalm\);\s*"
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
    for fn in ("fxDDCompressedTexImage2D", "fxDDCompressedTexSubImage2D", "fxDDChooseTextureFormat",
               "fxDDTexSubImage2D"):
        assert "fxtc_" not in _function(tex, fn), fn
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
    assert line.index("n/a - ") < line.index('"off - ') < line.index('"game - '), line
    assert "GL_COMPRESSED_RGB[A]" in line and "generic alpha/luminance/intensity stay" in line, \
        "game mode's line must name the generic formats it stores, and the ones it does not"
    destroy = _function(api, "fxMesaDestroyContext")
    assert re.search(r"if \(fxtc_stored \|\| fxtc_kept \|\| fxtc_nofxt1\)\s*"
                     r"rgl_log\(\"texcompress totals:", destroy)
    tot = destroy[destroy.index('"texcompress totals:'):]
    assert re.search(r"fxtc_stored, fxtc_kept, fxtc_nofxt1\);", tot[:tot.index(";") + 1]), tot[:600]
    tex = _function(_strip_comments(_src("fxddtex.c")), "fxDDTexImage2D")
    assert re.search(r"if \(tc\.kept\)\s*fxtc_kept\+\+;\s*else if \(tc\.compressed\)\s*fxtc_stored\+\+;"
                     r"\s*else if \(tc\.nofxt1\)\s*fxtc_nofxt1\+\+;", tex)
    # the counters exist once, as the header's comments say
    setup = _strip_comments(_src("fxsetup.c"))
    for var in ("fxtc_stored", "fxtc_kept", "fxtc_nofxt1"):
        assert len(re.findall(r"^unsigned long " + var + r";", setup, re.M)) == 1, var
