/* fxt1e_pin.h - the voodoo-cleanroom ICD 0.1.98 FXT1 encoder, pinned VERBATIM
 * from the fork retro3dfx-gl, branch retro3dfx-098-fxt1 (5dbd112),
 * src/mesa/main/texcompress_fxt1.c, the text from "FXT1E-BEGIN" to
 * "FXT1E-END". python/test_fxt1_encoder_pin.py compares the two whenever a
 * clone carrying the markers is present. The includer defines MAX_COMP (4),
 * N_TEXELS (32) and ALPHA_TS (2) and includes <string.h>, as the fork's file
 * does above this text.
 */
/* FXT1E-BEGIN ************************************************************\
 * [retro3dfx 0.1.98] FXT1 encoder for the opaque and transparent-black
 * blocks (MIXED, HI, CHROMA). The ALPHA blocks keep Mesa's encoder.
 *
 * Mesa 6.2's MIXED0 took each 4x4 microtile's two endpoints as the texels
 * with the lowest and highest value in the ONE channel of largest variance,
 * truncated them to 5 bits (>> 3) and projected every texel on that line. A
 * tile whose colour moves in two channels at once - any 2D gradient - lost
 * the second channel: a 64x64 R = s, G = t face came back with G constant
 * down each 4-texel column (mean error G -5.35 of 255), and the truncation
 * left R and B about -2 dark everywhere.
 *
 * Here, per microtile (MIXED) or per 8x4 block (HI):
 *  - the endpoints lie on the PRINCIPAL AXIS of the texels' colours
 *    (covariance + power iteration), at the extreme projections, clamped;
 *  - they are ROUNDED to the code the decoder expands nearest (5 bits, or
 *    6 for a MIXED green: the green LSB scheme is satisfied exactly by
 *    swapping the endpoints and inverting the indices, which leaves the
 *    decoded palette unchanged);
 *  - each texel takes the nearest entry of the DECODED palette (the exact
 *    integer arithmetic of fxt1_decode_1MIXED / _1HI / _1CHROMA below);
 *  - a least-squares refit of the endpoints from those indices, then a
 *    +-1 code search per channel, is kept when it lowers the error.
 * An opaque block is stored as MIXED0, HI (one 7-level line over all 32
 * texels; tried when MIXED0 leaves an error) or CHROMA (only a block of at
 * most four distinct colours), whichever decodes nearest; a block with
 * transparent-black texels as MIXED1 or HI. Alpha semantics are Mesa's: a
 * transparent-black texel stays transparent black, every other texel of
 * these modes decodes opaque, and a block with a texel below
 * 255 - ALPHA_TS alpha goes to Mesa's ALPHA encoder exactly as before.
 *
 * Cost (host, i686 build under wine): ~13x Mesa's encoder, ~60 ms per
 * megapixel; fxt1e_fast (RETROGL_FXT1ENC=fast) drops the refinement and HI
 * for ~3.6x. Numbers: retro-agent voodoo-cleanroom/docs/fxt1-encoder.md.
 *
 * Self-contained (MAX_COMP, N_TEXELS and ALPHA_TS from above, memset and
 * memcpy) and 64-bit clean: the block is built in 32-bit words and
 * stored byte by byte, so the host regression test (retro-agent
 * tests/native/test_fxt1_encoder.c) compiles this text as is.
\**************************************************************************/

static const unsigned char fxt1e_up5[32] = {
   0,   8,   16,  25,  33,  41,  49,  58,
   66,  74,  82,  90,  99,  107, 115, 123,
   132, 140, 148, 156, 165, 173, 181, 189,
   197, 206, 214, 222, 230, 239, 247, 255
};

static const unsigned char fxt1e_up6[64] = {
   0,   4,   8,   12,  16,  20,  24,  28,
   32,  36,  40,  45,  49,  53,  57,  61,
   65,  69,  73,  77,  81,  85,  89,  93,
   97,  101, 105, 109, 113, 117, 121, 125,
   130, 134, 138, 142, 146, 150, 154, 158,
   162, 166, 170, 174, 178, 182, 186, 190,
   194, 198, 202, 206, 210, 215, 219, 223,
   227, 231, 235, 239, 243, 247, 251, 255
};

/* refinement passes per fit (each: least squares, +-1 search, indices) */
#ifndef FXT1E_REFINE
#define FXT1E_REFINE 1
#endif

/* 1 = the cheap form: principal-axis endpoints, rounding and the decoded
 * index choice only - no refinement, no HI (set by the caller) */
