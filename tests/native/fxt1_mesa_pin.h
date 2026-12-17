/* fxt1_mesa_pin.h - Mesa 6.2's FXT1 DECODER and its old opaque-block encoder
 * (fxt1_quantize_MIXED0 + fxt1_variance), pinned from the fork retro3dfx-gl
 * src/mesa/main/texcompress_fxt1.c (master 972c3b9 = ICD 0.1.97), made 64-bit
 * clean for the host test: Mesa's code keeps 32-bit words in `unsigned long`
 * and block addresses in an `unsigned long`, which only holds on i686. Here a
 * word is a uint32_t read with memcpy and an address is a byte pointer; every
 * expression is otherwise Mesa's.
 *
 * The decoder is the reference the VSA-100 format is judged by and is NOT
 * changed by the 0.1.98 encoder. Cross-checked against the fork's own i686
 * build under wine (voodoo-cleanroom/docs/fxt1-encoder.md): identical output
 * on 200,000 random blocks of every mode, and the old encoder here writes the
 * same bytes as the fork's on every test image.
 */
#ifndef FXT1_MESA_PIN_H
#define FXT1_MESA_PIN_H
#include <stdint.h>
#include <string.h>

#define FXP_RCOMP 0
#define FXP_GCOMP 1
#define FXP_BCOMP 2
#define FXP_ACOMP 3

static uint32_t fxp_w(const unsigned char *p)          /* unaligned LE dword */
{
   uint32_t v;
   memcpy(&v, p, 4);
   return v;
}
/* CC_SEL(cc, which) = cc[which / 32] >> (which & 31) */
static uint32_t fxp_sel(const unsigned char *cc, int which)
{
   return fxp_w(cc + 4 * (which / 32)) >> (which & 31);
}

static const unsigned char fxp_rgb_scale_5[] = {
   0,   8,   16,  25,  33,  41,  49,  58,
   66,  74,  82,  90,  99,  107, 115, 123,
   132, 140, 148, 156, 165, 173, 181, 189,
   197, 206, 214, 222, 230, 239, 247, 255
};
static const unsigned char fxp_rgb_scale_6[] = {
   0,   4,   8,   12,  16,  20,  24,  28,
   32,  36,  40,  45,  49,  53,  57,  61,
   65,  69,  73,  77,  81,  85,  89,  93,
   97,  101, 105, 109, 113, 117, 121, 125,
   130, 134, 138, 142, 146, 150, 154, 158,
   162, 166, 170, 174, 178, 182, 186, 190,
   194, 198, 202, 206, 210, 215, 219, 223,
   227, 231, 235, 239, 243, 247, 251, 255
};
#define FXP_UP5(c) fxp_rgb_scale_5[(c) & 31]
#define FXP_UP6(c, b) fxp_rgb_scale_6[(((c) & 31) << 1) | ((b) & 1)]
#define FXP_LERP(n, t, c0, c1) (((n) - (t)) * (c0) + (t) * (c1) + (n) / 2) / (n)

static void fxp_decode_1HI(const unsigned char *code, int t, unsigned char *rgba)
{
   const unsigned char *cc;
   t *= 3;
   t = (fxp_w(code + t / 8) >> (t & 7)) & 7;
   if (t == 7) {
      memset(rgba, 0, 4);
   } else {
      cc = code + 12;
      if (t == 0) {
         rgba[FXP_BCOMP] = FXP_UP5(fxp_sel(cc, 0));
         rgba[FXP_GCOMP] = FXP_UP5(fxp_sel(cc, 5));
         rgba[FXP_RCOMP] = FXP_UP5(fxp_sel(cc, 10));
      } else if (t == 6) {
         rgba[FXP_BCOMP] = FXP_UP5(fxp_sel(cc, 15));
         rgba[FXP_GCOMP] = FXP_UP5(fxp_sel(cc, 20));
         rgba[FXP_RCOMP] = FXP_UP5(fxp_sel(cc, 25));
      } else {
         rgba[FXP_BCOMP] = FXP_LERP(6, t, FXP_UP5(fxp_sel(cc, 0)), FXP_UP5(fxp_sel(cc, 15)));
         rgba[FXP_GCOMP] = FXP_LERP(6, t, FXP_UP5(fxp_sel(cc, 5)), FXP_UP5(fxp_sel(cc, 20)));
         rgba[FXP_RCOMP] = FXP_LERP(6, t, FXP_UP5(fxp_sel(cc, 10)), FXP_UP5(fxp_sel(cc, 25)));
      }
      rgba[FXP_ACOMP] = 255;
   }
}

