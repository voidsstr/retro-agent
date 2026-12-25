/* icd_c36_real.c - driven by tests/python/test_icd_c36_real.py
 *
 * voodoo-cleanroom ICD 0.1.110-c36 candidate (fork retro3dfx-0110-c36):
 * RETROGL_C36=1 takes a two-unit draw's colour from the constant register
 * when every vertex of the draw carries one RGBA (fxc36.h), so no combine
 * reads the iterated colour and Glide sends no packed colour (PARGB). This
 * harness RUNS the fork's own driver - fxtris.c, fxsetup.c, fxdd.c, fxapi.c,
 * fxtexman.c, fxddspan.c, fxglidew.c, fxvb.c and Mesa's tnl/t_vb_render.c,
 * compiled natively from `git archive` of a commit - over a recording Glide
 * generated from the fork's glide.h and fxg.h (the shape of
 * icd_defer_real.c, whose event stream it keeps), and writes per sequence:
 *
 *   <outdir>/<seq>.ev   every Glide call; a draw flattened into triangles,
 *                       lines and points, each vertex a hash of the bytes
 *                       the vertex layout tells Glide to read;
 *   <outdir>/<seq>.st   one line per draw call: the combine state Glide has
 *                       at that moment (classic and ext colour/alpha
 *                       combines, each TMU's combine, the constant
 *                       registers), whether Glide sends PARGB for it (h5
 *                       gglide.c _grUpdateParamIndex: the cc/ac and per-TMU
 *                       tcc/tac requires_it flags as grColorCombine,
 *                       grAlphaCombine, distate.c and gtex.c set them), the
 *                       distinct colours of its vertices (from the PARGB
 *                       bytes in the vertex) and whether any Glide state call
 *                       came since the last draw (a validation).
 *
 * The python side checks that the switch off gives the base's stream; that
 * on and off draw the same vertices; that each draw's combine reads the
 * same values (an iterated read of a draw of one colour = that colour, a
 * constant read = the register); that PARGB is dropped on the draws C36
 * serves and that no validation is added except the ones it counts.
 * C36_CLASSIC=1: GR_EXTENSION without COMBINE (the classic combine path).
 *
 * usage: icd_c36_real <outdir> [sequence...]   every sequence, or the named
 *        icd_c36_real --switch                 RETROGL_C36 as read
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


/* the Glide-state model (below the layout code) */
static void st_call(const char *name);
static void st_rec(const char *line);
static void st_draw_begin(void);
static void st_draw_end(void);
static void st_col(const void *v);

/* a state call's line */
static char rb[600];
static int rbn;
static void
rec_begin(const char *name)
{
   st_call(name);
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
   st_rec(rb);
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
   st_col(a); st_col(b); st_col(c);
   ev_tris++;
}

static void
ev_line(const void *a, const void *b)
{
   ev_printf("L %08x %08x", vhash(a), vhash(b));
   st_col(a); st_col(b);
   ev_lines++;
}