static int fxt1e_fast;

#define FXT1E_MIXED0 0   /* 4 levels, lerp by thirds, green 6:6 */
#define FXT1E_MIXED1 1   /* 3 levels + transparent, green 5:6 */
#define FXT1E_HI     2   /* 7 levels + transparent, lerp by sixths, 5:5:5 */

/* code bits of endpoint e, channel c (0 = R, 1 = G, 2 = B) */
static int
fxt1e_bits (int kind, int e, int c)
{
   if (c != 1 || kind == FXT1E_HI)
      return 5;
   if (kind == FXT1E_MIXED1 && e == 0)
      return 5;
   return 6;
}

static int
fxt1e_levels (int kind)
{
   return kind == FXT1E_MIXED0 ? 4 : kind == FXT1E_MIXED1 ? 3 : 7;
}

static int
fxt1e_up (int q, int bits)
{
   return bits == 6 ? fxt1e_up6[q & 63] : fxt1e_up5[q & 31];
}

/* the code whose expansion is nearest to v: the expansion tables are
 * increasing, so the nearest code of every 8-bit value is tabulated once */
static unsigned char fxt1e_near5[256], fxt1e_near6[256];
static int fxt1e_ready;

static void
fxt1e_init (void)
{
   int v, q5 = 0, q6 = 0;
   if (fxt1e_ready)
      return;
   for (v = 0; v < 256; v++) {
      while (q5 < 31 && fxt1e_up5[q5 + 1] - v < v - fxt1e_up5[q5])
         q5++;
      while (q6 < 63 && fxt1e_up6[q6 + 1] - v < v - fxt1e_up6[q6])
         q6++;
      fxt1e_near5[v] = (unsigned char)q5;
      fxt1e_near6[v] = (unsigned char)q6;
   }
   fxt1e_ready = 1;
}

static int
fxt1e_near (float v, int bits)
{
   int iv = (int)(v + 0.5f);
   iv = v < 0.0f ? 0 : iv > 255 ? 255 : iv;
   return bits == 6 ? fxt1e_near6[iv] : fxt1e_near5[iv];
}

/* the decoded levels of one channel: exactly what the decoder computes */
static void
fxt1e_chan (int kind, int c, int q0, int q1, int lev[7])
{
   int a = fxt1e_up(q0, fxt1e_bits(kind, 0, c));
   int b = fxt1e_up(q1, fxt1e_bits(kind, 1, c));
   int t;

   if (kind == FXT1E_MIXED0) {
      for (t = 0; t < 4; t++)
         lev[t] = ((3 - t) * a + t * b + 1) / 3;
   } else if (kind == FXT1E_MIXED1) {
      lev[0] = a;
      lev[1] = (a + b) / 2;
      lev[2] = b;
   } else {
      for (t = 0; t < 7; t++)
         lev[t] = ((6 - t) * a + t * b + 3) / 6;
   }
}

/* nearest decoded level per texel; returns the summed squared error */
static int
fxt1e_assign (int kind, const int q[2][3],
              const unsigned char *px[], int n, int idx[])
{
   int pal[3][7];
   int nl = fxt1e_levels(kind);
   int c, k, t, err = 0;

   for (c = 0; c < 3; c++)
      fxt1e_chan(kind, c, q[0][c], q[1][c], pal[c]);
   if (nl == 7) {
      /* HI: the levels are evenly spaced on one line - project to the
       * nearest one, then compare it with its two neighbours */
      int dr = pal[0][6] - pal[0][0], dg = pal[1][6] - pal[1][0];
      int db = pal[2][6] - pal[2][0];
      int dd = dr * dr + dg * dg + db * db;
      float sc = dd ? 6.0f / (float)dd : 0.0f;
      for (k = 0; k < n; k++) {
         const int r = px[k][0], g = px[k][1], b = px[k][2];
         int t0 = (int)(((r - pal[0][0]) * dr + (g - pal[1][0]) * dg +
                         (b - pal[2][0]) * db) * sc + 0.5f), t1, best = 0;
         int be = 1 << 30;
         t0 = t0 < 1 ? 1 : t0 > 5 ? 5 : t0;
         for (t1 = t0 - 1; t1 <= t0 + 1; t1++) {
            int d, e;
            d = pal[0][t1] - r; e = d * d;
            d = pal[1][t1] - g; e += d * d;
            d = pal[2][t1] - b; e += d * d;
            best = e < be ? t1 : best;
            be = e < be ? e : be;
         }
         idx[k] = best;
         err += be;
      }
      return err;
   }
   for (k = 0; k < n; k++) {
      const int r = px[k][0], g = px[k][1], b = px[k][2];
      int best = 0, be, d;
      d = pal[0][0] - r; be = d * d;
      d = pal[1][0] - g; be += d * d;
      d = pal[2][0] - b; be += d * d;
      for (t = 1; t < nl; t++) {
         int e;
         d = pal[0][t] - r; e = d * d;
         d = pal[1][t] - g; e += d * d;
         d = pal[2][t] - b; e += d * d;
         best = e < be ? t : best;
         be = e < be ? e : be;
      }
      idx[k] = best;
      err += be;
   }
   return err;
}

