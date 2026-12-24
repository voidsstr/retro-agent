/* test_icd_nv10_ratio.c
 *
 * Guards voodoo-cleanroom ICD 0.1.107-nv10s5, stage S5 (fork retro3dfx-gl,
 * branch retro3dfx-0108-nv10s5, on the S4 review's 6406e7a; clean-room lane,
 * 2026-12-23): P4, DOOM 3's specular exponent pass, in the ratio mode
 * (RETROGL_NV10=ratio) - src/mesa/drivers/glide/fxnvratio.h, pure C: H0 over
 * the index list, the spread pass over every referenced vertex, the lobe pick
 * with the x4 rule from 50.38 degrees, the 6-bit-aware G table, beta_max, the
 * effective-lobe classes, the F = 0 cull, the decision, and the P5 partner
 * skip. fxnvsetup.h applies it and fxnvdraw.c drives it (the GL calls, the
 * texture scan, the counters); that wiring runs under Wine
 * (voodoo-cleanroom/tools/nv10s5_wine.sh). Design:
 * voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, sections 3.5,
 * 4.4-4.6, 6.4, Appendix C and the S5 row of section 7.
 *
 * What it is checked against:
 *  - the oracle, voodoo-cleanroom/tools/nvspec_model.py (the design's host
 *    model, numpy): its 256 normals, its lobe pick, its palette entries for
 *    section 3.5's rule and Appendix C's own, and its effective curve for each
 *    class's tilt law - numbers computed once and written here (the data block
 *    below; evidence perf_1223/icdnv10s5/logs/model);
 *  - tests/native/nvref.h evaluating DOOM 3's P4 program (the cull: no culled
 *    draw may hold a used normal and an H that nvref lights);
 *  - the r04 section 4.1 integer model of the recorded program (written out
 *    again here, as test_icd_nv10_spec.c has it) and the game's doubling blend;
 *  - formulas written again here, independently of the header.
 *
 * Every test asserts the new value and the old one. The old values: S4 drew P4
 * in the ratio mode by S1's rule (source alpha 0 - fxnvr_p4_rule's old answer)
 * and in the flat mode with the true lobe for every map; the ARB path's
 * fxd3_mean_dir samples slots, not indices; the design's first text skipped
 * index 255 by number and took beta_max from one level; Appendix C's model
 * encodes G by truncation (s5_model_export's 'model' rule); a cull from the
 * 32 samples alone, or one that trusts a NaN, culls lit draws.
 *
 * The header under test is the TRUE SOURCE when this checkout's fork clone
 * (voodoo-cleanroom/build/retro3dfx-gl) carries fxnvratio.h, else the pinned
 * byte-identical copy fxnvratio_pin.h beside this file
 * (tests/python/test_icd_nv10_source.py keeps the pin equal to the fork's).
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>
#include <math.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvratio.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3pal.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnv10.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvmatch.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvhw.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvspec.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvratio.h"
#    define FXNVR_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxnvratio.h"
#  endif
#endif
#ifndef FXNVRATIO_H
#  include "fxdoom3_pin.h"
#  include "fxd3pal_pin.h"
#  include "fxnv10_pin.h"
#  include "fxnvmatch_pin.h"
#  include "fxnvhw_pin.h"
#  include "fxnvspec_pin.h"
#  include "fxnvratio_pin.h"
#  define FXNVR_FROM "pinned copy: tests/native/fxnvratio_pin.h (== the fork's S5 fxnvratio.h)"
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

/* ---- a seeded generator (xorshift64*), so every random case repeats exactly ------ */

static unsigned long long rng_s = 0x9E3779B97F4A7C15ull;
static void rng_seed(unsigned long long s) { rng_s = s ? s : 1ull; }
static unsigned long long rng_u64(void)
{
    rng_s ^= rng_s >> 12;
    rng_s ^= rng_s << 25;
    rng_s ^= rng_s >> 27;
    return rng_s * 0x2545F4914F6CDD1Dull;
}
static double rng_unit(void) { return (double) (rng_u64() >> 11) * (1.0 / 9007199254740992.0); }
static int rng_int(int n) { return (int) (rng_unit() * n); }

/* ---- the formulas again, independently -------------------------------------------- */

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

static const double LOBE_C[4] = { 31.4, 45.0, 60.0, 75.0 };

/* nvspec_model.half_threshold: the largest theta0 with f_c(theta0) >= 1/2 */
static double ind_half(double c)
{
    return acos((2.0 + sqrt(3.0)) / 4.0) / DEG * c / 31.4;
}

static double ang(const double *a, const double *b)
{
    double la = sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
    double lb = sqrt(b[0] * b[0] + b[1] * b[1] + b[2] * b[2]);
    double c = (a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) / (la * lb);
    return acos(c > 1.0 ? 1.0 : c < -1.0 ? -1.0 : c) / DEG;
}

/* a unit vector at theta (degrees from z) and azimuth phi (degrees) */
static void dir_at(double th, double ph, double *o)
{
    o[0] = sin(th * DEG) * cos(ph * DEG);
    o[1] = sin(th * DEG) * sin(ph * DEG);
    o[2] = cos(th * DEG);
}

/* h0 turned by d degrees towards azimuth phi (radians) about h0 (nvspec_model.turn) */
static void turn(const double *h0, double d, double phi, double *o)
{
    double a[3] = { 0.0, 1.0, 0.0 }, e1[3], e2[3], l;
    int i;
    if (fabs(h0[1]) >= 0.9) {
        a[0] = 1.0;
        a[1] = 0.0;
    }
    e1[0] = h0[1] * a[2] - h0[2] * a[1];
    e1[1] = h0[2] * a[0] - h0[0] * a[2];
    e1[2] = h0[0] * a[1] - h0[1] * a[0];
    l = sqrt(e1[0] * e1[0] + e1[1] * e1[1] + e1[2] * e1[2]);
    for (i = 0; i < 3; i++)
        e1[i] /= l;
    e2[0] = h0[1] * e1[2] - h0[2] * e1[1];
    e2[1] = h0[2] * e1[0] - h0[0] * e1[2];
    e2[2] = h0[0] * e1[1] - h0[1] * e1[0];
    for (i = 0; i < 3; i++)
        o[i] = cos(d * DEG) * h0[i] + sin(d * DEG) * (cos(phi) * e1[i] + sin(phi) * e2[i]);
}

/* a texel of a unit vector, as nvspec_model.texel: round(127.5 (v + 1)) */
static int texel_of(double v)
{
    double t = floor(127.5 * (v + 1.0) + 0.5);
    return t < 0.0 ? 0 : t > 255.0 ? 255 : (int) t;
}

/* a palette (0x00RRGGBB, fxd3pal.h's source table) from texels */
static void palette_of(const unsigned char (*t)[3], int n, unsigned int *pal)
{
    int i;
    for (i = 0; i < 256; i++)
        pal[i] = 0x808080u;
    for (i = 0; i < n; i++)
        pal[i] = ((unsigned int) t[i][0] << 16) | ((unsigned int) t[i][1] << 8) | t[i][2];
}

/* the board's read-back of a byte the 6666 table keeps the top six bits of */
static int board_read(unsigned int byte)
{
    int v6 = (int) ((byte >> 2) & 63u);
    return (v6 << 2) | (v6 >> 4);
}

/* section 3.5's encoding of G at shift s, written again: the top six bits round(63 G/s) */
static int enc_proposed(double G, int s)
{
    double t = floor(63.0 * G / s + 0.5);
    int v6 = t < 0.0 ? 0 : t > 63.0 ? 63 : (int) t;
    return v6 << 2;
}

