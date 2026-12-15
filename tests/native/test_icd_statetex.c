/* test_icd_statetex.c
 *
 * Guards voodoo-cleanroom ICD 0.1.88's two opt-in switches (fork retro3dfx-gl,
 * branch retro3dfx-statetex: src/mesa/drivers/glide/fxstatetex.h, wired in
 * fxsetup.c / fxsetup.h / fxglidew.c / fxddtex.c / fxapi.c):
 *
 *   RETROGL_EXT_SHADOW=1  skip a Napalm combine-extension call - and the three
 *                         grVertexLayout calls of an STW hint - whose arguments
 *                         repeat the last ones that reached Glide;
 *   RETROGL_EAGER_TEX=1   download a texture when it is specified instead of at
 *                         its first bind inside the frame loop.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries fxstatetex.h, else the pinned byte-identical copy
 * fxstatetex_pin.h beside this file; tests/python/test_icd_statetex_source.py
 * keeps the two equal and checks the ICD's wiring around them.
 *
 * A shadow is only correct if Glide is ALREADY a fixed point of every call it
 * skips. So besides the shadow's own skip/invalidate rules this file carries a
 * model of the h5 Glide routines those calls reach (retro3dfx-glide 104fa84,
 * glide3x/h5/glide3/src: gtex.c grTexColorCombineExt / grTexAlphaCombineExt /
 * grTexCombine / grConstantColorValueExt, distate.c grColorCombineExt /
 * grAlphaCombineExt / grColorCombine / grAlphaCombine, distrip.c
 * grVertexLayout, gsst.c assertDefaultState) - the per-TMU register fields as
 * hashes of the arguments that wrote them, and the tmuMaskShadow / tactmuMask /
 * tcctmuMask / passthrough bookkeeping exactly as the source does it - and
 * drives it with long random streams of the calls the ICD's Napalm texture
 * setup makes (fxsetup.h), once through the shadow and once without. The two
 * must leave Glide in the same state after every step. It also pins:
 *   - TODAY (switch off): every extended call reaches Glide, and the 0.1.52
 *     classic grTexCombine shadow can skip TMU0's passthrough grTexCombine
 *     after a multitextured setup (a pre-existing defect the switch fixes);
 *   - why the TMU pair is shadowed as a pair: a per-call shadow diverges;
 *   - the eager-download decision: off = always lazy; the placement is the
 *     one the first bind would choose; never a download that needs an eviction.
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxstatetex.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxstatetex.h"
#    define FXST_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxstatetex.h"
#  endif
#endif
#ifndef FXSTATETEX_H
#  include "fxstatetex_pin.h"
#  define FXST_FROM "pinned copy: tests/native/fxstatetex_pin.h"
#endif

/* ---- Glide enums (glide.h / g3ext.h) ---------------------------------- */
enum { CX_ZERO = 0x00, CX_TEXTURE_ALPHA = 0x01, CX_B = 0x04, CX_CONSTANT_ALPHA = 0x05,
       CX_DETAIL = 0x07, CX_ITALPHA = 0x08, CX_ITRGB = 0x09, CX_LTA = 0x0a,
       CX_LTRGB = 0x0b, CX_LODFRAC = 0x0c, CX_OTA = 0x0d, CX_OTRGB = 0x0e,
       CX_TEXTURE_RGB = 0x0f, CX_CALPHA = 0x10, CX_CCOLOR = 0x11 };
enum { FM_ZERO = 0, FM_X = 1, FM_OMX = 2, FM_NEGX = 3, FM_XMH = 4 };
enum { CF_ZERO = 0, CF_LOCAL = 1, CF_LOCAL_ALPHA = 2, CF_SCALE_OTHER = 3,
       CF_BLEND = 7, CF_BLEND_LOCAL = 9 };
enum { FAC_NONE = 0, FAC_LOCAL = 1, FAC_OTHER_ALPHA = 2, FAC_LOCAL_ALPHA = 3,
       FAC_ONE = 8 };
#define STW_W_DIFF_TMU0  0x02u
#define STW_W_DIFF_TMU1  0x08u
#define STW_ST_DIFF_TMU1 0x10u

static unsigned fnv(unsigned tag, const unsigned *k, int n)
{
    unsigned h = 2166136261u ^ tag;
    int i;
    for (i = 0; i < n; i++) { h ^= k[i] + 0x9e3779b9u; h *= 16777619u; }
    return h | 1u;   /* never 0: 0 means "cleared" */
}

/* ---- the model of h5 Glide (104fa84) ---------------------------------- */
typedef struct {
    unsigned cm_tc[2], cm_tca[2];    /* TMU combineMode TC / TCA fields      */
    unsigned tm_tc[2], tm_tca[2];    /* TMU textureMode TC / TCA bits        */
    int use_cm[2], dis_chroma[2];    /* SST_CM_USE_COMBINE_MODE, _DISABLE_CHROMA_SUBSTITUTION */
    int tcc_req_tex[2], tac_req_tex[2], tcc_req_prev[2], tac_req_prev[2];
    int tcc_cc[2], tac_cc[2];
    unsigned M, A, C, CP, AP;        /* tmuMaskShadow tactmuMask tcctmuMask tmuColor/AlphaPassthrough */
    unsigned tmu_color[2];           /* grConstantColorValueExt */
    int ext_mode;                    /* grEnableArgs.combine_ext_mode */
    unsigned cc_ext, ac_ext, cc_cl, ac_cl;   /* stored FBI combine args */
    int q0, st1, q1;                 /* vertex layout of the hinted params */
} g5;

static int g5_eq(const g5 *a, const g5 *b) { return memcmp(a, b, sizeof(*a)) == 0; }

