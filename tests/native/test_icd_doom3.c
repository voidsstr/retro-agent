/* test_icd_doom3.c
 *
 * Guards voodoo-cleanroom ICD 0.1.93's DOOM 3-class features (fork
 * retro3dfx-gl, branch retro3dfx-093: src/mesa/drivers/glide/fxdoom3.h, used
 * by fxdd.c fx_check_IsInHardware / fxDDInitExtensions, fxsetup.c (the DOT3
 * palette, the two-sided stencil walk, the depth bias), fxtris.c and
 * fxddtex.c (cube faces)).
 *
 * The defect it answers: DOOM 3 1.3 refuses to start without
 * GL_ARB_texture_cube_map and GL_ARB_texture_env_dot3, and the VSA-100 has
 * neither a cube sampler nor a dot product. 0.1.92 needed a patched exe
 * (DOOM3_V5.exe) that skips the check and so never draws the bump pass.
 * 0.1.93 advertises both to doom3*.exe only (RETROGL_EMULATE) and draws the
 * bump pass in one hardware pass with a per-draw palette whose alpha is GL's
 * DOT3 of each palette normal with the light texel - the arithmetic pinned
 * here against an independent floating-point model of the GL formula.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries fxdoom3.h, else the pinned byte-identical copy
 * fxdoom3_pin.h; tests/python/test_icd_doom3_source.py keeps them equal and
 * ties the call sites, the switches and the capability markers to the source.
 */
#include "munit.h"
#include <string.h>
#include <math.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdoom3.h"
#    define FXD3_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxdoom3.h"
#  endif
#endif
#ifndef FXDOOM3_H
#  include "fxdoom3_pin.h"
#  define FXD3_FROM "pinned copy: tests/native/fxdoom3_pin.h"
#endif

/* GL enums the predicate is fed (values from GL/gl.h, GL/glext.h) */
#define T_GL_LESS      0x0201u
#define T_GL_REPLACE   0x1E01u
#define T_GL_INCR      0x1E02u
#define T_GL_DECR      0x1E03u
#define T_GL_INVERT    0x150Au

/* ARB_texture_env_dot3, in floating point: 4 x sum((a - .5)(b - .5)), clamped */
static double
ref_dot3(const unsigned a[3], const unsigned b[3])
{
   double s = 0;
   int i;
   for (i = 0; i < 3; i++)
      s += (a[i] / 255.0 - 0.5) * (b[i] / 255.0 - 0.5);
   s *= 4.0;
   return s < 0 ? 0 : s > 1 ? 1 : s;
}

TEST(header_under_test)
{
   printf("    (%s)\n", FXD3_FROM);
   CHECK(FXEM_NONE == 0 && FXEM_DOOM3 == 1 && FXEM_ALL == 2, "RETROGL_EMULATE values");
   CHECK(FXD3_OFF == 0 && FXD3_SKIP == 1 && FXD3_DRAW == 2 && FXD3_VERTEX == 3,
         "RETROGL_DOT3 values");
   CHECK(FXCM_OFF == 0 && FXCM_SKIP == 1, "RETROGL_CUBEMAP values");
   CHECK(FXDM_OFF == 0 && FXDM_ON == 1, "on/off values");
   CHECK_EQ_U(FXDM_GL_INCR_WRAP, 0x8507u);
   CHECK_EQ_U(FXDM_GL_DECR_WRAP, 0x8508u);
}

TEST(the_switches_read_their_words_and_default_otherwise)
{
   int k;
   /* RETROGL_EMULATE: unset/"doom3" = DOOM 3 only (the default) */
   CHECK_EQ_I(fxem_mode(NULL, &k), FXEM_DOOM3);      CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxem_mode("", &k), FXEM_DOOM3);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxem_mode(" DOOM3 ", &k), FXEM_DOOM3); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxem_mode("all", &k), FXEM_ALL);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxem_mode("1", &k), FXEM_ALL);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxem_mode("0 ", &k), FXEM_NONE);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxem_mode("Off", &k), FXEM_NONE);      CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxem_mode("none", &k), FXEM_NONE);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxem_mode("quake", &k), FXEM_DOOM3);   CHECK_EQ_I(k, 0);
   /* RETROGL_DOT3: default vertex (per-vertex light x per-draw bumps) */
   CHECK_EQ_I(fxd3_mode(NULL, &k), FXD3_VERTEX);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3_mode("Vertex", &k), FXD3_VERTEX); CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3_mode("draw", &k), FXD3_DRAW);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3_mode("palette", &k), FXD3_DRAW);  CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3_mode("SKIP", &k), FXD3_SKIP);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3_mode("flat", &k), FXD3_SKIP);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3_mode("0", &k), FXD3_OFF);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxd3_mode("bake", &k), FXD3_VERTEX);   CHECK_EQ_I(k, 0);
   /* RETROGL_CUBEMAP: default skip to 0.1.98; 0.1.99 "doom3"
    * (test_icd_cubeface_default.c) */
#ifdef FXCM_DOOM3
   CHECK_EQ_I(fxcm_mode(NULL, &k), FXCM_DOOM3);      CHECK_EQ_I(k, 1);
#else
   CHECK_EQ_I(fxcm_mode(NULL, &k), FXCM_SKIP);       CHECK_EQ_I(k, 1);
#endif
   CHECK_EQ_I(fxcm_mode("stub", &k), FXCM_SKIP);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("off", &k), FXCM_OFF);       CHECK_EQ_I(k, 1);
#ifdef FXCM_FACE
   /* 0.1.94: skies and reflections face by face (test_icd_cubeface.c) */
   CHECK_EQ_I(fxcm_mode("face", &k), FXCM_FACE);     CHECK_EQ_I(k, 1);
#  ifdef FXCM_DOOM3
   CHECK_EQ_I(fxcm_mode("paraboloid", &k), FXCM_DOOM3); CHECK_EQ_I(k, 0);
#  else
   CHECK_EQ_I(fxcm_mode("paraboloid", &k), FXCM_SKIP); CHECK_EQ_I(k, 0);
#  endif
#else
   CHECK_EQ_I(fxcm_mode("face", &k), FXCM_SKIP);     CHECK_EQ_I(k, 0);
#endif
   /* RETROGL_STENCIL2S / RETROGL_ZBIAS: default on */
   CHECK_EQ_I(fxdm_onoff(NULL, &k), FXDM_ON);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_onoff("1", &k), FXDM_ON);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_onoff("yes", &k), FXDM_ON);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_onoff("0 ", &k), FXDM_OFF);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_onoff("FALSE", &k), FXDM_OFF);    CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_onoff("2", &k), FXDM_ON);         CHECK_EQ_I(k, 0);
   CHECK_EQ_I(fxdm_onoff("x", NULL), FXDM_ON);       /* known is optional */
   /* [0.1.100] RETROGL_LIGHTSPLIT is opt-in (fxdm_offon): unset, empty, an off
    * word and an unknown word are all OFF - the candidate builds read it with
    * fxdm_onoff, where unset was ON (above) - and only an on word is ON */
   CHECK_EQ_I(fxdm_offon(NULL, &k), FXDM_OFF);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_offon("", &k), FXDM_OFF);         CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_offon(" \t", &k), FXDM_OFF);      CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_offon(" 1 ", &k), FXDM_ON);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_offon("On", &k), FXDM_ON);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_offon("TRUE", &k), FXDM_ON);      CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_offon("0", &k), FXDM_OFF);        CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_offon("no", &k), FXDM_OFF);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxdm_offon("2", &k), FXDM_OFF);        CHECK_EQ_I(k, 0);   /* never on by accident */
   CHECK_EQ_I(fxdm_offon("onn", &k), FXDM_OFF);      CHECK_EQ_I(k, 0);
   CHECK_EQ_I(fxdm_offon("x", NULL), FXDM_OFF);      /* known is optional */
}

