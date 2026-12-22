/* icd_compact2_real.c - driven by tests/python/test_icd_compact2_real_mesa.py
 *
 * Proves the voodoo-cleanroom ICD 0.1.105 candidate RETROGL_COMPACT2 (fork
 * retro3dfx-gl, branch retro3dfx-0105-compact2, src/mesa/tnl/t_array_api.c)
 * hands Mesa's pipeline EXACTLY the draws ICD 0.1.104's compaction does, by
 * running the TRUE code of both side by side. The python side extracts the
 * whole RETROGL_TNL_COMPACT region (tnl_compact_mode .. the end of
 * tnl_compact_drawelements) VERBATIM from both refs with `git show` and
 * compiles three translation units natively against the fork's own Mesa
 * headers:
 *
 *   base_*  0.1.104's region (372aa8a, retro3dfx-0104);
 *   cand_*  the candidate's region, RETROGL_COMPACT2 on (as a driver that
 *           never sets tnl_compact2_mode, or one that sets it to 1);
 *   coff_*  the candidate's region with tnl_compact2_mode = 0
 *           (RETROGL_COMPACT2=0: 0.1.104's code by construction).
 *
 * Each variant owns its scratch (the region's static tnlc) and its own
 * GLcontext, set up identically before every draw. This program supplies
 * _mesa_malloc / _mesa_free / _mesa_memcpy and Mesa's _tnl_draw_range_elements:
 *
 *   - _tnl_draw_range_elements records EVERYTHING it is handed: the mode,
 *     nverts, the index count, every element, the reuse-key arguments (pos -
 *     NULL, or whether it is the live position array and its fields; first;
 *     src's nverts entries), and for every one of the 15 conventional arrays
 *     its fields (Size, Type, Stride, StrideB, Enabled, Normalized, BufferObj,
 *     _MaxElement, Flags; the pointer of a disabled one) and, for an enabled
 *     one, the bytes of each of its nverts elements as the pipeline reads them;
 *   - the allocator records every malloc (its size) and free (which block) in
 *     the same stream, can fail the Nth malloc of a variant, and never really
 *     frees within a scenario: a freed block is filled with a canary (and
 *     poisoned under AddressSanitizer) and kept, so a write into freed scratch
 *     shows, and a double or a wild free is counted;
 *   - after each draw the stream also gets the answer (drew / declined), the
 *     eight counters (tnl_compact_n[5], idx, uniq, range), the scratch sizes,
 *     and whether every array's every field is what it was before the draw.
 *
 * Every draw's stream of the candidate (and of the candidate with
 * RETROGL_COMPACT2=0) must equal 0.1.104's BYTE FOR BYTE. The draws are
 * randomized from a fixed seed: counts from 1 to past the vertex-buffer
 * size; dense-from-0, dense-offset, sparse, duplicated, sorted, reversed,
 * mesh and surface-subset index lists; every primitive mode; every element
 * size and type (the 4/8/12/16-byte inline copies and the memcpy default) and
 * an unknown type; interleaved, separate and stride-0 arrays, 1 to all 15;
 * arrays in buffer objects; a locked range, a vertex program, the compaction
 * off, no position array, an empty list; the generation counter set near its
 * wrap; and failing mallocs - at random, and swept over every allocation of
 * fixed scenarios. Fixed scenarios add DOOM 3's vertex layout (60-byte
 * interleaved vertices - position, st, normal, two tangents, colour - beside a
 * separate 12-byte light vector, and 16-byte shadow-volume positions; client
 * memory and buffer objects; from 0 and from a base), the map growing every
 * way (an index past it first, in the middle and last, numbered and not; its
 * last entry; a generation wrap at the restart; other modes; past 4M; the
 * restart's grow failing at either block), empty and one-index draws cold and
 * warm, every primitive mode past the vertex-buffer size (1000, 50, 7: not
 * multiples of 3), every subset of the 14 arrays beside the position at every
 * element size from 1 to 32 bytes, and an unknown array type at each of the 15
 * places. Before and after each draw ALL of ctx->Array is snapshotted (every
 * client array, the generic attribute arrays, the scalars) and must be
 * unchanged. Coverage of every path is counted and required.
 *
 * The candidate's own counters (tnl_compact2_n[5]: gathers drawn from the one
 * pass's numbering, gathers numbered chunk by chunk, passes run again after the
 * map grew, draws the one pass numbered that then went to Mesa's range path or a
 * REBASE, and those draws' indices) are not in the stream - they do not exist in
 * 0.1.104 - so each draw's five deltas are checked against a model
 * (count_model): from the draw, the candidate's scratch sizes before it, its map
 * size after it and 0.1.104's path counters.
 *
 * Usage: icd_compact2_real [scenarios [seed [stop]]]. Prints "ok"/"FAIL" lines and
 * "PASSED: 0 failure(s) in N check(s)"; exits non-zero on any failure. "stop" ends
 * the run at the first draw that differs, or whose counts are off the model (the
 * python side's mutation checks). A
 * fault - a read or write outside a block, a heap glibc finds broken - ends the
 * run with a FAIL line naming the variant, scenario and draw (exit 3); under
 * AddressSanitizer its own report does that instead.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <signal.h>
#include <unistd.h>
#include "glheader.h"
#include "imports.h"
#include "mtypes.h"

#if defined(__SANITIZE_ADDRESS__)
#include <sanitizer/asan_interface.h>
#define POISON(p, n) ASAN_POISON_MEMORY_REGION((p), (n))
#define UNPOISON(p, n) ASAN_UNPOISON_MEMORY_REGION((p), (n))
#else
#define POISON(p, n) ((void) 0)
#define UNPOISON(p, n) ((void) 0)
#endif

#define NA 15                      /* the conventional arrays (tnlc_arrays' order) */

#define DECL(P)                                                               \
   GLboolean P##_compact(GLcontext *, GLenum, GLsizei, const GLuint *);       \
   void P##_modes(int, int);                                                  \
   void P##_release(void);                                                    \
   void P##_counters(unsigned long long *);                                   \
   void P##_counters2(unsigned long long *);                                  \
   void P##_setgen(unsigned);                                                 \
   unsigned P##_getgen(void);                                                 \
   void P##_scratch(unsigned *);
DECL(base)
DECL(cand)
DECL(coff)

/* ---------------------------------------------------------------------------
 * a byte stream with record boundaries (for naming the first difference)
 * ------------------------------------------------------------------------- */
struct log {
   unsigned char *b;
   size_t n, cap;
   size_t *rec;         /* the offset where each record starts */
   char *tag;
   size_t nrec, reccap;
};

static void
lput(struct log *L, const void *p, size_t n)
{
   if (L->n + n > L->cap) {
      L->cap = (L->n + n) * 2 + 65536;
      L->b = (unsigned char *) realloc(L->b, L->cap);
      if (!L->b) {
         fprintf(stderr, "harness: out of host memory\n");
         exit(2);
      }
   }
   memcpy(L->b + L->n, p, n);
   L->n += n;
}

static void
lrec(struct log *L, char tag)
{
   if (L->nrec == L->reccap) {
      L->reccap = L->reccap * 2 + 1024;
      L->rec = (size_t *) realloc(L->rec, L->reccap * sizeof *L->rec);
      L->tag = (char *) realloc(L->tag, L->reccap);
      if (!L->rec || !L->tag)
         exit(2);
   }
   L->rec[L->nrec] = L->n;
   L->tag[L->nrec] = tag;
   L->nrec++;
   lput(L, &tag, 1);
}

static void
lu32(struct log *L, unsigned long v)
{
   uint32_t x = (uint32_t) v;
   lput(L, &x, 4);
}

static void
lu64(struct log *L, unsigned long long v)
{
   uint64_t x = (uint64_t) v;
   lput(L, &x, 8);
}

/* ---------------------------------------------------------------------------
 * the variants
 * ------------------------------------------------------------------------- */
struct variant {
   const char *name;
   GLboolean (*compact)(GLcontext *, GLenum, GLsizei, const GLuint *);
   void (*modes)(int, int);
   void (*release)(void);
   void (*counters)(unsigned long long *);
   void (*counters2)(unsigned long long *);
   void (*setgen)(unsigned);
   unsigned (*getgen)(void);
   void (*scratch)(unsigned *);
   int compact2;              /* tnl_compact2_mode it runs with (-1: never set) */
   GLcontext *ctx;
   struct gl_buffer_object nullbo;
   struct log log;
   long fail_at;              /* fail this allocation of the scenario (-1: none) */
   long nalloc;               /* allocations asked for this scenario */
   long injected;             /* failures injected, in all */
   long wraps;                /* generation wraps seen */
   int calls;                 /* draw calls in the current draw */
};

#define V(P, C) { #P, P##_compact, P##_modes, P##_release, P##_counters, P##_counters2,  \
                  P##_setgen, P##_getgen, P##_scratch, C, NULL, { 0 }, { 0 }, -1, 0, 0, 0, 0 }
static struct variant vars[3] = { V(base, -1), V(cand, -1), V(coff, 0) };
#define NV_ 3
static struct variant *cur;
static int fails;
static int check_lines;

#define CHECK(cond, ...) do { check_lines++;                                    \
                              if (cond) { printf("ok   "); } else { printf("FAIL "); fails++; } \
                              printf(__VA_ARGS__); printf("\n"); fflush(stdout); } while (0)

/* ---------------------------------------------------------------------------
 * the allocator: logs every call, one injectable failure per scenario and
 * variant, a quarantine instead of free() within a scenario
 * ------------------------------------------------------------------------- */
#define NBLK 200000
#define CANARY 0xA5
static struct blk { unsigned char *p; size_t n; int freed; long id; struct variant *own; } blk[NBLK];
static int nblk;
static long double_frees, wild_frees, host_allocs;

void *
_mesa_malloc(size_t n)
{
   struct variant *v = cur;
   unsigned char *p;
   long id = v ? v->nalloc++ : -1;
   if (v) {
      lrec(&v->log, 'A');
      lu64(&v->log, (unsigned long long) n);
      if (v->fail_at == id) {
         v->injected++;
         lrec(&v->log, 'X');
         return NULL;
      }
   }
   p = (unsigned char *) malloc(n ? n : 1);
   if (!p || nblk == NBLK) {
      fprintf(stderr, "harness: out of host memory or block slots\n");
      exit(2);
   }
   host_allocs++;
   blk[nblk].p = p;
   blk[nblk].n = n;
   blk[nblk].freed = 0;
   blk[nblk].id = id;
   blk[nblk].own = v;
   nblk++;
   return p;
}

void
_mesa_free(void *q)
{
   int i;
   if (!q)
      return;
   for (i = nblk - 1; i >= 0; i--)
      if (blk[i].p == q)
         break;
   if (i < 0) {
      wild_frees++;
      return;
   }
   if (blk[i].freed) {
      double_frees++;
      return;
   }
   blk[i].freed = 1;
   memset(blk[i].p, CANARY, blk[i].n);
   POISON(blk[i].p, blk[i].n);
   if (cur) {
      lrec(&cur->log, 'F');
      lu32(&cur->log, (unsigned long) blk[i].id);
   }
}

void *
_mesa_memcpy(void *d, const void *s, size_t n)
{
   return memcpy(d, s, n);
}

/* end of a scenario: every block freed, no canary disturbed; then really freed */
static void
quarantine_end(long *leaked, long *disturbed)
{
   int i;
   size_t j;
   for (i = 0; i < nblk; i++) {
      if (!blk[i].freed) {
         (*leaked)++;
         free(blk[i].p);
         continue;
      }
      UNPOISON(blk[i].p, blk[i].n);
      for (j = 0; j < blk[i].n; j++)
         if (blk[i].p[j] != CANARY) {
            (*disturbed)++;
            break;
         }
      free(blk[i].p);
   }
   nblk = 0;
}

/* ---------------------------------------------------------------------------
 * what the pipeline is handed
 * ------------------------------------------------------------------------- */
static GLuint
tsize(GLenum t)
{
   switch (t) {
   case GL_BYTE: case GL_UNSIGNED_BYTE: return 1;
   case GL_SHORT: case GL_UNSIGNED_SHORT: return 2;
   case GL_INT: case GL_UNSIGNED_INT: case GL_FLOAT: return 4;
   case GL_DOUBLE: return 8;
   default: return 0;
   }
}

