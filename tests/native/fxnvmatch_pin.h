/* fxnvmatch.h - [retro3dfx 0.1.107-nv10] GL_NV_register_combiners for DOOM 3's
 * NV10 back end, step S2: the matcher. Which of DOOM 3's five combiner
 * programs a state computes under a colour mask, or none. Our own code (MIT,
 * like the rest of the ICD); the design is retro-agent
 * voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, section 5.4.
 *
 * Pure C - no Mesa, no Glide, no OpenGL header - so a host test compiles this
 * file as it is (retro-agent tests/native/fxnvmatch_pin.h, a verbatim copy, and
 * tests/native/test_icd_nv10_match.c, which checks every claim the matcher
 * makes against tests/native/nvref.h, a float reference of the spec). It reads
 * the state of fxnv10.h (struct fxnv_state), which must be included first.
 *
 * What it does (section 5.4):
 *  1. The needed outputs, from the colour mask: alpha only needs the final
 *     combiner's G; R, G or B only needs its A-D. Both, or neither: no form.
 *  2. Liveness (fxnvm_live): walk back from those outputs through the final
 *     inputs, the registers, the stage output that last wrote each register
 *     part (an RGB portion writes the RGB part, an alpha portion the alpha
 *     part) and that output's inputs. Everything else is dead: P4's stage-1
 *     RGB, P2's stage-0 C and D, P1's final A-D and its whole stage 0.
 *  3. Expressions (fxnvm_x_*): the live values as small trees, built by
 *     constructors that normalise as they go. Leaves are the registers' initial
 *     values (TEX0, TEX1, PRIMARY, C0, C1, ...); operations the eight
 *     mappings, product, dot, sum, mux, scale/bias and the clamps. Every
 *     general-combiner output gets the spec's clamp to [-1, 1]. A product and a
 *     sum are flattened and their operands sorted (A with B and C with D
 *     commute), x1 and +0 fold away, x0 gives 0. A clamp or an unsigned
 *     identity folds away ONLY when the range of its argument, followed
 *     through every node, proves it changes nothing: one product of two values
 *     in [0, 1] stays in [0, 1]; a dot product reaches 3, a sum 2, a scale of
 *     2 doubles - those clamps stay. A read of a value the spec leaves
 *     undefined (SPARE1, SPARE0's RGB, SECONDARY's alpha before a stage
 *     writes them) makes the program unknown.
 *  4. Compare (fxnvm_match) with the five canonical forms, built by the same
 *     constructors:
 *       FALLOFF (P1)  G   = TEX0.a
 *       BUMP_L  (P2)  G   = max(0, clamp(exp TEX1 . exp TEX0))
 *       SPEC    (P4)  G   = max(0, sb(max(0, sb(exp TEX1 . exp TEX0))^2)),
 *                           sb(v) = clamp(2 (v - 1/2)): bias, then scale, then
 *                           the stage clamp (the outer one folds: its argument
 *                           stays in [-1, 1])
 *       AMB     (A)   G   = max(0, clamp(exp C0 . exp TEX0)) x TEX1.a
 *       COLOR (P3/P5) rgb = TEX0 x V x TEX1 x C1, V = PRIMARY, 1 - PRIMARY or 1
 *  5. A structural cache (fxnvm_classify): the key packs the colour mask, the
 *     number of general combiners and the live structure only - each live
 *     input's register, mapping and component, each live output's register,
 *     scale, bias and dot/mux flags, the live final inputs - never a constant
 *     value (C0 and C1 are per-draw data) and never a dead argument. 8 entries;
 *     the key is recomputed only when the state's serial or the colour mask
 *     changes. DOOM 3's NV10 back end gives 7 keys: A, P1, P2, P4 and P3/P5
 *     with each of its three V.
 *
 * A claimed kind is exact: the form computes, for every register input, what
 * the spec's combiners compute (up to float rounding of a reordered product).
 * Two notes where the spec leaves a value undefined: a texture register read
 * only through a factor of 0 folds away (the spec calls a disabled unit's
 * register undefined; nvref.h makes it NaN), and the per-draw target check
 * (fxnvm_targets) - not the matcher - requires the units a kind reads.
 *
 * S2 draws nothing new: every draw under combiners still takes the defined
 * fallback of section 5.5 (fxnv10.h fxnv_s1_fallback); the kind and the reason
 * it is not drawn in hardware are counted (fxnvdraw.c). S3 adds the hardware
 * programs. */
#ifndef FXNVMATCH_H
#define FXNVMATCH_H

#ifndef FXNV10_H
#include "fxnv10.h"
#endif

/* ---- what the matcher says ------------------------------------------------ */

#define FXNVM_UNKNOWN 0   /* no canonical form */
#define FXNVM_FALLOFF 1   /* P1: light falloff into destination alpha */
#define FXNVM_BUMP_L  2   /* P2: N.L into destination alpha */
#define FXNVM_SPEC    3   /* P4: the specular exponent into destination alpha */
#define FXNVM_AMB     4   /* A: the ambient-light variant */
#define FXNVM_COLOR   5   /* P3 and P5: the light's colour */
#define FXNVM_NKINDS  6

/* COLOR's V (P3/P5 vertex-colour mode) */
#define FXNVM_V_NONE     0
#define FXNVM_V_MODULATE 1   /* V = PRIMARY */
#define FXNVM_V_INVERSE  2   /* V = 1 - PRIMARY */
#define FXNVM_V_IGNORE   3   /* V = 1 */
#define FXNVM_NVARIANTS  4

/* the colour mask, as the matcher reads it */
#define FXNVM_MASK_R 1u
#define FXNVM_MASK_G 2u
#define FXNVM_MASK_B 4u
#define FXNVM_MASK_A 8u

/* a texture unit's target for the per-draw check */
#define FXNVM_T_OFF   0
#define FXNVM_T_2D    1
#define FXNVM_T_CUBE  2
#define FXNVM_T_OTHER 3   /* 1D, 3D, a rectangle */

/* why a draw under combiners is not drawn by a hardware program */
#define FXNVM_WHY_S2    1   /* a known kind, the units fit: S2 has no hardware program */
#define FXNVM_WHY_FORM  2   /* an unknown program */
#define FXNVM_WHY_UNIT0 3   /* unit 0 does not hold a 2D texture */
#define FXNVM_WHY_UNIT1 4   /* unit 1 does not hold what the kind reads */
#define FXNVM_WHY_SOFT  5   /* a software-fallback bit remained, converted (fxtris.c) */
#define FXNVM_NWHY      6

