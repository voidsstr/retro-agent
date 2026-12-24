/* fxnvratio.h - [retro3dfx 0.1.107-nv10] GL_NV_register_combiners for DOOM 3's
 * NV10 back end, step S5: P4, the specular exponent pass, in the ratio mode
 * (RETROGL_NV10=ratio). Our own code (MIT, like the rest of the ICD); the
 * design is retro-agent voodoo-cleanroom/docs/research/doom3-v5/
 * impl-nv10-design.md, sections 3.5, 4.4-4.6, 5.6 and 6.4.
 *
 * Pure C - no Mesa, no Glide, no OpenGL header - so a host test compiles this
 * file as it is (retro-agent tests/native/fxnvratio_pin.h, a verbatim copy,
 * and tests/native/test_icd_nv10_ratio.c). It reads fxnvspec.h (S4's lobes,
 * f, f_c and coordinates) and through it fxnvhw.h (S3's programs and the
 * palette record's kind tags). fxnvsetup.h applies it (the decision, the
 * texture setup, the render start, the G table) and fxnvdraw.c drives it (the
 * GL calls, the partner skip's runs, the counters). Every other mode, and
 * the ARB path, never reaches any of it.
 *
 * P4 computes dst.a = min(1, 2 F dst.a), F = f(N.H): f(x) = 8x^2 - 8x + 1
 * above x = 0.8536 (31.4 degrees) and 0 below; the doubling is the game's
 * blend, DST_ALPHA, SRC_ALPHA; RGB writes are off. What a P4 draw gets in the
 * ratio mode (design 3.5, "Which mapping each draw gets"), decided once per
 * GL call (fxnvdraw.c records glDrawElements / glDrawRangeElements; Mesa may
 * draw one call in several pipeline runs, and they all take its decision):
 *  - the F = 0 cull (design 6.4): nothing drawn, and the COLOR draws that
 *    follow on the same vertex and index pointers (P5) skipped until the next
 *    alpha writer - required, because a culled P4 leaves dst.a at falloff N.L,
 *    not 0, so a P5 drawn after it would add specular that is not there;
 *  - paletted, coherent (every referenced H within 10 degrees of H0), H0
 *    within 75 degrees of z, two TMUs: the ratio - the lobe c (the narrowest
 *    with f_c(z.H0) >= 1/2, x2; else the 75-degree lobe, x4 - H0 from 50.4 to
 *    75 degrees) times G_k = f(N_k.H0) / f_c(z.H0), clamped at the shift,
 *    from the bump map's palette;
 *  - paletted otherwise (incoherent, H0 beyond 75 degrees, one TMU): the
 *    effective lobe of the map's class, one TMU;
 *  - unpaletted _flat (every texel of every level within FXNVR_FLAT_TOL of
 *    (128, 128, 255)): the true lobe, G = 1 (S4's flat mapping);
 *  - any other unpaletted map: the effective lobe of the 20-degree class;
 *  - unit 1 not DOOM 3's normalisation cube, or fewer than 3 coordinates: S4's
 *    zero corner (source alpha 0, design 5.5).
 * A run with no readable call (glBegin/glEnd, glDrawArrays, a display list,
 * a texture matrix or texgen on unit 1, a vertex program) takes the mapping
 * of its texture alone - the effective lobe of its class, _flat's true lobe
 * - and is never culled.
 *
 * H0 (design 4.4) = normalize(sum normalize(H_i)) over at most 32 indices
 * sampled through the index list (positions k n / 32), never over slots: the
 * slots no index names hold the game's stack garbage (fxdoom3.h
 * fxd3_mean_dir, the ARB path's, samples slots; it is not changed here). The
 * spread pass then visits every referenced vertex once, through a byte mask
 * built from the index list, and tests rather than computes the angle: d =
 * H0.H passes t when d >= 0 and d^2 >= cos^2(t) |H|^2. A zero-length, Inf or
 * NaN H (read on the float's bits: -ffast-math may assume no NaN) fails every
 * test.
 *
 * The cull (design 6.4) needs all of: a recorded call, a paletted map or
 * _flat, a normalisation cube on unit 1 with 3 or more coordinates, no bad H,
 * and every referenced H within t = min(theta0 - beta_max - 33.4, 89) degrees
 * of H0 (theta0 = the angle of H0 from z, beta_max = the largest tilt of a
 * palette entry any mip level uses that can light - DOOM 3's index 255, the
 * null normal, cannot - widened for an entry longer than 1, fxnvr_beta_max;
 * for _flat the largest tilt of its texels). Then no used normal and no H of
 * the draw (nor any blend of them: the cones are convex below 90 degrees)
 * comes within 33.4 degrees, and f is 0 beyond 31.4. The 2 degrees over the
 * cut-off cover the normalisation cube's texel (DOOM 3's is 32 x 32 a face):
 * its length, up to 1.0097, takes 0.9 of them (f > 0 needs x above 0.8536,
 * cos 31.4, which a unit normal and an H 1.01 long reach out to 32.3
 * degrees, fxnvr_lit_deg), its direction - quantised to 8 bits, interpolated
 * between texels, clamped at a face's edge - well under one degree: a 32 x 32
 * model of the cube read GL's way finds a culled pair nvref lights at the
 * faces' edges with a margin of 1.25 degrees and none with 1.3 (retro-agent
 * tests/native/test_icd_nv10_ratio.c the_cull_against_doom3s_cube).
 *
 * The G table (design 3.5): each entry's top six bits = round(63 G / s), the
 * byte written v6 << 2 in every channel (the 6666 table keeps six bits; the
 * board reads (v6 << 2) | (v6 >> 4), fxnvr_g_read); G = 1 is 0x80 at s = 2,
 * 0x40 at s = 4.
 *
 * Deviations from the design's text, each stated where it is made:
 *  - the TMUs: the design puts the lobe on TMU1 and G on TMU0; the two-texture
 *    Napalm setup puts unit 0's texture (the bump map, G) on TMU1 and unit 1's
 *    (here the lobe) on TMU0, as A's program has it (fxnvhw.h) - so G is
 *    upstream and the lobe downstream. The product, and its shift, are the
 *    same; the effective lobe and _flat's are on TMU0 (S4's single-TMU path).
 *  - the effective-lobe classes: the design builds each from the shared
 *    palette weighted by a tilt law; here each is the law itself - E(theta) =
 *    the azimuth mean of f(N.H) over a Rayleigh tilt law (medians 10, 20, 30,
 *    40 degrees, capped at 70 like the design's model), by quadrature (0.5-
 *    degree tilt bins, 64 azimuths) on a 0.5-degree curve. An azimuth mean
 *    depends on a normal's tilt alone, so the palette's azimuths drop out, and
 *    the law is the limit of a dense palette; no palette is read, and a map
 *    with its own palette gets the same classes. A paletted map takes the
 *    class whose E(0) is nearest its own (its base level's index histogram,
 *    255 not counted), as the design says.
 *  - the class tables: the design makes them 64 x 64 over [-tan 80, tan 80]^2;
 *    there a texel is 10 degrees wide at the axis, and the bilinear read at a
 *    class's peak averages texels 7 degrees off it - 13.5 LSB low for the
 *    10-degree class, 6.2 for the 20-degree one (S5's review). Here each is
 *    256 x 256 over [-R_c, R_c]^2, R_c = tan(min(theta_c + 3, 80)) as the
 *    lobes' half-widths (design 3.5) with theta_c the last angle where the
 *    class's 255 E is 0.5 or more - 52, 73.5, 80 and 80 degrees - at the
 *    lobes' texel centres, its outer ring 0: every class's read within 0.55
 *    LSB of its curve where E > 0.1, the design's 0.7 (tests/native
 *    test_icd_nv10_ratio.c the_class_tables_resolve_their_peaks). 64 KB a
 *    class on TMU0, 256 KB for the four.
 */
