/*
** g2on3.h - [retro3dfx g2on3] the Glide 2 API over OUR Glide 3 (h5), as pure
** C: no Win32, no Glide headers, no hardware access.
**
** Clean-room lane (voodoo-cleanroom; fork voidsstr/retro3dfx-glide, branch
** retro3dfx-g2on3). g2on3.c is the DLL (glide2x.dll) that a Glide 2 game
** loads on a Voodoo 4/5; every decision it makes about translating a Glide 2
** call into Glide 3 calls is a function or a table HERE, and the retro-agent
** native test tests/native/test_glide2_g2on3.c includes this file - the true
** source when its checkout's fork clone carries it, else the byte-identical
** pin tests/native/g2on3_pin.h - so the test runs the code the DLL runs.
**
** Provenance: every value below is taken from 3dfx's GPL Glide release
** (glide2x/h3/glide/src/glide.h + incsrc/sst1vid.h for Glide 2, glide3x/h5/
** glide3/src/glide.h + gtex.c + gglide.c for Glide 3), never from the vintage
** retro-3dfx tree (3dfx's unreleased H5 source) and never from AmigaMerlin's
** binary - that one was only inspected for its export table.
** Design and the evidence behind it: voodoo-cleanroom/docs/glide2-h5-plan.md.
**
** Sections: 1 types, 2 constants (Glide 2 and Glide 3 values side by side),
** 3 texture LOD/aspect, 4 the vertex layout (zero copy), 5 fog, 6 colour,
** 7 combine utilities, 8 hardware configuration, 9 the GrState side table,
** 10 screen resolutions, 11 polygons, 12 version string.
*/
#ifndef G2ON3_H
#define G2ON3_H

/* ---- 1. types ---------------------------------------------------------- */
typedef int          g2_i32;
typedef unsigned int g2_u32;      /* 32 bits on ILP32 (the DLL) and LP64 (the tests) */

/* ---- 2. constants ------------------------------------------------------ */
/* Glide 2 (glide2x/h3/glide/src/glide.h) */
#define G2_LOD_256            0       /* .. G2_LOD_1 = 8: LARGER texture = SMALLER number */
#define G2_LOD_1              8
#define G2_ASPECT_8x1         0       /* .. G2_ASPECT_1x8 = 6 */
#define G2_ASPECT_1x8         6
#define G2_FOG_DISABLE        0x0
#define G2_FOG_WITH_ITERATED_ALPHA 0x1
#define G2_FOG_WITH_TABLE     0x2
#define G2_FOG_WITH_ITERATED_Z 0x3
#define G2_FOG_MULT2          0x100
#define G2_FOG_ADD2           0x200
#define G2_STWHINT_W_DIFF_FBI   0x01
#define G2_STWHINT_W_DIFF_TMU0  0x02
#define G2_STWHINT_ST_DIFF_TMU0 0x04
#define G2_STWHINT_W_DIFF_TMU1  0x08
#define G2_STWHINT_ST_DIFF_TMU1 0x10
#define G2_STWHINT_W_DIFF_TMU2  0x20
#define G2_STWHINT_ST_DIFF_TMU2 0x40
#define G2_HINT_STWHINT              0
#define G2_HINT_FIFOCHECKHINT        1
#define G2_HINT_FPUPRECISION         2
#define G2_HINT_ALLOW_MIPMAP_DITHER  3
#define G2_COLORFORMAT_ARGB   0
#define G2_COLORFORMAT_ABGR   1
#define G2_COLORFORMAT_RGBA   2
#define G2_COLORFORMAT_BGRA   3
#define G2_SSTTYPE_VOODOO     0       /* what 3dfx's own h3 glide2x reports for a Banshee/V3 */
#define G2_STATE_SIZE         312     /* sizeof(GrState) in Glide 2's public glide.h */
#define G2_VERTEX_SIZE        60      /* sizeof(GrVertex), GLIDE_NUM_TMU 2 (the SDK default) */
#define G2_MAX_NUM_SST        4
#define G2_NUM_TMU            2       /* tmuConfig[] in GrVoodooConfig_t */