/* ---- registers, as the matcher numbers them -------------------------------- */

#define FXNVM_R_ZERO 0
#define FXNVM_R_C0   1
#define FXNVM_R_C1   2
#define FXNVM_R_FOG  3
#define FXNVM_R_PRI  4
#define FXNVM_R_SEC  5
#define FXNVM_R_SP0  6
#define FXNVM_R_SP1  7
#define FXNVM_R_TEX0 8    /* TEXTURE0_ARB; TEXTURE3_ARB is 11 */
#define FXNVM_R_EF   12   /* the final combiner's E_TIMES_F_NV */
#define FXNVM_R_S0S  13   /* the final combiner's SPARE0_PLUS_SECONDARY_COLOR_NV */
#define FXNVM_R_BAD  15   /* not a register (DISCARD_NV, an output of none) */

static __inline int
fxnvm_reg(unsigned int r)
{
   switch (r) {
   case FXNV_GL_ZERO:                     return FXNVM_R_ZERO;
   case FXNV_CONSTANT_COLOR0:             return FXNVM_R_C0;
   case FXNV_CONSTANT_COLOR1:             return FXNVM_R_C1;
   case FXNV_GL_FOG:                      return FXNVM_R_FOG;
   case FXNV_PRIMARY_COLOR:               return FXNVM_R_PRI;
   case FXNV_SECONDARY_COLOR:             return FXNVM_R_SEC;
   case FXNV_SPARE0:                      return FXNVM_R_SP0;
   case FXNV_SPARE1:                      return FXNVM_R_SP1;
   case FXNV_E_TIMES_F:                   return FXNVM_R_EF;
   case FXNV_SPARE0_PLUS_SECONDARY_COLOR: return FXNVM_R_S0S;
   default:
      break;
   }
   if (r >= FXNV_GL_TEXTURE0 && r < FXNV_GL_TEXTURE0 + 4u)
      return FXNVM_R_TEX0 + (int) (r - FXNV_GL_TEXTURE0);
   return FXNVM_R_BAD;
}

/* which part of a register an input reads: 0 = the RGB part, 1 = the alpha
 * part. A general combiner's RGB portion (and the final combiner's A-F) read
 * RGB or ALPHA; an alpha portion (and the final G) read ALPHA or BLUE - and
 * BLUE is the RGB part's third component. */
static __inline int
fxnvm_in_part(int alpha_rule, unsigned int usage)
{
   if (!alpha_rule)
      return usage == FXNV_GL_RGB ? 0 : 1;
   return usage == FXNV_GL_BLUE ? 0 : 1;
}

/* The stage output that last wrote register reg's part (0 RGB, 1 alpha)
 * before stage `before` (the number of general combiners for the final
 * combiner): 1 and its stage and output (0 ab, 1 cd, 2 sum), or 0 when the
 * part still holds its initial value. Within a portion the sum is written
 * last (nvref.h order), though the spec lets no two outputs of a portion name
 * one register. */
static __inline int
fxnvm_writer(const struct fxnv_state *s, int reg, int part, int before, int *pst, int *pk)
{
   int st, k;
   for (st = before - 1; st >= 0; st--) {
      const struct fxnv_portion *p = &s->stage[st][part];
      unsigned int dst[3];
      dst[0] = p->ab;
      dst[1] = p->cd;
      dst[2] = p->sum;
      for (k = 2; k >= 0; k--)
         if (dst[k] != FXNV_DISCARD && fxnvm_reg(dst[k]) == reg) {
            *pst = st;
            *pk = k;
            return 1;
         }
   }
   return 0;
}

/* ---- step 2: liveness ------------------------------------------------------- */

struct fxnvm_live {
   unsigned char in[FXNV_MAX_GENERAL][2][4];    /* [stage][portion][A..D] read */
   unsigned char out[FXNV_MAX_GENERAL][2][3];   /* [stage][portion][ab, cd, sum] read */
   unsigned char fin[7];                        /* the final combiner's A..G read */
   unsigned char csc;                           /* COLOR_SUM_CLAMP_NV matters */
};

static __inline void fxnvm_mark_out(const struct fxnv_state *s, struct fxnvm_live *L, int st, int po, int k);

static __inline void
fxnvm_mark_read(const struct fxnv_state *s, struct fxnvm_live *L, int reg, int part, int before)
{
   int st, k;
   if (fxnvm_writer(s, reg, part, before, &st, &k))
      fxnvm_mark_out(s, L, st, part, k);
}

static __inline void
fxnvm_mark_in(const struct fxnv_state *s, struct fxnvm_live *L, int st, int po, int j)
{
   const struct fxnv_input *in = &s->stage[st][po].in[j];
   if (L->in[st][po][j])
      return;
   L->in[st][po][j] = 1;
   fxnvm_mark_read(s, L, fxnvm_reg(in->input), fxnvm_in_part(po, in->usage), st);
}

static __inline void
fxnvm_mark_out(const struct fxnv_state *s, struct fxnvm_live *L, int st, int po, int k)
{
   if (L->out[st][po][k])
      return;
   L->out[st][po][k] = 1;
   if (k != 1) {
      fxnvm_mark_in(s, L, st, po, 0);
      fxnvm_mark_in(s, L, st, po, 1);
   }
   if (k != 0) {
      fxnvm_mark_in(s, L, st, po, 2);
      fxnvm_mark_in(s, L, st, po, 3);
   }
   if (k == 2 && s->stage[st][po].muxSum)
      fxnvm_mark_read(s, L, FXNVM_R_SP0, 1, st);   /* the mux reads SPARE0's alpha */
}

static __inline void
fxnvm_mark_fin(const struct fxnv_state *s, struct fxnvm_live *L, int j)
{
   const struct fxnv_input *in = &s->fin[j];
   int reg = fxnvm_reg(in->input);
   if (L->fin[j])
      return;
   L->fin[j] = 1;
   if (reg == FXNVM_R_EF) {
      fxnvm_mark_fin(s, L, 4);
      fxnvm_mark_fin(s, L, 5);
   }
   else if (reg == FXNVM_R_S0S) {
      L->csc = 1;
      fxnvm_mark_read(s, L, FXNVM_R_SP0, 0, s->numGeneral);
      fxnvm_mark_read(s, L, FXNVM_R_SEC, 0, s->numGeneral);
   }
   else
      fxnvm_mark_read(s, L, reg, fxnvm_in_part(j == 6, in->usage), s->numGeneral);
}

