/* test_vcr_kmd_d3dseq.c - TRUE-SOURCE test of the 3D register writes the
 * vcr-kmd display driver makes (voodoo-cleanroom/vcr-kmd/include/vcr_3dseq.h,
 * written by display/vcrdd_3d.c VcrDd3dTarget and display/vcrdd_2d.c
 * VcrDdGlideReset3d) and of the target rules they rest on (vcr_rtfmt.h).
 *
 * The hardening of the 32 bpp render targets (commit 5be6a59) before any
 * deploy to the V5 6000 on .124 (2026-09-27, 4a9793b + its review), none of
 * it run on silicon yet:
 *   - a 32 bpp target writes stencilMode = stencilOp = 0 after renderMode:
 *     the stencil byte of a 32 bpp aux buffer is live, and nothing in vcr-kmd
 *     ever wrote those registers - a Glide/OpenGL session's stencil state
 *     would fail or overwrite every D3D pixel;
 *   - EVERY 16 bpp TARGET IS THE OLD SEQUENCE, write for write: a
 *     Banshee/Voodoo3 target is the 6 writes it always was, a VSA-100 16 bpp
 *     target the 7 it was proven with (40/40 on .124), whatever Diag\D3D32
 *     says (4a9793b added the stencil pair there too - new traffic on the
 *     proven lane with no switch);
 *   - 32 bpp is programmed only with Diag\D3D32 (rt32) - master offered it on
 *     every VSA-100 - and a format that is neither 16 nor 32 is refused on
 *     every chip (master wrote renderMode 16 bpp for a REFUSED target);
 *   - the Z buffer must fit the target (offset, pitch, size) - master took
 *     any attached Z, and a Z not in video memory put the aux buffer at 0 -
 *     and the target's own pitch obeys the same rule (DP2 refused an
 *     unaligned target, Clear2 fastfilled it, ContextCreate accepted it);
 *   - GUID_ZPixelFormats follows the RENDER depths: D16 always, the 32-bit
 *     pair beside it with D3D32 (4a9793b followed the desktop and dropped D16
 *     at a 32 bpp desktop - the proven 16 bpp fullscreen device's Z);
 *   - the Glide release reset: chipMask ALL first (4a9793b: 1), chip 0's
 *     sliCtrl = 0 right after it (the miniport's SLI disable writes it with
 *     no chipMask first), Glide's 12-NOP 2PPC flush, then combineMode,
 *     aaCtrl, stencil - never renderMode, never a non-zero sliCtrl;
 *   - and (third review, 2026-09-27) that reset writes NOTHING unless the
 *     chip reads idle first - VcrDd2dSync's rule, 3 reads in a row - and
 *     Glide's command FIFO is off (4a9793b queued its writes straight into
 *     whatever state the kernel's mode set left, STILL BUSY included);
 *   - video-memory offset 0 is a place, not "none": a Z the heap put at 0 is
 *     a Z (4a9793b refused it and failed ContextCreate for it).
 * Offsets were computed with offsetof() over the GPL h5 h3regs.h SstRegs
 * (tests/python/test_vcr_kmd_d3d.py re-computes them when the clone is here).
 */
#include <string.h>
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_3dseq.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_tiled.h"   /* the tiled buffer lab */

/* what VcrDd3dTarget wrote before this change (5be6a59), for a 16 bpp target
 * at rt_off/rt_pitch with a Z at z_off/z_pitch, width x height */
static unsigned old_target(unsigned napalm, vcr_regw *w, unsigned rt_off, unsigned rt_pitch,
                           unsigned z_off, unsigned z_pitch, unsigned width, unsigned height)
{
    unsigned n = 0;
    if (napalm) {
        w[n].off = 0x1e0; w[n++].val = 0x001e0000;           /* RM_16BPP | RM_RGBA_WRITE */
    }
    w[n].off = 0x1ec; w[n++].val = rt_off;
    w[n].off = 0x1f0; w[n++].val = rt_pitch & 0x3fff;
    w[n].off = 0x1f4; w[n++].val = z_off;
    w[n].off = 0x1f8; w[n++].val = (z_pitch ? z_pitch : rt_pitch) & 0x3fff;
    w[n].off = 0x118; w[n++].val = width & 0xfff;
    w[n].off = 0x11c; w[n++].val = height & 0xfff;
    return n;
}

/* what 4a9793b's vcr_3d_target_seq wrote: the stencil pair on EVERY
 * VSA-100 target, 16 bpp included - the defect the review found */
static unsigned rev_4a9793b_target(unsigned napalm, unsigned fmt, vcr_regw *w, unsigned rt_off,
                                   unsigned rt_pitch, unsigned z_off, unsigned z_pitch,
                                   unsigned width, unsigned height)
{
    unsigned n = 0;
    if (napalm) {
        w[n].off = 0x1e0; w[n++].val = fmt == 32 ? 0x001e0002u : 0x001e0000u;
        w[n].off = 0x1e4; w[n++].val = 0;
        w[n].off = 0x1e8; w[n++].val = 0;
    }
    w[n].off = 0x1ec; w[n++].val = rt_off;
    w[n].off = 0x1f0; w[n++].val = rt_pitch & 0x3fff;
    w[n].off = 0x1f4; w[n++].val = z_off;
    w[n].off = 0x1f8; w[n++].val = (z_pitch ? z_pitch : rt_pitch) & 0x3fff;
    w[n].off = 0x118; w[n++].val = width & 0xfff;
    w[n].off = 0x11c; w[n++].val = height & 0xfff;
    return n;
}

static int same(const vcr_regw *a, const vcr_regw *b, unsigned n)
{
    unsigned i;
    for (i = 0; i < n; i++)
        if (a[i].off != b[i].off || a[i].val != b[i].val)
            return 0;
    return 1;
}

TEST(the_offsets_are_the_gpl_headers) {
    /* offsetof(SstRegs, ...) over glide3x/h5/incsrc/h3regs.h */
    CHECK_EQ_U(V3D_RENDERMODE, 0x1e0u);
    CHECK_EQ_U(V3D_STENCILMODE, 0x1e4u);
    CHECK_EQ_U(V3D_STENCILOP, 0x1e8u);
    CHECK_EQ_U(V3D_COLBUFFERADDR, 0x1ecu);
    CHECK_EQ_U(V3D_AUXBUFFERSTRIDE, 0x1f8u);
    CHECK_EQ_U(V3D_COMBINEMODE, 0x208u);
    CHECK_EQ_U(V3D_SLICTRL, 0x20cu);
    CHECK_EQ_U(V3D_AACTRL, 0x210u);
    CHECK_EQ_U(V3D_CHIPMASK, 0x214u);
    CHECK_EQ_U(V3D_NOPCMD, 0x120u);
    /* the reset's pre-check reads (vcr_regs.h; h3regs.h SstCRegs cmdFifo0,
     * h3defs.h SST_BUSY / SST_PCIFIFO_FREE / SST_CMDFIFOEN) */
    CHECK_EQ_U(VCR_CMD_BASESIZE0, 0x80024u);
    CHECK_EQ_U(VCR_CMDFIFO_EN, 0x100u);
    CHECK_EQ_U(VCR_STATUS_BUSY, 0x200u);
    CHECK_EQ_U(VCR_STATUS_FIFOLEVEL_MASK, 0x1fu);
}

TEST(a_voodoo3_target_is_the_six_writes_it_always_was) {
    vcr_regw w[VCR_3D_TARGET_MAX + 4], o[16];
    unsigned n, on;
    /* 800x600x16 back buffer at 2 MB with its Z at 3 MB */
    n = vcr_3d_target_seq(0, 0, VCR_RT_16, 0x200000, 1600, 0x300000, 1600, 800, 600, w);
    on = old_target(0, o, 0x200000, 1600, 0x300000, 1600, 800, 600);
    CHECK_EQ_U(n, 6u);
    CHECK_EQ_U(on, 6u);
    CHECK(same(w, o, 6), "Voodoo3: byte-identical to the old VcrDd3dTarget");
    /* no Z: the aux stride falls back to the colour pitch, as before */
    n = vcr_3d_target_seq(0, 0, VCR_RT_16, 0x200000, 512, 0, 0, 256, 256, w);
    on = old_target(0, o, 0x200000, 512, 0, 0, 256, 256);
    CHECK_EQ_U(n, on);
    CHECK(same(w, o, n), "Voodoo3 without Z: identical");
    /* nothing a Voodoo3 has no register for, whatever rt32 says */
    n = vcr_3d_target_seq(0, 1, VCR_RT_16, 0x200000, 512, 0, 0, 256, 256, w);
    CHECK_EQ_U(n, 6u);
    CHECK(w[0].off != V3D_RENDERMODE && w[0].off != V3D_STENCILMODE, "no VSA-100 register");
    CHECK_EQ_U(vcr_3d_target_seq(0, 1, VCR_RT_32, 0x200000, 1024, 0, 0, 256, 256, w), 0u);
}

TEST(a_vsa100_16bpp_target_is_the_proven_seven_whatever_d3d32_says) {
    vcr_regw w[VCR_3D_TARGET_MAX + 4], o[16], r[16];
    unsigned n, on, rn, i;
    int rt32;
    for (rt32 = 0; rt32 <= 1; rt32++) {         /* Diag\D3D32 does not touch 16 bpp */
        n = vcr_3d_target_seq(1, (unsigned)rt32, VCR_RT_16, 0x200000, 1600, 0x300000, 1600, 800,
                              600, w);
        on = old_target(1, o, 0x200000, 1600, 0x300000, 1600, 800, 600);
        CHECK_EQ_U(on, 7u);
        CHECK_EQ_U(n, 7u);                                  /* the proven 7 */
        CHECK(same(w, o, 7), "VSA-100 16 bpp: byte-identical to the proven VcrDd3dTarget");
        CHECK_EQ_U(w[0].off, V3D_RENDERMODE);
        CHECK_EQ_U(w[0].val, 0x001e0000u);                  /* the proven 16 bpp value */
        for (i = 0; i < n; i++)
            CHECK(w[i].off != V3D_STENCILMODE && w[i].off != V3D_STENCILOP,
                  "no stencil write on a 16 bpp target (it has no stencil byte)");
        /* 4a9793b wrote 9 here: the pair on the proven lane, with no switch */
        rn = rev_4a9793b_target(1, 16, r, 0x200000, 1600, 0x300000, 1600, 800, 600);
        CHECK_EQ_U(rn, 9u);
        CHECK(n != rn, "not 4a9793b's 9");
        /* no Z (d3dprobe --noz): also the old sequence */
        n = vcr_3d_target_seq(1, (unsigned)rt32, VCR_RT_16, 0x200000, 512, 0, 0, 256, 256, w);
        on = old_target(1, o, 0x200000, 512, 0, 0, 256, 256);
        CHECK_EQ_U(n, on);
        CHECK(same(w, o, n), "VSA-100 16 bpp without Z: identical");
    }
    CHECK(VCR_3D_TARGET_MAX >= 9, "the array holds a 32 bpp target");
}

