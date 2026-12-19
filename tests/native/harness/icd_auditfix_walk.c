/* icd_auditfix_walk.c - runs the ICD's two-sided stencil walk and its
 * per-primitive depth bias (voodoo-cleanroom ICD 0.1.94, fork retro3dfx-gl
 * branch retro3dfx-093-fixes2) over simulated draws, with the TRUE source:
 * tests/python/test_icd_auditfix_walk_real.py extracts, verbatim from the fork,
 *   fxsetup.c: convertGLStencilOp, fxs2ProgramFace, fxs2_cull_for, fxs2Begin,
 *              fxs2ProgramForPrim (0.1.94), fxMultipass_TwoSide, fxSetupZBias,
 *              fxSetupCull
 *   fxtris.c:  reduced_prim, fxRasterPrimitive, fxRenderPrimitive
 * into auditfix_walk_extract.inc, and builds this file twice: over the fixed
 * source, and (-DOLD_SOURCE) over 0.1.93 r10's (fork 26d6ee5), so the checks
 * provably see the defects the 0.1.93 audit found:
 *   - inside a two-sided split, GL_LINES/GL_POINTS were drawn with the BACK
 *     stencil state in walk 1 and again with the front one in walk 2 (a
 *     covered pixel +0 instead of +1 under front INCR_WRAP / back DECR_WRAP),
 *     or with the back state alone under glCullFace(GL_FRONT) (-1);
 *   - RETROGL_ZBIAS left the chip's depth bias on for every primitive, so
 *     lines and points drawn under a constant fill offset were offset too.
 *
 * The "card" here is a recorder: the Glide calls the extracted code makes
 * (grCullMode, grDepthBiasLevel, grStencilOp/Func/MaskExt) set its state, and
 * a primitive "drawn" applies the recorded stencil op through the recorded
 * write mask to the one pixel it covers (func ALWAYS, the depth test passes -
 * the split only runs with no depth/colour writes), culls a triangle by the
 * recorded cull mode, and notes the depth bias it was drawn with. The draw
 * loop is Mesa's render stage: Render.Start (fxs2Begin), every primitive
 * notified through Render.PrimitiveNotify (fxRenderPrimitive), repeated while
 * Render.Multipass (fxMultipass_TwoSide) asks for another pass.
 *
 * [0.1.94 review] fxs2Begin runs at the render start, BEFORE the draw's
 * first PrimitiveNotify, so the raster class it saw was the previous draw's:
 * after a draw that ended in lines or points a triangles-only split counted a
 * point/line run that never happened (fxs2_prims, the "0 point/line run(s)"
 * the .124 plan reads) - the auditfix probe's S2+S3 read 8 for 4. The fixed
 * fxs2Begin programs (and counts) the class in force only when the draw's first
 * primitive (fxs2_first_class, read from the vertex buffer) is that class. The
 * test builds this file a third time over the integration as reviewed
 * (fork 43b2e84) and requires those count checks to FAIL there.
 *
 * Output: one "ok <check>" / "FAIL <check>: ..." line per check, then
 * "PASSED: 0 failure(s)" or "FAILED: <n> failure(s)".
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <GL/gl.h>
#include <GL/glext.h>

/* ---- the Glide types and constants the extracted code uses (glide.h, g3ext.h) */
typedef int FxI32;
typedef unsigned int FxU32;
typedef FxI32 GrCmpFnc_t;
typedef FxI32 GrCullMode_t;
typedef unsigned char GrStencil_t;
typedef FxU32 GrStencilOp_t;
#define GR_CMP_NEVER            0x0
#define GR_CULL_DISABLE         0x0
#define GR_CULL_NEGATIVE        0x1
#define GR_CULL_POSITIVE        0x2
#define GR_STENCILOP_KEEP       0x00
#define GR_STENCILOP_ZERO       0x01
#define GR_STENCILOP_REPLACE    0x02
#define GR_STENCILOP_INCR_CLAMP 0x03
#define GR_STENCILOP_DECR_CLAMP 0x04
#define GR_STENCILOP_INVERT     0x05
#define GR_STENCILOP_INCR_WRAP  0x06
#define GR_STENCILOP_DECR_WRAP  0x07

/* ---- Mesa bits the extracted code uses */
#define DD_TRI_UNFILLED 0x10
#define ASSERT(x) assert(x)
static void _mesa_problem(void *ctx, const char *msg) { (void) ctx; fprintf(stderr, "problem: %s\n", msg); }

