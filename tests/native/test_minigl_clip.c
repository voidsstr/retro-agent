/* test_minigl_clip.c - TRUE-SOURCE test of the clipper in
 * voodoo-cleanroom/minigl/src/clip.c (mgl_clip, with mgl_xform feeding it; WP5 of
 * voodoo-cleanroom/docs/v2-minigl-plan.md, section 4.8 and the mgl_clip contract of section
 * 9.1; clean-room lane, 2026-12-22).
 *
 * M is folded here from the plan's formula, as in test_minigl_xform.c. Asserted, each
 * against the value the bug would give:
 *   - R_PolyBlend's full-screen quad (Quake II, gl_rmain.c: (10, +-100, +-100) under the
 *     "Z going up" rotations) crosses all four side planes; clipped it is the viewport's
 *     four corners, in the input's order, inside 12.4 - unclipped its corners project to
 *     x = -2880 and 3520, outside the chip's +-2048;
 *   - a quad across the far plane is cut at W = 4096 with farclip on (ooz at most 65534.5),
 *     and reaches the transform whole with farclip off, its ooz clamped, not 65535-plus;
 *   - the near plane: a triangle with a vertex behind the eye becomes a quad with every
 *     w >= 4 (no w <= 0 reaches Glide); wholly behind, nothing is left;
 *   - random triangles through every plane: every output vertex inside the viewport within
 *     1/16 pixel (12.4), w > 0, ooz inside [0.5, 65534.5], at most n + 6 vertices, never 1 or
 *     2, and the winding of the input kept;
 *   - two triangles sharing a clipped edge make the same vertex on it bit for bit, though
 *     each holds the edge the other way round (t from the inside end) - computing t from
 *     the edge's own start gives other bits for this data;
 *   - an inside vertex keeps the bits mgl_xform gave it; a made vertex has slot -1 and the
 *     interpolated attributes (colour and texture coordinates before the divide);
 *   - MGL_XF_GENERIC clips like MGL_XF_PERSP; the depth planes of MGL_XF_ORTHO, a reversed
 *     range too; points and segments; refused input (no slot, too many vertices, a cap
 *     the output passes) gives 0.
 */
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
#include "../../voodoo-cleanroom/minigl/src/xform.c"
#include "../../voodoo-cleanroom/minigl/src/clip.c"

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

static FxU32 fbits(float f)
{
    FxU32 u;
    memcpy(&u, &f, 4);
    return u;
}

/* ---- the fold of plan section 3.3 (as test_minigl_xform.c) ---------------------------- */

static void mat_mul(double *r, const double *a, const double *b)
{
    int i, j, k;
    double t[16];
    for (j = 0; j < 4; j++)
        for (i = 0; i < 4; i++) {
            double s = 0.0;
            for (k = 0; k < 4; k++)
                s += a[k * 4 + i] * b[j * 4 + k];
            t[j * 4 + i] = s;
        }
    memcpy(r, t, sizeof t);
}

static void frustum(double *p, double l, double r, double b, double t, double n, double f)
{
    memset(p, 0, 16 * sizeof *p);
    p[0] = 2 * n / (r - l);
    p[5] = 2 * n / (t - b);
    p[8] = (r + l) / (r - l);
    p[9] = (t + b) / (t - b);
    p[10] = -(f + n) / (f - n);
    p[11] = -1;
    p[14] = -2 * f * n / (f - n);
}

static void ortho(double *p, double l, double r, double b, double t, double n, double f)
{
    memset(p, 0, 16 * sizeof *p);
    p[0] = 2 / (r - l);
    p[5] = 2 / (t - b);
    p[10] = -2 / (f - n);
    p[12] = -(r + l) / (r - l);
    p[13] = -(t + b) / (t - b);
    p[14] = -(f + n) / (f - n);
    p[15] = 1;
}

static const double IDENT[16] = { 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1 };
static const double Q2MV[16] = { 0, 0, -1, 0, -1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1 };

