"""vcr-kmd: tiled render targets through private shadows (Diag\\D3DFeat bit 0).

The decisions are include/vcr_tiledrt.h's (tests/native/test_vcr_kmd_tiledrt.c);
this file pins the WIRING in the true sources: the switch reaches the display
DLL, the 3D engine draws into the shadow at the tiled stride, and every other
reader or writer of the surface - the video processor (Flip), the CPU (Lock),
the 2D engine (Blt) - finds the linear block current first. Each assertion
fails if its hook is removed or moved after the thing it guards.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"


def _read(rel):
    return (KMD / rel).read_text(encoding="latin-1")


def _code(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    i = src.index(sig)
    return src[i:src.index("\n}\n", i) + 3]


IOH = _read("include/vcr_ioctl.h")
MPC = _code(_read("miniport/vcrmp.c"))
D2D = _code(_read("display/vcrdd_2d.c"))
D3D = _code(_read("display/vcrdd_d3d.c"))
DDR = _code(_read("display/vcrdd_ddraw.c"))
TRT = _code(_read("display/vcrdd_trt.c"))


def test_the_switch_is_d3dfeat_bit_0_read_at_boot_and_armed_on_vsa100_only():
    assert re.search(r"#define VCR_D3DFEAT_TILEDRT\s+0x1u\b", IOH)
    # IMPLEMENTED names bit 0 (bit 1, the profile counters, joined it 2026-12-07)
    assert re.search(r"#define VCR_D3DFEAT_IMPLEMENTED\s+\(VCR_D3DFEAT_TILEDRT \| VCR_D3DFEAT_PROF\)", IOH)
    assert 'x->d3dfeat = VcrDiagGet(L"D3DFeat", 0);' in MPC
    assert "v->d3dfeat = x->d3dfeat;" in MPC
    init = _fn(D2D, "void VcrDd2dInit(")
    arm = "pd->trt = pd->napalm && (feat & VCR_D3DFEAT_TILEDRT) ? 1 : 0;"
    assert init.index("pd->trt = 0;") < init.index("IOCTL_VCR_INFO") < \
        init.index("feat = VCR_INFO_HAS(info, d3dfeat) ? info.d3dfeat : 0;") < init.index(arm)
    assert "display/vcrdd_trt.c" in _read("Makefile")


def test_the_3d_engine_draws_the_shadow_at_the_tiled_stride():
    tof = _fn(D3D, "static ULONG target_of(")
    i_lab, i_trt = tof.index("if (g_vcr_lab)"), tof.index("else if (c->pd->trt) {")
    assert i_lab < i_trt                                  # never both: the lab, or the shadows
    branch = tof[i_trt:]
    assert "VcrDdTrtShadow(c->pd, c->rt, rtb / 8, 0, &sh, &tiles)" in branch
    assert branch.index("t->rt_off = sh;") < branch.index("t->col_word = VCR_BS_TILED | tiles;")
    # the Z is tiled ONLY beside a tiled colour buffer - nested in the colour's
    # branch (a tiled Z under a linear colour buffer drew 2/42 windowed checks
    # right on .124, 2026-12-06)
    assert branch.index("t->col_word = VCR_BS_TILED | tiles;") < \
        branch.index("            if (t->z_on && VcrDdTrtShadow(c->pd, c->zb, zb / 8, 1, &sh, &tiles))")
    assert branch.index("t->z_off = sh;") < branch.index("t->aux_word = VCR_BS_TILED | tiles;")


def test_every_draw_call_brings_the_shadow_up_to_date_before_its_first_write():
    chk = _fn(D3D, "static void trt_check(")
    assert chk.index("if (w->trt_ok)") < chk.index("w->trt_ok = 1;") < chk.index("if (!c->pd->trt)")
    assert "VcrDdTrtUse(c->pd, (ULONG)c->rt->lpGbl->fpVidMem, VCR_TRT_USE_DRAW);" in chk
    # a Z drawn linear this call (beside a linear colour buffer) is a write to
    # its linear block: the shadow's image first, the linear copy newer after
    assert re.search(r"VcrDdTrtUse\(c->pd, \(ULONG\)c->zb->lpGbl->fpVidMem,\s*"
                     r"c->target\.aux_word \? VCR_TRT_USE_DRAW : VCR_TRT_USE_BLT_DST\);", chk)
    prep = _fn(D3D, "static BOOL prepare(")
    assert prep.index("if (!w->drawable)") < prep.index("trt_check(w);") < \
        prep.index("flip_check(w);") < prep.index("if (!baseline(w))")
    clr = _fn(D3D, "static void clear_rects(")
    assert clr.index("trt_check(w);") < clr.index("baseline(w)") < clr.index("VcrDd3dClear(")
    srt = D3D[D3D.index("case D3DNTDP2OP_SETRENDERTARGET:"):D3D.index("case D3DNTDP2OP_CLEAR:")]
    assert srt.index("target_of(c);") < srt.index("w->trt_ok = 0;")
    walk = D3D[D3D.index("typedef struct dp2walk {"):D3D.index("} dp2walk;")]
    assert re.search(r"\bint\s+trt_ok;", walk)


def test_flip_lock_and_blt_find_the_linear_block_current():
    flip = _fn(DDR, "static DWORD APIENTRY Dd_Flip(")
    assert flip.index("VcrDd2dSync(pd);") < flip.index("VcrDdTrtUse(pd, off, VCR_TRT_USE_FLIP_TO);") < \
        flip.index("rc = flip_to(pd, off);")
    lock = _fn(DDR, "static DWORD APIENTRY Dd_Lock(")
    assert lock.index("p->ddRVal = DDERR_WASSTILLDRAWING;") < lock.index("VcrDdTrtUse(pd,") < \
        lock.index("VcrDd2dSync(pd);")
    assert "(p->dwFlags & DDLOCK_READONLY) ? VCR_TRT_USE_LOCK_RO : VCR_TRT_USE_LOCK" in lock
    blt = _fn(DDR, "static DWORD APIENTRY Dd_Blt(")
    assert blt.index("VCR_TRT_USE_BLT_SRC") < blt.index("if (p->dwFlags & ~ok_flags)")
    assert blt.index("VCR_TRT_USE_BLT_DST") < blt.index("if (p->dwFlags & ~ok_flags)")
    # a destination that is the old front of a pending flip is refused, not resolved into
    assert re.search(r"if \(d && d->lpGbl && !\(\(ULONG\)d->lpGbl->fpVidMem == pd->flip_from && "
                     r"!flip_done\(pd\)\)\)\s*VcrDdTrtUse", blt)


def test_the_shadows_go_with_their_surfaces_their_heap_and_their_context():
    dsf = _fn(DDR, "static DWORD APIENTRY Dd_DestroySurface(")
    assert "VcrDdTrtForget(pd, (ULONG)p->lpDDSurface->lpGbl->fpVidMem);" in dsf
    assert re.search(r"if \(pd->trt && p->lpDDSurface", dsf)
    ddd = _fn(DDR, "VOID APIENTRY DrvDisableDirectDraw(")
    assert "VcrDdTrtPdevGone(pd);" in ddd
    ctx = _fn(D3D, "static void ctx_free(")
    assert ctx.index("VcrDd2dSync(c->pd);") < ctx.index("VcrDdTrtCtxGone(c->pd,")
    # a context's end resolves every shadow newer than its block
    gone = _fn(TRT, "void VcrDdTrtCtxGone(")
    assert "g_trt[i].state == VCR_TRT_SHADOW" in gone and "VCR_TRT_USE_LOCK_RO" in gone


def test_a_new_shadow_is_4k_aligned_and_starts_from_the_blocks_contents():
    sh = _fn(TRT, "BOOL VcrDdTrtShadow(")
    assert "if (!pd->trt || g_vcr_lab || !eligible(s, bytespp, is_z))" in sh
    assert "al.dwStartAlignment = VCR_TILE_PAGE;" in sh
    assert "((ULONG)base & (VCR_TILE_PAGE - 1))" in sh            # misaligned: freed, refused
    assert "e->state = VCR_TRT_LINEAR;" in sh                     # the first draw copies it in
    el = _fn(TRT, "static BOOL eligible(")
    assert "return (caps & DDSCAPS_ZBUFFER) != 0;" in el
    assert "return (caps & DDSCAPS_FLIP) && !(caps & DDSCAPS_TEXTURE);" in el
    use = _fn(TRT, "void VcrDdTrtUse(")
    assert "what = vcr_trt_need(e->state, use, &next);" in use and "e->state = next;" in use
    cp = _fn(TRT, "static BOOL copy(")
    assert cp.index("VcrDd2dSync(pd);") < cp.index("VcrDd2dCopyTiled(") < cp.rindex("VcrDd2dSync(pd);")


def test_the_2d_copy_puts_the_tiled_words_on_the_shadows_side():
    cp = _fn(D2D, "BOOL VcrDd2dCopyTiled(")
    assert "(tiled_off & 0xfffu)" in cp                            # a shadow on a page, or refused
    assert "tbase = vcr_trt_2d_base(tiled_off);" in cp
    assert "tfmt = vcr_trt_2d_format(tiles, fmt_bits(bytespp));" in cp
    # the resolve (to_linear) reads the tiled shadow and writes the linear block
    assert "wr(pd, G_DSTBASE, to_linear ? lbase : tbase);" in cp
    assert "wr(pd, G_SRCBASE, to_linear ? tbase : lbase);" in cp
    assert "wr(pd, G_SRCFORMAT, to_linear ? tfmt : lfmt);" in cp
