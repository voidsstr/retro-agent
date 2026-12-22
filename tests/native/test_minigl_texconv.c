/* test_minigl_texconv.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/src/texconv.c: which
 * Glide format a GL texture is held in, and the conversion of GL's pixels into it (WP6 of
 * voodoo-cleanroom/docs/v2-minigl-plan.md section 4.9, clean-room lane, 2026-12-22).
 *
 * The oracle is the Voodoo 2 spec's own table (r1.16, the texture formats): the TMU expands
 * 565 as R = {r[4:0], r[4:2]}, G = {g[5:0], g[5:4]}, B = {b[4:0], b[4:2]}, 4444 as each
 * nibble times 17, 1555 by 5-bit replication with its alpha bit as 0 or 255, AI_88 as
 * alpha high byte and intensity low byte. The test writes that expansion itself and never
 * asks texconv.c for it. Asserted, each against the value the bug would give:
 *   - every 16-bit code of 565, 4444, 1555 and AI_88, expanded as the spec says and fed
 *     back as GL pixels, converts to the same code under truncation AND under texround
 *     (a converter that assumed zero-fill expansion would map 248 back to 31: it does not);
 *   - the default rule is truncation on every 0..255 ramp (7 is 5-bit code 0, not the 1 a
 *     linear rounding gives), and texround (D1) is the nearest code under MSB replication,
 *     ties to the lower code (4 is 5-bit code 0, not 1; 2 is 6-bit code 0); over a ramp
 *     their PSNR is 31.85/34.35 (4 bits), 37.92/40.52 (5), 44.15/46.30 (6) dB and their
 *     worst errors 15/8, 7/4, 3/2, the figures plan section 7.2 gives for D1;
 *   - 1555's alpha bit is a >= 128 under both rules: 127 gives 0 and 128 gives 1 (a rule
 *     that kept only a == 255 opaque would give 0 for 128);
 *   - GL's pixel transfer: LUMINANCE gives R = G = B = L with A = 1, ALPHA gives colour 0,
 *     RGB gives A = 1 (4444's alpha nibble 15, not 0); GL_LUMINANCE and GL_INTENSITY keep R
 *     (not A, not an average), GL_ALPHA keeps A;
 *   - the format table of section 4.9: 3/GL_RGB -> RGB_565, 4/GL_RGBA -> ARGB_4444 (not
 *     1555), GL_RGB5_A1 -> ARGB_1555, GL_LUMINANCE -> INTENSITY_8, GL_INTENSITY -> ALPHA_8
 *     (not INTENSITY_8), GL_ALPHA -> ALPHA_8, GL_LUMINANCE_ALPHA -> AI_88,
 *     GL_COLOR_INDEX8_EXT and GL_COLOR_INDEX with index data -> P_8; never an NCC format;
 *     index data into a non-paletted texture, RGBA data into a paletted one, any type but
 *     GL_UNSIGNED_BYTE and an unknown internal format are refused;
 *   - sizes: GR_LOD of 256..1, -1 for 512, 3 and 0; GR_ASPECT 8x1 for 256x32 and 1x8 for
 *     32x256, -1 for 16:1 (until observed: Q18); the coordinate scale is Glide's 256-based
 *     range of the aspect (256 x 32 for 256x32, 256 x 256 for 64x64 - not the texel size);
 *   - source rows are padded to GL's unpack alignment of 4 (a 2-wide luminance row is 4
 *     bytes, not 2), and a converted rectangle reads them so;
 *   - palettes: RGB tables become 0xFFRRGGBB, an alpha below 255 in an RGBA table is
 *     reported as dropped, entries past the width are 0, and non-RGB tables are refused.
 */
#include <math.h>
#include <string.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
#include "../../voodoo-cleanroom/minigl/src/texconv.c"

/* ---- the spec's expansion (the oracle) ---------------------------------------------------- */
static int x5(int c) { return (c << 3) | (c >> 2); }
static int x6(int c) { return (c << 2) | (c >> 4); }
static int x4(int c) { return c * 17; }

