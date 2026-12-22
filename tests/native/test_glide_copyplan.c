/* test_glide_copyplan.c
 *
 * h5 Glide COPYPLAN (2026-12-21, clean-room lane; fork voidsstr/retro3dfx-glide branch
 * retro3dfx-094j-copyplan, on 094i 2b5366c; header glide3x/h5/glide3/src/h5copyplan.h).
 *
 * The C packet-3 triangle setup sends each vertex as x, y and then one 32-bit word per
 * entry of gc->tsuDataList (byte offsets into the vertex, ended by a 0, GR_DLIST_END).
 * 3dfx's code walks that list for every float of every vertex: gxdraw.c internal_trisetup
 * (its three loops), gxdraw.c _grDrawTriangleList (TRILIST) and gstrip.c _grDrawVertexList
 * (window coordinates). On the V5 6000 in RtCW the three internal_trisetup walks were 58 %
 * of the function, about 9.8 % of the frame (vcr-kmd/evidence/perf_1219/cull). COPYPLAN
 * builds a plan where the list is built - gglide.c _grRebuildDataList calls h5cpBuild - and
 * the consumers copy from the plan (h5cpList); FX_GLIDE_COPYPLAN=0 (read once in gpci.c
 * _GlideInitEnvironment) leaves every plan H5CP_KIND_NONE and every consumer on 3dfx's loop.
 *
 * What this test pins, against 3dfx's own loops written out as they are in the source
 * (the OLD behaviour) and the plan (the NEW):
 *
 * - every list _grRebuildDataList can build, for every paramIndex _grUpdateParamIndex can
 *   produce (all 256 subsets of its eight bits, a superset) x float/packed colour x
 *   depth-float x window/clip x fog-coordinate x q0 x q1, over the ICD's layouts, Glide 2's
 *   GrVertex (g2on3) and random layouts: the plan writes exactly the words 3dfx's loop
 *   writes, in the same order, to the same FIFO positions, nothing before and nothing
 *   after, and returns the same FIFO pointer - for 1 to 15 vertices, random vertex data
 *   with NaN, signalling-NaN, infinity, denormal and -0 bit patterns;
 * - the plan never reads the list while it copies (a list overwritten after the build
 *   changes nothing it writes) - that is the work it removes - while 3dfx's loop does;
 * - the ICD's four layouts get their straight-line copies (one texture, projective,
 *   fog coordinate, two textures), and no other list does;
 * - the plan stops where 3dfx's loop stops: at the FIRST 0 (a parameter whose offset is 0);
 * - every list this build makes fits a plan (at most 12 entries); a longer list - 15 or
 *   more entries, which this build never makes - gets H5CP_KIND_NONE, 3dfx's loop;
 * - FX_GLIDE_COPYPLAN: only "0" turns it off, and off is H5CP_KIND_NONE for every list.
 *
 * TRUE SOURCE: h5copyplan.h when this checkout's fork clone has a branch with it checked
 * out, else the pinned copy tests/native/h5copyplan_pin.h (tests/python/
 * test_h5_glide_copyplan.py checks the pin is the fork's header byte for byte, and runs the
 * real consumer code from gxdraw.c and gstrip.c against 3dfx's code in a host harness).
 */
#include "munit.h"
#include <string.h>
#include <stdint.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/h5copyplan.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/h5copyplan.h"
#    define H5CP_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide h5copyplan.h"
#  endif
#endif
#ifndef H5COPYPLAN_H
#  include "h5copyplan_pin.h"
#  define H5CP_FROM "pinned copy: tests/native/h5copyplan_pin.h"
#endif

/* ---- 3dfx's macros, as this build defines them --------------------------------------- */
typedef uint32_t FxU32;                                 /* a 32-bit FIFO word */
#define GR_DLIST_END 0x00                               /* fxglide.h */
#define FARRAY(p,i)    (*(float *)((i)+(long)(p)))      /* fxglide.h */
#define SET(d,s) d = s                                  /* incsrc/fxhal.h, x86 */
#define SETF(d,s) (*(float *)&(d)) = s                  /* incsrc/fxhal.h, x86 */
#define SET_FIFO(d,s) SET(d,s)                          /* fxcmd.h, !SET_BSWAP */
#define SETF_FIFO(d,s) SETF(d,s)
#define TRI_SETF(__val) do { SETF_FIFO(*tPackPtr++, (__val)); } while (0) /* fxcmd.h, release */