TEST(only_a_doom3_image_is_in_the_default_scope)
{
   CHECK_EQ_I(fxem_exe_is_doom3("C:\\Games\\Doom3\\DOOM3.exe"), 1);
   CHECK_EQ_I(fxem_exe_is_doom3("C:\\Games\\Doom3\\DOOM3_V5.exe"), 1);
   CHECK_EQ_I(fxem_exe_is_doom3("d:/x/doom3demo.EXE"), 1);
   CHECK_EQ_I(fxem_exe_is_doom3("c:doom3.exe"), 1);
   CHECK_EQ_I(fxem_exe_is_doom3("C:\\Games\\Doom3\\quake3.exe"), 0);  /* the folder is not the image */
   CHECK_EQ_I(fxem_exe_is_doom3("C:\\Games\\Quake3\\quake3.exe"), 0);
   CHECK_EQ_I(fxem_exe_is_doom3("C:\\DOOM3.exe.bak"), 0);
   CHECK_EQ_I(fxem_exe_is_doom3("C:\\Games\\doom3"), 0);
   CHECK_EQ_I(fxem_exe_is_doom3("C:\\doom.exe"), 0);
   CHECK_EQ_I(fxem_exe_is_doom3(""), 0);
   CHECK_EQ_I(fxem_exe_is_doom3(NULL), 0);
   CHECK_EQ_I(fxem_in_scope(FXEM_DOOM3, 1), 1);
   CHECK_EQ_I(fxem_in_scope(FXEM_DOOM3, 0), 0);    /* every other game keeps 0.1.92's strings */
   CHECK_EQ_I(fxem_in_scope(FXEM_ALL, 0), 1);
   CHECK_EQ_I(fxem_in_scope(FXEM_NONE, 1), 0);
}

TEST(dot8_is_gls_dot3_formula_to_the_byte)
{
   /* every byte value of a against chosen b, and an LCG sweep of the rest */
   unsigned a[3], b[3];
   unsigned long x = 12345;
   int i, bad = 0, n;
   for (n = 0; n < 200000; n++) {
      double r;
      unsigned got, want;
      for (i = 0; i < 3; i++) {
         x = x * 1103515245ul + 12345ul;
         a[i] = (unsigned) ((x >> 16) & 0xff);
         x = x * 1103515245ul + 12345ul;
         b[i] = (unsigned) ((x >> 16) & 0xff);
      }
      r = ref_dot3(a, b);
      want = (unsigned) floor(r * 255.0 + 0.5);
      got = fxd3_dot8(a[0], a[1], a[2], b[0], b[1], b[2]);
      if (got > want + 1 || want > got + 1)
         bad++;
   }
   CHECK_EQ_I(bad, 0);
   /* DOOM 3's encodings: 128 + 127 x n. A flat normal lit straight on = 1;
    * lit edge-on ~ 0; from behind = 0; at 45 degrees ~ 0.71 */
   CHECK_EQ_U(fxd3_dot8(128, 128, 255, 128, 128, 255), 255u);
   CHECK(fxd3_dot8(128, 128, 255, 255, 128, 128) <= 2, "edge-on light ~ 0");
   CHECK_EQ_U(fxd3_dot8(128, 128, 255, 128, 128, 1), 0u);
   CHECK(abs((int) fxd3_dot8(128, 128, 255, 218, 128, 218) - 182) <= 1, "45 degrees ~ .71");
}

TEST(the_palette_carries_the_dot_in_alpha_for_every_entry)
{
   unsigned int src[256], dst[256];
   int i, bad = 0;
   for (i = 0; i < 256; i++)
      src[i] = 0xff000000u | ((unsigned) (i * 7 & 0xff) << 16)
             | ((unsigned) (255 - i) << 8) | (unsigned) (i * 13 & 0xff);
   fxd3_build_palette(src, 200, 90, 230, dst);
   for (i = 0; i < 256; i++) {
      unsigned d = fxd3_dot8((src[i] >> 16) & 0xff, (src[i] >> 8) & 0xff, src[i] & 0xff,
                             200, 90, 230);
      if (dst[i] != ((d << 24) | (d << 16) | (d << 8) | d))
         bad++;
   }
   CHECK_EQ_I(bad, 0);
   /* the source alpha (the normal map's own) is replaced, not kept: the
    * pass writes alpha = the dot (DOT3_RGBA puts it in every channel) */
   src[0] = 0x00808080u | (128u << 0);
   fxd3_build_palette(src, 128, 128, 255, dst);
   CHECK(((dst[0] >> 24) & 0xff) == (dst[0] & 0xff), "alpha = the dot");
}

static int
face_st(float x, float y, float z, int *face, float *s, float *t)
{
   float d[3];
   d[0] = x; d[1] = y; d[2] = z;
   return fxcm_select(d, face, s, t);
}

#define NEAR(a, b) (fabs((double) (a) - (double) (b)) < 1e-5)

TEST(cube_faces_follow_arb_texture_cube_map_table_3_21)
{
   int f;
   float s, t;
   /* the six axes land in the middle of faces 0..5 (+X -X +Y -Y +Z -Z) */
   CHECK(face_st(1, 0, 0, &f, &s, &t) && f == 0 && NEAR(s, .5) && NEAR(t, .5), "+X");
   CHECK(face_st(-1, 0, 0, &f, &s, &t) && f == 1 && NEAR(s, .5) && NEAR(t, .5), "-X");
   CHECK(face_st(0, 1, 0, &f, &s, &t) && f == 2 && NEAR(s, .5) && NEAR(t, .5), "+Y");
   CHECK(face_st(0, -1, 0, &f, &s, &t) && f == 3 && NEAR(s, .5) && NEAR(t, .5), "-Y");
   CHECK(face_st(0, 0, 1, &f, &s, &t) && f == 4 && NEAR(s, .5) && NEAR(t, .5), "+Z");
   CHECK(face_st(0, 0, -1, &f, &s, &t) && f == 5 && NEAR(s, .5) && NEAR(t, .5), "-Z");
   /* off axis: sc/tc per table 3.21, s = (sc/|ma| + 1)/2 */
   CHECK(face_st(1, .5f, .25f, &f, &s, &t) && f == 0 && NEAR(s, .375) && NEAR(t, .25), "+X sc=-rz tc=-ry");
   CHECK(face_st(-1, .5f, .25f, &f, &s, &t) && f == 1 && NEAR(s, .625) && NEAR(t, .25), "-X sc=+rz tc=-ry");
   CHECK(face_st(.25f, 1, .5f, &f, &s, &t) && f == 2 && NEAR(s, .625) && NEAR(t, .75), "+Y sc=+rx tc=+rz");
   CHECK(face_st(.25f, -1, .5f, &f, &s, &t) && f == 3 && NEAR(s, .625) && NEAR(t, .25), "-Y sc=+rx tc=-rz");
   CHECK(face_st(.25f, .5f, 1, &f, &s, &t) && f == 4 && NEAR(s, .625) && NEAR(t, .25), "+Z sc=+rx tc=-ry");
   CHECK(face_st(.25f, .5f, -1, &f, &s, &t) && f == 5 && NEAR(s, .375) && NEAR(t, .25), "-Z sc=-rx tc=-ry");
   /* scale does not matter; a zero vector has no face */
   CHECK(face_st(40, 20, 10, &f, &s, &t) && f == 0 && NEAR(s, .375) && NEAR(t, .25), "scale-free");
   CHECK(!face_st(0, 0, 0, &f, &s, &t), "zero vector");
}

