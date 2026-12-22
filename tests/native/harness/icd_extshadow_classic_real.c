/* icd_extshadow_classic_real.c - the classic combine shadow (ICD 0.1.52,
 * fxsetup.c fxShadow.sh_ccomb / sh_acomb / sh_tcomb) after a Napalm combine
 * EXTENSION call, through the REAL wrappers of our ICD (fork retro3dfx-gl):
 * tests/python/test_icd_extshadow_classic_real.py extracts VERBATIM from
 * fxsetup.c the fxShadow declaration and the six wrappers
 *   fx_sh_grTexCombine, fx_sh_grAlphaCombine, fx_sh_grColorCombine,
 *   fx_sh_grColorCombineExt, fx_sh_grAlphaCombineExt, fx_sh_grTexCombineExtPair
 * into extshadow_extract.inc, with the fork's own fxstatetex.h, and builds this
 * file twice: the 0.1.106-quality source (I5, fork 18e4f5d) and (OLD_SOURCE)
 * 0.1.104's (fork 372aa8a).
 *
 *   I5: an extension call changes what the classic shadow describes - a
 *   grColorCombineExt / grAlphaCombineExt turns GR_COMBINEEXT_MODE on, a
 *   grTex{Alpha,Color}CombineExt pair rewrites the bits grTexCombine set - so
 *   the classic shadow must be dropped. Up to 0.1.105 it was dropped only with
 *   RETROGL_EXT_SHADOW on (the default since 0.1.89): with it off, a classic
 *   call repeating the last one SENT was skipped while the card was in the
 *   extended mode - on Napalm the TMU1-texture path's TMU0 passthrough after a
 *   multitextured setup.
 *
 * The "card" is a model of the state those Glide calls leave (h5 Glide
 * distate.c / gtex.c): the last classic and extended arguments of each
 * combine unit, GR_COMBINEEXT_MODE, and per TMU whether its extended combine
 * is in force. A REFERENCE card receives every call, unshadowed; the card
 * behind the wrappers must equal it after every step. With the shadow ON the
 * Glide call stream of the old and the new source must be the same call for
 * call - printed as a hash, compared by the python side - which is the
 * "no frame changes in the default configuration" half of the fix.
 *
 * Output: "ok <check>" / "FAIL <check>: ..." lines, "stream <mode> <hash>",
 * then "PASSED: 0 failure(s)" or "FAILED: <n> failure(s)".
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- Glide's types as far as the wrappers use them (glide.h / g3ext.h) */
typedef unsigned int FxU32;
typedef int FxBool;
typedef int GrChipID_t;
typedef int GrCombineFunction_t, GrCombineFactor_t, GrCombineLocal_t, GrCombineOther_t;
typedef int GrCCUColor_t, GrACUColor_t, GrTCCUColor_t, GrTACUColor_t, GrCombineMode_t;
typedef unsigned int GrColor_t;
#define GR_TMU0 0
#define GR_TMU1 1

/* fxdrv.h */
struct tdfx_combine_color_ext {
   GrCCUColor_t SourceA; GrCombineMode_t ModeA; GrCCUColor_t SourceB; GrCombineMode_t ModeB;
   GrCCUColor_t SourceC; FxBool InvertC; GrCCUColor_t SourceD; FxBool InvertD;
   FxU32 Shift; FxBool Invert;
};
struct tdfx_combine_alpha_ext {
   GrACUColor_t SourceA; GrCombineMode_t ModeA; GrACUColor_t SourceB; GrCombineMode_t ModeB;
   GrACUColor_t SourceC; FxBool InvertC; GrACUColor_t SourceD; FxBool InvertD;
   FxU32 Shift; FxBool Invert;
};

typedef void (*ext_cc_fn)(GrCCUColor_t, GrCombineMode_t, GrCCUColor_t, GrCombineMode_t,
                          GrCCUColor_t, FxBool, GrCCUColor_t, FxBool, FxU32, FxBool);
typedef void (*ext_tc_fn)(GrChipID_t, int, GrCombineMode_t, int, GrCombineMode_t,
                          int, FxBool, int, FxBool, FxU32, FxBool);
typedef struct {
   struct {
      ext_cc_fn grColorCombineExt, grAlphaCombineExt;
      ext_tc_fn grTexAlphaCombineExt, grTexColorCombineExt;
   } Glide;
} tfxMesaContext, *fxMesaContext;

