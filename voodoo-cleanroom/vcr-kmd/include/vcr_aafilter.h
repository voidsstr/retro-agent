/*
 * vcr_aafilter.h - what a VSA-100's overlay scaler is doing, decoded for
 * `vcrctl aafilter`: is this chip running the anti-aliasing RESOLVE filter
 * our h5 Glide writes for FX_GLIDE_AA_FILTER (fork retro3dfx-glide,
 * glide3x/h5/minihwc/h5aafilter.h: bilinear filter mode 3, horizontal and
 * vertical scaling on, a 1:1 DDA step of 0xFFFFF in 0.20, a start phase of
 * 0x40000 + extent/2 in 0.19 - Quincunx 1.1's recipe)?
 *
 * The filter acts at scan-out: no screenshot can see it, and `vcrctl fbshot`
 * is refused under multi-chip AA. The registers can: `vcrctl aafilter` maps
 * every chip's register page the way Glide does (HWCEXT GETLINEARADDR and
 * GET_SLAVE_REGS), reads them while the game runs, and prints this decode
 * per chip. Reads only.
 *
 * Pure: no OS headers. tests/native/test_vcr_kmd_aafilter.c decodes the words
 * the Glide header computes (its pin) and the stock words of a traced .124
 * session.
 */
#ifndef VCR_AAFILTER_H
#define VCR_AAFILTER_H

#include "vcr_types.h"

#define VCR_AAF_VPC_HSCALE      (1u << 14)
#define VCR_AAF_VPC_VSCALE      (1u << 15)
#define VCR_AAF_VPC_FILTER_SHIFT 16
#define VCR_AAF_VPC_FILTER_MASK (3u << 16)
#define VCR_AAF_VPC_2X          (1u << 26)
#define VCR_AAF_VPC_EN          (1u << 0)
#define VCR_AAF_STEP_1TO1       0x000FFFFFu     /* 1 - 2^-20: the 1:1 step that fits 0.20 */
#define VCR_AAF_HALF_PHASE      0x00040000u     /* 0.5 in 0.19 */
#define VCR_AAF_DELTA           0x000FFFFFu
#define VCR_AAF_DELTA_OFFSET    0x0007FFFFu

#define VCR_AAF_STOCK           0u  /* no scaling: the stock overlay (point / dither filters) */
#define VCR_AAF_RESOLVE         1u  /* the resolve filter: bilinear, H+V, 1:1, half phase */
#define VCR_AAF_RESOLVE_POINT   2u  /* the same scaler with filter mode 0 (FX_GLIDE_AA_FILTER_MODE=point) */
#define VCR_AAF_RESOLVE_PHASE   3u  /* bilinear, H+V, 1:1 - but a phase that is not one half */
#define VCR_AAF_OTHER           4u  /* some other scaling (an up-scaled overlay, video playback) */

typedef struct {
    vcr_u32 kind;               /* VCR_AAF_* */
    vcr_u32 filter;             /* vidProcCfg 17:16 */
    vcr_u32 hscale, vscale;     /* vidProcCfg 14, 15 */
    vcr_u32 stepx, stepy;       /* vidOverlayDudx / Dvdy, 0.20 */
    vcr_u32 phasex, phasey;     /* vidOverlayDudxOffsetSrcWidth 18:0 / DvdyOffset 18:0, 0.19 */
    vcr_u32 width, height;      /* vidScreenSize */
    vcr_u32 video2x;            /* vidProcCfg 26: no bilinear filter in 2x mode */
    vcr_u32 processor;          /* vidProcCfg 0 */
} vcr_aaf_chip;

/* a phase is "one half" in Glide's sense when it lies in [0x40000,
 * 0x40000 + extent]: Quincunx 1.1 adds extent/2 so the 2^-20-per-pixel
 * shortfall of the 0xFFFFF step never pulls the fraction under a half */
static vcr_u32 vcr_aaf_half_phase(vcr_u32 phase, vcr_u32 extent)
{
    return phase >= VCR_AAF_HALF_PHASE && phase <= VCR_AAF_HALF_PHASE + extent;
}

static vcr_u32 vcr_aaf_decode(vcr_u32 vidProcCfg, vcr_u32 vidScreenSize, vcr_u32 dudx,
                              vcr_u32 dudxOffsetSrcWidth, vcr_u32 dvdy, vcr_u32 dvdyOffset,
                              vcr_aaf_chip *o)
{
    o->filter = (vidProcCfg & VCR_AAF_VPC_FILTER_MASK) >> VCR_AAF_VPC_FILTER_SHIFT;
    o->hscale = (vidProcCfg & VCR_AAF_VPC_HSCALE) ? 1u : 0u;
    o->vscale = (vidProcCfg & VCR_AAF_VPC_VSCALE) ? 1u : 0u;
    o->stepx = dudx & VCR_AAF_DELTA;
    o->stepy = dvdy & VCR_AAF_DELTA;
    o->phasex = dudxOffsetSrcWidth & VCR_AAF_DELTA_OFFSET;
    o->phasey = dvdyOffset & VCR_AAF_DELTA_OFFSET;
    o->width = vidScreenSize & 0xFFFu;
    o->height = (vidScreenSize >> 12) & 0xFFFu;
    o->video2x = (vidProcCfg & VCR_AAF_VPC_2X) ? 1u : 0u;
    o->processor = (vidProcCfg & VCR_AAF_VPC_EN) ? 1u : 0u;
    if (!o->hscale && !o->vscale)
        o->kind = VCR_AAF_STOCK;
    else if (o->hscale && o->vscale && o->stepx == VCR_AAF_STEP_1TO1 &&
             o->stepy == VCR_AAF_STEP_1TO1) {
        if (o->filter == 0)
            o->kind = VCR_AAF_RESOLVE_POINT;
        else if (o->filter == 3 && vcr_aaf_half_phase(o->phasex, o->width) &&
                 vcr_aaf_half_phase(o->phasey, o->height))
            o->kind = VCR_AAF_RESOLVE;
        else if (o->filter == 3)
            o->kind = VCR_AAF_RESOLVE_PHASE;
        else
            o->kind = VCR_AAF_OTHER;
    } else
        o->kind = VCR_AAF_OTHER;
    return o->kind;
}

static const char *vcr_aaf_kind_name(vcr_u32 kind)
{
    switch (kind) {
    case VCR_AAF_STOCK:         return "stock";
    case VCR_AAF_RESOLVE:       return "RESOLVE (bilinear, 1:1, half phase)";
    case VCR_AAF_RESOLVE_POINT: return "resolve scaler, POINT filter (diagnostic)";
    case VCR_AAF_RESOLVE_PHASE: return "resolve scaler, phase not one half";
    }
    return "other scaling";
}

static const char *vcr_aaf_filter_name(vcr_u32 filter)
{
    switch (filter & 3u) {
    case 0:  return "point";
    case 1:  return "2x2 dither";
    case 2:  return "4x1 dither";
    }
    return "bilinear";
}

#endif /* VCR_AAFILTER_H */
