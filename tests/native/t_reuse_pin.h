/* t_reuse.h - [retro3dfx 0.1.94] RETROGL_TNL_REUSE: the transformed positions
 * of one draw reused by the next draw that transforms the same vertices the
 * same way (research voodoo-cleanroom/docs/research/doom3-v5/ r07 T4a and
 * section 8, r14). The decisions only. Pure C: no GL headers, no Mesa types,
 * no Win32 - the host tests (retro-agent tests/native/test_icd_tnlreuse.c)
 * compile this file as it is.
 *
 * WHY. DOOM 3 draws every light interaction of a surface in two passes (three
 * with bump mapping) over the SAME vertex-buffer range with the SAME index
 * list and the SAME modelview-projection; between them only texgen planes,
 * the colour, textures and blend state change (r14, one frame's GL trace).
 * Mesa 6.2 transforms, clip-tests and divides every vertex again for each
 * pass. Its vertex stage can hand on its last outputs (t_vb_vertex.c, "replay
 * the sideeffects"), but only under glLockArraysEXT, which DOOM 3 never calls.
 *
 * WHAT. With the switch on, each array draw (t_array_api.c: glDrawElements on
 * Mesa's range path, rebased or gathered by RETROGL_TNL_COMPACT,
 * glDrawRangeElements, glDrawArrays chunks) describes its position input and
 * its transform in a KEY before it runs the pipeline. The vertex stage
 * (t_vb_vertex.c run_vertex_stage) compares that key with the key of what its
 * store holds; equal, it hands on the stored clip coordinates, projected
 * (NDC) coordinates and clip codes instead of computing them again. Every
 * later stage - texgen, the driver's emit of window coordinates, colours and
 * texture coordinates, clipping, rasterisation - runs exactly as without the
 * switch: the vertex stage still reports its outputs as changed.
 *
 * EXACT BY CONSTRUCTION. The vertex stage is a pure function of: the position
 * bytes of the VB's vertices, their count, size, type and stride, the
 * modelview-projection (its 16 floats and its type, which picks the transform
 * routine), the modelview when eye coordinates are needed, whether NDC are
 * needed, the enabled user clip planes (clip space), and the FPU rounding and
 * precision controls. The key holds every one of them (bits, compared with
 * memcmp - never as floats, so -0.0 and +0.0, or two NaN payloads, are
 * different keys), so a hit returns the bits a recomputation would produce.
 * The position bytes are identified, not copied: a vertex-buffer object (the
 * only memory a key may name - client memory can change without a call), the
 * array's offset in it, the first vertex, and the buffer's DATA GENERATION, a
 * number every write path gives a fresh value from one global counter
 * (creation, glBufferData, glBufferSubData, glMapBuffer, glUnmapBuffer;
 * main/bufferobj.c) - a buffer is never keyed while mapped. A gathered draw
 * (the compaction copies the referenced vertices) also names its source-index
 * list, compared entry by entry. One thing the stage's consumers change after
 * it runs: the clipper ORs plane bits into the clip codes of the vertices it
 * visits (t_vb_cliptmp.h POLY_CLIP), so the codes are kept as they left the
 * clip test (a "pristine" copy) and put back on every hit.
 * The viewport/depth-range map and the render mode are in the key too: they
 * are not inputs of the reused data (the window coordinates are derived again
 * by the emit), but a game changing them between two passes of one surface is
 * rare enough that the extra misses cost nothing, and a later reuse of window
 * coordinates would need them.
 *
 *   RETROGL_TNL_REUSE   unset / "0" / "off" / "no" / "false" = off, the
 *                         default: 0.1.93's path, nothing keyed;
 *                       "doom3" = on only where RETROGL_EMULATE applies
 *                         (fxdoom3.h fxem_scope: an image called doom3*.exe
 *                         by default), off in every other process - so a
 *                         value left in the environment never touches another
 *                         title's benchmark;
 *                       "1" / "on" / "yes" / "true" = on, in every process.
 *                       Any other value means off and C:\retrogl.log says so.
 *
 * Each value word matches in either case with the blanks around it ignored.
 * Read ONCE at the first board open with the other switches (fxsetup.c
 * fxDoom3ReadSwitches), after RETROGL_EMULATE (tnlr_active).
 *
 * The counters (TNLR_N_*) are 64-bit and kept per context (TNLcontext
 * reuse_n): a long session cannot wrap them, and each context's totals line
 * (fxapi.c, at its destruction) counts that context alone. The data
 * generation a buffer object carries comes from main/retrogen.h (core Mesa
 * does not include tnl/).
 */
