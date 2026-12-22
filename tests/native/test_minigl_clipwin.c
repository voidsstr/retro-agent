/* test_minigl_clipwin.c - TRUE-SOURCE test of what voodoo-cleanroom/minigl/src/state.c
 * sends about the window: the clip window (viewport and scissor box), face culling, and the
 * Glide state cache's model of fbzMode - the depth enable and writes that glClear changes and
 * mgl_gr_restore puts back (WP4 of voodoo-cleanroom/docs/v2-minigl-plan.md, section 4.6;
 * clean-room lane, 2026-12-22). The flip and the cull sign are GL 1.1's until Q2, Q3 and
 * Q21 are observed; the depth writes with the test off until Q24; the restore until Q23.
 *
 * Asserted, each against the value the bug would give:
 *   - grClipWindow = viewport, cut by the scissor box while GL_SCISSOR_TEST is on, flipped to
 *     rows from the top: glViewport(10, 20, 100, 50) on 640x480 is (10, 410, 110, 460), not
 *     the unflipped (10, 20, 110, 70) nor H - 1 - y's (10, 409, 110, 459); the same numbers
 *     under GR_ORIGIN_LOWER_LEFT (the clip registers count from the top either way);
 *   - scissor rows 0, 1, H - 1 and H and columns 0, 1, W - 1 and W, at 640x480 and 800x600;
 *     a scissor box outside the viewport, and one past the window, are empty (min == max);
 *     a viewport larger than the window is cut to it; the scissor box is ignored while the
 *     test is off, and a negative one is refused;
 *   - culling, while the emitters leave it to Glide (c->em.cull MGL_CULL_HW): Quake II's
 *     glCullFace(GL_FRONT) keeps a clockwise triangle and drops a counter-clockwise one
 *     through Glide's own area sign, under both origins; GL_BACK the other way round; GL_CW
 *     front faces swap them; the same sign as emit_api.c's software cull. GL_FRONT_AND_BACK
 *     (the emitters drop the polygons), MGL_CULL_SW and an unresolved MGL_CULL_DEFAULT
 *     (emit_api.c culls those itself) send GR_CULL_DISABLE, so nothing is culled twice;
 *   - grSstWinOpen's state is the cache's start: fbzMode 0x4b21 (0x24b21 lower-left);
 *   - the depth test on sends the Z buffer, the function and the GL depth mask; off, it sends
 *     GR_DEPTHBUFFER_DISABLE and grDepthMask(FXFALSE), not the GL mask;
 *   - grColorMask's side effect: with the depth enable clear on a 2-buffer board it clears
 *     the aux write mask, so the cache must forget a depth mask it had sent (a later
 *     mgl_gr_depth_mask(TRUE) is sent again, not skipped); on a 3-buffer board it does not;
 *   - after each of Quake II's clears (depth only with the depth test off; colour only;
 *     both inside a scissor), mgl_gr_restore leaves fbzMode and the clip window exactly as
 *     before the clear;
 *   - a random walk of every setter under both buffer counts and origins keeps c->gr.fbz
 *     equal to a model fed only the calls that reached Glide, and each setter's request true
 *     on the board afterwards;
 *   - a settled state validates with no Glide call.
 */
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
#include "../../voodoo-cleanroom/minigl/src/combine.c"
#include "../../voodoo-cleanroom/minigl/src/matrix.c"
#include "../../voodoo-cleanroom/minigl/src/state.c"

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

/* ==========================================================================================
 * the board: Glide's fbzMode as each call leaves it (our fork's gglide.c, behaviour only),
 * the clip window and the cull mode; every call recorded
 * ========================================================================================== */
#define FBZ_DEPTH_BITS (MGL_FBZ_DEPTH_EN | MGL_FBZ_WBUFFER | MGL_FBZ_ZBIAS | MGL_FBZ_ZCMP_ZACOLOR)

static struct {
    FxU32 fbz, clip[4];
    int buffers;
    FxI32 cull, mode;
} hw;

#define MAXCALLS 128
static char g_call[MAXCALLS][96];
static int g_ncall;

static void rec(const char *f, ...)
{
    va_list ap;
    if (g_ncall < MAXCALLS) {
        va_start(ap, f);
        vsnprintf(g_call[g_ncall], sizeof g_call[0], f, ap);
        va_end(ap);
    }
    g_ncall++;
}

