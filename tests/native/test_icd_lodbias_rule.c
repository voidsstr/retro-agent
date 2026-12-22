/* test_icd_lodbias_rule.c
 *
 * Guards voodoo-cleanroom ICD 0.1.106-quality's I4 fix (fork retro3dfx-gl,
 * branch retro3dfx-0106-quality: commit 48e89ad on retro3dfx-0104 372aa8a,
 * corrected after review by 455aae9): ONE rule for the texture LOD bias each
 * TMU is given, on every path that sets up a TMU, per GL texture unit -
 * src/mesa/drivers/glide/fxlodbias.h fxlb_open_bias / fxlb_pick /
 * fxlb_changed, wired in fxsetup.c fxSetupLodBias, called from
 * fxSetupSingleTMU_NoLock (pointcast and split branches) and
 * fxSetupDoubleTMU_NoLock; fxddtex.c fxDDTexEnv only records that the
 * application set a bias on the current unit (fxMesa->lodBiasSet).
 *
 *   1. the application's own GL_TEXTURE_LOD_BIAS_EXT on the unit whose texture
 *      the TMU samples, once it has set one, clamped [-max, max - 0.25];
 *   2. else the forced bias (FX_LOD_BIAS / RETROGL_AA_LOD_BIAS), when not 0;
 *   3. else the bias the board's Glide opened every TMU with: 0.5 on a
 *      Voodoo 4/5 (h5 Glide gsst.c assertDefaultState), 0.0 on a Voodoo 2
 *      (cvg gsst.c), a Banshee/Voodoo 3 (h3 gsst.c), Voodoo Graphics/Rush
 *      (sst1 gsst.c) - whose grTexLodBiasValue writes the value raw.
 * And until the context has written a bias, the shadow's reset fill is read as
 * that open-time bias, so a context that asks for none writes NONE (0.1.104's
 * calls, on every board).
 *
 * The review of the first build (48e89ad..de2357b, "PRE" below) found rule 3
 * = 0.5 on every board, written after every shadow reset: in the DEFAULT
 * configuration a Voodoo 2/3 TMU went from its Glide's 0.0 to 0.5 - half a
 * mip level blurrier than 0.1.104. The checks below show it on a board that
 * opens at 0.0 (V3) and the fix on both kinds.
 *
 * Up to 0.1.105 (fork 372aa8a, "OLD") there were three rules, and this file
 * carries a model of them - fxddtex.c fxDDTexEnv wrote the application's bias
 * at once to BOTH TMUs whichever unit it was set on; fxSetupSingleTMU_NoLock
 * wrote a non-zero forced bias at every setup (fx_default_lodbias),
 * overwriting the application's; fxSetupDoubleTMU_NoLock wrote none.
 *
 * Every check runs the same event streams through the models: OLD and PRE
 * (transcribed) and NEW, which calls the TRUE fxlb_open_bias / fxlb_pick /
 * fxlb_changed. TRUE SOURCE when this checkout's fork clone
 * (voodoo-cleanroom/build/retro3dfx-gl) carries fxlodbias.h, else the pinned
 * byte-identical copy fxlodbias_pin.h beside this file;
 * tests/python/test_icd_quality_source.py keeps the pin equal to the
 * candidate's header. The WIRING (which TMU gets which unit's bias on each
 * path, the per-context written flag, fxDDTexEnv writing no register, the
 * shadow resets in fxMesaMakeCurrent) is run for real, from the fork's own
 * text, by tests/python/test_icd_lodbias_real.py
 * (tests/native/harness/icd_lodbias_real.c); the setup paths here are a model.
 *
 * The register values are compared BEFORE Glide's own additions (h5 gtex.c
 * grTexLodBiasValue adds environment.lodBias and the AA LOD add; cvg and h3
 * add nothing).
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>
#include <math.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxlodbias.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxlodbias.h"
#    define FXLB_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxlodbias.h"
#  endif
#endif
#ifndef FXLODBIAS_H
#  include "fxlodbias_pin.h"
#  define FXLB_FROM "pinned copy: tests/native/fxlodbias_pin.h (== fork 455aae9 fxlodbias.h)"
#endif

#define MAXBIAS 8.0f              /* fxdd.c: ctx->Const.MaxTextureLodBias = 8 */

