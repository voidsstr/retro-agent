/* SPDX-License-Identifier: MIT */
/*
 * matrix.c - GL 1.1's matrix stacks, the viewport and the depth range, glGetFloatv, and the
 * fold that turns them into the one matrix the transform uses (plan sections 3.3 and 4.6).
 * WP4. Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * Matrices are column-major, as GL stores them: element (row r, column k) is m[k * 4 + r],
 * so x' = m[0] x + m[4] y + m[8] z + m[12] w. Every operation multiplies on the right
 * (GL 1.1: the current matrix C becomes C . M) in C doubles and stores floats.
 *
 * Arithmetic and the x87 (the review's item 9): Quake II runs every frame at 24-bit
 * precision control, and nothing here changes the control word - no fldcw, no C conversion
 * from a floating type to an integer - so the doubles below are rounded to the caller's
 * precision, as the caller's own maths is. Whether 3dfx's build forms its matrices in single
 * or double precision, and in which order it sums, is until observed: Q12; if it shows
 * double, mgl_fold is the one place to load 53-bit precision. sin, cos and sqrt come from
 * the x87 itself: the DLL links no C library, and -fno-builtin would turn sin() into a call.
 *
 * A matrix call between glBegin and glEnd is not refused: what 3dfx does there is unmeasured
 * (plan section 7.1, M3).
 */
#include "mgl.h"

static MglCtx *mx_ctx(const char *name)
{
    MglCtx *c = mgl_cur;
    if (c && c->magic == MGL_CTX_MAGIC)
        return c;
    mgl_nocontext(name);
    return 0;
}

static const float mx_identity[16] = {
    1.0f, 0.0f, 0.0f, 0.0f,
    0.0f, 1.0f, 0.0f, 0.0f,
    0.0f, 0.0f, 1.0f, 0.0f,
    0.0f, 0.0f, 0.0f, 1.0f
};

static int mx_is_identity(const float *m)
{
    int i;
    for (i = 0; i < 16; i++)
        if (m[i] != mx_identity[i])
            return 0;
    return 1;
}

/* the matrix the current mode works on */
static float *mx_top(MglCtx *c)
{
    MglMatrix *x = &c->mx;
    if (x->mode == GL_PROJECTION)
        return x->pj[x->pj_top];
    if (x->mode == GL_TEXTURE)
        return x->tx[x->tx_top];
    return x->mv[x->mv_top];
}

/* the current matrix changed */
static void mx_changed(MglCtx *c)
{
    if (c->mx.mode == GL_TEXTURE) {
        /* milestone 1 keeps the texture matrix for the stack calls and glGetFloatv only */
        if (!mx_is_identity(c->mx.tx[c->mx.tx_top]))
            mgl_unsupported("a texture matrix other than identity (not applied)", GL_TEXTURE);
        return;
    }
    c->dirty |= MGL_DIRTY_MATRIX;
}

/* C = C . n */
static void mx_post(MglCtx *c, const double n[16])
{
    float *m = mx_top(c);
    double r[16];
    int i, k;
    for (k = 0; k < 4; k++)
        for (i = 0; i < 4; i++)
            r[k * 4 + i] = m[i] * n[k * 4] + m[4 + i] * n[k * 4 + 1] +
                           m[8 + i] * n[k * 4 + 2] + m[12 + i] * n[k * 4 + 3];
    for (i = 0; i < 16; i++)
        m[i] = (float)r[i];
    mx_changed(c);
}

static void mx_set_identity(double n[16])
{
    int i;
    for (i = 0; i < 16; i++)
        n[i] = (i % 5) == 0 ? 1.0 : 0.0;
}

/* ---- the x87's own sqrt, sin and cos (see the top of the file) ---- */

static double mx_sqrt(double v)
{
    __asm__("fsqrt" : "+t"(v));
    return v;
}

/* the remainder of a / 360, exact (fprem); repeated while the x87 reports a partial one */
static double mx_rem360(double a)
{
    unsigned short sw;
    do {
        __asm__("fprem\n\tfnstsw %1" : "+t"(a), "=a"(sw) : "u"(360.0));
    } while (sw & 0x400);
    return a;
}

