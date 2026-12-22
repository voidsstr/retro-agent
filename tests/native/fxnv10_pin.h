/* fxnv10.h - [retro3dfx 0.1.107-nv10] GL_NV_register_combiners for DOOM 3's
 * NV10 back end, step S1: the state, its validation, its queries and the
 * switch. Our own code (MIT, like the rest of the ICD); the design is
 * retro-agent voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md
 * (sections 5.1-5.3, 5.5 and 7, Appendix A).
 *
 * Pure C - no Mesa, no Glide, no OpenGL header - so a host test compiles this
 * file as it is (retro-agent tests/native/fxnv10_pin.h, a verbatim copy, and
 * tests/native/test_icd_nv10_state.c). Mesa core keeps the per-context state
 * in the struct below (main/mtypes.h, GLcontext.NVCombine) and its entry
 * points (main/nvcombine.c) are thin: the extension check, the Begin/End
 * check, then the functions here, so every rule of the spec lives in one place.
 *
 * The switch, RETROGL_NV10, read once (fxsetup.c fxDoom3ReadSwitches):
 *   unset, "0", "off"     not advertised, and no entry point installed: the ICD
 *                         is 0.1.105's (the 13 dispatch slots stay Mesa's no-op,
 *                         the extension string is byte for byte the same)
 *   "flat"                advertised (S4 will draw P4 with the true lobe)
 *   "ratio"               advertised (S5: the lobe set and the ratio palette)
 *   "fold"                advertised (P4 not drawn, F folded into P5)
 *   "nospec"              advertised (P4 and P5 add nothing)
 *   "1", "on"             the mode the .124 gate picks: "flat" until then
 *   anything else         logged as unknown, and off (fxdm_offon's rule)
 * The blanks around the value are ignored and any case is read. Until S2-S5
 * land, every mode draws alike: no classifier exists, so every draw under
 * combiners takes the defined fallback (fxnv_s1_fallback below).
 *
 * The extension is advertised only when the switch names a mode AND the
 * process is inside RETROGL_EMULATE's scope AND cube maps AND DOT3 are
 * advertised (fxnv10_advertise). Set but not advertised, the entry points are
 * installed and every call raises INVALID_OPERATION and changes nothing.
 *
 * The limit is 2 general combiners, as on NV1x hardware. NUM_GENERAL_COMBINERS
 * equal to the limit is ACCEPTED: the spec's error text rejects a value "greater
 * than or equal to" MAX_GENERAL_COMBINERS_NV, which would reject 2 - but NV1x
 * drivers accept it, and DOOM 3 sets 2 in P4 and the ambient pass.
 *
 * A setter is called twice by the core for a real change: once with commit = 0
 * (validate; *changed says whether the call would change anything), then -
 * only if it would, after the vertices are flushed - with commit = 1 (store and
 * bump the serial). A call that changes nothing returns before any flush:
 * DOOM 3 re-issues its whole program on every pass. */
#ifndef FXNV10_H
#define FXNV10_H

#include <stddef.h>   /* offsetof */

