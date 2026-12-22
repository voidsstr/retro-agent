/* test_icd_nv10_state.c
 *
 * Guards voodoo-cleanroom ICD 0.1.107-nv10, stage S1 (fork retro3dfx-gl,
 * branch retro3dfx-0107-nv10: 6dbb0bc..bfda3c6 on b42ed8d, the 0.1.105 build
 * tag, then the review's fixes ab396af..cff1231; clean-room lane,
 * 2026-12-22): GL_NV_register_combiners' state, its
 * validation, its queries and the RETROGL_NV10 switch -
 * src/mesa/drivers/glide/fxnv10.h, pure C, which every entry point calls:
 * main/nvcombine.c (the 13 entry points, _mesa_nvcombine_get), main/enable.c
 * (glEnable/glDisable/glIsEnabled), main/get.c (the four Get forms),
 * main/attrib.c (Push/PopAttrib) and main/dlist.c; the switch is read in
 * fxsetup.c fxDoom3ReadSwitches, the extension enabled in fxdd.c
 * fxDDInitExtensions, the S1 fallback taken in fxdd.c fx_check_IsInHardware
 * and fxtris.c fxCheckIsInHardware. Design: voodoo-cleanroom/docs/research/
 * doom3-v5/impl-nv10-design.md, sections 5.1-5.3, 5.5, 7 and Appendix A.
 *
 * Three ICDs go through one model of the GL-facing layer - nvcombine.c's
 * wrappers, transcribed: the extension check, the Begin/End check, validate,
 * return when nothing changes, flush, commit:
 *   OLD  ICD 0.1.105: no GL_NV_register_combiners. Its 13 dispatch slots are
 *        Mesa's generic_noop (no error, nothing changes), glEnable, glIsEnabled
 *        and glGet of the combiner pnames are INVALID_ENUM;
 *   OFF  0.1.107-nv10 with RETROGL_NV10 naming a mode but the extension NOT
 *        advertised (out of RETROGL_EMULATE's scope, no cube maps or no DOT3):
 *        the entry points are installed and every call raises
 *        INVALID_OPERATION and changes nothing (the design's 5.3);
 *   NEW  0.1.107-nv10 advertising the extension.
 * Where 0.1.105 had nothing to compare with, the "old" value is the obvious
 * buggy reading the design rejects (a spec-literal limit check that refuses 2
 * combiners, unclamped constants, a flush on every call, a restore that
 * rewinds the serial, a software fallback taken under combiners).
 *
 * Every rule runs in the TRUE fxnv10.h: TRUE SOURCE when this checkout's fork
 * clone (voodoo-cleanroom/build/retro3dfx-gl) carries fxnv10.h, else the pinned
 * byte-identical copy fxnv10_pin.h beside this file
 * (tests/python/test_icd_nv10_source.py keeps the pin equal to the fork's).
 * The wiring - dispatch, the four Get forms, Push/PopAttrib, display lists, the
 * extension string, the draws - runs in the real DLL under Wine:
 * voodoo-cleanroom/tools/nv10_wine.sh with tools/nv10_probe.c.
 *
 * Where S0b's reference evaluator tests/native/nvref.h (written from the spec,
 * apart from fxnv10.h) sits beside this file, fxnv10_h_agrees_with_s0bs_reference
 * runs every validation rule, the initial state and the parameter conversions
 * against it; without nvref.h that test prints NOT RUN and checks nothing.
 */
#include "munit.h"
#include <string.h>
#include <stddef.h>
#include <math.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnv10.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxnv10.h"
#    define FXNV_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxnv10.h"
#  endif
#endif
#ifndef FXNV10_H
#  include "fxnv10_pin.h"
#  define FXNV_FROM "pinned copy: tests/native/fxnv10_pin.h (== fork cff1231 fxnv10.h)"
#endif

/* S0b's float reference (MIT, written from the spec): see the cross-check test */
#if defined(__has_include)
#  if __has_include("nvref.h")
#    include "nvref.h"
#    define HAVE_NVREF 1
#  endif
#endif

/* GL_NV_register_combiners' enums as the spec's table gives them (the design's
 * Appendix A), written here and not taken from the header, so a wrong value
 * there shows */
enum {
    A_REGISTER_COMBINERS = 0x8522, A_VARIABLE_A = 0x8523, A_VARIABLE_B = 0x8524,
    A_VARIABLE_C = 0x8525, A_VARIABLE_D = 0x8526, A_VARIABLE_E = 0x8527, A_VARIABLE_F = 0x8528,
    A_VARIABLE_G = 0x8529, A_CONSTANT_COLOR0 = 0x852A, A_CONSTANT_COLOR1 = 0x852B,
    A_PRIMARY_COLOR = 0x852C, A_SECONDARY_COLOR = 0x852D, A_SPARE0 = 0x852E, A_SPARE1 = 0x852F,
    A_DISCARD = 0x8530, A_E_TIMES_F = 0x8531, A_SPARE0_PLUS_SECONDARY = 0x8532,
    A_UNSIGNED_IDENTITY = 0x8536, A_UNSIGNED_INVERT = 0x8537, A_EXPAND_NORMAL = 0x8538,
    A_EXPAND_NEGATE = 0x8539, A_HALF_BIAS_NORMAL = 0x853A, A_HALF_BIAS_NEGATE = 0x853B,
    A_SIGNED_IDENTITY = 0x853C, A_SIGNED_NEGATE = 0x853D, A_SCALE_BY_TWO = 0x853E,
    A_SCALE_BY_FOUR = 0x853F, A_SCALE_BY_ONE_HALF = 0x8540, A_BIAS_BY_NEG_HALF = 0x8541,
    A_COMBINER_INPUT = 0x8542, A_COMBINER_MAPPING = 0x8543, A_COMBINER_USAGE = 0x8544,
    A_AB_DOT = 0x8545, A_CD_DOT = 0x8546, A_MUX_SUM = 0x8547, A_SCALE = 0x8548, A_BIAS = 0x8549,
    A_AB_OUTPUT = 0x854A, A_CD_OUTPUT = 0x854B, A_SUM_OUTPUT = 0x854C,
    A_MAX_GENERAL = 0x854D, A_NUM_GENERAL = 0x854E, A_COLOR_SUM_CLAMP = 0x854F,
    A_COMBINER0 = 0x8550, A_COMBINER1 = 0x8551, A_COMBINER2 = 0x8552, A_COMBINER7 = 0x8557,
    G_ZERO = 0, G_NONE = 0, G_FOG = 0x0B60, G_BLUE = 0x1905, G_ALPHA = 0x1906, G_RGB = 0x1907,
    G_RGBA = 0x1908, G_TEXTURE0 = 0x84C0, G_TEXTURE1 = 0x84C1, G_TEXTURE2 = 0x84C2,
    E_NONE = 0, E_ENUM = 0x0500, E_VALUE = 0x0501, E_OP = 0x0502
};

/* main/macros.h (Mesa 6.2, MIT): GL's integer -> float colour mapping, which
 * glCombinerParameterivNV applies to a colour before fxnv10.h clamps it */
#define INT_TO_FLOAT(I) ((2.0F * (I) + 1.0F) * (1.0F / 4294967294.0F))

static unsigned int fbits(float v)
{
    union { float f; unsigned int u; } b;
    b.f = v;
    return b.u;
}

/* ---- the model: one context of each ICD ------------------------------------------------- */

enum { OLD = 0, OFF = 1, NEW = 2 };
static const char *const ICD[3] = { "OLD 0.1.105", "OFF (installed, not advertised)", "NEW" };

typedef struct {
    int icd;
    int inside;                   /* between glBegin and glEnd */
    unsigned int err;             /* GL's error flag: the first error stays until read */
    int flushes;                  /* FLUSH_VERTICES(ctx, _NEW_TEXTURE) */
    int nunits;                   /* ctx->Const.MaxTextureUnits: 2 on the Voodoo 4/5 */
    struct fxnv_state s;          /* GLcontext.NVCombine (absent in 0.1.105: kept zero) */
} ctx_t;

static void ctx_init(ctx_t *c, int icd)
{
    memset(c, 0, sizeof(*c));
    c->icd = icd;
    c->nunits = 2;
    if (icd != OLD)
        fxnv_init(&c->s);         /* _mesa_nvcombine_install */
}

static void seterr(ctx_t *c, unsigned int e)
{
    if (!c->err)
        c->err = e;
}

static unsigned int geterr(ctx_t *c)
{
    unsigned int e = c->err;
    c->err = 0;
    return e;
}

/* NVC_ENTER; 0.1.105's slot is generic_noop */
static int nv_enter(ctx_t *c)
{
    if (c->icd == OLD)
        return 0;
    if (c->icd == OFF || c->inside) {
        seterr(c, E_OP);
        return 0;
    }
    return 1;
}

static void nv_param(ctx_t *c, unsigned int pname, const float *v, int vec)
{
    int ch;
    unsigned int e;
    if (!nv_enter(c))
        return;
    e = fxnv_set_param(&c->s, pname, v, vec, 0, &ch);
    if (e) {
        seterr(c, e);
        return;
    }
    if (!ch)
        return;
    c->flushes++;
    (void) fxnv_set_param(&c->s, pname, v, vec, 1, &ch);
}

static void nv_paramf(ctx_t *c, unsigned int pname, float f)
{
    float v[4] = { f, 0.0f, 0.0f, 0.0f };
    nv_param(c, pname, v, 0);
}

static void nv_parami(ctx_t *c, unsigned int pname, int i)
{
    float v[4] = { (float) i, 0.0f, 0.0f, 0.0f };
    nv_param(c, pname, v, 0);
}

static void nv_paramiv(ctx_t *c, unsigned int pname, const int *p)
{
    float v[4] = { 0.0f, 0.0f, 0.0f, 0.0f };
    int k;
    if (pname == A_CONSTANT_COLOR0 || pname == A_CONSTANT_COLOR1)
        for (k = 0; k < 4; k++)
            v[k] = INT_TO_FLOAT(p[k]);
    else
        v[0] = (float) p[0];
    nv_param(c, pname, v, 1);
}

static void nv_input(ctx_t *c, unsigned int st, unsigned int po, unsigned int va, unsigned int in,
                     unsigned int map, unsigned int use)
{
    int ch;
    unsigned int e;
    if (!nv_enter(c))
        return;
    e = fxnv_set_input(&c->s, c->nunits, st, po, va, in, map, use, 0, &ch);
    if (e) {
        seterr(c, e);
        return;
    }
    if (!ch)
        return;
    c->flushes++;
    (void) fxnv_set_input(&c->s, c->nunits, st, po, va, in, map, use, 1, &ch);
}

static void nv_output(ctx_t *c, unsigned int st, unsigned int po, unsigned int ab, unsigned int cd,
                      unsigned int sum, unsigned int scale, unsigned int bias, int abd, int cdd,
                      int mux)
{
    int ch;
    unsigned int e;
    if (!nv_enter(c))
        return;
    e = fxnv_set_output(&c->s, c->nunits, st, po, ab, cd, sum, scale, bias, abd, cdd, mux, 0, &ch);
    if (e) {
        seterr(c, e);
        return;
    }
    if (!ch)
        return;
    c->flushes++;
    (void) fxnv_set_output(&c->s, c->nunits, st, po, ab, cd, sum, scale, bias, abd, cdd, mux, 1,
                           &ch);
}

static void nv_final(ctx_t *c, unsigned int va, unsigned int in, unsigned int map, unsigned int use)
{
    int ch;
    unsigned int e;
    if (!nv_enter(c))
        return;
    e = fxnv_set_final(&c->s, c->nunits, va, in, map, use, 0, &ch);
    if (e) {
        seterr(c, e);
        return;
    }
    if (!ch)
        return;
    c->flushes++;
    (void) fxnv_set_final(&c->s, c->nunits, va, in, map, use, 1, &ch);
}

/* the getters: 1 = they wrote *out */
static int nv_get_input(ctx_t *c, unsigned int st, unsigned int po, unsigned int va,
                        unsigned int pname, unsigned int *out)
{
    unsigned int v, e;
    if (!nv_enter(c))
        return 0;
    e = fxnv_get_input(&c->s, st, po, va, pname, &v);
    if (e) {
        seterr(c, e);
        return 0;
    }
    *out = v;
    return 1;
}

static int nv_get_output(ctx_t *c, unsigned int st, unsigned int po, unsigned int pname,
                         unsigned int *out)
{
    unsigned int v, e;
    if (!nv_enter(c))
        return 0;
    e = fxnv_get_output(&c->s, st, po, pname, &v);
    if (e) {
        seterr(c, e);
        return 0;
    }
    *out = v;
    return 1;
}

static int nv_get_final(ctx_t *c, unsigned int va, unsigned int pname, unsigned int *out)
{
    unsigned int v, e;
    if (!nv_enter(c))
        return 0;
    e = fxnv_get_final(&c->s, va, pname, &v);
    if (e) {
        seterr(c, e);
        return 0;
    }
    *out = v;
    return 1;
}

