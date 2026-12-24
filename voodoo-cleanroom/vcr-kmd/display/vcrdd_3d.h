/*
 * vcrdd_3d.h - the 3D engine interface between the Direct3D HAL
 * (vcrdd_d3d.c, integer only) and the register writer (vcrdd_3d.c, FPU).
 *
 * vcr3d_draw carries floats: the HAL never reads or writes its float fields
 * itself (it is compiled -mgeneral-regs-only) - VcrDd3dDrawInit and
 * VcrDd3dTexScale fill them, inside the HAL's EngSaveFloatingPointState bracket.
 */
#ifndef VCRDD_3D_H
#define VCRDD_3D_H

#include "../include/vcr_3dregs.h"
#include "../include/vcr_rtfmt.h"

/* OFFSET 0 IS A PLACE, NOT "NONE": the DirectDraw heap starts at video-memory
 * offset 0 whenever the desktop sits at the top (vcrdd_ddraw.c heap_range -
 * the .124 and 86Box layout). What happens to the block there is NOT that a
 * surface lives in it: HeapVidMemAllocAligned returns 0 for a failed
 * allocation, so the caller that is handed offset 0 reads it as "no memory"
 * and the block is lost until the next mode set (include/vcr_ddheap.h; ddlab
 * vidmem on .124: 120 of 121 slots, the one at 0 missing). With
 * Diag\DdHeapFloor = 1 the heap starts a page up and nothing can be placed
 * there. The rule stands regardless - a surface some other path does put at
 * 0 must still be drawn with: whether a target / a Z exists is fmt / z_on,
 * never a zero test on an offset. (Reconciled 2026-09-28: this comment used
 * to say the first surface after a mode set "can be there".) */
typedef struct vcr3d_target {
    ULONG rt_off, rt_pitch;         /* colour buffer: offset in video memory, bytes/row */
    ULONG z_off, z_pitch;           /* depth buffer: offset (may be 0), bytes/row */
    ULONG z_on;                     /* a Z the target accepted: test, write and clear depth */
    ULONG width, height;
    ULONG fmt;                      /* VCR_RT_16 / VCR_RT_32 (vcr_rtfmt.h; 32: VSA-100 only);
                                     * 0: no target - nothing is drawn */
    ULONG col_word, aux_word;       /* the tiled buffer lab's stride words (vcrdd_lab.c,
                                     * vcr_tiled.h); 0 = linear, the proven write - always,
                                     * unless an operator armed the lab */
} vcr3d_target;

typedef struct vcr3d_regs {
    ULONG fbzColorPath, fbzMode, alphaMode, fogMode, fogColor, c0, c1;
    ULONG fog_table[4];             /* VCR_FOG_* mode, start, end, density (float bits) */
    ULONG setupMode;
    ULONG textured;
    ULONG textureMode, tLOD, texBaseAddr;           /* TMU0 */
    ULONG textured1;                                /* two stages: TMU1 samples stage 0 */
    ULONG textureMode1, tLOD1, texBaseAddr1;        /* TMU1 */
} vcr3d_regs;

typedef struct vcr3d_draw {
    ULONG textured;
    ULONG diff_off;                 /* byte offset of the diffuse colour in a vertex (0: none) */
    ULONG tex_off;                  /* byte offset of TMU0's texture coordinates */
    ULONG textured1;                /* TMU1 in use (two stages) */
    ULONG tex1_off;                 /* byte offset of TMU1's texture coordinates */
    ULONG spec_off;                 /* byte offset of the specular colour (0: none) */
    ULONG fog_vertex;               /* Wfbi carries the fog factor (specular alpha) */
    /* what a vertex carries (vcrdd_d3d.c vtx_plan, include/vcr_vtxplan.h;
     * Diag\\D3DFastSetup bits 0 and 4) - set with every state send, so they
     * always match the sSetupMode the chip was given. Integer, written by the
     * HAL and only read by the FPU file, like every ULONG here */
    ULONG sm;                       /* sSetupMode [7:0]: the parameters the builder sends */
    ULONG packed;                   /* the colour as one sARGB, not four floats */
    float s_scale, t_scale;         /* u, v (0..1) -> S, T (the wider side spans 256) */
    float s_scale1, t_scale1;       /* the same for TMU1 */
    float xy_bias;                  /* added to x and y: the pixel-centre convention */
    float z_scale;                  /* D3D z (0..1) -> sVz: 65535 at 16 bpp, 2^24-1 at 32 */
} vcr3d_draw;

