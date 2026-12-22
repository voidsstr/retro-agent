/* test_minigl_xform.c - TRUE-SOURCE test of the transform in
 * voodoo-cleanroom/minigl/src/xform.c (mgl_xform; WP5 of voodoo-cleanroom/docs/v2-minigl-plan.md,
 * sections 3.3 and 4.8 and the MglXf contract of section 9.1; clean-room lane, 2026-12-22).
 *
 * M is folded here from the plan's formula (depth range . viewport . projection . modelview,
 * in double, stored as float), so the test does not depend on matrix.c. Asserted, each
 * against the value the bug would give:
 *   - 2D: glOrtho(0, 640, 480, 0) with a 640x480 viewport maps pixel (x, y) to Glide (x, y)
 *     bit for bit under GR_ORIGIN_UPPER_LEFT, the corners included (not y = 480 - y, which
 *     is GR_ORIGIN_LOWER_LEFT's answer), with oow 1 and no divide;
 *   - 3D: the top edge of Quake II's frustum is Glide y = 0 under UPPER_LEFT and 480 under
 *     LOWER_LEFT; x and y are window coordinates after the divide;
 *   - depth range to ooz: (0, 1), the weapon range (0, 0.3), gl_ztrick's (0, 0.49999) and
 *     (1, 0.5): the near and far ends land on 65535 n and 65535 f, the reversed range
 *     decreases with distance, the two ztrick halves do not overlap, and every ooz is
 *     inside [0.5, 65534.5] (not 0 or 65535, the unclamped ends);
 *   - the outcodes: each side plane, near and far as W tests under MGL_XF_PERSP (on the
 *     plane is inside), far only while farclip is set, the depth planes under MGL_XF_ORTHO
 *     with A > 0 and A < 0 (a reversed range is not "everything outside");
 *   - nothing at w <= 0 is accepted, under every kind: w = 0, -0, negative, a near plane at
 *     or behind the eye, and MGL_XF_GENERIC's w below 1/65536 with and without the far
 *     plane; a vertex with an outcode is not divided (its GrVertex is left alone);
 *   - the colour is copied bit for bit; unit u's coordinates go to tmuvtx[tmu[u]] as
 *     (s ts) oow, not s (ts oow); a TMU no unit uses keeps its old words;
 *   - the return value is the OR of the outcodes; slot is the index; v.z is 0; cx..cw are
 *     M (x, y, z, 1) summed left to right (m0 x + m4 y + m8 z + m12), not right to left,
 *     until observed: Q12.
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

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

static FxU32 fbits(float f)
{
    FxU32 u;
    memcpy(&u, &f, 4);
    return u;
}

static float bitsf(FxU32 u)
{
    float f;
    memcpy(&f, &u, 4);
    return f;
}

/* ---- the fold of plan section 3.3, in the test's own code ---------------------------- */

static void mat_mul(double *r, const double *a, const double *b)   /* r = a b, column-major */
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
/* Quake II's R_SetupGL: glRotatef(-90, 1, 0, 0); glRotatef(90, 0, 0, 1) - eye = (-y, z, -x) */
static const double Q2MV[16] = { 0, 0, -1, 0, -1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1 };

typedef struct View {
    int vx, vy, vw, vh, H, upper;
    double dn, df;
    int kind, farclip;
    double wn, wf;
} View;

