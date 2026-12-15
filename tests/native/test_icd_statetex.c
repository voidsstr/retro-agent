/* test_icd_statetex.c
 *
 * Guards voodoo-cleanroom ICD 0.1.88's two switches (fork retro3dfx-gl, branch
 * retro3dfx-statetex, carried into 0.1.89 on branch retro3dfx-089:
 * src/mesa/drivers/glide/fxstatetex.h, wired in fxsetup.c / fxsetup.h /
 * fxglidew.c / fxddtex.c / fxapi.c):
 *
 *   RETROGL_EXT_SHADOW    skip a Napalm combine-extension call - and the three
 *                         grVertexLayout calls of an STW hint - whose arguments
 *                         repeat the last ones that reached Glide. ON BY
 *                         DEFAULT since 0.1.89 (Quake III on .124, 2026-12-15:
 *                         0.1.86 107.8 / 108.4 fps, 0.1.88 with the switch
 *                         109.7; 0.1.89 109.7, 107.8 with it off): off only for
 *                         the off words "0" / "off" / "false" / "no"
 *                         (fxst_shadow_switch, pinned below against 0.1.88's
 *                         exactly-"1" rule; a value that is none of its words
 *                         is reported as unknown, for the log - the 0.1.89
 *                         review, shipped in 0.1.91; 0.1.89 itself turned it
 *                         off for "0" / "off" only);
 *   RETROGL_EAGER_TEX=1   download a texture when it is specified instead of at
 *                         its first bind inside the frame loop. Still opt-in
 *                         (no gain measured: 107.8 fps).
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

/* 0.1.88's rule, withdrawn as the shadow's in 0.1.89: on only for exactly "1"
 * (fxsetup.c fxst_env_is_1 - which RETROGL_EAGER_TEX still uses, unchanged) */
static int env_is_1_0188(const char *e)
{
    return e != NULL && e[0] == '1' && e[1] == '\0';
}

TEST(shadow_is_on_by_default_and_0_or_off_turns_it_off)
{
    static const struct { const char *e; int on, known; } t[] = {
        /* unset, empty and the on words: on, known */
        { NULL, 1, 1 }, { "", 1, 1 }, { "  ", 1, 1 }, { "\t", 1, 1 }, { "1", 1, 1 }, { " 1 ", 1, 1 },
        { "on", 1, 1 }, { "ON", 1, 1 }, { "yes", 1, 1 }, { "Yes", 1, 1 }, { "true", 1, 1 },
        { " TRUE\t", 1, 1 },
        /* the off words, either case, blanks around ignored: off, known */
        { "0", 0, 1 }, { " 0", 0, 1 }, { "0 ", 0, 1 }, { "\t0\t", 0, 1 },
        { "off", 0, 1 }, { "OFF", 0, 1 }, { "Off", 0, 1 }, { " oFf\t", 0, 1 },
        { "false", 0, 1 }, { "FALSE", 0, 1 }, { " False ", 0, 1 },
        { "no", 0, 1 }, { "NO", 0, 1 }, { "\tNo", 0, 1 },
        /* none of the words: the default (on) - and NOT known, so the log
         * names the value (0.1.88 read every one of these as off) */
        { "2", 1, 0 }, { "-1", 1, 0 }, { "00", 1, 0 }, { "0.0", 1, 0 }, { "0 0", 1, 0 },
        { "o", 1, 0 }, { "of", 1, 0 }, { "offf", 1, 0 }, { "o ff", 1, 0 }, { "0off", 1, 0 },
        { "disable", 1, 0 }, { "disabled", 1, 0 }, { "\"0\"", 1, 0 }, { "n", 1, 0 },
        { "nope", 1, 0 }, { "fals", 1, 0 }, { "game", 1, 0 }, { "y", 1, 0 },
    };
    int i;
    for (i = 0; i < (int) (sizeof t / sizeof t[0]); i++) {
        int known = 7;
        const int on = fxst_shadow_switch(t[i].e, &known);
        if (on != t[i].on || known != t[i].known) {
            munit_fails++;
            fprintf(stderr, "    FAIL RETROGL_EXT_SHADOW \"%s\": on %d known %d, want %d %d\n",
                    t[i].e ? t[i].e : "(unset)", on, known, t[i].on, t[i].known);
        }
        CHECK_EQ_I(fxst_shadow_switch(t[i].e, NULL), t[i].on);   /* known is optional */
    }
    /* the change, both ways: unset was OFF in 0.1.88 and is ON now; "1" stays
     * on; "0" was off and stays off; "false" / "no" were off and stay off; a
     * junk value flips from off to on - and is reported, never silent */
    CHECK_EQ_I(env_is_1_0188(NULL), 0);
    CHECK_EQ_I(fxst_shadow_switch(NULL, NULL), 1);
    CHECK_EQ_I(env_is_1_0188("1"), 1);
    CHECK_EQ_I(fxst_shadow_switch("1", NULL), 1);
    CHECK_EQ_I(env_is_1_0188("0"), 0);
    CHECK_EQ_I(fxst_shadow_switch("0", NULL), 0);
    CHECK_EQ_I(env_is_1_0188("false"), 0);
    CHECK_EQ_I(fxst_shadow_switch("false", NULL), 0);
    CHECK_EQ_I(env_is_1_0188("no"), 0);
    CHECK_EQ_I(fxst_shadow_switch("no", NULL), 0);
    {
        int known = 1;
        CHECK_EQ_I(env_is_1_0188("disabled"), 0);
        CHECK_EQ_I(fxst_shadow_switch("disabled", &known), 1);
        CHECK_EQ_I(known, 0);
    }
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

/* ---- RETROGL_EAGER_TEX: the decision ----------------------------------- */

static fxst_eager_in eager_ok(void)
{
    fxst_eager_in in;
    memset(&in, 0, sizeof(in));
    in.on = 1; in.target_ok = 1; in.complete = 1; in.levels_ok = 1; in.have_pixels = 1;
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
    in = eager_ok(); in.genmip = 1;        CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_GENMIP);
    in = eager_ok(); in.complete = 0;      CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_INCOMPLETE);
    in = eager_ok(); in.levels_ok = 0;     CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_LEVELS);
    in = eager_ok(); in.have_pixels = 0;   CHECK_EQ_I(fxst_eager_where(&in), FXST_EAGER_NOPIXELS);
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

