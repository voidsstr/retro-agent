/* test_icd_strips.c
 *
 * ICD candidate RETROGL_STRIPS (0.1.102 candidate, 2026-12-20, clean-room lane;
 * fork retro3dfx-gl branch retro3dfx-0102-strips, src/mesa/drivers/glide/
 * fxstrip.h). The ICD sends an indexed GL_TRIANGLES list to Glide as triangle
 * strips wherever consecutive triangles chain. glidelab tris (vcr-kmd/
 * evidence/perf_1220/tris) measures what that saves on the V5 6000. This test
 * runs the ICD's own builder (fxstrip_build) and asserts what the draw keeps:
 *
 * - expanded with the strip rule (triangle i of a strip is (s[i], s[i+1],
 *   s[i+2]) for even i and (s[i+1], s[i], s[i+2]) for odd i - OpenGL's rule,
 *   and the one Glide's ping-pong cull follows), the runs give back EVERY input
 *   triangle, ONCE, AT ITS POSITION, as a ROTATION of itself: same three
 *   vertices, same winding (a mirrored triangle would flip its cull), only the
 *   first vertex may move - on grids, soups, fans, degenerate and repeated
 *   triangles, and seeded random lists;
 * - the limits: no more indices than 3n and no more runs than n, a strip has
 *   at least min_len triangles, no run passes max_count (a long chain is cut
 *   and goes on as a new strip), min_len below 2 is taken as 2;
 * - a grid of quads cut corner to corner the way patch and terrain meshes are
 *   cut chains one strip a row;
 * - a list with no shared edges stays one list of independent triangles in the
 *   input's order;
 * - fxstrip_next answers only for an edge the triangle has in its winding (the
 *   reversed edge is another face);
 * - RETROGL_STRIPS (fxstrip_mode) is opt-in: unset, an off word and a value it
 *   does not know are off; an on word is FXSTRIP_MIN_DEFAULT; 2..64 is that
 *   many triangles; blanks around a value are ignored, as fxdm_word does.
 *
 * TRUE SOURCE: fxstrip.h when this checkout's fork clone carries it, else the
 * pinned copy tests/native/fxstrip_pin.h (tests/python/test_icd_strips_source.py
 * checks the pin is the fork's header byte for byte).
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>

/* fxstrip_mode needs fxdoom3.h's word matcher first: the clone's when the clone
 * carries fxstrip.h (a fork branch that has both), else both pinned copies - a
 * clone without fxstrip.h may be older than fxdm_offon */
#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxstrip.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxstrip.h"
#    define STRIP_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxstrip.h"
#  endif
#endif
#ifndef STRIP_FROM
#  include "fxdoom3_pin.h"
#  include "fxstrip_pin.h"
#  define STRIP_FROM "pinned copy: tests/native/fxstrip_pin.h"
#endif

#define MAXT 4096

static unsigned g_out[3 * MAXT];
static fxstrip_run g_runs[MAXT];
static unsigned g_back[3 * MAXT];

/* same cyclic order: b is a, a, rotated */
static int is_rotation(const unsigned *a, const unsigned *b)
{
   int r;
   for (r = 0; r < 3; r++)
      if (b[0] == a[r] && b[1] == a[(r + 1) % 3] && b[2] == a[(r + 2) % 3])
         return 1;
   return 0;
}

/* expand the runs back into triangles, in order; -> how many */
static int expand(const unsigned *out, const fxstrip_run *runs, int nr, unsigned *back)
{
   int r, o = 0, b = 0;
   for (r = 0; r < nr; r++) {
      int i;
      if (runs[r].strip) {
         for (i = 0; i + 2 < runs[r].count; i++) {
            const unsigned *s = out + o + i;
            if (i & 1) { back[b++] = s[1]; back[b++] = s[0]; back[b++] = s[2]; }
            else       { back[b++] = s[0]; back[b++] = s[1]; back[b++] = s[2]; }
         }
         o += runs[r].count;
      } else {
         for (i = 0; i < runs[r].count; i++, o += 3) {
            back[b++] = out[o]; back[b++] = out[o + 1]; back[b++] = out[o + 2];
         }
      }
   }
   return b / 3;
}

typedef struct { int nr, nout, strips, strip_tris, max_count_seen, min_strip; } stats;

