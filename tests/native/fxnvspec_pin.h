/* fxnvspec.h - [retro3dfx 0.1.107-nv10] GL_NV_register_combiners for DOOM 3's
 * NV10 back end, step S4: P4, the specular pass, in the flat mode. The lobe
 * tables, the coordinates that read them, and the state and program P4 is
 * drawn with. Our own code (MIT, like the rest of the ICD); the design is
 * retro-agent voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md,
 * sections 3.3 to 3.5 and 5.4 to 5.6.
 *
 * Pure C - no Mesa, no Glide, no OpenGL header - so a host test compiles this
 * file as it is (retro-agent tests/native/fxnvspec_pin.h, a verbatim copy, and
 * tests/native/test_icd_nv10_spec.c, which checks the tables against the
 * design's numbers, the coordinates against H, and the whole pass - the
 * table read at the coordinates, the doubling blend - against
 * tests/native/nvref.h). It reads fxnvhw.h (S3's states and programs),
 * included here when not yet in. fxnvsetup.h applies it (fxsetup.c includes
 * that file) and ties its state number to the driver's at compile time.
 *
 * P4 (design 2.5, 3.3): dst.a = min(1, 2 F dst.a), F = f(N.H) with
 *   x = N.H, p = clamp(2x - 1), q = max(0, p)^2, F = max(0, clamp(2q - 1)),
 * i.e. 8x^2 - 8x + 1 above x = 0.8536 (31.4 degrees) and 0 below; the
 * doubling is the game's own blend, DST_ALPHA, SRC_ALPHA, with RGB writes off.
 *
 * The flat mode (design 3.4, 5.1): the true lobe, G = 1 - the specular term of
 * a flat normal, f(z.H^), read per pixel from a projective table on the TMU
 * that unit 1's coordinates feed (Glide's TMU0 in this driver: GL unit 1 is
 * carried in the vertex's first TMU slot, as S3's two-texture setups put
 * unit 1's texture on TMU0). No palette: the bump map (unit 0) is not
 * sampled, and the palette record is not touched. Exact for flat normal
 * maps; on bumpy maps it is about twice too bright at the highlight centre
 * and has nothing past 31.4 degrees (design 3.4) - the ratio mode (S5) is the
 * one that carries the bump detail.
 *
 * The tables (design 3.5): T_c(u, v) = f_c(1 / sqrt(1 + u^2 + v^2)) over
 * [-R_c, R_c]^2, f_c(theta) = f(cos(theta x 31.4 / c)) below c and 0 above,
 * R_c = tan(min(c + 3, 80) degrees); 8-bit alpha, texel (i, j) at
 * ((i + 1/2) 2R / n - R, (j + 1/2) 2R / n - R), its outer ring 0; 64x64 for
 * the 31.4- and 45-degree lobes, 128x128 for 60 and 75. The flat mode reads
 * the 31.4-degree one (c = 31.4: f_c is f itself).
 *
 * The coordinates (design 3.5), from each vertex's H (unit 1's array, w
 * ignored): s = Hx / (2R) + Hz / 2, t = Hy / (2R) + Hz / 2, q = Hz. The TMU's
 * per-pixel s/q, t/q is then the table position of (Hx/Hz, Hy/Hz); the
 * coordinates are linear in H, so the perspective-correct interpolation of
 * s, t, q interpolates H. Where Hz < 0 the TMU's W is negative, and tclampw
 * (Glide sets SST_TCLAMPW with every texture source, gtex.c) forces S = T = 0
 * there: the table's corner, in its zero ring - F = 0, which is right,
 * because no lobe below 90 degrees reaches there. A small positive Hz puts
 * s/q, t/q far outside the table, where the clamp reads the ring: 0 again.
 */
#ifndef FXNVSPEC_H
#define FXNVSPEC_H

#include <math.h>
#ifndef FXNVHW_H
#include "fxnvhw.h"
#endif

/* the state (fxdrv.h FXD3S_NV_SPEC; fxnvsetup.h checks the two are equal) */
#define FXNVS_ST_NV_SPEC 10

