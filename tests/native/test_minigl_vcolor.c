/* test_minigl_vcolor.c - TRUE-SOURCE test of the current vertex state in
 * voodoo-cleanroom/minigl/src/vtx.c (glColor*, glTexCoord2f, the GL_SGIS_multitexture calls,
 * the slot a glVertex call fills) and of the colour Glide gets under GL_FLAT from
 * emit_api.c (WP5 of voodoo-cleanroom/docs/v2-minigl-plan.md, sections 3.2 and 4.8;
 * clean-room lane, 2026-12-22). The name is _vcolor because WP4's test_minigl_color.c
 * tests the alpha reference and blend state.
 *
 * Asserted, each against the value the bug would give:
 *   - the k round trip (until observed: Q11): glColor4f(k / 255.f) stores exactly k for
 *     every k in 0..255 (not 256 k / 255, a scale by 256), and k / 255.0f (what
 *     glGetFloatv(GL_CURRENT_COLOR) gives) is the float that went in. The unrounded product
 *     fl(k / 255) x 255 is never below k - k / 255 repeats k's bits every 8 places, so the
 *     bit after a float's 24th is k's leading 1 and fl(k / 255) rounds up - so a truncating
 *     conversion of an unstored product gives k as well;
 *   - 0.5 is 127.5, a float, not 127 or 128 (a byte);
 *   - the clamp by the float's bits: -0.5, -0, +0, -inf and a negative NaN give 0; 1.0,
 *     1.5, +inf and a positive NaN give 255;
 *   - glColor4ubv stores exactly k; glColor3f and glColor3fv set alpha to 255, not leave it;
 *   - glVertex copies the position and the current state word for word into the slot (a
 *     NaN texture coordinate too), glVertex2f's z is +0; glTexCoord2f writes unit 0,
 *     glMTexCoord2f[v]SGIS the unit its target names and nothing for another target;
 *     glSelectTextureSGIS picks the unit; mgl_vtx_init's colour is 255 and its coordinates 0;
 *   - GL_FLAT: every vertex Glide gets carries all four components of the provoking vertex
 *     (GL 1.1, 0-based: triangle 3i+2, strip and fan i+2, quad 4i+3, quad strip 2i+3,
 *     polygon 0, line 2i+1, a strip's line i+1, a loop's closing line vertex 0); GL_SMOOTH
 *     keeps each vertex's own.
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
#include "../../voodoo-cleanroom/minigl/src/emit_api.c"
#include "../../voodoo-cleanroom/minigl/src/vtx.c"

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

void mgl_fold(MglCtx *c)
{
    c->dirty &= ~MGL_DIRTY_XF;
}
void mgl_validate(MglCtx *c)
{
    c->dirty = 0;
}
int mgl_emit_pkt(MglCtx *c, int prim, const MglSlot *s, int n)
{
    (void)c;
    (void)prim;
    (void)s;
    (void)n;
    return 0;
}

#define MAXV 256
static GrVertex g_v[MAXV];
static int g_nv;

static void rec(int n, const GrVertex *const *v)
{
    int i;
    for (i = 0; i < n && g_nv < MAXV; i++)
        g_v[g_nv++] = *v[i];
}
void grDrawTriangle(const GrVertex *a, const GrVertex *b, const GrVertex *c)
{
    const GrVertex *v[3] = { a, b, c };
    rec(3, v);
}
void grDrawPolygonVertexList(int count, const GrVertex list[])
{
    int i;
    for (i = 0; i < count && g_nv < MAXV; i++)
        g_v[g_nv++] = list[i];
}
void grDrawLine(const GrVertex *a, const GrVertex *b)
{
    const GrVertex *v[2] = { a, b };
    rec(2, v);
}
void grDrawPoint(const GrVertex *p)
{
    const GrVertex *v[1] = { p };
    rec(1, v);
}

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

static MglCtx g_ctx;

static void ctx_new(void)
{
    MglXf *xf = &g_ctx.xf;
    memset(&g_ctx, 0, sizeof g_ctx);
    g_ctx.magic = MGL_CTX_MAGIC;
    g_ctx.wg.open = 1;
    g_ctx.wg.origin = GR_ORIGIN_UPPER_LEFT;
    g_ctx.gl.shade_model = GL_SMOOTH;
    g_ctx.gl.cull_face = GL_BACK;
    g_ctx.gl.front_face = GL_CCW;
    xf->m[0] = xf->m[5] = xf->m[10] = xf->m[15] = 1.0f;
    xf->kind = MGL_XF_ORTHO;
    xf->px0 = xf->py0 = -1e9f;
    xf->px1 = xf->py1 = 1e9f;
    xf->tmu[0] = xf->tmu[1] = -1;
    mgl_sw.cull = MGL_CULL_DEFAULT;
    mgl_cur = &g_ctx;
    mgl_vtx_init(&g_ctx);
    g_nv = 0;
    memset(&mgl_stats, 0, sizeof mgl_stats);
}

TEST(t_k_round_trip)
{
    int k, ok = 1, gets = 1, below = 0, scaled = 0;
    ctx_new();
    for (k = 0; k < 256; k++) {
        float f = (float)k / 255.0f;
        glColor4f(f, f, f, f);
        ok &= fbits(g_ctx.vx.cur.r) == fbits((float)k) && fbits(g_ctx.vx.cur.a) == fbits((float)k);
        gets &= fbits(g_ctx.vx.cur.r / 255.0f) == fbits(f);
        below += (double)f * 255.0 < (double)k;        /* the exact product, before rounding */
        scaled += g_ctx.vx.cur.r == f * 256.0f;
    }
    CHECK(ok, "glColor4f(k / 255) stores exactly k for every k");
    CHECK(gets, "k / 255.0f is the float that went in");
    CHECK_EQ_I(below, 0);           /* a truncation of the unrounded product is k too */
    CHECK_EQ_I(scaled, 1);          /* only k = 0 agrees with a scale by 256 */
    /* the other float entry points */
    for (k = 0; k < 256; k++) {
        float v[4];
        v[0] = (float)k / 255.0f;
        v[1] = (float)(255 - k) / 255.0f;
        v[2] = v[0];
        v[3] = v[1];
        glColor4fv(v);
        ok &= g_ctx.vx.cur.r == (float)k && g_ctx.vx.cur.g == (float)(255 - k) &&
              g_ctx.vx.cur.a == (float)(255 - k);
        glColor3fv(v);
        ok &= g_ctx.vx.cur.b == (float)k && g_ctx.vx.cur.a == 255.0f;
        g_ctx.vx.cur.a = 7.0f;
        glColor3f(v[1], v[0], v[0]);
        ok &= g_ctx.vx.cur.r == (float)(255 - k) && g_ctx.vx.cur.a == 255.0f;
    }
    CHECK(ok, "glColor4fv, glColor3fv and glColor3f; glColor3* alpha 255, not left at 7");
    glColor4f(0.5f, 0.25f, 0.75f, 0.5f);
    CHECK_EQ_U(fbits(g_ctx.vx.cur.r), fbits(127.5f));
    CHECK_EQ_U(fbits(g_ctx.vx.cur.g), fbits(63.75f));
    CHECK_EQ_U(fbits(g_ctx.vx.cur.b), fbits(191.25f));
    CHECK(g_ctx.vx.cur.r != 127.0f && g_ctx.vx.cur.r != 128.0f, "a float, not a byte");
}

