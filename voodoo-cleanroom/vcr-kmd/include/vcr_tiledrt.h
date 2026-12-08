/*
 * vcr_tiledrt.h - TILED RENDER TARGETS through private shadows: which copy a
 * chain surface needs before each use. Integer only, Win32-free: the display
 * DLL decides with it (display/vcrdd_trt.c) and tests/native/
 * test_vcr_kmd_tiledrt.c compiles it as is. Diag\D3DFeat bit 0
 * (VCR_D3DFEAT_TILEDRT), off unless armed.
 *
 * WHY. One VSA-100 fills 2.2x faster into TILED colour + Z buffers than into
 * the linear ones this HAL draws into (texture + Z 0.252 -> 0.563 px/clk at
 * 1024x768x16, evidence/perf_1205/tiledlab), and System Shock 2 ran ~33.9 fps
 * on tiled buffers against 19.2 linear (evidence/perf_1205/ss2_flicker, the
 * lab armed in the game). The lab only re-strided the game's own buffers, so
 * the monitor, every Lock (SS2 makes ~3 a frame, for its HUD) and every 2D
 * blit saw tiled memory as linear - scrambled. This is the product form.
 *
 * THE DESIGN (single chip; G51 S1 reaches the same end with a private tiled
 * chain shown through the overlay - this is the smaller step that leaves the
 * scan-out, the desktop, Lock and Blt exactly as they are):
 *   - each eligible surface (a flip-chain buffer, or the Z attached to one)
 *     keeps its own LINEAR memory, which DirectDraw owns, flips, locks and
 *     blits as today, and gets a private TILED SHADOW from the heap: 4 KB
 *     aligned, tiles x tile rows x 4 KB (vcr_tiled_footprint);
 *   - the 3D engine draws into the shadow, at the tiled stride;
 *   - before anything else looks at the surface - the video processor (a flip
 *     TO it), the CPU (a Lock), the 2D engine (a Blt from or to it) - one 2D
 *     blit RESOLVES the shadow into the linear memory (the 2D engine reads a
 *     tiled source with SSTG_IS_TILED, bit 31 of srcBaseAddr, and the stride
 *     in tiles: vendor DDBLT32.C);
 *   - after something WROTE the linear memory (a Lock that was not read-only,
 *     a Blt to it), the next 3D draw first copies it back into the shadow
 *     (an UNRESOLVE: linear source, tiled destination);
 *   - nothing is copied twice: a surface is in one of three states and each
 *     use asks for at most one copy.
 * Drawing never touches memory the video processor may be showing, so the
 * flip wait (Diag\D3DSafe bit 4) finds nothing to wait for in the draw path:
 * the resolve into the next back buffer comes a whole frame of rendering after
 * the flip that took it off the screen (it still asks flip_done first).
 */
#ifndef VCR_TILEDRT_H
#define VCR_TILEDRT_H

#include "vcr_tiled.h"

/* a surface's state: which copy is current */
#define VCR_TRT_SYNC        0u      /* shadow == linear (just made, or just resolved) */
#define VCR_TRT_SHADOW      1u      /* the 3D engine drew since: the shadow is newer */
#define VCR_TRT_LINEAR      2u      /* the CPU or the 2D engine wrote: the linear is newer */

/* the uses the glue reports */
#define VCR_TRT_USE_DRAW        0u  /* a 3D draw or clear into it (DP2, Clear2) */
#define VCR_TRT_USE_LOCK        1u  /* a Lock that may write (no DDLOCK_READONLY) */
#define VCR_TRT_USE_LOCK_RO     2u  /* a DDLOCK_READONLY Lock */
#define VCR_TRT_USE_BLT_SRC     3u  /* the source of a 2D Blt (read) */
#define VCR_TRT_USE_BLT_DST     4u  /* the destination of a 2D Blt (write) */
#define VCR_TRT_USE_FLIP_TO     5u  /* a flip that will put it on the screen */
#define VCR_TRT_USE_COUNT       6u

/* the copy a use needs first */
#define VCR_TRT_COPY_NONE       0u
#define VCR_TRT_COPY_RESOLVE    1u  /* shadow (tiled) -> linear */
#define VCR_TRT_COPY_UNRESOLVE  2u  /* linear -> shadow (tiled) */

/* vcr_trt_need: the copy `use` needs on a surface in `state`, and the state
 * after it. A Blt that writes the WHOLE surface still resolves first (a Blt
 * cannot be assumed to cover every pixel - colour keys, clips): correctness
 * over one copy. */