TEST(thirty_two_bpp_is_programmed_only_with_d3d32) {
    vcr_regw w[VCR_3D_TARGET_MAX + 4];
    unsigned n;
    vcr_regw r[16];
    /* armed: 32 bpp renderMode (SST_RM_32BPP), the stencil pair, 4-byte strides */
    n = vcr_3d_target_seq(1, 1, VCR_RT_32, 0x200000, 3200, 0x400000, 3200, 800, 600, w);
    CHECK_EQ_U(n, 9u);
    CHECK_EQ_U(w[0].val, 0x001e0002u);
    CHECK_EQ_U(w[1].off, V3D_STENCILMODE);
    CHECK_EQ_U(w[1].val, 0u);                               /* SST_STENCIL_MODE_DISABLE */
    CHECK_EQ_U(w[2].off, V3D_STENCILOP);
    CHECK_EQ_U(w[2].val, 0u);
    CHECK(rev_4a9793b_target(1, 32, r, 0x200000, 3200, 0x400000, 3200, 800, 600) == n &&
          same(w, r, n), "32 bpp: the pair stays exactly where 4a9793b put it");
    CHECK_EQ_U(w[4].val, 3200u);                            /* colBufferStride, bytes */
    CHECK_EQ_U(w[6].val, 3200u);                            /* auxBufferStride */
    /* not armed: refused before any write - 5be6a59 programmed it on every
     * VSA-100 (napalm alone decided) */
    CHECK_EQ_U(vcr_3d_target_seq(1, 0, VCR_RT_32, 0x200000, 3200, 0x400000, 3200, 800, 600, w),
               0u);
    CHECK_EQ_U(vcr_rt_format(0, 32, 32), VCR_RT_REFUSED);   /* rt32 off: refused */
    CHECK_EQ_U(vcr_rt_format(1, 32, 32), VCR_RT_32);
    CHECK_EQ_U(vcr_rt_format(0, 16, 16), VCR_RT_16);        /* 16 bpp never depends on it */
}

TEST(a_format_nobody_decided_on_is_never_programmed) {
    vcr_regw w[VCR_3D_TARGET_MAX + 4];
    /* 5be6a59: on a VSA-100, VCR_RT_REFUSED (0) reached renderMode as 16 bpp */
    CHECK(vcr_rt_rendermode(VCR_RT_REFUSED) == 0x001e0000u, "the old write for a refused target");
    CHECK_EQ_U(vcr_3d_target_seq(1, 1, VCR_RT_REFUSED, 0x200000, 1600, 0, 0, 800, 600, w), 0u);
    CHECK_EQ_U(vcr_3d_target_seq(1, 1, 24, 0x200000, 2400, 0, 0, 800, 600, w), 0u);
    CHECK_EQ_U(vcr_3d_target_seq(1, 1, 8, 0x200000, 800, 0, 0, 800, 600, w), 0u);
    CHECK_EQ_U(vcr_3d_target_seq(0, 0, VCR_RT_REFUSED, 0x200000, 1600, 0, 0, 800, 600, w), 0u);
    CHECK(!vcr_rt_programmable(0, VCR_RT_32), "32 without rt32");
    CHECK(vcr_rt_programmable(0, VCR_RT_16), "16 everywhere");
    CHECK(!vcr_rt_programmable(1, 15), "anything else nowhere");
}

TEST(the_z_buffer_must_fit_the_target) {
    /* 800x600: 1600 bytes a row at 16 bpp, 3200 at 32. The fifth argument
     * is "in video memory" (a flag), not the offset */
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 0, 0, 0, 0, 0), VCR_RT_OK);   /* no Z */
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 1, 1600, 800, 600), VCR_RT_OK);
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_32, 800, 600, 1, 1, 3200, 800, 600), VCR_RT_OK);
    /* attached but not in video memory: master drew with depth on and the
     * aux buffer at offset 0, over whatever surface is really there */
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 0, 1600, 800, 600), VCR_RT_WHY_ZOFF);
    /* a row short (a 16-bit pitch under a 32 bpp target), unaligned, too wide */
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_32, 800, 600, 1, 1, 1600, 800, 600), VCR_RT_WHY_ZPITCH);
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 100, 100, 1, 1, 200, 100, 100), VCR_RT_WHY_ZPITCH);
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 1, 0x4000, 800, 600), VCR_RT_WHY_ZPITCH);
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 1, (unsigned)-1600, 800, 600),
               VCR_RT_WHY_ZPITCH);                          /* a negative lPitch */
    /* smaller than the target: the clip would reach past its end */
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 1, 1600, 640, 600), VCR_RT_WHY_ZSIZE);
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 1, 1600, 800, 480), VCR_RT_WHY_ZSIZE);
    /* larger is fine (a windowed target inside a bigger Z) */
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 256, 256, 1, 1, 2048, 1024, 768), VCR_RT_OK);
}

/* 4a9793b's vcr_rt_zcheck was handed the Z's OFFSET and read 0 as "not in
 * video memory" - its first gate, the only one that differs */
static unsigned rev_4a9793b_zgate(unsigned z_set, unsigned z_off)
{
    return z_set && !z_off ? VCR_RT_WHY_ZOFF : VCR_RT_OK;
}

TEST(a_z_at_video_memory_offset_zero_is_a_z) {
    vcr_regw w[VCR_3D_TARGET_MAX + 4], o[16];
    unsigned n, on;
    /* .124 and 86Box put the desktop at the TOP of video memory, so the
     * DirectDraw heap is [0, desktop) and the first surface allocated after
     * a mode set can sit at offset 0 (vcrdd_ddraw.c heap_range; the
     * recorder's "heap 0-1aff000"). A Z there, in video memory and fitting
     * the target, is accepted - 4a9793b refused it (ContextCreate failed
     * with DDERR_INVALIDPIXELFORMAT for a Z the proven HAL drew with) */
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 1, 1600, 800, 600), VCR_RT_OK);
    CHECK_EQ_U(rev_4a9793b_zgate(1, 0), VCR_RT_WHY_ZOFF);
    CHECK(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 1, 1600, 800, 600) != rev_4a9793b_zgate(1, 0),
          "offset 0 in video memory: accepted now, refused by 4a9793b");
    /* ...and one that is NOT in video memory is still refused, whatever its
     * offset field holds */
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 800, 600, 1, 0, 1600, 800, 600), VCR_RT_WHY_ZOFF);
    /* the aux buffer at 0 is programmed as the proven HAL programmed it:
     * auxBufferAddr 0 with the Z's own stride */
    n = vcr_3d_target_seq(1, 0, VCR_RT_16, 0x200000, 1600, 0, 1600, 800, 600, w);
    on = old_target(1, o, 0x200000, 1600, 0, 1600, 800, 600);
    CHECK_EQ_U(n, on);
    CHECK(same(w, o, n), "a Z at 0: byte-identical to the proven sequence");
    CHECK_EQ_U(w[3].off, V3D_AUXBUFFERADDR);
    CHECK_EQ_U(w[3].val, 0u);
}

TEST(the_target_pitch_obeys_the_z_rule) {
    /* the proven sizes pass: fullscreen modes at 16 and 32 bpp, d3dprobe's
     * 256x256 window */
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 640, 1280), VCR_RT_OK);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 800, 1600), VCR_RT_OK);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 1024, 2048), VCR_RT_OK);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 1152, 2304), VCR_RT_OK);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 1600, 3200), VCR_RT_OK);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 256, 512), VCR_RT_OK);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_32, 1600, 6400), VCR_RT_OK);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 256, 1024), VCR_RT_OK);   /* wider pitch is fine */
    /* a 300 px window at 16 bpp: 600 bytes a row, as the heap hands it out
     * (no pitch alignment is requested). The Z of the same width was
     * refused at ContextCreate while the target itself was accepted: the
     * same answer now for both */
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 300, 600), VCR_RT_WHY_RTPITCH);
    CHECK_EQ_U(vcr_rt_zcheck(VCR_RT_16, 300, 300, 1, 0x300000, 600, 300, 300), VCR_RT_WHY_ZPITCH);
    CHECK((600u & 0xfu) != 0, "DP2's own drawable rule refused it all along");
    /* short of a row, past the 14-bit stride field, negative */
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_32, 800, 1600), VCR_RT_WHY_RTPITCH);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 800, 0x4000), VCR_RT_WHY_RTPITCH);
    CHECK_EQ_U(vcr_rt_rtcheck(VCR_RT_16, 800, (unsigned)-1600), VCR_RT_WHY_RTPITCH);
    CHECK(VCR_RT_WHY_RTPITCH != VCR_RT_WHY_ZPITCH && VCR_RT_WHY_RTPITCH != VCR_RT_OK,
          "its own reason in the log");
}

/* ---- the tiled buffer lab (vcr_tiled.h; display/vcrdd_lab.c, MEASUREMENT ONLY) ----
 * VcrDd3dTarget writes vcr_3d_target_seq's sequence after vcr_tiled_patch with
 * the target's stride words. Off (the default, and after every reboot) the
 * words are 0: every sequence above must come out write for write as it did */