/* Appendix C's own encoding (nvspec_model 'model'): G/s rounded to 8 bits, truncated to 6 */
static int enc_model(double G, int s)
{
    double t = floor(255.0 * G / s + 0.5);
    int v8 = t < 0.0 ? 0 : t > 255.0 ? 255 : (int) t;
    return (v8 >> 2) << 2;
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

/* the TMU's read of an n x n table at (s, t, q), GL's texel centres; q <= 0 reads
 * the corner (the W clamp, SST_TCLAMPW) */
static double tmu_read(const unsigned char *tab, int n, const float c[4])
{
    double s, t, q = c[3];
    if (q <= 0.0)
        return bilin(tab, n, -0.5, -0.5);
    s = c[0] / q;
    t = c[1] / q;
    return bilin(tab, n, s * n - 0.5, t * n - 0.5);
}

/* the same read the way nvspec_model.sample_dir makes it, from the direction itself:
 * the table position (Hx/Hz, Hy/Hz) over [-R, R]^2; 0 where Hz <= 0 */
static double model_read(const unsigned char *tab, int n, double R, const double *H)
{
    double u, v;
    if (!(H[2] > 0.0))
        return 0.0;
    u = H[0] / H[2];
    v = H[1] / H[2];
    return bilin(tab, n, (u + R) / (2.0 * R) * n - 0.5, (v + R) / (2.0 * R) * n - 0.5);
}

/* nvspec_model.make_table over [-R, R]^2 with fn(theta), the outer ring 0 */
static void model_table(double (*fn)(double, int), int arg, int n, double R, unsigned char *out)
{
    int i, j;
    for (j = 0; j < n; j++)
        for (i = 0; i < n; i++) {
            double u = ((double) i + 0.5) * (2.0 * R / n) - R;
            double v = ((double) j + 0.5) * (2.0 * R / n) - R;
            double th = atan(sqrt(u * u + v * v)) / DEG;
            double t = floor(255.0 * fn(th, arg) + 0.5);
            if (i == 0 || j == 0 || i == n - 1 || j == n - 1)
                t = 0.0;
            out[j * n + i] = (unsigned char) (t < 0.0 ? 0.0 : t > 255.0 ? 255.0 : t);
        }
}

static double fn_lobe(double th, int lobe) { return ind_fc(th, LOBE_C[lobe]); }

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

/* the primary colour of every case: neither white nor opaque */
static const int PRI_B[4] = { 37, 201, 90, 77 };

/* the source alpha a program writes: one TMU (tex1 = its texel), or two - the
 * upstream TMU's texel up_t (TMU1: the bump map's read-back palette entry, the
 * same in every channel) and the downstream's down_t (TMU0: the table's byte) */
static int prog_alpha2(const struct fxnvh_prog *p, int up_t, int down_t)
{
    static const int zero4[4] = { 0, 0, 0, 0 };
    int tu[4], td[4], up[4], dn[4], s[32], ch;
    tu[0] = tu[1] = tu[2] = tu[3] = up_t;
    td[0] = td[1] = td[2] = td[3] = down_t;
    for (ch = 0; ch < 4; ch++) {
        tmu_src(s, p->two ? tu : td, zero4, zero4, PRI_B, ch);
        up[ch] = r04_unit(ch < 3 ? &p->up_c : &p->up_a, s);
    }
    if (p->two)
        for (ch = 0; ch < 4; ch++) {
            tmu_src(s, td, up, zero4, PRI_B, ch);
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

/* ---- DOOM 3's P4 for nvref (test_icd_nv10_spec.c's gl_P4) ---------------------------- */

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

/* F as nvref computes DOOM 3's P4 for texel colours t0 (TEXTURE0: the bump map's
 * normal, 0..255 per channel, fractional for a filtered blend) and t1 (TEXTURE1: the
 * normalisation cube's texel for H) */
static float ref_F(const nvr_state *s, const double t0[3], const double t1[3])
{
    nvr_frag f;
    float out[4];
    int c;
    memset(&f, 0, sizeof(f));
    f.tex_enabled[0] = f.tex_enabled[1] = 1;
    for (c = 0; c < 3; c++) {
        f.tex[0][c] = (float) (t0[c] / 255.0);
        f.tex[1][c] = (float) (t1[c] / 255.0);
    }
    f.tex[0][3] = f.tex[1][3] = 1.0f;
    for (c = 0; c < 4; c++)
        f.primary[c] = (float) PRI_B[c] / 255.0f;
    if (nvr_eval(s, &f, out) != 0)
        ref_bad = 1;
    return out[3];
}

/* the normalisation cube's texel for H, as the ICD builds it (fxsetup.c FXCM_KIND_NORM:
 * 128 + 127 n, rounded), perturbed by up to +-j per channel (a bilinear blend of a
 * texel's neighbours reads within one step of it) */
static void cube_texel(const double *H, int j, double *t)
{
    double l = sqrt(H[0] * H[0] + H[1] * H[1] + H[2] * H[2]);
    int c;
    for (c = 0; c < 3; c++) {
        double v = floor(128.0 + 127.0 * H[c] / l + 0.5);
        if (j)
            v += (double) (rng_int(2 * j + 1) - j) * rng_unit();
        t[c] = v < 0.0 ? 0.0 : v > 255.0 ? 255.0 : v;
    }
}

/* DOOM 3's normalisation cube as the GeForce2 reads it (design 3.6): 32 x 32 texels a
 * face, 8 bits a channel, each texel the direction of its centre as 128 + 127 n - rounded
 * (enc 0, cube_texel's encoding and fxsetup.c fxcm_kind's expectation) or truncated (enc
 * 1), both kept - read GL's way (1.3, 3.8.6): the face of the largest component, (s, t) =
 * (sc / |ma| + 1) / 2 on it, GL_LINEAR at the texel centres, clamped to that face's edge
 * (CLAMP_TO_EDGE: no blend across faces). Near an edge the read is the edge texel's, whose
 * centre is half a texel inside - up to 0.45 degrees off H - besides the 8 bits'
 * rounding; cube_texel's continuous model has neither */
#define CUBE_N 32
static unsigned char cube_tx[2][6][CUBE_N][CUBE_N][3];
static int cube_made;

static void cube_face_dir(int f, double sc, double tc, double *v)
{
    switch (f) {
    case 0: v[0] = 1.0; v[1] = -tc; v[2] = -sc; break;     /* +x: sc = -rz, tc = -ry */
    case 1: v[0] = -1.0; v[1] = -tc; v[2] = sc; break;     /* -x: sc = rz, tc = -ry */
    case 2: v[0] = sc; v[1] = 1.0; v[2] = tc; break;       /* +y: sc = rx, tc = rz */
    case 3: v[0] = sc; v[1] = -1.0; v[2] = -tc; break;     /* -y: sc = rx, tc = -rz */
    case 4: v[0] = sc; v[1] = -tc; v[2] = 1.0; break;      /* +z: sc = rx, tc = -ry */
    default: v[0] = -sc; v[1] = -tc; v[2] = -1.0; break;   /* -z: sc = -rx, tc = -ry */
    }
}

static void cube_make(void)
{
    int e, f, i, j, c;
    if (cube_made)
        return;
    for (e = 0; e < 2; e++)
        for (f = 0; f < 6; f++)
            for (j = 0; j < CUBE_N; j++)
                for (i = 0; i < CUBE_N; i++) {
                    double v[3], l;
                    cube_face_dir(f, (i + 0.5) / CUBE_N * 2.0 - 1.0, (j + 0.5) / CUBE_N * 2.0 - 1.0, v);
                    l = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
                    for (c = 0; c < 3; c++)
                        cube_tx[e][f][j][i][c] =
                            (unsigned char) floor(128.0 + 127.0 * v[c] / l + (e ? 0.0 : 0.5));
                }
    cube_made = 1;
}

static int cube_clamp(int x) { return x < 0 ? 0 : x > CUBE_N - 1 ? CUBE_N - 1 : x; }

static void cube_read(int e, const double *d, double *t)
{
    const double ax = fabs(d[0]), ay = fabs(d[1]), az = fabs(d[2]);
    double sc, tc, ma, u, w, a, b;
    int f, i0, j0, i1, j1, c;
    cube_make();
    if (ax >= ay && ax >= az) {
        ma = ax;
        f = d[0] > 0.0 ? 0 : 1;
        sc = d[0] > 0.0 ? -d[2] : d[2];
        tc = -d[1];
    }
    else if (ay >= az) {
        ma = ay;
        f = d[1] > 0.0 ? 2 : 3;
        sc = d[0];
        tc = d[1] > 0.0 ? d[2] : -d[2];
    }
    else {
        ma = az;
        f = d[2] > 0.0 ? 4 : 5;
        sc = d[2] > 0.0 ? d[0] : -d[0];
        tc = -d[1];
    }
    u = (sc / ma + 1.0) * 0.5 * CUBE_N - 0.5;
    w = (tc / ma + 1.0) * 0.5 * CUBE_N - 0.5;
    i0 = (int) floor(u);
    j0 = (int) floor(w);
    a = u - i0;
    b = w - j0;
    i1 = cube_clamp(i0 + 1);
    j1 = cube_clamp(j0 + 1);
    i0 = cube_clamp(i0);
    j0 = cube_clamp(j0);
    for (c = 0; c < 3; c++)
        t[c] = (1 - a) * (1 - b) * cube_tx[e][f][j0][i0][c] + a * (1 - b) * cube_tx[e][f][j0][i1][c]
             + (1 - a) * b * cube_tx[e][f][j1][i0][c] + a * b * cube_tx[e][f][j1][i1][c];
}

/* ---- the oracle's numbers: voodoo-cleanroom/tools/nvspec_model.py through
 * vcr-kmd/evidence/perf_1223/icdnv10s5/logs/model/s5_model_export.py (numpy, run once;
 * s5_model_cdata.py wrote this block from its output, s5_model_export.txt) ---- */

/* make_normals(seed 1): the model's 256 normals as their 8-bit texels (r, g, b) */
static const unsigned char M_NORMALS[256][3] = {
    {106,176,244}, {156,131,252}, {175,35,201}, {157,139,251}, {142,137,254}, {192,112,236}, {128,91,250}, {107,160,249},
    {134,134,255}, {94,157,247}, {100,171,244}, {145,110,253}, {71,159,237}, {148,139,253}, {168,107,247}, {114,114,254},
    {164,160,245}, {154,150,250}, {86,137,248}, {194,171,228}, {91,88,243}, {91,95,245}, {207,144,226}, {152,62,234},
    {140,74,243}, {153,112,251}, {99,75,240}, {120,108,253}, {189,229,175}, {152,131,252}, {198,158,229}, {194,112,235},
    {110,104,252}, {191,106,236}, {121,137,254}, {129,69,241}, {178,150,242}, {134,139,254}, {118,180,243}, {41,99,217},
    {85,111,246}, {89,128,249}, {92,146,249}, {79,102,243}, {164,120,249}, {101,135,252}, {154,84,244}, {184,148,240},
    {93,158,246}, {59,100,232}, {113,114,253}, {127,158,251}, {113,138,254}, {136,125,255}, {103,95,248}, {86,103,246},
    {193,156,233}, {168,141,248}, {133,151,253}, {130,131,255}, {154,125,252}, {165,128,249}, {90,170,242}, {153,137,252},
    {98,92,247}, {156,136,252}, {198,160,229}, {220,178,199}, {125,149,253}, {88,107,247}, {145,78,244}, {125,147,254},
    {125,141,254}, {154,75,241}, {126,57,234}, {159,159,247}, {142,89,248}, {146,95,250}, {146,165,248}, {76,75,231},
    {140,164,249}, {130,185,242}, {113,128,254}, {53,117,230}, {101,131,252}, {70,112,240}, {134,156,252}, {131,110,254},
    {121,167,249}, {165,104,247}, {118,127,255}, {119,152,252}, {139,150,252}, {85,131,248}, {82,172,238}, {105,105,251},
    {74,128,243}, {195,144,234}, {148,92,248}, {148,134,253}, {169,48,218}, {157,57,230}, {164,108,248}, {102,85,245},
    {138,145,253}, {71,149,239}, {105,137,253}, {108,107,252}, {92,160,246}, {86,46,217}, {135,152,252}, {108,153,251},
    {109,122,254}, {100,141,251}, {146,145,252}, {158,121,251}, {109,80,244}, {168,57,226}, {102,159,249}, {198,102,230},
    {145,85,247}, {163,123,250}, {132,141,254}, {99,132,252}, {98,153,249}, {94,98,247}, {127,183,242}, {163,154,247},
    {49,139,227}, {83,74,235}, {84,167,241}, {225,120,210}, {79,160,241}, {110,181,242}, {143,92,249}, {77,138,244},
    {125,145,254}, {112,195,234}, {144,122,254}, {142,124,254}, {95,85,243}, {119,176,245}, {120,95,251}, {139,180,243},
    {99,187,237}, {107,122,253}, {67,171,231}, {96,170,244}, {170,121,247}, {154,176,242}, {88,93,244}, {203,146,229},
    {168,154,245}, {135,158,251}, {145,127,254}, {117,58,234}, {150,103,251}, {188,147,238}, {96,59,231}, {102,138,252},
    {79,155,242}, {119,94,250}, {112,168,247}, {62,122,237}, {126,151,253}, {73,171,234}, {94,120,250}, {152,165,247},
    {122,161,251}, {85,151,245}, {93,133,250}, {149,62,235}, {122,120,255}, {97,115,251}, {162,90,244}, {142,169,247},
    {179,167,237}, {100,149,250}, {149,153,251}, {65,104,236}, {121,124,255}, {152,154,250}, {117,81,246}, {83,111,246},
    {91,147,248}, {190,92,233}, {157,90,246}, {141,203,229}, {133,137,255}, {149,115,253}, {156,171,244}, {132,37,217},
    {117,152,252}, {113,145,253}, {101,118,252}, {177,102,242}, {176,128,245}, {159,178,240}, {118,77,244}, {67,175,229},
    {116,173,246}, {155,121,252}, {122,184,241}, {120,95,251}, {150,122,253}, {133,58,234}, {118,92,250}, {121,88,249},
    {142,89,248}, {123,159,251}, {114,114,254}, {138,96,251}, {186,78,230}, {158,107,250}, {148,113,252}, {185,168,234},
    {115,140,254}, {116,131,254}, {147,112,253}, {66,162,234}, {122,184,242}, {145,130,254}, {122,151,253}, {132,102,252},
    {181,134,243}, {161,184,237}, {100,196,232}, {87,119,248}, {96,165,245}, {162,96,246}, {137,161,250}, {86,110,247},
    {136,79,245}, {135,124,255}, {143,112,253}, {161,166,244}, {131,115,254}, {101,74,240}, {96,144,250}, {182,136,242},
    {145,159,250}, {127,107,253}, {193,166,230}, {112,164,249}, {126,164,250}, {127,117,255}, {96,166,245}, {186,163,235},
    {106,150,251}, {106,169,246}, {126,120,255}, {118,148,253}, {124,118,255}, {89,118,249}, {167,94,244}, {122,79,245},
};

/* per theta0: pick_lobe (lobe index, shift; -1 beyond 75 degrees), and the read-back
 * entries of encode_ratio(ratio_G(...), shift, rule): section 3.5's 'proposed' rule in
 * full, Appendix C's 'model' rule (G / s rounded to 8 bits, truncated to 6) as its sum and
 * FNV-1a */
struct m_pick { double th; int lobe, shift; unsigned char ep[256]; unsigned long em_sum;
                unsigned em_fnv; };
static const struct m_pick M_PICKS[] = {
    { 0.0, 0, 2, {
          48,105,0,97,121,0,89,81,130,69,48,113,4,113,69,121,52,89,73,0,40,52,0,0,40,97,20,113,0,105,0,0,
          105,0,121,28,32,121,40,0,60,81,81,40,81,105,48,20,60,0,113,97,121,130,73,60,0,73,113,130,105,81,32,105,
          69,105,0,0,113,69,48,121,121,28,0,69,73,89,73,0,81,32,121,0,105,20,105,121,81,69,130,105,105,73,8,97,
          40,0,73,113,0,0,73,52,113,16,113,105,60,0,105,97,121,97,105,97,48,0,81,0,69,89,121,105,81,69,32,69,
          0,0,28,0,28,32,81,48,121,0,121,121,40,52,97,40,4,113,0,48,69,32,48,0,52,97,121,0,97,8,0,105,
          32,89,69,4,113,0,89,69,97,52,89,0,130,97,48,69,4,89,97,0,130,89,60,60,73,0,60,0,130,113,48,0,
          105,113,105,32,52,20,48,0,60,105,28,97,113,0,89,81,73,97,121,97,0,89,105,0,121,121,113,0,32,121,113,105,
          40,4,0,73,52,60,89,69,52,130,113,48,121,20,89,32,89,113,0,81,89,130,52,0,97,60,130,113,130,81,48,52,
      }, 16684ul, 0x3a42d557u },
    { 10.0, 0, 2, {
          16,146,0,138,142,65,85,48,138,20,8,138,0,142,121,97,97,125,16,12,0,4,12,0,48,134,0,101,0,138,24,60,
          77,65,109,20,93,130,20,0,4,28,32,0,130,65,77,85,12,0,89,93,97,142,36,4,44,130,117,130,142,134,0,142,
          24,146,24,0,105,12,65,113,113,52,0,105,89,113,97,0,97,28,97,0,65,0,113,125,69,117,113,89,117,16,0,65,
          0,52,97,142,0,0,121,16,125,0,77,73,12,0,113,65,93,56,130,138,16,0,44,28,85,138,125,60,40,20,24,113,
          0,0,0,0,0,4,101,0,113,0,146,142,0,36,85,48,0,81,0,4,121,60,0,28,105,105,146,0,125,77,0,65,
          0,73,40,0,109,0,40,97,85,0,40,4,117,52,85,81,56,48,125,0,117,121,40,0,24,40,97,0,138,142,77,0,
          89,89,65,93,113,52,28,0,40,146,12,85,146,0,73,69,89,89,97,109,16,130,134,40,101,101,142,0,20,146,101,109,
          105,32,0,20,8,101,101,12,60,138,134,85,125,0,44,97,109,109,24,56,85,125,8,48,65,28,125,97,121,28,93,40,
      }, 16579ul, 0x8f3e16e2u },
    { 20.0, 0, 2, {
          0,223,0,215,182,182,73,0,158,0,0,182,0,199,215,60,170,186,0,93,0,0,125,0,44,195,0,73,0,203,121,182,
          24,178,89,0,195,146,0,0,0,0,0,0,223,0,109,199,0,0,44,77,56,166,0,0,150,227,130,138,211,227,0,207,
          0,223,121,0,93,0,73,105,105,77,0,170,105,150,125,0,109,0,56,0,0,0,121,130,32,199,85,56,142,0,0,0,
          0,170,134,199,0,0,207,0,150,0,16,16,0,0,125,4,40,0,174,219,0,0,0,134,109,231,134,0,0,0,0,190,
          0,0,0,20,0,0,121,0,105,0,190,182,0,0,52,40,0,20,0,0,223,89,0,146,186,113,195,0,178,190,0,0,
          0,36,0,0,97,0,0,138,56,0,0,0,105,0,146,97,138,0,174,0,101,178,0,0,0,138,150,0,154,203,121,0,
          48,44,0,190,227,85,0,0,0,219,0,52,207,0,32,32,105,60,60,125,85,207,182,125,65,69,190,0,0,195,81,109,
          223,60,0,0,0,170,109,0,48,162,174,142,130,0,0,215,146,101,113,0,65,125,0,142,0,0,121,65,113,0,170,0,
      }, 19885ul, 0x68370602u },
    { 25.0, 1, 2, {
          0,166,0,158,117,174,20,0,93,0,0,121,0,138,170,0,130,134,0,101,0,0,142,0,8,138,0,16,0,146,130,174,
          0,170,28,0,166,81,0,0,0,0,0,0,174,0,77,178,0,0,0,24,0,101,0,0,146,182,69,73,154,178,0,150,
          0,166,130,0,36,0,36,44,44,48,0,125,60,97,77,0,60,0,0,0,0,0,65,69,0,158,24,4,85,0,0,0,
          0,166,85,138,0,0,162,0,89,0,0,0,0,0,69,0,0,0,117,166,0,0,0,138,65,178,73,0,0,0,0,146,
          0,0,0,69,0,0,73,0,44,0,125,117,0,0,0,8,0,0,0,0,182,56,0,154,150,56,134,0,125,174,0,0,
          0,0,0,0,40,0,0,93,8,0,0,0,40,0,109,52,121,0,121,0,36,125,0,0,0,134,109,0,85,142,85,0,
          0,0,0,162,190,60,0,0,0,158,0,0,146,0,0,0,60,12,0,73,85,154,125,117,4,8,130,0,0,134,24,56,
          195,40,0,0,0,130,56,0,12,97,113,105,69,0,0,186,93,44,117,0,12,60,0,134,0,0,56,8,48,0,134,0,
      }, 13276ul, 0xb98a0f7du },
    { 30.0, 1, 2, {
          0,170,0,166,97,231,0,0,56,0,0,105,0,125,195,0,142,130,0,146,0,0,215,0,0,138,0,0,0,142,186,235,
          0,223,0,0,203,44,0,0,0,0,0,0,190,0,65,223,0,0,0,0,0,69,0,0,199,207,28,32,154,199,0,150,
          0,170,186,0,0,0,8,0,0,32,0,130,32,77,56,0,32,0,0,0,0,0,24,28,0,170,0,0,56,0,0,0,
          0,227,69,125,0,0,178,0,60,0,0,0,0,0,32,0,0,0,101,170,0,0,0,199,40,195,32,0,0,0,0,158,
          0,0,0,142,0,0,48,0,0,0,109,97,0,0,0,0,0,0,0,0,211,40,0,223,170,20,117,0,117,227,0,0,
          0,0,0,0,0,0,0,85,0,0,0,0,0,0,113,20,150,0,109,0,0,117,0,0,0,178,105,0,52,134,77,0,
          0,0,0,199,227,52,0,0,0,162,0,0,138,0,0,0,32,0,0,40,113,158,113,154,0,0,117,0,0,117,0,12,
          239,32,0,0,0,138,24,0,0,65,93,109,28,0,0,235,73,0,162,0,0,16,0,174,0,0,8,0,0,0,150,0,
      }, 12875ul, 0x4c989264u },
    { 35.0, 2, 2, {
          0,97,0,93,28,186,0,0,0,0,0,40,0,56,130,0,85,65,0,121,0,0,190,0,0,69,0,0,0,73,158,190,
          0,178,0,0,150,0,0,0,0,0,0,0,121,0,16,170,0,0,0,0,0,4,0,0,162,138,0,0,85,125,0,77,
          0,97,158,28,0,0,0,0,0,0,0,69,0,20,4,0,0,0,0,0,0,0,0,0,0,109,0,0,0,0,0,0,
          0,186,16,56,0,0,113,0,0,0,0,0,0,0,0,0,0,0,36,101,0,0,0,166,0,125,0,0,0,0,0,97,
          0,0,0,158,0,0,0,0,0,0,40,28,0,0,0,0,0,0,0,0,142,0,0,195,109,0,48,0,52,178,0,0,
          0,0,0,0,0,0,0,28,0,0,0,0,0,0,65,0,105,0,44,0,0,52,0,0,0,142,48,0,0,60,28,0,
          0,0,0,142,162,12,0,0,0,89,0,0,69,0,0,0,0,0,0,0,89,93,48,117,0,0,48,0,0,48,0,0,
          178,0,0,0,0,81,0,0,0,0,28,56,0,0,0,174,16,0,134,0,0,0,0,134,0,0,0,0,0,0,93,0,
      }, 7493ul, 0x21c6e9e2u },
    { 40.0, 2, 2, {
          0,56,0,56,0,207,0,0,0,0,0,0,0,4,105,0,52,24,0,138,0,0,239,0,0,24,0,0,0,24,182,215,
          0,199,0,0,142,0,0,0,0,0,0,0,93,0,0,174,0,0,0,0,0,0,0,0,182,117,0,0,40,101,0,32,
          0,56,182,65,0,0,0,0,0,0,0,32,0,0,0,0,0,0,0,0,0,0,0,0,0,81,0,0,0,0,0,0,
          0,211,0,4,0,0,85,0,0,0,0,0,0,0,0,0,0,0,0,65,0,0,0,195,0,93,0,0,0,0,0,65,
          0,0,0,227,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,125,0,0,231,85,0,0,0,4,190,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,28,0,101,0,0,0,0,8,0,0,0,154,12,0,0,12,0,0,
          0,0,0,134,158,0,0,0,0,48,0,0,20,0,0,0,0,0,0,0,89,52,0,121,0,0,0,0,0,0,0,0,
          182,0,0,0,0,48,0,0,0,0,0,20,0,0,0,178,0,0,150,0,0,0,0,138,0,0,0,0,0,0,69,0,
      }, 6124ul, 0x9563dba7u },
    { 45.0, 3, 2, {
          0,0,0,0,0,150,0,0,0,0,0,0,0,0,44,0,0,0,0,97,0,0,195,0,0,0,0,0,0,0,138,158,
          0,138,0,0,81,0,0,0,0,0,0,0,28,0,0,113,0,0,0,0,0,0,0,0,130,48,0,0,0,36,0,0,
          0,0,138,73,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,20,0,0,0,0,0,0,
          0,158,0,0,0,0,20,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,150,0,28,0,0,0,0,0,8,
          0,0,0,211,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,56,0,0,182,28,0,0,0,0,130,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,48,0,0,0,0,0,0,0,0,105,0,0,0,0,0,0,
          0,0,0,73,89,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,48,0,0,73,0,0,0,0,0,0,0,0,
          113,0,0,0,0,0,0,0,0,0,0,0,0,0,0,113,0,0,105,0,0,0,0,89,0,0,0,0,0,0,16,0,
      }, 3426ul, 0xd9d3c0efu },
    { 50.0, 3, 2, {
          0,0,0,0,0,130,0,0,0,0,0,0,0,0,0,0,0,0,0,81,0,0,203,0,0,0,0,0,0,0,130,142,
          0,117,0,0,40,0,0,0,0,0,0,0,0,0,0,81,0,0,0,0,0,0,0,0,113,0,0,0,0,0,0,0,
          0,0,130,97,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,142,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,138,0,0,0,0,0,0,0,0,
          0,0,0,251,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,8,0,0,186,0,0,0,0,0,105,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,12,0,0,0,0,0,0,0,0,81,0,0,0,0,0,0,
          0,0,0,32,44,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,20,0,0,44,0,0,0,0,0,0,0,0,
          77,0,0,0,0,0,0,0,0,0,0,0,0,0,0,77,0,0,89,0,0,0,0,60,0,0,0,0,0,0,0,0,
      }, 2614ul, 0x22d6e633u },
    { 50.4, 3, 4, {
          0,0,0,0,0,65,0,0,0,0,0,0,0,0,0,0,0,0,0,40,0,0,101,0,0,0,0,0,0,0,65,69,
          0,56,0,0,16,0,0,0,0,0,0,0,0,0,0,40,0,0,0,0,0,0,0,0,56,0,0,0,0,0,0,0,
          0,0,65,48,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,69,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,69,0,0,0,0,0,0,0,0,
          0,0,0,130,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,93,0,0,0,0,0,52,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,4,0,0,0,0,0,0,0,0,40,0,0,0,0,0,0,
          0,0,0,12,20,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,8,0,0,20,0,0,0,0,0,0,0,0,
          36,0,0,0,0,0,0,0,0,0,0,0,0,0,0,36,0,0,44,0,0,0,0,28,0,0,0,0,0,0,0,0,
      }, 1257ul, 0xcf11421eu },
    { 55.0, 3, 4, {
          0,0,0,0,0,44,0,0,0,0,0,0,0,0,0,0,0,0,0,24,0,0,101,0,0,0,0,0,0,0,52,52,
          0,40,0,0,0,0,0,0,0,0,0,0,0,0,0,12,0,0,0,0,0,0,0,0,40,0,0,0,0,0,0,0,
          0,0,52,60,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,56,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,56,0,0,0,0,0,0,0,0,
          0,0,0,150,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,85,0,0,0,0,0,28,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,20,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          8,0,0,0,0,0,0,0,0,0,0,0,0,0,0,12,0,0,24,0,0,0,0,4,0,0,0,0,0,0,0,0,
      }, 900ul, 0xe445f45du },
    { 60.0, 3, 4, {
          0,0,0,0,0,12,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,93,0,0,0,0,0,0,0,28,24,
          0,4,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,4,0,0,0,0,0,0,0,
          0,0,28,69,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,28,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,32,0,0,0,0,0,0,0,0,
          0,0,0,178,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,73,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
      }, 565ul, 0x29bc9d5au },
    { 65.0, 3, 4, {
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,69,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,73,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,223,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,32,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
      }, 397ul, 0x8a9100fau },
    { 70.0, 3, 4, {
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,69,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,255,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
          0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
      }, 324ul, 0x82714107u },
    { 75.0, 3, 4, {
          65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,
          65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,
          65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,
          65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,
          65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,
          65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,
          65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,
          65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,65,
      }, 16640ul, 0x087462c5u },
    { 76.0, -1, 0, { 0 }, 0ul, 0u },
};
#define M_NPICKS ((int) (sizeof(M_PICKS) / sizeof(M_PICKS[0])))

/* the model's effective curve (Model.effective_curve's algorithm) at 0, 2.5, ... 90
 * degrees, over 20,000 normals from each class's law (make_normals(21 + c, 20000, median
 * 10 (c + 1)), 8-bit texels expanded), 360 azimuths */
#define M_EFF_N 37
static const double M_EFF[4][M_EFF_N] = {
    { 0.832694, 0.825421, 0.805382, 0.772424, 0.727146, 0.670697, 0.604726, 0.531440, 0.453754, 0.374945, 0.298548, 0.228448,
      0.166752, 0.115866, 0.076260, 0.047501, 0.027789, 0.015277, 0.007845, 0.003763, 0.001689, 0.000713, 0.000286, 0.000109,
      0.000039, 0.000013, 0.000004, 0.000002, 0.000000, 0.000000, 0.000000, 0.000000, 0.000000, 0.000000, 0.000000, 0.000000, 0.000000 },
    { 0.495994, 0.492778, 0.483800, 0.469128, 0.449223, 0.424735, 0.396467, 0.365301, 0.332164, 0.297958, 0.263583, 0.229991,
      0.197781, 0.167687, 0.140125, 0.115485, 0.093723, 0.074919, 0.058962, 0.045659, 0.034795, 0.026080, 0.019220, 0.013926,
      0.009920, 0.006954, 0.004799, 0.003263, 0.002186, 0.001440, 0.000927, 0.000587, 0.000363, 0.000219, 0.000128, 0.000073, 0.000039 },
    { 0.285330, 0.284238, 0.281255, 0.276246, 0.269315, 0.260646, 0.250461, 0.239000, 0.226454, 0.213075, 0.199039, 0.184585,
      0.169879, 0.155242, 0.140857, 0.126897, 0.113514, 0.100965, 0.089239, 0.078346, 0.068317, 0.059148, 0.050827, 0.043351,
      0.036682, 0.030793, 0.025641, 0.021164, 0.017293, 0.013978, 0.011182, 0.008848, 0.006900, 0.005286, 0.003954, 0.002860, 0.001978 },
    { 0.174339, 0.173861, 0.172741, 0.170845, 0.168276, 0.165100, 0.161348, 0.157022, 0.152220, 0.146965, 0.141297, 0.135305,
      0.129012, 0.122520, 0.115876, 0.109154, 0.102711, 0.097075, 0.091689, 0.086388, 0.081083, 0.075764, 0.070463, 0.065184,
      0.059926, 0.054707, 0.049542, 0.044459, 0.039486, 0.034678, 0.030076, 0.025699, 0.021574, 0.017709, 0.014129, 0.010857, 0.007932 },
};

/* ---- the tests ------------------------------------------------------------------------ */

TEST(header_under_test)
{
    printf("    header: %s\n", FXNVR_FROM);
    CHECK_EQ_I(FXNVR_SAMPLES, 32);
    CHECK_EQ_I(FXNVR_SAMPLES, FXD3_SAMPLES);   /* the ARB path's sample count, through indices */
    CHECK(FXNVR_COH_DEG == 10.0 && FXNVR_CULL_MARGIN == 2.0 && FXNVR_CULL_MAX == 89.0
          && FXNVR_FAR_DEG == 75.0, "the design's angles");
    CHECK(FXNVR_DENOM_MIN == 1.0 / 16.0, "Appendix C's 1/16");
    CHECK_EQ_I(FXNVR_NULL_INDEX, 255);
    CHECK_EQ_I(FXNVR_FLAT_TOL, 1);
    CHECK(fabs(FXNVR_XCUT - (2.0 + sqrt(2.0)) / 4.0) < 1e-15, "x where f leaves 0");
    CHECK(fabs(acos(FXNVR_XCUT) / DEG - 31.3997) < 1e-4, "cos 31.40");
    CHECK(ind_f(FXNVR_XCUT) == 0.0 && ind_f(FXNVR_XCUT + 1e-9) > 0.0, "f is 0 up to XCUT");
    /* the modes are fxnv10.h's */
    CHECK_EQ_I(FXNVR_MODE_FLAT, FXNV_FLAT);
    CHECK_EQ_I(FXNVR_MODE_RATIO, FXNV_RATIO);
    /* the codes */
    CHECK_EQ_I(FXNVR_NMAP, 5);
    CHECK(FXNVR_MAP_RATIO != FXNVR_MAP_EFF && FXNVR_MAP_EFF != FXNVR_MAP_FLAT
          && FXNVR_MAP_FLAT != FXNVR_MAP_CULL && FXNVR_MAP_CULL != FXNVR_MAP_ZERO
          && FXNVR_MAP_NONE < 0, "the mappings");
    CHECK_EQ_I(FXNVR_NEFF, 4);
    CHECK_EQ_I(FXNVR_NCLASS, 4);
    CHECK_EQ_I(FXNVR_CLASS_UNPAL, 1);   /* the 20-degree class (design 3.5: r12's 19.6) */
    CHECK_EQ_I(FXNVR_CLASS_SIZE, 256);  /* old: the design's 64 (S5's first build) */
    CHECK(FXNVR_EFF_DEG == 80.0, "the widest half-width: tan 80, the lobes' cap");
    CHECK_EQ_I(FXNVR_NC, 35);
    CHECK_EQ_I(FXNVR_C_RATIO4, FXNVR_C_RATIO2 + FXNVS_NLOBES);
    CHECK_EQ_I(FXNVR_C_EFFWHY, FXNVR_C_EFF + FXNVR_NCLASS);
    CHECK_EQ_I(FXNVR_C_FLAT, FXNVR_C_EFFWHY + FXNVR_NEFF);
}

/* fxnvdraw.c fxnvHwState's P4 rule (fxnvspec.h fxnvs_state's p4 argument): the ratio
 * mode now draws P4 as the flat mode does, by its own state; off, fold and nospec keep
 * S1's zero rule. Old: S4's rule - FLAT in the flat mode alone */
TEST(the_p4_rule)
{
    int m;
    for (m = FXNV_OFF; m <= FXNV_NOSPEC; m++) {
        const int s4 = m == FXNV_FLAT ? FXNVS_P4_FLAT : FXNVS_P4_ZERO;   /* old */
        const int want = (m == FXNV_FLAT || m == FXNV_RATIO) ? FXNVS_P4_FLAT : FXNVS_P4_ZERO;
        CHECK_EQ_I(fxnvr_p4_rule(m), want);
        if (m != FXNV_RATIO)
            CHECK_EQ_I(fxnvr_p4_rule(m), s4);
        else
            CHECK(s4 == FXNVS_P4_ZERO && fxnvr_p4_rule(m) != s4, "old: S1's zero rule");
    }
}

/* fxnvr_h_class on the float's bits: zero below 2^-50 in every component, bad at Inf,
 * NaN or 2^60 and up - so an OK H's squares neither overflow nor go denormal. Old: the
 * ARB path's fxd3_mean_dir trusts l2 > 1e-12: an Inf H turns its mean into NaN */
TEST(the_h_classes)
{
    float h[3], out[3];
    const float inf = (float) (1e30 * 1e30), nan = inf - inf;
    float buf[4][3];
    h[0] = h[1] = h[2] = 0.0f;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_ZERO);
    h[0] = -0.0f;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_ZERO);
    h[0] = 1e-16f;                                   /* below 2^-50 = 8.9e-16 */
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_ZERO);
    h[2] = 1e-15f;                                   /* one component at 2^-49.8 */
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_OK);
    h[0] = h[1] = 0.0f;
    h[2] = 1.0f;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_OK);
    h[1] = 1e17f;                                    /* below 2^60 = 1.15e18 */
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_OK);
    h[1] = 1.2e18f;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_BAD);
    h[1] = inf;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_BAD);
    h[1] = -inf;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_BAD);
    h[1] = nan;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_BAD);
    h[1] = 0.0f;
    h[0] = nan;
    h[2] = 0.0f;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_BAD);       /* a NaN beside zeros is still bad */
    /* an OK H's square sum is finite and normal */
    h[0] = 1.1e18f;
    h[1] = 1.1e18f;
    h[2] = 1.1e18f;
    CHECK_EQ_I(fxnvr_h_class(h), FXNVR_H_OK);
    CHECK(h[0] * h[0] + h[1] * h[1] + h[2] * h[2] < inf, "no overflow");
    /* old: fxd3_mean_dir over an Inf H - its mean is NaN; fxnvr_mean skips it */
    buf[0][0] = 0.0f; buf[0][1] = 0.0f; buf[0][2] = 1.0f;
    buf[1][0] = inf;  buf[1][1] = 0.0f; buf[1][2] = 1.0f;
    buf[2][0] = 0.1f; buf[2][1] = 0.0f; buf[2][2] = 1.0f;
    buf[3][0] = 0.0f; buf[3][1] = 0.1f; buf[3][2] = 1.0f;
    CHECK(fxd3_mean_dir(&buf[0][0], 4, 3, 3, out) == 4, "old: the Inf H counted");
    CHECK(!(out[0] == out[0]), "old: a NaN mean");
    CHECK_EQ_U(fxnvr_mean((const unsigned char *) buf, 12, NULL, 1, 4, out), 3);
    CHECK(out[0] == out[0] && out[2] > 0.99f, "new: the Inf H skipped, the mean finite");
}

