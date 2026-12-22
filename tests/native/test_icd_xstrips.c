/* test_icd_xstrips.c
 *
 * ICD 0.1.105 candidate: RETROGL_STRIPS' EXACT rule, the switch's new default
 * (clean-room lane, 2026-12-21; fork retro3dfx-gl branch retro3dfx-0105-xstrips,
 * src/mesa/drivers/glide/fxstrip.h fxstrip_select + fxstrip_build_exact; the
 * hooks are fxtris.c fx_render_triangles_elts_batched, fxsetup.c
 * fxDoom3ReadSwitches, fxapi.c and fxdrv.h).
 *
 * 0.1.102's strips (fxstrip_build, still RETROGL_STRIPS=2..64) hand the chip's
 * triangle setup the list's triangles with their vertices in another ORDER.
 * MAME's Voodoo setup computes from the FIRST vertex it holds, 86Box's from the
 * top one after a sort by y, and on .124 7 pixels of a 32-bit Quake III frame
 * moved by 2 LSB (vcr-kmd/evidence/perf_1220/ubcolor). The exact rule sends
 * only FANS whose triangles are the list's own triples (pivot, the previous
 * triangle's third vertex, a new one), cut at a y tie or an area in doubt.
 * This test runs the ICD's own builder and checks the draw under every model of
 * the chip's strip/fan unit that the emulators and the Voodoo2 spec (r1.16,
 * 5.69-5.70) allow:
 *
 *   SHIFT       MAME voodoo_2.cpp: a strip shifts its three slots, a fan keeps
 *               slot 0 ("only the last 2 get modified"); the setup does not
 *               sort and computes from slot 0; the cull ping-pong runs for
 *               strips only. 3dfx's C model of the VSA-100 (retro-3dfx CSIM
 *               GO.C) fills its slots and runs its ping-pong the same way.
 *   SHIFT_SORT  SHIFT's slots and ping-pong, a setup that sorts by y.
 *   REFLECT     86Box vid_voodoo_reg.c / vid_voodoo_setup.c: a strip replaces
 *               the oldest slot, a fan the second oldest (every odd fan
 *               triangle arrives with its last two vertices swapped); the setup
 *               sorts by y; the ping-pong toggles after every triangle, fans
 *               too.
 *   HYBRID      REFLECT's slots and ping-pong, SHIFT's unsorted setup.
 * (SHIFT's slots with REFLECT's ping-pong is not a model: under it every odd
 * triangle of a culled Glide fan is culled the wrong way round, and the ICD
 * draws every GL_POLYGON as a Glide fan with the chip culling - Quake II's
 * world, which is GL_POLYGONs, draws whole on .124.)
 *
 * A sorting setup is modelled as order-dependent whenever two of the three y
 * TIE after a snap to 1/16 (truncating, or rounding) or without one: its tie
 * break follows the slots. The setup "key" of a triangle is what the model's
 * arithmetic depends on: slot 0 and the other two as a set for an unsorted
 * setup - MAME's arithmetic, where swapping the last two negates every
 * numerator and the divisor alike, exactly - and the sorted triple for a
 * sorting one (the ordered triple on a tie). The C model is neither: its
 * setup (CSIM SETUP.C sstTriangleSetup) sorts by y for the edges and the
 * start values but takes the area, the culls and the gradients from the slots
 * as held, so swapping its last two changes its result. It needs no key: its
 * slots are SHIFT's, under which every fan triangle must be the list's own
 * triple with no flip (compare), so it is handed exactly the list's input,
 * whatever its arithmetic. Exactness rests on identical slots, not on order
 * independence, and HYBRID's key holds for MAME's arithmetic only.
 * The effective cull sign is the sign of the presented triangle's area on the
 * snapped coordinates, flipped by the ping-pong.
 *
 * Asserted for the runs fxstrip_build_exact returns:
 *  - coverage: expanded back, the runs give every input triangle once, at its
 *    position, as the SAME ORDERED TRIPLE under SHIFT, and as the same triple or
 *    its last two swapped under REFLECT - the same vertex set either way;
 *  - the draw: under each model and snap, every triangle's key and effective
 *    cull sign equal the list path's - for targeted lists and for seeded random
 *    lists with ties, repeated indices, collinear and sliver triangles, mixed
 *    windings, rotated and reversed fan orders, strip orders, and NaN,
 *    infinite and huge coordinates;
 *  - the rule: a y tie (two vertices within 1/8 pixel) ends a fan before the
 *    tied triangle, which begins the next run; the same fan without the tie is
 *    one fan; a first triangle is exempt (it is sent as the list sends it);
 *    no fan triangle is one Glide drops under the cull mode the builder is
 *    told (judged by Glide's own float arithmetic and sign-bit test, written
 *    out here as glide_drops: a list's dropped back face costs no bytes, a
 *    fan's would be sent), whichever triangle of the fan it is, the first
 *    included - and with culling off the rule is the same as without it;
 *    a repeated index, a collinear or sliver triangle, a NaN, infinite or huge
 *    coordinate never enters a fan; every fan triangle's area keeps one
 *    nonzero sign under all 64 corner snaps of its six coordinates by 1/16
 *    (the area is affine in each coordinate, so the corners bound the box),
 *    and the relative margin FXSTRIP_AREA_REL is what refuses a triangle
 *    whose single-precision area clears the snap bound while a 1/16 snap
 *    zeroes it (one inside 2048x1536);
 *  - the limits: a fan has at least FXSTRIP_EXACT_MIN triangles and at most
 *    max_count vertices, a list run at most max_count / 3 triangles, no more
 *    indices than 3n and no more runs than n, no strip run ever; a list with
 *    no fan in it is ONE list run holding the input itself;
 *  - the checker has teeth: 0.1.102's builder fails it on a patch grid under
 *    SHIFT (the order) and with a y tie under REFLECT;
 *  - RETROGL_STRIPS (fxstrip_select): unset, empty, blank and "exact" are the
 *    exact rule; every value 0.1.102 read keeps its meaning (0 or an off word:
 *    the list path; 1 or an on word: 0.1.102's builder at FXSTRIP_MIN_DEFAULT;
 *    2..64: that many; anything else: the list path with known = 0); inside
 *    DOOM 3 it is the list path whatever the value.
 *
 * TRUE SOURCE: the pinned copy tests/native/fxstrip_exact_pin.h, the branch's
 * fxstrip.h byte for byte (tests/python/test_icd_xstrips_source.py). The
 * clone's fxstrip.h is not included: the clone is on another branch, whose
 * fxstrip.h has no exact rule.
 */
#include "munit.h"
#include <math.h>
#include <string.h>
#include <stdlib.h>

