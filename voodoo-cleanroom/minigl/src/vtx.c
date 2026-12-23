/* SPDX-License-Identifier: MIT */
/*
 * vtx.c - immediate mode: glBegin/glEnd, the vertex, colour and texture-coordinate calls,
 * and mgl_flush, which sends a batch of vertex slots to Glide (plan sections 3.2, 3.3 and
 * 4.7; the mgl_flush contract of section 9.1). WP5. Part of mglx (voodoo-cleanroom/minigl),
 * MIT licence: see ../README.md.
 *
 * glBegin applies the state first: mgl_fold when the transform is dirty, then mgl_validate.
 * The vertex calls fill the 48-byte slots of c->vx.slot; the 64th fills the buffer and
 * flushes it with last == 0, and glEnd flushes the rest with last == 1.
 *
 * mgl_flush(c, prim, s, n, last):
 *   - runs at PC24 with round-to-nearest (plan section 3.3): it saves the caller's x87
 *     control word, loads PC24 only when the caller's precision or rounding differs, and
 *     puts the caller's word back on the way out. Quake II calls at PC24 already, so there
 *     it loads nothing (whether 3dfx's MiniGL loads a word of its own: until observed: Q7);
 *   - sends whole primitives only: the vertex count rounded down to whole primitives
 *     (triangles 3, quads 4, lines 2, a quad strip an even count of at least 4, a strip, fan
 *     or polygon 3 or more, a line strip 2 or more);
 *   - step C first: mgl_emit_pkt gets the batch when c->em.tp is set (polygon modes only;
 *     never in a step A build). Whatever it did not send is transformed (mgl_xform into
 *     c->vx.win) and drawn by steps A/B (mgl_emit_api). mgl.h's contract names the transform
 *     first; step C reads the slots and transforms them itself, so a batch step C takes
 *     whole is never transformed twice. When step C stops early, the rest resumes at a
 *     primitive boundary: triangles and quads at the first one it did not finish (one log
 *     line when that one was begun), a strip or quad strip at the triangle after the last
 *     drawn one, with its parity, a fan or polygon from vertex 0 and the vertex before the
 *     first undrawn one;
 *   - with last == 0, carries over what the next batch needs into c->vx.slot[0..]: the
 *     leftover vertices of an unfinished triangle, quad or line; a quad strip's last two
 *     vertices of its last whole quad and what follows them; a strip's last two vertices,
 *     with the parity of the triangle they start (c->vx.odd); a fan's or polygon's vertex 0
 *     and last vertex; a line strip's or loop's last vertex;
 *   - draws nothing while an LFB lock is held or no Glide window is open (one log line),
 *     but still carries over, so the primitive goes on correctly after it.
 * GL_LINE_LOOP: a loop that fits one batch goes to mgl_emit_api whole. A loop split over
 * batches goes as a line strip, and its closing line (the last vertex to the first, which
 * is the provoking vertex) is drawn at glEnd from the first vertex kept here.
 * Flat shading is the emitters': the carry keeps every vertex where GL's numbering puts it,
 * so each primitive's provoking vertex is the same one after a split.
 *
 * Colour (until observed: Q11). glColor*f clamps each component to [0, 1] by the float's
 * bits (a set sign bit gives 0, anything above 1.0's bits gives 1, so NaN is 0 or 1 by its
 * sign) and stores 255 x c. For c = k / 255 that is exactly k at every x87 precision: the
 * product of a 24-bit and an 8-bit mantissa is exact in 32 bits, so the store to float is
 * its only rounding. The scale runs at the caller's control word (mgl.h: MglSlot colours are
 * already scaled), so it is k when the caller rounds to nearest, down or toward zero, and
 * may be the float above k when it rounds up (fl(k / 255) lies above k / 255 for every
 * 0 < k < 255); tests/python/test_minigl_x87_xform.py measures both.
 * glColor4ubv stores k from a table (no int-to-float conversion).
 * glColor3* sets alpha to 255.
 * Texture coordinates: glTexCoord2f writes unit 0 (GL_SGIS_multitexture's default
 * coordinate set; mglx has no glSelectTextureCoordSetSGIS), glMTexCoord2f[v]SGIS the unit
 * its target names. glSelectTextureSGIS selects the unit the texture calls apply to.
 *
 * Culling: c->em.cull says who culls in steps B and C. vtx.c sets it, because state.c
 * reads it in mgl_validate at glBegin: MGLX_CULL's value, else MGL_CULL_SW (the emitters'
 * default until observed: Q3, Q21: the chip's cull sign in fan mode is not known, and sw
 * culls with Glide's own arithmetic, so step B draws the pixels step A draws). A step A
 * build (-DMGL_STEP_A=1, which emit_api.c reads too) always uses MGL_CULL_HW: grCullMode
 * and Glide's software cull in grDrawTriangle, as 3dfx's stream does (plan section 4.7).
 *
 * Nothing here converts a float to an integer: vertex coordinates and texture coordinates
 * are copied as 32-bit words (vtx_word), so no x87 instruction touches them before the
 * transform and every bit pattern arrives as it was given, a signalling NaN included.
 */
