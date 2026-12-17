/* icd_vboguard_real.c - driven by tests/python/test_icd_vboguard_real_mesa.py
 *
 * Guards voodoo-cleanroom ICD 0.1.95's vertex-buffer guard (fork retro3dfx-gl,
 * src/mesa/tnl/t_array_api.c + t_vboguard.h) by running the TRUE file: the
 * whole of t_array_api.c, compiled natively against the fork's own Mesa
 * headers and driven through its GL entry points - _tnl_DrawArrays,
 * _tnl_DrawElements, _tnl_DrawRangeElements - as the dispatch calls them. This
 * program supplies what the file calls outside itself:
 *
 *   _tnl_vb_bind_arrays  reads every enabled conventional array's elements
 *                        [start, end), what Mesa's import reads (array_cache/
 *                        ac_import.c), and keeps them for the pipeline;
 *   RunPipeline          records, for each vertex a primitive draws, the bytes
 *                        each enabled array gave it;
 *   glArrayElement       (GL_CALL(ArrayElement): the loopback) reads and
 *                        records each enabled array at that element, as
 *                        main/api_arrayelt.c _ae_loopback_array_elt does,
 *                        with each array's element size picked when the
 *                        table is (re)built - Mesa's _ae_update_state - and
 *                        kept until _ae_invalidate_state;
 *   the argument checks, _ac_import_elements, _ae_invalidate_state, the
 *   allocator and a FlushVertices that can hold back a current colour.
 *
 * THE DOOM 3 PATTERN (draw_arb.cpp RB_ARB_DrawInteraction): positions in buffer
 * A (idDrawVert, stride 60), the colour pointer &ac->color - offset 56 at
 * stride 60 - set while buffer B, the light's lighting cache (12 bytes a
 * vertex), was bound. Every buffer's store ends exactly where a 1 MB PROT_NONE
 * region begins, so the first byte read past its end faults, as the store of
 * a real lighting cache faulted on .124 (2026-12-17).
 *
 * Built in three variants (the python side writes the source of each):
 *   VARIANT_NEW      the file as it is: no draw faults; the colour reads the
 *                    current colour, everything else the exact bytes; a draw
 *                    whose positions run past their buffer draws nothing; the
 *                    arrays are put back byte for byte;
 *   VARIANT_OLD      ICD 0.1.94's file: the same draws must FAULT - proof
 *                    that this harness sees the defect at all;
 *   VARIANT_NOFLUSH  the file without the guard's FLUSH_CURRENT: the gather
 *                    must then copy a STALE current colour - proof that the
 *                    flush is needed.
 * Scenes X1-X10 come from the 0.1.95 review (2026-12-17); each catches a
 * guard edit no other scene saw - a packed array measured by Stride, an element
 * size without its component count, a restore that forgets the count, an index
 * scan skipped for client positions, texcoord units left unchecked, the fan
 * path's restore, the loopback's two rebuilds, a negative first - and X6/X9
 * pin glDrawRangeElements' range path to [0, the largest index] when an array
 * is in a buffer object (it read [0, end]: a legal end past a buffer whose
 * indices all lie inside it was dropped or given current values). All of them
 * fault on 0.1.94. Y1-Y3 (the new file only): an in-range edge-flag array of
 * Mesa's own GL_BOOLEAN type left alone, an index past end read and checked,
 * and a largest index too big for one vertex buffer kept on the loopback.
 * Each scenario runs in a forked child, so a fault is a reported result.
 * Prints one "ok"/"FAIL" line per check; exits non-zero on any FAIL.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdarg.h>
#include <signal.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include "glheader.h"
#include "imports.h"
#include "mtypes.h"
#include "context.h"
#include "glapi.h"
#include "glapitable.h"
#include "t_context.h"
#include "t_array_api.h"
#include "t_array_import.h"
#include "t_pipeline.h"
#include "api_validate.h"
#include "api_arrayelt.h"
#include "array_cache/acache.h"
#include "math/m_vector.h"

#if defined(VARIANT_NEW) || defined(VARIANT_NOFLUSH)
#include "t_vboguard.h"
#define HAVE_GUARD 1
#else
#define HAVE_GUARD 0
/* 0.1.94 has no guard: the X scenes fault before any check reads these */
static unsigned long long tnl_vboguard_n[2];
#endif

extern int tnl_compact_mode;
extern unsigned long long tnl_compact_n[5];

static int fails;
static int xfail;   /* in a child whose checks are EXPECTED to fail (VARIANT_NOFLUSH) */
#define CHECK(cond, ...) do { if (cond) { printf("ok   "); }                                \
                              else { printf(xfail ? "xfail " : "FAIL "); fails++; }        \
                              printf(__VA_ARGS__); printf("\n"); } while (0)

/* ---------------------------------------------------------------------------
 * what t_array_api.c calls outside itself
 * ------------------------------------------------------------------------- */
void *_glapi_Context = NULL;
struct _glapi_table *_glapi_Dispatch = NULL;

void *_mesa_malloc(size_t n) { return malloc(n); }
void _mesa_free(void *p) { free(p); }
void *_mesa_memcpy(void *d, const void *s, size_t n) { return memcpy(d, s, n); }
void _mesa_warning(__GLcontext *gc, const char *fmt, ...) { (void) gc; (void) fmt; }
void _mesa_vector4f_init(GLvector4f *v, GLuint flags, GLfloat (*storage)[4])
{ (void) v; (void) flags; (void) storage; }
void _tnl_validate_pipeline(GLcontext *ctx) { (void) ctx; }

/* Mesa 6.2's loopback (main/api_arrayelt.c) picks each array's function by its
 * Type and Size in _ae_update_state and keeps it until _ae_invalidate_state
 * (reached from _tnl_InvalidateState, tnl/t_context.c, once a glXxxPointer has
 * raised _NEW_ARRAY): h_array_element below keeps the same table, so a guard
 * that switches an array's type without a rebuild reads with the OLD function,
 * as on the box (review 2026-12-17: a per-call stand-in let both invalidations
 * move unseen). */
static int ae_invalidations;
static int ae_dirty = 1;           /* AE_CONTEXT(ctx)->NewState is ~0 at creation */
void _ae_invalidate_state(GLcontext *ctx, GLuint new_state)
{
   (void) ctx;
   if (new_state)
      ae_dirty = 1;
   if (new_state & _NEW_ARRAY)
      ae_invalidations++;
}

