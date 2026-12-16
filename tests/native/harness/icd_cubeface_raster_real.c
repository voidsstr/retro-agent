/* icd_cubeface_raster_real.c - driven by tests/python/test_icd_cubeface_raster_real.py
 *
 * Guards voodoo-cleanroom ICD 0.1.94's RETROGL_CUBEMAP=face against drawing
 * its binned triangles under ANOTHER primitive's raster state (the final
 * review of fork retro3dfx-094, 2026-12-16): the face binner holds a draw's
 * triangles and draws them later, while the auditfix group made the chip's
 * cull mode and depth bias per raster primitive (fxtris.c fxRasterPrimitive ->
 * fxsetup.c fxSetupCull: culling for GL_TRIANGLES only; fxSetupZBias: points
 * and lines get no bias). Mesa batches consecutive glBegin/glEnd pairs (and a
 * display list) into ONE vertex buffer with several primitives, so a face draw
 * whose buffer went on from triangles to points or lines drew every binned
 * triangle at the render finish with culling off and the depth bias 0 - back
 * faces drawn, a constant polygon offset lost - and in submission order under
 * GL_EQUAL the split pieces after a line lost their FXCF_SPLIT_BIAS (relaxed
 * stayed set while the bias under it changed).
 *
 * RUN, not modelled: the python side compiles the fork's Mesa core (texstore,
 * image, ... texcompress*), tnl/t_vb_render.c (Mesa's own render tables: INIT ->
 * Render.PrimitiveNotify per primitive) and the TRUE drivers/glide fxddtex.c,
 * fxcube.c, fxdd.c, fxtris.c, fxtexman.c natively, and extracts fxsetup.c's
 * cube-kind block, fxSetupZBias and fxSetupCull verbatim. Each draw here is
 * what tnl run_render makes of one vertex buffer: the render start (fxvb.c
 * fxCheckTexSizes' face part, fxcfRenderStart), every primitive through
 * _tnl_render_tab_verts, Render.Finish. Glide is a recorder: every
 * grDrawVertexArrayContiguous notes the cull mode, depth bias and depth
 * function the chip holds at that moment.
 *
 * The python side builds this file twice: over the fixed fork and over the
 * integration as reviewed (fork 43b2e84), where the checks for the defect
 * must FAIL (fxcf_early, the review's counter, is defined here for that build).
 *
 * Prints one "ok"/"FAIL" line per check and exits non-zero on any FAIL.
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

/* ------------------------------------------------------------------ */
/* what the rest of the ICD (fxsetup.c, fxapi.c, fxwgl.c, fxvb.c) defines */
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
unsigned long fxcm_nulls, fxcm_freed, fxd3_resetups;
unsigned long fxd3p_gen = 1;
unsigned long fxs2_prims, fxzb_inexact, fxd3_unserved, fxd3_tinted, fxcb_soft;
/* the review's counter (fxcube.c): a tentative definition, merged with the
 * fixed fxcube.c's (-fcommon); the integration as reviewed has none */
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
   printf("     log: ");
   vprintf(fmt, ap);
   printf("\n");
   va_end(ap);
}
void rgl_sync_x(const char *fmt, ...) { (void) fmt; }
int rgl_sync_level_x(void) { return 0; }
void rgl_maybe_arm_x(const char *why) { (void) why; }
void fxShadowInvalidateTexSource(void) { }

#include "cubeface_extract.inc"   /* fxsetup.c: fxcm_sample, the FXCM_KIND block, fxcm_kind */
#include "raster_extract.inc"     /* fxsetup.c: fxSetupZBias, fxSetupCull - verbatim */

/* ------------------------------------------------------------------ */
/* Glide: the chip state each draw sees                                 */
/* ------------------------------------------------------------------ */
static int g_cull = -99, g_bias = -99999, g_zfunc = -99;
struct drawrec { int cull, bias, zfunc; unsigned n; };
#define MAXDRAWS 64
static struct drawrec draws[MAXDRAWS];
static int ndraws;

