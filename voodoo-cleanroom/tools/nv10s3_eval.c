/* nv10s3_eval.c - the host half of ICD 0.1.107-nv10's stage S3 end-to-end
 * check (tools/nv10s3_check.py writes its input, tools/nv10s3_wine.sh builds
 * it): the Glide state the recording glide3x saw for one draw (the TMU and
 * frame-buffer combines in their Ext form - the checker turns a classic
 * grTexCombine into the same ten fields - the TMU constants, which unit's
 * texels each TMU reads, the iterated colours) run through the r04 section 4.1
 * integer model, and compared with either
 *
 *   gl    tests/native/nvref.h (the float reference of
 *         GL_NV_register_combiners) on the GL program the probe ran, over the
 *         probe's own texels and primary colours: the error of every written
 *         channel, |hardware byte - 255 x reference|; or
 *   twin  a second recorded draw (P2's ARB twin), over the same indices: the
 *         number of written channels whose bytes differ.
 *
 *   nv10s3_eval < input > results
 *
 * Input, one token stream (whitespace-separated, hex words without 0x):
 *   case <name> <gl|twin>
 *   side <0|1>                       (1: the twin's recorded draw)
 *     cmb <slot> a am b bm c ci d di shift inv     slot 0 TMU1 colour, 1 TMU1
 *                                    alpha, 2 TMU0 colour, 3 TMU0 alpha, 4 FBI
 *                                    colour, 5 FBI alpha
 *     k <tmu> r g b a                a TMU's constant colour, bytes
 *     src <tmu> <unit|-1>            the unit whose list the TMU reads
 *     list <unit> <n> <argb>...      that unit's texels as the TMU reads them
 *     it <n> <argb>...               the iterated colours
 *   endside
 *   glprog P1 | P2 | A r g b a | P3 <v> r g b a       (floats; v 0 1 2)
 *   gllist <unit> <n> <argb>...      the GL texels of a unit (bytes)
 *   glpri <n> <argb>...              the GL primary colours, paired with it
 *   mask <rgb> <alpha>               the channels written
 *   go
 * Lists of one unit, the iterated list and the GL lists are paired by index;
 * every combination of the three indices is evaluated.
 *
 * Output: RESULT <name> mode=<m> n=<evaluations> bad=<reads of a source the
 * unit lacks> ref=<nvref refusals> max=<max error> mean=<mean error>
 * neq=<channels that differ (twin)> worst=<i0>,<i1>,<ii>,<channel>,<hw>,<other>
 *
 * Our own code, MIT as the ICD. No GPL text, nothing from DOOM 3. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nvref.h"

/* GL_NV_register_combiners' enums (the design's Appendix A) */
enum {
   VAR_A = 0x8523, VAR_B = 0x8524, VAR_C = 0x8525, VAR_D = 0x8526, VAR_G = 0x8529,
   CC0 = 0x852A, CC1 = 0x852B, PRI = 0x852C, SP0 = 0x852E, SP1 = 0x852F, DISC = 0x8530,
   UI = 0x8536, UINV = 0x8537, EXPN = 0x8538, NUMGC = 0x854E, C0STAGE = 0x8550,
   C1STAGE = 0x8551, ZERO = 0, NONE = 0, BLUE = 0x1905, ALPHA = 0x1906, RGB = 0x1907,
   TEX0 = 0x84C0, TEX1 = 0x84C1
};
/* Glide's combine numbers (g3ext.h) */
enum {
   G_ZERO = 0x00, G_TEXTURE_ALPHA = 0x01, G_CONSTANT_ALPHA = 0x05, G_CONSTANT_COLOR = 0x06,
   G_ITALPHA = 0x08, G_ITRGB = 0x09, G_LOCAL_TEXTURE_ALPHA = 0x0a, G_LOCAL_TEXTURE_RGB = 0x0b,
   G_OTHER_TEXTURE_ALPHA = 0x0d, G_OTHER_TEXTURE_RGB = 0x0e, G_TEXTURE_RGB = 0x0f,
   G_TMU_CALPHA = 0x10, G_TMU_CCOLOR = 0x11
};
enum { M_ZERO = 0, M_X = 1, M_ONE_MINUS_X = 2, M_NEGATIVE_X = 3, M_X_MINUS_HALF = 4 };