TEST(the_nearest_texel_is_clamped_to_the_face)
{
   int x, y;
   fxcm_texel(.5f, .5f, 32, 32, &x, &y);   CHECK(x == 16 && y == 16, "middle");
   fxcm_texel(1.f, 1.f, 32, 32, &x, &y);   CHECK(x == 31 && y == 31, "s = 1 is the last texel");
   fxcm_texel(-.2f, 0.f, 32, 32, &x, &y);  CHECK(x == 0 && y == 0, "below 0 clamps");
   fxcm_texel(.99f, .01f, 2, 2, &x, &y);   CHECK(x == 1 && y == 0, "2x2 (DOOM 3's ambient cube)");
}

TEST(the_mean_direction_weighs_every_sampled_vector_alike)
{
   float v[4 * 4], d[3];
   /* one long and one short vector: the mean of the NORMALISED ones */
   v[0] = 100; v[1] = 0; v[2] = 0; v[3] = 1;
   v[4] = 0; v[5] = .01f; v[6] = 0; v[7] = 1;
   CHECK(fxd3_mean_dir(v, 2, 4, 3, d), "two vectors");
   CHECK(NEAR(d[0], 1.0) && NEAR(d[1], 1.0) && NEAR(d[2], 0.0), "(1,0,0) + (0,1,0)");
   /* a zero vector is ignored; only zeros give nothing */
   v[0] = 0; v[1] = 0; v[2] = 0;
   CHECK(fxd3_mean_dir(v, 2, 4, 3, d) && NEAR(d[1], 1.0) && NEAR(d[0], 0.0), "zero skipped");
   v[5] = 0;
   CHECK(!fxd3_mean_dir(v, 2, 4, 3, d), "all zero");
   CHECK(!fxd3_mean_dir(v, 0, 4, 3, d), "no vertices");
   CHECK(!fxd3_mean_dir(NULL, 2, 4, 3, d), "no array");
   /* a 2-component array reads r = 0 */
   v[0] = 0; v[1] = 2;
   CHECK(fxd3_mean_dir(v, 1, 4, 2, d) && NEAR(d[1], 1.0) && NEAR(d[2], 0.0), "size 2");
}

TEST(a_large_draw_is_sampled_not_walked)
{
   /* 3000 vertices: at most FXD3_SAMPLES + 1 of them are read - a vertex the
    * walk would skip holds a vector that would flip the answer if read */
   static float v[3000 * 4];
   float d[3];
   int i, step = 3000 / FXD3_SAMPLES;
   for (i = 0; i < 3000; i++) {
      v[i * 4 + 0] = (i % step) ? -1000.f : 1.f;   /* only sampled ones point +X */
      v[i * 4 + 1] = 0; v[i * 4 + 2] = 0; v[i * 4 + 3] = 1;
   }
   CHECK(fxd3_mean_dir(v, 3000, 4, 3, d) && d[0] > 0, "sampled vertices only");
}

/* [0.1.94] Mesa's constant vector. A unit whose texcoord array is disabled -
 * glMultiTexCoord3fARB(GL_TEXTURE1_ARB, Lx, Ly, Lz) once, then a draw with only
 * positions and unit 0's st in arrays, or immediate mode - reaches
 * fxd3PaletteForDraw as a STRIDE-0 array (ac_import's fallback / the vtx
 * path's current attribute): ONE light vector for every vertex, the case the
 * DOT3 palette is exact for. 0.1.93 refused stride <= 0 as "no light", so such
 * a draw kept the previous draw's palette (another surface's light) and, in
 * the vertex mode, got no per-vertex term (the 0.1.93 audit, twice). It is
 * now one sample: d = L normalised, coherent. The old answer is pinned too. */
TEST(a_constant_light_vector_is_one_light_not_none)
{
   float cur[4] = { 3.0f, 0.0f, 4.0f, 1.0f }, d[3], dd[3];
   static float arr[500 * 4];
   int i, n, m;

   n = fxd3_mean_dir(cur, 500, 0, 3, d);
   CHECK_EQ_I(n, 1);                              /* 0.1.93 returned 0 here */
   CHECK(NEAR(d[0], 0.6) && NEAR(d[1], 0.0) && NEAR(d[2], 0.8), "L normalised");
   CHECK(fxd3_coherent(d, n), "one vector agrees with itself: the coherent ratio palette");
   CHECK_EQ_I(fxd3_mean_dir(cur, 1, 0, 3, d), 1);
   /* a 4-component current texcoord (s, t, r, q) reads the same three */
   n = fxd3_mean_dir(cur, 7, 0, 4, d);
   CHECK(n == 1 && NEAR(d[0], 0.6) && NEAR(d[2], 0.8), "size 4");
   /* the same vector in a real array of 500 copies: the same direction (the
    * cube texel and the coherence decide on the direction, not on n) */
   for (i = 0; i < 500; i++)
      memcpy(arr + i * 4, cur, sizeof(cur));
   m = fxd3_mean_dir(arr, 500, 4, 3, dd);
   CHECK(m > 1 && NEAR(dd[0] / m, d[0]) && NEAR(dd[2] / m, d[2]) && fxd3_coherent(dd, m),
         "as the array of copies");
   /* still nothing to use: a zero constant, no vertices, a negative stride */
   {
      float z[4] = { 0.0f, 0.0f, 0.0f, 1.0f };
      CHECK_EQ_I(fxd3_mean_dir(z, 500, 0, 3, d), 0);
   }
   CHECK_EQ_I(fxd3_mean_dir(cur, 0, 0, 3, d), 0);
   CHECK_EQ_I(fxd3_mean_dir(cur, 500, -4, 3, d), 0);
   CHECK_EQ_I(fxd3_mean_dir(NULL, 500, 0, 3, d), 0);
}

/* DOOM 3's normalisation cube map (Image_init.cpp makeNormalizeVectorCubeMap:
 * 128 + 127 x normalize(dir) per texel), sampled at the mean light direction:
 * the palette entry of the flat normal must be the light's z, as GL's DOT3
 * against the cube texel would give at that direction. */
