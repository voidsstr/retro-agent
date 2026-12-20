/* test_icd_lightsplit.c
 *
 * ICD candidate RETROGL_LIGHTSPLIT (ICD queue item B1, step 2; 2026-12-19,
 * clean-room lane; fork retro3dfx-gl branch retro3dfx-0100-lightsplit,
 * src/mesa/drivers/glide/fxlsplit.h). Step 1 (test_d3_lightterm_split.c)
 * showed, on a host model, that DOOM 3's vertex-mode light term reads 0.73 of
 * the per-pixel reference over a lit wall, and that cutting the big triangles
 * closes the gap. That model cut a triangle into four from its three corners
 * and its centroid. A driver cannot: the triangle across an edge must cut it
 * alike, or the two meet at a T-junction and crack. So the ICD decides per
 * EDGE, from the edge's two vertices alone (fxls_edge_cut), and cuts each
 * triangle by the pattern of its cut edges (fxls_pattern). This test runs the
 * ICD's own cut (fxls_split) on the same quad and lights as step 1 and asserts:
 *
 * - the per-edge cut closes the gap as the step-1 model did: within 3.5 % of
 *   the reference over the lit area at every light tested, and never further
 *   from it than the vertex term alone;
 * - the two triangles of the quad cut their shared diagonal at bit-identical
 *   points - no T-junction;
 * - every piece keeps its triangle's winding, and the pieces cover it exactly;
 * - the midpoint arithmetic is symmetric bit for bit (the two triangles across
 *   an edge see its ends in opposite orders) and perspective-correct;
 * - the term is fxd3pal.h fxd3p_norm_term's, bit for bit (the term the ICD put
 *   at every vertex);
 * - which draws may be cut: the depth plan and the refusal reasons, with DOOM
 *   3's DOT3 pass among the ones that are - GL_DST_ALPHA, GL_ZERO into the
 *   alpha alone (it multiplies the falloff stored before it), GL_EQUAL with
 *   depth writes off. 0.1.100-lsplit1 refused every blend that reads the
 *   destination, so on .124 it cut none of 905,207 DOT3 draws (2026-12-19);
 *   the blend is no longer asked;
 * - the edge set: an edge is shared only by two triangles gathered in the same
 *   set, one each way round, facing the same way, both thick enough;
 * - exact coverage, the reason the blend need not be asked: a mesh drawn whole
 *   and drawn cut covers every pixel the same number of times under a model of
 *   the chip's rasterizer (vertices rounded to 1/16 px, pixel centres, the
 *   top-left rule, back faces culled or not) - in one set, in two, with a
 *   silhouette and with doubled triangles. lsplit1's rule (outline edges cut
 *   too), a rule blind to facing and one blind to how often an edge was filed
 *   do not: the test fails all three, so it can tell.
 *
 * TRUE SOURCE: fxlsplit.h and fxd3pal.h when this checkout's fork clone
 * carries them, else the pinned copies.
 */
#include "munit.h"
#include <math.h>
#include <string.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxlsplit.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxlsplit.h"
#    define LSP_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxlsplit.h"
#  endif
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#  endif
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3pal.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3pal.h"
#  endif
#endif
#ifndef FXLSPLIT_H
#  include "fxlsplit_pin.h"
#  define LSP_FROM "pinned copy: tests/native/fxlsplit_pin.h"
#endif
#ifndef FXDOOM3_H
#  include "fxdoom3_pin.h"
#endif
#ifndef FXD3PAL_H
#  include "fxd3pal_pin.h"
#endif

#define QW 256.0f               /* quad edge, window pixels (step 1's) */
#define LIT 0.1                 /* lit area: reference term at least this */

static double lsp_light[3];

/* the light vector at window point (x, y): affine, as DOOM 3's vertex program
 * makes it */
static void
lsp_lvec(double x, double y, float l[3])
{
   l[0] = (float) (lsp_light[0] - x);
   l[1] = (float) (lsp_light[1] - y);
   l[2] = (float) lsp_light[2];
}

/* the reference: flat normal . normalise(l) at the pixel, clamped */
static double
lsp_ref(double x, double y)
{
   double l0 = lsp_light[0] - x, l1 = lsp_light[1] - y, l2 = lsp_light[2];
   double t = l2 / sqrt(l0 * l0 + l1 * l1 + l2 * l2);
   return t < 0.0 ? 0.0 : t;
}

/* a vertex as the ICD emits it: x, y, ooz, 1/w, white with the term in the
 * alpha (fxsetup.c fxd3PaletteForDraw + the vertex emit's fx_pack_ub) */
static void
lsp_vertex(fxls_vtx *v, fxls_node *n, double x, double y, float oow)
{
   memset(v, 0, sizeof *v);
   v->f[FXLS_X] = (float) x;
   v->f[FXLS_Y] = (float) y;
   v->f[2] = 0.5f;
   v->f[FXLS_OOW] = oow;
   lsp_lvec(x, y, n->l);
   v->b[FXLS_PARGB * 4 + 0] = 255;
   v->b[FXLS_PARGB * 4 + 1] = 255;
   v->b[FXLS_PARGB * 4 + 2] = 255;
   v->b[FXLS_PARGB * 4 + 3] = fxls_pack(fxd3p_norm_term(n->l[0], n->l[1], n->l[2]));
   n->v = v;
   n->term = (float) v->b[FXLS_PARGB * 4 + 3] * (1.0f / 255.0f);
}

typedef struct {
   double worst, brightest, mean;
   long cut, pieces;
} lsp_result;

static double lsp_sum_v, lsp_sum_r;

static double
lsp_signed_area(const fxls_vtx *a, const fxls_vtx *b, const fxls_vtx *c)
{
   return ((double) b->f[FXLS_X] - a->f[FXLS_X]) * ((double) c->f[FXLS_Y] - a->f[FXLS_Y])
        - ((double) c->f[FXLS_X] - a->f[FXLS_X]) * ((double) b->f[FXLS_Y] - a->f[FXLS_Y]);
}

/* one triangle as Glide draws it: the alpha byte interpolated linearly */
static void
lsp_raster(const fxls_vtx *t0, const fxls_vtx *t1, const fxls_vtx *t2, lsp_result *r)
{
   const fxls_vtx *t[3] = { t0, t1, t2 };
   double px[3], py[3], tv[3], den, minx, maxx, miny, maxy;
   int k, x, y;

   for (k = 0; k < 3; k++) {
      px[k] = t[k]->f[FXLS_X];
      py[k] = t[k]->f[FXLS_Y];
      tv[k] = t[k]->b[FXLS_PARGB * 4 + 3] / 255.0;
   }
   den = (py[1] - py[2]) * (px[0] - px[2]) + (px[2] - px[1]) * (py[0] - py[2]);
   minx = fmin(px[0], fmin(px[1], px[2]));
   maxx = fmax(px[0], fmax(px[1], px[2]));
   miny = fmin(py[0], fmin(py[1], py[2]));
   maxy = fmax(py[0], fmax(py[1], py[2]));
   for (y = (int) floor(miny); y < (int) ceil(maxy); y++)
      for (x = (int) floor(minx); x < (int) ceil(maxx); x++) {
         /* a centre on a shared edge counts in both, as in step 1 */
         double cx = x + 0.5, cy = y + 0.5;
         double a = ((py[1] - py[2]) * (cx - px[2]) + (px[2] - px[1]) * (cy - py[2])) / den;
         double b = ((py[2] - py[0]) * (cx - px[2]) + (px[0] - px[2]) * (cy - py[2])) / den;
         double g = 1.0 - a - b, v, rf;
         if (a < -1e-9 || b < -1e-9 || g < -1e-9)
            continue;
         v = a * tv[0] + b * tv[1] + g * tv[2];
         rf = lsp_ref(cx, cy);
         if (rf < LIT)
            continue;
         if (v / rf < r->worst) r->worst = v / rf;
         if (v / rf > r->brightest) r->brightest = v / rf;
         lsp_sum_v += v;
         lsp_sum_r += rf;
      }
}

static fxls_vtx lsp_pool[2 * FXLS_TRI_MIDS];
static void *lsp_out[2 * FXLS_TRI_PTRS];

/* the quad's two triangles (step 1's 0-1-2 and 0-2-3) under a light at
 * (fx, fy) quads, height fh quads; split = run the ICD's cut. The pieces of
 * both triangles stay in lsp_out / lsp_pool for the caller. */
static lsp_result
lsp_run(double fx, double fy, double fh, int split, fxls_sink *s)
{
   static const double q[4][2] = { {0, 0}, {QW, 0}, {QW, QW}, {0, QW} };
   static const int tri[2][3] = { {0, 1, 2}, {0, 2, 3} };
   static const int lev0[3] = { 0, 0, 0 };
   static fxls_vtx cv[4];
   static fxls_node cn[4];
   lsp_result r = { 1e9, 0.0, 0.0, 0, 0 };
   int i, k;

   lsp_light[0] = fx * QW;
   lsp_light[1] = fy * QW;
   lsp_light[2] = fh * QW;
   lsp_sum_v = lsp_sum_r = 0.0;
   for (k = 0; k < 4; k++)
      lsp_vertex(&cv[k], &cn[k], q[k][0], q[k][1], 1.0f);
   s->pool = lsp_pool;
   s->pool_n = 0;
   s->out = lsp_out;
   s->out_n = 0;
   for (i = 0; i < 2; i++) {
      const fxls_node *a = &cn[tri[i][0]], *b = &cn[tri[i][1]], *c = &cn[tri[i][2]];
      unsigned int first = s->out_n;
      int made = split ? fxls_split(a, b, c, lev0, 1, s) : 0;
      if (!made) {
         lsp_raster(a->v, b->v, c->v, &r);
         r.pieces++;
         continue;
      }
      r.cut++;
      r.pieces += made;
      for (k = (int) first; k < (int) s->out_n; k += 3)
         lsp_raster((const fxls_vtx *) s->out[k], (const fxls_vtx *) s->out[k + 1],
                    (const fxls_vtx *) s->out[k + 2], &r);
   }
   r.mean = lsp_sum_r > 0.0 ? lsp_sum_v / lsp_sum_r : 0.0;
   return r;
}

static void
lsp_print(const char *what, lsp_result r)
{
   printf("    %-34s lit-area %.3f  worst %.3f  brightest %.3f  cut %ld  pieces %ld\n",
          what, r.mean, r.worst, r.brightest, r.cut, r.pieces);
}