static void fold(MglXf *xf, const double *P, const double *MV, int upper, double dn, double df,
                 int kind, int farclip)
{
    double pm[16], sx = 320.0, ox = 320.0, sy, oy, za, zb;
    int k;
    mat_mul(pm, P, MV);
    memset(xf, 0, sizeof *xf);
    sy = upper ? -240.0 : 240.0;
    oy = 240.0;
    za = 65535.0 * (df - dn) * 0.5;
    zb = 65535.0 * (df + dn) * 0.5;
    for (k = 0; k < 4; k++) {
        double r0 = pm[k * 4], r1 = pm[k * 4 + 1], r2 = pm[k * 4 + 2], r3 = pm[k * 4 + 3];
        xf->m[k * 4 + 0] = (float)(sx * r0 + ox * r3);
        xf->m[k * 4 + 1] = (float)(sy * r1 + oy * r3);
        xf->m[k * 4 + 2] = (float)(za * r2 + zb * r3);
        xf->m[k * 4 + 3] = (float)r3;
    }
    xf->za = (float)za;
    xf->zb = (float)zb;
    xf->kind = kind;
    xf->wnear = 4.0f;
    xf->wfar = 4096.0f;
    xf->farclip = farclip;
    xf->px0 = 0.0f;
    xf->px1 = 640.0f;
    xf->py0 = 0.0f;
    xf->py1 = 480.0f;
    xf->ts[0][0] = xf->ts[0][1] = xf->ts[1][0] = xf->ts[1][1] = 256.0f;
    xf->tmu[0] = 0;
    xf->tmu[1] = -1;
}

static void q2_view(MglXf *xf, int kind, int farclip)
{
    double P[16];
    frustum(P, -4, 4, -3, 3, 4, 4096);
    fold(xf, P, Q2MV, 1, 0.0, 1.0, kind, farclip);
}

static MglSlot g_s[64];
static MglWin g_w[64], g_o[80], g_o2[80];

/* an eye-space point as a Quake II object-space slot: eye = (-y, z, -x) */
static void eye_slot(int i, double xe, double ye, double ze)
{
    memset(&g_s[i], 0, sizeof g_s[i]);
    g_s[i].x = (float)-ze;
    g_s[i].y = (float)-xe;
    g_s[i].z = (float)ye;
    g_s[i].r = 10.0f * (float)i;
    g_s[i].g = 100.0f;
    g_s[i].b = 200.0f - (float)i;
    g_s[i].a = 255.0f;
    g_s[i].s0 = (float)i;
    g_s[i].t0 = 0.5f * (float)i;
}

/* signed area of a window-space polygon */
static double area(const MglWin *v, int n)
{
    double a = 0.0;
    int i;
    for (i = 0; i < n; i++) {
        const GrVertex *p = &v[i].v, *q = &v[(i + 1) % n].v;
        a += (double)p->x * q->y - (double)q->x * p->y;
    }
    return a * 0.5;
}

/* every output vertex: inside the viewport within 1/16, w > 0, ooz in range, divided */
static int sane(const MglXf *xf, const MglWin *o, int k, const char **why)
{
    int i;
    for (i = 0; i < k; i++) {
        const GrVertex *v = &o[i].v;
        if (!(o[i].cw > 0.0f)) {
            *why = "w <= 0";
            return 0;
        }
        if (v->x < xf->px0 - 0.0625f || v->x > xf->px1 + 0.0625f || v->y < xf->py0 - 0.0625f ||
            v->y > xf->py1 + 0.0625f) {
            *why = "outside the viewport (12.4)";
            return 0;
        }
        if (!(v->ooz >= 0.5f && v->ooz <= 65534.5f)) {
            *why = "ooz outside [0.5, 65534.5]";
            return 0;
        }
        if (o[i].out != 0) {
            *why = "an output vertex with an outcode";
            return 0;
        }
        if (fabs((double)v->oow * o[i].cw - 1.0) > 1e-5) {
            *why = "oow is not 1 / w";
            return 0;
        }
    }
    return 1;
}