TEST(the_tiled_lab_off_leaves_every_target_as_it_was) {
    vcr_regw w[VCR_3D_TARGET_MAX], o[16];
    unsigned n, on;
    /* the Voodoo3 six */
    n = vcr_3d_target_seq(0, 0, VCR_RT_16, 0x200000, 1600, 0x300000, 1600, 800, 600, w);
    on = old_target(0, o, 0x200000, 1600, 0x300000, 1600, 800, 600);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0, 0), 0u);
    CHECK(n == on && same(w, o, n), "Voodoo3: 5be6a59's writes");
    /* the VSA-100 16 bpp seven, with and without Diag\D3D32 */
    n = vcr_3d_target_seq(1, 0, VCR_RT_16, 0x280000, 2560, 0x500000, 2560, 1280, 1024, w);
    on = old_target(1, o, 0x280000, 2560, 0x500000, 2560, 1280, 1024);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0, 0), 0u);
    CHECK(n == on && same(w, o, n), "VSA-100 16 bpp: the proven seven");
    n = vcr_3d_target_seq(1, 1, VCR_RT_16, 0x280000, 2560, 0x500000, 2560, 1280, 1024, w);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0, 0), 0u);
    CHECK(n == on && same(w, o, n), "VSA-100 16 bpp under D3D32: the same seven");
    /* the 32 bpp nine: the strides stay bytes */
    n = vcr_3d_target_seq(1, 1, VCR_RT_32, 0x280000, 5120, 0x780000, 5120, 1280, 1024, w);
    CHECK_EQ_U(n, 9u);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0, 0), 0u);
    CHECK(w[4].off == V3D_COLBUFFERSTRIDE && w[4].val == 5120u, "colour stride in bytes");
    CHECK(w[6].off == V3D_AUXBUFFERSTRIDE && w[6].val == 5120u, "aux stride in bytes");
    /* a Z at offset 0 with no aux pitch: the aux stride falls back to the
     * target's, as ever */
    n = vcr_3d_target_seq(1, 0, VCR_RT_16, 0x280000, 2560, 0, 0, 1280, 1024, w);
    on = old_target(1, o, 0x280000, 2560, 0, 0, 1280, 1024);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0, 0), 0u);
    CHECK(n == on && same(w, o, n), "no aux pitch: the target's, linear");
}

TEST(the_tiled_lab_armed_changes_the_strides_alone) {
    vcr_regw w[VCR_3D_TARGET_MAX], o[16];
    vcr_tiled_target d;
    unsigned n, on, i;
    /* d3dprobe perf --fill's mode: 1280x1024x16, the colour buffer at 2.5 MB,
     * the Z at 5 MB - vcrctl lab set 1 (the Z) */
    vcr_tiled_decide(1, 0, 1, 0x280000, 2560, 2560u * 1024u, 0, 1, 0x500000, 2560,
                     2560u * 1024u, 1024, &d);
    n = vcr_3d_target_seq(1, 0, VCR_RT_16, 0x280000, 2560, 0x500000, 2560, 1280, 1024, w);
    on = old_target(1, o, 0x280000, 2560, 0x500000, 2560, 1280, 1024);
    CHECK_EQ_U(vcr_tiled_patch(w, n, d.col_word, d.aux_word), 1u);
    CHECK_EQ_U(n, on);
    for (i = 0; i < n; i++) {
        CHECK_EQ_U(w[i].off, o[i].off);
        if (w[i].off == V3D_AUXBUFFERSTRIDE) {
            CHECK_EQ_U(o[i].val, 0xa00u);                /* the linear 2560 the HAL writes now */
            CHECK_EQ_U(w[i].val, 0x8014u);               /* 20 tiles | SST_BUFFER_MEMORY_TILED */
        } else
            CHECK_EQ_U(w[i].val, o[i].val);
    }
    /* vcrctl lab set 3: the colour buffer too, the same word Glide writes */
    vcr_tiled_decide(1, 1, 1, 0x280000, 2560, 2560u * 1024u, 0, 1, 0x500000, 2560,
                     2560u * 1024u, 1024, &d);
    n = vcr_3d_target_seq(1, 0, VCR_RT_16, 0x280000, 2560, 0x500000, 2560, 1280, 1024, w);
    CHECK_EQ_U(vcr_tiled_patch(w, n, d.col_word, d.aux_word), 2u);
    for (i = 0; i < n; i++) {
        if (w[i].off == V3D_COLBUFFERSTRIDE || w[i].off == V3D_AUXBUFFERSTRIDE)
            CHECK_EQ_U(w[i].val, 0x8014u);
        else
            CHECK_EQ_U(w[i].val, o[i].val);
    }
    /* a refused buffer stays linear beside a tiled one: 800x600's 1600-byte
     * rows are 12.5 tiles */
    vcr_tiled_decide(1, 1, 1, 0x200000, 1600, 1600u * 600u, 0, 1, 0x300000, 1600,
                     1600u * 600u, 600, &d);
    CHECK(!d.col_word && !d.aux_word, "800x600: both refused");
    CHECK(d.col_why == VCR_TILED_WHY_PITCH && d.aux_why == VCR_TILED_WHY_PITCH, "the pitch");
    n = vcr_3d_target_seq(1, 0, VCR_RT_16, 0x200000, 1600, 0x300000, 1600, 800, 600, w);
    on = old_target(1, o, 0x200000, 1600, 0x300000, 1600, 800, 600);
    CHECK_EQ_U(vcr_tiled_patch(w, n, d.col_word, d.aux_word), 0u);
    CHECK(n == on && same(w, o, n), "refused: the proven writes");
}

TEST(the_z_list_follows_the_render_depths_not_the_desktop) {
    /* not armed, or a Voodoo3 (rt32 0): D16 alone - what the proven 16 bpp
     * HAL answered at every desktop */
    CHECK_EQ_U(vcr_rt_zlist(0), VCR_ZL_D16);
    /* armed: D16 AND the 32-bit pair, at every desktop. 4a9793b gave the
     * pair alone at a 32 bpp desktop - and the D3D8 runtime checks a
     * fullscreen device's Z against the list it read AT THE DESKTOP, so the
     * proven 16 bpp fullscreen device from .124's 32 bpp desktop lost D16
     * the moment Diag\D3D32 was armed */
    CHECK_EQ_U(vcr_rt_zlist(1), VCR_ZL_D16 | VCR_ZL_D24X8 | VCR_ZL_D24S8);
    CHECK(vcr_rt_zlist(1) & VCR_ZL_D16, "D16 beside a 32 bpp desktop");
    {
        unsigned rev_4a9793b_at_32 = VCR_ZL_D24X8 | VCR_ZL_D24S8;   /* rt32 && desktop 32 */
        CHECK(!(rev_4a9793b_at_32 & VCR_ZL_D16), "the old list had no D16 there");
        CHECK(vcr_rt_zlist(1) != rev_4a9793b_at_32, "not 4a9793b's list");
    }
    /* a pair of the wrong sizes stays refused before any write: the list
     * offering both sizes is safe because ContextCreate asks vcr_rt_format */
    CHECK_EQ_U(vcr_rt_format(1, 32, 16), VCR_RT_REFUSED);
    /* ...except a 16 bpp target over a 32-bit Z: drawn 16/16 in the Z's
     * rows (Rainbow Six's DX6 pick, .124 2026-11-08); never without rt32 */
    CHECK_EQ_U(vcr_rt_format(1, 16, 32), VCR_RT_16);
    CHECK_EQ_U(vcr_rt_format(0, 16, 32), VCR_RT_REFUSED);
    CHECK_EQ_U(vcr_rt_format(1, 16, 16), VCR_RT_16);
    CHECK_EQ_U(vcr_rt_format(1, 32, 32), VCR_RT_32);
}

TEST(a_depth_clear_never_touches_the_top_byte) {
    /* zaColor[31:24] is SST_ZACOLOR_ALPHA, not stencil: the largest depth a
     * clear writes stays below it at both sizes */
    CHECK_EQ_U(vcr_rt_zmax(VCR_RT_32) & 0xff000000u, 0u);
    CHECK_EQ_U(vcr_rt_zmax(VCR_RT_16) & 0xff000000u, 0u);
    CHECK_EQ_U(vcr_rt_zmax(VCR_RT_32), 0xffffffu);
}

TEST(the_glide_release_reset_is_exactly_this) {
    vcr_regw w[VCR_3D_RESET_MAX + 4];
    unsigned n = vcr_3d_glide_reset_seq(w), i, nops = 0, sli = 0;
    CHECK_EQ_U(n, 18u);
    CHECK_EQ_U(VCR_3D_RESET_MAX, 18u);
    /* chipMask first, ALL chips (h3defs.h SST_CHIP_MASK_ALL_CHIPS - Glide's
     * init and clean-close value): it does not depend on chip 0's ID after
     * an AA session that never tore down. 4a9793b wrote 1 */
    CHECK_EQ_U(w[0].off, V3D_CHIPMASK);
    CHECK_EQ_U(w[0].val, 0xffffffffu);
    CHECK(w[0].val != 1u, "not 4a9793b's chipMask = 1");
    /* chip 0's sliCtrl = 0 right after the mask: the miniport's SLI disable
     * wrote it while a killed client may have had chip 0 masked out */
    CHECK_EQ_U(w[1].off, V3D_SLICTRL);
    CHECK_EQ_U(w[1].val, 0u);
    for (i = 2; i <= 13; i++) {
        CHECK_EQ_U(w[i].off, V3D_NOPCMD);
        CHECK_EQ_U(w[i].val, 0u);           /* not SST_NOP_RESET_*_STATS */
        nops++;
    }
    CHECK_EQ_U(nops, 12u);                  /* _grTex2ppc's flush, before combineMode */
    CHECK_EQ_U(w[14].off, V3D_COMBINEMODE);
    CHECK_EQ_U(w[14].val, 0u);
    CHECK_EQ_U(w[15].off, V3D_AACTRL);
    CHECK_EQ_U(w[15].val, 0u);
    CHECK_EQ_U(w[16].off, V3D_STENCILMODE);
    CHECK_EQ_U(w[16].val, 0u);
    CHECK_EQ_U(w[17].off, V3D_STENCILOP);
    CHECK_EQ_U(w[17].val, 0u);
    for (i = 0; i < n; i++) {
        if (w[i].off == V3D_SLICTRL) {
            sli++;
            CHECK_EQ_U(w[i].val, 0u);       /* SLI stays the miniport's: never enabled here */
            CHECK(i > 0 && w[i - 1].off == V3D_CHIPMASK, "sliCtrl only behind the chip mask");
        }
        CHECK(w[i].off != V3D_RENDERMODE, "renderMode is the next target's");
        CHECK((w[i].off & 0x3c00u) == 0, "chip field 0: broadcast (grFlush's nopCMD 0 too)");
        CHECK(w[i].off < 0x400u, "inside the 3D register block");
    }
    CHECK_EQ_U(sli, 1u);
}

