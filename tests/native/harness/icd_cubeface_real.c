/* icd_cubeface_real.c - driven by tests/python/test_icd_cubeface_real_driver.py
 *
 * Guards voodoo-cleanroom ICD 0.1.94's cube path (fork retro3dfx-gl, branch
 * retro3dfx-094-cube) by RUNNING the driver's own texture code on the host:
 * the python side compiles the fork's main/texstore.c, image.c, convolve.c,
 * imports.c, texformat.c, teximage.c, texobj.c, colortab.c, hash.c and the
 * three texcompress*.c natively, together with the TRUE drivers/glide
 * fxddtex.c, fxcube.c, fxdd.c, fxtris.c and fxtexman.c (whole files), and
 * extracts fxsetup.c's cube-kind block (fxcm_sample, fxcm_kind, fxcmForget)
 * verbatim into cubeface_extract.inc. Nothing the checks below exercise is a
 * model: the face uploads go through fxDDTexImage2D / fxDDTexSubImage2D /
 * fxDDCompressedTexImage2D, the deletes through fxDDTexDel, the state checks
 * through fx_check_IsInHardware and fxCheckIsInHardware.
 *
 * What it proves:
 *  - EVERY base format, both copies of a cube face (RETROGL_CUBEMAP=face):
 *    the system copy the DOT3 lookups read (fxcm_store, 0.1.93 r10) holds
 *    GL's expansion byte for byte, and the hidden 2D face texture the card
 *    samples (fxcube.c fxcfTexImage) holds EXACTLY what a 2D texture given
 *    the same call holds - same format, same bytes, same Glide format - and
 *    decodes to GL's expansion within the stored format's precision; the
 *    same for a mip level and a sub-image;
 *  - audit finding: a face specified with NULL pixels and filled by sub-images
 *    reaches the lookups (0.1.93 kept no storage: the sub-image was lost),
 *    and DOOM 3's normalisation cube built that way is recognised;
 *  - a compressed face still keeps its dimensions only (never zero texels);
 *  - audit finding: a deleted cube is freed - heap back to its baseline, in
 *    the default (skip) mode and in face mode - and forgotten by the
 *    cube-kind cache (0.1.93 leaked every one);
 *  - audit finding: fx_check_IsInHardware on a DOT3 draw whose cube's levels
 *    start at 1 does not dereference the missing level 0 (run in a child
 *    process: 0.1.93 died of SIGSEGV there);
 *  - audit finding: a DOT3-state change made by a cube bind raises the
 *    texture setup itself in fxCheckIsInHardware (0.1.93 left it unset) -
 *    also for a face draw whose faces are already in step, where nothing
 *    else raises it;
 *  - a PALETTED cube (GL_COLOR_INDEX8): its hidden faces hold what a 2D
 *    texture of the same call holds but carry no palette, so a face draw is
 *    refused with the shared palette off (fork 21ecaae, fxcf_palette_ok) and
 *    allowed with it on.
 *
 * Builds against an older fork too (the counters and the palette reason are
 * defined here when the fork lacks them), so the same program shows which
 * checks the earlier code fails: 16 on 78d7cc3, 1 on 6639574.
 *
 * Prints one "ok"/"FAIL" line per check and exits non-zero on any FAIL.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <math.h>
#include <malloc.h>
#include <unistd.h>
#include <sys/wait.h>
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
#include "fxcube.h"

/* ------------------------------------------------------------------ */
/* what the rest of the ICD (fxsetup.c, fxapi.c, fxwgl.c) defines       */
/* ------------------------------------------------------------------ */
int fxst_eager = 0;
int fxtc_mode_cur = FXTC_GAME;
unsigned long fxtc_nofxt1, fxtc_stored, fxtc_kept, fxtc_forced, fxtc_fkept[FXTC_WHY_N];
unsigned long fxtc_unforced, fxtc_unforced_tex, fxtc_unforce_fail, fxtc_reforced;
int fxem_mode_cur = FXEM_DOOM3, fxem_known = 1, fxem_exe_d3 = 1, fxem_scope = 1;
int fxd3_mode_cur = FXD3_VERTEX, fxd3_known = 1, fxcm_mode_cur = FXCM_FACE, fxcm_known = 1;
int fxs2_mode_cur = FXDM_ON, fxs2_known = 1, fxzb_mode_cur = FXDM_ON, fxzb_known = 1;
unsigned long fxd3_draws, fxd3_pals, fxd3_nopal, fxd3_skipped, fxd3_noL, fxd3_vonly;
unsigned long fxcm_skipped, fxcm_faces, fxcm_big, fxs2_draws, fxs2_soft, fxzb_states;
/* the 0.1.94 counters: defined here so this harness also builds against an
 * older fork (the failing-first run) */
unsigned long fxcm_nulls, fxcm_freed, fxd3_resetups;
/* [0.1.94 integration] what the OTHER 0.1.94 tracks' changes to the driver
 * files compiled here reference, all defined in fxsetup.c (not compiled): the
 * palette track's source-palette generation (fxddtex.c fxDDTexPalette and
 * fxDDTexDel bump it) and the auditfix group's counters (fxdd.c, fxtris.c).
 * The link ignores unresolved symbols (the harness drives the texture paths
 * only), so a missing DATA symbol is address 0 and the first fxDDTexDel died
 * of SIGSEGV on the merged tree. */