/* ---- the OLD behaviour: 3dfx's loops ------------------------------------------------- */

/* gxdraw.c internal_trisetup (!FAST_C_CLIP): one of its three per-vertex loops, as is */
static FxU32 *old_trisetup_vertex(FxU32 *tPackPtr, const void *a, const int *tsuDataList)
{
    FxU32 dataElem, i;
    TRI_SETF(FARRAY(a, 0));
    TRI_SETF(FARRAY(a, sizeof(float)));
    dataElem = 0;
    i = tsuDataList[dataElem];
    while (i != GR_DLIST_END) {
        TRI_SETF(FARRAY(a, i));
        dataElem++;
        i = tsuDataList[dataElem];
    }
    return tPackPtr;
}

/* internal_trisetup: a, b, c */
static FxU32 *old_trisetup(FxU32 *t, const void *a, const void *b, const void *c, const int *dl)
{
    t = old_trisetup_vertex(t, a, dl);
    t = old_trisetup_vertex(t, b, dl);
    return old_trisetup_vertex(t, c, dl);
}

/* gxdraw.c _grDrawTriangleList (TRILIST): its vertex loop, as is (FxU32 copies) */
static FxU32 *old_trilist(FxU32 *tPackPtr, const void *const *v, FxU32 nv, const int *tsuDataList)
{
    FxU32 k;
    for (k = 0; k < nv; k++) {
        const FxU32 *vp = (const FxU32 *)v[k];
        FxU32 dataElem = 0, i = tsuDataList[0];
        SET_FIFO(*tPackPtr++, vp[0]);
        SET_FIFO(*tPackPtr++, vp[1]);
        while (i != GR_DLIST_END) {
            SET_FIFO(*tPackPtr++, *(const FxU32 *)((const unsigned char *)vp + i));
            i = tsuDataList[++dataElem];
        }
    }
    return tPackPtr;
}

/* gstrip.c _grDrawVertexList (window coordinates): its vertex loop on the vertices the
 * pointer walk yields, as is (TRI_SETF copies) */
static FxU32 *old_vertexlist(FxU32 *tPackPtr, const void *const *v, FxU32 nv, const int *tsuDataList)
{
    FxU32 k;
    for (k = 0; k < nv; k++) {
        FxU32 i;
        FxU32 dataElem;
        const float *vPtr = (const float *)v[k];
        TRI_SETF(FARRAY(vPtr, 0));
        dataElem = 0;
        TRI_SETF(FARRAY(vPtr, 4));
        i = tsuDataList[dataElem];
        while (i != GR_DLIST_END) {
            TRI_SETF(FARRAY(vPtr, i));
            dataElem++;
            i = tsuDataList[dataElem];
        }
    }
    return tPackPtr;
}

/* ---- gglide.c _grRebuildDataList, the list this build makes ---------------------------
 * The GLIDE_HW_TRI_SETUP && GLIDE_PACKET3_TRI_SETUP && GLIDE3 path (no FAST_C_CLIP,
 * GLIDE3_SCALER or GLIDE_FP_CLAMP_TEX), the paramIndex bits STATE_REQUIRES_* (fxglide.h). */
#define P_DRGB    0x01u
#define P_ALPHA   0x02u
#define P_OOZ     0x04u
#define P_OOW_FBI 0x08u
#define P_W_TMU0  0x10u
#define P_ST_TMU0 0x20u
#define P_W_TMU1  0x40u
#define P_ST_TMU1 0x80u

typedef struct {            /* gc->state.vData offsets, from grVertexLayout */
    int rgb, a, pargb, z, q, w, fog, q0, q1, st0, st1;
} vlayout_t;

typedef struct {
    unsigned paramIndex;    /* gc->state.paramIndex (_grUpdateParamIndex) */
    int colorFloat;         /* vData.colorType == GR_FLOAT */
    int depthFloat;         /* shadow.fbzMode & SST_DEPTH_FLOAT_SEL */
    int window;             /* coordinate_space_mode == GR_WINDOW_COORDS */
    int fogOn, q0On, q1On;  /* fogInfo / q0Info / q1Info .mode == GR_PARAM_ENABLE */
} lstate_t;

