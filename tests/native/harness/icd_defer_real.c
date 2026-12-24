/* icd_defer_real.c - driven by tests/python/test_icd_defer_real.py
 *
 * voodoo-cleanroom ICD 0.1.108-defer, lever D (call deferral, fork
 * retro3dfx-0108-defer): RETROGL_DEFER=<bytes> holds the last draws of an
 * eligible pipeline run in a delay line and makes them before the next Glide
 * call of any other kind (fxdefer.h's gates, fxtris.c fxdf_*). This harness
 * RUNS the fork's own driver - fxtris.c, fxsetup.c, fxdd.c, fxapi.c,
 * fxtexman.c, fxddspan.c, fxglidew.c, fxvb.c and Mesa's tnl/t_vb_render.c
 * (the render stage, the clip tables, clip_elt_triangles), compiled natively
 * from `git archive` of a commit - over a recording Glide, and writes every
 * Glide call of each sequence to <outdir>/<sequence>.ev:
 *
 *   - a draw is FLATTENED into its triangles ("T a b c"), lines ("L a b") and
 *     points ("P a"), each vertex a hash of the bytes the vertex layout
 *     (grVertexLayout) tells Glide to read, at the moment of the call - so a
 *     list cut into a head and a held tail, a held clipped polygon made as a
 *     fan, or a held triangle made later reads exactly as the undeferred
 *     calls did, and a held call whose vertices were overwritten before it
 *     was made does not;
 *   - every other Glide call is one line, its name and its scalar arguments
 *     (pointers as "p": the Glide state blob, palettes, texels).
 *
 * The python side runs the same build twice, RETROGL_DEFER unset and 940, and
 * the streams must be equal line for line; the base (the integration, fork
 * 15a6742, which has no deferral) must give the stream of the candidate with
 * the switch unset. Every stub also checks that no Glide call but one the
 * delay line makes itself runs while calls are held (fxdf_n && !fxdf_flushing:
 * "viol=" in the summary line). Two probes count as violations too: after a
 * GL entry point that must make what is held without a Glide call of its own
 * (glFlush's Driver.Flush, a make-current to no context: held_after) the
 * line must be empty, and fxdf_draw_ok must be 0 after every fxRunPipeline.
 * The summary line also carries the line's counters (holds, drains, splits,
 * copies, each flush site), which the python side compares with recorded
 * values (review repair, fork 736d51c, 2026-12-24).
 *
 * The vertex transform is a stand-in for Mesa's (identity matrices: clip =
 * object coordinates, Mesa's cliptest bits, NDC = clip / w), which starts as
 * an init function that points the stage at its run function and runs that,
 * as t_vb_vertex.c's does (the kcyc_vtx timer's fix, fork 413c1b2, is checked
 * against that shape: "--kcyc"). Everything from the pipeline's entry on is the
 * fork's: fxRunPipeline, fxSetupFXUnits, fxDDChooseRenderState,
 * fxChooseVertexState, the emit and the clip interpolation (fxvbtmp.h), the
 * render tables, fxFastRenderClippedPoly, the delay line and its gates.
 *
 * usage: icd_defer_real <outdir> [sequence...]      every sequence, or the named
 *        icd_defer_real --switches                  fxdf_read_switches' values
 *        icd_defer_real --kcyc                      vertex-stage runs timed
 * Prints "SEQ <name> ..." per sequence and exits non-zero on a harness error.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <stdint.h>
#include <math.h>
#include "glheader.h"
#include "mtypes.h"
#include "imports.h"
#include "macros.h"
#include "tnl/t_context.h"
#include "tnl/t_pipeline.h"
#include "swrast/swrast.h"
#include "fxdrv.h"

/* 2048 (was 1200): fullstore's 400 triangles, 300 of them clipped, put
 * 1,200 vertices in the buffer and 600 clip-made ones after them; the
 * other sequences' streams are unchanged by the size (it is only the
 * store's end) */
#define VBSIZE 2048

/* ------------------------------------------------------------------ */
/* the event stream                                                    */
/* ------------------------------------------------------------------ */
static FILE *evf;
static unsigned ev_h;
static unsigned long ev_n, ev_tris, ev_lines, ev_points, ev_drawcalls, ev_strips, viol_n;
static char viol_what[256];

static unsigned
fnv(unsigned h, const void *p, size_t n)
{
   const unsigned char *b = (const unsigned char *) p;
   while (n--) {
      h ^= *b++;
      h *= 16777619u;
   }
   return h;
}

static void
ev_put(const char *s)
{
   ev_h = fnv(ev_h, s, strlen(s));
   ev_h = fnv(ev_h, "\n", 1);
   ev_n++;
   if (evf) {
      fputs(s, evf);
      fputc('\n', evf);
   }
}

static void
ev_printf(const char *fmt, ...)
{
   char b[600];
   va_list ap;
   va_start(ap, fmt);
   vsnprintf(b, sizeof(b), fmt, ap);
   va_end(ap);
   ev_put(b);
}

#ifdef FXDEFER_H
/* the delay line's counters (fxtris.c; not in fxdefer.h) */
extern unsigned long fxdf_site[FXDF_NKINDS], fxdf_site_t[FXDF_NKINDS];
extern unsigned long fxdf_nhold, fxdf_nhold_t, fxdf_ndrain, fxdf_ndrain_t, fxdf_nsplit, fxdf_nsplit_t;
extern unsigned long fxdf_nelig, fxdf_nelig_t, fxdf_ncopy, fxdf_ncopy_t;
#endif

/* nothing but the delay line's own calls may reach Glide while it holds
 * calls (the candidate only: the base has no delay line) */
static void
held_check(const char *name)
{
#ifdef FXDEFER_H
   if (fxdf_n && !fxdf_flushing) {
      if (!viol_n)
         snprintf(viol_what, sizeof(viol_what), "%s with %d call(s) held", name, fxdf_n);
      viol_n++;
      ev_printf("VIOLATION %s held=%d", name, fxdf_n);
   }
#else
   (void) name;
#endif
}

/* after a GL entry point that must make whatever is held, with no Glide
 * call of its own after it (glFlush, a make-current to no context): the
 * candidate must hold nothing now (the gate cannot see this - nothing
 * reaches Glide) */
static void
held_after(const char *what)
{
#ifdef FXDEFER_H
   if (fxdf_n) {
      if (!viol_n)
         snprintf(viol_what, sizeof(viol_what), "%s left %d call(s) held", what, fxdf_n);
      viol_n++;
      ev_printf("VIOLATION %s left held=%d", what, fxdf_n);
   }
#else
   (void) what;
#endif
}

/* a state call's line */
static char rb[600];
static int rbn;
static void
rec_begin(const char *name)
{
   held_check(name);
   rbn = snprintf(rb, sizeof(rb), "%s", name);
}
static void
rec_u(unsigned long v)
{
   if (rbn < (int) sizeof(rb) - 24)
      rbn += snprintf(rb + rbn, sizeof(rb) - rbn, " %lx", v);
}
static void
rec_f(double d)
{
   float f = (float) d;
   unsigned u;
   memcpy(&u, &f, 4);
   if (rbn < (int) sizeof(rb) - 24)
      rbn += snprintf(rb + rbn, sizeof(rb) - rbn, " f%08x", u);
}
static void
rec_p(const void *p)
{
   (void) p;
   if (rbn < (int) sizeof(rb) - 24)
      rbn += snprintf(rb + rbn, sizeof(rb) - rbn, " p");
}
static void
rec_end(void)
{
   ev_put(rb);
}

/* ------------------------------------------------------------------ */
/* the vertex layout Glide has, and a vertex as Glide reads it          */
/* ------------------------------------------------------------------ */
static struct { unsigned param; int offset, on; } lay[16];
static int nlay;

static int
param_bytes(unsigned p)
{
   switch (p) {
   case GR_PARAM_XY: return 8;
   case GR_PARAM_RGB: return 12;
   case GR_PARAM_ST0: case GR_PARAM_ST1: case GR_PARAM_ST2: return 8;
   default: return 4;
   }
}

static void
lay_reset(void)
{
   nlay = 0;
}

static void
lay_set(unsigned param, int offset, unsigned mode)
{
   int i;
   for (i = 0; i < nlay; i++)
      if (lay[i].param == param)
         break;
   if (i == nlay) {
      if (nlay == 16)
         return;
      nlay++;
   }
   lay[i].param = param;
   lay[i].offset = offset;
   lay[i].on = mode == GR_PARAM_ENABLE;
}

static unsigned
vhash(const void *pv)
{
   const unsigned char *v = (const unsigned char *) pv;
   unsigned h = 2166136261u;
   int i;
   for (i = 0; i < nlay; i++)
      if (lay[i].on) {
         h = fnv(h, &lay[i].param, sizeof(lay[i].param));
         h = fnv(h, v + lay[i].offset, (size_t) param_bytes(lay[i].param));
      }
   return h;
}