/* glEnable/glDisable(GL_REGISTER_COMBINERS_NV) (enable.c): off, INVALID_ENUM as
 * 0.1.105's default case; no change returns before the flush */
static void gl_enable(ctx_t *c, int on)
{
    if (c->icd != NEW) {
        seterr(c, E_ENUM);
        return;
    }
    if (!fxnv_set_enable(&c->s, on, 0))
        return;
    c->flushes++;
    (void) fxnv_set_enable(&c->s, on, 1);
}

/* glGet* of the six state pnames (get.c through _mesa_nvcombine_get, which
 * answers 0 while the extension is off: INVALID_ENUM, nothing written) */
static int gl_get(ctx_t *c, unsigned int pname, float out[4], int *color)
{
    int n;
    *color = 0;
    if (c->icd != NEW) {
        seterr(c, E_ENUM);
        return 0;
    }
    n = fxnv_get_state(&c->s, pname, out, color);
    if (!n)
        seterr(c, E_ENUM);
    return n;
}

static int num_general(ctx_t *c)
{
    float v[4] = { -7.0f, -7.0f, -7.0f, -7.0f };
    int col;
    if (!gl_get(c, A_NUM_GENERAL, v, &col))
        return -1;
    return (int) v[0];
}

/* glPushAttrib/glPopAttrib (attrib.c) for the two groups that hold combiner state. The
 * GL_ENABLE_BIT node keeps the enable; GL_TEXTURE_BIT pushes the texture node and then,
 * with the extension, the NV node: a copy of GLcontext.NVCombine, the enable included (the
 * spec's attribute for REGISTER_COMBINERS_NV is "texture/enable"). PushAttrib prepends every
 * node, the ENABLE group before TEXTURE, and PopAttrib walks from the head, so the NV node
 * is restored FIRST (asked, flushed, committed) and pop_enable_group's TEST_AND_UPDATE -
 * glEnable only when the value differs - runs last. */
enum { AT_ENABLE = 1, AT_TEXTURE = 2 };
typedef struct {
    int bits;
    unsigned int enabled;         /* the GL_ENABLE_BIT node's RegisterCombiners */
    struct fxnv_state nv;         /* the NV node */
} attrib_t;

static void push_attrib(const ctx_t *c, attrib_t *a, int bits)
{
    a->bits = bits;
    a->enabled = c->s.enabled;
    a->nv = c->s;
}

static void pop_attrib(ctx_t *c, const attrib_t *a)
{
    if ((a->bits & AT_TEXTURE) && fxnv_restore(&c->s, &a->nv, 0)) {
        c->flushes++;
        (void) fxnv_restore(&c->s, &a->nv, 1);
    }
    if ((a->bits & AT_ENABLE) && (c->s.enabled != 0) != (a->enabled != 0))
        gl_enable(c, a->enabled != 0);
}

/* ---- DOOM 3's NV10 programs (the design's section 2) ------------------------------------- */

static void final_abcd_zero(ctx_t *c)
{
    nv_final(c, A_VARIABLE_A, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_B, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_C, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_D, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
}

static int prog_A(ctx_t *c)          /* 2.7: the ambient pass; returns its call count */
{
    static const float amb[4] = { 0.5f, 0.115f, 0.8925f, 1.0f };
    nv_parami(c, A_NUM_GENERAL, 2);
    nv_param(c, A_CONSTANT_COLOR0, amb, 1);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_A, A_CONSTANT_COLOR0, A_EXPAND_NORMAL, G_RGB);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_B, G_TEXTURE0, A_EXPAND_NORMAL, G_RGB);
    nv_output(c, A_COMBINER0, G_RGB, A_PRIMARY_COLOR, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 1, 0, 0);
    nv_input(c, A_COMBINER1, G_ALPHA, A_VARIABLE_A, A_PRIMARY_COLOR, A_UNSIGNED_IDENTITY, G_BLUE);
    nv_input(c, A_COMBINER1, G_ALPHA, A_VARIABLE_B, G_TEXTURE1, A_UNSIGNED_IDENTITY, G_ALPHA);
    nv_output(c, A_COMBINER1, G_ALPHA, A_PRIMARY_COLOR, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 0, 0, 0);
    final_abcd_zero(c);
    nv_final(c, A_VARIABLE_G, A_PRIMARY_COLOR, A_UNSIGNED_IDENTITY, G_ALPHA);
    return 13;
}

static int prog_P1(ctx_t *c)         /* 2.2: the falloff into destination alpha */
{
    nv_parami(c, A_NUM_GENERAL, 1);
    nv_output(c, A_COMBINER0, G_ALPHA, A_DISCARD, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 0, 0, 0);
    final_abcd_zero(c);
    nv_final(c, A_VARIABLE_G, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_ALPHA);
    return 7;
}

static int prog_P2(ctx_t *c)         /* 2.3: bump.L, N.L into destination alpha */
{
    nv_parami(c, A_NUM_GENERAL, 1);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_A, G_TEXTURE1, A_EXPAND_NORMAL, G_RGB);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_B, G_TEXTURE0, A_EXPAND_NORMAL, G_RGB);
    nv_output(c, A_COMBINER0, G_RGB, A_SPARE0, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 1, 0, 0);
    nv_final(c, A_VARIABLE_G, A_SPARE0, A_UNSIGNED_IDENTITY, G_BLUE);
    return 5;
}

/* 2.4 P3 / 2.6 P5: vc 0 modulate, 1 inverse modulate, 2 ignore */
static int prog_P3(ctx_t *c, int vc, const float c1[4])
{
    nv_parami(c, A_NUM_GENERAL, 1);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGB);
    if (vc == 0)
        nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_B, A_PRIMARY_COLOR, A_UNSIGNED_IDENTITY, G_RGB);
    else if (vc == 1)
        nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_B, A_PRIMARY_COLOR, A_UNSIGNED_INVERT, G_RGB);
    else
        nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_B, G_ZERO, A_UNSIGNED_INVERT, G_RGB);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_C, G_TEXTURE1, A_UNSIGNED_IDENTITY, G_RGB);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_D, A_CONSTANT_COLOR1, A_UNSIGNED_IDENTITY, G_RGB);
    nv_output(c, A_COMBINER0, G_RGB, A_SPARE0, A_SPARE1, A_DISCARD, G_NONE, G_NONE, 0, 0, 0);
    nv_final(c, A_VARIABLE_A, A_SPARE1, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_B, A_SPARE0, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_C, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_D, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_G, G_ZERO, A_UNSIGNED_IDENTITY, G_ALPHA);
    nv_param(c, A_CONSTANT_COLOR1, c1, 1);
    return 12;
}

static int prog_P4(ctx_t *c)         /* 2.5: bump.H, the specular exponent in alpha */
{
    nv_parami(c, A_NUM_GENERAL, 2);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_A, G_TEXTURE1, A_EXPAND_NORMAL, G_RGB);
    nv_input(c, A_COMBINER0, G_RGB, A_VARIABLE_B, G_TEXTURE0, A_EXPAND_NORMAL, G_RGB);
    nv_output(c, A_COMBINER0, G_RGB, A_PRIMARY_COLOR, A_DISCARD, A_DISCARD, A_SCALE_BY_TWO,
              A_BIAS_BY_NEG_HALF, 1, 0, 0);
    nv_output(c, A_COMBINER0, G_ALPHA, A_DISCARD, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 0, 0, 0);
    nv_output(c, A_COMBINER1, G_RGB, A_PRIMARY_COLOR, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 0, 0, 0);
    nv_input(c, A_COMBINER1, G_ALPHA, A_VARIABLE_A, A_PRIMARY_COLOR, A_UNSIGNED_IDENTITY, G_BLUE);
    nv_input(c, A_COMBINER1, G_ALPHA, A_VARIABLE_B, A_PRIMARY_COLOR, A_UNSIGNED_IDENTITY, G_BLUE);
    nv_output(c, A_COMBINER1, G_ALPHA, A_PRIMARY_COLOR, A_DISCARD, A_DISCARD, A_SCALE_BY_TWO,
              A_BIAS_BY_NEG_HALF, 0, 0, 0);
    nv_final(c, A_VARIABLE_A, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_B, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_C, G_ZERO, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_D, A_PRIMARY_COLOR, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(c, A_VARIABLE_G, A_PRIMARY_COLOR, A_UNSIGNED_IDENTITY, G_ALPHA);
    return 13;
}

static const float DIFFC[4] = { 0.8f, 0.6f, 0.4f, 1.0f }, SPECC[4] = { 0.3f, 0.3f, 0.5f, 1.0f };

static int run_pass(ctx_t *c, int k)
{
    switch (k) {
    case 0: return prog_A(c);
    case 1: return prog_P1(c);
    case 2: return prog_P2(c);
    case 3: return prog_P3(c, 0, DIFFC);
    case 4: return prog_P3(c, 1, DIFFC);
    case 5: return prog_P3(c, 2, DIFFC);
    case 6: return prog_P4(c);
    default: return prog_P3(c, 0, SPECC);    /* P5 */
    }
}
#define NPASS 8
static const char *const PASS[NPASS] = { "A", "P1", "P2", "P3 modulate", "P3 inverse",
                                         "P3 ignore", "P4", "P5" };

/* ---- the tests ------------------------------------------------------------------------- */

TEST(header_under_test)
{
    ctx_t c[3];
    int i, n;
    printf("    fxnv10.h: %s\n", FXNV_FROM);
    CHECK(FXNV_REGISTER_COMBINERS == A_REGISTER_COMBINERS && FXNV_VARIABLE_A == A_VARIABLE_A
          && FXNV_VARIABLE_G == A_VARIABLE_G && FXNV_CONSTANT_COLOR0 == A_CONSTANT_COLOR0
          && FXNV_CONSTANT_COLOR1 == A_CONSTANT_COLOR1 && FXNV_PRIMARY_COLOR == A_PRIMARY_COLOR
          && FXNV_SECONDARY_COLOR == A_SECONDARY_COLOR && FXNV_SPARE0 == A_SPARE0
          && FXNV_SPARE1 == A_SPARE1 && FXNV_DISCARD == A_DISCARD && FXNV_E_TIMES_F == A_E_TIMES_F
          && FXNV_SPARE0_PLUS_SECONDARY_COLOR == A_SPARE0_PLUS_SECONDARY,
          "registers and variables are Appendix A's");
    CHECK(FXNV_UNSIGNED_IDENTITY == A_UNSIGNED_IDENTITY && FXNV_UNSIGNED_INVERT == A_UNSIGNED_INVERT
          && FXNV_EXPAND_NORMAL == A_EXPAND_NORMAL && FXNV_EXPAND_NEGATE == A_EXPAND_NEGATE
          && FXNV_HALF_BIAS_NORMAL == A_HALF_BIAS_NORMAL && FXNV_HALF_BIAS_NEGATE == A_HALF_BIAS_NEGATE
          && FXNV_SIGNED_IDENTITY == A_SIGNED_IDENTITY && FXNV_SIGNED_NEGATE == A_SIGNED_NEGATE
          && FXNV_SCALE_BY_TWO == A_SCALE_BY_TWO && FXNV_SCALE_BY_FOUR == A_SCALE_BY_FOUR
          && FXNV_SCALE_BY_ONE_HALF == A_SCALE_BY_ONE_HALF
          && FXNV_BIAS_BY_NEGATIVE_ONE_HALF == A_BIAS_BY_NEG_HALF,
          "mappings, scales and the bias are Appendix A's");
    CHECK(FXNV_COMBINER_INPUT == A_COMBINER_INPUT && FXNV_COMBINER_MAPPING == A_COMBINER_MAPPING
          && FXNV_COMBINER_COMPONENT_USAGE == A_COMBINER_USAGE && FXNV_COMBINER_AB_DOT_PRODUCT == A_AB_DOT
          && FXNV_COMBINER_CD_DOT_PRODUCT == A_CD_DOT && FXNV_COMBINER_MUX_SUM == A_MUX_SUM
          && FXNV_COMBINER_SCALE == A_SCALE && FXNV_COMBINER_BIAS == A_BIAS
          && FXNV_COMBINER_AB_OUTPUT == A_AB_OUTPUT && FXNV_COMBINER_CD_OUTPUT == A_CD_OUTPUT
          && FXNV_COMBINER_SUM_OUTPUT == A_SUM_OUTPUT && FXNV_MAX_GENERAL_COMBINERS == A_MAX_GENERAL
          && FXNV_NUM_GENERAL_COMBINERS == A_NUM_GENERAL && FXNV_COLOR_SUM_CLAMP == A_COLOR_SUM_CLAMP
          && FXNV_COMBINER0 == A_COMBINER0 && FXNV_COMBINER7 == A_COMBINER7,
          "query pnames and the stages are Appendix A's");
    CHECK(FXNV_GL_ZERO == G_ZERO && FXNV_GL_FOG == G_FOG && FXNV_GL_BLUE == G_BLUE
          && FXNV_GL_ALPHA == G_ALPHA && FXNV_GL_RGB == G_RGB && FXNV_GL_TEXTURE0 == G_TEXTURE0
          && FXNV_INVALID_ENUM == E_ENUM && FXNV_INVALID_VALUE == E_VALUE
          && FXNV_INVALID_OPERATION == E_OP && FXNV_OK == 0, "the core GL values are GL's");
    CHECK_EQ_I(FXNV_MAX_GENERAL, 2);
    /* every member 4 bytes, no padding (fxnv_same compares bytes), the serial last */
    CHECK_EQ_I(sizeof(struct fxnv_input), 12);
    CHECK_EQ_I(sizeof(struct fxnv_portion), 80);
    CHECK_EQ_I(offsetof(struct fxnv_state, stage), 44);
    CHECK_EQ_I(offsetof(struct fxnv_state, fin), 364);
    CHECK_EQ_I(offsetof(struct fxnv_state, serial), 448);
    CHECK_EQ_I(sizeof(struct fxnv_state), 452);
    /* MAX_GENERAL_COMBINERS_NV: 2 here; 0.1.105 had no such pname (INVALID_ENUM) */
    for (i = OLD; i <= NEW; i++)
        ctx_init(&c[i], i);
    for (i = OLD; i <= NEW; i++) {
        float v[4] = { -7.0f, -7.0f, -7.0f, -7.0f };
        int col;
        n = gl_get(&c[i], A_MAX_GENERAL, v, &col);
        if (i == NEW) {
            CHECK(n == 1 && v[0] == 2.0f && !col, "NEW: GL_MAX_GENERAL_COMBINERS_NV = 2");
            CHECK_EQ_U(geterr(&c[i]), E_NONE);
        }
        else {
            CHECK(n == 0 && v[0] == -7.0f, "OLD/OFF: nothing written");
            CHECK_EQ_U(geterr(&c[i]), E_ENUM);
        }
    }
}