static GLuint
conv_arrays(GLcontext *c, struct gl_client_array **a)
{
   GLuint n = 0, i;
   a[n++] = &c->Array.Vertex;
   a[n++] = &c->Array.Normal;
   a[n++] = &c->Array.Color;
   a[n++] = &c->Array.SecondaryColor;
   a[n++] = &c->Array.FogCoord;
   a[n++] = &c->Array.Index;
   a[n++] = &c->Array.EdgeFlag;
   for (i = 0; i < MAX_TEXTURE_COORD_UNITS; i++)
      a[n++] = &c->Array.TexCoord[i];
   return n;
}

#define NVBO 3
static struct gl_buffer_object vbos[NVBO];

static unsigned long
bo_id(const GLcontext *c, const struct gl_buffer_object *b)
{
   int i;
   if (!b)
      return 0xFFFFFFF0u;
   if (b == c->Array.NullBufferObj)
      return 0;
   for (i = 0; i < NVBO; i++)
      if (b == &vbos[i])
         return (unsigned long) i + 1;
   return 0xFFFFFFF1u;        /* a buffer object nobody made */
}

static void
lfields(struct log *L, const GLcontext *c, const struct gl_client_array *x, int ptr)
{
   lu32(L, (unsigned long) x->Size);
   lu32(L, (unsigned long) x->Type);
   lu32(L, (unsigned long) x->Stride);
   lu32(L, (unsigned long) x->StrideB);
   lu32(L, (unsigned long) x->Enabled);
   lu32(L, (unsigned long) x->Normalized);
   lu32(L, bo_id(c, x->BufferObj));
   lu32(L, (unsigned long) x->_MaxElement);
   lu32(L, (unsigned long) x->Flags);
   if (ptr)
      lu64(L, (unsigned long long) (uintptr_t) x->Ptr);
}

/* coverage, counted from 0.1.104's calls */
static struct {
   unsigned long declined, zerobased, rebased, gather1, gatherN, chunks, calls;
   unsigned long mode[10], esz[33], stride0, vbo_rebase, vbo_gather, interleaved_gather;
   unsigned long injected_draws;
   /* the candidate's own counts (tnl_compact2_n), summed over every draw */
   unsigned long long numbered, chunked, restarts, thrown, thrown_idx;
   unsigned long sum_bad, off_bad;  /* numbered + chunked != gathered; counted while off */
   /* each draw's five tnl_compact2_n deltas against the model (count_model):
    * draws that disagreed; numbered draws that went to Mesa's range path / a
    * REBASE (counted); range-path / rebased draws the pass did not number, and
    * numbered draws declined after the guards (neither counted) */
   unsigned long model_bad, thrown_range, thrown_rebase, unnumbered_cheap, numbered_declined;
} cov;
static int classify;          /* the variant running is 0.1.104 */
static int draw_interleaved;

/* Mesa's indexed draw as the compaction calls it (0.1.94+ signature) */
void
_tnl_draw_range_elements(GLcontext *c, GLenum mode, GLuint max_index,
                         GLsizei index_count, GLuint *indices,
                         const struct gl_client_array *pos, GLuint first, const GLuint *src)
{
   struct variant *v = cur;
   struct log *L = &v->log;
   struct gl_client_array *a[NA + 1];
   GLuint na = conv_arrays(c, a), k;
   GLuint e;

   v->calls++;
   lrec(L, 'C');
   lu32(L, mode);
   lu32(L, max_index);
   lu32(L, (unsigned long) index_count);
   lput(L, indices, (size_t) index_count * sizeof(GLuint));
   if (!pos)
      lu32(L, 0);
   else {
      lu32(L, 1);
      lu32(L, pos == &c->Array.Vertex);
      lfields(L, c, pos, 1);
   }
   lu32(L, first);
   if (!src)
      lu32(L, 0);
   else {
      lu32(L, 1);
      lput(L, src, (size_t) max_index * sizeof(GLuint));
   }
   lrec(L, 'g');                 /* the rest of ctx->Array, as the pipeline would see it */
   for (k = 0; k < VERT_ATTRIB_MAX; k++)
      lfields(L, c, &c->Array.VertexAttrib[k], 1);
   lu32(L, (unsigned long) c->Array.ActiveTexture);
   lu32(L, c->Array.LockFirst);
   lu32(L, c->Array.LockCount);
   lu32(L, c->Array._Enabled);
   lu32(L, c->Array.NewState);
   lu32(L, c->Array._MaxElement);
   lu32(L, bo_id(c, c->Array.ArrayBufferObj));
   lu32(L, bo_id(c, c->Array.ElementArrayBufferObj));
   lu32(L, c->Array.NullBufferObj == &v->nullbo);
   for (k = 0; k < na; k++) {
      const struct gl_client_array *x = a[k];
      lrec(L, 'a');
      lu32(L, k);
      lfields(L, c, x, !x->Enabled);
      if (x->Enabled) {
         const GLubyte *base = ADD_POINTERS(x->BufferObj->Data, x->Ptr);
         const GLuint esz = (GLuint) x->Size * tsize(x->Type);
         for (e = 0; e < max_index; e++)
            lput(L, base + (size_t) e * (GLuint) x->StrideB, esz);
      }
   }
   if (classify) {
      cov.calls++;
      if (mode < 10)
         cov.mode[mode]++;
      if (pos == &c->Array.Vertex)
         cov.zerobased++;
      else if (!src)
         cov.rebased++;
      else
         cov.chunks++;
      for (k = 0; k < na; k++) {
         const struct gl_client_array *x = a[k];
         if (!x->Enabled || pos == &c->Array.Vertex)
            continue;
         if (src) {
            const GLuint esz = (GLuint) x->Size * tsize(x->Type);
            if (esz <= 32)
               cov.esz[esz]++;
         }
      }
   }
}

/* ---------------------------------------------------------------------------
 * the source vertices: one pool of distinct bytes every array points into
 * ------------------------------------------------------------------------- */
#define POOL (24u << 20)
#define NVMAX 40000u               /* largest index of an ordinary draw, + 1 */
#define MAXCOUNT 16384u
static unsigned char *pool;

static uint64_t rs;               /* the generator's state */
static uint64_t
rnd64(void)
{
   uint64_t z = (rs += 0x9E3779B97F4A7C15ull);
   z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
   z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
   return z ^ (z >> 31);
}
static GLuint
rnd(GLuint n)                     /* 0 .. n-1 (n > 0) */
{
   return (GLuint) (rnd64() % n);
}
static int
chance(GLuint pct)
{
   return rnd(100) < pct;
}

/* one array of a draw, before it is applied to a context */
struct aspec {
   GLuint enabled;
   GLint size;
   GLenum type;
   GLsizei stride, strideb;
   const GLubyte *ptr;           /* client pointer, or the offset in its buffer object */
   int bo;                       /* -1: client memory */
   GLboolean normalized;
   GLuint maxel, flags;
};

struct dspec {
   GLenum mode;
   GLsizei count;
   GLuint lim, lockcount;
   GLboolean vp;
   int compact;                  /* tnl_compact_mode for this draw */
   struct aspec a[NA];
   int interleaved;
   /* the rest of ctx->Array, which no compaction reads or may change: the
    * generic arrays and the scalars (garbage, the same for every variant) */
   struct aspec va[VERT_ATTRIB_MAX];
   GLint active_texture;
   GLuint lock_first, enabled_bits, newstate, maxel_all;
   int arraybo, elembo;          /* -1: the null buffer object */
};

static GLuint ind[MAXCOUNT + 16];
static struct dspec ds;

static const GLenum TYPES[8] = { GL_BYTE, GL_UNSIGNED_BYTE, GL_SHORT, GL_UNSIGNED_SHORT,
                                 GL_INT, GL_UNSIGNED_INT, GL_FLOAT, GL_DOUBLE };

static void
set_client(GLcontext *c, struct gl_client_array *x, const struct aspec *s)
{
   x->Size = s->size;
   x->Type = s->type;
   x->Stride = s->stride;
   x->StrideB = s->strideb;
   x->Ptr = s->ptr;
   x->Enabled = s->enabled;
   x->Normalized = s->normalized;
   x->BufferObj = s->bo < 0 ? c->Array.NullBufferObj : &vbos[s->bo];
   x->_MaxElement = s->maxel;
   x->Flags = s->flags;
}

static void
apply(GLcontext *c, const struct dspec *d)
{
   struct gl_client_array *a[NA + 1];
   GLuint na = conv_arrays(c, a), k;
   c->Const.MaxArrayLockSize = d->lim;
   c->Array.LockCount = d->lockcount;
   c->VertexProgram._Enabled = d->vp;
   for (k = 0; k < na; k++)
      set_client(c, a[k], &d->a[k]);
   for (k = 0; k < VERT_ATTRIB_MAX; k++)
      set_client(c, &c->Array.VertexAttrib[k], &d->va[k]);
   c->Array.ActiveTexture = d->active_texture;
   c->Array.LockFirst = d->lock_first;
   c->Array._Enabled = d->enabled_bits;
   c->Array.NewState = d->newstate;
   c->Array._MaxElement = d->maxel_all;
   c->Array.ArrayBufferObj = d->arraybo < 0 ? c->Array.NullBufferObj : &vbos[d->arraybo];
   c->Array.ElementArrayBufferObj = d->elembo < 0 ? c->Array.NullBufferObj : &vbos[d->elembo];
}

/* every field of ctx->Array - the 15 conventional arrays, the 16 generic ones
 * and the scalars - for "put back as it was" (field by field: a struct copy
 * need not copy padding) */
#define NSNAP (NA + VERT_ATTRIB_MAX)
struct asnap { GLint size; GLenum type; GLsizei stride, strideb; const GLubyte *ptr;
               GLuint enabled; GLboolean norm; struct gl_buffer_object *bo; GLuint maxel, flags; };
struct snap {
   struct asnap a[NSNAP];
   GLint active;
   GLuint lockfirst, lockcount, enabled, newstate, maxel;
   struct gl_buffer_object *nullbo, *arraybo, *elembo;
};
static void
take1(struct asnap *s, const struct gl_client_array *x)
{
   s->size = x->Size;
   s->type = x->Type;
   s->stride = x->Stride;
   s->strideb = x->StrideB;
   s->ptr = x->Ptr;
   s->enabled = x->Enabled;
   s->norm = x->Normalized;
   s->bo = x->BufferObj;
   s->maxel = x->_MaxElement;
   s->flags = x->Flags;
}
static void
take(const GLcontext *c, struct snap *s)
{
   struct gl_client_array *a[NA + 1];
   GLuint na = conv_arrays((GLcontext *) c, a), k;
   memset(s, 0, sizeof *s);
   for (k = 0; k < na; k++)
      take1(&s->a[k], a[k]);
   for (k = 0; k < VERT_ATTRIB_MAX; k++)
      take1(&s->a[NA + k], &c->Array.VertexAttrib[k]);
   s->active = c->Array.ActiveTexture;
   s->lockfirst = c->Array.LockFirst;
   s->lockcount = c->Array.LockCount;
   s->enabled = c->Array._Enabled;
   s->newstate = c->Array.NewState;
   s->maxel = c->Array._MaxElement;
   s->nullbo = c->Array.NullBufferObj;
   s->arraybo = c->Array.ArrayBufferObj;
   s->elembo = c->Array.ElementArrayBufferObj;
}
static int
same(const struct snap *x, const struct snap *y)
{
   GLuint k;
   for (k = 0; k < NSNAP; k++) {
      const struct asnap *p = &x->a[k], *q = &y->a[k];
      if (p->size != q->size || p->type != q->type || p->stride != q->stride
          || p->strideb != q->strideb || p->ptr != q->ptr
          || p->enabled != q->enabled || p->norm != q->norm || p->bo != q->bo
          || p->maxel != q->maxel || p->flags != q->flags)
         return 0;
   }
   return x->active == y->active && x->lockfirst == y->lockfirst
          && x->lockcount == y->lockcount && x->enabled == y->enabled
          && x->newstate == y->newstate && x->maxel == y->maxel && x->nullbo == y->nullbo
          && x->arraybo == y->arraybo && x->elembo == y->elembo;
}

