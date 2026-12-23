/* test_icd_nv10_spec.c
 *
 * Guards voodoo-cleanroom ICD 0.1.107-nv10, stage S4 (fork retro3dfx-gl,
 * branch retro3dfx-0107-nv10, on top of the S3 review's 7e8a6e2; clean-room
 * lane, 2026-12-23): P4, DOOM 3's specular pass, drawn in the flat mode
 * (RETROGL_NV10=flat, and 1/on) with the true lobe -
 * src/mesa/drivers/glide/fxnvspec.h, pure C: the four lobe tables of the
 * design's section 3.5 at their sizes, the projective coordinates that read
 * them from the half-angle vector H, P4's state and its Glide program.
 * fxnvsetup.h makes the table a texture, sets it up on TMU0 and writes the
 * coordinates; fxvb.c fxCheckTexSizes calls it. Design:
 * voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, sections 3.3
 * to 3.5 and the S4 row of section 7.
 *
 * What the tables are checked against: the design's numbers (centre 255, the
 * 20-degree ring at f(cos 20) = 0.547, the zero ring, the corners), a second
 * implementation of the same formula written here (atan of the radius, not the
 * header's 1/sqrt), and the digests of voodoo-cleanroom/tools/nvspec_model.py's
 * tables (the design's host model, the oracle: its lobe_table(c, n) for the four
 * lobes, summed and FNV-1a hashed - numbers computed once with numpy and written
 * here). Each lobe's bilinear error is measured on nvspec_model's dense grid (16 x
 * 16 points per texel) against section 3.5's bounds.
 *
 * What the pass is checked against: the lobe read at fxnvs_coord's projective
 * position (bilinear, GL texel centres, clamped; tclampw - Hz < 0 - reads the
 * corner), P4's Glide program (fxnvs_program) run through the r04 section 4.1
 * integer model (written out again here, as test_icd_nv10_hw.c has it), and the
 * game's blend DST_ALPHA, SRC_ALPHA on alpha alone - against
 * tests/native/nvref.h evaluating DOOM 3's P4 program for a flat normal map
 * (TEXTURE0 = the exact +Z normal, TEXTURE1 = the exact normalised H, as an
 * ideal normalisation cube gives it) and the same blend in float: within the
 * 31.4-degree table's bound plus 2 LSB in the source alpha, and that scaled by
 * the doubling in the destination.
 *
 * Every test asserts the new value and the old one: S1 to S3 drew P4 by S1's
 * rule (fxnv10.h fxnv_s1_fallback via fxnvhw.h fxnvh_state: untextured, source
 * alpha 0 - so the pass zeroed the destination alpha), and where a buggy
 * reading exists it is named (the design's first draft, one 31.4-degree table
 * with R = 0.64; a lobe of 32 x 32 or 64 x 64 where 128 is needed; a read that
 * ignores the W clamp; coordinates left as unit 1's own after a fallback; the
 * other texel-centre convention).
 *
 * The header under test is the TRUE SOURCE when this checkout's fork clone
 * (voodoo-cleanroom/build/retro3dfx-gl) carries fxnvspec.h, else the pinned
 * byte-identical copy fxnvspec_pin.h beside this file
 * (tests/python/test_icd_nv10_source.py keeps the pin equal to the fork's).
 * The wiring - the texture download, the recorded TMU coordinates, the blend
 * and colour mask, the palette record around P4 - runs under Wine:
 * voodoo-cleanroom/tools/nv10s4_wine.sh with tools/nv10s4_probe.c.
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>
#include <math.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvspec.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3pal.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnv10.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvmatch.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvhw.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvspec.h"
#    define FXNVS_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxnvspec.h"
#  endif
#endif
#ifndef FXNVSPEC_H
#  include "fxdoom3_pin.h"
#  include "fxd3pal_pin.h"
#  include "fxnv10_pin.h"
#  include "fxnvmatch_pin.h"
#  include "fxnvhw_pin.h"
#  include "fxnvspec_pin.h"
#  define FXNVS_FROM "pinned copy: tests/native/fxnvspec_pin.h (== the fork's S4 fxnvspec.h)"
#endif

#include "nvref.h"

/* GL_NV_register_combiners' enums (the design's Appendix A), written here */
enum {
    VAR_A = 0x8523, VAR_B = 0x8524, VAR_C = 0x8525, VAR_D = 0x8526, VAR_G = 0x8529,
    PRI = 0x852C, DISC = 0x8530, UI = 0x8536, EXPN = 0x8538, X2 = 0x853E, BNH = 0x8541,
    NUMGC = 0x854E, C0STAGE = 0x8550, C1STAGE = 0x8551,
    ZERO = 0, NONE = 0, BLUE = 0x1905, ALPHA = 0x1906, RGB = 0x1907,
    TEX0 = 0x84C0, TEX1 = 0x84C1
};

/* Glide's combine numbers, as g3ext.h has them (written here) */
enum {
    G_ZERO = 0x00, G_TEXTURE_ALPHA = 0x01, G_ITALPHA = 0x08, G_ITRGB = 0x09,
    G_LOCAL_TEXTURE_ALPHA = 0x0a, G_LOCAL_TEXTURE_RGB = 0x0b, G_OTHER_TEXTURE_ALPHA = 0x0d,
    G_OTHER_TEXTURE_RGB = 0x0e, G_TEXTURE_RGB = 0x0f, G_TMU_CALPHA = 0x10, G_TMU_CCOLOR = 0x11
};
enum { M_ZERO = 0, M_X = 1, M_ONE_MINUS_X = 2, M_NEGATIVE_X = 3, M_X_MINUS_HALF = 4 };

