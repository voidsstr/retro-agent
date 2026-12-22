/* fxstrip.h - [retro3dfx 0.1.102 candidate] RETROGL_STRIPS: send an indexed
 * GL_TRIANGLES list as Glide triangle strips wherever its triangles chain.
 *
 * WHY: on the V5 6000 an independent triangle costs Glide three vertices and a
 * packet header - 112 bytes with RtCW's two-texture vertex, and a copy loop per
 * vertex in the C triangle setup - while a strip triangle costs one vertex once
 * the strip has started (glidelab tris measures both, vcr-kmd/evidence/
 * perf_1220/tris). Quake III engine content is laid out for this: its curved
 * patches emit each grid row in an order that chains as one strip, and the map
 * compiler orders planar faces the same way. The ICD sends those lists as
 * GR_TRIANGLES and the chain is lost.
 *
 * WHAT IS KEPT, EXACTLY (tests/native/test_icd_strips.c checks every point):
 * - every input triangle is drawn once, as the same three vertices the same
 *   way round. A strip's triangle i is (s[i], s[i+1], s[i+2]) for even i and
 *   (s[i+1], s[i], s[i+2]) for odd i - the rule OpenGL and Glide both use - and
 *   is a ROTATION of the input triangle: only the vertex it starts from may
 *   differ, which a smooth-shaded triangle does not show (the caller sends
 *   flat-shaded draws as before);
 * - the order: a strip is a run of CONSECUTIVE input triangles and the runs
 *   keep their order, so blending and equal-depth passes draw as before;
 * - nothing else is decided here: culling and clipping stay where they were.
 *
 * Pure index arithmetic: no Mesa, no Glide, no Win32, so a host test compiles
 * this file as it is (with fxdoom3.h before it, for fxstrip_mode's words).
 * Written for this ICD (no code from any engine or driver).
 *
 * [retro3dfx 0.1.105 candidate] The builder above is NOT exact on the chip
 * (see THE EXACT RULE at the end of this file): it stays for A/B behind
 * RETROGL_STRIPS=2..64, and the default is fxstrip_build_exact.
 */
#ifndef FXSTRIP_H
#define FXSTRIP_H

#define FXSTRIP_NONE 0xffffffffu

/* The shortest chain sent as a strip when RETROGL_STRIPS is an on word.
 * Provisional until glidelab tris has priced a strip against a list on the
 * V5 6000; RETROGL_STRIPS=<n> sets it per run. */
#define FXSTRIP_MIN_DEFAULT 4
#define FXSTRIP_MIN_MAX     64

/* RETROGL_STRIPS -> 0 (off) or the shortest chain sent as a strip:
 *   unset, 0, off, no, false   - off (0.1.101's lists)
 *   1, on, yes, true           - FXSTRIP_MIN_DEFAULT
 *   2 .. 64                    - that many triangles
 * Anything else is off, with *known = 0 (fxdm_offon's rule: an opt-in switch
 * never turns on by accident). Needs fxdoom3.h (fxdm_offon) first.
 * [0.1.105 candidate] This is 0.1.102's reading. The ICD reads RETROGL_STRIPS
 * through fxstrip_select (below), which takes unset, empty and "exact" to the
 * exact rule before it asks this function about any other value. */
static __inline int
fxstrip_mode(const char *e, int *known)
{
   const char *d = e;

   while (d && (*d == ' ' || *d == '\t'))   /* blanks around it are ignored, as fxdm_word does */
      d++;
   if (d && *d >= '0' && *d <= '9') {
      int v = 0, i;
      for (i = 0; d[i] >= '0' && d[i] <= '9'; i++)
         v = i < 3 ? v * 10 + (d[i] - '0') : FXSTRIP_MIN_MAX + 1;
      while (d[i] == ' ' || d[i] == '\t')
         i++;
      if (!d[i] && v <= FXSTRIP_MIN_MAX) {
         if (known)
            *known = 1;
         return v == 1 ? FXSTRIP_MIN_DEFAULT : v;   /* 0 is off */
      }
      if (known)
         *known = 0;
      return 0;
   }
   return fxdm_offon(e, known) == FXDM_ON ? FXSTRIP_MIN_DEFAULT : 0;
}

