"""voodoo-cleanroom ICD 0.1.94: the DOT3 palette made cheap (fork retro3dfx-gl,
branch retro3dfx-094-palette, src/mesa/drivers/glide/fxd3pal.h; switch
RETROGL_DOT3PAL).

0.1.93 drew DOOM 3's bump pass with a palette rebuilt per draw from the source
bytes (a hardware division per entry in the vertex mode) and downloaded per
draw. 0.1.94's default ("fast") decodes each source palette once (a cache
keyed by the table's address and a generation every palette change bumps),
builds entries with integer multiplies only (bit-exact), keys a flat palette
without its light texel and does not resend a palette the table holds at the
card's 6-bit precision. RETROGL_DOT3PAL=0 is 0.1.93's code for an A/B, nodl a
measurement (no download while a DOT3 palette is in the table).

tests/native/test_icd_d3palspeed.c proves the arithmetic and simulates the
table. This file ties them to the TRUE source in the fork clone: the pinned
header, the switch read once with the others, the driver's composition of
fxd3p_prepare (what it stores after each answer), every call site going
through it, every generation bump, every other writer of the palette table
clearing the in-table flag the skip trusts, the logging, the capability
markers, and Glide's 6666 download the "same table" comparison models. Skips
loudly when no fork clone carries fxd3pal.h.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
GLIDE_SRC = (ROOT / "voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src",
             Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                  "retro3dfx-glide/glide3x/h5/glide3/src"))
NATIVE = ROOT / "tests" / "native"
PIN = NATIVE / "fxd3pal_pin.h"


def _glide_dir():
    d = next((p for p in CANDIDATES if (p / "fxd3pal.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone carrying fxd3pal.h (branch retro3dfx-094-palette) - "
                    "the ICD 0.1.94 DOT3-palette source checks did NOT run")
    return d


def _read(name):
    return (_glide_dir() / name).read_text(errors="replace")


def _strip_comments(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _func_body(src, name):
    m = re.search(r"\b%s\s*\([^;{]*\)\s*\{" % re.escape(name), src)
    assert m, f"{name} not found"
    i, depth = m.end(), 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def _functions(src):
    """(name, body) of every top-level function definition, comments removed."""
    code = _strip_comments(src)
    out = []
    for m in re.finditer(r"^(?:[A-Za-z_][\w \*]*?\s)?\**([A-Za-z_]\w*)\s*\([^;{]*\)\s*\{",
                         code, flags=re.M):
        i, depth = m.end(), 1
        while depth and i < len(code):
            depth += {"{": 1, "}": -1}.get(code[i], 0)
            i += 1
        out.append((m.group(1), code[m.start():i]))
    return out


def _define(src, name):
    m = re.search(r"#define\s+%s\s+(0x[0-9A-Fa-f]+)u?" % re.escape(name), src)
    assert m, f"#define {name} not found"
    return int(m.group(1), 16)


def test_the_pin_is_the_fork_header_byte_for_byte():
    d = _glide_dir()
    assert PIN.read_bytes() == (d / "fxd3pal.h").read_bytes(), \
        "tests/native/fxd3pal_pin.h differs from the fork's fxd3pal.h - copy it again"


def test_the_header_is_pure_and_shares_the_key_bits_with_the_driver():
    hdr = _read("fxd3pal.h")
    code = _strip_comments(hdr)
    for inc in re.findall(r'#include\s*[<"]([^>"]+)[>"]', code):
        assert inc == "fxdoom3.h", f"fxd3pal.h must stay pure C (no GL/Glide/Win32): {inc}"
    assert _define(hdr, "FXD3P_KEY_VALID") == _define(_read("fxdrv.h"), "FXD3_KEY_VALID")
    assert _define(hdr, "FXD3P_KEY_COHERENT") == _define(_read("fxsetup.c"), "FXD3_KEY_COHERENT")
    drv = _read("fxdrv.h")
    assert drv.index('#include "fxdoom3.h"') < drv.index('#include "fxd3pal.h"')
    assert re.search(r"unsigned long d3palGen;", drv)
    assert re.search(r"GLuint d3palHw\[256\];", drv)


def test_the_switch_is_read_once_with_the_others():
    setup = _read("fxsetup.c")
    body = _func_body(setup, "fxDoom3ReadSwitches")
    assert re.search(r'fxd3p_mode_cur = fxd3p_mode\(getenv\("RETROGL_DOT3PAL"\), &fxd3p_known\);',
                     body)
    # after the "read once" guard
    assert body.index("if (fxem_mode_cur >= 0)") < body.index("RETROGL_DOT3PAL")
    assert setup.count('getenv("RETROGL_DOT3PAL")') == 1


def test_ensure_composes_prepare_as_the_native_simulation_does():
    """fxsetup.c fxd3_ensure: RETROGL_DOT3PAL=0 is 0.1.93's check and download;
    otherwise fxd3p_prepare decides, a SEND is downloaded and becomes the
    shadow (d3palHw) the next comparison trusts, and after SEND or SAME the
    table's key/source/generation are what the draw needed - exactly the
    statements test_icd_d3palspeed.c's sim_fast mirrors."""
    ens = _strip_comments(_func_body(_read("fxsetup.c"), "fxd3_ensure"))
    ref = ens[ens.index("if (fxd3p_mode_cur == FXD3P_REF)"):ens.index("fxd3p_prepare(")]
    assert "fxMesa->d3palInHw && fxMesa->d3palSrc == src" in ref
    assert "fxMesa->d3palKey == (key | FXD3_KEY_VALID)" in ref
    assert "fxd3_download(fxMesa, tmu, src, key);" in ref
    fast = ens[ens.index("fxd3p_prepare("):]
    assert re.search(r"fxd3p_prepare\(fxd3p_mode_cur, vertex, key, \(const unsigned int \*\) src, "
                     r"fxd3p_gen,\s*fxMesa->d3palInHw, fxMesa->d3palKey, fxMesa->d3palSrc,\s*"
                     r"fxMesa->d3palGen, fxMesa->d3palHw, &fxd3p_cache,", fast)
    keep = fast.index("if (r == FXD3P_KEEP)")
    send = fast.index("if (r == FXD3P_SEND)")
    assert keep < send
    assert "return;" in fast[keep:send], "KEEP must store nothing"
    sblk = fast[send:fast.index("else", send)]
    assert "grTexDownloadTableExt(tmu, GR_TEXTABLE_PALETTE_6666_EXT, &pal)" in sblk
    assert "MEMCPY(fxMesa->d3palHw, pal.data, sizeof(fxMesa->d3palHw))" in sblk
    assert "fxMesa->d3palInHw = GL_TRUE;" in sblk
    tail = fast[fast.index("else", send):]
    for stmt in ("fxMesa->d3palKey = fxd3p_canon(key, vertex) | FXD3_KEY_VALID;",
                 "fxMesa->d3palSrc = src;", "fxMesa->d3palGen = fxd3p_gen;"):
        assert stmt in tail, stmt
    assert "vertex = fxd3_mode_cur == FXD3_VERTEX" in ens