static void
ev_tri(const void *a, const void *b, const void *c)
{
   ev_printf("T %08x %08x %08x", vhash(a), vhash(b), vhash(c));
   ev_tris++;
}

static void
ev_line(const void *a, const void *b)
{
   ev_printf("L %08x %08x", vhash(a), vhash(b));
   ev_lines++;
}

static void
ev_point(const void *a)
{
   ev_printf("P %08x", vhash(a));
   ev_points++;
}

/* one array draw, flattened: v(i) is vertex i */
static void
flatten(FxU32 mode, FxU32 n, const void *(*v)(const void *, FxU32, FxU32), const void *base,
        FxU32 stride)
{
   FxU32 i;
   switch (mode) {
   case GR_TRIANGLES:
      for (i = 0; i + 2 < n; i += 3)
         ev_tri(v(base, i, stride), v(base, i + 1, stride), v(base, i + 2, stride));
      break;
   case GR_TRIANGLE_STRIP:
   case GR_TRIANGLE_STRIP_CONTINUE:
      /* the GL strip rule: odd triangles swap their first two vertices */
      for (i = 0; i + 2 < n; i++) {
         if (i & 1)
            ev_tri(v(base, i + 1, stride), v(base, i, stride), v(base, i + 2, stride));
         else
            ev_tri(v(base, i, stride), v(base, i + 1, stride), v(base, i + 2, stride));
      }
      break;
   case GR_TRIANGLE_FAN:
   case GR_TRIANGLE_FAN_CONTINUE:
   case GR_POLYGON:
      for (i = 1; i + 1 < n; i++)
         ev_tri(v(base, 0, stride), v(base, i, stride), v(base, i + 1, stride));
      break;
   case GR_LINES:
      for (i = 0; i + 1 < n; i += 2)
         ev_line(v(base, i, stride), v(base, i + 1, stride));
      break;
   case GR_LINE_STRIP:
      for (i = 0; i + 1 < n; i++)
         ev_line(v(base, i, stride), v(base, i + 1, stride));
      break;
   case GR_POINTS:
      for (i = 0; i < n; i++)
         ev_point(v(base, i, stride));
      break;
   default:
      ev_printf("DRAWMODE %lx %lu", (unsigned long) mode, (unsigned long) n);
   }
}

static const void *
v_ptrs(const void *base, FxU32 i, FxU32 stride)
{
   (void) stride;
   return ((void *const *) base)[i];
}

static const void *
v_contig(const void *base, FxU32 i, FxU32 stride)
{
   return (const char *) base + (size_t) i * stride;
}

/* ------------------------------------------------------------------ */
/* Glide: the draws (flattened), the queries, the LFB, the layout       */
/* ------------------------------------------------------------------ */
FX_ENTRY void FX_CALL
(grDrawTriangle)(const void *a, const void *b, const void *c)
{
   held_check("grDrawTriangle");
   ev_drawcalls++;
   ev_tri(a, b, c);
}

FX_ENTRY void FX_CALL
(grDrawVertexArray)(FxU32 mode, FxU32 Count, void *pointers)
{
   held_check("grDrawVertexArray");
   ev_drawcalls++;
   if (mode == GR_TRIANGLE_STRIP)
      ev_strips++;
   flatten(mode, Count, v_ptrs, pointers, 0);
}

FX_ENTRY void FX_CALL
(grDrawVertexArrayContiguous)(FxU32 mode, FxU32 Count, void *pointers, FxU32 stride)
{
   held_check("grDrawVertexArrayContiguous");
   ev_drawcalls++;
   flatten(mode, Count, v_contig, pointers, stride);
}

FX_ENTRY void FX_CALL
(grAADrawTriangle)(const void *a, const void *b, const void *c, FxBool ab, FxBool bc, FxBool ca)
{
   held_check("grAADrawTriangle");
   ev_drawcalls++;
   ev_printf("AT %08x %08x %08x %d %d %d", vhash(a), vhash(b), vhash(c), ab, bc, ca);
   ev_tris++;
}

FX_ENTRY void FX_CALL
(grDrawLine)(const void *a, const void *b)
{
   held_check("grDrawLine");
   ev_drawcalls++;
   ev_line(a, b);
}

FX_ENTRY void FX_CALL
(grDrawPoint)(const void *a)
{
   held_check("grDrawPoint");
   ev_drawcalls++;
   ev_point(a);
}

FX_ENTRY void FX_CALL
(grVertexLayout)(FxU32 param, FxI32 offset, FxU32 mode)
{
   rec_begin("grVertexLayout");
   rec_u(param);
   rec_u((unsigned long) offset);
   rec_u(mode);
   rec_end();
   lay_set(param, offset, mode);
}

FX_ENTRY FxBool FX_CALL
(grReset)(FxU32 what)
{
   rec_begin("grReset");
   rec_u(what);
   rec_end();
   if (what == GR_VERTEX_PARAMETER)
      lay_reset();
   return FXTRUE;
}

static int g_colDepth = 16;

FX_ENTRY FxU32 FX_CALL
(grGet)(FxU32 pname, FxU32 plength, FxI32 *params)
{
   FxU32 i, n = plength / 4;
   rec_begin("grGet");
   rec_u(pname);
   rec_u(plength);
   rec_end();
   for (i = 0; i < n; i++)
      params[i] = 1;
   switch (pname) {
   case GR_NUM_BOARDS: params[0] = 1; break;
   case GR_MEMORY_FB: params[0] = 32 << 20; break;
   case GR_NUM_TMU: params[0] = 2; break;
   case GR_REVISION_FB: case GR_REVISION_TMU: params[0] = 1; break;
   case GR_MEMORY_TMU: params[0] = 16 << 20; break;
   case GR_NUM_FB: params[0] = 2; break;
   case GR_GLIDE_STATE_SIZE: params[0] = 4096; break;
   case GR_FOG_TABLE_ENTRIES: params[0] = 64; break;
   case GR_TEXTURE_ALIGN: params[0] = 16; break;
   case GR_MAX_TEXTURE_SIZE: params[0] = 2048; break;
   case GR_MAX_TEXTURE_ASPECT_RATIO: params[0] = 3; break;
   case GR_BITS_DEPTH: params[0] = g_colDepth == 32 ? 24 : 16; break;
   case GR_GAMMA_TABLE_ENTRIES: params[0] = 256; break;
   case GR_BITS_GAMMA: params[0] = 8; break;
   case GR_PENDING_BUFFERSWAPS: params[0] = 0; break;
   case GR_VIEWPORT:
      if (n >= 4) { params[0] = 0; params[1] = 0; params[2] = 640; params[3] = 480; }
      break;
   case GR_BITS_RGBA:
      if (n >= 4) {
         params[0] = g_colDepth == 32 ? 8 : 5;
         params[1] = g_colDepth == 32 ? 8 : 6;
         params[2] = g_colDepth == 32 ? 8 : 5;
         params[3] = g_colDepth == 32 ? 8 : 0;
      }
      break;
   default:
      break;
   }
   return plength;
}

FX_ENTRY const char * FX_CALL
(grGetString)(FxU32 pname)
{
   rec_begin("grGetString");
   rec_u(pname);
   rec_end();
   switch (pname) {
   case GR_HARDWARE: return "Voodoo5 (tm)";
   case GR_EXTENSION:
      return " CHROMARANGE TEXCHROMA TEXMIRROR PALETTE6666 FOGCOORD PIXEXT TEXTUREBUFFER "
             "TEXFMT COMBINE GETGAMMA GETREGISTRY RETRO3DFX_PARTIALROW ";
   case GR_RENDERER: return "Glide";
   case GR_VENDOR: return "3Dfx Interactive";
   case GR_VERSION: return "3.10.00.0000";
   }
   return "";
}

/* the partial-row texture extension (fxtexman.c fxPartialRowExt): called
 * through its own pointer, past fxdefer.h's macros */
static FxBool FX_CALL
rec_partialrow(GrChipID_t tmu, FxU32 start, GrLOD_t lod, GrLOD_t large, GrAspectRatio_t asp,
               GrTextureFormat_t fmt, FxU32 eo, void *data, int t, int s0, int s1)
{
   rec_begin("grTexDownloadMipMapLevelPartialRowExt");
   rec_u(tmu); rec_u(start); rec_u((unsigned long) lod); rec_u((unsigned long) large);
   rec_u((unsigned long) asp); rec_u(fmt); rec_u(eo); rec_p(data);
   rec_u((unsigned long) t); rec_u((unsigned long) s0); rec_u((unsigned long) s1);
   rec_end();
   return FXTRUE;
}

FX_ENTRY GrProc FX_CALL
(grGetProcAddress)(char *procName)
{
   rec_begin("grGetProcAddress");
   rec_end();
   ev_printf("  proc %s", procName);
   if (!strcmp(procName, "grTexDownloadMipMapLevelPartialRowExt"))
      return (GrProc) rec_partialrow;
   return NULL;
}