/* ---- the "card" */
static struct {
   GrCullMode_t cull;
   FxI32 bias;
   GrStencil_t op_zpass;
   GrStencil_t wmask;
   int calls;
} card;

static void grCullMode(GrCullMode_t m) { card.cull = m; card.calls++; }
static void grDepthBiasLevel(FxI32 level) { card.bias = level; card.calls++; }
static void fake_grStencilOpExt(GrStencilOp_t f, GrStencilOp_t zf, GrStencilOp_t zp)
{ (void) f; (void) zf; card.op_zpass = (GrStencil_t) zp; card.calls++; }
static void fake_grStencilFuncExt(GrCmpFnc_t fn, GrStencil_t ref, GrStencil_t mask)
{ (void) fn; (void) ref; (void) mask; card.calls++; }
static void fake_grStencilMaskExt(GrStencil_t m) { card.wmask = m; card.calls++; }

/* ---- Mesa's vertex buffer, as much of it as fxs2_first_class reads
 * (tnl/t_context.h): the primitives run_render will notify, in order */
#define PRIM_MODE_MASK 0x0f
#define PRIM_BEGIN     0x10
#define PRIM_END       0x20
struct tnl_prim { GLuint mode, start, count; };
struct vertex_buffer { struct tnl_prim *Primitive; GLuint PrimitiveCount; };
typedef struct { struct vertex_buffer vb; } TNLcontext;

/* ---- the contexts, with exactly the fields the extracted code reads */
typedef struct {
   struct {
      GLenum FailFunc[2], ZFailFunc[2], ZPassFunc[2], Function[2];
      GLint Ref[2];
      GLuint ValueMask[2], WriteMask[2];
   } Stencil;
   struct {
      GLboolean CullFlag;
      GLenum CullFaceMode, FrontFace;
   } Polygon;
   GLuint _TriangleCaps;
   void *DriverCtx;
   TNLcontext tnl;
} GLcontext;
#define TNL_CONTEXT(ctx) (&(ctx)->tnl)

struct fake_glide {
   void (*grStencilOpExt)(GrStencilOp_t, GrStencilOp_t, GrStencilOp_t);
   void (*grStencilFuncExt)(GrCmpFnc_t, GrStencil_t, GrStencil_t);
   void (*grStencilMaskExt)(GrStencil_t);
};

typedef struct {
   GLint s2pass;
   GLint s2cullOverride;
   GLuint render_index;      /* [0.1.94 review] fxRasterPrimitive asks for FX_CUBE_BIT */
   GLenum render_primitive;
   GLenum raster_primitive;
   GrCullMode_t cullMode;
   FxI32 zbiasLevel;
   GLboolean zbiasValid;
   GLboolean zbiasOn;
   FxI32 zbiasWant;
   struct fake_glide Glide;
} tfxMesaContext, *fxMesaContext;
#define FX_CONTEXT(ctx) ((fxMesaContext)((ctx)->DriverCtx))

unsigned long fxs2_draws, fxs2_prims;

/* [0.1.94 review] fxRasterPrimitive draws a RETROGL_CUBEMAP=face draw's binned
 * triangles before the raster primitive leaves GL_TRIANGLES (fxcube.c): no
 * draw here is a face draw (render_index 0), so the binner must never be
 * asked - counted, and checked */
#define FX_CUBE_BIT 0x20
static int cube_leaves;
static void fxcfLeaveTriangles(GLcontext *ctx) { (void) ctx; cube_leaves++; }

/* [0.1.100] fxRasterPrimitive likewise draws a RETROGL_LIGHTSPLIT draw's
 * batches before the raster primitive leaves GL_TRIANGLES (fxlsplit.c): no
 * draw here is a cut draw, so the light split must never be asked either */
#define FX_LSPLIT_BIT 0x40
static int ls_leaves;
static void fxlsLeaveTriangles(GLcontext *ctx) { (void) ctx; ls_leaves++; }

/* the decisions (fxs2_prim_face, fxzb_level_for): the fork's own header, -I'd
 * by the test (0.1.93's functions use none of the 0.1.94 helpers) */
#include "fxdoom3.h"

/* the true source refers to these before their definitions */
void fxSetupCull(GLcontext *ctx);
void fxs2ProgramFace(GLcontext *ctx, GLint f);
void fxs2ProgramForPrim(GLcontext *ctx);
#ifdef OLD_SOURCE
void fxSetupZBias(GLcontext *ctx, GLboolean on, FxI32 level);
#else
void fxSetupZBias(GLcontext *ctx);
#endif

#include "auditfix_walk_extract.inc"

