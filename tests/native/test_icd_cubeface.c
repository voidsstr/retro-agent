/* test_icd_cubeface.c
 *
 * Guards voodoo-cleanroom ICD 0.1.94's RETROGL_CUBEMAP=face (fork
 * retro3dfx-gl, branch retro3dfx-094-cube: src/mesa/drivers/glide/fxcube.h,
 * used by fxcube.c's face binner, fxdd.c fxd3_classify and fxapi.c).
 *
 * What it answers: the VSA-100 has no cube sampler, so 0.1.93 dropped every
 * draw that samples a cube map other than DOOM 3's DOT3 bump pattern - its
 * skies and reflections were not drawn. "face" draws them on the card: a cube
 * face is a projective 2D texture (ARB_texture_cube_map table 3.21: s =
 * (sc/|ma| + 1)/2 = s_h/q with s_h, t_h, q linear in the direction), so a TMU
 * with its own q samples a face exactly; a triangle whose directions disagree
 * is split along the face boundaries. Pinned here against independent models:
 * the face and (s, t) against fxdoom3.h's fxcm_select (the table as 0.1.93
 * already uses it), the per-pixel divide against GL's perspective-correct
 * direction, the split as an exact partition whose every point lies on its own
 * face, a shared edge cut at the same bits from both of its triangles, and the
 * batching/depth decisions both ways.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries fxcube.h - with that clone's fxdoom3.h, the pair it
 * was written against - else the pinned byte-identical copies fxcube_pin.h and
 * fxdoom3_pin.h; tests/python/test_icd_cubeface_source.py keeps them equal and
 * ties the call sites, the switch, the counters and the marker to the source.
 */
#include "munit.h"
#include <string.h>
#include <math.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcube.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcube.h"
#    define FXCF_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxcube.h + fxdoom3.h"
#  endif
#endif
#ifndef FXCUBE_H
#  include "fxdoom3_pin.h"
#  include "fxcube_pin.h"
#  define FXCF_FROM "pinned copies: tests/native/fxcube_pin.h + fxdoom3_pin.h"
#endif

/* a fixed LCG, so every run tests the same cases */
static unsigned long rng = 20261216ul;
static float
frand(void)                       /* [-1, 1) */
{
   rng = rng * 1103515245ul + 12345ul;
   return (float) ((rng >> 8) & 0xffffff) / 8388608.0f - 1.0f;
}

static float
fmag(void)                        /* 0.01 .. 1000, log-uniform */
{
   return (float) pow(10.0, 2.5 * (frand() + 1.0) - 2.0);
}

static void
rdir(float r[3])
{
   float m = fmag();
   r[0] = frand() * m;
   r[1] = frand() * m;
   r[2] = frand() * m;
}

/* a direction on face f: its major axis at least `margin` times the others */
static void
rdir_on(int f, float margin, float r[3])
{
   int ax = f >> 1;
   float m = fmag(), sgn = (f & 1) ? -1.0f : 1.0f;
   int c;
   for (c = 0; c < 3; c++)
      r[c] = frand() * m / margin;
   r[ax] = sgn * m * (0.6f + 0.4f * fabsf(frand()));
   if (fabsf(r[ax]) * 0.999f < fabsf(r[(ax + 1) % 3]) * margin
       || fabsf(r[ax]) * 0.999f < fabsf(r[(ax + 2) % 3]) * margin) {
      r[(ax + 1) % 3] *= 0.5f;
      r[(ax + 2) % 3] *= 0.5f;
   }
}

#define NEAR(a, b, e) (fabs((double) (a) - (double) (b)) < (e))

TEST(header_under_test)
{
   printf("    (%s)\n", FXCF_FROM);
   CHECK(FXCM_OFF == 0 && FXCM_SKIP == 1 && FXCM_FACE == 2, "RETROGL_CUBEMAP values");
   CHECK_EQ_I(FXCF_NFACES, 6);
   CHECK(FXCF_MAXPOLY >= 7, "a triangle cut by 4 planes has up to 7 vertices");
   /* [0.1.97] measured on .124 (evidence perf_1217/d3ref): 16 and 64 leave
    * holes in DOOM 3's glass where the chip sets up a sliver's z plane, 256
    * matches the reference; a bound keeps a reflection from reaching through
    * nearer geometry (256 steps = 1.5e-5 of the 24-bit Z range) */
#ifdef OLD_HEADER
   CHECK(FXCF_SPLIT_BIAS > 0 && FXCF_SPLIT_BIAS <= 64, "a few depth steps toward the viewer (up to 0.1.96)");
#else
   CHECK(FXCF_SPLIT_BIAS >= 256 && FXCF_SPLIT_BIAS <= 1024,
         "split pieces drawn at least 256 depth steps nearer (16 and 64 left holes on the chip), at most 1024");
#endif
   CHECK_EQ_U(FXCF_GL_EQUAL, 0x0202u);
   CHECK_EQ_U(FXCF_GL_DST_ALPHA, 0x0304u);
   CHECK_EQ_U(FXCF_GL_FUNC_ADD, 0x8006u);
   CHECK_EQ_U(FXCF_GL_KEEP, 0x1E00u);
}

TEST(face_is_its_own_word_and_skip_stays_the_default)
{
   int k;
   CHECK_EQ_I(fxcm_mode("face", &k), FXCM_FACE);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode(" FACE ", &k), FXCM_FACE);   CHECK_EQ_I(k, 1);
#ifdef FXCM_DOOM3
   /* 0.1.99: the default is the value "doom3" (test_icd_cubeface_default.c) */
