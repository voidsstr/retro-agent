/* cubereplay.c - replay dumped DOOM 3 cube-map draws through the TRUE RETROGL_CUBEMAP=face binner
 * on the host, and record every triangle it hands the chip.
 *
 * Built and run by ../replay_cube.py with the recipe of tests/python/test_icd_cubeface_raster_real.py:
 * the fork's Mesa core, Mesa's own tnl/t_vb_render.c (the render tables: INIT -> PrimitiveNotify,
 * then Render.Triangle per triangle) and the TRUE drivers/glide fxddtex.c, fxcube.c, fxdd.c,
 * fxtris.c, fxtexman.c compiled natively, fxsetup.c's cube-kind block, fxSetupZBias and fxSetupCull
 * extracted verbatim. Glide is a recorder.
 *
 * Input (argv[1], written by replay_cube.py from d3dump.dll's record):
 *   "CRPL", int ndraws, float winmap[16] (Mesa's _WindowMap for the viewport and depth range)
 *   per draw: int seq, nv, ni, cull, cull_mode, front_face, depth_test, depth_func, depth_mask,
 *             blend, blend_src, blend_dst, color_mask (bit 0 R .. bit 3 A); float colour[4];
 *             nv x float[12]: clip (x, y, z, w), texcoord (s, t, r, q) as Mesa's texgen and texture
 *             matrix make them, window (x, y, ooz, oow) as the vertex emit makes them;
 *             ni x int: the element list (GL_TRIANGLES)
 * Output (argv[2]): per chip draw "TRIS", int seq, face (-1 none, -2 unknown), cull, zfunc, bias, mode,
 *   n, state (bit 0 depth writes, bit 1 RGB writes, bit 2 alpha writes); float sScale, tScale; n x float[10]: x, y, ooz, oow, tmu0 sow tow oow, tmu1 sow tow oow.
 * The cube's six faces are solid colours; each hidden face texture is told apart by its own texel.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <math.h>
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
#include "tnl/t_pipeline.h"
#include "fxdrv.h"
#include "fxcube.h"

/* what the rest of the ICD (fxsetup.c, fxapi.c, fxwgl.c, fxvb.c) defines - as the raster harness */
int fxst_eager = 0;
int fxtc_mode_cur = FXTC_GAME;
unsigned long fxtc_nofxt1, fxtc_stored, fxtc_kept, fxtc_forced, fxtc_fkept[FXTC_WHY_N];
unsigned long fxtc_unforced, fxtc_unforced_tex, fxtc_unforce_fail, fxtc_reforced;
int fxem_mode_cur = FXEM_DOOM3, fxem_known = 1, fxem_exe_d3 = 1, fxem_scope = 1;
int fxd3_mode_cur = FXD3_VERTEX, fxd3_known = 1, fxcm_mode_cur = FXCM_FACE, fxcm_known = 1;
int fxs2_mode_cur = FXDM_ON, fxs2_known = 1, fxzb_mode_cur = FXDM_ON, fxzb_known = 1;
unsigned long fxd3_draws, fxd3_pals, fxd3_nopal, fxd3_skipped, fxd3_noL, fxd3_vonly;
unsigned long fxcm_skipped, fxcm_faces, fxcm_big, fxs2_draws, fxs2_soft, fxzb_states;
unsigned long fxcm_nulls, fxcm_freed, fxd3_resetups;
unsigned long fxd3p_gen = 1;
unsigned long fxs2_prims, fxzb_inexact, fxd3_unserved, fxd3_tinted, fxcb_soft;
unsigned long fxcf_early;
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
   fprintf(stderr, "log: ");
   vfprintf(stderr, fmt, ap);
   fprintf(stderr, "\n");
   va_end(ap);
}
void rgl_sync_x(const char *fmt, ...) { (void) fmt; }
int rgl_sync_level_x(void) { return 0; }
void rgl_maybe_arm_x(const char *why) { (void) why; }
void fxShadowInvalidateTexSource(void) { }

#include "cubeface_extract.inc"   /* fxsetup.c: fxcm_sample, the FXCM_KIND block, fxcm_kind */
#include "raster_extract.inc"     /* fxsetup.c: fxSetupZBias, fxSetupCull - verbatim */

