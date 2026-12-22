/*
 * vcr_cmdfifo.h - the Direct3D HAL's own command FIFO (Diag\D3DCmdFifo, design
 * evidence/d3dplan_1112/designs/G47.md, phase 1a). Off unless armed; NOT yet
 * run on silicon.
 *
 * WHY. The HAL wrote every 3D register as an uncached PCI write into chip 0's
 * 31-entry PCI FIFO, with a status read whenever the FIFO might be short: a
 * System Shock 2 frame took 29.8 ms on .124, ~16 ms of it in that transport
 * (~43,000 uncached writes a frame), and the UT2003 flyby ran at 9.4 fps.
 * cmdFifo0 lets the chip FETCH its commands from video memory instead: the
 * CPU stores packets into a ring through the write-combined frame buffer
 * mapping and reads the chip's read pointer only when the ring is short.
 *
 * THE RING. [0x18000, 0x117000) of video memory - the window our h5 Glide
 * programs on .124 (Glide GPL minihwc.c hwcInitFifo: a 96 KB pad below for
 * VGA, MAXFIFOSIZE_16MB = 255 pages), never live at the same time as Glide's:
 * the HAL disarms before every hand-over (display/vcrdd_cmdfifo.c). The
 * DirectDraw heap starts at VCR_CF_HEAP_FLOOR while the switch is on, so no
 * surface can sit inside the ring (include/vcr_ddheap.h; == the miniport's
 * caps.fb_reserved, vcrmp_hw.c).
 *
 * THE PROTOCOL - facts, from the Napalm spec section 13 and the GPL Glide
 * sources (h3regs.h SstCRegs, h3defs.h, fxcmd.h, fifo.c), cross-checked
 * against 86Box's emulation (vid_voodoo_fifo.c, vid_voodoo_banshee.c):
 *  - the CMDAGP block sits at BAR0 + 0x80000; cmdFifo0 at +0x20: baseAddrL
 *    0x80020 (base >> 12), baseSize 0x80024 ([7:0] pages - 1, bit 8 enable,
 *    bit 9 AGP, bit 10 disable hole counting), bump 0x80028, readPtrL
 *    0x8002c, readPtrH 0x80030, aMin 0x80034, aMax 0x8003c, depth 0x80044,
 *    holeCount 0x80048; cmdFifo1 at +0x30 (its baseSize 0x80054);
 *    cmdFifoThresh 0x80080;
 *  - hole counting ON (bit 10 clear), not AGP: the chip fetches every dword
 *    once all the dwords below it were written, so write-combined stores may
 *    arrive in any order inside a fence window;
 *  - packet 1 (register writes): [31:16] count, [15] increment, [14:3] the
 *    register base (bit 11 of it 2D, [10:8] the chip field, [7:0] the
 *    register number), [2:0] = 1. A 3D register offset as this HAL spells it
 *    (chip field in bits 13:10, register in 9:2) is therefore off << 1;
 *  - packet 3 (triangles): [31:29] pad words, [28] packed colour, [25:22]
 *    sSetupMode [19:16] (strip/fan, cull, cull sign, no ping-pong), [17:10]
 *    the parameter mask = sSetupMode [7:0], [9:6] vertices (1..15), [5:3]
 *    the command code (000: B D D, B D D - independent triangles), [2:0] = 3.
 *    The spec text says "bits 27:10" carry sSetupMode; GL5's fxcmd.h
 *    (SSTCP_PKT3_*) and 86Box's decoder put sSetupMode [19:16] at header
 *    [25:22] - the shift used here. A header built as setupMode << 10 puts the
 *    cull bits into bit 28 (packed colour) and desynchronises the stream;
 *    the native test rejects that value (0x1800fcc3) by name;
 *    the vertex words: X Y, then [packed ARGB | R G B, A], Z, Wb, W0, S0 T0,
 *    W1, S1 T1 - the parameters the mask names, in vcr_vtx_layout's order;
 *  - packet 0 code 3 (JMP to local memory): (address << 4) | 0x18. The
 *    writer never lets the chip wrap by itself: before the end of the ring
 *    (END_ADJUST bytes left for this jump) it stores a JMP to the base,
 *    fenced on both sides (fifo.c _grCommandTransportMakeRoom).
 *
 * THE ROOM MODEL is Glide's (fifo.c), reimplemented: room_end is what may
 * be written before the jump has to go in, room_read what may be written
 * before the chip's read pointer (less 4 bytes: never onto it). A request
 * asks only whether n bytes fit - no register read; when they do not, the
 * transport polls the read pointer and credits what the chip consumed. The
 * ring advances by exactly what was written. A request over VCR_CF_MAX_REQ is
 * refused before anything is touched, so the vendor's endless "make room"
 * loop (a request larger than the ring) cannot happen here.
 *
 * Integer only, C89 style, Win32-free: the display DLL (-mgeneral-regs-only),
 * the x87 object vcrdd_3d.c and tests/native/test_vcr_kmd_cmdfifo.c compile
 * this same file.
 */