/* fxsetup.c's FX_PROFILE counters the classic tex wrapper bumps */
unsigned long fxp_texcomb_issued, fxp_texcomb_skipped;

/* ---- the card ---------------------------------------------------------- */
typedef struct {
   int ccomb[5], acomb[5];             /* last classic grColorCombine / grAlphaCombine */
   int ccext[10], acext[10];           /* last grColorCombineExt / grAlphaCombineExt */
   int combineext;                     /* GR_COMBINEEXT_MODE */
   int tcomb[2][6];                    /* last grTexCombine per TMU */
   int tpair[2][20];                   /* last extended pair per TMU */
   int tmu_ext[2];                     /* the TMU's extended combine in force */
   int mask_touched[2];                /* a pair on the OTHER TMU ORed into this TMU's mask bit */
} card;

static card hw, ref;                   /* behind the wrappers / every call, unshadowed */
static card *cur = &hw;                /* which card the Glide entry points drive */
static unsigned long long stream_hash = 1469598103934665603ULL;
static long calls;

static void h(int v)
{
   stream_hash = (stream_hash ^ (unsigned) v) * 1099511628211ULL;
}

static void grTexCombine(GrChipID_t t, GrCombineFunction_t rf, GrCombineFactor_t rfac,
                         GrCombineFunction_t af, GrCombineFactor_t afac, FxBool rinv, FxBool ainv)
{
   int a[6] = { rf, rfac, af, afac, rinv, ainv }, i;
   memcpy(cur->tcomb[t], a, sizeof a);
   cur->tmu_ext[t] = 0;                /* grTexCombine clears the TMU's extended bits */
   cur->mask_touched[t] = 0;           /* and resets its tmuMaskShadow bit */
   if (cur == &hw) { calls++; h(1); h(t); for (i = 0; i < 6; i++) h(a[i]); }
}

static void grColorCombine(GrCombineFunction_t f, GrCombineFactor_t fac, GrCombineLocal_t l,
                           GrCombineOther_t o, FxBool inv)
{
   int a[5] = { f, fac, l, o, inv }, i;
   memcpy(cur->ccomb, a, sizeof a);
   cur->combineext = 0;                /* a classic combine turns GR_COMBINEEXT_MODE off */
   if (cur == &hw) { calls++; h(2); for (i = 0; i < 5; i++) h(a[i]); }
}

static void grAlphaCombine(GrCombineFunction_t f, GrCombineFactor_t fac, GrCombineLocal_t l,
                           GrCombineOther_t o, FxBool inv)
{
   int a[5] = { f, fac, l, o, inv }, i;
   memcpy(cur->acomb, a, sizeof a);
   cur->combineext = 0;
   if (cur == &hw) { calls++; h(3); for (i = 0; i < 5; i++) h(a[i]); }
}

static void glide_cc_ext(GrCCUColor_t a, GrCombineMode_t am, GrCCUColor_t b, GrCombineMode_t bm,
                         GrCCUColor_t c, FxBool ci, GrCCUColor_t d, FxBool di, FxU32 s, FxBool inv)
{
   int v[10] = { a, am, b, bm, c, ci, d, di, (int) s, inv }, i;
   memcpy(cur->ccext, v, sizeof v);
   cur->combineext = 1;
   if (cur == &hw) { calls++; h(4); for (i = 0; i < 10; i++) h(v[i]); }
}

static void glide_ac_ext(GrACUColor_t a, GrCombineMode_t am, GrACUColor_t b, GrCombineMode_t bm,
                         GrACUColor_t c, FxBool ci, GrACUColor_t d, FxBool di, FxU32 s, FxBool inv)
{
   int v[10] = { a, am, b, bm, c, ci, d, di, (int) s, inv }, i;
   memcpy(cur->acext, v, sizeof v);
   cur->combineext = 1;
   if (cur == &hw) { calls++; h(5); for (i = 0; i < 10; i++) h(v[i]); }
}

