/* test_icd_wbuf16.c
 *
 * ICD candidate 0.1.106-wbuf16 (2027-01-02, clean-room lane; fork
 * retro3dfx-gl branch retro3dfx-0107-wbuf16 a151e70 + the build tag 20d4630,
 * on 0.1.106 88d45a2, src/mesa/drivers/glide/fxwbuf.h): RETROGL_WBUFFER=1
 * depth-tests a 16-bit depth, 16-bit colour context with the chip's W-buffer
 * (fxdd.c grDepthBufferMode(GR_DEPTHBUFFER_WBUFFER)). OPT-IN, default off -
 * the user's decision; built, NOT yet on hardware.
 *
 * Asserted, for the code the driver runs (the pinned copy fxwbuf_pin.h, byte
 * for byte the branch's header - tests/python/test_icd_wbuf16_source.py):
 *
 * - THE SWITCH: unset, empty, 0 and the off words are OFF (0.1.106's Z-buffer);
 *   the on words are ON; an unknown value is OFF and named (known = 0);
 * - WHERE IT APPLIES (fxwb_applies): 16 depth bits, 15/16-bit colour, no AA,
 *   Glide at 16 bpp - every other context keeps the Z-buffer, with its reason;
 * - THE POLYGON OFFSET (fxwb_offset_level): a fill offset is the chip's bias
 *   in W-float steps, factor + units rounded (Quake III's decals, (-1, -2),
 *   get -3), clamped to the signed 16-bit zaColor field; a line/point offset,
 *   an unfilled polygon or swrast's triangles get none;
 * - THE DEPTH MAPPING, on a synthetic far-plane z-fight scene: two parallel
 *   planes 2 units apart, Quake III's near plane (4) and a far plane of 8192,
 *   at distances 500..8000. OLD (the Z-buffer, 0.1.106): GL window z x 65535,
 *   truncated as the chip stores it - the two planes share one depth value
 *   at most of those distances (the z-fight). NEW (a model of the Voodoo
 *   W-float, 4-bit exponent = leading zeros of 1/W in 0.32 fixed point,
 *   12-bit mantissa after the leading one, inverted so the value grows with
 *   distance): every distance separates them (2 steps at 4000 units, 16+ at 500).
 *
 * The W-float model is the format as documented (a 16-bit float of 1/W), not
 * a bit-exact copy of the silicon; the silicon is judged by the capture step
 * retro-agent voodoo-cleanroom/vcr-kmd/evidence/perf_0102/wbuf16/.
 */
#include "munit.h"
#include <math.h>
#include <stdint.h>
#include <string.h>

#include "fxdoom3_pin.h"
#include "fxwbuf_pin.h"

#define N(a) (sizeof (a) / sizeof (a)[0])

static const char *const unset_v[] = { NULL, "", " ", "\t" };
static const char *const off_v[] = { "0", "off", "no", "false", "OFF", " 0 ", "\tno" };
static const char *const on_v[] = { "1", "on", "yes", "true", "ON", " 1 ", "\tyes" };
static const char *const odd_v[] = { "2", "w", "wbuffer", "maybe", "01", "1x" };

TEST(the_switch_is_opt_in) {
   unsigned i;
   int known;
   CHECK_EQ_I(FXWB_DEFAULT, FXWB_OFF);
   for (i = 0; i < N(unset_v); i++) {
      known = -1;
      CHECK_EQ_I(fxwb_mode(unset_v[i], &known), FXWB_OFF);
      CHECK_EQ_I(known, 1);
   }
   for (i = 0; i < N(off_v); i++) {
      known = -1;
      CHECK_EQ_I(fxwb_mode(off_v[i], &known), FXWB_OFF);
      CHECK_EQ_I(known, 1);
   }
   for (i = 0; i < N(on_v); i++) {
      known = -1;
      CHECK_EQ_I(fxwb_mode(on_v[i], &known), FXWB_ON);
      CHECK_EQ_I(known, 1);
   }
   for (i = 0; i < N(odd_v); i++) {
      known = -1;
      CHECK_EQ_I(fxwb_mode(odd_v[i], &known), FXWB_OFF);
      CHECK_EQ_I(known, 0);
   }
   CHECK_EQ_I(fxwb_mode("1", NULL), FXWB_ON);   /* known may be NULL */
}

