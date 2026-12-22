/* test_minigl_combine.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/src/combine.c, and of
 * the texture half of state.c's mgl_validate: GL 1.1's texture environment on the Voodoo 2's
 * colour path (WP4 of voodoo-cleanroom/docs/v2-minigl-plan.md, section 4.6 and the review's
 * item 2; clean-room lane, 2026-12-22). The table is GL 1.1's until Q8 is observed.
 *
 * Asserted, each against the value the bug would give:
 *   - every texenv x base format, on one unit and on two, on either TMU assignment, DRAWS
 *     GL 1.1's colour and alpha: a small model of the TMU chain and the FBI combine (Glide's
 *     documented functions and factors) evaluates the arguments mgl_combine returns, with
 *     texels a TMU without a unit must never read, against GL's formulas (env colour 0);
 *   - only pairs with a GL_DECAL over RGBA can fall back (logged) to unit 0 alone, and the
 *     fallback draws exactly unit 0;
 *   - the arguments of the cases that matter, exactly: colour only (not grSstWinOpen's
 *     SCALE_OTHER/ITERATED combine), MODULATE, REPLACE, Quake II's world (REPLACE on TMU0
 *     times the MODULATE lightmap on TMU1), GLQuake's BLEND over a luminance lightmap, DECAL;
 *   - the vertex parameters (paramMask): colour only RGB|A; MODULATE RGB|A|WFBI|ST0; REPLACE
 *     A|WFBI|ST0; Quake II's world A|WFBI|ST0|ST1 - ST1 kept only under the ST_DIFF_TMU1
 *     hint, which state.c sends with the same value (a static assertion holds them together);
 *     no W0 or W1;
 *   - two units on one TMU, a TMU outside 0..1, an unknown environment or base: logged, drawn
 *     as unit 0 alone, colour only, MODULATE and RGBA;
 *   - through mgl_validate: GL_TEXTURE_2D off on unit 0 gives the colour-only combine (Quake
 *     II's R_PolyBlend, Draw_Fill, beams), on unit 1 it is a combine input of its own, a unit
 *     whose texture is not ready draws as off, c->xf.tmu names each drawn unit's TMU (never
 *     both the same), the STW hint goes out once per context before the first combine, and a
 *     settled state sends nothing;
 *   - a glBegin that changes nothing the combine reads rebuilds nothing (the review of
 *     2026-12-22): tex.c is still asked once per enabled unit (its answer stamps the TMU block
 *     with the frame), but c->xf.tmu, poisoned between two such validates, stays poisoned -
 *     the old code zeroed, refilled and byte-compared the inputs and rewrote c->xf.tmu at
 *     every glBegin. A TEX bit, a readiness that changes either way and an input changed
 *     without its bit each still rebuild.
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

_Static_assert(COMBINE_STW_HINT == STATE_STW_HINT,
               "combine.c computes the vertex parameters under the hint state.c sends");

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

/* ==========================================================================================
 * the Glide calls state.c makes, recorded as text
 * ========================================================================================== */
#define MAXCALLS 256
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