/* fit two endpoints (codes q) and indices to n texels for one mode;
 * returns the summed squared error of the decoded texels */
static int
fxt1e_fit (int kind, const unsigned char *px[], int n,
           int q[2][3], int idx[], int give_up)
{
   const int nl = fxt1e_levels(kind);
   float mean[3], cov[3][3], ax[3], e[2][3];
   float tmin = 0.0f, tmax = 0.0f;
   int tq[2][3], tidx[N_TEXELS];
   int i, j, k, c, it, err;

   /* mean and covariance, from exact integer sums */
   {
      int sx[3] = {0, 0, 0}, sxy[6] = {0, 0, 0, 0, 0, 0};
      float rn = 1.0f / (float)n;
      for (k = 0; k < n; k++) {
         const int r = px[k][0], g = px[k][1], bl = px[k][2];
         sx[0] += r;
         sx[1] += g;
         sx[2] += bl;
         sxy[0] += r * r;
         sxy[1] += r * g;
         sxy[2] += r * bl;
         sxy[3] += g * g;
         sxy[4] += g * bl;
         sxy[5] += bl * bl;
      }
      for (i = 0; i < 3; i++)
         mean[i] = sx[i] * rn;
      cov[0][0] = sxy[0] - sx[0] * mean[0];
      cov[0][1] = cov[1][0] = sxy[1] - sx[0] * mean[1];
      cov[0][2] = cov[2][0] = sxy[2] - sx[0] * mean[2];
      cov[1][1] = sxy[3] - sx[1] * mean[1];
      cov[1][2] = cov[2][1] = sxy[4] - sx[1] * mean[2];
      cov[2][2] = sxy[5] - sx[2] * mean[2];
   }

   /* principal axis: power iteration from the column of largest variance,
    * scaled by its largest component each step */
   j = 0;
   if (cov[1][1] > cov[j][j]) j = 1;
   if (cov[2][2] > cov[j][j]) j = 2;
   for (i = 0; i < 3; i++)
      ax[i] = cov[i][j];
   for (it = 0; it < 4; it++) {
      float v[3], m, a0, a1, a2;
      for (i = 0; i < 3; i++)
         v[i] = cov[i][0] * ax[0] + cov[i][1] * ax[1] + cov[i][2] * ax[2];
      a0 = v[0] < 0 ? -v[0] : v[0];
      a1 = v[1] < 0 ? -v[1] : v[1];
      a2 = v[2] < 0 ? -v[2] : v[2];
      m = a0 > a1 ? a0 : a1;
      m = m > a2 ? m : a2;
      if (m < 1e-6f)
         break;
      m = 1.0f / m;
      for (i = 0; i < 3; i++)
         ax[i] = v[i] * m;
   }
   /* the extreme projections, as multiples of ax (no need to normalise:
    * t = (x - mean).ax / |ax|^2, endpoint = mean + t ax), clamped */
   {
      float m = ax[0] * ax[0] + ax[1] * ax[1] + ax[2] * ax[2];
      if (m < 1e-12f) {
         ax[0] = ax[1] = ax[2] = 1.0f;
         m = 3.0f;
      }
      m = 1.0f / m;
      for (k = 0; k < n; k++) {
         float t = ((px[k][0] - mean[0]) * ax[0] + (px[k][1] - mean[1]) * ax[1] +
                    (px[k][2] - mean[2]) * ax[2]) * m;
         if (k == 0 || t < tmin) tmin = t;
         if (k == 0 || t > tmax) tmax = t;
      }
   }
   for (c = 0; c < 3; c++) {
      e[0][c] = mean[c] + tmin * ax[c];
      e[1][c] = mean[c] + tmax * ax[c];
      for (i = 0; i < 2; i++)
         q[i][c] = fxt1e_near(e[i][c], fxt1e_bits(kind, i, c));
   }
   err = fxt1e_assign(kind, q, px, n, idx);

   /* refine: least-squares endpoints for these indices, a +-1 code search
    * per channel (the error separates by channel once the indices are
    * fixed), new indices; kept only while the error drops */
   if (err > give_up)
      return err;   /* the caller has a better encoding already */
   for (it = 0; it < (fxt1e_fast ? 0 : FXT1E_REFINE) && err > n; it++) {
      /* weights w = idx / D, D = levels - 1, kept as integers: with
       * u = D - idx, D^2 * sum (w x) etc. are exact */
      const int D = nl - 1;
      int sA = 0, sB = 0, sC = 0, sX[3] = {0, 0, 0}, sY[3] = {0, 0, 0};
      float A, B, C, det, X[3], Y[3], rD = 1.0f / (float)D;
      int terr;

      for (k = 0; k < n; k++) {
         const int wt = idx[k], u = D - wt;
         sA += u * u;
         sB += u * wt;
         sC += wt * wt;
         for (c = 0; c < 3; c++) {
            sX[c] += u * px[k][c];
            sY[c] += wt * px[k][c];
         }
      }
      A = sA * rD * rD;
      B = sB * rD * rD;
      C = sC * rD * rD;
      for (c = 0; c < 3; c++) {
         X[c] = sX[c] * rD;
         Y[c] = sY[c] * rD;
      }
      det = A * C - B * B;
      for (c = 0; c < 3; c++) {
         if (det > 1e-4f) {
            e[0][c] = (C * X[c] - B * Y[c]) / det;
            e[1][c] = (A * Y[c] - B * X[c]) / det;
         } else {
            e[0][c] = e[1][c] = mean[c];
         }
         for (i = 0; i < 2; i++)
            tq[i][c] = fxt1e_near(e[i][c], fxt1e_bits(kind, i, c));
      }
      for (c = 0; c < 3; c++) {
         int max0 = (1 << fxt1e_bits(kind, 0, c)) - 1;
         int max1 = (1 << fxt1e_bits(kind, 1, c)) - 1;
         int b0 = tq[0][c], b1 = tq[1][c], be = 1 << 30, d0, d1, t;
         int cnt[7], sum[7];
         /* per level: count and sum of this channel; the squared sum
          * is the same for every candidate and is left out */
         for (t = 0; t < nl; t++)
            cnt[t] = sum[t] = 0;
         for (k = 0; k < n; k++) {
            cnt[idx[k]]++;
            sum[idx[k]] += px[k][c];
         }
         for (d0 = -1; d0 <= 1; d0++) {
            int c0 = tq[0][c] + d0;
            if (c0 < 0 || c0 > max0)
               continue;
            for (d1 = -1; d1 <= 1; d1++) {
               int c1 = tq[1][c] + d1, lev[7], s = 0;
               if (c1 < 0 || c1 > max1)
                  continue;
               fxt1e_chan(kind, c, c0, c1, lev);
               for (t = 0; t < nl; t++)
                  s += lev[t] * (cnt[t] * lev[t] - 2 * sum[t]);
               if (s < be) {
                  be = s;
                  b0 = c0;
                  b1 = c1;
               }
            }
         }
         tq[0][c] = b0;
         tq[1][c] = b1;
      }
      terr = fxt1e_assign(kind, tq, px, n, tidx);
      if (terr >= err)
         break;
      err = terr;
      for (c = 0; c < 3; c++) {
         q[0][c] = tq[0][c];
         q[1][c] = tq[1][c];
      }
      for (k = 0; k < n; k++)
         idx[k] = tidx[k];
   }
   return err;
}