TEST(the_term_is_the_one_the_icd_puts_at_every_vertex)
{
   /* fxls_term is fxd3pal.h fxd3p_norm_term's expression, repeated so the
    * header stands alone: bit-identical over a sweep of light vectors,
    * including z <= 0 and a zero vector */
   int i, bad = 0;
   unsigned long s = 7u;
   for (i = 0; i < 200000; i++) {
      float l[3];
      int k;
      for (k = 0; k < 3; k++) {
         s = s * 1103515245ul + 12345ul;
         l[k] = (float) ((int) ((s >> 8) & 0xffff) - 32768) / 64.0f;
      }
      if (i % 1000 == 0)
         l[2] = 0.0f;
      if (i == 5)
         l[0] = l[1] = l[2] = 0.0f;
      {
         float a = fxls_term(l[0], l[1], l[2]), b = fxd3p_norm_term(l[0], l[1], l[2]);
         if (memcmp(&a, &b, sizeof a))
            bad++;
      }
   }
   printf("    (%s)\n", LSP_FROM);
   CHECK_EQ_I(bad, 0);
   /* fx_pack_ub's rounding */
   CHECK_EQ_U(fxls_pack(0.0f), 0);
   CHECK_EQ_U(fxls_pack(1.0f), 255);
   CHECK_EQ_U(fxls_pack(0.5f), 128);
   CHECK_EQ_U(fxls_pack(-0.2f), 0);
   CHECK_EQ_U(fxls_pack(1.7f), 255);
}

TEST(the_edge_cut_closes_the_gap_over_the_centre)
{
   fxls_sink s;
   lsp_result old = lsp_run(0.5, 0.5, 0.5, 0, &s);
   lsp_result fix = lsp_run(0.5, 0.5, 0.5, 1, &s);
   lsp_print("vertex term, light 0.5 over centre", old);
   lsp_print("edge cut, light 0.5 over centre", fix);
   CHECK(old.mean > 0.70 && old.mean < 0.76, "the vertex term no longer reads ~0.73 here");
   CHECK(fix.mean > 0.965 && fix.mean < 1.035, "the edge cut leaves the lit area more than 3.5 % off");
   CHECK(fix.worst > 0.90, "the edge cut's worst pixel is below 0.90");
   CHECK(fix.cut == 2, "both triangles should be cut under this light");
   CHECK(fix.pieces <= 2 * 16, "more than 16 pieces a triangle");
}

TEST(the_edge_cut_is_closer_at_every_light_tested)
{
   /* step 1's lights: over the centre, off-centre, near a corner, outside the
    * quad; low and mid */
   static const double cfg[][3] = {
      {0.5, 0.5, 0.15}, {0.5, 0.5, 0.5}, {0.3, 0.6, 0.3}, {0.1, 0.1, 0.25},
      {0.8, 0.4, 0.6}, {1.3, 0.5, 0.4},
   };
   size_t i;
   for (i = 0; i < sizeof cfg / sizeof cfg[0]; i++) {
      fxls_sink s;
      lsp_result old = lsp_run(cfg[i][0], cfg[i][1], cfg[i][2], 0, &s);
      lsp_result fix = lsp_run(cfg[i][0], cfg[i][1], cfg[i][2], 1, &s);
      char what[64];
      snprintf(what, sizeof what, "light (%.1f, %.1f) h %.2f: old", cfg[i][0], cfg[i][1], cfg[i][2]);
      lsp_print(what, old);
      snprintf(what, sizeof what, "light (%.1f, %.1f) h %.2f: cut", cfg[i][0], cfg[i][1], cfg[i][2]);
      lsp_print(what, fix);
      CHECK(fabs(1.0 - old.mean) > 0.03, "the vertex term is within 3 % here - not a test of the cut");
      CHECK(fabs(1.0 - fix.mean) <= fabs(1.0 - old.mean) + 1e-9,
            "the cut moved the lit area further from the reference");
      CHECK(fabs(1.0 - fix.mean) < 0.035, "the cut leaves the lit area more than 3.5 % off");
   }
}

TEST(a_far_light_is_not_cut)
{
   fxls_sink s;
   lsp_result fix = lsp_run(0.5, 0.5, 3.0, 1, &s);
   CHECK_EQ_I(fix.cut, 0);
   CHECK_EQ_U(s.pool_n, 0);
}

/* the points the pieces of triangle `which` (0 or 1) put on the quad's
 * diagonal (0,0)-(QW,QW), as their bits, sorted */
static int
lsp_diag_points(const fxls_sink *s, unsigned int from, unsigned int to, float out[][2], int max)
{
   unsigned int k;
   int n = 0, i, j;
   for (k = from; k < to; k++) {
      const fxls_vtx *v = (const fxls_vtx *) s->out[k];
      if (v->f[FXLS_X] != v->f[FXLS_Y])
         continue;
      for (i = 0; i < n; i++)
         if (!memcmp(out[i], &v->f[FXLS_X], sizeof out[i]))
            break;
      if (i == n && n < max) {
         out[n][0] = v->f[FXLS_X];
         out[n][1] = v->f[FXLS_Y];
         n++;
      }
   }
   for (i = 1; i < n; i++)          /* insertion sort by x */
      for (j = i; j > 0 && out[j][0] < out[j - 1][0]; j--) {
         float t0 = out[j][0], t1 = out[j][1];
         out[j][0] = out[j - 1][0]; out[j][1] = out[j - 1][1];
         out[j - 1][0] = t0; out[j - 1][1] = t1;
      }
   return n;
}

TEST(the_two_triangles_cut_their_shared_edge_alike)
{
   /* The quad's diagonal 0-2 belongs to both triangles, which see its ends in
    * opposite orders (0 -> 2 in the first, 2 -> 0 in the second). Every point
    * one puts on it the other puts there too, with the same bits - and with the
    * same term: no T-junction, no crack. */
   static const double cfg[][3] = {
      {0.5, 0.5, 0.15}, {0.5, 0.5, 0.5}, {0.3, 0.6, 0.3}, {0.1, 0.1, 0.25},
      {0.8, 0.4, 0.6}, {1.3, 0.5, 0.4}, {0.45, 0.55, 0.2},
   };
   size_t c;
   int checked = 0;
   for (c = 0; c < sizeof cfg / sizeof cfg[0]; c++) {
      static const int tri[2][3] = { {0, 1, 2}, {0, 2, 3} };
      static const int lev0[3] = { 0, 0, 0 };
      static const double q[4][2] = { {0, 0}, {QW, 0}, {QW, QW}, {0, QW} };
      fxls_vtx cv[4];
      fxls_node cn[4];
      fxls_sink s;
      unsigned int mark[3];
      float pa[64][2], pb[64][2];
      int na, nb, i, k;

      lsp_light[0] = cfg[c][0] * QW;
      lsp_light[1] = cfg[c][1] * QW;
      lsp_light[2] = cfg[c][2] * QW;
      for (k = 0; k < 4; k++)
         lsp_vertex(&cv[k], &cn[k], q[k][0], q[k][1], 1.0f);
      s.pool = lsp_pool;
      s.pool_n = 0;
      s.out = lsp_out;
      s.out_n = 0;
      mark[0] = 0;
      for (i = 0; i < 2; i++) {
         if (!fxls_split(&cn[tri[i][0]], &cn[tri[i][1]], &cn[tri[i][2]], lev0, 1, &s)) {
            /* uncut: the triangle itself is its one piece */
            s.out[s.out_n++] = (void *) cn[tri[i][0]].v;
            s.out[s.out_n++] = (void *) cn[tri[i][1]].v;
            s.out[s.out_n++] = (void *) cn[tri[i][2]].v;
         }
         mark[i + 1] = s.out_n;
      }
      na = lsp_diag_points(&s, mark[0], mark[1], pa, 64);
      nb = lsp_diag_points(&s, mark[1], mark[2], pb, 64);
      CHECK_EQ_I(na, nb);
      if (na == nb)
         CHECK(!memcmp(pa, pb, (size_t) na * sizeof pa[0]),
               "the two triangles put different points on their shared edge");
      /* and the terms at those points agree: find each point's vertex */
      for (i = 0; i < na && na == nb; i++) {
         int ta = -1, tb = -1;
         unsigned int j;
         for (j = mark[0]; j < mark[2]; j++) {
            const fxls_vtx *v = (const fxls_vtx *) s.out[j];
            if (v->f[FXLS_X] == pa[i][0] && v->f[FXLS_Y] == pa[i][1]) {
               if (j < mark[1]) ta = v->b[FXLS_PARGB * 4 + 3];
               else tb = v->b[FXLS_PARGB * 4 + 3];
            }
         }
         CHECK(ta == tb, "a shared point carries two different terms");
      }
      if (na > 2)
         checked++;
   }
   CHECK(checked >= 3, "too few lights cut the diagonal for this to test anything");
}

TEST(every_piece_keeps_the_winding_and_the_pieces_cover_the_triangle)
{
   static const double cfg[][3] = {
      {0.5, 0.5, 0.15}, {0.5, 0.5, 0.5}, {0.3, 0.6, 0.3}, {0.1, 0.1, 0.25},
      {0.8, 0.4, 0.6}, {1.3, 0.5, 0.4},
   };
   size_t c;
   for (c = 0; c < sizeof cfg / sizeof cfg[0]; c++) {
      static const int lev0[3] = { 0, 0, 0 };
      fxls_vtx cv[3];
      fxls_node cn[3];
      fxls_sink s;
      double parent, sum = 0.0;
      unsigned int k;
      int made;

      lsp_light[0] = cfg[c][0] * QW;
      lsp_light[1] = cfg[c][1] * QW;
      lsp_light[2] = cfg[c][2] * QW;
      lsp_vertex(&cv[0], &cn[0], 0.0, 0.0, 1.0f);
      lsp_vertex(&cv[1], &cn[1], QW, 0.0, 1.0f);
      lsp_vertex(&cv[2], &cn[2], QW, QW, 1.0f);
      parent = lsp_signed_area(&cv[0], &cv[1], &cv[2]);
      s.pool = lsp_pool;
      s.pool_n = 0;
      s.out = lsp_out;
      s.out_n = 0;
      made = fxls_split(&cn[0], &cn[1], &cn[2], lev0, 1, &s);
      CHECK_EQ_U(s.out_n, (unsigned int) made * 3);
      CHECK(s.pool_n <= FXLS_TRI_MIDS, "more midpoints than FXLS_TRI_MIDS");
      CHECK(s.out_n <= FXLS_TRI_PTRS, "more piece pointers than FXLS_TRI_PTRS");
      for (k = 0; k < s.out_n; k += 3) {
         double a = lsp_signed_area((const fxls_vtx *) s.out[k], (const fxls_vtx *) s.out[k + 1],
                                    (const fxls_vtx *) s.out[k + 2]);
         CHECK(a * parent > 0.0, "a piece is wound against its triangle (culling would differ)");
         sum += a;
      }
      if (made)
         CHECK(fabs(sum - parent) < 1e-6 * fabs(parent), "the pieces do not cover the triangle");
   }
}

