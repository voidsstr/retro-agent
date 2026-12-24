/* icd_border_real.c - driven by tests/python/test_icd_border_real.py
 *
 * Guards voodoo-cleanroom ICD 0.1.109 (fork retro3dfx-gl, branch
 * retro3dfx-0109-border): a BORDERED texture image (glTexImage1D/2D with
 * border = 1, and glCopyTexImage2D's, which swrast hands to the same
 * Driver.TexImage2D hook) is stored as its INTERIOR instead of being refused.
 * Until 0.1.109 fxddtex.c fxIsTexSupported returned GL_FALSE for Border > 0,
 * fxDDTexImage2D called _mesa_problem and returned: the level kept no texels
 * and no format, and its draw lost the texture.
 *
 * The python side compiles the fork's Mesa core (main/texstore.c, image.c,
 * convolve.c, imports.c, texformat.c, teximage.c, texobj.c, colortab.c,
 * hash.c, texcompress*.c) and the TRUE drivers/glide fxddtex.c, fxcube.c,
 * fxdd.c, fxtris.c and fxtexman.c natively, at a commit exported from the
 * clone's object store, and links this program over them. Every upload goes
 * through fxDDTexImage2D / fxDDTexImage1D exactly as Mesa core calls them:
 * the level's fields initialised WITH the border (teximage.c
 * _mesa_init_teximage_fields: width and height include it), then the hook
 * with the bordered size and the caller's unpack state.
 *
 * It prints one "fact <name> <key>=<value> ..." line per case - the python
 * side asserts the fixed values against the candidate and the old values
 * against the integration it was cut from (15a6742) - and one "ok"/"FAIL"
 * line per self-check that holds on any tree (an unbordered upload).
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include "glheader.h"
#include "mtypes.h"
#include "texformat.h"
#include "texstore.h"
#include "teximage.h"
#include "texobj.h"
#include "texcompress.h"
#include "imports.h"
#include "image.h"
#include "hash.h"
#include "tnl/t_context.h"
#include "fxdrv.h"

/* what the rest of the ICD (fxsetup.c, fxapi.c, fxwgl.c) defines - as in
 * icd_cubeface_real.c; the link ignores unresolved symbols, so a DATA symbol
 * the texture path reads must be defined here */
int fxst_eager = 0;
int fxtc_mode_cur = FXTC_GAME;
unsigned long fxtc_nofxt1, fxtc_stored, fxtc_kept, fxtc_forced, fxtc_fkept[FXTC_WHY_N];
unsigned long fxtc_unforced, fxtc_unforced_tex, fxtc_unforce_fail, fxtc_reforced;
int fxem_mode_cur = FXEM_DOOM3, fxem_known = 1, fxem_exe_d3 = 1, fxem_scope = 1;
int fxd3_mode_cur = FXD3_VERTEX, fxd3_known = 1, fxcm_mode_cur = FXCM_SKIP, fxcm_known = 1;
int fxs2_mode_cur = FXDM_ON, fxs2_known = 1, fxzb_mode_cur = FXDM_ON, fxzb_known = 1;
unsigned long fxd3_draws, fxd3_pals, fxd3_nopal, fxd3_skipped, fxd3_noL, fxd3_vonly;
unsigned long fxcm_skipped, fxcm_faces, fxcm_big, fxs2_draws, fxs2_soft, fxzb_states;
unsigned long fxcm_nulls, fxcm_freed, fxd3_resetups;
unsigned long fxd3p_gen = 1;
unsigned long fxs2_prims, fxzb_inexact, fxd3_unserved, fxd3_tinted, fxcb_soft;
int fxp_enabled = 0;
unsigned long fxp_pipeline_runs, fxp_verts;
unsigned long long fxp_pipeline_cycles;
unsigned long rgl_swaps;
int rgl_armed;
GLfloat _mesa_ubyte_to_float_color_tab[256];