/* ---- the draws */
typedef struct {
   GLenum mode;        /* GL_POINTS, GL_LINES, GL_TRIANGLES */
   int back_facing;    /* a triangle: a GL back face (FrontFace CCW: negative area) */
   int pixel;          /* the pixel it covers */
} prim_t;

static unsigned char stencil_px[8];
static FxI32 bias_seen[8];   /* the bias each primitive was drawn with (last walk) */
static int drawn_count[8];

static void
draw_prim(fxMesaContext fxMesa, GLcontext *ctx, const prim_t *p, int idx)
{
   (void) fxMesa;
   if (p->mode == GL_TRIANGLES) {
      /* FrontFace CCW: a GL front face has positive area in this model;
       * GR_CULL_NEGATIVE drops negative-area (back) triangles, POSITIVE the
       * front ones (fxSetupCull's own mapping) */
      int negative = ctx->Polygon.FrontFace == GL_CCW ? p->back_facing : !p->back_facing;
      if ((card.cull == GR_CULL_NEGATIVE && negative) || (card.cull == GR_CULL_POSITIVE && !negative))
         return;
   }
   drawn_count[idx]++;
   bias_seen[idx] = card.bias;
   {
      unsigned char v = stencil_px[p->pixel], nv = v;
      switch (card.op_zpass) {
      case GR_STENCILOP_INCR_WRAP: nv = (unsigned char) (v + 1); break;
      case GR_STENCILOP_DECR_WRAP: nv = (unsigned char) (v - 1); break;
      case GR_STENCILOP_KEEP: break;
      default: nv = v; break;
      }
      stencil_px[p->pixel] = (unsigned char) ((v & ~card.wmask) | (nv & card.wmask));
   }
}

/* the vertex buffer Mesa hands the render stage: one tnl_prim per primitive
 * (a point 1 vertex, a line 2, a triangle 3), with the begin/end flags set as
 * Mesa sets them; `empty_first` puts an empty primitive of another class in
 * front, which run_render skips without a notify */
static struct tnl_prim vbprims[16];

static void
fill_vb(GLcontext *ctx, const prim_t *prims, int n, int empty_first)
{
   GLuint start = 0, k = 0;
   int i;
   if (empty_first) {
      vbprims[k].mode = (prims[0].mode == GL_POINTS ? GL_LINE_STRIP : GL_POINTS) | PRIM_BEGIN | PRIM_END;
      vbprims[k].start = 0;
      vbprims[k].count = 0;
      k++;
   }
   for (i = 0; i < n; i++, k++) {
      GLuint c = prims[i].mode == GL_POINTS ? 1 : prims[i].mode == GL_LINES ? 2 : 3;
      vbprims[k].mode = prims[i].mode | PRIM_BEGIN | PRIM_END;
      vbprims[k].start = start;
      vbprims[k].count = c;
      start += c;
   }
   ctx->tnl.vb.Primitive = vbprims;
   ctx->tnl.vb.PrimitiveCount = k;
}

/* Mesa's render stage for one vertex buffer, with the fx driver's hooks */
static void
render_vb(GLcontext *ctx, const prim_t *prims, int n, int two_sided)
{
   fxMesaContext fxMesa = FX_CONTEXT(ctx);
   GLuint pass = 0;
   int i;
   fill_vb(ctx, prims, n, 0);
   if (two_sided)
      fxs2Begin(ctx);                       /* fxvb.c fxCheckTexSizes (Render.Start) */
   do {
      for (i = 0; i < n; i++) {
         fxRenderPrimitive(ctx, prims[i].mode);   /* Render.PrimitiveNotify (INIT) */
         draw_prim(fxMesa, ctx, &prims[i], i);
      }
   } while (two_sided && fxMultipass_TwoSide(ctx, ++pass));
}

static GLcontext ctx_s;
static tfxMesaContext fx_s;
static int failures;

static void
check(int ok, const char *name, const char *fmt, int a, int b)
{
   if (ok)
      printf("ok %s\n", name);
   else {
      printf("FAIL %s: ", name);
      printf(fmt, a, b);
      printf("\n");
      failures++;
   }
}

/* the audit's scenario: two-sided, func ALWAYS, front zpass INCR_WRAP, back
 * zpass DECR_WRAP, full write masks; raster_primitive = what the previous
 * draw ended with */
