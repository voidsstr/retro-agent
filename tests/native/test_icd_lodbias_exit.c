/* test_icd_lodbias_exit.c - voodoo-cleanroom ICD 0.1.106 (fork retro3dfx-gl, branch retro3dfx-0106):
 * fxSetupLodBias's early exit leaves out only calls that would have done nothing.
 *
 * 0.1.106-quality's I4 (fork 455aae9) ran the whole LOD bias rule at every texture setup. 0.1.106
 * (fork 88d45a2, fxsetup.c) returns at once when fxShadow.sh_lbidle[tmu] == fxMesa. The rule
 * (fxSetupLodBiasRule, 0.1.106-quality's body) sets it after a run that wrote nothing in an idle
 * context: no unit with an application bias, no forced bias, no bias written. A write of any TMU's
 * bias drops it, and so do fxSetupLodBiasChanged (fxDDTexEnv) and the shadow reset's memset.
 *
 * This compiles BOTH versions' text VERBATIM from fxlbexit_pin.h, which
 * tests/python/test_icd0106_lodbias_exit.py generates from the fork and holds to it byte for byte:
 *   Q  455aae9 (unchanged in the merge 61e0fb9)  fxSetupLodBias, fxDDTexEnv's bias block
 *   X  88d45a2  fxSetupLodBiasRule, fxSetupLodBias, fxSetupLodBiasChanged, fxDDTexEnv's bias block
 * It then drives them in lockstep over a model of what calls them (fxsetup.c, fxddtex.c, fxapi.c):
 *   setups: a single-TMU texture on TMU0 or TMU1 for unit 0 or 1 (the pointcast path); one unit's
 *     texture split over both TMUs (TMU0 then TMU1); two-TMU multitexture, which
 *     fxSetupTextureDoubleTMU_NoLock calls with unit 1's texture first: TMU0 <- unit 1 then
 *     TMU1 <- unit 0, or, with the textures resident the other way round (tmu0 = 1), TMU1 <- unit 1
 *     then TMU0 <- unit 0. A one-TMU board has unit 0 and TMU0 only.
 *   glTexEnv(GL_TEXTURE_LOD_BIAS_EXT) on unit 0, 1 or 2 with 0.0, 0.5, 1.0, -0.5 or 9.0. Mesa's
 *     texstate.c calls the driver only when the value changes, and so does the model.
 *   fxSetupShadowReset (memset 0xff, as at a board open). fxMesaMakeCurrent of the other context:
 *     grGlideSetState, then the reset. A context destroyed and created again at the same address:
 *     fxMesaCreateContext's reset.
 *   and, beyond what the real code does, a switch with NO reset. The exit stays equivalent there
 *     too: it does not lean on the reset at a switch.
 * on a Voodoo 3 (Glide opens every TMU at 0.0) and a Voodoo 5 (0.5), under six configurations of the
 * forced bias: none; FX_LOD_BIAS -0.5; FX_LOD_BIAS 0.5 (the Voodoo 5's open bias); AA with
 * RETROGL_AA_LOD_BIAS -0.5 in both contexts or in one; AA with an AA bias of 0. fxForcedLodBias is
 * modelled after its one read of the environment. Its text is the same at both commits, and the
 * Python test holds it to what this model does.
 *
 * Checked after EVERY event:
 *   equivalence  Q and X sent the same grTexLodBiasValue calls (TMU, float bits), in order.
 *   scope        X ran the rule at every setup of a context that is not idle (an application bias
 *                on a unit, a forced bias, or a bias written): the exit is only for an idle context.
 *   fires        in an idle context the rule runs once per TMU, then not again until a reset, a
 *                write or an application bias.
 * Over every sequence of 4 events from the two-TMU alphabet (27 events), every sequence of 6 from
 * the one-TMU alphabet (10) and from a two-TMU core (10), random sequences of 48 events, and the
 * sequences that sink each wrong design (named below).
 *
 * -DFXLBX_PIN_FILE="<pin>" builds a mutant pin (test_icd0106_lodbias_exit.py's mutation check).
 * -DFXLBX_RESET_KEEPS_IDLE models a skip kept outside fxShadow, where the reset cannot drop it.
 * -DFXLBX_NO_SCOPE leaves the scope check out (it shows which mutants change no call at all).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
#include <stdarg.h>

/* the GL / Glide / driver names the pinned text uses (GL/gl.h, glide.h, fxglidew.h, fxdrv.h) */
typedef unsigned int GLuint;
typedef unsigned int GLenum;
typedef float GLfloat;
typedef unsigned char GLboolean;
typedef long GrChipID_t;                          /* glide.h: FxI32 */
#define GL_TRUE 1
#define GL_FALSE 0
#define GL_TEXTURE_LOD_BIAS_EXT 0x8501
#define GR_SSTTYPE_Voodoo3 5                      /* fxglidew.h */
#define GR_SSTTYPE_Voodoo4 6
#define GR_SSTTYPE_Voodoo5 7

