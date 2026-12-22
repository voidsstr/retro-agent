/*
** h5copyplan.h - [retro3dfx COPYPLAN] the C triangle setup's per-vertex
** parameter copy, planned once per vertex layout instead of walked per float.
**
** Pure C with no Glide types and no #include, so the retro-agent repo's
** tests/native/test_glide_copyplan.c compiles THIS file.
**
** WHY. Packet-3 triangle setup sends every vertex as x, y and then one
** 32-bit word per entry of gc->tsuDataList: byte offsets into the
** application's vertex, ended by a 0 (GR_DLIST_END). 3dfx's C code walks that
** list for every float of every vertex - a load of the next offset, the copy,
** and a data-dependent branch that decides whether the loop goes on. On the
** V5 6000 in RtCW at 1024x768x16 the three walks in internal_trisetup were 58 %
** of _internal_trisetup's samples, about 9.8 % of the frame (retro-agent
** vcr-kmd/evidence/perf_1219/cull: the loop at 6e472f10 of glide3x_h5_094g_c
** is movss, mov (next offset), add, movss, test, jne).
**
** WHAT. The list changes only when _grRebuildDataList (gglide.c) writes it, so
** that is where the plan is built (h5cpBuild), from the finished list: the
** byte offset of every word in FIFO order - x at 0, y at 4, then the list up
** to its first 0, exactly where 3dfx's loop stops - and a kind:
**
**   H5CP_KIND_NONE     no plan. The consumer runs 3dfx's loop unchanged.
**                      FX_GLIDE_COPYPLAN=0 builds only this, and so does a
**                      list longer than a plan holds.
**   H5CP_KIND_GENERIC  any list: one jump into a straight-line copy of
**                      exactly nWords words, the offsets read from the plan.
**   H5CP_KIND_ICD_*    the layouts retro3dfx-gl's OpenGL ICD produces, with
**                      the offsets as constants. Its vertex (fxglidew.h,
**                      FX_PACKEDCOLOR): x 0, y 4, ooz 8, oow 12, pargb 16,
**                      s0 20, t0 24, q0 28, s1 32, t1 36, q1 40, fog 44.
**
** Every kind writes the same words, in the same order, to the same FIFO
** positions as 3dfx's loop, and stores them in ascending address order as the
** loop does. Words are copied as 32-bit integers, so every bit pattern of a
** float (NaNs included) reaches the FIFO unchanged. The consumers (gxdraw.c
** internal_trisetup and _grDrawTriangleList, gstrip.c _grDrawVertexList in
** window coordinates) keep 3dfx's loop as the H5CP_KIND_NONE branch, and
** their FIFO room checks, packet headers and fifoPtr/fifoRoom updates are
** 3dfx's own: only the words between the header and TRI_END come from here.
*/
#ifndef H5COPYPLAN_H
#define H5COPYPLAN_H

#if defined(__GNUC__)
#  define H5CP_INLINE static __inline__
/* the copies, and h5cpList around them, go inline into each consumer: a
 * call per triangle or per vertex would cost much of what the plan saves */
#  define H5CP_COPY_INLINE static __inline__ __attribute__((__always_inline__))
/* the vertex is the application's floats and the FIFO is Glide's FxU32s:
 * one may_alias word type reads and writes both without type punning */
typedef unsigned int __attribute__((__may_alias__)) h5cpWord;
#else
#  define H5CP_INLINE static __inline
#  define H5CP_COPY_INLINE static __inline
typedef unsigned int h5cpWord;
#endif

/* x, y and up to 14 parameter words. This build's list holds at most 12
 * (rgb 3, a 1, z 1, wfbi 1, w0 1, st0 2, w1 1, st1 2); a longer one gets no
 * plan, so 3dfx's loop sends it. */
#define H5CP_MAX_WORDS 16

#define H5CP_KIND_NONE     0U  /* 3dfx's tsuDataList loop */
#define H5CP_KIND_GENERIC  1U  /* any list: offsets from the plan */
#define H5CP_KIND_ICD_T1   2U  /* x y argb z  w   s0 t0          (7 words)  */
#define H5CP_KIND_ICD_T1Q  3U  /* x y argb z  w   q0 s0 t0       (8 words)  */
#define H5CP_KIND_ICD_T1F  4U  /* x y argb z  fog w  s0 t0       (8 words)  */
#define H5CP_KIND_ICD_T2   5U  /* x y argb z  w   s0 t0 s1 t1    (9 words)  */