/* Glide 3 (glide3x/h5/glide3/src/glide.h) */
#define G3_LOD_LOG2_256       8       /* .. G3_LOD_LOG2_1 = 0 */
#define G3_ASPECT_LOG2_8x1    3       /* .. G3_ASPECT_LOG2_1x8 = -3 */
#define G3_FOG_DISABLE                    0x0
#define G3_FOG_WITH_TABLE_ON_Q            0x2
#define G3_FOG_WITH_ITERATED_Z            0x3
#define G3_FOG_WITH_ITERATED_ALPHA_EXT    0x4
#define G3_FOG_MULT2                      0x100
#define G3_FOG_ADD2                       0x200
#define G3_PARAM_XY       0x01
#define G3_PARAM_Z        0x02
#define G3_PARAM_Q        0x04
#define G3_PARAM_A        0x10
#define G3_PARAM_RGB      0x20
#define G3_PARAM_ST0      0x40
#define G3_PARAM_ST1      0x41
#define G3_PARAM_Q0       0x50
#define G3_PARAM_Q1       0x51
#define G3_PARAM_DISABLE  0x00
#define G3_PARAM_ENABLE   0x01
#define G3_POLYGON        3
#define G3_AA_ORDERED            0x01
#define G3_ALLOW_MIPMAP_DITHER   0x02
#define G3_SHAMELESS_PLUG        0x04
#define G3_WINDOW_COORDS         0x00
#define G3_FIFO_FULLNESS         0x03
#define G3_GLIDE_STATE_SIZE      0x06
#define G3_IS_BUSY               0x08
#define G3_MEMORY_FB             0x0c
#define G3_MEMORY_TMU            0x0d
#define G3_NUM_BOARDS            0x0f
#define G3_NUM_TMU               0x13
#define G3_PENDING_BUFFERSWAPS   0x14
#define G3_REVISION_FB           0x15
#define G3_REVISION_TMU          0x16
#define G3_STATS_PIXELS_AFUNC_FAIL     0x18
#define G3_STATS_PIXELS_CHROMA_FAIL    0x19
#define G3_STATS_PIXELS_DEPTHFUNC_FAIL 0x1a
#define G3_STATS_PIXELS_IN             0x1b
#define G3_STATS_PIXELS_OUT            0x1c
#define G3_STATS_PIXELS                0x1d
#define G3_STATS_TRIANGLES_IN          0x1f
#define G3_STATS_TRIANGLES_OUT         0x20
#define G3_STATS_TRIANGLES             0x21
#define G3_VIDEO_POSITION        0x25
#define G3_VIEWPORT              0x26
#define G3_VERSION               0xa4

/* combine enums - identical numbers in Glide 2 and Glide 3 */
#define GC_FUNCTION_ZERO                              0x0
#define GC_FUNCTION_LOCAL                             0x1
#define GC_FUNCTION_LOCAL_ALPHA                       0x2
#define GC_FUNCTION_SCALE_OTHER                       0x3
#define GC_FUNCTION_SCALE_OTHER_ADD_LOCAL             0x4
#define GC_FUNCTION_SCALE_OTHER_ADD_LOCAL_ALPHA       0x5
#define GC_FUNCTION_SCALE_OTHER_MINUS_LOCAL           0x6
#define GC_FUNCTION_BLEND                             0x7  /* SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL */
#define GC_FUNCTION_SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL_ALPHA 0x8
#define GC_FUNCTION_SCALE_MINUS_LOCAL_ADD_LOCAL       0x9
#define GC_FUNCTION_SCALE_MINUS_LOCAL_ADD_LOCAL_ALPHA 0x10
#define GC_FACTOR_NONE                  0x0
#define GC_FACTOR_LOCAL                 0x1
#define GC_FACTOR_OTHER_ALPHA           0x2
#define GC_FACTOR_LOCAL_ALPHA           0x3
#define GC_FACTOR_TEXTURE_ALPHA         0x4   /* = DETAIL_FACTOR */
#define GC_FACTOR_LOD_FRACTION          0x5   /* = TEXTURE_RGB */
#define GC_FACTOR_ONE                   0x8
#define GC_FACTOR_ONE_MINUS_DETAIL      0xc
#define GC_FACTOR_ONE_MINUS_LOD_FRACTION 0xd
#define GC_LOCAL_ITERATED  0x0
#define GC_LOCAL_CONSTANT  0x1
#define GC_LOCAL_NONE      0x1
#define GC_OTHER_ITERATED  0x0
#define GC_OTHER_TEXTURE   0x1
#define GC_OTHER_NONE      0x2

