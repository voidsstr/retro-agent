/* test_minigl_color.c - TRUE-SOURCE test of the fragment colour state in
 * voodoo-cleanroom/minigl/src/state.c: the alpha test and its 8-bit reference, and the
 * blend (WP4 of voodoo-cleanroom/docs/v2-minigl-plan.md, section 4.6 and the quality
 * reading's B8 and B9; clean-room lane, 2026-12-22). The reference is GL-exact (option D2's
 * rule) until Q10 shows 3dfx's own conversion.
 *
 * Asserted, each against the value the bug would give:
 *   - Quake II's glAlphaFunc(GL_GREATER, 0.666) sends grAlphaTestReferenceValue(169), not
 *     170: 0.666 is 169.83 on the 8-bit scale, alpha 170 (the mip-averaged edge of every
 *     grating) must pass, and round-to-nearest would drop it;
 *   - for GREATER, GEQUAL, LESS and LEQUAL, every 8-bit alpha 0..255 passes the Glide test
 *     exactly when it passes GL's comparison with v = 255 ref in single precision (the
 *     host FPU's double product rounded to a float: a model independent of state.c's
 *     integer code), for every k / 255.0f and the floats either side of it, for 0, 1, a
 *     denormal and 4000 random refs;
 *   - k / 255.0f is k for every function: GEQUAL 128 / 255.0f passes alpha 128, where the
 *     exact product (128.0000075) would ask for 129 and drop it;
 *   - EQUAL and NOTEQUAL use the nearest value: k / 255.0f matches alpha k;
 *   - glAlphaFunc clamps ref to 0..1 (NaN to 0), refuses a function that is not a
 *     comparison, and dirties nothing when nothing changes;
 *   - the alpha test off sends GR_CMP_ALWAYS and no reference; on again, the function and
 *     reference come back;
 *   - every GL 1.1 blend factor maps per B9 (DST_ALPHA is ONE and ONE_MINUS_DST_ALPHA ZERO:
 *     no alpha planes; SRC_ALPHA_SATURATE is 0xf); the alpha factors are ONE and ZERO;
 *     factors GL 1.1 refuses for a side (SRC_COLOR as a source) change nothing; blend off is
 *     ONE, ZERO; Quake II's SRC_ALPHA, ONE_MINUS_SRC_ALPHA is (1, 5, 4, 0);
 *   - nothing is sent twice: a settled state validates with no Glide call.
 */
#include <math.h>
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

void grAlphaBlendFunction(FxI32 a, FxI32 b, FxI32 c, FxI32 d) { rec("grAlphaBlendFunction(%d,%d,%d,%d)", a, b, c, d); }
void grAlphaCombine(FxI32 f, FxI32 x, FxI32 l, FxI32 o, FxBool i) { rec("grAlphaCombine(%d,%d,%d,%d,%d)", f, x, l, o, i); }
void grAlphaTestFunction(FxI32 f) { rec("grAlphaTestFunction(%d)", f); }
void grAlphaTestReferenceValue(FxU8 v) { rec("grAlphaTestReferenceValue(%d)", v); }
void grColorCombine(FxI32 f, FxI32 x, FxI32 l, FxI32 o, FxBool i) { rec("grColorCombine(%d,%d,%d,%d,%d)", f, x, l, o, i); }
void grColorMask(FxBool r, FxBool a) { rec("grColorMask(%d,%d)", r, a); }
void grCullMode(FxI32 m) { rec("grCullMode(%d)", m); }
void grDepthBufferFunction(FxI32 f) { rec("grDepthBufferFunction(%d)", f); }
void grDepthBufferMode(FxI32 m) { rec("grDepthBufferMode(%d)", m); }
void grDepthMask(FxBool e) { rec("grDepthMask(%d)", e); }
void grClipWindow(FxU32 a, FxU32 b, FxU32 c, FxU32 d) { rec("grClipWindow(%u,%u,%u,%u)", a, b, c, d); }
void grHints(FxU32 t, FxU32 h) { rec("grHints(%u,%u)", t, h); }
void grRenderBuffer(FxI32 b) { rec("grRenderBuffer(%d)", b); }
void grTexCombine(FxI32 t, FxI32 a, FxI32 b, FxI32 c, FxI32 d, FxBool e, FxBool f) { rec("grTexCombine(%d,%d,%d,%d,%d,%d,%d)", t, a, b, c, d, e, f); }

int mgl_tex_ready(MglCtx *c, int unit) { (void)c; (void)unit; return 0; }
void mgl_pkt_sync(MglCtx *c) { (void)c; }

static MglCtx g_ctx;