typedef struct {
   unsigned short strip;   /* 1: a strip of `count` vertices; 0: `count` independent triangles;
                            * 2: a fan of `count` vertices (FXSTRIP_RUN_*, 0.1.105 candidate) */
   unsigned short count;
} fxstrip_run;

/* The vertex that completes triangle t (three indices) after the directed edge
 * a -> b, when t has that edge as one of its rotations; FXSTRIP_NONE when not. */
static __inline unsigned
fxstrip_next(const unsigned *t, unsigned a, unsigned b)
{
   if (t[0] == a && t[1] == b)
      return t[2];
   if (t[1] == a && t[2] == b)
      return t[0];
   if (t[2] == a && t[0] == b)
      return t[1];
   return FXSTRIP_NONE;
}

/* How many of the n triangles at tri (three indices each) chain into one strip
 * when the first is started at rotation rot (0..2): at least 1. */
static __inline int
fxstrip_len(const unsigned *tri, int n, int rot)
{
   unsigned p = tri[(rot + 1) % 3], q = tri[(rot + 2) % 3];
   int len = 1;
   while (len < n) {
      /* strip triangle `len`: (p, q, w) when even, (q, p, w) when odd */
      const unsigned w = (len & 1) ? fxstrip_next(tri + 3 * len, q, p)
                                   : fxstrip_next(tri + 3 * len, p, q);
      if (w == FXSTRIP_NONE)
         break;
      p = q;
      q = w;
      len++;
   }
   return len;
}

/* Cut n triangles (tri: 3n indices) into runs, in order: a chain of at least
 * min_len triangles (min_len >= 2) becomes a strip run of chain + 2 vertices,
 * anything shorter goes into a run of independent triangles (3 indices each).
 * out receives the runs' indices back to back (at most 3n entries), runs the
 * runs (at most n); *nout the number of indices written. A run holds at most
 * max_count entries of its own kind's count (triangles or strip vertices) -
 * pass the largest count the caller can send in one call (a strip that would
 * pass it is cut and goes on as a new strip). Returns the number of runs. */
static int
fxstrip_build(const unsigned *tri, int n, int min_len, int max_count,
              unsigned *out, int *nout, fxstrip_run *runs)
{
   int t = 0, o = 0, nr = 0;

   if (min_len < 2)
      min_len = 2;
   if (max_count > 0xffff)
      max_count = 0xffff;
   while (t < n) {
      const unsigned *t0 = tri + 3 * t;
      int rot, best = 1, best_rot = 0;
      /* the longest chain from here; a strip of best triangles has best + 2
       * vertices, and a call can carry max_count */
      for (rot = 0; rot < 3; rot++) {
         int len = fxstrip_len(t0, n - t, rot);
         if (len > max_count - 2)
            len = max_count - 2;
         if (len > best) {
            best = len;
            best_rot = rot;
         }
      }
      if (best >= min_len) {
         unsigned p = t0[(best_rot + 1) % 3], q = t0[(best_rot + 2) % 3];
         int i;
         out[o++] = t0[best_rot];
         out[o++] = p;
         out[o++] = q;
         for (i = 1; i < best; i++) {
            const unsigned w = (i & 1) ? fxstrip_next(t0 + 3 * i, q, p)
                                       : fxstrip_next(t0 + 3 * i, p, q);
            out[o++] = w;
            p = q;
            q = w;
         }
         runs[nr].strip = 1;
         runs[nr].count = (unsigned short) (best + 2);
         nr++;
         t += best;
      } else {
         if (!nr || runs[nr - 1].strip || runs[nr - 1].count >= max_count) {
            runs[nr].strip = 0;
            runs[nr].count = 0;
            nr++;
         }
         out[o++] = t0[0];
         out[o++] = t0[1];
         out[o++] = t0[2];
         runs[nr - 1].count++;
         t++;
      }
   }
   *nout = o;
   return nr;
}

