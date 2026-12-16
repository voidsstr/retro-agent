/* test_icd_d3palspeed.c
 *
 * Guards voodoo-cleanroom ICD 0.1.94's cheap DOT3 palette (fork retro3dfx-gl,
 * branch retro3dfx-094-palette: src/mesa/drivers/glide/fxd3pal.h, used by
 * fxsetup.c fxd3_ensure; switch RETROGL_DOT3PAL).
 *
 * The defect it answers: on .124 DOOM 3's bump pass with the palette ran 7 %
 * below the per-vertex-only path (640x480: 11.3 against 12.1 fps) and nearly
 * every DOT3 draw downloads its own palette (790,099 in 794,785 draws). 0.1.93
 * rebuilt each palette from the source bytes with fxd3_dot8 per entry and, in
 * the vertex mode, a hardware DIVISION by 2z per entry (divl in its object
 * code, ~40 cycles on the Athlon XP). 0.1.94's default ("fast") decodes each
 * source palette once, builds an entry with integer multiplies only - x / 255
 * by (x + 1 + (x >> 8)) >> 8, the ratio by one reciprocal per palette - keys
 * a FLAT palette without its light texel, and does not resend a palette the
 * table holds at the card's 6-bit precision.
 *
 * What is proven here, against 0.1.93's own builders kept in fxdoom3.h as the
 * reference (asserting BOTH the new value and that the reference is what it
 * was):
 *   - each identity EXHAUSTIVELY over every value it can be given;
 *   - the builders BIT-EXACT (0 differences, stricter than the +-1 allowed)
 *     for DOOM 3's own normal palette against every texel of a 32 x 32
 *     normalisation cube and a lattice over all light bytes, and for random
 *     palettes;
 *   - a simulated run of draws, palette changes and table swaps leaves the
 *     card holding (at 6666 precision) exactly the table each draw needs, and
 *     never sends more than 0.1.93 did.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries fxd3pal.h, else the pinned byte-identical copy
 * fxd3pal_pin.h (fxdoom3.h likewise, fxdoom3_pin.h);
 * tests/python/test_icd_d3palspeed_source.py keeps them equal and ties the
 * driver's call sites, switch, logging and capability markers to the source.
 */
#include "munit.h"
#include <string.h>
#include <math.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#  endif
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3pal.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3pal.h"
#    define FXD3P_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxd3pal.h"
#  endif
#endif
#ifndef FXDOOM3_H
#  include "fxdoom3_pin.h"
#endif
#ifndef FXD3PAL_H
#  include "fxd3pal_pin.h"
#  define FXD3P_FROM "pinned copy: tests/native/fxd3pal_pin.h"
#endif

/* ---- fixtures ---------------------------------------------------------- */

static unsigned long rng_state = 12345u;
static unsigned int
rnd(void)
{
   rng_state = rng_state * 1103515245ul + 12345ul;
   return (unsigned int) ((rng_state >> 8) & 0xffffffu);
}

/* DOOM 3's normal palette (Image_init.cpp SetNormalPalette, as ported in
 * research doom3-v5/r12 section 10): a 16 x 16 grid in x/y, z derived, entry
 * 255 the null normal; glColorTableEXT(GL_RGB) -> fxddtex.c convertPalette
 * packs 0xFF<<24 | R<<16 | G<<8 | B */
static void
doom3_palette(unsigned int pal[256])
{
   int c2o[16], i, j;
   for (i = 0; i < 8; i++) {
      double f = (i + 1) / 8.5, y = 1.0 - sqrt(1.0 - f * f);
      c2o[7 - i] = 127 - (int) (y * 127 + 0.5);
      c2o[8 + i] = 128 + (int) (y * 127 + 0.5);
   }
   for (i = 0; i < 16; i++)
      for (j = 0; j < 16; j++) {
         double v0 = (c2o[i] - 127.5) / 128, v1 = (c2o[j] - 127.5) / 128;
         double t = 1.0 - (v0 * v0 + v1 * v1), v2 = sqrt(t < 0 ? 0 : t);
         unsigned r = (unsigned) (128 + floor(127 * v0 + 0.5));
         unsigned g = (unsigned) (128 + floor(127 * v1));
         unsigned b = (unsigned) (128 + floor(127 * v2));
         pal[i * 16 + j] = 0xff000000u | (r << 16) | (g << 8) | b;
      }
   pal[255] = 0xff808080u;
}

/* the light texels of DOOM 3's 32 x 32 normalisation cube (128 + 127 x the
 * unit direction through each texel centre, every face; Image_init.cpp
 * R_MakeNormalizeVectorCubeMap): 6144 keys R<<16 | G<<8 | B */
static int
normcube_keys(unsigned int *keys)
{
   int f, x, y, n = 0;
   for (f = 0; f < 6; f++)
      for (y = 0; y < 32; y++)
         for (x = 0; x < 32; x++) {
            double s = (x + 0.5) / 16.0 - 1.0, t = (y + 0.5) / 16.0 - 1.0, v[3], l;
            int c;
            unsigned b[3];
            switch (f) {   /* ARB_texture_cube_map table 3.21 inverted */
            case 0: v[0] = 1;  v[1] = -t; v[2] = -s; break;
            case 1: v[0] = -1; v[1] = -t; v[2] = s;  break;
            case 2: v[0] = s;  v[1] = 1;  v[2] = t;  break;
            case 3: v[0] = s;  v[1] = -1; v[2] = -t; break;
            case 4: v[0] = s;  v[1] = -t; v[2] = 1;  break;
            default: v[0] = -s; v[1] = -t; v[2] = -1; break;
            }
            l = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
            for (c = 0; c < 3; c++)
               b[c] = (unsigned) (128.0 + 127.0 * v[c] / l);
            keys[n++] = (b[0] << 16) | (b[1] << 8) | b[2];
         }
   return n;
}

/* Glide's 6666 palette download (h5 gtexdl.c _grTexDownloadPaletteExt, the
 * non-GR_TEXTABLE_PALETTE branch): what the card is sent for one entry */
static unsigned int
glide6666(unsigned int e)
{
   return ((e & 0xfc000000u) >> 8) | ((e & 0x00fc0000u) >> 6)
        | ((e & 0x0000fc00u) >> 4) | ((e & 0x000000fcu) >> 2);
}

/* ---- tests ------------------------------------------------------------- */

TEST(header_under_test)
{
   printf("    (%s)\n", FXD3P_FROM);
   CHECK(FXD3P_REF == 0 && FXD3P_FAST == 1 && FXD3P_NODL == 2, "RETROGL_DOT3PAL values");
   CHECK(FXD3P_KEEP == 0 && FXD3P_SAME == 1 && FXD3P_SEND == 2, "prepare's answers");
   CHECK_EQ_U(FXD3P_KEY_VALID, 0x01000000u);      /* fxdrv.h FXD3_KEY_VALID */
   CHECK_EQ_U(FXD3P_KEY_COHERENT, 0x02000000u);   /* fxsetup.c FXD3_KEY_COHERENT */
   CHECK_EQ_U(FXD3P_6666_MASK, 0xFCFCFCFCu);
}