/* the block is built in four 32-bit words (bit p of the block = bit p & 31
 * of word p >> 5) and stored little-endian at the end */
static void
fxt1e_put (unsigned int w[4], int pos, int n, unsigned int v)
{
   int s = pos & 31;
   w[pos >> 5] |= v << s;
   if (s + n > 32)
      w[(pos >> 5) + 1] |= v >> (32 - s);
}

static void
fxt1e_store (const unsigned int w[4], unsigned char out[16])
{
   int i;
   for (i = 0; i < 16; i++)
      out[i] = (unsigned char)(w[i >> 2] >> (8 * (i & 3)));
}

/* endpoint colour v (0..3) of a MIXED block: B, G (5 bits), R at 64 + 15v */
static void
fxt1e_put_col (unsigned int b[4], int v, int r5, int g5, int b5)
{
   fxt1e_put(b, 64 + 15 * v, 5, (unsigned int)b5);
   fxt1e_put(b, 64 + 15 * v + 5, 5, (unsigned int)g5);
   fxt1e_put(b, 64 + 15 * v + 10, 5, (unsigned int)r5);
}

/* MIXED0 (opaque) or MIXED1 (transparent black = index 3): two microtiles */
static int
fxt1e_mixed (int kind, unsigned char in[N_TEXELS][MAX_COMP],
             const int tblack[N_TEXELS], unsigned int w[4])
{
   int half, err = 0;

   w[0] = w[1] = w[2] = w[3] = 0;
   for (half = 0; half < 2; half++) {
      const unsigned char *px[N_TEXELS / 2];
      int map[N_TEXELS / 2], sub[N_TEXELS / 2], idx[N_TEXELS / 2];
      int q[2][3], n = 0, k, glsb = 0;
      unsigned int iw = 0;

      for (k = 0; k < N_TEXELS / 2; k++) {
         int t = half * (N_TEXELS / 2) + k;
         idx[k] = 3;
         if (!tblack[t]) {
            px[n] = in[t];
            map[n++] = k;
         }
      }
      if (n == 0) {
         /* all transparent black: indices 3, colours 0 (as Mesa) */
         q[0][0] = q[0][1] = q[0][2] = q[1][0] = q[1][1] = q[1][2] = 0;
      } else {
         err += fxt1e_fit(kind, px, n, q, sub, 1 << 30);
         for (k = 0; k < n; k++)
            idx[map[k]] = sub[k];
         if (kind == FXT1E_MIXED0 &&
             ((idx[0] >> 1) & 1) != ((q[0][1] ^ q[1][1]) & 1)) {
            /* green LSBs: col1's is glsb, col0's is glsb ^ (the index of
             * the tile's first texel >> 1). Swapping the endpoints and
             * inverting the indices keeps the palette and flips that bit. */
            int c, s;
            for (c = 0; c < 3; c++) {
               s = q[0][c];
               q[0][c] = q[1][c];
               q[1][c] = s;
            }
            for (k = 0; k < N_TEXELS / 2; k++)
               idx[k] = 3 - idx[k];
         }
         glsb = q[1][1] & 1;
      }
      for (k = N_TEXELS / 2 - 1; k >= 0; k--)
         iw = (iw << 2) | (unsigned int)idx[k];
      w[half] = iw;
      fxt1e_put_col(w, 2 * half, q[0][0],
                    fxt1e_bits(kind, 0, 1) == 6 ? q[0][1] >> 1 : q[0][1],
                    q[0][2]);
      fxt1e_put_col(w, 2 * half + 1, q[1][0], q[1][1] >> 1, q[1][2]);
      fxt1e_put(w, 125 + half, 1, (unsigned int)glsb);
   }
   fxt1e_put(w, 124, 1, kind == FXT1E_MIXED1 ? 1 : 0);  /* alpha */
   fxt1e_put(w, 127, 1, 1);                              /* mixed */
   return err;
}