TEST(t_clamps)
{
    static const struct {
        FxU32 in;
        float want;
    } c[] = {
        { 0xBF000000u, 0.0f },       /* -0.5 */
        { 0x80000000u, 0.0f },       /* -0 */
        { 0x00000000u, 0.0f },       /* +0 */
        { 0xFF800000u, 0.0f },       /* -inf */
        { 0xFFC00000u, 0.0f },       /* a negative NaN */
        { 0x3F800000u, 255.0f },     /* 1.0 */
        { 0x3FC00000u, 255.0f },     /* 1.5 */
        { 0x7F800000u, 255.0f },     /* +inf */
        { 0x7FC00000u, 255.0f },     /* a positive NaN */
        { 0x3F7FFFFFu, 0.0f },       /* just under 1: 255 x that, checked below */
    };
    int i, n = (int)(sizeof c / sizeof c[0]);
    ctx_new();
    for (i = 0; i < n; i++) {
        float f = bitsf(c[i].in);
        glColor4f(f, 0.5f, f, 0.5f);
        if (i == n - 1) {
            CHECK_EQ_U(fbits(g_ctx.vx.cur.r), fbits(f * 255.0f));
            CHECK(g_ctx.vx.cur.r < 255.0f, "just under 1 is not clamped");
        } else {
            CHECK_EQ_U(fbits(g_ctx.vx.cur.r), fbits(c[i].want));
            CHECK_EQ_U(fbits(g_ctx.vx.cur.b), fbits(c[i].want));
        }
        CHECK_EQ_U(fbits(g_ctx.vx.cur.g), fbits(127.5f));
    }
    /* -0 gives +0, not -0 */
    glColor4f(-0.0f, 0, 0, 0);
    CHECK_EQ_U(fbits(g_ctx.vx.cur.r), 0);
}

