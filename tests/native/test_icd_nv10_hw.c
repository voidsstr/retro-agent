/* test_icd_nv10_hw.c
 *
 * Guards voodoo-cleanroom ICD 0.1.107-nv10, stage S3 (fork retro3dfx-gl,
 * branch retro3dfx-0107-nv10, on top of S2's 436316a; clean-room lane,
 * 2026-12-23): the hardware setup of the design's sections 3.2, 4.2 and 5.6 -
 * src/mesa/drivers/glide/fxnvhw.h, pure C: which state each kind the matcher
 * names gets (fxnvh_state), the Glide program each state runs
 * (fxnvh_program), the ambient pass's table and constant (fxnvh_amb_build,
 * fxnvh_ambv_c), and the palette owner's keys (fxnvh_dot3_key,
 * fxnvh_saved_key, fxnvh_amb_keep). fxnvsetup.h applies the programs,
 * fxsetup.c and fxnvsetup.h own the palette record.
 * Design: voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, the S3
 * row of section 7.
 *
 * What a program is checked against: each program is run through the r04
 * section 4.1 integer model of the VSA-100's combine units, written out again
 * HERE (r04_unit, from the design's statement of it: A' + B', times C' + 1,
 * shifted right 8 - truncating - plus D', shifted left, clamped, inverted),
 * and compared with tests/native/nvref.h, the float reference of the spec,
 * evaluating DOOM 3's program for the same texels, constants and colours:
 *   P1 exact; A paletted within 4 LSB (measured < 3.5); A on _flat exact (a
 *   faithful rounding: |error| < 1); P3/P5 within 3 LSB; P2 within 4 LSB
 *   where the light is constant over the draw (RETROGL_DOT3=draw), and the
 *   vertex mode (0.1.105's default) equal to section 4.2's first-order model
 *   (the per-vertex flat term x the ratio palette x 2). That model's distance
 *   from GL, a constant light or not, is bounded by region since the S3 review
 *   (2026-12-23, finding F1): under 10 LSB where the ratio fits (and over 4:
 *   the design's "exact where L is constant" is false), 2z exactly where it
 *   clamps (GL up to 191 LSB away), up to 255 under a flat term below 32.
 * The contract's mutations - local and other swapped, the shift dropped, the
 * palette halved, A's palette from the wrong vector, iterated alpha left in a
 * combine, a non-white primary read by P2 - are applied to the programs here
 * and each must fail the same comparison.
 *
 * Every test asserts the new value and the old one: S1 and S2 drew every one
 * of these kinds by S1's rule (fxnv10.h fxnv_s1_fallback: source alpha 0 for a
 * draw that writes alpha only, dropped when it writes R, G or B), and where a
 * buggy reading exists the design names it (the byte-light A table, the
 * texel alpha read as A's dot, a palette record the A table does not take, no
 * saved DOT3 key, a global-palette restore before A's table, and - the S3
 * review's finding F5 - no restore before a P3's paletted unit-0 texture).
 *
 * The header under test is the TRUE SOURCE when this checkout's fork clone
 * (voodoo-cleanroom/build/retro3dfx-gl) carries fxnvhw.h, else the pinned
 * byte-identical copy fxnvhw_pin.h beside this file
 * (tests/python/test_icd_nv10_source.py keeps the pin equal to the fork's).
 * The wiring - the per-draw state, the Glide calls, the recorded palettes and
 * vertices, the palette owner in the real DLL - runs under Wine:
 * voodoo-cleanroom/tools/nv10s3_wine.sh with tools/nv10s3_probe.c.
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>
#include <math.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvhw.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3pal.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnv10.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvmatch.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvhw.h"
#    define FXNVH_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxnvhw.h"
#  endif
#endif
#ifndef FXNVHW_H
#  include "fxdoom3_pin.h"
#  include "fxd3pal_pin.h"
#  include "fxnv10_pin.h"
#  include "fxnvmatch_pin.h"
#  include "fxnvhw_pin.h"
#  define FXNVH_FROM "pinned copy: tests/native/fxnvhw_pin.h (== the fork's S3 fxnvhw.h)"
#endif

#include "nvref.h"

/* GL_NV_register_combiners' enums (the design's Appendix A), written here */
enum {
    VAR_A = 0x8523, VAR_B = 0x8524, VAR_C = 0x8525, VAR_D = 0x8526, VAR_G = 0x8529,
    CC0 = 0x852A, CC1 = 0x852B, PRI = 0x852C, SP0 = 0x852E, SP1 = 0x852F, DISC = 0x8530,
    UI = 0x8536, UINV = 0x8537, EXPN = 0x8538, X2 = 0x853E, BNH = 0x8541,
    NUMGC = 0x854E, C0STAGE = 0x8550, C1STAGE = 0x8551,
    ZERO = 0, NONE = 0, BLUE = 0x1905, ALPHA = 0x1906, RGB = 0x1907,
    TEX0 = 0x84C0, TEX1 = 0x84C1
};

/* Glide's combine numbers, as g3ext.h has them (written here, not taken from
 * the header: fxnvsetup.h checks the header's mirror against g3ext.h) */
enum {
    G_ZERO = 0x00, G_TEXTURE_ALPHA = 0x01, G_ITALPHA = 0x08, G_ITRGB = 0x09,
    G_LOCAL_TEXTURE_ALPHA = 0x0a, G_LOCAL_TEXTURE_RGB = 0x0b, G_OTHER_TEXTURE_ALPHA = 0x0d,
    G_OTHER_TEXTURE_RGB = 0x0e, G_TEXTURE_RGB = 0x0f, G_TMU_CALPHA = 0x10, G_TMU_CCOLOR = 0x11
};
enum { M_ZERO = 0, M_X = 1, M_ONE_MINUS_X = 2, M_NEGATIVE_X = 3, M_X_MINUS_HALF = 4 };

/* ---- the r04 section 4.1 integer model ----------------------------------------- */

#define POISON (-100000)          /* a source the unit cannot read */
static int model_bad;             /* a program read a source its unit lacks */

static int r04_mode(int mode, int x)
{
    switch (mode) {
    case M_ZERO:         return 0;
    case M_X:            return x;
    case M_ONE_MINUS_X:  return 255 - x;
    case M_NEGATIVE_X:   return -x;
    default:             return x - 128;
    }
}

static int r04_src(const int *src, int code, int used)
{
    if (code < 0 || code >= 32)
        return model_bad = 1, 0;
    if (used && src[code] == POISON)
        return model_bad = 1, 0;
    return src[code] == POISON ? 0 : src[code];
}

/* one unit, one channel: A' + B', x (C' + 1) >> 8 (floor), + D', << shift,
 * clamp to [0, 255], inverted */
static int r04_unit(const struct fxnvh_cmb *m, const int *src)
{
    int a = r04_mode(m->a_mode, r04_src(src, m->a, m->a_mode != M_ZERO));
    int b = r04_mode(m->b_mode, r04_src(src, m->b, m->b_mode != M_ZERO));
    int c = r04_src(src, m->c, 1), d = r04_src(src, m->d, 1);
    long p, t;
    if (m->c_invert)
        c = 255 - c;
    if (m->d_invert)
        d = 255 - d;
    p = (long) (a + b) * (c + 1);
    p = p >= 0 ? p >> 8 : -((-p + 255) >> 8);
    t = (p + d) * (1L << m->shift);
    if (t < 0)
        t = 0;
    if (t > 255)
        t = 255;
    return m->invert ? 255 - (int) t : (int) t;
}

/* one pixel's inputs: the up TMU (TMU1 in a two-texture program, holding unit
 * 0's texture; the texture's own TMU otherwise), the dn TMU (TMU0, unit 1's),
 * their constants, and the iterated colour - R, G, B, A bytes */
typedef struct {
    int t_up[4], t_dn[4], k_up[4], k_dn[4], it[4];
} px_t;

/* the sources a unit reads for channel ch (3: alpha). An alpha unit has no
 * colour source: Glide's alpha combines map only the alpha ones (the h5
 * glide3 grTexAlphaCombineExt / grAlphaCombineExt switches; a colour one
 * falls to their default), so here a colour source in an alpha unit is a
 * source the unit lacks */
static void tmu_src(int *s, const int *tex, const int *other, const int *k, const int *it, int ch)
{
    int i;
    for (i = 0; i < 32; i++)
        s[i] = POISON;
    s[G_ZERO] = 0;
    s[G_LOCAL_TEXTURE_ALPHA] = tex[3];
    s[G_OTHER_TEXTURE_ALPHA] = other[3];
    s[G_ITALPHA] = it[3];
    s[G_TMU_CALPHA] = k[3];
    if (ch < 3) {
        s[G_LOCAL_TEXTURE_RGB] = tex[ch];
        s[G_OTHER_TEXTURE_RGB] = other[ch];
        s[G_ITRGB] = it[ch];
        s[G_TMU_CCOLOR] = k[ch];
    }
}

static void fbi_src(int *s, const int *tex, const int *it, int ch)
{
    int i;
    for (i = 0; i < 32; i++)
        s[i] = POISON;
    s[G_ZERO] = 0;
    s[G_TEXTURE_ALPHA] = tex[3];
    s[G_ITALPHA] = it[3];
    if (ch < 3) {
        s[G_TEXTURE_RGB] = tex[ch];
        s[G_ITRGB] = it[ch];
    }
}