TEST(the_pattern_table_tiles_every_mask)
{
   /* each mask's pieces, on a unit triangle with exact midpoints: same
    * winding, total area the parent's, and every piece edge on a parent edge
    * named as that edge (fxls_piece_edge) */
   static const double P[6][2] = { {0, 0}, {1, 0}, {0, 1}, {0.5, 0}, {0.5, 0.5}, {0, 0.5} };
   int mask, k;
   for (mask = 0; mask < 8; mask++) {
      double sum = 0.0;
      for (k = 0; k < fxls_npieces[mask]; k++) {
         const unsigned char *p = fxls_pattern[mask][k];
         double a = (P[p[1]][0] - P[p[0]][0]) * (P[p[2]][1] - P[p[0]][1])
                  - (P[p[2]][0] - P[p[0]][0]) * (P[p[1]][1] - P[p[0]][1]);
         int e;
         CHECK(a > 0.0, "a pattern piece is wound against the triangle");
         sum += a;
         for (e = 0; e < 3; e++) {
            int s0 = p[e], s1 = p[e == 2 ? 0 : e + 1];
            /* a slot this mask did not make must not be used */
            CHECK(s0 < 3 || (mask >> (s0 - 3)) & 1, "a piece uses a midpoint its mask did not cut");
            (void) s1;
         }
      }
      CHECK(fabs(sum - 1.0) < 1e-12, "a mask's pieces do not cover the triangle");
   }
   /* the parent edge of a piece edge */
   CHECK_EQ_I(fxls_piece_edge(0, 3), 0);
   CHECK_EQ_I(fxls_piece_edge(3, 1), 0);
   CHECK_EQ_I(fxls_piece_edge(1, 4), 1);
   CHECK_EQ_I(fxls_piece_edge(4, 2), 1);
   CHECK_EQ_I(fxls_piece_edge(2, 5), 2);
   CHECK_EQ_I(fxls_piece_edge(5, 0), 2);
   CHECK_EQ_I(fxls_piece_edge(0, 1), 0);
   CHECK_EQ_I(fxls_piece_edge(3, 5), 3);
   CHECK_EQ_I(fxls_piece_edge(4, 0), 3);
   CHECK_EQ_I(fxls_piece_edge(3, 2), 3);
}

TEST(the_midpoint_is_symmetric_and_perspective_correct)
{
   fxls_vtx a, b, m1, m2;
   float la[3] = { 10.0f, -3.0f, 7.0f }, lb[3] = { -4.0f, 22.0f, 1.5f }, r1[3], r2[3];
   int k;

   memset(&a, 0, sizeof a);
   memset(&b, 0, sizeof b);
   for (k = 0; k < FXLS_WORDS; k++) {
      a.f[k] = 1.25f * (float) k + 0.3f;
      b.f[k] = -0.75f * (float) k + 9.1f;
   }
   a.f[FXLS_OOW] = 1.0f;
   b.f[FXLS_OOW] = 1.0f / 3.0f;
   memcpy(&a.f[FXLS_PARGB], "\x10\x80\xF0\x33", 4);
   memcpy(&b.f[FXLS_PARGB], "\x11\x81\x01\xC4", 4);
   memcpy(&a.f[FXLS_PSPEC], "\x00\xFF\x7F\x80", 4);
   memcpy(&b.f[FXLS_PSPEC], "\xFF\x00\x80\x7F", 4);
   fxls_mid_l(la, a.f[FXLS_OOW], lb, b.f[FXLS_OOW], r1);
   fxls_mid_l(lb, b.f[FXLS_OOW], la, a.f[FXLS_OOW], r2);
   CHECK(!memcmp(r1, r2, sizeof r1), "fxls_mid_l is not symmetric bit for bit");
   /* the screen midpoint of a perspective edge: (la/wa + lb/wb) / (1/wa + 1/wb) */
   for (k = 0; k < 3; k++) {
      double want = (la[k] * 1.0 + lb[k] / 3.0) / (1.0 + 1.0 / 3.0);
      CHECK(fabs(r1[k] - want) < 1e-5 * (fabs(want) + 1.0), "the midpoint light vector is not perspective-correct");
   }
   fxls_mid_vertex(&a, &b, 0.6f, &m1);
   fxls_mid_vertex(&b, &a, 0.6f, &m2);
   CHECK(!memcmp(&m1, &m2, sizeof m1), "fxls_mid_vertex is not symmetric bit for bit");
   CHECK(m1.f[FXLS_X] == 0.5f * (a.f[FXLS_X] + b.f[FXLS_X]), "x is not the screen midpoint");
   CHECK(m1.f[FXLS_OOW] == 0.5f * (a.f[FXLS_OOW] + b.f[FXLS_OOW]), "1/w is not the screen midpoint");
   CHECK_EQ_U(m1.b[FXLS_PARGB * 4 + 3], fxls_pack(0.6f));
   CHECK_EQ_U(m1.b[FXLS_PARGB * 4 + 0], (0x10 + 0x11 + 1) / 2);
   CHECK_EQ_U(m1.b[FXLS_PARGB * 4 + 2], (0xF0 + 0x01 + 1) / 2);
   CHECK_EQ_U(m1.b[FXLS_PSPEC * 4 + 1], (0xFF + 0x00 + 1) / 2);
   /* the edge test, both ways round */
   {
      fxls_node na = { &a, { 1, 2, 3 }, 0.2f }, nb = { &b, { 3, 2, 1 }, 0.9f };
      a.f[FXLS_X] = 0.0f; a.f[FXLS_Y] = 0.0f;
      b.f[FXLS_X] = 100.0f; b.f[FXLS_Y] = 0.0f;
      CHECK(fxls_edge_cut(&na, &nb, 0.5f, 0) == fxls_edge_cut(&nb, &na, 0.5f, 0),
            "the edge test is not symmetric");
      CHECK(fxls_edge_cut(&na, &nb, 0.5f, 0), "a long edge whose terms differ by 0.7 is not cut");
      CHECK(!fxls_edge_cut(&na, &nb, 0.5f, FXLS_DEPTH), "an edge at FXLS_DEPTH is cut");
      b.f[FXLS_X] = 7.0f;   /* 49 px^2 < 64 */
      CHECK(!fxls_edge_cut(&na, &nb, 0.5f, 0), "an edge under 8 px is cut");
      b.f[FXLS_X] = 100.0f;
      nb.term = 0.3f;       /* spread 0.1, rise |0.26 - 0.25| */
      CHECK(!fxls_edge_cut(&na, &nb, 0.26f, 0), "an edge the chip draws well is cut");
      CHECK(fxls_edge_cut(&na, &nb, 0.40f, 0), "an edge whose midpoint is 0.15 off is not cut");
   }
}

TEST(which_draws_may_be_cut)
{
   /* depth: the pieces' depth plane is set up from new vertices */
   CHECK_EQ_I(fxls_depth_plan(1, 0, FXLS_GL_EQUAL, 0), FXLS_RELAX);    /* DOOM 3's interactions */
   CHECK_EQ_I(fxls_depth_plan(1, 1, FXLS_GL_EQUAL, 0), FXLS_RELAX);    /* a write stores what was there */
   CHECK_EQ_I(fxls_depth_plan(1, 0, FXLS_GL_LEQUAL, 0), FXLS_RELAX);
   CHECK_EQ_I(fxls_depth_plan(1, 1, FXLS_GL_LEQUAL, 0), FXLS_NO);
   CHECK_EQ_I(fxls_depth_plan(1, 0, 0x0201u /* GL_LESS */, 0), FXLS_NO);
   CHECK_EQ_I(fxls_depth_plan(1, 0, FXLS_GL_ALWAYS, 0), FXLS_PLAIN);
   /* lsplit1 took this one: the pieces would store their own rounding of the
    * depth, which a later GL_EQUAL pass of whole triangles can miss */
   CHECK_EQ_I(fxls_depth_plan(1, 1, FXLS_GL_ALWAYS, 0), FXLS_NO);
   CHECK_EQ_I(fxls_depth_plan(0, 1, FXLS_GL_LEQUAL, 0), FXLS_PLAIN);
   CHECK_EQ_I(fxls_depth_plan(1, 0, FXLS_GL_EQUAL, 1), FXLS_NO);      /* a stencil write */
   /* the reasons, in their order; DOOM 3's DOT3 pass - one walk, GL_EQUAL with
    * depth writes off, no colour, no alpha test - is cut whatever its blend
    * (lsplit1 refused its GL_DST_ALPHA, GL_ZERO and cut nothing) */
   CHECK_EQ_I(fxls_refusal(0, FXLS_RELAX, 0, 0), FXLS_WHY_CUT);
   CHECK_EQ_I(fxls_refusal(0, FXLS_PLAIN, 0, 0), FXLS_WHY_CUT);
   CHECK_EQ_I(fxls_refusal(1, FXLS_RELAX, 0, 0), FXLS_WHY_WALKS);
   CHECK_EQ_I(fxls_refusal(1, FXLS_NO, 1, 1), FXLS_WHY_WALKS);
   CHECK_EQ_I(fxls_refusal(0, FXLS_NO, 1, 1), FXLS_WHY_DEPTH);
   CHECK_EQ_I(fxls_refusal(0, FXLS_RELAX, 1, 1), FXLS_WHY_RGB);
   CHECK_EQ_I(fxls_refusal(0, FXLS_RELAX, 0, 1), FXLS_WHY_ATEST);
   CHECK(FXLS_WHY_ARRAYS < FXLS_WHY_N && FXLS_WHY_ATEST < FXLS_WHY_N, "a reason outside the counters");
}