#include "fxlodbias_pin.h"                        /* fxlodbias.h: the same at 455aae9 and 88d45a2 */

struct gl_texture_unit { GLfloat LodBias; };
typedef struct {
   struct { GLuint CurrentUnit; struct gl_texture_unit Unit[3]; } Texture;
   struct { GLfloat MaxTextureLodBias; } Const;
} GLcontext;

struct tfxMesaContext {                           /* what the pinned text reads and writes */
   GLcontext *glCtx;
   int type;
   GLboolean fsaa;
   GLboolean lodBiasSet[2];
   GLboolean lodBiasWritten;
};
typedef struct tfxMesaContext *fxMesaContext;

struct shadow {                                   /* fxsetup.c fxShadow: the members the text uses */
   unsigned int sh_lodbias[2];
   void *sh_lbidle[2];
};

struct version { struct tfxMesaContext fx[2]; struct shadow sh; };
static struct world {
   GLcontext gl[2];                               /* the GL side: the same for both versions */
   struct version q, x;
   int cur;                                       /* the current context */
} W;

/* ---- the configuration and the Glide calls ---------------------------------------------- */
static float cfg_env;                             /* FX_LOD_BIAS as read (0 = unset or 0) */
static float cfg_aalb;                            /* fxaalb_cur (RETROGL_AA_LOD_BIAS) */
static int cfg_type;
static GLboolean cfg_fsaa[2];
static unsigned long x_rule_runs;

static float
forced_model(fxMesaContext m)                     /* fxForcedLodBias after its one read */
{
   if (cfg_env != 0.0f)
      return cfg_env;
   return (m && m->fsaa > 1) ? cfg_aalb : 0.0f;
}
static float q_forced(fxMesaContext m) { return forced_model(m); }
static float x_forced(fxMesaContext m) { x_rule_runs++; return forced_model(m); }   /* once per rule run */

struct call { long tmu; unsigned int bits; };
static struct call log_q[8], log_x[8];
static int n_q, n_x;
static unsigned long writes_total;

static unsigned int
fbits(float f)
{
   unsigned int u;
   memcpy(&u, &f, sizeof u);
   return u;
}
static void
q_glide(GrChipID_t tmu, float b)
{
   if (n_q < 8) { log_q[n_q].tmu = tmu; log_q[n_q].bits = fbits(b); }
   n_q++;
}
static void
x_glide(GrChipID_t tmu, float b)
{
   if (n_x < 8) { log_x[n_x].tmu = tmu; log_x[n_x].bits = fbits(b); }
   n_x++;
}
static void
rgl_log_x(const char *fmt, ...)
{
   (void) fmt;
}

/* ---- the two versions, verbatim ---------------------------------------------------------- */
#ifndef FXLBX_PIN_FILE
#define FXLBX_PIN_FILE "fxlbexit_pin.h"
#endif

