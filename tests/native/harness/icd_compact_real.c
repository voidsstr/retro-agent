/* icd_compact_real.c - driven by tests/python/test_icd_compact_real_mesa.py
 *
 * Guards voodoo-cleanroom ICD 0.1.94's fixes to RETROGL_TNL_COMPACT (fork
 * retro3dfx-gl, src/mesa/tnl/t_array_api.c tnl_compact_drawelements) by
 * running the TRUE code: the python side extracts the whole compaction region
 * of t_array_api.c verbatim (tnl_compact_mode .. tnl_compact_drawelements)
 * into two translation units compiled natively against the fork's own Mesa
 * headers -
 *
 *   fixed_*  the region as it is;
 *   old_*    the same region with ONLY the four scratch grows calling
 *            _mesa_realloc again (tnlc_realloc removed): 0.1.93's grows.
 *
 * - and _mesa_realloc VERBATIM from main/imports.c. This program supplies
 * _mesa_malloc / _mesa_free / _mesa_memcpy and Mesa's _tnl_draw_range_elements:
 *
 *   - the allocator can fail one chosen malloc, and never really frees: a
 *     freed block is filled with a canary and kept (a quarantine), so a write
 *     into a freed block shows as a disturbed canary and a second free of a
 *     block is counted, instead of corrupting the host heap;
 *   - _tnl_draw_range_elements records the bytes of every enabled array at
 *     every index it is handed, exactly as the pipeline would read them, so a
 *     draw is EXACT when that stream equals the one the original indices give
 *     over the original arrays.
 *
 * The defect (0.1.93 audit, major): _mesa_realloc frees the old block even
 * when its malloc fails; the grows kept the freed pointer and its old size, so
 * the next draw that fitted wrote into freed memory and the next grow freed it
 * twice. Each fault scenario runs on both variants: the fixed one must fall
 * back on the failing draw and then draw exactly with no freed block touched,
 * and the old one must be shown WRONG on the same data - proof that the
 * harness sees the defect at all.
 *
 * It also checks the compaction's other 0.1.94 changes on the true code: the
 * gather copies every element size exactly (inline copies for 4/8/12/16
 * bytes, the call for the rest), and the 64-bit index/unique/range sums count
 * only draws that were really compacted.
 *
 * Prints one "ok"/"FAIL" line per check; exits non-zero on any FAIL.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "glheader.h"
#include "imports.h"
#include "mtypes.h"

#define DECL(P)                                                                \
   GLboolean P##_compact(GLcontext *, GLenum, GLsizei, const GLuint *);        \
   void P##_reset(int);                                                        \
   void P##_counters(unsigned long long *);                                    \
   void P##_scratch(unsigned *);
DECL(fixed)
DECL(old)

typedef GLboolean (*compact_fn)(GLcontext *, GLenum, GLsizei, const GLuint *);
struct variant {
   const char *name;
   compact_fn compact;
   void (*reset)(int);
   void (*counters)(unsigned long long *);
   void (*scratch)(unsigned *);
};
static const struct variant FIXED = { "fixed", fixed_compact, fixed_reset, fixed_counters,
                                      fixed_scratch };
static const struct variant OLD = { "old", old_compact, old_reset, old_counters, old_scratch };

static int fails;
#define CHECK(cond, ...) do { if (cond) { printf("ok   "); } else { printf("FAIL "); fails++; } \
                              printf(__VA_ARGS__); printf("\n"); } while (0)

/* ---------------------------------------------------------------------------
 * the allocator: one injectable failure, a quarantine instead of free()
 * ------------------------------------------------------------------------- */
#define NBLK 65536
#define CANARY 0xA5
static struct { unsigned char *p; size_t n; int freed; } blk[NBLK];
static int nblk;
static int fail_in = -1;      /* fail the malloc this many calls from now (0 = the next) */
static int injected, double_frees, wild_frees;