/* the output position of the input vertex with this slot; -1 when it is not there */
static int find_slot(const MglWin *o, int k, int slot_)
{
    int i;
    for (i = 0; i < k; i++)
        if (o[i].slot == slot_)
            return i;
    return -1;
}

/* ---- tests ------------------------------------------------------------------------------ */

TEST(t_polyblend_quad)
{
    static const float corner[4][2] = { { 0, 0 }, { 640, 0 }, { 640, 480 }, { 0, 480 } };
    MglXf xf;
    const char *why = "";
    int i, k, first = -1;
    q2_view(&xf, MGL_XF_PERSP, 1);
    xf.tmu[0] = -1;
    /* R_PolyBlend: glVertex3f (10, 100, 100) (10, -100, 100) (10, -100, -100) (10, 100, -100) */
    for (i = 0; i < 4; i++) {
        memset(&g_s[i], 0, sizeof g_s[i]);
        g_s[i].x = 10.0f;
        g_s[i].y = (i == 0 || i == 3) ? 100.0f : -100.0f;
        g_s[i].z = (i < 2) ? 100.0f : -100.0f;
        g_s[i].r = 255.0f;
        g_s[i].a = 76.5f;
    }
    CHECK_EQ_U(mgl_xform(&xf, g_s, 4, g_w), 0xF);
    for (i = 0; i < 4; i++) {
        /* unclipped, each corner is far outside 12.4's +-2048 */
        double x = g_w[i].cx / g_w[i].cw;
        CHECK(fabs(x) > 2048.0 && g_w[i].out, "the quad's corners are outside the chip's range");
    }
    k = mgl_clip(&xf, g_s, g_w, 4, g_o, 4 + MGL_CLIP_PLANES);
    CHECK_EQ_I(k, 4);
    CHECK(sane(&xf, g_o, k, &why), why);
    for (i = 0; i < k; i++)
        if (fabs(g_o[i].v.x) < 0.01 && fabs(g_o[i].v.y) < 0.01)
            first = i;
    CHECK(first >= 0, "the top-left corner is there");
    if (first >= 0)
        for (i = 0; i < 4 && i < k; i++) {
            const GrVertex *v = &g_o[(first + i) % k].v;
            CHECK(fabs(v->x - corner[i][0]) < 0.01 && fabs(v->y - corner[i][1]) < 0.01,
                  "the corners in the input's order");
            CHECK(v->r == 255.0f && v->g == 0.0f && v->a == 76.5f, "the colour");
            CHECK(fabs(v->oow - 0.1) < 1e-6, "w = 10");
            CHECK_EQ_I(g_o[(first + i) % k].slot, -1);
        }
}