/* the array of position `k` in a client pool region or a buffer object; the
 * caller has made sure every index below NVMAX stays in the pool */
static void
place(struct aspec *s, size_t off)
{
   if (chance(25)) {
      /* in a buffer object: Ptr is the offset from its Data */
      int b = (int) rnd(NVBO);
      const size_t data = (size_t) (vbos[b].Data - pool);
      if (off >= data) {
         s->bo = b;
         s->ptr = (const GLubyte *) (uintptr_t) (off - data);
         return;
      }
   }
   s->bo = -1;
   s->ptr = pool + off;
}

/* the arrays of one draw (big_index: an index may be past the pool - every
 * enabled array then reads one current value, stride 0) */
static const GLenum UNKNOWN_TYPES[3] = { 0x140B /* GL_HALF_FLOAT_ARB */, 0x1407 /* GL_2_BYTES */,
                                         0x1409 /* GL_4_BYTES */ };
static void
gen_arrays(struct dspec *d, int big_index)
{
   GLuint k, ne, want, order[NA], il = 0;
   const GLuint layout = rnd(10);       /* 0-3 interleaved, 4-8 separate, 9 mixed */
   size_t o = 0, stride_il, base_il;
   int inv[NA];
   memset(d->a, 0, sizeof d->a);
   for (k = 0; k < VERT_ATTRIB_MAX; k++) {
      struct aspec *s = &d->va[k];
      /* a generic array (read only with a vertex program, which no compaction
       * runs under): fields nobody may change, enabled or not */
      s->size = (GLint) rnd(5);
      s->type = (GLenum) (0x1400 + rnd(16));
      s->stride = (GLsizei) rnd(64);
      s->strideb = (GLsizei) rnd(64);
      s->ptr = (const GLubyte *) (uintptr_t) (0x10000u + rnd(1u << 20));
      s->bo = chance(10) ? (int) rnd(NVBO) : -1;
      s->normalized = (GLboolean) rnd(2);
      s->maxel = rnd(1u << 16);
      s->flags = rnd(256);
      s->enabled = chance(20) ? 1u << (16 + k % 16) : 0;
   }
   d->active_texture = (GLint) rnd(8);
   d->lock_first = rnd(100);
   d->enabled_bits = (GLuint) rnd64();
   d->newstate = (GLuint) rnd64();
   d->maxel_all = rnd(1u << 20);
   d->arraybo = chance(30) ? (int) rnd(NVBO) : -1;
   d->elembo = chance(30) ? (int) rnd(NVBO) : -1;
   for (k = 0; k < NA; k++) {
      struct aspec *s = &d->a[k];
      /* a disabled array: fields nobody may change, a pointer nobody may read */
      s->size = (GLint) rnd(5);
      s->type = chance(50) ? TYPES[rnd(8)] : (GLenum) (0x1400 + rnd(16));
      s->stride = (GLsizei) rnd(64);
      s->strideb = (GLsizei) rnd(64);
      s->ptr = (const GLubyte *) (uintptr_t) (0x10000u + rnd(1u << 20));
      s->bo = chance(10) ? (int) rnd(NVBO) : -1;
      s->normalized = (GLboolean) rnd(2);
      s->maxel = rnd(1u << 16);
      s->flags = rnd(256);
      s->enabled = 0;
      inv[k] = 0;
   }
   /* which arrays: 1 to all 15, the position nearly always */
   want = chance(15) ? NA : 1 + rnd(chance(50) ? 4 : NA);
   for (k = 0; k < NA; k++)
      order[k] = k;
   for (k = NA - 1; k > 0; k--) {
      GLuint j = rnd(k + 1), t = order[k];
      order[k] = order[j];
      order[j] = t;
   }
   d->a[0].enabled = chance(98) ? 1u : 0u;
   ne = d->a[0].enabled ? 1 : 0;
   for (k = 0; k < NA && ne < want; k++)
      if (order[k] != 0) {
         d->a[order[k]].enabled = 1u << order[k];
         ne++;
      }
   /* sizes and types: every element size 1..32 bytes */
   for (k = 0; k < NA; k++) {
      struct aspec *s = &d->a[k];
      if (!s->enabled)
         continue;
      s->size = 1 + (GLint) rnd(4);
      s->type = TYPES[rnd(8)];
      if (k == 0 && chance(60)) {
         s->size = 3 + (GLint) rnd(2);
         s->type = GL_FLOAT;
      }
      s->normalized = (GLboolean) rnd(2);
   }
   if (chance(3)) {                      /* a type the compaction cannot size */
      k = rnd(NA);
      if (d->a[k].enabled)
         d->a[k].type = UNKNOWN_TYPES[rnd(3)];
   }
   /* which arrays share one interleaved vertex */
   for (k = 0; k < NA; k++) {
      struct aspec *s = &d->a[k];
      GLuint esz;
      if (!s->enabled)
         continue;
      if (!(layout <= 3 || (layout == 9 && chance(50))))
         continue;
      esz = (GLuint) s->size * (tsize(s->type) ? tsize(s->type) : 4);
      if (o + esz > 232)
         continue;                       /* this one separate */
      inv[k] = 1;
      s->strideb = (GLsizei) o;          /* its offset in the vertex, for now */
      o += esz + (chance(30) ? rnd(5) : 0);
      il++;
   }
   stride_il = o + (chance(40) ? rnd(9) : 0);
   if (stride_il == 0)
      stride_il = 4;
   base_il = rnd(2u << 20);
   d->interleaved = il >= 2;
   for (k = 0; k < NA; k++) {
      struct aspec *s = &d->a[k];
      GLuint esz;
      if (!s->enabled)
         continue;
      esz = (GLuint) s->size * (tsize(s->type) ? tsize(s->type) : 4);
      if (inv[k]) {
         const size_t off = (size_t) s->strideb;
         s->strideb = (GLsizei) stride_il;
         s->stride = (GLsizei) stride_il;
         place(s, base_il + off);
      }
      else {
         s->strideb = (GLsizei) (esz + (chance(25) ? rnd(13) : 0));
         s->stride = chance(50) ? 0 : s->strideb;
         place(s, (size_t) rnd(2u << 20));
      }
   }
   /* stride 0: an array that reads one current value (the vertex-buffer
    * guard's switch); every array when an index may be past the pool */
   for (k = 0; k < NA; k++) {
      struct aspec *s = &d->a[k];
      if (!s->enabled)
         continue;
      if (big_index || (k && chance(8))) {
         s->strideb = 0;
         s->stride = 0;
      }
   }
}

/* ---------------------------------------------------------------------------
 * the index lists
 * ------------------------------------------------------------------------- */
enum { P_DENSE0, P_DENSEOFF, P_SPARSE, P_DUP, P_SORTED, P_REVERSED, P_MESH, P_SUBSET, P_SAW,
       P_N };
static GLuint sub[8192];

static GLuint
min_u(GLuint a, GLuint b)
{
   return a < b ? a : b;
}

static void
gen_ind(GLuint *out, GLuint count, GLuint lim, GLuint pat)
{
   GLuint i, U, B, R, k, W, H;
   switch (pat) {
   case P_DENSE0:        /* [0, U): Mesa's own range path, or a rebase from 0 */
      U = 1 + rnd(min_u(lim, count));
      for (i = 0; i < count; i++)
         out[i] = rnd(U);
      if (chance(70))
         out[rnd(count)] = U - 1;
      break;
   case P_DENSEOFF:      /* [B, B + U): a rebase when U fits a vertex buffer */
      U = 1 + rnd(chance(80) ? lim : 3 * lim);
      if (U > NVMAX - 1)
         U = NVMAX - 1;
      B = rnd(NVMAX - U);
      for (i = 0; i < count; i++)
         out[i] = B + rnd(U);
      break;
   case P_SPARSE:        /* U vertices scattered over R: a gather */
      R = 2 + rnd(NVMAX - 2);
      B = rnd(NVMAX - R);
      U = 1 + rnd(chance(70) ? min_u(lim, 8192) : 8192);
      if (U > R)
         U = R;
      for (k = 0; k < U; k++)
         sub[k] = B + rnd(R);
      for (i = 0; i < count; i++)
         out[i] = sub[rnd(U)];
      break;
   case P_DUP:           /* a few vertices, many times */
      U = 1 + rnd(8);
      for (k = 0; k < U; k++)
         sub[k] = rnd(NVMAX);
      for (i = 0; i < count; i++)
         out[i] = sub[rnd(U)];
      break;
   case P_SORTED:        /* rising, each vertex k times */
      k = 1 + rnd(3);
      B = rnd(NVMAX - count / k - 1);
      for (i = 0; i < count; i++)
         out[i] = B + i / k;
      break;
   case P_REVERSED:      /* falling */
      k = 1 + rnd(3);
      B = rnd(NVMAX - count / k - 1);
      for (i = 0; i < count; i++)
         out[i] = B + (count - 1 - i) / k;
      break;
   case P_MESH: {        /* a grid's triangles, row by row */
      GLuint need, j = 0;
      W = 2 + rnd(96);
      need = (count / (6 * (W - 1)) + 3) * W + 2;
      B = rnd(NVMAX - need);
      for (i = 0; i < count; i++) {
         static const GLuint corner[6][2] = { {0, 0}, {0, 1}, {1, 0}, {0, 1}, {1, 1}, {1, 0} };
         const GLuint q = j / 6, r = q / (W - 1), c = q % (W - 1), t = j % 6;
         out[i] = B + (r + corner[t][0]) * W + c + corner[t][1];
         j++;
      }
      break;
   }
   case P_SUBSET:        /* DOOM 3's case: random triangles of one big surface */
      W = 8 + rnd(120);
      H = 8 + rnd(120);
      if (W * H > NVMAX - 2)
         H = (NVMAX - 2) / W;
      B = rnd(NVMAX - W * H - 1);
      for (i = 0; i < count; i += 3) {
         const GLuint r = rnd(H - 1), c = rnd(W - 1), v = B + r * W + c;
         const GLuint tri[2][3] = { { v, v + 1, v + W }, { v + 1, v + W + 1, v + W } };
         const GLuint *t = tri[rnd(2)];
         for (k = 0; k < 3 && i + k < count; k++)
            out[i + k] = t[k];
      }
      break;
   default:              /* a saw tooth */
      R = 1 + rnd(500);
      k = 1 + rnd(7);
      B = rnd(NVMAX - R * k - 1);
      for (i = 0; i < count; i++)
         out[i] = B + (i % R) * k;
      break;
   }
}

static GLuint
gen_count(GLuint lim)
{
   const GLuint r = rnd(100);
   if (r < 3)
      return 1 + rnd(3);
   if (r < 40)
      return 1 + rnd(300);
   if (r < 75)
      return 1 + rnd(lim + 300);         /* around the vertex-buffer size */
   if (r < 93)
      return min_u(MAXCOUNT, lim + rnd(3 * lim + 1));   /* past it: chunks */
   return 1 + rnd(MAXCOUNT);
}

static GLuint
gen_lim(void)
{
   const GLuint r = rnd(100);
   if (r < 62)
      return 3000;                        /* MAX_ARRAY_LOCK_SIZE, the driver's value */
   if (r < 70)
      return 300;
   if (r < 76)
      return 96;
   if (r < 81)
      return 33;
   if (r < 86)
      return 999;
   if (r < 93)
      return 1000;                        /* not a multiple of 3: the last whole */
   return 50;                             /* triangle ends before it */
}

static void
gen_draw(struct dspec *d, GLuint lim)
{
   d->lim = lim;
   d->mode = chance(50) ? GL_TRIANGLES : rnd(10);
   d->count = (GLsizei) gen_count(lim);
   d->lockcount = chance(2) ? 1 + rnd(100) : 0;
   d->vp = (GLboolean) chance(2);
   d->compact = chance(2) ? 0 : (chance(50) ? 1 : -1);   /* -1: never set (on) */
   if (chance(1))
      d->count = chance(50) ? 0 : -1 - (GLsizei) rnd(5);
   gen_arrays(d, 0);
   if (d->count > 0)
      gen_ind(ind, (GLuint) d->count, lim, rnd(P_N));
}