/* What each Glide's assertDefaultState gives every TMU at grSstWinOpen - read
 * from the Glide sources (fork retro3dfx-glide), NOT from the header under
 * test, so a wrong value there shows */
#define GLIDE_OPEN_H5    0.5f     /* h5/glide3/src/gsst.c: grTexLodBiasValue(GR_TMUn, 0.5F) */
#define GLIDE_OPEN_OTHER 0.0f     /* cvg, h3, sst1 gsst.c: grTexLodBiasValue(GR_TMUn, 0.0F) */

enum { OLD = 0, PRE = 1, NEW = 2 };
enum { V3 = 0, V5 = 1 };          /* a board whose Glide opens at 0.0 / at 0.5 */
static const char *const RULE[] = { "OLD", "PRE", "NEW" };
static const char *const BOARD[] = { "V3", "V5" };

typedef struct {
    int rule;                     /* OLD (0.1.104), PRE (0.1.106 first build), NEW (0.1.106) */
    int napalm;                   /* the board: V5 = 1 */
    float open;                   /* what the board's Glide opened every TMU with */
    float hw[2];                  /* each TMU's bias register, before Glide's additions */
    int writes;                   /* grTexLodBiasValue calls */
    float unit_bias[2];           /* Mesa: gl_texture_unit LodBias */
    int app_set[2];               /* PRE/NEW: fxMesa->lodBiasSet */
    int written;                  /* NEW: fxMesa->lodBiasWritten */
    unsigned int sh[2];           /* PRE/NEW: fxShadow.sh_lodbias */
    float forced;                 /* fxForcedLodBias */
    int two_tmus;                 /* fxMesa->haveTwoTMUs */
    int tmu_unit[2];              /* which GL unit's texture each TMU sampled in the last setup, -1 none */
} drv;

static void glide_write(drv *d, int tmu, float bias)
{
    d->hw[tmu] = bias;
    d->writes++;
}

/* context create: grSstWinOpen (the board's Glide writes its open-time bias
 * to every TMU), then fxSetupShadowReset (the shadows filled with 0xff) */
static void drv_init(drv *d, int rule, float forced, int board)
{
    memset(d, 0, sizeof *d);
    d->rule = rule;
    d->napalm = board == V5;
    d->open = board == V5 ? GLIDE_OPEN_H5 : GLIDE_OPEN_OTHER;
    d->forced = forced;
    d->two_tmus = 1;
    d->hw[0] = d->hw[1] = d->open;
    d->sh[0] = d->sh[1] = 0xffffffffu;
    d->tmu_unit[0] = d->tmu_unit[1] = -1;
}

/* fxMesaMakeCurrent after fxMesaMakeCurrent(NULL): grGlideSetState of the
 * state captured at the context's create - the open-time biases - and the
 * shadow reset */
static void drv_restore_open(drv *d)
{
    d->hw[0] = d->hw[1] = d->open;
    d->sh[0] = d->sh[1] = 0xffffffffu;
}

/* fxMesaMakeCurrent back from another context: grGlideSetState of the state
 * grGlideGetState saved when this one was left - the registers as this
 * context had them - and the shadow reset */
static void drv_restore_saved(drv *d)
{
    d->sh[0] = d->sh[1] = 0xffffffffu;
}

static float clamp_bias(float b)
{
    if (b < -MAXBIAS) return -MAXBIAS;
    if (b > MAXBIAS - 0.25f) return MAXBIAS - 0.25f;
    return b;
}

/* glTexEnvf(GL_TEXTURE_FILTER_CONTROL_EXT, GL_TEXTURE_LOD_BIAS_EXT, b) on the
 * active unit: Mesa texstate.c returns early when the value is unchanged and
 * otherwise stores it and calls Driver.TexEnv */