#ifndef VCR_CMDFIFO_H
#define VCR_CMDFIFO_H

#include "vcr_types.h"
#include "vcr_ioctl.h"      /* VCR_D3DCMDFIFO_*: Diag\D3DCmdFifo's bits (the M0.1 table) */
#include "vcr_3dseq.h"      /* vcr_regw, VCR_CMDFIFO_EN, VCR_IDLE_READS */
#include "vcr_fifoguard.h"  /* VCR_CMD_*(n), vcr_fifo_on: G01's view of the same block */

/* ---- geometry ----------------------------------------------------------------------- */
#define VCR_CF_BASE         0x18000u      /* Glide's: a 96 KB pad below, minihwc.c */
#define VCR_CF_SIZE         0xff000u      /* MAXFIFOSIZE_16MB: 255 pages */
#define VCR_CF_HEAP_FLOOR   0x118000u     /* the DirectDraw heap's floor with the switch on;
                                           * == the miniport's caps.fb_reserved */
#define VCR_CF_END_ADJUST   32u           /* FIFO_END_ADJUST: room kept at the end for the JMP */
#define VCR_CF_MARGIN       4u            /* never write onto the read pointer */
#define VCR_CF_FENCE_DW     0x10000u      /* a fence at least every 64K dwords (fifo.c) */
#define VCR_CF_MAX_REQ      4096u         /* bytes per request; one lap is 1,044,448 */
#define VCR_CF_THRESH       ((0xfu << 5) | 0x8u)    /* cmdFifoThresh: Glide, not a Banshee */
#define VCR_CF_THRESH_H3    ((0x9u << 5) | 0x2u)    /* ... and on a Banshee (minihwc.c) */
#define VCR_CF_SPIN_CAP     2000000u      /* register reads per wait = vcrdd_2d.c SPIN_CAP */
#define VCR_CF_DRAIN_CAP    (8u * VCR_CF_SPIN_CAP)  /* reads a drain's read-pointer wait may
                                                     * spend in all: vcr_cf_drain_budget */
#define VCR_CF_STAGE_MAX    64u           /* register writes collected before they are packed */
#define VCR_CF_PACK_MAX     (2u * VCR_CF_STAGE_MAX)    /* dwords: a header per write at worst */

/* the CMDAGP registers (BAR0 offsets): h3regs.h SstCRegs, computed */
#define VCR_CF_BASEADDR0    0x80020u
#define VCR_CF_BASESIZE0    0x80024u
#define VCR_CF_BUMP0        0x80028u
#define VCR_CF_READPTRL0    0x8002cu
#define VCR_CF_READPTRH0    0x80030u
#define VCR_CF_AMIN0        0x80034u
#define VCR_CF_AMAX0        0x8003cu
#define VCR_CF_DEPTH0       0x80044u
#define VCR_CF_HOLES0       0x80048u
#define VCR_CF_BASESIZE1    0x80054u      /* cmdFifo1 at +0x30 */
#define VCR_CF_THRESHREG    0x80080u      /* cmdFifoThresh */
/* one block, two spellings: G01's (vcr_fifoguard.h) and this one agree */
VCR_STATIC_ASSERT(cf_baseaddr0, VCR_CF_BASEADDR0 == VCR_CMD_BASEADDR(0));
VCR_STATIC_ASSERT(cf_basesize0, VCR_CF_BASESIZE0 == VCR_CMD_BASESIZE(0));
VCR_STATIC_ASSERT(cf_readptrl0, VCR_CF_READPTRL0 == VCR_CMD_READPTRL(0));
VCR_STATIC_ASSERT(cf_amin0, VCR_CF_AMIN0 == VCR_CMD_AMIN(0));
VCR_STATIC_ASSERT(cf_amax0, VCR_CF_AMAX0 == VCR_CMD_AMAX(0));
VCR_STATIC_ASSERT(cf_depth0, VCR_CF_DEPTH0 == VCR_CMD_DEPTH(0));
VCR_STATIC_ASSERT(cf_holes0, VCR_CF_HOLES0 == VCR_CMD_HOLES(0));
VCR_STATIC_ASSERT(cf_basesize1, VCR_CF_BASESIZE1 == VCR_CMD_BASESIZE(1));
/* the floor is Glide's texture start on a VSA-100 (minihwc.c: tramOffset =
 * the 96 KB pad + MAXFIFOSIZE_16MB): past the ring's last page, with the one
 * page Glide leaves unused in between */