extern unsigned long fxcf_draws, fxcf_ordered, fxcf_tris, fxcf_split, fxcf_pieces, fxcf_lost;

/* ------------------------------------------------------------------ */
/* Glide: a recorder                                                    */
/* ------------------------------------------------------------------ */
static int g_cull = -99, g_bias = 0, g_zfunc = -99, g_face = -1, g_seq;
static int g_zmask = 1, g_crgb = 1, g_ca = 1;   /* the chip's depth and colour write masks */
static float g_sscale, g_tscale;
static FILE *g_out;
static struct gl_texture_object *g_faces[6];
static unsigned long g_chipdraws, g_chiptris;

FX_ENTRY void FX_CALL grCullMode(GrCullMode_t mode) { g_cull = (int) mode; }
FX_ENTRY void FX_CALL grDepthBiasLevel(FxI32 level) { g_bias = (int) level; }
FX_ENTRY void FX_CALL grDepthBufferFunction(GrCmpFnc_t f) { g_zfunc = (int) f; }
FX_ENTRY void FX_CALL grDepthMask(FxBool m) { g_zmask = m ? 1 : 0; }
FX_ENTRY void FX_CALL grColorMask(FxBool rgb, FxBool a) { g_crgb = rgb ? 1 : 0; g_ca = a ? 1 : 0; }
/* fxMesa->Glide.grColorMaskExt (32 bpp: fxsetup.c fxSetupColorMask; the face binner's depth-only prime) */
static void FX_CALL
rec_grColorMaskExt(FxBool r, FxBool g, FxBool b, FxBool a)
{
   g_crgb = (r || g || b) ? 1 : 0;
   g_ca = a ? 1 : 0;
}

static void
record(int mode, FxU32 n, const GrVertex *const *v)
{
   int hdr[8];
   float sc[2];
   FxU32 i;

   hdr[0] = g_seq; hdr[1] = g_face; hdr[2] = g_cull; hdr[3] = g_zfunc;
   hdr[4] = g_bias; hdr[5] = mode; hdr[6] = (int) n; hdr[7] = g_zmask | g_crgb << 1 | g_ca << 2;
   sc[0] = g_sscale; sc[1] = g_tscale;
   fwrite("TRIS", 1, 4, g_out);
   fwrite(hdr, sizeof hdr, 1, g_out);
   fwrite(sc, sizeof sc, 1, g_out);
   for (i = 0; i < n; i++) {
      const float f[10] = { v[i]->x, v[i]->y, v[i]->ooz, v[i]->oow,
                            v[i]->tmuvtx[0].sow, v[i]->tmuvtx[0].tow, v[i]->tmuvtx[0].oow,
                            v[i]->tmuvtx[1].sow, v[i]->tmuvtx[1].tow, v[i]->tmuvtx[1].oow };
      fwrite(f, sizeof f, 1, g_out);
   }
   g_chipdraws++;
   g_chiptris += n / 3;
}

FX_ENTRY void FX_CALL grDrawVertexArrayContiguous(FxU32 mode, FxU32 n, void *p, FxU32 stride)
{
   const GrVertex **v = (const GrVertex **) malloc(n * sizeof *v);
   FxU32 i;
   for (i = 0; i < n; i++)
      v[i] = (const GrVertex *) ((const char *) p + i * stride);
   record((int) mode, n, v);
   free(v);
}

FX_ENTRY void FX_CALL grDrawTriangle(const void *a, const void *b, const void *c)
{
   const GrVertex *v[3];
   v[0] = (const GrVertex *) a; v[1] = (const GrVertex *) b; v[2] = (const GrVertex *) c;
   record(-1, 3, v);
}

void FX_grHints_NoLock(GrHint_t t, FxU32 m) { (void) t; (void) m; }

/* fxsetup.c's face setup (not compiled here): the face is noted for the recorder, and the texture's
 * s/t scale set as fxsetup.c fxTexValidate sets it (fxTexGetInfo of the base level) - fxcf_flush
 * scales the slot's coordinates by it right after this call */
