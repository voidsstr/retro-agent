/* nv10s3_probe.c - drive our OpenGL ICD (LoadLibrary'd by path) over a
 * RECORDING fake glide3x (tools/glide3rec_gen.py, patched by
 * tools/nv10s3_wine.sh: palette downloads by content, the colour of every
 * vertex of a draw, and which combine call came last on each TMU and on the
 * frame buffer) for ICD 0.1.107-nv10's stage S3 (fork retro3dfx-gl, branch
 * retro3dfx-0107-nv10): P1, A and P3/P5 drawn with programs of their own, P2
 * as 0.1.105's DOT3 pass with a white primary, and the record of the texture
 * palette (voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md,
 * sections 3.2, 5.6 and 7).
 *
 *   nv10s3_probe.exe <icd.dll> [--nv]
 *
 * It is tools/nv10_probe.c (S1's probe, included below with its main renamed:
 * its GL entry points, window, grid and combiner programs) with textures of
 * its own - NEAREST, unmipmapped, each of a size no other has, so the checker
 * tells from a recorded grTexSource which texture a TMU holds - and prints
 * everything the checker (tools/nv10s3_check.py) needs to put the recorded
 * Glide state and the probe's own texels and vertex values through the r04
 * section 4.1 integer model and GL's program through nvref:
 *
 *   TEX <name> <w> <h> <rgba|index> <hex>     every texel as uploaded
 *   PAL <name> <hex>                          a palette (256 RGBA), as uploaded
 *   CUBEC <name> <r> <g> <b>                  a cube of one colour on every face
 *   CUBE <name> <size> <hex>                  a cube's six faces (+X -X +Y -Y +Z -Z)
 *   LV <name> <n> <x,y,z> ...                 a unit-1 vector array (n vertices)
 *   VCOL <hex>                                the colour array (RGBA bytes per vertex)
 *   CONST <name> <r> <g> <b> <a>              a constant colour (%.9g)
 *   CASE <name> nv=<0|1> d0= d1= p0= p1= vh= sh= err=   one draw: the recorder's
 *        draws and palette downloads before and after, its running vertex and
 *        state hashes, the GL error after it
 *
 * Without --nv: the ARB cases only (combiners never enabled) - over this build
 * with RETROGL_NV10 unset or flat and over ICD 0.1.105 they must record the
 * same streams. With --nv where the extension is advertised: the ARB cases
 * (P2's ARB twins among them), then every S3 kind, then the record of the
 * texture palette's sequences (and the ARB twin of their no-light P2), then
 * two state changes the S3 wiring answers (O6: P2 under an environment the
 * board cannot combine; O7: A, the same A sent to S1's rule by a stencil
 * change alone, A again), then the S3 review's (2026-12-23): O8, a P3 whose
 * unit-0 texture is paletted, after a DOT3 table and after A's (the global
 * palette goes back: design 5.6 skips the restore for A alone), and O9, P1
 * and A under a moved modelview, then P2 under the first one again (for the
 * RETROGL_TNL_REUSE arms: a reuse across a kind change, and a miss on a new
 * transform). P2's constant cubes include two where section 4.2's vertex-mode
 * ratio clamps (cg: a flat term under 32; cb: normals lit more than twice as
 * strongly as the flat one). Our own code (MIT, as the ICD). */
#define main nv10_probe_s1_main
#include "nv10_probe.c"
#undef main

#define P_GL_SHARED_TEXTURE_PALETTE 0x81FB
#define P_GL_NEAREST                0x2600

typedef void (__cdecl *PFN_PALS)(unsigned long *, unsigned long *);
static PFN_PALS report_pals;

/* ---- output -------------------------------------------------------------------- */

static void hex(const unsigned char *b, int n)
{
   static const char d[] = "0123456789abcdef";
   int i;
   for (i = 0; i < n; i++) {
      putchar(d[b[i] >> 4]);
      putchar(d[b[i] & 15]);
   }
}

static void out_tex(const char *name, int w, int h, int idx, const unsigned char *b)
{
   printf("TEX %s %d %d %s ", name, w, h, idx ? "index" : "rgba");
   hex(b, w * h * (idx ? 1 : 4));
   putchar('\n');
}

static void out_pal(const char *name, const unsigned char *p)
{
   printf("PAL %s ", name);
   hex(p, 256 * 4);
   putchar('\n');
}

static void out_const(const char *name, const float c[4])
{
   printf("CONST %s %.9g %.9g %.9g %.9g\n", name, c[0], c[1], c[2], c[3]);
}

/* ---- the textures ---------------------------------------------------------------- */

static unsigned char t_fall[16 * 16 * 4], t_flat[8 * 8 * 4], t_nmap[8 * 4 * 4],
                     t_diff[64 * 64 * 4], t_light[16 * 8 * 4], t_spec[32 * 8 * 4],
                     t_nidx_s[32 * 32], t_nidx_o[32 * 16], spal[256 * 4], opal[256 * 4];