/* the index list: 1, 2 and 4-byte indices, the range, the mask of referenced vertices */
TEST(the_index_list)
{
    static const unsigned char i1[6] = { 7, 3, 9, 3, 7, 200 };
    unsigned short i2[6];
    unsigned int i4[6], lo, hi;
    unsigned char mask[256];
    int k;
    for (k = 0; k < 6; k++) {
        i2[k] = (unsigned short) (i1[k] * 300u);
        i4[k] = i1[k] * 100000u;
    }
    CHECK_EQ_U(fxnvr_index(i1, 1, 5), 200);
    CHECK_EQ_U(fxnvr_index((const unsigned char *) i2, 2, 2), 2700);
    CHECK_EQ_U(fxnvr_index((const unsigned char *) i4, 4, 0), 700000);
    fxnvr_range(i1, 1, 6, &lo, &hi);
    CHECK(lo == 3 && hi == 200, "the range");
    fxnvr_range((const unsigned char *) i4, 4, 6, &lo, &hi);
    CHECK(lo == 300000 && hi == 20000000, "the range of 4-byte indices");
    memset(mask, 0xEE, sizeof(mask));
    CHECK_EQ_U(fxnvr_mark(i1, 1, 6, 3, 198, mask), 4);   /* 3, 7, 9, 200: 4 distinct */
    CHECK(mask[0] && mask[4] && mask[6] && mask[197] && !mask[1] && !mask[5] && !mask[196],
          "the mask: the referenced vertices alone, the rest cleared");
    /* old: the ARB path counts slots - 198 here, not 4 */
    CHECK(198 != fxnvr_mark(i1, 1, 6, 3, 198, mask), "old: every slot");
}

/* H0 from 32 samples through the index list, never over slots: the slots no index
 * names hold the game's stack garbage. Old: fxd3_mean_dir (the ARB path's, slots)
 * moves with the garbage; new: it does not */
TEST(h0_samples_indices_not_slots)
{
    static float h[600][4];
    static unsigned short idx[900];
    const double h0[3] = { sin(40.0 * DEG), 0.0, cos(40.0 * DEG) };
    double truth[3] = { 0, 0, 0 }, m[3], o[3];
    float got[3], slot[3];
    int i, n = 0;
    unsigned int used;
    rng_seed(41);
    /* 600 slots: 0-99 and 300-399 referenced (H within 3 degrees of h0), every other a
     * garbage vector pointing away */
    for (i = 0; i < 600; i++) {
        double v[3];
        if ((i < 100) || (i >= 300 && i < 400)) {
            turn(h0, 3.0 * rng_unit(), 2.0 * PI_D * rng_unit(), v);
            truth[0] += v[0];
            truth[1] += v[1];
            truth[2] += v[2];
        }
        else {
            v[0] = -0.8;
            v[1] = 0.5 * (rng_unit() - 0.5);
            v[2] = 0.3;
        }
        h[i][0] = (float) v[0];
        h[i][1] = (float) v[1];
        h[i][2] = (float) v[2];
        h[i][3] = 1.0f;
    }
    for (i = 0; i < 900; i++) {
        int k = rng_int(200);
        idx[i] = (unsigned short) (k < 100 ? k : k + 200);
    }
    used = fxnvr_mean((const unsigned char *) h, 16, (const unsigned char *) idx, 2, 900, got);
    CHECK_EQ_U(used, 32);
    m[0] = got[0];
    m[1] = got[1];
    m[2] = got[2];
    CHECK(ang(m, truth) < 1.5 && ang(m, h0) < 2.0, "new: H0 within the referenced spread");
    /* old: fxd3_mean_dir over the slots the list spans (0-399, as a locked range or
     * the array's count gives them): a garbage slot moves the mean */
    CHECK(fxd3_mean_dir(&h[0][0], 400, 4, 3, slot) > 0, "old: a mean");
    o[0] = slot[0];
    o[1] = slot[1];
    o[2] = slot[2];
    CHECK(ang(o, h0) > 20.0, "old: the garbage slots moved it");
    /* fxnvr_mean over slots (idx NULL) moves too */
    CHECK(fxnvr_mean((const unsigned char *) h, 16, NULL, 2, 400, got) > 0, "slots");
    o[0] = got[0];
    o[1] = got[1];
    o[2] = got[2];
    CHECK(ang(o, h0) > 20.0, "slots: moved");
    /* the lengths do not weigh (design 4.4: H0 = normalize(sum normalize(H_i))): 32 H,
     * the even ones short (0.1) at 20 degrees one way, the odd ones long (2) at 20
     * degrees the other way - H0 is their bisector, z. Old: the plain sum of the H
     * leans 18 degrees towards the long ones */
    {
        static float hl[32][3];
        const double z[3] = { 0.0, 0.0, 1.0 };
        double a[3], b[3], plain[3] = { 0.0, 0.0, 0.0 }, g[3];
        int j, c;
        dir_at(20.0, 0.0, a);
        dir_at(20.0, 180.0, b);
        for (j = 0; j < 32; j++) {
            const double l = (j & 1) ? 2.0 : 0.1;
            const double *d = (j & 1) ? b : a;
            for (c = 0; c < 3; c++) {
                hl[j][c] = (float) (l * d[c]);
                plain[c] += l * d[c];
            }
        }
        CHECK_EQ_U(fxnvr_mean((const unsigned char *) hl, 12, NULL, 2, 32, got), 32);
        g[0] = got[0];
        g[1] = got[1];
        g[2] = got[2];
        CHECK(ang(g, z) < 1e-3, "new: a short and a long H count alike - H0 is their bisector");
        CHECK(ang(plain, z) > 15.0 && ang(plain, b) < 5.0, "old: the plain sum leans to the long H");
    }
    /* no direction: every sample bad, or the sum cancelling */
    for (i = 0; i < 4; i++) {
        h[i][0] = (float) (i & 1 ? 1.0 : -1.0);
        h[i][1] = h[i][2] = 0.0f;
    }
    CHECK_EQ_U(fxnvr_mean((const unsigned char *) h, 16, NULL, 2, 4, got), 0);
    CHECK(got[0] == 0.0f && got[1] == 0.0f && got[2] == 0.0f, "no direction: 0");
    (void) n;
}

/* the spread pass visits every vertex the list references and tests the angle
 * against cos^2: one H far from H0 at an index none of the 32 samples reads makes
 * the draw incoherent and not cullable. Old: the spread the samples see (their
 * largest angle) calls it coherent and cullable */
TEST(the_spread_pass_sees_every_referenced_vertex)
{
    static float h[500][3];
    static unsigned short idx[1500];
    static unsigned char mask[500];
    static int sampled[500];
    const double h0[3] = { sin(70.0 * DEG), 0.0, cos(70.0 * DEG) };
    const double c10 = cos(10.0 * DEG), ccull = cos(20.0 * DEG);
    double samp_max = 0.0, v[3];
    unsigned int count = 1500, k, lo, hi, nref;
    int i, far = -1, bad, coh, cull, unref = 0;
    rng_seed(7);
    for (i = 0; i < 500; i++) {
        turn(h0, 2.0 * rng_unit(), 2.0 * PI_D * rng_unit(), v);
        h[i][0] = (float) v[0];
        h[i][1] = (float) v[1];
        h[i][2] = (float) v[2];
    }
    for (k = 0; k < count; k++)
        idx[k] = (unsigned short) rng_int(500);
    memset(sampled, 0, sizeof(sampled));
    for (k = 0; k < 32; k++)
        sampled[idx[(unsigned int) (((unsigned long long) k * count) / 32u)]] = 1;
    for (k = 0; k < count && far < 0; k++)
        if (!sampled[idx[k]])
            far = idx[k];
    CHECK(far >= 0, "an index the samples miss");
    turn(h0, 30.0, 1.0, v);      /* 30 degrees off: neither coherent nor within the cull's 20 */
    h[far][0] = (float) v[0];
    h[far][1] = (float) v[1];
    h[far][2] = (float) v[2];
    for (k = 0; k < 32; k++) {
        double hv[3];
        const int s = idx[(unsigned int) (((unsigned long long) k * count) / 32u)];
        hv[0] = h[s][0];
        hv[1] = h[s][1];
        hv[2] = h[s][2];
        if (ang(hv, h0) > samp_max)
            samp_max = ang(hv, h0);
    }
    fxnvr_range((const unsigned char *) idx, 2, count, &lo, &hi);
    nref = fxnvr_mark((const unsigned char *) idx, 2, count, lo, hi - lo + 1, mask);
    fxnvr_spread((const unsigned char *) h, 12, mask, lo, hi - lo + 1,
                 (const float[3]) { (float) h0[0], (float) h0[1], (float) h0[2] },
                 (float) (c10 * c10), (float) (ccull * ccull), &bad, &coh, &cull);
    CHECK(!bad && !coh && !cull, "new: the far H seen - incoherent, not cullable");
    /* old: the samples' own spread */
    CHECK(samp_max < 10.0 && samp_max < 20.0, "old: the 32 samples call it coherent and cullable");
    /* without it the same draw is both */
    h[far][0] = h[0][0];
    h[far][1] = h[0][1];
    h[far][2] = h[0][2];
    fxnvr_spread((const unsigned char *) h, 12, mask, lo, hi - lo + 1,
                 (const float[3]) { (float) h0[0], (float) h0[1], (float) h0[2] },
                 (float) (c10 * c10), (float) (ccull * ccull), &bad, &coh, &cull);
    CHECK(!bad && coh && cull, "the far H back in the spread: coherent, cullable");
    /* a vertex no index references is never visited, whatever it holds */
    for (i = 0; i < 500; i++)
        if (i >= (int) lo && i <= (int) hi && !mask[i - (int) lo]) {
            h[i][0] = -1.0f;
            h[i][1] = 0.0f;
            h[i][2] = 0.0f;
            unref++;
        }
    CHECK(unref > 0, "some slots no index references");
    fxnvr_spread((const unsigned char *) h, 12, mask, lo, hi - lo + 1,
                 (const float[3]) { (float) h0[0], (float) h0[1], (float) h0[2] },
                 (float) (c10 * c10), (float) (ccull * ccull), &bad, &coh, &cull);
    CHECK(!bad && coh && cull, "unreferenced slots are not visited");
    /* a zero-length or NaN H fails both tests and is reported */
    h[far][0] = h[far][1] = h[far][2] = 0.0f;
    fxnvr_spread((const unsigned char *) h, 12, mask, lo, hi - lo + 1,
                 (const float[3]) { (float) h0[0], (float) h0[1], (float) h0[2] },
                 (float) (c10 * c10), (float) (ccull * ccull), &bad, &coh, &cull);
    CHECK(bad && !coh && !cull, "a zero-length H: bad, neither");
    h[far][0] = (float) (1e30 * 1e30);
    h[far][0] = h[far][0] - h[far][0];
    h[far][2] = 1.0f;
    fxnvr_spread((const unsigned char *) h, 12, mask, lo, hi - lo + 1,
                 (const float[3]) { (float) h0[0], (float) h0[1], (float) h0[2] },
                 (float) (c10 * c10), (float) (ccull * ccull), &bad, &coh, &cull);
    CHECK(bad && !coh && !cull, "a NaN H: bad, neither");
    /* no cull test asked (c2b < 0): cull stays 0 */
    h[far][0] = h[0][0];
    h[far][1] = h[0][1];
    h[far][2] = h[0][2];
    fxnvr_spread((const unsigned char *) h, 12, mask, lo, hi - lo + 1,
                 (const float[3]) { (float) h0[0], (float) h0[1], (float) h0[2] },
                 (float) (c10 * c10), -1.0f, &bad, &coh, &cull);
    CHECK(!bad && coh && !cull, "no cull test: never cullable");
    CHECK(nref > 32, "more vertices than samples");
    /* a short H keeps its direction and counts like any other (design 4.4: d >= 0 and
     * d^2 >= cos^2(t) |H|^2): every H scaled to 0.3 - coherent and cullable; then one
     * H of length 3, 30 degrees off - neither. Old: the test without |H|^2 (d^2 >=
     * cos^2 t) fails every short H, and passes the long one */
    for (i = 0; i < 500; i++) {
        h[i][0] *= 0.3f;
        h[i][1] *= 0.3f;
        h[i][2] *= 0.3f;
    }
    for (k = 0; k < 2; k++) {
        int ocoh = 1, ocull = 1;
        unsigned int j;
        if (k == 1) {
            turn(h0, 30.0, 1.0, v);
            h[far][0] = (float) (3.0 * v[0]);
            h[far][1] = (float) (3.0 * v[1]);
            h[far][2] = (float) (3.0 * v[2]);
        }
        fxnvr_spread((const unsigned char *) h, 12, mask, lo, hi - lo + 1,
                     (const float[3]) { (float) h0[0], (float) h0[1], (float) h0[2] },
                     (float) (c10 * c10), (float) (ccull * ccull), &bad, &coh, &cull);
        for (j = 0; j <= hi - lo; j++) {
            double d;
            if (!mask[j])
                continue;
            d = h0[0] * h[lo + j][0] + h0[1] * h[lo + j][1] + h0[2] * h[lo + j][2];
            if (!(d >= 0.0 && d * d >= c10 * c10))
                ocoh = 0;
            if (!(d >= 0.0 && d * d >= ccull * ccull))
                ocull = 0;
        }
        if (k == 0) {
            CHECK(!bad && coh && cull, "new: H of length 0.3 - coherent, cullable");
            CHECK(!ocoh && !ocull, "old: without |H|^2 the short H fail both");
        }
        else {
            const double d = h0[0] * h[far][0] + h0[1] * h[far][1] + h0[2] * h[far][2];
            CHECK(!bad && !coh && !cull, "new: one H of length 3, 30 degrees off - neither");
            CHECK(d >= 0.0 && d * d >= c10 * c10 && d * d >= ccull * ccull,
                  "old: without |H|^2 that long H passes both tests");
        }
    }
}