#include "fxdoom3_pin.h"
#include "fxstrip_exact_pin.h"

#define MAXT   1024
#define MAXV   4096
#define STRIDE 5      /* floats a vertex: x, y and three more, as a GrVertex has */

static float g_v[MAXV * STRIDE];
static int g_nv;
static unsigned g_tri[3 * MAXT];
static unsigned g_out[3 * MAXT];
static fxstrip_run g_runs[MAXT];
static int g_cull = FXSTRIP_CULL_DISABLE;   /* the cull mode check_exact tells the builder */

#define VX(i) g_v[(size_t) (i) * STRIDE]
#define VY(i) g_v[(size_t) (i) * STRIDE + 1]

static void reset_verts(void)
{
   int i;
   for (i = 0; i < MAXV * STRIDE; i++)
      g_v[i] = 12345.0f;          /* what the builder must never read as a position */
   g_nv = 0;
}

static unsigned vert(float x, float y)
{
   VX(g_nv) = x;
   VY(g_nv) = y;
   return (unsigned) g_nv++;
}

static void put(unsigned *tri, int t, unsigned a, unsigned b, unsigned c)
{
   tri[3 * t] = a; tri[3 * t + 1] = b; tri[3 * t + 2] = c;
}

/* ---- the chip models ---------------------------------------------------- */

enum { M_SHIFT, M_SHIFT_SORT, M_REFLECT, M_HYBRID, M_N };
static const char *const model_name[M_N] = {
   "SHIFT (MAME)", "SHIFT slots + sorted setup", "REFLECT (86Box)", "REFLECT slots + unsorted setup"
};
static int model_ages(int m)  { return m == M_REFLECT || m == M_HYBRID; }
static int model_sorts(int m) { return m == M_SHIFT_SORT || m == M_REFLECT; }

enum { SNAP_NONE, SNAP_FLOOR, SNAP_ROUND, SNAP_N };

typedef struct { unsigned v[3]; int flip, k, kind; } pres;
static pres g_pres[MAXT];

/* how model m hands the runs' triangles to the setup -> how many */
static int present(int m, const unsigned *out, const fxstrip_run *runs, int nr)
{
   int r, o = 0, np = 0;
   for (r = 0; r < nr; r++) {
      const int kind = runs[r].strip;
      if (kind == FXSTRIP_RUN_LIST) {
         int i;
         for (i = 0; i < runs[r].count; i++, o += 3) {
            pres *p = &g_pres[np++];
            p->v[0] = out[o]; p->v[1] = out[o + 1]; p->v[2] = out[o + 2];
            p->flip = 0; p->k = 0; p->kind = kind;
         }
      } else {
         const unsigned *s = out + o;
         const int fan = kind == FXSTRIP_RUN_FAN;
         unsigned slot[3];
         int age[3], next = 3, k;
         slot[0] = s[0]; slot[1] = s[1]; slot[2] = s[2];
         age[0] = 0; age[1] = 1; age[2] = 2;
         for (k = 0; k + 2 < runs[r].count; k++) {
            pres *p;
            if (k > 0) {
               const unsigned nv = s[k + 2];
               if (!model_ages(m)) {
                  if (!fan)
                     slot[0] = slot[1];
                  slot[1] = slot[2];
                  slot[2] = nv;
               } else {
                  int i, lo = 0, hi = 0, pick;
                  for (i = 1; i < 3; i++) {
                     if (age[i] < age[lo]) lo = i;
                     if (age[i] > age[hi]) hi = i;
                  }
                  pick = fan ? 3 - lo - hi : lo;   /* fan: the second oldest; strip: the oldest */
                  slot[pick] = nv;
                  age[pick] = next++;
               }
            }
            p = &g_pres[np++];
            p->v[0] = slot[0]; p->v[1] = slot[1]; p->v[2] = slot[2];
            p->flip = model_ages(m) ? (k & 1) : (!fan && (k & 1));
            p->k = k; p->kind = kind;
         }
         o += runs[r].count;
      }
   }
   return np;
}

static double snapd(float v, int snap)
{
   if (snap == SNAP_FLOOR) return floor((double) v * 16.0) / 16.0;
   if (snap == SNAP_ROUND) return floor((double) v * 16.0 + 0.5) / 16.0;
   return (double) v;
}

static int area_sign(const unsigned *t, int snap)
{
   const double ax = snapd(VX(t[0]), snap), ay = snapd(VY(t[0]), snap);
   const double bx = snapd(VX(t[1]), snap), by = snapd(VY(t[1]), snap);
   const double cx = snapd(VX(t[2]), snap), cy = snapd(VY(t[2]), snap);
   const double area = (ax - bx) * (by - cy) - (bx - cx) * (ay - by);
   return area > 0.0 ? 1 : area < 0.0 ? -1 : 0;
}

/* 1 when Glide, holding GrCullMode_t `cull`, drops triangle t from a list:
 * its float area dxAB * dyBC - dxBC * dyAB is zero, or its sign bit agrees
 * with cull << 31 (GR_CULL_NEGATIVE = 1 drops a negative area,
 * GR_CULL_POSITIVE = 2, whose shift wraps to 0, a positive one) - gxdraw.c
 * _grTriCull's test, written out here independently of the builder */
static int glide_drops(const unsigned *t, int cull)
{
   union { float f; unsigned u; } j;
   const unsigned culltest = (unsigned) cull << 31;
   const float dxAB = VX(t[0]) - VX(t[1]), dxBC = VX(t[1]) - VX(t[2]);
   const float dyAB = VY(t[0]) - VY(t[1]), dyBC = VY(t[1]) - VY(t[2]);
   j.f = dxAB * dyBC - dxBC * dyAB;
   if ((j.u & 0x7fffffffu) == 0)
      return 1;
   return cull != 0 && !((j.u ^ culltest) & 0x80000000u);
}

/* what model m's setup arithmetic depends on (see the header) */
static void setup_key(int m, const unsigned *t, int snap, unsigned key[4])
{
   if (!model_sorts(m)) {
      key[0] = t[0];
      key[1] = t[1] < t[2] ? t[1] : t[2];
      key[2] = t[1] < t[2] ? t[2] : t[1];
      key[3] = 0;
   } else {
      const double y0 = snapd(VY(t[0]), snap), y1 = snapd(VY(t[1]), snap),
                   y2 = snapd(VY(t[2]), snap);
      if (y0 == y1 || y1 == y2 || y2 == y0) {   /* the slots break the tie */
         key[0] = t[0]; key[1] = t[1]; key[2] = t[2]; key[3] = 1;
      } else {
         double y[3];
         unsigned v[3];
         int i, j;
         y[0] = y0; y[1] = y1; y[2] = y2;
         v[0] = t[0]; v[1] = t[1]; v[2] = t[2];
         for (i = 0; i < 3; i++)
            for (j = i + 1; j < 3; j++)
               if (y[j] < y[i]) {
                  double ty = y[i]; unsigned tv = v[i];
                  y[i] = y[j]; v[i] = v[j]; y[j] = ty; v[j] = tv;
               }
         key[0] = v[0]; key[1] = v[1]; key[2] = v[2]; key[3] = 2;
      }
   }
}

