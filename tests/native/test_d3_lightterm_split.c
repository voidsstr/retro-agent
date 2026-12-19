/* test_d3_lightterm_split.c
 *
 * ICD queue item B1, step 1 (2026-12-19, clean-room lane): a HOST check that
 * runs before any driver change. In the 0.1.96-0.1.98 reference frames, DOOM 3
 * on the V5 reads 0.73 / 0.93 / 0.85 of the full-OpenGL picture inside the lit
 * area (vcr-kmd/evidence/perf_1217/d3ref). Can the vertex mode's light term
 * account for that?
 *
 * The V5 path as the ICD runs it (fork retro3dfx-gl master 7018a68, ICD 0.1.99,
 * RETROGL_DOT3=vertex, the default). fxsetup.c fxd3PaletteForDraw puts each
 * vertex's term in the iterated alpha: fxdoom3.h fxd3_vertex_alpha, the flat
 * normal's DOT3 with the normalisation-cube texel of that vertex's light
 * vector. Glide then interpolates the alpha linearly across the triangle. The
 * reference (DOOM 3's interaction program on a full OpenGL) normalises the
 * interpolated light vector at every pixel.
 *
 * The model:
 * - a 256x256 quad, two triangles;
 * - the tangent frame is the quad's own (flat normal +Z);
 * - a point light at height h over a point of the quad;
 * - the light vector at a point is light - point, affine across the quad, as
 *   DOOM 3's vertex program makes it;
 * - the cube texel is the exact direction, a byte per component (128 + 127 v,
 *   the convention fxd3_dot8's 2x - 255 decode expects). The cube's own face
 *   resolution and filtering are NOT modelled;
 * - lit area = pixels whose reference term is at least 0.1.
 *
 * What is asserted:
 * - The vertex term comes out DARKER than the reference, by far more than the
 *   2 % at which the queue item says to stop. With the light half a quad above
 *   the centre: 0.727 of the reference over the lit area, 0.576 at the worst
 *   pixel.
 * - At the quad's centre the vertex term is the corners' value and the
 *   reference is exactly 1.0.
 * - A split model closes most of the gap: 1 -> 4 at the edge midpoints, where
 *   the corner terms differ by more than 0.25 or the centroid's term exceeds
 *   their mean by more than 0.05. At most two levels; triangles under 64 px^2
 *   are left whole. A new vertex's light vector is the mean of its edge's two
 *   UNNORMALISED vectors, which is exact for an affine light vector. Its term
 *   is then looked up like any other vertex. For the same light this gives
 *   0.980 and 0.944.
 * - The model predicts BOTH signs: with the light near a vertex the vertex
 *   term is brighter (1.05 over the lit area, 1.40 at the brightest pixel).
 *   DOOM 3's frames read darker only, so their lights mostly sit over
 *   triangle interiors. The split brings both cases closer.
 * - A far light (three quads up) is within 4 % either way and is not split.
 *
 * This is the hypothesis check only. The driver change, its switch and the
 * .124 gate are later steps. When the split lands in the ICD, its decision
 * belongs in a header this test includes as the true source.
 *
 * TRUE SOURCE for fxd3_vertex_alpha / fxd3_dot8 when this checkout's fork clone
 * carries fxdoom3.h, else the pinned copy fxdoom3_pin.h.
 */
#include "munit.h"
#include <math.h>
#include <string.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    define LS_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxdoom3.h"
#  endif
#endif
#ifndef FXDOOM3_H
#  include "fxdoom3_pin.h"
#  define LS_FROM "pinned copy: tests/native/fxdoom3_pin.h"
#endif

#define QW 256.0               /* quad edge, window pixels */
#define LIT 0.1                /* lit area: reference term at least this */

typedef struct { double x, y; } pt2;

static double ls_light[3];     /* the light, window units; z = height */

static void ls_lvec(pt2 p, double l[3])
{
   l[0] = ls_light[0] - p.x;
   l[1] = ls_light[1] - p.y;
   l[2] = ls_light[2];
}

static unsigned int ls_byte(double v)
{
   double b = 128.0 + 127.0 * v;
   if (b < 0.0) b = 0.0;
   if (b > 255.0) b = 255.0;
   return (unsigned int) b;
}

/* the V5's per-vertex term: the cube texel of normalise(l), through the ICD */
static double ls_vterm(const double l[3])
{
   double n = sqrt(l[0] * l[0] + l[1] * l[1] + l[2] * l[2]);
   return (double) fxd3_vertex_alpha(ls_byte(l[0] / n), ls_byte(l[1] / n),
                                     ls_byte(l[2] / n));
}

