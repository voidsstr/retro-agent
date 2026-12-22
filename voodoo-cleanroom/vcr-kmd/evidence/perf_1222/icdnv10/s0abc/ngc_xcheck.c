/* ngc_xcheck.c - DOOM 3 NV10 design, S0b review round (2026-12-22, clean-room
 * lane). Evidence only, not a suite test.
 *
 * CombinerParameterfvNV(NUM_GENERAL_COMBINERS_NV, &x), x a float: nvref.h
 * (S0b's reference) against S1's ICD rule (tests/native/fxnv10_pin.h,
 * fxnv_set_param), over EVERY float in [-4, 4] and 13 special values (+0.0 is
 * one of them: the nextafterf walk steps from -0.0 straight to the smallest
 * positive float); then the claim in nvref.h's comment, that floorf(x + 0.5f)
 * is the exact half-up rounding for every float the range check lets through
 * ([0.5, 2.5)).
 *
 *   gcc -std=c11 -O0 -Wall -I tests/native -I tests/native/stubs \
 *       ngc_xcheck.c -lm -o ngc_xcheck && ./ngc_xcheck     (from the repo root)
 * Exit 0 only if the two agree everywhere and floorf is exact; it prints each
 * disagreement. */
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "nvref.h"
#include "fxnv10_pin.h"

static long diffs;

static void cmp(float v)
{
   nvr_state a;
   struct fxnv_state b;
   int ch = 0;
   unsigned ea, eb;
   nvr_init(&a);
   memset(&b, 0, sizeof b);
   b.numGeneral = 1;
   ea = nvr_parameterfv(&a, NVR_NUM_GENERAL_COMBINERS, &v);
   eb = fxnv_set_param(&b, FXNV_NUM_GENERAL_COMBINERS, &v, 1, 1, &ch);
   if ((ea == NVR_NO_ERROR) != (eb == FXNV_OK) ||
       (ea == NVR_NO_ERROR && a.num_general != b.numGeneral)) {
      printf("DIFF x = %a (%.9g): nvref.h %s n %d | S1 ICD %s n %d\n", v, v,
             ea == NVR_NO_ERROR ? "accepts," : "refuses,", a.num_general,
             eb == FXNV_OK ? "accepts," : "refuses,", b.numGeneral);
      diffs++;
   }
}

int main(void)
{
   static const float sp[] = { NAN, -NAN, INFINITY, -INFINITY, 1e30f, -1e30f, 999.9f,
                               1000.0f, 2147483648.0f, FLT_MIN, -0.0f, 0.0f, 2.5f };
   long n = 0, inexact = 0;
   float x;
   unsigned i;
   for (x = -4.0f; x <= 4.0f; x = nextafterf(x, 9.0f), n++)
      cmp(x);
   for (i = 0; i < sizeof sp / sizeof sp[0]; i++, n++)
      cmp(sp[i]);
   printf("nvref.h vs S1's fxnv_set_param: %ld floats compared, %ld disagree\n", n, diffs);
   n = 0;
   for (x = 0.5f; x < 2.5f; x = nextafterf(x, 9.0f), n++)
      if ((double) floorf(x + 0.5f) != floor((double) x + 0.5))
         inexact++;
   printf("floorf(x + 0.5f) over [0.5, 2.5): %ld floats, %ld differ from exact half-up\n",
          n, inexact);
   x = nextafterf(0.5f, 0.0f);
   printf("the float below 1/2, %a: floorf(x + 0.5f) = %g, exact = %g\n", x,
          floorf(x + 0.5f), floor((double) x + 0.5));
   return diffs != 0 || inexact != 0;
}