/* the colour (R, G, B) and alpha a program writes for one pixel */
static void run(const struct fxnvh_prog *p, const px_t *x, int out[4])
{
    static const int zero4[4] = { 0, 0, 0, 0 };
    int up[4], dn[4], s[32], ch;
    for (ch = 0; ch < 4; ch++) {
        tmu_src(s, x->t_up, zero4, x->k_up, x->it, ch);
        up[ch] = r04_unit(ch < 3 ? &p->up_c : &p->up_a, s);
    }
    if (p->two)
        for (ch = 0; ch < 4; ch++) {
            tmu_src(s, x->t_dn, up, x->k_dn, x->it, ch);
            dn[ch] = r04_unit(ch < 3 ? &p->dn_c : &p->dn_a, s);
        }
    else   /* one texture: the other TMU passes it through or sits unused */
        memcpy(dn, up, sizeof(dn));
    for (ch = 0; ch < 4; ch++) {
        fbi_src(s, dn, x->it, ch);
        out[ch] = r04_unit(ch < 3 ? &p->fbi_c : &p->fbi_a, s);
    }
}

/* ---- DOOM 3's programs as GL state, for nvref (the S2 test's call lists) ---------- */

static int ref_bad;
static void r_ngc(nvr_state *s, int n) { if (nvr_parameteri(s, NUMGC, n)) ref_bad = 1; }
static void r_const(nvr_state *s, unsigned w, const float v[4]) { if (nvr_parameterfv(s, w, v)) ref_bad = 1; }
static void r_in(nvr_state *s, unsigned st, unsigned po, unsigned va, unsigned in, unsigned map,
                 unsigned use)
{
    if (nvr_combiner_input(s, st, po, va, in, map, use))
        ref_bad = 1;
}
static void r_out(nvr_state *s, unsigned st, unsigned po, unsigned ab, unsigned cd, unsigned sum,
                  unsigned scale, unsigned bias, int abd, int cdd, int mux)
{
    if (nvr_combiner_output(s, st, po, ab, cd, sum, scale, bias, abd, cdd, mux))
        ref_bad = 1;
}
static void r_fin(nvr_state *s, unsigned va, unsigned in, unsigned map, unsigned use)
{
    if (nvr_final_input(s, va, in, map, use))
        ref_bad = 1;
}
static void r_fin_abcd_zero(nvr_state *s)
{
    r_fin(s, VAR_A, ZERO, UI, RGB);
    r_fin(s, VAR_B, ZERO, UI, RGB);
    r_fin(s, VAR_C, ZERO, UI, RGB);
    r_fin(s, VAR_D, ZERO, UI, RGB);
}

