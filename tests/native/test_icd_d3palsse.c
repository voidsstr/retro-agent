/* test_icd_d3palsse.c
 *
 * Guards the voodoo-cleanroom ICD 0.1.105 candidate RETROGL_D3PALSSE (fork
 * retro3dfx-gl, branch retro3dfx-0105-d3sse: src/mesa/drivers/glide/fxd3psse.h,
 * called from fxsetup.c fxd3_ensure; the switch read once in
 * fxDoom3ReadSwitches; clean-room lane, 2026-12-21).
 *
 * What it answers: DOOM 3 builds a DOT3 palette for nearly every DOT3 draw -
 * 747,060 in demo1's 2,148 frames on the V5 6000 (.124; vcr-kmd/evidence/
 * perf_1220/d3split) - and fxd3_ensure, where fxd3p_prepare inlines, took
 * 1.46 % of the run there (1,362 of 93,406 samples; perf_1219/lsplit
 * prof_ls3_off.report.txt), about 27 cycles a palette entry in fxd3pal.h's
 * chain of integer multiplies. fxd3psse.h builds four entries per instruction
 * with SSE1 and MMX. It must give the SAME 256 entries as fxd3pal.h's integer
 * builders (0.1.104), bit for bit.
 *
 * What is proven here, against fxd3pal.h's builders as the reference:
 *   - every sum s from -196,000 to 196,000 (all reachable sums lie in
 *     [-195,075, 195,075]) through fxd3s_build, and every s from -1,000 to
 *     66,000 (every d, both clamps) against every z from 32 to 255 through
 *     fxd3s_build_ratio, in all four MXCSR rounding modes and with
 *     flush-to-zero + denormals-are-zero: 0 differences;
 *   - DOOM 3's normal palette against all 6,144 normalisation-cube texels and
 *     a lattice of light bytes, and >= 10^7 random (normal, light) pairs per
 *     builder: memcmp-equal palettes;
 *   - fxd3s_decode equals fxd3p_decode for every byte value;
 *   - fxd3s_prepare answers, builds and decodes as fxd3p_prepare does over
 *     random runs of draws (fast and nodl, plain, vertex and mixed, flat keys,
 *     palette changes with and without a new generation, table swaps, more
 *     source tables than the cache holds);
 *   - the output may sit at any 4-byte offset and nothing around it is
 *     written; every cache slot is 16-byte aligned and inside its slot
 *     wherever the cache sits;
 *   - the switch's words and its default, and the CPU check on this host.
 * It also times both builders (informative only: this host is not the
 * Athlon XP the ICD is tuned for).
 *
 * What the HOST build cannot show: the 32-bit code the ICD runs. x86-64 GCC
 * may carry MMX intrinsics in SSE registers, and the x87/MMX register file is
 * not exercised. tests/python/test_icd_d3palsse_source.py builds the header
 * with the ICD's own mingw flags, runs the same exhaustive sweeps on that code
 * in a 32-bit harness (tests/native/harness/icd_d3palsse_x86*.c) with the x87
 * tag word checked after every call, and builds and runs this file at
 * -O2 -ffast-math as well as run_all's -O0.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries fxd3psse.h - then its fxdoom3.h and fxd3pal.h too -
 * else the pinned byte-identical copies fxdoom3_pin.h, fxd3pal_pin.h and
 * fxd3pal_sse_pin.h, which tests/python/test_icd_d3palsse_source.py keeps
 * equal to the branch.
 *
 * D3PALSSE_FULL=1 runs ten times the random pairs and draws, and the random
 * pairs in every MXCSR mode.
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include <time.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3psse.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3pal.h"
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxd3psse.h"
#    define FXD3S_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxdoom3.h, fxd3pal.h, fxd3psse.h"
#  endif
#endif
#ifndef FXD3PSSE_H
#  include "fxdoom3_pin.h"
#  include "fxd3pal_pin.h"
#  include "fxd3pal_sse_pin.h"
#  define FXD3S_FROM "pinned copies: tests/native/fxdoom3_pin.h, fxd3pal_pin.h, fxd3pal_sse_pin.h"
#endif

/* ---- fixtures ---------------------------------------------------------- */