/* build, expand, and assert every kept property; -> the runs' statistics */
static stats check_build(const unsigned *tri, int n, int min_len, int max_count)
{
   stats st = {0, 0, 0, 0, 0, 1 << 30};
   int t, r, sum = 0, eff_min = min_len < 2 ? 2 : min_len;
   st.nr = fxstrip_build(tri, n, min_len, max_count, g_out, &st.nout, g_runs);
   CHECK(st.nr >= 0 && st.nr <= n, "no more runs than triangles");
   CHECK(st.nout <= 3 * n, "no more indices than the list had");
   for (r = 0; r < st.nr; r++) {
      CHECK(g_runs[r].count >= 1, "no empty run");
      CHECK((int) g_runs[r].count <= max_count, "no run passes max_count");
      if ((int) g_runs[r].count > st.max_count_seen)
         st.max_count_seen = g_runs[r].count;
      if (g_runs[r].strip) {
         CHECK(g_runs[r].count >= eff_min + 2, "a strip has at least min_len triangles");
         st.strips++;
         st.strip_tris += g_runs[r].count - 2;
         if (g_runs[r].count - 2 < st.min_strip)
            st.min_strip = g_runs[r].count - 2;
         sum += g_runs[r].count;
      } else {
         sum += 3 * g_runs[r].count;
      }
   }
   CHECK_EQ_I(sum, st.nout);
   CHECK_EQ_I(expand(g_out, g_runs, st.nr, g_back), n);
   for (t = 0; t < n; t++)
      if (!is_rotation(tri + 3 * t, g_back + 3 * t)) {
         printf("    triangle %d (%u %u %u) came back as (%u %u %u)\n", t, tri[3 * t],
                tri[3 * t + 1], tri[3 * t + 2], g_back[3 * t], g_back[3 * t + 1], g_back[3 * t + 2]);
         CHECK(0, "every triangle comes back at its position as a rotation of itself");
         break;
      }
   return st;
}

/* rows x cols quads, each cut corner to corner as (a, c, b), (b, c, d) with a b
 * on one row and c d below them: -> triangles written */
static int grid(unsigned *tri, int rows, int cols)
{
   int r, c, n = 0, w = cols + 1;
   for (r = 0; r < rows; r++)
      for (c = 0; c < cols; c++) {
         unsigned a = r * w + c, b = a + 1, cc = a + w, d = cc + 1;
         tri[3 * n] = a;  tri[3 * n + 1] = cc; tri[3 * n + 2] = b;  n++;
         tri[3 * n] = b;  tri[3 * n + 1] = cc; tri[3 * n + 2] = d;  n++;
      }
   return n;
}

static unsigned g_tri[3 * MAXT];

TEST(next_answers_only_for_an_edge_in_the_winding) {
   const unsigned t[3] = {7, 8, 9};
   printf("  (%s)\n", STRIP_FROM);
   CHECK_EQ_U(fxstrip_next(t, 7, 8), 9);
   CHECK_EQ_U(fxstrip_next(t, 8, 9), 7);
   CHECK_EQ_U(fxstrip_next(t, 9, 7), 8);
   CHECK_EQ_U(fxstrip_next(t, 8, 7), FXSTRIP_NONE);
   CHECK_EQ_U(fxstrip_next(t, 9, 8), FXSTRIP_NONE);
   CHECK_EQ_U(fxstrip_next(t, 7, 9), FXSTRIP_NONE);
   CHECK_EQ_U(fxstrip_next(t, 1, 2), FXSTRIP_NONE);
}

TEST(a_grid_chains_one_strip_a_row) {
   int n = grid(g_tri, 4, 30);
   stats st = check_build(g_tri, n, 2, 0xffff);
   CHECK_EQ_I(n, 240);
   CHECK(st.strips >= 1 && st.strips <= 4, "four rows: four strips at most");
   CHECK_EQ_I(st.strip_tris, n);
   CHECK(st.nout <= 4 * (60 + 2), "one vertex a triangle after each strip's first two");
   printf("    4x30 grid: %d strip(s), %d indices for %d triangles (a list: %d)\n",
          st.strips, st.nout, n, 3 * n);
}