#define fxSetupLodBias q_setup
#define fxShadow (W.q.sh)
#define grTexLodBiasValue q_glide
#define fxForcedLodBias q_forced
#define FXLBX_PART 1
#include FXLBX_PIN_FILE
#undef FXLBX_PART
#undef fxSetupLodBias
#undef fxShadow
#undef grTexLodBiasValue
#undef fxForcedLodBias

#define fxSetupLodBiasRule x_rule
#define fxSetupLodBias x_setup
#define fxSetupLodBiasChanged x_changed
#define fxShadow (W.x.sh)
#define grTexLodBiasValue x_glide
#define fxForcedLodBias x_forced
#define FXLBX_PART 2
#include FXLBX_PIN_FILE
#undef FXLBX_PART

static void
q_texenv(GLcontext *ctx, fxMesaContext fxMesa, GLenum pname, const GLfloat *param)
{
#define FXLBX_PART 3
#include FXLBX_PIN_FILE
#undef FXLBX_PART
}

static void
x_texenv(GLcontext *ctx, fxMesaContext fxMesa, GLenum pname, const GLfloat *param)
{
#define FXLBX_PART 4
#include FXLBX_PIN_FILE
#undef FXLBX_PART
}

/* ---- the model of the callers ------------------------------------------------------------- */
enum { K_SETUP1, K_PAIR, K_ENV, K_RESET, K_MK, K_RECREATE, K_MK_NORESET };
struct ev { int kind, a, b, c, d; };
static const float VALS[5] = { 0.0f, 0.5f, 1.0f, -0.5f, 9.0f };

#define S(t, u)   { K_SETUP1, t, u, 0, 0 }        /* fxSetupSingleTMU_NoLock pointcast: TMU t <- unit u */
#define SPLIT(u)  { K_PAIR, 0, u, 1, u }          /* FX_TMU_SPLIT: TMU0 then TMU1, the same unit */
#define DSTD      { K_PAIR, 0, 1, 1, 0 }          /* two-TMU: TMU0 <- unit 1, then TMU1 <- unit 0 */
#define DREV      { K_PAIR, 1, 1, 0, 0 }          /* two-TMU, textures swapped: TMU1 <- 1, TMU0 <- 0 */
#define ENV(u, i) { K_ENV, u, i, 0, 0 }           /* glTexEnv bias VALS[i] on unit u */
#define RST       { K_RESET, 0, 0, 0, 0 }
#define MK        { K_MK, 0, 0, 0, 0 }
#define RECR      { K_RECREATE, 0, 0, 0, 0 }
#define NORS      { K_MK_NORESET, 0, 0, 0, 0 }

static const struct ev A_TWO[] = {               /* every event, two TMUs */
   S(0, 0), S(0, 1), S(1, 0), S(1, 1), SPLIT(0), SPLIT(1), DSTD, DREV,
   ENV(0, 0), ENV(0, 1), ENV(0, 2), ENV(0, 3), ENV(0, 4),
   ENV(1, 0), ENV(1, 1), ENV(1, 2), ENV(1, 3), ENV(1, 4),
   ENV(2, 0), ENV(2, 1), ENV(2, 2), ENV(2, 3), ENV(2, 4),
   RST, MK, RECR, NORS,
};
static const struct ev A_ONE[] = {               /* a one-TMU board: unit 0 on TMU0 */
   S(0, 0), ENV(0, 0), ENV(0, 1), ENV(0, 2), ENV(0, 3), ENV(0, 4), RST, MK, RECR, NORS,
};
static const struct ev A_CORE[] = {              /* two TMUs, the events that matter, deeper */
   S(0, 0), S(1, 1), S(0, 1), DSTD, DREV, ENV(0, 2), ENV(1, 1), RST, MK, NORS,
};
#define N_OF(a) ((int) (sizeof (a) / sizeof (a)[0]))