TEST(normcube_end_to_end_flat_normal_gets_the_lights_z)
{
   float L[3];
   int f, x, y, k;
   float s, t, len;
   unsigned char cube[3];
   double want;
   L[0] = .3f; L[1] = -.2f; L[2] = .9f;
   CHECK(fxcm_select(L, &f, &s, &t) && f == 4, "+Z face");
   fxcm_texel(s, t, 32, 32, &x, &y);
   /* the texel's own direction on +Z: sc = rx, tc = -ry at ma = 1 */
   {
      float dir[3];
      dir[0] = ((x + .5f) / 32 * 2 - 1);
      dir[1] = -((y + .5f) / 32 * 2 - 1);
      dir[2] = 1;
      len = (float) sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
      for (k = 0; k < 3; k++)
         cube[k] = (unsigned char) (128 + 127 * dir[k] / len);
      want = dir[2] / len;
   }
   k = (int) fxd3_dot8(128, 128, 255, cube[0], cube[1], cube[2]);
   CHECK(fabs(k / 255.0 - want) < 0.02, "flat normal: dot = the texel direction's z");
}

static int
s2(unsigned f0, unsigned f1, unsigned w0, unsigned w1,
   unsigned s0, unsigned z0, unsigned p0, unsigned s1, unsigned z1, unsigned p1,
   int depth, int colour)
{
   unsigned func[2], wm[2], sf[2], zf[2], zp[2];
   func[0] = f0; func[1] = f1; wm[0] = w0; wm[1] = w1;
   sf[0] = s0; zf[0] = z0; zp[0] = p0; sf[1] = s1; zf[1] = z1; zp[1] = p1;
   return fxs2_exact(func, wm, sf, zf, zp, 0xffu, depth, colour);
}

#define K FXDM_GL_KEEP
#define IW FXDM_GL_INCR_WRAP
#define DW FXDM_GL_DECR_WRAP
#define AL FXDM_GL_ALWAYS

TEST(two_sided_split_is_taken_only_when_the_walks_commute)
{
   /* DOOM 3 retail RB_T_Shadow: depth-pass (KEEP,KEEP,INCR/DECR_WRAP) and
    * depth-fail (KEEP,INCR/DECR_WRAP,KEEP), func ALWAYS, mask 0xff, no
    * depth or colour writes */
   CHECK_EQ_I(s2(AL, AL, 0xff, 0xff, K, K, DW, K, K, IW, 0, 0), 1);
   CHECK_EQ_I(s2(AL, AL, 0xff, 0xff, K, IW, K, K, DW, K, 0, 0), 1);
   CHECK_EQ_I(s2(FXDM_GL_NEVER, AL, 0xff, 0xff, K, K, K, K, K, K, 0, 0), 1);
   /* anything order-sensitive goes to software */
   CHECK_EQ_I(s2(AL, AL, 0xff, 0xff, K, K, T_GL_REPLACE, K, K, IW, 0, 0), 0);
   CHECK_EQ_I(s2(AL, AL, 0xff, 0xff, K, K, T_GL_INCR, K, K, T_GL_DECR, 0, 0), 0);  /* saturating */
   CHECK_EQ_I(s2(AL, AL, 0xff, 0xff, K, K, T_GL_INVERT, K, K, K, 0, 0), 0);
   CHECK_EQ_I(s2(T_GL_LESS, AL, 0xff, 0xff, K, K, IW, K, K, DW, 0, 0), 0);        /* ref matters */
   CHECK_EQ_I(s2(AL, AL, 0x7f, 0xff, K, K, IW, K, K, DW, 0, 0), 0);               /* partial mask */
   CHECK_EQ_I(s2(AL, AL, 0xff, 0xff, K, K, IW, K, K, DW, 1, 0), 0);               /* depth writes */
   CHECK_EQ_I(s2(AL, AL, 0xff, 0xff, K, K, IW, K, K, DW, 0, 1), 0);               /* colour writes */
}

TEST(a_constant_offset_becomes_the_same_depth_steps_in_hardware)
{
   long l = 12345;
   /* the software template adds units x MRD (1.0) to each vertex's window
    * z for factor 0, so the bias is the same number of depth steps */
   CHECK(fxzb_applies(0.f, 1.f, 1, 0, 0, 0, 0, &l) && l == 1, "DOOM 3 shadows (0, 1)");
   CHECK(fxzb_applies(0.f, -600.f, 1, 0, 0, 0, 0, &l) && l == -600, "decals (0, -600)");
   CHECK(fxzb_applies(0.f, 600.f, 1, 0, 0, 0, 0, &l) && l == 600, "(0, 600)");
   CHECK(fxzb_applies(0.f, .6f, 1, 0, 0, 0, 0, &l) && l == 1, "rounds to nearest");
   CHECK(fxzb_applies(0.f, -.6f, 1, 0, 0, 0, 0, &l) && l == -1, "rounds to nearest, negative");
   CHECK(fxzb_applies(0.f, 1e9f, 1, 0, 0, 0, 0, &l) && l == 8388607, "clamped to 24 bits");
   /* everything else keeps Mesa's per-triangle path (the old behaviour) */
   l = 7;
   CHECK(!fxzb_applies(-1.f, -2.f, 1, 0, 0, 0, 0, &l) && l == 7, "Quake III (-1,-2): slope term");
   CHECK(!fxzb_applies(0.f, 1.f, 0, 0, 0, 0, 0, &l), "fill offset off");
   CHECK(!fxzb_applies(0.f, 1.f, 1, 1, 0, 0, 0, &l), "line offset on");
   CHECK(!fxzb_applies(0.f, 1.f, 1, 0, 1, 0, 0, &l), "point offset on");
   CHECK(!fxzb_applies(0.f, 1.f, 1, 0, 0, 1, 0, &l), "unfilled polygons");
}

/* RETROGL_DOT3=vertex: per vertex the flat normal's term, per draw each
 * normal's term as a ratio to it, halved (the combine doubles it). Their
 * doubled product is N.L at the draw's light for a coherent draw - the
 * defect it answers: one light direction per draw lit DOOM 3's player hand
 * and weapon black (.124, 2026-12-15) */
TEST(the_vertex_mode_splits_n_dot_l_into_a_vertex_term_and_a_bump_ratio)
{
   unsigned int src[256], dst[256];
   int i, bad = 0;
   unsigned int L[3] = { 170, 140, 235 };       /* a light ~45 degrees off +Z */
   float flat;
   for (i = 0; i < 256; i++)
      src[i] = 0xff000000u | ((unsigned) ((i * 37) & 0xff) << 16)
             | ((unsigned) ((i * 91) & 0xff) << 8) | 200u;
   src[0] = 0xff8080ffu;                         /* the flat normal */
   src[255] = 0xff808080u;                       /* DOOM 3's null normal */
   fxd3_build_palette_ratio(src, L[0], L[1], L[2], 1, dst);
   CHECK(abs((int) (dst[0] >> 24) - 128) <= 1, "the flat normal's ratio is 1 (byte 128)");
   CHECK((dst[255] >> 24) <= 2, "the null normal reflects nothing");
   flat = fxd3_vertex_alpha(L[0], L[1], L[2]);
   for (i = 0; i < 255; i++) {
      unsigned int c = src[i];
      double want = fxd3_dot8((c >> 16) & 0xff, (c >> 8) & 0xff, c & 0xff, L[0], L[1], L[2]) / 255.0;
      double got = 2.0 * ((dst[i] >> 24) / 255.0) * flat;    /* what the card computes */
      if (got > 1.0) got = 1.0;
      if (want > 1.0) want = 1.0;
      if (fabs(got - want) > 0.02)
         bad++;
   }
   CHECK_EQ_I(bad, 0);
   /* incoherent: every entry 1.0 - the per-vertex term lights the draw alone */
   fxd3_build_palette_ratio(src, L[0], L[1], L[2], 0, dst);
   for (i = 0; i < 256; i++)
      if ((dst[i] >> 24) != 128)
         bad++;
   CHECK_EQ_I(bad, 0);
   /* a grazing light: the flat term floors at 1/8, the ratio stays bounded */
   fxd3_build_palette_ratio(src, 255, 128, 128, 1, dst);
   for (i = 0; i < 256; i++)
      if ((dst[i] >> 24) > 255)
         bad++;
   CHECK_EQ_I(bad, 0);
   CHECK(fxd3_vertex_alpha(128, 128, 255) > 0.99f, "lit straight on: 1");
   CHECK(fxd3_vertex_alpha(128, 128, 1) == 0.0f, "from behind: 0");
}