TEST(the_switch_reads_its_words_and_defaults_to_fast)
{
   int k;
   CHECK_EQ_I(fxd3p_mode(NULL, &k), FXD3P_FAST);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("", &k), FXD3P_FAST);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode(" \t", &k), FXD3P_FAST);      CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("fast", &k), FXD3P_FAST);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode(" FAST ", &k), FXD3P_FAST);   CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("1", &k), FXD3P_FAST);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("On", &k), FXD3P_FAST);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("0", &k), FXD3P_REF);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("0 ", &k), FXD3P_REF);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("off", &k), FXD3P_REF);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("REF", &k), FXD3P_REF);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("nodl", &k), FXD3P_NODL);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode(" NoDL", &k), FXD3P_NODL);    CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3p_mode("2", &k), FXD3P_FAST);        CHECK_EQ_I(k, 0);
   CHECK_EQ_I(fxd3p_mode("faster", &k), FXD3P_FAST);   CHECK_EQ_I(k, 0);
   CHECK_EQ_I(fxd3p_mode("no dl", &k), FXD3P_FAST);    CHECK_EQ_I(k, 0);
   CHECK_EQ_I(fxd3p_mode("0", NULL), FXD3P_REF);       /* known is optional */
   CHECK(strcmp(fxd3p_mode_name(FXD3P_FAST), "fast") == 0, "name fast");
   CHECK(strcmp(fxd3p_mode_name(FXD3P_REF), "0") == 0, "name 0");
   CHECK(strcmp(fxd3p_mode_name(FXD3P_NODL), "nodl") == 0, "name nodl");
   /* every name reads back as its own mode */
   CHECK_EQ_I(fxd3p_mode(fxd3p_mode_name(FXD3P_REF), NULL), FXD3P_REF);
   CHECK_EQ_I(fxd3p_mode(fxd3p_mode_name(FXD3P_NODL), NULL), FXD3P_NODL);
   CHECK_EQ_I(fxd3p_mode(fxd3p_mode_name(FXD3P_FAST), NULL), FXD3P_FAST);
}

/* x / 255 by (x + 1 + (x >> 8)) >> 8: exact for EVERY x in [0, 65534]; the
 * builders feed it s + 127 with s clamped to [0, 65025], i.e. [127, 65152] */
TEST(div255_is_exact_over_its_whole_range)
{
   unsigned int x;
   unsigned long bad = 0;
   for (x = 0; x <= 65534u; x++)
      if (fxd3p_div255(x) != x / 255u)
         bad++;
   CHECK_EQ_U(bad, 0);
   /* the bound is real: 65535 is the first value it misses (so the clamp
    * before it matters) */
   CHECK_EQ_U(65535u / 255u, 257u);
   CHECK_EQ_U(fxd3p_div255(65535u), 256u);
   CHECK(65025u + 127u <= 65534u, "the largest value the builders pass is inside the range");
}

/* fxd3p_dot and fxd3_dot8 compute the SAME integer sum s and differ only in
 * how they clamp and round it, so they agree everywhere iff they agree for
 * every s the byte inputs can produce. s is a sum of three products of odd
 * numbers (2c - 255), so it is odd; with b = (255, 128, 128) and a = (ar, ag,
 * 128), s = 255(2ar - 255) + (2ag - 255) + 1 reaches EVERY odd value in
 * [-65279, 65281] - the clamp range [-65025, 65025] and beyond on both sides.
 * The 65,536 pairs below therefore prove fxd3p_dot == fxd3_dot8 for all
 * 2^48 inputs. */
TEST(the_dot_equals_fxd3_dot8_for_every_reachable_sum)
{
   static unsigned char hit[(2 * 65281 + 1 + 7) / 8];
   unsigned ar, ag;
   unsigned long bad = 0, missing = 0;
   long s;
   const int lb[4] = { 2 * 255 - 255, 2 * 128 - 255, 2 * 128 - 255, 0 };
   memset(hit, 0, sizeof(hit));
   for (ar = 0; ar < 256; ar++)
      for (ag = 0; ag < 256; ag++) {
         int n[4] = { 2 * (int) ar - 255, 2 * (int) ag - 255, 2 * 128 - 255, 0 };
         unsigned ref = fxd3_dot8(ar, ag, 128, 255, 128, 128);
         unsigned got = fxd3p_dot(n, lb[0], lb[1], lb[2]);
         s = (long) n[0] * lb[0] + (long) n[1] * lb[1] + (long) n[2] * lb[2];
         if (got != ref)
            bad++;
         if (s >= -65281 && s <= 65281) {
            long o = s + 65281;
            hit[o >> 3] |= (unsigned char) (1u << (o & 7));
         }
      }
   CHECK_EQ_U(bad, 0);
   for (s = -65025; s <= 65025; s += 2) {   /* every odd sum inside the clamp */
      long o = s + 65281;
      if (!(hit[o >> 3] & (1u << (o & 7))))
         missing++;
   }
   CHECK_EQ_U(missing, 0);
   /* and a random sweep of all six bytes, as a cross-check */
   bad = 0;
   for (ar = 0; ar < 1000000u; ar++) {
      unsigned a = rnd(), b = rnd();
      int n[4] = { 2 * (int) ((a >> 16) & 255) - 255, 2 * (int) ((a >> 8) & 255) - 255,
                   2 * (int) (a & 255) - 255, 0 };
      if (fxd3p_dot(n, 2 * (int) ((b >> 16) & 255) - 255, 2 * (int) ((b >> 8) & 255) - 255,
                    2 * (int) (b & 255) - 255)
          != fxd3_dot8((a >> 16) & 255, (a >> 8) & 255, a & 255,
                       (b >> 16) & 255, (b >> 8) & 255, b & 255))
         bad++;
   }
   CHECK_EQ_U(bad, 0);
}

/* the ratio entry min(255, (n x 255 + z) / (2z)) by one reciprocal per
 * palette, for EVERY n the dot can give (0..255) and every z the builder can
 * use (floored at 32, at most 255) */
TEST(the_ratio_by_reciprocal_equals_the_division_for_every_n_and_z)
{
   unsigned n, z;
   unsigned long bad = 0;
   for (z = 32; z <= 255; z++) {
      unsigned m = fxd3p_recip(2 * z);
      /* m = ceil(2^32 / 2z) */
      CHECK((unsigned long long) m * (2 * z) >= 4294967296ull
            && (unsigned long long) (m - 1) * (2 * z) < 4294967296ull, "the reciprocal is the ceiling");
      for (n = 0; n <= 255; n++) {
         unsigned long v = ((unsigned long) n * 255 + z) / (2 * z);
         unsigned want = v > 255 ? 255 : (unsigned) v;
         if (fxd3p_ratio(n, z, m) != want)
            bad++;
      }
   }
   CHECK_EQ_U(bad, 0);
   /* the flat normal's z, floored at 32: fxd3_build_palette_ratio's z, for
    * a lattice over every light byte */
   bad = 0;
   {
      unsigned lr, lg, lb;
      for (lr = 0; lr < 256; lr += 3)
         for (lg = 0; lg < 256; lg += 5)
            for (lb = 0; lb < 256; lb++) {
               unsigned want = fxd3_dot8(128, 128, 255, lr, lg, lb);
               if (want < 32)
                  want = 32;
               if (fxd3p_flat_z(2 * (int) lr - 255, 2 * (int) lg - 255, 2 * (int) lb - 255) != want)
                  bad++;
            }
   }
   CHECK_EQ_U(bad, 0);
}

/* the reference builder IS that formula: each entry of 0.1.93's ratio palette
 * is min(255, (fxd3_dot8(entry, L) x 255 + z) / (2z)) with z the flat normal's
 * term floored at 32 - so the exhaustive check above covers it */
