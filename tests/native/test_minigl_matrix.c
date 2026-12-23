/* test_minigl_matrix.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/src/matrix.c: GL 1.1's
 * matrix stacks, glGetFloatv, the viewport and depth range, and mgl_fold, the one matrix
 * the transform uses (WP4 of voodoo-cleanroom/docs/v2-minigl-plan.md, sections 3.3 and 4.6;
 * clean-room lane, 2026-12-22). The arithmetic is GL 1.1's until Q12 is observed.
 *
 * Asserted, each against the value the bug would give:
 *   - glGetFloatv(GL_MODELVIEW_MATRIX) is column-major: Quake II's view matrix (two fixed
 *     rotations, then the translation to -vieworg) has its translation in m[12..14], not in
 *     m[3], m[7], m[11]; R_SetupGL reads it back for its frustum planes;
 *   - every operation multiplies on the right: translate then scale keeps the translation
 *     (1, not 2); Quake II's -90 about x then 90 about z sends +x (forward) to -z and +z (up)
 *     to +y (the other order sends forward to +y);
 *   - glRotatef reduces its angle (450 and -270 are 90), normalises the axis, and leaves the
 *     matrix alone for a zero axis;
 *   - glFrustum and glOrtho against GL 1.1's matrices; their invalid arguments change nothing
 *     and are logged;
 *   - the stacks hold 32, 4 and 2 matrices: the 32nd modelview push and the 4th projection
 *     push overflow (logged, top unchanged), a pop at the bottom underflows; push copies,
 *     pop restores;
 *   - the dirty bits: a matrix change dirties MATRIX, the texture matrix dirties nothing (it
 *     is not applied in milestone 1, and a non-identity one is logged), glViewport dirties
 *     VIEWPORT and CLIPWIN only on a change, glDepthRange clamps to 0..1 and keeps near > far;
 *   - mgl_fold: Quake II's frustum (near 4, far 4096) is PERSP with wnear 4 and wfar 4096
 *     (swapped, near would be 4096); a glOrtho is ORTHO; a projective modelview is GENERIC;
 *     the near plane's corners land on the viewport's corners with the y flip of the upper-
 *     left origin (y 0 at the top, not 480) and none under the lower-left one; depth 0 at
 *     near and 65535 at far, 19660.5 under the weapon's range (0, 0.3), and the ztrick's
 *     (1, 0.5) reversed; Quake II's 2D ortho sends a top-down coordinate to Glide unchanged
 *     (C1: GL's pixel centres, no half-pixel shift); the viewport edges and the guard band.
 */
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
#include "../../voodoo-cleanroom/minigl/src/matrix.c"

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

/* state.c's half of glGetFloatv: GL_SCISSOR_BOX only, to see matrix.c hand it over */
static int g_getf_calls;
int mgl_state_getf(MglCtx *c, GLenum pname, GLfloat *params)
{
    g_getf_calls++;
    if (pname != GL_SCISSOR_BOX)
        return 0;
    params[0] = (GLfloat)c->gl.scissor[0];
    params[1] = (GLfloat)c->gl.scissor[1];
    params[2] = (GLfloat)c->gl.scissor[2];
    params[3] = (GLfloat)c->gl.scissor[3];
    return 1;
}

static MglCtx g_ctx;

static void ctx_new(int w, int h, FxI32 origin)
{
    memset(&g_ctx, 0, sizeof g_ctx);
    g_ctx.magic = MGL_CTX_MAGIC;
    g_ctx.wg.width = w;
    g_ctx.wg.height = h;
    g_ctx.wg.origin = origin;
    mgl_cur = &g_ctx;
    mgl_sw.guard = 0;
    mgl_sw.farclip = 1;
    mgl_matrix_init(&g_ctx, w, h);
}

static int near_f(double a, double b, double tol)
{
    return fabs(a - b) <= tol;
}

static int mat_near(const float *m, const float *want, double tol)
{
    int i;
    for (i = 0; i < 16; i++)
        if (!near_f(m[i], want[i], tol))
            return 0;
    return 1;
}