TEST(the_edge_set_shares_an_edge_only_with_a_neighbour_facing_the_same_way)
{
   static fxls_set set;
   fxls_vtx v[4];
   fxls_node n[4];
   int lev[3], longs, k;

   lsp_light[0] = 50.0; lsp_light[1] = 50.0; lsp_light[2] = 20.0;
   lsp_vertex(&v[0], &n[0], 0.0, 0.0, 1.0f);
   lsp_vertex(&v[1], &n[1], 100.0, 0.0, 1.0f);
   lsp_vertex(&v[2], &n[2], 100.0, 100.0, 1.0f);
   lsp_vertex(&v[3], &n[3], 0.0, 100.0, 1.0f);
   /* 0-1-2 and 0-2-3 share the diagonal, the other way round, both facing 1 */
   CHECK_EQ_I(fxls_facing(&v[0], &v[1], &v[2]), 1);
   CHECK_EQ_I(fxls_facing(&v[0], &v[2], &v[3]), 1);
   CHECK_EQ_I(fxls_facing(&v[0], &v[2], &v[1]), 0);
   CHECK_EQ_I(fxls_facing(&v[0], &v[0], &v[1]), -1);
   fxls_set_begin(&set, FXLS_SET_BITS);
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   fxls_set_file(&set, 0, 2, 3, &n[0], &n[2], &n[3], 1);
   longs = fxls_start_levels(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1, lev);
   CHECK_EQ_I(longs, 7);
   CHECK_EQ_I(lev[0], FXLS_DEPTH);    /* 0-1: nothing across it - outline */
   CHECK_EQ_I(lev[1], FXLS_DEPTH);    /* 1-2: outline */
   CHECK_EQ_I(lev[2], 0);             /* 2-0: the diagonal, shared */
   longs = fxls_start_levels(&set, 0, 2, 3, &n[0], &n[2], &n[3], 1, lev);
   CHECK_EQ_I(lev[0], 0);             /* 0-2 */
   CHECK_EQ_I(lev[1] + lev[2], 2 * FXLS_DEPTH);
   /* the same edge filed one way only, or under the other facing, is not shared */
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(1, 0, 1)), 0);
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(2, 0, 0)), 0);    /* the facing is in the key */
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(2, 0, 1)), 1);
   CHECK_EQ_I(fxls_start_level(&set, 0, 2, -1), FXLS_DEPTH);
   /* a second triangle the same way round (a doubled face, a fin): nobody cuts it */
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(2, 0, 1)), 2);
   CHECK_EQ_I(fxls_start_level(&set, 2, 0, 1), FXLS_DEPTH);
   CHECK_EQ_I(fxls_start_level(&set, 0, 2, 1), FXLS_DEPTH);
   /* a new set forgets the old one - counts too; a wrapped generation clears every slot */
   fxls_set_begin(&set, FXLS_SET_BITS);
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(0, 2, 1)), 0);
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(2, 0, 1)), 1);
   set.cur = 0xffffffffu;
   for (k = 0; k < (int) FXLS_SET_SIZE; k++)
      set.slot[k].gen = 0xffffffffu;
   fxls_set_begin(&set, FXLS_SET_BITS);
   CHECK_EQ_U(set.cur, 1u);
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(0, 1, 1)), 0);
   /* a thin triangle files its edges as "more": its neighbour leaves the edge
    * they share whole, and so does it */
   CHECK(fxls_thick(&v[0], &v[1], &v[2]), "a 100 x 100 half-square is thin");
   lsp_vertex(&v[3], &n[3], 50.0, -1.5, 1.0f);    /* 1.5 px under the 100 px edge 0-1 */
   CHECK(!fxls_thick(&v[0], &v[3], &v[1]), "a triangle 1.5 px high is thick");
   lsp_vertex(&v[3], &n[3], 50.0, -2.5, 1.0f);
   CHECK(fxls_thick(&v[0], &v[3], &v[1]), "a triangle 2.5 px high is thin");
   lsp_vertex(&v[3], &n[3], 50.0, -1.5, 1.0f);
   fxls_set_begin(&set, FXLS_SET_BITS);
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   fxls_set_file(&set, 1, 0, 3, &n[1], &n[0], &n[3], fxls_facing(&v[1], &v[0], &v[3]));
   CHECK_EQ_I(fxls_facing(&v[1], &v[0], &v[3]), 1);
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(1, 0, 1)), 2);
   CHECK_EQ_I(fxls_start_level(&set, 0, 1, 1), FXLS_DEPTH);
   CHECK_EQ_I(fxls_start_level(&set, 1, 0, 1), FXLS_DEPTH);
   lsp_vertex(&v[3], &n[3], 50.0, -2.5, 1.0f);
   fxls_set_begin(&set, FXLS_SET_BITS);
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   fxls_set_file(&set, 1, 0, 3, &n[1], &n[0], &n[3], 1);
   CHECK_EQ_I(fxls_start_level(&set, 0, 1, 1), 0);
   CHECK_EQ_I(fxls_start_level(&set, 1, 0, 1), 0);
   /* a short edge is neither filed nor looked up */
   lsp_vertex(&v[1], &n[1], 7.0, 0.0, 1.0f);
   lsp_vertex(&v[2], &n[2], 7.0, 100.0, 1.0f);
   fxls_set_begin(&set, FXLS_SET_BITS);
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(0, 1, 1)), 0);
   longs = fxls_start_levels(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1, lev);
   CHECK_EQ_I(longs & 1, 0);
   CHECK_EQ_I(lev[0], FXLS_DEPTH);
   /* the key holds every index the driver can gather */
   CHECK(fxls_edge_key(FXLS_MAX_VERTS - 1, 0, 0) != fxls_edge_key(0, FXLS_MAX_VERTS - 1, 0),
         "two edges share a key");
}

/* ---- exact coverage, under a model of the chip's rasterizer ---- */
#define CV_W 640
#define CV_H 480
#define CV_N 12                     /* quads across */
#define CV_M 9                      /* quads down */
#define CV_BN 4                     /* the back-facing patch's quads across */
#define CV_BM 3                     /* and down */
#define CV_V ((CV_N + 1) * (CV_M + 1) + (CV_BN + 1) * (CV_BM + 1) + 4)
#define CV_T (3 * CV_N * CV_M + CV_N + 2 * CV_BN * CV_BM + 2)
static signed char cv_cov[CV_H][CV_W];   /* coverage, or its change */
static int cv_x0, cv_y0, cv_x1, cv_y1;    /* the pixels a run touched */
static fxls_vtx cv_v[CV_V];
static fxls_node cv_n[CV_V];
static unsigned int cv_tri[CV_T][3];
static int cv_ntri, cv_nmesh, cv_cull = 1;
static fxls_vtx cv_pool[CV_T * FXLS_TRI_MIDS];
static void *cv_out[CV_T * FXLS_TRI_PTRS];
static fxls_set cv_set[2];
static int cv_cands[CV_T], cv_face[CV_T];   /* the driver's gather: candidates, facing (-1: drawn whole) */

/* fxlsplit.c fxls_gather's sort of one triangle: its long edges from the
 * positions, their candidates, the facing; -1 when it goes straight to the
 * draw's own batch (no candidate, or no area) */
static int
lsp_gather_sort(const fxls_node *a, const fxls_node *b, const fxls_node *c, int *facing)
{
   int cands = fxls_longs(a, b, c);
   if (cands)
      cands = fxls_cands_of(a, b, c, cands);
   *facing = cands ? fxls_facing(a->v, b->v, c->v) : -1;
   return *facing < 0 ? -1 : cands;
}

/* fxlsplit.c fxls_decide for one gathered triangle: the start levels and the
 * shared edges' midpoint terms from the set, then the cut */
static int
lsp_decide(fxls_set *set, const unsigned int e[3], const fxls_node *a, const fxls_node *b,
           const fxls_node *c, int facing, int cands, fxls_sink *s)
{
   const fxls_node *n[3];
   int lev[3];
   float tm[3];

   n[0] = a;
   n[1] = b;
   n[2] = c;
   fxls_start_levels_tm(set, e, n, facing, cands, lev, tm);
   return fxls_split_tm(a, b, c, lev, 1, tm, s);
}

static int
cv_tl(long long dx, long long dy)
{
   return dy > 0 || (dy == 0 && dx < 0);
}

/* one triangle, adding `add` to every pixel it covers: each vertex rounded to
 * 1/16 px, a pixel drawn when its centre is inside - or on an edge that is a
 * top or left one, so the two triangles of a shared edge never both take it.
 * With cv_cull a triangle without positive area is culled (the draw's front
 * face); without, one wound the other way is drawn as its mirror, the rule
 * taken over the edges reversed. */
static void
cv_raster(const fxls_vtx *a, const fxls_vtx *b, const fxls_vtx *c, int add)
{
   const long long ax = llrint(a->f[FXLS_X] * 16.0), ay = llrint(a->f[FXLS_Y] * 16.0);
   const long long bx = llrint(b->f[FXLS_X] * 16.0), by = llrint(b->f[FXLS_Y] * 16.0);
   const long long cx = llrint(c->f[FXLS_X] * 16.0), cy = llrint(c->f[FXLS_Y] * 16.0);
   long long minx, maxx, miny, maxy;
   int x, y;

   if ((bx - ax) * (cy - ay) - (by - ay) * (cx - ax) <= 0) {
      if (cv_cull || (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) == 0)
         return;
      cv_raster(a, c, b, add);
      return;
   }
   minx = ax < bx ? (ax < cx ? ax : cx) : (bx < cx ? bx : cx);
   maxx = ax > bx ? (ax > cx ? ax : cx) : (bx > cx ? bx : cx);
   miny = ay < by ? (ay < cy ? ay : cy) : (by < cy ? by : cy);
   maxy = ay > by ? (ay > cy ? ay : cy) : (by > cy ? by : cy);
   for (y = (int) (miny / 16) - 1; y <= (int) (maxy / 16) + 1; y++)
      for (x = (int) (minx / 16) - 1; x <= (int) (maxx / 16) + 1; x++) {
         const long long px = 16LL * x + 8, py = 16LL * y + 8;
         const long long e0 = (bx - ax) * (py - ay) - (by - ay) * (px - ax);
         const long long e1 = (cx - bx) * (py - by) - (cy - by) * (px - bx);
         const long long e2 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx);
         if (x < 0 || y < 0 || x >= CV_W || y >= CV_H)
            continue;
         if ((e0 > 0 || (e0 == 0 && cv_tl(bx - ax, by - ay)))
             && (e1 > 0 || (e1 == 0 && cv_tl(cx - bx, cy - by)))
             && (e2 > 0 || (e2 == 0 && cv_tl(ax - cx, ay - cy)))) {
            cv_cov[y][x] = (signed char) (cv_cov[y][x] + add);
            if (x < cv_x0) cv_x0 = x;
            if (x > cv_x1) cv_x1 = x;
            if (y < cv_y0) cv_y0 = y;
            if (y > cv_y1) cv_y1 = y;
         }
      }
}

/* a warped grid of quads, two triangles each, all facing 1 and wound so every
 * shared edge is filed both ways round; along its bottom row, one triangle
 * folded back over each outline edge - it faces the other way (a silhouette:
 * culled, so it draws nothing); a patch of quads over the lower left wound the
 * other way, every triangle facing 0 (culled, or with culling off drawn over
 * the mesh); with `doubled`, the next-to-bottom row's triangles once more,
 * after the rest (a face drawn twice: two triangles run each of its edges the
 * same way, and across its top and bottom edges one triangle runs them the
 * other way) */