static void tex_env(drv *d, int unit, float b)
{
    if (d->unit_bias[unit] == b)
        return;
    d->unit_bias[unit] = b;
    if (d->rule == OLD) {
        /* 0.1.104 fxDDTexEnv: CLAMP_SELF, then both TMUs at once */
        const float c = clamp_bias(b);
        glide_write(d, 0, c);
        if (d->two_tmus)
            glide_write(d, 1, c);
    } else {
        /* 0.1.106 fxDDTexEnv: lodBiasSet[u], no register write */
        d->app_set[unit] = 1;
    }
}

/* the first build's fxlodbias.h (48e89ad), transcribed: rule 3 = 0.5 on every
 * board, and the reset fill (0xffffffff, a NaN) always written */
static float pre_pick(int app_set, float app, float forced)
{
    if (app_set)
        return clamp_bias(app);
    if (forced != 0.0f)
        return forced;
    return 0.5f;
}
static int pre_changed(unsigned int *shadow, float bias)
{
    union { float f; unsigned int u; } v;
    v.f = bias;
    if (*shadow == v.u)
        return 0;
    *shadow = v.u;
    return 1;
}

/* fxsetup.c fxSetupLodBias: NEW with the TRUE rule and shadow, PRE transcribed */
static void set_lod(drv *d, int tmu, int unit)
{
    const int app_set = unit < 2 && d->app_set[unit];
    if (d->rule == NEW) {
        const float open = fxlb_open_bias(d->napalm);
        const float bias = fxlb_pick(app_set, app_set ? d->unit_bias[unit] : 0.0f,
                                     d->forced, MAXBIAS, open);
        if (tmu < 2 && !fxlb_changed(&d->sh[tmu], bias, open, !d->written))
            return;
        d->written = 1;
        glide_write(d, tmu, bias);
    } else {
        const float bias = pre_pick(app_set, d->unit_bias[unit], d->forced);
        if (tmu < 2 && !pre_changed(&d->sh[tmu], bias))
            return;
        glide_write(d, tmu, bias);
    }
}

/* fxSetupSingleTMU_NoLock, pointcast: one TMU samples `unit`'s texture */
static void setup_single(drv *d, int unit, int tmu)
{
    if (d->rule == OLD) {
        if (d->forced != 0.0f)                 /* fx_default_lodbias1 */
            glide_write(d, tmu, d->forced);
    } else {
        set_lod(d, tmu, unit);
    }
    d->tmu_unit[tmu] = unit;
    d->tmu_unit[!tmu] = -1;
}

/* fxSetupSingleTMU_NoLock, split (LODblend): both TMUs sample `unit`'s texture */
static void setup_split(drv *d, int unit)
{
    if (d->rule == OLD) {
        if (d->forced != 0.0f) {               /* fx_default_lodbias */
            glide_write(d, 0, d->forced);
            glide_write(d, 1, d->forced);
        }
    } else {
        set_lod(d, 0, unit);
        set_lod(d, 1, unit);
    }
    d->tmu_unit[0] = d->tmu_unit[1] = unit;
}

/* fxSetupDoubleTMU_NoLock(fxMesa, tObj0 = unit 1's, tObj1 = unit 0's, 1, 0):
 * tObj0 goes to tmu0, tObj1 to tmu1 - normally TMU0 / TMU1, swapped when the
 * textures already sit the other way round */
static void setup_double(drv *d, int swapped)
{
    const int tmu0 = swapped ? 1 : 0, tmu1 = swapped ? 0 : 1;
    if (d->rule != OLD) {
        set_lod(d, tmu0, 1);
        set_lod(d, tmu1, 0);
    }                                          /* OLD: no bias written at all */
    d->tmu_unit[tmu0] = 1;
    d->tmu_unit[tmu1] = 0;
}

/* what the one rule says a TMU sampling `unit` must hold */
static float want(const drv *d, int unit, int app_set_seen)
{
    if (app_set_seen)
        return clamp_bias(d->unit_bias[unit]);
    if (d->forced != 0.0f)
        return d->forced;
    return d->open;
}

