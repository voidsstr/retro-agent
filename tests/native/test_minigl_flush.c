/* test_minigl_flush.c - TRUE-SOURCE test of immediate mode and the API emitters in
 * voodoo-cleanroom/minigl/src/vtx.c (glBegin/glEnd, glVertex*, mgl_flush) and emit_api.c
 * (mgl_emit_api: steps A and B), over the real xform.c and clip.c and a recording fake of
 * Glide's draw calls (WP5 of voodoo-cleanroom/docs/v2-minigl-plan.md, sections 4.7 and 4.8 and
 * the mgl_flush contract of section 9.1; clean-room lane, 2026-12-22).
 *
 * The transform is the identity under MGL_XF_ORTHO, so each Glide vertex's x is the GL
 * vertex's index. Asserted, each against the value the bug would give:
 *   - a full buffer (64 slots) sends whole primitives only and carries over the rest:
 *     triangles in 3s (vertex 63 starts the next batch, it is not lost), quads in 4s, a quad
 *     strip in 2s with its last two carried, a strip's last two with its parity - also when
 *     the split falls on an odd triangle - a fan's or polygon's centre and last vertex;
 *     every triangle GL would draw is drawn once, in GL's order and winding;
 *   - one 12,288-vertex GL_TRIANGLES batch (Quake II's particles) draws 4,096 triangles;
 *   - flat shading: every vertex Glide gets carries the provoking vertex's colour
 *     (0-based: triangle 3i+2, strip and fan i+2, quad 4i+3, quad strip 2i+3, polygon 0,
 *     line 2i+1, a loop's closing line the first vertex - mgl.h's "4i" and "2i+2" are GL
 *     1.1's 1-based numbers for the same vertices) across a split too; smooth keeps each own;
 *   - step C first: what mgl_emit_pkt did not send resumes at a primitive boundary (the
 *     partly sent triangle again, a strip at the triangle after the last drawn one with its
 *     parity, a fan from its centre); a batch step C takes whole is not drawn again;
 *     lines and points never go to step C;
 *   - GL_LINE_LOOP split over batches still closes on its first vertex; a batch that is not
 *     c->vx.slot carries a fan's centre and its last vertex into the slots;
 *   - an LFB lock drops the draws but keeps the carry, so the primitive goes on correctly;
 *   - glBegin folds a dirty transform and validates every time, and resolves c->em.cull
 *     (MGLX_CULL's value, else sw); errors (glVertex outside glBegin, nesting, a bad mode,
 *     no context) change nothing;
 *   - MGLX_CULL=sw culls each triangle with Glide's own area formula and sign (GL_BACK,
 *     GL_CCW, the origin, GL_FRONT and GL_CW each flip it; zero area dropped), a fan is split
 *     into runs of kept triangles; hw culls nothing; GL_FRONT_AND_BACK drops every polygon
 *     and no line;
 *   - R8: a primitive whose s/w passes 14.18's range is shifted by whole repeats (s 100 on
 *     a 256 texture: 0, not 25600); one inside the range is not touched;
 *   - step A draws fans, polygons and quads as grDrawTriangle (v0, vi, vi+1) and sends no
 *     polygon list.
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

/* ---- fakes: the rest of mglx, and Glide's draw calls --------------------------------------- */

static int g_folds, g_validates;
void mgl_fold(MglCtx *c)
{
    g_folds++;
    c->dirty &= ~MGL_DIRTY_XF;
}
void mgl_validate(MglCtx *c)
{
    g_validates++;
    c->dirty = 0;
}

/* step C: returns g_pkt_k (capped at n), -1 = all of them; records what it was handed */
static int g_pkt_k, g_pkt_calls, g_pkt_prim, g_pkt_n, g_pkt_odd, g_pkt_first;
int mgl_emit_pkt(MglCtx *c, int prim, const MglSlot *s, int n)
{
    g_pkt_calls++;
    g_pkt_prim = prim;
    g_pkt_n = n;
    g_pkt_odd = c->vx.odd;
    g_pkt_first = (int)s[0].x;
    if (g_pkt_k < 0 || g_pkt_k > n)
        return n;
    return g_pkt_k;
}

#define MAXV 70000
#define MAXD 20000
static GrVertex g_v[MAXV];
static struct {
    char kind;                  /* T triangle, P polygon list, L line, D point */
    int first, n;
} g_d[MAXD];
static int g_nv, g_nd;

static void rec(char kind, int n, const GrVertex *const *v)
{
    int i;
    if (g_nd >= MAXD || g_nv + n > MAXV)
        return;
    g_d[g_nd].kind = kind;
    g_d[g_nd].first = g_nv;
    g_d[g_nd].n = n;
    g_nd++;
    for (i = 0; i < n; i++)
        g_v[g_nv++] = *v[i];
}
void grDrawTriangle(const GrVertex *a, const GrVertex *b, const GrVertex *c)
{
    const GrVertex *v[3] = { a, b, c };
    rec('T', 3, v);
}
void grDrawPolygonVertexList(int count, const GrVertex list[])
{
    const GrVertex *v[80];
    int i;
    for (i = 0; i < count && i < 80; i++)
        v[i] = &list[i];
    rec('P', count, v);
}
void grDrawLine(const GrVertex *a, const GrVertex *b)
{
    const GrVertex *v[2] = { a, b };
    rec('L', 2, v);
}
void grDrawPoint(const GrVertex *p)
{
    const GrVertex *v[1] = { p };
    rec('D', 1, v);
}