/* GL_NV_register_combiners (Appendix A) */
#define FXNV_REGISTER_COMBINERS              0x8522u
#define FXNV_VARIABLE_A                      0x8523u
#define FXNV_VARIABLE_B                      0x8524u
#define FXNV_VARIABLE_C                      0x8525u
#define FXNV_VARIABLE_D                      0x8526u
#define FXNV_VARIABLE_E                      0x8527u
#define FXNV_VARIABLE_F                      0x8528u
#define FXNV_VARIABLE_G                      0x8529u
#define FXNV_CONSTANT_COLOR0                 0x852Au
#define FXNV_CONSTANT_COLOR1                 0x852Bu
#define FXNV_PRIMARY_COLOR                   0x852Cu
#define FXNV_SECONDARY_COLOR                 0x852Du
#define FXNV_SPARE0                          0x852Eu
#define FXNV_SPARE1                          0x852Fu
#define FXNV_DISCARD                         0x8530u
#define FXNV_E_TIMES_F                       0x8531u
#define FXNV_SPARE0_PLUS_SECONDARY_COLOR     0x8532u
#define FXNV_UNSIGNED_IDENTITY               0x8536u
#define FXNV_UNSIGNED_INVERT                 0x8537u
#define FXNV_EXPAND_NORMAL                   0x8538u
#define FXNV_EXPAND_NEGATE                   0x8539u
#define FXNV_HALF_BIAS_NORMAL                0x853Au
#define FXNV_HALF_BIAS_NEGATE                0x853Bu
#define FXNV_SIGNED_IDENTITY                 0x853Cu
#define FXNV_SIGNED_NEGATE                   0x853Du
#define FXNV_SCALE_BY_TWO                    0x853Eu
#define FXNV_SCALE_BY_FOUR                   0x853Fu
#define FXNV_SCALE_BY_ONE_HALF               0x8540u
#define FXNV_BIAS_BY_NEGATIVE_ONE_HALF       0x8541u
#define FXNV_COMBINER_INPUT                  0x8542u
#define FXNV_COMBINER_MAPPING                0x8543u
#define FXNV_COMBINER_COMPONENT_USAGE        0x8544u
#define FXNV_COMBINER_AB_DOT_PRODUCT         0x8545u
#define FXNV_COMBINER_CD_DOT_PRODUCT         0x8546u
#define FXNV_COMBINER_MUX_SUM                0x8547u
#define FXNV_COMBINER_SCALE                  0x8548u
#define FXNV_COMBINER_BIAS                   0x8549u
#define FXNV_COMBINER_AB_OUTPUT              0x854Au
#define FXNV_COMBINER_CD_OUTPUT              0x854Bu
#define FXNV_COMBINER_SUM_OUTPUT             0x854Cu
#define FXNV_MAX_GENERAL_COMBINERS           0x854Du
#define FXNV_NUM_GENERAL_COMBINERS           0x854Eu
#define FXNV_COLOR_SUM_CLAMP                 0x854Fu
#define FXNV_COMBINER0                       0x8550u
#define FXNV_COMBINER7                       0x8557u

/* the core GL enums it reads */
#define FXNV_GL_ZERO        0x0000u
#define FXNV_GL_NONE        0x0000u   /* scale and bias "none" */
#define FXNV_GL_FOG         0x0B60u
#define FXNV_GL_BLUE        0x1905u
#define FXNV_GL_ALPHA       0x1906u
#define FXNV_GL_RGB         0x1907u
#define FXNV_GL_TEXTURE0    0x84C0u

/* results: FXNV_OK, or the GL error to raise (nothing changed) */
#define FXNV_OK                 0x0000u
#define FXNV_INVALID_ENUM       0x0500u
#define FXNV_INVALID_VALUE      0x0501u
#define FXNV_INVALID_OPERATION  0x0502u

/* NV1x: two general combiners */
#define FXNV_MAX_GENERAL 2

/* RETROGL_NV10 (fxnv10_mode) */
#define FXNV_OFF    0
#define FXNV_FLAT   1
#define FXNV_RATIO  2
#define FXNV_FOLD   3
#define FXNV_NOSPEC 4

/* The state. Every member is 4 bytes wide - no padding anywhere - and a
 * stored float is never -0.0 or NaN (fxnv_clampf), so two states are equal
 * exactly when their bytes are; the serial is the LAST member, and fxnv_same()
 * compares everything before it. */
struct fxnv_input {
   unsigned int input;      /* a register: GL_ZERO, PRIMARY_COLOR_NV, TEXTUREi_ARB, ... */
   unsigned int mapping;    /* UNSIGNED_IDENTITY_NV ... SIGNED_NEGATE_NV */
   unsigned int usage;      /* GL_RGB, GL_ALPHA or GL_BLUE */
};

struct fxnv_portion {
   struct fxnv_input in[4]; /* A, B, C, D */
   unsigned int ab, cd, sum;     /* output registers; DISCARD_NV = none */
   unsigned int scale, bias;     /* GL_NONE, SCALE_BY_*_NV; GL_NONE, BIAS_BY_NEGATIVE_ONE_HALF_NV */
   unsigned int abDot, cdDot, muxSum;   /* 0 or 1 */
};

struct fxnv_state {
   unsigned int enabled;         /* glEnable(GL_REGISTER_COMBINERS_NV) */
   unsigned int colorSumClamp;   /* COLOR_SUM_CLAMP_NV, 0 or 1 */
   int numGeneral;               /* NUM_GENERAL_COMBINERS_NV, 1..FXNV_MAX_GENERAL */
   float c0[4], c1[4];           /* CONSTANT_COLOR0/1_NV, each clamped to [0, 1] */
   struct fxnv_portion stage[FXNV_MAX_GENERAL][2];   /* [stage][0 = RGB, 1 = alpha] */
   struct fxnv_input fin[7];     /* the final combiner's A..G */
   unsigned int serial;          /* bumped by every real change; LAST member */
};

/* ---- the initial state: the spec's state table ---------------------------- */