/* the needed outputs (step 1) and everything they read */
static __inline void
fxnvm_live(const struct fxnv_state *s, unsigned int mask, struct fxnvm_live *L)
{
   unsigned char *b = (unsigned char *) L;
   size_t n;
   int j;
   for (n = 0; n < sizeof(*L); n++)
      b[n] = 0;
   if (mask & (FXNVM_MASK_R | FXNVM_MASK_G | FXNVM_MASK_B))
      for (j = 0; j < 4; j++)
         fxnvm_mark_fin(s, L, j);
   if (mask & FXNVM_MASK_A)
      fxnvm_mark_fin(s, L, 6);
}

/* ---- step 5's key: the live structure, and nothing else -------------------- */

#define FXNVM_KEYW (1 + FXNV_MAX_GENERAL * 2 * 7 + 7)

static __inline unsigned int
fxnvm_in_word(const struct fxnv_input *in)
{
   unsigned int u = in->usage == FXNV_GL_RGB ? 0u : in->usage == FXNV_GL_ALPHA ? 1u : 2u;
   return 0x80000000u | (unsigned int) fxnvm_reg(in->input)
        | ((in->mapping - FXNV_UNSIGNED_IDENTITY) & 7u) << 4 | u << 7;
}

static __inline unsigned int
fxnvm_scale_index(unsigned int scale)
{
   return scale == FXNV_SCALE_BY_TWO ? 1u : scale == FXNV_SCALE_BY_FOUR ? 2u
        : scale == FXNV_SCALE_BY_ONE_HALF ? 3u : 0u;
}

/* the key words of a state under a colour mask (bits FXNVM_MASK_*) */
static __inline void
fxnvm_key(const struct fxnv_state *s, unsigned int mask, unsigned int key[FXNVM_KEYW])
{
   struct fxnvm_live L;
   int st, po, k, j, w = 1;
   fxnvm_live(s, mask, &L);
   key[0] = (mask & 15u) | (unsigned int) s->numGeneral << 4
          | (L.csc ? 2u | (s->colorSumClamp ? 1u : 0u) : 0u) << 8;
   for (st = 0; st < FXNV_MAX_GENERAL; st++)
      for (po = 0; po < 2; po++) {
         const struct fxnv_portion *p = &s->stage[st][po];
         unsigned int dst[3], flg[3];
         dst[0] = p->ab;
         dst[1] = p->cd;
         dst[2] = p->sum;
         flg[0] = p->abDot ? 1u : 0u;
         flg[1] = p->cdDot ? 1u : 0u;
         flg[2] = (p->abDot ? 1u : 0u) | (p->cdDot ? 2u : 0u) | (p->muxSum ? 4u : 0u);
         for (k = 0; k < 3; k++)
            key[w++] = !L.out[st][po][k] ? 0u
                     : 0x80000000u | (unsigned int) fxnvm_reg(dst[k])
                       | fxnvm_scale_index(p->scale) << 4
                       | (p->bias == FXNV_BIAS_BY_NEGATIVE_ONE_HALF ? 1u : 0u) << 6
                       | flg[k] << 7;
         for (j = 0; j < 4; j++)
            key[w++] = L.in[st][po][j] ? fxnvm_in_word(&p->in[j]) : 0u;
      }
   for (j = 0; j < 7; j++)
      key[w++] = L.fin[j] ? fxnvm_in_word(&s->fin[j]) : 0u;
}

/* FNV-1a over the key: the program's hash in the logs */
static __inline unsigned int
fxnvm_hash(const unsigned int key[FXNVM_KEYW])
{
   unsigned int h = 2166136261u;
   int i, b;
   for (i = 0; i < FXNVM_KEYW; i++)
      for (b = 0; b < 32; b += 8) {
         h ^= (key[i] >> b) & 0xffu;
         h *= 16777619u;
      }
   return h;
}

/* ---- step 3: expressions ---------------------------------------------------- */

#define FXNVM_OP_NUM   1   /* v */
#define FXNVM_OP_LEAF  2   /* code = register << 2 | component (0 RGB, 1 alpha, 2 blue) */
#define FXNVM_OP_MAP   3   /* code = mapping (0 UNSIGNED_IDENTITY .. 7 SIGNED_NEGATE) */
#define FXNVM_OP_MUL   4   /* the product of the kids, sorted */
#define FXNVM_OP_ADD   5   /* the sum of the kids, sorted */
#define FXNVM_OP_DOT   6   /* the 3-component dot product of two kids, sorted */
#define FXNVM_OP_SB    7   /* (kid + bias) x scale: code = scale index | bias << 2 */
#define FXNVM_OP_CLAMP 8   /* code: 0 [-1, 1], 1 [0, 1], 2 at most 1 */
#define FXNVM_OP_SUB1  9   /* 1 - kid */
#define FXNVM_OP_MUX   10  /* kids: select, ab, cd (cd when select >= 1/2) */

#define FXNVM_C_RGB   0
#define FXNVM_C_ALPHA 1
#define FXNVM_C_BLUE  2

#define FXNVM_CL_N1  0
#define FXNVM_CL_01  1
#define FXNVM_CL_HI1 2

#define FXNVM_NODES 256
#define FXNVM_KIDS  8
#define FXNVM_HUGE  1.0e6f   /* the range of an undefined leaf */

struct fxnvm_node {
   unsigned char op, w, code, nk;   /* w: 1 (one value, replicated) or 3 (RGB) */
   short kid[FXNVM_KIDS];
   float v;                         /* FXNVM_OP_NUM */
   float lo, hi;                    /* every value the node can take */
};

struct fxnvm_arena {
   int n;
   int bad;     /* out of nodes or kids: the program is unknown */
   int undef;   /* a live read of a value the spec leaves undefined */
   short outx[FXNV_MAX_GENERAL][2][3];   /* a stage output's expression, once built */
   struct fxnvm_node nd[FXNVM_NODES];
};

