/*
 * vcrdd.h - vcr-kmd display driver (vcrdd.dll): private declarations.
 *
 * A GDI driver whose primary surface is the linear frame buffer itself
 * (EngCreateBitmap over the LFB, drawing punted to GDI - the NT "framebuf"
 * design). It imports only win32k.sys. Its jobs beyond the desktop:
 *   - answer the HWCEXT escapes our Glide sends (vcrdd_escape.c);
 *   - answer OPENGL_GETINFO, which is how XP's opengl32 finds an ICD;
 *   - forward the vcr-kmd harness escapes (log, registers, snapshots) to the
 *     miniport, and log its own steps into the miniport's flight recorder.
 */
#ifndef VCRDD_H
#define VCRDD_H

#include <stddef.h>
#include <stdarg.h>
#include <windef.h>
#include <wingdi.h>
#include <winddi.h>
#include <devioctl.h>
#include <ntddvdeo.h>

#include "../include/vcr_types.h"
#include "../include/vcr_events.h"
#include "../include/vcr_ioctl.h"
#include "../include/vcr_hwcext.h"
#include "../include/vcr_fmt.h"
#include "../include/vcr_flip.h"
#include "../include/vcr_prof.h"
#include "../include/vcr_fifocredit.h"
#include "../include/vcr_ddheap.h"
#include "../include/vcr_text.h"
#include "../include/vcr_cmdfifo.h"

#define VCRDD_TAG           0x44524356      /* 'VCRD' */