/* Mesa 6.2's checks (main/api_validate.c), the parts these draws reach */
GLboolean _mesa_validate_DrawArrays(GLcontext *ctx, GLenum mode, GLint start, GLsizei count)
{
   (void) start;
   return count >= 0 && mode <= GL_POLYGON && ctx->Array.Vertex.Enabled;
}
static GLboolean valid_elts(GLcontext *ctx, GLenum mode, GLsizei count, GLenum type)
{
   return count > 0 && mode <= GL_POLYGON && ctx->Array.Vertex.Enabled
          && (type == GL_UNSIGNED_INT || type == GL_UNSIGNED_SHORT || type == GL_UNSIGNED_BYTE);
}
GLboolean _mesa_validate_DrawElements(GLcontext *ctx, GLenum mode, GLsizei count,
                                      GLenum type, const GLvoid *indices)
{
   (void) indices;
   return valid_elts(ctx, mode, count, type);
}
GLboolean _mesa_validate_DrawRangeElements(GLcontext *ctx, GLenum mode, GLuint start,
                                           GLuint end, GLsizei count, GLenum type,
                                           const GLvoid *indices)
{
   (void) indices;
   return end >= start && valid_elts(ctx, mode, count, type);
}

static GLuint conv[1 << 16];
CONST void *_ac_import_elements(GLcontext *ctx, GLenum new_type, GLuint count,
                                GLenum old_type, CONST void *indices)
{
   GLuint i;
   (void) ctx;
   if (old_type == new_type)
      return indices;
   for (i = 0; i < count && i < (1u << 16); i++)
      conv[i] = old_type == GL_UNSIGNED_SHORT ? ((const GLushort *) indices)[i]
                                              : ((const GLubyte *) indices)[i];
   return conv;
}

/* ---------------------------------------------------------------------------
 * the arrays, as the guard and the compaction list them
 * ------------------------------------------------------------------------- */
#define NARR (7 + MAX_TEXTURE_COORD_UNITS)
static struct gl_client_array *arr(GLcontext *ctx, unsigned k)
{
   switch (k) {
   case 0: return &ctx->Array.Vertex;
   case 1: return &ctx->Array.Normal;
   case 2: return &ctx->Array.Color;
   case 3: return &ctx->Array.SecondaryColor;
   case 4: return &ctx->Array.FogCoord;
   case 5: return &ctx->Array.Index;
   case 6: return &ctx->Array.EdgeFlag;
   default: return &ctx->Array.TexCoord[k - 7];
   }
}
static unsigned tsize(GLenum t)
{
   switch (t) {
   case GL_BYTE: case GL_UNSIGNED_BYTE: return 1;
   case GL_SHORT: case GL_UNSIGNED_SHORT: return 2;
   case GL_INT: case GL_UNSIGNED_INT: case GL_FLOAT: return 4;
   case GL_DOUBLE: return 8;
   case 0x9999: return 1;   /* Mesa's GL_BOOLEAN: glEdgeFlagPointer's type (main/varray.c) */
   default: return 0;
   }
}
/* where element 0 of an array is: buffer store + offset, or the pointer */
static const GLubyte *base_of(const struct gl_client_array *a)
{
   return (const GLubyte *) ((uintptr_t) a->BufferObj->Data + (uintptr_t) a->Ptr);
}

/* ---------------------------------------------------------------------------
 * the recorder: per drawn vertex, [array index, size, bytes] of each enabled array
 * ------------------------------------------------------------------------- */
static unsigned char *rec;
static size_t rec_n, rec_cap;
static int runs, ae_calls, binds;
static void rec_put(unsigned k, unsigned esz, const GLubyte *src)
{
   if (rec_n + 2 + esz > rec_cap) {
      rec_cap = (rec_n + 2 + esz) * 2 + 4096;
      rec = realloc(rec, rec_cap);
   }
   rec[rec_n++] = (unsigned char) k;
   rec[rec_n++] = (unsigned char) esz;
   memcpy(rec + rec_n, src, esz);           /* THE READ: a byte past a store faults here */
   rec_n += esz;
}

static unsigned char *imp[NARR];
static unsigned imp_esz[NARR];
static int imp_on[NARR];
void _tnl_vb_bind_arrays(GLcontext *ctx, GLint start, GLint end)
{
   TNLcontext *tnl = TNL_CONTEXT(ctx);
   unsigned k;
   GLint i;
   binds++;
   tnl->vb.Count = end - start;
   tnl->vb.Elts = NULL;
   for (k = 0; k < NARR; k++) {
      const struct gl_client_array *a = arr(ctx, k);
      const GLubyte *b;
      unsigned esz;
      imp_on[k] = a->Enabled;
      if (!a->Enabled)
         continue;
      esz = a->Size * tsize(a->Type);
      imp_esz[k] = esz;
      imp[k] = realloc(imp[k], (size_t) (end - start) * esz + 1);
      b = base_of(a);
      for (i = start; i < end; i++)        /* THE READ (Mesa's import) */
         memcpy(imp[k] + (size_t) (i - start) * esz, b + (intptr_t) i * a->StrideB, esz);
   }
}
static void run_pipeline(GLcontext *ctx)
{
   TNLcontext *tnl = TNL_CONTEXT(ctx);
   GLuint p, v, k;
   runs++;
   for (p = 0; p < tnl->vb.PrimitiveCount; p++) {
      const struct tnl_prim *pr = &tnl->vb.Primitive[p];
      for (v = pr->start; v < pr->start + pr->count; v++) {
         const GLuint e = tnl->vb.Elts ? tnl->vb.Elts[v] : v;
         for (k = 0; k < NARR; k++)
            if (imp_on[k])
               rec_put(k, imp_esz[k], imp[k] + (size_t) e * imp_esz[k]);
      }
   }
}
static void GLAPIENTRY h_begin(GLenum m) { (void) m; }
static void GLAPIENTRY h_end(void) { }
static int ae_on[NARR];
static unsigned ae_esz[NARR];
static void GLAPIENTRY h_array_element(GLint i)
{
   GLcontext *ctx = (GLcontext *) _glapi_Context;
   unsigned k;
   ae_calls++;
   if (ae_dirty) {                          /* _ae_update_state: the list and each function */
      for (k = 0; k < NARR; k++) {
         const struct gl_client_array *a = arr(ctx, k);
         ae_on[k] = a->Enabled;
         ae_esz[k] = a->Size * tsize(a->Type);   /* the function reads Size x its type */
      }
      ae_dirty = 0;
   }
   for (k = 0; k < NARR; k++) {
      const struct gl_client_array *a = arr(ctx, k);
      if (ae_on[k])                         /* THE READ (the loopback): pointer and stride live */
         rec_put(k, ae_esz[k], base_of(a) + (intptr_t) i * a->StrideB);
   }
}

/* FlushVertices: a pending current colour reaches ctx->Current only here */
static GLfloat pending[4];
static int flushes;
static void h_flush(GLcontext *ctx, GLuint flags)
{
   flushes++;
   if (flags & FLUSH_UPDATE_CURRENT)
      memcpy(ctx->Current.Attrib[VERT_ATTRIB_COLOR0], pending, sizeof pending);
   ctx->Driver.NeedFlush = 0;
}

/* ---------------------------------------------------------------------------
 * buffers whose store ends where a PROT_NONE megabyte begins
 * ------------------------------------------------------------------------- */