#define POISON (-100000)
#define MAXL 4096

typedef struct {
   int cmb[6][10];
   int have[6];
   int k[2][4];
   int src[2];
   int n[2];
   unsigned list[2][MAXL];
   int ni;
   unsigned it[MAXL];
} side_t;

static side_t sd[2];
static int mode_twin, nsides;
static char name[256];
static int glkind, glv;            /* 0 none, 1 P1, 2 P2, 3 A, 4 P3 */
static float glc[4];
static int gln[2], glnp;
static unsigned gllist[2][MAXL], glpri[MAXL];
static int mask_rgb, mask_a;
static int model_bad, ref_bad;

/* ---- the r04 section 4.1 integer model ------------------------------------------ */

static int r04_mode(int mode, int x)
{
   switch (mode) {
   case M_ZERO: return 0;
   case M_X: return x;
   case M_ONE_MINUS_X: return 255 - x;
   case M_NEGATIVE_X: return -x;
   case M_X_MINUS_HALF: return x - 128;
   }
   model_bad = 1;
   return 0;
}

static int r04_src(const int *src, int code, int used)
{
   if (code < 0 || code >= 32) {
      model_bad = 1;
      return 0;
   }
   if (used && src[code] == POISON)
      model_bad = 1;
   return src[code] == POISON ? 0 : src[code];
}

/* A' + B', x (C' + 1) >> 8 (floor), + D', << shift, clamped to [0, 255], inverted */
static int r04_unit(const int *m, const int *src)
{
   int a = r04_mode(m[1], r04_src(src, m[0], m[1] != M_ZERO));
   int b = r04_mode(m[3], r04_src(src, m[2], m[3] != M_ZERO));
   int c = r04_src(src, m[4], 1), d = r04_src(src, m[6], 1);
   long p, t;
   if (m[5])
      c = 255 - c;
   if (m[7])
      d = 255 - d;
   p = (long) (a + b) * (c + 1);
   p = p >= 0 ? p >> 8 : -((-p + 255) >> 8);
   if (m[8] < 0 || m[8] > 2)
      model_bad = 1;
   t = (p + d) * (1L << (m[8] & 3));
   if (t < 0)
      t = 0;
   if (t > 255)
      t = 255;
   return m[9] ? 255 - (int) t : (int) t;
}

static void unpack(unsigned w, int t[4])   /* ARGB word -> R, G, B, A */
{
   t[0] = (int) ((w >> 16) & 255);
   t[1] = (int) ((w >> 8) & 255);
   t[2] = (int) (w & 255);
   t[3] = (int) (w >> 24);
}

static void tmu_src(int *s, const int *tex, const int *other, const int *k, const int *it, int ch)
{
   int i;
   for (i = 0; i < 32; i++)
      s[i] = POISON;
   s[G_ZERO] = 0;
   if (tex) {
      s[G_LOCAL_TEXTURE_ALPHA] = tex[3];
      s[G_LOCAL_TEXTURE_RGB] = tex[ch];
   }
   s[G_OTHER_TEXTURE_ALPHA] = other[3];
   s[G_OTHER_TEXTURE_RGB] = other[ch];
   s[G_ITALPHA] = it[3];
   s[G_ITRGB] = it[ch];
   s[G_TMU_CALPHA] = k[3];
   s[G_TMU_CCOLOR] = k[ch];
}

static void fbi_src(int *s, const int *tex, const int *it, int ch)
{
   int i;
   for (i = 0; i < 32; i++)
      s[i] = POISON;
   s[G_ZERO] = 0;
   s[G_TEXTURE_ALPHA] = tex[3];
   s[G_TEXTURE_RGB] = tex[ch];
   s[G_ITALPHA] = it[3];
   s[G_ITRGB] = it[ch];
}

