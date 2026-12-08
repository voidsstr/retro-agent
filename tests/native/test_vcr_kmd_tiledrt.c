/* test_vcr_kmd_tiledrt.c - TRUE-SOURCE test of voodoo-cleanroom/vcr-kmd/include/
 * vcr_tiledrt.h: tiled render targets through private shadows (Diag\D3DFeat bit 0).
 *
 * What it proves:
 *   - every use asks for the right copy, and only one: a draw after a CPU or 2D
 *     write copies the linear memory back into the shadow first; a Lock, a Blt
 *     or a flip after a draw resolves the shadow first; nothing else copies;
 *   - System Shock 2's measured frame (3D, then ~3 HUD Locks, then a flip; two
 *     chain buffers in turn) costs exactly 2 copies a frame in steady state, and
 *     a game that only draws and flips costs 1;
 *   - the shadow's size is Glide's tiled footprint, and a pitch that is not a
 *     whole number of tiles (800x600x16) stays linear;
 *   - the 2D words carry SSTG_IS_TILED and the stride in tiles.
 * Old-buggy value (the tiled buffer lab, which this replaces for play): NO copy
 * on any use - every Lock read tiled memory as linear (scrambled HUD).
 */
#include <string.h>
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_tiledrt.h"

static unsigned need(unsigned state, unsigned use, unsigned *next)
{
    return vcr_trt_need(state, use, next);
}

TEST(each_use_asks_for_one_copy_at_most) {
    unsigned n;
    /* a draw: copies back only when the linear memory is newer */
    CHECK_EQ_U(need(VCR_TRT_SYNC, VCR_TRT_USE_DRAW, &n), VCR_TRT_COPY_NONE);
    CHECK_EQ_U(n, VCR_TRT_SHADOW);
    CHECK_EQ_U(need(VCR_TRT_SHADOW, VCR_TRT_USE_DRAW, &n), VCR_TRT_COPY_NONE);
    CHECK_EQ_U(n, VCR_TRT_SHADOW);
    CHECK_EQ_U(need(VCR_TRT_LINEAR, VCR_TRT_USE_DRAW, &n), VCR_TRT_COPY_UNRESOLVE);
    CHECK_EQ_U(n, VCR_TRT_SHADOW);
    /* a Lock that may write: resolves only when the shadow is newer; linear after */
    CHECK_EQ_U(need(VCR_TRT_SHADOW, VCR_TRT_USE_LOCK, &n), VCR_TRT_COPY_RESOLVE);
    CHECK_EQ_U(n, VCR_TRT_LINEAR);
    CHECK_EQ_U(need(VCR_TRT_SYNC, VCR_TRT_USE_LOCK, &n), VCR_TRT_COPY_NONE);
    CHECK_EQ_U(n, VCR_TRT_LINEAR);
    CHECK_EQ_U(need(VCR_TRT_LINEAR, VCR_TRT_USE_LOCK, &n), VCR_TRT_COPY_NONE);
    CHECK_EQ_U(n, VCR_TRT_LINEAR);
    /* read-only uses and a flip: resolve, then both copies agree (or the linear
     * one stays newer) */
    CHECK_EQ_U(need(VCR_TRT_SHADOW, VCR_TRT_USE_LOCK_RO, &n), VCR_TRT_COPY_RESOLVE);
    CHECK_EQ_U(n, VCR_TRT_SYNC);
    CHECK_EQ_U(need(VCR_TRT_SHADOW, VCR_TRT_USE_BLT_SRC, &n), VCR_TRT_COPY_RESOLVE);
    CHECK_EQ_U(n, VCR_TRT_SYNC);
    CHECK_EQ_U(need(VCR_TRT_SHADOW, VCR_TRT_USE_FLIP_TO, &n), VCR_TRT_COPY_RESOLVE);
    CHECK_EQ_U(n, VCR_TRT_SYNC);
    CHECK_EQ_U(need(VCR_TRT_LINEAR, VCR_TRT_USE_FLIP_TO, &n), VCR_TRT_COPY_NONE);
    CHECK_EQ_U(n, VCR_TRT_LINEAR);
    CHECK_EQ_U(need(VCR_TRT_SYNC, VCR_TRT_USE_FLIP_TO, &n), VCR_TRT_COPY_NONE);
    CHECK_EQ_U(n, VCR_TRT_SYNC);
    /* a Blt that writes: resolve first (a Blt need not cover every pixel) */
    CHECK_EQ_U(need(VCR_TRT_SHADOW, VCR_TRT_USE_BLT_DST, &n), VCR_TRT_COPY_RESOLVE);
    CHECK_EQ_U(n, VCR_TRT_LINEAR);
    /* an unknown use is treated as a write */
    CHECK_EQ_U(need(VCR_TRT_SHADOW, VCR_TRT_USE_COUNT, &n), VCR_TRT_COPY_RESOLVE);
    CHECK_EQ_U(n, VCR_TRT_LINEAR);
}

/* a chain of `nbuf` buffers; each frame draws into the back one, makes `locks`
 * Locks of it, and flips to it. Returns the copies made over `frames` frames
 * after a warm-up of 4 frames */
static unsigned frames_copies(unsigned nbuf, unsigned locks, unsigned frames)
{
    unsigned st[4] = { VCR_TRT_SYNC, VCR_TRT_SYNC, VCR_TRT_SYNC, VCR_TRT_SYNC };
    unsigned f, k, back = 1, copies = 0, n;
    for (f = 0; f < frames + 4; f++) {
        unsigned c = 0;
        c += need(st[back], VCR_TRT_USE_DRAW, &n) != VCR_TRT_COPY_NONE;
        st[back] = n;
        c += need(st[back], VCR_TRT_USE_DRAW, &n) != VCR_TRT_COPY_NONE;  /* more draws */
        st[back] = n;
        for (k = 0; k < locks; k++) {
            c += need(st[back], VCR_TRT_USE_LOCK, &n) != VCR_TRT_COPY_NONE;
            st[back] = n;
        }
        c += need(st[back], VCR_TRT_USE_FLIP_TO, &n) != VCR_TRT_COPY_NONE;
        st[back] = n;
        back = (back + 1) % nbuf;
        if (f >= 4)
            copies += c;
    }
    return copies;
}