unsigned long fxd3p_gen = 1;
unsigned long fxs2_prims, fxzb_inexact, fxd3_unserved, fxd3_tinted, fxcb_soft;
int fxp_enabled = 0;
unsigned long fxp_pipeline_runs, fxp_verts;
unsigned long long fxp_pipeline_cycles;
unsigned long rgl_swaps;
int rgl_armed;
GLfloat _mesa_ubyte_to_float_color_tab[256];

void rgl_log_x(const char *fmt, ...)
{
   va_list ap;
   va_start(ap, fmt);
   printf("     log: ");
   vprintf(fmt, ap);
   printf("\n");
   va_end(ap);
}
void rgl_sync_x(const char *fmt, ...) { (void) fmt; }
int rgl_sync_level_x(void) { return 0; }
void rgl_maybe_arm_x(const char *why) { (void) why; }
void fxShadowInvalidateTexSource(void) { }

#include "cubeface_extract.inc"   /* fxsetup.c: fxcm_sample, FXCM_KIND block, fxcmForget, fxcm_kind */

#ifndef FXD3_WHY_CF_PALETTE
#define FXD3_WHY_CF_PALETTE 6   /* a fork before the palette guard: the value the guard gives it */
#endif

/* ------------------------------------------------------------------ */
static GLcontext *ctx;
static fxMesaContext fxm;
static struct gl_pixelstore_attrib unpack;
static int fails;

#define CHECK(cond, ...) do { if (cond) { printf("ok   "); } else { printf("FAIL "); fails++; } \
                              printf(__VA_ARGS__); printf("\n"); } while (0)

/* Mesa core's part of glTexImage2D (teximage.c _mesa_TexImage2D, error checks
 * aside): the image, emptied, its fields initialised, then the driver hook,
 * then the default fetch functions */
static struct gl_texture_image *
core_image(struct gl_texture_object *obj, GLenum target, GLint level, GLint ifmt, int w, int h)
{
   const int f = target == GL_TEXTURE_2D ? 0 : (int) (target - GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB);
   struct gl_texture_image *img = obj->Image[f][level];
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
   _mesa_init_teximage_fields(ctx, target, img, w, h, 1, 0, ifmt);
   return img;
}

static void
core_after(struct gl_texture_object *obj, struct gl_texture_image *img)
{
   if (!img->FetchTexelc)
      img->FetchTexelc = img->TexFormat->FetchTexel2D;
   if (!img->FetchTexelf)
      img->FetchTexelf = img->TexFormat->FetchTexel2Df;
   obj->Complete = GL_FALSE;
}

static struct gl_texture_image *
tex_image(struct gl_texture_object *obj, GLenum target, GLint level, GLint ifmt, int w, int h,
          const void *px)
{
   struct gl_texture_image *img = core_image(obj, target, level, ifmt, w, h);
   fxDDTexImage2D(ctx, target, level, ifmt, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, px, &unpack,
                  obj, img);
   core_after(obj, img);
   return img;
}

static void
tex_sub(struct gl_texture_object *obj, GLenum target, GLint level, int x, int y, int w, int h,
        const void *px)
{
   const int f = target == GL_TEXTURE_2D ? 0 : (int) (target - GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB);
   /* Mesa core: a NULL or empty sub-image is a no-op before the driver */
   fxDDTexSubImage2D(ctx, target, level, x, y, w, h, GL_RGBA, GL_UNSIGNED_BYTE, px, &unpack,
                     obj, obj->Image[f][level]);
}

static struct gl_texture_image *
tex_compressed(struct gl_texture_object *obj, GLenum target, GLint level, GLint ifmt, int w,
               int h, int size, const void *data)
{
   struct gl_texture_image *img = core_image(obj, target, level, ifmt, w, h);
   fxDDCompressedTexImage2D(ctx, target, level, ifmt, w, h, 0, size, data, obj, img);
   core_after(obj, img);
   return img;
}

/* glDeleteTextures: Mesa unlinks the object, then the driver hook frees it */
static void
delete_tex(struct gl_texture_object *obj)
{
   _mesa_remove_texture_object(ctx, obj);
   fxDDTexDel(ctx, obj);
}

/* GL's expansion of an RGBA source texel to a base format, as R,G,B,A */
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

/* bytes of the system copy (R,G,B,A per texel) that differ from GL's
 * expansion of src inside the rectangle and from `fill` outside it */
static int
sys_bad(const struct gl_texture_image *img, GLenum base, const GLubyte *src,
        int sx, int sy, int sw, int sh, const GLubyte *outside)
{
   int x, y, c, bad = 0;
   if (!img->Data)
      return -1;
   for (y = 0; y < img->Height; y++)
      for (x = 0; x < img->Width; x++) {
         const GLubyte *p = (const GLubyte *) img->Data + (y * img->Width + x) * 4;
         GLubyte want[4];
         if (x >= sx && x < sx + sw && y >= sy && y < sy + sh)
            expand(base, src + ((y - sy) * sw + (x - sx)) * 4, want);
         else
            memcpy(want, outside + (y * img->Width + x) * 4, 4);
         for (c = 0; c < 4; c++)
            if (p[c] != want[c])
               bad++;
      }
   return bad;
}