static void spec_rgba(FxI32 gfmt, unsigned code, int *r, int *g, int *b, int *a)
{
    switch (gfmt) {
    case GR_TEXFMT_RGB_565:
        *r = x5((code >> 11) & 31); *g = x6((code >> 5) & 63); *b = x5(code & 31); *a = 255;
        break;
    case GR_TEXFMT_ARGB_4444:
        *a = x4((code >> 12) & 15); *r = x4((code >> 8) & 15);
        *g = x4((code >> 4) & 15);  *b = x4(code & 15);
        break;
    case GR_TEXFMT_ARGB_1555:
        *a = (code & 0x8000) ? 255 : 0; *r = x5((code >> 10) & 31);
        *g = x5((code >> 5) & 31); *b = x5(code & 31);
        break;
    default:                        /* AI_88: alpha high, intensity low */
        *a = (int)(code >> 8) & 255; *r = *g = *b = (int)code & 255;
        break;
    }
}

/* the nearest code under replication, ties to the lower one: brute force over every code */
static int nearest(int v, int bits)
{
    int c, best = 0, bestd = 1000;
    for (c = 0; c < (1 << bits); c++) {
        int e = bits == 4 ? x4(c) : bits == 5 ? x5(c) : x6(c);
        int d = e > v ? e - v : v - e;
        if (d < bestd) {
            bestd = d;
            best = c;
        }
    }
    return best;
}

static MglTcFmt fmt_of(GLint internal, GLenum format)
{
    MglTcFmt f;
    memset(&f, 0, sizeof f);
    if (mgl_tc_choose(internal, format, GL_UNSIGNED_BYTE, &f) != MGL_TC_OK)
        f.gfmt = -1;
    return f;
}

static FxU8 img[256 * 256 * 4];
static FxU16 out16[256 * 256];

TEST(expansion_is_msb_replication)
{
    int c, bad5 = 0, bad6 = 0, bad4 = 0;
    for (c = 0; c < 32; c++)
        bad5 += mgl_tc_expand(c, 5) != x5(c);
    for (c = 0; c < 64; c++)
        bad6 += mgl_tc_expand(c, 6) != x6(c);
    for (c = 0; c < 16; c++)
        bad4 += mgl_tc_expand(c, 4) != x4(c);
    CHECK_EQ_I(bad5, 0);
    CHECK_EQ_I(bad6, 0);
    CHECK_EQ_I(bad4, 0);
    CHECK_EQ_I(mgl_tc_expand(1, 1), 255);
    CHECK_EQ_I(mgl_tc_expand(0, 1), 0);
    CHECK_EQ_I(mgl_tc_expand(31, 5), 255);
    CHECK(mgl_tc_expand(31, 5) != 248, "5-bit 31 is 255, not the 248 of zero fill");
    CHECK_EQ_I(mgl_tc_expand(5, 3), 182);           /* 101 -> 10110110 */
}

TEST(truncation_is_the_default_on_every_ramp)
{
    int v, bits, bad = 0;
    for (bits = 4; bits <= 6; bits++)
        for (v = 0; v < 256; v++)
            bad += mgl_tc_quant(v, bits, 0) != (v >> (8 - bits));
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(mgl_tc_quant(7, 5, 0), 0);
    CHECK(mgl_tc_quant(7, 5, 0) != (7 * 31 + 127) / 255, "truncation, not linear rounding");
    CHECK_EQ_I(mgl_tc_quant(255, 1, 0), 1);
    CHECK_EQ_I(mgl_tc_quant(200, 8, 1), 200);
}