/* gtex.c grTexColorCombineExt: masks, flags and fields */
static void g5_tcc(g5 *g, int t, const unsigned x[10])
{
    const unsigned a = x[0], am = x[1], b = x[2], bm = x[3], c = x[4], ci = x[5], d = x[6];
    const unsigned bit = 1u << t;
    unsigned btmu = 0;
    g->M &= ~bit; g->C &= ~bit; g->CP &= ~bit;
    if (a == CX_OTRGB && am == FM_X && b == CX_ZERO && bm == FM_X && c == CX_ZERO && ci &&
        d == CX_ZERO && !x[7] && !x[8] && !x[9])
        g->CP |= bit;
    g->tcc_req_prev[t] = (a == CX_OTRGB) | (a == CX_OTA) | (b == CX_OTRGB) | (b == CX_OTA) |
                         (c == CX_OTRGB) | (c == CX_OTA);
    g->tcc_req_tex[t] = (a == CX_OTRGB) | (a == CX_LTRGB) | (a == CX_OTA) | (a == CX_LTA) |
                        (b == CX_OTRGB) | (b == CX_LTRGB) | (b == CX_OTA) | (b == CX_LTA) |
                        (c == CX_OTRGB) | (c == CX_LTRGB) | (c == CX_OTA) | (c == CX_LTA) |
                        (d == CX_LTA);
    g->tcc_cc[t] = 0;
    switch (a) {
    case CX_LTRGB: case CX_LTA: g->M |= bit; break;
    case CX_CCOLOR: case CX_CALPHA: g->tcc_cc[t] = 1; g->M |= bit; break;
    default: break;
    }
    switch (b) {
    case CX_LTRGB: case CX_LTA: if (bm != FM_ZERO) g->M |= bit; btmu = bit; break;
    case CX_CCOLOR: case CX_CALPHA:
        g->tcc_cc[t] = 1; if (bm != FM_ZERO) g->M |= bit; btmu = bit; break;
    default: break;
    }
    switch (c) {
    case CX_B: g->M |= btmu; break;
    case CX_LTA: case CX_DETAIL: case CX_LODFRAC: case CX_LTRGB: g->M |= bit; break;
    case CX_CCOLOR: case CX_CALPHA: g->tcc_cc[t] = 1; g->M |= bit; break;
    default: break;
    }
    switch (d) {
    case CX_LTA: g->M |= bit; break;
    case CX_B: g->M |= btmu; break;
    default: break;
    }
    if (g->M & bit) g->C |= bit;
    if (g->tcc_req_tex[t] || g->tac_req_tex[t]) g->M |= g->A | g->C;
    g->dis_chroma[t] = g->tac_cc[t] || g->tcc_cc[t];
    g->cm_tc[t] = fnv('C', x, 10); g->tm_tc[t] = fnv('c', x, 10);
    g->use_cm[t] = 1;
}

/* gtex.c grTexAlphaCombineExt */
static void g5_tac(g5 *g, int t, const unsigned y[10])
{
    const unsigned a = y[0], am = y[1], b = y[2], bm = y[3], c = y[4], ci = y[5], d = y[6];
    const unsigned bit = 1u << t;
    unsigned btmu = 0;
    g->M &= ~bit; g->A &= ~bit; g->AP &= ~bit;
    if (a == CX_OTA && am == FM_X && b == CX_ZERO && bm == FM_X && c == CX_ZERO && ci &&
        d == CX_ZERO && !y[7] && !y[8] && !y[9])
        g->AP |= bit;
    g->tac_req_prev[t] = (a == CX_OTA) | (b == CX_OTA) | (c == CX_OTA);
    g->tac_req_tex[t] = (a == CX_OTA) | (a == CX_LTA) | (b == CX_OTA) | (b == CX_LTA) |
                        (c == CX_OTA) | (c == CX_LTA) | (d == CX_LTA);
    g->tac_cc[t] = 0;
    switch (a) {
    case CX_LTA: g->M |= bit; break;
    case CX_CALPHA: g->tac_cc[t] = 1; break;
    default: break;
    }
    switch (b) {
    case CX_LTA: if (bm != FM_ZERO) g->M |= bit; btmu = bit; break;
    case CX_CALPHA: g->tac_cc[t] = 1; break;          /* no btmuMask here */
    default: break;
    }
    switch (c) {
    case CX_B: g->M |= btmu; break;
    case CX_LTA: g->M |= bit; break;
    case CX_CALPHA: g->tac_cc[t] = 1; break;          /* DETAIL / LOD_FRAC: no mask */
    default: break;
    }
    switch (d) {
    case CX_LTA: g->M |= bit; break;
    case CX_B: g->M |= btmu; break;
    default: break;
    }
    if (g->M & bit) g->A |= bit;
    if (g->tcc_req_tex[t] || g->tac_req_tex[t]) g->M |= g->A | g->C;
    g->dis_chroma[t] = g->tac_cc[t] || g->tcc_cc[t];
    g->cm_tca[t] = fnv('A', y, 10); g->tm_tca[t] = fnv('a', y, 10);
    g->use_cm[t] = 1;
}

/* gtex.c grTexCombine (classic): k = rgb_fn, rgb_fac, a_fn, a_fac, rgb_inv, a_inv */
static int cl_fn_sets_mask(unsigned fn)
{
    return fn != CF_ZERO && fn != CF_SCALE_OTHER;
}
static int cl_local_p(unsigned fn, unsigned fac)
{
    if (fn == CF_ZERO || fn == CF_LOCAL || fn == CF_LOCAL_ALPHA) return 1;
    if (fn == CF_BLEND_LOCAL || fn == 0x10) return (fac & 7) != FAC_OTHER_ALPHA;
    return 0;
}
static void g5_texcombine(g5 *g, int t, const unsigned k[6])
{
    const unsigned bit = 1u << t;
    if (g->use_cm[t]) {          /* turn off combine mode: clear every extended field */
        g->cm_tc[t] = g->cm_tca[t] = 0;
        g->use_cm[t] = 0;
        g->dis_chroma[t] = 0;
    }
    g->tm_tc[t] = fnv('k', k, 6); g->tm_tca[t] = fnv('K', k, 6);
    g->tcc_cc[t] = g->tac_cc[t] = 0;
    g->M &= ~bit; g->CP &= ~bit; g->AP &= ~bit;
    if (k[0] == CF_SCALE_OTHER && k[1] == FAC_ONE && k[2] == CF_SCALE_OTHER && k[3] == FAC_ONE) {
        g->CP |= bit; g->AP |= bit;
    }
    if ((k[1] & 7) == FAC_LOCAL || (k[1] & 7) == FAC_LOCAL_ALPHA) g->M |= bit;
    if ((k[3] & 7) == FAC_LOCAL || (k[3] & 7) == FAC_LOCAL_ALPHA) g->M |= bit;
    if (cl_fn_sets_mask(k[0])) g->M |= bit;
    if (cl_fn_sets_mask(k[2])) g->M |= bit;
    g->tcc_req_prev[t] = !cl_local_p(k[0], k[1]);
    g->tac_req_prev[t] = !cl_local_p(k[2], k[3]);
    /* tcc/tac_requires_texture, tactmuMask, tcctmuMask: untouched */
}

/* distate.c: the extended FBI combines store args and enable COMBINEEXT mode;
 * the classic ones store theirs and disable it */