static struct gl_buffer_object nullbo;
static struct gl_buffer_object *mkbuf(GLuint name, size_t size, unsigned seed)
{
   const size_t pg = (size_t) sysconf(_SC_PAGESIZE), guard = 1u << 20;
   size_t rw = (size + pg - 1) / pg * pg, i;
   unsigned char *r;
   struct gl_buffer_object *bo = calloc(1, sizeof *bo);
   if (!rw)
      rw = pg;
   r = mmap(NULL, rw + guard, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
   if (r == MAP_FAILED || mprotect(r, rw, PROT_READ | PROT_WRITE)) {
      perror("mmap");
      exit(99);
   }
   bo->RefCount = 1;
   bo->Name = name;
   bo->Size = (GLuint) size;
   bo->Data = r + rw - size;
   for (i = 0; i < size; i++)
      bo->Data[i] = (GLubyte) (seed * 131u + i * 7u + (i >> 8));
   return bo;
}
/* one page of store with a PROT_NONE page BEFORE it as well: a read before
 * the store's first byte faults too */
static struct gl_buffer_object *mkbuf_front(GLuint name, unsigned seed)
{
   const size_t pg = (size_t) sysconf(_SC_PAGESIZE), guard = 1u << 20;
   size_t i;
   unsigned char *r;
   struct gl_buffer_object *bo = calloc(1, sizeof *bo);
   r = mmap(NULL, pg + pg + guard, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
   if (r == MAP_FAILED || mprotect(r + pg, pg, PROT_READ | PROT_WRITE)) {
      perror("mmap");
      exit(99);
   }
   bo->RefCount = 1;
   bo->Name = name;
   bo->Size = (GLuint) pg;
   bo->Data = r + pg;
   for (i = 0; i < pg; i++)
      bo->Data[i] = (GLubyte) (seed * 131u + i * 7u + (i >> 8));
   return bo;
}
static void set_array(GLcontext *ctx, unsigned k, GLint size, GLenum type, GLsizei stride,
                      uintptr_t ptr, struct gl_buffer_object *bo)
{
   struct gl_client_array *a = arr(ctx, k);
   a->Size = size;
   a->Type = type;
   a->Stride = stride;
   a->StrideB = stride ? stride : size * (GLsizei) tsize(type);
   a->Ptr = (const GLubyte *) ptr;
   a->Enabled = GL_TRUE;
   a->Normalized = type == GL_UNSIGNED_BYTE;
   a->BufferObj = bo ? bo : &nullbo;
   /* Mesa's own bound (main/varray.c update_array), set as glXxxPointer sets it */
   a->_MaxElement = bo ? (GLuint) (((long) bo->Size - (long) ptr) / a->StrideB) : 2000000000u;
   ctx->Array._Enabled |= 1u << k;
   ae_dirty = 1;      /* _NEW_ARRAY -> _tnl_InvalidateState -> _ae_invalidate_state (not counted) */
}

static const GLfloat COLOUR[4] = { 0.25f, 0.5f, 0.75f, 1.0f };
static const GLfloat FRESH[4] = { 0.125f, 0.375f, 0.625f, 0.875f };

static GLcontext *mkctx(void)
{
   GLcontext *ctx = calloc(1, sizeof *ctx);
   TNLcontext *tnl = calloc(1, sizeof *tnl);
   struct _glapi_table *disp = calloc(1, sizeof *disp);
   unsigned k;
   ctx->swtnl_context = tnl;
   tnl->Driver.RunPipeline = run_pipeline;
   ctx->Driver.CurrentExecPrimitive = GL_POLYGON + 1;
   ctx->Driver.FlushVertices = h_flush;
   ctx->Const.MaxArrayLockSize = MAX_ARRAY_LOCK_SIZE;
   ctx->Array.NullBufferObj = ctx->Array.ArrayBufferObj = ctx->Array.ElementArrayBufferObj = &nullbo;
   for (k = 0; k < NARR; k++) {
      struct gl_client_array *a = arr(ctx, k);
      a->Size = 4;
      a->Type = GL_FLOAT;
      a->BufferObj = &nullbo;
   }
   memcpy(ctx->Current.Attrib[VERT_ATTRIB_COLOR0], COLOUR, sizeof COLOUR);
   ctx->Current.Attrib[VERT_ATTRIB_TEX1][0] = 9.0f;
   ctx->Current.Attrib[VERT_ATTRIB_TEX1][3] = 1.0f;
   disp->Begin = h_begin;
   disp->End = h_end;
   disp->ArrayElement = h_array_element;
   _glapi_Dispatch = disp;
   _glapi_Context = ctx;
   return ctx;
}

/* ---------------------------------------------------------------------------
 * the expected stream: what each drawn vertex must be given
 * ------------------------------------------------------------------------- */
/* expect: for vertex element e of the ORIGINAL arrays (snapshot), each enabled
 * array gives its bytes - except the arrays in `cur_mask`, which give their
 * current value (GL_FLOAT x Size; the edge flag a byte) */
static unsigned char *want;
static size_t want_n, want_cap;
static void want_put(unsigned k, unsigned esz, const void *src)
{
   if (want_n + 2 + esz > want_cap) {
      want_cap = (want_n + 2 + esz) * 2 + 4096;
      want = realloc(want, want_cap);
   }
   want[want_n++] = (unsigned char) k;
   want[want_n++] = (unsigned char) esz;
   memcpy(want + want_n, src, esz);
   want_n += esz;
}
static const GLfloat *current_of(GLcontext *ctx, unsigned k)
{
   switch (k) {
   case 1: return ctx->Current.Attrib[VERT_ATTRIB_NORMAL];
   case 2: return ctx->Current.Attrib[VERT_ATTRIB_COLOR0];
   case 3: return ctx->Current.Attrib[VERT_ATTRIB_COLOR1];
   case 4: return &ctx->Current.Attrib[VERT_ATTRIB_FOG][0];
   case 5: return &ctx->Current.Index;
   default: return ctx->Current.Attrib[VERT_ATTRIB_TEX0 + k - 7];
   }
}
static void expect_vertex(GLcontext *ctx, const struct gl_client_array *snap, GLuint e,
                          unsigned cur_mask, const GLfloat *colour)
{
   unsigned k;
   for (k = 0; k < NARR; k++) {
      const struct gl_client_array *a = &snap[k];
      if (!a->Enabled)
         continue;
      if (cur_mask & (1u << k)) {
         if (k == 6)
            want_put(k, 1, &ctx->Current.EdgeFlag);
         else if (k == 2 && colour)
            want_put(k, (unsigned) a->Size * 4u, colour);
         else
            want_put(k, (unsigned) a->Size * 4u, current_of(ctx, k));
      }
      else
         want_put(k, a->Size * tsize(a->Type), base_of(a) + (intptr_t) e * a->StrideB);
   }
}

static void snapshot(GLcontext *ctx, struct gl_client_array *snap)
{
   unsigned k;
   for (k = 0; k < NARR; k++)
      snap[k] = *arr(ctx, k);
}
/* field by field: a struct's padding is not part of the state */
static int arrays_unchanged(GLcontext *ctx, const struct gl_client_array *snap)
{
   unsigned k;
   for (k = 0; k < NARR; k++) {
      const struct gl_client_array *a = arr(ctx, k), *s = &snap[k];
      if (a->Size != s->Size || a->Type != s->Type || a->Stride != s->Stride
          || a->StrideB != s->StrideB || a->Ptr != s->Ptr || a->Enabled != s->Enabled
          || a->Normalized != s->Normalized || a->BufferObj != s->BufferObj
          || a->_MaxElement != s->_MaxElement || a->Flags != s->Flags)
         return 0;
   }
   return 1;
}

/* ---------------------------------------------------------------------------
 * the scenes
 * ------------------------------------------------------------------------- */
#define NV 4000u
static struct gl_buffer_object *A, *B;   /* the ambient cache, the lighting cache */

/* DOOM 3's interaction draw state: positions + st from A, the light vector
 * from B, and the colour pointer &ac->color recorded against B */
static void doom3_state(GLcontext *ctx)
{
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);                 /* xyz */
   set_array(ctx, 7, 3, GL_FLOAT, 12, 0, B);                 /* the light vector */
   set_array(ctx, 8, 2, GL_FLOAT, 60, 12, A);                /* st */
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 60, 56, B);        /* THE BUG: &ac->color in B */
   /* and B stays bound as GL_ARRAY_BUFFER: a switch must take the NULL buffer
    * object, never the bound one (Data + &Current would be a wild pointer) */
   ctx->Array.ArrayBufferObj = B;
}