/* v' = m v, m column-major */
static void mul4(const float *m, const double v[4], double out[4])
{
    int i;
    for (i = 0; i < 4; i++)
        out[i] = m[i] * v[0] + m[4 + i] * v[1] + m[8 + i] * v[2] + m[12 + i] * v[3];
}

/* an eye-space point through mgl_fold's matrix, divided: window x, y and depth */
static void to_window(const MglCtx *c, double x, double y, double z, double out[3])
{
    double v[4] = { x, y, z, 1.0 }, r[4];
    mul4(c->xf.m, v, r);
    out[0] = r[0] / r[3];
    out[1] = r[1] / r[3];
    out[2] = r[2] / r[3];
}

static const float IDENT[16] = { 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1 };

TEST(t_init)
{
    float m[16], v[4];
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    CHECK_EQ_U(g_ctx.mx.mode, GL_MODELVIEW);
    glGetFloatv(GL_MODELVIEW_MATRIX, m);
    CHECK(memcmp(m, IDENT, sizeof m) == 0, "identity");
    glGetFloatv(GL_VIEWPORT, v);
    CHECK(v[0] == 0 && v[1] == 0 && v[2] == 640 && v[3] == 480, "the viewport is the window");
    CHECK_EQ_I(g_ctx.gl.scissor[2], 640);   /* GL 1.1: so is the scissor box */
    CHECK_EQ_I(g_ctx.gl.scissor[3], 480);
    glGetFloatv(GL_DEPTH_RANGE, v);
    CHECK(v[0] == 0.0f && v[1] == 1.0f, "depth range 0..1");
    glGetFloatv(GL_MATRIX_MODE, v);
    CHECK(v[0] == (GLfloat)GL_MODELVIEW, "matrix mode");
    CHECK((g_ctx.dirty & MGL_DIRTY_XF) == MGL_DIRTY_XF, "the fold is due");
    CHECK(g_ctx.dirty & MGL_DIRTY_CLIPWIN, "and the clip window");
}

TEST(t_column_major_quake2_view)
{
    float m[16];
    double p[4] = { 110.0, 200.0, 50.0, 1.0 }, e[4];
    static const float want[16] = { 0, 0, -1, 0,  -1, 0, 0, 0,  0, 1, 0, 0,  200, -50, 100, 1 };
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    /* R_SetupGL with view angles 0 and the eye at (100, 200, 50) */
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    glRotatef(-90.0f, 1.0f, 0.0f, 0.0f);
    glRotatef(90.0f, 0.0f, 0.0f, 1.0f);
    glTranslatef(-100.0f, -200.0f, -50.0f);
    glGetFloatv(GL_MODELVIEW_MATRIX, m);
    CHECK(mat_near(m, want, 1e-4), "Quake II's view matrix, column-major");
    CHECK(near_f(m[12], 200, 1e-4) && near_f(m[13], -50, 1e-4) && near_f(m[14], 100, 1e-4),
          "the translation in m[12..14]");
    CHECK(near_f(m[3], 0, 1e-6) && near_f(m[7], 0, 1e-6) && near_f(m[11], 0, 1e-6),
          "not in m[3], m[7], m[11] (row-major)");
    /* 10 units forward of the eye is 10 into the screen */
    mul4(m, p, e);
    CHECK(near_f(e[0], 0, 1e-3) && near_f(e[1], 0, 1e-3) && near_f(e[2], -10, 1e-3),
          "forward is -z in eye space");
    CHECK(g_ctx.dirty & MGL_DIRTY_MATRIX, "dirty");
}

TEST(t_order)
{
    float m[16];
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    glTranslatef(1.0f, 0.0f, 0.0f);
    glScalef(2.0f, 2.0f, 2.0f);
    glGetFloatv(GL_MODELVIEW_MATRIX, m);
    CHECK(m[12] == 1.0f, "T . S keeps the translation 1");
    CHECK(m[12] != 2.0f, "S . T would scale it to 2");
    CHECK(m[0] == 2.0f && m[5] == 2.0f && m[10] == 2.0f, "the scale");

    /* Quake II's two fixed rotations: forward (+x) to -z, up (+z) to +y */
    glLoadIdentity();
    glRotatef(-90.0f, 1.0f, 0.0f, 0.0f);
    glRotatef(90.0f, 0.0f, 0.0f, 1.0f);
    glGetFloatv(GL_MODELVIEW_MATRIX, m);
    CHECK(near_f(m[2], -1, 1e-6) && near_f(m[1], 0, 1e-6), "+x to -z (Rz then Rx would give +y)");
    CHECK(near_f(m[9], 1, 1e-6), "+z to +y");
}