static int first(const char *prefix)
{
    int i;
    for (i = 0; i < g_ncall && i < MAXCALLS; i++)
        if (strncmp(g_call[i], prefix, strlen(prefix)) == 0)
            return i;
    return -1;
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

/* tex.c's side: which units are ready */
static int g_ready[MGL_UNITS], g_ready_calls[MGL_UNITS];
int mgl_tex_ready(MglCtx *c, int unit)
{
    (void)c;
    g_ready_calls[unit]++;
    return g_ready[unit];
}
static int g_syncs;
void mgl_pkt_sync(MglCtx *c) { (void)c; g_syncs++; }

static MglCtx g_ctx;

static void ctx_new(void)
{
    memset(&g_ctx, 0, sizeof g_ctx);
    g_ctx.magic = MGL_CTX_MAGIC;
    g_ctx.wg.width = 640;
    g_ctx.wg.height = 480;
    g_ctx.wg.origin = GR_ORIGIN_UPPER_LEFT;
    g_ctx.wg.color_buffers = 2;
    g_ctx.wg.ntmu = 2;
    g_ctx.vx.prim = MGL_PRIM_NONE;
    g_ctx.tx.unit[0].tmu = 0;
    g_ctx.tx.unit[0].base = GL_RGB;
    g_ctx.tx.unit[1].tmu = 1;
    g_ctx.tx.unit[1].base = GL_RGB;
    mgl_cur = &g_ctx;
    mgl_gr_reset(&g_ctx);
    mgl_state_init(&g_ctx);
    mgl_matrix_init(&g_ctx, 640, 480);
    memset(g_ready, 0, sizeof g_ready);
    memset(g_ready_calls, 0, sizeof g_ready_calls);
    g_ncall = 0;
}

/* ==========================================================================================
 * a model of what the arguments draw: per channel, TMU1 -> TMU0 -> the FBI
 * ========================================================================================== */
typedef struct { double c, a; } Px;   /* one colour channel and alpha, 0..1 */

static double m_fn(FxI32 fn, double local, double local_alpha, double other, double f)
{
    switch (fn) {
    case GR_COMBINE_FUNCTION_ZERO:                                    return 0.0;
    case GR_COMBINE_FUNCTION_LOCAL:                                   return local;
    case GR_COMBINE_FUNCTION_LOCAL_ALPHA:                             return local_alpha;
    case GR_COMBINE_FUNCTION_SCALE_OTHER:                             return other * f;
    case GR_COMBINE_FUNCTION_SCALE_OTHER_ADD_LOCAL:                   return other * f + local;
    case GR_COMBINE_FUNCTION_SCALE_OTHER_ADD_LOCAL_ALPHA:             return other * f + local_alpha;
    case GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL:                 return (other - local) * f;
    case GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL:       return (other - local) * f + local;
    case GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL_ALPHA: return (other - local) * f + local_alpha;
    case GR_COMBINE_FUNCTION_SCALE_MINUS_LOCAL_ADD_LOCAL:             return -local * f + local;
    case GR_COMBINE_FUNCTION_SCALE_MINUS_LOCAL_ADD_LOCAL_ALPHA:       return -local * f + local_alpha;
    default:                                                          return NAN;
    }
}

/* a TMU's factor: LOCAL is the texel (its colour, or its alpha in the alpha unit),
   OTHER_ALPHA the upstream alpha, LOCAL_ALPHA the texel's alpha; bit 3 = one minus */
static double m_tmu_factor(FxI32 f, Px local, Px other, int alpha_unit)
{
    double v;
    switch (f & 7) {
    case GR_COMBINE_FACTOR_ZERO:        v = 0.0; break;
    case GR_COMBINE_FACTOR_LOCAL:       v = alpha_unit ? local.a : local.c; break;
    case GR_COMBINE_FACTOR_OTHER_ALPHA: v = other.a; break;
    case GR_COMBINE_FACTOR_LOCAL_ALPHA: v = local.a; break;
    default:                            v = NAN; break;
    }
    return (f & 8) ? 1.0 - v : v;
}

static Px m_tmu(const FxI32 tc[6], Px texel, Px other)
{
    Px o;
    o.c = m_fn(tc[0], texel.c, texel.a, other.c, m_tmu_factor(tc[1], texel, other, 0));
    o.a = m_fn(tc[2], texel.a, texel.a, other.a, m_tmu_factor(tc[3], texel, other, 1));
    if (tc[4])
        o.c = 1.0 - o.c;
    if (tc[5])
        o.a = 1.0 - o.a;
    return o;
}

/* the FBI: local ITERATED is (Cf, Af), CONSTANT the constant colour (white after
   grSstWinOpen); other ITERATED, TEXTURE (TMU0's output) or CONSTANT */
static Px m_fbi(const MglCombineOut *o, Px frag, Px tex)
{
    Px white = { 1.0, 1.0 }, l, ot, r;
    double f, v;
    l = o->cc[2] == GR_COMBINE_LOCAL_ITERATED ? frag : white;
    ot = o->cc[3] == GR_COMBINE_OTHER_ITERATED ? frag : o->cc[3] == GR_COMBINE_OTHER_TEXTURE ? tex : white;
    switch (o->cc[1] & 7) {
    case GR_COMBINE_FACTOR_ZERO:          v = 0.0; break;
    case GR_COMBINE_FACTOR_LOCAL:         v = l.c; break;
    case GR_COMBINE_FACTOR_OTHER_ALPHA:   v = ot.a; break;
    case GR_COMBINE_FACTOR_LOCAL_ALPHA:   v = l.a; break;
    case GR_COMBINE_FACTOR_TEXTURE_ALPHA: v = tex.a; break;
    case GR_COMBINE_FACTOR_TEXTURE_RGB:   v = tex.c; break;
    default:                              v = NAN; break;
    }
    f = (o->cc[1] & 8) ? 1.0 - v : v;
    r.c = m_fn(o->cc[0], l.c, l.a, ot.c, f);
    if (o->cc[4])
        r.c = 1.0 - r.c;
    l = o->ac[2] == GR_COMBINE_LOCAL_ITERATED ? frag : white;
    ot = o->ac[3] == GR_COMBINE_OTHER_ITERATED ? frag : o->ac[3] == GR_COMBINE_OTHER_TEXTURE ? tex : white;
    switch (o->ac[1] & 7) {
    case GR_COMBINE_FACTOR_ZERO:          v = 0.0; break;
    case GR_COMBINE_FACTOR_LOCAL:         v = l.a; break;
    case GR_COMBINE_FACTOR_OTHER_ALPHA:   v = ot.a; break;
    case GR_COMBINE_FACTOR_LOCAL_ALPHA:   v = l.a; break;
    case GR_COMBINE_FACTOR_TEXTURE_ALPHA: v = tex.a; break;
    default:                              v = NAN; break;
    }
    f = (o->ac[1] & 8) ? 1.0 - v : v;
    r.a = m_fn(o->ac[0], l.a, l.a, ot.a, f);
    if (o->ac[4])
        r.a = 1.0 - r.a;
    return r;
}

/* the pixel the arguments draw: texel[t] is what TMU t samples */
static Px m_draw(const MglCombineOut *o, Px frag, const Px texel[2])
{
    Px none = { 0.0, 0.0 }, t1 = m_tmu(o->tc[1], texel[1], none), t0 = m_tmu(o->tc[0], texel[0], t1);
    return m_fbi(o, frag, t0);
}

/* GL 1.1, section 3.8.5, with the environment colour (0, 0, 0, 0); a DECAL GL leaves
   undefined changes nothing (what mglx draws, logged) */
static Px gl_env(GLenum env, GLenum base, Px f, Px t)
{
    Px r = f;
    int lum = base == GL_LUMINANCE || base == GL_LUMINANCE_ALPHA, rgb = base == GL_RGB ||
              base == GL_COLOR_INDEX, rgba = base == GL_RGBA, alpha = base == GL_ALPHA,
              inten = base == GL_INTENSITY;
    double has_a = base == GL_ALPHA || base == GL_LUMINANCE_ALPHA || base == GL_RGBA;
    switch (env) {
    case GL_REPLACE:
        if (!alpha)
            r.c = t.c;
        if (has_a || inten)
            r.a = t.a;
        break;
    case GL_MODULATE:
        if (!alpha)
            r.c = f.c * t.c;
        if (has_a || inten)
            r.a = f.a * t.a;
        break;
    case GL_DECAL:
        if (rgb)
            r.c = t.c;
        else if (rgba)
            r.c = f.c * (1.0 - t.a) + t.c * t.a;
        break;
    case GL_BLEND:
        if (lum || rgb || rgba || inten)
            r.c = f.c * (1.0 - t.c);
        if (inten)
            r.a = f.a * (1.0 - t.a);
        else if (has_a)
            r.a = f.a * t.a;
        break;
    }
    return r;
}

static FxU32 g_rng = 12345u;
static double rnd(void)
{
    g_rng = g_rng * 1103515245u + 12345u;
    return 0.05 + 0.9 * (double)((g_rng >> 8) & 0xffff) / 65535.0;
}

static const GLenum BASES[] = { GL_ALPHA, GL_LUMINANCE, GL_LUMINANCE_ALPHA, GL_INTENSITY, GL_RGB,
                                GL_RGBA, GL_COLOR_INDEX };
static const GLenum ENVS[] = { GL_REPLACE, GL_MODULATE, GL_DECAL, GL_BLEND };

static MglCombineIn cin(int t0, GLenum e0, GLenum b0, FxI32 m0, int t1, GLenum e1, GLenum b1, FxI32 m1)
{
    MglCombineIn in;
    memset(&in, 0, sizeof in);
    in.tex[0] = t0, in.env[0] = e0, in.base[0] = b0, in.tmu[0] = m0;
    in.tex[1] = t1, in.env[1] = e1, in.base[1] = b1, in.tmu[1] = m1;
    return in;
}

/* the result of `in`, against GL for the units in `use` (bit u: unit u applied); 1 = equal
   on every sample */
static int draws_gl(const MglCombineIn *in, const MglCombineOut *o, int use)
{
    int s, u;
    for (s = 0; s < 6; s++) {
        Px frag = { rnd(), rnd() }, tx[2], texel[2], want = frag, got;
        for (u = 0; u < 2; u++) {
            tx[u].c = rnd();
            tx[u].a = in->base[u] == GL_INTENSITY ? tx[u].c : rnd();
        }
        /* a TMU no drawn unit uses holds a texel nobody may read */
        texel[0].c = texel[1].c = 7.0;
        texel[0].a = texel[1].a = 9.0;
        for (u = 0; u < 2; u++)
            if (use & (1 << u))
                texel[in->tmu[u]] = tx[u];
        for (u = 0; u < 2; u++)
            if (use & (1 << u))
                want = gl_env(in->env[u], in->base[u], want, tx[u]);
        got = m_draw(o, frag, texel);
        /* 1e-6: the two orders of evaluation may differ in the last bits (24 of them on an
           x87 at PC24); a wrong formula is off by at least 0.05 * 0.05 here, a texel read
           from an unused TMU by more than 1 */
        if (!(fabs(got.c - want.c) < 1e-6 && fabs(got.a - want.a) < 1e-6))
            return 0;
    }
    return 1;
}

static int is_decal_rgba(GLenum env, GLenum base)
{
    return env == GL_DECAL && base == GL_RGBA;
}

/* ==========================================================================================
 * the tests
 * ========================================================================================== */

TEST(t_every_environment_draws_gl)
{
    unsigned b0, e0, b1, e1;
    int a, n = 0, fallbacks = 0, bad = 0, bad_fallback = 0, stray = 0;
    for (b0 = 0; b0 < 7; b0++)
        for (e0 = 0; e0 < 4; e0++) {
            /* one unit, on either TMU, as unit 0 or unit 1 */
            for (a = 0; a < 4; a++) {
                MglCombineIn in = a < 2 ? cin(1, ENVS[e0], BASES[b0], a, 0, 0, 0, 0)
                                        : cin(0, 0, 0, 0, 1, ENVS[e0], BASES[b0], a - 2);
                MglCombineOut o;
                int use = a < 2 ? 1 : 2, u = a < 2 ? 0 : 1;
                mgl_combine(&in, &o);
                n++;
                if (!draws_gl(&in, &o, use))
                    bad++, fprintf(stderr, "    one unit: env 0x%x base 0x%x tmu %d\n",
                                   ENVS[e0], BASES[b0], in.tmu[u]);
                if (o.tmus & ~(1u << in.tmu[u]))
                    stray++;
            }
            /* two units, both TMU assignments */
            for (b1 = 0; b1 < 7; b1++)
                for (e1 = 0; e1 < 4; e1++)
                    for (a = 0; a < 2; a++) {
                        MglCombineIn in = cin(1, ENVS[e0], BASES[b0], a, 1, ENVS[e1], BASES[b1], 1 - a);
                        MglCombineOut o;
                        n++;
                        mgl_combine(&in, &o);
                        if (draws_gl(&in, &o, 3))
                            continue;
                        fallbacks++;
                        if (!draws_gl(&in, &o, 1))
                            bad++, fprintf(stderr, "    pair: 0x%x/0x%x then 0x%x/0x%x\n",
                                           ENVS[e0], BASES[b0], ENVS[e1], BASES[b1]);
                        if (!is_decal_rgba(ENVS[e0], BASES[b0]) &&
                            !is_decal_rgba(ENVS[e1], BASES[b1]))
                            bad_fallback++;
                    }
        }
    CHECK_EQ_I(n, 7 * 4 * 4 + 7 * 4 * 7 * 4 * 2);
    CHECK_EQ_I(bad, 0);            /* everything draws GL, or unit 0 alone after a fallback */
    CHECK_EQ_I(bad_fallback, 0);   /* only a DECAL over RGBA can make a pair inexpressible */
    CHECK_EQ_I(stray, 0);          /* no TMU without a unit takes part */
    CHECK(fallbacks > 0 && fallbacks < 7 * 4 * 2 * 2 * 4, "some DECAL pairs fall back, not all");
}

TEST(t_colour_only)
{
    MglCombineIn in = cin(0, GL_MODULATE, GL_RGB, 0, 0, GL_MODULATE, GL_RGB, 1);
    MglCombineOut o;
    int t;
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.cc[0], GR_COMBINE_FUNCTION_LOCAL);
    CHECK_EQ_I(o.cc[1], GR_COMBINE_FACTOR_NONE);
    CHECK_EQ_I(o.cc[2], GR_COMBINE_LOCAL_ITERATED);
    CHECK_EQ_I(o.cc[3], GR_COMBINE_OTHER_NONE);
    CHECK_EQ_I(o.cc[4], 0);
    CHECK_EQ_I(o.ac[0], GR_COMBINE_FUNCTION_LOCAL);
    CHECK_EQ_I(o.ac[2], GR_COMBINE_LOCAL_ITERATED);
    /* not grSstWinOpen's combine, which takes "other" from the texture path's iterator */
    CHECK(o.cc[0] != GR_COMBINE_FUNCTION_SCALE_OTHER, "not SCALE_OTHER");
    for (t = 0; t < 2; t++) {
        CHECK_EQ_I(o.tc[t][0], GR_COMBINE_FUNCTION_ZERO);
        CHECK_EQ_I(o.tc[t][2], GR_COMBINE_FUNCTION_ZERO);
    }
    CHECK_EQ_U(o.tmus, 0);
    CHECK_EQ_U(o.pmask, MGL_PKT3_P_RGB | MGL_PKT3_P_A);
}