#ifndef FXNVRATIO_H
#define FXNVRATIO_H

#include <math.h>
#include <string.h>
#ifndef FXNVSPEC_H
#include "fxnvspec.h"
#endif

/* fxnv10.h's modes (fxnvsetup.h ties them) */
#define FXNVR_MODE_FLAT  1
#define FXNVR_MODE_RATIO 2

#define FXNVR_SAMPLES    32         /* H0's samples, through the index list */
#define FXNVR_COH_DEG    10.0       /* coherent: every referenced H within this of H0 */
#define FXNVR_CULL_MARGIN 2.0       /* the cull's margin over f's cut-off */
#define FXNVR_CULL_MAX   89.0       /* t < 90: the cone around H0 is convex */
#define FXNVR_FAR_DEG    75.0       /* the ratio ends here: the effective lobe beyond */
#define FXNVR_DENOM_MIN  (1.0 / 16.0)   /* f_c(z.H0) below this: G = 1 (Appendix C) */
#define FXNVR_SPAN_MAX   (1u << 20) /* index lists spanning more: no mask, no cull */
#define FXNVR_NULL_INDEX 255        /* SetNormalPalette's null normal (128, 128, 128) */
#define FXNVR_FLAT_TOL   1          /* _flat: every channel within this of (128, 128, 255) */

/* ---- the rule a P4 is classified with ------------------------------------------ */

/* fxnvspec.h fxnvs_state's P4 rule for mode m: S4 drew P4 by S1's zero rule in
 * every mode but flat; S5 draws it in the ratio mode too */
static __inline int
fxnvr_p4_rule(int m)
{
   return (m == FXNVR_MODE_FLAT || m == FXNVR_MODE_RATIO) ? FXNVS_P4_FLAT : FXNVS_P4_ZERO;
}

/* ---- H ------------------------------------------------------------------------- */

#define FXNVR_H_OK   0
#define FXNVR_H_ZERO 1     /* every component below 2^-50 in magnitude */
#define FXNVR_H_BAD  2     /* a component Inf, NaN or at least 2^60 */

/* the class of H (3 floats), read on the bits: the squares of an OK H's
 * components neither overflow nor go denormal */
static __inline int
fxnvr_h_class(const float *h)
{
   unsigned int b[3];
   int i, tiny = 0;
   memcpy(b, h, sizeof(b));
   for (i = 0; i < 3; i++) {
      const unsigned int m = b[i] & 0x7fffffffu;
      if (m >= 0x5d800000u)
         return FXNVR_H_BAD;
      if (m < 0x26800000u)
         tiny++;
   }
   return tiny == 3 ? FXNVR_H_ZERO : FXNVR_H_OK;
}

/* ---- the index list -------------------------------------------------------------- */

/* index i of a list of tsize-byte indices (1, 2 or 4) */
static __inline unsigned int
fxnvr_index(const unsigned char *idx, int tsize, unsigned int i)
{
   if (tsize == 1)
      return idx[i];
   if (tsize == 2) {
      unsigned short s;
      memcpy(&s, idx + 2u * i, 2);
      return s;
   }
   {
      unsigned int u;
      memcpy(&u, idx + 4u * (size_t) i, 4);
      return u;
   }
}

/* the smallest and largest index of the list (count > 0) */
static __inline void
fxnvr_range(const unsigned char *idx, int tsize, unsigned int count, unsigned int *lo,
            unsigned int *hi)
{
   unsigned int i, a = 0xffffffffu, b = 0;
   for (i = 0; i < count; i++) {
      const unsigned int v = fxnvr_index(idx, tsize, i);
      if (v < a)
         a = v;
      if (v > b)
         b = v;
   }
   *lo = a;
   *hi = b;
}