TEST(t_rotate)
{
    float m[16], a[16];
    static const float z90[16] = { 0, 1, 0, 0,  -1, 0, 0, 0,  0, 0, 1, 0,  0, 0, 0, 1 };
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    glRotatef(90.0f, 0.0f, 0.0f, 1.0f);
    glGetFloatv(GL_MODELVIEW_MATRIX, m);
    CHECK(mat_near(m, z90, 1e-6), "90 about z: x to +y");
    CHECK(!near_f(m[1], -1, 1e-3), "not the transpose (x to -y)");

    glLoadIdentity();
    glRotatef(450.0f, 0.0f, 0.0f, 2.0f);       /* 450 = 90, the axis normalised */
    glGetFloatv(GL_MODELVIEW_MATRIX, a);
    CHECK(mat_near(a, z90, 1e-6), "450 about (0, 0, 2) is 90 about z");
    glLoadIdentity();
    glRotatef(-270.0f, 0.0f, 0.0f, 1.0f);
    glGetFloatv(GL_MODELVIEW_MATRIX, a);
    CHECK(mat_near(a, z90, 1e-6), "-270 is 90");
    glLoadIdentity();
    glRotatef(3600090.0f, 0.0f, 0.0f, 1.0f);   /* a large angle is reduced exactly */
    glGetFloatv(GL_MODELVIEW_MATRIX, a);
    CHECK(mat_near(a, z90, 1e-6), "3600090 is 90");

    glLoadIdentity();
    glRotatef(30.0f, 1.0f, 1.0f, 1.0f);
    glGetFloatv(GL_MODELVIEW_MATRIX, a);
    {
        /* a rotation is orthonormal: its columns have length 1 and the axis stays put */
        double l = a[0] * a[0] + a[1] * a[1] + a[2] * a[2];
        CHECK(near_f(l, 1.0, 1e-6), "unit column");
        CHECK(near_f(a[0] + a[4] + a[8], 1.0, 1e-6), "the axis (1,1,1) is fixed (x)");
    }

    glLoadIdentity();
    glTranslatef(5.0f, 0.0f, 0.0f);
    g_ctx.dirty = 0;
    glRotatef(45.0f, 0.0f, 0.0f, 0.0f);         /* a zero axis: nothing */
    glGetFloatv(GL_MODELVIEW_MATRIX, a);
    CHECK(a[12] == 5.0f && a[0] == 1.0f, "a zero axis changes nothing");
    CHECK_EQ_U(g_ctx.dirty, 0);
}