/* the display driver's VcrDdGlideReset3d (vcrdd_2d.c), modelled on a
 * sequence of status reads: the bounded pre-check (idle_before_write), then
 * cmdFifo0.baseSize (read only once the chip reads idle), then the gate, then
 * the writes. Returns the writes made; *result the VCR_R3D_* outcome. */
static unsigned model_reset(const unsigned *st, unsigned nst, unsigned fifo_full,
                            unsigned basesize, unsigned *result)
{
    vcr_regw w[VCR_3D_RESET_MAX];
    unsigned i, run = 0, why;
    for (i = 0; i < nst && run < VCR_IDLE_READS; i++)
        run = vcr_idle_run(st[i], fifo_full, run);
    why = vcr_3d_reset_blocked(run, run >= VCR_IDLE_READS ? basesize : 0);
    if (why) {
        *result = why;
        return 0;
    }
    *result = VCR_R3D_DONE;
    return vcr_3d_glide_reset_seq(w);
}

/* 4a9793b's reset: no pre-check at all - chipMask = 1, 12 nopCMD,
 * combineMode, aaCtrl, stencilMode, stencilOp went into the FIFO whatever
 * the chip was doing */
static unsigned rev_4a9793b_reset_writes(const unsigned *st, unsigned nst)
{
    (void)st; (void)nst;
    return 1u + 12u + 4u;
}

#define IDLE    0x1fu                       /* not busy, FIFO back at 31 free */
#define BUSY    (0x200u | 0x1fu)            /* SST_BUSY with an empty FIFO */
#define QUEUED  0x10u                       /* not busy yet, 16 writes still queued */

TEST(the_idle_rule_is_vcr_dd2dsync_s) {
    /* VcrDd2dSync: idle = !(s & ST_BUSY) && (s & ST_FIFO_FREE) >= fifo_full,
     * three reads in a row (tests/python pins that expression to this one) */
    CHECK_EQ_U(vcr_idle_run(IDLE, 0x1f, 0), 1u);
    CHECK_EQ_U(vcr_idle_run(IDLE, 0x1f, 2), 3u);
    CHECK_EQ_U(vcr_idle_run(BUSY, 0x1f, 2), 0u);            /* busy restarts the run */
    CHECK_EQ_U(vcr_idle_run(QUEUED, 0x1f, 2), 0u);          /* not drained: not idle */
    CHECK_EQ_U(vcr_idle_run(QUEUED, 0x10, 2), 3u);          /* the full count is learned */
    CHECK_EQ_U(VCR_IDLE_READS, 3u);
}

TEST(the_reset_writes_nothing_into_a_chip_that_is_not_idle) {
    unsigned r, n;
    const unsigned busy[] = { BUSY, BUSY, BUSY, BUSY, BUSY, BUSY, BUSY, BUSY };
    const unsigned flicker[] = { BUSY, IDLE, IDLE, BUSY, IDLE, IDLE, BUSY, IDLE };
    const unsigned queued[] = { QUEUED, QUEUED, QUEUED, QUEUED, QUEUED, QUEUED };
    const unsigned settles[] = { BUSY, BUSY, QUEUED, IDLE, IDLE, IDLE };
    /* the chip Glide's hwcRestoreVideo left un-idled, and the kernel's mode
     * set reset "STILL BUSY": nothing written (4a9793b wrote all 17) */
    n = model_reset(busy, 8, 0x1f, 0, &r);
    CHECK_EQ_U(n, 0u);
    CHECK_EQ_U(r, VCR_R3D_BUSY);
    CHECK_EQ_U(rev_4a9793b_reset_writes(busy, 8), 17u);
    CHECK(n != rev_4a9793b_reset_writes(busy, 8), "not 4a9793b's blind writes");
    /* busy dropping for a read or two between operations is not idle */
    n = model_reset(flicker, 8, 0x1f, 0, &r);
    CHECK_EQ_U(n, 0u);
    CHECK_EQ_U(r, VCR_R3D_BUSY);
    /* writes still queued in the PCI FIFO: not idle either */
    n = model_reset(queued, 6, 0x1f, 0, &r);
    CHECK_EQ_U(n, 0u);
    CHECK_EQ_U(r, VCR_R3D_BUSY);
    /* a chip that settles within the bound is reset, all 18 writes */
    n = model_reset(settles, 6, 0x1f, 0, &r);
    CHECK_EQ_U(r, VCR_R3D_DONE);
    CHECK_EQ_U(n, VCR_3D_RESET_MAX);
}

TEST(the_reset_writes_nothing_while_glide_s_command_fifo_is_on) {
    unsigned r, n;
    const unsigned idle[] = { IDLE, IDLE, IDLE };
    /* idle, but cmdFifo0.baseSize still has SST_CMDFIFOEN (Glide skipped
     * its "disable the CMD fifo" store after a failed idle wait): refused */
    n = model_reset(idle, 3, 0x1f, 0x100u | 0x0fu, &r);
    CHECK_EQ_U(n, 0u);
    CHECK_EQ_U(r, VCR_R3D_CMDFIFO);
    CHECK_EQ_U(vcr_3d_reset_blocked(3, 0x100u), VCR_R3D_CMDFIFO);
    CHECK_EQ_U(vcr_3d_reset_blocked(3, 0x300u | 0x7u), VCR_R3D_CMDFIFO);    /* AGP FIFO */
    /* off (Glide's clean close stores 0; the size bits alone do not count) */
    CHECK_EQ_U(vcr_3d_reset_blocked(3, 0), 0u);
    CHECK_EQ_U(vcr_3d_reset_blocked(3, 0x0fu), 0u);
    n = model_reset(idle, 3, 0x1f, 0, &r);
    CHECK_EQ_U(r, VCR_R3D_DONE);
    CHECK_EQ_U(n, 18u);
    /* not idle is the first answer: the FIFO register is read only once the
     * chip reads idle */
    CHECK_EQ_U(vcr_3d_reset_blocked(2, 0x100u), VCR_R3D_BUSY);
    CHECK(VCR_R3D_OFF == 0u && VCR_R3D_DONE == 1u && VCR_R3D_BUSY != VCR_R3D_CMDFIFO &&
          VCR_R3D_GAVEUP != VCR_R3D_BUSY, "distinct outcomes in the log");
}

/* ==== G03: a Direct3D-owned 3D baseline (Diag\D3DSafe bit 1) =====================
 *
 * vcr-kmd/evidence/d3dplan_1112/designs/G03.md. Default OFF, VSA-100 only,
 * NOT YET RUN ON SILICON. The D3D HAL writes its target (renderMode, the
 * buffers, the clip) and its state (fbz*, alpha, fog, c0/c1, sSetupMode, the
 * TMU texture registers) and no other 3D register, so every other one keeps
 * what the last Glide/OpenGL session left - and several of those act on a
 * D3D draw (design 1): chip 0 masked out (nothing drawn), SLI (striped
 * frames), the FBI's extended combine (combineMode bit 31), the TMUs'
 * combine inputs (always from combineMode, SPEC L2836), 2PPC (a write to
 * either TMU reaches both, L2838), aaCtrl (its offsets are added to every
 * vertex whatever bit 28 says, L3442), stencil at 16 bpp (unproven either
 * way). Armed, the first prepare() / clear_rects() of every DP2 or Clear2
 * call that draws writes vcr_3d_d3d_baseline_seq before its target; unarmed,
 * not one write changes (the_off_path_is_the_proven_sequence).
 */
#ifndef VCR_3D_BASE_MAX
#error "vcr_3dseq.h lacks VCR_3D_BASE_MAX / vcr_3d_d3d_baseline_seq (G03): this test pins them"
#endif

/* design 2.1 written out with the numbers, not the header's names, so a
 * wrong #define fails here as well */
#define G03_NOP_TMUS    0x1920u     /* nopCMD 0x120 at chip field TMU0|TMU1 (0x6 << 10) */
static const vcr_regw g03_ref[22] = {
    { 0x214u, 0xffffffffu },        /*  1 chipMask ALL: chip 0 takes what follows */
    { 0x20cu, 0u },                 /*  2 sliCtrl 0, right behind the mask (as Reset3D) */
    { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u },
    { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u },
    { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u }, { G03_NOP_TMUS, 0u },
                                    /*  3-14 the 2PPC exit: twelve, to the TMUs only (L2840) */
    { 0x1938u, 0u },                /* 15 TMU chromaRange 0: no substitution armed... */
    { 0x208u, 0u },                 /* 16 combineMode 0: ...when bit 30 clears */
    { 0x210u, 0u },                 /* 17 aaCtrl */
    { 0x1e4u, 0u },                 /* 18 stencilMode, at EVERY depth */
    { 0x1e8u, 0u },                 /* 19 stencilOp */
    { 0x138u, 0u },                 /* 20 FBI chromaRange (range enable off) */
    { 0x200u, 0u },                 /* 21 clipLeftRight1 (rect 1 off) */
    { 0x204u, 0u },                 /* 22 clipBottomTop1 */
};

/* the registers the baseline must never write: the target's (renderMode, the
 * buffers, the clip), the state's (fbz*, alpha, fog and its table, c0/c1,
 * zaColor, sSetupMode, the TMU texture registers), the commands, and the
 * stipple (inert while fbzMode bit 2 is clear - tests/python pins that
 * compute_regs never sets it) */