TEST(coherence_is_the_length_of_the_mean_unit_vector)
{
   float a[3], v[3 * 4];
   /* 4 vectors the same way: mean length 1 */
   int i, n;
   for (i = 0; i < 4; i++) { v[i * 3] = 0; v[i * 3 + 1] = 0; v[i * 3 + 2] = 1; }
   n = fxd3_mean_dir(v, 4, 3, 3, a);
   CHECK(n == 4 && fxd3_coherent(a, n), "aligned");
   /* around a cylinder (+X, -X, +Y, -Y): they cancel - a skinned model */
   v[0] = 1; v[1] = 0; v[2] = 0.1f;  v[3] = -1; v[4] = 0; v[5] = 0.1f;
   v[6] = 0; v[7] = 1; v[8] = 0.1f;  v[9] = 0; v[10] = -1; v[11] = 0.1f;
   n = fxd3_mean_dir(v, 4, 3, 3, a);
   CHECK(n == 4 && !fxd3_coherent(a, n), "opposed vectors are not one direction");
   CHECK(!fxd3_coherent(a, 0), "no vectors");
}

TEST(the_aa_lod_bias_is_none_auto_or_a_clamped_negative_number)
{
   int k;
   CHECK(fxaalb_bias(NULL, &k) == 0.0f && k == 1, "unset = none");
   CHECK(fxaalb_bias("", &k) == 0.0f && k == 1, "empty = none");
   CHECK(fxaalb_bias("0", &k) == 0.0f && k == 1, "0 = none");
   CHECK(fxaalb_bias("off", &k) == 0.0f && k == 1, "off = none");
   CHECK(fxaalb_bias(" AUTO ", &k) == -0.5f && k == 1, "auto = -0.5 (r08 section 9)");
   CHECK(fxaalb_bias("-1.0", &k) == -1.0f && k == 1, "a number");
   CHECK(fxaalb_bias(" -1.5 ", &k) == -1.5f && k == 1, "blanks around a number");
   CHECK(fxaalb_bias("-7", &k) == -2.0f && k == 1, "clamped to -2");
   CHECK(fxaalb_bias("0.5", &k) == 0.0f && k == 0, "a positive bias is refused (none)");
   CHECK(fxaalb_bias("sharp", &k) == 0.0f && k == 0, "a word it does not know");
   CHECK(fxaalb_bias("-1x", &k) == 0.0f && k == 0, "trailing junk");
   CHECK(fxaalb_bias("auto", NULL) == -0.5f, "known is optional");
}

/* [0.1.93-fix] fxd3_emit_units (fxvb.c fxChooseVertexState). In a palette
 * DOT3 draw both GL units are enabled (_EnabledUnits 0x3: unit 0 the normal
 * map, unit 1 the cube), but only unit 0 reaches the card. 975be02 emitted
 * both, which made tmu_source {1,0}: unit 1's light vector went to ST0 and the
 * single-TMU normal map was sampled at (L.x, L.y) x a stale scale, not at its
 * own st - found by the 0.1.93 audit, so every "bump ON" picture and number
 * before the fix measured the wrong lookup. The buggy value is pinned too. */
TEST(a_dot3_draw_emits_only_the_normal_maps_coordinates)
{
   /* the fixed rule */
   CHECK(fxd3_emit_units(0x3u, 1, 0) == 0x1u, "palette DOT3: unit 0 only");
   CHECK(fxd3_emit_units(0x3u, 0, 1) == 0x0u, "per-vertex DOT3: untextured");
   CHECK(fxd3_emit_units(0x1u, 1, 0) == 0x1u, "unit 0 alone stays unit 0");
   /* every other draw keeps what GL enabled */
   CHECK(fxd3_emit_units(0x3u, 0, 0) == 0x3u, "an ordinary 2-unit draw");
   CHECK(fxd3_emit_units(0x2u, 0, 0) == 0x2u, "unit 1 alone");
   CHECK(fxd3_emit_units(0x1u, 0, 0) == 0x1u, "unit 0 alone");
   CHECK(fxd3_emit_units(0x0u, 0, 0) == 0x0u, "untextured");
   /* the old (buggy) choice for the same state: unit 1 present, so
    * fxChooseVertexState swapped the sources and unit 1 went to ST0 */
   CHECK((0x3u & 0x2u) && !(fxd3_emit_units(0x3u, 1, 0) & 0x2u),
         "975be02 took unit 1 to ST0 here; the fix never does");
}

/* ===================================================================
 * [0.1.94] The 0.1.93 audit's "auditfix" group: each decision below is
 * asserted with its fixed value AND the 0.1.93 (buggy) value for the same
 * input, so a revert shows here.
 * =================================================================== */

/* fxdoom3.h fxs2_prim_face (fxsetup.c fxs2ProgramForPrim). The stencil change
 * of ONE covered pixel under the audit's scenario - front zpass INCR_WRAP
 * (+1), back zpass DECR_WRAP (-1), func ALWAYS, no depth/colour writes -
 * walked as fxs2Begin / fxMultipass_TwoSide walk it:
 *   cull = 0 (GL culling off): walk 1 (s2pass 1, the card culls GL front
 *     faces), then walk 2 (front state, the card culls GL back faces);
 *   cull = 1 (glCullFace(GL_FRONT)): the only walk (s2pass 3, GL culls front
 *     faces). Glide never culls a point or a line.
 * fixed = 1: the face fxs2_prim_face gives; 0: 0.1.93's back state for every
 * primitive in walk 1 / the only walk. */
static int
face_delta(int face)
{
   return face == FXS2_PF_FRONT ? 1 : face == FXS2_PF_BACK ? -1 : 0;
}

static int
split_delta(int cull, int tri, int back_facing, int fixed)
{
   int d = 0;
   int first = cull ? 3 : 1;
   /* walk 1 / the only walk: a triangle reaches the card only if it is a
    * GL back face (the card, or GL, culls the front ones) */
   if (!tri || back_facing)
      d += face_delta(fixed ? fxs2_prim_face(first, tri) : FXS2_PF_BACK);
   /* walk 2 (no GL culling only): front state; the card culls back faces */
   if (!cull && (!tri || !back_facing))
      d += face_delta(fixed ? fxs2_prim_face(2, tri) : FXS2_PF_FRONT);
   return d;
}