static __inline void
fxnv_set_in(struct fxnv_input *i, unsigned int input, unsigned int mapping, unsigned int usage)
{
   i->input = input;
   i->mapping = mapping;
   i->usage = usage;
}

/* The spec's initial state; the serial is kept (0 for a new state). General
 * combiner inputs: A = PRIMARY_COLOR id, B = ZERO inv, C = D = ZERO id, with
 * the portion's own component; outputs DISCARD, DISCARD, sum to SPARE0, no
 * scale, no bias, no dot, no mux. Final: A = FOG alpha, B = SPARE0 +
 * SECONDARY, C = FOG RGB, D = E = F = ZERO, G = SPARE0 alpha; one general
 * combiner, constants 0, disabled, and the colour-sum clamp ON - the spec's
 * New State table gives COLOR_SUM_CLAMP_NV the initial value True. */
static __inline void
fxnv_init(struct fxnv_state *s)
{
   unsigned int serial = s->serial;
   int st, po, k;

   s->enabled = 0u;
   s->colorSumClamp = 1u;
   s->numGeneral = 1;
   for (k = 0; k < 4; k++) {
      s->c0[k] = 0.0f;
      s->c1[k] = 0.0f;
   }
   for (st = 0; st < FXNV_MAX_GENERAL; st++)
      for (po = 0; po < 2; po++) {
         struct fxnv_portion *p = &s->stage[st][po];
         unsigned int u = po ? FXNV_GL_ALPHA : FXNV_GL_RGB;
         fxnv_set_in(&p->in[0], FXNV_PRIMARY_COLOR, FXNV_UNSIGNED_IDENTITY, u);
         fxnv_set_in(&p->in[1], FXNV_GL_ZERO, FXNV_UNSIGNED_INVERT, u);
         fxnv_set_in(&p->in[2], FXNV_GL_ZERO, FXNV_UNSIGNED_IDENTITY, u);
         fxnv_set_in(&p->in[3], FXNV_GL_ZERO, FXNV_UNSIGNED_IDENTITY, u);
         p->ab = FXNV_DISCARD;
         p->cd = FXNV_DISCARD;
         p->sum = FXNV_SPARE0;
         p->scale = FXNV_GL_NONE;
         p->bias = FXNV_GL_NONE;
         p->abDot = 0u;
         p->cdDot = 0u;
         p->muxSum = 0u;
      }
   fxnv_set_in(&s->fin[0], FXNV_GL_FOG, FXNV_UNSIGNED_IDENTITY, FXNV_GL_ALPHA);
   fxnv_set_in(&s->fin[1], FXNV_SPARE0_PLUS_SECONDARY_COLOR, FXNV_UNSIGNED_IDENTITY, FXNV_GL_RGB);
   fxnv_set_in(&s->fin[2], FXNV_GL_FOG, FXNV_UNSIGNED_IDENTITY, FXNV_GL_RGB);
   for (k = 3; k < 6; k++)
      fxnv_set_in(&s->fin[k], FXNV_GL_ZERO, FXNV_UNSIGNED_IDENTITY, FXNV_GL_RGB);
   fxnv_set_in(&s->fin[6], FXNV_SPARE0, FXNV_UNSIGNED_IDENTITY, FXNV_GL_ALPHA);
   s->serial = serial;
}

/* ---- the tables ------------------------------------------------------------- */

/* COMBINERi_NV -> i for i < FXNV_MAX_GENERAL; -1 for anything else (COMBINER2-7
 * name stages this implementation does not have: INVALID_ENUM) */
static __inline int
fxnv_stage_index(unsigned int stage)
{
   if (stage >= FXNV_COMBINER0 && stage < FXNV_COMBINER0 + FXNV_MAX_GENERAL)
      return (int) (stage - FXNV_COMBINER0);
   return -1;
}

/* GL_RGB -> 0, GL_ALPHA -> 1, else -1 */
static __inline int
fxnv_portion_index(unsigned int portion)
{
   if (portion == FXNV_GL_RGB)
      return 0;
   if (portion == FXNV_GL_ALPHA)
      return 1;
   return -1;
}

/* VARIABLE_A..D -> 0..3 for a general combiner; A..G -> 0..6 for the final */
static __inline int
fxnv_variable_index(unsigned int variable, int final)
{
   unsigned int last = final ? FXNV_VARIABLE_G : FXNV_VARIABLE_D;
   if (variable >= FXNV_VARIABLE_A && variable <= last)
      return (int) (variable - FXNV_VARIABLE_A);
   return -1;
}

