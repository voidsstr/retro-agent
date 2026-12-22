/* SPDX-License-Identifier: MIT */
/*
 * emit_api.c - steps A and B: whole GL primitives to Glide's public draw calls (plan
 * sections 3.2, 4.7 and 4.8). WP5. Part of mglx (voodoo-cleanroom/minigl), MIT licence:
 * see ../README.md.
 *
 * mgl_emit_api gets whole primitives of one GL mode, transformed by mgl_xform (the vertices'
 * slots are c->vx.batch) and, for GL_TRIANGLE_STRIP, the parity of the first triangle in
 * c->vx.odd. What it sends (plan section 4.7):
 *   GL_TRIANGLES        grDrawTriangle each.
 *   GL_TRIANGLE_STRIP   grDrawTriangle each, in GL's winding: triangle k is (k, k+1, k+2),
 *                       or (k+1, k, k+2) when it is an odd triangle of the strip (the order
 *                       of an odd triangle's vertices until observed: Q13).
 *   GL_QUAD_STRIP       the same, as a triangle strip over the same vertices; c->vx.odd is
 *                       the parity of its first triangle too.
 *   GL_TRIANGLE_FAN     step A: grDrawTriangle (v0, vi, vi+1). Step B: one
 *   GL_POLYGON          grDrawPolygonVertexList for the whole fan or polygon.
 *   GL_QUADS            step A: (0,1,2) then (0,2,3). Step B: one polygon list per quad.
 *                       (The triangulation order until observed: Q13.)
 *   GL_POINTS, GL_LINES, GL_LINE_STRIP, GL_LINE_LOOP  grDrawPoint / grDrawLine.
 * Step A is a build of its own: compile with -DMGL_STEP_A=1. It never calls
 * grDrawPolygonVertexList, mglx culls nothing itself and Glide's software cull in
 * grDrawTriangle does it all (vtx.c keeps c->em.cull at MGL_CULL_HW, so state.c sends
 * grCullMode with the sign), as 3dfx's stream does (Q3).
 *
 * Clipping (plan section 4.8). A primitive whose vertices all have no outcode goes straight
 * to Glide. One whose vertices are all outside one plane is dropped. Any other goes through
 * mgl_clip: a triangle on its own; a fan triangle by triangle, the runs of inside triangles
 * still sent as fans; a GL polygon or a quad whole (both are convex). The clipped polygon is
 * drawn as a fan from its first vertex. Draws keep GL's order: nothing is ever reordered.
 *
 * Culling (MGLX_CULL, plan section 4.7; the default until observed: Q3, Q21).
 *   sw  (c->em.cull == MGL_CULL_SW; state.c keeps grCullMode(GR_CULL_DISABLE)): before any
 *       Glide call, every triangle - each fan triangle of a polygon, clipped ones included -
 *       is tested with our Glide's own software-cull arithmetic, a formula and not its
 *       text: with A, B, C in the order Glide would get them,
 *         area = (A.x - B.x) (B.y - C.y) - (B.x - C.x) (A.y - B.y),  stored as a float;
 *       a zero area (either sign) is dropped, and the mode's sign is culled: GR_CULL_NEGATIVE
 *       culls a set sign bit, GR_CULL_POSITIVE a clear one. In step B a fan or polygon is
 *       split into runs of kept triangles, one polygon list per run.
 *   hw  (MGL_CULL_HW): mglx culls nothing; grDrawTriangle culls in software and the polygon
 *       lists cull in the chip (whether the chip flips the sign in fan mode until observed:
 *       Q21).
 *   The sign: GL culls the faces glCullFace names, a face being front when its area in GL
 *   window coordinates is positive under GL_CCW (negative under GL_CW). Glide's area has
 *   GL's sign with a lower-left origin and the opposite one with an upper-left origin. So
 *   GL_BACK, GL_CCW and a lower-left origin cull GR_CULL_NEGATIVE, and each of GL_FRONT,
 *   GL_CW and an upper-left origin flips it. GL_FRONT_AND_BACK drops every polygon here in
 *   both steps, since Glide has no mode for it.
 *
 * Flat shading (GL_FLAT): every vertex Glide gets for a primitive carries the colour of the
 * primitive's provoking vertex (GL 1.1 table 2.6, here numbered from 0): the last vertex of
 * an independent triangle, k+2 of strip and fan triangle k, the last of each quad (4i+3),
 * the last of each quad of a quad strip (2i+3), the first vertex of a GL polygon, the
 * second vertex of a line. The colour is the slot's, so clipped vertices get it too. A fan
 * whose vertices do not all share one colour is sent triangle by triangle.
 *
 * R8 (plan section 4.9): the TMU iterates s/w and t/w as 14.18 fixed point (+-8192). Only a
 * primitive with a vertex beyond API_R8_LIMIT on a TMU in use is changed: its s and t are
 * shifted by whole repeats, so that its first vertex sits within half a repeat of 0. The
 * shift assumes GL_REPEAT (Quake II's only wrap mode; MglTexUnit carries no wrap mode).
 * Points and lines are never shifted.
 *
 * Nothing here converts a float to an integer or touches the x87 control word: it runs
 * inside mgl_flush, at the flush's precision (vtx.c).
 */