static void
ev_name(const struct ev *v, char *buf, size_t n)
{
   switch (v->kind) {
   case K_SETUP1: snprintf(buf, n, "setup TMU%d<-unit%d", v->a, v->b); break;
   case K_PAIR: snprintf(buf, n, "setup TMU%d<-unit%d + TMU%d<-unit%d", v->a, v->b, v->c, v->d); break;
   case K_ENV: snprintf(buf, n, "texenv unit%d %g", v->a, (double) VALS[v->b]); break;
   case K_RESET: snprintf(buf, n, "shadow reset"); break;
   case K_MK: snprintf(buf, n, "make the other context current"); break;
   case K_RECREATE: snprintf(buf, n, "recreate the other context"); break;
   default: snprintf(buf, n, "switch WITHOUT a reset"); break;
   }
}

static void
fresh(int i)
{
   int u;
   memset(&W.gl[i], 0, sizeof W.gl[i]);
   for (u = 0; u < 3; u++)
      W.gl[i].Texture.Unit[u].LodBias = 0.0f;
   W.gl[i].Const.MaxTextureLodBias = 8.0f;     /* fxdd.c: ctx->Const.MaxTextureLodBias = 8 */
   memset(&W.q.fx[i], 0, sizeof W.q.fx[i]);    /* CALLOC_STRUCT */
   memset(&W.x.fx[i], 0, sizeof W.x.fx[i]);
   W.q.fx[i].glCtx = W.x.fx[i].glCtx = &W.gl[i];
   W.q.fx[i].type = W.x.fx[i].type = cfg_type;
   W.q.fx[i].fsaa = W.x.fx[i].fsaa = cfg_fsaa[i];
}

static void
shadow_reset(void)                               /* fxSetupShadowReset: memset(&fxShadow, 0xff, ...) */
{
#ifdef FXLBX_RESET_KEEPS_IDLE
   void *keep0 = W.x.sh.sh_lbidle[0], *keep1 = W.x.sh.sh_lbidle[1];
#endif
   memset(&W.q.sh, 0xff, sizeof W.q.sh);
   memset(&W.x.sh, 0xff, sizeof W.x.sh);
#ifdef FXLBX_RESET_KEEPS_IDLE
   W.x.sh.sh_lbidle[0] = keep0;
   W.x.sh.sh_lbidle[1] = keep1;
#endif
}

static void
world_init(void)
{
   memset(&W, 0, sizeof W);                    /* the DLL's statics: fxShadow all zero */
   fresh(0);
   shadow_reset();                             /* fxMesaCreateContext(A) */
   fresh(1);
   shadow_reset();                             /* fxMesaCreateContext(B) */
   W.cur = 0;
   shadow_reset();                             /* fxMesaMakeCurrent(A): from none, the switch path */
}

/* ---- checks ------------------------------------------------------------------------------- */
static int failed, failed_equiv, failed_scope, failed_fires;
static int phase_failed, shown_equiv, shown_scope, shown_fires;  /* each phase stops at its first */
static unsigned long exits_fired, setups_total;
static const char *cur_cfg;
static struct ev seq[64];
static int seq_n;

static void
new_phase(void)
{
   phase_failed = shown_equiv = shown_scope = shown_fires = 0;
}

static void
fail_now(const char *kind, const char *why)
{
   int *n = kind[0] == 'e' ? &failed_equiv : kind[0] == 's' ? &failed_scope : &failed_fires;
   int *shown = kind[0] == 'e' ? &shown_equiv : kind[0] == 's' ? &shown_scope : &shown_fires;
   char name[64];
   int i;
   failed++;
   phase_failed++;
   (*n)++;
   if ((*shown)++)
      return;                                     /* a phase shows the first failure of each kind */
   printf("FAIL %s: %s | %s\n", kind, cur_cfg, why);
   printf("    sequence:");
   for (i = 0; i < seq_n; i++) {
      ev_name(&seq[i], name, sizeof name);
      printf("%s %s", i ? "," : "", name);
   }
   printf("\n");
}