TEST(texround_is_nearest_under_replication_ties_low)
{
    static const double want_psnr[2][3] = { { 31.85, 37.92, 44.15 }, { 34.35, 40.52, 46.30 } };
    static const int want_worst[2][3] = { { 15, 7, 3 }, { 8, 4, 2 } };
    int v, bits, r, bad = 0;
    for (bits = 4; bits <= 6; bits++)
        for (v = 0; v < 256; v++)
            bad += mgl_tc_quant(v, bits, 1) != nearest(v, bits);
    CHECK_EQ_I(bad, 0);
    /* ties: 4 sits between 5-bit codes 0 (0) and 1 (8); 2 between 6-bit 0 (0) and 1 (4) */
    CHECK_EQ_I(mgl_tc_quant(4, 5, 1), 0);
    CHECK(mgl_tc_quant(4, 5, 1) != 1, "a tie takes the lower code");
    CHECK_EQ_I(mgl_tc_quant(2, 6, 1), 0);
    /* 248: truncation gives 31 (255, error 7), the nearest is 30 (247, error 1) */
    CHECK_EQ_I(mgl_tc_quant(248, 5, 1), 30);
    CHECK(mgl_tc_quant(248, 5, 1) != mgl_tc_quant(248, 5, 0), "texround is not truncation");
    for (r = 0; r < 2; r++)
        for (bits = 4; bits <= 6; bits++) {
            double se = 0, psnr;
            int worst = 0;
            for (v = 0; v < 256; v++) {
                int e = mgl_tc_expand(mgl_tc_quant(v, bits, r), bits) - v;
                se += (double)e * e;
                if (e < 0)
                    e = -e;
                if (e > worst)
                    worst = e;
            }
            psnr = 10.0 * log10(255.0 * 255.0 / (se / 256.0));
            CHECK(fabs(psnr - want_psnr[r][bits - 4]) < 0.005, "PSNR of plan 7.2's D1 row");
            CHECK_EQ_I(worst, want_worst[r][bits - 4]);
        }
    /* 1555's alpha bit: a >= 128 under both rules */
    CHECK_EQ_I(mgl_tc_quant(127, 1, 1), 0);
    CHECK_EQ_I(mgl_tc_quant(128, 1, 1), 1);
    CHECK_EQ_I(mgl_tc_quant(128, 1, 0), 1);
}

/* every 16-bit code: the spec's expansion, as GL pixels, converts back to the same code */
static int round_trip(GLint internal, GLenum srcfmt, int round)
{
    MglTcFmt f = fmt_of(internal, srcfmt);
    int sb = f.src_bpp, i, bad = 0;
    unsigned code;
    for (code = 0; code < 65536; code++) {
        int r, g, b, a;
        FxU8 *p = img + code * (unsigned)sb;
        spec_rgba(f.gfmt, code, &r, &g, &b, &a);
        if (sb == 4) {
            p[0] = (FxU8)r; p[1] = (FxU8)g; p[2] = (FxU8)b; p[3] = (FxU8)a;
        } else {                    /* LUMINANCE_ALPHA */
            p[0] = (FxU8)r; p[1] = (FxU8)a;
        }
    }
    memset(out16, 0xCD, sizeof out16);
    mgl_tc_convert(&f, img, 256 * sb, 256, 256, (FxU8 *)out16, 512, round);
    for (i = 0; i < 65536; i++)
        bad += out16[i] != (FxU16)i;
    return bad;
}

TEST(every_16bit_code_round_trips)
{
    int round;
    for (round = 0; round < 2; round++) {
        CHECK_EQ_I(round_trip(GL_RGB, GL_RGBA, round), 0);        /* 565 */
        CHECK_EQ_I(round_trip(GL_RGBA, GL_RGBA, round), 0);       /* 4444 */
        CHECK_EQ_I(round_trip(GL_RGB5_A1, GL_RGBA, round), 0);    /* 1555 */
        CHECK_EQ_I(round_trip(GL_LUMINANCE_ALPHA, GL_LUMINANCE_ALPHA, round), 0); /* AI_88 */
    }
    /* the zero-fill assumption: 248 (31 << 3) truncates to 31, and a converter built on it
       would call 248 "code 31" exactly; the spec's 31 is 255, and 248 is 30 under texround */
    CHECK_EQ_I(mgl_tc_quant(x5(31), 5, 1), 31);
    CHECK(x5(31) != 248, "the oracle replicates");
}