static int ncalled(const char *s)
{
    int i, n = 0;
    for (i = 0; i < g_ncall && i < MAXCALLS; i++)
        n += strcmp(g_call[i], s) == 0;
    return n;
}

static int nprefix(const char *p)
{
    int i, n = 0;
    for (i = 0; i < g_ncall && i < MAXCALLS; i++)
        n += strncmp(g_call[i], p, strlen(p)) == 0;
    return n;
}

void grDepthBufferMode(FxI32 m)
{
    rec("grDepthBufferMode(%d)", m);
    hw.mode = m;
    hw.fbz &= ~FBZ_DEPTH_BITS;
    if (m == 1)
        hw.fbz |= MGL_FBZ_DEPTH_EN | MGL_FBZ_ZBIAS;
    else if (m == 2)
        hw.fbz |= MGL_FBZ_DEPTH_EN | MGL_FBZ_WBUFFER | MGL_FBZ_ZBIAS;
    else if (m == 3)
        hw.fbz |= MGL_FBZ_DEPTH_EN | MGL_FBZ_ZCMP_ZACOLOR;
    else if (m == 4)
        hw.fbz |= MGL_FBZ_DEPTH_EN | MGL_FBZ_WBUFFER | MGL_FBZ_ZCMP_ZACOLOR;
}

void grDepthMask(FxBool e)
{
    rec("grDepthMask(%d)", e);
    hw.fbz = e ? hw.fbz | MGL_FBZ_AUX_WMASK : hw.fbz & ~MGL_FBZ_AUX_WMASK;
}

void grColorMask(FxBool r, FxBool a)
{
    rec("grColorMask(%d,%d)", r, a);
    hw.fbz = r ? hw.fbz | MGL_FBZ_RGB_WMASK : hw.fbz & ~MGL_FBZ_RGB_WMASK;
    if (!(hw.fbz & MGL_FBZ_DEPTH_EN) && hw.buffers != 3)
        hw.fbz = a ? hw.fbz | MGL_FBZ_ALPHA_PLANES | MGL_FBZ_AUX_WMASK
                   : hw.fbz & ~(MGL_FBZ_ALPHA_PLANES | MGL_FBZ_AUX_WMASK);
}

void grDepthBufferFunction(FxI32 f)
{
    rec("grDepthBufferFunction(%d)", f);
    hw.fbz = (hw.fbz & ~(7u << 5)) | ((FxU32)f << 5);
}

void grRenderBuffer(FxI32 b)
{
    rec("grRenderBuffer(%d)", b);
    hw.fbz = (hw.fbz & ~(3u << 14)) | (b == 0 ? 0u : 1u << 14);
}

void grClipWindow(FxU32 a, FxU32 b, FxU32 c, FxU32 d)
{
    rec("grClipWindow(%u,%u,%u,%u)", a, b, c, d);
    hw.clip[0] = a, hw.clip[1] = b, hw.clip[2] = c, hw.clip[3] = d;
}

void grCullMode(FxI32 m)
{
    rec("grCullMode(%d)", m);
    hw.cull = m;
}

void grAlphaBlendFunction(FxI32 a, FxI32 b, FxI32 c, FxI32 d) { rec("grAlphaBlendFunction(%d,%d,%d,%d)", a, b, c, d); }
void grAlphaCombine(FxI32 f, FxI32 x, FxI32 l, FxI32 o, FxBool i) { rec("grAlphaCombine(%d,%d,%d,%d,%d)", f, x, l, o, i); }
void grAlphaTestFunction(FxI32 f) { rec("grAlphaTestFunction(%d)", f); }
void grAlphaTestReferenceValue(FxU8 v) { rec("grAlphaTestReferenceValue(%d)", v); }
void grColorCombine(FxI32 f, FxI32 x, FxI32 l, FxI32 o, FxBool i) { rec("grColorCombine(%d,%d,%d,%d,%d)", f, x, l, o, i); }
void grHints(FxU32 t, FxU32 h) { rec("grHints(%u,%u)", t, h); }
void grTexCombine(FxI32 t, FxI32 a, FxI32 b, FxI32 c, FxI32 d, FxBool e, FxBool f) { rec("grTexCombine(%d,%d,%d,%d,%d,%d,%d)", t, a, b, c, d, e, f); }

int mgl_tex_ready(MglCtx *c, int unit) { (void)c; (void)unit; return 0; }
void mgl_pkt_sync(MglCtx *c) { (void)c; }