typedef struct { int keys, culls, coverage; } mism;

/* present the runs under model m and compare each triangle with the list
 * path's (the input triangle at that position, set up alone, no ping-pong) */
static mism compare(int m, int snap, const unsigned *tri, int n,
                    const unsigned *out, const fxstrip_run *runs, int nr)
{
   mism mm = {0, 0, 0};
   int i, np = present(m, out, runs, nr);
   if (np != n) {
      mm.coverage = 1 + abs(np - n);
      return mm;
   }
   for (i = 0; i < n; i++) {
      const unsigned *in = tri + 3 * i;
      const pres *p = &g_pres[i];
      unsigned ka[4], kb[4];
      int same = p->v[0] == in[0] && p->v[1] == in[1] && p->v[2] == in[2];
      int swapped = p->v[0] == in[0] && p->v[1] == in[2] && p->v[2] == in[1];
      if (!same && !swapped
          && !(p->kind == FXSTRIP_RUN_STRIP)) {   /* a strip may rotate (0.1.102) */
         mm.coverage++;
         continue;
      }
      if (m == M_SHIFT && p->kind == FXSTRIP_RUN_FAN && !same)
         mm.coverage++;                        /* SHIFT hands a fan the list's own triples */
      if (same && !p->flip)
         continue;                             /* the list path's triangle exactly */
      setup_key(m, p->v, snap, ka);
      setup_key(m, in, snap, kb);
      if (memcmp(ka, kb, sizeof(ka)))
         mm.keys++;
      {
         const int sp = area_sign(p->v, snap) * (p->flip ? -1 : 1);
         const int si = area_sign(in, snap);
         if (sp != si || !si)
            mm.culls++;
      }
   }
   return mm;
}

/* ---- the builder, run and checked ------------------------------------- */

typedef struct { int nr, nout, fans, fan_tris, lists; unsigned long ties, areas, culls; } bstats;

static int inrange(float f)
{
   return isfinite(f) && fabsf(f) < 1048576.0f;
}

/* the area keeps one nonzero sign over the whole +-1/16 box of its six
 * coordinates (it is affine in each, so the 64 corners bound it) */
static int sign_holds_under_snap(const unsigned *t)
{
   int c, s0 = 0;
   for (c = 0; c < 64; c++) {
      double x[3], y[3], area;
      int i, s;
      for (i = 0; i < 3; i++) {
         x[i] = (double) VX(t[i]) + ((c >> (2 * i)) & 1 ? 0.0625 : -0.0625);
         y[i] = (double) VY(t[i]) + ((c >> (2 * i + 1)) & 1 ? 0.0625 : -0.0625);
      }
      area = (x[0] - x[1]) * (y[1] - y[2]) - (x[1] - x[2]) * (y[0] - y[1]);
      s = area > 0.0 ? 1 : area < 0.0 ? -1 : 0;
      if (!s || (s0 && s != s0))
         return 0;
      s0 = s;
   }
   return 1;
}

/* build with the exact rule and assert everything the header lists that does
 * not need a model; then every model and snap must draw the list */
static bstats check_exact(const unsigned *tri, int n, int max_count)
{
   bstats st;
   int r, o = 0, m, snap, eff = max_count < 3 ? 3 : max_count > 0xffff ? 0xffff : max_count;
   memset(&st, 0, sizeof(st));
   st.nr = fxstrip_build_exact(tri, n, g_v, STRIDE, g_cull, max_count, g_out, &st.nout, g_runs,
                               &st.ties, &st.areas, &st.culls);
   CHECK(st.nr >= 0 && st.nr <= n, "no more runs than triangles");
   CHECK(st.nout <= 3 * n, "no more indices than the list had");
   for (r = 0; r < st.nr; r++) {
      const fxstrip_run *run = &g_runs[r];
      CHECK(run->strip == FXSTRIP_RUN_LIST || run->strip == FXSTRIP_RUN_FAN,
            "the exact rule sends lists and fans, never a strip");
      CHECK(run->count >= 1, "no empty run");
      if (run->strip == FXSTRIP_RUN_FAN) {
         const unsigned *s = g_out + o;
         int k;
         CHECK(run->count >= FXSTRIP_EXACT_MIN + 2, "a fan has at least FXSTRIP_EXACT_MIN triangles");
         CHECK((int) run->count <= eff, "a fan holds at most max_count vertices");
         st.fans++;
         st.fan_tris += run->count - 2;
         for (k = 0; k + 2 < run->count; k++) {
            unsigned t[3];
            t[0] = s[0]; t[1] = s[k + 1]; t[2] = s[k + 2];
            CHECK(t[0] != t[1] && t[1] != t[2] && t[2] != t[0],
                  "a fan triangle has three different indices");
            CHECK(inrange(VX(t[0])) && inrange(VY(t[0])) && inrange(VX(t[1]))
                  && inrange(VY(t[1])) && inrange(VX(t[2])) && inrange(VY(t[2])),
                  "a fan triangle's coordinates are finite and under 2^20");
            CHECK(sign_holds_under_snap(t), "a fan triangle's area keeps its sign under any 1/16 snap");
            CHECK(!glide_drops(t, g_cull), "no fan triangle is one Glide drops under the cull mode");
            if (k > 0) {
               CHECK(fabsf(VY(t[0]) - VY(t[1])) > 0.125f && fabsf(VY(t[1]) - VY(t[2])) > 0.125f
                     && fabsf(VY(t[2]) - VY(t[0])) > 0.125f,
                     "a continuing fan triangle has no two vertices within 1/8 in y");
            }
         }
         o += run->count;
      } else {
         st.lists++;
         CHECK(3 * (int) run->count <= eff, "a list run holds at most max_count / 3 triangles");
         o += 3 * run->count;
      }
   }
   CHECK_EQ_I(o, st.nout);
   for (m = 0; m < M_N; m++)
      for (snap = 0; snap < SNAP_N; snap++) {
         const mism mm = compare(m, snap, tri, n, g_out, g_runs, st.nr);
         if (mm.coverage || mm.keys || mm.culls) {
            printf("    %s, snap %d: %d coverage, %d setup and %d cull mismatches\n",
                   model_name[m], snap, mm.coverage, mm.keys, mm.culls);
            CHECK(0, "under every model and snap the runs draw what the list draws");
            return st;
         }
      }
   return st;
}

