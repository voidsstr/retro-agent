/* SPDX-License-Identifier: MIT */
/*
 * xform.c - the transform: vertex slots to clip-space coordinates, outcodes and the GrVertex
 * Glide draws (plan sections 3.3 and 4.8; the MglXf contract of section 9.1). WP5, pure.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * For each slot of the batch:
 *   - cx..cw = M (x, y, z, 1). Each row is summed left to right, m[r] x + m[4+r] y +
 *     m[8+r] z + m[12+r] (until observed: Q12). MGL_XF_ORTHO takes w' = 1 and divides by
 *     nothing.
 *   - The outcodes. Each is the sign bit of a distance, read as an integer, so the loop has
 *     no FPU compare:
 *       X0  cx - xlo w'       X1  xhi w' - cx       Y0  cy - ylo w'       Y1  yhi w' - cy
 *     xlo..yhi are xf's side planes. They may come in either order: the smaller of px0 and
 *     px1 is X0's plane, the larger X1's, and the same for y.
 *     NEAR and FAR under MGL_XF_PERSP are integer tests on W's bits: NEAR when W is below
 *     wnear (so w' <= 0, -0 and a negative NaN are all NEAR), FAR when W is above wfar
 *     (only while xf->farclip).
 *     NEAR and FAR under MGL_XF_ORTHO and MGL_XF_GENERIC state GL's -w <= z_clip <= w in M's
 *     space, where z' = A z_clip + B w' (A = za, B = zb, plan section 3.3):
 *       near  sA (z' - (B - A) w') >= 0        far  sA ((A + B) w' - z') >= 0
 *     with sA the sign of A. A depth range of one value (A == 0) has no depth plane.
 *     MGL_XF_GENERIC also sets NEAR when w' is below MGL_XF_WMIN, so nothing at w' <= 0 is
 *     ever accepted, whatever the projection.
 *   - Only a vertex with no outcode is divided, and only its GrVertex is written:
 *       oow = 1 / w' (1 under MGL_XF_ORTHO); x, y = cx oow, cy oow (window coordinates, in
 *       Glide's origin: M already holds the viewport and the y flip);
 *       ooz = cz oow, clamped to [XF_ZMIN, XF_ZMAX]. Glide leaves the Z iterator wrapping
 *       (fbzColorPath bit 28 clear), so every ooz mglx sends stays inside 0..65535 with a
 *       margin (plan section 4.8; the margin until observed: Q1);
 *       z = 0 (Glide ignores it; written so that a logged GrVertex holds no stale value);
 *       r, g, b, a = the slot's, bit for bit;
 *       for each unit u with xf->tmu[u] >= 0: tmuvtx[tmu[u]] = ((s ts[u][0]) oow,
 *       (t ts[u][1]) oow, oow) (until observed: Q12). A TMU no unit uses is left as it is.
 *   - out = the outcodes, slot = the slot's index in `in`.
 * A vertex with an outcode keeps only cx..cw, out and slot: it reaches Glide only through
 * mgl_clip, which makes its own output.
 *
 * Nothing here converts a float to an integer, loads the x87 control word or compares
 * floats inside the loop: the flush (vtx.c) owns the control word (plan section 3.3).
 */
#include "mgl.h"

/* the window-depth clamp (plan section 4.8): inside 0..65535 by half a unit */
#define XF_ZMIN 0.5f
#define XF_ZMAX 65534.5f

/* the w plane of MGL_XF_GENERIC (clip.c states the same plane with CLIP_WMIN) */
#define XF_WMIN (1.0f / 65536.0f)

typedef union XfBits {
    float f;
    FxU32 u;
    FxI32 i;
} XfBits;

typedef FxU32 __attribute__((__may_alias__)) XfWord;

