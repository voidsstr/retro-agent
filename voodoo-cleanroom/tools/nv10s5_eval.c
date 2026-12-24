/* nv10s5_eval.c - the host half of ICD 0.1.107-nv10s5's stage S5 Wine check
 * (tools/nv10s5_check.py): the ratio mode's rule (fxnvratio.h, through the
 * pinned copy tests/native/fxnvratio_pin.h and the headers it builds on) run
 * on the probe's own inputs - its H arrays, its index list, its maps - so the
 * checker can hold what the ICD recorded under Wine against what that rule
 * decides for those inputs; and nvref (tests/native/nvref.h) on DOOM 3's P4
 * program for a bump texel and an H (the exact F, reported).
 *
 *   gcc -std=c11 -O1 -Wall -I tests/native -o nv10s5_eval tools/nv10s5_eval.c -lm
 *   nv10s5_eval < eval_in.txt > eval_out.txt
 *
 * Input (whitespace-separated tokens, one command per line):
 *   sparse <n> <i>...                 the index list
 *   h <name> <n> <x y z w>...         an array of H (4 floats a vertex, packed)
 *   pal <name> <256 hex ARGB words>   a paletted map's palette (as the ICD packs it)
 *   lvl <name> <level> <w> <h> <hex>  a paletted map's level (its indices)
 *   flat <name> <r> <g> <b>           a _flat map, one texel value everywhere
 *   other <name>                      an unpaletted map other than _flat
 *   case <name> <map> <harray> <count>
 *   lobe <c>    class <c>             the table TMU0 reads for lobe c / class c
 *   nv <id> <r> <g> <b> <hx> <hy> <hz>
 * Output: "dec", "g", "old", "lobe", "class" and "F" lines (see the code).
 * The rule here IS the ICD's (its header, pinned): this proves the ICD's
 * wiring - the inputs it feeds that rule and where the results go - not the
 * rule's numbers, which tests/native/test_icd_nv10_ratio.c holds against the
 * design's model. Our own code (MIT, as the ICD). */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fxdoom3_pin.h"
#include "fxd3pal_pin.h"
#include "fxnv10_pin.h"
#include "fxnvmatch_pin.h"
#include "fxnvhw_pin.h"
#include "fxnvspec_pin.h"
#include "fxnvratio_pin.h"
#include "nvref.h"

#define NMAX 16
#define VMAX 4096

static struct arr { char name[32]; int n; float (*h)[4]; } arrs[NMAX];
static struct map {
   char name[32];
   int src;                       /* FXNVR_SRC_* */
   unsigned int pal[256];
   int n[256][4];
   unsigned char used[256], base[256];
   unsigned long hist[256];
   float flatbeta;
} maps[NMAX];
static int narr, nmap, nsp;
static unsigned int sp[VMAX];

static char *tok(void) { return strtok(NULL, " \t\r\n"); }

static struct arr *find_arr(const char *s)
{
   int i;
   for (i = 0; i < narr; i++)
      if (!strcmp(arrs[i].name, s))
         return &arrs[i];
   return NULL;
}

static struct map *find_map(const char *s, int make)
{
   int i;
   for (i = 0; i < nmap; i++)
      if (!strcmp(maps[i].name, s))
         return &maps[i];
   if (!make || nmap == NMAX)
      return NULL;
   memset(&maps[nmap], 0, sizeof(maps[nmap]));
   snprintf(maps[nmap].name, sizeof(maps[nmap].name), "%s", s);
   return &maps[nmap++];
}

/* the analysis and decision the ICD makes for a recorded call (fxnvsetup.h
 * fxnvr_decide_now): idx the index list, count of it, the array, the map */
static void analyse(const struct map *m, const float (*h)[4], unsigned int count, double beta,
                    struct fxnvr_an *an, unsigned char *mask, unsigned int *lo_out)
{
   const unsigned char *idx = (const unsigned char *) sp;
   unsigned int lo, hi, span, nref;
   fxnvr_range(idx, 4, count, &lo, &hi);
   span = hi - lo + 1u;
   nref = fxnvr_mark(idx, 4, count, lo, span, mask);
   fxnvr_analyse((const unsigned char *) h, 16u, idx, 4, count, mask, lo, span, nref,
                 m->src == FXNVR_SRC_PAL || m->src == FXNVR_SRC_FLAT, beta, an);
   *lo_out = lo;
}