/* ---- the levels the download reads (fxst_eager_levels) ----------------- */

#define TM_NLV 12          /* MAX_TEXTURE_LEVELS */

/* a WxH chain, levels 0..n-1 specified (with or without texels) */
static void lv_chain(fxst_level *lv, int w, int h, int n, int texels)
{
    int l, ml = 0, m = w > h ? w : h;
    while ((1 << ml) < m) ml++;
    memset(lv, 0, sizeof(fxst_level) * TM_NLV);
    for (l = 0; l < n && l < TM_NLV; l++) {
        lv[l].present = lv[l].driver_data = lv[l].data = 1;
        lv[l].texels = texels;
        lv[l].width = (w >> l) ? (w >> l) : 1;
        lv[l].height = (h >> l) ? (h >> l) : 1;
        lv[l].max_log2 = ml - l;
    }
}

static fxst_eager_in levels_of(const fxst_level *lv, int base, int max_level, int mip, int max_lod)
{
    fxst_eager_in in = eager_ok();
    in.levels_ok = in.have_pixels = in.needs_rescale = 7;   /* must be overwritten */
    fxst_eager_levels(&in, lv, TM_NLV, base, max_level, mip, max_lod, 1);
    return in;
}

TEST(eager_reads_exactly_the_levels_the_download_reads)
{
    fxst_level lv[TM_NLV];
    fxst_eager_in in;

    lv_chain(lv, 256, 256, 9, 1);                 /* a whole 256x256 chain */
    in = levels_of(lv, 0, 1000, 1, 11);
    CHECK(in.levels_ok == 1 && in.have_pixels == 1 && in.needs_rescale == 0, "full chain");

    lv[8].texels = 0;                             /* the 1x1 level is allocate-only */
    in = levels_of(lv, 0, 1000, 1, 11);
    CHECK(in.levels_ok == 1 && in.have_pixels == 0, "mipmapping reads level 8: no texels -> lazy");
    in = levels_of(lv, 0, 1000, 0, 11);
    CHECK(in.levels_ok == 1 && in.have_pixels == 1, "no mipmapping reads the base alone");
    in = levels_of(lv, 0, 7, 1, 11);
    CHECK(in.have_pixels == 1, "MAX_LEVEL 7 stops before level 8");

    lv_chain(lv, 256, 256, 9, 1);
    lv[5].data = 0;                               /* storage missing inside the range */
    in = levels_of(lv, 0, 1000, 1, 11);
    CHECK(in.levels_ok == 0 && in.have_pixels == 0, "a level without storage");
    lv_chain(lv, 256, 256, 9, 1);
    lv[3].driver_data = 0;
    in = levels_of(lv, 0, 1000, 1, 11);
    CHECK(in.levels_ok == 0, "a level without driver data");
    lv_chain(lv, 256, 256, 6, 1);                 /* levels 6..8 missing: incomplete chain */
    in = levels_of(lv, 0, 1000, 1, 11);
    CHECK(in.levels_ok == 0, "a level the download reads is absent");

    lv_chain(lv, 256, 256, 9, 1);                 /* BASE_LEVEL 2: levels 2..8 */
    lv[0].texels = lv[1].texels = 0;
    in = levels_of(lv, 2, 1000, 1, 11);
    CHECK(in.levels_ok == 1 && in.have_pixels == 1, "levels below BASE_LEVEL are not read");
    in = levels_of(lv, 9, 1000, 0, 11);
    CHECK(in.levels_ok == 0, "a BASE_LEVEL past the chain");
    in = levels_of(lv, -1, 1000, 0, 11);
    CHECK(in.levels_ok == 0, "a negative BASE_LEVEL");
    lv[0].max_log2 = 9;                           /* level 0 re-specified at 512x512 */
    in = levels_of(lv, 2, 1000, 1, 11);
    CHECK(in.levels_ok == 0, "maxl is level 0's MaxLog2 (fxTexValidate), not the base level's: "
                             "the download would read a level 9 that does not exist");
    lv[0].present = 0;
    in = levels_of(lv, 2, 1000, 1, 11);
    CHECK(in.levels_ok == 0, "no level 0: fxTexValidate could not take maxl at all");

    /* FX_RESCALE_BIG_TEXURES_HACK: fxTexValidate would rewrite the image */
    lv_chain(lv, 4096, 4096, 13, 1);
    in = levels_of(lv, 0, 1000, 0, 11);
    CHECK(in.needs_rescale == 1, "a 4096 base without mipmaps is rescaled at validation");
    in = levels_of(lv, 0, 11, 1, 11);
    CHECK(in.needs_rescale == 0, "12 levels fit textureMaxLod 11");
    lv_chain(lv, 2048, 2048, 12, 1);
    in = levels_of(lv, 0, 1000, 1, 8);
    CHECK(in.needs_rescale == 1, "maxl - base > textureMaxLod skips LODs at validation");
    in = levels_of(lv, 0, 1000, 0, 11);
    CHECK(in.needs_rescale == 0, "2048 fits 1 << 11");
    {
        fxst_eager_in z = eager_ok();
        z.levels_ok = 5;
        fxst_eager_levels(&z, lv, TM_NLV, 0, 1000, 1, 11, 0);
        CHECK(z.needs_rescale == 0 && z.levels_ok == 1, "the hack compiled out never rescales");
    }
}