TEST(two_sided_split_points_and_lines_take_the_front_state_once)
{
   int cull;
   /* the table */
   CHECK_EQ_I(fxs2_prim_face(1, 1), FXS2_PF_BACK);   /* walk 1: back faces, back state */
   CHECK_EQ_I(fxs2_prim_face(1, 0), FXS2_PF_NONE);   /* walk 1: a point/line writes nothing */
   CHECK_EQ_I(fxs2_prim_face(3, 1), FXS2_PF_BACK);   /* only walk: back faces, back state */
   CHECK_EQ_I(fxs2_prim_face(3, 0), FXS2_PF_FRONT);  /* only walk: a point/line, front */
   CHECK_EQ_I(fxs2_prim_face(2, 1), FXS2_PF_FRONT);  /* walk 2: front for everything */
   CHECK_EQ_I(fxs2_prim_face(2, 0), FXS2_PF_FRONT);
   CHECK_EQ_I(fxs2_prim_face(0, 0), FXS2_PF_FRONT);  /* no split */
   CHECK_EQ_I(fxs2_prim_face(0, 1), FXS2_PF_FRONT);
   for (cull = 0; cull < 2; cull++) {
      /* EXT_stencil_two_side: a point or a line takes the FRONT state once: +1 */
      CHECK_EQ_I(split_delta(cull, 0, 0, 1), 1);
      /* triangles: unchanged - a back face -1, a front face +1 unless GL culls it */
      CHECK_EQ_I(split_delta(cull, 1, 1, 1), -1);
      CHECK_EQ_I(split_delta(cull, 1, 0, 1), cull ? 0 : 1);
      CHECK_EQ_I(split_delta(cull, 1, 1, 1), split_delta(cull, 1, 1, 0));
      CHECK_EQ_I(split_delta(cull, 1, 0, 1), split_delta(cull, 1, 0, 0));
   }
   /* 0.1.93: back then front (+0) with culling off, back only (-1) under
    * glCullFace(GL_FRONT) - the audit's numbers */
   CHECK_EQ_I(split_delta(0, 0, 0, 0), 0);
   CHECK_EQ_I(split_delta(1, 0, 0, 0), -1);
}

/* fxdoom3.h fxzb_level_for (fxsetup.c fxSetupZBias at every raster primitive
 * change): GL's POLYGON_OFFSET_FILL offsets polygons only. 0.1.93 programmed
 * the state's level for the whole render state, i.e. for any primitive. */
TEST(the_depth_bias_reaches_triangles_only)
{
   CHECK_EQ_I(fxzb_level_for(1, 1, -600), -600);   /* a triangle under (0, -600) */
   CHECK_EQ_I(fxzb_level_for(1, 0, -600), 0);      /* GL_LINES / GL_POINTS: none */
   CHECK_EQ_I(fxzb_level_for(0, 1, -600), 0);      /* the state does not take the bias */
   CHECK_EQ_I(fxzb_level_for(0, 0, 12), 0);
   CHECK_EQ_I(fxzb_level_for(1, 1, 1), 1);         /* DOOM 3's shadow volumes: unchanged */
   {
      /* the scenario: a line 300 steps BEHIND a quad, drawn under (0, -600) at
       * 16-bit depth: biased it lands 300 in FRONT and shows through */
      long quad = 30000, line = quad + 300;
      long old_line = line + (-600), new_line = line + fxzb_level_for(1, 0, -600);
      CHECK(old_line < quad, "0.1.93: the biased line passes LESS against the quad");
      CHECK(!(new_line < quad), "fixed: the line stays hidden, as GL draws it");
   }
}

/* fxdoom3.h fxzb_applies, soft_tris: polygon stipple / smooth send triangles
 * to swrast, which depth-tests through the LFB - the chip's bias never reaches
 * it. 0.1.93 took the bias for such a state, so those triangles got no offset
 * at all (the template that used to add it was switched off). */
TEST(stippled_or_smooth_polygons_keep_the_offset_template)
{
   long l = 5;
   CHECK(!fxzb_applies(0.f, -600.f, 1, 0, 0, 0, 1, &l) && l == 5,
         "stipple/smooth: not the chip's bias (the template offsets them)");
   CHECK(fxzb_applies(0.f, -600.f, 1, 0, 0, 0, 0, &l) && l == -600,
         "the same offset on filled hardware triangles: the bias");
}

/* fxdoom3.h fxzb_exact. Our h5 Glide's grDepthBiasLevel does `if
 * (gc->state.forced32BPP) level *= 256` (distate.c), and grSstWinOpen sets
 * forced32BPP only for a 16-bit open FX_GLIDE_BPP=32 promoted to 32 bpp
 * (gsst.c); the vertex Z of a 16-bit visual is not scaled. */
TEST(the_chips_bias_is_taken_only_where_glide_does_not_scale_it)
{
   CHECK_EQ_I(fxzb_exact(16, 16), 1);   /* a native 16-bit open */
   CHECK_EQ_I(fxzb_exact(24, 32), 1);   /* the ICD's 32-bit formats (.124's modes) */
   CHECK_EQ_I(fxzb_exact(16, 32), 0);   /* 16-bit visual, promoted: x256 */
   CHECK_EQ_I(fxzb_exact(0, 32), 0);    /* no depth buffer, promoted (nothing to bias) */
   CHECK_EQ_I(fxzb_exact(24, 16), 1);   /* a windowed 16-bit surface: never forced */
   CHECK_EQ_I(fxzb_exact(16, -1), 0);   /* Glide did not say: not trusted */
   CHECK_EQ_I(fxzb_exact(24, 0), 0);
   {
      /* what the chip adds for the audit's two offsets in the promoted case,
       * against the 0..65535 Z of the 16-bit visual */
      long decal = -600, shadow = 1;
      CHECK_EQ_I(decal * 256, -153600);   /* out of the whole 16-bit range */
      CHECK_EQ_I(shadow * 256, 256);
      CHECK(decal * 256 < -65535, "the 0.1.93 bias leaves the Z range: x256 is not one step");
   }
}

/* fxdoom3.h fxd3_state_served (fxdd.c fxd3_classify). DOOM 3's bump pass -
 * unit 0 MODULATE, lighting off, alpha the only channel written - is served
 * in both modes; the vertex mode's palette holds HALF a ratio (only the alpha
 * combine doubles it) and its iterated alpha the per-vertex term, so REPLACE
 * on unit 0 or an R/G/B write gives the wrong value there. */