/* the cull's angle: t = theta0 - beta_max - 33.4, at most 89 (a convex cone) */
TEST(the_culls_angle)
{
    CHECK(fabs(fxnvr_cull_t(80.0, 10.0) - 36.6) < 1e-12, "80 - 10 - 33.4");
    CHECK(fabs(fxnvr_cull_t(60.0, 30.0) - (-3.4)) < 1e-12, "no cull: t <= 0");
    CHECK(fxnvr_cull_t(180.0, 0.0) == 89.0, "capped at 89");
    CHECK(fabs(fxnvr_cull_t(122.4, 0.0) - 89.0) < 1e-12, "the cap's edge");
    /* old: the design's 31.4 without the 2-degree margin would allow 2 degrees more */
    CHECK(fabs((80.0 - 10.0 - 31.4) - fxnvr_cull_t(80.0, 10.0) - 2.0) < 1e-12, "the margin");
    CHECK(fxnvr_deg(1.5) == 0.0 && fabs(fxnvr_deg(-2.0) - 180.0) < 1e-12, "deg clamps");
    CHECK(fabs(fxnvr_deg(0.5) - 60.0) < 1e-12, "deg");
}

/* the lobe pick (design 3.5): the narrowest lobe with f_c(z.H0) >= 1/2, x2; from
 * 50.38 degrees (the 75-degree lobe's half point, the design's "50.4") to 75 the
 * 75-degree lobe, x4; beyond 75 none (the effective lobe) - equal to the oracle's
 * pick_lobe at its angles, and at every lobe's edge. Old: S4's flat mode reads the
 * 31.4-degree lobe whatever H0 is, and a x2 75-degree lobe clips G at 2 at 70 degrees */
TEST(the_lobe_pick)
{
    int i, l, s;
    for (i = 0; i < M_NPICKS; i++) {
        l = fxnvr_pick(cos(M_PICKS[i].th * DEG), &s);
        CHECK_EQ_I(l, M_PICKS[i].lobe);
        CHECK_EQ_I(l < 0 ? 0 : s, M_PICKS[i].shift);
    }
    /* each lobe's edge: its half point, nvspec_model.half_threshold */
    for (l = 0; l < 4; l++) {
        const double h = ind_half(LOBE_C[l]);
        CHECK(fabs(fxnvs_fc_cos(l, cos(h * DEG)) - 0.5) < 1e-9, "f_c is 1/2 at the edge");
        CHECK_EQ_I(fxnvr_pick(cos((h - 0.005) * DEG), &s), l);
        CHECK_EQ_I(s, 2);
        if (l < 3)
            CHECK_EQ_I(fxnvr_pick(cos((h + 0.005) * DEG), &s), l + 1);
    }
    CHECK(fabs(ind_half(75.0) - 50.3756) < 1e-4, "the x4 rule's edge: 50.38 degrees");
    CHECK(fxnvr_pick(cos(50.0 * DEG), &s) == 3 && s == 2, "50: the 75-degree lobe, x2");
    CHECK(fxnvr_pick(cos(50.37 * DEG), &s) == 3 && s == 2, "50.37: x2");
    CHECK(fxnvr_pick(cos(50.38 * DEG), &s) == 3 && s == 4, "50.38: x4");
    CHECK(fxnvr_pick(cos(50.4 * DEG), &s) == 3 && s == 4, "50.4: x4");
    CHECK(fxnvr_pick(cos(55.0 * DEG), &s) == 3 && s == 4, "55: x4");
    CHECK(fxnvr_pick(cos(70.0 * DEG), &s) == 3 && s == 4, "70: x4");
    CHECK(fxnvr_pick(cos(75.0 * DEG), &s) == 3 && s == 4, "75: x4");
    CHECK(fxnvr_pick(cos(75.01 * DEG), &s) == -1, "75.01: none");
    CHECK(fxnvr_pick(cos(76.0 * DEG), &s) == -1 && s == 0, "76: none");
    CHECK(fxnvr_pick(2.0, &s) == 0 && fxnvr_pick(-2.0, &s) == -1, "clamped");
    /* 70 degrees, a normal 25.4 degrees from H0 towards z (exact F = 0.30): the ratio's
     * x4 keeps F, a x2 75-degree lobe clips G at 2 and loses a third of it */
    {
        const double th0 = 70.0, x = (8.0 + sqrt(64.0 - 32.0 * 0.7)) / 16.0;
        const double a = acos(x) / DEG;
        double N[3], H0[3], G, exact, den;
        int t[3], nd[3], c;
        struct fxnvh_prog p4, p2;
        static unsigned char tab[128 * 128];
        float h0f[3], co[4];
        int T, e4, e2, out4, out2;
        dir_at(th0, 0.0, H0);
        dir_at(th0 - a, 0.0, N);
        for (c = 0; c < 3; c++) {
            t[c] = texel_of(N[c]);
            nd[c] = 2 * t[c] - 255;
            h0f[c] = (float) H0[c];
        }
        den = fxnvs_fc_cos(3, H0[2]);
        G = ind_f((nd[0] * H0[0] + nd[1] * H0[1] + nd[2] * H0[2]) / 255.0) / den;
        exact = 255.0 * ind_f((nd[0] * H0[0] + nd[1] * H0[1] + nd[2] * H0[2]) / 255.0);
        CHECK(G > 2.5 && G < 3.1, "G near 2.8: over 2");
        fxnvs_table(3, tab);
        fxnvs_coord(h0f, fxnvs_k(3), co);
        T = (int) floor(tmu_read(tab, 128, co) + 0.5);
        fxnvr_program(4, &p4);
        fxnvr_program(2, &p2);
        e4 = board_read(fxnvr_g_byte(G > 4.0 ? 4.0 : G, 4));
        e2 = board_read(fxnvr_g_byte(G > 2.0 ? 2.0 : G, 2));        /* old: G clipped at 2 */
        out4 = prog_alpha2(&p4, e4, T);
        out2 = prog_alpha2(&p2, e2, T);
        CHECK(fabs(out4 - exact) <= 4.0, "x4: F kept");
        CHECK(exact - out2 >= 15.0, "old: G clipped at 2 loses a third");
        CHECK(!model_bad, "the programs read only what they set");
    }
}

/* the G byte (design 3.5): its top six bits round(63 G / s), clamped; the board keeps
 * six bits and reads (v6 << 2) | (v6 >> 4). G = 1 is 0x80 at x2 (read 130) and 0x40 at
 * x4 (read 65). Old: Appendix C's model rule - G / s rounded to 8 bits, then truncated
 * - reads 0.99 of full as 252, where round(63 x 0.99) = 62 */
TEST(the_g_bytes)
{
    CHECK_EQ_U(fxnvr_g_byte(1.0, 2), 0x80);
    CHECK_EQ_U(fxnvr_g_byte(1.0, 4), 0x40);
    CHECK_EQ_U(fxnvr_g_read(0x80), 130);
    CHECK_EQ_U(fxnvr_g_read(0x40), 65);
    CHECK_EQ_U(fxnvr_g_byte(2.0, 2), 252);
    CHECK_EQ_U(fxnvr_g_byte(4.0, 4), 252);
    CHECK_EQ_U(fxnvr_g_byte(9.0, 4), 252);
    CHECK_EQ_U(fxnvr_g_byte(0.0, 2), 0);
    CHECK_EQ_U(fxnvr_g_byte(-1.0, 4), 0);
    CHECK_EQ_U(fxnvr_g_read(252), 255);
    CHECK_EQ_U(fxnvr_g_read(3), 0);      /* the low two bits are not kept */
    /* G = 2.8 at x4: 176; at x2 (old: G clipped at 2) 252, which reads 2 */
    CHECK_EQ_U(fxnvr_g_byte(2.8, 4), 176);
    CHECK_EQ_U(fxnvr_g_byte(2.8, 2), 252);
    {
        int v, diff = 0;
        for (v = 0; v <= 1000; v++) {
            const double G = 2.0 * v / 1000.0;
            CHECK_EQ_I((int) fxnvr_g_byte(G, 2), enc_proposed(G, 2));
            CHECK_EQ_I((int) fxnvr_g_byte(2.0 * G, 4), enc_proposed(2.0 * G, 4));
            CHECK_EQ_I((int) fxnvr_g_read(fxnvr_g_byte(G, 2)), board_read(enc_proposed(G, 2)));
            diff += enc_model(G, 2) != enc_proposed(G, 2);
        }
        CHECK(diff > 0, "old: the model's truncation differs");
        CHECK_EQ_I(enc_model(1.98, 2), 252);
        CHECK_EQ_I(enc_proposed(1.98, 2), 248);
        CHECK_EQ_U(fxnvr_g_byte(1.98, 2), 248);
    }
}

/* the G table for the oracle's palette at every angle it picks a lobe for: each
 * entry the byte in every channel, read back equal to nvspec_model.encode_ratio's
 * section 3.5 rule; G at most 2 at x2 and 4 at x4; Appendix C's own rule as the old
 * value (its sum and FNV-1a, and where it differs) */
TEST(the_g_table_against_the_oracle)
{
    unsigned int pal[256], out[256];
    static int n[256][4];
    int i, k, ties = 0, over2 = 0, oldiff = 0;
    palette_of(M_NORMALS, 256, pal);
    fxd3p_decode(pal, n);
    for (i = 0; i < M_NPICKS; i++) {
        const struct m_pick *m = &M_PICKS[i];
        const double H0[3] = { sin(m->th * DEG), 0.0, cos(m->th * DEG) };
        const float h0[3] = { (float) H0[0], (float) H0[1], (float) H0[2] };
        unsigned char rm[256];
        unsigned long msum = 0;
        double den;
        if (m->lobe < 0)
            continue;
        fxnvr_g_table((const int (*)[4]) n, h0, m->lobe, m->shift, out);
        den = ind_fc(m->th, LOBE_C[m->lobe]);
        for (k = 0; k < 256; k++) {
            const unsigned int b = out[k] & 0xffu;
            const double x = (n[k][0] * H0[0] + n[k][1] * H0[1] + n[k][2] * H0[2]) / 255.0;
            double G = den >= 1.0 / 16.0 ? ind_f(x) / den : 1.0;
            if (G > m->shift)
                G = m->shift;
            CHECK_EQ_U(out[k], b * 0x01010101u);
            if (board_read(b) != m->ep[k]) {
                const double t = 63.0 * G / m->shift;
                if (fabs(t - floor(t) - 0.5) < 1e-5)
                    ties++;                  /* a .5 boundary: float H0 against the model's double */
                else
                    CHECK_EQ_I(board_read(b), m->ep[k]);
            }
            CHECK(board_read(b) * (double) m->shift / 255.0 <= m->shift + 1e-9, "G <= s");
            if (m->shift == 4 && board_read(b) * 4.0 / 255.0 > 2.05)
                over2++;
            rm[k] = (unsigned char) board_read(enc_model(G, m->shift));
            msum += rm[k];
            oldiff += rm[k] != board_read(b);
        }
        /* old: Appendix C's encoding, as the oracle computed it */
        CHECK_EQ_U(msum, m->em_sum);
        CHECK_EQ_U(fnv1a(rm, 256), m->em_fnv);
    }
    CHECK(ties <= 2, "at most two .5 ties over every table");
    CHECK(over2 > 0, "x4: entries above 2 (old: a x2 table holds none)");
    CHECK(oldiff > 0, "old: Appendix C's truncation reads other entries");
    /* f_c(z.H0) under 1/16: G = 1 in every entry (0x80); old: the ratio unguarded */
    {
        const float h0[3] = { (float) sin(31.0 * DEG), 0.0f, (float) cos(31.0 * DEG) };
        int all80 = 1, unguarded252 = 0;
        CHECK(fxnvs_fc_cos(0, h0[2]) < 1.0 / 16.0, "the 31.4-degree lobe nearly 0 at 31");
        fxnvr_g_table((const int (*)[4]) n, h0, 0, 2, out);
        for (k = 0; k < 256; k++) {
            const double x = (n[k][0] * h0[0] + n[k][1] * h0[1] + n[k][2] * h0[2]) / 255.0;
            double G = ind_f(x) / fxnvs_fc_cos(0, h0[2]);
            all80 &= out[k] == 0x80808080u;
            unguarded252 += enc_proposed(G > 2.0 ? 2.0 : G, 2) == 252;
        }
        CHECK(all80, "G = 1 everywhere");
        CHECK(unguarded252 > 0, "old: unguarded, entries clipped at 2");
    }
}

/* the palette record's key of a G table: P4's kind, the lobe and the shift - one key
 * per table, none another kind's; kept only when every part matches */
TEST(the_g_key_and_keep)
{
    unsigned int keys[8];
    int l, s, i, j, lq[3] = { 1, 2, 3 }, lq2[3] = { 1, 2, 4 };
    const int src = 5, src2 = 6;
    for (l = 0; l < 4; l++)
        for (s = 0; s < 2; s++)
            keys[l * 2 + s] = fxnvr_g_key(l, s ? 4 : 2);
    for (i = 0; i < 8; i++) {
        CHECK((keys[i] & FXNVH_PAL_SPEC) != 0, "P4's kind");
        for (j = 0; j < i; j++)
            CHECK(keys[i] != keys[j], "one key per table");
    }
    CHECK(fxnvr_g_keep(1, keys[1], &src, 7ul, lq, keys[1], lq, &src, 7ul), "kept");
    /* old (a record that ignores H0, the source or the generation): reused wrongly */
    CHECK(!fxnvr_g_keep(0, keys[1], &src, 7ul, lq, keys[1], lq, &src, 7ul), "not in hw");
    CHECK(!fxnvr_g_keep(1, keys[0], &src, 7ul, lq, keys[1], lq, &src, 7ul), "another key");
    CHECK(!fxnvr_g_keep(1, keys[1], &src2, 7ul, lq, keys[1], lq, &src, 7ul), "another source");
    CHECK(!fxnvr_g_keep(1, keys[1], &src, 8ul, lq, keys[1], lq, &src, 7ul), "another generation");
    CHECK(!fxnvr_g_keep(1, keys[1], &src, 7ul, lq2, keys[1], lq, &src, 7ul), "another H0");
}

/* the ratio's program: TMU1 (upstream, the bump map) passes its palette alpha G/s,
 * TMU0 (downstream, the lobe) multiplies its alpha by it with the x2 or x4 shift, the
 * frame buffer takes the texture alpha. Old: S4's one-TMU program passes the lobe */
TEST(the_ratio_program)
{
    struct fxnvh_prog p2, p4, s4;
    int g, t, bad = 0;
    fxnvr_program(2, &p2);
    fxnvr_program(4, &p4);
    fxnvs_program(FXNVS_ST_NV_SPEC, FXNVM_V_NONE, 0, &s4);
    CHECK(p2.two && p4.two && !s4.two, "two TMUs (old: one)");
    CHECK_EQ_I(p2.dn_a.shift, 1);
    CHECK_EQ_I(p4.dn_a.shift, 2);
    for (g = 0; g < 256; g += 5)
        for (t = 0; t < 256; t += 3) {
            const int other = g, local = t;
            const int a = p2.dn_a.a == G_OTHER_TEXTURE_ALPHA ? other : local;
            const int c = p2.dn_a.c == G_OTHER_TEXTURE_ALPHA ? other : local;
            int w2 = ((a * (c + 1)) >> 8) << 1, w4 = ((a * (c + 1)) >> 8) << 2;
            w2 = w2 > 255 ? 255 : w2;
            w4 = w4 > 255 ? 255 : w4;
            bad += prog_alpha2(&p2, g, t) != w2;
            bad += prog_alpha2(&p4, g, t) != w4;
            bad += prog_alpha2(&s4, g, t) != t;          /* old: the lobe alone */
        }
    CHECK_EQ_I(bad, 0);
    CHECK(p2.dn_a.a != p2.dn_a.c && (p2.dn_a.a == G_OTHER_TEXTURE_ALPHA
          || p2.dn_a.c == G_OTHER_TEXTURE_ALPHA), "a product of the two alphas");
    CHECK(!model_bad, "the programs read only what they set");
}

/* a palette's decoded normals (fxd3pal.h fxd3p_decode: 2c - 255 per channel) */
static void decode_pal(const unsigned int *pal, int (*n)[4])
{
    fxd3p_decode(pal, n);
}

/* the texel of a normal direction (unit d) at length l: 128-centred, round(127.5 (l d + 1)) */
static void texel3(const double *d, double l, unsigned char *t)
{
    t[0] = (unsigned char) texel_of(l * d[0]);
    t[1] = (unsigned char) texel_of(l * d[1]);
    t[2] = (unsigned char) texel_of(l * d[2]);
}

/* beta_max over every level's entries, index 255 by what it holds, a long entry
 * widened. Old: the base level's (design 6.4's first text), 255 skipped by number,
 * the tilt alone - each culls a draw nvref lights (shown in the cull test below) */
