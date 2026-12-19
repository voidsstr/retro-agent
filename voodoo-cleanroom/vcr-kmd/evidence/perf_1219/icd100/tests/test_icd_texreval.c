/* test_icd_texreval.c
 *
 * Guards voodoo-cleanroom ICD 0.1.100's RETROGL_TEXREVAL (fork retro3dfx-gl,
 * branch retro3dfx-texgen: src/mesa/drivers/glide/fxtexreval.h, wired in
 * fxdd.c fxDDUpdateDDPointers / fxtr_build_segments, fxtris.c fxRunPipeline,
 * every texture hook in fxddtex.c (FXTR_TOUCH), fxvb.c fxCheckTexSizes,
 * fxsetup.c and fxapi.c).
 *
 * Mesa raises _NEW_TEXTURE for texture state the fx driver never reads -
 * glTexGen's planes, which DOOM 3's ARB path sets for every surface it lights,
 * and glActiveTexture at every unit switch - and fxRunPipeline answered every
 * texture bit with all three of its validations: fxCheckIsInHardware (the
 * hardware check and the DOOM 3 classifier), fxDDChooseRenderState and
 * fxChooseVertexState. 0.1.100 runs none of them for a texture bit whose
 * update changed nothing they read.
 *
 * TRUE SOURCE when this checkout's fork clone carries fxtexreval.h, else the
 * pinned byte-identical copy fxtexreval_pin.h beside this file.
 * tests/python/test_icd_texreval_source.py keeps the two equal, checks that
 * the trigger and hold masks below are the ones the ICD compiles (fxdrv.h,
 * fxdd.c, Mesa's mtypes.h) and checks the wiring.
 *
 * What it proves:
 *   - with the switch off (clean = 0) every validation runs exactly when 0.1.99
 *     ran it;
 *   - an update is clean only with a copy taken, no texture setup pending, no
 *     texture hook since the copy and the state equal to the copy; and a bit
 *     that waited in new_gl_state (a glClear, a dropped draw) is clean at the
 *     pipeline only while no hook and no setup have come since;
 *   - the copy compares and takes exactly its segments, aligned or not;
 *   - THE MODEL: fxRunPipeline as 0.1.99 ran it and as 0.1.100 runs it, fed the
 *     same GL calls. The model GL state is made of parts that each raise their
 *     real Mesa bit, and each validation reads the parts the 0.1.100 audit
 *     found it reads (fxdd.c fx_check_IsInHardware / fxd3_classify /
 *     fxcfReady, fxtris.c fxDDChooseRenderState, fxvb.c fxChooseVertexState).
 *     It carries the software fallback and its exit (fxCheckIsInHardware runs
 *     both choosers there), the classifier's early return (no texture setup,
 *     nothing drawn), the texture setup's STW-hint reset (fxsetup.c), the cube
 *     binner leaving a texture setup pending (fxcube.c fxcfRenderFinish),
 *     fxCheckTexSizes's projective format, a palette (raises _NEW_PIXEL, not
 *     _NEW_TEXTURE) both shared and behind a texture object, and a program bit
 *     that changes a derived texture field. Long random streams: after every
 *     draw both pipelines hold the same outputs and the same pending setup;
 *   - the model can fail: without the holds, without fxCheckTexSizes's hold,
 *     without the hardware check pulling the other two along, ignoring a
 *     pending setup, ignoring the hook stamp, with a copy that covers nothing,
 *     trusting the update's verdict at the pipeline, or not checking the copy
 *     at a program or texture-matrix update, it finds a divergence. The last
 *     two are holes this model found in the rule as first written: glTexGen,
 *     glClear, glColorTable on the bound texture, draw (_NEW_PIXEL reaches the
 *     palette hook, whose pending setup resets the STW hint); and a program
 *     bind that changes _ReallyEnabled (main/state.c rewrites the derived
 *     texture fields under _NEW_PROGRAM and _NEW_TEXTURE_MATRIX too) after
 *     which the validations run, and then a texture bit that puts the
 *     attributes back as the copy holds them;
 *   - it saves: on a DOOM 3-shaped stream most texture bits are clean.
 */
#include "munit.h"
#include <stddef.h>
#include <string.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxtexreval.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxtexreval.h"
#    define FXTR_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxtexreval.h"
#  endif
#endif
#ifndef FXTEXREVAL_H
#  include "fxtexreval_pin.h"
#  define FXTR_FROM "pinned copy: tests/native/fxtexreval_pin.h"
#endif

/* Mesa 6.2 main/mtypes.h (checked by test_icd_texreval_source.py) */
#define M_NEW_TEXTURE_MATRIX 0x4
#define M_NEW_COLOR      0x20
#define M_NEW_DEPTH      0x40
#define M_NEW_FOG        0x100
#define M_NEW_HINT       0x200
#define M_NEW_LIGHT      0x400
#define M_NEW_LINE       0x800
#define M_NEW_PIXEL      0x1000
#define M_NEW_POINT      0x2000
#define M_NEW_POLYGON    0x4000
#define M_NEW_STENCIL    0x20000
#define M_NEW_TEXTURE    0x40000
#define M_NEW_RENDERMODE 0x800000
#define M_NEW_BUFFERS    0x1000000
#define M_NEW_PROGRAM    0x8000000