#define PI_D 3.14159265358979323846
#define DEG (PI_D / 180.0)

/* section 3.5's bounds (LSB: max over the table / where F > 0.1), and the dense
 * maximum this test measures for the 31.4-degree table (3.0197: the design's 2.98
 * is the sampled maximum of nvspec_model.table_error; table_error_dense, 16 x 16
 * points per texel, gives 3.0197 - see t_bilinear_error) */
static const double BOUND_MAX[4] = { 2.98, 2.17, 0.96, 0.68 };
static const double BOUND_LIT[4] = { 0.67, 0.52, 0.52, 0.68 };
#define LOBE0_DENSE 3.02

/* ---- the formula again, independently (atan of the radius, the angle stretch) ------ */

static double ind_f(double x)        /* design 3.3: P4's combiner arithmetic */
{
    double p = 2.0 * x - 1.0, q;
    if (p > 1.0)
        p = 1.0;
    if (p < -1.0)
        p = -1.0;
    q = p > 0.0 ? p * p : 0.0;
    q = 2.0 * q - 1.0;
    if (q > 1.0)
        q = 1.0;
    return q > 0.0 ? q : 0.0;
}

static double ind_fc(double theta_deg, double c)   /* nvspec_model.f_c */
{
    if (!(theta_deg < c))
        return 0.0;
    return ind_f(cos(theta_deg * 31.4 / c * DEG));
}

static double ind_R(double c)
{
    double a = c + 3.0 < 80.0 ? c + 3.0 : 80.0;
    return tan(a * DEG);
}

/* an n x n table of lobe c over [-R, R]^2: texel centres (i + 1/2) 2R/n - R, the
 * outer ring 0, round(255 f_c) - written with atan, where the header uses
 * 1/sqrt(1 + r^2) */
static void ind_table(double c, int n, double R, unsigned char *out)
{
    int i, j;
    for (j = 0; j < n; j++)
        for (i = 0; i < n; i++) {
            double u = ((double) i + 0.5) * (2.0 * R / n) - R;
            double v = ((double) j + 0.5) * (2.0 * R / n) - R;
            double th = atan(sqrt(u * u + v * v)) / DEG;
            double t = floor(255.0 * ind_fc(th, c) + 0.5);
            if (i == 0 || j == 0 || i == n - 1 || j == n - 1)
                t = 0.0;
            out[j * n + i] = (unsigned char) (t < 0.0 ? 0.0 : t > 255.0 ? 255.0 : t);
        }
}

static unsigned fnv1a(const unsigned char *b, int len)
{
    unsigned h = 0x811c9dc5u;
    int i;
    for (i = 0; i < len; i++) {
        h ^= b[i];
        h *= 0x01000193u;
    }
    return h;
}

/* a clamped bilinear read at texel position (x, y) - texel i's centre at x = i -
 * in table units (0..255, fractional): nvspec_model.bilinear */
static double bilin(const unsigned char *tab, int n, double x, double y)
{
    double fx, fy, x0f = floor(x), y0f = floor(y);
    int x0, y0, x1, y1;
    fx = x - x0f;
    fy = y - y0f;
    x0 = (int) x0f;
    y0 = (int) y0f;
    x1 = x0 + 1;
    y1 = y0 + 1;
    x0 = x0 < 0 ? 0 : x0 > n - 1 ? n - 1 : x0;
    y0 = y0 < 0 ? 0 : y0 > n - 1 ? n - 1 : y0;
    x1 = x1 < 0 ? 0 : x1 > n - 1 ? n - 1 : x1;
    y1 = y1 < 0 ? 0 : y1 > n - 1 ? n - 1 : y1;
    return tab[y0 * n + x0] * (1 - fx) * (1 - fy) + tab[y0 * n + x1] * fx * (1 - fy)
         + tab[y1 * n + x0] * (1 - fx) * fy + tab[y1 * n + x1] * fx * fy;
}

/* the TMU's read of the table at (s, t, q) - table units, s/q and t/q in [0, 1]
 * across the table. tclampw: q < 0 forces S = T = 0, the corner (Glide sets
 * SST_TCLAMPW with every texture source). half: GL's texel centres (texel i's
 * centre at s/q = (i + 1/2) / n); 0 for the other convention */
static double tmu_read(const unsigned char *tab, int n, const float c[4], int wclamp,
                       double half)
{
    double s, t, q = c[3];
    if (q <= 0.0) {
        if (wclamp)
            return bilin(tab, n, 0.0 * n - half, 0.0 * n - half);
        if (q == 0.0)
            return 0.0;
    }
    s = c[0] / q;
    t = c[1] / q;
    return bilin(tab, n, s * n - half, t * n - half);
}

/* ---- the r04 section 4.1 integer model (test_icd_nv10_hw.c's, written out again) ---- */

#define POISON (-100000)
static int model_bad;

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

/* the primary colour of every case: neither white nor opaque - a program that
 * reads it where P4 does not is seen */
static const int PRI_B[4] = { 37, 201, 90, 77 };

/* the source alpha a one-texture program writes for a texel byte (the lobe's
 * alpha; ALPHA_8's colour channels are set to the same byte - unread) */