#include "mgl.h"

#ifndef MGL_STEP_A
#define MGL_STEP_A 0
#endif

typedef union VtxBits {
    float f;
    FxU32 u;
    FxI32 i;
} VtxBits;

typedef FxU32 __attribute__((__may_alias__)) VtxWord;

/* the 32-bit word at p, read as an integer. The empty asm hides where p points, so GCC cannot
 * turn a copy of a float argument into fld/fstp (which it otherwise does at -O2: an fld quiets
 * a signalling NaN, and on the P5 an x87 load and store do not pair as two movs do). */
static inline FxU32 vtx_word(const void *p)
{
    const VtxWord *w = (const VtxWord *)p;
    __asm__("" : "+r"(w));
    return w[0];
}

/* glColor4ubv: byte k is the float k, which is 255 x (k / 255) exactly */
#define VTX_U1(k)  ((float)(k))
#define VTX_U4(k)  VTX_U1(k), VTX_U1((k) + 1), VTX_U1((k) + 2), VTX_U1((k) + 3)
#define VTX_U16(k) VTX_U4(k), VTX_U4((k) + 4), VTX_U4((k) + 8), VTX_U4((k) + 12)
#define VTX_U64(k) VTX_U16(k), VTX_U16((k) + 16), VTX_U16((k) + 32), VTX_U16((k) + 48)
static const float vtx_ub[256] = { VTX_U64(0), VTX_U64(64), VTX_U64(128), VTX_U64(192) };

static MglSlot vtx_loop0;       /* a GL_LINE_LOOP split over batches: its first vertex */
static int     vtx_loop_split;  /* the loop being drawn has been split (a last == 0 flush) */
static MglSlot vtx_close[2];    /* that loop's closing line */
static int     vtx_said_begin, vtx_said_drop, vtx_said_pkt, vtx_said_big;

/* ---- the current vertex state ---------------------------------------------------------- */

/* clamp to [0, 1] by the bits, then x 255 (see the top of this file; until observed: Q11) */
static inline float vtx_c255(float f)
{
    VtxBits b;
    b.f = f;
    if (b.i <= 0)               /* negative, -0, +0 or a negative NaN */
        return 0.0f;
    if (b.i > 0x3F800000)       /* above 1, +inf or a positive NaN */
        return 255.0f;
    return f * 255.0f;
}

static void vtx_rgba(MglCtx *c, float r, float g, float b, float a)
{
    c->vx.cur.r = vtx_c255(r);
    c->vx.cur.g = vtx_c255(g);
    c->vx.cur.b = vtx_c255(b);
    c->vx.cur.a = vtx_c255(a);
}

static void vtx_rgb(MglCtx *c, float r, float g, float b)
{
    c->vx.cur.r = vtx_c255(r);
    c->vx.cur.g = vtx_c255(g);
    c->vx.cur.b = vtx_c255(b);
    c->vx.cur.a = 255.0f;
}

void MGLAPI glColor3f(GLfloat red, GLfloat green, GLfloat blue)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glColor3f");
        return;
    }
    vtx_rgb(c, red, green, blue);
}

void MGLAPI glColor3fv(const GLfloat *v)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glColor3fv");
        return;
    }
    vtx_rgb(c, v[0], v[1], v[2]);
}

void MGLAPI glColor4f(GLfloat red, GLfloat green, GLfloat blue, GLfloat alpha)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glColor4f");
        return;
    }
    vtx_rgba(c, red, green, blue, alpha);
}