static int feq(float a, float b) { return fabsf(a - b) < 1e-6f; }

/* ------------------------------------------------------------------------ */

TEST(header_under_test)
{
    printf("    fxlodbias.h: %s\n", FXLB_FROM);
    CHECK(feq(FXLB_OPEN_NAPALM, GLIDE_OPEN_H5), "a Voodoo 4/5 TMU opens at the h5 Glide's 0.5");
    CHECK(feq(FXLB_OPEN_OTHER, GLIDE_OPEN_OTHER), "every other board's TMU opens at 0.0 (cvg, h3, sst1)");
    CHECK(feq(fxlb_open_bias(1), 0.5f) && feq(fxlb_open_bias(0), 0.0f), "fxlb_open_bias picks by the board");
    CHECK(FXLB_UNKNOWN == 0xffffffffu, "the unknown marker is fxSetupShadowReset's 0xff fill");
}

TEST(pick_is_the_one_rule)
{
    int b;
    for (b = 0; b < 2; b++) {
        const float open = fxlb_open_bias(b);
        /* 1: the application's own bias, whatever is forced */
        CHECK(feq(fxlb_pick(1, -1.0f, -0.5f, MAXBIAS, open), -1.0f), "the application's bias wins over a forced one");
        CHECK(feq(fxlb_pick(1, -1.0f, 0.0f, MAXBIAS, open), -1.0f), "the application's bias with none forced");
        CHECK(feq(fxlb_pick(1, 0.0f, -0.5f, MAXBIAS, open), 0.0f), "an application's explicit 0 is its own, not the forced bias");
        CHECK(feq(fxlb_pick(1, 0.0f, 0.0f, MAXBIAS, 0.5f), 0.0f), "an application's explicit 0 is not h5's 0.5");
        /* clamped exactly as 0.1.104's fxDDTexEnv clamped it */
        CHECK(feq(fxlb_pick(1, -20.0f, 0.0f, MAXBIAS, open), -8.0f), "clamped to -max");
        CHECK(feq(fxlb_pick(1, 20.0f, 0.0f, MAXBIAS, open), 7.75f), "clamped to max - 0.25");
        CHECK(feq(fxlb_pick(1, 7.75f, 0.0f, MAXBIAS, open), 7.75f), "max - 0.25 itself passes");
        CHECK(feq(fxlb_pick(1, -8.0f, 0.0f, MAXBIAS, open), -8.0f), "-max itself passes");
        /* 2: the forced bias, when the application set none - its unit value is not read */
        CHECK(feq(fxlb_pick(0, 123.0f, -0.5f, MAXBIAS, open), -0.5f), "no application bias: the forced one");
        CHECK(feq(fxlb_pick(0, 123.0f, 0.75f, MAXBIAS, open), 0.75f), "a positive forced bias too");
    }
    /* 3: the board's open-time bias */
    CHECK(feq(fxlb_pick(0, 123.0f, 0.0f, MAXBIAS, fxlb_open_bias(1)), 0.5f), "nothing set, nothing forced, a V4/5: 0.5");
    CHECK(feq(fxlb_pick(0, 123.0f, 0.0f, MAXBIAS, fxlb_open_bias(0)), 0.0f), "nothing set, nothing forced, a V2/V3: 0.0");
}