static void fxp_decode_1CHROMA(const unsigned char *code, int t, unsigned char *rgba)
{
   const unsigned char *cc = code;
   uint32_t kk;
   if (t & 16) {
      cc += 4;
      t &= 15;
   }
   t = (fxp_w(cc) >> (t * 2)) & 3;
   t *= 15;
   kk = fxp_w(code + 8 + t / 8) >> (t & 7);
   rgba[FXP_BCOMP] = FXP_UP5(kk);
   rgba[FXP_GCOMP] = FXP_UP5(kk >> 5);
   rgba[FXP_RCOMP] = FXP_UP5(kk >> 10);
   rgba[FXP_ACOMP] = 255;
}

static void fxp_decode_1MIXED(const unsigned char *code, int t, unsigned char *rgba)
{
   const unsigned char *cc = code;
   unsigned int col[2][3];
   int glsb, selb;

   if (t & 16) {
      t &= 15;
      t = (fxp_w(cc + 4) >> (t * 2)) & 3;
      col[0][FXP_BCOMP] = fxp_w(code + 11) >> 6;
      col[0][FXP_GCOMP] = fxp_sel(cc, 99);
      col[0][FXP_RCOMP] = fxp_sel(cc, 104);
      col[1][FXP_BCOMP] = fxp_sel(cc, 109);
      col[1][FXP_GCOMP] = fxp_sel(cc, 114);
      col[1][FXP_RCOMP] = fxp_sel(cc, 119);
      glsb = fxp_sel(cc, 126);
      selb = fxp_sel(cc, 33);
   } else {
      t = (fxp_w(cc) >> (t * 2)) & 3;
      col[0][FXP_BCOMP] = fxp_sel(cc, 64);
      col[0][FXP_GCOMP] = fxp_sel(cc, 69);
      col[0][FXP_RCOMP] = fxp_sel(cc, 74);
      col[1][FXP_BCOMP] = fxp_sel(cc, 79);
      col[1][FXP_GCOMP] = fxp_sel(cc, 84);
      col[1][FXP_RCOMP] = fxp_sel(cc, 89);
      glsb = fxp_sel(cc, 125);
      selb = fxp_sel(cc, 1);
   }

   if (fxp_sel(cc, 124) & 1) {
      if (t == 3) {
         memset(rgba, 0, 4);
      } else {
         if (t == 0) {
            rgba[FXP_BCOMP] = FXP_UP5(col[0][FXP_BCOMP]);
            rgba[FXP_GCOMP] = FXP_UP5(col[0][FXP_GCOMP]);
            rgba[FXP_RCOMP] = FXP_UP5(col[0][FXP_RCOMP]);
         } else if (t == 2) {
            rgba[FXP_BCOMP] = FXP_UP5(col[1][FXP_BCOMP]);
            rgba[FXP_GCOMP] = FXP_UP6(col[1][FXP_GCOMP], glsb);
            rgba[FXP_RCOMP] = FXP_UP5(col[1][FXP_RCOMP]);
         } else {
            rgba[FXP_BCOMP] = (FXP_UP5(col[0][FXP_BCOMP]) + FXP_UP5(col[1][FXP_BCOMP])) / 2;
            rgba[FXP_GCOMP] = (FXP_UP5(col[0][FXP_GCOMP]) + FXP_UP6(col[1][FXP_GCOMP], glsb)) / 2;
            rgba[FXP_RCOMP] = (FXP_UP5(col[0][FXP_RCOMP]) + FXP_UP5(col[1][FXP_RCOMP])) / 2;
         }
         rgba[FXP_ACOMP] = 255;
      }
   } else {
      if (t == 0) {
         rgba[FXP_BCOMP] = FXP_UP5(col[0][FXP_BCOMP]);
         rgba[FXP_GCOMP] = FXP_UP6(col[0][FXP_GCOMP], glsb ^ selb);
         rgba[FXP_RCOMP] = FXP_UP5(col[0][FXP_RCOMP]);
      } else if (t == 3) {
         rgba[FXP_BCOMP] = FXP_UP5(col[1][FXP_BCOMP]);
         rgba[FXP_GCOMP] = FXP_UP6(col[1][FXP_GCOMP], glsb);
         rgba[FXP_RCOMP] = FXP_UP5(col[1][FXP_RCOMP]);
      } else {
         rgba[FXP_BCOMP] = FXP_LERP(3, t, FXP_UP5(col[0][FXP_BCOMP]), FXP_UP5(col[1][FXP_BCOMP]));
         rgba[FXP_GCOMP] = FXP_LERP(3, t, FXP_UP6(col[0][FXP_GCOMP], glsb ^ selb),
                                    FXP_UP6(col[1][FXP_GCOMP], glsb));
         rgba[FXP_RCOMP] = FXP_LERP(3, t, FXP_UP5(col[0][FXP_RCOMP]), FXP_UP5(col[1][FXP_RCOMP]));
      }
      rgba[FXP_ACOMP] = 255;
   }
}