/* what P4 is drawn with, by RETROGL_NV10 (fxnvdraw.c fxnvHwState): S1's rule
 * (source alpha 0: "P4 adds nothing", the nospec mode's meaning, and the
 * ratio and fold modes until step S5 draws them), or the flat mode's lobe */
#define FXNVS_P4_ZERO 0
#define FXNVS_P4_FLAT 1

/* fallback reasons of a P4 drawn by the flat mode's program that cannot read
 * the lobe at its coordinates (design 3.5's table, 5.5): every vertex then
 * reads the table's zero corner (s = t = 0, q = 1), source alpha 0, as S1's
 * rule - counted per reason (fxnvdraw.c's "nv10 p4:" line) */
#define FXNVS_FB_NOTNORM 0   /* unit 1 is not DOOM 3's normalisation cube */
#define FXNVS_FB_SIZE    1   /* unit 1 has fewer than 3 coordinates */
#define FXNVS_FB_NOTABLE 2   /* no table: out of memory (the setup could not make it) */
#define FXNVS_NFB        3

/* ---- the lobes ------------------------------------------------------------- */

#define FXNVS_NLOBES 4
#define FXNVS_LOBE_FLAT 0        /* the flat mode's: the true lobe, 31.4 degrees */
#define FXNVS_F_CUT 31.4         /* degrees: where f reaches 0 (31.3997) */
#define FXNVS_PI 3.14159265358979323846

/* lobe i's cut-off c, degrees, and its table's side (functions, not arrays:
 * a file that includes this header and reads neither gets no unused data) */
static __inline double
fxnvs_lobe_deg(int lobe)
{
   return lobe == 0 ? 31.4 : lobe == 1 ? 45.0 : lobe == 2 ? 60.0 : 75.0;
}

static __inline int
fxnvs_lobe_size(int lobe)
{
   return lobe < 2 ? 64 : 128;
}

/* f: P4's term of x = N.H (design 3.3) */
static __inline double
fxnvs_f(double x)
{
   double p = 2.0 * x - 1.0, q;
   if (p > 1.0)
      p = 1.0;
   if (p < 0.0)
      p = 0.0;                   /* max(0, clamp(p)): the square reads p's positive part */
   q = 2.0 * p * p - 1.0;
   if (q > 1.0)
      q = 1.0;
   return q > 0.0 ? q : 0.0;
}

/* f_c at the angle whose cosine is x (theta = acos x), for lobe c: f's curve
 * stretched to end at c. Lobe 0 (c = 31.4) is f itself - no stretch, so its
 * table needs only a square root per texel. */
static __inline double
fxnvs_fc_cos(int lobe, double x)
{
   const double c = fxnvs_lobe_deg(lobe);
   double th;
   if (lobe == FXNVS_LOBE_FLAT)
      return fxnvs_f(x);
   th = acos(x > 1.0 ? 1.0 : x) * (180.0 / FXNVS_PI);
   if (th >= c)
      return 0.0;
   return fxnvs_f(cos(th * FXNVS_F_CUT / c * (FXNVS_PI / 180.0)));
}

/* R_c: the table's half-width, tan(min(c + 3, 80) degrees) */
static __inline double
fxnvs_R(int lobe)
{
   double a = fxnvs_lobe_deg(lobe) + 3.0;
   if (a > 80.0)
      a = 80.0;
   return tan(a * (FXNVS_PI / 180.0));
}

/* lobe's table, n x n bytes (n = fxnvs_lobe_size(lobe)), row j = v, column
 * i = u: round(255 f_c) at each texel centre, the outer ring 0 */
static __inline void
fxnvs_table(int lobe, unsigned char *out)
{
   const int n = fxnvs_lobe_size(lobe);
   const double R = fxnvs_R(lobe), step = 2.0 * R / (double) n;
   int i, j;
   for (j = 0; j < n; j++) {
      const double v = ((double) j + 0.5) * step - R;
      for (i = 0; i < n; i++) {
         const double u = ((double) i + 0.5) * step - R;
         double t;
         int b;
         if (i == 0 || j == 0 || i == n - 1 || j == n - 1) {
            out[j * n + i] = 0;
            continue;
         }
         t = 255.0 * fxnvs_fc_cos(lobe, 1.0 / sqrt(1.0 + u * u + v * v)) + 0.5;
         b = (int) t;
         out[j * n + i] = (unsigned char) (b < 0 ? 0 : b > 255 ? 255 : b);
      }
   }
}