#  define T_CM_DEFAULT FXCM_DOOM3
#else
#  define T_CM_DEFAULT FXCM_SKIP   /* 0.1.94-0.1.98 */
#endif
   CHECK_EQ_I(fxcm_mode(NULL, &k), T_CM_DEFAULT);    CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("", &k), T_CM_DEFAULT);      CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("skip", &k), FXCM_SKIP);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("0", &k), FXCM_OFF);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("faces", &k), T_CM_DEFAULT); CHECK_EQ_I(k, 0);
   CHECK_EQ_I(fxcm_mode("paraboloid", &k), T_CM_DEFAULT); CHECK_EQ_I(k, 0);
}

TEST(the_face_is_fxcm_selects_major_axis)
{
   int i, bad = 0;
   for (i = 0; i < 200000; i++) {
      float r[3], s, t;
      int f = -1;
      rdir(r);
      if (!fxcm_select(r, &f, &s, &t))
         continue;
      if (fxcf_face(r) != f)
         bad++;
   }
   CHECK_EQ_I(bad, 0);
   {
      float z[3] = { 0, 0, 0 }, tie[3] = { 1, 1, 0 }, tyz[3] = { 0, -1, 1 };
      CHECK_EQ_I(fxcf_face(z), 0);       /* a zero vector lies in every cone */
      CHECK_EQ_I(fxcf_face(tie), 0);     /* ties to X */
      CHECK_EQ_I(fxcf_face(tyz), 3);     /* then Y */
   }
}

/* Each face's cone is exactly where its 4 planes are >= 0. A plane r_i =
 * +-r_j through the origin bounds four faces: as it is in this face and one
 * other (the opposite ray of the same boundary), negated in the two faces
 * across it - so two ADJACENT faces see one boundary with opposite signs. */
TEST(the_planes_bound_each_face_and_are_shared_across_each_boundary)
{
   int f, p, g, q, i, bad = 0, planes = 0;
   for (i = 0; i < 100000; i++) {
      float r[3];
      rdir(r);
      f = fxcf_face(r);
      for (p = 0; p < 4; p++)
         if (fxcf_plane(f, p, r) < 0.0f)
            bad++;
   }
   CHECK_EQ_I(bad, 0);
   for (f = 0; f < 6; f++) {
      float axis[3] = { 0, 0, 0 };
      axis[f >> 1] = (f & 1) ? -1.0f : 1.0f;
      for (p = 0; p < 4; p++) {
         int same = 0, neg = 0;
         CHECK(fxcf_plane(f, p, axis) > 0.0f, "the face's own axis is inside");
         axis[f >> 1] = -axis[f >> 1];
         CHECK(fxcf_plane(f, p, axis) < 0.0f, "the opposite axis is outside");
         axis[f >> 1] = -axis[f >> 1];
         for (g = 0; g < 6; g++)
            for (q = 0; q < 4; q++) {
               if (g == f)
                  continue;
               if (fxcf_planes[g][q][0] == fxcf_planes[f][p][0]
                   && fxcf_planes[g][q][1] == fxcf_planes[f][p][1]
                   && fxcf_planes[g][q][2] == fxcf_planes[f][p][2])
                  same++;
               if (fxcf_planes[g][q][0] == -fxcf_planes[f][p][0]
                   && fxcf_planes[g][q][1] == -fxcf_planes[f][p][1]
                   && fxcf_planes[g][q][2] == -fxcf_planes[f][p][2])
                  neg++;
            }
         CHECK_EQ_I(same, 1);
         CHECK_EQ_I(neg, 2);
         planes++;
      }
   }
   CHECK_EQ_I(planes, 24);  /* 6 planes x 2 orientations x 2 faces each */
   /* the shared plane's value is the exact negation: the two faces cut an edge
    * at the same point */
   {
      float r[3] = { 0.3f, 0.1f, -0.7f };
      CHECK(fxcf_plane(0, 0, r) == -fxcf_plane(2, 0, r), "+X/+Y boundary, exact");
   }
}

/* fxcf_coords: s_h/q and t_h/q are table 3.21's (s, t), whatever the scale */
TEST(the_projective_coordinates_are_table_3_21)
{
   int i, bad = 0, range = 0;
   for (i = 0; i < 200000; i++) {
      float r[3], c[3], s, t, k;
      int f;
      rdir(r);
      if (!fxcm_select(r, &f, &s, &t))
         continue;
      k = fxcf_scale_of(r, 1, 3);
      fxcf_coords(f, r, k, c);
      if (!NEAR(c[0] / c[2], s, 2e-5) || !NEAR(c[1] / c[2], t, 2e-5))
         bad++;
      /* with the draw's scale, q <= 1 and 0 <= s_h, t_h <= q (an ordinary
       * texture's W range) */
      if (!(c[2] > 0.0f && c[2] <= 1.0f + 1e-6f && c[0] >= -1e-6f && c[1] >= -1e-6f
            && c[0] <= c[2] * (1.0f + 1e-6f) && c[1] <= c[2] * (1.0f + 1e-6f)))
         range++;
   }
   CHECK_EQ_I(bad, 0);
   CHECK_EQ_I(range, 0);
   /* a zero vector gives the floor q, never a division by zero */
   {
      float z[3] = { 0, 0, 0 }, c[3];
      fxcf_coords(0, z, 1.0f, c);
      CHECK(c[2] == FXCF_QMIN, "q floored");
   }
}

/* What the chip computes: (s_h q-scaled, q) / w interpolated linearly in the
 * screen and divided per pixel; what GL samples: the perspective-correct
 * direction's face (s, t). The same, at every pixel of a one-face triangle. */