/* fxdrv.h _FX_NEW_IS_IN_HARDWARE / _FX_NEW_RENDERSTATE / _FX_NEW_SETUP_FUNCTION,
 * the _DD_NEW_* names expanded as mtypes.h defines them (checked) */
#define TRIG_IIH (M_NEW_TEXTURE | M_NEW_HINT | M_NEW_STENCIL | M_NEW_BUFFERS | \
                  M_NEW_COLOR | M_NEW_LIGHT | M_NEW_DEPTH | M_NEW_POLYGON)
#define TRIG_RS  (TRIG_IIH | M_NEW_LIGHT | M_NEW_POLYGON | M_NEW_LINE | M_NEW_POINT)
#define TRIG_VS  (M_NEW_LIGHT | M_NEW_FOG | M_NEW_TEXTURE | M_NEW_COLOR)

/* fxdd.c FXTR_HOLD_IIH / FXTR_HOLD_RS / FXTR_HOLD_VS (checked) */
#define HOLD_IIH (M_NEW_FOG | M_NEW_PROGRAM | M_NEW_RENDERMODE)
#define HOLD_RS  (M_NEW_FOG | M_NEW_PROGRAM)
#define HOLD_VS  (M_NEW_POINT | M_NEW_POLYGON | M_NEW_PROGRAM)

TEST(header_under_test)
{
    printf("    (fxtexreval.h from the %s)\n", FXTR_FROM);
    CHECK(FXTR_NFUNC == 3, "three validations");
    CHECK(FXTR_BIT(FXTR_IIH) == 1u && FXTR_BIT(FXTR_RS) == 2u && FXTR_BIT(FXTR_VS) == 4u,
          "one hold bit each");
}

/* ---- the rules on their own ------------------------------------------ */

/* off, fxtr_runs is 0.1.99's `new_gl_state & trigger`, whatever the holds */
TEST(off_every_validation_runs_as_0_1_99)
{
    static const unsigned trig[3] = { TRIG_IIH, TRIG_RS, TRIG_VS };
    unsigned b, n = 0;
    int f, holds, iih;
    for (b = 0; b < (1u << 16); b++) {
        unsigned bits = ((b & 0xff) << 2) | ((b >> 8) << 16);   /* 0x4..0x3fc, 0x10000..0xff0000 */
        bits |= (b & 1) ? M_NEW_PROGRAM : 0;
        for (f = 0; f < 3; f++)
            for (holds = 0; holds < 8; holds++)
                for (iih = 0; iih < 2; iih++) {
                    int got = fxtr_runs(bits, trig[f], M_NEW_TEXTURE, 0, (unsigned) holds, f, iih);
                    if (got != ((bits & trig[f]) != 0))
                        n++;
                }
    }
    CHECK_EQ_U(n, 0);
}

TEST(clean_takes_only_the_texture_bit_out)
{
    /* a texture bit alone: clean, nothing held, no hardware check - none runs */
    CHECK(!fxtr_runs(M_NEW_TEXTURE, TRIG_IIH, M_NEW_TEXTURE, 1, 0, FXTR_IIH, 0), "check skipped");
    CHECK(!fxtr_runs(M_NEW_TEXTURE, TRIG_RS, M_NEW_TEXTURE, 1, 0, FXTR_RS, 0), "render state skipped");
    CHECK(!fxtr_runs(M_NEW_TEXTURE, TRIG_VS, M_NEW_TEXTURE, 1, 0, FXTR_VS, 0), "vertex state skipped");
    /* the function's own other triggers still run it */
    CHECK(fxtr_runs(M_NEW_TEXTURE | M_NEW_COLOR, TRIG_IIH, M_NEW_TEXTURE, 1, 0, FXTR_IIH, 0),
          "colour runs the check");
    CHECK(fxtr_runs(M_NEW_TEXTURE | M_NEW_LINE, TRIG_RS, M_NEW_TEXTURE, 1, 0, FXTR_RS, 0),
          "line runs the render state");
    CHECK(!fxtr_runs(M_NEW_TEXTURE | M_NEW_LINE, TRIG_VS, M_NEW_TEXTURE, 1, 0, FXTR_VS, 0),
          "line is not the vertex state's");
    CHECK(fxtr_runs(M_NEW_TEXTURE | M_NEW_FOG, TRIG_VS, M_NEW_TEXTURE, 1, 0, FXTR_VS, 0),
          "fog runs the vertex state");
    /* a hold keeps the texture bit for its function only */
    CHECK(fxtr_runs(M_NEW_TEXTURE, TRIG_IIH, M_NEW_TEXTURE, 1, FXTR_BIT(FXTR_IIH), FXTR_IIH, 0),
          "a held check runs");
    CHECK(!fxtr_runs(M_NEW_TEXTURE, TRIG_RS, M_NEW_TEXTURE, 1, FXTR_BIT(FXTR_IIH), FXTR_RS, 0),
          "the check's hold is not the render state's");
    CHECK(fxtr_runs(M_NEW_TEXTURE, TRIG_VS, M_NEW_TEXTURE, 1, FXTR_BIT(FXTR_VS), FXTR_VS, 0),
          "a held vertex state runs");
    /* the hardware check ran in this pipeline: the other two follow it as in 0.1.99 */
    CHECK(fxtr_runs(M_NEW_TEXTURE, TRIG_RS, M_NEW_TEXTURE, 1, 0, FXTR_RS, 1), "render state follows");
    CHECK(fxtr_runs(M_NEW_TEXTURE, TRIG_VS, M_NEW_TEXTURE, 1, 0, FXTR_VS, 1), "vertex state follows");
    CHECK(!fxtr_runs(M_NEW_TEXTURE, TRIG_IIH, M_NEW_TEXTURE, 1, 0, FXTR_IIH, 1),
          "the check does not follow itself");
    /* nothing to trigger: nothing runs, held or not */
    CHECK(!fxtr_runs(0, TRIG_VS, M_NEW_TEXTURE, 1, FXTR_BIT(FXTR_VS), FXTR_VS, 1),
          "a hold alone runs nothing");
}