/* index lists */
static GLuint idx_sparse[900], idx_dense_hi[900], idx_dense0[900], idx_range0[900];
static GLushort idx_sparse16[900];
static void make_indices(void)
{
   GLuint i;
   for (i = 0; i < 900; i++) {
      idx_sparse[i] = (i * 2111u + 7u) % NV;          /* range 0..3999, few repeats */
      idx_dense_hi[i] = 2000u + i;                     /* dense from 2000: rebase */
      idx_dense0[i] = i;                               /* dense from 0: Mesa's range path */
      idx_range0[i] = (i * 37u) % 900u;                /* inside [0, 899] */
      idx_sparse16[i] = (GLushort) idx_sparse[i];
   }
   idx_sparse[899] = NV - 1;
   idx_sparse16[899] = (GLushort) (NV - 1);
}

enum call { DE, DE16, DA, DRE };
struct scene {
   const char *name;
   enum call call;
   int compact;               /* RETROGL_TNL_COMPACT */
   const GLuint *ind;         /* DE / DRE */
   GLsizei count;
   GLint start;               /* DA: first; DRE: start */
   GLuint end;                /* DRE */
   const char *path;          /* the array path expected to draw it */
};

static const struct scene DOOM3[] = {
   { "glDrawElements, compaction on: gathered", DE, 1, idx_sparse, 900, 0, 0, "gather" },
   { "glDrawElements, compaction on: rebased", DE, 1, idx_dense_hi, 900, 0, 0, "rebase" },
   { "glDrawElements, compaction on: Mesa's own range path", DE, 1, idx_dense0, 900, 0, 0, "range" },
   { "glDrawElements, compaction off: range path", DE, 0, idx_dense0, 900, 0, 0, "range" },
   { "glDrawElements, compaction off: per-index loopback", DE, 0, idx_sparse, 900, 0, 0, "loopback" },
   { "glDrawElements, 16-bit indices, gathered", DE16, 1, NULL, 900, 0, 0, "gather" },
   { "glDrawArrays, chunked range path", DA, 1, NULL, 900, 900, 0, "range" },
   { "glDrawArrays, small: loopback", DA, 1, NULL, 9, 3990, 0, "loopback" },
   { "glDrawRangeElements, range path", DRE, 1, idx_range0, 900, 0, 899, "range" },
   { "glDrawRangeElements, beyond a vertex buffer: loopback", DRE, 1, idx_sparse, 900, 0, NV - 1, "loopback" },
   { "glDrawRangeElements, start above 0: loopback", DRE, 1, idx_range0, 900, 100, 899, "loopback" },
};

static void draw(GLcontext *ctx, const struct scene *s)
{
   tnl_compact_mode = s->compact;
   switch (s->call) {
   case DE: _tnl_DrawElements(GL_TRIANGLES, s->count, GL_UNSIGNED_INT, s->ind); break;
   case DE16: _tnl_DrawElements(GL_TRIANGLES, s->count, GL_UNSIGNED_SHORT, idx_sparse16); break;
   case DA: _tnl_DrawArrays(GL_TRIANGLES, s->start, s->count); break;
   case DRE: _tnl_DrawRangeElements(GL_TRIANGLES, (GLuint) s->start, s->end, s->count,
                                    GL_UNSIGNED_INT, s->ind); break;
   }
}
/* the vertex elements a scene draws, in order */
static GLuint elt_of(const struct scene *s, GLsizei i)
{
   switch (s->call) {
   case DA: return (GLuint) s->start + (GLuint) i;
   case DE16: return idx_sparse16[i];
   default: return s->ind[i];
   }
}

static void reset_counts(void)
{
   rec_n = want_n = 0;
   runs = ae_calls = binds = ae_invalidations = flushes = 0;
#if HAVE_GUARD
   tnl_vboguard_n[0] = tnl_vboguard_n[1] = 0;
#endif
   memset(tnl_compact_n, 0, sizeof tnl_compact_n);
}

#if HAVE_GUARD
static int notes;
static int note_what;
static unsigned note_array, note_hi, note_name;
static unsigned long long note_need, note_size;
static int note_has_data;
static void note(int what, unsigned array, unsigned hi, unsigned long long need,
                 unsigned long long size, unsigned name, int has_data)
{
   notes++;
   note_what = what;
   note_array = array;
   note_hi = hi;
   note_need = need;
   note_size = size;
   note_name = name;
   note_has_data = has_data;
}
#endif

/* run fn in a child; 0 = it exited, else the signal that ended it */
static int in_child(void (*fn)(const void *), const void *arg, int *exit_code)
{
   pid_t pid;
   int st;
   fflush(stdout);
   pid = fork();
   if (pid == 0) {
      fails = 0;
      fn(arg);
      fflush(stdout);
      _exit(fails ? 1 : 0);
   }
   if (pid < 0 || waitpid(pid, &st, 0) != pid)
      return -1;
   if (WIFSIGNALED(st))
      return WTERMSIG(st);
   *exit_code = WEXITSTATUS(st);
   return 0;
}

static const char *path_taken(void)
{
   if (tnl_compact_n[2])
      return "gather";
   if (tnl_compact_n[1])
      return "rebase";
   if (ae_calls)
      return "loopback";
   if (runs)
      return "range";
   return "none";
}