static int prog_alpha(const struct fxnvh_prog *p, int texel)
{
    static const int zero4[4] = { 0, 0, 0, 0 };
    int tex[4], up[4], dn[4], s[32], ch;
    tex[0] = tex[1] = tex[2] = tex[3] = texel;
    for (ch = 0; ch < 4; ch++) {
        tmu_src(s, tex, zero4, zero4, PRI_B, ch);
        up[ch] = r04_unit(ch < 3 ? &p->up_c : &p->up_a, s);
    }
    if (p->two)
        for (ch = 0; ch < 4; ch++) {
            tmu_src(s, zero4, up, zero4, PRI_B, ch);
            dn[ch] = r04_unit(ch < 3 ? &p->dn_c : &p->dn_a, s);
        }
    else
        memcpy(dn, up, sizeof(dn));
    fbi_src(s, dn, PRI_B, 3);
    return r04_unit(&p->fbi_a, s);
}

/* the blend DST_ALPHA, SRC_ALPHA on alpha, as the r04 model multiplies: x (y + 1) >> 8 */
static int blend_int(int a_src, int a_dst)
{
    int r = ((a_src * (a_dst + 1)) >> 8) + ((a_dst * (a_src + 1)) >> 8);
    return r > 255 ? 255 : r;
}

/* ---- DOOM 3's P4 for nvref (the S1 probe's prog_P4, test_nvref.c's PASS_P4) --------- */

static int ref_bad;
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