FX_ENTRY FxI32 FX_CALL
(grQueryResolutions)(const GrResolution *resTemplate, GrResolution *output)
{
   (void) resTemplate; (void) output;
   rec_begin("grQueryResolutions");
   rec_end();
   return 0;
}

FX_ENTRY FxU32 FX_CALL
(grTexMinAddress)(GrChipID_t tmu)
{
   rec_begin("grTexMinAddress");
   rec_u(tmu);
   rec_end();
   return 0;
}

FX_ENTRY FxU32 FX_CALL
(grTexMaxAddress)(GrChipID_t tmu)
{
   rec_begin("grTexMaxAddress");
   rec_u(tmu);
   rec_end();
   return 16u << 20;
}

FX_ENTRY FxU32 FX_CALL
(grTexTextureMemRequired)(FxU32 evenOdd, GrTexInfo *info)
{
   (void) info;
   rec_begin("grTexTextureMemRequired");
   rec_u(evenOdd);
   rec_end();
   return 4096;
}

FX_ENTRY FxU32 FX_CALL
(grTexCalcMemRequired)(GrLOD_t lodmin, GrLOD_t lodmax, GrAspectRatio_t aspect,
                       GrTextureFormat_t fmt)
{
   rec_begin("grTexCalcMemRequired");
   rec_u((unsigned long) lodmin); rec_u((unsigned long) lodmax);
   rec_u((unsigned long) aspect); rec_u(fmt);
   rec_end();
   return 4096;
}

static unsigned char lfb_mem[480 * 2560 + 64];

FX_ENTRY FxBool FX_CALL
(grLfbLock)(GrLock_t type, GrBuffer_t buffer, GrLfbWriteMode_t writeMode,
            GrOriginLocation_t origin, FxBool pixelPipeline, GrLfbInfo_t *info)
{
   rec_begin("grLfbLock");
   rec_u(type); rec_u(buffer); rec_u(writeMode); rec_u(origin); rec_u((unsigned long) pixelPipeline);
   rec_end();
   info->lfbPtr = lfb_mem;
   info->strideInBytes = 2560;
   info->writeMode = writeMode;
   info->origin = origin;
   return FXTRUE;
}

FX_ENTRY FxBool FX_CALL
(grLfbUnlock)(GrLock_t type, GrBuffer_t buffer)
{
   rec_begin("grLfbUnlock");
   rec_u(type); rec_u(buffer);
   rec_end();
   return FXTRUE;
}

FX_ENTRY FxBool FX_CALL
(grLfbReadRegion)(GrBuffer_t src_buffer, FxU32 src_x, FxU32 src_y, FxU32 src_width,
                  FxU32 src_height, FxU32 dst_stride, void *dst_data)
{
   rec_begin("grLfbReadRegion");
   rec_u(src_buffer); rec_u(src_x); rec_u(src_y); rec_u(src_width); rec_u(src_height);
   rec_u(dst_stride);
   rec_end();
   memset(dst_data, 0x5a, (size_t) dst_stride * src_height);
   return FXTRUE;
}

FX_ENTRY GrContext_t FX_CALL
(grSstWinOpen)(FxU32 hWnd, GrScreenResolution_t screen_resolution, GrScreenRefresh_t refresh_rate,
               GrColorFormat_t color_format, GrOriginLocation_t origin_location, int nColBuffers,
               int nAuxBuffers)
{
   rec_begin("grSstWinOpen");
   rec_u(hWnd); rec_u(screen_resolution); rec_u(refresh_rate); rec_u(color_format);
   rec_u(origin_location); rec_u((unsigned long) nColBuffers); rec_u((unsigned long) nAuxBuffers);
   rec_end();
   return 1;
}

/* every other gr* entry of the fork's glide.h, generated by the python side:
 * the name and the scalar arguments (pointers as "p"), held_check first */
#include "glide_rec.inc"

/* the extension pointers (fxg.c tdfx_hook_glide fills them from
 * grGetProcAddress on the box), generated from the fork's struct tdfx_glide */
#include "glide_ext_rec.inc"

void
tdfx_hook_glide(struct tdfx_glide *Glide, int pointcast)
{
   (void) pointcast;
   ext_rec_hook(Glide);
}

/* glideutl.h's fog tables (fxsetup.c fxSetupFog) */
void FX_CALL guFogGenerateExp(GrFog_t *fogtable, float density) { (void) fogtable; (void) density; }
void FX_CALL guFogGenerateExp2(GrFog_t *fogtable, float density) { (void) fogtable; (void) density; }
void FX_CALL guFogGenerateLinear(GrFog_t *fogtable, float nearZ, float farZ)
{
   (void) fogtable; (void) nearZ; (void) farZ;
}

/* ------------------------------------------------------------------ */
/* what the rest of Mesa and of the ICD defines (files not compiled)    */
/* ------------------------------------------------------------------ */
unsigned long fxcf_draws, fxcf_early, fxcf_layout, fxcf_levels, fxcf_lost, fxcf_noraster;
unsigned long fxcf_notready, fxcf_ordered, fxcf_paletted, fxcf_pieces, fxcf_primed, fxcf_prims;
unsigned long fxcf_relaxed, fxcf_soft, fxcf_split, fxcf_stale, fxcf_switches, fxcf_tris;
int fxls_known = 1, fxls_mode_cur = 0;
void *_glapi_Context;
unsigned long rgl_swaps;
int rgl_armed;
int tnl_compact_mode, tnl_compact2_mode, tnl_reuse_mode;
unsigned long tnl_compact_n, tnl_compact2_n, tnl_compact_idx, tnl_compact_range, tnl_compact_uniq;
unsigned long long tnl_vboguard_n[2];
GLboolean _mesa_texstore_round16;
GLfloat _mesa_ubyte_to_float_color_tab[256];

void (*tnl_vboguard_note)(int what, unsigned int array, unsigned int hi, unsigned long long need,
                          unsigned long long size, unsigned int name, int has_data);

void
rgl_log_x(const char *fmt, ...)
{
   va_list ap;
   va_start(ap, fmt);
   printf("LOG ");
   vprintf(fmt, ap);
   printf("\n");
   va_end(ap);
}
void rgl_sync_x(const char *fmt, ...) { (void) fmt; }
int rgl_sync_level_x(void) { return 0; }
void rgl_maybe_arm_x(const char *why) { (void) why; }
const char *fxwgl_exe_path(void) { return "C:\\GAMES\\HARNESS\\TEST.EXE"; }

void fxcfFreeAll(GLcontext *c) { (void) c; }
void fxlsFreeAll(void) { }
void fxlsLogTotals(void) { }

static GLcontext *cur_ctx;
void _mesa_enable_extension(GLcontext *c, const char *name) { (void) c; (void) name; }
GLcontext *_mesa_get_current_context(void) { return cur_ctx; }
void
_mesa_make_current(GLcontext *c, GLframebuffer *b)
{
   (void) b;
   cur_ctx = c;
   _glapi_Context = c;
}
void _mesa_notifySwapBuffers(GLcontext *c) { (void) c; }
void
_mesa_set_viewport(GLcontext *c, GLint x, GLint y, GLsizei w, GLsizei h)
{
   (void) x; (void) y;
   c->Viewport.Width = w;
   c->Viewport.Height = h;
}
void _mesa_record_error(GLcontext *c, GLenum e) { (void) c; (void) e; }

static struct swrast_device_driver swdd;
GLboolean _swrast_CreateContext(GLcontext *c) { (void) c; return GL_TRUE; }
void _swrast_DestroyContext(GLcontext *c) { (void) c; }
struct swrast_device_driver *_swrast_GetDeviceDriverReference(GLcontext *c) { (void) c; return &swdd; }
void _swrast_InvalidateState(GLcontext *c, GLuint s) { (void) c; (void) s; }
void _swrast_allow_vertex_fog(GLcontext *c, GLboolean v) { (void) c; (void) v; }
void _swrast_allow_pixel_fog(GLcontext *c, GLboolean v) { (void) c; (void) v; }
void _swrast_ResetLineStipple(GLcontext *c) { (void) c; }
void _swrast_flush(GLcontext *c) { (void) c; ev_put("swrast_flush"); }
void
_swrast_Clear(GLcontext *c, GLbitfield mask, GLboolean all, GLint x, GLint y, GLint w, GLint h)
{
   (void) c; (void) all; (void) x; (void) y; (void) w; (void) h;
   ev_printf("swrast_Clear %x", mask);
}
void
_swrast_ReadPixels(GLcontext *c, GLint x, GLint y, GLsizei w, GLsizei h, GLenum f, GLenum t,
                   const struct gl_pixelstore_attrib *p, GLvoid *d)
{
   (void) c; (void) x; (void) y; (void) w; (void) h; (void) f; (void) t; (void) p; (void) d;
   ev_put("swrast_ReadPixels");
}
GLboolean _ac_CreateContext(GLcontext *c) { (void) c; return GL_TRUE; }
void _ac_DestroyContext(GLcontext *c) { (void) c; }
void _ac_InvalidateState(GLcontext *c, GLuint s) { (void) c; (void) s; }
GLboolean _swsetup_CreateContext(GLcontext *c) { (void) c; return GL_TRUE; }
void _swsetup_DestroyContext(GLcontext *c) { (void) c; }
void _swsetup_InvalidateState(GLcontext *c, GLuint s) { (void) c; (void) s; }
void _tnl_InvalidateState(GLcontext *c, GLuint s) { (void) c; (void) s; }
void _tnl_allow_vertex_fog(GLcontext *c, GLboolean v) { (void) c; (void) v; }
void _tnl_allow_pixel_fog(GLcontext *c, GLboolean v) { (void) c; (void) v; }