TEST(t_far_plane)
{
    MglXf xf;
    const char *why = "";
    int i, k;
    q2_view(&xf, MGL_XF_PERSP, 1);
    eye_slot(0, -100, -50, -4000);
    eye_slot(1, 100, -50, -4000);
    eye_slot(2, 100, 50, -5000);
    eye_slot(3, -100, 50, -5000);
    CHECK_EQ_U(mgl_xform(&xf, g_s, 4, g_w), MGL_OUT_FAR);
    k = mgl_clip(&xf, g_s, g_w, 4, g_o, 10);
    CHECK_EQ_I(k, 4);
    CHECK(sane(&xf, g_o, k, &why), why);
    for (i = 0; i < k; i++) {
        CHECK(g_o[i].cw <= 4096.01f, "nothing beyond the far plane");
        CHECK(g_o[i].v.ooz <= 65534.5f, "ooz inside");
    }
    /* the two near vertices came through untouched and in order (the output is the input's
       cyclic order, starting where Sutherland-Hodgman starts), the far two were cut at W =
       4096 */
    i = find_slot(g_o, k, 0);
    CHECK(i >= 0, "vertex 0 kept");
    if (i >= 0) {
        CHECK_EQ_I(g_o[(i + 1) % k].slot, 1);
        CHECK_EQ_I(g_o[(i + 2) % k].slot, -1);
        CHECK_EQ_I(g_o[(i + 3) % k].slot, -1);
        CHECK(fabs(g_o[(i + 2) % k].cw - 4096.0) < 0.01 && fabs(g_o[(i + 3) % k].cw - 4096.0) < 0.01,
              "cut at 4096");
        CHECK(fbits(g_o[(i + 2) % k].v.ooz) != fbits(65535.0f), "not the far plane's raw 65535");
    }
    /* farclip off: no FAR outcode, the transform clamps the ooz */
    xf.farclip = 0;
    CHECK_EQ_U(mgl_xform(&xf, g_s, 4, g_w), 0);
    CHECK_EQ_U(fbits(g_w[2].v.ooz), fbits(65534.5f));
    CHECK(g_w[2].cz / g_w[2].cw > 65535.0f, "unclamped it would pass 65535");
}

TEST(t_near_plane)
{
    MglXf xf;
    const char *why = "";
    int i, k;
    q2_view(&xf, MGL_XF_PERSP, 1);
    eye_slot(0, -5, -5, -20);
    eye_slot(1, 5, -5, -20);
    eye_slot(2, 0, 5, 10);          /* behind the eye */
    mgl_xform(&xf, g_s, 3, g_w);
    CHECK(g_w[2].out & MGL_OUT_NEAR, "behind is NEAR");
    k = mgl_clip(&xf, g_s, g_w, 3, g_o, 9);
    CHECK_EQ_I(k, 4);
    CHECK(sane(&xf, g_o, k, &why), why);
    for (i = 0; i < k; i++)
        CHECK(g_o[i].cw >= 3.9999f, "w >= the near plane");
    /* the order: 0, 1 untouched and in order, then the two cuts */
    i = find_slot(g_o, k, 0);
    CHECK(i >= 0, "vertex 0 kept");
    if (i >= 0) {
        CHECK_EQ_I(g_o[(i + 1) % k].slot, 1);
        CHECK_EQ_I(g_o[(i + 2) % k].slot, -1);
        CHECK_EQ_I(g_o[(i + 3) % k].slot, -1);
        CHECK(memcmp(&g_o[i], &g_w[0], sizeof g_o[0]) == 0, "an inside vertex keeps its bits");
    }
    /* two behind: a triangle is left (the cuts inside the side planes); all behind: nothing */
    eye_slot(0, -1, -1, -20);
    eye_slot(1, 1, -1, 30);
    eye_slot(2, 0, 1, 10);
    mgl_xform(&xf, g_s, 3, g_w);
    k = mgl_clip(&xf, g_s, g_w, 3, g_o, 9);
    CHECK_EQ_I(k, 3);
    CHECK(sane(&xf, g_o, k, &why), why);
    eye_slot(0, -1, -1, 20);
    mgl_xform(&xf, g_s, 3, g_w);
    CHECK_EQ_I(mgl_clip(&xf, g_s, g_w, 3, g_o, 9), 0);
}