static void g5_cc_ext(g5 *g, const unsigned k[10]) { g->cc_ext = fnv('X', k, 10); g->ext_mode = 1; }
static void g5_ac_ext(g5 *g, const unsigned k[10]) { g->ac_ext = fnv('Y', k, 10); g->ext_mode = 1; }
static void g5_cc_cl(g5 *g, const unsigned k[5]) { g->cc_cl = fnv('x', k, 5); g->ext_mode = 0; }
static void g5_ac_cl(g5 *g, const unsigned k[5]) { g->ac_cl = fnv('y', k, 5); g->ext_mode = 0; }
static void g5_ccv(g5 *g, int t, unsigned v) { g->tmu_color[t] = v; }
/* fxglidew.c FX_grHints_NoLock: three grVertexLayout calls */
static void g5_hint(g5 *g, unsigned mask)
{
    g->q0 = !!(mask & STW_W_DIFF_TMU0);
    g->st1 = !!(mask & STW_ST_DIFF_TMU1);
    g->q1 = !!(mask & STW_W_DIFF_TMU1);
}
/* fxglidew.c FX_setupGrVertexLayout: grReset + Q0/ST1/Q1 disabled */
static void g5_layout_reset(g5 *g) { g->q0 = g->st1 = g->q1 = 0; }

static const unsigned ZERO10[10] = { CX_ZERO, FM_X, CX_ZERO, FM_X, CX_ZERO, 0, CX_ZERO, 0, 0, 0 };

/* gsst.c assertDefaultState, as grSstWinOpen runs it (Glide-internal calls) */
static void g5_default(g5 *g)
{
    static const unsigned cc[10] = { CX_ITRGB, FM_X, CX_ZERO, FM_X, CX_ZERO, 1, CX_ZERO, 0, 0, 0 };
    static const unsigned ac[10] = { CX_CONSTANT_ALPHA, FM_X, CX_ZERO, FM_X, CX_ZERO, 1, CX_ZERO, 0, 0, 0 };
    static const unsigned ccl[5] = { CF_SCALE_OTHER, FAC_ONE, 1, 1, 0 };
    static const unsigned acl[5] = { CF_SCALE_OTHER, FAC_ONE, 0, 2, 0 };
    static const unsigned tz[6] = { CF_ZERO, FAC_NONE, CF_ZERO, FAC_NONE, 0, 0 };
    memset(g, 0, sizeof(*g));
    g5_cc_ext(g, cc);
    g5_tcc(g, 0, ZERO10); g5_tcc(g, 1, ZERO10);
    g5_ac_ext(g, ac);
    g5_tac(g, 0, ZERO10); g5_tac(g, 1, ZERO10);
    g5_cc_cl(g, ccl); g5_ac_cl(g, acl);
    g5_texcombine(g, 1, tz); g5_texcombine(g, 0, tz);
}

/* ---- the ICD in front of it ------------------------------------------- */
enum { SYS_REF, SYS_TODAY, SYS_NEW, SYS_NAIVE };
typedef struct {
    int kind;
    g5 g;
    /* 0.1.5 / 0.1.52 classic shadows (fxsetup.c fxShadow), TODAY and after */
    int tc_ok[2], ccl_ok, acl_ok;
    unsigned tc[2][6], ccl[5], acl[5];
    /* 0.1.88 RETROGL_EXT_SHADOW=1 */
    fxst_shadow st;
    /* NAIVE: the same, but TAC and TCC shadowed one call at a time */
    int ntac_ok[2], ntcc_ok[2];
    unsigned ntac[2][10], ntcc[2][10];
    unsigned long reached;           /* calls that reached Glide */
} icd;

static int ext_on(const icd *s) { return s->kind == SYS_NEW || s->kind == SYS_NAIVE; }
static int classic_on(const icd *s) { return s->kind != SYS_REF; }

static void icd_init(icd *s, int kind) { memset(s, 0, sizeof(*s)); s->kind = kind; }

/* fxSetupShadowReset: board open / grGlideSetState */
static void icd_reset(icd *s)
{
    s->tc_ok[0] = s->tc_ok[1] = s->ccl_ok = s->acl_ok = 0;
    fxst_reset(&s->st);
    s->ntac_ok[0] = s->ntac_ok[1] = s->ntcc_ok[0] = s->ntcc_ok[1] = 0;
}

static void drop_classic_ccac(icd *s) { s->ccl_ok = s->acl_ok = 0; }

static void icd_cc_ext(icd *s, const unsigned k[10])          /* fx_sh_grColorCombineExt */
{
    if (ext_on(s)) {
        if (!fxst_cc(&s->st, k)) return;
        drop_classic_ccac(s);
    }
    g5_cc_ext(&s->g, k); s->reached++;
}
static void icd_ac_ext(icd *s, const unsigned k[10])          /* fx_sh_grAlphaCombineExt */
{
    if (ext_on(s)) {
        if (!fxst_ac(&s->st, k)) return;
        drop_classic_ccac(s);
    }
    g5_ac_ext(&s->g, k); s->reached++;
}
static void icd_pair(icd *s, int t, const unsigned al[10], const unsigned co[10])
{                                                                /* fx_sh_grTexCombineExtPair */
    if (s->kind == SYS_NAIVE) {
        int sent = 0;
        if (!(s->ntac_ok[t] && fxst_same(s->ntac[t], al, 10))) {
            g5_tac(&s->g, t, al); s->reached++; sent = 1;
            memcpy(s->ntac[t], al, sizeof(s->ntac[t])); s->ntac_ok[t] = 1;
        }
        if (!(s->ntcc_ok[t] && fxst_same(s->ntcc[t], co, 10))) {
            g5_tcc(&s->g, t, co); s->reached++; sent = 1;
            memcpy(s->ntcc[t], co, sizeof(s->ntcc[t])); s->ntcc_ok[t] = 1;
        }
        if (sent) s->tc_ok[0] = s->tc_ok[1] = 0;
        return;
    }
    if (s->kind == SYS_NEW) {
        if (!fxst_tpair(&s->st, t, al, co)) return;
        s->tc_ok[0] = s->tc_ok[1] = 0;             /* the classic tcomb shadow, both TMUs */
    }
    g5_tac(&s->g, t, al); g5_tcc(&s->g, t, co); s->reached += 2;
}
static void icd_ccv(icd *s, int t, unsigned v)               /* fx_sh_grConstantColorValueExt */
{
    if (ext_on(s) && !fxst_ccv(&s->st, t, v)) return;
    g5_ccv(&s->g, t, v); s->reached++;
}
static void icd_hint(icd *s, unsigned mask)                  /* FX_grHints_NoLock */
{
    if (ext_on(s) && !fxst_hint(&s->st, mask)) return;
    g5_hint(&s->g, mask); s->reached += 3;
}
static void icd_texcombine(icd *s, int t, const unsigned k[6]) /* fx_sh_grTexCombine */
{
    if (classic_on(s)) {
        if (s->tc_ok[t] && fxst_same(s->tc[t], k, 6)) return;   /* the 0.1.52 skip */
        memcpy(s->tc[t], k, sizeof(s->tc[t])); s->tc_ok[t] = 1;
    }
    if (ext_on(s)) {
        fxst_classic_tcomb(&s->st);
        s->ntac_ok[0] = s->ntac_ok[1] = s->ntcc_ok[0] = s->ntcc_ok[1] = 0;
    }
    g5_texcombine(&s->g, t, k); s->reached++;
}
static void icd_cc_cl(icd *s, const unsigned k[5])           /* fx_sh_grColorCombine */
{
    if (classic_on(s)) {
        if (s->ccl_ok && fxst_same(s->ccl, k, 5)) return;
        memcpy(s->ccl, k, sizeof(s->ccl)); s->ccl_ok = 1;
    }
    if (ext_on(s)) fxst_classic_ccac(&s->st);
    g5_cc_cl(&s->g, k); s->reached++;
}
static void icd_ac_cl(icd *s, const unsigned k[5])           /* fx_sh_grAlphaCombine */
{
    if (classic_on(s)) {
        if (s->acl_ok && fxst_same(s->acl, k, 5)) return;
        memcpy(s->acl, k, sizeof(s->acl)); s->acl_ok = 1;
    }
    if (ext_on(s)) fxst_classic_ccac(&s->st);
    g5_ac_cl(&s->g, k); s->reached++;
}
static void icd_layout_reset(icd *s)                         /* FX_setupGrVertexLayout */
{
    g5_layout_reset(&s->g);
    if (ext_on(s)) fxst_layout(&s->st);
}
static void icd_winopen(icd *s)       /* grSstWinOpen + fxSetupShadowReset + context init */
{
    g5_default(&s->g);
    icd_reset(s);
    icd_layout_reset(s);
}