FX_ENTRY void FX_CALL grCullMode(GrCullMode_t mode) { g_cull = (int) mode; }
FX_ENTRY void FX_CALL grDepthBiasLevel(FxI32 level) { g_bias = (int) level; }
FX_ENTRY void FX_CALL grDepthBufferFunction(GrCmpFnc_t f) { g_zfunc = (int) f; }
FX_ENTRY void FX_CALL grDrawVertexArrayContiguous(FxU32 mode, FxU32 n, void *p, FxU32 stride)
{
   (void) mode; (void) p; (void) stride;
   if (ndraws < MAXDRAWS) {
      draws[ndraws].cull = g_cull;
      draws[ndraws].bias = g_bias;
      draws[ndraws].zfunc = g_zfunc;
      draws[ndraws].n = n;
   }
   ndraws++;
}
void FX_grHints_NoLock(GrHint_t t, FxU32 m) { (void) t; (void) m; }
/* fxsetup.c's face setup (not compiled here): textures only - it touches no
 * raster state */
void fxSetupTextureFace(GLcontext *c, GLuint unit, struct gl_texture_object *face)
{
   (void) c; (void) unit; (void) face;
}

/* ------------------------------------------------------------------ */
static GLcontext *ctx;
static fxMesaContext fxm;
static struct gl_pixelstore_attrib unpack;
static int fails;

#define CHECK(cond, ...) do { if (cond) { printf("ok   "); } else { printf("FAIL "); fails++; } \
                              printf(__VA_ARGS__); printf("\n"); } while (0)

/* Mesa core's part of glTexImage2D (teximage.c), as icd_cubeface_real.c */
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

/* the vertex buffer: 8 vertices, the cube unit's (s, t, r) and clip coords */
#define NV 8
static GLfloat tcdata[NV][4], clipdata[NV][4];
static GLvector4f tcvec, clipvec;
static GLfloat winmap[16] = { 1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1 };

static void
dummy_interp(GLcontext *c, GLfloat t, GLuint dst, GLuint out, GLuint in, GLboolean fb)
{
   (void) c; (void) t; (void) dst; (void) out; (void) in; (void) fb;
}

static void
set_dir(int i, float x, float y, float z)
{
   tcdata[i][0] = x; tcdata[i][1] = y; tcdata[i][2] = z; tcdata[i][3] = 1.0f;
   clipdata[i][0] = 0.1f * (float) i; clipdata[i][1] = 0.05f * (float) i;
   clipdata[i][2] = 0.5f; clipdata[i][3] = 1.0f;
   fxm->verts[i].x = clipdata[i][0];
   fxm->verts[i].y = clipdata[i][1];
   fxm->verts[i].ooz = clipdata[i][2];
   fxm->verts[i].oow = 1.0f;
}

/* vertices 0-2 a triangle, 3-4 a line (or two points), 5-7 a triangle */
static void
one_face_tris(void)
{
   set_dir(0, 1.0f, 0.10f, 0.20f);
   set_dir(1, 1.0f, 0.20f, 0.10f);
   set_dir(2, 1.0f, 0.15f, 0.30f);
   set_dir(3, 1.0f, 0.00f, 0.00f);
   set_dir(4, 1.0f, 0.10f, 0.00f);
   set_dir(5, 1.0f, 0.30f, 0.20f);
   set_dir(6, 1.0f, 0.40f, 0.10f);
   set_dir(7, 1.0f, 0.35f, 0.30f);
}

/* both triangles straddle +X / +Z: each is split into two pieces */
static void
split_tris(void)
{
   one_face_tris();
   set_dir(0, 1.0f, 0.0f, 0.5f);
   set_dir(1, 0.5f, 0.0f, 1.0f);
   set_dir(2, 1.0f, 0.3f, 0.9f);
   set_dir(5, 1.0f, 0.1f, 0.5f);
   set_dir(6, 0.5f, 0.1f, 1.0f);
   set_dir(7, 1.0f, 0.4f, 0.9f);
}

/* one vertex buffer as tnl run_render makes it: the render start (the face
 * part of fxvb.c fxCheckTexSizes), every primitive through Mesa's own
 * _tnl_render_tab_verts (INIT -> Render.PrimitiveNotify), Render.Finish */
struct prim { GLenum mode; GLuint start, count; };