/* the eight input mappings (a general combiner takes any; the final combiner
 * only the two unsigned ones: its arithmetic is unsigned) */
static __inline int
fxnv_is_mapping(unsigned int m, int final)
{
   if (final)
      return m == FXNV_UNSIGNED_IDENTITY || m == FXNV_UNSIGNED_INVERT;
   return m >= FXNV_UNSIGNED_IDENTITY && m <= FXNV_SIGNED_NEGATE;
}

static __inline int
fxnv_is_texture(unsigned int r, int nunits)
{
   return r >= FXNV_GL_TEXTURE0 && r < FXNV_GL_TEXTURE0 + (unsigned int) (nunits > 0 ? nunits : 0);
}

/* a register an input may read: ZERO, the two constants, FOG, the primary and
 * secondary colours, the two spares, TEXTUREi_ARB (i < nunits); the final
 * combiner also E_TIMES_F_NV and SPARE0_PLUS_SECONDARY_COLOR_NV */
static __inline int
fxnv_is_input_reg(unsigned int r, int nunits, int final)
{
   switch (r) {
   case FXNV_GL_ZERO:
   case FXNV_CONSTANT_COLOR0:
   case FXNV_CONSTANT_COLOR1:
   case FXNV_GL_FOG:
   case FXNV_PRIMARY_COLOR:
   case FXNV_SECONDARY_COLOR:
   case FXNV_SPARE0:
   case FXNV_SPARE1:
      return 1;
   case FXNV_E_TIMES_F:
   case FXNV_SPARE0_PLUS_SECONDARY_COLOR:
      return final;
   default:
      return fxnv_is_texture(r, nunits);
   }
}

/* a register a general combiner may write: DISCARD_NV, the primary and
 * secondary colours, the two spares, TEXTUREi_ARB (i < nunits) */
static __inline int
fxnv_is_output_reg(unsigned int r, int nunits)
{
   switch (r) {
   case FXNV_DISCARD:
   case FXNV_PRIMARY_COLOR:
   case FXNV_SECONDARY_COLOR:
   case FXNV_SPARE0:
   case FXNV_SPARE1:
      return 1;
   default:
      return fxnv_is_texture(r, nunits);
   }
}

/* a float's bits (the tests below read them, not float compares: the ICD is
 * built with -ffast-math, under which the compiler may assume no NaN) */
static __inline unsigned int
fxnv_fbits(float v)
{
   union { float f; unsigned int u; } b;
   b.f = v;
   return b.u;
}

/* a colour constant as stored: clamped to [0, 1]; a NaN and -0.0 are +0.0,
 * so a stored constant is never -0.0 or a NaN (fxnv_same compares bytes) */
static __inline float
fxnv_clampf(float v)
{
   unsigned int u = fxnv_fbits(v);
   if (u >= 0x80000000u)      /* negative, -0.0, a NaN with the sign bit */
      return 0.0f;
   if (u > 0x7F800000u)       /* a NaN */
      return 0.0f;
   if (u >= 0x3F800000u)      /* 1.0 and above, +infinity */
      return 1.0f;
   return v;
}

/* NUM_GENERAL_COMBINERS_NV from a float: rounded to the nearest integer, a
 * half away from zero (GL's rule for an integer state given as a float); -1
 * for a NaN, an infinity or a value out of range, which the caller rejects.
 * The rounding is decided on the float itself: (int) (v + 0.5f) took
 * 0.49999997 (0x1.fffffep-2, nearest integer 0) to 1, because the float add
 * itself rounds up to 1.0. v - (int) v is exact, so the test below is too. */
static __inline int
fxnv_round_count(float v)
{
   int n;
   if ((fxnv_fbits(v) & 0x7F800000u) == 0x7F800000u)
      return -1;
   if (v <= -1000.0f || v >= 1000.0f)
      return -1;
   n = (int) v;                 /* towards zero */
   if (v >= 0.0f) {
      if (v - (float) n >= 0.5f)
         n++;
   }
   else if ((float) n - v >= 0.5f)
      n--;
   return n;
}

/* ---- the setters ------------------------------------------------------------ */

/* glCombinerParameter{f,i}{,v}NV. `vec` = 1 for the fv/iv forms, whose
 * CONSTANT_COLOR0/1_NV take four values from v[0..3]; the scalar forms take
 * NUM_GENERAL_COMBINERS_NV and COLOR_SUM_CLAMP_NV only (v[0]). The integer
 * forms reach this with their values already converted (a colour as GL's
 * INT_TO_FLOAT, a count or a flag as the integer's float value). */
