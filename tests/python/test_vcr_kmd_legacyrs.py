"""vcr-kmd Direct3D HAL: DirectX 5 texture render states reach stage 0.

The mapping itself is tests/native/test_vcr_kmd_legacyrs.c. This pins the
WIRING in the true source: set_rs (every D3DDP2OP_RENDERSTATE goes through it)
must hand each state to vcr_legacy_rs_to_tss and write the result into stage 0
(c->tss) and mark the context dirty - before 2026-12-05 it did neither, and
Jedi Knight drew point-sampled on .124."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "voodoo-cleanroom/vcr-kmd/display/vcrdd_d3d.c"


def _func(text, sig):
    i = text.index(sig)
    j = text.index("\n}\n", i)
    return text[i:j]


def test_set_rs_maps_legacy_texture_states_onto_stage0():
    s = SRC.read_text(encoding="utf-8", errors="replace")
    assert '#include "../include/vcr_legacyrs.h"' in s
    f = _func(s, "static void set_rs(")
    assert "vcr_legacy_rs_to_tss(st, v," in f
    assert re.search(r"c->tss\[ts_st\[k\]\] = ts_v\[k\];", f)
    assert "c->dirty = 1;" in f.split("vcr_legacy_rs_to_tss", 1)[1]
    # bounded: a mapped index past the stage array is never written
    assert "ts_st[k] < TSS_MAX" in f


def test_the_render_state_op_still_goes_through_set_rs():
    s = SRC.read_text(encoding="utf-8", errors="replace")
    walk = _func(s, "static HRESULT walk(")
    assert "case D3DNTDP2OP_RENDERSTATE:" in walk
    assert "set_rs(w, rd(p + i * 8), rd(p + i * 8 + 4), rstates);" in walk