TEST(a_waiting_bit_is_clean_only_while_nothing_came_after_it)
{
    int t, d, m, p, n = 0;
    for (t = 0; t < 2; t++)
        for (d = 0; d < 2; d++)
            for (m = 0; m < 2; m++)
                for (p = 0; p < 2; p++) {
                    int c = fxtr_pipeline_clean(t, d, m, p);
                    if (c)
                        n++;
                    CHECK(c == (t && !d && !m && !p), "the one clean combination");
                }
    CHECK_EQ_I(n, 1);
}

TEST(update_is_clean_only_when_nothing_could_have_moved)
{
    int v, p, m, s, n = 0;
    for (v = 0; v < 2; v++)
        for (p = 0; p < 2; p++)
            for (m = 0; m < 2; m++)
                for (s = 0; s < 2; s++) {
                    int c = fxtr_update_clean(v, p, m, s);
                    if (c)
                        n++;
                    CHECK(c == (v && !p && !m && s), "the one clean combination");
                }
    CHECK_EQ_I(n, 1);
}

TEST(holds_after_a_pipeline)
{
    const unsigned R = FXTR_BIT(FXTR_RS), V = FXTR_BIT(FXTR_VS), I = FXTR_BIT(FXTR_IIH);
    /* what ran is up to date */
    CHECK_EQ_U(fxtr_holds_after(I | R | V, 1, 1, 1, 0), 0);
    CHECK_EQ_U(fxtr_holds_after(I | R | V, 0, 1, 0, 0), I | V);
    /* the check ran, out of fallback, the others did not: both held */
    CHECK_EQ_U(fxtr_holds_after(0, 1, 0, 0, 0), R | V);
    CHECK_EQ_U(fxtr_holds_after(0, 1, 1, 0, 0), V);
    CHECK_EQ_U(fxtr_holds_after(0, 1, 0, 1, 0), R);
    /* in fallback the two are not used; leaving it runs both (fxtris.c) */
    CHECK_EQ_U(fxtr_holds_after(0, 1, 0, 0, 1), 0);
    CHECK_EQ_U(fxtr_holds_after(R, 1, 0, 0, 1), R);
    /* the check did not run: nothing new */
    CHECK_EQ_U(fxtr_holds_after(0, 0, 0, 0, 0), 0);
    CHECK_EQ_U(fxtr_holds_after(V, 0, 0, 0, 0), V);
}

TEST(holds_raised_by_an_update)
{
    const unsigned R = FXTR_BIT(FXTR_RS), V = FXTR_BIT(FXTR_VS), I = FXTR_BIT(FXTR_IIH);
    CHECK_EQ_U(fxtr_holds_raise(0, M_NEW_TEXTURE | M_NEW_COLOR, HOLD_IIH, HOLD_RS, HOLD_VS), 0);
    CHECK_EQ_U(fxtr_holds_raise(0, M_NEW_FOG, HOLD_IIH, HOLD_RS, HOLD_VS), I | R);
    CHECK_EQ_U(fxtr_holds_raise(0, M_NEW_PROGRAM, HOLD_IIH, HOLD_RS, HOLD_VS), I | R | V);
    CHECK_EQ_U(fxtr_holds_raise(0, M_NEW_RENDERMODE, HOLD_IIH, HOLD_RS, HOLD_VS), I);
    CHECK_EQ_U(fxtr_holds_raise(0, M_NEW_POINT, HOLD_IIH, HOLD_RS, HOLD_VS), V);
    CHECK_EQ_U(fxtr_holds_raise(0, M_NEW_POLYGON, HOLD_IIH, HOLD_RS, HOLD_VS), V);
    CHECK_EQ_U(fxtr_holds_raise(R, 0, HOLD_IIH, HOLD_RS, HOLD_VS), R);
}

/* ---- the copy ---------------------------------------------------------- */

/* shaped like gl_texture_attrib: ranges the copy covers, ranges it skips (the
 * active unit, the planes, the glPushAttrib copies) and an unaligned end */
typedef struct {
    unsigned current_unit;      /* skipped */
    unsigned enabled;           /* copy */
    unsigned char env[3];       /* copy (and the padding after it) */
    float plane[4][4];          /* skipped */
    unsigned bound;             /* copy */
    unsigned char lodbias;      /* copy */
    unsigned saved[2];          /* skipped */
} model_tex;

static const fxtr_seg tex_segs[2] = {
    { offsetof(model_tex, enabled), offsetof(model_tex, plane) - offsetof(model_tex, enabled) },
    { offsetof(model_tex, bound), offsetof(model_tex, saved) - offsetof(model_tex, bound) },
};
#define NSEG 2

