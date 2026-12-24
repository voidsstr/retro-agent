/*
 * vcrdd_2d.c - the 2D engine of the Banshee / Voodoo3 / VSA-100, driven from
 * the display driver.
 *
 * Registers: chip 0's window, mapped for us by the miniport
 * (IOCTL_VIDEO_QUERY_PUBLIC_ACCESS_RANGES). Every write goes straight to the
 * chip's PCI FIFO (no command FIFO): wait for enough free slots in status[4:0],
 * write, and let the command register's GO bit start the operation. The layout
 * and bit encodings are the open 3dfx Glide release's (h3regs.h SstGRegs,
 * h3gdefs.h SSTG_*); the use - screen-to-screen copy with the direction bits
 * for an overlapping copy, a solid rectangle fill - is the classic one.
 *
 * The one rule everything else depends on: the CPU may not touch video memory
 * the engine is still writing. VcrDd2dSync() is called before every CPU access
 * (the GDI punt layer, a DirectDraw Lock, a software Blt) and costs one status
 * read when the engine was not used.
 *
 * Bounded: no wait here can hang win32k. A FIFO or idle wait that runs out
 * logs the status it saw and turns acceleration OFF for the PDEV - the
 * software paths are always there to fall back to.
 */
#include "vcrdd.h"
#include "../include/vcr_3dseq.h"
#include "../include/vcr_fifoguard.h"  /* the stale command FIFO guard (G01) */
#include "../include/vcr_tiledrt.h"   /* tiled render targets: the 2D tiled words */

#define R2D(off)            (0x100000 + (off))
#define G_CLIP0MIN          R2D(0x08)
#define G_CLIP0MAX          R2D(0x0c)
#define G_DSTBASE           R2D(0x10)
#define G_DSTFORMAT         R2D(0x14)
#define G_SRCCKMIN          R2D(0x18)
#define G_SRCCKMAX          R2D(0x1c)
#define G_ROP               R2D(0x30)
#define G_SRCBASE           R2D(0x34)
#define G_COMMANDEX         R2D(0x38)
#define G_SRCFORMAT         R2D(0x54)
#define G_SRCXY             R2D(0x5c)
#define G_COLORBACK         R2D(0x60)
#define G_COLORFORE         R2D(0x64)
#define G_PATTERN0          R2D(0x100)      /* mono pattern rows 0-3 */
#define G_PATTERN1          R2D(0x104)      /* mono pattern rows 4-7 */
#define G_DSTSIZE           R2D(0x68)
#define G_DSTXY             R2D(0x6c)
#define G_COMMAND           R2D(0x70)
#define G_LAUNCH            R2D(0x80)       /* launch area: a host blit's data */

#define CMD_BLT             1u
#define CMD_RECTFILL        5u
#define CMD_GO              (1u << 8)
#define CMD_XDIR            (1u << 14)      /* right to left */
#define CMD_YDIR            (1u << 15)      /* bottom to top */
#define CMD_MONO_PATTERN    (1u << 13)      /* the pattern is 8x8 1 bpp: colorFore / colorBack */
#define CMD_TRANSPARENT     (1u << 16)      /* a mono source/pattern's 0 bits leave the dest */
#define CMD_PATX(x)         ((ULONG)((x) & 7) << 17)
#define CMD_PATY(y)         ((ULONG)((y) & 7) << 20)
#define CMD_ROP(r)          ((ULONG)(r) << 24)
/* ROP operands on this engine: S is the source pixel - for a RECTFILL, the
 * colorFore register - and P the pattern (colorPattern[], or colorFore/Back
 * through a mono pattern). A fill is therefore SRCCOPY with colorFore as its
 * source; PATCOPY (0xF0) fills with whatever the pattern registers hold. */
#define ROP_SRCCOPY         0xccu
#define ROP_DSTCOPY         0xaau
/* the rop register: the ROP used instead of the command's when a colour key
 * matches - [7:0] destination key, [15:8] source key, [23:16] both. A source
 * key means "leave the destination": D. */
#define ROP_KEYED           (ROP_SRCCOPY | (ROP_DSTCOPY << 8) | (ROP_DSTCOPY << 16))
#define CMDEX_SRC_CKEY      (1u << 0)

#define ST_FIFO_FREE        0x1fu
#define ST_BUSY             (1u << 9)

#define SPIN_CAP            2000000         /* status reads; ~a second of PCI reads */

static ULONG rd(VCR_PDEV *pd, ULONG off)
{
    return *(volatile ULONG *)(pd->pjRegs + off);
}

static void wr(VCR_PDEV *pd, ULONG off, ULONG v)
{
    *(volatile ULONG *)(pd->pjRegs + off) = v;
}

static void give_up(VCR_PDEV *pd, ULONG why, ULONG status)
{
    /* the Direct3D credit (G48) dies with the engine: whatever follows - the
     * guard's reset, or acceleration off - nothing may be written on it.
     * A store, no register traffic; 0 already with D3DFastSetup bit 1 clear */
    vcr_cr_drop(&pd->cr);
    /* the stale command FIFO guard (G01): a stall that is the command
     * stream's - CMD0/CMD1 busy in the status - goes to the guard, at most
     * VCR_FG_MAX_RECOVERIES times per PDEV. A reset that worked drops only
     * the stalled operation (VcrDdRoom still answers FALSE, and its caller
     * redraws in software) and keeps the engine on. Unarmed,
     * vcr_fifo_stall_recoverable answers 0 on its first test, before
     * anything is read, and the give-up below is today's, word for word. */
    if (vcr_fifo_stall_recoverable(pd->fifo_guard, status, pd->fifo_recoveries) &&
        VcrDdFifoGuard(pd, VCR_FG_AT_STALL) == VCR_FG_RESET) {
        pd->fifo_recoveries++;
        VcrDd(VCR_LV_WARN, VCR_EV_DD_ENGINE, VCR_DDE_FG_STALL_RESET, status, pd->fifo_recoveries,
              g_vcr_eng_resets,
              "2D engine %s (status %08x): a Glide command FIFO was on and the guard reset the "
              "engine - the operation was dropped, acceleration stays on (recovery %u of %u)",
              why == 1 ? "FIFO never drained" : "never went idle", status, pd->fifo_recoveries,
              VCR_FG_MAX_RECOVERIES);
        return;
    }
    VcrDd(VCR_LV_ERROR, VCR_EV_DD_2D, 9, why, status, pd->g2d_ops,
          "2D engine %s (status %08x) - acceleration off for this PDEV",
          why == 1 ? "FIFO never drained" : "never went idle", status);
    pd->g2d_ok = 0;
}

/* room for n register writes in the PCI FIFO: status reads until status[4:0]
 * says n are free - the loop VcrDdRoom was proven with, read for read, now
 * shared by the 2D writers (VcrDdRoom) and the 3D emitters' proven path
 * (VcrDd3dRoom with Diag\\D3DFastSetup bit 1 clear). k: the 3D emitters'
 * counters (pd->cr), NULL for 2D - CPU-side adds, no register traffic */
static BOOL room_loop(VCR_PDEV *pd, ULONG n, vcr_credit *k)
{
    ULONG i, s = 0;
    vcr_cyc t0 = 0;
    /* the engine was given up (a FIFO that never drained or never went idle):
     * every caller checked g2d_ok when its batch began, so without this the
     * rest of a D3D batch spun a whole SPIN_CAP on EVERY triangle after the
     * give-up - seconds per batch on a wedged chip */
    if (!pd->g2d_ok)
        return FALSE;
    if (pd->prof_on)            /* D3DFeat bit 1: the clock only, nothing else */
        t0 = vcr_rdtsc();
    for (i = 0; i < SPIN_CAP; i++) {
        s = rd(pd, 0);
        if ((s & ST_FIFO_FREE) >= n) {
            if (k) {
                k->reads += i + 1;
                k->waits += i;
                k->entries += n;
            }
            if (pd->prof_on) {
                pd->prof.room_reads += i + 1;
                vcr_prof_add(&pd->prof, VCR_PROF_ROOM, vcr_rdtsc() - t0);
            }
            return TRUE;
        }
    }
    if (k)
        k->reads += SPIN_CAP;
    give_up(pd, 1, s);
    return FALSE;
}

/* room for n register writes in the PCI FIFO - the 2D engine's, the text
 * path's and the Glide release reset's. Any writer here puts entries in the
 * FIFO the Direct3D credit knows nothing of, so the credit goes FIRST (G48;
 * a store - and the credit is 0 anyway with D3DFastSetup bit 1 clear) */