TEST(t_modulate_and_replace)
{
    MglCombineIn in = cin(1, GL_MODULATE, GL_RGB, 0, 0, 0, 0, 0);
    MglCombineOut o;
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.tc[0][0], GR_COMBINE_FUNCTION_LOCAL);
    CHECK_EQ_I(o.tc[0][2], GR_COMBINE_FUNCTION_ZERO);    /* an RGB texture's alpha is unused */
    CHECK_EQ_I(o.cc[0], GR_COMBINE_FUNCTION_SCALE_OTHER);
    CHECK_EQ_I(o.cc[1], GR_COMBINE_FACTOR_LOCAL);
    CHECK_EQ_I(o.cc[2], GR_COMBINE_LOCAL_ITERATED);
    CHECK_EQ_I(o.cc[3], GR_COMBINE_OTHER_TEXTURE);
    CHECK_EQ_I(o.ac[0], GR_COMBINE_FUNCTION_LOCAL);
    CHECK_EQ_U(o.tmus, 1);
    CHECK_EQ_U(o.pmask, MGL_PKT3_P_RGB | MGL_PKT3_P_A | MGL_PKT3_P_WFBI | MGL_PKT3_P_ST0);
    CHECK(!(o.pmask & MGL_PKT3_P_W0), "no W of its own for TMU0 (no W_DIFF hint)");

    in = cin(1, GL_REPLACE, GL_RGB, 0, 0, 0, 0, 0);
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.cc[0], GR_COMBINE_FUNCTION_SCALE_OTHER);
    CHECK_EQ_I(o.cc[1], GR_COMBINE_FACTOR_ONE);
    CHECK_EQ_I(o.cc[2], GR_COMBINE_LOCAL_NONE);
    CHECK_EQ_I(o.cc[3], GR_COMBINE_OTHER_TEXTURE);
    CHECK_EQ_U(o.pmask, MGL_PKT3_P_A | MGL_PKT3_P_WFBI | MGL_PKT3_P_ST0);
    CHECK(!(o.pmask & MGL_PKT3_P_RGB), "REPLACE iterates no colour");

    in = cin(1, GL_REPLACE, GL_RGBA, 0, 0, 0, 0, 0);
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.tc[0][2], GR_COMBINE_FUNCTION_LOCAL);
    CHECK_EQ_I(o.ac[0], GR_COMBINE_FUNCTION_SCALE_OTHER);
    CHECK_EQ_I(o.ac[3], GR_COMBINE_OTHER_TEXTURE);
    CHECK_EQ_U(o.pmask, MGL_PKT3_P_WFBI | MGL_PKT3_P_ST0);
}