void MGLAPI glColor4fv(const GLfloat *v)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glColor4fv");
        return;
    }
    vtx_rgba(c, v[0], v[1], v[2], v[3]);
}

void MGLAPI glColor4ubv(const GLubyte *v)
{
    MglCtx *c = mgl_cur;
    VtxWord *d;
    if (!c) {
        mgl_nocontext("glColor4ubv");
        return;
    }
    d = (VtxWord *)&c->vx.cur.r;
    d[0] = ((const VtxWord *)&vtx_ub[v[0]])[0];
    d[1] = ((const VtxWord *)&vtx_ub[v[1]])[0];
    d[2] = ((const VtxWord *)&vtx_ub[v[2]])[0];
    d[3] = ((const VtxWord *)&vtx_ub[v[3]])[0];
}

void MGLAPI glTexCoord2f(GLfloat s, GLfloat t)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glTexCoord2f");
        return;
    }
    ((VtxWord *)&c->vx.cur.s0)[0] = vtx_word(&s);
    ((VtxWord *)&c->vx.cur.t0)[0] = vtx_word(&t);
}

/* the s, t pair of the unit a GL_SGIS_multitexture target names; NULL for another value */
static float *vtx_unit_st(MglCtx *c, GLenum target)
{
    if (target == GL_TEXTURE0_SGIS)
        return &c->vx.cur.s0;
    if (target == GL_TEXTURE1_SGIS)
        return &c->vx.cur.s1;
    return 0;
}

void MGLAPI glMTexCoord2fSGIS(GLenum target, GLfloat s, GLfloat t)
{
    MglCtx *c = mgl_cur;
    float *st;
    if (!c) {
        mgl_nocontext("glMTexCoord2fSGIS");
        return;
    }
    st = vtx_unit_st(c, target);
    if (!st) {
        mgl_unsupported("glMTexCoord2fSGIS target", target);
        return;
    }
    ((VtxWord *)st)[0] = vtx_word(&s);
    ((VtxWord *)st)[1] = vtx_word(&t);
}

void MGLAPI glMTexCoord2fvSGIS(GLenum target, const GLfloat *v)
{
    MglCtx *c = mgl_cur;
    float *st;
    if (!c) {
        mgl_nocontext("glMTexCoord2fvSGIS");
        return;
    }
    st = vtx_unit_st(c, target);
    if (!st) {
        mgl_unsupported("glMTexCoord2fvSGIS target", target);
        return;
    }
    ((VtxWord *)st)[0] = vtx_word(&v[0]);
    ((VtxWord *)st)[1] = vtx_word(&v[1]);
}

void MGLAPI glSelectTextureSGIS(GLenum target)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glSelectTextureSGIS");
        return;
    }
    if (target == GL_TEXTURE0_SGIS)
        c->unit = 0;
    else if (target == GL_TEXTURE1_SGIS)
        c->unit = 1;
    else
        mgl_unsupported("glSelectTextureSGIS", target);
}

/* ---- vertices --------------------------------------------------------------------------- */

/* the next slot: the current colour and texture coordinates, then the position's words */
static inline void vtx_put(MglCtx *c, FxU32 x, FxU32 y, FxU32 z)
{
    MglSlot *p = &c->vx.slot[c->vx.n];
    const VtxWord *f = (const VtxWord *)&c->vx.cur.s0;
    VtxWord *d = (VtxWord *)&p->x;
    d[0] = x;
    d[1] = y;
    d[2] = z;
    d[3] = f[0];                /* s0 */
    d[4] = f[1];                /* t0 */
    d[5] = f[2];                /* s1 */
    d[6] = f[3];                /* t1 */
    d[7] = f[4];                /* r */
    d[8] = f[5];                /* g */
    d[9] = f[6];                /* b */
    d[10] = f[7];               /* a */
    mgl_stats.vertices++;
    if (++c->vx.n == MGL_VTX_SLOTS)
        mgl_flush(c, c->vx.prim, c->vx.slot, MGL_VTX_SLOTS, 0);
}

/* 1 when a vertex call may fill a slot: a context, inside glBegin/glEnd (GL leaves a vertex
 * outside them undefined: logged once and ignored) */
static int vtx_inside(MglCtx *c, const char *name, const char *outside)
{
    if (!c) {
        mgl_nocontext(name);
        return 0;
    }
    if (c->vx.prim == MGL_PRIM_NONE) {
        mgl_unsupported(outside, 0);
        return 0;
    }
    return 1;
}