BOOL VcrDdRoom(VCR_PDEV *pd, ULONG n)
{
    vcr_cr_drop(&pd->cr);
    /* a direct writer: never with the Direct3D command FIFO armed
     * (Diag\\D3DCmdFifo, vcrdd_cmdfifo.c) - drained and off first. Off
     * either way after it: a disarm that failed turned cmdFifo0 off and reset
     * the engine, so the loop below is the direct path's (FALSE at once when
     * that reset turned acceleration off) */
    if (pd->cf.armed)
        VcrDdCfDisarm(pd, VCR_CF_D_DIRECT);
    return room_loop(pd, n, NULL);
}

/* VCR_FS_VERIFY: a status read found fewer empty entries than the credit
 * claims (vcr_cr_honest) - one of our call sites wrote more than it charged,
 * or another writer was there (another thread's LFB writes while this call
 * was preempted, design G48 section 8). Counted; the first four of a PDEV
 * logged. The read is acted on either way: the refill re-bases on it */
static void credit_miss(VCR_PDEV *pd, ULONG s)
{
    pd->cr.misses++;
    if (pd->cr.misses <= 4)
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 36, s, pd->cr.credit, pd->cr.held,
              "FIFO credit miss %u: status %x (%u free) < credit %u + reserve %u",
              pd->cr.misses, s, s & ST_FIFO_FREE, pd->cr.credit, pd->cr.held);
}

/* the PCI FIFO low-water mark the chip holds NOW: pciInit0 read back, bits
 * 6:2 on a VSA-100 (the miniport programs 10, Diag\\PciLowThresh - and 3dfx's
 * h5 Glide may rewrite it, include/vcr_fifocredit.h), 5:2 on a Banshee/
 * Voodoo3 (h3 h3defs.h SST_PCI_LOWTHRESH = 0xF << 2; the BIOS's value, the
 * miniport leaves it). Called only with the credit armed: at the arming
 * (fast_arm) and at a refill after a stale mark (credit_follow) */
static ULONG fifo_mark(VCR_PDEV *pd)
{
    return (rd(pd, VCR_R_PCIINIT0) >> VCR_PI0_LOWTHRESH_SHIFT) &
           (pd->napalm ? VCR_PI0_LOWTHRESH_H5 : VCR_PI0_LOWTHRESH_H3);
}

/* the reserve was marked stale (vcr_cr_reserve_stale: a Glide session, a
 * register poke, DrvAssertMode, an engine reset - any of them may have moved
 * the mark: h5 Glide's hwcInitVideo rewrites it from SST_PCI_LOWTHRESH and
 * nothing puts it back). Read the mark again, at the refill about to trust it:
 * one register read per stale mark, none per call (and none with bit 6, which
 * keeps no reserve). A FIFO the credit cannot run on any more (vcr_cr_fits:
 * a mark moved too high, a free count learned short at an engine reset)
 * turns the credit OFF for this PDEV - the proven path from here, not a
 * reserve cut below the mark. 513 what 37 when the reserve moved or the
 * credit went off; nothing when the mark is where it was. FALSE: off */
static BOOL credit_follow(VCR_PDEV *pd)
{
    ULONG was = pd->cr.reserve, ok;
    pd->cr.stale = 0;
    if (!(pd->d3d_fast & VCR_FS_NORESERVE))
        pd->cr.reserve = fifo_mark(pd);
    ok = vcr_cr_fits(&pd->cr);
    if (!ok) {
        pd->d3d_fast &= ~(VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_NORESERVE);
        vcr_cr_drop(&pd->cr);
    }
    if (!ok || pd->cr.reserve != was)
        VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 37, was, pd->cr.reserve, pd->cr.full,
              "FIFO credit re-checked: reserve %u -> %u, full %u - %s", was,
              pd->cr.reserve, pd->cr.full,
              ok ? "the reserve follows the mark" : "credit OFF, the proven path");
    return ok;
}

/* room for n register writes from the 3D emitters (vcrdd_3d.c), and only
 * them. Diag\\D3DFastSetup bit 1 clear (the default): room_loop, exactly
 * VcrDdRoom's reads, give-up and n - the proven path. Armed (G48,
 * include/vcr_fifocredit.h): n entries out of the credit with no read; when it
 * has run out, status reads until n fit above the reserve, the rest of what
 * one read found becoming the credit - SPIN_CAP reads at most, then the same
 * give-up. A reserve marked stale is read again first (credit_follow), and a
 * credit that cannot run any more takes the proven path from there. With
 * VCR_FS_VERIFY every take reads, and checks the credit against what it finds
 * before acting on it. The profile counters (D3DFeat bit 1) count these reads
 * and their wait in both modes */
BOOL VcrDd3dRoom(VCR_PDEV *pd, ULONG n)
{
    ULONG i, s = 0, fast = pd->d3d_fast;
    vcr_cyc t0 = 0;
    /* the Direct3D command FIFO armed (Diag\\D3DCmdFifo): the writes that
     * follow are collected (vcrdd_3d.c w3) - room in the stage, not the PCI
     * FIFO; nothing here reads the chip */
    if (pd->cf.staging)
        return VcrDdCfStageRoom(pd, n);
    if (!(fast & VCR_FS_CREDIT))
        return room_loop(pd, n, &pd->cr);       /* the proven path, read for read */
    /* a give-up stops everything, as on the proven path (give_up dropped the
     * credit too: nothing is ever charged on a given-up engine) */
    if (!pd->g2d_ok) {
        vcr_cr_drop(&pd->cr);
        return FALSE;
    }
    if (!(fast & VCR_FS_VERIFY) && vcr_cr_charge(&pd->cr, n))
        return TRUE;                            /* no read */
    /* another user of the chip may have moved the mark since it was read: a
     * stale mark (always with the credit dropped) is read again before this
     * refill trusts it; a credit that cannot run any more is off from here */
    if (pd->cr.stale && !credit_follow(pd))
        return room_loop(pd, n, &pd->cr);
    if (pd->prof_on)                            /* D3DFeat bit 1: the clock only */
        t0 = vcr_rdtsc();
    for (i = 0; i < SPIN_CAP; i++) {
        s = rd(pd, 0);
        if (i == 0 && (fast & VCR_FS_VERIFY) && !vcr_cr_honest(&pd->cr, s & ST_FIFO_FREE))
            credit_miss(pd, s);
        if (vcr_cr_refill(&pd->cr, s & ST_FIFO_FREE, n)) {
            pd->cr.reads += i + 1;
            pd->cr.waits += i;
            if (pd->prof_on) {
                pd->prof.room_reads += i + 1;
                vcr_prof_add(&pd->prof, VCR_PROF_ROOM, vcr_rdtsc() - t0);
            }
            return TRUE;
        }
    }
    pd->cr.reads += SPIN_CAP;
    give_up(pd, 1, s);                          /* the same give-up, reason and line as ever */
    return FALSE;
}

/* the one guard before the CPU touches video memory.
 *
 * Idle = the engine reports not busy AND the PCI FIFO has drained back to its
 * full free count. Busy alone is not enough: an operation still sitting in the
 * FIFO has not started, and a status that only counts started work reads idle
 * while it waits (86Box's Voodoo3 does exactly that for 2D writes - measured
 * with gdilab, 2026-09-26: copies queued behind a sync that had already
 * returned). The full free count is learned at init, not assumed. */
void VcrDd2dSync(VCR_PDEV *pd)
{
    ULONG i, s = 0, idle = 0;
    vcr_cyc t0 = 0;
    /* the Direct3D credit (G48) goes FIRST, before the early return: a sync
     * precedes every CPU access to video memory, and the CPU's LFB writes take
     * PCI FIFO entries too (the spec's pciInit0: "writes in the PCI fifo ...
     * flushed out to the frame buffer") - TEXBLT's copy into a texture inside
     * a DrawPrimitives2 call is one. A store; 0 anyway with bit 1 clear */
    vcr_cr_drop(&pd->cr);
    if (!pd->g2d_busy)
        return;
    if (pd->prof_on)            /* D3DFeat bit 1: the clock only, nothing else */
        t0 = vcr_rdtsc();
    /* the Direct3D command FIFO armed (Diag\\D3DCmdFifo, vcrdd_cmdfifo.c):
     * drained - the read pointer at the write position, then this idle rule,
     * one bound - and armed still. A failure there resets the engine itself */
    if (pd->cf.armed) {
        VcrDdCfDrain(pd);
        idle = 3;
    }
    /* idle must read more than once: busy can drop for a cycle between two
     * queued operations */
    for (i = 0; i < SPIN_CAP && idle < 3; i++) {
        s = rd(pd, 0);
        idle = ((s & ST_BUSY) || (s & ST_FIFO_FREE) < pd->g2d_fifo_full) ? 0 : idle + 1;
    }
    if (idle < 3)
        give_up(pd, 2, s);
    pd->g2d_busy = 0;
    if (pd->prof_on)
        vcr_prof_add(&pd->prof, VCR_PROF_SYNC, vcr_rdtsc() - t0);
}