#include "mgl.h"

#ifndef MGL_STEP_A
#define MGL_STEP_A 0
#endif

#define API_MAX      (MGL_VTX_SLOTS + MGL_CLIP_PLANES + 2)
#define API_R8_LIMIT 7680.0f    /* 14.18 holds +-8192: half a 1024-unit margin kept */

static int api_step_a = MGL_STEP_A;     /* 1 = step A (a host test may set it) */

typedef union ApiBits {
    float f;
    FxU32 u;
    FxI32 i;
} ApiBits;

typedef FxU32 __attribute__((__may_alias__)) ApiWord;

/* one mgl_emit_api call's view of the context */
static struct ApiRun {
    MglCtx        *c;
    const MglSlot *s;           /* c->vx.batch */
    int            flat;        /* GL_FLAT */
    int            swcull;      /* mglx culls (step B, MGLX_CULL=sw, GL_CULL_FACE on) */
    FxU32          cullmask;    /* swcull: 0x80000000 culls a negative area, 0 a positive */
    int            r8;          /* a vertex may leave 14.18: check each primitive */
    FxU32          r8lim;       /* API_R8_LIMIT's bits */
    FxI32          unit[MGL_GR_TMUS];   /* per TMU: the unit drawing through it, -1 none */
    float          rs[MGL_GR_TMUS], rt[MGL_GR_TMUS];    /* per TMU: one repeat, Glide units */
} ar;

static GrVertex api_fan[API_MAX];       /* step B: one polygon list */
static GrVertex api_t3[3];              /* one triangle or line with a colour or a shift */
static MglWin   api_cin[3];             /* mgl_clip's input for a triangle or a line */
static MglWin   api_cout[API_MAX];      /* mgl_clip's output */
static int      api_said_cullproto, api_said_r8;

/* ---- small helpers ------------------------------------------------------------------- */

static int api_colour_is(const GrVertex *g, const MglSlot *f)
{
    const ApiWord *a = (const ApiWord *)&g->r, *b = (const ApiWord *)&f->r;
    return a[0] == b[0] && a[1] == b[1] && a[2] == b[2] &&
           ((const ApiWord *)&g->a)[0] == ((const ApiWord *)&f->a)[0];
}

static void api_colour_set(GrVertex *g, const MglSlot *f)
{
    const ApiWord *b = (const ApiWord *)&f->r;
    ApiWord *a = (ApiWord *)&g->r;
    a[0] = b[0];
    a[1] = b[1];
    a[2] = b[2];
    ((ApiWord *)&g->a)[0] = ((const ApiWord *)&f->a)[0];
}