TEST(the_reference_ratio_palette_is_the_formula)
{
   static unsigned src[256], ref[256];
   unsigned long bad = 0;
   int it, i;
   for (it = 0; it < 300; it++) {
      unsigned lr = rnd() & 255, lg = rnd() & 255, lb = rnd() & 255, z;
      for (i = 0; i < 256; i++)
         src[i] = rnd() | ((rnd() & 255u) << 24);
      fxd3_build_palette_ratio(src, lr, lg, lb, 1, ref);
      z = fxd3_dot8(128, 128, 255, lr, lg, lb);
      if (z < 32)
         z = 32;
      for (i = 0; i < 256; i++) {
         unsigned long nn = fxd3_dot8((src[i] >> 16) & 255, (src[i] >> 8) & 255, src[i] & 255,
                                      lr, lg, lb);
         unsigned long v = (nn * 255 + z) / (2 * z);
         unsigned d = v > 255 ? 255 : (unsigned) v;
         if (ref[i] != d * 0x01010101u)
            bad++;
      }
   }
   CHECK_EQ_U(bad, 0);
}

static unsigned long
diff_palettes(const unsigned *a, const unsigned *b)
{
   unsigned long d = 0;
   int i;
   for (i = 0; i < 256; i++)
      if (a[i] != b[i])
         d++;
   return d;
}

/* DOOM 3's own palette against every light texel of its normalisation cube
 * and a lattice over all light bytes: 0 differences in either builder */
TEST(the_builders_are_bit_exact_for_doom3_normals_and_every_cube_texel)
{
   static unsigned src[256], a[256], b[256], keys[6144];
   static int n[256][4];
   unsigned long bad = 0, cases = 0, maxd = 0;
   int nk = normcube_keys(keys), k, i;
   unsigned lr, lg, lb;
   doom3_palette(src);
   fxd3p_decode(src, n);
   CHECK_EQ_I(nk, 6144);
   for (k = 0; k < nk; k++) {
      lr = keys[k] >> 16; lg = (keys[k] >> 8) & 255; lb = keys[k] & 255;
      fxd3_build_palette_ratio(src, lr, lg, lb, 1, a);
      fxd3p_build_ratio((const int (*)[4]) n, lr, lg, lb, 1, b);
      bad += diff_palettes(a, b);
      fxd3_build_palette(src, lr, lg, lb, a);
      fxd3p_build((const int (*)[4]) n, lr, lg, lb, b);
      bad += diff_palettes(a, b);
      cases += 2;
   }
   for (lr = 0; lr < 256; lr += 17)
      for (lg = 0; lg < 256; lg += 17)
         for (lb = 0; lb < 256; lb += 17) {
            fxd3_build_palette_ratio(src, lr, lg, lb, 1, a);
            fxd3p_build_ratio((const int (*)[4]) n, lr, lg, lb, 1, b);
            for (i = 0; i < 256; i++) {
               unsigned long d = (a[i] & 255) > (b[i] & 255) ? (a[i] & 255) - (b[i] & 255)
                                                             : (b[i] & 255) - (a[i] & 255);
               if (d > maxd)
                  maxd = d;
            }
            bad += diff_palettes(a, b);
            fxd3_build_palette(src, lr, lg, lb, a);
            fxd3p_build((const int (*)[4]) n, lr, lg, lb, b);
            bad += diff_palettes(a, b);
            cases += 2;
         }
   printf("    (%lu palettes compared, %lu entries differ, largest difference %lu)\n",
          cases, bad, maxd);
   CHECK_EQ_U(bad, 0);     /* bit-exact: stricter than the +-1 the task allows */
   CHECK(maxd <= 1, "within 1 for every entry");
}

TEST(the_builders_are_bit_exact_for_random_palettes_and_lights)
{
   static unsigned src[256], a[256], b[256];
   static int n[256][4];
   unsigned long bad = 0;
   int it, i;
   for (it = 0; it < 3000; it++) {
      unsigned lr = rnd() & 255, lg = rnd() & 255, lb = rnd() & 255;
      int coh = (int) (rnd() & 1);
      for (i = 0; i < 256; i++)
         src[i] = rnd() | ((rnd() & 255u) << 24);
      if (it % 7 == 0)   /* palettes of extreme bytes reach the clamps */
         for (i = 0; i < 256; i++)
            src[i] = (rnd() & 1 ? 0xffu : 0u) << 16 | (rnd() & 1 ? 0xffu : 0u) << 8
                   | (rnd() & 1 ? 0xffu : 0u);
      fxd3p_decode(src, n);
      fxd3_build_palette_ratio(src, lr, lg, lb, coh, a);
      fxd3p_build_ratio((const int (*)[4]) n, lr, lg, lb, coh, b);
      bad += diff_palettes(a, b);
      fxd3_build_palette(src, lr, lg, lb, a);
      fxd3p_build((const int (*)[4]) n, lr, lg, lb, b);
      bad += diff_palettes(a, b);
   }
   CHECK_EQ_U(bad, 0);
}

/* a draw whose light vectors disagreed gets every entry 1.0 (byte 128) in
 * 0.1.93 whatever its light texel and source table - which is what lets
 * "fast" key it without either */
TEST(the_flat_palette_reads_neither_light_nor_source)
{
   static unsigned src[256], a[256], b[256];
   int it, i;
   unsigned long bad = 0;
   for (it = 0; it < 200; it++) {
      unsigned lr = rnd() & 255, lg = rnd() & 255, lb = rnd() & 255;
      for (i = 0; i < 256; i++)
         src[i] = rnd();
      fxd3_build_palette_ratio(src, lr, lg, lb, 0, a);
      fxd3p_build_ratio(0, lr, lg, lb, 0, b);   /* the normals are not read */
      for (i = 0; i < 256; i++)
         if (a[i] != 0x80808080u || b[i] != 0x80808080u)
            bad++;
   }
   CHECK_EQ_U(bad, 0);
   /* every flat key is one key; a coherent key and the draw mode's keys keep
    * their texel */
   CHECK(fxd3p_flat(0x123456u, 1) && !fxd3p_flat(0x123456u | FXD3P_KEY_COHERENT, 1),
         "flat = the vertex mode without the coherent bit");
   CHECK(!fxd3p_flat(0x123456u, 0), "the draw mode has no flat palette");
   CHECK_EQ_U(fxd3p_canon(0x123456u, 1), 0u);
   CHECK_EQ_U(fxd3p_canon(0xabcdefu, 1), 0u);
   CHECK_EQ_U(fxd3p_canon(0x123456u | FXD3P_KEY_COHERENT, 1), 0x123456u | FXD3P_KEY_COHERENT);
   CHECK_EQ_U(fxd3p_canon(0x123456u, 0), 0x123456u);
   CHECK_EQ_U(fxd3p_canon(0u, 0), 0u);   /* a black light texel in the draw mode stays itself */
}

/* "not sent again" compares what the card would be SENT: Glide's 6666 download
 * keeps the top six bits of each channel, so equal masked entries are the
 * same table on the card - and a difference in those bits is not */