void *
_mesa_malloc(size_t n)
{
   unsigned char *p;
   if (fail_in >= 0 && fail_in-- == 0) {
      injected++;
      return NULL;
   }
   p = (unsigned char *) malloc(n ? n : 1);
   if (!p || nblk == NBLK) {
      fprintf(stderr, "harness: out of host memory or block slots\n");
      exit(2);
   }
   blk[nblk].p = p;
   blk[nblk].n = n;
   blk[nblk].freed = 0;
   nblk++;
   return p;
}

void
_mesa_free(void *v)
{
   int i;
   if (!v)
      return;
   for (i = nblk - 1; i >= 0; i--)
      if (blk[i].p == v)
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
}

void *
_mesa_memcpy(void *d, const void *s, size_t n)
{
   return memcpy(d, s, n);
}

#include "compact_realloc.inc"   /* _mesa_realloc, verbatim from main/imports.c */

/* freed blocks whose canary something overwrote */
static int
disturbed(void)
{
   int i, n = 0;
   size_t j;
   for (i = 0; i < nblk; i++) {
      if (!blk[i].freed)
         continue;
      for (j = 0; j < blk[i].n; j++)
         if (blk[i].p[j] != CANARY) {
            n++;
            break;
         }
   }
   return n;
}

/* ---------------------------------------------------------------------------
 * what the pipeline would read: every enabled conventional array (in
 * tnlc_arrays' order), element by element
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
conv_arrays(GLcontext *ctx, struct gl_client_array **a)
{
   GLuint n = 0, i;
   a[n++] = &ctx->Array.Vertex;
   a[n++] = &ctx->Array.Normal;
   a[n++] = &ctx->Array.Color;
   a[n++] = &ctx->Array.SecondaryColor;
   a[n++] = &ctx->Array.FogCoord;
   a[n++] = &ctx->Array.Index;
   a[n++] = &ctx->Array.EdgeFlag;
   for (i = 0; i < MAX_TEXTURE_COORD_UNITS; i++)
      a[n++] = &ctx->Array.TexCoord[i];
   return n;
}

struct stream { unsigned char *b; size_t n, cap; };
static struct stream drawn, want;
static int runs, oob;
static unsigned long transformed;

static void
put(struct stream *s, const void *p, size_t n)
{
   if (s->n + n > s->cap) {
      s->cap = (s->n + n) * 2 + 4096;
      s->b = (unsigned char *) realloc(s->b, s->cap);
      if (!s->b)
         exit(2);
   }
   memcpy(s->b + s->n, p, n);
   s->n += n;
}

static void
record(struct stream *s, GLcontext *ctx, GLuint e)
{
   struct gl_client_array *a[8 + MAX_TEXTURE_COORD_UNITS];
   GLuint na = conv_arrays(ctx, a), k;
   for (k = 0; k < na; k++) {
      const GLubyte *base;
      if (!a[k]->Enabled)
         continue;
      base = ADD_POINTERS(a[k]->BufferObj->Data, a[k]->Ptr);
      put(s, base + (size_t) e * a[k]->StrideB, a[k]->Size * tsize(a[k]->Type));
   }
}

/* Mesa's indexed draw, as the compaction calls it (0.1.94 signature) */
void
_tnl_draw_range_elements(GLcontext *ctx, GLenum mode, GLuint max_index,
                         GLsizei index_count, GLuint *indices,
                         const struct gl_client_array *pos, GLuint first, const GLuint *src)
{
   GLsizei i;
   (void) mode; (void) pos; (void) first; (void) src;
   runs++;
   transformed += max_index;
   for (i = 0; i < index_count; i++) {
      if (indices[i] >= max_index)
         oob++;
      record(&drawn, ctx, indices[i]);
   }
}

/* ---------------------------------------------------------------------------
 * the arrays: a pool of NV vertices, every attribute distinct
 * ------------------------------------------------------------------------- */
