/*
 * vcr_fifoguard.h - the stale command FIFO guard: the pure decision (G01,
 * docs/d3d-plan.md M1.1). Diag\D3DSafe bit 0 = VCR_D3DSAFE_FIFO (the
 * allocation table in vcr_ioctl.h); IOCTL_VCR_FIFO_GUARD / VCR_ESC_FIFO carry
 * the codes below.
 *
 * THE FAILURE, measured on .124 on 2026-11-12 (evidence/d3dplan_1112/onbox):
 * a Glide program closed while the board was not idle, and our h5 Glide's
 * hwcRestoreVideo (minihwc.c) skips its whole register restore then -
 * "disable the CMD fifo" (cmdFifo0.baseSize = 0) included. Chip 0 was left
 * with cmdFifo0 ON: baseAddr 0x18, baseSize 0x1fe (enable bit 8, 255 pages =
 * [0x18000, 0x117000)), readPtr parked at 0x2f624. From then on:
 *  - every Direct3D triangle was lost while clears still worked: 13 ok /
 *    29 FAIL at 1024x768x32, the configuration that was 40/40 on 09-28, with
 *    every surface OUTSIDE the window - an enabled FIFO alone stops the
 *    PIO triangles;
 *  - a windowed device put its surfaces at 0x40000/0x80000/0xc0000, INSIDE
 *    the window; the status went 0xa1f (BUSY + CMD0_BUSY, FBI/TMU/2D idle)
 *    and the desktop's 2D engine "never went idle" - acceleration off for
 *    that PDEV until a mode set.
 * One engine reset (the busy-at-mode-set one, which writes cmdFifo0.baseSize
 * = 0) and the same probe passed 40/40.
 *
 * WHY NOTHING CURED IT: the mode set resets only a BUSY chip
 * (vcrmp_hw.c voodoo_program: !VcrHwWaitIdle -> VcrHwResetEngine), and a
 * stale FIFO that is merely parked reads status 0x1f - idle. Reset3D's Glide
 * 3D reset refuses on purpose while the FIFO is on (vcr_3dseq.h
 * vcr_3d_reset_blocked -> VCR_R3D_CMDFIFO).
 *
 * THE RULES (d3d-plan.md 2.0 and the M1.1 notes):
 *  - the trigger is the OWNER'S EXIT: its Glide mappings gone and its process
 *    provably dead (vcr_proc_verdict). Never the display reset - an alt-tab
 *    away from a LIVE fullscreen Glide game makes that reset too. A live
 *    owner is never reset under: OWNED, and Direct3D refuses or skips
 *    VISIBLY instead (vcr_fifo_blocked);
 *  - never while SLI/AA is live: a master reset reaches the snooping slaves;
 *  - the decision counts cmdFifo1 as well, so the cure must turn BOTH off.
 *    VcrHwResetEngine writes only cmdFifo0.baseSize: a cmdFifo1 left on would
 *    be "reset" again at every check, forever. The caller stops cmdFifo1
 *    (baseSize = 0, only when it is on) before the engine reset, judges the
 *    result with vcr_fifo_after_reset, and VCR_FG_MAX_FAILS ends the retries
 *    until a check - a QUERY as well as a GUARD - finds both FIFOs off
 *    (vcr_fifo_fails_next). The display DLL decides "both off" from its own
 *    two reads and asks nothing, so it TELLS the miniport once with a QUERY
 *    when the miniport may be holding such a count (vcr_fifo_tell_off);
 *  - the check runs once per DrawPrimitives2 call, once per Clear2 call and
 *    at every drawable decision, SETRENDERTARGET included - never per
 *    triangle;
 *  - OFF means off: with the bit clear no path reads or writes a CMDAGP
 *    register it did not before. The display DLL returns before its first
 *    read; the miniport's mode set keeps its one busy line as it is.
 *
 * Win32-free and floating-point-free: the miniport, the display DLL
 * (-mgeneral-regs-only), vcrctl and tests/native/test_vcr_kmd_fifoguard.c
 * compile this same file. Register offsets and bits are offsetof() / the
 * defines of the GPL h5 h3regs.h and h3defs.h, re-computed against those
 * headers by the GPL-header offset test in tests/python/test_vcr_kmd_d3d.py.
 */