TEST(t_quake2_world)
{
    /* unit 0 the wall texture (paletted: RGB) REPLACE on TMU0, unit 1 the lightmap MODULATE */
    MglCombineIn in = cin(1, GL_REPLACE, GL_COLOR_INDEX, 0, 1, GL_MODULATE, GL_RGB, 1);
    MglCombineOut o;
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.tc[1][0], GR_COMBINE_FUNCTION_LOCAL);          /* the lightmap */
    CHECK_EQ_I(o.tc[0][0], GR_COMBINE_FUNCTION_SCALE_OTHER);    /* times the wall */
    CHECK_EQ_I(o.tc[0][1], GR_COMBINE_FACTOR_LOCAL);
    CHECK_EQ_I(o.tc[0][4], 0);
    CHECK_EQ_I(o.tc[1][4], 0);
    CHECK_EQ_I(o.cc[1], GR_COMBINE_FACTOR_ONE);                 /* no vertex colour */
    CHECK_EQ_I(o.cc[3], GR_COMBINE_OTHER_TEXTURE);
    CHECK_EQ_U(o.tmus, 3);
    CHECK_EQ_U(o.pmask, MGL_PKT3_P_A | MGL_PKT3_P_WFBI | MGL_PKT3_P_ST0 | MGL_PKT3_P_ST1);
    /* the bug: without ST_DIFF_TMU1 Glide drops TMU1's s/t and the lightmap reads the wall's */
    CHECK(o.pmask & MGL_PKT3_P_ST1, "TMU1 keeps its own s and t");
    CHECK(!(o.pmask & (MGL_PKT3_P_W0 | MGL_PKT3_P_W1)), "no per-TMU W");

    /* the other TMU assignment draws the same product */
    in = cin(1, GL_REPLACE, GL_COLOR_INDEX, 1, 1, GL_MODULATE, GL_RGB, 0);
    mgl_combine(&in, &o);
    CHECK_EQ_U(o.tmus, 3);
    CHECK(draws_gl(&in, &o, 3), "wall x lightmap with the units swapped over the TMUs");
}