TEST(copy_covers_its_segments_only)
{
    model_tex live;
    unsigned char snap[sizeof(model_tex)];
    const unsigned char *L = (const unsigned char *) &live;
    size_t sz = fxtr_snap_size(tex_segs, NSEG);

    CHECK(sz == tex_segs[0].len + tex_segs[1].len, "the copy is the segments' total");
    CHECK(sz < sizeof(model_tex), "and smaller than the attributes");
    memset(&live, 0, sizeof live);
    live.enabled = 1;
    live.env[1] = 7;
    live.bound = 0x1234;
    fxtr_take(snap, L, tex_segs, NSEG);
    CHECK(fxtr_same(snap, L, tex_segs, NSEG), "the copy equals what it copied");

    live.current_unit = 3;
    live.plane[2][1] = 0.5f;
    live.saved[1] = 9;
    CHECK(fxtr_same(snap, L, tex_segs, NSEG), "the unit, the planes and the saved copies are not compared");

    live.env[2] = 1;
    CHECK(!fxtr_same(snap, L, tex_segs, NSEG), "a byte in the first segment's tail is");
    live.env[2] = 0;
    live.lodbias = 2;
    CHECK(!fxtr_same(snap, L, tex_segs, NSEG), "the second segment's last byte is");
    live.lodbias = 0;
    CHECK(fxtr_same(snap, L, tex_segs, NSEG), "put back, equal again");
    live.bound ^= 0x10000;
    CHECK(!fxtr_same(snap, L, tex_segs, NSEG), "a word is");
}

TEST(copy_compares_unaligned_live_state_byte_by_byte)
{
    unsigned char buf[64], snap[64];
    fxtr_seg seg[2] = { { 1, 7 }, { 13, 10 } };   /* odd offsets and lengths */
    size_t i;
    for (i = 0; i < sizeof buf; i++)
        buf[i] = (unsigned char) (i * 37u + 5u);
    fxtr_take(snap, buf, seg, 2);
    CHECK(fxtr_snap_size(seg, 2) == 17, "17 bytes");
    CHECK(fxtr_same(snap, buf, seg, 2), "equal");
    for (i = 0; i < sizeof buf; i++) {
        int inside = (i >= 1 && i < 8) || (i >= 13 && i < 23);
        buf[i] ^= 0x40;
        CHECK(fxtr_same(snap, buf, seg, 2) == !inside,
              "every byte inside a segment is compared and none outside");
        buf[i] ^= 0x40;
    }
}

/* ---- the model ---------------------------------------------------------- */

enum {
    P_TEX,        /* the copy's part of the texture attributes: read */
    P_PLANE,      /* the planes and the active unit: _NEW_TEXTURE, read by none */
    P_OBJ,        /* a bound texture object's images, parameters, palette */
    P_COLOR, P_DEPTH, P_STENCIL, P_BUFFERS, P_HINT, P_LIGHT, P_POLYGON,
    P_LINE, P_POINT, P_FOG, P_PROGRAM, P_RENDERMODE,
    NPART
};
static const unsigned part_bit[NPART] = {
    M_NEW_TEXTURE, M_NEW_TEXTURE, M_NEW_TEXTURE, M_NEW_COLOR, M_NEW_DEPTH, M_NEW_STENCIL,
    M_NEW_BUFFERS, M_NEW_HINT, M_NEW_LIGHT, M_NEW_POLYGON, M_NEW_LINE, M_NEW_POINT,
    M_NEW_FOG, M_NEW_PROGRAM, M_NEW_RENDERMODE
};
#define PB(p) (1u << (p))
/* what each validation reads (the 0.1.100 audit). The hardware check: the
 * texture state and the bound objects' images (fxd3_classify, fxcfReady), the
 * colour, depth, stencil and buffer state, the hints, lighting, the polygon
 * mode (the two-sided stencil split), Fog.ColorSumEnabled and the programs
 * (NEED_SECONDARY_COLOR) and RenderMode. The render state: _TriangleCaps
 * (lighting, polygon, line, point, separate specular = fog + program) and the
 * polygon offsets. The vertex state: _EnabledUnits, the fog source,
 * _TriangleCaps (separate specular, two-side, unfilled, point attenuation).
 * Both choosers also read the hardware check's outputs. */
static const unsigned reads_iih =
    PB(P_TEX) | PB(P_OBJ) | PB(P_COLOR) | PB(P_DEPTH) | PB(P_STENCIL) | PB(P_BUFFERS) |
    PB(P_HINT) | PB(P_LIGHT) | PB(P_POLYGON) | PB(P_FOG) | PB(P_PROGRAM) | PB(P_RENDERMODE);
static const unsigned reads_rs =
    PB(P_TEX) | PB(P_LIGHT) | PB(P_POLYGON) | PB(P_LINE) | PB(P_POINT) | PB(P_FOG) | PB(P_PROGRAM);
static const unsigned reads_vs =
    PB(P_TEX) | PB(P_LIGHT) | PB(P_FOG) | PB(P_POLYGON) | PB(P_POINT) | PB(P_PROGRAM);