/* ---- the coordinates ----------------------------------------------------------- */

/* k = 1 / (2 R) of a lobe, as the coordinates take it */
static __inline float
fxnvs_k(int lobe)
{
   return (float) (1.0 / (2.0 * fxnvs_R(lobe)));
}

/* the table coordinates of direction h (unit 1's x, y, z) with k = 1 / (2R),
 * in table units (s/q, t/q in [0, 1] across the table): s, t, 0, q. The driver
 * scales s and t by the table's Glide scale (fxnvsetup.h). */
static __inline void
fxnvs_coord(const float h[3], float k, float out[4])
{
   out[0] = h[0] * k + h[2] * 0.5f;
   out[1] = h[1] * k + h[2] * 0.5f;
   out[2] = 0.0f;
   out[3] = h[2];
}

/* the coordinates of a P4 that cannot read the lobe (FXNVS_FB_*): the table's
 * zero corner for every vertex */
static __inline void
fxnvs_coord_zero(float out[4])
{
   out[0] = 0.0f;
   out[1] = 0.0f;
   out[2] = 0.0f;
   out[3] = 1.0f;
}

/* ---- the state and the program --------------------------------------------------- */

/* The state of a draw under combiners (fxnvhw.h fxnvh_state), with P4 in mode
 * p4 (FXNVS_P4_*): in the flat mode a P4 whose units fit it (the matcher's
 * FXNVM_WHY_S2: unit 0 2D, unit 1 a cube) and that writes no R, G or B - the
 * program computes alpha alone (RGB writes are off in DOOM 3's pass, design
 * 2.5) - is drawn with the lobe on the combine extension; every other draw,
 * and P4 in any other mode, takes fxnvh_state's answer (S1's rule for P4). */
static __inline int
fxnvs_state(const struct fxnvh_in *in, int p4, unsigned int *why)
{
   if (p4 == FXNVS_P4_FLAT && in->cmbext && in->why == FXNVM_WHY_S2
       && in->kind == FXNVM_SPEC && !in->rgb) {
      *why = 0;
      return FXNVS_ST_NV_SPEC;
   }
   return fxnvh_state(in, why);
}

/* whether a state is one of the NV states (FXD3S_IS_NV), P4's with them */
static __inline int
fxnvs_is_nv(int st)
{
   return st == FXNVS_ST_NV_SPEC || fxnvh_is_nv(st);
}

/* the units the vertices carry: P4 flat unit 1's alone (the lobe's
 * coordinates come from H; the bump map is not sampled) */
static __inline unsigned int
fxnvs_emit_units(int st, unsigned int enabled)
{
   return st == FXNVS_ST_NV_SPEC ? (enabled & 2u) : fxnvh_emit_units(st, enabled);
}

/* P4 flat's program: G = the lobe's alpha - the texture's TMU passes its
 * alpha and the frame buffer takes the texture alpha, the Glide program of P1
 * (fxnvhw.h, FXNVH_ST_NV_FALLOFF) with the lobe as the texture. Every other
 * state: fxnvh_program. */
static __inline int
fxnvs_program(int st, int variant, int vertex, struct fxnvh_prog *p)
{
   if (st == FXNVS_ST_NV_SPEC)
      return fxnvh_program(FXNVH_ST_NV_FALLOFF, FXNVM_V_NONE, 0, p);
   return fxnvh_program(st, variant, vertex, p);
}

/* names, for the log */
static __inline const char *
fxnvs_state_name(int st)
{
   return st == FXNVS_ST_NV_SPEC ? "p4" : fxnvh_state_name(st);
}

static __inline const char *
fxnvs_fb_name(int r)
{
   switch (r) {
   case FXNVS_FB_NOTNORM: return "unit 1 not the normalisation cube";
   case FXNVS_FB_SIZE:    return "fewer than 3 coordinates";
   case FXNVS_FB_NOTABLE: return "no table";
   default:               return "?";
   }
}

#endif /* FXNVSPEC_H */