static void
ev_point(const void *a)
{
   ev_printf("P %08x", vhash(a));
   st_col(a);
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
/* the Glide-state model: the combine state each draw is made with, and */
/* whether Glide sends the packed colour (h5 gglide.c                    */
/* _grUpdateParamIndex: cc/ac and each TMU's tcc/tac requires_it)        */
/* ------------------------------------------------------------------ */
#define ST_N 11
static struct {
   unsigned cc[5], ac[5];               /* classic grColorCombine / grAlphaCombine */
   unsigned ccx[10], acx[10];           /* grColorCombineExt / grAlphaCombineExt */
   int cc_ext, ac_ext;                  /* the last colour / alpha combine call was ext */
   unsigned tc[2][6];                   /* classic grTexCombine, per TMU */
   unsigned tcx[2][10], tax[2][10];     /* grTexColorCombineExt / grTexAlphaCombineExt */
   int tex_ext[2];
   unsigned k, kx[2];                   /* grConstantColorValue, grConstantColorValueExt per TMU */
   int cc_rgb, ac_a, tcc_rgb[2], tac_a[2];   /* Glide's requires_it flags */
} gs;
static FILE *stf;
static int st_dirty;                    /* a Glide state call since the last draw */
static unsigned st_cols[8];
static int st_ncol, st_colvar;
static unsigned long st_draws, st_valid, st_pargb_draws, st_pargb_verts, st_verts, st_ncomb, st_nconst;

static void
st_reset(void)
{
   memset(&gs, 0xff, sizeof(gs));   /* "never set": compares unequal to any real call */
   gs.cc_ext = gs.ac_ext = gs.tex_ext[0] = gs.tex_ext[1] = -1;
   gs.cc_rgb = gs.ac_a = gs.tcc_rgb[0] = gs.tcc_rgb[1] = gs.tac_a[0] = gs.tac_a[1] = 0;
   st_dirty = 1;
}

static void
st_call(const char *name)
{
   if (strncmp(name, "grGet", 5) != 0)
      st_dirty = 1;
}

static int
any_is(const unsigned *x, unsigned v)
{
   return x[0] == v || x[2] == v || x[4] == v || x[6] == v;
}

/* the ext colour/alpha flags as distate.c computes them at validation */
static void
st_ext_flags(void)
{
   gs.cc_rgb = any_is(gs.ccx, GR_CMBX_ITRGB);
   gs.ac_a = gs.ccx[0] == GR_CMBX_ITALPHA || gs.ccx[2] == GR_CMBX_ITALPHA
          || gs.ccx[4] == GR_CMBX_ITALPHA || any_is(gs.acx, GR_CMBX_ITALPHA);
}

static void
st_rec(const char *line)
{
   char name[64];
   unsigned long v[16];
   int n = 0, i;
   const char *p = line;
   if (sscanf(p, "%63s", name) != 1)
      return;
   p += strlen(name);
   while (n < 16) {
      char *e;
      while (*p == ' ')
         p++;
      if (!*p)
         break;
      /* a pointer ("p") or a float ("f" and 8 hex digits): not a combine argument */
      if (*p == 'p' || (*p == 'f' && strspn(p + 1, "0123456789abcdef") == 8
                        && (p[9] == ' ' || !p[9]))) {
         while (*p && *p != ' ')
            p++;
         v[n++] = 0;
         continue;
      }
      v[n++] = strtoul(p, &e, 16);
      if (e == p)
         break;
      p = e;
   }
   if (!strcmp(name, "grColorCombine") && n == 5) {
      for (i = 0; i < 5; i++) gs.cc[i] = v[i];
      gs.cc_ext = 0;
      gs.cc_rgb = v[2] == GR_COMBINE_LOCAL_ITERATED || v[3] == GR_COMBINE_OTHER_ITERATED;
      gs.tcc_rgb[0] = gs.tcc_rgb[1] = 0;
      st_ncomb++;
   } else if (!strcmp(name, "grAlphaCombine") && n == 5) {
      for (i = 0; i < 5; i++) gs.ac[i] = v[i];
      gs.ac_ext = 0;
      gs.ac_a = v[2] == GR_COMBINE_LOCAL_ITERATED || v[3] == GR_COMBINE_OTHER_ITERATED;
      gs.tac_a[0] = gs.tac_a[1] = 0;
      st_ncomb++;
   } else if (!strcmp(name, "grTexCombine") && n == 7 && v[0] < 2) {
      for (i = 0; i < 6; i++) gs.tc[v[0]][i] = v[1 + i];
      gs.tex_ext[v[0]] = 0;
      st_ncomb++;
   } else if (!strcmp(name, "grColorCombineExt") && n == 10) {
      for (i = 0; i < 10; i++) gs.ccx[i] = v[i];
      gs.cc_ext = 1;
      st_ext_flags();
      st_ncomb++;
   } else if (!strcmp(name, "grAlphaCombineExt") && n == 10) {
      for (i = 0; i < 10; i++) gs.acx[i] = v[i];
      gs.ac_ext = 1;
      st_ext_flags();
      st_ncomb++;
   } else if (!strcmp(name, "grTexColorCombineExt") && n == 11 && v[0] < 2) {
      for (i = 0; i < 10; i++) gs.tcx[v[0]][i] = v[1 + i];
      gs.tex_ext[v[0]] = 1;
      gs.tcc_rgb[v[0]] = any_is(gs.tcx[v[0]], GR_CMBX_ITRGB);
      st_ncomb++;
   } else if (!strcmp(name, "grTexAlphaCombineExt") && n == 11 && v[0] < 2) {
      for (i = 0; i < 10; i++) gs.tax[v[0]][i] = v[1 + i];
      gs.tex_ext[v[0]] = 1;
      gs.tac_a[v[0]] = any_is(gs.tax[v[0]], GR_CMBX_ITALPHA);
      st_ncomb++;
   } else if (!strcmp(name, "grConstantColorValue") && n == 1) {
      gs.k = v[0];
      st_nconst++;
   } else if (!strcmp(name, "grConstantColorValueExt") && n == 2 && v[0] < 2) {
      gs.kx[v[0]] = v[1];
      st_nconst++;
   }
}

static int
st_pargb(void)
{
   return gs.cc_rgb || gs.tcc_rgb[0] || gs.tcc_rgb[1] || gs.ac_a || gs.tac_a[0] || gs.tac_a[1];
}

static void
st_draw_begin(void)
{
   st_ncol = 0;
   st_colvar = 0;
}

/* a vertex's packed colour (GR_PARAM_PARGB: B, G, R, A in memory) as the
 * ICD's ABGR GrColor_t (R in the low byte) */
static void
st_col(const void *pv)
{
   const unsigned char *v = (const unsigned char *) pv;
   unsigned c = 0, k;
   int i, found = 0;
   for (i = 0; i < nlay; i++)
      if (lay[i].param == GR_PARAM_PARGB && lay[i].on) {
         const unsigned char *q = v + lay[i].offset;
         c = (unsigned) q[2] | ((unsigned) q[1] << 8) | ((unsigned) q[0] << 16)
           | ((unsigned) q[3] << 24);
         found = 1;
      }
   if (!found)
      return;
   st_verts++;
   for (k = 0; k < (unsigned) st_ncol; k++)
      if (st_cols[k] == c)
         return;
   if (st_ncol < 8)
      st_cols[st_ncol++] = c;
   else
      st_colvar = 1;
}

static void
st_hex(char *b, size_t sz, const char *tag, const unsigned *x, int n)
{
   size_t l = strlen(b);
   int i;
   l += (size_t) snprintf(b + l, sz - l, " %s=", tag);
   for (i = 0; i < n && l < sz - 12; i++)
      l += (size_t) snprintf(b + l, sz - l, "%s%x", i ? "," : "", x[i]);
}

static unsigned long st_vstart;

static void
st_draw_end(void)
{
   char b[1400];
   int i, pargb = st_pargb();
   unsigned long nv = st_verts - st_vstart;
   st_vstart = st_verts;
   st_draws++;
   if (st_dirty)
      st_valid++;
   if (pargb) {
      st_pargb_draws++;
      st_pargb_verts += nv;
   }
   if (stf) {
      unsigned e[6];
      e[0] = (unsigned) gs.cc_ext; e[1] = (unsigned) gs.ac_ext;
      e[2] = (unsigned) gs.tex_ext[0]; e[3] = (unsigned) gs.tex_ext[1];
      e[4] = (unsigned) st_dirty; e[5] = 0;
      snprintf(b, sizeof(b), "D pargb=%d", pargb);
      st_hex(b, sizeof(b), "ext", e, 4);
      st_hex(b, sizeof(b), "cc", gs.cc, 5);
      st_hex(b, sizeof(b), "ac", gs.ac, 5);
      st_hex(b, sizeof(b), "ccx", gs.ccx, 10);
      st_hex(b, sizeof(b), "acx", gs.acx, 10);
      st_hex(b, sizeof(b), "tc0", gs.tc[0], 6);
      st_hex(b, sizeof(b), "tc1", gs.tc[1], 6);
      st_hex(b, sizeof(b), "tcx0", gs.tcx[0], 10);
      st_hex(b, sizeof(b), "tax0", gs.tax[0], 10);
      st_hex(b, sizeof(b), "tcx1", gs.tcx[1], 10);
      st_hex(b, sizeof(b), "tax1", gs.tax[1], 10);
      st_hex(b, sizeof(b), "k", &gs.k, 1);
      st_hex(b, sizeof(b), "kx", gs.kx, 2);
      if (st_colvar)
         strcat(b, " col=varying");
      else if (st_ncol == 0)
         strcat(b, " col=none");
      else {
         unsigned cs[8];
         for (i = 0; i < st_ncol; i++)
            cs[i] = st_cols[i];
         st_hex(b, sizeof(b), "col", cs, st_ncol);
      }
      fprintf(stf, "%s nv=%lu valid=%d\n", b, nv, st_dirty);
   }
   st_dirty = 0;
}

/* ------------------------------------------------------------------ */
/* Glide: the draws (flattened), the queries, the LFB, the layout       */
/* ------------------------------------------------------------------ */
FX_ENTRY void FX_CALL
(grDrawTriangle)(const void *a, const void *b, const void *c)
{
   st_draw_begin();
   ev_drawcalls++;
   ev_tri(a, b, c);
   st_draw_end();
}

FX_ENTRY void FX_CALL
(grDrawVertexArray)(FxU32 mode, FxU32 Count, void *pointers)
{
   st_draw_begin();
   ev_drawcalls++;
   if (mode == GR_TRIANGLE_STRIP)
      ev_strips++;
   flatten(mode, Count, v_ptrs, pointers, 0);
   st_draw_end();
}

FX_ENTRY void FX_CALL
(grDrawVertexArrayContiguous)(FxU32 mode, FxU32 Count, void *pointers, FxU32 stride)
{
   st_draw_begin();
   ev_drawcalls++;
   flatten(mode, Count, v_contig, pointers, stride);
   st_draw_end();
}

FX_ENTRY void FX_CALL
(grAADrawTriangle)(const void *a, const void *b, const void *c, FxBool ab, FxBool bc, FxBool ca)
{
   st_draw_begin();
   ev_drawcalls++;
   ev_printf("AT %08x %08x %08x %d %d %d", vhash(a), vhash(b), vhash(c), ab, bc, ca);
   st_col(a); st_col(b); st_col(c);
   ev_tris++;
   st_draw_end();
}

FX_ENTRY void FX_CALL
(grDrawLine)(const void *a, const void *b)
{
   st_draw_begin();
   ev_drawcalls++;
   ev_line(a, b);
   st_draw_end();
}

FX_ENTRY void FX_CALL
(grDrawPoint)(const void *a)
{
   st_draw_begin();
   ev_drawcalls++;
   ev_point(a);
   st_draw_end();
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
      /* C36_CLASSIC=1: no COMBINE - the classic (Voodoo 3) combine path */
      if (getenv("C36_CLASSIC") && !strcmp(getenv("C36_CLASSIC"), "1"))
         return " CHROMARANGE TEXCHROMA TEXMIRROR PALETTE6666 FOGCOORD PIXEXT TEXTUREBUFFER "
                "TEXFMT GETGAMMA GETREGISTRY RETRO3DFX_PARTIALROW ";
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
static GLfloat tcv0[VBSIZE][4], tcv1[VBSIZE][4];
static GLubyte clipm[VBSIZE];
static GLubyte colub[VBSIZE * 4];       /* the client's GL_UNSIGNED_BYTE colour array */
static GLvector4f objvec, colvec, clipvec, ndcvec, tcvec0, tcvec1;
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
   /* t_pipeline.c: a byte colour array the driver did not accept gets its
    * floats (vb_draw already wrote them: the same values) */
   if (t->vb.ColorUB && !t->ColorUBAccept) {
      t->vb.ColorUB = NULL;
      t->vb.ColorUBVec = NULL;
   }
   t->ColorUBAccept = GL_FALSE;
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

/* the colour array: COL_ONE = every vertex `rgba`; COL_VARY = per vertex
 * from `seed`; COL_ALPHA = `rgba`'s RGB, the alpha varying */
enum { COL_ONE, COL_VARY, COL_ALPHA };
static int ub_size = 4;      /* the array's components (3 or 4) */
static int ub_bytes = 1;     /* 0: a float array (VB->ColorUB NULL) */

static void
vtx_set(int i, int seed, float out, int colmode, unsigned rgba)
{
   const int gx = i % 30, gy = (i / 30) % 30;
   GLubyte *u = &colub[4 * i];
   int k;
   objv[i][0] = -0.9F + 0.06F * (float) gx + 0.0003F * (float) seed + out;
   objv[i][1] = -0.9F + 0.06F * (float) gy + 0.0002F * (float) (i / 900);
   objv[i][2] = -0.5F + 0.001F * (float) ((i * 7 + seed) % 1000);
   objv[i][3] = 1.0F;
   tcv0[i][0] = 0.03F * (float) gx; tcv0[i][1] = 0.05F * (float) gy;
   tcv0[i][2] = 0.0F; tcv0[i][3] = 1.0F;
   tcv1[i][0] = 0.01F * (float) gx + 0.5F; tcv1[i][1] = 0.02F * (float) gy;
   tcv1[i][2] = 0.0F; tcv1[i][3] = 1.0F;
   if (colmode == COL_VARY) {
      u[0] = (GLubyte) ((i * 13 + seed * 5) % 256);
      u[1] = (GLubyte) ((i * 29 + seed * 3) % 256);
      u[2] = (GLubyte) ((i * 61 + seed) % 256);
      u[3] = (GLubyte) ((i * 7 + seed * 11) % 256);
   } else {
      u[0] = (GLubyte) (rgba >> 24);
      u[1] = (GLubyte) (rgba >> 16);
      u[2] = (GLubyte) (rgba >> 8);
      u[3] = colmode == COL_ALPHA ? (GLubyte) ((i * 7 + seed) % 256) : (GLubyte) rgba;
   }
   if (ub_size == 3)
      u[3] = 0x5a;   /* not read: a 3-component array's alpha is 1 */
   for (k = 0; k < 4; k++)
      colv[i][k] = (k == 3 && ub_size == 3) ? 1.0F : (float) u[k] / 255.0F;
}

static void
verts_set(int n, int seed, int colmode, unsigned rgba)
{
   int i;
   for (i = 0; i < n; i++)
      vtx_set(i, seed, 0.0F, colmode, rgba);
}

static void
elts_tris(GLuint *e, int ntris, int base)
{
   int k;
   for (k = 0; k < 3 * ntris; k++)
      e[k] = (GLuint) (base + k);
}

/* a draw as _tnl_vb_bind_arrays leaves it: the positions, the texture
 * coordinates, and the colours both as floats and - RETROGL_UBCOLOR, the
 * driver's ColorUBDefer - as the client's bytes (t_array_import.c
 * _tnl_defer_color) */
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
   VB->TexCoordPtr[0] = &tcvec0;
   VB->TexCoordPtr[1] = &tcvec1;
   VB->AttribPtr[_TNL_ATTRIB_TEX0] = &tcvec0;
   VB->AttribPtr[_TNL_ATTRIB_TEX1] = &tcvec1;
   colvec.size = ub_size;
   if (ub_bytes && t->ColorUBDefer) {
      VB->ColorUB = colub;
      VB->ColorUBStride = 4;
      VB->ColorUBSize = (GLuint) ub_size;
      VB->ColorUBVec = &colvec;
   } else {
      VB->ColorUB = NULL;
      VB->ColorUBVec = NULL;
   }
   VB->Elts = (GLuint *) elts;
   for (i = 0; i < np; i++) {
      primbuf[i].mode = p[i].mode | PRIM_BEGIN | PRIM_END;
      primbuf[i].start = p[i].start;
      primbuf[i].count = p[i].count;
   }
   VB->Primitive = primbuf;
   VB->PrimitiveCount = (GLuint) np;
   t->Driver.RunPipeline(c);
}

static void
draw_tris(GLcontext *c, int ntris, int seed, int colmode, unsigned rgba)
{
   struct dprim p = { GL_TRIANGLES, 0, (GLuint) (3 * ntris) };
   verts_set(3 * ntris, seed, colmode, rgba);
   elts_tris(eltbuf, ntris, 0);
   vb_draw(c, 3 * ntris, eltbuf, &p, 1);
}

/* the last `nclip` triangles with one vertex past the right plane */
static void
draw_tris_clipped(GLcontext *c, int ntris, int seed, int nclip, int colmode, unsigned rgba)
{
   struct dprim p = { GL_TRIANGLES, 0, (GLuint) (3 * ntris) };
   int k;
   verts_set(3 * ntris, seed, colmode, rgba);
   for (k = ntris - nclip; k < ntris; k++)
      vtx_set(3 * k + 1, seed, 1.2F, colmode, rgba);
   elts_tris(eltbuf, ntris, 0);
   vb_draw(c, 3 * ntris, eltbuf, &p, 1);
}

/* a strip (the non-indexed path) and lines */
static void
draw_strip(GLcontext *c, int n, int seed, int colmode, unsigned rgba)
{
   struct dprim p = { GL_TRIANGLE_STRIP, 0, (GLuint) n };
   verts_set(n, seed, colmode, rgba);
   vb_draw(c, n, NULL, &p, 1);
}

static void
draw_lines(GLcontext *c, int n, int seed, int colmode, unsigned rgba)
{
   struct dprim p = { GL_LINES, 0, (GLuint) n };
   verts_set(n, seed, colmode, rgba);
   vb_draw(c, n, NULL, &p, 1);
}

/* ------------------------------------------------------------------ */
/* textures: two 64x64 565 objects, A resident on TMU0, B on TMU1         */
/* ------------------------------------------------------------------ */
struct htex {
   struct gl_texture_object obj;
   struct gl_texture_image img;
   tfxTexInfo info;
   tfxMipMapLevel mml;
   MemRange mr;
   GLushort texels[64 * 64];
   struct gl_texture_format fmt;
};
static struct htex texA, texB, texC;

static void
htex_init(struct htex *h, int tmu, unsigned addr, int name)
{
   int i;
   memset(h, 0, sizeof(*h));
   for (i = 0; i < 64 * 64; i++)
      h->texels[i] = (GLushort) (i * 37 + name);
   h->obj.Name = (GLuint) name;
   h->obj.Target = GL_TEXTURE_2D;
   h->obj.DriverData = &h->info;
   h->obj.Image[0][0] = &h->img;
   h->obj.MaxLevel = 0;
   h->obj.MinFilter = GL_LINEAR;
   h->obj.MagFilter = GL_LINEAR;
   h->obj.WrapS = h->obj.WrapT = GL_REPEAT;
   h->img.DriverData = &h->mml;
   h->img.Data = h->texels;
   h->img.Width = h->img.Height = 64;
   h->img.Width2 = h->img.Height2 = 64;
   h->img.Format = GL_RGB;
   h->img.IntFormat = GL_RGB;
   h->fmt.BaseFormat = GL_RGB;
   h->fmt.RedBits = 5;
   h->fmt.GreenBits = 6;
   h->fmt.BlueBits = 5;
   h->fmt.TexelBytes = 2;
   h->img.TexFormat = &h->fmt;
   h->mml.width = h->mml.height = 64;
   h->mml.glideFormat = GR_TEXFMT_RGB_565;
   h->info.tObj = &h->obj;
   h->info.isInTM = GL_TRUE;
   h->info.validated = GL_TRUE;
   h->info.whichTMU = tmu == 0 ? FX_TMU0 : FX_TMU1;
   h->info.tm[tmu] = &h->mr;
   h->mr.startAddr = addr;
   h->mr.endAddr = addr + 8192;
   h->info.minLevel = h->info.maxLevel = 0;
   h->info.baseLevelInternalFormat = GL_RGB;
   h->info.info.largeLodLog2 = h->info.info.smallLodLog2 = GR_LOD_LOG2_64;
   h->info.info.aspectRatioLog2 = GR_ASPECT_LOG2_1x1;
   h->info.info.format = GR_TEXFMT_RGB_565;
   h->info.sScale = h->info.tScale = 256.0F;
   h->info.minFilt = h->info.maxFilt = GR_TEXTUREFILTER_BILINEAR;
   h->info.sClamp = h->info.tClamp = GR_TEXTURECLAMP_WRAP;
   h->info.mmMode = GR_MIPMAP_DISABLE;
}

/* the texture units as Mesa's texture state leaves them: `t0`/`t1` bound
 * (NULL = unit off), each with its environment; a state change follows */
static void
units(GLcontext *c, struct htex *t0, GLenum env0, struct htex *t1, GLenum env1)
{
   struct gl_texture_unit *u0 = &c->Texture.Unit[0], *u1 = &c->Texture.Unit[1];
   u0->_ReallyEnabled = t0 ? TEXTURE_2D_BIT : 0;
   u0->Enabled = t0 ? TEXTURE_2D_BIT : 0;
   u0->_Current = t0 ? &t0->obj : NULL;
   u0->Current2D = t0 ? &t0->obj : NULL;
   u0->EnvMode = env0;
   u1->_ReallyEnabled = t1 ? TEXTURE_2D_BIT : 0;
   u1->Enabled = t1 ? TEXTURE_2D_BIT : 0;
   u1->_Current = t1 ? &t1->obj : NULL;
   u1->Current2D = t1 ? &t1->obj : NULL;
   u1->EnvMode = env1;
   c->Texture._EnabledUnits = (t0 ? 1u : 0u) | (t1 ? 2u : 0u);
   c->Texture._EnabledCoordUnits = c->Texture._EnabledUnits;
   FX_CONTEXT(c)->texBindNumber++;
   state_changed(c);
}

/* ------------------------------------------------------------------ */
/* a sequence's summary                                                  */
/* ------------------------------------------------------------------ */
static const char *outdir = ".";
static const char *seq_name;
static unsigned long s_draws, s_valid, s_pd, s_pv, s_v, s_comb, s_const;
static unsigned long c_draws, c_elig, c_const, c_armed, c_chosen, c_forced, c_reval, c_cdraws;

/* the candidate's counters (HAVE_C36: the python side builds the candidate
 * with it; the base has none) */
static void
c36_snap(unsigned long *d)
{
#ifdef HAVE_C36
   d[0] = fxc36_draws; d[1] = fxc36_eligible_n; d[2] = fxc36_const_n; d[3] = fxc36_armed;
   d[4] = fxc36_chosen; d[5] = fxc36_forced; d[6] = fxc36_revalued; d[7] = fxc36_cdraws;
#else
   memset(d, 0, 8 * sizeof(*d));
#endif
}

static void
seq_begin(const char *name)
{
   char path[1024];
   unsigned long d[8];
   seq_name = name;
   snprintf(path, sizeof(path), "%s/%s.ev", outdir, name);
   evf = fopen(path, "w");
   snprintf(path, sizeof(path), "%s/%s.st", outdir, name);
   stf = fopen(path, "w");
   if (!evf || !stf) {
      printf("HARNESS ERROR: cannot write %s\n", path);
      exit(3);
   }
   ev_h = 2166136261u;
   ev_n = ev_tris = ev_lines = ev_points = ev_drawcalls = ev_strips = viol_n = 0;
   viol_what[0] = 0;
   st_reset();
   s_draws = st_draws; s_valid = st_valid; s_pd = st_pargb_draws; s_pv = st_pargb_verts;
   s_v = st_verts; s_comb = st_ncomb; s_const = st_nconst;
   st_vstart = st_verts;
   c36_snap(d);
   c_draws = d[0]; c_elig = d[1]; c_const = d[2]; c_armed = d[3]; c_chosen = d[4];
   c_forced = d[5]; c_reval = d[6]; c_cdraws = d[7];
   ub_size = 4;
   ub_bytes = 1;
}

static void
seq_end(void)
{
   unsigned long d[8];
   fclose(evf);
   evf = NULL;
   fclose(stf);
   stf = NULL;
   c36_snap(d);
   printf("SEQ %s events=%lu tris=%lu lines=%lu points=%lu drawcalls=%lu hash=%08x "
          "draws=%lu validated=%lu pargb_draws=%lu pargb_verts=%lu verts=%lu combine_calls=%lu "
          "const_calls=%lu c36_runs=%lu c36_elig=%lu c36_onecolour=%lu c36_armed=%lu "
          "c36_chosen=%lu c36_forced=%lu c36_revalued=%lu c36_cdraws=%lu\n",
          seq_name, ev_n, ev_tris, ev_lines, ev_points, ev_drawcalls, ev_h,
          st_draws - s_draws, st_valid - s_valid, st_pargb_draws - s_pd, st_pargb_verts - s_pv,
          st_verts - s_v, st_ncomb - s_comb, st_nconst - s_const,
          d[0] - c_draws, d[1] - c_elig, d[2] - c_const, d[3] - c_armed, d[4] - c_chosen,
          d[5] - c_forced, d[6] - c_reval, d[7] - c_cdraws);
}

/* ------------------------------------------------------------------ */
/* the sequences                                                         */
/* ------------------------------------------------------------------ */
#define WHITE 0xffffffffu
#define GREY  0x80808080u

static GLcontext *
start(int depth)
{
   GLcontext *c = ctx_new(depth);
   make_current(c);
   htex_init(&texA, 0, 0x10000, 1);
   htex_init(&texB, 1, 0x20000, 2);
   htex_init(&texC, 0, 0x30000, 3);
   return c;
}

static void
finish(GLcontext *c)
{
   fxMesaSwapBuffers();
   ctx_destroy(c);
}

/* Quake III's world, frame after frame: a lightmapped surface (two units,
 * rgbGen identity: every colour 0xff), a one-unit surface with varying
 * colours (a model, a sprite), the next lightmapped surface with another
 * texture - every change of surface is a bind, so every draw has a texture
 * setup pending */
static void
seq_q3mix(GLenum env0, GLenum env1, int depth)
{
   GLcontext *c = start(depth);
   int f;
   for (f = 0; f < 6; f++) {
      units(c, &texA, env0, &texB, env1);
      draw_tris(c, 30, 10 + f, COL_ONE, WHITE);
      units(c, &texC, GL_MODULATE, NULL, GL_MODULATE);
      draw_tris(c, 20, 20 + f, COL_VARY, 0);
      units(c, &texC, env0, &texB, env1);
      draw_tris(c, 24, 30 + f, COL_ONE, WHITE);
      units(c, NULL, GL_MODULATE, NULL, GL_MODULATE);
      draw_tris(c, 10, 40 + f, COL_VARY, 0);
   }
   finish(c);
}
static void seq_q3mix_mm(void) { seq_q3mix(GL_MODULATE, GL_MODULATE, 16); }
static void seq_q3mix_rm(void) { seq_q3mix(GL_REPLACE, GL_MODULATE, 16); }
static void seq_q3mix_ma(void) { seq_q3mix(GL_MODULATE, GL_ADD, 16); }
static void seq_q3mix_dm(void) { seq_q3mix(GL_DECAL, GL_MODULATE, 16); }
static void seq_q3mix32(void) { seq_q3mix(GL_MODULATE, GL_MODULATE, 32); }

/* the same surface several times with nothing changed between (a
 * glDrawElements per lightmap batch): one setup, the constant kept */
static void
seq_stay(void)
{
   GLcontext *c = start(16);
   int k;
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   for (k = 0; k < 5; k++)
      draw_tris(c, 25, 50 + k, COL_ONE, WHITE);
   finish(c);
}

/* the constant in force, then a two-unit draw that is NOT one colour with
 * no state change: the one validation C36 adds (the setup redone, iterated) */
static void
seq_mismatch(void)
{
   GLcontext *c = start(16);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 60, COL_ONE, WHITE);
   draw_tris(c, 25, 61, COL_VARY, 0);
   draw_tris(c, 25, 62, COL_VARY, 0);
   draw_tris(c, 25, 63, COL_ONE, WHITE);   /* iterated in force: kept iterated */
   finish(c);
}

