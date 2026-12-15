/* fxstrips.h - [retro3dfx 0.1.87] shared-vertex submission for indexed
 * triangle lists (RETROGL_STRIPS).
 *
 * PURE C: no Mesa, no Glide, no Win32 headers. fxstrips.c includes it, and
 * the retro-agent host tests compile THIS FILE (tests/native/test_icd_strips.c,
 * through the byte-identical copy at voodoo-cleanroom/icd-src/fxstrips.h;
 * tests/python/test_icd_strips_source.py pins the two together).
 *
 * WHAT IT DOES
 * glDrawElements(GL_TRIANGLES) reaches fx_render_triangles_elts_batched,
 * which hands Glide every triangle as an independent one: our h5 Glide loops
 * grDrawTriangle, i.e. one packet-3 header and three full vertices per
 * triangle (~11 dwords a vertex). Quake III's index lists are grid / zig-zag
 * ordered, so most neighbours share an edge. fxs_build() turns an index list
 * into runs of GR_TRIANGLE_STRIP, GR_TRIANGLE_FAN and GR_TRIANGLES that draw
 * the same triangles, in the same order, with the same winding; a strip or a
 * fan sends each shared vertex once, 15 vertices per packet.
 *
 * WHAT A RUN DRAWS (the setup unit's vertex window; Glide GPL gstrip.c,
 * fxcmd.h, h3defs.h; the window/ping-pong/snap behaviour was read, for
 * guidance only, in 3dfx's VSA-100 C model)
 *   strip s0..sm+1 : triangle k has the window (s[k], s[k+1], s[k+2]) and
 *                    ping-pong parity k&1. With culling on (and only then)
 *                    Glide leaves ping-pong enabled, so an odd triangle is
 *                    culled as (s[k+1], s[k], s[k+2]) - the GL strip winding.
 *   fan c,s1..sm+1 : triangle k has the window (c, s[k+1], s[k+2]), parity 0.
 *   GR_TRIANGLES   : each triple as given (today's path, unchanged).
 * fxs_build() keeps every triangle's winding: a strip/fan triangle is a
 * ROTATION of the triangle it replaces (an odd strip triangle a rotation of
 * the reflected window, with the parity flip), never a reflection.
 *
 * CULLING - why the drawn set is the one today's path draws
 * Today Glide software-culls each independent triangle (gxdraw.c
 * _grTriCull: zero area, or the culled sign, on the vertices AS GIVEN) and the
 * setup unit culls it again on its own arithmetic. In a strip or a fan only
 * the setup unit looks, on a vertex window that may be rotated, after
 * snapping x/y to 1/16 pixel - so a triangle whose sign is in doubt could
 * come out differently. fxs_classify() therefore lets a triangle share
 * vertices only when its sign cannot be in doubt (see its comment); a thin or
 * degenerate one goes through Glide exactly as today (FXS_ALONE), and a
 * robustly back-facing one is left out (FXS_DROP) - today's software cull
 * drops it, and the unit would cull it in any vertex order.
 * FXS_DROP is the one class decided on the ICD's copy of the cull mode
 * (fxMesa->cullMode) rather than by Glide, and Glide can be left with another
 * mode (a grCullMode swallowed by a lost fullscreen context, a context's
 * grGlideSetState). fxstrips.c re-asserts the copy to Glide at its first draw
 * of every frame and on any context or mode change (THE CULL MODE THE RUNS
 * RELY ON, in fxstrips.c), so Glide culls with the mode the classifier used.
 *
 * THE TWO MODES (RETROGL_STRIPS, read once: fxtris.c's fxDDInitTriFuncs asks
 * fxstrips.c's fxStripsInit at the first context)
 *   1  FXS_MODE_GL   : strips and fans, any rotation that keeps the winding.
 *                      MEASUREMENT ONLY: ITS PIXELS CAN DIFFER FROM OFF, BY
 *                      DESIGN. The triangles, their order, winding and culled
 *                      set are today's, but the setup unit computes area and
 *                      gradients on the vertices in the order they arrive, so
 *                      a rotated window - or, for an odd strip triangle, a
 *                      reflected one sent at parity 1 - rounds an
 *                      interpolated depth, colour or s/t/w differently in the
 *                      last bit. A later pass that redraws a SUBSET of the
 *                      triangles with GL_EQUAL depth - Quake III's dynamic
 *                      lights (ProjectDlightTexture draws its hitIndexes with
 *                      GLS_DEPTHFUNC_EQUAL) - is another list, so a triangle
 *                      can get another window than in the first pass and lose
 *                      the pixels whose depth moved by one: speckles or holes
 *                      in a lit wall. Nothing inside this mode can prevent
 *                      that. Use it for bus-saving numbers only - never as a
 *                      default, never for quality or published results.
 *   2  FXS_MODE_EXACT: fans only, and only where every triangle's window IS
 *                      the triangle as given (c, prev, next), parity 0: the
 *                      setup unit receives, triangle for triangle, exactly
 *                      what it receives today. Bit-identical output (with
 *                      Glide culling as the ICD says - CULLING, above); less
 *                      sharing (Quake III's quads do not qualify; its grids
 *                      and zig-zag polygons give two-triangle fans).
 *   anything else    : off - fxtris.c keeps today's renderer installed.
 */