/* ---- the calls fxsetup.h makes ------------------------------------------ */
static const unsigned FBI_TEX_CC[10] = { CX_TEXTURE_RGB, FM_X, CX_ZERO, FM_X, CX_ZERO, 1, CX_ZERO, 0, 0, 0 };
static const unsigned FBI_TEX_AC[10] = { CX_TEXTURE_ALPHA, FM_X, CX_ZERO, FM_X, CX_ZERO, 1, CX_ZERO, 0, 0, 0 };
static const unsigned FBI_IT_CC[10]  = { CX_ITRGB, FM_X, CX_ZERO, FM_ZERO, CX_ZERO, 1, CX_ZERO, 0, 0, 0 };
static const unsigned FBI_IT_AC[10]  = { CX_ITALPHA, FM_X, CX_ZERO, FM_ZERO, CX_ZERO, 1, CX_ZERO, 0, 0, 0 };
static const unsigned ZPAIR[10] = { CX_ZERO, FM_ZERO, CX_ZERO, FM_ZERO, CX_ZERO, 1, CX_ZERO, 0, 0, 0 };
static const unsigned BLEND_PASS[6] = { CF_BLEND, FAC_ONE, CF_BLEND, FAC_ONE, 0, 0 };

/* one texture unit's env (fxSetupTextureEnvNapalm_NoLock): its alpha and colour
 * combine and, for GL_BLEND / GL_COMBINE, the constant colour */
typedef struct { unsigned al[10], co[10]; int ccv; unsigned v; } env;

/* the realistic envs: MODULATE / REPLACE / DECAL / ADD / BLEND on RGB and RGBA,
 * as fxsetup.h builds them for iterated (TMU fed by the iterator) and not */
static void env_make(env *e, int kind, int iterated, unsigned v)
{
    const unsigned la = iterated ? CX_ITALPHA : CX_OTA, lc = iterated ? CX_ITRGB : CX_OTRGB;
    unsigned A[10] = { la, FM_X, CX_ZERO, FM_X, CX_ZERO, 1, CX_ZERO, 0, 0, 0 };
    unsigned Cc[10] = { lc, FM_X, CX_ZERO, FM_X, CX_LTRGB, 0, CX_ZERO, 0, 0, 0 };
    e->ccv = 0; e->v = 0;
    switch (kind) {
    case 0: /* MODULATE, RGB */ break;
    case 1: /* MODULATE, RGBA */ A[4] = CX_LTA; A[5] = 0; break;
    case 2: /* REPLACE, RGB */
        Cc[0] = CX_LTRGB; Cc[4] = CX_ZERO; Cc[5] = 1; break;
    case 3: /* REPLACE, RGBA */
        A[0] = CX_LTA; Cc[0] = CX_LTRGB; Cc[4] = CX_ZERO; Cc[5] = 1; break;
    case 4: /* DECAL */
        Cc[0] = CX_LTRGB; Cc[2] = lc; Cc[3] = FM_NEGX; Cc[4] = CX_LTA; Cc[5] = 0; Cc[6] = CX_B; break;
    case 5: /* ADD, RGB */
        Cc[2] = CX_LTRGB; Cc[4] = CX_ZERO; Cc[5] = 1; break;
    case 6: /* BLEND, RGBA */
        A[4] = CX_LTA; A[5] = 0;
        Cc[0] = CX_CCOLOR; Cc[2] = lc; Cc[3] = FM_NEGX; Cc[4] = CX_LTRGB; Cc[5] = 0; Cc[6] = CX_B;
        e->ccv = 1; e->v = v; break;
    case 7: /* COMBINE, REPLACE(CONSTANT) for both: no texture referenced at all */
        A[0] = CX_CALPHA; A[3] = FM_ZERO;
        Cc[0] = CX_CCOLOR; Cc[3] = FM_ZERO; Cc[4] = CX_ZERO; Cc[5] = 1;
        e->ccv = 1; e->v = v; break;
    default: /* COMBINE, MODULATE(CONSTANT, TEXTURE) / INTERPOLATE-like */
        A[0] = CX_CALPHA; A[4] = CX_LTA; A[5] = 0;
        Cc[0] = CX_CCOLOR; Cc[2] = lc; Cc[3] = FM_NEGX; Cc[4] = CX_LODFRAC; Cc[6] = CX_B;
        e->ccv = 1; e->v = v; break;
    }
    memcpy(e->al, A, sizeof(A)); memcpy(e->co, Cc, sizeof(Cc));
}

/* xorshift: deterministic, so a failure reproduces */
static unsigned rng_state = 0x2545F491u;
static unsigned rnd(void) { rng_state ^= rng_state << 13; rng_state ^= rng_state >> 17; rng_state ^= rng_state << 5; return rng_state; }