static double map_beta(const struct map *m, const unsigned char *used)
{
   return m->src == FXNVR_SRC_FLAT ? (double) m->flatbeta
        : m->src == FXNVR_SRC_PAL ? fxnvr_beta_max(used, (const int (*)[4]) m->n) : 180.0;
}

static void do_case(const char *name, struct map *m, struct arr *a, unsigned int count)
{
   static unsigned char mask[VMAX];
   static float hfix[VMAX][4];
   double e0c[FXNVR_NCLASS], beta;
   struct fxnvr_an an, ob, o255, obad;
   struct fxnvr_dec d;
   unsigned int lo, k;
   float h0s[3];
   int c, cls, nb, kb;
   unsigned char u255[256];

   for (c = 0; c < FXNVR_NCLASS; c++)
      e0c[c] = fxnvr_class_e0(c);
   cls = m->src == FXNVR_SRC_PAL
       ? fxnvr_class_pick_e0(e0c, fxnvr_map_e0(m->hist, (const int (*)[4]) m->n))
       : FXNVR_CLASS_UNPAL;
   beta = map_beta(m, m->used);
   analyse(m, (const float (*)[4]) a->h, count, beta, &an, mask, &lo);
   fxnvr_decide(m->src, 1, 0, &an, cls, &d);
   printf("dec %s map %d lobe %d shift %d cls %d why %d h0 %.9g %.9g %.9g theta0 %.9g nref %u "
          "nsamp %u bad %d coherent %d cull %d beta %.9g\n", name, d.map, d.lobe, d.shift, d.cls,
          d.why, d.h0[0], d.h0[1], d.h0[2], d.theta0, an.nref, an.nsamp, an.bad, an.coherent,
          an.cull, beta);
   if (d.map == FXNVR_MAP_RATIO) {
      unsigned int g[256];
      fxnvr_g_table((const int (*)[4]) m->n, d.h0, d.lobe, d.shift, g);
      printf("g %s", name);
      for (c = 0; c < 256; c++)
         printf(" %08x", g[c]);
      printf("\n");
   }
   /* the old rules: beta over the base level alone; over entries 0-254; H0 sampled over
    * the array's slots; a bad H left out of the spread pass (the next referenced H in its
    * place) */
   analyse(m, (const float (*)[4]) a->h, count, map_beta(m, m->base), &ob, mask, &lo);
   memcpy(u255, m->used, sizeof(u255));
   u255[255] = 0;
   analyse(m, (const float (*)[4]) a->h, count, map_beta(m, u255), &o255, mask, &lo);
   (void) fxnvr_mean((const unsigned char *) a->h, 16u, NULL, 0, (unsigned int) a->n, h0s);
   memcpy(hfix, a->h, sizeof(float) * 4 * (size_t) a->n);
   nb = 0;
   for (k = 0; k < count; k++) {
      const float *v = hfix[sp[k]];
      if (!(isfinite(v[0]) && isfinite(v[1]) && isfinite(v[2]))
          || v[0] * v[0] + v[1] * v[1] + v[2] * v[2] == 0.0f) {
         kb = (int) sp[(k + 1) % count];
         memcpy(hfix[sp[k]], a->h[kb], sizeof(hfix[0]));
         nb++;
      }
   }
   analyse(m, (const float (*)[4]) hfix, count, beta, &obad, mask, &lo);
   {
      const double l = sqrt((double) h0s[0] * h0s[0] + (double) h0s[1] * h0s[1]
                            + (double) h0s[2] * h0s[2]);
      const double ts = l > 0.0 ? acos(h0s[2] / l) * 180.0 / FXNVS_PI : 180.0;
      printf("old %s cull_base %d beta_base %.9g cull_no255 %d beta_no255 %.9g theta0_slots "
             "%.9g h0_slots %.9g %.9g %.9g bad_left_out %d cull_bad_left_out %d\n", name,
             ob.cull, map_beta(m, m->base), o255.cull, map_beta(m, u255), ts, h0s[0], h0s[1],
             h0s[2], nb, obad.cull);
   }
}

