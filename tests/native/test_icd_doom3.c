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
   /* RETROGL_CUBEMAP: default skip */
   CHECK_EQ_I(fxcm_mode(NULL, &k), FXCM_SKIP);       CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("stub", &k), FXCM_SKIP);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("off", &k), FXCM_OFF);       CHECK_EQ_I(k, 1);
#ifdef FXCM_FACE
   /* 0.1.94: skies and reflections face by face (test_icd_cubeface.c) */
   CHECK_EQ_I(fxcm_mode("face", &k), FXCM_FACE);     CHECK_EQ_I(k, 1);
   CHECK_EQ_I(fxcm_mode("paraboloid", &k), FXCM_SKIP); CHECK_EQ_I(k, 0);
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
   CHECK(fxzb_applies(0.f, 1.f, 1, 0, 0, 0, &l) && l == 1, "DOOM 3 shadows (0, 1)");
   CHECK(fxzb_applies(0.f, -600.f, 1, 0, 0, 0, &l) && l == -600, "decals (0, -600)");
   CHECK(fxzb_applies(0.f, 600.f, 1, 0, 0, 0, &l) && l == 600, "(0, 600)");
   CHECK(fxzb_applies(0.f, .6f, 1, 0, 0, 0, &l) && l == 1, "rounds to nearest");
   CHECK(fxzb_applies(0.f, -.6f, 1, 0, 0, 0, &l) && l == -1, "rounds to nearest, negative");
   CHECK(fxzb_applies(0.f, 1e9f, 1, 0, 0, 0, &l) && l == 8388607, "clamped to 24 bits");
   /* everything else keeps Mesa's per-triangle path (the old behaviour) */
   l = 7;
   CHECK(!fxzb_applies(-1.f, -2.f, 1, 0, 0, 0, &l) && l == 7, "Quake III (-1,-2): slope term");
   CHECK(!fxzb_applies(0.f, 1.f, 0, 0, 0, 0, &l), "fill offset off");
   CHECK(!fxzb_applies(0.f, 1.f, 1, 1, 0, 0, &l), "line offset on");
   CHECK(!fxzb_applies(0.f, 1.f, 1, 0, 1, 0, &l), "point offset on");
   CHECK(!fxzb_applies(0.f, 1.f, 1, 0, 0, 1, &l), "unfilled polygons");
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
   RUN(normcube_end_to_end_flat_normal_gets_the_lights_z);
   RUN(two_sided_split_is_taken_only_when_the_walks_commute);
   RUN(a_constant_offset_becomes_the_same_depth_steps_in_hardware);
   RUN(the_vertex_mode_splits_n_dot_l_into_a_vertex_term_and_a_bump_ratio);
   RUN(coherence_is_the_length_of_the_mean_unit_vector);
   RUN(the_aa_lod_bias_is_none_auto_or_a_clamped_negative_number);
   RUN(a_dot3_draw_emits_only_the_normal_maps_coordinates);
   RUN(a_face_specified_without_texels_gets_storage_for_its_sub_images);
   RUN(a_dot3_state_change_raises_the_texture_setup_itself);
})