/* one side's output (R, G, B, A) for unit-list indices ix[2] and iterated index ii */
static void run_side(const side_t *S, const int ix[2], int ii, int out[4])
{
   static const int zero4[4] = { 0, 0, 0, 0 };
   int t1[4], t0[4], it[4], o1[4], o0[4], s[32], ch, *tx1 = NULL, *tx0 = NULL;
   unpack(S->ni ? S->it[ii] : 0u, it);
   if (S->src[1] >= 0) {
      unpack(S->list[S->src[1]][ix[S->src[1]]], t1);
      tx1 = t1;
   }
   if (S->src[0] >= 0) {
      unpack(S->list[S->src[0]][ix[S->src[0]]], t0);
      tx0 = t0;
   }
   for (ch = 0; ch < 4; ch++) {
      tmu_src(s, tx1, zero4, S->k[1], it, ch);
      o1[ch] = r04_unit(S->cmb[ch < 3 ? 0 : 1], s);
   }
   for (ch = 0; ch < 4; ch++) {
      tmu_src(s, tx0, o1, S->k[0], it, ch);
      o0[ch] = r04_unit(S->cmb[ch < 3 ? 2 : 3], s);
   }
   for (ch = 0; ch < 4; ch++) {
      fbi_src(s, o0, it, ch);
      out[ch] = r04_unit(S->cmb[ch < 3 ? 4 : 5], s);
   }
}

/* ---- the GL programs, for nvref (the S1 probe's call lists) --------------------- */

static void r_ngc(nvr_state *s, int n) { if (nvr_parameteri(s, NUMGC, n)) ref_bad = 1; }
static void r_const(nvr_state *s, unsigned w, const float v[4]) { if (nvr_parameterfv(s, w, v)) ref_bad = 1; }
static void r_in(nvr_state *s, unsigned st, unsigned po, unsigned va, unsigned in, unsigned map,
                 unsigned use)
{
   if (nvr_combiner_input(s, st, po, va, in, map, use))
      ref_bad = 1;
}
static void r_out(nvr_state *s, unsigned st, unsigned po, unsigned ab, unsigned cd, unsigned sum,
                  unsigned scale, unsigned bias, int abd, int cdd, int mux)
{
   if (nvr_combiner_output(s, st, po, ab, cd, sum, scale, bias, abd, cdd, mux))
      ref_bad = 1;
}
static void r_fin(nvr_state *s, unsigned va, unsigned in, unsigned map, unsigned use)
{
   if (nvr_final_input(s, va, in, map, use))
      ref_bad = 1;
}
static void r_fin_abcd_zero(nvr_state *s)
{
   r_fin(s, VAR_A, ZERO, UI, RGB);
   r_fin(s, VAR_B, ZERO, UI, RGB);
   r_fin(s, VAR_C, ZERO, UI, RGB);
   r_fin(s, VAR_D, ZERO, UI, RGB);
}