TEST(changed_reads_the_reset_fill_as_the_open_bias_until_the_context_writes)
{
    unsigned int sh = FXLB_UNKNOWN;
    /* a context that has written nothing: the fill is the board's open-time bias */
    CHECK(fxlb_changed(&sh, 0.0f, 0.0f, 1) == 0, "V3, none written: the open-time 0.0 is already there");
    CHECK(fxlb_changed(&sh, 0.0f, 0.0f, 1) == 0, "and stays so");
    sh = FXLB_UNKNOWN;
    CHECK(fxlb_changed(&sh, 0.5f, 0.5f, 1) == 0, "V5, none written: the open-time 0.5 is already there");
    sh = FXLB_UNKNOWN;
    CHECK(fxlb_changed(&sh, -1.0f, 0.0f, 1) == 1, "none written: any other value goes out");
    CHECK(fxlb_changed(&sh, -1.0f, 0.0f, 0) == 0, "the same value again is skipped");
    CHECK(fxlb_changed(&sh, 0.0f, 0.0f, 0) == 1, "back to the open-time value: written");
    /* a context that has written one: the fill is unknown - grGlideSetState may
     * have put back a bias it wrote - and anything goes out */
    sh = FXLB_UNKNOWN;
    CHECK(fxlb_changed(&sh, 0.0f, 0.0f, 0) == 1, "written before: the open-time value goes out after a reset");
    CHECK(fxlb_changed(&sh, 0.0f, 0.0f, 0) == 0, "and is then skipped");
    CHECK(fxlb_changed(&sh, 0.0f, 0.0f, 0) == 0 && fxlb_changed(&sh, -0.0f, 0.0f, 0) == 1,
          "+0 and -0 differ as bits: both written (harmless, the same register)");
    sh = FXLB_UNKNOWN;
    CHECK(fxlb_changed(&sh, -0.0f, 0.0f, 0) == 1, "no bias the rule computes equals the fill");
}

TEST(the_application_bias_reaches_only_its_own_units_tmu)
{
    int b;
    for (b = 0; b < 2; b++) {
        drv o, p, n;
        drv_init(&o, OLD, 0.0f, b); drv_init(&p, PRE, 0.0f, b); drv_init(&n, NEW, 0.0f, b);
        /* a lightmapped pass: unit 0 the base texture with a bias, unit 1 the lightmap */
        tex_env(&o, 0, -1.0f); tex_env(&p, 0, -1.0f); tex_env(&n, 0, -1.0f);
        setup_double(&o, 0); setup_double(&p, 0); setup_double(&n, 0);
        /* TMU1 samples unit 0, TMU0 samples unit 1 */
        CHECK(feq(n.hw[1], -1.0f), "NEW: unit 0's bias on the TMU that samples unit 0");
        CHECK(feq(n.hw[0], n.open), "NEW: unit 1 set none: the board's open-time bias on its TMU");
        CHECK(feq(o.hw[1], -1.0f), "OLD: unit 0's TMU right");
        CHECK(feq(o.hw[0], -1.0f), "OLD (the defect): unit 1's texture sampled with unit 0's bias");
        if (b == V3)
            CHECK(feq(p.hw[0], 0.5f), "PRE (the review finding): a V3's unbiased TMU set to h5's 0.5, not its 0.0");
        else
            CHECK(feq(p.hw[0], 0.5f), "PRE: on a V5 the 0.5 is right");
        /* now the application biases unit 1 too */
        tex_env(&o, 1, 1.0f); tex_env(&n, 1, 1.0f);
        setup_double(&o, 0); setup_double(&n, 0);
        CHECK(feq(n.hw[0], 1.0f) && feq(n.hw[1], -1.0f), "NEW: each TMU its own unit's bias");
        CHECK(feq(o.hw[0], 1.0f) && feq(o.hw[1], 1.0f),
              "OLD (the defect): the last unit set wins on BOTH TMUs - unit 0's texture got +1");
        /* the textures sit the other way round */
        setup_double(&n, 1);
        CHECK(feq(n.hw[1], 1.0f) && feq(n.hw[0], -1.0f), "NEW: swapped TMUs follow their units");
    }
}

TEST(the_application_bias_wins_over_a_forced_one)
{
    int b;
    for (b = 0; b < 2; b++) {
        drv o, n;
        drv_init(&o, OLD, -0.5f, b); drv_init(&n, NEW, -0.5f, b);    /* FX_LOD_BIAS=-0.5 */
        tex_env(&o, 0, -2.0f); tex_env(&n, 0, -2.0f);
        setup_single(&o, 0, 0); setup_single(&n, 0, 0);
        CHECK(feq(n.hw[0], -2.0f), "NEW: the application's -2 on its TMU");
        CHECK(feq(o.hw[0], -0.5f), "OLD (the defect): the forced bias overwrote it at the setup");
        setup_split(&o, 0); setup_split(&n, 0);
        CHECK(feq(n.hw[0], -2.0f) && feq(n.hw[1], -2.0f), "NEW: the split path too");
        CHECK(feq(o.hw[0], -0.5f) && feq(o.hw[1], -0.5f), "OLD: the split path overwrote both");
    }
}