TEST(the_initial_state_is_the_specs_table)
{
    struct fxnv_state s;
    ctx_t old;
    int st, po, k;
    memset(&s, 0xA5, sizeof(s));
    s.serial = 7u;
    fxnv_init(&s);
    CHECK_EQ_U(s.serial, 7u);                       /* the serial is kept */
    CHECK_EQ_U(s.enabled, 0u);
    /* COLOR_SUM_CLAMP_NV starts True: the spec's New State table (the reviewed build,
     * bfda3c6, started it at 0) */
    CHECK_EQ_U(s.colorSumClamp, 1u);
    CHECK_EQ_I(s.numGeneral, 1);
    for (k = 0; k < 4; k++)
        CHECK(fbits(s.c0[k]) == 0u && fbits(s.c1[k]) == 0u, "constants +0.0");
    for (st = 0; st < 2; st++)
        for (po = 0; po < 2; po++) {
            const struct fxnv_portion *p = &s.stage[st][po];
            unsigned int u = po ? G_ALPHA : G_RGB;
            CHECK(p->in[0].input == A_PRIMARY_COLOR && p->in[0].mapping == A_UNSIGNED_IDENTITY
                  && p->in[0].usage == u, "A = PRIMARY_COLOR, unsigned identity, own component");
            CHECK(p->in[1].input == G_ZERO && p->in[1].mapping == A_UNSIGNED_INVERT
                  && p->in[1].usage == u, "B = ZERO, unsigned invert");
            CHECK(p->in[2].input == G_ZERO && p->in[2].mapping == A_UNSIGNED_IDENTITY
                  && p->in[2].usage == u && p->in[3].input == G_ZERO
                  && p->in[3].mapping == A_UNSIGNED_IDENTITY && p->in[3].usage == u,
                  "C = D = ZERO, unsigned identity");
            CHECK(p->ab == A_DISCARD && p->cd == A_DISCARD && p->sum == A_SPARE0
                  && p->scale == G_NONE && p->bias == G_NONE && !p->abDot && !p->cdDot
                  && !p->muxSum, "outputs DISCARD, DISCARD, SPARE0; no scale, bias, dot, mux");
        }
    CHECK(s.fin[0].input == G_FOG && s.fin[0].usage == G_ALPHA, "final A = FOG alpha");
    CHECK(s.fin[1].input == A_SPARE0_PLUS_SECONDARY && s.fin[1].usage == G_RGB,
          "final B = SPARE0 + SECONDARY");
    CHECK(s.fin[2].input == G_FOG && s.fin[2].usage == G_RGB, "final C = FOG RGB");
    for (k = 3; k < 6; k++)
        CHECK(s.fin[k].input == G_ZERO && s.fin[k].usage == G_RGB, "final D, E, F = ZERO");
    CHECK(s.fin[6].input == A_SPARE0 && s.fin[6].usage == G_ALPHA, "final G = SPARE0 alpha");
    for (k = 0; k < 7; k++)
        CHECK_EQ_U(s.fin[k].mapping, A_UNSIGNED_IDENTITY);
    /* glGetBooleanv(COLOR_SUM_CLAMP_NV) on a new context reads GL_TRUE; the reviewed init
     * read GL_FALSE - the buggy value */
    {
        ctx_t n;
        float g[4] = { -7.0f, -7.0f, -7.0f, -7.0f };
        int col;
        ctx_init(&n, NEW);
        CHECK(gl_get(&n, A_COLOR_SUM_CLAMP, g, &col) == 1 && g[0] == 1.0f && !col,
              "a new context reads the colour-sum clamp TRUE");
        n.s.colorSumClamp = 0u;                     /* fork bfda3c6's fxnv_init */
        CHECK(gl_get(&n, A_COLOR_SUM_CLAMP, g, &col) == 1 && g[0] == 0.0f,
              "the reviewed init read FALSE");
        CHECK_EQ_U(geterr(&n), E_NONE);
    }
    /* OLD: no state to query */
    ctx_init(&old, OLD);
    CHECK_EQ_I(num_general(&old), -1);
    CHECK_EQ_U(geterr(&old), E_ENUM);
}

TEST(num_general_two_is_accepted_three_rejected)
{
    ctx_t c, o;
    unsigned int ser;
    int n, buggy_two;
    ctx_init(&c, NEW);
    ser = c.s.serial;
    nv_parami(&c, A_NUM_GENERAL, 2);                 /* DOOM 3's P4 and ambient pass */
    CHECK_EQ_U(geterr(&c), E_NONE);
    CHECK_EQ_I(num_general(&c), 2);
    CHECK_EQ_U(c.s.serial, ser + 1u);
    CHECK_EQ_I(c.flushes, 1);
    nv_parami(&c, A_NUM_GENERAL, 3);
    CHECK_EQ_U(geterr(&c), E_VALUE);
    CHECK_EQ_I(num_general(&c), 2);
    CHECK_EQ_U(c.s.serial, ser + 1u);
    CHECK_EQ_I(c.flushes, 1);
    nv_parami(&c, A_NUM_GENERAL, 0);
    CHECK_EQ_U(geterr(&c), E_VALUE);
    nv_parami(&c, A_NUM_GENERAL, -1);
    CHECK_EQ_U(geterr(&c), E_VALUE);
    nv_parami(&c, A_NUM_GENERAL, 1);
    CHECK_EQ_U(geterr(&c), E_NONE);
    CHECK_EQ_I(num_general(&c), 1);
    /* the float form rounds to the nearest integer; NaN and infinities are values out of range */
    nv_paramf(&c, A_NUM_GENERAL, 2.4f);
    CHECK_EQ_I(num_general(&c), 2);
    nv_paramf(&c, A_NUM_GENERAL, 1.49f);
    CHECK_EQ_I(num_general(&c), 1);
    nv_paramf(&c, A_NUM_GENERAL, 2.5f);              /* rounds to 3 */
    CHECK_EQ_U(geterr(&c), E_VALUE);
    nv_paramf(&c, A_NUM_GENERAL, 0.4f);              /* rounds to 0 */
    CHECK_EQ_U(geterr(&c), E_VALUE);
    nv_paramf(&c, A_NUM_GENERAL, NAN);
    CHECK_EQ_U(geterr(&c), E_VALUE);
    nv_paramf(&c, A_NUM_GENERAL, INFINITY);
    CHECK_EQ_U(geterr(&c), E_VALUE);
    nv_paramf(&c, A_NUM_GENERAL, 1e30f);
    CHECK_EQ_U(geterr(&c), E_VALUE);
    CHECK_EQ_I(num_general(&c), 1);
    CHECK_EQ_I(fxnv_round_count(1.5f), 2);
    CHECK_EQ_I(fxnv_round_count(-1.5f), -2);
    CHECK_EQ_I(fxnv_round_count(-INFINITY), -1);
    /* the float just below a half (0x1.fffffep-2): its nearest integer is 0, so
     * INVALID_VALUE, as the spec has it and S0b's nvref.h does. The reviewed rounding,
     * (int) (v + 0.5f), took it to 1 - the float add itself rounds it up to 1.0 - and
     * accepted it: the buggy value */
    {
        const float h = nextafterf(0.5f, 0.0f);
        volatile float sum = h + 0.5f;
        CHECK_EQ_I(fxnv_round_count(h), 0);
        CHECK_EQ_I(fxnv_round_count(-h), 0);
        CHECK_EQ_I((int) sum, 1);                   /* the reviewed value */
        CHECK_EQ_I(fxnv_round_count(0.5f), 1);
        CHECK_EQ_I(fxnv_round_count(-0.5f), -1);
        CHECK_EQ_I(fxnv_round_count(nextafterf(1.5f, 0.0f)), 1);
        CHECK_EQ_I(fxnv_round_count(nextafterf(2.5f, 0.0f)), 2);
        CHECK_EQ_I(fxnv_round_count(nextafterf(-1.5f, 0.0f)), -1);
        ctx_init(&c, NEW);
        nv_paramf(&c, A_NUM_GENERAL, h);
        CHECK_EQ_U(geterr(&c), E_VALUE);
        CHECK_EQ_I(num_general(&c), 1);
        CHECK_EQ_I(c.flushes, 0);
    }
    /* the old/buggy reading: the spec's error text, literally ("greater than or equal to
     * MAX_GENERAL_COMBINERS_NV"), refuses 2 - DOOM 3's P4 would then raise INVALID_VALUE */
    for (n = -1; n <= 3; n++) {
        int literal = n >= 1 && n < FXNV_MAX_GENERAL;
        ctx_init(&c, NEW);
        nv_parami(&c, A_NUM_GENERAL, n);
        CHECK_EQ_U(geterr(&c), (n == 1 || n == 2) ? E_NONE : E_VALUE);
        if (n == 2)
            CHECK(!literal, "the spec-literal check refuses 2");
        else
            CHECK_EQ_I(literal, n == 1);
    }
    buggy_two = 2 >= 1 && 2 < FXNV_MAX_GENERAL;
    CHECK_EQ_I(buggy_two, 0);
    /* OLD 0.1.105: the call is a no-op and NUM_GENERAL_COMBINERS_NV is no pname */
    ctx_init(&o, OLD);
    nv_parami(&o, A_NUM_GENERAL, 3);
    CHECK_EQ_U(geterr(&o), E_NONE);
    CHECK_EQ_I(num_general(&o), -1);
    CHECK_EQ_U(geterr(&o), E_ENUM);
}

/* one call that must fail: what, and the error */
typedef struct {
    const char *what;
    int kind;              /* 0 param(fv) 1 param scalar(f) 2 input 3 output 4 final
                              5 get input 6 get output 7 get final */
    unsigned int a[10];
    unsigned int err;
} badcall;

