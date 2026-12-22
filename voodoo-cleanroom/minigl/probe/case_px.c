/* SPDX-License-Identifier: MIT */
/*
 * case_px.c - per-fragment cases: the alpha test, colour conversion, dither, blending and fog.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence. Included by mglprobe.c.
 *
 * Window coordinates as in case_fb.c: x to the right, y up from the bottom row. Everything is
 * drawn below y = H - 24, out of the frame tag's box. A Voodoo 2's frame buffer holds 5-6-5
 * bits, so where a case needs a value more exactly than that it reads a pass or a fail (the
 * alpha test) or the k at which a channel's code changes (colour conversion), not a level.
 * "want" values are the OpenGL 1.1 specification's, computed by the probe; it records what it
 * reads and never decides that a difference is wrong.
 */

/* ---- helpers ---- */

static void px_bset(unsigned char *m, int k)
{
    m[k >> 3] = (unsigned char)(m[k >> 3] | (1u << (k & 7)));
}

static int px_bget(const unsigned char *m, int k)
{
    return (m[k >> 3] >> (k & 7)) & 1;
}

static int px_same(const unsigned char *a, const unsigned char *b, unsigned n)
{
    unsigned i;
    for (i = 0; i < n; i++)
        if (a[i] != b[i])
            return 0;
    return 1;
}

/* the runs of set bits of a 256-bit mask, as first,last pairs (at most cap values) */
static unsigned px_runs(const unsigned char *m, unsigned *out, unsigned cap)
{
    unsigned n = 0;
    int k = 0;
    while (k < 256) {
        int a;
        while (k < 256 && !px_bget(m, k))
            k++;
        if (k >= 256)
            break;
        a = k;
        while (k < 256 && px_bget(m, k))
            k++;
        if (n + 2 <= cap) {
            out[n++] = (unsigned)a;
            out[n++] = (unsigned)(k - 1);
        }
    }
    return n;
}

/* the k (1-255) at which v[k] differs from v[k - 1] */
static unsigned px_steps(const unsigned char *v, unsigned *out)
{
    unsigned n = 0, k;
    for (k = 1; k < 256; k++)
        if (v[k] != v[k - 1])
            out[n++] = k;
    return n;
}

/* a byte from a value in [0, 1], rounded to nearest, ties up; clamped */
static int px_byte(double v)
{
    if (!(v > 0.0))
        return 0;
    if (v >= 1.0)
        return 255;
    return (int)(v * 255.0 + 0.5);
}

/* ---- alpharef: the alpha test per compare function and reference value ---- */

static const GLenum g_afn[8] = { GL_NEVER, GL_LESS, GL_EQUAL, GL_LEQUAL, GL_GREATER, GL_NOTEQUAL,
                                 GL_GEQUAL, GL_ALWAYS };

#define AR_NREF 13
/* Quake II's 0.666 (169.83 on the 8-bit scale) and the codes around it, the half and whole
 * steps at both ends, and two values OpenGL clamps */
static const float g_aref[AR_NREF] = { 0.0f, 0.5f / 255.0f, 1.0f / 255.0f, 0.5f, 128.0f / 255.0f,
                                       169.0f / 255.0f, 169.5f / 255.0f, 0.666f, 2.0f / 3.0f,
                                       254.5f / 255.0f, 1.0f, -0.25f, 1.25f };
static const char *const g_arefn[AR_NREF] = { "zero", "half_step", "one_step", "half", "c128",
                                              "c169", "c169.5", "q2_0.666", "two_thirds",
                                              "c254.5", "one", "below_0", "above_1" };

typedef struct ar_src {
    const char *name;
    GLint ifmt;
    GLenum fmt;
    int bpp;
} ar_src;

/* three texture formats: 8-bit alpha alone, 8-bit alpha with luminance, and the generic RGBA
 * that Quake II's fences and conchars use (a Voodoo 2 stores it in 16 bits) */
static const ar_src g_asrc[3] = {
    { "alpha8", GL_ALPHA, GL_ALPHA, 1 },
    { "lumalpha", GL_LUMINANCE_ALPHA, GL_LUMINANCE_ALPHA, 2 },
    { "rgba", 4, GL_RGBA, 4 },
};

/* the 8-bit reference under OpenGL 1.1: clamped to [0, 1], then converted like an alpha
 * component, rounded to nearest; ties go up here (until observed: Q10) */
static int at_ref8(float ref)
{
    double v = ref < 0.0f ? 0.0 : ref > 1.0f ? 1.0 : (double)ref;
    return (int)(v * 255.0 + 0.5);
}

/* OpenGL 1.1's alpha test of an exact 8-bit alpha a against the reference r */
static int at_gl(GLenum f, int a, int r)
{
    switch (f) {
    case GL_NEVER:
        return 0;
    case GL_LESS:
        return a < r;
    case GL_EQUAL:
        return a == r;
    case GL_LEQUAL:
        return a <= r;
    case GL_GREATER:
        return a > r;
    case GL_NOTEQUAL:
        return a != r;
    case GL_GEQUAL:
        return a >= r;
    default:
        return 1;
    }
}

/* cell (i, j) of an alpha grid: 32 x 32 pixels at a pitch of 36 */
static int ar_x(int i)
{
    return 8 + 36 * i;
}

static int ar_y(int j)
{
    return 8 + 36 * j;
}

/* the grids' background is blue 0.5: a fragment that passes is anything else (white when the
 * driver follows OpenGL; a passing fragment of another colour is counted as nonwhite) */
