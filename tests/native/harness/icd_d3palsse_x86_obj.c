/* icd_d3palsse_x86_obj.c - the mingw half of the ICD 0.1.105 candidate's
 * 32-bit harness (RETROGL_D3PALSSE, fork retro3dfx-gl fxd3psse.h; the driver
 * is icd_d3palsse_x86.c beside this file). Built by
 * tests/python/test_icd_d3palsse_source.py with i686-w64-mingw32-gcc and the
 * ICD's own flags (-O2 -ffast-math -march=pentium3 -mtune=pentium4
 * -mfpmath=sse -DNDEBUG, as build-mesafx-retail.sh's make compiles
 * fxsetup.c), against fxdoom3.h, fxd3pal.h and fxd3psse.h as the fork has
 * them, written beside it by the test.
 *
 * fxd3s_build and fxd3s_build_ratio are noipa (FXD3S_OPAQUE): each is one
 * function with the stack calling convention whose code depends only on its
 * own body and the flags - the code the ICD's DLL holds under the same
 * symbol (the source test compares the two instruction by instruction when
 * the candidate DLL is in its evidence folder). The reference beside them is
 * fxd3pal.h's, compiled by the same compiler.
 *
 * Only thin wrappers live here; every check is the driver's. Nothing in this
 * file may call the C library: the program has none (the test fails the
 * build when the object has an undefined symbol).
 */
#include "fxd3pal.h"
#include "fxd3psse.h"

void
h_build(const float *n, unsigned int lr, unsigned int lg, unsigned int lb, unsigned int *dst)
{
   fxd3s_build(n, lr, lg, lb, dst);
}

void
h_build_ratio(const float *n, unsigned int lr, unsigned int lg, unsigned int lb,
              unsigned int *dst)
{
   fxd3s_build_ratio(n, lr, lg, lb, dst);
}

void
h_ref_build(const int *n, unsigned int lr, unsigned int lg, unsigned int lb, unsigned int *dst)
{
   fxd3p_build((const int (*)[4]) n, lr, lg, lb, dst);
}

void
h_ref_build_ratio(const int *n, unsigned int lr, unsigned int lg, unsigned int lb,
                  unsigned int *dst)
{
   fxd3p_build_ratio((const int (*)[4]) n, lr, lg, lb, 1, dst);
}

/* a source table decoded both ways: nf = fxd3s_decode's floats (SoA),
 * ni = fxd3p_decode's integers (256 x 4) */
void
h_decode(const unsigned int *src, float *nf, int *ni)
{
   fxd3s_decode(src, nf);
   fxd3p_decode(src, (int (*)[4]) ni);
}

/* the sums s0 .. s0 + 255 (clipped to hi) as normals (s, 0, 0), both ways:
 * with the light's red byte 128 (decoded 1) entry i's sum is that s */
void
h_fill_sums(float *nf, int *ni, int s0, int hi)
{
   int i;
   for (i = 0; i < 256; i++) {
      int s = s0 + i > hi ? hi : s0 + i;
      nf[i] = (float) s;
      nf[256 + i] = 0.0f;
      nf[512 + i] = 0.0f;
      ni[4 * i] = s;
      ni[4 * i + 1] = 0;
      ni[4 * i + 2] = 0;
      ni[4 * i + 3] = 0;
   }
}

unsigned int
h_flat_z(int lx, int ly, int lz)
{
   return fxd3p_flat_z(lx, ly, lz);
}

int
h_cpu_sse(void)
{
   return fxd3s_cpu_sse();
}

unsigned int
h_cache_size(void)
{
   return (unsigned int) sizeof(fxd3s_cache_t);
}

unsigned int
h_cache_align(void)
{
   return (unsigned int) __alignof__(fxd3s_cache_t);
}

/* slot i of the cache at c, and the start of its raw storage */
float *
h_slot(void *c, int i)
{
   return fxd3s_slot((fxd3s_cache_t *) c, i);
}

float *
h_slot_raw(void *c, int i)
{
   return ((fxd3s_cache_t *) c)->raw[i];
}

/* fxd3s_normals on the cache at c (zeroed by the caller): the slot it hands
 * back for source table src at generation gen */
const float *
h_normals(void *c, const unsigned int *src, unsigned long gen, int *decoded)
{
   return fxd3s_normals((fxd3s_cache_t *) c, src, gen, decoded);
}