/* the entries before the terminator; dl[n] = 0 as the source writes it */
static int rebuild_list(int *dl, const lstate_t *s, const vlayout_t *o)
{
    const unsigned i = s->paramIndex;
    int n = 0;
    if (i & P_DRGB) {
        if (s->colorFloat) {
            dl[n++] = o->rgb;
            dl[n++] = o->rgb + 4;   /* GR_COLOR_OFFSET_GREEN */
            dl[n++] = o->rgb + 8;   /* GR_COLOR_OFFSET_BLUE */
        } else {
            dl[n++] = o->pargb;
        }
    }
    if (i & P_ALPHA) {
        if (s->colorFloat) dl[n++] = o->a;
        else if (!(i & P_DRGB)) dl[n++] = o->pargb;
    }
    if (i & P_OOZ) dl[n++] = (s->depthFloat && s->window) ? o->q : o->z;
    if (i & P_OOW_FBI) dl[n++] = (s->fogOn && s->window) ? o->fog : o->q;
    if (i & P_W_TMU0) dl[n++] = s->q0On ? o->q0 : (s->window ? o->q : o->w);
    if (i & P_ST_TMU0) { dl[n++] = o->st0; dl[n++] = o->st0 + 4; /* GR_TEXTURE_OFFSET_T */ }
    if (i & P_W_TMU1) dl[n++] = s->q1On ? o->q1 : (s->window ? o->q : o->w);
    if (i & P_ST_TMU1) { dl[n++] = o->st1; dl[n++] = o->st1 + 4; }
    dl[n] = 0;
    return n;
}

/* retro3dfx-gl fxglidew.h, FX_PACKEDCOLOR (its default): x 0, y 4, ooz 8, oow 12,
 * pargb 16, s0 20, t0 24, q0 28, s1 32, t1 36, q1 40, fog 44, pspec 48 (fxglidew.c
 * fxSetupVertexLayout; rgb/a are not used by the packed build). */
static const vlayout_t ICD = { 52, 56, 16, 8, 12, 12, 44, 28, 40, 20, 32 };
/* the ICD's specular pass: PARGB from pspec (fxtris.c) */
static const vlayout_t ICD_SPEC = { 52, 56, 48, 8, 12, 12, 44, 28, 40, 20, 32 };
/* g2on3 (Glide 2 over our h5 Glide 3): Glide 2's GrVertex, float colour - x 0, rgb 12,
 * ooz 24, a 28, oow 32, st0 36, q0 44, st1 48, q1 56 (patches/glide2-g2on3, G2V_OFF_*) */
static const vlayout_t G2ON3 = { 12, 28, 12, 24, 32, 32, 60, 44, 56, 36, 48 };

/* ---- vertices and FIFOs ---------------------------------------------------------------- */
#define VTX_BYTES 256
#define NVTX 15
#define FIFO_WORDS (8 + NVTX * H5CP_MAX_WORDS + 8)
#define GUARD 0xA5A5F00Du

static unsigned char vpool[NVTX][VTX_BYTES] __attribute__((aligned(16)));
static FxU32 fifo_old[FIFO_WORDS], fifo_new[FIFO_WORDS];
static uint32_t rng = 0x2545F491u;

static uint32_t rnd(void)
{
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return rng;
}

/* float bit patterns a copy through the FPU could change: NaNs (quiet, signalling,
 * negative, all ones), infinities, denormals, -0, the smallest normal */
static const uint32_t SPECIAL[] = { 0x7FC00000u, 0x7F800001u, 0x7FBFFFFFu, 0xFF800001u,
                                    0xFFFFFFFFu, 0x7F800000u, 0xFF800000u, 0x00000001u,
                                    0x807FFFFFu, 0x80000000u, 0x00800000u, 0x00000000u };

static void fill_vertices(void)
{
    int v, w;
    for (v = 0; v < NVTX; v++)
        for (w = 0; w < VTX_BYTES / 4; w++) {
            uint32_t x = rnd();
            if ((x & 7u) == 0) x = SPECIAL[(x >> 3) % (sizeof SPECIAL / sizeof SPECIAL[0])];
            memcpy(&vpool[v][w * 4], &x, 4);
        }
}

static int fifo_used = FIFO_WORDS;  /* the words guard_fifos fills and same_fifo compares */

static void guard_fifos(void)
{
    int k;
    for (k = 0; k < fifo_used; k++) fifo_old[k] = fifo_new[k] = GUARD;
}

