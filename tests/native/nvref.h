/* nvref.h - a float reference evaluator of GL_NV_register_combiners.
 *
 * Clean-room lane (voodoo-cleanroom), DOOM 3 NV10 design
 * voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, step S0b
 * (2026-12-22). Our own code, MIT like the ICD. The semantics come from the
 * extension's specification, "NV_register_combiners" version 1.7 (NVIDIA
 * date 2007-02-01, the Khronos registry copy); section and table numbers
 * below are the spec's. The ICD's emulation (design steps S1-S5) is to be
 * checked against this file; tests/native/test_nvref.c checks this file.
 *
 * It is a REFERENCE: floats, no rounding, no hardware precision. It covers:
 *   - the register set (table NV_register_combiners.1) and the texel-to-
 *     register correspondence (table .2);
 *   - the eight input mappings (table .4);
 *   - general stages: inputs with component usage, products, replicated dot
 *     products, sum and mux, bias then scale, the [-1, 1] clamp, and the
 *     register writes (both portions read the set the stage was given);
 *   - the final combiner: A x B + (1 - A) x C + D clamped above at 1, G as
 *     alpha, E_TIMES_F and SPARE0_PLUS_SECONDARY_COLOR (with the colour-sum
 *     clamp);
 *   - the initial state (tables .5 and .6 and the "New State" table);
 *   - the setters' errors (section 3.8.12 and "Errors"). One check per call
 *     (nvr_check_*) serves the setter and nvr_state_check, so a program the
 *     spec rejects is never evaluated, however it was built.
 *
 * Undefined values (SPARE1 before a write, SPARE0's RGB, SECONDARY's alpha, a
 * disabled texture's register, SPARE0's alpha with texture 0 disabled) are
 * NaN, and the arithmetic here carries NaN through every clamp and mapping, so
 * a program that reads one shows NaN in its result.
 *
 * Where the spec disagrees with itself this file follows the reading marked
 * [I] (an interpretation, with the reason):
 *   - NUM_GENERAL_COMBINERS_NV: section 3.8.12.1 rejects values "less than
 *     one or greater than" MAX_GENERAL_COMBINERS_NV, the Errors section values
 *     "greater or equal to" it. This file accepts 1..MAX (2 on NV1x): the
 *     section text, and the design (5.3). DOOM 3 sets 2. Through
 *     CombinerParameterfvNV the value is rounded to the nearest integer (a
 *     half up), and NaN, an infinity or a value rounding outside 1..MAX is
 *     refused before any conversion (see nvr_parameterfv).
 *   - The FOG register's alpha with fog disabled: section 3.8.12.2 says one,
 *     the revision history (2000-04-04) says zero. One is what lets the
 *     initial final combiner pass a colour through unfogged; this file uses
 *     one.
 *   - A sum or mux next to a dot product: the formulas define the sum and mux
 *     from the component products (gcc5 = gcc1 + gcc3), text written while that
 *     combination was an error; the 2003-09-30 revision deleted the error so
 *     that dot product outputs can be summed. This file sums (and muxes) the
 *     AB and CD results the stage computes, dot or product. No DOOM 3 program
 *     sums a dot product.
 *   - A final-combiner mapping other than UNSIGNED_IDENTITY / UNSIGNED_INVERT,
 *     and every other token outside a parameter's list: INVALID_ENUM, the GL
 *     convention (the Errors section names no error for them).
 *
 * Not modelled: CombinerParameterfNV / ivNV (DOOM 3 calls fv and i), the
 * getters, the ARB_color_buffer_float interaction, which texture formats a
 * unit may hold, and the texture formats of NV_texture_shader.
 */
#ifndef NVREF_H
#define NVREF_H

#include <math.h>
#include <string.h>