static void mx_sincos_deg(double deg, double *s, double *co)
{
    double a = mx_rem360(deg) * 0.017453292519943295, sv, cv;  /* pi / 180 */
    __asm__("fsincos" : "=t"(cv), "=u"(sv) : "0"(a));
    *s = sv;
    *co = cv;
}

/* ---- the entry points ---- */

void MGLAPI glMatrixMode(GLenum mode)
{
    MglCtx *c = mx_ctx("glMatrixMode");
    if (!c)
        return;
    if (mode != GL_MODELVIEW && mode != GL_PROJECTION && mode != GL_TEXTURE) {
        mgl_unsupported("glMatrixMode", mode);       /* GL_INVALID_ENUM: no change */
        return;
    }
    c->mx.mode = mode;
}

void MGLAPI glLoadIdentity(void)
{
    MglCtx *c = mx_ctx("glLoadIdentity");
    if (!c)
        return;
    memcpy(mx_top(c), mx_identity, sizeof mx_identity);
    mx_changed(c);
}

void MGLAPI glLoadMatrixf(const GLfloat *m)
{
    MglCtx *c = mx_ctx("glLoadMatrixf");
    if (!c)
        return;
    if (!m) {
        mgl_unsupported("glLoadMatrixf with a NULL matrix", 0);
        return;
    }
    memcpy(mx_top(c), m, 16 * sizeof(float));
    mx_changed(c);
}

/* the current mode's stack: its top index, its depth and its storage */
static float *mx_stack(MglCtx *c, int **top, int *depth)
{
    MglMatrix *x = &c->mx;
    if (x->mode == GL_PROJECTION) {
        *top = &x->pj_top;
        *depth = MGL_PJ_DEPTH;
        return &x->pj[0][0];
    }
    if (x->mode == GL_TEXTURE) {
        *top = &x->tx_top;
        *depth = MGL_TX_DEPTH;
        return &x->tx[0][0];
    }
    *top = &x->mv_top;
    *depth = MGL_MV_DEPTH;
    return &x->mv[0][0];
}

void MGLAPI glPushMatrix(void)
{
    MglCtx *c = mx_ctx("glPushMatrix");
    int *top, depth;
    float *s;
    if (!c)
        return;
    s = mx_stack(c, &top, &depth);
    if (*top + 1 >= depth) {
        mgl_unsupported("glPushMatrix", GL_STACK_OVERFLOW);   /* no change */
        return;
    }
    memcpy(s + (*top + 1) * 16, s + *top * 16, 16 * sizeof(float));
    (*top)++;
}

void MGLAPI glPopMatrix(void)
{
    MglCtx *c = mx_ctx("glPopMatrix");
    int *top, depth;
    if (!c)
        return;
    mx_stack(c, &top, &depth);
    if (*top <= 0) {
        mgl_unsupported("glPopMatrix", GL_STACK_UNDERFLOW);   /* no change */
        return;
    }
    (*top)--;
    mx_changed(c);
}

void MGLAPI glRotatef(GLfloat angle, GLfloat x, GLfloat y, GLfloat z)
{
    MglCtx *c = mx_ctx("glRotatef");
    double n[16], len, s, co, k, ax = x, ay = y, az = z;
    if (!c)
        return;
    len = mx_sqrt(ax * ax + ay * ay + az * az);
    if (!(len > 0.0))
        return;              /* a zero axis: GL 1.1 leaves it undefined; nothing changes */
    ax /= len;
    ay /= len;
    az /= len;
    mx_sincos_deg(angle, &s, &co);
    k = 1.0 - co;
    /* GL 1.1's rotation (section 2.10.2), stored by columns */
    n[0] = ax * ax * k + co;
    n[1] = ay * ax * k + az * s;
    n[2] = ax * az * k - ay * s;
    n[3] = 0.0;
    n[4] = ax * ay * k - az * s;
    n[5] = ay * ay * k + co;
    n[6] = ay * az * k + ax * s;
    n[7] = 0.0;
    n[8] = ax * az * k + ay * s;
    n[9] = ay * az * k - ax * s;
    n[10] = az * az * k + co;
    n[11] = 0.0;
    n[12] = 0.0;
    n[13] = 0.0;
    n[14] = 0.0;
    n[15] = 1.0;
    mx_post(c, n);
}