/* the precision a stored format keeps of each channel: the largest |decoded -
 * expanded| Mesa 6.2's truncating store and its fetch (q * 255 / max) can
 * give; -1 = a one-bit channel, which Mesa 6.2 stores as "any non-zero value
 * is 1" (colormac.h PACK_COLOR_1555: (A) ? 0x8000 : 0) - so exactly: a != 0
 * -> 255, a == 0 -> 0 */
static void
tolerance(GLint mesaFormat, int tol[4])
{
   int c;
   for (c = 0; c < 4; c++)
      tol[c] = 0;
   switch (mesaFormat) {
   case MESA_FORMAT_RGB565: tol[0] = 7; tol[1] = 3; tol[2] = 7; break;
   case MESA_FORMAT_ARGB4444: tol[0] = tol[1] = tol[2] = tol[3] = 15; break;
   case MESA_FORMAT_ARGB1555: tol[0] = tol[1] = tol[2] = 7; tol[3] = -1; break;
   default: break;
   }
}

/* texels of a stored (uncompressed) level whose decode through its own
 * format's fetch is outside that format's precision of GL's expansion */
static int
decode_bad(const struct gl_texture_image *img, GLenum base, const GLubyte *src, int w, int h)
{
   int x, y, c, bad = 0, tol[4];
   tolerance(img->TexFormat->MesaFormat, tol);
   for (y = 0; y < h; y++)
      for (x = 0; x < w; x++) {
         GLchan got[4];
         GLubyte want[4];
         img->TexFormat->FetchTexel2D(img, x, y, 0, got);
         expand(base, src + (y * w + x) * 4, want);
         for (c = 0; c < 4; c++) {
            int d = (int) got[c] - (int) want[c];
            if (tol[c] < 0 ? got[c] != (want[c] ? 255 : 0) : (d < -tol[c] || d > tol[c])) {
               bad++;
               break;
            }
         }
      }
   return bad;
}

/* the level `lvl` of a hidden face is what the same call made of a 2D texture */
static int
same_level(const struct gl_texture_image *a, const struct gl_texture_image *b, char *why)
{
   const tfxMipMapLevel *ma, *mb;
   size_t n;
   if (!a || !b) { strcpy(why, "missing level"); return 0; }
   if (a->TexFormat != b->TexFormat) { strcpy(why, "texel format differs"); return 0; }
   if (a->IsCompressed != b->IsCompressed || a->IntFormat != b->IntFormat
       || a->Format != b->Format || a->Width != b->Width || a->Height != b->Height) {
      strcpy(why, "level fields differ");
      return 0;
   }
   ma = FX_MIPMAP_DATA(a);
   mb = FX_MIPMAP_DATA(b);
   if (!ma || !mb || ma->glideFormat != mb->glideFormat || ma->width != mb->width
       || ma->height != mb->height) {
      strcpy(why, "Glide format / stored size differs");
      return 0;
   }
   n = a->IsCompressed ? a->CompressedSize
                       : (size_t) ma->width * ma->height * a->TexFormat->TexelBytes;
   if (!a->Data || !b->Data || memcmp(a->Data, b->Data, n)) {
      strcpy(why, "texel bytes differ");
      return 0;
   }
   strcpy(why, "same");
   return 1;
}

/* the hidden face texture fxcube.c made for a face: the object it puts at the
 * head of the shared list at the face's first level (name 0, 2D) */
static struct gl_texture_object *
new_head(struct gl_texture_object *before)
{
   struct gl_texture_object *h = ctx->Shared->TexObjectList;
   return (h && h != before && h->Name == 0 && h->Target == GL_TEXTURE_2D) ? h : NULL;
}

static size_t
heap_now(void)
{
   return mallinfo2().uordblks;
}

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

static void
forget_all(void)
{
   memset(fxcm_kind_obj, 0, sizeof fxcm_kind_obj);
   memset(fxcm_kind_name, 0, sizeof fxcm_kind_name);
   fxcm_kind_next = 0;
}

#define W 16
static GLubyte face_px[6][W * W * 4], mip_px[6][(W / 2) * (W / 2) * 4], sub_px[7 * 4 * 4];

/* ------------------------------------------------------------------ */
/* 1. every base format: the system copy and the hidden face            */
/* ------------------------------------------------------------------ */
static const struct { GLint fmt; const char *name; } formats[] = {
   { GL_RGBA8, "GL_RGBA8" }, { GL_RGB8, "GL_RGB8" }, { GL_RGBA, "GL_RGBA" }, { GL_RGB, "GL_RGB" },
   { 4, "4" }, { 3, "3" }, { GL_RGBA4, "GL_RGBA4" }, { GL_RGB5_A1, "GL_RGB5_A1" },
   { GL_RGB5, "GL_RGB5" }, { GL_R3_G3_B2, "GL_R3_G3_B2" },
   { GL_LUMINANCE8, "GL_LUMINANCE8" }, { GL_LUMINANCE, "GL_LUMINANCE" }, { 1, "1" },
   { GL_LUMINANCE8_ALPHA8, "GL_LUMINANCE8_ALPHA8" }, { GL_LUMINANCE4_ALPHA4, "GL_LUMINANCE4_ALPHA4" },
   { 2, "2" }, { GL_ALPHA8, "GL_ALPHA8" }, { GL_ALPHA, "GL_ALPHA" },
   { GL_INTENSITY8, "GL_INTENSITY8" }, { GL_INTENSITY, "GL_INTENSITY" },
   /* a compressed request with plain pixels: the system copy is RGB, the
    * hidden face what a 2D texture gets (FXT1 on a Voodoo5) */
   { GL_COMPRESSED_RGB_S3TC_DXT1_EXT, "GL_COMPRESSED_RGB_S3TC_DXT1_EXT" },
   { GL_COMPRESSED_RGB_FXT1_3DFX, "GL_COMPRESSED_RGB_FXT1_3DFX" },
   { GL_COMPRESSED_RGBA_FXT1_3DFX, "GL_COMPRESSED_RGBA_FXT1_3DFX" },
};