static int
idle_now(fxMesaContext m)                         /* the context the exit is for */
{
   return !m->lodBiasSet[0] && !m->lodBiasSet[1] && forced_model(m) == 0.0f && !m->lodBiasWritten;
}

static void
setup_call(int tmu, int unit)
{
   fxMesaContext mq = &W.q.fx[W.cur], mx = &W.x.fx[W.cur];
   const int idle = idle_now(mx);
   const unsigned long r0 = x_rule_runs;
   q_setup(mq, tmu, unit);
   x_setup(mx, tmu, unit);
   setups_total++;
   if (x_rule_runs == r0) {
      exits_fired++;
#ifndef FXLBX_NO_SCOPE
      if (!idle)
         fail_now("scope", "the exit fired in a context that is not idle (an application bias, a "
                           "forced bias or a bias written): the rule must run there");
#else
      (void) idle;
#endif
   }
}

static void
step(const struct ev *v)
{
   int i;
   n_q = n_x = 0;
   switch (v->kind) {
   case K_SETUP1:
      setup_call(v->a, v->b);
      break;
   case K_PAIR:
      setup_call(v->a, v->b);
      setup_call(v->c, v->d);
      break;
   case K_ENV: {
      GLcontext *g = &W.gl[W.cur];
      GLfloat val = VALS[v->b];
      if (g->Texture.Unit[v->a].LodBias == val)  /* Mesa texstate.c: unchanged -> no driver call */
         break;
      g->Texture.Unit[v->a].LodBias = val;
      g->Texture.CurrentUnit = (GLuint) v->a;
      q_texenv(g, &W.q.fx[W.cur], GL_TEXTURE_LOD_BIAS_EXT, &val);
      x_texenv(g, &W.x.fx[W.cur], GL_TEXTURE_LOD_BIAS_EXT, &val);
      break;
   }
   case K_RESET:
      shadow_reset();
      break;
   case K_MK:                                     /* fxMesaMakeCurrent(other): SetState, then the reset */
      W.cur ^= 1;
      shadow_reset();
      break;
   case K_RECREATE:                               /* the other context destroyed, created again */
      fresh(W.cur ^ 1);
      shadow_reset();
      break;
   case K_MK_NORESET:
      W.cur ^= 1;
      break;
   }
   writes_total += (unsigned long) n_q;
   if (n_q != n_x || n_q > 8 || memcmp(log_q, log_x, (size_t) n_q * sizeof log_q[0]) != 0) {
      char why[200];
      int k = n_q < n_x ? n_q : n_x;
      for (i = 0; i < k && i < 8; i++)
         if (log_q[i].tmu != log_x[i].tmu || log_q[i].bits != log_x[i].bits)
            break;
      snprintf(why, sizeof why, "after the last event 0.1.106-quality sent %d grTexLodBiasValue "
               "call(s), 0.1.106 sent %d (first difference at call %d)", n_q, n_x, i + 1);
      fail_now("equivalence", why);
   }
}

static void
dfs(const struct ev *alpha, int nev, int d, int maxd, unsigned long *count)
{
   struct world saved;
   int e;
   if (d == maxd || phase_failed)
      return;
   saved = W;
   for (e = 0; e < nev && !phase_failed; e++) {
      seq[d] = alpha[e];
      seq_n = d + 1;
      step(&alpha[e]);
      if (d + 1 == maxd)
         (*count)++;
      dfs(alpha, nev, d + 1, maxd, count);
      W = saved;
   }
}

static unsigned int rng;
static unsigned int
xs32(void)
{
   rng ^= rng << 13;
   rng ^= rng >> 17;
   rng ^= rng << 5;
   return rng;
}

