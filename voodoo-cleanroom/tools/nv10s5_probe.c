/* nv10s5_probe.c - drive our OpenGL ICD (LoadLibrary'd by path) over the
 * RECORDING fake glide3x as tools/nv10s4_wine.sh patches it (S3's patches and
 * S4's: every vertex's coordinates, every texture level downloaded, every
 * texture source) for ICD 0.1.107-nv10s5's stage S5 (fork retro3dfx-gl,
 * branch retro3dfx-0108-nv10s5): P4, DOOM 3's specular pass, in the ratio mode
 * (fxnvratio.h; design voodoo-cleanroom/docs/research/doom3-v5/
 * impl-nv10-design.md, sections 3.5, 4.4-4.6 and the S5 row of section 7).
 *
 *   nv10s5_probe.exe <icd.dll> [--nv]
 *
 * It is tools/nv10s3_probe.c - every S3 case, in S3's order - with S5's cases
 * at that file's two hooks (defined here, as tools/nv10s4_probe.c does):
 * NV10S3_ARB prints S5's inputs, NV10S3_THEN draws S5's cases. Lines, besides
 * S3's:
 *
 *   HV <name> <n> <x,y,z,w> ...   a unit-1 array of half-angle vectors H
 *   SPARSE <n> <i> ...            the index list every case draws (S3's)
 *   MAP5 <name> <P|F|O> <w> <h> <levels> [<256 ARGB words>]
 *                                 a unit-0 map: paletted (its palette as the
 *                                 ICD packs it, fxddtex.c convertPalette),
 *                                 _flat, or another unpaletted map
 *   MAPL <name> <level> <w> <h> <indices>   a paletted map's level
 *   CASE <name> ...               as S3's
 *
 * S5's cases (--nv, the extension advertised), each one P4 (DOOM 3's program,
 * S1's prog_P4; the game's blend DST_ALPHA, SRC_ALPHA, alpha writes only)
 * over glDrawElements, or one P5 (S3's P3/P5 program, colour writes):
 *   r_l0 r_l1 r_l2 r_l3 r_x4   coherent H at 18, 28, 38, 47 and 60 degrees
 *                              over paletted maps: the ratio, lobes 0-3 at x2
 *                              and lobe 3 at x4
 *   r_keep                     r_l0's draw again in the same state: its G
 *                              table kept (no palette sent before it)
 *   r_far r_mip                H at 78 degrees over a map whose index 255, or
 *                              whose small mip levels alone, hold a normal
 *                              tilted 70 degrees toward H (it lights it): not
 *                              culled, the effective lobe (H0 beyond 75)
 *   r_inc                      incoherent H: the effective lobe
 *   r_flat r_flat78            _flat: S4's true lobe, and culled at 78
 *   r_unpal r_unpal78          an unpaletted map other than _flat: the
 *                              effective lobe, never culled
 *   r_nan r_zero               H at 78 with one referenced H NaN or zero:
 *                              never culled
 *   r_garb                     r_l0's H with every slot the index list does
 *                              not reference set to garbage: r_l0's decision
 *                              and table
 *   r_farB                     H at 78 degrees over mB, whose texels' median
 *                              tilt is 30-40 degrees: the effective lobe in
 *                              class 2 (r_far's map is class 0)
 *   r_band                     r_cull's H with one referenced H, at a vertex
 *                              the 32 samples miss, 35.7 degrees from H0:
 *                              inside the cull's 2-degree margin (31.4 + 2),
 *                              so drawn (incoherent), though nvref's F is 0
 *                              at every pair
 *   r_cull k_p5 k_p5b k_p5o k_aw k_p5a   the cull and P5's partner skip: a
 *                              culled P4, its P5 twice (skipped), a P5 of
 *                              another count (drawn), an alpha writer (drawn:
 *                              ends the skip), the P5 again (drawn)
 *   r_cull2 k_p5c              culled again, a glClear, the P5 (drawn)
 *   r_resp0 r_resp1 r_sub0 r_sub1   a map culled, then given texels that light H
 *                              (glTexImage2D; glTexSubImage2D): drawn again
 * Our own code (MIT, as the ICD). */