TEST(beta_max)
{
    unsigned int pal[256];
    static int n[256][4];
    unsigned char used[256], base[256], t[3];
    unsigned char tx[256][3];
    double d[3];
    int k;
    for (k = 0; k < 256; k++) {
        dir_at(10.0 * k / 255.0, 3.0 * k, d);       /* tilts 0 to 10 degrees */
        texel3(d, 1.0, tx[k]);
    }
    dir_at(50.0, 0.0, d);
    texel3(d, 1.0, tx[20]);                          /* entry 20: 50 degrees */
    tx[255][0] = tx[255][1] = tx[255][2] = 128;      /* DOOM 3's null normal */
    palette_of((const unsigned char (*)[3]) tx, 256, pal);
    decode_pal(pal, n);
    memset(used, 0, sizeof(used));
    memset(base, 0, sizeof(base));
    for (k = 0; k < 10; k++)
        used[k] = base[k] = 1;
    used[20] = 1;                                    /* a small level's entry */
    used[255] = base[255] = 1;                       /* the null normal, used */
    CHECK(fabs(fxnvr_beta_max(used, (const int (*)[4]) n) - 50.0) < 0.5, "new: 50 degrees");
    CHECK(fxnvr_beta_max(base, (const int (*)[4]) n) < 0.5, "old: the base level's 0.35");
    /* the null normal decodes to (1, 1, 1): too short to light, not counted */
    CHECK(fxnvr_lit_deg(sqrt(3.0) / 255.0) < 0.0, "the null normal lights nothing");
    CHECK(n[255][0] == 1 && n[255][1] == 1 && n[255][2] == 1, "decoded (1, 1, 1)");
    /* a real normal at 255 (a map with its own palette) counts */
    dir_at(60.0, 90.0, d);
    texel3(d, 1.0, t);
    pal[255] = ((unsigned int) t[0] << 16) | ((unsigned int) t[1] << 8) | t[2];
    decode_pal(pal, n);
    {
        unsigned char not255[256];
        memcpy(not255, used, sizeof(not255));
        not255[255] = 0;                             /* old: 255 skipped by number */
        CHECK(fabs(fxnvr_beta_max(used, (const int (*)[4]) n) - 60.0) < 0.5, "new: 60");
        CHECK(fabs(fxnvr_beta_max(not255, (const int (*)[4]) n) - 50.0) < 0.5, "old: 50");
    }
    /* a long entry: (255, 128, 255) decodes to length 1.414 at 45 degrees and lights
     * within 53.3 degrees, 21.0 more than a unit normal's 32.3: beta 66.0 */
    {
        unsigned char one[256];
        const double l = sqrt(255.0 * 255.0 * 2.0 + 1.0) / 255.0;
        memset(one, 0, sizeof(one));
        one[7] = 1;
        pal[7] = 0xff80ffu;
        decode_pal(pal, n);
        CHECK(fabs(fxnvr_lit_deg(1.0) - 32.3171) < 1e-3, "a unit normal: 32.32");
        CHECK(fabs(fxnvr_lit_deg(l) - acos(FXNVR_XCUT / (l * 1.01)) / DEG) < 1e-9, "lit_deg");
        CHECK(fabs(fxnvr_beta_max(one, (const int (*)[4]) n)
                   - (fxnvr_texel_tilt(255, 128, 255) + fxnvr_lit_deg(l) - fxnvr_lit_deg(1.0)))
              < 1e-9, "new: the tilt widened by the length");
        CHECK(fabs(fxnvr_texel_tilt(255, 128, 255) - 45.0) < 0.01, "old: the tilt alone, 45.0");
        CHECK(fxnvr_beta_max(one, (const int (*)[4]) n) > 65.5, "new: 66.0");
    }
    /* nothing used, or only the null normal: 0 */
    memset(used, 0, sizeof(used));
    CHECK(fxnvr_beta_max(used, (const int (*)[4]) n) == 0.0, "none used");
}

/* a map's E(0) from its base-level histogram, 255 not counted; _flat's texel test;
 * a texel's tilt. Old: counting 255 (f(1/255) = 0) drags E(0) down */
TEST(map_e0_flat_and_tilt)
{
    unsigned int pal[256];
    static int n[256][4];
    unsigned long hist[256];
    double with255, e;
    int k;
    palette_of(M_NORMALS, 256, pal);
    pal[255] = 0x808080u;
    decode_pal(pal, n);
    memset(hist, 0, sizeof(hist));
    for (k = 0; k < 256; k++)
        hist[k] = 1 + (unsigned long) (k % 7);
    hist[255] = 5000;
    e = fxnvr_map_e0(hist, (const int (*)[4]) n);
    {
        double s = 0.0, w = 0.0;
        for (k = 0; k < 255; k++) {
            s += hist[k] * ind_f(n[k][2] / 255.0);
            w += hist[k];
        }
        CHECK(fabs(e - s / w) < 1e-12, "the mean over 0..254");
        with255 = (s + 5000.0 * ind_f(1.0 / 255.0)) / (w + 5000.0);
    }
    CHECK(e > 0.3 && with255 < 0.2 * e, "old: 255 counted drags it down");
    memset(hist, 0, sizeof(hist));
    CHECK(fxnvr_map_e0(hist, (const int (*)[4]) n) == 1.0, "an empty histogram: 1");
    hist[255] = 9;
    CHECK(fxnvr_map_e0(hist, (const int (*)[4]) n) == 1.0, "only 255: 1");
    /* _flat */
    CHECK(fxnvr_flat_texel(128, 128, 255), "_flat");
    CHECK(fxnvr_flat_texel(127, 129, 254), "within 1");
    CHECK(!fxnvr_flat_texel(130, 128, 255) && !fxnvr_flat_texel(128, 126, 255)
          && !fxnvr_flat_texel(128, 128, 253), "beyond 1");
    CHECK(!fxnvr_flat_texel(132, 132, 255) && !fxnvr_flat_texel(123, 123, 255),
          "a 16-bit copy (5 bits: 123 or 132) is not _flat");
    /* a tilt */
    CHECK(fabs(fxnvr_texel_tilt(128, 128, 255) - atan(sqrt(2.0) / 255.0) / DEG) < 1e-9, "flat");
    CHECK(fabs(fxnvr_texel_tilt(128, 128, 128) - acos(1.0 / sqrt(3.0)) / DEG) < 1e-9, "null");
    CHECK(fxnvr_texel_tilt(255, 128, 128) > 89.0, "on its side");
    CHECK(fxnvr_texel_tilt(128, 128, 0) > 179.0, "upside down");
}

/* the effective lobe's classes (design 3.5): each a Rayleigh tilt law (medians 10,
 * 20, 30, 40, capped at 70), E(theta) its azimuth mean of f - against the oracle's
 * effective curve for 20,000 normals of each law: E(0) and the curve within 1 LSB;
 * each class's half-width 3 degrees past the last point of its curve at 0.5 LSB or
 * more, capped at 80 (52, 73.5, 80, 80); the 256 x 256 table over it within 1 LSB per
 * texel of the oracle's curve made a table the same way, its outer ring 0, symmetric
 * (the octant's mirror images). Old: the design's single class from r12's 19.6-degree
 * law for every map, S4's flat lobe for every draw, and S5's first tables - 64 x 64,
 * tan 80 for every class */
static const double CLS_DEG[4] = { 52.0, 73.5, 80.0, 80.0 };

TEST(the_effective_classes)
{
    int c, g, i, j;
    double e0[4];
    for (c = 0; c < 4; c++) {
        double w[FXNVR_NBETA + 1], sum = 0.0, below = 0.0, worst = 0.0;
        float curve[FXNVR_CURVE_N];
        static unsigned char tab[FXNVR_CLASS_SIZE * FXNVR_CLASS_SIZE],
            ref[FXNVR_CLASS_SIZE * FXNVR_CLASS_SIZE];
        const int n = FXNVR_CLASS_SIZE;
        int nd = 0, md = 0, gz = 0, asym = 0, ring = 0;
        CHECK(fxnvr_class_median(c) == 10.0 * (c + 1), "the median");
        fxnvr_tilt_weights(c, w);
        for (j = 0; j <= FXNVR_NBETA; j++) {
            sum += w[j];
            if (fxnvr_beta_mid(j) < fxnvr_class_median(c))
                below += w[j];
        }
        CHECK(fabs(sum - 1.0) < 1e-12, "the weights sum to 1");
        CHECK(fabs(below - 0.5) < 1e-12, "half below the median");
        e0[c] = fxnvr_class_e0(c);
        CHECK(fabs(e0[c] - M_EFF[c][0]) <= 1.0 / 255.0, "E(0) within 1 LSB of the oracle's");
        fxnvr_class_curve(c, curve);
        CHECK(fabs(curve[0] - e0[c]) < 1e-6, "the curve starts at E(0)");
        for (g = 0; g < M_EFF_N; g++) {
            const double d = fabs(curve[5 * g] - M_EFF[c][g]);
            worst = d > worst ? d : worst;
        }
        CHECK(worst <= 1.0 / 255.0, "the curve within 1 LSB of the oracle's");
        for (g = 1; g < FXNVR_CURVE_N; g++)
            CHECK(curve[g] <= curve[g - 1] + 1e-6f, "the curve falls");
        CHECK(fabs(fxnvr_curve_at(curve, 12.25) - (curve[24] + 0.5 * (curve[25] - curve[24])))
              < 1e-9, "the curve between its points");
        /* the half-width: 3 degrees past the curve's last point at 0.5 LSB or more, capped
         * at 80 (the lobes' rule, design 3.5); beyond it the class rounds to 0 */
        for (g = 0; g < FXNVR_CURVE_N; g++)
            if (255.0 * curve[g] >= 0.5)
                gz = g;
        CHECK(fxnvr_class_deg(c) == CLS_DEG[c], "the class's half-width");
        CHECK(fxnvr_class_deg(c) == (0.5 * gz + 3.0 < 80.0 ? 0.5 * gz + 3.0 : 80.0),
              "3 degrees past its last 0.5 LSB, capped at 80");
        CHECK(fabs(fxnvr_R_cls(c) - tan(CLS_DEG[c] * DEG)) < 1e-12
              && fxnvr_k_cls(c) == (float) (1.0 / (2.0 * tan(CLS_DEG[c] * DEG))), "R_c, k = 1/(2 R_c)");
        /* the table against the oracle's (make_table over the oracle's curve), same side and
         * half-width */
        fxnvr_class_table(curve, c, tab);
        {
            const double R = tan(CLS_DEG[c] * DEG);
            for (j = 0; j < n; j++)
                for (i = 0; i < n; i++) {
                    const double u = (i + 0.5) * (2.0 * R / n) - R, v = (j + 0.5) * (2.0 * R / n) - R;
                    const double th = atan(sqrt(u * u + v * v)) / DEG, gg = th / 2.5;
                    const int gi = gg >= M_EFF_N - 1 ? M_EFF_N - 2 : (int) gg;
                    const double E = M_EFF[c][gi] + (gg - gi) * (M_EFF[c][gi + 1] - M_EFF[c][gi]);
                    double t = floor(255.0 * E + 0.5);
                    if (i == 0 || j == 0 || i == n - 1 || j == n - 1)
                        t = 0.0;
                    ref[j * n + i] = (unsigned char) t;
                }
        }
        for (i = 0; i < n * n; i++) {
            const int d = abs((int) tab[i] - (int) ref[i]);
            nd += d != 0;
            md = d > md ? d : md;
        }
        for (i = 0; i < n; i++)
            ring += tab[i] + tab[(n - 1) * n + i] + tab[i * n] + tab[i * n + n - 1];
        for (j = 0; j < n; j++)
            for (i = 0; i < n; i++)
                asym += tab[j * n + i] != tab[i * n + j] || tab[j * n + i] != tab[j * n + n - 1 - i]
                     || tab[j * n + i] != tab[(n - 1 - j) * n + i];
        printf("    class %d: E(0) %.6f (oracle %.6f), curve within %.2f LSB, 255 E >= 0.5 to %.1f "
               "degrees, half-width %.1f; table %dx%d: %d texels differ, at most %d\n", c, e0[c],
               M_EFF[c][0], worst * 255.0, 0.5 * gz, fxnvr_class_deg(c), n, n, nd, md);
        CHECK(md <= 1, "the table within 1 LSB per texel");
        CHECK(tab[n / 2 * n + n / 2] > 0 && ring == 0, "the outer ring 0, the middle lit");
        CHECK_EQ_I(asym, 0);
    }
    for (c = 1; c < 4; c++)
        CHECK(e0[c] < e0[c - 1], "E(0) falls with the median");
    /* the pick: the class nearest E(0), the lower on a tie; the kept E(0)s agree */
    for (c = 0; c < 4; c++) {
        CHECK_EQ_I(fxnvr_class_pick(e0[c]), c);
        CHECK_EQ_I(fxnvr_class_pick_e0(e0, e0[c] + 1e-9), c);
    }
    CHECK_EQ_I(fxnvr_class_pick(1.0), 0);
    CHECK_EQ_I(fxnvr_class_pick(0.0), 3);
    CHECK_EQ_I(fxnvr_class_pick_e0(e0, 0.5 * (e0[1] + e0[2])), 1);
    /* the oracle's own normals (r12-like, 19.6 degrees) take the 20-degree class */
    {
        unsigned int pal[256];
        static int n[256][4];
        unsigned long hist[256];
        int k;
        palette_of(M_NORMALS, 256, pal);
        decode_pal(pal, n);
        for (k = 0; k < 256; k++)
            hist[k] = 1;
        CHECK_EQ_I(fxnvr_class_pick(fxnvr_map_e0(hist, (const int (*)[4]) n)), FXNVR_CLASS_UNPAL);
    }
    /* R_c = tan 52, tan 73.5, tan 80, tan 80, k = 1/(2 R_c). Old (S5's first build): tan 80
     * and k = 0.0881634 for every class - classes 2 and 3 keep them */
    CHECK(fabs(fxnvr_R_cls(0) - 1.279942) < 1e-6 && fabs(fxnvr_k_cls(0) - 0.3906428f) < 1e-6f,
          "class 0: tan 52");
    CHECK(fabs(fxnvr_R_cls(1) - 3.375943) < 1e-6 && fabs(fxnvr_k_cls(1) - 0.1481068f) < 1e-6f,
          "class 1: tan 73.5");
    CHECK(fabs(fxnvr_R_cls(2) - 5.67128) < 1e-5 && fabs(fxnvr_k_cls(3) - 0.0881634f) < 1e-6f
          && fxnvr_k_cls(2) == fxnvr_k_cls(3), "classes 2 and 3: tan 80, the old value");
    CHECK(fxnvr_k_cls(0) > 4.0f * 0.0881634f && fxnvr_k_cls(1) > 1.5f * 0.0881634f,
          "old: tan 80 for the 10- and 20-degree classes too");
    /* old: S4's flat lobe for an incoherent draw - E at 30 degrees in class 1 against
     * the 31.4-degree lobe's f_c(30) */
    {
        float curve[FXNVR_CURVE_N];
        fxnvr_class_curve(1, curve);
        CHECK(fabs(curve[60] - ind_fc(30.0, 31.4)) > 0.1, "old: the flat lobe at 30 degrees");
    }
}

/* the class tables at their peaks (S5's review): read as the TMU reads them (fxnvs_coord
 * at k_c, bilinear at GL's texel centres) against their own curves' 255 E(theta), 0-80
 * degrees in 0.25 steps at 32 azimuths. Ours, 256 x 256 over R_c: within 0.7 LSB at 0-15
 * degrees and wherever E > 0.1 (design 3.5's bound for the lobes), the mean over 0-20
 * degrees within 0.15 LSB of the curve's. Old: the design's 64 x 64 over tan 80 (S5's
 * first build, made here by its code) - a texel 10 degrees wide at the axis, so the read
 * at a peak averages texels 7 degrees off it: the 10- and 20-degree classes 13 and 6 LSB
 * low at their peaks, 7 and 3 LSB low on average over 0-20 */
static void old_class_table(const float *curve, unsigned char *out)
{
    const int n = 64;
    const double R = tan(80.0 * DEG), step = 2.0 * R / n;
    int i, j;
    for (j = 0; j < n; j++)
        for (i = 0; i < n; i++) {
            const double u = (i + 0.5) * step - R, v = (j + 0.5) * step - R;
            int b;
            if (i == 0 || j == 0 || i == n - 1 || j == n - 1) {
                out[j * n + i] = 0;
                continue;
            }
            b = (int) (255.0 * fxnvr_curve_at(curve, fxnvr_deg(1.0 / sqrt(1.0 + u * u + v * v)))
                       + 0.5);
            out[j * n + i] = (unsigned char) (b < 0 ? 0 : b > 255 ? 255 : b);
        }
}

struct clerr { double w15, wE, bias20; };

static struct clerr class_err(const unsigned char *tab, int n, float k, const float *curve)
{
    struct clerr e = { 0.0, 0.0, 0.0 };
    double bs = 0.0;
    int a, p, bn = 0;
    for (a = 0; a <= 320; a++) {
        const double th = 0.25 * a, ex = 255.0 * fxnvr_curve_at(curve, th);
        for (p = 0; p < 32; p++) {
            double H[3], d;
            float hf[3], cc[4];
            dir_at(th, 11.25 * p + 2.0, H);
            hf[0] = (float) H[0];
            hf[1] = (float) H[1];
            hf[2] = (float) H[2];
            fxnvs_coord(hf, k, cc);
            d = tmu_read(tab, n, cc) - ex;
            if (th <= 15.0 && fabs(d) > e.w15)
                e.w15 = fabs(d);
            if (ex > 25.5 && fabs(d) > e.wE)
                e.wE = fabs(d);
            if (th < 20.0) {
                bs += d;
                bn++;
            }
        }
    }
    e.bias20 = bs / bn;
    return e;
}

TEST(the_class_tables_resolve_their_peaks)
{
    static unsigned char tab[FXNVR_CLASS_SIZE * FXNVR_CLASS_SIZE], old[64 * 64];
    int c;
    for (c = 0; c < 4; c++) {
        float curve[FXNVR_CURVE_N];
        struct clerr e, o;
        fxnvr_class_curve(c, curve);
        fxnvr_class_table(curve, c, tab);
        old_class_table(curve, old);
        e = class_err(tab, FXNVR_CLASS_SIZE, fxnvr_k_cls(c), curve);
        o = class_err(old, 64, (float) (1.0 / (2.0 * tan(80.0 * DEG))), curve);
        printf("    class %d (E(0) %5.1f LSB): within %.2f LSB at 0-15 degrees, %.2f where E > 0.1, "
               "0-20 mean %+.2f; old 64x64 over tan 80: %5.2f, %5.2f, %+.2f\n",
               c, 255.0 * curve[0], e.w15, e.wE, e.bias20, o.w15, o.wE, o.bias20);
        CHECK(e.w15 <= 0.7 && e.wE <= 0.7, "within 0.7 LSB at the peak and where E > 0.1");
        CHECK(fabs(e.bias20) <= 0.15, "the 0-20 degree mean within 0.15 LSB");
        if (c == 0)
            CHECK(o.w15 > 12.0 && o.bias20 < -6.0, "old: the 10-degree class 13 LSB low at its peak");
        if (c == 1)
            CHECK(o.w15 > 5.0 && o.bias20 < -2.5, "old: the 20-degree class 6 LSB low");
    }
}