/* ---- the context ------------------------------------------------------------------------- */

static MglCtx g_ctx;

static void ctx_new(void)
{
    MglXf *xf = &g_ctx.xf;
    memset(&g_ctx, 0, sizeof g_ctx);
    g_ctx.magic = MGL_CTX_MAGIC;
    g_ctx.wg.open = 1;
    g_ctx.wg.origin = GR_ORIGIN_UPPER_LEFT;
    g_ctx.wg.width = 640;
    g_ctx.wg.height = 480;
    g_ctx.gl.shade_model = GL_SMOOTH;
    g_ctx.gl.cull_face = GL_BACK;
    g_ctx.gl.front_face = GL_CCW;
    g_ctx.gr.cull = GR_CULL_DISABLE;
    xf->m[0] = xf->m[5] = xf->m[10] = xf->m[15] = 1.0f;
    xf->kind = MGL_XF_ORTHO;
    xf->px0 = xf->py0 = -1e9f;
    xf->px1 = xf->py1 = 1e9f;
    xf->ts[0][0] = xf->ts[0][1] = xf->ts[1][0] = xf->ts[1][1] = 256.0f;
    xf->tmu[0] = xf->tmu[1] = -1;
    xf->farclip = 1;
    mgl_sw.cull = MGL_CULL_DEFAULT;
    mgl_cur = &g_ctx;
    mgl_vtx_init(&g_ctx);
    g_nv = g_nd = 0;
    g_folds = g_validates = 0;
    g_pkt_k = 0;
    g_pkt_calls = 0;
    api_step_a = 0;
    memset(&mgl_stats, 0, sizeof mgl_stats);
}

/* vertex i: x = i, y = i % 7, z = 100, colour (i & 255, i >> 8, 7, 255) */
static void vtx(int i)
{
    GLubyte c[4];
    c[0] = (GLubyte)(i & 255);
    c[1] = (GLubyte)(i >> 8);
    c[2] = 7;
    c[3] = 255;
    glColor4ubv(c);
    glVertex3f((float)i, (float)(i % 7), 100.0f);
}

static void prim(GLenum mode, int n)
{
    int i;
    glBegin(mode);
    for (i = 0; i < n; i++)
        vtx(i);
    glEnd();
}

static int vid(const GrVertex *v)
{
    return (int)v->x;
}

/* every drawn triangle as three vertex ids (a polygon list as its fan); returns the count */
static int g_tri[30000][3];
static int g_tri_draw[30000];
static int tris(void)
{
    int d, k = 0, i;
    for (d = 0; d < g_nd; d++) {
        const GrVertex *v = &g_v[g_d[d].first];
        if (g_d[d].kind == 'T') {
            g_tri[k][0] = vid(&v[0]);
            g_tri[k][1] = vid(&v[1]);
            g_tri[k][2] = vid(&v[2]);
            g_tri_draw[k++] = d;
        } else if (g_d[d].kind == 'P') {
            for (i = 1; i + 1 < g_d[d].n; i++) {
                g_tri[k][0] = vid(&v[0]);
                g_tri[k][1] = vid(&v[i]);
                g_tri[k][2] = vid(&v[i + 1]);
                g_tri_draw[k++] = d;
            }
        }
    }
    return k;
}

static int count_kind(char kind)
{
    int d, n = 0;
    for (d = 0; d < g_nd; d++)
        n += g_d[d].kind == kind;
    return n;
}

static int is_tri(int k, int a, int b, int c)
{
    return g_tri[k][0] == a && g_tri[k][1] == b && g_tri[k][2] == c;
}

/* GL's triangle k of a strip, in GL's winding */
static void strip_tri(int k, int t[3])
{
    if (k & 1) {
        t[0] = k + 1;
        t[1] = k;
    } else {
        t[0] = k;
        t[1] = k + 1;
    }
    t[2] = k + 2;
}

/* ---- splits ---------------------------------------------------------------------------- */

TEST(t_triangles_split)
{
    int k, n, ok = 1;
    ctx_new();
    prim(GL_TRIANGLES, 100);
    n = tris();
    CHECK_EQ_I(n, 33);
    CHECK_EQ_I(count_kind('T'), 33);
    for (k = 0; k < n; k++)
        ok &= is_tri(k, 3 * k, 3 * k + 1, 3 * k + 2);
    CHECK(ok, "triangle k is (3k, 3k+1, 3k+2), in order");
    CHECK(is_tri(21, 63, 64, 65), "vertex 63 starts the next batch, it is not lost");
    CHECK_EQ_U(mgl_stats.flushes, 2);
    CHECK_EQ_U(mgl_stats.vertices, 100);
    CHECK_EQ_I(g_ctx.vx.prim, MGL_PRIM_NONE);
}

TEST(t_big_triangle_batch)
{
    int k, n, ok = 1;
    ctx_new();
    prim(GL_TRIANGLES, 12288);
    n = tris();
    CHECK_EQ_I(n, 4096);
    for (k = 0; k < n; k++)
        ok &= is_tri(k, 3 * k, 3 * k + 1, 3 * k + 2);
    CHECK(ok, "4,096 triangles, every one once, in order");
    CHECK_EQ_U(mgl_stats.vertices, 12288);
}