/* the same "idle" as VcrDd2dSync, as a question asked BEFORE writing
 * anything (the Glide 3D reset's pre-check): vcr_3dseq.h's vcr_idle_run is
 * that rule, one status read at a time (the host tests pin the two
 * together; VcrDd2dSync itself is left exactly as proven). Reads only, and
 * bounded; unlike VcrDd2dSync it does not turn acceleration off - a chip
 * that is not idle here is simply not reset. Returns the run it reached
 * (VCR_IDLE_READS = idle) and the last status. */
static ULONG idle_before_write(VCR_PDEV *pd, ULONG *last)
{
    ULONG i, s = 0, run = 0;
    for (i = 0; i < SPIN_CAP && run < VCR_IDLE_READS; i++) {
        s = rd(pd, 0);
        run = vcr_idle_run(s, pd->g2d_fifo_full, run);
    }
    *last = s;
    return run;
}

/* may the engine be used right now? */
static BOOL usable(VCR_PDEV *pd)
{
    return pd->g2d_ok && pd->pjRegs && !pd->exclusive_pid;
}

static ULONG fmt_bits(ULONG bytespp)
{
    return bytespp == 1 ? 1 : bytespp == 2 ? 3 : bytespp == 3 ? 4 : 5;
}

/* a base the engine takes (16-byte aligned) plus the pixels it skipped */
static ULONG base_of(ULONG off, ULONG bytespp, ULONG *xskip)
{
    ULONG b = off & ~15u;
    *xskip = (off - b) / bytespp;
    return b;
}

BOOL VcrDd2dCopy(VCR_PDEV *pd, ULONG dst_off, LONG dst_stride, ULONG src_off, LONG src_stride,
                 ULONG bytespp, LONG sx, LONG sy, LONG dx, LONG dy, LONG w, LONG h,
                 ULONG ckey_flags, ULONG ck_lo, ULONG ck_hi)
{
    ULONG cmd = CMD_BLT | CMD_GO | CMD_ROP(ROP_SRCCOPY), dbase, sbase, dsk, ssk;
    if (!usable(pd) || w <= 0 || h <= 0 || w > 8191 || h > 8191 ||
        dst_stride <= 0 || src_stride <= 0 || dst_stride > 0x3fff || src_stride > 0x3fff ||
        (bytespp != 1 && bytespp != 2 && bytespp != 4))
        return FALSE;
    dbase = base_of(dst_off, bytespp, &dsk);
    sbase = base_of(src_off, bytespp, &ssk);
    sx += ssk;
    dx += dsk;
    if (sx + w > 8191 || dx + w > 8191 || sy + h > 8191 || dy + h > 8191)
        return FALSE;
    /* overlap inside one surface: copy away from the destination */
    if (dbase == sbase && dst_stride == src_stride) {
        if (sy < dy) {
            cmd |= CMD_YDIR;
            sy += h - 1;
            dy += h - 1;
        }
        if (sy == dy && sx < dx) {
            cmd |= CMD_XDIR;
            sx += w - 1;
            dx += w - 1;
        }
    }
    if (!VcrDdRoom(pd, 15))
        return FALSE;
    wr(pd, G_CLIP0MIN, 0);
    wr(pd, G_CLIP0MAX, 0x1fff1fff);
    wr(pd, G_DSTBASE, dbase);
    wr(pd, G_DSTFORMAT, (ULONG)dst_stride | (fmt_bits(bytespp) << 16));
    wr(pd, G_SRCBASE, sbase);
    wr(pd, G_SRCFORMAT, (ULONG)src_stride | (fmt_bits(bytespp) << 16));
    wr(pd, G_COMMANDEX, ckey_flags ? CMDEX_SRC_CKEY : 0);
    wr(pd, G_ROP, ROP_KEYED);
    if (ckey_flags) {
        wr(pd, G_SRCCKMIN, ck_lo);
        wr(pd, G_SRCCKMAX, ck_hi);
    }
    wr(pd, G_SRCXY, ((ULONG)sy << 16) | ((ULONG)sx & 0x1fff));
    wr(pd, G_DSTSIZE, ((ULONG)h << 16) | ((ULONG)w & 0x1fff));
    wr(pd, G_DSTXY, ((ULONG)dy << 16) | ((ULONG)dx & 0x1fff));
    wr(pd, G_COMMAND, cmd);
    pd->g2d_busy = 1;
    pd->g2d_ops++;
    return TRUE;
}

/* One SRCCOPY of a whole w x h surface between its linear block and its
 * tiled shadow (vcr_tiledrt.h): the tiled side's base carries SSTG_IS_TILED
 * (bit 31) and its format the stride in TILES (bits 6:0), as the vendor's
 * blits address tiled vidmem (DDBLT32.C). to_linear = the resolve (tiled
 * source, linear destination). Both sides start at (0, 0): the shadow on a
 * 4 KB page, the block on a 16-byte base (no x skip). Queued like every
 * other 2D operation; the caller syncs. */
BOOL VcrDd2dCopyTiled(VCR_PDEV *pd, int to_linear, ULONG lin_off, LONG lin_pitch,
                      ULONG tiled_off, ULONG tiles, ULONG bytespp, LONG w, LONG h)
{
    ULONG lbase, lskip, lfmt, tbase, tfmt;
    if (!usable(pd) || w <= 0 || h <= 0 || w > 8191 || h > 8191 || lin_pitch <= 0 ||
        lin_pitch > 0x3fff || (bytespp != 2 && bytespp != 4) || (tiled_off & 0xfffu) ||
        !tiles || tiles > VCR_TILE_STRIDE_MAX || (ULONG)w * bytespp > tiles * VCR_TILE_BYTES)
        return FALSE;
    lbase = base_of(lin_off, bytespp, &lskip);
    if (lskip)
        return FALSE;
    lfmt = (ULONG)lin_pitch | (fmt_bits(bytespp) << 16);
    tbase = vcr_trt_2d_base(tiled_off);
    tfmt = vcr_trt_2d_format(tiles, fmt_bits(bytespp));
    if (!VcrDdRoom(pd, 12))
        return FALSE;
    wr(pd, G_CLIP0MIN, 0);
    wr(pd, G_CLIP0MAX, 0x1fff1fff);
    wr(pd, G_DSTBASE, to_linear ? lbase : tbase);
    wr(pd, G_DSTFORMAT, to_linear ? lfmt : tfmt);
    wr(pd, G_SRCBASE, to_linear ? tbase : lbase);
    wr(pd, G_SRCFORMAT, to_linear ? tfmt : lfmt);
    wr(pd, G_COMMANDEX, 0);
    wr(pd, G_ROP, ROP_KEYED);
    wr(pd, G_SRCXY, 0);
    wr(pd, G_DSTSIZE, ((ULONG)h << 16) | ((ULONG)w & 0x1fff));
    wr(pd, G_DSTXY, 0);
    wr(pd, G_COMMAND, CMD_BLT | CMD_GO | CMD_ROP(ROP_SRCCOPY));
    pd->g2d_busy = 1;
    pd->g2d_ops++;
    return TRUE;
}

BOOL VcrDd2dFill(VCR_PDEV *pd, ULONG dst_off, LONG dst_stride, ULONG bytespp, LONG x, LONG y,
                 LONG w, LONG h, ULONG color)
{
    ULONG dbase, dsk;
    if (!usable(pd) || w <= 0 || h <= 0 || dst_stride <= 0 || dst_stride > 0x3fff ||
        (bytespp != 1 && bytespp != 2 && bytespp != 4))
        return FALSE;
    dbase = base_of(dst_off, bytespp, &dsk);
    x += dsk;
    if (x + w > 8191 || y + h > 8191)
        return FALSE;
    if (!VcrDdRoom(pd, 9))
        return FALSE;
    wr(pd, G_CLIP0MIN, 0);
    wr(pd, G_CLIP0MAX, 0x1fff1fff);
    wr(pd, G_DSTBASE, dbase);
    wr(pd, G_DSTFORMAT, (ULONG)dst_stride | (fmt_bits(bytespp) << 16));
    wr(pd, G_COMMANDEX, 0);
    wr(pd, G_COLORFORE, color);
    wr(pd, G_DSTSIZE, ((ULONG)h << 16) | ((ULONG)w & 0x1fff));
    wr(pd, G_DSTXY, ((ULONG)y << 16) | ((ULONG)x & 0x1fff));
    wr(pd, G_COMMAND, CMD_RECTFILL | CMD_GO | CMD_ROP(ROP_SRCCOPY));
    pd->g2d_busy = 1;
    pd->g2d_ops++;
    return TRUE;
}

