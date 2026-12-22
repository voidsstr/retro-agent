/* icd_lodbias_real.c - the texture LOD bias every TMU ends up with, through the
 * REAL code of the ICD (fork retro3dfx-gl): tests/python/test_icd_lodbias_real.py
 * extracts VERBATIM, at one fork commit,
 *   fxsetup.c  the fxShadow declaration, fxSetupShadowReset, fxForcedLodBias,
 *              fxSetupLodBias (0.1.106 I4), fxSetupSingleTMU_NoLock,
 *              fxSetupDoubleTMU_NoLock
 *   fxddtex.c  fxDDTexEnv
 *   fxapi.c    fxMesaCurrentCtx and fxMesaMakeCurrent
 *   fxlodbias.h (0.1.106 I4) as it is
 * into lodbias_extract.inc, and builds this file against
 *   NEW  0.1.106-quality after the review (fork 455aae9),
 *   PRE  0.1.106-quality as first built (fork de2357b: rule 3 = h5's 0.5 on
 *        every board, the shadow's reset fill always written),
 *   OLD  0.1.104 (fork 372aa8a: fxDDTexEnv wrote both TMUs, the single-TMU
 *        setup a non-zero forced bias, the two-TMU setup none).
 *
 * The Glide underneath is a small model: each TMU's bias register holds the
 * value last given (grTexLodBiasValue), compared BEFORE Glide's own additions;
 * the board open (grSstWinOpen's assertDefaultState) gives every TMU the
 * board's open-time bias - 0.5 on a Voodoo 4/5 (h5 gsst.c), 0.0 on a Voodoo 3
 * (h3 gsst.c; cvg and sst1 too) - argv[2] "v5" or "v3" picks the board;
 * grGlideGetState / grGlideSetState save and restore the registers, as every
 * Glide 3 does with the TMUs' tLOD. fxMesaCreateContext is modelled by its
 * three steps that matter here, in its order (pinned by the Python test):
 * the board open, fxSetupShadowReset (fxapi.c), fxDDInitFxMesaContext's
 * grGlideGetState (fxdd.c). Every other call is the fork's own.
 *
 * The spec every check holds the code to (I4's rule): after each setup, every
 * TMU a grTexSource went to holds the bias of the GL unit whose texture it
 * got - the application's own GL_TEXTURE_LOD_BIAS_EXT on that unit once it
 * set one (clamped [-8, 7.75]), else a non-zero forced bias (FX_LOD_BIAS, or
 * RETROGL_AA_LOD_BIAS under AA), else the board's open-time bias. And in a
 * context that asks for no bias, no grTexLodBiasValue at all (0.1.104's).
 *
 * argv[1] picks ONE scenario, argv[2] the board (a fresh process each: the
 * statics - fxForcedLodBias's FX_LOD_BIAS read, fxMesaCurrentCtx - start from
 * zero, as in a newly loaded DLL). Output: "ok <check>" / "FAIL <check> | <why>"
 * lines, "writes <n>", "stream <hash> <calls>", then "PASSED: 0 failure(s)" or
 * "FAILED: <n> failure(s)".
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <stdint.h>
#include <math.h>

/* ---- the GL / Glide / driver types the extracted code names ----------- */
typedef unsigned int GLuint;
typedef int GLint;
typedef unsigned int GLenum;
typedef float GLfloat;
typedef unsigned char GLboolean;
typedef unsigned int FxU32;
typedef int FxBool;
typedef int GrChipID_t;
#define GL_TRUE 1
#define GL_FALSE 0
#define FXFALSE 0
#define GLAPIENTRY
#define GL_TEXTURE_LOD_BIAS_EXT 0x8501
#define GL_TEXTURE_FILTER_CONTROL_EXT 0x8500
#define GR_TMU0 0x0
#define GR_TMU1 0x1
#define FX_TMU0 GR_TMU0
#define FX_TMU1 GR_TMU1
#define FX_TMU_SPLIT 98
#define FX_TMU_BOTH 99
#define FX_TMU_NONE 100
#define GR_TEXFMT_RGB_565 0xa
#define GR_TEXFMT_P_8 0x5
#define GR_MIPMAPLEVELMASK_EVEN (1 << 0)
#define GR_MIPMAPLEVELMASK_ODD (1 << 1)
#define GR_MIPMAPLEVELMASK_BOTH (GR_MIPMAPLEVELMASK_EVEN | GR_MIPMAPLEVELMASK_ODD)
#define FX_NEW_TEXTURING 0x1
#define TDFX_DEBUG 0
#define VERBOSE_DRIVER 1
#define CLAMP_SELF(x, mn, mx) ((x) < (mn) ? ((x) = (mn)) : ((x) > (mx) ? ((x) = (mx)) : (x)))
enum { GR_SSTTYPE_VOODOO = 0, GR_SSTTYPE_SST96 = 1, GR_SSTTYPE_AT3D = 2, GR_SSTTYPE_Voodoo2 = 3,
       GR_SSTTYPE_Banshee = 4, GR_SSTTYPE_Voodoo3 = 5, GR_SSTTYPE_Voodoo4 = 6, GR_SSTTYPE_Voodoo5 = 7 };