/* the byte mask of the vertices the list references (mask[v - lo], span bytes,
 * cleared here); returns how many distinct ones */
static __inline unsigned int
fxnvr_mark(const unsigned char *idx, int tsize, unsigned int count, unsigned int lo,
           unsigned int span, unsigned char *mask)
{
   unsigned int i, n = 0;
   memset(mask, 0, span);
   for (i = 0; i < count; i++) {
      const unsigned int k = fxnvr_index(idx, tsize, i) - lo;
      if (!mask[k]) {
         mask[k] = 1;
         n++;
      }
   }
   return n;
}

/* H0 from at most 32 samples - positions k count / 32 of the index list, or
 * of the slots [0, count) when idx is NULL - skipping H that are not OK;
 * returns the samples used, 0 when there is no direction (h0 then 0) */
static __inline unsigned int
fxnvr_mean(const unsigned char *h, unsigned int stride, const unsigned char *idx, int tsize,
           unsigned int count, float h0[3])
{
   const unsigned int ns = count < FXNVR_SAMPLES ? count : FXNVR_SAMPLES;
   double sx = 0.0, sy = 0.0, sz = 0.0, l;
   unsigned int k, good = 0;
   for (k = 0; k < ns; k++) {
      const unsigned int p = count <= FXNVR_SAMPLES ? k
                           : (unsigned int) (((unsigned long long) k * count) / FXNVR_SAMPLES);
      const unsigned int v = idx ? fxnvr_index(idx, tsize, p) : p;
      const float *H = (const float *) (h + (size_t) v * stride);
      double x, y, z, r;
      if (fxnvr_h_class(H) != FXNVR_H_OK)
         continue;
      x = H[0];
      y = H[1];
      z = H[2];
      r = 1.0 / sqrt(x * x + y * y + z * z);
      sx += x * r;
      sy += y * r;
      sz += z * r;
      good++;
   }
   l = sx * sx + sy * sy + sz * sz;
   if (!good || !(l > 1e-12)) {
      h0[0] = h0[1] = h0[2] = 0.0f;
      return 0;
   }
   l = 1.0 / sqrt(l);
   h0[0] = (float) (sx * l);
   h0[1] = (float) (sy * l);
   h0[2] = (float) (sz * l);
   return good;
}

/* the spread pass: every vertex mask marks (mask NULL: every slot of [0,
 * span)), its H against h0 - coherent when within the angle whose cos^2 is
 * c2a, cullable within c2b (c2b < 0: no cull test). *coh and *cull come back
 * 1 only when every vertex passed; *bad 1 when the pass met a zero-length,
 * Inf or NaN H (both fail there, and the pass stops). The pass also stops
 * once both have failed, so a bad H after that point is not seen: *bad (and
 * fxnvsetup.h's FXNVR_C_BADH) undercounts bad H, never the decision, which
 * is the same either way (no cull, not coherent). */
static __inline void
fxnvr_spread(const unsigned char *h, unsigned int stride, const unsigned char *mask,
             unsigned int lo, unsigned int span, const float h0[3], float c2a, float c2b,
             int *bad, int *coh, int *cull)
{
   unsigned int i;
   int a = 1, b = c2b >= 0.0f, z = 0;
   for (i = 0; i < span && (a || b); i++) {
      const float *H;
      float d, l2;
      if (mask && !mask[i])
         continue;
      H = (const float *) (h + (size_t) (lo + i) * stride);
      if (fxnvr_h_class(H) != FXNVR_H_OK) {
         z = 1;
         a = b = 0;
         break;
      }
      d = h0[0] * H[0] + h0[1] * H[1] + h0[2] * H[2];
      l2 = H[0] * H[0] + H[1] * H[1] + H[2] * H[2];
      if (!(d >= 0.0f && d * d >= c2a * l2))
         a = 0;
      if (b && !(d >= 0.0f && d * d >= c2b * l2))
         b = 0;
   }
   *bad = z;
   *coh = a;
   *cull = b;
}

/* the cull's t (degrees): theta0 - beta_max - (31.4 + 2), at most 89; no cull
 * when it is not above 0 */
static __inline double
fxnvr_cull_t(double theta0, double beta)
{
   const double t = theta0 - beta - (FXNVS_F_CUT + FXNVR_CULL_MARGIN);
   return t > FXNVR_CULL_MAX ? FXNVR_CULL_MAX : t;
}

/* degrees of the angle whose cosine is c */
static __inline double
fxnvr_deg(double c)
{
   if (c > 1.0)
      c = 1.0;
   if (c < -1.0)
      c = -1.0;
   return acos(c) * (180.0 / FXNVS_PI);
}

/* ---- the lobe and the G table ---------------------------------------------------- */

/* the lobe for H0 (its z): the narrowest with f_c(z.H0) >= 1/2, *shift 2; else
 * up to 75 degrees the 75-degree lobe, *shift 4; else -1 (the effective lobe) */
static __inline int
fxnvr_pick(double h0z, int *shift)
{
   int l;
   if (h0z > 1.0)
      h0z = 1.0;
   if (h0z < -1.0)
      h0z = -1.0;
   for (l = 0; l < FXNVS_NLOBES; l++)
      if (fxnvs_fc_cos(l, h0z) >= 0.5) {
         *shift = 2;
         return l;
      }
   if (fxnvr_deg(h0z) <= FXNVR_FAR_DEG) {
      *shift = 4;
      return FXNVS_NLOBES - 1;
   }
   *shift = 0;
   return -1;
}

/* the byte of G at shift s: top six bits round(63 G / s), clamped to 0..63 */
static __inline unsigned char
fxnvr_g_byte(double G, int shift)
{
   const double t = 63.0 * G / (double) shift + 0.5;
   const int v6 = t >= 63.0 ? 63 : t <= 0.0 ? 0 : (int) t;
   return (unsigned char) (v6 << 2);
}