#ifndef VCR_FIFOGUARD_H
#define VCR_FIFOGUARD_H

#include "vcr_regs.h"       /* VCR_MB0_CMDAGP, VCR_CMD_BASE*0, VCR_STATUS_BUSY / _FIFOLEVEL_MASK */
#include "vcr_3dseq.h"      /* VCR_CMDFIFO_EN: baseSize bit 8 */

/* ---- registers: SstCRegs.cmdFifo0/1 (h3regs.h CmdFifo, 0x30 bytes each) ------------- */
#define VCR_CMDFIFO_STRIDE      0x30u   /* sizeof(CmdFifo): cmdFifo1 = cmdFifo0 + 0x30 */
#define VCR_CMD_BASEADDR(n)     (VCR_MB0_CMDAGP + 0x20 + VCR_CMDFIFO_STRIDE * (n))  /* baseAddrL: base >> 12 */
#define VCR_CMD_BASESIZE(n)     (VCR_MB0_CMDAGP + 0x24 + VCR_CMDFIFO_STRIDE * (n))
#define VCR_CMD_READPTRL(n)     (VCR_MB0_CMDAGP + 0x2c + VCR_CMDFIFO_STRIDE * (n))
#define VCR_CMD_AMIN(n)         (VCR_MB0_CMDAGP + 0x34 + VCR_CMDFIFO_STRIDE * (n))
#define VCR_CMD_AMAX(n)         (VCR_MB0_CMDAGP + 0x3c + VCR_CMDFIFO_STRIDE * (n))
#define VCR_CMD_DEPTH(n)        (VCR_MB0_CMDAGP + 0x44 + VCR_CMDFIFO_STRIDE * (n))
#define VCR_CMD_HOLES(n)        (VCR_MB0_CMDAGP + 0x48 + VCR_CMDFIFO_STRIDE * (n))  /* holeCount */
/* by name: FIFO 0's (vcr_regs.h already has its baseAddr and baseSize) and
 * FIFO 1's baseSize, the one word the guard writes beyond VcrHwResetEngine */
#define VCR_CMD_READPTRL0       VCR_CMD_READPTRL(0)
#define VCR_CMD_AMIN0           VCR_CMD_AMIN(0)
#define VCR_CMD_AMAX0           VCR_CMD_AMAX(0)
#define VCR_CMD_DEPTH0          VCR_CMD_DEPTH(0)
#define VCR_CMD_HOLES0          VCR_CMD_HOLES(0)
#define VCR_CMD_BASESIZE1       VCR_CMD_BASESIZE(1)

/* baseSize: [7:0] pages - 1, then the bits (h3defs.h). The GPL header's
 * SST_BASESIZE mask is 4 bits, but Glide writes 0xfe for its 255-page FIFO
 * and the measured readPtr 0x2f624 sits past a 15-page window, so the field
 * is taken as 8 bits - the larger window, the safe side. */
#define VCR_CMDFIFO_PAGES_MASK  0xffu
#define VCR_CMDFIFO_AGP         (1u << 9)   /* SST_CMDFIFOAGP: the FIFO is in AGP memory */
#define VCR_CMDFIFO_HOLES_OFF   (1u << 10)  /* SST_HOLECNTDISABLE */
#define VCR_CMDFIFO_ADDR_MASK   0xffffffu   /* SST_BASEADDRL: 24 bits of base >> 12 */

/* status bits beyond vcr_regs.h's (h3defs.h) */
#define VCR_STATUS_FBI_BUSY     (1u << 7)   /* SST_FBI_BUSY */
#define VCR_STATUS_TMU_BUSY     (1u << 8)   /* SST_TMU_BUSY */
#define VCR_STATUS_GUI_BUSY     (1u << 10)  /* SST_GUI_BUSY: the 2D engine */
#define VCR_STATUS_CMD0_BUSY    (1u << 11)  /* SST_CMD0_BUSY */
#define VCR_STATUS_CMD1_BUSY    (1u << 12)  /* SST_CMD1_BUSY */

