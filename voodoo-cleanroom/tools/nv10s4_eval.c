/* nv10s4_eval.c - the GL half of ICD 0.1.107-nv10's stage S4 end-to-end check
 * (tools/nv10s4_check.py writes its input, tools/nv10s4_wine.sh builds it for
 * the host): DOOM 3's P4 program (design section 2.5; tools/nv10_probe.c
 * prog_P4, tests/native/test_nvref.c PASS_P4) through tests/native/nvref.h,
 * the float reference of GL_NV_register_combiners, for a FLAT normal map -
 * TEXTURE0 the exact +Z normal (0.5, 0.5, 1 before the expand), TEXTURE1 the
 * exact normalised H (0.5 H/|H| + 0.5, an ideal normalisation cube) - so the
 * value is F(N.H) with N = +Z, the curve the flat mode's lobe table holds
 * (fxnvspec.h). The primary colour is the probe's (P4 reads none).
 *
 *   nv10s4_eval < input > output
 *
 * Input: one "h <x> <y> <z>" per line (H at a sample point, any length; z may
 * be <= 0). Output: one line per input, "<F>" (%.9g, 0..1, the final alpha),
 * then "END <n> refusals=<nvref calls refused>".
 *
 * Our own code, MIT as the ICD. No GPL text, nothing from DOOM 3. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nvref.h"

enum {
   VAR_A = 0x8523, VAR_B = 0x8524, VAR_C = 0x8525, VAR_D = 0x8526, VAR_G = 0x8529,
   PRI = 0x852C, DISC = 0x8530, UI = 0x8536, EXPN = 0x8538, X2 = 0x853E, BNH = 0x8541,
   NUMGC = 0x854E, C0STAGE = 0x8550, C1STAGE = 0x8551, ZERO = 0, NONE = 0, BLUE = 0x1905,
   ALPHA = 0x1906, RGB = 0x1907, TEX0 = 0x84C0, TEX1 = 0x84C1
};

static int ref_bad;

static void r_in(nvr_state *s, unsigned st, unsigned po, unsigned va, unsigned in, unsigned map,
                 unsigned use)
{
   if (nvr_combiner_input(s, st, po, va, in, map, use))
      ref_bad++;
}

static void r_out(nvr_state *s, unsigned st, unsigned po, unsigned ab, unsigned cd, unsigned sum,
                  unsigned scale, unsigned bias, int abd, int cdd, int mux)
{
   if (nvr_combiner_output(s, st, po, ab, cd, sum, scale, bias, abd, cdd, mux))
      ref_bad++;
}

static void r_fin(nvr_state *s, unsigned va, unsigned in, unsigned map, unsigned use)
{
   if (nvr_final_input(s, va, in, map, use))
      ref_bad++;
}

int main(void)
{
   static const float pri[4] = { 0.145098039f, 0.788235294f, 0.352941176f, 0.301960784f };
   nvr_state s;
   char line[256];
   long n = 0;

   nvr_init(&s);
   if (nvr_parameteri(&s, NUMGC, 2))
      ref_bad++;
   r_in(&s, C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB);
   r_in(&s, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
   r_out(&s, C0STAGE, RGB, PRI, DISC, DISC, X2, BNH, 1, 0, 0);
   r_out(&s, C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0);
   r_out(&s, C1STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 0, 0, 0);
   r_in(&s, C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE);
   r_in(&s, C1STAGE, ALPHA, VAR_B, PRI, UI, BLUE);
   r_out(&s, C1STAGE, ALPHA, PRI, DISC, DISC, X2, BNH, 0, 0, 0);
   r_fin(&s, VAR_A, ZERO, UI, RGB);
   r_fin(&s, VAR_B, ZERO, UI, RGB);
   r_fin(&s, VAR_C, ZERO, UI, RGB);
   r_fin(&s, VAR_D, PRI, UI, RGB);
   r_fin(&s, VAR_G, PRI, UI, ALPHA);
   while (fgets(line, sizeof(line), stdin)) {
      double h[3], l;
      nvr_frag f;
      float out[4];
      int c;
      if (sscanf(line, "h %lf %lf %lf", &h[0], &h[1], &h[2]) != 3)
         continue;
      l = sqrt(h[0] * h[0] + h[1] * h[1] + h[2] * h[2]);
      memset(&f, 0, sizeof(f));
      f.tex_enabled[0] = f.tex_enabled[1] = 1;
      f.tex[0][0] = 0.5f;
      f.tex[0][1] = 0.5f;
      f.tex[0][2] = 1.0f;
      f.tex[0][3] = 1.0f;
      for (c = 0; c < 3; c++)
         f.tex[1][c] = l > 0.0 ? (float) (0.5 * h[c] / l + 0.5) : 0.5f;
      f.tex[1][3] = 1.0f;
      for (c = 0; c < 4; c++)
         f.primary[c] = pri[c];
      if (nvr_eval(&s, &f, out) != 0)
         ref_bad++;
      printf("%.9g\n", out[3]);
      n++;
   }
   printf("END %ld refusals=%d\n", n, ref_bad);
   return ref_bad ? 1 : 0;
}
