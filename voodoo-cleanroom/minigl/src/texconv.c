/* SPDX-License-Identifier: MIT */
/*
 * texconv.c - texel formats: which Glide format a GL texture is held in, and the conversion
 * of GL's pixel data into it (plan section 4.9). WP6, pure.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * The Voodoo 2 expands every texel field to 8 bits by MSB replication (spec r1.16, the
 * texture format table): 565 gives R = {r[4:0], r[4:2]}, G = {g[5:0], g[5:4]},
 * B = {b[4:0], b[4:2]}; 4444 gives each nibble times 17; 1555 replicates its 5-bit fields
 * and its alpha bit. The 8-bit formats are copies, so only 565, 4444 and 1555 decide
 * anything:
 *   - by default a field is the truncated top bits of the 8-bit input, which is what 3dfx's
 *     MiniGL is expected to send (until observed: Q9);
 *   - texround (option D1, MGLX_D1, plan section 7.2) takes the code whose replication is
 *     nearest the input, ties to the lower code. Over a 0..255 ramp that lifts the PSNR from
 *     31.85 to 34.35 dB at 4 bits, 37.92 to 40.52 at 5 and 44.15 to 46.30 at 6, and the
 *     worst error from 15, 7, 3 to 8, 4, 2;
 *   - the 1-bit alpha of 1555 is the input's top bit under both rules (a >= 128): with
 *     codes that expand to 0 and 255 that is also the nearest one.
 * GL 1.1's pixel transfer (section 3.6.4) turns each source pixel into R, G, B, A first:
 * LUMINANCE gives R = G = B = L and A = 1, LUMINANCE_ALPHA the same with its A, ALPHA gives
 * R = G = B = 0, RGB gives A = 1. The internal format then keeps R (luminance, intensity),
 * A (alpha), R and A, or R, G, B (and A).
 * No Win32 and no Glide calls: tests/native/test_minigl_texconv.c includes this file.
 */
#include "mgl_tex.h"

/* the 4-, 5- and 6-bit codes of every 8-bit value: [0] truncation, [1] texround */
static FxU8 tc_q4[2][256], tc_q5[2][256], tc_q6[2][256];
static int  tc_built;

int mgl_tc_expand(int code, int bits)
{
    int v = 0, have = 0;
    if (bits < 1 || bits > 8)
        return 0;
    code &= (1 << bits) - 1;
    while (have < 8) {              /* the code, repeated until it fills 8 bits */
        v = (v << bits) | code;
        have += bits;
    }
    return v >> (have - 8);
}

static void tc_build(void)
{
    int k, v, c;
    for (k = 4; k <= 6; k++) {
        FxU8 (*q)[256] = k == 4 ? tc_q4 : k == 5 ? tc_q5 : tc_q6;
        int top = (1 << k) - 1;
        for (v = 0; v < 256; v++) {
            int best = 0, bestd = 256;
            for (c = 0; c <= top; c++) {
                int d = mgl_tc_expand(c, k) - v;
                if (d < 0)
                    d = -d;
                if (d < bestd) {    /* strictly nearer: a tie keeps the lower code */
                    bestd = d;
                    best = c;
                }
            }
            q[0][v] = (FxU8)(v >> (8 - k));
            q[1][v] = (FxU8)best;
        }
    }
    tc_built = 1;
}

int mgl_tc_quant(int value, int bits, int round)
{
    if (!tc_built)
        tc_build();
    value &= 0xFF;
    round = round != 0;
    switch (bits) {
    case 4: return tc_q4[round][value];
    case 5: return tc_q5[round][value];
    case 6: return tc_q6[round][value];
    case 8: return value;
    }
    if (bits < 1 || bits > 8)
        return 0;
    return value >> (8 - bits);     /* 1 (1555's alpha) and widths mglx does not use */
}

int mgl_tc_src_bpp(GLenum format, GLenum type)
{
    if (type != GL_UNSIGNED_BYTE)
        return 0;
    switch (format) {
    case GL_RGBA:            return 4;
    case GL_RGB:             return 3;
    case GL_LUMINANCE_ALPHA: return 2;
    case GL_LUMINANCE:
    case GL_ALPHA:
    case GL_COLOR_INDEX:     return 1;
    }
    return 0;
}