/* ------------------------------------------------------------------ */
/* tnl: the context, the pipeline and a vertex transform stand-in        */
/* ------------------------------------------------------------------ */
static GLfloat objv[VBSIZE][4], colv[VBSIZE][4], clipv[VBSIZE][4], ndcv[VBSIZE][4];
static GLubyte clipm[VBSIZE];
static GLvector4f objvec, colvec, clipvec, ndcvec;
static volatile unsigned long burn_sink;
static unsigned long vs_runs;

static void
vec_init(GLvector4f *v, GLfloat (*data)[4])
{
   memset(v, 0, sizeof(*v));
   v->data = data;
   v->start = (GLfloat *) data;
   v->count = VBSIZE;
   v->stride = 4 * sizeof(GLfloat);
   v->size = 4;
   v->flags = VEC_SIZE_4;
}

/* Mesa's cliptest (math/m_clip_tmp.h), identity matrices */
static GLboolean
vs_run(GLcontext *c, struct tnl_pipeline_stage *s)
{
   TNLcontext *t = TNL_CONTEXT(c);
   struct vertex_buffer *VB = &t->vb;
   GLubyte ormask = 0, andmask = 0xff;
   GLuint i;
   unsigned long k;
   (void) s;
   for (i = 0; i < VB->Count; i++) {
      const GLfloat x = objv[i][0], y = objv[i][1], z = objv[i][2], w = objv[i][3];
      GLubyte m = 0;
      clipv[i][0] = x; clipv[i][1] = y; clipv[i][2] = z; clipv[i][3] = w;
      if (-x + w < 0) m |= CLIP_RIGHT_BIT;
      if (x + w < 0) m |= CLIP_LEFT_BIT;
      if (-y + w < 0) m |= CLIP_TOP_BIT;
      if (y + w < 0) m |= CLIP_BOTTOM_BIT;
      if (-z + w < 0) m |= CLIP_FAR_BIT;
      if (z + w < 0) m |= CLIP_NEAR_BIT;
      clipm[i] = m;
      ormask |= m;
      andmask &= m;
      if (!m) {
         const GLfloat oow = 1.0F / w;
         ndcv[i][0] = x * oow; ndcv[i][1] = y * oow; ndcv[i][2] = z * oow; ndcv[i][3] = oow;
      } else {
         ndcv[i][0] = ndcv[i][1] = ndcv[i][2] = 0.0F;
         ndcv[i][3] = 1.0F;
      }
   }
   VB->ClipPtr = &clipvec;
   VB->NdcPtr = &ndcvec;
   VB->ClipMask = clipm;
   VB->ClipOrMask = ormask;
   VB->ClipAndMask = andmask;
   /* the cost the kcyc_vtx timer has to see */
   for (k = 0; k < 20000; k++)
      burn_sink += k * 7u;
   vs_runs++;
   return (andmask & CLIP_ALL_BITS) ? GL_FALSE : GL_TRUE;
}

/* t_vb_vertex.c's shape: init allocates its store, points the stage at
 * the run function and runs that (the kcyc fix's reason) */
static GLboolean
vs_init(GLcontext *c, struct tnl_pipeline_stage *s)
{
   s->privatePtr = (void *) 1;
   s->run = vs_run;
   return s->run(c, s);
}

static void vs_check(GLcontext *c, struct tnl_pipeline_stage *s) { (void) c; s->active = GL_TRUE; }
static void vs_dtr(struct tnl_pipeline_stage *s) { s->privatePtr = NULL; }
static void off_check(GLcontext *c, struct tnl_pipeline_stage *s) { (void) c; s->active = GL_FALSE; }
static void off_dtr(struct tnl_pipeline_stage *s) { (void) s; }

const struct tnl_pipeline_stage _tnl_vertex_transform_stage =
   { "modelview/project/cliptest", 0, 0, GL_TRUE, 0, 0, 0, NULL, vs_dtr, vs_check, vs_init };