TEST(the_per_pixel_divide_is_gls_perspective_correct_lookup)
{
   int n, bad = 0;
   for (n = 0; n < 4000; n++) {
      int f = (int) ((frand() + 1.0f) * 3.0f) % 6, j, i;
      float r[3][3], c[3][3], w[3], k;
      float all[9];
      for (i = 0; i < 3; i++) {
         rdir_on(f, 1.05f, r[i]);
         w[i] = 0.002f + 0.3f * fabsf(frand());      /* 1/w of each vertex */
         for (j = 0; j < 3; j++)
            all[i * 3 + j] = r[i][j];
      }
      k = fxcf_scale_of(all, 3, 3);
      for (i = 0; i < 3; i++)
         fxcf_coords(f, r[i], k, c[i]);
      for (j = 0; j < 20; j++) {
         /* screen barycentrics */
         float m0 = fabsf(frand()), m1 = fabsf(frand()), m2 = fabsf(frand()), ms;
         float hs, ht, hq, gl[3], gw, s, t;
         int gf;
         ms = m0 + m1 + m2 + 1e-6f;
         m0 /= ms; m1 /= ms; m2 /= ms;
         hs = m0 * c[0][0] * w[0] + m1 * c[1][0] * w[1] + m2 * c[2][0] * w[2];
         ht = m0 * c[0][1] * w[0] + m1 * c[1][1] * w[1] + m2 * c[2][1] * w[2];
         hq = m0 * c[0][2] * w[0] + m1 * c[1][2] * w[1] + m2 * c[2][2] * w[2];
         gw = m0 * w[0] + m1 * w[1] + m2 * w[2];
         for (i = 0; i < 3; i++)
            gl[i] = (m0 * r[0][i] * w[0] + m1 * r[1][i] * w[1] + m2 * r[2][i] * w[2]) / gw;
         if (!fxcm_select(gl, &gf, &s, &t))
            continue;
         if (gf != f || !NEAR(hs / hq, s, 1e-4) || !NEAR(ht / hq, t, 1e-4))
            bad++;
      }
   }
   CHECK_EQ_I(bad, 0);
}

/* twice the signed area of a piece in the parent's barycentric plane (l1, l2) */
static double
area2(const fxcf_pv *p, int n)
{
   double a = 0;
   int i;
   for (i = 0; i < n; i++) {
      const fxcf_pv *u = &p[i], *v = &p[(i + 1) % n];
      a += (double) u->l[1] * v->l[2] - (double) v->l[1] * u->l[2];
   }
   return a;
}

static void
mix(const float r0[3], const float r1[3], const float r2[3], const float l[3], float out[3])
{
   int c;
   for (c = 0; c < 3; c++)
      out[c] = l[0] * r0[c] + l[1] * r1[c] + l[2] * r2[c];
}

/* The split: the six faces' pieces of a triangle cover it exactly (their
 * areas add up to the triangle's), each keeps the parent's winding, and every
 * point of a piece lies on that piece's face - to float precision measured
 * against the triangle's own directions (a point where they cancel to almost
 * nothing has no stable face in GL either); a rejected face has no piece. */
TEST(the_split_is_an_exact_partition_by_face)
{
   int n, bad_sum = 0, bad_wind = 0, bad_in = 0, bad_rej = 0, split = 0;
   for (n = 0; n < 20000; n++) {
      float r[3][3], big = 0;
      unsigned rank[3] = { 7, 3, 11 };
      fxcf_pv poly[FXCF_MAXPOLY];
      double sum = 0;
      int f, m, i, c;
      for (i = 0; i < 3; i++)
         rdir(r[i]);
      for (i = 0; i < 3; i++)
         for (c = 0; c < 3; c++)
            if (fabsf(r[i][c]) > big)
               big = fabsf(r[i][c]);
      if (fxcf_face(r[0]) != fxcf_face(r[1]) || fxcf_face(r[1]) != fxcf_face(r[2]))
         split++;
      for (f = 0; f < 6; f++) {
         double a;
         m = fxcf_clip(f, r[0], r[1], r[2], rank, poly);
         if (fxcf_reject(f, r[0], r[1], r[2]) && m)
            bad_rej++;
         if (!m)
            continue;
         a = area2(poly, m);
         if (a < -1e-6)
            bad_wind++;
         sum += a;
         /* points of the piece: its vertices' centroid and random mixes */
         for (i = 0; i < 8; i++) {
            float l[3] = { 0, 0, 0 }, d[3], wsum = 0;
            int v, p;
            for (v = 0; v < m; v++) {
               float w = i ? fabsf(frand()) : 1.0f;
               for (c = 0; c < 3; c++)
                  l[c] += w * poly[v].l[c];
               wsum += w;
            }
            for (c = 0; c < 3; c++)
               l[c] /= wsum;
            mix(r[0], r[1], r[2], l, d);
            for (p = 0; p < 4; p++)
               if (fxcf_plane(f, p, d) < -1e-5f * big)
                  bad_in++;
         }
      }
      if (!NEAR(sum, 1.0, 1e-4))     /* twice the area of the (l1, l2) triangle */
         bad_sum++;
   }
   CHECK(split > 10000, "most random triangles span faces");
   CHECK_EQ_I(bad_sum, 0);
   CHECK_EQ_I(bad_wind, 0);
   CHECK_EQ_I(bad_in, 0);
   CHECK_EQ_I(bad_rej, 0);
}

/* the fast path: three directions on one face need no split - that face's
 * clip returns the triangle itself (its own three vertices, bit for bit) and
 * every other face nothing */
TEST(a_triangle_on_one_face_is_drawn_as_it_is)
{
   int n, bad = 0;
   for (n = 0; n < 5000; n++) {
      int f = (int) ((frand() + 1.0f) * 3.0f) % 6, g, i, m;
      float r[3][3];
      unsigned rank[3] = { 1, 2, 3 };
      fxcf_pv poly[FXCF_MAXPOLY];
      for (i = 0; i < 3; i++)
         rdir_on(f, 1.01f, r[i]);
      if (fxcf_face(r[0]) != f || fxcf_face(r[1]) != f || fxcf_face(r[2]) != f)
         continue;
      for (g = 0; g < 6; g++) {
         m = fxcf_clip(g, r[0], r[1], r[2], rank, poly);
         if (g == f) {
            if (m != 3)
               bad++;
            else
               for (i = 0; i < 3; i++)
                  if (poly[i].l[i] != 1.0f || memcmp(poly[i].r, r[i], sizeof(r[i])))
                     bad++;
         }
         else if (m && fabs(area2(poly, m)) > 1e-9)
            bad++;
      }
   }
   CHECK_EQ_I(bad, 0);
}