#define VCR_FG_MAX_RECOVERIES   3u  /* 2D-stall recoveries per PDEV, then the old give-up */
#define VCR_FG_MAX_FAILS        2u  /* failed guard resets in a row, then GAVE_UP (nothing
                                     * written) until a check finds both FIFOs off
                                     * (vcr_fifo_fails_next, vcr_fifo_tell_off) */

/* ---- the answer (IOCTL_VCR_FIFO_GUARD result, the 309 and 514 log lines) ----------- */
enum {
    VCR_FG_NOTHING      = 0,    /* both FIFOs off - nothing to do (the normal case) */
    VCR_FG_RESET        = 1,    /* reset: both FIFOs off and the chip idle afterwards */
    VCR_FG_OWNED        = 2,    /* a live process holds Glide mappings: nothing written */
    VCR_FG_SLI          = 3,    /* SLI/AA is live: nothing written */
    VCR_FG_UNARMED      = 4,    /* a FIFO is on, Diag\D3DSafe bit 0 off: nothing written (today) */
    VCR_FG_RESET_FAILED = 5,    /* reset, and a FIFO stayed on or the chip stayed busy */
    VCR_FG_GAVE_UP      = 6,    /* VCR_FG_MAX_FAILS failed resets in a row: nothing written */
    VCR_FG_NO_BUS       = 7,    /* a register read all-ones (no chip answered): nothing written */
    VCR_FG_BAD_REQUEST  = 8,    /* IOCTL: a short request or an unknown op */
    VCR_FG_NOT_VOODOO   = 9     /* IOCTL: not a Voodoo backend (the QEMU bed): no command FIFO */
};
/* where the guard was asked from (IOCTL req.where, the log) */
enum {
    VCR_FG_AT_UNMAP     = 1,    /* the display DLL, after IOCTL_VCR_UNMAP_GLIDE returned */
    VCR_FG_AT_MODESET   = 2,    /* the miniport, voodoo_program, on an idle chip */
    VCR_FG_AT_CONTEXT   = 3,    /* D3d_ContextCreate */
    VCR_FG_AT_DP2       = 4,    /* D3d_DrawPrimitives2, once per call */
    VCR_FG_AT_STALL     = 5,    /* the 2D give-up, on a command-stream stall */
    VCR_FG_AT_TOOL      = 6,    /* vcrctl fifo [--guard]: an operator's explicit request */
    VCR_FG_AT_CLEAR2    = 7,    /* D3d_Clear2, once per call */
    VCR_FG_AT_SETRT     = 8     /* the DP2 walk's SETRENDERTARGET */
};

/* ---- the decision ------------------------------------------------------------------ */

static __inline unsigned vcr_fifo_on(unsigned basesize)
{
    return (basesize & VCR_CMDFIFO_EN) != 0;
}

/* [lo, hi): the bytes of VIDEO memory the FIFO's ring covers - geometry only,
 * whether it is on is vcr_fifo_on. An AGP FIFO (and a base that does not fit
 * 32 bits) covers no video memory: an empty window. A ring that would run
 * past 4 GB stops at 0xffffffff instead of wrapping. */
static __inline void vcr_fifo_window(unsigned baseaddr, unsigned basesize,
                                     unsigned *lo, unsigned *hi)
{
    unsigned page = baseaddr & VCR_CMDFIFO_ADDR_MASK;
    unsigned len = ((basesize & VCR_CMDFIFO_PAGES_MASK) + 1u) << 12;
    if ((basesize & VCR_CMDFIFO_AGP) || page > 0xfffffu) {
        *lo = *hi = 0;
        return;
    }
    *lo = page << 12;
    *hi = (*lo > 0xffffffffu - len) ? 0xffffffffu : *lo + len;
}