/* one DOOM 3 draw, every check of it */
static void scene_doom3(const void *arg)
{
   const struct scene *s = arg;
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   GLuint hi = 0;
   doom3_state(ctx);
   snapshot(ctx, snap);
   reset_counts();
#if HAVE_GUARD
   tnl_vboguard_note = note;
   notes = 0;
#endif
   for (i = 0; i < s->count; i++) {
      const GLuint e = elt_of(s, i);
      if (e > hi)
         hi = e;
      expect_vertex(ctx, snap, e, 1u << 2, NULL);
   }
   draw(ctx, s);
   CHECK(!strcmp(path_taken(), s->path), "[%s] %s: drawn by the %s path (got %s)",
         VARIANT, s->name, s->path, path_taken());
   CHECK(rec_n == want_n && !memcmp(rec, want, want_n),
         "[%s] %s: every vertex got its own position, st and light vector, and the CURRENT "
         "colour for the colour array that ran past the lighting cache", VARIANT, s->name);
   CHECK(arrays_unchanged(ctx, snap), "[%s] %s: the arrays are put back byte for byte",
         VARIANT, s->name);
#if HAVE_GUARD
   CHECK(tnl_vboguard_n[0] == 1 && tnl_vboguard_n[1] == 0,
         "[%s] %s: counted once as an array past its buffer (%llu, %llu)", VARIANT, s->name,
         tnl_vboguard_n[0], tnl_vboguard_n[1]);
   CHECK(ae_invalidations == 2, "[%s] %s: the loopback's functions rebuilt after the switch "
         "and after the restore (%d)", VARIANT, s->name, ae_invalidations);
   {
      const GLuint lo = s->call == DRE && s->path[0] == 'r' ? s->end : 0;
      const GLuint want_hi = lo > hi ? lo : hi;
      CHECK(notes == 1 && note_what == TNLV_CURRENT && note_array == 2 && note_hi == want_hi
            && note_need == 56ull + (unsigned long long) want_hi * 60ull + 4ull
            && note_size == B->Size && note_name == B->Name && note_has_data == 1,
            "[%s] %s: the first event named: the colour array, vertices 0..%u, %llu bytes of "
            "buffer %u's %u", VARIANT, s->name, want_hi,
            56ull + (unsigned long long) want_hi * 60ull + 4ull, B->Name, B->Size);
   }
#endif
}

/* the positions run past their buffer: nothing may be read */
static void scene_drop(const void *arg)
{
   const struct scene *s = arg;
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   struct gl_buffer_object *small = mkbuf(7, 900u * 60u, 7);
   doom3_state(ctx);
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, small);   /* positions for 900 vertices only */
   snapshot(ctx, snap);
   reset_counts();
#if HAVE_GUARD
   tnl_vboguard_note = note;
   notes = 0;
#endif
   draw(ctx, s);
   CHECK(runs == 0 && ae_calls == 0 && binds == 0 && rec_n == 0,
         "[%s] positions past their buffer, %s: nothing drawn, nothing read", VARIANT, s->name);
   CHECK(arrays_unchanged(ctx, snap), "[%s] positions past their buffer, %s: no array changed",
         VARIANT, s->name);
#if HAVE_GUARD
   CHECK(tnl_vboguard_n[1] == 1 && tnl_vboguard_n[0] == 0 && ae_invalidations == 0,
         "[%s] positions past their buffer, %s: counted as dropped", VARIANT, s->name);
   CHECK(notes == 1 && note_what == TNLV_DROP && note_array == 0 && note_name == 7,
         "[%s] positions past their buffer, %s: the first event names the positions",
         VARIANT, s->name);
#endif
}

static const struct scene DROPS[] = {
   { "glDrawElements", DE, 1, idx_sparse, 900, 0, 0, "none" },
   { "glDrawArrays", DA, 1, NULL, 900, 3000, 0, "none" },
   { "glDrawRangeElements", DRE, 1, idx_sparse, 900, 0, NV - 1, "none" },
};

#if HAVE_GUARD
/* buffers in range, client arrays, a buffer with no store, an offset past the
 * end, the exact boundary, 64-bit sums, the flush */
static void scene_in_range(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 60, 56, A);     /* the colour where it belongs */
   set_array(ctx, 7, 3, GL_FLOAT, 12, 0, B);
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_sparse[i], 0, NULL);
   tnl_compact_mode = 1;
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(rec_n == want_n && !memcmp(rec, want, want_n) && tnl_vboguard_n[0] == 0
         && tnl_vboguard_n[1] == 0 && ae_invalidations == 0 && arrays_unchanged(ctx, snap),
         "[%s] every array inside its buffer: untouched, exact, nothing counted", VARIANT);
}
static void scene_client(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLubyte *colours = malloc(NV * 4u);
   GLsizei i;
   (void) arg;
   for (i = 0; i < (GLsizei) (NV * 4u); i++)
      colours[i] = (GLubyte) (i * 3);
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 4, (uintptr_t) colours, NULL);   /* client memory */
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_sparse[i], 0, NULL);
   tnl_compact_mode = 0;
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(rec_n == want_n && !memcmp(rec, want, want_n) && tnl_vboguard_n[0] == 0
         && ae_invalidations == 0, "[%s] a client colour array is never checked", VARIANT);
   /* no buffer object at all: the guard does not even look for the largest index */
   set_array(ctx, 0, 3, GL_FLOAT, 60, (uintptr_t) A->Data, NULL);
   reset_counts();
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(tnl_vboguard_n[0] == 0 && tnl_vboguard_n[1] == 0 && ae_invalidations == 0 && runs + ae_calls > 0,
         "[%s] all arrays in client memory: drawn, nothing checked", VARIANT);
}
static void scene_nostore(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   struct gl_buffer_object *none = calloc(1, sizeof *none);
   GLsizei i;
   (void) arg;
   none->Name = 3;                      /* glBindBuffer, never glBufferData */
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 4, 0, none);
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_dense0[i], 1u << 2, NULL);
   tnl_compact_mode = 1;
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_dense0);
   CHECK(rec_n == want_n && !memcmp(rec, want, want_n) && tnl_vboguard_n[0] == 1
         && arrays_unchanged(ctx, snap),
         "[%s] a colour buffer with no store reads the current colour", VARIANT);
}
static void scene_offset_past_end(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 60, 100000 + 56, B);   /* a frame-temp offset in B */
   snapshot(ctx, snap);
   CHECK(ctx->Array.Color._MaxElement > 4000000000u,
         "[%s] precondition: Mesa's own bound for that pointer wrapped (%u)", VARIANT,
         ctx->Array.Color._MaxElement);
   reset_counts();
   for (i = 0; i < 9; i++)
      expect_vertex(ctx, snap, (GLuint) i, 1u << 2, NULL);
   _tnl_DrawArrays(GL_TRIANGLES, 0, 9);
   CHECK(rec_n == want_n && !memcmp(rec, want, want_n) && tnl_vboguard_n[0] == 1,
         "[%s] an offset already past the end of its buffer reads the current colour", VARIANT);
}
static void scene_boundary(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   const GLsizei n = 300;
   struct gl_buffer_object *c = mkbuf(11, 56u + (n - 1u) * 60u + 4u, 11);
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 60, 56, c);
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < n; i++)
      expect_vertex(ctx, snap, (GLuint) i, 0, NULL);
   _tnl_DrawArrays(GL_TRIANGLES, 0, n);
   CHECK(rec_n == want_n && !memcmp(rec, want, want_n) && tnl_vboguard_n[0] == 0,
         "[%s] the last colour ending on the store's last byte is read from the buffer", VARIANT);
   reset_counts();
   for (i = 0; i < n + 1; i++)          /* exactly one: a guard that measured vertex hi-1 lets it read */
      expect_vertex(ctx, snap, (GLuint) i, 1u << 2, NULL);
   _tnl_DrawArrays(GL_TRIANGLES, 0, n + 1);
   CHECK(rec_n == want_n && !memcmp(rec, want, want_n) && tnl_vboguard_n[0] == 1,
         "[%s] one vertex more and the whole draw reads the current colour", VARIANT);
}
static void scene_64bit(const void *arg)
{
   GLcontext *ctx = mkctx();
   /* a buffer that claims ~4 GB over a one-page store: 65537 vertices of 64 KB
    * need 2^32 + 12 bytes - a 32-bit sum says 12 and reads 4 GB */
   struct gl_buffer_object *big = mkbuf(13, 4096, 13);
   (void) arg;
   big->Size = 0xFFFFFF00u;
   set_array(ctx, 0, 3, GL_FLOAT, 65536, 0, big);
   reset_counts();
   _tnl_DrawArrays(GL_POINTS, 0, 65537);
   CHECK(runs == 0 && ae_calls == 0 && tnl_vboguard_n[1] == 1,
         "[%s] 65537 vertices of 64 KB against a 4 GB claim: dropped (64-bit sum)", VARIANT);
}
#endif