static int ar_bg(const unsigned char *p)
{
    return p[0] < 64 && p[1] < 64 && p[2] >= 96 && p[2] < 176;
}

/* a 16 x 16 texture: texel (u, v) has alpha 16v + u and white colour */
static unsigned char *ar_tex(const ar_src *s)
{
    unsigned char *b = tbuf(16, 16, s->bpp);
    int u, v, k;
    for (v = 0; v < 16; v++)
        for (u = 0; u < 16; u++) {
            unsigned char *p = tpix(b, 16, s->bpp, u, v);
            for (k = 0; k < s->bpp - 1; k++)
                p[k] = 255;
            p[s->bpp - 1] = (unsigned char)(16 * v + u);
        }
    return b;
}

/* the same 256 alphas as 2 x 2 quads of vertex colour: (16v + u) / 255 in float, or a byte */
static void ar_vtx_cell(int x0, int y0, int bytes)
{
    int u, v;
    for (v = 0; v < 16; v++) {
        P_glBegin(GL_QUADS);
        for (u = 0; u < 16; u++) {
            float x = (float)(x0 + 2 * u), y = (float)(y0 + 2 * v);
            int a = 16 * v + u;
            if (bytes) {
                GLubyte c[4];
                c[0] = c[1] = c[2] = 255;
                c[3] = (GLubyte)a;
                P_glColor4ubv(c);
            } else {
                P_glColor4f(1.0f, 1.0f, 1.0f, (float)a / 255.0f);
            }
            P_glVertex2f(x, y);
            P_glVertex2f(x + 2.0f, y);
            P_glVertex2f(x + 2.0f, y + 2.0f);
            P_glVertex2f(x, y + 2.0f);
        }
        P_glEnd();
    }
}

/* the record of one cell: alpha 16v + u is the 2 x 2 block at (x0 + 2u, y0 + 2v), read at its
 * upper right pixel (a half-texel shift either way still lands in the block) */
static void ar_cell(int ri, const char *src, const char *env, GLenum f, int k, int x0, int y0)
{
    unsigned char m[32], w[32];
    unsigned iv[64], wv[64], niv, nwv;
    int u, v, n = 0, nw = 0, a, r8 = at_ref8(g_aref[k]);
    memset(m, 0, sizeof m);
    memset(w, 0, sizeof w);
    for (v = 0; v < 16; v++)
        for (u = 0; u < 16; u++) {
            const unsigned char *p = pxp(ri, x0 + 2 * u + 1, y0 + 2 * v + 1);
            if (!ar_bg(p)) {
                px_bset(m, 16 * v + u);
                n++;
                if (p[0] < 192 || p[1] < 192 || p[2] < 192)
                    nw++;
            }
        }
    for (a = 0; a < 256; a++)
        if (at_gl(f, a, r8)) /* until observed: Q10 */
            px_bset(w, a);
    niv = px_runs(m, iv, 64);
    nwv = px_runs(w, wv, 64);
    rec("res", "src=%s env=%s func=%e ref=%f refname=%s n=%i iv=%I want=%I want_ref=%i match=%i "
        "nonwhite=%i pass=%H", src, env, f, (double)g_aref[k], g_arefn[k], n, iv, niv, wv, nwv,
        r8, px_same(m, w, 32), nw, m, 32u);
}

static void case_alpharef(void)
{
    static const GLenum env[2] = { GL_REPLACE, GL_MODULATE };
    static const GLenum vfn[3] = { GL_GREATER, GL_GEQUAL, GL_EQUAL };
    int s, e, i, j, ri;
    rec("in", "grid=16,16 block=2 pitch=36 alpha=v16_plus_u read=block_upper_right bg=h:000080 "
        "fragment=h:ffffff filter=nearest dither=0");
    /* the reference as the driver stores it */
    for (i = 0; i < AR_NREF; i++) {
        P_glAlphaFunc(GL_GREATER, g_aref[i]);
        rec("in", "sub=getref ref=%f refname=%s", (double)g_aref[i], g_arefn[i]);
        getf(GL_ALPHA_TEST_REF);
    }
    P_glAlphaFunc(GL_ALWAYS, 0.0f);
    /* the texture formats under REPLACE and MODULATE: 8 functions x 13 references */
    for (s = 0; s < 3; s++)
        for (e = 0; e < 2; e++) {
            GLuint id = (GLuint)(40 + s);
            fr_begin3(0.0f, 0.0f, 0.5f);
            s_dither(0);
            P_glShadeModel(GL_FLAT);
            if (e == 0)
                tex_up(id, g_asrc[s].ifmt, 16, 16, g_asrc[s].fmt, ar_tex(&g_asrc[s]),
                       g_asrc[s].bpp, GL_NEAREST, GL_REPEAT);
            tex_use(id, env[e]);
            col3(1.0f, 1.0f, 1.0f);
            P_glEnable(GL_ALPHA_TEST);
            for (j = 0; j < 8; j++)
                for (i = 0; i < AR_NREF; i++) {
                    P_glAlphaFunc(g_afn[j], g_aref[i]);
                    tq((float)ar_x(i), (float)ar_y(j), (float)ar_x(i) + 32.0f,
                       (float)ar_y(j) + 32.0f);
                }
            P_glDisable(GL_ALPHA_TEST);
            P_glDisable(GL_TEXTURE_2D);
            chk("alpharef-tex");
            ri = rd("cells", 8, 8, 36 * AR_NREF - 4, 36 * 8 - 4);
            fr_end();
            for (j = 0; j < 8; j++)
                for (i = 0; i < AR_NREF; i++)
                    ar_cell(ri, g_asrc[s].name, e ? "modulate" : "replace", g_afn[j], i, ar_x(i),
                            ar_y(j));
        }
    /* vertex alpha, as floats and as bytes: three functions x 13 references */
    fr_begin3(0.0f, 0.0f, 0.5f);
    s_dither(0);
    P_glEnable(GL_ALPHA_TEST);
    for (s = 0; s < 2; s++)
        for (j = 0; j < 3; j++)
            for (i = 0; i < AR_NREF; i++) {
                P_glAlphaFunc(vfn[j], g_aref[i]);
                ar_vtx_cell(ar_x(i), ar_y(3 * s + j), s);
            }
    P_glDisable(GL_ALPHA_TEST);
    chk("alpharef-vertex");
    ri = rd("cells", 8, 8, 36 * AR_NREF - 4, 36 * 6 - 4);
    fr_end();
    for (s = 0; s < 2; s++)
        for (j = 0; j < 3; j++)
            for (i = 0; i < AR_NREF; i++)
                ar_cell(ri, s ? "vertex_ub" : "vertex_f", "none", vfn[j], i, ar_x(i),
                        ar_y(3 * s + j));
}