/* the points a triangle's pieces put on edge (a, b): (weight of a, weight of
 * b, direction) - only those whose third weight is exactly 0 */
typedef struct { float la, lb, r[3]; } edgept;

static int
edge_points(const float *r0, const float *r1, const float *r2, const unsigned rank[3],
            int sa, int sb, edgept *out, int max)
{
   int f, m, i, n = 0;
   fxcf_pv poly[FXCF_MAXPOLY];
   int sc = 3 - sa - sb;
   for (f = 0; f < 6; f++) {
      if (fxcf_reject(f, r0, r1, r2))
         continue;
      m = fxcf_clip(f, r0, r1, r2, rank, poly);
      for (i = 0; i < m && n < max; i++)
         if (poly[i].l[sc] == 0.0f && poly[i].l[sa] != 1.0f && poly[i].l[sb] != 1.0f) {
            out[n].la = poly[i].l[sa];
            out[n].lb = poly[i].l[sb];
            memcpy(out[n].r, poly[i].r, sizeof(out[n].r));
            n++;
         }
   }
   return n;
}

static int
has_point(const edgept *set, int n, const edgept *p)
{
   int i;
   for (i = 0; i < n; i++)
      if (!memcmp(&set[i], p, sizeof(*p)))
         return 1;
   return 0;
}

/* Two triangles sharing edge AB - listing it either way round, at any slots -
 * cut it at the SAME BITS (fxcf_edge_point, rank order), so the pieces meet
 * without a crack or a double hit under additive blending. */
TEST(a_shared_edge_is_cut_at_the_same_bits_from_both_sides)
{
   int n, bad = 0, cut = 0;
   for (n = 0; n < 20000; n++) {
      float A[3], B[3], C[3], D[3];
      unsigned rk1[3], rk2[3], rk3[3];
      edgept p1[64], p2[64], p3[64];
      int n1, n2, n3, i;
      const unsigned ra = 40 + (n % 7), rb = 17 + (n % 5), rc = 99, rd = 5;
      rdir(A); rdir(B); rdir(C); rdir(D);
      if (fxcf_face(A) == fxcf_face(B))
         continue;
      /* T1 = (A, B, C); T2 = (B, A, D); T3 = (D, B, A): AB at slots 0-1, 1-0, 2-1 */
      rk1[0] = ra; rk1[1] = rb; rk1[2] = rc;
      rk2[0] = rb; rk2[1] = ra; rk2[2] = rd;
      rk3[0] = rd; rk3[1] = rb; rk3[2] = ra;
      n1 = edge_points(A, B, C, rk1, 0, 1, p1, 64);
      n2 = edge_points(B, A, D, rk2, 1, 0, p2, 64);
      n3 = edge_points(D, B, A, rk3, 2, 1, p3, 64);
      if (n1)
         cut++;
      for (i = 0; i < n1; i++)
         if (!has_point(p2, n2, &p1[i]) || !has_point(p3, n3, &p1[i]))
            bad++;
      for (i = 0; i < n2; i++)
         if (!has_point(p1, n1, &p2[i]))
            bad++;
      for (i = 0; i < n3; i++)
         if (!has_point(p1, n1, &p3[i]))
            bad++;
   }
   CHECK(cut > 5000, "edges across faces are cut");
   CHECK_EQ_I(bad, 0);
}

/* [0.1.94 review] The same shared edge reached through SEPARATE copies of its
 * vertices: glDrawArrays(GL_TRIANGLES) and immediate mode give each triangle
 * its own elements, so a consistently wound neighbour lists AB the other way
 * round at higher indices; Mesa's glArrayElement loopback does the same;
 * RETROGL_TNL_COMPACT's gather renumbers every chunk in first-use order; and
 * an edge can be shared by two draws. A and B carry the same values and
 * different element indices in each triangle; the cut must still be the same
 * bits (fxcf_first: the endpoints' values decide which end an edge is cut
 * from). The fork as integrated (43b2e84) ordered by the element index alone
 * and FAILS this: T2 cut AB from B, T1 from A - t against 1 - t
 * (tests/python/test_icd_cubeface_source.py builds this file over that
 * header and requires it). */
TEST(a_shared_edge_through_separate_vertex_copies_is_cut_at_the_same_bits)
{
   int n, bad = 0, cut = 0, pts = 0;
   for (n = 0; n < 20000; n++) {
      float A[3], B[3], C[3], D[3];
      edgept p1[64], p2[64], p3[64];
      int n1, n2, n3, i;
      /* T1 = (A, B, C) at elements 0, 1, 2; T2 = (B, A, D) at 3, 4, 5 (B's copy
       * before A's); T3 = (D, B, A) in another chunk or draw where B was used
       * first: 9, 2, 6 */
      const unsigned rk1[3] = { 0, 1, 2 }, rk2[3] = { 3, 4, 5 }, rk3[3] = { 9, 2, 6 };
      rdir(A); rdir(B); rdir(C); rdir(D);
      if (fxcf_face(A) == fxcf_face(B))
         continue;
      n1 = edge_points(A, B, C, rk1, 0, 1, p1, 64);
      n2 = edge_points(B, A, D, rk2, 1, 0, p2, 64);
      n3 = edge_points(D, B, A, rk3, 2, 1, p3, 64);
      if (n1)
         cut++;
      pts += n1;
      for (i = 0; i < n1; i++)
         if (!has_point(p2, n2, &p1[i]) || !has_point(p3, n3, &p1[i]))
            bad++;
      for (i = 0; i < n2; i++)
         if (!has_point(p1, n1, &p2[i]))
            bad++;
      for (i = 0; i < n3; i++)
         if (!has_point(p1, n1, &p3[i]))
            bad++;
   }
   printf("    (%d edges cut, %d cut points on them, %d mismatched)\n", cut, pts, bad);
   CHECK(cut > 5000, "edges across faces are cut");
   CHECK_EQ_I(bad, 0);
}

