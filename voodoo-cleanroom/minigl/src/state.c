/* SPDX-License-Identifier: MIT */
/*
 * state.c - GL 1.1's fixed-function state and the Glide state cache (plan sections 4.6 and
 * 4.10). WP4. Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * The GL entry points only record what the game asks for in c->gl and set c->dirty;
 * mgl_validate, at every glBegin, turns the dirty state into Glide calls. Every Glide call
 * that sets state goes through the cache c->gr, which holds what mglx has sent, so nothing
 * is sent twice, and which also models the fbzMode bits each call leaves (MGL_FBZ_*), so
 * that glClear (lfb.c) can change the masks and the depth mode and put back exactly what
 * GL's state asks for (mgl_gr_restore).
 *
 * What Glide 2 does to fbzMode, as mglx models it (behaviour read from our Glide fork):
 *   grDepthBufferMode   clears DEPTH_EN, WBUFFER, ZBIAS and ZCMP_ZACOLOR, then sets
 *                       DEPTH_EN | ZBIAS (Z buffer), DEPTH_EN | WBUFFER | ZBIAS (W buffer),
 *                       DEPTH_EN | ZCMP_ZACOLOR or DEPTH_EN | WBUFFER | ZCMP_ZACOLOR (the
 *                       compare-to-bias modes), or nothing (disabled)
 *   grDepthMask         AUX_WMASK on or off
 *   grDepthBufferFunction  the 3-bit ZFUNC field = the GR_CMP_* value
 *   grColorMask(rgb, a) RGB_WMASK = rgb; and, only while DEPTH_EN is clear on a board opened
 *                       with other than 3 colour buffers, ALPHA_PLANES and AUX_WMASK both
 *                       follow a - the side effect that can switch depth writes off
 *   grRenderBuffer      the DRAWBUF field: front for GR_BUFFER_FRONTBUFFER, else back
 *   grClipWindow, grCullMode, the blend, alpha-test and combine calls: no fbzMode bit
 * and what grSstWinOpen leaves: RECTCLIP | DRAWBUF_BACK | RGB_WMASK | ZFUNC LESS | DITHER |
 * DITHER2X2 (plus YORIGIN for GR_ORIGIN_LOWER_LEFT); depth disabled, depth mask off, colour
 * mask (on, off); blend ONE, ZERO, ONE, ZERO; alpha test ALWAYS against 0; constant colour
 * 0xffffffff; clip window = the whole window; culling disabled; colour combine (SCALE_OTHER,
 * ONE, ITERATED, ITERATED); alpha combine (SCALE_OTHER, ONE, NONE, CONSTANT); every TMU's
 * combine (ZERO, NONE, ZERO, NONE, off, off).
 *
 * A state call between glBegin and glEnd is not refused: what 3dfx does there is unmeasured
 * (plan section 7.1, M3), and Hexen II sets GL_CLAMP in that place.
 */
#include "mgl.h"

/* Glide drops TMU1's s and t from the vertex when both TMUs take s and t, unless the hint
 * says they differ; mglx gives each unit its own coordinates, so it says so once per
 * context before its first combine (until observed: Q6). combine.c computes the vertex
 * parameters under the same hint; test_minigl_combine.c holds the two together. */
#define STATE_STW_HINT GR_STWHINT_ST_DIFF_TMU1

/* owner-only state, reset by mgl_gr_reset (each context starts it fresh) */
static int           st_hint_sent;      /* grHints(GR_HINT_STWHINT) sent on this context */
static int           st_combine_valid;  /* st_combine_in / _out hold the last combine */
static MglCombineIn  st_combine_in;
static MglCombineOut st_combine_out;
static FxU32         st_sends;          /* Glide state calls sent: mgl_stats.validates */

static MglCtx *st_ctx(const char *name)
{
    MglCtx *c = mgl_cur;
    if (c && c->magic == MGL_CTX_MAGIC)
        return c;
    mgl_nocontext(name);
    return 0;
}

static int st_is_compare(GLenum func)
{
    return func >= GL_NEVER && func <= GL_ALWAYS;
}

/* ---- the Glide state cache: the setters send only a change and keep c->gr.fbz true ---- */

void mgl_gr_depth_mode(MglCtx *c, FxI32 mode)
{
    MglGrCache *g = &c->gr;
    FxU32 f;
    if (mode == g->depth_mode)
        return;
    grDepthBufferMode(mode);
    st_sends++;
    g->depth_mode = mode;
    f = g->fbz & ~(MGL_FBZ_DEPTH_EN | MGL_FBZ_WBUFFER | MGL_FBZ_ZBIAS | MGL_FBZ_ZCMP_ZACOLOR);
    switch (mode) {
    case GR_DEPTHBUFFER_ZBUFFER:
        f |= MGL_FBZ_DEPTH_EN | MGL_FBZ_ZBIAS;
        break;
    case GR_DEPTHBUFFER_WBUFFER:
        f |= MGL_FBZ_DEPTH_EN | MGL_FBZ_WBUFFER | MGL_FBZ_ZBIAS;
        break;
    case GR_DEPTHBUFFER_ZBUFFER_COMPARE_TO_BIAS:
        f |= MGL_FBZ_DEPTH_EN | MGL_FBZ_ZCMP_ZACOLOR;
        break;
    case GR_DEPTHBUFFER_WBUFFER_COMPARE_TO_BIAS:
        f |= MGL_FBZ_DEPTH_EN | MGL_FBZ_WBUFFER | MGL_FBZ_ZCMP_ZACOLOR;
        break;
    default:
        break;
    }
    g->fbz = f;
}