static MglCtx g_ctx;

/* a context as wgl.c makes one: grSstWinOpen's state on the board and in the cache */
static void ctx_open(int w, int h, FxI32 origin, int buffers)
{
    memset(&g_ctx, 0, sizeof g_ctx);
    memset(&hw, 0, sizeof hw);
    g_ctx.magic = MGL_CTX_MAGIC;
    g_ctx.wg.width = w;
    g_ctx.wg.height = h;
    g_ctx.wg.origin = origin;
    g_ctx.wg.color_buffers = buffers;
    g_ctx.wg.ntmu = 2;
    hw.buffers = buffers;
    /* grSstWinOpen: RECTCLIP, LESS, dither, dither 2x2, RGB writes, back buffer (+ YORIGIN) */
    hw.fbz = origin == GR_ORIGIN_LOWER_LEFT ? 0x24b21u : 0x4b21u;
    hw.clip[2] = (FxU32)w;
    hw.clip[3] = (FxU32)h;
    hw.cull = GR_CULL_DISABLE;
    mgl_cur = &g_ctx;
    mgl_gr_reset(&g_ctx);
    mgl_state_init(&g_ctx);
    mgl_matrix_init(&g_ctx, w, h);
    g_ncall = 0;
}

static void validate(void)
{
    g_ncall = 0;
    mgl_validate(&g_ctx);
}

static int clip_is(FxU32 a, FxU32 b, FxU32 c, FxU32 d)
{
    return hw.clip[0] == a && hw.clip[1] == b && hw.clip[2] == c && hw.clip[3] == d &&
           g_ctx.gr.clip[0] == a && g_ctx.gr.clip[1] == b && g_ctx.gr.clip[2] == c &&
           g_ctx.gr.clip[3] == d;
}

/* ==========================================================================================
 * the clip window
 * ========================================================================================== */

TEST(t_open_state)
{
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    CHECK_EQ_U(g_ctx.gr.fbz, 0x4b21u);
    CHECK_EQ_I(g_ctx.gr.depth_mode, GR_DEPTHBUFFER_DISABLE);
    CHECK_EQ_I(g_ctx.gr.zmode, GR_DEPTHBUFFER_ZBUFFER);
    CHECK_EQ_I(g_ctx.gr.depth_mask, 0);
    CHECK_EQ_I(g_ctx.gr.rgb_mask, 1);
    CHECK_EQ_I(g_ctx.gr.alpha_mask, 0);
    CHECK_EQ_I(g_ctx.gr.depth_func, GR_CMP_LESS);
    CHECK_EQ_I(g_ctx.gr.cull, GR_CULL_DISABLE);
    CHECK_EQ_I(g_ctx.gr.render_buffer, GR_BUFFER_BACKBUFFER);
    CHECK_EQ_I(g_ctx.gr.alpha_func, GR_CMP_ALWAYS);
    CHECK_EQ_U(g_ctx.gr.constant, 0xffffffffu);
    CHECK(g_ctx.gr.blend[0] == GR_BLEND_ONE && g_ctx.gr.blend[1] == GR_BLEND_ZERO &&
          g_ctx.gr.blend[2] == GR_BLEND_ONE && g_ctx.gr.blend[3] == GR_BLEND_ZERO, "blend");
    CHECK(g_ctx.gr.cc[0] == GR_COMBINE_FUNCTION_SCALE_OTHER && g_ctx.gr.cc[1] == GR_COMBINE_FACTOR_ONE &&
          g_ctx.gr.cc[2] == GR_COMBINE_LOCAL_ITERATED && g_ctx.gr.cc[3] == GR_COMBINE_OTHER_ITERATED,
          "grSstWinOpen's colour combine");
    CHECK(g_ctx.gr.ac[2] == GR_COMBINE_LOCAL_NONE && g_ctx.gr.ac[3] == GR_COMBINE_OTHER_CONSTANT,
          "and alpha combine");
    CHECK(clip_is(0, 0, 640, 480), "the whole window");
    /* the first validate sends what GL's defaults need and no clip window */
    validate();
    CHECK_EQ_I(nprefix("grClipWindow"), 0);
    CHECK_EQ_I(nprefix("grDepthBufferMode"), 0);     /* the depth test is off: already so */
    CHECK_EQ_I(nprefix("grDepthMask"), 0);
    CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);
    ctx_open(640, 480, GR_ORIGIN_LOWER_LEFT, 3);
    CHECK_EQ_U(g_ctx.gr.fbz, 0x24b21u);
}