TEST(t_quads_split)
{
    int d, ok = 1;
    ctx_new();
    prim(GL_QUADS, 102);
    CHECK_EQ_I(g_nd, 25);
    for (d = 0; d < g_nd; d++) {
        const GrVertex *v = &g_v[g_d[d].first];
        ok &= g_d[d].kind == 'P' && g_d[d].n == 4 && vid(&v[0]) == 4 * d &&
              vid(&v[1]) == 4 * d + 1 && vid(&v[2]) == 4 * d + 2 && vid(&v[3]) == 4 * d + 3;
    }
    CHECK(ok, "one 4-vertex polygon list per quad, in order; the 2 extra vertices dropped");
    /* a split inside a quad: 63 slots, last == 0 - 15 quads, 3 carried */
    ctx_new();
    glBegin(GL_QUADS);
    for (d = 0; d < 63; d++)
        vtx(d);
    mgl_flush(&g_ctx, GL_QUADS, g_ctx.vx.slot, g_ctx.vx.n, 0);
    CHECK_EQ_I(g_nd, 15);
    CHECK_EQ_I(g_ctx.vx.n, 3);
    CHECK(g_ctx.vx.slot[0].x == 60.0f && g_ctx.vx.slot[2].x == 62.0f, "60..62 carried");
    vtx(63);
    glEnd();
    CHECK_EQ_I(g_nd, 16);
    CHECK(vid(&g_v[g_d[15].first]) == 60 && vid(&g_v[g_d[15].first + 3]) == 63, "quad 15 whole");
}

TEST(t_quad_strip_split)
{
    int k, n, ok = 1;
    ctx_new();
    prim(GL_QUAD_STRIP, 100);
    n = tris();
    CHECK_EQ_I(n, 98);
    for (k = 0; k < n; k++) {
        int q = k >> 1;
        if (k & 1)
            ok &= is_tri(k, 2 * q + 2, 2 * q + 1, 2 * q + 3);
        else
            ok &= is_tri(k, 2 * q, 2 * q + 1, 2 * q + 2);
    }
    CHECK(ok, "49 quads, two triangles each, GL's winding, across the split");
    /* an odd count: the last whole quad's two vertices and the extra one carried */
    ctx_new();
    glBegin(GL_QUAD_STRIP);
    for (k = 0; k < 63; k++)
        vtx(k);
    mgl_flush(&g_ctx, GL_QUAD_STRIP, g_ctx.vx.slot, g_ctx.vx.n, 0);
    CHECK_EQ_I(tris(), 60);
    CHECK_EQ_I(g_ctx.vx.n, 3);
    CHECK(g_ctx.vx.slot[0].x == 60.0f && g_ctx.vx.slot[2].x == 62.0f, "60..62 carried");
    vtx(63);
    glEnd();
    n = tris();
    CHECK_EQ_I(n, 62);
    CHECK(is_tri(60, 60, 61, 62) && is_tri(61, 62, 61, 63), "quad 30 whole after the carry");
}

TEST(t_strip_parity)
{
    int k, n, ok = 1, t[3];
    ctx_new();
    prim(GL_TRIANGLE_STRIP, 100);
    n = tris();
    CHECK_EQ_I(n, 98);
    for (k = 0; k < n; k++) {
        strip_tri(k, t);
        ok &= is_tri(k, t[0], t[1], t[2]);
    }
    CHECK(ok, "98 triangles in GL's winding across the split");
    /* a split on an odd triangle: 63 vertices flushed by hand, then the rest */
    ctx_new();
    glBegin(GL_TRIANGLE_STRIP);
    for (k = 0; k < 63; k++)
        vtx(k);
    mgl_flush(&g_ctx, GL_TRIANGLE_STRIP, g_ctx.vx.slot, g_ctx.vx.n, 0);
    CHECK_EQ_I(g_ctx.vx.n, 2);
    CHECK_EQ_I(g_ctx.vx.odd, 1);    /* vertices 61, 62 start triangle 61, an odd one */
    for (k = 63; k < 100; k++)
        vtx(k);
    glEnd();
    n = tris();
    CHECK_EQ_I(n, 98);
    ok = 1;
    for (k = 0; k < n; k++) {
        strip_tri(k, t);
        ok &= is_tri(k, t[0], t[1], t[2]);
    }
    CHECK(ok, "the parity survives an odd split (not turned over)");
    CHECK(is_tri(61, 62, 61, 63), "triangle 61 is (62, 61, 63), not (61, 62, 63)");
}

TEST(t_fan_and_polygon_centre)
{
    static const GLenum modes[2] = { GL_TRIANGLE_FAN, GL_POLYGON };
    int m, k, n, ok;
    for (m = 0; m < 2; m++) {
        ctx_new();
        prim(modes[m], 100);
        n = tris();
        CHECK_EQ_I(n, 98);
        ok = 1;
        for (k = 0; k < n; k++)
            ok &= is_tri(k, 0, k + 1, k + 2);
        CHECK(ok, "(0, i, i+1) for every i, the centre kept across the split");
        CHECK_EQ_I(count_kind('P'), 2);
        CHECK_EQ_I(count_kind('T'), 0);
    }
}