/* c->gr.depth_mask follows the AUX_WMASK bit, which grColorMask can move as well, so a
 * cached "on" never hides a depth mask the hardware has turned off */
void mgl_gr_depth_mask(MglCtx *c, FxBool enable)
{
    MglGrCache *g = &c->gr;
    enable = enable ? FXTRUE : FXFALSE;
    if (enable == g->depth_mask)
        return;
    grDepthMask(enable);
    st_sends++;
    g->depth_mask = enable;
    if (enable)
        g->fbz |= MGL_FBZ_AUX_WMASK;
    else
        g->fbz &= ~MGL_FBZ_AUX_WMASK;
}

void mgl_gr_color_mask(MglCtx *c, FxBool rgb, FxBool alpha)
{
    MglGrCache *g = &c->gr;
    rgb = rgb ? FXTRUE : FXFALSE;
    alpha = alpha ? FXTRUE : FXFALSE;
    if (rgb == g->rgb_mask && alpha == g->alpha_mask)
        return;
    grColorMask(rgb, alpha);
    st_sends++;
    g->rgb_mask = rgb;
    g->alpha_mask = alpha;
    if (rgb)
        g->fbz |= MGL_FBZ_RGB_WMASK;
    else
        g->fbz &= ~MGL_FBZ_RGB_WMASK;
    if (!(g->fbz & MGL_FBZ_DEPTH_EN) && c->wg.color_buffers != 3) {
        if (alpha)
            g->fbz |= MGL_FBZ_ALPHA_PLANES | MGL_FBZ_AUX_WMASK;
        else
            g->fbz &= ~(MGL_FBZ_ALPHA_PLANES | MGL_FBZ_AUX_WMASK);
        g->depth_mask = alpha;
    }
}

void mgl_gr_clip(MglCtx *c, FxU32 minx, FxU32 miny, FxU32 maxx, FxU32 maxy)
{
    MglGrCache *g = &c->gr;
    if (g->clip[0] == minx && g->clip[1] == miny && g->clip[2] == maxx && g->clip[3] == maxy)
        return;
    grClipWindow(minx, miny, maxx, maxy);
    st_sends++;
    g->clip[0] = minx;
    g->clip[1] = miny;
    g->clip[2] = maxx;
    g->clip[3] = maxy;
}

void mgl_gr_render_buffer(MglCtx *c, FxI32 buffer)
{
    MglGrCache *g = &c->gr;
    if (buffer == g->render_buffer)
        return;
    grRenderBuffer(buffer);
    st_sends++;
    g->render_buffer = buffer;
    g->fbz = (g->fbz & ~MGL_FBZ_DRAWBUF_MASK) |
             (buffer == GR_BUFFER_FRONTBUFFER ? MGL_FBZ_DRAWBUF_FRONT : MGL_FBZ_DRAWBUF_BACK);
}

static void st_depth_func(MglCtx *c, FxI32 func)
{
    MglGrCache *g = &c->gr;
    if (func == g->depth_func)
        return;
    grDepthBufferFunction(func);
    st_sends++;
    g->depth_func = func;
    g->fbz = (g->fbz & ~MGL_FBZ_ZFUNC_MASK) | (((FxU32)func << MGL_FBZ_ZFUNC_SHIFT) &
                                               MGL_FBZ_ZFUNC_MASK);
}

void mgl_gr_reset(MglCtx *c)
{
    MglGrCache *g = &c->gr;
    int t;
    memset(g, 0, sizeof *g);
    g->fbz = MGL_FBZ_RECTCLIP | MGL_FBZ_DRAWBUF_BACK | MGL_FBZ_RGB_WMASK |
             ((FxU32)GR_CMP_LESS << MGL_FBZ_ZFUNC_SHIFT) | MGL_FBZ_DITHER | MGL_FBZ_DITHER2X2;
    if (c->wg.origin == GR_ORIGIN_LOWER_LEFT)
        g->fbz |= MGL_FBZ_YORIGIN;
    g->zmode = GR_DEPTHBUFFER_ZBUFFER;          /* until observed: Q1 */
    g->depth_mode = GR_DEPTHBUFFER_DISABLE;
    g->depth_func = GR_CMP_LESS;
    g->depth_mask = FXFALSE;
    g->rgb_mask = FXTRUE;
    g->alpha_mask = FXFALSE;
    g->clip[0] = 0;
    g->clip[1] = 0;
    g->clip[2] = (FxU32)(c->wg.width > 0 ? c->wg.width : 0);
    g->clip[3] = (FxU32)(c->wg.height > 0 ? c->wg.height : 0);
    g->cull = GR_CULL_DISABLE;
    g->render_buffer = GR_BUFFER_BACKBUFFER;
    g->blend[0] = GR_BLEND_ONE;
    g->blend[1] = GR_BLEND_ZERO;
    g->blend[2] = GR_BLEND_ONE;
    g->blend[3] = GR_BLEND_ZERO;
    g->alpha_func = GR_CMP_ALWAYS;
    g->alpha_ref = 0;
    g->cc[0] = GR_COMBINE_FUNCTION_SCALE_OTHER;
    g->cc[1] = GR_COMBINE_FACTOR_ONE;
    g->cc[2] = GR_COMBINE_LOCAL_ITERATED;
    g->cc[3] = GR_COMBINE_OTHER_ITERATED;
    g->cc[4] = FXFALSE;
    g->ac[0] = GR_COMBINE_FUNCTION_SCALE_OTHER;
    g->ac[1] = GR_COMBINE_FACTOR_ONE;
    g->ac[2] = GR_COMBINE_LOCAL_NONE;
    g->ac[3] = GR_COMBINE_OTHER_CONSTANT;
    g->ac[4] = FXFALSE;
    for (t = 0; t < MGL_GR_TMUS; t++) {
        g->tc[t][0] = GR_COMBINE_FUNCTION_ZERO;
        g->tc[t][1] = GR_COMBINE_FACTOR_NONE;
        g->tc[t][2] = GR_COMBINE_FUNCTION_ZERO;
        g->tc[t][3] = GR_COMBINE_FACTOR_NONE;
        g->tc[t][4] = FXFALSE;
        g->tc[t][5] = FXFALSE;
    }
    g->constant = 0xffffffffu;
    st_hint_sent = 0;
    st_combine_valid = 0;
}