static int baseline_never_writes(unsigned reg)
{
    return reg == V3D_RENDERMODE || reg == V3D_COLBUFFERADDR || reg == V3D_COLBUFFERSTRIDE ||
           reg == V3D_AUXBUFFERADDR || reg == V3D_AUXBUFFERSTRIDE || reg == V3D_CLIPLEFTRIGHT ||
           reg == V3D_CLIPBOTTOMTOP || reg == V3D_FBZCOLORPATH || reg == V3D_FOGMODE ||
           reg == V3D_ALPHAMODE || reg == V3D_FBZMODE || reg == V3D_LFBMODE ||
           reg == V3D_FASTFILLCMD || reg == V3D_FOGCOLOR || reg == V3D_ZACOLOR ||
           reg == V3D_C0 || reg == V3D_C1 || reg == 0x140u /* stipple */ ||
           (reg >= V3D_FOGTABLE && reg < V3D_FOGTABLE + 32u * 4u) ||
           (reg >= V3D_SSETUPMODE && reg <= V3D_SBEGINTRICMD) ||
           (reg >= V3D_TEXTUREMODE && reg <= 0x31cu);
}

TEST(the_d3d_baseline_is_exactly_this) {
    vcr_regw w[VCR_3D_BASE_MAX + 4];
    unsigned n, i, nops = 0, sli = 0, mask = 0, cm_at = 0, tchroma_at = 0, last_nop = 0;
    n = vcr_3d_d3d_baseline_seq(1, w);
    CHECK_EQ_U(n, 22u);
    CHECK_EQ_U(VCR_3D_BASE_MAX, 22u);
    CHECK(n == 22u && same(w, g03_ref, 22), "the design's 22 writes, in its order");
    /* the new offsets: offsetof() over the GPL h5 SstRegs (tests/python
     * recomputes them), and the TMU0|TMU1 chip field VcrDd3dState already
     * sends its DXT nopCMD to - proven on silicon */
    CHECK_EQ_U(V3D_CHROMARANGE, 0x138u);
    CHECK_EQ_U(V3D_CLIPLEFTRIGHT1, 0x200u);
    CHECK_EQ_U(V3D_CLIPBOTTOMTOP1, 0x204u);
    CHECK_EQ_U(V3D_TMU01, 0x1800u);
    CHECK_EQ_U(V3D_TMU01, V3D_TMU0 + V3D_TMU1);
    /* chipMask first, ALL chips (not 4a9793b's 1): with chip 0's bit clear
     * every later write would be ignored (SPEC L3482) */
    CHECK_EQ_U(w[0].off, V3D_CHIPMASK);
    CHECK_EQ_U(w[0].val, VCR_3D_CHIPMASK_ALL);
    for (i = 0; i < n && i < VCR_3D_BASE_MAX; i++) {
        unsigned reg = w[i].off & 0x3ffu, field = w[i].off & ~0x3ffu;
        if (reg == V3D_CHIPMASK)
            mask++;
        if (reg == V3D_SLICTRL) {
            sli++;
            CHECK_EQ_U(w[i].val, 0u);   /* never a non-zero sliCtrl: that stays the miniport's */
            CHECK(i == 1 && w[0].off == V3D_CHIPMASK, "sliCtrl only directly behind the chip mask");
        }
        if (reg == V3D_NOPCMD) {
            nops++;
            last_nop = i;
            /* the TMUs only, as the spec and the vendor do (D6DP2.C chip
             * field 0x6) - NOT Reset3D's broadcast 0x120, which flushes the
             * whole pixel pipeline: fine once at a release, not every call */
            CHECK_EQ_U(w[i].off, V3D_TMU01 + V3D_NOPCMD);
            CHECK(w[i].off != V3D_NOPCMD, "not Reset3D's broadcast nopCMD");
        }
        if (reg == V3D_COMBINEMODE) {
            cm_at = i;
            CHECK_EQ_U(field, 0u);      /* broadcast: the FBI and both TMUs */
        }
        if (w[i].off == V3D_TMU01 + V3D_CHROMARANGE)
            tchroma_at = i;
        CHECK(field == 0 || (field == V3D_TMU01 && (reg == V3D_NOPCMD || reg == V3D_CHROMARANGE)),
              "chip field 0, except the NOPs and the TMU chromaRange (TMU0|TMU1)");
        CHECK(w[i].off < 0x2000u, "inside chip 0's 3D register block");
        CHECK_EQ_U(w[i].val, reg == V3D_CHIPMASK ? 0xffffffffu : 0u);
        CHECK(!baseline_never_writes(reg), "never a target, state, command or stipple register");
    }
    CHECK_EQ_U(mask, 1u);
    CHECK_EQ_U(sli, 1u);
    CHECK_EQ_U(nops, VCR_3D_RESET_NOPS);
    CHECK(cm_at && last_nop < cm_at, "all twelve NOPs before combineMode");
    CHECK(tchroma_at && tchroma_at < cm_at, "the TMU chromaRange before combineMode");
    /* the release reset is not this one: its 18 writes are unchanged */
    CHECK_EQ_U(VCR_3D_RESET_MAX, 18u);
}

TEST(the_baseline_is_nothing_on_a_banshee_or_voodoo3) {
    vcr_regw w[VCR_3D_BASE_MAX + 4];
    /* Banshee/Voodoo3: renderMode and everything from 0x1e0 up is reserved
     * there, so pd->d3d_base needs pd->napalm AND the sequence itself is
     * empty without it - a no-op even when Diag\D3DSafe bit 1 is set */
    CHECK_EQ_U(vcr_3d_d3d_baseline_seq(0, w), 0u);
    CHECK_EQ_U(vcr_3d_d3d_baseline_seq(1, w), 22u);
}

/* ---- chip 0's 3D register file, as design 4.1 models it ------------------------------
 * The FBI and each TMU hold their own copy of a register; a write's chip
 * field (address bits [13:10]) picks the copies it reaches: 0 all three,
 * bit 0 the FBI, bit 1 TMU0, bit 2 TMU1. chipMask is always taken (else
 * Glide could never re-enable a chip - open question 7); any other write is
 * dropped while chip 0's own bit is clear (SPEC L3482). In 2PPC (combineMode
 * bit 29) a write to either TMU reaches both (L2838); leaving 2PPC needs
 * twelve nopCMD to the TMUs first (L2840), so the model counts them since
 * 2PPC was last seen on and flags a clear with fewer. Whether a BROADCAST
 * chromaKey/chromaRange write reaches the TMU copies (the register table
 * says "FBI") is open question 1: bq1, and every claim below must hold
 * under both answers. */
enum { RF_FBI, RF_TMU0, RF_TMU1, RF_UNITS };
typedef struct rfile {
    unsigned r[RF_UNITS][0x400u / 4u];
    unsigned chipmask;          /* write-only on the chip; the model keeps it */
    unsigned tmu_nops;          /* nopCMD that reached both TMUs since 2PPC was last on */
    unsigned early_exits;       /* 2PPC cleared after fewer than twelve of them */
    unsigned dropped;           /* writes ignored while chip 0 was masked out */
    int bq1;                    /* a broadcast chromaKey/chromaRange reaches the TMUs */
} rfile;

#define CM_2PPC         (1u << 29)      /* h3defs.h SST_CM_ENABLE_TWO_PIXELS_PER_CLOCK */
#define CM_NOSUBST      (1u << 30)      /* SST_CM_DISABLE_CHROMA_SUBSTITUTION */
#define CM_USE          (1u << 31)      /* SST_CM_USE_COMBINE_MODE */
#define CR_RANGE_EN     (1u << 28)      /* SST_ENCHROMARANGE */
#define ST_ENABLE       (1u << 24)      /* SST_STENCIL_ENABLE */
#define ST_WMASK        (0xffu << 16)   /* SST_STENCIL_WMASK */
#define SLI_ENABLE      (1u << 26)      /* SST_SLI_CONTROL_SLI_ENABLE */
#define AA_ENABLE       (1u << 28)      /* SST_AA_CONTROL_AA_ENABLE */
#define CLIP1_EN        (1u << 31)      /* SST_ENRECTCLIP1 */

static unsigned rf_get(const rfile *f, unsigned u, unsigned reg)
{
    return f->r[u][(reg & 0x3ffu) >> 2];
}

static void rf_set(rfile *f, unsigned u, unsigned reg, unsigned v)
{
    f->r[u][(reg & 0x3ffu) >> 2] = v;
}

static int rf_2ppc(const rfile *f)
{
    return ((rf_get(f, RF_FBI, V3D_COMBINEMODE) | rf_get(f, RF_TMU0, V3D_COMBINEMODE) |
             rf_get(f, RF_TMU1, V3D_COMBINEMODE)) & CM_2PPC) != 0;
}

static void rf_write(rfile *f, unsigned off, unsigned val)
{
    unsigned reg = off & 0x3ffu, field = (off >> 10) & 0xfu, units, u;
    int was;
    if (reg == V3D_CHIPMASK) {
        f->chipmask = val;
        return;
    }
    if (!(f->chipmask & 1u)) {
        f->dropped++;
        return;
    }
    units = field ? field & 7u : 7u;
    if (!field && !f->bq1 && (reg == V3D_CHROMAKEY || reg == V3D_CHROMARANGE))
        units = 1u;
    if ((units & 6u) && rf_2ppc(f))
        units |= 6u;
    if (reg == V3D_NOPCMD) {
        if ((units & 6u) == 6u)
            f->tmu_nops++;
        return;
    }
    was = rf_2ppc(f);
    for (u = 0; u < RF_UNITS; u++)
        if (units & (1u << u))
            rf_set(f, u, reg, val);
    if (reg == V3D_COMBINEMODE) {
        if (rf_2ppc(f))
            f->tmu_nops = 0;
        else if (was && f->tmu_nops < VCR_3D_RESET_NOPS)
            f->early_exits++;
    }
}

static void rf_apply(rfile *f, const vcr_regw *w, unsigned n)
{
    unsigned i;
    for (i = 0; i < n; i++)
        rf_write(f, w[i].off, w[i].val);
}

/* texture chroma substitution, per TMU: armed when chromaRange[30:29] = 3
 * and combineMode bit 30 is clear (SPEC L2825, L3534) - a texel matching
 * the key is replaced by the constant. Dormant under Glide's TMU constant
 * colour (bit 30 set); combineMode = 0 alone ARMS it. */
static int rf_subst_armed(const rfile *f, unsigned tmu)
{
    return ((rf_get(f, tmu, V3D_CHROMARANGE) >> 29) & 3u) == 3u &&
           !(rf_get(f, tmu, V3D_COMBINEMODE) & CM_NOSUBST);
}

