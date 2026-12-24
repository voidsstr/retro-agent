"""The ICD's quality defaults and alpha pixel formats (fork voidsstr/retro3dfx-gl 007a478, the
0.1.20-0.1.21 review round, and 942514e, 0.1.22; 2026-07-18; clean-room lane, README 15.2).

007a478:
* gamma: fxMesaCreateContext loads a pow(1/g) ramp once the board is open, g = FX_GAMMA or 1.3
  ("1.0" or below 0.1 = no ramp), and marks the context haveDefaultGamma; fxMesaDestroyContext
  loads the identity ramp back before it closes the board (the DAC ramp is global);
* dither: grDitherMode(GR_DITHER_4x4) after the open unless FX_DITHER=0 (Glide resets to 2x2
  and Mesa sets 4x4 only on a glEnable(GL_DITHER) transition: REVIEW-FINDINGS.md A2);
* pixel formats: pfd_tablen() shows a pre-Napalm board 4 formats, not 2: the two RGB565 and the
  two ARGB1555 ones (1 alpha bit), never the 32-bit ARGB8888 pair.

942514e (0.1.22): with 4 formats shown, wglChoosePixelFormat's 24/32-bit remap, which tested
`qt_valid_pix > 2`, took a Voodoo 3 for a 32-bit card and set a 24/32-bit request to 32 bits;
Quake II at 640x480 fell to 76.8 fps (README 15.2). The remap tests the board type instead
(fxMesaSelectCurrentBoard(0) >= GR_SSTTYPE_Voodoo4): 95.4/96.7. Since 0.1.90 the board-type
flag is handed to fxcolor16.h's fxc16_color_bits(), which still returns 16 for a pre-Napalm board
(CHANGELOG 0.1.90: "0.1.22 only changed its board test").

Read at the deployed ICD (0.1.100, fork master 0faa1de: .124's system ICD since 2026-12-20,
README 1 and 15.1) and at fork_source_support.PENDING_ICD_PIN_REF (0.1.104, passed its gate, not
deployed) from any fork clone under voodoo-cleanroom/build/ that holds them (git show only);
SKIPS loudly when none does. test_the_checks_fail_before_each_fix runs them on each fix's parent.
"""
import functools
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
from fork_source_support import strip_comments  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
GL = "src/mesa/drivers/glide/"
FXAPI, FXWGL, FXDRV, FXC16 = GL + "fxapi.c", GL + "fxwgl.c", GL + "fxdrv.h", GL + "fxcolor16.h"

DEPLOYED = "0faa1ded009f91e42be8eecc34b59b5fd969ff3f"   # ICD 0.1.100, .124's system ICD
PINS = {"0.1.100-deployed": DEPLOYED, "0.1.104-pending": fss.PENDING_ICD_PIN_REF}
QUALITY = "007a4787de168bd9c06c9675ff923f8d58b6c48e"     # gamma 1.3, 4x4 dither, ARGB1555 shown
QUALITY_PARENT = "4933026d7392bcefe8e7e076b7fdef3f3d51ae26"
REMAP = "942514e5a7d8bd22a24702930efa424f6a8a9f23"       # 0.1.22, parent = QUALITY


def _block(text, brace):
    """text[brace:] up to the brace matching text[brace] (a '{'); string literals skipped."""
    depth, k, n = 0, brace, len(text)
    while k < n:
        ch = text[k]
        if ch in "\"'":
            k += 1
            while k < n and text[k] != ch:
                k += 2 if text[k] == "\\" else 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[brace:k + 1]
        k += 1
    return None


def _after(text, pattern, flags=0):
    """The braced block that opens at the end of `pattern`'s first match; None without one."""
    m = re.search(pattern + r"\s*\{", text, flags)
    return _block(text, m.end() - 1) if m else None


