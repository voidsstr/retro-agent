/* test_nvref.c
 *
 * DOOM 3 NV10 design, step S0b (2026-12-22, clean-room lane): checks the
 * float reference evaluator tests/native/nvref.h against the
 * NV_register_combiners specification, version 1.7
 * (voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, section 7).
 * The expected numbers are worked by hand from the spec's tables and formulas;
 * none is computed with nvref.h's own functions. The GL tokens below are typed
 * from the spec's "New Tokens", so a wrong token in nvref.h fails a setter here.
 *
 * Every test also asserts the old or buggy value:
 *   - readings the spec's revision history corrected: the mux sense
 *     (2000-08-11), the initial B variable (2000-10-31), the fog register's
 *     alpha with fog off (2000-04-04), the fog-usage error and G's BLUE usage
 *     (2000-06-08), the deleted dot-and-sum error (2003-09-30);
 *   - slips an implementation makes: bias after scale, a missing clamp, a dot
 *     product not replicated or written to alpha too, a portion that writes
 *     before the other portion reads, csc ignored, undefined read as zero;
 *   - and the four the adversarial review of 2026-12-22 found untested (its
 *     mutants R3, R11, R12, R20): ALPHA usage on the RGB portion read as RGB,
 *     ab == sum accepted, ngc truncated from a float (with NaN or 1e30 cast to
 *     int, undefined in C), UNSIGNED_INVERT without its clamp at 1.
 * There is no 0.1.105 value: 0.1.105's ICD has no NV_register_combiners.
 *
 * The passes at the end are the fixture
 * voodoo-cleanroom/tools/fixtures/nv10_retail_calls.json (step S0a) written as
 * C; tests/python/test_nvxref.py checks this transcription against the fixture.
 * P4 must give the specular F of design section 3.3 at every angle the design
 * tabulates. Nothing here runs on silicon.
 */
#include "munit.h"
#include "nvref.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

/* tokens as the spec lists them */
#define GL_NUM_GENERAL_COMBINERS_NV      0x854Eu
#define GL_COLOR_SUM_CLAMP_NV            0x854Fu
#define GL_CONSTANT_COLOR0_NV            0x852Au
#define GL_CONSTANT_COLOR1_NV            0x852Bu
#define GL_COMBINER0_NV                  0x8550u
#define GL_COMBINER1_NV                  0x8551u
#define GL_COMBINER2_NV                  0x8552u
#define GL_VARIABLE_A_NV                 0x8523u
#define GL_VARIABLE_B_NV                 0x8524u
#define GL_VARIABLE_C_NV                 0x8525u
#define GL_VARIABLE_D_NV                 0x8526u
#define GL_VARIABLE_E_NV                 0x8527u
#define GL_VARIABLE_F_NV                 0x8528u
#define GL_VARIABLE_G_NV                 0x8529u
#define GL_PRIMARY_COLOR_NV              0x852Cu
#define GL_SECONDARY_COLOR_NV            0x852Du
#define GL_SPARE0_NV                     0x852Eu
#define GL_SPARE1_NV                     0x852Fu
#define GL_DISCARD_NV                    0x8530u
#define GL_E_TIMES_F_NV                  0x8531u
#define GL_SPARE0_PLUS_SECONDARY_COLOR_NV 0x8532u
#define GL_UNSIGNED_IDENTITY_NV          0x8536u
#define GL_UNSIGNED_INVERT_NV            0x8537u
#define GL_EXPAND_NORMAL_NV              0x8538u
#define GL_EXPAND_NEGATE_NV              0x8539u
#define GL_HALF_BIAS_NORMAL_NV           0x853Au
#define GL_HALF_BIAS_NEGATE_NV           0x853Bu
#define GL_SIGNED_IDENTITY_NV            0x853Cu
#define GL_SIGNED_NEGATE_NV              0x853Du
#define GL_SCALE_BY_TWO_NV               0x853Eu
#define GL_SCALE_BY_FOUR_NV              0x853Fu
#define GL_SCALE_BY_ONE_HALF_NV          0x8540u
#define GL_BIAS_BY_NEGATIVE_ONE_HALF_NV  0x8541u
#define GL_TEXTURE0_ARB                  0x84C0u
#define GL_TEXTURE1_ARB                  0x84C1u
#define GL_FOG                           0x0B60u
#define GL_ZERO                          0x0000u
#define GL_NONE                          0x0000u
#define GL_RGB                           0x1907u
#define GL_ALPHA                         0x1906u
#define GL_BLUE                          0x1905u
#define GL_RGBA                          0x1908u
#define GL_LUMINANCE                     0x1909u
#define GL_LUMINANCE_ALPHA               0x190Au
#define GL_INTENSITY                     0x8049u
#define GL_TRUE                          1u
#define GL_FALSE                         0u
#define GL_INVALID_ENUM                  0x0500u
#define GL_INVALID_VALUE                 0x0501u
#define GL_INVALID_OPERATION             0x0502u

#define UI   GL_UNSIGNED_IDENTITY_NV
#define UINV GL_UNSIGNED_INVERT_NV
#define EXPN GL_EXPAND_NORMAL_NV
#define SI   GL_SIGNED_IDENTITY_NV
#define C0   GL_COMBINER0_NV
#define C1   GL_COMBINER1_NV

#define TOL 1e-6f

#define CHECK_NEAR(a, b, tol) do {                                          \
    float _a = (a), _b = (b);                                               \
    if (!(fabsf(_a - _b) <= (tol))) {                                       \
        munit_fails++;                                                      \
        fprintf(stderr, "    FAIL %s:%d: %s (%.6f) != %s (%.6f)\n",         \
                __FILE__, __LINE__, #a, (double) _a, #b, (double) _b);      \
    }                                                                       \
} while (0)

#define CHECK_NAN(a) CHECK(nvr_isnan(a), #a " should be undefined (NaN)")

static int near3(const float *v, float x, float y, float z)
{
   return fabsf(v[0] - x) <= TOL && fabsf(v[1] - y) <= TOL && fabsf(v[2] - z) <= TOL;
}

static void set_ccc(nvr_state *s, unsigned which, float r, float g, float b, float a)
{
   float v[4];
   v[0] = r; v[1] = g; v[2] = b; v[3] = a;
   CHECK_EQ_U(nvr_parameterfv(s, which, v), NVR_NO_ERROR);
}

static void set_in(nvr_state *s, unsigned st, unsigned po, unsigned var, unsigned reg,
                   unsigned map, unsigned use)
{
   CHECK_EQ_U(nvr_combiner_input(s, st, po, var, reg, map, use), NVR_NO_ERROR);
}

static void set_out(nvr_state *s, unsigned st, unsigned po, unsigned ab, unsigned cd,
                    unsigned sum, unsigned scale, unsigned bias, int abd, int cdd, int mux)
{
   CHECK_EQ_U(nvr_combiner_output(s, st, po, ab, cd, sum, scale, bias, abd, cdd, mux),
              NVR_NO_ERROR);
}

static void set_fin(nvr_state *s, unsigned var, unsigned reg, unsigned map, unsigned use)
{
   CHECK_EQ_U(nvr_final_input(s, var, reg, map, use), NVR_NO_ERROR);
}

/* a stage that writes nothing */
static void quiet(nvr_state *s, unsigned st)
{
   set_out(s, st, GL_RGB, GL_DISCARD_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE,
           0, 0, 0);
   set_out(s, st, GL_ALPHA, GL_DISCARD_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE,
           0, 0, 0);
}

/* stage st, portion po: AB = <reg> (SIGNED_IDENTITY) x 1, written to dst */
static void ab_is(nvr_state *s, unsigned st, unsigned po, unsigned reg, unsigned map,
                  unsigned dst, unsigned scale, unsigned bias)
{
   unsigned use = po == GL_RGB ? GL_RGB : GL_ALPHA;
   set_in(s, st, po, GL_VARIABLE_A_NV, reg, map, use);
   set_in(s, st, po, GL_VARIABLE_B_NV, GL_ZERO, UINV, use);
   set_out(s, st, po, dst, GL_DISCARD_NV, GL_DISCARD_NV, scale, bias, 0, 0, 0);
}

static nvr_frag frag_plain(void)
{
   nvr_frag f;
   memset(&f, 0, sizeof f);
   f.primary[0] = 0.2f; f.primary[1] = 0.4f; f.primary[2] = 0.6f; f.primary[3] = 0.8f;
   f.secondary[0] = 0.1f; f.secondary[1] = 0.1f; f.secondary[2] = 0.1f;
   return f;
}

/* ---------------------------------------------------------------- mappings */

