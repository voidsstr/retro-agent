"""voodoo-cleanroom ICD 0.1.98 FXT1 encoder: native/fxt1e_pin.h is the fork's
encoder text, verbatim.

native/test_fxt1_encoder.c tests the pin, not the fork, because the fork's
texcompress_fxt1.c needs Mesa's headers and assumes a 32-bit `unsigned long`;
the encoder block (FXT1E-BEGIN .. FXT1E-END) is self-contained and 64-bit
clean so it can be pinned exactly. This keeps the two the same text whenever a
retro3dfx-gl clone carrying the block is present (branch retro3dfx-098-fxt1 or
later), and skips loudly otherwise.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PIN = ROOT / "tests/native/fxt1e_pin.h"
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl"))
BEGIN, END = "/* FXT1E-BEGIN", "/* FXT1E-END */"


def _block(text):
    a = text.index(BEGIN)
    b = text.index(END) + len(END)
    return text[a:b]


def _fork_source():
    for d in CANDIDATES:
        f = d / "src/mesa/main/texcompress_fxt1.c"
        if f.is_file():
            t = f.read_text(encoding="latin-1")
            if BEGIN in t and END in t:
                return f, t
    return None, None


def test_the_pin_carries_one_whole_encoder_block():
    t = PIN.read_text(encoding="latin-1")
    assert t.count(BEGIN) == 1 and t.count(END) == 1
    blk = _block(t)
    for name in ("fxt1e_encode_block", "fxt1e_fit", "fxt1e_mixed", "fxt1e_hi", "fxt1e_chroma"):
        assert name in blk, name
    # 64-bit clean: no `unsigned long` word or address arithmetic inside
    assert "unsigned long" not in blk


def test_the_pin_is_the_forks_encoder_verbatim():
    f, t = _fork_source()
    if f is None:
        pytest.skip("no retro3dfx-gl clone carrying the FXT1E block (branch retro3dfx-098-fxt1) - "
                    "pin NOT compared with the fork")
    assert _block(PIN.read_text(encoding="latin-1")) == _block(t), (
        f"{PIN} differs from {f}: re-pin it (sed -n '/FXT1E-BEGIN/,/FXT1E-END/p')")