/* the FIFO of both runs, word for word (what was written and the guard words around it),
 * and the pointer each returned */
static int same_fifo(const FxU32 *end_old, const FxU32 *end_new)
{
    return (end_old - fifo_old) == (end_new - fifo_new) &&
           memcmp(fifo_old, fifo_new, sizeof fifo_old[0] * (size_t)fifo_used) == 0;
}

/* one list through all three consumers' copies, for each vertex count in nvs (0-ended),
 * and internal_trisetup's a, b, c; returns the number of mismatches */
static const FxU32 NV_ALL[] = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0 };
static const FxU32 NV_FEW[] = { 1, 2, 3, 15, 0 };

static int check_list_nv(const int *dl, const h5CopyPlan *p, const FxU32 *nvs)
{
    const void *vl[NVTX];
    int bad = 0;
    FxU32 nv, k;
    const FxU32 *eo, *en;

    for (; (nv = *nvs) != 0; nvs++) {
        for (k = 0; k < nv; k++) vl[k] = vpool[(k * 7u + nv) % NVTX];
        fifo_used = (int)(1 + nv * H5CP_MAX_WORDS + 8);

        guard_fifos();      /* _grDrawTriangleList: after the header word, nv vertices */
        eo = old_trilist(fifo_old + 1, vl, nv, dl);
        en = (const FxU32 *)h5cpList(p, (h5cpWord *)(fifo_new + 1), vl, nv);
        bad += !same_fifo(eo, en);

        guard_fifos();      /* _grDrawVertexList */
        eo = old_vertexlist(fifo_old + 1, vl, nv, dl);
        en = (const FxU32 *)h5cpList(p, (h5cpWord *)(fifo_new + 1), vl, nv);
        bad += !same_fifo(eo, en);
    }
    fifo_used = (int)(1 + 3 * H5CP_MAX_WORDS + 8);
    guard_fifos();          /* internal_trisetup: a, b, c (a repeated vertex, as a fan can) */
    eo = old_trisetup(fifo_old + 1, vpool[3], vpool[11], vpool[3], dl);
    vl[0] = vpool[3]; vl[1] = vpool[11]; vl[2] = vpool[3];
    en = (const FxU32 *)h5cpList(p, (h5cpWord *)(fifo_new + 1), vl, 3);
    bad += !same_fifo(eo, en);
    fifo_used = FIFO_WORDS;
    return bad;
}

static int check_list(const int *dl, const h5CopyPlan *p)
{
    return check_list_nv(dl, p, NV_ALL);
}

/* the distinct lists already copied for the current layout (many states repeat a list) */
#define SEEN_SLOTS (1u << 16)
static int seen_list[SEEN_SLOTS][13];
static unsigned seen_gen[SEEN_SLOTS], cur_gen;

static int seen_before(const int *dl, int n)
{
    uint32_t h = 2166136261u;
    int j;
    for (j = 0; j < n; j++) h = (h ^ (uint32_t)dl[j]) * 16777619u;
    h = (h ^ (uint32_t)n) * 16777619u;
    for (;; h++) {
        unsigned slot = h & (SEEN_SLOTS - 1u);
        if (seen_gen[slot] != cur_gen) {
            seen_gen[slot] = cur_gen;
            seen_list[slot][0] = n;
            memcpy(&seen_list[slot][1], dl, sizeof dl[0] * (size_t)n);
            return 0;
        }
        if (seen_list[slot][0] == n && memcmp(&seen_list[slot][1], dl, sizeof dl[0] * (size_t)n) == 0)
            return 1;
    }
}

static int list_len(const int *dl)
{
    int n = 0;
    while (dl[n]) n++;
    return n;
}

static void random_layout(vlayout_t *o)
{
    /* multiples of 4 below VTX_BYTES - 12 (rgb + 8 and st + 4 stay inside the vertex);
     * one in eight is 0, a parameter at offset 0 */
#define ROFF() ((rnd() & 7u) == 0 ? 0 : (int)(4u * (rnd() % ((VTX_BYTES - 12) / 4))))
    o->rgb = ROFF(); o->a = ROFF(); o->pargb = ROFF(); o->z = ROFF(); o->q = ROFF();
    o->w = ROFF(); o->fog = ROFF(); o->q0 = ROFF(); o->q1 = ROFF();
    o->st0 = ROFF(); o->st1 = ROFF();
#undef ROFF
}