/* the constant in force, then a two-unit draw of another one colour: only
 * the register is rewritten */
static void
seq_revalue(void)
{
   GLcontext *c = start(16);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 70, COL_ONE, WHITE);
   draw_tris(c, 25, 71, COL_ONE, GREY);
   draw_tris(c, 25, 72, COL_ONE, 0x204060ffu);
   finish(c);
}

/* the constant in force, a one-unit setup (pending), then a one-unit draw
 * with no state change: iterated is in force, nothing to redo */
static void
seq_afterone(void)
{
   GLcontext *c = start(16);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 75, COL_ONE, WHITE);
   units(c, &texC, GL_MODULATE, NULL, GL_MODULATE);
   draw_tris(c, 25, 76, COL_VARY, 0);
   draw_tris(c, 25, 77, COL_VARY, 0);
   draw_tris(c, 25, 78, COL_ONE, WHITE);
   finish(c);
}

/* GL_COMBINE on unit 0 (MODULATE of the texture and the primary colour):
 * its PRIMARY_COLOR reads and per-unit constants are its own - never served */
static void
seq_combineenv(void)
{
   GLcontext *c = start(16);
   struct gl_tex_env_combine_state *cb = &c->Texture.Unit[0].Combine;
   cb->ModeRGB = cb->ModeA = GL_MODULATE;
   cb->SourceRGB[0] = cb->SourceA[0] = GL_TEXTURE;
   cb->SourceRGB[1] = cb->SourceA[1] = GL_PRIMARY_COLOR;
   cb->SourceRGB[2] = cb->SourceA[2] = GL_CONSTANT;
   cb->OperandRGB[0] = cb->OperandRGB[1] = cb->OperandRGB[2] = GL_SRC_COLOR;
   cb->OperandA[0] = cb->OperandA[1] = cb->OperandA[2] = GL_SRC_ALPHA;
   cb->_NumArgsRGB = cb->_NumArgsA = 2;
   c->Texture.Unit[0]._CurrentCombine = cb;
   units(c, &texA, GL_COMBINE_EXT, &texB, GL_MODULATE);
   draw_tris(c, 25, 135, COL_ONE, WHITE);
   finish(c);
}

