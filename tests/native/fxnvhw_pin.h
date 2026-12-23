/* fxnvhw.h - [retro3dfx 0.1.107-nv10] GL_NV_register_combiners for DOOM 3's
 * NV10 back end, step S3: the hardware setup. Which Glide program draws each
 * kind the matcher names (fxnvmatch.h), the palette owner's keys, and the
 * ambient pass's table and constant. Our own code (MIT, like the rest of the
 * ICD); the design is retro-agent voodoo-cleanroom/docs/research/doom3-v5/
 * impl-nv10-design.md, sections 3.2, 4 and 5.6.
 *
 * Pure C - no Mesa, no Glide, no OpenGL header - so a host test compiles this
 * file as it is (retro-agent tests/native/fxnvhw_pin.h, a verbatim copy, and
 * tests/native/test_icd_nv10_hw.c, which runs every program here through the
 * r04 section 4.1 integer model of the VSA-100's combine units and compares
 * the result with tests/native/nvref.h, a float reference of the spec). The
 * Glide numbers and the driver states it mirrors are tied to the real ones by
 * compile-time checks in fxnvsetup.h, which applies these programs (fxsetup.c
 * includes it). It reads fxd3pal.h (the DOT3 keys) and fxnvmatch.h (the
 * kinds), included here when not yet in.
 *
 * The states (fxdd.c fx_check_IsInHardware -> fxnvdraw.c fxnvHwState ->
 * fxnvh_state), one per kind the card can draw:
 *   NV_FALLOFF  P1    G = TEX0.a: the texture's TMU passes its alpha.
 *   NV_AMB      A     G = max(0, clamp(exp C0 . exp TEX0)) x TEX1.a with the
 *                     bump map paletted: TMU1 holds unit 0's bump map read
 *                     through A's table (each normal's term with C0, built
 *                     by fxnvh_amb_build), TMU0 unit 1's falloff x TMU1.
 *   NV_AMBV     A     the bump map unpaletted (DOOM 3's _flat, or any other):
 *                     the flat normal's (128, 128, 255) term with C0 as the
 *                     falloff TMU's constant alpha (fxnvh_ambv_c) - exact for
 *                     _flat, the lighting without the bump detail for any
 *                     other map.
 *   NV_COLOR    P3/P5 rgb = TEX0 x V x TEX1 x C1: TMU1 = TEX0 x C1 (TMU1's
 *                     constant colour), TMU0 = TEX1 x TMU1, the frame-buffer
 *                     combine x V: MODULATE the iterated colour, INVERSE its
 *                     inverse (c_invert), IGNORE nothing.
 *   DOT3/DOT3V  P2    0.1.105's DOT3 pass (fxdoom3.h), its unit-0 environment
 *                     taken as MODULATE with a WHITE primary colour: the
 *                     combiners replace the environment, and P2's program
 *                     reads TEX0 and TEX1, never the primary colour. Draw mode:
 *                     the TMU passes the palette's value (MODULATE by white,
 *                     255 x (t + 1) >> 8 = t); vertex mode: 0.1.105's MODULATE
 *                     by the iterated per-vertex term, doubled (the vertex
 *                     mode's own colour array holds white R, G and B).
 *   NV_ZERO     S1's rule, unchanged, for every other draw that writes no R,
 *                     G or B (untextured, source alpha 0); one that writes
 *                     them is dropped (SKIP, why FXD3_WHY_NV_UNKNOWN).
 * P4 (SPEC) stays on S1's rule: steps S4 and S5.
 *
 * Why A's table is not the DOT3 draw-mode table with 255 x C0 as the light
 * texel (the design's 3.2): that builder rounds the light to a byte per
 * channel (2 x round(255 C0) - 255) and the term to a byte, and the 6666
 * download then drops two more bits; with TMU0's truncating multiply the
 * result strays up to 5.2 LSB from GL's (random unit normals; 4.8 over the
 * probe's palette). fxnvh_amb_build keeps the light at 1/32768 and picks each
 * entry's 6-bit value nearest the exact term, so the one multiply leaves less
 * than 3.5 LSB (|e| <= 2.5 from the 6-bit step, (-1, +1) from the multiply).
 * fxnvh_ambv_c picks the constant so the multiply never falls a whole LSB
 * below GL's value: c = ceil(256 t / 255) - 1, which for DOOM 3's ambient
 * vector (0.5, 0.115, 0.8925) is 200, as the design's fxd3p_dot gives.
 *
 * The palette owner (5.6). Every table that goes into the texture palette -
 * DOT3 (fxsetup.c fxd3_ensure) and A's (fxnvsetup.h fxnv_amb_ensure) - goes
 * through one record, fxMesa->d3palInHw / d3palKey / d3palSrc / d3palGen /
 * d3palHw (h5 Glide broadcasts a palette download to every TMU: one table).
 * An NV table's key is its kind tag (FXNVH_PAL_*) WITHOUT FXD3P_KEY_VALID, so
 * no DOT3 key ever matches it; A's light is kept beside it, exactly
 * (d3palNvLq), and compared whole. The last DOT3 key is saved when an NV table
 * replaces it (d3palDot3Key). A P2 setup that finds an NV table sends nothing
 * and marks the table unknown (d3palInHw = FALSE, so even RETROGL_DOT3PAL=nodl
 * sends at the render start): its render start sends the draw's own key, as
 * 0.1.105's does, and a render start that finds no light sends the saved key
 * (fxnvh_dot3_key) - one table per P2, and a P2 never draws on an NV table.
 * An NV kind whose unit-0 texture is read through an NV table
 * (fxnvh_owns_unit0: A) gets no global-palette restore at its setup.
 */