TEST(t_glquake_blend_lightmap)
{
    /* GLQuake: the wall REPLACE, then GL_BLEND over an L8 lightmap: C = Ct (1 - L) */
    MglCombineIn in = cin(1, GL_REPLACE, GL_RGB, 0, 1, GL_BLEND, GL_LUMINANCE, 1);
    MglCombineOut o;
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.tc[1][0], GR_COMBINE_FUNCTION_LOCAL);
    CHECK_EQ_I(o.tc[1][4], 1);                                  /* 1 - L from TMU1 */
    CHECK_EQ_I(o.tc[0][1], GR_COMBINE_FACTOR_LOCAL);
    CHECK(draws_gl(&in, &o, 3), "Ct (1 - L)");
    /* the lightmap on TMU0 instead: its (1 - L) becomes the ONE_MINUS factor */
    in = cin(1, GL_REPLACE, GL_RGB, 1, 1, GL_BLEND, GL_LUMINANCE, 0);
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.tc[0][1], GR_COMBINE_FACTOR_ONE_MINUS_LOCAL);
    CHECK_EQ_I(o.tc[1][4], 0);
    CHECK(draws_gl(&in, &o, 3), "Ct (1 - L), swapped");
}

TEST(t_decal)
{
    MglCombineIn in = cin(1, GL_DECAL, GL_RGBA, 0, 0, 0, 0, 0);
    MglCombineOut o;
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.cc[0], GR_COMBINE_FUNCTION_BLEND);
    CHECK_EQ_I(o.cc[1], GR_COMBINE_FACTOR_TEXTURE_ALPHA);
    CHECK_EQ_I(o.cc[2], GR_COMBINE_LOCAL_ITERATED);
    CHECK_EQ_I(o.cc[3], GR_COMBINE_OTHER_TEXTURE);
    CHECK_EQ_I(o.ac[0], GR_COMBINE_FUNCTION_LOCAL);             /* alpha stays Af */
    CHECK_EQ_I(o.tc[0][2], GR_COMBINE_FUNCTION_LOCAL);          /* the texel's alpha comes through */
    CHECK_EQ_U(o.pmask, MGL_PKT3_P_RGB | MGL_PKT3_P_A | MGL_PKT3_P_WFBI | MGL_PKT3_P_ST0);
    /* DECAL over another unit's texel, the decal texture on TMU1: TMU0 blends by TMU1's alpha */
    in = cin(1, GL_REPLACE, GL_RGB, 0, 1, GL_DECAL, GL_RGBA, 1);
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.tc[0][0], GR_COMBINE_FUNCTION_BLEND);
    CHECK_EQ_I(o.tc[0][1], GR_COMBINE_FACTOR_OTHER_ALPHA);
    CHECK_EQ_I(o.tc[1][2], GR_COMBINE_FUNCTION_LOCAL);
    CHECK(draws_gl(&in, &o, 3), "decal over a texel, decal on TMU1");
    in = cin(1, GL_REPLACE, GL_RGB, 1, 1, GL_DECAL, GL_RGBA, 0);
    mgl_combine(&in, &o);
    CHECK_EQ_I(o.tc[0][1], GR_COMBINE_FACTOR_ONE_MINUS_LOCAL_ALPHA);
    CHECK(draws_gl(&in, &o, 3), "decal over a texel, decal on TMU0");
}