/* ---------------------------------------------------------------------------
 * running a draw through every variant, and comparing
 * ------------------------------------------------------------------------- */
static unsigned long draws_run, mism[NV_], unrestored[NV_], mism_shown;
static int stop_early;
static long cur_scen, cur_draw;
static const char *cur_what;

/* a fault ends the run as a failure that says where: a dead process prints no
 * FAIL line of its own (a restarted pass numbering past its scratch dies so).
 * Only what a signal handler may call: no stdio. */
#if !defined(__SANITIZE_ADDRESS__)
static size_t
fault_put(char *b, size_t at, size_t cap, const char *s)
{
   while (s && *s && at + 1 < cap)
      b[at++] = *s++;
   return at;
}

static size_t
fault_num(char *b, size_t at, size_t cap, long v)
{
   char d[24];
   int n = 0;
   unsigned long u = v < 0 ? 0ul - (unsigned long) v : (unsigned long) v;
   if (v < 0 && at + 1 < cap)
      b[at++] = '-';
   do {
      d[n++] = (char) ('0' + u % 10);
      u /= 10;
   } while (u);
   while (n && at + 1 < cap)
      b[at++] = d[--n];
   return at;
}

static void
on_fault(int sig)
{
   char b[512];
   size_t n = 0;
   n = fault_put(b, n, sizeof b, "FAIL the run died of signal ");
   n = fault_num(b, n, sizeof b, sig);
   n = fault_put(b, n, sizeof b, " in ");
   n = fault_put(b, n, sizeof b, cur ? cur->name : "the harness");
   n = fault_put(b, n, sizeof b, " - scenario ");
   n = fault_num(b, n, sizeof b, cur_scen);
   n = fault_put(b, n, sizeof b, " (");
   n = fault_put(b, n, sizeof b, cur_what ? cur_what : "setting up");
   n = fault_put(b, n, sizeof b, ") draw ");
   n = fault_num(b, n, sizeof b, cur_draw);
   n = fault_put(b, n, sizeof b, ": a read or write outside a block, or a broken heap\n");
   if (write(1, b, n) < 0)
      _exit(4);
   _exit(3);
}
#endif

static void
explain(const struct variant *a, const struct variant *b)
{
   size_t n = a->log.n < b->log.n ? a->log.n : b->log.n, off = 0, r;
   while (off < n && a->log.b[off] == b->log.b[off])
      off++;
   for (r = 0; r + 1 < a->log.nrec && a->log.rec[r + 1] <= off; r++)
      ;
   printf("     %s: scenario %ld (%s) draw %ld - mode %u, count %d, lim %u, compact %d: "
          "%s's stream (%lu bytes) differs from %s's (%lu bytes) at byte %lu, in record %lu "
          "'%c' (%lu bytes into it)\n",
          b->name, cur_scen, cur_what, cur_draw, (unsigned) ds.mode, (int) ds.count, ds.lim,
          ds.compact, b->name, (unsigned long) b->log.n, a->name, (unsigned long) a->log.n,
          (unsigned long) off, (unsigned long) r, a->log.nrec ? a->log.tag[r] : '?',
          (unsigned long) (off - (a->log.nrec ? a->log.rec[r] : 0)));
}

static int base_gathered, base_calls;

/* what the last draw did, per variant (the fixed scenarios count their paths) */
static struct {
   GLboolean drew[NV_];
   int calls[NV_];
   unsigned long long dn[NV_][8];     /* counter deltas: n[0..4], idx, uniq, range */
   unsigned long long d2[NV_][5];     /* tnl_compact2_n deltas */
   long inj[NV_];                     /* malloc failures injected during the draw */
} last;

/* RETROGL_COMPACT2's own counts (tnl_compact2_n), draw by draw, from what the draw
 * was and what 0.1.104's counters (the same in both: the streams are compared) say
 * it did. The one pass runs when the early-outs pass, and numbers the vertices when
 * the scratch already holds the list at the draw's start (n <= eltsize, n <=
 * srcsize) and a one-chunk gather could draw from it (any mode but GL_TRIANGLES, or
 * whole triangles under the vertex-buffer size). [0]/[1]: a gather drawn from that
 * numbering / numbered chunk by chunk; [2]: the pass stopped at an index past the map
 * and the map grew for the largest; [3]/[4]: a draw the pass numbered that then went
 * to Mesa's range path or a REBASE (the numbering thrown away), and its indices. A
 * numbered draw declined afterwards is counted nowhere. */
static unsigned long model_shown;
static void
count_model(const struct dspec *d, const GLuint *list, GLboolean drew,
            const unsigned long long *cnt0, const unsigned long long *cnt,
            const unsigned long long *k2a, const unsigned long long *k2b,
            const unsigned *sc0, const unsigned *sc1)
{
   const GLuint n = d->count > 0 ? (GLuint) d->count : 0;
   const int ran = d->compact != 0 && d->count > 0 && !d->vp && !d->lockcount
                   && d->a[0].enabled;
   const int numbered = ran && (d->mode != GL_TRIANGLES || n <= (d->lim / 3) * 3)
                        && n <= sc0[0] && n <= sc0[2];
   const unsigned long long ranged = cnt[0] - cnt0[0], rebased = cnt[1] - cnt0[1],
                            gathered = cnt[2] - cnt0[2];
   unsigned long long want[5], got[5];
   GLuint i, maxidx = 0;
   int k, bad = 0;
   for (i = 0; ran && i < n; i++)
      if (list[i] > maxidx)
         maxidx = list[i];
   want[0] = numbered ? gathered : 0;
   want[1] = numbered ? 0 : gathered;
   want[2] = ran && maxidx >= sc0[1] && sc1[1] > maxidx;
   want[3] = numbered ? ranged + rebased : 0;
   want[4] = want[3] * n;
   for (k = 0; k < 5; k++) {
      got[k] = k2b[k] - k2a[k];
      if (got[k] != want[k])
         bad = 1;
   }
   if (numbered && ranged)
      cov.thrown_range++;
   if (numbered && rebased)
      cov.thrown_rebase++;
   if (!numbered && (ranged || rebased))
      cov.unnumbered_cheap++;
   if (numbered && !drew)
      cov.numbered_declined++;
   cov.thrown += got[3];
   cov.thrown_idx += got[4];
   if (bad) {
      cov.model_bad++;
      if (model_shown++ < 8)
         printf("     tnl_compact2_n off the model at draw %lu (%s): mode %u count %d lim %u "
                "numbered %d, range path %llu rebased %llu gathered %llu: counted %llu %llu "
                "%llu %llu %llu, the model %llu %llu %llu %llu %llu\n", draws_run,
                cur_what ? cur_what : "random", (unsigned) d->mode, (int) d->count, d->lim,
                numbered, ranged, rebased, gathered, got[0], got[1], got[2], got[3], got[4],
                want[0], want[1], want[2], want[3], want[4]);
   }
}

static void
run_draw(const struct dspec *d, const GLuint *list)
{
   int vi;
   for (vi = 0; vi < NV_; vi++) {
      struct variant *v = &vars[vi];
      struct snap before, after;
      unsigned long long cnt[8], cnt0[8], k2a[5], k2b[5];
      unsigned sc[19], sc0[19];
      unsigned g0, g1, i;
      int ok;
      GLboolean drew;
      const long inj0 = v->injected;
      apply(v->ctx, d);
      v->counters(cnt0);
      v->counters2(k2a);
      v->modes(d->compact, v->compact2);
      v->scratch(sc0);              /* what the candidate's one pass decides from */
      take(v->ctx, &before);
      v->log.n = 0;
      v->log.nrec = 0;
      v->calls = 0;
      g0 = v->getgen();
      cur = v;
      classify = (vi == 0);
      drew = v->compact(v->ctx, d->mode, d->count, list);
      classify = 0;
      cur = NULL;
      g1 = v->getgen();
      if (g1 < g0)
         v->wraps++;
      take(v->ctx, &after);
      ok = same(&before, &after);
      if (!ok)
         unrestored[vi]++;
      lrec(&v->log, 'R');
      lu32(&v->log, drew);
      lu32(&v->log, (unsigned long) ok);
      v->counters(cnt);
      for (i = 0; i < 8; i++)
         lu64(&v->log, cnt[i]);
      v->scratch(sc);
      lrec(&v->log, 'Z');
      for (i = 0; i < 19; i++)
         lu32(&v->log, sc[i]);
      v->counters2(k2b);
      last.drew[vi] = drew;
      last.calls[vi] = v->calls;
      for (i = 0; i < 8; i++)
         last.dn[vi][i] = cnt[i] - cnt0[i];
      for (i = 0; i < 5; i++)
         last.d2[vi][i] = k2b[i] - k2a[i];
      last.inj[vi] = v->injected - inj0;
      if (vi == 1) {
         /* every gathered draw is either numbered by the one pass or chunk by chunk */
         cov.numbered += k2b[0] - k2a[0];
         cov.chunked += k2b[1] - k2a[1];
         cov.restarts += k2b[2] - k2a[2];
         if ((k2b[0] - k2a[0]) + (k2b[1] - k2a[1]) != cnt[2] - cnt0[2])
            cov.sum_bad++;
         count_model(d, list, drew, cnt0, cnt, k2a, k2b, sc0, sc);
      }
      if (vi == 2 && (k2b[0] || k2b[1] || k2b[2] || k2b[3] || k2b[4]))
         cov.off_bad++;      /* RETROGL_COMPACT2=0 never runs the candidate's passes */
      if (vi == 0) {
         base_calls = v->calls;
         base_gathered = drew && v->calls && cnt[2] != 0;
         if (!drew)
            cov.declined++;
      }
   }
   draws_run++;
   for (vi = 1; vi < NV_; vi++) {
      const struct variant *a = &vars[0], *b = &vars[vi];
      if (a->log.n != b->log.n || memcmp(a->log.b, b->log.b, a->log.n) != 0) {
         mism[vi]++;
         if (mism_shown++ < 8)
            explain(a, b);
      }
   }
   if (stop_early && (mism[1] || mism[2] || unrestored[1] || unrestored[2])) {
      printf("FAIL stopped at the first draw that differs from 0.1.104's (draw %lu, %s: "
             "candidate %lu, RETROGL_COMPACT2=0 %lu stream(s) differ; arrays left changed "
             "%lu/%lu)\n", draws_run, cur_what, mism[1], mism[2], unrestored[1],
             unrestored[2]);
      printf("FAILED: 1 failure(s) in 1 check(s)\n");
      exit(1);
   }
   if (stop_early && cov.model_bad) {
      printf("FAIL stopped at the first draw whose tnl_compact2_n counts are off the model "
             "(draw %lu, %s)\n", draws_run, cur_what ? cur_what : "random");
      printf("FAILED: 1 failure(s) in 1 check(s)\n");
      exit(1);
   }
}

/* coverage of a draw 0.1.104 compacted, from its calls and the draw's arrays */
static void
cover(const struct dspec *d, unsigned long long gathered_before, unsigned long long gathered_after)
{
   GLuint k;
   const int gathered = gathered_after != gathered_before;
   if (gathered) {
      if (base_calls > 1)
         cov.gatherN++;
      else
         cov.gather1++;
      if (d->interleaved)
         cov.interleaved_gather++;
   }
   for (k = 0; k < NA; k++) {
      if (!d->a[k].enabled)
         continue;
      if (gathered && d->a[k].strideb == 0)
         cov.stride0++;
      if (d->a[k].bo >= 0) {
         if (gathered)
            cov.vbo_gather++;
      }
   }
}