TEST(t_mappings_table4)
{
   static const unsigned map[8] = {
      GL_UNSIGNED_IDENTITY_NV, GL_UNSIGNED_INVERT_NV, GL_EXPAND_NORMAL_NV,
      GL_EXPAND_NEGATE_NV, GL_HALF_BIAS_NORMAL_NV, GL_HALF_BIAS_NEGATE_NV,
      GL_SIGNED_IDENTITY_NV, GL_SIGNED_NEGATE_NV };
   /* 1.5: a value above 1 reaches a mapping only as the final combiner's
    * SPARE0_PLUS_SECONDARY_COLOR with csc off (t_final_pseudo_registers) */
   static const float e[5] = { -1.0f, 0.0f, 0.5f, 1.0f, 1.5f };
   /* table .4 at -1, 0, 1/2, 1, 1.5: only UNSIGNED_INVERT clamps at 1 */
   static const float want[8][5] = {
      {  0.0f,  0.0f,  0.5f,  1.0f,  1.5f },     /* max(0, e) */
      {  1.0f,  1.0f,  0.5f,  0.0f,  0.0f },     /* 1 - min(max(e, 0), 1) */
      { -1.0f, -1.0f,  0.0f,  1.0f,  2.0f },     /* 2 max(0, e) - 1 */
      {  1.0f,  1.0f,  0.0f, -1.0f, -2.0f },     /* -2 max(0, e) + 1 */
      { -0.5f, -0.5f,  0.0f,  0.5f,  1.0f },     /* max(0, e) - 1/2 */
      {  0.5f,  0.5f,  0.0f, -0.5f, -1.0f },     /* -max(0, e) + 1/2 */
      { -1.0f,  0.0f,  0.5f,  1.0f,  1.5f },     /* e */
      {  1.0f,  0.0f, -0.5f, -1.0f, -1.5f } };   /* -e */
   /* old value at e = -1: the unsigned names read with no clamp at zero
    * (identity -1, 1-e 2, 2e-1 -3, ...); the signed ones clamped like the
    * unsigned (identity 0, negate 0) */
   static const float old_m1[8] = { -1.0f, 2.0f, -3.0f, 3.0f, -1.5f, 1.5f, 0.0f, 0.0f };
   int m, i;
   for (m = 0; m < 8; m++) {
      for (i = 0; i < 5; i++)
         CHECK_NEAR(nvr_map(map[m], e[i]), want[m][i], TOL);
      CHECK(fabsf(nvr_map(map[m], -1.0f) - old_m1[m]) > 0.25f, "old mapping value at -1");
   }
   /* old value at e = 1.5: UNSIGNED_INVERT as 1 - max(0, e), no clamp at 1 */
   CHECK(fabsf(nvr_map(GL_UNSIGNED_INVERT_NV, 1.5f) - (-0.5f)) > 0.25f,
         "old: UNSIGNED_INVERT without its clamp at 1 gives -0.5");
   CHECK_NAN(nvr_map(GL_RGB, 0.5f));           /* not a mapping */
   CHECK_NAN(nvr_map(GL_UNSIGNED_INVERT_NV, NAN));
   CHECK_NAN(nvr_map(GL_UNSIGNED_IDENTITY_NV, NAN));

   /* through a stage: SPARE1 = UI(stage-written -1) must be 0, not -1 */
   {
      nvr_state s;
      nvr_frag f = frag_plain();
      float r[NVR_NREG][4];
      nvr_init(&s);
      CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 2), NVR_NO_ERROR);
      set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.0f, 0.5f, 1.0f, 0.0f);
      quiet(&s, C0);
      quiet(&s, C1);
      ab_is(&s, C0, GL_RGB, GL_CONSTANT_COLOR0_NV, EXPN, GL_SPARE0_NV, GL_NONE, GL_NONE);
      ab_is(&s, C1, GL_RGB, GL_SPARE0_NV, UI, GL_SPARE1_NV, GL_NONE, GL_NONE);
      nvr_regs_init(&s, &f, r);
      nvr_general(&s, 0, r);
      CHECK(near3(r[NVR_R_SPARE0], -1.0f, 0.0f, 1.0f), "stage 0 writes 2c-1");
      nvr_general(&s, 1, r);
      CHECK(near3(r[NVR_R_SPARE1], 0.0f, 0.0f, 1.0f), "UI of -1 is 0");
      CHECK(!near3(r[NVR_R_SPARE1], -1.0f, 0.0f, 1.0f), "old: unclamped identity");
   }
}

/* ---------------------------------------------------- general stage output */

TEST(t_scale_bias_order_and_clamp)
{
   static const struct { float c; unsigned map, scale, bias; float want, old; } k[] = {
      /* (x + bias) x scale; old = x x scale + bias, or no clamp */
      { 0.75f, SI,   GL_SCALE_BY_TWO_NV, GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, 0.5f, 1.0f },
      { 0.9f,  SI,   GL_SCALE_BY_TWO_NV, GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, 0.8f, 1.0f },
      { 0.25f, SI,   GL_SCALE_BY_TWO_NV, GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, -0.5f, 0.0f },
      { 0.25f, SI,   GL_NONE,            GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, -0.25f, 0.25f },
      { 0.75f, SI,   GL_SCALE_BY_ONE_HALF_NV, GL_NONE,                    0.375f, 0.75f },
      { 1.0f,  SI,   GL_SCALE_BY_FOUR_NV, GL_NONE,                        1.0f, 4.0f },
      { 0.0f,  EXPN, GL_SCALE_BY_FOUR_NV, GL_NONE,                        -1.0f, -4.0f },
      { 0.0f,  EXPN, GL_SCALE_BY_TWO_NV, GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, -1.0f, -3.0f },
   };
   unsigned i;
   for (i = 0; i < sizeof k / sizeof k[0]; i++) {
      nvr_state s;
      nvr_frag f = frag_plain();
      float r[NVR_NREG][4];
      nvr_init(&s);
      set_ccc(&s, GL_CONSTANT_COLOR0_NV, k[i].c, k[i].c, k[i].c, k[i].c);
      ab_is(&s, C0, GL_RGB, GL_CONSTANT_COLOR0_NV, k[i].map, GL_SPARE1_NV, k[i].scale,
            k[i].bias);
      set_in(&s, C0, GL_ALPHA, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, k[i].map, GL_ALPHA);
      set_in(&s, C0, GL_ALPHA, GL_VARIABLE_B_NV, GL_ZERO, UINV, GL_ALPHA);
      set_out(&s, C0, GL_ALPHA, GL_SPARE1_NV, GL_DISCARD_NV, GL_DISCARD_NV, k[i].scale,
              k[i].bias, 0, 0, 0);
      nvr_regs_init(&s, &f, r);
      nvr_general(&s, 0, r);
      CHECK_NEAR(r[NVR_R_SPARE1][0], k[i].want, TOL);
      CHECK_NEAR(r[NVR_R_SPARE1][2], k[i].want, TOL);
      CHECK_NEAR(r[NVR_R_SPARE1][3], k[i].want, TOL);      /* the alpha portion too */
      CHECK(fabsf(r[NVR_R_SPARE1][0] - k[i].old) > 0.1f, "old value differs");
   }
   /* x2 with the bias is legal; 1/2 and x4 with it are not */
   {
      nvr_state s;
      nvr_init(&s);
      CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_SPARE1_NV, GL_DISCARD_NV,
                                     GL_DISCARD_NV, GL_SCALE_BY_ONE_HALF_NV,
                                     GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, 0, 0, 0),
                 GL_INVALID_OPERATION);
      CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_SPARE1_NV, GL_DISCARD_NV,
                                     GL_DISCARD_NV, GL_SCALE_BY_FOUR_NV,
                                     GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, 0, 0, 0),
                 GL_INVALID_OPERATION);
   }
}

TEST(t_dot_products)
{
   nvr_state s;
   nvr_frag f = frag_plain();
   float r[NVR_NREG][4];
   /* A = (1, 0, 1/2), B = (1/2, 1, -1/2): products (1/2, 0, -1/4), dot 1/4 */
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 1.0f, 0.5f, 0.75f, 0.0f);
   set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.75f, 1.0f, 0.25f, 0.0f);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, EXPN, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_B_NV, GL_CONSTANT_COLOR1_NV, EXPN, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_C_NV, GL_CONSTANT_COLOR0_NV, EXPN, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_D_NV, GL_CONSTANT_COLOR1_NV, EXPN, GL_RGB);
   set_out(&s, C0, GL_RGB, GL_SPARE1_NV, GL_SPARE0_NV, GL_DISCARD_NV, GL_NONE, GL_NONE,
           1, 0, 0);
   set_out(&s, C0, GL_ALPHA, GL_DISCARD_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE,
           0, 0, 0);
   nvr_regs_init(&s, &f, r);
   nvr_general(&s, 0, r);
   CHECK(near3(r[NVR_R_SPARE1], 0.25f, 0.25f, 0.25f), "AB dot replicated to r, g, b");
   CHECK(!near3(r[NVR_R_SPARE1], 0.5f, 0.0f, -0.25f), "old: the component products");
   CHECK(near3(r[NVR_R_SPARE0], 0.5f, 0.0f, -0.25f), "CD without a dot: products");
   CHECK_NAN(r[NVR_R_SPARE1][3]);   /* old (DOT3_RGBA reading): 0.25 in alpha too */

   /* CD as a dot, with P4's x2 / -1/2: (1/4 - 1/2) x 2 = -1/2 */
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 1.0f, 0.5f, 0.75f, 0.0f);
   set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.75f, 1.0f, 0.25f, 0.0f);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_C_NV, GL_CONSTANT_COLOR0_NV, EXPN, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_D_NV, GL_CONSTANT_COLOR1_NV, EXPN, GL_RGB);
   set_out(&s, C0, GL_RGB, GL_DISCARD_NV, GL_SPARE1_NV, GL_DISCARD_NV, GL_SCALE_BY_TWO_NV,
           GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, 0, 1, 0);
   nvr_regs_init(&s, &f, r);
   nvr_general(&s, 0, r);
   CHECK(near3(r[NVR_R_SPARE1], -0.5f, -0.5f, -0.5f), "CD dot, x2, -1/2");
   CHECK(!near3(r[NVR_R_SPARE1], 0.0f, 0.0f, 0.0f), "old: x2 then -1/2 gives 0");

   /* a dot of 3 is clamped to 1 */
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 1.0f, 1.0f, 1.0f, 1.0f);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, EXPN, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_B_NV, GL_CONSTANT_COLOR0_NV, EXPN, GL_RGB);
   set_out(&s, C0, GL_RGB, GL_SPARE1_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE,
           1, 0, 0);
   nvr_regs_init(&s, &f, r);
   nvr_general(&s, 0, r);
   CHECK(near3(r[NVR_R_SPARE1], 1.0f, 1.0f, 1.0f), "dot 3 clamped to 1");
   CHECK(!near3(r[NVR_R_SPARE1], 3.0f, 3.0f, 3.0f), "old: unclamped 3");

   /* no dot on the alpha portion */
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_ALPHA, GL_SPARE1_NV, GL_DISCARD_NV,
                                  GL_DISCARD_NV, GL_NONE, GL_NONE, 1, 0, 0),
              GL_INVALID_VALUE);
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_ALPHA, GL_SPARE1_NV, GL_DISCARD_NV,
                                  GL_DISCARD_NV, GL_NONE, GL_NONE, 0, 1, 0),
              GL_INVALID_VALUE);
}