/* an arbitrary pair, to reach the odd corners of the mask code */
static void env_random(env *e)
{
    static const unsigned src[] = { CX_ZERO, CX_B, CX_DETAIL, CX_ITALPHA, CX_ITRGB, CX_LTA, CX_LTRGB,
                                    CX_LODFRAC, CX_OTA, CX_OTRGB, CX_CALPHA, CX_CCOLOR, 0x13 };
    int i;
    for (i = 0; i < 2; i++) {
        unsigned *k = i ? e->co : e->al;
        k[0] = src[rnd() % 13]; k[1] = rnd() % 5; k[2] = src[rnd() % 13]; k[3] = rnd() % 5;
        k[4] = src[rnd() % 13]; k[5] = rnd() & 1; k[6] = src[rnd() % 13]; k[7] = rnd() & 1;
        k[8] = rnd() % 3; k[9] = rnd() & 1;
    }
    e->ccv = rnd() & 1; e->v = rnd() % 4;
}

static void pick_env(env *e, int iterated)
{
    if (rnd() % 8 == 0) env_random(e);
    else env_make(e, (int)(rnd() % 9), iterated, rnd() % 3);
}

/* fxSetupTextureEnvNapalm_NoLock: [ccv] CC AC TAC TCC */
static void icd_env(icd *s, int tmu, const env *e)
{
    if (e->ccv) icd_ccv(s, tmu, e->v);
    icd_cc_ext(s, FBI_TEX_CC); icd_ac_ext(s, FBI_TEX_AC);
    icd_pair(s, tmu, e->al, e->co);
}

#define NSYS 4
#define TMU_NONE 100
#define TMU_BOTH 99

/* fxSetupTextureSingleTMUNapalm_NoLock: placement prefix when the source TMU
 * changes (fxSelectSingleTMUSrcNapalm_NoLock), STW hint 0, the env */
static void setup_single(icd *s, int n, int *tmuSrc, int tmu, const env *e)
{
    int i, pre = (*tmuSrc != tmu);
    for (i = 0; i < n; i++) {
        if (pre) {
            if (tmu != 1) icd_pair(&s[i], 1, ZPAIR, ZPAIR);   /* disable tex1 */
            else          icd_texcombine(&s[i], 0, BLEND_PASS); /* TMU0 passthrough */
        }
        icd_hint(&s[i], 0);
        icd_env(&s[i], tmu, e);
    }
    *tmuSrc = tmu;
}
/* fxSetupTextureDoubleTMUNapalm_NoLock: unit 0 -> TMU1 (iterated), unit 1 -> TMU0 */
static void setup_double(icd *s, int n, int *tmuSrc, unsigned *stw, const env *e1, const env *e0)
{
    int i;
    *stw |= STW_ST_DIFF_TMU1;
    for (i = 0; i < n; i++) {
        icd_hint(&s[i], *stw);
        icd_env(&s[i], 1, e1);
        icd_env(&s[i], 0, e0);
    }
    *tmuSrc = TMU_BOTH;
}
/* fxSetupTextureNoneNapalm_NoLock */
static void setup_none(icd *s, int n)
{
    int i;
    for (i = 0; i < n; i++) { icd_cc_ext(&s[i], FBI_IT_CC); icd_ac_ext(&s[i], FBI_IT_AC); }
}

/* ---- the shadow's own rules ------------------------------------------- */

TEST(header_under_test)
{
    printf("    (fxstatetex.h from the %s)\n", FXST_FROM);
    CHECK(FXST_NARG == 10, "ten arguments after the TMU");
}

TEST(per_call_shadow_skips_repeats_until_dropped)
{
    fxst_shadow s; unsigned k[10] = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 };
    memset(&s, 0, sizeof(s));
    fxst_reset(&s);
    CHECK_EQ_I(fxst_cc(&s, k), 1);           /* first: must go out */
    CHECK_EQ_I(fxst_cc(&s, k), 0);           /* repeat: skipped */
    k[9] = 0;
    CHECK_EQ_I(fxst_cc(&s, k), 1);           /* any argument differs: out */
    CHECK_EQ_I(fxst_cc(&s, k), 0);
    fxst_classic_ccac(&s);                   /* a classic combine reached Glide */
    CHECK_EQ_I(fxst_cc(&s, k), 1);
    CHECK_EQ_I(fxst_ac(&s, k), 1);
    CHECK_EQ_I(fxst_ac(&s, k), 0);
    fxst_reset(&s);                          /* board open / grGlideSetState */
    CHECK_EQ_I(fxst_ac(&s, k), 1);
    CHECK_EQ_U(s.issued[FXST_F_CC], 3); CHECK_EQ_U(s.skipped[FXST_F_CC], 2);
    CHECK_EQ_U(s.issued[FXST_F_AC], 2); CHECK_EQ_U(s.skipped[FXST_F_AC], 1);
}

TEST(tmu_pair_skips_only_when_both_halves_repeat)
{
    fxst_shadow s; unsigned a[10] = { 0 }, c[10] = { 0 };
    memset(&s, 0, sizeof(s));
    CHECK_EQ_I(fxst_tpair(&s, 0, a, c), 1);
    CHECK_EQ_I(fxst_tpair(&s, 0, a, c), 0);
    CHECK_EQ_I(fxst_tpair(&s, 1, a, c), 1);  /* per TMU */
    c[4] = CX_LTRGB;
    CHECK_EQ_I(fxst_tpair(&s, 0, a, c), 1);  /* colour half differs */
    a[0] = CX_LTA;
    CHECK_EQ_I(fxst_tpair(&s, 0, a, c), 1);  /* alpha half differs */
    CHECK_EQ_I(fxst_tpair(&s, 0, a, c), 0);
    fxst_classic_tcomb(&s);                  /* grTexCombine on EITHER TMU drops both */
    CHECK_EQ_I(fxst_tpair(&s, 0, a, c), 1);
    memset(a, 0, sizeof(a)); memset(c, 0, sizeof(c));
    CHECK_EQ_I(fxst_tpair(&s, 1, a, c), 1);
    CHECK_EQ_I(fxst_tpair(&s, 2, a, c), 1);  /* never shadows what it cannot index */
    CHECK_EQ_I(fxst_tpair(&s, 2, a, c), 1);
    CHECK_EQ_I(fxst_tpair(&s, -1, a, c), 1);
}