TEST(same6666_is_the_cards_view_of_the_table)
{
   static unsigned a[256], b[256];
   int it, i;
   unsigned long bad = 0, same = 0;
   for (it = 0; it < 4000; it++) {
      int card_same = 1;
      for (i = 0; i < 256; i++) {
         a[i] = rnd() | ((rnd() & 255u) << 24);
         /* b: a with low bits changed (card-equal), sometimes a high bit too */
         b[i] = a[i] ^ ((rnd() & 0x03030303u));
         if (it % 3 == 0 && (rnd() & 255) == 0)
            b[i] ^= 0x04u << (8 * (rnd() & 3));
      }
      for (i = 0; i < 256; i++)
         if (glide6666(a[i]) != glide6666(b[i]))
            card_same = 0;
      if (fxd3p_same6666(a, b) != card_same)
         bad++;
      same += card_same;
   }
   CHECK_EQ_U(bad, 0);
   CHECK(same > 100 && same < 4000, "both outcomes were exercised");
   /* entries are one byte replicated: equal top six bits of d = equal table */
   CHECK(fxd3p_same6666((unsigned[256]) { 128u * 0x01010101u }, (unsigned[256]) { 131u * 0x01010101u }),
         "128 and 131 are one 6-bit level (32)");
   CHECK(!fxd3p_same6666((unsigned[256]) { 128u * 0x01010101u }, (unsigned[256]) { 132u * 0x01010101u }),
         "132 is the next level");
}

TEST(the_table_is_kept_only_when_it_holds_that_palette)
{
   static const int dummy1 = 1, dummy2 = 2;
   const void *s1 = &dummy1, *s2 = &dummy2;
   unsigned k = 0x445566u | FXD3P_KEY_COHERENT | FXD3P_KEY_VALID;
   CHECK(fxd3p_keep(1, k, s1, 7, k, s1, 7, 0), "same key, table, generation");
   CHECK(!fxd3p_keep(0, k, s1, 7, k, s1, 7, 0), "nothing in the table");
   CHECK(!fxd3p_keep(1, k, s1, 7, k ^ 1u, s1, 7, 0), "another light texel");
   CHECK(!fxd3p_keep(1, k, s1, 7, k, s2, 7, 0), "another source table");
   CHECK(!fxd3p_keep(1, k, s1, 7, k, s1, 8, 0), "the source table changed since");
   CHECK(fxd3p_keep(1, FXD3P_KEY_VALID, s1, 7, FXD3P_KEY_VALID, s2, 9, 1),
         "a flat palette reads neither table nor generation");
   CHECK(!fxd3p_keep(1, FXD3P_KEY_VALID, s1, 7, FXD3P_KEY_VALID, s2, 9, 0),
         "a non-flat key 0 (a black texel, draw mode) still needs its table");
   CHECK(!fxd3p_keep(1, 0x445566u | FXD3P_KEY_COHERENT, s1, 7, k, s1, 7, 0),
         "a stored key without the valid bit is no key");
}

TEST(the_cache_decodes_each_table_once_per_generation)
{
   static fxd3p_cache_t c;
   static unsigned t[6][256];
   const int (*n)[4];
   int i, j, d;
   memset(&c, 0, sizeof(c));
   for (j = 0; j < 6; j++)
      for (i = 0; i < 256; i++)
         t[j][i] = rnd();
   n = fxd3p_normals(&c, t[0], 1, &d);
   CHECK_EQ_I(d, 1);
   for (i = 0; i < 256; i++) {
      CHECK_EQ_I(n[i][0], 2 * (int) ((t[0][i] >> 16) & 255) - 255);
      CHECK_EQ_I(n[i][1], 2 * (int) ((t[0][i] >> 8) & 255) - 255);
      CHECK_EQ_I(n[i][2], 2 * (int) (t[0][i] & 255) - 255);
   }
   CHECK(fxd3p_normals(&c, t[0], 1, &d) == n && d == 0, "a hit");
   fxd3p_normals(&c, t[0], 2, &d);
   CHECK_EQ_I(d, 1);                                  /* the generation moved */
   for (j = 1; j < 4; j++) {
      fxd3p_normals(&c, t[j], 2, &d);
      CHECK_EQ_I(d, 1);
   }
   for (j = 0; j < 4; j++) {                          /* four tables fit */
      fxd3p_normals(&c, t[j], 2, &d);
      CHECK_EQ_I(d, 0);
   }
   fxd3p_normals(&c, t[4], 2, &d);                    /* a fifth replaces the oldest */
   CHECK_EQ_I(d, 1);
   fxd3p_normals(&c, t[0], 2, &d);
   CHECK_EQ_I(d, 1);
   fxd3p_normals(&c, t[4], 2, &d);
   CHECK_EQ_I(d, 0);
   /* a NULL slot never matches */
   CHECK(fxd3p_normals(&c, t[5], 2, &d) != 0 && d == 1, "a new table");
}

/* ---- a run of draws: the card always holds the table each draw needs ---- */

typedef struct {
   int inhw;
   unsigned key;
   const void *src;
   unsigned long gen;
   unsigned hw[256];      /* fxMesa->d3palHw: the entries last SENT */
   unsigned card[256];    /* what the card holds: glide6666 of the last sent */
   unsigned long sends, builds, keeps, sames;
} sim_t;

static void
sim_reset(sim_t *s)
{
   memset(s, 0, sizeof(*s));
   memset(s->card, 0xff, sizeof(s->card));   /* no glide6666 value: nothing sent yet */
}

/* the table went to something else (the real table, a new global palette):
 * the card holds no DOT3 palette - poisoned, so a draw that does not send
 * after this is caught */
static void
sim_table_out(sim_t *s)
{
   s->inhw = 0;
   memset(s->card, 0xff, sizeof(s->card));
}

static void
sim_send(sim_t *s, const unsigned pal[256])
{
   int i;
   for (i = 0; i < 256; i++)
      s->card[i] = glide6666(pal[i]);
   s->sends++;
}

/* fxsetup.c fxd3_ensure, "fast"/"nodl" */
static void
sim_fast(sim_t *s, int mode, int vertex, unsigned key, const unsigned *src, unsigned long gen,
         fxd3p_cache_t *c)
{
   static unsigned out[256];
   int dec, r = fxd3p_prepare(mode, vertex, key, src, gen, s->inhw, s->key, s->src, s->gen,
                              s->hw, c, out, &dec);
   if (r == FXD3P_KEEP) {
      s->keeps++;
      return;
   }
   s->builds++;
   if (r == FXD3P_SEND) {
      memcpy(s->hw, out, sizeof(s->hw));
      sim_send(s, out);
      s->inhw = 1;
   }
   else
      s->sames++;
   s->key = fxd3p_canon(key, vertex) | FXD3P_KEY_VALID;
   s->src = src;
   s->gen = gen;
}

/* fxsetup.c fxd3_ensure, RETROGL_DOT3PAL=0: 0.1.93's check + fxd3_download */
static void
sim_ref(sim_t *s, int vertex, unsigned key, const unsigned *src)
{
   static unsigned out[256];
   if (s->inhw && s->src == (const void *) src && s->key == (key | FXD3P_KEY_VALID)) {
      s->keeps++;
      return;
   }
   if (vertex)
      fxd3_build_palette_ratio(src, (key >> 16) & 255, (key >> 8) & 255, key & 255,
                               (key & FXD3P_KEY_COHERENT) != 0, out);
   else
      fxd3_build_palette(src, (key >> 16) & 255, (key >> 8) & 255, key & 255, out);
   s->builds++;
   sim_send(s, out);
   s->inhw = 1;
   s->key = (key & (FXD3P_KEY_RGB | FXD3P_KEY_COHERENT)) | FXD3P_KEY_VALID;
   s->src = src;
}

/* fxsetup.c fxd3_ensure, RETROGL_DOT3PAL=0 as 0.1.94 has it: 0.1.93's check
 * through fxd3p_keep with no flat sharing - the key, the table's address AND
 * the generation - then fxd3_download, then the generation stored */