/* ---- monochrome expansion: text (include/vcr_text.h) -----------------------
 *
 * One host-to-screen blit per visible glyph part: dstSize, dstXY and the
 * command (no GO - the first data write starts it), then exactly
 * vcr_glyph_dwords() dwords to the launch area. The source rows are cut and
 * shifted on the CPU (vcr_glyph_stream), so neither clip register nor source
 * offset is involved: the engine only ever expands a whole bitmap.
 *
 * FIFO: a run of glyphs writes many dwords, so instead of a status read per
 * write (VcrDdRoom) the free count one read reported is spent as credit and
 * the status is read again only when it runs out - the engine only drains
 * the FIFO in between, so what it said was free still is. Every wait is
 * VcrDdRoom's: SPIN_CAP reads, then give_up() - acceleration off for the
 * PDEV and FALSE, and the caller redraws the whole call in software. */
static BOOL mono_room(VCR_MONO *m, ULONG n)
{
    VCR_PDEV *pd = m->pd;
    ULONG i, s = 0, f;
    if (m->credit >= n) {
        m->credit -= n;
        return TRUE;
    }
    for (i = 0; i < SPIN_CAP; i++) {
        s = rd(pd, 0);
        f = s & ST_FIFO_FREE;
        if (f >= n) {
            m->credit = f - n;
            if (i)
                pd->text_fifo_waits++;      /* the first read was not enough: we waited */
            return TRUE;
        }
    }
    m->credit = 0;
    give_up(pd, 1, s);
    return FALSE;
}

static int mono_put(void *ctx, vcr_u32 dw)
{
    VCR_MONO *m = (VCR_MONO *)ctx;
    if (!mono_room(m, 1))
        return 0;
    wr(m->pd, G_LAUNCH, dw);
    return 1;
}

BOOL VcrDd2dMonoBegin(VCR_PDEV *pd, VCR_MONO *m, ULONG dst_off, LONG dst_stride, ULONG bytespp,
                      ULONG color)
{
    ULONG dbase;
    m->pd = pd;
    m->credit = 0;
    if (!usable(pd) || dst_stride <= 0 || dst_stride > 0x3fff ||
        (bytespp != 1 && bytespp != 2 && bytespp != 4))
        return FALSE;
    dbase = base_of(dst_off, bytespp, &m->xskip);
    if (!VcrDdRoom(pd, 8))
        return FALSE;
    wr(pd, G_CLIP0MIN, 0);
    wr(pd, G_CLIP0MAX, 0x1fff1fff);
    wr(pd, G_DSTBASE, dbase);
    wr(pd, G_DSTFORMAT, (ULONG)dst_stride | (fmt_bits(bytespp) << 16));
    wr(pd, G_SRCFORMAT, VCR_TEXT_SRCFMT);
    wr(pd, G_SRCXY, 0);
    wr(pd, G_COMMANDEX, 0);                     /* no colour keys */
    wr(pd, G_COLORFORE, color);                 /* a pixel in the destination's format */
    return TRUE;
}

BOOL VcrDd2dMonoGlyph(VCR_MONO *m, const BYTE *bits, ULONG cx, const vcr_glyph_part *p)
{
    VCR_PDEV *pd = m->pd;
    LONG x = p->x + (LONG)m->xskip;
    ULONG want = vcr_glyph_dwords(p);
    if (!pd->g2d_ok || x < 0 || p->y < 0 || !p->w || !p->h ||
        x + (LONG)p->w > VCR_2D_MAX_XY || p->y + (LONG)p->h > VCR_2D_MAX_XY)
        return FALSE;
    if (!mono_room(m, 3))
        return FALSE;
    wr(pd, G_DSTSIZE, (p->h << 16) | p->w);
    wr(pd, G_DSTXY, ((ULONG)p->y << 16) | ((ULONG)x & 0x1fff));
    wr(pd, G_COMMAND, VCR_TEXT_CMD);
    pd->g2d_busy = 1;
    pd->g2d_ops++;
    /* short = the FIFO wait gave up in the middle: acceleration is off, and
     * the engine is left waiting for the rest - as stuck as the FIFO was */
    return vcr_glyph_stream(bits, cx, p, mono_put, m) == want;
}

/* an 8x8 monochrome pattern fill (a realized hatch/dither brush): the
 * rectangle fill with the mono pattern on, the pattern's 1 bits in `fore`,
 * its 0 bits in `back` or - `transparent` - left alone. rop3 is the pattern
 * ROP (PATCOPY 0xF0, PATINVERT 0x5A); patx/paty the pattern offsets
 * (vcr_line.h vcr_pat_offset) relative to the engine's origin, which this
 * adds the surface's 16-byte base skew to. xf86-video-tdfx drives the same
 * registers for its Mono8x8PatternFill (MIT; register usage only). */
BOOL VcrDd2dPatFill(VCR_PDEV *pd, ULONG dst_off, LONG dst_stride, ULONG bytespp, LONG x, LONG y,
                    LONG w, LONG h, ULONG pat0, ULONG pat1, ULONG fore, ULONG back, ULONG rop3,
                    BOOL transparent, ULONG patx, ULONG paty)
{
    ULONG dbase, dsk, cmd;
    if (!usable(pd) || w <= 0 || h <= 0 || dst_stride <= 0 || dst_stride > 0x3fff ||
        (bytespp != 1 && bytespp != 2 && bytespp != 4))
        return FALSE;
    dbase = base_of(dst_off, bytespp, &dsk);
    x += dsk;
    if (x + w > 8191 || y + h > 8191)
        return FALSE;
    if (!VcrDdRoom(pd, 12))
        return FALSE;
    cmd = CMD_RECTFILL | CMD_GO | CMD_MONO_PATTERN | CMD_ROP(rop3 & 0xff) |
          CMD_PATX(patx - dsk) | CMD_PATY(paty) | (transparent ? CMD_TRANSPARENT : 0);
    wr(pd, G_CLIP0MIN, 0);
    wr(pd, G_CLIP0MAX, 0x1fff1fff);
    wr(pd, G_DSTBASE, dbase);
    wr(pd, G_DSTFORMAT, (ULONG)dst_stride | (fmt_bits(bytespp) << 16));
    wr(pd, G_COMMANDEX, 0);
    wr(pd, G_PATTERN0, pat0);
    wr(pd, G_PATTERN1, pat1);
    wr(pd, G_COLORBACK, back);
    wr(pd, G_COLORFORE, fore);
    wr(pd, G_DSTSIZE, ((ULONG)h << 16) | ((ULONG)w & 0x1fff));
    wr(pd, G_DSTXY, ((ULONG)y << 16) | ((ULONG)x & 0x1fff));
    wr(pd, G_COMMAND, cmd);
    pd->g2d_busy = 1;
    pd->g2d_ops++;
    return TRUE;
}

/* What a Glide session leaves in chip 0's 3D block - a chip mask that shuts
 * chip 0 out, AA jitter, an extended or two-pixels-per-clock combine,
 * stencil state - cleared for whoever draws next (vcr_3dseq.h has the list,
 * each register's source and the order). Called once the chip is ours again:
 * the OWNER released exclusive mode AND its desktop mode was re-programmed
 * (which turned SLI off) - never for an owner DrvAssertMode merely assumes is
 * gone (vcr_3dseq.h says why). VSA-100 only, only with Diag\\Reset3D = 1 - it
 * has not run on silicon - and only while Direct3D is on: the HAL is the only
 * user of what it resets (the 2D engine and DirectDraw never touch the 3D
 * block, and the next Glide session programs all of it itself), so with
 * Diag\\D3D = 0 it would be register traffic for nobody.
 *
 * NOTHING is written unless the chip is idle FIRST - the bounded idle rule
 * VcrDd2dSync uses - and Glide's command FIFO is off (cmdFifo0.baseSize,
 * one read): a release can follow a Glide close whose own idle wait failed,
 * and a kernel mode set that left the engine STILL BUSY reports success
 * (vcr_3dseq.h). Then through the PCI FIFO like every other write here, in
 * chunks the FIFO takes (VcrDdRoom is bounded: a chip that never drains turns
 * acceleration off, it does not hang), then a bounded idle wait so a chip
 * that does not settle is named HERE, not by the next GDI call.
 * Returns VCR_R3D_*; *detail = the status (BUSY), cmdFifo0.baseSize
 * (CMDFIFO) or g2d_ok, for the caller's log line. */
