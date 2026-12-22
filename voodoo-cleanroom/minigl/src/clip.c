/* SPDX-License-Identifier: MIT */
/*
 * clip.c - the clipper: Sutherland-Hodgman in M's space (plan section 4.8; the mgl_clip
 * contract of section 9.1). WP5, pure, cold. Part of mglx (voodoo-cleanroom/minigl), MIT
 * licence: see ../README.md.
 *
 * Input: one convex polygon of n vertices in GL order, as mgl_xform left them (n = 2 is a
 * segment and n = 1 a point: the emitters clip lines and points through the same planes).
 * The undivided attributes are interpolated before the divide: cx..cw from the MglWin, and
 * s and t of both units and the colour read from the slots through MglWin.slot.
 *
 * The planes, in this order, each only when a vertex is outside it (the OR of the input
 * outcodes; a vertex the clipper makes lies between vertices inside every other plane):
 *   NEAR    MGL_XF_PERSP: W >= wnear. MGL_XF_ORTHO and MGL_XF_GENERIC: the z' form of
 *           xform.c (none when A == 0).
 *   FAR     only while xf->farclip: W <= wfar, or the z' form (until observed: Q13).
 *   W       MGL_XF_GENERIC only, when no depth pair bounds w' below: w' >= CLIP_WMIN. With
 *           both NEAR and FAR, -w <= z_clip <= w already gives w' >= 0, so the plane count
 *           never passes MGL_CLIP_PLANES.
 *   X0 X1 Y0 Y1  the side planes, the smaller of px0/px1 (py0/py1) being X0's (Y0's).
 * An input vertex is inside or outside a plane by its own outcode bit, which is what
 * mgl_xform decided (MGL_XF_GENERIC's NEAR bit holds two planes, so there both are measured
 * again). A vertex the clipper made is measured with the same distance expressions as
 * xform.c's.
 *
 * Each new vertex lies on the edge from its inside end P to its outside end Q:
 * t = dP / (dP - dQ), always from P, clamped to [0, 1], and every attribute is
 * P + t (Q - P) (until observed: Q13). Two polygons that share a clipped edge therefore make
 * the same vertex bit for bit, whichever way round each holds the edge.
 *
 * Output: a vertex that came through untouched and had no outcode is copied whole, so it
 * keeps the bits mgl_xform gave it (a neighbour drawn unclipped shares them exactly). Every
 * other vertex is divided here as mgl_xform divides: oow = 1 / w' (1 under MGL_XF_ORTHO),
 * x, y, ooz (clamped to [CLIP_ZMIN, CLIP_ZMAX]), z = 0, the colour, and tmuvtx for each unit
 * xf->tmu names. out = 0; slot = the input vertex's slot, or -1 for a vertex made here.
 * The vertex order of the input is kept, so the winding is.
 *
 * Refused, with one log line each and 0 returned (nothing drawn): an input vertex without a
 * slot, more input than the clipper holds, an output that would pass `cap`, and an output
 * vertex at w' <= 0 (only a degenerate MGL_XF_GENERIC matrix can make one).
 * Flat shading is the caller's: it gives every returned vertex the provoking vertex's
 * colour.
 */
#include "mgl.h"

#define CLIP_MAX  (MGL_VTX_SLOTS + MGL_CLIP_PLANES + 2)   /* vertices a stage can hold */
#define CLIP_ZMIN 0.5f                                    /* as xform.c's XF_ZMIN */
#define CLIP_ZMAX 65534.5f                                /* as xform.c's XF_ZMAX */
#define CLIP_WMIN (1.0f / 65536.0f)                       /* as xform.c's XF_WMIN */

/* a vertex while it is being clipped: the undivided attributes */
typedef struct ClipV {
    float cx, cy, cz, cw;
    float s0, t0, s1, t1;
    float r, g, b, a;
    FxU32 out;                  /* an input vertex: its outcode; a made vertex: 0 */
    FxI32 src;                  /* an input vertex: its index in `in`; a made vertex: -1 */
} ClipV;

enum { CP_NEAR, CP_FAR, CP_W, CP_X0, CP_X1, CP_Y0, CP_Y1 };

/* the planes, set up once per call */
typedef struct ClipSetup {
    int   kind;
    float xlo, xhi, ylo, yhi;
    float wnear, wfar;
    float nz, fz;               /* B - A and A + B */
    int   zneg;                 /* A < 0 */
    int   bits_near;            /* an input vertex's NEAR bit decides the NEAR plane */
    int   nplanes;
    int   plane[MGL_CLIP_PLANES + 1];
} ClipSetup;