/* tokens (the spec's "New Tokens"; design Appendix A) */
#define NVR_REGISTER_COMBINERS        0x8522u
#define NVR_VARIABLE_A                0x8523u   /* .. VARIABLE_G = 0x8529 */
#define NVR_VARIABLE_G                0x8529u
#define NVR_CONSTANT_COLOR0           0x852Au
#define NVR_CONSTANT_COLOR1           0x852Bu
#define NVR_PRIMARY_COLOR             0x852Cu
#define NVR_SECONDARY_COLOR           0x852Du
#define NVR_SPARE0                    0x852Eu
#define NVR_SPARE1                    0x852Fu
#define NVR_DISCARD                   0x8530u
#define NVR_E_TIMES_F                 0x8531u
#define NVR_SPARE0_PLUS_SECONDARY     0x8532u
#define NVR_UNSIGNED_IDENTITY         0x8536u
#define NVR_UNSIGNED_INVERT           0x8537u
#define NVR_EXPAND_NORMAL             0x8538u
#define NVR_EXPAND_NEGATE             0x8539u
#define NVR_HALF_BIAS_NORMAL          0x853Au
#define NVR_HALF_BIAS_NEGATE          0x853Bu
#define NVR_SIGNED_IDENTITY           0x853Cu
#define NVR_SIGNED_NEGATE             0x853Du
#define NVR_SCALE_BY_TWO              0x853Eu
#define NVR_SCALE_BY_FOUR             0x853Fu
#define NVR_SCALE_BY_ONE_HALF         0x8540u
#define NVR_BIAS_BY_NEGATIVE_ONE_HALF 0x8541u
#define NVR_MAX_GENERAL_COMBINERS     0x854Du
#define NVR_NUM_GENERAL_COMBINERS     0x854Eu
#define NVR_COLOR_SUM_CLAMP           0x854Fu
#define NVR_COMBINER0                 0x8550u
#define NVR_TEXTURE0                  0x84C0u
#define NVR_FOG                       0x0B60u
#define NVR_ZERO                      0x0000u
#define NVR_NONE                      0x0000u
#define NVR_RGB                       0x1907u
#define NVR_ALPHA                     0x1906u
#define NVR_BLUE                      0x1905u
#define NVR_RGBA                      0x1908u
#define NVR_LUMINANCE                 0x1909u
#define NVR_LUMINANCE_ALPHA           0x190Au
#define NVR_INTENSITY                 0x8049u

/* GL errors (0 = none) */
#define NVR_NO_ERROR                  0x0000u
#define NVR_INVALID_ENUM              0x0500u
#define NVR_INVALID_VALUE             0x0501u
#define NVR_INVALID_OPERATION         0x0502u

#define NVR_MAX_GENERAL 2      /* MAX_GENERAL_COMBINERS_NV on NV1x */
#define NVR_MAX_TEX     4      /* TEXTURE0_ARB .. TEXTURE3_ARB */

/* the register set, by index */
enum {
   NVR_R_ZERO, NVR_R_C0, NVR_R_C1, NVR_R_FOG, NVR_R_PRIMARY, NVR_R_SECONDARY,
   NVR_R_SPARE0, NVR_R_SPARE1, NVR_R_TEX0,
   NVR_NREG = NVR_R_TEX0 + NVR_MAX_TEX
};

typedef struct { unsigned input, mapping, usage; } nvr_input_t;

typedef struct {
   unsigned ab, cd, sum, scale, bias;
   int ab_dot, cd_dot, mux;
} nvr_output_t;

typedef struct {
   int num_general;                          /* ngc */
   int color_sum_clamp;                      /* csc */
   float ccc[2][4];                          /* CONSTANT_COLOR0/1, in [0, 1] */
   nvr_input_t in[NVR_MAX_GENERAL][2][4];    /* [stage][0 RGB, 1 alpha][A..D] */
   nvr_output_t out[NVR_MAX_GENERAL][2];     /* [stage][0 RGB, 1 alpha] */
   nvr_input_t fin[7];                       /* final A..G */
} nvr_state;

/* one fragment's inputs to the register set (table .1) */
typedef struct {
   float primary[4];                 /* cpri */
   float secondary[3];               /* csec RGB; its alpha is undefined */
   float fog_color[3];               /* Cf */
   float fog_factor;                 /* used when fog is enabled */
   int fog_enabled;
   float tex[NVR_MAX_TEX][4];        /* the filtered texel as a register (table .2) */
   int tex_enabled[NVR_MAX_TEX];
} nvr_frag;