/* ---- the coalescing (fxst_pend_*) ------------------------------------- */

TEST(pending_is_decided_once_when_the_application_moves_on)
{
    fxst_pending p;
    int a, b;
    memset(&p, 0, sizeof(p));
    CHECK(fxst_pend_note(&p, &a) == NULL, "nothing was pending");
    CHECK(fxst_pend_note(&p, &a) == NULL, "the same texture again: coalesced");
    CHECK(fxst_pend_note(&p, &a) == NULL, "...and again");
    CHECK(fxst_pend_flush(&p, &a) == NULL, "binding the pending texture itself keeps it pending");
    CHECK(fxst_pend_note(&p, &b) == &a, "another texture noted: decide about the first now");
    CHECK(p.tex == &b, "the new one is pending");
    CHECK(fxst_pend_flush(&p, &a) == &b, "a bind of another texture hands it over");
    CHECK(p.tex == NULL && fxst_pend_flush(&p, NULL) == NULL, "once");
    fxst_pend_note(&p, &a);
    CHECK(fxst_pend_flush(&p, NULL) == &a, "SwapBuffers hands over whatever is pending");
    fxst_pend_note(&p, &b);
    fxst_pend_forget(&p, &a);
    CHECK(p.tex == &b, "forgetting another texture changes nothing");
    fxst_pend_forget(&p, &b);
    CHECK(p.tex == NULL, "a deleted (or bind-downloaded) pending texture is forgotten");
    fxst_pend_note(&p, &a);
    fxst_pend_drop(&p);
    CHECK(p.tex == NULL && fxst_pend_flush(&p, NULL) == NULL, "context destroy: nothing survives");
    CHECK_EQ_U(p.noted, 7);
    CHECK_EQ_U(p.repeats, 2);
    CHECK_EQ_U(p.flushed, 3);
    CHECK_EQ_U(p.forgotten, 1);
}

/* ---- a model of the texture manager under the eager path ----------------
 * fxtexman.c: one free list per pool (UMA: TMU0's for both TMUs), first fit
 * (fxTMFindStartAddr), freed ranges merge with their neighbours, and when no
 * free range fits the least recently bound resident texture is evicted
 * (fxTMFindOldestObject) until one does. fxSetupSingleTMU_NoLock places a
 * texture it finds non-resident in TMU0 (UMA, or one TMU), else in TMU0 when a
 * free range fits there (fxTMCheckStartAddr) and TMU1 when not. The model is
 * the ICD's glue (fxddtex.c hooks, fxsetup.c fxTMEagerNote / Flush / Forget /
 * Load); every DECISION in it is fxstatetex.h's own code:
 *   EAGER_OFF       the switch unset: the hooks do nothing (lazy, as 0.1.86);
 *   EAGER_NOW       RETROGL_EAGER_TEX=1 as built: note at a hook, decide at the
 *                   next note of another texture / bind of another / swap;
 *   EAGER_EACH_HOOK the first 0.1.88 build, kept to pin what it got wrong: it
 *                   decided at every hook, passed havePixels = TRUE from the
 *                   glTexParameter hooks and checked only DriverData + Data. */
enum { EAGER_OFF, EAGER_NOW, EAGER_EACH_HOOK };

#define TM_NTEX 16
#define TM_NRANGE 64
#define TM_GONE 0xdead

