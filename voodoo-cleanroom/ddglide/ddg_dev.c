/*
 * ddg_dev.c - IDirect3DDevice3 and IDirect3DViewport3 on Glide 3.
 *
 * Vertices: Direct3D's pre-transformed vertex (x, y, z, rhw, diffuse,
 * specular, uv sets) becomes Glide's window-coordinate vertex:
 *   x, y   + 0.5: Direct3D puts a pixel centre on the integer, the Voodoo at
 *          +0.5 (the same bias our D3D HAL needs, vcrdd_3d.c VcrDd3dDrawInit);
 *   ooz    z * 65535 (16-bit depth);
 *   q      rhw - or, with vertex fog, a SYNTHETIC 1/w that lands the fog
 *          unit's table lookup on the vertex's fog amount (vcr_fog.h, the
 *          HAL's own method), while each TMU keeps the real rhw in q0/q1;
 *   argb   the diffuse colour, packed;
 *   s, t   u, v * the texture's 0..256 scale * rhw.
 * Texture stages: one texture runs on TMU0; two run as Glide's chain, stage
 * 0's texture on TMU1 and stage 1's on TMU0, which combines it with TMU1's
 * output - System Shock 2's base * lightmap. The diffuse colour joins in the
 * FBI's colour combine.
 */
#include "ddg.h"
#include "vcr_fog.h"
#include <string.h>

static const IDirect3DDevice3Vtbl dev3_vtbl;
static const IDirect3DViewport3Vtbl vp3_vtbl;
static ddg_dev *g_dev;          /* the live device (one per process) */

#define DEV_OF(p) DDG_OBJ(p, ddg_dev, dev3)
#define VP_OF(p) DDG_OBJ(p, ddg_vp, vp3)

void ddg_dev_state_lost(void)
{
    if (g_dev)
        g_dev->dirty = 1;
}

/* the Glide vertex */
typedef struct gv {
    float x, y, ooz, q;
    DWORD argb;
    float q0, q1;
    float s0, t0, s1, t1;
} gv;

/* ---- capabilities ---------------------------------------------------------------------------- */

static void prim_caps(D3DPRIMCAPS *c)
{
    memset(c, 0, sizeof *c);
    c->dwSize = sizeof *c;
    c->dwMiscCaps = D3DPMISCCAPS_CULLNONE | D3DPMISCCAPS_CULLCW | D3DPMISCCAPS_CULLCCW |
                    D3DPMISCCAPS_MASKZ;
    c->dwRasterCaps = D3DPRASTERCAPS_DITHER | D3DPRASTERCAPS_ZTEST | D3DPRASTERCAPS_SUBPIXEL |
                      D3DPRASTERCAPS_FOGVERTEX | D3DPRASTERCAPS_FOGTABLE |
                      D3DPRASTERCAPS_MIPMAPLODBIAS | D3DPRASTERCAPS_ZBIAS | D3DPRASTERCAPS_WFOG;
    c->dwZCmpCaps = c->dwAlphaCmpCaps = D3DPCMPCAPS_NEVER | D3DPCMPCAPS_LESS | D3DPCMPCAPS_EQUAL |
        D3DPCMPCAPS_LESSEQUAL | D3DPCMPCAPS_GREATER | D3DPCMPCAPS_NOTEQUAL |
        D3DPCMPCAPS_GREATEREQUAL | D3DPCMPCAPS_ALWAYS;
    c->dwSrcBlendCaps = D3DPBLENDCAPS_ZERO | D3DPBLENDCAPS_ONE | D3DPBLENDCAPS_SRCALPHA |
        D3DPBLENDCAPS_INVSRCALPHA | D3DPBLENDCAPS_DESTALPHA | D3DPBLENDCAPS_INVDESTALPHA |
        D3DPBLENDCAPS_DESTCOLOR | D3DPBLENDCAPS_INVDESTCOLOR | D3DPBLENDCAPS_SRCALPHASAT |
        D3DPBLENDCAPS_BOTHSRCALPHA | D3DPBLENDCAPS_BOTHINVSRCALPHA;
    c->dwDestBlendCaps = D3DPBLENDCAPS_ZERO | D3DPBLENDCAPS_ONE | D3DPBLENDCAPS_SRCCOLOR |
        D3DPBLENDCAPS_INVSRCCOLOR | D3DPBLENDCAPS_SRCALPHA | D3DPBLENDCAPS_INVSRCALPHA |
        D3DPBLENDCAPS_DESTALPHA | D3DPBLENDCAPS_INVDESTALPHA;
    c->dwShadeCaps = D3DPSHADECAPS_COLORGOURAUDRGB | D3DPSHADECAPS_SPECULARGOURAUDRGB |
                     D3DPSHADECAPS_ALPHAGOURAUDBLEND | D3DPSHADECAPS_FOGGOURAUD;
    c->dwTextureCaps = D3DPTEXTURECAPS_PERSPECTIVE | D3DPTEXTURECAPS_POW2 | D3DPTEXTURECAPS_ALPHA |
                       D3DPTEXTURECAPS_TRANSPARENCY;
    c->dwTextureFilterCaps = D3DPTFILTERCAPS_NEAREST | D3DPTFILTERCAPS_LINEAR |
        D3DPTFILTERCAPS_MIPNEAREST | D3DPTFILTERCAPS_MIPLINEAR | D3DPTFILTERCAPS_LINEARMIPNEAREST |
        D3DPTFILTERCAPS_MINFPOINT | D3DPTFILTERCAPS_MINFLINEAR | D3DPTFILTERCAPS_MIPFPOINT |
        D3DPTFILTERCAPS_MAGFPOINT | D3DPTFILTERCAPS_MAGFLINEAR;
    c->dwTextureBlendCaps = D3DPTBLENDCAPS_DECAL | D3DPTBLENDCAPS_MODULATE | D3DPTBLENDCAPS_DECALALPHA |
                            D3DPTBLENDCAPS_MODULATEALPHA | D3DPTBLENDCAPS_ADD | D3DPTBLENDCAPS_COPY;
    c->dwTextureAddressCaps = D3DPTADDRESSCAPS_WRAP | D3DPTADDRESSCAPS_MIRROR |
                              D3DPTADDRESSCAPS_CLAMP | D3DPTADDRESSCAPS_INDEPENDENTUV;
}

void ddg_fill_devdesc(D3DDEVICEDESC *d, int hal)
{
    DWORD size = d->dwSize ? d->dwSize : sizeof *d;
    if (size > sizeof *d)
        size = sizeof *d;
    memset(d, 0, size);
    d->dwSize = size;
    if (!hal)
        return;                 /* no software device behind this one */
    d->dwFlags = D3DDD_COLORMODEL | D3DDD_DEVCAPS | D3DDD_TRANSFORMCAPS | D3DDD_LIGHTINGCAPS |
                 D3DDD_BCLIPPING | D3DDD_LINECAPS | D3DDD_TRICAPS | D3DDD_DEVICERENDERBITDEPTH |
                 D3DDD_DEVICEZBUFFERBITDEPTH | D3DDD_MAXBUFFERSIZE | D3DDD_MAXVERTEXCOUNT;
    d->dcmColorModel = D3DCOLOR_RGB;
    d->dwDevCaps = D3DDEVCAPS_FLOATTLVERTEX | D3DDEVCAPS_EXECUTESYSTEMMEMORY |
                   D3DDEVCAPS_TLVERTEXSYSTEMMEMORY | D3DDEVCAPS_TEXTUREVIDEOMEMORY |
                   D3DDEVCAPS_DRAWPRIMTLVERTEX | D3DDEVCAPS_CANRENDERAFTERFLIP |
                   D3DDEVCAPS_DRAWPRIMITIVES2 | D3DDEVCAPS_HWRASTERIZATION;
    d->dtcTransformCaps.dwSize = sizeof d->dtcTransformCaps;
    d->dlcLightingCaps.dwSize = sizeof d->dlcLightingCaps;
    d->bClipping = TRUE;
    prim_caps(&d->dpcLineCaps);
    prim_caps(&d->dpcTriCaps);
    d->dwDeviceRenderBitDepth = DDBD_16;
    d->dwDeviceZBufferBitDepth = DDBD_16;
    d->dwMaxVertexCount = 65535;
    if (size >= offsetof(D3DDEVICEDESC, dwMaxTextureAspectRatio) + sizeof(DWORD)) {
        d->dwMinTextureWidth = d->dwMinTextureHeight = 1;
        d->dwMaxTextureWidth = d->dwMaxTextureHeight = 256;
        d->dwMaxTextureRepeat = 256;
        d->dwMaxTextureAspectRatio = 8;
    }
    if (size >= offsetof(D3DDEVICEDESC, wMaxSimultaneousTextures) + sizeof(WORD)) {
        d->dwFVFCaps = 2;
        d->dwTextureOpCaps = D3DTEXOPCAPS_DISABLE | D3DTEXOPCAPS_SELECTARG1 | D3DTEXOPCAPS_SELECTARG2 |
            D3DTEXOPCAPS_MODULATE | D3DTEXOPCAPS_MODULATE2X | D3DTEXOPCAPS_ADD |
            D3DTEXOPCAPS_BLENDTEXTUREALPHA | D3DTEXOPCAPS_BLENDDIFFUSEALPHA;
        d->wMaxTextureBlendStages = 2;
        d->wMaxSimultaneousTextures = 2;
    }
}

HRESULT ddg_enum_devices(LPD3DENUMDEVICESCALLBACK cb, void *ctx)
{
    D3DDEVICEDESC hal, hel;
    GUID g = IID_IDirect3DHALDevice;
    char name[] = "Direct3D HAL", desc[] = "ddglide: 3dfx Voodoo5 6000 over Glide 3";
    if (!cb)
        return DDERR_INVALIDPARAMS;
    hal.dwSize = hel.dwSize = sizeof hal;
    ddg_fill_devdesc(&hal, 1);
    ddg_fill_devdesc(&hel, 0);
    cb(&g, desc, name, &hal, &hel, ctx);
    return D3D_OK;
}