/* =====================================================================
 * [retro3dfx 0.1.105 candidate] THE EXACT RULE - RETROGL_STRIPS' default.
 *
 * WHY: 0.1.102's strips save Glide most of a list's vertex traffic -
 * RETROGL_STRIPS=2 was +1.2 % in Quake III and +2.3 % in RtCW at
 * 1024x768x16, +4.6 % in RtCW at 640x480 (retro-agent vcr-kmd/evidence/
 * perf_1220/ubcolor) - but its pictures are not the list's: 7 pixels of a
 * 32-bit Quake III frame differ by 2 LSB. A strip gives the chip's triangle
 * setup the same three vertices in another ORDER, and the setup's arithmetic
 * can depend on the order:
 *  - MAME (src/devices/video/voodoo_2.cpp, setup_and_draw_triangle) does not
 *    sort: the FIRST vertex it holds is the reference of every start value
 *    and gradient. A strip shifts its slots (0 <- 1 <- 2 <- new), so strip
 *    triangle k is (s[k], s[k+1], s[k+2]): an odd one starts from the vertex
 *    a consistently wound list triangle has second.
 *  - 86Box (src/video/vid_voodoo_setup.c, voodoo_triangle_setup) sorts the
 *    three by y and computes from the top one, so only a y TIE lets the order
 *    matter; it replaces the oldest slot (strip) or the second oldest (fan)
 *    and toggles the cull ping-pong after every triangle.
 *  - 3dfx's own C model of the VSA-100 (retro-3dfx, 3dfx Driver Code/H5/CSIM,
 *    read for guidance only) sorts the three by y for the edges and the
 *    start values (SETUP.C sstTriangleSetup), but computes the area, the
 *    culls and the gradients from the slots as held (dAB = v0 - v1,
 *    dBC = v1 - v2), so its result depends on the slot order - a swap of
 *    the last two included. A fan keeps v[0] and is never ping-ponged (GO.C).
 * They disagree, and how the VSA-100 orders its slots is unmeasured
 * (retro-3dfx FINDINGS, 2026-12-20). No ROTATION of a triangle is therefore
 * known to be exact, and the default sends no strip.
 *
 * WHAT EVERY MODEL DRAWS EXACTLY: a FAN whose triangles are the list's own
 * triples. A fan keeps its first vertex and moves the other two (Voodoo2
 * spec r1.16, 5.70: "only the last 2 get modified"). For list triangles
 * (p, a, b), (p, b, c), (p, c, d) ... MAME and the C model see exactly the
 * list's triples in the list's slots (and do not ping-pong a fan): the same
 * input, so the same result, whatever their arithmetic. 86Box sees every odd
 * one with its last two vertices swapped and ping-pongs its cull back - the
 * same three vertices, so the same y sort, so the same setup, unless two of
 * them tie in y. So exactness rests on identical slots (and 86Box's sort),
 * not on order independence: 86Box's slots would be exact under MAME's
 * arithmetic too (with the first vertex held, swapping the other two only
 * swaps each pair of products, so every numerator and the divisor change
 * sign together, exactly), but not under the C model's.
 * The first triangle of a fan reaches the setup through the same begin /
 * draw / draw as a list triangle (Glide's list packet begins at every third
 * vertex, gxdraw.c _grDrawTriangleList). A strip is never order-preserving:
 * for its odd triangle to be the list's own triple, two consecutive list
 * triangles would run their shared edge the same way - opposite windings,
 * which the strip's ping-pong then culls the wrong way.
 *
 * So fxstrip_build_exact sends consecutive list triangles as ONE
 * GR_TRIANGLE_FAN only when:
 *  - each is (pivot, the previous one's third vertex, a new one), in the
 *    list's own order - the order the setup sees is the list's;
 *  - no two vertices of a continuing triangle are within FXSTRIP_YTIE (1/8
 *    pixel, twice the setup's 1/16 snap) in y - the tie rule;
 *  - every triangle of the fan has three different indices and an area
 *    clearly away from zero (fxstrip_area_ok), so Glide's software cull of
 *    the list (gxdraw.c _grTriCullTest) and the chip's cull of the fan cannot
 *    decide it differently, whatever order or snap the chip computes it in;
 *  - no triangle of the fan is one Glide drops under the cull mode it holds
 *    (fxstrip_culled; fxtris.c passes fxMesa->cullMode). This one is for the
 *    bytes, not the picture: Glide drops a list's back face in software
 *    before it writes anything to the FIFO (gxdraw.c _grTriCull, and the x86
 *    setup's own test in xdraw2.inc), while a fan's back face is sent and
 *    culled by the chip - a back-facing fan would send vertices the list
 *    path never sends. In a Quake III run Glide culled 1566 back faces a
 *    frame in software, a third of the 4730 triangles it took as lists and
 *    single triangles (vcr-kmd/evidence/perf_1215/opt_round1/gstats_q3.jsonl).
 *    A refusal is never a drop: the triangle goes down the list path, where
 *    Glide culls it by the mode it really holds, so a stale copy of the mode
 *    can cost bytes, never a pixel.
 * Everything else goes into list runs, exactly as 0.1.104 sends it.
 * ===================================================================== */