#define CN 16                          /* the normalisation cube's face size */
static unsigned char c_norm[6][CN * CN * 4];
static unsigned tx_fall, tx_flat, tx_nmap, tx_diff, tx_light, tx_spec, tx_bump_s, tx_bump_o;
/* constant cubes: one colour on every face (DOOM 3's 2x2 ambient cube) */
enum { CK_P, CK_F, CK_0, CK_1, CK_G, CK_B, CK_N };
static const unsigned char ck_rgb[CK_N][3] = {
   { 151, 79, 239 },                  /* P: the P2 accuracy light, ~(0.18, -0.38, 0.88) */
   { 128, 128, 255 },                 /* F: the flat key (+Z, the flat normal's own light) */
   { 200, 90, 220 },                  /* K0: a key the sequences start from */
   { 90, 170, 230 },                  /* K1 */
   /* the S3 review (2026-12-23): where section 4.2's vertex-mode ratio clamps */
   { 250, 128, 140 },                 /* G: grazing, the flat term 26 (under the floor 32) */
   { 250, 140, 150 } };               /* B: the flat term 46, 88 of spal's 256 normals lit
                                       * more than twice as strongly (the ratio clamps at 2) */
static const char *const ck_name[CK_N] = { "cp", "cf", "c0", "c1", "cg", "cb" };
static unsigned tx_ccube[CK_N], tx_ncube;

/* light vector arrays (unit 1, 3 floats per vertex, client memory) */
static float lv_const[NV][3], lv_var[NV][3], lv_inc[NV][3], lv_zero[NV][3];

static unsigned prng = 0x6b8b4567u;
static unsigned rnd32(void)
{
   prng ^= prng << 13;
   prng ^= prng >> 17;
   prng ^= prng << 5;
   return prng;
}

/* a unit normal facing +Z as DOOM 3 stores one: 128 + 127 n, rounded */
static void rnd_normal(unsigned char *o)
{
   float n[3], l;
   int k;
   do {
      for (k = 0; k < 3; k++)
         n[k] = (float) ((int) (rnd32() & 0xffff) - 32768) / 32768.0f;
      l = (float) sqrt((double) (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]));
   } while (l < 0.1f || l > 1.0f);
   if (n[2] < 0.0f)
      n[2] = -n[2];
   for (k = 0; k < 3; k++)
      o[k] = (unsigned char) (128.0f + 127.0f * n[k] / l + 0.5f);
   o[3] = 255;
}

/* 256 normals: a few fixed (flat, the axes, grazing, the corners), the rest
 * random unit normals, one in eight any byte triple */
static void make_pal(unsigned char *p, unsigned seed)
{
   static const unsigned char fixed[][3] = { { 128, 128, 255 }, { 255, 128, 128 },
      { 0, 128, 255 }, { 128, 255, 128 }, { 128, 0, 255 }, { 128, 128, 0 }, { 0, 0, 0 },
      { 255, 255, 255 }, { 128, 128, 128 }, { 1, 1, 255 } };
   int i;
   prng = seed;
   for (i = 0; i < 256; i++) {
      unsigned char *e = p + 4 * i;
      if (i < (int) (sizeof(fixed) / sizeof(fixed[0]))) {
         e[0] = fixed[i][0]; e[1] = fixed[i][1]; e[2] = fixed[i][2];
      }
      else if ((i & 7) == 7) {
         unsigned r = rnd32();
         e[0] = (unsigned char) r; e[1] = (unsigned char) (r >> 8); e[2] = (unsigned char) (r >> 16);
      }
      else
         rnd_normal(e);
      e[3] = 255;
   }
}

/* GL's cube face (+X -X +Y -Y +Z -Z) texel (i, j) centre's direction (the
 * ARB_texture_cube_map table, inverted) */
static void face_dir(int f, int i, int j, int size, float d[3])
{
   float sc = 2.0f * ((float) i + 0.5f) / (float) size - 1.0f;
   float tc = 2.0f * ((float) j + 0.5f) / (float) size - 1.0f;
   switch (f) {
   case 0: d[0] = 1.0f; d[1] = -tc; d[2] = -sc; break;
   case 1: d[0] = -1.0f; d[1] = -tc; d[2] = sc; break;
   case 2: d[0] = sc; d[1] = 1.0f; d[2] = tc; break;
   case 3: d[0] = sc; d[1] = -1.0f; d[2] = -tc; break;
   case 4: d[0] = sc; d[1] = -tc; d[2] = 1.0f; break;
   default: d[0] = -sc; d[1] = -tc; d[2] = -1.0f; break;
   }
}