typedef struct {
    unsigned part[NPART];
    model_tex tex;           /* P_TEX and P_PLANE written into it */
    unsigned newstate;       /* ctx->NewState, consumed by the next update */
} gl_state;

typedef struct {
    int v100;                /* 0: 0.1.99's pipeline; 1: 0.1.100's */
    int on;                  /* RETROGL_TEXREVAL */
    /* mutants (all 0 = the ICD) */
    int no_holds, no_ptex_hold, no_iih_pull, no_pending, no_stamp, empty_copy,
        update_verdict_only, no_derived;
    int bump;                /* the classifier sees DOOM 3's bump pass: DOT3, on the card */
    /* driver state */
    unsigned new_gl_state;
    int pending;             /* FX_NEW_TEXTURING */
    unsigned long stamp;     /* fxtr_stamp: per process */
    unsigned long trStamp;
    int trValid, trDirty;
    unsigned holds;
    unsigned char snap[sizeof(model_tex)];
    /* the validations' outputs */
    unsigned iih, rs, vs, hint;
    int fallback, d3class;
    /* counts */
    unsigned long runs[3], tex_updates, clean_updates;
} drv;

/* a full-avalanche mix: with word-wise FNV the low bits of the result depend
 * only on the low bits of the inputs - all equal here (part * 64 + p) - so
 * the classifier's class came out the same for every state and the model
 * never left the dropped-draw path */