TEST(t_ubv)
{
    int k, ok = 1;
    GLubyte v[4];
    ctx_new();
    for (k = 0; k < 256; k++) {
        v[0] = (GLubyte)k;
        v[1] = (GLubyte)(255 - k);
        v[2] = (GLubyte)(k ^ 0x55);
        v[3] = (GLubyte)(k >> 1);
        glColor4ubv(v);
        ok &= fbits(g_ctx.vx.cur.r) == fbits((float)k) &&
              fbits(g_ctx.vx.cur.g) == fbits((float)(255 - k)) &&
              fbits(g_ctx.vx.cur.b) == fbits((float)(k ^ 0x55)) &&
              fbits(g_ctx.vx.cur.a) == fbits((float)(k >> 1));
    }
    CHECK(ok, "glColor4ubv stores k, each component its own");
}

TEST(t_slot_and_texcoords)
{
    GLfloat st[2] = { 3.0f, -4.0f };
    MglSlot *p;
    ctx_new();
    /* mgl_vtx_init's state */
    CHECK(g_ctx.vx.cur.r == 255.0f && g_ctx.vx.cur.g == 255.0f && g_ctx.vx.cur.b == 255.0f &&
              g_ctx.vx.cur.a == 255.0f, "the initial colour is 255");
    CHECK(g_ctx.vx.cur.s0 == 0.0f && g_ctx.vx.cur.t0 == 0.0f && g_ctx.vx.cur.s1 == 0.0f &&
              g_ctx.vx.cur.t1 == 0.0f, "the initial coordinates are 0");
    CHECK_EQ_I(g_ctx.vx.prim, MGL_PRIM_NONE);
    glTexCoord2f(0.25f, bitsf(0x7FC00123u));
    glMTexCoord2fSGIS(GL_TEXTURE1_SGIS, 5.0f, 6.0f);
    glColor4f(0.2f, 0.4f, 0.6f, 0.8f);
    glBegin(GL_POINTS);
    glVertex3f(1.5f, -2.5f, 1e30f);
    p = &g_ctx.vx.slot[0];
    CHECK_EQ_U(fbits(p->x), fbits(1.5f));
    CHECK_EQ_U(fbits(p->y), fbits(-2.5f));
    CHECK_EQ_U(fbits(p->z), fbits(1e30f));
    CHECK_EQ_U(fbits(p->s0), fbits(0.25f));
    CHECK_EQ_U(fbits(p->t0), 0x7FC00123u);     /* copied as a word, the NaN's payload kept */
    CHECK_EQ_U(fbits(p->s1), fbits(5.0f));
    CHECK_EQ_U(fbits(p->t1), fbits(6.0f));
    CHECK_EQ_U(fbits(p->r), fbits(0.2f * 255.0f));
    CHECK_EQ_U(fbits(p->a), fbits(0.8f * 255.0f));
    glVertex2f(7.0f, 8.0f);
    CHECK_EQ_U(fbits(g_ctx.vx.slot[1].z), 0);
    CHECK_EQ_U(fbits(g_ctx.vx.slot[1].x), fbits(7.0f));
    glEnd();
    /* the multitexture targets */
    glMTexCoord2fvSGIS(GL_TEXTURE0_SGIS, st);
    CHECK(g_ctx.vx.cur.s0 == 3.0f && g_ctx.vx.cur.t0 == -4.0f, "unit 0 from the fv form");
    CHECK(g_ctx.vx.cur.s1 == 5.0f, "unit 1 untouched");
    glMTexCoord2fSGIS(0x84C0, 9.0f, 9.0f);     /* GL_TEXTURE0_ARB: not an SGIS target */
    glMTexCoord2fvSGIS(0x1234, st);
    CHECK(g_ctx.vx.cur.s0 == 3.0f && g_ctx.vx.cur.s1 == 5.0f, "another target writes nothing");
    CHECK(mgl_stats.unsupported >= 2, "and is logged");
    glSelectTextureSGIS(GL_TEXTURE1_SGIS);
    CHECK_EQ_I(g_ctx.unit, 1);
    glSelectTextureSGIS(0x84C1);
    CHECK_EQ_I(g_ctx.unit, 1);
    glSelectTextureSGIS(GL_TEXTURE0_SGIS);
    CHECK_EQ_I(g_ctx.unit, 0);
    /* glTexCoord2f writes unit 0 whatever unit is selected */
    glSelectTextureSGIS(GL_TEXTURE1_SGIS);
    glTexCoord2f(11.0f, 12.0f);
    CHECK(g_ctx.vx.cur.s0 == 11.0f && g_ctx.vx.cur.s1 == 5.0f, "glTexCoord2f is unit 0");
}