static const badcall BAD[] = {
    { "param: unknown pname", 0, { 0x1234 }, E_ENUM },
    { "param: scalar form of CONSTANT_COLOR0", 1, { A_CONSTANT_COLOR0 }, E_ENUM },
    { "param: scalar form of CONSTANT_COLOR1", 1, { A_CONSTANT_COLOR1 }, E_ENUM },
    { "param: MAX_GENERAL is read-only", 1, { A_MAX_GENERAL }, E_ENUM },
    { "input: COMBINER2 (only 2 stages)", 2, { A_COMBINER2, G_RGB, A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "input: COMBINER7", 2, { A_COMBINER7, G_RGB, A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "input: below COMBINER0", 2, { A_COMBINER0 - 1, G_RGB, A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "input: portion BLUE", 2, { A_COMBINER0, G_BLUE, A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_BLUE }, E_ENUM },
    { "input: variable E in a general combiner", 2, { A_COMBINER0, G_RGB, A_VARIABLE_E, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "input: E_TIMES_F in a general combiner", 2, { A_COMBINER0, G_RGB, A_VARIABLE_A, A_E_TIMES_F, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "input: SPARE0_PLUS_SECONDARY in a general combiner", 2, { A_COMBINER0, G_RGB, A_VARIABLE_A, A_SPARE0_PLUS_SECONDARY, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "input: DISCARD is no input", 2, { A_COMBINER0, G_RGB, A_VARIABLE_A, A_DISCARD, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "input: TEXTURE2 with 2 units", 2, { A_COMBINER0, G_RGB, A_VARIABLE_A, G_TEXTURE2, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "input: mapping below UNSIGNED_IDENTITY", 2, { A_COMBINER0, G_RGB, A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY - 1, G_RGB }, E_ENUM },
    { "input: a scale is no mapping", 2, { A_COMBINER0, G_RGB, A_VARIABLE_A, G_TEXTURE0, A_SCALE_BY_TWO, G_RGB }, E_ENUM },
    { "input: usage RGBA", 2, { A_COMBINER0, G_RGB, A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGBA }, E_ENUM },
    { "input: an enum error wins over a pairing error", 2, { A_COMBINER0, G_ALPHA, A_VARIABLE_A, G_TEXTURE0, A_SCALE_BY_TWO, G_RGB }, E_ENUM },
    { "input: RGB usage on the alpha portion", 2, { A_COMBINER0, G_ALPHA, A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGB }, E_OP },
    { "input: BLUE usage on the RGB portion", 2, { A_COMBINER1, G_RGB, A_VARIABLE_D, G_TEXTURE1, A_SIGNED_NEGATE, G_BLUE }, E_OP },
    { "input: FOG with ALPHA usage", 2, { A_COMBINER0, G_RGB, A_VARIABLE_C, G_FOG, A_UNSIGNED_IDENTITY, G_ALPHA }, E_OP },
    { "input: FOG with ALPHA usage on the alpha portion", 2, { A_COMBINER1, G_ALPHA, A_VARIABLE_B, G_FOG, A_UNSIGNED_INVERT, G_ALPHA }, E_OP },
    { "output: COMBINER2", 3, { A_COMBINER2, G_RGB, A_SPARE0, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 0, 0, 0 }, E_ENUM },
    { "output: portion BLUE", 3, { A_COMBINER0, G_BLUE, A_SPARE0, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 0, 0, 0 }, E_ENUM },
    { "output: ZERO is no output", 3, { A_COMBINER0, G_RGB, G_ZERO, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 0, 0, 0 }, E_ENUM },
    { "output: a constant is no output", 3, { A_COMBINER0, G_RGB, A_DISCARD, A_CONSTANT_COLOR0, A_DISCARD, G_NONE, G_NONE, 0, 0, 0 }, E_ENUM },
    { "output: FOG is no output", 3, { A_COMBINER0, G_RGB, A_DISCARD, A_DISCARD, G_FOG, G_NONE, G_NONE, 0, 0, 0 }, E_ENUM },
    { "output: TEXTURE2 with 2 units", 3, { A_COMBINER0, G_RGB, G_TEXTURE2, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 0, 0, 0 }, E_ENUM },
    { "output: the bias is no scale", 3, { A_COMBINER0, G_RGB, A_SPARE0, A_DISCARD, A_DISCARD, A_BIAS_BY_NEG_HALF, G_NONE, 0, 0, 0 }, E_ENUM },
    { "output: a scale is no bias", 3, { A_COMBINER0, G_RGB, A_SPARE0, A_DISCARD, A_DISCARD, G_NONE, A_SCALE_BY_TWO, 0, 0, 0 }, E_ENUM },
    { "output: AB dot on the alpha portion", 3, { A_COMBINER0, G_ALPHA, A_SPARE0, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 1, 0, 0 }, E_VALUE },
    { "output: CD dot on the alpha portion", 3, { A_COMBINER1, G_ALPHA, A_DISCARD, A_SPARE1, A_DISCARD, G_NONE, G_NONE, 0, 1, 0 }, E_VALUE },
    { "output: scale 1/2 with bias -1/2", 3, { A_COMBINER0, G_RGB, A_SPARE0, A_DISCARD, A_DISCARD, A_SCALE_BY_ONE_HALF, A_BIAS_BY_NEG_HALF, 0, 0, 0 }, E_OP },
    { "output: scale 4 with bias -1/2", 3, { A_COMBINER0, G_RGB, A_SPARE0, A_DISCARD, A_DISCARD, A_SCALE_BY_FOUR, A_BIAS_BY_NEG_HALF, 0, 0, 0 }, E_OP },
    { "output: ab = cd", 3, { A_COMBINER0, G_RGB, A_SPARE0, A_SPARE0, A_DISCARD, G_NONE, G_NONE, 0, 0, 0 }, E_OP },
    { "output: ab = sum", 3, { A_COMBINER0, G_RGB, A_SPARE1, A_DISCARD, A_SPARE1, G_NONE, G_NONE, 0, 0, 0 }, E_OP },
    { "output: cd = sum", 3, { A_COMBINER0, G_ALPHA, A_DISCARD, A_PRIMARY_COLOR, A_PRIMARY_COLOR, G_NONE, G_NONE, 0, 0, 0 }, E_OP },
    { "final: a constant is no variable", 4, { A_CONSTANT_COLOR0, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "final: EXPAND_NORMAL (the final combiner is unsigned)", 4, { A_VARIABLE_A, G_TEXTURE0, A_EXPAND_NORMAL, G_RGB }, E_ENUM },
    { "final: SIGNED_IDENTITY", 4, { A_VARIABLE_D, G_TEXTURE0, A_SIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "final: DISCARD is no input", 4, { A_VARIABLE_B, A_DISCARD, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "final: TEXTURE2 with 2 units", 4, { A_VARIABLE_B, G_TEXTURE2, A_UNSIGNED_IDENTITY, G_RGB }, E_ENUM },
    { "final: usage RGBA", 4, { A_VARIABLE_B, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGBA }, E_ENUM },
    { "final: E given E_TIMES_F", 4, { A_VARIABLE_E, A_E_TIMES_F, A_UNSIGNED_IDENTITY, G_RGB }, E_OP },
    { "final: F given SPARE0_PLUS_SECONDARY", 4, { A_VARIABLE_F, A_SPARE0_PLUS_SECONDARY, A_UNSIGNED_IDENTITY, G_RGB }, E_OP },
    { "final: G given E_TIMES_F", 4, { A_VARIABLE_G, A_E_TIMES_F, A_UNSIGNED_IDENTITY, G_ALPHA }, E_OP },
    { "final: G given E_TIMES_F with BLUE usage", 4, { A_VARIABLE_G, A_E_TIMES_F, A_UNSIGNED_IDENTITY, G_BLUE }, E_OP },
    { "final: G given SPARE0_PLUS_SECONDARY with BLUE usage", 4, { A_VARIABLE_G, A_SPARE0_PLUS_SECONDARY, A_UNSIGNED_INVERT, G_BLUE }, E_OP },
    { "final: A given SPARE0_PLUS_SECONDARY", 4, { A_VARIABLE_A, A_SPARE0_PLUS_SECONDARY, A_UNSIGNED_IDENTITY, G_RGB }, E_OP },
    { "final: G with RGB usage", 4, { A_VARIABLE_G, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_RGB }, E_OP },
    { "final: BLUE usage on A", 4, { A_VARIABLE_A, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_BLUE }, E_OP },
    { "final: BLUE usage on F", 4, { A_VARIABLE_F, G_TEXTURE0, A_UNSIGNED_IDENTITY, G_BLUE }, E_OP },
    { "final: ALPHA usage of E_TIMES_F", 4, { A_VARIABLE_B, A_E_TIMES_F, A_UNSIGNED_IDENTITY, G_ALPHA }, E_OP },
    { "final: ALPHA usage of SPARE0_PLUS_SECONDARY", 4, { A_VARIABLE_C, A_SPARE0_PLUS_SECONDARY, A_UNSIGNED_INVERT, G_ALPHA }, E_OP },
    { "get input: unknown pname", 5, { A_COMBINER0, G_RGB, A_VARIABLE_A, A_SCALE }, E_ENUM },
    { "get input: COMBINER2", 5, { A_COMBINER2, G_RGB, A_VARIABLE_A, A_COMBINER_INPUT }, E_ENUM },
    { "get input: variable E", 5, { A_COMBINER0, G_ALPHA, A_VARIABLE_E, A_COMBINER_INPUT }, E_ENUM },
    { "get output: unknown pname", 6, { A_COMBINER1, G_ALPHA, A_COMBINER_INPUT }, E_ENUM },
    { "get output: portion BLUE", 6, { A_COMBINER0, G_BLUE, A_SCALE }, E_ENUM },
    { "get final: unknown pname", 7, { A_VARIABLE_G, A_AB_OUTPUT }, E_ENUM },
    { "get final: DISCARD is no variable", 7, { A_DISCARD, A_COMBINER_INPUT }, E_ENUM },
};
#define NBAD ((int) (sizeof(BAD) / sizeof(BAD[0])))

/* run one call; *wrote = a getter wrote its parameter */
static void issue(ctx_t *c, const badcall *b, int *wrote)
{
    const unsigned int *a = b->a;
    unsigned int out = 0x5a5a5a5au;
    float v[4] = { (float) a[1], 0.0f, 0.0f, 0.0f };
    *wrote = 0;
    switch (b->kind) {
    case 0: nv_param(c, a[0], v, 1); break;
    case 1: nv_param(c, a[0], v, 0); break;
    case 2: nv_input(c, a[0], a[1], a[2], a[3], a[4], a[5]); break;
    case 3: nv_output(c, a[0], a[1], a[2], a[3], a[4], a[5], a[6], (int) a[7], (int) a[8], (int) a[9]); break;
    case 4: nv_final(c, a[0], a[1], a[2], a[3]); break;
    case 5: *wrote = nv_get_input(c, a[0], a[1], a[2], a[3], &out); break;
    case 6: *wrote = nv_get_output(c, a[0], a[1], a[2], &out); break;
    default: *wrote = nv_get_final(c, a[0], a[1], &out); break;
    }
    if (out != 0x5a5a5a5au)
        *wrote = 1;
}

TEST(every_spec_error_changes_nothing)
{
    int i, icd, bad[3] = { 0, 0, 0 };
    for (icd = OLD; icd <= NEW; icd++)
        for (i = 0; i < NBAD; i++) {
            ctx_t c;
            struct fxnv_state before;
            int wrote, fl;
            unsigned int e, want = icd == NEW ? BAD[i].err : icd == OFF ? E_OP : E_NONE;
            ctx_init(&c, icd);
            if (icd != OLD) {                 /* a program in place: DOOM 3's P4 */
                c.icd = NEW;
                prog_P4(&c);
                c.icd = icd;
                (void) geterr(&c);
            }
            before = c.s;
            fl = c.flushes;
            issue(&c, &BAD[i], &wrote);
            e = geterr(&c);
            if (e != want || wrote || c.flushes != fl || memcmp(&before, &c.s, sizeof(before))) {
                bad[icd]++;
                fprintf(stderr, "    %s: %s - error %x (want %x)%s%s%s\n", ICD[icd], BAD[i].what,
                        e, want, wrote ? ", a getter wrote" : "",
                        c.flushes != fl ? ", flushed" : "",
                        memcmp(&before, &c.s, sizeof(before)) ? ", the state changed" : "");
            }
        }
    printf("    %d failing calls: wrong ones OLD %d, OFF %d, NEW %d\n", NBAD, bad[OLD], bad[OFF], bad[NEW]);
    CHECK_EQ_I(bad[NEW], 0);
    CHECK_EQ_I(bad[OFF], 0);       /* each INVALID_OPERATION, nothing changed */
    CHECK_EQ_I(bad[OLD], 0);       /* each a silent no-op */
    CHECK(NBAD >= 50, "the table holds every error class");
}

TEST(the_edges_the_spec_allows_are_accepted)
{
    ctx_t c;
    unsigned int v;
    ctx_init(&c, NEW);
    /* every output DISCARD; scale 2 with the bias; 4 and 1/2 without it */
    nv_output(&c, A_COMBINER0, G_RGB, A_DISCARD, A_DISCARD, A_DISCARD, A_SCALE_BY_TWO, A_BIAS_BY_NEG_HALF, 1, 1, 0);
    nv_output(&c, A_COMBINER0, G_ALPHA, A_SPARE0, A_SPARE1, A_DISCARD, A_SCALE_BY_FOUR, G_NONE, 0, 0, 1);
    nv_output(&c, A_COMBINER1, G_RGB, G_TEXTURE1, G_TEXTURE0, A_SECONDARY_COLOR, A_SCALE_BY_ONE_HALF, G_NONE, 0, 1, 1);
    /* alpha portion BLUE; RGB portion ALPHA; FOG RGB; FOG BLUE on the alpha portion */
    nv_input(&c, A_COMBINER1, G_ALPHA, A_VARIABLE_D, A_SPARE1, A_HALF_BIAS_NEGATE, G_BLUE);
    nv_input(&c, A_COMBINER1, G_RGB, A_VARIABLE_C, A_CONSTANT_COLOR1, A_EXPAND_NEGATE, G_ALPHA);
    nv_input(&c, A_COMBINER0, G_RGB, A_VARIABLE_B, G_FOG, A_UNSIGNED_INVERT, G_RGB);
    nv_input(&c, A_COMBINER0, G_ALPHA, A_VARIABLE_A, G_FOG, A_UNSIGNED_INVERT, G_BLUE);
    /* final: A..D may read E_TIMES_F; B..D SPARE0_PLUS_SECONDARY; G may read BLUE */
    nv_final(&c, A_VARIABLE_A, A_E_TIMES_F, A_UNSIGNED_INVERT, G_RGB);
    nv_final(&c, A_VARIABLE_D, A_SPARE0_PLUS_SECONDARY, A_UNSIGNED_IDENTITY, G_RGB);
    nv_final(&c, A_VARIABLE_G, G_TEXTURE1, A_UNSIGNED_INVERT, G_BLUE);
    nv_final(&c, A_VARIABLE_E, A_SECONDARY_COLOR, A_UNSIGNED_IDENTITY, G_ALPHA);
    CHECK_EQ_U(geterr(&c), E_NONE);
    CHECK(nv_get_output(&c, A_COMBINER1, G_RGB, A_SUM_OUTPUT, &v) && v == A_SECONDARY_COLOR,
          "sum to SECONDARY_COLOR stored");
    CHECK(nv_get_output(&c, A_COMBINER0, G_ALPHA, A_MUX_SUM, &v) && v == 1u, "mux stored as 1");
    CHECK(nv_get_final(&c, A_VARIABLE_A, A_COMBINER_INPUT, &v) && v == A_E_TIMES_F,
          "final A = E_TIMES_F stored");
    /* a dot product with a sum output: the spec's 2003 revision removed that error ("the
     * hardware is capable of summing the two dot products") */
    CHECK(nv_get_output(&c, A_COMBINER1, G_RGB, A_CD_DOT, &v) && v == 1u, "cd dot with a sum stored");
    CHECK_EQ_U(geterr(&c), E_NONE);
    /* OFF: the same calls are INVALID_OPERATION and store nothing; OLD 0.1.105: no error,
     * nothing stored (generic_noop) */
    ctx_init(&c, OFF);
    nv_final(&c, A_VARIABLE_A, A_E_TIMES_F, A_UNSIGNED_INVERT, G_RGB);
    CHECK_EQ_U(geterr(&c), E_OP);
    CHECK_EQ_U(c.s.fin[0].input, G_FOG);
    ctx_init(&c, OLD);
    nv_output(&c, A_COMBINER1, G_RGB, G_TEXTURE1, G_TEXTURE0, A_SECONDARY_COLOR, A_SCALE_BY_ONE_HALF, G_NONE, 0, 1, 1);
    CHECK_EQ_U(geterr(&c), E_NONE);
    CHECK_EQ_U(c.s.stage[1][0].sum, 0u);
    /* the buggy value: the pre-2003 spec's rule (a dot product forces sumOutput DISCARD)
     * would have refused the third output above */
    CHECK(A_SECONDARY_COLOR != A_DISCARD, "that call names a sum output with a dot product");
}

TEST(a_call_that_changes_nothing_returns_before_any_flush)
{
    ctx_t c, o;
    int k, calls, first, again, naive;
    ctx_init(&c, NEW);
    for (k = 0; k < NPASS; k++) {
        unsigned int ser;
        /* the program the pass before left, then this pass's: real changes only */
        calls = run_pass(&c, k);
        CHECK_EQ_U(geterr(&c), E_NONE);
        first = c.flushes;
        ser = c.s.serial;
        /* DOOM 3 re-issues the whole program on the next surface of the same pass */
        run_pass(&c, k);
        again = c.flushes - first;
        naive = calls;              /* a flush on every call: the buggy value */
        CHECK_EQ_I(again, 0);
        CHECK_EQ_U(c.s.serial, ser);
        CHECK(naive > again, "a flush per call would flush every re-issued call");
        CHECK_EQ_U(geterr(&c), E_NONE);
    }
    /* the parameters no DOOM 3 pass sets: COLOR_SUM_CLAMP (it starts TRUE, and any non-zero
     * is the same flag), and every constant form; the same values again change nothing */
    ctx_init(&c, NEW);
    nv_parami(&c, A_COLOR_SUM_CLAMP, 1);
    nv_parami(&c, A_COLOR_SUM_CLAMP, 7);
    nv_paramf(&c, A_COLOR_SUM_CLAMP, -0.5f);
    first = c.flushes;                               /* none: TRUE is the initial value */
    nv_parami(&c, A_COLOR_SUM_CLAMP, 0);
    again = c.flushes;                               /* the first real change */
    nv_paramf(&c, A_COLOR_SUM_CLAMP, -0.0f);         /* -0.0 is zero: FALSE again */
    nv_parami(&c, A_NUM_GENERAL, 1);
    nv_param(&c, A_CONSTANT_COLOR0, DIFFC, 1);
    {
        /* GL's INT_TO_FLOAT(0) is 1/(2^32-1), not 0: the first iv call is a change */
        const int iv[4] = { 0, 0x40000000, 0, 0x7fffffff };
        nv_paramiv(&c, A_CONSTANT_COLOR1, iv);
        k = c.flushes;
        nv_param(&c, A_CONSTANT_COLOR0, DIFFC, 1);
        nv_paramiv(&c, A_CONSTANT_COLOR1, iv);
    }
    CHECK_EQ_I(first, 0);
    CHECK_EQ_I(again, 1);
    CHECK_EQ_I(k, 3);
    CHECK_EQ_I(c.flushes, 3);
    CHECK_EQ_U(geterr(&c), E_NONE);
    nv_parami(&c, A_COLOR_SUM_CLAMP, 1);
    CHECK_EQ_I(c.flushes, 4);
    /* the buggy value: from the reviewed init (bfda3c6: the clamp FALSE) an application's
     * first glCombinerParameteriNV(COLOR_SUM_CLAMP_NV, GL_TRUE) was a change - a flush */
    ctx_init(&c, NEW);
    c.s.colorSumClamp = 0u;
    nv_parami(&c, A_COLOR_SUM_CLAMP, 1);
    CHECK_EQ_I(c.flushes, 1);
    /* each real change bumps the serial once; a flag given as any non-zero is the same flag */
    ctx_init(&c, NEW);
    nv_output(&c, A_COMBINER0, G_RGB, A_SPARE0, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 1, 0, 0);
    k = (int) c.s.serial;
    nv_output(&c, A_COMBINER0, G_RGB, A_SPARE0, A_DISCARD, A_DISCARD, G_NONE, G_NONE, 7, 0, 0);
    CHECK_EQ_I((int) c.s.serial, k);
    gl_enable(&c, 1);
    gl_enable(&c, 1);
    CHECK_EQ_I((int) c.s.serial, k + 1);
    gl_enable(&c, 0);
    CHECK_EQ_I((int) c.s.serial, k + 2);
    CHECK_EQ_I(c.flushes, 3);
    /* OLD: glEnable(GL_REGISTER_COMBINERS_NV) is INVALID_ENUM, and nothing is ever stored */
    ctx_init(&o, OLD);
    gl_enable(&o, 1);
    CHECK_EQ_U(geterr(&o), E_ENUM);
    CHECK_EQ_I(run_pass(&o, 6) > 0 && o.flushes == 0 && o.s.serial == 0u, 1);
}

TEST(constants_are_clamped_to_0_1)
{
    ctx_t c, o;
    float v[4], g[4];
    int col, n, iv[4];
    unsigned int ser;
    ctx_init(&c, NEW);
    v[0] = 2.0f; v[1] = -1.0f; v[2] = 0.5f; v[3] = 1.5f;
    nv_param(&c, A_CONSTANT_COLOR0, v, 1);
    n = gl_get(&c, A_CONSTANT_COLOR0, g, &col);
    CHECK(n == 4 && col == 1, "4 values, a colour");
    CHECK(g[0] == 1.0f && fbits(g[1]) == 0u && g[2] == 0.5f && g[3] == 1.0f, "(2, -1, .5, 1.5) -> (1, 0, .5, 1)");
    /* the buggy value: stored as given, the constant would be 2 and -1 */
    CHECK(v[0] == 2.0f && v[1] == -1.0f, "unclamped storage would keep 2 and -1");
    /* -0.0, NaN, the infinities, a denormal and just below 1 */
    v[0] = -0.0f; v[1] = NAN; v[2] = INFINITY; v[3] = -INFINITY;
    nv_param(&c, A_CONSTANT_COLOR1, v, 1);
    gl_get(&c, A_CONSTANT_COLOR1, g, &col);
    CHECK(fbits(g[0]) == 0u && fbits(g[1]) == 0u && g[2] == 1.0f && fbits(g[3]) == 0u,
          "-0 -> +0, NaN -> 0, +inf -> 1, -inf -> 0");
    CHECK_EQ_U(fbits(fxnv_clampf(-NAN)), 0u);
    CHECK_EQ_U(fbits(fxnv_clampf(1.0e-40f)), fbits(1.0e-40f));
    CHECK_EQ_U(fbits(fxnv_clampf(0.99999994f)), fbits(0.99999994f));
    CHECK_EQ_U(fbits(fxnv_clampf(1.0000001f)), fbits(1.0f));
    /* -0.0 after +0.0 changes nothing: no flush, no serial (fxnv_same compares bytes) */
    v[0] = 0.0f; v[1] = 0.0f; v[2] = 0.0f; v[3] = 0.0f;
    nv_param(&c, A_CONSTANT_COLOR1, v, 1);
    ser = c.s.serial;
    n = c.flushes;
    v[0] = -0.0f;
    nv_param(&c, A_CONSTANT_COLOR1, v, 1);
    CHECK_EQ_U(c.s.serial, ser);
    CHECK_EQ_I(c.flushes, n);
    CHECK_EQ_U(fbits(c.s.c1[0]), 0u);
    /* the integer form maps through INT_TO_FLOAT, then clamps */
    iv[0] = 0x7fffffff; iv[1] = 0; iv[2] = 0x3fffffff; iv[3] = -5;
    nv_paramiv(&c, A_CONSTANT_COLOR0, iv);
    gl_get(&c, A_CONSTANT_COLOR0, g, &col);
    CHECK(g[0] == 1.0f && g[1] > 0.0f && g[1] < 1e-6f && fabsf(g[2] - 0.5f) < 1e-6f
          && fbits(g[3]) == 0u, "iv (INT_MAX, 0, INT_MAX/2, -5) -> (1, ~0, .5, 0)");
    /* ... and a count given as an integer is its value, not a colour mapping */
    iv[0] = 2;
    nv_paramiv(&c, A_NUM_GENERAL, iv);
    CHECK_EQ_I(num_general(&c), 2);
    CHECK_EQ_U(geterr(&c), E_NONE);
    /* OLD: GL_CONSTANT_COLOR0_NV is no pname - INVALID_ENUM, nothing written */
    ctx_init(&o, OLD);
    g[0] = -7.0f;
    CHECK_EQ_I(gl_get(&o, A_CONSTANT_COLOR0, g, &col), 0);
    CHECK(g[0] == -7.0f, "OLD wrote nothing");
    CHECK_EQ_U(geterr(&o), E_ENUM);
}

TEST(getters_round_trip)
{
    ctx_t c[3];
    int i, st, po, va, k, col, bad = 0;
    unsigned int v;
    static const unsigned int OUTP[8] = { A_AB_DOT, A_CD_DOT, A_MUX_SUM, A_SCALE, A_BIAS,
                                          A_AB_OUTPUT, A_CD_OUTPUT, A_SUM_OUTPUT };
    static const unsigned int INP[3] = { A_COMBINER_INPUT, A_COMBINER_MAPPING, A_COMBINER_USAGE };
    for (i = OLD; i <= NEW; i++)
        ctx_init(&c[i], i);
    prog_A(&c[NEW]);
    prog_P4(&c[NEW]);
    /* a flag is stored as 0 or 1, whatever non-zero it was given: the two dot products and
     * the mux, on a portion the spot checks below do not read */
    nv_output(&c[NEW], A_COMBINER1, G_RGB, A_SPARE1, A_SPARE0, A_DISCARD, G_NONE, G_NONE, 7, 7, 7);
    /* the clamp and the enable set apart, so a getter that answered one for the other shows
     * (both ways round, below) */
    nv_parami(&c[NEW], A_COLOR_SUM_CLAMP, 0);
    gl_enable(&c[NEW], 1);
    CHECK_EQ_U(geterr(&c[NEW]), E_NONE);
    /* every input, output and final value reads back what is stored */
    for (st = 0; st < 2; st++)
        for (po = 0; po < 2; po++) {
            const struct fxnv_portion *p = &c[NEW].s.stage[st][po];
            const unsigned int want[8] = { p->abDot, p->cdDot, p->muxSum, p->scale, p->bias,
                                           p->ab, p->cd, p->sum };
            for (va = 0; va < 4; va++)
                for (k = 0; k < 3; k++) {
                    const unsigned int w = k == 0 ? p->in[va].input : k == 1 ? p->in[va].mapping
                                                                           : p->in[va].usage;
                    if (!nv_get_input(&c[NEW], A_COMBINER0 + st, po ? G_ALPHA : G_RGB,
                                      A_VARIABLE_A + va, INP[k], &v) || v != w)
                        bad++;
                }
            for (k = 0; k < 8; k++)
                if (!nv_get_output(&c[NEW], A_COMBINER0 + st, po ? G_ALPHA : G_RGB, OUTP[k], &v)
                    || v != want[k])
                    bad++;
        }
    for (va = 0; va < 7; va++)
        for (k = 0; k < 3; k++) {
            const struct fxnv_input *f = &c[NEW].s.fin[va];
            const unsigned int w = k == 0 ? f->input : k == 1 ? f->mapping : f->usage;
            if (!nv_get_final(&c[NEW], A_VARIABLE_A + va, INP[k], &v) || v != w)
                bad++;
        }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_U(geterr(&c[NEW]), E_NONE);
    /* the flags given as 7 are stored and read back as 1 (stored as given, the getters
     * would answer 7 - the buggy value) */
    CHECK(nv_get_output(&c[NEW], A_COMBINER1, G_RGB, A_AB_DOT, &v) && v == 1u, "abDot 7 reads 1");
    CHECK(nv_get_output(&c[NEW], A_COMBINER1, G_RGB, A_CD_DOT, &v) && v == 1u, "cdDot 7 reads 1");
    CHECK(nv_get_output(&c[NEW], A_COMBINER1, G_RGB, A_MUX_SUM, &v) && v == 1u, "muxSum 7 reads 1");
    CHECK(c[NEW].s.stage[1][0].abDot == 1u && c[NEW].s.stage[1][0].cdDot == 1u
          && c[NEW].s.stage[1][0].muxSum == 1u, "stored as 1, not 7");
    /* the values P4 left, spot-checked against the program itself */
    CHECK(nv_get_output(&c[NEW], A_COMBINER0, G_RGB, A_SCALE, &v) && v == A_SCALE_BY_TWO, "P4 scale");
    CHECK(nv_get_output(&c[NEW], A_COMBINER0, G_RGB, A_BIAS, &v) && v == A_BIAS_BY_NEG_HALF, "P4 bias");
    CHECK(nv_get_input(&c[NEW], A_COMBINER1, G_ALPHA, A_VARIABLE_B, A_COMBINER_USAGE, &v) && v == G_BLUE, "P4 B blue");
    CHECK(nv_get_final(&c[NEW], A_VARIABLE_D, A_COMBINER_INPUT, &v) && v == A_PRIMARY_COLOR, "P4 final D");
    CHECK(nv_get_input(&c[NEW], A_COMBINER0, G_ALPHA, A_VARIABLE_A, A_COMBINER_INPUT, &v)
          && v == A_PRIMARY_COLOR, "an input no pass set keeps the spec's initial value");
    /* glGet of the six: counts, the colour flag and the values */
    {
        float g[4];
        static const unsigned int PN[6] = { A_REGISTER_COMBINERS, A_NUM_GENERAL, A_COLOR_SUM_CLAMP,
                                            A_MAX_GENERAL, A_CONSTANT_COLOR0, A_CONSTANT_COLOR1 };
        static const int NN[6] = { 1, 1, 1, 1, 4, 4 };
        float W0[6] = { 1.0f, 2.0f, 0.0f, 2.0f, 0.5f, 0.0f };
        int way;
        /* enabled with the clamp off; then disabled with the clamp on (5: any non-zero) */
        for (way = 0; way < 2; way++) {
            if (way == 1) {
                gl_enable(&c[NEW], 0);
                nv_parami(&c[NEW], A_COLOR_SUM_CLAMP, 5);
                W0[0] = 0.0f;
                W0[2] = 1.0f;
            }
            for (k = 0; k < 6; k++) {
                int n = gl_get(&c[NEW], PN[k], g, &col);
                CHECK(n == NN[k] && col == (k >= 4) && g[0] == W0[k],
                      "glGet: count, colour flag, value");
            }
        }
        CHECK_EQ_I(gl_get(&c[NEW], A_COMBINER0, g, &col), 0);   /* not a state pname */
        CHECK_EQ_U(geterr(&c[NEW]), E_ENUM);
        /* OLD and OFF: INVALID_ENUM, nothing written */
        for (i = OLD; i <= OFF; i++)
            for (k = 0; k < 6; k++) {
                g[0] = -7.0f;
                CHECK(gl_get(&c[i], PN[k], g, &col) == 0 && g[0] == -7.0f, "OLD/OFF: no value");
                CHECK_EQ_U(geterr(&c[i]), E_ENUM);
            }
    }
    /* the getters off: OFF raises INVALID_OPERATION, OLD is a no-op; neither writes */
    for (i = OLD; i <= OFF; i++) {
        v = 0x5a5a5a5au;
        CHECK_EQ_I(nv_get_input(&c[i], A_COMBINER0, G_RGB, A_VARIABLE_A, A_COMBINER_INPUT, &v), 0);
        CHECK_EQ_I(nv_get_output(&c[i], A_COMBINER0, G_RGB, A_SCALE, &v), 0);
        CHECK_EQ_I(nv_get_final(&c[i], A_VARIABLE_G, A_COMBINER_INPUT, &v), 0);
        CHECK_EQ_U(v, 0x5a5a5a5au);
        CHECK_EQ_U(geterr(&c[i]), i == OFF ? E_OP : E_NONE);
    }
}

TEST(push_and_pop_restore_the_program)
{
    ctx_t c, before;
    struct fxnv_state saved, first;
    attrib_t at;
    unsigned int ser;
    int fl;
    ctx_init(&c, NEW);
    prog_P4(&c);
    gl_enable(&c, 1);
    first = c.s;
    /* glPushAttrib(GL_TEXTURE_BIT | GL_ENABLE_BIT) */
    push_attrib(&c, &at, AT_TEXTURE | AT_ENABLE);
    saved = at.nv;
    prog_P3(&c, 1, SPECC);
    gl_enable(&c, 0);
    CHECK(!fxnv_same(&c.s, &saved), "the program changed");
    ser = c.s.serial;
    fl = c.flushes;
    before = c;
    /* glPopAttrib: the NV node first - it brings the enable back with the program - then
     * pop_enable_group, which finds the enable already right and does nothing */
    pop_attrib(&c, &at);
    CHECK(fxnv_same(&c.s, &first), "everything but the serial is back");
    CHECK_EQ_U(c.s.serial, ser + 1u);            /* one restore: one serial, one flush */
    CHECK_EQ_I(c.flushes, fl + 1);
    CHECK(c.s.serial != saved.serial, "the serial never goes back to a value it had");
    /* the old value: the reviewed test popped the GL_ENABLE_BIT group first - an order
     * attrib.c does not run - and so counted the enable and the program apart: +2, +2 */
    {
        ctx_t m = before;
        if ((at.enabled != 0) != (m.s.enabled != 0))
            gl_enable(&m, at.enabled != 0);
        if (fxnv_restore(&m.s, &at.nv, 0)) {
            m.flushes++;
            (void) fxnv_restore(&m.s, &at.nv, 1);
        }
        CHECK(fxnv_same(&m.s, &first), "the same state either way");
        CHECK_EQ_U(m.s.serial, ser + 2u);
        CHECK_EQ_I(m.flushes, fl + 2);
    }
    /* the buggy value: a restore that copied the serial back would rewind it to the value
     * the state had at the push - a hardware decision keyed on it would look current */
    CHECK(saved.serial < ser, "the old serial is one an older decision was cached under");
    /* GL_TEXTURE_BIT alone brings the enable back too: the NV node carries it (a restore that
     * kept the current enable - the buggy value - would leave it off) */
    push_attrib(&c, &at, AT_TEXTURE);
    gl_enable(&c, 0);
    CHECK_EQ_U(c.s.enabled, 0u);
    fl = c.flushes;
    pop_attrib(&c, &at);
    CHECK_EQ_U(c.s.enabled, 1u);
    CHECK(fxnv_same(&c.s, &first), "the program and the enable are back");
    CHECK_EQ_I(c.flushes, fl + 1);
    /* a pop that changes nothing touches nothing */
    ser = c.s.serial;
    fl = c.flushes;
    CHECK_EQ_I(fxnv_restore(&c.s, &saved, 0), 0);
    CHECK_EQ_I(fxnv_restore(&c.s, &saved, 1), 0);
    CHECK_EQ_U(c.s.serial, ser);
    CHECK_EQ_I(c.flushes, fl);
    /* commit = 0 only asks */
    prog_A(&c);
    ser = c.s.serial;
    CHECK_EQ_I(fxnv_restore(&c.s, &saved, 0), 1);
    CHECK_EQ_U(c.s.serial, ser);
    CHECK(!fxnv_same(&c.s, &saved), "asking restores nothing");
    /* a pop where only a constant, the count or the clamp changed restores it too: every
     * byte before the serial is the state */
    {
        static const float red[4] = { 1.0f, 0.0f, 0.0f, 1.0f };
        int which;
        for (which = 0; which < 3; which++) {
            prog_P2(&c);
            saved = c.s;
            if (which == 0)
                nv_param(&c, A_CONSTANT_COLOR1, red, 1);
            else if (which == 1)
                nv_parami(&c, A_NUM_GENERAL, 2);
            else
                nv_parami(&c, A_COLOR_SUM_CLAMP, !c.s.colorSumClamp);
            CHECK(!fxnv_same(&c.s, &saved), "one value changed");
            ser = c.s.serial;
            CHECK_EQ_I(fxnv_restore(&c.s, &saved, 0), 1);
            CHECK_EQ_I(fxnv_restore(&c.s, &saved, 1), 1);
            CHECK(fxnv_same(&c.s, &saved), "and it is back");
            CHECK_EQ_U(c.s.serial, ser + 1u);
            CHECK(c.s.c1[0] == saved.c1[0] && c.s.numGeneral == saved.numGeneral
                  && c.s.colorSumClamp == saved.colorSumClamp, "the value itself is back");
        }
        CHECK_EQ_U(geterr(&c), E_NONE);
    }
    /* GL_ENABLE_BIT alone: only the enable comes back */
    push_attrib(&c, &at, AT_ENABLE);
    prog_P1(&c);
    gl_enable(&c, 0);
    pop_attrib(&c, &at);
    CHECK_EQ_U(c.s.enabled, 1u);
    CHECK_EQ_U(c.s.enabled, at.enabled);
    CHECK(!fxnv_same(&c.s, &at.nv), "the program stays P1's");
    CHECK_EQ_I(c.s.numGeneral, 1);
    /* OLD: no node is pushed - 0.1.105's GL_TEXTURE_BIT carries no combiner state */
    {
        ctx_t o;
        struct fxnv_state z;
        ctx_init(&o, OLD);
        memset(&z, 0, sizeof(z));
        prog_P4(&o);
        CHECK(memcmp(&o.s, &z, sizeof(z)) == 0, "OLD has no state to push");
    }
}

TEST(the_switch_reads_its_words)
{
    static const struct { const char *e; int mode, known; } W[] = {
        { NULL, FXNV_OFF, 1 }, { "", FXNV_OFF, 1 }, { "  \t", FXNV_OFF, 1 }, { "0", FXNV_OFF, 1 },
        { "off", FXNV_OFF, 1 }, { "OFF", FXNV_OFF, 1 }, { " Off\t", FXNV_OFF, 1 },
        { "flat", FXNV_FLAT, 1 }, { "FLAT", FXNV_FLAT, 1 }, { "\tflat ", FXNV_FLAT, 1 },
        { "1", FXNV_FLAT, 1 }, { "on", FXNV_FLAT, 1 }, { "On", FXNV_FLAT, 1 },
        { "ratio", FXNV_RATIO, 1 }, { "Ratio", FXNV_RATIO, 1 }, { "fold", FXNV_FOLD, 1 },
        { "nospec", FXNV_NOSPEC, 1 }, { "NOSPEC ", FXNV_NOSPEC, 1 },
        { "bogus", FXNV_OFF, 0 }, { "flatx", FXNV_OFF, 0 }, { "fla", FXNV_OFF, 0 },
        { "2", FXNV_OFF, 0 }, { "o n", FXNV_OFF, 0 }, { "no spec", FXNV_OFF, 0 },
        { "00", FXNV_OFF, 0 }, { "yes", FXNV_OFF, 0 },
    };
    int i, known, bad = 0;
    for (i = 0; i < (int) (sizeof(W) / sizeof(W[0])); i++) {
        known = -1;
        if (fxnv10_mode(W[i].e, &known) != W[i].mode || known != W[i].known) {
            bad++;
            fprintf(stderr, "    RETROGL_NV10=\"%s\": mode %d known %d\n", W[i].e ? W[i].e : "(unset)",
                    fxnv10_mode(W[i].e, &known), known);
        }
    }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(fxnv10_mode("fold", NULL), FXNV_FOLD);          /* known may be NULL */
    CHECK(strcmp(fxnv10_mode_name(FXNV_FLAT), "flat") == 0 && strcmp(fxnv10_mode_name(FXNV_RATIO), "ratio") == 0
          && strcmp(fxnv10_mode_name(FXNV_FOLD), "fold") == 0
          && strcmp(fxnv10_mode_name(FXNV_NOSPEC), "nospec") == 0
          && strcmp(fxnv10_mode_name(FXNV_OFF), "0") == 0 && strcmp(fxnv10_mode_name(99), "0") == 0,
          "each mode's name is its fxcaps.h marker value");
    CHECK(fxnv10_word("x", "x") && !fxnv10_word(NULL, "") && fxnv10_word(" ", ""), "the matcher");
    /* NEW installs the entry points for the 11 values that name a mode; OLD 0.1.105 reads no
     * RETROGL_NV10 at all, so for it every one of these 26 values installs nothing */
    known = 0;
    for (i = 0; i < (int) (sizeof(W) / sizeof(W[0])); i++) {
        CHECK_EQ_I(fxnv10_installs(fxnv10_mode(W[i].e, NULL)), W[i].mode != FXNV_OFF);
        known += fxnv10_installs(fxnv10_mode(W[i].e, NULL));
    }
    CHECK_EQ_I(known, 11);
    CHECK_EQ_I((int) (sizeof(W) / sizeof(W[0])), 26);
}

TEST(advertised_only_with_a_mode_in_scope_with_cube_maps_and_dot3)
{
    int mode, sc, cube, dot3, nadv = 0, ninst = 0, naive = 0;
    for (mode = FXNV_OFF; mode <= FXNV_NOSPEC; mode++)
        for (sc = 0; sc < 2; sc++)
            for (cube = 0; cube < 2; cube++)
                for (dot3 = 0; dot3 < 2; dot3++) {
                    int a = fxnv10_advertise(mode, sc, cube, dot3);
                    CHECK_EQ_I(a, mode != FXNV_OFF && sc && cube && dot3);
                    CHECK(!a || fxnv10_installs(mode), "advertised implies installed");
                    nadv += a;
                    ninst += fxnv10_installs(mode);
                    naive += mode != FXNV_OFF;       /* the buggy rule: the switch alone */
                }
    CHECK_EQ_I(nadv, 4);                 /* the four modes, each in scope with both */
    CHECK_EQ_I(ninst, 32);               /* a mode installs the entry points, in scope or not */
    /* OLD 0.1.105 advertises it in none of the 80 cases (no such extension); a rule that read
     * only the switch would advertise it in 32 - out of scope, and on a board with no DOT3 or
     * no cube maps, where DOOM 3 would then take its NV10 path and draw nothing right */
    CHECK_EQ_I(naive, 32);
    CHECK(nadv != naive && nadv > 0, "scope, cube maps and DOT3 all gate it");
    CHECK_EQ_I(fxnv10_installs(FXNV_OFF), 0);
    CHECK_EQ_I(fxnv10_advertise(FXNV_FLAT, 1, 1, 0), 0);    /* the Voodoo 3: no DOT3 */
}

TEST(s1_every_draw_under_combiners_takes_the_defined_fallback)
{
    /* fx_check_IsInHardware's FX_FALLBACK_* bits, fxdrv.h's values (the header takes the
     * render-mode bit as a parameter: fxtris.c passes FX_FALLBACK_RENDER_MODE) */
    const unsigned int RENDER = 0x0010u, DRAWBUF = 0x0002u, BLEND = 0x0200u, STENCIL = 0x0008u;
    int r, g, b, k;
    for (r = 0; r < 2; r++)
        for (g = 0; g < 2; g++)
            for (b = 0; b < 2; b++) {
                int want = (r || g || b) ? FXNV_S1_DROP : FXNV_S1_ZERO;
                CHECK_EQ_I(fxnv_s1_fallback(r, g, b), want);
                CHECK_EQ_I(fxnv_s1_convert(0u, RENDER, r, g, b), 0);
                CHECK_EQ_I(fxnv_s1_convert(RENDER, RENDER, r, g, b), 0);
                CHECK_EQ_I(fxnv_s1_convert(RENDER | DRAWBUF, RENDER, r, g, b), 0);
                CHECK_EQ_I(fxnv_s1_convert(DRAWBUF, RENDER, r, g, b), want);
                CHECK_EQ_I(fxnv_s1_convert(DRAWBUF | BLEND, RENDER, r, g, b), want);
                CHECK_EQ_I(fxnv_s1_convert(STENCIL, RENDER, r, g, b), want);
                /* the buggy value: a software fallback taken under combiners (swrast has
                 * none - it would draw the texture environment) is what 0 here means */
                CHECK(fxnv_s1_convert(BLEND, RENDER, r, g, b) != 0, "a fallback bit is never kept");
            }
    CHECK(FXNV_S1_ZERO != FXNV_S1_DROP && FXNV_S1_ZERO != 0 && FXNV_S1_DROP != 0, "distinct, non-zero");
    /* DOOM 3's passes by their colour masks (the design's section 2): the alpha passes are
     * drawn with source alpha 0, the colour passes add nothing; and under each alpha pass's
     * own blend, source alpha 0 leaves destination alpha 0 for any destination alpha */
    {
        static const struct { const char *p; int rgb; int sf, df; } PS[] = {
            /* blend factors on alpha: 0 ZERO, 1 ONE, 2 DST_ALPHA, 3 SRC_ALPHA, -1 blend off */
            { "A", 0, -1, -1 }, { "P1", 0, 1, 0 }, { "P2", 0, 2, 0 }, { "P4", 0, 2, 3 },
            { "P3", 1, 2, 1 }, { "P5", 1, 2, 1 } };
        for (k = 0; k < 6; k++) {
            int f = fxnv_s1_fallback(PS[k].rgb, PS[k].rgb, PS[k].rgb);
            CHECK_EQ_I(f, PS[k].rgb ? FXNV_S1_DROP : FXNV_S1_ZERO);
            if (f == FXNV_S1_ZERO) {
                float dst;
                for (dst = 0.0f; dst <= 1.0f; dst += 0.25f) {
                    const float src = 0.0f;
                    float fac[4], out;
                    fac[0] = 0.0f; fac[1] = 1.0f; fac[2] = dst; fac[3] = src;
                    out = PS[k].sf < 0 ? src : src * fac[PS[k].sf] + dst * fac[PS[k].df];
                    CHECK(out == 0.0f, "source alpha 0 leaves destination alpha 0");
                    /* the buggy value: drawn with source alpha 1 the pass would leave
                     * light where S1 must leave none (except where dst is 0) */
                    if (PS[k].sf >= 0 && dst > 0.0f) {
                        float fac1[4] = { 0.0f, 1.0f, dst, 1.0f };
                        float o1 = 1.0f * fac1[PS[k].sf] + dst * fac1[PS[k].df];
                        CHECK(o1 > 0.0f, "source alpha 1 would leave light");
                    }
                }
            }
        }
        (void) PASS;
    }
}

TEST(exe_name_is_the_file_after_the_last_separator)
{
    static const struct { const char *p, *n; } X[] = {
        { "C:\\Games\\Doom3\\doom3.exe", "doom3.exe" }, { "Z:/w/nv10_probe.exe", "nv10_probe.exe" },
        { "Z:\\w/mixed\\Doom3.EXE", "Doom3.EXE" }, { "doom3.exe", "doom3.exe" },
        { "C:doom3.exe", "doom3.exe" }, { "C:\\dir\\", "" }, { "", "" },
    };
    int i;
    for (i = 0; i < (int) (sizeof(X) / sizeof(X[0])); i++)
        CHECK(strcmp(fxnv10_exe_name(X[i].p), X[i].n) == 0, X[i].p);
    CHECK(strcmp(fxnv10_exe_name(NULL), "") == 0, "NULL -> \"\"");
    /* the buggy value: a name split at '\\' only keeps the forward-slash path whole */
    {
        const char *p = "Z:/w/nv10_probe.exe", *q, *b = p;
        for (q = p; *q; q++)
            if (*q == '\\')
                b = q + 1;
        CHECK(strcmp(b, "nv10_probe.exe") != 0, "a backslash-only split would log the path");
    }
}

#ifdef HAVE_NVREF
/* fork bfda3c6's NUM_GENERAL_COMBINERS_NV rounding, as reviewed: the buggy value the
 * cross-check must still tell from the reference */
static int round_reviewed(float v)
{
    volatile float t;
    if ((fbits(v) & 0x7F800000u) == 0x7F800000u)
        return -1;
    if (v <= -1000.0f || v >= 1000.0f)
        return -1;
    t = (v >= 0.0f ? v : -v) + 0.5f;
    return v >= 0.0f ? (int) t : -(int) t;
}

/* how many of the initial state's entries differ between fxnv10.h and nvref.h: the clamp,
 * the count, 8 constant components, 16 general inputs, 4 output sets, 7 final inputs, and
 * the enable (nvref.h has none: the spec starts it off) */
static int init_diffs(const struct fxnv_state *s, const nvr_state *r)
{
    int st, po, k, d = 0;
    d += s->enabled != 0u;
    d += (int) s->colorSumClamp != r->color_sum_clamp;
    d += s->numGeneral != r->num_general;
    for (k = 0; k < 4; k++) {
        d += s->c0[k] != r->ccc[0][k];
        d += s->c1[k] != r->ccc[1][k];
    }
    for (st = 0; st < 2; st++)
        for (po = 0; po < 2; po++) {
            const struct fxnv_portion *p = &s->stage[st][po];
            const nvr_output_t *o = &r->out[st][po];
            for (k = 0; k < 4; k++) {
                const nvr_input_t *i = &r->in[st][po][k];
                d += p->in[k].input != i->input || p->in[k].mapping != i->mapping
                     || p->in[k].usage != i->usage;
            }
            d += p->ab != o->ab || p->cd != o->cd || p->sum != o->sum || p->scale != o->scale
                 || p->bias != o->bias || (int) p->abDot != o->ab_dot
                 || (int) p->cdDot != o->cd_dot || (int) p->muxSum != o->mux;
        }
    for (k = 0; k < 7; k++)
        d += s->fin[k].input != r->fin[k].input || s->fin[k].mapping != r->fin[k].mapping
             || s->fin[k].usage != r->fin[k].usage;
    return d;
}

/* a call naming TEXTURE2 or TEXTURE3: the two units the Voodoo 4/5 lacks */
static int names_tex23(const unsigned int *a, int n)
{
    int i;
    for (i = 0; i < n; i++)
        if (a[i] == G_TEXTURE2 || a[i] == G_TEXTURE2 + 1u)
            return 1;
    return 0;
}

/* NUM_GENERAL_COMBINERS_NV given as the float v: 1 when fxnv10.h's error and count are
 * nvref.h's; *old_ok says the same for the reviewed rounding */
static int num_agrees(float v, int *old_ok)
{
    struct fxnv_state t;
    nvr_state rr;
    float fv[4] = { 0.0f, 0.0f, 0.0f, 0.0f };
    unsigned int mine, ref, old;
    int ch, n;
    fv[0] = v;
    memset(&t, 0, sizeof(t));
    fxnv_init(&t);
    nvr_init(&rr);
    mine = fxnv_set_param(&t, A_NUM_GENERAL, fv, 0, 1, &ch);
    ref = nvr_parameterfv(&rr, NVR_NUM_GENERAL_COMBINERS, fv);
    n = round_reviewed(v);
    old = (n < 1 || n > FXNV_MAX_GENERAL) ? (unsigned int) E_VALUE : (unsigned int) E_NONE;
    *old_ok = old == ref && (ref != E_NONE || n == rr.num_general);
    return mine == ref && t.numGeneral == rr.num_general;
}
#endif

/* S0b's reference (tests/native/nvref.h) was written from the spec apart from fxnv10.h: the
 * two must agree on every validation rule, the initial state and the parameter conversions -
 * except where fxnv10.h deviates by design (2 texture units; a NaN constant stored as 0, so
 * that two states compare by bytes), which is counted and checked here too */
TEST(fxnv10_h_agrees_with_s0bs_reference)
{
#ifndef HAVE_NVREF
    printf("    NOT RUN: tests/native/nvref.h (S0b's reference) is not beside this file -"
           " fxnv10.h was NOT cross-checked against it\n");
#else
#define NE(x) ((int) (sizeof(x) / sizeof((x)[0])))
    static const unsigned int STG[] = { A_COMBINER0 - 1u, A_COMBINER0, A_COMBINER1, A_COMBINER2,
                                        A_COMBINER7 };
    static const unsigned int POR[] = { G_RGB, G_ALPHA, G_BLUE, G_RGBA, 0u };
    static const unsigned int VAR[] = { A_REGISTER_COMBINERS, A_VARIABLE_A, A_VARIABLE_B,
                                        A_VARIABLE_C, A_VARIABLE_D, A_VARIABLE_E, A_VARIABLE_F,
                                        A_VARIABLE_G, A_CONSTANT_COLOR0 };
    static const unsigned int REG[] = { G_ZERO, A_CONSTANT_COLOR0, A_CONSTANT_COLOR1, G_FOG,
                                        A_PRIMARY_COLOR, A_SECONDARY_COLOR, A_SPARE0, A_SPARE1,
                                        G_TEXTURE0, G_TEXTURE1, G_TEXTURE2, G_TEXTURE2 + 1u,
                                        G_TEXTURE2 + 2u, A_DISCARD, A_E_TIMES_F,
                                        A_SPARE0_PLUS_SECONDARY, 0x1234u, G_RGB };
    static const unsigned int MAP[] = { A_UNSIGNED_IDENTITY - 1u, A_UNSIGNED_IDENTITY,
                                        A_UNSIGNED_INVERT, A_EXPAND_NORMAL, A_EXPAND_NEGATE,
                                        A_HALF_BIAS_NORMAL, A_HALF_BIAS_NEGATE, A_SIGNED_IDENTITY,
                                        A_SIGNED_NEGATE, A_SCALE_BY_TWO, A_BIAS_BY_NEG_HALF };
    static const unsigned int USE[] = { G_RGB, G_ALPHA, G_BLUE, G_RGBA, 0u, 0x1909u };
    static const unsigned int OREG[] = { A_DISCARD, A_PRIMARY_COLOR, A_SECONDARY_COLOR, A_SPARE0,
                                         A_SPARE1, G_TEXTURE0, G_TEXTURE2 + 1u, G_TEXTURE2 + 2u,
                                         G_ZERO, A_CONSTANT_COLOR0, G_FOG, A_E_TIMES_F,
                                         A_SPARE0_PLUS_SECONDARY };
    static const unsigned int SCL[] = { G_NONE, A_SCALE_BY_TWO, A_SCALE_BY_FOUR,
                                        A_SCALE_BY_ONE_HALF, A_BIAS_BY_NEG_HALF, 0x1234u };
    static const unsigned int BIA[] = { G_NONE, A_BIAS_BY_NEG_HALF, A_SCALE_BY_TWO };
    struct fxnv_state s, s0;
    nvr_state r;
    int a, b, d, e, f, g, h, i, j, nu, ch, k, u;
    long calls[2] = { 0, 0 }, diff[2] = { 0, 0 }, odd = 0;
    memset(&s, 0, sizeof(s));
    fxnv_init(&s);
    s0 = s;
    nvr_init(&r);
    /* the initial state, entry by entry; the reviewed init (bfda3c6: the clamp 0) differs in
     * exactly that one entry - the buggy value */
    CHECK_EQ_I(init_diffs(&s, &r), 0);
    s.colorSumClamp = 0u;
    CHECK_EQ_I(init_diffs(&s, &r), 1);
    s = s0;
    /* every setter's validation: with 4 texture units (nvref.h's TEXTURE0..3) they must agree
     * on every call; with the Voodoo's 2 the only differences may be calls that name TEXTURE2
     * or TEXTURE3 and that fxnv10.h refuses as INVALID_ENUM */
    for (nu = 0; nu < 2; nu++) {
        const int units = nu ? 2 : 4;
        for (a = 0; a < NE(STG); a++)
            for (b = 0; b < NE(POR); b++)
                for (d = 0; d < NE(VAR); d++)
                    for (e = 0; e < NE(REG); e++)
                        for (f = 0; f < NE(MAP); f++)
                            for (g = 0; g < NE(USE); g++) {
                                const unsigned int x[6] = { STG[a], POR[b], VAR[d], REG[e],
                                                            MAP[f], USE[g] };
                                unsigned int mine = fxnv_set_input(&s, units, x[0], x[1], x[2],
                                                                   x[3], x[4], x[5], 0, &ch);
                                unsigned int ref = nvr_check_input(x[0], x[1], x[2], x[3], x[4],
                                                                   x[5]);
                                calls[nu]++;
                                if (mine != ref) {
                                    diff[nu]++;
                                    odd += !nu || mine != E_ENUM || !names_tex23(x, 6);
                                }
                            }
        for (d = 0; d < NE(VAR); d++)
            for (e = 0; e < NE(REG); e++)
                for (f = 0; f < NE(MAP); f++)
                    for (g = 0; g < NE(USE); g++) {
                        const unsigned int x[4] = { VAR[d], REG[e], MAP[f], USE[g] };
                        unsigned int mine = fxnv_set_final(&s, units, x[0], x[1], x[2], x[3], 0,
                                                           &ch);
                        unsigned int ref = nvr_check_final(x[0], x[1], x[2], x[3]);
                        calls[nu]++;
                        if (mine != ref) {
                            diff[nu]++;
                            odd += !nu || mine != E_ENUM || !names_tex23(x, 4);
                        }
                    }
        for (a = 0; a < NE(STG); a++)
            for (b = 0; b < NE(POR); b++)
                for (d = 0; d < NE(OREG); d++)
                    for (e = 0; e < NE(OREG); e++)
                        for (f = 0; f < NE(OREG); f++)
                            for (g = 0; g < NE(SCL); g++)
                                for (h = 0; h < NE(BIA); h++)
                                    for (i = 0; i < 8; i++) {
                                        const unsigned int x[7] = { STG[a], POR[b], OREG[d],
                                                                    OREG[e], OREG[f], SCL[g],
                                                                    BIA[h] };
                                        unsigned int mine, ref;
                                        j = i & 1;
                                        mine = fxnv_set_output(&s, units, x[0], x[1], x[2], x[3],
                                                               x[4], x[5], x[6], j, (i >> 1) & 1,
                                                               i >> 2, 0, &ch);
                                        ref = nvr_check_output(x[0], x[1], x[2], x[3], x[4],
                                                               x[5], x[6], j, (i >> 1) & 1);
                                        calls[nu]++;
                                        if (mine != ref) {
                                            diff[nu]++;
                                            odd += !nu || mine != E_ENUM || !names_tex23(x, 7);
                                        }
                                    }
    }
    printf("    nvref.h: %ld validation calls with 4 units, %ld differ; %ld with 2 units, %ld "
           "differ (%ld not a refused TEXTURE2/3)\n", calls[0], diff[0], calls[1], diff[1], odd);
    CHECK_EQ_I(diff[0], 0);
    CHECK_EQ_I(odd, 0);
    CHECK(diff[1] > 0, "with 2 units TEXTURE2/3 are refused where nvref.h has 4");
    CHECK(fxnv_same(&s, &s0) && s.serial == s0.serial, "validation alone changed nothing");
    /* NUM_GENERAL_COMBINERS_NV as a float: 6001 floats about each half and each integer from
     * -2.5 to 3, and the specials; the reviewed rounding differs at exactly one of them,
     * 0x1.fffffep-2 - the buggy value */
    {
        static const float CEN[] = { -2.5f, -1.5f, -0.5f, 0.0f, 0.5f, 1.0f, 1.5f, 2.0f, 2.5f, 3.0f };
        static const float SPC[] = { NAN, INFINITY, -INFINITY, 999.9f, 1000.0f, -1000.0f, 1e30f,
                                     -1e30f, 1.0e-45f, 2.0f, 1.0f };
        long nf = 0, bad = 0, oldbad = 0;
        float oldat = 0.0f;
        int ok;
        for (k = 0; k < NE(CEN); k++) {
            float v = CEN[k];
            for (u = 0; u < 3000; u++)
                v = nextafterf(v, -INFINITY);
            for (u = 0; u <= 6000; u++, v = nextafterf(v, INFINITY)) {
                nf++;
                bad += !num_agrees(v, &ok);
                if (!ok) {
                    oldbad++;
                    oldat = v;
                }
            }
        }
        for (k = 0; k < NE(SPC); k++) {
            nf++;
            bad += !num_agrees(SPC[k], &ok);
            oldbad += !ok;
        }
        printf("    nvref.h: NUM_GENERAL_COMBINERS_NV, %ld floats: %ld differ (the reviewed "
               "rounding: %ld, at %a)\n", nf, bad, oldbad, (double) oldat);
        CHECK_EQ_I(bad, 0);
        CHECK_EQ_I(oldbad, 1);
        CHECK(oldat == nextafterf(0.5f, 0.0f), "the reviewed rounding fails at 0x1.fffffep-2");
    }
    /* COLOR_SUM_CLAMP_NV as a float and both counts as integers */
    {
        static const float CS[] = { 0.0f, -0.0f, 1.0f, 7.0f, -0.5f, 1.0e-40f, -1.0e-40f,
                                    INFINITY, -INFINITY, NAN };
        int bad = 0;
        for (k = 0; k < NE(CS) + 2 * 8; k++) {
            struct fxnv_state t;
            nvr_state rr;
            float fv[4] = { 0.0f, 0.0f, 0.0f, 0.0f };
            unsigned int mine, ref;
            memset(&t, 0, sizeof(t));
            fxnv_init(&t);
            nvr_init(&rr);
            if (k < NE(CS)) {
                fv[0] = CS[k];
                mine = fxnv_set_param(&t, A_COLOR_SUM_CLAMP, fv, 0, 1, &ch);
                ref = nvr_parameterfv(&rr, NVR_COLOR_SUM_CLAMP, fv);
            }
            else {
                const int iv = (k - NE(CS)) % 8 - 3;          /* -3 .. 4 */
                const int num = k - NE(CS) < 8;
                fv[0] = (float) iv;                          /* glCombinerParameteriNV */
                mine = fxnv_set_param(&t, num ? A_NUM_GENERAL : A_COLOR_SUM_CLAMP, fv, 0, 1, &ch);
                ref = nvr_parameteri(&rr, num ? NVR_NUM_GENERAL_COMBINERS : NVR_COLOR_SUM_CLAMP, iv);
            }
            bad += mine != ref || (int) t.colorSumClamp != rr.color_sum_clamp
                   || t.numGeneral != rr.num_general;
        }
        CHECK_EQ_I(bad, 0);
    }
    /* the constants: clamped to [0, 1] alike, by value (-0.0 is stored as +0.0 here); a NaN
     * component is 0 here and NaN there - the one difference, by design */
    {
        static const float CV[] = { -1.0f, -0.0f, 0.0f, 1.0e-40f, 0.25f, 0.99999994f, 1.0f,
                                    1.0000001f, 2.0f, INFINITY, -INFINITY, NAN };
        int bad = 0, nanz = 0, c1;
        for (c1 = 0; c1 < 2; c1++)
            for (k = 0; k < NE(CV); k++)
                for (u = 0; u < 4; u++) {
                    struct fxnv_state t;
                    nvr_state rr;
                    float fv[4] = { 0.5f, 0.5f, 0.5f, 0.5f };
                    const float *mine;
                    unsigned int e1, e2;
                    memset(&t, 0, sizeof(t));
                    fxnv_init(&t);
                    nvr_init(&rr);
                    fv[u] = CV[k];
                    e1 = fxnv_set_param(&t, c1 ? A_CONSTANT_COLOR1 : A_CONSTANT_COLOR0, fv, 1, 1, &ch);
                    e2 = nvr_parameterfv(&rr, c1 ? NVR_CONSTANT_COLOR1 : NVR_CONSTANT_COLOR0, fv);
                    mine = c1 ? t.c1 : t.c0;
                    if (e1 != e2)
                        bad++;
                    else if (rr.ccc[c1][u] != rr.ccc[c1][u])          /* NaN there */
                        nanz += fbits(mine[u]) == 0u;
                    else if (mine[u] != rr.ccc[c1][u] || mine[(u + 1) & 3] != rr.ccc[c1][(u + 1) & 3])
                        bad++;
                }
        CHECK_EQ_I(bad, 0);
        CHECK_EQ_I(nanz, 2 * 4);
    }
#undef NE
#endif
}

MUNIT_MAIN("ICD 0.1.107-nv10 S1: GL_NV_register_combiners' state, errors, queries, switch (fxnv10.h)", {
    RUN(header_under_test);
    RUN(the_initial_state_is_the_specs_table);
    RUN(num_general_two_is_accepted_three_rejected);
    RUN(every_spec_error_changes_nothing);
    RUN(the_edges_the_spec_allows_are_accepted);
    RUN(a_call_that_changes_nothing_returns_before_any_flush);
    RUN(constants_are_clamped_to_0_1);
    RUN(getters_round_trip);
    RUN(push_and_pop_restore_the_program);
    RUN(the_switch_reads_its_words);
    RUN(advertised_only_with_a_mode_in_scope_with_cube_maps_and_dot3);
    RUN(s1_every_draw_under_combiners_takes_the_defined_fallback);
    RUN(exe_name_is_the_file_after_the_last_separator);
    RUN(fxnv10_h_agrees_with_s0bs_reference);
})