/* --- arithmetic that carries NaN (undefined) through ---------------------- */

static inline int nvr_isnan(float x) { return x != x; }

static inline float nvr_max0(float e)
{
   if (nvr_isnan(e))
      return e;
   return e > 0.0f ? e : 0.0f;
}

static inline float nvr_clampf(float e, float lo, float hi)
{
   if (nvr_isnan(e))
      return e;
   return e < lo ? lo : (e > hi ? hi : e);
}

static inline int nvr_is_mapping(unsigned m)
{
   return m >= NVR_UNSIGNED_IDENTITY && m <= NVR_SIGNED_NEGATE;
}

/* table NV_register_combiners.4; NaN for a token that is not a mapping */
static inline float nvr_map(unsigned mapping, float e)
{
   switch (mapping) {
   case NVR_UNSIGNED_IDENTITY: return nvr_max0(e);
   case NVR_UNSIGNED_INVERT:   return 1.0f - nvr_clampf(e, 0.0f, 1.0f);
   case NVR_EXPAND_NORMAL:     return 2.0f * nvr_max0(e) - 1.0f;
   case NVR_EXPAND_NEGATE:     return -2.0f * nvr_max0(e) + 1.0f;
   case NVR_HALF_BIAS_NORMAL:  return nvr_max0(e) - 0.5f;
   case NVR_HALF_BIAS_NEGATE:  return -nvr_max0(e) + 0.5f;
   case NVR_SIGNED_IDENTITY:   return e;
   case NVR_SIGNED_NEGATE:     return -e;
   }
   return NAN;
}

/* register token -> NVR_R_* (table .1), -1 if not a register */
static inline int nvr_reg_index(unsigned e)
{
   switch (e) {
   case NVR_ZERO:            return NVR_R_ZERO;
   case NVR_CONSTANT_COLOR0: return NVR_R_C0;
   case NVR_CONSTANT_COLOR1: return NVR_R_C1;
   case NVR_FOG:             return NVR_R_FOG;
   case NVR_PRIMARY_COLOR:   return NVR_R_PRIMARY;
   case NVR_SECONDARY_COLOR: return NVR_R_SECONDARY;
   case NVR_SPARE0:          return NVR_R_SPARE0;
   case NVR_SPARE1:          return NVR_R_SPARE1;
   }
   if (e >= NVR_TEXTURE0 && e < NVR_TEXTURE0 + NVR_MAX_TEX)
      return NVR_R_TEX0 + (int) (e - NVR_TEXTURE0);
   return -1;
}

/* the read/write registers of table .1: what a general stage may write */
static inline int nvr_reg_writable(unsigned e)
{
   int r = nvr_reg_index(e);
   return r == NVR_R_PRIMARY || r == NVR_R_SECONDARY || r == NVR_R_SPARE0 ||
          r == NVR_R_SPARE1 || r >= NVR_R_TEX0;
}

/* table .2: a filtered texel of base format fmt, given as (R, G, B, A) with
 * L or I in the first component, as a register value. -1 for a format this
 * file does not list. */
static inline int nvr_texel(unsigned fmt, const float t[4], float out[4])
{
   switch (fmt) {
   case NVR_ALPHA:
      out[0] = out[1] = out[2] = 0.0f; out[3] = t[3]; return 0;
   case NVR_LUMINANCE:
      out[0] = out[1] = out[2] = t[0]; out[3] = 1.0f; return 0;
   case NVR_LUMINANCE_ALPHA:
      out[0] = out[1] = out[2] = t[0]; out[3] = t[3]; return 0;
   case NVR_INTENSITY:
      out[0] = out[1] = out[2] = out[3] = t[0]; return 0;
   case NVR_RGB:
      out[0] = t[0]; out[1] = t[1]; out[2] = t[2]; out[3] = 1.0f; return 0;
   case NVR_RGBA:
      out[0] = t[0]; out[1] = t[1]; out[2] = t[2]; out[3] = t[3]; return 0;
   }
   return -1;
}

/* --- what the spec accepts: one check per call ------------------------------ */

