/* fxd3psse.h - [retro3dfx 0.1.105 candidate] RETROGL_D3PALSSE: the entries of
 * RETROGL_DOT3PAL=fast's DOT3 palettes (fxd3pal.h) built four at a time with
 * SSE1 and MMX - the same 256 entries, bit for bit. C with the compiler's
 * intrinsics (<xmmintrin.h>, <cpuid.h>): no GL headers, no Glide, no Win32 -
 * the host tests (retro-agent tests/native/test_icd_d3palsse.c) compile this
 * file as it is. Needs fxd3pal.h (which needs fxdoom3.h) first.
 *
 * Why. fxd3pal.h made a DOT3 palette three integer multiplies an entry, and
 * one more (32x32 -> 64) for the vertex mode's ratio - but DOOM 3 still builds
 * a palette for nearly every DOT3 draw: 747,060 in demo1's 2,148 frames, 348 a
 * frame (V5 6000 on .124, retro-agent vcr-kmd/evidence/perf_1220/d3split,
 * icdlog_d3split.log "d3pal totals"). Each entry is a chain of dependent
 * multiplies, about 27 cycles on the Athlon XP: fxd3_ensure (where
 * fxd3p_prepare inlines) took 1,362 of 93,406 samples, 1.46 % of the run,
 * about 1.2 ms of an 84 ms frame (vcr-kmd/evidence/perf_1219/lsplit,
 * prof_ls3_off.report.txt, 640x480x32). Here four entries share every
 * instruction.
 *
 *   RETROGL_D3PALSSE   how the "fast" (and "nodl") palette's entries are made:
 *     unset / "1" / "on" / "yes" / "true" = the default: with SSE (this file)
 *       where CPUID reports SSE and MMX, else as "0";
 *     "0" / "off" / "no" / "false" = fxd3pal.h's integer builders (0.1.104), for
 *       an A/B in one boot;
 *     any other value means the default and C:\retrogl.log says so (fxdoom3.h
 *     fxdm_onoff). Read once with the other switches (fxsetup.c
 *     fxDoom3ReadSwitches). RETROGL_DOT3PAL=0 keeps 0.1.93's builders whatever
 *     this says (fxsetup.c fxd3_ensure).
 *   The rest of RETROGL_DOT3PAL=fast is shared: the key, the keep test, the
 *   flat palette (written by fxd3pal.h), the 6666 comparison and the cache's
 *   keys, slots and round robin (fxd3s_prepare below mirrors fxd3p_prepare
 *   line for line; the native test runs both side by side).
 *
 * How. A source palette's normals are decoded once into floats, x[256] y[256]
 * z[256] (fxd3s_cache_t: the same keys as fxd3p_cache_t). Per four entries:
 *   s = nx lx + ny ly + nz lz, clamped to [0, 65025] (maxps, minps);
 *   d = trunc((s + 127.5) / 255)                     = fxd3p_div255(s + 127);
 *   ratio palette: v = trunc((255 d + z + 0.5) / 2z) = fxd3p_ratio(d, z, m),
 *     d made a float again (cvtpi2ps) and v > 255 left to packuswb;
 *   cvttps2pi, packssdw, packuswb and two unpacks give d (or v) in A, R, G and
 *   B, stored as two quadwords (movq: pal.data is only 4-byte aligned).
 *
 * Exact - under any rounding, flush-to-zero or denormals-are-zero setting of
 * MXCSR, and whatever order -ffast-math gives the float arithmetic:
 *   - every n and l is an odd integer in [-255, 255], so each product and each
 *     partial sum of s is an integer below 2^24 in magnitude: exact in a float
 *     in any association (the K7 and the P6 have no fused multiply-add);
 *   - for an integer x, (x + 1/2) / 255 = q + (r + 1/2) / 255 (x = 255 q + r,
 *     0 <= r <= 254): its fraction is at least 1/510 away from both integers,
 *     while the float error stays below 255.5 x 3 x 2^-23 = 9.2e-5 (the
 *     rounded 1/255, the product and, should -ffast-math distribute it, one
 *     more rounding; each at most 2^-23 relative in any rounding mode) - 5 %
 *     of 1/510. trunc gives q;
 *   - likewise (N + 1/2) / 2z with N = 255 d + z <= 65280 (255 d + z + 1/2 is
 *     exact) sits at least 1/4z from both integers while the error stays below
 *     65280.5 / 2z x 4 x 2^-23 (the reciprocal 1 / 2z and at most three more
 *     roundings in any order -ffast-math gives it): 7 % of 1/4z for every z
 *     (32 <= z <= 255);
 *   - no denormal is made or read: every value is 0, an integer, or at least
 *     1 / 510.
 *   The native test proves it rather than trusting the argument: every s from
 *   -196,000 to 196,000 through the plain builder and every s from -1,000 to
 *   66,000 against every z through the ratio builder, in all four rounding
 *   modes, with flush-to-zero, at -O0 and at the ICD's -O2 -ffast-math; DOOM
 *   3's palette against all 6,144 normalisation-cube texels; 10^7 random
 *   (normal, light) pairs; and fxd3s_prepare against fxd3p_prepare over a
 *   random sequence of draws (every answer, every entry, every decode). The
 *   source test also runs the builders as mingw compiles them for the ICD
 *   (the same flags, in a 32-bit harness) over the same exhaustive ranges.
 *
 * Built code (mingw gcc 13, the ICD's -O2 -ffast-math -march=pentium3
 * -mtune=pentium4 -mfpmath=sse):
 *   - the two builders are FXD3S_OPAQUE (noipa): one copy each in the DLL,
 *     under its own symbol, with the stack calling convention - and never
 *     inlined into a caller, because MMX and x87 share one register file,
 *     which the compiler does not model. Each holds no x87 instruction (no
 *     double, no unsigned-to-float conversion) and ends with emms
 *     (_mm_empty): the x87 is empty again when it returns. The ICD returns
 *     floats in st(0);
 *   - SSE1 and MMX only (the Athlon XP has no SSE2), no rcpps / rsqrtps: the
 *     one reciprocal, 1 / 2z per palette, is a divss;
 *   - aligned loads only from a cache slot (fxd3s_slot rounds each slot's
 *     start up to 16 bytes, so no attribute or allocator is trusted for it);
 *     the output is written with unaligned quadword stores; mingw realigns its
 *     own frame (-mstackrealign is its default) if it ever spills a vector.
 * The CPU check is CPUID's (leaf 1, EDX bits 23 and 25), made here at the
 * switch read: Mesa's _mesa_x86_cpu_features is set when the first context's
 * transform asm is initialised, which need not come first. (The ICD's float
 * code is SSE already - -mfpmath=sse - so a CPU without SSE cannot run it at
 * all; the check keeps this file honest on its own.)
 */
