/* icd_strips_glue.c - host harness for the ICD's RETROGL_STRIPS glue.
 *
 * NOT a standalone test (run_all.sh compiles tests/native/test_*.c only):
 * tests/python/test_icd_strips_source.py compiles it together with the
 * fork's REAL src/mesa/drivers/glide/fxstrips.c, against the fork's own Mesa
 * and Glide headers, with -DFX - so what runs here is the code the ICD runs
 * (fxStripsInit, fxStripsRenderTriangles), on the host, with a recording
 * grDrawVertexArray and grCullMode in place of Glide.
 *
 * usage: icd_strips_glue           (RETROGL_STRIPS and RETROGL_STRIPS_LOG
 *                                   from the environment)
 * prints "mode N" (fxStripsInit's answer); with a mode on it then feeds
 * index lists through fxStripsRenderTriangles - a Quake III patch, a batch
 * of quads, a jittered grid with slivers and collapsed rows, and a
 * 3000-triangle soup that crosses the 256-triangle passes - under every cull
 * mode, and checks:
 *   - the recorded Glide calls draw exactly the input triangles that are
 *     not culled, in order, with the same winding; every independent
 *     triangle keeps its own vertex order; no call carries more than 768
 *     vertices (the batched renderer's FX_ELT_CHUNK);
 *     fxRenderPrimitive(GL_TRIANGLES) is called once a draw;
 *   - the cull mode is the one fxRenderPrimitive leaves: the stand-in for
 *     it changes fxMesa->cullMode, as fxSetupCull does on a raster-primitive
 *     change, so a renderer that read the mode before the call would cull
 *     with a stale one;
 *   - culling against a rule that is NOT fxs_classify(): every triangle left
 *     out is back-facing under that mode by its double-precision area, and
 *     every triangle drawn in a strip or a fan is front-facing (or culling is
 *     off) and at least 1/4 pixel^2 of area away from zero;
 *   - Glide culls with that same mode during every grDrawVertexArray call,
 *     also after its state was changed behind the ICD's back (a grCullMode
 *     swallowed by a lost fullscreen context, another context's
 *     grGlideSetState, a new Glide context): the strips path re-asserts it at
 *     its first draw of a frame and on any context or mode change, and makes
 *     no further call within a steady frame;
 *   - the STRIPS report line: due once 500 swaps have passed, written at the
 *     next frame's first strips draw BEFORE that draw is counted, so it covers
 *     whole frames - its per-frame numbers are checked exactly, to the tenth;
 *     with RETROGL_STRIPS_LOG=0 there is no such line.
 * The log is C:\retrogl.log - on the host, a file of that name in the
 * current directory. Exit 0 = all good, and a summary line.
 */
#include "glheader.h"
#include "mtypes.h"
#include "tnl/t_context.h"
#include "fxdrv.h"
#include "fxstrips.h"
#include <math.h>

unsigned long rgl_swaps;   /* fxwgl.c's swap counter */

extern int fxStripsInit( void (*render_primitive)( GLcontext *, GLenum ) );
extern void fxStripsRenderTriangles( GLcontext *ctx, GLuint start,
                                     GLuint count, GLuint flags );

#define MAXV 8192
#define MAXT 4096

static GrVertex verts[MAXV];
static GLuint elts[3 * MAXT + 16];
static FxU32 call_mode[3 * MAXT], call_n[3 * MAXT];
static unsigned call_first[3 * MAXT], ncalls;
static int call_cull[3 * MAXT];   /* Glide's cull mode when the call came */
static unsigned rec[9 * MAXT], nrec;
static int prim_calls, prim_bad, fails;
static FxU32 max_count;   /* the most vertices one call carried */
static int glide_cull = -1;       /* Glide's state: what grCullMode last set */
static int cull_calls;
static int next_cull = -1;        /* what the fxRenderPrimitive stand-in sets */

FX_ENTRY void FX_CALL
grCullMode( GrCullMode_t mode )
{
   glide_cull = (int) mode;
   cull_calls++;
}

FX_ENTRY void FX_CALL
grDrawVertexArray( FxU32 mode, FxU32 Count, void *pointers )
{
   void **p = (void **) pointers;
   FxU32 i;
   if (Count > max_count)
      max_count = Count;
   call_mode[ncalls] = mode;
   call_n[ncalls] = Count;
   call_first[ncalls] = nrec;
   call_cull[ncalls] = glide_cull;
   ncalls++;
   for (i = 0; i < Count; i++)
      rec[nrec++] = (unsigned) ((GrVertex *) p[i] - verts);
}