TEST(ramps_per_format)
{
    int v, round, bad = 0;
    for (round = 0; round < 2; round++) {
        MglTcFmt f565 = fmt_of(3, GL_RGBA), f4444 = fmt_of(4, GL_RGBA);
        MglTcFmt f1555 = fmt_of(GL_RGB5_A1, GL_RGBA), fai = fmt_of(2, GL_RGBA);
        for (v = 0; v < 256; v++) {
            img[v * 4 + 0] = img[v * 4 + 1] = img[v * 4 + 2] = img[v * 4 + 3] = (FxU8)v;
        }
        mgl_tc_convert(&f565, img, 1024, 256, 1, (FxU8 *)out16, 512, round);
        for (v = 0; v < 256; v++)
            bad += out16[v] != (FxU16)(mgl_tc_quant(v, 5, round) << 11 |
                                       mgl_tc_quant(v, 6, round) << 5 | mgl_tc_quant(v, 5, round));
        mgl_tc_convert(&f4444, img, 1024, 256, 1, (FxU8 *)out16, 512, round);
        for (v = 0; v < 256; v++) {
            int q = mgl_tc_quant(v, 4, round);
            bad += out16[v] != (FxU16)(q << 12 | q << 8 | q << 4 | q);
        }
        mgl_tc_convert(&f1555, img, 1024, 256, 1, (FxU8 *)out16, 512, round);
        for (v = 0; v < 256; v++) {
            int q = mgl_tc_quant(v, 5, round);
            bad += out16[v] != (FxU16)((v >= 128) << 15 | q << 10 | q << 5 | q);
        }
        mgl_tc_convert(&fai, img, 1024, 256, 1, (FxU8 *)out16, 512, round);
        for (v = 0; v < 256; v++)
            bad += out16[v] != (FxU16)(v << 8 | v);
    }
    CHECK_EQ_I(bad, 0);
    /* a lightmap texel (R, G, B) = (200, 100, 50): truncation gives 565 codes 25, 25, 6;
       R = 200 sits between code 24 (198) and code 25 (206), so texround takes 24 */
    {
        MglTcFmt f = fmt_of(3, GL_RGBA);
        FxU8 px[4] = { 200, 100, 50, 255 };
        FxU16 t;
        mgl_tc_convert(&f, px, 4, 1, 1, (FxU8 *)&t, 2, 0);
        CHECK_EQ_U(t, (25u << 11) | (25u << 5) | 6u);
        mgl_tc_convert(&f, px, 4, 1, 1, (FxU8 *)&t, 2, 1);
        CHECK_EQ_U(t, (24u << 11) | (25u << 5) | 6u);
        CHECK(t != ((25u << 11) | (25u << 5) | 6u), "texround moves R to the nearer 198");
    }
}

