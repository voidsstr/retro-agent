/*
 * vcr_tiled.h - the VSA-100's TILED colour/aux buffer addressing as integer
 * rules: whether a buffer can be rendered tiled, the stride word that says
 * so, and the patch that puts that word into the target sequence vcr_3dseq.h
 * builds. Integer only and Win32-free: the display DLL's tiled buffer lab
 * (display/vcrdd_lab.c) decides with it, VcrDd3dTarget patches with it, and
 * tests/native/test_vcr_kmd_tiled.c + test_vcr_kmd_d3dseq.c compile it as is.
 *
 * MEASUREMENT ONLY. The Direct3D HAL renders into LINEAR buffers and that is
 * the product path, unchanged. The lab (VCR_ESC_LAB, `vcrctl lab set <hex>`)
 * exists to A/B fill rates on silicon - linear vs tiled Z vs tiled Z + tiled
 * colour - because one chip fills 0.236-0.955 px/clk under our HAL and 1.89-
 * 1.98 under Glide, which renders tiled (evidence/ss2_1204). Off unless an
 * operator arms it, RAM only: a reboot (the DLL reloading) clears it.
 *
 * THE LAYOUT (VSA-100 spec, colBufferStride 0x1f0 / auxBufferStride 0x1f8 and
 * the tiled address map; Glide h5 gsst.c 2191-2197 and 2957-2959, h3defs.h
 * SST_BUFFER_*):
 *   - a tile is 128 bytes x 32 lines = 4 KB, one page (h5 gsst.c
 *     TILE_WIDTH_PXLS 64 at BYTES_PER_PIXEL 2, TILE_HEIGHT_PXLS 32);
 *   - tiled, the stride register holds the width in TILES in bits 6:0
 *     (SST_BUFFER_TILE_STRIDE) and SST_BUFFER_MEMORY_TILED, bit 15 - Glide
 *     writes colBufferStride = auxBufferStride = strideInTiles | bit 15;
 *     linear it holds bytes in bits 13:0 (BS_LINEAR_STRIDE);
 *   - the base register keeps its place (bits 25:4), but tiled the chip reads
 *     it as tile page 25:12, Y 11:7, X 6:0 (SST_BUFFER_BASE_T/_Y/_X): a base
 *     on a page has Y = X = 0, so the value written is the same byte offset in
 *     both modes - and only such a base is offered here;
 *   - page of (x bytes, y lines) = base page + (y / 32) * tiles + x / 128.
 * So h rows tiled sit in tiles * ceil(h / 32) pages; linear they span pitch *
 * h bytes. The two are the SAME bytes exactly when pitch is a whole number of
 * tiles and h a whole number of tile rows - otherwise the drawn rows reach
 * (tiles - 1) * 128 * (32 - h % 32) bytes past the linear buffer's end (their
 * pages pitch * (32 - h % 32)), into whatever the heap placed there. A
 * refusal is the answer then, unless the caller can show the whole pages are
 * its own (alloc).
 *
 * What the lab does NOT make right, and logs instead (vcrdd_lab.c): the CPU
 * (Lock, the HEL), the 2D engine (Blt, a windowed Present) and the video
 * processor's scan-out (a flip) all see video memory LINEARLY, so a tiled
 * buffer reads back - and shows on the monitor - scrambled. The 3D engine's
 * own fastfill (Clear2) goes through these registers and is right. The TMU
 * has no tiled texture layout either (only the colour/aux stride words carry
 * SST_BUFFER_MEMORY_TILED, h3defs.h), and TEXBLT copies with the CPU: so a
 * colour target that is also a TEXTURE - render to texture, which the TMU
 * samples and TEXBLT copies linearly - is never offered tiled
 * (VCR_TILED_WHY_TEXTURE). A Z is never a texture here: the HAL lists no
 * depth texture format.
 */
#ifndef VCR_TILED_H
#define VCR_TILED_H

#include "vcr_3dseq.h"      /* vcr_regw, V3D_COLBUFFERSTRIDE / V3D_AUXBUFFERSTRIDE */

#define VCR_TILE_BYTES          128u    /* a tile's width in bytes */
#define VCR_TILE_LINES          32u     /* a tile's height in lines */
#define VCR_TILE_PAGE           4096u   /* 128 x 32: one tile is one page */
#define VCR_TILE_STRIDE_MAX     127u    /* stride bits 6:0 (SST_BUFFER_TILE_STRIDE) */
#define VCR_BS_TILED            0x8000u /* stride bit 15: SST_BUFFER_MEMORY_TILED */