static void
every_base_format(void)
{
   unsigned i;
   for (i = 0; i < sizeof formats / sizeof formats[0]; i++) {
      struct gl_texture_object *cube = _mesa_new_texture_object(ctx, 100 + i, GL_TEXTURE_CUBE_MAP_ARB);
      struct gl_texture_object *ref[6], *hid[6];
      int f, sysbad = 0, sysmip = 0, decbad = 0, same = 0, samemip = 0, samesub = 0, subbad = 0;
      int hidden_found = 0, compressed = 0, stalebad = 0;
      GLenum base = 0;
      char why[64] = "", whymip[64] = "", whysub[64] = "";
      for (f = 0; f < 6; f++) {
         const GLenum tgt = GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f;
         struct gl_texture_object *before = ctx->Shared->TexObjectList;
         struct gl_texture_image *ci = tex_image(cube, tgt, 0, formats[i].fmt, W, W, face_px[f]);
         struct gl_texture_image *ri;
         int b;
         hid[f] = new_head(before);
         hidden_found += hid[f] != NULL;
         base = ci->Format;
         ref[f] = _mesa_new_texture_object(ctx, 300 + f, GL_TEXTURE_2D);
         ri = tex_image(ref[f], GL_TEXTURE_2D, 0, formats[i].fmt, W, W, face_px[f]);
         compressed = ri->IsCompressed;
         b = sys_bad(ci, base, face_px[f], 0, 0, W, W, NULL);
         sysbad += b < 0 ? 1000 : b;
         if (hid[f]) {
            same += same_level(hid[f]->Image[0][0], ri, why);
            if (!compressed)
               decbad += decode_bad(hid[f]->Image[0][0], base, face_px[f], W, W);
         }
         /* level 1: the system copy keeps dimensions only, the hidden face the level */
         ci = tex_image(cube, tgt, 1, formats[i].fmt, W / 2, W / 2, mip_px[f]);
         sysmip += ci->Data != NULL || ci->Width != W / 2;
         ri = tex_image(ref[f], GL_TEXTURE_2D, 1, formats[i].fmt, W / 2, W / 2, mip_px[f]);
         if (hid[f])
            samemip += same_level(hid[f]->Image[0][1], ri, whymip);
         /* a sub-image into level 0: the system copy takes it whatever the
          * format; an uncompressed hidden face takes it as a 2D texture would,
          * a compressed one is marked stale (Mesa 6.2 mis-stores a sub-image
          * into compressed texels) and its face draws drop until respecified */
         {
            GLubyte before_sys[W * W * 4];
            const unsigned long stale0 = fxcf_stale;
            ci = cube->Image[f][0];
            if (ci->Data)
               memcpy(before_sys, ci->Data, sizeof before_sys);
            tex_sub(cube, tgt, 0, 3, 5, 7, 4, sub_px);
            b = ci->Data ? sys_bad(ci, base, sub_px, 3, 5, 7, 4, before_sys) : -1;
            subbad += b < 0 ? 1000 : b;
            if (!compressed) {
               tex_sub(ref[f], GL_TEXTURE_2D, 0, 3, 5, 7, 4, sub_px);
               if (hid[f])
                  samesub += same_level(hid[f]->Image[0][0], ref[f]->Image[0][0], whysub);
            }
            else
               stalebad += fxcf_stale - stale0 != 1;
         }
      }
      CHECK(hidden_found == 6, "%s: a hidden 2D texture made for each of the 6 faces", formats[i].name);
      CHECK(sysbad == 0, "%s: the system copy of every face is GL's expansion, byte for byte (%d wrong)",
            formats[i].name, sysbad);
      CHECK(same == 6, "%s: every hidden face holds what a 2D texture of the same call holds (%s)",
            formats[i].name, why);
      if (!compressed)
         CHECK(decbad == 0, "%s: every hidden face decodes to GL's expansion within its format (%d texels off)",
               formats[i].name, decbad);
      CHECK(sysmip == 0, "%s: level 1 keeps its dimensions only in the system copy", formats[i].name);
      CHECK(samemip == 6, "%s: level 1 of every hidden face = the 2D texture's level 1 (%s)",
            formats[i].name, whymip);
      CHECK(subbad == 0, "%s: a 7x4 sub-image at (3,5) lands in the system copy, the rest untouched (%d wrong)",
            formats[i].name, subbad);
      if (!compressed)
         CHECK(samesub == 6, "%s: ... and the hidden faces = the 2D texture after the same sub-image (%s)",
               formats[i].name, whysub);
      else
         CHECK(stalebad == 0, "%s: ... and each compressed hidden face is marked stale, never left wrong",
               formats[i].name);
      delete_tex(cube);
      for (f = 0; f < 6; f++)
         delete_tex(ref[f]);
   }
}