/* ---- GL's state ---- */

void mgl_state_init(MglCtx *c)
{
    MglGlState *s = &c->gl;
    int u;
    s->enables = MGL_EN_DITHER;
    s->alpha_func = GL_ALWAYS;
    s->alpha_ref = 0.0f;
    s->blend_src = GL_ONE;
    s->blend_dst = GL_ZERO;
    s->depth_func = GL_LESS;
    s->depth_mask = GL_TRUE;
    s->color_mask = GL_TRUE;
    s->cull_face = GL_BACK;
    s->front_face = GL_CCW;
    s->shade_model = GL_SMOOTH;
    s->polygon_mode = GL_FILL;
    s->scissor[0] = 0;       /* the window; mgl_matrix_init sets the same */
    s->scissor[1] = 0;
    s->scissor[2] = c->wg.width;
    s->scissor[3] = c->wg.height;
    for (u = 0; u < MGL_UNITS; u++)
        s->texenv[u] = GL_MODULATE;
    c->dirty = MGL_DIRTY_ALL;
}

void MGLAPI glAlphaFunc(GLenum func, GLclampf ref)
{
    MglCtx *c = st_ctx("glAlphaFunc");
    if (!c)
        return;
    if (!st_is_compare(func)) {
        mgl_unsupported("glAlphaFunc", func);             /* GL_INVALID_ENUM: no change */
        return;
    }
    if (!(ref > 0.0f))                                    /* NaN as well */
        ref = 0.0f;
    else if (ref > 1.0f)
        ref = 1.0f;
    if (func == c->gl.alpha_func && ref == c->gl.alpha_ref)
        return;
    c->gl.alpha_func = func;
    c->gl.alpha_ref = ref;
    c->dirty |= MGL_DIRTY_ALPHA;
}

/* GL 1.1's source and destination factors as Glide's; -1 for what GL 1.1 refuses. There are
 * no alpha planes while depth buffering (and mglx never asks for them), and GL reads the
 * destination alpha as 1 when there are none: DST_ALPHA is ONE and ONE_MINUS_DST_ALPHA is
 * ZERO (quality reading B9) */
static FxI32 st_blend_src(GLenum f)
{
    switch (f) {
    case GL_ZERO:                return GR_BLEND_ZERO;
    case GL_ONE:                 return GR_BLEND_ONE;
    case GL_DST_COLOR:           return GR_BLEND_DST_COLOR;
    case GL_ONE_MINUS_DST_COLOR: return GR_BLEND_ONE_MINUS_DST_COLOR;
    case GL_SRC_ALPHA:           return GR_BLEND_SRC_ALPHA;
    case GL_ONE_MINUS_SRC_ALPHA: return GR_BLEND_ONE_MINUS_SRC_ALPHA;
    case GL_DST_ALPHA:           return GR_BLEND_ONE;
    case GL_ONE_MINUS_DST_ALPHA: return GR_BLEND_ZERO;
    case GL_SRC_ALPHA_SATURATE:  return GR_BLEND_ALPHA_SATURATE;  /* B9; until observed */
    default:                     return -1;
    }
}

static FxI32 st_blend_dst(GLenum f)
{
    switch (f) {
    case GL_ZERO:                return GR_BLEND_ZERO;
    case GL_ONE:                 return GR_BLEND_ONE;
    case GL_SRC_COLOR:           return GR_BLEND_SRC_COLOR;
    case GL_ONE_MINUS_SRC_COLOR: return GR_BLEND_ONE_MINUS_SRC_COLOR;
    case GL_SRC_ALPHA:           return GR_BLEND_SRC_ALPHA;
    case GL_ONE_MINUS_SRC_ALPHA: return GR_BLEND_ONE_MINUS_SRC_ALPHA;
    case GL_DST_ALPHA:           return GR_BLEND_ONE;
    case GL_ONE_MINUS_DST_ALPHA: return GR_BLEND_ZERO;
    default:                     return -1;
    }
}