TEST(the_dot3_emulation_serves_only_the_states_it_reproduces)
{
   const unsigned MOD = FXDM_GL_MODULATE, REP = FXDM_GL_REPLACE;
   const unsigned DECAL = 0x2101u, ADD = 0x0104u, COMBINE = 0x8570u;
   CHECK_EQ_U(FXDM_GL_MODULATE, 0x2100u);
   CHECK_EQ_U(FXDM_GL_REPLACE, 0x1E01u);
   /* DOOM 3 */
   CHECK_EQ_I(fxd3_state_served(FXD3_VERTEX, MOD, 0, 0), 1);
   CHECK_EQ_I(fxd3_state_served(FXD3_DRAW, MOD, 0, 0), 1);
   /* the vertex mode: MODULATE only, no RGB writes */
   CHECK_EQ_I(fxd3_state_served(FXD3_VERTEX, REP, 0, 0), 0);
   CHECK_EQ_I(fxd3_state_served(FXD3_VERTEX, MOD, 1, 0), 0);
   CHECK_EQ_I(fxd3_state_served(FXD3_VERTEX, DECAL, 0, 0), 0);
   CHECK_EQ_I(fxd3_state_served(FXD3_VERTEX, COMBINE, 0, 0), 0);
   /* the draw mode: the dot is in every channel - MODULATE or REPLACE, any mask */
   CHECK_EQ_I(fxd3_state_served(FXD3_DRAW, REP, 1, 0), 1);
   CHECK_EQ_I(fxd3_state_served(FXD3_DRAW, MOD, 1, 0), 1);
   CHECK_EQ_I(fxd3_state_served(FXD3_DRAW, ADD, 0, 0), 0);
   /* lighting: the primary colour is not the white the emulation stands for */
   CHECK_EQ_I(fxd3_state_served(FXD3_VERTEX, MOD, 0, 1), 0);
   CHECK_EQ_I(fxd3_state_served(FXD3_DRAW, MOD, 0, 1), 0);
   {
      /* the vertex mode with REPLACE writes alpha = the halved ratio (no N.L):
       * a flat normal lit at 45 degrees gives 0.5 instead of ~0.71 */
      unsigned int src[256], dst[256];
      int i;
      double vterm = fxd3_vertex_alpha(218, 128, 218);    /* ~0.71 */
      for (i = 0; i < 256; i++)
         src[i] = 0xff8080ffu;                           /* flat normals */
      fxd3_build_palette_ratio(src, 218, 128, 218, 1, dst);
      CHECK(fabs((dst[0] >> 24) / 255.0 - 0.5) < 0.01, "REPLACE would write the ratio/2: 0.5");
      CHECK(fabs(2.0 * ((dst[0] >> 24) / 255.0) * vterm - vterm) < 0.02,
            "MODULATE + the doubled alpha gives N.L");
   }
}

/* fxdoom3.h fxcb_sub_addsigned (fxsetup.h, fx_check_IsInHardware): the
 * Napalm combiner, (mode_a(A) + mode_b(B)) x 1 + 0, shifted, clamped to a
 * byte, optionally inverted - against swrast's own 8-bit formula
 * (swrast/s_texture.c texture_combine: ONE_MINUS = 255 - x, half = 128) over
 * every (A, B), both operations, all four operand pairs and the three scales.
 * The chip's x - 1/2 is modelled as x - 128 (128/255, as swrast's half). */
static int
cb_mode(int m, int x)
{
   switch (m) {
   case FXCB_X:         return x;
   case FXCB_ONE_MINUS: return 255 - x;
   case FXCB_NEG:       return -x;
   default:             return x - 128;
   }
}

static int
cb_chip(int ma, int mb, int inv, int shift, int a, int b)
{
   int s = (cb_mode(ma, a) + cb_mode(mb, b)) * (1 << shift);
   s = s < 0 ? 0 : s > 255 ? 255 : s;
   return inv ? 255 - s : s;
}

static int
cb_gl(int subtract, int i0, int i1, int shift, int a, int b)
{
   int a0 = i0 ? 255 - a : a, a1 = i1 ? 255 - b : b;
   int r = (subtract ? a0 - a1 : a0 + a1 - 128) * (1 << shift);
   return r < 0 ? 0 : r > 255 ? 255 : r;
}

TEST(subtract_and_add_signed_take_a_one_minus_arg1)
{
   int sub, i0, i1, shift;
   for (sub = 0; sub < 2; sub++)
   for (i0 = 0; i0 < 2; i0++)
   for (i1 = 0; i1 < 2; i1++)
   for (shift = 0; shift < 3; shift++) {
      int ma, mb, inv, a, b, worst = 0, worst_old = 0, tol;
      int served = fxcb_sub_addsigned(sub, i0, i1, shift, &ma, &mb, &inv);
      /* 0.1.93: Arg0's operand honoured, Arg1 taken as plain, no inversion */
      int ma_old = i0 ? FXCB_ONE_MINUS : FXCB_X, mb_old = sub ? FXCB_NEG : FXCB_MINUS_HALF;
      for (a = 0; a < 256; a++)
         for (b = 0; b < 256; b++) {
            int gl = cb_gl(sub, i0, i1, shift, a, b);
            int e = abs(cb_chip(ma, mb, inv, shift, a, b) - gl);
            int eo = abs(cb_chip(ma_old, mb_old, 0, shift, a, b) - gl);
            if (e > worst) worst = e;
            if (eo > worst_old) worst_old = eo;
         }
      if (!sub && i0 && i1 && shift) {
         /* ADD_SIGNED of two ONE_MINUS operands, scaled: no setting - software */
         CHECK(!served, "ADD_SIGNED, both ONE_MINUS, scale 2/4: sent to software");
         continue;
      }
      CHECK(served, "every other operand pair has a setting");
      /* exact, except: SUBTRACT !i0 i1 scaled (two halves of 128: one step low
       * before the scale) and ADD_SIGNED i0 i1 unscaled (one step high) */
      tol = (sub && !i0 && i1 && shift) ? (1 << shift)
          : (!sub && i0 && i1) ? 1 : 0;
      if (worst > tol) {
         fprintf(stderr, "    sub=%d i0=%d i1=%d shift=%d: worst %d > %d\n",
                 sub, i0, i1, shift, worst, tol);
         CHECK(0, "the fixed setting is GL's value within the stated steps");
      }
      if (!i1)
         CHECK_EQ_I(worst_old, worst);   /* a plain Arg1: unchanged from 0.1.93 */
      else
         CHECK_EQ_I(worst_old, 255);     /* 0.1.93 took the ONE_MINUS Arg1 as plain */
   }
   {
      /* the audit's example: SUBTRACT, Arg0 0.8 (204), Arg1 0.3 (77) with
       * ONE_MINUS_SRC_COLOR: GL 0.1 (26); 0.1.93 wrote 0.5 (127) */
      int ma, mb, inv;
      fxcb_sub_addsigned(1, 0, 1, 0, &ma, &mb, &inv);
      CHECK_EQ_I(cb_gl(1, 0, 1, 0, 204, 77), 26);
      CHECK_EQ_I(cb_chip(ma, mb, inv, 0, 204, 77), 26);
      CHECK_EQ_I(cb_chip(FXCB_X, FXCB_NEG, 0, 0, 204, 77), 127);
   }
}

#ifdef FXCM_KEEP_ZERO
/* [0.1.94] fxcm_keep - what fxddtex.c fxcmStoreFace keeps of a cube face
 * level. The 0.1.93 audit: a face specified with NULL pixels got NO storage
 * (fxcmStoreFace returned at `!pixels`), and fxDDTexSubImage2D's cube branch
 * stores only where storage exists, so a face filled by glTexSubImage2D or
 * glCopyTexSubImage2D never reached the DOT3 lookups. */
static int
keep_26d6ee5(int level, int base, int w, int h, int pixels)   /* the r10 rule, literally */
{
   if (level != base)
      return FXCM_KEEP_DIMS;
   if (w > FXCM_MAX_STORED || h > FXCM_MAX_STORED || !pixels)
      return (pixels ? FXCM_KEEP_BIG : FXCM_KEEP_DIMS);
   return FXCM_KEEP_TEXELS;
}
#endif