typedef struct VCR_PDEV {
    HANDLE      hDriver;            /* the miniport */
    HDEV        hdevEng;
    HSURF       hsurfEng;           /* the primary: an opaque DEVICE surface */
    HSURF       hsurfBits;          /* the engine bitmap over the same frame buffer */
    SURFOBJ    *psoBits;            /* ... locked; where every hooked call draws */
    HPALETTE    hpalDefault;
    PALETTEENTRY *pPal;             /* 8 bpp only */
    ULONG       ulMode;             /* miniport mode index */
    ULONG       cx, cy, bpp, freq;
    LONG        lDelta;
    ULONG       iBitmapFormat;
    FLONG       flRed, flGreen, flBlue;
    PVOID       pvRamBase;          /* what MAP_VIDEO_MEMORY returned */
    PUCHAR      pjScreen;           /* the desktop: LFB + desktop offset */
    ULONG       cjFrameBuffer;
    ULONG       exclusive_pid;      /* a Glide process owns the chip */
    ULONG       restore_failed;     /* its HWCRLSEXCLUSIVE came, RESTORE_MODE failed (the rc):
                                     * the owner is kept, and DrvAssertMode(TRUE) says so */
    ULONG       hwc_requests;
    ULONG       cjVram;             /* all of video memory (MAP_VIDEO_MEMORY) */
    ULONG       dd_enabled, dd_exclusive, dd_flips, dd_blts;    /* DirectDraw HAL */
    ULONG       hw_pointer;         /* the miniport offers the hardware cursor */
    ULONG       ptr_on;
    LONG        xHot, yHot;
    /* the 2D engine (vcrdd_2d.c) */
    PUCHAR      pjRegs;             /* chip 0's register window (system space) */
    ULONG       g2d_ok;             /* the engine may be used */
    ULONG       g2d_busy;           /* an operation was queued since the last sync */
    ULONG       g2d_disabled;       /* Diag\Accel2D = 0 */
    ULONG       g2d_fifo_full;      /* status[4:0] with the PCI FIFO empty */
    ULONG       d3d_disabled;       /* Diag\\D3D = 0 */
    ULONG       no_texport;         /* Diag\\TexPortFlush = 0 */
    ULONG       napalm;             /* a VSA-100 (Voodoo 4/5): renderMode, stencil, 32 bpp 3D */
    ULONG       rt32;               /* 32 bpp D3D targets offered: napalm AND Diag\\D3D32 = 1 */
    ULONG       reset3d;            /* Glide 3D state reset at release: napalm AND Diag\\Reset3D = 1 */
    /* the VSA-100 texture path, napalm AND Diag\\D3DBigTex (vcrdd_d3d.c,
     * include/vcr_texlod.h); all 0 on a Banshee/Voodoo3 and by default */
    ULONG       tex_big;            /* bit 0: textures up to 2048 (TBIG) */
    ULONG       tex_dxt;            /* bit 1: DXT1/DXT3/DXT5 FOURCC textures */
    ULONG       tex_32;             /* bit 2: A8R8G8B8 textures */
    ULONG       tex_ext;            /* any of them: 26-bit texBaseAddr, the ext texture views */
    PVOID       pvmList;            /* DirectDraw's VIDEOMEMORY heap list (it fills lpHeap) */
    ULONG       dd_heap_floor;      /* Diag\\DdHeapFloor = 1: the heap starts off offset 0 (vcr_ddheap.h) */
    ULONG       fog_loaded[4];      /* the fog table on the chip: mode, start, end, density */
    ULONG       fog_valid;
    ULONG       g2d_ops, g2d_gdi_copies, g2d_gdi_fills;
    /* the stale command FIFO guard (G01, d3d-plan M1.1; vcrdd_2d.c, include/
     * vcr_fifoguard.h): Diag\\D3DSafe bit 0, as vcr_info.d3dsafe reported it.
     * 0 (the default) = every guard site returns before its first register
     * read, and the register traffic is the proven driver's */
    ULONG       fifo_guard;
    ULONG       fifo_recoveries;    /* 2D stalls the guard recovered (VCR_FG_MAX_RECOVERIES) */
    ULONG       fg_bs;              /* the last check's baseSize words: cmdFifo0 | cmdFifo1 << 16 */
    ULONG       fg_owner;           /* ... and the Glide owner its answer named, 0 = none */
    ULONG       fg_logged[16];      /* per VCR_FG_AT_* site: the VCR_FG_* answers logged, a bit each */
    ULONG       fg_tell;            /* 1 = the miniport may hold a failed-reset count this PDEV
                                     * has not told it is over (its last answer carried one, or a
                                     * mode set ran its own GUARD): the next check that reads both
                                     * FIFOs off tells it, one QUERY (vcr_fifo_tell_off) */
    /* the text path (vcrdd_punt.c DrvTextOut, include/vcr_text.h) */
    ULONG       text_off;           /* not Diag\\Accel2DText = 1 (the default): EngTextOut as before */
    ULONG       pat_on, line_on;    /* Diag\\Accel2DPattern / Accel2DLine (default on; 0 = off) */
    ULONG       gamma_off;          /* Diag\\GdiGamma = 0: DrvIcmSetDeviceGammaRamp refuses */
    ULONG       gamma_sets, gamma_fails;
    /* the palette guard (include/vcr_palguard.h, Diag\\PalGuard, default 0):
     * an 8 bpp palette is not written to the colour table while a Glide
     * program owns the chip - its overlay reads the same bank 0 */
    ULONG       pal_guard;          /* Diag\\PalGuard = 1 (VCR_INFO_F_PALGUARD) */
    ULONG       pal_held;           /* palette writes held for the present owner */
    ULONG       pal_logged_for;     /* the owner the last "palette under Glide" line named */
    ULONG       pat_fills, line_fills, pat_punts, line_punts;
    ULONG       text_calls, text_glyphs, text_clipped, text_rects, text_blits, text_punts;
    ULONG       text_fifo_waits;    /* a text write that had to wait for FIFO room */
    PUCHAR      text_mask;          /* VCR_TEXT_MASK_BYTES: a string's glyphs, OR-ed (NULL: per glyph) */
    ULONG       text_punt_why[VCR_TEXT_R_MAX];
    /* a DirectDraw flip the chip has not latched yet: the completion rule and
     * its counters (include/vcr_flip.h; vcrdd_ddraw.c is the glue) */
    vcr_flip_state flip;
    ULONG       flip_from;          /* the old front buffer (fpVidMem): not to be drawn on yet */
    /* the Direct3D baseline (G03, d3d-plan; vcrdd_d3d.c baseline(), include/
     * vcr_3dseq.h): Diag\\D3DSafe bit 1 on a VSA-100, as vcr_info.d3dsafe
     * reported it - never on a Banshee/Voodoo3. 0 (the default) = baseline()
     * returns at its first test, before any register read or write. Appended
     * LAST, so no older field moves: with the bit clear, every function that
     * does not test it compiles to the bytes it did before */
    ULONG       d3d_base;
    /* Direct3D waits out a pending flip before it draws into the front that
     * flip is replacing (Diag\\D3DSafe bit 4, include/vcr_flip.h; vcrdd_d3d.c
     * prepare() and clear_rects() ask VcrDdFlipWaitTarget). 0 (the default) =
     * never asked, nothing read. Appended LAST, after d3d_base, so no older
     * field moves; rtwait counts the waits, logged with the flip counters */
    ULONG       flip_wait;
    vcr_flip_rtwait rtwait;
    /* tiled render targets through private shadows (Diag\\D3DFeat bit 0,
     * include/vcr_tiledrt.h, vcrdd_trt.c): VSA-100 only, 0 (the default) =
     * every target linear as before. Appended LAST */
    ULONG       trt;
    /* the frame profile counters (Diag\\D3DFeat bit 1, include/vcr_prof.h):
     * rdtsc and adds only, logged every VCR_PROF_FRAMES flips. 0 (the
     * default) = no caller reads the clock. Appended LAST, after trt */
    ULONG       prof_on;
    vcr_prof    prof;
    /* the Direct3D vertex transport (Diag\\D3DFastSetup, designs G48/G58;
     * vcrdd_2d.c arms it): the IMPLEMENTED VCR_FS_* bits this PDEV acts on -
     * 0 = the proven transport, register for register, status read for
     * status read (a Diag value of 0, or an older miniport; an ABSENT value
     * is VCR_FS_DEFAULT = 0x11 since 2026-12-23, the miniport's choice) -
     * and the PCI FIFO credit with its counters
     * (include/vcr_fifocredit.h; the counters count the 3D emitters in both
     * modes). Appended LAST, after prof */
    ULONG       d3d_fast;
    vcr_credit  cr;
    /* the setup words the vertex emitter really WROTE (vcrdd_3d.c emit),
     * counted only with D3DFastSetup or D3DFeat bit 1 armed: vcrdd_d3d.c
     * takes each triangle's share for 513 what 35. A store, no register
     * access; it wraps, and only differences are read. Appended LAST, after cr */
    ULONG       vtx_sent;
    /* the Direct3D HAL's own command FIFO (Diag\\D3DCmdFifo, design G47;
     * include/vcr_cmdfifo.h, vcrdd_cmdfifo.c). All zero - the default - is
     * off: every hook tests cf.on or cf.armed first and the register traffic
     * is the proven driver's. Appended LAST, after vtx_sent */
    vcr_cf      cf;
} VCR_PDEV;