/* a convex ring of k vertices around (cx, cy), radius rad, angles chosen so no
 * two are within `gap` in y; -> the index of the first (the rest follow) */
static unsigned ring(int k, float cx, float cy, float rad, int ccw)
{
   unsigned first = (unsigned) g_nv;
   int i;
   for (i = 0; i < k; i++) {
      /* angles from -80 to +80 degrees on one side: y strictly increasing */
      const double a = (-80.0 + 160.0 * i / (k - 1)) * 3.14159265358979 / 180.0;
      vert(cx + (float) (rad * cos(a)) * (ccw ? 1.0f : -1.0f), cy + (float) (rad * sin(a)));
   }
   return first;
}

/* a fan of the list's own triples over pivot p and the vertices v0..v(k-1):
 * (p, v0, v1), (p, v1, v2), ... -> triangles written */
static int fan_list(unsigned *tri, int t, unsigned p, unsigned v0, int k)
{
   int i;
   for (i = 0; i + 1 < k; i++)
      put(tri, t++, p, v0 + i, v0 + i + 1);
   return t;
}

/* ---- the tests ---------------------------------------------------------- */

TEST(the_switch_reads_unset_as_exact_and_every_old_value_as_before) {
   static const struct { const char *e; int sel, min, known; } tab[] = {
      { NULL,      FXSTRIP_SEL_EXACT, FXSTRIP_EXACT_MIN, 1 },
      { "",        FXSTRIP_SEL_EXACT, FXSTRIP_EXACT_MIN, 1 },
      { "  \t ",   FXSTRIP_SEL_EXACT, FXSTRIP_EXACT_MIN, 1 },
      { "exact",   FXSTRIP_SEL_EXACT, FXSTRIP_EXACT_MIN, 1 },
      { " EXACT ", FXSTRIP_SEL_EXACT, FXSTRIP_EXACT_MIN, 1 },
      { "Exact",   FXSTRIP_SEL_EXACT, FXSTRIP_EXACT_MIN, 1 },
      { "0",       FXSTRIP_SEL_OFF,   0, 1 },
      { " 0 ",     FXSTRIP_SEL_OFF,   0, 1 },
      { "off",     FXSTRIP_SEL_OFF,   0, 1 },
      { "NO",      FXSTRIP_SEL_OFF,   0, 1 },
      { "false",   FXSTRIP_SEL_OFF,   0, 1 },
      { "1",       FXSTRIP_SEL_OLD,   FXSTRIP_MIN_DEFAULT, 1 },
      { "on",      FXSTRIP_SEL_OLD,   FXSTRIP_MIN_DEFAULT, 1 },
      { "Yes",     FXSTRIP_SEL_OLD,   FXSTRIP_MIN_DEFAULT, 1 },
      { "true",    FXSTRIP_SEL_OLD,   FXSTRIP_MIN_DEFAULT, 1 },
      { "2",       FXSTRIP_SEL_OLD,   2, 1 },
      { " 2\t",    FXSTRIP_SEL_OLD,   2, 1 },
      { "3",       FXSTRIP_SEL_OLD,   3, 1 },
      { "64",      FXSTRIP_SEL_OLD,   64, 1 },
      { "65",      FXSTRIP_SEL_OFF,   0, 0 },
      { "0002",    FXSTRIP_SEL_OFF,   0, 0 },
      { "2x",      FXSTRIP_SEL_OFF,   0, 0 },
      { "exactly", FXSTRIP_SEL_OFF,   0, 0 },
      { "fans",    FXSTRIP_SEL_OFF,   0, 0 },
      { "-1",      FXSTRIP_SEL_OFF,   0, 0 },
   };
   unsigned i;
   for (i = 0; i < sizeof(tab) / sizeof(tab[0]); i++) {
      int min = -7, known = -7;
      const int sel = fxstrip_select(tab[i].e, 0, &min, &known);
      if (sel != tab[i].sel || min != tab[i].min || known != tab[i].known) {
         printf("    RETROGL_STRIPS=%s%s%s -> sel %d min %d known %d, want %d %d %d\n",
                tab[i].e ? "\"" : "", tab[i].e ? tab[i].e : "(unset)", tab[i].e ? "\"" : "",
                sel, min, known, tab[i].sel, tab[i].min, tab[i].known);
         CHECK(0, "fxstrip_select reads RETROGL_STRIPS as the table says");
      }
      /* every value 0.1.102 read keeps its meaning: the old builder's length */
      if (tab[i].sel != FXSTRIP_SEL_EXACT) {
         int k2 = -7;
         CHECK_EQ_I(fxstrip_mode(tab[i].e, &k2), min);
         CHECK_EQ_I(k2, known);
      }
   }
   CHECK_EQ_I(fxstrip_select(NULL, 0, NULL, NULL), FXSTRIP_SEL_EXACT);   /* NULL outs are fine */
   CHECK_EQ_I(FXSTRIP_EXACT_MIN, 2);
   CHECK(FXSTRIP_SEL_OFF == 0, "off is 0: fxstrip_min == 0 is the list path, as in 0.1.102");
}

TEST(inside_doom3_the_switch_is_the_list_path_whatever_the_value) {
   static const char *const vals[] = { NULL, "", "exact", "1", "on", "2", "64", "0", "junk" };
   unsigned i;
   for (i = 0; i < sizeof(vals) / sizeof(vals[0]); i++) {
      int min = -7, known = -7, kn2 = -7;
      CHECK_EQ_I(fxstrip_select(vals[i], 1, &min, &known), FXSTRIP_SEL_OFF);
      CHECK_EQ_I(min, 0);
      fxstrip_select(vals[i], 0, NULL, &kn2);
      CHECK_EQ_I(known, kn2);   /* what the value was is still reported */
   }
}

TEST(a_fan_of_the_lists_own_triples_is_one_fan) {
   unsigned p, v0;
   int n;
   bstats st;
   reset_verts();
   p = vert(100.0f, 300.0f);
   v0 = ring(12, 100.0f, 300.0f, 150.0f, 1);
   n = fan_list(g_tri, 0, p, v0, 12);
   st = check_exact(g_tri, n, 768);
   CHECK_EQ_I(n, 11);
   CHECK_EQ_I(st.nr, 1);
   CHECK_EQ_I(st.fans, 1);
   CHECK_EQ_I(st.fan_tris, 11);
   CHECK_EQ_I(st.nout, 13);
   CHECK_EQ_U(g_out[0], p);
   CHECK_EQ_U(g_out[1], v0);
   CHECK_EQ_U(g_out[12], v0 + 11);
   CHECK_EQ_U(st.ties + st.areas, 0);
   /* the other winding is a fan as well */
   reset_verts();
   p = vert(100.0f, 300.0f);
   v0 = ring(12, 100.0f, 300.0f, 150.0f, 0);
   n = fan_list(g_tri, 0, p, v0, 12);
   st = check_exact(g_tri, n, 768);
   CHECK_EQ_I(st.fans, 1);
   CHECK_EQ_I(st.fan_tris, 11);
   printf("    11-triangle fan: %d indices for %d triangles (a list: %d)\n", st.nout, n, 3 * n);
}

