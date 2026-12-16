/* test_aaf_scanout_model.c
 *
 * The V5 6000 SCAN-OUT model the host tool voodoo-cleanroom/tools/
 * aaf_scanout.py rebuilds the 4-chip AA picture with (clean-room lane; the
 * picture the analog/digital merge and the Quincunx resolve filters make,
 * which no framebuffer read shows). The model's arithmetic is
 * voodoo-cleanroom/tools/aafscan_model.h; this test holds it to hand-computed
 * cases from r08 (voodoo-cleanroom/docs/research/doom3-v5/r08-quincunx-aa.md
 * sections 3.3 and 7.3) and the design note (impl-aafscan.md), and
 * tests/python/test_aaf_scanout.py holds the numpy tool to this header:
 *  1. the overlay DDA at Glide's resolve phase (0x40000 + extent/2, step
 *     0xFFFFF) puts every output pixel on its own source index with a
 *     fraction of a half (within extent * 2^-20), at every 1X resolution;
 *     a scaler with up to 9 bits of weight blends exactly 1/2:1/2; the plain
 *     0x40000 phase drifts under a half (why Quincunx 1.1 adds extent/2);
 *  2. the bilinear resolve's integer variants on hand-computed blocks;
 *  3. the pair merge: DIV4 truncation, the 7-bit CLUT (identity and a real
 *     ramp), M in [ideal - 1.5, ideal] for stock 4x;
 *  4. impulses: a point chip's pixel reaches the monitor at 1/4, a filtered
 *     chip's at 1/16 on the four pixels around it (Q4 sharper's corners);
 *  5. the geometry: the sample positions read from the REGISTER columns of
 *     the design (both origins) give r08 7.3's 1-D taps, centred - so the
 *     conventions (s = -v, the lower-left y flip, taps at s + {0,1}^2) are the
 *     ones the tables were made with;
 *  6. cfg 6's read merge, both hypotheses.
 */
#include "munit.h"
#include <math.h>
#include "../../voodoo-cleanroom/tools/aafscan_model.h"

TEST(the_dda_lands_every_pixel_on_its_own_index_with_half_a_pixel)
{
   static const unsigned long ext[] = { 640, 800, 1024, 1152, 1280, 480, 600, 768, 960, 1024 };
   unsigned i, x;
   for (i = 0; i < sizeof ext / sizeof ext[0]; i++) {
      const unsigned long w = ext[i], ph = aafs_resolve_phase(w);
      int ok = 1, half = 1;
      for (x = 0; x < w; x++) {
         unsigned long idx, frac;
         aafs_dda(ph, AAFS_STEP_1TO1, x, &idx, &frac);
         if (idx != x || frac < 0x80000UL || frac - 0x80000UL > w)
            ok = 0;
         if (aafs_weight(frac, 8) != 128 || aafs_weight(frac, 9) != 256 || aafs_weight(frac, 4) != 8)
            half = 0;
      }
      CHECK(ok, "index = x, fraction in [1/2, 1/2 + extent * 2^-20]");
      CHECK(half, "4-, 8- and 9-bit weights are exactly one half");
   }
   /* the deviation of a fine (10-bit) weight is at most 1 part in 1024 */
   {
      unsigned long idx, frac;
      aafs_dda(aafs_resolve_phase(1024), AAFS_STEP_1TO1, 0, &idx, &frac);
      CHECK_EQ_U(frac, 0x80000UL + 1024UL);
      CHECK_EQ_U(aafs_weight(frac, 10), 513UL);
   }
   /* without + extent/2 the 0xFFFFF step drifts under a half from pixel 1 on */
   {
      unsigned long idx, frac;
      aafs_dda(AAFS_HALF_PHASE, AAFS_STEP_1TO1, 0, &idx, &frac);
      CHECK(idx == 0 && frac == 0x80000UL, "pixel 0 is a half");
      aafs_dda(AAFS_HALF_PHASE, AAFS_STEP_1TO1, 1, &idx, &frac);
      CHECK(idx == 1 && frac == 0x7FFFFUL, "pixel 1: index 1, fraction one 2^-20 under a half");
      CHECK_EQ_U(aafs_weight(frac, 8), 127UL);
   }
}