/* the reference: flat normal . normalise(l) at the pixel, clamped */
static double ls_ref(const double l[3])
{
   double n = sqrt(l[0] * l[0] + l[1] * l[1] + l[2] * l[2]);
   double t = l[2] / n;
   return t < 0.0 ? 0.0 : t;
}

typedef struct {
   pt2 p[3];
   double l[3][3];             /* light vector at each corner, unnormalised */
} ls_tri;

typedef struct {
   double worst;               /* smallest vertex/reference ratio in the lit area */
   double brightest;           /* largest */
   double mean;                /* sum(vertex) / sum(reference) over the lit area */
   long split, pieces;
} ls_result;

typedef struct {
   int depth;                  /* levels of 1 -> 4 split allowed; 0 = today's V5 */
   double corner_spread;       /* split when max - min corner term exceeds this */
   double centre_rise;         /* ... or centroid term - mean corner term exceeds this */
   double min_area;            /* px^2; smaller triangles stay whole */
} ls_rule;

static double ls_sum_v, ls_sum_r;

static void ls_raster(const ls_tri *t, ls_result *r)
{
   double tv[3], den, minx, maxx, miny, maxy;
   int k, x, y;
   for (k = 0; k < 3; k++)
      tv[k] = ls_vterm(t->l[k]);
   den = (t->p[1].y - t->p[2].y) * (t->p[0].x - t->p[2].x)
       + (t->p[2].x - t->p[1].x) * (t->p[0].y - t->p[2].y);
   minx = fmin(t->p[0].x, fmin(t->p[1].x, t->p[2].x));
   maxx = fmax(t->p[0].x, fmax(t->p[1].x, t->p[2].x));
   miny = fmin(t->p[0].y, fmin(t->p[1].y, t->p[2].y));
   maxy = fmax(t->p[0].y, fmax(t->p[1].y, t->p[2].y));
   for (y = (int) floor(miny); y < (int) ceil(maxy); y++) {
      for (x = (int) floor(minx); x < (int) ceil(maxx); x++) {
         /* pixel centres; a centre exactly on a shared edge counts in both
          * triangles, which weighs both answers the same and changes no
          * conclusion here */
         pt2 c = { x + 0.5, y + 0.5 };
         double a = ((t->p[1].y - t->p[2].y) * (c.x - t->p[2].x)
                   + (t->p[2].x - t->p[1].x) * (c.y - t->p[2].y)) / den;
         double b = ((t->p[2].y - t->p[0].y) * (c.x - t->p[2].x)
                   + (t->p[0].x - t->p[2].x) * (c.y - t->p[2].y)) / den;
         double g = 1.0 - a - b, v, rf, l[3];
         if (a < -1e-9 || b < -1e-9 || g < -1e-9)
            continue;
         v = a * tv[0] + b * tv[1] + g * tv[2];      /* Glide: linear */
         ls_lvec(c, l);
         rf = ls_ref(l);                              /* reference: per pixel */
         if (rf < LIT)
            continue;
         if (v / rf < r->worst) r->worst = v / rf;
         if (v / rf > r->brightest) r->brightest = v / rf;
         ls_sum_v += v;
         ls_sum_r += rf;
      }
   }
}

static double ls_area(const ls_tri *t)
{
   return fabs((t->p[1].x - t->p[0].x) * (t->p[2].y - t->p[0].y)
             - (t->p[2].x - t->p[0].x) * (t->p[1].y - t->p[0].y)) / 2.0;
}