TEST(constant_colour_and_hints)
{
    fxst_shadow s;
    memset(&s, 0, sizeof(s));
    CHECK_EQ_I(fxst_ccv(&s, 0, 0x11223344u), 1);
    CHECK_EQ_I(fxst_ccv(&s, 0, 0x11223344u), 0);
    CHECK_EQ_I(fxst_ccv(&s, 1, 0x11223344u), 1);
    CHECK_EQ_I(fxst_ccv(&s, 0, 0x11223345u), 1);
    CHECK_EQ_I(fxst_ccv(&s, 5, 0), 1);
    CHECK_EQ_I(fxst_hint(&s, 0), 1);
    CHECK_EQ_I(fxst_hint(&s, 0), 0);
    CHECK_EQ_I(fxst_hint(&s, STW_ST_DIFF_TMU1), 1);
    CHECK_EQ_I(fxst_hint(&s, STW_ST_DIFF_TMU1), 0);
    fxst_layout(&s);                         /* FX_setupGrVertexLayout / grReset */
    CHECK_EQ_I(fxst_hint(&s, STW_ST_DIFF_TMU1), 1);
    fxst_reset(&s);
    CHECK_EQ_I(fxst_ccv(&s, 0, 0x11223345u), 1);
    CHECK_EQ_I(fxst_hint(&s, STW_ST_DIFF_TMU1), 1);
}

/* ---- the shadow against the model ------------------------------------- */

static int g5_eq_report(const icd *ref, const icd *x, const char *what, long step)
{
    if (g5_eq(&ref->g, &x->g)) return 1;
    fprintf(stderr, "    %s differs from REF at step %ld: M %x/%x A %x/%x C %x/%x CP %x/%x AP %x/%x "
                    "tm_tc0 %x/%x tm_tc1 %x/%x ext %d/%d q %d%d%d/%d%d%d\n",
            what, step, ref->g.M, x->g.M, ref->g.A, x->g.A, ref->g.C, x->g.C, ref->g.CP, x->g.CP,
            ref->g.AP, x->g.AP, ref->g.tm_tc[0], x->g.tm_tc[0], ref->g.tm_tc[1], x->g.tm_tc[1],
            ref->g.ext_mode, x->g.ext_mode, ref->g.q0, ref->g.st1, ref->g.q1, x->g.q0, x->g.st1, x->g.q1);
    return 0;
}

TEST(shadowed_stream_leaves_glide_exactly_as_unshadowed)
{
    /* REF: every call reaches Glide. TODAY: switch off (0.1.5/0.1.52 classic
     * shadows only). NEW: RETROGL_EXT_SHADOW=1. Same ICD stream into each. */
    static icd s[3];
    static g5 snap[3][8];
    int tmuSrc = TMU_NONE, i, nsnap = 0, new_ok = 1;
    unsigned stw = 0;
    long step, today_diverged = 0;
    const long STEPS = 200000;
    unsigned long sk = 0;

    rng_state = 0x2545F491u;
    for (i = 0; i < 3; i++) { icd_init(&s[i], i == 0 ? SYS_REF : i == 1 ? SYS_TODAY : SYS_NEW); icd_winopen(&s[i]); }
    for (step = 0; step < STEPS && new_ok; step++) {
        unsigned r = rnd() % 1000;
        env e0, e1;
        pick_env(&e0, 1); pick_env(&e1, 0);
        if (r < 330)       setup_single(s, 3, &tmuSrc, 0, &e0);
        else if (r < 420)  setup_single(s, 3, &tmuSrc, 1, &e0);         /* texture placed in TMU1 */
        else if (r < 800) {                                               /* multitexture: unit0 iterated */
            env u0, u1;
            pick_env(&u0, 1); pick_env(&u1, 0);
            setup_double(s, 3, &tmuSrc, &stw, &u0, &u1);
        }
        else if (r < 880)  setup_none(s, 3);
        else if (r < 930) {                                               /* fxChooseVertexState / CheckTexSizes */
            static const unsigned masks[] = { 0, STW_ST_DIFF_TMU1, STW_W_DIFF_TMU0,
                STW_W_DIFF_TMU0 | STW_ST_DIFF_TMU1 | STW_W_DIFF_TMU1, STW_ST_DIFF_TMU1 | STW_W_DIFF_TMU1 };
            stw = masks[rnd() % 5];
            for (i = 0; i < 3; i++) icd_hint(&s[i], stw);
        }
        else if (r < 950)  for (i = 0; i < 3; i++) icd_reset(&s[i]);    /* MakeCurrent, same state */
        else if (r < 965 && nsnap) {                                      /* grGlideSetState of an older state */
            int k = (int)(rnd() % (unsigned)(nsnap < 8 ? nsnap : 8));
            for (i = 0; i < 3; i++) { s[i].g = snap[i][k]; icd_reset(&s[i]); }
            tmuSrc = TMU_NONE;   /* conservative: the ICD's own state is per context too */
        }
        else if (r < 970) { for (i = 0; i < 3; i++) icd_winopen(&s[i]); tmuSrc = TMU_NONE; stw = 0; }
        else if (r < 985) {                                               /* classic FBI combines (not on Napalm today) */
            unsigned k[5] = { rnd() % 4, rnd() % 9, rnd() % 3, rnd() % 3, rnd() & 1 };
            for (i = 0; i < 3; i++) { if (r & 1) icd_cc_cl(&s[i], k); else icd_ac_cl(&s[i], k); }
        }
        else {                                                            /* a classic grTexCombine, any args */
            static unsigned last[6] = { CF_SCALE_OTHER, FAC_ONE, CF_SCALE_OTHER, FAC_ONE, 0, 0 };
            unsigned k[6] = { rnd() % 10, rnd() % 14, rnd() % 10, rnd() % 14, rnd() & 1, rnd() & 1 };
            int t = (int)(rnd() & 1);
            switch (rnd() % 4) {
            case 0: memcpy(k, BLEND_PASS, sizeof(k)); break;     /* the one the ICD sends */
            case 1: memcpy(k, last, sizeof(k)); break;           /* a repeat: the 0.1.52 skip */
            default: break;
            }
            memcpy(last, k, sizeof(last));
            for (i = 0; i < 3; i++) icd_texcombine(&s[i], t, k);
        }
        if ((step & 1023) == 0) {
            for (i = 0; i < 3; i++) snap[i][nsnap % 8] = s[i].g;
            nsnap++;
        }
        if (!g5_eq_report(&s[0], &s[2], "NEW (RETROGL_EXT_SHADOW=1)", step)) new_ok = 0;
        if (!g5_eq(&s[0].g, &s[1].g)) {
            today_diverged++;
            s[1].g = s[0].g;      /* re-sync TODAY so each divergence counts once */
            icd_reset(&s[1]);
        }
    }
    CHECK(new_ok, "the shadowed stream left Glide in a state the unshadowed one did not");
    CHECK_EQ_I(step, STEPS);
    for (i = 0; i < FXST_NFAM; i++) sk += s[2].st.skipped[i];
    printf("    %ld steps: Glide calls reached REF %lu, TODAY %lu, NEW %lu (%lu shadow skips);"
           " TODAY diverged %ld times\n", step, s[0].reached, s[1].reached, s[2].reached, sk, today_diverged);
    CHECK(s[2].reached < s[0].reached, "the shadow saved nothing");
    CHECK(today_diverged > 0, "the stream never hit the pre-existing classic-shadow defects it should cover");
}