int mgl_tc_choose(GLint internalformat, GLenum format, GLenum type, MglTcFmt *f)
{
    GLenum base;
    FxI32 gfmt;
    switch (internalformat) {
    case GL_COLOR_INDEX8_EXT:
    case GL_COLOR_INDEX:        /* an SDK without the EXT token passes this (src/mgl.h) */
        base = GL_COLOR_INDEX;  gfmt = GR_TEXFMT_P_8; break;                /* lossless */
    case 3: case GL_RGB: case GL_RGB8: case GL_RGB5: case GL_RGB4: case GL_R3_G3_B2:
        base = GL_RGB;          gfmt = GR_TEXFMT_RGB_565; break;
    case 4: case GL_RGBA: case GL_RGBA8: case GL_RGBA4: case GL_RGBA2:
        base = GL_RGBA;         gfmt = GR_TEXFMT_ARGB_4444; break;  /* not 1555: until observed: Q9 */
    case GL_RGB5_A1:
        base = GL_RGBA;         gfmt = GR_TEXFMT_ARGB_1555; break;
    case 1: case GL_LUMINANCE: case GL_LUMINANCE4: case GL_LUMINANCE8:
        base = GL_LUMINANCE;    gfmt = GR_TEXFMT_INTENSITY_8; break;  /* A = FF, RGB = I */
    case GL_INTENSITY: case GL_INTENSITY4: case GL_INTENSITY8:
        base = GL_INTENSITY;    gfmt = GR_TEXFMT_ALPHA_8; break;      /* A = R = G = B */
    case GL_ALPHA: case GL_ALPHA4: case GL_ALPHA8:
        base = GL_ALPHA;        gfmt = GR_TEXFMT_ALPHA_8; break;      /* colour: the fragment's (combine.c) */
    case 2: case GL_LUMINANCE_ALPHA: case GL_LUMINANCE4_ALPHA4: case GL_LUMINANCE8_ALPHA8:
        base = GL_LUMINANCE_ALPHA; gfmt = GR_TEXFMT_ALPHA_INTENSITY_88; break;
    default:
        return MGL_TC_BAD_INTERNAL;  /* never NCC: 3dfx never loads an NCC table */
    }
    if (type != GL_UNSIGNED_BYTE)
        return MGL_TC_BAD_TYPE;
    if (!mgl_tc_src_bpp(format, type))
        return MGL_TC_BAD_FORMAT;
    /* index data only into a paletted texture, and a paletted texture only from index data
       (GL_EXT_paletted_texture); GL 1.1's index-to-RGBA maps are not implemented */
    if ((base == GL_COLOR_INDEX) != (format == GL_COLOR_INDEX))
        return MGL_TC_BAD_FORMAT;
    f->base = base;
    f->gfmt = gfmt;
    f->bpp = gfmt >= GR_TEXFMT_16BIT ? 2 : 1;
    f->src = format;
    f->src_bpp = mgl_tc_src_bpp(format, type);
    return MGL_TC_OK;
}

/* one source pixel as GL's R, G, B, A (section 3.6.4) */
static inline void tc_px(GLenum src, const FxU8 *s, int *r, int *g, int *b, int *a)
{
    switch (src) {
    case GL_RGBA:            *r = s[0]; *g = s[1]; *b = s[2]; *a = s[3]; break;
    case GL_RGB:             *r = s[0]; *g = s[1]; *b = s[2]; *a = 255; break;
    case GL_LUMINANCE_ALPHA: *r = *g = *b = s[0]; *a = s[1]; break;
    case GL_ALPHA:           *r = *g = *b = 0; *a = s[0]; break;
    default:                 *r = *g = *b = s[0]; *a = 255; break;   /* LUMINANCE, index */
    }
}