/* CombinerInputNV (section 3.8.12.2, Errors) */
static inline unsigned nvr_check_input(unsigned stage, unsigned portion, unsigned variable,
                                       unsigned input, unsigned mapping, unsigned usage)
{
   if (stage < NVR_COMBINER0 || stage >= NVR_COMBINER0 + NVR_MAX_GENERAL)
      return NVR_INVALID_ENUM;
   if (portion != NVR_RGB && portion != NVR_ALPHA)
      return NVR_INVALID_ENUM;
   if (variable < NVR_VARIABLE_A || variable > NVR_VARIABLE_A + 3)
      return NVR_INVALID_ENUM;
   if (nvr_reg_index(input) < 0 || !nvr_is_mapping(mapping))
      return NVR_INVALID_ENUM;
   if (usage != NVR_RGB && usage != NVR_ALPHA && usage != NVR_BLUE)
      return NVR_INVALID_ENUM;
   if (portion == NVR_ALPHA && usage == NVR_RGB)
      return NVR_INVALID_OPERATION;
   if (portion == NVR_RGB && usage == NVR_BLUE)
      return NVR_INVALID_OPERATION;
   if (usage == NVR_ALPHA && input == NVR_FOG)   /* fog alpha: final stage only */
      return NVR_INVALID_OPERATION;
   return NVR_NO_ERROR;
}

static inline int nvr_out_reg_ok(unsigned r)
{
   return r == NVR_DISCARD || nvr_reg_writable(r);
}

/* CombinerOutputNV (section 3.8.12.2, Errors) */
static inline unsigned nvr_check_output(unsigned stage, unsigned portion, unsigned ab,
                                        unsigned cd, unsigned sum, unsigned scale,
                                        unsigned bias, int ab_dot, int cd_dot)
{
   if (stage < NVR_COMBINER0 || stage >= NVR_COMBINER0 + NVR_MAX_GENERAL)
      return NVR_INVALID_ENUM;
   if (portion != NVR_RGB && portion != NVR_ALPHA)
      return NVR_INVALID_ENUM;
   if (!nvr_out_reg_ok(ab) || !nvr_out_reg_ok(cd) || !nvr_out_reg_ok(sum))
      return NVR_INVALID_ENUM;
   if (scale != NVR_NONE && scale != NVR_SCALE_BY_TWO && scale != NVR_SCALE_BY_FOUR &&
       scale != NVR_SCALE_BY_ONE_HALF)
      return NVR_INVALID_ENUM;
   if (bias != NVR_NONE && bias != NVR_BIAS_BY_NEGATIVE_ONE_HALF)
      return NVR_INVALID_ENUM;
   if (portion == NVR_ALPHA && (ab_dot || cd_dot))
      return NVR_INVALID_VALUE;
   if ((scale == NVR_SCALE_BY_ONE_HALF || scale == NVR_SCALE_BY_FOUR) &&
       bias == NVR_BIAS_BY_NEGATIVE_ONE_HALF)
      return NVR_INVALID_OPERATION;
   if ((ab != NVR_DISCARD && (ab == cd || ab == sum)) ||
       (cd != NVR_DISCARD && cd == sum))
      return NVR_INVALID_OPERATION;
   return NVR_NO_ERROR;
}

/* FinalCombinerInputNV (section 3.8.12.3, Errors) */
static inline unsigned nvr_check_final(unsigned variable, unsigned input, unsigned mapping,
                                       unsigned usage)
{
   int pseudo = input == NVR_E_TIMES_F || input == NVR_SPARE0_PLUS_SECONDARY;
   if (variable < NVR_VARIABLE_A || variable > NVR_VARIABLE_G)
      return NVR_INVALID_ENUM;
   if (!pseudo && nvr_reg_index(input) < 0)
      return NVR_INVALID_ENUM;
   if (mapping != NVR_UNSIGNED_IDENTITY && mapping != NVR_UNSIGNED_INVERT)
      return NVR_INVALID_ENUM;                     /* [I] see the header */
   if (usage != NVR_RGB && usage != NVR_ALPHA && usage != NVR_BLUE)
      return NVR_INVALID_ENUM;
   if (variable >= NVR_VARIABLE_A + 4 && pseudo)   /* E, F, G */
      return NVR_INVALID_OPERATION;
   if (variable == NVR_VARIABLE_A && input == NVR_SPARE0_PLUS_SECONDARY)
      return NVR_INVALID_OPERATION;
   if (variable == NVR_VARIABLE_G && usage == NVR_RGB)
      return NVR_INVALID_OPERATION;
   if (variable != NVR_VARIABLE_G && usage == NVR_BLUE)
      return NVR_INVALID_OPERATION;
   if (pseudo && usage != NVR_RGB)
      return NVR_INVALID_OPERATION;
   return NVR_NO_ERROR;
}