/* ---- 3. texture LOD and aspect ----------------------------------------
** Glide 2 counts LODs from the LARGE end (GR_LOD_256 = 0 .. GR_LOD_1 = 8) and
** aspects 0..6 from 8x1; Glide 3 counts log2 sizes (GR_LOD_LOG2_256 = 8 ..
** _1 = 0) and aspects 3..-3. Every texture entry point that carries one of
** them goes through these. An out-of-range input is passed through unchanged
** and reported (*bad = 1), so the DLL can log it rather than invent a size. */
static int g2_lod_to_g3(g2_i32 lod2, int *bad)
{
    if (lod2 < G2_LOD_256 || lod2 > G2_LOD_1) { if (bad) *bad = 1; return lod2; }
    return G3_LOD_LOG2_256 - lod2;
}
static int g2_aspect_to_g3(g2_i32 asp2, int *bad)
{
    if (asp2 < G2_ASPECT_8x1 || asp2 > G2_ASPECT_1x8) { if (bad) *bad = 1; return asp2; }
    return G3_ASPECT_LOG2_8x1 - asp2;
}
static int g3_lod_to_g2(g2_i32 lod3)    { return G3_LOD_LOG2_256 - lod3; }
static int g3_aspect_to_g2(g2_i32 asp3) { return G3_ASPECT_LOG2_8x1 - asp3; }

/* GrTexInfo has the same layout in both APIs (four 32-bit ints + a data
** pointer); only the three enum fields change meaning. */
typedef struct { g2_i32 smallLod, largeLod, aspect, format; } g2_texinfo_enums;
static int g2_texinfo_to_g3(const g2_texinfo_enums *in, g2_texinfo_enums *out)
{
    int bad = 0;
    out->smallLod = g2_lod_to_g3(in->smallLod, &bad);
    out->largeLod = g2_lod_to_g3(in->largeLod, &bad);
    out->aspect   = g2_aspect_to_g3(in->aspect, &bad);
    out->format   = in->format;        /* GR_TEXFMT_* numbers are shared */
    return bad;
}

/* ---- 4. the vertex layout - Glide 2's GrVertex IS the Glide 3 vertex ------
** Glide 3's grVertexLayout lets the application say where each parameter
** sits. We describe Glide 2's GrVertex to it once, so every Glide 2 draw call
** hands the GAME's own vertex pointer straight to Glide 3: no copy, no
** conversion, per vertex or per call. Offsets in bytes:
**   x 0, y 4, z 8 (Glide 2 ignores it), r 12, g 16, b 20, ooz 24, a 28,
**   oow 32, tmuvtx[0] {sow 36, tow 40, oow 44}, tmuvtx[1] {48, 52, 56}.
** Glide 2 sends a TMU's own s/t or 1/w only when the application said they
** differ (grHints GR_HINT_STWHINT) - otherwise the hardware broadcasts TMU0's
** s/t and the vertex 1/w, and the application need not fill tmuvtx[1] at all.
** Glide 3 makes the same choice from the layout alone (gglide.c
** _grUpdateParamIndex: an ST1/Q0/Q1 left disabled is pruned and broadcast), so
** the layout follows the hint - and one case the hint does not cover:
** Glide 2 keeps TMU1's own s/t whenever TMU0 is not texturing (only TMU1 is
** active, e.g. TMU0 in pass-through), while Glide 3 with ST1 disabled would
** prune them away and send no texture coordinates at all. */
#define G2V_OFF_XY    0
#define G2V_OFF_RGB  12
#define G2V_OFF_OOZ  24
#define G2V_OFF_A    28
#define G2V_OFF_OOW  32
#define G2V_OFF_ST0  36
#define G2V_OFF_Q0   44
#define G2V_OFF_ST1  48
#define G2V_OFF_Q1   56