void MGLAPI glScalef(GLfloat x, GLfloat y, GLfloat z)
{
    MglCtx *c = mx_ctx("glScalef");
    double n[16];
    if (!c)
        return;
    mx_set_identity(n);
    n[0] = x;
    n[5] = y;
    n[10] = z;
    mx_post(c, n);
}

void MGLAPI glTranslatef(GLfloat x, GLfloat y, GLfloat z)
{
    MglCtx *c = mx_ctx("glTranslatef");
    double n[16];
    if (!c)
        return;
    mx_set_identity(n);
    n[12] = x;
    n[13] = y;
    n[14] = z;
    mx_post(c, n);
}

void MGLAPI glFrustum(GLdouble left, GLdouble right, GLdouble bottom, GLdouble top,
                      GLdouble zNear, GLdouble zFar)
{
    MglCtx *c = mx_ctx("glFrustum");
    double n[16];
    if (!c)
        return;
    if (!(zNear > 0.0) || !(zFar > 0.0) || left == right || bottom == top || zNear == zFar) {
        mgl_unsupported("glFrustum", GL_INVALID_VALUE);   /* no change */
        return;
    }
    mx_set_identity(n);
    n[0] = 2.0 * zNear / (right - left);
    n[5] = 2.0 * zNear / (top - bottom);
    n[8] = (right + left) / (right - left);
    n[9] = (top + bottom) / (top - bottom);
    n[10] = -(zFar + zNear) / (zFar - zNear);
    n[11] = -1.0;
    n[14] = -2.0 * zFar * zNear / (zFar - zNear);
    n[15] = 0.0;
    mx_post(c, n);
}

void MGLAPI glOrtho(GLdouble left, GLdouble right, GLdouble bottom, GLdouble top,
                    GLdouble zNear, GLdouble zFar)
{
    MglCtx *c = mx_ctx("glOrtho");
    double n[16];
    if (!c)
        return;
    if (left == right || bottom == top || zNear == zFar) {
        mgl_unsupported("glOrtho", GL_INVALID_VALUE);     /* no change */
        return;
    }
    mx_set_identity(n);
    n[0] = 2.0 / (right - left);
    n[5] = 2.0 / (top - bottom);
    n[10] = -2.0 / (zFar - zNear);
    n[12] = -(right + left) / (right - left);
    n[13] = -(top + bottom) / (top - bottom);
    n[14] = -(zFar + zNear) / (zFar - zNear);
    mx_post(c, n);
}

void MGLAPI glViewport(GLint x, GLint y, GLsizei width, GLsizei height)
{
    MglCtx *c = mx_ctx("glViewport");
    GLint *v;
    if (!c)
        return;
    if (width < 0 || height < 0) {
        mgl_unsupported("glViewport", GL_INVALID_VALUE);  /* no change */
        return;
    }
    v = c->mx.viewport;
    if (v[0] == x && v[1] == y && v[2] == width && v[3] == height)
        return;
    v[0] = x;
    v[1] = y;
    v[2] = width;
    v[3] = height;
    c->dirty |= MGL_DIRTY_VIEWPORT | MGL_DIRTY_CLIPWIN;   /* the clip window holds it too */
}

static GLclampd mx_clamp01(GLclampd v)
{
    if (!(v > 0.0))          /* NaN as well */
        return 0.0;
    return v < 1.0 ? v : 1.0;
}

void MGLAPI glDepthRange(GLclampd zNear, GLclampd zFar)
{
    MglCtx *c = mx_ctx("glDepthRange");
    GLclampd n, f;
    if (!c)
        return;
    n = mx_clamp01(zNear);
    f = mx_clamp01(zFar);
    if (n == c->mx.depth_near && f == c->mx.depth_far)
        return;
    c->mx.depth_near = n;    /* near > far is allowed (GL 1.1; the ztrick uses it) */
    c->mx.depth_far = f;
    c->dirty |= MGL_DIRTY_DEPTHRANGE;
}