/* the alpha alone varies: not one colour */
static void
seq_alpha(void)
{
   GLcontext *c = start(16);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 80, COL_ALPHA, 0x80ff40ffu);
   finish(c);
}

/* a 3-component colour array (its alpha 1 whatever the fourth byte) */
static void
seq_size3(void)
{
   GLcontext *c = start(16);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   ub_size = 3;
   draw_tris(c, 25, 90, COL_ONE, 0xc0a08000u);
   units(c, &texC, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 91, COL_ONE, 0x10203040u);
   finish(c);
}

/* clipped triangles: the clip-made vertices carry the interpolated colour */
static void
seq_clip(void)
{
   GLcontext *c = start(16);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris_clipped(c, 30, 100, 3, COL_ONE, WHITE);
   units(c, &texC, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris_clipped(c, 30, 101, 2, COL_VARY, 0);
   finish(c);
}

/* a strip (non-indexed) and lines, two units */
static void
seq_strip(void)
{
   GLcontext *c = start(16);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_strip(c, 40, 110, COL_ONE, WHITE);
   units(c, &texC, GL_MODULATE, &texB, GL_MODULATE);
   draw_lines(c, 40, 111, COL_ONE, WHITE);
   finish(c);
}

/* flat shading: the provoking vertex's colour */
static void
seq_flat(void)
{
   GLcontext *c = start(16);
   c->Light.ShadeModel = GL_FLAT;
   c->Driver.ShadeModel(c, GL_FLAT);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 120, COL_ONE, WHITE);
   units(c, &texC, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 121, COL_VARY, 0);
   finish(c);
}