/* does [off, off + len) touch [lo, hi)? No sum is formed, so a surface near
 * the top of the address space cannot wrap into a false answer. */
static __inline unsigned vcr_fifo_overlaps(unsigned lo, unsigned hi,
                                           unsigned off, unsigned len)
{
    if (!len || lo >= hi || off >= hi)
        return 0;
    return off >= lo || lo - off < len;
}

/* is the process behind a Glide mapping slot still alive? From what
 * PsLookupProcessByProcessId(slot pid) found - never by dereferencing the
 * EPROCESS the slot stored: alive only as the SAME process object with the
 * SAME create time, NOT signaled, and whose exit status is still
 * STATUS_PENDING. A recycled pid is another process. A terminated process
 * still referenced by a handle (a zombie) is gone, and two tests say so,
 * either one enough: the process object is signaled once the process has
 * terminated - whatever its exit code, so a program that passes 259
 * (STILL_ACTIVE, which IS STATUS_PENDING) to ExitProcess is gone as well
 * (review round 2) - and its exit status is set during the exit of its last
 * thread, before the object is signaled. */
#define VCR_PROC_ALIVE          0u
#define VCR_PROC_GONE_NONE      1u  /* no process has the pid any more */
#define VCR_PROC_GONE_REUSED    2u  /* another process object, or create time, has it */
#define VCR_PROC_GONE_EXITED    3u  /* the same process, terminated (a zombie) */
static __inline unsigned vcr_proc_verdict(unsigned found, unsigned same_object,
                                          unsigned same_ctime, unsigned exit_pending,
                                          unsigned signaled)
{
    if (!found)
        return VCR_PROC_GONE_NONE;
    if (!same_object || !same_ctime)
        return VCR_PROC_GONE_REUSED;
    if (!exit_pending || signaled)
        return VCR_PROC_GONE_EXITED;
    return VCR_PROC_ALIVE;
}

/* the decision. bs0/bs1 = chip 0's cmdFifo0/1 baseSize as just read;
 * armed = Diag\D3DSafe & VCR_D3DSAFE_FIFO, or where == VCR_FG_AT_TOOL (an
 * operator's explicit request); owners = processes holding Glide mappings
 * that vcr_proc_verdict calls alive; sli_chips = chips in the live SLI/AA
 * session; fails = guard resets that failed in a row (vcr_fifo_fails_next
 * keeps it: a reset that works and any check that answers NOTHING end it).
 * Only VCR_FG_RESET may write; every other answer leaves the chip exactly as
 * it was. */
static __inline unsigned vcr_fifo_guard(unsigned armed, unsigned bs0, unsigned bs1,
                                        unsigned owners, unsigned sli_chips, unsigned fails)
{
    if (bs0 == 0xffffffffu || bs1 == 0xffffffffu)
        return VCR_FG_NO_BUS;               /* a dead read is not an enabled FIFO */
    if (!vcr_fifo_on(bs0) && !vcr_fifo_on(bs1))
        return VCR_FG_NOTHING;
    if (!armed)
        return VCR_FG_UNARMED;
    if (owners)
        return VCR_FG_OWNED;                /* a live client may still feed it */
    if (sli_chips)
        return VCR_FG_SLI;                  /* a master reset would reach the slaves */
    if (fails >= VCR_FG_MAX_FAILS)
        return VCR_FG_GAVE_UP;
    return VCR_FG_RESET;
}

/* after the cure (cmdFifo1.baseSize = 0 when it was on, then VcrHwResetEngine):
 * a reset counts only when BOTH FIFOs read off and the chip went idle. */
static __inline unsigned vcr_fifo_after_reset(unsigned bs0, unsigned bs1, unsigned idle)
{
    if (bs0 == 0xffffffffu || bs1 == 0xffffffffu)
        return VCR_FG_RESET_FAILED;
    return (!vcr_fifo_on(bs0) && !vcr_fifo_on(bs1) && idle) ? VCR_FG_RESET
                                                           : VCR_FG_RESET_FAILED;
}