static void fold(MglXf *xf, const double *P, const double *MV, const View *v)
{
    double pm[16], sx, ox, sy, oy, za, zb;
    int k;
    mat_mul(pm, P, MV);
    memset(xf, 0, sizeof *xf);
    sx = v->vw * 0.5;
    ox = v->vx + v->vw * 0.5;
    if (v->upper) {
        sy = -v->vh * 0.5;
        oy = v->H - v->vy - v->vh * 0.5;
    } else {
        sy = v->vh * 0.5;
        oy = v->vy + v->vh * 0.5;
    }
    za = 65535.0 * (v->df - v->dn) * 0.5;
    zb = 65535.0 * (v->df + v->dn) * 0.5;
    for (k = 0; k < 4; k++) {
        double r0 = pm[k * 4], r1 = pm[k * 4 + 1], r2 = pm[k * 4 + 2], r3 = pm[k * 4 + 3];
        xf->m[k * 4 + 0] = (float)(sx * r0 + ox * r3);
        xf->m[k * 4 + 1] = (float)(sy * r1 + oy * r3);
        xf->m[k * 4 + 2] = (float)(za * r2 + zb * r3);
        xf->m[k * 4 + 3] = (float)r3;
    }
    xf->za = (float)za;
    xf->zb = (float)zb;
    xf->kind = v->kind;
    xf->wnear = (float)v->wn;
    xf->wfar = (float)v->wf;
    xf->farclip = v->farclip;
    xf->px0 = (float)v->vx;
    xf->px1 = (float)(v->vx + v->vw);
    if (v->upper) {
        xf->py0 = (float)(v->H - v->vy - v->vh);
        xf->py1 = (float)(v->H - v->vy);
    } else {
        xf->py0 = (float)v->vy;
        xf->py1 = (float)(v->vy + v->vh);
    }
    xf->ts[0][0] = xf->ts[0][1] = xf->ts[1][0] = xf->ts[1][1] = 256.0f;
    xf->tmu[0] = -1;
    xf->tmu[1] = -1;
}

/* Quake II's 3D view at 640x480: MYgluPerspective(73.74, 4/3, 4, 4096) = glFrustum(-4, 4,
 * -3, 3, 4, 4096) */
static void q2_view(MglXf *xf, int upper, double dn, double df, int kind, int farclip)
{
    double P[16];
    View v = { 0, 0, 640, 480, 480, upper, dn, df, kind, farclip, 4.0, 4096.0 };
    frustum(P, -4, 4, -3, 3, 4, 4096);
    fold(xf, P, Q2MV, &v);
}

static void q2_2d(MglXf *xf, int upper)
{
    double P[16];
    View v = { 0, 0, 640, 480, 480, upper, 0.0, 1.0, MGL_XF_ORTHO, 1, 0, 0 };
    ortho(P, 0, 640, 480, 0, -99999, 99999);
    fold(xf, P, IDENT, &v);
}

static MglSlot g_s[64];
static MglWin g_w[64];

static void slot(int i, float x, float y, float z)
{
    memset(&g_s[i], 0, sizeof g_s[i]);
    g_s[i].x = x;
    g_s[i].y = y;
    g_s[i].z = z;
    g_s[i].r = 10.0f + (float)i;
    g_s[i].g = 20.0f;
    g_s[i].b = 30.0f;
    g_s[i].a = 255.0f;
}

/* an eye-space point (x_e, y_e, z_e) as a Quake II object-space slot: eye = (-y, z, -x) */
static void eye_slot(int i, float xe, float ye, float ze)
{
    slot(i, -ze, -xe, ye);
}

/* window depth of a Quake II frustum point at W, as 65535 (n + (f - n) zw), in double */
static double q2_ooz(double W, double dn, double df)
{
    double n = 4.0, f = 4096.0;
    double zndc = (f + n) / (f - n) - 2.0 * f * n / ((f - n) * W);
    double zw = (zndc + 1.0) * 0.5;
    return 65535.0 * (dn + (df - dn) * zw);
}

/* ---- tests ------------------------------------------------------------------------------ */

TEST(t_2d_pixel_corners)
{
    static const float px[][2] = { { 0, 0 }, { 640, 0 }, { 640, 480 }, { 0, 480 },
                                   { 0.5f, 0.5f }, { 639.5f, 479.5f }, { 320, 240 } };
    MglXf xf;
    int i, n = (int)(sizeof px / sizeof px[0]);
    FxU32 all;
    q2_2d(&xf, 1);
    for (i = 0; i < n; i++)
        slot(i, px[i][0], px[i][1], 0.0f);
    all = mgl_xform(&xf, g_s, n, g_w);
    CHECK_EQ_U(all, 0);
    for (i = 0; i < n; i++) {
        CHECK_EQ_U(g_w[i].out, 0);
        CHECK_EQ_U(fbits(g_w[i].v.x), fbits(px[i][0]));
        CHECK_EQ_U(fbits(g_w[i].v.y), fbits(px[i][1]));
        CHECK_EQ_U(fbits(g_w[i].v.oow), fbits(1.0f));
        CHECK_EQ_U(fbits(g_w[i].cw), fbits(1.0f));
        CHECK(g_w[i].v.ooz == 32767.5f, "z = 0 in glOrtho(-99999, 99999) is mid-range");
    }
    /* the other origin: y = 480 - y, the answer UPPER_LEFT must not give */
    q2_2d(&xf, 0);
    mgl_xform(&xf, g_s, n, g_w);
    CHECK_EQ_U(fbits(g_w[0].v.y), fbits(480.0f));
    CHECK_EQ_U(fbits(g_w[2].v.y), fbits(0.0f));
    CHECK_EQ_U(fbits(g_w[4].v.y), fbits(479.5f));
}