static void
sim_ref_gen(sim_t *s, int vertex, unsigned key, const unsigned *src, unsigned long gen)
{
   static unsigned out[256];
   if (fxd3p_keep(s->inhw, s->key, s->src, s->gen, key | FXD3P_KEY_VALID, src, gen, 0)) {
      s->keeps++;
      return;
   }
   if (vertex)
      fxd3_build_palette_ratio(src, (key >> 16) & 255, (key >> 8) & 255, key & 255,
                               (key & FXD3P_KEY_COHERENT) != 0, out);
   else
      fxd3_build_palette(src, (key >> 16) & 255, (key >> 8) & 255, key & 255, out);
   s->builds++;
   sim_send(s, out);
   s->inhw = 1;
   s->key = (key & (FXD3P_KEY_RGB | FXD3P_KEY_COHERENT)) | FXD3P_KEY_VALID;
   s->src = src;
   s->gen = gen;
}

/* the table the draw needs: 0.1.93's builder on the source as it is now */
static int
card_holds_ideal(const sim_t *s, int vertex, unsigned key, const unsigned *src)
{
   static unsigned ideal[256];
   int i;
   if (vertex)
      fxd3_build_palette_ratio(src, (key >> 16) & 255, (key >> 8) & 255, key & 255,
                               (key & FXD3P_KEY_COHERENT) != 0, ideal);
   else
      fxd3_build_palette(src, (key >> 16) & 255, (key >> 8) & 255, key & 255, ideal);
   for (i = 0; i < 256; i++)
      if (s->card[i] != glide6666(ideal[i]))
         return 0;
   return 1;
}

/* Events, as the driver meets them: DOT3 draws (light texels from a small set
 * so keys repeat; runs of flat draws like a skinned model's surfaces), the
 * global palette re-set (fxDDTexPalette(NULL): table out, generation up), a
 * texture's own palette changed in place (generation up, table kept - 0.1.93
 * missed this one), the real table put back for another paletted texture
 * (fxd3_palette_for_setup: table out), a texture deleted (generation up). */
TEST(a_run_of_draws_leaves_the_card_the_table_each_draw_needs)
{
   static unsigned glb[256], tex[2][256], keys[6144];
   static fxd3p_cache_t c;
   sim_t f, r, g;
   int seq, step, vertex, i, inplace_events = 0;
   unsigned long fast_wrong = 0, ref_wrong = 0, ref_wrong_without_inplace = 0, gen_wrong = 0;
   unsigned long gsends = 0;
   unsigned long fsends = 0, rsends = 0, fbuilds = 0, rbuilds = 0, fsames = 0, draws = 0;
   int nk = normcube_keys(keys);

   for (seq = 0; seq < 12; seq++) {
      unsigned long gen = 1;
      int stale_possible = 0;   /* an in-place change happened (0.1.93 may keep by key) */
      vertex = seq % 3 != 2;    /* the vertex mode (the default), and the draw mode */
      memset(&c, 0, sizeof(c));
      sim_reset(&f);
      sim_reset(&r);
      sim_reset(&g);
      doom3_palette(glb);
      for (i = 0; i < 256; i++) {
         tex[0][i] = rnd();
         tex[1][i] = rnd();
      }
      for (step = 0; step < 500; step++) {
         unsigned e = rnd() % 100;
         if (e < 84) {   /* a DOT3 draw */
            const unsigned *src = (seq & 1) ? tex[rnd() & 1] : glb;
            unsigned key = keys[(rnd() % 40) * 151 % nk];
            int flatrun = (step / 25) % 2;   /* alternating runs */
            if (vertex && (!flatrun || (rnd() & 7) == 0))
               key |= FXD3P_KEY_COHERENT;
            sim_fast(&f, FXD3P_FAST, vertex, key, src, gen, &c);
            sim_ref(&r, vertex, key, src);
            sim_ref_gen(&g, vertex, key, src, gen);
            draws++;
            if (!card_holds_ideal(&g, vertex, key, src))
               gen_wrong++;
            if (!card_holds_ideal(&f, vertex, key, src))
               fast_wrong++;
            if (!card_holds_ideal(&r, vertex, key, src)) {
               ref_wrong++;
               if (!stale_possible)
                  ref_wrong_without_inplace++;
            }
         }
         else if (e < 87) {   /* the global palette re-set (same entries) */
            doom3_palette(glb);
            gen++;
            sim_table_out(&f);
            sim_table_out(&r);
            sim_table_out(&g);
         }
         else if (e < 90 && (seq & 1)) {   /* a texture's palette changed in place */
            unsigned *t = tex[rnd() & 1];
            for (i = 0; i < 256; i++)
               t[i] = rnd();
            gen++;
            stale_possible = 1;
            inplace_events++;
         }
         else if (e < 95) {   /* the real table back */
            sim_table_out(&f);
            sim_table_out(&r);
            sim_table_out(&g);
         }
         else {   /* a texture deleted */
            gen++;
         }
      }
      fsends += f.sends; rsends += r.sends; fbuilds += f.builds; rbuilds += r.builds;
      fsames += f.sames;
      gsends += g.sends;
      if (!(seq & 1))
         CHECK(f.sends <= r.sends, "fast never sends more than 0.1.93 (no in-place changes)");
   }
   printf("    (%lu draws; sends: fast %lu, 0.1.93 %lu; builds: fast %lu (%lu not sent), "
          "0.1.93 %lu; 0.1.93 held a stale table at %lu draw(s), after %d in-place change(s))\n",
          draws, fsends, rsends, fbuilds, fsames, rbuilds, ref_wrong, inplace_events);
   CHECK_EQ_U(fast_wrong, 0);                /* fast: always the table the draw needs */
   CHECK_EQ_U(gen_wrong, 0);                 /* =0 as 0.1.94 has it: likewise */
   CHECK_EQ_U(ref_wrong_without_inplace, 0); /* the model is 0.1.93, right until a change in place */
   CHECK(ref_wrong > 0, "the run reaches 0.1.93's stale table (else it proves nothing)");
   printf("    (=0 with the generation: %lu sends, never a stale table)\n", gsends);
   CHECK(fsends < rsends, "fast saves downloads (the flat runs share one)");
}

/* a run of flat draws (a skinned model: each vertex's light vector in its own
 * tangent frame) with different light texels: 0.1.93 sent the same all-1.0
 * table for each; fast sends it once */
TEST(a_run_of_flat_draws_shares_one_download)
{
   static unsigned glb[256], keys[6144];
   static fxd3p_cache_t c;
   sim_t f, r;
   int i, nk = normcube_keys(keys);
   memset(&c, 0, sizeof(c));
   sim_reset(&f);
   sim_reset(&r);
   doom3_palette(glb);
   for (i = 0; i < 10; i++) {
      unsigned key = keys[(i * 397) % nk];   /* no coherent bit: flat */
      sim_fast(&f, FXD3P_FAST, 1, key, glb, 1, &c);
      sim_ref(&r, 1, key, glb);
      CHECK(card_holds_ideal(&f, 1, key, glb), "fast: the flat table");
      CHECK(card_holds_ideal(&r, 1, key, glb), "0.1.93: the flat table");
   }
   CHECK_EQ_U(f.sends, 1);
   CHECK_EQ_U(f.builds, 1);
   CHECK_EQ_U(r.sends, 10);
   /* a coherent draw then needs its own table; the next flat one the flat again */
   sim_fast(&f, FXD3P_FAST, 1, keys[7] | FXD3P_KEY_COHERENT, glb, 1, &c);
   CHECK(card_holds_ideal(&f, 1, keys[7] | FXD3P_KEY_COHERENT, glb), "coherent after flat");
   sim_fast(&f, FXD3P_FAST, 1, keys[9], glb, 1, &c);
   CHECK(card_holds_ideal(&f, 1, keys[9], glb), "flat after coherent");
   CHECK_EQ_U(f.sends, 3);
}