/* the 8 bits the board reads back from a byte the 6666 table keeps the top
 * six of: (v6 << 2) | (v6 >> 4) - G = 1 reads 130 at s = 2, 65 at s = 4 */
static __inline unsigned int
fxnvr_g_read(unsigned int byte)
{
   const unsigned int v6 = (byte >> 2) & 63u;
   return (v6 << 2) | (v6 >> 4);
}

/* the G table for H0 with lobe and shift, from the bump map's decoded normals
 * (fxd3pal.h fxd3p_normals: 2c - 255 per channel): G_k = f(N_k.H0) / f_c(z.H0)
 * (1 where that denominator is under 1/16), at most shift, its byte in every
 * channel */
static __inline void
fxnvr_g_table(const int (*n)[4], const float h0[3], int lobe, int shift, unsigned int out[256])
{
   const double den = fxnvs_fc_cos(lobe, (double) h0[2]);
   int k;
   for (k = 0; k < 256; k++) {
      const double x = ((double) n[k][0] * h0[0] + (double) n[k][1] * h0[1]
                        + (double) n[k][2] * h0[2]) / 255.0;
      double G = den >= FXNVR_DENOM_MIN ? fxnvs_f(x) / den : 1.0;
      if (G > (double) shift)
         G = (double) shift;
      out[k] = (unsigned int) fxnvr_g_byte(G, shift) * 0x01010101u;
   }
}

/* the palette record's key of a G table (fxnvhw.h: an NV table's key is its
 * kind tag, without FXD3P_KEY_VALID) */
static __inline unsigned int
fxnvr_g_key(int lobe, int shift)
{
   return FXNVH_PAL_SPEC | ((unsigned int) lobe << 4) | (unsigned int) shift;
}

/* whether the table already holds the G table of key for H0 (its float bits
 * in lq) from source table src at generation gen */
static __inline int
fxnvr_g_keep(int inhw, unsigned int hwkey, const void *hwsrc, unsigned long hwgen,
             const int hwlq[3], unsigned int key, const int lq[3], const void *src,
             unsigned long gen)
{
   return inhw && hwkey == key && hwsrc == src && hwgen == gen
       && hwlq[0] == lq[0] && hwlq[1] == lq[1] && hwlq[2] == lq[2];
}

/* P4's program with the ratio: the bump map's G (the palette's alpha) on the
 * upstream TMU, passed; the lobe's alpha times it on the downstream TMU,
 * shifted x2 (shift 2) or x4; the frame buffer takes the texture alpha - A's
 * two-TMU program (fxnvhw.h) with the shift */
static __inline void
fxnvr_program(int shift, struct fxnvh_prog *p)
{
   fxnvh_program(FXNVH_ST_NV_AMB, FXNVM_V_NONE, 0, p);
   p->dn_a.shift = (unsigned char) (shift == 4 ? 2 : 1);
}

/* ---- the map's normals: beta_max, its class, _flat --------------------------------- */

/* f is above 0 exactly where x = N.H is above this: (2 + sqrt 2) / 4, cos 31.40 */
#define FXNVR_XCUT 0.85355339059327373
/* the longest H an 8-bit normalisation cube gives: a texel 128 + 127 n
 * (rounded; fxsetup.c FXCM_KIND_NORM) expands (2c - 255) / 255 to at most
 * 1.0097 long, and a bilinear blend of texels is no longer than its longest */
#define FXNVR_HLEN 1.01

/* the angle (degrees) from a normal of length l (of 1) inside which it lights
 * some H of length up to FXNVR_HLEN: acos(XCUT / (l HLEN)); -1 when it lights
 * none (l HLEN <= XCUT, so |N.H| <= XCUT everywhere) */
static __inline double
fxnvr_lit_deg(double l)
{
   const double c = FXNVR_XCUT / (l * FXNVR_HLEN);
   if (!(c < 1.0))
      return -1.0;
   return fxnvr_deg(c);
}

/* beta_max: the largest tilt (degrees) of the entries used that can light,
 * each widened by what its length adds to the angle it lights within (0 for
 * a length up to 1: the cull's margin covers that; design 6.4's 33.4 = 31.4 +
 * 2). An entry too short to light anything (fxnvr_lit_deg < 0) is not
 * counted: DOOM 3's index 255, the null normal (128, 128, 128), decodes to
 * (1, 1, 1) and is one (design 3.5 skips index 255 by number; a map with its
 * own palette may hold a real normal there, and this counts it). The cull
 * then holds for every entry, of any length: N.H <= l HLEN cos(angle) <= XCUT
 * once the angle between them is at least fxnvr_lit_deg(l), and a bilinear
 * blend of entries is a weighted sum of their N.H */
static __inline double
fxnvr_beta_max(const unsigned char used[256], const int (*n)[4])
{
   const double a1 = fxnvr_lit_deg(1.0);
   double b = 0.0;
   int k;
   for (k = 0; k < 256; k++) {
      double l, a, t;
      if (!used[k])
         continue;
      l = sqrt((double) n[k][0] * n[k][0] + (double) n[k][1] * n[k][1]
               + (double) n[k][2] * n[k][2]) / 255.0;
      a = fxnvr_lit_deg(l);
      if (a < 0.0)
         continue;
      t = fxnvr_deg((double) n[k][2] / (255.0 * l));
      if (a > a1)
         t += a - a1;
      if (t > b)
         b = t;
   }
   return b;
}

/* E(0) of a map: the mean of f(N_k.z) over its base level's histogram (255 not
 * counted); 1 for an empty histogram (a flat map's) */