/* one scenario: draws sharing one scratch, from a fresh one */
static void
scenario(long s, uint64_t seed, long fail_at, int cand_mode, long *leaked, long *disturbed)
{
   GLuint lim, nd, dn, jump_at, vi;
   unsigned jump_val;
   rs = seed ^ (0x9E3779B97F4A7C15ull * (uint64_t) (s + 1));
   lim = gen_lim();
   nd = 1 + rnd(48);
   jump_at = chance(25) ? rnd(nd) : 0xFFFFFFFFu;
   jump_val = 0xFFFFFFFFu - rnd(6);
   for (vi = 0; vi < NV_; vi++) {
      vars[vi].fail_at = fail_at;
      vars[vi].nalloc = 0;
   }
   vars[1].compact2 = cand_mode;
   cur_scen = s;
   for (dn = 0; dn < nd; dn++) {
      unsigned long long c0[8], c1[8];
      long inj0 = vars[0].injected;
      if (dn == jump_at)
         for (vi = 0; vi < NV_; vi++)
            vars[vi].setgen(jump_val);
      gen_draw(&ds, lim);
      cur_draw = dn;
      vars[0].counters(c0);
      run_draw(&ds, ind);
      vars[0].counters(c1);
      if (c1[1] != c0[1]) {
         GLuint k;
         for (k = 0; k < NA; k++)
            if (ds.a[k].enabled && ds.a[k].bo >= 0)
               cov.vbo_rebase++;
      }
      cover(&ds, c0[2], c1[2]);
      if (vars[0].injected != inj0)
         cov.injected_draws++;
   }
   for (vi = 0; vi < NV_; vi++)
      vars[vi].release();
   quarantine_end(leaked, disturbed);
}

/* the 4M-vertex limit, an index at and past it, an index between it and the
 * map's size, and the largest GLuint (every array stride 0: one value each) */
static void
scenario_4m(long *leaked, long *disturbed)
{
   static const GLuint L1[] = { 0, 1, 2, 4194303, 5, 6 };          /* largest index 4M - 1 */
   static const GLuint L2[] = { 4194304, 0, 1 };                   /* 4M */
   static const GLuint L3[] = { 5000000, 1, 2 };                   /* past 4M, inside the map */
   static const GLuint L4[] = { 0xFFFFFFFFu, 0, 1 };
   static const GLuint L5[] = { 6291519, 0, 1 };                   /* the map's last entry */
   static const GLuint L6[] = { 0, 1, 2, 3, 4, 5, 6, 7, 8 };
   static const GLuint L7[] = { 4194303 };                          /* a rebase at 4M - 1 */
   static const struct { const GLuint *l; GLuint n; GLenum mode; } D[] = {
      { L1, 6, GL_TRIANGLES }, { L2, 3, GL_TRIANGLES }, { L3, 3, GL_TRIANGLES },
      { L4, 3, GL_TRIANGLES }, { L5, 3, GL_TRIANGLES }, { L6, 9, GL_TRIANGLES },
      { L7, 1, GL_POINTS }, { L3, 3, GL_TRIANGLE_STRIP },
   };
   GLuint i, vi;
   cur_what = "the 4M-vertex limit";
   cur_scen = -1;
   rs = 0x4D4D4D4Dull;
   for (vi = 0; vi < NV_; vi++) {
      vars[vi].fail_at = -1;
      vars[vi].nalloc = 0;
   }
   for (i = 0; i < sizeof D / sizeof D[0]; i++) {
      ds.lim = 3000;
      ds.mode = D[i].mode;
      ds.count = (GLsizei) D[i].n;
      ds.lockcount = 0;
      ds.vp = 0;
      ds.compact = 1;
      gen_arrays(&ds, 1);
      ds.a[0].enabled = 1;            /* the position, stride 0 like the rest */
      ds.a[0].type = GL_FLOAT;
      ds.a[0].size = 3;
      ds.a[0].stride = ds.a[0].strideb = 0;
      ds.a[0].bo = -1;
      ds.a[0].ptr = pool + 64;
      cur_draw = (long) i;
      run_draw(&ds, D[i].l);
   }
   for (vi = 0; vi < NV_; vi++)
      vars[vi].release();
   quarantine_end(leaked, disturbed);
}

/* the generation counter at its wrap. Stamps are compared with the live
 * generation, so a wrap must clear them: a stamp left from before it would
 * equal a generation after it and mark a vertex seen that this pass never
 * numbered. The draws are built so that happens unless the clear runs:
 *   0  a large gather grows every block (no later draw grows the map);
 *   1  the counter set to 0, a gather of set A: A's stamps are 1 and 2 (one
 *      pass in the candidate; the unique pass and the chunk in 0.1.104);
 *   2  the counter set two short of its wrap, a gather of set B;
 *   3  set A again - the pass here wraps the counter, to 1 and then 2;
 *   then every draw shape over A, B and fresh sets, the counter wrapping again */
static void
wrap_draw(GLuint d, GLenum mode, GLuint count, GLuint lo, GLuint span, GLuint step)
{
   GLuint i;
   ds.lim = 3000;
   ds.mode = mode;
   ds.count = (GLsizei) count;
   ds.lockcount = 0;
   ds.vp = 0;
   ds.compact = 1;
   gen_arrays(&ds, 0);
   ds.a[0].enabled = 1;
   ds.a[0].type = GL_FLOAT;
   ds.a[0].size = 3;
   ds.a[0].stride = ds.a[0].strideb = 12;
   ds.a[0].bo = -1;
   ds.a[0].ptr = pool + 4096;
   for (i = 0; i < count; i++)           /* a sparse set: lo + step * (0 .. span-1) */
      ind[i] = lo + step * ((i * 7 + d) % span);
   cur_draw = (long) d;
   run_draw(&ds, ind);
}

static void
scenario_wrap(long *leaked, long *disturbed)
{
   GLuint d, vi;
   cur_what = "the generation counter at its wrap";
   cur_scen = -2;
   rs = 0x57A9ull;
   for (vi = 0; vi < NV_; vi++) {
      vars[vi].fail_at = -1;
      vars[vi].nalloc = 0;
   }
   wrap_draw(0, GL_TRIANGLES, 3000, 0, 3000, 13);              /* grows everything */
   for (vi = 0; vi < NV_; vi++)
      vars[vi].setgen(0);
   wrap_draw(1, GL_TRIANGLES, 300, 20000, 211, 17);            /* set A */
   for (vi = 0; vi < NV_; vi++)
      vars[vi].setgen(0xFFFFFFFEu);
   wrap_draw(2, GL_TRIANGLES, 300, 5000, 199, 19);             /* set B */
   wrap_draw(3, GL_TRIANGLES, 300, 20000, 211, 17);            /* set A, across the wrap */
   for (d = 4; d < 40; d++) {
      if (d == 20)
         for (vi = 0; vi < NV_; vi++)
            vars[vi].setgen(0xFFFFFFFFu - (d % 3));
      wrap_draw(d, (d & 1) ? GL_TRIANGLES : (GLenum) (d % 10), 200 + 37 * (d % 9),
                (d % 3) == 0 ? 20000 : (d % 3) == 1 ? 5000 : 30000 + 100 * d,
                150 + d, (d % 3) == 0 ? 17 : (d % 3) == 1 ? 19 : 3);
   }
   for (vi = 0; vi < NV_; vi++)
      vars[vi].release();
   quarantine_end(leaked, disturbed);
}

/* ---------------------------------------------------------------------------
 * the fixed scenarios below: each starts from a fresh scratch, counts the
 * paths 0.1.104 took, and prints one check
 * ------------------------------------------------------------------------- */
static unsigned long
bad_now(void)
{
   return mism[1] + mism[2] + unrestored[0] + unrestored[1] + unrestored[2];
}

static void
fixed_begin(const char *what, long id, uint64_t seed)
{
   int vi;
   cur_what = what;
   cur_scen = id;
   rs = seed;
   for (vi = 0; vi < NV_; vi++) {
      vars[vi].fail_at = -1;
      vars[vi].nalloc = 0;
   }
}

static void
fixed_end(long *leaked, long *disturbed)
{
   int vi;
   for (vi = 0; vi < NV_; vi++)
      vars[vi].release();
   quarantine_end(leaked, disturbed);
}

/* a fixed draw: every array disabled (its fields garbage), the switches on */
static void
fixed_spec(struct dspec *d, GLenum mode, GLsizei count, GLuint lim)
{
   GLuint k;
   gen_arrays(d, 0);
   for (k = 0; k < NA; k++)
      d->a[k].enabled = 0;
   d->interleaved = 0;
   d->lim = lim;
   d->mode = mode;
   d->count = count;
   d->lockcount = 0;
   d->vp = 0;
   d->compact = 1;
}

/* an array's place: StrideB (and Stride) sb, at byte off of the pool - in
 * buffer object bo (its Data lies before off) or client memory (bo -1) */
static void
place_at(struct aspec *s, size_t off, int bo, GLsizei sb)
{
   s->stride = sb;
   s->strideb = sb;
   if (bo >= 0) {
      s->bo = bo;
      s->ptr = (const GLubyte *) (uintptr_t) (off - (size_t) (vbos[bo].Data - pool));
   }
   else {
      s->bo = -1;
      s->ptr = pool + off;
   }
}

/* array k on: size x type, placed */
static void
set_arr(struct dspec *d, GLuint k, GLint size, GLenum type, GLsizei sb, size_t off, int bo)
{
   struct aspec *s = &d->a[k];
   s->enabled = k ? 1u << k : 1u;
   s->size = size;
   s->type = type;
   s->normalized = GL_FALSE;
   place_at(s, off, bo, sb);
}

/* the way 0.1.104 took on the last draw: 0 declined, 1 Mesa's range path,
 * 2 rebased, 3 gathered in one chunk, 4 in several */
static int
base_path(void)
{
   if (!last.drew[0])
      return 0;
   if (last.dn[0][0])
      return 1;
   if (last.dn[0][1])
      return 2;
   return last.dn[0][4] > 1 ? 4 : 3;
}

static GLuint
mapsize_now(void)
{
   unsigned sc[19];
   vars[0].scratch(sc);
   return sc[1];
}

static GLuint L1[MAXCOUNT + 16], L2[MAXCOUNT + 16];

/* DOOM 3-like draws - its vertex LAYOUT, no code of the game: a 60-byte
 * interleaved vertex (the position, 3 floats, at 0; st, 2 floats, at 12; the
 * normal at 20 and two tangents at 32 and 44, 3 floats each; the colour, 4
 * bytes, at 56), in client memory or in a buffer object; a separate 12-byte
 * light vector per vertex; shadow volumes of 16-byte (x, y, z, w) positions,
 * two per model vertex. The lists are a model's grid of triangles - all of
 * them (a depth pass), the ones a light touches, shadow-volume sides and caps
 * - from 0 (a surface's own vertices) or from a base (a shared vertex
 * buffer), drawn again and again with other subsets as each light comes. */
enum { D3_DEPTH, D3_LIGHT, D3_FULL, D3_SHADOW, D3_N };

static GLuint
d3_tris(GLuint *out, GLuint W, GLuint H, GLuint base, GLuint pct)
{
   GLuint r, c, n = 0;
   for (r = 0; r + 1 < H; r++)
      for (c = 0; c + 1 < W; c++) {
         const GLuint v = base + r * W + c;
         if (pct < 100 && !chance(pct))
            continue;
         if (n + 6 > MAXCOUNT)
            return n;
         out[n++] = v;
         out[n++] = v + W;
         out[n++] = v + 1;
         out[n++] = v + 1;
         out[n++] = v + W;
         out[n++] = v + W + 1;
      }
   return n;
}

/* shadow vertex 2v is model vertex v, 2v + 1 the same vertex extruded */
static GLuint
d3_shadow(GLuint *out, GLuint W, GLuint H, GLuint base, GLuint pct, int caps)
{
   GLuint r, c, n = 0, k;
   for (r = 0; r + 1 < H; r++)
      for (c = 0; c + 1 < W; c++) {
         const GLuint v = r * W + c;
         const GLuint e[2][2] = { { v, v + 1 }, { v, v + W } };
         if (!chance(pct))
            continue;
         if (n + 18 > MAXCOUNT)
            return n;
         for (k = 0; k < 2; k++) {              /* a silhouette edge's quad */
            const GLuint a = base + 2 * e[k][0], b = base + 2 * e[k][1];
            out[n++] = a;
            out[n++] = b;
            out[n++] = a + 1;
            out[n++] = b;
            out[n++] = b + 1;
            out[n++] = a + 1;
         }
         if (caps) {                            /* the near cap and the far one */
            out[n++] = base + 2 * v;
            out[n++] = base + 2 * (v + W);
            out[n++] = base + 2 * (v + 1);
            out[n++] = base + 2 * (v + 1) + 1;
            out[n++] = base + 2 * (v + W) + 1;
            out[n++] = base + 2 * v + 1;
         }
      }
   return n;
}