/* vcrdd_log.c */
extern HANDLE g_hDriver;
extern ULONG  g_vcr_log_send;   /* the log gate: send events up to this level (vcr_info.log_send) */
extern ULONG  g_vcr_log_sent, g_vcr_log_dropped, g_vcr_prof_any;
extern vcr_cyc g_vcr_log_cyc;
void  VcrDd(ULONG level, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d,
            const char *fmt, ...);
DWORD VcrIoctl(HANDLE h, DWORD code, PVOID in, DWORD cin, PVOID out, DWORD cout,
               DWORD *got);

/* vcrdd.c */
BOOL  VcrDdSetMode(VCR_PDEV *pd);
void  VcrDdLoadPalette(VCR_PDEV *pd, ULONG first, ULONG count);    /* 8 bpp: the PDEV's palette to the chip */

/* vcrdd_2d.c: the 2D engine. Sync before ANY CPU access to video memory. */
void  VcrDd2dInit(VCR_PDEV *pd);
void  VcrDd2dTerm(VCR_PDEV *pd);
void  VcrDd2dSync(VCR_PDEV *pd);
BOOL  VcrDdRoom(VCR_PDEV *pd, ULONG n);   /* n free PCI FIFO slots, bounded */
/* the same for the 3D emitters (vcrdd_3d.c) alone: VcrDdRoom's loop, read for
 * read, with Diag\\D3DFastSetup bit 1 clear; with it, n entries out of the
 * credit, a status read only when it has run out (include/vcr_fifocredit.h).
 * VcrDdRoom - any other writer - drops the credit */