TEST(it_applies_only_to_a_16_bit_depth_16_bit_colour_context) {
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 16, 16, 16, 1), FXWB_USED);
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 16, 15, 16, 1), FXWB_USED);
   CHECK_EQ_I(fxwb_applies(FXWB_OFF, 16, 16, 16, 1), FXWB_NOT_ASKED);   /* the default */
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 0, 16, 16, 1), FXWB_NO_DEPTH);
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 24, 32, 32, 1), FXWB_NOT_Z16);      /* a 32-bit context */
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 16, 32, 32, 1), FXWB_NOT_C16);
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 16, 16, 16, 2), FXWB_AA);
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 16, 16, 16, 8), FXWB_AA);
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 16, 16, 32, 1), FXWB_GLIDE_BPP);    /* FX_GLIDE_BPP=32 */
   CHECK_EQ_I(fxwb_applies(FXWB_ON, 16, 16, 0, 1), FXWB_GLIDE_BPP);     /* Glide did not say */
   CHECK(strcmp(fxwb_why(FXWB_USED), "?") != 0, "a reason for every code");
   CHECK(strcmp(fxwb_why(FXWB_GLIDE_BPP), "?") != 0, "a reason for every code");
   CHECK(strcmp(fxwb_why(99), "?") == 0, "no reason for an unknown code");
}

TEST(a_fill_polygon_offset_is_the_chips_bias_in_w_steps) {
   long l;
   l = 12345;
   CHECK_EQ_I(fxwb_offset_level(-1.0f, -2.0f, 1, 0, 0, 0, 0, &l), 1);
   CHECK_EQ_I((int) l, -3);                     /* Quake III / RtCW decals */
   CHECK_EQ_I(fxwb_offset_level(0.0f, -600.0f, 1, 0, 0, 0, 0, &l), 1);
   CHECK_EQ_I((int) l, -600);                   /* a constant offset stays its units */
   CHECK_EQ_I(fxwb_offset_level(1.0f, 1.0f, 1, 0, 0, 0, 0, &l), 1);
   CHECK_EQ_I((int) l, 2);
   CHECK_EQ_I(fxwb_offset_level(0.4f, 0.0f, 1, 0, 0, 0, 0, &l), 1);
   CHECK_EQ_I((int) l, 0);                      /* rounded to the nearest step */
   CHECK_EQ_I(fxwb_offset_level(-0.6f, 0.0f, 1, 0, 0, 0, 0, &l), 1);
   CHECK_EQ_I((int) l, -1);
   CHECK_EQ_I(fxwb_offset_level(0.0f, -1e9f, 1, 0, 0, 0, 0, &l), 1);
   CHECK_EQ_I((int) l, -32768);                 /* the zaColor field is signed 16 bits */
   CHECK_EQ_I(fxwb_offset_level(0.0f, 1e9f, 1, 0, 0, 0, 0, &l), 1);
   CHECK_EQ_I((int) l, 32767);
   /* what it does not take: left to Mesa's template (which moves only ooz) */
   l = 7;
   CHECK_EQ_I(fxwb_offset_level(-1.0f, -2.0f, 0, 0, 0, 0, 0, &l), 0);   /* fill offset off */
   CHECK_EQ_I(fxwb_offset_level(-1.0f, -2.0f, 1, 1, 0, 0, 0, &l), 0);   /* line offset */
   CHECK_EQ_I(fxwb_offset_level(-1.0f, -2.0f, 1, 0, 1, 0, 0, &l), 0);   /* point offset */
   CHECK_EQ_I(fxwb_offset_level(-1.0f, -2.0f, 1, 0, 0, 1, 0, &l), 0);   /* unfilled */
   CHECK_EQ_I(fxwb_offset_level(-1.0f, -2.0f, 1, 0, 0, 0, 1, &l), 0);   /* swrast triangles */
   CHECK_EQ_I((int) l, 7);                      /* *level untouched when it does not apply */
   /* 0.1.106's RETROGL_ZBIAS path (fxzb_applies) refused a slope factor, so
    * a decal's (-1, -2) was Mesa's template - which under W moves nothing */
   CHECK_EQ_I(fxzb_applies(-1.0f, -2.0f, 1, 0, 0, 0, 0, &l), 0);
}

/* ---- the depth mapping ------------------------------------------------ */

#define NEARP 4.0
#define FARP  8192.0

/* OLD: the Z-buffer - GL window z of a point at eye distance w (glDepthRange
 * 0..1, Mesa's DepthMaxF for 16 bits), truncated as the chip stores it */