static void s5_arb(void);
static void s5_nv(int nv);
#define NV10S3_ARB s5_arb
#define NV10S3_THEN s5_nv
#include "nv10s3_probe.c"

#ifndef P_GL_NEAREST_MIPMAP_NEAREST
#define P_GL_NEAREST_MIPMAP_NEAREST 0x2700
#endif
/* S3's main loads no glTexSubImage2D: s5_arb loads it (a missing one is a RESULT error
 * line - the checker fails on it) */
GLF(void, glTexSubImage2D, (GLenum_, int, int, int, int, int, GLenum_, GLenum_, const void *))

/* ---- the arrays of H (unit 1, 4 floats per grid vertex) ---------------------------- */

static float h18[NV][4], h28[NV][4], h38[NV][4], h47[NV][4], h60[NV][4], h78[NV][4],
             hinc[NV][4], hnan[NV][4], hzero[NV][4], hgarb[NV][4], hband[NV][4];
static unsigned char refd[NV];          /* referenced by S3's sparse list */

/* a deterministic jitter in [-1, 1] */
static double jit(int k, int salt)
{
   unsigned x = (unsigned) k * 2654435761u + (unsigned) salt * 40503u + 12345u;
   x ^= x >> 13;
   x *= 0x5bd1e995u;
   x ^= x >> 15;
   return (double) (x & 0xffffu) / 32767.5 - 1.0;
}

/* coherent H: tilt th (degrees) from +Z at azimuth 35 degrees, each vertex within 1.5
 * degrees of it, lengths 0.7 to 1.3 */
static void hdir(float (*h)[4], double th)
{
   int k;
   for (k = 0; k < NV; k++) {
      const double t = (th + 1.5 * jit(k, 1)) * 3.14159265358979 / 180.0;
      const double p = (35.0 + 1.5 * jit(k, 2) / (sin(t) + 0.05)) * 3.14159265358979 / 180.0;
      const double l = 1.0 + 0.3 * jit(k, 3);
      h[k][0] = (float) (l * sin(t) * cos(p));
      h[k][1] = (float) (l * sin(t) * sin(p));
      h[k][2] = (float) (l * cos(t));
      h[k][3] = 1.0f;
   }
}

static void build5(void)
{
   int k;
   hdir(h18, 18.0);
   hdir(h28, 28.0);
   hdir(h38, 38.0);
   hdir(h47, 47.0);
   hdir(h60, 60.0);
   hdir(h78, 78.0);
   for (k = 0; k < NV; k++) {
      /* incoherent: tilts 0 to 50 degrees at every azimuth */
      const double t = 25.0 * (1.0 + jit(k, 4)) * 3.14159265358979 / 180.0;
      const double p = 3.14159265358979 * jit(k, 5);
      hinc[k][0] = (float) (sin(t) * cos(p));
      hinc[k][1] = (float) (sin(t) * sin(p));
      hinc[k][2] = (float) cos(t);
      hinc[k][3] = 1.0f;
   }
   for (k = 0; k < nsparse; k++)
      refd[sparse[k]] = 1;
   memcpy(hnan, h78, sizeof(hnan));
   memcpy(hzero, h78, sizeof(hzero));
   memcpy(hgarb, h18, sizeof(hgarb));
   memcpy(hband, h78, sizeof(hband));
   /* r_band: one referenced H at a vertex no H0 sample reads (positions k count / 32 of
    * the list, fxnvratio.h fxnvr_mean), tilted 42.3 degrees at H's azimuth: 35.7 degrees
    * from h78's direction, so H0 is h78's and the H sits inside the cull's margin */
   {
      static unsigned char samp[NV];
      int q;
      for (k = 0; k < 32 && k < nsparse; k++)
         samp[sparse[nsparse <= 32 ? k : (int) (((long long) k * nsparse) / 32)]] = 1;
      for (q = 0; q < nsparse && samp[sparse[q]]; q++)
         ;
      if (q < nsparse) {
         const double t = 42.3 * 3.14159265358979 / 180.0, p = 35.0 * 3.14159265358979 / 180.0;
         hband[sparse[q]][0] = (float) (sin(t) * cos(p));
         hband[sparse[q]][1] = (float) (sin(t) * sin(p));
         hband[sparse[q]][2] = (float) cos(t);
      }
   }
   /* one referenced H: NaN, zero */
   {
      volatile float z = 0.0f;
      hnan[sparse[7]][0] = z / z;
   }
   hzero[sparse[7]][0] = hzero[sparse[7]][1] = hzero[sparse[7]][2] = 0.0f;
   /* every slot the list does not reference: garbage a slot sample would read */
   for (k = 0; k < NV; k++)
      if (!refd[k]) {
         hgarb[k][0] = 37.0f;
         hgarb[k][1] = -52.0f;
         hgarb[k][2] = -19.0f;
      }
}