TEST(off_the_ext_calls_all_reach_glide_as_today)
{
    /* the switch unset: TODAY's stream is REF's for every extended call */
    icd ref, today; env e; int src = TMU_NONE, i;
    unsigned long before_ref, before_today;
    icd_init(&ref, SYS_REF); icd_init(&today, SYS_TODAY);
    icd_winopen(&ref); icd_winopen(&today);
    env_make(&e, 6, 1, 7);
    before_ref = ref.reached; before_today = today.reached;
    for (i = 0; i < 50; i++) {
        icd both[2]; both[0] = ref; both[1] = today;
        setup_single(both, 2, &src, 0, &e);
        ref = both[0]; today = both[1];
    }
    CHECK_EQ_U(today.reached - before_today, ref.reached - before_ref);
    CHECK(g5_eq(&ref.g, &today.g), "same state");
}

TEST(off_tmu1_texture_after_multitexture_keeps_tmu0_on_the_multitexture_combine)
{
    /* The pre-existing defect: a texture in TMU1 needs TMU0 in passthrough
     * (fxSelectSingleTMUSrcNapalm_NoLock: grTexCombine(TMU0, BLEND, ONE, ...)).
     * The 0.1.52 classic shadow remembers the first one; a multitextured setup
     * then puts TMU0 on an extended combine; the next TMU1 texture's
     * grTexCombine is skipped as "unchanged" - TODAY leaves TMU0 modulating by
     * a stale texture. With RETROGL_EXT_SHADOW=1 the extended pair drops the
     * classic shadow and the passthrough goes out. */
    icd s[3]; env e, u0, u1; int src = TMU_NONE, i; unsigned stw = 0;
    icd_init(&s[0], SYS_REF); icd_init(&s[1], SYS_TODAY); icd_init(&s[2], SYS_NEW);
    for (i = 0; i < 3; i++) icd_winopen(&s[i]);
    env_make(&e, 0, 1, 0); env_make(&u0, 0, 1, 0); env_make(&u1, 0, 0, 0);
    setup_single(s, 3, &src, 1, &e);
    setup_double(s, 3, &src, &stw, &u0, &u1);
    setup_single(s, 3, &src, 1, &e);
    CHECK(!g5_eq(&s[0].g, &s[1].g), "TODAY (switch off) keeps the multitexture combine on TMU0");
    CHECK(s[1].g.use_cm[0] == 1 && s[0].g.use_cm[0] == 0, "TODAY: TMU0 still in extended mode");
    CHECK(g5_eq(&s[0].g, &s[2].g), "RETROGL_EXT_SHADOW=1 sends the passthrough");
}

TEST(a_per_call_tac_tcc_shadow_would_diverge_the_pair_shadow_does_not)
{
    /* GL_COMBINE with only CONSTANT sources: the TCC marks TMU0 "in use"
     * without requiring texture. Change only the alpha half: a per-call shadow
     * re-sends the TAC (which clears TMU0's in-use bit) and skips the TCC that
     * would set it again - Glide ends with TMU0 "unused" (LOD forced to 1x1,
     * 2PPC decisions) where the ICD's real stream leaves it in use. */
    icd s[3]; env a, b; int src = TMU_NONE, i;
    icd_init(&s[0], SYS_REF); icd_init(&s[1], SYS_NAIVE); icd_init(&s[2], SYS_NEW);
    for (i = 0; i < 3; i++) icd_winopen(&s[i]);
    env_make(&a, 7, 1, 1);
    b = a;
    b.al[1] = FM_OMX;            /* the alpha half differs, still no texture */
    setup_single(s, 3, &src, 0, &a);
    setup_single(s, 3, &src, 0, &b);
    CHECK(!g5_eq(&s[0].g, &s[1].g), "the naive per-call shadow diverges");
    CHECK((s[0].g.M & 1u) && !(s[1].g.M & 1u), "naive: TMU0's in-use bit lost");
    CHECK(g5_eq(&s[0].g, &s[2].g), "the pair shadow does not");
}

/* A classic grTexCombine whose own "in use" bit is 0 (SCALE_OTHER x ONE, the
 * passthrough) is the case the mask lemma does not cover. The ICD sends only
 * the BLEND passthrough on Napalm (bit 1), but the shadow's contract is
 * general, so pin it: a classic combine on ONE TMU must drop the pairs of
 * BOTH, and an extended pair on ONE TMU must drop the classic shadow of BOTH -
 * each pair ORs the other TMU's stale extended masks into that TMU's bit. */
static const unsigned CLS_PASS0[6] = { CF_SCALE_OTHER, FAC_ONE, CF_SCALE_OTHER, FAC_ONE, 0, 0 };

TEST(a_classic_combine_on_one_tmu_drops_the_other_tmus_pair)
{
    icd s[2]; env p0, p1; int i;
    icd_init(&s[0], SYS_REF); icd_init(&s[1], SYS_NEW);
    for (i = 0; i < 2; i++) icd_winopen(&s[i]);
    env_make(&p0, 0, 0, 0); env_make(&p1, 0, 1, 0);
    for (i = 0; i < 2; i++) {
        icd_pair(&s[i], 1, p1.al, p1.co);          /* TMU1: extended, "in use" */
        icd_pair(&s[i], 0, p0.al, p0.co);
        icd_texcombine(&s[i], 1, CLS_PASS0);        /* TMU1 classic: bit reset to 0 */
        icd_pair(&s[i], 0, p0.al, p0.co);           /* REF re-sends: ORs TMU1's stale masks */
    }
    CHECK(s[0].g.M & 2u, "REF: the repeated TMU0 pair set TMU1's in-use bit again");
    CHECK(g5_eq(&s[0].g, &s[1].g), "the shadow must re-send it too");
}

TEST(an_extended_pair_drops_the_classic_shadow_of_both_tmus)
{
    icd s[2]; env p0, p1; int i;
    icd_init(&s[0], SYS_REF); icd_init(&s[1], SYS_NEW);
    for (i = 0; i < 2; i++) icd_winopen(&s[i]);
    env_make(&p0, 0, 0, 0); env_make(&p1, 0, 1, 0);
    for (i = 0; i < 2; i++) {
        icd_pair(&s[i], 0, p0.al, p0.co);           /* TMU0: extended, "in use" */
        icd_texcombine(&s[i], 0, CLS_PASS0);        /* classic: TMU0 bit 0 */
        icd_pair(&s[i], 1, p1.al, p1.co);           /* ORs TMU0's stale masks: bit 1 */
        icd_texcombine(&s[i], 0, CLS_PASS0);        /* REF re-sends: bit 0 again */
    }
    CHECK(!(s[0].g.M & 1u), "REF: the repeated classic combine cleared TMU0's bit");
    CHECK(g5_eq(&s[0].g, &s[1].g), "the shadow must not skip that grTexCombine");
}