TEST(t_clip_viewport)
{
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    validate();
    glViewport(10, 20, 100, 50);
    validate();
    CHECK_EQ_I(ncalled("grClipWindow(10,410,110,460)"), 1);
    CHECK(clip_is(10, 410, 110, 460), "rows from the top");
    CHECK(!clip_is(10, 20, 110, 70), "not unflipped");
    CHECK(!clip_is(10, 409, 110, 459), "not H - 1 - y");
    validate();
    CHECK_EQ_I(g_ncall, 0);                           /* settled */
    /* the scissor box is ignored while the test is off */
    glScissor(50, 30, 20, 10);
    validate();
    CHECK(clip_is(10, 410, 110, 460), "the scissor box needs the test");
    glEnable(GL_SCISSOR_TEST);
    validate();
    CHECK(clip_is(50, 440, 70, 450), "scissor (50, 30, 20, 10) inside the viewport");
    glDisable(GL_SCISSOR_TEST);
    validate();
    CHECK(clip_is(10, 410, 110, 460), "back to the viewport");
    /* the scissor box on with its default (the window): the viewport */
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    glViewport(10, 20, 100, 50);
    glEnable(GL_SCISSOR_TEST);
    validate();
    CHECK(clip_is(10, 410, 110, 460), "the default box is the window");
}

TEST(t_clip_lower_left)
{
    ctx_open(640, 480, GR_ORIGIN_LOWER_LEFT, 3);
    glViewport(10, 20, 100, 50);
    validate();
    CHECK(clip_is(10, 410, 110, 460), "the same register rows under the lower-left origin");
    glEnable(GL_SCISSOR_TEST);
    glScissor(0, 0, 640, 1);
    glViewport(0, 0, 640, 480);
    validate();
    CHECK(clip_is(0, 479, 640, 480), "GL row 0 is the bottom register row");
}

TEST(t_clip_edges)
{
    static const struct { int w, h; } sizes[] = { { 640, 480 }, { 800, 600 } };
    unsigned i;
    for (i = 0; i < 2; i++) {
        FxU32 W = (FxU32)sizes[i].w, H = (FxU32)sizes[i].h;
        ctx_open(sizes[i].w, sizes[i].h, GR_ORIGIN_UPPER_LEFT, 2);
        glEnable(GL_SCISSOR_TEST);
        glScissor(0, 0, (GLsizei)W, 1);
        validate();
        CHECK(clip_is(0, H - 1, W, H), "row 0: the last register row");
        glScissor(0, 1, (GLsizei)W, 1);
        validate();
        CHECK(clip_is(0, H - 2, W, H - 1), "row 1");
        glScissor(0, (GLint)H - 1, (GLsizei)W, 1);
        validate();
        CHECK(clip_is(0, 0, W, 1), "row H - 1: register row 0");
        glScissor(0, (GLint)H, (GLsizei)W, 1);
        validate();
        CHECK(g_ctx.gr.clip[1] == g_ctx.gr.clip[3], "row H: empty");
        glScissor(0, 0, 1, (GLsizei)H);
        validate();
        CHECK(clip_is(0, 0, 1, H), "column 0");
        glScissor(1, 0, 1, (GLsizei)H);
        validate();
        CHECK(clip_is(1, 0, 2, H), "column 1");
        glScissor((GLint)W - 1, 0, 1, (GLsizei)H);
        validate();
        CHECK(clip_is(W - 1, 0, W, H), "column W - 1");
        glScissor((GLint)W, 0, 1, (GLsizei)H);
        validate();
        CHECK(g_ctx.gr.clip[0] == g_ctx.gr.clip[2], "column W: empty");
        glScissor(100, 100, 200, 50);
        validate();
        CHECK(clip_is(100, H - 150, 300, H - 100), "a box in the middle");
    }
}