HRESULT ddg_enum_zformats(LPD3DENUMPIXELFORMATSCALLBACK cb, void *ctx)
{
    DDPIXELFORMAT pf;
    if (!cb)
        return DDERR_INVALIDPARAMS;
    memset(&pf, 0, sizeof pf);
    pf.dwSize = sizeof pf;
    pf.dwFlags = DDPF_ZBUFFER;
    pf.dwZBufferBitDepth = 16;
    pf.dwZBitMask = 0xffff;
    cb(&pf, ctx);
    return D3D_OK;
}

static void texfmt(DDPIXELFORMAT *pf, DWORD flags, DWORD r, DWORD g, DWORD b, DWORD a)
{
    memset(pf, 0, sizeof *pf);
    pf->dwSize = sizeof *pf;
    pf->dwFlags = DDPF_RGB | flags;
    pf->dwRGBBitCount = 16;
    pf->dwRBitMask = r;
    pf->dwGBitMask = g;
    pf->dwBBitMask = b;
    pf->dwRGBAlphaBitMask = a;
}

/* ---- state -> Glide ---------------------------------------------------------------------------- */

/* An 8888 session's buffer keeps the fragments' alpha; Direct3D's target here
 * is 565 (no alpha), where destination alpha reads as 1. So at 32 bpp the
 * destination-alpha factors are folded to that constant. */
static DWORD fold_dest_alpha(DWORD b)
{
    if (!GL.c32)
        return b;
    if (b == D3DBLEND_DESTALPHA)
        return D3DBLEND_ONE;
    if (b == D3DBLEND_INVDESTALPHA || b == D3DBLEND_SRCALPHASAT)
        return D3DBLEND_ZERO;
    return b;
}

static GrAlphaBlendFnc_t blend_src(DWORD b)
{
    b = fold_dest_alpha(b);
    switch (b) {
    case D3DBLEND_ZERO:            return GR_BLEND_ZERO;
    case D3DBLEND_SRCALPHA:        return GR_BLEND_SRC_ALPHA;
    case D3DBLEND_INVSRCALPHA:     return GR_BLEND_ONE_MINUS_SRC_ALPHA;
    case D3DBLEND_DESTALPHA:       return GR_BLEND_DST_ALPHA;
    case D3DBLEND_INVDESTALPHA:    return GR_BLEND_ONE_MINUS_DST_ALPHA;
    case D3DBLEND_DESTCOLOR:       return GR_BLEND_DST_COLOR;
    case D3DBLEND_INVDESTCOLOR:    return GR_BLEND_ONE_MINUS_DST_COLOR;
    case D3DBLEND_SRCALPHASAT:     return GR_BLEND_ALPHA_SATURATE;
    case D3DBLEND_BOTHSRCALPHA:    return GR_BLEND_SRC_ALPHA;
    case D3DBLEND_BOTHINVSRCALPHA: return GR_BLEND_ONE_MINUS_SRC_ALPHA;
    default:                       return GR_BLEND_ONE;
    }
}

static GrAlphaBlendFnc_t blend_dst(DWORD b, DWORD src)
{
    b = fold_dest_alpha(b);
    if (src == D3DBLEND_BOTHSRCALPHA)
        return GR_BLEND_ONE_MINUS_SRC_ALPHA;
    if (src == D3DBLEND_BOTHINVSRCALPHA)
        return GR_BLEND_SRC_ALPHA;
    switch (b) {
    case D3DBLEND_ZERO:            return GR_BLEND_ZERO;
    case D3DBLEND_SRCCOLOR:        return GR_BLEND_SRC_COLOR;
    case D3DBLEND_INVSRCCOLOR:     return GR_BLEND_ONE_MINUS_SRC_COLOR;
    case D3DBLEND_SRCALPHA:        return GR_BLEND_SRC_ALPHA;
    case D3DBLEND_INVSRCALPHA:     return GR_BLEND_ONE_MINUS_SRC_ALPHA;
    case D3DBLEND_DESTALPHA:       return GR_BLEND_DST_ALPHA;
    case D3DBLEND_INVDESTALPHA:    return GR_BLEND_ONE_MINUS_DST_ALPHA;
    default:                       return GR_BLEND_ONE;
    }
}

static GrCmpFnc_t cmpf(DWORD f)
{
    return f >= D3DCMP_NEVER && f <= D3DCMP_ALWAYS ? (GrCmpFnc_t)(f - 1) : GR_CMP_ALWAYS;
}

#define ARG(a) ((a) & D3DTA_SELECTMASK)

static int stage_uses_tex(const DWORD *t)
{
    DWORD op = t[D3DTSS_COLOROP], aop = t[D3DTSS_ALPHAOP];
    int c = op != D3DTOP_DISABLE &&
            (ARG(t[D3DTSS_COLORARG1]) == D3DTA_TEXTURE ||
             (op != D3DTOP_SELECTARG1 && ARG(t[D3DTSS_COLORARG2]) == D3DTA_TEXTURE));
    int a = aop != D3DTOP_DISABLE &&
            (ARG(t[D3DTSS_ALPHAARG1]) == D3DTA_TEXTURE ||
             (aop != D3DTOP_SELECTARG1 && ARG(t[D3DTSS_ALPHAARG2]) == D3DTA_TEXTURE));
    return c || a;
}

static void tmu_filter(GrChipID_t tmu, const DWORD *t, ddg_surf *s)
{
    DWORD mag = t[D3DTSS_MAGFILTER], min = t[D3DTSS_MINFILTER], mip = t[D3DTSS_MIPFILTER];
    DWORD au = t[D3DTSS_ADDRESSU], av = t[D3DTSS_ADDRESSV];
    float bias;
    G.grTexFilterMode(tmu, min == D3DTFN_POINT ? GR_TEXTUREFILTER_POINT_SAMPLED : GR_TEXTUREFILTER_BILINEAR,
                      mag == D3DTFG_POINT ? GR_TEXTUREFILTER_POINT_SAMPLED : GR_TEXTUREFILTER_BILINEAR);
    G.grTexMipMapMode(tmu, (mip == D3DTFP_NONE || !s || !s->mip) ? GR_MIPMAP_DISABLE : GR_MIPMAP_NEAREST,
                      FXFALSE);
    G.grTexClampMode(tmu, au == D3DTADDRESS_CLAMP ? GR_TEXTURECLAMP_CLAMP :
                          au == D3DTADDRESS_MIRROR ? GR_TEXTURECLAMP_MIRROR_EXT : GR_TEXTURECLAMP_WRAP,
                     av == D3DTADDRESS_CLAMP ? GR_TEXTURECLAMP_CLAMP :
                     av == D3DTADDRESS_MIRROR ? GR_TEXTURECLAMP_MIRROR_EXT : GR_TEXTURECLAMP_WRAP);
    memcpy(&bias, &t[D3DTSS_MIPMAPLODBIAS], sizeof bias);
    G.grTexLodBiasValue(tmu, bias);
}

/* TMU0's combine when it holds stage 1 and TMU1 (stage 0's result) is its "other" */
static void tmu0_stage1(const DWORD *t)
{
    DWORD op = t[D3DTSS_COLOROP], aop = t[D3DTSS_ALPHAOP];
    GrCombineFunction_t cf = GR_COMBINE_FUNCTION_SCALE_OTHER, af = GR_COMBINE_FUNCTION_SCALE_OTHER;
    GrCombineFactor_t cfa = GR_COMBINE_FACTOR_LOCAL, afa = GR_COMBINE_FACTOR_LOCAL_ALPHA;
    switch (op) {
    case D3DTOP_SELECTARG1:
        if (ARG(t[D3DTSS_COLORARG1]) == D3DTA_TEXTURE) { cf = GR_COMBINE_FUNCTION_LOCAL; cfa = GR_COMBINE_FACTOR_NONE; }
        else { cfa = GR_COMBINE_FACTOR_ONE; }
        break;
    case D3DTOP_SELECTARG2:
        if (ARG(t[D3DTSS_COLORARG2]) == D3DTA_TEXTURE) { cf = GR_COMBINE_FUNCTION_LOCAL; cfa = GR_COMBINE_FACTOR_NONE; }
        else { cfa = GR_COMBINE_FACTOR_ONE; }
        break;
    case D3DTOP_ADD:
        cf = GR_COMBINE_FUNCTION_SCALE_OTHER_ADD_LOCAL;
        cfa = GR_COMBINE_FACTOR_ONE;
        break;
    case D3DTOP_BLENDTEXTUREALPHA:      /* a_tex * texture + (1 - a_tex) * current */
        cf = GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL;
        cfa = GR_COMBINE_FACTOR_ONE_MINUS_LOCAL_ALPHA;
        break;
    default:                            /* MODULATE (2X/4X approximated): texture * current */
        break;
    }
    switch (aop) {
    case D3DTOP_DISABLE:
    case D3DTOP_SELECTARG2:
        afa = GR_COMBINE_FACTOR_ONE;    /* pass stage 0's alpha */
        if (aop == D3DTOP_SELECTARG2 && ARG(t[D3DTSS_ALPHAARG2]) == D3DTA_TEXTURE) {
            af = GR_COMBINE_FUNCTION_LOCAL;
            afa = GR_COMBINE_FACTOR_NONE;
        }
        break;
    case D3DTOP_SELECTARG1:
        if (ARG(t[D3DTSS_ALPHAARG1]) == D3DTA_TEXTURE) { af = GR_COMBINE_FUNCTION_LOCAL; afa = GR_COMBINE_FACTOR_NONE; }
        else afa = GR_COMBINE_FACTOR_ONE;
        break;
    case D3DTOP_ADD:
        af = GR_COMBINE_FUNCTION_SCALE_OTHER_ADD_LOCAL;
        afa = GR_COMBINE_FACTOR_ONE;
        break;
    default:
        break;
    }
    G.grTexCombine(GR_TMU0, cf, cfa, af, afa, FXFALSE, FXFALSE);
}

