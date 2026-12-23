/* test_icd_nv10_match.c
 *
 * Guards voodoo-cleanroom ICD 0.1.107-nv10, stage S2 (fork retro3dfx-gl,
 * branch retro3dfx-0107-nv10, on top of S1's cff1231; clean-room lane,
 * 2026-12-22): the matcher of the design's section 5.4 -
 * src/mesa/drivers/glide/fxnvmatch.h, pure C, which fxnvdraw.c fxnvClassify
 * runs for every state under GL_NV_register_combiners (fxdd.c
 * fx_check_IsInHardware calls it in the place of the fxd3_classify block).
 * Design: voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md,
 * sections 2, 5.4, 5.5 and the S2 row of section 7.
 *
 * What a claim is checked against: S0b's float reference of the spec,
 * tests/native/nvref.h (written from the spec, apart from the ICD), and the
 * design's table of canonical forms, written out again HERE (form_eval) - not
 * taken from the header. A kind the matcher claims must be, on every register
 * input the test draws (texels, colours, constants, fog; dot products above 1
 * included), what nvref computes for the same state.
 *
 * Every test asserts the new value and the old one: S1 had no matcher (every
 * draw under combiners took the fallback), and where S1 had nothing to compare
 * with, the obvious wrong reading the design rejects (the unclamped BUMP_L
 * form, a cache keyed on the serial, a key over the whole program, the
 * fxd3_classify face-mode decision under combiners, a target rule without the
 * unit-1 exemption).
 *
 * The cache hands a state the answer stored under an EQUAL key, so the key
 * must carry every field the matcher looks at. The last two tests were added
 * after the review of 2026-12-22, whose one-line mutants of the key and
 * liveness code passed the first fifteen: equal keys give equal answers over
 * 20,000 random walks of the change table, and each of eight fields a kind
 * turns on moves the key (perf_1222/icdnv10s2/logs/mutation/native_mutants_round2.*).
 *
 * The header under test is the TRUE SOURCE when this checkout's fork clone
 * (voodoo-cleanroom/build/retro3dfx-gl) carries fxnvmatch.h, else the pinned
 * byte-identical copy fxnvmatch_pin.h beside this file
 * (tests/python/test_icd_nv10_source.py keeps the pin equal to the fork's).
 * The wiring - the per-draw classification, the counters, the trace, the
 * texture-target exemptions, a draw's fate - runs in the real DLL under Wine:
 * voodoo-cleanroom/tools/nv10s2_wine.sh with tools/nv10s2_probe.c.
 */
#include "munit.h"
#include <string.h>
#include <stddef.h>
#include <stdlib.h>
#include <math.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvmatch.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnv10.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnvmatch.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcube.h"
#    define FXNVM_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxnvmatch.h"
#  endif
#endif
#ifndef FXNVMATCH_H
#  include "fxnv10_pin.h"
#  include "fxnvmatch_pin.h"
#  include "fxcube_pin.h"
#  define FXNVM_FROM "pinned copy: tests/native/fxnvmatch_pin.h (== the fork's S2 fxnvmatch.h)"
#endif

#include "nvref.h"

/* GL_NV_register_combiners' enums as the spec's table gives them (the design's
 * Appendix A), written here and not taken from a header */
enum {
    REGISTER_COMBINERS = 0x8522, VAR_A = 0x8523, VAR_B = 0x8524, VAR_C = 0x8525,
    VAR_D = 0x8526, VAR_E = 0x8527, VAR_F = 0x8528, VAR_G = 0x8529,
    CC0 = 0x852A, CC1 = 0x852B, PRI = 0x852C, SEC = 0x852D, SP0 = 0x852E, SP1 = 0x852F,
    DISC = 0x8530, EF = 0x8531, S0S = 0x8532,
    UI = 0x8536, UINV = 0x8537, EXPN = 0x8538, EXPNEG = 0x8539, HBN = 0x853A, HBNEG = 0x853B,
    SID = 0x853C, SNEG = 0x853D, X2 = 0x853E, X4 = 0x853F, XH = 0x8540, BNH = 0x8541,
    NUMGC = 0x854E, CSC = 0x854F, C0STAGE = 0x8550, C1STAGE = 0x8551,
    ZERO = 0, NONE = 0, FOG = 0x0B60, BLUE = 0x1905, ALPHA = 0x1906, RGB = 0x1907,
    TEX0 = 0x84C0, TEX1 = 0x84C1
};

#define NUNITS 2          /* ctx->Const.MaxTextureUnits on the Voodoo 4/5 */
#define MASK_A   FXNVM_MASK_A
#define MASK_RGB (FXNVM_MASK_R | FXNVM_MASK_G | FXNVM_MASK_B)

/* ---- one state, kept twice: the ICD's (fxnv10.h) and the reference's -------- */

typedef struct {
    struct fxnv_state f;
    nvr_state r;
    int bad;              /* a call one of them refused */
} pair_t;

static void pr_init(pair_t *p)
{
    memset(p, 0, sizeof(*p));
    fxnv_init(&p->f);
    nvr_init(&p->r);
}

/* each setter goes to both; a call either refuses marks the pair */
static void c_ngc(pair_t *p, int n)
{
    float v = (float) n;
    int ch;
    if (fxnv_set_param(&p->f, NUMGC, &v, 0, 1, &ch) != 0 || nvr_parameteri(&p->r, NUMGC, n) != 0)
        p->bad = 1;
}

static void c_csc(pair_t *p, int b)
{
    float v = (float) b;
    int ch;
    if (fxnv_set_param(&p->f, CSC, &v, 0, 1, &ch) != 0 || nvr_parameteri(&p->r, CSC, b) != 0)
        p->bad = 1;
}

static void c_const(pair_t *p, unsigned which, const float v[4])
{
    int ch;
    if (fxnv_set_param(&p->f, which, v, 1, 1, &ch) != 0 || nvr_parameterfv(&p->r, which, v) != 0)
        p->bad = 1;
}

static void c_in(pair_t *p, unsigned st, unsigned po, unsigned va, unsigned in, unsigned map,
                 unsigned use)
{
    int ch;
    if (fxnv_set_input(&p->f, NUNITS, st, po, va, in, map, use, 1, &ch) != 0
        || nvr_combiner_input(&p->r, st, po, va, in, map, use) != 0)
        p->bad = 1;
}

static void c_out(pair_t *p, unsigned st, unsigned po, unsigned ab, unsigned cd, unsigned sum,
                  unsigned scale, unsigned bias, int abd, int cdd, int mux)
{
    int ch;
    if (fxnv_set_output(&p->f, NUNITS, st, po, ab, cd, sum, scale, bias, abd, cdd, mux, 1, &ch)
        != 0
        || nvr_combiner_output(&p->r, st, po, ab, cd, sum, scale, bias, abd, cdd, mux) != 0)
        p->bad = 1;
}

static void c_fin(pair_t *p, unsigned va, unsigned in, unsigned map, unsigned use)
{
    int ch;
    if (fxnv_set_final(&p->f, NUNITS, va, in, map, use, 1, &ch) != 0
        || nvr_final_input(&p->r, va, in, map, use) != 0)
        p->bad = 1;
}

/* ---- DOOM 3's five programs, call for call as retail 1.3 makes them ---------
 * voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json (S0a), the design's
 * section 2; each sets only its own fields, as the game does, so whatever the
 * previous pass left stays (the leftovers the matcher must see through) */

static const float AMBV[4] = { 0.5f, 0.115f, 0.8925f, 1.0f };
static const float DIFF[4] = { 0.8f, 0.6f, 0.4f, 1.0f }, SPEC[4] = { 0.3f, 0.3f, 0.5f, 1.0f };

static void fin_abcd_zero(pair_t *p)
{
    c_fin(p, VAR_A, ZERO, UI, RGB);
    c_fin(p, VAR_B, ZERO, UI, RGB);
    c_fin(p, VAR_C, ZERO, UI, RGB);
    c_fin(p, VAR_D, ZERO, UI, RGB);
}