/* ---- the tests ------------------------------------------------------------------------- */

/* gglide.c _grRebuildDataList + the three consumers: every list, word for word */
TEST(every_list_the_rebuild_makes_is_copied_word_for_word) {
    static const vlayout_t *named[] = { &ICD, &ICD_SPEC, &G2ON3 };
    unsigned kinds[8] = { 0 };
    unsigned states = 0, lists = 0, bad = 0, too_long = 0, unplanned = 0, maxlen = 0;
    int layout;

    fill_vertices();
    for (layout = 0; layout < 3 + 40; layout++) {
        vlayout_t o;
        unsigned st;
        if (layout < 3) o = *named[layout];
        else random_layout(&o);
        cur_gen++;
        for (st = 0; st < 256u * 64u; st++) {
            lstate_t s;
            int dl[48];
            h5CopyPlan p, off;
            unsigned n;
            s.paramIndex = st & 0xFFu;
            s.colorFloat = (st >> 8) & 1;  s.depthFloat = (st >> 9) & 1;
            s.window = (st >> 10) & 1;     s.fogOn = (st >> 11) & 1;
            s.q0On = (st >> 12) & 1;       s.q1On = (st >> 13) & 1;
            n = (unsigned)rebuild_list(dl, &s, &o);
            states++;
            if (n > maxlen) maxlen = n;
            too_long += n > 12;
            h5cpBuild(&p, dl, 1);
            h5cpBuild(&off, dl, 0);
            unplanned += p.kind == H5CP_KIND_NONE;
            bad += off.kind != H5CP_KIND_NONE || off.nWords != 0;
            kinds[p.kind & 7u]++;
            if (p.kind == H5CP_KIND_NONE || n > 12 || seen_before(dl, (int)n)) continue;
            /* each distinct list once: 1..15 vertices on the named layouts, 1, 2, 3 and 15
             * on the random ones */
            bad += (unsigned)check_list_nv(dl, &p, layout < 3 ? NV_ALL : NV_FEW);
            lists++;
        }
    }
    printf("    %u states, %u distinct lists copied; plans by kind: generic %u, icd-t1 %u,"
           " icd-t1q %u, icd-t1f %u, icd-t2 %u; longest list %u\n", states, lists,
           kinds[H5CP_KIND_GENERIC], kinds[H5CP_KIND_ICD_T1], kinds[H5CP_KIND_ICD_T1Q],
           kinds[H5CP_KIND_ICD_T1F], kinds[H5CP_KIND_ICD_T2], maxlen);
    CHECK_EQ_U(bad, 0u);
    CHECK_EQ_U(too_long, 0u);      /* at most 12 entries: rgb 3, a, z, wfbi, w0, st0 2, w1, st1 2 */
    CHECK_EQ_U(maxlen, 12u);
    CHECK_EQ_U(unplanned, 0u);     /* so every list this build makes gets a plan */
    CHECK(kinds[H5CP_KIND_GENERIC] > 0, "the generic copy ran");
    CHECK(kinds[H5CP_KIND_ICD_T1] > 0 && kinds[H5CP_KIND_ICD_T1Q] > 0 &&
          kinds[H5CP_KIND_ICD_T1F] > 0 && kinds[H5CP_KIND_ICD_T2] > 0,
          "each straight-line ICD copy ran");
    CHECK(lists > 10000u, "enough distinct lists were copied");
}