/* ---- color: colour conversion for every k, as floats and as bytes, out of range ---- */

enum { CF_F3, CF_F4, CF_F3V, CF_F4V, CF_UB4V, CF_UB3, CF_UB4, CF_UB3V, CF_N };
static const char *const g_cfn[CF_N] = { "f3", "f4", "f3v", "f4v", "ub4v", "ub3", "ub4", "ub3v" };
static const int g_cfi[CF_N] = { I_glColor3f, I_glColor4f, I_glColor3fv, I_glColor4fv,
                                 I_glColor4ubv, I_glColor3ub, I_glColor4ub, I_glColor3ubv };
static const char *const g_chn[4] = { "r", "g", "b", "grey" };

/* the colour (r, g, b) in 0-255 through form f; a float form passes k / 255, computed in float */
static void cc_set(int f, int r, int g, int b)
{
    GLfloat v[4];
    GLubyte u[4];
    v[0] = (float)r / 255.0f;
    v[1] = (float)g / 255.0f;
    v[2] = (float)b / 255.0f;
    v[3] = 1.0f;
    u[0] = (GLubyte)r;
    u[1] = (GLubyte)g;
    u[2] = (GLubyte)b;
    u[3] = 255;
    switch (f) {
    case CF_F3:
        P_glColor3f(v[0], v[1], v[2]);
        break;
    case CF_F4:
        P_glColor4f(v[0], v[1], v[2], 1.0f);
        break;
    case CF_F3V:
        P_glColor3fv(v);
        break;
    case CF_F4V:
        P_glColor4fv(v);
        break;
    case CF_UB4V:
        P_glColor4ubv(u);
        break;
    case CF_UB3:
        P_glColor3ub(u[0], u[1], u[2]);
        break;
    case CF_UB4:
        P_glColor4ub(u[0], u[1], u[2], 255);
        break;
    default:
        P_glColor3ubv(u);
        break;
    }
}

/* the k (1-255) at which k's code of `bits` bits changes under OpenGL 1.1's conversion,
 * rounding to nearest with ties up: code(k) = floor((2 (2^bits - 1) k + 255) / 510)
 * (until observed: Q11) */
static unsigned cc_want_steps(int bits, unsigned *out)
{
    unsigned n = 0, k, mx = (1u << bits) - 1u;
    for (k = 1; k < 256; k++)
        if ((2u * mx * k + 255u) / 510u != (2u * mx * (k - 1u) + 255u) / 510u)
            out[n++] = k;
    return n;
}

#define CC_NRANGE 16
static const float g_crange[CC_NRANGE] = { -1.0f, -0.5f, -1.0f / 255.0f, -0.0f, 1e-40f,
                                           0.5f / 255.0f, 127.5f / 255.0f, 254.5f / 255.0f,
                                           1.0f + 0.5f / 255.0f, 256.0f / 255.0f, 1.5f, 2.0f,
                                           4.0f, 255.0f, 1e6f, 3e38f };
/* NaN and the infinities, from their bits (-risky only) */
static const unsigned g_crisky[3] = { 0x7fc00000u, 0x7f800000u, 0xff800000u };

#define CC_NARANGE 6
static const float g_carange[CC_NARANGE] = { -0.25f, -1.0f / 255.0f, 1.0f + 1.0f / 255.0f,
                                             1.25f, 2.0f, 255.0f };

static void cc_alpha_row(int y, GLenum f, int bytes)
{
    int k;
    for (k = 0; k < 256; k++) {
        float x = (float)(8 + 2 * k);
        P_glAlphaFunc(f, (float)k / 255.0f);
        if (bytes) {
            GLubyte c[4];
            c[0] = c[1] = c[2] = 255;
            c[3] = (GLubyte)k;
            P_glColor4ubv(c);
        } else {
            P_glColor4f(1.0f, 1.0f, 1.0f, (float)k / 255.0f);
        }
        quad(x, (float)y, x + 2.0f, (float)(y + 4));
    }
}