/* draw mode with n vertices, vertex i in the colour (i, 255 - i, 2 i, 100 + i) */
static void draw(GLenum mode, int n)
{
    int i;
    GLubyte col[4];
    g_nv = 0;
    glBegin(mode);
    for (i = 0; i < n; i++) {
        col[0] = (GLubyte)i;
        col[1] = (GLubyte)(255 - i);
        col[2] = (GLubyte)(2 * i);
        col[3] = (GLubyte)(100 + i);
        glColor4ubv(col);
        glVertex3f((float)(i * 10 % 37), (float)(i * i % 23), 1.0f);
    }
    glEnd();
}

/* the drawn vertex j carries vertex p's colour in all four components */
static int has_colour(int j, int p)
{
    return g_v[j].r == (float)p && g_v[j].g == (float)(255 - p) && g_v[j].b == (float)(2 * p) &&
           g_v[j].a == (float)(100 + p);
}

TEST(t_flat_provoking)
{
    int j, ok;
    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;

    draw(GL_TRIANGLES, 6);
    CHECK_EQ_I(g_nv, 6);
    for (j = 0, ok = 1; j < g_nv; j++)
        ok &= has_colour(j, 3 * (j / 3) + 2);
    CHECK(ok, "triangles: 3i+2");

    draw(GL_TRIANGLE_STRIP, 5);
    CHECK_EQ_I(g_nv, 9);
    for (j = 0, ok = 1; j < g_nv; j++)
        ok &= has_colour(j, j / 3 + 2);
    CHECK(ok, "strip: i+2");

    draw(GL_QUADS, 8);
    CHECK_EQ_I(g_nv, 8);
    for (j = 0, ok = 1; j < g_nv; j++)
        ok &= has_colour(j, 4 * (j / 4) + 3);
    CHECK(ok, "quads: 4i+3 (GL's 1-based 4i)");

    draw(GL_QUAD_STRIP, 6);
    CHECK_EQ_I(g_nv, 12);
    for (j = 0, ok = 1; j < g_nv; j++)
        ok &= has_colour(j, 2 * (j / 6) + 3);
    CHECK(ok, "quad strip: 2i+3 (GL's 1-based 2i+2)");

    draw(GL_POLYGON, 5);
    CHECK_EQ_I(g_nv, 5);
    for (j = 0, ok = 1; j < g_nv; j++)
        ok &= has_colour(j, 0);
    CHECK(ok, "polygon: vertex 0");

    draw(GL_LINES, 4);
    CHECK_EQ_I(g_nv, 4);
    for (j = 0, ok = 1; j < g_nv; j++)
        ok &= has_colour(j, 2 * (j / 2) + 1);
    CHECK(ok, "lines: 2i+1");

    draw(GL_LINE_STRIP, 4);
    CHECK_EQ_I(g_nv, 6);
    for (j = 0, ok = 1; j < g_nv; j++)
        ok &= has_colour(j, j / 2 + 1);
    CHECK(ok, "line strip: i+1");

    draw(GL_LINE_LOOP, 4);
    CHECK_EQ_I(g_nv, 8);
    for (j = 0, ok = 1; j < 6; j++)
        ok &= has_colour(j, j / 2 + 1);
    CHECK(ok && has_colour(6, 0) && has_colour(7, 0), "line loop: the closing line is vertex 0's");

    draw(GL_POINTS, 3);
    CHECK(g_nv == 3 && has_colour(0, 0) && has_colour(2, 2), "points: their own");
}