BOOL  VcrDd3dRoom(VCR_PDEV *pd, ULONG n);
BOOL  VcrDd2dCopy(VCR_PDEV *pd, ULONG dst_off, LONG dst_stride, ULONG src_off, LONG src_stride,
                  ULONG bytespp, LONG sx, LONG sy, LONG dx, LONG dy, LONG w, LONG h,
                  ULONG ckey, ULONG ck_lo, ULONG ck_hi);
BOOL  VcrDd2dFill(VCR_PDEV *pd, ULONG dst_off, LONG dst_stride, ULONG bytespp, LONG x, LONG y,
                  LONG w, LONG h, ULONG color);
BOOL  VcrDd2dPatFill(VCR_PDEV *pd, ULONG dst_off, LONG dst_stride, ULONG bytespp, LONG x, LONG y,
                     LONG w, LONG h, ULONG pat0, ULONG pat1, ULONG fore, ULONG back, ULONG rop3,
                     BOOL transparent, ULONG patx, ULONG paty);
/* monochrome expansion (text): one per run of glyphs in one colour. Begin
 * points the engine at the surface; each Glyph is a host-to-screen blit of
 * one clipped glyph part (vcr_text.h), its data counted against the free PCI
 * FIFO slots the last status read reported (credit), every wait bounded. */
typedef struct VCR_MONO {
    VCR_PDEV   *pd;
    ULONG       xskip;              /* pixels between the 16-byte base and the surface */
    ULONG       credit;             /* FIFO slots known free */
} VCR_MONO;
BOOL  VcrDd2dMonoBegin(VCR_PDEV *pd, VCR_MONO *m, ULONG dst_off, LONG dst_stride, ULONG bytespp,
                       ULONG color);
BOOL  VcrDd2dMonoGlyph(VCR_MONO *m, const BYTE *bits, ULONG cx, const vcr_glyph_part *p);
/* the 3D state a Glide session leaves on chip 0, cleared when its owner gives
 * the chip back (VSA-100, Diag\\Reset3D = 1; vcr_3dseq.h) - only on an idle
 * chip with Glide's command FIFO off, bounded like the rest. Returns
 * VCR_R3D_*; *detail is logged with it. */
ULONG VcrDdGlideReset3d(VCR_PDEV *pd, ULONG *detail);
/* the stale command FIFO guard (G01, vcrdd_2d.c; the decision and the
 * VCR_FG_* codes are include/vcr_fifoguard.h). VcrDdFifoGuard asks at a
 * VCR_FG_AT_* site and answers VCR_FG_*: unarmed (pd->fifo_guard 0) it
 * returns VCR_FG_NOTHING as its FIRST statement, before any register read;
 * armed, two reads (chip 0's cmdFifo0/1 baseSize) and, only with one of
 * them on, the miniport's IOCTL_VCR_FIFO_GUARD - or, with both off and
 * pd->fg_tell set, one QUERY that ends the miniport's give-up (review
 * round 2). VcrDdEngineWasReset forgets
 * what the PDEV knew about a chip whose engine was reset (the fog table, a
 * queued operation; the PCI FIFO's free count is learned again when the
 * chip is idle) and moves g_vcr_eng_resets, which every Direct3D context
 * compares before it trusts the state it sent. VcrDdFifoEscape answers
 * VCR_ESC_FIFO; VcrDdFifoAnswer names a VCR_FG_* answer for a log line. */
ULONG VcrDdFifoGuard(VCR_PDEV *pd, ULONG where);
void  VcrDdEngineWasReset(VCR_PDEV *pd, ULONG idle);
ULONG VcrDdFifoEscape(VCR_PDEV *pd, ULONG cjIn, PVOID pvIn, ULONG cjOut, PVOID pvOut);
const char *VcrDdFifoAnswer(ULONG r);
extern ULONG g_vcr_eng_resets;