static void case_color(void)
{
    static const GLenum afn[4] = { GL_EQUAL, GL_GEQUAL, GL_LEQUAL, GL_EQUAL };
    unsigned char v[768], ch[3][256], m[32], pv[12];
    unsigned st[3][256], ws5[64], ws6[64], iv[64];
    unsigned nst[3], nw5 = cc_want_steps(5, ws5), nw6 = cc_want_steps(6, ws6), niv;
    int ok[CF_N], f, c, k, rk, rr, ra, rg, nr, n, others;
    union {
        float f;
        unsigned u;
    } fv;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    rec("in", "rows=forms_x_channels block=2,4 pitch=6 k_step=1 x0=8 y0=8 dither=0 "
        "float=k_over_255_in_float");
    /* every k through each form, channel by channel and as grey */
    for (f = 0; f < CF_N; f++) {
        ok[f] = f < CF_UB3 || subneed(g_cfn[f], g_cfi[f]);
        if (!ok[f])
            continue;
        for (c = 0; c < 4; c++) {
            int y = 8 + 6 * (4 * f + c);
            P_glBegin(GL_QUADS);
            for (k = 0; k < 256; k++) {
                float x = (float)(8 + 2 * k);
                cc_set(f, (c == 0 || c == 3) ? k : 0, (c == 1 || c == 3) ? k : 0,
                       (c == 2 || c == 3) ? k : 0);
                P_glVertex2f(x, (float)y);
                P_glVertex2f(x + 2.0f, (float)y);
                P_glVertex2f(x + 2.0f, (float)(y + 4));
                P_glVertex2f(x, (float)(y + 4));
            }
            P_glEnd();
        }
    }
    /* out of range and between codes, through glColor4f: 8 x 4 blocks at a pitch of 12 */
    nr = CC_NRANGE + (o_risky ? 3 : 0);
    for (k = 0; k < nr; k++) {
        float x = (float)(8 + 12 * k), val;
        if (k < CC_NRANGE) {
            val = g_crange[k];
        } else {
            fv.u = g_crisky[k - CC_NRANGE];
            val = fv.f;
        }
        for (c = 0; c < 4; c++) {
            float y = (float)(210 + 6 * c);
            P_glColor4f((c == 0 || c == 3) ? val : 0.0f, (c == 1 || c == 3) ? val : 0.0f,
                        (c == 2 || c == 3) ? val : 0.0f, 1.0f);
            quad(x, y, x + 8.0f, y + 4.0f);
        }
    }
    /* alpha for every k: the test against the same k as reference, floats and bytes */
    P_glEnable(GL_ALPHA_TEST);
    for (k = 0; k < 4; k++)
        cc_alpha_row(236 + 6 * k, afn[k], k == 3);
    for (k = 0; k < CC_NARANGE; k++) {
        float x = (float)(8 + 12 * k), a = g_carange[k];
        P_glAlphaFunc(GL_EQUAL, a < 0.0f ? 0.0f : 1.0f);
        P_glColor4f(1.0f, 1.0f, 1.0f, a);
        quad(x, 260.0f, x + 8.0f, 264.0f);
    }
    P_glDisable(GL_ALPHA_TEST);
    /* smooth ramps: 0 at x = 8 to 1 at x = 264 */
    P_glShadeModel(GL_SMOOTH);
    for (c = 0; c < 3; c++) {
        float y = (float)(272 + 6 * c);
        P_glBegin(GL_QUADS);
        P_glColor3f(0.0f, 0.0f, 0.0f);
        P_glVertex2f(8.0f, y);
        P_glColor3f(c == 0 ? 1.0f : 0.0f, c == 1 ? 1.0f : 0.0f, c == 2 ? 1.0f : 0.0f);
        P_glVertex2f(264.0f, y);
        P_glVertex2f(264.0f, y + 4.0f);
        P_glColor3f(0.0f, 0.0f, 0.0f);
        P_glVertex2f(8.0f, y + 4.0f);
        P_glEnd();
    }
    chk("color");
    rk = rd("k", 8, 8, 512, 190);
    rr = rd("range", 8, 210, 12 * nr, 22);
    ra = rd("alpha", 8, 236, 512, 28);
    rg = rd("ramp", 8, 272, 256, 16);
    fr_end();
    for (f = 0; f < CF_N; f++) {
        if (!ok[f])
            continue;
        for (c = 0; c < 4; c++) {
            int y = 8 + 6 * (4 * f + c) + 2;
            others = 0;
            for (k = 0; k < 256; k++) {
                const unsigned char *p = pxp(rk, 8 + 2 * k + 1, y);
                memcpy(v + 3 * k, p, 3);
                ch[0][k] = p[0];
                ch[1][k] = p[1];
                ch[2][k] = p[2];
                if (c < 3 && (p[(c + 1) % 3] || p[(c + 2) % 3]))
                    others++;
            }
            if (c < 3) {
                nst[0] = px_steps(ch[c], st[0]);
                rec("res", "sub=k form=%s ch=%s v=%H others=%i steps=%I want_steps=%I", g_cfn[f],
                    g_chn[c], ch[c], 256u, others, st[0], nst[0], c == 1 ? ws6 : ws5,
                    c == 1 ? nw6 : nw5);
            } else {
                nst[0] = px_steps(ch[0], st[0]);
                nst[1] = px_steps(ch[1], st[1]);
                nst[2] = px_steps(ch[2], st[2]);
                rec("res", "sub=k form=%s ch=grey v=%H steps_r=%I steps_g=%I steps_b=%I",
                    g_cfn[f], v, 768u, st[0], nst[0], st[1], nst[1], st[2], nst[2]);
            }
        }
    }
    for (k = 0; k < nr; k++) {
        unsigned bits;
        if (k < CC_NRANGE) {
            fv.f = g_crange[k];
            bits = fv.u;
        } else {
            bits = g_crisky[k - CC_NRANGE];
        }
        for (c = 0; c < 4; c++)
            memcpy(pv + 3 * c, pxp(rr, 8 + 12 * k + 4, 210 + 6 * c + 2), 3);
        rec("res", "sub=range in=%F v=%H", &bits, 1u, pv, 12u);
    }
    for (k = 0; k < 4; k++) {
        memset(m, 0, sizeof m);
        n = 0;
        for (c = 0; c < 256; c++)
            if (lit(pxp(ra, 8 + 2 * c + 1, 236 + 6 * k + 2))) {
                px_bset(m, c);
                n++;
            }
        niv = px_runs(m, iv, 64);
        rec("res", "sub=alpha form=%s func=%e ref=same_k n=%i iv=%I pass=%H", k == 3 ? "ub4v" : "f4",
            afn[k], n, iv, niv, m, 32u);
    }
    for (k = 0; k < CC_NARANGE; k++) {
        float r = g_carange[k] < 0.0f ? 0.0f : 1.0f;
        rec("res", "sub=alpha_range form=f4 func=%e in=%f ref=%f pass=%i", (unsigned)GL_EQUAL,
            (double)g_carange[k], (double)r, lit(pxp(ra, 8 + 12 * k + 4, 262)));
    }
    for (c = 0; c < 3; c++) {
        for (k = 0; k < 256; k++)
            ch[0][k] = pxp(rg, 8 + k, 272 + 6 * c + 2)[c];
        nst[0] = px_steps(ch[0], st[0]);
        rec("res", "sub=ramp ch=%s from=0 to=255 x0=8 x1=264 v=%H steps=%I", g_chn[c], ch[0], 256u,
            st[0], nst[0]);
    }
}