static GLcontext *
setup(GLboolean cull, GLenum cullmode, GLenum last_raster)
{
   int f;
   memset(&ctx_s, 0, sizeof(ctx_s));
   memset(&fx_s, 0, sizeof(fx_s));
   memset(&card, 0, sizeof(card));
   memset(stencil_px, 0x80, sizeof(stencil_px));
   memset(bias_seen, 0x7f, sizeof(bias_seen));
   memset(drawn_count, 0, sizeof(drawn_count));
   fxs2_draws = fxs2_prims = 0;
   ctx_s.DriverCtx = &fx_s;
   for (f = 0; f < 2; f++) {
      ctx_s.Stencil.FailFunc[f] = GL_KEEP;
      ctx_s.Stencil.ZFailFunc[f] = GL_KEEP;
      ctx_s.Stencil.Function[f] = GL_ALWAYS;
      ctx_s.Stencil.Ref[f] = 0;
      ctx_s.Stencil.ValueMask[f] = 0xff;
      ctx_s.Stencil.WriteMask[f] = 0xff;
   }
   ctx_s.Stencil.ZPassFunc[0] = GL_INCR_WRAP_EXT;
   ctx_s.Stencil.ZPassFunc[1] = GL_DECR_WRAP_EXT;
   ctx_s.Polygon.CullFlag = cull;
   ctx_s.Polygon.CullFaceMode = cullmode;
   ctx_s.Polygon.FrontFace = GL_CCW;
   fx_s.s2cullOverride = -1;
   fx_s.raster_primitive = last_raster;
   fx_s.Glide.grStencilOpExt = fake_grStencilOpExt;
   fx_s.Glide.grStencilFuncExt = fake_grStencilFuncExt;
   fx_s.Glide.grStencilMaskExt = fake_grStencilMaskExt;
   /* the one-sided state the card holds before the draw (fxSetupStencil) */
   fxs2ProgramFace(&ctx_s, 0);
   fxSetupCull(&ctx_s);
   return &ctx_s;
}

static int
d(int px)
{
   return (int) stencil_px[px] - 0x80;
}