TEST(t_2d_side_outcodes)
{
    MglXf xf;
    q2_2d(&xf, 1);
    slot(0, -1, 10, 0);
    slot(1, 641, 10, 0);
    slot(2, 10, -1, 0);
    slot(3, 10, 481, 0);
    slot(4, -1, -1, 0);
    slot(5, 640, 480, 0);   /* on the planes: inside */
    slot(6, -0.0625f, 0, 0);
    CHECK_EQ_U(mgl_xform(&xf, g_s, 7, g_w),
               MGL_OUT_X0 | MGL_OUT_X1 | MGL_OUT_Y0 | MGL_OUT_Y1);
    CHECK_EQ_U(g_w[0].out, MGL_OUT_X0);
    CHECK_EQ_U(g_w[1].out, MGL_OUT_X1);
    CHECK_EQ_U(g_w[2].out, MGL_OUT_Y0);
    CHECK_EQ_U(g_w[3].out, MGL_OUT_Y1);
    CHECK_EQ_U(g_w[4].out, MGL_OUT_X0 | MGL_OUT_Y0);
    CHECK_EQ_U(g_w[5].out, 0);
    CHECK_EQ_U(g_w[6].out, MGL_OUT_X0);
    /* the planes in the other order (px0 > px1) give the same answer */
    {
        float t = xf.px0;
        xf.px0 = xf.px1;
        xf.px1 = t;
        t = xf.py0;
        xf.py0 = xf.py1;
        xf.py1 = t;
        mgl_xform(&xf, g_s, 7, g_w);
        CHECK_EQ_U(g_w[0].out, MGL_OUT_X0);
        CHECK_EQ_U(g_w[1].out, MGL_OUT_X1);
        CHECK_EQ_U(g_w[3].out, MGL_OUT_Y1);
        CHECK_EQ_U(g_w[5].out, 0);
    }
}

TEST(t_3d_y_origin)
{
    MglXf xf;
    /* the top edge at W = 4 (eye y = 3) and the right edge (eye x = 4) */
    q2_view(&xf, 1, 0.0, 1.0, MGL_XF_PERSP, 1);
    eye_slot(0, 0.0f, 3.0f, -4.0f);
    eye_slot(1, 4.0f, 0.0f, -4.0f);
    eye_slot(2, 0.0f, 0.0f, -100.0f);
    CHECK_EQ_U(mgl_xform(&xf, g_s, 3, g_w), 0);
    CHECK(fabs(g_w[0].v.y - 0.0) < 1e-3, "upper left: the top edge is y = 0");
    CHECK(fabs(g_w[0].v.x - 320.0) < 1e-3, "the centre column");
    CHECK(fabs(g_w[1].v.x - 640.0) < 1e-3, "the right edge is x = 640");
    CHECK(fabs(g_w[2].v.y - 240.0) < 1e-3 && fabs(g_w[2].v.x - 320.0) < 1e-3,
          "the view axis is the screen centre");
    CHECK(fabs(g_w[0].v.oow - 0.25) < 1e-7, "oow = 1 / W");
    q2_view(&xf, 0, 0.0, 1.0, MGL_XF_PERSP, 1);
    mgl_xform(&xf, g_s, 3, g_w);
    CHECK(fabs(g_w[0].v.y - 480.0) < 1e-3, "lower left: the top edge is y = 480");
}