typedef struct { int format; } GrTexInfo;
typedef struct { unsigned char data[4]; } GuTexPalette;
typedef struct { float bias[2]; } GrState;          /* the TMUs' tLOD, as far as this test reads it */

typedef struct GLcontextRec {
   struct { GLuint CurrentUnit; struct { GLfloat LodBias; } Unit[2]; } Texture;
   struct { GLfloat MaxTextureLodBias; } Const;
   struct { GLint Width; } Viewport;
   void *DriverCtx;
} GLcontext;

struct gl_texture_object { GLuint Name; void *DriverData; };

typedef struct tfxTMAllocNode { FxU32 startAddr; } tfxTMAllocNode;
typedef struct tfxTexInfo_t {
   GLuint lastTimeUsed;
   GLboolean isInTM, LODblend;
   GLint whichTMU;
   GrTexInfo info;
   int paltype;
   GuTexPalette palette;
   int sClamp, tClamp, minFilt, maxFilt, mmMode;
   tfxTMAllocNode *tm[2];
} tfxTexInfo;
#define fxTMGetTexInfo(o) ((tfxTexInfo*)((o)->DriverData))

struct tfxMesaContext {
   GLcontext *glCtx;
   void *glBuffer;
   GLuint texBindNumber;
   GLuint new_state;
   GLboolean haveTwoTMUs, haveGlobalPaletteTexture;
   GLboolean lodBiasSet[2];          /* 0.1.106 I4 */
   GLboolean lodBiasWritten;         /* 0.1.106 I4 (review) */
   int d3palInHw;
   int type;
   int fsaa;
   int board;
   int width, height;
   void *state;
   struct { void (*grTexDownloadTableExt)(GrChipID_t, int, void *); } Glide;
};
typedef struct tfxMesaContext *fxMesaContext;
#define FX_CONTEXT(ctx) ((fxMesaContext)((ctx)->DriverCtx))

/* ---- the Glide model ----------------------------------------------------- */
static float hw[2];                  /* each TMU's bias register */
static float board_open;             /* what this board's Glide gives every TMU at the open */
static int board_type;
static int bias_writes;
static unsigned long long stream_hash = 1469598103934665603ULL;
static unsigned long stream_calls;
static int src_unit[2], src_mask;    /* which unit's texture each TMU was given in the setup under way */

static void rec(int what, int a, int b, int c)
{
   const int v[4] = { what, a, b, c };
   const unsigned char *p = (const unsigned char *) v;
   size_t i;
   for (i = 0; i < sizeof v; i++)
      stream_hash = (stream_hash ^ p[i]) * 1099511628211ULL;
   stream_calls++;
}
static int fbits(float f) { int u; memcpy(&u, &f, 4); return u; }