static __inline unsigned int
fxnv_set_param(struct fxnv_state *s, unsigned int pname, const float *v, int vec,
               int commit, int *changed)
{
   *changed = 0;
   switch (pname) {
   case FXNV_NUM_GENERAL_COMBINERS: {
      int n = fxnv_round_count(v[0]);
      if (n < 1 || n > FXNV_MAX_GENERAL)
         return FXNV_INVALID_VALUE;
      *changed = n != s->numGeneral;
      if (commit && *changed) {
         s->numGeneral = n;
         s->serial++;
      }
      return FXNV_OK;
   }
   case FXNV_COLOR_SUM_CLAMP: {
      unsigned int b = v[0] != 0.0f ? 1u : 0u;
      *changed = b != s->colorSumClamp;
      if (commit && *changed) {
         s->colorSumClamp = b;
         s->serial++;
      }
      return FXNV_OK;
   }
   case FXNV_CONSTANT_COLOR0:
   case FXNV_CONSTANT_COLOR1: {
      float *c = pname == FXNV_CONSTANT_COLOR0 ? s->c0 : s->c1;
      float n[4];
      int k;
      if (!vec)
         return FXNV_INVALID_ENUM;
      for (k = 0; k < 4; k++) {
         n[k] = fxnv_clampf(v[k]);
         if (n[k] != c[k])
            *changed = 1;
      }
      if (commit && *changed) {
         for (k = 0; k < 4; k++)
            c[k] = n[k];
         s->serial++;
      }
      return FXNV_OK;
   }
   default:
      return FXNV_INVALID_ENUM;
   }
}

/* glCombinerInputNV: the enum tests first (INVALID_ENUM), then the pairings
 * the spec forbids (INVALID_OPERATION): RGB usage on the alpha portion, BLUE
 * usage on the RGB portion, ALPHA usage of FOG */
static __inline unsigned int
fxnv_set_input(struct fxnv_state *s, int nunits, unsigned int stage, unsigned int portion,
               unsigned int variable, unsigned int input, unsigned int mapping,
               unsigned int usage, int commit, int *changed)
{
   int st = fxnv_stage_index(stage), po = fxnv_portion_index(portion);
   int va = fxnv_variable_index(variable, 0);
   struct fxnv_input *i;

   *changed = 0;
   if (st < 0 || po < 0 || va < 0 || !fxnv_is_input_reg(input, nunits, 0)
       || !fxnv_is_mapping(mapping, 0)
       || (usage != FXNV_GL_RGB && usage != FXNV_GL_ALPHA && usage != FXNV_GL_BLUE))
      return FXNV_INVALID_ENUM;
   if (po == 1 && usage == FXNV_GL_RGB)
      return FXNV_INVALID_OPERATION;
   if (po == 0 && usage == FXNV_GL_BLUE)
      return FXNV_INVALID_OPERATION;
   if (input == FXNV_GL_FOG && usage == FXNV_GL_ALPHA)
      return FXNV_INVALID_OPERATION;
   i = &s->stage[st][po].in[va];
   *changed = i->input != input || i->mapping != mapping || i->usage != usage;
   if (commit && *changed) {
      fxnv_set_in(i, input, mapping, usage);
      s->serial++;
   }
   return FXNV_OK;
}

/* glCombinerOutputNV: enums (INVALID_ENUM); dot products on the alpha portion
 * (INVALID_VALUE); scale 1/2 or 4 with bias -1/2 (INVALID_OPERATION); two of
 * ab, cd, sum naming one register other than DISCARD_NV (INVALID_OPERATION) */