#ifndef FXNVHW_H
#define FXNVHW_H

#ifndef FXD3PAL_H
#include "fxd3pal.h"
#endif
#ifndef FXNVMATCH_H
#include "fxnvmatch.h"
#endif

/* ---- the states: fxdrv.h FXD3S_* (fxnvsetup.h checks each) ------------------ */

#define FXNVH_ST_NONE        0   /* FXD3S_NONE */
#define FXNVH_ST_DOT3        1   /* FXD3S_DOT3: P2 with a palette */
#define FXNVH_ST_SKIP        2   /* FXD3S_SKIP: dropped before T&L */
#define FXNVH_ST_DOT3V       3   /* FXD3S_DOT3V: P2 per vertex, untextured */
#define FXNVH_ST_CUBE        4   /* FXD3S_CUBE (never under combiners) */
#define FXNVH_ST_NV_ZERO     5   /* FXD3S_NV_ZERO: S1's rule */
#define FXNVH_ST_NV_FALLOFF  6   /* FXD3S_NV_FALLOFF: P1 */
#define FXNVH_ST_NV_AMB      7   /* FXD3S_NV_AMB: A, the bump map paletted */
#define FXNVH_ST_NV_AMBV     8   /* FXD3S_NV_AMBV: A, the bump map unpaletted */
#define FXNVH_ST_NV_COLOR    9   /* FXD3S_NV_COLOR: P3/P5 */

/* why a draw under combiners is dropped (fxMesa->d3why; fxtris.c counts it) */
#define FXNVH_WHY_D3_SKIP    1   /* RETROGL_DOT3=skip (fxd3_classify's 1) */
#define FXNVH_WHY_D3_NOPAL   2   /* draw mode, an unpaletted bump map (its 2) */
#define FXNVH_WHY_UNKNOWN    8   /* fxdrv.h FXD3_WHY_NV_UNKNOWN: S1's colour-mask rule */

/* RETROGL_DOT3: fxdoom3.h FXD3_* */
#define FXNVH_D3_OFF         0
#define FXNVH_D3_SKIP        1
#define FXNVH_D3_DRAW        2
#define FXNVH_D3_VERTEX      3

/* What decides a draw's state under combiners (fxnvdraw.c fxnvHwState). */
struct fxnvh_in {
   int kind;       /* the matcher's (FXNVM_*); FXNVM_UNKNOWN without the matcher */
   int why;        /* fxnvm_targets: FXNVM_WHY_S2 when the units fit the kind */
   int cmbext;     /* the board has the combine extension (Napalm) */
   int two_tmus;   /* two TMUs */
   int u0_pal;     /* unit 0's texture is paletted (its base image GL_COLOR_INDEX) */
   int u1_pal;     /* unit 1's */
   int shared;     /* the shared texture palette is in use (every paletted texture reads it) */
   int d3mode;     /* RETROGL_DOT3 (FXNVH_D3_*) */
   int rgb;        /* R, G or B is written */
};

/* The state of a draw under combiners, and in *why the reason when it is
 * FXNVH_ST_SKIP. A kind the card can draw gets its program state when its
 * textures fit it:
 *   A paletted needs two TMUs and an unpaletted falloff (the one table holds
 *   A's); A unpaletted takes one TMU; P3/P5 needs two TMUs and not two
 *   paletted textures with tables of their own (one table, broadcast);
 *   P2 is 0.1.105's DOT3 classification without its environment, colour and
 *   lighting tests (the combiners replace the environment; P2 writes alpha
 *   only - the matcher's BUMP_L needs it - and reads no primary colour).
 * Anything else - P4, an unknown program, a kind whose units or textures do
 * not fit - takes S1's rule. */