VCR_STATIC_ASSERT(cf_floor, VCR_CF_HEAP_FLOOR == 96u * 1024u + VCR_CF_SIZE + 0x1000u &&
                            VCR_CF_BASE == 96u * 1024u &&
                            VCR_CF_HEAP_FLOOR >= VCR_CF_BASE + VCR_CF_SIZE);

#define VCR_CF_SIZE_BIT_AGP       (1u << 9)    /* SST_CMDFIFO_AGP: never set here */
#define VCR_CF_SIZE_BIT_NOHOLES   (1u << 10)   /* SST_CMDFIFO_DISABLE_HOLES: never set here */

/* ---- why an arm was refused (event 515 what 2; a bit each in refused_seen) ----------- */
enum {
    VCR_CF_R_OFF = 1,       /* the switch is off for this chip */
    VCR_CF_R_FAILED,        /* an earlier failure this PDEV: the direct path from there */
    VCR_CF_R_OWNER,         /* Glide holds the chip (exclusive_pid) */
    VCR_CF_R_SLI,           /* an SLI/AA session is live: a snooped ring would reach the slaves */
    VCR_CF_R_ENGINE,        /* the 2D engine was given up (g2d_ok 0) */
    VCR_CF_R_FOREIGN,       /* cmdFifo0 or cmdFifo1 is ON and not ours: G01's state, left alone */
    VCR_CF_R_BUSY,          /* not idle VCR_IDLE_READS reads in a row */
    VCR_CF_R_LAYOUT,        /* the desktop or the video memory does not leave the window free */
    VCR_CF_R_NMAX
};

/* ---- why the ring failed (event 515 what 3) -------------------------------------------- */
enum {
    VCR_CF_E_TOOBIG = 1,    /* a request over VCR_CF_MAX_REQ: refused before anything was written */
    VCR_CF_E_STALL,         /* the read pointer did not make room in VCR_CF_SPIN_CAP reads */
    VCR_CF_E_RANGE,         /* the read pointer read outside the ring, or unaligned */
    VCR_CF_E_PACK,          /* a register write no packet-1 header can carry */
    VCR_CF_E_VERIFY,        /* the arm read back other than it wrote: the ring never ran */
    VCR_CF_E_DRAIN,         /* a drain: the read pointer stood still VCR_CF_SPIN_CAP reads, or
                             * had not reached the write position in VCR_CF_DRAIN_CAP */
    VCR_CF_E_IDLE           /* a drain: the chip never read idle afterwards */
};

/* ---- why the ring was disarmed (counted per reason; never logged per disarm) ----------- */
enum {
    VCR_CF_D_DIRECT = 0,    /* a direct register writer (VcrDdRoom: 2D, Blt, the 3D reset) */
    VCR_CF_D_TEXFLUSH,      /* the texture-cache flush (phase 1a keeps it direct) */
    VCR_CF_D_ASSERT,        /* DrvAssertMode(FALSE) */
    VCR_CF_D_TERM,          /* VcrDd2dTerm: the register window goes away */
    VCR_CF_D_GLIDE,         /* a Glide hand-over (GETLINEARADDR, HWCSETEXCLUSIVE, SLI/AA, PCI) */
    VCR_CF_D_TOOL,          /* a harness escape (register, PCI, snapshot, reset, clock, FIFO) */
    VCR_CF_D_CTXGONE,       /* the PDEV's last Direct3D context went away */
    VCR_CF_D_TRT,           /* a tiled render target's resolve or unresolve copy (Diag\D3DFeat
                             * bit 0, vcrdd_trt.c copy(): the 2D engine, direct) - every
                             * fullscreen flip and every Lock of a tiled target that the 3D
                             * engine drew since, until the copies go through the ring (G47
                             * phase 1b). Appended: the reasons before it keep their numbers */
    VCR_CF_D_N
};