typedef struct {
    int alive;                       /* TM_GONE once deleted: the decision must never see it */
    fxst_level lv[TM_NLV];
    int w, h, base, max_level, mip, genmip;
    int resident, tmu;
    unsigned start, size;
    unsigned long last_used;
    unsigned long hooks, hooks_at_eager;    /* specification hooks; at the last eager download */
    int eager, at_bind;              /* downloads of this texture */
} tm_tex;

typedef struct { unsigned start, end; } tm_range;

typedef struct {
    int mode, uma, two_tmus, max_lod;
    tm_range fr[2][TM_NRANGE];
    int nfr[2];
    tm_tex t[TM_NTEX];
    unsigned long bindnum;
    fxst_pending pend;
    unsigned long eager, at_bind, sub_uploads, evictions;
    unsigned long garbage;           /* eager downloads of a level without texels */
    unsigned long reason[FXST_EAGER_NREASON];
    int violations;                  /* invariant breaks, each also reported */
} tman;

static void tm_violation(tman *m, const char *what)
{
    if (m->violations++ < 5) fprintf(stderr, "    model invariant: %s\n", what);
}

static void tm_init(tman *m, int mode, int uma, int two_tmus, unsigned pool)
{
    memset(m, 0, sizeof(*m));
    m->mode = mode; m->uma = uma; m->two_tmus = two_tmus; m->max_lod = 11;
    m->fr[0][0].start = 0; m->fr[0][0].end = pool; m->nfr[0] = 1;
    m->fr[1][0].start = 0; m->fr[1][0].end = pool; m->nfr[1] = 1;
}

static int tm_pool(const tman *m, int tmu) { return m->uma ? 0 : tmu; }

static unsigned tm_room(const tman *m, int tmu)
{
    int p = tm_pool(m, tmu), i;
    unsigned best = 0;
    for (i = 0; i < m->nfr[p]; i++)
        if (m->fr[p][i].end - m->fr[p][i].start > best) best = m->fr[p][i].end - m->fr[p][i].start;
    return best;
}

static void tm_free_range(tman *m, int p, unsigned start, unsigned end)
{
    int i = 0, j;
    while (i < m->nfr[p] && m->fr[p][i].start < start) i++;
    for (j = m->nfr[p]; j > i; j--) m->fr[p][j] = m->fr[p][j - 1];
    m->fr[p][i].start = start; m->fr[p][i].end = end; m->nfr[p]++;
    if (i + 1 < m->nfr[p] && m->fr[p][i].end == m->fr[p][i + 1].start) {
        m->fr[p][i].end = m->fr[p][i + 1].end;
        for (j = i + 1; j + 1 < m->nfr[p]; j++) m->fr[p][j] = m->fr[p][j + 1];
        m->nfr[p]--;
    }
    if (i > 0 && m->fr[p][i - 1].end == m->fr[p][i].start) {
        m->fr[p][i - 1].end = m->fr[p][i].end;
        for (j = i; j + 1 < m->nfr[p]; j++) m->fr[p][j] = m->fr[p][j + 1];
        m->nfr[p]--;
    }
}

static void tm_move_out(tman *m, tm_tex *x)                       /* fxTMMoveOutTM */
{
    if (!x->resident) return;
    tm_free_range(m, tm_pool(m, x->tmu), x->start, x->start + x->size);
    x->resident = 0;
}

static int tm_first_fit(tman *m, int p, unsigned size, unsigned *start)
{
    int i, j;
    for (i = 0; i < m->nfr[p]; i++) {
        if (m->fr[p][i].end - m->fr[p][i].start >= size) {
            *start = m->fr[p][i].start;
            m->fr[p][i].start += size;
            if (m->fr[p][i].start == m->fr[p][i].end) {
                for (j = i; j + 1 < m->nfr[p]; j++) m->fr[p][j] = m->fr[p][j + 1];
                m->nfr[p]--;
            }
            return 1;
        }
    }
    return 0;
}

/* the download size: every level the download reads, 16-bit texels */
static unsigned tm_size(const tm_tex *x)
{
    int maxl = x->max_level < x->lv[0].max_log2 ? x->max_level : x->lv[0].max_log2;
    int last = x->mip ? maxl : x->base, l;
    unsigned s = 0;
    for (l = x->base; l <= last && l < TM_NLV; l++) s += 2u * (unsigned)(x->lv[l].width * x->lv[l].height);
    return s;
}

/* Mesa's completeness, for a chain whose sizes are consistent by construction */
static int tm_complete(const tm_tex *x)
{
    int maxl, l;
    if (x->base < 0 || x->base >= TM_NLV || !x->lv[x->base].present) return 0;
    if (!x->mip) return 1;
    maxl = x->max_level < x->lv[0].max_log2 ? x->max_level : x->lv[0].max_log2;
    if (maxl < x->base) return 0;
    for (l = x->base; l <= maxl; l++) if (!x->lv[l].present) return 0;
    return 1;
}