static void prog_A(pair_t *p)
{
    c_ngc(p, 2);
    c_const(p, CC0, AMBV);
    c_in(p, C0STAGE, RGB, VAR_A, CC0, EXPN, RGB);
    c_in(p, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    c_out(p, C0STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 1, 0, 0);
    c_in(p, C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE);
    c_in(p, C1STAGE, ALPHA, VAR_B, TEX1, UI, ALPHA);
    c_out(p, C1STAGE, ALPHA, PRI, DISC, DISC, NONE, NONE, 0, 0, 0);
    fin_abcd_zero(p);
    c_fin(p, VAR_G, PRI, UI, ALPHA);
}

static void prog_P1(pair_t *p)
{
    c_ngc(p, 1);
    c_out(p, C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0);
    fin_abcd_zero(p);
    c_fin(p, VAR_G, TEX0, UI, ALPHA);
}

static void prog_P2(pair_t *p)
{
    c_ngc(p, 1);
    c_in(p, C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB);
    c_in(p, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    c_out(p, C0STAGE, RGB, SP0, DISC, DISC, NONE, NONE, 1, 0, 0);
    c_fin(p, VAR_G, SP0, UI, BLUE);
}

static void prog_P4(pair_t *p)
{
    c_ngc(p, 2);
    c_in(p, C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB);
    c_in(p, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    c_out(p, C0STAGE, RGB, PRI, DISC, DISC, X2, BNH, 1, 0, 0);
    c_out(p, C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0);
    c_out(p, C1STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 0, 0, 0);
    c_in(p, C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE);
    c_in(p, C1STAGE, ALPHA, VAR_B, PRI, UI, BLUE);
    c_out(p, C1STAGE, ALPHA, PRI, DISC, DISC, X2, BNH, 0, 0, 0);
    c_fin(p, VAR_D, PRI, UI, RGB);
    c_fin(p, VAR_A, ZERO, UI, RGB);
    c_fin(p, VAR_B, ZERO, UI, RGB);
    c_fin(p, VAR_C, ZERO, UI, RGB);
    c_fin(p, VAR_G, PRI, UI, ALPHA);
}

/* P3 and P5: v = FXNVM_V_MODULATE, _INVERSE or _IGNORE (the stage's vertex colour) */
static void prog_P3(pair_t *p, int v, const float c1[4])
{
    c_ngc(p, 1);
    c_in(p, C0STAGE, RGB, VAR_A, TEX0, UI, RGB);
    if (v == FXNVM_V_MODULATE)
        c_in(p, C0STAGE, RGB, VAR_B, PRI, UI, RGB);
    else if (v == FXNVM_V_INVERSE)
        c_in(p, C0STAGE, RGB, VAR_B, PRI, UINV, RGB);
    else
        c_in(p, C0STAGE, RGB, VAR_B, ZERO, UINV, RGB);
    c_in(p, C0STAGE, RGB, VAR_C, TEX1, UI, RGB);
    c_in(p, C0STAGE, RGB, VAR_D, CC1, UI, RGB);
    c_out(p, C0STAGE, RGB, SP0, SP1, DISC, NONE, NONE, 0, 0, 0);
    c_fin(p, VAR_A, SP1, UI, RGB);
    c_fin(p, VAR_B, SP0, UI, RGB);
    c_fin(p, VAR_C, ZERO, UI, RGB);
    c_fin(p, VAR_D, ZERO, UI, RGB);
    c_fin(p, VAR_G, ZERO, UI, ALPHA);
    c_const(p, CC1, c1);
}

/* the seven programs DOOM 3's NV10 back end draws with, each with its colour
 * mask (section 2: P1, P2, P4 and A write destination alpha only; P3/P5 RGB) */
#define NPROG 7
enum { G_A, G_P1, G_P2, G_P4, G_P3M, G_P3I, G_P3G };
static const char *const PNAME[NPROG] = { "A", "P1", "P2", "P4", "P3 modulate", "P3 inverse",
                                          "P3 ignore" };
static const int PKIND[NPROG] = { FXNVM_AMB, FXNVM_FALLOFF, FXNVM_BUMP_L, FXNVM_SPEC,
                                  FXNVM_COLOR, FXNVM_COLOR, FXNVM_COLOR };
static const int PVAR[NPROG] = { 0, 0, 0, 0, FXNVM_V_MODULATE, FXNVM_V_INVERSE, FXNVM_V_IGNORE };
static const unsigned PMASK[NPROG] = { MASK_A, MASK_A, MASK_A, MASK_A, MASK_RGB, MASK_RGB,
                                       MASK_RGB };

static void run_prog(pair_t *p, int g)
{
    switch (g) {
    case G_A:   prog_A(p); break;
    case G_P1:  prog_P1(p); break;
    case G_P2:  prog_P2(p); break;
    case G_P4:  prog_P4(p); break;
    case G_P3M: prog_P3(p, FXNVM_V_MODULATE, DIFF); break;
    case G_P3I: prog_P3(p, FXNVM_V_INVERSE, DIFF); break;
    default:    prog_P3(p, FXNVM_V_IGNORE, DIFF); break;
    }
}

/* ---- the canonical forms, from the design's table (section 5.4) -------------
 * written here independently of fxnvmatch.h: a texel's EXPAND_NORMAL, the dot
 * product, the general combiners' [-1, 1] clamp */

static float ex(float t) { return 2.0f * (t > 0.0f ? t : 0.0f) - 1.0f; }
static float clampf_(float x, float lo, float hi) { return x < lo ? lo : x > hi ? hi : x; }
static float pos(float x) { return x > 0.0f ? x : 0.0f; }
static float dot_ex(const float a[4], const float b[4])
{
    float x[3], y[3];
    int i;
    for (i = 0; i < 3; i++) {
        x[i] = ex(a[i]);
        y[i] = ex(b[i]);
    }
    return x[0] * y[0] + x[1] * y[1] + x[2] * y[2];
}

/* sb(v) = clamp(2 (v - 1/2)) */
static float sb(float v) { return clampf_((v - 0.5f) * 2.0f, -1.0f, 1.0f); }

/* the value a kind computes for one fragment: alpha (out[3]) for the four
 * destination-alpha kinds, RGB (out[0..2]) for COLOR */
static void form_eval(int kind, int variant, const nvr_state *s, const nvr_frag *f, float out[4])
{
    const float *t0 = f->tex[0], *t1 = f->tex[1];
    float y;
    int i;
    switch (kind) {
    case FXNVM_FALLOFF:
        out[3] = t0[3];
        break;
    case FXNVM_BUMP_L:
        out[3] = pos(clampf_(dot_ex(t1, t0), -1.0f, 1.0f));
        break;
    case FXNVM_SPEC:
        y = pos(sb(dot_ex(t1, t0)));
        out[3] = pos(sb(y * y));
        break;
    case FXNVM_AMB:
        out[3] = pos(clampf_(dot_ex(s->ccc[0], t0), -1.0f, 1.0f)) * t1[3];
        break;
    case FXNVM_COLOR:
        for (i = 0; i < 3; i++) {
            float v = variant == FXNVM_V_MODULATE ? f->primary[i]
                    : variant == FXNVM_V_INVERSE ? 1.0f - f->primary[i] : 1.0f;
            out[i] = t0[i] * v * t1[i] * s->ccc[1][i];
        }
        break;
    }
}

/* ---- random register inputs ------------------------------------------------------- */

static unsigned rng = 0x2545F491u;
static unsigned rnd(void)
{
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return rng;
}

/* in [0, 1]; one draw in eight an edge (0, 1/2 or 1) */
static float rnd01(void)
{
    unsigned u = rnd();
    if ((u & 7u) == 0u)
        return (float) ((u >> 3) % 3u) * 0.5f;
    return (float) (u >> 8) / 16777215.0f;
}

/* one fragment, and fresh constants in the state (never NaN: S1's cross-track
 * note - nvref keeps a NaN constant, the ICD stores 0) */
static void rnd_frag(nvr_frag *f, nvr_state *s)
{
    int i, c;
    memset(f, 0, sizeof(*f));
    for (c = 0; c < 4; c++)
        f->primary[c] = rnd01();
    for (c = 0; c < 3; c++) {
        f->secondary[c] = rnd01();
        f->fog_color[c] = rnd01();
    }
    f->fog_factor = rnd01();
    f->fog_enabled = (int) (rnd() & 1u);
    for (i = 0; i < NUNITS; i++) {
        f->tex_enabled[i] = 1;
        for (c = 0; c < 4; c++)
            f->tex[i][c] = rnd01();
    }
    for (i = 0; i < 2; i++)
        for (c = 0; c < 4; c++)
            s->ccc[i][c] = rnd01();
}

static int differs(float a, float b) { return !(fabsf(a - b) <= 4e-6f); }

/* Does nvref compute the kind's form for this state, on n random fragments
 * (fresh constants each)? 1 yes; 0 a fragment differs; -1 nvref refuses the
 * state. *dots1 counts fragments whose TEX1.TEX0 dot is above 1. */
static int nvref_agrees(const nvr_state *s0, unsigned mask, int kind, int variant, int n,
                        int *dots1)
{
    nvr_state s = *s0;
    int i, c;
    for (i = 0; i < n; i++) {
        nvr_frag f;
        float o[4], e[4];
        rnd_frag(&f, &s);
        if (nvr_eval(&s, &f, o) != 0)
            return -1;
        form_eval(kind, variant, &s, &f, e);
        if (dots1 && dot_ex(f.tex[1], f.tex[0]) > 1.0f)
            (*dots1)++;
        if (mask & MASK_A) {
            if (differs(o[3], e[3]))
                return 0;
        } else {
            for (c = 0; c < 3; c++)
                if (differs(o[c], e[c]))
                    return 0;
        }
    }
    return 1;
}

/* Does nvref give the same result for two states on n random fragments? */
static int nvref_same(const nvr_state *a0, const nvr_state *b0, unsigned mask, int n)
{
    nvr_state a = *a0, b = *b0;
    int i, c;
    for (i = 0; i < n; i++) {
        nvr_frag f;
        float o[4], p[4];
        unsigned save = rng;
        rnd_frag(&f, &a);
        rng = save;
        rnd_frag(&f, &b);
        if (nvr_eval(&a, &f, o) != 0 || nvr_eval(&b, &f, p) != 0)
            return 0;
        if (mask & MASK_A) {
            if (differs(o[3], p[3]))
                return 0;
        } else {
            for (c = 0; c < 3; c++)
                if (differs(o[c], p[c]))
                    return 0;
        }
    }
    return 1;
}

static struct fxnvm_arena arena;

static int kind_of(const struct fxnv_state *s, unsigned mask, int *variant)
{
    return fxnvm_match(&arena, s, mask, variant);
}

/* ---- one-field changes of a state ------------------------------------------------------
 * Every field the program state has, set to every value GL accepts for it, one
 * at a time: the inputs (register, mapping, component), the outputs (three
 * registers, scale, bias, the dot and mux flags), the final inputs, the number
 * of general combiners and the colour-sum clamp. */

static const unsigned INREGS[] = { ZERO, CC0, CC1, FOG, PRI, SEC, SP0, SP1, TEX0, TEX1 };
static const unsigned FINREGS[] = { ZERO, CC0, CC1, FOG, PRI, SEC, SP0, SP1, TEX0, TEX1, EF, S0S };
static const unsigned MAPS[] = { UI, UINV, EXPN, EXPNEG, HBN, HBNEG, SID, SNEG };
static const unsigned USES[] = { RGB, ALPHA, BLUE };
static const unsigned OUTREGS[] = { DISC, PRI, SEC, SP0, SP1, TEX0, TEX1 };
static const unsigned SCALES[] = { NONE, X2, X4, XH };
static const unsigned BIASES[] = { NONE, BNH };
#define N(a) ((int) (sizeof(a) / sizeof((a)[0])))

/* the number of one-field changes: inputs 16 x (10 + 8 + 3), outputs 4 x
 * (3 x 7 + 4 + 2 + 3 x 2), final 7 x (12 + 2 + 3), NUM 2, clamp 2 */
#define NCHG (16 * (N(INREGS) + N(MAPS) + N(USES)) + 4 * (3 * N(OUTREGS) + N(SCALES) \
              + N(BIASES) + 6) + 7 * (N(FINREGS) + 2 + N(USES)) + 4)

/* apply change k to p (a copy of a program's state); 0 when k is a no-op
 * (the field already holds that value) */
static int apply_change(pair_t *p, int k)
{
    int st, po, va, fi;
    if (k < 16 * (N(INREGS) + N(MAPS) + N(USES))) {
        const int per = N(INREGS) + N(MAPS) + N(USES);
        const struct fxnv_input *in;
        unsigned r, m, u;
        int j = k % per, slot = k / per;
        st = slot / 8;
        po = (slot / 4) % 2;
        va = slot % 4;
        in = &p->f.stage[st][po].in[va];
        r = in->input;
        m = in->mapping;
        u = in->usage;
        if (j < N(INREGS))
            r = INREGS[j];
        else if (j < N(INREGS) + N(MAPS))
            m = MAPS[j - N(INREGS)];
        else
            u = USES[j - N(INREGS) - N(MAPS)];
        if (r == in->input && m == in->mapping && u == in->usage)
            return 0;
        c_in(p, C0STAGE + (unsigned) st, po ? ALPHA : RGB, VAR_A + (unsigned) va, r, m, u);
        return 1;
    }
    k -= 16 * (N(INREGS) + N(MAPS) + N(USES));
    if (k < 4 * (3 * N(OUTREGS) + N(SCALES) + N(BIASES) + 6)) {
        const int per = 3 * N(OUTREGS) + N(SCALES) + N(BIASES) + 6;
        const struct fxnv_portion *o;
        unsigned d[3], sc, bi;
        int f[3], j = k % per, slot = k / per;
        st = slot / 2;
        po = slot % 2;
        o = &p->f.stage[st][po];
        d[0] = o->ab;
        d[1] = o->cd;
        d[2] = o->sum;
        sc = o->scale;
        bi = o->bias;
        f[0] = (int) o->abDot;
        f[1] = (int) o->cdDot;
        f[2] = (int) o->muxSum;
        if (j < 3 * N(OUTREGS))
            d[j / N(OUTREGS)] = OUTREGS[j % N(OUTREGS)];
        else if (j < 3 * N(OUTREGS) + N(SCALES))
            sc = SCALES[j - 3 * N(OUTREGS)];
        else if (j < 3 * N(OUTREGS) + N(SCALES) + N(BIASES))
            bi = BIASES[j - 3 * N(OUTREGS) - N(SCALES)];
        else {
            int q = j - 3 * N(OUTREGS) - N(SCALES) - N(BIASES);
            f[q / 2] = q % 2;
        }
        if (d[0] == o->ab && d[1] == o->cd && d[2] == o->sum && sc == o->scale && bi == o->bias
            && f[0] == (int) o->abDot && f[1] == (int) o->cdDot && f[2] == (int) o->muxSum)
            return 0;
        c_out(p, C0STAGE + (unsigned) st, po ? ALPHA : RGB, d[0], d[1], d[2], sc, bi, f[0], f[1],
              f[2]);
        return 1;
    }
    k -= 4 * (3 * N(OUTREGS) + N(SCALES) + N(BIASES) + 6);
    if (k < 7 * (N(FINREGS) + 2 + N(USES))) {
        const int per = N(FINREGS) + 2 + N(USES);
        const struct fxnv_input *in;
        unsigned r, m, u;
        int j = k % per;
        fi = k / per;
        in = &p->f.fin[fi];
        r = in->input;
        m = in->mapping;
        u = in->usage;
        if (j < N(FINREGS))
            r = FINREGS[j];
        else if (j < N(FINREGS) + 2)
            m = j == N(FINREGS) ? UI : UINV;
        else
            u = USES[j - N(FINREGS) - 2];
        if (r == in->input && m == in->mapping && u == in->usage)
            return 0;
        c_fin(p, VAR_A + (unsigned) fi, r, m, u);
        return 1;
    }
    k -= 7 * (N(FINREGS) + 2 + N(USES));
    if (k < 2) {
        if (p->f.numGeneral == k + 1)
            return 0;
        c_ngc(p, k + 1);
        return 1;
    }
    if ((int) p->f.colorSumClamp == k - 2)
        return 0;
    c_csc(p, k - 2);
    return 1;
}

/* ===================================================================================== */

TEST(header_under_test)
{
    printf("    header: %s\n", FXNVM_FROM);
    CHECK_EQ_I(FXNVM_KEYW, 1 + 2 * 2 * 7 + 7);
    CHECK_EQ_I(FXNVM_CACHE, 8);
}

/* The five programs under their masks give their kinds (P3/P5 with each V).
 * Old value - S1 had no matcher: fxnv_s1_fallback drew every one of them with
 * source alpha 0 (alpha only) or dropped it (RGB). */
TEST(the_five_programs_give_their_kinds)
{
    int g;
    for (g = 0; g < NPROG; g++) {
        pair_t p;
        int v, k;
        pr_init(&p);
        run_prog(&p, g);
        CHECK(!p.bad, PNAME[g]);
        k = kind_of(&p.f, PMASK[g], &v);
        if (k != PKIND[g] || v != PVAR[g])
            printf("    %s: kind %s/%s, expected %s/%s\n", PNAME[g], fxnvm_kind_name(k),
                   fxnvm_variant_name(v), fxnvm_kind_name(PKIND[g]), fxnvm_variant_name(PVAR[g]));
        CHECK_EQ_I(k, PKIND[g]);
        CHECK_EQ_I(v, PVAR[g]);
        /* old: S1's fallback for the same draw */
        CHECK_EQ_I(fxnv_s1_fallback((PMASK[g] & FXNVM_MASK_R) != 0, (PMASK[g] & FXNVM_MASK_G) != 0,
                                    (PMASK[g] & FXNVM_MASK_B) != 0),
                   PMASK[g] == MASK_A ? FXNV_S1_ZERO : FXNV_S1_DROP);
        /* a mask writing both alpha and colour has no form; a mask writing
         * nothing neither */
        CHECK_EQ_I(kind_of(&p.f, MASK_A | MASK_RGB, &v), FXNVM_UNKNOWN);
        CHECK_EQ_I(kind_of(&p.f, 0u, &v), FXNVM_UNKNOWN);
    }
    /* the spec's initial state is no DOOM 3 program */
    {
        pair_t p;
        int v;
        pr_init(&p);
        CHECK_EQ_I(kind_of(&p.f, MASK_A, &v), FXNVM_UNKNOWN);
        CHECK_EQ_I(kind_of(&p.f, MASK_RGB, &v), FXNVM_UNKNOWN);
    }
}

/* Leftovers: each program applied after every other one (DOOM 3 issues only
 * its own fields) still gives its kind */
TEST(each_program_after_any_other_keeps_its_kind)
{
    int g, h, bad = 0;
    for (h = 0; h < NPROG; h++)
        for (g = 0; g < NPROG; g++) {
            pair_t p;
            int v, k;
            pr_init(&p);
            run_prog(&p, h);
            run_prog(&p, g);
            k = kind_of(&p.f, PMASK[g], &v);
            if (p.bad || k != PKIND[g] || v != PVAR[g]) {
                printf("    %s after %s: %s/%s\n", PNAME[g], PNAME[h], fxnvm_kind_name(k),
                       fxnvm_variant_name(v));
                bad++;
            }
        }
    CHECK_EQ_I(bad, 0);
}

/* On random register inputs, dot products above 1 included, what a program is
 * claimed to compute is nvref's evaluation, for every program after every
 * other (leftovers). Old value: the unclamped BUMP_L, max(0, dot), differs. */
TEST(each_claim_equals_nvref_on_random_inputs)
{
    int g, h, dots1 = 0, unclamped_diff = 0, unclamped_spec_diff = 0;
    float maxdiff = 0.0f;
    for (h = 0; h < NPROG; h++)
        for (g = 0; g < NPROG; g++) {
            pair_t p;
            int k, v = 0;
            pr_init(&p);
            run_prog(&p, h);
            run_prog(&p, g);
            /* the matcher's claim, kind and variant, is what nvref is held to */
            k = kind_of(&p.f, PMASK[g], &v);
            CHECK(k != FXNVM_UNKNOWN, "the program is claimed");
            if (k == FXNVM_UNKNOWN)
                continue;
            CHECK_EQ_I(nvref_agrees(&p.r, PMASK[g], k, v, 400, &dots1), 1);
        }
    CHECK(dots1 > 500, "random inputs reach dot products above 1");
    /* the old value: the bump pass read as max(0, N.L) without the combiner's clamp */
    {
        pair_t p;
        int i;
        pr_init(&p);
        prog_P2(&p);
        for (i = 0; i < 4000; i++) {
            nvr_frag f;
            float o[4], d;
            rnd_frag(&f, &p.r);
            (void) nvr_eval(&p.r, &f, o);
            d = fabsf(pos(dot_ex(f.tex[1], f.tex[0])) - o[3]);
            if (d > 4e-6f)
                unclamped_diff++;
            if (d > maxdiff)
                maxdiff = d;
        }
        pr_init(&p);
        prog_P4(&p);
        for (i = 0; i < 4000; i++) {
            nvr_frag f;
            float o[4], y;
            rnd_frag(&f, &p.r);
            (void) nvr_eval(&p.r, &f, o);
            y = sb(dot_ex(f.tex[1], f.tex[0]));   /* the max(0) before the square left out */
            if (differs(pos(sb(y * y)), o[3]))
                unclamped_spec_diff++;
        }
    }
    printf("    %d fragment(s) with N.L above 1; the unclamped BUMP_L differs on %d of 4000 "
           "(by up to %.3f), the SPEC form squaring without max(0) on %d\n",
           dots1, unclamped_diff, (double) maxdiff, unclamped_spec_diff);
    CHECK(unclamped_diff > 100, "old: the unclamped form differs from nvref");
    CHECK(maxdiff > 0.5f, "old: by more than half the range");
    CHECK(unclamped_spec_diff > 100, "old: SPEC squaring a negative differs");
}

/* the arguments each program leaves DEAD under its mask (the design's 5.4,
 * step 2), listed by hand: change k of apply_change by field. A dead field,
 * set to any value GL accepts, keeps the kind and the cache key - and nvref
 * confirms it is dead (the result does not move). Old value: a key over the
 * whole program changes. */
static int dead_field(int g, int k)
{
    const int nin = 16 * (N(INREGS) + N(MAPS) + N(USES));
    const int nout = 4 * (3 * N(OUTREGS) + N(SCALES) + N(BIASES) + 6);
    const int nfin = 7 * (N(FINREGS) + 2 + N(USES));
    int st, po, va, fi;
    if (k < nin) {
        int slot = k / (N(INREGS) + N(MAPS) + N(USES));
        st = slot / 8;
        po = (slot / 4) % 2;
        va = slot % 4;
        switch (g) {
        case G_A:  /* live: stage 0 RGB A B; stage 1 alpha A B */
            return !((st == 0 && po == 0 && va < 2) || (st == 1 && po == 1 && va < 2));
        case G_P1: /* live: nothing in the general combiners */
            return 1;
        case G_P2: /* live: stage 0 RGB A B */
            return !(st == 0 && po == 0 && va < 2);
        case G_P4: /* live: stage 0 RGB A B; stage 1 alpha A B */
            return !((st == 0 && po == 0 && va < 2) || (st == 1 && po == 1 && va < 2));
        default:   /* P3: live: stage 0 RGB A-D */
            return !(st == 0 && po == 0);
        }
    }
    k -= nin;
    if (k < nout) {
        /* the outputs: only the second stage of a one-stage program, and the
         * stage-1 RGB portion of P4 (it writes PRIMARY's RGB after stage 1;
         * the final combiner reads PRIMARY's alpha) are dead for every value -
         * an output elsewhere can be made to write a register that is read */
        int slot = k / (3 * N(OUTREGS) + N(SCALES) + N(BIASES) + 6);
        st = slot / 2;
        po = slot % 2;
        if (st == 1 && (g == G_P1 || g == G_P2 || g >= G_P3M))
            return 1;
        if (st == 1 && po == 0 && (g == G_A || g == G_P4))
            return 1;
        return 0;
    }
    k -= nout;
    if (k < nfin) {
        fi = k / (N(FINREGS) + 2 + N(USES));
        if (PMASK[g] == MASK_A)
            return fi < 6;            /* only G is read */
        return fi == 4 || fi == 5 || fi == 6;   /* E, F unless E_TIMES_F is read; G */
    }
    k -= nfin;
    if (k < 2)
        return 0;                     /* NUM_GENERAL_COMBINERS: never dead */
    return 1;                         /* the colour-sum clamp: no program reads SPARE0+SECONDARY */
}

TEST(dead_arguments_keep_the_kind_and_the_key)
{
    int g, k, tried = 0, kept = 0, wholekey_moved = 0, bad = 0;
    for (g = 0; g < NPROG; g++) {
        pair_t base;
        unsigned key0[FXNVM_KEYW];
        pr_init(&base);
        run_prog(&base, g);
        fxnvm_key(&base.f, PMASK[g], key0);
        for (k = 0; k < NCHG; k++) {
            pair_t p = base;
            unsigned key1[FXNVM_KEYW];
            int v, kind;
            if (!dead_field(g, k))
                continue;
            if (!apply_change(&p, k) || p.bad)
                continue;
            tried++;
            kind = kind_of(&p.f, PMASK[g], &v);
            fxnvm_key(&p.f, PMASK[g], key1);
            if (kind == PKIND[g] && v == PVAR[g] && !memcmp(key0, key1, sizeof(key0)))
                kept++;
            else {
                if (bad < 8)
                    printf("    %s: dead change %d gave %s/%s (key %s)\n", PNAME[g], k,
                           fxnvm_kind_name(kind), fxnvm_variant_name(v),
                           memcmp(key0, key1, sizeof(key0)) ? "moved" : "kept");
                bad++;
            }
            /* nvref: the field is indeed dead */
            if (!nvref_same(&base.r, &p.r, PMASK[g], 64)) {
                if (bad < 8)
                    printf("    %s: change %d is not dead by nvref\n", PNAME[g], k);
                bad++;
            }
            /* old: a key over the whole program (every field but the
             * constants and the serial) moves */
            if (memcmp(base.f.stage, p.f.stage, sizeof(base.f.stage))
                || memcmp(base.f.fin, p.f.fin, sizeof(base.f.fin))
                || base.f.colorSumClamp != p.f.colorSumClamp)
                wholekey_moved++;
        }
    }
    printf("    %d dead change(s): %d kept kind and key; a whole-program key moved on %d\n",
           tried, kept, wholekey_moved);
    CHECK(tried > 1500, "enough dead changes tried");
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(kept, tried);
    CHECK_EQ_I(wholekey_moved, tried);
}

/* A live argument changed - one the design names, each moving nvref's result -
 * gives unknown, and moves the cache key (the converse of a dead argument's
 * kept key: a key that missed a live argument would hand the changed state the
 * cached kind). Old value: keeping the program's kind would be wrong (nvref
 * disagrees with the form on the changed state). */
typedef struct { int g; const char *what; void (*fn)(pair_t *); } livechg_t;
static void l_p2_a_tex0(pair_t *p) { c_in(p, C0STAGE, RGB, VAR_A, TEX0, EXPN, RGB); }
static void l_p2_a_ui(pair_t *p) { c_in(p, C0STAGE, RGB, VAR_A, TEX1, UI, RGB); }
static void l_p2_nodot(pair_t *p) { c_out(p, C0STAGE, RGB, SP0, DISC, DISC, NONE, NONE, 0, 0, 0); }
static void l_p2_x2(pair_t *p) { c_out(p, C0STAGE, RGB, SP0, DISC, DISC, X2, NONE, 1, 0, 0); }
static void l_p2_g_alpha(pair_t *p) { c_fin(p, VAR_G, SP0, UI, ALPHA); }
static void l_p2_g_inv(pair_t *p) { c_fin(p, VAR_G, SP0, UINV, BLUE); }
static void l_p4_sid(pair_t *p)
{
    /* both: with one of them still max(0, X), X x max(0, X) is max(0, X)^2 -
     * nvref agrees with SPEC there, and the matcher's unknown is merely safe */
    c_in(p, C1STAGE, ALPHA, VAR_A, PRI, SID, BLUE);
    c_in(p, C1STAGE, ALPHA, VAR_B, PRI, SID, BLUE);
}
static void l_p4_nobias(pair_t *p) { c_out(p, C0STAGE, RGB, PRI, DISC, DISC, X2, NONE, 1, 0, 0); }
static void l_p4_s1x1(pair_t *p) { c_out(p, C1STAGE, ALPHA, PRI, DISC, DISC, NONE, NONE, 0, 0, 0); }
static void l_p4_ngc1(pair_t *p) { c_ngc(p, 1); }
static void l_a_c0ui(pair_t *p) { c_in(p, C0STAGE, RGB, VAR_A, CC0, UI, RGB); }
static void l_a_b_tex0(pair_t *p) { c_in(p, C1STAGE, ALPHA, VAR_B, TEX0, UI, ALPHA); }
static void l_a_a_alpha(pair_t *p) { c_in(p, C1STAGE, ALPHA, VAR_A, PRI, UI, ALPHA); }
static void l_p1_tex1(pair_t *p) { c_fin(p, VAR_G, TEX1, UI, ALPHA); }
static void l_p1_inv(pair_t *p) { c_fin(p, VAR_G, TEX0, UINV, ALPHA); }
static void l_p3_d_c0(pair_t *p) { c_in(p, C0STAGE, RGB, VAR_D, CC0, UI, RGB); }
static void l_p3_c_tex0(pair_t *p) { c_in(p, C0STAGE, RGB, VAR_C, TEX0, UI, RGB); }
static void l_p3_nocd(pair_t *p) { c_out(p, C0STAGE, RGB, SP0, DISC, DISC, NONE, NONE, 0, 0, 0); }
static void l_p3_finc(pair_t *p) { c_fin(p, VAR_C, TEX1, UI, RGB); }
static void l_p3_sum(pair_t *p) { c_out(p, C0STAGE, RGB, DISC, DISC, SP0, NONE, NONE, 0, 0, 0); }

TEST(live_arguments_change_the_kind)
{
    static const livechg_t L[] = {
        { G_P2, "P2 A reads TEX0", l_p2_a_tex0 },
        { G_P2, "P2 A unsigned identity", l_p2_a_ui },
        { G_P2, "P2 AB a product, not a dot", l_p2_nodot },
        { G_P2, "P2 scale by two", l_p2_x2 },
        { G_P2, "P2 G reads SPARE0's alpha", l_p2_g_alpha },
        { G_P2, "P2 G inverted", l_p2_g_inv },
        { G_P4, "P4 stage 1 A and B signed identity (no max(0) before the square)", l_p4_sid },
        { G_P4, "P4 stage 0 without the bias", l_p4_nobias },
        { G_P4, "P4 stage 1 without scale and bias", l_p4_s1x1 },
        { G_P4, "P4 with one general combiner", l_p4_ngc1 },
        { G_A, "A C0 unsigned identity", l_a_c0ui },
        { G_A, "A stage 1 B reads TEX0", l_a_b_tex0 },
        { G_A, "A stage 1 A reads PRIMARY's alpha", l_a_a_alpha },
        { G_P1, "P1 G reads TEX1", l_p1_tex1 },
        { G_P1, "P1 G inverted", l_p1_inv },
        { G_P3M, "P3 D reads C0", l_p3_d_c0 },
        { G_P3M, "P3 C reads TEX0", l_p3_c_tex0 },
        { G_P3M, "P3 CD discarded (final A reads SPARE1 unwritten)", l_p3_nocd },
        { G_P3I, "P3 final C reads TEX1", l_p3_finc },
        { G_P3G, "P3 AB + CD to SPARE0 (sum)", l_p3_sum },
    };
    int i;
    for (i = 0; i < N(L); i++) {
        pair_t p;
        unsigned k0[FXNVM_KEYW], k1[FXNVM_KEYW];
        int v, k, old;
        pr_init(&p);
        run_prog(&p, L[i].g);
        fxnvm_key(&p.f, PMASK[L[i].g], k0);
        L[i].fn(&p);
        CHECK(!p.bad, L[i].what);
        fxnvm_key(&p.f, PMASK[L[i].g], k1);
        CHECK(memcmp(k0, k1, sizeof(k0)) != 0, L[i].what);
        k = kind_of(&p.f, PMASK[L[i].g], &v);
        old = nvref_agrees(&p.r, PMASK[L[i].g], PKIND[L[i].g], PVAR[L[i].g], 400, NULL);
        if (k != FXNVM_UNKNOWN || old != 0)
            printf("    %s: kind %s, old form agrees %d\n", L[i].what, fxnvm_kind_name(k), old);
        CHECK_EQ_I(k, FXNVM_UNKNOWN);
        CHECK_EQ_I(old, 0);
    }
}

/* Every one-field change of every program (and a sample of two-field ones):
 * wherever the matcher claims a kind, nvref computes that kind's form. Old
 * value: a matcher keyed on the registers a program reads (not on what it
 * does with them) claims programs nvref disagrees with. */
static void live_regs(const struct fxnv_state *s, unsigned mask, unsigned out[FXNVM_KEYW])
{
    int i;
    fxnvm_key(s, mask, out);
    for (i = 1; i < FXNVM_KEYW; i++)
        out[i] = (out[i] & 0x80000000u) ? (out[i] & 0x8000000Fu) : 0u;
    out[0] &= 15u;   /* the mask only */
}

TEST(every_claim_on_changed_programs_is_sound)
{
    int g, k, claims = 0, unknowns = 0, refused = 0, wrong = 0, naive_wrong = 0, pairs = 0;
    int kinds[FXNVM_NKINDS];
    memset(kinds, 0, sizeof(kinds));
    for (g = 0; g < NPROG; g++) {
        pair_t base;
        unsigned regs0[FXNVM_KEYW];
        int t;
        pr_init(&base);
        run_prog(&base, g);
        live_regs(&base.f, PMASK[g], regs0);
        for (t = 0; t < NCHG + 3000; t++) {
            pair_t p = base;
            unsigned regs1[FXNVM_KEYW];
            int v, kind, ok;
            if (t < NCHG) {
                if (!apply_change(&p, t))
                    continue;
            } else {
                /* two random changes */
                k = (int) (rnd() % (unsigned) NCHG);
                (void) apply_change(&p, k);
                k = (int) (rnd() % (unsigned) NCHG);
                (void) apply_change(&p, k);
                pairs++;
            }
            if (p.bad) {
                refused++;
                continue;
            }
            kind = kind_of(&p.f, PMASK[g], &v);
            if (kind == FXNVM_UNKNOWN) {
                unknowns++;
                /* the old, naive matcher: same registers read -> the base kind */
                live_regs(&p.f, PMASK[g], regs1);
                if (!memcmp(regs0, regs1, sizeof(regs0))
                    && nvref_agrees(&p.r, PMASK[g], PKIND[g], PVAR[g], 200, NULL) == 0)
                    naive_wrong++;
                continue;
            }
            claims++;
            kinds[kind]++;
            ok = nvref_agrees(&p.r, PMASK[g], kind, v, 200, NULL);
            if (ok != 1) {
                if (wrong < 8)
                    printf("    %s change %d: claimed %s/%s, nvref %s\n", PNAME[g], t,
                           fxnvm_kind_name(kind), fxnvm_variant_name(v),
                           ok < 0 ? "refuses the state" : "disagrees");
                wrong++;
            }
        }
    }
    printf("    %d claim(s) (falloff %d, bump_l %d, spec %d, amb %d, color %d), %d unknown, "
           "%d refused by GL (%d two-field samples); wrong claims %d; the naive matcher "
           "wrong on %d\n",
           claims, kinds[FXNVM_FALLOFF], kinds[FXNVM_BUMP_L], kinds[FXNVM_SPEC], kinds[FXNVM_AMB],
           kinds[FXNVM_COLOR], unknowns, refused, pairs, wrong, naive_wrong);
    CHECK(claims > 2000, "enough claims checked");
    CHECK(unknowns > 1000, "enough changes are live");
    CHECK_EQ_I(wrong, 0);
    CHECK(naive_wrong > 50, "old: a register-set matcher claims wrongly");
}

/* ---- the structural cache -------------------------------------------------------- */

static int count_distinct(unsigned keys[][FXNVM_KEYW], int n)
{
    int i, j, d = 0;
    for (i = 0; i < n; i++) {
        for (j = 0; j < i; j++)
            if (!memcmp(keys[i], keys[j], sizeof(keys[0])))
                break;
        d += j == i;
    }
    return d;
}

/* one frame's interaction passes, in DOOM 3's order (section 2.1): per light
 * and surface P1, P2, P3, P4, P5 (P5 is P3's program with the specular
 * colour), an ambient light A and P3; the vertex-colour mode varies by stage */
#define NFRAME 17
static const int FRAME[NFRAME] = { G_P1, G_P2, G_P3M, G_P4, -G_P3M,
                                   G_P1, G_P2, G_P3G, G_P4, -G_P3G,
                                   G_A, G_P3I,
                                   G_P1, G_P2, G_P3M, G_P4, -G_P3M };

static void run_pass(pair_t *p, int f)
{
    if (f < 0)
        prog_P3(p, -f == G_P3M ? FXNVM_V_MODULATE : -f == G_P3I ? FXNVM_V_INVERSE
                                                  : FXNVM_V_IGNORE, SPEC);
    else
        run_prog(p, f);
}
static int pass_mask(int f) { return (int) (f < 0 ? MASK_RGB : PMASK[f]); }

/* the 7 programs give 7 keys (the 5 programs, P3/P5 with 3 V); a constant
 * changed keeps the key; a colour mask changed moves it. Old value: the whole
 * program as the key gives one per pass (leftovers differ) */
TEST(seven_keys_a_constant_keeps_the_key_a_mask_moves_it)
{
    static unsigned keys[NFRAME][FXNVM_KEYW];
    struct fxnv_state whole[NFRAME];
    pair_t p;
    int i, j, dw = 0;
    pr_init(&p);
    for (i = 0; i < NFRAME; i++) {
        run_pass(&p, FRAME[i]);
        fxnvm_key(&p.f, (unsigned) pass_mask(FRAME[i]), keys[i]);
        whole[i] = p.f;
        whole[i].serial = 0;
        memset(whole[i].c0, 0, sizeof(whole[i].c0));
        memset(whole[i].c1, 0, sizeof(whole[i].c1));
    }
    CHECK(!p.bad, "the frame's calls");
    CHECK_EQ_I(count_distinct(keys, NFRAME), 7);
    for (i = 0; i < NFRAME; i++) {
        for (j = 0; j < i; j++)
            if (!memcmp(&whole[i], &whole[j], sizeof(whole[0])))
                break;
        dw += j == i;
    }
    printf("    one frame: %d passes, %d structural keys, %d distinct whole programs\n",
           NFRAME, count_distinct(keys, NFRAME), dw);
    CHECK(dw > 7, "old: the whole program as a key gives more");
    /* the 7 keys hash apart */
    {
        unsigned h[NFRAME];
        int n = 0, a, b, coll = 0;
        for (i = 0; i < NFRAME; i++)
            h[n++] = fxnvm_hash(keys[i]);
        for (a = 0; a < n; a++)
            for (b = 0; b < a; b++)
                if (h[a] == h[b] && memcmp(keys[a], keys[b], sizeof(keys[0])))
                    coll++;
        CHECK_EQ_I(coll, 0);
    }
    /* a constant changed: same key, the serial moved */
    {
        pair_t q;
        unsigned k0[FXNVM_KEYW], k1[FXNVM_KEYW], s0;
        static const float other[4] = { 0.1f, 0.9f, 0.2f, 0.5f };
        pr_init(&q);
        prog_P3(&q, FXNVM_V_MODULATE, DIFF);
        fxnvm_key(&q.f, MASK_RGB, k0);
        s0 = q.f.serial;
        c_const(&q, CC1, other);
        c_const(&q, CC0, other);
        fxnvm_key(&q.f, MASK_RGB, k1);
        CHECK(q.f.serial != s0, "the constant bumped the serial");
        CHECK(!memcmp(k0, k1, sizeof(k0)), "a constant keeps the key");
        /* a mask changed: the key moves (and RGBA has no form) */
        fxnvm_key(&q.f, MASK_RGB | MASK_A, k1);
        CHECK(memcmp(k0, k1, sizeof(k0)) != 0, "a colour mask moves the key");
        fxnvm_key(&q.f, MASK_A, k1);
        CHECK(memcmp(k0, k1, sizeof(k0)) != 0, "alpha only moves the key");
    }
}

static struct fxnvm_ctx cache;

/* Replaying a frame misses only on first sight. Old value: a cache keyed on the
 * serial misses on every pass (DOOM 3 changes the program on every pass). */
TEST(replaying_a_frame_misses_only_on_first_sight)
{
    pair_t p;
    int frame, i, serial_misses = 0;
    unsigned last_serial = 0xFFFFFFFFu;
    unsigned long m1 = 0, l1 = 0;
    memset(&cache, 0, sizeof(cache));
    pr_init(&p);
    for (frame = 0; frame < 4; frame++) {
        for (i = 0; i < NFRAME; i++) {
            int kind, kind2;
            unsigned long lk;
            run_pass(&p, FRAME[i]);
            kind = fxnvm_classify(&cache, &p.f, (unsigned) pass_mask(FRAME[i]));
            CHECK_EQ_I(kind, FRAME[i] < 0 ? FXNVM_COLOR : PKIND[FRAME[i]]);
            /* a second draw on the same state: no lookup at all */
            lk = cache.lookups;
            kind2 = fxnvm_classify(&cache, &p.f, (unsigned) pass_mask(FRAME[i]));
            CHECK_EQ_I(kind2, kind);
            CHECK_EQ_U(cache.lookups, lk);
            /* the old cache: keyed on the serial */
            if (p.f.serial != last_serial)
                serial_misses++;
            last_serial = p.f.serial;
        }
        if (frame == 0) {
            m1 = cache.misses;
            l1 = cache.lookups;
        }
    }
    printf("    4 frames of %d passes: %lu lookups, %lu misses (frame 1: %lu of %lu); a "
           "serial-keyed cache: %d misses\n",
           NFRAME, cache.lookups, cache.misses, m1, l1, serial_misses);
    CHECK_EQ_U(m1, 7);
    CHECK_EQ_U(cache.misses, 7);
    CHECK_EQ_U(cache.lookups, 4 * NFRAME);
    CHECK_EQ_I(serial_misses, 4 * NFRAME);
}

/* the cache gives what the matcher gives, for every program after every other
 * and every mask - and a full cache evicts without a stale answer */
TEST(the_cache_answers_as_the_matcher)
{
    int g, h, m, bad = 0;
    static const unsigned masks[4] = { MASK_A, MASK_RGB, MASK_A | MASK_RGB, FXNVM_MASK_R };
    memset(&cache, 0, sizeof(cache));
    for (h = 0; h < NPROG; h++)
        for (g = 0; g < NPROG; g++)
            for (m = 0; m < 4; m++) {
                pair_t p;
                int v, k, kc;
                pr_init(&p);
                run_prog(&p, h);
                run_prog(&p, g);
                k = kind_of(&p.f, masks[m], &v);
                kc = fxnvm_classify(&cache, &p.f, masks[m]);
                if (k != kc || v != cache.variant)
                    bad++;
            }
    CHECK_EQ_I(bad, 0);
    CHECK(cache.misses > FXNVM_CACHE, "more keys than entries: the cache evicted");
}

/* ---- the per-draw target check, and the hook's place ------------------------- */

/* fxdd.c fxd3_classify (0.1.94-S1), the RETROGL_CUBEMAP=face branch: a draw
 * with one cube unit and no DOT3 combine is drawn face by face. Under
 * combiners the texture environment is not used - DOOM 3 leaves unit 1's
 * MODULATE there - so a classifier after this block took P2 and P4 for a cube
 * draw. Values: fxdrv.h FXD3S_CUBE 4, FXD3S_SKIP 2. */
#define OLD_FXD3S_SKIP 2
#define OLD_FXD3S_CUBE 4
static int old_face_branch(int u0, int u1, int dot3_0, int dot3_1)
{
    return fxcf_cube_unit(u0, u1, dot3_0, dot3_1, 1) >= 0 ? OLD_FXD3S_CUBE : OLD_FXD3S_SKIP;
}

TEST(old_face_mode_under_combiners_new_hook_gives_the_kind)
{
    pair_t p;
    int v;
    /* old: unit 0 2D, unit 1 a cube under MODULATE (no DOT3 combine) */
    CHECK_EQ_I(old_face_branch(FXCF_U_PLAIN, FXCF_U_CUBE, 0, 0), OLD_FXD3S_CUBE);
    CHECK_EQ_I(fxcf_cube_unit(FXCF_U_PLAIN, FXCF_U_CUBE, 0, 0, 1), 1);
    /* new: the matcher, then the targets */
    pr_init(&p);
    prog_P2(&p);
    CHECK_EQ_I(kind_of(&p.f, MASK_A, &v), FXNVM_BUMP_L);
    CHECK_EQ_I(fxnvm_targets(FXNVM_BUMP_L, FXNVM_T_2D, FXNVM_T_CUBE), FXNVM_WHY_S2);
    pr_init(&p);
    prog_P4(&p);
    CHECK_EQ_I(kind_of(&p.f, MASK_A, &v), FXNVM_SPEC);
    CHECK_EQ_I(fxnvm_targets(FXNVM_SPEC, FXNVM_T_2D, FXNVM_T_CUBE), FXNVM_WHY_S2);
}

/* fxnvm_targets: unit 0 a 2D texture for every kind; unit 1 the normalisation
 * cube for BUMP_L and SPEC, a 2D texture for AMB and COLOR, anything for
 * FALLOFF; unknown: FORM. Old value: fx_check_IsInHardware's unit-1 rule
 * without the NV exemption sends a cube on unit 1 to software
 * (FX_FALLBACK_TEXTURE_MAP, 0x1) - for P2 and P4 every draw. */
static unsigned old_unit1_rule(int u1, int exempt)
{
    /* fxdd.c: (Unit[1]._ReallyEnabled & ~(1D|2D)) && not DOT3/DOT3V/face-1 */
    return (!exempt && (u1 == FXNVM_T_CUBE || u1 == FXNVM_T_OTHER)) ? 0x1u : 0u;
}

TEST(the_targets_each_kind_reads)
{
    static const int T[4] = { FXNVM_T_OFF, FXNVM_T_2D, FXNVM_T_CUBE, FXNVM_T_OTHER };
    int k, a, b;
    for (k = 0; k < FXNVM_NKINDS; k++)
        for (a = 0; a < 4; a++)
            for (b = 0; b < 4; b++) {
                int u0 = T[a], u1 = T[b], want;
                if (k == FXNVM_UNKNOWN)
                    want = FXNVM_WHY_FORM;
                else if (u0 != FXNVM_T_2D)
                    want = FXNVM_WHY_UNIT0;
                else if (k == FXNVM_BUMP_L || k == FXNVM_SPEC)
                    want = u1 == FXNVM_T_CUBE ? FXNVM_WHY_S2 : FXNVM_WHY_UNIT1;
                else if (k == FXNVM_AMB || k == FXNVM_COLOR)
                    want = u1 == FXNVM_T_2D ? FXNVM_WHY_S2 : FXNVM_WHY_UNIT1;
                else
                    want = FXNVM_WHY_S2;
                CHECK_EQ_I(fxnvm_targets(k, u0, u1), want);
            }
    CHECK_EQ_U(old_unit1_rule(FXNVM_T_CUBE, 0), 0x1u);
    CHECK_EQ_U(old_unit1_rule(FXNVM_T_CUBE, 1), 0u);
    /* the names the log and the trace use */
    CHECK(!strcmp(fxnvm_kind_name(FXNVM_BUMP_L), "bump_l"), "kind name");
    CHECK(!strcmp(fxnvm_kind_name(FXNVM_UNKNOWN), "unknown"), "kind name");
    CHECK(!strcmp(fxnvm_variant_name(FXNVM_V_INVERSE), "inverse"), "variant name");
    CHECK(!strcmp(fxnvm_why_name(FXNVM_WHY_UNIT1), "unit1"), "why name");
    CHECK(!strcmp(fxnvm_why_name(FXNVM_WHY_SOFT), "soft"), "why name");
}

/* E_TIMES_F and SPARE0_PLUS_SECONDARY_COLOR and the mux: a COLOR program
 * spelled through them still matches when it computes the form, and nvref
 * agrees; the colour-sum clamp matters only when it is read */
static void p3_via_ef(pair_t *p)
{
    prog_P3(p, FXNVM_V_MODULATE, DIFF);
    /* final: A = E x F with E = SPARE1, F = SPARE0; B = 1 (ZERO inverted): A x 1 */
    c_fin(p, VAR_E, SP1, UI, RGB);
    c_fin(p, VAR_F, SP0, UI, RGB);
    c_fin(p, VAR_A, EF, UI, RGB);
    c_fin(p, VAR_B, ZERO, UINV, RGB);
}

static void p3_via_s0s(pair_t *p)
{
    /* stage 0 RGB: AB = TEX0 x PRI to SPARE0, CD = TEX1 x C1 to SPARE1;
     * final: D = SPARE0 + SECONDARY with SECONDARY's part 0... (not COLOR) */
    prog_P3(p, FXNVM_V_MODULATE, DIFF);
    c_fin(p, VAR_D, S0S, UI, RGB);
}

TEST(other_spellings_and_pseudo_registers)
{
    pair_t p;
    int v, k;
    pr_init(&p);
    p3_via_ef(&p);
    CHECK(!p.bad, "E_TIMES_F program accepted");
    k = kind_of(&p.f, MASK_RGB, &v);
    CHECK_EQ_I(k, FXNVM_COLOR);
    CHECK_EQ_I(v, FXNVM_V_MODULATE);
    CHECK_EQ_I(nvref_agrees(&p.r, MASK_RGB, FXNVM_COLOR, FXNVM_V_MODULATE, 400, NULL), 1);
    /* old: S1 would have dropped it (it writes R, G, B) */
    CHECK_EQ_I(fxnv_s1_fallback(1, 1, 1), FXNV_S1_DROP);
    /* E and F are live through E_TIMES_F: F changed moves the key and the
     * kind. F = TEXTURE0 makes A = SPARE1 x TEXTURE0, COLOR with V = 1; F =
     * CONSTANT_COLOR0 matches no form (old value: the form kept - nvref
     * disagrees) */
    {
        unsigned k0[FXNVM_KEYW], k1[FXNVM_KEYW];
        pair_t q = p;
        fxnvm_key(&q.f, MASK_RGB, k0);
        c_fin(&q, VAR_F, TEX0, UI, RGB);
        CHECK(!q.bad, "F reads TEX0");
        fxnvm_key(&q.f, MASK_RGB, k1);
        CHECK(memcmp(k0, k1, sizeof(k0)) != 0, "E_TIMES_F makes F live: the key moves");
        CHECK_EQ_I(kind_of(&q.f, MASK_RGB, &v), FXNVM_COLOR);
        CHECK_EQ_I(v, FXNVM_V_IGNORE);
        CHECK_EQ_I(nvref_agrees(&q.r, MASK_RGB, FXNVM_COLOR, FXNVM_V_IGNORE, 400, NULL), 1);
        c_fin(&q, VAR_F, CC0, UI, RGB);
        CHECK(!q.bad, "F reads C0");
        fxnvm_key(&q.f, MASK_RGB, k1);
        CHECK(memcmp(k0, k1, sizeof(k0)) != 0, "F = C0: the key moves");
        CHECK_EQ_I(kind_of(&q.f, MASK_RGB, &v), FXNVM_UNKNOWN);
        CHECK_EQ_I(nvref_agrees(&q.r, MASK_RGB, FXNVM_COLOR, FXNVM_V_MODULATE, 400, NULL), 0);
    }
    /* the same product as B behind A = 1: COLOR; then C reads SECONDARY's
     * alpha, which the spec leaves undefined, behind 1 - A = 0. The product
     * folds to zero but the read is live: unknown. nvref makes the value NaN
     * (0 x NaN is NaN) and disagrees with the form. Old value: a matcher that
     * lets 0 x undefined fold away claims COLOR there. */
    {
        pair_t q = p;
        c_fin(&q, VAR_A, ZERO, UINV, RGB);
        c_fin(&q, VAR_B, EF, UI, RGB);
        CHECK(!q.bad, "A = 1, B = E x F");
        CHECK_EQ_I(kind_of(&q.f, MASK_RGB, &v), FXNVM_COLOR);
        CHECK_EQ_I(v, FXNVM_V_MODULATE);
        CHECK_EQ_I(nvref_agrees(&q.r, MASK_RGB, FXNVM_COLOR, FXNVM_V_MODULATE, 400, NULL), 1);
        c_fin(&q, VAR_C, SEC, UI, ALPHA);
        CHECK(!q.bad, "C reads SECONDARY's alpha");
        CHECK_EQ_I(kind_of(&q.f, MASK_RGB, &v), FXNVM_UNKNOWN);
        CHECK_EQ_I(arena.undef, 1);
        CHECK_EQ_I(nvref_agrees(&q.r, MASK_RGB, FXNVM_COLOR, FXNVM_V_MODULATE, 400, NULL), 0);
    }
    pr_init(&p);
    p3_via_s0s(&p);
    CHECK(!p.bad, "SPARE0_PLUS_SECONDARY program accepted");
    CHECK_EQ_I(kind_of(&p.f, MASK_RGB, &v), FXNVM_UNKNOWN);
    CHECK_EQ_I(nvref_agrees(&p.r, MASK_RGB, FXNVM_COLOR, FXNVM_V_MODULATE, 400, NULL), 0);
    /* the clamp is live there: the key carries it */
    {
        unsigned k0[FXNVM_KEYW], k1[FXNVM_KEYW];
        fxnvm_key(&p.f, MASK_RGB, k0);
        c_csc(&p, 0);
        fxnvm_key(&p.f, MASK_RGB, k1);
        CHECK(memcmp(k0, k1, sizeof(k0)) != 0, "a live colour-sum clamp is in the key");
    }
    /* a mux selecting between two equal products is still the product */
    pr_init(&p);
    prog_P2(&p);
    c_out(&p, C0STAGE, RGB, DISC, DISC, SP0, NONE, NONE, 1, 1, 1);
    c_in(&p, C0STAGE, RGB, VAR_C, TEX1, EXPN, RGB);
    c_in(&p, C0STAGE, RGB, VAR_D, TEX0, EXPN, RGB);
    CHECK(!p.bad, "mux program accepted");
    k = kind_of(&p.f, MASK_A, &v);
    /* the matcher does not simplify a mux: unknown is the safe answer, and nvref
     * computes BUMP_L here - a claim would have been right, the refusal is the
     * defined fallback */
    CHECK_EQ_I(k, FXNVM_UNKNOWN);
    CHECK_EQ_I(nvref_agrees(&p.r, MASK_A, FXNVM_BUMP_L, 0, 400, NULL), 1);
    /* the mux's select is SPARE0's alpha as the stage reads it: what wrote it
     * is live, so changing that writer moves the key (two stages: stage 0's
     * alpha portion writes SPARE0's alpha, stage 1 muxes TEX1.TEX0 against
     * TEX0.TEX0 into SPARE0). Old value: nvref's result moves with it - a key
     * without the writer would hand the second state the first one's entry. */
    {
        pair_t a2, b2;
        unsigned k0[FXNVM_KEYW], k1[FXNVM_KEYW];
        pr_init(&a2);
        c_ngc(&a2, 2);
        c_in(&a2, C0STAGE, ALPHA, VAR_A, TEX0, UI, ALPHA);
        c_in(&a2, C0STAGE, ALPHA, VAR_B, ZERO, UINV, ALPHA);
        c_out(&a2, C0STAGE, ALPHA, SP0, DISC, DISC, NONE, NONE, 0, 0, 0);
        c_in(&a2, C1STAGE, RGB, VAR_A, TEX1, EXPN, RGB);
        c_in(&a2, C1STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
        c_in(&a2, C1STAGE, RGB, VAR_C, TEX0, EXPN, RGB);
        c_in(&a2, C1STAGE, RGB, VAR_D, TEX0, EXPN, RGB);
        c_out(&a2, C1STAGE, RGB, DISC, DISC, SP0, NONE, NONE, 1, 1, 1);
        c_fin(&a2, VAR_G, SP0, UI, BLUE);
        CHECK(!a2.bad, "two-stage mux program accepted");
        fxnvm_key(&a2.f, MASK_A, k0);
        b2 = a2;
        c_in(&b2, C0STAGE, ALPHA, VAR_A, TEX1, UI, ALPHA);
        CHECK(!b2.bad, "the select's writer reads TEX1");
        fxnvm_key(&b2.f, MASK_A, k1);
        CHECK(memcmp(k0, k1, sizeof(k0)) != 0, "the mux's select writer is in the key");
        CHECK_EQ_I(kind_of(&b2.f, MASK_A, &v), FXNVM_UNKNOWN);
        CHECK_EQ_I(nvref_same(&a2.r, &b2.r, MASK_A, 200), 0);
    }
}

/* A hash match alone is no hit: the key is compared word for word (two keys can
 * share a 32-bit hash). P1's entry, planted with another key and the kind SPEC
 * under the same hash: P1 misses and gets FALLOFF. Old value: a cache that
 * trusted the hash would answer the planted SPEC. */
TEST(a_hash_match_alone_is_no_hit)
{
    pair_t p;
    unsigned long m0;
    memset(&cache, 0, sizeof(cache));
    pr_init(&p);
    prog_P1(&p);
    CHECK_EQ_I(fxnvm_classify(&cache, &p.f, MASK_A), FXNVM_FALLOFF);
    CHECK_EQ_I(cache.fill, 1);
    cache.e[0].key[FXNVM_KEYW - 1] ^= 0x40u;   /* another key under the same hash */
    cache.e[0].kind = FXNVM_SPEC;
    cache.lastValid = 0;
    m0 = cache.misses;
    CHECK_EQ_I(fxnvm_classify(&cache, &p.f, MASK_A), FXNVM_FALLOFF);
    CHECK_EQ_U(cache.misses, m0 + 1);
    CHECK_EQ_I(cache.fill, 2);
    /* old: the planted entry sits under the very hash looked up */
    CHECK_EQ_U(cache.e[0].hash, cache.hash);
    CHECK_EQ_I(cache.e[0].kind, FXNVM_SPEC);
}

/* The expression builder, checked directly: what keeps a claim sound beyond
 * DOOM 3's five programs. A clamp is dropped only where the value provably
 * stays inside at BOTH ends; a dot product's range is three products'; a number
 * folds through a mapping's own clamp; two numbers are equal only when their
 * values are; the final combiner's RGB is limited to 1, SPARE0_PLUS_SECONDARY
 * to [0, 1] while the colour-sum clamp is on; an alpha portion's BLUE read of a
 * vector is its blue component. None of these can change a kind of the five
 * programs (their forms are built by the same functions), so the matcher's
 * tests above cannot see them. Each old value is the slip's answer. */
TEST(the_builder_keeps_what_a_value_can_cross)
{
    struct fxnvm_arena *a = &arena;
    pair_t p;
    int t, x, d, n1, n2, n3, e;
    fxnvm_arena_reset(a);
    /* TEXTURE0's alpha x 2 lies in [0, 2]: the clamp to [-1, 1] stays */
    t = fxnvm_x_sb(a, 1, 0, fxnvm_x_leaf(a, FXNVM_R_TEX0, FXNVM_C_ALPHA));
    CHECK(a->nd[t].lo == 0.0f && a->nd[t].hi == 2.0f, "x2 of a texel: [0, 2]");
    x = fxnvm_x_clamp(a, FXNVM_CL_N1, t);
    CHECK_EQ_I(a->nd[x].op, FXNVM_OP_CLAMP);
    CHECK(a->nd[x].lo == 0.0f && a->nd[x].hi == 1.0f, "the clamp's range");
    CHECK(a->nd[t].lo >= -1.0f, "old: the low end alone is inside - the slip drops the clamp");
    /* a texel itself: provably inside, no clamp */
    x = fxnvm_x_leaf(a, FXNVM_R_TEX0, FXNVM_C_ALPHA);
    CHECK_EQ_I(fxnvm_x_clamp(a, FXNVM_CL_N1, x), x);
    /* the dot of two EXPAND_NORMAL texels: [-3, 3], so BUMP_L's clamp is real */
    d = fxnvm_x_dot(a, fxnvm_f_exp(a, FXNVM_R_TEX0), fxnvm_f_exp(a, FXNVM_R_TEX0 + 1));
    CHECK(a->nd[d].lo == -3.0f && a->nd[d].hi == 3.0f, "a dot product's range");
    CHECK_EQ_I(a->nd[fxnvm_x_clamp(a, FXNVM_CL_N1, d)].op, FXNVM_OP_CLAMP);
    CHECK(a->nd[d].lo / 3.0f >= -1.0f && a->nd[d].hi / 3.0f <= 1.0f,
          "old: one product's range would call that clamp provably inside");
    /* UNSIGNED_INVERT of -1 is 1 - clamp(-1, 0, 1) = 1 (old: 1 - (-1) = 2) */
    x = fxnvm_x_map(a, 1, fxnvm_x_num(a, -1.0f));
    CHECK_EQ_I(a->nd[x].op, FXNVM_OP_NUM);
    CHECK(a->nd[x].v == 1.0f, "UNSIGNED_INVERT folds -1 to 1");
    CHECK(1.0f - -1.0f == 2.0f, "old: 2");
    /* numbers compare by value */
    n1 = fxnvm_x_num(a, 0.5f);
    n2 = fxnvm_x_num(a, 0.25f);
    n3 = fxnvm_x_num(a, 0.5f);
    CHECK(fxnvm_cmp(a, n1, n2) != 0, "0.5 and 0.25 differ");
    CHECK_EQ_I(fxnvm_cmp(a, n1, n3), 0);
    CHECK(a->nd[n1].op == a->nd[n2].op && a->nd[n1].code == a->nd[n2].code
          && a->nd[n1].w == a->nd[n2].w && a->nd[n1].nk == a->nd[n2].nk,
          "old: everything but the value is equal");
    /* the final combiner's RGB, A x B + (1 - A) x C + D with D = PRIMARY: the
     * sum reaches 2, the result is limited to 1 */
    pr_init(&p);
    prog_P3(&p, FXNVM_V_MODULATE, DIFF);
    c_fin(&p, VAR_D, PRI, UI, RGB);
    CHECK(!p.bad, "D reads PRIMARY");
    fxnvm_arena_reset(a);
    e = fxnvm_x_final(a, &p.f, 0);
    CHECK(e >= 0 && a->nd[e].op == FXNVM_OP_CLAMP && a->nd[e].code == FXNVM_CL_HI1,
          "the final RGB is limited to 1");
    CHECK(e >= 0 && a->nd[a->nd[e].kid[0]].hi == 2.0f, "old: unlimited, the sum reaches 2");
    /* SPARE0_PLUS_SECONDARY: clamped to [0, 1] while the clamp is on (the
     * initial state), the bare sum when it is off */
    c_fin(&p, VAR_D, S0S, UI, RGB);
    CHECK(!p.bad, "D reads SPARE0 + SECONDARY");
    fxnvm_arena_reset(a);
    e = fxnvm_x_fin(a, &p.f, 3, -1);
    CHECK(e >= 0 && a->nd[e].op == FXNVM_OP_CLAMP && a->nd[e].code == FXNVM_CL_01,
          "the clamp on: [0, 1]");
    CHECK(e >= 0 && a->nd[a->nd[e].kid[0]].hi == 2.0f, "old: the bare sum reaches 2");
    c_csc(&p, 0);
    fxnvm_arena_reset(a);
    e = fxnvm_x_fin(a, &p.f, 3, -1);
    CHECK(e >= 0 && a->nd[e].op == FXNVM_OP_ADD, "the clamp off: the sum");
    /* an alpha portion reading TEXTURE0 with BLUE: its blue component */
    pr_init(&p);
    c_in(&p, C0STAGE, ALPHA, VAR_A, TEX0, UI, BLUE);
    CHECK(!p.bad, "alpha A reads TEX0's blue");
    fxnvm_arena_reset(a);
    x = fxnvm_x_fetch(a, &p.f, 0, 1, 0);
    CHECK(x >= 0 && a->nd[x].op == FXNVM_OP_LEAF
          && a->nd[x].code == (FXNVM_R_TEX0 << 2 | FXNVM_C_BLUE) && a->nd[x].w == 1,
          "TEX0's blue, one value");
    t = fxnvm_x_read(a, &p.f, FXNVM_R_TEX0, 0, 0);
    CHECK(a->nd[t].w == 3, "old: the RGB part itself is three values");
}

/* ---- the key carries every field a kind turns on ----------------------------------
 * fxnvm_classify hands a state the kind and variant stored under an EQUAL key,
 * so a key that leaves out a field the matcher looks at hands one program
 * another's answer. The key's layout (fxnvm_key): word 0 the mask, the number
 * of general combiners and the colour-sum clamp; per stage and portion three
 * output words (ab, cd, sum: register, scale, bias, the dot/mux flags from bit
 * 7) and four input words (register, mapping, the component from bit 7); then
 * the final combiner's seven input words. A dead output or input is 0. The old
 * keys below are the review's mutants of 2026-12-22 that the tests above let
 * through (R5, R6, R7, R8, R1, R2) and two more its re-check found (K13 the
 * sum output's mux flag, K31 the register an output writes), written as what
 * they do to these words (the mutation logs: perf_1222/icdnv10s2/logs/mutation). */

#define KW_OUT(st, po, k) (1 + ((st) * 2 + (po)) * 7 + (k))
#define KW_IN(st, po, j)  (1 + ((st) * 2 + (po)) * 7 + 3 + (j))
#define KW_FIN(j)         (1 + 2 * 2 * 7 + (j))

/* the old keys that drop a field everywhere (the walk below): R5 the input
 * component without BLUE (BLUE read as ALPHA), R7 the cd output's flag, R8 a
 * sum output that does not reach A and B (its A and B words cleared where the
 * ab output is dead; the mutant also loses what only they read). R6, R1, R2,
 * K13 and K31 give the walks no clash (measured: this test passes under each
 * of those mutants); the pairs after them do. */
enum { WK_USAGE, WK_CDDOT, WK_SUMAB, WK_N };
static const char *const WKNAME[WK_N] = {
    "R5 the component without BLUE", "R7 the cd output without cdDot",
    "R8 the sum output without A and B" };

static void old_key(unsigned key[FXNVM_KEYW], int how)
{
    int st, po, j;
    for (st = 0; st < 2; st++)
        for (po = 0; po < 2; po++)
            switch (how) {
            case WK_USAGE:
                for (j = 0; j < 4; j++)
                    if ((key[KW_IN(st, po, j)] >> 7 & 3u) == 2u)
                        key[KW_IN(st, po, j)] ^= 3u << 7;   /* BLUE (2) to ALPHA (1) */
                break;
            case WK_CDDOT:
                key[KW_OUT(st, po, 1)] &= ~(1u << 7);
                break;
            default:   /* WK_SUMAB: A and B live only through the ab output */
                if (key[KW_OUT(st, po, 0)] == 0u)
                    key[KW_IN(st, po, 0)] = key[KW_IN(st, po, 1)] = 0u;
                break;
            }
    if (how == WK_USAGE)
        for (j = 0; j < 7; j++)
            if ((key[KW_FIN(j)] >> 7 & 3u) == 2u)
                key[KW_FIN(j)] ^= 3u << 7;
}

/* the walks: a generator of their own (the other tests' draws stay as they
 * were), each walk replayable from the generator's value at its start */
#define NWALK 20000
#define WTAB 65536            /* a power of two, more than twice NWALK */
static unsigned wrng;
static unsigned wrnd(void)
{
    wrng ^= wrng << 13;
    wrng ^= wrng >> 17;
    wrng ^= wrng << 5;
    return wrng;
}

/* the state and mask of the walk that starts at seed: 1-8 changes of
 * apply_change's table from the spec's initial state or from one of the seven
 * programs, under the program's mask or (one walk in four, and from the
 * initial state) alpha, RGB or green alone */
static unsigned walk_state(unsigned seed, pair_t *p)
{
    static const unsigned masks[3] = { MASK_A, MASK_RGB, FXNVM_MASK_G };
    unsigned mask;
    int start, steps, s;
    wrng = seed;
    start = (int) (wrnd() % (NPROG + 1));
    steps = 1 + (int) (wrnd() % 8u);
    pr_init(p);
    if (start < NPROG)
        run_prog(p, start);
    for (s = 0; s < steps; s++)
        (void) apply_change(p, (int) (wrnd() % (unsigned) NCHG));
    mask = start < NPROG ? PMASK[start] : masks[wrnd() % 3u];
    if (wrnd() % 4u == 0u)
        mask = masks[wrnd() % 3u];
    return mask;
}

typedef struct {
    unsigned key[FXNVM_KEYW];
    unsigned seed;
    signed char kind, var;
} walk_t;
static walk_t walks[NWALK];
static int wtab[WTAB];

/* a hash of the test's own (not fxnvm_hash: the table must not lean on the
 * code under test) */
static unsigned whash(const unsigned key[FXNVM_KEYW])
{
    unsigned h = 0x2545F491u;
    int i;
    for (i = 0; i < FXNVM_KEYW; i++) {
        h = (h ^ key[i]) * 0x9E3779B1u;
        h ^= h >> 15;
    }
    return h;
}

/* is handing walk b the answer stored for walk a wrong by nvref? */
static int handed_wrong(const walk_t *a, const walk_t *b)
{
    pair_t p;
    unsigned mask;
    if (a->kind == FXNVM_UNKNOWN)
        return 0;                      /* unknown takes the fallback: never wrong */
    mask = walk_state(b->seed, &p);
    return nvref_agrees(&p.r, mask, a->kind, a->var, 200, NULL) == 0;
}

/* the walks' clashes under a key (how < 0 the key itself, else an old key):
 * two walks with equal keys and another kind or variant; *wrong of the first
 * 40 hand a kind nvref disagrees with, one way or the other */
static int clashes(int how, int *wrong)
{
    int i, n = 0, looked = 0;
    *wrong = 0;
    for (i = 0; i < WTAB; i++)
        wtab[i] = -1;
    for (i = 0; i < NWALK; i++) {
        unsigned k[FXNVM_KEYW], h;
        int e;
        memcpy(k, walks[i].key, sizeof(k));
        if (how >= 0)
            old_key(k, how);
        for (h = whash(k) & (WTAB - 1); (e = wtab[h]) >= 0; h = (h + 1) & (WTAB - 1)) {
            unsigned ke[FXNVM_KEYW];
            memcpy(ke, walks[e].key, sizeof(ke));
            if (how >= 0)
                old_key(ke, how);
            if (!memcmp(k, ke, sizeof(k)))
                break;
        }
        if (e < 0) {
            wtab[h] = i;
            continue;
        }
        if (walks[e].kind == walks[i].kind && walks[e].var == walks[i].var)
            continue;
        if (n < 4)
            printf("      equal %s: %s/%s and %s/%s\n", how < 0 ? "keys" : "old keys",
                   fxnvm_kind_name(walks[e].kind), fxnvm_variant_name(walks[e].var),
                   fxnvm_kind_name(walks[i].kind), fxnvm_variant_name(walks[i].var));
        n++;
        if (looked++ < 40 && (handed_wrong(&walks[e], &walks[i]) || handed_wrong(&walks[i], &walks[e])))
            (*wrong)++;
    }
    return n;
}

TEST(equal_keys_give_equal_answers_on_random_walks)
{
    int i, refused = 0, distinct = 0, wrong, n, how, kinds[FXNVM_NKINDS];
    memset(kinds, 0, sizeof(kinds));
    wrng = 0x1D872B41u;
    for (i = 0; i < NWALK; i++) {
        pair_t p;
        unsigned mask, seed;
        int v, k;
        do {
            seed = wrng;
            mask = walk_state(seed, &p);
            refused += p.bad;
        } while (p.bad);              /* a walk GL refused: the next one */
        k = kind_of(&p.f, mask, &v);
        fxnvm_key(&p.f, mask, walks[i].key);
        walks[i].seed = seed;
        walks[i].kind = (signed char) k;
        walks[i].var = (signed char) v;
        kinds[k]++;
    }
    n = clashes(-1, &wrong);
    for (i = 0; i < WTAB; i++)
        distinct += wtab[i] >= 0;
    printf("    %d walks (%d refused by GL and redrawn): %d distinct keys; falloff %d, bump_l "
           "%d, spec %d, amb %d, color %d, unknown %d; equal keys with another answer: %d\n",
           NWALK, refused, distinct, kinds[FXNVM_FALLOFF], kinds[FXNVM_BUMP_L],
           kinds[FXNVM_SPEC], kinds[FXNVM_AMB], kinds[FXNVM_COLOR], kinds[FXNVM_UNKNOWN], n);
    CHECK(distinct > 2000, "the walks reach many keys");
    CHECK(kinds[FXNVM_UNKNOWN] > 1000 && NWALK - kinds[FXNVM_UNKNOWN] > 1000,
          "both claims and unknowns");
    CHECK_EQ_I(n, 0);
    /* old: each old key clashes, and hands a kind nvref disagrees with */
    for (how = 0; how < WK_N; how++) {
        n = clashes(how, &wrong);
        printf("    old key %s: %d clash(es), %d of the first 40 hand a wrong kind\n",
               WKNAME[how], n, wrong);
        CHECK(n > 0, WKNAME[how]);
        CHECK(wrong > 0, WKNAME[how]);
    }
}

/* Eight fields a kind turns on, each a pair X (a kind) and Y (unknown) that
 * differ in that field alone - the review's witnesses: a live input's component
 * (ALPHA against BLUE: R5), the sum output's dot flag (R6), the cd output's dot
 * flag (R7), the sum output's A (R8), the writer of SECONDARY behind
 * SPARE0_PLUS_SECONDARY (R1: 0 x 0 against TEXTURE0) and E behind E_TIMES_F
 * (R2: SPARE1 against TEXTURE1); and two the re-check found: the sum output's
 * mux flag (K13: a sum against a mux, which selects by SPARE0's alpha) and the
 * register an output writes (K31: the CD product to SPARE1 against TEXTURE0;
 * Y's A then reads SPARE1, which nothing wrote - every witness of K31 a probe
 * of 100,000 walks found reads such a value on its unknown side). nvref
 * computes X's form for X and not for Y; the keys differ in exactly the words
 * the field reaches; the cache, X's draw then Y's (and Y's then X's), answers
 * each as the matcher does. Old value: the key without those words is equal -
 * it hands Y X's kind, which nvref says is wrong. */

/* BUMP_L through the SUM output: G = SPARE0's blue, SPARE0 = AB (a dot) + CD (0 x 0) */
static void kf_bump_sum(pair_t *p)
{
    c_ngc(p, 1);
    c_in(p, C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB);
    c_in(p, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    c_in(p, C0STAGE, RGB, VAR_C, ZERO, UI, RGB);
    c_in(p, C0STAGE, RGB, VAR_D, ZERO, UI, RGB);
    c_out(p, C0STAGE, RGB, DISC, DISC, SP0, NONE, NONE, 1, 0, 0);
    c_fin(p, VAR_G, SP0, UI, BLUE);
}

/* P3 over two stages, the final's B = SPARE0_PLUS_SECONDARY behind A = 1:
 * stage 1 writes AB = SPARE0 x SPARE1 to SPARE0, CD to SECONDARY - 0 x 0, or
 * TEXTURE0 x 1 when sec_tex0 */
static void kf_color_s0s(pair_t *p, int sec_tex0)
{
    prog_P3(p, FXNVM_V_MODULATE, DIFF);
    c_ngc(p, 2);
    c_in(p, C1STAGE, RGB, VAR_A, SP0, UI, RGB);
    c_in(p, C1STAGE, RGB, VAR_B, SP1, UI, RGB);
    if (sec_tex0) {
        c_in(p, C1STAGE, RGB, VAR_C, TEX0, UI, RGB);
        c_in(p, C1STAGE, RGB, VAR_D, ZERO, UINV, RGB);
    } else {
        c_in(p, C1STAGE, RGB, VAR_C, ZERO, UI, RGB);
        c_in(p, C1STAGE, RGB, VAR_D, ZERO, UI, RGB);
    }
    c_out(p, C1STAGE, RGB, SP0, SEC, DISC, NONE, NONE, 0, 0, 0);
    c_fin(p, VAR_A, ZERO, UINV, RGB);
    c_fin(p, VAR_B, S0S, UI, RGB);
}

static void kx_p1(pair_t *p) { prog_P1(p); }
static void ky_p1_blue(pair_t *p) { prog_P1(p); c_fin(p, VAR_G, TEX0, UI, BLUE); }
static void kx_sum(pair_t *p) { kf_bump_sum(p); }
static void ky_sum_nodot(pair_t *p)
{
    kf_bump_sum(p);
    c_out(p, C0STAGE, RGB, DISC, DISC, SP0, NONE, NONE, 0, 0, 0);
}
static void kx_p3(pair_t *p) { prog_P3(p, FXNVM_V_MODULATE, DIFF); }
static void ky_p3_cddot(pair_t *p)
{
    prog_P3(p, FXNVM_V_MODULATE, DIFF);
    c_out(p, C0STAGE, RGB, SP0, SP1, DISC, NONE, NONE, 0, 1, 0);
}
static void ky_sum_a_tex0(pair_t *p) { kf_bump_sum(p); c_in(p, C0STAGE, RGB, VAR_A, TEX0, EXPN, RGB); }
static void kx_s0s(pair_t *p) { kf_color_s0s(p, 0); }
static void ky_s0s_tex0(pair_t *p) { kf_color_s0s(p, 1); }
static void kx_ef(pair_t *p) { p3_via_ef(p); }
static void ky_ef_tex1(pair_t *p) { p3_via_ef(p); c_fin(p, VAR_E, TEX1, UI, RGB); }
static void ky_sum_mux(pair_t *p)
{
    kf_bump_sum(p);
    c_out(p, C0STAGE, RGB, DISC, DISC, SP0, NONE, NONE, 1, 0, 1);
}
/* COLOR, the vertex colour ignored: the final's A = SPARE1 (TEX1 x C1),
 * B = TEXTURE0 (the AB output, SPARE0, is dead) */
static void kx_reg(pair_t *p) { prog_P3(p, FXNVM_V_MODULATE, DIFF); c_fin(p, VAR_B, TEX0, UI, RGB); }
/* the CD output writes TEXTURE0 instead: B reads TEX1 x C1, A reads SPARE1,
 * which nothing wrote */
static void ky_reg_tex0(pair_t *p)
{
    kx_reg(p);
    c_out(p, C0STAGE, RGB, SP0, TEX0, DISC, NONE, NONE, 0, 0, 0);
}

typedef struct { int w; unsigned bits; } kword_t;
typedef struct {
    const char *what;
    void (*x)(pair_t *), (*y)(pair_t *);
    unsigned mask;
    int kind, variant;             /* X's */
    kword_t field[4];              /* the words (and bits) the field reaches; w 0 ends */
} keyfield_t;

TEST(each_field_a_kind_turns_on_moves_the_key)
{
    static const keyfield_t F[] = {
        { "R5 P1's G: TEX0's ALPHA against its BLUE", kx_p1, ky_p1_blue, MASK_A,
          FXNVM_FALLOFF, FXNVM_V_NONE, { { KW_FIN(6), 3u << 7 } } },
        { "R6 BUMP_L through the sum: abDot 1 against 0", kx_sum, ky_sum_nodot, MASK_A,
          FXNVM_BUMP_L, FXNVM_V_NONE, { { KW_OUT(0, 0, 2), 3u << 7 } } },
        { "R7 P3's CD: a product against a dot", kx_p3, ky_p3_cddot, MASK_RGB,
          FXNVM_COLOR, FXNVM_V_MODULATE, { { KW_OUT(0, 0, 1), 1u << 7 } } },
        { "R8 BUMP_L through the sum: A reads TEX1 against TEX0", kx_sum, ky_sum_a_tex0, MASK_A,
          FXNVM_BUMP_L, FXNVM_V_NONE, { { KW_IN(0, 0, 0), ~0u } } },
        { "R1 SPARE0_PLUS_SECONDARY: SECONDARY = 0 x 0 against TEX0", kx_s0s, ky_s0s_tex0,
          MASK_RGB, FXNVM_COLOR, FXNVM_V_MODULATE,
          { { KW_IN(1, 0, 2), ~0u }, { KW_IN(1, 0, 3), ~0u } } },
        { "R2 E_TIMES_F: E = SPARE1 against TEX1", kx_ef, ky_ef_tex1, MASK_RGB,
          FXNVM_COLOR, FXNVM_V_MODULATE,
          { { KW_FIN(4), ~0u }, { KW_OUT(0, 0, 1), ~0u }, { KW_IN(0, 0, 2), ~0u },
            { KW_IN(0, 0, 3), ~0u } } },
        { "K13 BUMP_L through the sum: the sum against the mux", kx_sum, ky_sum_mux, MASK_A,
          FXNVM_BUMP_L, FXNVM_V_NONE, { { KW_OUT(0, 0, 2), 4u << 7 } } },
        { "K31 the CD output writes SPARE1 against TEXTURE0", kx_reg, ky_reg_tex0, MASK_RGB,
          FXNVM_COLOR, FXNVM_V_IGNORE, { { KW_OUT(0, 0, 1), 15u } } },
    };
    int i, j;
    for (i = 0; i < N(F); i++) {
        pair_t x, y;
        unsigned kx[FXNVM_KEYW], ky[FXNVM_KEYW];
        int v, k, nd = 0, inset, ok = 1;
        pr_init(&x);
        F[i].x(&x);
        pr_init(&y);
        F[i].y(&y);
        CHECK(!x.bad && !y.bad, F[i].what);
        /* the matcher: X its kind, Y unknown; nvref: X computes the form, Y not */
        k = kind_of(&x.f, F[i].mask, &v);
        CHECK_EQ_I(k, F[i].kind);
        CHECK_EQ_I(v, F[i].variant);
        CHECK_EQ_I(kind_of(&y.f, F[i].mask, &v), FXNVM_UNKNOWN);
        CHECK_EQ_I(nvref_agrees(&x.r, F[i].mask, F[i].kind, F[i].variant, 400, NULL), 1);
        CHECK_EQ_I(nvref_agrees(&y.r, F[i].mask, F[i].kind, F[i].variant, 400, NULL), 0);
        CHECK_EQ_I(nvref_same(&x.r, &y.r, F[i].mask, 200), 0);
        /* the keys differ, in exactly the field's words and bits */
        fxnvm_key(&x.f, F[i].mask, kx);
        fxnvm_key(&y.f, F[i].mask, ky);
        CHECK(memcmp(kx, ky, sizeof(kx)) != 0, F[i].what);
        for (j = 0; j < FXNVM_KEYW; j++) {
            int f;
            unsigned bits = 0u;
            for (f = 0; f < 4 && F[i].field[f].w; f++)
                if (F[i].field[f].w == j)
                    bits |= F[i].field[f].bits;
            inset = (kx[j] ^ ky[j]) != 0u;
            nd += inset;
            if ((kx[j] ^ ky[j]) & ~bits) {
                printf("    %s: word %d differs outside the field (%08x %08x)\n", F[i].what, j,
                       kx[j], ky[j]);
                ok = 0;
            }
            if (bits && !((kx[j] ^ ky[j]) & bits)) {
                printf("    %s: the field's word %d does not differ (%08x %08x)\n", F[i].what,
                       j, kx[j], ky[j]);
                ok = 0;
            }
            /* old: the key without the field */
            kx[j] &= ~bits;
            ky[j] &= ~bits;
        }
        CHECK(ok, F[i].what);
        CHECK(!memcmp(kx, ky, sizeof(kx)), "old: the key without the field is equal");
        /* the cache: X's draw then Y's, and Y's then X's */
        memset(&cache, 0, sizeof(cache));
        CHECK_EQ_I(fxnvm_classify(&cache, &x.f, F[i].mask), F[i].kind);
        CHECK_EQ_I(fxnvm_classify(&cache, &y.f, F[i].mask), FXNVM_UNKNOWN);
        CHECK_EQ_U(cache.misses, 2);
        memset(&cache, 0, sizeof(cache));
        CHECK_EQ_I(fxnvm_classify(&cache, &y.f, F[i].mask), FXNVM_UNKNOWN);
        CHECK_EQ_I(fxnvm_classify(&cache, &x.f, F[i].mask), F[i].kind);
        CHECK_EQ_I(cache.variant, F[i].variant);
        CHECK_EQ_U(cache.misses, 2);
        printf("    %s: %s/%s and unknown, keys differ in %d word(s)\n", F[i].what,
               fxnvm_kind_name(F[i].kind), fxnvm_variant_name(F[i].variant), nd);
    }
}

MUNIT_MAIN("ICD 0.1.107-nv10 S2: the matcher, its forms and its cache (fxnvmatch.h)", {
    RUN(header_under_test);
    RUN(the_five_programs_give_their_kinds);
    RUN(each_program_after_any_other_keeps_its_kind);
    RUN(each_claim_equals_nvref_on_random_inputs);
    RUN(dead_arguments_keep_the_kind_and_the_key);
    RUN(live_arguments_change_the_kind);
    RUN(every_claim_on_changed_programs_is_sound);
    RUN(seven_keys_a_constant_keeps_the_key_a_mask_moves_it);
    RUN(replaying_a_frame_misses_only_on_first_sight);
    RUN(the_cache_answers_as_the_matcher);
    RUN(old_face_mode_under_combiners_new_hook_gives_the_kind);
    RUN(the_targets_each_kind_reads);
    RUN(other_spellings_and_pseudo_registers);
    RUN(a_hash_match_alone_is_no_hit);
    RUN(the_builder_keeps_what_a_value_can_cross);
    RUN(equal_keys_give_equal_answers_on_random_walks);
    RUN(each_field_a_kind_turns_on_moves_the_key);
})