#define NV 16000
static GLfloat pos3[NV][3], pos4[NV][4], tc2[NV][2], tc3[NV][3];
static GLubyte col[NV][4], edge[NV];
static GLshort nrm[NV][3];
static GLdouble tcd[NV][3];
static GLubyte vbo_bytes[NV * 12 + 64];
static struct gl_buffer_object nullbo, vbo;
static GLcontext *ctx;

static void
fill(void)
{
   int v, c;
   for (v = 0; v < NV; v++) {
      for (c = 0; c < 3; c++) {
         pos3[v][c] = (GLfloat) v + 0.25f * (GLfloat) (c + 1);
         tc3[v][c] = (GLfloat) v * 0.5f - (GLfloat) c;
         nrm[v][c] = (GLshort) (v * 3 + c);
         tcd[v][c] = (GLdouble) v * 1.0e-3 + (GLdouble) c;
      }
      for (c = 0; c < 4; c++) {
         pos4[v][c] = (GLfloat) v * 2.0f + (GLfloat) c;
         col[v][c] = (GLubyte) (v * 7 + c * 31);
      }
      tc2[v][0] = (GLfloat) v / 3.0f;
      tc2[v][1] = (GLfloat) -v;
      edge[v] = (GLubyte) (v & 1);
   }
   memcpy(vbo_bytes + 16, pos3, sizeof pos3);
}

static void
arr(struct gl_client_array *a, GLint size, GLenum type, const void *ptr,
    struct gl_buffer_object *bo)
{
   a->Size = size;
   a->Type = type;
   a->Stride = 0;
   a->StrideB = size * (GLsizei) tsize(type);
   a->Ptr = (const GLubyte *) ptr;
   a->Enabled = 1;
   a->BufferObj = bo;
}

/* a fresh context with no array enabled */
static void
ctx_reset(void)
{
   struct gl_client_array *a[8 + MAX_TEXTURE_COORD_UNITS];
   GLuint na, k;
   memset(ctx, 0, sizeof *ctx);
   ctx->Const.MaxArrayLockSize = 3000;
   ctx->Array.NullBufferObj = &nullbo;
   na = conv_arrays(ctx, a);
   for (k = 0; k < na; k++)
      a[k]->BufferObj = &nullbo;
}

/* the conventional arrays, field by field (the compaction swaps and restores
 * them around each draw) */
struct snap { const GLubyte *ptr; GLsizei stride, strideb; struct gl_buffer_object *bo; };
static void
take(struct snap *s)
{
   struct gl_client_array *a[8 + MAX_TEXTURE_COORD_UNITS];
   GLuint na = conv_arrays(ctx, a), k;
   memset(s, 0, sizeof(struct snap) * (8 + MAX_TEXTURE_COORD_UNITS));   /* the spare slot too */
   for (k = 0; k < na; k++) {
      s[k].ptr = a[k]->Ptr;
      s[k].stride = a[k]->Stride;
      s[k].strideb = a[k]->StrideB;
      s[k].bo = a[k]->BufferObj;
   }
}

struct result { GLboolean drew; int exact, restored, runs, oob; unsigned long transformed; };

/* one glDrawElements through a variant; compares what it drew with what the
 * original indices give over the original arrays */
static struct result
draw(const struct variant *v, GLenum mode, GLsizei count, const GLuint *ind)
{
   struct snap before[8 + MAX_TEXTURE_COORD_UNITS], after[8 + MAX_TEXTURE_COORD_UNITS];
   struct result r;
   GLsizei i;
   drawn.n = want.n = 0;
   runs = oob = 0;
   transformed = 0;
   take(before);
   for (i = 0; i < count; i++)
      record(&want, ctx, ind[i]);
   r.drew = v->compact(ctx, mode, count, ind);
   take(after);
   r.exact = r.drew && drawn.n == want.n && memcmp(drawn.b, want.b, want.n) == 0;
   r.restored = memcmp(before, after, sizeof before) == 0;
   r.runs = runs;
   r.oob = oob;
   r.transformed = transformed;
   return r;
}