void MGLAPI glVertex2f(GLfloat x, GLfloat y)
{
    MglCtx *c = mgl_cur;
    if (!vtx_inside(c, "glVertex2f", "glVertex2f outside glBegin/glEnd"))
        return;
    vtx_put(c, vtx_word(&x), vtx_word(&y), 0);
}

void MGLAPI glVertex3f(GLfloat x, GLfloat y, GLfloat z)
{
    MglCtx *c = mgl_cur;
    if (!vtx_inside(c, "glVertex3f", "glVertex3f outside glBegin/glEnd"))
        return;
    vtx_put(c, vtx_word(&x), vtx_word(&y), vtx_word(&z));
}

void MGLAPI glVertex3fv(const GLfloat *v)
{
    MglCtx *c = mgl_cur;
    if (!vtx_inside(c, "glVertex3fv", "glVertex3fv outside glBegin/glEnd"))
        return;
    vtx_put(c, vtx_word(&v[0]), vtx_word(&v[1]), vtx_word(&v[2]));
}

/* ---- glBegin / glEnd -------------------------------------------------------------------- */

/* who culls in steps B and C (see the top of this file) */
static void vtx_cull_mode(MglCtx *c)
{
    int want;
    if (MGL_STEP_A)
        want = MGL_CULL_HW;     /* step A: grCullMode and Glide's software cull (Q3) */
    else if (mgl_sw.cull == MGL_CULL_SW || mgl_sw.cull == MGL_CULL_HW)
        want = mgl_sw.cull;
    else
        want = MGL_CULL_SW;     /* until observed: Q3, Q21 */
    if (c->em.cull != want) {
        c->em.cull = want;
        c->dirty |= MGL_DIRTY_CULL;
    }
}

void mgl_vtx_init(MglCtx *c)
{
    MglVtx *v = &c->vx;
    v->cur.x = 0.0f;
    v->cur.y = 0.0f;
    v->cur.z = 0.0f;
    v->cur.s0 = 0.0f;
    v->cur.t0 = 0.0f;
    v->cur.s1 = 0.0f;
    v->cur.t1 = 0.0f;
    v->cur.r = 255.0f;
    v->cur.g = 255.0f;
    v->cur.b = 255.0f;
    v->cur.a = 255.0f;
    v->cur.pad = 0.0f;
    v->n = 0;
    v->prim = MGL_PRIM_NONE;
    v->odd = 0;
    v->batch = v->slot;
    vtx_loop_split = 0;
    vtx_cull_mode(c);
}

void MGLAPI glBegin(GLenum mode)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glBegin");
        return;
    }
    if (c->vx.prim != MGL_PRIM_NONE) {
        mgl_unsupported("glBegin inside glBegin/glEnd", mode);
        return;
    }
    if (mode > GL_POLYGON) {
        mgl_unsupported("glBegin", mode);
        return;
    }
    mgl_stats.begins++;
    if (c->em.cull != MGL_CULL_SW && c->em.cull != MGL_CULL_HW)
        vtx_cull_mode(c);
    if (c->wg.open && !c->fb.lfb_locked) {
        if (c->dirty & MGL_DIRTY_XF)
            mgl_fold(c);
        mgl_validate(c);
    }
    c->vx.prim = (int)mode;
    c->vx.n = 0;
    c->vx.odd = 0;
    vtx_loop_split = 0;
    if (!vtx_said_begin) {
        vtx_said_begin = 1;
        mgl_log("vtx: step %s, MGLX_CULL %s%s, far plane %s, step C %s",
                MGL_STEP_A ? "A (grDrawTriangle only)" : "B (polygon lists)",
                c->em.cull == MGL_CULL_HW ? "hw" : "sw",
                MGL_STEP_A && mgl_sw.cull == MGL_CULL_SW ? " (sw ignored by step A)" : "",
                c->xf.farclip ? "clipped" : "not clipped",
                MGL_STEP_A ? "off (step A)" : c->em.tp ? "attached" : "not attached");
    }
}

void MGLAPI glEnd(void)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glEnd");
        return;
    }
    if (c->vx.prim == MGL_PRIM_NONE) {
        mgl_unsupported("glEnd without glBegin", 0);
        return;
    }
    mgl_flush(c, c->vx.prim, c->vx.slot, c->vx.n, 1);
    c->vx.prim = MGL_PRIM_NONE;
    c->vx.n = 0;
    c->vx.odd = 0;
}