TEST(t_lines_points)
{
    int d, ok = 1;
    ctx_new();
    prim(GL_LINE_STRIP, 100);
    CHECK_EQ_I(g_nd, 99);
    for (d = 0; d < g_nd; d++)
        ok &= g_d[d].kind == 'L' && vid(&g_v[g_d[d].first]) == d &&
              vid(&g_v[g_d[d].first + 1]) == d + 1;
    CHECK(ok, "the line strip continues across the split");
    ctx_new();
    prim(GL_LINE_LOOP, 100);
    CHECK_EQ_I(g_nd, 100);
    CHECK(vid(&g_v[g_d[99].first]) == 99 && vid(&g_v[g_d[99].first + 1]) == 0,
          "a split loop closes on its first vertex");
    ctx_new();
    prim(GL_LINE_LOOP, 10);
    CHECK_EQ_I(g_nd, 10);
    CHECK(vid(&g_v[g_d[9].first]) == 9 && vid(&g_v[g_d[9].first + 1]) == 0, "a loop closes");
    ctx_new();
    prim(GL_LINES, 9);
    CHECK_EQ_I(g_nd, 4);
    ctx_new();
    prim(GL_POINTS, 70);
    CHECK_EQ_I(count_kind('D'), 70);
    CHECK_EQ_I(vid(&g_v[g_d[69].first]), 69);
}

/* ---- flat shading -------------------------------------------------------------------------- */

static int colour_of(const GrVertex *v)
{
    return (int)v->r + 256 * (int)v->g;
}

TEST(t_flat_provoking)
{
    int k, n, d, i, ok;
    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    prim(GL_TRIANGLES, 100);
    n = tris();
    for (k = 0, ok = 1; k < n; k++)
        for (i = 0; i < 3; i++)
            ok &= colour_of(&g_v[g_d[k].first + i]) == 3 * k + 2;
    CHECK(ok, "triangles: vertex 3i+2's colour");

    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    prim(GL_TRIANGLE_STRIP, 100);
    CHECK_EQ_I(tris(), 98);
    for (k = 0, ok = 1; k < 98; k++)
        for (i = 0; i < 3; i++)
            ok &= colour_of(&g_v[g_d[k].first + i]) == k + 2;
    CHECK(ok, "strip: vertex i+2's colour, across the split");

    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    prim(GL_TRIANGLE_FAN, 100);
    n = tris();
    CHECK_EQ_I(n, 98);
    for (k = 0, ok = 1; k < n; k++) {
        const GrVertex *v = &g_v[g_d[g_tri_draw[k]].first];
        ok &= is_tri(k, 0, k + 1, k + 2);
        for (i = 0; i < g_d[g_tri_draw[k]].n; i++)
            ok &= colour_of(&v[i]) == k + 2;
    }
    CHECK(ok, "fan: each triangle in vertex i+2's colour, the centre included");

    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    prim(GL_QUADS, 100);
    for (d = 0, ok = 1; d < g_nd; d++)
        for (i = 0; i < g_d[d].n; i++)
            ok &= colour_of(&g_v[g_d[d].first + i]) == 4 * d + 3;
    CHECK(ok && g_nd == 25, "quads: vertex 4i+3's colour");

    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    prim(GL_QUAD_STRIP, 100);
    n = tris();
    for (k = 0, ok = 1; k < n; k++)
        for (i = 0; i < 3; i++)
            ok &= colour_of(&g_v[g_d[k].first + i]) == 2 * (k >> 1) + 3;
    CHECK(ok && n == 98, "quad strip: vertex 2i+3's colour, across the split");

    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    prim(GL_POLYGON, 100);
    for (d = 0, ok = 1; d < g_nd; d++)
        for (i = 0; i < g_d[d].n; i++)
            ok &= colour_of(&g_v[g_d[d].first + i]) == 0;
    CHECK(ok && g_nd == 2, "polygon: vertex 0's colour, after the split too");

    ctx_new();
    g_ctx.gl.shade_model = GL_FLAT;
    prim(GL_LINE_LOOP, 100);
    for (d = 0, ok = 1; d < 99; d++)
        ok &= colour_of(&g_v[g_d[d].first]) == d + 1 && colour_of(&g_v[g_d[d].first + 1]) == d + 1;
    CHECK(ok, "line strip part: vertex i+1's colour");
    CHECK(colour_of(&g_v[g_d[99].first]) == 0, "the closing line: the first vertex's colour");

    /* smooth: each vertex keeps its own (what flat must not give) */
    ctx_new();
    prim(GL_TRIANGLES, 6);
    CHECK(colour_of(&g_v[0]) == 0 && colour_of(&g_v[1]) == 1 && colour_of(&g_v[2]) == 2,
          "smooth: own colours");
}

/* ---- step C ------------------------------------------------------------------------------ */