/* fxstrip_run.strip: what a run is */
#define FXSTRIP_RUN_LIST  0   /* `count` independent triangles */
#define FXSTRIP_RUN_STRIP 1   /* a strip of `count` vertices (fxstrip_build) */
#define FXSTRIP_RUN_FAN   2   /* a fan of `count` vertices (fxstrip_build_exact) */

/* fxstrip_select: what RETROGL_STRIPS selects */
#define FXSTRIP_SEL_OFF   0   /* the list path: 0.1.101's renderer */
#define FXSTRIP_SEL_OLD   1   /* fxstrip_build at fxstrip_mode's length - NOT exact, for A/B */
#define FXSTRIP_SEL_EXACT 2   /* fxstrip_build_exact - the default */

#define FXSTRIP_EXACT_MIN 2               /* the shortest fan sent as one: 4 vertices for 6 */
#define FXSTRIP_YTIE      0.125f          /* closer than this in y is a tie */
#define FXSTRIP_SNAP      0.0625f         /* the setup's grid: 1/16 pixel (12.4 vertex registers) */
#define FXSTRIP_AREA_REL  (1.0f / 65536.0f)   /* fxcull.h's margin: another evaluation order */

/* the cull mode fxstrip_build_exact is told: Glide's GrCullMode_t values
 * (glide.h, as fxcull.h's FXCULL_*), repeated so a host test can include this
 * file alone */
#define FXSTRIP_CULL_DISABLE  0   /* GR_CULL_DISABLE */
#define FXSTRIP_CULL_NEGATIVE 1   /* GR_CULL_NEGATIVE: Glide drops a negative area */
#define FXSTRIP_CULL_POSITIVE 2   /* GR_CULL_POSITIVE: Glide drops a positive area */

/* RETROGL_STRIPS as the 0.1.105 candidate reads it -> FXSTRIP_SEL_*, and
 * *min_len (may be NULL) the shortest run its builder sends, 0 when off:
 *   unset, empty, "exact"        - FXSTRIP_SEL_EXACT (FXSTRIP_EXACT_MIN)
 *   a value fxstrip_mode reads   - what 0.1.102 made of it: 0 or an off word
 *                                  is the list path; 1, an on word, 2..64 is
 *                                  0.1.102's builder at that length (A/B)
 *   anything else                - the list path, *known = 0 (as 0.1.102)
 * in_doom3 (fxsetup.c: RETROGL_EMULATE's scope, or the image is doom3*.exe)
 * makes it FXSTRIP_SEL_OFF whatever the value: DOOM 3 ran 3.4 % slower with
 * strips (perf_1220/d3split), and its emulated DOT3 / cube draws stay as
 * they were. */
static __inline int
fxstrip_select(const char *e, int in_doom3, int *min_len, int *known)
{
   int sel, m, k = 1;

   if (fxdm_unset(e) || fxdm_word(e, "exact")) {
      sel = FXSTRIP_SEL_EXACT;
      m = FXSTRIP_EXACT_MIN;
   } else {
      m = fxstrip_mode(e, &k);
      sel = m ? FXSTRIP_SEL_OLD : FXSTRIP_SEL_OFF;
   }
   if (in_doom3) {
      sel = FXSTRIP_SEL_OFF;
      m = 0;
   }
   if (min_len)
      *min_len = m;
   if (known)
      *known = k;
   return sel;
}

/* vertex i of xy: its x at [0], its y at [1] (a GrVertex array: x, y first;
 * stride = sizeof(GrVertex) / sizeof(float)) */
static __inline const float *
fxstrip_v(const float *xy, int stride, unsigned i)
{
   return xy + (unsigned) stride * i;
}