/* ---- mgl_flush --------------------------------------------------------------------------- */

/* the vertices of n that make whole primitives of prim */
static int vtx_whole(int prim, int n)
{
    switch (prim) {
    case GL_POINTS:
        return n;
    case GL_LINES:
        return n & ~1;
    case GL_LINE_STRIP:
    case GL_LINE_LOOP:
        return n >= 2 ? n : 0;
    case GL_TRIANGLES:
        return n - n % 3;
    case GL_QUADS:
        return n & ~3;
    case GL_QUAD_STRIP:
        return n >= 4 ? n & ~1 : 0;
    default:                    /* GL_TRIANGLE_STRIP, GL_TRIANGLE_FAN, GL_POLYGON */
        return n >= 3 ? n : 0;
    }
}

/* where steps A/B resume after step C sent k of m vertices (0 < k < m) */
static int vtx_resume(int prim, int k)
{
    int r;
    switch (prim) {
    case GL_TRIANGLES:
        r = k - k % 3;
        break;
    case GL_QUADS:
        r = k & ~3;
        break;
    case GL_TRIANGLE_STRIP:
    case GL_QUAD_STRIP:
        return k >= 3 ? k - 2 : 0;      /* the triangle after the last one drawn */
    default:                            /* a fan or polygon: vertex 0, then k - 1 on */
        return k >= 3 ? k - 1 : 0;
    }
    if (r != k && !vtx_said_pkt) {
        vtx_said_pkt = 1;
        mgl_log("!!! vtx: step C stopped inside a primitive (%d vertices sent); it is sent "
                "again whole through step B", k);
    }
    return r;
}

/* step C, then steps A/B for what it did not send: m whole-primitive vertices of s */
static void vtx_send(MglCtx *c, int prim, const MglSlot *s, int m)
{
    const int odd = c->vx.odd & 1;
    int k = 0, r, i;

    c->vx.batch = s;
    if (!MGL_STEP_A && c->em.tp && prim >= GL_TRIANGLES) {
        k = mgl_emit_pkt(c, prim, s, m);
        if (k >= m) {
            if (k > m && !vtx_said_pkt) {
                vtx_said_pkt = 1;
                mgl_log("!!! vtx: step C reported %d vertices sent of %d", k, m);
            }
            return;
        }
    }
    r = k > 0 ? vtx_resume(prim, k) : 0;
    if (r == 0) {
        mgl_xform(&c->xf, s, m, c->vx.win);
        mgl_emit_api(c, prim, c->vx.win, m);
        return;
    }
    if (prim == GL_TRIANGLE_FAN || prim == GL_POLYGON) {
        int cnt = m - r;
        mgl_xform(&c->xf, s, 1, c->vx.win);
        mgl_xform(&c->xf, s + r, cnt, c->vx.win + 1);
        for (i = 1; i <= cnt; i++)
            c->vx.win[i].slot += r;
        mgl_emit_api(c, prim, c->vx.win, cnt + 1);
        return;
    }
    c->vx.batch = s + r;
    c->vx.odd = odd ^ (r & 1);
    mgl_xform(&c->xf, s + r, m - r, c->vx.win);
    mgl_emit_api(c, prim, c->vx.win, m - r);
    c->vx.odd = odd;
    c->vx.batch = s;
}

/* last == 0: what the next batch needs, into c->vx.slot[0..] (see the top of this file) */
static void vtx_carry(MglCtx *c, int prim, const MglSlot *s, int n, int m)
{
    MglSlot *d = c->vx.slot;
    int odd = c->vx.odd & 1;
    int from, cnt, i;

    switch (prim) {
    case GL_POINTS:
        from = n;
        break;
    case GL_LINES:
    case GL_TRIANGLES:
    case GL_QUADS:
        from = m;
        break;
    case GL_LINE_STRIP:
    case GL_LINE_LOOP:
        from = n >= 1 ? n - 1 : 0;
        break;
    case GL_QUAD_STRIP:
        from = m >= 2 ? m - 2 : 0;
        break;
    case GL_TRIANGLE_STRIP:
        from = n >= 2 ? n - 2 : 0;
        odd ^= from & 1;
        break;
    default:                    /* GL_TRIANGLE_FAN, GL_POLYGON */
        if (n >= 3) {
            if (d != s)
                d[0] = s[0];
            d[1] = s[n - 1];
            c->vx.n = 2;
            c->vx.odd = odd;
            return;
        }
        from = 0;
        break;
    }
    cnt = n - from;
    for (i = 0; i < cnt; i++) {
        if (&d[i] != &s[from + i])
            d[i] = s[from + i];
    }
    c->vx.n = cnt;
    c->vx.odd = odd;
}