TEST(t_clip_empty_and_large)
{
    FxU32 u0;
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    glViewport(10, 20, 100, 50);
    glEnable(GL_SCISSOR_TEST);
    glScissor(200, 200, 10, 10);                      /* outside the viewport */
    validate();
    CHECK(g_ctx.gr.clip[0] == g_ctx.gr.clip[2] && g_ctx.gr.clip[1] == g_ctx.gr.clip[3],
          "disjoint: empty");
    CHECK_EQ_U(hw.clip[0], g_ctx.gr.clip[0]);         /* and sent */
    glScissor(0, 0, 0, 0);
    validate();
    CHECK(g_ctx.gr.clip[0] == g_ctx.gr.clip[2], "a zero-size box: empty");
    /* a viewport larger than the window */
    glDisable(GL_SCISSOR_TEST);
    glViewport(-10, -10, 700, 500);
    validate();
    CHECK(clip_is(0, 0, 640, 480), "cut to the window");
    /* a negative scissor size is refused and changes nothing */
    glScissor(1, 2, 3, 4);
    g_ctx.dirty = 0;
    u0 = mgl_stats.unsupported;
    glScissor(0, 0, -1, 5);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);
    CHECK_EQ_I(g_ctx.gl.scissor[2], 3);
    CHECK_EQ_U(g_ctx.dirty, 0);
    glScissor(1, 2, 3, 4);
    CHECK_EQ_U(g_ctx.dirty, 0);                       /* the same box: nothing dirty */
    glEnable(GL_SCISSOR_TEST);
    CHECK_EQ_U(g_ctx.dirty, MGL_DIRTY_CLIPWIN);
}

/* ==========================================================================================
 * culling, judged by Glide's own area sign on a triangle in GL window coordinates
 * ========================================================================================== */

/* would Glide cull the GL window-space triangle under `origin` and the cull mode sent? */
static int glide_culls(FxI32 origin, int H, const float t[6])
{
    float x[3], y[3], area;
    int i;
    for (i = 0; i < 3; i++) {
        x[i] = t[i * 2];
        y[i] = origin == GR_ORIGIN_UPPER_LEFT ? (float)H - t[i * 2 + 1] : t[i * 2 + 1];
    }
    area = (x[0] - x[1]) * (y[1] - y[2]) - (x[1] - x[2]) * (y[0] - y[1]);
    if (hw.cull == GR_CULL_NEGATIVE)
        return area < 0.0f;
    if (hw.cull == GR_CULL_POSITIVE)
        return area > 0.0f;
    return 0;
}

TEST(t_cull)
{
    /* counter-clockwise and clockwise in GL's window (y up) */
    static const float ccw[6] = { 100, 100, 200, 100, 100, 200 };
    static const float cw[6] = { 100, 100, 100, 200, 200, 100 };
    static const FxI32 origins[2] = { GR_ORIGIN_UPPER_LEFT, GR_ORIGIN_LOWER_LEFT };
    unsigned o;
    for (o = 0; o < 2; o++) {
        FxU32 u0;
        ctx_open(640, 480, origins[o], 2);
        g_ctx.em.cull = MGL_CULL_HW;                  /* as vtx.c sets it for step A */
        validate();
        CHECK(!glide_culls(origins[o], 480, ccw) && !glide_culls(origins[o], 480, cw), "off");
        /* Quake II: glCullFace(GL_FRONT), front faces counter-clockwise */
        glCullFace(GL_FRONT);
        glEnable(GL_CULL_FACE);
        validate();
        CHECK(glide_culls(origins[o], 480, ccw), "GL_FRONT drops the CCW (front) face");
        CHECK(!glide_culls(origins[o], 480, cw), "and keeps the CW one");
        CHECK_EQ_I(hw.cull, origins[o] == GR_ORIGIN_UPPER_LEFT ? GR_CULL_NEGATIVE : GR_CULL_POSITIVE);
        glCullFace(GL_BACK);
        validate();
        CHECK(!glide_culls(origins[o], 480, ccw) && glide_culls(origins[o], 480, cw), "GL_BACK");
        g_ctx.gl.front_face = GL_CW;                  /* glFrontFace is a stub: its rule */
        g_ctx.dirty |= MGL_DIRTY_CULL;
        validate();
        CHECK(glide_culls(origins[o], 480, ccw) && !glide_culls(origins[o], 480, cw),
              "GL_CW front faces: GL_BACK drops the CCW one");
        g_ctx.gl.front_face = GL_CCW;
        /* the emitters' rule for the sign (emit_api.c api_cull_sign), for GL_FRONT */
        glCullFace(GL_FRONT);
        validate();
        CHECK_EQ_I(hw.cull, origins[o] == GR_ORIGIN_UPPER_LEFT ? GR_CULL_NEGATIVE : GR_CULL_POSITIVE);
        u0 = mgl_stats.unsupported;
        glCullFace(GL_FRONT_AND_BACK);                /* valid GL: the emitters drop them */
        CHECK_EQ_U(mgl_stats.unsupported, u0);
        validate();
        CHECK_EQ_I(hw.cull, GR_CULL_DISABLE);
        glCullFace(GL_FRONT);
        g_ctx.em.cull = MGL_CULL_SW;                  /* the emitters cull */
        validate();
        CHECK_EQ_I(hw.cull, GR_CULL_DISABLE);
        g_ctx.em.cull = MGL_CULL_DEFAULT;             /* unresolved: emit_api.c culls it */
        validate();
        CHECK_EQ_I(hw.cull, GR_CULL_DISABLE);
        g_ctx.em.cull = MGL_CULL_HW;
        validate();
        CHECK(hw.cull != GR_CULL_DISABLE, "back on");
        validate();
        CHECK_EQ_I(nprefix("grCullMode"), 0);         /* settled: not sent again */
        u0 = mgl_stats.unsupported;
        glCullFace(GL_LEFT);
        CHECK_EQ_U(mgl_stats.unsupported, u0 + 1);    /* not a face: refused */
        CHECK_EQ_U(g_ctx.gl.cull_face, GL_FRONT);
        glDisable(GL_CULL_FACE);
        validate();
        CHECK_EQ_I(hw.cull, GR_CULL_DISABLE);
    }
}