static void hexbytes(const unsigned char *b, int n)
{
   int i;
   for (i = 0; i < n; i++)
      printf("%02x", b[i]);
}

/* nvref on DOOM 3's P4 program (tools/nv10s4_eval.c's setup, S1's prog_P4) */
enum {
   VAR_A = 0x8523, VAR_B = 0x8524, VAR_C = 0x8525, VAR_D = 0x8526, VAR_G = 0x8529,
   PRI = 0x852C, DISC = 0x8530, UI = 0x8536, EXPN = 0x8538, X2 = 0x853E, BNH = 0x8541,
   NUMGC = 0x854E, C0STAGE = 0x8550, C1STAGE = 0x8551, ZERO = 0, NONE = 0, BLUE = 0x1905,
   ALPHA = 0x1906, RGB = 0x1907, TEX0 = 0x84C0, TEX1 = 0x84C1
};
static int ref_bad;
static nvr_state ref;

static void ref_init(void)
{
   nvr_init(&ref);
   ref_bad += nvr_parameteri(&ref, NUMGC, 2) != 0;
   ref_bad += nvr_combiner_input(&ref, C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB) != 0;
   ref_bad += nvr_combiner_input(&ref, C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB) != 0;
   ref_bad += nvr_combiner_output(&ref, C0STAGE, RGB, PRI, DISC, DISC, X2, BNH, 1, 0, 0) != 0;
   ref_bad += nvr_combiner_output(&ref, C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0)
              != 0;
   ref_bad += nvr_combiner_output(&ref, C1STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 0, 0, 0) != 0;
   ref_bad += nvr_combiner_input(&ref, C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE) != 0;
   ref_bad += nvr_combiner_input(&ref, C1STAGE, ALPHA, VAR_B, PRI, UI, BLUE) != 0;
   ref_bad += nvr_combiner_output(&ref, C1STAGE, ALPHA, PRI, DISC, DISC, X2, BNH, 0, 0, 0) != 0;
   ref_bad += nvr_final_input(&ref, VAR_A, ZERO, UI, RGB) != 0;
   ref_bad += nvr_final_input(&ref, VAR_B, ZERO, UI, RGB) != 0;
   ref_bad += nvr_final_input(&ref, VAR_C, ZERO, UI, RGB) != 0;
   ref_bad += nvr_final_input(&ref, VAR_D, PRI, UI, RGB) != 0;
   ref_bad += nvr_final_input(&ref, VAR_G, PRI, UI, ALPHA) != 0;
}

static double ref_F(const double rgb[3], const double h[3])
{
   static const float pri[4] = { 0.145098039f, 0.788235294f, 0.352941176f, 0.301960784f };
   const double l = sqrt(h[0] * h[0] + h[1] * h[1] + h[2] * h[2]);
   nvr_frag f;
   float out[4];
   int c;
   memset(&f, 0, sizeof(f));
   f.tex_enabled[0] = f.tex_enabled[1] = 1;
   for (c = 0; c < 3; c++) {
      f.tex[0][c] = (float) (rgb[c] / 255.0);
      f.tex[1][c] = l > 0.0 ? (float) (0.5 * h[c] / l + 0.5) : 0.5f;
   }
   f.tex[0][3] = f.tex[1][3] = 1.0f;
   for (c = 0; c < 4; c++)
      f.primary[c] = pri[c];
   if (nvr_eval(&ref, &f, out) != 0)
      ref_bad++;
   return out[3];
}