TEST(t_depth_ranges)
{
    static const double rng[4][2] = { { 0, 1 }, { 0, 0.3 }, { 0, 0.49999 }, { 1, 0.5 } };
    static const float W[] = { 4.0f, 8.0f, 100.0f, 4096.0f };
    double lo[4], hi[4];
    MglXf xf;
    int r, i;
    for (r = 0; r < 4; r++) {
        q2_view(&xf, 1, rng[r][0], rng[r][1], MGL_XF_PERSP, 1);
        for (i = 0; i < 4; i++)
            eye_slot(i, 0.0f, 0.0f, -W[i]);
        CHECK_EQ_U(mgl_xform(&xf, g_s, 4, g_w), 0);
        lo[r] = 1e9;
        hi[r] = -1e9;
        for (i = 0; i < 4; i++) {
            double want = q2_ooz(W[i], rng[r][0], rng[r][1]);
            double got = g_w[i].v.ooz;
            if (want < 0.5)
                want = 0.5;
            if (want > 65534.5)
                want = 65534.5;
            CHECK(fabs(got - want) <= 0.02 + want * 2e-7, "ooz = 65535 (n + (f - n) zw)");
            CHECK(got >= 0.5 && got <= 65534.5, "ooz inside [0.5, 65534.5]");
            if (got < lo[r])
                lo[r] = got;
            if (got > hi[r])
                hi[r] = got;
        }
        if (rng[r][0] > rng[r][1])
            CHECK(g_w[1].v.ooz > g_w[2].v.ooz, "a reversed range decreases with distance");
        else
            CHECK(g_w[1].v.ooz < g_w[2].v.ooz, "a range increases with distance");
    }
    /* the ends: (0, 1) near would be 0 and far 65535 - both clamped by half a unit */
    q2_view(&xf, 1, 0.0, 1.0, MGL_XF_PERSP, 1);
    eye_slot(0, 0, 0, -4.0f);
    eye_slot(1, 0, 0, -4096.0f);
    mgl_xform(&xf, g_s, 2, g_w);
    CHECK_EQ_U(fbits(g_w[0].v.ooz), fbits(0.5f));
    CHECK_EQ_U(fbits(g_w[1].v.ooz), fbits(65534.5f));
    CHECK(q2_ooz(4.0, 0, 1) < 0.5 && q2_ooz(4096.0, 0, 1) > 65534.5,
          "unclamped, the ends are outside the margin");
    /* the weapon range's far end is 0.3 of the scale */
    CHECK(fabs(hi[1] - 0.3 * 65535.0) < 0.05, "weapon range far end 19660.5");
    /* ztrick: (0, 0.49999) ends at 32766.84, (1, 0.5) ends at 32767.5: no overlap */
    CHECK(fabs(hi[2] - 0.49999 * 65535.0) < 0.05, "ztrick even frame far end");
    CHECK(fabs(lo[3] - 0.5 * 65535.0) < 0.05, "ztrick odd frame far end");
    CHECK(hi[2] < lo[3], "the ztrick halves do not overlap");
    CHECK_EQ_U(fbits(hi[3]), fbits(65534.5f));  /* (1, 0.5)'s near end, 65535, clamped */
}