static __inline unsigned vcr_trt_need(unsigned state, unsigned use, unsigned *next)
{
    unsigned copy = VCR_TRT_COPY_NONE;
    switch (use) {
    case VCR_TRT_USE_DRAW:
        if (state == VCR_TRT_LINEAR)
            copy = VCR_TRT_COPY_UNRESOLVE;
        *next = VCR_TRT_SHADOW;
        break;
    case VCR_TRT_USE_LOCK:
    case VCR_TRT_USE_BLT_DST:
        if (state == VCR_TRT_SHADOW)
            copy = VCR_TRT_COPY_RESOLVE;
        *next = VCR_TRT_LINEAR;
        break;
    case VCR_TRT_USE_LOCK_RO:
    case VCR_TRT_USE_BLT_SRC:
    case VCR_TRT_USE_FLIP_TO:
        if (state == VCR_TRT_SHADOW)
            copy = VCR_TRT_COPY_RESOLVE;
        *next = state == VCR_TRT_LINEAR ? VCR_TRT_LINEAR : VCR_TRT_SYNC;
        break;
    default:            /* an unknown use: resolve, and trust the linear copy after */
        if (state == VCR_TRT_SHADOW)
            copy = VCR_TRT_COPY_RESOLVE;
        *next = VCR_TRT_LINEAR;
        break;
    }
    return copy;
}

/* The shadow's geometry: a surface `pitch` bytes wide (a whole number of
 * tiles, 1..127) and `height` lines (1..2048) gets tiles = pitch / 128 and
 * ceil(height / 32) tile rows. Returns its bytes (a whole number of pages),
 * or 0 when vcr_tiled_check would refuse the pitch - the surface then stays
 * linear, as today. The allocation must be 4 KB aligned. */
static __inline unsigned vcr_trt_shadow_bytes(unsigned pitch, unsigned height, unsigned *tiles)
{
    if (!pitch || pitch % VCR_TILE_BYTES || pitch / VCR_TILE_BYTES > VCR_TILE_STRIDE_MAX ||
        !height || height > 2048u)
        return 0;
    *tiles = pitch / VCR_TILE_BYTES;
    return vcr_tiled_footprint(pitch, height);
}

/* Does the surface now at a shadow's LINEAR block OWN that shadow? The table
 * is keyed by the block, and a block DirectDraw freed and handed to another
 * surface can keep its entry: on .124 (2026-12-08) a fullscreen session at the
 * desktop's own mode, 1024x768x32, left its back buffer's entry behind (no
 * mode change, so no DrvDisableDirectDraw cleared the table), the next
 * WINDOWED device's back buffer was allocated on that block, and every Lock
 * "resolved" the old fullscreen frame over it: 40 of d3dprobe's 42 windowed
 * checks read black or garbage until a mode change. A shadow is owned only by
 * the kind of surface it was made for - a flip-chain colour buffer that is not
 * a texture, or a Z - in video memory, with the same pitch, width and height.
 * Anything else at that block makes the entry STALE: the glue drops it (and
 * frees its shadow) and copies nothing. s_kind is VCR_TRT_S_* bits. */
#define VCR_TRT_S_FLIP      1u      /* DDSCAPS_FLIP */
#define VCR_TRT_S_TEXTURE   2u      /* DDSCAPS_TEXTURE */
#define VCR_TRT_S_ZBUFFER   4u      /* DDSCAPS_ZBUFFER */
#define VCR_TRT_S_SYSMEM    8u      /* DDSCAPS_SYSTEMMEMORY */
static __inline int vcr_trt_owns(unsigned e_pitch, unsigned e_w, unsigned e_h, unsigned e_is_z,
                                 unsigned s_pitch, unsigned s_w, unsigned s_h, unsigned s_kind)
{
    if (s_kind & VCR_TRT_S_SYSMEM)
        return 0;
    if (e_is_z) {
        if (!(s_kind & VCR_TRT_S_ZBUFFER))
            return 0;
    } else if (!(s_kind & VCR_TRT_S_FLIP) || (s_kind & VCR_TRT_S_TEXTURE)) {
        return 0;
    }
    return s_pitch == e_pitch && s_w == e_w && s_h == e_h;
}

/* The 2D engine's base and format words for a tiled shadow at `off` (4 KB
 * aligned): SSTG_IS_TILED in the base, the stride in tiles (bits 6:0) in
 * the format with the pixel format in bits 19:16 (vendor H3GDEFS.H
 * SSTG_IS_TILED, SSTG_SRC_TILE_STRIDE / SSTG_DST_TILE_STRIDE). */
#define VCR_TRT_2D_TILED        0x80000000u
static __inline unsigned vcr_trt_2d_base(unsigned off)
{
    return (off & 0x03ffffffu) | VCR_TRT_2D_TILED;
}
static __inline unsigned vcr_trt_2d_format(unsigned tiles, unsigned pixfmt)
{
    return (tiles & 0x7fu) | ((pixfmt & 0xfu) << 16);
}

#endif /* VCR_TILEDRT_H */