#ifndef FXSTRIPS_H
#define FXSTRIPS_H

#if defined(__GNUC__)
#define FXS_FN static __attribute__((unused))
#else
#define FXS_FN static
#endif

/* run kinds: the values of Glide 3's GR_TRIANGLE_STRIP, GR_TRIANGLE_FAN and
 * GR_TRIANGLES (glide.h), so a kind goes straight to grDrawVertexArray.
 * fxstrips.c checks the equality at compile time. */
#define FXS_STRIP 4
#define FXS_FAN   5
#define FXS_TRIS  6

/* per-triangle classes (fxs_classify) */
#define FXS_CHAIN 0   /* may share vertices with its neighbours            */
#define FXS_ALONE 1   /* must reach Glide as an independent triangle,
                       * in its own vertex order (today's path)            */
#define FXS_DROP  2   /* not drawn: culled today, culled in any order      */

/* cull modes: the values of Glide 3's GrCullMode_t */
#define FXS_CULL_NONE 0   /* GR_CULL_DISABLE  */
#define FXS_CULL_NEG  1   /* GR_CULL_NEGATIVE */
#define FXS_CULL_POS  2   /* GR_CULL_POSITIVE */

/* modes */
#define FXS_MODE_OFF   0
#define FXS_MODE_GL    1
#define FXS_MODE_EXACT 2

/* a strip or fan shorter than this is sent as independent triangles */
#define FXS_MIN_RUN 2

/* RETROGL_STRIPS: exactly "1" or "2" switches a mode on. Unset, empty, "0",
 * "3", "11", "1 ", "yes" - anything else - is off: a typo must never switch
 * a renderer on. */
FXS_FN int
fxs_mode_from_env(const char *s)
{
   if (s && (s[0] == '1' || s[0] == '2') && s[1] == '\0')
      return s[0] - '0';
   return FXS_MODE_OFF;
}

FXS_FN float
fxs_absf(float x)
{
   return x < 0.0f ? -x : x;
}

/* non-zero if |x| < 2^20 - and so neither NaN nor Inf. Tested on the bits:
 * the ICD is built with -ffast-math, which lets the compiler assume a float
 * comparison never sees a NaN or an Inf. */
FXS_FN int
fxs_sane(float x)
{
   union { float f; unsigned int u; } b;
   b.f = x;
   return ((b.u >> 23) & 0xFFu) < 127u + 20u;
}

/* fxs_classify: may the triangle (a, b, c) - vertices in the order the
 * application gave them, window coordinates - share vertices, under Glide's
 * current cull mode?
 *
 * area is Glide's own software-cull expression (gxdraw.c _grTriCull):
 *     (ax-bx)*(by-cy) - (bx-cx)*(ay-by)          (twice the signed area)
 * GR_CULL_NEGATIVE culls area < 0, GR_CULL_POSITIVE culls area > 0.
 *
 * m bounds how far that number can be from the area the setup unit computes
 * for the same triangle in ANY vertex order:
 *   - the unit snaps x and y to 1/16 pixel (each moves by < 1/16), which
 *     moves the cross product of two edges e1, e2 by at most
 *     2*(1/16)*(|e1|_1+|e2|_1) + 8*(1/16)^2  <  s/8,
 *     s = |dxAB|+|dyAB|+|dxBC|+|dyBC| + 1 (every edge's L1 length is < s);
 *   - the differences of snapped coordinates below 2^20 are exact in a
 *     24-bit mantissa, and the float rounding of the unit's products and
 *     difference, of ours and of Glide's, is below 2^-18 * s*s.
 * m = s/4 + s*s/65536 is twice the first bound and more than four times the
 * second. So when |area| > m, Glide's software cull, the unit's area in every
 * vertex order (rotated, or reflected with the strip parity flip) and the
 * true area all have the same, non-zero sign.
 *
 *   a coordinate NaN, Inf    -> FXS_ALONE  (or |coord| >= 2^20)
 *   !(|area| > m)            -> FXS_ALONE  thin or degenerate: no promise,
 *                                          send it exactly as today
 *   culled sign (cull on)   -> FXS_DROP   Glide's software cull drops it
 *                                         today and the unit agrees
 *   otherwise               -> FXS_CHAIN  drawn today, drawn in any order,
 *                                         never zero area in the unit
 * This holds whether or not Glide's software cull is active at the moment
 * (its triangle-setup vector can lag a grCullMode call), because for a
 * classified triangle both culls give the same answer. */
FXS_FN int
fxs_classify(float ax, float ay, float bx, float by, float cx, float cy,
             int cull)
{
   float dxAB, dyAB, dxBC, dyBC, area, s, m;

   if (!(fxs_sane(ax) & fxs_sane(ay) & fxs_sane(bx) &
         fxs_sane(by) & fxs_sane(cx) & fxs_sane(cy)))
      return FXS_ALONE;
   dxAB = ax - bx;
   dyAB = ay - by;
   dxBC = bx - cx;
   dyBC = by - cy;
   area = dxAB * dyBC - dxBC * dyAB;
   s = fxs_absf(dxAB) + fxs_absf(dyAB) + fxs_absf(dxBC) + fxs_absf(dyBC) + 1.0f;
   m = s * (0.25f + s * (1.0f / 65536.0f));

   if (!(fxs_absf(area) > m))
      return FXS_ALONE;
   if ((cull == FXS_CULL_NEG && area < 0.0f) ||
       (cull == FXS_CULL_POS && area > 0.0f))
      return FXS_DROP;
   return FXS_CHAIN;
}


/* rotation r of a triangle t is (t[r], t[fxs_r1[r]], t[fxs_r2[r]]); its
 * edge e runs from t[e] to t[fxs_r1[e]] */
static const unsigned char fxs_r1[3] = { 1, 2, 0 };
static const unsigned char fxs_r2[3] = { 2, 0, 1 };

/* HOW RUNS ARE FOUND. Write each triangle of a run in its GL winding
 * rotation (the order that run draws it in; for a strip's odd triangle that
 * is (s[k+1], s[k], s[k+2])). Then in a strip every triangle after the first
 * comes in through its edge 0 and goes on through edge 1 at an even
 * position, edge 2 at an odd one; in a fan it comes in through edge 0 and
 * goes on through edge 2. The first triangle goes on through edge 1 (strip)
 * or edge 2 (fan). The shared edge always runs the opposite way in the two
 * triangles - the winding is kept. So all a run needs to know about two
 * neighbours is WHICH edge they share: fxs_link computes that once for each
 * pair, and a run is grown by comparing small numbers. */

/* the edge triangles a and b share in opposite directions: 0x80 | (its
 * index in a) | (its index in b) << 2, or 0 if they share none. (Two
 * triangles that share more than one - a duplicate, a degenerate one - get
 * the first; a run may then end earlier than it could have, never wrong.) */
FXS_FN unsigned int
fxs_link(const unsigned int *a, const unsigned int *b)
{
   unsigned int e, f;
   for (e = 0; e < 3; e++) {
      const unsigned int p = a[e], q = a[fxs_r1[e]];
      for (f = 0; f < 3; f++)
         if (b[f] == q && b[fxs_r1[f]] == p)
            return 0x80u | e | (f << 2);
   }
   return 0;
}

#define FXS_LINKED(l)  ((l) & 0x80u)
#define FXS_OUT(l)     ((l) & 3u)          /* the edge's index in the first  */
#define FXS_IN(l)      (((l) >> 2) & 3u)   /* the edge's index in the second */

/* non-zero if rotation r of triangle t is t itself (r == 0, or all three
 * vertices are one): the setup unit then receives the triangle as given */
FXS_FN unsigned int
fxs_same(const unsigned int *t, unsigned int r)
{
   return r == 0 || (t[0] == t[1] && t[1] == t[2]);
}

/* fxs_run: the strip or fan that starts at kept triangle i, given the links
 * (lnk[k]: k's link to the next kept triangle nxt[k]). kind FXS_STRIP or
 * FXS_FAN; exact_only: every triangle's window must be the triangle as
 * given at parity 0 (so fans only). maxv caps the run's vertices (>= 3).
 * Returns the triangles (1 = no run starts here) and, in *nexact, how many
 * reach the setup unit exactly as they do today. If v is not NULL the run's
 * vertices go there and *next gets the first triangle it did not consume
 * (FXS_DROP ones inside the run are consumed). */
FXS_FN unsigned int
fxs_run(const unsigned int *idx, const unsigned char *lnk,
        const unsigned int *nxt, unsigned int i, int kind, int exact_only,
        unsigned int maxv, unsigned int *nexact, unsigned int *v,
        unsigned int *next)
{
   const unsigned int *t = idx + 3 * i;
   unsigned int l = lnk[i], r, n = 1, ex, j;

   if (!FXS_LINKED(l) || maxv < 4 || (exact_only && kind != FXS_FAN)) {
      *nexact = 0;
      if (next)
         *next = i + 1;
      return 1;
   }
   /* the first triangle's rotation: it goes on through edge 1 (strip) or
    * edge 2 (fan) of its GL rotation, which is input edge FXS_OUT(l) */
   r = kind == FXS_STRIP ? fxs_r2[FXS_OUT(l)] : fxs_r1[FXS_OUT(l)];
   ex = fxs_same(t, r);
   if (exact_only && !ex) {
      *nexact = 0;
      if (next)
         *next = i + 1;
      return 1;
   }
   if (v) {
      v[0] = t[r];
      v[1] = t[fxs_r1[r]];
      v[2] = t[fxs_r2[r]];
   }
   for (;;) {
      /* triangle j joins at position n, coming in through its edge FXS_IN */
      const unsigned int in = FXS_IN(l);
      unsigned int lj, out;
      j = nxt[i];
      t = idx + 3 * j;
      if (exact_only && !fxs_same(t, in))
         break;                             /* its window would not be it */
      if (v)
         v[n + 2] = t[fxs_r2[in]];          /* its third GL vertex is new */
      ex += fxs_same(t, in) && !(kind == FXS_STRIP && (n & 1));
      n++;
      i = j;
      lj = lnk[j];
      if (!FXS_LINKED(lj) || n + 2 >= maxv)
         break;
      /* it goes on through GL edge 1 (strip, even position) or 2 */
      out = (kind == FXS_STRIP && !((n - 1) & 1)) ? fxs_r1[in] : fxs_r2[in];
      if (FXS_OUT(lj) != out)
         break;
      l = lj;
   }
   *nexact = ex;
   if (next)
      *next = i + 1;
   return n;
}

/* fxs_best: the longest strip or fan starting at kept triangle i. Ties:
 * more exact windows, then strip before fan. */
FXS_FN unsigned int
fxs_best(const unsigned int *idx, const unsigned char *lnk,
         const unsigned int *nxt, unsigned int i, int exact_only,
         unsigned int maxv, int *kind)
{
   unsigned int ns, nf, es = 0, ef = 0;

   *kind = FXS_FAN;
   if (!FXS_LINKED(lnk[i]))
      return 1;
   nf = fxs_run(idx, lnk, nxt, i, FXS_FAN, exact_only, maxv, &ef,
                (unsigned int *) 0, (unsigned int *) 0);
   if (exact_only)
      return nf;
   ns = fxs_run(idx, lnk, nxt, i, FXS_STRIP, 0, maxv, &es,
                (unsigned int *) 0, (unsigned int *) 0);
   if (ns > nf || (ns == nf && es >= ef)) {
      *kind = FXS_STRIP;
      return ns;
   }
   return nf;
}

typedef struct {
   unsigned int runs;      /* entries written to kind[] / len[]            */
   unsigned int verts;     /* vertex indices written to vtx[]              */
   unsigned int strip_tris, fan_tris, tris;  /* triangles per run kind     */
   unsigned int strip_runs, fan_runs, tri_runs;
   unsigned int strip_verts, fan_verts;      /* vertices in strips / fans  */
   unsigned int packets;   /* packet-3 headers for the runs: 15 vertices a
                            * strip/fan packet, one per independent
                            * triangle (Glide's software cull may drop some
                            * of those)                                     */
   unsigned int dropped;   /* FXS_DROP triangles left out                  */
   unsigned int exact;     /* triangles whose window is the triangle as
                            * given, at parity 0 (every independent one)   */
} fxs_stats;

/* fxs_build: turn ntri triangles (idx[3*i .. 3*i+2]) into runs.
 *   cls   : one FXS_* class per triangle, or NULL = every one FXS_CHAIN
 *   mode  : FXS_MODE_GL or FXS_MODE_EXACT (anything else: no sharing)
 *   maxv  : the most vertices one strip or fan may hold (>= 3)
 *   lnk, nxt: scratch, ntri entries each
 * Output, in drawing order: run r is kind[r] (FXS_STRIP, FXS_FAN, FXS_TRIS)
 * over len[r] vertices taken in turn from vtx[]. Capacity needed: ntri
 * entries in kind[] and len[], 3*ntri in vtx[]. Greedy and order-preserving:
 * at each triangle the longest strip or fan that starts there wins
 * (fxs_best), unless the one starting at the next kept triangle is longer -
 * then this triangle goes alone, so a strip that enters the list at an odd
 * position (out of phase for a fresh strip) is not cut into pairs. A
 * triangle no run takes joins the open GR_TRIANGLES run as its own triple. */
FXS_FN void
fxs_build(const unsigned int *idx, unsigned int ntri, const unsigned char *cls,
          int mode, unsigned int maxv, unsigned char *lnk, unsigned int *nxt,
          unsigned char *kind, unsigned int *len, unsigned int *vtx,
          fxs_stats *st)
{
   const int exact_only = (mode == FXS_MODE_EXACT);
   const int share = (mode == FXS_MODE_GL || mode == FXS_MODE_EXACT);
   unsigned int i, j, nr = 0, nv = 0;
   unsigned int cpos = ntri, cn = 1;   /* fxs_best cached for triangle cpos */
   int ckind = FXS_STRIP;
   int open = 0;   /* kind[nr - 1] is an FXS_TRIS run still taking triples */

   st->runs = st->verts = 0;
   st->strip_tris = st->fan_tris = st->tris = 0;
   st->strip_runs = st->fan_runs = st->tri_runs = 0;
   st->strip_verts = st->fan_verts = 0;
   st->packets = st->dropped = st->exact = 0;

   /* the links: each kept FXS_CHAIN triangle to the next kept one */
   j = ntri;
   for (i = ntri; i-- > 0; ) {
      nxt[i] = j;
      lnk[i] = 0;
      if (cls && cls[i] == FXS_DROP)
         continue;
      if (share && j < ntri && (!cls || (cls[i] == FXS_CHAIN &&
                                         cls[j] == FXS_CHAIN)))
         lnk[i] = (unsigned char) fxs_link(idx + 3 * i, idx + 3 * j);
      j = i;
   }

   i = 0;
   while (i < ntri) {
      unsigned int bestn = 1, n, ex, nx, k;
      int bestkind = FXS_STRIP;

      if (cls && cls[i] == FXS_DROP) {
         st->dropped++;
         i++;
         continue;
      }
      if (FXS_LINKED(lnk[i])) {
         if (i == cpos) {
            bestn = cn;
            bestkind = ckind;
         } else {
            bestn = fxs_best(idx, lnk, nxt, i, exact_only, maxv,
                             &bestkind);
         }
         if (bestn >= FXS_MIN_RUN && FXS_LINKED(lnk[nxt[i]])) {
            /* one step of lookahead */
            cpos = nxt[i];
            cn = fxs_best(idx, lnk, nxt, cpos, exact_only, maxv,
                          &ckind);
            if (cn > bestn)
               bestn = 1;   /* go alone; the longer run starts next */
         }
      }
      if (bestn >= FXS_MIN_RUN) {
         n = fxs_run(idx, lnk, nxt, i, bestkind, exact_only, maxv,
                     &ex, vtx + nv, &nx);
         kind[nr] = (unsigned char) bestkind;
         len[nr] = n + 2;
         nr++;
         nv += n + 2;
         open = 0;
         if (bestkind == FXS_STRIP) {
            st->strip_tris += n;
            st->strip_runs++;
            st->strip_verts += n + 2;
         } else {
            st->fan_tris += n;
            st->fan_runs++;
            st->fan_verts += n + 2;
         }
         st->packets += (n + 2 + 14) / 15;
         st->exact += ex;
         for (k = i; k < nx; k++)
            st->dropped += (cls && cls[k] == FXS_DROP);
         i = nx;
      } else {
         if (!open) {
            kind[nr] = FXS_TRIS;
            len[nr] = 0;
            nr++;
            open = 1;
            st->tri_runs++;
         }
         vtx[nv++] = idx[3 * i];
         vtx[nv++] = idx[3 * i + 1];
         vtx[nv++] = idx[3 * i + 2];
         len[nr - 1] += 3;
         st->tris++;
         st->packets++;
         st->exact++;
         i++;
      }
   }
   st->runs = nr;
   st->verts = nv;
}

/* THE REPORT'S ARITHMETIC (fxstrips.c's STRIPS line). The counters are
 * 32-bit sums over the frames since the last line; the products are taken in
 * 64 bits, because a 32-bit 100*n wraps once n passes 42,949,672 and 10*n
 * once it passes 429,496,729 - about 86,000 saved vertices a frame over 500
 * frames, which is how the first 0.1.87 build computed its percentages. */

/* n/d to one decimal, as tenths, rounded to nearest; 0 when d is 0 */
FXS_FN unsigned int
fxs_tenths(unsigned int n, unsigned int d)
{
   if (!d)
      return 0;
   return (unsigned int) (((unsigned long long) n * 10u + d / 2u) / d);
}

/* 100*n/d in whole percent, truncated; `none` when d is 0 */
FXS_FN unsigned int
fxs_percent(unsigned int n, unsigned int d, unsigned int none)
{
   if (!d)
      return none;
   return (unsigned int) (((unsigned long long) n * 100u) / d);
}

#endif /* FXSTRIPS_H */