TEST(a_y_tie_ends_the_fan_before_the_tied_triangle) {
   static const float gaps[] = { 0.0f, 0.0625f, 0.125f, -0.125f };
   unsigned i;
   for (i = 0; i < sizeof(gaps) / sizeof(gaps[0]); i++) {
      unsigned p, v0;
      int n;
      bstats st;
      reset_verts();
      p = vert(100.0f, 300.0f);
      v0 = ring(10, 100.0f, 300.0f, 150.0f, 1);
      VY(v0 + 6) = VY(v0 + 5) + gaps[i];   /* triangle 5 is (p, v5, v6): v5 and v6 tie */
      n = fan_list(g_tri, 0, p, v0, 10);
      st = check_exact(g_tri, n, 768);
      CHECK_EQ_I(n, 9);
      CHECK_EQ_I(st.nr, 2);
      CHECK_EQ_I(st.fans, 2);
      CHECK_EQ_U(st.ties, 1);
      CHECK_EQ_U(st.areas, 0);
      CHECK_EQ_U(g_runs[0].strip, FXSTRIP_RUN_FAN);
      CHECK_EQ_U(g_runs[0].count, 5 + 2);    /* triangles 0..4 */
      CHECK_EQ_U(g_runs[1].strip, FXSTRIP_RUN_FAN);
      CHECK_EQ_U(g_runs[1].count, 4 + 2);    /* the tied triangle 5 begins it: 5..8 */
      CHECK_EQ_U(g_out[7], p);
      CHECK_EQ_U(g_out[8], v0 + 5);
      CHECK_EQ_U(g_out[9], v0 + 6);
   }
}

TEST(just_past_the_tie_window_the_fan_continues) {
   unsigned p, v0;
   int n;
   bstats st;
   reset_verts();
   p = vert(100.0f, 300.0f);
   v0 = ring(10, 100.0f, 300.0f, 150.0f, 1);
   VY(v0 + 6) = nextafterf(VY(v0 + 5) + 0.125f, 1e9f);
   if (!(VY(v0 + 6) - VY(v0 + 5) > 0.125f))   /* the float sum may round: step once more */
      VY(v0 + 6) = nextafterf(VY(v0 + 6), 1e9f);
   n = fan_list(g_tri, 0, p, v0, 10);
   st = check_exact(g_tri, n, 768);
   CHECK_EQ_I(st.fans, 1);
   CHECK_EQ_I(st.fan_tris, 9);
   CHECK_EQ_U(st.ties, 0);
}

TEST(a_first_triangle_may_tie_it_is_sent_as_the_list_sends_it) {
   unsigned p, v0;
   int n;
   bstats st;
   reset_verts();
   p = vert(100.0f, 300.0f);
   v0 = ring(8, 100.0f, 300.0f, 150.0f, 1);
   VY(v0) = VY(p);                           /* triangle 0 is (p, v0, v1): p and v0 tie */
   n = fan_list(g_tri, 0, p, v0, 8);
   st = check_exact(g_tri, n, 768);
   CHECK_EQ_I(st.fans, 1);
   CHECK_EQ_I(st.fan_tris, 7);
   CHECK_EQ_U(st.ties, 0);
   /* a tie in the SECOND triangle is a cut, though: (p, v1, v2) with v1, v2 tied */
   VY(v0) = VY(p) + 40.0f;
   VY(v0 + 2) = VY(v0 + 1);
   VY(v0 + 3) = VY(v0 + 2) + 20.0f;
   st = check_exact(g_tri, n, 768);
   CHECK_EQ_U(st.ties, 1);
   CHECK_EQ_I(g_runs[0].strip, FXSTRIP_RUN_LIST);   /* one triangle: not a fan */
   CHECK_EQ_I(g_runs[0].count, 1);
}

TEST(other_orders_are_never_chained) {
   int n = 0, t;
   bstats st;
   unsigned a, b, c, d, e, f;
   reset_verts();
   a = vert(10.0f, 10.0f); b = vert(60.0f, 20.0f); c = vert(30.0f, 70.0f);
   d = vert(90.0f, 95.0f); e = vert(5.0f, 130.0f); f = vert(70.0f, 160.0f);
   put(g_tri, n++, a, b, c); put(g_tri, n++, c, b, d);    /* GL strip order */
   put(g_tri, n++, a, b, c); put(g_tri, n++, b, d, c);    /* a strip's odd triangle, rotated */
   put(g_tri, n++, a, b, c); put(g_tri, n++, c, d, a);    /* the fan quad's 2nd triangle rotated */
   put(g_tri, n++, a, c, b); put(g_tri, n++, a, d, c);    /* a fan the other way round */
   put(g_tri, n++, a, b, c); put(g_tri, n++, a, d, e);    /* the pivot, but not the last vertex */
   put(g_tri, n++, b, c, d); put(g_tri, n++, e, d, f);    /* the last vertex, not the pivot */
   st = check_exact(g_tri, n, 768);
   CHECK_EQ_I(st.fans, 0);
   CHECK_EQ_I(st.nr, 1);
   CHECK_EQ_I(st.nout, 3 * n);
   CHECK(!memcmp(g_out, g_tri, sizeof(unsigned) * 3 * n), "the list itself, in its order");
   /* and the one order that is a fan: (a, b, c), (a, c, d) */
   n = 0;
   put(g_tri, n++, a, b, c); put(g_tri, n++, a, c, d);
   st = check_exact(g_tri, n, 768);
   CHECK_EQ_I(st.fans, 1);
   CHECK_EQ_I(st.nout, 4);
   {
      const unsigned want[4] = { a, b, c, d };
      for (t = 0; t < 4; t++)
         CHECK_EQ_U(g_out[t], want[t]);
   }
}