ULONG VcrDdGlideReset3d(VCR_PDEV *pd, ULONG *detail)
{
    vcr_regw w[VCR_3D_RESET_MAX];
    ULONG n, i, s, run, cmd = 0, why;
    *detail = pd->g2d_ok;
    if (!pd->reset3d || pd->d3d_disabled || !pd->napalm || !pd->pjRegs || !pd->g2d_ok)
        return VCR_R3D_OFF;
    /* the pre-check: reads only, before any write */
    run = idle_before_write(pd, &s);
    if (run >= VCR_IDLE_READS)
        cmd = rd(pd, VCR_CMD_BASESIZE0);
    why = vcr_3d_reset_blocked(run, cmd);
    if (why) {
        *detail = why == VCR_R3D_CMDFIFO ? cmd : s;
        return why;
    }
    n = vcr_3d_glide_reset_seq(w);
    for (i = 0; i < n; i++) {
        if ((i & 7) == 0 && !VcrDdRoom(pd, n - i < 8 ? n - i : 8)) {
            *detail = pd->g2d_ok;
            return VCR_R3D_GAVEUP;
        }
        wr(pd, V3D_BASE + w[i].off, w[i].val);          /* chip 0's 3D block */
    }
    pd->g2d_busy = 1;
    VcrDd2dSync(pd);
    *detail = pd->g2d_ok;
    return pd->g2d_ok ? VCR_R3D_DONE : VCR_R3D_GAVEUP;
}

/* ---- the stale command FIFO guard (G01, d3d-plan M1.1) ---------------------------------
 * A Glide program that closes on a board that is not idle can leave its
 * command FIFO on (include/vcr_fifoguard.h has the measurement): from then
 * on every Direct3D triangle - PIO through the setup unit - is dropped while
 * clears still work, and a surface inside the FIFO's window stalls the 2D
 * engine. The miniport turns it off (IOCTL_VCR_FIFO_GUARD: cmdFifo1 off,
 * then the proven engine reset) only when no live process holds a Glide
 * mapping and SLI/AA is off. This is the display DLL's half: the check at
 * its sites - Glide's unmap (vcrdd_escape.c), ContextCreate and the three
 * drawable decisions DP2, Clear2 and SETRENDERTARGET (vcrdd_d3d.c), a 2D
 * stall (give_up above) - the bookkeeping after a reset, and VCR_ESC_FIFO.
 *
 * OFF MEANS OFF: with Diag\\D3DSafe bit 0 clear (pd->fifo_guard 0) the first
 * statement of VcrDdFifoGuard returns, before any register read; every
 * caller tests the switch first as well. Never at DrvAssertMode or the
 * display reset: an alt-tab away from a LIVE fullscreen Glide game makes
 * those too (vcr_fifoguard.h). */

ULONG g_vcr_eng_resets;     /* engine resets the guard reported, since load */

/* the PCI FIFO's free count with nothing queued: the most of 64 reads */
static ULONG fifo_free_when_empty(VCR_PDEV *pd)
{
    ULONG i, f, full = 0;
    for (i = 0; i < 64; i++) {
        f = rd(pd, 0) & ST_FIFO_FREE;
        if (f > full)
            full = f;
    }
    return full;
}

/* our own queued work, before a reset: FBI, TMU and 2D idle and the PCI
 * FIFO drained (vcr_fifo_quiet; the command-stream bits are ignored - a
 * stale FIFO can hold them). Bounded and reads only; running out is not a
 * give-up, the reset then costs at most the operation still queued */
static void fifo_quiesce(VCR_PDEV *pd)
{
    ULONG i;
    if (!pd->pjRegs)
        return;
    for (i = 0; i < SPIN_CAP && !vcr_fifo_quiet(rd(pd, 0), pd->g2d_fifo_full); i++)
        ;
}

/* The engine was reset (graphics core, FBI FIFO, 2D and command stream -
 * vcrmp_hw.c VcrHwResetEngine), by a guard answer of VCR_FG_RESET or - the
 * reset ran, its read-back did not satisfy - VCR_FG_RESET_FAILED. What this
 * PDEV knew is gone either way: the fog table on the chip is no longer the
 * one fog_loaded names, and nothing of ours is queued any more. Every
 * Direct3D context re-sends its target and state before its next triangle
 * (vcrdd_d3d.c prepare compares g_vcr_eng_resets). The free count is learned
 * again only on the chip the miniport saw idle (idle = the answer was
 * RESET), and a count that reads 0 keeps the old one. */
void VcrDdEngineWasReset(VCR_PDEV *pd, ULONG idle)
{
    ULONG full;
    pd->fog_valid = 0;
    pd->g2d_busy = 0;
    /* the Direct3D credit (G48) was the old FIFO's, and the free count may be
     * learned again below: the next refill re-reads the mark and asks
     * vcr_cr_fits again with the new count (a store here, no register access) */
    vcr_cr_reserve_stale(&pd->cr);
    if (idle && pd->pjRegs) {
        full = fifo_free_when_empty(pd);
        if (full)
            pd->g2d_fifo_full = full;
    }
    pd->cr.full = pd->g2d_fifo_full;
    g_vcr_eng_resets++;
}

static const char *fg_where(ULONG where)
{
    switch (where) {
    case VCR_FG_AT_UNMAP:   return "Glide's unmap";
    case VCR_FG_AT_MODESET: return "a mode set";
    case VCR_FG_AT_CONTEXT: return "ContextCreate";
    case VCR_FG_AT_DP2:     return "DrawPrimitives2";
    case VCR_FG_AT_STALL:   return "a 2D stall";
    case VCR_FG_AT_TOOL:    return "the tool";
    case VCR_FG_AT_CLEAR2:  return "Clear2";
    case VCR_FG_AT_SETRT:   return "SETRENDERTARGET";
    }
    return "?";
}

/* a VCR_FG_* answer, for a log line (vcrdd_d3d.c's too) */
const char *VcrDdFifoAnswer(ULONG r)
{
    switch (r) {
    case VCR_FG_NOTHING:      return "both FIFOs off";
    case VCR_FG_RESET:        return "RESET - both FIFOs off and the chip idle again";
    case VCR_FG_OWNED:        return "a live Glide program holds the board - nothing written";
    case VCR_FG_SLI:          return "SLI/AA is live - nothing written";
    case VCR_FG_UNARMED:      return "the miniport is not armed - nothing written";
    case VCR_FG_RESET_FAILED: return "RESET FAILED - a FIFO stayed on or the chip stayed busy";
    case VCR_FG_GAVE_UP:      return "gave up after failed resets - nothing written";
    case VCR_FG_NO_BUS:       return "a baseSize read all-ones - nothing written";
    case VCR_FG_BAD_REQUEST:  return "a bad request";
    case VCR_FG_NOT_VOODOO:   return "not a Voodoo backend";
    }
    return "?";
}

/* one line per (site, answer) per PDEV (event 514 what 2): with a FIFO on
 * the check runs once per DrawPrimitives2 call, and the flight recorder is
 * never a per-call cost. fg_logged[0] - no site is 0 - is the IOCTL failure */
static void fg_log(VCR_PDEV *pd, ULONG where, ULONG r)
{
    ULONG bit = r < 32 ? 1u << r : 0;
    if (!where || where >= sizeof pd->fg_logged / sizeof pd->fg_logged[0] || !bit ||
        (pd->fg_logged[where] & bit))
        return;
    pd->fg_logged[where] |= bit;
    VcrDd(r == VCR_FG_RESET ? VCR_LV_WARN
          : r == VCR_FG_RESET_FAILED || r == VCR_FG_GAVE_UP || r == VCR_FG_NO_BUS ? VCR_LV_ERROR
          : VCR_LV_INFO, VCR_EV_DD_ENGINE, VCR_DDE_FG_ASKED, where | (r << 8), pd->fg_bs,
          pd->fg_owner,
          "stale command FIFO guard at %s: %s (cmdFifo0 baseSize %x, cmdFifo1 %x, owner %u) - "
          "once per site and answer", fg_where(where), VcrDdFifoAnswer(r), pd->fg_bs & 0xffff,
          pd->fg_bs >> 16, pd->fg_owner);
}

/* one IOCTL_VCR_FIFO_GUARD; 0 = no answer - a failed IOCTL or a short one
 * (logged once per PDEV - fg_logged[0], no site is 0): with a FIFO on, no
 * answer is a blocking one, never "draw as before" */