static unsigned
z16(double w)
{
   double ndc = (FARP + NEARP) / (FARP - NEARP) - 2.0 * FARP * NEARP / ((FARP - NEARP) * w);
   double z = (ndc * 0.5 + 0.5) * 65535.0;
   if (z < 0) z = 0;
   if (z > 65535.0) z = 65535.0;
   return (unsigned) z;
}

static int
clz32(uint32_t x)
{
   int n = 0;
   while (n < 32 && !(x & 0x80000000u)) {
      x <<= 1;
      n++;
   }
   return n;
}

/* NEW: a model of the W-float of the vertex oow = 1/w */
static unsigned
wfloat(double w)
{
   double oow = 1.0 / w;
   uint32_t x;
   int lz;
   unsigned mant;
   if (oow >= 1.0)
      return 0;                          /* w <= 1: saturates to the nearest value */
   x = (uint32_t) (oow * 4294967296.0);
   if (x == 0)
      return 0xffff;
   lz = clz32(x);
   if (lz >= 16)
      return 0xffff;                     /* w >= 65536: the farthest value */
   mant = (unsigned) (((uint64_t) x << (lz + 1)) >> 20) & 0xfff;
   return ((unsigned) lz << 12) | (0xfffu - mant);
}

TEST(the_w_float_model_is_monotone_and_spans_the_range) {
   double w;
   unsigned prev = 0, v;
   CHECK_EQ_U(wfloat(0.5), 0u);
   CHECK_EQ_U(wfloat(1.0), 0u);
   CHECK_EQ_U(wfloat(70000.0), 0xffffu);
   for (w = 1.0; w < 65536.0; w *= 1.0009765625) {   /* 2^-10 steps */
      v = wfloat(w);
      CHECK(v >= prev, "the W-float grows with distance");
      prev = v;
   }
   CHECK(prev > 0xf000u, "the last octave is reached");
}

TEST(a_far_plane_z_fight_is_resolved_by_the_w_buffer) {
   const double sep = 2.0;   /* two parallel planes 2 units apart */
   double d;
   unsigned z_fights = 0, w_fights = 0, n = 0, w_min = 0xffff;
   for (d = 500.0; d <= 8000.0; d += 50.0) {
      unsigned za = z16(d), zb = z16(d + sep), wa = wfloat(d), wb = wfloat(d + sep);
      CHECK(zb >= za && wb >= wa, "both mappings grow with distance");
      n++;
      if (za == zb)
         z_fights++;
      if (wa == wb)
         w_fights++;
      if (wb - wa < w_min)
         w_min = wb - wa;
   }
   CHECK_EQ_U(n, 151u);
   /* OLD (0.1.106's Z-buffer): the planes share a value at most distances */
   CHECK(z_fights > n * 3 / 4, "the Z-buffer z-fights the far planes");
   CHECK_EQ_U(z16(4000.0), z16(4000.0 + sep));        /* the buggy value, one case */
   /* NEW (RETROGL_WBUFFER=1): never - about 1/4096 of the distance a step */
   CHECK_EQ_U(w_fights, 0u);
   CHECK(w_min >= 1u, "the W-buffer keeps the planes apart at every distance");
   CHECK(wfloat(4000.0 + sep) - wfloat(4000.0) >= 2u, "the same case under W");
   CHECK(wfloat(500.0 + sep) - wfloat(500.0) >= 16u, "nearer, more W steps between them");
}

TEST(near_the_eye_both_resolve_and_z_is_the_finer) {
   /* the trade: Z spends its steps near the eye, where W has fewer */
   unsigned dz = z16(8.0 + 0.01) - z16(8.0), dw = wfloat(8.0 + 0.01) - wfloat(8.0);
   CHECK(dz > dw, "at 8 units Z has more steps per unit than W");
   CHECK(z16(8.5) > z16(8.0) && wfloat(8.5) > wfloat(8.0), "both resolve half a unit there");
}

MUNIT_MAIN("MesaFX RETROGL_WBUFFER: opt-in W-buffer on a 16-bit context (ICD 0.1.106-wbuf16 candidate, pinned copy tests/native/fxwbuf_pin.h)", {
   RUN(the_switch_is_opt_in);
   RUN(it_applies_only_to_a_16_bit_depth_16_bit_colour_context);
   RUN(a_fill_polygon_offset_is_the_chips_bias_in_w_steps);
   RUN(the_w_float_model_is_monotone_and_spans_the_range);
   RUN(a_far_plane_z_fight_is_resolved_by_the_w_buffer);
   RUN(near_the_eye_both_resolve_and_z_is_the_finer);
})