/* which of design 4.1's predicates hold */
#define F_CHIP0_MASKED  0x001u
#define F_SLI           0x002u
#define F_FBI_COMBINE   0x004u      /* FBI combineMode bit 31: inputs from combineMode */
#define F_TMU_SELECTS   0x008u      /* a TMU's combine inputs rewired */
#define F_2PPC          0x010u
#define F_SUBST         0x020u      /* a TMU's chroma substitution armed */
#define F_TMU_CHROMA    0x040u      /* a TMU chromaRange still holds a key/constant */
#define F_AA            0x080u      /* aaCtrl: AA, or offsets on every vertex */
#define F_STENCIL       0x100u      /* stencil enable or write mask */
#define F_CLIP1         0x200u
#define F_FBI_CHROMA    0x400u

static unsigned rf_foreign(const rfile *f)
{
    unsigned m = 0, u;
    if (!(f->chipmask & 1u))
        m |= F_CHIP0_MASKED;
    if (rf_get(f, RF_FBI, V3D_SLICTRL) & SLI_ENABLE)
        m |= F_SLI;
    if (rf_get(f, RF_FBI, V3D_COMBINEMODE) & CM_USE)
        m |= F_FBI_COMBINE;
    for (u = RF_TMU0; u <= RF_TMU1; u++) {
        if (rf_get(f, u, V3D_COMBINEMODE) & ~(CM_2PPC | CM_NOSUBST | CM_USE))
            m |= F_TMU_SELECTS;
        if (rf_subst_armed(f, u))
            m |= F_SUBST;
        if (rf_get(f, u, V3D_CHROMARANGE))
            m |= F_TMU_CHROMA;
    }
    if (rf_2ppc(f))
        m |= F_2PPC;
    if (rf_get(f, RF_FBI, V3D_AACTRL))
        m |= F_AA;
    if (rf_get(f, RF_FBI, V3D_STENCILMODE) & (ST_ENABLE | ST_WMASK))
        m |= F_STENCIL;
    if (rf_get(f, RF_FBI, V3D_CLIPLEFTRIGHT1) | rf_get(f, RF_FBI, V3D_CLIPBOTTOMTOP1))
        m |= F_CLIP1;
    if (rf_get(f, RF_FBI, V3D_CHROMARANGE) & CR_RANGE_EN)
        m |= F_FBI_CHROMA;
    return m;
}

#define GLIDE_RM        0x003e0002u     /* Glide's 32 bpp renderMode, guard band (bit 21) on */
#define GLIDE_CB        0x00e00000u     /* the colour buffer that session drew to */
#define RT_OFF          0x200000u       /* ours: 800x600x16 at 2 MB, its Z at 3 MB */
#define Z_OFF           0x300000u

/* design 4.1's residue. killed: a client killed or closed with the chip not
 * idle - its clean-close writes never ran, so everything is left, chip 0
 * masked out (0x2) under SLI and AA included. clean: grSstWinClose ran -
 * chipMask, SLI, AA and 2PPC restored, and still left: the extended combine
 * (FBI and TMUs), the TMU constant colour in chromaRange, stencil, the FBI
 * chroma range, clip rect 1 (design 1) - the common case, a D3D title after
 * any MesaFX title (visual-05) */
static void rf_seed(rfile *f, int killed, int bq1)
{
    memset(f, 0, sizeof *f);
    f->bq1 = bq1;
    f->chipmask = killed ? 0x2u : 0xffffffffu;
    rf_set(f, RF_FBI, V3D_COMBINEMODE, 0x800000c9u);       /* bit 31 + selects */
    rf_set(f, RF_TMU0, V3D_COMBINEMODE, 0x40000124u);      /* bit 30 + selects */
    rf_set(f, RF_TMU1, V3D_COMBINEMODE, 0x40000124u);
    rf_set(f, RF_TMU0, V3D_CHROMARANGE, 0xffffffffu);      /* the TMU constant colour */
    rf_set(f, RF_TMU1, V3D_CHROMARANGE, 0xffffffffu);
    rf_set(f, RF_FBI, V3D_CHROMARANGE, CR_RANGE_EN | 0x00ffffffu);
    rf_set(f, RF_FBI, V3D_STENCILMODE, 0x01ffff00u);       /* enable, NEVER, wmask ff, mask ff */
    rf_set(f, RF_FBI, V3D_STENCILOP, 0x00000124u);
    rf_set(f, RF_FBI, V3D_CLIPLEFTRIGHT1, 0x80000100u);
    rf_set(f, RF_FBI, V3D_CLIPBOTTOMTOP1, 0x80000100u);
    rf_set(f, RF_FBI, V3D_RENDERMODE, GLIDE_RM);
    rf_set(f, RF_FBI, V3D_COLBUFFERADDR, GLIDE_CB);
    if (killed) {
        rf_set(f, RF_FBI, V3D_SLICTRL, 0x05000301u);       /* SLI on */
        rf_set(f, RF_FBI, V3D_AACTRL, 0x10000011u);        /* AA on + offsets */
    }
}

/* VcrDd3dState's writes (vcrdd_3d.c), in its order: the 8 it always makes,
 * then a textured stage's 4 (12 in all - design 4.1's "12 state writes"),
 * then stage 1's 4 for a two-stage draw. The values are arbitrary and
 * distinct, so a write landing in the wrong unit shows. */
#define ST_FBZMODE      0x00000201u     /* FZ_RECTCLIP | FZ_RGBWRITE */
#define ST_TEX0         0x00000a01u     /* stage 0's textureMode */
#define ST_TEX1         0x00000b07u     /* stage 1's */
static unsigned state_writes(vcr_regw *w, int two_stage)
{
    unsigned n = 0;
    w[n].off = V3D_FBZCOLORPATH;    w[n++].val = 0x0c000001u;
    w[n].off = V3D_FBZMODE;         w[n++].val = ST_FBZMODE;
    w[n].off = V3D_ALPHAMODE;       w[n++].val = 0;
    w[n].off = V3D_FOGMODE;         w[n++].val = 0;
    w[n].off = V3D_FOGCOLOR;        w[n++].val = 0;
    w[n].off = V3D_C0;              w[n++].val = 0xff808080u;
    w[n].off = V3D_C1;              w[n++].val = 0xff000040u;
    w[n].off = V3D_SSETUPMODE;      w[n++].val = 0x000000ffu;
    w[n].off = V3D_TMU0 + V3D_TEXTUREMODE;  w[n++].val = ST_TEX0;
    w[n].off = V3D_TMU0 + V3D_TLOD;         w[n++].val = 0x00000c00u;
    w[n].off = V3D_TMU0 + V3D_TDETAIL;      w[n++].val = 0;
    w[n].off = V3D_TMU0 + V3D_TEXBASEADDR;  w[n++].val = 0x00400000u;
    if (two_stage) {
        w[n].off = V3D_TMU1 + V3D_TEXTUREMODE;  w[n++].val = ST_TEX1;
        w[n].off = V3D_TMU1 + V3D_TLOD;         w[n++].val = 0x00000d00u;
        w[n].off = V3D_TMU1 + V3D_TDETAIL;      w[n++].val = 0;
        w[n].off = V3D_TMU1 + V3D_TEXBASEADDR;  w[n++].val = 0x00500000u;
    }
    return n;
}

/* the first prepare() of a drawing DP2 call, as vcrdd_d3d.c makes it (the
 * order tests/python pins: the drawable test, baseline(), flush_written,
 * VcrDd3dTarget, VcrDd3dState): the baseline when armed, then the target -
 * true source - then the state. flush_written writes only after a texture
 * upload and is the same either way, so it is left out. */
static unsigned model_first_prepare(unsigned d3d_base, unsigned napalm, int two_stage,
                                    vcr_regw *w)
{
    unsigned n = 0;
    if (d3d_base)
        n += vcr_3d_d3d_baseline_seq(napalm, w);
    n += vcr_3d_target_seq(napalm, 0, VCR_RT_16, RT_OFF, 1600, Z_OFF, 1600, 800, 600, w + n);
    n += state_writes(w + n, two_stage);
    return n;
}

/* what the driver wrote before G03, for the same draw: old_target() + state */
static unsigned proven_first_prepare(unsigned napalm, int two_stage, vcr_regw *w)
{
    unsigned n = old_target(napalm, w, RT_OFF, 1600, Z_OFF, 1600, 800, 600);
    return n + state_writes(w + n, two_stage);
}