TEST(t_step_c_resume)
{
    static const int dummy = 0;
    int k, n, ok, t[3];

    /* all of it through step C: nothing through step B */
    ctx_new();
    g_ctx.em.tp = (const FxV2XTransport *)&dummy;
    g_pkt_k = -1;
    prim(GL_TRIANGLES, 30);
    CHECK_EQ_I(g_pkt_calls, 1);
    CHECK_EQ_I(g_pkt_n, 30);
    CHECK_EQ_I(g_nd, 0);

    /* 13 of 30 triangle vertices: triangle 4 was begun, so it goes again, whole */
    ctx_new();
    g_ctx.em.tp = (const FxV2XTransport *)&dummy;
    g_pkt_k = 13;
    prim(GL_TRIANGLES, 30);
    n = tris();
    CHECK_EQ_I(n, 6);
    CHECK(is_tri(0, 12, 13, 14) && is_tri(5, 27, 28, 29), "triangles 4..9 through step B");

    /* a strip: 13 vertices sent = triangles 0..10; step B from triangle 11, odd */
    ctx_new();
    g_ctx.em.tp = (const FxV2XTransport *)&dummy;
    g_pkt_k = 13;
    prim(GL_TRIANGLE_STRIP, 30);
    n = tris();
    CHECK_EQ_I(n, 17);
    for (k = 0, ok = 1; k < n; k++) {
        strip_tri(k + 11, t);
        ok &= is_tri(k, t[0], t[1], t[2]);
    }
    CHECK(ok, "the strip resumes at triangle 11 in GL's winding: (12, 11, 13)");
    CHECK_EQ_I(g_ctx.vx.odd, 0);

    /* a quad strip stopped between a quad's triangles: the second triangle only */
    ctx_new();
    g_ctx.em.tp = (const FxV2XTransport *)&dummy;
    g_ctx.gl.shade_model = GL_FLAT;
    g_pkt_k = 5;
    prim(GL_QUAD_STRIP, 10);
    n = tris();
    CHECK_EQ_I(n, 5);
    CHECK(is_tri(0, 4, 3, 5), "triangle 3 = (4, 3, 5), not quad 1 again");
    CHECK(colour_of(&g_v[0]) == 5, "its provoking vertex is quad 1's 5");

    /* a fan: triangles up to (0, 11, 12) were drawn; step B is [0, 12 .. 29] */
    ctx_new();
    g_ctx.em.tp = (const FxV2XTransport *)&dummy;
    g_pkt_k = 13;
    prim(GL_TRIANGLE_FAN, 30);
    n = tris();
    CHECK_EQ_I(n, 17);
    for (k = 0, ok = 1; k < n; k++)
        ok &= is_tri(k, 0, k + 12, k + 13);
    CHECK(ok, "the fan resumes at (0, 12, 13) with its centre");

    /* step C refused (0): everything through step B */
    ctx_new();
    g_ctx.em.tp = (const FxV2XTransport *)&dummy;
    g_pkt_k = 0;
    prim(GL_TRIANGLE_FAN, 30);
    CHECK_EQ_I(tris(), 28);

    /* the parity reaches step C with the batch: an odd split of a strip */
    ctx_new();
    g_ctx.em.tp = (const FxV2XTransport *)&dummy;
    g_pkt_k = -1;
    glBegin(GL_TRIANGLE_STRIP);
    for (k = 0; k < 63; k++)
        vtx(k);
    mgl_flush(&g_ctx, GL_TRIANGLE_STRIP, g_ctx.vx.slot, g_ctx.vx.n, 0);
    for (k = 63; k < 70; k++)
        vtx(k);
    glEnd();
    CHECK_EQ_I(g_pkt_calls, 2);
    CHECK_EQ_I(g_pkt_first, 61);
    CHECK_EQ_I(g_pkt_odd, 1);

    /* lines and points never go to step C */
    ctx_new();
    g_ctx.em.tp = (const FxV2XTransport *)&dummy;
    g_pkt_k = -1;
    prim(GL_LINES, 10);
    prim(GL_POINTS, 10);
    CHECK_EQ_I(g_pkt_calls, 0);
    CHECK_EQ_I(g_nd, 15);
}

/* ---- the LFB lock, glBegin, errors -------------------------------------------------------- */

TEST(t_lfb_drop_keeps_carry)
{
    int k, n, ok, t[3];
    ctx_new();
    g_ctx.fb.lfb_locked = 1;
    glBegin(GL_TRIANGLE_STRIP);
    CHECK_EQ_I(g_validates, 0);     /* no state sent while the LFB is locked */
    for (k = 0; k < 64; k++)
        vtx(k);
    CHECK_EQ_I(g_nd, 0);
    CHECK_EQ_I(g_ctx.vx.n, 2);
    g_ctx.fb.lfb_locked = 0;
    for (k = 64; k < 70; k++)
        vtx(k);
    glEnd();
    n = tris();
    CHECK_EQ_I(n, 6);
    for (k = 0, ok = 1; k < n; k++) {
        strip_tri(k + 62, t);
        ok &= is_tri(k, t[0], t[1], t[2]);
    }
    CHECK(ok, "after the unlock the strip goes on at triangle 62, in its winding");
}

TEST(t_begin_state_and_errors)
{
    ctx_new();
    g_ctx.dirty = MGL_DIRTY_XF;
    glBegin(GL_TRIANGLES);
    glEnd();
    CHECK_EQ_I(g_folds, 1);
    CHECK_EQ_I(g_validates, 1);
    glBegin(GL_TRIANGLES);
    glEnd();
    CHECK_EQ_I(g_folds, 1);         /* clean: no fold */
    CHECK_EQ_I(g_validates, 2);     /* validate on every glBegin */
    CHECK_EQ_I(g_ctx.em.cull, MGL_CULL_SW);
    /* MGLX_CULL=hw, read when the context's value is not resolved */
    mgl_sw.cull = MGL_CULL_HW;
    g_ctx.em.cull = MGL_CULL_DEFAULT;
    g_ctx.dirty = 0;
    glBegin(GL_TRIANGLES);
    CHECK_EQ_I(g_ctx.em.cull, MGL_CULL_HW);
    glEnd();
    mgl_sw.cull = MGL_CULL_DEFAULT;
    /* errors */
    ctx_new();
    glVertex3f(1, 2, 3);
    CHECK_EQ_I(g_ctx.vx.n, 0);
    glEnd();
    CHECK_EQ_I(g_ctx.vx.prim, MGL_PRIM_NONE);
    glBegin(0x20);
    CHECK_EQ_I(g_ctx.vx.prim, MGL_PRIM_NONE);
    glBegin(GL_TRIANGLES);
    vtx(0);
    glBegin(GL_LINES);              /* nested: ignored */
    CHECK_EQ_I(g_ctx.vx.prim, GL_TRIANGLES);
    CHECK_EQ_I(g_ctx.vx.n, 1);
    vtx(1);
    vtx(2);
    glEnd();
    CHECK_EQ_I(tris(), 1);
    CHECK(mgl_stats.unsupported >= 4, "each error logged");
    /* no window: nothing drawn, nothing validated */
    ctx_new();
    g_ctx.wg.open = 0;
    prim(GL_TRIANGLES, 6);
    CHECK_EQ_I(g_nd, 0);
    CHECK_EQ_I(g_validates, 0);
    /* no context: nothing at all */
    ctx_new();
    mgl_cur = 0;
    glBegin(GL_TRIANGLES);
    glVertex3f(0, 0, 0);
    glColor3f(1, 1, 1);
    glEnd();
    CHECK_EQ_I(g_ctx.vx.prim, MGL_PRIM_NONE);
    CHECK_EQ_I(g_nd, 0);
    mgl_cur = &g_ctx;
    /* glVertex2f's z is 0, glVertex3fv reads three floats */
    ctx_new();
    glBegin(GL_POINTS);
    glVertex2f(5, 6);
    {
        GLfloat v[3] = { 7, 8, 9 };
        glVertex3fv(v);
    }
    CHECK(g_ctx.vx.slot[0].z == 0.0f && g_ctx.vx.slot[0].y == 6.0f, "glVertex2f");
    CHECK(g_ctx.vx.slot[1].x == 7.0f && g_ctx.vx.slot[1].z == 9.0f, "glVertex3fv");
    glEnd();
}