static void out_hv5(const char *name, float (*h)[4])
{
   int k;
   printf("HV %s %d", name, NV);
   for (k = 0; k < NV; k++)
      printf(" %.9g,%.9g,%.9g,%.9g", h[k][0], h[k][1], h[k][2], h[k][3]);
   putchar('\n');
}

/* ---- the maps (unit 0): paletted 16 x 16, their palettes their own -------------------- */

#define MW 16
static unsigned char palA[256 * 4], palB[256 * 4];
static unsigned char idxA[MW * MW], idxA255[MW * MW], idxB[MW * MW], idxS[MW * MW],
                     idxAsub[MW * MW], blk255[4 * 4];
static unsigned tx_mA, tx_mB, tx_mA255, tx_mAmip, tx_mR, tx_mS;

/* the normal of tilt t, azimuth a (degrees) as an RGBA texel (DOOM 3's encoding) */
static void nrm(unsigned char *p, double t, double a)
{
   const double r = 3.14159265358979 / 180.0;
   const double n[3] = { sin(t * r) * cos(a * r), sin(t * r) * sin(a * r), cos(t * r) };
   int c;
   for (c = 0; c < 3; c++) {
      double v = floor(127.5 * n[c] + 128.0);
      p[c] = (unsigned char) (v < 0.0 ? 0.0 : v > 255.0 ? 255.0 : v);
   }
   p[3] = 255;
}

/* entries 0-7 tilted tilt[i] at azimuth az (az < 0: 45 i degrees), 254 and 255 tilted 70
 * degrees toward H's azimuth (35: they light an H at 78 degrees), the rest flat */
static void make_pal5(unsigned char *pal, const double *tilt, double az)
{
   int i;
   for (i = 0; i < 256; i++)
      nrm(pal + 4 * i, 0.0, 0.0);
   for (i = 0; i < 8; i++)
      nrm(pal + 4 * i, tilt[i], az < 0.0 ? 45.0 * i : az);
   nrm(pal + 4 * 254, 70.0, 35.0);
   nrm(pal + 4 * 255, 70.0, 35.0);
}

static void tex_ci8(unsigned *t, const unsigned char *pal, const unsigned char *l0, int mip)
{
   int l;
   p_glGenTextures(1, t);
   p_glBindTexture(P_GL_TEXTURE_2D, *t);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MIN_FILTER,
                     mip ? P_GL_NEAREST_MIPMAP_NEAREST : P_GL_NEAREST);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MAG_FILTER, P_GL_NEAREST);
   p_glColorTableEXT(P_GL_TEXTURE_2D, P_GL_RGBA, 256, P_GL_RGBA, P_GL_UNSIGNED_BYTE, pal);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, P_GL_COLOR_INDEX8, MW, MW, 0, P_GL_COLOR_INDEX,
                  P_GL_UNSIGNED_BYTE, l0);
   for (l = 1; mip && l <= 4; l++)
      p_glTexImage2D(P_GL_TEXTURE_2D, l, P_GL_COLOR_INDEX8, MW >> l, MW >> l, 0,
                     P_GL_COLOR_INDEX, P_GL_UNSIGNED_BYTE, idxS);
}

