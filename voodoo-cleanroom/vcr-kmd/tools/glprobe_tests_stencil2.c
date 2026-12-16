/*
 * glprobe_tests_stencil2.c - two-sided stencil: EXT_stencil_two_side and
 * ATI_separate_stencil, as DOOM 3 uses them for shadow volumes.
 *
 * The scene: a depth pre-pass of four vertical bands (z 0.3, 0.5, 0.7, 0.9),
 * then "shadow volume" rectangles, each front-facing (counter-clockwise in
 * window coordinates) or back-facing, at its own depth - drawn with colour
 * and depth writes off and the stencil test ALWAYS, as DOOM 3 draws a volume:
 *   depth-fail (Carmack's reverse): back faces INCR_WRAP and front faces
 *     DECR_WRAP where the depth test FAILS;
 *   depth-pass: front faces INCR_WRAP and back faces DECR_WRAP where it PASSES.
 * The stencil buffer is read back and must be, bit for bit, (1) what the CPU
 * computes from the rectangles (gpm_stencil_op, glprobe_math.h - every edge on
 * an integer, so coverage is exact) and (2) what two ONE-sided passes give
 * (cull front, back faces with the back ops; cull back, front faces with the
 * front ops - DOOM 3's path without the extension). Then a stencil-tested
 * "light" (EQUAL 0) must colour exactly the pixels outside the shadow.
 *
 * Our ICD (0.1.93, RETROGL_STENCIL2S) walks a two-sided draw twice - back
 * faces with the back state, then front faces - which is exact only while the
 * two faces' updates COMMUTE (ALWAYS/NEVER, full write mask, KEEP/INCR_WRAP/
 * DECR_WRAP, no depth or colour writes); any other two-sided state goes to
 * software. stencil2_ext_order draws such a state - saturating INCR/DECR and
 * REPLACE with a different reference per face, front and back faces
 * interleaved - whose result depends on primitive ORDER: it must equal the
 * one-sided draws made one rectangle at a time, in the same order.
 */
#include "glprobe.h"

typedef struct {
    int x0, y0, x1, y1;
    float z;
    int front;                  /* 1 = counter-clockwise (GL's default front face) */
} svrect;

/* the occluders: four bands of the depth pre-pass */
static double occluder_z(int x)
{
    return x < 64 ? 0.3 : x < 128 ? 0.5 : x < 192 ? 0.7 : 0.9;
}

static const svrect VOL[8] = {
    { 16, 16, 240, 120, 0.4f, 1 },  { 40, 40, 200, 200, 0.6f, 0 },  { 80, 100, 250, 240, 0.2f, 0 },
    { 8, 150, 120, 250, 0.8f, 1 },  { 100, 8, 180, 230, 0.55f, 1 }, { 60, 60, 140, 180, 0.95f, 0 },
    { 150, 30, 220, 130, 0.35f, 0 }, { 20, 200, 230, 230, 0.65f, 1 } };

/* the non-commuting order: front and back interleaved, overlapping */
static const svrect ORD[8] = {
    { 16, 16, 200, 200, 0.4f, 0 },  { 40, 40, 230, 160, 0.6f, 1 },  { 30, 90, 170, 240, 0.2f, 0 },
    { 10, 120, 120, 250, 0.8f, 0 }, { 90, 10, 180, 230, 0.55f, 1 }, { 60, 60, 140, 180, 0.95f, 1 },
    { 120, 30, 250, 140, 0.35f, 0 }, { 20, 180, 230, 235, 0.65f, 1 } };

static void rect_tris(const svrect *r)
{
    float x0 = (float)r->x0, y0 = (float)r->y0, x1 = (float)r->x1, y1 = (float)r->y1;
    if (r->front) {
        glVertex3f(x0, y0, r->z); glVertex3f(x1, y0, r->z); glVertex3f(x1, y1, r->z);
        glVertex3f(x0, y0, r->z); glVertex3f(x1, y1, r->z); glVertex3f(x0, y1, r->z);
    } else {
        glVertex3f(x0, y0, r->z); glVertex3f(x1, y1, r->z); glVertex3f(x1, y0, r->z);
        glVertex3f(x0, y0, r->z); glVertex3f(x0, y1, r->z); glVertex3f(x1, y1, r->z);
    }
}

