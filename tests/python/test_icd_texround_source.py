"""voodoo-cleanroom ICD 0.1.105 candidate: RETROGL_TEXROUND (fork retro3dfx-gl, branch
retro3dfx-0105-texround 54b8096: src/mesa/main/texround16.h, used by main/texstore.c's
_mesa_texstore_rgb565 / _argb4444 / _argb1555; the switch read in the fx driver's fxsetup.c
fxDoom3ReadSwitches and logged by fxapi.c; clean-room lane, 2026-12-21).

A 16-bit texel is stored as the code whose MSB-replicated expansion is nearest the 8-bit source
(the VSA-100's texture unit and Mesa's own fetch expand that way), instead of the source's top bits.
tests/native/test_icd_texround.c proves the table over every input; this file ties it to the TRUE
source in the fork clone:

* the pin is the fork's texround16.h byte for byte, and the header includes nothing;
* texstore.c defines the switch off (Mesa's packers) and only the glide driver turns it on;
* in each of the three packers, every RND_* call sits in a branch that tests the switch, the
  PACK_COLOR_* branch it replaces is still there (off = 0.1.104), the byte-swapped (_REV) branches
  are untouched, and the tables are filled at the packer's start when the switch is on;
* ARGB1555's alpha bit keeps Mesa's rule (any alpha above 0 is opaque);
* the driver reads RETROGL_TEXROUND once, with fxdm_onoff (on unless 0 or an off word), and logs it.

Skips loudly when no fork clone is at or after the change (icd_fork_history.TEXROUND).
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/"
                   "retro3dfx-gl/src/mesa/drivers/glide"))
PIN = ROOT / "tests" / "native" / "texround16_pin.h"
PACKERS = {"_mesa_texstore_rgb565": ("RND_565", "PACK_COLOR_565", "_mesa_texformat_rgb565"),
           "_mesa_texstore_argb4444": ("RND_4444", "PACK_COLOR_4444", "_mesa_texformat_argb4444"),
           "_mesa_texstore_argb1555": ("RND_1555", "PACK_COLOR_1555", "_mesa_texformat_argb1555")}


def _glide_dir():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import icd_fork_history as ifh

    d, why = ifh.pick_clone(CANDIDATES, ifh.TEXROUND, exists=lambda p: (p / "fxtris.c").is_file(),
                            probe=lambda p: (p.parents[1] / "main" / "texround16.h").is_file())
    if d is None:
        pytest.skip("no retro3dfx-gl clone at or after the RETROGL_TEXROUND change (" + why + ") - "
                    "the ICD 0.1.105 RETROGL_TEXROUND source checks did NOT run")
    return d


def _main():
    return _glide_dir().parents[1] / "main"          # src/mesa/main


def _read(p):
    return p.read_text(encoding="latin-1")


def _function(src, name):
    """The body of a top-level C function, from its name at the start of a line to the brace
    that closes it."""
    m = re.search(r"^" + re.escape(name) + r"\(STORE_PARAMS\)\s*\{", src, re.M)
    assert m, name + " not found in texstore.c"
    i, depth = m.end() - 1, 0
    for j in range(i, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[m.start():j + 1]
    raise AssertionError(name + ": unbalanced braces")


def test_the_pin_is_the_forks_header_byte_for_byte():
    fork = (_main() / "texround16.h").read_bytes()
    assert PIN.read_bytes() == fork, (
        "tests/native/texround16_pin.h is not the fork's texround16.h byte for byte - copy it again")


def test_the_header_includes_nothing():
    assert not re.search(r"^\s*#\s*include", _read(_main() / "texround16.h"), re.M), (
        "texround16.h must stay free of includes: the native test compiles exactly this file")


def test_the_switch_is_off_in_mesa_core():
    src = _read(_main() / "texstore.c")
    assert '#include "texround16.h"' in src
    assert re.search(r"^GLboolean _mesa_texstore_round16 = GL_FALSE;", src, re.M), (
        "Mesa core must default the switch OFF - only the glide driver turns it on")
    assert "extern GLboolean _mesa_texstore_round16;" in _read(_main() / "texstore.h")


@pytest.mark.parametrize("fn", sorted(PACKERS))
def test_each_packer_rounds_only_behind_the_switch_and_keeps_the_old_path(fn):
    rnd, pack, fmt = PACKERS[fn]
    body = _function(_read(_main() / "texstore.c"), fn)
    # the tables are filled at the start, when the switch is on
    head = body[:body.index("ASSERT(")]
    assert re.search(r"if \(_mesa_texstore_round16\)\s*texround_init\(\);", head), (
        fn + ": the rounding tables are not filled at the packer's start")
    # every rounding call sits under an `if` that tests the switch for the plain format
    calls = [m.start() for m in re.finditer(re.escape(rnd) + r"\(", body)]
    assert calls, fn + ": no " + rnd + " call - the switch does nothing in this packer"
    for at in calls:
        branch = body.rfind("if (", 0, at)
        cond = body[branch:body.index("{", branch)]
        assert "_mesa_texstore_round16" in cond and fmt in cond and "_rev" not in cond, (
            fn + ": " + rnd + " is reached by a branch that does not test the switch: " + cond)
    # the off path (Mesa's truncation, as 0.1.104) is still there, and the _REV path untouched
    assert re.search(r"else if \(dstFormat == &" + re.escape(fmt) + r"\)", body), (
        fn + ": the truncating branch for the plain format is gone - RETROGL_TEXROUND=0 must be 0.1.104")
    assert body.count(pack + "(") == len(calls), (
        fn + ": the truncating " + pack + " calls must stay, one beside each rounding call")
    assert body.count(pack + "_REV(") == len(calls), (
        fn + ": the byte-swapped " + pack + "_REV path changed - this driver never chooses it")


def test_1555_alpha_keeps_mesas_rule_and_colour_widths_are_right():
    src = _read(_main() / "texstore.c")
    m = re.search(r"#define RND_1555\(.*?\n(?:.*\\\n)*.*\n", src)
    assert m, "RND_1555 not found"
    assert "((A) ? 0x8000 : 0)" in m.group(0), (
        "ARGB1555's alpha bit must keep Mesa's any-alpha-is-opaque rule (coverage is the game's)")
    assert "texround_lut5[R] << 10" in m.group(0) and "texround_lut5[B]" in m.group(0)
    m565 = re.search(r"#define RND_565\(.*?\n(?:.*\\\n)*.*\n", src).group(0)
    assert "texround_lut5[R] << 11" in m565 and "texround_lut6[G] << 5" in m565
    m4444 = re.search(r"#define RND_4444\(.*?\n(?:.*\\\n)*.*\n", src).group(0)
    assert "texround_lut4[A] << 12" in m4444 and "texround_lut4[R] << 8" in m4444
    fill = re.search(r"static void\s*texround_init\(void\)\s*\{.*?\n\}", src, re.S).group(0)
    for bits in (4, 5, 6):
        assert "texround16_fill(texround_lut%d, %d);" % (bits, bits) in fill


def test_the_driver_reads_the_switch_once_with_fxdm_onoff_and_logs_it():
    g = _glide_dir()
    setup = _read(g / "fxsetup.c")
    read = re.search(r"void\s*fxDoom3ReadSwitches\(void\)\s*\{.*?\n\}", setup, re.S)
    assert read, "fxDoom3ReadSwitches not found"
    assert re.search(r"_mesa_texstore_round16\s*=\s*fxdm_onoff\(getenv\(\"RETROGL_TEXROUND\"\),\s*"
                     r"&fxtexrnd_known\)\s*==\s*FXDM_ON", read.group(0)), (
        "RETROGL_TEXROUND must be read in fxDoom3ReadSwitches with fxdm_onoff (on unless 0 or an off word)")
    assert setup.count('getenv("RETROGL_TEXROUND")') == 1
    api = _read(g / "fxapi.c")
    assert 'rgl_log("texround: RETROGL_TEXROUND=%d%s (texround16.h)' in api, (
        "the switch's setting must be in the ICD log")