static void gl_build(nvr_state *s)
{
   nvr_init(s);
   switch (glkind) {
   case 1:   /* P1 */
      r_ngc(s, 1);
      r_out(s, C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0);
      r_fin_abcd_zero(s);
      r_fin(s, VAR_G, TEX0, UI, ALPHA);
      break;
   case 2:   /* P2 */
      r_ngc(s, 1);
      r_in(s, C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB);
      r_in(s, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
      r_out(s, C0STAGE, RGB, SP0, DISC, DISC, NONE, NONE, 1, 0, 0);
      r_fin(s, VAR_G, SP0, UI, BLUE);
      break;
   case 3:   /* A */
      r_ngc(s, 2);
      r_const(s, CC0, glc);
      r_in(s, C0STAGE, RGB, VAR_A, CC0, EXPN, RGB);
      r_in(s, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
      r_out(s, C0STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 1, 0, 0);
      r_in(s, C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE);
      r_in(s, C1STAGE, ALPHA, VAR_B, TEX1, UI, ALPHA);
      r_out(s, C1STAGE, ALPHA, PRI, DISC, DISC, NONE, NONE, 0, 0, 0);
      r_fin_abcd_zero(s);
      r_fin(s, VAR_G, PRI, UI, ALPHA);
      break;
   case 4:   /* P3 / P5 */
      r_ngc(s, 1);
      r_in(s, C0STAGE, RGB, VAR_A, TEX0, UI, RGB);
      if (glv == 0)
         r_in(s, C0STAGE, RGB, VAR_B, PRI, UI, RGB);
      else if (glv == 1)
         r_in(s, C0STAGE, RGB, VAR_B, PRI, UINV, RGB);
      else
         r_in(s, C0STAGE, RGB, VAR_B, ZERO, UINV, RGB);
      r_in(s, C0STAGE, RGB, VAR_C, TEX1, UI, RGB);
      r_in(s, C0STAGE, RGB, VAR_D, CC1, UI, RGB);
      r_out(s, C0STAGE, RGB, SP0, SP1, DISC, NONE, NONE, 0, 0, 0);
      r_fin(s, VAR_A, SP1, UI, RGB);
      r_fin(s, VAR_B, SP0, UI, RGB);
      r_fin(s, VAR_C, ZERO, UI, RGB);
      r_fin(s, VAR_D, ZERO, UI, RGB);
      r_fin(s, VAR_G, ZERO, UI, ALPHA);
      r_const(s, CC1, glc);
      break;
   default:
      ref_bad = 1;
   }
}

static void gl_eval(const nvr_state *s, const int ix[2], int ii, float out[4])
{
   nvr_frag f;
   int c, u, t[4];
   memset(&f, 0, sizeof(f));
   for (u = 0; u < 2; u++)
      if (gln[u]) {
         f.tex_enabled[u] = 1;
         unpack(gllist[u][ix[u]], t);
         for (c = 0; c < 4; c++)
            f.tex[u][c] = (float) t[c] / 255.0f;
      }
   unpack(glnp ? glpri[ii] : 0u, t);
   for (c = 0; c < 4; c++)
      f.primary[c] = (float) t[c] / 255.0f;
   if (nvr_eval(s, &f, out) != 0)
      ref_bad = 1;
}

/* ---- input --------------------------------------------------------------------- */

static char tok[256];
static int next(void)
{
   return scanf("%255s", tok) == 1;
}
static long num(void)
{
   if (!next()) {
      fprintf(stderr, "nv10s3_eval: input ends inside a record\n");
      exit(2);
   }
   return strtol(tok, NULL, 0);
}
static unsigned hexw(void)
{
   if (!next()) {
      fprintf(stderr, "nv10s3_eval: input ends inside a list\n");
      exit(2);
   }
   return (unsigned) strtoul(tok, NULL, 16);
}
static float flt(void)
{
   if (!next()) {
      fprintf(stderr, "nv10s3_eval: input ends inside a record\n");
      exit(2);
   }
   return strtof(tok, NULL);
}
static int count(void)
{
   long n = num();
   if (n < 0 || n > MAXL) {
      fprintf(stderr, "nv10s3_eval: a list of %ld (at most %d)\n", n, MAXL);
      exit(2);
   }
   return (int) n;
}

static void go(void)
{
   nvr_state s;
   int ix[2], ii, n0, n1, ni, ch, k, wi0 = 0, wi1 = 0, wii = 0, wch = -1, whw = 0;
   long n = 0, neq = 0;
   double sum = 0.0, mx = 0.0, wother = 0.0;
   model_bad = ref_bad = 0;
   n0 = sd[0].n[0] ? sd[0].n[0] : 1;
   n1 = sd[0].n[1] ? sd[0].n[1] : 1;
   ni = sd[0].ni ? sd[0].ni : 1;
   for (k = 0; k < nsides; k++)
      if ((sd[k].n[0] && sd[k].n[0] != n0) || (sd[k].n[1] && sd[k].n[1] != n1)
          || (sd[k].ni && sd[k].ni != ni))
         model_bad = 1;
   if (!mode_twin) {
      if ((gln[0] && gln[0] != n0) || (gln[1] && gln[1] != n1) || (glnp && glnp != ni))
         ref_bad = 1;
      gl_build(&s);
      if (nvr_state_check(&s) != 0)
         ref_bad = 1;
   }
   for (ix[0] = 0; ix[0] < n0; ix[0]++)
      for (ix[1] = 0; ix[1] < n1; ix[1]++)
         for (ii = 0; ii < ni; ii++) {
            int o[4], o2[4];
            float g[4];
            run_side(&sd[0], ix, ii, o);
            if (mode_twin)
               run_side(&sd[1], ix, ii, o2);
            else
               gl_eval(&s, ix, ii, g);
            for (ch = 0; ch < 4; ch++) {
               double e, other;
               if ((ch < 3 && !mask_rgb) || (ch == 3 && !mask_a))
                  continue;
               other = mode_twin ? (double) o2[ch] : 255.0 * (double) g[ch];
               if (other != other) {      /* NaN: the reference read an undefined value */
                  ref_bad = 1;
                  continue;
               }
               e = fabs((double) o[ch] - other);
               if (mode_twin && o[ch] != o2[ch])
                  neq++;
               sum += e;
               n++;
               if (wch < 0 || e > mx) {
                  mx = e;
                  wi0 = ix[0]; wi1 = ix[1]; wii = ii; wch = ch; whw = o[ch]; wother = other;
               }
            }
         }
   printf("RESULT %s mode=%s n=%ld bad=%d ref=%d max=%.4f mean=%.4f neq=%ld "
          "worst=%d,%d,%d,%d,%d,%.4f\n", name, mode_twin ? "twin" : "gl", n, model_bad, ref_bad,
          mx, n ? sum / (double) n : 0.0, neq, wi0, wi1, wii, wch, whw, wother);
   fflush(stdout);
}

int main(void)
{
   int cur = 0, i, k;
   while (next()) {
      if (!strcmp(tok, "case")) {
         memset(sd, 0, sizeof(sd));
         for (k = 0; k < 2; k++)
            sd[k].src[0] = sd[k].src[1] = -1;
         memset(gln, 0, sizeof(gln));
         glnp = glkind = glv = 0;
         mask_rgb = mask_a = 0;
         nsides = 1;
         next();
         snprintf(name, sizeof(name), "%s", tok);
         next();
         mode_twin = !strcmp(tok, "twin");
      }
      else if (!strcmp(tok, "side")) {
         cur = (int) num();
         if (cur < 0 || cur > 1)
            exit(2);
         if (cur + 1 > nsides)
            nsides = cur + 1;
      }
      else if (!strcmp(tok, "endside"))
         cur = 0;
      else if (!strcmp(tok, "cmb")) {
         int slot = (int) num();
         if (slot < 0 || slot > 5)
            exit(2);
         for (i = 0; i < 10; i++)
            sd[cur].cmb[slot][i] = (int) num();
         sd[cur].have[slot] = 1;
      }
      else if (!strcmp(tok, "k")) {
         int t = (int) num();
         if (t < 0 || t > 1)
            exit(2);
         for (i = 0; i < 4; i++)
            sd[cur].k[t][i] = (int) num();
      }
      else if (!strcmp(tok, "src")) {
         int t = (int) num(), u = (int) num();
         if (t < 0 || t > 1 || u < -1 || u > 1)
            exit(2);
         sd[cur].src[t] = u;
      }
      else if (!strcmp(tok, "list")) {
         int u = (int) num();
         if (u < 0 || u > 1)
            exit(2);
         sd[cur].n[u] = count();
         for (i = 0; i < sd[cur].n[u]; i++)
            sd[cur].list[u][i] = hexw();
      }
      else if (!strcmp(tok, "it")) {
         sd[cur].ni = count();
         for (i = 0; i < sd[cur].ni; i++)
            sd[cur].it[i] = hexw();
      }
      else if (!strcmp(tok, "glprog")) {
         next();
         glkind = !strcmp(tok, "P1") ? 1 : !strcmp(tok, "P2") ? 2 : !strcmp(tok, "A") ? 3
                : !strcmp(tok, "P3") ? 4 : 0;
         if (glkind == 4)
            glv = (int) num();
         if (glkind == 3 || glkind == 4)
            for (i = 0; i < 4; i++)
               glc[i] = flt();
      }
      else if (!strcmp(tok, "gllist")) {
         int u = (int) num();
         if (u < 0 || u > 1)
            exit(2);
         gln[u] = count();
         for (i = 0; i < gln[u]; i++)
            gllist[u][i] = hexw();
      }
      else if (!strcmp(tok, "glpri")) {
         glnp = count();
         for (i = 0; i < glnp; i++)
            glpri[i] = hexw();
      }
      else if (!strcmp(tok, "mask")) {
         mask_rgb = (int) num();
         mask_a = (int) num();
      }
      else if (!strcmp(tok, "go")) {
         int missing = 0;
         for (k = 0; k < nsides; k++)
            for (i = 0; i < 6; i++)
               missing += !sd[k].have[i];
         go();
         if (missing)
            printf("MISSING %s %d combine slot(s) never given\n", name, missing);
      }
      else {
         fprintf(stderr, "nv10s3_eval: unknown token %s\n", tok);
         return 2;
      }
   }
   return 0;
}