/* ---- dither: GL_DITHER on and off, for draws and clears ---- */

static const unsigned char g_dcol[8][3] = { { 4, 4, 4 },        { 12, 12, 12 },
                                            { 100, 100, 100 },  { 132, 132, 132 },
                                            { 250, 250, 250 },  { 77, 153, 230 },
                                            { 84, 130, 244 },   { 255, 255, 255 } };

/* a 16 x 16 block: its distinct colours (up to 256 counted), the lowest and highest byte per
 * channel, and the 4 x 4 tile at (4, 4) of the block */
static void dt_rec(const char *sub, int ri, int x0, int y0, const unsigned char *in, int on)
{
    unsigned char lo[3] = { 255, 255, 255 }, hi[3] = { 0, 0, 0 }, tile[48];
    unsigned seen[256];
    int nd = 0, x, y, k, i;
    for (y = 0; y < 16; y++)
        for (x = 0; x < 16; x++) {
            const unsigned char *p = pxp(ri, x0 + x, y0 + y);
            unsigned c = ((unsigned)p[0] << 16) | ((unsigned)p[1] << 8) | p[2];
            for (k = 0; k < 3; k++) {
                if (p[k] < lo[k])
                    lo[k] = p[k];
                if (p[k] > hi[k])
                    hi[k] = p[k];
            }
            for (i = 0; i < nd && seen[i] != c; i++)
                ;
            if (i == nd && nd < 256)
                seen[nd++] = c;
        }
    for (y = 0; y < 4; y++)
        for (x = 0; x < 4; x++)
            memcpy(tile + 3 * (4 * y + x), pxp(ri, x0 + 4 + x, y0 + 4 + y), 3);
    rec("res", "sub=%s in=%H dither=%i distinct=%i lo=%H hi=%H tile=%H", sub, in, 3u, on, nd, lo,
        3u, hi, 3u, tile, 48u);
}

static void case_dither(void)
{
    static const unsigned char clr[3] = { 4, 132, 100 };
    unsigned char ramp[768];
    int i, on, ri, rr[2];
    fr_begin();
    P_glShadeModel(GL_FLAT);
    rec("in", "block=16,16 pitch=40 off_at=x0 on_at=x0_plus_20 y=8 tile_at=4,4");
    for (i = 0; i < 8; i++) {
        float x = (float)(8 + 40 * i);
        col3((float)g_dcol[i][0] / 255.0f, (float)g_dcol[i][1] / 255.0f,
             (float)g_dcol[i][2] / 255.0f);
        s_dither(0);
        quad(x, 8.0f, x + 16.0f, 24.0f);
        s_dither(1);
        quad(x + 20.0f, 8.0f, x + 36.0f, 24.0f);
    }
    /* a shallow grey ramp, 0 to 64 over 256 pixels, off then on */
    P_glShadeModel(GL_SMOOTH);
    for (on = 0; on < 2; on++) {
        float y = (float)(40 + 12 * on);
        s_dither(on);
        P_glBegin(GL_QUADS);
        col3(0.0f, 0.0f, 0.0f);
        P_glVertex2f(8.0f, y);
        col3(64.0f / 255.0f, 64.0f / 255.0f, 64.0f / 255.0f);
        P_glVertex2f(264.0f, y);
        P_glVertex2f(264.0f, y + 8.0f);
        col3(0.0f, 0.0f, 0.0f);
        P_glVertex2f(8.0f, y + 8.0f);
        P_glEnd();
    }
    chk("dither-draw");
    ri = rd("blocks", 8, 8, 320, 16);
    rr[0] = rd("ramp_off", 8, 44, 256, 1);
    rr[1] = rd("ramp_on", 8, 56, 256, 1);
    fr_end();
    for (i = 0; i < 8; i++) {
        dt_rec("draw", ri, 8 + 40 * i, 8, g_dcol[i], 0);
        dt_rec("draw", ri, 28 + 40 * i, 8, g_dcol[i], 1);
    }
    for (on = 0; on < 2; on++) {
        for (i = 0; i < 256; i++)
            memcpy(ramp + 3 * i, pxp(rr[on], 8 + i, 44 + 12 * on), 3);
        rec("res", "sub=ramp dither=%i from=0 to=64 x0=8 x1=264 v=%H", on, ramp, 768u);
    }
    /* clears: OpenGL dithers a clear as it dithers a draw */
    for (on = 0; on < 2; on++) {
        fr_begin();
        s_dither(on);
        P_glClearColor((float)clr[0] / 255.0f, (float)clr[1] / 255.0f, (float)clr[2] / 255.0f,
                       0.0f);
        P_glClear(GL_COLOR_BUFFER_BIT);
        chk("dither-clear");
        ri = rd("clear", 8, 8, 16, 16);
        fr_end();
        dt_rec("clear", ri, 8, 8, clr, on);
    }
}