TEST(the_bilinear_variants_on_hand_computed_blocks)
{
   CHECK_EQ_U(aafs_bil_floor(255, 0, 0, 0), 63);      /* (127 + 0) >> 1 */
   CHECK_EQ_U(aafs_bil_round(255, 0, 0, 0), 64);      /* (128 + 0 + 1) >> 1 */
   CHECK(fabs(aafs_bil_exact(255, 0, 0, 0) - 63.75) < 1e-12, "exact 63.75");
   CHECK_EQ_U(aafs_bil_floor(1, 2, 3, 4), 2);         /* (1 + 3) >> 1 */
   CHECK_EQ_U(aafs_bil_round(1, 2, 3, 4), 3);         /* (2 + 4 + 1) >> 1 */
   CHECK_EQ_U(aafs_bil_floor(200, 200, 200, 200), 200);
   CHECK_EQ_U(aafs_bil_round(200, 200, 200, 200), 200);
   CHECK_EQ_U(aafs_bil_floor(255, 255, 255, 255), 255);
   CHECK_EQ_U(aafs_bil_round(255, 255, 255, 255), 255);
   /* floor in [exact - 1, exact], round in [exact, exact + 1]: they differ by up
    * to 2 in P (a = 1, b = 0, c = 2, d = 1: floor 0, round 2, exact 1) - so up to
    * one step of the pair's /4 - not the "1 LSB" the design first said */
   CHECK_EQ_U(aafs_bil_floor(1, 0, 2, 1), 0);
   CHECK_EQ_U(aafs_bil_round(1, 0, 2, 1), 2);
   {
      unsigned a, b, c, d, ok = 1;
      for (a = 0; a < 256; a += 17)
         for (b = 0; b < 256; b += 13)
            for (c = 0; c < 256; c += 29)
               for (d = 0; d < 256; d += 31) {
                  const double e = aafs_bil_exact(a, b, c, d);
                  const unsigned f = aafs_bil_floor(a, b, c, d), r = aafs_bil_round(a, b, c, d);
                  if (r < f || r - f > 2 || f > e + 1e-9 || e - f > 1.0 + 1e-9 || r + 1e-9 < e ||
                      r > e + 1.0 + 1e-9)
                     ok = 0;
               }
      CHECK(ok, "exact - 1 <= floor <= exact <= round <= exact + 1");
   }
}

TEST(the_pair_merge_and_the_seven_bit_clut)
{
   unsigned ramp[256], gam[256], i, ok;
   for (i = 0; i < 256; i++) {
      ramp[i] = i;
      gam[i] = (unsigned) floor(255.0 * pow(i / 255.0, 1.0 / 1.3) + 0.5);
   }
   ok = 1;
   for (i = 0; i < 256; i++)
      if (aafs_clut7(ramp, i) != (i < 128 ? i : 127))
         ok = 0;
   CHECK(ok, "the identity ramp gives T[i] = i, 127 from 128 on");
   CHECK_EQ_U(aafs_clut7(gam, 0), gam[0]);           /* row 0 keeps its own value */
   CHECK_EQ_U(aafs_clut7(gam, 64), gam[129] >> 1);   /* T[i] = ramp[2i + 1] >> 1 */
   CHECK_EQ_U(aafs_clut7(gam, 200), gam[255] >> 1);
   /* all four chips at 255: 127 per DAC, 254 on the monitor (Glide's "7.5 bits") */
   CHECK_EQ_U(aafs_monitor(255, 255, 255, 255, 0, 0), 254);
   CHECK_EQ_U(aafs_monitor(255, 255, 255, 255, ramp, 0), 254);
   /* the design's worked case: floor(201/4) + floor(205/4) = 50 + 51 = 101, ideal 101.5 */
   CHECK_EQ_U(aafs_monitor(100, 101, 102, 103, 0, 0), 101);
   CHECK_EQ_U(aafs_monitor(100, 101, 102, 103, 0, 1), 101);
   /* stock 4x: ideal - 1.5 <= M <= ideal */
   {
      unsigned a, b, c, d;
      ok = 1;
      for (a = 0; a < 256; a += 7)
         for (b = 0; b < 256; b += 11)
            for (c = 0; c < 256; c += 13)
               for (d = 0; d < 256; d += 17) {
                  const double ideal = (a + b + c + d) / 4.0, m = aafs_monitor(a, b, c, d, 0, 0);
                  if (m > ideal + 1e-9 || m < ideal - 1.5 - 1e-9)
                     ok = 0;
               }
      CHECK(ok, "M in [ideal - 1.5, ideal] per channel");
   }
   CHECK_EQ_U(aafs_div4(509, 0), 127);
   CHECK_EQ_U(aafs_div4(510, 0), 127);
   CHECK_EQ_U(aafs_div4(510, 1), 128);
}