static __inline int
fxnvh_state(const struct fxnvh_in *in, unsigned int *why)
{
   *why = 0;
   if (in->cmbext && in->why == FXNVM_WHY_S2) {
      switch (in->kind) {
      case FXNVM_FALLOFF:
         return FXNVH_ST_NV_FALLOFF;
      case FXNVM_AMB:
         if (!in->u0_pal)
            return FXNVH_ST_NV_AMBV;
         if (in->two_tmus && !in->u1_pal)
            return FXNVH_ST_NV_AMB;
         break;
      case FXNVM_COLOR:
         if (in->two_tmus && !(in->u0_pal && in->u1_pal && !in->shared))
            return FXNVH_ST_NV_COLOR;
         break;
      case FXNVM_BUMP_L:
         if (in->d3mode == FXNVH_D3_SKIP) {
            *why = FXNVH_WHY_D3_SKIP;
            return FXNVH_ST_SKIP;
         }
         if (in->d3mode == FXNVH_D3_DRAW || in->d3mode == FXNVH_D3_VERTEX) {
            if (in->u0_pal)
               return FXNVH_ST_DOT3;
            if (in->d3mode == FXNVH_D3_VERTEX)
               return FXNVH_ST_DOT3V;
            *why = FXNVH_WHY_D3_NOPAL;
            return FXNVH_ST_SKIP;
         }
         break;               /* RETROGL_DOT3=0: never advertised - S1's rule */
      default:
         break;
      }
   }
   if (in->rgb) {             /* fxnv10.h fxnv_s1_fallback */
      *why = FXNVH_WHY_UNKNOWN;
      return FXNVH_ST_SKIP;
   }
   return FXNVH_ST_NV_ZERO;
}

/* whether a state is one of the NV states (FXD3S_IS_NV) */
static __inline int
fxnvh_is_nv(int st)
{
   return st >= FXNVH_ST_NV_ZERO && st <= FXNVH_ST_NV_COLOR;
}

/* The texture units whose coordinates an NV state's vertices carry
 * (fxvb.c fxChooseVertexState): P1 unit 0's (the falloff), A unpaletted unit
 * 1's alone (the bump map is not sampled: its term is a constant), A
 * paletted and P3/P5 both; S1's rule none (untextured). */
static __inline unsigned int
fxnvh_emit_units(int st, unsigned int enabled)
{
   switch (st) {
   case FXNVH_ST_NV_FALLOFF: return enabled & 1u;
   case FXNVH_ST_NV_AMBV:    return enabled & 2u;
   case FXNVH_ST_NV_AMB:
   case FXNVH_ST_NV_COLOR:   return enabled & 3u;
   default:                  return 0u;
   }
}

/* an NV state whose unit-0 texture is read through an NV table: its setup
 * gets no global-palette restore (fxnvsetup.h fxnvSetupTexture_NoLock hides
 * the record from fxsetup.c fxd3_palette_for_setup for the two-texture setup) */
static __inline int
fxnvh_owns_unit0(int st)
{
   return st == FXNVH_ST_NV_AMB;
}

/* ---- the programs -------------------------------------------------------- */

/* Glide's combine numbers (g3ext.h GR_CMBX_*, GR_FUNC_MODE_*), mirrored */
#define FXNVH_CMBX_ZERO                 0x00
#define FXNVH_CMBX_TEXTURE_ALPHA        0x01
#define FXNVH_CMBX_ITALPHA              0x08
#define FXNVH_CMBX_ITRGB                0x09
#define FXNVH_CMBX_LOCAL_TEXTURE_ALPHA  0x0a
#define FXNVH_CMBX_LOCAL_TEXTURE_RGB    0x0b
#define FXNVH_CMBX_OTHER_TEXTURE_ALPHA  0x0d
#define FXNVH_CMBX_OTHER_TEXTURE_RGB    0x0e
#define FXNVH_CMBX_TEXTURE_RGB          0x0f
#define FXNVH_CMBX_TMU_CALPHA           0x10
#define FXNVH_CMBX_TMU_CCOLOR           0x11
#define FXNVH_MODE_ZERO                 0
#define FXNVH_MODE_X                    1