/* fxcf_first is a total order on the values: antisymmetric, the element
 * indices only for a full tie, and blind to which triangle asks. (Not built
 * with -DOLD_HEADER: the failing-first run over 43b2e84's header, which has no
 * fxcf_first.) */
#ifndef OLD_HEADER
TEST(the_edge_order_is_one_of_the_values_never_of_the_element_indices)
{
   int n, bad = 0;
   const float z[3] = { 0.0f, 0.0f, 0.0f }, nz[3] = { -0.0f, 0.0f, 0.0f };
   for (n = 0; n < 20000; n++) {
      float a[3], b[3];
      rdir(a); rdir(b);
      if (!memcmp(a, b, sizeof(a)))
         continue;
      if (fxcf_first(a, b, 0, 1) == fxcf_first(b, a, 1, 0))
         bad++;                                   /* both or neither first */
      if (fxcf_first(a, b, 0, 1) != fxcf_first(a, b, 7, 3))
         bad++;                                   /* the indices changed the answer */
   }
   CHECK_EQ_I(bad, 0);
   CHECK(fxcf_first(z, z, 2, 5) && !fxcf_first(z, z, 5, 2), "a full tie: the lower index");
   CHECK(fxcf_first(z, nz, 9, 1) != fxcf_first(nz, z, 1, 9), "+0 and -0 are ordered, both ways");
}
#endif

TEST(a_rejected_face_really_has_nothing)
{
   int n, bad = 0, rejected = 0;
   for (n = 0; n < 20000; n++) {
      float r[3][3];
      unsigned rank[3] = { 0, 1, 2 };
      fxcf_pv poly[FXCF_MAXPOLY];
      int f, i;
      for (i = 0; i < 3; i++)
         rdir(r[i]);
      for (f = 0; f < 6; f++)
         if (fxcf_reject(f, r[0], r[1], r[2])) {
            rejected++;
            if (fxcf_clip(f, r[0], r[1], r[2], rank, poly))
               bad++;
         }
   }
   CHECK(rejected > 20000, "most faces are rejected outright");
   CHECK_EQ_I(bad, 0);
}

TEST(the_draw_scale_is_one_over_the_largest_component)
{
   float v[6] = { 2, -8, 1, 0, 0, 0 };
   CHECK(fxcf_scale_of(v, 2, 3) == 0.125f, "1/8");
   CHECK(fxcf_scale_of(v, 0, 3) == 1.0f, "no directions: 1");
   CHECK(fxcf_scale_of(v + 3, 1, 3) == 1.0f, "zero directions: 1");
}

#define U_OFF FXCF_U_OFF
#define U_2D  FXCF_U_PLAIN
#define U_CB  FXCF_U_CUBE
#define U_X   FXCF_U_OTHER

TEST(the_cube_unit_is_found_only_where_the_binner_can_draw_it)
{
   CHECK_EQ_I(fxcf_cube_unit(U_CB, U_OFF, 0, 0, 1), 0);   /* DOOM 3: sky / reflection on unit 0 */
   CHECK_EQ_I(fxcf_cube_unit(U_CB, U_2D, 0, 0, 1), 0);    /* + a white x constant on unit 1 */
   CHECK_EQ_I(fxcf_cube_unit(U_2D, U_CB, 0, 0, 1), 1);
   CHECK_EQ_I(fxcf_cube_unit(U_OFF, U_CB, 0, 0, 1), 1);
   CHECK_EQ_I(fxcf_cube_unit(U_CB, U_CB, 0, 0, 1), -1);   /* two cubes: 36 face pairs, no */
   CHECK_EQ_I(fxcf_cube_unit(U_CB, U_X, 0, 0, 1), -1);
   CHECK_EQ_I(fxcf_cube_unit(U_X, U_CB, 0, 0, 1), -1);
   CHECK_EQ_I(fxcf_cube_unit(U_2D, U_CB, 0, 1, 1), -1);   /* a DOT3 combine is not a face draw */
   CHECK_EQ_I(fxcf_cube_unit(U_CB, U_2D, 1, 0, 1), -1);
   CHECK_EQ_I(fxcf_cube_unit(U_2D, U_2D, 0, 0, 1), -1);
   CHECK_EQ_I(fxcf_cube_unit(U_OFF, U_OFF, 0, 0, 1), -1);
   CHECK_EQ_I(fxcf_cube_unit(U_CB, U_2D, 0, 0, 0), -1);   /* one TMU: one unit only */
   CHECK_EQ_I(fxcf_cube_unit(U_CB, U_OFF, 0, 0, 0), 0);
}

#define GLZ   FXCF_GL_ZERO
#define GLO   FXCF_GL_ONE
#define SRCC  FXCF_GL_SRC_COLOR
#define SRCA  FXCF_GL_SRC_ALPHA
#define OMSA  FXCF_GL_ONE_MINUS_SRC_ALPHA
#define DSTA  FXCF_GL_DST_ALPHA
#define DSTC  FXCF_GL_DST_COLOR
#define ADD   FXCF_GL_FUNC_ADD
#define SUB   0x800Au                     /* GL_FUNC_SUBTRACT */

/* blend, (src, dst) for RGB and alpha, rgb/alpha writes, depth test/mask/func,
 * stencil writes */
static int
of(int blend, unsigned s, unsigned d, unsigned sa, unsigned da, int wrgb, int wa,
   int zt, int zm, unsigned zf, int sw)
{
   return fxcf_order_free(blend, ADD, ADD, s, d, sa, da, wrgb, wa, zt, zm, zf, sw);
}