/* vcr_tiled_check's answers: 0 = the buffer can be rendered tiled */
#define VCR_TILED_OK            0u
#define VCR_TILED_WHY_BASE      1u      /* base not on a 4 KB page */
#define VCR_TILED_WHY_PITCH     2u      /* pitch not a whole number of 128-byte tiles */
#define VCR_TILED_WHY_STRIDE    3u      /* pitch / 128 outside 1..127 (the 7-bit field) */
#define VCR_TILED_WHY_HEIGHT    4u      /* no rows, or rows not a whole number of tile rows
                                         * and no allocation shown to hold the last one */
#define VCR_TILED_WHY_TEXTURE   5u      /* a colour target that is a texture: the TMU and
                                         * TEXBLT read it linear (vcr_tiled_decide) */
#define VCR_TILED_WHY_COUNT     6u

/* the pages h rows of a buffer pitch bytes wide cover, tiled: tiles x tile
 * rows x 4 KB. Only for a pitch vcr_tiled_check accepted (<= 127 tiles); h
 * is at most 0xfff here (the clip field), so this cannot overflow */
static __inline unsigned vcr_tiled_footprint(unsigned pitch, unsigned height)
{
    return (pitch / VCR_TILE_BYTES) * ((height + VCR_TILE_LINES - 1u) / VCR_TILE_LINES) *
           VCR_TILE_PAGE;
}

/* whether the buffer at video-memory offset `base`, `pitch` bytes a row,
 * `height` rows drawn, can be rendered tiled: VCR_TILED_OK or the first
 * VCR_TILED_WHY_* that refuses it. `alloc` is how many bytes from base the
 * caller KNOWS are this buffer's (0: unknown) - it lets a height that is not
 * a whole number of tile rows through only when the whole last tile row lies
 * inside them. A height that is a whole number of tile rows needs no proof:
 * tiled it covers exactly the bytes the linear buffer does. */
static __inline unsigned vcr_tiled_check(unsigned base, unsigned pitch, unsigned height,
                                         unsigned alloc)
{
    unsigned tiles;
    if (base & (VCR_TILE_PAGE - 1u))
        return VCR_TILED_WHY_BASE;
    if (pitch & (VCR_TILE_BYTES - 1u))
        return VCR_TILED_WHY_PITCH;
    tiles = pitch / VCR_TILE_BYTES;
    if (tiles < 1u || tiles > VCR_TILE_STRIDE_MAX)
        return VCR_TILED_WHY_STRIDE;
    if (!height || height > 0xfffu)
        return VCR_TILED_WHY_HEIGHT;
    if ((height % VCR_TILE_LINES) && (!alloc || vcr_tiled_footprint(pitch, height) > alloc))
        return VCR_TILED_WHY_HEIGHT;
    return VCR_TILED_OK;
}

/* the stride word of a buffer vcr_tiled_check accepted: its width in tiles,
 * and bit 15 - what Glide writes to colBufferStride and auxBufferStride */
static __inline unsigned vcr_tiled_word(unsigned pitch)
{
    return (pitch / VCR_TILE_BYTES) | VCR_BS_TILED;
}

/* how many bytes from the desktop's base `desk` are the desktop's own - the
 * `alloc` vcr_tiled_check takes for a colour buffer at the desktop's place,
 * which a flip chain's buffers take turns occupying: the desktop's
 * `desk_bytes` (stride x rows) out to the end of the 4 KB page its last byte
 * is on, and never past `vram`. Every layout the driver builds keeps that
 * page the desktop's: at the top of memory (vcr_desktop_offset) the desktop
 * is the last page-rounded block; pinned (Diag\DesktopOffset, page-aligned)
 * the heap and the cursor page lie below it and nothing above it is any
 * surface's; on the VM (desktop at 0) the heap starts on the next page up
 * (vcr_ddheap.h). Nothing past that page is known to be the desktop's. 0 for
 * a desktop outside video memory (vram at most 64 MB a chip, so the sums
 * cannot wrap). */