static int fg_ask(VCR_PDEV *pd, vcr_fifo_guard_req *rq, vcr_fifo_guard_res *rs, ULONG bs0,
                  ULONG bs1)
{
    DWORD rc, got = 0;
    ULONG on;
    memset(rs, 0, sizeof *rs);
    rc = VcrIoctl(pd->hDriver, IOCTL_VCR_FIFO_GUARD, rq, sizeof *rq, rs, sizeof *rs, &got);
    if (!rc && got >= sizeof *rs)
        return 1;
    if (!pd->fg_logged[0]) {
        on = vcr_fifo_on(bs0) || vcr_fifo_on(bs1);
        pd->fg_logged[0] = 1;
        VcrDd(VCR_LV_ERROR, VCR_EV_DD_ENGINE, VCR_DDE_FG_ASKED,
              rq->where | ((on ? VCR_FG_RESET_FAILED : VCR_FG_NOTHING) << 8), pd->fg_bs, 0,
              "stale command FIFO guard at %s: IOCTL_VCR_FIFO_GUARD (op %u) failed (%u, %u "
              "bytes back) with cmdFifo0 baseSize %x, cmdFifo1 %x - %s", fg_where(rq->where),
              rq->op, rc, got, bs0, bs1, on ? "a FIFO is on: taken as RESET FAILED, Direct3D "
              "stays off it" : "both off, and the miniport was not told: a give-up it holds "
              "stays");
    }
    return 0;
}

/* both FIFOs read off at a site, and pd->fg_tell says the miniport may still
 * hold a failed-reset count (vcr_fifo_tell_off): ONE QUERY tells it - reads
 * only; the miniport reads both words itself, and finding them off ends the
 * count, a give-up included (vcr_fifo_fails_next). Without it a give-up
 * outlived the FIFO it was about: this PDEV's both-off checks ask nothing,
 * and every later stale FIFO was refused GAVE_UP for good (review round 2).
 * Its answer says whether anything is left to tell; no answer ends the
 * telling (fg_ask logs it once) - never an IOCTL per call. The caller's
 * request and answer are reused: no second answer on the kernel stack. */
static void fg_tell_off(VCR_PDEV *pd, vcr_fifo_guard_req *rq, vcr_fifo_guard_res *rs,
                        ULONG where, ULONG bs0, ULONG bs1)
{
    memset(rq, 0, sizeof *rq);
    rq->size = sizeof *rq;
    rq->op = VCR_FG_OP_QUERY;
    rq->where = where;
    rq->pid = (ULONG)(ULONG_PTR)EngGetCurrentProcessId();
    rq->excl_pid = pd->exclusive_pid;
    pd->fg_tell = fg_ask(pd, rq, rs, bs0, bs1) && rs->fails != 0;
}

/* the check, at a VCR_FG_AT_* site; answers VCR_FG_* (vcr_fifo_blocked says
 * whether Direct3D must stay off the engine after it) */
ULONG VcrDdFifoGuard(VCR_PDEV *pd, ULONG where)
{
    vcr_fifo_guard_req rq;
    vcr_fifo_guard_res rs;
    ULONG bs0, bs1, pid, r;
    if (!pd->fifo_guard || !pd->pjRegs)
        return VCR_FG_NOTHING;      /* OFF: nothing read, every caller's path is today's */
    /* the Direct3D command FIFO armed (Diag\\D3DCmdFifo): cmdFifo0 is OURS,
     * not a stale Glide stream - never a reason to reset */
    if (pd->cf.armed)
        return VCR_FG_NOTHING;
    /* both FIFOs: the decision counts cmdFifo1 too */
    bs0 = rd(pd, VCR_CMD_BASESIZE(0));
    bs1 = rd(pd, VCR_CMD_BASESIZE(1));
    pd->fg_bs = (bs0 & 0xffffu) | (bs1 << 16);
    pd->fg_owner = 0;
    /* the shared decision with what this PDEV can see; the miniport counts
     * the live owners and the SLI chips. NOTHING - both off - is the normal
     * case: two reads and nothing else, unless the miniport may still hold a
     * failed-reset count - then one QUERY tells it they are off. NO_BUS: a
     * dead read is not an enabled FIFO, and nothing is asked of a chip that
     * answers all-ones */
    r = vcr_fifo_guard(1, bs0, bs1, 0, 0, 0);
    if (r != VCR_FG_RESET) {
        if (vcr_fifo_tell_off(r, pd->fg_tell))
            fg_tell_off(pd, &rq, &rs, where, bs0, bs1);
        else if (r != VCR_FG_NOTHING)
            fg_log(pd, where, r);
        return r;
    }
    /* a FIFO is on. While a Glide program holds this PDEV's board it is that
     * program's - except at its own unmap: its views are gone, so it can no
     * longer feed it, and the miniport counts what else is alive */
    pid = (ULONG)(ULONG_PTR)EngGetCurrentProcessId();
    if (pd->exclusive_pid && !(where == VCR_FG_AT_UNMAP && pid == pd->exclusive_pid)) {
        pd->fg_owner = pd->exclusive_pid;
        fg_log(pd, where, VCR_FG_OWNED);
        return VCR_FG_OWNED;
    }
    memset(&rq, 0, sizeof rq);
    rq.size = sizeof rq;
    rq.op = VCR_FG_OP_QUERY;
    rq.where = where;
    rq.pid = pid;
    rq.excl_pid = pd->exclusive_pid;
    /* The miniport's verdict first - a QUERY, which writes nothing. Only an
     * answer that a GUARD would reset is worth draining our own queued work
     * for (up to SPIN_CAP reads): a FIFO a live mapping owns is refused at
     * every DrawPrimitives2 and Clear2 call while it lasts, and none of those
     * may cost a spin. The GUARD then decides again from its own reads. */
    if (!fg_ask(pd, &rq, &rs, bs0, bs1)) {
        pd->fg_tell = 1;                /* no answer: what the miniport counts is unknown */
        return VCR_FG_RESET_FAILED;
    }
    if (rs.result == VCR_FG_RESET) {
        if (where != VCR_FG_AT_STALL)   /* at a stall that wait has just run out */
            fifo_quiesce(pd);
        rq.op = VCR_FG_OP_GUARD;
        if (!fg_ask(pd, &rq, &rs, bs0, bs1)) {
            pd->fg_tell = 1;
            return VCR_FG_RESET_FAILED;
        }
    }
    pd->fg_owner = rs.owner_pid;
    pd->fg_tell = rs.fails != 0;        /* the miniport's failed-reset count, as it answered */
    /* only a GUARD's answer can be RESET here (a QUERY's RESET was replaced
     * by the GUARD's own); RESET_FAILED is a reset that ran */
    if (rs.result == VCR_FG_RESET || rs.result == VCR_FG_RESET_FAILED)
        VcrDdEngineWasReset(pd, rs.result == VCR_FG_RESET);
    fg_log(pd, where, rs.result);
    return rs.result;
}

/* VCR_ESC_FIFO (vcrctl fifo, d3dprobe): chip 0's command FIFOs and the
 * guard's counters (QUERY, reads only), or the guarded reset (GUARD). User
 * mode reaches IOCTL_VCR_FIFO_GUARD only through here, so every request is
 * an operator's: where = VCR_FG_AT_TOOL, which the miniport arms whatever
 * Diag\\D3DSafe says - it still resets only a FIFO no live process owns,
 * with SLI/AA off. The miniport cannot see which process holds the board
 * for Glide - this PDEV can: while one does, a GUARD becomes a QUERY, and
 * the answer "a GUARD would reset" becomes OWNED, for a QUERY as well (as
 * VCR_ESC_CLOCK answers EXCLUSIVE) - a QUERY answers what a GUARD would do.
 * Before a GUARD our own queued work drains, as at the sites; after one
 * that reset, the PDEV forgets what it knew - armed or not, the chip WAS
 * reset. A short request goes through as it came, for the miniport to
 * answer BAD_REQUEST. Every whole answer, a QUERY's too, tells this PDEV the
 * miniport's failed-reset count (pd->fg_tell). */