TEST(the_faces_are_batched_only_when_the_order_of_triangles_cannot_matter)
{
   const unsigned EQ = FXCF_GL_EQUAL, LE = FXCF_GL_LEQUAL, LT = FXCF_GL_LESS,
                  AL = FXCF_GL_ALWAYS;
   /* DOOM 3's cube stages in demo1 (r03 section 1.5) */
   CHECK_EQ_I(of(1, GLO, GLO, GLO, GLO, 1, 1, 1, 0, EQ, 0), 1);    /* sky: blend add, EQUAL */
   CHECK_EQ_I(of(1, GLO, GLO, GLO, GLO, 1, 1, 1, 0, LE, 0), 1);    /* item shell: add, LEQUAL */
   CHECK_EQ_I(of(1, DSTA, GLO, DSTA, GLO, 1, 0, 1, 0, LE, 0), 1);  /* glass, alpha not written */
   CHECK_EQ_I(of(1, DSTA, GLO, DSTA, GLO, 1, 1, 1, 0, LE, 0), 0);  /* glass writing alpha: the
                                                                     * second fragment reads the
                                                                     * first's alpha */
   CHECK_EQ_I(of(1, SRCA, OMSA, SRCA, OMSA, 1, 1, 1, 0, LE, 0), 0);/* `blend blend`: ordered */
   CHECK_EQ_I(of(1, DSTC, GLZ, DSTC, GLZ, 1, 1, 1, 0, LE, 0), 1);  /* modulate */
   CHECK_EQ_I(of(1, GLZ, SRCC, GLZ, SRCA, 1, 1, 1, 0, LE, 0), 1);  /* modulate, other way */
   CHECK_EQ_I(of(1, DSTC, SRCC, DSTC, SRCC, 1, 1, 1, 0, LE, 0), 0);/* 2x modulate saturates */
   CHECK_EQ_I(of(1, SRCA, GLO, SRCA, GLO, 1, 1, 1, 0, LE, 0), 1);  /* additive with alpha */
   /* depth that changes under a blend: the nearer fragment blocks a later one */
   CHECK_EQ_I(of(1, GLO, GLO, GLO, GLO, 1, 1, 1, 1, LT, 0), 0);
   /* opaque: an ordering depth test with writes decides alone */
   CHECK_EQ_I(of(0, GLO, GLZ, GLO, GLZ, 1, 1, 1, 1, LT, 0), 1);
   CHECK_EQ_I(of(0, GLO, GLZ, GLO, GLZ, 1, 1, 1, 1, LE, 0), 1);
   CHECK_EQ_I(of(0, GLO, GLZ, GLO, GLZ, 1, 1, 1, 0, EQ, 0), 0);    /* last write wins */
   CHECK_EQ_I(of(0, GLO, GLZ, GLO, GLZ, 1, 1, 0, 0, LT, 0), 0);    /* no depth test */
   CHECK_EQ_I(of(0, GLO, GLZ, GLO, GLZ, 1, 1, 1, 1, AL, 0), 0);
   /* depth only */
   CHECK_EQ_I(of(0, GLO, GLZ, GLO, GLZ, 0, 0, 1, 1, LT, 0), 1);
   CHECK_EQ_I(of(0, GLO, GLZ, GLO, GLZ, 0, 0, 1, 1, AL, 0), 0);
   /* stencil writes always keep the order */
   CHECK_EQ_I(of(1, GLO, GLO, GLO, GLO, 1, 1, 1, 0, EQ, 1), 0);
   /* a subtracting blend equation keeps the order */
   CHECK_EQ_I(fxcf_order_free(1, SUB, ADD, GLO, GLO, GLO, GLO, 1, 1, 1, 0, EQ, 0), 0);
}

/* A split piece's depth comes from new vertices and may miss an earlier pass
 * of its surface by a few steps. [0.1.96] It is relaxed (LEQUAL
 * FXCF_SPLIT_BIAS nearer, depth writes off) under GL_EQUAL and GL_LEQUAL, and
 * a GL_LEQUAL draw that writes depth first draws the split triangle whole,
 * depth only (fxcf_prime) - unless an alpha test or stencil writes decide
 * which fragments write. 0.1.94/0.1.95 relaxed GL_EQUAL without depth writes
 * only: DOOM 3's post-process glass (GL_LEQUAL with depth writes, right after
 * its makealpha stage wrote the same depth) lost the reflection of its split
 * triangles - demo1 frame 1700 on .124. (Built with -DOLD_HEADER over
 * 43b2e84's header, the old three-argument rule is checked instead.) */
#ifdef OLD_HEADER
TEST(a_split_piece_is_relaxed_where_an_earlier_pass_holds_its_depth)
{
   CHECK_EQ_I(fxcf_relax(1, 0, FXCF_GL_EQUAL), 1);    /* DOOM 3's sky stage */
   CHECK_EQ_I(fxcf_relax(1, 1, FXCF_GL_EQUAL), 0);    /* the bias would be written */
   CHECK_EQ_I(fxcf_relax(1, 0, FXCF_GL_LEQUAL), 0);
   CHECK_EQ_I(fxcf_relax(0, 0, FXCF_GL_EQUAL), 0);
}
#else
/* the rule as 0.1.94/0.1.95 had it */
static int
old_relax(int depth_test, int depth_mask, unsigned depth_func)
{
   return depth_test && !depth_mask && depth_func == FXCF_GL_EQUAL;
}