/* vcrdd_cmdfifo.c: the Direct3D HAL's own command FIFO (Diag\\D3DCmdFifo,
 * design G47, include/vcr_cmdfifo.h). Off (pd->cf.on 0, the default) nothing
 * here is reached: every hook tests cf.on or cf.armed first.
 *   VcrDdCfInit      VcrDd2dInit: the switch for this PDEV, logged once
 *   VcrDdCfWant      the first 3D write of a prepare (VcrDd3dTarget): arm if
 *                    not armed - TRUE = the ring is ours and staging is on
 *   VcrDdCfStage     vcrdd_3d.c w3() while staging: one register write collected
 *   VcrDdCfStageRoom VcrDd3dRoom while staging: room for n writes in the stage
 *   VcrDdCfBegin/End a packet of ndw dwords straight into the ring (the staged
 *                    writes go out first): Begin answers where, NULL = failed
 *   VcrDdCfFlush     the end of DrawPrimitives2/Clear2: the staged writes out,
 *                    a fence (bit 4: a drain)
 *   VcrDdCfDrain     VcrDd2dSync while armed: the chip has fetched and done
 *                    everything; the ring stays armed
 *   VcrDdCfDisarm    drain, then cmdFifo0 off - before any direct register write
 *   VcrDdQuiesce     disarm if armed, then VcrDd2dSync
 *   VcrDdCfIdle      VcrDdQuiesce, then the counters (515 what 6-8) if new
 *   VcrDdCfSliRefresh the SLI/AA chip count again from the miniport */
void  VcrDdCfInit(VCR_PDEV *pd, ULONG word, ULONG device, ULONG sli_chips);
BOOL  VcrDdCfWant(VCR_PDEV *pd);
void  VcrDdCfStage(VCR_PDEV *pd, ULONG off, ULONG v);
BOOL  VcrDdCfStageRoom(VCR_PDEV *pd, ULONG n);
volatile vcr_u32 *VcrDdCfBegin(VCR_PDEV *pd, ULONG ndw);
void  VcrDdCfEnd(VCR_PDEV *pd, ULONG ndw);
void  VcrDdCfFlush(VCR_PDEV *pd);
BOOL  VcrDdCfDrain(VCR_PDEV *pd);
BOOL  VcrDdCfDisarm(VCR_PDEV *pd, ULONG why);
void  VcrDdQuiesce(VCR_PDEV *pd, ULONG why);
void  VcrDdCfIdle(VCR_PDEV *pd, ULONG why);
void  VcrDdCfSliRefresh(VCR_PDEV *pd);

/* vcrdd_ddraw.c (with the public DDK's DirectDraw headers) */
#ifdef VCR_HAVE_DDI
BOOL APIENTRY DrvGetDirectDrawInfo(DHPDEV dhpdev, DD_HALINFO *hal, DWORD *nheaps,
                                   VIDEOMEMORY *vm, DWORD *nfourcc, DWORD *fourcc);
BOOL APIENTRY DrvEnableDirectDraw(DHPDEV dhpdev, DD_CALLBACKS *cb, DD_SURFACECALLBACKS *scb,
                                  DD_PALETTECALLBACKS *pcb);
VOID APIENTRY DrvDisableDirectDraw(DHPDEV dhpdev);
void  VcrDdFlipStatsLog(VCR_PDEV *pd);  /* the flip counters, if anything is new */
void  VcrDdFlipLocalGone(VCR_PDEV *pd); /* DestroyDDLocal: the counters, if the flips were this process's */
void  VcrDdFlipWaitTarget(VCR_PDEV *pd, ULONG off); /* D3DSafe bit 4: wait while `off` is the pending flip's old front */
/* D3DFeat bit 1: the profile counters' report for the window so far (if it
 * holds a frame), then no window until the next accepted flip */
void  VcrDdProfLog(VCR_PDEV *pd, const char *at);

/* vcrdd_trt.c: tiled render targets through private shadows (Diag\\D3DFeat
 * bit 0, include/vcr_tiledrt.h). VcrDdTrtShadow: the tiled shadow the 3D
 * engine draws into instead of surface s (made on first use), FALSE = draw
 * it linear as before. VcrDdTrtUse: a use of the surface `s` (VCR_TRT_USE_*) -
 * first the copy it needs, when its block's shadow is still ITS (a stale
 * entry - the block now another surface's - is dropped, never copied). VcrDdTrtForget: the block is
 * destroyed. VcrDdTrtPdevGone: DirectDraw goes away (its heap with it).
 * VcrDdTrtCtxGone: a context ends - every shadow newer than its block is
 * resolved, so DirectDraw's own memory holds the last image. */