/* the draws C36 must leave iterated - each with one colour on two units */
static void
seq_blendenv(void)
{
   GLcontext *c = start(16);
   c->Texture.Unit[0].EnvColor[0] = 0.25F;
   c->Texture.Unit[0].EnvColor[3] = 1.0F;
   units(c, &texA, GL_BLEND, &texB, GL_MODULATE);
   draw_tris(c, 25, 130, COL_ONE, WHITE);
   units(c, &texA, GL_MODULATE, &texB, GL_BLEND);
   draw_tris(c, 25, 131, COL_ONE, WHITE);
   finish(c);
}

static void
seq_lighting(void)
{
   GLcontext *c = start(16);
   c->Light.Enabled = GL_TRUE;
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 140, COL_ONE, WHITE);
   finish(c);
}

static void
seq_colorsum(void)
{
   GLcontext *c = start(16);
   c->Fog.ColorSumEnabled = GL_TRUE;
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 150, COL_ONE, WHITE);
   finish(c);
}

static void
seq_floats(void)
{
   GLcontext *c = start(16);
   ub_bytes = 0;
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 160, COL_ONE, WHITE);
   finish(c);
}

static void
seq_oneunit(void)
{
   GLcontext *c = start(16);
   units(c, &texA, GL_MODULATE, NULL, GL_MODULATE);
   draw_tris(c, 25, 170, COL_ONE, WHITE);
   units(c, NULL, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 171, COL_ONE, WHITE);
   units(c, NULL, GL_MODULATE, NULL, GL_MODULATE);
   draw_tris(c, 25, 172, COL_ONE, WHITE);
   finish(c);
}

