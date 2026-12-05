/*
 * vcr_legacyrs.h - DirectX 5's texture render states, mapped onto stage 0.
 *
 * A DirectX 5 game (IDirect3DDevice2: Jedi Knight, Mysteries of the Sith)
 * sets its texture filter and address mode with RENDER states -
 * D3DRENDERSTATE_TEXTUREMAG/TEXTUREMIN, TEXTUREADDRESS/U/V. A DirectX 6+
 * driver draws from TEXTURE STAGE states, and the runtime hands the legacy
 * render states to a DrawPrimitives2 driver unchanged: mapping them onto stage
 * 0 is the driver's job (the DDK's own samples do it). Our HAL read only the
 * stage states, so every DX5 title drew point-sampled - measured on .124,
 * 2026-12-05: Jedi Knight's every combine logged textureMode ..09, no filter
 * bit, whatever the game asked for.
 *
 * TEXTUREMAPBLEND is deliberately NOT mapped here: its MODULATE depends on
 * whether the texture carries alpha, the HAL's stage-0 defaults already give
 * the DX5 titles measured so far the right picture, and a wrong blend is worse
 * than a missing filter. A later change can add it with its own A/B.
 *
 * Pure: no Windows headers. Values are the d3dtypes.h enums.
 */
#ifndef VCR_LEGACYRS_H
#define VCR_LEGACYRS_H

/* render states (D3DRENDERSTATETYPE) */
#define VCR_RS_TEXTUREADDRESS       3
#define VCR_RS_TEXTUREMAG           17
#define VCR_RS_TEXTUREMIN           18
#define VCR_RS_TEXTUREADDRESSU      44
#define VCR_RS_TEXTUREADDRESSV      45

/* texture stage states (D3DTEXTURESTAGESTATETYPE) */
#define VCR_TSS_ADDRESSU            13
#define VCR_TSS_ADDRESSV            14
#define VCR_TSS_MAGFILTER           16
#define VCR_TSS_MINFILTER           17
#define VCR_TSS_MIPFILTER           18

/* D3DTEXTUREFILTER (the legacy values) */
#define VCR_FILTER_NEAREST          1
#define VCR_FILTER_LINEAR           2
#define VCR_FILTER_MIPNEAREST       3
#define VCR_FILTER_MIPLINEAR        4
#define VCR_FILTER_LINEARMIPNEAREST 5
#define VCR_FILTER_LINEARMIPLINEAR  6

/* D3DTEXTUREMAGFILTER / MINFILTER / MIPFILTER */
#define VCR_TF_POINT                1
#define VCR_TF_LINEAR               2
#define VCR_TFP_NONE                1
#define VCR_TFP_POINT               2
#define VCR_TFP_LINEAR              3

#define VCR_LEGACYRS_MAX            2

/* Maps one render state onto stage 0. Writes up to VCR_LEGACYRS_MAX
 * (stage state, value) pairs into tss_st/tss_v and returns how many; 0 when
 * the state is not a legacy texture state, or its value is not one this
 * mapping knows (the stage keeps what it had). */
static int vcr_legacy_rs_to_tss(unsigned long rs, unsigned long v,
                                unsigned long tss_st[VCR_LEGACYRS_MAX],
                                unsigned long tss_v[VCR_LEGACYRS_MAX])
{
    switch (rs) {
    case VCR_RS_TEXTUREMAG:
        /* only NEAREST and LINEAR are defined for magnification; the mip
         * spellings name their in-level filter in the same place */
        tss_st[0] = VCR_TSS_MAGFILTER;
        switch (v) {
        case VCR_FILTER_NEAREST: case VCR_FILTER_MIPNEAREST: case VCR_FILTER_LINEARMIPNEAREST:
            tss_v[0] = VCR_TF_POINT;
            return 1;
        case VCR_FILTER_LINEAR: case VCR_FILTER_MIPLINEAR: case VCR_FILTER_LINEARMIPLINEAR:
            tss_v[0] = VCR_TF_LINEAR;
            return 1;
        }
        return 0;
    case VCR_RS_TEXTUREMIN:
        /* D3DFILTER_<in-level> / MIP<in-level> / LINEARMIP<in-level>: the
         * first word is the filter BETWEEN levels, the last the one WITHIN */
        tss_st[0] = VCR_TSS_MINFILTER;
        tss_st[1] = VCR_TSS_MIPFILTER;
        switch (v) {
        case VCR_FILTER_NEAREST:         tss_v[0] = VCR_TF_POINT;  tss_v[1] = VCR_TFP_NONE;   return 2;
        case VCR_FILTER_LINEAR:          tss_v[0] = VCR_TF_LINEAR; tss_v[1] = VCR_TFP_NONE;   return 2;
        case VCR_FILTER_MIPNEAREST:      tss_v[0] = VCR_TF_POINT;  tss_v[1] = VCR_TFP_POINT;  return 2;
        case VCR_FILTER_MIPLINEAR:       tss_v[0] = VCR_TF_LINEAR; tss_v[1] = VCR_TFP_POINT;  return 2;
        case VCR_FILTER_LINEARMIPNEAREST:tss_v[0] = VCR_TF_POINT;  tss_v[1] = VCR_TFP_LINEAR; return 2;
        case VCR_FILTER_LINEARMIPLINEAR: tss_v[0] = VCR_TF_LINEAR; tss_v[1] = VCR_TFP_LINEAR; return 2;
        }
        return 0;
    case VCR_RS_TEXTUREADDRESS:
        /* D3DTEXTUREADDRESS: WRAP 1, MIRROR 2, CLAMP 3, BORDER 4 - the same
         * numbers as the stage state, both axes */
        if (v < 1 || v > 4)
            return 0;
        tss_st[0] = VCR_TSS_ADDRESSU; tss_v[0] = v;
        tss_st[1] = VCR_TSS_ADDRESSV; tss_v[1] = v;
        return 2;
    case VCR_RS_TEXTUREADDRESSU:
    case VCR_RS_TEXTUREADDRESSV:
        if (v < 1 || v > 4)
            return 0;
        tss_st[0] = rs == VCR_RS_TEXTUREADDRESSU ? VCR_TSS_ADDRESSU : VCR_TSS_ADDRESSV;
        tss_v[0] = v;
        return 1;
    }
    return 0;
}

#endif