BOOL  VcrDdTrtShadow(VCR_PDEV *pd, PDD_SURFACE_LOCAL s, ULONG bytespp, ULONG is_z,
                     ULONG *shadow, ULONG *tiles);
void  VcrDdTrtUse(VCR_PDEV *pd, PDD_SURFACE_LOCAL s, ULONG use);
void  VcrDdTrtForget(VCR_PDEV *pd, ULONG off);
void  VcrDdTrtPdevGone(VCR_PDEV *pd);
void  VcrDdTrtCtxGone(VCR_PDEV *pd, ULONG ctx);
/* vcrdd_2d.c: one 2D copy between a linear block and a tiled shadow, the
 * whole w x h, either way (to_linear: the resolve) */
BOOL  VcrDd2dCopyTiled(VCR_PDEV *pd, int to_linear, ULONG lin_off, LONG lin_pitch,
                       ULONG tiled_off, ULONG tiles, ULONG bytespp, LONG w, LONG h);
DWORD APIENTRY DdGetDriverInfo(PDD_GETDRIVERINFODATA p);
/* vcrdd_d3d.c: the Direct3D half of the HAL */
void  VcrDdD3dHalInfo(VCR_PDEV *pd, DD_HALINFO *hal);
int   VcrDdD3dDriverInfo(VCR_PDEV *pd, PDD_GETDRIVERINFODATA p);
void  VcrDdD3dSurfaceGone(PDD_SURFACE_LOCAL s);
int   VcrDdD3dCreateMipChain(VCR_PDEV *pd, PDD_CREATESURFACEDATA p);
int   VcrDdD3dFreeMipChain(VCR_PDEV *pd, PDD_SURFACE_LOCAL s);
void  VcrDdD3dTexWritten(PDD_SURFACE_LOCAL s);
/* the VSA-100 texture path (Diag\\D3DBigTex): the FOURCC codes DirectDraw
 * lists (count; codes filled when non-NULL), the placement of a compressed
 * texture DirectDraw allocates, and whether a surface is one */
ULONG VcrDdD3dFourCC(VCR_PDEV *pd, DWORD *codes);
int   VcrDdD3dCreateTexSurface(VCR_PDEV *pd, PDD_CREATESURFACEDATA p);
int   VcrDdD3dIsFourCC(PDD_SURFACE_LOCAL s);
#endif

/* vcrdd_punt.c: the hooked drawing calls */
#define VCRDD_HOOKS (HOOK_BITBLT | HOOK_COPYBITS | HOOK_TEXTOUT | HOOK_STROKEPATH | \
                     HOOK_FILLPATH | HOOK_LINETO | HOOK_STRETCHBLT | HOOK_STRETCHBLTROP | \
                     HOOK_ALPHABLEND | HOOK_GRADIENTFILL | HOOK_TRANSPARENTBLT)
BOOL APIENTRY DrvBitBlt(SURFOBJ *, SURFOBJ *, SURFOBJ *, CLIPOBJ *, XLATEOBJ *, RECTL *,
                        POINTL *, POINTL *, BRUSHOBJ *, POINTL *, ROP4);
BOOL APIENTRY DrvCopyBits(SURFOBJ *, SURFOBJ *, CLIPOBJ *, XLATEOBJ *, RECTL *, POINTL *);
BOOL APIENTRY DrvTextOut(SURFOBJ *, STROBJ *, FONTOBJ *, CLIPOBJ *, RECTL *, RECTL *,
                         BRUSHOBJ *, BRUSHOBJ *, POINTL *, MIX);
BOOL APIENTRY DrvStrokePath(SURFOBJ *, PATHOBJ *, CLIPOBJ *, XFORMOBJ *, BRUSHOBJ *, POINTL *,
                            LINEATTRS *, MIX);
BOOL APIENTRY DrvFillPath(SURFOBJ *, PATHOBJ *, CLIPOBJ *, BRUSHOBJ *, POINTL *, MIX, FLONG);
BOOL APIENTRY DrvLineTo(SURFOBJ *, CLIPOBJ *, BRUSHOBJ *, LONG, LONG, LONG, LONG, RECTL *, MIX);
BOOL APIENTRY DrvStretchBlt(SURFOBJ *, SURFOBJ *, SURFOBJ *, CLIPOBJ *, XLATEOBJ *,
                            COLORADJUSTMENT *, POINTL *, RECTL *, RECTL *, POINTL *, ULONG);