TEST(t_frustum_ortho)
{
    float m[16];
    FxU32 u0;
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    glFrustum(-2.0, 2.0, -1.5, 1.5, 4.0, 4096.0);
    glGetFloatv(GL_PROJECTION_MATRIX, m);
    CHECK(m[0] == 2.0f && m[5] == (float)(8.0 / 3.0), "2n/(r-l), 2n/(t-b)");
    CHECK(m[8] == 0.0f && m[9] == 0.0f, "symmetric");
    CHECK(m[10] == (float)(-4100.0 / 4092.0), "-(f+n)/(f-n)");
    CHECK(m[11] == -1.0f && m[15] == 0.0f, "w = -z");
    CHECK(m[14] == (float)(-2.0 * 4096.0 * 4.0 / 4092.0), "-2fn/(f-n)");
    CHECK(m[14] != (float)(2.0 * 4096.0 * 4.0 / 4092.0), "its sign");

    glLoadIdentity();
    glOrtho(0.0, 640.0, 480.0, 0.0, -99999.0, 99999.0);   /* R_SetGL2D */
    glGetFloatv(GL_PROJECTION_MATRIX, m);
    CHECK(m[0] == (float)(2.0 / 640.0) && m[5] == (float)(2.0 / -480.0), "the scales");
    CHECK(m[10] == (float)(-2.0 / 199998.0), "-2/(f-n)");
    CHECK(m[12] == -1.0f && m[13] == 1.0f && m[14] == 0.0f, "the offsets");

    /* invalid arguments: logged, nothing changes */
    u0 = mgl_stats.unsupported;
    glFrustum(-1.0, 1.0, -1.0, 1.0, 0.0, 10.0);
    glFrustum(-1.0, 1.0, -1.0, 1.0, -1.0, 10.0);
    glFrustum(1.0, 1.0, -1.0, 1.0, 1.0, 10.0);
    glFrustum(-1.0, 1.0, -1.0, 1.0, 5.0, 5.0);
    glOrtho(0.0, 0.0, 0.0, 1.0, 0.0, 1.0);
    glOrtho(0.0, 1.0, 0.0, 1.0, 2.0, 2.0);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 6);
    glGetFloatv(GL_PROJECTION_MATRIX, m);
    CHECK(m[0] == (float)(2.0 / 640.0) && m[12] == -1.0f, "the ortho is still there");
}

TEST(t_stacks)
{
    float m[16];
    int i;
    FxU32 u0;
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    /* modelview: 32 deep, so 31 pushes fit */
    for (i = 0; i < 31; i++)
        glPushMatrix();
    CHECK_EQ_I(g_ctx.mx.mv_top, 31);
    u0 = mgl_stats.unsupported;
    glPushMatrix();
    CHECK_EQ_I(g_ctx.mx.mv_top, 31);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
    for (i = 0; i < 31; i++)
        glPopMatrix();
    CHECK_EQ_I(g_ctx.mx.mv_top, 0);
    u0 = mgl_stats.unsupported;
    glPopMatrix();
    CHECK_EQ_I(g_ctx.mx.mv_top, 0);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);

    /* push copies, pop restores */
    glTranslatef(3.0f, 0.0f, 0.0f);
    glPushMatrix();
    glGetFloatv(GL_MODELVIEW_MATRIX, m);
    CHECK(m[12] == 3.0f, "the pushed copy");
    glTranslatef(4.0f, 0.0f, 0.0f);
    glGetFloatv(GL_MODELVIEW_MATRIX, m);
    CHECK(m[12] == 7.0f, "changed on top");
    g_ctx.dirty = 0;
    glPopMatrix();
    glGetFloatv(GL_MODELVIEW_MATRIX, m);
    CHECK(m[12] == 3.0f, "popped back");
    CHECK(g_ctx.dirty & MGL_DIRTY_MATRIX, "a pop changes the matrix");

    /* projection: 4 deep */
    glMatrixMode(GL_PROJECTION);
    for (i = 0; i < 3; i++)
        glPushMatrix();
    CHECK_EQ_I(g_ctx.mx.pj_top, 3);
    u0 = mgl_stats.unsupported;
    glPushMatrix();
    CHECK_EQ_I(g_ctx.mx.pj_top, 3);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
    CHECK_EQ_I(g_ctx.mx.mv_top, 0);           /* each mode its own stack */

    /* texture: 2 deep, and nothing it does is applied or dirties anything */
    glMatrixMode(GL_TEXTURE);
    g_ctx.dirty = 0;
    glPushMatrix();
    CHECK_EQ_I(g_ctx.mx.tx_top, 1);
    u0 = mgl_stats.unsupported;
    glPushMatrix();
    CHECK_EQ_I(g_ctx.mx.tx_top, 1);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
    u0 = mgl_stats.unsupported;
    glLoadIdentity();
    CHECK_EQ_U(mgl_stats.unsupported, u0);    /* identity: nothing to say */
    glScalef(2.0f, 1.0f, 1.0f);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);   /* not applied, logged */
    CHECK_EQ_U(g_ctx.dirty, 0);
    glGetFloatv(GL_TEXTURE_MATRIX, m);
    CHECK(m[0] == 2.0f, "kept for glGetFloatv");

    /* a bad mode changes nothing */
    u0 = mgl_stats.unsupported;
    glMatrixMode(0x1703);
    CHECK_EQ_U(g_ctx.mx.mode, GL_TEXTURE);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
}