int
main(void)
{
   GLcontext *ctx;
   static const prim_t mixed[] = {
      { GL_LINES, 0, 0 }, { GL_TRIANGLES, 1, 1 }, { GL_TRIANGLES, 0, 2 },
      { GL_POINTS, 0, 3 }, { GL_LINES, 0, 4 }, { GL_TRIANGLES, 1, 5 },
   };
   static const prim_t lines_only[] = { { GL_LINES, 0, 0 } };
   static const prim_t points_only[] = { { GL_POINTS, 0, 0 } };

   /* 1. GL culling off: walk 1 + walk 2 */
   ctx = setup(GL_FALSE, GL_BACK, GL_TRIANGLES);
   render_vb(ctx, mixed, 6, 1);
   check(d(0) == 1 && d(4) == 1, "split, culling off: GL_LINES take the front state once (+1)",
         "line pixels %+d %+d", d(0), d(4));
   check(d(3) == 1, "split, culling off: GL_POINTS take the front state once (+1)",
         "point pixel %+d (%d)", d(3), 0);
   check(d(1) == -1 && d(5) == -1 && d(2) == 1,
         "split, culling off: triangles unchanged (back face -1, front face +1)",
         "back %+d front %+d", d(1), d(2));
   check(card.wmask == 0xff && card.op_zpass == GR_STENCILOP_INCR_WRAP && card.cull == GR_CULL_DISABLE,
         "split, culling off: the one-sided front state is back after the draw",
         "wmask %#x op %d", card.wmask, card.op_zpass);

   /* 2. glCullFace(GL_FRONT): the only walk */
   ctx = setup(GL_TRUE, GL_FRONT, GL_TRIANGLES);
   render_vb(ctx, mixed, 6, 1);
   check(d(0) == 1 && d(4) == 1 && d(3) == 1,
         "split, GL_FRONT culled: GL_LINES/GL_POINTS take the front state (+1)",
         "line %+d point %+d", d(0), d(3));
   check(d(1) == -1 && d(2) == 0, "split, GL_FRONT culled: back faces -1, front faces culled",
         "back %+d front %+d", d(1), d(2));

   /* 3. GL_BACK culled: no split - the front state for everything */
   ctx = setup(GL_TRUE, GL_BACK, GL_TRIANGLES);
   render_vb(ctx, mixed, 6, 1);
   check(d(0) == 1 && d(3) == 1 && d(2) == 1 && d(1) == 0,
         "split, GL_BACK culled: one-sided front state (lines/points/front faces +1)",
         "line %+d back %+d", d(0), d(1));

   /* 4. the draw starts with the class the previous draw ended with: no
    *    primitive change is notified, so fxs2Begin itself must set it up */
   ctx = setup(GL_FALSE, GL_BACK, GL_LINES);
   render_vb(ctx, lines_only, 1, 1);
   check(d(0) == 1, "split, a lines-only draw after lines: +1 (no primitive change notified)",
         "line pixel %+d (%d)", d(0), 0);
   ctx = setup(GL_TRUE, GL_FRONT, GL_POINTS);
   render_vb(ctx, points_only, 1, 1);
   check(d(0) == 1, "split, GL_FRONT culled, a points-only draw after points: +1",
         "point pixel %+d (%d)", d(0), 0);

#ifndef OLD_SOURCE
   /* 4b. [0.1.94 review] the point/line runs fxs2_prims counts are runs that
    *     really happened: a split whose first primitive is another class
    *     than the one the previous draw ended with is programmed (and counted)
    *     by that primitive's notify, never also at the render start. 0.1.93
    *     has no such counter (not built with -DOLD_SOURCE). */
   {
      static const prim_t tris_only[] = { { GL_TRIANGLES, 1, 1 }, { GL_TRIANGLES, 0, 2 } };
      static const GLenum before[] = { GL_LINES, GL_POINTS };
      int k, ok_cnt = 1, ok_px = 1, cnt = 0;
      for (k = 0; k < 2; k++) {
         ctx = setup(GL_FALSE, GL_BACK, before[k]);
         render_vb(ctx, tris_only, 2, 1);
         ok_cnt &= fxs2_prims == 0;
         ok_px &= d(1) == -1 && d(2) == 1;
         cnt += (int) fxs2_prims;
      }
      check(ok_px, "split, culling off: a triangles-only draw after lines/points: back -1, front +1",
            "pixels: count %d (%d)", cnt, 0);
      check(ok_cnt, "split, culling off: a triangles-only draw after lines/points counts no point/line run",
            "fxs2_prims %d over 2 draws (%d)", cnt, 0);
      ok_cnt = ok_px = 1; cnt = 0;
      for (k = 0; k < 2; k++) {
         ctx = setup(GL_TRUE, GL_FRONT, before[k]);
         render_vb(ctx, tris_only, 2, 1);
         ok_cnt &= fxs2_prims == 0;
         ok_px &= d(1) == -1 && d(2) == 0;
         cnt += (int) fxs2_prims;
      }
      check(ok_px, "split, GL_FRONT culled: a triangles-only draw after lines/points: back -1, front culled",
            "pixels: count %d (%d)", cnt, 0);
      check(ok_cnt, "split, GL_FRONT culled: a triangles-only draw after lines/points counts no point/line run",
            "fxs2_prims %d over 2 draws (%d)", cnt, 0);
   }
   ctx = setup(GL_FALSE, GL_BACK, GL_LINES);
   render_vb(ctx, points_only, 1, 1);
   check(fxs2_prims == 1 && d(0) == 1, "split, a points-only draw after lines: one run counted (+1)",
         "fxs2_prims %d point %+d", (int) fxs2_prims, d(0));
   ctx = setup(GL_FALSE, GL_BACK, GL_LINES);
   render_vb(ctx, lines_only, 1, 1);
   check(fxs2_prims == 1 && d(0) == 1, "split, a lines-only draw after lines: one run counted (+1)",
         "fxs2_prims %d line %+d", (int) fxs2_prims, d(0));
   /* the auditfix probe's S2 + S3 (tools/auditfix_probe.c two_sided): after
    * S1's last triangle draw, three separate split draws - lines, points,
    * triangles - culling off, then the same three under glCullFace(GL_FRONT);
    * the raster class carries from draw to draw. 4 runs happened (the lines
    * and the points, twice); 43b2e84 counted 8 (its .icdlog reads "8 point/line
    * run(s)"). */
   {
      static const prim_t s_lines[] = { { GL_LINES, 0, 0 }, { GL_LINES, 0, 4 } };
      static const prim_t s_points[] = { { GL_POINTS, 0, 3 }, { GL_POINTS, 0, 6 } };
      static const prim_t s_tris[] = { { GL_TRIANGLES, 0, 2 }, { GL_TRIANGLES, 1, 1 } };
      int pass;
      ctx = setup(GL_FALSE, GL_BACK, GL_TRIANGLES);
      for (pass = 0; pass < 2; pass++) {
         if (pass) {                  /* S3: the state changes, the raster class stays */
            ctx->Polygon.CullFlag = GL_TRUE;
            ctx->Polygon.CullFaceMode = GL_FRONT;
            memset(stencil_px, 0x80, sizeof(stencil_px));
         }
         render_vb(ctx, s_lines, 2, 1);
         render_vb(ctx, s_points, 2, 1);
         render_vb(ctx, s_tris, 2, 1);
      }
      check(fxs2_draws == 6 && fxs2_prims == 4,
            "split, the auditfix probe's S2+S3 (6 split draws after a triangle draw): 4 point/line runs",
            "fxs2_draws %d fxs2_prims %d", (int) fxs2_draws, (int) fxs2_prims);
      check(d(0) == 1 && d(4) == 1 && d(3) == 1 && d(6) == 1 && d(1) == -1 && d(2) == 0,
            "split, the auditfix probe's S3 pixels: lines/points +1, back -1, front culled",
            "line %+d back %+d", d(0), d(1));
   }
#ifdef HAVE_FXS2_FIRST_CLASS
   /* fxs2_first_class is fxtris.c reduced_prim of the first non-empty
    * primitive, and -1 for a buffer that draws nothing */
   {
      GLenum m;
      int bad = 0;
      ctx = setup(GL_FALSE, GL_BACK, GL_TRIANGLES);
      for (m = GL_POINTS; m <= GL_POLYGON; m++) {
         prim_t one = { m == GL_POINTS ? GL_POINTS : m < GL_TRIANGLES ? GL_LINES : GL_TRIANGLES, 0, 0 };
         fill_vb(ctx, &one, 1, 1);           /* an empty primitive of another class first */
         vbprims[1].mode = m | PRIM_BEGIN | PRIM_END;
         if (fxs2_first_class(ctx) != (GLint) reduced_prim[m])
            bad++;
      }
      ctx->tnl.vb.PrimitiveCount = 0;
      if (fxs2_first_class(ctx) != -1)
         bad++;
      fill_vb(ctx, lines_only, 1, 0);
      vbprims[0].count = 0;                  /* only an empty primitive */
      if (fxs2_first_class(ctx) != -1)
         bad++;
      check(bad == 0, "fxs2_first_class: reduced_prim of the first non-empty primitive, -1 for none",
            "%d mismatch(es) (%d)", bad, 0);
   }
#endif
#endif

   /* 5. RETROGL_ZBIAS: a constant fill offset (0, -600) is the chip's bias
    *    for TRIANGLES only (fxdoom3.h fxzb_level_for) */
   ctx = setup(GL_FALSE, GL_BACK, GL_POINTS);
#ifdef OLD_SOURCE
   fxSetupZBias(ctx, GL_TRUE, -600);        /* 0.1.93 fxDDChooseRenderState */
#else
   fx_s.zbiasOn = GL_TRUE;                   /* fxDDChooseRenderState */
   fx_s.zbiasWant = -600;
   fxSetupZBias(ctx);
#endif
   render_vb(ctx, mixed, 6, 0);
   check(bias_seen[1] == -600 && bias_seen[2] == -600 && bias_seen[5] == -600,
         "zbias: triangles drawn with the level (-600)", "tri bias %d %d", bias_seen[1], bias_seen[5]);
   check(bias_seen[0] == 0 && bias_seen[4] == 0, "zbias: GL_LINES drawn with no bias",
         "line bias %d %d", bias_seen[0], bias_seen[4]);
   check(bias_seen[3] == 0, "zbias: GL_POINTS drawn with no bias",
         "point bias %d (%d)", bias_seen[3], 0);
   /* the state stops taking the bias: none for anything */
#ifdef OLD_SOURCE
   fxSetupZBias(ctx, GL_FALSE, 0);
#else
   fx_s.zbiasOn = GL_FALSE;
   fx_s.zbiasWant = 0;
   fxSetupZBias(ctx);
#endif
   render_vb(ctx, mixed, 6, 0);
   check(bias_seen[1] == 0 && bias_seen[0] == 0, "zbias: off again for every primitive",
         "tri %d line %d", bias_seen[1], bias_seen[0]);

   check(cube_leaves == 0, "no face draw: the face binner is never asked to draw its bins",
         "%d call(s) (%d)", cube_leaves, 0);
   check(ls_leaves == 0, "no cut draw: the light split is never asked to draw its batches",
         "%d call(s) (%d)", ls_leaves, 0);

   if (failures)
      printf("FAILED: %d failure(s)\n", failures);
   else
      printf("PASSED: 0 failure(s)\n");
   return failures ? 1 : 0;
}