def check_gamma_dither(fxapi, fxdrv):
    """007a478's gamma and dither invariant; the problems found, [] when there are none."""
    t = strip_comments(fxapi)
    probs = []
    if not re.search(r"\bGLboolean\s+haveDefaultGamma\s*;", strip_comments(fxdrv)):
        probs.append("fxdrv.h's context has no haveDefaultGamma flag")
    cc = _after(t, r"^fxMesaCreateContext\s*\([^;{]*?\)", re.M)
    if cc is None:
        return probs + ["no fxMesaCreateContext() definition"]
    opens = [m.start() for m in re.finditer(r"\bfxMesa->glideContext\s*=\s*grSstWinOpen(Ext)?\s*\(", cc)]
    last_open = max(opens) if opens else None
    if last_open is None:
        probs.append("fxMesaCreateContext opens no board")
    gm = re.search(r'\bconst\s+char\s*\*\s*gs\s*=\s*getenv\s*\(\s*"FX_GAMMA"\s*\)\s*;\s*'
                   r"double\s+g\s*=\s*gs\s*\?\s*atof\s*\(\s*gs\s*\)\s*:\s*1\.3\s*;", cc)
    if gm is None:
        probs.append("no default gamma: g = FX_GAMMA or 1.3 is not read (pre-0.1.20)")
    else:
        if last_open is not None and gm.start() < last_open:
            probs.append("the gamma ramp is computed before the board is open")
        ramp = _after(cc[gm.end():], r"if\s*\(\s*g\s*>=\s*0\.1\s*&&\s*g\s*!=\s*1\.0\s*\)")
        if ramp is None:
            probs.append("the ramp is not skipped for g = 1.0 or g < 0.1")
        else:
            if not re.search(r"\bpow\s*\(\s*\(\s*double\s*\)\s*idx\s*/\s*255\.0\s*,\s*1\.0\s*/\s*g\s*\)", ramp):
                probs.append("the ramp is not pow(idx / 255, 1 / g)")
            if not re.search(r"\bgrLoadGammaTable\s*\(\s*n\s*,\s*rr\s*,\s*gg\s*,\s*bb\s*\)\s*;", ramp):
                probs.append("the ramp is never loaded (grLoadGammaTable)")
            if not re.search(r"\bfxMesa->haveDefaultGamma\s*=\s*GL_TRUE\s*;", ramp):
                probs.append("a loaded ramp does not set haveDefaultGamma")
    dm = _after(cc, r'if\s*\(\s*!\s*getenv\s*\(\s*"FX_DITHER"\s*\)\s*\|\|\s*'
                    r'atoi\s*\(\s*getenv\s*\(\s*"FX_DITHER"\s*\)\s*\)\s*!=\s*0\s*\)')
    if dm is None or not re.search(r"\bgrDitherMode\s*\(\s*GR_DITHER_4x4\s*\)\s*;", dm):
        probs.append("no forced 4x4 dither unless FX_DITHER=0 (pre-0.1.20)")
    elif last_open is not None and cc.find(dm) < last_open:
        probs.append("the dither mode is set before the board is open")
    dc = _after(t, r"^fxMesaDestroyContext\s*\(\s*fxMesaContext\s+fxMesa\s*\)", re.M)
    if dc is None:
        return probs + ["no fxMesaDestroyContext() definition"]
    rest = _after(dc, r"if\s*\(\s*fxMesa->haveDefaultGamma\s*\)")
    if rest is None:
        probs.append("fxMesaDestroyContext never puts the identity ramp back")
    else:
        if not (re.search(r"\brr\s*\[\s*i\s*\]\s*=\s*gg\s*\[\s*i\s*\]\s*=\s*bb\s*\[\s*i\s*\]\s*=\s*\(\s*FxU32\s*\)\s*idx\s*;",
                          rest) and re.search(r"\bgrLoadGammaTable\s*\(\s*n\s*,\s*rr\s*,\s*gg\s*,\s*bb\s*\)\s*;", rest)):
            probs.append("the ramp restored at destroy is not the identity")
        close = re.search(r"\bgrSstWinClose\s*\(", dc)
        if close is None or dc.find(rest) > close.start():
            probs.append("the identity ramp is not loaded before grSstWinClose")
    return probs


def _pix_entries(t):
    m = re.search(r"\bstatic\s+struct\s+__pixelformat__\s+pix\s*\[\s*\]\s*=\s*\{", t)
    blk = _block(t, m.end() - 1) if m else None
    if blk is None:
        return []
    out, depth, start = [], 0, 0
    for i, ch in enumerate(blk[1:-1]):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(blk[1:-1][start:i + 1])
    return out