/* a texture's own palette changed in place (glColorTable on the bound
 * texture): 0.1.93 kept the DOT3 palette it had built from the old entries
 * while the light texel matched; fast rebuilds it (the generation moved) */
TEST(an_in_place_palette_change_reaches_the_dot3_palette)
{
   static unsigned tex[256], keys[6144];
   static fxd3p_cache_t c;
   sim_t f, r;
   unsigned key;
   int i;
   normcube_keys(keys);
   key = keys[1234] | FXD3P_KEY_COHERENT;
   memset(&c, 0, sizeof(c));
   sim_reset(&f);
   sim_reset(&r);
   doom3_palette(tex);
   sim_fast(&f, FXD3P_FAST, 1, key, tex, 1, &c);
   sim_ref(&r, 1, key, tex);
   for (i = 0; i < 256; i++)   /* fxDDTexPalette(tObj): new entries, same address */
      tex[i] = (tex[i] & 0xff000000u) | ((255u - ((tex[i] >> 16) & 255)) << 16)
             | (tex[i] & 0xffffu);
   sim_fast(&f, FXD3P_FAST, 1, key, tex, 2, &c);   /* the generation moved */
   sim_ref(&r, 1, key, tex);
   CHECK(card_holds_ideal(&f, 1, key, tex), "fast: the table of the new entries");
   CHECK(!card_holds_ideal(&r, 1, key, tex), "0.1.93: the table of the OLD entries (its bug)");
   CHECK_EQ_U(f.sends, 2);
   CHECK_EQ_U(r.sends, 1);
}

/* [the 0.1.93 audit] RETROGL_DOT3PAL=0 keeps 0.1.93's builders and download
 * policy, but not its stale table: a texture's own palette rewritten in place
 * (glColorTable on the bound map: same address, same light texel) and a
 * freed texture's tfxTexInfo handed to the next paletted texture at the same
 * address both move the generation, which the reference mode now compares */
TEST(the_reference_mode_compares_the_generation_too)
{
   static unsigned tex[256], keys[6144];
   sim_t r, g;
   unsigned key;
   int i;
   normcube_keys(keys);
   key = keys[2222] | FXD3P_KEY_COHERENT;
   sim_reset(&r);
   sim_reset(&g);
   doom3_palette(tex);
   sim_ref(&r, 1, key, tex);
   sim_ref_gen(&g, 1, key, tex, 1);
   sim_ref_gen(&g, 1, key, tex, 1);              /* nothing changed: kept */
   CHECK_EQ_U(g.keeps, 1);
   CHECK_EQ_U(g.sends, 1);
   for (i = 0; i < 256; i++)                     /* in place: new normals, same address */
      tex[i] = (tex[i] & 0xff00ffffu) | ((255u - ((tex[i] >> 16) & 255)) << 16);
   sim_ref(&r, 1, key, tex);
   sim_ref_gen(&g, 1, key, tex, 2);
   CHECK(card_holds_ideal(&g, 1, key, tex), "=0 with the generation: the new entries' table");
   CHECK(!card_holds_ideal(&r, 1, key, tex), "0.1.93's check: the old entries' table (the bug)");
   CHECK_EQ_U(g.sends, 2);
   CHECK_EQ_U(r.sends, 1);
   /* freed and handed back at the same address with other entries: the
    * deletion moved the generation */
   for (i = 0; i < 256; i++)
      tex[i] = (tex[i] & 0xffff0000u) | ((tex[i] & 0xffu) << 8) | ((tex[i] >> 8) & 0xffu);
   sim_ref(&r, 1, key, tex);
   sim_ref_gen(&g, 1, key, tex, 3);
   CHECK(card_holds_ideal(&g, 1, key, tex), "a reused address: rebuilt");
   CHECK(!card_holds_ideal(&r, 1, key, tex), "0.1.93: kept by address and key");
   /* the draw mode's palette the same */
   sim_reset(&g);
   sim_ref_gen(&g, 0, keys[77], tex, 3);
   tex[5] ^= 0x00400000u;
   sim_ref_gen(&g, 0, keys[77], tex, 4);
   CHECK_EQ_U(g.sends, 2);
   CHECK(card_holds_ideal(&g, 0, keys[77], tex), "draw mode: the new entries");
}

/* a rebuild the table already holds - the generation moved (a texture was
 * deleted) but nothing the palette reads changed - is built and not sent */
TEST(a_rebuild_equal_to_the_table_is_not_sent)
{
   static unsigned glb[256], keys[6144];
   static fxd3p_cache_t c;
   sim_t f;
   unsigned key;
   normcube_keys(keys);
   key = keys[4321] | FXD3P_KEY_COHERENT;
   memset(&c, 0, sizeof(c));
   sim_reset(&f);
   doom3_palette(glb);
   sim_fast(&f, FXD3P_FAST, 1, key, glb, 1, &c);
   sim_fast(&f, FXD3P_FAST, 1, key, glb, 1, &c);   /* same everything: kept */
   CHECK_EQ_U(f.keeps, 1);
   sim_fast(&f, FXD3P_FAST, 1, key, glb, 2, &c);   /* fxDDTexDel bumped the generation */
   CHECK_EQ_U(f.builds, 2);
   CHECK_EQ_U(f.sames, 1);
   CHECK_EQ_U(f.sends, 1);
   CHECK(card_holds_ideal(&f, 1, key, glb), "the table is right");
   sim_fast(&f, FXD3P_FAST, 1, key, glb, 2, &c);   /* and kept by key again */
   CHECK_EQ_U(f.keeps, 2);
   /* the draw mode, the same */
   sim_reset(&f);
   sim_fast(&f, FXD3P_FAST, 0, keys[4321], glb, 2, &c);
   sim_fast(&f, FXD3P_FAST, 0, keys[4321], glb, 3, &c);
   CHECK_EQ_U(f.sends, 1);
   CHECK_EQ_U(f.sames, 1);
}

/* "nodl" is a measurement: after the first palette nothing is sent while a
 * DOT3 palette is in the table - and the table is then WRONG */
TEST(nodl_sends_only_into_an_empty_table)
{
   static unsigned glb[256], keys[6144];
   static fxd3p_cache_t c;
   sim_t s;
   int i, wrong = 0, nk = normcube_keys(keys);
   memset(&c, 0, sizeof(c));
   sim_reset(&s);
   doom3_palette(glb);
   for (i = 0; i < 100; i++) {
      unsigned key = keys[(i * 61) % nk] | FXD3P_KEY_COHERENT;
      sim_fast(&s, FXD3P_NODL, 1, key, glb, 1, &c);
      if (!card_holds_ideal(&s, 1, key, glb))
         wrong++;
   }
   CHECK_EQ_U(s.sends, 1);
   CHECK(wrong > 50, "the picture is wrong (a stale palette)");
   sim_table_out(&s);   /* the real table went back */
   sim_fast(&s, FXD3P_NODL, 1, keys[5] | FXD3P_KEY_COHERENT, glb, 1, &c);
   CHECK_EQ_U(s.sends, 2);
   CHECK(card_holds_ideal(&s, 1, keys[5] | FXD3P_KEY_COHERENT, glb), "into an empty table: right");
}