TEST(t_refused)
{
    MglCombineIn in;
    MglCombineOut o, alone;
    FxU32 u0;

    /* both units on TMU0: unit 1 is dropped, loudly */
    u0 = mgl_stats.unsupported;
    in = cin(1, GL_MODULATE, GL_RGB, 0, 1, GL_MODULATE, GL_RGB, 0);
    mgl_combine(&in, &o);
    CHECK(mgl_stats.unsupported > u0, "two units on one TMU is logged");
    CHECK_EQ_U(o.tmus, 1);
    CHECK(draws_gl(&in, &o, 1), "drawn as unit 0 alone");

    /* a pair the chain cannot draw: (Cf Ct0) under a decal */
    u0 = mgl_stats.unsupported;
    in = cin(1, GL_MODULATE, GL_RGB, 0, 1, GL_DECAL, GL_RGBA, 1);
    mgl_combine(&in, &o);
    CHECK(mgl_stats.unsupported > u0, "an inexpressible pair is logged");
    CHECK(!draws_gl(&in, &o, 3) && draws_gl(&in, &o, 1), "unit 0 alone");
    in.tex[1] = 0;
    mgl_combine(&in, &alone);
    CHECK(memcmp(&o, &alone, sizeof o) == 0, "the same arguments as unit 0 alone");

    /* a TMU outside 0..1 */
    u0 = mgl_stats.unsupported;
    in = cin(1, GL_MODULATE, GL_RGB, 2, 0, 0, 0, 0);
    mgl_combine(&in, &o);
    CHECK(mgl_stats.unsupported > u0, "TMU 2 is logged");
    CHECK_EQ_U(o.tmus, 0);
    CHECK_EQ_I(o.cc[0], GR_COMBINE_FUNCTION_LOCAL);

    /* GL_ADD (not GL 1.1) draws as MODULATE; an unknown base as RGBA */
    u0 = mgl_stats.unsupported;
    in = cin(1, GL_ADD, GL_RGB, 0, 0, 0, 0, 0);
    mgl_combine(&in, &o);
    CHECK(mgl_stats.unsupported > u0, "GL_ADD is logged");
    in.env[0] = GL_MODULATE;
    CHECK(draws_gl(&in, &o, 1), "drawn as MODULATE");
    in = cin(1, GL_REPLACE, 0x1234, 0, 0, 0, 0, 0);
    mgl_combine(&in, &o);
    in.base[0] = GL_RGBA;
    CHECK(draws_gl(&in, &o, 1), "an unknown base draws as RGBA");

    /* DECAL on a luminance texture: GL 1.1 leaves it undefined - the unit changes nothing */
    u0 = mgl_stats.unsupported;
    in = cin(1, GL_DECAL, GL_LUMINANCE, 0, 0, 0, 0, 0);
    mgl_combine(&in, &o);
    CHECK(mgl_stats.unsupported > u0, "logged");
    CHECK_EQ_U(o.tmus, 0);
    CHECK_EQ_U(o.pmask, MGL_PKT3_P_RGB | MGL_PKT3_P_A);
}

TEST(t_pmask_follows_glide)
{
    unsigned b0, e0, b1, e1;
    int a, wrong = 0;
    for (b0 = 0; b0 < 7; b0++)
        for (e0 = 0; e0 < 4; e0++)
            for (b1 = 0; b1 < 7; b1++)
                for (e1 = 0; e1 < 4; e1++)
                    for (a = 0; a < 2; a++) {
                        MglCombineIn in = cin(1, ENVS[e0], BASES[b0], a, 1, ENVS[e1], BASES[b1], 1 - a);
                        MglCombineOut o;
                        FxU32 want = 0;
                        mgl_combine(&in, &o);
                        if (o.tmus)
                            want |= MGL_PKT3_P_WFBI;
                        if (o.tmus & 1)
                            want |= MGL_PKT3_P_ST0;
                        if (o.tmus & 2)
                            want |= MGL_PKT3_P_ST1;
                        if (o.cc[2] == GR_COMBINE_LOCAL_ITERATED || o.cc[3] == GR_COMBINE_OTHER_ITERATED)
                            want |= MGL_PKT3_P_RGB;
                        if (o.ac[2] == GR_COMBINE_LOCAL_ITERATED || o.ac[3] == GR_COMBINE_OTHER_ITERATED)
                            want |= MGL_PKT3_P_A;
                        wrong += o.pmask != want;
                    }
    CHECK_EQ_I(wrong, 0);
}