static __inline float fxnvm_minf(float a, float b) { return a < b ? a : b; }
static __inline float fxnvm_maxf(float a, float b) { return a > b ? a : b; }

static __inline float
fxnvm_clampf(float e, float lo, float hi)
{
   return e < lo ? lo : e > hi ? hi : e;
}

/* the spec's mappings (mapping index m) of one value */
static __inline float
fxnvm_mapf(int m, float e)
{
   float p = e > 0.0f ? e : 0.0f;
   switch (m) {
   case 0:  return p;
   case 1:  return 1.0f - fxnvm_clampf(e, 0.0f, 1.0f);
   case 2:  return 2.0f * p - 1.0f;
   case 3:  return -2.0f * p + 1.0f;
   case 4:  return p - 0.5f;
   case 5:  return -p + 0.5f;
   case 6:  return e;
   default: return -e;
   }
}

static __inline float
fxnvm_scalef(int si)
{
   return si == 1 ? 2.0f : si == 2 ? 4.0f : si == 3 ? 0.5f : 1.0f;
}

static __inline int
fxnvm_new(struct fxnvm_arena *a, int op, int w, int code, float lo, float hi)
{
   struct fxnvm_node *n;
   if (a->n >= FXNVM_NODES) {
      a->bad = 1;
      return -1;
   }
   n = &a->nd[a->n];
   n->op = (unsigned char) op;
   n->w = (unsigned char) w;
   n->code = (unsigned char) code;
   n->nk = 0;
   n->v = 0.0f;
   n->lo = lo;
   n->hi = hi;
   return a->n++;
}

/* a total order on normalised trees: the operand order of a product, a sum and
 * a dot product, and equality (0) for the comparison with the forms */
static __inline int
fxnvm_cmp(const struct fxnvm_arena *a, int x, int y)
{
   const struct fxnvm_node *p = &a->nd[x], *q = &a->nd[y];
   int i, c;
   if (x == y)
      return 0;
   if (p->op != q->op)
      return p->op < q->op ? -1 : 1;
   if (p->code != q->code)
      return p->code < q->code ? -1 : 1;
   if (p->w != q->w)
      return p->w < q->w ? -1 : 1;
   if (p->nk != q->nk)
      return p->nk < q->nk ? -1 : 1;
   if (p->op == FXNVM_OP_NUM && p->v != q->v)
      return p->v < q->v ? -1 : 1;
   for (i = 0; i < p->nk; i++) {
      c = fxnvm_cmp(a, p->kid[i], q->kid[i]);
      if (c)
         return c;
   }
   return 0;
}

static __inline int
fxnvm_x_num(struct fxnvm_arena *a, float v)
{
   int x = fxnvm_new(a, FXNVM_OP_NUM, 1, 0, v, v);
   if (x >= 0)
      a->nd[x].v = v;
   return x;
}

/* a register's initial value; every one lies in [0, 1] (the constants are
 * clamped when set) */
static __inline int
fxnvm_x_leaf(struct fxnvm_arena *a, int reg, int comp)
{
   return fxnvm_new(a, FXNVM_OP_LEAF, comp == FXNVM_C_RGB ? 3 : 1, reg << 2 | comp,
                    0.0f, 1.0f);
}

static __inline int
fxnvm_x_undef(struct fxnvm_arena *a)
{
   a->undef = 1;
   return fxnvm_new(a, FXNVM_OP_LEAF, 3, FXNVM_R_BAD << 2, -FXNVM_HUGE, FXNVM_HUGE);
}

static __inline int
fxnvm_x_map(struct fxnvm_arena *a, int m, int x)
{
   const struct fxnvm_node *k;
   float f0, f1;
   int y;
   if (x < 0)
      return -1;
   k = &a->nd[x];
   if (k->op == FXNVM_OP_NUM)
      return fxnvm_x_num(a, fxnvm_mapf(m, k->v));
   if (m == 6 || (m == 0 && k->lo >= 0.0f))   /* signed identity; max(0, v) of v >= 0 */
      return x;
   f0 = fxnvm_mapf(m, k->lo);
   f1 = fxnvm_mapf(m, k->hi);
   y = fxnvm_new(a, FXNVM_OP_MAP, k->w, m, fxnvm_minf(f0, f1), fxnvm_maxf(f0, f1));
   if (y >= 0) {
      a->nd[y].nk = 1;
      a->nd[y].kid[0] = (short) x;
   }
   return y;
}

static __inline int
fxnvm_x_clamp(struct fxnvm_arena *a, int c, int x)
{
   const struct fxnvm_node *k;
   float lo = c == FXNVM_CL_01 ? 0.0f : c == FXNVM_CL_N1 ? -1.0f : -FXNVM_HUGE;
   float hi = 1.0f;
   int y;
   if (x < 0)
      return -1;
   k = &a->nd[x];
   if (k->op == FXNVM_OP_NUM)
      return fxnvm_x_num(a, fxnvm_clampf(k->v, lo, hi));
   if (k->lo >= lo && k->hi <= hi)   /* provably inside: the clamp changes nothing */
      return x;
   y = fxnvm_new(a, FXNVM_OP_CLAMP, k->w, c, fxnvm_clampf(k->lo, lo, hi),
                 fxnvm_clampf(k->hi, lo, hi));
   if (y >= 0) {
      a->nd[y].nk = 1;
      a->nd[y].kid[0] = (short) x;
   }
   return y;
}

/* (x + bias) x scale, si = scale index (0 none, 1 x2, 2 x4, 3 x1/2) */
static __inline int
fxnvm_x_sb(struct fxnvm_arena *a, int si, int bias, int x)
{
   const struct fxnvm_node *k;
   float s = fxnvm_scalef(si), b = bias ? -0.5f : 0.0f;
   int y;
   if (x < 0)
      return -1;
   k = &a->nd[x];
   if (si == 0 && !bias)
      return x;
   if (k->op == FXNVM_OP_NUM)
      return fxnvm_x_num(a, (k->v + b) * s);
   y = fxnvm_new(a, FXNVM_OP_SB, k->w, si | (bias ? 4 : 0), (k->lo + b) * s, (k->hi + b) * s);
   if (y >= 0) {
      a->nd[y].nk = 1;
      a->nd[y].kid[0] = (short) x;
   }
   return y;
}

/* 1 - x: the final combiner's (1 - A). Over [0, 1] it is UNSIGNED_INVERT,
 * which is what an input mapped that way reads - one spelling for both */