/* ---- counters (event 515 what 6-8, in this order: four a line) ------------------------- */
enum {
    VCR_CF_C_ARMS = 0, VCR_CF_C_DISARMS, VCR_CF_C_DRAINS, VCR_CF_C_WRAPS,
    VCR_CF_C_TRIS, VCR_CF_C_PACKETS, VCR_CF_C_KB, VCR_CF_C_POLLS,
    VCR_CF_C_REFUSALS, VCR_CF_C_FENCES, VCR_CF_C_STALLS, VCR_CF_C_FAILS,
    VCR_CF_NCOUNT
};

/* ---- the ten stores that start the ring --------------------------------------------- */

/* baseSize for a ring of `size` bytes: pages - 1, enabled, holes counted, not AGP */
static __inline vcr_u32 vcr_cf_basesize(vcr_u32 size)
{
    return ((size >> 12) - 1u) | VCR_CMDFIFO_EN;
}

/* the order Glide's hwcInitFifo writes them in (minihwc.c): the FIFO off
 * first, then the window, the read pointer at the base, aMin = aMax = base - 4
 * (nothing written yet), depth and holeCount 0, the threshold - and the
 * enable LAST, once every pointer is in place. `thresh`: VCR_CF_THRESH, or
 * VCR_CF_THRESH_H3 on a Banshee. Returns the count (10) */
static __inline unsigned vcr_cf_init_seq(vcr_u32 base, vcr_u32 size, vcr_u32 thresh, vcr_regw *w)
{
    unsigned n = 0;
    w[n].off = VCR_CF_BASESIZE0; w[n++].val = 0;
    w[n].off = VCR_CF_BASEADDR0; w[n++].val = base >> 12;
    w[n].off = VCR_CF_READPTRL0; w[n++].val = base;
    w[n].off = VCR_CF_READPTRH0; w[n++].val = 0;
    w[n].off = VCR_CF_AMIN0;     w[n++].val = base - 4u;
    w[n].off = VCR_CF_AMAX0;     w[n++].val = base - 4u;
    w[n].off = VCR_CF_DEPTH0;    w[n++].val = 0;
    w[n].off = VCR_CF_HOLES0;    w[n++].val = 0;
    w[n].off = VCR_CF_THRESHREG; w[n++].val = thresh;
    w[n].off = VCR_CF_BASESIZE0; w[n++].val = vcr_cf_basesize(size);
    return n;
}

/* the arm's read-back (Glide gsst.c: "Initial fifo state is incorrect"):
 * the read pointer at the base, nothing queued, the size and enable we wrote */
static __inline unsigned vcr_cf_init_ok(vcr_u32 readptrl, vcr_u32 depth, vcr_u32 basesize,
                                        vcr_u32 base, vcr_u32 size)
{
    return readptrl == base && depth == 0 && basesize == vcr_cf_basesize(size);
}

/* ---- packets -------------------------------------------------------------------------- */

#define VCR_CF_PK3_PACKED       (1u << 28)
#define VCR_CF_PK3_SMODE_BITS   (0xffu | (0xfu << 16))  /* what packet 3 can carry of sSetupMode */
#define VCR_CF_PK3_INDEPENDENT  0u                      /* code 000: B D D per triangle */
#define VCR_CF_PK3_MAXV         15u                     /* bits 9:6 */

/* packet 1: n writes from the 3D register `off` - as this HAL spells it,
 * e.g. V3D_TMU0 + V3D_TEXTUREMODE: the chip field in bits 13:10, the
 * register in 9:2 - each to the same register (inc 0) or ascending (inc 1).
 * 0 = refused, and 0 is never a valid packet-1 header: an unaligned offset,
 * the 2D bit (a chip field of 8 or more), no count or one over 16 bits, an
 * increment run past the chip's last register. The caller then fails rather
 * than emit an ambiguous packet */