TEST(a_forced_bias_reaches_the_multitexture_path_too)
{
    int b;
    for (b = 0; b < 2; b++) {
        drv o, n;
        drv_init(&o, OLD, -0.5f, b); drv_init(&n, NEW, -0.5f, b);
        setup_single(&o, 0, 0); setup_single(&n, 0, 0);   /* the HUD, a single texture on TMU0 */
        setup_double(&o, 0); setup_double(&n, 0);         /* then a lightmapped wall */
        CHECK(feq(n.hw[0], -0.5f) && feq(n.hw[1], -0.5f), "NEW: both TMUs of a multitexture pass forced");
        CHECK(feq(o.hw[0], -0.5f) && feq(o.hw[1], o.open),
              "OLD (the defect): the double path wrote none - TMU1 still on the open-time bias, TMU0 forced");
    }
}

TEST(the_default_configuration_writes_nothing_on_any_board)
{
    int b, r;
    for (b = 0; b < 2; b++) {
        drv d[3];
        unsigned seed = 12345u;
        int i;
        for (r = 0; r < 3; r++)
            drv_init(&d[r], r, 0.0f, b);
        for (i = 0; i < 5000; i++) {
            const int swap = (seed >> 20) & 1;
            seed = seed * 1103515245u + 12345u;
            for (r = 0; r < 3; r++) {
                switch ((seed >> 16) % 5) {
                case 0: setup_single(&d[r], 0, 0); break;
                case 1: setup_single(&d[r], 1, 1); break;
                case 2: setup_split(&d[r], 0); break;
                case 3: setup_double(&d[r], swap); break;
                default:                       /* fxMesaMakeCurrent(NULL), then back */
                    if (((seed >> 24) & 31) == 0)
                        drv_restore_open(&d[r]);
                    else
                        setup_double(&d[r], swap);
                    break;
                }
            }
            CHECK(feq(d[NEW].hw[0], d[NEW].open) && feq(d[NEW].hw[1], d[NEW].open),
                  "NEW: the board's open-time bias on both TMUs, always");
            CHECK(feq(d[NEW].hw[0], d[OLD].hw[0]) && feq(d[NEW].hw[1], d[OLD].hw[1]),
                  "NEW holds what 0.1.104 held");
        }
        printf("    %s, default configuration: grTexLodBiasValue calls OLD %d, PRE %d, NEW %d; "
               "PRE's TMUs %g/%g, the board opened them at %g\n", BOARD[b], d[OLD].writes, d[PRE].writes,
               d[NEW].writes, d[PRE].hw[0], d[PRE].hw[1], d[NEW].open);
        CHECK_EQ_I(d[OLD].writes, 0);
        CHECK_EQ_I(d[NEW].writes, 0);
        CHECK(d[PRE].writes > 0, "PRE wrote after every shadow reset");
        if (b == V3)
            CHECK(feq(d[PRE].hw[0], 0.5f) && feq(d[PRE].hw[1], 0.5f),
                  "PRE (the review finding): a V3's TMUs at 0.5 where its Glide opened them at 0.0");
        else
            CHECK(feq(d[PRE].hw[0], 0.5f) && feq(d[PRE].hw[1], 0.5f), "PRE on a V5: the 0.5 already there");
    }
}

