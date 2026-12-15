/* icd_strips_glue.c - host harness for the ICD's RETROGL_STRIPS glue.
 *
 * NOT a standalone test (run_all.sh compiles tests/native/test_*.c only):
 * tests/python/test_icd_strips_source.py compiles it together with the
 * fork's REAL src/mesa/drivers/glide/fxstrips.c, against the fork's own Mesa
 * and Glide headers, with -DFX - so what runs here is the code the ICD runs
 * (fxStripsInit, fxStripsRenderTriangles), on the host, with a recording
 * grDrawVertexArray in place of Glide.
 *
 * usage: icd_strips_glue           (RETROGL_STRIPS from the environment)
 * prints "mode N" (fxStripsInit's answer); with a mode on it then feeds
 * index lists through fxStripsRenderTriangles - a Quake III patch, a batch
 * of quads, zig-zag polygons, a jittered grid with slivers and collapsed
 * rows, and a 3000-triangle soup that crosses the 256-triangle passes - under
 * every cull mode, and checks that the recorded Glide calls draw exactly the
 * input triangles that are not culled, in order, with the same winding, that
 * every independent triangle keeps its own vertex order, that no call carries
 * more than 768 vertices (the batched renderer's FX_ELT_CHUNK), that
 * fxRenderPrimitive(GL_TRIANGLES) is called once a draw, and that the report
 * line reaches C:\retrogl.log (a file of that name in the current directory
 * on the host). Exit 0 = all good, and a summary line.
 */
#include "glheader.h"
#include "mtypes.h"
#include "tnl/t_context.h"
#include "fxdrv.h"
#include "fxstrips.h"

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
static unsigned rec[9 * MAXT], nrec;
static int prim_calls, prim_bad, fails;
static FxU32 max_count;   /* the most vertices one call carried */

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
   ncalls++;
   for (i = 0; i < Count; i++)
      rec[nrec++] = (unsigned) ((GrVertex *) p[i] - verts);
}

static void
render_primitive( GLcontext *ctx, GLenum prim )
{
   (void) ctx;
   prim_calls++;
   prim_bad += prim != GL_TRIANGLES;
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

/* draw elts[start, start+3*nt) through the ICD and check the recorded calls */
static void
check( GLcontext *ctx, unsigned start, unsigned nt, int cull, const char *what )
{
   static unsigned want[3 * MAXT], got[3 * MAXT], gotwin[3 * MAXT];
   static int gotkind[MAXT];
   fxMesaContext fx = FX_CONTEXT(ctx);
   unsigned i, c, k, nw = 0, ng = 0;
   int before = prim_calls;

   fx->cullMode = cull;
   for (i = 0; i < nt; i++) {
      const GLuint *t = elts + start + 3 * i;
      const GrVertex *a = verts + t[0], *b = verts + t[1], *cc = verts + t[2];
      if (fxs_classify(a->x, a->y, b->x, b->y, cc->x, cc->y, cull) == FXS_DROP)
         continue;
      want[3 * nw] = t[0]; want[3 * nw + 1] = t[1]; want[3 * nw + 2] = t[2];
      nw++;
   }
   ncalls = nrec = 0;
   fxStripsRenderTriangles(ctx, start, start + 3 * nt, 0);
   if (prim_calls != before + 1)
      FAIL("%s: fxRenderPrimitive called %d times", what, prim_calls - before);
   for (c = 0; c < ncalls; c++) {
      const unsigned *v = rec + call_first[c], n = call_n[c];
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

int
main( void )
{
   static GLcontext ctx;
   static TNLcontext tnl;
   static struct tfxMesaContext fx;
   const int mode = fxStripsInit(render_primitive);
   unsigned nt, i, rep;
   int cull;
   FILE *f;
   char line[1024];

   printf("mode %d\n", mode);
   if (mode == FXS_MODE_OFF)
      return 0;

   ctx.DriverCtx = &fx;
   ctx.swtnl_context = &tnl;
   fx.verts = verts;
   tnl.vb.Elts = elts;

   for (rep = 0; rep < 40; rep++)
      for (cull = 0; cull <= 2; cull++) {
         grid(1 + rnd() % 20, 1 + rnd() % 8, &nt);
         check(&ctx, 0, nt, cull, "jittered patch");
      }
   /* quads, a 3-index offset start, and a count that is not a multiple of 3 */
   for (i = 0; i < 400; i++) {
      unsigned b = 4 * i;
      verts[b].x = 10 + (i % 30) * 31; verts[b].y = 10 + (i / 30) * 41;
      verts[b + 1].x = verts[b].x + 25; verts[b + 1].y = verts[b].y;
      verts[b + 2].x = verts[b].x + 25; verts[b + 2].y = verts[b].y + 30;
      verts[b + 3].x = verts[b].x;      verts[b + 3].y = verts[b].y + 30;
      elts[3 + 6 * i] = b + 3; elts[4 + 6 * i] = b;     elts[5 + 6 * i] = b + 2;
      elts[6 + 6 * i] = b + 2; elts[7 + 6 * i] = b;     elts[8 + 6 * i] = b + 1;
   }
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
   for (i = 0; i < 64; i++) {
      verts[i].x = rndf(0, 1000);
      verts[i].y = rndf(0, 700);
   }
   for (i = 0; i < 3 * 3000; i++)
      elts[i] = rnd() % 64;
   for (cull = 0; cull <= 2; cull++)
      check(&ctx, 0, 3000, cull, "3000-triangle soup");

   /* the report: due once 500 swaps have passed */
   rgl_swaps += 600;
   grid(8, 4, &nt);
   check(&ctx, 0, nt, 0, "report frame");
   f = fopen("C:\\retrogl.log", "r");
   if (!f) {
      FAIL("no C:\\retrogl.log line written");
   } else {
      int seen = 0;
      while (fgets(line, sizeof line, f))
         if (strstr(line, "STRIPS mode=") && strstr(line, "FIFO vertices saved"))
            seen = 1;
      fclose(f);
      if (!seen) FAIL("no STRIPS report line in C:\\retrogl.log");
   }
   if (prim_bad) FAIL("fxRenderPrimitive got a primitive other than GL_TRIANGLES");
   if (max_count > 768)
      FAIL("a grDrawVertexArray call carried %u vertices (FX_ELT_CHUNK is 768)",
           (unsigned) max_count);
   printf("%s: %d failure(s), %d draws\n", fails ? "FAILED" : "OK", fails, prim_calls);
   return fails ? 1 : 0;
}