TEST(repeats_collinear_slivers_and_bad_numbers_never_enter_a_fan) {
   unsigned p, v0;
   int n, which;
   for (which = 0; which < 9; which++) {
      bstats st;
      reset_verts();
      p = vert(200.0f, 300.0f);
      v0 = ring(8, 200.0f, 300.0f, 150.0f, 1);
      n = fan_list(g_tri, 0, p, v0, 8);
      /* spoil triangle 3, (p, v3, v4) */
      switch (which) {
      case 0: g_tri[3 * 3 + 2] = p; break;                       /* (p, v3, p) */
      case 1: g_tri[3 * 3 + 2] = v0 + 3; break;                  /* (p, v3, v3) */
      case 2: VX(v0 + 4) = 2 * VX(v0 + 3) - VX(p);               /* collinear with p, v3 */
              VY(v0 + 4) = 2 * VY(v0 + 3) - VY(p); break;
      case 3: VX(v0 + 4) = VX(v0 + 3) + (VX(v0 + 3) - VX(p)) * 0.5f + 0.001f;   /* a sliver */
              VY(v0 + 4) = VY(v0 + 3) + (VY(v0 + 3) - VY(p)) * 0.5f; break;
      case 4: VX(v0 + 4) = NAN; break;
      case 5: VY(v0 + 4) = INFINITY; break;
      case 6: VX(v0 + 4) = -INFINITY; break;
      case 7: VY(v0 + 4) = 2.0e6f; break;                         /* past 2^20 */
      case 8: VX(p) = NAN; break;                                 /* the pivot: no fan at all */
      }
      st = check_exact(g_tri, n, 768);
      if (which == 8) {
         CHECK_EQ_I(st.fans, 0);
         CHECK_EQ_I(st.nr, 1);
      } else {
         CHECK(st.areas >= 1, "the spoilt triangle is refused for its area or indices");
         /* triangles 0..2 and the far side: 4..6, or 5..6 when v4 itself is bad
          * (it is in triangles 3 and 4) */
         CHECK_EQ_I(st.fan_tris, which < 4 ? 3 + 3 : 3 + 2);
      }
   }
}

/* [xstrips3] FXSTRIP_AREA_REL is load-bearing. The snap bound
 * 2e (|dxAB| + |dyAB| + |dxBC| + |dyBC|) + 8e^2 is exact arithmetic's, and
 * fxstrip_area_ok works in single precision, where products past 2^19 are
 * rounded to 1/16 or coarser. A host search (2026-12-21) found triangles on
 * the 1/16 grid inside 2048x1536 whose float area clears the snap bound while
 * a 1/16 snap of the coordinates zeroes it (5 in 400 M targeted tries; none
 * inside 640x480, 1024x768 or 1600x1200 in 20 M each); only the relative
 * margin refuses them. (p, z, w) is one of the five. */
TEST(an_area_only_the_relative_margin_puts_in_doubt_ends_the_fan) {
   unsigned p, x, y, z, w, t2[3];
   float dxAB, dxBC, dyAB, dyBC, pp, qq, area, tol_snap;
   bstats st;
   reset_verts();
   p = vert(58.8125f, 33.625f);
   x = vert(1000.0f, 100.0f);
   y = vert(900.0f, 400.0f);
   z = vert(724.125f, 570.0f);
   w = vert(1870.875f, 1495.125f);
   put(g_tri, 0, p, x, y);
   put(g_tri, 1, p, y, z);
   put(g_tri, 2, p, z, w);
   t2[0] = p; t2[1] = z; t2[2] = w;
   dxAB = VX(p) - VX(z); dxBC = VX(z) - VX(w); dyAB = VY(p) - VY(z); dyBC = VY(z) - VY(w);
   pp = dxAB * dyBC;
   qq = dxBC * dyAB;
   area = pp - qq;
   tol_snap = 2.0f * FXSTRIP_SNAP * (fabsf(dxAB) + fabsf(dyAB) + fabsf(dxBC) + fabsf(dyBC))
            + 8.0f * FXSTRIP_SNAP * FXSTRIP_SNAP;
   CHECK(fabsf(area) > tol_snap, "its float area clears the snap bound alone");
   CHECK(!sign_holds_under_snap(t2), "yet a 1/16 snap of its coordinates zeroes or flips it");
   CHECK_EQ_I(fxstrip_area_ok(g_v, STRIDE, t2), 0);
   /* (p, x, y) and (p, y, z) are a clear fan; (p, z, w) ends it for its area */
   st = check_exact(g_tri, 3, 768);
   CHECK_EQ_I(st.fans, 1);
   CHECK_EQ_I(st.fan_tris, 2);
   CHECK_EQ_I(st.lists, 1);
   CHECK_EQ_I((int) st.areas, 1);
   CHECK_EQ_I((int) st.ties, 0);
}

TEST(long_fans_and_lists_are_cut_at_max_count) {
   unsigned p, v0;
   int n, r;
   bstats st;
   reset_verts();
   p = vert(300.0f, 900.0f);
   v0 = ring(302, 300.0f, 900.0f, 800.0f, 1);
   n = fan_list(g_tri, 0, p, v0, 302);
   CHECK_EQ_I(n, 301);
   st = check_exact(g_tri, n, 0xffff);
   CHECK_EQ_I(st.fans, 1);
   CHECK_EQ_I(g_runs[0].count, 303);
   st = check_exact(g_tri, n, 10);
   CHECK(st.fans >= 301 / 8, "cut every 8 triangles");
   for (r = 0; r < st.nr; r++)
      CHECK(g_runs[r].count <= 10, "no run past max_count");
   st = check_exact(g_tri, n, 3);            /* room for no fan */
   CHECK_EQ_I(st.fans, 0);
   st = check_exact(g_tri, n, 1);            /* below 3 is 3 */
   CHECK_EQ_I(st.fans, 0);
   CHECK_EQ_I(st.nr, n);
   /* a list run is cut at max_count / 3 triangles */
   reset_verts();
   for (n = 0; n < 40; n++)
      put(g_tri, n, vert(n * 10.0f, 0.0f), vert(n * 10.0f + 5.0f, 9.0f), vert(n * 10.0f + 1.0f, 20.0f));
   st = check_exact(g_tri, n, 9);
   CHECK_EQ_I(st.nr, 14);                    /* 13 runs of 3 and one of 1 */
   CHECK_EQ_I(st.fans, 0);
}

TEST(a_list_with_no_fan_in_it_is_one_list_run_the_input_itself) {
   int t, n = 200;
   bstats st;
   reset_verts();
   for (t = 0; t < n; t++)
      put(g_tri, t, vert(t * 3.0f, 1.0f), vert(t * 3.0f + 2.0f, 40.0f), vert(t * 3.0f + 0.5f, 77.0f));
   st = check_exact(g_tri, n, 768);
   CHECK_EQ_I(st.nr, 1);
   CHECK_EQ_I(st.lists, 1);
   CHECK_EQ_I(g_runs[0].count, n);
   CHECK_EQ_I(st.nout, 3 * n);
   CHECK(!memcmp(g_out, g_tri, sizeof(unsigned) * 3 * n), "the same indices in the same order");
}