void grTexLodBiasValue(GrChipID_t tmu, float bias)
{
   if (tmu >= 0 && tmu < 2)
      hw[tmu] = bias;
   bias_writes++;
   rec(1, tmu, fbits(bias), 0);
}
void grTexClampMode(GrChipID_t tmu, int s, int t) { rec(2, tmu, s, t); }
void grTexFilterMode(GrChipID_t tmu, int mn, int mx) { rec(3, tmu, mn, mx); }
void grTexMipMapMode(GrChipID_t tmu, int mode, int blend) { rec(4, tmu, mode, blend); }
void grTexDownloadTable(int type, void *data) { (void) data; rec(5, type, 0, 0); }
static void dl_table_ext(GrChipID_t tmu, int type, void *data) { (void) data; rec(6, tmu, type, 0); }
void grGlideGetState(GrState *s) { memcpy(s->bias, hw, sizeof hw); rec(8, 0, 0, 0); }
void grGlideSetState(const GrState *s) { memcpy(hw, s->bias, sizeof hw); rec(9, fbits(hw[0]), fbits(hw[1]), 0); }
void grSstSelect(int board) { rec(10, board, 0, 0); }

/* ---- the texture manager and Mesa, as far as the extracted code calls them */
#define NTEX 2
static struct tex { struct gl_texture_object obj; tfxTexInfo ti; int unit; } T[NTEX];
static tfxTMAllocNode TM[2] = { { 0x10000 }, { 0x20000 } };

void grTexSource(GrChipID_t tmu, FxU32 start, FxU32 evenOdd, GrTexInfo *info)
{
   int i;
   for (i = 0; i < NTEX; i++)
      if (info == &T[i].ti.info && tmu >= 0 && tmu < 2) {
         src_unit[tmu] = T[i].unit;
         src_mask |= 1 << tmu;
      }
   rec(7, tmu, (int) start, (int) evenOdd);
}
static void fxTMMoveOutTM(fxMesaContext f, struct gl_texture_object *o)
{
   (void) f;
   fxTMGetTexInfo(o)->isInTM = GL_FALSE;
   fxTMGetTexInfo(o)->whichTMU = FX_TMU_NONE;
}
static void fxTMMoveOutTM_NoLock(fxMesaContext f, struct gl_texture_object *o) { fxTMMoveOutTM(f, o); }
static void fxTMMoveInTM_NoLock(fxMesaContext f, struct gl_texture_object *o, GLint where)
{
   (void) f;
   fxTMGetTexInfo(o)->isInTM = GL_TRUE;
   fxTMGetTexInfo(o)->whichTMU = where;
}
static int fxTMCheckStartAddr(fxMesaContext f, GLint tmu, tfxTexInfo *ti) { (void) f; (void) tmu; (void) ti; return 1; }
static int fxd3_palette_for_setup(GLcontext *c, struct gl_texture_object *o, tfxTexInfo *ti, int tmu)
{
   (void) c; (void) o; (void) ti; (void) tmu;
   return 0;
}
static GLcontext *mesa_current;
static void _mesa_make_current(GLcontext *c, void *buf) { (void) buf; mesa_current = c; }
static GLcontext *_mesa_get_current_context(void) { return mesa_current; }
static void fxSetupDDPointers(GLcontext *c) { (void) c; }
static void _mesa_set_viewport(GLcontext *c, int x, int y, int w, int h) { (void) x; (void) y; (void) h; c->Viewport.Width = w; }
static void rgl_sync(const char *fmt, ...) { (void) fmt; }
static void rgl_log_x(const char *fmt, ...) { (void) fmt; }

/* fxSetupShadowReset's switches (fxstatetex.h, fxtexcomp.h, fxdoom3.h): not under test */
static int fxst_on = -1, fxst_known, fxst_eager, fxtc_mode_cur, fxtc_known, fxst;
static int fxst_shadow_switch(const char *e, int *k) { (void) e; (void) k; return 1; }
static int fxst_env_is_1(const char *e) { (void) e; return 0; }
static int fxtc_mode(const char *e, int *k) { (void) e; (void) k; return 0; }
static void fxDoom3ReadSwitches(void) { }
static void fxst_reset(void *p) { (void) p; }
static float fxaalb_cur;             /* fxdoom3.h: RETROGL_AA_LOD_BIAS's value */

#include "lodbias_extract.inc"