/* a GL_BLEND one-unit draw after the constant was in force: its own
 * environment colour must be what that draw reads (C36 wrote the same
 * register) */
static void
seq_blendafter(void)
{
   GLcontext *c = start(16);
   c->Texture.Unit[0].EnvColor[0] = 0.5F;
   c->Texture.Unit[0].EnvColor[1] = 0.25F;
   c->Texture.Unit[0].EnvColor[3] = 1.0F;
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 180, COL_ONE, 0x204060ffu);
   units(c, &texA, GL_BLEND, NULL, GL_MODULATE);
   draw_tris(c, 25, 181, COL_ONE, WHITE);
   units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
   draw_tris(c, 25, 182, COL_ONE, 0x204060ffu);
   units(c, NULL, GL_MODULATE, &texB, GL_BLEND);
   draw_tris(c, 25, 183, COL_VARY, 0);
   finish(c);
}

/* a clear and a swap between, and two frames */
static void
seq_frames(void)
{
   GLcontext *c = start(16);
   int f;
   for (f = 0; f < 3; f++) {
      c->Driver.Clear(c, DD_BACK_LEFT_BIT | DD_DEPTH_BIT, GL_TRUE, 0, 0, 640, 480);
      units(c, &texA, GL_MODULATE, &texB, GL_MODULATE);
      draw_tris(c, 25, 190 + f, COL_ONE, WHITE);
      draw_tris(c, 25, 195 + f, COL_ONE, WHITE);
      fxMesaSwapBuffers();
   }
   ctx_destroy(c);
}