typedef union ClipBits {
    float f;
    FxU32 u;
    FxI32 i;
} ClipBits;

typedef FxU32 __attribute__((__may_alias__)) ClipWord;

static ClipV clip_buf[2][CLIP_MAX];
static int   clip_said_slot, clip_said_size, clip_said_cap, clip_said_w;

static float clip_dist(const ClipSetup *cs, int plane, const ClipV *v)
{
    switch (plane) {
    case CP_NEAR:
        if (cs->kind == MGL_XF_PERSP)
            return v->cw - cs->wnear;
        return cs->zneg ? cs->nz * v->cw - v->cz : v->cz - cs->nz * v->cw;
    case CP_FAR:
        if (cs->kind == MGL_XF_PERSP)
            return cs->wfar - v->cw;
        return cs->zneg ? v->cz - cs->fz * v->cw : cs->fz * v->cw - v->cz;
    case CP_W:
        return v->cw - CLIP_WMIN;
    case CP_X0:
        return v->cx - cs->xlo * v->cw;
    case CP_X1:
        return cs->xhi * v->cw - v->cx;
    case CP_Y0:
        return v->cy - cs->ylo * v->cw;
    default:
        return cs->yhi * v->cw - v->cy;
    }
}

/* the outcode bit an input vertex carries for a plane; 0 = measure it */
static FxU32 clip_bit(const ClipSetup *cs, int plane)
{
    switch (plane) {
    case CP_NEAR:
        return cs->bits_near ? MGL_OUT_NEAR : 0;
    case CP_FAR:
        return MGL_OUT_FAR;
    case CP_X0:
        return MGL_OUT_X0;
    case CP_X1:
        return MGL_OUT_X1;
    case CP_Y0:
        return MGL_OUT_Y0;
    case CP_Y1:
        return MGL_OUT_Y1;
    default:
        return 0;
    }
}

static int clip_inside(const ClipV *v, FxU32 bit, float d)
{
    ClipBits b;
    if (bit && v->src >= 0)
        return !(v->out & bit);
    b.f = d;
    return !(b.u >> 31);
}

/* the point on the edge from p (inside, distance dp) to q (outside, dq) */
static void clip_lerp(ClipV *o, const ClipV *p, const ClipV *q, float dp, float dq)
{
    float den = dp - dq, t;
    ClipBits b;
    t = 0.0f;
    b.f = den;
    if (b.i > 0) {                  /* den > 0: an ordinary crossing */
        t = dp / den;
        b.f = t;
        if (b.i < 0)                /* dp < 0 (or -0): the inside end is on the plane */
            t = 0.0f;
        else if (b.i > 0x3F800000)  /* past q, or a NaN */
            t = 1.0f;
    }
    o->cx = p->cx + t * (q->cx - p->cx);
    o->cy = p->cy + t * (q->cy - p->cy);
    o->cz = p->cz + t * (q->cz - p->cz);
    o->cw = p->cw + t * (q->cw - p->cw);
    o->s0 = p->s0 + t * (q->s0 - p->s0);
    o->t0 = p->t0 + t * (q->t0 - p->t0);
    o->s1 = p->s1 + t * (q->s1 - p->s1);
    o->t1 = p->t1 + t * (q->t1 - p->t1);
    o->r = p->r + t * (q->r - p->r);
    o->g = p->g + t * (q->g - p->g);
    o->b = p->b + t * (q->b - p->b);
    o->a = p->a + t * (q->a - p->a);
    o->out = 0;
    o->src = -1;
}

/* one plane over a polygon of n >= 3 vertices; -1 when the output would not fit */
static int clip_polygon_plane(const ClipSetup *cs, int plane, const ClipV *src, int n,
                              ClipV *dst)
{
    const FxU32 bit = clip_bit(cs, plane);
    const ClipV *p = &src[n - 1];
    float dp = clip_dist(cs, plane, p);
    int pin = clip_inside(p, bit, dp);
    int i, k = 0;

    for (i = 0; i < n; i++) {
        const ClipV *q = &src[i];
        float dq = clip_dist(cs, plane, q);
        int qin = clip_inside(q, bit, dq);
        if (pin != qin) {
            if (k >= CLIP_MAX)
                return -1;
            if (pin)
                clip_lerp(&dst[k++], p, q, dp, dq);
            else
                clip_lerp(&dst[k++], q, p, dq, dp);
        }
        if (qin) {
            if (k >= CLIP_MAX)
                return -1;
            dst[k++] = *q;
        }
        p = q;
        dp = dq;
        pin = qin;
    }
    return k;
}