/* HI: one line over the whole block, 7 levels, index 7 = transparent black */
static int
fxt1e_hi (unsigned char in[N_TEXELS][MAX_COMP],
          const int tblack[N_TEXELS], unsigned int w[4], int give_up)
{
   const unsigned char *px[N_TEXELS];
   int map[N_TEXELS], sub[N_TEXELS], idx[N_TEXELS], q[2][3], n = 0, k, err;

   for (k = 0; k < N_TEXELS; k++) {
      idx[k] = 7;
      if (!tblack[k]) {
         px[n] = in[k];
         map[n++] = k;
      }
   }
   err = fxt1e_fit(FXT1E_HI, px, n, q, sub, give_up);
   if (err > give_up)
      return err;
   for (k = 0; k < n; k++)
      idx[map[k]] = sub[k];
   w[0] = w[1] = w[2] = w[3] = 0;
   for (k = 0; k < N_TEXELS; k++)
      fxt1e_put(w, 3 * k, 3, (unsigned int)idx[k]);
   fxt1e_put(w, 96, 5, (unsigned int)q[0][2]);
   fxt1e_put(w, 101, 5, (unsigned int)q[0][1]);
   fxt1e_put(w, 106, 5, (unsigned int)q[0][0]);
   fxt1e_put(w, 111, 5, (unsigned int)q[1][2]);
   fxt1e_put(w, 116, 5, (unsigned int)q[1][1]);
   fxt1e_put(w, 121, 5, (unsigned int)q[1][0]);
   /* bits 126, 127 = "00": HI */
   return err;
}