static void
scenario_doom3(long *leaked, long *disturbed)
{
   static const GLuint GRID[6][2] = { { 16, 16 }, { 40, 40 }, { 64, 47 }, { 80, 60 },
                                      { 128, 100 }, { 9, 300 } };
   const unsigned long bad0 = bad_now();
   unsigned long draws = 0, kind_n[D3_N] = { 0 }, where[2] = { 0, 0 }, path[5] = { 0 };
   unsigned long long idx = 0;
   GLuint dn;
   fixed_begin("DOOM 3-like draws", -3, 0xD003D003ull);
   for (dn = 0; dn < 320; dn++) {
      const GLuint g = rnd(6), W = GRID[g][0], H = GRID[g][1];
      const GLuint kind = rnd(D3_N);
      const int bo = chance(50) ? (int) rnd(NVBO) : -1;
      const GLuint lim = chance(80) ? 3000 : (chance(50) ? 1000 : 999);
      const GLuint vbase = chance(50) ? 0 : rnd(20000);
      const size_t off = ((size_t) 1 << 20) + rnd(1u << 20);     /* past every buffer's Data */
      const size_t lv = ((size_t) 8 << 20) + 4 * (size_t) rnd(1u << 18);
      GLuint n;
      fixed_spec(&ds, GL_TRIANGLES, 0, lim);
      if (kind == D3_SHADOW) {
         n = d3_shadow(ind, W, H, vbase, 5 + rnd(60), chance(50));
         set_arr(&ds, 0, 4, GL_FLOAT, 16, off, bo);                   /* (x, y, z, w) */
      }
      else {
         n = d3_tris(ind, W, H, vbase, (kind == D3_DEPTH && chance(50)) ? 100 : 5 + rnd(96));
         set_arr(&ds, 0, 3, GL_FLOAT, 60, off, bo);                   /* the position */
         if (kind != D3_DEPTH) {
            set_arr(&ds, 7, 2, GL_FLOAT, 60, off + 12, bo);          /* st */
            set_arr(&ds, 8, 3, GL_FLOAT, 12, lv, -1);                /* the light vector */
            set_arr(&ds, 2, 4, GL_UNSIGNED_BYTE, 60, off + 56, bo);  /* the colour */
            ds.interleaved = 1;
         }
         if (kind == D3_FULL) {
            set_arr(&ds, 1, 3, GL_FLOAT, 60, off + 20, bo);          /* the normal */
            set_arr(&ds, 9, 3, GL_FLOAT, 60, off + 32, bo);          /* the tangents */
            set_arr(&ds, 10, 3, GL_FLOAT, 60, off + 44, bo);
         }
      }
      if (n == 0) {                       /* a light that touches nothing: one triangle */
         ind[0] = vbase;
         ind[1] = vbase + 1;
         ind[2] = vbase + W;
         n = 3;
      }
      ds.count = (GLsizei) n;
      cur_draw = (long) dn;
      run_draw(&ds, ind);
      draws++;
      idx += n;
      kind_n[kind]++;
      where[bo >= 0]++;
      path[base_path()]++;
   }
   fixed_end(leaked, disturbed);
   CHECK(bad_now() == bad0 && path[1] && path[2] && path[3] && path[4] && where[0] && where[1]
         && kind_n[D3_DEPTH] && kind_n[D3_LIGHT] && kind_n[D3_FULL] && kind_n[D3_SHADOW],
         "DOOM 3-like draws: %lu draws, %.0f indices - 60-byte interleaved vertices (position, "
         "st, normal, two tangents, colour) with a separate 12-byte light vector, and 16-byte "
         "shadow-volume positions; %lu in client memory, %lu in a buffer object; depth %lu, "
         "light %lu, every array %lu, shadow volumes %lu; Mesa's range path %lu, rebased %lu, "
         "gathered in one chunk %lu and in several %lu, declined %lu - every call equals "
         "0.1.104's", draws, (double) idx, where[0], where[1], kind_n[D3_DEPTH],
         kind_n[D3_LIGHT], kind_n[D3_FULL], kind_n[D3_SHADOW], path[1], path[2], path[3],
         path[4], path[0]);
}

/* the map growing: an index past it stops the candidate's pass, which then
 * runs again on the grown map - every way that can go */
static unsigned long grow_draws, grow_restarts, grow_failed, grow_path[5];

static void
grow_draw(GLenum mode, const GLuint *list, GLuint n, int fail_rel)
{
   int vi;
   fixed_spec(&ds, mode, (GLsizei) n, 3000);
   set_arr(&ds, 0, 3, GL_FLOAT, 12, 4096, -1);
   set_arr(&ds, 2, 4, GL_UNSIGNED_BYTE, 4, (size_t) 13 << 20, -1);
   for (vi = 0; vi < NV_; vi++)                 /* fail this draw's fail_rel-th malloc */
      vars[vi].fail_at = fail_rel < 0 ? -1 : vars[vi].nalloc + fail_rel;
   cur_draw = (long) grow_draws;
   run_draw(&ds, list);
   for (vi = 0; vi < NV_; vi++)
      vars[vi].fail_at = -1;
   grow_draws++;
   grow_restarts += last.d2[1][2];
   grow_path[base_path()]++;
   if (fail_rel >= 0 && last.inj[0] == 1 && last.inj[1] == 1 && last.inj[2] == 1
       && !last.drew[0] && !last.drew[1] && !last.drew[2])
      grow_failed++;
}

static void
scenario_grow(long *leaked, long *disturbed)
{
   const unsigned long bad0 = bad_now();
   GLuint i, n, n2, M;
   int vi;
   fixed_begin("the map growing", -4, 0x6A0B6A0Bull);
   /* a fresh map (size 0): the pass stops at the first index */
   L1[0] = 0;
   L1[1] = 1;
   L1[2] = 2;
   grow_draw(GL_TRIANGLES, L1, 3, -1);
   /* an index past the map in the middle; the scratch cannot hold the list */
   M = mapsize_now();
   for (n = 0, i = 0; i < 60; i++)
      L1[n++] = i;
   L1[n++] = M + 4000;
   for (i = 60; i < 120; i++)
      L1[n++] = i;
   grow_draw(GL_TRIANGLES, L1, n, -1);
   /* past the map at the first index, at the last */
   M = mapsize_now();
   L1[0] = M + 1000;
   for (n = 1; n < 300; n++)
      L1[n] = rnd(M);
   grow_draw(GL_TRIANGLES, L1, n, -1);
   M = mapsize_now();
   for (n = 0; n < 299; n++)
      L1[n] = rnd(M);
   L1[n++] = M + 2000;
   grow_draw(GL_TRIANGLES, L1, n, -1);
   /* a gather that grows the index and source scratch */
   M = mapsize_now();
   for (n = 0; n < 3000; n++)
      L1[n] = rnd(M);
   grow_draw(GL_TRIANGLES, L1, n, -1);
   /* numbered by the one pass: past the map in the middle; then the same list */
   M = mapsize_now();
   for (n = 0; n < 150; n++)
      L1[n] = rnd(M);
   L1[n++] = M + 3000;
   for (i = 0; i < 149; i++)
      L1[n++] = rnd(M);
   grow_draw(GL_TRIANGLES, L1, n, -1);
   grow_draw(GL_TRIANGLES, L1, n, -1);
   /* two indices past the map, the larger one later: ONE grow, for the largest */
   M = mapsize_now();
   for (n = 0; n < 240; n++)
      L1[n] = rnd(M);
   L1[80] = M + 100;
   L1[160] = M + 5000;
   grow_draw(GL_TRIANGLES, L1, n, -1);
   /* the map's last entry: no grow; one past it: a grow */
   M = mapsize_now();
   for (n = 0; n < 100; n++)
      L1[n] = rnd(M);
   L1[37] = M - 1;
   grow_draw(GL_TRIANGLES, L1, n, -1);
   L1[61] = M;
   grow_draw(GL_TRIANGLES, L1, n, -1);
   /* the restart's map grow failing at its first block (stamp) and at its
    * second (map: the stamp block has grown); a list the old map holds is
    * then drawn on it, and the list past it grows it */
   M = mapsize_now();
   for (n2 = 0; n2 < 200; n2++)
      L2[n2] = rnd(1000);
   L2[100] = M + 7000;
   grow_draw(GL_TRIANGLES, L2, n2, 0);
   grow_draw(GL_TRIANGLES, L2, n2, 1);
   for (n = 0; n < 200; n++)
      L1[n] = rnd(M);
   grow_draw(GL_TRIANGLES, L1, n, -1);
   grow_draw(GL_TRIANGLES, L2, n2, -1);
   /* the generation counter wrapping at a restart: numbered, and not (5,000
    * indices: longer than the scratch - chunk by chunk) */
   M = mapsize_now();
   for (vi = 0; vi < NV_; vi++)
      vars[vi].setgen(0xFFFFFFFFu);
   for (n = 0; n < 200; n++)
      L1[n] = rnd(M);
   L1[100] = M + 1;
   grow_draw(GL_TRIANGLES, L1, n, -1);
   M = mapsize_now();
   for (vi = 0; vi < NV_; vi++)
      vars[vi].setgen(0xFFFFFFFEu);
   for (n = 0; n < 5000; n++)
      L1[n] = rnd(M);
   L1[2500] = M + 1;
   grow_draw(GL_TRIANGLES, L1, n, -1);
   /* other modes restarted: GL_LINES numbered and drawn in one chunk; GL_POINTS
    * numbered, then declined (4,000 unique vertices: past the vertex buffer) */
   M = mapsize_now();
   for (n = 0; n < 400; n++)
      L1[n] = rnd(M);
   L1[200] = M + 1;
   grow_draw(GL_LINES, L1, n, -1);
   M = mapsize_now();
   for (n = 0; n < 4000; n++)
      L1[n] = n * (M / 4001);
   L1[1000] = M + 1;
   grow_draw(GL_POINTS, L1, n, -1);
   /* past the map and past 4M: declined at the limit, no grow */
   M = mapsize_now();
   for (n = 0; n < 10; n++)
      L1[n] = rnd(M);
   L1[5] = 1u << 22;
   grow_draw(GL_TRIANGLES, L1, n, -1);
   fixed_end(leaked, disturbed);
   CHECK(bad_now() == bad0 && grow_restarts >= 12 && grow_failed == 2 && grow_path[0]
         && grow_path[3] && grow_path[4],
         "the map growing: %lu draws - an index past the map first, in the middle and last "
         "(numbered by the one pass and not), two past it, its last entry and one past it, a "
         "generation wrap at the restart, GL_LINES and GL_POINTS, past 4M, and the restart's "
         "map grow failing at its first and at its second block (%lu declined by both): %lu "
         "restarts in the candidate; Mesa's range path %lu, rebased %lu, gathered %lu + %lu, "
         "declined %lu - every call equals 0.1.104's", grow_draws, grow_failed, grow_restarts,
         grow_path[1], grow_path[2], grow_path[3], grow_path[4], grow_path[0]);
}

/* every subset of the 14 arrays beside the position (16,384), each array at an
 * element size of 1, 2, 3, 4, 6, 8, 12, 16, 24 or 32 bytes, interleaved,
 * separate, stride 0, in buffer objects: rebased, gathered in several chunks,
 * gathered in one (numbered by the one pass) - a fresh scratch each, so every
 * subset's scratch grows happen in the order the code makes them */