static __inline unsigned vcr_tiled_desk_room(unsigned desk, unsigned desk_bytes, unsigned vram)
{
    unsigned end;
    if (desk >= vram)
        return 0;
    if (desk_bytes >= vram - desk)
        return vram - desk;
    end = (desk + desk_bytes + VCR_TILE_PAGE - 1u) & ~(VCR_TILE_PAGE - 1u);
    return (end < vram ? end : vram) - desk;
}

/* the reason, for a log line */
static __inline const char *vcr_tiled_why(unsigned why)
{
    switch (why) {
    case VCR_TILED_OK:          return "ok";
    case VCR_TILED_WHY_BASE:    return "base off a 4K page";
    case VCR_TILED_WHY_PITCH:   return "pitch not n*128";
    case VCR_TILED_WHY_STRIDE:  return "pitch past 127 tiles";
    case VCR_TILED_WHY_HEIGHT:  return "rows not n*32";
    case VCR_TILED_WHY_TEXTURE: return "a texture: TMU reads linear";
    }
    return "?";
}

/* ---- one target's decision ------------------------------------------------------
 * What the lab does with a target the HAL accepted (vcrdd_d3d.c target_of):
 * the colour buffer is offered tiled when tile_rt is asked, the aux (Z)
 * buffer when tile_z is asked and the target has a Z - on a VSA-100 only,
 * each buffer by vcr_tiled_check on its own (its own pitch, its own base,
 * its own allocation). Both buffers are addressed for the target's `rows`
 * (the clip); `*_alloc` is what the caller knows to be the buffer's own from
 * its base (0: unknown). A colour target that is a texture (`rt_texture`,
 * DDSCAPS_TEXTURE) is refused before its shape is looked at. A word stays 0
 * - the linear write, today's - for anything not asked, not a VSA-100, or
 * refused; a refusal keeps its reason in *_why. Nothing asked: nothing
 * changes, whatever the buffers are. */
typedef struct vcr_tiled_target {
    unsigned col_word, aux_word;    /* the stride words; 0 = linear (the proven write) */
    unsigned col_asked, aux_asked;  /* the lab asked for this buffer (and it exists) */
    unsigned col_why, aux_why;      /* VCR_TILED_OK, or why an asked buffer was refused */
} vcr_tiled_target;

static __inline void vcr_tiled_decide(unsigned napalm, unsigned tile_rt, unsigned tile_z,
                                      unsigned rt_off, unsigned rt_pitch, unsigned rt_alloc,
                                      unsigned rt_texture, unsigned z_on, unsigned z_off,
                                      unsigned z_pitch, unsigned z_alloc, unsigned rows,
                                      vcr_tiled_target *d)
{
    d->col_word = d->aux_word = 0;
    d->col_why = d->aux_why = VCR_TILED_OK;
    d->col_asked = napalm && tile_rt;
    d->aux_asked = napalm && tile_z && z_on;
    if (d->col_asked) {
        d->col_why = rt_texture ? VCR_TILED_WHY_TEXTURE
                                : vcr_tiled_check(rt_off, rt_pitch, rows, rt_alloc);
        if (d->col_why == VCR_TILED_OK)
            d->col_word = vcr_tiled_word(rt_pitch);
    }
    if (d->aux_asked) {
        d->aux_why = vcr_tiled_check(z_off, z_pitch, rows, z_alloc);
        if (d->aux_why == VCR_TILED_OK)
            d->aux_word = vcr_tiled_word(z_pitch);
    }
}

/* put stride words into a sequence vcr_3d_target_seq built: the colour
 * buffer's stride write takes col_word and the aux buffer's aux_word. A word
 * of 0 leaves its write exactly as it was - the linear stride, the proven
 * sequence - and nothing else in the sequence is touched: the base writes
 * stay byte offsets (the same value tiled, for a page-aligned base), the
 * clip, renderMode and the stencil pair are not stride writes. Returns how
 * many writes it changed (0, 1 or 2). */
static __inline unsigned vcr_tiled_patch(vcr_regw *w, unsigned n, unsigned col_word,
                                         unsigned aux_word)
{
    unsigned i, changed = 0;
    for (i = 0; i < n; i++) {
        if (w[i].off == V3D_COLBUFFERSTRIDE && col_word) {
            w[i].val = col_word;
            changed++;
        } else if (w[i].off == V3D_AUXBUFFERSTRIDE && aux_word) {
            w[i].val = aux_word;
            changed++;
        }
    }
    return changed;
}

#endif /* VCR_TILED_H */