static void
cv_build(double lx, double ly, double lh, int doubled)
{
   int i, j, k = 0;

   lsp_light[0] = lx; lsp_light[1] = ly; lsp_light[2] = lh;
   for (j = 0; j <= CV_M; j++)
      for (i = 0; i <= CV_N; i++, k++) {
         const double x = 24.3 + i * (470.0 / CV_N) + 4.1 * sin(0.9 * j + 0.37 * i);
         const double y = 17.9 + j * (440.0 / CV_M) + 3.3 * cos(0.71 * i - 0.23 * j);
         lsp_vertex(&cv_v[k], &cv_n[k], x, y, (float) (1.0 / (1.0 + 0.0015 * (480.0 - y))));
      }
   cv_ntri = 0;
   for (j = 0; j < CV_M; j++)
      for (i = 0; i < CV_N; i++) {
         const unsigned int v00 = (unsigned int) (j * (CV_N + 1) + i), v10 = v00 + 1;
         const unsigned int v01 = v00 + CV_N + 1, v11 = v01 + 1;
         cv_tri[cv_ntri][0] = v00; cv_tri[cv_ntri][1] = v10; cv_tri[cv_ntri][2] = v11; cv_ntri++;
         cv_tri[cv_ntri][0] = v00; cv_tri[cv_ntri][1] = v11; cv_tri[cv_ntri][2] = v01; cv_ntri++;
      }
   cv_nmesh = cv_ntri;
   /* the bottom row's outline edges run v11 -> v01; each fold takes v01 -> v11
    * with a third vertex back over the mesh */
   for (i = 0; i < CV_N; i++) {
      const unsigned int v01 = (unsigned int) (CV_M * (CV_N + 1) + i), v11 = v01 + 1;
      const unsigned int d = (unsigned int) ((CV_M - 1) * (CV_N + 1) + i);
      cv_tri[cv_ntri][0] = v01; cv_tri[cv_ntri][1] = v11; cv_tri[cv_ntri][2] = d; cv_ntri++;
   }
   if (doubled) {
      int t;
      for (t = 2 * CV_N * (CV_M - 2); t < 2 * CV_N * (CV_M - 1); t++) {
         cv_tri[cv_ntri][0] = cv_tri[t][0];
         cv_tri[cv_ntri][1] = cv_tri[t][1];
         cv_tri[cv_ntri][2] = cv_tri[t][2];
         cv_ntri++;
      }
   }
   {
      const int b0 = k;
      for (j = 0; j <= CV_BM; j++)
         for (i = 0; i <= CV_BN; i++, k++)
            lsp_vertex(&cv_v[k], &cv_n[k], 31.7 + i * 53.9 + 2.2 * sin(1.3 * j + i),
                       331.2 + j * 45.6 + 1.7 * cos(0.8 * i + j), 1.0f);
      for (j = 0; j < CV_BM; j++)
         for (i = 0; i < CV_BN; i++) {
            const unsigned int v00 = (unsigned int) (b0 + j * (CV_BN + 1) + i), v10 = v00 + 1;
            const unsigned int v01 = v00 + CV_BN + 1, v11 = v01 + 1;
            cv_tri[cv_ntri][0] = v00; cv_tri[cv_ntri][1] = v11; cv_tri[cv_ntri][2] = v10; cv_ntri++;
            cv_tri[cv_ntri][0] = v00; cv_tri[cv_ntri][1] = v01; cv_tri[cv_ntri][2] = v11; cv_ntri++;
         }
   }
   /* and one triangle alone: every edge outline */
   lsp_vertex(&cv_v[k], &cv_n[k], 520.6, 30.2, 1.0f);
   lsp_vertex(&cv_v[k + 1], &cv_n[k + 1], 631.1, 250.7, 1.0f);
   lsp_vertex(&cv_v[k + 2], &cv_n[k + 2], 515.3, 460.9, 1.0f);
   cv_tri[cv_ntri][0] = (unsigned int) k;
   cv_tri[cv_ntri][1] = (unsigned int) k + 1;
   cv_tri[cv_ntri][2] = (unsigned int) k + 2;
   cv_ntri++;
}

#define CV_RULE_SET     0   /* the driver's (fxlsplit.c fxls_gather, fxls_decide): one edge set, shared edges only */
#define CV_RULE_TWOSETS 1   /* the driver's, the triangles gathered in two sets */
#define CV_RULE_ALL     2   /* lsplit1's: every long edge may be cut */
#define CV_RULE_BLIND   3   /* shared edges, the facing ignored */
#define CV_RULE_NOCOUNT 4   /* shared edges, how often each was filed ignored */

/* the change a cut by `rule` makes to how often each pixel is covered: every
 * triangle cut taken away whole and put back as its pieces (one left whole
 * changes nothing). Returns the pixels covered a different number of times,
 * *cut the triangles cut; leaves cv_cov all zero. */
static long
cv_run(int rule, long *cut, long *pieces)
{
   fxls_sink s;
   long diff = 0;
   int t, x, y;

   cv_x0 = cv_y0 = 1 << 30;
   cv_x1 = cv_y1 = -1;
   fxls_set_begin(&cv_set[0], FXLS_SET_BITS);
   fxls_set_begin(&cv_set[1], FXLS_SET_BITS);
   for (t = 0; t < cv_ntri; t++) {
      const unsigned int *e = cv_tri[t];
      const int f = fxls_facing(cv_n[e[0]].v, cv_n[e[1]].v, cv_n[e[2]].v);
      fxls_set *set = &cv_set[rule == CV_RULE_TWOSETS && t >= cv_ntri / 2 ? 1 : 0];
      if (rule == CV_RULE_SET || rule == CV_RULE_TWOSETS) {
         cv_cands[t] = lsp_gather_sort(&cv_n[e[0]], &cv_n[e[1]], &cv_n[e[2]], &cv_face[t]);
         if (cv_cands[t] >= 0)
            fxls_set_file_cands(set, e[0], e[1], e[2], &cv_n[e[0]], &cv_n[e[1]], &cv_n[e[2]],
                                cv_face[t], cv_cands[t]);
         continue;
      }
      fxls_set_file(set, e[0], e[1], e[2], &cv_n[e[0]], &cv_n[e[1]], &cv_n[e[2]],
                    rule == CV_RULE_BLIND && f >= 0 ? 1 : f);
   }
   s.pool = cv_pool;
   s.pool_n = 0;
   s.out = cv_out;
   s.out_n = 0;
   *cut = *pieces = 0;
   for (t = 0; t < cv_ntri; t++) {
      const unsigned int *e = cv_tri[t];
      const fxls_node *a = &cv_n[e[0]], *b = &cv_n[e[1]], *c = &cv_n[e[2]];
      const int f = fxls_facing(a->v, b->v, c->v);
      fxls_set *set = &cv_set[rule == CV_RULE_TWOSETS && t >= cv_ntri / 2 ? 1 : 0];
      unsigned int first = s.out_n, k;
      int lev[3], made;

      if (rule == CV_RULE_SET || rule == CV_RULE_TWOSETS) {
         made = cv_cands[t] < 0 ? 0 : lsp_decide(set, e, a, b, c, cv_face[t], cv_cands[t], &s);
         goto drawn;
      }
      if (rule == CV_RULE_ALL)
         lev[0] = lev[1] = lev[2] = 0;
      else if (rule == CV_RULE_NOCOUNT) {
         const unsigned int *q = e;
         int k2;
         for (k2 = 0; k2 < 3; k2++) {
            const fxls_node *p0 = &cv_n[q[k2]], *p1 = &cv_n[q[k2 == 2 ? 0 : k2 + 1]];
            lev[k2] = f >= 0 && fxls_edge_long(p0, p1, 0)
                   && fxls_set_count(set, fxls_edge_key(q[k2 == 2 ? 0 : k2 + 1], q[k2], f)) > 0
                    ? 0 : FXLS_DEPTH;
         }
      }
      else
         fxls_start_levels(set, e[0], e[1], e[2], a, b, c,
                           rule == CV_RULE_BLIND && f >= 0 ? 1 : f, lev);
      made = fxls_split(a, b, c, lev, 1, &s);
   drawn:
      if (!made)
         continue;
      cv_raster(a->v, b->v, c->v, -1);
      (*cut)++;
      *pieces += made;
      for (k = first; k < s.out_n; k += 3)
         cv_raster((const fxls_vtx *) s.out[k], (const fxls_vtx *) s.out[k + 1],
                   (const fxls_vtx *) s.out[k + 2], 1);
   }
   for (y = cv_y0; y <= cv_y1; y++)
      for (x = cv_x0; x <= cv_x1; x++)
         if (cv_cov[y][x]) {
            diff++;
            cv_cov[y][x] = 0;
         }
   return diff;
}

TEST(a_cut_mesh_covers_every_pixel_as_often_as_the_mesh)
{
   /* Lights swept low over the mesh's bottom rows: its outline edges, and the
    * edges of the doubled row, are cut wherever a rule allows it. A pixel can
    * change hands only where a rounded midpoint leaves its edge's line - under
    * 1/16 px - so a rule that breaks coverage shows on a few pixels per cut
    * edge, and the sweep is what makes those add up. */
   long dset = 0, dtwo = 0, dall = 0, dblind = 0, dnocull = 0, ddbl = 0, dnocount = 0;
   long cut, pieces, cut_set = 0, cut_dbl = 0, lights = 0;
   double lx, ly, lh;
   int x, y, twice = 0;
   long covered = 0;

   for (ly = 340.0; ly <= 430.0; ly += 15.0)
      for (lx = 40.0; lx <= 480.0; lx += 55.0)
         for (lh = 12.0; lh <= 40.0; lh += 14.0) {
            long cs, ps;
            lights++;
            cv_cull = 1;
            cv_build(lx, ly, lh, 0);
            if (lights == 1) {
               /* the mesh itself covers each pixel once (the light moves no vertex) */
               int t;
               cv_x0 = cv_y0 = 1 << 30;
               cv_x1 = cv_y1 = -1;
               for (t = 0; t < cv_ntri; t++)
                  cv_raster(cv_n[cv_tri[t][0]].v, cv_n[cv_tri[t][1]].v, cv_n[cv_tri[t][2]].v, 1);
               for (y = 0; y < CV_H; y++)
                  for (x = 0; x < CV_W; x++) {
                     if (cv_cov[y][x] > 1)
                        twice++;
                     if (cv_cov[y][x])
                        covered++;
                     cv_cov[y][x] = 0;
                  }
            }
            dset += cv_run(CV_RULE_SET, &cs, &ps);
            cut_set += cs;
            dtwo += cv_run(CV_RULE_TWOSETS, &cut, &pieces);
            dall += cv_run(CV_RULE_ALL, &cut, &pieces);
            dblind += cv_run(CV_RULE_BLIND, &cut, &pieces);
            /* culling off: the folds are drawn, whole, and the back-facing
             * patch is drawn, cut */
            cv_cull = 0;
            dnocull += cv_run(CV_RULE_SET, &cut, &pieces);
            cv_cull = 1;
            cv_build(lx, ly, lh, 1);
            ddbl += cv_run(CV_RULE_SET, &cs, &ps);
            cut_dbl += cs;
            dnocount += cv_run(CV_RULE_NOCOUNT, &cut, &pieces);
         }
   printf("    %ld lights over a mesh covering %ld pixels; triangles cut: %ld of the mesh's, "
          "%ld of the doubled mesh's\n", lights, covered, cut_set, cut_dbl);
   printf("    pixels covered differently: shared edges %ld, two sets %ld, culling off %ld, "
          "doubled triangles %ld; lsplit1's every edge %ld, facing ignored %ld, "
          "filings not counted %ld\n", dset, dtwo, dnocull, ddbl, dall, dblind, dnocount);
   CHECK_EQ_I(twice, 0);              /* the mesh itself covers each pixel once */
   CHECK(covered > 150000, "the mesh covers too little of the screen");
   CHECK(cut_set >= 1000, "too few triangles cut for this to test anything");
   CHECK(cut_dbl >= 500, "too few triangles of the doubled mesh cut for this to test anything");
   CHECK_EQ_I(dset, 0);
   CHECK_EQ_I(dtwo, 0);
   CHECK_EQ_I(dnocull, 0);
   CHECK_EQ_I(ddbl, 0);
   CHECK(dall > 0, "cutting outline edges too covers every pixel as the mesh did - the test cannot tell");
   CHECK(dblind > 0, "ignoring the facing covers every pixel as the mesh did - the test cannot tell");
   CHECK(dnocount > 0, "ignoring doubled edges covers every pixel as the mesh did - the test cannot tell");
}