static __inline int
fxnvm_x_sub1(struct fxnvm_arena *a, int x)
{
   const struct fxnvm_node *k;
   int y;
   if (x < 0)
      return -1;
   k = &a->nd[x];
   if (k->op == FXNVM_OP_NUM)
      return fxnvm_x_num(a, 1.0f - k->v);
   if (k->lo >= 0.0f && k->hi <= 1.0f)
      return fxnvm_x_map(a, 1, x);
   y = fxnvm_new(a, FXNVM_OP_SUB1, k->w, 0, 1.0f - k->hi, 1.0f - k->lo);
   if (y >= 0) {
      a->nd[y].nk = 1;
      a->nd[y].kid[0] = (short) x;
   }
   return y;
}

/* the range of a product of two ranges */
static __inline void
fxnvm_rmul(float alo, float ahi, float blo, float bhi, float *lo, float *hi)
{
   float p0 = alo * blo, p1 = alo * bhi, p2 = ahi * blo, p3 = ahi * bhi;
   *lo = fxnvm_minf(fxnvm_minf(p0, p1), fxnvm_minf(p2, p3));
   *hi = fxnvm_maxf(fxnvm_maxf(p0, p1), fxnvm_maxf(p2, p3));
}

/* a product (op MUL) or a sum (op ADD) of x and y: flattened, the numbers
 * folded into one, x1 / +0 dropped, x0 = 0, the operands sorted */
static __inline int
fxnvm_x_nary(struct fxnvm_arena *a, int op, int x, int y)
{
   short t[2 * FXNVM_KIDS + 1];   /* two flattened nodes and the number */
   int n = 0, i, j, src[2], z, w = 1;
   float num = op == FXNVM_OP_MUL ? 1.0f : 0.0f, lo, hi;
   if (x < 0 || y < 0)
      return -1;
   src[0] = x;
   src[1] = y;
   for (i = 0; i < 2; i++) {
      const struct fxnvm_node *k = &a->nd[src[i]];
      int nk = k->op == op ? k->nk : 1;
      for (j = 0; j < nk; j++) {
         int c = k->op == op ? k->kid[j] : src[i];   /* a node of the same op is flattened */
         const struct fxnvm_node *q = &a->nd[c];
         if (q->op == FXNVM_OP_NUM)
            num = op == FXNVM_OP_MUL ? num * q->v : num + q->v;
         else
            t[n++] = (short) c;
      }
   }
   if (op == FXNVM_OP_MUL && num == 0.0f)
      return fxnvm_x_num(a, 0.0f);
   if (n == 0)
      return fxnvm_x_num(a, num);
   /* sort (insertion: a handful of operands) */
   for (i = 1; i < n; i++) {
      short v = t[i];
      for (j = i; j > 0 && fxnvm_cmp(a, t[j - 1], v) > 0; j--)
         t[j] = t[j - 1];
      t[j] = v;
   }
   if (num != (op == FXNVM_OP_MUL ? 1.0f : 0.0f)) {
      int c = fxnvm_x_num(a, num);   /* the number goes first: OP_NUM sorts lowest */
      if (c < 0)
         return -1;
      for (i = n; i > 0; i--)
         t[i] = t[i - 1];
      t[0] = (short) c;
      n++;
   }
   if (n == 1)
      return t[0];
   if (n > FXNVM_KIDS) {
      a->bad = 1;
      return -1;
   }
   lo = hi = op == FXNVM_OP_MUL ? 1.0f : 0.0f;
   for (i = 0; i < n; i++) {
      const struct fxnvm_node *k = &a->nd[t[i]];
      if (k->w > w)
         w = k->w;
      if (op == FXNVM_OP_MUL)
         fxnvm_rmul(lo, hi, k->lo, k->hi, &lo, &hi);
      else {
         lo += k->lo;
         hi += k->hi;
      }
   }
   z = fxnvm_new(a, op, w, 0, lo, hi);
   if (z < 0)
      return -1;
   a->nd[z].nk = (unsigned char) n;
   for (i = 0; i < n; i++)
      a->nd[z].kid[i] = t[i];
   return z;
}

static __inline int
fxnvm_x_mul(struct fxnvm_arena *a, int x, int y)
{
   return fxnvm_x_nary(a, FXNVM_OP_MUL, x, y);
}

static __inline int
fxnvm_x_add(struct fxnvm_arena *a, int x, int y)
{
   return fxnvm_x_nary(a, FXNVM_OP_ADD, x, y);
}

/* the dot product of two values (an alpha-usage value is replicated, so it
 * reads three times) */
static __inline int
fxnvm_x_dot(struct fxnvm_arena *a, int x, int y)
{
   float lo, hi;
   int z, t;
   if (x < 0 || y < 0)
      return -1;
   if ((a->nd[x].op == FXNVM_OP_NUM && a->nd[x].v == 0.0f)
       || (a->nd[y].op == FXNVM_OP_NUM && a->nd[y].v == 0.0f))
      return fxnvm_x_num(a, 0.0f);
   if (fxnvm_cmp(a, x, y) > 0) {
      t = x;
      x = y;
      y = t;
   }
   fxnvm_rmul(a->nd[x].lo, a->nd[x].hi, a->nd[y].lo, a->nd[y].hi, &lo, &hi);
   z = fxnvm_new(a, FXNVM_OP_DOT, 1, 0, 3.0f * lo, 3.0f * hi);
   if (z >= 0) {
      a->nd[z].nk = 2;
      a->nd[z].kid[0] = (short) x;
      a->nd[z].kid[1] = (short) y;
   }
   return z;
}

static __inline int
fxnvm_x_mux(struct fxnvm_arena *a, int sel, int ab, int cd)
{
   int z;
   if (sel < 0 || ab < 0 || cd < 0)
      return -1;
   z = fxnvm_new(a, FXNVM_OP_MUX, a->nd[ab].w > a->nd[cd].w ? a->nd[ab].w : a->nd[cd].w, 0,
                 fxnvm_minf(a->nd[ab].lo, a->nd[cd].lo), fxnvm_maxf(a->nd[ab].hi, a->nd[cd].hi));
   if (z >= 0) {
      a->nd[z].nk = 3;
      a->nd[z].kid[0] = (short) sel;
      a->nd[z].kid[1] = (short) ab;
      a->nd[z].kid[2] = (short) cd;
   }
   return z;
}