static int api_slot_colour_eq(const MglSlot *p, const MglSlot *q)
{
    const ApiWord *a = (const ApiWord *)&p->r, *b = (const ApiWord *)&q->r;
    return a[0] == b[0] && a[1] == b[1] && a[2] == b[2] && a[3] == b[3];
}

/* Glide's software cull (see the top of this file): 1 = draw the triangle */
static int api_keep(const GrVertex *a, const GrVertex *b, const GrVertex *c3)
{
    float dxab = a->x - b->x, dxbc = b->x - c3->x;
    float dyab = a->y - b->y, dybc = b->y - c3->y;
    ApiBits area;
    area.f = dxab * dybc - dxbc * dyab;
    if (!(area.u & 0x7FFFFFFFu))
        return 0;
    return (FxI32)(area.u ^ ar.cullmask) < 0;
}

/* the cull sign (see the top of this file) */
static FxI32 api_cull_sign(const MglCtx *c)
{
    int neg = 1;
    if (c->gl.front_face == GL_CW)
        neg ^= 1;
    if (c->gl.cull_face == GL_FRONT)
        neg ^= 1;
    if (c->wg.origin == GR_ORIGIN_UPPER_LEFT)
        neg ^= 1;
    return neg ? GR_CULL_NEGATIVE : GR_CULL_POSITIVE;
}

/* ---- R8 ------------------------------------------------------------------------------ */

static int api_r8_over(const GrVertex *g)
{
    int t;
    for (t = 0; t < MGL_GR_TMUS; t++) {
        if (ar.unit[t] < 0)
            continue;
        if ((((const ApiWord *)&g->tmuvtx[t].sow)[0] & 0x7FFFFFFFu) > ar.r8lim ||
            (((const ApiWord *)&g->tmuvtx[t].tow)[0] & 0x7FFFFFFFu) > ar.r8lim)
            return 1;
    }
    return 0;
}

/* whole repeats nearest to the coordinate sow / oow, in Glide units (one repeat = `one`);
 * 0 when that cannot be known */
static float api_repeats(float sow, float oow, float one)
{
    volatile float r;
    ApiBits b;
    float q;
    b.f = oow;
    if (b.i <= 0 || b.u >= 0x7F800000u)
        return 0.0f;
    b.f = one;
    if (b.i <= 0 || b.u >= 0x7F800000u)
        return 0.0f;
    q = (sow / oow) / one;
    b.f = q;
    if ((b.u & 0x7FFFFFFFu) >= 0x4A800000u)     /* 2^22 and beyond, or a NaN */
        return 0.0f;
    r = q + 12582912.0f;                        /* 1.5 x 2^23: rounds q to an integer */
    r = r - 12582912.0f;
    return r * one;
}

/* shift the copies g[0..n) by whole repeats (R8) */
static void api_r8_shift(GrVertex *g, int n)
{
    int t, i;
    for (t = 0; t < MGL_GR_TMUS; t++) {
        float ks, kt;
        if (ar.unit[t] < 0)
            continue;
        ks = api_repeats(g[0].tmuvtx[t].sow, g[0].tmuvtx[t].oow, ar.rs[t]);
        kt = api_repeats(g[0].tmuvtx[t].tow, g[0].tmuvtx[t].oow, ar.rt[t]);
        for (i = 0; i < n; i++) {
            float w = g[i].tmuvtx[t].oow;
            g[i].tmuvtx[t].sow = g[i].tmuvtx[t].sow - ks * w;
            g[i].tmuvtx[t].tow = g[i].tmuvtx[t].tow - kt * w;
        }
    }
    if (!api_said_r8) {
        for (i = 0; i < n; i++) {
            if (api_r8_over(&g[i])) {
                api_said_r8 = 1;
                mgl_log("!!! R8: a primitive spans more texture repeats than the TMU's 14.18 "
                        "holds; drawn as it is");
                break;
            }
        }
    }
}