/* ---- the harness ---------------------------------------------------------- */
static int fails;
static int bad_setups, setups;
static void check(int ok, const char *what, const char *why)
{
   if (ok) printf("ok %s\n", what);
   else { printf("FAIL %s | %s\n", what, why); fails++; }
}

static struct ctx { struct tfxMesaContext fx; GLcontext gl; GrState st; } C[2];
/* what the application set, per context and unit (Mesa's LodBias store) */
static int app_seen[2][2];
static float forced_env;             /* the FX_LOD_BIAS this process runs with, 0 = unset */

static fxMesaContext ctx_create(int i)
{
   struct ctx *p = &C[i];
   memset(p, 0, sizeof *p);
   p->fx.glCtx = &p->gl;
   p->gl.DriverCtx = &p->fx;
   p->fx.type = board_type;
   p->fx.haveTwoTMUs = GL_TRUE;
   p->fx.state = &p->st;
   p->fx.width = 640; p->fx.height = 480;
   p->fx.Glide.grTexDownloadTableExt = dl_table_ext;
   p->gl.Const.MaxTextureLodBias = 8.0f;          /* fxdd.c */
   app_seen[i][0] = app_seen[i][1] = 0;
   /* fxMesaCreateContext: the board open - assertDefaultState - ... */
   hw[0] = hw[1] = board_open;
   /* ... fxSetupShadowReset (fxapi.c, right after the open) ... */
   fxSetupShadowReset();
   /* ... fxDDInitFxMesaContext: grGlideGetState (fxdd.c) */
   grGlideGetState((GrState *) p->fx.state);
   return &p->fx;
}

static int ctx_index(fxMesaContext f) { return f == &C[0].fx ? 0 : 1; }

/* glTexEnvf(GL_TEXTURE_FILTER_CONTROL_EXT, GL_TEXTURE_LOD_BIAS_EXT, b) on unit u:
 * Mesa's texstate.c stores it and calls Driver.TexEnv only when it changes */
static void tex_env(fxMesaContext f, int u, float b)
{
   GLcontext *c = f->glCtx;
   GLfloat p = b;
   if (c->Texture.Unit[u].LodBias == b)
      return;
   c->Texture.Unit[u].LodBias = b;
   c->Texture.CurrentUnit = u;
   app_seen[ctx_index(f)][u] = 1;
   fxDDTexEnv(c, GL_TEXTURE_FILTER_CONTROL_EXT, GL_TEXTURE_LOD_BIAS_EXT, &p);
}

static float clampb(float b) { return b < -8.0f ? -8.0f : b > 7.75f ? 7.75f : b; }

static float forced_now(fxMesaContext f)
{
   if (forced_env != 0.0f)
      return forced_env;
   return f->fsaa > 1 ? fxaalb_cur : 0.0f;
}

/* I4's rule: what a TMU sampling unit u's texture must hold */
static float want(fxMesaContext f, int u)
{
   if (app_seen[ctx_index(f)][u])
      return clampb(f->glCtx->Texture.Unit[u].LodBias);
   if (forced_now(f) != 0.0f)
      return forced_now(f);
   return board_open;
}

static void after_setup(fxMesaContext f, const char *what)
{
   int t, bad = 0;
   for (t = 0; t < 2; t++)
      if ((src_mask & (1 << t)) && fabsf(hw[t] - want(f, src_unit[t])) > 1e-6f) {
         if (bad_setups < 6)
            printf("    wrong: %s: TMU%d holds %g, unit %d wants %g\n", what, t, hw[t], src_unit[t],
                   want(f, src_unit[t]));
         bad = 1;
      }
   bad_setups += bad;
   setups++;
}

static void tex_state(struct tex *x, int which, int blend)
{
   x->ti.isInTM = which != FX_TMU_NONE;
   x->ti.whichTMU = which;
   x->ti.LODblend = blend;
}

#if HAVE_UNIT_ARGS
#  define SINGLE(f, o, u) fxSetupSingleTMU_NoLock((f), (o), (u))
#  define DOUBLE(f, o0, o1) fxSetupDoubleTMU_NoLock((f), (o0), (o1), 1, 0)
#else
#  define SINGLE(f, o, u) fxSetupSingleTMU_NoLock((f), (o))
#  define DOUBLE(f, o0, o1) fxSetupDoubleTMU_NoLock((f), (o0), (o1))
#endif