typedef struct h5CopyPlan_s {
  unsigned int kind;                 /* H5CP_KIND_* */
  unsigned int nWords;               /* words per vertex, x and y included */
  int          src[H5CP_MAX_WORDS];  /* byte offset of each word in the vertex */
} h5CopyPlan;

/* ---- the ICD layouts, each written once ----------------------------------
 * LAYOUT(X) applies X(word index, byte offset) to every word of the vertex.
 * The same list both recognises the layout (h5cpKindOf) and copies it.
 *   T1  one texture: Wfbi from q (12), no W0 (q0 off, fog parameter off)
 *   T1Q one texture, projective: W0 from q0 (28)
 *   T1F one texture, fog coordinate: Wfbi from fog (44), W0 from q (12)
 *   T2  two textures: st1 (32, 36), no W0/W1 */
#define H5CP_ICD_T1(X)  X(0,0) X(1,4) X(2,16) X(3,8) X(4,12) X(5,20) X(6,24)
#define H5CP_ICD_T1Q(X) X(0,0) X(1,4) X(2,16) X(3,8) X(4,12) X(5,28) X(6,20) X(7,24)
#define H5CP_ICD_T1F(X) X(0,0) X(1,4) X(2,16) X(3,8) X(4,44) X(5,12) X(6,20) X(7,24)
#define H5CP_ICD_T2(X)  X(0,0) X(1,4) X(2,16) X(3,8) X(4,12) X(5,20) X(6,24) X(7,32) X(8,36)

#define H5CP_X_ONE(k, off) + 1
#define H5CP_NWORDS(LAYOUT) (0 LAYOUT(H5CP_X_ONE))
#define H5CP_LD(v, off) (*(const h5cpWord *)((v) + (off)))
#define H5CP_X_COPY(k, off) d[k] = H5CP_LD(v, off);

/* FX_GLIDE_COPYPLAN: only "0" turns the plan off; unset or anything else is on */
H5CP_INLINE unsigned int
h5cpEnvOn(const char *env)
{
  return !(env && (env[0] == '0') && (env[1] == '\0'));
}

/* the kind for a finished plan: an ICD layout when every offset matches it */
H5CP_INLINE unsigned int
h5cpKindOf(const int *s, unsigned int n)
{
#define H5CP_X_EQ(k, off) && (s[k] == (off))
  if ((n == H5CP_NWORDS(H5CP_ICD_T1))  H5CP_ICD_T1(H5CP_X_EQ))  return H5CP_KIND_ICD_T1;
  if ((n == H5CP_NWORDS(H5CP_ICD_T1Q)) H5CP_ICD_T1Q(H5CP_X_EQ)) return H5CP_KIND_ICD_T1Q;
  if ((n == H5CP_NWORDS(H5CP_ICD_T1F)) H5CP_ICD_T1F(H5CP_X_EQ)) return H5CP_KIND_ICD_T1F;
  if ((n == H5CP_NWORDS(H5CP_ICD_T2))  H5CP_ICD_T2(H5CP_X_EQ))  return H5CP_KIND_ICD_T2;
#undef H5CP_X_EQ
  return H5CP_KIND_GENERIC;
}

/* Build the plan for a 0-terminated tsuDataList. on == 0 (FX_GLIDE_COPYPLAN=0)
 * leaves H5CP_KIND_NONE, and so does a list longer than H5CP_MAX_WORDS - 2. */
H5CP_INLINE void
h5cpBuild(h5CopyPlan *p, const int *dlist, unsigned int on)
{
  unsigned int n = 2, k;

  p->kind = H5CP_KIND_NONE;
  p->nWords = 0;
  if (!on) return;

  p->src[0] = 0;  /* x: FARRAY(v, 0) */
  p->src[1] = 4;  /* y: FARRAY(v, sizeof(float)) */
  for (k = 0; dlist[k] != 0; k++) {  /* GR_DLIST_END: where 3dfx's loop stops */
    if (n >= H5CP_MAX_WORDS) return;
    p->src[n++] = dlist[k];
  }
  p->nWords = n;
  p->kind = h5cpKindOf(p->src, n);
}

/* ---- the copies: each returns the FIFO pointer past what it wrote ------- */