static __inline unsigned int
fxnv_set_output(struct fxnv_state *s, int nunits, unsigned int stage, unsigned int portion,
                unsigned int ab, unsigned int cd, unsigned int sum, unsigned int scale,
                unsigned int bias, int abDot, int cdDot, int muxSum, int commit, int *changed)
{
   int st = fxnv_stage_index(stage), po = fxnv_portion_index(portion);
   unsigned int abd = abDot ? 1u : 0u, cdd = cdDot ? 1u : 0u, mux = muxSum ? 1u : 0u;
   struct fxnv_portion *p;

   *changed = 0;
   if (st < 0 || po < 0 || !fxnv_is_output_reg(ab, nunits) || !fxnv_is_output_reg(cd, nunits)
       || !fxnv_is_output_reg(sum, nunits)
       || (scale != FXNV_GL_NONE && scale != FXNV_SCALE_BY_TWO && scale != FXNV_SCALE_BY_FOUR
           && scale != FXNV_SCALE_BY_ONE_HALF)
       || (bias != FXNV_GL_NONE && bias != FXNV_BIAS_BY_NEGATIVE_ONE_HALF))
      return FXNV_INVALID_ENUM;
   if (po == 1 && (abd || cdd))
      return FXNV_INVALID_VALUE;
   if (bias == FXNV_BIAS_BY_NEGATIVE_ONE_HALF
       && (scale == FXNV_SCALE_BY_ONE_HALF || scale == FXNV_SCALE_BY_FOUR))
      return FXNV_INVALID_OPERATION;
   if ((ab != FXNV_DISCARD && (ab == cd || ab == sum)) || (cd != FXNV_DISCARD && cd == sum))
      return FXNV_INVALID_OPERATION;
   p = &s->stage[st][po];
   *changed = p->ab != ab || p->cd != cd || p->sum != sum || p->scale != scale
           || p->bias != bias || p->abDot != abd || p->cdDot != cdd || p->muxSum != mux;
   if (commit && *changed) {
      p->ab = ab;
      p->cd = cd;
      p->sum = sum;
      p->scale = scale;
      p->bias = bias;
      p->abDot = abd;
      p->cdDot = cdd;
      p->muxSum = mux;
      s->serial++;
   }
   return FXNV_OK;
}

/* glFinalCombinerInputNV: enums (INVALID_ENUM: a register, an unsigned
 * mapping, RGB / ALPHA / BLUE); then (INVALID_OPERATION) E, F or G given
 * E_TIMES_F or SPARE0_PLUS_SECONDARY_COLOR; A given SPARE0_PLUS_SECONDARY_COLOR;
 * G with RGB usage; BLUE usage on A-F; ALPHA usage of E_TIMES_F or
 * SPARE0_PLUS_SECONDARY_COLOR */
static __inline unsigned int
fxnv_set_final(struct fxnv_state *s, int nunits, unsigned int variable, unsigned int input,
               unsigned int mapping, unsigned int usage, int commit, int *changed)
{
   int va = fxnv_variable_index(variable, 1);
   int product = input == FXNV_E_TIMES_F || input == FXNV_SPARE0_PLUS_SECONDARY_COLOR;
   struct fxnv_input *i;

   *changed = 0;
   if (va < 0 || !fxnv_is_input_reg(input, nunits, 1) || !fxnv_is_mapping(mapping, 1)
       || (usage != FXNV_GL_RGB && usage != FXNV_GL_ALPHA && usage != FXNV_GL_BLUE))
      return FXNV_INVALID_ENUM;
   if (va >= 4 && product)
      return FXNV_INVALID_OPERATION;
   if (va == 0 && input == FXNV_SPARE0_PLUS_SECONDARY_COLOR)
      return FXNV_INVALID_OPERATION;
   if (va == 6 && usage == FXNV_GL_RGB)
      return FXNV_INVALID_OPERATION;
   if (va < 6 && usage == FXNV_GL_BLUE)
      return FXNV_INVALID_OPERATION;
   if (product && usage == FXNV_GL_ALPHA)
      return FXNV_INVALID_OPERATION;
   i = &s->fin[va];
   *changed = i->input != input || i->mapping != mapping || i->usage != usage;
   if (commit && *changed) {
      fxnv_set_in(i, input, mapping, usage);
      s->serial++;
   }
   return FXNV_OK;
}

/* glEnable / glDisable(GL_REGISTER_COMBINERS_NV) once the extension is known
 * to be on: 1 when that changes the state (the serial is bumped) */
static __inline int
fxnv_set_enable(struct fxnv_state *s, int on, int commit)
{
   unsigned int b = on ? 1u : 0u;
   if (b == s->enabled)
      return 0;
   if (commit) {
      s->enabled = b;
      s->serial++;
   }
   return 1;
}

/* ---- the queries ------------------------------------------------------------ */

static __inline unsigned int
fxnv_input_param(const struct fxnv_input *i, unsigned int pname, unsigned int *out)
{
   switch (pname) {
   case FXNV_COMBINER_INPUT:
      *out = i->input;
      return FXNV_OK;
   case FXNV_COMBINER_MAPPING:
      *out = i->mapping;
      return FXNV_OK;
   case FXNV_COMBINER_COMPONENT_USAGE:
      *out = i->usage;
      return FXNV_OK;
   default:
      return FXNV_INVALID_ENUM;
   }
}