TEST(a_split_piece_is_relaxed_where_an_earlier_pass_holds_its_depth)
{
   static const unsigned funcs[8] = {
      FXCF_GL_NEVER, FXCF_GL_LESS, FXCF_GL_EQUAL, FXCF_GL_LEQUAL,
      FXCF_GL_GREATER, FXCF_GL_NOTEQUAL, FXCF_GL_GEQUAL, FXCF_GL_ALWAYS
   };
   int t, m, f, a, st, changed = 0, bad_func = 0, bad_prime = 0, bad_change = 0;

   /* GL_EQUAL: relaxed with or without depth writes - a write under EQUAL
    * stores the value already there, so writes off is GL's own result */
   CHECK_EQ_I(fxcf_relax(1, 0, FXCF_GL_EQUAL, 0, 0), 1);   /* DOOM 3's sky stage */
   CHECK_EQ_I(fxcf_relax(1, 1, FXCF_GL_EQUAL, 0, 0), 1);
   CHECK_EQ_I(old_relax(1, 1, FXCF_GL_EQUAL), 0);          /* 0.1.95: the exact EQUAL */
   CHECK_EQ_I(fxcf_prime(1, 1, FXCF_GL_EQUAL, 0, 0), 0);   /* nothing to write */
   /* GL_LEQUAL without depth writes (a translucent pass): relaxed */
   CHECK_EQ_I(fxcf_relax(1, 0, FXCF_GL_LEQUAL, 0, 0), 1);
   CHECK_EQ_I(old_relax(1, 0, FXCF_GL_LEQUAL), 0);
   CHECK_EQ_I(fxcf_prime(1, 0, FXCF_GL_LEQUAL, 0, 0), 0);
   /* GL_LEQUAL with depth writes - DOOM 3's post-process glass: relaxed, the
    * split triangle drawn whole first, depth only */
   CHECK_EQ_I(fxcf_relax(1, 1, FXCF_GL_LEQUAL, 0, 0), 1);
   CHECK_EQ_I(fxcf_prime(1, 1, FXCF_GL_LEQUAL, 0, 0), 1);
   CHECK_EQ_I(old_relax(1, 1, FXCF_GL_LEQUAL), 0);         /* 0.1.95: the frame-1700 window */
   /* ... unless the alpha test or stencil writes decide which fragments
    * write: the exact test, as 0.1.95 */
   CHECK_EQ_I(fxcf_relax(1, 1, FXCF_GL_LEQUAL, 1, 0), 0);
   CHECK_EQ_I(fxcf_prime(1, 1, FXCF_GL_LEQUAL, 1, 0), 0);
   CHECK_EQ_I(fxcf_relax(1, 1, FXCF_GL_LEQUAL, 0, 1), 0);
   CHECK_EQ_I(fxcf_prime(1, 1, FXCF_GL_LEQUAL, 0, 1), 0);
   /* ... which do not matter while the draw writes no depth */
   CHECK_EQ_I(fxcf_relax(1, 0, FXCF_GL_LEQUAL, 1, 1), 1);
   CHECK_EQ_I(fxcf_relax(1, 0, FXCF_GL_EQUAL, 1, 1), 1);
   /* no depth test: nothing to relax */
   CHECK_EQ_I(fxcf_relax(0, 0, FXCF_GL_EQUAL, 0, 0), 0);
   CHECK_EQ_I(fxcf_relax(0, 1, FXCF_GL_LEQUAL, 0, 0), 0);
   CHECK_EQ_I(fxcf_prime(0, 1, FXCF_GL_LEQUAL, 0, 0), 0);

   /* every combination: only GL_EQUAL and GL_LEQUAL ever relax (GL_LESS
    * fails a pass of the same surface in GL too); a primed draw is always
    * relaxed and always GL_LEQUAL with depth writes; the rule differs from
    * 0.1.95's only in the three cases above */
   for (t = 0; t < 2; t++)
      for (m = 0; m < 2; m++)
         for (f = 0; f < 8; f++)
            for (a = 0; a < 2; a++)
               for (st = 0; st < 2; st++) {
                  const int r = fxcf_relax(t, m, funcs[f], a, st);
                  const int pr = fxcf_prime(t, m, funcs[f], a, st);
                  if (r && funcs[f] != FXCF_GL_EQUAL && funcs[f] != FXCF_GL_LEQUAL)
                     bad_func++;
                  if (pr && (!r || !t || !m || funcs[f] != FXCF_GL_LEQUAL))
                     bad_prime++;
                  if (r != old_relax(t, m, funcs[f])) {
                     changed++;
                     if (!(t && (funcs[f] == FXCF_GL_EQUAL || funcs[f] == FXCF_GL_LEQUAL) && r))
                        bad_change++;
                  }
               }
   /* EQUAL with writes x 4 (alpha x stencil), LEQUAL without writes x 4,
    * LEQUAL with writes x 1 (neither alpha test nor stencil writes) */
   CHECK(bad_func == 0, "only GL_EQUAL and GL_LEQUAL relax");
   CHECK(bad_prime == 0, "a primed draw is a relaxed GL_LEQUAL draw with depth writes");
   CHECK(bad_change == 0, "every change from 0.1.95 is a new relax of GL_EQUAL/GL_LEQUAL");
   CHECK_EQ_I(changed, 9);
}
#endif

/* fxvb.c fxChooseVertexState's source choice, as a model of the source text
 * (tests/python/test_icd_cubeface_source.py pins it): with unit 1 carried,
 * TMU0 (slot 0) <- unit 1 and TMU1 (slot 1) <- unit 0; else slot 0 <- unit 0 */
static void
vertex_state_sources(unsigned int units, unsigned int src[2], int *tmu0, int *tmu1)
{
   src[0] = (units & 0x2u) ? 1u : 0u;
   src[1] = (units & 0x2u) ? 0u : 1u;
   *tmu0 = (units & 0x3u) != 0;           /* SETUP_TMU0 */
   *tmu1 = (units & 0x3u) == 0x3u;        /* SETUP_TMU1 */
}