void rgl_log_x(const char *fmt, ...) { (void) fmt; }
void rgl_sync_x(const char *fmt, ...) { (void) fmt; }
int rgl_sync_level_x(void) { return 0; }
void rgl_maybe_arm_x(const char *why) { (void) why; }
void fxShadowInvalidateTexSource(void) { }

static GLcontext *ctx;
static fxMesaContext fxm;
static int fails;

#define CHECK(cond, ...) do { if (cond) { printf("ok   "); } else { printf("FAIL "); fails++; } \
                              printf(__VA_ARGS__); printf("\n"); } while (0)

/* Mesa core's part of glTexImage1D/2D (teximage.c, error checks aside): the
 * image emptied, its fields initialised with the BORDER INCLUDED in w/h */
static struct gl_texture_image *
core_image(struct gl_texture_object *obj, GLenum target, GLint level, GLint ifmt, int w, int h,
           int border)
{
   struct gl_texture_image *img = obj->Image[0][level];
   if (!img) {
      img = ctx->Driver.NewTextureImage(ctx);
      _mesa_set_tex_image(obj, target, level, img);
   }
   else if (img->Data && !img->IsClientData)
      MESA_PBUFFER_FREE(img->Data);
   img->Data = NULL;
   img->TexFormat = &_mesa_null_texformat;
   img->FetchTexelc = NULL;
   img->FetchTexelf = NULL;
   img->IsCompressed = 0;
   img->CompressedSize = 0;
   _mesa_init_teximage_fields(ctx, target, img, w, h, 1, border, ifmt);
   return img;
}

static struct gl_texture_image *
upload(struct gl_texture_object *obj, GLenum target, GLint ifmt, GLenum fmt, int w, int h,
       int border, const void *px, const struct gl_pixelstore_attrib *unpack)
{
   struct gl_texture_image *img = core_image(obj, target, 0, ifmt, w, h, border);
   if (target == GL_TEXTURE_1D)
      fxDDTexImage1D(ctx, target, 0, ifmt, w, border, fmt, GL_UNSIGNED_BYTE, px, unpack, obj, img);
   else
      fxDDTexImage2D(ctx, target, 0, ifmt, w, h, border, fmt, GL_UNSIGNED_BYTE, px, unpack,
                     obj, img);
   if (img->TexFormat && img->TexFormat != &_mesa_null_texformat && !img->FetchTexelc)
      img->FetchTexelc = img->TexFormat->FetchTexel2D;
   obj->Complete = GL_FALSE;
   return img;
}

/* the stored level is what the same call made of an UNBORDERED texture of the
 * interior: same format, same fields, same Glide format and size, same bytes */
static int
same_level(const struct gl_texture_image *a, const struct gl_texture_image *b)
{
   const tfxMipMapLevel *ma = FX_MIPMAP_DATA(a), *mb = FX_MIPMAP_DATA(b);
   size_t n;
   if (!a->Data || !b->Data || a->TexFormat != b->TexFormat || !ma || !mb)
      return 0;
   if (a->Width != b->Width || a->Height != b->Height || a->Border != b->Border
       || a->Width2 != b->Width2 || a->Height2 != b->Height2 || a->WidthLog2 != b->WidthLog2
       || a->HeightLog2 != b->HeightLog2 || a->_IsPowerOfTwo != b->_IsPowerOfTwo
       || a->IntFormat != b->IntFormat || a->Format != b->Format)
      return 0;
   if (ma->glideFormat != mb->glideFormat || ma->width != mb->width || ma->height != mb->height
       || ma->wScale != mb->wScale || ma->hScale != mb->hScale)
      return 0;
   n = (size_t) ma->width * ma->height * a->TexFormat->TexelBytes;
   return memcmp(a->Data, b->Data, n) == 0;
}

/* texels of the stored level whose fetch is not the interior's RGBA (exact:
 * the cases use RGBA8 on a 32-bit Voodoo5, stored as ARGB8888) */