/* fxglidew.c's layouts reach the straight-line copies (and those copy what the plan says) */
TEST(the_icd_layouts_take_their_straight_line_copies) {
    struct { unsigned pi; int fog, q0; unsigned kind; int want[8]; } c[] = {
        /* one texture: Wfbi is q, W0 dropped by _grUpdateParamIndex (fog param off, q0 off) */
        { P_DRGB | P_ALPHA | P_OOZ | P_OOW_FBI | P_ST_TMU0, 0, 0, H5CP_KIND_ICD_T1,
          { 16, 8, 12, 20, 24, 0 } },
        /* projective texture: W0 from q0 */
        { P_DRGB | P_ALPHA | P_OOZ | P_OOW_FBI | P_W_TMU0 | P_ST_TMU0, 0, 1, H5CP_KIND_ICD_T1Q,
          { 16, 8, 12, 28, 20, 24, 0 } },
        /* fog coordinate (fxsetup.c GR_PARAM_FOG_EXT): Wfbi from fog, W0 kept from q */
        { P_DRGB | P_ALPHA | P_OOZ | P_OOW_FBI | P_W_TMU0 | P_ST_TMU0, 1, 0, H5CP_KIND_ICD_T1F,
          { 16, 8, 44, 12, 20, 24, 0 } },
        /* two textures */
        { P_DRGB | P_ALPHA | P_OOZ | P_OOW_FBI | P_ST_TMU0 | P_ST_TMU1, 0, 0, H5CP_KIND_ICD_T2,
          { 16, 8, 12, 20, 24, 32, 36, 0 } },
    };
    unsigned k;
    fill_vertices();
    for (k = 0; k < sizeof c / sizeof c[0]; k++) {
        lstate_t s = { c[k].pi, 0, 0, 1, c[k].fog, c[k].q0, 0 };
        int dl[48], j, n;
        h5CopyPlan p;
        n = rebuild_list(dl, &s, &ICD);
        CHECK_EQ_I(n, list_len(c[k].want));
        for (j = 0; j <= n; j++) CHECK_EQ_I(dl[j], c[k].want[j]);
        h5cpBuild(&p, dl, 1);
        CHECK_EQ_U(p.kind, c[k].kind);
        CHECK_EQ_U(p.nWords, 2u + (unsigned)n);
        CHECK_EQ_I(p.src[0], 0);
        CHECK_EQ_I(p.src[1], 4);
        for (j = 0; j < n; j++) CHECK_EQ_I(p.src[2 + j], dl[j]);
        CHECK_EQ_I(check_list(dl, &p), 0);
    }
    /* depth off (2D/UI) and the specular pass are other lists: the generic copy */
    {
        lstate_t s = { P_DRGB | P_ALPHA | P_OOW_FBI | P_ST_TMU0, 0, 0, 1, 0, 0, 0 };
        int dl[48];
        h5CopyPlan p;
        rebuild_list(dl, &s, &ICD);
        h5cpBuild(&p, dl, 1);
        CHECK_EQ_U(p.kind, H5CP_KIND_GENERIC);
        s.paramIndex = P_DRGB | P_ALPHA | P_OOZ | P_OOW_FBI | P_ST_TMU0;
        rebuild_list(dl, &s, &ICD_SPEC);
        h5cpBuild(&p, dl, 1);
        CHECK_EQ_U(p.kind, H5CP_KIND_GENERIC);
        CHECK_EQ_I(check_list(dl, &p), 0);
    }
}

/* an ICD kind is chosen only for its exact layout: any one offset moved, or one word more
 * or fewer, is the generic copy */
TEST(a_layout_is_an_icd_kind_only_when_every_offset_matches) {
    static const int lay[4][10] = {
        { 16, 8, 12, 20, 24, 0 },
        { 16, 8, 12, 28, 20, 24, 0 },
        { 16, 8, 44, 12, 20, 24, 0 },
        { 16, 8, 12, 20, 24, 32, 36, 0 } };
    static const unsigned kind[4] = { H5CP_KIND_ICD_T1, H5CP_KIND_ICD_T1Q,
                                      H5CP_KIND_ICD_T1F, H5CP_KIND_ICD_T2 };
    int l, j, n, dl[16];
    h5CopyPlan p;
    fill_vertices();
    for (l = 0; l < 4; l++) {
        n = list_len(lay[l]);
        for (j = 0; j < n; j++) {
            memcpy(dl, lay[l], sizeof dl[0] * 10u);
            dl[j] += 4;                       /* one offset moved */
            h5cpBuild(&p, dl, 1);
            CHECK_EQ_U(p.kind, H5CP_KIND_GENERIC);
            CHECK_EQ_I(check_list(dl, &p), 0);
        }
        memcpy(dl, lay[l], sizeof dl[0] * 10u);
        dl[n] = 52; dl[n + 1] = 0;            /* one word more */
        h5cpBuild(&p, dl, 1);
        CHECK_EQ_U(p.kind, H5CP_KIND_GENERIC);
        CHECK_EQ_I(check_list(dl, &p), 0);
        memcpy(dl, lay[l], sizeof dl[0] * 10u);
        dl[n - 1] = 0;                        /* one word fewer */
        h5cpBuild(&p, dl, 1);
        CHECK_EQ_U(p.kind, H5CP_KIND_GENERIC);
        CHECK_EQ_I(check_list(dl, &p), 0);
        memcpy(dl, lay[l], sizeof dl[0] * 10u);
        h5cpBuild(&p, dl, 1);
        CHECK_EQ_U(p.kind, kind[l]);
    }
}