/* [I] a sum next to a dot: the dot output is what is summed (2003-09-30) */
TEST(t_dot_then_sum_interpretation)
{
   nvr_state s;
   nvr_frag f = frag_plain();
   float r[NVR_NREG][4];
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 1.0f, 0.5f, 0.75f, 0.0f);
   set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.75f, 1.0f, 0.25f, 0.0f);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, EXPN, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_B_NV, GL_CONSTANT_COLOR1_NV, EXPN, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_C_NV, GL_PRIMARY_COLOR_NV, SI, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_D_NV, GL_ZERO, UINV, GL_RGB);
   /* legal since 1.6 (old: INVALID_OPERATION) */
   set_out(&s, C0, GL_RGB, GL_DISCARD_NV, GL_DISCARD_NV, GL_SPARE0_NV, GL_NONE, GL_NONE,
           1, 0, 0);
   nvr_regs_init(&s, &f, r);
   nvr_general(&s, 0, r);
   /* dot 1/4 + primary (0.2, 0.4, 0.6) */
   CHECK(near3(r[NVR_R_SPARE0], 0.45f, 0.65f, 0.85f), "sum of the dot and CD");
   /* old (the formula text gcc5 = gcc1 + gcc3): (1/2, 0, -1/4) + primary */
   CHECK(!near3(r[NVR_R_SPARE0], 0.7f, 0.4f, 0.35f), "old: component products summed");
}

TEST(t_mux_sense_and_incoming_spare0)
{
   static const struct { float sel; int cd; } k[] = {
      { 0.25f, 0 }, { 0.49f, 0 }, { 0.5f, 1 }, { 0.75f, 1 } };
   unsigned i;
   for (i = 0; i < sizeof k / sizeof k[0]; i++) {
      nvr_state s;
      nvr_frag f = frag_plain();
      float r[NVR_NREG][4];
      const float *want, *old;
      nvr_init(&s);
      CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 2), NVR_NO_ERROR);
      set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.0f, 0.0f, 0.0f, k[i].sel);
      set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.1f, 0.2f, 0.3f, 0.4f);
      /* stage 0: SPARE0.a = C0.a, nothing else */
      quiet(&s, C0);
      ab_is(&s, C0, GL_ALPHA, GL_CONSTANT_COLOR0_NV, SI, GL_SPARE0_NV, GL_NONE, GL_NONE);
      /* stage 1: AB = C1, CD = PRIMARY, mux to SPARE1, both portions */
      set_in(&s, C1, GL_RGB, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR1_NV, SI, GL_RGB);
      set_in(&s, C1, GL_RGB, GL_VARIABLE_B_NV, GL_ZERO, UINV, GL_RGB);
      set_in(&s, C1, GL_RGB, GL_VARIABLE_C_NV, GL_PRIMARY_COLOR_NV, SI, GL_RGB);
      set_in(&s, C1, GL_RGB, GL_VARIABLE_D_NV, GL_ZERO, UINV, GL_RGB);
      set_out(&s, C1, GL_RGB, GL_DISCARD_NV, GL_DISCARD_NV, GL_SPARE1_NV, GL_NONE, GL_NONE,
              0, 0, 1);
      set_in(&s, C1, GL_ALPHA, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR1_NV, SI, GL_ALPHA);
      set_in(&s, C1, GL_ALPHA, GL_VARIABLE_B_NV, GL_ZERO, UINV, GL_ALPHA);
      set_in(&s, C1, GL_ALPHA, GL_VARIABLE_C_NV, GL_PRIMARY_COLOR_NV, SI, GL_ALPHA);
      set_in(&s, C1, GL_ALPHA, GL_VARIABLE_D_NV, GL_ZERO, UINV, GL_ALPHA);
      set_out(&s, C1, GL_ALPHA, GL_DISCARD_NV, GL_DISCARD_NV, GL_SPARE1_NV, GL_NONE,
              GL_NONE, 0, 0, 1);
      nvr_regs_init(&s, &f, r);
      nvr_general(&s, 0, r);
      nvr_general(&s, 1, r);
      want = k[i].cd ? f.primary : s.ccc[1];
      old = k[i].cd ? s.ccc[1] : f.primary;      /* the pre-2000-08-11 sense */
      CHECK(near3(r[NVR_R_SPARE1], want[0], want[1], want[2]), "mux: >= 1/2 takes CD");
      CHECK_NEAR(r[NVR_R_SPARE1][3], want[3], TOL);
      CHECK(!near3(r[NVR_R_SPARE1], old[0], old[1], old[2]), "old: reversed sense");
   }
   /* the mux reads SPARE0.a as the stage was given it, not the stage's own
    * write: texture 0 gives SPARE0.a = 0.25, the alpha portion writes 1 */
   {
      nvr_state s;
      nvr_frag f = frag_plain();
      float r[NVR_NREG][4];
      f.tex_enabled[0] = 1;
      f.tex[0][0] = f.tex[0][1] = f.tex[0][2] = 0.5f;
      f.tex[0][3] = 0.25f;
      nvr_init(&s);
      set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.1f, 0.2f, 0.3f, 0.4f);
      set_in(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR1_NV, SI, GL_RGB);
      set_in(&s, C0, GL_RGB, GL_VARIABLE_B_NV, GL_ZERO, UINV, GL_RGB);
      set_in(&s, C0, GL_RGB, GL_VARIABLE_C_NV, GL_PRIMARY_COLOR_NV, SI, GL_RGB);
      set_in(&s, C0, GL_RGB, GL_VARIABLE_D_NV, GL_ZERO, UINV, GL_RGB);
      set_out(&s, C0, GL_RGB, GL_DISCARD_NV, GL_DISCARD_NV, GL_SPARE1_NV, GL_NONE, GL_NONE,
              0, 0, 1);
      set_in(&s, C0, GL_ALPHA, GL_VARIABLE_A_NV, GL_ZERO, UINV, GL_ALPHA);
      set_in(&s, C0, GL_ALPHA, GL_VARIABLE_B_NV, GL_ZERO, UINV, GL_ALPHA);
      set_out(&s, C0, GL_ALPHA, GL_SPARE0_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE,
              GL_NONE, 0, 0, 0);
      nvr_regs_init(&s, &f, r);
      nvr_general(&s, 0, r);
      CHECK_NEAR(r[NVR_R_SPARE0][3], 1.0f, TOL);
      CHECK(near3(r[NVR_R_SPARE1], 0.1f, 0.2f, 0.3f), "mux on the incoming 0.25: AB");
      CHECK(!near3(r[NVR_R_SPARE1], 0.2f, 0.4f, 0.6f), "old: the stage's own write, CD");
   }
}

TEST(t_portions_read_the_incoming_set)
{
   /* the RGB portion writes PRIMARY; the alpha portion reads PRIMARY's blue in
    * the same stage (P4's stage 1 does this) and must see the incoming 0.6 */
   nvr_state s;
   nvr_frag f = frag_plain();
   float r[NVR_NREG][4];
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.9f, 0.8f, 0.2f, 0.0f);
   ab_is(&s, C0, GL_RGB, GL_CONSTANT_COLOR0_NV, SI, GL_PRIMARY_COLOR_NV, GL_NONE, GL_NONE);
   set_in(&s, C0, GL_ALPHA, GL_VARIABLE_A_NV, GL_PRIMARY_COLOR_NV, SI, GL_BLUE);
   set_in(&s, C0, GL_ALPHA, GL_VARIABLE_B_NV, GL_ZERO, UINV, GL_ALPHA);
   set_out(&s, C0, GL_ALPHA, GL_SPARE1_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE,
           0, 0, 0);
   nvr_regs_init(&s, &f, r);
   nvr_general(&s, 0, r);
   CHECK(near3(r[NVR_R_PRIMARY], 0.9f, 0.8f, 0.2f), "the RGB write lands");
   CHECK_NEAR(r[NVR_R_SPARE1][3], 0.6f, TOL);
   CHECK(fabsf(r[NVR_R_SPARE1][3] - 0.2f) > 0.1f, "old: RGB written first, alpha reads 0.2");
}