/* ---- through state.c's mgl_validate ---- */

static const char *combine_call(const FxI32 v[5], int color)
{
    static char s[96];
    snprintf(s, sizeof s, "%s(%d,%d,%d,%d,%d)", color ? "grColorCombine" : "grAlphaCombine",
             v[0], v[1], v[2], v[3], v[4]);
    return s;
}

TEST(t_validate_texture_enables)
{
    MglCombineIn in;
    MglCombineOut want;
    char hint[64];

    ctx_new();
    /* GL_TEXTURE_2D off on unit 0 (the default): colour only, and tex.c is not asked */
    mgl_validate(&g_ctx);
    in = cin(0, 0, 0, 0, 0, 0, 0, 0);
    mgl_combine(&in, &want);
    CHECK_EQ_I(ncalled(combine_call(want.cc, 1)), 1);
    CHECK_EQ_I(ncalled(combine_call(want.ac, 0)), 1);
    CHECK_EQ_I(first("grTexCombine"), -1);                   /* both TMUs already ZERO */
    CHECK_EQ_I(g_ready_calls[0], 0);
    CHECK_EQ_I(g_ctx.xf.tmu[0], -1);
    CHECK_EQ_I(g_ctx.xf.tmu[1], -1);
    snprintf(hint, sizeof hint, "grHints(%u,%u)", (unsigned)GR_HINT_STWHINT,
             (unsigned)GR_STWHINT_ST_DIFF_TMU1);
    CHECK_EQ_I(ncalled(hint), 1);
    CHECK(first("grHints") < first("grColorCombine"), "the hint before the first combine");
    CHECK_EQ_I(g_syncs > 0, 1);

    /* unit 0 on, ready: MODULATE RGB (GL's default environment) */
    g_ncall = 0;
    glEnable(GL_TEXTURE_2D);
    CHECK(g_ctx.dirty & MGL_DIRTY_TEX0, "a unit-0 enable dirties TEX0");
    CHECK(g_ctx.dirty & MGL_DIRTY_COMBINE, "and the combine");
    g_ready[0] = 1;
    mgl_validate(&g_ctx);
    in = cin(1, GL_MODULATE, GL_RGB, 0, 0, 0, 0, 0);
    mgl_combine(&in, &want);
    CHECK_EQ_I(ncalled(combine_call(want.cc, 1)), 1);
    CHECK_EQ_I(ncalled("grTexCombine(0,1,0,0,0,0,0)"), 1);
    CHECK_EQ_I(g_ctx.xf.tmu[0], 0);
    CHECK_EQ_I(g_ctx.xf.tmu[1], -1);
    CHECK_EQ_I(first("grHints"), -1);                        /* once per context */
    CHECK_EQ_I(g_ctx.dirty, 0);

    /* settled: nothing is sent */
    g_ncall = 0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ncall, 0);

    /* not ready: drawn as off (the colour-only combine again) */
    g_ready[0] = 0;
    g_ncall = 0;
    mgl_validate(&g_ctx);
    in = cin(0, 0, 0, 0, 0, 0, 0, 0);
    mgl_combine(&in, &want);
    CHECK_EQ_I(ncalled(combine_call(want.cc, 1)), 1);
    CHECK_EQ_I(ncalled("grTexCombine(0,0,0,0,0,0,0)"), 1);
    CHECK_EQ_I(g_ctx.xf.tmu[0], -1);

    /* unit 1: glEnable applies to the selected unit, which is its own combine input */
    g_ready[0] = g_ready[1] = 1;
    g_ctx.unit = 1;
    glEnable(GL_TEXTURE_2D);
    CHECK(g_ctx.gl.enables & MGL_EN_TEX1, "unit 1's enable");
    CHECK(g_ctx.dirty & MGL_DIRTY_TEX1, "dirties TEX1");
    glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)GL_MODULATE);
    g_ctx.unit = 0;
    glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)GL_REPLACE);
    CHECK_EQ_U(g_ctx.gl.texenv[0], GL_REPLACE);
    CHECK_EQ_U(g_ctx.gl.texenv[1], GL_MODULATE);
    g_ncall = 0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.tmu[0], 0);
    CHECK_EQ_I(g_ctx.xf.tmu[1], 1);
    CHECK_EQ_I(ncalled("grTexCombine(1,1,0,0,0,0,0)"), 1);
    CHECK_EQ_I(ncalled("grTexCombine(0,3,1,0,0,0,0)"), 1);
    CHECK(first("grTexCombine(1") < first("grTexCombine(0"), "upstream TMU first");

    /* both units on TMU0: unit 1 is not drawn, and no two units name one TMU */
    g_ctx.tx.unit[1].tmu = 0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.tmu[0], 0);
    CHECK_EQ_I(g_ctx.xf.tmu[1], -1);

    /* unit 0 off with unit 1 on: unit 1 alone, on TMU1 */
    g_ctx.tx.unit[1].tmu = 1;
    glDisable(GL_TEXTURE_2D);
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.tmu[0], -1);
    CHECK_EQ_I(g_ctx.xf.tmu[1], 1);

    /* a new context sends the hint again */
    ctx_new();
    mgl_validate(&g_ctx);
    CHECK_EQ_I(ncalled(hint), 1);
}