static void build3(void)
{
   int i, k, f, j;
   for (k = 0; k < 16 * 16; k++) {           /* every alpha once */
      t_fall[4 * k + 0] = t_fall[4 * k + 1] = t_fall[4 * k + 2] = 255;
      t_fall[4 * k + 3] = (unsigned char) k;
   }
   for (k = 0; k < 8 * 8; k++) {
      t_flat[4 * k + 0] = 128; t_flat[4 * k + 1] = 128; t_flat[4 * k + 2] = 255;
      t_flat[4 * k + 3] = 255;
   }
   prng = 0x1234567u;
   for (k = 0; k < 8 * 4; k++)
      rnd_normal(t_nmap + 4 * k);
   prng = 0x2468aceu;
   for (k = 0; k < 64 * 64; k++) {
      unsigned r = rnd32();
      t_diff[4 * k + 0] = (unsigned char) r;
      t_diff[4 * k + 1] = (unsigned char) (r >> 8);
      t_diff[4 * k + 2] = (unsigned char) (r >> 16);
      t_diff[4 * k + 3] = 255;
      if (k < 256) {                         /* each channel takes every value too */
         t_diff[4 * k + 0] = (unsigned char) k;
         t_diff[4 * k + 1] = (unsigned char) (255 - k);
         t_diff[4 * k + 2] = (unsigned char) (k * 7);
      }
   }
   for (k = 0; k < 16 * 8; k++) {
      unsigned r = rnd32();
      t_light[4 * k + 0] = (unsigned char) (r | 0x80);   /* a light: mostly bright */
      t_light[4 * k + 1] = (unsigned char) (r >> 8);
      t_light[4 * k + 2] = (unsigned char) (r >> 16);
      t_light[4 * k + 3] = 255;
   }
   t_light[0] = t_light[1] = t_light[2] = 255;          /* white, and black */
   t_light[4] = t_light[5] = t_light[6] = 0;
   for (k = 0; k < 32 * 8; k++) {
      unsigned r = rnd32();
      t_spec[4 * k + 0] = (unsigned char) r;
      t_spec[4 * k + 1] = (unsigned char) (r >> 8);
      t_spec[4 * k + 2] = (unsigned char) (r >> 16);
      t_spec[4 * k + 3] = (unsigned char) (r >> 24);
   }
   for (k = 0; k < 32 * 32; k++)               /* every index, four times */
      t_nidx_s[k] = (unsigned char) ((k * 37 + 11) & 255);
   for (k = 0; k < 32 * 16; k++)
      t_nidx_o[k] = (unsigned char) ((k * 101 + 3) & 255);
   make_pal(spal, 0x9e3779b9u);
   make_pal(opal, 0x7f4a7c15u);
   for (f = 0; f < 6; f++)
      for (j = 0; j < CN; j++)
         for (i = 0; i < CN; i++) {
            float d[3], l;
            unsigned char *o = c_norm[f] + 4 * (j * CN + i);
            face_dir(f, i, j, CN, d);
            l = (float) sqrt((double) (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]));
            for (k = 0; k < 3; k++)
               o[k] = (unsigned char) (128.0f + 127.0f * d[k] / l + 0.5f);
            o[3] = 255;
         }
   for (k = 0; k < NV; k++) {
      lv_const[k][0] = 0.3f; lv_const[k][1] = -0.4f; lv_const[k][2] = 0.85f;
      lv_var[k][0] = lvec[k][0]; lv_var[k][1] = lvec[k][1]; lv_var[k][2] = lvec[k][2];
      lv_inc[k][0] = (k & 1) ? -1.0f : 1.0f;   /* opposite in turn: their mean is short */
      lv_inc[k][1] = 0.05f * (float) (k % 7);
      lv_inc[k][2] = 0.1f;
      lv_zero[k][0] = lv_zero[k][1] = lv_zero[k][2] = 0.0f;
   }
}

static void tex_rgba(unsigned *t, int w, int h, const unsigned char *pix)
{
   p_glGenTextures(1, t);
   p_glBindTexture(P_GL_TEXTURE_2D, *t);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MIN_FILTER, P_GL_NEAREST);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MAG_FILTER, P_GL_NEAREST);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_WRAP_S, P_GL_CLAMP);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_WRAP_T, P_GL_CLAMP);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, P_GL_RGBA, w, h, 0, P_GL_RGBA, P_GL_UNSIGNED_BYTE, pix);
}

static void tex_index(unsigned *t, int w, int h, const unsigned char *idx, const unsigned char *pal)
{
   p_glGenTextures(1, t);
   p_glBindTexture(P_GL_TEXTURE_2D, *t);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MIN_FILTER, P_GL_NEAREST);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MAG_FILTER, P_GL_NEAREST);
   if (pal)
      p_glColorTableEXT(P_GL_TEXTURE_2D, P_GL_RGBA, 256, P_GL_RGBA, P_GL_UNSIGNED_BYTE, pal);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, P_GL_COLOR_INDEX8, w, h, 0, P_GL_COLOR_INDEX,
                  P_GL_UNSIGNED_BYTE, idx);
}

static void mk_cube(unsigned *t, int size, const unsigned char *faces[6])
{
   int f;
   p_glGenTextures(1, t);
   p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, *t);
   p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MIN_FILTER, P_GL_NEAREST);
   p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MAG_FILTER, P_GL_NEAREST);
   for (f = 0; f < 6; f++)
      p_glTexImage2D(P_GL_CUBE_POSITIVE_X + f, 0, P_GL_RGBA, size, size, 0, P_GL_RGBA,
                     P_GL_UNSIGNED_BYTE, faces[f]);
}

/* the shared palette: uploaded (the ICD downloads it, and forgets its DOT3
 * table record) and enabled */
static void shared_palette(void)
{
   p_glColorTableEXT(P_GL_SHARED_TEXTURE_PALETTE, P_GL_RGBA, 256, P_GL_RGBA, P_GL_UNSIGNED_BYTE,
                     spal);
   p_glEnable(P_GL_SHARED_TEXTURE_PALETTE);
}