/* ------------------------------------------------------------------ */
/* 2. a face specified with NULL pixels, filled by sub-images           */
/* ------------------------------------------------------------------ */
static void
null_then_sub_images(void)
{
   static GLubyte norm[6][32 * 32 * 4];
   struct gl_texture_object *cube = _mesa_new_texture_object(ctx, 77, GL_TEXTURE_CUBE_MAP_ARB);
   struct gl_texture_object *ref = _mesa_new_texture_object(ctx, 78, GL_TEXTURE_2D);
   struct gl_texture_object *hid[6];
   unsigned long nulls0 = fxcm_nulls;
   int f, x, y, zeroed = 0, filled = 0, same = 0;
   char why[64] = "";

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
   for (f = 0; f < 6; f++) {
      const GLenum tgt = GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f;
      struct gl_texture_object *before = ctx->Shared->TexObjectList;
      struct gl_texture_image *ci = tex_image(cube, tgt, 0, GL_RGB8, 32, 32, NULL);
      static GLubyte zeros[32 * 32 * 4];
      hid[f] = new_head(before);
      zeroed += ci->Data && sys_bad(ci, GL_RGB, zeros, 0, 0, 0, 0, zeros) == 0;
   }
   CHECK(zeroed == 6, "NULL-specified GL_RGB8 faces get zeroed storage (%d of 6; 26d6ee5 kept none)",
         zeroed);
   for (f = 0; f < 6; f++) {
      const GLenum tgt = GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f;
      tex_sub(cube, tgt, 0, 0, 0, 32, 32, norm[f]);
      filled += sys_bad(cube->Image[f][0], GL_RGB, norm[f], 0, 0, 32, 32, NULL) == 0;
   }
   CHECK(filled == 6, "... and whole-face sub-images reach the system copy: GL's expansion (%d of 6)",
         filled);
   forget_all();
   CHECK(fxcm_kind(cube) == FXCM_KIND_NORM,
         "DOOM 3's normalisation cube built by NULL + sub-images is recognised (NORM)");
   CHECK(fxcm_nulls - nulls0 == 6,
         "the 6 NULL faces are counted (doom3 totals: given no texels) (%lu)", fxcm_nulls - nulls0);
   tex_image(ref, GL_TEXTURE_2D, 0, GL_RGB8, 32, 32, NULL);
   tex_sub(ref, GL_TEXTURE_2D, 0, 0, 0, 32, 32, norm[0]);
   if (hid[0])
      same = same_level(hid[0]->Image[0][0], ref->Image[0][0], why);
   CHECK(same, "the hidden +X face after NULL + sub-image = a 2D texture after the same calls (%s)", why);
   delete_tex(cube);
   delete_tex(ref);
}

/* ------------------------------------------------------------------ */
/* 3. a compressed face keeps its dimensions only                       */
/* ------------------------------------------------------------------ */
static void
compressed_face(void)
{
   struct gl_texture_object *cube = _mesa_new_texture_object(ctx, 88, GL_TEXTURE_CUBE_MAP_ARB);
   struct gl_texture_object *ref = _mesa_new_texture_object(ctx, 89, GL_TEXTURE_2D);
   struct gl_texture_object *hid[6];
   const GLint fmt = GL_COMPRESSED_RGB_FXT1_3DFX;
   const int size = (int) _mesa_compressed_texture_size(ctx, W, W, 1, fmt);
   GLubyte *data = malloc(size);
   int f, i, dims = 0, same = 0;
   char why[64] = "";

   for (i = 0; i < size; i++)
      data[i] = (GLubyte) (i * 37 + 11);
   for (f = 0; f < 6; f++) {
      const GLenum tgt = GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f;
      struct gl_texture_object *before = ctx->Shared->TexObjectList;
      struct gl_texture_image *ci = tex_compressed(cube, tgt, 0, fmt, W, W, size, data);
      hid[f] = new_head(before);
      dims += !ci->Data && ci->Width == W && ci->Height == W;
   }
   CHECK(dims == 6, "glCompressedTexImage2D faces keep their dimensions only - never zeroed texels (%d of 6)",
         dims);
   tex_compressed(ref, GL_TEXTURE_2D, 0, fmt, W, W, size, data);
   for (f = 0; f < 6; f++)
      if (hid[f])
         same += same_level(hid[f]->Image[0][0], ref->Image[0][0], why);
   CHECK(same == 6, "... and each hidden face holds the compressed level as a 2D texture would (%s)", why);
   delete_tex(cube);
   delete_tex(ref);
   free(data);
}