def test_the_reference_path_still_builds_with_0_1_93s_builders():
    dl = _strip_comments(_func_body(_read("fxsetup.c"), "fxd3_download"))
    assert "fxd3_build_palette_ratio(" in dl and "fxd3_build_palette(" in dl
    assert "fxd3p_" not in dl, "fxd3_download is the 0.1.93 reference: keep it as it was"


def test_every_dot3_palette_goes_through_ensure():
    setup = _read("fxsetup.c")
    for fn in ("fxd3_palette_for_setup", "fxd3PaletteForDraw"):
        body = _strip_comments(_func_body(setup, fn))
        assert "fxd3_ensure(fxMesa," in body, fn
        assert "fxd3_download(" not in body, f"{fn} must not bypass fxd3_ensure"
    callers = [n for n, b in _functions(setup) if "fxd3_download(" in b and n != "fxd3_download"]
    assert callers == ["fxd3_ensure"], callers


def test_every_palette_change_bumps_the_generation():
    tex = _read("fxddtex.c")
    pal = _strip_comments(_func_body(tex, "fxDDTexPalette"))
    per_tex = pal[:pal.index("else")]
    glob = pal[pal.index("else"):]
    assert per_tex.index("convertPalette(") < per_tex.index("fxd3p_gen++;"), \
        "a texture's own palette changed in place"
    assert glob.index("fxMesa->d3palInHw = GL_FALSE;") < glob.index("grTexDownloadTable(")
    assert "fxd3p_gen++;" in glob, "the global palette changed"
    dele = _strip_comments(_func_body(tex, "fxDDTexDel"))
    assert dele.index("FREE(ti);") < dele.index("fxd3p_gen++;"), \
        "a freed texture's palette address may come back"
    api = _read("fxapi.c")
    assert "fxd3p_gen++;" in _strip_comments(_func_body(api, "fxMesaDestroyContext"))