static __inline float
fxstrip_absf(float v)
{
   return v < 0.0f ? -v : v;
}

/* 1 when |f| < 2^20, read from its bits: a finite number, far inside the
 * range where fxstrip_area_ok's arithmetic can neither overflow nor make a
 * NaN (window coordinates are a few thousand at most). An integer test,
 * because the ICD is built with -ffast-math, under which a float comparison
 * may assume that no NaN reaches it. */
static __inline int
fxstrip_inrange(float f)
{
   union { float f; unsigned u; } b;

   b.f = f;
   return (b.u & 0x7f800000u) < ((127u + 20u) << 23);
}

/* 1 when ya and yb are within FXSTRIP_YTIE - or either is not a number */
static __inline int
fxstrip_tie(float ya, float yb)
{
   const float d = ya - yb;
   return !(d > FXSTRIP_YTIE || d < -FXSTRIP_YTIE);
}

/* 1 when two of triangle t's three vertices tie in y */
static __inline int
fxstrip_ytie(const float *xy, int stride, const unsigned *t)
{
   const float ya = fxstrip_v(xy, stride, t[0])[1];
   const float yb = fxstrip_v(xy, stride, t[1])[1];
   const float yc = fxstrip_v(xy, stride, t[2])[1];

   return fxstrip_tie(ya, yb) || fxstrip_tie(yb, yc) || fxstrip_tie(yc, ya);
}

/* The sign of triangle t's area, 1 or -1, when t has three different indices,
 * six coordinates fxstrip_inrange takes, and an area - Glide's
 * dxAB * dyBC - dxBC * dyAB (gxdraw.c _grTriCull) - clearly away from zero:
 * past
 *    2e (|dxAB| + |dyAB| + |dxBC| + |dyBC|) + 8e^2       (e = FXSTRIP_SNAP)
 * - what a snap of every coordinate by up to e, so of every difference by up
 * to 2e, could change - plus FXSTRIP_AREA_REL of its two products (another
 * evaluation order in single precision). 0 when not. The snap bound is exact
 * arithmetic's; the margin also covers this test's own rounding: products
 * past 2^19 are rounded to 1/16 or coarser, enough to carry a triangle that
 * one snap zeroes past the bound alone (a host search, 2026-12-21, found
 * none inside 1600x1200 and a few inside 2048x1536; retro-agent's
 * tests/native/test_icd_xstrips.c holds one). */
static __inline int
fxstrip_area_ok(const float *xy, int stride, const unsigned *t)
{
   const float *a, *b, *c;
   float dxAB, dxBC, dyAB, dyBC, p, q, area, tol;

   if (t[0] == t[1] || t[1] == t[2] || t[2] == t[0])
      return 0;
   a = fxstrip_v(xy, stride, t[0]);
   b = fxstrip_v(xy, stride, t[1]);
   c = fxstrip_v(xy, stride, t[2]);
   if (!fxstrip_inrange(a[0]) || !fxstrip_inrange(a[1]) || !fxstrip_inrange(b[0])
       || !fxstrip_inrange(b[1]) || !fxstrip_inrange(c[0]) || !fxstrip_inrange(c[1]))
      return 0;
   dxAB = a[0] - b[0];
   dxBC = b[0] - c[0];
   dyAB = a[1] - b[1];
   dyBC = b[1] - c[1];
   p = dxAB * dyBC;
   q = dxBC * dyAB;
   area = p - q;
   tol = 2.0f * FXSTRIP_SNAP * (fxstrip_absf(dxAB) + fxstrip_absf(dyAB)
                                + fxstrip_absf(dxBC) + fxstrip_absf(dyBC))
       + 8.0f * FXSTRIP_SNAP * FXSTRIP_SNAP
       + FXSTRIP_AREA_REL * (fxstrip_absf(p) + fxstrip_absf(q));
   return area > tol ? 1 : area < -tol ? -1 : 0;
}

/* 1 when Glide, holding the cull mode `cull` (FXSTRIP_CULL_*), drops a
 * triangle whose area has the sign s (fxstrip_area_ok's, 1 or -1):
 * GR_CULL_NEGATIVE drops a negative area, GR_CULL_POSITIVE a positive one
 * (gxdraw.c _grTriCull, the sign bit against cull_mode << 31; fxcull.h
 * fxcull_drop) */