static void ctx_settled(void)
{
    memset(&g_ctx, 0, sizeof g_ctx);
    g_ctx.magic = MGL_CTX_MAGIC;
    g_ctx.wg.width = 640;
    g_ctx.wg.height = 480;
    g_ctx.wg.origin = GR_ORIGIN_UPPER_LEFT;
    g_ctx.wg.color_buffers = 2;
    g_ctx.wg.ntmu = 2;
    mgl_cur = &g_ctx;
    mgl_gr_reset(&g_ctx);
    mgl_state_init(&g_ctx);
    mgl_matrix_init(&g_ctx, 640, 480);
    mgl_validate(&g_ctx);
    g_ncall = 0;
}

/* the hardware's comparison: an 8-bit alpha against the 8-bit reference */
static int hw_pass(GLenum func, int a, int ref8)
{
    switch (func) {
    case GL_LESS:     return a < ref8;
    case GL_LEQUAL:   return a <= ref8;
    case GL_GREATER:  return a > ref8;
    case GL_GEQUAL:   return a >= ref8;
    case GL_EQUAL:    return a == ref8;
    case GL_NOTEQUAL: return a != ref8;
    case GL_NEVER:    return 0;
    default:          return 1;
    }
}

/* GL's: a / 255 against ref, as 255 ref in single precision - the double product is exact
   (a float times 255 fits 53 bits), and the conversion rounds it once, to nearest */
static int gl_pass(GLenum func, int a, float ref)
{
    volatile float vf = (float)(255.0 * (double)ref);
    double v = vf;
    switch (func) {
    case GL_LESS:    return a < v;
    case GL_LEQUAL:  return a <= v;
    case GL_GREATER: return a > v;
    case GL_GEQUAL:  return a >= v;
    default:         return -1;
    }
}

static const GLenum ORDERED[] = { GL_LESS, GL_LEQUAL, GL_GREATER, GL_GEQUAL };

/* how many of the 256 alphas the 8-bit reference gets wrong, summed over the 4 functions */
static int wrong_for(float ref)
{
    unsigned f;
    int a, bad = 0;
    for (f = 0; f < 4; f++) {
        int r8 = st_alpha_ref8(ORDERED[f], ref);
        for (a = 0; a < 256; a++)
            bad += hw_pass(ORDERED[f], a, r8) != gl_pass(ORDERED[f], a, ref);
    }
    return bad;
}

TEST(t_quake2_grating_edge)
{
    CHECK_EQ_I(st_alpha_ref8(GL_GREATER, 0.666f), 169);
    CHECK(st_alpha_ref8(GL_GREATER, 0.666f) != 170, "not round(169.83)");
    CHECK(hw_pass(GL_GREATER, 170, st_alpha_ref8(GL_GREATER, 0.666f)), "alpha 170 passes");
    CHECK(!hw_pass(GL_GREATER, 169, st_alpha_ref8(GL_GREATER, 0.666f)), "alpha 169 does not");
    CHECK_EQ_I(st_alpha_ref8(GL_GEQUAL, 0.666f), 170);   /* a >= 169.83: a >= 170 */
    CHECK_EQ_I(st_alpha_ref8(GL_LESS, 0.666f), 170);     /* a < 169.83: a < 170 */
    CHECK_EQ_I(st_alpha_ref8(GL_LEQUAL, 0.666f), 169);   /* a <= 169.83: a <= 169 */
    CHECK_EQ_I(st_alpha_ref8(GL_EQUAL, 0.666f), 170);    /* the nearest */

    /* through the GL calls and mgl_validate */
    ctx_settled();
    glEnable(GL_ALPHA_TEST);
    glAlphaFunc(GL_GREATER, 0.666f);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled("grAlphaTestFunction(4)"), 1);    /* GR_CMP_GREATER */
    CHECK_EQ_I(ncalled("grAlphaTestReferenceValue(169)"), 1);
    CHECK_EQ_I(ncalled("grAlphaTestReferenceValue(170)"), 0);
}

