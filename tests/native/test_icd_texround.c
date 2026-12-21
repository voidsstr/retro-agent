/* test_icd_texround.c
 *
 * ICD candidate RETROGL_TEXROUND (0.1.105 candidate, 2026-12-21, clean-room
 * lane; fork retro3dfx-gl branch retro3dfx-0105-texround 54b8096,
 * src/mesa/main/texround16.h, used by main/texstore.c's RGB565 / ARGB4444 /
 * ARGB1555 packers). Mesa's PACK_COLOR_* keep the top n bits of an 8-bit
 * channel; the VSA-100's texture unit (Napalm spec, textureMode tformat) and
 * Mesa's own software fetch expand a texel channel by MSB replication, so the
 * kept bits come back as a contrast stretch. The candidate stores the code
 * whose expansion is nearest the source instead. This test asserts:
 *
 * - texround16_expand IS MSB replication, against a definition written
 *   independently here ({c[4:0], c[4:2]}, {c[5:0], c[5:4]}, {c[3:0], c[3:0]});
 * - texround16_code is the nearest code for every 8-bit value of every width,
 *   the lower one on a tie, monotonic, and 0 -> 0, 255 -> all ones (black,
 *   white and a binary alpha are unchanged);
 * - THE FIX AND THE OLD VALUE: for each width, the first input where the
 *   rounding and Mesa's truncation part, with both codes and both errors;
 * - the figures the fork's comment and the CHANGELOG quote: PSNR over the 256
 *   inputs 31.85 -> 34.35 dB (4-bit), 37.92 -> 40.52 (5-bit), 44.15 -> 46.30
 *   (6-bit); worst error 15/7/3 -> 8/4/2; the truncation's mean bias -4/-2/-1
 *   on the dark half and +4/+2/+1 on the bright half, and the rounding's 0;
 * - texround16_fill writes exactly texround16_code into its table.
 *
 * TRUE SOURCE: texround16.h when this checkout's fork clone carries it, else
 * the pinned copy tests/native/texround16_pin.h (byte for byte the fork's
 * header, checked by tests/python/test_icd_texround_source.py).
 */
#include "munit.h"
#include <math.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/main/texround16.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/main/texround16.h"
#    define TR_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl src/mesa/main/texround16.h"
#  endif
#endif
#ifndef TR_FROM
#  include "texround16_pin.h"
#  define TR_FROM "pinned copy: tests/native/texround16_pin.h"
#endif

static const int WIDTHS[] = { 4, 5, 6 };

/* MSB replication, written out per width (not from the header's formula) */
static int ref_expand(int c, int bits)
{
   switch (bits) {
   case 4: return (c << 4) | c;
   case 5: return (c << 3) | (c >> 2);
   case 6: return (c << 2) | (c >> 4);
   }
   return -1;
}

TEST(expand_is_msb_replication) {
   int w, c;
   for (w = 0; w < 3; w++) {
      int bits = WIDTHS[w];
      for (c = 0; c < (1 << bits); c++)
         CHECK_EQ_I(texround16_expand(c, bits), ref_expand(c, bits));
      CHECK_EQ_I(texround16_expand((1 << bits) - 1, bits), 255);
      CHECK_EQ_I(texround16_expand(0, bits), 0);
   }
}

TEST(code_is_the_nearest_for_every_value) {
   int w, x, c;
   for (w = 0; w < 3; w++) {
      int bits = WIDTHS[w], prev = 0;
      for (x = 0; x < 256; x++) {
         int got = texround16_code(x, bits);
         int err = abs(ref_expand(got, bits) - x);
         CHECK((got) >= (0), "got >= 0");
         CHECK((got) < (1 << bits), "got < 1 << bits");
         for (c = 0; c < (1 << bits); c++) {
            int e = abs(ref_expand(c, bits) - x);
            CHECK((err) <= (e), "err <= e");               /* nearest */
            if (e == err)
               CHECK((got) <= (c), "got <= c");            /* lower on a tie */
         }
         CHECK((got) >= (prev), "got >= prev");               /* monotonic */
         prev = got;
      }
      CHECK_EQ_I(texround16_code(0, bits), 0);
      CHECK_EQ_I(texround16_code(255, bits), (1 << bits) - 1);
   }
}