static inline unsigned nvr_check_ngc(int n)
{
   return (n < 1 || n > NVR_MAX_GENERAL) ? NVR_INVALID_VALUE : NVR_NO_ERROR;  /* [I] */
}

/* the whole state: NO_ERROR, or the first error a setter would have raised */
static inline unsigned nvr_state_check(const nvr_state *s)
{
   unsigned e;
   int st, po, k;
   if ((e = nvr_check_ngc(s->num_general)) != NVR_NO_ERROR)
      return e;
   for (st = 0; st < NVR_MAX_GENERAL; st++) {
      for (po = 0; po < 2; po++) {
         const nvr_output_t *o = &s->out[st][po];
         unsigned portion = po ? NVR_ALPHA : NVR_RGB;
         for (k = 0; k < 4; k++) {
            const nvr_input_t *in = &s->in[st][po][k];
            e = nvr_check_input(NVR_COMBINER0 + (unsigned) st, portion,
                                NVR_VARIABLE_A + (unsigned) k, in->input, in->mapping,
                                in->usage);
            if (e != NVR_NO_ERROR)
               return e;
         }
         e = nvr_check_output(NVR_COMBINER0 + (unsigned) st, portion, o->ab, o->cd, o->sum,
                              o->scale, o->bias, o->ab_dot, o->cd_dot);
         if (e != NVR_NO_ERROR)
            return e;
      }
   }
   for (k = 0; k < 7; k++) {
      e = nvr_check_final(NVR_VARIABLE_A + (unsigned) k, s->fin[k].input, s->fin[k].mapping,
                          s->fin[k].usage);
      if (e != NVR_NO_ERROR)
         return e;
   }
   return NVR_NO_ERROR;
}

/* --- state ------------------------------------------------------------------ */

/* tables .5 and .6 and the "New State" table */
static inline void nvr_init(nvr_state *s)
{
   int st, po;
   memset(s, 0, sizeof(*s));
   s->num_general = 1;
   s->color_sum_clamp = 1;
   for (st = 0; st < NVR_MAX_GENERAL; st++) {
      for (po = 0; po < 2; po++) {
         unsigned use = po ? NVR_ALPHA : NVR_RGB;
         nvr_input_t a = { NVR_PRIMARY_COLOR, NVR_UNSIGNED_IDENTITY, use };
         nvr_input_t b = { NVR_ZERO, NVR_UNSIGNED_INVERT, use };
         nvr_input_t z = { NVR_ZERO, NVR_UNSIGNED_IDENTITY, use };
         nvr_output_t o = { NVR_DISCARD, NVR_DISCARD, NVR_SPARE0, NVR_NONE, NVR_NONE,
                            0, 0, 0 };
         s->in[st][po][0] = a;
         s->in[st][po][1] = b;
         s->in[st][po][2] = z;
         s->in[st][po][3] = z;
         s->out[st][po] = o;
      }
   }
   {
      nvr_input_t A = { NVR_FOG, NVR_UNSIGNED_IDENTITY, NVR_ALPHA };
      nvr_input_t B = { NVR_SPARE0_PLUS_SECONDARY, NVR_UNSIGNED_IDENTITY, NVR_RGB };
      nvr_input_t C = { NVR_FOG, NVR_UNSIGNED_IDENTITY, NVR_RGB };
      nvr_input_t Z = { NVR_ZERO, NVR_UNSIGNED_IDENTITY, NVR_RGB };
      nvr_input_t G = { NVR_SPARE0, NVR_UNSIGNED_IDENTITY, NVR_ALPHA };
      s->fin[0] = A; s->fin[1] = B; s->fin[2] = C;
      s->fin[3] = Z; s->fin[4] = Z; s->fin[5] = Z;
      s->fin[6] = G;
   }
}