TEST(glide_residue_survives_the_proven_sequence_and_not_the_baseline) {
    vcr_regw w[96];
    rfile f;
    unsigned n, m;
    int killed, bq1;
    for (bq1 = 0; bq1 <= 1; bq1++) {
        for (killed = 1; killed >= 0; killed--) {
            /* OLD-BUGGY: the proven first prepare at 16 bpp, unarmed */
            rf_seed(&f, killed, bq1);
            n = proven_first_prepare(1, 0, w);
            CHECK_EQ_U(n, 19u);
            rf_apply(&f, w, n);
            m = rf_foreign(&f);
            CHECK(m & F_FBI_COMBINE, "old: the FBI's combine inputs still come from combineMode");
            CHECK(m & F_TMU_SELECTS, "old: the TMUs' combine inputs still rewired");
            CHECK(m & F_STENCIL, "old: the stencil enable survives a 16 bpp target");
            CHECK(rf_get(&f, RF_FBI, V3D_CLIPLEFTRIGHT1) & CLIP1_EN, "old: clip rect 1 still on");
            CHECK(m & F_TMU_CHROMA, "old: the TMU constant still in chromaRange");
            CHECK(!(m & F_SUBST), "old: substitution dormant (bit 30 still set)");
            if (killed) {
                /* chip 0 masked out: not one of the 19 writes landed - the
                 * target is still Glide's, D3D draws nothing (or into
                 * Glide's buffer) */
                CHECK(m & F_CHIP0_MASKED, "old: chip 0 still masked out");
                CHECK_EQ_U(f.dropped, 19u);
                CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_COLBUFFERADDR), GLIDE_CB);
                CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_RENDERMODE), GLIDE_RM);
                CHECK(rf_get(&f, RF_FBI, V3D_AACTRL) & AA_ENABLE,
                      "old: AA enable and the vertex offsets survive");
                CHECK(m & F_SLI, "old: SLI enable survives");
            } else {
                /* a clean close: the target lands, the combine does not move */
                CHECK_EQ_U(f.dropped, 0u);
                CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_COLBUFFERADDR), RT_OFF);
                CHECK(!(m & (F_CHIP0_MASKED | F_SLI | F_AA)), "clean close: restored by Glide");
            }
            /* FIXED: the baseline, then the same 19 writes */
            rf_seed(&f, killed, bq1);
            n = model_first_prepare(1, 1, 0, w);
            CHECK_EQ_U(n, 22u + 19u);
            rf_apply(&f, w, n);
            CHECK_EQ_U(rf_foreign(&f), 0u);
            CHECK(!rf_subst_armed(&f, RF_TMU0) && !rf_subst_armed(&f, RF_TMU1),
                  "no texture chroma substitution armed");
            CHECK_EQ_U(f.dropped, 0u);
            CHECK_EQ_U(f.early_exits, 0u);
            CHECK_EQ_U(f.chipmask, 0xffffffffu);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_COMBINEMODE), 0u);
            CHECK_EQ_U(rf_get(&f, RF_TMU0, V3D_COMBINEMODE), 0u);
            CHECK_EQ_U(rf_get(&f, RF_TMU1, V3D_COMBINEMODE), 0u);
            CHECK_EQ_U(rf_get(&f, RF_TMU0, V3D_CHROMARANGE), 0u);
            CHECK_EQ_U(rf_get(&f, RF_TMU1, V3D_CHROMARANGE), 0u);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_CHROMARANGE), 0u);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_STENCILMODE), 0u);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_STENCILOP), 0u);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_SLICTRL), 0u);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_AACTRL), 0u);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_CLIPLEFTRIGHT1), 0u);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_CLIPBOTTOMTOP1), 0u);
            /* ...and the target and the state landed, as the proven path writes them */
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_RENDERMODE), 0x001e0000u);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_COLBUFFERADDR), RT_OFF);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_AUXBUFFERADDR), Z_OFF);
            CHECK_EQ_U(rf_get(&f, RF_FBI, V3D_FBZMODE), ST_FBZMODE);
            CHECK_EQ_U(rf_get(&f, RF_TMU0, V3D_TEXTUREMODE), ST_TEX0);
        }
    }
}

TEST(a_baseline_without_the_tmu_chroma_write_arms_substitution) {
    /* the gap's literal list - combineMode = 0 and the FBI's chroma off -
     * over Glide's TMU constant colour (TMU combineMode bit 30 with the
     * constant in chromaRange, 0xffffffff): dormant before, and clearing bit
     * 30 ARMS it (SPEC L2825, L3534) - every texel matching the stale key
     * gets the constant. Under either answer to open question 1, since
     * "the FBI's chroma" names the FBI's copy. */
    static const vcr_regw gap[] = {
        { 0x214u, 0xffffffffu }, { 0x208u, 0u }, { 0x400u + 0x138u, 0u },
    };
    vcr_regw w[VCR_3D_BASE_MAX + 4], v[VCR_3D_BASE_MAX + 4];
    rfile f;
    unsigned n, i, k;
    int bq1;
    for (bq1 = 0; bq1 <= 1; bq1++) {
        memset(&f, 0, sizeof f);
        f.bq1 = bq1;
        f.chipmask = 0xffffffffu;
        rf_set(&f, RF_TMU0, V3D_COMBINEMODE, CM_NOSUBST);
        rf_set(&f, RF_TMU1, V3D_COMBINEMODE, CM_NOSUBST);
        rf_set(&f, RF_TMU0, V3D_CHROMARANGE, 0xffffffffu);
        rf_set(&f, RF_TMU1, V3D_CHROMARANGE, 0xffffffffu);
        CHECK(!rf_subst_armed(&f, RF_TMU0), "dormant under the TMU constant colour");
        {
            rfile g = f;
            rf_apply(&g, gap, 3);
            CHECK(rf_subst_armed(&g, RF_TMU0) && rf_subst_armed(&g, RF_TMU1),
                  "the gap's list ARMS substitution (the bug a naive fix ships)");
        }
        {
            rfile g = f;
            n = vcr_3d_d3d_baseline_seq(1, w);
            rf_apply(&g, w, n);
            CHECK(!rf_subst_armed(&g, RF_TMU0) && !rf_subst_armed(&g, RF_TMU1),
                  "ours: the TMU chromaRange is cleared before bit 30 is");
        }
        /* ours WITHOUT write 15 (the TMU0|TMU1 chromaRange) leans on open
         * question 1: safe only if a broadcast chromaRange reaches the TMU
         * copies. Write 15 stays until silicon answers it */
        n = vcr_3d_d3d_baseline_seq(1, w);
        for (i = k = 0; i < n; i++)
            if (w[i].off != V3D_TMU01 + V3D_CHROMARANGE)
                v[k++] = w[i];
        CHECK_EQ_U(k, 21u);
        {
            rfile g = f;
            rf_apply(&g, v, k);
            CHECK(rf_subst_armed(&g, RF_TMU0) == !bq1,
                  "without write 15, armed exactly when a broadcast misses the TMUs");
        }
    }
}

TEST(two_ppc_is_never_cleared_without_twelve_tmu_nops) {
    vcr_regw w[96], v[96];
    rfile f, g;
    unsigned n, i, k;
    /* a client killed in 2PPC (Glide's single-texture fast path; a clean
     * close clears it, a killed one does not) */
    memset(&f, 0, sizeof f);
    f.chipmask = 0xffffffffu;
    rf_set(&f, RF_FBI, V3D_COMBINEMODE, CM_2PPC);
    rf_set(&f, RF_TMU0, V3D_COMBINEMODE, CM_2PPC);
    rf_set(&f, RF_TMU1, V3D_COMBINEMODE, CM_2PPC);
    /* ours: twelve TMU nopCMD, then combineMode 0 */
    g = f;
    n = vcr_3d_d3d_baseline_seq(1, w);
    rf_apply(&g, w, n);
    CHECK_EQ_U(g.early_exits, 0u);
    CHECK(!rf_2ppc(&g), "2PPC off after the baseline");
    /* combineMode BEFORE the NOPs: flagged */
    for (i = k = 0; i < n; i++)
        if ((w[i].off & 0x3ffu) == V3D_COMBINEMODE)
            v[k++] = w[i];
    for (i = 0; i < n; i++)
        if ((w[i].off & 0x3ffu) != V3D_COMBINEMODE)
            v[k++] = w[i];
    g = f;
    rf_apply(&g, v, k);
    CHECK_EQ_U(g.early_exits, 1u);
    /* eleven NOPs: flagged */
    for (i = k = 0; i < n; i++)
        if (!(i == 2 && (w[i].off & 0x3ffu) == V3D_NOPCMD))
            v[k++] = w[i];
    CHECK_EQ_U(k, 21u);
    g = f;
    rf_apply(&g, v, k);
    CHECK_EQ_U(g.early_exits, 1u);
    /* the release reset's broadcast NOPs reach the TMUs too: not flagged */
    g = f;
    n = vcr_3d_glide_reset_seq(w);
    rf_apply(&g, w, n);
    CHECK_EQ_U(g.early_exits, 0u);
    /* what 2PPC residue does to the proven path: a two-stage draw's TMU0
     * writes reach TMU1 and TMU1's reach TMU0 - both TMUs end with stage 1's
     * state, stage 0's texture is gone (L2838) */
    g = f;
    n = proven_first_prepare(1, 1, w);
    rf_apply(&g, w, n);
    CHECK_EQ_U(rf_get(&g, RF_TMU0, V3D_TEXTUREMODE), ST_TEX1);
    CHECK_EQ_U(rf_get(&g, RF_TMU1, V3D_TEXTUREMODE), ST_TEX1);
    CHECK(rf_2ppc(&g), "old: still in 2PPC");
    /* armed: each TMU keeps its own */
    g = f;
    n = model_first_prepare(1, 1, 1, w);
    rf_apply(&g, w, n);
    CHECK_EQ_U(rf_get(&g, RF_TMU0, V3D_TEXTUREMODE), ST_TEX0);
    CHECK_EQ_U(rf_get(&g, RF_TMU1, V3D_TEXTUREMODE), ST_TEX1);
    CHECK_EQ_U(g.early_exits, 0u);
}

TEST(the_off_path_is_the_proven_sequence) {
    vcr_regw got[96], want[96];
    unsigned gn, wn, napalm;
    int two;
    for (two = 0; two <= 1; two++) {
        for (napalm = 0; napalm <= 1; napalm++) {
            /* unarmed (the default): the proven first prepare, write for write -
             * Voodoo3 6 target writes, VSA-100 16 bpp 7, then the state */
            wn = proven_first_prepare(napalm, two, want);
            gn = model_first_prepare(0, napalm, two, got);
            CHECK_EQ_U(gn, wn);
            CHECK(gn == wn && same(got, want, wn), "unarmed: byte-for-byte the proven path");
            CHECK_EQ_U(wn, (napalm ? 7u : 6u) + (two ? 16u : 12u));
        }
        /* armed on a Banshee/Voodoo3: still exactly the proven path */
        wn = proven_first_prepare(0, two, want);
        gn = model_first_prepare(1, 0, two, got);
        CHECK(gn == wn && same(got, want, wn), "armed on a Voodoo3: nothing added");
        /* armed on a VSA-100: the baseline is a PREFIX, and the proven
         * writes follow it unchanged */
        wn = proven_first_prepare(1, two, want);
        gn = model_first_prepare(1, 1, two, got);
        CHECK_EQ_U(gn, 22u + wn);
        CHECK(gn == 22u + wn && same(got, g03_ref, 22) && same(got + 22, want, wn),
              "armed: the 22, then the proven writes unchanged");
    }
}