/* fxTMMoveInTM_NoLock; may_evict = 0 for the eager path (it checked the room) */
static int tm_move_in(tman *m, tm_tex *x, int tmu, int may_evict)
{
    int p = tm_pool(m, tmu);
    if (m->mode == EAGER_NOW) fxst_pend_forget(&m->pend, x);     /* fxTMEagerForget */
    x->size = tm_size(x);
    while (!tm_first_fit(m, p, x->size, &x->start)) {
        tm_tex *old = NULL; int i;
        if (!may_evict) { tm_violation(m, "an eager download needed an eviction"); return 0; }
        for (i = 0; i < TM_NTEX; i++) {
            tm_tex *y = &m->t[i];
            if (y->alive == 1 && y->resident && tm_pool(m, y->tmu) == p && (!old || y->last_used < old->last_used))
                old = y;
        }
        if (!old) return 0;
        tm_move_out(m, old);
        m->evictions++;
    }
    x->resident = 1; x->tmu = tmu;
    return 1;
}

/* fxSetupSingleTMU_NoLock's own placement of a non-resident texture, written
 * the way the ICD writes it (LODblend is never set on Napalm):
 *   if (fxMesa->haveTwoTMUs) {
 *      if (fxTMCheckStartAddr(fxMesa, FX_TMU0, ti)) -> FX_TMU0   (UMA: always TRUE;
 *      else                                         -> FX_TMU1    else a free range fits)
 *   } else                                          -> FX_TMU0                        */
static int tm_first_bind_tmu(const tman *m, const tm_tex *x)
{
    if (m->two_tmus) {
        int check = m->uma ? 1 : (tm_room(m, 0) >= tm_size(x));
        return check ? FXST_EAGER_TMU0 : FXST_EAGER_TMU1;
    }
    return FXST_EAGER_TMU0;
}

/* fxTMEagerLoad: the decision is fxstatetex.h's; this gathers its inputs */
static void tm_decide(tman *m, tm_tex *x, int old_have_pixels)
{
    fxst_eager_in in;
    int where, l, last, maxl, lazy;
    if (x->alive != 1) { tm_violation(m, "a deleted texture reached the decision"); return; }
    memset(&in, 0, sizeof(in));
    in.on = 1; in.target_ok = 1; in.resident = x->resident; in.genmip = x->genmip;
    in.two_tmus = m->two_tmus; in.uma = m->uma;
    if (!in.resident && !in.genmip) {
        in.complete = tm_complete(x);
        if (in.complete)
            fxst_eager_levels(&in, x->lv, TM_NLV, x->base, x->max_level, x->mip, m->max_lod, 1);
    }
    if (m->mode == EAGER_EACH_HOOK)
        in.have_pixels = old_have_pixels;   /* the first build: havePixels from the hook */
    where = fxst_eager_gate(&in);
    if (where == 0) {
        in.size = tm_size(x);
        in.room0 = tm_room(m, 0);
        in.room1 = (m->two_tmus && !m->uma) ? tm_room(m, 1) : 0;
        where = fxst_eager_where(&in);
    }
    if (where < 0) { m->reason[-where]++; return; }
    lazy = tm_first_bind_tmu(m, x);
    if (where != lazy) tm_violation(m, "eager placement differs from the first bind's");
    maxl = x->max_level < x->lv[0].max_log2 ? x->max_level : x->lv[0].max_log2;
    last = x->mip ? maxl : x->base;
    for (l = x->base; l <= last; l++)
        if (!x->lv[l].texels) { m->garbage++; break; }
    if (m->mode == EAGER_NOW && x->hooks == x->hooks_at_eager && x->eager)
        tm_violation(m, "a second eager download with no specification change between");
    if (tm_move_in(m, x, where, 0)) {
        m->eager++; x->eager++; x->hooks_at_eager = x->hooks;
    }
}

/* fxTexInvalidate + the hook after it (fxDDTexImage2D / fxDDTexParam) */
static void tm_hook(tman *m, tm_tex *x, int have_pixels)
{
    x->hooks++;
    tm_move_out(m, x);
    if (m->mode == EAGER_NOW) {
        tm_tex *prev = (tm_tex *) fxst_pend_note(&m->pend, x);          /* fxTMEagerNote */
        if (prev) tm_decide(m, prev, 1);
    }
    else if (m->mode == EAGER_EACH_HOOK)
        tm_decide(m, x, have_pixels);
}

/* glTexImage2D(level, data or NULL) */
static void tm_teximage(tman *m, int i, int level, int data)
{
    tm_tex *x = &m->t[i];
    fxst_level *v = &x->lv[level];
    int ml = 0, mx = x->w > x->h ? x->w : x->h;
    while ((1 << ml) < mx) ml++;
    v->present = v->driver_data = v->data = 1;
    v->texels = data;                                  /* fxstTexels */
    v->width = (x->w >> level) ? (x->w >> level) : 1;
    v->height = (x->h >> level) ? (x->h >> level) : 1;
    v->max_log2 = ml - level;
    tm_hook(m, x, data);
}
static void tm_min_filter(tman *m, int i, int mip) { m->t[i].mip = mip; tm_hook(m, &m->t[i], 1); }

/* glTexSubImage2D: a resident (validated) texture reloads at once, else only
 * its CPU copy changes (fxTexInvalidate); a whole-level one gives the level texels */