TEST(a_list_with_no_shared_edge_stays_a_list_in_order) {
   int t, n = 50;
   stats st;
   for (t = 0; t < n; t++) {
      g_tri[3 * t] = 3 * t; g_tri[3 * t + 1] = 3 * t + 1; g_tri[3 * t + 2] = 3 * t + 2;
   }
   st = check_build(g_tri, n, 2, 0xffff);
   CHECK_EQ_I(st.nr, 1);
   CHECK_EQ_I(st.strips, 0);
   CHECK_EQ_I(st.nout, 3 * n);
   CHECK(!memcmp(g_out, g_tri, sizeof(unsigned) * 3 * n), "the same indices in the same order");
}

TEST(min_len_decides_what_becomes_a_strip) {
   int n = grid(g_tri, 1, 2);            /* one row of two quads: a chain of 4 */
   stats st = check_build(g_tri, n, 4, 0xffff);
   CHECK_EQ_I(st.strips, 1);
   CHECK_EQ_I(st.nout, 6);
   st = check_build(g_tri, n, 5, 0xffff);
   CHECK_EQ_I(st.strips, 0);
   CHECK_EQ_I(st.nout, 12);
   st = check_build(g_tri, n, 0, 0xffff); /* below 2 is 2 */
   CHECK_EQ_I(st.strips, 1);
   CHECK(st.min_strip >= 2, "min_len below 2 is taken as 2");
   {  /* a lone pair of triangles sharing an edge is a strip of 4 at min_len 2 */
      unsigned two[6] = {0, 1, 2, 2, 1, 3};
      st = check_build(two, 2, 2, 0xffff);
      CHECK_EQ_I(st.strips, 1);
      CHECK_EQ_I(st.nout, 4);
      st = check_build(two, 2, 3, 0xffff);
      CHECK_EQ_I(st.strips, 0);
   }
}

TEST(max_count_cuts_a_long_chain_and_it_goes_on) {
   int n = grid(g_tri, 1, 50);          /* 100 triangles in one chain */
   stats st = check_build(g_tri, n, 2, 16);
   CHECK(st.max_count_seen <= 16, "no run past 16");
   CHECK_EQ_I(st.strip_tris, n);
   CHECK(st.strips >= 100 / 14, "cut every 14 triangles");
   /* the independent runs obey the cap too */
   {
      int t;
      for (t = 0; t < 100; t++) {
         g_tri[3 * t] = 3 * t; g_tri[3 * t + 1] = 3 * t + 1; g_tri[3 * t + 2] = 3 * t + 2;
      }
      st = check_build(g_tri, 100, 2, 10);
      CHECK_EQ_I(st.nr, 10);
   }
   /* a cap above 0xffff is 0xffff: the run count is 16 bits */
   n = grid(g_tri, 1, 200);
   st = check_build(g_tri, n, 2, 1 << 20);
   CHECK_EQ_I(st.strips, 1);
}

TEST(fans_degenerate_and_repeated_triangles_come_back_whole) {
   int t, n = 0;
   stats st;
   for (t = 1; t < 20; t++) {             /* a fan around vertex 0 */
      g_tri[3 * n] = 0; g_tri[3 * n + 1] = t; g_tri[3 * n + 2] = t + 1; n++;
   }
   st = check_build(g_tri, n, 2, 0xffff);
   (void) st;
   n = 0;                                  /* degenerate: repeated vertices */
   { unsigned d[] = {5, 5, 6, 5, 6, 6, 6, 5, 5, 1, 2, 3, 2, 1, 1, 1, 1, 1, 1, 2, 3, 3, 2, 4};
     memcpy(g_tri, d, sizeof d); n = (int) (sizeof d / sizeof d[0]) / 3; }
   check_build(g_tri, n, 2, 0xffff);
   n = 0;                                  /* one triangle drawn twice, then mirrored */
   { unsigned d[] = {0, 1, 2, 0, 1, 2, 2, 1, 0, 1, 2, 0, 0, 2, 3, 3, 2, 0};
     memcpy(g_tri, d, sizeof d); n = (int) (sizeof d / sizeof d[0]) / 3; }
   check_build(g_tri, n, 2, 0xffff);
   check_build(g_tri, 1, 2, 0xffff);
   check_build(g_tri, 0, 2, 0xffff);
}