/* the blue component of x (an alpha portion's or the final G's BLUE read of
 * an RGB part): a replicated value is its own blue */
static __inline int
fxnvm_x_blue(struct fxnvm_arena *a, int x)
{
   const struct fxnvm_node *k;
   int i, r, y;
   if (x < 0)
      return -1;
   k = &a->nd[x];
   if (k->w == 1)
      return x;
   switch (k->op) {
   case FXNVM_OP_LEAF:
      if ((k->code >> 2) == FXNVM_R_BAD)
         return x;
      return fxnvm_x_leaf(a, k->code >> 2, FXNVM_C_BLUE);
   case FXNVM_OP_MAP:
      return fxnvm_x_map(a, k->code, fxnvm_x_blue(a, k->kid[0]));
   case FXNVM_OP_CLAMP:
      return fxnvm_x_clamp(a, k->code, fxnvm_x_blue(a, k->kid[0]));
   case FXNVM_OP_SB:
      return fxnvm_x_sb(a, k->code & 3, (k->code & 4) != 0, fxnvm_x_blue(a, k->kid[0]));
   case FXNVM_OP_SUB1:
      return fxnvm_x_sub1(a, fxnvm_x_blue(a, k->kid[0]));
   case FXNVM_OP_MUX:
      return fxnvm_x_mux(a, k->kid[0], fxnvm_x_blue(a, k->kid[1]), fxnvm_x_blue(a, k->kid[2]));
   case FXNVM_OP_MUL:
   case FXNVM_OP_ADD:
      r = fxnvm_x_blue(a, k->kid[0]);
      for (i = 1; i < a->nd[x].nk; i++) {
         y = fxnvm_x_blue(a, a->nd[x].kid[i]);
         r = fxnvm_x_nary(a, a->nd[x].op, r, y);
      }
      return r;
   default:
      a->bad = 1;
      return -1;
   }
}

/* ---- the program's expressions ---------------------------------------------- */

static __inline int fxnvm_x_out(struct fxnvm_arena *a, const struct fxnv_state *s, int st, int po, int k);

/* register reg's part (0 RGB, 1 alpha) as stage `before` reads it */
static __inline int
fxnvm_x_read(struct fxnvm_arena *a, const struct fxnv_state *s, int reg, int part, int before)
{
   int st, k;
   if (reg == FXNVM_R_ZERO)
      return fxnvm_x_num(a, 0.0f);
   if (fxnvm_writer(s, reg, part, before, &st, &k))
      return fxnvm_x_out(a, s, st, part, k);
   switch (reg) {
   case FXNVM_R_C0:
   case FXNVM_R_C1:
   case FXNVM_R_FOG:   /* its alpha: the fog factor, or 1 without fog */
   case FXNVM_R_PRI:
      return fxnvm_x_leaf(a, reg, part ? FXNVM_C_ALPHA : FXNVM_C_RGB);
   case FXNVM_R_SEC:   /* its alpha is undefined */
      if (!part)
         return fxnvm_x_leaf(a, reg, FXNVM_C_RGB);
      break;
   case FXNVM_R_SP0:   /* its alpha starts as TEXTURE0's; its RGB is undefined */
      if (part)
         return fxnvm_x_leaf(a, FXNVM_R_TEX0, FXNVM_C_ALPHA);
      break;
   case FXNVM_R_SP1:   /* undefined */
      break;
   default:
      if (reg >= FXNVM_R_TEX0 && reg < FXNVM_R_TEX0 + 4)
         return fxnvm_x_leaf(a, reg, part ? FXNVM_C_ALPHA : FXNVM_C_RGB);
      break;
   }
   return fxnvm_x_undef(a);
}

/* a general combiner variable, mapped */
static __inline int
fxnvm_x_fetch(struct fxnvm_arena *a, const struct fxnv_state *s, int st, int po, int j)
{
   const struct fxnv_input *in = &s->stage[st][po].in[j];
   int reg = fxnvm_reg(in->input), part = fxnvm_in_part(po, in->usage), raw;
   raw = fxnvm_x_read(a, s, reg, part, st);
   if (po && !part)
      raw = fxnvm_x_blue(a, raw);
   return fxnvm_x_map(a, (int) ((in->mapping - FXNV_UNSIGNED_IDENTITY) & 7u), raw);
}

/* stage st's output k (0 ab, 1 cd, 2 sum) of portion po: the products (or
 * dots), the sum (or mux), bias, scale and the clamp to [-1, 1] */
static __inline int
fxnvm_x_out(struct fxnvm_arena *a, const struct fxnv_state *s, int st, int po, int k)
{
   const struct fxnv_portion *p = &s->stage[st][po];
   int ab = -1, cd = -1, x;
   if (a->outx[st][po][k] >= 0)
      return a->outx[st][po][k];
   if (k != 1) {
      int v0 = fxnvm_x_fetch(a, s, st, po, 0), v1 = fxnvm_x_fetch(a, s, st, po, 1);
      ab = p->abDot ? fxnvm_x_dot(a, v0, v1) : fxnvm_x_mul(a, v0, v1);
   }
   if (k != 0) {
      int v2 = fxnvm_x_fetch(a, s, st, po, 2), v3 = fxnvm_x_fetch(a, s, st, po, 3);
      cd = p->cdDot ? fxnvm_x_dot(a, v2, v3) : fxnvm_x_mul(a, v2, v3);
   }
   if (k == 0)
      x = ab;
   else if (k == 1)
      x = cd;
   else if (p->muxSum)
      x = fxnvm_x_mux(a, fxnvm_x_read(a, s, FXNVM_R_SP0, 1, st), ab, cd);
   else
      x = fxnvm_x_add(a, ab, cd);
   x = fxnvm_x_sb(a, (int) fxnvm_scale_index(p->scale),
                  p->bias == FXNV_BIAS_BY_NEGATIVE_ONE_HALF, x);
   x = fxnvm_x_clamp(a, FXNVM_CL_N1, x);
   if (x >= 0)
      a->outx[st][po][k] = (short) x;
   return x;
}