/* ---- culling ------------------------------------------------------------------------------ */

static void tri_at(float ax, float ay, float bx, float by, float cx, float cy)
{
    glBegin(GL_TRIANGLES);
    glVertex3f(ax, ay, 1);
    glVertex3f(bx, by, 1);
    glVertex3f(cx, cy, 1);
    glEnd();
}

/* the Glide area of the triangle A, B, C (our Glide's software cull, as a formula) */
static float glide_area(float ax, float ay, float bx, float by, float cx, float cy)
{
    return (ax - bx) * (by - cy) - (bx - cx) * (ay - by);
}

/* two triangles of zero area, drawn under the current cull mode; the number Glide got.
   +0.0: A, B and C on one line (25 - 25). -0.0: A on B, so the products are +0 x -10 = -0
   and 5 x +0 = +0, and -0 - +0 = -0. Glide's sign test keeps exactly one of the two under
   either cull sign (the sign bit is all it reads), so only the area test drops both (the
   review of 2026-12-22: the old test drew +0.0 under a mask that drops +0.0 anyway) */
static int zero_areas_drawn(void)
{
    int n = g_nd;
    tri_at(0, 0, 5, 5, 10, 10);
    tri_at(10, 10, 10, 10, 5, 20);
    return g_nd - n;
}

TEST(t_cull_sw)
{
    CHECK(glide_area(0, 0, 5, 5, 10, 10) == 0.0f && !signbit(glide_area(0, 0, 5, 5, 10, 10)),
          "the +0.0 triangle");
    CHECK(glide_area(10, 10, 10, 10, 5, 20) == 0.0f && signbit(glide_area(10, 10, 10, 10, 5, 20)),
          "the -0.0 triangle");
    /* P: Glide area > 0 (clockwise on a y-down screen: a GL back face under UPPER_LEFT) */
    ctx_new();
    CHECK(glide_area(0, 0, 10, 0, 0, 10) > 0, "the positive one");
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    tri_at(0, 0, 10, 0, 0, 10);
    CHECK_EQ_I(g_nd, 0);            /* GL_BACK, GL_CCW, upper left: culls positive */
    tri_at(0, 0, 0, 10, 10, 0);
    CHECK_EQ_I(g_nd, 1);
    CHECK_EQ_U(mgl_stats.culled, 1);
    tri_at(0, 0, 5, 5, 10, 10);     /* zero area: dropped */
    CHECK_EQ_I(g_nd, 1);
    CHECK_EQ_I(zero_areas_drawn(), 0);       /* -0.0 too, which this sign would keep */
    /* each of GL_FRONT, GL_CW and the lower-left origin flips the sign; zero areas stay
       dropped under each (+0.0 under GL_FRONT and the lower left, -0.0 under GL_CW) */
    g_ctx.gl.cull_face = GL_FRONT;
    g_nd = g_nv = 0;
    tri_at(0, 0, 10, 0, 0, 10);
    CHECK_EQ_I(g_nd, 1);
    CHECK_EQ_I(zero_areas_drawn(), 0);
    g_ctx.gl.front_face = GL_CW;
    g_nd = g_nv = 0;
    tri_at(0, 0, 10, 0, 0, 10);
    CHECK_EQ_I(g_nd, 0);
    CHECK_EQ_I(zero_areas_drawn(), 0);
    g_ctx.wg.origin = GR_ORIGIN_LOWER_LEFT;
    g_nd = g_nv = 0;
    tri_at(0, 0, 10, 0, 0, 10);
    CHECK_EQ_I(g_nd, 1);
    CHECK_EQ_I(zero_areas_drawn(), 0);
    /* culling off: no area test (a zero-area triangle reaches Glide, which drops it) */
    ctx_new();
    tri_at(0, 0, 5, 5, 10, 10);
    CHECK_EQ_I(g_nd, 1);
    /* hw: mglx culls nothing */
    ctx_new();
    g_ctx.em.cull = MGL_CULL_HW;
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    tri_at(0, 0, 10, 0, 0, 10);
    CHECK_EQ_I(g_nd, 1);
    /* GL_FRONT_AND_BACK: no polygon, lines still */
    ctx_new();
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    g_ctx.gl.cull_face = GL_FRONT_AND_BACK;
    tri_at(0, 0, 0, 10, 10, 0);
    prim(GL_QUADS, 8);
    prim(GL_LINES, 4);
    CHECK_EQ_I(g_nd, 2);
    CHECK_EQ_I(count_kind('L'), 2);
}