/* ---- revision 3: the candidate filter ---- */
static unsigned int lsp_rng = 12345u;

static double
lsp_rand(void)
{
   lsp_rng = lsp_rng * 1103515245u + 12345u;
   return (double) ((lsp_rng >> 8) & 0xffffffu) / 16777216.0;
}

/* a node with light vector l (no position needed by the filter or the term) */
static void
lsp_lnode(fxls_vtx *v, fxls_node *n, const double l[3], float oow)
{
   memset(v, 0, sizeof *v);
   v->f[FXLS_OOW] = oow;
   n->l[0] = (float) l[0];
   n->l[1] = (float) l[1];
   n->l[2] = (float) l[2];
   v->b[FXLS_PARGB * 4 + 3] = fxls_pack(fxd3p_norm_term(n->l[0], n->l[1], n->l[2]));
   n->v = v;
   n->term = (float) v->b[FXLS_PARGB * 4 + 3] * (1.0f / 255.0f);
}

/* two light vectors theta apart: a on the meridian at elevation e, b further up
 * it (the term's slope there is cos e - the bound is tight near e = 0), each
 * turned by phi about z, scaled by ma and mb */
static void
lsp_lpair(double e, double theta, double phi, double ma, double mb, double la[3], double lb[3])
{
   la[0] = ma * cos(e) * cos(phi);
   la[1] = ma * cos(e) * sin(phi);
   la[2] = ma * sin(e);
   lb[0] = mb * cos(e + theta) * cos(phi);
   lb[1] = mb * cos(e + theta) * sin(phi);
   lb[2] = mb * sin(e + theta);
}

TEST(the_candidate_filter_never_refuses_an_edge_the_full_test_cuts)
{
   /* fxls_edge_cand is a bound: an edge it refuses cannot pass fxls_edge_off,
    * whatever the two ends' weights - the bound is tightest where the term
    * runs linearly along the edge (elevation near 0) and the midpoint sits at
    * one end (one end's weight far above the other's). Swept over angles
    * around the bound's (0.09604 rad), up to opposite vectors (a dot product
    * that is negative but squares large), elevations, weights and lengths. */
   long trials = 0, off = 0, refused = 0, asym = 0, missed = 0, off_near = 0;
   long small = 0, small_refused = 0, big = 0, big_asked = 0;
   double worst_refused = 0.0;
   int i;

   for (i = 0; i < 400000; i++) {
      const double theta = i < 200000 ? 0.0900 + 0.0120 * lsp_rand()
                         : i < 300000 ? 3.14159265 * lsp_rand() : 3.14159265 - 0.12 * lsp_rand();
      const double e = (i & 1) ? -0.3 + 0.6 * lsp_rand() : -1.4 + 2.9 * lsp_rand();
      const double ma = pow(10.0, -2.0 + 6.0 * lsp_rand()), mb = ma * pow(10.0, -3.0 + 6.0 * lsp_rand());
      const float wa = (float) pow(10.0, -2.0 + 4.0 * lsp_rand()), wb = (float) pow(10.0, -2.0 + 4.0 * lsp_rand());
      double la[3], lb[3];
      fxls_vtx va, vb;
      fxls_node a, b;
      float tm;
      int cut, ask;

      lsp_lpair(e, theta, 6.283 * lsp_rand(), ma, mb, la, lb);
      lsp_lnode(&va, &a, la, wa);
      lsp_lnode(&vb, &b, lb, wb);
      tm = fxls_edge_tm(&a, &b);
      cut = fxls_edge_off(&a, &b, tm);
      ask = fxls_edge_cand(&a, &b);
      trials++;
      if (ask != fxls_edge_cand(&b, &a))
         asym++;
      if (tm != fxls_edge_tm(&b, &a))
         asym++;
      if (cut) {
         off++;
         if (theta < 0.1000)
            off_near++;
         if (!ask)
            missed++;
      }
      if (!ask) {
         refused++;
         if (theta > worst_refused)
            worst_refused = theta;
      }
      if (theta < 0.0955 && cos(e) > 0.0) {
         small++;
         if (!ask)
            small_refused++;
      }
      if (theta > 0.0962) {
         big++;
         if (ask)
            big_asked++;
      }
   }
   printf("    %ld edges: %ld off (%ld of them under 0.1000 rad), %ld refused by the filter "
          "(widest %.5f rad); %ld under 0.0955 rad, %ld refused; %ld over 0.0962, %ld asked\n",
          trials, off, off_near, refused, worst_refused, small, small_refused, big, big_asked);
   CHECK_EQ_I(missed, 0);             /* never refuses an edge that is cut */
   CHECK_EQ_I(asym, 0);               /* the same answer, the same term, whichever end first */
   CHECK(off_near > 100, "too few edges near the bound are cut for this to test it");
   CHECK_EQ_I(big_asked, big);         /* past the bound's angle every edge is asked */
   CHECK(small_refused * 10 >= small * 9, "the filter refuses too few edges inside its angle");
   {
      /* What only the guards can answer. A light vector 1e-7 long has term 0
       * (fxls_term's own FXLS_L2_MIN) whatever its direction, so beside one
       * pointing the same way - an angle of 0 - the edge is cut (rise 0.098);
       * and products that overflow to infinity (one vector 1e15 long) would
       * make two vectors 45 degrees apart look parallel. Both are asked. */
      double z[3] = { 0.0, 0.0, 0.0 }, t[3] = { 1e-7, 0.0, 2e-8 }, l[3] = { 1.0, 0.0, 0.2 };
      double h[3] = { 1e15, 0.0, 0.0 }, g[3] = { 1e5, 0.0, 1e5 };
      fxls_vtx v0, v1;
      fxls_node n0, n1;
      lsp_lnode(&v1, &n1, l, 1.0f);
      lsp_lnode(&v0, &n0, z, 1.0f);
      CHECK(fxls_edge_cand(&n0, &n1) && fxls_edge_cand(&n1, &n0), "a light vector of no length is refused");
      lsp_lnode(&v0, &n0, t, 1.0f);
      CHECK(fxls_edge_off(&n0, &n1, fxls_edge_tm(&n0, &n1)), "the tiny vector's edge is not cut - the case tests nothing");
      CHECK(fxls_edge_cand(&n0, &n1) && fxls_edge_cand(&n1, &n0), "a light vector 1e-7 long is refused");
      lsp_lnode(&v0, &n0, h, 1.0f);
      lsp_lnode(&v1, &n1, g, 1.0f);
      CHECK(fxls_edge_off(&n0, &n1, fxls_edge_tm(&n0, &n1)), "the long vector's edge is not cut - the case tests nothing");
      CHECK(fxls_edge_cand(&n0, &n1) && fxls_edge_cand(&n1, &n0), "a light vector 1e15 long is refused");
      lsp_lnode(&v0, &n0, l, 1.0f);
      lsp_lnode(&v1, &n1, l, 1.0f);
      CHECK(!fxls_edge_cand(&n0, &n1), "two equal light vectors are asked about");
   }
}

/* revision 2's filing and start levels, kept here as the reference revision 3
 * must match: every long edge filed and asked about, each triangle computing
 * its shared edges' midpoint terms itself (fxls_split) */
static void
r2_set_file(fxls_set *s, unsigned int ia, unsigned int ib, unsigned int ic,
            const fxls_node *a, const fxls_node *b, const fxls_node *c, int facing)
{
   int times;

   if (facing < 0)
      return;
   times = fxls_thick(a->v, b->v, c->v) ? 1 : 2;
   if (fxls_edge_long(a, b, 0))
      fxls_set_add(s, fxls_edge_key(ia, ib, facing), times);
   if (fxls_edge_long(b, c, 0))
      fxls_set_add(s, fxls_edge_key(ib, ic, facing), times);
   if (fxls_edge_long(c, a, 0))
      fxls_set_add(s, fxls_edge_key(ic, ia, facing), times);
}

static void
r2_start_levels(const fxls_set *s, unsigned int ia, unsigned int ib, unsigned int ic,
                const fxls_node *a, const fxls_node *b, const fxls_node *c, int facing, int lev[3])
{
   lev[0] = fxls_edge_long(a, b, 0) ? fxls_start_level(s, ia, ib, facing) : FXLS_DEPTH;
   lev[1] = fxls_edge_long(b, c, 0) ? fxls_start_level(s, ib, ic, facing) : FXLS_DEPTH;
   lev[2] = fxls_edge_long(c, a, 0) ? fxls_start_level(s, ic, ia, facing) : FXLS_DEPTH;
}

#define EQ_GRID 20
#define EQ_V ((EQ_GRID + 1) * (EQ_GRID + 1) + 8)
#define EQ_T (2 * EQ_GRID * EQ_GRID + 64)
static fxls_vtx eq_v[EQ_V];
static fxls_node eq_n[EQ_V];
static unsigned int eq_tri[EQ_T][3];
static fxls_vtx eq_pool2[EQ_T * FXLS_TRI_MIDS], eq_pool3[EQ_T * FXLS_TRI_MIDS];
static fxls_vtx eq_pool4[EQ_T * FXLS_TRI_MIDS];
static void *eq_out2[EQ_T * FXLS_TRI_PTRS], *eq_out3[EQ_T * FXLS_TRI_PTRS];
static void *eq_out4[EQ_T * FXLS_TRI_PTRS];
static fxls_set eq_set2, eq_set3, eq_set4;
static int eq_cands[EQ_T], eq_face[EQ_T];

