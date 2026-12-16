/* icd_cubestore_real.c - driven by tests/python/test_icd_cube_store_real_mesa.py
 *
 * Guards voodoo-cleanroom ICD 0.1.93 r10's cube-face store (fork
 * retro3dfx-gl, src/mesa/drivers/glide/fxddtex.c fxcm_store) with the REAL
 * Mesa 6.2 texture store: the python side compiles the fork's own
 * main/texstore.c, image.c, convolve.c, imports.c, texformat.c and
 * teximage.c natively and generates cubestore_extract.inc from the TRUE
 * source - fxcm_store verbatim from fxddtex.c, and fxcm_sample, the
 * FXCM_KIND block, fxcm_kinds, fxcmForget and fxcm_kind verbatim from
 * fxsetup.c - so this program runs the code the ICD runs.
 *
 * The defect (the 0.1.93 audit, verified): the faces were stored with the
 * RGBA format's own StoreImage (_mesa_texstore_rgba) and the BASE format,
 * which copies components_in_format(base) bytes per texel of an image it has
 * already expanded to four. DOOM 3's GL_RGB8 normalisation cube was squashed
 * into 3/4 of every row and the last quarter never written; neither the
 * normalisation nor the one-colour ambient cube could be recognised.
 *
 * Prints one "ok"/"FAIL" line per check and exits non-zero on any FAIL.
 * The OLD call is run as well and must be WRONG - proof that this harness can
 * see the defect at all.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "glheader.h"
#include "mtypes.h"
#include "texformat.h"
#include "texstore.h"
#include "teximage.h"
#include "imports.h"
#include "image.h"
#include "fxdoom3.h"

/* fxddtex.c / fxsetup.c reference these; the extracted functions are static */
#define MESA_PBUFFER_ALLOC(n) malloc(n)
#define MESA_PBUFFER_FREE(p) free(p)

#include "cubestore_extract.inc"

GLfloat _mesa_ubyte_to_float_color_tab[256];   /* context.c one_time_init fills it */
static GLcontext *ctx;
static struct gl_pixelstore_attrib unpack;
static int fails;

#define CHECK(cond, ...) do { if (cond) { printf("ok   "); } else { printf("FAIL "); fails++; } \
                              printf(__VA_ARGS__); printf("\n"); } while (0)