static const struct { GLint size; GLenum type; } ECL[10][3] = {
   { { 1, GL_UNSIGNED_BYTE }, { 1, GL_BYTE }, { 1, GL_UNSIGNED_BYTE } },
   { { 2, GL_UNSIGNED_BYTE }, { 1, GL_SHORT }, { 1, GL_UNSIGNED_SHORT } },
   { { 3, GL_UNSIGNED_BYTE }, { 3, GL_BYTE }, { 3, GL_UNSIGNED_BYTE } },
   { { 4, GL_UNSIGNED_BYTE }, { 1, GL_FLOAT }, { 2, GL_SHORT } },
   { { 3, GL_SHORT }, { 3, GL_UNSIGNED_SHORT }, { 3, GL_SHORT } },
   { { 2, GL_FLOAT }, { 1, GL_DOUBLE }, { 4, GL_SHORT } },
   { { 3, GL_FLOAT }, { 3, GL_INT }, { 3, GL_UNSIGNED_INT } },
   { { 4, GL_FLOAT }, { 2, GL_DOUBLE }, { 4, GL_INT } },
   { { 3, GL_DOUBLE }, { 3, GL_DOUBLE }, { 3, GL_DOUBLE } },
   { { 4, GL_DOUBLE }, { 4, GL_DOUBLE }, { 4, GL_DOUBLE } },
};
static const GLuint ECLB[10] = { 1, 2, 3, 4, 6, 8, 12, 16, 24, 32 };
static GLuint combo_cls[NA];
static struct dspec cds;

static void
combo_arrays(struct dspec *d, GLuint mask)
{
   const GLuint lay = rnd(5);    /* 0 interleaved, 1 separate, 2 separate + stride 0,
                                  * 3 interleaved + one stride 0, 4 mixed */
   const int il_bo = chance(50) ? (int) rnd(NVBO) : -1;
   const size_t il_base = ((size_t) 1 << 20) + 4 * (size_t) rnd(1u << 14);
   const GLuint z = rnd(NA);
   GLuint k, o = 0, off[NA];
   int il[NA];
   GLsizei stride_il;
   for (k = 0; k < NA; k++) {
      GLuint t;
      il[k] = 0;
      off[k] = 0;
      combo_cls[k] = 0;
      if (k && !(mask & (1u << (k - 1))))
         continue;
      combo_cls[k] = rnd(10);
      t = rnd(3);
      set_arr(d, k, ECL[combo_cls[k]][t].size, ECL[combo_cls[k]][t].type, 0, 0, -1);
      il[k] = lay == 0 || lay == 3 || (lay == 4 && !(k & 1));
      if (il[k]) {
         off[k] = o;
         o += ECLB[combo_cls[k]] + (chance(30) ? rnd(4) : 0);
      }
   }
   stride_il = (GLsizei) (o + rnd(5));
   if (stride_il == 0)
      stride_il = 4;
   for (k = 0; k < NA; k++) {
      struct aspec *s = &d->a[k];
      GLsizei sb;
      if (!s->enabled)
         continue;
      if (il[k]) {
         sb = (lay == 3 && k == z) ? 0 : stride_il;
         place_at(s, il_base + off[k], il_bo, sb);
      }
      else {
         sb = (GLsizei) (ECLB[combo_cls[k]] + (chance(40) ? rnd(9) : 0));
         if (lay == 2 && (k & 1))
            sb = 0;
         place_at(s, ((size_t) (2 + k) << 20) + rnd(4096), chance(30) ? (int) rnd(NVBO) : -1,
                  sb);
      }
   }
   d->interleaved = lay == 0 || lay == 3 || lay == 4;
}

static void
scenario_combos(long *leaked, long *disturbed)
{
   const unsigned long bad0 = bad_now();
   static unsigned long kc[NA][10];
   unsigned long draws = 0, path[5] = { 0 }, numbered = 0, pairs = 0, unk_declined = 0,
                 unk_drawn = 0, unk_draws = 0;
   unsigned long long sizes = 0;
   GLuint mask, i, k, t, j;
   cur_what = "every subset of the arrays";
   for (mask = 0; mask < (1u << (NA - 1)); mask++) {
      GLuint B;
      fixed_begin("every subset of the arrays", -5,
                  0xC0B0ull ^ (0x9E3779B97F4A7C15ull * (uint64_t) (mask + 1)));
      B = 500 + rnd(500);
      fixed_spec(&cds, GL_TRIANGLES, 0, 50);
      combo_arrays(&cds, mask);
      for (j = 0; j < 3; j++) {
         GLuint n;
         ds = cds;
         if (j == 0) {                      /* all 20 of [B, B + 20): a rebase */
            n = 24;
            for (i = 0; i < n; i++)
               ind[i] = B + (i * 7) % 20;
         }
         else {                             /* 120 (3 chunks) or 36 (one) over 2,000 */
            n = j == 1 ? 120 : 36;
            for (i = 0; i < n; i++)
               ind[i] = B + rnd(2000);
            if (j == 2)
               ds.mode = mask % 10;
         }
         ds.count = (GLsizei) n;
         cur_draw = (long) (mask * 3 + j);
         run_draw(&ds, ind);
         draws++;
         path[base_path()]++;
         numbered += last.d2[1][0];
         if (last.dn[0][2])
            for (k = 0; k < NA; k++)
               if (ds.a[k].enabled)
                  kc[k][combo_cls[k]]++;
      }
      fixed_end(leaked, disturbed);
   }
   for (k = 0; k < NA; k++)
      for (i = 0; i < 10; i++)
         if (kc[k][i]) {
            pairs++;
            sizes += kc[k][i];
         }
   CHECK(bad_now() == bad0 && path[2] == (1u << (NA - 1)) && path[4] == (1u << (NA - 1))
         && path[3] == (1u << (NA - 1)) && numbered == (1u << (NA - 1)) && pairs == NA * 10,
         "every subset of the 14 arrays beside the position (%u subsets), each rebased, "
         "gathered in several chunks and in one numbered by the one pass: %lu draws (rebased "
         "%lu, in several chunks %lu, in one %lu, numbered %lu); every array gathered at every "
         "element size, 1 to 32 bytes: %lu of %u (array, size) pairs, %.0f gathers - every "
         "call equals 0.1.104's", 1u << (NA - 1), draws, path[2], path[4], path[3], numbered,
         pairs, NA * 10, (double) sizes);

   /* an array type the compaction cannot size, at each of the 15 places: both
    * decline a rebase and a gather; disabled, the array is never sized */
   for (k = 0; k < NA; k++)
      for (t = 0; t < 3; t++) {
         const unsigned long bad1 = bad_now();
         fixed_begin("an unknown array type", -6, 0xBAD0ull + k * 3 + t);
         for (j = 0; j < 3; j++) {
            GLuint n = j == 0 ? 24 : 36;
            fixed_spec(&ds, GL_TRIANGLES, (GLsizei) n, 50);
            set_arr(&ds, 0, 3, GL_FLOAT, 12, (size_t) 1 << 20, -1);
            if (k)
               set_arr(&ds, k, 2, GL_FLOAT, 8, (size_t) 2 << 20, k % 2 ? 1 : -1);
            ds.a[k].type = UNKNOWN_TYPES[t];
            if (j == 2) {
               if (!k)
                  continue;
               ds.a[k].enabled = 0;
            }
            for (i = 0; i < n; i++)
               ind[i] = j == 0 ? 700 + (i * 7) % 20 : 700 + rnd(2000);
            cur_draw = (long) j;
            run_draw(&ds, ind);
            unk_draws++;
            if (j < 2 && !last.drew[0] && !last.drew[1] && !last.drew[2] && bad_now() == bad1)
               unk_declined++;
            if (j == 2 && last.drew[0] && last.drew[1] && last.drew[2])
               unk_drawn++;
         }
         fixed_end(leaked, disturbed);
      }
   CHECK(bad_now() == bad0 && unk_declined == NA * 3 * 2 && unk_drawn == (NA - 1) * 3,
         "an unknown array type at each of the 15 places: %lu of %u rebases and gathers "
         "declined by both; disabled, the same array is never sized: %lu of %u drawn (%lu "
         "draws) - every call equals 0.1.104's", unk_declined, NA * 3 * 2, unk_drawn,
         (NA - 1) * 3, unk_draws);
}

/* empty and one-index draws, from a cold scratch and a warm one, with the
 * position alone and with all 15 arrays */
static unsigned long small_draws, small_path[5];

static void
small_draw(GLenum mode, GLsizei count, const GLuint *list, int all)
{
   fixed_spec(&ds, mode, count, 3000);
   set_arr(&ds, 0, 3, GL_FLOAT, 12, 4096, -1);
   if (all) {
      GLuint k;
      for (k = 1; k < NA; k++)
         set_arr(&ds, k, 1 + (GLint) (k % 4), (k % 3) ? GL_FLOAT : GL_UNSIGNED_BYTE,
                 (k % 5) == 0 ? 0 : 32, (size_t) (2 + k) << 20,
                 (k % 4) == 1 ? (int) (k % NVBO) : -1);
      ds.interleaved = 0;
   }
   cur_draw = (long) small_draws;
   run_draw(&ds, list);
   small_draws++;
   small_path[base_path()]++;
}

static void
scenario_small(long *leaked, long *disturbed)
{
   static const GLuint ONE[7] = { 0, 2999, 3000, 5000, 65535, 4194304, 0xFFFFFFFFu };
   static const GLuint TWO[2] = { 7, 7 }, ZZ[2] = { 0, 0 }, TRI[3] = { 0, 30000, 15000 };
   const unsigned long bad0 = bad_now();
   GLuint i;
   int all, warm;
   for (all = 0; all < 2; all++) {
      fixed_begin("empty and one-index draws", -7, 0x5A11ull + (uint64_t) all);
      for (warm = 0; warm < 2; warm++) {
         if (warm) {                         /* every block grown by a big gather */
            for (i = 0; i < 6000; i++)
               L1[i] = rnd(40000);
            small_draw(GL_TRIANGLES, 6000, L1, all);
         }
         small_draw(GL_TRIANGLES, 0, NULL, all);           /* no index list at all */
         small_draw(GL_POINTS, 0, ONE, all);
         small_draw(GL_TRIANGLES, -1, ONE, all);
         small_draw(GL_TRIANGLES, -2147483647 - 1, NULL, all);
         for (i = 0; i < 7; i++) {
            small_draw(GL_POINTS, 1, &ONE[i], all);
            small_draw(GL_TRIANGLES, 1, &ONE[i], all);
         }
         small_draw(GL_POINTS, 2, TWO, all);
         small_draw(GL_LINES, 2, ZZ, all);
         small_draw(GL_TRIANGLES, 3, TRI, all);
         small_draw(GL_TRIANGLE_FAN, 3, TRI, all);
      }
      fixed_end(leaked, disturbed);
   }
   CHECK(bad_now() == bad0 && small_path[0] && small_path[1] && small_path[2] && small_path[3],
         "empty and one-index draws: %lu draws - count 0 with and without an index list, "
         "negative counts, one index at 0, 2999, 3000, 5000, 65535, 4M and 2^32 - 1, one "
         "vertex twice, one triangle far apart; cold and warm scratch; the position alone and "
         "all 15 arrays: declined %lu, Mesa's range path %lu, rebased %lu, gathered %lu - "
         "every call equals 0.1.104's", small_draws, small_path[0], small_path[1],
         small_path[2], small_path[3] + small_path[4]);
}

/* every primitive mode past the vertex-buffer size, and GL_TRIANGLES at the
 * edge of its last whole triangle */
static unsigned long modes_draws, modes_declined, modes_edge;
static unsigned long long modes_numbered, modes_chunked;

static void
modes_draw(GLenum mode, const GLuint *list, GLuint n, GLuint lim)
{
   fixed_spec(&ds, mode, (GLsizei) n, lim);
   set_arr(&ds, 0, 3, GL_FLOAT, 12, 4096, -1);
   set_arr(&ds, 7, 2, GL_FLOAT, 8, (size_t) 8 << 20, 0);   /* st in a buffer object */
   cur_draw = (long) modes_draws;
   run_draw(&ds, list);
   modes_draws++;
   modes_numbered += last.d2[1][0];
   modes_chunked += last.d2[1][1];
   if (!last.drew[0])
      modes_declined++;
   if (mode == GL_TRIANGLES && n > (lim / 3) * 3 && n <= lim && last.dn[0][4] == 2)
      modes_edge++;
}

/* n indices naming u distinct vertices (u <= n), scattered over [0, 47u) */
static void
spread(GLuint *out, GLuint n, GLuint u)
{
   GLuint i;
   for (i = 0; i < u; i++)
      sub[i] = i * 47 + rnd(47);
   for (i = 0; i < n; i++)
      out[i] = i < u ? sub[i] : sub[rnd(u)];
}