/* Does a TMU's grTexCombine use its own texture? - glide3x/h5 gtex.c's
** tmuMaskShadow rule, function by function and factor by factor. */
static int g2_tmu_uses_local(g2_i32 rgb_fn, g2_i32 rgb_factor, g2_i32 a_fn, g2_i32 a_factor)
{
    int f;
    if ((rgb_factor & 7) == GC_FACTOR_LOCAL || (rgb_factor & 7) == GC_FACTOR_LOCAL_ALPHA) return 1;
    if ((a_factor & 7) == GC_FACTOR_LOCAL || (a_factor & 7) == GC_FACTOR_LOCAL_ALPHA) return 1;
    for (f = 0; f < 2; f++) {
        g2_i32 fn = f ? a_fn : rgb_fn;
        if (fn != GC_FUNCTION_ZERO && fn != GC_FUNCTION_SCALE_OTHER) return 1;
    }
    return 0;
}

typedef struct { int st1, q0, q1; } g2_layout;
static g2_layout g2_layout_plan(g2_u32 stwhints, int tmu0_local, int tmu1_local)
{
    g2_layout l;
    l.st1 = (stwhints & G2_STWHINT_ST_DIFF_TMU1) || (tmu1_local && !tmu0_local);
    l.q0  = (stwhints & G2_STWHINT_W_DIFF_TMU0) ? 1 : 0;
    l.q1  = (stwhints & G2_STWHINT_W_DIFF_TMU1) ? 1 : 0;
    return l;
}

/* ---- 5. fog --------------------------------------------------------------
** The numbers agree except iterated alpha (2: 1, 3: GR_FOG_WITH_ITERATED_ALPHA_EXT
** 4). Glide 2's W-table fog reads oow; Glide 3's TABLE_ON_Q reads the layout's
** Q, which IS oow (section 4). The MULT2/ADD2 bits are shared. */
static g2_u32 g2_fogmode_to_g3(g2_u32 m)
{
    g2_u32 base = m & 0xff, bits = m & (G2_FOG_MULT2 | G2_FOG_ADD2);
    if (base == G2_FOG_WITH_ITERATED_ALPHA) base = G3_FOG_WITH_ITERATED_ALPHA_EXT;
    return base | bits;
}

/* ---- 6. colour ------------------------------------------------------------
** grConstantColorValue4(a, r, g, b) (Glide 2 only) packs the four floats into
** a GrColor_t in the colour format the window was opened with, for Glide 3's
** grConstantColorValue. Components clamp to [0,255] and truncate. */
static g2_u32 g2_chan(float v)
{
    if (!(v > 0.0f)) return 0;          /* also NaN */
    if (v >= 255.0f) return 255;
    return (g2_u32)v;
}
static g2_u32 g2_pack_color(g2_i32 cformat, float a, float r, float g, float b)
{
    g2_u32 A = g2_chan(a), R = g2_chan(r), G = g2_chan(g), B = g2_chan(b);
    switch (cformat) {
    case G2_COLORFORMAT_ABGR: return (A << 24) | (B << 16) | (G << 8) | R;
    case G2_COLORFORMAT_RGBA: return (R << 24) | (G << 16) | (B << 8) | A;
    case G2_COLORFORMAT_BGRA: return (B << 24) | (G << 16) | (R << 8) | A;
    default:                  return (A << 24) | (R << 16) | (G << 8) | B;   /* ARGB */
    }
}