/* ---- the draws ------------------------------------------------------------------------ */

/* grDrawTriangle on three vertices with no outcode, after the flat colour and R8 */
static void api_draw3(const GrVertex *a, const GrVertex *b, const GrVertex *c3,
                      const MglSlot *fl)
{
    int colour = fl && !(api_colour_is(a, fl) && api_colour_is(b, fl) && api_colour_is(c3, fl));
    int shift = ar.r8 && (api_r8_over(a) || api_r8_over(b) || api_r8_over(c3));
    if (colour || shift) {
        api_t3[0] = *a;
        api_t3[1] = *b;
        api_t3[2] = *c3;
        if (colour) {
            api_colour_set(&api_t3[0], fl);
            api_colour_set(&api_t3[1], fl);
            api_colour_set(&api_t3[2], fl);
        }
        if (shift)
            api_r8_shift(api_t3, 3);
        a = &api_t3[0];
        b = &api_t3[1];
        c3 = &api_t3[2];
    }
    grDrawTriangle(a, b, c3);
    mgl_stats.tris_api++;
}

/* step B: one polygon list v0, r[0..nr) */
static void api_list(const MglWin *v0, const MglWin *r, int nr, const MglSlot *fl)
{
    int i, n = nr + 1;
    api_fan[0] = v0->v;
    for (i = 0; i < nr; i++)
        api_fan[i + 1] = r[i].v;
    if (fl)
        for (i = 0; i < n; i++)
            api_colour_set(&api_fan[i], fl);
    if (ar.r8) {
        for (i = 0; i < n; i++) {
            if (api_r8_over(&api_fan[i])) {
                api_r8_shift(api_fan, n);
                break;
            }
        }
    }
    grDrawPolygonVertexList(n, api_fan);
    mgl_stats.polys_api++;
}

/* the polygon v0, r[0..nr) with no outcode: fan triangles (v0, r[i], r[i+1]) */
static void api_polygon(const MglWin *v0, const MglWin *r, int nr, const MglSlot *fl)
{
    int i;
    if (nr < 2)
        return;
    if (api_step_a) {
        for (i = 0; i + 1 < nr; i++)
            api_draw3(&v0->v, &r[i].v, &r[i + 1].v, fl);
        return;
    }
    if (!ar.swcull) {
        api_list(v0, r, nr, fl);
        return;
    }
    /* step B with mglx culling: runs of kept fan triangles, one polygon list each */
    i = 0;
    while (i + 1 < nr) {
        int j = i;
        while (j + 1 < nr && api_keep(&v0->v, &r[j].v, &r[j + 1].v))
            j++;
        if (j > i)
            api_list(v0, r + i, j - i + 1, fl);     /* triangles i .. j-1 */
        if (j + 1 < nr)
            mgl_stats.culled++;                     /* triangle j */
        i = j + 1;
    }
}

/* a primitive with some vertex outside: clip it, then draw what is left */
static void api_clipped(const MglWin *in, int n, const MglSlot *fl)
{
    int k, r8;
    mgl_stats.clipped++;
    k = mgl_clip(&ar.c->xf, ar.s, in, n, api_cout, API_MAX);
    if (k < 3)
        return;
    r8 = ar.r8;
    if (ar.unit[0] >= 0 || ar.unit[1] >= 0)
        ar.r8 = 1;              /* clipped vertices were not in the batch's R8 scan */
    api_polygon(&api_cout[0], &api_cout[1], k - 1, fl);
    ar.r8 = r8;
}

/* one triangle of a list, strip or fan; pv is its provoking vertex */
static void api_tri(const MglWin *a, const MglWin *b, const MglWin *c3, const MglWin *pv)
{
    const MglSlot *fl = ar.flat ? &ar.s[pv->slot] : 0;
    if (!(a->out | b->out | c3->out)) {
        if (ar.swcull && !api_keep(&a->v, &b->v, &c3->v)) {
            mgl_stats.culled++;
            return;
        }
        api_draw3(&a->v, &b->v, &c3->v, fl);
        return;
    }
    if (a->out & b->out & c3->out)
        return;
    api_cin[0] = *a;
    api_cin[1] = *b;
    api_cin[2] = *c3;
    api_clipped(api_cin, 3, fl);
}