/* One combine unit's setting: the ten arguments of grTexAlphaCombineExt /
 * grTexColorCombineExt (after the TMU) and of grColorCombineExt /
 * grAlphaCombineExt, in their order. The unit computes
 * ((mode_a(A) + mode_b(B)) x C' + D') << shift, C' = c_invert ? 255 - C : C
 * (0xff reads as 1.0), then clamps; r04 section 4.1. */
struct fxnvh_cmb {
   unsigned char a, a_mode, b, b_mode, c, c_invert, d, d_invert, shift, invert;
};

/* A kind's program. one: the texture's own TMU (the up_* pair; the single-
 * texture Napalm setup puts it where the texture lives). two: up_* is TMU1,
 * which holds unit 0's texture, dn_* TMU0 with unit 1's (the two-texture
 * Napalm setup's order); TMU0's "other" is TMU1's output. fbi_*: the frame-
 * buffer combines, whose "texture" is TMU0's output. konst: the TMU constant
 * the program reads - none, C1 on TMU1 (FXNVH_K_C1) or A's term on the
 * texture's TMU (FXNVH_K_AMBV). */
#define FXNVH_K_NONE  0
#define FXNVH_K_C1    1
#define FXNVH_K_AMBV  2
struct fxnvh_prog {
   int two;
   int konst;
   struct fxnvh_cmb up_a, up_c, dn_a, dn_c, fbi_c, fbi_a;
};

static __inline void
fxnvh_set(struct fxnvh_cmb *m, int a, int a_mode, int b, int b_mode, int c, int c_invert,
          int d, int d_invert, int shift, int invert)
{
   m->a = (unsigned char) a;
   m->a_mode = (unsigned char) a_mode;
   m->b = (unsigned char) b;
   m->b_mode = (unsigned char) b_mode;
   m->c = (unsigned char) c;
   m->c_invert = (unsigned char) c_invert;
   m->d = (unsigned char) d;
   m->d_invert = (unsigned char) d_invert;
   m->shift = (unsigned char) shift;
   m->invert = (unsigned char) invert;
}

/* 0: Napalm's own zero (fxsetup.h fxSelectSingleTMUSrcNapalm_NoLock's) */
static __inline void
fxnvh_zero(struct fxnvh_cmb *m)
{
   fxnvh_set(m, FXNVH_CMBX_ZERO, FXNVH_MODE_ZERO, FXNVH_CMBX_ZERO, FXNVH_MODE_ZERO,
             FXNVH_CMBX_ZERO, 1, FXNVH_CMBX_ZERO, 0, 0, 0);
}

/* x x 1.0 (C = 0 inverted): Napalm's pass-through (fxsetup.h's frame-buffer
 * combines are exactly this, with TEXTURE_RGB and TEXTURE_ALPHA) */
static __inline void
fxnvh_pass(struct fxnvh_cmb *m, int x)
{
   fxnvh_set(m, x, FXNVH_MODE_X, FXNVH_CMBX_ZERO, FXNVH_MODE_X, FXNVH_CMBX_ZERO, 1,
             FXNVH_CMBX_ZERO, 0, 0, 0);
}

/* x x y (y inverted when inv): the MODULATE of fxsetup.h's environments */
static __inline void
fxnvh_mul(struct fxnvh_cmb *m, int x, int y, int inv)
{
   fxnvh_set(m, x, FXNVH_MODE_X, FXNVH_CMBX_ZERO, FXNVH_MODE_X, y, inv, FXNVH_CMBX_ZERO, 0,
             0, 0);
}

/* The program of state st (COLOR's variant FXNVM_V_*; vertex = RETROGL_DOT3=
 * vertex, for P2). Returns 0 for a state with no program of its own. P2's is
 * the texture combine alone (fxsetup.h's environment sends the frame-buffer
 * pass-throughs fbi_* holds). */