/* ---- blend: every source and destination factor ---- */

static const GLenum g_bsrc[9] = { GL_ZERO, GL_ONE, GL_DST_COLOR, GL_ONE_MINUS_DST_COLOR,
                                  GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_DST_ALPHA,
                                  GL_ONE_MINUS_DST_ALPHA, GL_SRC_ALPHA_SATURATE };
static const GLenum g_bdst[8] = { GL_ZERO, GL_ONE, GL_SRC_COLOR, GL_ONE_MINUS_SRC_COLOR,
                                  GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_DST_ALPHA,
                                  GL_ONE_MINUS_DST_ALPHA };

typedef struct bl_set {
    unsigned char s[3], d[3];
    float as;
} bl_set;

/* colours made of replicated 5- and 6-bit codes, so the frame buffer holds them exactly */
static const bl_set g_bset[2] = {
    { { 66, 195, 132 }, { 198, 130, 66 }, 0.25f },
    { { 231, 16, 165 }, { 33, 243, 231 }, 0.75f },
};

/* an OpenGL 1.1 blend factor for channel c. Destination alpha is 1: a frame buffer without
 * alpha planes gives 1 for it */
static double bl_f(GLenum f, int c, const double *s, const double *d, double as)
{
    const double ad = 1.0;
    switch (f) {
    case GL_ZERO:
        return 0.0;
    case GL_ONE:
        return 1.0;
    case GL_SRC_COLOR:
        return s[c];
    case GL_ONE_MINUS_SRC_COLOR:
        return 1.0 - s[c];
    case GL_DST_COLOR:
        return d[c];
    case GL_ONE_MINUS_DST_COLOR:
        return 1.0 - d[c];
    case GL_SRC_ALPHA:
        return as;
    case GL_ONE_MINUS_SRC_ALPHA:
        return 1.0 - as;
    case GL_DST_ALPHA:
        return ad;
    case GL_ONE_MINUS_DST_ALPHA:
        return 1.0 - ad;
    default: /* GL_SRC_ALPHA_SATURATE */
        return as < 1.0 - ad ? as : 1.0 - ad;
    }
}

static void bl_invalid(GLenum sf, GLenum df)
{
    GLenum e;
    P_glBlendFunc(GL_ONE, GL_ZERO);
    P_glGetError();
    P_glBlendFunc(sf, df);
    e = P_glGetError();
    rec("res", "sub=invalid src=%e dst=%e err=%x before=one,zero", sf, df, e);
    getf(GL_BLEND_SRC);
    getf(GL_BLEND_DST);
}