static void glide_tex_ext(int half, GrChipID_t t, int a, GrCombineMode_t am, int b,
                          GrCombineMode_t bm, int c, FxBool ci, int d, FxBool di, FxU32 s, FxBool inv)
{
   int v[10] = { a, am, b, bm, c, ci, d, di, (int) s, inv }, i;
   memcpy(&cur->tpair[t][half * 10], v, sizeof v);
   cur->tmu_ext[t] = 1;
   cur->mask_touched[!t] = 1;          /* ORs into the other TMU's mask bit */
   if (cur == &hw) { calls++; h(6 + half); h(t); for (i = 0; i < 10; i++) h(v[i]); }
}

static void glide_tac_ext(GrChipID_t t, int a, GrCombineMode_t am, int b, GrCombineMode_t bm,
                          int c, FxBool ci, int d, FxBool di, FxU32 s, FxBool inv)
{
   glide_tex_ext(0, t, a, am, b, bm, c, ci, d, di, s, inv);
}

static void glide_tcc_ext(GrChipID_t t, int a, GrCombineMode_t am, int b, GrCombineMode_t bm,
                          int c, FxBool ci, int d, FxBool di, FxU32 s, FxBool inv)
{
   glide_tex_ext(1, t, a, am, b, bm, c, ci, d, di, s, inv);
}

#include "extshadow_extract.inc"   /* fxShadow, fxst, fxst_on and the six wrappers */

static tfxMesaContext ctxs = { { glide_cc_ext, glide_ac_ext, glide_tac_ext, glide_tcc_ext } };
static fxMesaContext fxMesa = &ctxs;

/* a board open: Glide's registers at their defaults, the ICD's shadows reset
 * (fxSetupShadowReset: memset 0xff, fxst_reset) */
static void board_open(int shadow_on)
{
   memset(&hw, 0, sizeof hw);
   memset(&ref, 0, sizeof ref);
   memset(&fxShadow, 0xff, sizeof fxShadow);
   fxst_on = shadow_on;
   memset(&fxst, 0, sizeof fxst);
   fxst_reset(&fxst);
}

/* ---- the calls the ICD's Napalm setup makes, each to both cards -------- */
static void do_cc(int f, int fac, int l, int o, int inv)
{
   cur = &ref; grColorCombine(f, fac, l, o, inv);
   cur = &hw;  fx_sh_grColorCombine(f, fac, l, o, inv);
}
static void do_ac(int f, int fac, int l, int o, int inv)
{
   cur = &ref; grAlphaCombine(f, fac, l, o, inv);
   cur = &hw;  fx_sh_grAlphaCombine(f, fac, l, o, inv);
}
static void do_tc(int t, int rf, int rfac, int af, int afac)
{
   cur = &ref; grTexCombine(t, rf, rfac, af, afac, 0, 0);
   cur = &hw;  fx_sh_grTexCombine(t, rf, rfac, af, afac, 0, 0);
}
static void do_ccx(int k)
{
   cur = &ref; glide_cc_ext(k, 1, k + 1, 2, 3, 0, 4, 0, 0, 0);
   cur = &hw;  fx_sh_grColorCombineExt(fxMesa, k, 1, k + 1, 2, 3, 0, 4, 0, 0, 0);
}
static void do_acx(int k)
{
   cur = &ref; glide_ac_ext(k, 1, k + 2, 2, 3, 0, 4, 0, 0, 0);
   cur = &hw;  fx_sh_grAlphaCombineExt(fxMesa, k, 1, k + 2, 2, 3, 0, 4, 0, 0, 0);
}
static void do_pair(int t, int k)
{
   struct tdfx_combine_alpha_ext al = { k, 1, 2, 1, 3, 0, 4, 0, 0, 0 };
   struct tdfx_combine_color_ext co = { k + 5, 1, 2, 1, 3, 0, 4, 0, 0, 0 };
   cur = &ref;
   glide_tac_ext(t, al.SourceA, al.ModeA, al.SourceB, al.ModeB, al.SourceC, al.InvertC,
                 al.SourceD, al.InvertD, al.Shift, al.Invert);
   glide_tcc_ext(t, co.SourceA, co.ModeA, co.SourceB, co.ModeB, co.SourceC, co.InvertC,
                 co.SourceD, co.InvertD, co.Shift, co.Invert);
   cur = &hw;
   fx_sh_grTexCombineExtPair(fxMesa, t, &al, &co);
}

static int fails;
static void check(int ok, const char *what, const char *why)
{
   if (ok) printf("ok %s\n", what);
   else { printf("FAIL %s: %s\n", what, why); fails++; }
}