static __inline int
fxnvh_program(int st, int variant, int vertex, struct fxnvh_prog *p)
{
   p->two = 0;
   p->konst = FXNVH_K_NONE;
   fxnvh_zero(&p->up_a);
   fxnvh_zero(&p->up_c);
   fxnvh_zero(&p->dn_a);
   fxnvh_zero(&p->dn_c);
   fxnvh_pass(&p->fbi_c, FXNVH_CMBX_TEXTURE_RGB);
   fxnvh_pass(&p->fbi_a, FXNVH_CMBX_TEXTURE_ALPHA);
   switch (st) {
   case FXNVH_ST_NV_FALLOFF:              /* G = TEX0.a */
      fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);
      return 1;
   case FXNVH_ST_NV_AMBV:                 /* G = c x TEX1.a: c in the constant's alpha */
      fxnvh_mul(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, FXNVH_CMBX_TMU_CALPHA, 0);
      p->konst = FXNVH_K_AMBV;
      return 1;
   case FXNVH_ST_NV_AMB:                  /* G = table(TEX0) x TEX1.a */
      p->two = 1;
      fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);
      fxnvh_mul(&p->dn_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, 0);
      return 1;
   case FXNVH_ST_NV_COLOR:                /* rgb = TEX0 x C1 x TEX1 x V */
      p->two = 1;
      p->konst = FXNVH_K_C1;
      fxnvh_mul(&p->up_c, FXNVH_CMBX_LOCAL_TEXTURE_RGB, FXNVH_CMBX_TMU_CCOLOR, 0);
      fxnvh_mul(&p->dn_c, FXNVH_CMBX_OTHER_TEXTURE_RGB, FXNVH_CMBX_LOCAL_TEXTURE_RGB, 0);
      if (variant == FXNVM_V_MODULATE)
         fxnvh_mul(&p->fbi_c, FXNVH_CMBX_TEXTURE_RGB, FXNVH_CMBX_ITRGB, 0);
      else if (variant == FXNVM_V_INVERSE)
         fxnvh_mul(&p->fbi_c, FXNVH_CMBX_TEXTURE_RGB, FXNVH_CMBX_ITRGB, 1);
      return 1;
   case FXNVH_ST_DOT3:                    /* P2: unit 0's environment as MODULATE, white */
      if (vertex) {
         fxnvh_mul(&p->up_a, FXNVH_CMBX_ITALPHA, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, 0);
         p->up_a.shift = 1;               /* the ratio palette holds half (fxdoom3.h) */
         fxnvh_mul(&p->up_c, FXNVH_CMBX_ITRGB, FXNVH_CMBX_LOCAL_TEXTURE_RGB, 0);
      }
      else {
         fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);
         fxnvh_pass(&p->up_c, FXNVH_CMBX_LOCAL_TEXTURE_RGB);
      }
      return 1;
   default:
      return 0;
   }
}

/* ---- the constants -------------------------------------------------------- */

/* a [0, 1] value as a byte, rounded (NaN and <= 0: 0) - the constant colour
 * C1 as TMU1's constant (fxsetup.h's environment colour truncates; C1 is
 * rounded: half a step closer to GL) */
static __inline unsigned int
fxnvh_byte(float v)
{
   if (!(v > 0.0f))
      return 0u;
   if (v >= 1.0f)
      return 255u;
   return (unsigned int) (v * 255.0f + 0.5f);
}

/* a constant colour as grConstantColorValueExt takes it (the ICD's ABGR) */
static __inline unsigned int
fxnvh_pack(const float c[4])
{
   return fxnvh_byte(c[0]) | fxnvh_byte(c[1]) << 8 | fxnvh_byte(c[2]) << 16
        | fxnvh_byte(c[3]) << 24;
}

/* A constant component's expanded value, 2c - 1, at 1/32768: c x 65536 is
 * exact in a float, + 0.5 too (c clamped to [0, 1]), so every compiler and
 * FPU gives the same integer */
static __inline int
fxnvh_lq(float c)
{
   if (!(c > 0.0f))
      c = 0.0f;
   if (c > 1.0f)
      c = 1.0f;
   return (int) (c * 65536.0f + 0.5f) - 32768;
}

/* the term of a decoded normal n (2c - 255 per channel, fxd3pal.h
 * fxd3p_decode) with the light lq: 255 x (exp C0 . exp n) at 1/32768,
 * clamped to [0, 255 x 32768] (max(0, ...) and the stage clamp) */
static __inline int
fxnvh_term(const int *n, const int lq[3])
{
   int s = n[0] * lq[0] + n[1] * lq[1] + n[2] * lq[2];
   if (s < 0)
      s = 0;
   if (s > 255 * 32768)
      s = 255 * 32768;
   return s;
}

/* a 6-bit palette value as the card reads it back (the 6666 download keeps
 * the top six bits of each channel; the texture unit widens them by
 * repeating the top bits) */
static __inline unsigned int
fxnvh_e6(unsigned int v6)
{
   return (v6 << 2) | (v6 >> 4);
}