void MGLAPI glBlendFunc(GLenum sfactor, GLenum dfactor)
{
    MglCtx *c = st_ctx("glBlendFunc");
    if (!c)
        return;
    if (st_blend_src(sfactor) < 0) {
        mgl_unsupported("glBlendFunc source factor", sfactor);       /* no change */
        return;
    }
    if (st_blend_dst(dfactor) < 0) {
        mgl_unsupported("glBlendFunc destination factor", dfactor);
        return;
    }
    if (sfactor == c->gl.blend_src && dfactor == c->gl.blend_dst)
        return;
    c->gl.blend_src = sfactor;
    c->gl.blend_dst = dfactor;
    c->dirty |= MGL_DIRTY_BLEND;
}

void MGLAPI glCullFace(GLenum mode)
{
    MglCtx *c = st_ctx("glCullFace");
    if (!c)
        return;
    if (mode != GL_FRONT && mode != GL_BACK && mode != GL_FRONT_AND_BACK) {
        mgl_unsupported("glCullFace", mode);
        return;
    }
    /* GL_FRONT_AND_BACK: Glide has no mode for it; the emitters drop every polygon */
    if (mode == c->gl.cull_face)
        return;
    c->gl.cull_face = mode;
    c->dirty |= MGL_DIRTY_CULL;
}

void MGLAPI glDepthFunc(GLenum func)
{
    MglCtx *c = st_ctx("glDepthFunc");
    if (!c)
        return;
    if (!st_is_compare(func)) {
        mgl_unsupported("glDepthFunc", func);
        return;
    }
    if (func == c->gl.depth_func)
        return;
    c->gl.depth_func = func;
    c->dirty |= MGL_DIRTY_DEPTH;
}

void MGLAPI glDepthMask(GLboolean flag)
{
    MglCtx *c = st_ctx("glDepthMask");
    GLboolean f = flag ? GL_TRUE : GL_FALSE;
    if (!c)
        return;
    if (f == c->gl.depth_mask)
        return;
    c->gl.depth_mask = f;
    c->dirty |= MGL_DIRTY_DEPTH;
}

/* the GL 1.1 enables mglx does not draw: glEnable is logged, glDisable is simply right */
static int st_cap_not_drawn(GLenum cap)
{
    switch (cap) {
    case GL_POINT_SMOOTH: case GL_LINE_SMOOTH: case GL_LINE_STIPPLE: case GL_POLYGON_SMOOTH:
    case GL_POLYGON_STIPPLE: case GL_LIGHTING: case GL_COLOR_MATERIAL: case GL_STENCIL_TEST:
    case GL_NORMALIZE: case GL_LOGIC_OP: case GL_TEXTURE_GEN_S: case GL_TEXTURE_GEN_T:
    case GL_TEXTURE_1D:
        return 1;
    default:
        return 0;
    }
}

static void st_enable(GLenum cap, int on, const char *name)
{
    MglCtx *c = st_ctx(name);
    FxU32 bit, dirty, was;
    int u;
    if (!c)
        return;
    switch (cap) {
    case GL_ALPHA_TEST:   bit = MGL_EN_ALPHA_TEST;   dirty = MGL_DIRTY_ALPHA;   break;
    case GL_BLEND:        bit = MGL_EN_BLEND;        dirty = MGL_DIRTY_BLEND;   break;
    case GL_CULL_FACE:    bit = MGL_EN_CULL_FACE;    dirty = MGL_DIRTY_CULL;    break;
    case GL_DEPTH_TEST:   bit = MGL_EN_DEPTH_TEST;   dirty = MGL_DIRTY_DEPTH;   break;
    case GL_SCISSOR_TEST: bit = MGL_EN_SCISSOR_TEST; dirty = MGL_DIRTY_CLIPWIN; break;
    case GL_DITHER:       bit = MGL_EN_DITHER;       dirty = 0;                 break;
    case GL_SHARED_TEXTURE_PALETTE_EXT:
        bit = MGL_EN_SHARED_PALETTE;                 /* tex.c reads it; no Glide call */
        dirty = 0;
        break;
    case GL_FOG:
        bit = MGL_EN_FOG;                            /* recorded; not drawn in milestone 1 */
        dirty = 0;
        if (on)
            mgl_unsupported(name, cap);
        break;
    case GL_POLYGON_OFFSET_FILL:
        bit = MGL_EN_POLYGON_OFFSET;                 /* recorded; not drawn in milestone 1 */
        dirty = 0;
        if (on)
            mgl_unsupported(name, cap);
        break;
    case GL_TEXTURE_2D:
        /* per GL_SGIS_multitexture unit: an input of the combine (the review's item 2) */
        u = c->unit == 1 ? 1 : 0;
        bit = u ? MGL_EN_TEX1 : MGL_EN_TEX0;
        dirty = (u ? MGL_DIRTY_TEX1 : MGL_DIRTY_TEX0) | MGL_DIRTY_COMBINE;
        break;
    default:
        if (on || !st_cap_not_drawn(cap))
            mgl_unsupported(name, cap);
        return;
    }
    was = c->gl.enables;
    if (on)
        c->gl.enables |= bit;
    else
        c->gl.enables &= ~bit;
    if (c->gl.enables != was)
        c->dirty |= dirty;
}