TEST(a_face_specified_without_texels_gets_storage_for_its_sub_images)
{
#ifdef FXCM_KEEP_ZERO
   static const int widths[] = { 1, 2, 64, FXCM_MAX_STORED - 1, FXCM_MAX_STORED,
                                 FXCM_MAX_STORED + 1, 300 };
   int lvl, wi, px, big = 0;
   CHECK(FXCM_KEEP_DIMS != FXCM_KEEP_TEXELS && FXCM_KEEP_DIMS != FXCM_KEEP_ZERO
         && FXCM_KEEP_DIMS != FXCM_KEEP_BIG && FXCM_KEEP_TEXELS != FXCM_KEEP_ZERO
         && FXCM_KEEP_TEXELS != FXCM_KEEP_BIG && FXCM_KEEP_ZERO != FXCM_KEEP_BIG,
         "four distinct answers");
   /* the fix: NULL pixels at the base level -> zeroed storage */
   CHECK(fxcm_keep(0, 0, 32, 32, 0, 0) == FXCM_KEEP_ZERO, "32x32 base level, NULL -> zeroed storage");
   CHECK(keep_26d6ee5(0, 0, 32, 32, 0) == FXCM_KEEP_DIMS, "26d6ee5 kept nothing for it (the bug)");
   CHECK(fxcm_keep(2, 2, 8, 8, 0, 0) == FXCM_KEEP_ZERO, "the base level is BaseLevel, not 0");
   /* unchanged answers */
   CHECK(fxcm_keep(0, 0, 32, 32, 1, 0) == FXCM_KEEP_TEXELS, "texels given -> stored");
   CHECK(fxcm_keep(1, 0, 16, 16, 1, 0) == FXCM_KEEP_DIMS, "a mip level -> dimensions only");
   CHECK(fxcm_keep(0, 1, 32, 32, 1, 0) == FXCM_KEEP_DIMS, "below the base level -> dimensions only");
   CHECK(fxcm_keep(0, 0, FXCM_MAX_STORED + 1, 1, 1, 0) == FXCM_KEEP_BIG, "too wide -> too large");
   CHECK(fxcm_keep(0, 0, 1, FXCM_MAX_STORED + 1, 0, 0) == FXCM_KEEP_BIG, "too tall, NULL -> too large");
   CHECK(fxcm_keep(0, 0, FXCM_MAX_STORED, FXCM_MAX_STORED, 1, 0) == FXCM_KEEP_TEXELS, "256 fits");
   /* a compressed upload is never zero-stored: zeroed texels would be read as
    * a real black face where 0.1.93 (rightly) had no face at all */
   CHECK(fxcm_keep(0, 0, 32, 32, 0, 1) == FXCM_KEEP_DIMS, "glCompressedTexImage2D -> dimensions only");
   CHECK(fxcm_keep(0, 0, 512, 512, 0, 1) == FXCM_KEEP_DIMS, "compressed and large -> not counted as large");
   /* everywhere else the fix agrees with r10, field for field */
   for (lvl = 0; lvl < 3; lvl++)
      for (wi = 0; wi < (int) (sizeof widths / sizeof widths[0]); wi++)
         for (px = 0; px < 2; px++) {
            const int w = widths[wi];
            int now = fxcm_keep(lvl, 0, w, 4, px, 0), old = keep_26d6ee5(lvl, 0, w, 4, px);
            if (lvl == 0 && w <= FXCM_MAX_STORED && !px)
               CHECK(now == FXCM_KEEP_ZERO && old == FXCM_KEEP_DIMS, "the one change");
            else if (!(lvl == 0 && w > FXCM_MAX_STORED && !px))
               CHECK(now == old, "unchanged elsewhere");
            else {
               CHECK(now == FXCM_KEEP_BIG && old == FXCM_KEEP_DIMS, "a NULL large face now counts as large");
               big++;
            }
         }
   CHECK(big == 2, "the too-large widths were reached");
#else
   printf("    NOT RUN: this clone's fxdoom3.h predates ICD 0.1.94 (no fxcm_keep)\n");
#endif
}

TEST(a_dot3_state_change_raises_the_texture_setup_itself)
{
#ifdef FXCM_KEEP_ZERO
   unsigned int a, b;
   /* the audit's scenario: unit 1's cube becomes complete through a cube bind
    * (fxDDTexBind returns early for cube targets): NONE -> DOT3 with no setup
    * pending. 0.1.93 ran none - the TMU kept decoding the normal map as P_8 */
   CHECK(fxd3_resetup(0u /* FXD3S_NONE */, 1u /* FXD3S_DOT3 */, 0) == 1, "NONE -> DOT3: set up");
   CHECK(fxd3_resetup(1u, 3u /* FXD3S_DOT3V */, 0) == 1, "DOT3 -> DOT3V: set up (untextured combine)");
   CHECK(fxd3_resetup(1u, 1u, 0) == 0, "no change: nothing to do");
   CHECK(fxd3_resetup(0u, 1u, 1) == 0, "a setup already pending is not raised (or counted) again");
   for (a = 0; a < 5; a++)
      for (b = 0; b < 5; b++) {
         CHECK(fxd3_resetup(a, b, 0) == (a != b), "every change with nothing pending");
         CHECK(fxd3_resetup(a, b, 1) == 0, "never when already pending");
      }
#else
   printf("    NOT RUN: this clone's fxdoom3.h predates ICD 0.1.94 (no fxd3_resetup)\n");
#endif
}

MUNIT_MAIN("ICD 0.1.93 DOOM 3-class features (fxdoom3.h)", {
   RUN(header_under_test);
   RUN(the_switches_read_their_words_and_default_otherwise);
   RUN(only_a_doom3_image_is_in_the_default_scope);
   RUN(dot8_is_gls_dot3_formula_to_the_byte);
   RUN(the_palette_carries_the_dot_in_alpha_for_every_entry);
   RUN(cube_faces_follow_arb_texture_cube_map_table_3_21);
   RUN(the_nearest_texel_is_clamped_to_the_face);
   RUN(the_mean_direction_weighs_every_sampled_vector_alike);
   RUN(a_large_draw_is_sampled_not_walked);
   RUN(a_constant_light_vector_is_one_light_not_none);
   RUN(normcube_end_to_end_flat_normal_gets_the_lights_z);
   RUN(two_sided_split_is_taken_only_when_the_walks_commute);
   RUN(a_constant_offset_becomes_the_same_depth_steps_in_hardware);
   RUN(the_vertex_mode_splits_n_dot_l_into_a_vertex_term_and_a_bump_ratio);
   RUN(coherence_is_the_length_of_the_mean_unit_vector);
   RUN(the_aa_lod_bias_is_none_auto_or_a_clamped_negative_number);
   RUN(a_dot3_draw_emits_only_the_normal_maps_coordinates);
   RUN(two_sided_split_points_and_lines_take_the_front_state_once);
   RUN(the_depth_bias_reaches_triangles_only);
   RUN(stippled_or_smooth_polygons_keep_the_offset_template);
   RUN(the_chips_bias_is_taken_only_where_glide_does_not_scale_it);
   RUN(the_dot3_emulation_serves_only_the_states_it_reproduces);
   RUN(subtract_and_add_signed_take_a_one_minus_arg1);
   RUN(a_face_specified_without_texels_gets_storage_for_its_sub_images);
   RUN(a_dot3_state_change_raises_the_texture_setup_itself);
})