#ifndef T_REUSE_H
#define T_REUSE_H

#include <string.h>

#define TNLR_OFF   0
#define TNLR_ON    1
#define TNLR_DOOM3 2   /* on only in RETROGL_EMULATE's scope (tnlr_active) */

/* a counter, a data generation: 64 bits, so neither can wrap in a session */
typedef unsigned long long tnlr_u64;

/* the user clip planes Mesa 6.2 has (main/config.h MAX_CLIP_PLANES) */
#define TNLR_MAX_PLANES 6

/* why a draw was not keyed (tnlr_nokey); 0 = keyable */
#define TNLR_NOKEY_OFF      1   /* the switch is off */
#define TNLR_NOKEY_LOCKED   2   /* glLockArraysEXT: Mesa's own replay serves it */
#define TNLR_NOKEY_PROGRAM  3   /* a vertex program computes the positions */
#define TNLR_NOKEY_NOARRAY  4   /* no position array enabled */
#define TNLR_NOKEY_CLIENT   5   /* positions in client memory (no buffer object) */
#define TNLR_NOKEY_MAPPED   6   /* the buffer is mapped: writable without a call */
#define TNLR_NOKEY_COUNT    7   /* no vertices, or more than the store holds */

/* the counters (TNLcontext reuse_n[], per context; the totals line at the
 * context's destruction) */
#define TNLR_N_ARMED     0   /* draws that ran the pipeline with a key */
#define TNLR_N_HIT       1   /* ... whose positions were reused (not transformed) */
#define TNLR_N_HITVERTS  2   /* vertices not transformed again */
#define TNLR_N_MISS      3   /* keyed draws transformed (a new key) */
#define TNLR_N_CLIENT    4   /* draws not keyed: positions in client memory */
#define TNLR_N_OTHER     5   /* draws not keyed: mapped buffer, vertex program, no array, size */
#define TNLR_N_RECENT    6   /* misses whose key a 1024-slot table of recent keys held (r07 T4b estimate) */
#define TNLR_N_RECENTV   7   /* ... their vertices */
#define TNLR_N_NUM       8

/* 1 when e, with the blanks (space, tab) around it ignored, is the lower-case
 * word w in either case; w = "" matches an empty or all-blank value. The same
 * matcher as fxdoom3.h's fxdm_word (each header is compiled on its own). */
static __inline int
tnlr_word(const char *e, const char *w)
{
   const char *end;

   if (!e)
      return 0;
   while (*e == ' ' || *e == '\t')
      e++;
   for (end = e; *end; end++)
      ;
   while (end > e && (end[-1] == ' ' || end[-1] == '\t'))
      end--;
   for (; *w; w++, e++) {
      char c;
      if (e == end)
         return 0;
      c = *e;
      if (c >= 'A' && c <= 'Z')
         c = (char) (c - 'A' + 'a');
      if (c != *w)
         return 0;
   }
   return e == end;
}

/* RETROGL_TNL_REUSE (NULL = unset) -> TNLR_*; *known = 0 for a value that is
 * none of the words (that value means the default, TNLR_OFF) */
static __inline int
tnlr_mode(const char *e, int *known)
{
   int mode = TNLR_OFF, k = 1;

   if (!e || tnlr_word(e, "") || tnlr_word(e, "0") || tnlr_word(e, "off")
       || tnlr_word(e, "no") || tnlr_word(e, "false"))
      mode = TNLR_OFF;
   else if (tnlr_word(e, "doom3"))
      mode = TNLR_DOOM3;
   else if (tnlr_word(e, "1") || tnlr_word(e, "on") || tnlr_word(e, "yes")
            || tnlr_word(e, "true"))
      mode = TNLR_ON;
   else
      k = 0;
   if (known)
      *known = k;
   return mode;
}

/* Whether this process keys draws at all: TNLR_ON everywhere, TNLR_DOOM3
 * only inside RETROGL_EMULATE's scope (in_scope = fxdoom3.h fxem_scope).
 * Returns TNLR_ON or TNLR_OFF - the value tnl_reuse_mode takes. */
static __inline int
tnlr_active(int mode, int in_scope)
{
   if (mode == TNLR_ON || (mode == TNLR_DOOM3 && in_scope))
      return TNLR_ON;
   return TNLR_OFF;
}

/* Whether a draw can be keyed: 0 when it can, else the TNLR_NOKEY_* reason.
 * name = the position array's buffer object (0 = client memory); capacity =
 * the most vertices the vertex stage's store holds. */