/* fxtris.c's fxRenderPrimitive: on a raster-primitive change it runs
 * fxRasterPrimitive -> fxSetupCull, which is where the ICD's copy of the
 * cull mode changes - INSIDE this call */
static void
render_primitive( GLcontext *ctx, GLenum prim )
{
   prim_calls++;
   prim_bad += prim != GL_TRIANGLES;
   if (next_cull >= 0)
      FX_CONTEXT(ctx)->cullMode = (GrCullMode_t) next_cull;
}

static unsigned rng = 777u;
static unsigned rnd( void ) { rng = rng * 1103515245u + 12345u; return (rng >> 8) & 0xFFFFFFu; }
static float rndf( float lo, float hi ) { return lo + (hi - lo) * ((float) rnd() / 16777216.0f); }

#define FAIL(...) do { fails++; fprintf(stderr, "FAIL: " __VA_ARGS__); fputc('\n', stderr); } while (0)

/* the smallest rotation: equal iff the same oriented triangle */
static void cyc( unsigned *t )
{
   int k;
   for (k = 0; k < 2; k++) {
      if (t[1] < t[0] && t[1] <= t[2]) { unsigned a = t[0]; t[0] = t[1]; t[1] = t[2]; t[2] = a; }
      else if (t[2] < t[0] && t[2] < t[1]) { unsigned a = t[2]; t[2] = t[1]; t[1] = t[0]; t[0] = a; }
   }
}

/* Glide's software-cull expression (gxdraw.c _grTriCull) in double:
 * GR_CULL_NEGATIVE culls < 0, GR_CULL_POSITIVE culls > 0 */
static double
area2( const GLuint *t )
{
   const GrVertex *a = verts + t[0], *b = verts + t[1], *c = verts + t[2];
   return ((double) a->x - b->x) * ((double) b->y - c->y) -
          ((double) b->x - c->x) * ((double) a->y - b->y);
}

static int
culled_sign( double ar, int cull )
{
   return (cull == GR_CULL_NEGATIVE && ar < 0.0) ||
          (cull == GR_CULL_POSITIVE && ar > 0.0);
}