def _attrib(entry, name):
    """The value an FXMESA_* attribute takes in one pix[] entry; 0 when it is not there."""
    m = re.search(name + r"\s*,\s*(\d+)", entry)
    return int(m.group(1)) if m else 0


def check_alpha_formats(fxwgl):
    """007a478's pixel-format invariant; the problems found, [] when there are none."""
    t = strip_comments(fxwgl)
    tl = _after(t, r"\bstatic\s+int\s+pfd_tablen\s*\(\s*void\s*\)")
    n = re.search(r"\(\s*fxMesaSelectCurrentBoard\s*\(\s*0\s*\)\s*<\s*GR_SSTTYPE_Voodoo4\s*\)\s*\?\s*(\d+)\s*:\s*"
                  r"sizeof\s*\(\s*pix\s*\)\s*/\s*sizeof\s*\(\s*pix\s*\[\s*0\s*\]\s*\)", tl or "")
    if n is None:
        return ["pfd_tablen() does not pick the pre-Napalm table length by board type"]
    shown = int(n.group(1))
    entries = _pix_entries(t)
    if len(entries) < shown:
        return [f"pix[] has {len(entries)} formats, fewer than the {shown} a pre-Napalm board is shown"]
    probs = []
    if shown != 4:
        probs.append(f"a pre-Napalm board is shown {shown} formats, want 4: RGB565 x2 + ARGB1555 x2")
    depth = [_attrib(e, "FXMESA_COLORDEPTH") for e in entries[:shown]]
    alpha = [_attrib(e, "FXMESA_ALPHA_SIZE") for e in entries[:shown]]
    if not any(a > 0 for a in alpha):
        probs.append("a pre-Napalm board is shown no format with alpha: an app asking for alpha gets none "
                     "(pre-0.1.20)")
    if not any(d == 15 and a == 1 for d, a in zip(depth, alpha)):
        probs.append("no ARGB1555 format (15-bit colour, 1 alpha bit) among the pre-Napalm formats")
    if any(d == 32 for d in depth):
        probs.append("a pre-Napalm board is shown a 32-bit format it does not have")
    return probs


def check_remap(fxwgl, fxcolor16):
    """942514e's invariant; the problems found, [] when there are none. `fxcolor16` is the text of
    fxcolor16.h at the same ref, or None where the ref has none."""
    t = strip_comments(fxwgl)
    cp = _after(t, r"\bwglChoosePixelFormat\s*\(\s*HDC\s+hdc\s*,\s*const\s+PIXELFORMATDESCRIPTOR\s*\*\s*ppfd\s*\)")
    blk = _after(cp or "", r"if\s*\(\s*\(\s*pfd\.cColorBits\s*==\s*24\s*\)\s*\|\|\s*\(\s*pfd\.cColorBits\s*==\s*32\s*\)\s*\)")
    if blk is None:
        return ["wglChoosePixelFormat has no 24/32-bit remap"]
    probs = []
    if re.search(r"\bqt_valid_pix\b", blk):
        probs.append("the 24/32-bit remap still judges the card by the table length "
                     "(qt_valid_pix > 2, pre-0.1.22)")
    board = r"\(\s*fxMesaSelectCurrentBoard\s*\(\s*0\s*\)\s*>=\s*GR_SSTTYPE_Voodoo4\s*\)"
    direct = re.search(r"\bpfd\.cColorBits\s*=\s*" + board + r"\s*\?\s*32\s*:\s*16\s*;", blk)
    flag = re.search(r"\b(\w+)\s*=\s*" + board + r"\s*;", blk)
    call = re.search(r"\bpfd\.cColorBits\s*=\s*fxc16_color_bits\s*\(\s*\w+\s*,\s*(\w+)\s*,", blk)
    if direct:
        return probs
    if not (flag and call and call.group(1) == flag.group(1)):
        return probs + ["the 24/32-bit remap does not test the board type "
                        "(fxMesaSelectCurrentBoard(0) >= GR_SSTTYPE_Voodoo4)"]
    f = _after(strip_comments(fxcolor16 or ""),
               r"\bfxc16_color_bits\s*\(\s*int\s+\w+\s*,\s*int\s+napalm\s*,\s*int\s+\w+\s*,\s*int\s+\w+\s*\)")
    if f is None or not re.search(r"if\s*\(\s*!\s*napalm\s*\)\s*return\s+16\s*;", f):
        probs.append("fxc16_color_bits() does not give a pre-Napalm board 16-bit colour")
    return probs