void mgl_tc_convert(const MglTcFmt *f, const FxU8 *src, int src_stride, int w, int h,
                    FxU8 *dst, int dst_stride, int round)
{
    const FxU8 *q4, *q5, *q6;
    int x, y, r, g, b, a, sb = f->src_bpp;
    if (!tc_built)
        tc_build();
    round = round != 0;
    q4 = tc_q4[round];
    q5 = tc_q5[round];
    q6 = tc_q6[round];
    for (y = 0; y < h; y++, src += src_stride, dst += dst_stride) {
        const FxU8 *s = src;
        FxU16 *d16 = (FxU16 *)(void *)dst;
        switch (f->gfmt) {
        case GR_TEXFMT_RGB_565:
            if (sb == 4) {          /* Q2's lightmaps: RGBA rows */
                for (x = 0; x < w; x++, s += 4)
                    d16[x] = (FxU16)(q5[s[0]] << 11 | q6[s[1]] << 5 | q5[s[2]]);
                break;
            }
            for (x = 0; x < w; x++, s += sb) {
                tc_px(f->src, s, &r, &g, &b, &a);
                d16[x] = (FxU16)(q5[r] << 11 | q6[g] << 5 | q5[b]);
            }
            break;
        case GR_TEXFMT_ARGB_4444:
            if (sb == 4) {          /* Q2's alpha textures */
                for (x = 0; x < w; x++, s += 4)
                    d16[x] = (FxU16)(q4[s[3]] << 12 | q4[s[0]] << 8 | q4[s[1]] << 4 | q4[s[2]]);
                break;
            }
            for (x = 0; x < w; x++, s += sb) {
                tc_px(f->src, s, &r, &g, &b, &a);
                d16[x] = (FxU16)(q4[a] << 12 | q4[r] << 8 | q4[g] << 4 | q4[b]);
            }
            break;
        case GR_TEXFMT_ARGB_1555:
            for (x = 0; x < w; x++, s += sb) {
                tc_px(f->src, s, &r, &g, &b, &a);
                d16[x] = (FxU16)((a >> 7) << 15 | q5[r] << 10 | q5[g] << 5 | q5[b]);
            }
            break;
        case GR_TEXFMT_ALPHA_INTENSITY_88:
            for (x = 0; x < w; x++, s += sb) {
                tc_px(f->src, s, &r, &g, &b, &a);
                d16[x] = (FxU16)(a << 8 | r);
            }
            break;
        case GR_TEXFMT_ALPHA_8:     /* GL_ALPHA keeps A, GL_INTENSITY keeps R */
            for (x = 0; x < w; x++, s += sb) {
                tc_px(f->src, s, &r, &g, &b, &a);
                dst[x] = (FxU8)(f->base == GL_ALPHA ? a : r);
            }
            break;
        case GR_TEXFMT_INTENSITY_8:
            for (x = 0; x < w; x++, s += sb) {
                tc_px(f->src, s, &r, &g, &b, &a);
                dst[x] = (FxU8)r;
            }
            break;
        default:                    /* GR_TEXFMT_P_8: the indices as they are */
            for (x = 0; x < w; x++)
                dst[x] = s[x];
            break;
        }
    }
}

int mgl_tc_lod(int size)
{
    int s = MGL_TC_MAX_SIZE, lod = GR_LOD_256;
    for (; s >= 1; s >>= 1, lod++)
        if (size == s)
            return lod;
    return -1;
}

int mgl_tc_aspect(int w, int h)
{
    int lw = mgl_tc_lod(w), lh = mgl_tc_lod(h), d;
    if (lw < 0 || lh < 0)
        return -1;
    d = lh - lw;                    /* log2(w / h): a LOD number grows as the side shrinks */
    if (d > 3 || d < -3)
        return -1;                  /* beyond 8:1: refused (until observed: Q18) */
    return GR_ASPECT_1x1 - d;       /* 8x1 = 0 ... 1x8 = 6 */
}

void mgl_tc_ts(int w, int h, float *ts)
{
    /* the longer side spans 256, the other its share: an 8x1 texture is 256 x 32 */
    if (w >= h) {
        ts[0] = 256.0f;
        ts[1] = 256.0f * (float)h / (float)w;
    } else {
        ts[0] = 256.0f * (float)w / (float)h;
        ts[1] = 256.0f;
    }
}

int mgl_tc_stride(int w, int bpp)
{
    int n = w * bpp;
    return (n + MGL_TC_UNPACK_ALIGN - 1) & ~(MGL_TC_UNPACK_ALIGN - 1);
}

int mgl_tc_palette(GLint internalformat, GLenum format, GLenum type, const FxU8 *src, int n,
                   FxU32 *dst)
{
    int i, sb, alpha, dropped = 0;
    switch (internalformat) {
    case 3: case GL_RGB: case GL_RGB4: case GL_RGB5: case GL_RGB8: case GL_R3_G3_B2:
        alpha = 0; break;
    case 4: case GL_RGBA: case GL_RGBA2: case GL_RGBA4: case GL_RGBA8: case GL_RGB5_A1:
        alpha = 1; break;
    default:
        return MGL_TC_PAL_REFUSED;
    }
    if (type != GL_UNSIGNED_BYTE || (format != GL_RGB && format != GL_RGBA) || !src ||
        n < 1 || n > 256)
        return MGL_TC_PAL_REFUSED;
    sb = format == GL_RGBA ? 4 : 3;
    for (i = 0; i < n; i++, src += sb) {
        FxU32 a = 255;
        if (alpha && sb == 4) {
            a = src[3];
            if (a != 255)
                dropped = 1;
        }
        dst[i] = a << 24 | (FxU32)src[0] << 16 | (FxU32)src[1] << 8 | (FxU32)src[2];
    }
    for (; i < 256; i++)
        dst[i] = 0;
    return dropped ? MGL_TC_PAL_NOALPHA : MGL_TC_PAL_OK;
}