TEST(t_viewport_depthrange)
{
    float v[4];
    FxU32 u0;
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    g_ctx.dirty = 0;
    glViewport(0, 0, 640, 480);
    CHECK_EQ_U(g_ctx.dirty, 0);                       /* no change, nothing dirty */
    glViewport(10, 20, 100, 50);
    CHECK_EQ_U(g_ctx.dirty, MGL_DIRTY_VIEWPORT | MGL_DIRTY_CLIPWIN);
    glGetFloatv(GL_VIEWPORT, v);
    CHECK(v[0] == 10 && v[1] == 20 && v[2] == 100 && v[3] == 50, "read back");
    g_ctx.dirty = 0;
    u0 = mgl_stats.unsupported;
    glViewport(0, 0, -1, 10);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
    CHECK_EQ_I(g_ctx.mx.viewport[2], 100);
    CHECK_EQ_U(g_ctx.dirty, 0);

    glDepthRange(0.0, 0.3);
    CHECK_EQ_U(g_ctx.dirty, MGL_DIRTY_DEPTHRANGE);
    g_ctx.dirty = 0;
    glDepthRange(0.0, 0.3);
    CHECK_EQ_U(g_ctx.dirty, 0);
    glDepthRange(-1.0, 2.0);
    CHECK(g_ctx.mx.depth_near == 0.0 && g_ctx.mx.depth_far == 1.0, "clamped to 0..1");
    glDepthRange(1.0, 0.5);                           /* the ztrick: near > far is kept */
    glGetFloatv(GL_DEPTH_RANGE, v);
    CHECK(v[0] == 1.0f && v[1] == 0.5f, "near > far kept");
    glDepthRange(NAN, 0.25);
    CHECK(g_ctx.mx.depth_near == 0.0, "NaN is 0");
}

TEST(t_getfloatv_rest)
{
    float v[4] = { -7, -7, -7, -7 };
    FxU32 u0;
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    g_getf_calls = 0;
    glGetFloatv(GL_SCISSOR_BOX, v);
    CHECK_EQ_I(g_getf_calls, 1);
    CHECK(v[2] == 640 && v[3] == 480, "state.c answers the scissor box");
    u0 = mgl_stats.unsupported;
    v[0] = -7;
    glGetFloatv(GL_PACK_ALIGNMENT, v);               /* nobody answers: logged */
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
    CHECK(v[0] == -7, "params left alone");
    glGetFloatv(GL_MODELVIEW_MATRIX, 0);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 2);
    mgl_cur = 0;
    glGetFloatv(GL_MODELVIEW_MATRIX, v);             /* no context */
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 3);
    glLoadIdentity();
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 4);
}