/* a GL polygon or a quad: n vertices, convex, pv provoking */
static void api_whole(const MglWin *v, int n, const MglWin *pv)
{
    const MglSlot *fl = ar.flat ? &ar.s[pv->slot] : 0;
    FxU32 any = 0, every = 0xFFFFFFFFu;
    int i;
    for (i = 0; i < n; i++) {
        any |= v[i].out;
        every &= v[i].out;
    }
    if (!any) {
        api_polygon(&v[0], &v[1], n - 1, fl);
        return;
    }
    if (every)
        return;
    api_clipped(v, n, fl);
}

static void api_fan_prim(const MglWin *v, int n)
{
    FxU32 any = 0;
    int i, run;
    for (i = 0; i < n; i++)
        any |= v[i].out;
    if (ar.flat) {
        /* each fan triangle takes its last vertex's colour: one list only when all agree */
        const MglSlot *f0 = &ar.s[v[0].slot];
        int same = 1;
        for (i = 1; i < n && same; i++)
            same = api_slot_colour_eq(&ar.s[v[i].slot], f0);
        if (!same) {
            for (i = 1; i + 1 < n; i++)
                api_tri(&v[0], &v[i], &v[i + 1], &v[i + 1]);
            return;
        }
    }
    if (!any) {
        api_polygon(&v[0], &v[1], n - 1, 0);
        return;
    }
    /* some vertex outside: the runs of inside triangles as fans, the others one by one */
    run = 1;
    for (i = 1; i + 1 < n; i++) {
        if (!(v[0].out | v[i].out | v[i + 1].out))
            continue;
        if (i > run)
            api_polygon(&v[0], &v[run], i - run + 1, 0);
        api_tri(&v[0], &v[i], &v[i + 1], &v[i + 1]);
        run = i + 1;
    }
    if (n - 1 > run)
        api_polygon(&v[0], &v[run], n - run, 0);
}

/* a line from a to b; b is the provoking vertex */
static void api_line(const MglWin *a, const MglWin *b)
{
    const MglSlot *fl = ar.flat ? &ar.s[b->slot] : 0;
    const GrVertex *pa = &a->v, *pb = &b->v;
    if (a->out | b->out) {
        if (a->out & b->out)
            return;
        api_cin[0] = *a;
        api_cin[1] = *b;
        mgl_stats.clipped++;
        if (mgl_clip(&ar.c->xf, ar.s, api_cin, 2, api_cout, API_MAX) != 2)
            return;
        pa = &api_cout[0].v;
        pb = &api_cout[1].v;
    }
    if (fl && !(api_colour_is(pa, fl) && api_colour_is(pb, fl))) {
        api_t3[0] = *pa;
        api_t3[1] = *pb;
        api_colour_set(&api_t3[0], fl);
        api_colour_set(&api_t3[1], fl);
        pa = &api_t3[0];
        pb = &api_t3[1];
    }
    grDrawLine(pa, pb);
}

/* the triangles GL would draw for n vertices of prim (for the culled counter) */
static int api_tri_count(int prim, int n)
{
    switch (prim) {
    case GL_TRIANGLES:
        return n / 3;
    case GL_QUADS:
        return (n / 4) * 2;
    default:
        return n >= 3 ? n - 2 : 0;
    }
}