static int
interior_bad(const struct gl_texture_image *img, const GLubyte *interior, int w, int h)
{
   int x, y, c, bad = 0;
   if (!img->Data || !img->FetchTexelc)
      return -1;
   for (y = 0; y < h; y++)
      for (x = 0; x < w; x++) {
         GLchan got[4];
         img->FetchTexelc(img, x, y, 0, got);
         for (c = 0; c < 4; c++)
            if (got[c] != interior[(y * w + x) * 4 + c]) {
               bad++;
               break;
            }
      }
   return bad;
}

static void
fact(const char *name, const struct gl_texture_image *img, int ibad, int same)
{
   const tfxMipMapLevel *m = FX_MIPMAP_DATA(img);
   printf("fact %s stored=%d formatted=%d border=%d width=%d height=%d width2=%d height2=%d "
          "mml_w=%d mml_h=%d interior_bad=%d same_as_unbordered=%d\n", name, img->Data != NULL,
          img->TexFormat != NULL && img->TexFormat != &_mesa_null_texformat, img->Border,
          img->Width, img->Height, img->Width2, img->Height2, m ? m->width : -1,
          m ? m->height : -1, ibad, same);
}

/* a bordered source: border texels 0xEE.., interior distinct (x, y, x^y, 255 - x) */
static void
make_src(GLubyte *dst, int rowlen, int w, int h, int b, int oneD, int bpp)
{
   int x, y, c;
   for (y = 0; y < h; y++)
      for (x = 0; x < rowlen; x++) {
         GLubyte *p = dst + ((size_t) y * rowlen + x) * bpp;
         const int ix = x - b, iy = oneD ? y : y - b;
         const int inside = x < w && ix >= 0 && ix < w - 2 * b &&
                            (oneD || (iy >= 0 && iy < h - 2 * b));
         for (c = 0; c < bpp; c++)
            p[c] = inside ? (GLubyte) (c == 0 ? 3 * ix + 1 : c == 1 ? 5 * iy + 2 :
                                       c == 2 ? (ix ^ iy) + 7 : 255 - ix)
                          : (GLubyte) (0xEE - c);
      }
}

static void
interior_of(GLubyte *dst, const GLubyte *src, int rowlen, int w, int h, int b, int oneD, int bpp)
{
   int x, y;
   const int iw = w - 2 * b, ih = oneD ? h : h - 2 * b, oy = oneD ? 0 : b;
   for (y = 0; y < ih; y++)
      for (x = 0; x < iw; x++)
         memcpy(dst + ((size_t) y * iw + x) * bpp, src + ((size_t) (y + oy) * rowlen + x + b) * bpp,
                bpp);
}

static void
one_case(const char *name, GLenum target, GLint ifmt, GLenum fmt, int bpp, int w, int h,
         int b, int rowlen, int align)
{
   const int oneD = target == GL_TEXTURE_1D;
   const int iw = w - 2 * b, ih = oneD ? 1 : h - 2 * b;
   const int srcrow = rowlen ? rowlen : w;
   GLubyte *src = calloc((size_t) srcrow * h * bpp + 64, 1);
   GLubyte *in = calloc((size_t) iw * ih * bpp + 64, 1);
   GLubyte *rgba = calloc((size_t) iw * ih * 4 + 64, 1);
   struct gl_pixelstore_attrib up, up0;
   struct gl_texture_object *bo = _mesa_new_texture_object(ctx, 1000, target);
   struct gl_texture_object *uo = _mesa_new_texture_object(ctx, 1001, target);
   struct gl_texture_image *bi, *ui;
   int i, ibad;

   make_src(src, srcrow, w, h, b, oneD, bpp);
   interior_of(in, src, srcrow, w, h, b, oneD, bpp);
   memset(&up, 0, sizeof up);
   up.Alignment = align;
   up.RowLength = rowlen;
   up0 = up;
   bi = upload(bo, target, ifmt, fmt, w, h, b, src, &up);
   /* the caller's unpack state is not changed by the call */
   CHECK(memcmp(&up, &up0, sizeof up) == 0, "%s: the caller's unpack state is untouched", name);
   memset(&up, 0, sizeof up);
   up.Alignment = align;
   ui = upload(uo, target, ifmt, fmt, iw, ih, 0, in, &up);
   CHECK(ui->Data != NULL && ui->Border == 0 && ui->Width == iw,
         "%s: the unbordered %dx%d interior is stored (any tree)", name, iw, ih);
   for (i = 0; i < iw * ih; i++) {
      if (bpp == 4)
         memcpy(rgba + i * 4, in + i * 4, 4);
      else {   /* GL_LUMINANCE source into GL_RGBA8: L,L,L,1 */
         rgba[i * 4] = rgba[i * 4 + 1] = rgba[i * 4 + 2] = in[i];
         rgba[i * 4 + 3] = 255;
      }
   }
   ibad = interior_bad(bi, rgba, iw, ih);
   fact(name, bi, ibad, bi->Data ? same_level(bi, ui) : 0);
   free(src);
   free(in);
   free(rgba);
}