TEST(g51_d3d_sli_must_replace_the_baselines_sli_off_and_chip_mask) {
    /* today's HAL renders on chip 0 alone, so the baseline turns chip 0's SLI
     * off and hands it every write. G51 (D3D SLI) MUST replace these two
     * writes with D3D's own SLI values: left as they are, the first DP2 of
     * every frame would switch an SLI D3D back to one chip. When G51 changes
     * them, it owns them - update G03's table and this test together. */
    vcr_regw w[VCR_3D_BASE_MAX + 4];
    rfile f;
    unsigned n = vcr_3d_d3d_baseline_seq(1, w), i, sli = 0, mask = 0;
    for (i = 0; i < n; i++) {
        if ((w[i].off & 0x3ffu) == V3D_SLICTRL) {
            sli++;
            CHECK_EQ_U(w[i].val, 0u);
        }
        if ((w[i].off & 0x3ffu) == V3D_CHIPMASK) {
            mask++;
            CHECK_EQ_U(w[i].val, VCR_3D_CHIPMASK_ALL);
        }
    }
    CHECK_EQ_U(sli, 1u);
    CHECK_EQ_U(mask, 1u);
    memset(&f, 0, sizeof f);
    f.chipmask = 0xfu;                      /* what an SLI D3D (G51) might set: 4 chips, SLI on */
    rf_set(&f, RF_FBI, V3D_SLICTRL, 0x05000301u);
    rf_apply(&f, w, n);
    CHECK(!(rf_get(&f, RF_FBI, V3D_SLICTRL) & SLI_ENABLE), "the baseline turns SLI off");
    CHECK_EQ_U(f.chipmask, 0xffffffffu);
}

/* VcrDd3dBaseline's room waits: (i & 7) == 0 && !VcrDdRoom(pd, n - i < 8 ?
 * n - i : 8), Reset3D's chunking (tests/python pins the expression) */
static unsigned room_requests(unsigned n, unsigned *req)
{
    unsigned i, k = 0;
    for (i = 0; i < n; i++)
        if ((i & 7u) == 0)
            req[k++] = n - i < 8u ? n - i : 8u;
    return k;
}

TEST(the_baseline_waits_for_room_eight_entries_at_a_time) {
    /* never more than 8 free entries at once: the FIFO's full count is
     * learned at init (g2d_fifo_full), not assumed, and a request for 22
     * could spin into a give-up on a FIFO that reports fewer. 3 waits = 3
     * status reads, part of the ~4-6 us a drawing call costs (design 2.7) */
    unsigned req[8], k = room_requests(VCR_3D_BASE_MAX, req), i, sum = 0;
    CHECK_EQ_U(k, 3u);
    CHECK_EQ_U(req[0], 8u);
    CHECK_EQ_U(req[1], 8u);
    CHECK_EQ_U(req[2], 6u);
    for (i = 0; i < k; i++) {
        CHECK(req[i] <= 8u, "never more than 8 at once");
        sum += req[i];
    }
    CHECK_EQ_U(sum, VCR_3D_BASE_MAX);
}

TEST(the_residue_read_flags_what_the_hal_never_writes_and_reads_before_the_baseline) {
    /* design 2.4 (log-only, the same bit): at each context's first baseline
     * the six readable registers are read BEFORE the baseline writes, and one
     * WARN names what the last writer left that the HAL never writes. */
    rfile f;
    vcr_regw w[VCR_3D_BASE_MAX + 4];
    unsigned n, before, after;
    /* each class a bit of its own */
    CHECK_EQ_U(VCR_3D_RES_STENCIL | VCR_3D_RES_CLIP1 | VCR_3D_RES_RENDER | VCR_3D_RES_FBZ, 0xfu);
    /* what the HAL itself leaves - another D3D context's target and state at
     * 16 or 32 bpp - is never foreign: a WARN at every context would bury
     * the one that matters */
    CHECK_EQ_U(vcr_3d_residue_found(0, 0, 0, 0, 0), 0u);
    CHECK_EQ_U(vcr_3d_residue_found(0x001e0000u, FZ_RECTCLIP | FZ_RGBWRITE | FZ_DITHER |
                                    FZ_DEPTH | FZ_ZFUNC(7) | FZ_ZAWRITE, 0, 0, 0), 0u);
    CHECK_EQ_U(vcr_3d_residue_found(0x001e0002u, FZ_RECTCLIP | FZ_RGBWRITE, 0, 0, 0), 0u);
    /* ... read from the target sequence itself: the renderMode it writes, both depths */
    CHECK_EQ_U(vcr_3d_residue_found(vcr_rt_rendermode(VCR_RT_16), 0, 0, 0, 0), 0u);
    CHECK_EQ_U(vcr_3d_residue_found(vcr_rt_rendermode(VCR_RT_32), 0, 0, 0, 0), 0u);
    /* a stencil reference / test mask with neither the enable nor a write
     * mask is inert */
    CHECK_EQ_U(vcr_3d_residue_found(0, 0, 0x0000ffffu, 0, 0), 0u);
    /* each class alone */
    CHECK_EQ_U(vcr_3d_residue_found(0, 0, 0x01000000u, 0, 0), VCR_3D_RES_STENCIL);
    CHECK_EQ_U(vcr_3d_residue_found(0, 0, 0x00ff0000u, 0, 0), VCR_3D_RES_STENCIL);
    CHECK_EQ_U(vcr_3d_residue_found(0, 0, 0x01ffff00u, 0, 0), VCR_3D_RES_STENCIL);
    CHECK_EQ_U(vcr_3d_residue_found(0, 0, 0, 0x80000100u, 0), VCR_3D_RES_CLIP1);
    CHECK_EQ_U(vcr_3d_residue_found(0, 0, 0, 0, 0x00000001u), VCR_3D_RES_CLIP1);
    CHECK_EQ_U(vcr_3d_residue_found(0x001e0000u | (1u << 21), 0, 0, 0, 0), VCR_3D_RES_RENDER);
    CHECK_EQ_U(vcr_3d_residue_found(0x001e0000u | (1u << 25), 0, 0, 0, 0), VCR_3D_RES_RENDER);
    CHECK_EQ_U(vcr_3d_residue_found(0, 1u << 1, 0, 0, 0), VCR_3D_RES_FBZ);
    CHECK_EQ_U(vcr_3d_residue_found(0, 1u << 2, 0, 0, 0), VCR_3D_RES_FBZ);
    CHECK_EQ_U(vcr_3d_residue_found(0, 1u << 12, 0, 0, 0), VCR_3D_RES_FBZ);
    CHECK_EQ_U(vcr_3d_residue_found(0, 1u << 3, 0, 0, 0), 0u);     /* not in the list */
    /* the read must come BEFORE the baseline: after it, stencil and clip
     * rect 1 read 0 and that evidence is gone (renderMode and fbzMode the
     * baseline never touches) */
    rf_seed(&f, 0, 0);
    rf_set(&f, RF_FBI, V3D_FBZMODE, 0x00001207u);   /* Glide's: chroma key, stipple, pattern */
    before = vcr_3d_residue_found(rf_get(&f, RF_FBI, V3D_RENDERMODE),
                                  rf_get(&f, RF_FBI, V3D_FBZMODE),
                                  rf_get(&f, RF_FBI, V3D_STENCILMODE),
                                  rf_get(&f, RF_FBI, V3D_CLIPLEFTRIGHT1),
                                  rf_get(&f, RF_FBI, V3D_CLIPBOTTOMTOP1));
    CHECK_EQ_U(before, VCR_3D_RES_STENCIL | VCR_3D_RES_CLIP1 | VCR_3D_RES_RENDER |
                       VCR_3D_RES_FBZ);
    n = vcr_3d_d3d_baseline_seq(1, w);
    rf_apply(&f, w, n);
    after = vcr_3d_residue_found(rf_get(&f, RF_FBI, V3D_RENDERMODE),
                                 rf_get(&f, RF_FBI, V3D_FBZMODE),
                                 rf_get(&f, RF_FBI, V3D_STENCILMODE),
                                 rf_get(&f, RF_FBI, V3D_CLIPLEFTRIGHT1),
                                 rf_get(&f, RF_FBI, V3D_CLIPBOTTOMTOP1));
    CHECK_EQ_U(after, VCR_3D_RES_RENDER | VCR_3D_RES_FBZ);
    CHECK(after != before, "read after the baseline: the stencil and clip1 evidence is lost");
}

MUNIT_MAIN("vcr-kmd 3D register sequences (targets, Glide release, D3D baseline)", {
    RUN(the_offsets_are_the_gpl_headers);
    RUN(a_voodoo3_target_is_the_six_writes_it_always_was);
    RUN(a_vsa100_16bpp_target_is_the_proven_seven_whatever_d3d32_says);
    RUN(thirty_two_bpp_is_programmed_only_with_d3d32);
    RUN(a_format_nobody_decided_on_is_never_programmed);
    RUN(the_z_buffer_must_fit_the_target);
    RUN(a_z_at_video_memory_offset_zero_is_a_z);
    RUN(the_target_pitch_obeys_the_z_rule);
    RUN(the_tiled_lab_off_leaves_every_target_as_it_was);
    RUN(the_tiled_lab_armed_changes_the_strides_alone);
    RUN(the_z_list_follows_the_render_depths_not_the_desktop);
    RUN(a_depth_clear_never_touches_the_top_byte);
    RUN(the_glide_release_reset_is_exactly_this);
    RUN(the_idle_rule_is_vcr_dd2dsync_s);
    RUN(the_reset_writes_nothing_into_a_chip_that_is_not_idle);
    RUN(the_reset_writes_nothing_while_glide_s_command_fifo_is_on);
    RUN(the_d3d_baseline_is_exactly_this);
    RUN(the_baseline_is_nothing_on_a_banshee_or_voodoo3);
    RUN(glide_residue_survives_the_proven_sequence_and_not_the_baseline);
    RUN(a_baseline_without_the_tmu_chroma_write_arms_substitution);
    RUN(two_ppc_is_never_cleared_without_twelve_tmu_nops);
    RUN(the_off_path_is_the_proven_sequence);
    RUN(g51_d3d_sli_must_replace_the_baselines_sli_off_and_chip_mask);
    RUN(the_baseline_waits_for_room_eight_entries_at_a_time);
    RUN(the_residue_read_flags_what_the_hal_never_writes_and_reads_before_the_baseline);
})