TEST(t_general_component_usage)
{
   /* section 3.8.12.2, CombinerInputNV (spec v1.7 lines 678-690): on the RGB
    * portion an ALPHA <componentUsage> replicates the register's alpha across
    * R, G and B; RGB takes R, G, B. On the alpha portion ALPHA takes the alpha
    * and BLUE the blue. C0 = (.1, .2, .3, .6). Old (found by the review,
    * mutant R3): the RGB portion read R, G, B whatever the usage. */
   nvr_state s;
   nvr_frag f = frag_plain();
   float r[NVR_NREG][4], out[4];
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.1f, 0.2f, 0.3f, 0.6f);
   /* RGB: AB = C0 (ALPHA usage) x 1 -> SPARE0, CD = C0 (RGB usage) x 1 -> SPARE1 */
   set_in(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, SI, GL_ALPHA);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_B_NV, GL_ZERO, UINV, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_C_NV, GL_CONSTANT_COLOR0_NV, SI, GL_RGB);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_D_NV, GL_ZERO, UINV, GL_RGB);
   set_out(&s, C0, GL_RGB, GL_SPARE0_NV, GL_SPARE1_NV, GL_DISCARD_NV, GL_NONE, GL_NONE,
           0, 0, 0);
   /* alpha: AB = C0.a (ALPHA) -> SPARE1.a, CD = C0.b (BLUE) -> SPARE0.a */
   set_in(&s, C0, GL_ALPHA, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, SI, GL_ALPHA);
   set_in(&s, C0, GL_ALPHA, GL_VARIABLE_B_NV, GL_ZERO, UINV, GL_ALPHA);
   set_in(&s, C0, GL_ALPHA, GL_VARIABLE_C_NV, GL_CONSTANT_COLOR0_NV, SI, GL_BLUE);
   set_in(&s, C0, GL_ALPHA, GL_VARIABLE_D_NV, GL_ZERO, UINV, GL_ALPHA);
   set_out(&s, C0, GL_ALPHA, GL_SPARE1_NV, GL_SPARE0_NV, GL_DISCARD_NV, GL_NONE, GL_NONE,
           0, 0, 0);
   nvr_regs_init(&s, &f, r);
   nvr_general(&s, 0, r);
   CHECK(near3(r[NVR_R_SPARE0], 0.6f, 0.6f, 0.6f), "RGB portion, ALPHA usage: C0.a x 3");
   CHECK(!near3(r[NVR_R_SPARE0], 0.1f, 0.2f, 0.3f), "old: ALPHA usage read as RGB");
   CHECK(near3(r[NVR_R_SPARE1], 0.1f, 0.2f, 0.3f), "RGB portion, RGB usage: C0.rgb");
   CHECK_NEAR(r[NVR_R_SPARE1][3], 0.6f, TOL);        /* alpha portion, ALPHA */
   CHECK_NEAR(r[NVR_R_SPARE0][3], 0.3f, TOL);        /* alpha portion, BLUE */
   /* the whole pipeline: the initial final combiner gives SPARE0 + secondary
    * and SPARE0's alpha */
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.7f, 0.7f, 0.7f), ".6 + .1 in each channel");
   CHECK_NEAR(out[3], 0.3f, TOL);
   CHECK(!near3(out, 0.2f, 0.3f, 0.4f), "old: (.1, .2, .3) + .1");
}

TEST(t_number_of_stages)
{
   /* stage 1 overwrites SPARE0 with C1; it runs only when ngc is 2 */
   nvr_state s;
   nvr_frag f = frag_plain();
   float out[4];
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.5f, 0.5f, 0.5f, 0.5f);
   ab_is(&s, C1, GL_RGB, GL_CONSTANT_COLOR1_NV, SI, GL_SPARE0_NV, GL_NONE, GL_NONE);
   ab_is(&s, C1, GL_ALPHA, GL_CONSTANT_COLOR1_NV, SI, GL_SPARE0_NV, GL_NONE, GL_NONE);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   /* ngc 1: the initial stage 0 passes primary + secondary */
   CHECK(near3(out, 0.3f, 0.5f, 0.7f), "ngc 1: stage 1 does not run");
   CHECK_NEAR(out[3], 0.8f, TOL);
   CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 2), NVR_NO_ERROR);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.6f, 0.6f, 0.6f), "ngc 2: stage 1's SPARE0 + secondary");
   CHECK_NEAR(out[3], 0.5f, TOL);
}

/* --------------------------------------------------------- final combiner */

TEST(t_final_combiner_formula)
{
   nvr_state s;
   nvr_frag f = frag_plain();
   float out[4];
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.25f, 0.5f, 1.0f, 0.6f);
   set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.8f, 0.4f, 0.2f, 0.0f);
   f.primary[0] = 0.4f; f.primary[1] = 0.6f; f.primary[2] = 0.9f; f.primary[3] = 1.0f;
   f.secondary[0] = 0.7f; f.secondary[1] = 0.2f; f.secondary[2] = 0.3f;
   quiet(&s, C0);
   set_fin(&s, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_B_NV, GL_CONSTANT_COLOR1_NV, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_C_NV, GL_PRIMARY_COLOR_NV, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_D_NV, GL_SECONDARY_COLOR_NV, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_G_NV, GL_CONSTANT_COLOR0_NV, UI, GL_ALPHA);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   /* r: .2 + .3 + .7 = 1.2 -> 1; g: .2 + .3 + .2 = .7; b: .2 + 0 + .3 = .5 */
   CHECK(near3(out, 1.0f, 0.7f, 0.5f), "A B + (1 - A) C + D, min 1");
   CHECK_NEAR(out[3], 0.6f, TOL);
   CHECK(fabsf(out[0] - 1.2f) > 0.1f, "old: no min(., 1)");
   CHECK(!near3(out, 1.0f, 1.0f, 1.0f), "old: A B + C + D (no 1 - A)");
   /* G inverted, G from blue */
   set_fin(&s, GL_VARIABLE_G_NV, GL_CONSTANT_COLOR0_NV, UINV, GL_ALPHA);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NEAR(out[3], 0.4f, TOL);
   set_fin(&s, GL_VARIABLE_G_NV, GL_CONSTANT_COLOR1_NV, UI, GL_BLUE);  /* old: an error */
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NEAR(out[3], 0.2f, TOL);
   /* ALPHA usage on A replicates C0.a = .6 */
   set_fin(&s, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, UI, GL_ALPHA);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   /* r: .48 + .16 + .7 -> 1; g: .24 + .24 + .2 = .68; b: .12 + .36 + .3 = .78 */
   CHECK(near3(out, 1.0f, 0.68f, 0.78f), "A from alpha, replicated");
   CHECK(!near3(out, 1.0f, 0.7f, 0.5f), "old: alpha usage ignored");
}

TEST(t_final_pseudo_registers)
{
   nvr_state s;
   nvr_frag f = frag_plain();
   float out[4];
   /* E_TIMES_F: E and F are mapped first; E = 1 - C0, F = C1 */
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.25f, 0.5f, 1.0f, 0.0f);
   set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.8f, 0.4f, 0.2f, 0.0f);
   quiet(&s, C0);
   set_fin(&s, GL_VARIABLE_A_NV, GL_ZERO, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_B_NV, GL_ZERO, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_C_NV, GL_E_TIMES_F_NV, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_D_NV, GL_ZERO, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_E_NV, GL_CONSTANT_COLOR0_NV, UINV, GL_RGB);
   set_fin(&s, GL_VARIABLE_F_NV, GL_CONSTANT_COLOR1_NV, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_G_NV, GL_ZERO, UI, GL_ALPHA);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.6f, 0.2f, 0.0f), "(1 - C0) x C1");
   CHECK(!near3(out, 0.2f, 0.2f, 0.2f), "old: E unmapped, C0 x C1");
   set_fin(&s, GL_VARIABLE_C_NV, GL_E_TIMES_F_NV, UINV, GL_RGB);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.4f, 0.8f, 1.0f), "1 - E F");

   /* SPARE0_PLUS_SECONDARY_COLOR: UI(spare0) + UI(secondary), csc clamps */
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.8f, 0.3f, 0.1f, 0.0f);
   set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.0f, 0.0f, 0.0f, 0.5f);
   f.secondary[0] = 0.6f; f.secondary[1] = 0.2f; f.secondary[2] = 0.05f;
   quiet(&s, C0);
   ab_is(&s, C0, GL_RGB, GL_CONSTANT_COLOR0_NV, SI, GL_SPARE0_NV, GL_NONE, GL_NONE);
   set_fin(&s, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR1_NV, UI, GL_ALPHA);   /* 1/2 */
   set_fin(&s, GL_VARIABLE_B_NV, GL_SPARE0_PLUS_SECONDARY_COLOR_NV, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_C_NV, GL_ZERO, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_D_NV, GL_ZERO, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_G_NV, GL_ZERO, UI, GL_ALPHA);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.5f, 0.25f, 0.075f), "csc on: (1.4 -> 1, .5, .15) / 2");
   CHECK_EQ_U(nvr_parameteri(&s, GL_COLOR_SUM_CLAMP_NV, 0), NVR_NO_ERROR);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.7f, 0.25f, 0.075f), "csc off: 1.4 / 2");
   CHECK(fabsf(out[0] - 0.5f) > 0.1f, "old: csc ignored");
   /* a negative SPARE0 is UI-mapped before the sum: max(0, -.5) + .25 */
   CHECK_EQ_U(nvr_parameteri(&s, GL_COLOR_SUM_CLAMP_NV, 1), NVR_NO_ERROR);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.25f, 0.3f, 0.1f, 0.0f);
   ab_is(&s, C0, GL_RGB, GL_CONSTANT_COLOR0_NV, EXPN, GL_SPARE0_NV, GL_NONE, GL_NONE);
   f.secondary[0] = 0.25f;
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NEAR(out[0], 0.125f, TOL);
   CHECK(fabsf(out[0] - 0.0f) > 0.1f, "old: -.5 + .25 summed raw, then UI -> 0");

   /* UNSIGNED_INVERT clamps at 1 before it inverts (table .4). With csc off
    * the sum exceeds 1: (.8, .3, .1) + (.6, .2, .05) = (1.4, .5, .15), read
    * through UINV on D gives (0, .5, .85). D, not A: A may not take this
    * pseudo-register (INVALID_OPERATION, section 3.8.12.3). Old (found by the
    * review, mutant R20): 1 - max(0, e), so R = -0.4; the final combiner has
    * no clamp below. */
   nvr_init(&s);
   f = frag_plain();
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, 0.8f, 0.3f, 0.1f, 0.0f);
   f.secondary[0] = 0.6f; f.secondary[1] = 0.2f; f.secondary[2] = 0.05f;
   ab_is(&s, C0, GL_RGB, GL_CONSTANT_COLOR0_NV, SI, GL_SPARE0_NV, GL_NONE, GL_NONE);
   CHECK_EQ_U(nvr_parameteri(&s, GL_COLOR_SUM_CLAMP_NV, 0), NVR_NO_ERROR);
   set_fin(&s, GL_VARIABLE_A_NV, GL_ZERO, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_B_NV, GL_ZERO, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_C_NV, GL_ZERO, UI, GL_RGB);
   set_fin(&s, GL_VARIABLE_D_NV, GL_SPARE0_PLUS_SECONDARY_COLOR_NV, UINV, GL_RGB);
   set_fin(&s, GL_VARIABLE_G_NV, GL_ZERO, UI, GL_ALPHA);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.0f, 0.5f, 0.85f), "D = 1 - min(max(sum, 0), 1)");
   CHECK(fabsf(out[0] - (-0.4f)) > 0.1f, "old: 1 - max(0, 1.4) = -0.4");
}