TEST(t_cull_sw_fan_runs)
{
    /* a fan around (0, 0) whose third triangle turns the other way: Glide area = cross(a, b) */
    static const float p[7][2] = { { 0, 0 }, { 10, 0 }, { 10, -10 }, { 0, -10 },
                                   { 10, -5 }, { 5, -20 }, { 0, -20 } };
    int i, n, keep[5], want = 0;
    GLubyte col[4] = { 0, 0, 0, 255 };
    ctx_new();
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    glBegin(GL_TRIANGLE_FAN);
    for (i = 0; i < 7; i++) {
        col[0] = (GLubyte)i;          /* the vertex's index rides in red */
        glColor4ubv(col);
        glVertex3f(p[i][0], p[i][1], 1);
    }
    glEnd();
    for (i = 0; i < 5; i++) {
        keep[i] = glide_area(p[0][0], p[0][1], p[i + 1][0], p[i + 1][1], p[i + 2][0],
                             p[i + 2][1]) < 0;   /* positive is culled here */
        want += keep[i];
    }
    CHECK(keep[0] && keep[1] && !keep[2] && keep[3] && keep[4], "the fan is kept, kept, culled, kept, kept");
    /* two runs, each one polygon list with the centre: [0, 1, 2, 3] and [0, 4, 5, 6] */
    CHECK_EQ_I(g_nd, 2);
    CHECK_EQ_I(count_kind('P'), 2);
    if (g_nd == 2) {
        static const int want_ids[2][4] = { { 0, 1, 2, 3 }, { 0, 4, 5, 6 } };
        int d, ok = 1;
        for (d = 0; d < 2; d++) {
            ok &= g_d[d].n == 4;
            for (i = 0; i < 4 && i < g_d[d].n; i++)
                ok &= (int)g_v[g_d[d].first + i].r == want_ids[d][i];
        }
        CHECK(ok, "the runs of kept triangles as two fans, in order");
    }
    n = want;
    CHECK_EQ_I(n, 4);
    CHECK_EQ_U(mgl_stats.culled, 1);
    /* culling off: the whole fan is one list, the turned triangle included */
    ctx_new();
    glBegin(GL_TRIANGLE_FAN);
    for (i = 0; i < 7; i++)
        glVertex3f(p[i][0], p[i][1], 1);
    glEnd();
    CHECK_EQ_I(g_nd, 1);
    CHECK_EQ_I(g_d[0].n, 7);
}

TEST(t_fan_carry_external_batch)
{
    /* mgl_flush with a batch that is not c->vx.slot: the centre and the last vertex are
       copied into the slots, so the fan goes on round its own centre */
    MglSlot ext[10];
    int i, k, n, ok = 1;
    ctx_new();
    memset(ext, 0, sizeof ext);
    for (i = 0; i < 10; i++) {
        ext[i].x = (float)i;
        ext[i].y = (float)(i % 7);
        ext[i].z = 100.0f;
        ext[i].a = 255.0f;
    }
    glBegin(GL_TRIANGLE_FAN);
    g_ctx.vx.slot[0].x = 99.0f;        /* not the centre: the carry must overwrite it */
    mgl_flush(&g_ctx, GL_TRIANGLE_FAN, ext, 10, 0);
    CHECK_EQ_I(g_ctx.vx.n, 2);
    CHECK(g_ctx.vx.slot[0].x == 0.0f && g_ctx.vx.slot[1].x == 9.0f, "centre and last carried");
    vtx(10);
    vtx(11);
    glEnd();
    n = tris();
    CHECK_EQ_I(n, 10);
    for (k = 0; k < n; k++)
        ok &= is_tri(k, 0, k + 1, k + 2);
    CHECK(ok, "(0, i, i+1) through the external batch and on after it");
    /* the same for triangles: vertex 9 of an external 10 is carried */
    ctx_new();
    glBegin(GL_TRIANGLES);
    mgl_flush(&g_ctx, GL_TRIANGLES, ext, 10, 0);
    CHECK_EQ_I(g_ctx.vx.n, 1);
    CHECK(g_ctx.vx.slot[0].x == 9.0f, "vertex 9 carried");
    vtx(10);
    vtx(11);
    glEnd();
    CHECK_EQ_I(tris(), 4);
    CHECK(is_tri(3, 9, 10, 11), "triangle 3 = (9, 10, 11)");
}

/* ---- R8, clipping through the emitters, step A ---------------------------------------------- */