static void case_blend(void)
{
    unsigned char want[3];
    unsigned err[9][8];
    int set, i, j, c, ri;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    rec("in", "cell=12,12 pitch=14 rows=src cols=dst set_x=8,148 y0=8 ref_y=134 read=centre");
    for (set = 0; set < 2; set++) {
        const bl_set *b = &g_bset[set];
        float x0 = (float)(8 + 140 * set);
        rec("in", "set=%i s=%H as=%f d=%H", set, b->s, 3u, (double)b->as, b->d, 3u);
        for (i = 0; i < 9; i++)
            for (j = 0; j < 8; j++) {
                float x = x0 + 14.0f * (float)j, y = (float)(8 + 14 * i);
                P_glColor4f((float)b->d[0] / 255.0f, (float)b->d[1] / 255.0f,
                            (float)b->d[2] / 255.0f, 1.0f);
                quad(x, y, x + 12.0f, y + 12.0f);
                P_glEnable(GL_BLEND);
                P_glBlendFunc(g_bsrc[i], g_bdst[j]);
                err[i][j] = P_glGetError();
                P_glColor4f((float)b->s[0] / 255.0f, (float)b->s[1] / 255.0f,
                            (float)b->s[2] / 255.0f, b->as);
                quad(x, y, x + 12.0f, y + 12.0f);
                P_glDisable(GL_BLEND);
            }
        /* the two colours alone, blend off */
        P_glColor4f((float)b->d[0] / 255.0f, (float)b->d[1] / 255.0f, (float)b->d[2] / 255.0f,
                    1.0f);
        quad(x0, 134.0f, x0 + 12.0f, 146.0f);
        P_glColor4f((float)b->s[0] / 255.0f, (float)b->s[1] / 255.0f, (float)b->s[2] / 255.0f,
                    b->as);
        quad(x0 + 14.0f, 134.0f, x0 + 26.0f, 146.0f);
    }
    chk("blend");
    ri = rd("grid", 8, 8, 252, 140);
    fr_end();
    for (set = 0; set < 2; set++) {
        const bl_set *b = &g_bset[set];
        int x0 = 8 + 140 * set;
        double s[3], d[3];
        for (c = 0; c < 3; c++) {
            s[c] = (double)b->s[c] / 255.0;
            d[c] = (double)b->d[c] / 255.0;
        }
        rec("res", "set=%i ref=d v=%H", set, pxp(ri, x0 + 6, 140), 3u);
        rec("res", "set=%i ref=s v=%H", set, pxp(ri, x0 + 20, 140), 3u);
        for (i = 0; i < 9; i++)
            for (j = 0; j < 8; j++) {
                for (c = 0; c < 3; c++)
                    want[c] = (unsigned char)px_byte(
                        s[c] * bl_f(g_bsrc[i], c, s, d, (double)b->as) +
                        d[c] * bl_f(g_bdst[j], c, s, d, (double)b->as));
                rec("res", "set=%i src=%e dst=%e err=%x v=%H want_ad1=%H", set, g_bsrc[i],
                    g_bdst[j], err[i][j], pxp(ri, x0 + 14 * j + 6, 8 + 14 * i + 6), 3u, want, 3u);
            }
    }
    /* factors OpenGL 1.1 does not allow on that side, and an invalid enum: each is an error,
     * and the blend function stays ONE, ZERO */
    bl_invalid(GL_SRC_COLOR, GL_ZERO);
    bl_invalid(GL_ONE_MINUS_SRC_COLOR, GL_ZERO);
    bl_invalid(GL_ONE, GL_DST_COLOR);
    bl_invalid(GL_ONE, GL_SRC_ALPHA_SATURATE);
    bl_invalid(PGL_BOGUS_ENUM, GL_ONE);
    bl_invalid(GL_ONE, PGL_BOGUS_ENUM);
    P_glBlendFunc(GL_ONE, GL_ZERO);
    P_glGetError();
}

/* ---- fog: modes, start, end, density and colour ---- */

#define FG_N 16
static const unsigned g_fgx[FG_N] = { 6, 25, 50, 100, 150, 200, 300, 400, 500, 650, 800, 1000,
                                      1500, 2000, 3000, 4000 };

typedef struct fg_sub {
    const char *name;
    GLenum mode; /* 0: fog off */
    float start, end, density;
    int ortho, colour;
} fg_sub;

static const fg_sub g_fgs[11] = {
    { "off", 0, 0.0f, 1.0f, 1.0f, 0, 0 },
    { "linear", GL_LINEAR, 100.0f, 1000.0f, 1.0f, 0, 0 },
    { "linear_full", GL_LINEAR, 0.0f, 4096.0f, 1.0f, 0, 0 },
    { "linear_reversed", GL_LINEAR, 500.0f, 200.0f, 1.0f, 0, 0 },
    { "exp_0.001", GL_EXP, 0.0f, 1.0f, 0.001f, 0, 0 },
    { "exp_0.005", GL_EXP, 0.0f, 1.0f, 0.005f, 0, 0 },
    { "exp2_0.001", GL_EXP2, 0.0f, 1.0f, 0.001f, 0, 0 },
    { "exp2_0.003", GL_EXP2, 0.0f, 1.0f, 0.003f, 0, 0 },
    { "linear_ortho", GL_LINEAR, 100.0f, 1000.0f, 1.0f, 1, 0 },
    { "exp_ortho", GL_EXP, 0.0f, 1.0f, 0.005f, 1, 0 },
    { "linear_colour", GL_LINEAR, 100.0f, 1000.0f, 1.0f, 0, 1 },
};

/* e^x for x <= 0 with no C library: e^(x / 1024) from its series, squared ten times */
static double fg_exp(double x)
{
    double y, r;
    int i;
    if (x < -40.0)
        return 0.0;
    y = x / 1024.0;
    r = 1.0 + y * (1.0 + y * (0.5 + y * (1.0 / 6.0 + y / 24.0)));
    for (i = 0; i < 10; i++)
        r *= r;
    return r;
}

/* OpenGL 1.1's fog factor at eye distance z, clamped to [0, 1] */
static double fg_factor(const fg_sub *f, double z)
{
    double v, dz;
    if (!f->mode)
        return 1.0;
    if (f->mode == GL_LINEAR) {
        if (f->end == f->start)
            return 1.0;
        v = ((double)f->end - z) / ((double)f->end - (double)f->start);
    } else if (f->mode == GL_EXP) {
        v = fg_exp(-(double)f->density * z);
    } else {
        dz = (double)f->density * z;
        v = fg_exp(-dz * dz);
    }
    return v < 0.0 ? 0.0 : v > 1.0 ? 1.0 : v;
}

static void fg_set(const fg_sub *f, const GLfloat *fogc)
{
    if (!f->mode) {
        P_glDisable(GL_FOG);
        return;
    }
    P_glEnable(GL_FOG);
    g_touch |= T_FOG;
    P_glFogi(GL_FOG_MODE, (GLint)f->mode);
    P_glFogf(GL_FOG_START, f->start);
    P_glFogf(GL_FOG_END, f->end);
    P_glFogf(GL_FOG_DENSITY, f->density);
    P_glFogfv(GL_FOG_COLOR, fogc);
}