TEST(revision_3_cuts_exactly_what_revision_2_cut)
{
   /* Random warped grids - cells 5 to 120 px, light vectors turned per vertex
    * as a curved surface's tangent frame turns them, perspective - with
    * folds, doubled faces, thin and empty triangles, under lights near and
    * far: revision 3 (the driver's gather and decide) cuts every triangle
    * revision 2 cut, into the same pieces bit for bit, and no other. And
    * revision 4 - the same gather into a set that begins at the smallest range
    * and grows as the driver grows it (fxls_set_room) - cuts exactly what
    * revision 3 cut: the range changes where an edge sits, never the answer. */
   long meshes = 0, tris = 0, cut2 = 0, quick = 0, filed3 = 0, filed2 = 0, mism = 0;
   long filed4 = 0, mism4 = 0, grows4 = 0, over4 = 0;
   int m;

   for (m = 0; m < 600; m++) {
      const int n = 2 + (int) (lsp_rand() * (EQ_GRID - 1));
      const double cell = 5.0 + 115.0 * lsp_rand() * lsp_rand();
      const double lx = -100.0 + 900.0 * lsp_rand(), ly = -100.0 + 700.0 * lsp_rand();
      const double lh = 2.0 + 400.0 * lsp_rand() * lsp_rand();
      const double twist = 0.6 * lsp_rand(), persp = 0.004 * lsp_rand();
      int i, j, k = 0, nt = 0, t;
      fxls_sink s2, s3;

      for (j = 0; j <= n; j++)
         for (i = 0; i <= n; i++, k++) {
            const double x = 10.0 + i * cell + 0.3 * cell * sin(1.7 * j + 0.9 * i + m);
            const double y = 10.0 + j * cell + 0.3 * cell * cos(1.1 * i - 0.6 * j + m);
            const double ang = twist * sin(0.013 * x + 0.021 * y + m);
            double l[3], c = cos(ang), sn = sin(ang);
            l[0] = lx - x;
            l[1] = (ly - y) * c - lh * sn;
            l[2] = (ly - y) * sn + lh * c;
            lsp_lnode(&eq_v[k], &eq_n[k], l, (float) (1.0 / (1.0 + persp * y)));
            eq_v[k].f[FXLS_X] = (float) x;
            eq_v[k].f[FXLS_Y] = (float) y;
            eq_v[k].f[2] = 0.5f;
         }
      for (j = 0; j < n; j++)
         for (i = 0; i < n; i++) {
            const unsigned int v00 = (unsigned int) (j * (n + 1) + i), v10 = v00 + 1;
            const unsigned int v01 = v00 + (unsigned int) n + 1, v11 = v01 + 1;
            if ((i + j + m) % 3) {
               eq_tri[nt][0] = v00; eq_tri[nt][1] = v10; eq_tri[nt][2] = v11; nt++;
               eq_tri[nt][0] = v00; eq_tri[nt][1] = v11; eq_tri[nt][2] = v01; nt++;
            }
            else {
               eq_tri[nt][0] = v00; eq_tri[nt][1] = v10; eq_tri[nt][2] = v01; nt++;
               eq_tri[nt][0] = v10; eq_tri[nt][1] = v11; eq_tri[nt][2] = v01; nt++;
            }
         }
      /* a fold, a doubled face, an empty triangle, a thin one along an edge */
      for (i = 0; i < 8 && nt + 4 <= EQ_T; i++) {
         const int q = (int) (lsp_rand() * (nt - 1));
         switch (i & 3) {
         case 0:
            eq_tri[nt][0] = eq_tri[q][1]; eq_tri[nt][1] = eq_tri[q][0]; eq_tri[nt][2] = eq_tri[q][2];
            break;
         case 1:
            eq_tri[nt][0] = eq_tri[q][0]; eq_tri[nt][1] = eq_tri[q][1]; eq_tri[nt][2] = eq_tri[q][2];
            break;
         case 2:
            eq_tri[nt][0] = eq_tri[q][0]; eq_tri[nt][1] = eq_tri[q][0]; eq_tri[nt][2] = eq_tri[q][1];
            break;
         default:
            eq_v[k] = eq_v[eq_tri[q][0]];
            eq_n[k] = eq_n[eq_tri[q][0]];
            eq_n[k].v = &eq_v[k];
            eq_v[k].f[FXLS_X] = 0.5f * (eq_v[eq_tri[q][0]].f[FXLS_X] + eq_v[eq_tri[q][1]].f[FXLS_X]) + 0.7f;
            eq_v[k].f[FXLS_Y] = 0.5f * (eq_v[eq_tri[q][0]].f[FXLS_Y] + eq_v[eq_tri[q][1]].f[FXLS_Y]) - 0.4f;
            eq_tri[nt][0] = eq_tri[q][1]; eq_tri[nt][1] = eq_tri[q][0]; eq_tri[nt][2] = (unsigned int) k;
            k++;
            break;
         }
         nt++;
      }
      meshes++;
      /* revision 2 */
      fxls_set_begin(&eq_set2, FXLS_SET_BITS);
      for (t = 0; t < nt; t++) {
         const unsigned int *e = eq_tri[t];
         r2_set_file(&eq_set2, e[0], e[1], e[2], &eq_n[e[0]], &eq_n[e[1]], &eq_n[e[2]],
                     fxls_facing(eq_n[e[0]].v, eq_n[e[1]].v, eq_n[e[2]].v));
      }
      /* revision 3: the driver's gather */
      fxls_set_begin(&eq_set3, FXLS_SET_BITS);
      for (t = 0; t < nt; t++) {
         const unsigned int *e = eq_tri[t];
         eq_cands[t] = lsp_gather_sort(&eq_n[e[0]], &eq_n[e[1]], &eq_n[e[2]], &eq_face[t]);
         if (eq_cands[t] < 0) {
            quick++;
            continue;
         }
         fxls_set_file_cands(&eq_set3, e[0], e[1], e[2], &eq_n[e[0]], &eq_n[e[1]], &eq_n[e[2]],
                             eq_face[t], eq_cands[t]);
      }
      /* revision 4: the same gather, the set begun at the smallest range */
      {
         unsigned int pend4 = 0;
         int over = 0;
         fxls_set_begin(&eq_set4, FXLS_SET_BITS_MIN);
         for (t = 0; t < nt && !over; t++) {
            const unsigned int *e = eq_tri[t];
            int g;
            if (eq_cands[t] < 0)
               continue;
            g = fxls_set_room(&eq_set4, pend4, 1);
            if (g < 0) {
               over = 1;      /* the driver draws the set here: no longer one set */
               break;
            }
            grows4 += g;
            fxls_set_file_cands(&eq_set4, e[0], e[1], e[2], &eq_n[e[0]], &eq_n[e[1]],
                                &eq_n[e[2]], eq_face[t], eq_cands[t]);
            pend4++;
            CHECK(pend4 <= fxls_set_cap(&eq_set4), "a set holds more than its range");
         }
         over4 += over;
         if (!over) {
            fxls_sink s4;
            for (i = 0; i < (int) FXLS_SET_SIZE; i++) {
               CHECK(eq_set4.slot[i].gen != eq_set4.cur || i < (1 << eq_set4.bits),
                     "an edge filed outside the set's range");
               filed4 += eq_set4.slot[i].gen == eq_set4.cur;
            }
            /* the decide below fills eq_set3's midpoint-term cache; decide
             * revision 4 first, on its own sink */
            s4.pool = eq_pool4; s4.pool_n = 0; s4.out = eq_out4; s4.out_n = 0;
            {
               fxls_sink s3b;
               static fxls_set copy3;
               copy3 = eq_set3;
               s3b.pool = eq_pool3; s3b.pool_n = 0; s3b.out = eq_out3; s3b.out_n = 0;
               for (t = 0; t < nt; t++) {
                  const unsigned int *e = eq_tri[t];
                  const fxls_node *a = &eq_n[e[0]], *b = &eq_n[e[1]], *c = &eq_n[e[2]];
                  const unsigned int f3 = s3b.out_n, f4 = s4.out_n;
                  int made3, made4;
                  unsigned int q;
                  if (eq_cands[t] < 0)
                     continue;
                  made3 = lsp_decide(&copy3, e, a, b, c, eq_face[t], eq_cands[t], &s3b);
                  made4 = lsp_decide(&eq_set4, e, a, b, c, eq_face[t], eq_cands[t], &s4);
                  if (made3 != made4 || s3b.out_n - f3 != s4.out_n - f4) {
                     mism4++;
                     continue;
                  }
                  for (q = 0; q < s3b.out_n - f3; q++)
                     if (memcmp(eq_out3[f3 + q], eq_out4[f4 + q], sizeof(fxls_vtx)) != 0) {
                        mism4++;
                        break;
                     }
               }
            }
         }
      }
      for (i = 0; i < (int) FXLS_SET_SIZE; i++) {
         filed2 += eq_set2.slot[i].gen == eq_set2.cur;
         filed3 += eq_set3.slot[i].gen == eq_set3.cur;
      }
      s2.pool = eq_pool2; s2.pool_n = 0; s2.out = eq_out2; s2.out_n = 0;
      s3.pool = eq_pool3; s3.pool_n = 0; s3.out = eq_out3; s3.out_n = 0;
      for (t = 0; t < nt; t++) {
         const unsigned int *e = eq_tri[t];
         const fxls_node *a = &eq_n[e[0]], *b = &eq_n[e[1]], *c = &eq_n[e[2]];
         const unsigned int f2 = s2.out_n, f3 = s3.out_n;
         int lev[3], made2, made3;
         unsigned int q;

         r2_start_levels(&eq_set2, e[0], e[1], e[2], a, b, c, fxls_facing(a->v, b->v, c->v), lev);
         made2 = fxls_split(a, b, c, lev, 1, &s2);
         made3 = eq_cands[t] < 0 ? 0 : lsp_decide(&eq_set3, e, a, b, c, eq_face[t], eq_cands[t], &s3);
         tris++;
         if (made2)
            cut2++;
         if (made2 != made3 || s2.out_n - f2 != s3.out_n - f3) {
            mism++;
            continue;
         }
         for (q = 0; q < s2.out_n - f2; q++)
            if (memcmp(eq_out2[f2 + q], eq_out3[f3 + q], sizeof(fxls_vtx)) != 0) {
               mism++;
               break;
            }
      }
   }
   printf("    %ld meshes, %ld triangles: revision 2 cut %ld; revision 3 sent %ld (%.1f %%) straight "
          "to the own batch and filed %ld edges where revision 2 filed %ld; triangles cut "
          "differently: %ld\n", meshes, tris, cut2, quick, 100.0 * quick / (tris ? tris : 1),
          filed3, filed2, mism);
   CHECK_EQ_I(mism, 0);
   CHECK(cut2 > 2000, "too few triangles cut for this to test anything");
   CHECK(quick > tris / 4, "too few triangles go straight to the own batch for this to test the sort");
   CHECK(filed3 < filed2, "revision 3 files as many edges as revision 2");
   printf("    revision 4: %ld mesh(es) compared, %ld held more than one set (skipped), %ld "
          "growth(s), %ld edges filed; triangles cut differently from revision 3: %ld\n",
          meshes - over4, over4, grows4, filed4, mism4);
   CHECK_EQ_I(mism4, 0);
   CHECK(meshes - over4 > meshes * 9 / 10, "too few meshes compared for revision 4");
   CHECK(grows4 > meshes, "revision 4's sets hardly grew: the test does not reach the grow");
}