static __inline vcr_u32 vcr_cf_pk1(vcr_u32 off, vcr_u32 n, vcr_u32 inc)
{
    if ((off & 3u) || off >= 0x2000u || n == 0 || n > 0xffffu)
        return 0;
    if (inc && ((off & 0x3fcu) >> 2) + n - 1u > 0xffu)
        return 0;
    return (n << 16) | (inc ? 1u << 15 : 0u) | ((off & 0x1ffcu) << 1) | 1u;
}

/* packet 3: nv vertices of the parameters sSetupMode [7:0] names, with
 * sSetupMode [19:16] (strip/fan, cull, cull sign, no ping-pong) - the header
 * writes sSetupMode itself ("M"), so it carries exactly the state's value.
 * packed: the colour is one ARGB word. 0 = refused (no vertex, more than 15,
 * a command code over 7) */
static __inline vcr_u32 vcr_cf_pk3(vcr_u32 smode, vcr_u32 nv, vcr_u32 cmd, vcr_u32 packed)
{
    if (nv == 0 || nv > VCR_CF_PK3_MAXV || cmd > 7u)
        return 0;
    return (packed ? VCR_CF_PK3_PACKED : 0u) | (((smode >> 16) & 0xfu) << 22) |
           ((smode & 0xffu) << 10) | (nv << 6) | (cmd << 3) | 3u;
}

/* can packet 3 carry this triangle exactly as the direct path would write it?
 * smode: the sSetupMode the state wrote; sm: the parameters the vertex plan
 * sends (vcr_vtxplan.h; they must be the state's); packed: the colour as one
 * word - which the decoder takes only with the RGB bit, and then for alpha too
 * (86Box vid_voodoo_fifo.c), so a packed vertex needs RGB and A together or
 * neither. Anything else takes the staged register writes instead */
static __inline unsigned vcr_cf_pk3_ok(vcr_u32 smode, vcr_u32 sm, vcr_u32 packed)
{
    vcr_u32 col = sm & (SM_RGB | SM_A);
    if (smode & ~VCR_CF_PK3_SMODE_BITS)
        return 0;
    if ((smode & 0xffu) != sm)
        return 0;
    if (packed && col != 0 && col != (SM_RGB | SM_A))
        return 0;
    return 1;
}

/* packet 0 code 3, JMP to local memory: (address << 4) | 0x18 */
static __inline vcr_u32 vcr_cf_jmp(vcr_u32 base)
{
    return (base << 4) | 0x18u;
}

/* the packer: register writes as packet-1 packets, a run of consecutive
 * ascending registers on one chip merged into one increment packet. It only
 * ever joins writes that were already ADJACENT in the input, so the chip sees
 * them in exactly the input's order. vcr_cf_pack_size: the dwords
 * vcr_cf_pack will produce, 0 if a write cannot be carried. vcr_cf_pack: the
 * dwords written to out (VCR_CF_PACK_MAX at most for VCR_CF_STAGE_MAX
 * writes), 0 if refused - out is then undefined */
static __inline unsigned vcr_cf_run(const vcr_regw *w, unsigned i, unsigned n)
{
    unsigned k = 1;
    while (i + k < n && w[i + k].off == w[i + k - 1].off + 4u &&
           (w[i + k].off & ~0x3ffu) == (w[i].off & ~0x3ffu))
        k++;
    return k;
}

static __inline unsigned vcr_cf_pack_size(const vcr_regw *w, unsigned n)
{
    unsigned i = 0, dw = 0, k;
    while (i < n) {
        k = vcr_cf_run(w, i, n);
        if (!vcr_cf_pk1(w[i].off, k, k > 1))
            return 0;
        dw += 1u + k;
        i += k;
    }
    return dw;
}

static __inline unsigned vcr_cf_pack(const vcr_regw *w, unsigned n, vcr_u32 *out)
{
    unsigned i = 0, dw = 0, k, j;
    vcr_u32 h;
    while (i < n) {
        k = vcr_cf_run(w, i, n);
        h = vcr_cf_pk1(w[i].off, k, k > 1);
        if (!h)
            return 0;
        out[dw++] = h;
        for (j = 0; j < k; j++)
            out[dw++] = w[i + j].val;
        i += k;
    }
    return dw;
}