TEST(t_persp_outcodes)
{
    MglXf xf;
    q2_view(&xf, 1, 0.0, 1.0, MGL_XF_PERSP, 1);
    eye_slot(0, -20, 0, -10);       /* left */
    eye_slot(1, 20, 0, -10);        /* right */
    eye_slot(2, 0, 20, -10);        /* above: GR_ORIGIN_UPPER_LEFT's y < 0, the py0 plane */
    eye_slot(3, 0, -20, -10);       /* below */
    eye_slot(4, 0, 0, -2);          /* in front of the near plane */
    eye_slot(5, 0, 0, -5000);       /* beyond the far plane */
    eye_slot(6, 0, 0, -4);          /* on the near plane: inside */
    eye_slot(7, 0, 0, -4096);       /* on the far plane: inside */
    eye_slot(8, 0, 0, 5);           /* behind the eye */
    CHECK_EQ_U(mgl_xform(&xf, g_s, 9, g_w), 0x3F);
    CHECK_EQ_U(g_w[0].out, MGL_OUT_X0);
    CHECK_EQ_U(g_w[1].out, MGL_OUT_X1);
    CHECK_EQ_U(g_w[2].out, MGL_OUT_Y0);
    CHECK_EQ_U(g_w[3].out, MGL_OUT_Y1);
    CHECK_EQ_U(g_w[4].out, MGL_OUT_NEAR);
    CHECK_EQ_U(g_w[5].out, MGL_OUT_FAR);
    CHECK_EQ_U(g_w[6].out, 0);
    CHECK_EQ_U(g_w[7].out, 0);
    CHECK(g_w[8].out & MGL_OUT_NEAR, "behind the eye is NEAR");
    /* lower left: above the view is beyond py1 */
    q2_view(&xf, 0, 0.0, 1.0, MGL_XF_PERSP, 1);
    mgl_xform(&xf, g_s, 4, g_w);
    CHECK_EQ_U(g_w[2].out, MGL_OUT_Y1);
    CHECK_EQ_U(g_w[3].out, MGL_OUT_Y0);
    /* farclip off: beyond the far plane is drawn (its ooz clamped) */
    q2_view(&xf, 1, 0.0, 1.0, MGL_XF_PERSP, 0);
    mgl_xform(&xf, g_s, 9, g_w);
    CHECK_EQ_U(g_w[5].out, 0);
    CHECK_EQ_U(fbits(g_w[5].v.ooz), fbits(65534.5f));
    CHECK(q2_ooz(5000.0, 0, 1) > 65535.0, "unclamped it would wrap the Z iterator");
}

TEST(t_ortho_depth_planes)
{
    static const double rng[2][2] = { { 0, 1 }, { 1, 0.5 } };
    double P[16];
    MglXf xf;
    int r;
    for (r = 0; r < 2; r++) {
        View v = { 0, 0, 640, 480, 480, 1, rng[r][0], rng[r][1], MGL_XF_ORTHO, 1, 0, 0 };
        ortho(P, 0, 640, 480, 0, -100, 100);   /* z_clip = -z / 100 */
        fold(&xf, P, IDENT, &v);
        slot(0, 10, 10, 0);         /* z_clip 0 */
        slot(1, 10, 10, -101);      /* z_clip 1.01: beyond far */
        slot(2, 10, 10, 101);       /* z_clip -1.01: in front of near */
        slot(3, 10, 10, 100);       /* z_clip -1: on the near plane */
        slot(4, 10, 10, -100);      /* on the far plane */
        mgl_xform(&xf, g_s, 5, g_w);
        CHECK_EQ_U(g_w[0].out, 0);  /* a reversed range is not "everything outside" */
        CHECK_EQ_U(g_w[1].out, MGL_OUT_FAR);
        CHECK_EQ_U(g_w[2].out, MGL_OUT_NEAR);
        CHECK_EQ_U(g_w[3].out, 0);
        CHECK_EQ_U(g_w[4].out, 0);
        CHECK(fabs(g_w[3].v.ooz - (rng[r][0] ? 65534.5 : 0.5)) < 1e-3, "the near end");
        xf.farclip = 0;
        mgl_xform(&xf, g_s, 5, g_w);
        CHECK_EQ_U(g_w[1].out, 0);
        CHECK(g_w[1].v.ooz >= 0.5f && g_w[1].v.ooz <= 65534.5f, "clamped");
    }
    /* a depth range of one value has no depth planes */
    {
        View v = { 0, 0, 640, 480, 480, 1, 0.5, 0.5, MGL_XF_ORTHO, 1, 0, 0 };
        ortho(P, 0, 640, 480, 0, -100, 100);
        fold(&xf, P, IDENT, &v);
        mgl_xform(&xf, g_s, 5, g_w);
        CHECK_EQ_U(g_w[1].out | g_w[2].out, 0);
        CHECK(g_w[1].v.ooz == 32767.5f, "every z is 65535 x 0.5");
    }
}