static void tm_subimage(tman *m, int i, int level, int whole)
{
    tm_tex *x = &m->t[i];
    if (!x->lv[level].present) return;
    if (whole && m->mode == EAGER_NOW) x->lv[level].texels = 1;
    if (x->resident) m->sub_uploads++;
}

static void tm_bind(tman *m, int i)                                  /* fxDDTexBind */
{
    if (m->mode == EAGER_NOW) {
        tm_tex *prev = (tm_tex *) fxst_pend_flush(&m->pend, &m->t[i]);   /* fxTMEagerFlush */
        if (prev) tm_decide(m, prev, 1);
    }
    m->t[i].last_used = ++m->bindnum;
}

/* a draw with texture i alone: fxSetupSingleTMU_NoLock (Mesa only enables a complete one) */
static void tm_draw(tman *m, int i)
{
    tm_tex *x = &m->t[i];
    if (!tm_complete(x)) return;                       /* Mesa leaves the unit disabled */
    x->last_used = m->bindnum;                         /* ti->lastTimeUsed = texBindNumber */
    if (x->resident) return;
    if (!tm_move_in(m, x, tm_first_bind_tmu(m, x), 1))
        return;
    m->at_bind++; x->at_bind++;
}

static void tm_swap(tman *m)                                         /* fxMesaSwapBuffers */
{
    if (m->mode == EAGER_NOW) {
        tm_tex *prev = (tm_tex *) fxst_pend_flush(&m->pend, NULL);
        if (prev) tm_decide(m, prev, 1);
    }
}

static void tm_delete(tman *m, int i)                                /* fxDDTexDel */
{
    tm_tex *x = &m->t[i];
    if (m->mode == EAGER_NOW) fxst_pend_forget(&m->pend, x);     /* fxTMEagerForget */
    tm_move_out(m, x);
    memset(x, 0, sizeof(*x));
    x->alive = TM_GONE;
}

static void tm_new(tman *m, int i, int w, int h)                     /* glGenTextures + bind */
{
    tm_tex *x = &m->t[i];
    memset(x, 0, sizeof(*x));
    x->alive = 1; x->w = w; x->h = h; x->max_level = 1000; x->mip = 1;  /* GL default min filter mipmaps */
    tm_bind(m, i);
}

/* Quake III's R_CreateImage + Upload32: bind, every level with data, then
 * MIN/MAG filter and wrap (only MIN_FILTER reaches a hook) */
static void tm_q3_image(tman *m, int i, int w, int h, int mipmap)
{
    int l = 0;
    tm_new(m, i, w, h);
    for (;;) {
        tm_teximage(m, i, l, 1);
        if (!mipmap || ((w >> l) <= 1 && (h >> l) <= 1)) break;
        l++;
    }
    tm_min_filter(m, i, mipmap);
}

TEST(a_chain_respecified_level_by_level_goes_down_once)
{
    /* the review's case: a complete 9-level 256x256 texture re-specified level
     * by level. Each glTexImage moves it out (fxTexInvalidate) and the other
     * levels still make it complete. */
    static tman m;
    int mode, l;
    for (mode = EAGER_OFF; mode <= EAGER_EACH_HOOK; mode++) {
        int eager0, bind0;
        tm_init(&m, mode, 1, 1, 64u << 20);
        tm_q3_image(&m, 0, 256, 256, 1);
        tm_new(&m, 1, 64, 64);                 /* the application moves on */
        tm_draw(&m, 0);                        /* resident either way now */
        CHECK(m.t[0].resident, "resident before the re-specification");
        eager0 = m.t[0].eager; bind0 = m.t[0].at_bind;
        tm_bind(&m, 0);
        for (l = 0; l <= 8; l++) tm_teximage(&m, 0, l, 1);
        tm_bind(&m, 1);
        tm_swap(&m);
        if (mode == EAGER_OFF)
            CHECK_EQ_I(m.t[0].eager, 0);               /* lazy: one download at the next draw */
        else if (mode == EAGER_NOW)
            CHECK_EQ_I(m.t[0].eager - eager0, 1);      /* coalesced: the chain goes down once */
        else
            CHECK_EQ_I(m.t[0].eager - eager0, 9);      /* the first build: nine whole chains */
        tm_draw(&m, 0);
        CHECK(m.t[0].resident, "drawn");
        CHECK_EQ_I(m.t[0].at_bind - bind0, mode == EAGER_OFF ? 1 : 0);
        CHECK_EQ_I(m.violations, 0);
    }
}