TEST(a_context_that_wrote_a_bias_writes_again_after_a_reset)
{
    int b;
    for (b = 0; b < 2; b++) {
        drv n;
        unsigned int fill = FXLB_UNKNOWN;
        drv_init(&n, NEW, 0.0f, b);
        tex_env(&n, 1, -1.0f);
        setup_single(&n, 1, 0);                    /* TMU0 = unit 1's -1 */
        CHECK(feq(n.hw[0], -1.0f) && n.written, "NEW: the bias is written, and the context says so");
        /* left for another context and come back: grGlideSetState puts back the -1 */
        drv_restore_saved(&n);
        setup_single(&n, 0, 0);                    /* unit 0 set none: TMU0 goes back */
        CHECK(feq(n.hw[0], n.open), "NEW: the open-time bias goes back on after the restore");
        /* why the flag: had the fill been read as the open-time bias regardless,
         * that setup would have been skipped and TMU0 left on -1 */
        CHECK(fxlb_changed(&fill, n.open, n.open, 1) == 0,
              "(the fill read as the open-time bias would have skipped that write)");
    }
}

TEST(the_shadow_makes_repeated_setups_free)
{
    int b;
    for (b = 0; b < 2; b++) {
        drv n;
        int i;
        drv_init(&n, NEW, 0.0f, b);
        for (i = 0; i < 1000; i++)
            setup_double(&n, 0);
        CHECK_EQ_I(n.writes, 0);
        tex_env(&n, 0, -1.0f);
        for (i = 0; i < 1000; i++)
            setup_single(&n, 0, 0);
        CHECK_EQ_I(n.writes, 1);
        for (i = 0; i < 1000; i++)
            setup_double(&n, 0);
        /* two more, once: TMU0 now samples unit 1 (back to the open-time bias),
         * TMU1 unit 0 (-1) */
        CHECK_EQ_I(n.writes, 3);
        tex_env(&n, 0, -1.0f);                    /* the same value: Mesa never calls the driver */
        for (i = 0; i < 1000; i++)
            setup_double(&n, 0);
        CHECK_EQ_I(n.writes, 3);
    }
}

TEST(an_applications_first_zero_never_reaches_the_driver)
{
    /* Mesa's texstate.c returns before Driver.TexEnv when the value equals the
     * unit's (0 at context create): an application that sets 0 first is, for
     * the driver, an application that set nothing - the open-time bias, as in
     * 0.1.104 (whose fxDDTexEnv was never called either). After another value,
     * a 0 does reach it, and then it is the application's 0. */
    int b;
    for (b = 0; b < 2; b++) {
        drv o, n;
        drv_init(&o, OLD, 0.0f, b); drv_init(&n, NEW, 0.0f, b);
        tex_env(&o, 0, 0.0f); tex_env(&n, 0, 0.0f);
        setup_single(&o, 0, 0); setup_single(&n, 0, 0);
        CHECK(feq(n.hw[0], n.open) && feq(o.hw[0], o.open), "a first 0: the open-time bias, both builds");
        CHECK_EQ_I(n.writes, 0);
        tex_env(&o, 0, -1.0f); tex_env(&n, 0, -1.0f);
        tex_env(&o, 0, 0.0f); tex_env(&n, 0, 0.0f);
        setup_single(&o, 0, 0); setup_single(&n, 0, 0);
        CHECK(feq(n.hw[0], 0.0f) && feq(o.hw[0], 0.0f), "a 0 after another value: the application's 0");
    }
}

TEST(clamped_exactly_as_0_1_104_clamped)
{
    drv o, n;
    drv_init(&o, OLD, 0.0f, V5); drv_init(&n, NEW, 0.0f, V5);
    tex_env(&o, 0, 20.0f); tex_env(&n, 0, 20.0f);
    setup_single(&o, 0, 0); setup_single(&n, 0, 0);
    CHECK(feq(n.hw[0], 7.75f) && feq(o.hw[0], 7.75f), "+20 -> max - 0.25 in both");
    tex_env(&o, 0, -20.0f); tex_env(&n, 0, -20.0f);
    setup_single(&o, 0, 0); setup_single(&n, 0, 0);
    CHECK(feq(n.hw[0], -8.0f) && feq(o.hw[0], -8.0f), "-20 -> -max in both");
}