static void out_map(const char *name, const unsigned char *pal, const unsigned char *l0, int mip)
{
   int i, l;
   printf("MAP5 %s P %d %d %d", name, MW, MW, mip ? 5 : 1);
   for (i = 0; i < 256; i++) {
      const unsigned char *p = pal + 4 * i;
      printf(" %08x", ((unsigned) p[3] << 24) | ((unsigned) p[0] << 16) | ((unsigned) p[1] << 8)
             | (unsigned) p[2]);
   }
   putchar('\n');
   for (l = 0; l < (mip ? 5 : 1); l++) {
      printf("MAPL %s %d %d %d ", name, l, MW >> l, MW >> l);
      hex(l ? idxS : l0, (MW >> l) * (MW >> l));
      putchar('\n');
   }
}

static void make_maps5(void)
{
   static const double ta[8] = { 0.0, 3.0, 5.0, 7.0, 9.0, 10.0, 6.0, 2.0 };
   /* mB: tilts toward H's azimuth (35 degrees), so the 38-60 degree cases light texels */
   static const double tb[8] = { 0.0, 10.0, 20.0, 30.0, 40.0, 50.0, 45.0, 55.0 };
   int i, j;
   make_pal5(palA, ta, -1.0);
   make_pal5(palB, tb, 35.0);
   for (j = 0; j < MW; j++)
      for (i = 0; i < MW; i++) {
         idxA[j * MW + i] = (unsigned char) ((i + 3 * j) % 8);
         idxB[j * MW + i] = (unsigned char) ((i + 5 * j) % 8);
         idxA255[j * MW + i] = (i * 7 + j * 5) % 13 == 0 ? 255 : idxA[j * MW + i];
         idxS[j * MW + i] = 254;
         /* r_sub1's map: mA with its top-left 4 x 4 texels index 255 (glTexSubImage2D) */
         idxAsub[j * MW + i] = i < 4 && j < 4 ? 255 : idxA[j * MW + i];
      }
   memset(blk255, 255, sizeof(blk255));
   tex_ci8(&tx_mA, palA, idxA, 0);
   tex_ci8(&tx_mB, palB, idxB, 0);
   tex_ci8(&tx_mA255, palA, idxA255, 0);
   tex_ci8(&tx_mAmip, palA, idxA, 1);
   tex_ci8(&tx_mR, palA, idxA, 0);
   tex_ci8(&tx_mS, palA, idxA, 0);
}

/* ---- the draws ---------------------------------------------------------------------- */

/* P4: unit 0 the map, unit 1 the normalisation cube over H (4 floats, packed) */
/* P4 over map and h: one draw (the case name), or two in the same state (again: the second
 * draw's case - nothing between the two, so its G table is kept, not sent again) */
static void p5_p4x(const char *name, const char *again, unsigned map, float (*h)[4])
{
   reset_units();
   state(1, P_GL_DST_ALPHA, P_GL_SRC_ALPHA, 0, 1);
   u2d(0, map);
   unit(1);
   p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, tx_ncube);
   p_glEnable(P_GL_TEXTURE_CUBE_MAP);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   client_tc(4, 0, h);
   unit(0);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   prog_P4();
   p_glEnable(NV_REGISTER_COMBINERS);
   case_begin();
   DRAWS();
   case_end(name, 1);
   if (again) {
      case_begin();
      DRAWS();
      case_end(again, 1);
   }
   p_glDisable(NV_REGISTER_COMBINERS);
}

static void p5_p4(const char *name, unsigned map, float (*h)[4])
{
   p5_p4x(name, NULL, map, h);
}

/* P5 (S3's p3_draw, PRIMARY_COLOR modulate) over the first n indices of the list */
static void p5_c(const char *name, int n)
{
   reset_units();
   state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0);
   u2d(0, tx_diff);
   u2d(1, tx_light);
   client_colors(1);
   prog_P3(0, C1_D);
   p_glEnable(NV_REGISTER_COMBINERS);
   case_begin();
   p_glDrawElements(P_GL_TRIANGLES, n, P_GL_UNSIGNED_INT, sparse);
   case_end(name, 1);
   p_glDisable(NV_REGISTER_COMBINERS);
   client_colors(0);
}