TEST(pixel_transfer_rules)
{
    FxU8 px[4] = { 10, 20, 30, 40 }, o8;
    FxU16 o16;
    MglTcFmt f;
    /* GL_LUMINANCE and GL_INTENSITY keep R; GL_ALPHA keeps A */
    f = fmt_of(GL_LUMINANCE, GL_RGBA);
    CHECK_EQ_I(f.gfmt, GR_TEXFMT_INTENSITY_8);
    mgl_tc_convert(&f, px, 4, 1, 1, &o8, 1, 0);
    CHECK_EQ_U(o8, 10);
    CHECK(o8 != 20 && o8 != 40, "luminance is R, not an average or A");
    f = fmt_of(GL_INTENSITY, GL_RGBA);
    mgl_tc_convert(&f, px, 4, 1, 1, &o8, 1, 0);
    CHECK_EQ_U(o8, 10);
    CHECK(o8 != 40, "intensity is R, not A");
    f = fmt_of(GL_ALPHA, GL_RGBA);
    mgl_tc_convert(&f, px, 4, 1, 1, &o8, 1, 0);
    CHECK_EQ_U(o8, 40);
    /* GL_RGB data into an RGBA texture: A = 1, so 4444's alpha nibble is 15 */
    f = fmt_of(GL_RGBA, GL_RGB);
    mgl_tc_convert(&f, px, 4, 1, 1, (FxU8 *)&o16, 2, 0);
    CHECK_EQ_U(o16 >> 12, 15);
    CHECK((o16 >> 12) != 0, "missing alpha is 1, not 0");
    /* GL_LUMINANCE data into RGB: R = G = B = L */
    f = fmt_of(GL_RGB, GL_LUMINANCE);
    px[0] = 255;
    mgl_tc_convert(&f, px, 4, 1, 1, (FxU8 *)&o16, 2, 0);
    CHECK_EQ_U(o16, 0xFFFF);
    /* GL_ALPHA data into RGBA: colour 0, A kept */
    f = fmt_of(GL_RGBA, GL_ALPHA);
    px[0] = 255;
    mgl_tc_convert(&f, px, 4, 1, 1, (FxU8 *)&o16, 2, 0);
    CHECK_EQ_U(o16, 0xF000);
    /* GL_LUMINANCE_ALPHA data into RGBA: (L, L, L, A) */
    f = fmt_of(GL_RGBA, GL_LUMINANCE_ALPHA);
    px[0] = 0x88; px[1] = 0x11;
    mgl_tc_convert(&f, px, 4, 1, 1, (FxU8 *)&o16, 2, 0);
    CHECK_EQ_U(o16, 0x1888);
    /* index data into P_8: copied */
    f = fmt_of(GL_COLOR_INDEX8_EXT, GL_COLOR_INDEX);
    px[0] = 0xAB;
    mgl_tc_convert(&f, px, 4, 1, 1, &o8, 1, 1);
    CHECK_EQ_U(o8, 0xAB);
}