static __inline double
fxnvr_map_e0(const unsigned long hist[256], const int (*n)[4])
{
   double s = 0.0, w = 0.0;
   int k;
   for (k = 0; k < 256; k++) {
      if (!hist[k] || k == FXNVR_NULL_INDEX)
         continue;
      s += (double) hist[k] * fxnvs_f((double) n[k][2] / 255.0);
      w += (double) hist[k];
   }
   return w > 0.0 ? s / w : 1.0;
}

/* a texel of DOOM 3's _flat (R_FlatNormalImage: 128, 128, 255): every channel
 * within FXNVR_FLAT_TOL - the texel as the driver stores it and the board
 * reads it, so a 16-bit copy (128 has no 5-bit value within 1: 123 or 132)
 * is not _flat, and takes the other unpaletted maps' class */
static __inline int
fxnvr_flat_texel(int r, int g, int b)
{
   return r >= 128 - FXNVR_FLAT_TOL && r <= 128 + FXNVR_FLAT_TOL
       && g >= 128 - FXNVR_FLAT_TOL && g <= 128 + FXNVR_FLAT_TOL
       && b >= 255 - FXNVR_FLAT_TOL;
}

/* the tilt (degrees) of an RGB texel's normal (2c - 255 per channel) */
static __inline double
fxnvr_texel_tilt(int r, int g, int b)
{
   const double x = 2.0 * r - 255.0, y = 2.0 * g - 255.0, z = 2.0 * b - 255.0;
   const double l = sqrt(x * x + y * y + z * z);
   return l > 0.0 ? fxnvr_deg(z / l) : 180.0;
}

/* ---- the effective-lobe classes ---------------------------------------------------- */

#define FXNVR_NCLASS      4
#define FXNVR_CLASS_UNPAL 1         /* the 20-degree class: unpaletted maps (design 3.5) */
#define FXNVR_CLASS_SIZE  256       /* a class table's side (the design's 64 blurs the peak) */
#define FXNVR_EFF_DEG     80.0      /* the widest half-width: tan 80, the lobes' cap */
#define FXNVR_TILT_CAP    70.0      /* degrees, as the design's model caps the law */
#define FXNVR_NBETA       140       /* 0.5-degree tilt bins over [0, 70); then the cap */
#define FXNVR_NPHI        64        /* azimuth midpoints over [0, pi) */
#define FXNVR_CURVE_N     181       /* E at 0, 0.5, ... 90 degrees */

/* class c's median tilt: 10, 20, 30, 40 degrees */
static __inline double
fxnvr_class_median(int c)
{
   return 10.0 * (double) (c + 1);
}

/* the law's weights: bin j < 140 the probability of [j/2, j/2 + 1/2) degrees,
 * bin 140 the mass from 70 on (capped there) - they sum to 1 */
static __inline void
fxnvr_tilt_weights(int c, double w[FXNVR_NBETA + 1])
{
   const double s = fxnvr_class_median(c) / sqrt(2.0 * log(2.0));
   const double a = 1.0 / (2.0 * s * s);
   int j;
   for (j = 0; j < FXNVR_NBETA; j++) {
      const double b0 = 0.5 * j, b1 = b0 + 0.5;
      w[j] = exp(-b0 * b0 * a) - exp(-b1 * b1 * a);
   }
   w[FXNVR_NBETA] = exp(-FXNVR_TILT_CAP * FXNVR_TILT_CAP * a);
}

/* the tilt bin j stands for (degrees) */
static __inline double
fxnvr_beta_mid(int j)
{
   return j < FXNVR_NBETA ? 0.5 * j + 0.25 : FXNVR_TILT_CAP;
}

/* E(0) of class c: sum_j w_j f(cos beta_j) */
static __inline double
fxnvr_class_e0(int c)
{
   double w[FXNVR_NBETA + 1], e = 0.0;
   int j;
   fxnvr_tilt_weights(c, w);
   for (j = 0; j <= FXNVR_NBETA; j++)
      e += w[j] * fxnvs_f(cos(fxnvr_beta_mid(j) * (FXNVS_PI / 180.0)));
   return e;
}

/* the class whose E(0) is nearest e0 (the lower on a tie) */
static __inline int
fxnvr_class_pick(double e0)
{
   int c, best = 0;
   double bd = 1e30;
   for (c = 0; c < FXNVR_NCLASS; c++) {
      const double d = fabs(e0 - fxnvr_class_e0(c));
      if (d < bd) {
         bd = d;
         best = c;
      }
   }
   return best;
}

/* the same pick against the classes' E(0) taken once (fxnvsetup.h keeps them) */
static __inline int
fxnvr_class_pick_e0(const double e0c[FXNVR_NCLASS], double e0)
{
   int c, best = 0;
   double bd = 1e30;
   for (c = 0; c < FXNVR_NCLASS; c++) {
      const double d = fabs(e0 - e0c[c]);
      if (d < bd) {
         bd = d;
         best = c;
      }
   }
   return best;
}

/* class c's curve: E at theta = g / 2 degrees, g = 0 .. 180 - the law's
 * weighted azimuth mean of f(cos b cos t + sin b sin t cos phi) */