TEST(random_streams_every_tmu_holds_its_units_bias_new_only)
{
    /* the invariant: after every setup, each TMU the setup used holds the
     * bias the rule gives the unit it samples. NEW keeps it on every step of
     * long random streams, on both boards, across both kinds of shadow reset;
     * OLD breaks it (the three defects above), PRE on a V3 (the review's
     * finding) */
    int run, b, r, bad[2][3] = { { 0 } };
    unsigned seed = 777u;
    for (b = 0; b < 2; b++)
        for (run = 0; run < 200; run++) {
            drv d[3];
            int step;
            const float forced = (run % 3 == 0) ? -0.5f : (run % 3 == 1) ? 0.0f : 1.0f;
            int seen[2] = { 0, 0 };
            for (r = 0; r < 3; r++)
                drv_init(&d[r], r, forced, b);
            for (step = 0; step < 400; step++) {
                int t;
                const unsigned ev = (seed = seed * 1103515245u + 12345u) >> 16;
                if (ev % 7 <= 1) {
                    static const float vals[] = { -1.0f, -0.5f, 0.0f, 0.25f, 1.0f, 12.0f, -12.0f };
                    const int u = (seed >> 20) & 1;
                    const float v = vals[(seed >> 8) % 7];
                    if (d[NEW].unit_bias[u] != v)
                        seen[u] = 1;           /* a change reaches the driver */
                    for (r = 0; r < 3; r++)
                        tex_env(&d[r], u, v);
                    continue;
                }
                for (r = 0; r < 3; r++) {
                    switch (ev % 7) {
                    case 2: setup_single(&d[r], 0, 0); break;
                    case 3: setup_single(&d[r], 1, (seed >> 21) & 1); break;
                    case 4: setup_split(&d[r], (seed >> 22) & 1); break;
                    case 5: setup_double(&d[r], (seed >> 23) & 1); break;
                    default:
                        if (((seed >> 24) & 15) == 0) {
                            if ((seed >> 28) & 1)
                                drv_restore_open(&d[r]);
                            else
                                drv_restore_saved(&d[r]);
                            d[r].tmu_unit[0] = d[r].tmu_unit[1] = -1;
                        } else {
                            setup_double(&d[r], 0);
                        }
                        break;
                    }
                    for (t = 0; t < 2; t++)
                        if (d[r].tmu_unit[t] >= 0 &&
                            !feq(d[r].hw[t], want(&d[r], d[r].tmu_unit[t], seen[d[r].tmu_unit[t]])))
                            bad[b][r]++;
                }
            }
        }
    for (b = 0; b < 2; b++)
        printf("    random streams, %s: wrong TMU biases OLD %d, PRE %d, NEW %d\n", BOARD[b],
               bad[b][OLD], bad[b][PRE], bad[b][NEW]);
    CHECK_EQ_I(bad[V3][NEW], 0);
    CHECK_EQ_I(bad[V5][NEW], 0);
    CHECK(bad[V3][OLD] > 0 && bad[V5][OLD] > 0, "the old three rules give some TMU a bias that is not its unit's");
    CHECK(bad[V3][PRE] > 0, "PRE (the review finding): a V3's unbiased TMU on 0.5");
    CHECK_EQ_I(bad[V5][PRE], 0);
    (void) RULE;
}

MUNIT_MAIN("ICD 0.1.106-quality I4: one LOD-bias rule per TMU, the board's own open-time bias, no write by default (fxlodbias.h)", {
    RUN(header_under_test);
    RUN(pick_is_the_one_rule);
    RUN(changed_reads_the_reset_fill_as_the_open_bias_until_the_context_writes);
    RUN(the_application_bias_reaches_only_its_own_units_tmu);
    RUN(the_application_bias_wins_over_a_forced_one);
    RUN(a_forced_bias_reaches_the_multitexture_path_too);
    RUN(the_default_configuration_writes_nothing_on_any_board);
    RUN(a_context_that_wrote_a_bias_writes_again_after_a_reset);
    RUN(the_shadow_makes_repeated_setups_free);
    RUN(an_applications_first_zero_never_reaches_the_driver);
    RUN(clamped_exactly_as_0_1_104_clamped);
    RUN(random_streams_every_tmu_holds_its_units_bias_new_only);
})