static void ls_draw(const ls_tri *t, int level, const ls_rule *rule, ls_result *r)
{
   double tv[3], lc[3], mean, spread;
   int k, j;
   for (k = 0; k < 3; k++)
      tv[k] = ls_vterm(t->l[k]);
   for (j = 0; j < 3; j++)
      lc[j] = (t->l[0][j] + t->l[1][j] + t->l[2][j]) / 3.0;
   mean = (tv[0] + tv[1] + tv[2]) / 3.0;
   spread = fmax(tv[0], fmax(tv[1], tv[2])) - fmin(tv[0], fmin(tv[1], tv[2]));
   if (level < rule->depth && ls_area(t) >= rule->min_area
       && (spread > rule->corner_spread || ls_vterm(lc) - mean > rule->centre_rise)) {
      ls_tri m;                /* m.p[i] = midpoint of edge i -> i+1 */
      ls_tri s[4];
      static const int idx[4][3] = { {0, 3, 5}, {3, 1, 4}, {5, 4, 2}, {3, 4, 5} };
      pt2 pp[6];
      double ll[6][3];
      r->split++;
      for (k = 0; k < 3; k++) {
         int n = (k + 1) % 3;
         m.p[k].x = (t->p[k].x + t->p[n].x) / 2.0;
         m.p[k].y = (t->p[k].y + t->p[n].y) / 2.0;
         for (j = 0; j < 3; j++)
            m.l[k][j] = (t->l[k][j] + t->l[n][j]) / 2.0;   /* exact: l is affine */
         pp[k] = t->p[k];
         memcpy(ll[k], t->l[k], sizeof ll[k]);
         pp[3 + k] = m.p[k];
         memcpy(ll[3 + k], m.l[k], sizeof ll[k]);
      }
      for (k = 0; k < 4; k++) {
         for (j = 0; j < 3; j++) {
            s[k].p[j] = pp[idx[k][j]];
            memcpy(s[k].l[j], ll[idx[k][j]], sizeof s[k].l[j]);
         }
         ls_draw(&s[k], level + 1, rule, r);
      }
      return;
   }
   r->pieces++;
   ls_raster(t, r);
}

/* the quad's two triangles under a light at (fx, fy) quads, height fh quads */
static ls_result ls_run(double fx, double fy, double fh, const ls_rule *rule)
{
   static const pt2 q[4] = { {0, 0}, {QW, 0}, {QW, QW}, {0, QW} };
   static const int tri[2][3] = { {0, 1, 2}, {0, 2, 3} };
   ls_result r = { 1e9, 0.0, 0.0, 0, 0 };
   int i, k;
   ls_light[0] = fx * QW;
   ls_light[1] = fy * QW;
   ls_light[2] = fh * QW;
   ls_sum_v = ls_sum_r = 0.0;
   for (i = 0; i < 2; i++) {
      ls_tri t;
      for (k = 0; k < 3; k++) {
         t.p[k] = q[tri[i][k]];
         ls_lvec(t.p[k], t.l[k]);
      }
      ls_draw(&t, 0, rule, &r);
   }
   r.mean = ls_sum_r > 0.0 ? ls_sum_v / ls_sum_r : 0.0;
   return r;
}

static const ls_rule V5_TODAY = { 0, 0.0, 0.0, 0.0 };
static const ls_rule SPLIT2 = { 2, 0.25, 0.05, 64.0 };

static void ls_print(const char *what, ls_result r)
{
   printf("    %-34s lit-area %.3f  worst %.3f  brightest %.3f  split %ld  pieces %ld\n",
          what, r.mean, r.worst, r.brightest, r.split, r.pieces);
}

TEST(the_vertex_term_is_darker_than_the_reference)
{
   ls_result r = ls_run(0.5, 0.5, 0.5, &V5_TODAY);
   printf("    (%s)\n", LS_FROM);
   ls_print("V5 today, light 0.5 over centre", r);
   /* the stop rule: refuted if no more than ~2 % darker anywhere */
   CHECK(r.worst < 0.98, "the vertex term is not darker anywhere: the hypothesis is refuted");
   CHECK(r.mean < 0.80, "the lit area is less than 20 % darker - not the 0.73 seen in DOOM 3");
   CHECK(r.worst > 0.55 && r.worst < 0.60, "worst pixel moved from 0.576");
   CHECK(r.mean > 0.70 && r.mean < 0.75, "lit-area ratio moved from 0.727");
   CHECK_EQ_I(r.pieces, 2);
}

TEST(the_centre_gets_the_corners_term_and_the_reference_gets_one)
{
   /* light straight above the centre, half a quad up: every corner sees it at
    * the same angle, so the interpolated term is that corner value everywhere
    * along the diagonal - the old value - while the reference at the centre is
    * the light straight overhead: 1.0 */
   double lc[3], lcorner[3];
   pt2 centre = { QW / 2.0, QW / 2.0 }, corner = { 0.0, 0.0 };
   ls_light[0] = 0.5 * QW;
   ls_light[1] = 0.5 * QW;
   ls_light[2] = 0.5 * QW;
   ls_lvec(centre, lc);
   ls_lvec(corner, lcorner);
   CHECK(fabs(ls_ref(lc) - 1.0) < 1e-12, "the reference at the centre is not 1.0");
   CHECK(fabs(ls_vterm(lc) - 1.0) < 1e-6, "the cube texel straight up does not give 1.0");
   /* old value: 0.5 / sqrt(0.25 + 0.5) = 0.577, through the byte encoding */
   CHECK(fabs(ls_vterm(lcorner) - 0.577) < 0.01, "the corner term is not ~0.577");
}