TEST(t_interpolated_attributes)
{
    MglXf xf;
    int k, i;
    q2_view(&xf, MGL_XF_PERSP, 1);
    /* a segment-like triangle across the right plane at constant W = 10: t is exact-ish */
    eye_slot(0, 0, 0, -10);
    eye_slot(1, 20, 0, -10);        /* right of the frustum (half-width 10 at W = 10) */
    eye_slot(2, 0, 5, -10);
    g_s[0].r = 0.0f;
    g_s[1].r = 200.0f;
    g_s[0].s0 = 0.0f;
    g_s[1].s0 = 2.0f;
    mgl_xform(&xf, g_s, 3, g_w);
    k = mgl_clip(&xf, g_s, g_w, 3, g_o, 9);
    CHECK_EQ_I(k, 4);
    for (i = 0; i < k; i++)
        if (g_o[i].slot == -1 && fabs(g_o[i].v.y - 240.0) < 0.01) {
            /* on edge 0-1 at x = 10 of 20: half way */
            CHECK(fabs(g_o[i].v.x - 640.0) < 0.01, "on the right plane");
            CHECK(fabs(g_o[i].v.r - 100.0) < 0.01, "the colour interpolated");
            CHECK(fabs(g_o[i].v.tmuvtx[0].sow - 1.0 * 256.0 * 0.1) < 1e-3,
                  "s interpolated before the divide, then (s ts) oow");
        }
}

TEST(t_random_triangles)
{
    MglXf xf;
    const char *why = "";
    unsigned seed = 12345;
    int t, kind, bad = 0, wind_bad = 0, sizes = 0, max_k = 0;
    for (kind = MGL_XF_PERSP; kind <= MGL_XF_GENERIC; kind++) {
        q2_view(&xf, kind, 1);
        for (t = 0; t < 20000; t++) {
            int i, k, behind = 0;
            FxU32 ands = ~0u, ors = 0;
            for (i = 0; i < 3; i++) {
                double v[3];
                int j;
                for (j = 0; j < 3; j++) {
                    seed = seed * 1103515245u + 12345u;
                    v[j] = ((double)(seed >> 8) / 16777216.0) * 2.0 - 1.0;
                }
                eye_slot(i, v[0] * 300.0, v[1] * 300.0, -v[2] * 2000.0 - 1500.0);
            }
            mgl_xform(&xf, g_s, 3, g_w);
            for (i = 0; i < 3; i++) {
                ands &= g_w[i].out;
                ors |= g_w[i].out;
                if (g_w[i].cw <= 0.0f)
                    behind = 1;
            }
            if (!ors || ands)
                continue;
            k = mgl_clip(&xf, g_s, g_w, 3, g_o, 3 + MGL_CLIP_PLANES);
            if (k > max_k)
                max_k = k;
            if (k == 1 || k == 2 || k > 3 + MGL_CLIP_PLANES)
                sizes++;
            if (k >= 3 && !sane(&xf, g_o, k, &why)) {
                if (!bad)
                    fprintf(stderr, "    triangle %d (kind %d): %s\n", t, kind, why);
                bad++;
            }
            if (k >= 3 && !behind) {
                /* the window-space winding of the unclipped triangle is kept */
                double a0 = 0.0, a1 = area(g_o, k);
                for (i = 0; i < 3; i++) {
                    int j = (i + 1) % 3;
                    double xi = g_w[i].cx / g_w[i].cw, yi = g_w[i].cy / g_w[i].cw;
                    double xj = g_w[j].cx / g_w[j].cw, yj = g_w[j].cy / g_w[j].cw;
                    a0 += xi * yj - xj * yi;
                }
                if (fabs(a1) > 1.0 && (a0 > 0) != (a1 > 0))
                    wind_bad++;
            }
        }
    }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(wind_bad, 0);
    CHECK_EQ_I(sizes, 0);
    CHECK(max_k >= 6, "the random set reached polygons of 6 or more");
}