/* draw elts[start, start+3*nt) through the ICD and check the recorded calls */
static void
check( GLcontext *ctx, unsigned start, unsigned nt, int cull, const char *what )
{
   static unsigned want[3 * MAXT], wantidx[MAXT], got[3 * MAXT], gotwin[3 * MAXT];
   static int gotkind[MAXT];
   static unsigned char dropped[MAXT];
   fxMesaContext fx = FX_CONTEXT(ctx);
   unsigned i, c, k, nw = 0, ng = 0;
   int before = prim_calls;

   /* the ICD's copy is stale until fxRenderPrimitive has run */
   fx->cullMode = (GrCullMode_t) ((cull + 1) % 3);
   next_cull = cull;
   for (i = 0; i < nt; i++) {
      const GLuint *t = elts + start + 3 * i;
      const GrVertex *a = verts + t[0], *b = verts + t[1], *cc = verts + t[2];
      dropped[i] = fxs_classify(a->x, a->y, b->x, b->y, cc->x, cc->y, cull) == FXS_DROP;
      if (dropped[i])
         continue;
      want[3 * nw] = t[0]; want[3 * nw + 1] = t[1]; want[3 * nw + 2] = t[2];
      wantidx[nw] = i;
      nw++;
   }
   ncalls = nrec = 0;
   fxStripsRenderTriangles(ctx, start, start + 3 * nt, 0);
   next_cull = -1;
   if (prim_calls != before + 1)
      FAIL("%s: fxRenderPrimitive called %d times", what, prim_calls - before);
   for (c = 0; c < ncalls; c++) {
      const unsigned *v = rec + call_first[c], n = call_n[c];
      if (call_cull[c] != cull)
         FAIL("%s: Glide culled with mode %d during a draw classified with %d",
              what, call_cull[c], cull);
      if (call_mode[c] == GR_TRIANGLES) {
         if (n % 3) FAIL("%s: GR_TRIANGLES with %u vertices", what, n);
         for (k = 0; k + 2 < n; k += 3, ng++) {
            got[3 * ng] = gotwin[3 * ng] = v[k];
            got[3 * ng + 1] = gotwin[3 * ng + 1] = v[k + 1];
            got[3 * ng + 2] = gotwin[3 * ng + 2] = v[k + 2];
            gotkind[ng] = GR_TRIANGLES;
         }
      } else if (call_mode[c] == GR_TRIANGLE_STRIP || call_mode[c] == GR_TRIANGLE_FAN) {
         if (n < 4) FAIL("%s: a run of %u vertices", what, n);
         for (k = 0; k + 2 < n; k++, ng++) {
            /* strip k: (v[k], v[k+1], v[k+2]); fan k: (v[0], v[k+1], v[k+2]) */
            const int strip = call_mode[c] == GR_TRIANGLE_STRIP;
            const unsigned a0 = strip ? v[k] : v[0], a1 = v[k + 1], a2 = v[k + 2];
            if (strip && (k & 1)) {   /* odd strip triangle: GL winding */
               got[3 * ng] = a1; got[3 * ng + 1] = a0;
            } else {
               got[3 * ng] = a0; got[3 * ng + 1] = a1;
            }
            got[3 * ng + 2] = a2;
            gotkind[ng] = (int) call_mode[c];
         }
      } else {
         FAIL("%s: grDrawVertexArray mode %u", what, (unsigned) call_mode[c]);
      }
   }
   if (ng != nw) {
      FAIL("%s: %u triangles drawn, %u expected", what, ng, nw);
      return;
   }
   for (i = 0; i < nw; i++) {
      unsigned a[3], b[3];
      memcpy(a, want + 3 * i, sizeof a);
      memcpy(b, got + 3 * i, sizeof b);
      if (gotkind[i] == GR_TRIANGLES && memcmp(a, gotwin + 3 * i, sizeof a))
         FAIL("%s: independent triangle %u lost its vertex order", what, i);
      cyc(a);
      cyc(b);
      if (memcmp(a, b, sizeof a)) {
         FAIL("%s: triangle %u (%u %u %u) drawn as (%u %u %u)", what, i,
              want[3 * i], want[3 * i + 1], want[3 * i + 2],
              got[3 * i], got[3 * i + 1], got[3 * i + 2]);
         return;
      }
      if (gotkind[i] != GR_TRIANGLES) {
         /* only the setup unit looks at it, on a rotated window: it must be
          * well clear of zero area and not culled (fxs_classify's margin is
          * never below 1/4: s >= 1) */
         const double ar = area2(elts + start + 3 * wantidx[i]);
         if (fabs(ar) < 0.25 || culled_sign(ar, cull))
            FAIL("%s: triangle %u shares vertices with area %g under cull mode %d",
                 what, wantidx[i], ar, cull);
      }
   }
   /* what was left out: culled today, by a rule that is not fxs_classify */
   for (i = 0; i < nt; i++) {
      double ar;
      if (!dropped[i])
         continue;
      ar = area2(elts + start + 3 * i);
      if (fabs(ar) < 0.25 || !culled_sign(ar, cull))
         FAIL("%s: triangle %u left out with area %g under cull mode %d",
              what, i, ar, cull);
   }
}

static void
grid( unsigned w, unsigned h, unsigned *nt )
{
   unsigned i, j, n = 0, lw = w + 1;
   for (i = 0; i <= h; i++)
      for (j = 0; j <= w; j++) {
         GrVertex *v = verts + i * lw + j;
         v->x = 10.0f + j * rndf(2.0f, 40.0f) + rndf(-2, 2);
         v->y = 10.0f + i * rndf(2.0f, 30.0f) + rndf(-2, 2);
         if (rnd() % 9 == 0) v->y = 10.0f + i * 7.0f;          /* collinear rows */
         if (j && rnd() % 17 == 0) *v = v[-1];                  /* coincident */
      }
   for (i = 0; i < h; i++)
      for (j = 0; j < w; j++) {
         unsigned v1 = i * lw + j + 1, v2 = v1 - 1, v3 = v2 + lw, v4 = v3 + 1;
         elts[n++] = v2; elts[n++] = v3; elts[n++] = v1;
         elts[n++] = v1; elts[n++] = v3; elts[n++] = v4;
      }
   *nt = n / 3;
}