TEST(two_levels_of_split_close_most_of_the_gap)
{
   ls_result old = ls_run(0.5, 0.5, 0.5, &V5_TODAY);
   ls_result fix = ls_run(0.5, 0.5, 0.5, &SPLIT2);
   ls_print("split <= 2, light 0.5 over centre", fix);
   CHECK(fix.mean > 0.97 && fix.mean < 1.02, "split lit-area ratio is not within 3 % of 1.0");
   CHECK(fix.worst > 0.93, "split worst pixel is below 0.93 (0.944 measured)");
   CHECK(fix.split > 0 && fix.pieces > old.pieces, "nothing was split");
   CHECK(fabs(1.0 - fix.mean) < fabs(1.0 - old.mean), "the split is no closer to the reference");
}

TEST(the_split_is_closer_at_every_light_tested)
{
   /* over the centre, off-centre, near a corner, outside the quad; low and mid */
   static const double cfg[][3] = {
      {0.5, 0.5, 0.15}, {0.5, 0.5, 0.5}, {0.3, 0.6, 0.3}, {0.1, 0.1, 0.25},
      {0.8, 0.4, 0.6}, {1.3, 0.5, 0.4},
   };
   size_t i;
   for (i = 0; i < sizeof cfg / sizeof cfg[0]; i++) {
      ls_result old = ls_run(cfg[i][0], cfg[i][1], cfg[i][2], &V5_TODAY);
      ls_result fix = ls_run(cfg[i][0], cfg[i][1], cfg[i][2], &SPLIT2);
      char what[64];
      snprintf(what, sizeof what, "light (%.1f, %.1f) h %.2f: old", cfg[i][0], cfg[i][1], cfg[i][2]);
      ls_print(what, old);
      snprintf(what, sizeof what, "light (%.1f, %.1f) h %.2f: split", cfg[i][0], cfg[i][1], cfg[i][2]);
      ls_print(what, fix);
      CHECK(fabs(1.0 - old.mean) > 0.03, "the vertex term is within 3 % here - not a test of the split");
      CHECK(fabs(1.0 - fix.mean) <= fabs(1.0 - old.mean) + 1e-9,
            "the split moved the lit area further from the reference");
      CHECK(fabs(1.0 - fix.mean) < 0.035, "the split leaves the lit area more than 3.5 % off");
      CHECK(fix.worst >= old.worst - 1e-9, "the split made the worst pixel darker");
   }
}

TEST(a_light_near_a_vertex_is_brighter_not_darker)
{
   /* The model predicts BOTH signs. A corner close under the light carries a
    * high term that the linear interpolation spreads over pixels where the
    * true term has already fallen off. The DOOM 3 frames read darker only
    * (21 of 21), so their lights mostly sit over triangle interiors. */
   ls_result old = ls_run(0.1, 0.1, 0.25, &V5_TODAY);
   ls_result fix = ls_run(0.1, 0.1, 0.25, &SPLIT2);
   CHECK(old.mean > 1.0, "a light near a vertex is no longer brighter over the lit area");
   CHECK(old.brightest > 1.3, "the brightest pixel near the vertex moved from 1.396");
   CHECK(fix.brightest < old.brightest, "the split did not bring the brightest pixel down");
}

TEST(a_far_light_is_close_and_is_not_split)
{
   /* three quads up: corners 0.973, centroid 0.997 - a rise under 0.05, so
    * nothing is split. (Two quads up the rise is ~0.05 and the encoding
    * decides; that case is not pinned.) */
   ls_result old = ls_run(0.5, 0.5, 3.0, &V5_TODAY);
   ls_result fix = ls_run(0.5, 0.5, 3.0, &SPLIT2);
   ls_print("V5 today, light 3.0 over centre", old);
   CHECK(old.worst > 0.96 && old.brightest < 1.04, "a far light is more than 4 % off");
   CHECK_EQ_I(fix.split, 0);
}

MUNIT_MAIN("ICD B1 step 1: DOOM 3 vertex-mode light term vs per-pixel (fxdoom3.h fxd3_vertex_alpha)", {
   RUN(the_vertex_term_is_darker_than_the_reference);
   RUN(the_centre_gets_the_corners_term_and_the_reference_gets_one);
   RUN(two_levels_of_split_close_most_of_the_gap);
   RUN(the_split_is_closer_at_every_light_tested);
   RUN(a_light_near_a_vertex_is_brighter_not_darker);
   RUN(a_far_light_is_close_and_is_not_split);
})