static __inline void
fxnvr_class_curve(int c, float curve[FXNVR_CURVE_N])
{
   double w[FXNVR_NBETA + 1], cb[FXNVR_NBETA + 1], sb[FXNVR_NBETA + 1], cp[FXNVR_NPHI];
   int g, j, m;
   fxnvr_tilt_weights(c, w);
   for (j = 0; j <= FXNVR_NBETA; j++) {
      const double b = fxnvr_beta_mid(j) * (FXNVS_PI / 180.0);
      cb[j] = cos(b);
      sb[j] = sin(b);
   }
   for (m = 0; m < FXNVR_NPHI; m++)
      cp[m] = cos(((double) m + 0.5) * FXNVS_PI / (double) FXNVR_NPHI);
   for (g = 0; g < FXNVR_CURVE_N; g++) {
      const double t = 0.5 * g * (FXNVS_PI / 180.0), ct = cos(t), st = sin(t);
      double e = 0.0;
      for (j = 0; j <= FXNVR_NBETA; j++) {
         const double p = cb[j] * ct, q = sb[j] * st;
         double a = 0.0;
         if (fxnvs_f(p + q) <= 0.0)
            continue;            /* f rises with x: 0 at the largest x, 0 at all */
         for (m = 0; m < FXNVR_NPHI; m++)
            a += fxnvs_f(p + q * cp[m]);
         e += w[j] * a / (double) FXNVR_NPHI;
      }
      curve[g] = (float) e;
   }
}

/* the curve at th degrees, linearly between its points */
static __inline double
fxnvr_curve_at(const float curve[FXNVR_CURVE_N], double th)
{
   const double g = th * 2.0;
   int i;
   if (!(g > 0.0))
      return curve[0];
   if (g >= (double) (FXNVR_CURVE_N - 1))
      return curve[FXNVR_CURVE_N - 1];
   i = (int) g;
   return curve[i] + (g - (double) i) * (curve[i + 1] - curve[i]);
}

/* class c's table half-width (degrees): theta_c + 3, capped at 80, theta_c the
 * last point of its curve where 255 E >= 0.5 - 49, 70.5, 89.5 and 90 degrees
 * (tests/native test_icd_nv10_ratio.c the_effective_classes derives them from
 * the curves); beyond theta_c the class rounds to 0, as the outer ring does */
static __inline double
fxnvr_class_deg(int c)
{
   return c == 0 ? 52.0 : c == 1 ? 73.5 : FXNVR_EFF_DEG;
}

/* class c's half-width R_c, and its coordinates' k = 1/(2 R_c) */
static __inline double
fxnvr_R_cls(int c)
{
   return tan(fxnvr_class_deg(c) * (FXNVS_PI / 180.0));
}

static __inline float
fxnvr_k_cls(int c)
{
   return (float) (1.0 / (2.0 * fxnvr_R_cls(c)));
}

/* class c's table from its curve: 256 x 256 bytes, row j = v, column i = u,
 * round(255 E(theta)) at the lobes' texel centres over [-R_c, R_c]^2 (fxnvspec.h
 * fxnvs_table), the outer ring 0. E depends on u^2 + v^2 alone, and u at
 * column n - 1 - i is -u at column i, so one octant is computed (i <= j < n/2:
 * 8,256 of the 65,536 texels) and written to its eight mirror images */
static __inline void
fxnvr_class_table(const float curve[FXNVR_CURVE_N], int c, unsigned char *out)
{
   const int n = FXNVR_CLASS_SIZE, m = FXNVR_CLASS_SIZE - 1;
   const double R = fxnvr_R_cls(c), step = 2.0 * R / (double) n;
   int i, j;
   for (j = 0; j < n / 2; j++) {
      const double v = ((double) j + 0.5) * step - R;
      for (i = 0; i <= j; i++) {
         const double u = ((double) i + 0.5) * step - R;
         unsigned char x = 0;      /* i = 0: the outer ring (j = 0 only with i = 0) */
         if (i > 0) {
            const double t = 255.0 * fxnvr_curve_at(curve, fxnvr_deg(1.0 / sqrt(1.0 + u * u
                                                                              + v * v))) + 0.5;
            const int b = (int) t;
            x = (unsigned char) (b < 0 ? 0 : b > 255 ? 255 : b);
         }
         out[j * n + i] = out[i * n + j] = x;
         out[j * n + (m - i)] = out[i * n + (m - j)] = x;
         out[(m - j) * n + i] = out[(m - i) * n + j] = x;
         out[(m - j) * n + (m - i)] = out[(m - i) * n + (m - j)] = x;
      }
   }
}

/* ---- the analysis and the decision --------------------------------------------------- */

#define FXNVR_MAP_RATIO 0   /* two TMUs: the lobe x G */
#define FXNVR_MAP_EFF   1   /* the effective lobe (a class table), one TMU */
#define FXNVR_MAP_FLAT  2   /* the true lobe, G = 1 (_flat), one TMU */
#define FXNVR_MAP_CULL  3   /* F = 0: not drawn, its P5s skipped */
#define FXNVR_MAP_ZERO  4   /* unit 1 not the normalisation cube, < 3 coordinates: S4's
                             * zero corner (source alpha 0, design 5.5), one TMU */
#define FXNVR_NMAP      5

#define FXNVR_EFF_INCOH 0   /* paletted: H spread over 10 degrees, or no direction */
#define FXNVR_EFF_FAR   1   /* paletted: H0 beyond 75 degrees */
#define FXNVR_EFF_UNPAL 2   /* unpaletted, not _flat */
#define FXNVR_EFF_ONE   3   /* paletted and coherent, but no second TMU */
#define FXNVR_NEFF      4

#define FXNVR_SRC_PAL   0   /* the bump map is paletted */
#define FXNVR_SRC_FLAT  1   /* unpaletted _flat */
#define FXNVR_SRC_OTHER 2   /* any other unpaletted map */

struct fxnvr_an {
   unsigned int nref;       /* distinct referenced vertices */
   unsigned int nsamp;      /* H0's samples (0: no direction) */
   float h0[3];
   double theta0;           /* degrees from z; 180 with no direction */
   int bad;                 /* the spread pass met a zero-length, Inf or NaN H */
   int coherent;            /* every referenced H within 10 degrees of H0 */
   int cull;                /* every referenced H within the cull's t (it was asked) */
};