static __inline int
tnlr_nokey(int mode, int locked, int program, int array_enabled,
           unsigned int name, int mapped, unsigned int count,
           unsigned int capacity)
{
   if (mode != TNLR_ON)
      return TNLR_NOKEY_OFF;
   if (locked)
      return TNLR_NOKEY_LOCKED;
   if (program)
      return TNLR_NOKEY_PROGRAM;
   if (!array_enabled)
      return TNLR_NOKEY_NOARRAY;
   if (!name)
      return TNLR_NOKEY_CLIENT;
   if (mapped)
      return TNLR_NOKEY_MAPPED;
   if (!count || count > capacity)
      return TNLR_NOKEY_COUNT;
   return 0;
}

/* The key: every input of the vertex stage, as bits. Fields are filled by
 * tnlr_key_source / tnlr_key_transform after tnlr_key_clear (the padding a
 * 64-bit host puts in must be zero for memcmp); the most likely to differ
 * first, so a miss usually stops at the first words. */
struct tnlr_key {
   const void *buf;          /* the buffer object (its identity) */
   const void *offset;       /* the array pointer: an offset into the buffer */
   unsigned int first;       /* the VB's first vertex in the array (contiguous) */
   unsigned int count;       /* vertices in the VB */
   unsigned int gathered;    /* 1: the VB holds a gathered list (compared beside) */
   tnlr_u64 gen;             /* the buffer's data generation (main/retrogen.h) */
   const void *data;         /* the buffer's storage (moves on every glBufferData) */
   unsigned int name;        /* the buffer's GL name */
   unsigned int stride;      /* bytes between vertices */
   unsigned int size;        /* components per vertex (1-4) */
   unsigned int type;        /* GL_FLOAT, GL_SHORT, ... */
   unsigned int mvp[16];     /* the modelview-projection, bits */
   unsigned int mvp_type;    /* its type (MATRIX_GENERAL, ...): picks the routine */
   unsigned int need_eye;    /* eye coordinates computed too */
   unsigned int mv[16];      /* the modelview, bits - only with need_eye */
   unsigned int mv_type;
   unsigned int need_ndc;    /* projected coordinates computed */
   unsigned int planes;      /* the enabled user clip planes (bit mask) */
   unsigned int plane[TNLR_MAX_PLANES][4];   /* their clip-space planes, bits */
   unsigned int win[16];     /* the viewport / depth-range map, bits */
   unsigned int render_mode; /* GL_RENDER / GL_SELECT / GL_FEEDBACK */
   unsigned int fp_x87;      /* x87 precision + rounding control */
   unsigned int fp_sse;      /* MXCSR rounding, flush-to-zero, denormals-are-zero */
};

static __inline void
tnlr_key_clear(struct tnlr_key *k)
{
   memset(k, 0, sizeof(*k));
}

/* the position input: a buffer object's array, first vertex, count;
 * gathered = 1 when the VB holds vertices gathered through a source-index
 * list (the list is compared beside the key) */
static __inline void
tnlr_key_source(struct tnlr_key *k, const void *buf, const void *data,
                unsigned int name, tnlr_u64 gen, const void *offset,
                unsigned int stride, unsigned int size, unsigned int type,
                unsigned int first, unsigned int count, int gathered)
{
   k->buf = buf;
   k->data = data;
   k->name = name;
   k->gen = gen;
   k->offset = offset;
   k->stride = stride;
   k->size = size;
   k->type = type;
   k->first = gathered ? 0 : first;
   k->count = count;
   k->gathered = gathered ? 1 : 0;
}

/* The transform. Matrices and planes are copied as BITS (memcpy, never a float
 * load/store - an x87 load would quieten a signalling NaN). The modelview
 * counts only when eye coordinates are computed, a plane only when enabled.
 * x87_cw: the x87 control word; mxcsr: the SSE control/status register - only
 * their rounding / precision / flush controls are kept (status and exception
 * mask bits do not change a result). */
static __inline void
tnlr_key_transform(struct tnlr_key *k, const float mvp[16], unsigned int mvp_type,
                   int need_eye, const float mv[16], unsigned int mv_type,
                   int need_ndc, unsigned int planes,
                   const float plane[][4], const float win[16],
                   unsigned int render_mode, unsigned int x87_cw,
                   unsigned int mxcsr)
{
   int p;

   memcpy(k->mvp, mvp, sizeof(k->mvp));
   k->mvp_type = mvp_type;
   k->need_eye = need_eye ? 1 : 0;
   if (need_eye) {
      memcpy(k->mv, mv, sizeof(k->mv));
      k->mv_type = mv_type;
   }
   k->need_ndc = need_ndc ? 1 : 0;
   k->planes = planes & ((1u << TNLR_MAX_PLANES) - 1);
   for (p = 0; p < TNLR_MAX_PLANES; p++)
      if (k->planes & (1u << p))
         memcpy(k->plane[p], plane[p], sizeof(k->plane[p]));
   memcpy(k->win, win, sizeof(k->win));
   k->render_mode = render_mode;
   k->fp_x87 = x87_cw & 0x0f00u;        /* PC (bits 8-9), RC (bits 10-11) */
   k->fp_sse = mxcsr & 0xe040u;         /* FZ (15), RC (13-14), DAZ (6) */
}