/* the copy reads only the plan: the list overwritten after h5cpBuild (as nothing but
 * _grRebuildDataList, which rebuilds the plan with it, ever does) changes nothing the
 * plan writes - while 3dfx's loop, which reads the list for every word, follows it */
TEST(the_plan_never_reads_the_list_while_it_copies) {
    lstate_t s = { P_DRGB | P_ALPHA | P_OOZ | P_OOW_FBI | P_ST_TMU0 | P_ST_TMU1, 1, 0, 1, 0, 0, 0 };
    int dl[48], before[48], j;
    h5CopyPlan p;
    const void *vl[3];
    FxU32 *eo, *en;
    fill_vertices();
    rebuild_list(dl, &s, &G2ON3);           /* float colour: the generic copy */
    memcpy(before, dl, sizeof dl);
    h5cpBuild(&p, dl, 1);
    CHECK_EQ_U(p.kind, H5CP_KIND_GENERIC);
    vl[0] = vpool[1]; vl[1] = vpool[2]; vl[2] = vpool[4];

    guard_fifos();
    eo = old_trilist(fifo_old + 1, vl, 3, before);
    for (j = 0; j < 48; j++) dl[j] = 4 * (j % 5) + 4;   /* no terminator at all */
    en = (FxU32 *)h5cpList(&p, (h5cpWord *)(fifo_new + 1), vl, 3);
    CHECK(same_fifo(eo, en), "the plan still writes the list it was built from");

    /* the old loop on the overwritten list (now terminated) writes something else */
    dl[3] = 0;
    guard_fifos();
    eo = old_trilist(fifo_old + 1, vl, 3, dl);
    en = (FxU32 *)h5cpList(&p, (h5cpWord *)(fifo_new + 1), vl, 3);
    CHECK(!same_fifo(eo, en), "3dfx's loop follows the list it reads");
}

/* a parameter at offset 0 ends 3dfx's loop there; the plan ends at the same word */
TEST(the_plan_stops_where_3dfx_s_loop_stops) {
    vlayout_t o = ICD;
    lstate_t s = { P_DRGB | P_ALPHA | P_OOZ | P_OOW_FBI | P_ST_TMU0 | P_ST_TMU1, 0, 0, 1, 0, 0, 0 };
    int dl[48], n;
    h5CopyPlan p;
    fill_vertices();
    o.z = 0;                                 /* Z enabled at offset 0 */
    n = rebuild_list(dl, &s, &o);
    CHECK_EQ_I(n, 7);
    CHECK_EQ_I(dl[1], 0);                    /* the second entry is a 0 */
    h5cpBuild(&p, dl, 1);
    CHECK_EQ_U(p.nWords, 3u);                /* x, y, pargb: where the loop stops */
    CHECK_EQ_U(p.kind, H5CP_KIND_GENERIC);
    CHECK_EQ_I(check_list(dl, &p), 0);
    /* GLIDE_FP_CLAMP_TEX's second 0 after the terminator changes nothing */
    {
        int d2[8] = { 16, 8, 12, 20, 24, 0, 0, 77 };
        h5cpBuild(&p, d2, 1);
        CHECK_EQ_U(p.nWords, 7u);
        CHECK_EQ_U(p.kind, H5CP_KIND_ICD_T1);
    }
}

/* a list a plan cannot hold is left to 3dfx's loop */
TEST(a_list_longer_than_a_plan_holds_is_left_to_3dfx_s_loop) {
    int dl[64], n, j;
    h5CopyPlan p;
    fill_vertices();
    for (n = 0; n <= 47; n++) {
        for (j = 0; j < n; j++) dl[j] = 4 * ((j * 5) % 60) + 8;
        dl[n] = 0;
        h5cpBuild(&p, dl, 1);
        if (n + 2 <= H5CP_MAX_WORDS) {
            CHECK(p.kind != H5CP_KIND_NONE, "a list up to 14 entries is planned");
            CHECK_EQ_U(p.nWords, (unsigned)n + 2u);
            CHECK_EQ_I(check_list(dl, &p), 0);
        } else {
            CHECK_EQ_U(p.kind, H5CP_KIND_NONE);   /* 15 entries and up */
        }
    }
    CHECK_EQ_I(H5CP_MAX_WORDS, 16);
}