static void
run_draw(const char *what, const struct prim *p, int np)
{
   TNLcontext *tnl = TNL_CONTEXT(ctx);
   int i;
   ndraws = 0;
   fxcfRenderStart(ctx);
   for (i = 0; i < np; i++)
      _tnl_render_tab_verts[p[i].mode](ctx, p[i].start, p[i].start + p[i].count,
                                         PRIM_BEGIN | PRIM_END);
   tnl->Driver.Render.Finish(ctx);
   printf("  %s\n", what);
   for (i = 0; i < ndraws && i < MAXDRAWS; i++)
      printf("     draw %d: %u vertices, cull %d, bias %d, zfunc %d\n", i, draws[i].n,
             draws[i].cull, draws[i].bias, draws[i].zfunc);
}

/* every recorded draw with this cull mode, bias (and depth function, unless -1) */
static int
all_drawn(int cull, int bias, int zfunc)
{
   int i;
   if (ndraws > MAXDRAWS)
      return 0;
   for (i = 0; i < ndraws; i++)
      if (draws[i].cull != cull || draws[i].bias != bias || (zfunc >= 0 && draws[i].zfunc != zfunc))
         return 0;
   return 1;
}

/* the state choice fxRunPipeline makes after a state change */
static void
choose_state(void)
{
   fxm->new_gl_state = ~0u;
   fxCheckIsInHardware(ctx);
   fxDDChooseRenderState(ctx);
}

/* GL_POLYGON_OFFSET_FILL with glPolygonOffset(0, units), or none */
static void
offset(float units)
{
   ctx->Polygon.OffsetFill = units != 0.0f;
   ctx->Polygon.OffsetFactor = 0.0f;
   ctx->Polygon.OffsetUnits = units;
   ctx->_TriangleCaps = units != 0.0f ? DD_TRI_OFFSET : 0;
}

/* depth test `func` with or without depth writes */
static void
depth(GLenum func, GLboolean mask)
{
   ctx->Depth.Test = GL_TRUE;
   ctx->Depth.Mask = mask;
   ctx->Depth.Func = func;
   fxm->unitsState.depthTestEnabled = GL_TRUE;
   fxm->unitsState.depthTestFunc = func;
   g_zfunc = (int) (func - GL_NEVER + GR_CMP_NEVER);   /* what fxSetupDepthTest left */
}