struct fxnvr_dec {
   int map;                 /* FXNVR_MAP_* */
   int lobe, shift;         /* RATIO: the lobe and 2 or 4; FLAT: lobe 0 */
   int cls, why;            /* EFF: the class and FXNVR_EFF_* */
   float h0[3];
   double theta0;
};

/* one draw's analysis: H0 from the index list's samples (idx NULL: the slots
 * [0, count)), then the spread pass over what mask marks (NULL: the slots
 * [lo, lo + span)), with the cull's test when cullable and t > 0 (beta: the
 * map's beta_max) */
static __inline void
fxnvr_analyse(const unsigned char *h, unsigned int stride, const unsigned char *idx, int tsize,
              unsigned int count, const unsigned char *mask, unsigned int lo, unsigned int span,
              unsigned int nref, int cullable, double beta, struct fxnvr_an *an)
{
   const double c10 = cos(FXNVR_COH_DEG * (FXNVS_PI / 180.0));
   float c2b = -1.0f;
   an->nref = nref;
   an->bad = 0;
   an->coherent = 0;
   an->cull = 0;
   an->theta0 = 180.0;
   an->nsamp = fxnvr_mean(h, stride, idx, tsize, count, an->h0);
   if (!an->nsamp)
      return;
   an->theta0 = fxnvr_deg((double) an->h0[2]);
   if (cullable) {
      const double t = fxnvr_cull_t(an->theta0, beta);
      if (t > 0.0) {
         const double c = cos(t * (FXNVS_PI / 180.0));
         c2b = (float) (c * c);
      }
   }
   fxnvr_spread(h, stride, mask, lo, span, an->h0, (float) (c10 * c10), c2b, &an->bad,
                &an->coherent, &an->cull);
}

/* the decision for a draw of source src (FXNVR_SRC_*) with its analysis; two:
 * the board can draw the ratio (two TMUs, the combine extension); zero: unit
 * 1 is not the normalisation cube or has fewer than 3 coordinates (the caller
 * then asked no cull test); cls: a paletted map's class */
static __inline void
fxnvr_decide(int src, int two, int zero, const struct fxnvr_an *an, int cls,
             struct fxnvr_dec *d)
{
   d->h0[0] = an->h0[0];
   d->h0[1] = an->h0[1];
   d->h0[2] = an->h0[2];
   d->theta0 = an->theta0;
   d->lobe = 0;
   d->shift = 0;
   d->cls = 0;
   d->why = 0;
   if (zero) {
      d->map = FXNVR_MAP_ZERO;
      return;
   }
   if (an->cull) {
      d->map = FXNVR_MAP_CULL;
      return;
   }
   if (src == FXNVR_SRC_FLAT) {
      d->map = FXNVR_MAP_FLAT;
      d->lobe = FXNVS_LOBE_FLAT;
      return;
   }
   d->map = FXNVR_MAP_EFF;
   if (src != FXNVR_SRC_PAL) {
      d->cls = FXNVR_CLASS_UNPAL;
      d->why = FXNVR_EFF_UNPAL;
      return;
   }
   d->cls = cls;
   if (!an->nsamp || !an->coherent) {
      d->why = FXNVR_EFF_INCOH;
      return;
   }
   d->lobe = fxnvr_pick((double) an->h0[2], &d->shift);
   if (d->lobe < 0) {
      d->lobe = 0;
      d->shift = 0;
      d->why = FXNVR_EFF_FAR;
      return;
   }
   if (!two) {
      d->lobe = 0;
      d->shift = 0;
      d->why = FXNVR_EFF_ONE;
      return;
   }
   d->map = FXNVR_MAP_RATIO;
}

/* the decision of a run with no readable call (design 3.5): its texture's
 * alone - never culled, never the ratio (H0 unknown) */
static __inline void
fxnvr_decide_tex(int src, int zero, int cls, struct fxnvr_dec *d)
{
   struct fxnvr_an an;
   memset(&an, 0, sizeof(an));
   an.theta0 = 180.0;
   fxnvr_decide(src, 0, zero, &an, cls, d);
}

/* ---- the P5 partner skip (design 6.4) -------------------------------------------------- */

/* a GL call's partner key: its vertex array (pointer, stride) and index list
 * (pointer, type, count) */
struct fxnvr_key {
   const void *v;
   int vstride;
   const void *idx;
   int type;
   int count;
};

struct fxnvr_skip {
   int armed;
   struct fxnvr_key key;
};

static __inline int
fxnvr_key_eq(const struct fxnvr_key *a, const struct fxnvr_key *b)
{
   return a->v == b->v && a->vstride == b->vstride && a->idx == b->idx && a->type == b->type
       && a->count == b->count;
}

/* a culled P4 run: armed with its call's key */
static __inline void
fxnvr_skip_arm(struct fxnvr_skip *s, const struct fxnvr_key *k)
{
   s->armed = 1;
   s->key = *k;
}

/* a COLOR run (P3/P5's program) of a call with key k (NULL: no recorded call):
 * skipped when armed with the same key */
static __inline int
fxnvr_skip_color(const struct fxnvr_skip *s, const struct fxnvr_key *k)
{
   return s->armed && k && fxnvr_key_eq(&s->key, k);
}

/* after every run: one that writes alpha, and was neither the culled P4 nor a
 * skipped P5, ends the sequence */
static __inline void
fxnvr_skip_after(struct fxnvr_skip *s, int culled, int skipped, int alpha_writes)
{
   if (s->armed && !culled && !skipped && alpha_writes)
      s->armed = 0;
}

/* ---- the driver's state ------------------------------------------------------------------ */

/* what a P4 setup set up when it could make no table (fxnvsetup.h: S1's setup) */
#define FXNVR_MAP_NONE  (-1)