static __inline int
fxstrip_culled(int s, int cull)
{
   return (cull == FXSTRIP_CULL_NEGATIVE && s < 0) || (cull == FXSTRIP_CULL_POSITIVE && s > 0);
}

/* Cut n triangles (tri: 3n indices) into runs, in order, by the exact rule: a
 * run of at least FXSTRIP_EXACT_MIN consecutive triangles (p, a, b), (p, b, c),
 * (p, c, d) ... - each the list's own triple, the ties and areas above
 * refused - becomes a fan run of the run's length + 2 vertices
 * (p, a, b, c, d ...); every other triangle goes into a list run of
 * independent triangles (3 indices each), in order. xy / stride: the window
 * coordinates the emit wrote (fxstrip_v). A run holds at most max_count
 * vertices: a longer fan is cut and the next triangle begins a new one (a
 * first triangle needs no tie test); a list run holds max_count / 3
 * triangles. out receives the runs' indices back to back (at most 3n), runs
 * the runs (at most n), *nout the indices written. cull: the GrCullMode_t
 * Glide holds for these triangles (FXSTRIP_CULL_*); a triangle it drops never
 * enters a fan (in a list run Glide drops it before the FIFO, in a fan its
 * vertex would be sent). A triangle that continues a fan by its indices but
 * is refused ends that fan and begins the next run (as a first triangle it is
 * sent as the list sends it); each refusal is counted in *ties (two of its
 * vertices tie in y), *areas (it, or the fan's first triangle, has a repeated
 * index, a coordinate out of range or an area in doubt) or *culls (it, or the
 * fan's first triangle, is one Glide drops); any may be NULL. Returns the
 * number of runs. */
static __inline int
fxstrip_build_exact(const unsigned *tri, int n, const float *xy, int stride,
                    int cull, int max_count, unsigned *out, int *nout,
                    fxstrip_run *runs, unsigned long *ties, unsigned long *areas,
                    unsigned long *culls)
{
   int t = 0, o = 0, nr = 0;

   if (max_count > 0xffff)
      max_count = 0xffff;
   if (max_count < 3)
      max_count = 3;
   while (t < n) {
      const unsigned *t0 = tri + 3 * t;
      int len = 1, s0 = 2;   /* s0: t0's fxstrip_area_ok, once a fan is in view (2: not yet) */

      while (t + len < n && len + 2 < max_count) {
         const unsigned *tk = t0 + 3 * len;
         int sk;
         if (tk[0] != t0[0] || tk[1] != tk[-1])
            break;   /* not this fan's next triangle in the list's own order */
         if (s0 == 2)
            s0 = fxstrip_area_ok(xy, stride, t0);
         sk = s0 ? fxstrip_area_ok(xy, stride, tk) : 0;
         if (!sk) {
            if (areas)
               (*areas)++;
            break;
         }
         if (fxstrip_culled(s0, cull) || fxstrip_culled(sk, cull)) {
            if (culls)
               (*culls)++;
            break;   /* Glide drops it: in a list run it costs no bytes */
         }
         if (fxstrip_ytie(xy, stride, tk)) {
            if (ties)
               (*ties)++;
            break;
         }
         len++;
      }
      if (len >= FXSTRIP_EXACT_MIN) {
         int i;
         out[o++] = t0[0];
         out[o++] = t0[1];
         for (i = 0; i < len; i++)
            out[o++] = t0[3 * i + 2];
         runs[nr].strip = FXSTRIP_RUN_FAN;
         runs[nr].count = (unsigned short) (len + 2);
         nr++;
         t += len;
      } else {
         if (!nr || runs[nr - 1].strip != FXSTRIP_RUN_LIST
             || 3 * (runs[nr - 1].count + 1) > max_count) {
            runs[nr].strip = FXSTRIP_RUN_LIST;
            runs[nr].count = 0;
            nr++;
         }
         out[o++] = t0[0];
         out[o++] = t0[1];
         out[o++] = t0[2];
         runs[nr - 1].count++;
         t++;
      }
   }
   *nout = o;
   return nr;
}

#endif /* FXSTRIP_H */