static void make_textures3(void)
{
   static unsigned char cface[CK_N][2 * 2 * 4];
   const unsigned char *faces[6];
   int k, f, i;
   tex_rgba(&tx_fall, 16, 16, t_fall);
   tex_rgba(&tx_flat, 8, 8, t_flat);
   tex_rgba(&tx_nmap, 8, 4, t_nmap);
   tex_rgba(&tx_diff, 64, 64, t_diff);
   tex_rgba(&tx_light, 16, 8, t_light);
   tex_rgba(&tx_spec, 32, 8, t_spec);
   tex_index(&tx_bump_s, 32, 32, t_nidx_s, NULL);      /* read through the shared palette */
   tex_index(&tx_bump_o, 32, 16, t_nidx_o, opal);      /* its own palette */
   for (k = 0; k < CK_N; k++) {
      for (i = 0; i < 4; i++) {
         cface[k][4 * i + 0] = ck_rgb[k][0];
         cface[k][4 * i + 1] = ck_rgb[k][1];
         cface[k][4 * i + 2] = ck_rgb[k][2];
         cface[k][4 * i + 3] = 255;
      }
      for (f = 0; f < 6; f++)
         faces[f] = cface[k];
      mk_cube(&tx_ccube[k], 2, faces);
   }
   for (f = 0; f < 6; f++)
      faces[f] = c_norm[f];
   mk_cube(&tx_ncube, CN, faces);
   out_tex("fall", 16, 16, 0, t_fall);
   out_tex("flat", 8, 8, 0, t_flat);
   out_tex("nmap", 8, 4, 0, t_nmap);
   out_tex("diff", 64, 64, 0, t_diff);
   out_tex("light", 16, 8, 0, t_light);
   out_tex("spec", 32, 8, 0, t_spec);
   out_tex("bumps", 32, 32, 1, t_nidx_s);
   out_tex("bumpo", 32, 16, 1, t_nidx_o);
   out_pal("spal", spal);
   out_pal("opal", opal);
   for (k = 0; k < CK_N; k++)
      printf("CUBEC %s %d %d %d\n", ck_name[k], ck_rgb[k][0], ck_rgb[k][1], ck_rgb[k][2]);
   printf("CUBE norm %d ", CN);
   for (f = 0; f < 6; f++)
      hex(c_norm[f], CN * CN * 4);
   putchar('\n');
}

static void out_lv(const char *name, float (*lv)[3])
{
   int k;
   printf("LV %s %d", name, NV);
   for (k = 0; k < NV; k++)
      printf(" %.9g,%.9g,%.9g", lv[k][0], lv[k][1], lv[k][2]);
   putchar('\n');
}

/* ---- a case: one draw and what the recorder saw ------------------------------------ */

static void counts(unsigned long *nd, unsigned long *np)
{
   unsigned long long h, sh;
   unsigned long nv, nc, n2 = 0, n3 = 0;
   p_glFinish();
   report(&h, &nv, &nc);
   *nd = 0;
   report_state(&sh, nd);
   if (report_pals)
      report_pals(&n2, &n3);
   *np = n2 + n3;
}

static unsigned long cd0, cp0;
static void case_begin(void)
{
   p_glGetError();
   counts(&cd0, &cp0);
}

static void case_end(const char *name, int nv)
{
   unsigned long long h, sh = 0;
   unsigned long vn, vc, nd = 0, np, n2 = 0, n3 = 0;
   unsigned e = p_glGetError();
   p_glFinish();
   report(&h, &vn, &vc);
   report_state(&sh, &nd);
   if (report_pals)
      report_pals(&n2, &n3);
   np = n2 + n3;
   printf("CASE %s nv=%d d0=%lu d1=%lu p0=%lu p1=%lu vh=%016llx sh=%016llx err=%x\n", name, nv,
          cd0, nd, cp0, np, h, sh, e);
   fflush(stdout);
}

#define DRAWS() p_glDrawElements(P_GL_TRIANGLES, nsparse, P_GL_UNSIGNED_INT, sparse)

static void reset_units(void)
{
   int u;
   for (u = 1; u >= 0; u--) {
      unit(u);
      p_glDisable(P_GL_TEXTURE_2D);
      p_glDisable(P_GL_TEXTURE_CUBE_MAP);
      p_glDisable(P_GL_TEXTURE_GEN_S);
      p_glDisable(P_GL_TEXTURE_GEN_T);
      p_glDisable(P_GL_TEXTURE_GEN_Q);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
      p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
   }
   client_colors(0);
}

/* unit u: a 2D texture over the grid's st */
static void u2d(int u, unsigned t)
{
   unit_2d_st(u, t);
}

/* unit 1: a cube over a client vector array; DOT3_RGBA of it and PREVIOUS
 * (the ARB bump pass) when arb */
static void u1cube(unsigned cube, float (*lv)[3], int arb)
{
   unit(1);
   p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, cube);
   p_glEnable(P_GL_TEXTURE_CUBE_MAP);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   client_tc(3, 12, lv);
   if (arb) {
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_COMBINE);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_DOT3_RGBA);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE0_RGB, P_GL_TEXTURE);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_SRC_COLOR);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE1_RGB, P_GL_PREVIOUS);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_SRC_COLOR);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 1);
   }
   else
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   unit(0);
}

/* the primary colour of every NV case: neither white nor opaque - a program
 * that reads it where its kind does not is seen */
static const float PRI[4] = { 0.145098039f, 0.788235294f, 0.352941176f, 0.301960784f };

/* the P2 pass (combiners: nv; the ARB twin otherwise, white primary) */
static void p2_draw(const char *name, int nv, unsigned bump, unsigned cube, float (*lv)[3])
{
   reset_units();
   state(1, P_GL_DST_ALPHA, P_GL_ZERO, 0, 1);
   u2d(0, bump);
   u1cube(cube, lv, !nv);
   if (nv) {
      p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
      prog_P2();
      p_glEnable(NV_REGISTER_COMBINERS);
   }
   else
      p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
   case_begin();
   DRAWS();
   case_end(name, nv);
   if (nv)
      p_glDisable(NV_REGISTER_COMBINERS);
}