static void gl_A(nvr_state *s, const float c0[4])
{
    nvr_init(s);
    r_ngc(s, 2);
    r_const(s, CC0, c0);
    r_in(s, C0STAGE, RGB, VAR_A, CC0, EXPN, RGB);
    r_in(s, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    r_out(s, C0STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 1, 0, 0);
    r_in(s, C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE);
    r_in(s, C1STAGE, ALPHA, VAR_B, TEX1, UI, ALPHA);
    r_out(s, C1STAGE, ALPHA, PRI, DISC, DISC, NONE, NONE, 0, 0, 0);
    r_fin_abcd_zero(s);
    r_fin(s, VAR_G, PRI, UI, ALPHA);
}

static void gl_P1(nvr_state *s)
{
    nvr_init(s);
    r_ngc(s, 1);
    r_out(s, C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0);
    r_fin_abcd_zero(s);
    r_fin(s, VAR_G, TEX0, UI, ALPHA);
}

static void gl_P2(nvr_state *s)
{
    nvr_init(s);
    r_ngc(s, 1);
    r_in(s, C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB);
    r_in(s, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    r_out(s, C0STAGE, RGB, SP0, DISC, DISC, NONE, NONE, 1, 0, 0);
    r_fin(s, VAR_G, SP0, UI, BLUE);
}

static void gl_P3(nvr_state *s, int v, const float c1[4])
{
    nvr_init(s);
    r_ngc(s, 1);
    r_in(s, C0STAGE, RGB, VAR_A, TEX0, UI, RGB);
    if (v == FXNVM_V_MODULATE)
        r_in(s, C0STAGE, RGB, VAR_B, PRI, UI, RGB);
    else if (v == FXNVM_V_INVERSE)
        r_in(s, C0STAGE, RGB, VAR_B, PRI, UINV, RGB);
    else
        r_in(s, C0STAGE, RGB, VAR_B, ZERO, UINV, RGB);
    r_in(s, C0STAGE, RGB, VAR_C, TEX1, UI, RGB);
    r_in(s, C0STAGE, RGB, VAR_D, CC1, UI, RGB);
    r_out(s, C0STAGE, RGB, SP0, SP1, DISC, NONE, NONE, 0, 0, 0);
    r_fin(s, VAR_A, SP1, UI, RGB);
    r_fin(s, VAR_B, SP0, UI, RGB);
    r_fin(s, VAR_C, ZERO, UI, RGB);
    r_fin(s, VAR_D, ZERO, UI, RGB);
    r_fin(s, VAR_G, ZERO, UI, ALPHA);
    r_const(s, CC1, c1);
}

static float gl_eval(const nvr_state *s, const int t0[4], const int t1[4], const int pri[4],
                     float out[4])
{
    nvr_frag f;
    int c;
    memset(&f, 0, sizeof(f));
    f.tex_enabled[0] = f.tex_enabled[1] = 1;
    for (c = 0; c < 4; c++) {
        f.tex[0][c] = (float) t0[c] / 255.0f;
        f.tex[1][c] = (float) t1[c] / 255.0f;
        f.primary[c] = (float) pri[c] / 255.0f;
    }
    if (nvr_eval(s, &f, out) != 0)
        ref_bad = 1;
    return out[3];
}

/* ---- inputs ------------------------------------------------------------------- */

static unsigned rng = 0x51E3D00Du;
static unsigned rnd(void)
{
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return rng;
}

/* a unit normal facing +Z as a bump-map texel (128 + 127 n), as DOOM 3's maps */
static unsigned rnd_normal(void)
{
    float n[3], l;
    unsigned b[3];
    int k;
    do {
        for (k = 0; k < 3; k++)
            n[k] = (float) ((int) (rnd() & 0xffff) - 32768) / 32768.0f;
        l = sqrtf(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
    } while (l < 0.1f || l > 1.0f);
    if (n[2] < 0.0f)
        n[2] = -n[2];
    for (k = 0; k < 3; k++)
        b[k] = (unsigned) (128.0f + 127.0f * n[k] / l + 0.5f);
    return 0xff000000u | b[0] << 16 | b[1] << 8 | b[2];
}

/* 256 palette entries: the first few fixed (flat, the axes, grazing), the rest
 * random unit normals, one in four any byte triple */
static void make_palette(unsigned pal[256])
{
    static const unsigned fixed[] = { 0xff8080ffu, 0xffff8080u, 0xff0080ffu, 0xff80ff80u,
                                      0xff8000ffu, 0xff808000u, 0xff000000u, 0xffffffffu };
    int i;
    for (i = 0; i < 256; i++)
        pal[i] = i < (int) (sizeof(fixed) / sizeof(fixed[0])) ? fixed[i]
               : (i & 3) == 3 ? 0xff000000u | (rnd() & 0xffffffu) : rnd_normal();
}

static void unpack(unsigned c, int t[4])
{
    t[0] = (int) ((c >> 16) & 255);
    t[1] = (int) ((c >> 8) & 255);
    t[2] = (int) (c & 255);
    t[3] = (int) (c >> 24);
}

/* a 6666 palette entry as the TMU reads it: each channel's top six bits,
 * widened (Glide's download keeps them; the texel path repeats the top bits) */
static void tex6666(unsigned e, int t[4])
{
    t[0] = (int) fxnvh_e6((e >> 18) & 63u);
    t[1] = (int) fxnvh_e6((e >> 10) & 63u);
    t[2] = (int) fxnvh_e6((e >> 2) & 63u);
    t[3] = (int) fxnvh_e6((e >> 26) & 63u);
}

static const float D3C0[4] = { 0.5f, 0.115f, 0.8925f, 1.0f };   /* DOOM 3's ambient vector */
static const int PRI_ODD[4] = { 37, 201, 90, 77 };   /* a primary that is neither white nor opaque */

/* ---- the tests ------------------------------------------------------------- */

TEST(header_under_test)
{
    printf("    header: %s\n", FXNVH_FROM);
    CHECK_EQ_I(FXNVH_ST_NV_ZERO, 5);
    CHECK_EQ_I(FXNVH_ST_NV_FALLOFF, 6);
    CHECK_EQ_I(FXNVH_ST_NV_COLOR, 9);
    /* the kind tags are no DOT3 key: disjoint from the key's bits */
    CHECK_EQ_U(FXNVH_PAL_KIND & (FXD3P_KEY_RGB | FXD3P_KEY_VALID | FXD3P_KEY_COHERENT), 0);
    CHECK_EQ_U(FXNVH_PAL_KIND, FXNVH_PAL_AMB | FXNVH_PAL_SPEC);
    /* the mirror of Glide's numbers is g3ext.h's */
    CHECK_EQ_I(FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, G_LOCAL_TEXTURE_ALPHA);
    CHECK_EQ_I(FXNVH_CMBX_OTHER_TEXTURE_RGB, G_OTHER_TEXTURE_RGB);
    CHECK_EQ_I(FXNVH_CMBX_TMU_CCOLOR, G_TMU_CCOLOR);
    CHECK_EQ_I(FXNVH_CMBX_ITALPHA, G_ITALPHA);
}

static struct fxnvh_in in_of(int kind, int u0_pal, int u1_pal, int d3mode, int rgb)
{
    struct fxnvh_in in;
    in.kind = kind;
    in.why = kind == FXNVM_UNKNOWN ? 0 : FXNVM_WHY_S2;
    in.cmbext = 1;
    in.two_tmus = 1;
    in.u0_pal = u0_pal;
    in.u1_pal = u1_pal;
    in.shared = 1;
    in.d3mode = d3mode;
    in.rgb = rgb;
    return in;
}

/* DOOM 3's draws, each with the state S3 gives it, and S1/S2's for the same
 * draw (fxnv_s1_fallback: every kind took S1's rule) */
TEST(each_kind_gets_its_state)
{
    static const struct {
        const char *what;
        int kind, u0_pal, u1_pal, d3mode, rgb, st;
        unsigned why;
    } T[] = {
        { "P1, the falloff", FXNVM_FALLOFF, 0, 0, FXNVH_D3_VERTEX, 0, FXNVH_ST_NV_FALLOFF, 0 },
        { "A, a paletted bump map", FXNVM_AMB, 1, 0, FXNVH_D3_VERTEX, 0, FXNVH_ST_NV_AMB, 0 },
        { "A, _flat", FXNVM_AMB, 0, 0, FXNVH_D3_VERTEX, 0, FXNVH_ST_NV_AMBV, 0 },
        { "A, a paletted falloff too", FXNVM_AMB, 1, 1, FXNVH_D3_VERTEX, 0, FXNVH_ST_NV_ZERO, 0 },
        { "P3/P5", FXNVM_COLOR, 0, 0, FXNVH_D3_VERTEX, 1, FXNVH_ST_NV_COLOR, 0 },
        { "P3/P5, both paletted, shared", FXNVM_COLOR, 1, 1, FXNVH_D3_VERTEX, 1, FXNVH_ST_NV_COLOR, 0 },
        { "P2, vertex mode", FXNVM_BUMP_L, 1, 0, FXNVH_D3_VERTEX, 0, FXNVH_ST_DOT3, 0 },
        { "P2, vertex mode, unpaletted", FXNVM_BUMP_L, 0, 0, FXNVH_D3_VERTEX, 0, FXNVH_ST_DOT3V, 0 },
        { "P2, draw mode", FXNVM_BUMP_L, 1, 0, FXNVH_D3_DRAW, 0, FXNVH_ST_DOT3, 0 },
        { "P2, draw mode, unpaletted", FXNVM_BUMP_L, 0, 0, FXNVH_D3_DRAW, 0, FXNVH_ST_SKIP,
          FXNVH_WHY_D3_NOPAL },
        { "P2, RETROGL_DOT3=skip", FXNVM_BUMP_L, 1, 0, FXNVH_D3_SKIP, 0, FXNVH_ST_SKIP,
          FXNVH_WHY_D3_SKIP },
        { "P2, RETROGL_DOT3=0", FXNVM_BUMP_L, 1, 0, FXNVH_D3_OFF, 0, FXNVH_ST_NV_ZERO, 0 },
        { "P4 (S4/S5)", FXNVM_SPEC, 1, 0, FXNVH_D3_VERTEX, 0, FXNVH_ST_NV_ZERO, 0 },
        { "an unknown program, alpha", FXNVM_UNKNOWN, 0, 0, FXNVH_D3_VERTEX, 0, FXNVH_ST_NV_ZERO, 0 },
        { "an unknown program, RGB", FXNVM_UNKNOWN, 0, 0, FXNVH_D3_VERTEX, 1, FXNVH_ST_SKIP,
          FXNVH_WHY_UNKNOWN },
    };
    int i, programs = 0;
    for (i = 0; i < (int) (sizeof(T) / sizeof(T[0])); i++) {
        struct fxnvh_in in = in_of(T[i].kind, T[i].u0_pal, T[i].u1_pal, T[i].d3mode, T[i].rgb);
        unsigned why = 77;
        int st = fxnvh_state(&in, &why), old;
        if (st != T[i].st || why != T[i].why)
            printf("    %s: state %d why %u, expected %d why %u\n", T[i].what, st, why, T[i].st,
                   T[i].why);
        CHECK_EQ_I(st, T[i].st);
        CHECK_EQ_U(why, T[i].why);
        /* old: S1/S2 drew it by S1's rule */
        old = fxnv_s1_fallback(T[i].rgb, 0, 0);
        CHECK_EQ_I(old, T[i].rgb ? FXNV_S1_DROP : FXNV_S1_ZERO);
        if (st >= FXNVH_ST_NV_FALLOFF || st == FXNVH_ST_DOT3 || st == FXNVH_ST_DOT3V)
            programs++;
        /* without the combine extension, or without the matcher's fit, S1's rule */
        in.cmbext = 0;
        CHECK_EQ_I(fxnvh_state(&in, &why), T[i].rgb ? FXNVH_ST_SKIP : FXNVH_ST_NV_ZERO);
        in.cmbext = 1;
        in.why = 0;
        CHECK_EQ_I(fxnvh_state(&in, &why), T[i].rgb ? FXNVH_ST_SKIP : FXNVH_ST_NV_ZERO);
    }
    CHECK_EQ_I(programs, 8);
    /* one TMU: A paletted and P3/P5 do not fit; A on _flat and P1 do */
    {
        struct fxnvh_in in = in_of(FXNVM_AMB, 1, 0, FXNVH_D3_VERTEX, 0);
        unsigned why;
        in.two_tmus = 0;
        CHECK_EQ_I(fxnvh_state(&in, &why), FXNVH_ST_NV_ZERO);
        in.u0_pal = 0;
        CHECK_EQ_I(fxnvh_state(&in, &why), FXNVH_ST_NV_AMBV);
        in = in_of(FXNVM_COLOR, 0, 0, FXNVH_D3_VERTEX, 1);
        in.two_tmus = 0;
        CHECK_EQ_I(fxnvh_state(&in, &why), FXNVH_ST_SKIP);
        CHECK_EQ_U(why, FXNVH_WHY_UNKNOWN);
        in = in_of(FXNVM_FALLOFF, 0, 0, FXNVH_D3_VERTEX, 0);
        in.two_tmus = 0;
        CHECK_EQ_I(fxnvh_state(&in, &why), FXNVH_ST_NV_FALLOFF);
        /* two textures with tables of their own: one table broadcast to both TMUs */
        in = in_of(FXNVM_COLOR, 1, 1, FXNVH_D3_VERTEX, 1);
        in.shared = 0;
        CHECK_EQ_I(fxnvh_state(&in, &why), FXNVH_ST_SKIP);
    }
    /* every program state is an NV state but P2's, which is 0.1.105's own */
    CHECK(fxnvh_is_nv(FXNVH_ST_NV_AMB) && fxnvh_is_nv(FXNVH_ST_NV_ZERO), "NV states");
    CHECK(!fxnvh_is_nv(FXNVH_ST_DOT3) && !fxnvh_is_nv(FXNVH_ST_SKIP), "P2 is FXD3S_DOT3");
    CHECK(fxnvh_owns_unit0(FXNVH_ST_NV_AMB) && !fxnvh_owns_unit0(FXNVH_ST_NV_AMBV)
              && !fxnvh_owns_unit0(FXNVH_ST_DOT3) && !fxnvh_owns_unit0(FXNVH_ST_NV_COLOR),
          "only A paletted reads unit 0 through an NV table");
    CHECK(!strcmp(fxnvh_state_name(FXNVH_ST_NV_AMBV), "av")
              && !strcmp(fxnvh_state_name(FXNVH_ST_DOT3), "p2"), "names");
}

/* The texture units a state's vertices carry. Old value: S1's rule draws
 * untextured - no unit. */
TEST(the_units_each_state_emits)
{
    CHECK_EQ_U(fxnvh_emit_units(FXNVH_ST_NV_FALLOFF, 3u), 1u);
    CHECK_EQ_U(fxnvh_emit_units(FXNVH_ST_NV_AMBV, 3u), 2u);
    CHECK_EQ_U(fxnvh_emit_units(FXNVH_ST_NV_AMB, 3u), 3u);
    CHECK_EQ_U(fxnvh_emit_units(FXNVH_ST_NV_COLOR, 3u), 3u);
    CHECK_EQ_U(fxnvh_emit_units(FXNVH_ST_NV_COLOR, 1u), 1u);   /* never a disabled unit */
    CHECK_EQ_U(fxnvh_emit_units(FXNVH_ST_NV_ZERO, 3u), 0u);    /* old: every kind */
    CHECK_EQ_U(fxnvh_emit_units(FXNVH_ST_DOT3, 3u), 0u);       /* P2: fxvb.c's own rule */
}

/* P1: G = TEX0.a, exact, whatever the texel's colour and the primary. Old
 * value: S1's rule wrote source alpha 0. */
TEST(p1_is_exact)
{
    struct fxnvh_prog p;
    nvr_state s;
    int a, bad = 0, old_differs = 0;
    CHECK_EQ_I(fxnvh_program(FXNVH_ST_NV_FALLOFF, 0, 0, &p), 1);
    CHECK_EQ_I(p.two, 0);
    CHECK_EQ_I(p.konst, FXNVH_K_NONE);
    ref_bad = 0;
    gl_P1(&s);
    for (a = 0; a < 256; a++) {
        px_t x;
        int out[4], t0[4] = { (int) (rnd() & 255), (int) (rnd() & 255), (int) (rnd() & 255), a };
        int t1[4] = { 9, 9, 9, 9 };
        float g[4];
        memset(&x, 0, sizeof(x));
        memcpy(x.t_up, t0, sizeof(t0));
        memcpy(x.it, PRI_ODD, sizeof(PRI_ODD));
        model_bad = 0;
        run(&p, &x, out);
        gl_eval(&s, t0, t1, PRI_ODD, g);
        if (model_bad || out[3] != a || fabsf(g[3] * 255.0f - (float) a) > 1e-3f)
            bad++;
        if (a != 0)   /* the old value, 0, differs */
            old_differs++;
    }
    CHECK(!ref_bad, "nvref took P1");
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(old_differs, 255);
}

/* A, the bump map paletted: G = max(0, clamp(exp C0 . exp TEX0)) x TEX1.a,
 * within 4 LSB of GL (measured: < 3.5) for DOOM 3's C0 and random ones, every
 * entry of a palette of unit normals, every falloff value. Old value: S1's
 * rule's 0; the buggy one: the table built as the design's 3.2 first said,
 * the DOT3 draw-mode builder with the light texel 255 x C0, which strays past
 * 4 LSB. */
TEST(a_paletted_is_within_4_lsb)
{
    struct fxnvh_prog p;
    double worst = 0.0, worst_byte = 0.0;
    int trial, bad = 0;
    CHECK_EQ_I(fxnvh_program(FXNVH_ST_NV_AMB, 0, 0, &p), 1);
    CHECK_EQ_I(p.two, 1);
    CHECK_EQ_I(p.konst, FXNVH_K_NONE);
    for (trial = 0; trial < 40; trial++) {
        float c0[4];
        unsigned pal[256], tab[256], byt[256];
        int n[256][4], lq[3], i, k;
        nvr_state s;
        if (trial == 0)
            memcpy(c0, D3C0, sizeof(c0));
        else
            for (k = 0; k < 4; k++)
                c0[k] = (float) (rnd() & 0xffff) / 65535.0f;
        make_palette(pal);
        fxd3p_decode(pal, n);
        for (k = 0; k < 3; k++)
            lq[k] = fxnvh_lq(c0[k]);
        fxnvh_amb_build((const int (*)[4]) n, lq, tab);
        fxd3p_build((const int (*)[4]) n, (unsigned) (c0[0] * 255.0f + 0.5f),
                    (unsigned) (c0[1] * 255.0f + 0.5f), (unsigned) (c0[2] * 255.0f + 0.5f), byt);
        ref_bad = 0;
        gl_A(&s, c0);
        for (i = 0; i < 256; i++)
            for (k = 0; k < 256; k += (trial ? 5 : 1)) {
                px_t x;
                int out[4], t0[4], t1[4] = { 90, 91, 92, k };
                float g[4];
                double e;
                memset(&x, 0, sizeof(x));
                unpack(pal[i], t0);
                tex6666(tab[i], x.t_up);
                memcpy(x.t_dn, t1, sizeof(t1));
                memcpy(x.it, PRI_ODD, sizeof(PRI_ODD));
                model_bad = 0;
                run(&p, &x, out);
                gl_eval(&s, t0, t1, PRI_ODD, g);
                e = fabs((double) out[3] - 255.0 * g[3]);
                if (model_bad || e > 4.0)
                    bad++;
                if (e > worst)
                    worst = e;
                tex6666(byt[i], x.t_up);
                run(&p, &x, out);
                e = fabs((double) out[3] - 255.0 * g[3]);
                if (e > worst_byte)
                    worst_byte = e;
            }
        CHECK(!ref_bad, "nvref took A");
    }
    printf("    A paletted: worst %.3f LSB; the byte-light table %.3f\n", worst, worst_byte);
    CHECK_EQ_I(bad, 0);
    CHECK(worst < 3.5, "A within 3.5 LSB");
    CHECK(worst_byte > 4.0, "the byte-light table (the buggy value) strays past 4 LSB");
}

/* A on _flat: the falloff x the constant c in the TMU's constant alpha, a
 * faithful rounding of GL's value (|error| < 1) for every falloff, DOOM 3's C0
 * (c = 200, the design's value) and 3000 random ones. Old value: S1's rule's 0;
 * the buggy one: the texel's alpha (255) read as the dot gives the falloff,
 * 28 % too bright for DOOM 3. */
TEST(a_on_flat_is_exact)
{
    static const int flat[4] = { 128, 128, 255, 255 };
    struct fxnvh_prog p;
    double worst = 0.0;
    int trial, bad = 0, buggy_bad = 0, lq[3], k;
    CHECK_EQ_I(fxnvh_program(FXNVH_ST_NV_AMBV, 0, 0, &p), 1);
    CHECK_EQ_I(p.two, 0);
    CHECK_EQ_I(p.konst, FXNVH_K_AMBV);
    for (k = 0; k < 3; k++)
        lq[k] = fxnvh_lq(D3C0[k]);
    CHECK_EQ_U(fxnvh_ambv_c(lq), 200u);
    for (trial = 0; trial < 3000; trial++) {
        float c0[4];
        unsigned c;
        int f;
        nvr_state s;
        if (trial == 0)
            memcpy(c0, D3C0, sizeof(c0));
        else
            for (k = 0; k < 4; k++)
                c0[k] = (float) (rnd() & 0xffff) / 65535.0f;
        for (k = 0; k < 3; k++)
            lq[k] = fxnvh_lq(c0[k]);
        c = fxnvh_ambv_c(lq);
        ref_bad = 0;
        gl_A(&s, c0);
        for (f = 0; f < 256; f++) {
            px_t x;
            int out[4], t1[4] = { 1, 2, 3, f };
            float g[4];
            double e;
            memset(&x, 0, sizeof(x));
            memcpy(x.t_up, t1, sizeof(t1));   /* the falloff on the one TMU */
            x.k_up[3] = (int) c;
            memcpy(x.it, PRI_ODD, sizeof(PRI_ODD));
            model_bad = 0;
            run(&p, &x, out);
            gl_eval(&s, flat, t1, PRI_ODD, g);
            e = fabs((double) out[3] - 255.0 * g[3]);
            if (model_bad || e >= 1.0)
                bad++;
            if (e > worst)
                worst = e;
            if (trial == 0 && fabs((double) f - 255.0 * g[3]) >= 1.0)
                buggy_bad++;   /* the texel alpha as the dot: G = the falloff */
        }
        CHECK(!ref_bad, "nvref took A");
        /* c is the least constant with (c + 1) / 256 >= t / 255 (t the flat
         * term at 1/32768: s / 32768), the header's own definition */
        {
            static const int fl[4] = { 1, 1, 255, 0 };
            unsigned long long sv = (unsigned long long) fxnvh_term(fl, lq);
            if (sv == 0)
                CHECK_EQ_U(c, 0u);
            else if (c < 255u) {
                CHECK((unsigned long long) (c + 1u) * 255u * 32768u >= 256u * sv, "c suffices");
                CHECK(c == 0u || (unsigned long long) c * 255u * 32768u < 256u * sv,
                      "c - 1 does not");
            }
        }
    }
    printf("    A on _flat: worst %.4f LSB\n", worst);
    CHECK_EQ_I(bad, 0);
    CHECK(buggy_bad > 200, "the texel alpha read as the dot (the buggy value) is wrong");
}

/* A on any other unpaletted map: the flat normal's term (section 3.2: the
 * lighting without the bump detail) - the result equals GL's for the flat
 * normal, not for the map's texel */
TEST(a_unpaletted_is_the_flat_normals_term)
{
    static const int flat[4] = { 128, 128, 255, 255 };
    struct fxnvh_prog p;
    nvr_state s;
    int lq[3], k, f, bad = 0, detail = 0;
    fxnvh_program(FXNVH_ST_NV_AMBV, 0, 0, &p);
    for (k = 0; k < 3; k++)
        lq[k] = fxnvh_lq(D3C0[k]);
    gl_A(&s, D3C0);
    for (f = 0; f < 256; f += 3) {
        px_t x;
        int out[4], t1[4] = { 4, 5, 6, f }, tn[4];
        float g[4], gn[4];
        unpack(rnd_normal(), tn);
        memset(&x, 0, sizeof(x));
        memcpy(x.t_up, t1, sizeof(t1));
        x.k_up[3] = (int) fxnvh_ambv_c(lq);
        model_bad = 0;
        run(&p, &x, out);
        gl_eval(&s, flat, t1, PRI_ODD, g);
        gl_eval(&s, tn, t1, PRI_ODD, gn);
        if (model_bad || fabs((double) out[3] - 255.0 * g[3]) >= 1.0)
            bad++;
        if (fabs(255.0 * gn[3] - 255.0 * g[3]) >= 1.0)
            detail++;   /* what the map's own normal would have given */
    }
    CHECK_EQ_I(bad, 0);
    CHECK(detail > 0, "the bump detail is what is left out");
}

/* P3/P5: rgb = TEX0 x V x TEX1 x C1, within 3 LSB, for V = the primary, its
 * inverse and 1. Old value: S1 dropped every draw that writes R, G or B. */
TEST(p3_p5_are_within_3_lsb)
{
    static const int VAR[3] = { FXNVM_V_MODULATE, FXNVM_V_INVERSE, FXNVM_V_IGNORE };
    int v;
    for (v = 0; v < 3; v++) {
        struct fxnvh_prog p;
        double worst = 0.0;
        int trial, bad = 0;
        CHECK_EQ_I(fxnvh_program(FXNVH_ST_NV_COLOR, VAR[v], 0, &p), 1);
        CHECK_EQ_I(p.two, 1);
        CHECK_EQ_I(p.konst, FXNVH_K_C1);
        for (trial = 0; trial < 200000; trial++) {
            float c1[4];
            nvr_state s;
            px_t x;
            int out[4], t0[4], t1[4], pri[4], ch;
            float g[4];
            unsigned k1;
            for (ch = 0; ch < 4; ch++) {
                c1[ch] = trial < 4 ? (float) (trial & 1) : (float) (rnd() & 0xffff) / 65535.0f;
                t0[ch] = (int) (rnd() & 255);
                t1[ch] = (int) (rnd() & 255);
                pri[ch] = (int) (rnd() & 255);
            }
            if (trial % 1000 == 0) {
                ref_bad = 0;
            }
            gl_P3(&s, VAR[v], c1);
            k1 = fxnvh_pack(c1);
            memset(&x, 0, sizeof(x));
            memcpy(x.t_up, t0, sizeof(t0));
            memcpy(x.t_dn, t1, sizeof(t1));
            for (ch = 0; ch < 4; ch++)
                x.k_up[ch] = (int) ((k1 >> (8 * ch)) & 255u);
            memcpy(x.it, pri, sizeof(pri));
            model_bad = 0;
            run(&p, &x, out);
            gl_eval(&s, t0, t1, pri, g);
            for (ch = 0; ch < 3; ch++) {
                double e = fabs((double) out[ch] - 255.0 * g[ch]);
                if (model_bad || e > 3.0)
                    bad++;
                if (e > worst)
                    worst = e;
            }
        }
        CHECK(!ref_bad, "nvref took P3");
        printf("    P3/P5 V=%s: worst %.3f LSB\n", fxnvm_variant_name(VAR[v]), worst);
        CHECK_EQ_I(bad, 0);
        /* old: S1 dropped the draw */
        CHECK_EQ_I(fxnv_s1_fallback(1, 1, 1), FXNV_S1_DROP);
    }
}

/* P2, the light constant over the draw, RETROGL_DOT3=draw: the DOT3 table's
 * entry passes through the TMU (MODULATE by white): within 4 LSB of GL
 * (measured < 3.5) for every entry and 2000 lights. The program reads no
 * primary colour, so the odd primary changes nothing. Old value: S1's rule's 0. */
TEST(p2_draw_mode_is_within_4_lsb)
{
    struct fxnvh_prog p;
    nvr_state s;
    double worst = 0.0;
    int trial, bad = 0, nonzero = 0;
    CHECK_EQ_I(fxnvh_program(FXNVH_ST_DOT3, 0, 0, &p), 1);
    CHECK_EQ_I(p.two, 0);
    gl_P2(&s);
    for (trial = 0; trial < 2000; trial++) {
        unsigned pal[256], tab[256], l = rnd_normal();
        int n[256][4], i, tl[4];
        if (trial == 0)
            l = 0xff8080ffu;   /* +Z: the flat normal's own light */
        unpack(l, tl);
        make_palette(pal);
        fxd3p_decode(pal, n);
        fxd3p_build((const int (*)[4]) n, (unsigned) tl[0], (unsigned) tl[1], (unsigned) tl[2], tab);
        for (i = 0; i < 256; i++) {
            px_t x;
            int out[4], t0[4];
            float g[4];
            double e;
            unpack(pal[i], t0);
            memset(&x, 0, sizeof(x));
            tex6666(tab[i], x.t_up);
            memcpy(x.it, PRI_ODD, sizeof(PRI_ODD));
            model_bad = 0;
            run(&p, &x, out);
            gl_eval(&s, t0, tl, PRI_ODD, g);
            e = fabs((double) out[3] - 255.0 * g[3]);
            if (model_bad || e > 4.0)
                bad++;
            if (e > worst)
                worst = e;
            if (out[3])
                nonzero++;
        }
    }
    printf("    P2 draw mode, constant light: worst %.3f LSB\n", worst);
    CHECK_EQ_I(bad, 0);
    CHECK(nonzero > 1000, "the old value 0 is not what is drawn");
}

/* P2 in the vertex mode (0.1.105's default, unchanged by S3): the iterated
 * alpha (the per-vertex flat term z) x the ratio palette's entry, doubled -
 * section 4.2's first-order model, here with a constant light: the result is
 * that model's value, bit for bit. Its distance from GL, region by region
 * (the S3 review, 2026-12-23, finding F1: design section 4.2's "exact where
 * L is constant over the draw" holds in none of them, and S3's 4 LSB holds
 * in the draw mode only):
 *  - the ratio fits (z >= 32, the normal lit at most twice as strongly as the
 *    flat one): the ratio's 6-bit step, doubled, the multiply and the 8-bit
 *    dot - within 3.5 x 2z/256 + 3 (under 10), and over 4 at worst (the old
 *    value: "within 4");
 *  - the ratio clamps at 2 (z >= 32, a normal lit more than twice as
 *    strongly): the result is 2z whatever the normal - the bump's detail is
 *    gone, and GL is up to ~190 LSB away (the old bound, 10, fails there);
 *  - a flat term under 32 (the ratio's floor): GL up to 255 away.
 * No result is over min(255, 2z): the vertex mode never lights a bump more
 * than twice as strongly as the flat normal. The Wine probe's cubes cg and
 * cb (nv10s3_probe.c) are the two pinned below. */
static int p2v_draw(const struct fxnvh_prog *p, const nvr_state *s, unsigned l, unsigned nrm,
                    double *gl)
{
    unsigned pal[256], tab[256];
    int n[256][4], i, tl[4], t0[4], out[4];
    px_t x;
    float g[4];
    for (i = 0; i < 256; i++)
        pal[i] = nrm;
    unpack(l, tl);
    unpack(nrm, t0);
    fxd3p_decode(pal, n);
    fxd3p_build_ratio((const int (*)[4]) n, (unsigned) tl[0], (unsigned) tl[1],
                      (unsigned) tl[2], 1, tab);
    memset(&x, 0, sizeof(x));
    tex6666(tab[0], x.t_up);
    x.it[0] = x.it[1] = x.it[2] = 255;
    x.it[3] = (int) fxd3_dot8(128, 128, 255, (unsigned) tl[0], (unsigned) tl[1],
                              (unsigned) tl[2]);
    run(p, &x, out);
    gl_eval(s, t0, tl, PRI_ODD, g);
    *gl = 255.0 * g[3];
    return out[3];
}

TEST(p2_vertex_mode_is_the_first_order_model)
{
    struct fxnvh_prog p, nos;
    nvr_state s;
    double worst_fit = 0.0, worst_clamp = 0.0, worst_low = 0.0, gl;
    int trial, bad = 0, shift_lost = 0, over = 0, n_fit = 0, n_clamp = 0, n_low = 0;
    int not_2z = 0, over_cap = 0, v;
    CHECK_EQ_I(fxnvh_program(FXNVH_ST_DOT3, 0, 1, &p), 1);
    CHECK_EQ_I(p.up_a.shift, 1);
    nos = p;
    nos.up_a.shift = 0;
    gl_P2(&s);
    for (trial = 0; trial < 3000; trial++) {
        unsigned pal[256], tab[256], l = rnd_normal(), z, zf, cap;
        int n[256][4], i, tl[4];
        if (trial == 0)
            l = 0xff8080ffu;
        unpack(l, tl);
        z = fxd3_dot8(128, 128, 255, (unsigned) tl[0], (unsigned) tl[1], (unsigned) tl[2]);
        zf = z < 32u ? 32u : z;
        cap = 2u * z > 255u ? 255u : 2u * z;
        make_palette(pal);
        fxd3p_decode(pal, n);
        fxd3p_build_ratio((const int (*)[4]) n, (unsigned) tl[0], (unsigned) tl[1],
                          (unsigned) tl[2], 1, tab);
        for (i = 0; i < 256; i++) {
            px_t x;
            int out[4], out_ns[4], t0[4], model, r6;
            unsigned dn = fxd3p_dot(n[i], 2 * tl[0] - 255, 2 * tl[1] - 255, 2 * tl[2] - 255);
            float g[4];
            double e;
            unpack(pal[i], t0);
            memset(&x, 0, sizeof(x));
            tex6666(tab[i], x.t_up);
            /* the vertex mode's colour array: white R, G, B, the flat term in alpha
             * (fxd3_vertex_alpha x 255 for a cube of one colour) */
            x.it[0] = x.it[1] = x.it[2] = 255;
            x.it[3] = (int) z;
            model_bad = 0;
            run(&p, &x, out);
            run(&nos, &x, out_ns);
            /* section 4.2: term x ratio x 2, the ratio min(255, (n 255 + z) / 2z) at 6 bits */
            r6 = (int) ((dn * 255u + zf) / (2u * zf));
            if (r6 > 255)
                r6 = 255;
            r6 = (int) fxnvh_e6((unsigned) r6 >> 2);
            model = ((int) z * (r6 + 1)) >> 8;
            model = model * 2 > 255 ? 255 : model * 2;
            if (model_bad || out[3] != model)
                bad++;
            if (out_ns[3] != out[3])
                shift_lost++;
            if ((unsigned) out[3] > cap)
                over_cap++;
            gl_eval(&s, t0, tl, PRI_ODD, g);
            e = fabs((double) out[3] - 255.0 * g[3]);
            if (z < 32u) {
                n_low++;
                if (e > worst_low)
                    worst_low = e;
            }
            else if (dn * 255u + zf < 512u * zf) {
                /* the arithmetic's own bound: the halved ratio rounded (+-0.5), cut to 6
                 * bits and widened (-3..+3): +-3.5 steps of 2z/256; the multiply's
                 * (r6 + 1)/256 and its floor, doubled: +-2; the 8-bit dot: +-1 */
                n_fit++;
                if (e > 3.5 * 2.0 * (double) z / 256.0 + 3.0)
                    over++;
                if (e > worst_fit)
                    worst_fit = e;
            }
            else {
                /* the ratio clamped at 255 (2.0): 2z, whatever the normal */
                n_clamp++;
                if ((unsigned) out[3] != cap)
                    not_2z++;
                if (e > worst_clamp)
                    worst_clamp = e;
            }
        }
    }
    printf("    P2 vertex mode, constant light: the ratio fits (%d): worst %.3f LSB; the ratio "
           "clamps (%d): %.3f; a flat term under 32 (%d): %.3f\n", n_fit, worst_fit, n_clamp,
           worst_clamp, n_low, worst_low);
    CHECK_EQ_I(bad, 0);
    CHECK(shift_lost > 100000, "the shift dropped (the buggy value) halves the result");
    CHECK(n_fit > 10000 && n_clamp > 1000 && n_low > 1000, "every region is sampled");
    CHECK_EQ_I(over, 0);
    CHECK(worst_fit < 10.0, "the 6-bit ratio, doubled: under 10 LSB where it fits (the Wine "
          "run's normalisation cube at the probe's light: 8.84)");
    CHECK(worst_fit > 4.0, "the old value, within 4 LSB where L is constant: false where the "
          "ratio fits");
    CHECK_EQ_I(not_2z, 0);
    CHECK_EQ_I(over_cap, 0);
    CHECK(worst_clamp > 100.0, "the old bound, 10 LSB: false where the ratio clamps");
    CHECK(worst_low > 200.0, "and where the flat term is under 32");
    /* the Wine probe's clamped cubes, each with the normal that faces the light
     * (the light texel itself): 2z, where GL lights it near full */
    v = p2v_draw(&p, &s, 0xfffa808cu, 0xfffa808cu, &gl);   /* cg: z 26 */
    printf("    cg (250, 128, 140), z 26: the normal facing the light %d, GL %.2f\n", v, gl);
    CHECK_EQ_I(v, 52);
    CHECK(gl - v > 150.0, "cg: GL is far above 2z");
    v = p2v_draw(&p, &s, 0xfffa8c96u, 0xfffa8c96u, &gl);   /* cb: z 46 */
    printf("    cb (250, 140, 150), z 46: the normal facing the light %d, GL %.2f\n", v, gl);
    CHECK_EQ_I(v, 92);
    CHECK(gl - v > 100.0, "cb: GL is far above 2z");
    /* and the flat normal under cb: in the ratio's range, near GL */
    v = p2v_draw(&p, &s, 0xfffa8c96u, 0xff8080ffu, &gl);
    printf("    cb, the flat normal: %d, GL %.2f\n", v, gl);
    CHECK(fabs(gl - v) < 4.0, "cb's flat normal: the ratio 1, near GL");
}

/* A primary colour that is not white: P2 reads none (fxnv_p2_comb takes the
 * environment as MODULATE by white), in either mode - the same draw with a
 * white primary gives the same alpha. The buggy value: the environment's own
 * MODULATE by the game's primary (NV10 leaves it black) - 0. */
TEST(p2_reads_no_primary_colour)
{
    struct fxnvh_prog d, v;
    int i, bad = 0, buggy_diff = 0;
    fxnvh_program(FXNVH_ST_DOT3, 0, 0, &d);
    fxnvh_program(FXNVH_ST_DOT3, 0, 1, &v);
    CHECK(d.up_a.a != G_ITALPHA && d.up_a.c != G_ITALPHA && d.up_c.a != G_ITRGB
              && d.up_c.c != G_ITRGB, "draw mode: no iterated source");
    for (i = 0; i < 4096; i++) {
        px_t x, w;
        int o1[4], o2[4], ch;
        struct fxnvh_prog bug = d;
        memset(&x, 0, sizeof(x));
        for (ch = 0; ch < 4; ch++) {
            x.t_up[ch] = (int) (rnd() & 255);
            x.it[ch] = (int) (rnd() & 255);
        }
        w = x;
        w.it[0] = w.it[1] = w.it[2] = w.it[3] = 255;
        run(&d, &x, o1);
        run(&d, &w, o2);
        if (o1[3] != o2[3])
            bad++;
        /* vertex mode: the alpha reads the iterated term (the colour array's
         * alpha), never its R, G and B */
        x.it[3] = w.it[3] = (int) (rnd() & 255);
        run(&v, &x, o1);
        run(&v, &w, o2);
        if (o1[3] != o2[3])
            bad++;
        /* the buggy reading: MODULATE by the game's primary (black, alpha 0) */
        fxnvh_mul(&bug.up_a, G_LOCAL_TEXTURE_ALPHA, G_ITALPHA, 0);
        x.it[3] = 0;
        run(&bug, &x, o1);
        run(&d, &x, o2);
        if (o1[3] != o2[3])
            buggy_diff++;
    }
    CHECK_EQ_I(bad, 0);
    CHECK(buggy_diff > 3000, "MODULATE by the game's black primary (the buggy value) gives 0");
}

/* the constants: C1 rounded (fxsetup.h's environment colour truncates), packed
 * ABGR as grConstantColorValueExt takes it; the light at 1/32768, exact */
TEST(the_constants)
{
    float c[4] = { 0.5f, 1.0f / 255.0f * 100.6f, 0.0f, 1.0f };
    unsigned k = fxnvh_pack(c);
    CHECK_EQ_U(k & 255u, 128u);            /* 127.5 rounds up; truncation: 127 */
    CHECK_EQ_U((unsigned) (0.5f * 255.0f), 127u);
    CHECK_EQ_U((k >> 8) & 255u, 101u);
    CHECK_EQ_U((k >> 16) & 255u, 0u);
    CHECK_EQ_U(k >> 24, 255u);
    CHECK_EQ_U(fxnvh_byte(NAN), 0u);
    CHECK_EQ_U(fxnvh_byte(-1.0f), 0u);
    CHECK_EQ_U(fxnvh_byte(2.0f), 255u);
    CHECK_EQ_I(fxnvh_lq(0.5f), 0);
    CHECK_EQ_I(fxnvh_lq(1.0f), 32768);
    CHECK_EQ_I(fxnvh_lq(0.0f), -32768);
    CHECK_EQ_I(fxnvh_lq(NAN), -32768);
    CHECK_EQ_I(fxnvh_lq(0.8925f), 25723);  /* 0.8925 x 65536 = 58490.88 */
    /* the 6-bit widening: 0 -> 0, 63 -> 255, 32 -> 130 */
    CHECK_EQ_U(fxnvh_e6(0u), 0u);
    CHECK_EQ_U(fxnvh_e6(63u), 255u);
    CHECK_EQ_U(fxnvh_e6(32u), 130u);
    /* the nearest 6-bit value to every term */
    {
        int s, bad = 0;
        for (s = 0; s <= 255 * 32768; s += 977) {
            unsigned b = fxnvh_near6(s), k6;
            long best = -1;
            for (k6 = 0; k6 < 64; k6++) {
                long d = labs((long) fxnvh_e6(k6) * 32768 - s);
                if (best < 0 || d < best)
                    best = d;
            }
            if (labs((long) b * 32768 - s) != best)
                bad++;
        }
        CHECK_EQ_I(bad, 0);
    }
}

/* ---- the contract's mutations: each must fail its comparison --------------------- */

/* every LOCAL source read as OTHER and the reverse */
static void swap_local_other(struct fxnvh_cmb *m)
{
    unsigned char *f[4] = { &m->a, &m->b, &m->c, &m->d };
    int i;
    for (i = 0; i < 4; i++) {
        if (*f[i] == G_LOCAL_TEXTURE_ALPHA) *f[i] = G_OTHER_TEXTURE_ALPHA;
        else if (*f[i] == G_OTHER_TEXTURE_ALPHA) *f[i] = G_LOCAL_TEXTURE_ALPHA;
        else if (*f[i] == G_LOCAL_TEXTURE_RGB) *f[i] = G_OTHER_TEXTURE_RGB;
        else if (*f[i] == G_OTHER_TEXTURE_RGB) *f[i] = G_LOCAL_TEXTURE_RGB;
    }
}

static void swap_prog(struct fxnvh_prog *p)
{
    swap_local_other(&p->up_a);
    swap_local_other(&p->up_c);
    swap_local_other(&p->dn_a);
    swap_local_other(&p->dn_c);
}

/* how far a program (with its tables) strays from GL over a fixed set of
 * pixels; kind: 0 P1, 1 A, 2 A _flat, 3 P3 modulate, 4 P2 draw */
static double stray(int kind, const struct fxnvh_prog *p, int halve, int wrong_vec, int it_alpha)
{
    static const int flat[4] = { 128, 128, 255, 255 };
    nvr_state s;
    unsigned pal[256], tab[256];
    int n[256][4], lq[3], k, i;
    double worst = 0.0;
    float c0[4] = { 0.5f, 0.115f, 0.8925f, 1.0f }, c1[4] = { 0.8f, 0.6f, 0.4f, 1.0f };
    unsigned saved = rng;
    rng = 0x1234567u;
    make_palette(pal);
    fxd3p_decode(pal, n);
    for (k = 0; k < 3; k++)
        lq[k] = fxnvh_lq(wrong_vec ? c1[k] : c0[k]);
    if (kind == 1 || kind == 2)
        gl_A(&s, c0);
    else if (kind == 0)
        gl_P1(&s);
    else if (kind == 3)
        gl_P3(&s, FXNVM_V_MODULATE, c1);
    else
        gl_P2(&s);
    if (kind == 1)
        fxnvh_amb_build((const int (*)[4]) n, lq, tab);
    else if (kind == 4)
        fxd3p_build((const int (*)[4]) n, 220, 140, 230, tab);
    for (i = 0; i < 256; i++) {
        px_t x;
        int out[4], t0[4], t1[4], pri[4], ch;
        float g[4];
        double e;
        if (halve)
            tab[i] = (tab[i] >> 1) & 0x7f7f7f7fu;
        memset(&x, 0, sizeof(x));
        for (ch = 0; ch < 4; ch++) {
            t1[ch] = (int) (rnd() & 255);
            pri[ch] = it_alpha ? (int) (rnd() & 255) : 255;
        }
        unpack(pal[i], t0);
        memcpy(x.it, pri, sizeof(pri));
        if (kind == 0)
            memcpy(x.t_up, t1, sizeof(t1)), memcpy(t0, t1, sizeof(t1));
        else if (kind == 1) {
            tex6666(tab[i], x.t_up);
            memcpy(x.t_dn, t1, sizeof(t1));
        }
        else if (kind == 2) {
            memcpy(t0, flat, sizeof(flat));
            memcpy(x.t_up, t1, sizeof(t1));
            x.k_up[3] = (int) fxnvh_ambv_c(lq);
        }
        else if (kind == 3) {
            unsigned kk = fxnvh_pack(c1);
            memcpy(x.t_up, t0, sizeof(t0));
            memcpy(x.t_dn, t1, sizeof(t1));
            for (ch = 0; ch < 4; ch++)
                x.k_up[ch] = (int) ((kk >> (8 * ch)) & 255u);
        }
        else {
            static const int tl[4] = { 220, 140, 230, 255 };
            tex6666(tab[i], x.t_up);
            memcpy(t1, tl, sizeof(tl));
        }
        run(p, &x, out);
        gl_eval(&s, t0, t1, pri, g);
        if (kind == 3) {
            for (ch = 0; ch < 3; ch++) {
                e = fabs((double) out[ch] - 255.0 * g[ch]);
                if (e > worst)
                    worst = e;
            }
        }
        else {
            e = fabs((double) out[3] - 255.0 * g[3]);
            if (e > worst)
                worst = e;
        }
    }
    rng = saved;
    return worst;
}

TEST(the_contract_mutations_fail)
{
    static const int ST[5] = { FXNVH_ST_NV_FALLOFF, FXNVH_ST_NV_AMB, FXNVH_ST_NV_AMBV,
                               FXNVH_ST_NV_COLOR, FXNVH_ST_DOT3 };
    static const double TOL[5] = { 0.001, 4.0, 0.999, 3.0, 4.0 };
    static const char *const NAME[5] = { "P1", "A", "A _flat", "P3", "P2 draw" };
    int k;
    for (k = 0; k < 5; k++) {
        struct fxnvh_prog p, m;
        double ok, sw, it;
        fxnvh_program(ST[k], FXNVM_V_MODULATE, 0, &p);
        ok = stray(k, &p, 0, 0, 0);
        CHECK(ok <= TOL[k], NAME[k]);
        /* local and other swapped */
        m = p;
        swap_prog(&m);
        sw = stray(k, &m, 0, 0, 0);
        /* iterated alpha left in the alpha combine (the primary not opaque) */
        m = p;
        if (k == 3)
            fxnvh_mul(&m.fbi_c, G_TEXTURE_RGB, G_ITALPHA, 0);
        else
            fxnvh_mul(&m.fbi_a, G_TEXTURE_ALPHA, G_ITALPHA, 0);
        it = stray(k, &m, 0, 0, 1);
        printf("    %s: right %.3f, local/other swapped %.3f, iterated alpha in a combine %.3f\n",
               NAME[k], ok, sw, it);
        CHECK(sw > TOL[k], "swapped: fails");
        CHECK(it > TOL[k], "iterated alpha: fails");
        /* and the right program does not care about the primary */
        CHECK(stray(k, &p, 0, 0, 1) <= TOL[k], "no iterated read");
    }
    /* the palette halved (A's table, the DOT3 table) and A's table built from
     * the wrong vector (C1's): fail */
    {
        struct fxnvh_prog p;
        double h, w, h2;
        fxnvh_program(FXNVH_ST_NV_AMB, 0, 0, &p);
        h = stray(1, &p, 1, 0, 0);
        w = stray(1, &p, 0, 1, 0);
        fxnvh_program(FXNVH_ST_DOT3, 0, 0, &p);
        h2 = stray(4, &p, 1, 0, 0);
        printf("    A's table halved %.3f, from the wrong vector %.3f; P2's halved %.3f\n", h, w,
               h2);
        CHECK(h > 4.0, "A's table halved: fails");
        CHECK(w > 4.0, "A's table from the wrong vector: fails");
        CHECK(h2 > 4.0, "the DOT3 table halved: fails");
    }
    /* A's constant from the wrong vector, A _flat: fails */
    {
        struct fxnvh_prog p;
        fxnvh_program(FXNVH_ST_NV_AMBV, 0, 0, &p);
        CHECK(stray(2, &p, 0, 1, 0) >= 1.0, "A's constant from the wrong vector: fails");
    }
}

/* ---- the palette owner (section 5.6) ------------------------------------------- *
 * A model of the record as fxsetup.c and fxnvsetup.h keep it, built on the
 * header's helpers; the real one runs in the DLL under Wine (nv10s3_wine.sh).
 * bug: 1 = A's table does not take the record (the record left on the DOT3
 * key), 2 = no saved DOT3 key, 3 = a global-palette restore before A's table,
 * 4 = P3/P5 taken for unit 0's owner (no restore before a paletted unit-0
 * texture: design 5.6's "skipped for the NV kinds", which the code never did -
 * the S3 review, finding F5). */

typedef struct {
    int inhw;
    unsigned key, saved;
    int lq[3];
    int sends, restores;
    char last;          /* 'D' a DOT3 table, 'A' A's, 'G' the global palette */
    unsigned last_key;  /* the DOT3 key of the last DOT3 table sent */
    int bug;
} rec_t;

static void rec_init(rec_t *r, int bug)
{
    memset(r, 0, sizeof(*r));
    r->bug = bug;
}

/* fxsetup.c fxd3_ensure, its keep test reduced to the key (one source table) */
static void rec_dot3(rec_t *r, unsigned key)
{
    key &= FXD3P_KEY_RGB | FXD3P_KEY_COHERENT;
    if (r->inhw && r->key == (key | FXD3P_KEY_VALID))
        return;
    r->sends++;
    r->last = 'D';
    r->last_key = key;
    r->inhw = 1;
    r->key = key | FXD3P_KEY_VALID;
}

/* fxsetup.c fxd3_palette_for_setup for P2's unit 0 */
static void rec_p2_setup(rec_t *r)
{
    if (r->key & FXD3P_KEY_VALID)
        rec_dot3(r, r->key);
    else if (r->key & FXNVH_PAL_KIND)
        r->inhw = 0;   /* the render start sends */
    else
        rec_dot3(r, 0x8080ffu | FXD3P_KEY_COHERENT);
}

/* fxsetup.c fxd3PaletteForDraw: key 0 = no light */
static void rec_p2_render(rec_t *r, unsigned key)
{
    if (key)
        rec_dot3(r, key);
    else if (r->key & FXNVH_PAL_KIND)
        rec_dot3(r, r->bug == 2 ? 0x8080ffu | FXD3P_KEY_COHERENT : fxnvh_dot3_key(r->key, r->saved));
}

/* fxsetup.c's restore + fxnvsetup.h fxnv_amb_ensure for A */
static void rec_a_setup(rec_t *r, const int lq[3])
{
    static const char src = 0;
    if (r->inhw && (r->bug == 3 || !fxnvh_owns_unit0(FXNVH_ST_NV_AMB))) {
        r->inhw = 0;
        r->sends++;
        r->restores++;
        r->last = 'G';
    }
    if (r->bug == 1 && r->inhw && (r->key & FXD3P_KEY_VALID))
        ;   /* buggy: the A table goes out, the record keeps the DOT3 key */
    else if (fxnvh_amb_keep(r->inhw, r->key, &src, 0, r->lq, lq, &src, 0))
        return;
    r->sends++;
    r->last = 'A';
    if (r->bug == 1)
        return;
    r->saved = fxnvh_saved_key(r->key, r->saved);
    r->inhw = 1;
    r->key = FXNVH_PAL_AMB;
    memcpy(r->lq, lq, sizeof(r->lq));
}

/* fxnvsetup.h fxnvSetupTexture_NoLock's two-texture branch for P3/P5 and
 * fxsetup.c fxd3_palette_for_setup for its paletted unit-0 texture: P3 is not
 * unit 0's owner (fxnvh_owns_unit0: A alone), so the record is left as it is
 * and 0.1.105's restore runs - the global palette goes back over a DOT3 or A
 * table; an unpaletted texture returns before it. An owner hides the record
 * for the setup and puts it back after it. */
static void rec_p3_setup(rec_t *r, int paletted)
{
    const int owner = r->bug == 4 || fxnvh_owns_unit0(FXNVH_ST_NV_COLOR);
    const int inhw = r->inhw;
    if (owner)
        r->inhw = 0;
    if (paletted && r->inhw) {
        r->inhw = 0;
        r->sends++;
        r->restores++;
        r->last = 'G';
    }
    if (owner)
        r->inhw = inhw;
}

TEST(the_palette_owner)
{
    const unsigned KF = 0x8080ffu | FXD3P_KEY_COHERENT, K1 = 0xa0c0e0u | FXD3P_KEY_COHERENT;
    int lq[3], k, bug;
    for (k = 0; k < 3; k++)
        lq[k] = fxnvh_lq(D3C0[k]);
    /* P2(flat key), A, P2(flat key): three tables, the last P2's (buggy: the
     * record left on the flat key keeps A's table - two) */
    for (bug = 0; bug <= 1; bug++) {
        rec_t r;
        rec_init(&r, bug);
        rec_p2_setup(&r);
        rec_p2_render(&r, KF);
        rec_a_setup(&r, lq);
        rec_p2_setup(&r);
        rec_p2_render(&r, KF);
        if (!bug) {
            CHECK_EQ_I(r.sends, 3);
            CHECK_EQ_I(r.last, 'D');
            CHECK_EQ_U(r.last_key, KF);
        }
        else {
            CHECK_EQ_I(r.sends, 2);
            CHECK_EQ_I(r.last, 'A');   /* the G table stays where P2 reads */
        }
    }
    /* P2, P2 with one key: one table (the flat key from an empty record);
     * with another key the first setup's +Z goes first, and the second P2
     * sends nothing */
    {
        rec_t r;
        rec_init(&r, 0);
        rec_p2_setup(&r);
        rec_p2_render(&r, KF);
        rec_p2_setup(&r);
        rec_p2_render(&r, KF);
        CHECK_EQ_I(r.sends, 1);
        rec_init(&r, 0);
        rec_p2_setup(&r);
        rec_p2_render(&r, K1);
        CHECK_EQ_I(r.sends, 2);
        rec_p2_setup(&r);
        rec_p2_render(&r, K1);
        CHECK_EQ_I(r.sends, 2);
        CHECK_EQ_U(r.last_key, K1);
    }
    /* a P2 with no light after A sends the last DOT3 key (buggy: +Z): the
     * first setup's +Z (0.1.105's "no light seen yet"), K1, A's, K1 again */
    for (bug = 0; bug <= 2; bug += 2) {
        rec_t r;
        rec_init(&r, bug);
        rec_p2_setup(&r);
        rec_p2_render(&r, K1);
        rec_a_setup(&r, lq);
        rec_p2_setup(&r);
        CHECK_EQ_I(r.sends, 3);   /* the setup sends nothing over A's table */
        CHECK_EQ_I(r.inhw, 0);
        rec_p2_render(&r, 0u);
        CHECK_EQ_I(r.last, 'D');
        CHECK_EQ_U(r.last_key, bug ? KF : K1);
        CHECK_EQ_I(r.sends, 4);
    }
    /* A after a DOT3 table: no global-palette restore - one download (buggy:
     * the restore first, two); A twice with one light: once */
    for (bug = 0; bug <= 3; bug += 3) {
        rec_t r;
        rec_init(&r, bug);
        rec_p2_render(&r, K1);
        rec_a_setup(&r, lq);
        CHECK_EQ_I(r.sends, bug ? 3 : 2);
        CHECK_EQ_I(r.restores, bug ? 1 : 0);
        rec_a_setup(&r, lq);
        CHECK_EQ_I(r.sends, bug ? 5 : 2);
    }
    /* a P3 whose unit-0 texture is paletted, after a DOT3 table: the global
     * palette goes back (A alone skips the restore), and the next P2 sends its
     * table again; after A's table the same. Buggy (4, P3 an owner): no
     * restore - the P3 reads the DOT3 table, then A's, as its palette */
    for (bug = 0; bug <= 4; bug += 4) {
        rec_t r;
        rec_init(&r, bug);
        rec_p2_setup(&r);
        rec_p2_render(&r, K1);   /* +Z, then K1 */
        rec_p3_setup(&r, 1);
        CHECK_EQ_I(r.restores, bug ? 0 : 1);
        CHECK_EQ_I(r.last, bug ? 'D' : 'G');
        CHECK_EQ_I(r.sends, bug ? 2 : 3);
        CHECK_EQ_I(r.inhw, bug ? 1 : 0);
        rec_p2_setup(&r);
        rec_p2_render(&r, K1);
        CHECK_EQ_I(r.sends, bug ? 2 : 4);
        CHECK_EQ_I(r.last, 'D');
        rec_a_setup(&r, lq);
        rec_p3_setup(&r, 1);
        CHECK_EQ_I(r.restores, bug ? 0 : 2);
        CHECK_EQ_I(r.last, bug ? 'A' : 'G');
        CHECK_EQ_I(r.sends, bug ? 3 : 6);
    }
    /* an unpaletted unit-0 texture: no restore - the DOT3 table stays, and the
     * next P2 with the same key sends nothing */
    {
        rec_t r;
        rec_init(&r, 0);
        rec_p2_render(&r, K1);
        rec_p3_setup(&r, 0);
        CHECK_EQ_I(r.restores, 0);
        CHECK_EQ_I(r.inhw, 1);
        rec_p2_setup(&r);
        rec_p2_render(&r, K1);
        CHECK_EQ_I(r.sends, 1);
    }
    /* the helpers themselves */
    CHECK_EQ_U(fxnvh_dot3_key(K1 | FXD3P_KEY_VALID, 0u), K1);
    CHECK_EQ_U(fxnvh_dot3_key(FXNVH_PAL_AMB, K1 | FXD3P_KEY_VALID), K1);
    CHECK_EQ_U(fxnvh_dot3_key(FXNVH_PAL_AMB, 0u), KF);   /* nothing saved: +Z */
    CHECK_EQ_U(fxnvh_dot3_key(0u, K1 | FXD3P_KEY_VALID), KF);   /* no NV table: 0.1.105's +Z */
    CHECK_EQ_U(fxnvh_saved_key(K1 | FXD3P_KEY_VALID, 5u), K1 | FXD3P_KEY_VALID);
    CHECK_EQ_U(fxnvh_saved_key(FXNVH_PAL_AMB, K1 | FXD3P_KEY_VALID), K1 | FXD3P_KEY_VALID);
    {
        static const char a = 0, b = 0;
        int lq2[3] = { lq[0], lq[1], lq[2] + 1 };
        CHECK(fxnvh_amb_keep(1, FXNVH_PAL_AMB, &a, 3, lq, lq, &a, 3), "keep");
        CHECK(!fxnvh_amb_keep(0, FXNVH_PAL_AMB, &a, 3, lq, lq, &a, 3), "not in the table");
        CHECK(!fxnvh_amb_keep(1, FXNVH_PAL_AMB | FXD3P_KEY_VALID, &a, 3, lq, lq, &a, 3), "a DOT3 key");
        CHECK(!fxnvh_amb_keep(1, FXNVH_PAL_AMB, &a, 3, lq, lq, &b, 3), "another source");
        CHECK(!fxnvh_amb_keep(1, FXNVH_PAL_AMB, &a, 3, lq, lq, &a, 4), "a new generation");
        CHECK(!fxnvh_amb_keep(1, FXNVH_PAL_AMB, &a, 3, lq, lq2, &a, 3), "another light");
    }
}

MUNIT_MAIN("ICD 0.1.107-nv10 S3: the hardware programs, A's table and the palette owner (fxnvhw.h)", {
    RUN(header_under_test);
    RUN(each_kind_gets_its_state);
    RUN(the_units_each_state_emits);
    RUN(p1_is_exact);
    RUN(a_paletted_is_within_4_lsb);
    RUN(a_on_flat_is_exact);
    RUN(a_unpaletted_is_the_flat_normals_term);
    RUN(p3_p5_are_within_3_lsb);
    RUN(p2_draw_mode_is_within_4_lsb);
    RUN(p2_vertex_mode_is_the_first_order_model);
    RUN(p2_reads_no_primary_colour);
    RUN(the_constants);
    RUN(the_contract_mutations_fail);
    RUN(the_palette_owner);
})