static void gl_P4(nvr_state *s)
{
    nvr_init(s);
    if (nvr_parameteri(s, NUMGC, 2))
        ref_bad = 1;
    r_in(s, C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB);
    r_in(s, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    r_out(s, C0STAGE, RGB, PRI, DISC, DISC, X2, BNH, 1, 0, 0);
    r_out(s, C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0);
    r_out(s, C1STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 0, 0, 0);
    r_in(s, C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE);
    r_in(s, C1STAGE, ALPHA, VAR_B, PRI, UI, BLUE);
    r_out(s, C1STAGE, ALPHA, PRI, DISC, DISC, X2, BNH, 0, 0, 0);
    r_fin(s, VAR_D, PRI, UI, RGB);
    r_fin(s, VAR_A, ZERO, UI, RGB);
    r_fin(s, VAR_B, ZERO, UI, RGB);
    r_fin(s, VAR_C, ZERO, UI, RGB);
    r_fin(s, VAR_G, PRI, UI, ALPHA);
}

/* F for a flat normal map and direction h (any length, Hz may be <= 0): TEXTURE0
 * the exact +Z normal, TEXTURE1 the exact normalised h (an ideal cube) */
static float gl_F(const nvr_state *s, const double h[3])
{
    nvr_frag f;
    float out[4];
    double l = sqrt(h[0] * h[0] + h[1] * h[1] + h[2] * h[2]);
    int c;
    memset(&f, 0, sizeof(f));
    f.tex_enabled[0] = f.tex_enabled[1] = 1;
    f.tex[0][0] = 0.5f; f.tex[0][1] = 0.5f; f.tex[0][2] = 1.0f; f.tex[0][3] = 1.0f;
    for (c = 0; c < 3; c++)
        f.tex[1][c] = (float) (0.5 * h[c] / l + 0.5);
    f.tex[1][3] = 1.0f;
    for (c = 0; c < 4; c++)
        f.primary[c] = (float) PRI_B[c] / 255.0f;
    if (nvr_eval(s, &f, out) != 0)
        ref_bad = 1;
    return out[3];
}

/* ---- the tests ------------------------------------------------------------------------ */

TEST(header_under_test)
{
    printf("    header: %s\n", FXNVS_FROM);
    CHECK_EQ_I(FXNVS_ST_NV_SPEC, 10);
    CHECK_EQ_I(FXNVS_ST_NV_SPEC, FXNVH_ST_NV_COLOR + 1);   /* fxdrv.h FXD3S_NV_SPEC, after S3's */
    CHECK_EQ_I(FXNVS_NLOBES, 4);
    CHECK_EQ_I(FXNVS_NFB, 3);
    CHECK(FXNVS_FB_NOTNORM != FXNVS_FB_SIZE && FXNVS_FB_SIZE != FXNVS_FB_NOTABLE
          && FXNVS_FB_NOTABLE < FXNVS_NFB, "fallback reasons");
    CHECK(fabs(FXNVS_F_CUT - 31.4) < 1e-12, "the cut");
}

/* the lobes' sizes and half-widths (design 3.5): 64 x 64 for 31.4 and 45 degrees,
 * 128 x 128 for 60 and 75; R_c = tan(min(c + 3, 80)) */
TEST(the_lobes_and_their_sizes)
{
    static const double c[4] = { 31.4, 45.0, 60.0, 75.0 };
    static const int n[4] = { 64, 64, 128, 128 };
    static const double R[4] = { 0.68471, 1.11061, 1.96261, 4.70463 };   /* the design's */
    int i;
    for (i = 0; i < 4; i++) {
        CHECK(fabs(fxnvs_lobe_deg(i) - c[i]) < 1e-12, "the lobe's cut-off");
        CHECK_EQ_I(fxnvs_lobe_size(i), n[i]);
        CHECK(fabs(fxnvs_R(i) - R[i]) < 1e-5, "R_c");
        CHECK(fabs(fxnvs_R(i) - ind_R(c[i])) < 1e-12, "R_c, again");
        CHECK(fabs((double) fxnvs_k(i) - 1.0 / (2.0 * R[i])) < 1e-5, "k = 1 / (2 R)");
    }
    CHECK(fxnvs_lobe_deg(FXNVS_LOBE_FLAT) == 31.4, "the flat mode reads the 31.4-degree lobe");
    /* old: the design's first draft, one 31.4-degree table with R = 0.64; and the 75-degree
     * lobe at 64 or 32 (t_bilinear_error measures what those cost) */
    CHECK(fabs(fxnvs_R(0) - 0.64) > 0.04, "not the first draft's R");
    CHECK(fxnvs_lobe_size(3) != 64 && fxnvs_lobe_size(3) != 32, "75 degrees at 128");
    /* R covers the lobe (c + 3 degrees, up to 80) */
    for (i = 0; i < 4; i++)
        CHECK(atan(fxnvs_R(i)) / DEG >= c[i] + 2.999, "R past the cut-off");
}

/* the table values: centre 255, the 20-degree ring, the zero ring and the corners,
 * the whole table equal to the formula written again here and to nvspec_model's */
TEST(the_tables)
{
    /* nvspec_model.lobe_table(c, n): sum, FNV-1a of the bytes, texels > 0 */
    static const unsigned long sum_o[4] = { 281644ul, 259832ul, 811644ul, 412780ul };
    static const unsigned fnv_o[4] = { 0x50324d99u, 0x3d29e10du, 0x68f612c1u, 0x6cdbc3f1u };
    static const int lit_o[4] = { 2536, 2600, 9968, 8000 };
    static unsigned char tab[128 * 128], ind[128 * 128], draft[64 * 64];
    int lobe, i, j;
    for (lobe = 0; lobe < 4; lobe++) {
        const int n = fxnvs_lobe_size(lobe);
        const double R = fxnvs_R(lobe), c = fxnvs_lobe_deg(lobe);
        unsigned long sum = 0;
        int lit = 0, diff = 0, ringbad = 0, ring20 = 0, ring20bad = 0;
        memset(tab, 0xAA, sizeof(tab));
        fxnvs_table(lobe, tab);
        ind_table(c, n, R, ind);
        for (i = 0; i < n * n; i++) {
            sum += tab[i];
            lit += tab[i] > 0;
            if (tab[i] != ind[i]) {
                /* a .5 boundary may round either way between two formulas */
                int jj = i / n, ii = i % n;
                double u = (ii + 0.5) * (2.0 * R / n) - R, v = (jj + 0.5) * (2.0 * R / n) - R;
                double x = 255.0 * ind_fc(atan(sqrt(u * u + v * v)) / DEG, c);
                if (fabs(x - floor(x) - 0.5) > 1e-6 || abs(tab[i] - ind[i]) > 1)
                    diff++;
            }
        }
        CHECK_EQ_I(diff, 0);
        CHECK_EQ_U(sum, sum_o[lobe]);
        CHECK_EQ_U(fnv1a(tab, n * n), fnv_o[lobe]);
        CHECK_EQ_I(lit, lit_o[lobe]);
        /* centre: the four texels around (0, 0) */
        CHECK_EQ_I(tab[(n / 2 - 1) * n + n / 2 - 1], 255);
        CHECK_EQ_I(tab[(n / 2 - 1) * n + n / 2], 255);
        CHECK_EQ_I(tab[(n / 2) * n + n / 2 - 1], 255);
        CHECK_EQ_I(tab[(n / 2) * n + n / 2], 255);
        /* the zero ring and the corners */
        for (i = 0; i < n; i++)
            ringbad += tab[i] + tab[(n - 1) * n + i] + tab[i * n] + tab[i * n + n - 1];
        CHECK_EQ_I(ringbad, 0);
        CHECK_EQ_I(tab[0] + tab[n - 1] + tab[(n - 1) * n] + tab[n * n - 1], 0);
        /* the 20-degree ring of the lobe's own curve (20 x c / 31.4 degrees out): the
         * design's f(cos 20) = 0.547, 139.4 of 255, within the ring's 0.3 degrees */
        for (j = 1; j < n - 1; j++)
            for (i = 1; i < n - 1; i++) {
                double u = (i + 0.5) * (2.0 * R / n) - R, v = (j + 0.5) * (2.0 * R / n) - R;
                double th = atan(sqrt(u * u + v * v)) / DEG * 31.4 / c;
                if (fabs(th - 20.0) < 0.3) {
                    ring20++;
                    if (abs((int) tab[j * n + i] - 139) > 3)
                        ring20bad++;
                }
            }
        CHECK(ring20 >= 4, "texels on the 20-degree ring");
        CHECK_EQ_I(ring20bad, 0);
        /* past the cut-off: 0 */
        {
            int past = 0;
            for (j = 0; j < n; j++)
                for (i = 0; i < n; i++) {
                    double u = (i + 0.5) * (2.0 * R / n) - R, v = (j + 0.5) * (2.0 * R / n) - R;
                    if (atan(sqrt(u * u + v * v)) / DEG >= c && tab[j * n + i])
                        past++;
                }
            CHECK_EQ_I(past, 0);
        }
    }
    CHECK(fabs(255.0 * fxnvs_f(cos(20.0 * DEG)) - 139.392) < 0.01, "f(cos 20) = 0.5466");
    CHECK(fabs(fxnvs_f(cos(21.1 * DEG)) - 0.4996) < 0.001, "21.1 degrees: one half");
    CHECK(fxnvs_f(cos(31.4 * DEG)) == 0.0 && fxnvs_f(1.0) == 1.0, "0 at the cut, 1 at 0");
    /* old: the first draft's table (R = 0.64) is another table, and S1's rule had none */
    ind_table(31.4, 64, 0.64, draft);
    fxnvs_table(0, tab);
    CHECK(memcmp(draft, tab, 64 * 64) != 0, "not the first draft's");
    CHECK(fnv1a(draft, 64 * 64) == 0x86503029u, "the first draft, as nvspec_model makes it");
}

/* each lobe's bilinear error (design 3.5) on nvspec_model's dense grid: max over the
 * table, and where F > 0.1 - within the design's bounds; the bounds of the sizes it
 * rejected are what the design says they are */
static void dense_error(double c, int n, double R, const unsigned char *tab, double *mx,
                        double *lit)
{
    const int sub = 16, m = n * sub + 1;
    int a, b;
    *mx = *lit = 0.0;
    for (b = 0; b < m; b++) {
        const double v = -R + 2.0 * R * b / (m - 1);
        for (a = 0; a < m; a++) {
            const double u = -R + 2.0 * R * a / (m - 1);
            const double want = 255.0 * ind_fc(atan(sqrt(u * u + v * v)) / DEG, c);
            const double got = bilin(tab, n, (u + R) / (2.0 * R) * n - 0.5,
                                     (v + R) / (2.0 * R) * n - 0.5);
            const double e = fabs(got - want);
            if (e > *mx)
                *mx = e;
            if (want > 25.5 && e > *lit)
                *lit = e;
        }
    }
}

TEST(t_bilinear_error)
{
    static unsigned char tab[128 * 128], alt[128 * 128];
    double mx, lit;
    int lobe;
    for (lobe = 0; lobe < 4; lobe++) {
        fxnvs_table(lobe, tab);
        dense_error(fxnvs_lobe_deg(lobe), fxnvs_lobe_size(lobe), fxnvs_R(lobe), tab, &mx, &lit);
        printf("    lobe %.1f at %d: max %.4f LSB (design %.2f), F > 0.1 %.4f (design %.2f)\n",
               fxnvs_lobe_deg(lobe), fxnvs_lobe_size(lobe), mx, BOUND_MAX[lobe], lit,
               BOUND_LIT[lobe]);
        CHECK(mx <= BOUND_MAX[lobe] + 0.1, "the lobe's bound");
        CHECK(lit <= BOUND_LIT[lobe] + 0.05, "the lobe's bound where F > 0.1");
        CHECK(mx > 0.3, "a bilinear error is measured");
        if (lobe == 0)
            CHECK(mx <= LOBE0_DENSE && mx > 2.9, "the 31.4-degree table's dense maximum");
    }
    /* old: the sizes the design rejected - 75 degrees at 64 errs 2 LSB at its peak, at 32 up
     * to 7; and the first draft (31.4 degrees, R = 0.64) */
    ind_table(75.0, 64, ind_R(75.0), alt);
    dense_error(75.0, 64, ind_R(75.0), alt, &mx, &lit);
    printf("    75 at 64: max %.4f, F > 0.1 %.4f\n", mx, lit);
    CHECK(mx >= 1.9 && lit >= 1.9, "75 degrees at 64: 2 LSB");
    ind_table(75.0, 32, ind_R(75.0), alt);
    dense_error(75.0, 32, ind_R(75.0), alt, &mx, &lit);
    printf("    75 at 32: max %.4f\n", mx);
    CHECK(mx >= 6.0, "75 degrees at 32: up to 7 LSB");
    ind_table(31.4, 64, 0.64, alt);
    dense_error(31.4, 64, 0.64, alt, &mx, &lit);
    printf("    first draft (31.4, R 0.64): max %.4f, F > 0.1 %.4f\n", mx, lit);
    CHECK(mx > 2.5 && mx < 3.0 && lit > 0.45 && lit < 0.65, "the first draft's errors");
}

/* the coordinates (design 3.5): s, t, q from H, linear in H, so s/q and t/q are the
 * table position of (Hx/Hz, Hy/Hz) for any length of H; Hz <= 0 reads the zero
 * corner through tclampw */
TEST(t_coordinates)
{
    static unsigned char tab[64 * 64];
    const float k = fxnvs_k(0);
    const double R = fxnvs_R(0);
    float c[4], c2[4];
    int i, bad = 0, badq = 0;
    fxnvs_table(0, tab);
    {
        const float h[3] = { 0.0f, 0.0f, 1.0f };
        fxnvs_coord(h, k, c);
        CHECK(c[0] == 0.5f && c[1] == 0.5f && c[2] == 0.0f && c[3] == 1.0f, "+Z: the centre");
    }
    {
        const float h[3] = { (float) tan(20.0 * DEG), 0.0f, 1.0f };
        double s, val;
        fxnvs_coord(h, k, c);
        s = c[0] / c[3];
        CHECK(fabs(s - (0.5 + tan(20.0 * DEG) / (2.0 * R))) < 1e-6, "s/q at 20 degrees");
        CHECK(fabs(c[1] / c[3] - 0.5) < 1e-7, "t/q at 20 degrees in x");
        val = tmu_read(tab, 64, c, 1, 0.5);
        CHECK(fabs(val - 139.39) < LOBE0_DENSE, "the table at 20 degrees");
    }
    /* linear in H: coord(l H) = l coord(H) - the projective position is H's direction */
    for (i = 0; i < 200; i++) {
        const double th = (i % 40) * 1.1 * DEG, ph = i * 0.731;
        const float l = 0.2f + 0.37f * (float) (i % 7);
        float h[3], h2[3];
        h[0] = (float) (sin(th) * cos(ph));
        h[1] = (float) (sin(th) * sin(ph));
        h[2] = (float) cos(th);
        h2[0] = l * h[0]; h2[1] = l * h[1]; h2[2] = l * h[2];
        fxnvs_coord(h, k, c);
        fxnvs_coord(h2, k, c2);
        if (fabs(c[0] / c[3] - c2[0] / c2[3]) > 2e-6 || fabs(c[1] / c[3] - c2[1] / c2[3]) > 2e-6)
            bad++;
        if (c[2] != 0.0f || c[3] != h[2])
            badq++;
    }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(badq, 0);
    /* Hz <= 0: q <= 0. tclampw reads the corner, 0; a read that ignored it (old, buggy)
     * would see the point mirrored through the centre - the lit middle of the table */
    {
        const float h[3] = { 0.1f, -0.05f, -1.0f };
        fxnvs_coord(h, k, c);
        CHECK(c[3] < 0.0f, "q < 0 below the horizon");
        CHECK(tmu_read(tab, 64, c, 1, 0.5) == 0.0, "the W clamp: the zero corner");
        CHECK(tmu_read(tab, 64, c, 0, 0.5) >= 200.0, "old: no W clamp reads the lit centre");
    }
    {   /* Hz just above 0: s/q far outside the table - the clamp reads the zero ring */
        const float h[3] = { 0.7f, 0.7f, 0.001f };
        fxnvs_coord(h, k, c);
        CHECK(tmu_read(tab, 64, c, 1, 0.5) == 0.0, "near the horizon: the ring");
    }
    /* the fallback: the zero corner at every vertex, source alpha 0 (S1's rule's value);
     * old (buggy): unit 1's own coordinates left in place would read the lobe */
    fxnvs_coord_zero(c);
    CHECK(c[0] == 0.0f && c[1] == 0.0f && c[2] == 0.0f && c[3] == 1.0f, "the zero corner");
    CHECK(tmu_read(tab, 64, c, 1, 0.5) == 0.0 && tmu_read(tab, 64, c, 1, 0.0) == 0.0,
          "the corner reads 0 in either convention");
    {   /* unit 1's H as the cube reads it, 74 degrees from +Z: F = 0 - but as the lobe's
         * coordinates it is the table's lit middle */
        const float h[4] = { 0.5f, 0.5f, 0.2f, 1.0f };
        fxnvs_coord(h, k, c);
        CHECK(tmu_read(tab, 64, c, 1, 0.5) == 0.0, "74 degrees: 0");
        CHECK(tmu_read(tab, 64, h, 1, 0.5) > 200.0, "old: H itself as the coordinates");
    }
}

/* P4's state, units, program and names: the flat mode's own; everything else as S3 */
TEST(t_state_units_program)
{
    static const int kinds[] = { FXNVM_UNKNOWN, FXNVM_FALLOFF, FXNVM_BUMP_L, FXNVM_SPEC,
                                 FXNVM_AMB, FXNVM_COLOR };
    struct fxnvh_in in;
    struct fxnvh_prog p, q;
    unsigned int w, w2;
    int k, f, other = 0, spec = 0;
    memset(&in, 0, sizeof(in));
    in.kind = FXNVM_SPEC;
    in.why = FXNVM_WHY_S2;
    in.cmbext = 1;
    in.two_tmus = 1;
    in.d3mode = FXNVH_D3_VERTEX;
    w = 99;
    CHECK_EQ_I(fxnvs_state(&in, FXNVS_P4_FLAT, &w), FXNVS_ST_NV_SPEC);
    CHECK_EQ_U(w, 0);
    /* old: S1's rule - the zero setup, source alpha 0 (and the other modes keep it) */
    CHECK_EQ_I(fxnvh_state(&in, &w), FXNVH_ST_NV_ZERO);
    CHECK_EQ_I(fxnvs_state(&in, FXNVS_P4_ZERO, &w), FXNVH_ST_NV_ZERO);
    /* a P4 writing R, G or B: dropped, as before, in either mode */
    in.rgb = 1;
    CHECK_EQ_I(fxnvs_state(&in, FXNVS_P4_FLAT, &w), FXNVH_ST_SKIP);
    CHECK_EQ_U(w, FXNVH_WHY_UNKNOWN);
    in.rgb = 0;
    /* no combine extension, or units that do not fit: S1's rule */
    in.cmbext = 0;
    CHECK_EQ_I(fxnvs_state(&in, FXNVS_P4_FLAT, &w), FXNVH_ST_NV_ZERO);
    in.cmbext = 1;
    in.why = FXNVM_WHY_UNIT1;
    CHECK_EQ_I(fxnvs_state(&in, FXNVS_P4_FLAT, &w), FXNVH_ST_NV_ZERO);
    /* every other kind and flag: fxnvh_state's answer, in either mode */
    for (k = 0; k < 6; k++)
        for (f = 0; f < 64; f++) {
            int s1, s2;
            in.kind = kinds[k];
            in.why = (f & 1) ? FXNVM_WHY_S2 : FXNVM_WHY_FORM;
            in.cmbext = (f >> 1) & 1;
            in.u0_pal = (f >> 2) & 1;
            in.rgb = (f >> 3) & 1;
            in.d3mode = (f >> 4) & 3;
            s1 = fxnvh_state(&in, &w);
            s2 = fxnvs_state(&in, FXNVS_P4_FLAT, &w2);
            if (in.kind == FXNVM_SPEC && in.cmbext && in.why == FXNVM_WHY_S2 && !in.rgb)
                spec += s2 == FXNVS_ST_NV_SPEC && s1 == FXNVH_ST_NV_ZERO;
            else
                other += s1 != s2 || w != w2 || s2 != fxnvs_state(&in, FXNVS_P4_ZERO, &w2);
        }
    CHECK_EQ_I(other, 0);
    CHECK_EQ_I(spec, 4 * 2);        /* u0_pal x d3mode: P4 reads neither */
    /* the units: unit 1's coordinates alone (old: S1's zero setup carries none) */
    CHECK_EQ_U(fxnvs_emit_units(FXNVS_ST_NV_SPEC, 3u), 2u);
    CHECK_EQ_U(fxnvs_emit_units(FXNVS_ST_NV_SPEC, 1u), 0u);
    CHECK_EQ_U(fxnvh_emit_units(FXNVH_ST_NV_ZERO, 3u), 0u);
    for (k = FXNVH_ST_NV_ZERO; k <= FXNVH_ST_NV_COLOR; k++)
        CHECK_EQ_U(fxnvs_emit_units(k, 3u), fxnvh_emit_units(k, 3u));
    /* an NV state, named */
    CHECK(fxnvs_is_nv(FXNVS_ST_NV_SPEC) && !fxnvh_is_nv(FXNVS_ST_NV_SPEC), "P4's is NV (S3: none)");
    CHECK(strcmp(fxnvs_state_name(FXNVS_ST_NV_SPEC), "p4") == 0, "named p4");
    CHECK(strcmp(fxnvs_state_name(FXNVH_ST_NV_FALLOFF), fxnvh_state_name(FXNVH_ST_NV_FALLOFF)) == 0,
          "the others keep S3's names");
    /* the program: one TMU passes the lobe's alpha, the frame buffer takes the texture alpha */
    CHECK(fxnvs_program(FXNVS_ST_NV_SPEC, FXNVM_V_NONE, 0, &p), "P4 has a program");
    CHECK_EQ_I(p.two, 0);
    CHECK_EQ_I(p.konst, FXNVH_K_NONE);
    model_bad = 0;
    for (k = 0; k < 256; k++)
        if (prog_alpha(&p, k) != k)
            other++;
    CHECK_EQ_I(other, 0);
    CHECK_EQ_I(model_bad, 0);
    /* the other states' programs are S3's */
    for (k = FXNVH_ST_NV_FALLOFF; k <= FXNVH_ST_NV_COLOR; k++) {
        int a = fxnvs_program(k, FXNVM_V_MODULATE, 0, &p), b = fxnvh_program(k, FXNVM_V_MODULATE, 0, &q);
        CHECK(a == b && (!a || memcmp(&p, &q, sizeof(p)) == 0), "S3's program");
    }
    for (k = 0; k < FXNVS_NFB; k++)
        CHECK(strcmp(fxnvs_fb_name(k), "?") != 0, "a fallback is named");
}

/* the whole pass against nvref: the lobe read at fxnvs_coord's position through P4's
 * program and the blend, for a flat normal map - within the bound plus 2 LSB */
TEST(t_end_to_end_against_nvref)
{
    static const int dst[] = { 0, 1, 2, 31, 63, 64, 127, 128, 200, 254, 255 };
    static const double lens[] = { 0.3, 1.0, 1.7 };
    static unsigned char tab[64 * 64];
    const float k = fxnvs_k(0);
    const double B = LOBE0_DENSE;
    nvr_state s;
    struct fxnvh_prog p;
    double worst_a = 0, worst_d = 0, old_d = 0, shift_a = 0, f_vs = 0;
    int i, j, l, di, n = 0, bad = 0, lit = 0;
    fxnvs_table(0, tab);
    fxnvs_program(FXNVS_ST_NV_SPEC, FXNVM_V_NONE, 0, &p);
    ref_bad = model_bad = 0;
    gl_P4(&s);
    for (i = 0; i <= 200; i++) {                 /* 0 to 100 degrees in half steps, and below */
        const double th = (i <= 180 ? i * 0.5 : 90.0 + (i - 180) * 4.5) * DEG;
        for (j = 0; j < 8; j++) {
            const double ph = j * 0.81 + 0.17;
            for (l = 0; l < 3; l++) {
                double h[3];
                float hf[3], c[4];
                float F;
                int texel, a_s;
                h[0] = lens[l] * sin(th) * cos(ph);
                h[1] = lens[l] * sin(th) * sin(ph);
                h[2] = lens[l] * cos(th);
                hf[0] = (float) h[0]; hf[1] = (float) h[1]; hf[2] = (float) h[2];
                fxnvs_coord(hf, k, c);
                texel = (int) floor(tmu_read(tab, 64, c, 1, 0.5) + 0.5);
                a_s = prog_alpha(&p, texel);
                F = gl_F(&s, h);
                if (fabs(F - fxnvs_f(cos(th))) > f_vs)
                    f_vs = fabs(F - fxnvs_f(cos(th)));
                lit += F > 0.1f;
                if (fabs(a_s - 255.0 * F) > worst_a)
                    worst_a = fabs(a_s - 255.0 * F);
                {   /* the other texel-centre convention (unproven which the TMU has) */
                    int t2 = (int) floor(tmu_read(tab, 64, c, 1, 0.0) + 0.5);
                    if (fabs(prog_alpha(&p, t2) - 255.0 * F) > shift_a)
                        shift_a = fabs(prog_alpha(&p, t2) - 255.0 * F);
                }
                for (di = 0; di < (int) (sizeof(dst) / sizeof(dst[0])); di++) {
                    const int d = dst[di];
                    const int A = blend_int(a_s, d);
                    double Agl = 2.0 * F * d / 255.0;
                    double e, tol;
                    if (Agl > 1.0)
                        Agl = 1.0;
                    e = fabs(A - 255.0 * Agl);
                    tol = (2.0 * d / 255.0) * (B + 2.0) + 2.0;
                    n++;
                    if (e > tol)
                        bad++;
                    if (e > worst_d)
                        worst_d = e;
                    /* old: S1's rule, source alpha 0 - the pass zeroes the destination */
                    if (fabs(blend_int(0, d) - 255.0 * Agl) > old_d)
                        old_d = fabs(blend_int(0, d) - 255.0 * Agl);
                }
            }
        }
    }
    printf("    %d evaluations (%d lit): source alpha max %.3f LSB (bound %.2f + 2), "
           "destination max %.3f; S1's rule %.1f; the other texel centre %.3f\n",
           n, lit, worst_a, B, worst_d, old_d, shift_a);
    CHECK_EQ_I(ref_bad, 0);
    CHECK_EQ_I(model_bad, 0);
    CHECK(f_vs < 1e-5, "nvref's P4 is fxnvs_f (the design's f)");
    CHECK(lit > 1000, "lit samples");
    CHECK(worst_a <= B + 2.0, "source alpha within the bound + 2 LSB");
    CHECK_EQ_I(bad, 0);
    CHECK(old_d >= 250.0, "old: S1's rule is up to 255 LSB from GL");
    CHECK(shift_a > B + 2.0, "a half-texel shift is outside the bound: the convention matters");
}

/* the projective read is perspective-correct: interpolating s, t, q linearly (as the
 * TMU's s/w, t/w, q/w after the divide by w) gives the table position of the
 * perspective-correct H - the H whose F GL computes per pixel */
TEST(t_perspective_interpolation)
{
    const float k = fxnvs_k(0);
    int i, bad = 0;
    for (i = 0; i < 500; i++) {
        double ha[3], hb[3], wa, wb, b, hp[3];
        float fa[3], fb[3], ca[4], cb[4];
        double s, t, sw, tw, qw, ow;
        ha[0] = 0.4 * sin(i * 0.37); ha[1] = 0.3 * cos(i * 0.91); ha[2] = 1.0;
        hb[0] = -0.2 + 0.001 * i; hb[1] = 0.25 * sin(i * 1.7); hb[2] = 0.6 + 0.0013 * i;
        wa = 1.0 + 0.01 * (i % 50);
        wb = 3.0 + 0.02 * (i % 31);
        b = (i % 11) / 10.0;                        /* the screen-space weight of vertex a */
        fa[0] = (float) ha[0]; fa[1] = (float) ha[1]; fa[2] = (float) ha[2];
        fb[0] = (float) hb[0]; fb[1] = (float) hb[1]; fb[2] = (float) hb[2];
        fxnvs_coord(fa, k, ca);
        fxnvs_coord(fb, k, cb);
        /* the TMU: s/w, t/w, q/w linear in screen space */
        sw = b * ca[0] / wa + (1 - b) * cb[0] / wb;
        tw = b * ca[1] / wa + (1 - b) * cb[1] / wb;
        qw = b * ca[3] / wa + (1 - b) * cb[3] / wb;
        s = sw / qw;
        t = tw / qw;
        /* GL: H perspective-correct */
        ow = b / wa + (1 - b) / wb;
        hp[0] = (b * fa[0] / wa + (1 - b) * fb[0] / wb) / ow;
        hp[1] = (b * fa[1] / wa + (1 - b) * fb[1] / wb) / ow;
        hp[2] = (b * fa[2] / wa + (1 - b) * fb[2] / wb) / ow;
        if (fabs(s - (hp[0] / hp[2] * k + 0.5)) > 1e-5 || fabs(t - (hp[1] / hp[2] * k + 0.5)) > 1e-5)
            bad++;
    }
    CHECK_EQ_I(bad, 0);
}

MUNIT_MAIN("ICD 0.1.107-nv10 S4: P4 in the flat mode - the lobes, their coordinates, the pass (fxnvspec.h)", {
    RUN(header_under_test);
    RUN(the_lobes_and_their_sizes);
    RUN(the_tables);
    RUN(t_bilinear_error);
    RUN(t_coordinates);
    RUN(t_state_units_program);
    RUN(t_end_to_end_against_nvref);
    RUN(t_perspective_interpolation);
})