/* -------------------------------------------------- registers and textures */

TEST(t_register_set_table1)
{
   nvr_state s;
   nvr_frag f = frag_plain();
   float r[NVR_NREG][4];
   int i;
   nvr_init(&s);
   set_ccc(&s, GL_CONSTANT_COLOR0_NV, -0.5f, 0.25f, 1.5f, 0.75f);  /* clamped [0, 1] */
   set_ccc(&s, GL_CONSTANT_COLOR1_NV, 0.1f, 0.2f, 0.3f, 0.4f);
   f.fog_color[0] = 0.9f; f.fog_color[1] = 0.8f; f.fog_color[2] = 0.7f;
   f.fog_factor = 0.3f;
   f.tex_enabled[0] = 1;
   f.tex[0][0] = 0.11f; f.tex[0][1] = 0.22f; f.tex[0][2] = 0.33f; f.tex[0][3] = 0.44f;
   f.tex_enabled[2] = 1;
   f.tex[2][0] = 0.5f; f.tex[2][1] = 0.6f; f.tex[2][2] = 0.7f; f.tex[2][3] = 0.8f;
   nvr_regs_init(&s, &f, r);
   for (i = 0; i < 4; i++)
      CHECK_NEAR(r[NVR_R_ZERO][i], 0.0f, 0.0f);
   CHECK(near3(r[NVR_R_C0], 0.0f, 0.25f, 1.0f), "ccc clamped to [0, 1]");
   CHECK(!near3(r[NVR_R_C0], -0.5f, 0.25f, 1.5f), "old: unclamped constant");
   CHECK_NEAR(r[NVR_R_C1][3], 0.4f, TOL);
   CHECK(near3(r[NVR_R_FOG], 0.9f, 0.8f, 0.7f), "fog colour");
   CHECK_NEAR(r[NVR_R_FOG][3], 1.0f, TOL);              /* fog off: one */
   CHECK(fabsf(r[NVR_R_FOG][3] - 0.0f) > 0.5f, "old (2000-04-04 history): zero");
   CHECK(near3(r[NVR_R_PRIMARY], 0.2f, 0.4f, 0.6f), "primary");
   CHECK_NEAR(r[NVR_R_PRIMARY][3], 0.8f, TOL);
   CHECK(near3(r[NVR_R_SECONDARY], 0.1f, 0.1f, 0.1f), "secondary");
   CHECK_NAN(r[NVR_R_SECONDARY][3]);
   CHECK_NEAR(r[NVR_R_SPARE0][3], 0.44f, TOL);          /* texture 0's alpha */
   for (i = 0; i < 3; i++)
      CHECK_NAN(r[NVR_R_SPARE0][i]);
   for (i = 0; i < 4; i++) {
      CHECK_NAN(r[NVR_R_SPARE1][i]);
      CHECK_NAN(r[NVR_R_TEX0 + 1][i]);                  /* texture 1 off */
      CHECK_NAN(r[NVR_R_TEX0 + 3][i]);
   }
   CHECK_NEAR(r[NVR_R_TEX0 + 2][1], 0.6f, TOL);          /* absolute unit numbers */
   f.fog_enabled = 1;
   f.tex_enabled[0] = 0;
   nvr_regs_init(&s, &f, r);
   CHECK_NEAR(r[NVR_R_FOG][3], 0.3f, TOL);
   CHECK_NAN(r[NVR_R_SPARE0][3]);                        /* texture 0 off */
   CHECK_NAN(r[NVR_R_TEX0][0]);
}

TEST(t_texel_table2)
{
   static const float t[4] = { 0.25f, 0.5f, 0.75f, 0.6f };
   static const struct { unsigned fmt; float want[4]; } k[] = {
      { GL_ALPHA,           { 0.0f, 0.0f, 0.0f, 0.6f } },
      { GL_LUMINANCE,       { 0.25f, 0.25f, 0.25f, 1.0f } },
      { GL_LUMINANCE_ALPHA, { 0.25f, 0.25f, 0.25f, 0.6f } },
      { GL_INTENSITY,       { 0.25f, 0.25f, 0.25f, 0.25f } },
      { GL_RGB,             { 0.25f, 0.5f, 0.75f, 1.0f } },
      { GL_RGBA,            { 0.25f, 0.5f, 0.75f, 0.6f } } };
   unsigned i;
   int c, differs = 0;
   float out[4];
   for (i = 0; i < sizeof k / sizeof k[0]; i++) {
      CHECK_EQ_I(nvr_texel(k[i].fmt, t, out), 0);
      for (c = 0; c < 4; c++) {
         CHECK_NEAR(out[c], k[i].want[c], TOL);
         if (fabsf(out[c] - t[c]) > TOL)
            differs++;
      }
      /* old: the texel passed through as stored (RGBA) - wrong for all but RGBA */
      CHECK(k[i].fmt == GL_RGBA ? differs == 0 : differs > 0, "old: no format mapping");
      differs = 0;
   }
   CHECK_EQ_I(nvr_texel(GL_BLUE, t, out), -1);
}

/* ---------------------------------------------------------- initial state */

TEST(t_initial_state_tables5_6)
{
   nvr_state s;
   nvr_frag f = frag_plain();
   float out[4];
   int st, po, k;
   nvr_init(&s);
   CHECK_EQ_I(s.num_general, 1);
   CHECK_EQ_I(s.color_sum_clamp, 1);
   for (k = 0; k < 4; k++) {
      CHECK_NEAR(s.ccc[0][k], 0.0f, 0.0f);
      CHECK_NEAR(s.ccc[1][k], 0.0f, 0.0f);
   }
   for (st = 0; st < NVR_MAX_GENERAL; st++) {
      for (po = 0; po < 2; po++) {
         unsigned use = po ? GL_ALPHA : GL_RGB;
         const nvr_input_t *in = s.in[st][po];
         const nvr_output_t *o = &s.out[st][po];
         CHECK_EQ_U(in[0].input, GL_PRIMARY_COLOR_NV);
         CHECK_EQ_U(in[0].mapping, UI);
         CHECK_EQ_U(in[1].input, GL_ZERO);              /* old table: TEXTURE#_ARB */
         CHECK_EQ_U(in[1].mapping, UINV);               /* old table: UI */
         CHECK_EQ_U(in[2].input, GL_ZERO);
         CHECK_EQ_U(in[2].mapping, UI);
         CHECK_EQ_U(in[3].input, GL_ZERO);
         CHECK_EQ_U(in[3].mapping, UI);
         for (k = 0; k < 4; k++)
            CHECK_EQ_U(in[k].usage, use);
         CHECK_EQ_U(o->ab, GL_DISCARD_NV);
         CHECK_EQ_U(o->cd, GL_DISCARD_NV);
         CHECK_EQ_U(o->sum, GL_SPARE0_NV);
         CHECK_EQ_U(o->scale, GL_NONE);
         CHECK_EQ_U(o->bias, GL_NONE);
         CHECK_EQ_I(o->ab_dot + o->cd_dot + o->mux, 0);
      }
   }
   CHECK_EQ_U(s.fin[0].input, GL_FOG);
   CHECK_EQ_U(s.fin[0].usage, GL_ALPHA);
   CHECK_EQ_U(s.fin[1].input, GL_SPARE0_PLUS_SECONDARY_COLOR_NV);
   CHECK_EQ_U(s.fin[2].input, GL_FOG);
   CHECK_EQ_U(s.fin[2].usage, GL_RGB);
   for (k = 3; k < 6; k++) {
      CHECK_EQ_U(s.fin[k].input, GL_ZERO);
      CHECK_EQ_U(s.fin[k].usage, GL_RGB);
   }
   CHECK_EQ_U(s.fin[1].usage, GL_RGB);
   CHECK_EQ_U(s.fin[6].input, GL_SPARE0_NV);
   CHECK_EQ_U(s.fin[6].usage, GL_ALPHA);
   for (k = 0; k < 7; k++)
      CHECK_EQ_U(s.fin[k].mapping, UI);
   CHECK_EQ_U(nvr_state_check(&s), NVR_NO_ERROR);

   /* behaviour: primary + secondary, unmodulated, fog off */
   f.tex_enabled[0] = 1;
   f.tex[0][0] = f.tex[0][1] = f.tex[0][2] = f.tex[0][3] = 0.5f;
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.3f, 0.5f, 0.7f), "the default passes primary + secondary");
   CHECK_NEAR(out[3], 0.8f, TOL);
   /* the pre-2000-10-31 table (B = TEXTURE0_ARB, UNSIGNED_IDENTITY) modulates */
   {
      nvr_state old;
      float o2[4];
      nvr_init(&old);
      set_in(&old, C0, GL_RGB, GL_VARIABLE_B_NV, GL_TEXTURE0_ARB, UI, GL_RGB);
      set_in(&old, C0, GL_ALPHA, GL_VARIABLE_B_NV, GL_TEXTURE0_ARB, UI, GL_ALPHA);
      CHECK_EQ_I(nvr_eval(&old, &f, o2), 0);
      CHECK(near3(o2, 0.2f, 0.3f, 0.4f), "old table: primary x tex0 + secondary");
      CHECK_NEAR(o2[3], 0.4f, TOL);
      CHECK(!near3(out, o2[0], o2[1], o2[2]), "new default differs from the old table");
   }
   /* fog on, f = 1/4, fog colour red: f (prim + sec) + (1 - f) red */
   f.fog_enabled = 1;
   f.fog_factor = 0.25f;
   f.fog_color[0] = 1.0f;
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.825f, 0.125f, 0.175f), "OpenGL 1.2 fog");
   /* the "zero" reading of the fog alpha would make fog-off output the fog colour */
   f.fog_factor = 0.0f;
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 1.0f, 0.0f, 0.0f), "fog factor 0 = the fog colour");
   f.fog_enabled = 0;
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.3f, 0.5f, 0.7f), "fog off is not the fog colour");
}