/* the current colour is held back in the vtx module until a flush: the
 * guard must flush BEFORE the gather copies it */
static void scene_flush(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   (void) arg;
   doom3_state(ctx);
   snapshot(ctx, snap);
   reset_counts();
   memcpy(pending, FRESH, sizeof FRESH);
   ctx->Driver.NeedFlush = FLUSH_UPDATE_CURRENT;
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_sparse[i], 1u << 2, FRESH);
   tnl_compact_mode = 1;
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(tnl_compact_n[2] == 1, "[%s] precondition: the draw was gathered", VARIANT);
   CHECK(rec_n == want_n && !memcmp(rec, want, want_n),
         "[%s] a current colour still held in the vertex module: the gather copies the "
         "FLUSHED one", VARIANT);
}

/* ================= scenes X1-X10, Y1-Y3 (the 0.1.95 review) ================= */
static int draws_match(void) { return rec_n == want_n && !memcmp(rec, want, want_n); }

/* X1: a TIGHTLY PACKED colour array (stride 0, so StrideB 4) in a buffer of 900
 * colours, drawn over 3000 vertices: measured by Stride the guard would see 4 bytes */
static void x_packed(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   struct gl_buffer_object *p = mkbuf(21, 900u * 4u, 21);
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 0, 0, p);           /* glColorPointer(4, UB, 0, 0) */
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 3000; i++)
      expect_vertex(ctx, snap, (GLuint) i, 1u << 2, NULL);
   _tnl_DrawArrays(GL_TRIANGLES, 0, 3000);
   CHECK(draws_match() && tnl_vboguard_n[0] == 1 && arrays_unchanged(ctx, snap),
         "[%s] X1 a packed (stride 0) colour array past its buffer reads the current colour", VARIANT);
}

/* X2: a 2-float texcoord whose LAST element straddles the store's end by 4
 * bytes: an element size without the component count says it fits */
static void x_straddle(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   const GLsizei n = 300;
   struct gl_buffer_object *t = mkbuf(22, (size_t) n * 8u - 4u, 22);
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 7, 2, GL_FLOAT, 8, 0, t);
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < n; i++)
      expect_vertex(ctx, snap, (GLuint) i, 1u << 7, NULL);
   _tnl_DrawArrays(GL_TRIANGLES, 0, n);
   CHECK(draws_match() && tnl_vboguard_n[0] == 1,
         "[%s] X2 a texcoord whose last element runs 4 bytes past its store reads its current value",
         VARIANT);
}

/* X3: two draws. The first switches the colour; the application then points
 * the colour at the AMBIENT cache (valid) and draws again: the second draw must
 * read the application's colours and leave the application's arrays (a restore
 * that kept its count would copy the first draw's saved pointer back). Then 40
 * switched draws in a row: the guard's own record must not run away. */
static void x_two_draws(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   int d;
   (void) arg;
   doom3_state(ctx);
   tnl_compact_mode = 1;
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);      /* switched */
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 60, 56, A);                      /* now valid */
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_sparse[i], 0, NULL);
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(draws_match() && arrays_unchanged(ctx, snap) && tnl_vboguard_n[0] == 0,
         "[%s] X3a after a switched draw the application's NEW colour pointer is drawn and kept",
         VARIANT);
   doom3_state(ctx);
   snapshot(ctx, snap);
   for (d = 0; d < 40; d++)
      _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(arrays_unchanged(ctx, snap), "[%s] X3b 40 switched draws in a row leave the arrays as set",
         VARIANT);
}

/* X4: positions in CLIENT memory, the colour in a buffer object past its end
 * (mixed client and buffer arrays are legal): the index scan must still run */
static void x_client_pos(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 60, (uintptr_t) A->Data, NULL);   /* client positions */
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 60, 56, B);                /* the DOOM 3 colour */
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_sparse[i], 1u << 2, NULL);
   tnl_compact_mode = 1;
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(draws_match() && tnl_vboguard_n[0] == 1,
         "[%s] X4 client positions + a colour buffer past its end: the current colour", VARIANT);
}

/* X5: texture unit 3's array recorded against the lighting cache (the DOOM 3
 * slip on a texcoord pointer instead of the colour): every unit is checked */
static void x_texunit3(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 10, 2, GL_FLOAT, 60, 12, B);    /* TexCoord[3]: st of the ambient cache, in B */
   ctx->Current.Attrib[VERT_ATTRIB_TEX3][0] = 5.0f;
   ctx->Current.Attrib[VERT_ATTRIB_TEX3][1] = 6.0f;
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_sparse[i], 1u << 10, NULL);
   tnl_compact_mode = 1;
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(draws_match() && tnl_vboguard_n[0] == 1,
         "[%s] X5 texture unit 3 past its buffer reads its current value", VARIANT);
}