/* ---- the cull against nvref ---------------------------------------------------------- */

struct cdraw {
    int nv;                         /* vertices */
    unsigned int count;             /* indices */
    float h[500][4];                /* H per vertex slot (stride 16) */
    unsigned short idx[1500];
    unsigned char mask[500];
    unsigned int lo, hi, nref;
    double h0[3];                   /* the direction the draw was made around */
};

/* the largest x = N.H (expanded, exact) over the referenced vertices for normal t (a
 * texel triple, fractional for a blend), and where */
static double cd_maxx(const struct cdraw *D, const double *t, int *at)
{
    double best = -1e30, N[3];
    unsigned int i;
    N[0] = (2.0 * t[0] - 255.0) / 255.0;
    N[1] = (2.0 * t[1] - 255.0) / 255.0;
    N[2] = (2.0 * t[2] - 255.0) / 255.0;
    for (i = 0; i <= D->hi - D->lo; i++) {
        const float *H = D->h[D->lo + i];
        double l, x, c[3];
        if (!D->mask[i])
            continue;
        l = sqrt((double) H[0] * H[0] + (double) H[1] * H[1] + (double) H[2] * H[2]);
        if (!(l > 0.0))
            continue;
        c[0] = (2.0 * floor(128.0 + 127.0 * H[0] / l + 0.5) - 255.0) / 255.0;
        c[1] = (2.0 * floor(128.0 + 127.0 * H[1] / l + 0.5) - 255.0) / 255.0;
        c[2] = (2.0 * floor(128.0 + 127.0 * H[2] / l + 0.5) - 255.0) / 255.0;
        x = N[0] * c[0] + N[1] * c[1] + N[2] * c[2];
        if (x > best) {
            best = x;
            *at = (int) (D->lo + i);
        }
    }
    return best;
}

/* does nvref light normal t at vertex v's H (its cube texel, and variants of it within
 * one step a bilinear blend reads)? */
static int cd_lit(const nvr_state *s, const struct cdraw *D, const double *t, int v)
{
    double H[3], c[3];
    int r;
    H[0] = D->h[v][0];
    H[1] = D->h[v][1];
    H[2] = D->h[v][2];
    for (r = 0; r < 4; r++) {
        cube_texel(H, r ? 1 : 0, c);
        if (ref_F(s, t, c) > 0.0f)
            return 1;
    }
    for (r = 0; r < 2; r++) {      /* and the 32 x 32 cube's read, both encodings */
        cube_read(r, H, c);
        if (ref_F(s, t, c) > 0.0f)
            return 1;
    }
    return 0;
}

/* the cull asserted for a random set of draws: wherever the decision culls, nvref
 * lights no used entry (nor a blend of two) at any referenced vertex's H, nor at the
 * H inside a triangle of them. Each kind also builds the draw an old rule culls
 * where nvref lights (or, for a zero or NaN H, where the cube read is undefined) */
enum { K_PLAIN, K_UNSAMPLED, K_MIP, K_I255, K_BADH, K_LONG, K_FLAT, K_EDGE, K_NKIND };
static const char *const K_NAME[K_NKIND] = { "plain", "far H unsampled", "small-level entry",
    "index 255 real", "zero or NaN H", "long entry", "_flat", "far H at the edge" };

/* h0 turned by a degrees towards direction nd, in their plane */
static void toward(const float *h0, const double *nd, double a, double *o)
{
    double u[3], d = nd[0] * h0[0] + nd[1] * h0[1] + nd[2] * h0[2], l;
    int i;
    for (i = 0; i < 3; i++)
        u[i] = nd[i] - d * h0[i];
    l = sqrt(u[0] * u[0] + u[1] * u[1] + u[2] * u[2]);
    for (i = 0; i < 3; i++)
        o[i] = cos(a * DEG) * h0[i] + sin(a * DEG) * u[i] / l;
}

static struct cdraw cd;

TEST(the_cull_never_fires_where_nvref_lights)
{
    static unsigned char tx[256][3];
    static int n[256][4];
    unsigned int pal[256];
    unsigned char used[256], base[256];
    nvr_state s;
    int trial, ntrial = 800, k, kind, edge_in = 0, edge_in_culled = 0;
    int culls[K_NKIND] = { 0 }, viol = 0, oldfire[K_NKIND] = { 0 }, oldlit[K_NKIND] = { 0 };
    int checks = 0, badh_culled = 0, kinds_run[K_NKIND] = { 0 };
    ref_bad = 0;
    gl_P4(&s);
    rng_seed(20261223);
    for (trial = 0; trial < ntrial; trial++) {
        double th0, ph0, spread, beta, oldbeta = -1.0, d[3];
        int extra = -1, far = -1, sampled[500], ub = 8 + rng_int(48), i;
        unsigned int c;
        struct fxnvr_an an;
        struct fxnvr_dec dec;
        kind = trial % K_NKIND;
        kinds_run[kind]++;
        /* the palette: a 0-15 degree law in the used entries, the rest anything */
        for (k = 0; k < 256; k++) {
            dir_at(rng_unit() < 0.5 ? 15.0 * rng_unit() : 80.0 * rng_unit(), 360.0 * rng_unit(), d);
            texel3(d, 1.0, tx[k]);
        }
        tx[255][0] = tx[255][1] = tx[255][2] = 128;
        memset(used, 0, sizeof(used));
        for (i = 0; i < ub; i++) {
            k = rng_int(255);
            dir_at(15.0 * rng_unit(), 360.0 * rng_unit(), d);
            texel3(d, 1.0, tx[k]);
            used[k] = 1;
        }
        used[255] = 1;                               /* the null normal, used */
        memcpy(base, used, sizeof(base));
        th0 = 40.0 + 80.0 * rng_unit();
        ph0 = 360.0 * rng_unit();
        spread = 8.0 * rng_unit();
        if (kind == K_MIP || kind == K_I255 || kind == K_LONG) {
            /* an entry tilted towards H0 that the old rule does not count (or, long,
             * counts by its tilt alone), at an angle from H0 it lights - 20-28 degrees
             * for a unit normal (it lights within 32.3), 36-43 for one 1.2-1.4 long
             * (within 44.7-52.4); the old beta's t then exceeds the 2-degree spread */
            const double tilt = kind == K_LONG ? 45.0 : 30.0 + 20.0 * rng_unit();
            extra = kind == K_I255 ? 255 : rng_int(255);
            while (kind != K_I255 && used[extra])
                extra = rng_int(255);
            dir_at(tilt, ph0, d);
            texel3(d, kind == K_LONG ? 1.2 + 0.2 * rng_unit() : 1.0, tx[extra]);
            used[extra] = 1;
            th0 = tilt + (kind == K_LONG ? 36.0 + 7.0 * rng_unit() : 20.0 + 8.0 * rng_unit());
            spread = 2.0 * rng_unit();
        }
        if (kind == K_EDGE) {
            /* the largest tilt, 15 degrees, at H0's azimuth and 1 % long (a texel's
             * rounding): the H that comes nearest it is put at the cull's edge */
            extra = rng_int(255);
            while (used[extra])
                extra = rng_int(255);
            dir_at(15.0, ph0, d);
            texel3(d, 1.01, tx[extra]);
            used[extra] = 1;
            th0 = 60.0 + 30.0 * rng_unit();
            spread = rng_unit();
        }
        if (kind == K_FLAT) {
            for (k = 0; k < 256; k++)
                tx[k][0] = tx[k][1] = 128, tx[k][2] = 255;
            memset(used, 0, sizeof(used));
            used[0] = 1;
            memcpy(base, used, sizeof(base));
        }
        palette_of((const unsigned char (*)[3]) tx, 256, pal);
        decode_pal(pal, n);
        if (kind == K_FLAT)
            beta = fxnvr_texel_tilt(128, 128, 255);
        else
            beta = fxnvr_beta_max(used, (const int (*)[4]) n);
        if (kind == K_MIP)
            oldbeta = fxnvr_beta_max(base, (const int (*)[4]) n);     /* old: one level */
        else if (kind == K_I255) {
            unsigned char u2[256];
            memcpy(u2, used, sizeof(u2));
            u2[255] = 0;                                              /* old: 255 by number */
            oldbeta = fxnvr_beta_max(u2, (const int (*)[4]) n);
        }
        else if (kind == K_LONG || kind == K_EDGE) {
            oldbeta = 0.0;                                            /* old: the tilt alone */
            for (k = 0; k < 256; k++)
                if (used[k] && fxnvr_lit_deg(sqrt((double) n[k][0] * n[k][0] + (double) n[k][1]
                    * n[k][1] + (double) n[k][2] * n[k][2]) / 255.0) >= 0.0)
                    oldbeta = fxnvr_texel_tilt(tx[k][0], tx[k][1], tx[k][2]) > oldbeta
                            ? fxnvr_texel_tilt(tx[k][0], tx[k][1], tx[k][2]) : oldbeta;
        }
        /* the draw: 33-500 vertices around H0, lengths 0.5-2 */
        cd.nv = 33 + rng_int(468);
        cd.count = (unsigned int) (cd.nv + rng_int(2 * cd.nv));
        dir_at(th0, ph0, cd.h0);
        for (i = 0; i < cd.nv; i++) {
            const double l = 0.5 + 1.5 * rng_unit();
            turn(cd.h0, spread * rng_unit(), 2.0 * PI_D * rng_unit(), d);
            cd.h[i][0] = (float) (l * d[0]);
            cd.h[i][1] = (float) (l * d[1]);
            cd.h[i][2] = (float) (l * d[2]);
            cd.h[i][3] = 1.0f;
        }
        for (c = 0; c < cd.count; c++)
            cd.idx[c] = (unsigned short) (c < (unsigned int) cd.nv ? c : rng_int(cd.nv));
        for (c = cd.count - 1; c > 0; c--) {         /* shuffled */
            const int j = rng_int((int) c + 1);
            const unsigned short t = cd.idx[c];
            cd.idx[c] = cd.idx[j];
            cd.idx[j] = t;
        }
        memset(sampled, 0, sizeof(sampled));
        for (c = 0; c < 32; c++)
            sampled[cd.idx[(unsigned int) (((unsigned long long) c * cd.count) / 32u)]] = 1;
        for (c = 0; c < cd.count && far < 0; c++)
            if (!sampled[cd.idx[c]])
                far = cd.idx[c];
        if (kind == K_UNSAMPLED && far >= 0) {
            /* the H a used entry lights, at an index the samples miss */
            for (k = 0; k < 255 && !used[k]; k++)
                ;
            d[0] = n[k][0];
            d[1] = n[k][1];
            d[2] = n[k][2];
            cd.h[far][0] = (float) (d[0] / 255.0);
            cd.h[far][1] = (float) (d[1] / 255.0);
            cd.h[far][2] = (float) (d[2] / 255.0);
        }
        if (kind == K_BADH && far >= 0) {
            if (trial & 1)
                cd.h[far][0] = cd.h[far][1] = cd.h[far][2] = 0.0f;
            else {
                const float inf = (float) (1e30 * 1e30);
                cd.h[far][1] = inf - inf;
            }
        }
        if (kind == K_EDGE && far >= 0) {
            /* at the edge, from the H0 the samples give: (i) 0.3 degrees inside the cull's
             * t; (ii) 0.3 inside the old rule's - the design's first text: the tilt alone
             * and 31.4 with no margin - where the 1 % long entry lights it */
            float h0e[3];
            double nd[3], th0e, a, v[3];
            fxnvr_mean((const unsigned char *) cd.h, 16, (const unsigned char *) cd.idx, 2,
                       cd.count, h0e);
            th0e = fxnvr_deg((double) h0e[2]);
            nd[0] = n[extra][0];
            nd[1] = n[extra][1];
            nd[2] = n[extra][2];
            if (!(trial & 8)) {
                a = fxnvr_cull_t(th0e, beta) - 0.3;
                edge_in++;
            }
            else
                a = th0e - oldbeta - FXNVS_F_CUT - 0.3;
            toward(h0e, nd, a, v);
            cd.h[far][0] = (float) v[0];
            cd.h[far][1] = (float) v[1];
            cd.h[far][2] = (float) v[2];
        }
        fxnvr_range((const unsigned char *) cd.idx, 2, cd.count, &cd.lo, &cd.hi);
        cd.nref = fxnvr_mark((const unsigned char *) cd.idx, 2, cd.count, cd.lo,
                             cd.hi - cd.lo + 1, cd.mask);
        fxnvr_analyse((const unsigned char *) cd.h, 16, (const unsigned char *) cd.idx, 2,
                      cd.count, cd.mask, cd.lo, cd.hi - cd.lo + 1, cd.nref, 1, beta, &an);
        fxnvr_decide(kind == K_FLAT ? FXNVR_SRC_FLAT : FXNVR_SRC_PAL, 1, 0, &an, 1, &dec);
        if (dec.map == FXNVR_MAP_CULL) {
            /* new: every used entry and blends of two, every referenced H */
            culls[kind]++;
            edge_in_culled += kind == K_EDGE && !(trial & 8);
            badh_culled += an.bad;
            for (k = 0; k < 256; k++) {
                double t[3];
                int at = -1, k2;
                if (!used[k])
                    continue;
                t[0] = tx[k][0];
                t[1] = tx[k][1];
                t[2] = tx[k][2];
                if (cd_maxx(&cd, t, &at) > -1e29 && at >= 0) {
                    checks++;
                    viol += cd_lit(&s, &cd, t, at);
                }
                k2 = rng_int(256);
                if (used[k2]) {
                    const double w = rng_unit();
                    double tb[3];
                    tb[0] = w * tx[k][0] + (1 - w) * tx[k2][0];
                    tb[1] = w * tx[k][1] + (1 - w) * tx[k2][1];
                    tb[2] = w * tx[k][2] + (1 - w) * tx[k2][2];
                    if (cd_maxx(&cd, tb, &at) > -1e29 && at >= 0) {
                        checks++;
                        viol += cd_lit(&s, &cd, tb, at);
                    }
                }
            }
            /* the H inside a triangle of three referenced vertices */
            for (i = 0; i < 12; i++) {
                const int a = cd.idx[rng_int((int) cd.count)], b = cd.idx[rng_int((int) cd.count)];
                const int e = cd.idx[rng_int((int) cd.count)];
                double w0 = rng_unit(), w1 = rng_unit() * (1 - w0), w2 = 1 - w0 - w1, H[3], cc[3],
                    cr[2][3];
                int q;
                for (q = 0; q < 3; q++)
                    H[q] = w0 * cd.h[a][q] + w1 * cd.h[b][q] + w2 * cd.h[e][q];
                cube_texel(H, 1, cc);
                cube_read(0, H, cr[0]);
                cube_read(1, H, cr[1]);
                for (k = 0; k < 256; k++)
                    if (used[k]) {
                        double t[3];
                        t[0] = tx[k][0];
                        t[1] = tx[k][1];
                        t[2] = tx[k][2];
                        checks++;
                        viol += ref_F(&s, t, cc) > 0.0f || ref_F(&s, t, cr[0]) > 0.0f
                             || ref_F(&s, t, cr[1]) > 0.0f;
                    }
            }
        }
        /* the old rules: does one cull here, and does nvref light it? */
        {
            int old = 0;
            if (kind == K_UNSAMPLED) {
                /* old: the samples alone - the spread over the 32 sampled vertices */
                unsigned char smask[500];
                const double t = fxnvr_cull_t(an.theta0, beta);
                int b0, c0, u0;
                memset(smask, 0, sizeof(smask));
                for (c = 0; c < 32; c++)
                    smask[cd.idx[(unsigned int) (((unsigned long long) c * cd.count) / 32u)]
                          - cd.lo] = 1;
                if (an.nsamp && t > 0.0) {
                    fxnvr_spread((const unsigned char *) cd.h, 16, smask, cd.lo,
                                 cd.hi - cd.lo + 1, an.h0, 0.0f,
                                 (float) (cos(t * DEG) * cos(t * DEG)), &b0, &c0, &u0);
                    old = u0;
                }
            }
            else if (kind == K_EDGE) {
                /* old: the tilt alone, no margin */
                const double t = an.theta0 - oldbeta - FXNVS_F_CUT;
                int b0, c0, u0;
                if (an.nsamp && t > 0.0) {
                    fxnvr_spread((const unsigned char *) cd.h, 16, cd.mask, cd.lo,
                                 cd.hi - cd.lo + 1, an.h0, 0.0f,
                                 (float) (cos(t * DEG) * cos(t * DEG)), &b0, &c0, &u0);
                    old = u0;
                }
            }
            else if (kind == K_MIP || kind == K_I255 || kind == K_LONG) {
                struct fxnvr_an a2;
                fxnvr_analyse((const unsigned char *) cd.h, 16, (const unsigned char *) cd.idx, 2,
                              cd.count, cd.mask, cd.lo, cd.hi - cd.lo + 1, cd.nref, 1, oldbeta,
                              &a2);
                old = a2.cull;
            }
            else if (kind == K_BADH && an.nsamp) {
                /* old: a naive test - "out when d^2 < c^2 l^2 or d < 0" - lets a NaN
                 * (every compare false) and a zero H (0 < 0 false) through */
                const double t = fxnvr_cull_t(an.theta0, beta);
                const float c2 = (float) (cos(t * DEG) * cos(t * DEG));
                unsigned int v;
                old = t > 0.0;
                for (v = 0; v <= cd.hi - cd.lo && old; v++) {
                    const float *H = cd.h[cd.lo + v];
                    float dd, l2;
                    if (!cd.mask[v])
                        continue;
                    dd = an.h0[0] * H[0] + an.h0[1] * H[1] + an.h0[2] * H[2];
                    l2 = H[0] * H[0] + H[1] * H[1] + H[2] * H[2];
                    if (dd * dd < c2 * l2 || dd < 0.0f)
                        old = 0;
                }
            }
            if (old && dec.map != FXNVR_MAP_CULL) {
                oldfire[kind]++;
                if (kind == K_BADH)
                    oldlit[kind]++;          /* the cube's read of a zero or NaN H is undefined */
                else {
                    int lit = 0;
                    for (k = 0; k < 256 && !lit; k++) {
                        double t[3];
                        int at = -1;
                        if (!used[k])
                            continue;
                        t[0] = tx[k][0];
                        t[1] = tx[k][1];
                        t[2] = tx[k][2];
                        if (cd_maxx(&cd, t, &at) > FXNVR_XCUT && at >= 0 && cd_lit(&s, &cd, t, at))
                            lit = 1;
                    }
                    oldlit[kind] += lit;
                }
            }
        }
    }
    for (kind = 0; kind < K_NKIND; kind++)
        printf("    %-18s %3d draws, %3d culled; an old rule culls %3d of the rest, %s %3d of "
               "those\n", K_NAME[kind], kinds_run[kind], culls[kind], oldfire[kind],
               kind == K_BADH ? "undefined H in" : "nvref lights", oldlit[kind]);
    printf("    far H 0.3 degrees inside the cull's edge: %d of %d culled\n", edge_in_culled,
           edge_in);
    printf("    %d nvref checks in the culled draws, %d lit\n", checks, viol);
    CHECK_EQ_I(ref_bad, 0);
    CHECK_EQ_I(viol, 0);
    CHECK_EQ_I(badh_culled, 0);
    CHECK(checks > 20000, "enough checks");
    CHECK(culls[K_PLAIN] > 20 && culls[K_FLAT] > 20, "culls happen");
    /* the kinds whose draw holds an H a used entry lights, or a bad H: never culled */
    CHECK(culls[K_UNSAMPLED] == 0 && culls[K_MIP] == 0 && culls[K_I255] == 0
          && culls[K_LONG] == 0 && culls[K_BADH] == 0, "new: none of them culled");
    CHECK(culls[K_EDGE] == edge_in_culled, "new: no edge draw of the old rule's culled");
    CHECK(oldfire[K_UNSAMPLED] > 0 && oldlit[K_UNSAMPLED] > 0, "old: the samples alone cull lit");
    CHECK(oldfire[K_MIP] > 0 && oldlit[K_MIP] > 0, "old: the base level's beta culls lit");
    CHECK(oldfire[K_I255] > 0 && oldlit[K_I255] > 0, "old: 255 by number culls lit");
    CHECK(oldfire[K_LONG] > 0 && oldlit[K_LONG] > 0, "old: the tilt alone culls lit");
    CHECK(oldfire[K_BADH] > 0, "old: a naive test culls a zero or NaN H");
    CHECK(edge_in_culled > edge_in / 2, "new: culled with the far H inside the edge");
    CHECK(oldfire[K_EDGE] > 0 && oldlit[K_EDGE] > 0, "old: no margin, the tilt alone, culls lit");
}