/* -------------------------------------------------------------- undefined */

TEST(t_undefined_reads_show)
{
   nvr_state s;
   nvr_frag f = frag_plain();
   float out[4];
   /* final D reads SPARE1, which nothing wrote */
   nvr_init(&s);
   set_fin(&s, GL_VARIABLE_D_NV, GL_SPARE1_NV, UI, GL_RGB);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NAN(out[0]);                       /* old (registers start at 0): 0.3 */
   /* G reads SECONDARY's alpha */
   nvr_init(&s);
   set_fin(&s, GL_VARIABLE_G_NV, GL_SECONDARY_COLOR_NV, UI, GL_ALPHA);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NAN(out[3]);
   CHECK_NEAR(out[0], 0.3f, TOL);           /* the colour is still defined */
   /* a stage reads texture 1, which is off: undefined even times ZERO (the
    * reference flags the read; hardware would give some value times 0) */
   nvr_init(&s);
   set_in(&s, C0, GL_RGB, GL_VARIABLE_C_NV, GL_TEXTURE1_ARB, UI, GL_RGB);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NAN(out[0]);
   /* the mux with SPARE0.a undefined (texture 0 off, nothing wrote it) */
   nvr_init(&s);
   set_out(&s, C0, GL_RGB, GL_DISCARD_NV, GL_DISCARD_NV, GL_SPARE0_NV, GL_NONE, GL_NONE,
           0, 0, 1);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NAN(out[0]);
   f.tex_enabled[0] = 1;
   f.tex[0][3] = 0.25f;                     /* now defined: AB = primary */
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.3f, 0.5f, 0.7f), "mux defined once texture 0 is on");
}

/* ------------------------------------------------------------------ errors */

TEST(t_setter_errors)
{
   nvr_state s, before;
   float one = 2.0f;
   nvr_init(&s);
   /* ngc: 1..MAX accepted, the section-3.8.12.1 reading [I] */
   CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 2), NVR_NO_ERROR);
   CHECK_EQ_I(s.num_general, 2);    /* old (the Errors section, ">= MAX"): rejected */
   CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 1), NVR_NO_ERROR);
   CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 0), GL_INVALID_VALUE);
   CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 3), GL_INVALID_VALUE);
   CHECK_EQ_I(s.num_general, 1);
   CHECK_EQ_U(nvr_parameterfv(&s, GL_NUM_GENERAL_COMBINERS_NV, &one), NVR_NO_ERROR);
   CHECK_EQ_I(s.num_general, 2);
   /* ngc as a float is rounded to the nearest integer, a half up [I]. Old
    * (found by the review, mutant R12): a plain C cast truncates, so 1.6 gave 1,
    * 0.6 and 0.5 gave 0 (refused) and 2.6 and 2.5 gave 2 (accepted). The value
    * is checked before any conversion: (int) of a NaN, an infinity or 1e30 is
    * undefined in C (the code before the review cast first; UBSan's
    * float-cast-overflow reports it, evidence perf_1222/icdnv10/s0abc/
    * mutation.log). */
   {
      static const struct { float v; unsigned err; int n; unsigned old_err; int old_n; }
      k[] = {
         { 1.6f, NVR_NO_ERROR,     2, NVR_NO_ERROR,     1 },
         { 0.6f, NVR_NO_ERROR,     1, GL_INVALID_VALUE, 0 },
         { 2.6f, GL_INVALID_VALUE, 0, NVR_NO_ERROR,     2 },
         { 0.5f, NVR_NO_ERROR,     1, GL_INVALID_VALUE, 0 },
         { 2.5f, GL_INVALID_VALUE, 0, NVR_NO_ERROR,     2 },
         { 1.4f, NVR_NO_ERROR,     1, NVR_NO_ERROR,     1 },
         { 2.4f, NVR_NO_ERROR,     2, NVR_NO_ERROR,     2 },
         { 0.4f, GL_INVALID_VALUE, 0, GL_INVALID_VALUE, 0 },
         { -1.0f, GL_INVALID_VALUE, 0, GL_INVALID_VALUE, 0 } };
      static const float bad[] = { NAN, INFINITY, -INFINITY, 1e30f, -1e30f,
                                   2147483648.0f, 3.0f };
      int i;
      for (i = 0; i < (int) (sizeof k / sizeof k[0]); i++) {
         unsigned e;
         /* start from the other legal value, so a store that never happens shows */
         int pre = k[i].err == NVR_NO_ERROR ? 3 - k[i].n : 1 + i % 2;
         CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, pre), NVR_NO_ERROR);
         memcpy(&before, &s, sizeof s);
         e = nvr_parameterfv(&s, GL_NUM_GENERAL_COMBINERS_NV, &k[i].v);
         CHECK_EQ_U(e, k[i].err);
         if (k[i].err == NVR_NO_ERROR)
            CHECK_EQ_I(s.num_general, k[i].n);
         else
            CHECK(memcmp(&before, &s, sizeof s) == 0, "a refused ngc changes nothing");
         if (k[i].err != k[i].old_err || k[i].n != k[i].old_n)
            CHECK(e != k[i].old_err ||
                  (e == NVR_NO_ERROR && s.num_general != k[i].old_n),
                  "old: the truncating cast");
      }
      for (i = 0; i < (int) (sizeof bad / sizeof bad[0]); i++) {
         memcpy(&before, &s, sizeof s);
         CHECK_EQ_U(nvr_parameterfv(&s, GL_NUM_GENERAL_COMBINERS_NV, &bad[i]),
                    GL_INVALID_VALUE);
         CHECK(memcmp(&before, &s, sizeof s) == 0, "a refused ngc changes nothing");
      }
   }
   /* 0x1.fffffep-2 is 0.49999997, the float below 1/2: its nearest integer is
    * 0, refused. Old (the code before the review, floorf(x + 0.5f) with no
    * check first): the float add rounds 0.49999997 + 0.5 up to 1.0, and it was
    * accepted as 1 (S1's fxnv_round_count, (int) (v + 0.5f), does the same) */
   {
      const float lo = 0x1.fffffep-2f;
      CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 2), NVR_NO_ERROR);
      memcpy(&before, &s, sizeof s);
      CHECK_EQ_U(nvr_parameterfv(&s, GL_NUM_GENERAL_COMBINERS_NV, &lo), GL_INVALID_VALUE);
      CHECK(memcmp(&before, &s, sizeof s) == 0, "a refused ngc changes nothing");
      CHECK(lo < 0.5f && floorf(lo + 0.5f) == 1.0f, "old: the float add rounds it up to 1");
   }
   CHECK_EQ_U(nvr_parameteri(&s, GL_NUM_GENERAL_COMBINERS_NV, 2), NVR_NO_ERROR);
   CHECK_EQ_U(nvr_parameteri(&s, GL_CONSTANT_COLOR0_NV, 1), GL_INVALID_ENUM);
   CHECK_EQ_U(nvr_parameteri(&s, NVR_MAX_GENERAL_COMBINERS, 1), GL_INVALID_ENUM);

   /* CombinerInputNV */
   memcpy(&before, &s, sizeof s);
   CHECK_EQ_U(nvr_combiner_input(&s, C0, GL_ALPHA, GL_VARIABLE_A_NV, GL_PRIMARY_COLOR_NV,
                                 UI, GL_RGB), GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_combiner_input(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_PRIMARY_COLOR_NV,
                                 UI, GL_BLUE), GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_combiner_input(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_FOG, UI, GL_ALPHA),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_combiner_input(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_PRIMARY_COLOR_NV,
                                 GL_RGB, GL_RGB), GL_INVALID_ENUM);
   CHECK_EQ_U(nvr_combiner_input(&s, GL_COMBINER2_NV, GL_RGB, GL_VARIABLE_A_NV,
                                 GL_PRIMARY_COLOR_NV, UI, GL_RGB), GL_INVALID_ENUM);
   CHECK_EQ_U(nvr_combiner_input(&s, C0, GL_RGB, GL_VARIABLE_E_NV, GL_PRIMARY_COLOR_NV,
                                 UI, GL_RGB), GL_INVALID_ENUM);
   CHECK_EQ_U(nvr_combiner_input(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_E_TIMES_F_NV,
                                 UI, GL_RGB), GL_INVALID_ENUM);
   CHECK(memcmp(&before, &s, sizeof s) == 0, "a refused call changes nothing");
   /* fog's blue on the alpha portion is legal (old, before 2000-06-08: the
    * check was on the portion, so this was an error) */
   CHECK_EQ_U(nvr_combiner_input(&s, C0, GL_ALPHA, GL_VARIABLE_A_NV, GL_FOG, UI, GL_BLUE),
              NVR_NO_ERROR);
   CHECK_EQ_U(nvr_combiner_input(&s, C0, GL_RGB, GL_VARIABLE_A_NV, GL_FOG, UI, GL_RGB),
              NVR_NO_ERROR);

   /* CombinerOutputNV */
   memcpy(&before, &s, sizeof s);
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_SPARE0_NV, GL_SPARE0_NV,
                                  GL_DISCARD_NV, GL_NONE, GL_NONE, 0, 0, 0),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_DISCARD_NV, GL_SPARE1_NV,
                                  GL_SPARE1_NV, GL_NONE, GL_NONE, 0, 0, 0),
              GL_INVALID_OPERATION);
   /* ab == sum, the third pair the Errors section names (abOutput, cdOutput and
    * sumOutput must name unique registers, spec lines 1372-1374). Old (found by
    * the review, mutant R11): only ab == cd and cd == sum checked, accepted. */
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_SPARE0_NV, GL_DISCARD_NV,
                                  GL_SPARE0_NV, GL_NONE, GL_NONE, 0, 0, 0),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_combiner_output(&s, C1, GL_ALPHA, GL_SPARE1_NV, GL_DISCARD_NV,
                                  GL_SPARE1_NV, GL_NONE, GL_NONE, 0, 0, 0),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_CONSTANT_COLOR0_NV, GL_DISCARD_NV,
                                  GL_DISCARD_NV, GL_NONE, GL_NONE, 0, 0, 0),
              GL_INVALID_ENUM);                        /* a read-only register */
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_ZERO, GL_DISCARD_NV, GL_DISCARD_NV,
                                  GL_NONE, GL_NONE, 0, 0, 0), GL_INVALID_ENUM);
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_SPARE0_NV, GL_DISCARD_NV,
                                  GL_DISCARD_NV, GL_BLUE, GL_NONE, 0, 0, 0),
              GL_INVALID_ENUM);
   CHECK(memcmp(&before, &s, sizeof s) == 0, "a refused call changes nothing");
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_DISCARD_NV, GL_DISCARD_NV,
                                  GL_DISCARD_NV, GL_NONE, GL_NONE, 0, 0, 0), NVR_NO_ERROR);
   CHECK_EQ_U(nvr_combiner_output(&s, C0, GL_RGB, GL_TEXTURE1_ARB, GL_DISCARD_NV,
                                  GL_DISCARD_NV, GL_SCALE_BY_TWO_NV,
                                  GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, 1, 0, 0), NVR_NO_ERROR);

   /* FinalCombinerInputNV */
   memcpy(&before, &s, sizeof s);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_E_NV, GL_E_TIMES_F_NV, UI, GL_RGB),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_F_NV, GL_SPARE0_PLUS_SECONDARY_COLOR_NV, UI,
                              GL_RGB), GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_G_NV, GL_E_TIMES_F_NV, UI, GL_ALPHA),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_A_NV, GL_SPARE0_PLUS_SECONDARY_COLOR_NV, UI,
                              GL_RGB), GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_G_NV, GL_SPARE0_NV, UI, GL_RGB),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_A_NV, GL_SPARE0_NV, UI, GL_BLUE),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_B_NV, GL_E_TIMES_F_NV, UI, GL_ALPHA),
              GL_INVALID_OPERATION);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_B_NV, GL_SPARE0_NV, EXPN, GL_RGB),
              GL_INVALID_ENUM);
   CHECK(memcmp(&before, &s, sizeof s) == 0, "a refused call changes nothing");
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_B_NV, GL_SPARE0_PLUS_SECONDARY_COLOR_NV, UI,
                              GL_RGB), NVR_NO_ERROR);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_A_NV, GL_E_TIMES_F_NV, UINV, GL_RGB),
              NVR_NO_ERROR);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_G_NV, GL_FOG, UI, GL_ALPHA), NVR_NO_ERROR);
   CHECK_EQ_U(nvr_final_input(&s, GL_VARIABLE_G_NV, GL_SPARE0_NV, UI, GL_BLUE),
              NVR_NO_ERROR);          /* old (before 2000-06-08): INVALID_OPERATION */

   /* a state built by hand that a setter would refuse is never evaluated */
   {
      nvr_frag f = frag_plain();
      float out[4] = { 9.0f, 9.0f, 9.0f, 9.0f };
      nvr_init(&s);
      s.out[0][1].ab_dot = 1;                  /* a dot on the alpha portion */
      CHECK_EQ_U(nvr_state_check(&s), GL_INVALID_VALUE);
      CHECK_EQ_I(nvr_eval(&s, &f, out), -1);
      CHECK_NEAR(out[0], 9.0f, 0.0f);
      nvr_init(&s);
      s.num_general = 3;
      CHECK_EQ_I(nvr_eval(&s, &f, out), -1);
      nvr_init(&s);
      s.fin[4].input = GL_E_TIMES_F_NV;        /* E = E x F */
      CHECK_EQ_U(nvr_state_check(&s), GL_INVALID_OPERATION);
      CHECK_EQ_I(nvr_eval(&s, &f, out), -1);
      /* ab == sum by hand: the initial sum output is SPARE0. Old (mutant
       * R11): the state passed the check and was evaluated, writing out */
      nvr_init(&s);
      s.out[0][0].ab = GL_SPARE0_NV;
      CHECK_EQ_U(nvr_state_check(&s), GL_INVALID_OPERATION);
      out[0] = 9.0f;
      CHECK_EQ_I(nvr_eval(&s, &f, out), -1);
      CHECK_NEAR(out[0], 9.0f, 0.0f);
      s.out[0][0].sum = GL_DISCARD_NV;          /* ab alone: legal */
      CHECK_EQ_U(nvr_state_check(&s), NVR_NO_ERROR);
   }
}