TEST(quake3_loads_each_image_once_and_draws_without_a_download)
{
    static tman m;
    int mode, i;
    for (mode = EAGER_OFF; mode <= EAGER_EACH_HOOK; mode++) {
        unsigned long at_bind_load;
        tm_init(&m, mode, 1, 1, 64u << 20);
        for (i = 0; i < 8; i++) tm_q3_image(&m, i, 128 >> (i & 1), 128, 1);     /* mipmapped */
        for (i = 8; i < 12; i++) tm_q3_image(&m, i, 128, 128, 0);               /* lightmaps */
        tm_swap(&m);                           /* the loading screen's last frame */
        at_bind_load = m.at_bind;
        for (i = 0; i < 12; i++) { tm_bind(&m, i); tm_draw(&m, i); }           /* the first frame */
        tm_swap(&m);
        if (mode == EAGER_OFF) {
            CHECK_EQ_U(m.eager, 0);
            CHECK_EQ_U(m.at_bind - at_bind_load, 12);   /* every image inside the frame */
        } else if (mode == EAGER_NOW) {
            for (i = 0; i < 12; i++) CHECK_EQ_I(m.t[i].eager, 1);
            CHECK_EQ_U(m.at_bind - at_bind_load, 0);    /* nothing inside the frame */
        } else {
            for (i = 0; i < 8; i++) CHECK_EQ_I(m.t[i].eager, 2);   /* last level, then MIN_FILTER */
            for (i = 8; i < 12; i++) CHECK_EQ_I(m.t[i].eager, 1);
        }
        CHECK_EQ_I(m.violations, 0);
        CHECK_EQ_U(m.garbage, 0);
    }
}

TEST(an_allocate_only_texture_stays_lazy_until_it_has_texels)
{
    /* the review's case: glTexImage2D(NULL) then glTexParameter(MIN_FILTER).
     * The first build downloaded the uninitialised storage, after which every
     * glTexSubImage2D filling it went to the card at once. */
    static tman m;
    int mode, k;
    for (mode = EAGER_NOW; mode <= EAGER_EACH_HOOK; mode++) {
        tm_init(&m, mode, 1, 1, 64u << 20);
        tm_new(&m, 0, 256, 256);
        tm_teximage(&m, 0, 0, 0);              /* allocate only */
        tm_min_filter(&m, 0, 0);               /* GL_LINEAR: complete now */
        tm_new(&m, 1, 64, 64);                 /* moves on */
        for (k = 0; k < 4; k++) tm_subimage(&m, 0, 0, 0);   /* filled in four strips */
        tm_swap(&m);
        if (mode == EAGER_NOW) {
            CHECK_EQ_I(m.t[0].eager, 0);
            CHECK_EQ_U(m.reason[-FXST_EAGER_NOPIXELS], 1);
            CHECK_EQ_U(m.sub_uploads, 0);      /* only the CPU copy changes, as when lazy */
            CHECK_EQ_U(m.garbage, 0);
        } else {
            CHECK_EQ_I(m.t[0].eager, 1);       /* the defect, pinned */
            CHECK_EQ_U(m.garbage, 1);
            CHECK_EQ_U(m.sub_uploads, 4);
        }
        tm_bind(&m, 0); tm_draw(&m, 0);
        CHECK(m.t[0].resident, "the first bind downloads it, filled");
    }
    /* a sub-image covering the whole level gives it texels: eager again */
    tm_init(&m, EAGER_NOW, 1, 1, 64u << 20);
    tm_new(&m, 0, 256, 256);
    tm_teximage(&m, 0, 0, 0);
    tm_subimage(&m, 0, 0, 1);
    tm_min_filter(&m, 0, 0);
    tm_swap(&m);
    CHECK_EQ_I(m.t[0].eager, 1);
    CHECK_EQ_U(m.garbage, 0);
    CHECK_EQ_I(m.violations, 0);
}

TEST(a_pending_texture_the_first_bind_downloads_is_not_downloaded_again)
{
    static tman m;
    unsigned long decided;
    tm_init(&m, EAGER_NOW, 1, 1, 540u << 10);   /* 32 KB + 512 KB do not fit */
    tm_q3_image(&m, 0, 128, 128, 0);
    CHECK(m.pend.tex == &m.t[0], "pending after its specification");
    tm_draw(&m, 0);                            /* drawn before anything flushed it */
    CHECK(m.pend.tex == NULL, "the lazy download forgot it (fxTMMoveInTM_NoLock)");
    CHECK_EQ_U(m.pend.forgotten, 1);
    decided = m.pend.flushed;
    tm_swap(&m);
    tm_new(&m, 1, 512, 512);                   /* a big one evicts texture 0... */
    tm_teximage(&m, 1, 0, 1); tm_min_filter(&m, 1, 0);
    tm_draw(&m, 1);
    CHECK(!m.t[0].resident, "evicted");
    tm_delete(&m, 1);                          /* ...room again... */
    tm_swap(&m);
    CHECK_EQ_U(m.pend.flushed, decided);       /* ...and no flush ever decides about it */
    CHECK_EQ_I(m.t[0].eager, 0);
    CHECK_EQ_I(m.t[0].at_bind, 1);
    CHECK_EQ_I(m.violations, 0);
}