ULONG VcrDdFifoEscape(VCR_PDEV *pd, ULONG cjIn, PVOID pvIn, ULONG cjOut, PVOID pvOut)
{
    vcr_fifo_guard_req rq;
    vcr_fifo_guard_res *rs = (vcr_fifo_guard_res *)pvOut;
    PVOID in = pvIn;
    ULONG inlen = cjIn, guard = 0, held = 0;
    DWORD rc, got = 0;
    if (!pvOut || cjOut < sizeof *rs)
        return 0;
    if (pvIn && cjIn >= sizeof rq) {
        memcpy(&rq, pvIn, sizeof rq);
        rq.where = VCR_FG_AT_TOOL;
        rq.pid = (ULONG)(ULONG_PTR)EngGetCurrentProcessId();
        rq.excl_pid = pd->exclusive_pid;
        held = pd->exclusive_pid != 0;
        if (rq.op == VCR_FG_OP_GUARD && held)
            rq.op = VCR_FG_OP_QUERY;    /* refused: the board is a Glide program's */
        guard = rq.op == VCR_FG_OP_GUARD;
        in = &rq;
        inlen = sizeof rq;
    }
    if (guard)
        fifo_quiesce(pd);
    rc = VcrIoctl(pd->hDriver, IOCTL_VCR_FIFO_GUARD, in, inlen, pvOut, cjOut, &got);
    if (rc)
        return 0;
    if (got >= sizeof *rs)
        pd->fg_tell = rs->fails != 0;   /* the miniport's failed-reset count, as it answered */
    if (got < sizeof *rs || (!guard && !held))
        return got;                 /* a QUERY: reads only, nothing more to note */
    pd->fg_bs = (rs->fifo[0].basesize & 0xffffu) | (rs->fifo[1].basesize << 16);
    pd->fg_owner = rs->owner_pid;
    if (held && rs->result == VCR_FG_RESET) {
        rs->result = VCR_FG_OWNED;
        rs->owner_pid = pd->fg_owner = pd->exclusive_pid;
    }
    if (guard && (rs->result == VCR_FG_RESET || rs->result == VCR_FG_RESET_FAILED))
        VcrDdEngineWasReset(pd, rs->result == VCR_FG_RESET);
    fg_log(pd, VCR_FG_AT_TOOL, rs->result);
    return got;
}

/* Diag\\D3DFastSetup (designs G48/G58, include/vcr_ioctl.h VCR_FS_*), armed
 * once the register window is mapped and the engine judged usable: the
 * IMPLEMENTED bits only (a reserved G58 part C bit armed on this build does
 * nothing), VERIFY and NORESERVE only with the credit itself, NOGUARD only
 * with G49's bit 2 or 3, and nothing at all on an engine that is off. Any
 * chip: the setup unit, sARGB (0x26c in the GPL h3 and h5 h3regs.h alike) and
 * status[4:0] are the Banshee's, the Voodoo3's and the VSA-100's. The credit's
 * reserve is the PCI FIFO low-water mark the chip holds (fifo_mark), read ONLY
 * when the credit is armed: with bit 1 clear this adds no register access at
 * all. The mark is NOT fixed for the PDEV's life - h5 Glide's hwcInitVideo
 * rewrites it at every grSstWinOpen from SST_PCI_LOWTHRESH (capped at 15) and
 * nothing restores it - so it is read again after every other user of the chip
 * (credit_follow). The credit is REFUSED, the rest of the word kept, on a FIFO
 * where a take of VCR_CR_TAKE_MAX would not fit above the whole reserve in an
 * empty FIFO (vcr_cr_fits: full < reserve + 12 - a dead bus's mark of 31, a
 * free count learned short): the proven path, never a reserve cut below the
 * mark. One line, 513 what 33: b = the bits armed, c = the word as read
 * (c & ~b: the bits not acted on - reserved, needing bit 1, or a refused
 * credit's), d = the reserve; the text adds the learned free count ("full"),
 * so a refusal says why. It names the armed bits, so it fits the ring's 95
 * characters whatever the word */
static void fast_arm(VCR_PDEV *pd, ULONG word)
{
    ULONG fast = pd->g2d_ok ? word & VCR_FS_IMPLEMENTED : 0, refused = 0;
    if (!(fast & VCR_FS_CREDIT))
        fast &= ~(VCR_FS_VERIFY | VCR_FS_NORESERVE);
    if (!(fast & (VCR_FS_STRIP | VCR_FS_AUTOSTRIP)))
        fast &= ~VCR_FS_NOGUARD;            /* the guard's test switch: none without 2 or 3 */
    vcr_cr_drop(&pd->cr);
    pd->cr.stale = 0;
    pd->cr.full = pd->g2d_fifo_full;
    pd->cr.reserve = 0;
    if ((fast & VCR_FS_CREDIT) && !(fast & VCR_FS_NORESERVE))
        pd->cr.reserve = fifo_mark(pd);
    if ((fast & VCR_FS_CREDIT) && !vcr_cr_fits(&pd->cr)) {
        fast &= ~(VCR_FS_CREDIT | VCR_FS_VERIFY | VCR_FS_NORESERVE);
        refused = 1;
    }
    pd->d3d_fast = fast;
    VcrDd(refused ? VCR_LV_WARN : VCR_LV_INFO, VCR_EV_DD_D3D, 33, fast, word, pd->cr.reserve,
          "armed: D3DFastSetup %x - credit %s, reserve %u, full %u, verify %s, sARGB %s, "
          "W1=W0 %s", fast, refused ? "REFUSED" : (fast & VCR_FS_CREDIT) ? "ON" : "off",
          pd->cr.reserve, pd->cr.full, (fast & VCR_FS_VERIFY) ? "ON" : "off",
          (fast & VCR_FS_PACKED) ? "ON" : "off", (fast & VCR_FS_W1SHARE) ? "ON" : "off");
    /* G49 part A (bit 2, default OFF): its own line, so the line above reads
     * as it always did for every word without it */
    if (fast & VCR_FS_STRIP)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 52, fast, word, (fast & VCR_FS_NOGUARD) ? 0 : 1,
              "armed: D3DFastSetup bit 2 - strip and fan continuation, S/W guard %s",
              (fast & VCR_FS_NOGUARD) ? "OFF (test only)" : "on");
    /* G49 part B (bit 3, default OFF, independent of bit 2): its own line too */
    if (fast & VCR_FS_AUTOSTRIP)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 54, fast, word, (fast & VCR_FS_NOGUARD) ? 0 : 1,
              "armed: D3DFastSetup bit 3 - autostrip of indexed lists, S/W guard %s",
              (fast & VCR_FS_NOGUARD) ? "OFF (test only)" : "on");
}

/* the registers, from the miniport - Voodoo only (the Bochs test backend
 * has no engine, and answers ERROR_INVALID_FUNCTION) */