/* ---- the per-vertex term (RETROGL_DOT3=vertex) and its scratch ---------- */

#define KIND_NORM  1   /* fxsetup.c FXCM_KIND_NORM */
#define KIND_CONST 2   /* fxsetup.c FXCM_KIND_CONST */

/* 0.1.93's per-vertex loop (fxsetup.c fxd3PaletteForDraw, fork 26d6ee5), the
 * two kinds that have no cube lookup, verbatim but for the declarations */
static void
ref_vertex_loop(const float *t, unsigned count, int stride, unsigned size, int kind,
                float konst, float (*col)[4])
{
   unsigned i;
   for (i = 0; i < count; i++, t += stride) {
      float v[3], a;
      v[0] = t[0];
      v[1] = size > 1 ? t[1] : 0.0f;
      v[2] = size > 2 ? t[2] : 0.0f;
      if (kind == KIND_NORM) {
         float l2 = v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
         a = (v[2] > 0.0f && l2 > 1e-12f) ? v[2] / (float) sqrt((double) l2) : 0.0f;
      }
      else
         a = konst;
      col[i][0] = col[i][1] = col[i][2] = 1.0f;
      col[i][3] = a;
   }
}

static float
rnd_component(void)
{
   switch (rnd() % 8) {
   case 0: return 0.0f;
   case 1: return -0.0f;
   case 2: return (float) ((int) (rnd() % 2001) - 1000) * 1e-7f;   /* near the 1e-12 floor */
   case 3: return (float) ((int) (rnd() % 2001) - 1000) * 1000.0f;  /* long vectors */
   default: return (float) ((int) (rnd() % 20001) - 10000) / 7919.0f;
   }
}

/* fxd3p_vertex_terms gives 0.1.93's alpha for every vertex, bit for bit, and
 * writes nothing else (R, G, B hold 1.0 from fxd3p_col_grow - the scratch test
 * below - where 0.1.93 rewrote them at every vertex; here they hold a
 * sentinel, which must survive) - every size 1..4, strides 0 (a constant
 * vector) to 7, both kinds without a cube lookup */
TEST(the_vertex_terms_are_0_1_93s_bit_for_bit)
{
   static float t[400 * 8], got[400][4], want[400][4];
   unsigned long bad = 0, rgb_touched = 0, cases = 0, nonzero = 0, past = 0;
   int it;
   for (it = 0; it < 4000; it++) {
      unsigned size = 1 + rnd() % 4, count = 1 + rnd() % 400, i;
      int stride = (it % 9 == 0) ? 0 : (int) (size + rnd() % (8 - size));
      int kind = (it % 5 == 0) ? KIND_CONST : KIND_NORM;
      float konst = (float) (rnd() % 256) / 255.0f;
      for (i = 0; i < 400 * 8; i++)
         t[i] = rnd_component();
      for (i = 0; i < 400; i++) {
         got[i][0] = got[i][1] = got[i][2] = 7.0f;   /* a sentinel: never written */
         got[i][3] = -9.0f;
         want[i][0] = want[i][1] = want[i][2] = want[i][3] = -9.0f;
      }
      ref_vertex_loop(t, count, stride, size, kind, konst, want);
      fxd3p_vertex_terms(t, count, stride, (int) size, kind == KIND_NORM, konst, got);
      for (i = 0; i < 400; i++) {
         if (memcmp(&got[i][3], &want[i][3], sizeof(float)) != 0)
            bad++;                                   /* past count both keep -9 */
         if (got[i][0] != 7.0f || got[i][1] != 7.0f || got[i][2] != 7.0f)
            rgb_touched++;
         if (i < count && want[i][0] != 1.0f)
            bad++;                                   /* (the reference wrote white) */
         if (i >= count && got[i][3] != -9.0f)
            past++;
         if (i < count && got[i][3] > 0.0f)
            nonzero++;
      }
      cases++;
   }
   printf("    (%lu draws, %lu non-zero terms compared)\n", cases, nonzero);
   CHECK_EQ_U(bad, 0);
   CHECK_EQ_U(rgb_touched, 0);
   CHECK_EQ_U(past, 0);
   CHECK(nonzero > 100000, "the lit case was exercised");
   /* an empty draw writes nothing - and reads nothing, even as a constant
    * vector (a NULL array here) */
   got[0][3] = 5.0f;
   fxd3p_vertex_terms(t, 0, 3, 3, 1, 0.5f, got);
   fxd3p_vertex_terms(NULL, 0, 0, 3, 1, 0.5f, got);
   CHECK(got[0][3] == 5.0f, "count 0");
}

/* DOOM 3's case, end to end: unit vectors of every direction (the light
 * vectors are normalised per vertex upstream) - the term is max(0, z) */
TEST(the_norm_term_is_the_lights_z_on_doom3s_vectors)
{
   static float t[512 * 3], col[512][4], want[512][4];
   unsigned i;
   unsigned long bad = 0;
   for (i = 0; i < 512; i++) {
      double a = i * 0.7853, b = (i * 37 % 512) / 512.0 * 3.14159;
      t[i * 3 + 0] = (float) (sin(b) * cos(a));
      t[i * 3 + 1] = (float) (sin(b) * sin(a));
      t[i * 3 + 2] = (float) cos(b);
   }
   ref_vertex_loop(t, 512, 3, 3, KIND_NORM, 0.0f, want);
   for (i = 0; i < 512; i++)
      col[i][0] = col[i][1] = col[i][2] = 1.0f;
   fxd3p_vertex_terms(t, 512, 3, 3, 1, 0.0f, col);
   for (i = 0; i < 512; i++) {
      double z = t[i * 3 + 2] > 0 ? t[i * 3 + 2] : 0.0;
      if (memcmp(col[i], want[i], sizeof(col[i])) || fabs(col[i][3] - z) > 1e-5)
         bad++;
   }
   CHECK_EQ_U(bad, 0);
}

/* a constant light vector (stride 0): one term, the one every vertex of an
 * array of copies gets */
TEST(a_constant_light_vector_has_its_term_once)
{
   static float copies[700 * 3], col[700][4], ccol[700][4];
   float cur[4] = { 0.3f, -0.4f, 0.5f, 1.0f };
   unsigned i;
   unsigned long bad = 0;
   for (i = 0; i < 700; i++) {
      memcpy(copies + i * 3, cur, 3 * sizeof(float));
      col[i][0] = col[i][1] = col[i][2] = 1.0f;
      ccol[i][0] = ccol[i][1] = ccol[i][2] = 1.0f;
   }
   fxd3p_vertex_terms(cur, 700, 0, 4, 1, 0.0f, col);
   fxd3p_vertex_terms(copies, 700, 3, 3, 1, 0.0f, ccol);
   for (i = 0; i < 700; i++)
      if (memcmp(col[i], ccol[i], sizeof(col[i])))
         bad++;
   CHECK_EQ_U(bad, 0);
   CHECK(fabs(col[699][3] - 0.5 / sqrt(0.5)) < 1e-6, "z / |v|");
   /* behind the surface: 0 */
   cur[2] = -0.5f;
   fxd3p_vertex_terms(cur, 700, 0, 3, 1, 0.0f, col);
   CHECK(col[0][3] == 0.0f && col[699][3] == 0.0f, "z < 0");
}