TEST(t_flat_fan)
{
    /* a fan drawn as one polygon list: under GL_FLAT each triangle has its own provoking
       vertex, so the list is broken into triangles whose every vertex is i+2's colour */
    int j, ok = 1;
    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    draw(GL_TRIANGLE_FAN, 5);
    CHECK_EQ_I(g_nv, 9);
    for (j = 0; j < g_nv; j++)
        ok &= has_colour(j, j / 3 + 2);
    CHECK(ok, "fan: i+2, the centre included");
    /* one colour throughout: one list, the centre's colour is the same */
    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    {
        int i;
        glBegin(GL_TRIANGLE_FAN);
        glColor4f(1.0f, 0.0f, 0.5f, 1.0f);
        for (i = 0; i < 5; i++)
            glVertex3f((float)(i * 10 % 37), (float)(i * i % 23), 1.0f);
        glEnd();
    }
    CHECK_EQ_I(g_nv, 5);            /* one list of five, not three triangles */
}

TEST(t_smooth_keeps_own)
{
    int j, ok = 1;
    ctx_new();
    draw(GL_TRIANGLES, 6);
    for (j = 0; j < g_nv; j++)
        ok &= has_colour(j, j);
    CHECK(ok, "smooth triangles: own colours");
    draw(GL_QUADS, 4);
    for (j = 0, ok = 1; j < g_nv; j++)
        ok &= has_colour(j, j);
    CHECK(ok, "smooth quad: own colours");
    draw(GL_LINE_LOOP, 3);
    CHECK(g_nv == 6 && has_colour(4, 2) && has_colour(5, 0), "smooth loop: the closing line's own");
}

MUNIT_MAIN("minigl vcolor", {
    RUN(t_k_round_trip);
    RUN(t_clamps);
    RUN(t_ubv);
    RUN(t_slot_and_texcoords);
    RUN(t_flat_provoking);
    RUN(t_flat_fan);
    RUN(t_smooth_keeps_own);
})