/* fxSetupTextureSingleTMU_NoLock (textureset = u): unit u's texture alone,
 * where the texture manager put it - TMU0, TMU1 or split over both */
static void single(fxMesaContext f, int u, int where)
{
   struct tex *x = &T[u];
   tex_state(x, where, where == FX_TMU_SPLIT);
   src_mask = 0;
   SINGLE(f, &x->obj, u);
   after_setup(f, where == FX_TMU_SPLIT ? "split" : "single");
}

/* fxSetupTextureDoubleTMU_NoLock: tObj0 = unit 1's texture, tObj1 = unit 0's */
static void dbl(fxMesaContext f, int loaded)
{
   tex_state(&T[1], loaded == 1 ? FX_TMU0 : loaded == 2 ? FX_TMU_BOTH : FX_TMU_NONE, 0);
   tex_state(&T[0], loaded == 1 ? FX_TMU1 : FX_TMU_NONE, 0);
   src_mask = 0;
   DOUBLE(f, &T[1].obj, &T[0].obj);
   after_setup(f, "double");
}

static unsigned rnd_state = 12345u;
static unsigned rnd(void) { rnd_state = rnd_state * 1103515245u + 12345u; return rnd_state >> 8; }

static void random_setup(fxMesaContext f)
{
   switch (rnd() % 7) {
   case 0: single(f, 0, FX_TMU0); break;
   case 1: single(f, 0, FX_TMU1); break;
   case 2: single(f, 1, FX_TMU0); break;
   case 3: single(f, rnd() & 1, FX_TMU_SPLIT); break;
   case 4: dbl(f, 1); break;
   case 5: dbl(f, 0); break;
   default: dbl(f, 2); break;
   }
}

static void report_setups(const char *what)
{
   char buf[160];
   snprintf(buf, sizeof buf, "%d of %d setups left a TMU with another unit's bias", bad_setups, setups);
   check(bad_setups == 0, what, buf);
   bad_setups = setups = 0;
}