/* the A pass: unit 0 the bump map, unit 1 the falloff; c0 the ambient vector */
static void a_draw(const char *name, unsigned bump, const float c0[4])
{
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   u2d(0, bump);
   u2d(1, tx_fall);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   prog_A();
   nv_CPfv(NV_CONSTANT_COLOR0, c0);        /* after prog_A, which sets DOOM 3's */
   p_glEnable(NV_REGISTER_COMBINERS);
   case_begin();
   DRAWS();
   case_end(name, 1);
   p_glDisable(NV_REGISTER_COMBINERS);
}

static void p1_draw(const char *name)
{
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   u2d(0, tx_fall);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   prog_P1();
   p_glEnable(NV_REGISTER_COMBINERS);
   case_begin();
   DRAWS();
   case_end(name, 1);
   p_glDisable(NV_REGISTER_COMBINERS);
}

/* P3 (vc 0 modulate, 1 inverse, 2 ignore) / P5: unit 0 t0, unit 1 the light */
static void p3_draw(const char *name, int vc, unsigned t0, const float c1[4])
{
   reset_units();
   state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0);
   u2d(0, t0);
   u2d(1, tx_light);
   if (vc != 2)
      client_colors(1);
   else
      p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   prog_P3(vc, c1);
   p_glEnable(NV_REGISTER_COMBINERS);
   case_begin();
   DRAWS();
   case_end(name, 1);
   p_glDisable(NV_REGISTER_COMBINERS);
   client_colors(0);
}

static const float C0_D3[4] = { 0.5f, 0.115f, 0.8925f, 1.0f };   /* DOOM 3's (S1's prog_A) */
static const float C0_2[4] = { 0.9f, 0.2f, 0.4f, 1.0f };
static const float C1_D[4] = { 0.8f, 0.6f, 0.4f, 1.0f };         /* S1's diffuse stage colour */
static const float C1_S[4] = { 0.3f, 0.3f, 0.5f, 1.0f };         /* S1's specular one */

/* ---- the ARB cases (both modes; never a combiner call) ------------------------------- */

static void arb_cases(void)
{
   /* P2's ARB twins: the DOT3 pass over the shared palette */
   p2_draw("p2c_arb", 0, tx_bump_s, tx_ccube[CK_P], lv_const);
   p2_draw("p2f_arb", 0, tx_bump_s, tx_ccube[CK_F], lv_const);
   p2_draw("p2n1_arb", 0, tx_bump_s, tx_ncube, lv_const);
   p2_draw("p2nv_arb", 0, tx_bump_s, tx_ncube, lv_var);
   p2_draw("p2inc_arb", 0, tx_bump_s, tx_ncube, lv_inc);
   p2_draw("p2g_arb", 0, tx_bump_s, tx_ccube[CK_G], lv_const);   /* the S3 review */
   p2_draw("p2b_arb", 0, tx_bump_s, tx_ccube[CK_B], lv_const);
   /* a paletted texture after a DOT3 draw: the shared palette goes back */
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   u2d(0, tx_bump_s);
   p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
   case_begin();
   DRAWS();
   case_end("pal_after_dot3", 0);
   /* two textures, MODULATE (the double-TMU setup) */
   reset_units();
   state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0);
   u2d(0, tx_diff);
   u2d(1, tx_light);
   client_colors(1);
   case_begin();
   DRAWS();
   case_end("two_tex", 0);
   /* one texture */
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   u2d(0, tx_fall);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   case_begin();
   DRAWS();
   case_end("one_tex", 0);
   /* its own palette, the shared one off */
   reset_units();
   p_glDisable(P_GL_SHARED_TEXTURE_PALETTE);
   u2d(0, tx_bump_o);
   case_begin();
   DRAWS();
   case_end("own_pal", 0);
   p_glEnable(P_GL_SHARED_TEXTURE_PALETTE);
   reset_units();
}

/* ---- the S3 kinds ------------------------------------------------------------------- */

static void nv_cases(void)
{
   p1_draw("p1");
   a_draw("a_pal", tx_bump_s, C0_D3);
   a_draw("a_pal_again", tx_bump_s, C0_D3);           /* the same light: A's table kept */
   a_draw("a_pal2", tx_bump_s, C0_2);
   a_draw("a_flat", tx_flat, C0_D3);
   a_draw("a_nmap", tx_nmap, C0_D3);
   p_glDisable(P_GL_SHARED_TEXTURE_PALETTE);
   a_draw("a_own", tx_bump_o, C0_D3);
   p_glEnable(P_GL_SHARED_TEXTURE_PALETTE);
   p3_draw("p3m", 0, tx_diff, C1_D);
   p3_draw("p3i", 1, tx_diff, C1_D);
   p3_draw("p3g", 2, tx_diff, C1_D);
   p3_draw("p5", 0, tx_spec, C1_S);
   p2_draw("p2c", 1, tx_bump_s, tx_ccube[CK_P], lv_const);
   p2_draw("p2f", 1, tx_bump_s, tx_ccube[CK_F], lv_const);
   p2_draw("p2n1", 1, tx_bump_s, tx_ncube, lv_const);
   p2_draw("p2nv", 1, tx_bump_s, tx_ncube, lv_var);
   p2_draw("p2inc", 1, tx_bump_s, tx_ncube, lv_inc);
   /* the S3 review: the vertex mode's ratio clamped (section 4.2's model, not GL) */
   p2_draw("p2g", 1, tx_bump_s, tx_ccube[CK_G], lv_const);
   p2_draw("p2b", 1, tx_bump_s, tx_ccube[CK_B], lv_const);
}