/* one plane over a segment; 0 when it lies outside */
static int clip_segment_plane(const ClipSetup *cs, int plane, ClipV *v)
{
    const FxU32 bit = clip_bit(cs, plane);
    float d0 = clip_dist(cs, plane, &v[0]), d1 = clip_dist(cs, plane, &v[1]);
    int in0 = clip_inside(&v[0], bit, d0), in1 = clip_inside(&v[1], bit, d1);
    ClipV t;
    if (in0 && in1)
        return 1;
    if (!in0 && !in1)
        return 0;
    if (in0) {
        clip_lerp(&t, &v[0], &v[1], d0, d1);
        v[1] = t;
    } else {
        clip_lerp(&t, &v[1], &v[0], d1, d0);
        v[0] = t;
    }
    return 1;
}

static void clip_setup(ClipSetup *cs, const MglXf *xf, FxU32 any)
{
    ClipBits b;
    int zplanes = 0;
    cs->kind = xf->kind;
    cs->xlo = xf->px0;
    cs->xhi = xf->px1;
    if (cs->xlo > cs->xhi) {
        cs->xlo = xf->px1;
        cs->xhi = xf->px0;
    }
    cs->ylo = xf->py0;
    cs->yhi = xf->py1;
    if (cs->ylo > cs->yhi) {
        cs->ylo = xf->py1;
        cs->yhi = xf->py0;
    }
    cs->wnear = xf->wnear;
    cs->wfar = xf->wfar;
    cs->nz = xf->zb - xf->za;
    cs->fz = xf->za + xf->zb;
    b.f = xf->za;
    cs->zneg = b.i < 0;
    cs->bits_near = xf->kind != MGL_XF_GENERIC;
    cs->nplanes = 0;
    if (xf->kind == MGL_XF_PERSP) {
        b.f = xf->wnear;
        if (b.i <= 0)               /* as xform.c: a near plane at or behind the eye */
            cs->wnear = CLIP_WMIN;
        zplanes = 2;
    } else if (b.u & 0x7FFFFFFFu) {
        zplanes = 2;
    }
    if (any & MGL_OUT_NEAR) {
        if (zplanes)
            cs->plane[cs->nplanes++] = CP_NEAR;
        if (xf->kind == MGL_XF_GENERIC && (!zplanes || !xf->farclip))
            cs->plane[cs->nplanes++] = CP_W;
    }
    if ((any & MGL_OUT_FAR) && zplanes && xf->farclip)
        cs->plane[cs->nplanes++] = CP_FAR;
    if (any & MGL_OUT_X0)
        cs->plane[cs->nplanes++] = CP_X0;
    if (any & MGL_OUT_X1)
        cs->plane[cs->nplanes++] = CP_X1;
    if (any & MGL_OUT_Y0)
        cs->plane[cs->nplanes++] = CP_Y0;
    if (any & MGL_OUT_Y1)
        cs->plane[cs->nplanes++] = CP_Y1;
}