TEST(repeated_texture_setups_cost_nothing_with_the_shadow)
{
    /* world surfaces: base x lightmap, the same env, texture after texture */
    icd s[2]; env u0, u1; int src = TMU_NONE, i; unsigned stw = 0;
    unsigned long r0, r1;
    icd_init(&s[0], SYS_REF); icd_init(&s[1], SYS_NEW);
    for (i = 0; i < 2; i++) icd_winopen(&s[i]);
    env_make(&u0, 0, 1, 0); env_make(&u1, 0, 0, 0);
    setup_double(s, 2, &src, &stw, &u0, &u1);
    r0 = s[0].reached; r1 = s[1].reached;
    for (i = 0; i < 100; i++) setup_double(s, 2, &src, &stw, &u0, &u1);
    CHECK_EQ_U(s[0].reached - r0, 100u * (3 + 2 * (2 + 2)));   /* REF: hints + 2x (CC AC TAC TCC) */
    CHECK_EQ_U(s[1].reached - r1, 0);                          /* NEW: nothing reaches Glide */
    CHECK(g5_eq(&s[0].g, &s[1].g), "same state");
}

/* ---- RETROGL_EAGER_TEX ------------------------------------------------- */

static fxst_eager_in eager_ok(void)
{
    fxst_eager_in in;
    memset(&in, 0, sizeof(in));
    in.on = 1; in.target_ok = 1; in.have_pixels = 1; in.complete = 1; in.levels_ok = 1;
    in.two_tmus = 1; in.uma = 1; in.size = 1000; in.room0 = 4096; in.room1 = 0;
    return in;
}

TEST(eager_off_is_always_lazy)
{
    fxst_eager_in in = eager_ok();
    in.on = 0;
    CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_OFF);
    in.room0 = in.room1 = 0xffffffffu;
    CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_OFF);
    in.resident = 1;
    CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_OFF);
}

TEST(eager_stays_lazy_whenever_the_first_bind_could_differ)
{
    fxst_eager_in in;
    in = eager_ok(); CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_TMU0);
    in = eager_ok(); in.target_ok = 0;     CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_TARGET);
    in = eager_ok(); in.resident = 1;      CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_RESIDENT);
    in = eager_ok(); in.have_pixels = 0;   CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_NOPIXELS);
    in = eager_ok(); in.genmip = 1;        CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_GENMIP);
    in = eager_ok(); in.complete = 0;      CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_INCOMPLETE);
    in = eager_ok(); in.levels_ok = 0;     CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_LEVELS);
    in = eager_ok(); in.lodblend = 1;      CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_SPLIT);
    in = eager_ok(); in.needs_rescale = 1; CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_RESCALE);
    in = eager_ok(); in.size = 0;          CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_LEVELS);
    /* the gate never looks at the room: it runs before validation */
    in = eager_ok(); in.room0 = 0;         CHECK_EQ_I(fxst_eager_gate(&in), 0);
    CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_NOROOM);
}

TEST(eager_never_evicts)
{
    fxst_eager_in in = eager_ok();
    in.room0 = in.size - 1;                       /* UMA: one pool, no fit */
    in.room1 = 1u << 30;                          /* ...TMU1's pool is TMU0's under UMA */
    CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_NOROOM);
    in.room0 = in.size;                           /* exact fit is a fit */
    CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_TMU0);
    in.uma = 0; in.room0 = 0; in.room1 = 0;       /* two pools, both full */
    CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_NOROOM);
}

/* fxSetupSingleTMU_NoLock's placement of a texture it finds non-resident:
 * UMA -> TMU0 (fxTMCheckStartAddr is always true); two TMUs -> TMU0 if a free
 * range fits there, else TMU1 (evicting if it must); one TMU -> TMU0 */
static int lazy_place(int two, int uma, int fits0)
{
    if (uma || !two) return FXST_EAGER_TMU0;
    return fits0 ? FXST_EAGER_TMU0 : FXST_EAGER_TMU1;
}

TEST(eager_places_where_the_first_bind_would)
{
    int n, agree = 0, lazy_only = 0;
    rng_state = 0x1234567u;
    for (n = 0; n < 20000; n++) {
        fxst_eager_in in = eager_ok();
        int where, lazy, room_lazy;
        in.two_tmus = (int)(rnd() & 1); in.uma = (int)(rnd() & 1);
        in.size = 1 + rnd() % 5000; in.room0 = rnd() % 6000; in.room1 = rnd() % 6000;
        where = fxst_eager_where(&in);
        lazy = lazy_place(in.two_tmus, in.uma, in.room0 >= in.size);
        room_lazy = (lazy == FXST_EAGER_TMU0) ? (in.room0 >= in.size) : (in.room1 >= in.size);
        if (room_lazy) { CHECK_EQ_I(where, lazy); agree++; }
        else           { CHECK_EQ_I(where, FXST_EAGER_NOROOM); lazy_only++; }
    }
    CHECK(agree > 0 && lazy_only > 0, "both branches exercised");
}

MUNIT_MAIN("ICD 0.1.88 RETROGL_EXT_SHADOW / RETROGL_EAGER_TEX (fxstatetex.h)", {
    RUN(header_under_test);
    RUN(per_call_shadow_skips_repeats_until_dropped);
    RUN(tmu_pair_skips_only_when_both_halves_repeat);
    RUN(constant_colour_and_hints);
    RUN(shadowed_stream_leaves_glide_exactly_as_unshadowed);
    RUN(off_the_ext_calls_all_reach_glide_as_today);
    RUN(off_tmu1_texture_after_multitexture_keeps_tmu0_on_the_multitexture_combine);
    RUN(a_per_call_tac_tcc_shadow_would_diverge_the_pair_shadow_does_not);
    RUN(a_classic_combine_on_one_tmu_drops_the_other_tmus_pair);
    RUN(an_extended_pair_drops_the_classic_shadow_of_both_tmus);
    RUN(repeated_texture_setups_cost_nothing_with_the_shadow);
    RUN(eager_off_is_always_lazy);
    RUN(eager_stays_lazy_whenever_the_first_bind_could_differ);
    RUN(eager_never_evicts);
    RUN(eager_places_where_the_first_bind_would);
})