/* ---- 7. Glide 2's combine utilities -------------------------------------
** guColorCombineFunction, guAlphaSource and gu/grTexCombineFunction are not in
** Glide 3; they are tables of grColorCombine/grAlphaCombine/grTexCombine
** arguments, ported entry by entry from the GPL glide2x/h3 gu.c and
** digutex.c. A row with valid = 0 is an argument 3dfx's code rejected. */
typedef struct { int valid; g2_i32 fn, factor, local, other, invert; } g2_cc_args;
typedef struct { int valid; g2_i32 rgb_fn, rgb_factor, a_fn, a_factor, rgb_inv, a_inv; } g2_tc_args;

static g2_cc_args g2_color_combine_fn(g2_i32 fnc, int *delta0)
{
    g2_cc_args a = { 1, GC_FUNCTION_ZERO, GC_FACTOR_NONE, GC_LOCAL_NONE, GC_OTHER_NONE, 0 };
    if (delta0) *delta0 = (fnc == 0x3 || fnc == 0x7);   /* ITRGB_DELTA0 forms: see the plan, gaps */
    switch (fnc) {
    case 0x0: break;                                                                 /* ZERO */
    case 0x1: a.fn = GC_FUNCTION_LOCAL; a.local = GC_LOCAL_CONSTANT; break;          /* CCRGB */
    case 0x2: case 0x3:                                                              /* ITRGB(_DELTA0) */
        a.fn = GC_FUNCTION_LOCAL; a.local = GC_LOCAL_ITERATED; break;
    case 0x4: a.fn = GC_FUNCTION_SCALE_OTHER; a.factor = GC_FACTOR_ONE; a.other = GC_OTHER_TEXTURE; break;
    case 0x5: a.fn = GC_FUNCTION_SCALE_OTHER; a.factor = GC_FACTOR_LOCAL;
              a.local = GC_LOCAL_CONSTANT; a.other = GC_OTHER_TEXTURE; break;
    case 0x6: case 0x7:                                                              /* TEXTURE_TIMES_ITRGB(_DELTA0) */
        a.fn = GC_FUNCTION_SCALE_OTHER; a.factor = GC_FACTOR_LOCAL;
        a.local = GC_LOCAL_ITERATED; a.other = GC_OTHER_TEXTURE; break;
    case 0x8: a.fn = GC_FUNCTION_SCALE_OTHER_ADD_LOCAL_ALPHA; a.factor = GC_FACTOR_LOCAL;
              a.local = GC_LOCAL_ITERATED; a.other = GC_OTHER_TEXTURE; break;
    case 0x9: a.fn = GC_FUNCTION_SCALE_OTHER; a.factor = GC_FACTOR_LOCAL_ALPHA;
              a.other = GC_OTHER_TEXTURE; break;
    case 0xa: a.fn = GC_FUNCTION_SCALE_OTHER_ADD_LOCAL; a.factor = GC_FACTOR_LOCAL_ALPHA;
              a.local = GC_LOCAL_ITERATED; a.other = GC_OTHER_TEXTURE; break;
    case 0xb: a.fn = GC_FUNCTION_SCALE_OTHER_ADD_LOCAL; a.factor = GC_FACTOR_ONE;
              a.local = GC_LOCAL_ITERATED; a.other = GC_OTHER_TEXTURE; break;
    case 0xc: a.fn = GC_FUNCTION_SCALE_OTHER_MINUS_LOCAL; a.factor = GC_FACTOR_ONE;
              a.local = GC_LOCAL_ITERATED; a.other = GC_OTHER_TEXTURE; break;
    case 0xd: a.fn = GC_FUNCTION_BLEND; a.factor = GC_FACTOR_TEXTURE_ALPHA;
              a.local = GC_LOCAL_CONSTANT; a.other = GC_OTHER_ITERATED; break;
    case 0xe: a.fn = GC_FUNCTION_SCALE_OTHER_ADD_LOCAL; a.factor = GC_FACTOR_LOCAL_ALPHA;
              a.local = GC_LOCAL_ITERATED; a.other = GC_OTHER_TEXTURE; break;
    case 0xf: a.fn = GC_FUNCTION_SCALE_OTHER_ADD_LOCAL_ALPHA; a.factor = GC_FACTOR_LOCAL;
              a.local = GC_LOCAL_ITERATED; a.other = GC_OTHER_TEXTURE; break;
    case 0x10: a.invert = 1; break;                                                  /* ONE */
    default: a.valid = 0; break;
    }
    return a;
}