TEST(t_shared_edge)
{
    MglXf xf;
    unsigned seed = 777;
    int trial, found = 0, same = 0, differs = 0;
    q2_view(&xf, MGL_XF_PERSP, 1);
    for (trial = 0; trial < 2000 && found < 50; trial++) {
        int i, ka, kb, j;
        double r[4];
        for (i = 0; i < 4; i++) {
            seed = seed * 1103515245u + 12345u;
            r[i] = (double)(seed >> 8) / 16777216.0;
        }
        /* P inside, Q right of the frustum, R and S inside on either side of PQ */
        eye_slot(0, 2.0 + r[0], 1.0, -10.0 - r[1]);         /* P */
        eye_slot(1, 30.0 + 10.0 * r[2], -1.0, -12.0);       /* Q */
        eye_slot(2, 0.0, 6.0 + r[3], -11.0);                /* R */
        eye_slot(3, 0.0, -6.0 - r[3], -11.0);               /* S */
        mgl_xform(&xf, g_s, 4, g_w);
        if (g_w[0].out || !(g_w[1].out & MGL_OUT_X1) || g_w[2].out || g_w[3].out)
            continue;
        {
            MglWin a[3], b[3];
            a[0] = g_w[0];
            a[1] = g_w[1];
            a[2] = g_w[2];          /* (P, Q, R) */
            b[0] = g_w[1];
            b[1] = g_w[0];
            b[2] = g_w[3];          /* (Q, P, S) */
            ka = mgl_clip(&xf, g_s, a, 3, g_o, 9);
            kb = mgl_clip(&xf, g_s, b, 3, g_o2, 9);
        }
        found++;
        {
            /* t from the edge's own start (Q, outside) would give other bits for some */
            float dp = 640.0f * g_w[0].cw - g_w[0].cx, dq = 640.0f * g_w[1].cw - g_w[1].cx;
            float t_in = dp / (dp - dq), t_out = dq / (dq - dp);
            float x_in = g_w[0].cx + t_in * (g_w[1].cx - g_w[0].cx);
            float x_out = g_w[1].cx + t_out * (g_w[0].cx - g_w[1].cx);
            float w_in = g_w[0].cw + t_in * (g_w[1].cw - g_w[0].cw);
            float w_out = g_w[1].cw + t_out * (g_w[0].cw - g_w[1].cw);
            if (fbits(x_in) != fbits(x_out) || fbits(w_in) != fbits(w_out))
                differs++;
        }
        /* the vertex on PQ: in g_o made from (P inside, Q outside); look for it in g_o2 */
        for (i = 0; i < ka; i++) {
            if (g_o[i].slot != -1 || fabs(g_o[i].v.x - 640.0) > 0.01)
                continue;
            for (j = 0; j < kb; j++) {
                if (g_o2[j].slot == -1 && memcmp(&g_o[i], &g_o2[j], sizeof g_o[i]) == 0) {
                    same++;
                    break;
                }
            }
        }
    }
    CHECK(found >= 50, "enough shared-edge cases");
    CHECK_EQ_I(same, found);       /* one bit-identical vertex on PQ per pair */
    CHECK(differs > 0, "for some of these edges the other direction gives other bits");
}