/* ------------------------------------------- DOOM 3's programs (fixture) */

typedef struct { int fn; unsigned a[10]; } call_t;
enum { FN_I = 1, FN_FV, FN_IN, FN_OUT, FN_FIN };
#define CombinerParameteriNV(...)  { FN_I,   { __VA_ARGS__ } }
#define CombinerParameterfvNV(...) { FN_FV,  { __VA_ARGS__ } }
#define CombinerInputNV(...)       { FN_IN,  { __VA_ARGS__ } }
#define CombinerOutputNV(...)      { FN_OUT, { __VA_ARGS__ } }
#define FinalCombinerInputNV(...)  { FN_FIN, { __VA_ARGS__ } }
#define PTR 0u   /* the fixture's "<ptr>": the constant comes from the test */

/* fixture passes A, P1, P2, P4, in the fixture's order (begin) */
static const call_t PASS_A[] = {
   CombinerParameteriNV(GL_NUM_GENERAL_COMBINERS_NV, 2),
   CombinerParameterfvNV(GL_CONSTANT_COLOR0_NV, PTR),
   CombinerInputNV(GL_COMBINER0_NV, GL_RGB, GL_VARIABLE_A_NV, GL_CONSTANT_COLOR0_NV, GL_EXPAND_NORMAL_NV, GL_RGB),
   CombinerInputNV(GL_COMBINER0_NV, GL_RGB, GL_VARIABLE_B_NV, GL_TEXTURE0_ARB, GL_EXPAND_NORMAL_NV, GL_RGB),
   CombinerOutputNV(GL_COMBINER0_NV, GL_RGB, GL_PRIMARY_COLOR_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE, GL_TRUE, GL_FALSE, GL_FALSE),
   CombinerInputNV(GL_COMBINER1_NV, GL_ALPHA, GL_VARIABLE_A_NV, GL_PRIMARY_COLOR_NV, GL_UNSIGNED_IDENTITY_NV, GL_BLUE),
   CombinerInputNV(GL_COMBINER1_NV, GL_ALPHA, GL_VARIABLE_B_NV, GL_TEXTURE1_ARB, GL_UNSIGNED_IDENTITY_NV, GL_ALPHA),
   CombinerOutputNV(GL_COMBINER1_NV, GL_ALPHA, GL_PRIMARY_COLOR_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE, GL_FALSE, GL_FALSE, GL_FALSE),
   FinalCombinerInputNV(GL_VARIABLE_A_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_B_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_C_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_D_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_G_NV, GL_PRIMARY_COLOR_NV, GL_UNSIGNED_IDENTITY_NV, GL_ALPHA),
};
static const call_t PASS_P1[] = {
   CombinerParameteriNV(GL_NUM_GENERAL_COMBINERS_NV, 1),
   CombinerOutputNV(GL_COMBINER0_NV, GL_ALPHA, GL_DISCARD_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE, GL_FALSE, GL_FALSE, GL_FALSE),
   FinalCombinerInputNV(GL_VARIABLE_A_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_B_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_C_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_D_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_G_NV, GL_TEXTURE0_ARB, GL_UNSIGNED_IDENTITY_NV, GL_ALPHA),
};
static const call_t PASS_P2[] = {
   CombinerParameteriNV(GL_NUM_GENERAL_COMBINERS_NV, 1),
   CombinerInputNV(GL_COMBINER0_NV, GL_RGB, GL_VARIABLE_A_NV, GL_TEXTURE1_ARB, GL_EXPAND_NORMAL_NV, GL_RGB),
   CombinerInputNV(GL_COMBINER0_NV, GL_RGB, GL_VARIABLE_B_NV, GL_TEXTURE0_ARB, GL_EXPAND_NORMAL_NV, GL_RGB),
   CombinerOutputNV(GL_COMBINER0_NV, GL_RGB, GL_SPARE0_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE, GL_TRUE, GL_FALSE, GL_FALSE),
   FinalCombinerInputNV(GL_VARIABLE_G_NV, GL_SPARE0_NV, GL_UNSIGNED_IDENTITY_NV, GL_BLUE),
};
static const call_t PASS_P4[] = {
   CombinerParameteriNV(GL_NUM_GENERAL_COMBINERS_NV, 2),
   CombinerInputNV(GL_COMBINER0_NV, GL_RGB, GL_VARIABLE_A_NV, GL_TEXTURE1_ARB, GL_EXPAND_NORMAL_NV, GL_RGB),
   CombinerInputNV(GL_COMBINER0_NV, GL_RGB, GL_VARIABLE_B_NV, GL_TEXTURE0_ARB, GL_EXPAND_NORMAL_NV, GL_RGB),
   CombinerOutputNV(GL_COMBINER0_NV, GL_RGB, GL_PRIMARY_COLOR_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_SCALE_BY_TWO_NV, GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, GL_TRUE, GL_FALSE, GL_FALSE),
   CombinerOutputNV(GL_COMBINER0_NV, GL_ALPHA, GL_DISCARD_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE, GL_FALSE, GL_FALSE, GL_FALSE),
   CombinerOutputNV(GL_COMBINER1_NV, GL_RGB, GL_PRIMARY_COLOR_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_NONE, GL_NONE, GL_FALSE, GL_FALSE, GL_FALSE),
   CombinerInputNV(GL_COMBINER1_NV, GL_ALPHA, GL_VARIABLE_A_NV, GL_PRIMARY_COLOR_NV, GL_UNSIGNED_IDENTITY_NV, GL_BLUE),
   CombinerInputNV(GL_COMBINER1_NV, GL_ALPHA, GL_VARIABLE_B_NV, GL_PRIMARY_COLOR_NV, GL_UNSIGNED_IDENTITY_NV, GL_BLUE),
   CombinerOutputNV(GL_COMBINER1_NV, GL_ALPHA, GL_PRIMARY_COLOR_NV, GL_DISCARD_NV, GL_DISCARD_NV, GL_SCALE_BY_TWO_NV, GL_BIAS_BY_NEGATIVE_ONE_HALF_NV, GL_FALSE, GL_FALSE, GL_FALSE),
   FinalCombinerInputNV(GL_VARIABLE_D_NV, GL_PRIMARY_COLOR_NV, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_A_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_B_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_C_NV, GL_ZERO, GL_UNSIGNED_IDENTITY_NV, GL_RGB),
   FinalCombinerInputNV(GL_VARIABLE_G_NV, GL_PRIMARY_COLOR_NV, GL_UNSIGNED_IDENTITY_NV, GL_ALPHA),
};
/* fixture passes (end) */