static void fxp_decode_1ALPHA(const unsigned char *code, int t, unsigned char *rgba)
{
   const unsigned char *cc = code;
   if (fxp_sel(cc, 124) & 1) {
      unsigned int col0[4];
      if (t & 16) {
         t &= 15;
         t = (fxp_w(cc + 4) >> (t * 2)) & 3;
         col0[FXP_BCOMP] = fxp_w(code + 11) >> 6;
         col0[FXP_GCOMP] = fxp_sel(cc, 99);
         col0[FXP_RCOMP] = fxp_sel(cc, 104);
         col0[FXP_ACOMP] = fxp_sel(cc, 119);
      } else {
         t = (fxp_w(cc) >> (t * 2)) & 3;
         col0[FXP_BCOMP] = fxp_sel(cc, 64);
         col0[FXP_GCOMP] = fxp_sel(cc, 69);
         col0[FXP_RCOMP] = fxp_sel(cc, 74);
         col0[FXP_ACOMP] = fxp_sel(cc, 109);
      }
      if (t == 0) {
         rgba[FXP_BCOMP] = FXP_UP5(col0[FXP_BCOMP]);
         rgba[FXP_GCOMP] = FXP_UP5(col0[FXP_GCOMP]);
         rgba[FXP_RCOMP] = FXP_UP5(col0[FXP_RCOMP]);
         rgba[FXP_ACOMP] = FXP_UP5(col0[FXP_ACOMP]);
      } else if (t == 3) {
         rgba[FXP_BCOMP] = FXP_UP5(fxp_sel(cc, 79));
         rgba[FXP_GCOMP] = FXP_UP5(fxp_sel(cc, 84));
         rgba[FXP_RCOMP] = FXP_UP5(fxp_sel(cc, 89));
         rgba[FXP_ACOMP] = FXP_UP5(fxp_sel(cc, 114));
      } else {
         rgba[FXP_BCOMP] = FXP_LERP(3, t, FXP_UP5(col0[FXP_BCOMP]), FXP_UP5(fxp_sel(cc, 79)));
         rgba[FXP_GCOMP] = FXP_LERP(3, t, FXP_UP5(col0[FXP_GCOMP]), FXP_UP5(fxp_sel(cc, 84)));
         rgba[FXP_RCOMP] = FXP_LERP(3, t, FXP_UP5(col0[FXP_RCOMP]), FXP_UP5(fxp_sel(cc, 89)));
         rgba[FXP_ACOMP] = FXP_LERP(3, t, FXP_UP5(col0[FXP_ACOMP]), FXP_UP5(fxp_sel(cc, 114)));
      }
   } else {
      if (t & 16) {
         cc += 4;
         t &= 15;
      }
      t = (fxp_w(cc) >> (t * 2)) & 3;
      if (t == 3) {
         memset(rgba, 0, 4);
      } else {
         uint32_t kk;
         rgba[FXP_ACOMP] = FXP_UP5(fxp_w(code + 12) >> (t * 5 + 13));
         t *= 15;
         kk = fxp_w(code + 8 + t / 8) >> (t & 7);
         rgba[FXP_BCOMP] = FXP_UP5(kk);
         rgba[FXP_GCOMP] = FXP_UP5(kk >> 5);
         rgba[FXP_RCOMP] = FXP_UP5(kk >> 10);
      }
   }
}