/* ---------------------------------------------------------------------------
 * index lists
 * ------------------------------------------------------------------------- */
static GLuint idx_a[30000], idx_b[30000], idx_c[30000];

/* t separate triangles over the vertices base + s*k (k < 3t): sparse when
 * s > 1, so the compaction GATHERs them */
static GLsizei
sparse(GLuint *out, GLuint t, GLuint base, GLuint s)
{
   GLuint k;
   for (k = 0; k < 3 * t; k++)
      out[k] = base + s * k;
   return (GLsizei) (3 * t);
}

/* n indices cycling over the first `period` entries of src (same vertices,
 * same largest index: no map grow) */
static GLsizei
cycle(GLuint *out, const GLuint *src, GLuint period, GLuint n)
{
   GLuint k;
   for (k = 0; k < n; k++)
      out[k] = src[k % period];
   return (GLsizei) n;
}

/* a grid of quads over [base, base + w*h) as triangles: dense */
static GLsizei
grid(GLuint *out, GLuint base, GLuint w, GLuint h)
{
   GLuint x, y, n = 0;
   for (y = 0; y + 1 < h; y++)
      for (x = 0; x + 1 < w; x++) {
         GLuint a = base + y * w + x, b = a + 1, c = a + w, d = c + 1;
         out[n++] = a; out[n++] = c; out[n++] = b;
         out[n++] = b; out[n++] = c; out[n++] = d;
      }
   return (GLsizei) n;
}

static void
arm(int k)
{
   fail_in = k;
   injected = 0;
}

static int
disarm(void)          /* 1 when the armed failure really hit a malloc */
{
   int hit = injected == 1 && fail_in == -1;
   fail_in = -1;
   injected = 0;
   return hit;
}

/* the standard arrays: 3f positions, 2f texcoords, 4ub colours */
static void
std_arrays(void)
{
   ctx_reset();
   arr(&ctx->Array.Vertex, 3, GL_FLOAT, pos3, &nullbo);
   arr(&ctx->Array.TexCoord[0], 2, GL_FLOAT, tc2, &nullbo);
   arr(&ctx->Array.Color, 4, GL_UNSIGNED_BYTE, col, &nullbo);
}

/* ---------------------------------------------------------------------------
 * the fault scenarios (each on both variants)
 * ------------------------------------------------------------------------- */
struct fault_out { int fell_back, hit, next_exact, disturbed, double_frees; };

/* S1 elts: draw A (600 indices, gathered) sizes elts at 964; B needs 1500
 * over the same vertices - its first allocation is the elts grow, which
 * fails; C is A again (it fits the old size); D needs 3000 (a grow after the
 * failure) */
static void
s1_elts(const struct variant *v, struct fault_out *o, struct fault_out *o2)
{
   GLsizei na, nb, nd;
   struct result r;
   int d0, f0;
   std_arrays();
   v->reset(1);
   na = sparse(idx_a, 200, 0, 7);
   nb = cycle(idx_b, idx_a, (GLuint) na, 1500);
   nd = cycle(idx_c, idx_a, (GLuint) na, 3000);
   d0 = disturbed();
   f0 = double_frees;
   r = draw(v, GL_TRIANGLES, na, idx_a);
   o->next_exact = r.exact;
   arm(0);
   r = draw(v, GL_TRIANGLES, nb, idx_b);
   o->hit = disarm();
   o->fell_back = !r.drew;
   r = draw(v, GL_TRIANGLES, na, idx_a);
   o->next_exact = o->next_exact && r.exact && r.restored;
   o->disturbed = disturbed() - d0;
   o->double_frees = double_frees - f0;
   /* the grow after the failure */
   r = draw(v, GL_TRIANGLES, nd, idx_c);
   o2->fell_back = o->fell_back;
   o2->hit = o->hit;
   o2->next_exact = r.exact && r.restored;
   o2->disturbed = disturbed() - d0;
   o2->double_frees = double_frees - f0;
}