/* any plan: n words, ascending, with no branch that depends on the data */
H5CP_COPY_INLINE h5cpWord *
h5cpCopyN(h5cpWord *d, const unsigned char *v, const int *s, unsigned int n)
{
  d += n;
  s += n;
  switch (n) {
  case 16: d[-16] = H5CP_LD(v, s[-16]); /* fall through */
  case 15: d[-15] = H5CP_LD(v, s[-15]); /* fall through */
  case 14: d[-14] = H5CP_LD(v, s[-14]); /* fall through */
  case 13: d[-13] = H5CP_LD(v, s[-13]); /* fall through */
  case 12: d[-12] = H5CP_LD(v, s[-12]); /* fall through */
  case 11: d[-11] = H5CP_LD(v, s[-11]); /* fall through */
  case 10: d[-10] = H5CP_LD(v, s[-10]); /* fall through */
  case 9:  d[-9]  = H5CP_LD(v, s[-9]);  /* fall through */
  case 8:  d[-8]  = H5CP_LD(v, s[-8]);  /* fall through */
  case 7:  d[-7]  = H5CP_LD(v, s[-7]);  /* fall through */
  case 6:  d[-6]  = H5CP_LD(v, s[-6]);  /* fall through */
  case 5:  d[-5]  = H5CP_LD(v, s[-5]);  /* fall through */
  case 4:  d[-4]  = H5CP_LD(v, s[-4]);  /* fall through */
  case 3:  d[-3]  = H5CP_LD(v, s[-3]);  /* fall through */
  case 2:  d[-2]  = H5CP_LD(v, s[-2]);  /* fall through */
  case 1:  d[-1]  = H5CP_LD(v, s[-1]);  /* fall through */
  default: break;
  }
  return d;
}

H5CP_COPY_INLINE h5cpWord *
h5cpCopyIcdT1(h5cpWord *d, const unsigned char *v)
{
  H5CP_ICD_T1(H5CP_X_COPY)
  return d + H5CP_NWORDS(H5CP_ICD_T1);
}

H5CP_COPY_INLINE h5cpWord *
h5cpCopyIcdT1Q(h5cpWord *d, const unsigned char *v)
{
  H5CP_ICD_T1Q(H5CP_X_COPY)
  return d + H5CP_NWORDS(H5CP_ICD_T1Q);
}

H5CP_COPY_INLINE h5cpWord *
h5cpCopyIcdT1F(h5cpWord *d, const unsigned char *v)
{
  H5CP_ICD_T1F(H5CP_X_COPY)
  return d + H5CP_NWORDS(H5CP_ICD_T1F);
}

H5CP_COPY_INLINE h5cpWord *
h5cpCopyIcdT2(h5cpWord *d, const unsigned char *v)
{
  H5CP_ICD_T2(H5CP_X_COPY)
  return d + H5CP_NWORDS(H5CP_ICD_T2);
}

/* nv vertices from an array of vertex pointers, in array order: one dispatch
 * on the kind, then a straight-line copy per vertex. Every consumer sends its
 * vertices through here (internal_trisetup its three, the list emitters up to
 * 15); the plan's kind must not be H5CP_KIND_NONE. */
H5CP_COPY_INLINE h5cpWord *
h5cpList(const h5CopyPlan *p, h5cpWord *d, const void *const *vl, unsigned int nv)
{
  unsigned int k;

  switch (p->kind) {
  case H5CP_KIND_ICD_T1:
    for (k = 0; k < nv; k++) d = h5cpCopyIcdT1(d, (const unsigned char *)vl[k]);
    return d;
  case H5CP_KIND_ICD_T1Q:
    for (k = 0; k < nv; k++) d = h5cpCopyIcdT1Q(d, (const unsigned char *)vl[k]);
    return d;
  case H5CP_KIND_ICD_T1F:
    for (k = 0; k < nv; k++) d = h5cpCopyIcdT1F(d, (const unsigned char *)vl[k]);
    return d;
  case H5CP_KIND_ICD_T2:
    for (k = 0; k < nv; k++) d = h5cpCopyIcdT2(d, (const unsigned char *)vl[k]);
    return d;
  default:
    for (k = 0; k < nv; k++) d = h5cpCopyN(d, (const unsigned char *)vl[k], p->src, p->nWords);
    return d;
  }
}

#endif /* H5COPYPLAN_H */