static unsigned mix32(unsigned x)
{
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

static unsigned h32(unsigned h, unsigned v)
{
    return mix32(h ^ mix32(v + 0x9e3779b9u));
}

static unsigned read_parts(const gl_state *g, unsigned mask)
{
    unsigned h = 2166136261u;
    int p;
    for (p = 0; p < NPART; p++)
        if (mask & PB(p))
            h = h32(h, g->part[p] * 64u + (unsigned) p);
    return h;
}

static void do_rs(drv *d, const gl_state *g)
{
    d->rs = h32(read_parts(g, reads_rs), d->iih);
    d->runs[FXTR_RS]++;
}

/* fxChooseVertexState: the vertex format (bit 0 = the projective format, which
 * only fxCheckTexSizes sets) and the STW hint sent when it differs */
static void do_vs(drv *d, const gl_state *g)
{
    d->vs = h32(read_parts(g, reads_vs), d->iih) & ~1u;
    d->hint = (d->vs >> 1) & 7u;
    d->runs[FXTR_VS]++;
}

/* fxCheckIsInHardware: the classification, the fallback and its exit */
static void do_iih(drv *d, const gl_state *g)
{
    const int oldfb = d->fallback, oldd3 = d->d3class;
    const unsigned h = read_parts(g, reads_iih);
    d->iih = h;
    d->fallback = d->bump ? 0 : (h % 7u) == 0;
    d->d3class = d->bump ? 3 : (int) ((h >> 4) % 4u);   /* 0 none, 1 skip, 2 cube, 3 dot3 */
    d->runs[FXTR_IIH]++;
    if (d->d3class != oldd3)
        d->pending = 1;                    /* fxd3_resetup */
    if (oldfb && !d->fallback) {           /* leaving the fallback runs both */
        do_vs(d, g);
        do_rs(d, g);
    }
}

static int runs_f(const drv *d, unsigned b, unsigned trig, int clean, int f, int iih_ran)
{
    if (!d->v100)
        return (b & trig) != 0;            /* 0.1.99 */
    if (d->no_iih_pull)
        iih_ran = 0;
    return fxtr_runs(b, trig, M_NEW_TEXTURE, clean, d->holds, f, iih_ran);
}

/* fxDDUpdateDDPointers */
static void update(drv *d, const gl_state *g, unsigned new_state)
{
    if (d->v100) {
        if (new_state & M_NEW_TEXTURE) {
            const fxtr_seg *segs = tex_segs;
            const int nseg = d->empty_copy ? 0 : NSEG;
            const int valid = d->trValid;
            const int pending = d->no_pending ? 0 : d->pending;
            const int moved = d->no_stamp ? 0 : d->trStamp != d->stamp;
            const int same = valid && !pending && !moved
                && fxtr_same(d->snap, (const unsigned char *) &g->tex, segs, nseg);
            d->tex_updates++;
            if (fxtr_update_clean(valid, pending, moved, same))
                d->clean_updates++;
            else {
                d->trDirty = 1;
                fxtr_take(d->snap, (const unsigned char *) &g->tex, segs, nseg);
                d->trValid = 1;
                d->trStamp = d->stamp;
            }
        }
        else if ((new_state & (M_NEW_PROGRAM | M_NEW_TEXTURE_MATRIX)) && !d->no_derived) {
            const int nseg = d->empty_copy ? 0 : NSEG;
            const int valid = d->trValid;
            if (fxtr_derived_drops_copy(valid, valid
                    && fxtr_same(d->snap, (const unsigned char *) &g->tex, tex_segs, nseg))) {
                d->trValid = 0;
                d->trDirty = 1;
            }
        }
        if (!d->no_holds)
            d->holds = fxtr_holds_raise(d->holds, new_state, HOLD_IIH, HOLD_RS, HOLD_VS);
    }
    d->new_gl_state |= new_state;
}

/* fxRunPipeline; returns whether the draw is drawn */
static int pipeline(drv *d, const gl_state *g)
{
    const unsigned b = d->new_gl_state;
    const int clean = d->v100 && d->on
        && (d->update_verdict_only
            ? (b & M_NEW_TEXTURE) && !d->trDirty      /* the rule as first written */
            : fxtr_pipeline_clean((b & M_NEW_TEXTURE) != 0, d->trDirty,
                                  !d->no_stamp && d->trStamp != d->stamp,
                                  !d->no_pending && d->pending));
    int ri = 0, rr = 0, rv = 0;

    if (runs_f(d, b, TRIG_IIH, clean, FXTR_IIH, 0)) {
        do_iih(d, g);
        ri = 1;
    }
    if (d->d3class == 1 && !d->fallback) {   /* the classifier drops the draw */
        if (d->v100)
            d->holds = fxtr_holds_after(d->holds, ri, 0, 0, d->fallback);
        return 0;
    }
    if (d->pending) {                        /* fxSetupFXUnits: the texture setup */
        d->pending = 0;
        d->hint = 0;                         /* fxsetup.c: the STW hint reset */
    }
    if (!d->fallback) {
        if (runs_f(d, b, TRIG_RS, clean, FXTR_RS, ri)) {
            do_rs(d, g);
            rr = 1;
        }
        if (runs_f(d, b, TRIG_VS, clean, FXTR_VS, ri)) {
            do_vs(d, g);
            rv = 1;
        }
    }
    if (d->v100)
        d->holds = fxtr_holds_after(d->holds, ri, rr, rv, d->fallback);
    d->new_gl_state = 0;
    d->trDirty = 0;
    return 1;
}

/* the render stage: fxCheckTexSizes at the start, the cube binner's finish */
static void render(drv *d, int projective)
{
    if (d->fallback)
        return;
    if (projective) {
        d->vs |= 1u;
        d->hint = 7u;
        if (d->v100 && !d->no_ptex_hold)
            d->holds |= FXTR_BIT(FXTR_VS);
    }
    if (d->d3class == 2)
        d->pending = 1;                      /* fxcfRenderFinish */
}

static void drv_init(drv *d, int v100)
{
    memset(d, 0, sizeof *d);
    d->v100 = v100;
    d->on = 1;
    d->trDirty = 1;                          /* fxDDInitFxMesaContext */
    d->d3class = 0;
}

typedef struct {
    gl_state g;
    drv a, b;                                /* a = 0.1.99, b = 0.1.100 */
    unsigned long draws, diverged_at;
    int diverged;
} world;

static void world_init(world *w)
{
    memset(&w->g, 0, sizeof w->g);
    drv_init(&w->a, 0);
    drv_init(&w->b, 1);
    w->draws = 0;
    w->diverged = 0;
    w->diverged_at = 0;
}

static void set_tex(gl_state *g, unsigned v)
{
    g->part[P_TEX] = v;
    g->tex.enabled = v & 1u;
    g->tex.env[0] = (unsigned char) v;
    g->tex.env[2] = (unsigned char) (v * 3u);
    g->tex.bound = 0x100u + v * 7u;
    g->tex.lodbias = (unsigned char) (v >> 1);
}

static void set_plane(gl_state *g, unsigned v)
{
    g->part[P_PLANE] = v;
    g->tex.current_unit = v & 1u;
    g->tex.plane[v & 3u][1] = (float) v * 0.25f;
    g->tex.saved[0] = v;
}

static void hook(world *w)
{
    w->a.stamp++;  w->b.stamp++;             /* FXTR_TOUCH */
    w->a.pending = 1;  w->b.pending = 1;     /* FX_NEW_TEXTURING */
}

static void draw(world *w, int projective)
{
    int da, db;
    if (w->g.newstate) {
        update(&w->a, &w->g, w->g.newstate);
        update(&w->b, &w->g, w->g.newstate);
        w->g.newstate = 0;
    }
    da = pipeline(&w->a, &w->g);
    db = pipeline(&w->b, &w->g);
    if (da)
        render(&w->a, projective);
    if (db)
        render(&w->b, projective);
    w->draws++;
    if (!w->diverged
        && (da != db || w->a.iih != w->b.iih || w->a.fallback != w->b.fallback
            || w->a.d3class != w->b.d3class || w->a.rs != w->b.rs || w->a.vs != w->b.vs
            || w->a.hint != w->b.hint || w->a.pending != w->b.pending)) {
        w->diverged = 1;
        w->diverged_at = w->draws;
    }
}

/* glClear / glBitmap: the state is validated, nothing runs the pipeline */
static void clear(world *w)
{
    if (w->g.newstate) {
        update(&w->a, &w->g, w->g.newstate);
        update(&w->b, &w->g, w->g.newstate);
        w->g.newstate = 0;
    }
}

/* xorshift32: an LCG's consecutive values are correlated enough that the
 * draw roll after the event roll almost never came up projective */
static unsigned rnd(unsigned *s)
{
    unsigned x = *s ? *s : 0x9e3779b9u;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    *s = x;
    return x >> 8;
}

/* one GL call, chosen from a stream weighted like a game's: the general mix,
 * or a clean-heavy one (mostly planes, unit switches and other state, as in
 * DOOM 3's interaction loop) that reaches the skip far more often */
enum { EV_PLANE, EV_UNIT, EV_TEXGEN, EV_ENVBIND, EV_IMAGE, EV_OBJPAL, EV_SHPAL, EV_ENABLE,
       EV_PROGTEX, EV_TEXMAT, EV_SHADE, EV_OTHER, EV_CLEAR, EV_DRAW, NEV };
static const unsigned short mix_w[2][NEV] = {     /* per 1000 */
    { 180, 80, 40, 50, 30, 20, 10, 20, 20, 10, 10, 230, 30, 270 },
    { 330, 150, 5, 15, 5, 5, 3, 3, 5, 3, 3, 148, 30, 295 },
};
static int stream_mix;

static void step(world *w, unsigned *seed)
{
    gl_state *g = &w->g;
    unsigned r = rnd(seed) % 1000u, v = rnd(seed) % 4u, acc = 0;
    int ev;
    for (ev = 0; ev < NEV - 1; ev++) {
        acc += mix_w[stream_mix][ev];
        if (r < acc)
            break;
    }
    switch (ev) {
    case EV_PLANE:                   /* glTexGen planes */
        set_plane(g, v);
        g->newstate |= M_NEW_TEXTURE;
        break;
    case EV_UNIT:                    /* glActiveTexture */
        set_plane(g, v ^ 1u);
        g->newstate |= M_NEW_TEXTURE;
        break;
    case EV_TEXGEN:                  /* glTexGen mode, glEnable(GL_TEXTURE_GEN_S): no hook */
        set_tex(g, v);
        g->newstate |= M_NEW_TEXTURE;
        break;
    case EV_ENVBIND:                 /* glTexEnv, glBindTexture: fxDDTexEnv / fxDDTexBind */
        set_tex(g, v);
        g->newstate |= M_NEW_TEXTURE;
        hook(w);
        break;
    case EV_IMAGE:                   /* glTexImage2D / glTexParameter on a bound object */
        g->part[P_OBJ] = v;
        g->newstate |= M_NEW_TEXTURE;
        hook(w);
        break;
    case EV_OBJPAL:                  /* glColorTable on the bound object: _NEW_PIXEL */
        g->part[P_OBJ] = v;
        g->newstate |= M_NEW_PIXEL;
        hook(w);
        break;
    case EV_SHPAL:                   /* the shared palette: _NEW_PIXEL, in the attributes */
        set_tex(g, v);
        g->newstate |= M_NEW_PIXEL;
        hook(w);
        break;
    case EV_ENABLE:                  /* glEnable(GL_TEXTURE_2D): fxDDEnable */
        set_tex(g, v);
        g->newstate |= M_NEW_TEXTURE;
        w->a.pending = 1;
        w->b.pending = 1;
        break;
    case EV_PROGTEX:                 /* a program bind that changes _ReallyEnabled */
        g->part[P_PROGRAM] = v;
        set_tex(g, (v + 1u) & 3u);
        g->newstate |= M_NEW_PROGRAM;
        break;
    case EV_TEXMAT:                  /* glLoadMatrix(GL_TEXTURE): _TexMatEnabled */
        set_tex(g, v);
        g->newstate |= M_NEW_TEXTURE_MATRIX;
        break;
    case EV_SHADE:                   /* glShadeModel: fxDDShadeModel */
        g->part[P_LIGHT] = v;
        g->newstate |= M_NEW_LIGHT;
        w->a.pending = 1;
        w->b.pending = 1;
        break;
    case EV_OTHER: {                 /* any other state */
        static const int other[] = { P_COLOR, P_DEPTH, P_STENCIL, P_BUFFERS, P_HINT, P_LIGHT,
                                     P_POLYGON, P_LINE, P_POINT, P_FOG, P_PROGRAM, P_RENDERMODE };
        int p = other[rnd(seed) % (sizeof other / sizeof other[0])];
        g->part[p] = v;
        g->newstate |= part_bit[p];
        break;
    }
    case EV_CLEAR:
        clear(w);
        break;
    default:
        draw(w, (rnd(seed) % 8u) == 0);
        break;
    }
}

static void run_stream(world *w, unsigned seed, unsigned long nsteps)
{
    unsigned long i;
    for (i = 0; i < nsteps && !w->diverged; i++)
        step(w, &seed);
}

TEST(random_streams_never_diverge_from_0_1_99)
{
    unsigned seed;
    int bad = 0;
    for (stream_mix = 0; stream_mix < 2; stream_mix++) {
        unsigned long draws = 0, tex = 0, clean = 0, runs99 = 0, runs100 = 0;
        for (seed = 1; seed <= 400; seed++) {
            world w;
            world_init(&w);
            run_stream(&w, seed * 2654435761u, 20000);
            if (w.diverged && bad++ < 3)
                fprintf(stderr, "    mix %d seed %u diverged at draw %lu\n", stream_mix, seed,
                        w.diverged_at);
            draws += w.draws;
            tex += w.b.tex_updates;
            clean += w.b.clean_updates;
            runs99 += w.a.runs[0] + w.a.runs[1] + w.a.runs[2];
            runs100 += w.b.runs[0] + w.b.runs[1] + w.b.runs[2];
        }
        printf("    mix %d: %lu draws, %lu texture-bit updates, %lu clean; validations %lu -> %lu\n",
               stream_mix, draws, tex, clean, runs99, runs100);
        CHECK(clean > 0 && runs100 < runs99, "the streams reach the skip");
    }
    stream_mix = 0;
    CHECK_EQ_I(bad, 0);
}

TEST(switched_off_it_runs_exactly_what_0_1_99_runs)
{
    unsigned seed;
    int bad = 0;
    for (seed = 1; seed <= 100; seed++) {
        world w;
        world_init(&w);
        w.b.on = 0;
        run_stream(&w, seed * 40503u + 7u, 20000);
        if (w.diverged || w.a.runs[0] != w.b.runs[0] || w.a.runs[1] != w.b.runs[1]
            || w.a.runs[2] != w.b.runs[2])
            bad++;
    }
    CHECK_EQ_I(bad, 0);
}

/* the model is only worth what it can catch: each piece of the rule, taken
 * out, lets some stream diverge */
static int mutant_diverges(int which)
{
    unsigned seed;
    for (seed = 1; seed <= 800; seed++) {
        world w;
        world_init(&w);
        switch (which) {
        case 0: w.b.no_holds = 1; break;
        case 1: w.b.no_ptex_hold = 1; break;
        case 2: w.b.no_iih_pull = 1; break;
        case 3: w.b.no_pending = 1; break;
        case 4: w.b.no_stamp = 1; break;
        case 5: w.b.empty_copy = 1; break;
        case 6: w.b.update_verdict_only = 1; break;
        case 7: w.b.no_derived = 1; break;
        }
        stream_mix = (int) (seed & 1u);
        run_stream(&w, seed * 2654435761u, 20000);
        if (w.diverged) {
            stream_mix = 0;
            return 1;
        }
    }
    stream_mix = 0;
    return 0;
}

TEST(the_model_catches_every_piece_taken_out)
{
    CHECK(mutant_diverges(0), "no holds: a fog/program/point/polygon change missed");
    CHECK(mutant_diverges(1), "no projective hold: fxCheckTexSizes's format kept");
    CHECK(mutant_diverges(2), "the choosers not following the check: its new outputs unused");
    CHECK(mutant_diverges(3), "no pending check: the STW hint the setup reset left reset");
    CHECK(mutant_diverges(4), "no stamp: a bound object's palette missed after a draw");
    CHECK(mutant_diverges(5), "a copy of nothing: a glTexGen mode change missed");
    CHECK(mutant_diverges(6), "the update's verdict alone: a palette after a glClear missed");
    CHECK(mutant_diverges(7), "no derived check: a program bind's _ReallyEnabled missed");
}

/* DOOM 3's ARB path: per light, per surface - the light's projection in the
 * surface's space (planes on two units), the surface's maps bound only when
 * the material changes */
TEST(a_doom3_shaped_stream_is_mostly_clean)
{
    world w;
    unsigned seed = 12345u;
    int light, surf, frame;
    unsigned long runs99, runs100;
    world_init(&w);
    w.a.bump = w.b.bump = 1;
    for (frame = 0; frame < 20; frame++)
        for (light = 0; light < 8; light++) {
            w.g.part[P_LIGHT] = (unsigned) light & 3u;      /* the light's program parameters */
            w.g.newstate |= M_NEW_PROGRAM;
            for (surf = 0; surf < 12; surf++) {
                set_plane(&w.g, rnd(&seed) % 4u);             /* unit 1: falloff planes */
                w.g.newstate |= M_NEW_TEXTURE;
                set_plane(&w.g, rnd(&seed) % 4u);             /* unit 0: projection planes */
                w.g.newstate |= M_NEW_TEXTURE;
                if (surf % 4 == 0) {                          /* a new material */
                    set_tex(&w.g, rnd(&seed) % 4u);
                    w.g.newstate |= M_NEW_TEXTURE;
                    hook(&w);
                }
                draw(&w, 0);
            }
        }
    CHECK(!w.diverged, "and equal to 0.1.99 throughout");
    runs99 = w.a.runs[0] + w.a.runs[1] + w.a.runs[2];
    runs100 = w.b.runs[0] + w.b.runs[1] + w.b.runs[2];
    printf("    %lu draws, %lu texture-bit updates, %lu clean; validations %lu -> %lu\n",
           w.draws, w.b.tex_updates, w.b.clean_updates, runs99, runs100);
    CHECK(w.b.clean_updates * 2 > w.b.tex_updates, "most texture bits are clean");
    CHECK(runs100 * 2 < runs99, "fewer than half the validations run");
}

MUNIT_MAIN("ICD 0.1.100 RETROGL_TEXREVAL (fxtexreval.h)", {
    RUN(header_under_test);
    RUN(off_every_validation_runs_as_0_1_99);
    RUN(clean_takes_only_the_texture_bit_out);
    RUN(update_is_clean_only_when_nothing_could_have_moved);
    RUN(a_waiting_bit_is_clean_only_while_nothing_came_after_it);
    RUN(holds_after_a_pipeline);
    RUN(holds_raised_by_an_update);
    RUN(copy_covers_its_segments_only);
    RUN(copy_compares_unaligned_live_state_byte_by_byte);
    RUN(random_streams_never_diverge_from_0_1_99);
    RUN(switched_off_it_runs_exactly_what_0_1_99_runs);
    RUN(the_model_catches_every_piece_taken_out);
    RUN(a_doom3_shaped_stream_is_mostly_clean);
})