TEST(t_nothing_at_w_le_0)
{
    static const float bad[] = { 0.0f, -0.0f, -1.0f, -1e-30f, 1e-7f };
    MglXf xf;
    double P[16];
    int i, kind;
    /* M with w' = the slot's z, x' = y' = 1 and z' = 0: w is the input itself */
    for (kind = MGL_XF_PERSP; kind <= MGL_XF_GENERIC; kind++) {
        memset(&xf, 0, sizeof xf);
        xf.m[12] = 1.0f;
        xf.m[13] = 1.0f;
        xf.m[11] = 1.0f;            /* w' = z */
        xf.kind = kind;
        xf.wnear = 4.0f;
        xf.wfar = 4096.0f;
        xf.farclip = 0;
        xf.px0 = -1e30f;
        xf.px1 = 1e30f;
        xf.py0 = -1e30f;
        xf.py1 = 1e30f;
        xf.tmu[0] = xf.tmu[1] = -1;
        for (i = 0; i < 5; i++) {
            slot(i, 0, 0, bad[i]);
            memset(&g_w[i], 0xAB, sizeof g_w[i]);
        }
        slot(5, 0, 0, 8.0f);
        memset(&g_w[5], 0xAB, sizeof g_w[5]);
        mgl_xform(&xf, g_s, 6, g_w);
        for (i = 0; i < 5; i++) {
            CHECK(g_w[i].out & MGL_OUT_NEAR, "w <= 0 (or below the w plane) is NEAR");
            CHECK_EQ_U(fbits(g_w[i].v.x), 0xABABABABu);     /* no divide, nothing written */
            CHECK_EQ_I(g_w[i].slot, i);
        }
        CHECK_EQ_U(g_w[5].out, 0);
        CHECK_EQ_U(fbits(g_w[5].v.oow), fbits(0.125f));
    }
    /* a near plane at or behind the eye still refuses w <= 0 */
    xf.kind = MGL_XF_PERSP;
    xf.wnear = -1.0f;
    mgl_xform(&xf, g_s, 6, g_w);
    for (i = 0; i < 4; i++)
        CHECK(g_w[i].out & MGL_OUT_NEAR, "wnear <= 0: w <= 0 is still NEAR");
    /* MGL_XF_GENERIC with a real projection, both farclip settings: behind the eye is NEAR */
    for (i = 0; i < 2; i++) {
        View v = { 0, 0, 640, 480, 480, 1, 0.0, 1.0, MGL_XF_GENERIC, i, 4.0, 4096.0 };
        frustum(P, -4, 4, -3, 3, 4, 4096);
        fold(&xf, P, Q2MV, &v);
        eye_slot(0, 0, 0, 10);      /* behind: W = -10 */
        eye_slot(1, 0, 0, 0);       /* at the eye: W = 0 */
        eye_slot(2, 0, 0, -10);     /* in front */
        eye_slot(3, 0, 0, -2);      /* in front of the near plane */
        mgl_xform(&xf, g_s, 4, g_w);
        CHECK(g_w[0].out & MGL_OUT_NEAR, "GENERIC: behind the eye");
        CHECK(g_w[1].out & MGL_OUT_NEAR, "GENERIC: at the eye");
        CHECK_EQ_U(g_w[2].out, 0);
        CHECK(g_w[3].out & MGL_OUT_NEAR, "GENERIC: the near plane from z'");
        CHECK(fabs(g_w[2].v.ooz - q2_ooz(10.0, 0, 1)) < 0.05, "GENERIC divides like PERSP");
    }
    /* ORTHO never divides and its w is 1 */
    q2_2d(&xf, 1);
    slot(0, 5, 5, 0);
    mgl_xform(&xf, g_s, 1, g_w);
    CHECK_EQ_U(fbits(g_w[0].cw), fbits(1.0f));
}