def test_every_other_writer_of_the_table_clears_the_in_table_flag():
    """The SAME answer trusts d3palHw only while d3palInHw: any palette
    download that is not a DOT3 palette must clear it first (or, at texture
    setup, follow fxd3_palette_for_setup, which does). A new call site fails
    here until it is checked."""
    d = _glide_dir()
    allowed = {
        ("fxddtex.c", "fxDDTexPalette"), ("fxapi.c", "gl3DfxSetPaletteEXT"),
        ("fxsetup.c", "fxd3_download"), ("fxsetup.c", "fxd3_ensure"),
        ("fxsetup.c", "fxd3_palette_for_setup"), ("fxsetup.c", "fxSetupSingleTMU_NoLock"),
        ("fxsetup.c", "fxSetupDoubleTMU_NoLock"),
    }
    found = set()
    for p in sorted(d.glob("*.c")):
        if p.name in ("fxg.c", "glide3x_dxe.c"):   # the Glide trampolines / DXE stubs
            continue
        for name, body in _functions(p.read_text(errors="replace")):
            if re.search(r"\bgrTexDownloadTable(Ext|Partial|PartialExt)?\s*\(", body):
                found.add((p.name, name))
    assert found == allowed, f"palette download call sites changed: {sorted(found ^ allowed)}"
    api = _strip_comments(_func_body(_read("fxapi.c"), "gl3DfxSetPaletteEXT"))
    assert api.index("fxMesa->d3palInHw = GL_FALSE;") < api.index("grTexDownloadTable(")
    setup = _read("fxsetup.c")
    pfs = _strip_comments(_func_body(setup, "fxd3_palette_for_setup"))
    back = pfs[pfs.index("if (fxMesa->d3palInHw) {"):]
    assert back.index("fxMesa->d3palInHw = GL_FALSE;") < back.index("grTexDownloadTable(")
    for fn in ("fxSetupSingleTMU_NoLock", "fxSetupDoubleTMU_NoLock"):
        body = _strip_comments(_func_body(setup, fn))
        for m in re.finditer(r"grTexDownloadTable(Ext)?\(", body):
            assert body.rfind("fxd3_palette_for_setup(", 0, m.start()) >= 0, \
                f"{fn}: a palette download not preceded by fxd3_palette_for_setup"
    # only the DOT3 paths may claim the table holds a DOT3 palette
    for p in sorted(d.glob("*.c")):
        for name, body in _functions(p.read_text(errors="replace")):
            if "d3palInHw = GL_TRUE" in body:
                assert (p.name, name) in {("fxsetup.c", "fxd3_download"),
                                          ("fxsetup.c", "fxd3_ensure")}, (p.name, name)


def test_a_flat_draw_is_counted_and_keyed_without_its_texel():
    draw = _strip_comments(_func_body(_read("fxsetup.c"), "fxd3PaletteForDraw"))
    co = draw.index("if (fxd3_coherent(d, n))")
    assert "fxd3p_flats++;" in draw[co:co + 200]
    hdr = _strip_comments(_func_body(_read("fxd3pal.h"), "fxd3p_prepare"))
    assert hdr.index("key = fxd3p_canon(key, vertex_mode);") < hdr.index("fxd3p_keep(")