TEST(t_reference_every_function)
{
    int k, i, bad = 0, near_bad = 0, intent_bad = 0;
    FxU32 seed = 0x2468ace1u;
    for (k = 0; k <= 255; k++) {
        float r = (float)k / 255.0f, up = nextafterf(r, 2.0f);
        bad += wrong_for(r);
        near_bad += wrong_for(nextafterf(r, 0.0f));
        near_bad += wrong_for(up > 1.0f ? 1.0f : up);
        /* what the caller meant: k / 255 */
        intent_bad += st_alpha_ref8(GL_GEQUAL, r) != k;
        intent_bad += st_alpha_ref8(GL_LESS, r) != k;
        intent_bad += st_alpha_ref8(GL_GREATER, r) != k;
        intent_bad += st_alpha_ref8(GL_LEQUAL, r) != k;
    }
    for (i = 0; i < 4000; i++) {
        seed = seed * 1664525u + 1013904223u;
        bad += wrong_for((float)(seed >> 8) / 16777216.0f);
    }
    bad += wrong_for(0.0f) + wrong_for(1.0f) + wrong_for(1e-30f) + wrong_for(1e-40f) +
           wrong_for(0.5f / 255.0f) + wrong_for(254.5f / 255.0f) + wrong_for(0.666f) +
           wrong_for(0.25f) + wrong_for(0.5f);
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(near_bad, 0);
    CHECK_EQ_I(intent_bad, 0);

    /* the exact product of 128 / 255.0f is 128.0000075: exactness would ask for 129 */
    CHECK(255.0 * (double)(128.0f / 255.0f) > 128.0, "the float is a hair above 128 / 255");
    CHECK_EQ_I(st_alpha_ref8(GL_GEQUAL, 128.0f / 255.0f), 128);
    CHECK(st_alpha_ref8(GL_GEQUAL, 128.0f / 255.0f) != 129, "alpha 128 is not dropped");
    /* one float further up is past 128 for real: 129 */
    CHECK_EQ_I(st_alpha_ref8(GL_GEQUAL, nextafterf(128.0f / 255.0f, 1.0f)), 129);
    /* 0, 1 and the smallest refs */
    CHECK_EQ_I(st_alpha_ref8(GL_GEQUAL, 0.0f), 0);
    CHECK_EQ_I(st_alpha_ref8(GL_GREATER, 1.0f), 255);
    CHECK_EQ_I(st_alpha_ref8(GL_GEQUAL, 1e-40f), 1);     /* a denormal: a >= 0.0..: a >= 1 */
    CHECK_EQ_I(st_alpha_ref8(GL_GREATER, 1e-40f), 0);
    CHECK_EQ_I(st_alpha_ref8(GL_EQUAL, 1e-40f), 0);
}

TEST(t_equal)
{
    int k, bad = 0;
    for (k = 0; k <= 255; k++) {
        float r = (float)k / 255.0f;
        bad += st_alpha_ref8(GL_EQUAL, r) != k;
        bad += st_alpha_ref8(GL_NOTEQUAL, r) != k;
    }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(st_alpha_ref8(GL_EQUAL, 0.5f), 128);          /* 127.5: the half goes up */
    CHECK_EQ_I(st_alpha_ref8(GL_EQUAL, 0.25f / 255.0f), 0);
}

TEST(t_alpha_func_calls)
{
    FxU32 u0;
    ctx_settled();
    glAlphaFunc(GL_GEQUAL, 2.0f);
    CHECK(g_ctx.gl.alpha_ref == 1.0f, "clamped to 1");
    glAlphaFunc(GL_GEQUAL, -0.5f);
    CHECK(g_ctx.gl.alpha_ref == 0.0f, "clamped to 0");
    glAlphaFunc(GL_GEQUAL, NAN);
    CHECK(g_ctx.gl.alpha_ref == 0.0f, "NaN is 0");
    g_ctx.dirty = 0;
    glAlphaFunc(GL_GEQUAL, 0.0f);
    CHECK_EQ_U(g_ctx.dirty, 0);                           /* nothing changed */
    u0 = mgl_stats.unsupported;
    glAlphaFunc(GL_ZERO, 0.5f);
    glAlphaFunc(0x0208, 0.5f);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 2);
    CHECK_EQ_U(g_ctx.gl.alpha_func, GL_GEQUAL);
    CHECK_EQ_U(g_ctx.dirty, 0);
}

TEST(t_alpha_test_enable)
{
    ctx_settled();
    /* the test off (GL's default): nothing to send - grSstWinOpen left ALWAYS */
    glAlphaFunc(GL_GREATER, 0.666f);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(nprefix("grAlphaTest"), 0);
    glEnable(GL_ALPHA_TEST);
    CHECK(g_ctx.dirty & MGL_DIRTY_ALPHA, "the enable dirties ALPHA");
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled("grAlphaTestFunction(4)"), 1);
    CHECK_EQ_I(ncalled("grAlphaTestReferenceValue(169)"), 1);
    g_ncall = 0;
    glDisable(GL_ALPHA_TEST);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled("grAlphaTestFunction(7)"), 1);     /* ALWAYS */
    CHECK_EQ_I(nprefix("grAlphaTestReferenceValue"), 0);  /* the reference waits */
    g_ncall = 0;
    glEnable(GL_ALPHA_TEST);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled("grAlphaTestFunction(4)"), 1);
    CHECK_EQ_I(nprefix("grAlphaTestReferenceValue"), 0);  /* still 169 on the board */
    g_ncall = 0;
    glAlphaFunc(GL_LESS, 0.5f);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled("grAlphaTestFunction(1)"), 1);
    CHECK_EQ_I(ncalled("grAlphaTestReferenceValue(128)"), 1);   /* a < 127.5: a < 128 */
    g_ncall = 0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ncall, 0);
}