TEST(a_deleted_pending_texture_is_forgotten)
{
    static tman m;
    tm_init(&m, EAGER_NOW, 1, 1, 64u << 20);
    tm_q3_image(&m, 0, 64, 64, 1);
    CHECK(m.pend.tex == &m.t[0], "pending after its specification");
    tm_delete(&m, 0);
    CHECK(m.pend.tex == NULL, "glDeleteTextures forgets it");
    tm_new(&m, 1, 64, 64);                     /* a bind: nothing to decide about */
    tm_swap(&m);
    CHECK_EQ_I(m.violations, 0);               /* tm_decide never saw the dead object */
    CHECK_EQ_U(m.eager, 0);
}

TEST(random_streams_keep_every_eager_invariant)
{
    /* any order of specification, filters, sub-images, binds, draws, swaps and
     * deletions, on UMA and split pools, small enough to evict: an eager
     * download never evicts, never sends a level without texels, lands where
     * the first bind would put it, never repeats without a specification
     * change between, and the pending pointer never outlives its texture */
    static tman m;
    int run, r;
    unsigned long eager = 0, decided = 0, lazy = 0, why[FXST_EAGER_NREASON];
    memset(why, 0, sizeof(why));
    rng_state = 0x0badf00du;
    for (run = 0; run < 400; run++) {
        int step;
        tm_init(&m, EAGER_NOW, (int)(rnd() & 1), 1, (32u + rnd() % 160u) << 10);
        for (step = 0; step < 400; step++) {
            int i = (int)(rnd() % TM_NTEX), r = (int)(rnd() % 100);
            tm_tex *x = &m.t[i];
            int ml = 0, mx;
            if (x->alive != 1) { tm_new(&m, i, 16 << (rnd() % 5), 16 << (rnd() % 5)); continue; }
            mx = x->w > x->h ? x->w : x->h;
            while ((1 << ml) < mx) ml++;
            if (r < 12) {                                   /* a whole chain, as games load */
                int l, data = (rnd() % 8) != 0;
                for (l = 0; l <= ml; l++) tm_teximage(&m, i, l, data);
            }
            else if (r < 30)
                tm_teximage(&m, i, (int)(rnd() % (unsigned)(ml + 1)), (rnd() % 6) != 0);
            else if (r < 40) tm_min_filter(&m, i, (int)(rnd() & 1));
            else if (r < 46) { x->base = (int)(rnd() % 3); tm_hook(&m, x, 1); }     /* BASE_LEVEL */
            else if (r < 52) { x->max_level = 2 + (int)(rnd() % 8); tm_hook(&m, x, 1); } /* MAX_LEVEL */
            else if (r < 60) tm_subimage(&m, i, (int)(rnd() % 3), (int)(rnd() & 1));
            else if (r < 75) tm_bind(&m, i);
            else if (r < 92) tm_draw(&m, i);
            else if (r < 97) tm_swap(&m);
            else tm_delete(&m, i);
            if (m.pend.tex && ((tm_tex *) m.pend.tex)->alive != 1)
                tm_violation(&m, "the pending pointer outlived its texture");
            if (m.pend.tex && ((tm_tex *) m.pend.tex)->resident)
                tm_violation(&m, "a resident texture is pending");
        }
        eager += m.eager; decided += m.pend.flushed; lazy += m.at_bind;
        for (r = 1; r < FXST_EAGER_NREASON; r++) why[r] += m.reason[r];
        if (m.violations || m.garbage) break;
    }
    printf("    %d runs: %lu decisions -> %lu eager downloads; lazy: no-pixels %lu incomplete %lu "
           "no-room %lu resident %lu; %lu downloads at a bind\n", run, decided, eager,
           why[-FXST_EAGER_NOPIXELS], why[-FXST_EAGER_INCOMPLETE], why[-FXST_EAGER_NOROOM],
           why[-FXST_EAGER_RESIDENT], lazy);
    CHECK_EQ_I(m.violations, 0);
    CHECK_EQ_U(m.garbage, 0);
    CHECK_EQ_U(why[-FXST_EAGER_RESIDENT], 0);       /* nothing resident is ever pending */
    CHECK(eager > 1000 && lazy > 100, "the streams exercised both paths");
    CHECK(why[-FXST_EAGER_NOPIXELS] && why[-FXST_EAGER_INCOMPLETE] && why[-FXST_EAGER_NOROOM],
          "every stay-lazy reason the streams can reach was reached");
}

MUNIT_MAIN("ICD 0.1.88/0.1.89/0.1.91 RETROGL_EXT_SHADOW (default on) / RETROGL_EAGER_TEX (fxstatetex.h)", {
    RUN(header_under_test);
    RUN(shadow_is_on_by_default_and_0_or_off_turns_it_off);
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
    RUN(eager_reads_exactly_the_levels_the_download_reads);
    RUN(pending_is_decided_once_when_the_application_moves_on);
    RUN(a_chain_respecified_level_by_level_goes_down_once);
    RUN(quake3_loads_each_image_once_and_draws_without_a_download);
    RUN(an_allocate_only_texture_stays_lazy_until_it_has_texels);
    RUN(a_pending_texture_the_first_bind_downloads_is_not_downloaded_again);
    RUN(a_deleted_pending_texture_is_forgotten);
    RUN(random_streams_keep_every_eager_invariant);
})