static const struct { const char *name; void (*fn)(void); } seqs[] = {
   { "q3mix_mm", seq_q3mix_mm },
   { "q3mix_rm", seq_q3mix_rm },
   { "q3mix_ma", seq_q3mix_ma },
   { "q3mix_dm", seq_q3mix_dm },
   { "q3mix32", seq_q3mix32 },
   { "stay", seq_stay },
   { "mismatch", seq_mismatch },
   { "revalue", seq_revalue },
   { "afterone", seq_afterone },
   { "alpha", seq_alpha },
   { "size3", seq_size3 },
   { "clip", seq_clip },
   { "strip", seq_strip },
   { "flat", seq_flat },
   { "blendenv", seq_blendenv },
   { "combineenv", seq_combineenv },
   { "lighting", seq_lighting },
   { "colorsum", seq_colorsum },
   { "floats", seq_floats },
   { "oneunit", seq_oneunit },
   { "blendafter", seq_blendafter },
   { "frames", seq_frames },
};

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
   vec_init(&tcvec0, tcv0);
   vec_init(&tcvec1, tcv1);
   tcvec0.size = tcvec1.size = 2;
   tcvec0.flags = tcvec1.flags = VEC_SIZE_2;
   if (argc >= 2 && !strcmp(argv[1], "--switch")) {
#ifdef HAVE_C36
      fxDoom3ReadSwitches();
      printf("SWITCH c36=%d known=%d\n", fxc36_on, fxc36_known);
#else
      printf("SWITCH none\n");
#endif
      return 0;
   }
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
   printf("DONE sequences=%d\n", any);
   return any ? 0 : 2;
}