/* guAlphaSource -> grAlphaCombine(fn, factor, local, other, invert) */
static g2_cc_args g2_alpha_source(g2_i32 mode)
{
    g2_cc_args a = { 1, GC_FUNCTION_LOCAL, GC_FACTOR_NONE, GC_LOCAL_CONSTANT, GC_OTHER_NONE, 0 };
    switch (mode) {
    case 0x0: break;                                                     /* CC_ALPHA */
    case 0x1: a.local = GC_LOCAL_ITERATED; break;                        /* ITERATED_ALPHA */
    case 0x2: a.fn = GC_FUNCTION_SCALE_OTHER; a.factor = GC_FACTOR_ONE;   /* TEXTURE_ALPHA */
              a.local = GC_LOCAL_NONE; a.other = GC_OTHER_TEXTURE; break;
    case 0x3: a.fn = GC_FUNCTION_SCALE_OTHER; a.factor = GC_FACTOR_LOCAL; /* TEXTURE_ALPHA_TIMES_ITERATED_ALPHA */
              a.local = GC_LOCAL_ITERATED; a.other = GC_OTHER_TEXTURE; break;
    default: a.valid = 0; break;
    }
    return a;
}

/* guTexCombineFunction / grTexCombineFunction -> grTexCombine(tmu, ...) */
static g2_tc_args g2_tex_combine_fn(g2_i32 tc)
{
    g2_tc_args t = { 1, GC_FUNCTION_ZERO, GC_FACTOR_NONE, GC_FUNCTION_ZERO, GC_FACTOR_NONE, 0, 0 };
    g2_i32 fn = GC_FUNCTION_ZERO, fa = GC_FACTOR_NONE;
    switch (tc) {
    case 0x0: break;                                                             /* ZERO */
    case 0x1: fn = GC_FUNCTION_LOCAL; break;                                     /* DECAL */
    case 0x2: fn = GC_FUNCTION_SCALE_OTHER; fa = GC_FACTOR_ONE; break;           /* OTHER */
    case 0x3: fn = GC_FUNCTION_SCALE_OTHER_ADD_LOCAL; fa = GC_FACTOR_ONE; break; /* ADD */
    case 0x4: fn = GC_FUNCTION_SCALE_OTHER; fa = GC_FACTOR_LOCAL; break;         /* MULTIPLY */
    case 0x5: fn = GC_FUNCTION_SCALE_OTHER_MINUS_LOCAL; fa = GC_FACTOR_ONE; break; /* SUBTRACT */
    case 0x6: fn = GC_FUNCTION_BLEND; fa = GC_FACTOR_ONE_MINUS_DETAIL; break;    /* DETAIL */
    case 0x7: fn = GC_FUNCTION_BLEND; fa = GC_FACTOR_TEXTURE_ALPHA; break;       /* DETAIL_OTHER */
    case 0x8: fn = GC_FUNCTION_BLEND; fa = GC_FACTOR_ONE_MINUS_LOD_FRACTION; break; /* TRILINEAR_ODD */
    case 0x9: fn = GC_FUNCTION_BLEND; fa = GC_FACTOR_LOD_FRACTION; break;        /* TRILINEAR_EVEN */
    case 0xa: t.rgb_inv = t.a_inv = 1; break;                                    /* ONE */
    default: t.valid = 0; break;
    }
    t.rgb_fn = t.a_fn = fn;
    t.rgb_factor = t.a_factor = fa;
    return t;
}

