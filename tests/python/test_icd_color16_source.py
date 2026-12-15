"""voodoo-cleanroom ICD 0.1.90: RETROGL_COLOR16 - a game that runs a 16-bit
display gets a 16-bit colour buffer on a Voodoo4/5, as the period ICDs gave it.

Quake II's ref_gl asks every ICD for one fixed pixel format (24-bit colour,
32-bit Z, dwFlags 0x25); `gl_bitdepth 16` only sets the display to 16 bpp
before that request. wglChoosePixelFormat has always turned a 24/32-bit
request into 32-bit on a Voodoo4/5 without looking at the display, so every
Quake II "16-bit" row on this ICD rendered ARGB8888 with a 24-bit Z (Quake II's
log: `GL PFD: color(32-bits) Z(24-bit)`; 1024x768 on .124: x16 174.0 fps, x32
173.8). RETROGL_COLOR16=1 (fork retro3dfx-gl, branch retro3dfx-090,
src/mesa/drivers/glide/fxcolor16.h) matches that request as a 16-bit one when
the display is 16 bpp or less: format #2, RGB565 + 16-bit Z, opened as
GR_PIXFMT_RGB_565 / GR_PIXFMT_AA_n_RGB_565. Unset, the ICD is 0.1.89 call for
call.

tests/native/test_icd_color16.c proves the decision end to end on a model of
the pixel-format table, the matcher and the board-open map. This file ties that
model to the TRUE source in the fork clone: the pinned header, the pix[] table,
the matcher's conditions, the depth rule, fxMesaCreateContext's colour-depth ->
Glide pixel format switch, the 0.1.89 remap at fork commit 676acf3 (when the
clone has the history), the call site (the display is read only for the
switch, with an import 0.1.89 already had), the one read of the variable and
the log lines. Skips loudly when no fork clone carrying fxcolor16.h exists.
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
PIN = NATIVE / "fxcolor16_pin.h"
NATIVE_TEST = NATIVE / "test_icd_color16.c"
BASELINE = "676acf3"          # ICD 0.1.89, the remap before RETROGL_COLOR16

# the panel's own check of an environment row (tests/python/test_3dfxctl_settings.py)
ENV_READ = r'\bgetenv\s*\(\s*"{}"'


def _glide_dir():
    d = next((p for p in CANDIDATES if (p / "fxcolor16.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone carrying fxcolor16.h (branch retro3dfx-090) - "
                    "the ICD 0.1.90 RETROGL_COLOR16 wiring NOT checked")
    return d


def _repo():
    return _glide_dir().parents[3]


def _src(name):
    return (_glide_dir() / name).read_text(encoding="latin-1")


def _strip_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _drop_if0(text):
    """the source as compiled: `#if 0 ... #endif` blocks out, `#if 1` kept"""
    text = re.sub(r"^\s*#if 0\b.*?^\s*#endif[^\n]*$", "", text, flags=re.S | re.M)
    return re.sub(r"^\s*#if 1\b[^\n]*$|^\s*#endif[^\n]*$", "", text, flags=re.M)


def _ws(text):
    return re.sub(r"\s+", " ", text).strip()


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


def _braced(text, start):
    """the text between the brace at text[start] and its match"""
    assert text[start] == "{"
    i, depth = start + 1, 1
    while depth:
        depth += (text[i] == "{") - (text[i] == "}")
        i += 1
    return text[start + 1:i - 1]


def _top_groups(body):
    """the top-level {...} groups of an initializer body"""
    out, i = [], 0
    while True:
        j = body.find("{", i)
        if j < 0:
            return out
        inner = _braced(body, j)
        out.append(inner)
        i = j + len(inner) + 2


def _native():
    return NATIVE_TEST.read_text()


def _git_show(rev, path):
    r = subprocess.run(["git", "-C", str(_repo()), "show", rev + ":" + path],
                       capture_output=True, text=True, encoding="latin-1")
    if r.returncode != 0:
        pytest.skip(f"{_repo()} has no commit {rev}: {path} at 0.1.89 is NOT compared")
    return r.stdout


def _wgl():
    return _drop_if0(_strip_comments(_src("fxwgl.c")))


def _choose():
    return _function(_wgl(), "wglChoosePixelFormat")


def test_the_native_test_pins_the_true_header_byte_for_byte():
    assert (_glide_dir() / "fxcolor16.h").read_bytes() == PIN.read_bytes(), \
        "fork fxcolor16.h differs from tests/native/fxcolor16_pin.h - copy the fork's over the pin"


FLAG = {"PFD_DOUBLEBUFFER": 0x1, "PFD_STEREO": 0x2, "PFD_DRAW_TO_WINDOW": 0x4,
        "PFD_DRAW_TO_BITMAP": 0x8, "PFD_SUPPORT_GDI": 0x10, "PFD_SUPPORT_OPENGL": 0x20,
        "PFD_SWAP_COPY": 0x400, "PFD_DOUBLEBUFFER_DONTCARE": 0x40000000,
        "PFD_STEREO_DONTCARE": 0x80000000}


def _flags(expr, macros=None):
    v = 0
    for name in re.findall(r"\w+", expr):
        if macros and name in macros:
            v |= macros[name]
        else:
            v |= FLAG[name]
    return v


def _fork_pix():
    """fxwgl.c pix[]: (color, alpha, depth, stencil, flags, mesa attrs) per format"""
    wgl = _strip_comments(_src("fxwgl.c"))
    m = re.search(r"static struct __pixelformat__ pix\[\] = \{", wgl)
    assert m
    out = []
    for entry in _top_groups(_braced(wgl, m.end() - 1)):
        pfd, attrs = _top_groups(entry)
        f = [x.strip() for x in pfd.split(",")]
        assert len(f) == 26 and f[0] == "sizeof(PIXELFORMATDESCRIPTOR)" and f[3] == "PFD_TYPE_RGBA", f
        toks = [t.strip() for t in attrs.split(",")]
        mesa, i = {}, 0
        while toks[i] != "FXMESA_NONE":
            if toks[i] == "FXMESA_DOUBLEBUFFER":
                mesa["dbl"] = 1
                i += 1
            else:
                mesa[toks[i]] = int(toks[i + 1])
                i += 2
        out.append({"color": int(f[4]), "alpha": int(f[11]), "depth": int(f[18]),
                    "stencil": int(f[19]), "flags": _flags(f[2]), "dbl": mesa.get("dbl", 0),
                    "mesa_color": mesa["FXMESA_COLORDEPTH"], "mesa_alpha": mesa["FXMESA_ALPHA_SIZE"],
                    "mesa_depth": mesa["FXMESA_DEPTH_SIZE"],
                    "mesa_stencil": mesa["FXMESA_STENCIL_SIZE"]})
    return out


def test_the_native_pixel_format_model_is_the_forks_table():
    fork = _fork_pix()
    assert len(fork) == 6
    native = _native()
    macros = {}
    for name, expr in re.findall(r"^#define (W_O(?:_D)?)\s+\(([^)]*)\)", native, re.M):
        macros[name] = _flags(expr)
    body = re.search(r"static const pixfmt PIX\[6\] = \{(.*?)\n\};", native, re.S).group(1)
    rows = _top_groups(body)
    assert len(rows) == 6
    for i, (row, want) in enumerate(zip(rows, fork)):
        v = [x.strip() for x in row.split(",")]
        got = {"color": int(v[0]), "alpha": int(v[1]), "depth": int(v[2]), "stencil": int(v[3]),
               "flags": _flags(v[4], macros), "mesa_color": int(v[5]), "mesa_alpha": int(v[6]),
               "mesa_depth": int(v[7]), "mesa_stencil": int(v[8])}
        assert got == {k: want[k] for k in got}, ("format #%d" % (i + 1), got, want)
        # a double-buffered PFD carries FXMESA_DOUBLEBUFFER and nothing else does
        assert bool(want["flags"] & FLAG["PFD_DOUBLEBUFFER"]) == bool(want["dbl"]), i


def test_the_flag_values_are_wingdis():
    hdr = next((p for p in (Path("/usr/share/mingw-w64/include/wingdi.h"),
                            Path("/usr/i686-w64-mingw32/include/wingdi.h")) if p.is_file()), None)
    if hdr is None:
        pytest.skip("no mingw wingdi.h - the PFD_* values are NOT checked")
    text = hdr.read_text(encoding="latin-1")
    native = _native()
    for name, v in FLAG.items():
        m = re.search(r"^#define " + name + r"\s+(0x[0-9A-Fa-f]+|\d+)", text, re.M)
        assert m and int(m.group(1), 0) == v, name
        n = re.search(r"^#define " + name + r"\s+(0x[0-9A-Fa-f]+)u", native, re.M)
        assert n and int(n.group(1), 16) == v, name


def _conditions(loop, mapping):
    conds = [_ws(c) for c in re.findall(r"if\s*\((.*?)\)\s*continue\s*;", loop, re.S)]
    out = []
    for c in conds:
        for a, b in mapping:
            c = c.replace(a, b)
        out.append(c)
    return out


def test_the_native_matcher_is_the_forks_loop_condition_for_condition():
    fork_loop = _choose()
    fork_loop = fork_loop[fork_loop.index("for (i = 0; i < qt_valid_pix; i++) {"):]
    fork_loop = fork_loop[:fork_loop.index("if (best == -1)")]
    fork = _conditions(fork_loop, [("pix[i].pfd.cColorBits", "PIX[i].color"),
                                   ("pix[i].pfd.dwFlags", "PIX[i].flags"),
                                   ("pix[i].pfd.cDepthBits", "PIX[i].depth"),
                                   ("pix[i].pfd.cAlphaBits", "PIX[i].alpha"),
                                   ("pfd.cColorBits", "color"), ("pfd.dwFlags", "r->flags"),
                                   ("pfd.cDepthBits", "depth"), ("pfd.cAlphaBits", "r->alpha")])
    native_loop = _function(_strip_comments(_native()), "match")
    native = _conditions(native_loop, [])
    assert fork == native, (fork, native)
    assert len(fork) == 9           # stereo compiled in, the stencil test compiled out
    assert "cStencilBits" not in fork_loop      # (_wgl() dropped the #if 0 block)
    # the hit: the first format whose pixel type matches; every pix[] entry is RGBA
    assert re.search(r"if \(pfd\.iPixelType == pix\[i\]\.pfd\.iPixelType\) \{\s*best = i \+ 1;\s*break;",
                     fork_loop)
    assert re.search(r"if \(r->pixel_type == PFD_TYPE_RGBA\)\s*return i \+ 1;", native_loop)


def test_the_depth_rule_follows_the_remap_unchanged():
    rule = r"if \(pfd\.cColorBits == 32\) \{\s*pfd\.cDepthBits = 24;\s*\} else if \(pfd\.cColorBits == 16\) \{\s*pfd\.cDepthBits = 16;\s*\}"
    choose = _choose()
    assert re.search(rule, choose)
    assert choose.index("fxc16_color_bits(") < re.search(rule, choose).start()
    old = _function(_drop_if0(_strip_comments(_git_show(BASELINE, "src/mesa/drivers/glide/fxwgl.c"))),
                    "wglChoosePixelFormat")
    assert re.search(rule, old)
    native = _function(_strip_comments(_native()), "depth_rule")
    assert _ws(native) == ("if (color == 32) return 24; else if (color == 16) return 16; "
                           "return req_depth;")


def test_the_0189_reference_is_fork_676acf3s_remap():
    old = _function(_drop_if0(_strip_comments(_git_show(BASELINE, "src/mesa/drivers/glide/fxwgl.c"))),
                    "wglChoosePixelFormat")
    m = re.search(r"if \(\(pfd\.cColorBits == 24\) \|\| \(pfd\.cColorBits == 32\)\) \{(.*?)\}", old, re.S)
    assert m and _ws(m.group(1)) == ("pfd.cColorBits = (fxMesaSelectCurrentBoard(0) >= "
                                     "GR_SSTTYPE_Voodoo4) ? 32 : 16;"), m and m.group(1)
    ref = _function(_strip_comments(_native()), "ref_0189_color_bits")
    assert _ws(ref) == "if ((req == 24) || (req == 32)) req = napalm ? 32 : 16; return req;"
    # the comment above it quotes the same line
    assert "pfd.cColorBits = (fxMesaSelectCurrentBoard(0) >= GR_SSTTYPE_Voodoo4) ? 32 : 16;" in _native()


def test_the_call_site_reads_the_display_only_for_the_switch():
    choose = _choose()
    m = re.search(r"if \(\(pfd\.cColorBits == 24\) \|\| \(pfd\.cColorBits == 32\)\) \{", choose)
    assert m, "the remap is still for a 24/32-bit request only"
    branch = _braced(choose, m.end() - 1)
    assert _ws(branch).startswith(
        "const int c16req = pfd.cColorBits; "
        "const int c16napalm = (fxMesaSelectCurrentBoard(0) >= GR_SSTTYPE_Voodoo4); "
        "const int c16on = fxColor16Switch(); "
        "const int c16judge = fxc16_needs_display(c16req, c16napalm, c16on); "
        "const int c16bpp = c16judge ? rgl_display_bpp() : 0; "
        "pfd.cColorBits = fxc16_color_bits(c16req, c16napalm, c16on, c16bpp); "
        "if (c16judge) {"), _ws(branch)
    # one board query, as 0.1.89 made
    assert choose.count("fxMesaSelectCurrentBoard(0)") == 1
    # the display is read once, there, and its count/log only when judged
    assert choose.count("rgl_display_bpp()") == 1
    judged = _braced(branch, branch.index("if (c16judge) {") + len("if (c16judge) "))
    assert "fxc16_asked++" in judged and "fxc16_to16++" in judged and "rgl_log(" in judged
    assert "RETROGL_COLOR16=1: the display is %d bpp" in judged
    # nothing else in the ICD reads the display or makes the decision
    for path in sorted(_glide_dir().glob("*.[ch]")):
        body = _strip_comments(path.read_text(encoding="latin-1"))
        calls = len(re.findall(r"\brgl_display_bpp\s*\(\)", body))
        assert calls == (1 if path.name == "fxwgl.c" else 0), (path.name, calls)
        if path.name != "fxcolor16.h":
            n = len(re.findall(r"\bfxc16_color_bits\s*\(", body))
            assert n == (1 if path.name == "fxwgl.c" else 0), (path.name, n)
    # the native model reads it the same way
    native = _ws(_function(_strip_comments(_native()), "remap_0190"))
    assert "const int judge = fxc16_needs_display(req, napalm, on);" in native
    assert "return fxc16_color_bits(req, napalm, on, judge ? bpp : 0);" in native


def test_the_display_is_read_with_an_import_0189_already_had():
    wgl = _strip_comments(_src("fxwgl.c"))
    bpp = _ws(_function(wgl, "rgl_display_bpp"))
    assert bpp == ("DEVMODEA dm; memset(&dm, 0, sizeof(dm)); dm.dmSize = sizeof(dm); "
                   "if (!EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm)) return 0; "
                   "return (int) dm.dmBitsPerPel;"), bpp
    # EnumDisplaySettingsA is in 0.1.89's import table (fxBestRefresh); GetDeviceCaps
    # is not, and an import the ICD lacked would change the table
    sites = {}
    for path in sorted(_glide_dir().glob("*.c")):
        body = _strip_comments(path.read_text(encoding="latin-1"))
        assert not re.search(r"\bGetDeviceCaps\b|\bBITSPIXEL\b", body), path.name
        n = len(re.findall(r"\bEnumDisplaySettings[AW]?\s*\(", body))
        if n:
            sites[path.name] = n
    assert sites == {"fxapi.c": 1, "fxwgl.c": 1}, sites
    assert "EnumDisplaySettingsA" in _function(_strip_comments(_src("fxapi.c")), "fxBestRefresh")


def test_the_switch_is_read_once_from_the_process_environment():
    setup = _strip_comments(_src("fxsetup.c"))
    assert re.search(r"^int fxc16_on_cur = -1;", setup, re.M)
    fn = _ws(_function(setup, "fxColor16Switch"))
    assert fn == ('if (fxc16_on_cur < 0) fxc16_on_cur = fxc16_switch(getenv("RETROGL_COLOR16"), '
                  "&fxc16_known); return fxc16_on_cur;"), fn
    assert re.search(ENV_READ.format("RETROGL_COLOR16"), setup)
    for path in sorted(_glide_dir().glob("*.[ch]")):
        body = _strip_comments(path.read_text(encoding="latin-1"))
        assert body.count('"RETROGL_COLOR16"') == (1 if path.name == "fxsetup.c" else 0), path.name
        if path.name != "fxcolor16.h":
            n = len(re.findall(r"\bfxc16_switch\s*\(", body))
            assert n == (1 if path.name == "fxsetup.c" else 0), (path.name, n)
    # not folded into the first-board-open read: that comes after the pixel format
    assert "fxColor16Switch" not in _function(setup, "fxSetupShadowReset")
    # declared for fxwgl.c / fxapi.c
    drv = _strip_comments(_src("fxdrv.h"))
    assert '#include "fxcolor16.h"' in drv and "extern int fxColor16Switch(void);" in drv


def test_the_log_says_whether_the_switch_ran_and_what_it_did():
    create = _function(_strip_comments(_src("fxapi.c")), "fxMesaCreateContext")
    tc = create.index('"texcompress: RETROGL_TEXCOMPRESS=%s%s')
    c16 = create.index("if (fxColor16Switch() <= 0)")
    assert create.index("fxSetupShadowReset();") < tc < c16
    seg = create[c16:create.index("FX_GAMMA", c16)]
    assert '"color16: RETROGL_COLOR16=off' in seg and "fxc16_known ?" in seg, \
        "an unrecognised value must be named in the log"
    assert "else if (!fxc16_asked)" in seg and "no effect on this context's format" in seg
    assert '"color16: RETROGL_COLOR16=1 - a 24/32-bit pixel-format request' in seg
    assert "fxc16_asked, fxc16_to16, fxc16_last_bpp" in seg


def test_the_board_open_map_is_fxapis_switch():
    """the native test turns a format's colour depth into the Glide pixel format
    the board is opened with: 16 -> RGB_565 (AA_n_RGB_565), 32 -> ARGB_8888"""
    create = _function(_strip_comments(_src("fxapi.c")), "fxMesaCreateContext")
    m = re.search(r"switch \(fxMesa->colDepth = colDepth\) \{", create)
    assert m
    body = _braced(create, m.end() - 1)
    fork, pending = {}, []
    # the outer cases (colour depth) are the least indented; the inner fsaa
    # cases are read inside each outer case's text
    cases = list(re.finditer(r"^([ \t]*)case (\d+):", body, re.M))
    outer = [c for c in cases if len(c.group(1)) == min(len(x.group(1)) for x in cases)]
    for k, c in enumerate(outer):
        col = int(c.group(2))
        text = body[c.end():outer[k + 1].start() if k + 1 < len(outer) else len(body)]
        pending.append(col)
        fmts = dict(re.findall(r"case (\d):\s*pixFmt = (\w+);", text))
        dflt = re.search(r"default:\s*pixFmt = (\w+);", text)
        if dflt:
            for c in pending:
                fork[c] = {"8": fmts["8"], "4": fmts["4"], "2": fmts["2"], "1": dflt.group(1)}
            pending = []
    native = {}
    glide = _function(_strip_comments(_native()), "glide_pixfmt")
    for cases, ret in re.findall(r"((?:case \d+:\s*)+)return ([^;]+);", glide):
        got = dict(re.findall(r'fsaa == (\d) \? "(\w+)"', ret))
        got["1"] = re.findall(r'"(\w+)"', ret)[-1]
        for c in re.findall(r"case (\d+):", cases):
            native[int(c)] = got
    assert set(fork) == {15, 16, 24, 32} and fork == native, (fork, native)
    assert fork[16]["1"] == "GR_PIXFMT_RGB_565" and fork[32]["1"] == "GR_PIXFMT_ARGB_8888"


def test_the_table_and_the_system_icd_route_are_untouched():
    """RETROGL_COLOR16 changes the remap only: the six formats, what each one
    is described as, the count offered and the Drv* front end are 0.1.89's"""
    old = _strip_comments(_git_show(BASELINE, "src/mesa/drivers/glide/fxwgl.c"))
    new = _strip_comments(_src("fxwgl.c"))
    for fn in ("pfd_tablen", "wglDescribePixelFormat", "wglSetPixelFormat", "wglGetPixelFormat"):
        assert _ws(_function(new, fn)) == _ws(_function(old, fn)), fn
    table = r"static struct __pixelformat__ pix\[\] = \{"
    assert _ws(_braced(new, re.search(table, new).end() - 1)) == \
        _ws(_braced(old, re.search(table, old).end() - 1))
    assert _src("fxicd.c") == _git_show(BASELINE, "src/mesa/drivers/glide/fxicd.c")