/* a 5x5 neighbourhood: the impulse at (2,2) of one chip, every other sample 0 */
static unsigned
monitor_at(int impulseChip, int bilinearChip, int x, int y)
{
   unsigned p[4];
   int c;
   for (c = 0; c < 4; c++) {
      unsigned b00 = 0, b10 = 0, b01 = 0, b11 = 0;
      if (c == impulseChip) {
         b00 = (x == 2 && y == 2) ? 255 : 0;
         b10 = (x + 1 == 2 && y == 2) ? 255 : 0;
         b01 = (x == 2 && y + 1 == 2) ? 255 : 0;
         b11 = (x + 1 == 2 && y + 1 == 2) ? 255 : 0;
      }
      p[c] = c == bilinearChip ? aafs_bil_floor(b00, b10, b01, b11) : b00;
   }
   return aafs_monitor(p[0], p[1], p[2], p[3], 0, 0);
}

TEST(impulses_reach_the_monitor_with_the_kernels_weights)
{
   int x, y, ok;
   /* a point chip: 1/4 of the pixel, on the pixel (floor(255/4) = 63) */
   CHECK_EQ_U(monitor_at(0, 1, 2, 2), 63);
   CHECK_EQ_U(monitor_at(3, 1, 2, 2), 63);
   CHECK_EQ_U(monitor_at(0, 1, 1, 2), 0);
   /* Q4 sharper's filtered feeder: 1/16 on the four pixels whose 2x2 block holds it */
   ok = 1;
   for (y = 0; y < 5; y++)
      for (x = 0; x < 5; x++) {
         const unsigned m = monitor_at(1, 1, x, y);
         const int hit = (x == 1 || x == 2) && (y == 1 || y == 2);
         if (m != (hit ? 15U : 0U))           /* floor((127 >> 1) / 4) = floor(63 / 4) = 15 ~ 255/16 */
            ok = 0;
      }
   CHECK(ok, "a filtered chip spreads 255/16 (15) over x-1..x, y-1..y");
}

/* the marginal of a tap list at position p (1/16 px), in 1/64 */
static int
marginal(const aafs_tap *t, int n, int yAxis, long p)
{
   int i, w = 0;
   for (i = 0; i < n; i++)
      if ((yAxis ? t[i].y : t[i].x) == p)
         w += t[i].w64;
   return w;
}

static void
positions(const unsigned long regs[4][2], int lowerLeft, long sx[4], long sy[4])
{
   int c;
   for (c = 0; c < 4; c++) {
      sx[c] = aafs_s16(regs[c][0], 0, lowerLeft);
      sy[c] = aafs_s16(regs[c][1], 1, lowerLeft);
   }
}