int
main(void)
{
   int i, f;
   unsigned long e0;
   TNLcontext *tnl;
   struct gl_texture_object *sky;
   const int LEVEL = -600;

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
   fxm->haveZBuffer = GL_TRUE;
   fxm->haveHwAlpha = GL_TRUE;
   fxm->s2cullOverride = -1;      /* fxdd.c's init */
   fxm->zbiasExact = GL_TRUE;     /* a 32-bit open (fxapi.c fxzb_exact) */
   fxm->verts = (GrVertex *) calloc(2 * NV, sizeof(GrVertex));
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
   srand(1216);
   for (f = 0; f < 6; f++)
      for (i = 0; i < W * W * 4; i++)
         face_px[f][i] = (GLubyte) (rand() & 0xff);

   /* a complete sky cube alone on unit 0 (RETROGL_CUBEMAP=face) */
   sky = _mesa_new_texture_object(ctx, 504, GL_TEXTURE_CUBE_MAP_ARB);
   for (f = 0; f < 6; f++)
      tex_image(sky, GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 0, GL_RGB8, W, W, face_px[f]);
   sky->MinFilter = GL_LINEAR;
   ctx->Texture.Unit[0]._ReallyEnabled = TEXTURE_CUBE_BIT;
   ctx->Texture.Unit[0]._Current = sky;
   ctx->Texture.Unit[0].EnvMode = GL_MODULATE;
   ctx->Texture._EnabledUnits = 0x1;

   /* the tnl hooks of the fx path */
   fxDDInitTriFuncs(ctx);
   tnl = TNL_CONTEXT(ctx);
   tnl->Driver.Render.Interp = dummy_interp;
   tnl->vb.Count = NV;
   tnl->vb.Size = NV;
   tcvec.data = tcdata; tcvec.start = &tcdata[0][0]; tcvec.count = NV; tcvec.stride = 16;
   tcvec.size = 3;
   clipvec.data = clipdata; clipvec.start = &clipdata[0][0]; clipvec.count = NV;
   clipvec.stride = 16; clipvec.size = 4;
   tnl->vb.TexCoordPtr[0] = &tcvec;
   tnl->vb.ClipPtr = &clipvec;
   tnl->vb.Elts = NULL;

   /* back faces culled (CCW front); a constant polygon offset the chip's bias
    * takes (RETROGL_ZBIAS); opaque LESS with depth writes: order-free, binned
    * face by face */
   ctx->Polygon.CullFlag = GL_TRUE;
   ctx->Polygon.CullFaceMode = GL_BACK;
   ctx->Polygon.FrontFace = GL_CCW;
   ctx->Color.ColorMask[0] = ctx->Color.ColorMask[1] = ctx->Color.ColorMask[2] = GL_TRUE;
   ctx->Color.ColorMask[3] = GL_TRUE;
   offset((float) LEVEL);
   depth(GL_LESS, GL_TRUE);
   choose_state();
   CHECK(fxm->d3state == FXD3S_CUBE && (fxm->render_index & FX_CUBE_BIT) && fxm->cfRasterOK
         && fxm->zbiasOn && fxm->zbiasWant == LEVEL,
         "setup: a face draw on the binner, the offset taken by the chip's bias (d3state %u "
         "render_index 0x%x cfRasterOK %d zbiasOn %d want %d)", fxm->d3state, fxm->render_index,
         fxm->cfRasterOK, fxm->zbiasOn, (int) fxm->zbiasWant);

   /* A. the control: the buffer ends with triangles */
   one_face_tris();
   e0 = fxcf_early;
   {
      const struct prim p[] = { { GL_LINES, 3, 2 }, { GL_TRIANGLES, 0, 3 } };
      run_draw("A. glBegin(GL_LINES)..glEnd(); glBegin(GL_TRIANGLES)..glEnd() in one buffer", p, 2);
   }
   CHECK(ndraws == 1 && all_drawn(GR_CULL_NEGATIVE, LEVEL, -1),
         "control: lines then triangles - the bins drawn culled (1) at the offset's bias (%d)", LEVEL);
   CHECK(fxcf_early == e0, "control: a buffer ending with triangles flushes nothing early");

   /* B. triangles then lines in one buffer */
   e0 = fxcf_early;
   {
      const struct prim p[] = { { GL_TRIANGLES, 0, 3 }, { GL_LINES, 3, 2 } };
      run_draw("B. glBegin(GL_TRIANGLES)..glEnd(); glBegin(GL_LINES)..glEnd() in one buffer", p, 2);
   }
   CHECK(ndraws == 1 && all_drawn(GR_CULL_NEGATIVE, LEVEL, -1),
         "triangles then GL_LINES: the bins drawn culled (1) at the offset's bias (%d)", LEVEL);
   CHECK(g_bias == (int) fxm->zbiasLevel && g_cull == (int) fxm->cullMode,
         "triangles then GL_LINES: after the draw the chip holds the bias and cull mode the driver "
         "cached (bias %d/%d, cull %d/%d)", g_bias, (int) fxm->zbiasLevel, g_cull, (int) fxm->cullMode);
   CHECK(fxcf_early == e0 + 1, "triangles then GL_LINES: one early bin flush counted (fxcf_early)");

   /* H. the next buffer, triangles only: the level and the culling, no early flush */
   e0 = fxcf_early;
   {
      const struct prim p[] = { { GL_TRIANGLES, 5, 3 } };
      run_draw("H. the next buffer: triangles only", p, 1);
   }
   CHECK(ndraws == 1 && all_drawn(GR_CULL_NEGATIVE, LEVEL, -1) && fxcf_early == e0,
         "the next buffer, triangles only (DOOM 3's shape): culled at the bias, nothing flushed early");

   /* C. triangles then points */
   e0 = fxcf_early;
   {
      const struct prim p[] = { { GL_TRIANGLES, 0, 3 }, { GL_POINTS, 3, 2 } };
      run_draw("C. triangles then GL_POINTS in one buffer", p, 2);
   }
   CHECK(ndraws == 1 && all_drawn(GR_CULL_NEGATIVE, LEVEL, -1) && fxcf_early == e0 + 1,
         "triangles then GL_POINTS: the bins drawn culled (1) at the offset's bias (%d)", LEVEL);

   /* G. order-free, several bins - a split triangle's two pieces and a
    *    one-face triangle - then lines: every bin drawn early, each culled at
    *    the bias */
   split_tris();
   set_dir(5, 1.0f, 0.30f, 0.20f);
   set_dir(6, 1.0f, 0.40f, 0.10f);
   set_dir(7, 1.0f, 0.35f, 0.30f);
   e0 = fxcf_early;
   {
      const struct prim p[] = { { GL_TRIANGLES, 0, 3 }, { GL_TRIANGLES, 5, 3 }, { GL_LINES, 3, 2 } };
      run_draw("G. order-free: a split triangle, a one-face triangle, then GL_LINES", p, 3);
   }
   CHECK(ndraws == 3 && all_drawn(GR_CULL_NEGATIVE, LEVEL, -1) && fxcf_early == e0 + 1,
         "order-free, three bins then GL_LINES: every bin drawn culled (1) at the bias (%d) (%d draw(s))",
         LEVEL, ndraws);

   /* D. submission order (GL_EQUAL, no depth writes): split triangles, a line,
    *    split triangles - every split run LEQUAL at the bias FXCF_SPLIT_BIAS
    *    nearer than the offset's, culled; the chip back on EQUAL at the
    *    offset's bias afterwards */
   depth(GL_EQUAL, GL_FALSE);
   choose_state();
   split_tris();
   e0 = fxcf_early;
   {
      const struct prim p[] = { { GL_TRIANGLES, 0, 3 }, { GL_LINES, 3, 2 }, { GL_TRIANGLES, 5, 3 } };
      run_draw("D. GL_EQUAL, ordered: split triangles, a line, split triangles in one buffer", p, 3);
   }
   CHECK(ndraws == 4 && all_drawn(GR_CULL_NEGATIVE, LEVEL - FXCF_SPLIT_BIAS, GR_CMP_LEQUAL),
         "GL_EQUAL split pieces around a line: every run LEQUAL (3) at the bias %d - 16, culled "
         "(%d draw(s))", LEVEL, ndraws);
   CHECK(g_zfunc == GR_CMP_EQUAL && g_bias == (int) fxm->zbiasLevel,
         "GL_EQUAL: the depth function and the bias are restored after the draw (zfunc %d, bias "
         "%d/%d)", g_zfunc, g_bias, (int) fxm->zbiasLevel);
   CHECK(fxcf_early == e0 + 1, "GL_EQUAL around a line: one early flush counted");

   /* E. the same with no polygon offset: -16 from 0 (0.1.94 as integrated
    *    already right - the line's bias equals the cached 0) */
   offset(0.0f);
   choose_state();
   {
      const struct prim p[] = { { GL_TRIANGLES, 0, 3 }, { GL_LINES, 3, 2 }, { GL_TRIANGLES, 5, 3 } };
      run_draw("E. as D, no polygon offset", p, 3);
   }
   CHECK(ndraws == 4 && all_drawn(GR_CULL_NEGATIVE, -FXCF_SPLIT_BIAS, GR_CMP_LEQUAL),
         "GL_EQUAL, no offset: every split run LEQUAL at -16, culled (%d draw(s))", ndraws);

   /* F. no offset, order-free, triangles then a line: the cull mode alone */
   depth(GL_LESS, GL_TRUE);
   choose_state();
   one_face_tris();
   {
      const struct prim p[] = { { GL_TRIANGLES, 0, 3 }, { GL_LINES, 3, 2 } };
      run_draw("F. no offset: triangles then GL_LINES", p, 2);
   }
   CHECK(ndraws == 1 && all_drawn(GR_CULL_NEGATIVE, 0, -1),
         "no offset, triangles then GL_LINES: the bins drawn back-face culled (1)");

   printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
   return fails ? 1 : 0;
}