/* ---- the ring ----------------------------------------------------------------------- */

typedef struct vcr_cf_ring {
    vcr_u32 base, size;     /* bytes: the ring is [base, base + size) of video memory */
    vcr_u32 wofs;           /* the next byte to write, from base */
    vcr_u32 rofs;           /* the read pointer last seen, from base */
    vcr_u32 since_fence;    /* dwords written since the last fence */
    vcr_u32 jmp;            /* the JMP header back to the base */
    vcr_u32 laps;           /* jumps written */
    vcr_i32 room_end;       /* bytes before the JMP must go in */
    vcr_i32 room_read;      /* bytes before the read pointer (less the margin) */
} vcr_cf_ring;

enum { VCR_CF_OK = 0, VCR_CF_STALL, VCR_CF_WRAP, VCR_CF_TOOBIG };

/* the lap: what one pass may hold before the jump */
static __inline vcr_u32 vcr_cf_lap(const vcr_cf_ring *r)
{
    return r->size - VCR_CF_END_ADJUST;
}

/* a fresh ring: both pointers at the base, as the init stores leave the chip */
static __inline void vcr_cf_reset(vcr_cf_ring *r, vcr_u32 base, vcr_u32 size)
{
    r->base = base;
    r->size = size;
    r->wofs = r->rofs = 0;
    r->since_fence = 0;
    r->jmp = vcr_cf_jmp(base);
    r->laps = 0;
    r->room_end = (vcr_i32)vcr_cf_lap(r);
    r->room_read = r->room_end - (vcr_i32)VCR_CF_MARGIN;
}

/* may nbytes be written at wofs now? NO register read. OK; STALL: the read
 * pointer must be polled first; WRAP: the JMP must go in first (only once the
 * reader leaves room for it - STALL is answered first); TOOBIG: never */
static __inline int vcr_cf_check(const vcr_cf_ring *r, vcr_u32 nbytes)
{
    if (nbytes == 0 || nbytes > VCR_CF_MAX_REQ || (nbytes & 3u))
        return VCR_CF_TOOBIG;
    if (r->room_read < (vcr_i32)nbytes)
        return VCR_CF_STALL;
    if (r->room_end <= (vcr_i32)nbytes)
        return VCR_CF_WRAP;
    return VCR_CF_OK;
}

/* a readPtrL value the chip can really hold: inside the ring, dword aligned.
 * Anything else is a failure (fifo.c GR_ASSERTs the same) */
static __inline int vcr_cf_readptr_sane(const vcr_cf_ring *r, vcr_u32 readptrl)
{
    return readptrl >= r->base && readptrl < r->base + r->size && !(readptrl & 3u);
}

/* Diag\D3DCmdFifo bit 3 (paranoid): the chip cannot be ahead of the writer.
 * In ring order the read pointer lies between where it was last seen and the
 * write position - in one lap, or across the jump when the writer has
 * wrapped since (it never comes back past the last-seen pointer: room_read
 * stops it MARGIN bytes short) */
static __inline int vcr_cf_readptr_plausible(const vcr_cf_ring *r, vcr_u32 readptrl)
{
    vcr_u32 cur;
    if (!vcr_cf_readptr_sane(r, readptrl))
        return 0;
    cur = readptrl - r->base;
    if (r->wofs >= r->rofs)
        return cur >= r->rofs && cur <= r->wofs;
    return cur >= r->rofs || cur <= r->wofs;
}

/* credit what the chip consumed since the last poll. A read pointer BELOW the
 * last one went through the JMP: one lap more (fifo.c: the skipped tail was
 * charged at the wrap, vcr_cf_wrap). Call only with a sane pointer */
static __inline void vcr_cf_update_read(vcr_cf_ring *r, vcr_u32 readptrl)
{
    vcr_u32 cur = readptrl - r->base;
    r->room_read += (vcr_i32)(cur - r->rofs);
    if (cur < r->rofs)
        r->room_read += (vcr_i32)vcr_cf_lap(r);
    r->rofs = cur;
}