/* ==========================================================================================
 * depth, the colour mask's side effect, and the restore after a clear
 * ========================================================================================== */

TEST(t_depth_test)
{
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    validate();
    glEnable(GL_DEPTH_TEST);
    validate();
    CHECK_EQ_I(ncalled("grDepthBufferMode(1)"), 1);  /* the Z buffer (until observed: Q1) */
    CHECK_EQ_I(ncalled("grDepthMask(1)"), 1);
    CHECK_EQ_I(nprefix("grDepthBufferFunction"), 0); /* LESS: grSstWinOpen's already */
    CHECK((hw.fbz & (MGL_FBZ_DEPTH_EN | MGL_FBZ_AUX_WMASK)) == (MGL_FBZ_DEPTH_EN | MGL_FBZ_AUX_WMASK),
          "depth on, writes on");
    glDepthFunc(GL_LEQUAL);
    validate();
    CHECK_EQ_I(ncalled("grDepthBufferFunction(3)"), 1);
    CHECK_EQ_U((hw.fbz >> 5) & 7u, 3);
    glDepthMask(GL_FALSE);
    validate();
    CHECK_EQ_I(ncalled("grDepthMask(0)"), 1);
    glDepthMask(GL_TRUE);
    validate();
    CHECK_EQ_I(ncalled("grDepthMask(1)"), 1);
    /* the test off: no depth test and no depth writes, whatever GL's mask says (Q24) */
    glDisable(GL_DEPTH_TEST);
    validate();
    CHECK_EQ_I(ncalled("grDepthBufferMode(0)"), 1);
    CHECK_EQ_I(ncalled("grDepthMask(0)"), 1);
    CHECK(!(hw.fbz & MGL_FBZ_AUX_WMASK), "no depth writes with the test off");
    CHECK(g_ctx.gl.depth_mask == GL_TRUE, "GL's mask is untouched");
    CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);
}