TEST(t_validate_skips_what_did_not_change)
{
    MglCombineIn in;
    MglCombineOut want;
    int i;
    ctx_new();
    glEnable(GL_TEXTURE_2D);
    g_ready[0] = 1;
    mgl_validate(&g_ctx);                        /* settles: MODULATE on TMU0 */
    CHECK_EQ_I(g_ctx.xf.tmu[0], 0);
    CHECK_EQ_I(g_ctx.xf.tmu[1], -1);
    CHECK_EQ_U(g_ctx.dirty, 0);

    /* Quake II's glBegin per polygon: nothing changed in between */
    g_ready_calls[0] = g_ready_calls[1] = 0;
    g_ncall = 0;
    g_ctx.xf.tmu[0] = 7;                         /* witnesses only a rebuild overwrites */
    g_ctx.xf.tmu[1] = 6;
    for (i = 0; i < 100; i++)
        mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ready_calls[0], 100);           /* the frame stamp, at every glBegin */
    CHECK_EQ_I(g_ready_calls[1], 0);             /* unit 1 is off: not asked */
    CHECK_EQ_I(g_ncall, 0);
    CHECK_EQ_I(g_ctx.xf.tmu[0], 7);              /* not rebuilt (the old code wrote 0) */
    CHECK_EQ_I(g_ctx.xf.tmu[1], 6);              /* (and -1) */
    CHECK_EQ_I(g_syncs > 100, 1);                /* mgl_pkt_sync still at every validate */

    /* a TEX bit with the same inputs (another RGB texture bound): rebuilt, nothing sent */
    g_ctx.dirty |= MGL_DIRTY_TEX0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.tmu[0], 0);
    CHECK_EQ_I(g_ctx.xf.tmu[1], -1);
    CHECK_EQ_I(g_ncall, 0);

    /* readiness lost with no dirty bit (no room on the TMU): rebuilt, drawn untextured */
    g_ready[0] = 0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.tmu[0], -1);
    CHECK_EQ_I(ncalled("grTexCombine(0,0,0,0,0,0,0)"), 1);
    /* a unit that does not draw is asked again at every glBegin, and drawn once it can be */
    g_ready_calls[0] = 0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ready_calls[0], 1);
    g_ncall = 0;
    g_ready[0] = 1;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.tmu[0], 0);
    CHECK_EQ_I(ncalled("grTexCombine(0,1,0,0,0,0,0)"), 1);

    /* an input changed without its dirty bit is still seen: each field is compared */
    g_ctx.xf.tmu[0] = 7;
    g_ctx.tx.unit[0].tmu = 1;                    /* (tex.c sets it at context creation) */
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.tmu[0], 1);
    g_ctx.xf.tmu[0] = 7;
    g_ctx.tx.unit[0].tmu = 0;
    mgl_validate(&g_ctx);
    CHECK_EQ_I(g_ctx.xf.tmu[0], 0);
    g_ctx.gl.texenv[0] = GL_REPLACE;
    g_ncall = 0;
    mgl_validate(&g_ctx);
    in = cin(1, GL_REPLACE, GL_RGB, 0, 0, 0, 0, 0);
    mgl_combine(&in, &want);
    CHECK_EQ_I(ncalled(combine_call(want.cc, 1)), 1);        /* REPLACE's colour combine */
    in = cin(1, GL_MODULATE, GL_RGB, 0, 0, 0, 0, 0);
    mgl_combine(&in, &want);
    CHECK_EQ_I(ncalled(combine_call(want.cc, 1)), 0);        /* not MODULATE's */
}

TEST(t_texenv)
{
    FxU32 u0;
    ctx_new();
    g_ctx.dirty = 0;
    glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)GL_DECAL);
    CHECK_EQ_U(g_ctx.gl.texenv[0], GL_DECAL);
    CHECK_EQ_U(g_ctx.dirty, MGL_DIRTY_COMBINE);
    g_ctx.dirty = 0;
    glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)GL_DECAL);
    CHECK_EQ_U(g_ctx.dirty, 0);                              /* no change, nothing dirty */
    u0 = mgl_stats.unsupported;
    glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)GL_ADD);
    glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, 2.5f);
    glTexEnvf(GL_TEXTURE_2D, GL_TEXTURE_ENV_MODE, (GLfloat)GL_REPLACE);
    glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_COLOR, 0.0f);
    CHECK_EQ_U(mgl_stats.unsupported, u0 + 4);
    CHECK_EQ_U(g_ctx.gl.texenv[0], GL_DECAL);                /* none of them changed it */
    CHECK_EQ_U(g_ctx.dirty, 0);
}

MUNIT_MAIN("minigl combine (WP4)", {
    RUN(t_every_environment_draws_gl);
    RUN(t_colour_only);
    RUN(t_modulate_and_replace);
    RUN(t_quake2_world);
    RUN(t_glquake_blend_lightmap);
    RUN(t_decal);
    RUN(t_refused);
    RUN(t_pmask_follows_glide);
    RUN(t_validate_texture_enables);
    RUN(t_validate_skips_what_did_not_change);
    RUN(t_texenv);
})