static unsigned int rng = 0x2545F491u;
static unsigned int
rnd(void)                      /* xorshift32 */
{
   rng ^= rng << 13;
   rng ^= rng >> 17;
   rng ^= rng << 5;
   return rng;
}

static int
full_run(void)
{
   const char *e = getenv("D3PALSSE_FULL");
   return e && e[0] == '1';
}

/* DOOM 3's normal palette (Image_init.cpp SetNormalPalette, as ported in
 * research doom3-v5/r12 section 10) - test_icd_d3palspeed.c's fixture */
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

/* the light texels of DOOM 3's 32 x 32 normalisation cube - the same fixture */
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
            switch (f) {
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

/* MXCSR settings the builders must be exact under: every rounding mode, and
 * flush-to-zero + denormals-are-zero (exceptions masked, as Windows leaves
 * them). A -ffast-math build on Linux starts with FTZ + DAZ already set
 * (crtfastmath.o) - each sweep sets its own. */
static const struct { const char *name; unsigned int csr; } csr_modes[] = {
   { "nearest", 0x1F80u }, { "down", 0x3F80u }, { "up", 0x5F80u },
   { "toward zero", 0x7F80u }, { "nearest + FTZ + DAZ", 0x9FC0u },
   { "toward zero + FTZ + DAZ", 0xFFC0u },
};
#define N_CSR ((int) (sizeof csr_modes / sizeof csr_modes[0]))

static unsigned long
diff_palettes(const unsigned int *a, const unsigned int *b)
{
   unsigned long d = 0;
   int i;
   for (i = 0; i < 256; i++)
      if (a[i] != b[i])
         d++;
   return d;
}

/* both builders' inputs for 256 sums s0 .. s0 + 255 (clipped to hi): the
 * float normals (s, 0, 0) and the integer ones; with the light bytes' red
 * channel 128 (decoded 1) the sum of entry i is that s */
static _Alignas(16) float sw_f[FXD3S_SOA];
static int sw_i[256][4];
static void
fill_sums(int s0, int hi)
{
   int i;
   for (i = 0; i < 256; i++) {
      int s = s0 + i > hi ? hi : s0 + i;
      sw_f[i] = (float) s;
      sw_f[256 + i] = 0.0f;
      sw_f[512 + i] = 0.0f;
      sw_i[i][0] = s;
      sw_i[i][1] = sw_i[i][2] = sw_i[i][3] = 0;
   }
}

/* ---- tests ------------------------------------------------------------- */

TEST(header_under_test)
{
   printf("    (%s)\n", FXD3S_FROM);
   CHECK_EQ_I(FXD3S_SOA, 768);
   CHECK_EQ_I(FXD3P_CACHE, 4);
   CHECK_EQ_U(sizeof(((fxd3s_cache_t *) 0)->raw[0]), (FXD3S_SOA + 4) * sizeof(float));
   CHECK(FXDM_ON == 1 && FXDM_OFF == 0, "the log prints RETROGL_D3PALSSE=%d of cfg == FXDM_ON");
   CHECK(FXD3P_KEEP == 0 && FXD3P_SAME == 1 && FXD3P_SEND == 2, "prepare's answers");
}

TEST(the_switch_reads_its_words_and_defaults_to_on)
{
   static const char *on[] = { NULL, "", "  ", "1", "on", "ON", " yes ", "true", "True" };
   static const char *off[] = { "0", "off", "OFF", " no", "false\t", "False" };
   static const char *other[] = { "2", "sse", "fast", "-1", "o n" };
   int i, k;
   for (i = 0; i < (int) (sizeof on / sizeof on[0]); i++) {
      k = -1;
      CHECK_EQ_I(fxd3s_mode(on[i], &k), FXDM_ON);
      CHECK_EQ_I(k, 1);
   }
   for (i = 0; i < (int) (sizeof off / sizeof off[0]); i++) {
      k = -1;
      CHECK_EQ_I(fxd3s_mode(off[i], &k), FXDM_OFF);
      CHECK_EQ_I(k, 1);
   }
   for (i = 0; i < (int) (sizeof other / sizeof other[0]); i++) {
      k = -1;
      CHECK_EQ_I(fxd3s_mode(other[i], &k), FXDM_ON);   /* any other value = the default */
      CHECK_EQ_I(k, 0);                                /* ... and the log says so */
   }
   CHECK_EQ_I(fxd3s_mode("off", NULL), FXDM_OFF);      /* known may be NULL */
   CHECK_EQ_I(fxd3s_active(FXDM_ON, 1), 1);
   CHECK_EQ_I(fxd3s_active(FXDM_ON, 0), 0);            /* no SSE: fxd3pal.h's builders */
   CHECK_EQ_I(fxd3s_active(FXDM_OFF, 1), 0);           /* 0 / an off word: fxd3pal.h's */
   CHECK_EQ_I(fxd3s_active(FXDM_OFF, 0), 0);
}

TEST(the_cpu_check_finds_sse_and_mmx_on_this_host)
{
#if defined(__x86_64__)
   CHECK_EQ_I(fxd3s_cpu_sse(), 1);    /* both are architectural on x86-64 */
#elif defined(__i386__)
   printf("    (i386 host: CPUID says %d)\n", fxd3s_cpu_sse());
#else
   printf("    (not an x86 host: skipped)\n");
#endif
}

TEST(the_float_decode_is_fxd3p_decode_for_every_byte)
{
   static _Alignas(16) float nf[FXD3S_SOA];
   static unsigned int src[256];
   static int ni[256][4];
   unsigned long bad = 0, notodd = 0;
   int v, c;
   for (v = 0; v < 256; v++)
      src[v] = (rnd() & 0xff000000u) | ((unsigned) v << 16) | ((unsigned) (255 - v) << 8)
             | ((unsigned) (v * 7) & 0xffu);
   fxd3s_decode(src, nf);
   fxd3p_decode(src, ni);
   for (v = 0; v < 256; v++)
      for (c = 0; c < 3; c++) {
         float f = nf[c * 256 + v];
         if (f != (float) ni[v][c])
            bad++;
         if (f < -255.0f || f > 255.0f || ((int) f & 1) == 0)
            notodd++;
      }
   CHECK_EQ_U(bad, 0);
   CHECK_EQ_U(notodd, 0);    /* every decoded value is an odd integer in [-255, 255] */
}

/* fxd3s_build against fxd3p_build for every sum s in [-196000, 196000], in
 * every MXCSR mode */
TEST(the_plain_builder_is_exact_for_every_sum_in_every_rounding_mode)
{
   static unsigned int a[256], b[256];
   const unsigned int csr0 = _mm_getcsr();
   const int lo = -196000, hi = 196000;
   unsigned long bad = 0, sums = 0;
   long first_bad = 0;
   int m, s0, i, kinds[256] = { 0 }, nkinds = 0;
   for (m = 0; m < N_CSR; m++) {
      _mm_setcsr(csr_modes[m].csr);
      for (s0 = lo; s0 <= hi; s0 += 256) {
         fill_sums(s0, hi);
         fxd3p_build((const int (*)[4]) sw_i, 128, 128, 128, a);
         fxd3s_build(sw_f, 128, 128, 128, b);
         for (i = 0; i < 256; i++) {
            if (a[i] != b[i] && bad++ == 0) {
               first_bad = s0 + i;
               printf("    first difference: s = %ld (%s): %08x, want %08x\n",
                      first_bad, csr_modes[m].name, b[i], a[i]);
            }
            if (m == 0 && !kinds[a[i] & 255]++)
               nkinds++;
         }
         sums += s0 + 255 > hi ? (unsigned long) (hi - s0 + 1) : 256u;
      }
   }
   _mm_setcsr(csr0);
   printf("    (%lu sums over %d MXCSR settings, %lu entries differ)\n", sums, N_CSR, bad);
   CHECK_EQ_U(bad, 0);
   CHECK_EQ_I(nkinds, 256);   /* the sweep reaches every d, 0 to 255 */
   CHECK_EQ_U(sums, (unsigned long) (hi - lo + 1) * N_CSR);
}

/* lights (red byte 128 = decoded 1) whose flat term fxd3p_flat_z takes each
 * z from 32 to 255: [z] = green << 8 | blue, -1 = not found */
static int z_light[256];
static int
find_z_lights(void)
{
   int g, b, z, found = 0;
   for (z = 0; z < 256; z++)
      z_light[z] = -1;
   for (b = 0; b < 256; b++)
      for (g = 0; g < 256; g++) {
         z = (int) fxd3p_flat_z(1, 2 * g - 255, 2 * b - 255);
         if (z < 32 || z > 255)
            return -1;          /* fxd3p_flat_z must stay in [32, 255] */
         if (z_light[z] < 0) {
            z_light[z] = (g << 8) | b;
            found++;
         }
      }
   return found;
}

/* fxd3s_build_ratio against fxd3p_build_ratio for every s in [-1000, 66000]
 * - every d, both clamps - and every z from 32 to 255, in every MXCSR mode */
TEST(the_ratio_builder_is_exact_for_every_sum_and_every_z_in_every_rounding_mode)
{
   static unsigned int a[256], b[256];
   const unsigned int csr0 = _mm_getcsr();
   const int lo = -1000, hi = 66000;
   unsigned long bad = 0, cells = 0, sat = 0;
   int m, z, s0, i, found = find_z_lights();
   printf("    (lights found for %d of the 224 values of z)\n", found);
   CHECK_EQ_I(found, 224);
   for (m = 0; m < N_CSR; m++) {
      _mm_setcsr(csr_modes[m].csr);
      for (z = 32; z < 256; z++) {
         unsigned int lg, lb;
         if (z_light[z] < 0)
            continue;
         lg = (unsigned) z_light[z] >> 8;
         lb = (unsigned) z_light[z] & 255u;
         for (s0 = lo; s0 <= hi; s0 += 256) {
            fill_sums(s0, hi);
            fxd3p_build_ratio((const int (*)[4]) sw_i, 128, lg, lb, 1, a);
            fxd3s_build_ratio(sw_f, 128, lg, lb, b);
            for (i = 0; i < 256; i++) {
               if (a[i] != b[i] && bad++ == 0)
                  printf("    first difference: s = %d, z = %d (%s): %08x, want %08x\n",
                         s0 + i, z, csr_modes[m].name, b[i], a[i]);
               if (m == 0 && a[i] == 0xffffffffu)
                  sat++;
            }
            cells += s0 + 255 > hi ? (unsigned long) (hi - s0 + 1) : 256u;
         }
      }
   }
   _mm_setcsr(csr0);
   printf("    (%lu (s, z) pairs over %d MXCSR settings, %lu entries differ; %lu saturate at 255)\n",
          cells, N_CSR, bad, sat);
   CHECK_EQ_U(bad, 0);
   CHECK(sat > 0, "the sweep reaches the min(255, ...) saturation");
   CHECK_EQ_U(cells, (unsigned long) (hi - lo + 1) * 224u * N_CSR);
}

/* DOOM 3's palette against every normalisation-cube texel and a lattice of
 * light bytes, both builders */
TEST(the_builders_match_for_doom3_normals_every_cube_texel_and_a_light_lattice)
{
   static unsigned int src[256], a[256], b[256], keys[6144 + 4096];
   static int ni[256][4];
   static _Alignas(16) float nf[FXD3S_SOA];
   unsigned long bad = 0, cases = 0, varied = 0;
   int nk = normcube_keys(keys), k;
   unsigned int lr, lg, lb;
   CHECK_EQ_I(nk, 6144);
   for (lr = 0; lr < 256; lr += 17)
      for (lg = 0; lg < 256; lg += 17)
         for (lb = 0; lb < 256; lb += 17)
            keys[nk++] = (lr << 16) | (lg << 8) | lb;
   doom3_palette(src);
   fxd3p_decode(src, ni);
   fxd3s_decode(src, nf);
   for (k = 0; k < nk; k++) {
      lr = keys[k] >> 16;
      lg = (keys[k] >> 8) & 255u;
      lb = keys[k] & 255u;
      fxd3p_build((const int (*)[4]) ni, lr, lg, lb, a);
      fxd3s_build(nf, lr, lg, lb, b);
      bad += diff_palettes(a, b);
      if (memcmp(a, a + 1, 255 * sizeof a[0]))
         varied++;
      fxd3p_build_ratio((const int (*)[4]) ni, lr, lg, lb, 1, a);
      fxd3s_build_ratio(nf, lr, lg, lb, b);
      bad += diff_palettes(a, b);
      if (memcmp(a, a + 1, 255 * sizeof a[0]))
         varied++;
      cases += 2;
   }
   printf("    (%lu palettes, %lu of them not constant, %lu entries differ)\n", cases, varied, bad);
   CHECK_EQ_U(bad, 0);
   CHECK(varied > cases / 2, "most of the palettes compared are not constant");
}

/* >= 10^7 random (normal, light) pairs per builder: random source tables
 * and random lights (in every MXCSR mode with D3PALSSE_FULL=1) */
TEST(the_builders_match_for_ten_million_random_pairs)
{
   static unsigned int src[256], a[256], b[256];
   static int ni[256][4];
   static _Alignas(16) float nf[FXD3S_SOA];
   const unsigned int csr0 = _mm_getcsr();
   const int npal = full_run() ? 400000 : 40000;
   unsigned long bad = 0, pairs = 0;
   int p, i, nmodes = full_run() ? N_CSR : 1, m;
   for (m = 0; m < nmodes; m++) {
      _mm_setcsr(csr_modes[m].csr);
      for (p = 0; p < npal; p++) {
         unsigned int key = rnd();
         unsigned int lr = (key >> 16) & 255u, lg = (key >> 8) & 255u, lb = key & 255u;
         for (i = 0; i < 256; i++)
            src[i] = rnd();
         fxd3p_decode(src, ni);
         fxd3s_decode(src, nf);
         fxd3p_build((const int (*)[4]) ni, lr, lg, lb, a);
         fxd3s_build(nf, lr, lg, lb, b);
         bad += diff_palettes(a, b);
         fxd3p_build_ratio((const int (*)[4]) ni, lr, lg, lb, 1, a);
         fxd3s_build_ratio(nf, lr, lg, lb, b);
         bad += diff_palettes(a, b);
         pairs += 256;
      }
   }
   _mm_setcsr(csr0);
   printf("    (%lu random (normal, light) pairs per builder over %d MXCSR setting(s), "
          "%lu entries differ)\n", pairs, nmodes, bad);
   CHECK_EQ_U(bad, 0);
   CHECK(pairs >= 10000000ul, "at least 10^7 pairs per builder");
}

/* the output may sit at any 4-byte offset; nothing around it is written */
TEST(the_output_may_sit_at_any_4_byte_offset_and_nothing_else_is_written)
{
   static _Alignas(16) unsigned int buf[256 + 16];
   static unsigned int src[256], a[256];
   static int ni[256][4];
   static _Alignas(16) float nf[FXD3S_SOA];
   unsigned long bad = 0, guard = 0;
   int off, i, ratio;
   doom3_palette(src);
   fxd3p_decode(src, ni);
   fxd3s_decode(src, nf);
   for (ratio = 0; ratio < 2; ratio++)
      for (off = 0; off < 8; off++) {
         unsigned int *dst = buf + 4 + off;
         for (i = 0; i < 256 + 16; i++)
            buf[i] = 0xDEADBEEFu;
         if (ratio) {
            fxd3p_build_ratio((const int (*)[4]) ni, 200, 90, 230, 1, a);
            fxd3s_build_ratio(nf, 200, 90, 230, dst);
         } else {
            fxd3p_build((const int (*)[4]) ni, 200, 90, 230, a);
            fxd3s_build(nf, 200, 90, 230, dst);
         }
         bad += diff_palettes(a, dst);
         for (i = 0; i < 256 + 16; i++)
            if ((buf + i < dst || buf + i >= dst + 256) && buf[i] != 0xDEADBEEFu)
               guard++;
      }
   CHECK_EQ_U(bad, 0);
   CHECK_EQ_U(guard, 0);
}

/* every slot fxd3s_slot gives is 16-byte aligned and lies inside its slot,
 * wherever the cache itself sits (every offset its type allows in 16 bytes),
 * and a palette built from it is the reference's */
TEST(every_cache_slot_is_16_byte_aligned_and_inside_its_slot_wherever_the_cache_sits)
{
   static _Alignas(16) unsigned char raw[sizeof(fxd3s_cache_t) + 64];
   static unsigned int pool[5][256], a[256], b[256];
   static int ni[256][4];
   const size_t al = _Alignof(fxd3s_cache_t);
   unsigned long bad = 0, misaligned = 0, outside = 0, offsets = 0;
   size_t off;
   int i, k, decoded;
   for (k = 0; k < 5; k++)
      for (i = 0; i < 256; i++)
         pool[k][i] = rnd();
   for (off = 0; off < 16; off += al) {
      fxd3s_cache_t *c = (fxd3s_cache_t *) (raw + off);
      memset(c, 0, sizeof *c);
      offsets++;
      for (i = 0; i < FXD3P_CACHE; i++) {
         float *p = fxd3s_slot(c, i);
         if (((uintptr_t) p & 15u) != 0)
            misaligned++;
         if (p < c->raw[i] || p + FXD3S_SOA > c->raw[i] + FXD3S_SOA + 4)
            outside++;
      }
      for (k = 0; k < 10; k++) {          /* 5 tables through 4 slots: every slot used */
         const float *n = fxd3s_normals(c, pool[k % 5], 1, &decoded);
         fxd3p_decode(pool[k % 5], ni);
         fxd3p_build((const int (*)[4]) ni, 77, 180, 240, a);
         fxd3s_build(n, 77, 180, 240, b);
         bad += diff_palettes(a, b);
      }
   }
   printf("    (%lu cache placement(s), the type's alignment %u)\n", offsets, (unsigned) al);
   CHECK_EQ_U(misaligned, 0);
   CHECK_EQ_U(outside, 0);
   CHECK_EQ_U(bad, 0);
}

/* the float cache decodes, hits and replaces exactly as fxd3p_cache_t does */
TEST(the_cache_decodes_and_replaces_as_fxd3p_cache_does)
{
   static unsigned int pool[6][256];
   static fxd3p_cache_t cp;
   static fxd3s_cache_t cs;
   unsigned long gen = 1, decodes = 0, mism = 0;
   int k, i;
   memset(&cp, 0, sizeof cp);
   memset(&cs, 0, sizeof cs);
   for (k = 0; k < 6; k++)
      for (i = 0; i < 256; i++)
         pool[k][i] = rnd();
   for (k = 0; k < 20000; k++) {
      int dp, ds, sp, ss;
      const unsigned int *src = pool[rnd() % 6];
      const int (*np)[4];
      const float *nsf;
      if (rnd() % 23 == 0)
         gen++;
      np = fxd3p_normals(&cp, src, gen, &dp);
      nsf = fxd3s_normals(&cs, src, gen, &ds);
      sp = (int) (np - (const int (*)[4]) cp.n[0]) / 256;
      for (ss = 0; ss < FXD3P_CACHE && fxd3s_slot(&cs, ss) != nsf; ss++)
         ;
      if (dp != ds || sp != ss || cp.next != cs.next)
         mism++;
      decodes += (unsigned long) dp;
   }
   printf("    (20000 lookups, %lu decodes)\n", decodes);
   CHECK_EQ_U(mism, 0);
   CHECK(decodes > 1000 && decodes < 19000, "both hits and misses were exercised");
}

/* the table as fxsetup.c fxd3_ensure keeps it */
typedef struct {
   int inhw;
   unsigned int key;
   const void *src;
   unsigned long gen;
   unsigned int hw[256];
} tbl_t;

static void
tbl_after(tbl_t *t, int r, unsigned int key, int vertex, const void *src, unsigned long gen,
          const unsigned int out[256])
{
   if (r == FXD3P_KEEP)
      return;
   if (r == FXD3P_SEND) {
      memcpy(t->hw, out, sizeof t->hw);
      t->inhw = 1;
   }
   t->key = fxd3p_canon(key, vertex) | FXD3P_KEY_VALID;
   t->src = src;
   t->gen = gen;
}

/* fxd3s_prepare and fxd3p_prepare side by side over one run of draws: the
 * same answers, entries and decodes. vmode 0 = plain, 1 = vertex, 2 = mixed */
static void
mirror_run(int mode, int vmode, int steps, unsigned long cnt[6], unsigned long *mism)
{
   static unsigned int pool[6][256], lights[8], outp[256], outs[256];
   static fxd3p_cache_t cp;
   static fxd3s_cache_t cs;
   static tbl_t tp, ts;
   unsigned long gen = 1;
   int k, i;
   memset(&cp, 0, sizeof cp);
   memset(&cs, 0, sizeof cs);
   memset(&tp, 0, sizeof tp);
   memset(&ts, 0, sizeof ts);
   doom3_palette(pool[0]);
   for (k = 1; k < 6; k++)
      for (i = 0; i < 256; i++)
         pool[k][i] = rnd();
   for (k = 0; k < 8; k++)
      lights[k] = rnd() & 0xffffffu;
   for (k = 0; k < steps; k++) {
      unsigned int r = rnd(), key;
      const unsigned int *src;
      int vertex, dp, ds, rp, rs;
      if (r % 53 == 0)
         gen++;                                   /* a palette changed: fxd3p_gen */
      if (r % 97 == 1)
         pool[1 + rnd() % 5][rnd() & 255] = rnd();   /* changed in place, same generation */
      if (r % 89 == 2) {
         pool[1 + rnd() % 5][rnd() & 255] = rnd();   /* changed in place, a new generation */
         gen++;
      }
      if (r % 41 == 3)
         tp.inhw = ts.inhw = 0;                   /* another palette went to the table */
      src = (rnd() % 10) < 6 ? pool[0] : pool[1 + rnd() % 5];
      key = lights[rnd() % 8] | ((rnd() % 5) ? FXD3P_KEY_COHERENT : 0u);
      vertex = vmode == 2 ? (int) (rnd() & 1u) : vmode;
      memset(outp, 0x5a, sizeof outp);
      memset(outs, 0xa5, sizeof outs);
      rp = fxd3p_prepare(mode, vertex, key, src, gen, tp.inhw, tp.key, tp.src, tp.gen, tp.hw,
                         &cp, outp, &dp);
      rs = fxd3s_prepare(mode, vertex, key, src, gen, ts.inhw, ts.key, ts.src, ts.gen, ts.hw,
                         &cs, outs, &ds);
      if (rp != rs || dp != ds || (rp != FXD3P_KEEP && memcmp(outp, outs, sizeof outp)))
         (*mism)++;
      cnt[rp]++;
      cnt[3] += (unsigned long) dp;
      if (rp != FXD3P_KEEP && fxd3p_flat(key, vertex))
         cnt[4]++;
      cnt[5]++;
      tbl_after(&tp, rp, key, vertex, src, gen, outp);
      tbl_after(&ts, rs, key, vertex, src, gen, outs);
   }
}

TEST(prepare_answers_builds_and_decodes_as_fxd3p_prepare_does)
{
   static const int modes[2] = { FXD3P_FAST, FXD3P_NODL };
   const int steps = full_run() ? 400000 : 40000;
   unsigned long total_mism = 0;
   int mi, vm;
   for (mi = 0; mi < 2; mi++)
      for (vm = 0; vm < 3; vm++) {
         unsigned long cnt[6] = { 0 }, mism = 0;
         mirror_run(modes[mi], vm, steps, cnt, &mism);
         printf("    (%s %s: %lu draws: %lu keep, %lu same, %lu send, %lu decodes, %lu flat built; "
                "%lu differ)\n", fxd3p_mode_name(modes[mi]),
                vm == 0 ? "plain" : vm == 1 ? "vertex" : "mixed", cnt[5], cnt[0], cnt[1],
                cnt[2], cnt[3], cnt[4], mism);
         CHECK(cnt[0] && cnt[1] && cnt[2] && cnt[3], "every answer and a decode occurred");
         if (vm)
            CHECK(cnt[4] > 0, "flat palettes were built");
         total_mism += mism;
      }
   CHECK_EQ_U(total_mism, 0);
}

static double
secs(clock_t a, clock_t b)
{
   return (double) (b - a) / CLOCKS_PER_SEC;
}

/* informative: both builders' time per palette on this host */
TEST(timing_of_both_builders)
{
   static unsigned int src[256], a[256], keys[6144];
   static int ni[256][4];
   static _Alignas(16) float nf[FXD3S_SOA];
   const int reps = full_run() ? 400000 : 60000;
   volatile unsigned int sink = 0;
   unsigned int sum_ref = 0, sum_sse = 0;
   clock_t t0, t1, t2, t3, t4;
   int k;
   normcube_keys(keys);
   doom3_palette(src);
   fxd3p_decode(src, ni);
   fxd3s_decode(src, nf);
   t0 = clock();
   for (k = 0; k < reps; k++) {
      unsigned int key = keys[k % 6144];
      fxd3p_build((const int (*)[4]) ni, key >> 16, (key >> 8) & 255u, key & 255u, a);
      sum_ref += a[k & 255];
   }
   t1 = clock();
   for (k = 0; k < reps; k++) {
      unsigned int key = keys[k % 6144];
      fxd3s_build(nf, key >> 16, (key >> 8) & 255u, key & 255u, a);
      sum_sse += a[k & 255];
   }
   t2 = clock();
   for (k = 0; k < reps; k++) {
      unsigned int key = keys[k % 6144];
      fxd3p_build_ratio((const int (*)[4]) ni, key >> 16, (key >> 8) & 255u, key & 255u, 1, a);
      sum_ref += a[k & 255];
   }
   t3 = clock();
   for (k = 0; k < reps; k++) {
      unsigned int key = keys[k % 6144];
      fxd3s_build_ratio(nf, key >> 16, (key >> 8) & 255u, key & 255u, a);
      sum_sse += a[k & 255];
   }
   t4 = clock();
   sink = sum_ref ^ sum_sse;
   (void) sink;
#ifdef __OPTIMIZE__
   printf("    (optimised build; ");
#else
   printf("    (-O0 build, times mean little; ");
#endif
   printf("%d palettes each: plain %.1f -> %.1f ns/palette, ratio %.1f -> %.1f ns/palette)\n",
          reps, secs(t0, t1) * 1e9 / reps, secs(t1, t2) * 1e9 / reps,
          secs(t2, t3) * 1e9 / reps, secs(t3, t4) * 1e9 / reps);
   CHECK_EQ_U(sum_ref, sum_sse);   /* the same entries along the way */
}

MUNIT_MAIN("ICD 0.1.105 candidate: DOT3 palettes with SSE (fxd3psse.h)", {
   RUN(header_under_test);
   RUN(the_switch_reads_its_words_and_defaults_to_on);
   RUN(the_cpu_check_finds_sse_and_mmx_on_this_host);
   RUN(the_float_decode_is_fxd3p_decode_for_every_byte);
   RUN(the_plain_builder_is_exact_for_every_sum_in_every_rounding_mode);
   RUN(the_ratio_builder_is_exact_for_every_sum_and_every_z_in_every_rounding_mode);
   RUN(the_builders_match_for_doom3_normals_every_cube_texel_and_a_light_lattice);
   RUN(the_builders_match_for_ten_million_random_pairs);
   RUN(the_output_may_sit_at_any_4_byte_offset_and_nothing_else_is_written);
   RUN(every_cache_slot_is_16_byte_aligned_and_inside_its_slot_wherever_the_cache_sits);
   RUN(the_cache_decodes_and_replaces_as_fxd3p_cache_does);
   RUN(prepare_answers_builds_and_decodes_as_fxd3p_prepare_does);
   RUN(timing_of_both_builders);
})