/* S2 stamp / S3 map: A (largest index 2093) sizes the map; B reaches vertex
 * ~11,000, so it grows the map - stamp first (S2 fails that), then map (S3
 * fails that, the stamp grow having succeeded); C is A again; D is B again */
static void
s23_map(const struct variant *v, int which, struct fault_out *o)
{
   GLsizei na, nb;
   struct result r;
   int d0, f0;
   std_arrays();
   v->reset(1);
   na = sparse(idx_a, 100, 0, 7);
   nb = sparse(idx_b, 100, 9000, 7);
   d0 = disturbed();
   f0 = double_frees;
   r = draw(v, GL_TRIANGLES, na, idx_a);
   o->next_exact = r.exact;
   arm(which);
   r = draw(v, GL_TRIANGLES, nb, idx_b);
   o->hit = disarm();
   o->fell_back = !r.drew;
   r = draw(v, GL_TRIANGLES, na, idx_a);
   o->next_exact = o->next_exact && r.exact && r.restored;
   r = draw(v, GL_TRIANGLES, nb, idx_b);
   o->next_exact = o->next_exact && r.exact && r.restored;
   o->disturbed = disturbed() - d0;
   o->double_frees = double_frees - f0;
}

/* S4 data: A gathers 2f texcoords (data sized 8 x 3000); B the same draw with
 * 3f texcoords - its first allocation is that array's data grow, which fails;
 * C is A again */
static void
s4_data(const struct variant *v, struct fault_out *o)
{
   GLsizei na;
   struct result r;
   int d0, f0;
   std_arrays();
   v->reset(1);
   na = sparse(idx_a, 200, 0, 7);
   d0 = disturbed();
   f0 = double_frees;
   r = draw(v, GL_TRIANGLES, na, idx_a);
   o->next_exact = r.exact;
   arr(&ctx->Array.TexCoord[0], 3, GL_FLOAT, tc3, &nullbo);
   arm(0);
   r = draw(v, GL_TRIANGLES, na, idx_a);
   o->hit = disarm();
   o->fell_back = !r.drew;
   arr(&ctx->Array.TexCoord[0], 2, GL_FLOAT, tc2, &nullbo);
   r = draw(v, GL_TRIANGLES, na, idx_a);
   o->next_exact = o->next_exact && r.exact && r.restored;
   o->disturbed = disturbed() - d0;
   o->double_frees = double_frees - f0;
}

static void
faults(void)
{
   static const char *const name[] = { "S1 the index list (tnlc_grow elts)",
                                       "S2 the stamp map (tnlc_grow_map stamp)",
                                       "S3 the remap table after the stamp grew (tnlc_grow_map map)",
                                       "S4 a gathered array (data[k])",
                                       "S5 a grow after a failed grow (tnlc_grow elts again)" };
   struct fault_out f[5], o[5];
   int i;

   s1_elts(&FIXED, &f[0], &f[4]);
   s23_map(&FIXED, 0, &f[1]);
   s23_map(&FIXED, 1, &f[2]);
   s4_data(&FIXED, &f[3]);
   s1_elts(&OLD, &o[0], &o[4]);
   s23_map(&OLD, 0, &o[1]);
   s23_map(&OLD, 1, &o[2]);
   s4_data(&OLD, &o[3]);

   for (i = 0; i < 5; i++) {
      CHECK(f[i].hit && o[i].hit, "%s: the injected malloc failure hit the grow (both variants)",
            name[i]);
      CHECK(f[i].fell_back, "[fixed] %s fails: that draw falls back (GL_FALSE)", name[i]);
      CHECK(f[i].next_exact, "[fixed] %s fails: the next draws are compacted exactly", name[i]);
      CHECK(f[i].disturbed == 0 && f[i].double_frees == 0,
            "[fixed] %s fails: no freed block written, none freed twice (%d written, %d twice)",
            name[i], f[i].disturbed, f[i].double_frees);
   }
   /* the old grows on the same data: the defect is visible */
   for (i = 0; i < 4; i++)
      CHECK(o[i].disturbed > 0,
            "[old] %s fails: the 0.1.93 grow (_mesa_realloc) leaves a freed block that the next "
            "draw writes (%d block(s))", name[i], o[i].disturbed);
   CHECK(o[4].double_frees > 0,
         "[old] %s: the 0.1.93 grow frees the freed block a second time (%d)", name[4],
         o[4].double_frees);
}