/* ------------------------------------------------------------------ */
/* 4. a deleted cube is freed and forgotten                             */
/* ------------------------------------------------------------------ */
static void
deleted_cube_is_freed(int mode, const char *name)
{
   static GLubyte big[64 * 64 * 4];
   struct gl_texture_object *cube;
   size_t h0, h1;
   int f, i, cached = 0;
   const int saved = fxcm_mode_cur;
   unsigned long freed0 = fxcm_freed;

   fxcm_mode_cur = mode;
   for (i = 0; i < (int) sizeof big; i++)
      big[i] = (GLubyte) (i * 7);
   h0 = heap_now();
   cube = _mesa_new_texture_object(ctx, 99, GL_TEXTURE_CUBE_MAP_ARB);
   for (f = 0; f < 6; f++) {
      tex_image(cube, GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 0, GL_RGBA8, 64, 64, big);
      tex_image(cube, GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 1, GL_RGBA8, 32, 32, big);
   }
   forget_all();
   (void) fxcm_kind(cube);                     /* cached, as a DOT3 draw would */
   delete_tex(cube);
   h1 = heap_now();
   for (i = 0; i < 4; i++)
      cached += fxcm_kind_obj[i] == cube;
   CHECK(h1 <= h0, "%s: glDeleteTextures of a 64x64 cube frees it - heap %zu -> %zu bytes "
         "(0.1.93 leaked the object, 12 images and 96 KB of stored faces)", name, h0, h1);
   CHECK(cached == 0, "%s: ... and the cube-kind cache no longer names the freed object", name);
   CHECK(fxcm_freed - freed0 == 1,
         "%s: ... counted (doom3 totals: cube object(s) freed)", name);
   fxcm_mode_cur = saved;
}

/* ------------------------------------------------------------------ */
/* 5./6. fx_check_IsInHardware and fxCheckIsInHardware                   */
/* ------------------------------------------------------------------ */
static struct gl_texture_image *
fake_image(GLenum format, int w)
{
   struct gl_texture_image *img = _mesa_new_texture_image(ctx);
   img->Format = format;
   img->Width = img->Height = w;
   img->Depth = 1;
   img->Border = 0;
   return img;
}

/* DOOM 3's bump pass: unit 0 a paletted normal map, unit 1 a cube combined
 * DOT3_RGBA(TEXTURE, PREVIOUS) */
static void
dot3_units(struct gl_texture_object *nmap, struct gl_texture_object *cube)
{
   struct gl_texture_unit *u0 = &ctx->Texture.Unit[0], *u1 = &ctx->Texture.Unit[1];
   memset(u0, 0, sizeof *u0);
   memset(u1, 0, sizeof *u1);
   u0->_ReallyEnabled = TEXTURE_2D_BIT;
   u0->_Current = nmap;
   u0->EnvMode = GL_MODULATE;
   u1->_ReallyEnabled = cube ? TEXTURE_CUBE_BIT : 0;
   u1->_Current = cube;
   u1->EnvMode = GL_COMBINE_EXT;
   u1->Combine.ModeRGB = GL_DOT3_RGBA_ARB;
   u1->Combine.SourceRGB[0] = GL_TEXTURE;
   u1->Combine.SourceRGB[1] = GL_PREVIOUS_EXT;
   u1->Combine.OperandRGB[0] = GL_SRC_COLOR;
   u1->Combine.OperandRGB[1] = GL_SRC_COLOR;
   ctx->Texture._EnabledUnits = cube ? 0x3 : 0x1;
}