/* the give-up count (the miniport's x->fg_fails) after one check. ran = the
 * cure ran in it (a GUARD whose decision was VCR_FG_RESET); result = then the
 * vcr_fifo_after_reset verdict, else the decision. A cure that worked ends
 * the count and one that failed adds to it. ANY check that found both FIFOs
 * off - a QUERY as well as a GUARD - ends it too, a give-up included: what it
 * waited for has happened, whoever turned them off (a later Glide close, the
 * busy reset at a mode set, vcrctl reset-engine). Before review round 2 only
 * a GUARD's NOTHING ended it, and the display DLL's checks that find both off
 * reach the miniport as a QUERY at most (vcr_fifo_tell_off) - so one give-up
 * outlived the FIFO it was about and refused every later stale FIFO too.
 * Every other answer leaves the count as it was. */
static __inline unsigned vcr_fifo_fails_next(unsigned fails, unsigned result, unsigned ran)
{
    if (ran)
        return result == VCR_FG_RESET ? 0u : fails + 1u;
    return result == VCR_FG_NOTHING ? 0u : fails;
}

/* the display DLL's both-off report. Its check decides from two baseSize
 * reads of its own, and "both off" - local VCR_FG_NOTHING, the normal case -
 * asks the miniport nothing, so a give-up there would outlive the FIFO it
 * was about. tell = the miniport may be holding a count this PDEV has not
 * told it is over: its last answer to this PDEV carried one (res.fails), or
 * a mode set ran the miniport's own GUARD, whose answer this PDEV never saw.
 * Then ONE QUERY tells it - reads only; the miniport reads both words itself
 * and a NOTHING there ends the count (vcr_fifo_fails_next) - and that QUERY's
 * answer says whether anything is left to tell. Any other local answer is
 * either asked about anyway or (NO_BUS) asks nothing. */
static __inline unsigned vcr_fifo_tell_off(unsigned local, unsigned tell)
{
    return local == VCR_FG_NOTHING && tell != 0;
}

/* must Direct3D stay off the engine after this answer? One verdict for
 * ContextCreate (refuse) and for the three drawable sites - DP2, Clear2 and
 * SETRENDERTARGET (skip the batch, visibly). UNARMED is today's behaviour and
 * draws as today. */
static __inline unsigned vcr_fifo_blocked(unsigned result)
{
    switch (result) {
    case VCR_FG_OWNED:
    case VCR_FG_SLI:
    case VCR_FG_RESET_FAILED:
    case VCR_FG_GAVE_UP:
    case VCR_FG_NO_BUS:
        return 1;
    }
    return 0;
}

/* a 2D/3D stall that is the command stream's (CMD0/CMD1 busy) and may be
 * handed to the guard once more: armed, under VCR_FG_MAX_RECOVERIES this
 * PDEV. Anything else gives up exactly as before the guard. */
static __inline unsigned vcr_fifo_stall_recoverable(unsigned armed, unsigned status, unsigned n)
{
    if (!armed || status == 0xffffffffu || n >= VCR_FG_MAX_RECOVERIES)
        return 0;
    return (status & (VCR_STATUS_CMD0_BUSY | VCR_STATUS_CMD1_BUSY)) != 0;
}

/* the bounded pre-reset quiesce: FBI, TMU and 2D idle and the PCI FIFO back
 * to fifo_full. BUSY and the CMD bits are ignored - a parked stream keeps
 * them set until the reset clears them. */
static __inline unsigned vcr_fifo_quiet(unsigned status, unsigned fifo_full)
{
    if (status == 0xffffffffu)
        return 0;
    if (status & (VCR_STATUS_FBI_BUSY | VCR_STATUS_TMU_BUSY | VCR_STATUS_GUI_BUSY))
        return 0;
    return (status & VCR_STATUS_FIFOLEVEL_MASK) >= fifo_full;
}

#endif /* VCR_FIFOGUARD_H */
