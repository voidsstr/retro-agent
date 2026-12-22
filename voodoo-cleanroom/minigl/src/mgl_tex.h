/* SPDX-License-Identifier: MIT */
/*
 * mgl_tex.h - WP6's own header (plan section 4.9): what tex.c, texconv.c and texmem.c
 * share. Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * Included only by those three files and their host tests (tests/native/
 * test_minigl_texconv.c, test_minigl_texmem.c). texconv.c and texmem.c are pure: no Win32
 * and no Glide calls, so they compile on the host. What another package reads about the
 * texture units is in src/mgl.h (MglTexUnit, MglXf.ts), not here.
 */
#ifndef MGL_TEX_H
#define MGL_TEX_H

#include "mgl.h"

/* ---- texconv.c: formats and conversion -------------------------------------------------- */

#define MGL_TC_MAX_SIZE    256  /* the largest side: the TMU's largest level is GR_LOD_256 */
#define MGL_TC_MAX_LEVELS  9    /* 256 down to 1 */
#define MGL_TC_UNPACK_ALIGN 4   /* GL's default GL_UNPACK_ALIGNMENT; glPixelStorei is a stub, so
                                   every source row is padded to 4 bytes (until observed: Q9) */

/* what glTexImage2D's internal format, format and type become (mgl_tc_choose) */
typedef struct MglTcFmt {
    GLenum base;      /* the texture's GL base format (MglTexUnit.base): GL_RGB, GL_RGBA,
                         GL_ALPHA, GL_LUMINANCE, GL_LUMINANCE_ALPHA, GL_INTENSITY or
                         GL_COLOR_INDEX */
    FxI32  gfmt;      /* the GR_TEXFMT_* the texels are held in (the shadow and the TMU) */
    int    bpp;       /* bytes per Glide texel: 1 or 2 */
    GLenum src;       /* the pixel data's format (glTexImage2D's format argument) */
    int    src_bpp;   /* bytes per source pixel (GL_UNSIGNED_BYTE components) */
} MglTcFmt;

/* mgl_tc_choose's answers */
#define MGL_TC_OK           0
#define MGL_TC_BAD_INTERNAL 1   /* an internal format mglx does not take */
#define MGL_TC_BAD_FORMAT   2   /* a pixel format mglx does not read, or one that does not go
                                   with the internal format (index data <-> paletted) */
#define MGL_TC_BAD_TYPE     3   /* a type other than GL_UNSIGNED_BYTE */

/* mgl_tc_palette's answers */
#define MGL_TC_PAL_REFUSED  0
#define MGL_TC_PAL_OK       1
#define MGL_TC_PAL_NOALPHA  2   /* converted; an entry's alpha below 255 was dropped (P_8 has
                                   no palette alpha: A = 0xFF on the TMU) */

/* ---- texmem.c: TMU memory ----------------------------------------------------------------- */

#define MGL_TM_SLOTS  2048      /* blocks per TMU (a texture holds at most one per TMU) */
#define MGL_TM_SPLIT  0x200000u /* no mipmap crosses it: Glide refuses one that spans 2 MB */
#define MGL_TM_REUSE_MIDFRAME 0 /* 0: a block used in the current frame is never evicted, and
                                   one released in it returns only at the next frame. 1 once
                                   downloads are shown to stay behind the triangles drawn
                                   before them (until observed: Q19) */

#define MGL_TM_FREE    0
#define MGL_TM_LIVE    1
#define MGL_TM_RETIRED 2        /* released in the frame it was used in: space held until
                                   mgl_tm_frame */

typedef struct MglTmBlk {
    FxU32  addr;                /* start: 8-byte aligned */
    FxU32  size;                /* bytes, a multiple of 8 */
    FxU32  stamp;               /* the frame it was last used in */
    FxU32 *ref;                 /* the owner's handle word: zeroed when the block is evicted */
    int    state;               /* MGL_TM_FREE, MGL_TM_LIVE or MGL_TM_RETIRED */
} MglTmBlk;

