/* ICD 0.1.95 (clean-room lane, fork retro3dfx-gl): Mesa 6.2's edge-flag import,
 * on the REAL source - array_cache/ac_import.c, array_cache/ac_context.c and
 * math/m_translate.c compiled natively, nothing of them stubbed.
 *
 * The defect (found by the 0.1.95 review, 2026-12-17): glEdgeFlagPointer stores
 * its array with Mesa's private type GL_BOOLEAN = 0x9999 (main/varray.c), and
 * the edge-flag import asks for GL_UNSIGNED_BYTE (tnl/t_array_import.c
 * _tnl_import_edgeflag). The types differ, so _ac_import_edgeflag copies through
 * _math_trans_1ub - whose table is indexed by TYPE_IDX(type) = type & 0xf = 9
 * and was zeroed by init_translate_raw, with no entry ever filled at 9. Every
 * edge-flag array drawn while polygons are not GL_FILL (t_context.c adds the
 * edge flag to the render inputs only then) called a NULL function - in every
 * build of this ICD up to 0.1.94. 0.1.95 reads a GL_BOOLEAN array as the
 * unsigned bytes it is (ac_import.c reset_edgeflag).
 *
 * Built in two variants (the python side picks the ac_import.c):
 *   VARIANT_NEW  the file as it is: a packed and an interleaved edge-flag array
 *                give back their own flags;
 *   VARIANT_OLD  ICD 0.1.94's file: the same imports must FAULT - proof that
 *                this harness reaches the NULL call at all.
 * Each import runs in a forked child, so a fault is a reported result.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
#include <sys/wait.h>

#include "glheader.h"
#include "imports.h"
#include "mtypes.h"
#include "array_cache/acache.h"
#include "array_cache/ac_context.h"
#include "math/m_translate.h"

#ifndef VARIANT
#define VARIANT "?"
#endif

static int fails;
#define CHECK(cond, ...) do { if (cond) { printf("ok   "); } else { printf("FAIL "); fails++; } \
                              printf(__VA_ARGS__); printf("\n"); } while (0)

/* what the three files call outside themselves */
void *_mesa_malloc(size_t n) { return malloc(n); }
void *_mesa_calloc(size_t n) { return calloc(1, n); }
void _mesa_free(void *p) { free(p); }
void *_mesa_memcpy(void *d, const void *s, size_t n) { return memcpy(d, s, n); }
void _mesa_memset(void *d, int v, size_t n) { memset(d, v, n); }
void *_mesa_align_malloc(size_t n, unsigned long a) { (void) a; return malloc(n); }
void _mesa_align_free(void *p) { free(p); }
void _mesa_problem(const __GLcontext *ctx, const char *fmt, ...) { (void) ctx; (void) fmt; }
/* main/context.c's table (m_translate.c's colour conversions read it; edge flags never do) */
GLfloat _mesa_ubyte_to_float_color_tab[256];

#define MESA_GL_BOOLEAN 0x9999   /* main/varray.c: glEdgeFlagPointer's array type */
#define NV 300u

static struct gl_buffer_object nullbo;
static GLubyte flags[NV * 4u];

static GLcontext *mkctx(void)
{
   GLcontext *ctx = calloc(1, sizeof *ctx);
   ctx->Array.NullBufferObj = &nullbo;
   ctx->Const.MaxArrayLockSize = MAX_ARRAY_LOCK_SIZE;
   ctx->Const.MaxTextureCoordUnits = MAX_TEXTURE_COORD_UNITS;
   ctx->Current.EdgeFlag = GL_TRUE;
   if (!_ac_CreateContext(ctx)) {
      printf("FAIL _ac_CreateContext\n");
      exit(99);
   }
   return ctx;
}

/* glEdgeFlagPointer(stride, flags) as main/varray.c records it */
static void edge_flag_pointer(GLcontext *ctx, GLsizei stride)
{
   struct gl_client_array *a = &ctx->Array.EdgeFlag;
   a->Size = 1;
   a->Type = MESA_GL_BOOLEAN;
   a->Stride = stride;
   a->StrideB = stride ? stride : (GLsizei) sizeof(GLboolean);
   a->Ptr = flags;
   a->Enabled = GL_TRUE;
   a->BufferObj = &nullbo;
   ctx->Array._Enabled |= _NEW_ARRAY_EDGEFLAG;
   ctx->Array.NewState |= _NEW_ARRAY_EDGEFLAG;
   _ac_InvalidateState(ctx, _NEW_ARRAY);
}

/* the import _tnl_import_edgeflag makes for vertices [first, first + NV) */
static void import(GLsizei stride, GLuint first)
{
   GLcontext *ctx = mkctx();
   struct gl_client_array *got;
   GLboolean writeable = 0;
   GLuint i, bad = 0;
   edge_flag_pointer(ctx, stride);
   _ac_import_range(ctx, first, first + NV);
   got = _ac_import_edgeflag(ctx, GL_UNSIGNED_BYTE, sizeof(GLubyte), 0, &writeable);
   for (i = 0; i < NV - first; i++) {
      const GLubyte want = flags[(first + i) * (stride ? (GLuint) stride : 1u)];
      if (got->Ptr[i * (GLuint) got->StrideB] != want)
         bad++;
   }
   CHECK(got->Type == GL_UNSIGNED_BYTE && bad == 0,
         "[%s] edge flags of Mesa's GL_BOOLEAN, stride %d, from vertex %u: each vertex its own "
         "flag (%u wrong, StrideB %d)", VARIANT, (int) stride, first, bad, (int) got->StrideB);
   CHECK(ctx->Array.EdgeFlag.Type == MESA_GL_BOOLEAN,
         "[%s] stride %d: the application's array keeps its own type", VARIANT, (int) stride);
}

static int in_child(GLsizei stride, GLuint first, int *code)
{
   pid_t pid;
   int st;
   fflush(stdout);
   pid = fork();
   if (pid == 0) {
      fails = 0;
      import(stride, first);
      fflush(stdout);
      _exit(fails ? 1 : 0);
   }
   if (pid < 0 || waitpid(pid, &st, 0) != pid)
      return -1;
   if (WIFSIGNALED(st))
      return WTERMSIG(st);
   *code = WEXITSTATUS(st);
   return 0;
}

int main(void)
{
   static const struct { GLsizei stride; GLuint first; const char *what; } CASE[] = {
      { 0, 0, "packed (stride 0)" },
      { 4, 0, "interleaved (stride 4)" },
      { 0, 10, "packed, from vertex 10" },
   };
   unsigned k, i;
   int sig, code = 0;
   setvbuf(stdout, NULL, _IONBF, 0);
   _math_init_translate();
   for (i = 0; i < sizeof flags; i++)
      flags[i] = (GLubyte) ((i * 7u + (i >> 3)) & 1u);       /* a mix of TRUE and FALSE */
   for (k = 0; k < sizeof CASE / sizeof CASE[0]; k++) {
      sig = in_child(CASE[k].stride, CASE[k].first, &code);
#if defined(VARIANT_OLD)
      CHECK(sig == SIGSEGV, "[%s] %s: 0.1.94 calls the NULL translate function (signal %d)",
            VARIANT, CASE[k].what, sig);
#else
      CHECK(sig == 0 && code == 0, "[%s] %s: imported without a fault (signal %d)", VARIANT,
            CASE[k].what, sig);
#endif
   }
   printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
   return fails ? 1 : 0;
}