/* the allocator the scratch tests hand fxd3p_col_grow: blocks from a static
 * pool, never reused within a sequence (so a freed block stays readable and a
 * dangling pointer stays visible), failing on demand, counting double frees */
static float t_pool[6][3600][4];
static int t_pool_live[6], t_pool_next, alloc_fail, alloc_calls, double_frees;
static void
t_pool_reset(void)
{
   memset(t_pool_live, 0, sizeof(t_pool_live));
   t_pool_next = alloc_fail = alloc_calls = double_frees = 0;
}
static void *
t_alloc(size_t n)
{
   alloc_calls++;
   if (alloc_fail || t_pool_next >= 6 || n > sizeof(t_pool[0]))
      return NULL;
   t_pool_live[t_pool_next] = 1;
   return t_pool[t_pool_next++];
}
static void
t_free(void *p)
{
   int i;
   for (i = 0; i < t_pool_next; i++)
      if ((void *) t_pool[i] == p) {
         if (!t_pool_live[i])
            double_frees++;
         t_pool_live[i] = 0;
         return;
      }
   double_frees++;   /* never allocated here */
}
static int
t_live(const void *p)
{
   int i;
   for (i = 0; p && i < t_pool_next; i++)
      if ((const void *) t_pool[i] == p)
         return t_pool_live[i];
   return 0;
}
/* 0.1.93's grow (fxsetup.c fxd3PaletteForDraw, fork 26d6ee5) with Mesa 6.2's
 * _mesa_realloc (main/imports.c: it frees the old block whatever the
 * allocation's answer) */
static void *
t_mesa_realloc(void *old, size_t oldsize, size_t newsize)
{
   void *n = t_alloc(newsize);
   size_t c = oldsize < newsize ? oldsize : newsize;
   if (n && c)
      memcpy(n, old, c);
   if (old)
      t_free(old);
   return n;
}
static void *
old_grow(void *data, unsigned *size, unsigned count)
{
   if (count > *size) {
      unsigned want = count + 256;
      void *q = t_mesa_realloc(data, *size * 4 * sizeof(float), want * 4 * sizeof(float));
      if (q) {
         data = q;
         *size = want;
      }
   }
   return data;
}

/* [the 0.1.93 audit] the scratch grows into a NEW block before the old one is
 * freed: a failed allocation keeps a live block the next smaller draw can use.
 * 0.1.93's realloc freed the old block on the failure and kept the pointer and
 * the size - the next draw that fit wrote through freed memory and handed it
 * to the vertex emit, and a later grow freed it twice. The audit's sequence: a
 * 1800-vertex draw, a 2900-vertex draw whose allocation fails, a 1500-vertex
 * draw, a 3300-vertex draw. */
TEST(the_scratch_never_keeps_a_freed_block)
{
   void *data = NULL, *first, *odata = NULL;
   unsigned size = 0, osize = 0, i;
   unsigned long not_one = 0;

   t_pool_reset();
   data = fxd3p_col_grow(data, &size, 1800, 256, t_alloc, t_free);
   CHECK(t_live(data) && size == 2056, "the first block: count + 256");
   for (i = 0; i < size * 4; i++)
      if (((const float *) data)[i] != 1.0f)
         not_one++;
   CHECK_EQ_U(not_one, 0);                       /* white RGB (and A) from the start */
   first = data;
   CHECK(fxd3p_col_grow(data, &size, 2056, 256, t_alloc, t_free) == first && alloc_calls == 1,
         "a draw that fits allocates nothing");
   alloc_fail = 1;                               /* the 2900-vertex draw's allocation fails */
   data = fxd3p_col_grow(data, &size, 2900, 256, t_alloc, t_free);
   CHECK(data == first && t_live(data) && size == 2056,
         "the failure keeps the old block, live, and its size");
   CHECK(2900 > size, "so that draw skips its per-vertex term");
   alloc_fail = 0;
   data = fxd3p_col_grow(data, &size, 1500, 256, t_alloc, t_free);
   CHECK(data == first && t_live(data), "the next smaller draw: the same live block");
   data = fxd3p_col_grow(data, &size, 3300, 256, t_alloc, t_free);
   CHECK(data != first && t_live(data) && !t_live(first) && size == 3556,
         "a later grow: a new block, the old one freed");
   CHECK_EQ_I(double_frees, 0);
   not_one = 0;
   for (i = 0; i < size * 4; i++)
      if (((const float *) data)[i] != 1.0f)
         not_one++;
   CHECK_EQ_U(not_one, 0);
   /* a size no 32-bit allocation can hold is refused without asking */
   alloc_calls = 0;
   CHECK(fxd3p_col_grow(data, &size, 0x0FFFFF80u, 256, t_alloc, t_free) == data
         && alloc_calls == 0 && size == 3556, "count + slack past 2^28 entries: refused");
   /* the first use: nothing yet, an empty draw still gets a block */
   {
      void *z = NULL;
      unsigned zs = 0;
      z = fxd3p_col_grow(z, &zs, 0, 256, t_alloc, t_free);
      CHECK(t_live(z) && zs == 256, "count 0 from nothing");
   }

   /* the same sequence through 0.1.93's grow */
   t_pool_reset();
   odata = old_grow(odata, &osize, 1800);
   first = odata;
   alloc_fail = 1;
   odata = old_grow(odata, &osize, 2900);
   CHECK(odata == first && !t_live(odata) && osize == 2056,
         "0.1.93: the pointer and size kept, the block FREED");
   CHECK(1500 <= osize && !t_live(odata),
         "0.1.93: the 1500-vertex draw passes its guard and writes freed memory");
   alloc_fail = 0;
   odata = old_grow(odata, &osize, 3300);
   CHECK_EQ_I(double_frees, 1);                  /* 0.1.93: the later grow frees it again */
   t_pool_reset();
}

MUNIT_MAIN("ICD 0.1.94 DOT3 palette made cheap (fxd3pal.h)", {
   RUN(header_under_test);
   RUN(the_switch_reads_its_words_and_defaults_to_fast);
   RUN(div255_is_exact_over_its_whole_range);
   RUN(the_dot_equals_fxd3_dot8_for_every_reachable_sum);
   RUN(the_ratio_by_reciprocal_equals_the_division_for_every_n_and_z);
   RUN(the_reference_ratio_palette_is_the_formula);
   RUN(the_builders_are_bit_exact_for_doom3_normals_and_every_cube_texel);
   RUN(the_builders_are_bit_exact_for_random_palettes_and_lights);
   RUN(the_flat_palette_reads_neither_light_nor_source);
   RUN(same6666_is_the_cards_view_of_the_table);
   RUN(the_table_is_kept_only_when_it_holds_that_palette);
   RUN(the_cache_decodes_each_table_once_per_generation);
   RUN(a_run_of_draws_leaves_the_card_the_table_each_draw_needs);
   RUN(a_run_of_flat_draws_shares_one_download);
   RUN(an_in_place_palette_change_reaches_the_dot3_palette);
   RUN(the_reference_mode_compares_the_generation_too);
   RUN(a_rebuild_equal_to_the_table_is_not_sent);
   RUN(nodl_sends_only_into_an_empty_table);
   RUN(the_vertex_terms_are_0_1_93s_bit_for_bit);
   RUN(the_norm_term_is_the_lights_z_on_doom3s_vectors);
   RUN(a_constant_light_vector_has_its_term_once);
   RUN(the_scratch_never_keeps_a_freed_block);
})