TEST(format_table)
{
    static const struct { GLint in; GLenum fmt; GLenum base; FxI32 g; int bpp; } t[] = {
        { 3, GL_RGBA, GL_RGB, GR_TEXFMT_RGB_565, 2 },
        { GL_RGB, GL_RGBA, GL_RGB, GR_TEXFMT_RGB_565, 2 },
        { GL_RGB8, GL_RGB, GL_RGB, GR_TEXFMT_RGB_565, 2 },
        { GL_RGB5, GL_RGBA, GL_RGB, GR_TEXFMT_RGB_565, 2 },
        { 4, GL_RGBA, GL_RGBA, GR_TEXFMT_ARGB_4444, 2 },
        { GL_RGBA8, GL_RGBA, GL_RGBA, GR_TEXFMT_ARGB_4444, 2 },
        { GL_RGBA4, GL_RGBA, GL_RGBA, GR_TEXFMT_ARGB_4444, 2 },
        { GL_RGB5_A1, GL_RGBA, GL_RGBA, GR_TEXFMT_ARGB_1555, 2 },
        { 1, GL_LUMINANCE, GL_LUMINANCE, GR_TEXFMT_INTENSITY_8, 1 },
        { GL_LUMINANCE8, GL_RGBA, GL_LUMINANCE, GR_TEXFMT_INTENSITY_8, 1 },
        { GL_INTENSITY, GL_LUMINANCE, GL_INTENSITY, GR_TEXFMT_ALPHA_8, 1 },
        { GL_INTENSITY8, GL_RGBA, GL_INTENSITY, GR_TEXFMT_ALPHA_8, 1 },
        { GL_ALPHA, GL_ALPHA, GL_ALPHA, GR_TEXFMT_ALPHA_8, 1 },
        { GL_ALPHA8, GL_RGBA, GL_ALPHA, GR_TEXFMT_ALPHA_8, 1 },
        { 2, GL_LUMINANCE_ALPHA, GL_LUMINANCE_ALPHA, GR_TEXFMT_ALPHA_INTENSITY_88, 2 },
        { GL_LUMINANCE8_ALPHA8, GL_RGBA, GL_LUMINANCE_ALPHA, GR_TEXFMT_ALPHA_INTENSITY_88, 2 },
        { GL_COLOR_INDEX8_EXT, GL_COLOR_INDEX, GL_COLOR_INDEX, GR_TEXFMT_P_8, 1 },
        { GL_COLOR_INDEX, GL_COLOR_INDEX, GL_COLOR_INDEX, GR_TEXFMT_P_8, 1 },
    };
    unsigned i;
    MglTcFmt f;
    for (i = 0; i < sizeof t / sizeof t[0]; i++) {
        memset(&f, 0, sizeof f);
        CHECK_EQ_I(mgl_tc_choose(t[i].in, t[i].fmt, GL_UNSIGNED_BYTE, &f), MGL_TC_OK);
        CHECK_EQ_U(f.base, t[i].base);
        CHECK_EQ_I(f.gfmt, t[i].g);
        CHECK_EQ_I(f.bpp, t[i].bpp);
        CHECK_EQ_U(f.src, t[i].fmt);
        CHECK(f.gfmt != GR_TEXFMT_YIQ_422 && f.gfmt != GR_TEXFMT_AYIQ_8422, "never NCC");
    }
    f = fmt_of(GL_INTENSITY, GL_RGBA);
    CHECK(f.gfmt != GR_TEXFMT_INTENSITY_8, "GL intensity is ALPHA_8 (A = I), not INTENSITY_8");
    f = fmt_of(4, GL_RGBA);
    CHECK(f.gfmt != GR_TEXFMT_ARGB_1555, "4 is 4444 until Q9 says 1555");
    CHECK_EQ_I(mgl_tc_choose(GL_COLOR_INDEX8_EXT, GL_RGBA, GL_UNSIGNED_BYTE, &f), MGL_TC_BAD_FORMAT);
    CHECK_EQ_I(mgl_tc_choose(1, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, &f), MGL_TC_BAD_FORMAT);
    CHECK_EQ_I(mgl_tc_choose(GL_RGBA, GL_RGBA, GL_UNSIGNED_SHORT, &f), MGL_TC_BAD_TYPE);
    CHECK_EQ_I(mgl_tc_choose(GL_RGBA, GL_RGBA, GL_FLOAT, &f), MGL_TC_BAD_TYPE);
    CHECK_EQ_I(mgl_tc_choose(5, GL_RGBA, GL_UNSIGNED_BYTE, &f), MGL_TC_BAD_INTERNAL);
    CHECK_EQ_I(mgl_tc_choose(GL_RGBA, GL_RED, GL_UNSIGNED_BYTE, &f), MGL_TC_BAD_FORMAT);
    CHECK_EQ_I(mgl_tc_choose(GL_RGBA, GL_INTENSITY, GL_UNSIGNED_BYTE, &f), MGL_TC_BAD_FORMAT);
    CHECK_EQ_I(mgl_tc_src_bpp(GL_RGB, GL_UNSIGNED_BYTE), 3);
    CHECK_EQ_I(mgl_tc_src_bpp(GL_RGB, GL_BYTE), 0);
}