TEST(t_colour_and_texture)
{
    MglXf xf;
    float s = 0.1f, ts = 3.0f;
    int found = 0, i;
    q2_view(&xf, 1, 0.0, 1.0, MGL_XF_PERSP, 1);
    eye_slot(0, 1, 1, -10);
    g_s[0].r = 0.1f;
    g_s[0].g = bitsf(0x7FC00001u);  /* a NaN goes through bit for bit too */
    g_s[0].b = 255.0f;
    g_s[0].a = 127.5f;
    g_s[0].s0 = 0.25f;
    g_s[0].t0 = -3.5f;
    g_s[0].s1 = 7.0f;
    g_s[0].t1 = 0.125f;
    xf.ts[0][0] = 256.0f;
    xf.ts[0][1] = 128.0f;
    xf.ts[1][0] = 64.0f;
    xf.ts[1][1] = 256.0f;
    xf.tmu[0] = 1;                  /* unit 0 draws through TMU 1, unit 1 through TMU 0 */
    xf.tmu[1] = 0;
    memset(&g_w[0], 0xCD, sizeof g_w[0]);
    mgl_xform(&xf, g_s, 1, g_w);
    CHECK_EQ_U(fbits(g_w[0].v.r), fbits(0.1f));
    CHECK_EQ_U(fbits(g_w[0].v.g), 0x7FC00001u);
    CHECK_EQ_U(fbits(g_w[0].v.b), fbits(255.0f));
    CHECK_EQ_U(fbits(g_w[0].v.a), fbits(127.5f));
    CHECK_EQ_U(fbits(g_w[0].v.z), 0);
    CHECK_EQ_U(fbits(g_w[0].v.tmuvtx[1].sow), fbits((0.25f * 256.0f) * g_w[0].v.oow));
    CHECK_EQ_U(fbits(g_w[0].v.tmuvtx[1].tow), fbits((-3.5f * 128.0f) * g_w[0].v.oow));
    CHECK_EQ_U(fbits(g_w[0].v.tmuvtx[1].oow), fbits(g_w[0].v.oow));
    CHECK_EQ_U(fbits(g_w[0].v.tmuvtx[0].sow), fbits((7.0f * 64.0f) * g_w[0].v.oow));
    CHECK_EQ_U(fbits(g_w[0].v.tmuvtx[0].tow), fbits((0.125f * 256.0f) * g_w[0].v.oow));
    /* one unit only: the other TMU keeps its old words */
    xf.tmu[1] = -1;
    memset(&g_w[0], 0xCD, sizeof g_w[0]);
    mgl_xform(&xf, g_s, 1, g_w);
    CHECK_EQ_U(fbits(g_w[0].v.tmuvtx[0].sow), 0xCDCDCDCDu);
    CHECK_EQ_U(fbits(g_w[0].v.tmuvtx[0].oow), 0xCDCDCDCDu);
    CHECK(fbits(g_w[0].v.tmuvtx[1].oow) == fbits(g_w[0].v.oow), "TMU 1 written");
    /* the multiply order (s ts) oow (Q12): find coordinates where s (ts oow) differs */
    xf.tmu[0] = 0;
    xf.ts[0][0] = ts;
    for (i = 0; i < 20000 && !found; i++) {
        float w = 5.0f + (float)i * 0.37f, oow = 1.0f / w;
        s = 0.001f + (float)i * 0.0137f;
        if (fbits((s * ts) * oow) != fbits(s * (ts * oow))) {
            eye_slot(0, 0, 0, -w);
            g_s[0].s0 = s;
            mgl_xform(&xf, g_s, 1, g_w);
            CHECK_EQ_U(fbits(g_w[0].v.oow), fbits(oow));
            CHECK_EQ_U(fbits(g_w[0].v.tmuvtx[0].sow), fbits((s * ts) * oow));
            CHECK(fbits(g_w[0].v.tmuvtx[0].sow) != fbits(s * (ts * oow)), "not s (ts oow)");
            found = 1;
        }
    }
    CHECK(found, "a case where the multiply order shows");
}