int main(void)
{
   static char line[1 << 20];
   ref_init();
   while (fgets(line, sizeof(line), stdin)) {
      char *cmd = strtok(line, " \t\r\n");
      if (!cmd)
         continue;
      if (!strcmp(cmd, "sparse")) {
         int i;
         nsp = atoi(tok());
         for (i = 0; i < nsp && i < VMAX; i++)
            sp[i] = (unsigned int) strtoul(tok(), NULL, 10);
      }
      else if (!strcmp(cmd, "h") && narr < NMAX) {
         struct arr *a = &arrs[narr++];
         int i;
         snprintf(a->name, sizeof(a->name), "%s", tok());
         a->n = atoi(tok());
         a->h = (float (*)[4]) calloc((size_t) a->n, sizeof(*a->h));
         for (i = 0; i < 4 * a->n; i++)
            a->h[i / 4][i % 4] = strtof(tok(), NULL);
      }
      else if (!strcmp(cmd, "pal")) {
         struct map *m = find_map(tok(), 1);
         int i;
         m->src = FXNVR_SRC_PAL;
         for (i = 0; i < 256; i++)
            m->pal[i] = (unsigned int) strtoul(tok(), NULL, 16);
         fxd3p_decode(m->pal, m->n);
      }
      else if (!strcmp(cmd, "lvl")) {
         struct map *m = find_map(tok(), 1);
         const int lv = atoi(tok()), w = atoi(tok()), hh = atoi(tok());
         const char *x = tok();
         int i;
         for (i = 0; x && i < w * hh && x[2 * i] && x[2 * i + 1]; i++) {
            char b[3] = { x[2 * i], x[2 * i + 1], 0 };
            const int v = (int) strtol(b, NULL, 16);
            m->used[v] = 1;
            if (lv == 0) {
               m->base[v] = 1;
               m->hist[v]++;
            }
         }
      }
      else if (!strcmp(cmd, "flat")) {
         struct map *m = find_map(tok(), 1);
         const int r = atoi(tok()), g = atoi(tok()), b = atoi(tok());
         m->src = FXNVR_SRC_FLAT;
         m->flatbeta = (float) fxnvr_texel_tilt(r, g, b);
         printf("flatbeta %s %.9g texel_is_flat %d\n", m->name, m->flatbeta,
                fxnvr_flat_texel(r, g, b));
      }
      else if (!strcmp(cmd, "other")) {
         struct map *m = find_map(tok(), 1);
         m->src = FXNVR_SRC_OTHER;
      }
      else if (!strcmp(cmd, "case")) {
         const char *name = tok(), *mn = tok(), *an = tok();
         const unsigned int count = (unsigned int) strtoul(tok(), NULL, 10);
         struct map *m = find_map(mn, 0);
         struct arr *a = find_arr(an);
         if (!m || !a || count > (unsigned int) nsp) {
            printf("error %s: map %s or array %s unknown, or count %u\n", name, mn, an, count);
            continue;
         }
         do_case(name, m, a, count);
      }
      else if (!strcmp(cmd, "lobe")) {
         static unsigned char t[128 * 128];
         const int c = atoi(tok()), n = fxnvs_lobe_size(c);
         fxnvs_table(c, t);
         printf("lobe %d %d %.9g ", c, n, (double) fxnvs_k(c));
         hexbytes(t, n * n);
         printf("\n");
      }
      else if (!strcmp(cmd, "class")) {
         static unsigned char t[FXNVR_CLASS_SIZE * FXNVR_CLASS_SIZE];
         float curve[FXNVR_CURVE_N];
         const int c = atoi(tok());
         fxnvr_class_curve(c, curve);
         fxnvr_class_table(curve, c, t);
         printf("class %d %d %.9g ", c, FXNVR_CLASS_SIZE, (double) fxnvr_k_cls(c));
         hexbytes(t, FXNVR_CLASS_SIZE * FXNVR_CLASS_SIZE);
         printf("\n");
      }
      else if (!strcmp(cmd, "nv")) {
         const char *id = tok();
         double rgb[3], h[3];
         int i;
         for (i = 0; i < 3; i++)
            rgb[i] = strtod(tok(), NULL);
         for (i = 0; i < 3; i++)
            h[i] = strtod(tok(), NULL);
         printf("F %s %.9g\n", id, ref_F(rgb, h));
      }
   }
   printf("refbad %d\n", ref_bad);
   return 0;
}