/* the same key and, for a gathered draw, the same source-index list */
static __inline int
tnlr_key_equal(const struct tnlr_key *a, const unsigned int *asrc,
               const struct tnlr_key *b, const unsigned int *bsrc)
{
   if (memcmp(a, b, sizeof(*a)) != 0)
      return 0;
   if (a->gathered && a->count
       && (!asrc || !bsrc || memcmp(asrc, bsrc, a->count * sizeof(*asrc)) != 0))
      return 0;
   return 1;
}

/* What a draw arms before it runs the pipeline (TNLcontext), and what the
 * vertex stage's store holds (t_vb_vertex.c). */
struct tnlr_pending {
   int armed;                     /* the coming pipeline run is a keyed draw */
   struct tnlr_key key;
   const unsigned int *src;       /* its gathered list (key.count entries) */
};

struct tnlr_store {
   int have;                      /* the store holds the outputs of key */
   struct tnlr_key key;
   unsigned int *src;             /* a copy of key's gathered list */
   unsigned int srcsize;          /* entries src holds */
};

/* the vertex stage would compute: may it hand on its store instead? */
static __inline int
tnlr_hit(const struct tnlr_pending *p, const struct tnlr_store *s)
{
   return p->armed && s->have
       && tnlr_key_equal(&s->key, s->src, &p->key, p->src);
}

/* The vertex stage computes (for any reason): from now on the store holds the
 * outputs of this run's key - or of an unkeyed draw, which nothing may reuse.
 * A gathered list longer than the copy can hold leaves the store unkeyed. */
static __inline void
tnlr_record(const struct tnlr_pending *p, struct tnlr_store *s)
{
   s->have = 0;
   if (!p->armed)
      return;
   if (p->key.gathered) {
      if (!p->src || !s->src || p->key.count > s->srcsize)
         return;
      memcpy(s->src, p->src, p->key.count * sizeof(*s->src));
   }
   memcpy(&s->key, &p->key, sizeof(s->key));
   s->have = 1;
}

/* A statistic only (TNLR_N_RECENT): a hash of the fields that tell draws
 * apart, for a table of recent keys - what a multi-entry cache (r07 T4b)
 * would have served. Never 0 (an empty slot). */
static __inline unsigned int
tnlr_stat_hash(const struct tnlr_key *k, const unsigned int *src)
{
   unsigned int h = 2166136261u, w[12];
   int i;

   w[0] = (unsigned int) (unsigned long) k->buf;
   w[1] = (unsigned int) (unsigned long) k->offset;
   w[2] = k->first;
   w[3] = k->count;
   w[4] = (unsigned int) k->gen ^ (unsigned int) (k->gen >> 32);
   w[5] = k->stride;
   w[6] = k->mvp[12] ^ k->mvp[0];
   w[7] = k->mvp[13] ^ k->mvp[5];
   w[8] = k->mvp[14] ^ k->mvp[10];
   w[9] = k->mvp[15] ^ k->planes;
   w[10] = (k->gathered && src && k->count) ? src[0] : 0;
   w[11] = (k->gathered && src && k->count) ? src[k->count - 1] : 0;
   for (i = 0; i < 12; i++) {
      h ^= w[i];
      h *= 16777619u;
   }
   return h ? h : 1;
}

/* A counter in decimal, for the totals line (C:\retrogl.log is written with
 * the CRT's vsnprintf, and the msvcrt of Windows 98 and XP has no %llu). out
 * must hold TNLR_DEC_LEN chars; returns out. */
#define TNLR_DEC_LEN 21
static __inline char *
tnlr_u64_dec(char *out, tnlr_u64 v)
{
   char tmp[TNLR_DEC_LEN];
   int n = 0, i = 0;

   do {
      tmp[n++] = (char) ('0' + (int) (v % 10u));
      v /= 10u;
   } while (v);
   while (n)
      out[i++] = tmp[--n];
   out[i] = '\0';
   return out;
}

#endif /* T_REUSE_H */