def test_the_switch_and_the_totals_are_logged():
    api = _read("fxapi.c")
    assert re.search(r'rgl_log\("doom3: RETROGL_DOT3PAL=%s%s \(fxd3pal\.h\) - %s", '
                     r'fxd3p_mode_name\(fxd3p_mode_cur\)', api)
    assert "[unknown value: fast applies]" in api
    tot = api[api.index('"d3pal totals: RETROGL_DOT3PAL=%s'):]
    tot = tot[:tot.index(";\n")]
    for c in ("fxd3p_kept", "fxd3p_built", "fxd3p_decodes", "fxd3p_same", "fxd3_pals",
              "fxd3p_flats"):
        assert c in tot, c
    # beside the 0.1.93 doom3 lines
    assert api.index('"doom3: RETROGL_DOT3=%s') < api.index('"doom3: RETROGL_DOT3PAL=%s')
    assert api.index('"doom3 totals: DOT3 draws') < api.index('"d3pal totals:')


def test_the_capability_markers_name_every_value():
    caps = _read("fxcaps.h")
    hdr = _strip_comments(_func_body(_read("fxd3pal.h"), "fxd3p_mode"))
    words = set(re.findall(r'fxdm_word\(e, "([^"]*)"\)', hdr))
    got = set(re.findall(r'"RETROGL_CAP:RETROGL_DOT3PAL=([^"]*)"', caps))
    assert got == {"0", "fast", "nodl"}, got
    assert got <= words
    assert '"RETROGL_DEFAULT:RETROGL_DOT3PAL=fast"' in caps
    # the default marker is what the parser does when the variable is absent
    assert re.search(r"int mode = FXD3P_FAST, k = 1;", hdr)
    assert "fxdm_unset(e) || fxdm_word(e, \"fast\")" in hdr


def test_the_caps_log_no_longer_drops_its_tail():
    """0.1.93's table outgrew its one 1 KB log line: the loop broke off and the
    tail (RETROGL_AA_LOD_BIAS -1.5 on, RETROGL_TNL_COMPACT) never reached
    C:\\retrogl.log. The loop now flushes a line and starts the next."""
    api = _strip_comments(_read("fxapi.c"))
    loop = api[api.index("for (ci = 0; rgl_caps[ci]; ci++)"):]
    loop = loop[:loop.index('rgl_log("caps: %s", caps);', loop.index("used = 0;")) + 40]
    assert "break;" not in loop
    assert loop.index('rgl_log("caps: %s", caps);') < loop.index("used = 0;")
    after = api[api.index("for (ci = 0; rgl_caps[ci]; ci++)"):]
    assert re.search(r"if \(used\)\s*rgl_log\(\"caps: %s\", caps\);", after)


def test_the_comparison_models_glides_6666_download():
    """fxd3p_same6666 compares entries under 0xFCFCFCFC because Glide's 6666
    palette download sends the top six bits of each channel
    (gtexdl.c _grTexDownloadPaletteExt)."""
    g = next((p / "gtexdl.c" for p in GLIDE_SRC if (p / "gtexdl.c").is_file()), None)
    if g is None:
        pytest.skip("no retro3dfx-glide clone - Glide's 6666 download was NOT checked")
    src = g.read_text(errors="replace")
    # GR_DDFUNC(_grTexDownloadPaletteExt, void, (args)) { ... }
    start = src.index("GR_DDFUNC(_grTexDownloadPaletteExt,")
    i = src.index("{", start) + 1
    depth = 1
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    body = src[start:i]
    six = body[body.index("} else {"):]
    for mask, shift in (("0xfc000000", 8), ("0x00fc0000", 6), ("0x0000fc00", 4),
                        ("0x000000fc", 2)):
        assert re.search(r"&= %s;" % mask, six), mask
        assert re.search(r">>= %d;" % shift, six), shift
    assert _define(_read("fxd3pal.h"), "FXD3P_6666_MASK") == 0xFCFCFCFC


def test_the_per_vertex_term_needs_no_change_because_fast_math_is_on():
    """The header says the per-vertex term v[2] / sqrt(|v|^2) already compiles
    to rsqrtss and one Newton step: that holds only under -ffast-math with SSE
    floats, which the ICD's makefile sets."""
    mk = (_glide_dir().parents[3] / "Makefile.mgw").read_text(errors="replace")
    flags = re.search(r"CFLAGS \+= (.*)", mk).group(1)
    assert "-ffast-math" in flags and "-mfpmath=sse" in flags