/* CombinerParameterfvNV (section 3.8.12.1): colours are clamped to [0, 1] */
static inline unsigned nvr_parameterfv(nvr_state *s, unsigned pname, const float *p)
{
   int i, n;
   switch (pname) {
   case NVR_CONSTANT_COLOR0:
   case NVR_CONSTANT_COLOR1:
      for (i = 0; i < 4; i++)
         s->ccc[pname - NVR_CONSTANT_COLOR0][i] = nvr_clampf(p[i], 0.0f, 1.0f);
      return NVR_NO_ERROR;
   case NVR_NUM_GENERAL_COMBINERS:
      /* [I] table .3 makes ngc a "positive integer" and the spec does not say
       * how a float becomes one. This file rounds to the nearest integer, a
       * half up, and refuses (INVALID_VALUE) a value whose nearest integer is
       * outside 1..MAX, and NaN or an infinity, BEFORE converting: converting
       * a NaN or out-of-range float to int is undefined behaviour in C. The
       * check is made on the float itself, so 0x1.fffffep-2 (0.49999997,
       * nearest integer 0) is refused, where the float add in x + 0.5f would
       * round it up to 1. */
      if (!(p[0] >= 0.5f && p[0] < (float) NVR_MAX_GENERAL + 0.5f))
         return NVR_INVALID_VALUE;
      n = (int) floorf(p[0] + 0.5f);
      if (nvr_check_ngc(n) != NVR_NO_ERROR)
         return nvr_check_ngc(n);
      s->num_general = n;
      return NVR_NO_ERROR;
   case NVR_COLOR_SUM_CLAMP:
      s->color_sum_clamp = p[0] != 0.0f;
      return NVR_NO_ERROR;
   }
   return NVR_INVALID_ENUM;
}

/* CombinerParameteriNV: the one-value parameters */
static inline unsigned nvr_parameteri(nvr_state *s, unsigned pname, int v)
{
   switch (pname) {
   case NVR_NUM_GENERAL_COMBINERS:
      if (nvr_check_ngc(v) != NVR_NO_ERROR)
         return nvr_check_ngc(v);
      s->num_general = v;
      return NVR_NO_ERROR;
   case NVR_COLOR_SUM_CLAMP:
      s->color_sum_clamp = v != 0;
      return NVR_NO_ERROR;
   }
   return NVR_INVALID_ENUM;
}

static inline unsigned nvr_combiner_input(nvr_state *s, unsigned stage, unsigned portion,
                                          unsigned variable, unsigned input,
                                          unsigned mapping, unsigned usage)
{
   unsigned e = nvr_check_input(stage, portion, variable, input, mapping, usage);
   nvr_input_t v;
   if (e != NVR_NO_ERROR)
      return e;
   v.input = input;
   v.mapping = mapping;
   v.usage = usage;
   s->in[stage - NVR_COMBINER0][portion == NVR_ALPHA][variable - NVR_VARIABLE_A] = v;
   return NVR_NO_ERROR;
}

static inline unsigned nvr_combiner_output(nvr_state *s, unsigned stage, unsigned portion,
                                           unsigned ab, unsigned cd, unsigned sum,
                                           unsigned scale, unsigned bias,
                                           int ab_dot, int cd_dot, int mux)
{
   unsigned e = nvr_check_output(stage, portion, ab, cd, sum, scale, bias, ab_dot, cd_dot);
   nvr_output_t o;
   if (e != NVR_NO_ERROR)
      return e;
   o.ab = ab; o.cd = cd; o.sum = sum; o.scale = scale; o.bias = bias;
   o.ab_dot = ab_dot != 0; o.cd_dot = cd_dot != 0; o.mux = mux != 0;
   s->out[stage - NVR_COMBINER0][portion == NVR_ALPHA] = o;
   return NVR_NO_ERROR;
}