/* the cull's 2-degree margin against that cube where its error is largest - an H in the
 * last half texel of a face's edge (0.02 to 0.49 texel inside, 48 places along each edge
 * of the five faces above the surface, 34 to 88 degrees from z) - for one used normal at
 * the cull's own edge (in H's azimuth, 31.9 to 34.9 degrees short of H in 0.25 steps, and
 * its texel's neighbours within one step): a draw of three vertices at H, decided by
 * fxnvr_analyse and fxnvr_decide over that map's beta_max. Wherever the decision culls,
 * nvref fed either encoding's cube read lights nothing. Old: cube_texel's continuous model
 * (the cube read at H's own direction) lights no normal that a 1-degree margin culls, so
 * the random test above could not tell a margin of 1 from 2 (the review's mutant, margin
 * 1, survived it); with the 32 x 32 read hundreds are lit there */
TEST(the_cull_against_doom3s_cube)
{
    static const double DEPTH[] = { 0.02, 0.12, 0.25, 0.38, 0.49 };
    static const unsigned short idx[3] = { 0, 1, 2 };
    static float h[3][4];
    static int nn[256][4];
    unsigned char used[256], mask[3];
    nvr_state s;
    int f, ed, p, dpi, nH = 0, near = 0, culled = 0, lit[2] = { 0, 0 }, m1[2] = { 0, 0 }, m1old = 0;
    cube_make();
    gl_P4(&s);
    ref_bad = 0;
    memset(used, 0, sizeof(used));
    used[0] = 1;
    for (f = 0; f < 5; f++)                 /* not -z: H below the surface */
        for (ed = 0; ed < 4; ed++)
            for (p = 0; p < 48; p++)
                for (dpi = 0; dpi < 5; dpi++) {
                    const double in = 1.0 - DEPTH[dpi] * 2.0 / CUBE_N, along = -1.0 + (p + 0.5) / 24.0;
                    const double sc = ed == 0 ? in : ed == 1 ? -in : along;
                    const double tc = ed == 2 ? in : ed == 3 ? -in : along;
                    double H[3], l, th, ph, bt, c[2][3], co[3];
                    int k, e;
                    cube_face_dir(f, sc, tc, H);
                    l = sqrt(H[0] * H[0] + H[1] * H[1] + H[2] * H[2]);
                    for (k = 0; k < 3; k++)
                        H[k] /= l;
                    th = acos(H[2]) / DEG;
                    if (th < 34.0 || th > 88.0)
                        continue;
                    nH++;
                    ph = atan2(H[1], H[0]) / DEG;
                    for (e = 0; e < 2; e++)
                        cube_read(e, H, c[e]);
                    cube_texel(H, 0, co);
                    for (k = 0; k < 3; k++) {
                        h[k][0] = (float) H[0];
                        h[k][1] = (float) H[1];
                        h[k][2] = (float) H[2];
                        h[k][3] = 1.0f;
                    }
                    for (bt = th - 34.9; bt <= th - 31.9 + 1e-9; bt += 0.25) {
                        double base[3];
                        int dr, dg, db;
                        if (bt < 0.0)
                            continue;
                        dir_at(bt, ph, base);
                        for (dr = -1; dr <= 1; dr++)
                            for (dg = -1; dg <= 1; dg++)
                                for (db = 0; db <= 1; db++) {
                                    struct fxnvr_an an;
                                    struct fxnvr_dec dec;
                                    unsigned int lo, hi, nref;
                                    double t0[3], N[3], x, beta;
                                    int tr[3], go = 0;
                                    tr[0] = texel_of(base[0]) + dr;
                                    tr[1] = texel_of(base[1]) + dg;
                                    tr[2] = texel_of(base[2]) + db;
                                    if (tr[2] > 255)
                                        tr[2] = 255;
                                    for (k = 0; k < 3; k++) {
                                        N[k] = (2.0 * tr[k] - 255.0) / 255.0;
                                        t0[k] = tr[k];
                                        nn[0][k] = 2 * tr[k] - 255;
                                    }
                                    for (e = 0; e < 3; e++) {
                                        const double *cc = e < 2 ? c[e] : co;
                                        x = N[0] * (2.0 * cc[0] / 255.0 - 1.0)
                                          + N[1] * (2.0 * cc[1] / 255.0 - 1.0)
                                          + N[2] * (2.0 * cc[2] / 255.0 - 1.0);
                                        go |= x > FXNVR_XCUT - 1e-4;
                                    }
                                    if (!go)
                                        continue;       /* no read comes near f's cut-off */
                                    near++;
                                    beta = fxnvr_beta_max(used, (const int (*)[4]) nn);
                                    fxnvr_range((const unsigned char *) idx, 2, 3, &lo, &hi);
                                    nref = fxnvr_mark((const unsigned char *) idx, 2, 3, lo,
                                                      hi - lo + 1, mask);
                                    fxnvr_analyse((const unsigned char *) h, 16,
                                                  (const unsigned char *) idx, 2, 3, mask, lo,
                                                  hi - lo + 1, nref, 1, beta, &an);
                                    fxnvr_decide(FXNVR_SRC_PAL, 1, 0, &an, 1, &dec);
                                    /* the test's own 1-degree rule: what the cube's error
                                     * must stay inside */
                                    if (an.theta0 - beta - (FXNVS_F_CUT + 1.0) > 0.0) {
                                        for (e = 0; e < 2; e++)
                                            m1[e] += ref_F(&s, t0, c[e]) > 0.0f;
                                        m1old += ref_F(&s, t0, co) > 0.0f;
                                    }
                                    if (dec.map != FXNVR_MAP_CULL)
                                        continue;
                                    culled++;
                                    for (e = 0; e < 2; e++)
                                        lit[e] += ref_F(&s, t0, c[e]) > 0.0f;
                                }
                    }
                }
    printf("    %d H at face edges, %d normal x H pairs near f's cut-off, %d culled: nvref lights "
           "%d (rounded cube), %d (truncated); a 1-degree margin would cull %d and %d lit pairs, "
           "the continuous model %d\n", nH, near, culled, lit[0], lit[1], m1[0], m1[1], m1old);
    CHECK_EQ_I(ref_bad, 0);
    CHECK(nH >= 2500 && near >= 50000, "the sweep's reach");
    CHECK(lit[0] == 0 && lit[1] == 0, "no culled pair lit through the 32 x 32 cube");
    CHECK(m1[0] >= 200, "the cube's error is real: a 1-degree margin culls lit pairs");
    CHECK_EQ_I(m1old, 0);     /* old: the continuous model cannot see it */
}

/* an unpaletted map other than _flat is never culled: the decision asks no cull test
 * for it (fxnvsetup.h fxnvr_decide_now: cullable only for a paletted map or _flat) and
 * maps it to the 20-degree class. Old: beta 0 for an unpaletted map culls H0 at 70
 * degrees - where nvref lights a 60-degree texel */
TEST(an_unpaletted_map_is_never_culled)
{
    static float h[64][3];
    static unsigned short idx[64];
    unsigned char mask[64];
    struct fxnvr_an an, old;
    struct fxnvr_dec d;
    nvr_state s;
    double H0[3], N[3], t0[3], c[3];
    int i;
    unsigned int lo, hi, nref;
    ref_bad = 0;
    gl_P4(&s);
    dir_at(70.0, 0.0, H0);
    for (i = 0; i < 64; i++) {
        double v[3];
        turn(H0, 1.0, 0.1 * i, v);
        h[i][0] = (float) v[0];
        h[i][1] = (float) v[1];
        h[i][2] = (float) v[2];
        idx[i] = (unsigned short) i;
    }
    fxnvr_range((const unsigned char *) idx, 2, 64, &lo, &hi);
    nref = fxnvr_mark((const unsigned char *) idx, 2, 64, lo, hi - lo + 1, mask);
    fxnvr_analyse((const unsigned char *) h, 12, (const unsigned char *) idx, 2, 64, mask, lo,
                  hi - lo + 1, nref, 0, 180.0, &an);
    CHECK(an.nsamp == 32 && an.coherent && !an.cull, "new: no cull test asked");
    fxnvr_decide(FXNVR_SRC_OTHER, 1, 0, &an, 3, &d);
    CHECK(d.map == FXNVR_MAP_EFF && d.cls == FXNVR_CLASS_UNPAL && d.why == FXNVR_EFF_UNPAL,
          "the 20-degree class");
    /* old: as a map with beta 0 */
    fxnvr_analyse((const unsigned char *) h, 12, (const unsigned char *) idx, 2, 64, mask, lo,
                  hi - lo + 1, nref, 1, 0.0, &old);
    CHECK(old.cull, "old: culled");
    dir_at(60.0, 0.0, N);
    for (i = 0; i < 3; i++)
        t0[i] = texel_of(N[i]);
    cube_texel(H0, 0, c);
    CHECK(ref_F(&s, t0, c) > 0.5f, "old: nvref lights a 60-degree texel at 70 degrees");
    CHECK_EQ_I(ref_bad, 0);
}

/* the decision's order: zero, cull, _flat, unpaletted, incoherent or no direction,
 * the pick (beyond 75: far), no second TMU (one), else the ratio. Old: S4 drew every
 * P4 of the ratio mode by S1's zero rule (fxnvr_p4_rule), and the flat mode the
 * 31.4-degree lobe whatever the map */
TEST(the_decision)
{
    struct fxnvr_an an;
    struct fxnvr_dec d;
    memset(&an, 0, sizeof(an));
    an.nsamp = 32;
    an.coherent = 1;
    an.h0[0] = (float) sin(40.0 * DEG);
    an.h0[2] = (float) cos(40.0 * DEG);
    an.theta0 = 40.0;
    fxnvr_decide(FXNVR_SRC_PAL, 1, 0, &an, 2, &d);
    CHECK(d.map == FXNVR_MAP_RATIO && d.lobe == 2 && d.shift == 2, "40: the 60-degree lobe x2");
    CHECK(d.h0[0] == an.h0[0] && d.h0[2] == an.h0[2] && d.theta0 == 40.0, "H0 kept");
    fxnvr_decide(FXNVR_SRC_PAL, 0, 0, &an, 2, &d);
    CHECK(d.map == FXNVR_MAP_EFF && d.why == FXNVR_EFF_ONE && d.cls == 2, "one TMU: effective");
    an.coherent = 0;
    fxnvr_decide(FXNVR_SRC_PAL, 1, 0, &an, 2, &d);
    CHECK(d.map == FXNVR_MAP_EFF && d.why == FXNVR_EFF_INCOH && d.cls == 2, "incoherent");
    an.coherent = 1;
    an.nsamp = 0;
    fxnvr_decide(FXNVR_SRC_PAL, 1, 0, &an, 2, &d);
    CHECK(d.map == FXNVR_MAP_EFF && d.why == FXNVR_EFF_INCOH, "no direction");
    an.nsamp = 32;
    an.h0[0] = (float) sin(76.0 * DEG);
    an.h0[2] = (float) cos(76.0 * DEG);
    fxnvr_decide(FXNVR_SRC_PAL, 1, 0, &an, 2, &d);
    CHECK(d.map == FXNVR_MAP_EFF && d.why == FXNVR_EFF_FAR && d.lobe == 0 && d.shift == 0,
          "76: far");
    an.h0[0] = (float) sin(70.0 * DEG);
    an.h0[2] = (float) cos(70.0 * DEG);
    fxnvr_decide(FXNVR_SRC_PAL, 1, 0, &an, 2, &d);
    CHECK(d.map == FXNVR_MAP_RATIO && d.lobe == 3 && d.shift == 4, "70: x4");
    fxnvr_decide(FXNVR_SRC_FLAT, 1, 0, &an, 2, &d);
    CHECK(d.map == FXNVR_MAP_FLAT && d.lobe == FXNVS_LOBE_FLAT, "_flat: the true lobe");
    fxnvr_decide(FXNVR_SRC_OTHER, 1, 0, &an, 2, &d);
    CHECK(d.map == FXNVR_MAP_EFF && d.cls == FXNVR_CLASS_UNPAL && d.why == FXNVR_EFF_UNPAL,
          "unpaletted");
    an.cull = 1;
    fxnvr_decide(FXNVR_SRC_PAL, 1, 0, &an, 2, &d);
    CHECK_EQ_I(d.map, FXNVR_MAP_CULL);
    fxnvr_decide(FXNVR_SRC_FLAT, 1, 0, &an, 2, &d);
    CHECK_EQ_I(d.map, FXNVR_MAP_CULL);
    fxnvr_decide(FXNVR_SRC_PAL, 1, 1, &an, 2, &d);
    CHECK_EQ_I(d.map, FXNVR_MAP_ZERO);                     /* zero before cull */
    /* a run with no readable call: the texture's mapping, never culled, never the ratio */
    fxnvr_decide_tex(FXNVR_SRC_PAL, 0, 3, &d);
    CHECK(d.map == FXNVR_MAP_EFF && d.why == FXNVR_EFF_INCOH && d.cls == 3, "no call: effective");
    fxnvr_decide_tex(FXNVR_SRC_FLAT, 0, 3, &d);
    CHECK_EQ_I(d.map, FXNVR_MAP_FLAT);
    fxnvr_decide_tex(FXNVR_SRC_OTHER, 0, 3, &d);
    CHECK(d.map == FXNVR_MAP_EFF && d.cls == FXNVR_CLASS_UNPAL, "no call, unpaletted");
    fxnvr_decide_tex(FXNVR_SRC_PAL, 1, 3, &d);
    CHECK_EQ_I(d.map, FXNVR_MAP_ZERO);
    /* old: S4's flat mode took the 31.4-degree lobe for every map - the decision's
     * lobe for a paletted, coherent H0 at 40 degrees is the 60-degree one (above) */
    CHECK(fxnvs_lobe_deg(2) == 60.0 && fxnvs_lobe_deg(FXNVS_LOBE_FLAT) == 31.4, "the lobes");
}

/* the analysis end to end on one draw: H0 from the samples, theta0, the spread pass
 * with the cull's t from beta */
TEST(the_analysis)
{
    static float h[100][3];
    static unsigned char idx[300];
    unsigned char mask[100];
    struct fxnvr_an an;
    double H0[3], v[3];
    int i;
    unsigned int lo, hi, nref;
    dir_at(80.0, 30.0, H0);
    for (i = 0; i < 100; i++) {
        turn(H0, 4.0, 0.7 * i, v);
        h[i][0] = (float) v[0];
        h[i][1] = (float) v[1];
        h[i][2] = (float) v[2];
    }
    for (i = 0; i < 300; i++)
        idx[i] = (unsigned char) ((i * 37) % 100);
    fxnvr_range(idx, 1, 300, &lo, &hi);
    nref = fxnvr_mark(idx, 1, 300, lo, hi - lo + 1, mask);
    CHECK_EQ_U(nref, 100);
    fxnvr_analyse((const unsigned char *) h, 12, idx, 1, 300, mask, lo, hi - lo + 1, nref, 1,
                  10.0, &an);
    CHECK(an.nsamp == 32 && fabs(an.theta0 - 80.0) < 1.0, "H0 at 80");
    CHECK(an.coherent && an.cull && !an.bad, "t = 36.6: culled");
    fxnvr_analyse((const unsigned char *) h, 12, idx, 1, 300, mask, lo, hi - lo + 1, nref, 1,
                  44.0, &an);
    CHECK(an.coherent && !an.cull, "beta 44: t = 2.6, the 4-degree spread is out");
    fxnvr_analyse((const unsigned char *) h, 12, idx, 1, 300, mask, lo, hi - lo + 1, nref, 1,
                  50.0, &an);
    CHECK(an.coherent && !an.cull, "t below 0: no test");
    fxnvr_analyse((const unsigned char *) h, 12, idx, 1, 300, mask, lo, hi - lo + 1, nref, 0,
                  0.0, &an);
    CHECK(an.coherent && !an.cull, "not cullable");
    /* no direction: theta0 180, nothing passes */
    for (i = 0; i < 100; i++)
        h[i][0] = h[i][1] = h[i][2] = 0.0f;
    fxnvr_analyse((const unsigned char *) h, 12, idx, 1, 300, mask, lo, hi - lo + 1, nref, 1,
                  0.0, &an);
    CHECK(an.nsamp == 0 && an.theta0 == 180.0 && !an.coherent && !an.cull, "no direction");
}

/* ---- end to end: the recorded draws against Appendix C's model ------------------------ */

/* the reference's lobe tables: nvspec_model.make_table over [-tan(c + 3), tan(c + 3)]^2,
 * 64 x 64 for the 31.4- and 45-degree lobes, 128 x 128 for 60 and 75 (design 3.5) */
static const int REF_SIZE[4] = { 64, 64, 128, 128 };
static unsigned char ref_tab[4][128 * 128], our_tab[4][128 * 128];
static unsigned char ref_eff[4][FXNVR_CLASS_SIZE * FXNVR_CLASS_SIZE],
    our_eff[4][FXNVR_CLASS_SIZE * FXNVR_CLASS_SIZE], old_eff[4][64 * 64];
static int tabs_made;

static double model_eff1(double th, int c)       /* the oracle's class curve, linearly */
{
    double g = th / 2.5;
    int i;
    if (!(g > 0.0))
        return M_EFF[c][0];
    if (g >= M_EFF_N - 1)
        return M_EFF[c][M_EFF_N - 1];
    i = (int) g;
    return M_EFF[c][i] + (g - i) * (M_EFF[c][i + 1] - M_EFF[c][i]);
}