static __attribute__((__noinline__)) void vtx_flush(MglCtx *c, int prim, const MglSlot *s,
                                                   int n, int last)
{
    int send = prim, closing = 0, m;

    mgl_stats.flushes++;
    if (n < 0)
        n = 0;
    if (n > MGL_VTX_SLOTS) {
        if (!vtx_said_big) {
            vtx_said_big = 1;
            mgl_log("!!! mgl_flush: %d vertices in one batch; only %d are drawn", n,
                    MGL_VTX_SLOTS);
        }
        n = MGL_VTX_SLOTS;
    }
    if (prim < GL_POINTS || prim > GL_POLYGON) {
        mgl_unsupported("mgl_flush mode", (FxU32)prim);
        c->vx.n = 0;
        return;
    }
    if (prim == GL_LINE_LOOP) {
        if (!last && !vtx_loop_split && n > 0) {
            vtx_loop0 = s[0];
            vtx_loop_split = 1;
        }
        if (vtx_loop_split) {
            send = GL_LINE_STRIP;
            closing = last && n > 0;
        }
    }
    m = vtx_whole(send, n);
    if (m > 0 || closing) {
        if (c->fb.lfb_locked || !c->wg.open) {
            if (!vtx_said_drop) {
                vtx_said_drop = 1;
                mgl_unsupported(c->fb.lfb_locked ? "a draw while the LFB is locked (not drawn)"
                                                 : "a draw with no Glide window (not drawn)",
                                (FxU32)prim);
            }
        } else {
            if (m > 0)
                vtx_send(c, send, s, m);
            if (closing) {
                vtx_close[0] = s[n - 1];
                vtx_close[1] = vtx_loop0;
                vtx_send(c, GL_LINES, vtx_close, 2);
            }
        }
    }
    if (last) {
        c->vx.n = 0;
        c->vx.odd = 0;
        if (prim == GL_LINE_LOOP)
            vtx_loop_split = 0;
        return;
    }
    vtx_carry(c, prim, s, n, m);
}

#if defined(__i386__)
static inline FxU16 vtx_getcw(void)
{
    FxU16 cw;
    __asm__ __volatile__("fnstcw %0" : "=m"(cw));
    return cw;
}

static inline void vtx_setcw(FxU16 cw)
{
    __asm__ __volatile__("fldcw %0" : : "m"(cw));
}
#endif

/* Never inlined: inlined into glVertex* and glEnd, GCC put the two loads after the caller's
 * ret and jumped back to its epilogue, and audit.py reads a backward jump's span as a loop.
 * Out of line, the control word is touched in this one function, in straight-line code;
 * the call costs nothing next to a batch. */
__attribute__((__noinline__))
void mgl_flush(MglCtx *c, int prim, const MglSlot *s, int n, int last)
{
#if defined(__i386__)
    /* PC24 (bits 8-9 = 0), round to nearest (bits 10-11 = 0) and every x87 exception masked
     * (bits 0-5 = 1): one save, at most two loads, no loop in this function (audit.py). The
     * masks are part of the word since the WP8 review (2026-12-23): the step C packet bodies
     * (emit_pkt.c's contract) compute 1/w before the vertex's outcode and W tests, where
     * xform.c divides only once they pass, so a caller with ZE or IE unmasked took #Z/#I in
     * emit_x87.S on a vertex at w = 0 that the C path never divides. Masked, the quotient is
     * the infinity or NaN the tests then reject; the caller's own word comes back after. */
    const FxU16 cw = vtx_getcw();
    const FxU16 want = (FxU16)((cw & ~0x0F00u) | 0x003Fu);
    if (cw != want)
        vtx_setcw(want);
    vtx_flush(c, prim, s, n, last);
    if (cw != want)
        vtx_setcw(cw);
#else
    vtx_flush(c, prim, s, n, last);
#endif
}
