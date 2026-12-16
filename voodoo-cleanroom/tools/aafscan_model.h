/*
 * aafscan_model.h - the V5 6000's 4-sample SCAN-OUT model, per pixel, in C.
 *
 * The reference the host tool voodoo-cleanroom/tools/aaf_scanout.py (numpy)
 * is held to: tests/native/test_aaf_scanout_model.c checks these functions
 * against hand-computed cases from r08 (research doom3-v5/r08-quincunx-aa.md
 * sections 3, 7.3) and the design (impl-aafscan.md), and
 * tests/python/test_aaf_scanout.py compiles this header into a small program
 * and compares the numpy model with it on random frames, value for value.
 * Pure C, no OS headers; nothing on a fleet box runs it.
 *
 * THE MODEL (cfg 7: 4 chips, 4 samples, no SLI, one sample per chip, analog
 * pairs; 1X video, 32 bpp). B_c = chip c's colour buffer (8 bits per channel).
 *   1. each chip's overlay scaler: P_c = B_c (point, and - assumption A1 -
 *      the 2x2 / 4x1 dither-subtract filters stock 4x selects at 32 bpp), or
 *      the RESOLVE bilinear (mode 11, H+V, step 0xFFFFF, phase 0x40000 +
 *      extent/2): P_c(x,y) = the mean of B_c over (x..x+1, y..y+1) - the DDA
 *      lands every pixel on its own index with a fraction of one half
 *      (aafs_dda); integer variants: 'floor' (>> 1 twice), 'round' (+1 each);
 *   2. the pair merge on chips 0 and 2 (DIV4, assumption A2 truncation):
 *      D_d = floor((P_d + P_{d+1}) / 4), 0..127;
 *   3. the 7-bit CLUT Glide loads for 4-chip >= 4-sample AA (hwcGammaTable's
 *      "V56K DAC fix"): G_d = T[D_d], T[0] = ramp[0], T[i] = ramp[2i+1] >> 1,
 *      T[128..255] = T[127] - identity ramp: T[i] = i;
 *   4. the analog sum (A3 chip 2's CLUT = chip 0's, A4 equal DAC gains):
 *      M = G_0 + G_2, 0..254 in 8-bit units.
 * cfg 6's READ merge (what its glReadPixels returns, not its video): the
 * owning pair's (2A + 2B) >> 2 = floor((A + B) / 2), or the round hypothesis.
 */
#ifndef AAFSCAN_MODEL_H
#define AAFSCAN_MODEL_H

#define AAFS_STEP_1TO1   0x000FFFFFUL   /* 1 - 2^-20: the 1:1 step that fits 0.20 */
#define AAFS_HALF_PHASE  0x00040000UL   /* 0.5 in 0.19 */
#define AAFS_FRAC_ONE    0x00100000UL   /* 1.0 in 0.20 */

/* the overlay DDA at output pixel x: source index and 0.20 fraction, from a
 * 0.19 start phase and a 0.20 step (r08 3.3; the spec's vidOverlayDudx and
 * vidOverlayDudxOffsetSrcWidth[18:0]) */
static void
aafs_dda(unsigned long phase19, unsigned long step20, unsigned long x, unsigned long *index,
         unsigned long *frac20)
{
  const unsigned long long acc = ((unsigned long long) phase19 << 1) +
                                 (unsigned long long) x * (unsigned long long) step20;
  *index = (unsigned long) (acc >> 20);
  *frac20 = (unsigned long) (acc & 0xFFFFFULL);
}

/* Glide's resolve phase for an extent (h5aafilter.h h5AafScaler) */
static unsigned long
aafs_resolve_phase(unsigned long extent)
{
  return AAFS_HALF_PHASE + (extent >> 1);
}

/* the blend weight a q-bit scaler takes from a 0.20 fraction (truncation),
 * in units of 1/2^q */
static unsigned long
aafs_weight(unsigned long frac20, unsigned q)
{
  return q >= 20 ? frac20 : frac20 >> (20 - q);
}