/* 400 q3map quads (3,0,2),(2,0,1) at elts[3..]: a 3-index offset start */
static void
quads( void )
{
   unsigned i;
   for (i = 0; i < 400; i++) {
      unsigned b = 4 * i;
      verts[b].x = 10 + (i % 30) * 31; verts[b].y = 10 + (i / 30) * 41;
      verts[b + 1].x = verts[b].x + 25; verts[b + 1].y = verts[b].y;
      verts[b + 2].x = verts[b].x + 25; verts[b + 2].y = verts[b].y + 30;
      verts[b + 3].x = verts[b].x;      verts[b + 3].y = verts[b].y + 30;
      elts[3 + 6 * i] = b + 3; elts[4 + 6 * i] = b;     elts[5 + 6 * i] = b + 2;
      elts[6 + 6 * i] = b + 2; elts[7 + 6 * i] = b;     elts[8 + 6 * i] = b + 1;
   }
}

/* the STRIPS report lines in the log, in order */
static int
report_lines( char lines[][1024], int max )
{
   FILE *f = fopen("C:\\retrogl.log", "r");
   int n = 0;
   char line[1024];
   if (!f)
      return -1;
   while (n < max && fgets(line, sizeof line, f))
      if (strstr(line, "STRIPS mode=")) {
         line[strcspn(line, "\r\n")] = '\0';
         strcpy(lines[n++], line);
      }
   fclose(f);
   return n;
}