/* the FBI's colour/alpha combine from stage 0: "other" = the TMU output
 * (texture), "local" = the iterated (diffuse) colour, or the constant for TFACTOR */
static void fbi_stage0(ddg_dev *d, int textured)
{
    const DWORD *t = d->tss[0];
    DWORD op = t[D3DTSS_COLOROP], aop = t[D3DTSS_ALPHAOP];
    DWORD a1 = ARG(t[D3DTSS_COLORARG1]), a2 = ARG(t[D3DTSS_COLORARG2]);
    DWORD b1 = ARG(t[D3DTSS_ALPHAARG1]), b2 = ARG(t[D3DTSS_ALPHAARG2]);
    int tfactor = a1 == D3DTA_TFACTOR || a2 == D3DTA_TFACTOR;
    GrCombineLocal_t local = tfactor ? GR_COMBINE_LOCAL_CONSTANT : GR_COMBINE_LOCAL_ITERATED;
    if (tfactor)
        G.grConstantColorValue(d->rs[D3DRENDERSTATE_TEXTUREFACTOR]);
    if (op == D3DTOP_SELECTARG2) { a1 = a2; op = D3DTOP_SELECTARG1; }
    if (op == D3DTOP_DISABLE || (!textured && (a1 == D3DTA_TEXTURE || a2 == D3DTA_TEXTURE)) ||
        (op == D3DTOP_SELECTARG1 && a1 != D3DTA_TEXTURE)) {
        G.grColorCombine(GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                         op == D3DTOP_SELECTARG1 && a1 == D3DTA_TFACTOR ? GR_COMBINE_LOCAL_CONSTANT
                                                                       : GR_COMBINE_LOCAL_ITERATED,
                         GR_COMBINE_OTHER_NONE, FXFALSE);
    } else if (op == D3DTOP_SELECTARG1) {
        G.grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_ONE, local,
                         GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    } else if (op == D3DTOP_ADD) {
        G.grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER_ADD_LOCAL, GR_COMBINE_FACTOR_ONE, local,
                         GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    } else if (op == D3DTOP_BLENDDIFFUSEALPHA) {
        G.grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL,
                         GR_COMBINE_FACTOR_LOCAL_ALPHA, local, GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    } else if (op == D3DTOP_BLENDTEXTUREALPHA) {
        G.grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL,
                         GR_COMBINE_FACTOR_TEXTURE_ALPHA, local, GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    } else {                    /* MODULATE and the rest: texture * diffuse */
        G.grColorCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_LOCAL, local,
                         GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    }
    if (aop == D3DTOP_SELECTARG2) { b1 = b2; aop = D3DTOP_SELECTARG1; }
    if (aop == D3DTOP_DISABLE || (!textured && (b1 == D3DTA_TEXTURE || b2 == D3DTA_TEXTURE)) ||
        (aop == D3DTOP_SELECTARG1 && b1 != D3DTA_TEXTURE)) {
        G.grAlphaCombine(GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                         aop == D3DTOP_SELECTARG1 && b1 == D3DTA_TFACTOR ? GR_COMBINE_LOCAL_CONSTANT
                                                                         : GR_COMBINE_LOCAL_ITERATED,
                         GR_COMBINE_OTHER_NONE, FXFALSE);
    } else if (aop == D3DTOP_SELECTARG1) {
        G.grAlphaCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_ONE, GR_COMBINE_LOCAL_ITERATED,
                         GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    } else if (aop == D3DTOP_ADD) {
        G.grAlphaCombine(GR_COMBINE_FUNCTION_SCALE_OTHER_ADD_LOCAL, GR_COMBINE_FACTOR_ONE,
                         GR_COMBINE_LOCAL_ITERATED, GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    } else {
        G.grAlphaCombine(GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_LOCAL,
                         GR_COMBINE_LOCAL_ITERATED, GR_COMBINE_OTHER_TEXTURE, FXFALSE);
    }
}

static void layout(ddg_dev *d)
{
    DWORD want = 1u | (d->ntex >= 1 ? 2u : 0) | (d->ntex >= 2 ? 4u : 0) | (d->fog_vertex ? 8u : 0);
    if (want == d->layout)
        return;
    d->layout = want;
    G.grVertexLayout(GR_PARAM_XY, offsetof(gv, x), GR_PARAM_ENABLE);
    G.grVertexLayout(GR_PARAM_Z, offsetof(gv, ooz), GR_PARAM_ENABLE);
    G.grVertexLayout(GR_PARAM_Q, offsetof(gv, q), GR_PARAM_ENABLE);
    G.grVertexLayout(GR_PARAM_PARGB, offsetof(gv, argb), GR_PARAM_ENABLE);
    G.grVertexLayout(GR_PARAM_ST0, offsetof(gv, s0), d->ntex >= 1 ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    G.grVertexLayout(GR_PARAM_ST1, offsetof(gv, s1), d->ntex >= 2 ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    G.grVertexLayout(GR_PARAM_Q0, offsetof(gv, q0),
                     d->fog_vertex && d->ntex >= 1 ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
    G.grVertexLayout(GR_PARAM_Q1, offsetof(gv, q1),
                     d->fog_vertex && d->ntex >= 2 ? GR_PARAM_ENABLE : GR_PARAM_DISABLE);
}

static void apply_state(ddg_dev *d)
{
    const DWORD *rs = d->rs;
    int s0 = d->tss[0][D3DTSS_COLOROP] != D3DTOP_DISABLE && d->tex[0] && stage_uses_tex(d->tss[0]);
    int s1 = s0 && d->tss[1][D3DTSS_COLOROP] != D3DTOP_DISABLE && d->tex[1] && stage_uses_tex(d->tss[1]);
    int z = rs[D3DRENDERSTATE_ZENABLE] && d->target && (d->target->zbuf ||
            (d->target->front && d->target->front->zbuf));
    static DWORD last_combo;
    DWORD combo;

    /* depth */
    if (z) {
        G.grDepthBufferMode(rs[D3DRENDERSTATE_ZENABLE] == D3DZB_USEW ? GR_DEPTHBUFFER_WBUFFER
                                                                     : GR_DEPTHBUFFER_ZBUFFER);
        G.grDepthBufferFunction(cmpf(rs[D3DRENDERSTATE_ZFUNC]));
        G.grDepthMask(rs[D3DRENDERSTATE_ZWRITEENABLE] ? FXTRUE : FXFALSE);
        /* the bias is in depth units: a 24-bit Z (32 bpp) needs 256x the 16-bit
         * value for the same offset; h5 casts it to FxI16, so -32768 is the floor */
        {
            FxI32 lvl = -(FxI32)(rs[D3DRENDERSTATE_ZBIAS] & 0x1f) * (GL.c32 ? 8 * 256 : 8);
            G.grDepthBiasLevel(lvl < -32768 ? -32768 : lvl);
        }
    } else {
        G.grDepthBufferMode(GR_DEPTHBUFFER_DISABLE);
        G.grDepthMask(FXFALSE);
    }
    /* culling: Direct3D's CCW is the setup unit's negative-area cull (as our HAL) */
    G.grCullMode(rs[D3DRENDERSTATE_CULLMODE] == D3DCULL_CCW ? GR_CULL_NEGATIVE :
                 rs[D3DRENDERSTATE_CULLMODE] == D3DCULL_CW ? GR_CULL_POSITIVE : GR_CULL_DISABLE);
    /* blending, alpha test, dithering */
    if (rs[D3DRENDERSTATE_ALPHABLENDENABLE])
        G.grAlphaBlendFunction(blend_src(rs[D3DRENDERSTATE_SRCBLEND]),
                               blend_dst(rs[D3DRENDERSTATE_DESTBLEND], rs[D3DRENDERSTATE_SRCBLEND]),
                               GR_BLEND_ONE, GR_BLEND_ZERO);
    else
        G.grAlphaBlendFunction(GR_BLEND_ONE, GR_BLEND_ZERO, GR_BLEND_ONE, GR_BLEND_ZERO);
    if (rs[D3DRENDERSTATE_ALPHATESTENABLE]) {
        G.grAlphaTestFunction(cmpf(rs[D3DRENDERSTATE_ALPHAFUNC]));
        G.grAlphaTestReferenceValue((GrAlpha_t)(rs[D3DRENDERSTATE_ALPHAREF] & 0xff));
    } else {
        G.grAlphaTestFunction(GR_CMP_ALWAYS);
    }
    G.grDitherMode(rs[D3DRENDERSTATE_DITHERENABLE] ? GR_DITHER_4x4 : GR_DITHER_DISABLE);
    d->flat = rs[D3DRENDERSTATE_SHADEMODE] == D3DSHADE_FLAT;

    /* fog: table fog on W, or vertex fog through the synthetic fog W (vcr_fog.h) */
    d->fog_vertex = 0;
    if (rs[D3DRENDERSTATE_FOGENABLE]) {
        unsigned char tab[VCR_FOG_TABLE_ENTRIES];
        DWORD tm = rs[D3DRENDERSTATE_FOGTABLEMODE];
        if (tm != D3DFOG_NONE) {
            float st, en, de;
            memcpy(&st, &rs[D3DRENDERSTATE_FOGTABLESTART], 4);
            memcpy(&en, &rs[D3DRENDERSTATE_FOGTABLEEND], 4);
            memcpy(&de, &rs[D3DRENDERSTATE_FOGTABLEDENSITY], 4);
            vcr_fog_table(tm == D3DFOG_EXP ? VCR_FOG_EXP : tm == D3DFOG_EXP2 ? VCR_FOG_EXP2 : VCR_FOG_LINEAR,
                          st, en, de, tab);
        } else {
            vcr_fog_table(VCR_FOG_RAMP, 0, 0, 0, tab);
            d->fog_vertex = 1;
        }
        G.grFogTable(tab);
        G.grFogColorValue(rs[D3DRENDERSTATE_FOGCOLOR]);
        G.grFogMode(GR_FOG_WITH_TABLE_ON_Q);
    } else {
        G.grFogMode(GR_FOG_DISABLE);
    }

    /* textures */
    d->ntex = s1 ? 2 : s0 ? 1 : 0;
    d->tmu_stage[0] = d->tmu_stage[1] = -1;
    if (d->ntex == 2 && GL.ntmu >= 2) {
        d->tmu_stage[1] = 0;
        d->tmu_stage[0] = 1;
        if (!ddg_tex_bind(d->tex[0], GR_TMU1) || !ddg_tex_bind(d->tex[1], GR_TMU0)) {
            d->ntex = 0;
        } else {
            tmu_filter(GR_TMU1, d->tss[0], d->tex[0]);
            tmu_filter(GR_TMU0, d->tss[1], d->tex[1]);
            G.grTexCombine(GR_TMU1, GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                           GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
            tmu0_stage1(d->tss[1]);
        }
    } else if (d->ntex >= 1) {
        d->ntex = 1;
        d->tmu_stage[0] = 0;
        if (!ddg_tex_bind(d->tex[0], GR_TMU0)) {
            d->ntex = 0;
        } else {
            tmu_filter(GR_TMU0, d->tss[0], d->tex[0]);
            G.grTexCombine(GR_TMU0, GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE,
                           GR_COMBINE_FUNCTION_LOCAL, GR_COMBINE_FACTOR_NONE, FXFALSE, FXFALSE);
        }
    }
    fbi_stage0(d, d->ntex > 0);
    layout(d);

    /* the viewport's clip */
    if (d->vp_cur && d->vp_cur->has_v2) {
        const D3DVIEWPORT2 *v = &d->vp_cur->v2;
        G.grClipWindow((FxU32)ddg_rx((LONG)v->dwX), (FxU32)ddg_ry((LONG)v->dwY),
                       (FxU32)ddg_rx((LONG)(v->dwX + v->dwWidth)), (FxU32)ddg_ry((LONG)(v->dwY + v->dwHeight)));
    } else {
        G.grClipWindow(0, 0, GL.w, GL.h);
    }
    G.grColorMask(FXTRUE, FXFALSE);
    d->zscale = GL.open ? GL.zmax : 65535.0f;

    combo = (DWORD)d->ntex | (DWORD)(d->tss[0][D3DTSS_COLOROP] << 4) |
            (DWORD)(d->tss[1][D3DTSS_COLOROP] << 9) | (DWORD)(d->tss[0][D3DTSS_ALPHAOP] << 14) |
            (DWORD)(d->tss[1][D3DTSS_ALPHAOP] << 19) | (DWORD)(rs[D3DRENDERSTATE_ALPHABLENDENABLE] << 24) |
            (DWORD)(rs[D3DRENDERSTATE_FOGENABLE] << 25) | (DWORD)(d->fog_vertex << 26) | (DWORD)(z << 27);
    if (combo != last_combo) {
        last_combo = combo;
        DDG_LOGN(64, "state: %d tex (stage ops c%lu/%lu a%lu/%lu args %lx,%lx / %lx,%lx), blend %lu %lu>%lu, "
                 "atest %lu, fog %lu%s, z %d func %lu write %lu, cull %lu, dither %lu",
                 d->ntex, (unsigned long)d->tss[0][D3DTSS_COLOROP], (unsigned long)d->tss[1][D3DTSS_COLOROP],
                 (unsigned long)d->tss[0][D3DTSS_ALPHAOP], (unsigned long)d->tss[1][D3DTSS_ALPHAOP],
                 (unsigned long)d->tss[0][D3DTSS_COLORARG1], (unsigned long)d->tss[0][D3DTSS_COLORARG2],
                 (unsigned long)d->tss[1][D3DTSS_COLORARG1], (unsigned long)d->tss[1][D3DTSS_COLORARG2],
                 (unsigned long)rs[D3DRENDERSTATE_ALPHABLENDENABLE], (unsigned long)rs[D3DRENDERSTATE_SRCBLEND],
                 (unsigned long)rs[D3DRENDERSTATE_DESTBLEND], (unsigned long)rs[D3DRENDERSTATE_ALPHATESTENABLE],
                 (unsigned long)rs[D3DRENDERSTATE_FOGENABLE], d->fog_vertex ? " (vertex)" : "", z,
                 (unsigned long)rs[D3DRENDERSTATE_ZFUNC], (unsigned long)rs[D3DRENDERSTATE_ZWRITEENABLE],
                 (unsigned long)rs[D3DRENDERSTATE_CULLMODE], (unsigned long)rs[D3DRENDERSTATE_DITHERENABLE]);
    }
    d->dirty = 0;
}

/* a texture whose image changed since the last send is downloaded again */
static void refresh_textures(ddg_dev *d)
{
    int t;
    for (t = 0; t < 2; t++) {
        int st = d->tmu_stage[t];
        ddg_surf *s = st >= 0 ? d->tex[st] : NULL;
        if (!s)
            continue;
        while (s->mip_parent)
            s = s->mip_parent;
        if (s->tex_dirty || !s->tex_resident) {
            if (!ddg_tex_bind(s, t == 0 ? GR_TMU0 : GR_TMU1))
                d->dirty = 1;
        } else {
            s->tex_used = GL.frame;
        }
    }
}

/* ---- vertices -------------------------------------------------------------------------------------- */

typedef struct fvf_info {
    DWORD stride, diff, spec, tex[8];
    int ntex;
} fvf_info;

static int fvf_parse(DWORD fvf, fvf_info *f)
{
    DWORD off = 0;
    int i;
    memset(f, 0, sizeof *f);
    if ((fvf & D3DFVF_POSITION_MASK) != D3DFVF_XYZRHW)
        return 0;               /* untransformed vertices: no transform engine here */
    off = 16;
    if (fvf & D3DFVF_DIFFUSE) { f->diff = off; off += 4; }
    if (fvf & D3DFVF_SPECULAR) { f->spec = off; off += 4; }
    f->ntex = (int)((fvf & D3DFVF_TEXCOUNT_MASK) >> D3DFVF_TEXCOUNT_SHIFT);
    for (i = 0; i < f->ntex && i < 8; i++) {
        f->tex[i] = off;
        off += 8;
    }
    f->stride = off;
    return 1;
}

static int grow(ddg_dev *d, DWORD n)
{
    if (n <= d->scratch_n)
        return 1;
    if (d->scratch)
        HeapFree(GetProcessHeap(), 0, d->scratch);
    d->scratch_n = n + 256;
    d->scratch = HeapAlloc(GetProcessHeap(), 0, d->scratch_n * sizeof(gv));
    if (!d->scratch)
        d->scratch_n = 0;
    return d->scratch != NULL;
}

static void convert(ddg_dev *d, const fvf_info *f, const BYTE *src, DWORD n, gv *out)
{
    DWORD i;
    int set0 = -1, set1 = -1;
    float ss0 = 256, ts0 = 256, ss1 = 256, ts1 = 256;
    float zs = d->zscale;
    const float sx = GL.scaled ? GL.sx : 1.0f, sy = GL.scaled ? GL.sy : 1.0f;
    if (d->ntex >= 1) {
        int st = d->tmu_stage[0];
        set0 = (int)(d->tss[st][D3DTSS_TEXCOORDINDEX] & 7);
        ss0 = d->tex[st]->s_scale;
        ts0 = d->tex[st]->t_scale;
        if (set0 >= f->ntex)
            set0 = f->ntex - 1;
    }
    if (d->ntex >= 2) {
        int st = d->tmu_stage[1];
        set1 = (int)(d->tss[st][D3DTSS_TEXCOORDINDEX] & 7);
        ss1 = d->tex[st]->s_scale;
        ts1 = d->tex[st]->t_scale;
        if (set1 >= f->ntex)
            set1 = f->ntex - 1;
    }
    for (i = 0; i < n; i++) {
        const BYTE *v = src + i * f->stride;
        const float *p = (const float *)v;
        float rhw = p[3];
        gv *o = out + i;
        float z = p[2] * zs;
        /* Direct3D's pixel centre is the integer, the Voodoo's +0.5: the bias
         * goes on AFTER the scale, so a primitive from x=0 still covers render
         * column 0 and its edges land where ddg_rx puts the clip and Clear rects
         * (bias first, render row and column 0 were never drawn - review) */
        o->x = p[0] * sx + 0.5f;
        o->y = p[1] * sy + 0.5f;
        o->ooz = z < 0 ? 0 : z > zs ? zs : z;
        o->argb = f->diff ? *(const DWORD *)(v + f->diff) : 0xffffffffu;
        if (d->fog_vertex) {
            DWORD sa = f->spec ? (*(const DWORD *)(v + f->spec)) >> 24 : 255;
            o->q = vcr_fog_ramp_oow(1.0f - (float)sa * (1.0f / 255.0f));
            o->q0 = o->q1 = rhw;
        } else {
            o->q = rhw;
        }
        if (set0 >= 0) {
            const float *uv = (const float *)(v + f->tex[set0]);
            o->s0 = uv[0] * ss0 * rhw;
            o->t0 = uv[1] * ts0 * rhw;
        }
        if (set1 >= 0) {
            const float *uv = (const float *)(v + f->tex[set1]);
            o->s1 = uv[0] * ss1 * rhw;
            o->t1 = uv[1] * ts1 * rhw;
        }
    }
    if (d->flat && n) {
        DWORD c = out[0].argb;
        for (i = 1; i < n; i++)
            out[i].argb = c;
    }
}

static FxU32 grmode(D3DPRIMITIVETYPE t, DWORD n, DWORD *tris)
{
    switch (t) {
    case D3DPT_POINTLIST:     *tris = 0; return GR_POINTS;
    case D3DPT_LINELIST:      *tris = 0; return GR_LINES;
    case D3DPT_LINESTRIP:     *tris = 0; return GR_LINE_STRIP;
    case D3DPT_TRIANGLESTRIP: *tris = n >= 3 ? n - 2 : 0; return GR_TRIANGLE_STRIP;
    case D3DPT_TRIANGLEFAN:   *tris = n >= 3 ? n - 2 : 0; return GR_TRIANGLE_FAN;
    default:                  *tris = n / 3; return GR_TRIANGLES;
    }
}

static int prepare(ddg_dev *d, DWORD fvf, fvf_info *f)
{
    if (!GL.open)
        return 0;
    if (!fvf_parse(fvf, f)) {
        DDG_LOGN(16, "DrawPrimitive with FVF %lx: only pre-transformed (XYZRHW) vertices are drawn",
                 (unsigned long)fvf);
        return 0;
    }
    if (d->dirty)
        apply_state(d);
    refresh_textures(d);
    if (d->dirty)
        apply_state(d);
    return 1;
}

static HRESULT draw(ddg_dev *d, D3DPRIMITIVETYPE type, DWORD fvf, void *verts, DWORD n, DWORD flags)
{
    fvf_info f;
    DWORD tris;
    FxU32 mode;
    if (!verts || !n)
        return D3D_OK;
    if (!prepare(d, fvf, &f))
        return D3D_OK;
    if (!grow(d, n))
        return DDERR_OUTOFMEMORY;
    convert(d, &f, (const BYTE *)verts, n, (gv *)d->scratch);
    mode = grmode(type, n, &tris);
    G.grDrawVertexArrayContiguous(mode, n, d->scratch, sizeof(gv));
    GL.draws++;
    GL.tris += tris;
    return D3D_OK;
}

static HRESULT draw_indexed(ddg_dev *d, D3DPRIMITIVETYPE type, DWORD fvf, void *verts, DWORD nv, WORD *idx,
                            DWORD ni, DWORD flags)
{
    fvf_info f;
    DWORD tris, i;
    FxU32 mode;
    gv *g;
    if (!verts || !nv || !idx || !ni)
        return D3D_OK;
    if (!prepare(d, fvf, &f))
        return D3D_OK;
    if (!grow(d, nv))
        return DDERR_OUTOFMEMORY;
    if (ni > d->ptrs_n) {
        if (d->ptrs)
            HeapFree(GetProcessHeap(), 0, d->ptrs);
        d->ptrs_n = ni + 256;
        d->ptrs = (void **)HeapAlloc(GetProcessHeap(), 0, d->ptrs_n * sizeof(void *));
        if (!d->ptrs) {
            d->ptrs_n = 0;
            return DDERR_OUTOFMEMORY;
        }
    }
    g = (gv *)d->scratch;
    convert(d, &f, (const BYTE *)verts, nv, g);
    for (i = 0; i < ni; i++)
        d->ptrs[i] = g + (idx[i] < nv ? idx[i] : 0);
    mode = grmode(type, ni, &tris);
    G.grDrawVertexArray(mode, ni, d->ptrs);
    GL.draws++;
    GL.tris += tris;
    return D3D_OK;
}

/* ---- clears ------------------------------------------------------------------------------------- */

static HRESULT clear(ddg_dev *d, DWORD n, const D3DRECT *r, DWORD flags, DWORD color, float z)
{
    DWORD i;
    FxU32 depth = (FxU32)(z < 0 ? 0 : z > 1 ? GL.zmax : z * GL.zmax);
    if (!GL.open)
        return D3D_OK;
    DDG_LOGN(16, "Clear %lu rect(s) flags %lx colour %08lx z %u", (unsigned long)n, (unsigned long)flags,
             (unsigned long)color, (unsigned)depth);
    G.grColorMask((flags & D3DCLEAR_TARGET) ? FXTRUE : FXFALSE, FXFALSE);
    G.grDepthMask((flags & D3DCLEAR_ZBUFFER) ? FXTRUE : FXFALSE);
    for (i = 0; i < n || (!r && i == 0); i++) {
        if (r)
            G.grClipWindow((FxU32)ddg_rx(r[i].x1), (FxU32)ddg_ry(r[i].y1), (FxU32)ddg_rx(r[i].x2),
                           (FxU32)ddg_ry(r[i].y2));
        else
            G.grClipWindow(0, 0, GL.w, GL.h);
        G.grBufferClear(color, 0, depth);
        if (!r)
            break;
    }
    d->dirty = 1;               /* clip and masks: sent again before the next draw */
    return D3D_OK;
}

/* ---- IDirect3DDevice3 ----------------------------------------------------------------------------- */

HRESULT ddg_dev_create(ddg_dd *dd, ddg_surf *target, IDirect3DDevice3 **out)
{
    ddg_dev *d = (ddg_dev *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *d);
    int s;
    if (!d)
        return DDERR_OUTOFMEMORY;
    d->dev3.lpVtbl = (IDirect3DDevice3Vtbl *)&dev3_vtbl;
    d->ref = 1;
    d->dd = dd;
    d->target = target;
    IDirectDraw4_AddRef(&dd->dd4);
    IDirectDrawSurface4_AddRef(&target->s4);
    d->rs[D3DRENDERSTATE_ZENABLE] = (target->zbuf || (target->front && target->front->zbuf)) ? D3DZB_TRUE
                                                                                           : D3DZB_FALSE;
    d->rs[D3DRENDERSTATE_ZWRITEENABLE] = TRUE;
    d->rs[D3DRENDERSTATE_ZFUNC] = D3DCMP_LESSEQUAL;
    d->rs[D3DRENDERSTATE_CULLMODE] = D3DCULL_CCW;
    d->rs[D3DRENDERSTATE_SHADEMODE] = D3DSHADE_GOURAUD;
    d->rs[D3DRENDERSTATE_SRCBLEND] = D3DBLEND_ONE;
    d->rs[D3DRENDERSTATE_DESTBLEND] = D3DBLEND_ZERO;
    d->rs[D3DRENDERSTATE_ALPHAFUNC] = D3DCMP_ALWAYS;
    d->rs[D3DRENDERSTATE_TEXTUREPERSPECTIVE] = TRUE;
    d->rs[D3DRENDERSTATE_FOGTABLEMODE] = D3DFOG_NONE;
    d->rs[D3DRENDERSTATE_TEXTUREFACTOR] = 0xffffffffu;
    for (s = 0; s < 2; s++) {
        DWORD *t = d->tss[s];
        t[D3DTSS_COLOROP] = s == 0 ? D3DTOP_MODULATE : D3DTOP_DISABLE;
        t[D3DTSS_ALPHAOP] = s == 0 ? D3DTOP_SELECTARG1 : D3DTOP_DISABLE;
        t[D3DTSS_COLORARG1] = t[D3DTSS_ALPHAARG1] = D3DTA_TEXTURE;
        t[D3DTSS_COLORARG2] = t[D3DTSS_ALPHAARG2] = D3DTA_CURRENT;
        t[D3DTSS_TEXCOORDINDEX] = (DWORD)s;
        t[D3DTSS_ADDRESS] = t[D3DTSS_ADDRESSU] = t[D3DTSS_ADDRESSV] = D3DTADDRESS_WRAP;
        t[D3DTSS_MAGFILTER] = D3DTFG_POINT;
        t[D3DTSS_MINFILTER] = D3DTFN_POINT;
        t[D3DTSS_MIPFILTER] = D3DTFP_NONE;
    }
    d->dirty = 1;
    d->zscale = GL.open ? GL.zmax : 65535.0f;
    g_dev = d;
    ddg_log("Device3 created: target %s %lux%lu, Z %s, Glide %s", target->kind == DDG_KIND_BACK ? "back" :
            target->kind == DDG_KIND_PRIMARY ? "primary" : "other", (unsigned long)target->sd.dwWidth,
            (unsigned long)target->sd.dwHeight, d->rs[D3DRENDERSTATE_ZENABLE] ? "on" : "off",
            GL.open ? "open" : "CLOSED");
    *out = &d->dev3;
    return D3D_OK;
}

static HRESULT WINAPI dv_QueryInterface(IDirect3DDevice3 *T, REFIID r, void **o)
{
    if (IsEqualGUID(r, &IID_IUnknown) || IsEqualGUID(r, &IID_IDirect3DDevice3)) {
        *o = T;
        InterlockedIncrement(&DEV_OF(T)->ref);
        return S_OK;
    }
    DDG_LOGN(16, "Device3 QueryInterface({%08lx-...}): E_NOINTERFACE", (unsigned long)r->Data1);
    *o = NULL;
    return E_NOINTERFACE;
}

static ULONG WINAPI dv_AddRef(IDirect3DDevice3 *T) { return (ULONG)InterlockedIncrement(&DEV_OF(T)->ref); }

static ULONG WINAPI dv_Release(IDirect3DDevice3 *T)
{
    ddg_dev *d = DEV_OF(T);
    LONG r = InterlockedDecrement(&d->ref);
    if (r == 0) {
        int i;
        ddg_log("Device3 released");
        if (g_dev == d)
            g_dev = NULL;
        for (i = 0; i < d->nvp; i++)
            IDirect3DViewport3_Release(&d->vps[i]->vp3);
        if (d->target)
            IDirectDrawSurface4_Release(&d->target->s4);
        if (d->scratch)
            HeapFree(GetProcessHeap(), 0, d->scratch);
        if (d->ptrs)
            HeapFree(GetProcessHeap(), 0, d->ptrs);
        IDirectDraw4_Release(&d->dd->dd4);
        HeapFree(GetProcessHeap(), 0, d);
    }
    return (ULONG)(r < 0 ? 0 : r);
}

static HRESULT WINAPI dv_GetCaps(IDirect3DDevice3 *T, D3DDEVICEDESC *hal, D3DDEVICEDESC *hel)
{
    if (hal)
        ddg_fill_devdesc(hal, 1);
    if (hel)
        ddg_fill_devdesc(hel, 0);
    return D3D_OK;
}

static HRESULT WINAPI dv_GetStats(IDirect3DDevice3 *T, D3DSTATS *s)
{
    if (s) {
        DWORD sz = s->dwSize;
        memset(s, 0, sz);
        s->dwSize = sz;
    }
    return D3D_OK;
}

static HRESULT WINAPI dv_AddViewport(IDirect3DDevice3 *T, IDirect3DViewport3 *v)
{
    ddg_dev *d = DEV_OF(T);
    if (!v || d->nvp >= DDG_MAX_VP)
        return DDERR_INVALIDPARAMS;
    d->vps[d->nvp++] = VP_OF(v);
    VP_OF(v)->dev = d;
    IDirect3DViewport3_AddRef(v);
    return D3D_OK;
}

static HRESULT WINAPI dv_DeleteViewport(IDirect3DDevice3 *T, IDirect3DViewport3 *v)
{
    ddg_dev *d = DEV_OF(T);
    int i;
    for (i = 0; i < d->nvp; i++)
        if (&d->vps[i]->vp3 == v) {
            if (d->vp_cur == d->vps[i])
                d->vp_cur = NULL;
            d->vps[i]->dev = NULL;
            memmove(&d->vps[i], &d->vps[i + 1], (d->nvp - i - 1) * sizeof d->vps[0]);
            d->nvp--;
            IDirect3DViewport3_Release(v);
            return D3D_OK;
        }
    return DDERR_INVALIDPARAMS;
}

static HRESULT WINAPI dv_NextViewport(IDirect3DDevice3 *T, IDirect3DViewport3 *ref, IDirect3DViewport3 **o, DWORD f)
{
    ddg_dev *d = DEV_OF(T);
    int i;
    if (!o)
        return DDERR_INVALIDPARAMS;
    *o = NULL;
    if (f == D3DNEXT_HEAD && d->nvp)
        *o = &d->vps[0]->vp3;
    else if (f == D3DNEXT_TAIL && d->nvp)
        *o = &d->vps[d->nvp - 1]->vp3;
    else
        for (i = 0; i + 1 < d->nvp; i++)
            if (&d->vps[i]->vp3 == ref)
                *o = &d->vps[i + 1]->vp3;
    if (*o)
        IDirect3DViewport3_AddRef(*o);
    return *o ? D3D_OK : DDERR_INVALIDPARAMS;
}

static HRESULT WINAPI dv_EnumTextureFormats(IDirect3DDevice3 *T, LPD3DENUMPIXELFORMATSCALLBACK cb, void *ctx)
{
    DDPIXELFORMAT pf;
    if (!cb)
        return DDERR_INVALIDPARAMS;
    /* our HAL's three 16-bit formats, in its order (vcrdd_d3d.c g_texfmt) */
    texfmt(&pf, 0, 0xf800, 0x07e0, 0x001f, 0);
    if (cb(&pf, ctx) == D3DENUMRET_CANCEL)
        return D3D_OK;
    texfmt(&pf, DDPF_ALPHAPIXELS, 0x7c00, 0x03e0, 0x001f, 0x8000);
    if (cb(&pf, ctx) == D3DENUMRET_CANCEL)
        return D3D_OK;
    texfmt(&pf, DDPF_ALPHAPIXELS, 0x0f00, 0x00f0, 0x000f, 0xf000);
    cb(&pf, ctx);
    ddg_log("Device3::EnumTextureFormats: 565, 1555, 4444");
    return D3D_OK;
}

static HRESULT WINAPI dv_BeginScene(IDirect3DDevice3 *T) { DEV_OF(T)->in_scene = 1; return D3D_OK; }
static HRESULT WINAPI dv_EndScene(IDirect3DDevice3 *T) { DEV_OF(T)->in_scene = 0; return D3D_OK; }

static HRESULT WINAPI dv_GetDirect3D(IDirect3DDevice3 *T, IDirect3D3 **o)
{
    ddg_dd *dd = DEV_OF(T)->dd;
    if (!o)
        return DDERR_INVALIDPARAMS;
    *o = &dd->d3d3;
    IDirect3D3_AddRef(*o);
    return D3D_OK;
}

static HRESULT WINAPI dv_SetCurrentViewport(IDirect3DDevice3 *T, IDirect3DViewport3 *v)
{
    ddg_dev *d = DEV_OF(T);
    d->vp_cur = v ? VP_OF(v) : NULL;
    d->dirty = 1;
    return D3D_OK;
}

static HRESULT WINAPI dv_GetCurrentViewport(IDirect3DDevice3 *T, IDirect3DViewport3 **o)
{
    ddg_dev *d = DEV_OF(T);
    if (!o)
        return DDERR_INVALIDPARAMS;
    *o = d->vp_cur ? &d->vp_cur->vp3 : NULL;
    if (*o)
        IDirect3DViewport3_AddRef(*o);
    return *o ? D3D_OK : D3DERR_NOCURRENTVIEWPORT;
}

static HRESULT WINAPI dv_SetRenderTarget(IDirect3DDevice3 *T, IDirectDrawSurface4 *s, DWORD f)
{
    ddg_dev *d = DEV_OF(T);
    ddg_surf *n = ddg_surf_of4(s);
    if (!n)
        return DDERR_INVALIDPARAMS;
    IDirectDrawSurface4_AddRef(s);
    if (d->target)
        IDirectDrawSurface4_Release(&d->target->s4);
    d->target = n;
    d->dirty = 1;
    DDG_LOGN(8, "SetRenderTarget: a %d surface", n->kind);
    return D3D_OK;
}

static HRESULT WINAPI dv_GetRenderTarget(IDirect3DDevice3 *T, IDirectDrawSurface4 **o)
{
    ddg_dev *d = DEV_OF(T);
    if (!o)
        return DDERR_INVALIDPARAMS;
    *o = d->target ? &d->target->s4 : NULL;
    if (*o)
        IDirectDrawSurface4_AddRef(*o);
    return D3D_OK;
}

static HRESULT WINAPI dv_Begin(IDirect3DDevice3 *T, D3DPRIMITIVETYPE p, DWORD f, DWORD fl)
{ DDG_UNIMPL("Device3::Begin"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dv_BeginIndexed(IDirect3DDevice3 *T, D3DPRIMITIVETYPE p, DWORD f, void *v, DWORD n, DWORD fl)
{ DDG_UNIMPL("Device3::BeginIndexed"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dv_Vertex(IDirect3DDevice3 *T, void *v) { return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dv_Index(IDirect3DDevice3 *T, WORD i) { return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dv_End(IDirect3DDevice3 *T, DWORD f) { return DDERR_UNSUPPORTED; }

static HRESULT WINAPI dv_GetRenderState(IDirect3DDevice3 *T, D3DRENDERSTATETYPE s, LPDWORD v)
{
    if (!v || (DWORD)s >= 256)
        return DDERR_INVALIDPARAMS;
    *v = DEV_OF(T)->rs[s];
    return D3D_OK;
}

static HRESULT WINAPI dv_SetRenderState(IDirect3DDevice3 *T, D3DRENDERSTATETYPE s, DWORD v)
{
    ddg_dev *d = DEV_OF(T);
    if ((DWORD)s >= 256)
        return DDERR_INVALIDPARAMS;
    /* DirectX 5's texture states onto stage 0, as the runtime itself does */
    switch (s) {
    case D3DRENDERSTATE_TEXTUREHANDLE:
        d->tex[0] = v ? (ddg_surf *)(DWORD_PTR)v : NULL;
        break;
    case D3DRENDERSTATE_TEXTUREMAG:
        d->tss[0][D3DTSS_MAGFILTER] = v == D3DFILTER_NEAREST ? D3DTFG_POINT : D3DTFG_LINEAR;
        break;
    case D3DRENDERSTATE_TEXTUREMIN:
        d->tss[0][D3DTSS_MINFILTER] = (v == D3DFILTER_NEAREST || v == D3DFILTER_MIPNEAREST ||
                                       v == D3DFILTER_LINEARMIPNEAREST) && v != D3DFILTER_LINEARMIPNEAREST
                                      ? D3DTFN_POINT : D3DTFN_LINEAR;
        d->tss[0][D3DTSS_MIPFILTER] = (v == D3DFILTER_MIPNEAREST || v == D3DFILTER_MIPLINEAR ||
                                       v == D3DFILTER_LINEARMIPNEAREST || v == D3DFILTER_LINEARMIPLINEAR)
                                      ? D3DTFP_POINT : D3DTFP_NONE;
        break;
    case D3DRENDERSTATE_TEXTUREADDRESS:
        d->tss[0][D3DTSS_ADDRESSU] = d->tss[0][D3DTSS_ADDRESSV] = v;
        break;
    case D3DRENDERSTATE_TEXTUREADDRESSU:
        d->tss[0][D3DTSS_ADDRESSU] = v;
        break;
    case D3DRENDERSTATE_TEXTUREADDRESSV:
        d->tss[0][D3DTSS_ADDRESSV] = v;
        break;
    case D3DRENDERSTATE_TEXTUREMAPBLEND:
        if (v == D3DTBLEND_DECAL || v == D3DTBLEND_COPY) {
            d->tss[0][D3DTSS_COLOROP] = D3DTOP_SELECTARG1;
            d->tss[0][D3DTSS_ALPHAOP] = D3DTOP_SELECTARG1;
        } else if (v == D3DTBLEND_ADD) {
            d->tss[0][D3DTSS_COLOROP] = D3DTOP_ADD;
            d->tss[0][D3DTSS_ALPHAOP] = D3DTOP_SELECTARG2;
        } else {
            d->tss[0][D3DTSS_COLOROP] = D3DTOP_MODULATE;
            d->tss[0][D3DTSS_ALPHAOP] = v == D3DTBLEND_MODULATEALPHA ? D3DTOP_MODULATE : D3DTOP_SELECTARG1;
        }
        d->tss[0][D3DTSS_COLORARG1] = d->tss[0][D3DTSS_ALPHAARG1] = D3DTA_TEXTURE;
        d->tss[0][D3DTSS_COLORARG2] = d->tss[0][D3DTSS_ALPHAARG2] = D3DTA_DIFFUSE;
        break;
    case D3DRENDERSTATE_COLORKEYENABLE:
        if (v)
            DDG_LOGN(4, "COLORKEYENABLE on: texture colour keys are not translated yet");
        break;
    default:
        break;
    }
    if (d->rs[s] != v) {
        d->rs[s] = v;
        d->dirty = 1;
    }
    return D3D_OK;
}

static HRESULT WINAPI dv_GetLightState(IDirect3DDevice3 *T, D3DLIGHTSTATETYPE s, LPDWORD v) { if (v) *v = 0; return D3D_OK; }
static HRESULT WINAPI dv_SetLightState(IDirect3DDevice3 *T, D3DLIGHTSTATETYPE s, DWORD v) { return D3D_OK; }
static HRESULT WINAPI dv_SetTransform(IDirect3DDevice3 *T, D3DTRANSFORMSTATETYPE s, D3DMATRIX *m)
{ DDG_LOGN(4, "SetTransform(%u): ignored (pre-transformed vertices only)", (unsigned)s); return D3D_OK; }
static HRESULT WINAPI dv_GetTransform(IDirect3DDevice3 *T, D3DTRANSFORMSTATETYPE s, D3DMATRIX *m)
{
    if (m) {
        memset(m, 0, sizeof *m);
        m->_11 = m->_22 = m->_33 = m->_44 = 1.0f;
    }
    return D3D_OK;
}
static HRESULT WINAPI dv_MultiplyTransform(IDirect3DDevice3 *T, D3DTRANSFORMSTATETYPE s, D3DMATRIX *m) { return D3D_OK; }

static HRESULT WINAPI dv_DrawPrimitive(IDirect3DDevice3 *T, D3DPRIMITIVETYPE p, DWORD fvf, void *v, DWORD n, DWORD f)
{
    return draw(DEV_OF(T), p, fvf, v, n, f);
}

static HRESULT WINAPI dv_DrawIndexedPrimitive(IDirect3DDevice3 *T, D3DPRIMITIVETYPE p, DWORD fvf, void *v, DWORD nv,
                                              WORD *idx, DWORD ni, DWORD f)
{
    return draw_indexed(DEV_OF(T), p, fvf, v, nv, idx, ni, f);
}

static HRESULT WINAPI dv_SetClipStatus(IDirect3DDevice3 *T, D3DCLIPSTATUS *c) { return D3D_OK; }
static HRESULT WINAPI dv_GetClipStatus(IDirect3DDevice3 *T, D3DCLIPSTATUS *c)
{
    if (c)
        memset(c, 0, sizeof *c);
    return D3D_OK;
}
static HRESULT WINAPI dv_DrawPrimitiveStrided(IDirect3DDevice3 *T, D3DPRIMITIVETYPE p, DWORD fvf,
                                              D3DDRAWPRIMITIVESTRIDEDDATA *s, DWORD n, DWORD f)
{ DDG_UNIMPL("Device3::DrawPrimitiveStrided"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dv_DrawIndexedPrimitiveStrided(IDirect3DDevice3 *T, D3DPRIMITIVETYPE p, DWORD fvf,
                                                     D3DDRAWPRIMITIVESTRIDEDDATA *s, DWORD n, WORD *i, DWORD ni,
                                                     DWORD f)
{ DDG_UNIMPL("Device3::DrawIndexedPrimitiveStrided"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dv_DrawPrimitiveVB(IDirect3DDevice3 *T, D3DPRIMITIVETYPE p, struct IDirect3DVertexBuffer *vb,
                                         DWORD s, DWORD n, DWORD f)
{ DDG_UNIMPL("Device3::DrawPrimitiveVB"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dv_DrawIndexedPrimitiveVB(IDirect3DDevice3 *T, D3DPRIMITIVETYPE p,
                                                struct IDirect3DVertexBuffer *vb, WORD *i, DWORD n, DWORD f)
{ DDG_UNIMPL("Device3::DrawIndexedPrimitiveVB"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI dv_ComputeSphereVisibility(IDirect3DDevice3 *T, D3DVECTOR *c, D3DVALUE *r, DWORD n, DWORD f,
                                                 DWORD *ret)
{ DDG_UNIMPL("Device3::ComputeSphereVisibility"); return DDERR_UNSUPPORTED; }

static HRESULT WINAPI dv_GetTexture(IDirect3DDevice3 *T, DWORD st, IDirect3DTexture2 **o)
{
    ddg_dev *d = DEV_OF(T);
    if (!o || st > 1)
        return DDERR_INVALIDPARAMS;
    *o = d->tex[st] ? &d->tex[st]->t2 : NULL;
    if (*o)
        IDirect3DTexture2_AddRef(*o);
    return D3D_OK;
}

static HRESULT WINAPI dv_SetTexture(IDirect3DDevice3 *T, DWORD st, IDirect3DTexture2 *t)
{
    ddg_dev *d = DEV_OF(T);
    ddg_surf *s = t ? ddg_surf_of_tex2(t) : NULL;
    if (st > 1) {
        DDG_LOGN(4, "SetTexture(stage %lu): only 2 stages", (unsigned long)st);
        return D3D_OK;
    }
    if (d->tex[st] != s) {
        d->tex[st] = s;
        d->dirty = 1;
    }
    return D3D_OK;
}

static HRESULT WINAPI dv_GetTextureStageState(IDirect3DDevice3 *T, DWORD st, D3DTEXTURESTAGESTATETYPE t, LPDWORD v)
{
    if (!v || st > 1 || (DWORD)t >= 32)
        return DDERR_INVALIDPARAMS;
    *v = DEV_OF(T)->tss[st][t];
    return D3D_OK;
}

static HRESULT WINAPI dv_SetTextureStageState(IDirect3DDevice3 *T, DWORD st, D3DTEXTURESTAGESTATETYPE t, DWORD v)
{
    ddg_dev *d = DEV_OF(T);
    if (st > 1 || (DWORD)t >= 32)
        return D3D_OK;
    if (t == D3DTSS_ADDRESS) {
        d->tss[st][D3DTSS_ADDRESSU] = d->tss[st][D3DTSS_ADDRESSV] = v;
    }
    if (d->tss[st][t] != v) {
        d->tss[st][t] = v;
        d->dirty = 1;
    }
    return D3D_OK;
}

static HRESULT WINAPI dv_ValidateDevice(IDirect3DDevice3 *T, LPDWORD passes)
{
    if (passes)
        *passes = 1;
    return D3D_OK;
}

static const IDirect3DDevice3Vtbl dev3_vtbl = {
    dv_QueryInterface, dv_AddRef, dv_Release, dv_GetCaps, dv_GetStats, dv_AddViewport, dv_DeleteViewport,
    dv_NextViewport, dv_EnumTextureFormats, dv_BeginScene, dv_EndScene, dv_GetDirect3D,
    dv_SetCurrentViewport, dv_GetCurrentViewport, dv_SetRenderTarget, dv_GetRenderTarget, dv_Begin,
    dv_BeginIndexed, dv_Vertex, dv_Index, dv_End, dv_GetRenderState, dv_SetRenderState, dv_GetLightState,
    dv_SetLightState, dv_SetTransform, dv_GetTransform, dv_MultiplyTransform, dv_DrawPrimitive,
    dv_DrawIndexedPrimitive, dv_SetClipStatus, dv_GetClipStatus, dv_DrawPrimitiveStrided,
    dv_DrawIndexedPrimitiveStrided, dv_DrawPrimitiveVB, dv_DrawIndexedPrimitiveVB,
    dv_ComputeSphereVisibility, dv_GetTexture, dv_SetTexture, dv_GetTextureStageState,
    dv_SetTextureStageState, dv_ValidateDevice,
};

/* ---- IDirect3DMaterial3: a colour with a handle (the viewport background) ---------------------- */

typedef struct ddg_mat {
    IDirect3DMaterial3 m3;
    LONG ref;
    D3DMATERIAL m;
} ddg_mat;
#define MAT_OF(p) DDG_OBJ(p, ddg_mat, m3)

static HRESULT WINAPI mt_QueryInterface(IDirect3DMaterial3 *T, REFIID r, void **o)
{
    if (IsEqualGUID(r, &IID_IUnknown) || IsEqualGUID(r, &IID_IDirect3DMaterial3)) {
        *o = T;
        InterlockedIncrement(&MAT_OF(T)->ref);
        return S_OK;
    }
    *o = NULL;
    return E_NOINTERFACE;
}
static ULONG WINAPI mt_AddRef(IDirect3DMaterial3 *T) { return (ULONG)InterlockedIncrement(&MAT_OF(T)->ref); }
static ULONG WINAPI mt_Release(IDirect3DMaterial3 *T)
{
    LONG r = InterlockedDecrement(&MAT_OF(T)->ref);
    if (r == 0)
        HeapFree(GetProcessHeap(), 0, MAT_OF(T));
    return (ULONG)(r < 0 ? 0 : r);
}
static HRESULT WINAPI mt_SetMaterial(IDirect3DMaterial3 *T, D3DMATERIAL *m)
{
    if (!m)
        return DDERR_INVALIDPARAMS;
    MAT_OF(T)->m = *m;
    return D3D_OK;
}
static HRESULT WINAPI mt_GetMaterial(IDirect3DMaterial3 *T, D3DMATERIAL *m)
{
    if (!m)
        return DDERR_INVALIDPARAMS;
    *m = MAT_OF(T)->m;
    return D3D_OK;
}
static HRESULT WINAPI mt_GetHandle(IDirect3DMaterial3 *T, struct IDirect3DDevice3 *d, D3DMATERIALHANDLE *h)
{
    if (!h)
        return DDERR_INVALIDPARAMS;
    *h = (D3DMATERIALHANDLE)(DWORD_PTR)MAT_OF(T);
    return D3D_OK;
}
static const IDirect3DMaterial3Vtbl mat3_vtbl = {
    mt_QueryInterface, mt_AddRef, mt_Release, mt_SetMaterial, mt_GetMaterial, mt_GetHandle,
};

HRESULT ddg_mat_create(IDirect3DMaterial3 **out)
{
    ddg_mat *m = (ddg_mat *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *m);
    if (!m)
        return DDERR_OUTOFMEMORY;
    m->m3.lpVtbl = (IDirect3DMaterial3Vtbl *)&mat3_vtbl;
    m->ref = 1;
    m->m.dwSize = sizeof m->m;
    *out = &m->m3;
    return D3D_OK;
}

/* the background colour of a material handle: its diffuse, as ARGB */
static DWORD mat_color(D3DMATERIALHANDLE h)
{
    const ddg_mat *m = (const ddg_mat *)(DWORD_PTR)h;
    float c[3];
    DWORD out = 0xff000000u;
    int i;
    if (!h)
        return out;
    c[0] = m->m.diffuse.r;
    c[1] = m->m.diffuse.g;
    c[2] = m->m.diffuse.b;
    for (i = 0; i < 3; i++) {
        float v = c[i] < 0 ? 0 : c[i] > 1 ? 1 : c[i];
        out |= (DWORD)(v * 255.0f + 0.5f) << (16 - 8 * i);
    }
    return out;
}

/* ---- IDirect3DViewport3 ------------------------------------------------------------------------------ */

HRESULT ddg_vp_create(ddg_dd *dd, IDirect3DViewport3 **out)
{
    ddg_vp *v = (ddg_vp *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *v);
    if (!v)
        return DDERR_OUTOFMEMORY;
    v->vp3.lpVtbl = (IDirect3DViewport3Vtbl *)&vp3_vtbl;
    v->ref = 1;
    v->dd = dd;
    *out = &v->vp3;
    return D3D_OK;
}

static HRESULT WINAPI vp_QueryInterface(IDirect3DViewport3 *T, REFIID r, void **o)
{
    if (IsEqualGUID(r, &IID_IUnknown) || IsEqualGUID(r, &IID_IDirect3DViewport3) ||
        IsEqualGUID(r, &IID_IDirect3DViewport2) || IsEqualGUID(r, &IID_IDirect3DViewport)) {
        *o = T;
        InterlockedIncrement(&VP_OF(T)->ref);
        return S_OK;
    }
    *o = NULL;
    return E_NOINTERFACE;
}
static ULONG WINAPI vp_AddRef(IDirect3DViewport3 *T) { return (ULONG)InterlockedIncrement(&VP_OF(T)->ref); }
static ULONG WINAPI vp_Release(IDirect3DViewport3 *T)
{
    LONG r = InterlockedDecrement(&VP_OF(T)->ref);
    if (r == 0)
        HeapFree(GetProcessHeap(), 0, VP_OF(T));
    return (ULONG)(r < 0 ? 0 : r);
}
static HRESULT WINAPI vp_Initialize(IDirect3DViewport3 *T, IDirect3D *d) { return DDERR_ALREADYINITIALIZED; }

static HRESULT WINAPI vp_GetViewport(IDirect3DViewport3 *T, D3DVIEWPORT *v)
{
    ddg_vp *p = VP_OF(T);
    if (!v)
        return DDERR_INVALIDPARAMS;
    memset(v, 0, sizeof *v);
    v->dwSize = sizeof *v;
    v->dwX = p->v2.dwX;
    v->dwY = p->v2.dwY;
    v->dwWidth = p->v2.dwWidth;
    v->dwHeight = p->v2.dwHeight;
    v->dvMinZ = p->v2.dvMinZ;
    v->dvMaxZ = p->v2.dvMaxZ;
    return D3D_OK;
}

static void vp_changed(ddg_vp *p)
{
    if (p->dev)
        p->dev->dirty = 1;
    DDG_LOGN(16, "Viewport %lu,%lu %lux%lu z %d..%d", (unsigned long)p->v2.dwX, (unsigned long)p->v2.dwY,
             (unsigned long)p->v2.dwWidth, (unsigned long)p->v2.dwHeight, (int)p->v2.dvMinZ, (int)p->v2.dvMaxZ);
}

static HRESULT WINAPI vp_SetViewport(IDirect3DViewport3 *T, D3DVIEWPORT *v)
{
    ddg_vp *p = VP_OF(T);
    if (!v)
        return DDERR_INVALIDPARAMS;
    memset(&p->v2, 0, sizeof p->v2);
    p->v2.dwSize = sizeof p->v2;
    p->v2.dwX = v->dwX;
    p->v2.dwY = v->dwY;
    p->v2.dwWidth = v->dwWidth;
    p->v2.dwHeight = v->dwHeight;
    p->v2.dvMinZ = v->dvMinZ;
    p->v2.dvMaxZ = v->dvMaxZ;
    p->has_v2 = 1;
    vp_changed(p);
    return D3D_OK;
}

static HRESULT WINAPI vp_TransformVertices(IDirect3DViewport3 *T, DWORD n, D3DTRANSFORMDATA *d, DWORD f, DWORD *off)
{ DDG_UNIMPL("Viewport3::TransformVertices"); return DDERR_UNSUPPORTED; }
static HRESULT WINAPI vp_LightElements(IDirect3DViewport3 *T, DWORD n, D3DLIGHTDATA *d) { return DDERR_UNSUPPORTED; }
static HRESULT WINAPI vp_SetBackground(IDirect3DViewport3 *T, D3DMATERIALHANDLE h)
{
    VP_OF(T)->bg = h;
    DDG_LOGN(8, "Viewport::SetBackground(material %lx): colour %08lx", (unsigned long)h,
             (unsigned long)mat_color(h));
    return D3D_OK;
}
static HRESULT WINAPI vp_GetBackground(IDirect3DViewport3 *T, D3DMATERIALHANDLE *h, WINBOOL *v)
{
    if (h)
        *h = VP_OF(T)->bg;
    if (v)
        *v = VP_OF(T)->bg != 0;
    return D3D_OK;
}
static HRESULT WINAPI vp_SetBackgroundDepth(IDirect3DViewport3 *T, IDirectDrawSurface *s) { return D3D_OK; }
static HRESULT WINAPI vp_GetBackgroundDepth(IDirect3DViewport3 *T, IDirectDrawSurface **s, WINBOOL *v)
{ if (v) *v = FALSE; return D3D_OK; }

static HRESULT WINAPI vp_Clear(IDirect3DViewport3 *T, DWORD n, D3DRECT *r, DWORD f)
{
    ddg_vp *p = VP_OF(T);
    /* the old Clear: the background material's colour, and the far plane */
    return p->dev ? clear(p->dev, n, r, f, mat_color(p->bg), 1.0f) : D3D_OK;
}

static HRESULT WINAPI vp_AddLight(IDirect3DViewport3 *T, IDirect3DLight *l) { return DDERR_UNSUPPORTED; }
static HRESULT WINAPI vp_DeleteLight(IDirect3DViewport3 *T, IDirect3DLight *l) { return DDERR_UNSUPPORTED; }
static HRESULT WINAPI vp_NextLight(IDirect3DViewport3 *T, IDirect3DLight *r, IDirect3DLight **l, DWORD f)
{ return DDERR_UNSUPPORTED; }

static HRESULT WINAPI vp_GetViewport2(IDirect3DViewport3 *T, D3DVIEWPORT2 *v)
{
    if (!v)
        return DDERR_INVALIDPARAMS;
    *v = VP_OF(T)->v2;
    v->dwSize = sizeof *v;
    return D3D_OK;
}

static HRESULT WINAPI vp_SetViewport2(IDirect3DViewport3 *T, D3DVIEWPORT2 *v)
{
    ddg_vp *p = VP_OF(T);
    if (!v)
        return DDERR_INVALIDPARAMS;
    p->v2 = *v;
    p->v2.dwSize = sizeof p->v2;
    p->has_v2 = 1;
    vp_changed(p);
    return D3D_OK;
}

static HRESULT WINAPI vp_SetBackgroundDepth2(IDirect3DViewport3 *T, IDirectDrawSurface4 *s) { return D3D_OK; }
static HRESULT WINAPI vp_GetBackgroundDepth2(IDirect3DViewport3 *T, IDirectDrawSurface4 **s, WINBOOL *v)
{ if (v) *v = FALSE; return D3D_OK; }

static HRESULT WINAPI vp_Clear2(IDirect3DViewport3 *T, DWORD n, D3DRECT *r, DWORD f, DWORD c, D3DVALUE z, DWORD st)
{
    ddg_vp *p = VP_OF(T);
    return p->dev ? clear(p->dev, n, r, f, c, z) : D3D_OK;
}

static const IDirect3DViewport3Vtbl vp3_vtbl = {
    vp_QueryInterface, vp_AddRef, vp_Release, vp_Initialize, vp_GetViewport, vp_SetViewport,
    vp_TransformVertices, vp_LightElements, vp_SetBackground, vp_GetBackground, vp_SetBackgroundDepth,
    vp_GetBackgroundDepth, vp_Clear, vp_AddLight, vp_DeleteLight, vp_NextLight, vp_GetViewport2,
    vp_SetViewport2, vp_SetBackgroundDepth2, vp_GetBackgroundDepth2, vp_Clear2,
};