TEST(the_register_columns_give_r08s_taps)
{
   /* the design's register columns (impl-aafscan.md / r08 7.3) */
   static const unsigned long sharpLL[4][2] = { { 0x0c, 0x08 }, { 0x10, 0x00 }, { 0x08, 0x0c }, { 0x04, 0x04 } };
   static const unsigned long sharpUL[4][2] = { { 0x0c, 0x08 }, { 0x10, 0x10 }, { 0x08, 0x04 }, { 0x04, 0x0c } };
   static const unsigned long smoothUL[4][2] = { { 0x0a, 0x06 }, { 0x12, 0x12 }, { 0x06, 0x0a }, { 0x0e, 0x0e } };
   static const unsigned long stock[4][2] = { { 0x06, 0x02 }, { 0x0a, 0x0e }, { 0x02, 0x0a }, { 0x0e, 0x06 } };
   static const int sharpBil[4] = { 0, 1, 0, 0 }, smoothBil[4] = { 0, 1, 0, 1 }, none[4] = { 0, 0, 0, 0 };
   static const long p5[5] = { -8, -4, 0, 4, 8 }, w5[5] = { 8, 16, 16, 16, 8 };
   static const long p6[6] = { -10, -6, -2, 2, 6, 10 }, w6[6] = { 8, 8, 16, 16, 8, 8 };
   aafs_tap t[16];
   long sx[4], sy[4];
   int n, i, ax, ll, cx, cy;

   for (ll = 0; ll < 2; ll++) {
      positions(ll ? sharpLL : sharpUL, ll, sx, sy);
      CHECK(sx[0] == -4 && sy[0] == 0 && sx[1] == -8 && sy[1] == -8 && sx[2] == 0 && sy[2] == 4 &&
            sx[3] == 4 && sy[3] == -4, "Q4 sharper's samples (r08 7.3 s column) from either origin's registers");
      n = aafs_kernel(sx, sy, sharpBil, t);
      CHECK_EQ_I(n, 7);
      for (ax = 0; ax < 2; ax++)
         for (i = 0; i < 5; i++)
            CHECK_EQ_I(marginal(t, n, ax, p5[i]), w5[i]);   /* 1/8 1/4 1/4 1/4 1/8 */
   }
   positions(smoothUL, 0, sx, sy);
   CHECK(sx[1] == -10 && sy[1] == -10 && sx[3] == -6 && sy[3] == -6 && sx[0] == -2 && sy[0] == 2,
         "Q4 smoother's samples");
   n = aafs_kernel(sx, sy, smoothBil, t);
   CHECK_EQ_I(n, 10);
   for (ax = 0; ax < 2; ax++)
      for (i = 0; i < 6; i++)
         CHECK_EQ_I(marginal(t, n, ax, p6[i]), w6[i]);      /* +-5/8: 1/8, +-3/8: 1/8, +-1/8: 1/4 */
   /* stock 4x: the rotated grid, upper-left (1/8,3/8) (-1/8,-3/8) (3/8,-1/8) (-3/8,1/8);
    * Glide does not flip the stock row, so lower-left is its y-mirror */
   positions(stock, 0, sx, sy);
   CHECK(sx[0] == 2 && sy[0] == 6 && sx[1] == -2 && sy[1] == -6 && sx[2] == 6 && sy[2] == -2 &&
         sx[3] == -6 && sy[3] == 2, "stock 4x, upper-left");
   positions(stock, 1, sx, sy);
   CHECK(sy[0] == -6 && sy[1] == 6 && sy[2] == 2 && sy[3] == -2, "stock 4x, lower-left: mirrored");
   /* every kernel is centred on the pixel */
   {
      const unsigned long (*rows[3])[2] = { sharpLL, smoothUL, stock };
      const int *bil[3] = { sharpBil, smoothBil, none };
      const int lls[3] = { 1, 0, 1 };
      for (i = 0; i < 3; i++) {
         int k;
         positions(rows[i], lls[i], sx, sy);
         n = aafs_kernel(sx, sy, bil[i], t);
         cx = cy = 0;
         for (k = 0; k < n; k++) {
            cx += (int) (t[k].x * t[k].w64);
            cy += (int) (t[k].y * t[k].w64);
         }
         CHECK(cx == 0 && cy == 0, "the centroid sits on the pixel");
      }
   }
}

TEST(cfg6s_read_merge_both_hypotheses)
{
   CHECK_EQ_U(aafs_cfg6_read(10, 11, 0), 10);
   CHECK_EQ_U(aafs_cfg6_read(10, 11, 1), 11);
   CHECK_EQ_U(aafs_cfg6_read(255, 255, 0), 255);
   CHECK_EQ_U(aafs_cfg6_read(255, 254, 0), 254);
   CHECK_EQ_U(aafs_cfg6_read(0, 1, 1), 1);
   /* (2A + 2B) >> 2 is floor((A + B) / 2) for every pair */
   {
      unsigned a, b, ok = 1;
      for (a = 0; a < 256; a++)
         for (b = 0; b < 256; b++)
            if (((2 * a + 2 * b) >> 2) != aafs_cfg6_read(a, b, 0))
               ok = 0;
      CHECK(ok, "DIV4 of the doubled pair");
   }
}

MUNIT_MAIN("V5 6000 scan-out model (aafscan_model.h)", {
   RUN(the_dda_lands_every_pixel_on_its_own_index_with_half_a_pixel);
   RUN(the_bilinear_variants_on_hand_computed_blocks);
   RUN(the_pair_merge_and_the_seven_bit_clut);
   RUN(impulses_reach_the_monitor_with_the_kernels_weights);
   RUN(the_register_columns_give_r08s_taps);
   RUN(cfg6s_read_merge_both_hypotheses);
})