/* Quake II's 3D frame: the fold's kind, planes and window mapping */
TEST(t_fold_perspective)
{
    double w[3];
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    glFrustum(-2.0, 2.0, -1.5, 1.5, 4.0, 4096.0);
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    mgl_fold(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.kind, MGL_XF_PERSP);
    CHECK(near_f(g_ctx.xf.wnear, 4.0, 1e-3), "wnear 4");
    CHECK(near_f(g_ctx.xf.wfar, 4096.0, 1.0), "wfar 4096");
    CHECK(g_ctx.xf.wnear < g_ctx.xf.wfar, "not swapped");
    CHECK_EQ_U(g_ctx.dirty & MGL_DIRTY_XF, 0);
    CHECK(g_ctx.dirty & MGL_DIRTY_CLIPWIN, "the fold clears only XF");

    /* the near plane's corners: the viewport's corners, y flipped (upper-left origin) */
    to_window(&g_ctx, 2.0, 1.5, -4.0, w);
    CHECK(near_f(w[0], 640, 1e-3) && near_f(w[1], 0, 1e-3), "top right: (640, 0)");
    CHECK(!near_f(w[1], 480, 1), "not 480 (no flip)");
    CHECK(near_f(w[2], 0, 0.05), "depth 0 at near");
    to_window(&g_ctx, -2.0, -1.5, -4.0, w);
    CHECK(near_f(w[0], 0, 1e-3) && near_f(w[1], 480, 1e-3), "bottom left: (0, 480)");
    to_window(&g_ctx, 0.0, 0.0, -4096.0, w);
    CHECK(near_f(w[0], 320, 1e-3) && near_f(w[1], 240, 1e-3), "the centre");
    CHECK(near_f(w[2], 65535, 1.0), "depth 65535 at far");

    /* the weapon's range, and the ztrick's reversed one */
    glDepthRange(0.0, 0.3);
    mgl_fold(&g_ctx);
    to_window(&g_ctx, 0.0, 0.0, -4096.0, w);
    CHECK(near_f(w[2], 19660.5, 1.0), "far at 0.3: 19660.5");
    glDepthRange(1.0, 0.5);
    mgl_fold(&g_ctx);
    to_window(&g_ctx, 0.0, 0.0, -4.0, w);
    CHECK(near_f(w[2], 65535, 0.05), "ztrick: near at 65535");
    to_window(&g_ctx, 0.0, 0.0, -4096.0, w);
    CHECK(near_f(w[2], 32767.5, 1.0), "ztrick: far at 32767.5");
    glDepthRange(0.0, 1.0);

    /* a viewport inside the window */
    glViewport(10, 20, 100, 50);
    mgl_fold(&g_ctx);
    to_window(&g_ctx, -2.0, -1.5, -4.0, w);
    CHECK(near_f(w[0], 10, 1e-3) && near_f(w[1], 460, 1e-3), "GL (10, 20) is Glide (10, 460)");
    to_window(&g_ctx, 2.0, 1.5, -4.0, w);
    CHECK(near_f(w[0], 110, 1e-3) && near_f(w[1], 410, 1e-3), "GL (110, 70) is Glide (110, 410)");
    CHECK(g_ctx.xf.px0 == 10.0f && g_ctx.xf.px1 == 110.0f, "the x edges");
    CHECK(g_ctx.xf.py0 == 410.0f && g_ctx.xf.py1 == 460.0f, "the y edges, flipped");
    mgl_sw.guard = 16;
    mgl_fold(&g_ctx);
    CHECK(g_ctx.xf.px0 == -6.0f && g_ctx.xf.px1 == 126.0f, "widened by the guard band");
    CHECK(g_ctx.xf.py0 == 394.0f && g_ctx.xf.py1 == 476.0f, "both ways");
    CHECK(g_ctx.xf.guard == 16.0f, "recorded");
    mgl_sw.guard = 0;
    mgl_sw.farclip = 0;
    mgl_fold(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.farclip, 0);
    mgl_sw.farclip = 1;

    /* the lower-left origin: no flip */
    ctx_new(640, 480, GR_ORIGIN_LOWER_LEFT);
    glMatrixMode(GL_PROJECTION);
    glFrustum(-2.0, 2.0, -1.5, 1.5, 4.0, 4096.0);
    glViewport(10, 20, 100, 50);
    mgl_fold(&g_ctx);
    to_window(&g_ctx, -2.0, -1.5, -4.0, w);
    CHECK(near_f(w[0], 10, 1e-3) && near_f(w[1], 20, 1e-3), "lower-left: (10, 20)");
    CHECK(g_ctx.xf.py0 == 20.0f && g_ctx.xf.py1 == 70.0f, "lower-left edges");
}