void VcrDd2dInit(VCR_PDEV *pd)
{
    VIDEO_MEMORY req;
    VIDEO_PUBLIC_ACCESS_RANGES r;
    vcr_info info;
    DWORD rc;
    ULONG safe, feat, fastword = 0, cfword = 0, cfdev = 0, cfsli = 0;
    memset(&pd->cf, 0, sizeof pd->cf);  /* the Direct3D command FIFO: off (Diag\\D3DCmdFifo) */
    pd->pjRegs = NULL;
    pd->g2d_ok = pd->g2d_busy = 0;
    pd->text_off = 1;               /* engine text only when the miniport says so */
    pd->pat_on = pd->line_on = 0;   /* likewise patterns and lines */
    pd->tex_big = pd->tex_dxt = pd->tex_32 = pd->tex_ext = 0;  /* and the VSA-100 textures */
    pd->fifo_guard = 0;             /* and the stale command FIFO guard (G01) */
    pd->d3d_base = 0;               /* and the Direct3D baseline (G03) */
    pd->flip_wait = 0;              /* and the Direct3D flip wait (D3DSafe bit 4) */
    pd->trt = 0;                    /* and tiled render targets (D3DFeat bit 0) */
    pd->d3d_fast = 0;               /* and the vertex transport (D3DFastSetup: fast_arm) */
    pd->pal_guard = 0;              /* and the palette guard (Diag\\PalGuard, vcr_palguard.h) */
    if (!VcrIoctl(pd->hDriver, IOCTL_VCR_INFO, NULL, 0, &info, sizeof info, NULL)) {
        pd->g2d_disabled = (info.flags & VCR_INFO_F_NO_ACCEL2D) ? 1 : 0;
        pd->d3d_disabled = (info.flags & VCR_INFO_F_NO_D3D) ? 1 : 0;
        pd->no_texport = (info.flags & VCR_INFO_F_NO_TEXPORT) ? 1 : 0;
        pd->text_off = (info.flags & VCR_INFO_F_TEXT2D) ? 0 : 1;   /* default OFF */
        pd->pat_on = (info.flags & VCR_INFO_F_PAT2D) ? 1 : 0;       /* the miniport's call */
        pd->line_on = (info.flags & VCR_INFO_F_LINE2D) ? 1 : 0;
        pd->gamma_off = (info.flags & VCR_INFO_F_NO_GDIGAMMA) ? 1 : 0;   /* default ON */
        pd->pal_guard = (info.flags & VCR_INFO_F_PALGUARD) ? 1 : 0;      /* default OFF */
        pd->napalm = info.device == 0x0009;
        /* default OFF (positive flags - an older miniport never sets them) */
        pd->rt32 = pd->napalm && (info.flags & VCR_INFO_F_D3D32) ? 1 : 0;
        pd->reset3d = pd->napalm && (info.flags & VCR_INFO_F_RESET3D) ? 1 : 0;
        /* read here - DrvEnableSurface, before DrvGetDirectDrawInfo asks for
         * the heap - for every backend (default OFF: a positive flag) */
        pd->dd_heap_floor = (info.flags & VCR_INFO_F_DDHEAPFLOOR) ? 1 : 0;
        if (pd->rt32 || pd->reset3d)
            VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 16, pd->rt32, pd->reset3d, info.flags,
                  "armed: 32 bpp Direct3D %s (Diag\\D3D32), Glide 3D reset %s (Diag\\Reset3D)",
                  pd->rt32 ? "ON" : "off", pd->reset3d ? "ON" : "off");
        /* Diag\\D3DBigTex, bit by bit - VSA-100 only, like D3D32 */
        pd->tex_big = pd->napalm && (info.flags & VCR_INFO_F_BIGTEX) ? 1 : 0;
        pd->tex_dxt = pd->napalm && (info.flags & VCR_INFO_F_TEXDXT) ? 1 : 0;
        pd->tex_32 = pd->napalm && (info.flags & VCR_INFO_F_TEX32) ? 1 : 0;
        pd->tex_ext = pd->tex_big | pd->tex_dxt | pd->tex_32;
        if (pd->tex_ext)
            VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 18, pd->tex_big, pd->tex_dxt, pd->tex_32,
                  "armed (Diag\\D3DBigTex): textures to %u, DXT1/3/5 %s, A8R8G8B8 %s, "
                  "26-bit texture addresses", pd->tex_big ? 2048 : 256,
                  pd->tex_dxt ? "ON" : "off", pd->tex_32 ? "ON" : "off");
        /* Diag\\D3DSafe / D3DFeat (d3d-plan 2.0): appended FIELDS, so an older
         * miniport, whose vcr_info ends before them, arms nothing. Bit 0 is
         * the stale command FIFO guard, and the only thing that arms it; a
         * bit this build does not implement (a reserved one of a planned
         * item, or a free one) is named in the line and does nothing */
        /* the log gate (G52 A): from here on an event above the miniport's
         * LogLevel is dropped before it is formatted - an older miniport
         * leaves it at TRACE, i.e. every event sent as before */
        if (VCR_INFO_HAS(info, log_send))
            g_vcr_log_send = info.log_send;
        safe = VCR_INFO_HAS(info, d3dsafe) ? info.d3dsafe : 0;
        feat = VCR_INFO_HAS(info, d3dfeat) ? info.d3dfeat : 0;
        pd->fifo_guard = (safe & VCR_D3DSAFE_FIFO) ? 1 : 0;
        /* a new PDEV has heard nothing of a failed-reset count the miniport
         * may hold (its mode set's own GUARD answered the kernel): its first
         * check that reads both FIFOs off tells it, one QUERY */
        pd->fg_tell = pd->fifo_guard;
        /* bit 1, the Direct3D baseline (G03): VSA-100 only, like D3D32 - on a
         * Banshee/Voodoo3 its registers are reserved, so it never arms there */
        pd->d3d_base = pd->napalm && (safe & VCR_D3DSAFE_BASELINE) ? 1 : 0;
        /* bit 4, Direct3D waits out a pending flip (include/vcr_flip.h): any chip -
         * the flip and its completion rule are the same on all of them */
        pd->flip_wait = (safe & VCR_D3DSAFE_FLIPWAIT) ? 1 : 0;
        /* Diag\\D3DFeat bit 0, tiled render targets through private shadows
         * (vcr_tiledrt.h): VSA-100 only - the tiled 2D source/destination is
         * the VSA-100's (vendor DDBLT32.C); logged by the shadows themselves */
        pd->trt = pd->napalm && (feat & VCR_D3DFEAT_TILEDRT) ? 1 : 0;
        /* Diag\\D3DFeat bit 1, the frame profile counters (vcr_prof.h): any
         * chip - rdtsc and adds, logged with 513 what 28-32 every 256 flips */
        pd->prof_on = (feat & VCR_D3DFEAT_PROF) ? 1 : 0;
        vcr_prof_stop(&pd->prof);
        if (pd->prof_on)                /* VcrDd times its IOCTLs for the report */
            g_vcr_prof_any = 1;
        /* Diag\\D3DFastSetup (G48/G58): the word only, here - an appended
         * field, so an older miniport's shorter vcr_info arms nothing. It is
         * armed (fast_arm) once the register window below is mapped: the
         * credit's reserve is read from the chip. The default for an absent
         * Diag value is the MINIPORT's (VCR_FS_DEFAULT = 0x11 since
         * 2026-12-23): this DLL acts on the word it is given, 0 included */
        fastword = VCR_INFO_HAS(info, d3d_fastsetup) ? info.d3d_fastsetup : 0;
        /* Diag\\D3DCmdFifo (G47): likewise the word only - an appended field,
         * absent from an older miniport's vcr_info. Judged (VcrDdCfInit) once
         * the register window is mapped and the 2D engine tested */
        cfword = VCR_INFO_HAS(info, d3d_cmdfifo) ? info.d3d_cmdfifo : 0;
        cfdev = info.device;
        cfsli = VCR_INFO_HAS(info, sli_chips) ? info.sli_chips : 0;
        if (safe || feat)
            VcrDd(VCR_LV_INFO, VCR_EV_DD_ENGINE, VCR_DDE_ARMED, safe, feat,
                  safe & ~VCR_D3DSAFE_IMPLEMENTED,
                  /* the bits this build ignores travel in d (G01): the text
                   * must fit the ring's 95 characters whole */
                  "armed: Diag\\D3DSafe %x (stale command FIFO guard %s, D3D baseline %s), "
                  "Diag\\D3DFeat %x", safe, pd->fifo_guard ? "ON" : "off",
                  pd->d3d_base ? "ON" : "off", feat);
    }
    req.RequestedVirtualAddress = NULL;
    rc = VcrIoctl(pd->hDriver, IOCTL_VIDEO_QUERY_PUBLIC_ACCESS_RANGES, &req, sizeof req, &r,
                  sizeof r, NULL);
    if (rc || !r.VirtualAddress) {
        VcrDd(VCR_LV_INFO, VCR_EV_DD_2D, 1, rc, 0, 0, "no register window - 2D in software");
        return;
    }
    pd->pjRegs = (PUCHAR)r.VirtualAddress;
    /* the PCI FIFO's free count when empty: nothing of ours is queued yet */
    pd->g2d_fifo_full = fifo_free_when_empty(pd);
    pd->g2d_ok = pd->g2d_disabled || !pd->g2d_fifo_full ? 0 : 1;
    VcrDd(VCR_LV_INFO, VCR_EV_DD_2D, 1, pd->g2d_fifo_full, (ULONG)(ULONG_PTR)pd->pjRegs,
          pd->g2d_ok, "2D engine %s (registers at %p, FIFO free when empty %u)",
          pd->g2d_ok ? "on" : pd->g2d_disabled ? "off by registry" : "off: FIFO reads full",
          pd->pjRegs, pd->g2d_fifo_full);
    if (fastword)                       /* 0 (Diag 0, an older miniport): nothing read or logged */
        fast_arm(pd, fastword);
    if (cfword)                         /* absent (the default): nothing read, nothing logged */
        VcrDdCfInit(pd, cfword, cfdev, cfsli);
    if (pd->g2d_ok && !pd->text_off && !pd->text_mask)
        pd->text_mask = (PUCHAR)EngAllocMem(0, VCR_TEXT_MASK_BYTES, VCRDD_TAG);
    if (pd->g2d_ok)
        VcrDd(VCR_LV_INFO, VCR_EV_DD_2D, 11, !pd->text_off, pd->bpp, pd->text_mask != NULL,
              "text on the engine: %s", pd->text_off ? "off (Diag\\Accel2DText not 1, the default) - EngTextOut"
              : pd->text_mask ? "on" : "on, one blit per glyph (no mask buffer)");
}

void VcrDd2dTerm(VCR_PDEV *pd)
{
    VIDEO_MEMORY req;
    if (!pd->pjRegs)
        return;
    if (pd->cf.on)                      /* the Direct3D command FIFO off, its counters */
        VcrDdCfIdle(pd, VCR_CF_D_TERM);
    VcrDd2dSync(pd);
    req.RequestedVirtualAddress = pd->pjRegs;
    VcrIoctl(pd->hDriver, IOCTL_VIDEO_FREE_PUBLIC_ACCESS_RANGES, &req, sizeof req, NULL, 0,
             NULL);
    VcrDd(VCR_LV_INFO, VCR_EV_DD_2D, 2, pd->g2d_ops, 0, 0, "2D engine released after %u ops",
          pd->g2d_ops);
    pd->pjRegs = NULL;
    pd->g2d_ok = 0;
    if (pd->text_mask)
        EngFreeMem(pd->text_mask);
    pd->text_mask = NULL;
}