#define OFF_STAGE(n) \
   const struct tnl_pipeline_stage n = { #n, 0, 0, GL_FALSE, 0, 0, 0, NULL, off_dtr, off_check, NULL }
OFF_STAGE(_tnl_normal_transform_stage);
OFF_STAGE(_tnl_lighting_stage);
OFF_STAGE(_tnl_fog_coordinate_stage);
OFF_STAGE(_tnl_texgen_stage);
OFF_STAGE(_tnl_texture_transform_stage);
OFF_STAGE(_tnl_point_attenuation_stage);
OFF_STAGE(_tnl_vertex_program_stage);

GLboolean
_tnl_CreateContext(GLcontext *c)
{
   TNLcontext *t = (TNLcontext *) calloc(1, sizeof(TNLcontext));
   c->swtnl_context = t;
   t->vb.Size = VBSIZE;
   t->NeedNdcCoords = GL_TRUE;
   t->render_inputs = _TNL_BIT_POS | _TNL_BIT_COLOR0;
   return GL_TRUE;
}

void
_tnl_DestroyContext(GLcontext *c)
{
   free(c->swtnl_context);
   c->swtnl_context = NULL;
}

void
_tnl_destroy_pipeline(GLcontext *c)
{
   TNLcontext *t = TNL_CONTEXT(c);
   memset(&t->pipeline, 0, sizeof(t->pipeline));
}

void
_tnl_install_pipeline(GLcontext *c, const struct tnl_pipeline_stage **stages)
{
   TNLcontext *t = TNL_CONTEXT(c);
   GLuint i;
   for (i = 0; stages[i] && i < MAX_PIPELINE_STAGES; i++)
      t->pipeline.stages[i] = *stages[i];
   t->pipeline.nr_stages = i;
   memset(&t->pipeline.stages[i], 0, sizeof(t->pipeline.stages[i]));
}

void
_tnl_run_pipeline(GLcontext *c)
{
   TNLcontext *t = TNL_CONTEXT(c);
   GLuint i;
   for (i = 0; i < t->pipeline.nr_stages; i++) {
      struct tnl_pipeline_stage *s = &t->pipeline.stages[i];
      if (s->check)
         s->check(c, s);
      if (!s->active || !s->run)
         continue;
      s->changed_inputs = ~0u;
      if (!s->run(c, s))
         break;
   }
}

/* ------------------------------------------------------------------ */
/* a context, as fxapi.c fxMesaCreateContext leaves one for the driver  */
/* ------------------------------------------------------------------ */
static GrHwConfiguration hw;
static int hw_queried;
static void gl_enable(GLcontext *c, GLenum cap, GLboolean on);

/* the board, once a process (fxapi.c does it at the first context): before
 * any sequence, so a sequence's stream is the same whether it runs alone or
 * after others */
static void
hw_query(void)
{
   if (!hw_queried) {
      if (!FX_grSstQueryHardware(&hw)) {
         printf("HARNESS ERROR: FX_grSstQueryHardware failed\n");
         exit(3);
      }
      hw_queried = 1;
   }
}

static GLcontext *
ctx_new(int colDepth)
{
   GLcontext *c = (GLcontext *) calloc(1, sizeof(GLcontext));
   fxMesaContext f = (fxMesaContext) calloc(1, sizeof(struct tfxMesaContext));
   int i;
   g_colDepth = colDepth;
   hw_query();
   c->DriverCtx = f;
   f->glCtx = c;
   f->board = 0;
   f->type = hw.SSTs[0].type;
   f->HaveTexFmt = hw.SSTs[0].HaveTexFmt;
   f->HaveCmbExt = hw.SSTs[0].HaveCmbExt;
   f->HavePixExt = hw.SSTs[0].HavePixExt;
   f->HaveMirExt = hw.SSTs[0].HaveMirExt;
   f->HaveTexUma = hw.SSTs[0].HaveTexUma;
   f->Glide = hw.Glide;
   f->haveTwoTMUs = GL_TRUE;
   f->haveHwAlpha = colDepth == 32;
   f->haveHwStencil = colDepth == 32;
   f->haveZBuffer = GL_TRUE;
   f->haveDoubleBuffer = GL_TRUE;
   f->colDepth = colDepth;
   f->width = f->screen_width = 640;
   f->height = f->screen_height = 480;
   f->swapInterval = 1;
   f->maxPendingSwapBuffers = 2;
   f->s2cullOverride = -1;
   f->zbiasExact = colDepth == 32;
   c->Visual.rgbMode = GL_TRUE;
   c->Visual.doubleBufferMode = GL_TRUE;
   c->Visual.redBits = c->Visual.blueBits = colDepth == 32 ? 8 : 5;
   c->Visual.greenBits = colDepth == 32 ? 8 : 6;
   c->Visual.alphaBits = colDepth == 32 ? 8 : 0;
   c->Visual.depthBits = colDepth == 32 ? 24 : 16;
   c->Visual.stencilBits = colDepth == 32 ? 8 : 0;
   c->DepthMax = colDepth == 32 ? 0xffffff : 0xffff;
   c->DepthMaxF = (GLfloat) c->DepthMax;
   c->RenderMode = GL_RENDER;
   c->Depth.Test = GL_TRUE;
   c->Depth.Func = GL_LESS;
   c->Depth.Mask = GL_TRUE;
   c->Depth.Clear = 1.0;
   c->Color.ColorMask[0] = c->Color.ColorMask[1] = c->Color.ColorMask[2] = c->Color.ColorMask[3] = 1;
   c->Color.BlendSrcRGB = c->Color.BlendSrcA = GL_ONE;
   c->Color.BlendDstRGB = c->Color.BlendDstA = GL_ZERO;
   c->Color.BlendEquationRGB = c->Color.BlendEquationA = GL_FUNC_ADD;
   c->Color.AlphaFunc = GL_ALWAYS;
   c->Color.DrawBuffer = GL_BACK;
   c->Color._DrawDestMask = DD_BACK_LEFT_BIT;
   c->Color.DitherFlag = GL_TRUE;
   for (i = 0; i < 2; i++) {
      c->Stencil.Function[i] = GL_ALWAYS;
      c->Stencil.FailFunc[i] = c->Stencil.ZFailFunc[i] = c->Stencil.ZPassFunc[i] = GL_KEEP;
      c->Stencil.ValueMask[i] = c->Stencil.WriteMask[i] = 0xff;
   }
   c->Polygon.CullFaceMode = GL_BACK;
   c->Polygon.FrontFace = GL_CCW;
   c->Polygon.FrontMode = c->Polygon.BackMode = GL_FILL;
   c->Light.ShadeModel = GL_SMOOTH;
   for (i = 0; i < MAX_TEXTURE_UNITS; i++)
      c->Texture.Unit[i].EnvMode = GL_MODULATE;
   c->Fog.Mode = GL_EXP;
   c->Fog.Density = 1.0F;
   c->Fog.End = 1.0F;
   c->Line.Width = 1.0F;
   c->Point.Size = 1.0F;
   c->Viewport.Width = 640;
   c->Viewport.Height = 480;
   c->Viewport.Far = 1.0F;
   /* the window map _mesa_set_viewport makes (y up, depth into DepthMax) */
   c->Viewport._WindowMap.m = (GLfloat *) calloc(16, sizeof(GLfloat));
   c->Viewport._WindowMap.m[0] = 320.0F;
   c->Viewport._WindowMap.m[12] = 320.0F;
   c->Viewport._WindowMap.m[5] = 240.0F;
   c->Viewport._WindowMap.m[13] = 240.0F;
   c->Viewport._WindowMap.m[10] = c->DepthMaxF * 0.5F;
   c->Viewport._WindowMap.m[14] = c->DepthMaxF * 0.5F;
   c->Viewport._WindowMap.m[15] = 1.0F;
   if (!fxDDInitFxMesaContext(f)) {
      printf("HARNESS ERROR: fxDDInitFxMesaContext failed\n");
      exit(3);
   }
   gl_enable(c, GL_DEPTH_TEST, GL_TRUE);
   c->Driver.DepthFunc(c, GL_LEQUAL);
   /* deterministic bytes in the fields this setup never writes (the texture
    * coordinates the layout still sends with texturing off) */
   memset(f->verts, 0, VBSIZE * sizeof(GrVertex));
   return c;
}

static void
make_current(GLcontext *c)
{
   fxMesaMakeCurrent(c ? FX_CONTEXT(c) : NULL);
}

static void
ctx_destroy(GLcontext *c)
{
   fxMesaContext f = FX_CONTEXT(c);
   fxDDDestroyFxMesaContext(f);
   if (cur_ctx == c)
      make_current(NULL);
   free(c->Viewport._WindowMap.m);
   free(f);
   free(c);
}

/* glEnable / glBlendFunc / glCullFace as Mesa makes them: the GL state, then
 * the driver's hook (fxDDEnable, fxDDBlendFuncSeparate, ... - the hooks keep
 * fxMesa->unitsState and raise the FX_NEW_* bits; GL_DITHER calls Glide) */
static void
gl_enable(GLcontext *c, GLenum cap, GLboolean on)
{
   switch (cap) {
   case GL_DEPTH_TEST: c->Depth.Test = on; break;
   case GL_BLEND: c->Color.BlendEnabled = on; break;
   case GL_CULL_FACE: c->Polygon.CullFlag = on; break;
   case GL_STENCIL_TEST: c->Stencil.Enabled = on; break;
   case GL_ALPHA_TEST: c->Color.AlphaEnabled = on; break;
   case GL_DITHER: c->Color.DitherFlag = on; break;
   default: break;
   }
   c->Driver.Enable(c, cap, on);
}

static void
gl_blend(GLcontext *c, GLenum sf, GLenum df)
{
   c->Color.BlendSrcRGB = c->Color.BlendSrcA = sf;
   c->Color.BlendDstRGB = c->Color.BlendDstA = df;
   c->Driver.BlendFuncSeparate(c, sf, df, sf, df);
}

static void
gl_cull(GLcontext *c, GLenum face)
{
   c->Polygon.CullFaceMode = face;
   c->Driver.CullFace(c, face);
   gl_enable(c, GL_CULL_FACE, GL_TRUE);
}

/* a state change as Mesa's _mesa_update_state and the driver's hooks make
 * it (fxDDEnable, fxDDBlendFunc, ... raise the FX_NEW_* bits) */
static void
state_changed(GLcontext *c)
{
   FX_CONTEXT(c)->new_state |= FX_NEW_TEXTURING | FX_NEW_BLEND | FX_NEW_ALPHA | FX_NEW_DEPTH
      | FX_NEW_FOG | FX_NEW_SCISSOR | FX_NEW_COLOR_MASK | FX_NEW_CULL
      | (FX_CONTEXT(c)->haveHwStencil ? FX_NEW_STENCIL : 0);
   c->Driver.UpdateState(c, _NEW_ALL);
}

/* ------------------------------------------------------------------ */
/* the vertex data and one draw                                          */
/* ------------------------------------------------------------------ */
static GLuint eltbuf[VBSIZE * 2];
static struct tnl_prim primbuf[16];
struct dprim { GLenum mode; GLuint start, count; };

/* vertex i of a grid, colour by `seed`; `out` > 0: x pushed past w (the
 * right clip plane) */
static void
vtx_set(int i, int seed, float out)
{
   const int gx = i % 30, gy = (i / 30) % 30;
   objv[i][0] = -0.9F + 0.06F * (float) gx + 0.0003F * (float) seed + out;
   objv[i][1] = -0.9F + 0.06F * (float) gy + 0.0002F * (float) (i / 900);
   objv[i][2] = -0.5F + 0.001F * (float) ((i * 7 + seed) % 1000);
   objv[i][3] = 1.0F;
   colv[i][0] = (float) ((i * 13 + seed * 5) % 256) / 255.0F;
   colv[i][1] = (float) ((i * 29 + seed * 3) % 256) / 255.0F;
   colv[i][2] = (float) ((i * 61 + seed) % 256) / 255.0F;
   colv[i][3] = (float) ((i * 7 + seed * 11) % 256) / 255.0F;
}

static void
verts_set(int n, int seed)
{
   int i;
   for (i = 0; i < n; i++)
      vtx_set(i, seed, 0.0F);
}

/* triangle k's elements: (3k, 3k+1, 3k+2) over vertices `base`.. (each its own) */
static void
elts_tris(GLuint *e, int ntris, int base)
{
   int k;
   for (k = 0; k < 3 * ntris; k++)
      e[k] = (GLuint) (base + k);
}

static void
vb_draw(GLcontext *c, int nverts, const GLuint *elts, const struct dprim *p, int np)
{
   TNLcontext *t = TNL_CONTEXT(c);
   struct vertex_buffer *VB = &t->vb;
   int i;
   VB->Count = (GLuint) nverts;
   VB->ObjPtr = &objvec;
   VB->ColorPtr[0] = &colvec;
   VB->ColorPtr[1] = &colvec;
   VB->Elts = (GLuint *) elts;
   for (i = 0; i < np; i++) {
      primbuf[i].mode = p[i].mode | PRIM_BEGIN | PRIM_END;
      primbuf[i].start = p[i].start;
      primbuf[i].count = p[i].count;
   }
   VB->Primitive = primbuf;
   VB->PrimitiveCount = (GLuint) np;
   t->Driver.RunPipeline(c);
#ifdef FXDEFER_H
   {
      /* a run's permission to hold ends with the run: a TRI made outside
       * the pipeline must never be held against vertices the next run
       * rewrites before the line makes it */
      extern int fxdf_draw_ok;
      if (fxdf_draw_ok) {
         if (!viol_n)
            snprintf(viol_what, sizeof(viol_what), "fxdf_draw_ok still %d after fxRunPipeline",
                     fxdf_draw_ok);
         viol_n++;
         ev_printf("VIOLATION draw_ok=%d after the pipeline", fxdf_draw_ok);
      }
   }
#endif
}

/* one indexed GL_TRIANGLES draw of `ntris` triangles, vertices seeded `seed` */
static void
draw_tris(GLcontext *c, int ntris, int seed)
{
   struct dprim p = { GL_TRIANGLES, 0, (GLuint) (3 * ntris) };
   verts_set(3 * ntris, seed);
   elts_tris(eltbuf, ntris, 0);
   vb_draw(c, 3 * ntris, eltbuf, &p, 1);
}

/* the same, the last `nclip` triangles with one vertex past the right plane */
static void
draw_tris_clipped(GLcontext *c, int ntris, int seed, int nclip)
{
   struct dprim p = { GL_TRIANGLES, 0, (GLuint) (3 * ntris) };
   int k;
   verts_set(3 * ntris, seed);
   for (k = ntris - nclip; k < ntris; k++)
      vtx_set(3 * k + 1, seed, 1.2F);
   elts_tris(eltbuf, ntris, 0);
   vb_draw(c, 3 * ntris, eltbuf, &p, 1);
}

/* ------------------------------------------------------------------ */
/* a sequence's summary                                                  */
/* ------------------------------------------------------------------ */
static const char *outdir = ".";
static const char *seq_name;
#ifdef FXDEFER_H
static unsigned long s_hold, s_drain, s_split, s_elig, s_copy, s_site[FXDF_NKINDS];
static unsigned long
sum_site(int k)
{
   return fxdf_site[k] + fxdf_site_t[k];
}
#endif

static void
seq_begin(const char *name)
{
   char path[1024];
   seq_name = name;
   snprintf(path, sizeof(path), "%s/%s.ev", outdir, name);
   evf = fopen(path, "w");
   if (!evf) {
      printf("HARNESS ERROR: cannot write %s\n", path);
      exit(3);
   }
   ev_h = 2166136261u;
   ev_n = ev_tris = ev_lines = ev_points = ev_drawcalls = ev_strips = viol_n = 0;
   viol_what[0] = 0;
#ifdef FXDEFER_H
   {
      int k;
      s_hold = fxdf_nhold + fxdf_nhold_t;
      s_drain = fxdf_ndrain + fxdf_ndrain_t;
      s_split = fxdf_nsplit + fxdf_nsplit_t;
      s_elig = fxdf_nelig + fxdf_nelig_t;
      s_copy = fxdf_ncopy + fxdf_ncopy_t;
      for (k = 0; k < FXDF_NKINDS; k++)
         s_site[k] = sum_site(k);
   }
#endif
}

static void
seq_end(void)
{
   char extra[512] = "";
#ifdef FXDEFER_H
   {
      static const char *const kn[FXDF_NKINDS] = { "pipe", "state", "draw", "clear", "swap",
                                                   "lfb", "texdl", "flush", "ctx", "query",
                                                   "full" };
      int k, n;
      n = snprintf(extra, sizeof(extra), " defer=1 budget=%d held_at_end=%d holds=%lu drains=%lu "
                   "splits=%lu elig=%lu copies=%lu", fxdf_budget, fxdf_n,
                   fxdf_nhold + fxdf_nhold_t - s_hold, fxdf_ndrain + fxdf_ndrain_t - s_drain,
                   fxdf_nsplit + fxdf_nsplit_t - s_split, fxdf_nelig + fxdf_nelig_t - s_elig,
                   fxdf_ncopy + fxdf_ncopy_t - s_copy);
      for (k = 0; k < FXDF_NKINDS && n < (int) sizeof(extra) - 32; k++)
         n += snprintf(extra + n, sizeof(extra) - n, " f_%s=%lu", kn[k], sum_site(k) - s_site[k]);
   }
#else
   snprintf(extra, sizeof(extra), " defer=0");
#endif
   fclose(evf);
   evf = NULL;
   {
      char *q;
      for (q = viol_what; *q; q++)
         if (*q == ' ')
            *q = '_';
   }
   printf("SEQ %s events=%lu tris=%lu lines=%lu points=%lu drawcalls=%lu strips=%lu hash=%08x "
          "viol=%lu%s%s%s\n",
          seq_name, ev_n, ev_tris, ev_lines, ev_points, ev_drawcalls, ev_strips, ev_h, viol_n, extra,
          viol_n ? " first=" : "", viol_n ? viol_what : "");
}

/* ------------------------------------------------------------------ */
/* the sequences                                                         */
/* ------------------------------------------------------------------ */

/* glLockArraysEXT and several passes over the same vertices: pass 2 has new
 * colours (its emit rewrites the store) and no state change between - the
 * first pass's held tail must be made at fxRunPipeline's entry */
static void
seq_cva2(void)
{
   GLcontext *c = ctx_new(16);
   struct dprim p = { GL_TRIANGLES, 0, 90 };
   int pass;
   make_current(c);
   verts_set(90, 1);
   elts_tris(eltbuf, 30, 0);
   for (pass = 0; pass < 3; pass++) {
      int i;
      for (i = 0; i < 90; i++)
         vtx_set(i, 1 + 7 * pass, 0.0F);
      vb_draw(c, 90, eltbuf, &p, 1);
   }
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* the same with a blend change between the passes (the state calls flush) */
static void
seq_cva2state(void)
{
   GLcontext *c = ctx_new(16);
   struct dprim p = { GL_TRIANGLES, 0, 90 };
   int pass;
   make_current(c);
   elts_tris(eltbuf, 30, 0);
   for (pass = 0; pass < 3; pass++) {
      verts_set(90, 3 + pass);
      gl_enable(c, GL_BLEND, pass > 0);
      gl_blend(c, pass > 0 ? GL_SRC_ALPHA : GL_ONE, pass > 0 ? GL_ONE_MINUS_SRC_ALPHA : GL_ZERO);
      state_changed(c);
      vb_draw(c, 90, eltbuf, &p, 1);
   }
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* no lock: separate vertex buffers back to back, each its own positions */
static void
seq_unlocked(void)
{
   GLcontext *c = ctx_new(16);
   int d;
   make_current(c);
   for (d = 0; d < 4; d++)
      draw_tris(c, 25 + 3 * d, 20 + d);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* the eligibility edge: 1,880 B at 28 B a vertex is 22.4 triangles without
 * culling (22 not eligible, 23 eligible) and 29.4 with Glide culling at the
 * 0.762 survival (29 not, 30 eligible); each followed by one more draw */
static void
seq_edge(int ntris, int cull)
{
   GLcontext *c = ctx_new(16);
   make_current(c);
   if (cull) {
      gl_cull(c, GL_BACK);
      state_changed(c);
   }
   draw_tris(c, ntris, 40 + ntris);
   draw_tris(c, ntris, 41 + ntris);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}
static void seq_under22(void) { seq_edge(22, 0); }
static void seq_over23(void) { seq_edge(23, 0); }
static void seq_under29c(void) { seq_edge(29, 1); }
static void seq_over30c(void) { seq_edge(30, 1); }

/* one / two clipped polygons in the held tail: the second clip starts its
 * new vertices where the first one's are (VB->Count) */
static void
seq_clip(int nclip)
{
   GLcontext *c = ctx_new(16);
   make_current(c);
   draw_tris_clipped(c, 30, 60 + nclip, nclip);
   draw_tris(c, 24, 61);
   draw_tris_clipped(c, 28, 62 + nclip, nclip);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}
static void seq_clip1(void) { seq_clip(1); }
static void seq_clip2(void) { seq_clip(2); }

/* two GL_TRIANGLES primitives in one vertex buffer: the batched function
 * refills its static pointer array for the second while the first's tail is
 * held */
static void
seq_twoprims(void)
{
   GLcontext *c = ctx_new(16);
   struct dprim p[2] = { { GL_TRIANGLES, 0, 90 }, { GL_TRIANGLES, 90, 90 } };
   int k;
   make_current(c);
   verts_set(180, 70);
   elts_tris(eltbuf, 60, 0);
   /* the second primitive draws other vertices in another order */
   for (k = 0; k < 90; k++)
      eltbuf[90 + k] = (GLuint) (179 - k);
   vb_draw(c, 180, eltbuf, p, 2);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* a deferring draw, then each other kind of Glide call */
static GLcontext *
deferring_draw(int seed)
{
   GLcontext *c = ctx_new(16);
   make_current(c);
   draw_tris(c, 30, seed);
   return c;
}

static struct gl_texture_object tobj;
static struct gl_texture_image timg;
static tfxTexInfo tinfo;
static tfxMipMapLevel tmml;
static MemRange tmr;
static GLushort texels[64 * 64];
static struct gl_texture_format tfmt565;

static void
tex_setup(void)
{
   int i;
   memset(&tobj, 0, sizeof(tobj));
   memset(&timg, 0, sizeof(timg));
   memset(&tinfo, 0, sizeof(tinfo));
   memset(&tmml, 0, sizeof(tmml));
   memset(&tmr, 0, sizeof(tmr));
   for (i = 0; i < 64 * 64; i++)
      texels[i] = (GLushort) (i * 37);
   tobj.DriverData = &tinfo;
   tobj.Image[0][0] = &timg;
   timg.DriverData = &tmml;
   timg.Data = texels;
   timg.Width = timg.Height = 64;
   memset(&tfmt565, 0, sizeof(tfmt565));
   tfmt565.BaseFormat = GL_RGB;
   tfmt565.RedBits = 5;
   tfmt565.GreenBits = 6;
   tfmt565.BlueBits = 5;
   tfmt565.TexelBytes = 2;
   timg.TexFormat = &tfmt565;
   tmml.width = tmml.height = 64;
   tmml.glideFormat = GR_TEXFMT_RGB_565;
   tinfo.isInTM = GL_TRUE;
   tinfo.validated = GL_TRUE;
   tinfo.whichTMU = FX_TMU0;
   tinfo.tm[0] = &tmr;
   tmr.startAddr = 0x10000;
   tinfo.minLevel = tinfo.maxLevel = 0;
   tinfo.info.largeLodLog2 = tinfo.info.smallLodLog2 = GR_LOD_LOG2_64;
   tinfo.info.aspectRatioLog2 = GR_ASPECT_LOG2_1x1;
   tinfo.info.format = GR_TEXFMT_RGB_565;
}

static void
seq_after_texdl(void)
{
   GLcontext *c = deferring_draw(80);
   tex_setup();
   fxTMReloadMipMapLevel(FX_CONTEXT(c), &tobj, 0);
   draw_tris(c, 30, 81);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

static void
seq_after_subrect(void)
{
   GLcontext *c = ctx_new(16);
   make_current(c);
   tex_setup();
   /* the first call looks the row extension up (grGetString, grGetProcAddress:
    * both flush); the one after the deferring draw reaches only the gate */
   if (!fxTMReloadSubRect(FX_CONTEXT(c), &tobj, 0, 0, 0, 4, 4))
      ev_put("subrect-refused");
   draw_tris(c, 30, 82);
   if (!fxTMReloadSubRect(FX_CONTEXT(c), &tobj, 0, 4, 4, 8, 8))
      ev_put("subrect-refused");
   draw_tris(c, 30, 83);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

static void
seq_after_clear(void)
{
   GLcontext *c = deferring_draw(84);
   c->Driver.Clear(c, DD_BACK_LEFT_BIT | DD_DEPTH_BIT, GL_TRUE, 0, 0, 640, 480);
   draw_tris(c, 30, 85);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

static void
seq_after_swap(void)
{
   GLcontext *c = deferring_draw(86);
   fxMesaSwapBuffers();
   draw_tris(c, 30, 87);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* the span reader swrast calls (glReadPixels of a depth/stencil mix, glCopyPixels) */
static void
seq_after_lfb(void)
{
   GLcontext *c = deferring_draw(88);
   GLubyte rgba[64][4];
   swdd.ReadRGBASpan(c, 64, 0, 10, rgba);
   draw_tris(c, 30, 89);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

static void
seq_after_readpixels(void)
{
   GLcontext *c = deferring_draw(90);
   static GLubyte dst[32 * 32 * 4];
   struct gl_pixelstore_attrib pack;
   memset(&pack, 0, sizeof(pack));
   pack.Alignment = 1;
   c->Driver.ReadPixels(c, 0, 0, 32, 32, GL_RGB, GL_UNSIGNED_BYTE, &pack, dst);
   draw_tris(c, 30, 91);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

static void
seq_after_finish(void)
{
   GLcontext *c = deferring_draw(92);
   c->Driver.Finish(c);
   draw_tris(c, 30, 93);
   if (c->Driver.Flush)       /* fxDDFlush since 736d51c; NULL before (seq_after_glflush) */
      c->Driver.Flush(c);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* glFlush: _mesa_Flush (main/context.c) calls Driver.Flush when it is not
 * NULL and nothing else - so nothing reaches Glide, and the held calls must
 * be made by the driver's own Flush. 413c1b2 had Driver.Flush = NULL: the
 * last calls stayed held (a front-buffer application never saw them) */
static void
seq_after_glflush(void)
{
   GLcontext *c = deferring_draw(128);
   if (c->Driver.Flush)
      c->Driver.Flush(c);
   held_after("glFlush");
   draw_tris(c, 30, 129);
   if (c->Driver.Flush)
      c->Driver.Flush(c);
   held_after("glFlush");
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* a make-current to no context makes no Glide call (fxMesaMakeCurrent(NULL)
 * goes straight to _mesa_make_current): only its explicit fxdf_flush_ctx()
 * makes what is held - the gated grSstSelect / grGlideGetState of a switch
 * between two contexts would have flushed anyway, so seq_makecurrent cannot
 * show that flush is needed; this one can */
static void
seq_makecurrent_null(void)
{
   GLcontext *c = deferring_draw(130);
   make_current(NULL);
   held_after("make-current(NULL)");
   make_current(c);
   draw_tris(c, 30, 131);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* RETROGL_DEFER at its 16384 clamp, one eligible draw of 400 triangles
 * (33,600 B at 28 B a vertex). In a clipped buffer each clipped triangle is
 * its own call, and so is an unclipped one between two clipped ones.
 *   A: triangles 0-199 alternate: even ones have one vertex past the right
 *      plane (x + 2.0, past it at every grid column: a 4-vertex fan, 112 B,
 *      two clip-made vertices copied aside), odd ones are inside (a list
 *      call of one triangle, 84 B, no copy). 196 B per two copies: the line
 *      drains its oldest calls at ~168 copies, before the 256-vertex copy
 *      store is full, so when it fills fxdf_compact moves live copies down
 *      and must re-point the held pointers at them.
 *   B: triangles 200-399 have two vertices past it (a triangle each, 84 B,
 *      two copies): 195 calls to the budget, 390 copies - the store
 *      overflows even after compaction (the FULL flush; the call is then
 *      held in the emptied line). */
static void
seq_fullstore(void)
{
   GLcontext *c = ctx_new(16);
   struct dprim p = { GL_TRIANGLES, 0, 1200 };
   int k;
   make_current(c);
   verts_set(1200, 132);
   for (k = 0; k < 400; k++) {
      if (k < 200 && (k & 1))
         continue;
      vtx_set(3 * k + 1, 132, 2.0F);
      if (k >= 200)
         vtx_set(3 * k + 2, 132, 2.0F);
   }
   elts_tris(eltbuf, 400, 0);
   vb_draw(c, 1200, eltbuf, &p, 1);
   draw_tris(c, 30, 133);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* a GL hook that calls Glide itself (fxDDEnable GL_DITHER -> grDitherMode) */
static void
seq_after_dither(void)
{
   GLcontext *c = deferring_draw(126);
   gl_enable(c, GL_DITHER, GL_FALSE);
   draw_tris(c, 30, 127);
   gl_enable(c, GL_DITHER, GL_TRUE);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* the held calls belong to the context current when they were made */
static void
seq_makecurrent(void)
{
   GLcontext *a = ctx_new(16), *b = ctx_new(16);
   make_current(a);
   draw_tris(a, 30, 94);
   make_current(b);
   draw_tris(b, 30, 95);
   make_current(a);
   draw_tris(a, 30, 96);
   fxMesaSwapBuffers();
   ctx_destroy(a);
   ctx_destroy(b);
}

static void
seq_destroy(void)
{
   GLcontext *c = deferring_draw(97);
   ctx_destroy(c);
   c = deferring_draw(98);
   ctx_destroy(c);
}

/* flat shading: render_index != 0, the template rewrites the vertex colours
 * around each triangle and puts them back - nothing may be held */
static void
seq_flat(void)
{
   GLcontext *c = ctx_new(16);
   make_current(c);
   c->Light.ShadeModel = GL_FLAT;
   c->Driver.ShadeModel(c, GL_FLAT);
   c->_TriangleCaps |= DD_FLATSHADE;
   state_changed(c);
   draw_tris(c, 30, 100);
   draw_tris(c, 30, 101);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* a primitive longer than FX_ELT_CHUNK (768 elements): two chunks */
static void
seq_bigprim(void)
{
   GLcontext *c = ctx_new(16);
   make_current(c);
   draw_tris(c, 300, 102);
   draw_tris(c, 30, 103);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* triangles, then lines, in one vertex buffer */
static void
seq_trislines(void)
{
   GLcontext *c = ctx_new(16);
   struct dprim p[2] = { { GL_TRIANGLES, 0, 90 }, { GL_LINES, 90, 20 } };
   int k;
   make_current(c);
   verts_set(110, 104);
   elts_tris(eltbuf, 30, 0);
   for (k = 0; k < 20; k++)
      eltbuf[90 + k] = (GLuint) (90 + k);
   vb_draw(c, 110, eltbuf, p, 2);
   draw_tris(c, 30, 105);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* glDrawArrays (no elements): the verts table, never held */
static void
seq_verts(void)
{
   GLcontext *c = ctx_new(16);
   struct dprim p = { GL_TRIANGLES, 0, 90 };
   make_current(c);
   draw_tris(c, 30, 106);
   verts_set(90, 107);
   vb_draw(c, 90, NULL, &p, 1);
   draw_tris(c, 30, 108);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* a 32-bit context: the extension entry points (grColorMaskExt, the COMBINE
 * extension's combines, the stencil) reach Glide through fxMesa->Glide */
static void
seq_ctx32(void)
{
   GLcontext *c = ctx_new(32);
   make_current(c);
   draw_tris(c, 30, 109);
   gl_enable(c, GL_STENCIL_TEST, GL_TRUE);
   gl_enable(c, GL_BLEND, GL_TRUE);
   gl_blend(c, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
   state_changed(c);
   draw_tris(c, 30, 110);
   c->Driver.Clear(c, DD_BACK_LEFT_BIT | DD_DEPTH_BIT | DD_STENCIL_BIT, GL_TRUE, 0, 0, 640, 480);
   draw_tris(c, 30, 111);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* 200 frames of two draws: FX_PROFILE's PROF/DEFER/B0 lines at 100 and 200 */
static void
seq_frames(void)
{
   GLcontext *c = ctx_new(16);
   int f;
   make_current(c);
   for (f = 0; f < 200; f++) {
      draw_tris(c, 30, f & 7);
      draw_tris_clipped(c, 30, 8 + (f & 3), 1);
      fxMesaSwapBuffers();
   }
   ctx_destroy(c);
}

/* an nx x ny quad grid, two triangles a quad sharing their vertices, in the
 * order a strip builder can join (RETROGL_STRIPS); `flip` reverses the winding
 * of every odd row (back faces, for the software cull RETROGL_CULL) */
static int
grid_build(int nx, int ny, int seed, int flip)
{
   int x, y, k = 0;
   for (y = 0; y <= ny; y++)
      for (x = 0; x <= nx; x++) {
         const int i = y * (nx + 1) + x;
         vtx_set(i, seed, 0.0F);
         objv[i][0] = -0.9F + 1.8F * (float) x / (float) nx + 0.0001F * (float) seed;
         objv[i][1] = -0.9F + 1.8F * (float) y / (float) ny;
      }
   for (y = 0; y < ny; y++)
      for (x = 0; x < nx; x++) {
         const GLuint a = (GLuint) (y * (nx + 1) + x), b = a + 1;
         const GLuint c = a + (GLuint) (nx + 1), d = c + 1;
         if (flip && (y & 1)) {
            eltbuf[k++] = a; eltbuf[k++] = c; eltbuf[k++] = b;
            eltbuf[k++] = b; eltbuf[k++] = c; eltbuf[k++] = d;
         } else {
            eltbuf[k++] = a; eltbuf[k++] = b; eltbuf[k++] = c;
            eltbuf[k++] = b; eltbuf[k++] = d; eltbuf[k++] = c;
         }
      }
   return k;
}

static void
grid_draw(GLcontext *c, int seed, int flip)
{
   const int n = grid_build(12, 8, seed, flip);
   struct dprim p = { GL_TRIANGLES, 0, (GLuint) n };
   vb_draw(c, 13 * 9, eltbuf, &p, 1);
}

static void
seq_grid(void)
{
   GLcontext *c = ctx_new(16);
   make_current(c);
   grid_draw(c, 120, 0);
   grid_draw(c, 121, 0);
   draw_tris(c, 30, 122);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

static void
seq_gridcull(void)
{
   GLcontext *c = ctx_new(16);
   make_current(c);
   gl_cull(c, GL_BACK);
   state_changed(c);
   grid_draw(c, 123, 1);
   grid_draw(c, 124, 1);
   draw_tris(c, 30, 125);
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

static const struct { const char *name; void (*fn)(void); } seqs[] = {
   { "cva2", seq_cva2 },
   { "cva2state", seq_cva2state },
   { "unlocked", seq_unlocked },
   { "under22", seq_under22 },
   { "over23", seq_over23 },
   { "under29c", seq_under29c },
   { "over30c", seq_over30c },
   { "clip1", seq_clip1 },
   { "clip2", seq_clip2 },
   { "twoprims", seq_twoprims },
   { "after_texdl", seq_after_texdl },
   { "after_subrect", seq_after_subrect },
   { "after_clear", seq_after_clear },
   { "after_swap", seq_after_swap },
   { "after_lfb", seq_after_lfb },
   { "after_readpixels", seq_after_readpixels },
   { "after_finish", seq_after_finish },
   { "after_dither", seq_after_dither },
   { "makecurrent", seq_makecurrent },
   { "destroy", seq_destroy },
   { "flat", seq_flat },
   { "bigprim", seq_bigprim },
   { "trislines", seq_trislines },
   { "verts", seq_verts },
   { "ctx32", seq_ctx32 },
   { "frames", seq_frames },
   { "grid", seq_grid },
   { "gridcull", seq_gridcull },
   { "after_glflush", seq_after_glflush },
   { "makecurrent_null", seq_makecurrent_null },
   { "fullstore", seq_fullstore },
};

/* fxdf_read_switches' reading of the environment (the candidate only) */
static int
dump_switches(void)
{
#ifdef FXDEFER_H
   fxdf_read_switches();
   printf("SWITCHES budget=%d wdepth=%d white=%d\n", fxdf_budget, fxdf_wdepth, fxdf_white);
   return 0;
#else
   printf("SWITCHES none\n");
   return 0;
#endif
}

/* how many vertex-stage runs the FX_PROFILE timer saw (B's kcyc_vtx) */
static int
kcyc(void)
{
#ifdef FXDEFER_H
   extern unsigned long long fxb0_vtx_cycles;
   GLcontext *c;
   int i, timed = 0;
   unsigned long long last;
   evf = NULL;
   hw_query();
   c = ctx_new(16);
   make_current(c);
   last = fxb0_vtx_cycles;
   for (i = 0; i < 10; i++) {
      draw_tris(c, 30, i);
      if (fxb0_vtx_cycles != last)
         timed++;
      last = fxb0_vtx_cycles;
   }
   ctx_destroy(c);
   /* a second context in the same process: its stage is timed again */
   c = ctx_new(16);
   make_current(c);
   {
      int timed2 = 0;
      for (i = 0; i < 5; i++) {
         draw_tris(c, 30, i);
         if (fxb0_vtx_cycles != last)
            timed2++;
         last = fxb0_vtx_cycles;
      }
      ctx_destroy(c);
      printf("KCYC runs=10 timed=%d vs_runs=%lu second_context_runs=5 timed=%d\n", timed,
             vs_runs, timed2);
   }
   return 0;
#else
   printf("KCYC none\n");
   return 0;
#endif
}

int
main(int argc, char **argv)
{
   int i, k, any = 0;
   setvbuf(stdout, NULL, _IOLBF, 0);
   for (i = 0; i < 256; i++)
      _mesa_ubyte_to_float_color_tab[i] = (float) i / 255.0F;
   vec_init(&objvec, objv);
   vec_init(&colvec, colv);
   vec_init(&clipvec, clipv);
   vec_init(&ndcvec, ndcv);
   if (argc >= 2 && !strcmp(argv[1], "--switches"))
      return dump_switches();
   if (argc >= 2 && !strcmp(argv[1], "--kcyc"))
      return kcyc();
   if (argc < 2) {
      printf("usage: %s <outdir> [sequence...]\n", argv[0]);
      return 2;
   }
   outdir = argv[1];
   evf = NULL;
   hw_query();
   for (k = 0; k < (int) (sizeof(seqs) / sizeof(seqs[0])); k++) {
      int want = argc == 2;
      for (i = 2; i < argc; i++)
         if (!strcmp(argv[i], seqs[k].name))
            want = 1;
      if (!want)
         continue;
      seq_begin(seqs[k].name);
      seqs[k].fn();
      seq_end();
      any++;
   }
#ifdef FXDEFER_H
   fxdf_log_totals();
#endif
   printf("DONE sequences=%d\n", any);
   return any ? 0 : 2;
}