/* the JMP was just stored at wofs: the rest of the lap counts as written,
 * and the next write is at the base */
static __inline void vcr_cf_wrap(vcr_cf_ring *r)
{
    r->room_read -= r->room_end;
    r->room_end = (vcr_i32)vcr_cf_lap(r);
    r->wofs = 0;
    r->laps++;
    r->since_fence = 0;     /* the jump is fenced on both sides */
}

/* nbytes WERE written at wofs (never a reservation) */
static __inline void vcr_cf_advance(vcr_cf_ring *r, vcr_u32 nbytes)
{
    r->wofs += nbytes;
    r->room_end -= (vcr_i32)nbytes;
    r->room_read -= (vcr_i32)nbytes;
    r->since_fence += nbytes >> 2;
}

/* would ndw more dwords pass the 64K rule without a fence first? */
static __inline int vcr_cf_fence_due(const vcr_cf_ring *r, vcr_u32 ndw)
{
    return r->since_fence + ndw > VCR_CF_FENCE_DW;
}

/* has the chip fetched everything written? Its read pointer is where the
 * next write would go (after a wrap with nothing since: the base) */
static __inline int vcr_cf_drained(const vcr_cf_ring *r, vcr_u32 readptrl)
{
    return readptrl == r->base + r->wofs;
}

/* the bytes the chip has yet to fetch, as the room model counts them: what was
 * written - a jumped lap's skipped tail included - less what was credited.
 * 0 on a fresh or drained ring; negative only after a read pointer was
 * credited past the writer, which a chip cannot do */
static __inline vcr_i32 vcr_cf_outstanding(const vcr_cf_ring *r)
{
    return (vcr_i32)(vcr_cf_lap(r) - VCR_CF_MARGIN) - r->room_read;
}

/* THE DRAIN'S BUDGET (review 2026-12-22). A drain waits for the chip to fetch
 * EVERYTHING queued - up to a lap, a megabyte that can hold seconds of chip
 * time (a frame of large textured triangles) - where the direct path never
 * queues more than chip 0's 31-entry FIFO and spends a SPIN_CAP per wait, one
 * triangle at a time. One VCR_CF_SPIN_CAP for the whole queue made such a
 * frame a "wedge": an engine reset mid-frame and the direct path for the rest
 * of the PDEV. So the read-pointer wait's budget measures NO PROGRESS, as the
 * direct path's waits do: VCR_CF_SPIN_CAP reads of a pointer that comes no
 * nearer the writer. It restarts only when the chip came nearer - `left`, the
 * bytes outstanding at the last restart, went down - and never to more than
 * `total`, what the whole wait has left of VCR_CF_DRAIN_CAP: a pointer that
 * keeps moving without arriving still ends there. 8 SPIN_CAPs are about 10 s
 * at .124's ~0.6 us a read (G02: two SPIN_CAPs ~2.4 s), a third of the ~30 s
 * XP's display watchdog allows a thread inside the driver before 0xEA (the
 * vintage lane's 50-100 s spins always lost to it, its 2 s ones never did:
 * retro-3dfx V56K-SLI-FINDINGS section 22). A pointer that stands, or one
 * credited past the writer, is no progress; each restart needs fewer bytes
 * outstanding, so even without the cap there are at most a lap's dwords of
 * them. The idle tail after the wait has a SPIN_CAP of its own (VcrDd2dSync's).
 * Call after vcr_cf_update_read; `budget` <= `total` going in stays so */
static __inline vcr_u32 vcr_cf_drain_budget(const vcr_cf_ring *r, vcr_i32 *left, vcr_u32 budget,
                                            vcr_u32 total)
{
    vcr_i32 now = vcr_cf_outstanding(r);
    if (now >= 0 && now < *left) {
        *left = now;
        return total < VCR_CF_SPIN_CAP ? total : VCR_CF_SPIN_CAP;
    }
    return budget;
}

/* ---- the arm decision ---------------------------------------------------------------- */

/* 0 = arm, else VCR_CF_R_*. The cheap tests first - the switch, a failure, the
 * owner, SLI, the engine - so a refusal for one of them costs no register
 * read; then the two baseSize words and the idle run the caller read.
 * A FOREIGN stream is never re-initialised here: clearing it is G01's job,
 * with G01's owner check - doing it here would kill an alt-tabbed live Glide
 * game's stream */