void fxSetupTextureFace(GLcontext *c, GLuint unit, struct gl_texture_object *face)
{
   int f;
   tfxTexInfo *ti = face ? fxTMGetTexInfo(face) : NULL;
   (void) c; (void) unit;
   g_face = -2;
   for (f = 0; f < 6; f++)
      if (g_faces[f] == face)
         g_face = f;
   if (ti && face->Image[0][0])
      fxTexGetInfo(face->Image[0][0]->Width, face->Image[0][0]->Height, NULL, NULL, &ti->sScale,
                   &ti->tScale, NULL, NULL);
   g_sscale = ti ? ti->sScale : 0.0f;
   g_tscale = ti ? ti->tScale : 0.0f;
}

/* ------------------------------------------------------------------ */
static GLcontext *ctx;
static fxMesaContext fxm;
static struct gl_pixelstore_attrib unpack;

static struct gl_texture_image *
core_image(struct gl_texture_object *obj, GLenum target, GLint level, GLint ifmt, int w, int h)
{
   const int f = target == GL_TEXTURE_2D ? 0 : (int) (target - GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB);
   struct gl_texture_image *img = obj->Image[f][level];
   if (!img) {
      img = ctx->Driver.NewTextureImage(ctx);
      _mesa_set_tex_image(obj, target, level, img);
   }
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
tex_image(struct gl_texture_object *obj, GLenum target, GLint level, GLint ifmt, int w, int h,
          const void *px)
{
   struct gl_texture_image *img = core_image(obj, target, level, ifmt, w, h);
   fxDDTexImage2D(ctx, target, level, ifmt, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, px, &unpack,
                  obj, img);
   if (!img->FetchTexelc)
      img->FetchTexelc = img->TexFormat->FetchTexel2D;
   if (!img->FetchTexelf)
      img->FetchTexelf = img->TexFormat->FetchTexel2Df;
   obj->Complete = GL_FALSE;
}

#define W 16
static GLubyte face_px[6][W * W * 4];
static const GLubyte face_rgb[6][3] = {
   { 255, 0, 0 }, { 0, 255, 255 }, { 0, 255, 0 }, { 255, 0, 255 }, { 0, 0, 255 }, { 255, 255, 0 }
};

static void
choose_state(void)
{
   fxm->new_gl_state = ~0u;
   fxCheckIsInHardware(ctx);
   fxDDChooseRenderState(ctx);
}

static void
die(const char *why)
{
   fprintf(stderr, "cubereplay: %s\n", why);
   exit(2);
}

static void
rd(void *p, size_t n, FILE *f)
{
   if (fread(p, 1, n, f) != n)
      die("short input");
}

int
main(int argc, char **argv)
{
   int i, f, d, ndraws;
   char tag[4];
   FILE *in;
   TNLcontext *tnl;
   struct gl_texture_object *cube, *o;
   static GLfloat winmap[16];
   GLuint cap = 0;
   GLfloat (*tcdata)[4] = NULL, (*clipdata)[4] = NULL;
   GLubyte *clipmask = NULL;
   GLuint *elts = NULL;
   GLuint ecap = 0;
   static GLvector4f tcvec, clipvec;

   if (argc != 3)
      die("usage: cubereplay <in> <out>");
   in = fopen(argv[1], "rb");
   g_out = fopen(argv[2], "wb");
   if (!in || !g_out)
      die("cannot open the input or the output");
   rd(tag, 4, in);
   if (memcmp(tag, "CRPL", 4))
      die("not a CRPL file");
   rd(&ndraws, 4, in);
   rd(winmap, sizeof winmap, in);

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
   fxm->haveZBuffer = GL_TRUE;
   fxm->haveHwAlpha = GL_TRUE;
   fxm->s2cullOverride = -1;
   fxm->zbiasExact = GL_TRUE;
   fxm->snapVertices = GL_FALSE;          /* fxapi.c: Voodoo4/5 do not snap */
   fxm->Glide.grColorMaskExt = rec_grColorMaskExt;
   ctx->Shared = (struct gl_shared_state *) calloc(1, sizeof(struct gl_shared_state));
   ctx->Shared->TexObjects = _mesa_NewHashTable();
   ctx->Driver.ChooseTextureFormat = fxDDChooseTextureFormat;
   ctx->Driver.NewTextureImage = _mesa_new_texture_image;
   ctx->Driver.CompressedTextureSize = _mesa_compressed_texture_size;
   ctx->Const.MaxTextureLevels = 12;
   ctx->Const.MaxCubeTextureLevels = 12;
   ctx->RenderMode = GL_RENDER;
   ctx->Color._DrawDestMask = DD_BACK_LEFT_BIT;
   ctx->swtnl_context = calloc(1, sizeof(TNLcontext));
   ctx->Viewport._WindowMap.m = winmap;
   ctx->Polygon.FrontMode = GL_FILL;
   ctx->Polygon.BackMode = GL_FILL;
   memset(&unpack, 0, sizeof unpack);
   unpack.Alignment = 4;
   for (f = 0; f < 6; f++)
      for (i = 0; i < W * W; i++) {
         face_px[f][4 * i + 0] = face_rgb[f][0];
         face_px[f][4 * i + 1] = face_rgb[f][1];
         face_px[f][4 * i + 2] = face_rgb[f][2];
         face_px[f][4 * i + 3] = 255;
      }

   /* the cube alone on unit 0, as DOOM 3's reflection stage binds it */
   cube = _mesa_new_texture_object(ctx, 186, GL_TEXTURE_CUBE_MAP_ARB);
   for (f = 0; f < 6; f++)
      tex_image(cube, GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 0, GL_RGB8, W, W, face_px[f]);
   cube->MinFilter = GL_LINEAR;
   ctx->Texture.Unit[0]._ReallyEnabled = TEXTURE_CUBE_BIT;
   ctx->Texture.Unit[0]._Current = cube;
   ctx->Texture.Unit[0].EnvMode = GL_MODULATE;
   ctx->Texture._EnabledUnits = 0x1;

   /* the hidden face textures: on the shared list newest first, each told apart by its texel */
   for (o = ctx->Shared->TexObjectList; o; o = o->Next) {
      struct gl_texture_image *img = o->Image[0][0];
      GLchan t[4];
      if (o->Name != 0 || o->Target != GL_TEXTURE_2D || !img || !img->Data || !img->TexFormat)
         continue;
      img->TexFormat->FetchTexel2D(img, 0, 0, 0, t);
      for (f = 0; f < 6; f++)
         if (abs((int) t[0] - face_rgb[f][0]) < 16 && abs((int) t[1] - face_rgb[f][1]) < 16
             && abs((int) t[2] - face_rgb[f][2]) < 16)
            g_faces[f] = o;
   }
   for (f = 0; f < 6; f++)
      if (!g_faces[f])
         die("a hidden face texture was not found");

   fxDDInitTriFuncs(ctx);
   tnl = TNL_CONTEXT(ctx);
   tnl->Driver.Render.Interp = NULL;   /* nothing is clipped: every vertex inside the frustum */

   for (d = 0; d < ndraws; d++) {
      int h[13];
      float colour[4];
      int seq, nv, ni;
      rd(h, sizeof h, in);
      rd(colour, sizeof colour, in);
      seq = h[0]; nv = h[1]; ni = h[2];
      if ((GLuint) nv > cap) {
         cap = (GLuint) nv * 2;
         tcdata = realloc(tcdata, cap * sizeof *tcdata);
         clipdata = realloc(clipdata, cap * sizeof *clipdata);
         clipmask = realloc(clipmask, cap);
         free(fxm->verts);
         fxm->verts = (GrVertex *) calloc(2 * cap, sizeof(GrVertex));
         if (!tcdata || !clipdata || !clipmask || !fxm->verts)
            die("out of memory");
      }
      if ((GLuint) ni > ecap) {
         ecap = (GLuint) ni * 2;
         elts = realloc(elts, ecap * sizeof *elts);
      }
      for (i = 0; i < nv; i++) {
         float v[12];
         GrVertex *gv = &fxm->verts[i];
         rd(v, sizeof v, in);
         memcpy(clipdata[i], v, 16);
         memcpy(tcdata[i], v + 4, 16);
         memset(gv, 0, sizeof *gv);
         gv->x = v[8];
         gv->y = v[9];
         gv->ooz = v[10];
         gv->oow = v[11];
         gv->pargb[2] = (GLubyte) (colour[0] * 255.0f + 0.5f);
         gv->pargb[1] = (GLubyte) (colour[1] * 255.0f + 0.5f);
         gv->pargb[0] = (GLubyte) (colour[2] * 255.0f + 0.5f);
         gv->pargb[3] = (GLubyte) (colour[3] * 255.0f + 0.5f);
         clipmask[i] = 0;
      }
      for (i = 0; i < ni; i++)
         rd(&elts[i], 4, in);

      ctx->Polygon.CullFlag = h[3] ? GL_TRUE : GL_FALSE;
      ctx->Polygon.CullFaceMode = (GLenum) h[4];
      ctx->Polygon.FrontFace = (GLenum) h[5];
      ctx->Depth.Test = h[6] ? GL_TRUE : GL_FALSE;
      ctx->Depth.Func = (GLenum) h[7];
      ctx->Depth.Mask = h[8] ? GL_TRUE : GL_FALSE;
      fxm->unitsState.depthTestEnabled = ctx->Depth.Test;
      fxm->unitsState.depthTestFunc = ctx->Depth.Func;
      fxm->unitsState.depthMask = ctx->Depth.Mask;     /* what fxSetupDepthTest gives back after a relax */
      g_zfunc = ctx->Depth.Test ? (int) (ctx->Depth.Func - GL_NEVER + GR_CMP_NEVER) : GR_CMP_ALWAYS;
      ctx->Color.BlendEnabled = h[9] ? GL_TRUE : GL_FALSE;
      ctx->Color.BlendSrcRGB = ctx->Color.BlendSrcA = (GLenum) h[10];
      ctx->Color.BlendDstRGB = ctx->Color.BlendDstA = (GLenum) h[11];
      ctx->Color.BlendEquationRGB = ctx->Color.BlendEquationA = GL_FUNC_ADD;
      for (i = 0; i < 4; i++)
         ctx->Color.ColorMask[i] = (h[12] >> i) & 1 ? GL_TRUE : GL_FALSE;
      ctx->Polygon.OffsetFill = GL_FALSE;
      ctx->_TriangleCaps = 0;
      choose_state();
      fxSetupCull(ctx);
      /* what fxSetupDepthTest / fxSetupColorMask leave on the chip for this draw */
      g_zmask = ctx->Depth.Mask ? 1 : 0;
      g_crgb = (h[12] & 7) ? 1 : 0;
      g_ca = (h[12] & 8) ? 1 : 0;
      g_bias = (int) fxm->zbiasLevel;

      tnl->vb.Count = (GLuint) nv;
      tnl->vb.Size = (GLuint) nv;
      tcvec.data = tcdata; tcvec.start = &tcdata[0][0]; tcvec.count = (GLuint) nv;
      tcvec.stride = 16; tcvec.size = 4;
      clipvec.data = clipdata; clipvec.start = &clipdata[0][0]; clipvec.count = (GLuint) nv;
      clipvec.stride = 16; clipvec.size = 4;
      tnl->vb.TexCoordPtr[0] = &tcvec;
      tnl->vb.ClipPtr = &clipvec;
      tnl->vb.ClipMask = clipmask;
      tnl->vb.Elts = elts;

      if (!(fxm->render_index & FX_CUBE_BIT) || fxm->d3state != FXD3S_CUBE)
         fprintf(stderr, "draw %d: NOT a face draw (d3state %u render_index 0x%x)\n", seq,
                 fxm->d3state, fxm->render_index);
      g_seq = seq;
      fxcfRenderStart(ctx);
      _tnl_render_tab_elts[GL_TRIANGLES](ctx, 0, (GLuint) ni, PRIM_BEGIN | PRIM_END);
      tnl->Driver.Render.Finish(ctx);
   }
   fclose(g_out);
   printf("replayed %d draw(s): fxcf draws %lu (ordered %lu), triangles %lu, split %lu, pieces %lu, "
          "lost %lu; chip draws %lu holding %lu triangle(s)\n", ndraws, fxcf_draws, fxcf_ordered,
          fxcf_tris, fxcf_split, fxcf_pieces, fxcf_lost, g_chipdraws, g_chiptris);
   return 0;
}