static void draw_rects(const svrect *v, int n)
{
    int k;
    glBegin(GL_TRIANGLES);
    for (k = 0; k < n; k++)
        rect_tris(&v[k]);
    glEnd();
}

/* the depth pre-pass and the volume state: depth test LESS, no depth or colour
 * writes, the stencil test on */
static void prepass(int clear_stencil)
{
    int b;
    gp_frame_ex(0, 0, 0, 0, 1.0, clear_stencil);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LESS);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
    for (b = 0; b < 4; b++)
        gp_rect((GLfloat)(64 * b), 0, (GLfloat)(64 * b + 64), 256, (GLfloat)occluder_z(64 * b));
    glDepthMask(GL_FALSE);
    glEnable(GL_STENCIL_TEST);
}

static void volume_state_end(void)
{
    glDisable(GL_STENCIL_TEST);
    glDisable(GL_CULL_FACE);
    glDepthMask(GL_TRUE);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
}

/* the GL op of a gpm op */
static GLenum gl_op(int op)
{
    switch (op) {
    case GPM_S_ZERO: return GL_ZERO;
    case GPM_S_REPLACE: return GL_REPLACE;
    case GPM_S_INCR: return GL_INCR;
    case GPM_S_DECR: return GL_DECR;
    case GPM_S_INVERT: return GL_INVERT;
    case GPM_S_INCR_WRAP: return GL_INCR_WRAP_EXT;
    case GPM_S_DECR_WRAP: return GL_DECR_WRAP_EXT;
    default: return GL_KEEP;
    }
}

/* one face's state: sfail, zfail, zpass (gpm ops) and the reference */
typedef struct { int sfail, zfail, zpass, ref; } faceops;

/* the CPU's stencil: every rectangle in submission order over the cleared
 * value, each with its own face's ops, the depth test against the bands */
static void expect_stencil(unsigned char *want, const svrect *v, int n, const faceops *front,
                           const faceops *back, int clear)
{
    int x, y, k, bits = gp.sbits > 8 ? 8 : gp.sbits;
    for (y = 0; y < GP_BB; y++)
        for (x = 0; x < GP_BB; x++) {
            int s = clear & ((1 << bits) - 1);
            for (k = 0; k < n; k++) {
                const faceops *f = v[k].front ? front : back;
                if (x < v[k].x0 || x >= v[k].x1 || y < v[k].y0 || y >= v[k].y1)
                    continue;
                /* func ALWAYS: never sfail */
                s = gpm_stencil_op(v[k].z < occluder_z(x) ? f->zpass : f->zfail, s, f->ref, bits, 0xffu);
            }
            want[y * GP_BB + x] = (unsigned char)s;
        }
}

static void check_stencil_all(const char *what, const unsigned char *want)
{
    int x, y;
    for (y = 0; y < GP_BB; y++)
        for (x = 0; x < GP_BB; x++)
            gp_check_stencil(what, x, y, want[y * GP_BB + x]);
}

/* the ONE-sided reference of a commuting volume: cull front - the back faces
 * with the back ops; cull back - the front faces with the front ops */
static void one_sided_volume(const svrect *v, int n, const faceops *front, const faceops *back)
{
    glEnable(GL_CULL_FACE);
    glCullFace(GL_FRONT);
    glStencilFunc(GL_ALWAYS, back->ref, ~0u);
    glStencilOp(gl_op(back->sfail), gl_op(back->zfail), gl_op(back->zpass));
    draw_rects(v, n);
    glCullFace(GL_BACK);
    glStencilFunc(GL_ALWAYS, front->ref, ~0u);
    glStencilOp(gl_op(front->sfail), gl_op(front->zfail), gl_op(front->zpass));
    draw_rects(v, n);
    glDisable(GL_CULL_FACE);
}