/* CHROMA: four 5:5:5 colours, no interpolation. Tried only on an opaque
 * block of at most four distinct colours (flat-shaded art, UI), where it is
 * exact up to the 5-bit rounding; anything else interpolates better. */
static int
fxt1e_chroma (unsigned char in[N_TEXELS][MAX_COMP], unsigned int w[4])
{
   int col[4][3], ncol = 0, j, k, c, err = 0;

   w[0] = w[1] = w[2] = w[3] = 0;
   for (k = 0; k < N_TEXELS; k++) {
      for (j = 0; j < ncol; j++) {
         if (col[j][0] == in[k][0] && col[j][1] == in[k][1] &&
             col[j][2] == in[k][2])
            break;
      }
      if (j == ncol) {
         if (ncol == 4)
            return -1;
         for (c = 0; c < 3; c++)
            col[ncol][c] = in[k][c];
         ncol++;
      }
      fxt1e_put(w, 2 * k, 2, (unsigned int)j);
   }
   for (j = 0; j < 4; j++) {
      int qq[3];
      for (c = 0; c < 3; c++) {
         qq[c] = j < ncol ? fxt1e_near((float)col[j][c], 5) : 0;
         if (j < ncol) {
            int d = fxt1e_up5[qq[c]] - col[j][c];
            int m = 0;
            for (k = 0; k < N_TEXELS; k++)
               m += in[k][0] == col[j][0] && in[k][1] == col[j][1] &&
                    in[k][2] == col[j][2];
            err += m * d * d;
         }
      }
      fxt1e_put(w, 64 + 15 * j, 5, (unsigned int)qq[2]);
      fxt1e_put(w, 64 + 15 * j + 5, 5, (unsigned int)qq[1]);
      fxt1e_put(w, 64 + 15 * j + 10, 5, (unsigned int)qq[0]);
   }
   fxt1e_put(w, 126, 1, 1);   /* "010": CHROMA */
   return err;
}

/* HI is tried on a block only when MIXED leaves more than this summed
 * squared error (a texel 1 off in every channel scores 3) */
/* ...and refined only when its first fit is within this many quarters of
 * the MIXED error (refining gains less than that) */
#ifndef FXT1E_HI_GIVEUP_NUM
#define FXT1E_HI_GIVEUP_NUM 6
#endif
#ifndef FXT1E_HI_MIN_ERR
#define FXT1E_HI_MIN_ERR 64
#endif

/* Encode one 8x4 block held in Mesa's microtile order (input[0..15] the
 * left 4x4 row by row, input[16..31] the right). comps 3 or 4; with 3 the
 * fourth byte is ignored. Returns 0 with out[] written, or -1 for a block
 * with true alpha, which the caller stores with Mesa's ALPHA encoder. */
static int
fxt1e_encode_block (unsigned char in[N_TEXELS][MAX_COMP], int comps,
                    unsigned char out[16])
{
   int tblack[N_TEXELS];
   int k, l = 0, err, e2;
   unsigned int w[4], tw[4];

   fxt1e_init();
   for (k = 0; k < N_TEXELS; k++) {
      tblack[k] = comps == 4 &&
                  (in[k][0] | in[k][1] | in[k][2] | in[k][3]) == 0;
      if (!tblack[k]) {
         if (comps == 4 && in[k][3] < (255 - ALPHA_TS))
            return -1;   /* true alpha */
         l++;
      }
   }
   if (l == 0) {
      /* all transparent black: as Mesa (HI, every index 7) */
      memset(out, 0xff, 12);
      memset(out + 12, 0, 4);
      return 0;
   }
   err = fxt1e_mixed(l < N_TEXELS ? FXT1E_MIXED1 : FXT1E_MIXED0,
                     in, tblack, w);
   if (!fxt1e_fast && err > FXT1E_HI_MIN_ERR) {
      e2 = fxt1e_hi(in, tblack, tw, err * FXT1E_HI_GIVEUP_NUM / 4);
      if (e2 < err) {
         err = e2;
         memcpy(w, tw, sizeof(w));
      }
   }
   if (err > 0 && l == N_TEXELS) {
      e2 = fxt1e_chroma(in, tw);
      if (e2 >= 0 && e2 < err)
         memcpy(w, tw, sizeof(w));
   }
   fxt1e_store(w, out);
   return 0;
}

/* FXT1E-END */