static inline unsigned nvr_final_input(nvr_state *s, unsigned variable, unsigned input,
                                       unsigned mapping, unsigned usage)
{
   unsigned e = nvr_check_final(variable, input, mapping, usage);
   nvr_input_t v;
   if (e != NVR_NO_ERROR)
      return e;
   v.input = input;
   v.mapping = mapping;
   v.usage = usage;
   s->fin[variable - NVR_VARIABLE_A] = v;
   return NVR_NO_ERROR;
}

/* --- evaluation: valid state only (nvr_eval checks first) -------------------- */

/* the register set a fragment enters COMBINER0 with (table .1) */
static inline void nvr_regs_init(const nvr_state *s, const nvr_frag *f,
                                 float r[NVR_NREG][4])
{
   int i, c;
   for (i = 0; i < NVR_NREG; i++)
      for (c = 0; c < 4; c++)
         r[i][c] = NAN;
   for (c = 0; c < 4; c++) {
      r[NVR_R_ZERO][c] = 0.0f;
      r[NVR_R_C0][c] = s->ccc[0][c];
      r[NVR_R_C1][c] = s->ccc[1][c];
      r[NVR_R_PRIMARY][c] = f->primary[c];
   }
   for (c = 0; c < 3; c++) {
      r[NVR_R_FOG][c] = f->fog_color[c];
      r[NVR_R_SECONDARY][c] = f->secondary[c];          /* its alpha stays NaN */
   }
   r[NVR_R_FOG][3] = f->fog_enabled ? f->fog_factor : 1.0f;   /* [I] see the header */
   for (i = 0; i < NVR_MAX_TEX; i++)
      if (f->tex_enabled[i])
         for (c = 0; c < 4; c++)
            r[NVR_R_TEX0 + i][c] = f->tex[i][c];
   if (f->tex_enabled[0])
      r[NVR_R_SPARE0][3] = f->tex[0][3];                /* its RGB stays NaN */
}

/* one general-stage variable: three values on the RGB portion, the alpha
 * portion's scalar in v[0] (copied to v[1], v[2]) */
static inline void nvr_fetch(const nvr_input_t *in, int po, const float r[NVR_NREG][4],
                             float v[3])
{
   int ri = nvr_reg_index(in->input), c;
   if (po == 0) {
      for (c = 0; c < 3; c++)
         v[c] = nvr_map(in->mapping, in->usage == NVR_RGB ? r[ri][c] : r[ri][3]);
   } else {
      v[0] = nvr_map(in->mapping, in->usage == NVR_BLUE ? r[ri][2] : r[ri][3]);
      v[1] = v[2] = v[0];
   }
}

static inline float nvr_scale_of(unsigned scale)
{
   switch (scale) {
   case NVR_SCALE_BY_TWO:      return 2.0f;
   case NVR_SCALE_BY_FOUR:     return 4.0f;
   case NVR_SCALE_BY_ONE_HALF: return 0.5f;
   }
   return 1.0f;
}

/* (x + bias) x scale, clamped to [-1, 1]: the bias comes first */
static inline float nvr_out_op(float x, const nvr_output_t *o)
{
   float b = o->bias == NVR_BIAS_BY_NEGATIVE_ONE_HALF ? -0.5f : 0.0f;
   return nvr_clampf((x + b) * nvr_scale_of(o->scale), -1.0f, 1.0f);
}