/* ---- the record of the texture palette (design 5.6; A stands in for P4) ---------- */

static void owner_cases(void)
{
   /* O1: P2(flat key), A, P2(flat key) from an empty record (the shared
    * palette uploaded again: the ICD forgets its DOT3 table) - three tables,
    * the last P2's */
   shared_palette();
   case_begin();
   case_end("o1_reset", 0);
   p2_draw("o1_p2a", 1, tx_bump_s, tx_ccube[CK_F], lv_const);
   a_draw("o1_a", tx_bump_s, C0_D3);
   p2_draw("o1_p2b", 1, tx_bump_s, tx_ccube[CK_F], lv_const);
   /* O2: P2, P2 with one key (K1, after the flat key) - one table */
   p2_draw("o2_p2a", 1, tx_bump_s, tx_ccube[CK_1], lv_const);
   p2_draw("o2_p2b", 1, tx_bump_s, tx_ccube[CK_1], lv_const);
   /* O3: a P2 with no light after A sends the last DOT3 key (K1) */
   a_draw("o3_a", tx_bump_s, C0_D3);
   p2_draw("o3_p2nol", 1, tx_bump_s, tx_ccube[CK_1], lv_zero);
   /* O4: A after a DOT3 table: A's table, no global-palette restore; again: nothing */
   p2_draw("o4_p2", 1, tx_bump_s, tx_ccube[CK_0], lv_const);
   a_draw("o4_a", tx_bump_s, C0_D3);
   a_draw("o4_a2", tx_bump_s, C0_D3);
   /* O5: O3's no-light P2 as ARB draws it - K1, then no light: the K1 table
    * kept, a white primary (o3_p2nol's twin: a P2 reads no primary colour) */
   p2_draw("o5_k1_arb", 0, tx_bump_s, tx_ccube[CK_1], lv_const);
   p2_draw("o5_nol_arb", 0, tx_bump_s, tx_ccube[CK_1], lv_zero);
}

/* ---- two state changes the S3 wiring answers (2026-12-23, the DLL mutation run) ---- */

#define P_GL_ADD_SIGNED            0x8574
#define P_GL_ONE_MINUS_SRC_COLOR   0x0301

/* O6: P2 whose unit 1 has an environment the board cannot combine (ADD_SIGNED
 * of two ONE_MINUS operands, scaled: fxdoom3.h fxcb_sub_addsigned has no
 * setting). Under combiners the environment is not used, so the draw is p2c's
 * (the same cube, light and bump map): fxdd.c's combine-extension rule is
 * exempt on the combiners (S3), not on an NV state - P2's is FXD3S_DOT3. */
static void p2env_draw(const char *name)
{
   reset_units();
   state(1, P_GL_DST_ALPHA, P_GL_ZERO, 0, 1);
   u2d(0, tx_bump_s);
   u1cube(tx_ccube[CK_P], lv_const, 0);
   unit(1);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_COMBINE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_ADD_SIGNED);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE0_RGB, P_GL_TEXTURE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_ONE_MINUS_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE1_RGB, P_GL_PREVIOUS);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_ONE_MINUS_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 2);
   unit(0);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   prog_P2();
   p_glEnable(NV_REGISTER_COMBINERS);
   case_begin();
   DRAWS();
   case_end(name, 1);
   p_glDisable(NV_REGISTER_COMBINERS);
}

/* O7: A, then A under a two-sided stencil (shadow_volume's ops: an alpha write
 * makes the split inexact, fxdoom3.h fxs2_exact, so STENCIL is raised and S1's
 * rule draws it untextured with source alpha 0, FXD3S_NV_ZERO), then A again.
 * Only stencil state changes between the three draws (_NEW_STENCIL, no
 * vertex-setup bit), so the vertices carry the right units only because
 * fxtris.c fxCheckIsInHardware chooses them again (fxvb.c fxnvVertexUnits):
 * A's ST0/ST1, none, A's. A's table is kept throughout (the same light). */
static void units_cases(void)
{
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   u2d(0, tx_bump_s);
   u2d(1, tx_fall);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   prog_A();
   nv_CPfv(NV_CONSTANT_COLOR0, C0_D3);
   p_glEnable(NV_REGISTER_COMBINERS);
   case_begin();
   DRAWS();
   case_end("o7_a", 1);
   p_glEnable(P_GL_STENCIL_TEST);
   p_glEnable(P_GL_STENCIL_TWO_SIDE);
   p_glActiveStencilFaceEXT(P_GL_BACK);
   p_glStencilFunc(P_GL_ALWAYS, 0, 0xff);
   p_glStencilOp(P_GL_KEEP, P_GL_INCR_WRAP, P_GL_KEEP);
   p_glStencilMask(0xff);
   p_glActiveStencilFaceEXT(P_GL_FRONT);
   p_glStencilFunc(P_GL_ALWAYS, 0, 0xff);
   p_glStencilOp(P_GL_KEEP, P_GL_DECR_WRAP, P_GL_KEEP);
   p_glStencilMask(0xff);
   case_begin();
   DRAWS();
   case_end("o7_zero", 1);
   p_glDisable(P_GL_STENCIL_TWO_SIDE);
   p_glDisable(P_GL_STENCIL_TEST);
   case_begin();
   DRAWS();
   case_end("o7_a2", 1);
   p_glDisable(NV_REGISTER_COMBINERS);
}