/* ---- configurations ------------------------------------------------------------------------ */
struct cfg { const char *name; float env, aalb; GLboolean fsaa0, fsaa1; };
static const struct cfg CFGS[] = {
   { "nothing forced",                                 0.0f,  0.0f, 1, 1 },
   { "FX_LOD_BIAS=-0.5",                              -0.5f,  0.0f, 1, 1 },
   { "FX_LOD_BIAS=0.5 (the Voodoo 5's open bias)",     0.5f,  0.0f, 1, 1 },
   { "AA 4x, RETROGL_AA_LOD_BIAS -0.5, both contexts", 0.0f, -0.5f, 4, 4 },
   { "AA 4x in context A only, AA bias -0.5",          0.0f, -0.5f, 4, 1 },
   { "AA 4x, AA bias 0",                               0.0f,  0.0f, 4, 4 },
};
#define N_CFGS N_OF(CFGS)
struct board { const char *name; int type; };
static const struct board BOARDS[] = {
   { "Voodoo 3 (Glide opens every TMU at 0.0)", GR_SSTTYPE_Voodoo3 },
   { "Voodoo 5 (Glide opens every TMU at 0.5)", GR_SSTTYPE_Voodoo5 },
};
static char cfg_label[160];

static void
use_cfg(const struct cfg *c, const struct board *b)
{
   cfg_env = c->env;
   cfg_aalb = c->aalb;
   cfg_fsaa[0] = c->fsaa0;
   cfg_fsaa[1] = c->fsaa1;
   cfg_type = b->type;
   snprintf(cfg_label, sizeof cfg_label, "%s, %s", b->name, c->name);
   cur_cfg = cfg_label;
}

static void
exhaustive(const char *what, const struct ev *alpha, int nev, int depth)
{
   unsigned long count = 0;
   int ci, bi;
   new_phase();
   for (ci = 0; ci < N_CFGS && !phase_failed; ci++)
      for (bi = 0; bi < 2 && !phase_failed; bi++) {
         use_cfg(&CFGS[ci], &BOARDS[bi]);
         world_init();
         dfs(alpha, nev, 0, depth, &count);
      }
   printf("exhaustive, %s: %lu sequences of %d events (%d events, 2 boards, %d configurations) %s\n",
          what, count, depth, nev, N_CFGS, phase_failed ? "FAILED" : "ok");
}

/* the sequences that sink each wrong design, by name (each passes on 0.1.106) */
struct named { const char *name; int cfg, board, n; struct ev ev[10]; };
static const struct named NAMED[] = {
   { "an exit for the whole idle context skips TMU1's reset-to-open step; its first setup after the "
     "context's first write writes again", 0, 1, 5,
     { S(0, 0), S(1, 0), ENV(0, 2), S(0, 0), S(1, 1) } },
   { "the exit fires with an application bias set on the unit a TMU samples next", 0, 0, 3,
     { ENV(1, 2), S(0, 0), S(0, 1) } },
   { "an application bias set while the exit holds must drop it", 0, 1, 3,
     { S(0, 0), ENV(0, 2), S(0, 0) } },
   { "a shadow reset must drop the exit", 0, 1, 6,
     { S(0, 0), RST, S(0, 0), ENV(1, 2), S(1, 1), S(0, 0) } },
   { "another context's write (no reset between) must drop the exit", 0, 1, 8,
     { NORS, ENV(0, 2), NORS, S(0, 0), NORS, S(0, 0), NORS, S(0, 0) } },
   { "a forced bias equal to the open bias writes nothing, and still no exit", 2, 1, 3,
     { S(0, 0), S(0, 0), S(0, 0) } },
   { "a context that wrote a bias (another context's left in the shadow) gets no exit", 0, 1, 7,
     { NORS, ENV(0, 2), S(0, 0), NORS, S(0, 0), S(0, 0), S(0, 0) } },
};

static void
run_named(const struct named *s)
{
   int i;
   new_phase();
   use_cfg(&CFGS[s->cfg], &BOARDS[s->board]);
   world_init();
   seq_n = 0;
   for (i = 0; i < s->n && !phase_failed; i++) {
      seq[seq_n++] = s->ev[i];
      step(&s->ev[i]);
   }
   printf("%s named: %s\n", phase_failed ? "FAIL" : "ok", s->name);
}