static inline float nvr_dot3(const float a[3], const float b[3])
{
   return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

/* general stage st on the register set r, in place (section 3.8.12.2). Both
 * portions read the set the stage was given; the writes come after. */
static inline void nvr_general(const nvr_state *s, int st, float r[NVR_NREG][4])
{
   float v[2][4][3], res[2][3][3];
   float sel = r[NVR_R_SPARE0][3];      /* the mux reads SPARE0's alpha */
   int po, k, c;
   for (po = 0; po < 2; po++)
      for (k = 0; k < 4; k++)
         nvr_fetch(&s->in[st][po][k], po, r, v[po][k]);
   for (po = 0; po < 2; po++) {
      const nvr_output_t *o = &s->out[st][po];
      float ab[3], cd[3];
      for (c = 0; c < 3; c++) {
         ab[c] = o->ab_dot ? nvr_dot3(v[po][0], v[po][1]) : v[po][0][c] * v[po][1][c];
         cd[c] = o->cd_dot ? nvr_dot3(v[po][2], v[po][3]) : v[po][2][c] * v[po][3][c];
      }
      for (c = 0; c < 3; c++) {
         float sm;
         if (!o->mux)
            sm = ab[c] + cd[c];                   /* [I] dot outputs summed as given */
         else if (nvr_isnan(sel))
            sm = NAN;
         else
            sm = sel >= 0.5f ? cd[c] : ab[c];     /* the 2000-08-11 sense */
         res[po][0][c] = nvr_out_op(ab[c], o);
         res[po][1][c] = nvr_out_op(cd[c], o);
         res[po][2][c] = nvr_out_op(sm, o);
      }
   }
   for (po = 0; po < 2; po++) {
      const nvr_output_t *o = &s->out[st][po];
      unsigned dst[3];
      dst[0] = o->ab; dst[1] = o->cd; dst[2] = o->sum;
      for (k = 0; k < 3; k++) {
         int ri;
         if (dst[k] == NVR_DISCARD)
            continue;
         ri = nvr_reg_index(dst[k]);
         if (po == 0)
            for (c = 0; c < 3; c++)
               r[ri][c] = res[0][k][c];
         else
            r[ri][3] = res[1][k][0];
      }
   }
}

/* a final-combiner RGB variable (A-F), mapped; ef = E x F for E_TIMES_F */
static inline void nvr_final_rgb(const nvr_state *s, const nvr_input_t *in,
                                 const float r[NVR_NREG][4], const float ef[3], float v[3])
{
   int c, ri;
   for (c = 0; c < 3; c++) {
      float raw;
      if (in->input == NVR_E_TIMES_F) {
         raw = ef[c];
      } else if (in->input == NVR_SPARE0_PLUS_SECONDARY) {
         raw = nvr_max0(r[NVR_R_SPARE0][c]) + nvr_max0(r[NVR_R_SECONDARY][c]);
         if (s->color_sum_clamp)
            raw = nvr_clampf(raw, 0.0f, 1.0f);
      } else {
         ri = nvr_reg_index(in->input);
         raw = in->usage == NVR_RGB ? r[ri][c] : r[ri][3];
      }
      v[c] = nvr_map(in->mapping, raw);
   }
}

/* the final combiner (section 3.8.12.3): fcoc */
static inline void nvr_final(const nvr_state *s, const float r[NVR_NREG][4], float out[4])
{
   float E[3], F[3], ef[3], V[4][3];
   const nvr_input_t *G = &s->fin[6];
   int c, k, ri = nvr_reg_index(G->input);
   nvr_final_rgb(s, &s->fin[4], r, NULL, E);    /* E, F never read a pseudo-register */
   nvr_final_rgb(s, &s->fin[5], r, NULL, F);
   for (c = 0; c < 3; c++)
      ef[c] = E[c] * F[c];
   for (k = 0; k < 4; k++)
      nvr_final_rgb(s, &s->fin[k], r, ef, V[k]);
   for (c = 0; c < 3; c++) {
      float x = V[0][c] * V[1][c] + (1.0f - V[0][c]) * V[2][c] + V[3][c];
      out[c] = (nvr_isnan(x) || x <= 1.0f) ? x : 1.0f;
   }
   out[3] = nvr_map(G->mapping, G->usage == NVR_BLUE ? r[ri][2] : r[ri][3]);
}

/* the whole pipeline for one fragment: 0, or -1 (out untouched) for a state
 * the spec rejects */
static inline int nvr_eval(const nvr_state *s, const nvr_frag *f, float out[4])
{
   float r[NVR_NREG][4];
   int st;
   if (nvr_state_check(s) != NVR_NO_ERROR)
      return -1;
   nvr_regs_init(s, f, r);
   for (st = 0; st < s->num_general; st++)
      nvr_general(s, st, r);
   nvr_final(s, r, out);
   return 0;
}

#endif /* NVREF_H */