static void
state_checks(void)
{
   struct gl_texture_object *nmap = _mesa_new_texture_object(ctx, 501, GL_TEXTURE_2D);
   struct gl_texture_object *cube1 = _mesa_new_texture_object(ctx, 502, GL_TEXTURE_CUBE_MAP_ARB);
   struct gl_texture_object *cube0 = _mesa_new_texture_object(ctx, 503, GL_TEXTURE_CUBE_MAP_ARB);
   struct gl_texture_object *sky = _mesa_new_texture_object(ctx, 504, GL_TEXTURE_CUBE_MAP_ARB);
   int f, status;
   pid_t pid;
   unsigned long r0;

   nmap->Image[0][0] = fake_image(GL_COLOR_INDEX, 16);
   /* a cube whose levels start at 1 (GL_TEXTURE_BASE_LEVEL 1): no level 0 */
   cube1->BaseLevel = 1;
   for (f = 0; f < 6; f++)
      cube1->Image[f][1] = fake_image(GL_RGB, 8);
   for (f = 0; f < 6; f++)
      cube0->Image[f][0] = fake_image(GL_RGB, 8);

   /* 5. the border test reads the base level: in a child, so a dereference of
    * the missing level 0 is a reported failure, not the end of this run */
   dot3_units(nmap, cube1);
   fflush(stdout);
   pid = fork();
   if (pid == 0) {
      GLuint fb = fx_check_IsInHardware(ctx);
      _exit(fb == 0 && fxm->d3state == FXD3S_DOT3 ? 0 : 3);
   }
   waitpid(pid, &status, 0);
   CHECK(WIFEXITED(status) && WEXITSTATUS(status) == 0,
         "fx_check_IsInHardware: a DOT3 draw whose cube's levels start at 1 is classified DOT3 "
         "in hardware without reading the missing level 0 (%s)",
         WIFSIGNALED(status) ? "the child died of a signal - 0.1.93's NULL dereference"
                             : WIFEXITED(status) && WEXITSTATUS(status) == 0 ? "ok" : "wrong answer");

   /* 6. a DOT3-state change made by a cube bind raises the texture setup */
   ctx->swtnl_context = calloc(1, sizeof(TNLcontext));
   dot3_units(nmap, NULL);                         /* the cube not bound yet: plain 2D */
   fxm->fallback = 0;
   fxm->new_state = 0;
   fxCheckIsInHardware(ctx);
   CHECK(fxm->d3state == FXD3S_NONE, "unit 0's paletted map alone is not a DOT3 draw");
   fxm->new_state = 0;                             /* that draw's setup ran */
   r0 = fxd3_resetups;
   dot3_units(nmap, cube0);                        /* glBindTexture(GL_TEXTURE_CUBE_MAP): no hook flag */
   fxCheckIsInHardware(ctx);
   CHECK(fxm->d3state == FXD3S_DOT3, "binding the cube makes it the DOOM 3 bump pass (DOT3)");
   CHECK((fxm->new_state & FX_NEW_TEXTURING) != 0,
         "... and fxCheckIsInHardware raises FX_NEW_TEXTURING itself (0.1.93 drew it on the 2D setup)");
   CHECK(fxd3_resetups - r0 == 1, "... counted once (%lu)", fxd3_resetups - r0);
   fxCheckIsInHardware(ctx);                      /* again, the flag still pending */
   CHECK(fxd3_resetups - r0 == 1, "a pending setup is not raised (or counted) twice");
   fxm->new_state = 0;
   fxCheckIsInHardware(ctx);                      /* no change */
   CHECK(fxm->new_state == 0, "no DOT3-state change: nothing raised");

   /* face mode: a sky cube alone on unit 0 becomes a face draw - a change too */
   for (f = 0; f < 6; f++)
      tex_image(sky, GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 0, GL_RGB8, W, W, face_px[f]);
   sky->MinFilter = GL_LINEAR;
   memset(&ctx->Texture.Unit[0], 0, sizeof ctx->Texture.Unit[0]);
   memset(&ctx->Texture.Unit[1], 0, sizeof ctx->Texture.Unit[1]);
   ctx->Texture.Unit[0]._ReallyEnabled = TEXTURE_CUBE_BIT;
   ctx->Texture.Unit[0]._Current = sky;
   ctx->Texture.Unit[0].EnvMode = GL_MODULATE;
   ctx->Texture._EnabledUnits = 0x1;
   fxm->new_state = 0;
   fxCheckIsInHardware(ctx);
   CHECK(fxm->d3state == FXD3S_CUBE && fxm->cfUnit == 0 && fxm->fallback == 0,
         "RETROGL_CUBEMAP=face: a complete sky cube alone on unit 0 is a face draw in hardware");
   /* (raised by the first readiness check's parameter sync as well - the
    * check below is the one only the fix passes) */
   CHECK((fxm->new_state & FX_NEW_TEXTURING) != 0, "... and the DOT3 -> face change raised the setup");

   /* the same bind once the faces are in step: nothing left to sync, so only
    * the DOT3-state change can raise the setup - a plain 2D draw, then the sky
    * cube bound again (glBindTexture on a cube target sets no flag) */
   dot3_units(nmap, NULL);
   fxm->new_state = 0;
   fxCheckIsInHardware(ctx);
   CHECK(fxm->d3state == FXD3S_NONE, "unit 0's 2D map again: not a face draw");
   fxm->new_state = 0;
   memset(&ctx->Texture.Unit[0], 0, sizeof ctx->Texture.Unit[0]);
   ctx->Texture.Unit[0]._ReallyEnabled = TEXTURE_CUBE_BIT;
   ctx->Texture.Unit[0]._Current = sky;
   ctx->Texture.Unit[0].EnvMode = GL_MODULATE;
   ctx->Texture._EnabledUnits = 0x1;
   r0 = fxd3_resetups;
   fxCheckIsInHardware(ctx);
   CHECK(fxm->d3state == FXD3S_CUBE && (fxm->new_state & FX_NEW_TEXTURING) != 0
         && fxd3_resetups - r0 == 1,
         "the sky cube bound again with its faces in step: the face draw raises the setup itself "
         "(counted once; 0.1.93's hooks set nothing for a cube bind)");

   /* a PALETTED cube (GL_COLOR_INDEX8_EXT faces): its hidden faces carry the
    * indices but not the cube's palette (fxcube.h fxcf_palette_ok) - with the
    * shared palette off a face draw would read each face's own, empty table
    * and draw black, so it is dropped and counted; with it on, every face
    * reads the shared table, as the cube itself does */
   {
      struct gl_texture_object *pcube = _mesa_new_texture_object(ctx, 505, GL_TEXTURE_CUBE_MAP_ARB);
      struct gl_texture_object *pref = _mesa_new_texture_object(ctx, 506, GL_TEXTURE_2D);
      struct gl_texture_image *ri;
      static GLubyte idx[W * W];
      int hidden = 0, nopal = 0, same = 0;
      char why[64] = "";
      for (f = 0; f < (int) sizeof idx; f++)
         idx[f] = (GLubyte) (f * 13);
      /* the same call made of a 2D texture: what every hidden face must hold */
      ri = core_image(pref, GL_TEXTURE_2D, 0, GL_COLOR_INDEX8_EXT, W, W);
      fxDDTexImage2D(ctx, GL_TEXTURE_2D, 0, GL_COLOR_INDEX8_EXT, W, W, 0, GL_COLOR_INDEX,
                     GL_UNSIGNED_BYTE, idx, &unpack, pref, ri);
      core_after(pref, ri);
      for (f = 0; f < 6; f++) {
         struct gl_texture_object *before = ctx->Shared->TexObjectList;
         struct gl_texture_image *ci = core_image(pcube, GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 0,
                                                  GL_COLOR_INDEX8_EXT, W, W);
         fxDDTexImage2D(ctx, GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 0, GL_COLOR_INDEX8_EXT, W, W, 0,
                        GL_COLOR_INDEX, GL_UNSIGNED_BYTE, idx, &unpack, pcube, ci);
         core_after(pcube, ci);
         if (new_head(before)) {
            const struct gl_texture_object *h = new_head(before);
            hidden += h->Image[0][0]->TexFormat->MesaFormat == MESA_FORMAT_CI8;
            nopal += h->Palette.Size == 0 && !h->Palette.Table;
            same += same_level(h->Image[0][0], ri, why);
         }
      }
      pcube->MinFilter = GL_LINEAR;
      CHECK(hidden == 6 && pcube->Image[0][0]->Format == GL_COLOR_INDEX && !pcube->Image[0][0]->Data,
            "a GL_COLOR_INDEX8 cube: 6 paletted hidden faces, the system copy dimensions only (%d)",
            hidden);
      CHECK(same == 6, "GL_COLOR_INDEX8: every hidden face holds what a 2D texture of the same call "
            "holds (%s)", why);
      delete_tex(pref);
      CHECK(nopal == 6, "... whose own palettes are empty - glColorTableEXT on the cube target "
            "reaches the cube object only (%d of 6)", nopal);
      memset(&ctx->Texture.Unit[0], 0, sizeof ctx->Texture.Unit[0]);
      ctx->Texture.Unit[0]._ReallyEnabled = TEXTURE_CUBE_BIT;
      ctx->Texture.Unit[0]._Current = pcube;
      ctx->Texture.Unit[0].EnvMode = GL_MODULATE;
      ctx->Texture._EnabledUnits = 0x1;
      ctx->Texture.SharedPalette = GL_FALSE;
      fxCheckIsInHardware(ctx);
      CHECK(fxm->d3state == FXD3S_SKIP && fxm->d3why == FXD3_WHY_CF_PALETTE && fxm->fallback == 0,
            "RETROGL_CUBEMAP=face: a paletted cube with the shared palette off is dropped "
            "(its faces would read their own, empty palette: black), reason 6 (d3state %u why %u)",
            fxm->d3state, fxm->d3why);
      ctx->Texture.SharedPalette = GL_TRUE;
      fxCheckIsInHardware(ctx);
      CHECK(fxm->d3state == FXD3S_CUBE && fxm->cfUnit == 0,
            "... and with GL_SHARED_TEXTURE_PALETTE_EXT on it is a face draw (every face reads "
            "the shared table, as the cube does)");
      ctx->Texture.SharedPalette = GL_FALSE;
      delete_tex(pcube);
   }

   delete_tex(sky);
   free(ctx->swtnl_context);
   ctx->swtnl_context = NULL;
}