/* the 6-bit value whose widened byte is nearest term s (x 32768), as that byte */
static __inline unsigned int
fxnvh_near6(int s)
{
   int g = s >> 17, best = -1, k;
   long bd = 0;
   for (k = g - 1; k <= g + 1; k++) {
      long d;
      if (k < 0 || k > 63)
         continue;
      d = (long) fxnvh_e6((unsigned int) k) * 32768 - s;
      if (d < 0)
         d = -d;
      if (best < 0 || d < bd) {
         best = k;
         bd = d;
      }
   }
   return fxnvh_e6((unsigned int) best);
}

/* A's table for the light lq from decoded normals n: each entry the term's
 * nearest 6-bit value, in A, R, G and B */
static __inline void
fxnvh_amb_build(const int n[256][4], const int lq[3], unsigned int dst[256])
{
   int i;
   for (i = 0; i < 256; i++)
      dst[i] = fxnvh_near6(fxnvh_term(n[i], lq)) * 0x01010101u;
}

/* A unpaletted: the flat normal's term with the light lq, as the constant c
 * that TMU x (c + 1) >> 8 never leaves a whole LSB below GL's f x t / 255:
 * the least c with (c + 1) / 256 >= t / 255, i.e. ceil(256 s / (255 x 32768))
 * - 1 (s <= 255 x 32768, so 256 s fits 32 bits unsigned) */
static __inline unsigned int
fxnvh_ambv_c(const int lq[3])
{
   static const int flat[4] = { 1, 1, 255, 0 };   /* (128, 128, 255) decoded */
   unsigned int s = (unsigned int) fxnvh_term(flat, lq), den = 255u * 32768u, q;
   if (!s)
      return 0u;
   q = (256u * s + den - 1u) / den;
   return q > 256u ? 255u : q - 1u;
}

/* ---- the palette owner ----------------------------------------------------- */

#define FXNVH_PAL_AMB   0x04000000u   /* the table holds A's (its light: d3palNvLq) */
#define FXNVH_PAL_SPEC  0x08000000u   /* reserved: P4's G (steps S4/S5) */
#define FXNVH_PAL_KIND  0x0C000000u

/* the DOT3 key a P2 falls back on (fxsetup.c: a render start that finds no
 * light): the record's own when it holds a DOT3 key (0.1.105's "last light
 * texel"), the last DOT3 key saved when an NV table replaced it, else +Z, the
 * flat normal's own light (0.1.105's "no light seen yet") */
static __inline unsigned int
fxnvh_dot3_key(unsigned int hwkey, unsigned int saved)
{
   if (hwkey & FXD3P_KEY_VALID)
      return hwkey & (FXD3P_KEY_RGB | FXD3P_KEY_COHERENT);
   if ((hwkey & FXNVH_PAL_KIND) && (saved & FXD3P_KEY_VALID))
      return saved & (FXD3P_KEY_RGB | FXD3P_KEY_COHERENT);
   return 0x8080ffu | FXD3P_KEY_COHERENT;
}

/* the last DOT3 key once an NV table is sent: the record's, if it held one
 * (valid whether or not the table still holds it: 0.1.105 keeps the key of a
 * table the global palette replaced, as the last light texel) */
static __inline unsigned int
fxnvh_saved_key(unsigned int hwkey, unsigned int saved)
{
   return (hwkey & FXD3P_KEY_VALID) ? hwkey : saved;
}

/* whether the table already holds A's table for light lq from source table
 * src at generation gen - nothing to build */
static __inline int
fxnvh_amb_keep(int inhw, unsigned int hwkey, const void *hwsrc, unsigned long hwgen,
               const int hwlq[3], const int lq[3], const void *src, unsigned long gen)
{
   return inhw && hwkey == FXNVH_PAL_AMB && hwsrc == src && hwgen == gen
       && hwlq[0] == lq[0] && hwlq[1] == lq[1] && hwlq[2] == lq[2];
}

/* ---- names, for the log --------------------------------------------------- */

static __inline const char *
fxnvh_state_name(int st)
{
   switch (st) {
   case FXNVH_ST_DOT3:       return "p2";
   case FXNVH_ST_DOT3V:      return "p2v";
   case FXNVH_ST_SKIP:       return "drop";
   case FXNVH_ST_NV_ZERO:    return "zero";
   case FXNVH_ST_NV_FALLOFF: return "p1";
   case FXNVH_ST_NV_AMB:     return "a";
   case FXNVH_ST_NV_AMBV:    return "av";
   case FXNVH_ST_NV_COLOR:   return "p35";
   default:                  return "-";
   }
}

#endif /* FXNVHW_H */