void MGLAPI glEnable(GLenum cap)
{
    st_enable(cap, 1, "glEnable");
}

void MGLAPI glDisable(GLenum cap)
{
    st_enable(cap, 0, "glDisable");
}

/* GL errors are logged where they happen (plan section 4.2) */
GLenum MGLAPI glGetError(void)
{
    return GL_NO_ERROR;
}

void MGLAPI glPolygonMode(GLenum face, GLenum mode)
{
    MglCtx *c = st_ctx("glPolygonMode");
    if (!c)
        return;
    if (face != GL_FRONT && face != GL_BACK && face != GL_FRONT_AND_BACK) {
        mgl_unsupported("glPolygonMode face", face);
        return;
    }
    if (mode != GL_POINT && mode != GL_LINE && mode != GL_FILL) {
        mgl_unsupported("glPolygonMode", mode);
        return;
    }
    if (mode != GL_FILL)
        mgl_unsupported("glPolygonMode", mode);          /* drawn filled in milestone 1 */
    c->gl.polygon_mode = mode;
}

void MGLAPI glScissor(GLint x, GLint y, GLsizei width, GLsizei height)
{
    MglCtx *c = st_ctx("glScissor");
    GLint *s;
    if (!c)
        return;
    if (width < 0 || height < 0) {
        mgl_unsupported("glScissor", GL_INVALID_VALUE);   /* no change */
        return;
    }
    s = c->gl.scissor;
    if (s[0] == x && s[1] == y && s[2] == width && s[3] == height)
        return;
    s[0] = x;
    s[1] = y;
    s[2] = width;
    s[3] = height;
    c->dirty |= MGL_DIRTY_CLIPWIN;
}

void MGLAPI glShadeModel(GLenum mode)
{
    MglCtx *c = st_ctx("glShadeModel");
    if (!c)
        return;
    if (mode != GL_FLAT && mode != GL_SMOOTH) {
        mgl_unsupported("glShadeModel", mode);
        return;
    }
    c->gl.shade_model = mode;    /* the emitters read it: no Glide state */
}

void MGLAPI glTexEnvf(GLenum target, GLenum pname, GLfloat param)
{
    MglCtx *c = st_ctx("glTexEnvf");
    GLenum mode;
    int u;
    if (!c)
        return;
    if (target != GL_TEXTURE_ENV) {
        mgl_unsupported("glTexEnvf target", target);
        return;
    }
    if (pname != GL_TEXTURE_ENV_MODE) {
        mgl_unsupported("glTexEnvf", pname);
        return;
    }
    /* the mode is compared as a float: no conversion to an integer (and no fldcw) */
    if (param == (GLfloat)GL_MODULATE)
        mode = GL_MODULATE;
    else if (param == (GLfloat)GL_REPLACE)
        mode = GL_REPLACE;
    else if (param == (GLfloat)GL_DECAL)
        mode = GL_DECAL;
    else if (param == (GLfloat)GL_BLEND)
        mode = GL_BLEND;
    else {
        /* GL_ADD is not GL 1.1; anything else is logged by its float bits */
        mgl_unsupported("glTexEnvf GL_TEXTURE_ENV_MODE",
                        param == (GLfloat)GL_ADD ? (FxU32)GL_ADD : mgl_fbits(param));
        return;
    }
    u = c->unit == 1 ? 1 : 0;
    if (mode == c->gl.texenv[u])
        return;
    c->gl.texenv[u] = mode;
    c->dirty |= MGL_DIRTY_COMBINE;
}

/* glGetFloatv's pnames outside c->mx (matrix.c asks here) */
int mgl_state_getf(MglCtx *c, GLenum pname, GLfloat *params)
{
    FxU32 bit;
    int i;
    switch (pname) {
    case GL_SCISSOR_BOX:
        for (i = 0; i < 4; i++)
            params[i] = (GLfloat)c->gl.scissor[i];
        return 1;
    case GL_COLOR_CLEAR_VALUE:
        for (i = 0; i < 4; i++)
            params[i] = c->fb.clear_color[i];
        return 1;
    case GL_CURRENT_COLOR:
        /* the current colour is kept on the 0..255 scale (until observed: Q11) */
        params[0] = c->vx.cur.r / 255.0f;
        params[1] = c->vx.cur.g / 255.0f;
        params[2] = c->vx.cur.b / 255.0f;
        params[3] = c->vx.cur.a / 255.0f;
        return 1;
    case GL_MAX_TEXTURE_SIZE:
        params[0] = 256.0f;      /* the Voodoo 2's largest texture */
        return 1;
    case GL_ALPHA_TEST:   bit = MGL_EN_ALPHA_TEST;   break;
    case GL_BLEND:        bit = MGL_EN_BLEND;        break;
    case GL_CULL_FACE:    bit = MGL_EN_CULL_FACE;    break;
    case GL_DEPTH_TEST:   bit = MGL_EN_DEPTH_TEST;   break;
    case GL_SCISSOR_TEST: bit = MGL_EN_SCISSOR_TEST; break;
    case GL_DITHER:       bit = MGL_EN_DITHER;       break;
    case GL_FOG:          bit = MGL_EN_FOG;          break;
    case GL_POLYGON_OFFSET_FILL:        bit = MGL_EN_POLYGON_OFFSET; break;
    case GL_SHARED_TEXTURE_PALETTE_EXT: bit = MGL_EN_SHARED_PALETTE; break;
    case GL_TEXTURE_2D:   bit = c->unit == 1 ? MGL_EN_TEX1 : MGL_EN_TEX0; break;
    default:
        return 0;
    }
    params[0] = (c->gl.enables & bit) ? 1.0f : 0.0f;
    return 1;
}