#define VCR3D_CLEAR_COLOR   1
#define VCR3D_CLEAR_Z       2

BOOL VcrDd3dTarget(VCR_PDEV *pd, const vcr3d_target *t);
BOOL VcrDd3dState(VCR_PDEV *pd, const vcr3d_regs *r);
BOOL VcrDd3dClear(VCR_PDEV *pd, const vcr3d_target *t, ULONG what, ULONG argb, ULONG zbits,
                  const RECTL *rc, ULONG n);
BOOL VcrDd3dTriangle(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b,
                     const UCHAR *c);
/* G49 parts A and B (Diag\D3DFastSetup bits 2 and 3, design 4.2): the strip
 * and fan emitter. StripStart writes VcrDd3dTriangle's sequence - a vertex and
 * sBeginTriCMD, then two with sDrawTriCMD - StripNext one vertex and
 * sDrawTriCMD; smode != VCR3D_NO_MODE writes sSetupMode = smode before the
 * first vertex, in the same reservation. The same builder (vertex_seq) and
 * transport (emit) as VcrDd3dTriangle. The S/W guard: a vertex whose S/W or
 * T/W passes 256 (vcr_3dstrip.h vcr_strip_big) is BIG - StripStart still
 * draws, and says so; StripNext writes NOTHING and answers RESTART.
 * VCR_FS_NOGUARD (test only) turns the guard off. SetupMode is the fan bit's
 * put-back: sSetupMode alone. Direct writes only - never with the command
 * FIFO on (the walker refuses there) */
#define VCR3D_NO_MODE       0xffffffffu
#define VCR3D_ST_FAIL       0u      /* a write never got room: the engine was given up */
#define VCR3D_ST_OK         1u
#define VCR3D_ST_BIG        2u      /* drawn; a vertex passed the guard: no continuation from here */
#define VCR3D_ST_RESTART    3u      /* nothing written: the new vertex passes the guard - a START instead */
ULONG VcrDd3dStripStart(VCR_PDEV *pd, const vcr3d_draw *d, ULONG smode, const UCHAR *a,
                        const UCHAR *b, const UCHAR *c);
ULONG VcrDd3dStripNext(VCR_PDEV *pd, const vcr3d_draw *d, ULONG smode, const UCHAR *v);
/* part B's tie rule: the sVy word the builder writes for vertex v (its IEEE
 * bits; computed here, the FPU file - the walk runs inside the FP bracket) */
ULONG VcrDd3dStripY(const vcr3d_draw *d, const UCHAR *v);
BOOL VcrDd3dSetupMode(VCR_PDEV *pd, ULONG smode);
void VcrDd3dTexScale(vcr3d_draw *d, ULONG w, ULONG h);
BOOL VcrDd3dTexFlush(VCR_PDEV *pd, ULONG base, ULONG addr);
void VcrDd3dTexScale1(vcr3d_draw *d, ULONG w, ULONG h);
void VcrDd3dDrawInit(vcr3d_draw *d, const vcr3d_target *t);
void VcrDd3dDrawTarget(vcr3d_draw *d, const vcr3d_target *t);
/* the Direct3D baseline (G03, Diag\\D3DSafe bit 1; vcrdd_d3d.c baseline()
 * decides when): vcr_3dseq.h's 22 writes, bounded like every write here -
 * FALSE when the PCI FIFO never made room (VcrDdRoom gave up). And its
 * log-only residue read: a sync, then the six R/W registers into v[0..5]
 * (renderMode, fbzMode, stencilMode, stencilOp, clipLeftRight1,
 * clipBottomTop1) - FALSE, and nothing read, when the sync failed */
BOOL VcrDd3dBaseline(VCR_PDEV *pd);
BOOL VcrDd3dResidue(VCR_PDEV *pd, ULONG *v);

#endif /* VCRDD_3D_H */