/* glGetCombinerInputParameter{fv,iv}NV: the value, as an enum */
static __inline unsigned int
fxnv_get_input(const struct fxnv_state *s, unsigned int stage, unsigned int portion,
               unsigned int variable, unsigned int pname, unsigned int *out)
{
   int st = fxnv_stage_index(stage), po = fxnv_portion_index(portion);
   int va = fxnv_variable_index(variable, 0);
   if (st < 0 || po < 0 || va < 0)
      return FXNV_INVALID_ENUM;
   return fxnv_input_param(&s->stage[st][po].in[va], pname, out);
}

/* glGetCombinerOutputParameter{fv,iv}NV: an enum, or 0/1 for the flags */
static __inline unsigned int
fxnv_get_output(const struct fxnv_state *s, unsigned int stage, unsigned int portion,
                unsigned int pname, unsigned int *out)
{
   int st = fxnv_stage_index(stage), po = fxnv_portion_index(portion);
   const struct fxnv_portion *p;
   if (st < 0 || po < 0)
      return FXNV_INVALID_ENUM;
   p = &s->stage[st][po];
   switch (pname) {
   case FXNV_COMBINER_AB_DOT_PRODUCT: *out = p->abDot; return FXNV_OK;
   case FXNV_COMBINER_CD_DOT_PRODUCT: *out = p->cdDot; return FXNV_OK;
   case FXNV_COMBINER_MUX_SUM:        *out = p->muxSum; return FXNV_OK;
   case FXNV_COMBINER_SCALE:          *out = p->scale; return FXNV_OK;
   case FXNV_COMBINER_BIAS:           *out = p->bias; return FXNV_OK;
   case FXNV_COMBINER_AB_OUTPUT:      *out = p->ab; return FXNV_OK;
   case FXNV_COMBINER_CD_OUTPUT:      *out = p->cd; return FXNV_OK;
   case FXNV_COMBINER_SUM_OUTPUT:     *out = p->sum; return FXNV_OK;
   default:
      return FXNV_INVALID_ENUM;
   }
}

/* glGetFinalCombinerInputParameter{fv,iv}NV */
static __inline unsigned int
fxnv_get_final(const struct fxnv_state *s, unsigned int variable, unsigned int pname,
               unsigned int *out)
{
   int va = fxnv_variable_index(variable, 1);
   if (va < 0)
      return FXNV_INVALID_ENUM;
   return fxnv_input_param(&s->fin[va], pname, out);
}

/* glGet* of the six state values (main/get.c, all four forms): the number of
 * values written to out (1, or 4 for a constant colour); 0 = not one of them.
 * *color = 1 for the constants (GetIntegerv maps them as colours). */
static __inline int
fxnv_get_state(const struct fxnv_state *s, unsigned int pname, float out[4], int *color)
{
   int k;
   *color = 0;
   switch (pname) {
   case FXNV_REGISTER_COMBINERS:
      out[0] = s->enabled ? 1.0f : 0.0f;
      return 1;
   case FXNV_NUM_GENERAL_COMBINERS:
      out[0] = (float) s->numGeneral;
      return 1;
   case FXNV_COLOR_SUM_CLAMP:
      out[0] = s->colorSumClamp ? 1.0f : 0.0f;
      return 1;
   case FXNV_MAX_GENERAL_COMBINERS:
      out[0] = (float) FXNV_MAX_GENERAL;
      return 1;
   case FXNV_CONSTANT_COLOR0:
   case FXNV_CONSTANT_COLOR1:
      for (k = 0; k < 4; k++)
         out[k] = pname == FXNV_CONSTANT_COLOR0 ? s->c0[k] : s->c1[k];
      *color = 1;
      return 4;
   default:
      return 0;
   }
}

/* ---- glPushAttrib / glPopAttrib ---------------------------------------------- */

/* the same program, enable and constants (everything but the serial) */
static __inline int
fxnv_same(const struct fxnv_state *a, const struct fxnv_state *b)
{
   const unsigned char *x = (const unsigned char *) a, *y = (const unsigned char *) b;
   size_t n;
   for (n = 0; n < offsetof(struct fxnv_state, serial); n++)
      if (x[n] != y[n])
         return 0;
   return 1;
}

/* glPopAttrib(GL_TEXTURE_BIT): put the saved state back - everything but the
 * serial, which is bumped when that changed anything. 1 = it did; the caller
 * flushes BEFORE calling this with commit = 1. */
static __inline int
fxnv_restore(struct fxnv_state *s, const struct fxnv_state *saved, int commit)
{
   unsigned int serial;
   if (fxnv_same(s, saved))
      return 0;
   if (commit) {
      serial = s->serial;
      *s = *saved;
      s->serial = serial + 1u;
   }
   return 1;
}