int main(int argc, char **argv)
{
   const int s = argc > 1 ? atoi(argv[1]) : 0;
   const int v5 = argc > 2 && strcmp(argv[2], "v5") == 0;
   fxMesaContext a, b;
   int i, w0;
   char name[160];
   board_type = v5 ? GR_SSTTYPE_Voodoo5 : GR_SSTTYPE_Voodoo3;
   board_open = v5 ? 0.5f : 0.0f;     /* h5 gsst.c 0.5F; h3 (and cvg, sst1) gsst.c 0.0F */
   for (i = 0; i < NTEX; i++) {
      T[i].obj.Name = 10 + i;
      T[i].obj.DriverData = &T[i].ti;
      T[i].unit = i;
      T[i].ti.info.format = GR_TEXFMT_RGB_565;
      T[i].ti.tm[0] = &TM[0];
      T[i].ti.tm[1] = &TM[1];
   }
   printf("board %s (opens every TMU at %g)\n", v5 ? "Voodoo 5" : "Voodoo 3", board_open);
   switch (s) {
   case 1:   /* the default configuration: no application bias, nothing forced */
      a = ctx_create(0);
      fxMesaMakeCurrent(a);
      for (i = 0; i < 3000; i++) {
         random_setup(a);
         if (i == 1000) {                            /* wglMakeCurrent again: a no-op */
            fxMesaMakeCurrent(a);
         }
         if (i == 2000) {                            /* fxMesaMakeCurrent(NULL), then back */
            fxMesaMakeCurrent(NULL);
            fxMesaMakeCurrent(a);
         }
      }
      report_setups("default configuration: every TMU keeps the board's open-time bias");
      snprintf(name, sizeof name, "%d", bias_writes);
      check(bias_writes == 0, "default configuration: no grTexLodBiasValue at all, as 0.1.104", name);
      break;
   case 2:   /* the application biases one unit (a lightmapped pass: unit 0 the base texture) */
      a = ctx_create(0);
      fxMesaMakeCurrent(a);
      dbl(a, 1);
      tex_env(a, 0, -1.0f);
      dbl(a, 1);
      report_setups("a bias on unit 0: multitexture - each TMU its own unit's");
      single(a, 0, FX_TMU0);                         /* TMU0 now samples unit 0 (-1) ... */
      single(a, 1, FX_TMU0);                         /* ... and then unit 1, which set none */
      report_setups("a bias on unit 0: a TMU given back to an unbiased unit gets the open-time bias");
      single(a, 0, FX_TMU_SPLIT);
      single(a, 1, FX_TMU_SPLIT);
      report_setups("a bias on unit 0: the split path, both TMUs, both ways");
      tex_env(a, 1, 1.5f);
      for (i = 0; i < 400; i++)
         random_setup(a);
      report_setups("biases on both units: every setup path");
      break;
   case 3:   /* FX_LOD_BIAS=-0.5 forced, then the application's own bias on unit 0 */
      forced_env = -0.5f;
      setenv("FX_LOD_BIAS", "-0.5", 1);
      a = ctx_create(0);
      fxMesaMakeCurrent(a);
      single(a, 0, FX_TMU0);
      dbl(a, 1);
      report_setups("a forced bias: every TMU of every path gets it");
      tex_env(a, 0, -2.0f);
      single(a, 0, FX_TMU0);
      single(a, 0, FX_TMU_SPLIT);
      dbl(a, 0);
      report_setups("a forced bias: the application's own bias wins on its unit");
      break;
   case 4:   /* anti-aliasing: RETROGL_AA_LOD_BIAS is the forced bias */
      a = ctx_create(0);
      a->fsaa = 4;
      fxaalb_cur = -0.5f;
      fxMesaMakeCurrent(a);
      for (i = 0; i < 400; i++)
         random_setup(a);
      report_setups("anti-aliasing: the AA LOD bias on every TMU of every path");
      break;
   case 5:   /* two contexts through the exported fxMesa API */
      a = ctx_create(0);
      b = ctx_create(1);
      fxMesaMakeCurrent(a);
      tex_env(a, 1, -1.0f);
      single(a, 1, FX_TMU0);                         /* A: TMU0 = unit 1's -1 */
      fxMesaMakeCurrent(b);                          /* saves A's registers, restores B's */
      w0 = bias_writes;
      for (i = 0; i < 200; i++)
         random_setup(b);
      report_setups("two contexts: B, which set nothing, keeps the open-time bias");
      check(bias_writes == w0, "two contexts: B writes no bias", "B wrote one");
      fxMesaMakeCurrent(a);                          /* restores A's: TMU0 = -1 */
      single(a, 0, FX_TMU0);                         /* unit 0 set none: TMU0 goes back */
      dbl(a, 1);
      report_setups("two contexts: A, back, gives a TMU its unbiased unit's open-time bias again");
      break;
   case 6:   /* random streams: application biases, setups, MakeCurrent(NULL) and back */
      a = ctx_create(0);
      fxMesaMakeCurrent(a);
      for (i = 0; i < 6000; i++) {
         const unsigned r = rnd() % 10;
         if (r < 2) {
            static const float vals[] = { -1.0f, -0.5f, 0.0f, 0.25f, 1.0f, 12.0f, -12.0f };
            tex_env(a, rnd() & 1, vals[rnd() % 7]);
         } else if (r == 2 && (rnd() % 16) == 0) {
            fxMesaMakeCurrent(NULL);
            fxMesaMakeCurrent(a);
         } else {
            random_setup(a);
         }
      }
      report_setups("random streams: every TMU holds its unit's bias after every setup");
      break;
   default:
      printf("usage: %s <scenario 1-6> <v3|v5>\n", argv[0]);
      return 2;
   }
   printf("writes %d\n", bias_writes);
   printf("stream %016llx %lu\n", stream_hash, stream_calls);
   if (fails) { printf("FAILED: %d failure(s)\n", fails); return 1; }
   printf("PASSED: 0 failure(s)\n");
   return 0;
}