/* X6: glDrawRangeElements(0, 2000) whose indices stop at 799, the colour's
 * buffer holding 800: every vertex the draw USES is inside it. Mesa's range path
 * reads [0, end]; with an array in a buffer object it now reads [0, the largest
 * index] - the buffer's colours, nothing read past the store. (The first 0.1.95
 * build, eac2117, checked [0, 2000] and gave every vertex the current colour;
 * 0.1.94 reads 2001 vertices and faults.) */
static GLuint idx_lt800[900];
static void x_dre_end(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   (void) arg;
   for (i = 0; i < 900; i++)
      idx_lt800[i] = ((GLuint) i * 37u) % 800u;
   set_array(ctx, 0, 3, GL_FLOAT, 60, 0, A);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 60, 56, B);                /* 800 colours fit */
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_lt800[i], 0, NULL);
   _tnl_DrawRangeElements(GL_TRIANGLES, 0, 2000, 900, GL_UNSIGNED_INT, idx_lt800);
   CHECK(!strcmp(path_taken(), "range") && TNL_CONTEXT(ctx)->vb.Count == 800 && draws_match()
         && tnl_vboguard_n[0] == 0 && tnl_vboguard_n[1] == 0 && arrays_unchanged(ctx, snap),
         "[%s] X6 glDrawRangeElements end 2000 over indices <= 799: the range path reads vertices "
         "0..799, the buffer's colours, nothing counted (path %s, %d vertices)", VARIANT,
         path_taken(), (int) TNL_CONTEXT(ctx)->vb.Count);
}

/* X7: a triangle fan of 3001 vertices (Mesa's per-vertex loopback for a fan
 * too big for one vertex buffer): the arrays put back afterwards */
static void x_fan(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   (void) arg;
   doom3_state(ctx);
   snapshot(ctx, snap);
   reset_counts();
   _tnl_DrawArrays(GL_TRIANGLE_FAN, 0, 3001);
   CHECK(arrays_unchanged(ctx, snap) && tnl_vboguard_n[0] == 1,
         "[%s] X7 a 3001-vertex fan: drawn and the arrays put back", VARIANT);
}

/* X8: three loopback draws with the SAME arrays: in range (the loopback builds
 * its unsigned-byte colour function), past the lighting cache (switched: the
 * float function must be built), in range again (the unsigned-byte function
 * must be back). Each must read what its arrays hold. */
static GLuint idx_small[60];
static void x_loopback_cache(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   (void) arg;
   for (i = 0; i < 60; i++)
      idx_small[i] = 799u - ((GLuint) i * 13u) % 700u;      /* <= 799, max >= count: loopback */
   doom3_state(ctx);
   snapshot(ctx, snap);
   tnl_compact_mode = 0;
   reset_counts();
   for (i = 0; i < 60; i++)
      expect_vertex(ctx, snap, idx_small[i], 0, NULL);
   _tnl_DrawElements(GL_TRIANGLES, 60, GL_UNSIGNED_INT, idx_small);
   CHECK(!strcmp(path_taken(), "loopback") && draws_match() && tnl_vboguard_n[0] == 0,
         "[%s] X8a in range through the loopback: the buffer's colours (path %s)", VARIANT,
         path_taken());
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_sparse[i], 1u << 2, NULL);
   _tnl_DrawElements(GL_TRIANGLES, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(!strcmp(path_taken(), "loopback") && draws_match() && tnl_vboguard_n[0] == 1,
         "[%s] X8b past the lighting cache through the loopback: the current colour", VARIANT);
   reset_counts();
   for (i = 0; i < 60; i++)
      expect_vertex(ctx, snap, idx_small[i], 0, NULL);
   _tnl_DrawElements(GL_TRIANGLES, 60, GL_UNSIGNED_INT, idx_small);
   CHECK(draws_match() && tnl_vboguard_n[0] == 0,
         "[%s] X8c in range again: the buffer's colours, 4 bytes each", VARIANT);
}

/* X9: the review's case. A 900-vertex buffer (positions and colours packed),
 * glDrawRangeElements(0, 900) - legal: end may pass the last vertex - with every
 * index in [0, 899]: drawn exactly. eac2117 checked [0, 900] and DROPPED it;
 * 0.1.94 read vertex 900 and faults. */
static void x_dre_exact(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   struct gl_buffer_object *pb = mkbuf(23, 900u * 12u, 23), *cb = mkbuf(24, 900u * 4u, 24);
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 0, 0, pb);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 0, 0, cb);
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_range0[i], 0, NULL);
   _tnl_DrawRangeElements(GL_TRIANGLES, 0, 900, 900, GL_UNSIGNED_INT, idx_range0);
   CHECK(!strcmp(path_taken(), "range") && TNL_CONTEXT(ctx)->vb.Count == 900 && draws_match()
         && tnl_vboguard_n[0] == 0 && tnl_vboguard_n[1] == 0 && arrays_unchanged(ctx, snap),
         "[%s] X9 glDrawRangeElements(0, 900) over a 900-vertex buffer, indices 0..899: drawn "
         "exactly, nothing counted (path %s)", VARIANT, path_taken());
}

/* X10: glDrawArrays with a NEGATIVE first (Mesa 6.2 validates only the count):
 * it would read before the store's first byte - dropped, nothing read. 0.1.94
 * reads 24 bytes before the store and faults. */
static void x_negative_start(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   struct gl_buffer_object *pb = mkbuf_front(27, 27);
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 0, 0, pb);
   snapshot(ctx, snap);
   reset_counts();
   _tnl_DrawArrays(GL_TRIANGLES, -2, 300);
   CHECK(runs == 0 && ae_calls == 0 && binds == 0 && rec_n == 0 && tnl_vboguard_n[1] == 1
         && tnl_vboguard_n[0] == 0 && arrays_unchanged(ctx, snap),
         "[%s] X10 glDrawArrays(first -2) on a buffer: dropped, nothing read", VARIANT);
}

static void (*const XSCENE[])(const void *) = {
   x_packed, x_straddle, x_two_draws, x_client_pos, x_texunit3, x_dre_end, x_fan, x_loopback_cache,
   x_dre_exact, x_negative_start
};
static const char *const XNAME[] = { "X1", "X2", "X3", "X4", "X5", "X6", "X7", "X8", "X9", "X10" };

#if HAVE_GUARD
/* Y1-Y3: draws 0.1.94 also draws (or never reaches), for what the guard must
 * leave alone or route right - the new file only */

/* Y1: an edge-flag array in a buffer object, inside it. Mesa keeps
 * glEdgeFlagPointer's type as its own GL_BOOLEAN (0x9999): the guard sizes it a
 * byte and leaves it alone. eac2117 sized it 0, gave every vertex the current
 * edge flag and named it as an array past its buffer. */
