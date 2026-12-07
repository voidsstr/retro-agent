/*
 * vcr_vtxplan.h - which triangle-setup parameters a Direct3D vertex carries,
 * and in which registers (Diag\D3DFastSetup bits 0 and 4: design
 * evidence/d3dplan_1112/designs/G58.md parts A and B). Off unless armed.
 *
 * ONE OWNER for the sSetupMode parameter bits VcrDd3dState writes and the
 * payload the vertex builder sends (display/vcrdd_3d.c vertex_seq): the
 * setup unit sets up exactly the parameters its sSetupMode names and keeps
 * the previous value of the rest ("otherwise the value is not passed down to
 * the triangle", Napalm spec 8.59), so the two must never disagree.
 * display/vcrdd_d3d.c prepare() decides here once per state send (vtx_plan)
 * and the builder writes what d->sm says, in vcr_vtx_layout's order.
 *
 * Part A, VCR_FS_PACKED: the diffuse colour as ONE sARGB write (0x26c, offsetof
 * over the GPL h3 and h5 h3regs.h SstRegs alike) instead of four floats to
 * sRed..sAlpha (0x270-0x27c). sARGB's layout - 31:24 A, 23:16 R, 15:8 G, 7:0 B
 * (spec 8.61) - is D3DCOLOR's own, so the raw dword is the value, as 3dfx's
 * own NT V5 HAL sends it (D6TRI2I.C SETPD ghw0->sARGB). sARGB reaches the FBI
 * AND the TMUs (spec register table, "FBI+TREX"); sRed..sAlpha reach the FBI
 * only. Already run through this HAL on .124: battery vcrkmd-v5-2 (packed,
 * 2026-09-26 12:12) and v5-3 (floats, 11 minutes later) failed the same two
 * checks with byte-identical values and passed the same 34 - the fault was
 * the missing PARMADJUST (d716d6f), not the transport.
 *
 * Part B, VCR_FS_W1SHARE: a two-stage vertex sends no sOow1 and sSetupMode W1
 * is clear; TMU1 then takes W from W0 - the spec's packet-3 words "W0 Tmu 0 &
 * Tmu1 W" / "W1 Tmu 1 W" and register table "sWtmu0: TREX0 & TREX1 W". In
 * this HAL sOow1 was always the same rhw as sOow0 (both stages are
 * perspective-divided by the vertex's one rhw), and 3dfx's NT V5 HAL never
 * sets SST_SETUP_W1 (D6TRI2I.C, D6DP2.C, D6MT.C). Unproven on our direct
 * register path; d3dprobe's two-stage checks draw rhw = 1, so a stale W1 would
 * pass them - only a perspective-textured two-stage surface tells (design G58
 * section 5, tex2persp).
 *
 * Writes per triangle, the command included (vcr_vtx_words + 1, three times):
 *                        untextured  1 stage  2 stages
 *     off (the proven)       27         36       45
 *     0x01 packed            18         27       36
 *     0x11 + W1 from W0      18         27       33
 *
 * Integer only and Win32-free: tests/native/test_vcr_kmd_vtxplan.c compiles
 * this header and pins today's payload register for register.
 */
#ifndef VCR_VTXPLAN_H
#define VCR_VTXPLAN_H

#include "vcr_3dregs.h"
#include "vcr_ioctl.h"          /* VCR_FS_*: Diag\D3DFastSetup's bits (the M0.1 table) */

#define VCR_SM_PARAMS       0xffu   /* sSetupMode [7:0], the parameters; [19:16] (fan, cull) stay the caller's */
#define VCR_VTX_WORDS_MAX   14u     /* X Y, R G B A, Z, Wfbi, W0 S0 T0, W1 S1 T1 */
#define VCR_VTX_SEQ_MAX     (VCR_VTX_WORDS_MAX + 1u)    /* and the sBeginTriCMD/sDrawTriCMD after it */

/* what the draw's state says about its W - prepare() fills them. Extend in the
 * SAME commit as anything that adds a reader of a parameter */
typedef struct vcr_vtx_facts {
    unsigned wfbi_is_rhw;   /* the Wfbi sent IS the vertex's rhw: no vertex-fog ramp (vcr_fog.h).
                             * Read by no rule yet: it is G58's fallback should TMU1 prove to
                             * take Wb, not W0, with vertex fog (G58 open question U3) */
    unsigned tmu_own_w;     /* a TMU needs a W of its own (projected textures, G92): never share */
} vcr_vtx_facts;

/* compute_regs' sSetupMode -> what this draw really sets up. With no bit of
 * `fast` (the PDEV's armed VCR_FS_* bits) it returns its input: the proven
 * parameters */
static __inline unsigned vcr_vtx_setup(unsigned sm, unsigned fast, const vcr_vtx_facts *f)
{
    unsigned p = sm & VCR_SM_PARAMS, rest = sm & ~VCR_SM_PARAMS;
    if ((fast & VCR_FS_W1SHARE) && (p & SM_W1) && (p & SM_W0) && !f->tmu_own_w)
        p &= ~SM_W1;                                    /* TMU1 takes W0 */
    return rest | p;
}

/* the registers one vertex carries for sSetupMode `sm`, in the order the
 * setup unit takes them (sVx .. sTow1 ascend; packet 3's word order, spec
 * 13.1.6), without its command. The colour is sARGB when packed, else the
 * channels the parameter bits name as floats. Returns the count */
static __inline unsigned vcr_vtx_layout(unsigned sm, unsigned packed, unsigned *reg)
{
    unsigned n = 0;
    reg[n++] = V3D_SVX;
    reg[n++] = V3D_SVY;
    if (packed) {
        if (sm & (SM_RGB | SM_A))
            reg[n++] = V3D_SARGB;
    } else {
        if (sm & SM_RGB) {
            reg[n++] = V3D_SRED;
            reg[n++] = V3D_SGREEN;
            reg[n++] = V3D_SBLUE;
        }
        if (sm & SM_A)
            reg[n++] = V3D_SALPHA;
    }
    if (sm & SM_Z)
        reg[n++] = V3D_SVZ;
    if (sm & SM_WFBI)
        reg[n++] = V3D_SOOWFBI;
    if (sm & SM_W0)
        reg[n++] = V3D_SOOW0;
    if (sm & SM_ST0) {
        reg[n++] = V3D_SSOW0;
        reg[n++] = V3D_STOW0;
    }
    if (sm & SM_W1)
        reg[n++] = V3D_SOOW1;
    if (sm & SM_ST1) {
        reg[n++] = V3D_SSOW1;
        reg[n++] = V3D_STOW1;
    }
    return n;
}

/* the dwords one vertex carries, without its command: 8/11/14 for 0/1/2
 * stages on the proven path - VcrDdRoom's 9/12/15 less the command */
static __inline unsigned vcr_vtx_words(unsigned sm, unsigned packed)
{
    unsigned reg[VCR_VTX_WORDS_MAX];
    return vcr_vtx_layout(sm, packed, reg);
}

#endif /* VCR_VTXPLAN_H */