FxU32 mgl_xform(const MglXf *xf, const MglSlot *in, int n, MglWin *out)
{
    const float *m = xf->m;
    const int kind = xf->kind;
    float xlo = xf->px0, xhi = xf->px1, ylo = xf->py0, yhi = xf->py1;
    float nz = 0.0f, fz = 0.0f;
    float ts00 = xf->ts[0][0], ts01 = xf->ts[0][1], ts10 = xf->ts[1][0], ts11 = xf->ts[1][1];
    FxI32 wnear = 1, wfar = 0x7FFFFFFF, wmin = 0, zmin, zmax;
    FxI32 tmu0 = xf->tmu[0], tmu1 = xf->tmu[1];
    int zplanes = 0, zneg = 0, generic = 0;
    FxU32 all = 0;
    XfBits b;
    int i;

    if (xlo > xhi) {
        float t = xlo;
        xlo = xhi;
        xhi = t;
    }
    if (ylo > yhi) {
        float t = ylo;
        ylo = yhi;
        yhi = t;
    }
    if (kind == MGL_XF_PERSP) {
        b.f = xf->wnear;
        wnear = b.i > 0 ? b.i : 1;          /* a near plane at or behind the eye: w' > 0 */
        if (xf->farclip) {
            b.f = xf->wfar;
            wfar = b.i;
        }
    } else {
        b.f = xf->za;
        if (b.u & 0x7FFFFFFFu) {            /* A != 0: the depth range has two ends */
            zplanes = xf->farclip ? 2 : 1;
            zneg = b.i < 0;                 /* a reversed range (gl_ztrick's odd frames) */
            nz = xf->zb - xf->za;           /* B - A: 65535 x the near end of glDepthRange */
            fz = xf->za + xf->zb;           /* A + B: 65535 x the far end */
        }
        if (kind != MGL_XF_ORTHO) {
            generic = 1;
            b.f = XF_WMIN;
            wmin = b.i;
        }
    }
    b.f = XF_ZMIN;
    zmin = b.i;
    b.f = XF_ZMAX;
    zmax = b.i;
    if (tmu0 < 0 || tmu0 >= MGL_GR_TMUS)
        tmu0 = -1;
    if (tmu1 < 0 || tmu1 >= MGL_GR_TMUS || tmu1 == tmu0)
        tmu1 = -1;

    for (i = 0; i < n; i++) {
        const MglSlot *p = &in[i];
        MglWin *o = &out[i];
        const float x = p->x, y = p->y, z = p->z;
        float cx, cy, cz, cw, oow, ooz;
        FxU32 oc;

        cx = m[0] * x + m[4] * y + m[8] * z + m[12];
        cy = m[1] * x + m[5] * y + m[9] * z + m[13];
        cz = m[2] * x + m[6] * y + m[10] * z + m[14];
        if (kind == MGL_XF_ORTHO)
            cw = 1.0f;
        else
            cw = m[3] * x + m[7] * y + m[11] * z + m[15];
        o->cx = cx;
        o->cy = cy;
        o->cz = cz;
        o->cw = cw;
        o->slot = i;

        b.f = cx - xlo * cw;
        oc = b.u >> 31;
        b.f = xhi * cw - cx;
        oc |= (b.u >> 31) << 1;
        b.f = cy - ylo * cw;
        oc |= (b.u >> 31) << 2;
        b.f = yhi * cw - cy;
        oc |= (b.u >> 31) << 3;
        if (kind == MGL_XF_PERSP) {
            b.f = cw;
            if (b.i < wnear)
                oc |= MGL_OUT_NEAR;
            if (b.i > wfar)
                oc |= MGL_OUT_FAR;
        } else {
            if (zplanes) {
                b.f = zneg ? nz * cw - cz : cz - nz * cw;
                oc |= (b.u >> 31) << 4;     /* MGL_OUT_NEAR */
                if (zplanes == 2) {
                    b.f = zneg ? cz - fz * cw : fz * cw - cz;
                    oc |= (b.u >> 31) << 5; /* MGL_OUT_FAR */
                }
            }
            if (generic) {
                b.f = cw;
                if (b.i < wmin)
                    oc |= MGL_OUT_NEAR;
            }
        }
        o->out = oc;
        all |= oc;
        if (oc)
            continue;

        /* inside every plane: the divide, then the GrVertex. The divide is issued first and
           the integer word copies come before anything reads oow: the P5 runs integer
           instructions while FDIV is in flight (19 clocks at PC24) and stalls the next x87
           instruction until it ends, so the copies cost nothing there. The arithmetic is the
           same one divide and the same products (plan section 3.4) */
        oow = kind == MGL_XF_ORTHO ? 1.0f : 1.0f / cw;
        ((XfWord *)&o->v.r)[0] = ((const XfWord *)&p->r)[0];
        ((XfWord *)&o->v.g)[0] = ((const XfWord *)&p->g)[0];
        ((XfWord *)&o->v.b)[0] = ((const XfWord *)&p->b)[0];
        ((XfWord *)&o->v.a)[0] = ((const XfWord *)&p->a)[0];
        ((XfWord *)&o->v.z)[0] = 0;
        if (kind == MGL_XF_ORTHO) {
            o->v.x = cx;
            o->v.y = cy;
            ooz = cz;
        } else {
            o->v.x = cx * oow;
            o->v.y = cy * oow;
            ooz = cz * oow;
        }
        b.f = ooz;
        if (b.i < zmin)
            b.i = zmin;
        else if (b.i > zmax)
            b.i = zmax;
        ((XfWord *)&o->v.ooz)[0] = b.u;
        o->v.oow = oow;
        if (tmu0 >= 0) {
            GrTmuVertex *t = &o->v.tmuvtx[tmu0];
            t->sow = (p->s0 * ts00) * oow;
            t->tow = (p->t0 * ts01) * oow;
            t->oow = oow;
        }
        if (tmu1 >= 0) {
            GrTmuVertex *t = &o->v.tmuvtx[tmu1];
            t->sow = (p->s1 * ts10) * oow;
            t->tow = (p->t1 * ts11) * oow;
            t->oow = oow;
        }
    }
    return all;
}