/* ---- mgl_validate's parts ---- */

static int st_ntmu(const MglCtx *c)
{
    return c->wg.ntmu >= 1 && c->wg.ntmu <= MGL_GR_TMUS ? c->wg.ntmu : MGL_GR_TMUS;
}

static void st_send_combine(MglCtx *c, const MglCombineOut *o)
{
    MglGrCache *g = &c->gr;
    int t, i, ntmu = st_ntmu(c), diff;
    if (!st_hint_sent) {
        grHints(GR_HINT_STWHINT, STATE_STW_HINT);       /* until observed: Q6 */
        st_sends++;
        st_hint_sent = 1;
    }
    for (t = ntmu - 1; t >= 0; t--) {                  /* upstream first */
        for (diff = 0, i = 0; i < 6; i++)
            diff |= g->tc[t][i] != o->tc[t][i];
        if (!diff)
            continue;
        grTexCombine(t, o->tc[t][0], o->tc[t][1], o->tc[t][2], o->tc[t][3], o->tc[t][4],
                     o->tc[t][5]);
        st_sends++;
        for (i = 0; i < 6; i++)
            g->tc[t][i] = o->tc[t][i];
    }
    for (diff = 0, i = 0; i < 5; i++)
        diff |= g->cc[i] != o->cc[i];
    if (diff) {
        grColorCombine(o->cc[0], o->cc[1], o->cc[2], o->cc[3], o->cc[4]);
        st_sends++;
        for (i = 0; i < 5; i++)
            g->cc[i] = o->cc[i];
    }
    for (diff = 0, i = 0; i < 5; i++)
        diff |= g->ac[i] != o->ac[i];
    if (diff) {
        grAlphaCombine(o->ac[0], o->ac[1], o->ac[2], o->ac[3], o->ac[4]);
        st_sends++;
        for (i = 0; i < 5; i++)
            g->ac[i] = o->ac[i];
    }
}

/* the texture units: which ones draw, the TMU each one's coordinates go to (c->xf.tmu),
 * and the combine for them.
 *
 * mgl_tex_ready runs for every enabled unit at every glBegin: it is what stamps the unit's
 * TMU block with the current frame, and texmem's busy and retire rule needs that stamp at
 * every draw. Everything after it is skipped when no COMBINE or TEX bit is set and every
 * input of the combine is the last validate's - the units that draw (enabled and ready),
 * their environments, base formats and TMUs: the combine, what Glide holds and c->xf.tmu
 * are then the last validate's too. A bound texture or a palette that changed reaches this
 * only through tex.c's TEX bits and readiness, so nothing else is compared. That is Quake
 * II's glBegin per polygon, with no state call in between (review 2026-12-22: the inputs
 * were zeroed, refilled and compared byte by byte - mem.c's memcmp - at every glBegin). */
static void st_textures(MglCtx *c, FxU32 dirty)
{
    MglCombineIn in;
    int u, ntmu = st_ntmu(c);
    int same = st_combine_valid &&
               !(dirty & (MGL_DIRTY_COMBINE | MGL_DIRTY_TEX0 | MGL_DIRTY_TEX1));
    for (u = 0; u < MGL_UNITS; u++) {
        const MglTexUnit *t = &c->tx.unit[u];
        int on = 0;
        if (!(c->gl.enables & (u ? MGL_EN_TEX1 : MGL_EN_TEX0)))
            ;
        else if (!mgl_tex_ready(c, u))
            ;                            /* not ready: the unit draws as if it were off */
        else if (t->tmu < 0 || t->tmu >= ntmu)
            mgl_unsupported("a texture unit on a TMU the board lacks", (FxU32)t->tmu);
        else
            on = 1;
        in.tex[u] = on;
        in.env[u] = on ? c->gl.texenv[u] : 0;
        in.base[u] = on ? t->base : 0;
        in.tmu[u] = on ? t->tmu : 0;
        if (in.tex[u] != st_combine_in.tex[u] || in.env[u] != st_combine_in.env[u] ||
            in.base[u] != st_combine_in.base[u] || in.tmu[u] != st_combine_in.tmu[u])
            same = 0;
    }
    if (same)
        return;                          /* the combine and c->xf.tmu stand */
    mgl_combine(&in, &st_combine_out);
    st_combine_in = in;
    st_combine_valid = 1;
    st_send_combine(c, &st_combine_out);
    /* a unit's coordinates go to its TMU only when the combine samples that TMU - the
       combine may have left a unit out (two units on one TMU, a pair it cannot draw) */
    for (u = 0; u < MGL_UNITS; u++) {
        FxI32 t = in.tmu[u];
        c->xf.tmu[u] = in.tex[u] && (st_combine_out.tmus & (1u << t)) ? t : -1;
    }
    if (c->xf.tmu[1] >= 0 && c->xf.tmu[1] == c->xf.tmu[0])
        c->xf.tmu[1] = -1;
}