TEST(system_shock_2s_frame_costs_two_copies) {
    /* measured: ~3 CPU Locks a frame over the chain (6118 Locks / 2040 frames) */
    CHECK_EQ_U(frames_copies(2, 3, 100), 200);      /* one resolve + one unresolve */
    CHECK_EQ_U(frames_copies(3, 3, 99), 198);       /* triple buffered: the same */
    /* a game that only draws and flips: one resolve a frame */
    CHECK_EQ_U(frames_copies(2, 0, 100), 100);
    /* the old-buggy lab copied nothing - and read scrambled memory 3x a frame */
    CHECK(frames_copies(2, 3, 100) != 0, "the shadow is resolved before every Lock");
}

TEST(the_shadow_is_glides_footprint) {
    unsigned t = 0;
    /* 1024x768x16: pitch 2048 = 16 tiles, 24 tile rows */
    CHECK_EQ_U(vcr_trt_shadow_bytes(2048, 768, &t), 16u * 24u * 4096u);
    CHECK_EQ_U(t, 16);
    /* 1280x960x32: 40 tiles, 30 rows */
    CHECK_EQ_U(vcr_trt_shadow_bytes(5120, 960, &t), 40u * 30u * 4096u);
    /* 1600x1200x16: 25 tiles, 37.5 -> 38 rows (the last row padded) */
    CHECK_EQ_U(vcr_trt_shadow_bytes(3200, 1200, &t), 25u * 38u * 4096u);
    /* 800x600x16: pitch 1600 is 12.5 tiles - stays linear */
    CHECK_EQ_U(vcr_trt_shadow_bytes(1600, 600, &t), 0);
    /* past the 7-bit stride (2048x? at 64 bpp would be 128 tiles) */
    CHECK_EQ_U(vcr_trt_shadow_bytes(128u * 128u, 480, &t), 0);
    CHECK_EQ_U(vcr_trt_shadow_bytes(2048, 0, &t), 0);
    CHECK_EQ_U(vcr_trt_shadow_bytes(0, 768, &t), 0);
}

TEST(the_2d_words_say_tiled) {
    CHECK_EQ_U(vcr_trt_2d_base(0x00180000u), 0x80180000u);
    CHECK_EQ_U(vcr_trt_2d_base(0xfc180000u), 0x80180000u);      /* base field 25:0 only */
    CHECK_EQ_U(vcr_trt_2d_format(16, 3), 0x00030010u);          /* 16 tiles, 16 bpp */
    CHECK_EQ_U(vcr_trt_2d_format(40, 5), 0x00050028u);          /* 40 tiles, 32 bpp */
}

/* A STALE ENTRY (.124, 2026-12-08): d3dprobe fullscreen at 1024x768x32 - the
 * desktop's own mode, so no mode change and no DrvDisableDirectDraw - left the
 * back buffer's entry (block 0x300000, 1024x768 pitch 4096, a flip-chain
 * colour buffer). The next WINDOWED device's back buffer (256x256 pitch 1024,
 * no DDSCAPS_FLIP) was allocated on that block, and every Lock resolved the
 * old frame over it: 40 of 42 windowed checks black. The old code looked the
 * block up and copied - it had no notion of ownership at all, so the buggy
 * answer to "does this entry count?" was always yes. */
TEST(a_block_handed_to_another_surface_is_not_its_shadow) {
    const unsigned chain = VCR_TRT_S_FLIP, z = VCR_TRT_S_ZBUFFER;
    /* the chain buffer it was made for, and a new chain of the same size: ours */
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 0, 4096, 1024, 768, chain), 1);
    /* the .124 case: a windowed back buffer (no FLIP) on the old block */
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 0, 1024, 256, 256, 0), 0);
    /* ... even one of the very same size: still not a flip-chain buffer */
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 0, 4096, 1024, 768, 0), 0);
    /* a new chain on the block at another pitch (depth) or height */
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 0, 2048, 1024, 768, chain), 0);
    CHECK_EQ_U(vcr_trt_owns(1280, 640, 480, 0, 1280, 640, 400, chain), 0);
    /* a texture that is also FLIP-capable never had a shadow */
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 0, 4096, 1024, 768, chain | VCR_TRT_S_TEXTURE), 0);
    /* system memory never */
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 0, 4096, 1024, 768, chain | VCR_TRT_S_SYSMEM), 0);
    /* a Z entry: owned only by a Z of the same geometry */
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 1, 4096, 1024, 768, z), 1);
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 1, 4096, 1024, 768, chain), 0);
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 1, 2048, 512, 768, z), 0);
    /* a colour entry is never owned by a Z on its block */
    CHECK_EQ_U(vcr_trt_owns(4096, 1024, 768, 0, 4096, 1024, 768, z), 0);
}

MUNIT_MAIN("vcr-kmd tiled render targets (vcr_tiledrt.h)", {
    RUN(each_use_asks_for_one_copy_at_most);
    RUN(system_shock_2s_frame_costs_two_copies);
    RUN(the_shadow_is_glides_footprint);
    RUN(the_2d_words_say_tiled);
    RUN(a_block_handed_to_another_surface_is_not_its_shadow);
})