typedef struct MglTmu {
    FxU32    base, top;         /* the TMU's texture memory: [base, top) */
    FxU32    frame;             /* the current frame (mgl_tm_frame counts them) */
    FxU32    used;              /* bytes in live and retired blocks */
    int      reuse;             /* MGL_TM_REUSE_MIDFRAME (a test may flip it) */
    int      n;                 /* blocks in order[] (live and retired) */
    int      nfree;             /* slots on freel[] */
    FxU32    evicts;            /* blocks evicted since mgl_tm_init */
    int      last_evicts;       /* blocks the last mgl_tm_alloc evicted */
    FxU16    order[MGL_TM_SLOTS];  /* the slots of the blocks, by address */
    FxU16    freel[MGL_TM_SLOTS];  /* the free slots */
    MglTmBlk blk[MGL_TM_SLOTS];
} MglTmu;

/* @owner texconv.c (WP6, pure) */
int  mgl_tc_choose(GLint internalformat, GLenum format, GLenum type, MglTcFmt *f); /* MGL_TC_OK and *f filled in, or why not */
int  mgl_tc_src_bpp(GLenum format, GLenum type);       /* bytes per source pixel mglx reads for format and type; 0 = none */
void mgl_tc_convert(const MglTcFmt *f, const FxU8 *src, int src_stride, int w, int h, FxU8 *dst, int dst_stride, int round); /* w x h source pixels into f->gfmt texels; round: texround (D1) */
int  mgl_tc_quant(int value, int bits, int round);     /* an 8-bit value as a bits-wide code: truncation, or texround (nearest code under MSB replication, ties to the lower code) */
int  mgl_tc_expand(int code, int bits);                /* a bits-wide code back to 8 bits by MSB replication, as the TMU expands it */
int  mgl_tc_lod(int size);                             /* GR_LOD_* of a side 1..256 that is a power of two; -1 otherwise */
int  mgl_tc_aspect(int w, int h);                      /* GR_ASPECT_* of a w x h level 0; -1 beyond 8:1 (until observed: Q18) or for a side that is not a power of two */
void mgl_tc_ts(int w, int h, float *ts);               /* ts[0], ts[1]: GL s, t to Glide's 256-based range of the aspect (until observed: Q12) */
int  mgl_tc_stride(int w, int bpp);                    /* bytes per source row under MGL_TC_UNPACK_ALIGN */
int  mgl_tc_palette(GLint internalformat, GLenum format, GLenum type, const FxU8 *src, int n, FxU32 *dst); /* n entries to 256 FxU32 0xAARRGGBB (unset entries 0): MGL_TC_PAL_* */

/* @owner texmem.c (WP6, pure) */
void  mgl_tm_init(MglTmu *t, FxU32 base, FxU32 top);   /* empty; frame 1 */
FxU32 mgl_tm_alloc(MglTmu *t, FxU32 size, FxU32 *ref); /* a block of size bytes stamped with this frame, evicting least recently used blocks when needed; returns its handle (also into *ref), 0 = no room */
void  mgl_tm_release(MglTmu *t, FxU32 handle);         /* the owner gives the block back: free now, or retired until the next frame when used in this one */
void  mgl_tm_frame(MglTmu *t);                         /* a frame ended: retired blocks are freed, the frame count moves on */

/* @end */

/* ---- texmem's handles: the slot + 1, 0 = none. The owner keeps it in the word it gave
 * mgl_tm_alloc; that word is zeroed if the block is evicted, so a nonzero handle always
 * names the owner's own live block. ------------------------------------------------------- */
static inline MglTmBlk *mgl_tm_blk(MglTmu *t, FxU32 handle)
{
    return &t->blk[handle - 1u];
}

static inline FxU32 mgl_tm_addr(MglTmu *t, FxU32 handle)
{
    return t->blk[handle - 1u].addr;
}

/* the block is used in the current frame: never evicted before the next one */
static inline void mgl_tm_touch(MglTmu *t, FxU32 handle)
{
    t->blk[handle - 1u].stamp = t->frame;
}

/* the block was used in the current frame */
static inline int mgl_tm_busy(MglTmu *t, FxU32 handle)
{
    return t->blk[handle - 1u].stamp == t->frame;
}

#endif /* MGL_TEX_H */