#ifndef FXD3PSSE_H
#define FXD3PSSE_H

#ifndef FXD3PAL_H
#include "fxd3pal.h"      /* fxd3p_*, FXD3P_*, and through it fxdoom3.h's fxdm_onoff */
#endif
#include <xmmintrin.h>    /* SSE1 (and through it MMX, mmintrin.h) */
#include <cpuid.h>

#if defined(__GNUC__) && __GNUC__ >= 8
#define FXD3S_OPAQUE __attribute__((__noipa__, __unused__))
#else
#define FXD3S_OPAQUE __attribute__((__noinline__, __unused__))
#endif

/* 1 when the CPU has SSE and MMX (CPUID leaf 1, EDX bits 25 and 23; on a
 * 32-bit CPU without CPUID, __get_cpuid answers 0) */
static __inline int
fxd3s_cpu_sse(void)
{
   unsigned int a, b, c, d;

   if (!__get_cpuid(1, &a, &b, &c, &d))
      return 0;
   return (d & bit_SSE) && (d & bit_MMX);
}

/* RETROGL_D3PALSSE as written (NULL = unset) -> FXDM_ON (unset, an on word,
 * or any value that is no word: *known = 0, may be NULL) or FXDM_OFF (an off
 * word) - fxdoom3.h fxdm_onoff */
static __inline int
fxd3s_mode(const char *e, int *known)
{
   return fxdm_onoff(e, known);
}

/* whether the palettes are built with this file: the switch on and CPUID
 * reporting SSE and MMX */
static __inline int
fxd3s_active(int mode, int cpu_sse)
{
   return mode == FXDM_ON && cpu_sse;
}

/* a source palette's normals as floats, 2c - 255 per channel (fxd3p_decode's
 * values): n[i] = x, n[256 + i] = y, n[512 + i] = z */