/* every 32-bit pattern reaches the FIFO unchanged, as 3dfx's float copy delivers it */
TEST(every_bit_pattern_reaches_the_fifo_unchanged) {
    int dl[16] = { 16, 8, 12, 20, 24, 32, 36, 0 };
    const void *vl[1];
    h5CopyPlan p;
    unsigned k, w;
    FxU32 *eo, *en;
    h5cpBuild(&p, dl, 1);
    CHECK_EQ_U(p.kind, H5CP_KIND_ICD_T2);
    for (k = 0; k < sizeof SPECIAL / sizeof SPECIAL[0]; k++) {
        for (w = 0; w < VTX_BYTES / 4; w++) memcpy(&vpool[0][w * 4], &SPECIAL[k], 4);
        vl[0] = vpool[0];
        guard_fifos();
        eo = old_vertexlist(fifo_old + 1, vl, 1, dl);
        en = (FxU32 *)h5cpList(&p, (h5cpWord *)(fifo_new + 1), vl, 1);
        CHECK(same_fifo(eo, en), "the same bits as 3dfx's float copy");
        for (w = 1; w <= 9; w++) CHECK_EQ_U(fifo_new[w], SPECIAL[k]);
        CHECK_EQ_U(fifo_new[10], GUARD);
        CHECK_EQ_U(fifo_new[0], GUARD);
    }
}

/* gpci.c _GlideInitEnvironment: _grCopyPlan = h5cpEnvOn(GETENV("FX_GLIDE_COPYPLAN")) -
 * only "0" turns it off (FX_GLIDE_TRILIST's rule); off is 3dfx's loop for every list */
TEST(only_zero_turns_it_off_and_off_is_3dfx_s_loop) {
    lstate_t s = { P_DRGB | P_ALPHA | P_OOZ | P_OOW_FBI | P_ST_TMU0, 0, 0, 1, 0, 0, 0 };
    int dl[48];
    h5CopyPlan p;
    CHECK_EQ_U(h5cpEnvOn(NULL), 1u);
    CHECK_EQ_U(h5cpEnvOn("0"), 0u);
    CHECK_EQ_U(h5cpEnvOn("1"), 1u);
    CHECK_EQ_U(h5cpEnvOn("00"), 1u);
    CHECK_EQ_U(h5cpEnvOn(""), 1u);
    CHECK_EQ_U(h5cpEnvOn("0 "), 1u);
    CHECK_EQ_U(h5cpEnvOn(" 0"), 1u);
    CHECK_EQ_U(h5cpEnvOn("2"), 1u);
    CHECK_EQ_U(h5cpEnvOn("off"), 1u);
    rebuild_list(dl, &s, &ICD);
    h5cpBuild(&p, dl, h5cpEnvOn("0"));
    CHECK_EQ_U(p.kind, H5CP_KIND_NONE);
    CHECK_EQ_U(p.nWords, 0u);
    h5cpBuild(&p, dl, h5cpEnvOn(NULL));
    CHECK_EQ_U(p.kind, H5CP_KIND_ICD_T1);
    /* a zeroed GC (a fresh or surface GC before its first _grRebuildDataList) is NONE */
    {
        h5CopyPlan z;
        memset(&z, 0, sizeof z);
        CHECK_EQ_U(z.kind, H5CP_KIND_NONE);
        CHECK_EQ_U(H5CP_KIND_NONE, 0u);
    }
}

MUNIT_MAIN("h5 Glide COPYPLAN: the per-vertex copy from a plan (" H5CP_FROM ")", {
   RUN(every_list_the_rebuild_makes_is_copied_word_for_word);
   RUN(the_icd_layouts_take_their_straight_line_copies);
   RUN(a_layout_is_an_icd_kind_only_when_every_offset_matches);
   RUN(the_plan_never_reads_the_list_while_it_copies);
   RUN(the_plan_stops_where_3dfx_s_loop_stops);
   RUN(a_list_longer_than_a_plan_holds_is_left_to_3dfx_s_loop);
   RUN(every_bit_pattern_reaches_the_fifo_unchanged);
   RUN(only_zero_turns_it_off_and_off_is_3dfx_s_loop);
})