/* ---- 8. hardware configuration -------------------------------------------
** grSstQueryHardware fills Glide 2's GrHwConfiguration from Glide 3's grGet
** answers. The struct is all 32-bit ints, so it is described here as an int
** layout (the DLL asserts the size against glide.h's GrHwConfiguration).
** Board type: GR_SSTTYPE_VOODOO, exactly what 3dfx's GPL glide2x/h3 reports
** for a Banshee or Voodoo 3 (gpci.c); RAM in whole MB as Glide 2 reports it. */
typedef struct { g2_i32 tmuRev, tmuRam; } g2_tmucfg;
typedef struct {
    g2_i32 fbRam, fbiRev, nTexelfx, sliDetect;
    g2_tmucfg tmuConfig[G2_NUM_TMU];
} g2_voodoocfg;                                       /* GrVoodooConfig_t: 32 bytes */
typedef struct { g2_i32 type; g2_voodoocfg board; } g2_sstcfg;
typedef struct { g2_i32 num_sst; g2_sstcfg SSTs[G2_MAX_NUM_SST]; } g2_hwconfig;  /* 148 bytes */

typedef struct {
    g2_u32 num_boards, num_tmu, fb_bytes, tmu_bytes, rev_fb, rev_tmu, sli;
} g2_hwfacts;

static void g2_hwconfig_fill(g2_hwconfig *hc, const g2_hwfacts *f)
{
    unsigned i, t, n = f->num_boards;
    char *p = (char *)hc;
    for (i = 0; i < sizeof *hc; i++) p[i] = 0;
    if (n > G2_MAX_NUM_SST) n = G2_MAX_NUM_SST;
    hc->num_sst = (g2_i32)n;
    for (i = 0; i < n; i++) {
        g2_voodoocfg *b = &hc->SSTs[i].board;
        unsigned ntmu = f->num_tmu > G2_NUM_TMU ? G2_NUM_TMU : f->num_tmu;
        hc->SSTs[i].type = G2_SSTTYPE_VOODOO;
        b->fbRam     = (g2_i32)(f->fb_bytes >> 20);
        b->fbiRev    = (g2_i32)f->rev_fb;
        b->nTexelfx  = (g2_i32)ntmu;
        b->sliDetect = f->sli ? 1 : 0;
        for (t = 0; t < ntmu; t++) {
            b->tmuConfig[t].tmuRev = (g2_i32)f->rev_tmu;
            b->tmuConfig[t].tmuRam = (g2_i32)(f->tmu_bytes >> 20);
        }
    }
}

/* ---- 9. the GrState side table -------------------------------------------
** A Glide 2 application saves state into its own GrState, which is 312 bytes.
** Glide 3's state (grGet(GR_GLIDE_STATE_SIZE)) is a different, larger object,
** and it must travel with OUR shadow (hints, layout, colour format). So the
** app's buffer only carries a tag - magic, slot, generation, serial - and the
** state lives in a slot owned by the DLL. A save reuses the slot of the buffer
** it is written into (keyed by the buffer's ADDRESS - Quake's MiniGL saves
** into the same few statics every frame), so the table does not grow per
** frame. A restore needs the tag only, so a GrState the game copied by value
** restores too - as long as its slot still holds the save it was copied from
** (the serial). A tag that fails - never saved, saved before a
** grGlideShutdown, or a copy whose slot has since been saved over - is
** refused and counted, never guessed: the old state cannot be recreated. */
#define G2S_MAGIC 0x33533247u                 /* "G2S3" */
#define G2S_MAX_SLOTS 64
typedef struct { g2_u32 magic, slot, gen, serial; } g2s_tag;   /* 16 of the 312 bytes */
typedef struct {
    unsigned long long owner[G2S_MAX_SLOTS];   /* app buffer address, 0 = free */
    g2_u32 serial[G2S_MAX_SLOTS];              /* bumped by every save into the slot */
    g2_u32 n, gen;
} g2s_table;