#define FXD3S_SOA (3 * 256)
static __inline void
fxd3s_decode(const unsigned int src[256], float *n)
{
   int i;
   for (i = 0; i < 256; i++) {
      unsigned int c = src[i];
      n[i] = (float) (2 * (int) ((c >> 16) & 0xff) - 255);
      n[256 + i] = (float) (2 * (int) ((c >> 8) & 0xff) - 255);
      n[512 + i] = (float) (2 * (int) (c & 0xff) - 255);
   }
}

/* Four entries' d (plain) as 32-bit integers: lo = entries 0-1, hi = 2-3.
 * s is clamped before the + 127.5, so -ffast-math cannot move the addition
 * into the sum. */
#define FXD3S_DOT(i, lo, hi) do {                                              \
      __m128 s_ = _mm_add_ps(_mm_add_ps(_mm_mul_ps(_mm_load_ps(nx + (i)), lx),  \
                                        _mm_mul_ps(_mm_load_ps(ny + (i)), ly)), \
                             _mm_mul_ps(_mm_load_ps(nz + (i)), lz));            \
      s_ = _mm_min_ps(_mm_max_ps(s_, zero), top);                              \
      s_ = _mm_mul_ps(_mm_add_ps(s_, half), inv255);                           \
      (lo) = _mm_cvttps_pi32(s_);                                              \
      (hi) = _mm_cvttps_pi32(_mm_movehl_ps(s_, s_));                           \
   } while (0)

/* Four values (each 0..32767; packuswb takes anything above 255 to 255) into
 * four palette entries v x 0x01010101 at dst[i] */
#define FXD3S_STORE(i, lo, hi) do {                                            \
      __m64 b_ = _mm_packs_pu16(_mm_packs_pi32((lo), (hi)), _mm_setzero_si64()); \
      b_ = _mm_unpacklo_pi8(b_, b_);                                           \
      *(__m64_u *) (dst + (i)) = _mm_unpacklo_pi16(b_, b_);                    \
      *(__m64_u *) (dst + (i) + 2) = _mm_unpackhi_pi16(b_, b_);                \
   } while (0)

/* fxd3p_build with the normals of a cache slot (n: 16-byte aligned, from
 * fxd3s_slot): d in A, R, G and B */
static void FXD3S_OPAQUE
fxd3s_build(const float *n, unsigned int lr, unsigned int lg, unsigned int lb,
            unsigned int dst[256])
{
   const float *nx = n, *ny = n + 256, *nz = n + 512;
   const __m128 lx = _mm_set1_ps((float) (2 * (int) lr - 255));
   const __m128 ly = _mm_set1_ps((float) (2 * (int) lg - 255));
   const __m128 lz = _mm_set1_ps((float) (2 * (int) lb - 255));
   const __m128 zero = _mm_setzero_ps(), top = _mm_set1_ps(65025.0f);
   const __m128 half = _mm_set1_ps(127.5f), inv255 = _mm_set1_ps(1.0f / 255.0f);
   int i;

   for (i = 0; i < 256; i += 4) {
      __m64 lo, hi;
      FXD3S_DOT(i, lo, hi);
      FXD3S_STORE(i, lo, hi);
   }
   _mm_empty();
}

/* fxd3p_build_ratio(n, ..., coherent = 1, dst) with the normals of a cache
 * slot (n: 16-byte aligned, from fxd3s_slot): min(255, (255 d + z) / 2z) in
 * A, R, G and B, z = fxd3p_flat_z (32 <= z <= 255). The flat palette is
 * fxd3pal.h's (fxd3s_prepare). */