TEST(seeded_random_lists_come_back_whole) {
   unsigned seed = 12345u;
   int round;
   for (round = 0; round < 400; round++) {
      int n = 1 + (int) ((seed = seed * 1103515245u + 12345u) >> 16) % 600;
      int nv = 3 + (int) ((seed = seed * 1103515245u + 12345u) >> 16) % 40;
      int t, mode = round % 3;
      int minl = 2 + round % 5, maxc = (round % 4 == 0) ? 3 + round % 9 : 0xffff;
      for (t = 0; t < n; t++) {
         if (mode == 0 || t == 0) {         /* a soup over few vertices: shared edges by chance */
            int k;
            for (k = 0; k < 3; k++)
               g_tri[3 * t + k] = ((seed = seed * 1103515245u + 12345u) >> 16) % nv;
         } else {                           /* extend the previous triangle across an edge, often */
            const unsigned *p = g_tri + 3 * (t - 1);
            unsigned e = ((seed = seed * 1103515245u + 12345u) >> 16) % 3;
            unsigned w = ((seed = seed * 1103515245u + 12345u) >> 16) % (nv + 8);
            if (mode == 1) {                /* the reversed edge: the neighbour across it */
               g_tri[3 * t] = p[(e + 1) % 3]; g_tri[3 * t + 1] = p[e]; g_tri[3 * t + 2] = w;
            } else {                        /* the same edge, same way round: another face */
               g_tri[3 * t] = p[e]; g_tri[3 * t + 1] = p[(e + 1) % 3]; g_tri[3 * t + 2] = w;
            }
         }
      }
      check_build(g_tri, n, minl, maxc);
   }
}

TEST(the_switch_is_opt_in_and_names_what_it_does_not_know) {
   static const char *const off[] = {NULL, "", "  ", "0", " 0 ", "00", "off", "OFF", "no", "false"};
   static const char *const on[] = {"1", "on", "On", " yes ", "true", "\t1\t"};
   static const char *const junk[] = {"65", "1000", "0001", "4x", "x4", "-3", "strips", "1.5", "4 4"};
   unsigned i;
   int k;
   for (i = 0; i < sizeof off / sizeof off[0]; i++) {
      k = -1;
      CHECK_EQ_I(fxstrip_mode(off[i], &k), 0);
      CHECK_EQ_I(k, 1);
   }
   for (i = 0; i < sizeof on / sizeof on[0]; i++) {
      k = -1;
      CHECK_EQ_I(fxstrip_mode(on[i], &k), FXSTRIP_MIN_DEFAULT);
      CHECK_EQ_I(k, 1);
   }
   for (i = 0; i < sizeof junk / sizeof junk[0]; i++) {
      k = -1;
      CHECK_EQ_I(fxstrip_mode(junk[i], &k), 0);
      CHECK_EQ_I(k, 0);
   }
   k = -1; CHECK_EQ_I(fxstrip_mode("2", &k), 2);   CHECK_EQ_I(k, 1);
   k = -1; CHECK_EQ_I(fxstrip_mode(" 8 ", &k), 8); CHECK_EQ_I(k, 1);
   k = -1; CHECK_EQ_I(fxstrip_mode("64", &k), 64); CHECK_EQ_I(k, 1);
   k = -1; CHECK_EQ_I(fxstrip_mode("007", &k), 7); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxstrip_mode("16", NULL), 16);
   CHECK(FXSTRIP_MIN_DEFAULT >= 2 && FXSTRIP_MIN_DEFAULT <= FXSTRIP_MIN_MAX,
         "the default is a length the builder takes");
}

MUNIT_MAIN("MesaFX RETROGL_STRIPS: GL_TRIANGLES lists as Glide strips (ICD 0.1.102 candidate)", {
   RUN(the_switch_is_opt_in_and_names_what_it_does_not_know);
   RUN(next_answers_only_for_an_edge_in_the_winding);
   RUN(a_grid_chains_one_strip_a_row);
   RUN(a_list_with_no_shared_edge_stays_a_list_in_order);
   RUN(min_len_decides_what_becomes_a_strip);
   RUN(max_count_cuts_a_long_chain_and_it_goes_on);
   RUN(fans_degenerate_and_repeated_triangles_come_back_whole);
   RUN(seeded_random_lists_come_back_whole);
})