TEST(the_cube_coordinates_go_where_the_vertex_emit_puts_the_cubes_unit)
{
   /* r9 made fxChooseVertexState take the emitted units from fxdoom3.h
    * fxd3_emit_units(d3state); the binner takes its slot from the SAME
    * function (fxcube.c fxcfRenderStart) through fxcf_slot / fxcf_single, so
    * the face's (s_h, t_h, q) land in the slot whose TMU samples the face. */
   unsigned int enabled, src[2];
   int unit, tmu0, tmu1, n = 0;

   for (enabled = 1; enabled <= 3; enabled++)
      for (unit = 0; unit <= 1; unit++) {
         unsigned int units;
         int slot;
         if (!(enabled & (1u << unit)))
            continue;
         units = fxd3_emit_units(enabled, 0, 0);        /* a face draw: neither DOT3 state */
         vertex_state_sources(units, src, &tmu0, &tmu1);
         slot = fxcf_slot(units, unit);
         CHECK(slot == 0 || slot == 1, "a face draw's cube unit always has a slot");
         CHECK(src[slot] == (unsigned int) unit, "the slot fxChooseVertexState feeds from that unit");
         CHECK(slot == 0 ? tmu0 : tmu1, "and that slot is in the emitted layout");
         CHECK(fxcf_single(units, unit) == (units == (1u << unit)),
               "single = the cube's unit is the only one carried");
         if (!fxcf_single(units, unit))
            CHECK(src[1 - slot] == (unsigned int) (1 - unit), "the other slot is the other unit's");
         n++;
      }
   CHECK(n == 4, "all four layouts a face draw can have");
   /* DOOM 3's sky / reflection: the cube alone on unit 0 -> slot 0, both slots */
   CHECK_EQ_I(fxcf_slot(0x1u, 0), 0);
   CHECK(fxcf_single(0x1u, 0), "alone");
   /* a cube on unit 1 beside a 2D texture on unit 0: TMU0 samples it */
   CHECK_EQ_I(fxcf_slot(0x3u, 1), 0);
   CHECK_EQ_I(fxcf_slot(0x3u, 0), 1);
   /* a DOT3 emit never carries the cube (unit 1): no slot - the binner drops
    * such a state instead of writing a slot no TMU reads. The first 0.1.94
    * build's rule, slot = (tmu_source[0] == unit ? 0 : 1) with single read
    * from _EnabledUnits, would have written slot 1 here (tmu_source {0,1})
    * while the emit carried only TMU0 */
   CHECK_EQ_I(fxcf_slot(fxd3_emit_units(0x3u, 1, 0), 1), -1);
   CHECK_EQ_I(fxcf_slot(fxd3_emit_units(0x3u, 0, 1), 1), -1);
   CHECK_EQ_I(fxcf_slot(fxd3_emit_units(0x3u, 0, 1), 0), -1);
   vertex_state_sources(fxd3_emit_units(0x3u, 1, 0), src, &tmu0, &tmu1);
   CHECK((src[0] == 1u ? 0 : 1) == 1 && !tmu1, "the old rule's slot 1 is not in that layout");
   CHECK_EQ_I(fxcf_slot(0x3u, 2), -1);
   CHECK(!fxcf_single(0x0u, 0) && !fxcf_single(0x3u, 0), "nothing carried / both carried");
}

/* A paletted cube (GL_COLOR_INDEX faces): its hidden faces carry the indices
 * but not the cube's palette - glColorTableEXT on the cube target reaches the
 * cube object only - so with the shared palette off a face draw would sample
 * each face's own, empty table (black). fxcf_palette_ok keeps such a draw out
 * of the binner (dropped, counted, as under skip); 6639574 had no such test and
 * drew it. tests/python/test_icd_cubeface_real_driver.py runs the real
 * classification over a GL_COLOR_INDEX8 cube both ways. */
TEST(a_paletted_cube_is_drawn_face_by_face_only_under_the_shared_palette)
{
   int paletted, shared;
   for (paletted = 0; paletted <= 1; paletted++)
      for (shared = 0; shared <= 1; shared++) {
         const int old = 1;   /* 6639574: no palette test, every complete cube drawn */
         const int want = !paletted || shared;
         CHECK_EQ_I(fxcf_palette_ok(paletted, shared), want);
         if (paletted && !shared)
            CHECK(old != want, "the case the guard changes: drawn black before");
         else
            CHECK(old == want, "every other case unchanged");
      }
}

MUNIT_MAIN("ICD 0.1.94 RETROGL_CUBEMAP=face (fxcube.h)", {
   RUN(header_under_test);
   RUN(face_is_its_own_word_and_skip_stays_the_default);
   RUN(the_face_is_fxcm_selects_major_axis);
   RUN(the_planes_bound_each_face_and_are_shared_across_each_boundary);
   RUN(the_projective_coordinates_are_table_3_21);
   RUN(the_per_pixel_divide_is_gls_perspective_correct_lookup);
   RUN(the_split_is_an_exact_partition_by_face);
   RUN(a_triangle_on_one_face_is_drawn_as_it_is);
   RUN(a_shared_edge_is_cut_at_the_same_bits_from_both_sides);
   RUN(a_shared_edge_through_separate_vertex_copies_is_cut_at_the_same_bits);
#ifndef OLD_HEADER
   RUN(the_edge_order_is_one_of_the_values_never_of_the_element_indices);
#endif
   RUN(a_rejected_face_really_has_nothing);
   RUN(the_draw_scale_is_one_over_the_largest_component);
   RUN(the_cube_unit_is_found_only_where_the_binner_can_draw_it);
   RUN(the_faces_are_batched_only_when_the_order_of_triangles_cannot_matter);
   RUN(a_split_piece_is_relaxed_where_an_earlier_pass_holds_its_depth);
   RUN(the_cube_coordinates_go_where_the_vertex_emit_puts_the_cubes_unit);
   RUN(a_paletted_cube_is_drawn_face_by_face_only_under_the_shared_palette);
})