TEST(t_colour_mask_side_effect)
{
    /* 2 buffers, depth disabled: grColorMask(x, FALSE) clears the aux write mask */
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    mgl_gr_depth_mask(&g_ctx, FXTRUE);
    CHECK(hw.fbz & MGL_FBZ_AUX_WMASK, "on");
    mgl_gr_color_mask(&g_ctx, FXFALSE, FXFALSE);
    CHECK(!(hw.fbz & MGL_FBZ_AUX_WMASK), "the side effect cleared it");
    CHECK_EQ_I(g_ctx.gr.depth_mask, 0);              /* and the cache knows */
    g_ncall = 0;
    mgl_gr_depth_mask(&g_ctx, FXTRUE);
    CHECK_EQ_I(ncalled("grDepthMask(1)"), 1);        /* sent again, not skipped as cached */
    CHECK(hw.fbz & MGL_FBZ_AUX_WMASK, "on again");
    CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);

    /* 3 buffers: no side effect */
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 3);
    mgl_gr_depth_mask(&g_ctx, FXTRUE);
    mgl_gr_color_mask(&g_ctx, FXFALSE, FXFALSE);
    CHECK(hw.fbz & MGL_FBZ_AUX_WMASK, "kept with 3 buffers");
    CHECK_EQ_I(g_ctx.gr.depth_mask, 1);
    g_ncall = 0;
    mgl_gr_depth_mask(&g_ctx, FXTRUE);
    CHECK_EQ_I(g_ncall, 0);
    CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);

    /* depth enabled: no side effect either */
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    mgl_gr_depth_mode(&g_ctx, GR_DEPTHBUFFER_ZBUFFER);
    mgl_gr_depth_mask(&g_ctx, FXTRUE);
    mgl_gr_color_mask(&g_ctx, FXFALSE, FXFALSE);
    CHECK(hw.fbz & MGL_FBZ_AUX_WMASK, "kept with the depth enable on");
    CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);
}

/* the clear as lfb.c sends it (plan section 4.6), then mgl_gr_restore */
static void clear_like_lfb(int colour, int depth)
{
    FxU32 r[4];
    const GLint *s = g_ctx.gl.scissor;
    if (g_ctx.gl.enables & MGL_EN_SCISSOR_TEST)
        mgl_rect_to_glide(g_ctx.wg.width, g_ctx.wg.height, s[0], s[1], s[2], s[3], r);
    else
        mgl_rect_to_glide(g_ctx.wg.width, g_ctx.wg.height, 0, 0, g_ctx.wg.width, g_ctx.wg.height, r);
    mgl_gr_depth_mode(&g_ctx, g_ctx.gr.zmode);
    mgl_gr_color_mask(&g_ctx, colour && g_ctx.gl.color_mask, FXFALSE);
    mgl_gr_depth_mask(&g_ctx, depth && g_ctx.gl.depth_mask);
    mgl_gr_clip(&g_ctx, r[0], r[1], r[2], r[3]);
    /* grBufferClear reads these bits: the clear must reach them */
    if (depth)
        CHECK((hw.fbz & (MGL_FBZ_DEPTH_EN | MGL_FBZ_AUX_WMASK)) == (MGL_FBZ_DEPTH_EN | MGL_FBZ_AUX_WMASK),
              "a depth clear has the depth enable and the aux mask");
    if (colour)
        CHECK(hw.fbz & MGL_FBZ_RGB_WMASK, "a colour clear has the RGB mask");
    else
        CHECK(!(hw.fbz & MGL_FBZ_RGB_WMASK), "a depth-only clear has no RGB mask");
    mgl_gr_restore(&g_ctx);
}

TEST(t_restore_after_clears)
{
    static const int buffers[2] = { 2, 3 };
    unsigned b;
    for (b = 0; b < 2; b++) {
        FxU32 fbz, clip[4];
        ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, buffers[b]);
        /* R_BeginFrame: 2D set up, the depth test off, then glClear(GL_DEPTH_BUFFER_BIT) */
        glViewport(0, 0, 640, 480);
        validate();
        fbz = hw.fbz;
        memcpy(clip, hw.clip, sizeof clip);
        clear_like_lfb(0, 1);
        CHECK_EQ_U(hw.fbz, fbz);
        CHECK(memcmp(hw.clip, clip, sizeof clip) == 0, "the clip window back");
        CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);
        validate();
        CHECK_EQ_I(g_ncall, 0);                       /* nothing left to put back */

        /* the 3D view: depth on, a smaller viewport; a colour-only clear (R_SetPalette) */
        glEnable(GL_DEPTH_TEST);
        glViewport(0, 40, 640, 400);
        validate();
        fbz = hw.fbz;
        memcpy(clip, hw.clip, sizeof clip);
        CHECK(clip[1] == 40 && clip[3] == 440, "the viewport's clip");
        clear_like_lfb(1, 0);
        CHECK_EQ_U(hw.fbz, fbz);
        CHECK(memcmp(hw.clip, clip, sizeof clip) == 0, "the viewport's clip back, not the window");
        CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);

        /* the player-setup model: both, inside a scissor, the depth test off */
        glDisable(GL_DEPTH_TEST);
        glEnable(GL_SCISSOR_TEST);
        glScissor(320, 100, 200, 200);
        validate();
        fbz = hw.fbz;
        memcpy(clip, hw.clip, sizeof clip);
        clear_like_lfb(1, 1);
        CHECK_EQ_U(hw.fbz, fbz);
        CHECK(memcmp(hw.clip, clip, sizeof clip) == 0, "the scissor's clip back");
        CHECK(!(hw.fbz & MGL_FBZ_AUX_WMASK), "no depth writes left on with the test off");
        CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);
        validate();
        CHECK_EQ_I(g_ncall, 0);
    }
}