int
main(void)
{
   int i, f;

   setvbuf(stdout, NULL, _IOLBF, 0);   /* a crash must not swallow the lines before it */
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
   fxm->HaveCmbExt = FXTRUE;   /* Napalm */
   ctx->Shared = (struct gl_shared_state *) calloc(1, sizeof(struct gl_shared_state));
   ctx->Shared->TexObjects = _mesa_NewHashTable();
   ctx->Driver.ChooseTextureFormat = fxDDChooseTextureFormat;
   ctx->Driver.NewTextureImage = _mesa_new_texture_image;
   ctx->Driver.CompressedTextureSize = _mesa_compressed_texture_size;
   ctx->Extensions.ARB_texture_compression = GL_TRUE;
   ctx->Extensions.TDFX_texture_compression_FXT1 = GL_TRUE;
   ctx->Extensions.EXT_texture_compression_s3tc = GL_TRUE;
   ctx->Extensions.EXT_paletted_texture = GL_TRUE;   /* advertised unless FX_NO_PALETTED_TEXTURE */
   ctx->Const.MaxTextureLevels = 12;
   ctx->Const.MaxCubeTextureLevels = 12;
   ctx->Const.Max3DTextureLevels = 9;
   ctx->RenderMode = GL_RENDER;
   ctx->Color._DrawDestMask = DD_BACK_LEFT_BIT;
   memset(&unpack, 0, sizeof unpack);
   unpack.Alignment = 4;

   srand(20261216);
   for (f = 0; f < 6; f++) {
      for (i = 0; i < W * W * 4; i++)
         face_px[f][i] = (GLubyte) (rand() & 0xff);
      for (i = 0; i < (W / 2) * (W / 2) * 4; i++)
         mip_px[f][i] = (GLubyte) (rand() & 0xff);
   }
   for (i = 0; i < (int) sizeof sub_px; i++)
      sub_px[i] = (GLubyte) (rand() & 0xff);

   every_base_format();
   null_then_sub_images();
   compressed_face();
   deleted_cube_is_freed(FXCM_SKIP, "RETROGL_CUBEMAP default (skip)");
   deleted_cube_is_freed(FXCM_FACE, "RETROGL_CUBEMAP=face");
   state_checks();

   printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
   return fails ? 1 : 0;
}