static unsigned run_calls(nvr_state *s, const call_t *c, int n, const float *ccc)
{
   unsigned e, first = NVR_NO_ERROR;
   int i;
   for (i = 0; i < n; i++) {
      const unsigned *a = c[i].a;
      switch (c[i].fn) {
      case FN_I:
         e = nvr_parameteri(s, a[0], (int) a[1]);
         break;
      case FN_FV:
         e = nvr_parameterfv(s, a[0], ccc);
         break;
      case FN_IN:
         e = nvr_combiner_input(s, a[0], a[1], a[2], a[3], a[4], a[5]);
         break;
      case FN_OUT:
         e = nvr_combiner_output(s, a[0], a[1], a[2], a[3], a[4], a[5], a[6], (int) a[7],
                                 (int) a[8], (int) a[9]);
         break;
      default:
         e = nvr_final_input(s, a[0], a[1], a[2], a[3]);
         break;
      }
      if (e != NVR_NO_ERROR && first == NVR_NO_ERROR)
         first = e;
   }
   return first;
}
#define RUN_PASS(s, p, ccc) run_calls((s), (p), (int) (sizeof(p) / sizeof((p)[0])), (ccc))

/* tangent space: the normal map texel (TEXTURE1) holds N = +Z, the
 * normalisation cube texel (TEXTURE0) holds H = (sin t, 0, cos t); both as
 * (v + 1) / 2, which EXPAND_NORMAL undoes */
static nvr_frag frag_angle(double deg)
{
   nvr_frag f = frag_plain();
   double t = deg * 3.14159265358979323846 / 180.0;
   f.tex_enabled[0] = f.tex_enabled[1] = 1;
   f.tex[1][0] = 0.5f; f.tex[1][1] = 0.5f; f.tex[1][2] = 1.0f; f.tex[1][3] = 1.0f;
   f.tex[0][0] = (float) ((sin(t) + 1.0) / 2.0);
   f.tex[0][1] = 0.5f;
   f.tex[0][2] = (float) ((cos(t) + 1.0) / 2.0);
   f.tex[0][3] = 1.0f;
   return f;
}

/* the old (bias after scale) reading of P4 in closed form */
static double f_bias_after_scale(double x)
{
   double p = fmin(fmax(2.0 * x - 0.5, -1.0), 1.0);
   double q = fmax(0.0, p) * fmax(0.0, p);
   return fmax(0.0, fmin(fmax(2.0 * q - 0.5, -1.0), 1.0));
}

TEST(t_p4_specular_f)
{
   /* design 3.3: F at the angles it tabulates, 3 decimals */
   static const struct { double deg; float f; } k[] = {
      { 0.0, 1.0f }, { 5.0, 0.970f }, { 10.0, 0.880f }, { 15.0, 0.737f },
      { 20.0, 0.547f }, { 21.1, 0.5f }, { 25.0, 0.321f }, { 30.0, 0.072f },
      { 31.4, 0.0f } };
   static const double beyond[] = { 32.0, 40.0, 60.0, 90.0, 120.0, 180.0 };
   nvr_state s;
   unsigned i;
   float out[4];
   nvr_init(&s);
   CHECK_EQ_U(RUN_PASS(&s, PASS_P4, NULL), NVR_NO_ERROR);
   for (i = 0; i < sizeof k / sizeof k[0]; i++) {
      nvr_frag f = frag_angle(k[i].deg);
      double x = cos(k[i].deg * 3.14159265358979323846 / 180.0);
      double closed = fmax(0.0, 8.0 * x * x - 8.0 * x + 1.0);
      double p = fmax(0.0, 2.0 * x - 1.0);
      CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
      CHECK_NEAR(out[3], k[i].f, 6e-4f);                  /* the design's table */
      CHECK_NEAR(out[3], (float) (x > 0.8536 ? closed : 0.0), 2e-5f);
      CHECK(near3(out, (float) p, (float) p, (float) p) || fabs(p - out[0]) < 2e-5,
            "P4 colour = max(0, 2x - 1)");
      if (k[i].deg >= 10.0 && k[i].deg <= 31.4)
         CHECK(fabsf(out[3] - (float) f_bias_after_scale(x)) > 0.1f, "old: bias after scale");
   }
   for (i = 0; i < sizeof beyond / sizeof beyond[0]; i++) {
      nvr_frag f = frag_angle(beyond[i]);
      CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
      CHECK_NEAR(out[3], 0.0f, 0.0f);
   }
}

TEST(t_fixture_passes_in_code_order)
{
   /* A, P1, P2, P4 run in the fixture's order on one state: every call is
    * legal, and each pass computes what design section 2 says it does */
   static const float ambient[4] = { 0.5f, 0.5f, 1.0f, 1.0f };   /* +Z */
   nvr_state s;
   nvr_frag f = frag_angle(20.0);
   float out[4];
   double x = cos(20.0 * 3.14159265358979323846 / 180.0);
   nvr_init(&s);
   f.tex[1][3] = 0.5f;        /* the normal map's alpha */
   f.tex[0][3] = 0.75f;
   /* A: alpha = max(0, N.ambient) x TEXTURE1.a, here (+Z . H) x 1/2 */
   CHECK_EQ_U(RUN_PASS(&s, PASS_A, ambient), NVR_NO_ERROR);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK(near3(out, 0.0f, 0.0f, 0.0f), "A: no colour");
   CHECK_NEAR(out[3], (float) (x * 0.5), 2e-5f);
   CHECK(fabsf(out[3] - (float) x) > 0.1f, "old: TEXTURE1.a ignored");
   /* P1: alpha = TEXTURE0.a */
   CHECK_EQ_U(RUN_PASS(&s, PASS_P1, NULL), NVR_NO_ERROR);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NEAR(out[3], 0.75f, TOL);
   CHECK(near3(out, 0.0f, 0.0f, 0.0f), "P1: no colour");
   /* P2: alpha = max(0, N.L) from SPARE0's blue (the dot, replicated) */
   CHECK_EQ_U(RUN_PASS(&s, PASS_P2, NULL), NVR_NO_ERROR);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NEAR(out[3], (float) x, 2e-5f);
   CHECK(near3(out, 0.0f, 0.0f, 0.0f), "P2: final A-D still P1's zeros");
   /* P4 after the others = P4 alone */
   CHECK_EQ_U(RUN_PASS(&s, PASS_P4, NULL), NVR_NO_ERROR);
   CHECK_EQ_I(nvr_eval(&s, &f, out), 0);
   CHECK_NEAR(out[3], 0.547f, 6e-4f);
   CHECK(fabsf(out[3] - 1.0f) > 0.1f, "old (bias after scale): 1");
   /* old value for P2 alone on the initial final combiner (no P1 before it):
    * the colour is dot + secondary; at 60 degrees 0.5 + 0.1 */
   {
      nvr_state p2only;
      nvr_frag f60 = frag_angle(60.0);
      float o2[4];
      nvr_init(&p2only);
      CHECK_EQ_U(RUN_PASS(&p2only, PASS_P2, NULL), NVR_NO_ERROR);
      CHECK_EQ_I(nvr_eval(&p2only, &f60, o2), 0);
      CHECK(near3(o2, 0.6f, 0.6f, 0.6f) || fabsf(o2[0] - 0.6f) < 2e-5f,
            "P2 alone: dot + secondary");
      CHECK_NEAR(o2[3], 0.5f, 2e-5f);
      CHECK(!near3(o2, 0.0f, 0.0f, 0.0f), "P2 depends on P1's final A-D");
   }
}

MUNIT_MAIN("nvref (NV_register_combiners reference, design S0b)",
   RUN(t_mappings_table4);
   RUN(t_scale_bias_order_and_clamp);
   RUN(t_dot_products);
   RUN(t_dot_then_sum_interpretation);
   RUN(t_mux_sense_and_incoming_spare0);
   RUN(t_portions_read_the_incoming_set);
   RUN(t_general_component_usage);
   RUN(t_number_of_stages);
   RUN(t_final_combiner_formula);
   RUN(t_final_pseudo_registers);
   RUN(t_register_set_table1);
   RUN(t_texel_table2);
   RUN(t_initial_state_tables5_6);
   RUN(t_undefined_reads_show);
   RUN(t_setter_errors);
   RUN(t_p4_specular_f);
   RUN(t_fixture_passes_in_code_order);
)