/* a GL call being drawn (fxnvdraw.c's glDrawElements / glDrawRangeElements):
 * its index list (resolved through the element buffer), its partner key, and
 * unit 1's array as it was at the call - the TNL module re-points the arrays
 * while it draws (tnl_compact's rebase and gather, the vertex-buffer guard),
 * so the array is taken before it runs; the GL state that decides whether
 * the pipeline reads that array as it is (a texture matrix, texgen, a vertex
 * program) is read when the call's first P4 run is decided */
struct fxnvr_call {
   unsigned long seq;              /* its number (never 0) */
   int active;                     /* the call is being drawn */
   const unsigned char *idx;
   int tsize;                      /* 1, 2 or 4 */
   unsigned int count;
   const unsigned char *h;         /* unit 1's array: enabled, GL_FLOAT, 3 or more
                                    * components; NULL when it is not */
   unsigned int hstride;
   unsigned long hlimit;           /* its bytes from h, in a buffer object; 0: client memory */
   int hsize;                      /* its components when enabled (0: disabled) */
   struct fxnvr_key key;
};

/* a bump map's facts for the ratio mode (fxnvsetup.h fxnvr_tex_get), hung on
 * its tfxTexInfo (nvrTex) in the ratio mode only; valid is cleared by every
 * glTexImage / glTexSubImage / glCompressedTexImage into it (fxnvdraw.c's
 * ratio-mode wrappers of the driver's hooks) */
struct fxnvr_tex {
   int valid;                      /* the texel facts are taken */
   int src;                        /* FXNVR_SRC_* */
   float flatbeta;                 /* _flat: its texels' largest tilt (degrees) */
   unsigned char used[256];        /* the indices any level uses */
   unsigned long hist[256];        /* the base level's histogram */
   /* from the palette: source table psrc at generation pgen */
   int pvalid;
   const void *psrc;
   unsigned long pgen;
   double beta;                    /* beta_max (degrees) */
   int cls;                        /* the class nearest its E(0) */
};

/* the context's state in the ratio mode (fxMesa->nvr; NULL in every other) */
struct fxnvr_ctx {
   unsigned long seq;              /* the calls' counter */
   struct fxnvr_call call;         /* the call being drawn */
   int decided;                    /* dec holds a decision */
   unsigned long dseq;             /* the call dec was decided for (0: a run with none) */
   struct fxnvr_dec dec;           /* what the texture setup and the render start read */
   /* the last texture setup: the decision it was asked for (setreq and the
    * lobe, shift and class), what it set up (setmap: a ratio setup that
    * failed sets up the effective lobe, FXNVR_EFF_ONE), its table and k */
   int setreq, setmap, setlobe, setshift, setcls, setwhy;
   void *settab;                   /* gl_texture_object; NULL: none */
   float setk;
   struct fxnvr_skip skip;
   unsigned char *mask;            /* the spread pass's byte mask */
   unsigned int maskcap;
   int inrun;                      /* inside fxnvdraw.c's pipeline run */
   int culled, skipped;            /* this run: a culled P4, a skipped P5 */
   void *cls[FXNVR_NCLASS];        /* the class tables made (gl_texture_object) */
   float s1[4];                    /* TMU1's scale before a ratio draw set the bump map's */
   int put1;
};

/* ---- the counters (fxnvdraw.c's "nv10 ratio" line) ------------------------------------------ */

#define FXNVR_C_RATIO2   0    /* + lobe 0..3: P4 runs drawn with the ratio, x2 */
#define FXNVR_C_RATIO4   4    /* P4 runs with the 75-degree lobe, x4 */
#define FXNVR_C_EFF      5    /* + class 0..3: P4 runs with the effective lobe */
#define FXNVR_C_EFFWHY   9    /* + FXNVR_EFF_*: why */
#define FXNVR_C_FLAT     13   /* P4 runs on _flat (the true lobe) */
#define FXNVR_C_CULLCALL 14   /* P4 calls culled */
#define FXNVR_C_CULLRUN  15   /* P4 runs culled */
#define FXNVR_C_SKIP     16   /* P5 runs skipped */
#define FXNVR_C_NOKEY    17   /* COLOR runs while armed with no recorded call: drawn */
#define FXNVR_C_GSENT    18   /* G tables sent */
#define FXNVR_C_GKEPT    19   /* G tables the table already held */
#define FXNVR_C_CLASS    20   /* class tables made */
#define FXNVR_C_CALLS    21   /* P4 calls decided from the whole call */
#define FXNVR_C_RUNS     22   /* P4 decisions with no readable call: the texture's mapping, no cull */
#define FXNVR_C_REUSE    23   /* P4 runs that took their call's decision again */
#define FXNVR_C_BADH     24   /* decisions whose spread pass met a zero, Inf or NaN H */
#define FXNVR_C_BIG      25   /* index lists spanning over FXNVR_SPAN_MAX, or no memory for the
                               * mask (the texture's mapping, no cull) */
#define FXNVR_C_OUTRUN   26   /* P4 setups outside a draw (a clear, a bitmap) */
#define FXNVR_C_SCANS    27   /* texture scans (used indices, histogram, _flat) */
#define FXNVR_C_PLACE    28   /* ratio setups that found the textures on the wrong TMUs */
#define FXNVR_C_NOTAB    29   /* P4 runs drawn by S1's setup: no table could be made */
#define FXNVR_C_NOTP8    30   /* ratio setups whose bump map is not stored P_8: no table to
                               * carry G (the effective lobe) */
#define FXNVR_C_ZERO     31   /* P4 runs at S4's zero corner (FXNVR_MAP_ZERO) */
#define FXNVR_C_DISARM   32   /* partner skips ended by an alpha writer */
#define FXNVR_C_IDX      33   /* indices the decisions read (range, mask) */
#define FXNVR_C_VTX      34   /* referenced vertices the spread passes could visit */
#define FXNVR_NC         35

#endif /* FXNVRATIO_H */