/* a final combiner variable A..F, mapped (ef: E x F, for E_TIMES_F_NV) */
static __inline int
fxnvm_x_fin(struct fxnvm_arena *a, const struct fxnv_state *s, int j, int ef)
{
   const struct fxnv_input *in = &s->fin[j];
   int reg = fxnvm_reg(in->input), raw, ngc = s->numGeneral;
   if (reg == FXNVM_R_EF)
      raw = ef;
   else if (reg == FXNVM_R_S0S) {
      raw = fxnvm_x_add(a, fxnvm_x_map(a, 0, fxnvm_x_read(a, s, FXNVM_R_SP0, 0, ngc)),
                        fxnvm_x_map(a, 0, fxnvm_x_read(a, s, FXNVM_R_SEC, 0, ngc)));
      if (s->colorSumClamp)
         raw = fxnvm_x_clamp(a, FXNVM_CL_01, raw);
   }
   else
      raw = fxnvm_x_read(a, s, reg, fxnvm_in_part(0, in->usage), ngc);
   return fxnvm_x_map(a, (int) ((in->mapping - FXNV_UNSIGNED_IDENTITY) & 7u), raw);
}

static __inline void
fxnvm_arena_reset(struct fxnvm_arena *a)
{
   int st, po, k;
   a->n = 0;
   a->bad = 0;
   a->undef = 0;
   for (st = 0; st < FXNV_MAX_GENERAL; st++)
      for (po = 0; po < 2; po++)
         for (k = 0; k < 3; k++)
            a->outx[st][po][k] = -1;
}

/* the final combiner's G (alpha = 1) or its RGB (alpha = 0) as an expression */
static __inline int
fxnvm_x_final(struct fxnvm_arena *a, const struct fxnv_state *s, int alpha)
{
   int v[4], j, ef = -1, x;
   if (alpha) {
      const struct fxnv_input *in = &s->fin[6];
      int part = fxnvm_in_part(1, in->usage);
      x = fxnvm_x_read(a, s, fxnvm_reg(in->input), part, s->numGeneral);
      if (!part)
         x = fxnvm_x_blue(a, x);
      return fxnvm_x_map(a, (int) ((in->mapping - FXNV_UNSIGNED_IDENTITY) & 7u), x);
   }
   for (j = 0; j < 4; j++)
      if (fxnvm_reg(s->fin[j].input) == FXNVM_R_EF && ef < 0)
         ef = fxnvm_x_mul(a, fxnvm_x_fin(a, s, 4, -1), fxnvm_x_fin(a, s, 5, -1));
   for (j = 0; j < 4; j++)
      v[j] = fxnvm_x_fin(a, s, j, ef);
   /* A x B + (1 - A) x C + D, at most 1 */
   x = fxnvm_x_add(a, fxnvm_x_add(a, fxnvm_x_mul(a, v[0], v[1]),
                                  fxnvm_x_mul(a, fxnvm_x_sub1(a, v[0]), v[2])), v[3]);
   return fxnvm_x_clamp(a, FXNVM_CL_HI1, x);
}

/* ---- step 4: the canonical forms ------------------------------------------- */

/* exp TEXi (EXPAND_NORMAL of the RGB part) */
static __inline int
fxnvm_f_exp(struct fxnvm_arena *a, int reg)
{
   return fxnvm_x_map(a, 2, fxnvm_x_leaf(a, reg, FXNVM_C_RGB));
}

/* the form of kind (and COLOR's variant) */
static __inline int
fxnvm_form(struct fxnvm_arena *a, int kind, int variant)
{
   int d, x, y, v;
   switch (kind) {
   case FXNVM_FALLOFF:
      return fxnvm_x_leaf(a, FXNVM_R_TEX0, FXNVM_C_ALPHA);
   case FXNVM_BUMP_L:
      d = fxnvm_x_dot(a, fxnvm_f_exp(a, FXNVM_R_TEX0 + 1), fxnvm_f_exp(a, FXNVM_R_TEX0));
      return fxnvm_x_map(a, 0, fxnvm_x_clamp(a, FXNVM_CL_N1, d));
   case FXNVM_SPEC:
      d = fxnvm_x_dot(a, fxnvm_f_exp(a, FXNVM_R_TEX0 + 1), fxnvm_f_exp(a, FXNVM_R_TEX0));
      x = fxnvm_x_clamp(a, FXNVM_CL_N1, fxnvm_x_sb(a, 1, 1, d));
      y = fxnvm_x_map(a, 0, x);
      x = fxnvm_x_clamp(a, FXNVM_CL_N1, fxnvm_x_sb(a, 1, 1, fxnvm_x_mul(a, y, y)));
      return fxnvm_x_map(a, 0, x);
   case FXNVM_AMB:
      d = fxnvm_x_dot(a, fxnvm_f_exp(a, FXNVM_R_C0), fxnvm_f_exp(a, FXNVM_R_TEX0));
      x = fxnvm_x_map(a, 0, fxnvm_x_clamp(a, FXNVM_CL_N1, d));
      return fxnvm_x_mul(a, x, fxnvm_x_leaf(a, FXNVM_R_TEX0 + 1, FXNVM_C_ALPHA));
   case FXNVM_COLOR:
      v = variant == FXNVM_V_MODULATE ? fxnvm_x_leaf(a, FXNVM_R_PRI, FXNVM_C_RGB)
        : variant == FXNVM_V_INVERSE ? fxnvm_x_map(a, 1, fxnvm_x_leaf(a, FXNVM_R_PRI, FXNVM_C_RGB))
        : fxnvm_x_num(a, 1.0f);
      x = fxnvm_x_mul(a, fxnvm_x_leaf(a, FXNVM_R_TEX0, FXNVM_C_RGB), v);
      y = fxnvm_x_mul(a, fxnvm_x_leaf(a, FXNVM_R_TEX0 + 1, FXNVM_C_RGB),
                      fxnvm_x_leaf(a, FXNVM_R_C1, FXNVM_C_RGB));
      return fxnvm_x_mul(a, x, y);
   default:
      return -1;
   }
}

/* The kind a state computes under a colour mask (FXNVM_MASK_* bits), and
 * COLOR's V in *variant (FXNVM_V_NONE for the others): steps 1, 3 and 4. The
 * arena is scratch, reset here. */