/* ... and of an ORDER-dependent one: one rectangle at a time, in order, with
 * its own face's state */
static void one_sided_in_order(const svrect *v, int n, const faceops *front, const faceops *back)
{
    int k;
    for (k = 0; k < n; k++) {
        const faceops *f = v[k].front ? front : back;
        glStencilFunc(GL_ALWAYS, f->ref, ~0u);
        glStencilOp(gl_op(f->sfail), gl_op(f->zfail), gl_op(f->zpass));
        draw_rects(&v[k], 1);
    }
}

/* two-sided state through EXT_stencil_two_side (ati = 0) or ATI_separate_stencil */
static void two_sided_state(int ati, const faceops *front, const faceops *back)
{
    if (ati) {
        glStencilFuncSeparateATI(GL_ALWAYS, GL_ALWAYS, front->ref, ~0u);
        glStencilOpSeparateATI(GL_FRONT, gl_op(front->sfail), gl_op(front->zfail), gl_op(front->zpass));
        glStencilOpSeparateATI(GL_BACK, gl_op(back->sfail), gl_op(back->zfail), gl_op(back->zpass));
        return;
    }
    glEnable(GL_STENCIL_TEST_TWO_SIDE_EXT);
    glActiveStencilFaceEXT(GL_BACK);
    glStencilFunc(GL_ALWAYS, back->ref, ~0u);
    glStencilOp(gl_op(back->sfail), gl_op(back->zfail), gl_op(back->zpass));
    glStencilMask(~0u);
    glActiveStencilFaceEXT(GL_FRONT);
    glStencilFunc(GL_ALWAYS, front->ref, ~0u);
    glStencilOp(gl_op(front->sfail), gl_op(front->zfail), gl_op(front->zpass));
    glStencilMask(~0u);
}

static void two_sided_off(int ati)
{
    if (ati) {
        glStencilFuncSeparateATI(GL_ALWAYS, GL_ALWAYS, 0, ~0u);
        glStencilOpSeparateATI(GL_FRONT_AND_BACK, GL_KEEP, GL_KEEP, GL_KEEP);
        return;
    }
    glActiveStencilFaceEXT(GL_BACK);
    glStencilFunc(GL_ALWAYS, 0, ~0u);
    glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    glActiveStencilFaceEXT(GL_FRONT);
    glDisable(GL_STENCIL_TEST_TWO_SIDE_EXT);
}

/* the light after a volume: stencil EQUAL 0 lights, the rest stays black */
static void light_pass(const unsigned char *want, const char *what)
{
    int x, y, lit;
    glStencilFunc(GL_EQUAL, 0, ~0u);
    glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    glDisable(GL_DEPTH_TEST);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glColor4ub(200, 180, 40, 255);
    gp_rect(0, 0, 256, 256, 0.0f);
    glDisable(GL_STENCIL_TEST);
    gp_label("light");
    gp_grab();
    for (y = 0; y < GP_BB; y += 2)
        for (x = 0; x < GP_BB; x += 2) {
            lit = want[y * GP_BB + x] == 0;
            gp_check_rgb(what, x, y, lit ? 200 : 0, lit ? 180 : 0, lit ? 40 : 0);
        }
}

static unsigned char g_want[GP_BB * GP_BB];

/* one shadow-volume pattern, two-sided and one-sided: both against the CPU,
 * and each other's CRC */