static void s5_cases(void)
{
   /* the maps' own palettes; any skip a ratio-mode cull of S3's cases left armed ends */
   p_glDisable(P_GL_SHARED_TEXTURE_PALETTE);
   p_glClear(P_GL_COLOR_BUFFER_BIT);
   p5_p4x("r_l0", "r_keep", tx_mA, h18);   /* r_keep: r_l0's draw again, its G kept */
   p5_p4("r_l1", tx_mA, h28);
   p5_p4("r_l2", tx_mB, h38);
   p5_p4("r_l3", tx_mB, h47);
   p5_p4("r_x4", tx_mB, h60);
   p5_p4("r_far", tx_mA255, h78);
   p5_p4("r_mip", tx_mAmip, h78);
   p5_p4("r_inc", tx_mA, hinc);
   p5_p4("r_flat", tx_flat, h18);
   p5_p4("r_flat78", tx_flat, h78);
   p5_p4("r_unpal", tx_nmap, h18);
   p5_p4("r_unpal78", tx_nmap, h78);
   p5_p4("r_nan", tx_mA, hnan);
   p5_p4("r_zero", tx_mA, hzero);
   p5_p4("r_garb", tx_mA, hgarb);
   p5_p4("r_farB", tx_mB, h78);
   p5_p4("r_band", tx_mA, hband);
   /* the cull and the partner skip */
   p5_p4("r_cull", tx_mA, h78);
   p5_c("k_p5", nsparse);
   p5_c("k_p5b", nsparse);
   p5_c("k_p5o", nsparse - 6);
   p5_p4("k_aw", tx_mA, h18);
   p5_c("k_p5a", nsparse);
   p5_p4("r_cull2", tx_mA, h78);
   p_glClear(P_GL_COLOR_BUFFER_BIT);
   p5_c("k_p5c", nsparse);
   /* a texture decided once, then given new texels: decided again (glTexImage2D, then
    * glTexSubImage2D: index 255, which lights an H at 78 degrees) */
   p5_p4("r_resp0", tx_mR, h78);
   p_glBindTexture(P_GL_TEXTURE_2D, tx_mR);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, P_GL_COLOR_INDEX8, MW, MW, 0, P_GL_COLOR_INDEX,
                  P_GL_UNSIGNED_BYTE, idxA255);
   p5_p4("r_resp1", tx_mR, h78);
   p5_p4("r_sub0", tx_mS, h78);
   p_glBindTexture(P_GL_TEXTURE_2D, tx_mS);
   if (p_glTexSubImage2D)
      p_glTexSubImage2D(P_GL_TEXTURE_2D, 0, 0, 0, 4, 4, P_GL_COLOR_INDEX, P_GL_UNSIGNED_BYTE,
                        blk255);
   p5_p4("r_sub1", tx_mS, h78);
   p_glEnable(P_GL_SHARED_TEXTURE_PALETTE);
   reset_units();
}

/* NV10S3_ARB: S5's inputs (every arm; no draw) */
static void s5_arb(void)
{
   int k;
   LOAD(glTexSubImage2D);
   build5();
   out_hv5("h18", h18);
   out_hv5("h28", h28);
   out_hv5("h38", h38);
   out_hv5("h47", h47);
   out_hv5("h60", h60);
   out_hv5("h78", h78);
   out_hv5("hinc", hinc);
   out_hv5("hnan", hnan);
   out_hv5("hzero", hzero);
   out_hv5("hgarb", hgarb);
   out_hv5("hband", hband);
   printf("SPARSE %d", nsparse);
   for (k = 0; k < nsparse; k++)
      printf(" %u", sparse[k]);
   putchar('\n');
   make_maps5();
   out_map("mA", palA, idxA, 0);
   out_map("mB", palB, idxB, 0);
   out_map("mA255", palA, idxA255, 0);
   out_map("mAmip", palA, idxA, 1);
   out_map("mAsub", palA, idxAsub, 0);
   printf("MAP5 flat F 8 8 1\nMAP5 nmap O 8 4 1\n");
   fflush(stdout);
}

/* NV10S3_THEN: S5's cases under combiners (--nv, the extension advertised) */
static void s5_nv(int nv)
{
   if (nv)
      s5_cases();
   fflush(stdout);
}