void MGLAPI glGetFloatv(GLenum pname, GLfloat *params)
{
    MglCtx *c = mx_ctx("glGetFloatv");
    const MglMatrix *x;
    int i;
    if (!c)
        return;
    if (!params) {
        mgl_unsupported("glGetFloatv with a NULL pointer", pname);
        return;
    }
    x = &c->mx;
    switch (pname) {
    case GL_MODELVIEW_MATRIX:
        memcpy(params, x->mv[x->mv_top], 16 * sizeof(float));
        return;
    case GL_PROJECTION_MATRIX:
        memcpy(params, x->pj[x->pj_top], 16 * sizeof(float));
        return;
    case GL_TEXTURE_MATRIX:
        memcpy(params, x->tx[x->tx_top], 16 * sizeof(float));
        return;
    case GL_MATRIX_MODE:
        params[0] = (GLfloat)x->mode;
        return;
    case GL_VIEWPORT:
        for (i = 0; i < 4; i++)
            params[i] = (GLfloat)x->viewport[i];
        return;
    case GL_DEPTH_RANGE:
        params[0] = (GLfloat)x->depth_near;
        params[1] = (GLfloat)x->depth_far;
        return;
    default:
        if (!mgl_state_getf(c, pname, params))
            mgl_unsupported("glGetFloatv", pname);       /* params left alone */
        return;
    }
}

/* ---- for wgl.c and the transform ---- */

void mgl_matrix_init(MglCtx *c, int width, int height)
{
    MglMatrix *x = &c->mx;
    int i;
    x->mode = GL_MODELVIEW;
    x->mv_top = x->pj_top = x->tx_top = 0;
    for (i = 0; i < MGL_MV_DEPTH; i++)
        memcpy(x->mv[i], mx_identity, sizeof mx_identity);
    for (i = 0; i < MGL_PJ_DEPTH; i++)
        memcpy(x->pj[i], mx_identity, sizeof mx_identity);
    for (i = 0; i < MGL_TX_DEPTH; i++)
        memcpy(x->tx[i], mx_identity, sizeof mx_identity);
    x->viewport[0] = 0;
    x->viewport[1] = 0;
    x->viewport[2] = width;
    x->viewport[3] = height;
    x->depth_near = 0.0;
    x->depth_far = 1.0;
    /* GL 1.1: the scissor box starts as the window too (c->gl is this package's) */
    c->gl.scissor[0] = 0;
    c->gl.scissor[1] = 0;
    c->gl.scissor[2] = width;
    c->gl.scissor[3] = height;
    c->dirty |= MGL_DIRTY_XF | MGL_DIRTY_CLIPWIN;
}

/*
 * M = depth range . viewport . projection . modelview (plan section 3.3). With PM = P . MV
 * and w', the fourth row of PM, unchanged:
 *   x' = (w/2) PM.row0 + (x0 + w/2) w'
 *   y' = (h/2) PM.row1 + (y0 + h/2) w'           GR_ORIGIN_LOWER_LEFT
 *   y' = -(h/2) PM.row1 + (H - y0 - h/2) w'      GR_ORIGIN_UPPER_LEFT (y_glide = H - y_gl)
 *   z' = A PM.row2 + B w',  A = 65535 (f - n) / 2,  B = 65535 (f + n) / 2
 * so x'/w' and y'/w' are window coordinates in Glide's origin - GL's pixel centres go to
 * Glide unchanged apart from the flip (quality reading C1) - and z'/w' is the Z buffer
 * value (until observed: Q1, Q2, Q12).
 */