int
main( void )
{
   static GLcontext ctx, ctx2;
   static TNLcontext tnl;
   static struct tfxMesaContext fx, fx2;
   static char lines[8][1024];
   const int mode = fxStripsInit(render_primitive);
   const char *lg = getenv("RETROGL_STRIPS_LOG");
   const int logging = !(lg && strcmp(lg, "0") == 0);
   unsigned nt, rep;
   unsigned long fr1;
   int cull, nl, before;

   printf("mode %d\n", mode);
   if (mode == FXS_MODE_OFF)
      return 0;

   ctx.DriverCtx = &fx;
   ctx.swtnl_context = &tnl;
   fx.verts = verts;
   fx.glideContext = 1;
   ctx2 = ctx;
   ctx2.DriverCtx = &fx2;
   fx2.verts = verts;
   fx2.glideContext = 1;
   tnl.vb.Elts = elts;

   for (rep = 0; rep < 40; rep++)
      for (cull = 0; cull <= 2; cull++) {
         grid(1 + rnd() % 20, 1 + rnd() % 8, &nt);
         check(&ctx, 0, nt, cull, "jittered patch");
      }
   /* quads, a 3-index offset start, and a count that is not a multiple of 3 */
   quads();
   for (cull = 0; cull <= 2; cull++)
      check(&ctx, 3, 800, cull, "quads");
   ncalls = nrec = 0;
   fxStripsRenderTriangles(&ctx, 3, 3 + 3 * 800 + 2, 0);   /* 2 stray indices */
   {
      unsigned drawn = 0, c;
      for (c = 0; c < ncalls; c++)
         drawn += call_mode[c] == GR_TRIANGLES ? call_n[c] / 3 : call_n[c] - 2;
      if (drawn > 800) FAIL("stray indices were drawn (%u triangles)", drawn);
   }
   /* a soup that crosses the 256-triangle passes */
   {
      unsigned i;
      for (i = 0; i < 64; i++) {
         verts[i].x = rndf(0, 1000);
         verts[i].y = rndf(0, 700);
      }
      for (i = 0; i < 3 * 3000; i++)
         elts[i] = rnd() % 64;
   }
   for (cull = 0; cull <= 2; cull++)
      check(&ctx, 0, 3000, cull, "3000-triangle soup");

   /* Glide's cull state changed behind the ICD's back; check() fails any
    * grDrawVertexArray made while Glide culls with another mode than the
    * classifier used */
   grid(12, 6, &nt);
   check(&ctx, 0, nt, GR_CULL_NEGATIVE, "cull: set");
   glide_cull = GR_CULL_DISABLE;      /* a grCullMode swallowed (lost context) */
   rgl_swaps++;
   check(&ctx, 0, nt, GR_CULL_NEGATIVE, "cull: re-asserted at the next frame");
   glide_cull = GR_CULL_POSITIVE;     /* grGlideSetState: another context's */
   check(&ctx2, 0, nt, GR_CULL_NEGATIVE, "cull: another context");
   check(&ctx, 0, nt, GR_CULL_NEGATIVE, "cull: back to the first context");
   fx.glideContext = 2;               /* a new Glide context, same fxMesa */
   glide_cull = GR_CULL_DISABLE;
   check(&ctx, 0, nt, GR_CULL_NEGATIVE, "cull: a new Glide context");
   before = cull_calls;
   check(&ctx, 0, nt, GR_CULL_NEGATIVE, "cull: steady");
   check(&ctx, 0, nt, GR_CULL_NEGATIVE, "cull: steady");
   if (cull_calls != before)
      FAIL("grCullMode called %d times in a steady frame", cull_calls - before);
   check(&ctx, 0, nt, GR_CULL_POSITIVE, "cull: mode change in the frame");
   check(&ctx, 0, nt, GR_CULL_DISABLE, "cull: off in the frame");

   /* the report: due once 500 swaps have passed, written at the next frame's
    * first strips draw before that draw is counted. Line 1 covers everything
    * above; the period after it is exactly five 800-triangle quad batches,
    * and the draw that writes line 2 (a 64-triangle patch) is not in it */
   quads();
   rgl_swaps += 600;
   fr1 = rgl_swaps;   /* no line yet: the first period started at swap 0 */
   check(&ctx, 3, 800, GR_CULL_DISABLE, "report: first quad batch");
   for (rep = 0; rep < 4; rep++)
      check(&ctx, 3, 800, GR_CULL_DISABLE, "report: quad batch");
   rgl_swaps += 500;
   grid(8, 4, &nt);
   check(&ctx, 0, nt, GR_CULL_DISABLE, "report: the frame that writes it");
   nl = report_lines(lines, 8);
   if (!logging) {
      if (nl > 0) FAIL("RETROGL_STRIPS_LOG=0 and still %d STRIPS line(s)", nl);
   } else if (nl != 2) {
      FAIL("%d STRIPS report line(s) in C:\\retrogl.log, 2 expected", nl);
   } else {
      /* hand-derived: 4000 triangles over 500 frames. Mode 1: each quad one
       * 4-vertex strip (2000 runs, its first triangle as given); mode 2: no
       * quad qualifies, 4 GR_TRIANGLES calls a batch (20 / 500 = 0.04) */
      const char *exp1 =
         "STRIPS mode=1 over 500 frames, per frame: 8.0 tris -> 0.0 culled "
         "in the ICD, 8.0 in 4.0 strips, 0.0 in 0.0 fans, 0.0 independent "
         "(0.0 thin/degenerate); 4.0 grDrawVertexArray calls; FIFO vertices "
         "saved 8.0 of <= 24.0 (33%), packet headers saved 4.0; windows as "
         "today 50%";
      const char *exp2 =
         "STRIPS mode=2 over 500 frames, per frame: 8.0 tris -> 0.0 culled "
         "in the ICD, 0.0 in 0.0 strips, 0.0 in 0.0 fans, 8.0 independent "
         "(0.0 thin/degenerate); 0.0 grDrawVertexArray calls; FIFO vertices "
         "saved 0.0 of <= 24.0 (0%), packet headers saved 0.0; windows as "
         "today 100%";
      char over[64];
      snprintf(over, sizeof over, "STRIPS mode=%d over %lu frames, ", mode, fr1);
      if (strncmp(lines[0], over, strlen(over)))
         FAIL("report line 1 is not the %lu-frame one: %s", fr1, lines[0]);
      if (strcmp(lines[1], mode == FXS_MODE_GL ? exp1 : exp2))
         FAIL("report line 2:\n  got  %s\n  want %s", lines[1],
              mode == FXS_MODE_GL ? exp1 : exp2);
   }
   if (prim_bad) FAIL("fxRenderPrimitive got a primitive other than GL_TRIANGLES");
   if (max_count > 768)
      FAIL("a grDrawVertexArray call carried %u vertices (FX_ELT_CHUNK is 768)",
           (unsigned) max_count);
   printf("%s: %d failure(s), %d draws, %d grCullMode call(s)\n",
          fails ? "FAILED" : "OK", fails, prim_calls, cull_calls);
   return fails ? 1 : 0;
}