static void volume_pattern(int ati, const char *name, const faceops *front, const faceops *back,
                           int light)
{
    unsigned crc2;
    char what[160];
    expect_stencil(g_want, VOL, 8, front, back, 0);
    /* two-sided, ONE draw (DOOM 3's r_useTwoSidedStencil) */
    prepass(0);
    two_sided_state(ati, front, back);
    draw_rects(VOL, 8);
    two_sided_off(ati);
    gp_label("%s-two-sided", name);
    if (!gp_grab_stencil())
        return;
    crc2 = gp_last_stencil_crc();
    _snprintf(what, sizeof what - 1, "%s, two-sided in one draw: the stencil count", name);
    what[sizeof what - 1] = 0;
    check_stencil_all(what, g_want);
    if (light) {
        _snprintf(what, sizeof what - 1, "%s: the light (stencil EQUAL 0) outside the shadow", name);
        what[sizeof what - 1] = 0;
        light_pass(g_want, what);
    }
    volume_state_end();
    gp_show();
    /* the one-sided reference */
    prepass(0);
    one_sided_volume(VOL, 8, front, back);
    volume_state_end();
    gp_label("%s-one-sided", name);
    gp_grab_stencil();
    _snprintf(what, sizeof what - 1, "%s, two one-sided passes: the stencil count", name);
    what[sizeof what - 1] = 0;
    check_stencil_all(what, g_want);
    _snprintf(what, sizeof what - 1, "%s: two-sided == one-sided, bit for bit (stencil CRC)", name);
    what[sizeof what - 1] = 0;
    {
        char detail[80];
        _snprintf(detail, sizeof detail - 1, "two-sided %08x, one-sided %08x", crc2,
                  gp_last_stencil_crc());
        detail[sizeof detail - 1] = 0;
        gp_check_true(what, crc2 == gp_last_stencil_crc(), detail);
    }
    gp_show();
}

static int stencil2_common_need(void)
{
    return gp_need_bits("stencil", gp.sbits, 4) && gp_need_bits("depth", gp.dbits, 16);
}

static void stencil2_run(int ati)
{
    /* sfail, zfail, zpass, ref */
    static const faceops df_front = { GPM_S_KEEP, GPM_S_DECR_WRAP, GPM_S_KEEP, 0 },
                         df_back = { GPM_S_KEEP, GPM_S_INCR_WRAP, GPM_S_KEEP, 0 },
                         dp_front = { GPM_S_KEEP, GPM_S_KEEP, GPM_S_INCR_WRAP, 0 },
                         dp_back = { GPM_S_KEEP, GPM_S_KEEP, GPM_S_DECR_WRAP, 0 };
    if (!stencil2_common_need())
        return;
    if (ati) {
        if (!gp_need("GL_ATI_separate_stencil") ||
            !gp_need_fn((const void *)gpgl.p_glStencilOpSeparateATI, "glStencilOpSeparateATI") ||
            !gp_need_fn((const void *)gpgl.p_glStencilFuncSeparateATI, "glStencilFuncSeparateATI"))
            return;
    } else {
        if (!gp_need("GL_EXT_stencil_two_side") ||
            !gp_need_fn((const void *)gpgl.p_glActiveStencilFaceEXT, "glActiveStencilFaceEXT"))
            return;
    }
    /* the wrap ops: EXT_stencil_wrap or GL 1.4 */
    if (!gp_need_core(1, 4, "GL_EXT_stencil_wrap"))
        return;
    gp_tol(0, 0);
    volume_pattern(ati, "depth-fail", &df_front, &df_back, 1);
    if (gp_running())
        volume_pattern(ati, "depth-pass", &dp_front, &dp_back, 1);
}

void gpt_stencil2_ext(void)
{
    stencil2_run(0);
}

void gpt_stencil2_ati(void)
{
    stencil2_run(1);
}

/* ---- two-sided stencil switched on while ALREADY drawing in software ----------------------------
 * An ICD that sends some state to its software rasterizer, and is already
 * there when two-sided stencil is switched on, must still give back faces the
 * back state. Mesa 6.2's swrast_setup picks its triangle path - the one that
 * computes the facing two-sided stencil reads (ctx->_Facing) - again only on a
 * polygon, light or program change, NOT on a stencil change
 * (swrast_setup/ss_context.c _SWSETUP_NEW_RENDERINDEX); our ICD (0.1.93)
 * re-picks it when it ENTERS software (fxtris.c fxCheckIsInHardware:
 * _swsetup_Wakeup), not while it stays there. So: a logic op (XOR, colour
 * writes off - it changes no pixel) sends the draws to software, a one-sided
 * primer draw (KEEP everywhere, behind every band - it changes nothing) takes
 * them there, and only then are the faces' ops set and DOOM 3's depth-fail
 * volume drawn. GL's answer is stencil2_ext's: a logic op touches colour only.
 * (The Mesa 6.2.2 software reference, glprobe_mesaref.sh, fails this one and
 * stencil2_ext alike: it never leaves software. With _NEW_STENCIL in
 * _SWSETUP_NEW_RENDERINDEX both pass - checked 2026-12-16.) */