static void FXD3S_OPAQUE
fxd3s_build_ratio(const float *n, unsigned int lr, unsigned int lg, unsigned int lb,
                  unsigned int dst[256])
{
   const float *nx = n, *ny = n + 256, *nz = n + 512;
   const int ix = 2 * (int) lr - 255, iy = 2 * (int) lg - 255, iz = 2 * (int) lb - 255;
   const int z = (int) fxd3p_flat_z(ix, iy, iz);
   const __m128 lx = _mm_set1_ps((float) ix), ly = _mm_set1_ps((float) iy);
   const __m128 lz = _mm_set1_ps((float) iz);
   const __m128 zero = _mm_setzero_ps(), top = _mm_set1_ps(65025.0f);
   const __m128 half = _mm_set1_ps(127.5f), inv255 = _mm_set1_ps(1.0f / 255.0f);
   const __m128 k255 = _mm_set1_ps(255.0f), zh = _mm_set1_ps((float) z + 0.5f);
   const __m128 inv2z = _mm_set1_ps(1.0f / (float) (2 * z));
   int i;

   for (i = 0; i < 256; i += 4) {
      __m64 lo, hi;
      __m128 v;
      FXD3S_DOT(i, lo, hi);
      v = _mm_mul_ps(_mm_add_ps(_mm_mul_ps(_mm_cvtpi32x2_ps(lo, hi), k255), zh), inv2z);
      lo = _mm_cvttps_pi32(v);
      hi = _mm_cvttps_pi32(_mm_movehl_ps(v, v));
      FXD3S_STORE(i, lo, hi);
   }
   _mm_empty();
}

#undef FXD3S_DOT
#undef FXD3S_STORE

/* The decoded-normal cache: fxd3p_cache_t's keys, slots and round robin, the
 * normals as floats. Each slot keeps 4 spare floats so that its normals can
 * start at its first 16-byte boundary (fxd3s_slot), whatever the alignment the
 * cache itself was given. */
typedef struct {
   const void *src[FXD3P_CACHE];
   unsigned long gen[FXD3P_CACHE];
   float raw[FXD3P_CACHE][FXD3S_SOA + 4];
   int next;
} fxd3s_cache_t;

/* slot i's normals: 16-byte aligned, FXD3S_SOA floats inside raw[i] */
static __inline float *
fxd3s_slot(fxd3s_cache_t *c, int i)
{
   return (float *) (((__UINTPTR_TYPE__) c->raw[i] + 15u) & ~(__UINTPTR_TYPE__) 15u);
}

/* fxd3p_normals for fxd3s_cache_t: the slot holding source table src at
 * generation gen; *decoded = 1 when it was not cached (decoded now into the
 * next slot) */
static __inline const float *
fxd3s_normals(fxd3s_cache_t *c, const unsigned int *src, unsigned long gen, int *decoded)
{
   int i;
   for (i = 0; i < FXD3P_CACHE; i++)
      if (c->src[i] == (const void *) src && c->gen[i] == gen) {
         *decoded = 0;
         return fxd3s_slot(c, i);
      }
   i = c->next;
   c->next = (c->next + 1) % FXD3P_CACHE;
   fxd3s_decode(src, fxd3s_slot(c, i));
   c->src[i] = (const void *) src;
   c->gen[i] = gen;
   *decoded = 1;
   return fxd3s_slot(c, i);
}

/* fxd3p_prepare with this file's builders and cache: the same arguments, the
 * same answers (FXD3P_KEEP / FXD3P_SAME / FXD3P_SEND), the same out[] and the
 * same *decoded, given the same sequence of calls. */
static __inline int
fxd3s_prepare(int mode, int vertex_mode, unsigned int key,
              const unsigned int *srcpal, unsigned long gen,
              int inhw, unsigned int hwkey, const void *hwsrc, unsigned long hwgen,
              const unsigned int hw[256], fxd3s_cache_t *c, unsigned int out[256],
              int *decoded)
{
   int flat = fxd3p_flat(key, vertex_mode);
   unsigned int lr = (key >> 16) & 0xff, lg = (key >> 8) & 0xff, lb = key & 0xff;

   *decoded = 0;
   key = fxd3p_canon(key, vertex_mode);
   if (fxd3p_keep(inhw, hwkey, hwsrc, hwgen, key | FXD3P_KEY_VALID,
                  (const void *) srcpal, gen, flat))
      return FXD3P_KEEP;
   if (flat)
      fxd3p_build_ratio(0, lr, lg, lb, 0, out);
   else {
      const float *n = fxd3s_normals(c, srcpal, gen, decoded);
      if (vertex_mode)
         fxd3s_build_ratio(n, lr, lg, lb, out);
      else
         fxd3s_build(n, lr, lg, lb, out);
   }
   if (inhw && (mode == FXD3P_NODL || fxd3p_same6666(out, hw)))
      return FXD3P_SAME;
   return FXD3P_SEND;
}

#endif /* FXD3PSSE_H */