static void g2s_reset(g2s_table *t)
{
    unsigned i;
    for (i = 0; i < G2S_MAX_SLOTS; i++) { t->owner[i] = 0; t->serial[i] = 0; }
    t->n = 0; t->gen++;                        /* every tag issued before is now stale */
}
/* slot for a save into buffer `key`: its old slot, else a new one; -1 = full.
** The caller stores the state in the slot and then calls g2s_saved(). */
static int g2s_slot_for_save(g2s_table *t, unsigned long long key)
{
    unsigned i;
    for (i = 0; i < t->n; i++) if (t->owner[i] == key) return (int)i;
    if (t->n >= G2S_MAX_SLOTS) return -1;
    t->owner[t->n] = key;
    t->serial[t->n] = 0;
    return (int)t->n++;
}
static g2s_tag g2s_saved(g2s_table *t, int slot)
{
    g2s_tag g;
    g.magic = G2S_MAGIC; g.slot = (g2_u32)slot; g.gen = t->gen;
    g.serial = ++t->serial[slot];
    if (g.serial == 0) g.serial = t->serial[slot] = 1;   /* 0 never names a save */
    return g;
}
/* slot a restore may use, or -1 */
static int g2s_slot_for_restore(const g2s_table *t, const g2s_tag *g)
{
    if (g->magic != G2S_MAGIC || g->gen != t->gen || g->slot >= t->n) return -1;
    if (g->serial == 0 || g->serial != t->serial[g->slot]) return -1;
    return (int)g->slot;
}

/* ---- 10. screen resolutions ------------------------------------------------
** GR_RESOLUTION_* (incsrc/sst1vid.h, the same numbers in Glide 3) -> pixels,
** for grSstScreenWidth/Height when Glide 3's viewport cannot be asked. */
static int g2_res_size(g2_i32 res, g2_i32 *w, g2_i32 *h)
{
    static const unsigned short tab[][2] = {
        {320,200},{320,240},{400,256},{512,384},{640,200},{640,350},{640,400},{640,480},
        {800,600},{960,720},{856,480},{512,256},{1024,768},{1280,1024},{1600,1200},{400,300},
        {1152,864},{1280,960},{1600,1024},{1792,1344},{1856,1392},{1920,1440},{2048,1536},{2048,2048}
    };
    if (res < 0 || res >= (g2_i32)(sizeof tab / sizeof tab[0])) return 0;
    *w = tab[res][0]; *h = tab[res][1];
    return 1;
}

/* ---- 11. polygons --------------------------------------------------------
** grDrawPolygon(n, ilist, vlist) becomes ONE Glide 3 grDrawVertexArray
** (GR_POLYGON) over a pointer array built from the index list; Glide 3 draws
** a polygon as a fan from vertex 0, as Glide 2 does. An index outside the
** caller's vertex count is not something Glide 2 checked either, but a
** negative count or one past our pointer buffer is refused. */
#define G2_POLY_MAX 256
static int g2_poly_count_ok(int n) { return n >= 3 && n <= G2_POLY_MAX; }

/* ---- 12. version string ---------------------------------------------------
** grGlideGetVersion hands the app 80 bytes. Glide 2 titles print it and some
** parse its leading "major.minor", so it starts with 3dfx's last Glide 2
** number and names us after it. */
#define G2ON3_VERSION "0.1"
#define G2_VERSION_PREFIX "2.60.00.0415 g2on3 " G2ON3_VERSION

#endif /* G2ON3_H */