TEST(sizes_aspects_and_coordinates)
{
    float ts[2];
    CHECK_EQ_I(mgl_tc_lod(256), GR_LOD_256);
    CHECK_EQ_I(mgl_tc_lod(128), GR_LOD_128);
    CHECK_EQ_I(mgl_tc_lod(1), GR_LOD_1);
    CHECK_EQ_I(mgl_tc_lod(512), -1);
    CHECK_EQ_I(mgl_tc_lod(3), -1);
    CHECK_EQ_I(mgl_tc_lod(0), -1);
    CHECK_EQ_I(mgl_tc_lod(-4), -1);
    CHECK_EQ_I(mgl_tc_aspect(256, 32), GR_ASPECT_8x1);
    CHECK_EQ_I(mgl_tc_aspect(32, 256), GR_ASPECT_1x8);
    CHECK_EQ_I(mgl_tc_aspect(64, 64), GR_ASPECT_1x1);
    CHECK_EQ_I(mgl_tc_aspect(128, 64), GR_ASPECT_2x1);
    CHECK_EQ_I(mgl_tc_aspect(64, 128), GR_ASPECT_1x2);
    CHECK_EQ_I(mgl_tc_aspect(8, 2), GR_ASPECT_4x1);
    CHECK_EQ_I(mgl_tc_aspect(256, 16), -1);         /* 16:1: refused (until observed: Q18) */
    CHECK_EQ_I(mgl_tc_aspect(16, 256), -1);
    CHECK_EQ_I(mgl_tc_aspect(96, 64), -1);
    mgl_tc_ts(256, 32, ts);
    CHECK(ts[0] == 256.0f && ts[1] == 32.0f, "8x1 spans 256 x 32");
    mgl_tc_ts(32, 256, ts);
    CHECK(ts[0] == 32.0f && ts[1] == 256.0f, "1x8 spans 32 x 256");
    mgl_tc_ts(64, 64, ts);
    CHECK(ts[0] == 256.0f && ts[1] == 256.0f, "the range is 256-based, not texels");
    CHECK(ts[0] != 64.0f, "not the texel size");
    mgl_tc_ts(128, 64, ts);
    CHECK(ts[0] == 256.0f && ts[1] == 128.0f, "2x1 spans 256 x 128");
}

TEST(unpack_alignment_four)
{
    MglTcFmt f = fmt_of(GL_LUMINANCE, GL_LUMINANCE);
    FxU8 src[8] = { 1, 2, 0xEE, 0xEE, 3, 4, 0xEE, 0xEE }, dst[4];
    CHECK_EQ_I(mgl_tc_stride(1, 1), 4);
    CHECK_EQ_I(mgl_tc_stride(2, 1), 4);
    CHECK(mgl_tc_stride(2, 1) != 2, "rows are padded to 4 bytes, not tight");
    CHECK_EQ_I(mgl_tc_stride(4, 1), 4);
    CHECK_EQ_I(mgl_tc_stride(5, 1), 8);
    CHECK_EQ_I(mgl_tc_stride(3, 3), 12);
    CHECK_EQ_I(mgl_tc_stride(128, 4), 512);
    mgl_tc_convert(&f, src, mgl_tc_stride(2, 1), 2, 2, dst, 2, 0);
    CHECK(dst[0] == 1 && dst[1] == 2 && dst[2] == 3 && dst[3] == 4, "the second row at byte 4");
    CHECK(dst[2] != 0xEE, "not the padding");
}