BOOL APIENTRY DrvStretchBltROP(SURFOBJ *, SURFOBJ *, SURFOBJ *, CLIPOBJ *, XLATEOBJ *,
                               COLORADJUSTMENT *, POINTL *, RECTL *, RECTL *, POINTL *, ULONG,
                               BRUSHOBJ *, DWORD);
BOOL APIENTRY DrvAlphaBlend(SURFOBJ *, SURFOBJ *, CLIPOBJ *, XLATEOBJ *, RECTL *, RECTL *,
                            BLENDOBJ *);
BOOL APIENTRY DrvGradientFill(SURFOBJ *, CLIPOBJ *, XLATEOBJ *, TRIVERTEX *, ULONG, PVOID,
                              ULONG, RECTL *, POINTL *, ULONG);
BOOL APIENTRY DrvTransparentBlt(SURFOBJ *, SURFOBJ *, CLIPOBJ *, XLATEOBJ *, RECTL *, RECTL *,
                                ULONG, ULONG);

/* vcrdd_pointer.c */
ULONG APIENTRY DrvSetPointerShape(SURFOBJ *pso, SURFOBJ *psoMask, SURFOBJ *psoColor,
                                  XLATEOBJ *pxlo, LONG xHot, LONG yHot, LONG x, LONG y,
                                  RECTL *prcl, FLONG fl);
VOID APIENTRY DrvMovePointer(SURFOBJ *pso, LONG x, LONG y, RECTL *prcl);
void  VcrDdPointerProbe(VCR_PDEV *pd);

/* vcrdd_escape.c */
ULONG APIENTRY DrvEscape(SURFOBJ *pso, ULONG iEsc, ULONG cjIn, PVOID pvIn,
                         ULONG cjOut, PVOID pvOut);

/* vcrdd_lab.c: the tiled buffer lab - MEASUREMENT ONLY (include/vcr_ioctl.h
 * VCR_LAB_*, include/vcr_tiled.h). g_vcr_lab is 0 when the DLL loads and is
 * set only by VCR_ESC_LAB (vcrctl lab set <hex>), and armed only while no
 * Direct3D context is open (VcrDdD3dContexts) and no Glide program holds the
 * board; RAM only, so a reboot clears it. Every hook tests it first and does
 * nothing at 0. VcrDdLabTarget decides a target target_of accepted (its
 * stride words, 0 = linear; rt_texture: the colour target is a texture, never
 * tiled; z_alloc: the Z surface's own bytes) and logs it once per context
 * (ctx: its handle, 1-based): lab[] is the context's own record (lab[0] the
 * lab generation it belongs to, lab[1] how many, then colour/aux offset
 * pairs). VcrDdLabCpu warns about a Lock / Blt / depth fill (VCR_LABW_*)
 * over a buffer the lab made tiled; uniform: a fill of one value over every
 * byte it names. VcrDdLabForget: a surface based at `off` was destroyed. */
struct vcr3d_target;
extern ULONG g_vcr_lab;
extern ULONG g_vcr_lab_writes;         /* target writes VcrDd3dTarget made with a tiled word */
ULONG VcrDdLabEscape(VCR_PDEV *pd, ULONG cjIn, PVOID pvIn, ULONG cjOut, PVOID pvOut);
void  VcrDdLabTarget(VCR_PDEV *pd, struct vcr3d_target *t, ULONG rt_texture, ULONG z_alloc,
                     ULONG ctx, ULONG *lab, ULONG nlab);
void  VcrDdLabCpu(VCR_PDEV *pd, ULONG kind, ULONG off, ULONG bytes, ULONG uniform);
void  VcrDdLabForget(VCR_PDEV *pd, ULONG off);
#ifdef VCR_HAVE_DDI
ULONG VcrDdD3dContexts(void);          /* vcrdd_d3d.c: Direct3D contexts open now, any PDEV */
#endif

#endif /* VCRDD_H */