TEST(t_generic_and_ortho)
{
    MglXf xp, xg, xo;
    double P[16];
    int i, kp, kg, k;
    const char *why = "";
    q2_view(&xp, MGL_XF_PERSP, 1);
    q2_view(&xg, MGL_XF_GENERIC, 1);
    eye_slot(0, -5, -5, -20);
    eye_slot(1, 5, -5, -20);
    eye_slot(2, 0, 5, 10);
    mgl_xform(&xp, g_s, 3, g_w);
    kp = mgl_clip(&xp, g_s, g_w, 3, g_o, 9);
    mgl_xform(&xg, g_s, 3, g_w);
    kg = mgl_clip(&xg, g_s, g_w, 3, g_o2, 9);
    CHECK_EQ_I(kp, 4);
    CHECK_EQ_I(kg, 4);
    for (i = 0; i < 4 && i < kg; i++)
        CHECK(fabs(g_o[i].v.x - g_o2[i].v.x) < 0.01 && fabs(g_o[i].v.y - g_o2[i].v.y) < 0.01 &&
                  fabs(g_o[i].v.ooz - g_o2[i].v.ooz) < 0.5,
              "GENERIC clips where PERSP does");
    CHECK(sane(&xg, g_o2, kg, &why), why);
    /* GENERIC with no far plane: the w plane still keeps w > 0 */
    xg.farclip = 0;
    mgl_xform(&xg, g_s, 3, g_w);
    kg = mgl_clip(&xg, g_s, g_w, 3, g_o2, 9);
    CHECK_EQ_I(kg, 4);
    CHECK(sane(&xg, g_o2, kg, &why), why);
    /* ORTHO: a quad through both depth planes, normal and reversed range */
    for (i = 0; i < 2; i++) {
        int j;
        ortho(P, 0, 640, 480, 0, -100, 100);
        fold(&xo, P, IDENT, 1, i ? 1.0 : 0.0, i ? 0.5 : 1.0, MGL_XF_ORTHO, 1);
        for (j = 0; j < 4; j++) {
            memset(&g_s[j], 0, sizeof g_s[j]);
            g_s[j].x = (j == 1 || j == 2) ? 300.0f : 100.0f;
            g_s[j].y = j < 2 ? 100.0f : 300.0f;
            g_s[j].z = j < 2 ? 200.0f : -200.0f;    /* z_clip -2 .. 2 */
        }
        mgl_xform(&xo, g_s, 4, g_w);
        CHECK_EQ_U(g_w[0].out, MGL_OUT_NEAR);
        CHECK_EQ_U(g_w[2].out, MGL_OUT_FAR);
        k = mgl_clip(&xo, g_s, g_w, 4, g_o, 10);
        CHECK_EQ_I(k, 4);
        CHECK(sane(&xo, g_o, k, &why), why);
        for (j = 0; j < k; j++)
            CHECK(g_o[j].v.y > 149.99f && g_o[j].v.y < 250.01f, "cut at z_clip -1 and 1");
    }
}

TEST(t_points_segments_refusals)
{
    MglXf xf;
    MglWin big[70];
    int i, k;
    q2_view(&xf, MGL_XF_PERSP, 1);
    eye_slot(0, 0, 0, -10);
    eye_slot(1, 30, 0, -10);
    mgl_xform(&xf, g_s, 2, g_w);
    CHECK_EQ_I(mgl_clip(&xf, g_s, g_w, 1, g_o, 7), 1);
    CHECK(memcmp(&g_o[0], &g_w[0], sizeof g_o[0]) == 0, "a point inside, whole");
    CHECK_EQ_I(mgl_clip(&xf, g_s, g_w + 1, 1, g_o, 7), 0);
    k = mgl_clip(&xf, g_s, g_w, 2, g_o, 8);
    CHECK_EQ_I(k, 2);
    CHECK(fabs(g_o[1].v.x - 640.0) < 0.01 && g_o[1].slot == -1, "the segment cut at x = 640");
    CHECK_EQ_I(g_o[0].slot, 0);
    /* refusals */
    g_w[5] = g_w[0];
    g_w[5].slot = -1;
    g_w[6] = g_w[1];
    g_w[7] = g_w[0];
    CHECK_EQ_I(mgl_clip(&xf, g_s, g_w + 5, 3, g_o, 9), 0);
    for (i = 0; i < 70; i++)
        big[i] = g_w[i & 1];
    CHECK_EQ_I(mgl_clip(&xf, g_s, big, 70, g_o, 80), 0);
    eye_slot(2, 0, 5, -10);
    mgl_xform(&xf, g_s, 3, g_w);
    CHECK_EQ_I(mgl_clip(&xf, g_s, g_w, 3, g_o, 3), 0);     /* 4 out, room for 3 */
    CHECK_EQ_I(mgl_clip(&xf, g_s, g_w, 3, g_o, 4), 4);
}

MUNIT_MAIN("minigl clip", {
    RUN(t_polyblend_quad);
    RUN(t_far_plane);
    RUN(t_near_plane);
    RUN(t_interpolated_attributes);
    RUN(t_random_triangles);
    RUN(t_shared_edge);
    RUN(t_generic_and_ortho);
    RUN(t_points_segments_refusals);
})