static __inline int
fxnvm_match(struct fxnvm_arena *a, const struct fxnv_state *s, unsigned int mask, int *variant)
{
   int needG = (mask & FXNVM_MASK_A) != 0;
   int needRGB = (mask & (FXNVM_MASK_R | FXNVM_MASK_G | FXNVM_MASK_B)) != 0;
   int e, f, k, v;
   *variant = FXNVM_V_NONE;
   if (needG == needRGB)   /* both (no form writes both) or no colour at all */
      return FXNVM_UNKNOWN;
   fxnvm_arena_reset(a);
   e = fxnvm_x_final(a, s, needG);
   if (e < 0 || a->bad || a->undef)
      return FXNVM_UNKNOWN;
   if (needG) {
      for (k = FXNVM_FALLOFF; k <= FXNVM_AMB; k++) {
         f = fxnvm_form(a, k, FXNVM_V_NONE);
         if (f < 0 || a->bad)
            return FXNVM_UNKNOWN;
         if (fxnvm_cmp(a, e, f) == 0)
            return k;
      }
      return FXNVM_UNKNOWN;
   }
   for (v = FXNVM_V_MODULATE; v <= FXNVM_V_IGNORE; v++) {
      f = fxnvm_form(a, FXNVM_COLOR, v);
      if (f < 0 || a->bad)
         return FXNVM_UNKNOWN;
      if (fxnvm_cmp(a, e, f) == 0) {
         *variant = v;
         return FXNVM_COLOR;
      }
   }
   return FXNVM_UNKNOWN;
}

/* ---- step 5: the cache ------------------------------------------------------ */

#define FXNVM_CACHE 8

struct fxnvm_entry {
   unsigned int key[FXNVM_KEYW];
   unsigned int hash;
   int kind, variant;
};

/* one per context (fxdrv.h tfxMesaContext.nvm) */
struct fxnvm_ctx {
   /* the last decision: kept while the state's serial and the mask hold */
   const struct fxnv_state *lastState;
   unsigned int lastSerial, lastMask;
   int lastValid;
   int kind, variant;
   unsigned int hash;
   /* the structural cache */
   struct fxnvm_entry e[FXNVM_CACHE];
   int fill, next;
   unsigned long lookups, misses;   /* key computations; full matches */
   /* the draw's decision, set by the driver (fxnvdraw.c, fxtris.c) */
   int why;
   unsigned int raw;                /* fx_check_IsInHardware's fallback bits */
   int soft;                        /* they were converted */
   struct fxnvm_arena ar;
};

/* The kind of the current state under the mask (and *variant, *hash): from the
 * last decision when neither the serial nor the mask changed, else from the
 * cache by structural key, else from the matcher (a miss). */
static __inline int
fxnvm_classify(struct fxnvm_ctx *c, const struct fxnv_state *s, unsigned int mask)
{
   unsigned int key[FXNVM_KEYW], h;
   int i, j;
   mask &= 15u;
   if (c->lastValid && c->lastState == s && c->lastSerial == s->serial && c->lastMask == mask)
      return c->kind;
   c->lookups++;
   fxnvm_key(s, mask, key);
   h = fxnvm_hash(key);
   for (i = 0; i < c->fill; i++) {
      const struct fxnvm_entry *e = &c->e[i];
      if (e->hash != h)
         continue;
      for (j = 0; j < FXNVM_KEYW && e->key[j] == key[j]; j++)
         ;
      if (j == FXNVM_KEYW)
         break;
   }
   if (i == c->fill) {
      struct fxnvm_entry *e = &c->e[c->next];
      c->misses++;
      for (j = 0; j < FXNVM_KEYW; j++)
         e->key[j] = key[j];
      e->hash = h;
      e->kind = fxnvm_match(&c->ar, s, mask, &e->variant);
      i = c->next;
      c->next = (c->next + 1) % FXNVM_CACHE;
      if (c->fill < FXNVM_CACHE)
         c->fill++;
   }
   c->kind = c->e[i].kind;
   c->variant = c->e[i].variant;
   c->hash = h;
   c->lastState = s;
   c->lastSerial = s->serial;
   c->lastMask = mask;
   c->lastValid = 1;
   return c->kind;
}

/* ---- per draw: the texture targets the kind reads ---------------------------- */

/* FXNVM_WHY_S2 when the units fit the kind (S2 still draws the fallback),
 * else why not. Unit 0 holds a 2D texture for every kind; unit 1 a cube for
 * BUMP_L and SPEC (the normalisation cube), a 2D texture for AMB and COLOR;
 * FALLOFF never reads it. */
static __inline int
fxnvm_targets(int kind, int u0, int u1)
{
   if (kind == FXNVM_UNKNOWN)
      return FXNVM_WHY_FORM;
   if (u0 != FXNVM_T_2D)
      return FXNVM_WHY_UNIT0;
   switch (kind) {
   case FXNVM_BUMP_L:
   case FXNVM_SPEC:
      return u1 == FXNVM_T_CUBE ? FXNVM_WHY_S2 : FXNVM_WHY_UNIT1;
   case FXNVM_AMB:
   case FXNVM_COLOR:
      return u1 == FXNVM_T_2D ? FXNVM_WHY_S2 : FXNVM_WHY_UNIT1;
   default:
      return FXNVM_WHY_S2;
   }
}

/* ---- names, for the log and the trace ------------------------------------- */

static __inline const char *
fxnvm_kind_name(int k)
{
   switch (k) {
   case FXNVM_FALLOFF: return "falloff";
   case FXNVM_BUMP_L:  return "bump_l";
   case FXNVM_SPEC:    return "spec";
   case FXNVM_AMB:     return "amb";
   case FXNVM_COLOR:   return "color";
   default:            return "unknown";
   }
}

static __inline const char *
fxnvm_variant_name(int v)
{
   switch (v) {
   case FXNVM_V_MODULATE: return "modulate";
   case FXNVM_V_INVERSE:  return "inverse";
   case FXNVM_V_IGNORE:   return "ignore";
   default:               return "-";
   }
}

static __inline const char *
fxnvm_why_name(int w)
{
   switch (w) {
   case FXNVM_WHY_S2:    return "s2";
   case FXNVM_WHY_FORM:  return "form";
   case FXNVM_WHY_UNIT0: return "unit0";
   case FXNVM_WHY_UNIT1: return "unit1";
   case FXNVM_WHY_SOFT:  return "soft";
   default:              return "-";
   }
}

#endif /* FXNVMATCH_H */