/* the divide and the GrVertex for one output vertex; 0 when w' <= 0 */
static int clip_emit(const MglXf *xf, const ClipV *q, const MglWin *in, MglWin *o)
{
    ClipBits b, zmin, zmax;
    float oow, ooz;
    FxI32 tmu0 = xf->tmu[0], tmu1 = xf->tmu[1];

    if (q->src >= 0 && in[q->src].out == 0) {
        *o = in[q->src];
        return 1;
    }
    b.f = q->cw;
    if (b.i <= 0 || b.u >= 0x7F800000u)     /* w' <= 0, -0, +inf or a NaN */
        return 0;
    o->cx = q->cx;
    o->cy = q->cy;
    o->cz = q->cz;
    o->cw = q->cw;
    if (xf->kind == MGL_XF_ORTHO) {
        oow = 1.0f;
        o->v.x = q->cx;
        o->v.y = q->cy;
        ooz = q->cz;
    } else {
        oow = 1.0f / q->cw;
        o->v.x = q->cx * oow;
        o->v.y = q->cy * oow;
        ooz = q->cz * oow;
    }
    ((ClipWord *)&o->v.z)[0] = 0;
    o->v.r = q->r;
    o->v.g = q->g;
    o->v.b = q->b;
    o->v.a = q->a;
    zmin.f = CLIP_ZMIN;
    zmax.f = CLIP_ZMAX;
    b.f = ooz;
    if (b.i < zmin.i)
        b.i = zmin.i;
    else if (b.i > zmax.i)
        b.i = zmax.i;
    ((ClipWord *)&o->v.ooz)[0] = b.u;
    o->v.oow = oow;
    if (tmu0 >= 0 && tmu0 < MGL_GR_TMUS) {
        o->v.tmuvtx[tmu0].sow = (q->s0 * xf->ts[0][0]) * oow;
        o->v.tmuvtx[tmu0].tow = (q->t0 * xf->ts[0][1]) * oow;
        o->v.tmuvtx[tmu0].oow = oow;
    }
    if (tmu1 >= 0 && tmu1 < MGL_GR_TMUS && tmu1 != tmu0) {
        o->v.tmuvtx[tmu1].sow = (q->s1 * xf->ts[1][0]) * oow;
        o->v.tmuvtx[tmu1].tow = (q->t1 * xf->ts[1][1]) * oow;
        o->v.tmuvtx[tmu1].oow = oow;
    }
    o->out = 0;
    o->slot = q->src >= 0 ? in[q->src].slot : -1;
    return 1;
}

int mgl_clip(const MglXf *xf, const MglSlot *s, const MglWin *in, int n, MglWin *out, int cap)
{
    ClipSetup cs;
    ClipV *cur = clip_buf[0], *nxt = clip_buf[1];
    FxU32 any = 0, every = 0xFFFFFFFFu;
    int i, k, pl;

    if (n <= 0)
        return 0;
    if (n > CLIP_MAX - MGL_CLIP_PLANES) {
        if (!clip_said_size) {
            clip_said_size = 1;
            mgl_log("!!! mgl_clip: %d vertices in one polygon, more than the clipper holds: "
                    "not drawn", n);
        }
        return 0;
    }
    for (i = 0; i < n; i++) {
        const MglWin *w = &in[i];
        const MglSlot *p;
        if (w->slot < 0) {
            if (!clip_said_slot) {
                clip_said_slot = 1;
                mgl_log("!!! mgl_clip: an input vertex has no slot: not drawn");
            }
            return 0;
        }
        p = &s[w->slot];
        cur[i].cx = w->cx;
        cur[i].cy = w->cy;
        cur[i].cz = w->cz;
        cur[i].cw = w->cw;
        cur[i].s0 = p->s0;
        cur[i].t0 = p->t0;
        cur[i].s1 = p->s1;
        cur[i].t1 = p->t1;
        cur[i].r = p->r;
        cur[i].g = p->g;
        cur[i].b = p->b;
        cur[i].a = p->a;
        cur[i].out = w->out;
        cur[i].src = i;
        any |= w->out;
        every &= w->out;
    }
    if (every)                      /* every vertex outside one plane: nothing is left */
        return 0;
    clip_setup(&cs, xf, any);
    k = n;
    if (n == 1) {
        k = any ? 0 : 1;            /* a point is kept whole or not at all */
    } else if (n == 2) {
        for (pl = 0; pl < cs.nplanes && k; pl++)
            k = clip_segment_plane(&cs, cs.plane[pl], cur) ? 2 : 0;
    } else {
        for (pl = 0; pl < cs.nplanes; pl++) {
            ClipV *t;
            k = clip_polygon_plane(&cs, cs.plane[pl], cur, k, nxt);
            if (k < 0) {
                if (!clip_said_size) {
                    clip_said_size = 1;
                    mgl_log("!!! mgl_clip: a clipped polygon outgrew the clipper: not drawn");
                }
                return 0;
            }
            t = cur;
            cur = nxt;
            nxt = t;
            if (k < 3)
                return 0;
        }
    }
    if (k > cap) {
        if (!clip_said_cap) {
            clip_said_cap = 1;
            mgl_log("!!! mgl_clip: %d vertices out, the caller holds %d: not drawn", k, cap);
        }
        return 0;
    }
    for (i = 0; i < k; i++) {
        if (!clip_emit(xf, &cur[i], in, &out[i])) {
            if (!clip_said_w) {
                clip_said_w = 1;
                mgl_log("!!! mgl_clip: a clipped vertex at w <= 0 (a degenerate projection): "
                        "the polygon is not drawn");
            }
            return 0;
        }
    }
    return k;
}