int
main(void)
{
   int i;

   setvbuf(stdout, NULL, _IOLBF, 0);
   for (i = 0; i < 256; i++)
      _mesa_ubyte_to_float_color_tab[i] = (float) i / 255.0F;
   ctx = (GLcontext *) calloc(1, sizeof(GLcontext));
   fxm = (fxMesaContext) calloc(1, sizeof(struct tfxMesaContext));
   ctx->DriverCtx = fxm;
   fxm->glCtx = ctx;
   fxm->type = GR_SSTTYPE_Voodoo5;
   fxm->HaveTexFmt = FXTRUE;
   fxm->haveTwoTMUs = GL_TRUE;
   fxm->colDepth = 32;
   fxm->HaveCmbExt = FXTRUE;
   ctx->Shared = (struct gl_shared_state *) calloc(1, sizeof(struct gl_shared_state));
   ctx->Shared->TexObjects = _mesa_NewHashTable();
   ctx->Driver.ChooseTextureFormat = fxDDChooseTextureFormat;
   ctx->Driver.NewTextureImage = _mesa_new_texture_image;
   ctx->Driver.CompressedTextureSize = _mesa_compressed_texture_size;
   ctx->Extensions.ARB_texture_compression = GL_TRUE;
   ctx->Extensions.TDFX_texture_compression_FXT1 = GL_TRUE;
   ctx->Extensions.EXT_texture_compression_s3tc = GL_TRUE;
   ctx->Const.MaxTextureLevels = 12;
   ctx->Const.MaxCubeTextureLevels = 12;
   ctx->Const.Max3DTextureLevels = 9;
   ctx->RenderMode = GL_RENDER;
   ctx->Color._DrawDestMask = DD_BACK_LEFT_BIT;

   /* name, target, internal format, source format, bytes/texel, bordered w x h,
    * border, unpack RowLength (0 = the image's width), unpack alignment */
   one_case("2d_rgba_10x10", GL_TEXTURE_2D, GL_RGBA8, GL_RGBA, 4, 10, 10, 1, 0, 4);
   one_case("2d_rgba_18x10_rowlen24", GL_TEXTURE_2D, GL_RGBA8, GL_RGBA, 4, 18, 10, 1, 24, 4);
   one_case("2d_rgba_66x3_rescaled", GL_TEXTURE_2D, GL_RGBA8, GL_RGBA, 4, 66, 3, 1, 0, 4);
   one_case("2d_lum_10x6_align1", GL_TEXTURE_2D, GL_RGBA8, GL_LUMINANCE, 1, 10, 6, 1, 0, 1);
   one_case("1d_rgba_34", GL_TEXTURE_1D, GL_RGBA8, GL_RGBA, 4, 34, 1, 1, 0, 4);

   printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
   return fails ? 1 : 0;
}