/* reflect vertex v across the line through a and b */
static void reflect(unsigned v, unsigned a, unsigned b)
{
   const double dx = VX(b) - VX(a), dy = VY(b) - VY(a);
   const double u = ((VX(v) - VX(a)) * dx + (VY(v) - VY(a)) * dy) / (dx * dx + dy * dy);
   const double px = VX(a) + u * dx, py = VY(a) + u * dy;
   VX(v) = (float) (2.0 * px - VX(v));
   VY(v) = (float) (2.0 * py - VY(v));
}

TEST(a_triangle_glide_culls_never_enters_a_fan) {
   int ccw;
   CHECK_EQ_I(FXSTRIP_CULL_DISABLE, 0);    /* Glide's GrCullMode_t values (glide.h) */
   CHECK_EQ_I(FXSTRIP_CULL_NEGATIVE, 1);
   CHECK_EQ_I(FXSTRIP_CULL_POSITIVE, 2);
   CHECK(fxstrip_culled(-1, FXSTRIP_CULL_NEGATIVE) && !fxstrip_culled(1, FXSTRIP_CULL_NEGATIVE),
         "GR_CULL_NEGATIVE drops a negative area");
   CHECK(fxstrip_culled(1, FXSTRIP_CULL_POSITIVE) && !fxstrip_culled(-1, FXSTRIP_CULL_POSITIVE),
         "GR_CULL_POSITIVE drops a positive area");
   CHECK(!fxstrip_culled(1, FXSTRIP_CULL_DISABLE) && !fxstrip_culled(-1, FXSTRIP_CULL_DISABLE),
         "with culling off nothing is dropped");
   for (ccw = 0; ccw < 2; ccw++) {
      unsigned p, v0;
      int n, s, drop, keep;
      bstats st;
      /* a whole fan: one facing */
      reset_verts();
      p = vert(100.0f, 300.0f);
      v0 = ring(12, 100.0f, 300.0f, 150.0f, ccw);
      n = fan_list(g_tri, 0, p, v0, 12);
      s = area_sign(g_tri, SNAP_NONE);
      CHECK(s != 0, "the ring's triangles have an area");
      drop = s < 0 ? FXSTRIP_CULL_NEGATIVE : FXSTRIP_CULL_POSITIVE;
      keep = s < 0 ? FXSTRIP_CULL_POSITIVE : FXSTRIP_CULL_NEGATIVE;
      CHECK(glide_drops(g_tri, drop) && !glide_drops(g_tri, keep), "the oracle agrees with the sign");
      g_cull = keep;
      st = check_exact(g_tri, n, 768);
      CHECK_EQ_I(st.fans, 1);
      CHECK_EQ_I(st.fan_tris, 11);
      CHECK_EQ_U(st.culls, 0);
      g_cull = drop;                             /* every triangle a back face Glide drops */
      st = check_exact(g_tri, n, 768);
      CHECK_EQ_I(st.fans, 0);
      CHECK_EQ_I(st.nr, 1);                      /* the list itself, which Glide culls for free */
      CHECK(!memcmp(g_out, g_tri, sizeof(unsigned) * 3 * n), "the input, in its order");
      CHECK_EQ_U(st.culls, (unsigned long) (n - 1));   /* each triangle that had a next one */
      /* a fan whose FIRST triangle faces the other way: v0 reflected across p-v1 */
      reset_verts();
      p = vert(100.0f, 300.0f);
      v0 = ring(10, 100.0f, 300.0f, 150.0f, ccw);
      reflect(v0, p, v0 + 1);
      n = fan_list(g_tri, 0, p, v0, 10);
      CHECK_EQ_I(n, 9);
      CHECK(area_sign(g_tri, SNAP_NONE) == -s && area_sign(g_tri + 3, SNAP_NONE) == s,
            "triangle 0 faces the other way, triangles 1.. as before");
      g_cull = FXSTRIP_CULL_DISABLE;             /* culling off: one fan, as without the rule */
      st = check_exact(g_tri, n, 768);
      CHECK_EQ_I(st.fans, 1);
      CHECK_EQ_I(st.fan_tris, 9);
      CHECK_EQ_U(st.culls, 0);
      g_cull = s < 0 ? FXSTRIP_CULL_POSITIVE : FXSTRIP_CULL_NEGATIVE;   /* drops triangle 0 only */
      st = check_exact(g_tri, n, 768);
      CHECK_EQ_I(st.nr, 2);
      CHECK_EQ_U(g_runs[0].strip, FXSTRIP_RUN_LIST);
      CHECK_EQ_U(g_runs[0].count, 1);            /* triangle 0, which Glide drops */
      CHECK_EQ_U(g_runs[1].strip, FXSTRIP_RUN_FAN);
      CHECK_EQ_U(g_runs[1].count, 8 + 2);        /* triangles 1..8 */
      CHECK_EQ_U(st.culls, 1);
      g_cull = drop;                             /* drops triangles 1..8: no fan at all */
      st = check_exact(g_tri, n, 768);
      CHECK_EQ_I(st.fans, 0);
      CHECK_EQ_I(st.nr, 1);
      CHECK_EQ_U(st.culls, 8);                   /* triangle 0 refused at 1, then 1..7 */
   }
   g_cull = FXSTRIP_CULL_DISABLE;
}

/* seeded random lists of everything above, mixed */
static unsigned g_seed;
static unsigned rnd(void)
{
   g_seed ^= g_seed << 13; g_seed ^= g_seed >> 17; g_seed ^= g_seed << 5;
   return g_seed;
}
static float rpos(void)
{
   if (rnd() % 4 == 0)
      return (float) (rnd() % 64);            /* coarse: plenty of exact ties */
   return (float) (rnd() % 64000) / 100.0f;
}
static unsigned rvert(void)
{
   if (g_nv > 4 && rnd() % 6 == 0)
      return rnd() % (unsigned) g_nv;         /* an old vertex again */
   if (rnd() % 97 == 0) {
      static const float bad[] = { NAN, INFINITY, -INFINITY, 3.0e6f, -2.0e7f };
      const unsigned v = vert(rpos(), rpos());
      g_v[v * STRIDE + (rnd() & 1)] = bad[rnd() % 5];
      return v;
   }
   return vert(rpos(), rpos());
}