TEST(t_r8_shift)
{
    int i;
    ctx_new();
    g_ctx.xf.tmu[0] = 0;
    glBegin(GL_TRIANGLES);
    glTexCoord2f(100.0f, -50.0f);
    glVertex3f(0, 0, 1);
    glTexCoord2f(100.5f, -49.5f);
    glVertex3f(10, 0, 1);
    glTexCoord2f(101.0f, -49.0f);
    glVertex3f(0, 10, 1);
    glTexCoord2f(0.25f, 0.5f);      /* a triangle inside the range: untouched */
    glVertex3f(0, 0, 1);
    glTexCoord2f(1.25f, 0.5f);
    glVertex3f(10, 0, 1);
    glTexCoord2f(0.25f, 1.5f);
    glVertex3f(0, 10, 1);
    glEnd();
    CHECK_EQ_I(g_nd, 2);
    {
        static const float ws[3] = { 0.0f, 128.0f, 256.0f };
        static const float wt[3] = { 0.0f, 128.0f, 256.0f };
        for (i = 0; i < 3; i++) {
            CHECK(g_v[i].tmuvtx[0].sow == ws[i], "s shifted by 100 repeats: (s - 100) 256");
            CHECK(g_v[i].tmuvtx[0].tow == wt[i], "t shifted by -50 repeats");
        }
        CHECK(fabs(100.0 * 256.0) > 8192.0, "unshifted, 25600 is outside 14.18");
        CHECK(g_v[3].tmuvtx[0].sow == 64.0f && g_v[4].tmuvtx[0].sow == 320.0f, "untouched");
    }
    /* a first vertex at s = 100.25: the shift is a whole 100 repeats (s' = 0.25 x 256 = 64),
       not 100.25 (0) and not 101 (-192) */
    ctx_new();
    g_ctx.xf.tmu[0] = 0;
    glBegin(GL_TRIANGLES);
    glTexCoord2f(100.25f, 0.0f);
    glVertex3f(0, 0, 1);
    glTexCoord2f(100.75f, 0.0f);
    glVertex3f(10, 0, 1);
    glTexCoord2f(101.25f, 0.0f);
    glVertex3f(0, 10, 1);
    glEnd();
    CHECK_EQ_I(g_nd, 1);
    CHECK(g_v[0].tmuvtx[0].sow == 64.0f, "s 100.25 -> 0.25 repeats");
    CHECK(g_v[1].tmuvtx[0].sow == 192.0f && g_v[2].tmuvtx[0].sow == 320.0f, "the same shift");
}

TEST(t_clipped_through_emitters)
{
    int i;
    const char *why = 0;
    ctx_new();
    g_ctx.xf.px0 = 0;
    g_ctx.xf.px1 = 640;
    g_ctx.xf.py0 = 0;
    g_ctx.xf.py1 = 480;
    g_ctx.gl.shade_model = GL_FLAT;
    glBegin(GL_TRIANGLES);
    glColor3f(1, 0, 0);
    glVertex3f(-100, 100, 1);
    glColor3f(0, 1, 0);
    glVertex3f(300, 100, 1);
    glColor3f(0, 0, 1);
    glVertex3f(300, 300, 1);
    glEnd();
    CHECK_EQ_I(g_nd, 1);
    CHECK_EQ_I(g_d[0].kind, 'P');   /* the clipped triangle is a polygon list in step B */
    CHECK_EQ_I(g_d[0].n, 4);
    for (i = 0; i < g_d[0].n; i++) {
        const GrVertex *v = &g_v[g_d[0].first + i];
        if (v->x < -0.01f)
            why = "a vertex left of the viewport";
        if (!(v->b == 255.0f && v->r == 0.0f && v->g == 0.0f))
            why = "not the provoking (last) vertex's colour";
    }
    CHECK(why == 0, why ? why : "");
    CHECK_EQ_U(mgl_stats.clipped, 1);
    /* wholly outside: nothing */
    g_nd = g_nv = 0;
    tri_at(-10, 0, -20, 0, -10, 10);
    CHECK_EQ_I(g_nd, 0);
}

TEST(t_step_a)
{
    int k, n, ok = 1;
    ctx_new();
    api_step_a = 1;
    prim(GL_TRIANGLE_FAN, 10);
    prim(GL_QUADS, 4);
    prim(GL_POLYGON, 5);
    CHECK_EQ_I(count_kind('P'), 0);
    n = tris();
    CHECK_EQ_I(n, 8 + 2 + 3);
    for (k = 0; k < 8; k++)
        ok &= is_tri(k, 0, k + 1, k + 2);
    CHECK(ok, "the fan as (v0, vi, vi+1)");
    CHECK(is_tri(8, 0, 1, 2) && is_tri(9, 0, 2, 3), "a quad as (0, 1, 2), (0, 2, 3)");
    CHECK(is_tri(10, 0, 1, 2) && is_tri(12, 0, 3, 4), "the polygon as a fan");
    /* step A culls nothing itself (Glide does): a back face reaches grDrawTriangle */
    ctx_new();
    api_step_a = 1;
    g_ctx.gl.enables |= MGL_EN_CULL_FACE;
    tri_at(0, 0, 10, 0, 0, 10);
    CHECK_EQ_I(g_nd, 1);
    api_step_a = 0;
}

MUNIT_MAIN("minigl flush", {
    RUN(t_triangles_split);
    RUN(t_big_triangle_batch);
    RUN(t_quads_split);
    RUN(t_quad_strip_split);
    RUN(t_strip_parity);
    RUN(t_fan_and_polygon_centre);
    RUN(t_lines_points);
    RUN(t_flat_provoking);
    RUN(t_step_c_resume);
    RUN(t_lfb_drop_keeps_carry);
    RUN(t_begin_state_and_errors);
    RUN(t_cull_sw);
    RUN(t_cull_sw_fan_runs);
    RUN(t_fan_carry_external_batch);
    RUN(t_r8_shift);
    RUN(t_clipped_through_emitters);
    RUN(t_step_a);
})