static int same(void) { return memcmp(&hw, &ref, sizeof hw) == 0; }

/* a classic call after an extended one: the card must be back on the classic */
static void scenarios(int shadow_on, const char *tag)
{
   char name[200];

   board_open(shadow_on);
   do_cc(1, 2, 3, 4, 0);
   do_ccx(7);
   do_cc(1, 2, 3, 4, 0);
   snprintf(name, sizeof name, "%s: grColorCombine after grColorCombineExt reaches the card", tag);
   check(same() && hw.combineext == 0, name, "the classic combine was skipped: the card stays in GR_COMBINEEXT_MODE");

   board_open(shadow_on);
   do_ac(1, 2, 3, 4, 0);
   do_acx(9);
   do_ac(1, 2, 3, 4, 0);
   snprintf(name, sizeof name, "%s: grAlphaCombine after grAlphaCombineExt reaches the card", tag);
   check(same() && hw.combineext == 0, name, "the classic alpha combine was skipped");

   board_open(shadow_on);
   do_cc(1, 2, 3, 4, 0);
   do_ac(5, 6, 7, 8, 0);
   do_acx(9);                          /* the ALPHA extension turns the mode on for both */
   do_cc(1, 2, 3, 4, 0);
   do_ac(5, 6, 7, 8, 0);
   snprintf(name, sizeof name, "%s: both classic combines after an alpha extension", tag);
   check(same() && hw.combineext == 0, name, "a classic combine was skipped after the other unit's extension");

   board_open(shadow_on);
   do_tc(0, 1, 1, 1, 1);               /* TMU0 passthrough (a TMU1 texture) */
   do_pair(0, 3);                      /* a multitextured setup: TMU0 on the extended combine */
   do_tc(0, 1, 1, 1, 1);               /* the next TMU1 texture: passthrough again */
   snprintf(name, sizeof name, "%s: TMU0 passthrough after a multitextured setup reaches the card", tag);
   check(same() && hw.tmu_ext[0] == 0, name,
         "the passthrough grTexCombine was skipped: TMU0 stays on the multitexture combine");

   board_open(shadow_on);
   do_tc(0, 1, 1, 1, 1);
   do_tc(1, 2, 2, 2, 2);
   do_pair(1, 4);                      /* a pair on TMU1 touches TMU0's mask bit */
   do_tc(0, 1, 1, 1, 1);
   snprintf(name, sizeof name, "%s: a pair on one TMU drops the classic shadow of the other", tag);
   check(same() && hw.mask_touched[0] == 0, name, "TMU0's classic combine was skipped after TMU1's pair");
}

/* long random streams: every step equal to the reference; the Glide call
 * stream hashed for the cross-build comparison */
static void random_streams(int shadow_on, const char *tag)
{
   unsigned seed = 4242u;
   int run, step, diverged = 0;
   char name[200];
   stream_hash = 1469598103934665603ULL;
   calls = 0;
   for (run = 0; run < 300; run++) {
      board_open(shadow_on);
      for (step = 0; step < 200; step++) {
         int k;
         seed = seed * 1103515245u + 12345u;
         k = (seed >> 8) & 3;
         switch ((seed >> 16) % 6) {
         case 0: do_cc(k, 1, 2, 3, 0); break;
         case 1: do_ac(k, 1, 2, 3, 0); break;
         case 2: do_tc((seed >> 20) & 1, k, 1, k, 1); break;
         case 3: do_ccx(k); break;
         case 4: do_acx(k); break;
         default: do_pair((seed >> 21) & 1, k); break;
         }
         if (!same())
            diverged++;
      }
   }
   snprintf(name, sizeof name, "%s: random streams leave the card as every call unshadowed would", tag);
   {
      char why[96];
      snprintf(why, sizeof why, "%d of 60000 steps diverged", diverged);
      check(diverged == 0, name, why);
   }
   printf("stream %s %016llx %ld\n", tag, stream_hash, calls);
}

int main(void)
{
   scenarios(1, "shadow on");
   scenarios(0, "shadow off");
   random_streams(1, "on");
   random_streams(0, "off");
   if (fails) { printf("FAILED: %d failure(s)\n", fails); return 1; }
   printf("PASSED: 0 failure(s)\n");
   return 0;
}