static void y_edgeflag(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   struct gl_buffer_object *pb = mkbuf(25, 900u * 12u, 25), *eb = mkbuf(26, 900u, 26);
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 0, 0, pb);
   set_array(ctx, 6, 1, 0x9999, 0, 0, eb);                  /* glEdgeFlagPointer(0, 0) */
   ctx->Current.EdgeFlag = GL_TRUE;
   tnl_vboguard_note = note;
   notes = 0;
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, (GLuint) i, 0, NULL);
   _tnl_DrawArrays(GL_TRIANGLES, 0, 900);
   CHECK(draws_match() && tnl_vboguard_n[0] == 0 && tnl_vboguard_n[1] == 0 && notes == 0
         && arrays_unchanged(ctx, snap),
         "[%s] Y1 an edge-flag array (Mesa's GL_BOOLEAN) inside its buffer: the buffer's flags, "
         "nothing counted, nothing named", VARIANT);
}

/* Y2: glDrawRangeElements(0, 500) whose indices run to 899: outside the GL's
 * rules (indices must lie in [start, end]) and Mesa does not check. The range
 * path reads [0, 899] and the guard checked it, so every vertex the draw uses
 * is imported and read from the buffers (0.1.94 imported 501 and indexed past
 * its own import). */
static void y_index_past_end(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   struct gl_buffer_object *pb = mkbuf(28, 900u * 12u, 28), *cb = mkbuf(29, 900u * 4u, 29);
   GLsizei i;
   (void) arg;
   set_array(ctx, 0, 3, GL_FLOAT, 0, 0, pb);
   set_array(ctx, 2, 4, GL_UNSIGNED_BYTE, 0, 0, cb);
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_range0[i], 0, NULL);
   _tnl_DrawRangeElements(GL_TRIANGLES, 0, 500, 900, GL_UNSIGNED_INT, idx_range0);
   CHECK(!strcmp(path_taken(), "range") && TNL_CONTEXT(ctx)->vb.Count == 900 && draws_match()
         && tnl_vboguard_n[0] == 0 && tnl_vboguard_n[1] == 0,
         "[%s] Y2 glDrawRangeElements(0, 500) with indices to 899: the range path reads 0..899 "
         "(path %s, %d vertices)", VARIANT, path_taken(), (int) TNL_CONTEXT(ctx)->vb.Count);
}

/* Y3: glDrawRangeElements(0, 100) whose largest index is 3999: too big for one
 * vertex buffer, so Mesa's loopback draws it - never the range path with 4000
 * vertices in a buffer of MaxArrayLockSize. DOOM 3's colour slip: current. */
static void y_top_too_big(const void *arg)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array snap[NARR];
   GLsizei i;
   (void) arg;
   doom3_state(ctx);
   snapshot(ctx, snap);
   reset_counts();
   for (i = 0; i < 900; i++)
      expect_vertex(ctx, snap, idx_sparse[i], 1u << 2, NULL);
   tnl_compact_mode = 1;
   _tnl_DrawRangeElements(GL_TRIANGLES, 0, 100, 900, GL_UNSIGNED_INT, idx_sparse);
   CHECK(!strcmp(path_taken(), "loopback") && binds == 0 && draws_match()
         && tnl_vboguard_n[0] == 1 && arrays_unchanged(ctx, snap),
         "[%s] Y3 glDrawRangeElements(0, 100) with an index of 3999: the loopback, the current "
         "colour (path %s)", VARIANT, path_taken());
}

static void (*const YSCENE[])(const void *) = { y_edgeflag, y_index_past_end, y_top_too_big };
static const char *const YNAME[] = { "Y1", "Y2", "Y3" };
#endif

int main(void)
{
   size_t k;
   int code = 0, sig;
   setvbuf(stdout, NULL, _IONBF, 0);
   A = mkbuf(1, NV * 60u, 1);
   B = mkbuf(2, NV * 12u, 2);
   make_indices();

#if defined(VARIANT_NEW)
   for (k = 0; k < sizeof DOOM3 / sizeof DOOM3[0]; k++) {
      sig = in_child(scene_doom3, &DOOM3[k], &code);
      CHECK(sig == 0 && code == 0, "[%s] %s: no fault (signal %d)", VARIANT, DOOM3[k].name, sig);
   }
   for (k = 0; k < sizeof DROPS / sizeof DROPS[0]; k++) {
      sig = in_child(scene_drop, &DROPS[k], &code);
      CHECK(sig == 0 && code == 0, "[%s] positions past their buffer, %s: no fault (signal %d)",
            VARIANT, DROPS[k].name, sig);
   }
   {
      static void (*const more[])(const void *) = {
         scene_in_range, scene_client, scene_nostore, scene_offset_past_end, scene_boundary,
         scene_64bit, scene_flush
      };
      for (k = 0; k < sizeof more / sizeof more[0]; k++) {
         sig = in_child(more[k], NULL, &code);
         CHECK(sig == 0 && code == 0, "[%s] scene %u ran without a fault (signal %d)", VARIANT,
               (unsigned) k, sig);
      }
   }
   for (k = 0; k < sizeof XSCENE / sizeof XSCENE[0]; k++) {
      sig = in_child(XSCENE[k], NULL, &code);
      CHECK(sig == 0 && code == 0, "[%s] %s ran without a fault (signal %d)", VARIANT, XNAME[k], sig);
   }
   for (k = 0; k < sizeof YSCENE / sizeof YSCENE[0]; k++) {
      sig = in_child(YSCENE[k], NULL, &code);
      CHECK(sig == 0 && code == 0, "[%s] %s ran without a fault (signal %d)", VARIANT, YNAME[k], sig);
   }
#elif defined(VARIANT_OLD)
   /* ICD 0.1.94: every one of these draws must FAULT - the harness sees the defect */
   for (k = 0; k < sizeof DOOM3 / sizeof DOOM3[0]; k++) {
      sig = in_child(scene_doom3, &DOOM3[k], &code);
      CHECK(sig == SIGSEGV, "[%s] %s: 0.1.94 faults reading past the lighting cache (signal %d)",
            VARIANT, DOOM3[k].name, sig);
   }
   for (k = 0; k < sizeof DROPS / sizeof DROPS[0]; k++) {
      sig = in_child(scene_drop, &DROPS[k], &code);
      CHECK(sig == SIGSEGV, "[%s] positions past their buffer, %s: 0.1.94 faults (signal %d)",
            VARIANT, DROPS[k].name, sig);
   }
   for (k = 0; k < sizeof XSCENE / sizeof XSCENE[0]; k++) {
      sig = in_child(XSCENE[k], NULL, &code);
      CHECK(sig == SIGSEGV, "[%s] %s: 0.1.94 faults (signal %d)", VARIANT, XNAME[k], sig);
   }
#elif defined(VARIANT_NOFLUSH)
   /* the guard without its FLUSH_CURRENT: the gather must copy a stale colour */
   xfail = 1;
   sig = in_child(scene_flush, NULL, &code);
   xfail = 0;
   CHECK(sig == 0 && code != 0, "[%s] without the guard's flush the gather copies the STALE "
         "current colour (child exit %d, signal %d)", VARIANT, code, sig);
#endif
   printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
   return fails ? 1 : 0;
}