static int random_list(unsigned *tri, int want)
{
   int n = 0;
   while (n < want) {
      const unsigned kind = rnd() % 8;
      if (kind <= 2) {                         /* a fan, often spoilt */
         const unsigned p = rvert();
         unsigned prev = rvert();
         int k, len = 1 + (int) (rnd() % 12);
         for (k = 0; k < len && n < want; k++) {
            unsigned nv = rvert();
            const unsigned twist = rnd() % 20;
            if (twist == 0)
               VY(nv) = VY(prev) + (float) (rnd() % 3) * 0.0625f;   /* a tie */
            else if (twist == 1)
               VY(nv) = VY(p) - (float) (rnd() % 3) * 0.0625f;
            else if (twist == 2 && nv != p && prev != p) {           /* collinear */
               VX(nv) = 2 * VX(prev) - VX(p);
               VY(nv) = 2 * VY(prev) - VY(p);
            } else if (twist == 3)
               nv = prev;
            put(tri, n++, p, prev, nv);
            prev = nv;
         }
      } else if (kind == 3) {                  /* a strip in GL order */
         unsigned a = rvert(), b = rvert();
         int k, len = 2 + (int) (rnd() % 8);
         for (k = 0; k < len && n < want; k++) {
            const unsigned c = rvert();
            if (k & 1) put(tri, n++, b, a, c); else put(tri, n++, a, b, c);
            a = b; b = c;
         }
      } else if (kind == 4 && n > 0) {         /* the last triangle again, rotated or reversed */
         const unsigned *l = tri + 3 * (n - 1);
         if (rnd() & 1) put(tri, n, l[1], l[2], l[0]); else put(tri, n, l[0], l[2], l[1]);
         n++;
      } else if (kind == 5 && n > 0) {         /* the pivot again with an unrelated edge */
         put(tri, n, tri[3 * (n - 1)], rvert(), rvert());
         n++;
      } else {                                 /* anything */
         put(tri, n++, rvert(), rvert(), rvert());
      }
   }
   return n;
}

TEST(random_lists_draw_as_the_list_under_every_model) {
   int s, c, fans[3] = {0, 0, 0}, fan_tris[3] = {0, 0, 0}, tris = 0;
   unsigned long ties = 0, areas = 0, culls[3] = {0, 0, 0};
   static const int caps[] = { 768, 768, 768, 10, 7, 3 };
   static const char *const cname[3] = { "GR_CULL_DISABLE", "GR_CULL_NEGATIVE", "GR_CULL_POSITIVE" };
   for (s = 1; s <= 600 && !munit_fails; s++) {
      int n;
      g_seed = 0x9e3779b9u * (unsigned) s;
      reset_verts();
      n = random_list(g_tri, 1 + (int) (rnd() % 256));
      tris += n;
      for (c = 0; c < 3 && !munit_fails; c++) {   /* the same list under each cull mode */
         bstats st;
         g_cull = c;
         st = check_exact(g_tri, n, caps[s % 6]);
         fans[c] += st.fans; fan_tris[c] += st.fan_tris; culls[c] += st.culls;
         if (c == 0) {
            ties += st.ties; areas += st.areas;
         }
      }
   }
   g_cull = FXSTRIP_CULL_DISABLE;
   printf("    600 lists, %d triangles: %d in %d fan(s); %lu fan(s) cut at a tie, %lu at an area\n",
          tris, fan_tris[0], fans[0], ties, areas);
   for (c = 1; c < 3; c++)
      printf("    under %s: %d in %d fan(s), %lu cut at a triangle Glide drops\n",
             cname[c], fan_tris[c], fans[c], culls[c]);
   CHECK(fans[0] > 100 && ties > 20 && areas > 20, "the random lists exercise fans, ties and areas");
   CHECK_EQ_U(culls[0], 0);
   CHECK(culls[1] > 20 && culls[2] > 20 && fans[1] > 20 && fans[2] > 20,
         "both cull modes refuse back faces and still leave fans");
}

TEST(the_checker_catches_0102s_strips) {
   /* a patch grid cut corner to corner, (a, c, b), (b, c, d): 0.1.102 chains it */
   int r, c, n = 0, w = 9;
   bstats st;
   mism mm;
   reset_verts();
   for (r = 0; r < 3; r++)
      for (c = 0; c < w; c++)
         vert(c * 20.0f + (r & 1) * 3.0f, r * 25.0f + c * 1.5f);
   for (r = 0; r < 2; r++)
      for (c = 0; c + 1 < w; c++) {
         const unsigned a = (unsigned) (r * w + c), b = a + 1, cc = a + (unsigned) w, d = cc + 1;
         put(g_tri, n++, a, cc, b);
         put(g_tri, n++, b, cc, d);
      }
   st.nr = fxstrip_build(g_tri, n, 2, 768, g_out, &st.nout, g_runs);
   CHECK(st.nr < n, "0.1.102 makes strips of the grid");
   mm = compare(M_SHIFT, SNAP_NONE, g_tri, n, g_out, g_runs, st.nr);
   CHECK(mm.keys > 0, "under SHIFT a strip's triangles start from other vertices than the list's");
   /* with a y tie in the grid, REFLECT sees a different tie break */
   VY(1) = VY(9);
   mm = compare(M_REFLECT, SNAP_NONE, g_tri, n, g_out, g_runs, st.nr);
   CHECK(mm.keys > 0, "under REFLECT a tied strip triangle sorts another way");
   /* and the exact rule on the same grid sends the list */
   (void) check_exact(g_tri, n, 768);
   CHECK_EQ_I(g_runs[0].strip, FXSTRIP_RUN_LIST);
}

MUNIT_MAIN("icd_xstrips (fxstrip_exact_pin.h)", {
   RUN(the_switch_reads_unset_as_exact_and_every_old_value_as_before);
   RUN(inside_doom3_the_switch_is_the_list_path_whatever_the_value);
   RUN(a_fan_of_the_lists_own_triples_is_one_fan);
   RUN(a_y_tie_ends_the_fan_before_the_tied_triangle);
   RUN(just_past_the_tie_window_the_fan_continues);
   RUN(a_first_triangle_may_tie_it_is_sent_as_the_list_sends_it);
   RUN(other_orders_are_never_chained);
   RUN(repeats_collinear_slivers_and_bad_numbers_never_enter_a_fan);
   RUN(an_area_only_the_relative_margin_puts_in_doubt_ends_the_fan);
   RUN(long_fans_and_lists_are_cut_at_max_count);
   RUN(a_list_with_no_fan_in_it_is_one_list_run_the_input_itself);
   RUN(a_triangle_glide_culls_never_enters_a_fan);
   RUN(random_lists_draw_as_the_list_under_every_model);
   RUN(the_checker_catches_0102s_strips);
})