/* the bilinear resolve of one pixel from its 2x2 block (x..x+1, y..y+1):
 * a = B(x,y), b = B(x+1,y), c = B(x,y+1), d = B(x+1,y+1) */
static unsigned
aafs_bil_floor(unsigned a, unsigned b, unsigned c, unsigned d)
{
  return (((a + b) >> 1) + ((c + d) >> 1)) >> 1;
}

static unsigned
aafs_bil_round(unsigned a, unsigned b, unsigned c, unsigned d)
{
  return (((a + b + 1) >> 1) + ((c + d + 1) >> 1) + 1) >> 1;
}

static double
aafs_bil_exact(unsigned a, unsigned b, unsigned c, unsigned d)
{
  return ((double) a + b + c + d) / 4.0;
}

/* the DAC chip's divide of a pair (DIV4 of a 9-bit sum): A2 = truncation */
static unsigned
aafs_div4(unsigned sum, int roundUp)
{
  return roundUp ? (sum + 2) >> 2 : sum >> 2;
}

/* the 7-bit CLUT entry i of one channel from Glide's 8-bit ramp */
static unsigned
aafs_clut7(const unsigned *ramp, unsigned i)
{
  if (i == 0)
    return ramp[0];
  if (i > 127)
    i = 127;
  return ramp[2 * i + 1] >> 1;
}

/* the 7-bit CLUT of the identity ramp: T[i] = i, and T[127] from 128 on (a
 * rounding divide can index 128) */
static unsigned
aafs_clut7_identity(unsigned i)
{
  return i > 127 ? 127 : i;
}

/* the monitor value of one channel: P0 + P1 -> chip 0's DAC, P2 + P3 -> chip
 * 2's, summed in analog; ramp NULL = the identity ramp */
static unsigned
aafs_monitor(unsigned p0, unsigned p1, unsigned p2, unsigned p3, const unsigned *ramp, int roundUp)
{
  const unsigned d0 = aafs_div4(p0 + p1, roundUp), d2 = aafs_div4(p2 + p3, roundUp);
  if (!ramp)
    return aafs_clut7_identity(d0) + aafs_clut7_identity(d2);
  return aafs_clut7(ramp, d0) + aafs_clut7(ramp, d2);
}

/* cfg 6's read merge of the owning pair: (2A + 2B) >> 2, or the round hypothesis */
static unsigned
aafs_cfg6_read(unsigned a, unsigned b, int roundUp)
{
  return roundUp ? (a + b + 1) >> 1 : (a + b) >> 1;
}

/* a 3.4 aaCtrl field -> the sample's screen position in 1/16 px (y down):
 * field = v*16 + 8, the sample at -v, lower-left origin: s_y = +v_y */
static long
aafs_s16(unsigned long reg, int yAxis, int lowerLeft)
{
  long r = (long) (reg & 0x7fUL);
  if (r >= 64)
    r -= 128;
  r -= 8;
  return (yAxis && lowerLeft) ? r : -r;
}

/* the kernel of a layout in 1/16 px with weights in 1/64: each chip weighs
 * 1/4 (16/64); a point chip is one tap at its sample, a bilinear chip four at
 * s + {0, 16}^2 of 4/64 each. Returns the tap count (<= 16). */
typedef struct { long x, y; int w64; } aafs_tap;

static int
aafs_kernel(const long sx[4], const long sy[4], const int bilinear[4], aafs_tap *t)
{
  int c, n = 0, dx, dy;
  for (c = 0; c < 4; c++) {
    if (!bilinear[c]) {
      t[n].x = sx[c];
      t[n].y = sy[c];
      t[n].w64 = 16;
      n++;
    } else
      for (dy = 0; dy <= 16; dy += 16)
        for (dx = 0; dx <= 16; dx += 16) {
          t[n].x = sx[c] + dx;
          t[n].y = sy[c] + dy;
          t[n].w64 = 4;
          n++;
        }
  }
  return n;
}

#endif /* AAFSCAN_MODEL_H */