static void st_depth(MglCtx *c)
{
    if (c->gl.enables & MGL_EN_DEPTH_TEST) {
        mgl_gr_depth_mode(c, c->gr.zmode);                /* until observed: Q1 */
        st_depth_func(c, (FxI32)(c->gl.depth_func - GL_NEVER));
        mgl_gr_depth_mask(c, c->gl.depth_mask ? FXTRUE : FXFALSE);
    } else {
        mgl_gr_depth_mode(c, GR_DEPTHBUFFER_DISABLE);
        mgl_gr_depth_mask(c, FXFALSE);                    /* until observed: Q24 */
    }
}

/*
 * The 8-bit alpha reference for GL's comparison (until observed: Q10; the quality reading's
 * B8 and D2). The fragment alpha a is an integer 0..255 standing for a / 255, and GL
 * compares a / 255 with ref, so with v = 255 ref the threshold is:
 *   GREATER  a > v   = a > floor(v)        LEQUAL  a <= v  = a <= floor(v)
 *   GEQUAL   a >= v  = a >= ceil(v)        LESS    a < v   = a < ceil(v)
 *   EQUAL, NOTEQUAL: the nearest value (they can only ever match a value exactly; a half
 *   goes up). NEVER and ALWAYS do not read it.
 * Quake II's GREATER 0.666 is 169.83: 169, so that alpha 170 passes (round would say 170
 * and drop it - the edge of every grating). When Q10 shows 3dfx's own conversion, that
 * becomes the default here and MGLX_D2 keeps this rule.
 *
 * v is 255 ref in single precision, the precision the caller's float has: k / 255.0f is
 * not k / 255 in binary, and its exact product with 255 lies a hair either side of k, but
 * that product rounded to a float is k - so GEQUAL k / 255.0f passes alpha k, as the caller
 * meant (an exact product would ask for k + 1 or k - 1). It is computed in integers from the
 * float's bits, rounded to 24 bits as the FPU rounds (nearest, ties to even): ref is
 * m 2^(e - 150) with a 24-bit m, 255 m fits in 32 bits, and v = (255 m) 2^-s with
 * s = 150 - e >= 24 for any ref below 1. No FPU instruction and no conversion to an
 * integer, so neither the caller's precision control nor a compiler can change the answer.
 */
static FxU8 st_alpha_ref8(GLenum func, GLclampf ref)
{
    FxU32 b = mgl_fbits(ref), e = (b >> 23) & 0xffu, num, q, rem, fl, frac, half;
    int s, drop;
    if ((b & 0x80000000u) || !(b & 0x7fffffffu))
        return 0;                        /* 0 (a negative too: glAlphaFunc clamps it) */
    if (e >= 127)
        return 255;                      /* 1 (glAlphaFunc clamps above; NaN is 0 there) */
    if (e == 0) {
        fl = 0;                          /* a denormal: 0 < v < 1, and v is a denormal too */
        frac = 1;
        half = 0;
    } else {
        num = 255u * ((b & 0x7fffffu) | 0x800000u);   /* 31 or 32 bits */
        drop = (num >> 31) ? 8 : 7;                     /* keep 24 */
        q = num >> drop;
        rem = num & ((1u << drop) - 1u);
        if (rem > (1u << (drop - 1)) || (rem == (1u << (drop - 1)) && (q & 1u)))
            q++;
        num = q << drop;                 /* at most 0xff000000 or 0x80000000: no carry out */
        s = 150 - (int)e;                /* 24..149 */
        if (s >= 32) {
            fl = 0;                      /* v < 1 */
            frac = 1;                    /* and not 0 */
            half = s == 32 ? num >> 31 : 0;   /* v >= 0.5 only when s is 32 */
        } else {
            fl = num >> s;
            frac = num & ((1u << s) - 1u);
            half = (num >> (s - 1)) & 1u;
        }
    }
    switch (func) {
    case GL_GREATER:
    case GL_LEQUAL:
        return (FxU8)fl;
    case GL_GEQUAL:
    case GL_LESS:
        return (FxU8)(fl + (frac != 0));
    default:
        return (FxU8)(fl + half);
    }
}

static void st_alpha(MglCtx *c)
{
    MglGrCache *g = &c->gr;
    FxI32 func = GR_CMP_ALWAYS;
    FxU8 ref = g->alpha_ref;
    if (c->gl.enables & MGL_EN_ALPHA_TEST) {
        func = (FxI32)(c->gl.alpha_func - GL_NEVER);
        ref = st_alpha_ref8(c->gl.alpha_func, c->gl.alpha_ref);
    }
    if (func != g->alpha_func) {
        grAlphaTestFunction(func);
        st_sends++;
        g->alpha_func = func;
    }
    if (ref != g->alpha_ref) {
        grAlphaTestReferenceValue(ref);
        st_sends++;
        g->alpha_ref = ref;
    }
}