TEST(t_fold_ortho_and_generic)
{
    double w[3];
    ctx_new(640, 480, GR_ORIGIN_UPPER_LEFT);
    glMatrixMode(GL_PROJECTION);
    glOrtho(0.0, 640.0, 480.0, 0.0, -99999.0, 99999.0);
    glMatrixMode(GL_MODELVIEW);
    mgl_fold(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.kind, MGL_XF_ORTHO);
    CHECK(g_ctx.xf.wnear == 0.0f && g_ctx.xf.wfar == 0.0f, "no planes of w");
    /* Quake II draws 2D top-down: Glide gets the same numbers, pixel centres unshifted */
    to_window(&g_ctx, 10.0, 20.0, 0.0, w);
    CHECK(near_f(w[0], 10, 1e-3) && near_f(w[1], 20, 1e-3), "(10, 20) stays (10, 20)");
    to_window(&g_ctx, 10.5, 20.5, 0.0, w);
    CHECK(near_f(w[0], 10.5, 1e-3) && near_f(w[1], 20.5, 1e-3), "(10.5, 20.5): no shift");
    CHECK(!near_f(w[1], 459.5, 1), "not GL's bottom-up row");
    CHECK(near_f(w[2], 32767.5, 0.01), "z 0 mid-range");

    /* a projective modelview: neither kind */
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    glFrustum(-2.0, 2.0, -1.5, 1.5, 4.0, 4096.0);
    glMatrixMode(GL_MODELVIEW);
    {
        static const float proj_mv[16] = { 1, 0, 0, 0.5f,  0, 1, 0, 0,  0, 0, 1, 0,  0, 0, 0, 1 };
        glLoadMatrixf(proj_mv);
    }
    mgl_fold(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.kind, MGL_XF_GENERIC);
    CHECK(g_ctx.xf.wnear == 0.0f && g_ctx.xf.wfar == 0.0f, "no planes claimed");
    /* the frustum's shape with near beyond far, or a loaded matrix whose planes are not
       0 < near < far: the transform's w tests would be wrong, so neither is PERSP */
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    glFrustum(-2.0, 2.0, -1.5, 1.5, 4096.0, 4.0);
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    mgl_fold(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.kind, MGL_XF_GENERIC);
    {
        static const float neg[16] = { 1, 0, 0, 0,  0, 1, 0, 0,  0, 0, -2, -1,  0, 0, 3, 0 };
        glMatrixMode(GL_PROJECTION);
        glLoadMatrixf(neg);                 /* b / (a - 1) = -1: a near plane behind the eye */
        glMatrixMode(GL_MODELVIEW);
        mgl_fold(&g_ctx);
        CHECK_EQ_I(g_ctx.xf.kind, MGL_XF_GENERIC);
        CHECK(g_ctx.xf.wnear == 0.0f, "no near plane claimed");
    }
    /* identity projection, identity modelview: w' = 1, so ORTHO */
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    mgl_fold(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.kind, MGL_XF_ORTHO);
}

/* mgl_fold writes c->xf - all of it but ts and tmu - and adds 1 to c->xf_serial each time:
 * emit_pkt.c keeps the asm bodies' prepared state (mgl_pkt_prep) until the serial moves, so
 * a fold that left it alone would leave them drawing with the old transform (WP8 review) */
static void t_fold_moves_the_serial(void)
{
    FxU32 s0;
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    mgl_fold(&g_ctx);
    s0 = g_ctx.xf_serial;
    mgl_fold(&g_ctx);                       /* the same transform: a fold all the same */
    CHECK(g_ctx.xf_serial == s0 + 1u, "a fold moves the serial");
    glTranslatef(1.0f, 2.0f, 3.0f);
    mgl_fold(&g_ctx);
    CHECK(g_ctx.xf_serial == s0 + 2u, "and again for a new matrix");
    glViewport(0, 0, 320, 240);
    mgl_fold(&g_ctx);
    CHECK(g_ctx.xf_serial == s0 + 3u, "and for a new viewport");
}

MUNIT_MAIN("minigl matrix (WP4)", {
    RUN(t_init);
    RUN(t_column_major_quake2_view);
    RUN(t_order);
    RUN(t_rotate);
    RUN(t_frustum_ortho);
    RUN(t_stacks);
    RUN(t_viewport_depthrange);
    RUN(t_getfloatv_rest);
    RUN(t_fold_perspective);
    RUN(t_fold_ortho_and_generic);
    RUN(t_fold_moves_the_serial);
})