/* ---- the S3 review (2026-12-23) ------------------------------------------------------ */

/* O8: a P3 whose unit-0 texture is paletted (the bump map, through the shared
 * palette), after a DOT3 table and after A's. Design 5.6 skips the global-
 * palette restore for A alone (fxnvhw.h fxnvh_owns_unit0): P3 keeps 0.1.105's,
 * so each P3 here sends the shared palette back, and reads it. Every other P3
 * and P5 case reads unpaletted textures. */
static void restore_cases(void)
{
   p2_draw("o8_p2", 1, tx_bump_s, tx_ccube[CK_P], lv_const);
   p3_draw("o8_p3pal", 0, tx_bump_s, C1_D);
   a_draw("o8_a", tx_bump_s, C0_D3);
   p3_draw("o8_p3pal2", 0, tx_bump_s, C1_D);
}

/* O9: P1 and A under a modelview moved by 0.25 in x (the grid stays inside the
 * view: no triangle is clipped), then P2 under main's modelview again. With
 * RETROGL_TNL_REUSE (tnl/t_reuse.h) A reuses P1's transformed positions across
 * the kind change, and P1 and P2 each transform afresh: a key that missed the
 * transform would draw one of them where the other was. */
static void reuse_cases(void)
{
   p_glMatrixMode(P_GL_MODELVIEW);
   p_glTranslatef(0.25f, 0.0f, 0.0f);
   p1_draw("o9_p1m");
   a_draw("o9_am", tx_bump_s, C0_D3);
   p_glLoadIdentity();
   p_glTranslatef(0.0f, 0.0f, -2.0f);   /* main's modelview, bit for bit */
   p2_draw("o9_p2", 1, tx_bump_s, tx_ccube[CK_P], lv_const);
}