static void
scenario_modes(long *leaked, long *disturbed)
{
   static const GLuint LIMS[3] = { 1000, 50, 7 };
   const unsigned long bad0 = bad_now();
   GLuint m, i, n;
   fixed_begin("every primitive mode past the vertex-buffer size", -8, 0x0DE5ull);
   spread(L1, 9000, 6000);                    /* the scratch grows: 13,564 indices, */
   modes_draw(GL_TRIANGLES, L1, 9000, 3000);  /* 4,564 source entries */
   for (m = 0; m < 10; m++) {
      spread(L1, 4000, 2000);                 /* numbered: one chunk (GL_TRIANGLES: two) */
      modes_draw(m, L1, 4000, 3000);
      spread(L1, 6000, 2000);                 /* longer than the source scratch */
      modes_draw(m, L1, 6000, 3000);
      spread(L1, 4000, 3500);                 /* numbered; 3,500 unique: declined */
      modes_draw(m, L1, 4000, 3000);
      spread(L1, 5000, 3200);                 /* not numbered; declined */
      modes_draw(m, L1, 5000, 3000);
   }
   for (i = 0; i < 3; i++) {                  /* sizes that are not multiples of 3 */
      const GLuint lim = LIMS[i], step = (lim / 3) * 3;
      const GLuint N[7] = { step - 3, step, step + 1, lim, lim + 1, 2 * step, 2 * step + 1 };
      for (n = 0; n < 7; n++) {
         spread(L1, N[n], N[n]);
         modes_draw(GL_TRIANGLES, L1, N[n], lim);
      }
   }
   fixed_end(leaked, disturbed);
   CHECK(bad_now() == bad0 && modes_numbered && modes_chunked && modes_declined >= 18
         && modes_edge >= 3,
         "every primitive mode past the vertex-buffer size: %lu draws - one chunk numbered by "
         "the one pass %.0f, chunk by chunk %.0f, declined (unique vertices past it) %lu; "
         "GL_TRIANGLES lists past the last whole triangle and within the vertex-buffer size "
         "(1000, 50, 7: not multiples of 3) drawn in two chunks %lu - every call equals "
         "0.1.104's", modes_draws, (double) modes_numbered, (double) modes_chunked,
         modes_declined, modes_edge);
}

static double
now(void)
{
   struct timespec t;
   clock_gettime(CLOCK_MONOTONIC, &t);
   return (double) t.tv_sec + (double) t.tv_nsec * 1e-9;
}

int
main(int argc, char **argv)
{
   const long nscen = argc > 1 ? atol(argv[1]) : 1500;
   const uint64_t seed = argc > 2 ? strtoull(argv[2], NULL, 0) : 0x0105C0DE2ull;
   static const size_t vbo_base[NVBO] = { 0, 512u << 10, 1u << 20 };
   long leaked = 0, disturbed = 0, s, sweeps = 0, sweep_runs = 0;
   unsigned long draws_random;
   double t0, t1;
   int vi, i;

   setvbuf(stdout, NULL, _IOLBF, 0);
#if !defined(__SANITIZE_ADDRESS__)
   signal(SIGSEGV, on_fault);
   signal(SIGBUS, on_fault);
   signal(SIGFPE, on_fault);
   signal(SIGILL, on_fault);
   signal(SIGABRT, on_fault);
#endif
   stop_early = argc > 3 && !strcmp(argv[3], "stop");
   pool = (unsigned char *) malloc(POOL);
   if (!pool)
      return 2;
   rs = 0xB0B0ull;
   for (i = 0; i < (int) (POOL / 8); i++) {
      const uint64_t x = rnd64();
      memcpy(pool + (size_t) i * 8, &x, 8);
   }
   for (i = 0; i < NVBO; i++) {
      memset(&vbos[i], 0, sizeof vbos[i]);
      vbos[i].Name = (GLuint) i + 1;
      vbos[i].Data = pool + vbo_base[i];
      vbos[i].Size = (GLuint) (POOL - vbo_base[i]);
      vbos[i].RefCount = 1;
   }
   for (vi = 0; vi < NV_; vi++) {
      vars[vi].ctx = (GLcontext *) calloc(1, sizeof(GLcontext));
      if (!vars[vi].ctx)
         return 2;
      memset(&vars[vi].nullbo, 0, sizeof vars[vi].nullbo);
      vars[vi].nullbo.RefCount = 1;
      vars[vi].ctx->Array.NullBufferObj = &vars[vi].nullbo;
   }

   t0 = now();
   scenario_4m(&leaked, &disturbed);
   scenario_wrap(&leaked, &disturbed);
   {
      const unsigned long m = mism[1] + mism[2];
      CHECK(m == 0, "the 4M-vertex limit and the generation wrap: %lu draws, every call the "
            "candidate (and RETROGL_COMPACT2=0) handed Mesa equals 0.1.104's", draws_run);
   }
   scenario_doom3(&leaked, &disturbed);
   scenario_grow(&leaked, &disturbed);
   scenario_small(&leaked, &disturbed);
   scenario_modes(&leaked, &disturbed);
   scenario_combos(&leaked, &disturbed);

   /* every allocation of a few scenarios made to fail, one at a time */
   cur_what = "a failing malloc, swept";
   for (s = 0; s < 6; s++) {
      long f, total;
      const long sid = 900000 + s;
      scenario(sid, seed, -1, -1, &leaked, &disturbed);
      total = vars[0].nalloc;
      for (vi = 1; vi < NV_; vi++)
         if (vars[vi].nalloc != total)
            total = -1;
      if (total < 0) {
         CHECK(0, "sweep scenario %ld: the variants asked for different numbers of blocks", sid);
         continue;
      }
      for (f = 0; f <= total; f++) {
         scenario(sid, seed, f, (int) (f & 1) ? 1 : -1, &leaked, &disturbed);
         sweep_runs++;
      }
      sweeps += total;
   }
   CHECK(mism[1] + mism[2] == 0 && vars[0].injected > 0
         && vars[0].injected == vars[1].injected && vars[0].injected == vars[2].injected,
         "failing mallocs: every one of the %ld allocations of 6 scenarios failed in turn (%ld "
         "runs, %ld failures injected in each variant) - every draw equals 0.1.104's",
         sweeps, sweep_runs, vars[0].injected);

   /* the random draws */
   cur_what = "random";
   {
      const unsigned long before = draws_run;
      const double tr = now();
      for (s = 0; s < nscen; s++) {
         const long f = (s % 10 == 7) ? (long) (s % 17) : -1;
         scenario(s, seed, f, (s & 1) ? 1 : -1, &leaked, &disturbed);
      }
      draws_random = draws_run - before;
      t1 = now();
      printf("random draws: %lu in %ld scenario(s), %.2f s (%.2f s with the fixed and swept "
             "ones: %lu draws in all; each draw ran through 0.1.104, the candidate and "
             "RETROGL_COMPACT2=0)\n", draws_random, nscen, t1 - tr, t1 - t0, draws_run);
   }

   CHECK(mism[1] == 0, "%lu draws: every call the candidate handed _tnl_draw_range_elements - "
         "mode, nverts, count, every element, pos/first/src, every array's fields and its "
         "nverts elements - and its answer, counters, scratch sizes and allocations equal "
         "0.1.104's byte for byte (%lu differed)", draws_run, mism[1]);
   CHECK(mism[2] == 0, "%lu draws: RETROGL_COMPACT2=0 equals 0.1.104's byte for byte (%lu "
         "differed)", draws_run, mism[2]);
   CHECK(unrestored[0] == 0 && unrestored[1] == 0 && unrestored[2] == 0,
         "every array's every field after each draw is what it was before it (draws left "
         "changed: 0.1.104 %lu, candidate %lu, RETROGL_COMPACT2=0 %lu)", unrestored[0],
         unrestored[1], unrestored[2]);
   CHECK(leaked == 0 && disturbed == 0 && double_frees == 0 && wild_frees == 0,
         "the scratch: no freed block written (%ld), none freed twice (%ld), none leaked "
         "(%ld), no free of a block never handed out (%ld)", disturbed, double_frees, leaked,
         wild_frees);
   CHECK(cov.declined && cov.zerobased && cov.rebased && cov.gather1 && cov.gatherN,
         "covered: %lu declined, %lu Mesa's own range path, %lu rebased, %lu gathered in one "
         "chunk, %lu in several (%lu chunks)", cov.declined, cov.zerobased, cov.rebased,
         cov.gather1, cov.gatherN, cov.chunks);
   {
      int m, all = 1;
      for (m = 0; m < 10; m++)
         all &= cov.mode[m] != 0;
      CHECK(all, "covered: every primitive mode drawn (GL_POINTS..GL_POLYGON: %lu %lu %lu %lu "
            "%lu %lu %lu %lu %lu %lu calls)", cov.mode[0], cov.mode[1], cov.mode[2], cov.mode[3],
            cov.mode[4], cov.mode[5], cov.mode[6], cov.mode[7], cov.mode[8], cov.mode[9]);
   }
   {
      static const int E[10] = { 1, 2, 3, 4, 6, 8, 12, 16, 24, 32 };
      int all = 1;
      for (i = 0; i < 10; i++)
         all &= cov.esz[E[i]] != 0;
      CHECK(all, "covered: every element size gathered - 1:%lu 2:%lu 3:%lu 4:%lu 6:%lu 8:%lu "
            "12:%lu 16:%lu 24:%lu 32:%lu bytes (4/8/12/16 the inline copies, the rest the "
            "memcpy default)", cov.esz[1], cov.esz[2], cov.esz[3], cov.esz[4], cov.esz[6],
            cov.esz[8], cov.esz[12], cov.esz[16], cov.esz[24], cov.esz[32]);
   }
   CHECK(cov.stride0 && cov.vbo_rebase && cov.vbo_gather && cov.interleaved_gather,
         "covered: stride-0 arrays gathered %lu, buffer-object arrays rebased %lu and gathered "
         "%lu, interleaved gathers %lu", cov.stride0, cov.vbo_rebase, cov.vbo_gather,
         cov.interleaved_gather);
   CHECK(vars[0].wraps && vars[1].wraps && vars[2].wraps,
         "covered: the generation counter wrapped (0.1.104 %ld, candidate %ld, "
         "RETROGL_COMPACT2=0 %ld times)", vars[0].wraps, vars[1].wraps, vars[2].wraps);
   CHECK(cov.injected_draws > 0, "covered: %lu draws met an injected malloc failure",
         cov.injected_draws);
   CHECK(cov.numbered && cov.chunked && cov.restarts && !cov.sum_bad && !cov.off_bad,
         "covered: the candidate drew %.0f gathers from its one pass's numbering and %.0f "
         "chunk by chunk, and ran %.0f passes again after the map grew; numbered + chunk by "
         "chunk = gathered on every draw (%lu draws disagreed), and RETROGL_COMPACT2=0 never "
         "counted one (%lu)", (double) cov.numbered, (double) cov.chunked,
         (double) cov.restarts, cov.sum_bad, cov.off_bad);
   CHECK(!cov.model_bad && cov.thrown_range && cov.thrown_rebase && cov.unnumbered_cheap
         && cov.numbered_declined && cov.thrown_idx,
         "the candidate's tnl_compact2_n, draw by draw, is the model: [0]/[1] a gather "
         "numbered by the one pass / chunk by chunk, [2] the map grown by the pass, [3]/[4] a "
         "draw the pass numbered that Mesa's range path (%lu) or a REBASE (%lu) then drew, and "
         "its %.0f indices (%.0f draws) - never a draw the pass did not number (%lu on those "
         "paths) nor a numbered draw declined after it (%lu); draws off the model: %lu",
         cov.thrown_range, cov.thrown_rebase, (double) cov.thrown_idx, (double) cov.thrown,
         cov.unnumbered_cheap, cov.numbered_declined, cov.model_bad);
   printf("%s: %d failure(s) in %d check(s)\n", fails ? "FAILED" : "PASSED", fails,
          check_lines);
   return fails ? 1 : 0;
}