void gpt_stencil2_ext_fallback(void)
{
    static const faceops df_front = { GPM_S_KEEP, GPM_S_DECR_WRAP, GPM_S_KEEP, 0 },
                         df_back = { GPM_S_KEEP, GPM_S_INCR_WRAP, GPM_S_KEEP, 0 };
    if (!stencil2_common_need() || !gp_need("GL_EXT_stencil_two_side") ||
        !gp_need_fn((const void *)gpgl.p_glActiveStencilFaceEXT, "glActiveStencilFaceEXT") ||
        !gp_need_core(1, 4, "GL_EXT_stencil_wrap"))
        return;
    gp_tol(0, 0);
    expect_stencil(g_want, VOL, 8, &df_front, &df_back, 0);
    prepass(0);
    glEnable(GL_COLOR_LOGIC_OP);
    glLogicOp(GL_XOR);
    glStencilFunc(GL_ALWAYS, 0, ~0u);
    glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    gp_rect(0, 0, 256, 256, 0.95f);         /* the primer: one-sided, it changes nothing */
    two_sided_state(0, &df_front, &df_back);
    draw_rects(VOL, 8);
    two_sided_off(0);
    glLogicOp(GL_COPY);
    glDisable(GL_COLOR_LOGIC_OP);
    volume_state_end();
    gp_label("fallback-two-sided");
    if (!gp_grab_stencil())
        return;
    check_stencil_all("depth-fail, two-sided switched on while a logic op held the draws in "
                      "software: the stencil count", g_want);
    gp_show();
}

/* ---- the order-dependent state --------------------------------------------------------------- */
void gpt_stencil2_ext_order(void)
{
    /* front: zfail REPLACE 0x27, zpass INCR (saturating); back: zfail REPLACE
     * 0x13, zpass DECR (saturating) - neither commutes with the other face's */
    static const faceops front = { GPM_S_KEEP, GPM_S_REPLACE, GPM_S_INCR, 0x27 },
                         back = { GPM_S_KEEP, GPM_S_REPLACE, GPM_S_DECR, 0x13 };
    unsigned crc2;
    char detail[80];
    int clear = 1;
    if (!stencil2_common_need() || !gp_need("GL_EXT_stencil_two_side") ||
        !gp_need_fn((const void *)gpgl.p_glActiveStencilFaceEXT, "glActiveStencilFaceEXT"))
        return;
    gp_tol(0, 0);
    expect_stencil(g_want, ORD, 8, &front, &back, clear);
    /* two-sided, one draw, front and back faces interleaved */
    prepass(clear);
    two_sided_state(0, &front, &back);
    draw_rects(ORD, 8);
    two_sided_off(0);
    volume_state_end();
    gp_label("order-two-sided");
    if (!gp_grab_stencil())
        return;
    crc2 = gp_last_stencil_crc();
    check_stencil_all("two-sided, saturating INCR/DECR and REPLACE (order matters): primitive "
                      "order's count", g_want);
    gp_show();
    /* one-sided, one rectangle at a time, in the same order */
    prepass(clear);
    one_sided_in_order(ORD, 8, &front, &back);
    volume_state_end();
    gp_label("order-one-sided");
    gp_grab_stencil();
    check_stencil_all("one-sided in primitive order: the count", g_want);
    _snprintf(detail, sizeof detail - 1, "two-sided %08x, one-sided %08x", crc2, gp_last_stencil_crc());
    detail[sizeof detail - 1] = 0;
    gp_check_true("two-sided == one-sided in order, bit for bit (stencil CRC)",
                  crc2 == gp_last_stencil_crc(), detail);
    gp_show();
}