int main(int argc, char **argv)
{
   WNDCLASSA wc;
   HWND w;
   HDC dc;
   PIXELFORMATDESCRIPTOR pfd;
   PFN_CHOOSE choose;
   PFN_SETPF setpf;
   PFN_CREATE create;
   PFN_MAKECUR makecur;
   PFN_GETPROC wglgp;
   HGLRC ctx;
   HMODULE rec;
   int k, nvarg = 0, nvext, nproc = 0, spext;
   const char *env = getenv("RETROGL_NV10");
   const char *ext;
   void *nvp[13];

   if (argc < 2) {
      fprintf(stderr, "usage: %s icd.dll [--nv]\n", argv[0]);
      return 2;
   }
   for (k = 2; k < argc; k++)
      if (strcmp(argv[k], "--nv") == 0)
         nvarg = 1;
   build();
   build3();
   icd = LoadLibraryA(argv[1]);
   if (!icd) {
      printf("RESULT {\"error\":\"LoadLibrary %lu\"}\n", GetLastError());
      return 1;
   }
   rec = GetModuleHandleA("glide3x.dll");
   report = rec ? (PFN_REPORT) GetProcAddress(rec, "stubrec_report") : NULL;
   report_state = rec ? (PFN_STATE) GetProcAddress(rec, "stubrec_state") : NULL;
   report_pals = rec ? (PFN_PALS) GetProcAddress(rec, "stubrec_pals") : NULL;
   if (!report || !report_state || !report_pals) {
      printf("RESULT {\"error\":\"the recording glide3x.dll (S3's patch) is not the one loaded\"}\n");
      return 1;
   }
   choose = (PFN_CHOOSE) need("wglChoosePixelFormat");
   setpf = (PFN_SETPF) need("wglSetPixelFormat");
   create = (PFN_CREATE) need("wglCreateContext");
   makecur = (PFN_MAKECUR) need("wglMakeCurrent");
   wglgp = (PFN_GETPROC) need("wglGetProcAddress");
   LOAD(glViewport); LOAD(glMatrixMode); LOAD(glLoadIdentity); LOAD(glFrustum);
   LOAD(glTranslatef); LOAD(glRotatef); LOAD(glEnable); LOAD(glDisable); LOAD(glIsEnabled);
   LOAD(glGetError); LOAD(glDepthFunc); LOAD(glDepthMask); LOAD(glBlendFunc);
   LOAD(glColor4f); LOAD(glColorMask); LOAD(glClear);
   LOAD(glEnableClientState); LOAD(glDisableClientState); LOAD(glVertexPointer);
   LOAD(glColorPointer); LOAD(glTexCoordPointer); LOAD(glDrawElements);
   LOAD(glTexCoord2f); LOAD(glFinish); LOAD(glGetString); LOAD(glGenBuffersARB);
   LOAD(glBindBufferARB); LOAD(glBufferDataARB); LOAD(glActiveTextureARB);
   LOAD(glClientActiveTextureARB); LOAD(glGenTextures); LOAD(glBindTexture);
   LOAD(glTexImage2D); LOAD(glTexParameteri); LOAD(glTexEnvi); LOAD(glTexGeni);
   LOAD(glTexGenfv); LOAD(glColorTableEXT); LOAD(glStencilFunc); LOAD(glStencilOp);
   LOAD(glStencilMask); LOAD(glActiveStencilFaceEXT);   /* O7 */
   if (failed)
      return 1;

   memset(&wc, 0, sizeof(wc));
   wc.lpfnWndProc = DefWindowProcA;
   wc.hInstance = GetModuleHandleA(NULL);
   wc.lpszClassName = "nv10s3probe";
   RegisterClassA(&wc);
   w = CreateWindowA("nv10s3probe", "nv10s3probe", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 0, 0, 640,
                     480, NULL, NULL, wc.hInstance, NULL);
   dc = GetDC(w);
   memset(&pfd, 0, sizeof(pfd));
   pfd.nSize = sizeof(pfd);
   pfd.nVersion = 1;
   pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
   pfd.iPixelType = PFD_TYPE_RGBA;
   pfd.cColorBits = 32;
   pfd.cDepthBits = 24;
   pfd.cStencilBits = 8;
   pfd.iLayerType = PFD_MAIN_PLANE;
   k = choose(dc, &pfd);
   if (k <= 0 || !setpf(dc, k, &pfd)) {
      printf("RESULT {\"error\":\"pixel format %d\"}\n", k);
      return 1;
   }
   ctx = create(dc);
   if (!ctx || !makecur(dc, ctx)) {
      printf("RESULT {\"error\":\"context\"}\n");
      return 1;
   }
   ext = (const char *) p_glGetString(P_GL_EXTENSIONS);
   printf("ICD %s | %s | RETROGL_NV10=%s | RETROGL_DOT3=%s | %s\n",
          (const char *) p_glGetString(P_GL_VERSION), (const char *) p_glGetString(P_GL_RENDERER),
          env ? env : "(unset)", getenv("RETROGL_DOT3") ? getenv("RETROGL_DOT3") : "(unset)",
          nvarg ? "--nv" : "plain");
   printf("EXTSTR %s\n", ext ? ext : "(null)");
   nvext = has_ext(ext, "GL_NV_register_combiners");
   spext = has_ext(ext, "GL_EXT_shared_texture_palette");
   printf("NVEXT %d SHAREDPAL %d CUBE %d DOT3 %d PAL %d\n", nvext, spext,
          has_ext(ext, "GL_ARB_texture_cube_map"), has_ext(ext, "GL_ARB_texture_env_dot3"),
          has_ext(ext, "GL_EXT_paletted_texture"));
   for (k = 0; k < 13; k++) {
      nvp[k] = (void *) wglgp(nvname[k]);
      nproc += nvp[k] != NULL;
   }
   printf("PROCS %d/13\n", nproc);
   nv_CPfv = (PFN_CPfv) nvp[0]; nv_CPiv = (PFN_CPiv) nvp[1]; nv_CPf = (PFN_CPf) nvp[2];
   nv_CPi = (PFN_CPi) nvp[3]; nv_CIn = (PFN_CIn) nvp[4]; nv_COut = (PFN_COut) nvp[5];
   nv_FIn = (PFN_FIn) nvp[6];
   fflush(stdout);

   p_glViewport(0, 0, 640, 480);
   p_glMatrixMode(P_GL_PROJECTION);
   p_glLoadIdentity();
   p_glFrustum(-1.0, 1.0, -0.75, 0.75, 1.0, 100.0);
   p_glEnable(P_GL_DEPTH_TEST);
   p_glDepthFunc(P_GL_LEQUAL);
   p_glClear(P_GL_COLOR_BUFFER_BIT | P_GL_DEPTH_BUFFER_BIT | P_GL_STENCIL_BUFFER_BIT);
   p_glGenBuffersARB(1, &vbo);
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
   p_glBufferDataARB(P_GL_ARRAY_BUFFER, sizeof(grid), grid, P_GL_STATIC_DRAW);
   p_glEnableClientState(P_GL_VERTEX_ARRAY);
   use_grid_vbo();
   p_glMatrixMode(P_GL_MODELVIEW);
   p_glLoadIdentity();
   p_glTranslatef(0.0f, 0.0f, -2.0f);
   make_textures3();
   out_lv("const", lv_const);
   out_lv("var", lv_var);
   out_lv("inc", lv_inc);
   out_lv("zero", lv_zero);
   printf("VCOL ");
   hex(&vcol[0][0], NV * 4);
   putchar('\n');
   out_const("pri", PRI);
   out_const("c0_d3", C0_D3);
   out_const("c0_2", C0_2);
   out_const("c1_d", C1_D);
   out_const("c1_s", C1_S);
   if (!spext) {
      printf("RESULT {\"error\":\"GL_EXT_shared_texture_palette is not advertised\"}\n");
      return 1;
   }
   shared_palette();
   case_begin();
   case_end("shared_palette", 0);

   arb_cases();
#ifdef NV10S3_ARB
   /* [S4] tools/nv10s4_probe.c includes this file and draws its ARB cases here,
    * after S3's and before any combiner call; nv10s3_probe.exe does not define it */
   NV10S3_ARB();
#endif
   if (nvarg && nvext && nproc == 13) {
      nv_cases();
      owner_cases();
      p2env_draw("o6_p2env");
      units_cases();
      restore_cases();
      reuse_cases();
   }
   else if (nvarg)
      printf("NVSKIP the extension is not advertised (NVEXT %d, PROCS %d/13)\n", nvext, nproc);
#ifdef NV10S3_THEN
   /* [S4] tools/nv10s4_probe.c: its cases under combiners, after every case
    * above (nv10s3_probe.exe does not define it) */
   NV10S3_THEN(nvarg && nvext && nproc == 13);
#endif
   printf("ERR end %x\n", p_glGetError());
   printf("DONE\n");
   fflush(stdout);
   return 0;
}