TEST(t_render_buffer)
{
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    mgl_gr_render_buffer(&g_ctx, GR_BUFFER_FRONTBUFFER);
    CHECK_EQ_I(ncalled("grRenderBuffer(0)"), 1);
    CHECK_EQ_U(hw.fbz & (3u << 14), 0);
    CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);
    g_ncall = 0;
    mgl_gr_render_buffer(&g_ctx, GR_BUFFER_FRONTBUFFER);
    CHECK_EQ_I(g_ncall, 0);
    mgl_gr_render_buffer(&g_ctx, GR_BUFFER_BACKBUFFER);
    CHECK_EQ_U(hw.fbz & (3u << 14), 1u << 14);
    CHECK_EQ_U(g_ctx.gr.fbz, hw.fbz);
}

/* every setter at random: the cache's fbz stays the board's, and each request holds */
TEST(t_fbz_random_walk)
{
    static const FxI32 origins[2] = { GR_ORIGIN_UPPER_LEFT, GR_ORIGIN_LOWER_LEFT };
    FxU32 seed = 0x13579bdfu;
    int o, b, i, bad = 0, unheld = 0, sent = 0;
    for (o = 0; o < 2; o++)
        for (b = 2; b <= 3; b++) {
            ctx_open(640, 480, origins[o], b);
            for (i = 0; i < 4000; i++) {
                int x, y;
                seed = seed * 1103515245u + 12345u;
                x = (int)((seed >> 16) % 5u);
                y = (int)((seed >> 8) & 0xffu);
                g_ncall = 0;
                switch (x) {
                case 0:
                    mgl_gr_depth_mode(&g_ctx, y % 5);
                    unheld += hw.mode != y % 5;
                    break;
                case 1:
                    mgl_gr_depth_mask(&g_ctx, y & 1);
                    unheld += !!(hw.fbz & MGL_FBZ_AUX_WMASK) != (y & 1);
                    break;
                case 2:
                    mgl_gr_color_mask(&g_ctx, y & 1, (y >> 1) & 1);
                    unheld += !!(hw.fbz & MGL_FBZ_RGB_WMASK) != (y & 1);
                    break;
                case 3:
                    mgl_gr_render_buffer(&g_ctx, y & 1);
                    unheld += !!(hw.fbz & (1u << 14)) != (y & 1);
                    break;
                default:
                    mgl_gr_clip(&g_ctx, (FxU32)y, 0, 640, 480);
                    unheld += hw.clip[0] != (FxU32)y;
                    break;
                }
                sent += g_ncall;
                bad += g_ctx.gr.fbz != hw.fbz;
                bad += g_ctx.gr.depth_mask != !!(hw.fbz & MGL_FBZ_AUX_WMASK);
            }
        }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(unheld, 0);
    CHECK(sent > 1000 && sent < 4 * 4000, "some calls were sent, many skipped as cached");
}

TEST(t_validates_counter)
{
    FxU32 v0;
    ctx_open(640, 480, GR_ORIGIN_UPPER_LEFT, 2);
    v0 = mgl_stats.validates;
    validate();
    CHECK_EQ_U(mgl_stats.validates, v0 + 1);          /* the combine and the hint went out */
    validate();
    CHECK_EQ_U(mgl_stats.validates, v0 + 1);          /* nothing sent: not counted */
    CHECK_EQ_U(g_ctx.dirty, 0);
}

MUNIT_MAIN("minigl clipwin (WP4)", {
    RUN(t_open_state);
    RUN(t_clip_viewport);
    RUN(t_clip_lower_left);
    RUN(t_clip_edges);
    RUN(t_clip_empty_and_large);
    RUN(t_cull);
    RUN(t_depth_test);
    RUN(t_colour_mask_side_effect);
    RUN(t_restore_after_clears);
    RUN(t_render_buffer);
    RUN(t_fbz_random_walk);
    RUN(t_validates_counter);
})