static void fg_gets(void)
{
    getf(GL_FOG_MODE);
    getf(GL_FOG_START);
    getf(GL_FOG_END);
    getf(GL_FOG_DENSITY);
    getf(GL_FOG_COLOR);
}

static void case_fog(void)
{
    static const GLfloat black[4] = { 0.0f, 0.0f, 0.0f, 0.0f }, red[4] = { 1.0f, 0.0f, 0.0f, 1.0f };
    unsigned char v[3 * FG_N], want[3 * FG_N], col[720], wcol[720];
    int r, i, ri, y;
    if (!need(3, I_glFogf, I_glFogi, I_glFogfv))
        return;
    rec("in", "block=12,8 pitch=14,12 x0=8 y0=8 distance=eye read=centre fragment=h:ffffff "
        "fog_colour=h:000000 colour_sub_fragment=h:00ff00 colour_sub_fog=h:ff0000");
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    for (r = 0; r < 11; r++) {
        const fg_sub *f = &g_fgs[r];
        if (f->ortho) {
            P_glMatrixMode(GL_PROJECTION);
            P_glLoadIdentity();
            P_glOrtho(0.0, (double)gw, 0.0, (double)gh, 0.0, 5000.0);
            P_glMatrixMode(GL_MODELVIEW);
            P_glLoadIdentity();
        } else {
            proj_q2_3d();
        }
        fg_set(f, f->colour ? red : black);
        if (r == 1 || r == 5) {
            rec("in", "sub=%s get=after_set", f->name);
            fg_gets();
        }
        if (f->colour)
            col3(0.0f, 1.0f, 0.0f);
        else
            col3(1.0f, 1.0f, 1.0f);
        for (i = 0; i < FG_N; i++) {
            float x0 = (float)(8 + 14 * i), y0 = (float)(8 + 12 * r), X = (float)g_fgx[i];
            if (f->ortho)
                quadz(x0, y0, x0 + 12.0f, y0 + 8.0f, -X);
            else
                quad3(x0, y0, x0 + 12.0f, y0 + 8.0f, X);
        }
    }
    P_glDisable(GL_FOG);
    chk("fog");
    ri = rd("blocks", 8, 8, 14 * FG_N, 12 * 11);
    fr_end();
    for (r = 0; r < 11; r++) {
        const fg_sub *f = &g_fgs[r];
        for (i = 0; i < FG_N; i++) {
            double ff = fg_factor(f, (double)g_fgx[i]);
            memcpy(v + 3 * i, pxp(ri, 8 + 14 * i + 6, 8 + 12 * r + 4), 3);
            if (f->colour) {
                want[3 * i] = (unsigned char)px_byte(1.0 - ff);
                want[3 * i + 1] = (unsigned char)px_byte(ff);
                want[3 * i + 2] = 0;
            } else {
                want[3 * i] = want[3 * i + 1] = want[3 * i + 2] = (unsigned char)px_byte(ff);
            }
        }
        rec("res", "sub=%s mode=%e start=%f end=%f density=%f proj=%s x=%I v=%H want=%H", f->name,
            f->mode, (double)f->start, (double)f->end, (double)f->density,
            f->ortho ? "ortho_eye_z" : "q2_frustum", g_fgx, (unsigned)FG_N, v, 3u * FG_N, want,
            3u * FG_N);
    }
    /* a floor from 20 to 2000 units ahead, 40 below the eye: one column, per-pixel fog */
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    fg_set(&g_fgs[1], black);
    col3(1.0f, 1.0f, 1.0f);
    P_glBegin(GL_QUADS);
    P_glVertex3f(20.0f, 20.0f, -40.0f);
    P_glVertex3f(20.0f, -20.0f, -40.0f);
    P_glVertex3f(2000.0f, -2000.0f, -40.0f);
    P_glVertex3f(2000.0f, 2000.0f, -40.0f);
    P_glEnd();
    P_glDisable(GL_FOG);
    chk("fog-floor");
    ri = rd("floor", gw / 2, 0, 1, 240);
    fr_end();
    for (y = 0; y < 240; y++) {
        /* the floor's distance at the pixel centre: Z = X * 0.75 * (2 yw / H - 1) = -40 */
        double t = 1.0 - 2.0 * ((double)y + 0.5) / (double)gh, X = t > 0.0 ? 40.0 / (0.75 * t) : 1e9;
        memcpy(col + 3 * y, pxp(ri, gw / 2, y), 3);
        wcol[3 * y] = wcol[3 * y + 1] = wcol[3 * y + 2] =
            (unsigned char)(X <= 2000.0 ? px_byte(fg_factor(&g_fgs[1], X)) : 0);
    }
    rec("res", "sub=floor fog=linear start=f:42c80000 end=f:447a0000 x=%i y0=0 v=%H want=%H",
        gw / 2, col, 720u, wcol, 720u);
    /* OpenGL's initial fog state again */
    P_glFogi(GL_FOG_MODE, (GLint)GL_EXP);
    P_glFogf(GL_FOG_DENSITY, 1.0f);
    P_glFogf(GL_FOG_START, 0.0f);
    P_glFogf(GL_FOG_END, 1.0f);
    P_glFogfv(GL_FOG_COLOR, black);
}