static void st_blend(MglCtx *c)
{
    MglGrCache *g = &c->gr;
    FxI32 b[4];
    if (c->gl.enables & MGL_EN_BLEND) {
        b[0] = st_blend_src(c->gl.blend_src);
        b[1] = st_blend_dst(c->gl.blend_dst);
    } else {
        b[0] = GR_BLEND_ONE;
        b[1] = GR_BLEND_ZERO;
    }
    /* the alpha factors: without alpha planes they change nothing; Glide keeps only ONE or
       ZERO there (until observed: the values 3dfx passes) */
    b[2] = GR_BLEND_ONE;
    b[3] = GR_BLEND_ZERO;
    if (b[0] == g->blend[0] && b[1] == g->blend[1] && b[2] == g->blend[2] &&
        b[3] == g->blend[3])
        return;
    grAlphaBlendFunction(b[0], b[1], b[2], b[3]);
    st_sends++;
    g->blend[0] = b[0];
    g->blend[1] = b[1];
    g->blend[2] = b[2];
    g->blend[3] = b[3];
}

/*
 * grCullMode (until observed: Q3, Q21). Glide culls by the sign of
 * (xa - xb)(yb - yc) - (xb - xc)(ya - yb), which is positive for a triangle counter-clockwise
 * in a y-up frame: under GR_ORIGIN_LOWER_LEFT that is GL's window frame, under UPPER_LEFT
 * the flip reverses it. GL front faces are the counter-clockwise ones (glFrontFace is a
 * stub; c->gl.front_face keeps the rule in one place). Glide culls only while the emitters
 * leave it to Glide (c->em.cull is MGL_CULL_HW, which vtx.c sets in step A and for
 * MGLX_CULL=hw); otherwise they cull before Glide and grCullMode stays disabled, as it does
 * for GL_FRONT_AND_BACK, whose polygons the emitters drop (emit_api.c, the same sign rule).
 */
static void st_cull(MglCtx *c)
{
    MglGrCache *g = &c->gr;
    FxI32 mode = GR_CULL_DISABLE;
    if ((c->gl.enables & MGL_EN_CULL_FACE) && c->em.cull == MGL_CULL_HW &&
        (c->gl.cull_face == GL_FRONT || c->gl.cull_face == GL_BACK)) {
        int cull_ccw = (c->gl.cull_face == GL_FRONT) == (c->gl.front_face != GL_CW);
        int ccw_positive = c->wg.origin == GR_ORIGIN_LOWER_LEFT;
        mode = cull_ccw == ccw_positive ? GR_CULL_POSITIVE : GR_CULL_NEGATIVE;
    }
    if (mode == g->cull)
        return;
    grCullMode(mode);
    st_sends++;
    g->cull = mode;
}

/* the clip window: the viewport, cut by the scissor box while GL_SCISSOR_TEST is on, in
 * Glide's clip coordinates (mgl_rect_to_glide: until observed: Q2) */
static void st_clip_rect(const MglCtx *c, FxU32 r[4])
{
    const GLint *v = c->mx.viewport;
    long x0 = v[0], y0 = v[1], x1 = (long)v[0] + v[2], y1 = (long)v[1] + v[3];
    if (c->gl.enables & MGL_EN_SCISSOR_TEST) {
        const GLint *s = c->gl.scissor;
        long sx1 = (long)s[0] + s[2], sy1 = (long)s[1] + s[3];
        if (s[0] > x0)
            x0 = s[0];
        if (s[1] > y0)
            y0 = s[1];
        if (sx1 < x1)
            x1 = sx1;
        if (sy1 < y1)
            y1 = sy1;
    }
    if (x1 < x0)
        x1 = x0;
    if (y1 < y0)
        y1 = y0;
    mgl_rect_to_glide(c->wg.width, c->wg.height, (GLint)x0, (GLint)y0, (GLsizei)(x1 - x0),
                      (GLsizei)(y1 - y0), r);
}

static void st_clipwin(MglCtx *c)
{
    FxU32 r[4];
    st_clip_rect(c, r);
    mgl_gr_clip(c, r[0], r[1], r[2], r[3]);
}

/* after glClear (lfb.c): the depth mode, the colour mask, the depth mask - last, because
 * the colour mask can move it - and the clip window, back to what GL's state asks for, at
 * once (until observed: Q23) */
void mgl_gr_restore(MglCtx *c)
{
    int test = (c->gl.enables & MGL_EN_DEPTH_TEST) != 0;
    mgl_gr_depth_mode(c, test ? c->gr.zmode : GR_DEPTHBUFFER_DISABLE);
    mgl_gr_color_mask(c, c->gl.color_mask ? FXTRUE : FXFALSE, FXFALSE);
    mgl_gr_depth_mask(c, test && c->gl.depth_mask ? FXTRUE : FXFALSE);
    st_clipwin(c);
}

void mgl_validate(MglCtx *c)
{
    FxU32 d, sent = st_sends;
    if (c->dirty & MGL_DIRTY_XF)
        mgl_fold(c);
    d = c->dirty;
    st_textures(c, d);
    if (d & MGL_DIRTY_DEPTH)
        st_depth(c);
    if (d & MGL_DIRTY_ALPHA)
        st_alpha(c);
    if (d & MGL_DIRTY_BLEND)
        st_blend(c);
    st_cull(c);                  /* every time (a cache compare): em.cull may change anywhere */
    if (d & MGL_DIRTY_CLIPWIN)
        st_clipwin(c);
    if (st_sends != sent)
        mgl_stats.validates++;
    mgl_pkt_sync(c);
    c->dirty = 0;
}