/* the first input where the two part, per width - both values pinned */
TEST(the_fix_and_the_old_truncation) {
   /* {bits, first x where they part, rounded code, truncated code} */
   static const int cases[][4] = { { 4, 9, 1, 0 }, { 5, 5, 1, 0 }, { 6, 3, 1, 0 } };
   int i, x;
   for (i = 0; i < 3; i++) {
      int bits = cases[i][0], first = -1;
      for (x = 0; x < 256 && first < 0; x++)
         if (texround16_code(x, bits) != texround16_trunc(x, bits))
            first = x;
      CHECK_EQ_I(first, cases[i][1]);
      CHECK_EQ_I(texround16_code(first, bits), cases[i][2]);
      CHECK_EQ_I(texround16_trunc(first, bits), cases[i][3]);
      /* the old code is the farther one */
      CHECK(abs(ref_expand(cases[i][2], bits) - first) < abs(ref_expand(cases[i][3], bits) - first),
            "the rounded code is nearer the source than the truncated one");
      /* and truncation is Mesa's PACK_COLOR_* mask, shifted down */
      CHECK_EQ_I(texround16_trunc(0xff, bits), (1 << bits) - 1);
      CHECK_EQ_I(texround16_trunc(first, bits), (first & (0xff << (8 - bits)) & 0xff) >> (8 - bits));
   }
   /* by hand, 5-bit (codes 0/1 expand to 0/8, codes 30/31 to 247/255):
      dark  x = 7:   truncation 0 (error 7), rounding 1 (error 1);
      bright x = 250: truncation 31 (error 5), rounding 30 (error 3) */
   CHECK_EQ_I(texround16_trunc(7, 5), 0);
   CHECK_EQ_I(texround16_code(7, 5), 1);
   CHECK_EQ_I(texround16_trunc(250, 5), 31);
   CHECK_EQ_I(texround16_code(250, 5), 30);
}

static double psnr(double mse) { return 10.0 * log10(255.0 * 255.0 / mse); }

TEST(the_quoted_figures) {
   /* {bits, trunc dB x100, round dB x100, trunc worst, round worst, dark bias, bright bias} */
   static const int fig[][7] = {
      { 4, 3185, 3435, 15, 8, -4, 4 },
      { 5, 3792, 4052, 7, 4, -2, 2 },
      { 6, 4415, 4630, 3, 2, -1, 1 },
   };
   int i, x;
   for (i = 0; i < 3; i++) {
      int bits = fig[i][0], wt = 0, wr = 0;
      double st = 0, sr = 0, dark_t = 0, bright_t = 0, dark_r = 0, bright_r = 0;
      for (x = 0; x < 256; x++) {
         int et = ref_expand(texround16_trunc(x, bits), bits) - x;
         int er = ref_expand(texround16_code(x, bits), bits) - x;
         st += (double) et * et;
         sr += (double) er * er;
         if (abs(et) > wt) wt = abs(et);
         if (abs(er) > wr) wr = abs(er);
         if (x < 128) { dark_t += et; dark_r += er; } else { bright_t += et; bright_r += er; }
      }
      CHECK_EQ_I((int) floor(psnr(st / 256) * 100 + 0.5), fig[i][1]);
      CHECK_EQ_I((int) floor(psnr(sr / 256) * 100 + 0.5), fig[i][2]);
      CHECK_EQ_I(wt, fig[i][3]);
      CHECK_EQ_I(wr, fig[i][4]);
      CHECK((dark_t / 128) == (double)(fig[i][5]), "dark_t / 128 == fig[i][5]");
      CHECK((bright_t / 128) == (double)(fig[i][6]), "bright_t / 128 == fig[i][6]");
      CHECK((fabs(dark_r / 128)) < (0.5), "fabs(dark_r / 128) < 0.5");
      CHECK((fabs(bright_r / 128)) < (0.5), "fabs(bright_r / 128) < 0.5");
   }
}

TEST(fill_writes_the_codes) {
   unsigned char lut[256];
   int w, x;
   for (w = 0; w < 3; w++) {
      texround16_fill(lut, WIDTHS[w]);
      for (x = 0; x < 256; x++)
         CHECK_EQ_I(lut[x], texround16_code(x, WIDTHS[w]));
   }
}

MUNIT_MAIN("MesaFX RETROGL_TEXROUND: 16-bit texels rounded for the TMU's MSB replication (ICD 0.1.105 candidate, " TR_FROM ")", {
   RUN(expand_is_msb_replication);
   RUN(code_is_the_nearest_for_every_value);
   RUN(the_fix_and_the_old_truncation);
   RUN(the_quoted_figures);
   RUN(fill_writes_the_codes);
})