static FxI32 blend_src(GLenum f)
{
    ctx_settled();
    glEnable(GL_BLEND);
    glBlendFunc(f, GL_ZERO);
    mgl_validate(&g_ctx);
    return g_ctx.gr.blend[0];
}

static FxI32 blend_dst(GLenum f)
{
    ctx_settled();
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, f);
    mgl_validate(&g_ctx);
    return g_ctx.gr.blend[1];
}

TEST(t_blend_factors)
{
    FxU32 u0;
    CHECK_EQ_I(blend_src(GL_ZERO), GR_BLEND_ZERO);
    CHECK_EQ_I(blend_src(GL_ONE), GR_BLEND_ONE);
    CHECK_EQ_I(blend_src(GL_DST_COLOR), GR_BLEND_DST_COLOR);
    CHECK_EQ_I(blend_src(GL_ONE_MINUS_DST_COLOR), GR_BLEND_ONE_MINUS_DST_COLOR);
    CHECK_EQ_I(blend_src(GL_SRC_ALPHA), GR_BLEND_SRC_ALPHA);
    CHECK_EQ_I(blend_src(GL_ONE_MINUS_SRC_ALPHA), GR_BLEND_ONE_MINUS_SRC_ALPHA);
    CHECK_EQ_I(blend_src(GL_DST_ALPHA), GR_BLEND_ONE);               /* no alpha planes: 1 */
    CHECK_EQ_I(blend_src(GL_ONE_MINUS_DST_ALPHA), GR_BLEND_ZERO);
    CHECK(blend_src(GL_DST_ALPHA) != GR_BLEND_DST_ALPHA, "not the alpha plane Glide lacks here");
    CHECK_EQ_I(blend_src(GL_SRC_ALPHA_SATURATE), GR_BLEND_ALPHA_SATURATE);
    CHECK_EQ_I(blend_dst(GL_ZERO), GR_BLEND_ZERO);
    CHECK_EQ_I(blend_dst(GL_ONE), GR_BLEND_ONE);
    CHECK_EQ_I(blend_dst(GL_SRC_COLOR), GR_BLEND_SRC_COLOR);
    CHECK_EQ_I(blend_dst(GL_ONE_MINUS_SRC_COLOR), GR_BLEND_ONE_MINUS_SRC_COLOR);
    CHECK_EQ_I(blend_dst(GL_SRC_ALPHA), GR_BLEND_SRC_ALPHA);
    CHECK_EQ_I(blend_dst(GL_ONE_MINUS_SRC_ALPHA), GR_BLEND_ONE_MINUS_SRC_ALPHA);
    CHECK_EQ_I(blend_dst(GL_DST_ALPHA), GR_BLEND_ONE);
    CHECK_EQ_I(blend_dst(GL_ONE_MINUS_DST_ALPHA), GR_BLEND_ZERO);

    /* a factor GL 1.1 refuses on that side: logged, no change */
    ctx_settled();
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    u0 = mgl_stats.unsupported;
    g_ctx.dirty = 0;
    glBlendFunc(GL_SRC_COLOR, GL_ZERO);
    glBlendFunc(GL_ONE, GL_DST_COLOR);
    glBlendFunc(GL_ONE, GL_SRC_ALPHA_SATURATE);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 3);
    CHECK_EQ_U(g_ctx.gl.blend_src, GL_SRC_ALPHA);
    CHECK_EQ_U(g_ctx.gl.blend_dst, GL_ONE_MINUS_SRC_ALPHA);
    CHECK_EQ_U(g_ctx.dirty, 0);
}

TEST(t_blend_enable)
{
    ctx_settled();
    /* Quake II: SRC_ALPHA, ONE_MINUS_SRC_ALPHA with blending off sends nothing yet */
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(nprefix("grAlphaBlendFunction"), 0);
    glEnable(GL_BLEND);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled("grAlphaBlendFunction(1,5,4,0)"), 1);
    CHECK_EQ_I(ncalled("grAlphaBlendFunction(1,5,1,5)"), 0);      /* alpha factors ONE, ZERO */
    g_ncall = 0;
    glDisable(GL_BLEND);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled("grAlphaBlendFunction(4,0,4,0)"), 1);
    g_ncall = 0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ncall, 0);
    /* additive (GL_ONE, GL_ONE): Quake II's particles and flashes */
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled("grAlphaBlendFunction(4,4,4,0)"), 1);
}

MUNIT_MAIN("minigl color (WP4)", {
    RUN(t_quake2_grating_edge);
    RUN(t_reference_every_function);
    RUN(t_equal);
    RUN(t_alpha_func_calls);
    RUN(t_alpha_test_enable);
    RUN(t_blend_factors);
    RUN(t_blend_enable);
})