/* DOOM 3 Image_init.cpp getCubeVector (InvSqrt -> 1/sqrt) */
static void
cube_vector(int i, int n, int x, int y, float *v)
{
   float s = ((float) x + 0.5f) / (float) n, t = ((float) y + 0.5f) / (float) n;
   float sc = s * 2.0f - 1.0f, tc = t * 2.0f - 1.0f, m;
   switch (i) {
   case 0: v[0] = 1.0f;  v[1] = -tc;  v[2] = -sc;  break;
   case 1: v[0] = -1.0f; v[1] = -tc;  v[2] = sc;   break;
   case 2: v[0] = sc;    v[1] = 1.0f; v[2] = tc;   break;
   case 3: v[0] = sc;    v[1] = -1.0f; v[2] = -tc; break;
   case 4: v[0] = sc;    v[1] = -tc;  v[2] = 1.0f; break;
   default: v[0] = -sc;  v[1] = -tc;  v[2] = -1.0f; break;
   }
   m = 1.0f / sqrtf(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
   v[0] *= m; v[1] *= m; v[2] *= m;
}

/* a face image as _mesa_init_teximage_fields + fxcmStoreFace leave it */
static void
face_init(struct gl_texture_image *img, GLint intFmt, int w, int h, GLubyte fill)
{
   memset(img, 0, sizeof *img);
   img->Format = _mesa_base_tex_format(ctx, intFmt);
   img->IntFormat = intFmt;
   img->Width = w; img->Height = h; img->Depth = 1;
   img->TexFormat = &_mesa_texformat_rgba;
   img->Data = malloc(w * h * 4);
   memset(img->Data, fill, w * h * 4);
}

/* GL's expansion of an RGBA source texel to a base format, as four bytes */
static void
expand(GLenum base, const GLubyte *s, GLubyte *o)
{
   switch (base) {
   case GL_RGBA: o[0] = s[0]; o[1] = s[1]; o[2] = s[2]; o[3] = s[3]; break;
   case GL_RGB: o[0] = s[0]; o[1] = s[1]; o[2] = s[2]; o[3] = 255; break;
   case GL_LUMINANCE: o[0] = o[1] = o[2] = s[0]; o[3] = 255; break;
   case GL_LUMINANCE_ALPHA: o[0] = o[1] = o[2] = s[0]; o[3] = s[3]; break;
   case GL_ALPHA: o[0] = o[1] = o[2] = 0; o[3] = s[3]; break;
   default /* GL_INTENSITY */: o[0] = o[1] = o[2] = o[3] = s[0]; break;
   }
}

static int
face_matches(const struct gl_texture_image *img, GLenum base, const GLubyte *src,
             int sx, int sy, int sw, int sh, GLubyte fill)
{
   int x, y, c, bad = 0;
   for (y = 0; y < img->Height; y++)
      for (x = 0; x < img->Width; x++) {
         const GLubyte *p = (const GLubyte *) img->Data + (y * img->Width + x) * 4;
         GLubyte want[4];
         if (x >= sx && x < sx + sw && y >= sy && y < sy + sh)
            expand(base, src + ((y - sy) * sw + (x - sx)) * 4, want);
         else
            want[0] = want[1] = want[2] = want[3] = fill;
         for (c = 0; c < 4; c++)
            if (p[c] != want[c])
               bad++;
      }
   return bad;
}

static void
forget_all(void)
{
   memset(fxcm_kind_obj, 0, sizeof fxcm_kind_obj);
   memset(fxcm_kind_name, 0, sizeof fxcm_kind_name);
   fxcm_kind_next = 0;
}

int
main(void)
{
   static GLubyte norm[6][32 * 32 * 4];
   static GLubyte amb[2 * 2 * 4];
   static GLubyte rnd[7 * 5 * 4], sub[3 * 2 * 4];
   static const struct { GLint fmt; const char *name; } bases[] = {
      { GL_RGBA8, "GL_RGBA8" }, { GL_RGB8, "GL_RGB8" }, { GL_LUMINANCE8, "GL_LUMINANCE8" },
      { GL_LUMINANCE8_ALPHA8, "GL_LUMINANCE8_ALPHA8" }, { GL_ALPHA8, "GL_ALPHA8" },
      { GL_INTENSITY8, "GL_INTENSITY8" },
   };
   struct gl_texture_image nimg[6], aimg[6], img, old;
   struct gl_texture_object nobj, aobj;
   int f, x, y, i, bad;

   for (i = 0; i < 256; i++)
      _mesa_ubyte_to_float_color_tab[i] = (float) i / 255.0F;
   ctx = (GLcontext *) calloc(1, sizeof(GLcontext));
   memset(&unpack, 0, sizeof unpack);
   unpack.Alignment = 4;   /* GL's default: a 7-texel RGBA row is 28 bytes, aligned */

   /* DOOM 3 makeNormalizeVectorCubeMap: GL_RGB8 faces, RGBA/UNSIGNED_BYTE data */
   for (f = 0; f < 6; f++)
      for (y = 0; y < 32; y++)
         for (x = 0; x < 32; x++) {
            float v[3];
            cube_vector(f, 32, x, y, v);
            norm[f][4 * (y * 32 + x) + 0] = (GLubyte) (128 + 127 * v[0]);
            norm[f][4 * (y * 32 + x) + 1] = (GLubyte) (128 + 127 * v[1]);
            norm[f][4 * (y * 32 + x) + 2] = (GLubyte) (128 + 127 * v[2]);
            norm[f][4 * (y * 32 + x) + 3] = 255;
         }
   memset(&nobj, 0, sizeof nobj);
   nobj.Name = 7; nobj.BaseLevel = 0;
   bad = 0;
   for (f = 0; f < 6; f++) {
      face_init(&nimg[f], GL_RGB8, 32, 32, 0xA5);
      if (!fxcm_store(ctx, &nimg[f], 0, 0, 32, 32, GL_RGBA, GL_UNSIGNED_BYTE, norm[f], &unpack))
         bad += 1000;
      bad += face_matches(&nimg[f], GL_RGB, norm[f], 0, 0, 32, 32, 0);
      nobj.Image[f][0] = &nimg[f];
   }
   CHECK(bad == 0, "normalisation cube (32x32x6 GL_RGB8): every byte the GL expansion (%d wrong)", bad);
   forget_all();
   CHECK(fxcm_kind(&nobj) == FXCM_KIND_NORM, "fxcm_kind(normalisation cube) = NORM");

   /* DOOM 3 R_AmbientNormalImage under image_useNormalCompression 1 */
   for (i = 0; i < 4; i++) {
      amb[4 * i + 0] = 127; amb[4 * i + 1] = 29; amb[4 * i + 2] = 227; amb[4 * i + 3] = 255;
   }
   memset(&aobj, 0, sizeof aobj);
   aobj.Name = 8; aobj.BaseLevel = 0;
   for (f = 0; f < 6; f++) {
      face_init(&aimg[f], GL_RGB8, 2, 2, 0xA5);
      fxcm_store(ctx, &aimg[f], 0, 0, 2, 2, GL_RGBA, GL_UNSIGNED_BYTE, amb, &unpack);
      aobj.Image[f][0] = &aimg[f];
   }
   CHECK(fxcm_kind(&aobj) == FXCM_KIND_CONST, "fxcm_kind(2x2 ambient cube) = CONST");
   CHECK(fxcm_kinds[FXCM_KIND_NORM] == 1 && fxcm_kinds[FXCM_KIND_CONST] == 1,
         "fxcm_kinds counts one normalisation and one one-colour cube (%lu, %lu)",
         fxcm_kinds[FXCM_KIND_NORM], fxcm_kinds[FXCM_KIND_CONST]);

   /* re-specify the normalisation cube in place as one colour: without
    * fxcmForget the cache (object + name) would still say NORM */
   for (f = 0; f < 6; f++) {
      fxcmForget(&nobj);
      fxcm_store(ctx, &nimg[f], 0, 0, 2, 2, GL_RGBA, GL_UNSIGNED_BYTE, amb, &unpack);
      memset(nimg[f].Data, 0, 32 * 32 * 4);
      for (i = 0; i < 32 * 32; i++)
         memcpy((GLubyte *) nimg[f].Data + 4 * i, amb, 4);
   }
   CHECK(fxcm_kind(&nobj) == FXCM_KIND_CONST, "a re-specified cube is classified again (fxcmForget)");

   /* every colour base: an odd-width face of distinct texels */
   srand(1234);
   for (i = 0; i < (int) sizeof rnd; i++)
      rnd[i] = (GLubyte) (rand() & 0xff);
   for (i = 0; i < (int) (sizeof bases / sizeof bases[0]); i++) {
      face_init(&img, bases[i].fmt, 7, 5, 0xA5);
      fxcm_store(ctx, &img, 0, 0, 7, 5, GL_RGBA, GL_UNSIGNED_BYTE, rnd, &unpack);
      bad = face_matches(&img, img.Format, rnd, 0, 0, 7, 5, 0);
      CHECK(bad == 0, "%s 7x5 face: every byte the GL expansion (%d wrong)", bases[i].name, bad);
      free(img.Data);
   }

   /* a sub-image (fxDDTexSubImage2D's cube branch): only its rectangle changes */
   for (i = 0; i < (int) sizeof sub; i++)
      sub[i] = (GLubyte) (200 + i);
   face_init(&img, GL_RGB8, 7, 5, 0x11);
   fxcm_store(ctx, &img, 2, 1, 3, 2, GL_RGBA, GL_UNSIGNED_BYTE, sub, &unpack);
   bad = face_matches(&img, GL_RGB, sub, 2, 1, 3, 2, 0x11);
   CHECK(bad == 0, "GL_RGB8 sub-image 3x2 at (2,1) of a 7x5 face: exact, the rest untouched (%d wrong)", bad);
   free(img.Data);

   /* the 975be02 call - must be WRONG, or this harness cannot see the defect */
   face_init(&old, GL_RGB8, 32, 32, 0xA5);
   old.TexFormat->StoreImage(ctx, 2, old.Format, old.TexFormat, old.Data, 0, 0, 0, 32 * 4, 0,
                             32, 32, 1, GL_RGBA, GL_UNSIGNED_BYTE, norm[4], &unpack);
   bad = face_matches(&old, GL_RGB, norm[4], 0, 0, 32, 32, 0);
   CHECK(bad > 0, "the 0.1.93 store (base GL_RGB into _mesa_texstore_rgba) is wrong here (%d wrong bytes)", bad);
   free(old.Data);

   printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
   return fails ? 1 : 0;
}