/* Mesa's fxt1_decode_1: texel (i, j) of a width-wide FXT1 image */
static void fxp_decode_1(const void *texture, int width, int i, int j, unsigned char *rgba)
{
   static void (*const decode_1[])(const unsigned char *, int, unsigned char *) = {
      fxp_decode_1HI, fxp_decode_1HI, fxp_decode_1CHROMA, fxp_decode_1ALPHA,
      fxp_decode_1MIXED, fxp_decode_1MIXED, fxp_decode_1MIXED, fxp_decode_1MIXED
   };
   const unsigned char *code = (const unsigned char *)texture +
                               ((j / 4) * (width / 8) + (i / 8)) * 16;
   int mode = fxp_sel(code, 125) & 7;
   int t = i & 7;
   if (t & 4)
      t += 12;
   t += (j & 3) * 4;
   decode_1[mode](code, t, rgba);
}

/* ---- Mesa 6.2's old encoder for an OPAQUE block (fxt1_quantize_MIXED0) ---- */

static int fxp_variance(unsigned char input[32][4], int nc, int n)
{
   int i, k, best = 0, sx, sx2;
   double var, maxvar = -1, teenth = 1.0 / n;
   for (i = 0; i < nc; i++) {
      sx = sx2 = 0;
      for (k = 0; k < n; k++) {
         int t = input[k][i];
         sx += t;
         sx2 += t * t;
      }
      var = sx2 * teenth - sx * sx * teenth * teenth;
      if (maxvar < var) {
         maxvar = var;
         best = i;
      }
   }
   return best;
}

/* one microtile of Mesa's MIXED0: endpoints = the texels with the lowest and
 * highest value of the max-variance channel; returns the 32-bit index word */
static uint32_t fxp_mixed0_tile(unsigned char (*input)[4], unsigned char (*vec)[4])
{
   const int n_vect = 3, n_comp = 3;
   float b, iv[4];
   int i, k, minCol = 0, maxCol = 0, minVal = 1000, maxVal = -1;
   int mv = fxp_variance(input, n_comp, 16);
   uint32_t lo = 0;

   for (k = 0; k < 16; k++) {
      int t = input[k][mv];
      if (minVal > t) { minVal = t; minCol = k; }
      if (maxVal < t) { maxVal = t; maxCol = k; }
   }
   for (i = 0; i < n_comp; i++) {
      vec[0][i] = input[minCol][i];
      vec[1][i] = input[maxCol][i];
   }
   if (minCol != maxCol) {
      float d2 = 0, rd2;
      for (i = 0; i < n_comp; i++) {
         iv[i] = vec[1][i] - vec[0][i];
         d2 += iv[i] * iv[i];
      }
      rd2 = (float)n_vect / d2;
      b = 0;
      for (i = 0; i < n_comp; i++) {
         b -= iv[i] * vec[0][i];
         iv[i] *= rd2;
      }
      b = b * rd2 + 0.5f;
      for (k = 15; k >= 0; k--) {
         int texel;
         float dot = 0;
         for (i = 0; i < n_comp; i++)
            dot += input[k][i] * iv[i];
         texel = (int)(dot + b);
         if (texel < 0) texel = 0;
         else if (texel > n_vect) texel = n_vect;
         lo <<= 2;
         lo |= texel;
      }
      /* funky encoding for LSB of green */
      if ((int)((lo >> 1) & 1) != (((vec[1][FXP_GCOMP] ^ vec[0][FXP_GCOMP]) >> 2) & 1)) {
         for (i = 0; i < n_comp; i++) {
            vec[1][i] = input[minCol][i];
            vec[0][i] = input[maxCol][i];
         }
         lo = ~lo;
      }
   }
   return lo;
}

/* the whole opaque block, Mesa's bit layout */
static void fxp_mesa_mixed0(unsigned char input[32][4], unsigned char out[16])
{
   unsigned char vec[4][4];
   uint32_t w[4];
   uint64_t hi;
   int i, j;

   w[0] = fxp_mixed0_tile(input, vec);
   w[1] = fxp_mixed0_tile(input + 16, vec + 2);
   hi = 8 | (vec[3][FXP_GCOMP] & 4) | ((vec[1][FXP_GCOMP] >> 1) & 2);
   for (j = 3; j >= 0; j--)
      for (i = 0; i < 3; i++) {
         hi <<= 5;
         hi |= (uint64_t)(vec[j][i] >> 3);
      }
   w[2] = (uint32_t)hi;
   w[3] = (uint32_t)(hi >> 32);
   memcpy(out, w, 16);
}

#endif /* FXT1_MESA_PIN_H */