/* ---------------------------------------------------------------------------
 * exactness and the counters on the fixed code, no faults
 * ------------------------------------------------------------------------- */
static void
exactness(void)
{
   struct result r;
   unsigned long long c[8], idx = 0, uniq = 0, range = 0;
   GLsizei n;
   GLuint k;

   ctx_reset();
   fixed_reset(1);

   /* Mesa's own range path: [0, 300) all referenced, largest index below
    * the count */
   std_arrays();
   n = grid(idx_a, 0, 30, 10);
   r = draw(&FIXED, GL_TRIANGLES, n, idx_a);
   CHECK(r.drew && r.exact && r.runs == 1 && r.transformed == 300 && !r.oob,
         "Mesa's own range path (dense, from 0): exact, one run, 300 vertices");

   /* rebase from a buffer object: [5000, 5300) dense */
   ctx_reset();
   vbo.Name = 5;
   vbo.Data = vbo_bytes;
   arr(&ctx->Array.Vertex, 3, GL_FLOAT, (const void *) 16, &vbo);
   arr(&ctx->Array.Color, 4, GL_UNSIGNED_BYTE, col, &nullbo);
   n = grid(idx_a, 5000, 30, 10);
   r = draw(&FIXED, GL_TRIANGLES, n, idx_a);
   CHECK(r.drew && r.exact && r.restored && r.runs == 1 && r.transformed == 300 && !r.oob,
         "rebase (dense, from vertex 5000, positions in a buffer object): exact, arrays restored");
   idx += (unsigned long long) n; uniq += 300; range += 300;

   /* gather, inline copy sizes 12 / 8 / 4 */
   std_arrays();
   n = sparse(idx_a, 300, 100, 5);
   r = draw(&FIXED, GL_TRIANGLES, n, idx_a);
   CHECK(r.drew && r.exact && r.restored && r.runs == 1 && !r.oob,
         "gather: 3f positions, 2f texcoords, 4ub colours (12/8/4 bytes) copied exactly");
   idx += (unsigned long long) n; uniq += (unsigned long long) n;
   range += (unsigned long long) (5 * (n - 1) + 1);

   /* gather, 16 bytes + the sizes that keep the call: 6 (3s), 24 (3d), 1 (edge) */
   ctx_reset();
   arr(&ctx->Array.Vertex, 4, GL_FLOAT, pos4, &nullbo);
   arr(&ctx->Array.TexCoord[0], 3, GL_FLOAT, tc3, &nullbo);
   arr(&ctx->Array.Normal, 3, GL_SHORT, nrm, &nullbo);
   arr(&ctx->Array.TexCoord[1], 3, GL_DOUBLE, tcd, &nullbo);
   arr(&ctx->Array.EdgeFlag, 1, GL_UNSIGNED_BYTE, edge, &nullbo);
   n = sparse(idx_a, 250, 3, 9);
   r = draw(&FIXED, GL_TRIANGLES, n, idx_a);
   CHECK(r.drew && r.exact && r.restored && r.runs == 1 && !r.oob,
         "gather: 4f positions, 3f texcoords (16/12 bytes inline), 3s normals, 3d texcoords and "
         "edge flags (6/24/1 bytes through the call) copied exactly");
   idx += (unsigned long long) n; uniq += (unsigned long long) n;
   range += (unsigned long long) (9 * (n - 1) + 1);

   /* gather from a buffer object with an offset */
   ctx_reset();
   arr(&ctx->Array.Vertex, 3, GL_FLOAT, (const void *) 16, &vbo);
   arr(&ctx->Array.TexCoord[0], 2, GL_FLOAT, tc2, &nullbo);
   n = sparse(idx_a, 120, 40, 11);
   r = draw(&FIXED, GL_TRIANGLES, n, idx_a);
   CHECK(r.drew && r.exact && r.restored && r.runs == 1 && !r.oob,
         "gather: positions in a buffer object at an offset, copied exactly, arrays restored");
   idx += (unsigned long long) n; uniq += (unsigned long long) n;
   range += (unsigned long long) (11 * (n - 1) + 1);

   /* GL_TRIANGLES over 3000 indices: whole-triangle chunks, each exact */
   std_arrays();
   n = sparse(idx_a, 2500, 0, 2);          /* 7500 indices, 7500 vertices */
   r = draw(&FIXED, GL_TRIANGLES, n, idx_a);
   CHECK(r.drew && r.exact && r.restored && r.runs == 3 && !r.oob,
         "gather in chunks: 7500 indices as 3 runs of whole triangles, exact (%d runs)", r.runs);
   idx += (unsigned long long) n; uniq += (unsigned long long) n;
   range += (unsigned long long) (2 * (n - 1) + 1);

   /* a strip whose vertices fit one chunk: one run */
   std_arrays();
   for (k = 0; k < 2000; k++)
      idx_a[k] = 4000 + 3 * k;
   r = draw(&FIXED, GL_TRIANGLE_STRIP, 2000, idx_a);
   CHECK(r.drew && r.exact && r.restored && r.runs == 1 && !r.oob,
         "gather: a sparse triangle strip whose vertices fit one vertex buffer, exact");
   idx += 2000; uniq += 2000; range += 3 * 1999 + 1;

   /* a strip whose vertices do not fit: declined, and NOT counted */
   for (k = 0; k < 3500; k++)
      idx_a[k] = 3 * k;
   r = draw(&FIXED, GL_TRIANGLE_STRIP, 3500, idx_a);
   CHECK(!r.drew && r.runs == 0, "a sparse strip over 3000 vertices is declined (0.1.92's path)");

   fixed_counters(c);
   CHECK(c[0] == 1 && c[1] == 1 && c[2] == 5 && c[4] == 7 && c[3] == 0,
         "the draw counters: 1 range, 1 rebased, 5 gathered in 7 chunks (%llu/%llu/%llu/%llu)",
         c[0], c[1], c[2], c[4]);
   CHECK(c[5] == idx && c[6] == uniq && c[7] == range,
         "the sums count the rebased and gathered draws only: %llu/%llu/%llu indices/unique/range "
         "(expected %llu/%llu/%llu)", c[5], c[6], c[7], idx, uniq, range);
   /* that the sums are 64-bit is a declaration (test_icd_audit_reuse_source.py): on a
    * 64-bit host unsigned long is 8 bytes too, so no run here could tell */

   /* the switch: 0 declines everything */
   fixed_reset(0);
   std_arrays();
   n = sparse(idx_a, 10, 0, 7);
   r = draw(&FIXED, GL_TRIANGLES, n, idx_a);
   CHECK(!r.drew && r.runs == 0, "RETROGL_TNL_COMPACT=0 declines (0.1.92's path)");
}

int
main(void)
{
   ctx = (GLcontext *) calloc(1, sizeof *ctx);
   if (!ctx)
      return 2;
   fill();
   exactness();
   faults();
   CHECK(wild_frees == 0, "no block freed that the allocator never handed out (%d)", wild_frees);
   printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
   return fails ? 1 : 0;
}