void mgl_emit_api(MglCtx *c, int prim, MglWin *v, int n)
{
    int i, odd;

    if (n <= 0)
        return;
    ar.c = c;
    ar.s = c->vx.batch ? c->vx.batch : c->vx.slot;
    ar.flat = c->gl.shade_model == GL_FLAT;
    ar.swcull = 0;
    ar.cullmask = 0;
    if ((c->gl.enables & MGL_EN_CULL_FACE) && prim >= GL_TRIANGLES) {
        if (c->gl.cull_face == GL_FRONT_AND_BACK) {
            mgl_stats.culled += (FxU32)api_tri_count(prim, n);
            return;
        }
        if (!api_step_a && c->em.cull != MGL_CULL_HW) {
            ar.swcull = 1;
            ar.cullmask = api_cull_sign(c) == GR_CULL_NEGATIVE ? 0x80000000u : 0u;
            if (c->gr.cull != GR_CULL_DISABLE && !api_said_cullproto) {
                api_said_cullproto = 1;
                mgl_log("!!! MGLX_CULL=sw with grCullMode %d sent: Glide culls as well as mglx",
                        (int)c->gr.cull);
            }
        }
    }
    {
        ApiBits b;
        b.f = API_R8_LIMIT;
        ar.r8lim = b.u;
    }
    for (i = 0; i < MGL_GR_TMUS; i++)
        ar.unit[i] = -1;
    for (i = 0; i < MGL_UNITS; i++) {
        FxI32 t = c->xf.tmu[i];
        if (t >= 0 && t < MGL_GR_TMUS && ar.unit[t] < 0) {
            ar.unit[t] = i;
            ar.rs[t] = c->xf.ts[i][0];
            ar.rt[t] = c->xf.ts[i][1];
        }
    }
    ar.r8 = 0;
    if (prim >= GL_TRIANGLES && (ar.unit[0] >= 0 || ar.unit[1] >= 0)) {
        for (i = 0; i < n; i++) {
            if (!v[i].out && api_r8_over(&v[i].v)) {
                ar.r8 = 1;
                break;
            }
        }
    }

    odd = c->vx.odd & 1;
    switch (prim) {
    case GL_POINTS:
        for (i = 0; i < n; i++)
            if (!v[i].out)
                grDrawPoint(&v[i].v);
        break;
    case GL_LINES:
        for (i = 0; i + 1 < n; i += 2)
            api_line(&v[i], &v[i + 1]);
        break;
    case GL_LINE_LOOP:
    case GL_LINE_STRIP:
        for (i = 0; i + 1 < n; i++)
            api_line(&v[i], &v[i + 1]);
        if (prim == GL_LINE_LOOP && n >= 2)
            api_line(&v[n - 1], &v[0]);     /* GL: the closing line's provoking is the first */
        break;
    case GL_TRIANGLES:
        for (i = 0; i + 2 < n; i += 3)
            api_tri(&v[i], &v[i + 1], &v[i + 2], &v[i + 2]);
        break;
    case GL_TRIANGLE_STRIP:
        for (i = 0; i + 2 < n; i++) {
            if ((i ^ odd) & 1)
                api_tri(&v[i + 1], &v[i], &v[i + 2], &v[i + 2]);
            else
                api_tri(&v[i], &v[i + 1], &v[i + 2], &v[i + 2]);
        }
        break;
    case GL_QUAD_STRIP:
        for (i = 0; i + 2 < n; i++) {
            int p = 2 * ((i + odd) >> 1) + 3 - odd;     /* the last vertex of its quad */
            if (p >= n)
                p = n - 1;
            if ((i ^ odd) & 1)
                api_tri(&v[i + 1], &v[i], &v[i + 2], &v[p]);
            else
                api_tri(&v[i], &v[i + 1], &v[i + 2], &v[p]);
        }
        break;
    case GL_TRIANGLE_FAN:
        if (n >= 3)
            api_fan_prim(v, n);
        break;
    case GL_POLYGON:
        if (n >= 3)
            api_whole(v, n, &v[0]);
        break;
    case GL_QUADS:
        for (i = 0; i + 3 < n; i += 4)
            api_whole(&v[i], 4, &v[i + 3]);
        break;
    default:
        break;
    }
}