/* where the exit must fire: each step with the rule runs it must cost (-1 = not counted) */
struct firing { const char *name; int cfg, n; struct ev ev[18]; int runs[18]; };
static const struct firing FIRES[] = {
   { "an idle context runs the rule once per TMU per reset, write or application bias", 0, 17,
     { DSTD, DSTD, SPLIT(0), S(1, 1), ENV(2, 2), DSTD, DSTD, RST, DREV, DSTD, MK, DSTD, DREV,
       MK, DSTD, S(0, 0), S(1, 0) },
     { 2, 0, 0, 0, -1, 2, 0, -1, 2, 0, -1, 2, 0, -1, 2, 0, 0 } },
   { "AA in context A only: A runs the rule at every setup, B gets the exit", 4, 8,
     { DSTD, DSTD, S(0, 0), MK, DSTD, DSTD, MK, DSTD },
     { 2, 2, 1, -1, 2, 0, -1, 2 } },
};

static void
run_fires(void)
{
   int f, bi, i, before;
   for (f = 0; f < N_OF(FIRES); f++) {
      new_phase();
      before = failed_fires;
      for (bi = 0; bi < 2; bi++) {
         const struct firing *s = &FIRES[f];
         use_cfg(&CFGS[s->cfg], &BOARDS[bi]);
         world_init();
         seq_n = 0;
         for (i = 0; i < s->n; i++) {
            const unsigned long r0 = x_rule_runs;
            seq[seq_n++] = s->ev[i];
            step(&s->ev[i]);
            if (s->runs[i] >= 0 && (long) (x_rule_runs - r0) != s->runs[i]) {
               char why[200];
               snprintf(why, sizeof why, "%s: the rule ran %lu time(s) at this step, expected %d",
                        s->name, x_rule_runs - r0, s->runs[i]);
               fail_now("fires", why);
            }
         }
      }
      printf("%s fires: %s\n", failed_fires != before ? "FAIL" : "ok", FIRES[f].name);
   }
}

int
main(void)
{
   unsigned long rnd = 0;
   int ci, bi, i, k;

   run_fires();
   for (i = 0; i < N_OF(NAMED); i++)
      run_named(&NAMED[i]);
   exhaustive("two TMUs", A_TWO, N_OF(A_TWO), 4);
   exhaustive("one TMU", A_ONE, N_OF(A_ONE), 6);
   exhaustive("two-TMU core", A_CORE, N_OF(A_CORE), 6);
   new_phase();
   for (ci = 0; ci < N_CFGS && !phase_failed; ci++)
      for (bi = 0; bi < 2 && !phase_failed; bi++) {
         use_cfg(&CFGS[ci], &BOARDS[bi]);
         rng = 0x9e3779b9u ^ (unsigned int) (ci * 131 + bi * 7 + 1);
         for (k = 0; k < 1500 && !phase_failed; k++, rnd++) {
            world_init();
            seq_n = 0;
            for (i = 0; i < 48 && !phase_failed; i++) {
               seq[seq_n] = A_TWO[xs32() % (unsigned int) N_OF(A_TWO)];
               step(&seq[seq_n++]);
            }
         }
      }
   printf("%s random: %lu sequences of 48 events, the no-reset switch included\n",
          phase_failed ? "FAIL" : "ok", rnd);
   printf("setups %lu, exits fired %lu, rule runs %lu, grTexLodBiasValue calls %lu (each version)\n",
          setups_total, exits_fired, x_rule_runs, writes_total);
   if (failed) {
      printf("FAILED: %d failure(s) (equivalence %d, scope %d, fires %d)\n", failed, failed_equiv,
             failed_scope, failed_fires);
      return 1;
   }
   printf("PASSED: the exit leaves out only calls that would have done nothing\n");
   return 0;
}