static __inline unsigned vcr_cf_arm_why(unsigned on, unsigned failed, unsigned excl_pid,
                                        unsigned sli_chips, unsigned g2d_ok, unsigned bs0,
                                        unsigned bs1, unsigned idle_run)
{
    if (!on)
        return VCR_CF_R_OFF;
    if (failed)
        return VCR_CF_R_FAILED;
    if (excl_pid)
        return VCR_CF_R_OWNER;
    if (sli_chips)
        return VCR_CF_R_SLI;
    if (!g2d_ok)
        return VCR_CF_R_ENGINE;
    if (vcr_fifo_on(bs0) || vcr_fifo_on(bs1))
        return VCR_CF_R_FOREIGN;
    if (idle_run < VCR_IDLE_READS)
        return VCR_CF_R_BUSY;
    return 0;
}

/* does the window lie clear of the desktop (at `desk`, the top of `vram`, the
 * cursor's page one under it) and inside the video memory? */
static __inline unsigned vcr_cf_layout_ok(vcr_u32 desk, vcr_u32 vram)
{
    return vram >= VCR_CF_HEAP_FLOOR && desk >= VCR_CF_HEAP_FLOOR && desk < vram;
}

/* the switch for this chip: bit 0 on a VSA-100, bit 1 on a Banshee/Voodoo3
 * (the 86Box bed) - never both from one bit */
static __inline unsigned vcr_cf_switch_on(unsigned word, unsigned napalm)
{
    return napalm ? (word & VCR_D3DCMDFIFO_ARM) != 0 : (word & VCR_D3DCMDFIFO_V3) != 0;
}

/* ---- the PDEV's state (display/vcrdd.h VCR_PDEV.cf, display/vcrdd_cmdfifo.c) ---------- */

/* All zero = off: VcrDd2dInit clears it before anything else, and with the
 * switch off nothing but VcrDd2dInit ever writes it. armed and staging move
 * together - staging alone (with stage_bad) only after a failure part-way
 * through a staged function, to swallow its last writes: the next room check
 * answers FALSE and clears both, as VcrDdRoom does when it gives up */
typedef struct vcr_cf {
    vcr_u32 on;             /* Diag\D3DCmdFifo for this PDEV's chip, the layout allowing it */
    vcr_u32 armed;          /* cmdFifo0 is OURS and enabled */
    vcr_u32 staging;        /* vcrdd_3d.c w3() collects into stage[] instead of storing */
    vcr_u32 failed;         /* a failure this PDEV: the direct path until the next PDEV */
    vcr_u32 stage_n;        /* register writes collected */
    vcr_u32 stage_bad;      /* a failure part-way through a staged function: swallow */
    vcr_u32 smode;          /* the sSetupMode last staged - packet 3's header carries it */
    vcr_u32 smode_ok;       /* ... and it was staged since this arm */
    vcr_u32 word;           /* Diag\D3DCmdFifo as the miniport read it */
    vcr_u32 paranoid;       /* bit 3: a fence after every packet, every poll plausible */
    vcr_u32 bisect;         /* bit 4: drain at the end of every DP2/Clear2 */
    vcr_u32 thresh;         /* cmdFifoThresh for this chip */
    vcr_u32 sli_chips;      /* chips in a live SLI/AA session (vcr_info), 0 = none */
    vcr_u32 refused_seen;   /* the VCR_CF_R_* already logged this PDEV, a bit each */
    vcr_u32 first_logged;   /* 515 what 1 went out */
    vcr_u32 reported_arms;  /* arms at the last counters report (515 what 6-8) */
    vcr_u32 reported_fails; /* ... failures */
    vcr_u32 byte_rem;       /* bytes not yet counted in cnt[VCR_CF_C_KB] */
    vcr_cf_ring ring;
    vcr_regw stage[VCR_CF_STAGE_MAX];
    vcr_u32 cnt[VCR_CF_NCOUNT];
    vcr_u32 disarms[VCR_CF_D_N];
    volatile vcr_u32 *va;   /* the ring's first dword through the frame buffer mapping */
} vcr_cf;

#endif /* VCR_CMDFIFO_H */