TEST(palettes)
{
    static FxU8 rgb[256 * 3], rgba[256 * 4];
    static FxU32 pal[256];
    int i;
    for (i = 0; i < 256; i++) {
        rgb[i * 3] = (FxU8)i; rgb[i * 3 + 1] = (FxU8)(255 - i); rgb[i * 3 + 2] = (FxU8)(i ^ 0x55);
        rgba[i * 4] = (FxU8)i; rgba[i * 4 + 1] = 1; rgba[i * 4 + 2] = 2; rgba[i * 4 + 3] = 255;
    }
    CHECK_EQ_I(mgl_tc_palette(GL_RGB, GL_RGB, GL_UNSIGNED_BYTE, rgb, 256, pal), MGL_TC_PAL_OK);
    CHECK_EQ_U(pal[0], 0xFF00FF55u);
    CHECK_EQ_U(pal[200], 0xFF000000u | 200u << 16 | 55u << 8 | (200u ^ 0x55u));
    CHECK(pal[200] != (200u | 55u << 8 | (200u ^ 0x55u) << 16), "RGB order, not BGR");
    /* an RGBA table without translucent entries is fine; with one, the alpha is dropped */
    CHECK_EQ_I(mgl_tc_palette(GL_RGBA, GL_RGBA, GL_UNSIGNED_BYTE, rgba, 256, pal), MGL_TC_PAL_OK);
    rgba[7 * 4 + 3] = 128;
    CHECK_EQ_I(mgl_tc_palette(GL_RGBA, GL_RGBA, GL_UNSIGNED_BYTE, rgba, 256, pal), MGL_TC_PAL_NOALPHA);
    CHECK_EQ_U(pal[7] >> 24, 128);
    /* an RGB table from RGBA data: alpha is not part of the table */
    CHECK_EQ_I(mgl_tc_palette(GL_RGB, GL_RGBA, GL_UNSIGNED_BYTE, rgba, 256, pal), MGL_TC_PAL_OK);
    CHECK_EQ_U(pal[7] >> 24, 255);
    /* a short table: the rest is 0 */
    for (i = 0; i < 256; i++)
        pal[i] = 0x12345678u;
    CHECK_EQ_I(mgl_tc_palette(3, GL_RGB, GL_UNSIGNED_BYTE, rgb, 16, pal), MGL_TC_PAL_OK);
    CHECK_EQ_U(pal[15], 0xFF000000u | 15u << 16 | 240u << 8 | (15u ^ 0x55u));
    CHECK_EQ_U(pal[16], 0);
    CHECK_EQ_U(pal[255], 0);
    CHECK_EQ_I(mgl_tc_palette(GL_LUMINANCE, GL_RGB, GL_UNSIGNED_BYTE, rgb, 256, pal), MGL_TC_PAL_REFUSED);
    CHECK_EQ_I(mgl_tc_palette(GL_RGB, GL_LUMINANCE, GL_UNSIGNED_BYTE, rgb, 256, pal), MGL_TC_PAL_REFUSED);
    CHECK_EQ_I(mgl_tc_palette(GL_RGB, GL_RGB, GL_FLOAT, rgb, 256, pal), MGL_TC_PAL_REFUSED);
    CHECK_EQ_I(mgl_tc_palette(GL_RGB, GL_RGB, GL_UNSIGNED_BYTE, rgb, 257, pal), MGL_TC_PAL_REFUSED);
    CHECK_EQ_I(mgl_tc_palette(GL_RGB, GL_RGB, GL_UNSIGNED_BYTE, rgb, 0, pal), MGL_TC_PAL_REFUSED);
}

TEST(rectangles_land_in_place)
{
    /* a sub-image: 2x2 RGBA into column 1, row 1 of a 4x4 565 shadow, the rest untouched */
    MglTcFmt f = fmt_of(3, GL_RGBA);
    FxU16 sh[16];
    FxU8 px[16];
    int i;
    for (i = 0; i < 16; i++)
        sh[i] = 0x1234;
    memset(px, 255, sizeof px);
    mgl_tc_convert(&f, px, mgl_tc_stride(2, 4), 2, 2, (FxU8 *)&sh[1 * 4 + 1], 4 * 2, 0);
    CHECK_EQ_U(sh[5], 0xFFFF);
    CHECK_EQ_U(sh[6], 0xFFFF);
    CHECK_EQ_U(sh[9], 0xFFFF);
    CHECK_EQ_U(sh[10], 0xFFFF);
    CHECK_EQ_U(sh[4], 0x1234);
    CHECK_EQ_U(sh[7], 0x1234);
    CHECK_EQ_U(sh[8], 0x1234);
    CHECK_EQ_U(sh[11], 0x1234);
    CHECK_EQ_U(sh[0], 0x1234);
    CHECK_EQ_U(sh[15], 0x1234);
}

MUNIT_MAIN("minigl texconv (WP6: formats, rounding, sizes, palettes)", {
    RUN(expansion_is_msb_replication);
    RUN(truncation_is_the_default_on_every_ramp);
    RUN(texround_is_nearest_under_replication_ties_low);
    RUN(every_16bit_code_round_trips);
    RUN(ramps_per_format);
    RUN(pixel_transfer_rules);
    RUN(format_table);
    RUN(sizes_aspects_and_coordinates);
    RUN(unpack_alignment_four);
    RUN(palettes);
    RUN(rectangles_land_in_place);
})