/* ---- RETROGL_NV10, its scope, and the S1 fallback ----------------------------- */

/* 1 when e, with the blanks (space, tab) around it ignored, is the lower-case
 * word w in either case; w = "" matches an empty or all-blank value. The same
 * matcher as fxdoom3.h's fxdm_word (this header is compiled on its own). */
static __inline int
fxnv10_word(const char *e, const char *w)
{
   const char *end;

   if (!e)
      return 0;
   while (*e == ' ' || *e == '\t')
      e++;
   for (end = e; *end; end++)
      ;
   while (end > e && (end[-1] == ' ' || end[-1] == '\t'))
      end--;
   for (; *w; w++, e++) {
      char c;
      if (e == end)
         return 0;
      c = *e;
      if (c >= 'A' && c <= 'Z')
         c = (char) (c - 'A' + 'a');
      if (c != *w)
         return 0;
   }
   return e == end;
}

/* RETROGL_NV10 (NULL = unset) -> FXNV_*; *known (may be NULL) = 0 for a value
 * that is none of the words, which is FXNV_OFF */
static __inline int
fxnv10_mode(const char *e, int *known)
{
   int mode = FXNV_OFF, k = 1;

   if (!e || fxnv10_word(e, "") || fxnv10_word(e, "0") || fxnv10_word(e, "off"))
      mode = FXNV_OFF;
   else if (fxnv10_word(e, "flat") || fxnv10_word(e, "1") || fxnv10_word(e, "on"))
      mode = FXNV_FLAT;
   else if (fxnv10_word(e, "ratio"))
      mode = FXNV_RATIO;
   else if (fxnv10_word(e, "fold"))
      mode = FXNV_FOLD;
   else if (fxnv10_word(e, "nospec"))
      mode = FXNV_NOSPEC;
   else
      k = 0;
   if (known)
      *known = k;
   return mode;
}

/* the mode's name in the log (its fxcaps.h marker value) */
static __inline const char *
fxnv10_mode_name(int mode)
{
   switch (mode) {
   case FXNV_FLAT:   return "flat";
   case FXNV_RATIO:  return "ratio";
   case FXNV_FOLD:   return "fold";
   case FXNV_NOSPEC: return "nospec";
   default:          return "0";
   }
}

/* the image's file name in its path (after the last \, / or :), for the log */
static __inline const char *
fxnv10_exe_name(const char *path)
{
   const char *b = path, *p;
   if (!path)
      return "";
   for (p = path; *p; p++)
      if (*p == '\\' || *p == '/' || *p == ':')
         b = p + 1;
   return b;
}

/* the entry points are installed (main/nvcombine.c) when the switch names a
 * mode - in scope or not; unset, off or unknown leaves 0.1.105's no-op slots */
static __inline int
fxnv10_installs(int mode)
{
   return mode != FXNV_OFF;
}

/* GL_NV_register_combiners is advertised: a mode, inside RETROGL_EMULATE's
 * scope, with cube maps and DOT3 advertised */
static __inline int
fxnv10_advertise(int mode, int in_scope, int cube, int dot3)
{
   return mode != FXNV_OFF && in_scope && cube && dot3;
}

/* S1 - no classifier yet: every draw under combiners takes the defined
 * fallback of the design's section 5.5. A draw that writes R, G or B is
 * dropped (it adds nothing; counted unknown); any other - alpha only, or no
 * colour at all - is drawn untextured with source alpha 0 under the game's own
 * blend (ONE, ZERO writes 0; DST_ALPHA, ZERO gives 0; DST_ALPHA, SRC_ALPHA
 * gives 0: the light adds nothing for that surface). */
#define FXNV_S1_ZERO 1
#define FXNV_S1_DROP 2
static __inline int
fxnv_s1_fallback(int r, int g, int b)
{
   return (r || g || b) ? FXNV_S1_DROP : FXNV_S1_ZERO;
}

/* A software-fallback bit that remains under combiners is converted, never
 * taken (swrast has no combiners): 0 = keep it (none, or the render-mode bit,
 * which draws no fragments), else the fallback above. */
static __inline int
fxnv_s1_convert(unsigned int fallback, unsigned int render_mode_bit, int r, int g, int b)
{
   if (!fallback || (fallback & render_mode_bit))
      return 0;
   return fxnv_s1_fallback(r, g, b);
}

#endif /* FXNV10_H */