TEST(t_return_and_slots)
{
    MglXf xf;
    int i;
    FxU32 all;
    q2_view(&xf, 1, 0.0, 1.0, MGL_XF_PERSP, 1);
    for (i = 0; i < 64; i++)
        eye_slot(i, ((float)(i % 8) - 4.0f) * 3.0f, ((float)(i / 8) - 4.0f) * 3.0f, -6.0f);
    all = mgl_xform(&xf, g_s, 64, g_w);
    {
        FxU32 or_ = 0;
        for (i = 0; i < 64; i++) {
            or_ |= g_w[i].out;
            CHECK_EQ_I(g_w[i].slot, i);
        }
        CHECK_EQ_U(all, or_);
        CHECK(all & (MGL_OUT_X0 | MGL_OUT_X1), "some cross the side planes");
    }
    /* cx..cw are M (x, y, z, 1) summed left to right, every row */
    for (i = 0; i < 64; i++) {
        const float *m = xf.m;
        float x = g_s[i].x, y = g_s[i].y, z = g_s[i].z;
        CHECK_EQ_U(fbits(g_w[i].cx), fbits(m[0] * x + m[4] * y + m[8] * z + m[12]));
        CHECK_EQ_U(fbits(g_w[i].cy), fbits(m[1] * x + m[5] * y + m[9] * z + m[13]));
        CHECK_EQ_U(fbits(g_w[i].cz), fbits(m[2] * x + m[6] * y + m[10] * z + m[14]));
        CHECK_EQ_U(fbits(g_w[i].cw), fbits(m[3] * x + m[7] * y + m[11] * z + m[15]));
        if (!g_w[i].out) {
            float oow = 1.0f / g_w[i].cw;
            CHECK_EQ_U(fbits(g_w[i].v.oow), fbits(oow));
            CHECK_EQ_U(fbits(g_w[i].v.x), fbits(g_w[i].cx * oow));
            CHECK_EQ_U(fbits(g_w[i].v.y), fbits(g_w[i].cy * oow));
        }
    }
    CHECK_EQ_U(mgl_xform(&xf, g_s, 0, g_w), 0);
    /* a matrix with no zero in it and points off the grid: the order of the sums shows */
    {
        unsigned seed = 4242;
        int k, differs = 0;
        for (k = 0; k < 16; k++) {
            seed = seed * 1103515245u + 12345u;
            xf.m[k] = (float)((double)(seed >> 8) / 16777216.0 * 2.0 - 1.0) * 37.0f;
        }
        xf.m[3] = 0.01f;
        xf.m[7] = 0.02f;
        xf.m[11] = 0.03f;
        xf.m[15] = 50.0f;           /* w stays well above 0 for the points below */
        xf.kind = MGL_XF_GENERIC;
        for (i = 0; i < 64; i++) {
            float pt[3];
            for (k = 0; k < 3; k++) {
                seed = seed * 1103515245u + 12345u;
                pt[k] = (float)((double)(seed >> 8) / 16777216.0 * 200.0 - 100.0);
            }
            slot(i, pt[0], pt[1], pt[2]);
        }
        mgl_xform(&xf, g_s, 64, g_w);
        for (i = 0; i < 64; i++) {
            const float *m = xf.m;
            float x = g_s[i].x, y = g_s[i].y, z = g_s[i].z;
            CHECK_EQ_U(fbits(g_w[i].cx), fbits(m[0] * x + m[4] * y + m[8] * z + m[12]));
            CHECK_EQ_U(fbits(g_w[i].cy), fbits(m[1] * x + m[5] * y + m[9] * z + m[13]));
            CHECK_EQ_U(fbits(g_w[i].cz), fbits(m[2] * x + m[6] * y + m[10] * z + m[14]));
            CHECK_EQ_U(fbits(g_w[i].cw), fbits(m[3] * x + m[7] * y + m[11] * z + m[15]));
            differs += fbits(g_w[i].cx) != fbits(m[12] + m[8] * z + m[4] * y + m[0] * x);
            differs += fbits(g_w[i].cy) != fbits(m[13] + m[9] * z + m[5] * y + m[1] * x);
        }
        CHECK(differs > 0, "summed right to left, some would differ");
    }
}

MUNIT_MAIN("minigl xform", {
    RUN(t_2d_pixel_corners);
    RUN(t_2d_side_outcodes);
    RUN(t_3d_y_origin);
    RUN(t_depth_ranges);
    RUN(t_persp_outcodes);
    RUN(t_ortho_depth_planes);
    RUN(t_nothing_at_w_le_0);
    RUN(t_colour_and_texture);
    RUN(t_return_and_slots);
})