/* revision 4 (fxlsplit.h fxls_set_bits_for / fxls_set_grow / fxls_set_room):
 * a set probes the first 1 << bits slots, sized to the draw, and grows with
 * every edge kept. On .124 the 64 KB range's random probes were 1,235 of the
 * light split's 7,014 profile samples (2026-12-19). */
static unsigned int
rs_highest_live(const fxls_set *set)
{
   unsigned int i, hi = 0;
   for (i = 0; i < FXLS_SET_SIZE; i++)
      if (set->slot[i].gen == set->cur)
         hi = i;
   return hi;
}

TEST(the_edge_set_s_range_is_sized_to_the_draw_and_a_grow_keeps_every_edge)
{
   static fxls_set set;
   unsigned int k, keys[24];
   int i;

   CHECK_EQ_U(fxls_set_bits_for(0), (unsigned) FXLS_SET_BITS_MIN);
   CHECK_EQ_U(fxls_set_bits_for(8), 6u);         /* 64 slots: 8 triangles x 3 edges = 3/8 */
   CHECK_EQ_U(fxls_set_bits_for(9), 7u);
   CHECK_EQ_U(fxls_set_bits_for(36), 9u);        /* DOOM 3's average draw: 8 KB, not 64 */
   CHECK_EQ_U(fxls_set_bits_for(512), (unsigned) FXLS_SET_BITS);
   CHECK_EQ_U(fxls_set_bits_for(100000), (unsigned) FXLS_SET_BITS);
   fxls_set_begin(&set, 2);
   CHECK_EQ_U(set.bits, (unsigned) FXLS_SET_BITS_MIN);
   CHECK_EQ_U(fxls_set_cap(&set), 8u);
   fxls_set_begin(&set, 40);
   CHECK_EQ_U(set.bits, (unsigned) FXLS_SET_BITS);
   CHECK_EQ_U(fxls_set_cap(&set), FXLS_SET_TRIS);

   /* 24 edges (8 triangles' worth): at the smallest range every one sits in
    * the first 64 slots; at revision 3's full range they spread over 4096 */
   for (k = 0; k < 24; k++)
      keys[k] = fxls_edge_key(3 * k + 1, 3 * k + 2 + (k & 1) * 900, (int) (k & 1));
   fxls_set_begin(&set, FXLS_SET_BITS);
   for (k = 0; k < 24; k++)
      fxls_set_add(&set, keys[k], 1);
   CHECK(rs_highest_live(&set) >= 64u, "revision 3's range kept 24 random edges in 64 slots");
   fxls_set_begin(&set, FXLS_SET_BITS_MIN);
   for (k = 0; k < 24; k++)
      fxls_set_add(&set, keys[k], k == 5 ? 2 : 1);
   CHECK(rs_highest_live(&set) < 64u, "an edge filed outside the smallest range");
   i = fxls_set_find(&set, keys[9]);
   CHECK(i >= 0, "a filed edge is not found");
   set.slot[i].tm = 0.625f;
   set.slot[i].many |= FXLS_HAVE;

   /* room for the 9th triangle: one grow, everything kept - count, "more",
    * the held midpoint term */
   CHECK_EQ_I(fxls_set_room(&set, 8, 1), 1);
   CHECK_EQ_U(set.bits, 7u);
   CHECK(rs_highest_live(&set) < 128u, "a grown set filed outside its range");
   for (k = 0; k < 24; k++)
      CHECK_EQ_I(fxls_set_count(&set, keys[k]), k == 5 ? 2 : 1);
   i = fxls_set_find(&set, keys[9]);
   CHECK(i >= 0 && (set.slot[i].many & FXLS_HAVE) && set.slot[i].tm == 0.625f,
         "a grow lost an edge's midpoint term");
   CHECK_EQ_I(fxls_set_count(&set, fxls_edge_key(1, 2, 1)), 0);
   /* no room needed: no grow; three steps at once for a 60-triangle fan */
   CHECK_EQ_I(fxls_set_room(&set, 8, 1), 0);
   CHECK_EQ_I(fxls_set_room(&set, 8, 60), 3);
   CHECK_EQ_U(set.bits, 10u);
   for (k = 0; k < 24; k++)
      CHECK_EQ_I(fxls_set_count(&set, keys[k]), k == 5 ? 2 : 1);
   /* the largest range has no more room: -1, and the set stays as it is -
    * the caller draws it first, as revision 3 did at FXLS_SET_TRIS */
   fxls_set_begin(&set, FXLS_SET_BITS);
   fxls_set_add(&set, keys[0], 1);
   CHECK_EQ_I(fxls_set_room(&set, FXLS_SET_TRIS - 1, 1), 0);
   CHECK_EQ_I(fxls_set_room(&set, FXLS_SET_TRIS, 1), -1);
   CHECK_EQ_I(fxls_set_grow(&set), 0);
   CHECK_EQ_I(fxls_set_count(&set, keys[0]), 1);

   /* a grow across a generation wrap clears the old slots and keeps the set */
   set.cur = 0xfffffffeu;
   fxls_set_begin(&set, FXLS_SET_BITS_MIN);          /* cur 0xffffffff */
   for (k = 0; k < 24; k++)
      fxls_set_add(&set, keys[k], 1);
   for (k = 64; k < FXLS_SET_SIZE; k++)
      set.slot[k].gen = 0xffffffffu;                 /* stale slots claiming the generation */
   CHECK_EQ_I(fxls_set_grow(&set), 1);
   CHECK_EQ_U(set.cur, 1u);
   CHECK(rs_highest_live(&set) < 128u, "a stale slot survived the wrap");
   for (k = 0; k < 24; k++)
      CHECK_EQ_I(fxls_set_count(&set, keys[k]), 1);
}

TEST(a_shared_edge_s_midpoint_term_is_computed_once)
{
   static fxls_set set;
   fxls_vtx v[4];
   fxls_node n[4];
   const fxls_node *t1[3], *t2[3];
   const unsigned int e1[3] = { 0, 1, 2 }, e2[3] = { 0, 2, 3 };
   int lev[3], own, across;
   float tm[3];

   lsp_light[0] = 50.0; lsp_light[1] = 50.0; lsp_light[2] = 20.0;
   lsp_vertex(&v[0], &n[0], 0.0, 0.0, 1.0f);
   lsp_vertex(&v[1], &n[1], 100.0, 0.0, 0.7f);
   lsp_vertex(&v[2], &n[2], 100.0, 100.0, 0.4f);
   lsp_vertex(&v[3], &n[3], 0.0, 100.0, 0.9f);
   t1[0] = &n[0]; t1[1] = &n[1]; t1[2] = &n[2];
   t2[0] = &n[0]; t2[1] = &n[2]; t2[2] = &n[3];
   fxls_set_begin(&set, FXLS_SET_BITS);
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   fxls_set_file(&set, 0, 2, 3, &n[0], &n[2], &n[3], 1);
   CHECK_EQ_I(fxls_cands(&n[0], &n[1], &n[2]), 7);
   /* the first triangle computes the diagonal's term and keeps it ... */
   tm[0] = tm[1] = tm[2] = -1.0f;
   fxls_start_levels_tm(&set, e1, t1, 1, 7, lev, tm);
   CHECK_EQ_I(lev[2], 0);
   CHECK_EQ_I(lev[0], FXLS_DEPTH);
   CHECK(tm[2] == fxls_edge_tm(&n[2], &n[0]), "the kept term is not the edge's");
   own = fxls_set_find(&set, fxls_edge_key(2, 0, 1));
   across = fxls_set_find(&set, fxls_edge_key(0, 2, 1));
   CHECK(own >= 0 && across >= 0, "the diagonal was not filed both ways round");
   CHECK((set.slot[own].many & FXLS_HAVE) && !(set.slot[across].many & FXLS_HAVE),
         "the term went into the wrong slot");
   CHECK(tm[0] == -1.0f && tm[1] == -1.0f, "a term was made for an outline edge");
   /* ... and the second takes it, the same bits it would have made */
   tm[0] = tm[1] = tm[2] = -1.0f;
   set.slot[own].tm = 0.123f;          /* where it reads it from */
   fxls_start_levels_tm(&set, e2, t2, 1, 7, lev, tm);
   CHECK_EQ_I(lev[0], 0);
   CHECK(tm[0] == 0.123f, "the second triangle did not take the kept term");
   CHECK(!(set.slot[across].many & FXLS_HAVE), "the second triangle wrote a term as well");
   CHECK(fxls_edge_tm(&n[0], &n[2]) == fxls_edge_tm(&n[2], &n[0]), "the midpoint term depends on the order");
   /* a doubled edge keeps no term: neither triangle cuts it */
   fxls_set_begin(&set, FXLS_SET_BITS);
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   fxls_set_file(&set, 0, 1, 2, &n[0], &n[1], &n[2], 1);
   fxls_set_file(&set, 0, 2, 3, &n[0], &n[2], &n[3], 1);
   fxls_start_levels_tm(&set, e1, t1, 1, 7, lev, tm);
   CHECK_EQ_I(lev[2], FXLS_DEPTH);
   CHECK(!(set.slot[fxls_set_find(&set, fxls_edge_key(2, 0, 1))].many & FXLS_HAVE), "a doubled edge kept a term");
   /* a triangle of no area asks nothing */
   fxls_start_levels_tm(&set, e1, t1, -1, 7, lev, tm);
   CHECK(lev[0] == FXLS_DEPTH && lev[1] == FXLS_DEPTH && lev[2] == FXLS_DEPTH, "facing -1 was asked");
}

MUNIT_MAIN("ICD RETROGL_LIGHTSPLIT: the vertex-mode light term cut per edge (fxlsplit.h)", {
   RUN(the_term_is_the_one_the_icd_puts_at_every_vertex);
   RUN(the_edge_cut_closes_the_gap_over_the_centre);
   RUN(the_edge_cut_is_closer_at_every_light_tested);
   RUN(a_far_light_is_not_cut);
   RUN(the_two_triangles_cut_their_shared_edge_alike);
   RUN(every_piece_keeps_the_winding_and_the_pieces_cover_the_triangle);
   RUN(the_pattern_table_tiles_every_mask);
   RUN(the_midpoint_is_symmetric_and_perspective_correct);
   RUN(which_draws_may_be_cut);
   RUN(the_edge_set_shares_an_edge_only_with_a_neighbour_facing_the_same_way);
   RUN(a_cut_mesh_covers_every_pixel_as_often_as_the_mesh);
   RUN(the_candidate_filter_never_refuses_an_edge_the_full_test_cuts);
   RUN(revision_3_cuts_exactly_what_revision_2_cut);
   RUN(the_edge_set_s_range_is_sized_to_the_draw_and_a_grow_keeps_every_edge);
   RUN(a_shared_edge_s_midpoint_term_is_computed_once);
})