static void make_tabs(void)
{
    float curve[FXNVR_CURVE_N];
    int l;
    if (tabs_made)
        return;
    for (l = 0; l < 4; l++) {
        model_table(fn_lobe, l, REF_SIZE[l], tan((LOBE_C[l] + 3.0) * DEG), ref_tab[l]);
        fxnvs_table(l, our_tab[l]);
        model_table(model_eff1, l, FXNVR_CLASS_SIZE, tan(CLS_DEG[l] * DEG), ref_eff[l]);
        fxnvr_class_curve(l, curve);
        fxnvr_class_table(curve, l, our_eff[l]);
        old_class_table(curve, old_eff[l]);
    }
    tabs_made = 1;
}

/* the reference's pick: the narrowest lobe whose half point theta0 is inside, x2; up to
 * 75 degrees the 75-degree lobe, x4 */
static int ref_pick(double th0, int *s)
{
    int l;
    for (l = 0; l < 4; l++)
        if (th0 <= ind_half(LOBE_C[l])) {
            *s = 2;
            return l;
        }
    *s = th0 <= 75.0 ? 4 : 0;
    return th0 <= 75.0 ? 3 : -1;
}

static const int DSTS[] = { 0, 1, 31, 64, 127, 128, 200, 254, 255 };
#define NDST ((int) (sizeof(DSTS) / sizeof(DSTS[0])))

/* the ratio: per pixel a palette entry of the oracle's normals and an H spread around
 * H0 as Appendix C draws it. Ours: the decision's lobe and shift, fxnvr_g_table's entry
 * as the board reads it, fxnvs_table read at fxnvs_coord (rounded to 8 bits), through
 * fxnvr_program and the r04 datapath, then the doubling blend. Appendix C's model of
 * the same mode in the same datapath: E1 within 1 LSB per pixel, source and
 * destination. Its literal output - the table's read times the ratio, truncated after
 * the shift (no rounding of the read): E2, within the bound that truncation implies
 * (x2: -2..+3, x4: -5..+6; derived in the README). Old: S4's flat mode (the 31.4-degree
 * lobe, G = 1) and S1's zero rule */
TEST(end_to_end_ratio)
{
    unsigned int pal[256], g[256];
    static int n[256][4];
    struct fxnvh_prog p2, p4;
    int i, ti, sp, px = 0, e1s = 0, e1d = 0, e2lo[2] = { 0, 0 }, e2hi[2] = { 0, 0 }, picks = 0;
    double err_ours = 0.0, err_flat = 0.0, err_zero = 0.0;
    int nlit = 0, nang = 0, far = 0;
    make_tabs();
    palette_of(M_NORMALS, 256, pal);
    decode_pal(pal, n);
    fxnvr_program(2, &p2);
    fxnvr_program(4, &p4);
    model_bad = 0;
    rng_seed(5);
    for (ti = 0; ti < M_NPICKS; ti++) {
        const double th0 = M_PICKS[ti].th;
        float h0f[3];
        int lobe, shift, rl, rs;
        double th0f;
        if (M_PICKS[ti].lobe < 0)
            continue;
        h0f[0] = (float) sin(th0 * DEG);
        h0f[1] = 0.0f;
        h0f[2] = (float) cos(th0 * DEG);
        th0f = acos((double) h0f[2]) / DEG;
        lobe = fxnvr_pick((double) h0f[2], &shift);
        rl = ref_pick(th0f, &rs);
        picks += lobe == rl && shift == rs;
        nang++;
        if (lobe < 0) {
            far++;           /* 75 degrees in float is 75.0000001: the effective lobe's */
            continue;
        }
        fxnvr_g_table((const int (*)[4]) n, h0f, lobe, shift, g);
        for (sp = 0; sp < 2; sp++) {
            const double spread = sp ? 8.0 : 2.0, H0[3] = { h0f[0], h0f[1], h0f[2] };
            for (i = 0; i < 400; i++, px++) {
                const int k = rng_int(256);
                double H[3], x, G, den, Tf, xs;
                float hf[3], c[4];
                int T, Tr, e, er, src, srcr, lit, q, di;
                turn(H0, spread * rng_unit(), 2.0 * PI_D * rng_unit(), H);
                hf[0] = (float) H[0];
                hf[1] = (float) H[1];
                hf[2] = (float) H[2];
                /* ours */
                fxnvs_coord(hf, fxnvs_k(lobe), c);
                T = (int) floor(tmu_read(our_tab[lobe], fxnvs_lobe_size(lobe), c) + 0.5);
                e = (int) fxnvr_g_read(g[k] & 0xffu);
                src = prog_alpha2(shift == 4 ? &p4 : &p2, e, T);
                /* Appendix C's model of the same mode */
                x = (n[k][0] * (double) h0f[0] + n[k][1] * (double) h0f[1]
                     + n[k][2] * (double) h0f[2]) / 255.0;
                den = ind_fc(th0f, LOBE_C[rl]);
                G = den >= 1.0 / 16.0 ? ind_f(x) / den : 1.0;
                G = G > rs ? rs : G;
                er = board_read(enc_proposed(G, rs));
                Tf = model_read(ref_tab[rl], REF_SIZE[rl], tan((LOBE_C[rl] + 3.0) * DEG), H);
                Tr = (int) floor(Tf + 0.5);
                srcr = ((er * (Tr + 1)) >> 8) * rs;
                srcr = srcr > 255 ? 255 : srcr;
                if (abs(src - srcr) > e1s)
                    e1s = abs(src - srcr);
                for (di = 0; di < NDST; di++) {
                    const int dd = abs(blend_int(src, DSTS[di]) - blend_int(srcr, DSTS[di]));
                    e1d = dd > e1d ? dd : e1d;
                }
                /* the literal output: floor(table x e x s / 255), the read unrounded */
                q = (int) floor(Tf * er * rs / 255.0);
                q = q > 255 ? 255 : q;
                {
                    const int sidx = rs == 4, dlt = src - q;
                    e2lo[sidx] = dlt < e2lo[sidx] ? dlt : e2lo[sidx];
                    e2hi[sidx] = dlt > e2hi[sidx] ? dlt : e2hi[sidx];
                }
                /* against exact F, the old values beside */
                xs = (n[k][0] * H[0] + n[k][1] * H[1] + n[k][2] * H[2]) / 255.0;
                lit = ind_f(xs) > 0.0;
                nlit += lit;
                err_ours += fabs(src - 255.0 * ind_f(xs));
                {
                    float cf[4];
                    int Tf0;
                    fxnvs_coord(hf, fxnvs_k(0), cf);
                    Tf0 = (int) floor(tmu_read(our_tab[0], 64, cf) + 0.5);
                    err_flat += fabs(Tf0 - 255.0 * ind_f(xs));       /* old: S4's flat mode */
                }
                err_zero += 255.0 * ind_f(xs);                         /* old: S1's zero rule */
            }
        }
    }
    printf("    ratio: %d pixels over %d angles (%d lit; %d angle beyond 75 in float, the "
           "effective lobe's): E1 source %d LSB, destination %d LSB; E2 x2 %+d..%+d, x4 "
           "%+d..%+d\n", px, nang - far, nlit, far, e1s, e1d, e2lo[0], e2hi[0], e2lo[1], e2hi[1]);
    printf("    mean error against exact F: ours %.2f LSB, old S4 flat mode %.2f, old S1 zero %.2f\n",
           err_ours / px, err_flat / px, err_zero / px);
    CHECK_EQ_I(picks, nang);
    CHECK(far <= 1 && px == 800 * (nang - far), "every angle but 75's drawn");
    CHECK_EQ_I(model_bad, 0);
    CHECK(e1s <= 1 && e1d <= 1, "E1: within 1 LSB per pixel");
    CHECK(e2lo[0] >= -2 && e2hi[0] <= 3 && e2lo[1] >= -5 && e2hi[1] <= 6, "E2: the derived bound");
    CHECK(err_ours < 0.5 * err_flat && err_ours < 0.2 * err_zero, "old: S4's modes are worse");
}

/* the effective lobe for every class, at nine angles from the axis to 89 degrees (spreads
 * of 3 to 15 degrees: incoherent near the axis, H0 beyond 75 degrees far out). Ours: the
 * class table at fxnvs_coord with k_c, rounded, passed by S4's one-TMU program, then the
 * blend; Appendix C's model of the same mode: the oracle's curve for that law made a
 * table the same way (256 x 256 over R_c). E1: the source within 1 LSB per pixel; the
 * destination within 2 (the blend adds two products, each moving one step at most per
 * LSB of source); E2 (the read truncated, unrounded) within 2. Against the class's own E
 * (the oracle's curve) within 1 LSB on average inside 5 degrees of the axis, every class.
 * Old: S5's first tables (64 x 64 over tan 80) 13 and 6 LSB off there for the 10- and
 * 20-degree classes, and S4's flat lobe worse overall */
TEST(end_to_end_effective)
{
    struct fxnvh_prog p1;
    static const double TH[] = { 0.0, 2.0, 5.0, 12.0, 30.0, 60.0, 78.0, 85.0, 89.0 };
    static const double SP[] = { 3.0, 3.0, 4.0, 8.0, 15.0, 15.0, 8.0, 8.0, 8.0 };
    const int nth = (int) (sizeof(TH) / sizeof(TH[0]));
    int c, i, ti, px = 0, e1s = 0, e1d = 0, e2 = 0, d1 = 0, nax[4] = { 0, 0, 0, 0 };
    double err_ours = 0.0, err_flat = 0.0, mean_t = 0.0, ax[4] = { 0, 0, 0, 0 },
        ax_old[4] = { 0, 0, 0, 0 }, cls_err[4] = { 0, 0, 0, 0 };
    make_tabs();
    fxnvs_program(FXNVS_ST_NV_SPEC, FXNVM_V_NONE, 0, &p1);
    model_bad = 0;
    rng_seed(6);
    for (c = 0; c < 4; c++)
        for (ti = 0; ti < nth; ti++) {
            double H0[3];
            dir_at(TH[ti], 25.0 * ti + 7.0 * c, H0);
            for (i = 0; i < 300; i++, px++) {
                double H[3], Tf, Ex, th, e;
                float hf[3], cc[4];
                int T, Tr, src, di;
                turn(H0, SP[ti] * rng_unit(), 2.0 * PI_D * rng_unit(), H);
                hf[0] = (float) H[0];
                hf[1] = (float) H[1];
                hf[2] = (float) H[2];
                fxnvs_coord(hf, fxnvr_k_cls(c), cc);
                T = (int) floor(tmu_read(our_eff[c], FXNVR_CLASS_SIZE, cc) + 0.5);
                src = prog_alpha2(&p1, 0, T);
                Tf = model_read(ref_eff[c], FXNVR_CLASS_SIZE, tan(CLS_DEG[c] * DEG), H);
                Tr = (int) floor(Tf + 0.5);
                e1s = abs(src - Tr) > e1s ? abs(src - Tr) : e1s;
                d1 += src != Tr;
                for (di = 0; di < NDST; di++) {
                    const int dd = abs(blend_int(src, DSTS[di]) - blend_int(Tr, DSTS[di]));
                    e1d = dd > e1d ? dd : e1d;
                }
                e2 = abs(src - (int) floor(Tf)) > e2 ? abs(src - (int) floor(Tf)) : e2;
                /* against the class's own E at this H's angle (the expectation the class
                 * stands for), and old: S5's first table, S4's flat lobe */
                th = acos(H[2] / sqrt(H[0] * H[0] + H[1] * H[1] + H[2] * H[2])) / DEG;
                Ex = 255.0 * model_eff1(th, c);
                mean_t += Ex;
                e = fabs(src - Ex);
                err_ours += e;
                cls_err[c] += e;
                if (th <= 5.0) {
                    float co[4];
                    fxnvs_coord(hf, (float) (1.0 / (2.0 * tan(80.0 * DEG))), co);
                    ax[c] += e;
                    ax_old[c] += fabs(floor(tmu_read(old_eff[c], 64, co) + 0.5) - Ex);
                    nax[c]++;
                }
                {
                    float cf[4];
                    fxnvs_coord(hf, fxnvs_k(0), cf);
                    err_flat += fabs(floor(tmu_read(our_tab[0], 64, cf) + 0.5) - Ex);
                }
            }
        }
    printf("    effective: %d pixels (%d differ by 1): E1 source %d LSB, destination %d LSB; "
           "E2 %d; mean error against the class's E %.2f LSB (old: S4's flat lobe %.2f; "
           "mean E %.1f)\n", px, d1, e1s, e1d, e2, err_ours / px, err_flat / px, mean_t / px);
    for (c = 0; c < 4; c++)
        printf("    class %d: mean error %.2f LSB over %d pixels; inside 5 degrees of the axis "
               "%.2f over %d (old 64x64 over tan 80: %.2f)\n", c, cls_err[c] / (px / 4),
               px / 4, ax[c] / nax[c], nax[c], ax_old[c] / nax[c]);
    CHECK_EQ_I(model_bad, 0);
    CHECK(e1s <= 1, "E1: the source within 1 LSB per pixel");
    CHECK(e1d <= 2, "E1: the destination within 2 LSB");
    CHECK(e2 <= 2, "E2");
    for (c = 0; c < 4; c++)
        CHECK(nax[c] >= 600 && ax[c] / nax[c] <= 1.0, "within 1 LSB of E on average at the axis");
    CHECK(ax_old[0] / nax[0] > 8.0 && ax_old[1] / nax[1] > 4.0, "old: S5's first tables");
    CHECK(err_ours < 0.5 * err_flat, "old: S4's flat lobe is worse");
}

/* ---- the P5 partner skip (design 6.4) ------------------------------------------------- */

/* a light's interaction as the NV10 back end draws it: P1-P3 write destination alpha,
 * P4 doubles it by F, P5 adds its colour times destination alpha (alpha masked). With
 * F = 0 everywhere P4 leaves alpha 0 and P5 adds nothing - so a culled P4 must take its
 * P5 with it: the skip. Old: a cull without the skip lets P5 add colour over P3's
 * alpha; S4 culled nothing (two runs drawn per interaction) */
TEST(the_partner_skip)
{
    static const char v1[64], v2[64], i1[16], i2[16];
    struct fxnvr_key K1 = { v1, 32, i1, 0x1403, 300 }, K;
    struct fxnvr_skip s;
    int f;
    memset(&s, 0, sizeof(s));
    CHECK(fxnvr_key_eq(&K1, &K1), "equal");
    for (f = 0; f < 5; f++) {
        K = K1;
        if (f == 0)
            K.v = v2;
        if (f == 1)
            K.vstride = 16;
        if (f == 2)
            K.idx = i2;
        if (f == 3)
            K.type = 0x1405;
        if (f == 4)
            K.count = 299;
        CHECK(!fxnvr_key_eq(&K1, &K), "one field differs");
    }
    CHECK(!fxnvr_skip_color(&s, &K1), "not armed: drawn");
    fxnvr_skip_arm(&s, &K1);
    CHECK(s.armed && fxnvr_skip_color(&s, &K1), "armed: the same call's P5 skipped");
    K = K1;
    K.count = 299;
    CHECK(!fxnvr_skip_color(&s, &K), "another call's: drawn");
    CHECK(!fxnvr_skip_color(&s, NULL), "no recorded call: drawn");
    fxnvr_skip_after(&s, 1, 0, 1);
    CHECK(s.armed, "the culled P4 itself keeps it");
    fxnvr_skip_after(&s, 0, 1, 1);
    CHECK(s.armed, "a skipped P5 keeps it");
    fxnvr_skip_after(&s, 0, 0, 0);
    CHECK(s.armed, "a run that writes no alpha keeps it");
    fxnvr_skip_after(&s, 0, 0, 1);
    CHECK(!s.armed && !fxnvr_skip_color(&s, &K1), "an alpha writer ends it");
    fxnvr_skip_arm(&s, &K1);
    fxnvr_skip_arm(&s, &K);
    CHECK(fxnvr_skip_color(&s, &K) && !fxnvr_skip_color(&s, &K1), "re-armed: the new call");
    /* a frame: interactions of three calls, P4 culled for the second; per call one
     * pixel's alpha and colour, as GL gives them and as the skip gives them */
    {
        const int a3[3] = { 180, 200, 90 }, fz[3] = { 140, 0, 255 }, col[3] = { 60, 120, 30 };
        struct fxnvr_key keys[3];
        int c, gl_col[3], sk_col[3], old_col[3], drawn_sk = 0, drawn_s4 = 0;
        for (c = 0; c < 3; c++) {
            keys[c] = K1;
            keys[c].count = 100 + c;
        }
        memset(&s, 0, sizeof(s));
        for (c = 0; c < 3; c++) {
            const int culled = fz[c] == 0;
            int a = a3[c], b_gl, run;
            /* GL: P4 doubles alpha by F (0..255 as LSB), P5 adds colour x alpha */
            b_gl = blend_int(fz[c] / 2, a);
            gl_col[c] = (col[c] * b_gl) / 255;
            drawn_s4 += 2;
            /* the skip: P1-P3 (alpha writers) end any sequence; P4 culled arms; P5 */
            for (run = 0; run < 3; run++)
                fxnvr_skip_after(&s, 0, 0, 1);
            if (culled) {
                fxnvr_skip_arm(&s, &keys[c]);
                fxnvr_skip_after(&s, 1, 0, 1);
            }
            else {
                a = blend_int(fz[c] / 2, a);
                fxnvr_skip_after(&s, 0, 0, 1);
                drawn_sk++;
            }
            if (fxnvr_skip_color(&s, &keys[c])) {
                sk_col[c] = 0;
                fxnvr_skip_after(&s, 0, 1, 0);
            }
            else {
                sk_col[c] = (col[c] * a) / 255;
                fxnvr_skip_after(&s, 0, 0, 0);
                drawn_sk++;
            }
            /* old: culled, no skip - P5 over P3's alpha */
            old_col[c] = culled ? (col[c] * a3[c]) / 255 : gl_col[c];
        }
        for (c = 0; c < 3; c++)
            CHECK_EQ_I(sk_col[c], gl_col[c]);
        CHECK(old_col[1] != gl_col[1] && old_col[1] > 50, "old: a cull without the skip adds colour");
        CHECK(drawn_sk == 4 && drawn_s4 == 6, "two runs saved (old: S4 drew all six)");
    }
}

MUNIT_MAIN("ICD 0.1.107-nv10s5 S5: P4 in the ratio mode - H0, the cull, the G table, the effective lobe, the partner skip (fxnvratio.h)", {
    RUN(header_under_test);
    RUN(the_p4_rule);
    RUN(the_h_classes);
    RUN(the_index_list);
    RUN(h0_samples_indices_not_slots);
    RUN(the_spread_pass_sees_every_referenced_vertex);
    RUN(the_culls_angle);
    RUN(the_lobe_pick);
    RUN(the_g_bytes);
    RUN(the_g_table_against_the_oracle);
    RUN(the_g_key_and_keep);
    RUN(the_ratio_program);
    RUN(beta_max);
    RUN(map_e0_flat_and_tilt);
    RUN(the_effective_classes);
    RUN(the_class_tables_resolve_their_peaks);
    RUN(the_cull_never_fires_where_nvref_lights);
    RUN(the_cull_against_doom3s_cube);
    RUN(an_unpaletted_map_is_never_culled);
    RUN(the_decision);
    RUN(the_analysis);
    RUN(end_to_end_ratio);
    RUN(end_to_end_effective);
    RUN(the_partner_skip);
})
