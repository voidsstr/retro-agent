/* fxstrip.h - [retro3dfx 0.1.102 candidate] RETROGL_STRIPS: send an indexed
 * GL_TRIANGLES list as Glide triangle strips wherever its triangles chain.
 *
 * WHY: on the V5 6000 an independent triangle costs Glide three vertices and a
 * packet header - 112 bytes with RtCW's two-texture vertex, and a copy loop per
 * vertex in the C triangle setup - while a strip triangle costs one vertex once
 * the strip has started (glidelab tris measures both, vcr-kmd/evidence/
 * perf_1220/tris). Quake III engine content is laid out for this: its curved
 * patches emit each grid row in an order that chains as one strip, and the map
 * compiler orders planar faces the same way. The ICD sends those lists as
 * GR_TRIANGLES and the chain is lost.
 *
 * WHAT IS KEPT, EXACTLY (tests/native/test_icd_strips.c checks every point):
 * - every input triangle is drawn once, as the same three vertices the same
 *   way round. A strip's triangle i is (s[i], s[i+1], s[i+2]) for even i and
 *   (s[i+1], s[i], s[i+2]) for odd i - the rule OpenGL and Glide both use - and
 *   is a ROTATION of the input triangle: only the vertex it starts from may
 *   differ, which a smooth-shaded triangle does not show (the caller sends
 *   flat-shaded draws as before);
 * - the order: a strip is a run of CONSECUTIVE input triangles and the runs
 *   keep their order, so blending and equal-depth passes draw as before;
 * - nothing else is decided here: culling and clipping stay where they were.
 *
 * Pure index arithmetic: no Mesa, no Glide, no Win32, so a host test compiles
 * this file as it is (with fxdoom3.h before it, for fxstrip_mode's words).
 * Written for this ICD (no code from any engine or driver).
 */
#ifndef FXSTRIP_H
#define FXSTRIP_H

#define FXSTRIP_NONE 0xffffffffu

/* The shortest chain sent as a strip when RETROGL_STRIPS is an on word.
 * Provisional until glidelab tris has priced a strip against a list on the
 * V5 6000; RETROGL_STRIPS=<n> sets it per run. */
#define FXSTRIP_MIN_DEFAULT 4
#define FXSTRIP_MIN_MAX     64

/* RETROGL_STRIPS -> 0 (off) or the shortest chain sent as a strip:
 *   unset, 0, off, no, false   - off (0.1.101's lists)
 *   1, on, yes, true           - FXSTRIP_MIN_DEFAULT
 *   2 .. 64                    - that many triangles
 * Anything else is off, with *known = 0 (fxdm_offon's rule: an opt-in switch
 * never turns on by accident). Needs fxdoom3.h (fxdm_offon) first. */
static __inline int
fxstrip_mode(const char *e, int *known)
{
   const char *d = e;

   while (d && (*d == ' ' || *d == '\t'))   /* blanks around it are ignored, as fxdm_word does */
      d++;
   if (d && *d >= '0' && *d <= '9') {
      int v = 0, i;
      for (i = 0; d[i] >= '0' && d[i] <= '9'; i++)
         v = i < 3 ? v * 10 + (d[i] - '0') : FXSTRIP_MIN_MAX + 1;
      while (d[i] == ' ' || d[i] == '\t')
         i++;
      if (!d[i] && v <= FXSTRIP_MIN_MAX) {
         if (known)
            *known = 1;
         return v == 1 ? FXSTRIP_MIN_DEFAULT : v;   /* 0 is off */
      }
      if (known)
         *known = 0;
      return 0;
   }
   return fxdm_offon(e, known) == FXDM_ON ? FXSTRIP_MIN_DEFAULT : 0;
}

typedef struct {
   unsigned short strip;   /* 1: a strip of `count` vertices; 0: `count` independent triangles */
   unsigned short count;
} fxstrip_run;

/* The vertex that completes triangle t (three indices) after the directed edge
 * a -> b, when t has that edge as one of its rotations; FXSTRIP_NONE when not. */
static __inline unsigned
fxstrip_next(const unsigned *t, unsigned a, unsigned b)
{
   if (t[0] == a && t[1] == b)
      return t[2];
   if (t[1] == a && t[2] == b)
      return t[0];
   if (t[2] == a && t[0] == b)
      return t[1];
   return FXSTRIP_NONE;
}

/* How many of the n triangles at tri (three indices each) chain into one strip
 * when the first is started at rotation rot (0..2): at least 1. */
static __inline int
fxstrip_len(const unsigned *tri, int n, int rot)
{
   unsigned p = tri[(rot + 1) % 3], q = tri[(rot + 2) % 3];
   int len = 1;
   while (len < n) {
      /* strip triangle `len`: (p, q, w) when even, (q, p, w) when odd */
      const unsigned w = (len & 1) ? fxstrip_next(tri + 3 * len, q, p)
                                   : fxstrip_next(tri + 3 * len, p, q);
      if (w == FXSTRIP_NONE)
         break;
      p = q;
      q = w;
      len++;
   }
   return len;
}

/* Cut n triangles (tri: 3n indices) into runs, in order: a chain of at least
 * min_len triangles (min_len >= 2) becomes a strip run of chain + 2 vertices,
 * anything shorter goes into a run of independent triangles (3 indices each).
 * out receives the runs' indices back to back (at most 3n entries), runs the
 * runs (at most n); *nout the number of indices written. A run holds at most
 * max_count entries of its own kind's count (triangles or strip vertices) -
 * pass the largest count the caller can send in one call (a strip that would
 * pass it is cut and goes on as a new strip). Returns the number of runs. */
static int
fxstrip_build(const unsigned *tri, int n, int min_len, int max_count,
              unsigned *out, int *nout, fxstrip_run *runs)
{
   int t = 0, o = 0, nr = 0;

   if (min_len < 2)
      min_len = 2;
   if (max_count > 0xffff)
      max_count = 0xffff;
   while (t < n) {
      const unsigned *t0 = tri + 3 * t;
      int rot, best = 1, best_rot = 0;
      /* the longest chain from here; a strip of best triangles has best + 2
       * vertices, and a call can carry max_count */
      for (rot = 0; rot < 3; rot++) {
         int len = fxstrip_len(t0, n - t, rot);
         if (len > max_count - 2)
            len = max_count - 2;
         if (len > best) {
            best = len;
            best_rot = rot;
         }
      }
      if (best >= min_len) {
         unsigned p = t0[(best_rot + 1) % 3], q = t0[(best_rot + 2) % 3];
         int i;
         out[o++] = t0[best_rot];
         out[o++] = p;
         out[o++] = q;
         for (i = 1; i < best; i++) {
            const unsigned w = (i & 1) ? fxstrip_next(t0 + 3 * i, q, p)
                                       : fxstrip_next(t0 + 3 * i, p, q);
            out[o++] = w;
            p = q;
            q = w;
         }
         runs[nr].strip = 1;
         runs[nr].count = (unsigned short) (best + 2);
         nr++;
         t += best;
      } else {
         if (!nr || runs[nr - 1].strip || runs[nr - 1].count >= max_count) {
            runs[nr].strip = 0;
            runs[nr].count = 0;
            nr++;
         }
         out[o++] = t0[0];
         out[o++] = t0[1];
         out[o++] = t0[2];
         runs[nr - 1].count++;
         t++;
      }
   }
   *nout = o;
   return nr;
}

#endif /* FXSTRIP_H */