void mgl_fold(MglCtx *c)
{
    const float *mv = c->mx.mv[c->mx.mv_top], *pj = c->mx.pj[c->mx.pj_top];
    const GLint *vp = c->mx.viewport;
    MglXf *xf = &c->xf;
    double pm[16], sx, ox, sy, oy, za, zb, vx, vy, vw, vh, H, g;
    int i, k, upper = c->wg.origin == GR_ORIGIN_UPPER_LEFT;

    for (k = 0; k < 4; k++)
        for (i = 0; i < 4; i++)
            pm[k * 4 + i] = (double)pj[i] * mv[k * 4] + (double)pj[4 + i] * mv[k * 4 + 1] +
                            (double)pj[8 + i] * mv[k * 4 + 2] + (double)pj[12 + i] * mv[k * 4 + 3];

    vx = vp[0];
    vy = vp[1];
    vw = vp[2];
    vh = vp[3];
    H = c->wg.height;
    g = mgl_sw.guard;
    sx = vw * 0.5;
    ox = vx + vw * 0.5;
    if (upper) {
        sy = -vh * 0.5;
        oy = H - vy - vh * 0.5;
    } else {
        sy = vh * 0.5;
        oy = vy + vh * 0.5;
    }
    za = (double)MGL_DEPTH_SCALE * (c->mx.depth_far - c->mx.depth_near) * 0.5;
    zb = (double)MGL_DEPTH_SCALE * (c->mx.depth_far + c->mx.depth_near) * 0.5;

    for (k = 0; k < 4; k++) {
        double r0 = pm[k * 4], r1 = pm[k * 4 + 1], r2 = pm[k * 4 + 2], r3 = pm[k * 4 + 3];
        xf->m[k * 4 + 0] = (float)(sx * r0 + ox * r3);
        xf->m[k * 4 + 1] = (float)(sy * r1 + oy * r3);
        xf->m[k * 4 + 2] = (float)(za * r2 + zb * r3);
        xf->m[k * 4 + 3] = (float)r3;
    }
    xf->za = (float)za;
    xf->zb = (float)zb;

    /* PERSP: the projection's last row is (0, 0, -1, 0) and its third row takes nothing
       from x and y, over an affine modelview - then w' = -z_eye and the near and far planes
       are planes of constant w': z_ndc = -a + b / w' with a = P[10], b = P[14], so
       w = b / (a - 1) at the near plane and b / (a + 1) at the far one (4 and 4096 for
       Quake II's glFrustum). ORTHO: M's last row is (0, 0, 0, 1), so w' = 1. */
    xf->kind = MGL_XF_GENERIC;
    xf->wnear = 0.0f;
    xf->wfar = 0.0f;
    if (pj[3] == 0.0f && pj[7] == 0.0f && pj[11] == -1.0f && pj[15] == 0.0f &&
        pj[2] == 0.0f && pj[6] == 0.0f &&
        mv[3] == 0.0f && mv[7] == 0.0f && mv[11] == 0.0f && mv[15] == 1.0f &&
        pj[10] != 1.0f && pj[10] != -1.0f) {
        double a = pj[10], b = pj[14], wn = b / (a - 1.0), wf = b / (a + 1.0);
        /* the w tests the transform makes need 0 < near < far (a loaded matrix, or a
           glFrustum with near beyond far, goes the generic way) */
        if (wn > 0.0 && wf > wn) {
            xf->kind = MGL_XF_PERSP;
            xf->wnear = (float)wn;
            xf->wfar = (float)wf;
        }
    } else if (xf->m[3] == 0.0f && xf->m[7] == 0.0f && xf->m[11] == 0.0f &&
               xf->m[15] == 1.0f) {
        xf->kind = MGL_XF_ORTHO;
    }

    /* the viewport's edges in window coordinates, widened by the guard band */
    xf->guard = (float)g;
    xf->farclip = mgl_sw.farclip;
    xf->px0 = (float)(vx - g);
    xf->px1 = (float)(vx + vw + g);
    if (upper) {
        xf->py0 = (float)(H - vy - vh - g);
        xf->py1 = (float)(H - vy + g);
    } else {
        xf->py0 = (float)(vy - g);
        xf->py1 = (float)(vy + vh + g);
    }
    c->xf_serial++;              /* emit_pkt.c's prepared state was made from the old xf */
    c->dirty &= ~MGL_DIRTY_XF;
}