def _clones():
    out, seen = [], set()
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if b.is_dir():
            for c in sorted(b.iterdir()):
                if (c / ".git").exists() and c.resolve() not in seen:
                    seen.add(c.resolve())
                    out.append(c)
    return out


@functools.lru_cache(maxsize=None)
def _clone_with(*refs):
    return next((c for c in _clones() if all(fss.has_ref(c, r) for r in refs)), None)


def _need(*refs):
    if not all(refs):
        pytest.skip("fork_source_support.PENDING_ICD_PIN_REF names no pending ICD - nothing to check there")
    c = _clone_with(*refs)
    if c is None:
        pytest.skip(f"no retro3dfx-gl clone under {CR / 'build'} or {fss.MAIN_CR / 'build'} holds "
                    f"{', '.join(refs)} - the ICD's gamma/dither/pixel-format defaults were NOT checked there")
    return c


def _show_opt(c, ref, path):
    try:
        return fss.show(c, ref, path)
    except FileNotFoundError:
        return None


@pytest.mark.parametrize("pin", sorted(PINS))
def test_gamma_and_dither_defaults(pin):
    ref = PINS[pin]
    c = _need(ref, QUALITY)
    assert fss.is_ancestor(c, QUALITY, ref), f"{QUALITY[:7]} is not in {pin} {ref}"
    problems = check_gamma_dither(fss.show(c, ref, FXAPI), fss.show(c, ref, FXDRV))
    assert problems == [], f"{pin} {ref}: {problems}"


@pytest.mark.parametrize("pin", sorted(PINS))
def test_a_pre_napalm_board_is_offered_argb1555(pin):
    ref = PINS[pin]
    c = _need(ref, QUALITY)
    problems = check_alpha_formats(fss.show(c, ref, FXWGL))
    assert problems == [], f"{pin} {ref}: {problems}"


@pytest.mark.parametrize("pin", sorted(PINS))
def test_the_24_32_bit_remap_tests_the_board_type(pin):
    ref = PINS[pin]
    c = _need(ref, REMAP)
    assert fss.is_ancestor(c, REMAP, ref), f"0.1.22 ({REMAP[:7]}) is not in {pin} {ref}"
    problems = check_remap(fss.show(c, ref, FXWGL), _show_opt(c, ref, FXC16))
    assert problems == [], f"{pin} {ref}: {problems}"


def test_the_checks_fail_before_each_fix():
    """4933026 (007a478's parent) has no default gamma, no forced dither and shows a Voodoo 3 two
    formats; 007a478 (942514e's parent) remaps by `qt_valid_pix > 2`. The fix commits pass."""
    c = _need(QUALITY_PARENT, QUALITY, REMAP)
    before = check_gamma_dither(fss.show(c, QUALITY_PARENT, FXAPI), fss.show(c, QUALITY_PARENT, FXDRV))
    assert any("pre-0.1.20" in p and "gamma" in p for p in before), before
    assert any("pre-0.1.20" in p and "dither" in p for p in before), before
    assert any("pre-0.1.20" in p for p in check_alpha_formats(fss.show(c, QUALITY_PARENT, FXWGL)))
    assert check_gamma_dither(fss.show(c, QUALITY, FXAPI), fss.show(c, QUALITY, FXDRV)) == []
    assert check_alpha_formats(fss.show(c, QUALITY, FXWGL)) == []
    before_remap = check_remap(fss.show(c, QUALITY, FXWGL), _show_opt(c, QUALITY, FXC16))
    assert any("pre-0.1.22" in p for p in before_remap), before_remap
    assert check_remap(fss.show(c, REMAP, FXWGL), _show_opt(c, REMAP, FXC16)) == []
