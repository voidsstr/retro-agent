/*
 * vcrmp_hw.c - hardware access for the vcr-kmd miniport.
 *
 * Two backends behind one interface:
 *   VCR_HW_VOODOO - Banshee / Voodoo 3 / VSA-100. 32-bit registers through the
 *                   kernel mapping of memBase0; VGA registers through the I/O
 *                   BAR (offsets 0xb0-0xdf = ports 0x3b0-0x3df), which is how
 *                   Glide's own cinit reaches them.
 *   VCR_HW_BOCHS  - QEMU std-vga (1234:1111): the Bochs dispi interface at
 *                   BAR2+0x500. It exists to prove the whole driver chassis in
 *                   a VM before anything runs on the Voodoo.
 *
 * Rules this file keeps, each paid for elsewhere on this project:
 *   - every poll loop is bounded and logs VCR_EV_TIMEOUT with the state it
 *     saw (a PCI read that never completes is the one hang nothing catches);
 *   - every mode-set register that matters is READ BACK and logged, so a
 *     mismatch is a log line rather than a black screen with no explanation.
 */
#include "vcrmp.h"
#include "../include/vcr_pciraw.h"
#include "../include/vcr_sli.h"
#include "../include/vcr_fifoguard.h"   /* the stale command FIFO guard (G01) */

/* ---- register access ----------------------------------------------------------- */

ULONG VcrRd(VCR_EXT *x, ULONG chip, ULONG off)
{
    if (chip >= x->nchips || !x->chip[chip].regs)
        return 0xffffffffu;
    return VideoPortReadRegisterUlong((PULONG)(x->chip[chip].regs + off));
}

void VcrWr(VCR_EXT *x, ULONG chip, ULONG off, ULONG v)
{
    if (chip >= x->nchips || !x->chip[chip].regs)
        return;
    VideoPortWriteRegisterUlong((PULONG)(x->chip[chip].regs + off), v);
}

static PUCHAR vga_port(VCR_EXT *x, ULONG port)
{
    if (x->backend == VCR_HW_BOCHS)
        return x->bochs_vga ? x->bochs_vga + (port - 0x3c0) : NULL;
    return x->io ? x->io + VCR_VGA(port) : NULL;
}

UCHAR VcrVgaRd(VCR_EXT *x, ULONG port)
{
    PUCHAR p = vga_port(x, port);
    if (!p)
        return 0xff;
    return x->backend == VCR_HW_BOCHS ? VideoPortReadRegisterUchar(p)
                                      : VideoPortReadPortUchar(p);
}

void VcrVgaWr(VCR_EXT *x, ULONG port, UCHAR v)
{
    PUCHAR p = vga_port(x, port);
    if (!p)
        return;
    if (x->backend == VCR_HW_BOCHS)
        VideoPortWriteRegisterUchar(p, v);
    else
        VideoPortWritePortUchar(p, v);
}

UCHAR VcrVgaIdxRd(VCR_EXT *x, ULONG port, UCHAR idx)
{
    VcrVgaWr(x, port, idx);
    return VcrVgaRd(x, port + 1);
}

void VcrVgaIdxWr(VCR_EXT *x, ULONG port, UCHAR idx, UCHAR v)
{
    VcrVgaWr(x, port, idx);
    VcrVgaWr(x, port + 1, v);
}

UCHAR VcrAttrRd(VCR_EXT *x, UCHAR idx)
{
    UCHAR v;
    (void)VcrVgaRd(x, VCR_VGA_IS1_R);           /* reset the index/data flip-flop */
    VcrVgaWr(x, VCR_VGA_ATTR_W, (UCHAR)(idx | 0x20));   /* keep the screen on */
    v = VcrVgaRd(x, VCR_VGA_ATTR_R);
    (void)VcrVgaRd(x, VCR_VGA_IS1_R);
    return v;
}

static void attr_wr(VCR_EXT *x, UCHAR idx, UCHAR v)
{
    (void)VcrVgaRd(x, VCR_VGA_IS1_R);
    VcrVgaWr(x, VCR_VGA_ATTR_W, idx);
    VcrVgaWr(x, VCR_VGA_ATTR_W, v);
}

/* ---- PCI config space ---------------------------------------------------------
 * Function 0 (the chip PnP gave us): the HAL. Functions 1-7: RAW mechanism #1
 * cycles, because the HAL does not probe them - the V5 6000's function-0
 * header has no multifunction bit, and HalGetBusDataByOffset reports its
 * three slave chips absent (measured on .124 with vcrprobe: raw cycles find
 * all four at bus 3 dev 0 fn 0-3). videoprt's VideoPortGetBusData is no help
 * either: for a PnP device it substitutes the adapter's own slot.
 * Raw cycles run with interrupts off; that does not exclude the HAL on
 * another CPU, which is acceptable for a UP box and rare config traffic. */

ULONG VcrPciSlot(ULONG dev, ULONG fn)
{
    return (dev & 0x1f) | ((fn & 7) << 5);
}

static ULONG raw_read(VCR_EXT *x, ULONG slot, ULONG off, ULONG size)
{
    ULONG d = vcr_pci_raw_read32(x->bus, slot & 0x1f, (slot >> 5) & 7, off & ~3u);
    ULONG sh = (off & 3) * 8;
    if (size == 4)
        return d;
    return (d >> sh) & (size == 1 ? 0xffu : 0xffffu);
}

ULONG VcrPciRead(VCR_EXT *x, ULONG slot, ULONG off, ULONG size)
{
    ULONG v = 0;
    if ((slot >> 5) & 7)
        return raw_read(x, slot, off, size);
    if (HalGetBusDataByOffset(VCR_PCIConfiguration, x->bus, slot, &v, off, size) != size)
        return 0xffffffffu;
    return v;
}

void VcrPciWrite(VCR_EXT *x, ULONG slot, ULONG off, ULONG v, ULONG size)
{
    if ((slot >> 5) & 7) {
        ULONG d = v, sh = (off & 3) * 8;
        if (size != 4) {
            ULONG m = (size == 1 ? 0xffu : 0xffffu) << sh;
            d = (vcr_pci_raw_read32(x->bus, slot & 0x1f, (slot >> 5) & 7, off & ~3u) & ~m) |
                ((v << sh) & m);
        }
        vcr_pci_raw_write32(x->bus, slot & 0x1f, (slot >> 5) & 7, off & ~3u, d);
        return;
    }
    HalSetBusDataByOffset(VCR_PCIConfiguration, x->bus, slot, &v, off, size);
}

static ULONG pci_read_bus(ULONG bus, ULONG slot, ULONG off)
{
    ULONG v = 0xffffffffu;
    if (HalGetBusDataByOffset(VCR_PCIConfiguration, bus, slot, &v, off, 4) != 4)
        return 0xffffffffu;
    return v;
}

/* ---- idle ------------------------------------------------------------------------ */

ULONG VcrHwWaitIdle(VCR_EXT *x, ULONG chip, ULONG loops)
{
    ULONG i, st = 0, idle_seen = 0;
    if (x->backend != VCR_HW_VOODOO)
        return 1;
    for (i = 0; i < loops; i++) {
        st = VcrRd(x, chip, VCR_R_STATUS);
        if (st == 0xffffffffu)
            break;                              /* the bus answered nothing */
        if (!(st & VCR_STATUS_BUSY)) {
            if (++idle_seen >= 3)               /* the vendor code wants it seen 3x */
                return 1;
        } else {
            idle_seen = 0;
        }
    }
    VLOG(VCR_LV_WARN, VCR_EV_IDLE_WAIT, st, i, 1, chip, "chip %u not idle", chip);
    return 0;
}

/* ---- engine reset ------------------------------------------------------------------
 * A Glide program that dies (or is killed) mid-frame leaves the 3D engine and
 * the command stream BUSY, and they stay busy: measured on .124, status 0xa5f
 * and a board that no later Glide program can open. This is the engine half of
 * Glide GPL cinit's h3InitResetAll(): graphics core, FBI FIFO, 2D and command
 * stream - NOT video, memory or VGA timing, so the desktop keeps scanning.
 * The command FIFO fetch is stopped first. */
ULONG VcrHwResetEngine(VCR_EXT *x, ULONG chip, const char *why)
{
    ULONG st0, mi0, mi1, idle;
    const ULONG eng = VCR_MI0_GRX_RESET | VCR_MI0_FBI_FIFO_RESET | VCR_MI0_2D_RESET;
    if (x->backend != VCR_HW_VOODOO || chip >= x->nchips || !x->chip[chip].regs)
        return 0;
    st0 = VcrRd(x, chip, VCR_R_STATUS);
    mi0 = VcrRd(x, chip, VCR_R_MISCINIT0);
    mi1 = VcrRd(x, chip, VCR_R_MISCINIT1);
    VcrWr(x, chip, VCR_CMD_BASESIZE0, 0);                 /* stop FIFO fetch */
    VcrWr(x, chip, VCR_R_MISCINIT1, mi1 | VCR_MI1_CMDSTREAM_RESET);
    VcrWr(x, chip, VCR_R_MISCINIT0, mi0 | eng);
    VideoPortStallExecution(10);
    VcrWr(x, chip, VCR_R_MISCINIT0, mi0 & ~eng);
    VcrWr(x, chip, VCR_R_MISCINIT1, mi1 & ~VCR_MI1_CMDSTREAM_RESET);
    idle = VcrHwWaitIdle(x, chip, 20000);
    VLOG(idle ? VCR_LV_WARN : VCR_LV_ERROR, VCR_EV_ENGINE_RESET, st0,
         VcrRd(x, chip, VCR_R_STATUS), idle, chip, "engine reset (%s): %s", why,
         idle ? "idle again" : "STILL BUSY");
    return idle;
}

/* ---- the stale command FIFO guard (G01) ----------------------------------------------
 * include/vcr_fifoguard.h has the failure (measured on .124, 2026-11-12), the
 * rules and the decision; this is the hardware half. One function answers
 * IOCTL_VCR_FIFO_GUARD (the display DLL's sites, vcrctl fifo) and the mode
 * set's own check on an idle chip (VcrFifoGuardKernel, Diag\D3DSafe bit 0 only):
 *  - read: chip 0's status and both CmdFifo blocks, and each slave's
 *    cmdFifo0.baseSize - the slaves are read, never reset (an SLI enable
 *    resets each slave's command stream itself);
 *  - who owns it: VcrGlideLiveOwners - a GUARD forgets the slots of dead
 *    processes (event 406 each), a QUERY forgets nothing;
 *  - decide: vcr_fifo_guard. Only its VCR_FG_RESET, and only for a GUARD,
 *    writes: cmdFifo1.baseSize = 0 when it is on (VcrHwResetEngine stops only
 *    cmdFifo0, and a FIFO the decision counts must go off too, or it reads
 *    stale again at every check), then the proven engine reset, then both
 *    baseSize words and the status are read back and judged
 *    (vcr_fifo_after_reset). VCR_FG_MAX_FAILS failed resets in a row stop the
 *    writes (GAVE_UP) until a check - a GUARD or a QUERY - finds both FIFOs
 *    off (vcr_fifo_fails_next): the display DLL's own checks that read both
 *    off reach this function as a QUERY at most (vcr_fifo_tell_off).
 * A QUERY writes no register and forgets no slot; its result is the decision
 * a GUARD would take now, so VCR_FG_RESET there means "a GUARD would reset".
 * The one thing it changes is that count: both off ends it, as for a GUARD.
 * StartIO only: videoprt's device lock serialises it with every other IOCTL,
 * MAP/UNMAP_GLIDE and the mode set included, so no slot appears between the
 * owner count and the reset, and x->procs and the fg_* counters need no lock
 * of their own. PASSIVE_LEVEL (the liveness lookup checks for itself). Never
 * from VcrTimer, HwResetHw or the display reset - an alt-tab away from a LIVE
 * fullscreen Glide game makes that reset too. */
static void fg_read(VCR_EXT *x, ULONG n, vcr_cmdfifo_regs *f)
{
    f->baseaddr = VcrRd(x, 0, VCR_CMD_BASEADDR(n));
    f->basesize = VcrRd(x, 0, VCR_CMD_BASESIZE(n));
    f->readptr = VcrRd(x, 0, VCR_CMD_READPTRL(n));
    f->amin = VcrRd(x, 0, VCR_CMD_AMIN(n));
    f->amax = VcrRd(x, 0, VCR_CMD_AMAX(n));
    f->depth = VcrRd(x, 0, VCR_CMD_DEPTH(n));
    f->holes = VcrRd(x, 0, VCR_CMD_HOLES(n));
}

static const char *fg_what(ULONG r)
{
    switch (r) {
    case VCR_FG_NOTHING:        return "both FIFOs off";
    case VCR_FG_RESET:          return "reset";
    case VCR_FG_OWNED:          return "live owner, not touched";
    case VCR_FG_SLI:            return "SLI/AA live, not touched";
    case VCR_FG_UNARMED:        return "on, unarmed, not touched";
    case VCR_FG_RESET_FAILED:   return "RESET FAILED";
    case VCR_FG_GAVE_UP:        return "GAVE UP, not touched";
    case VCR_FG_NO_BUS:         return "no bus, not touched";
    case VCR_FG_BAD_REQUEST:    return "bad request";
    case VCR_FG_NOT_VOODOO:     return "not a Voodoo";
    }
    return "?";
}

VP_STATUS VcrFifoGuard(VCR_EXT *x, const vcr_fifo_guard_req *rq, ULONG rqlen,
                       vcr_fifo_guard_res *rs)
{
    ULONG ok = rqlen >= sizeof *rq && rq->op <= VCR_FG_OP_GUARD;
    ULONG guard = ok && rq->op == VCR_FG_OP_GUARD;
    ULONG c, r, armed, idle, bs0 = 0, bs1 = 0, wrote = 0, lv, key, ended;
    ULONG was = x->fg_fails;                /* the failed-reset count this request found */

    VideoPortZeroMemory(rs, sizeof *rs);
    rs->size = sizeof *rs;
    rs->nchips = x->nchips;
    rs->sli_chips = x->sli_chips;
    if (!ok) {
        r = VCR_FG_BAD_REQUEST;             /* short, or an op this kernel does not know */
    } else if (x->backend != VCR_HW_VOODOO) {
        r = VCR_FG_NOT_VOODOO;              /* the QEMU bed: no command FIFO, nothing read */
    } else {
        rs->status_before = VcrRd(x, 0, VCR_R_STATUS);
        fg_read(x, 0, &rs->fifo[0]);
        fg_read(x, 1, &rs->fifo[1]);
        /* only the slaves VcrMultiInit mapped (glide_chips counts them): an
         * unmapped one reads 0xffffffff, which vcrctl would show as an ON
         * FIFO. The rest stay 0 and are not counted in slaves_read */
        for (c = 1; c < x->glide_chips && c < x->nchips && c < VCR_MAX_CHIPS; c++) {
            rs->slave_basesize[c - 1] = VcrRd(x, c, VCR_CMD_BASESIZE0);
            rs->slaves_read = c;
        }
        bs0 = rs->fifo[0].basesize;
        bs1 = rs->fifo[1].basesize;
        rs->owners = VcrGlideLiveOwners(x, guard, rs);    /* + owner_pid, forgotten, slot[] */
        armed = (x->d3dsafe & VCR_D3DSAFE_FIFO) || rq->where == VCR_FG_AT_TOOL;
        r = vcr_fifo_guard(armed, bs0, bs1, rs->owners, x->sli_chips, x->fg_fails);
        rs->basesize_after[0] = bs0;        /* = before unless the cure runs */
        rs->basesize_after[1] = bs1;
        if (guard && r == VCR_FG_RESET) {
            if (vcr_fifo_on(bs1))
                VcrWr(x, 0, VCR_CMD_BASESIZE1, 0);  /* cmdFifo1 off: the reset stops only 0 */
            idle = VcrHwResetEngine(x, 0, "stale command FIFO");
            wrote = 1;
            x->fg_resets++;
            rs->basesize_after[0] = VcrRd(x, 0, VCR_CMD_BASESIZE0);
            rs->basesize_after[1] = VcrRd(x, 0, VCR_CMD_BASESIZE1);
            r = vcr_fifo_after_reset(rs->basesize_after[0], rs->basesize_after[1], idle);
        } else if (guard && r != VCR_FG_NOTHING && r != VCR_FG_NO_BUS) {
            x->fg_refusals++;               /* OWNED, SLI, UNARMED, GAVE_UP: on, nothing written */
        }
        /* the give-up count: the cure ends it or adds to it, and a check that
         * found both FIFOs off - this QUERY or GUARD - ends a give-up */
        x->fg_fails = vcr_fifo_fails_next(x->fg_fails, r, wrote);
        rs->status_after = VcrRd(x, 0, VCR_R_STATUS);
    }
    rs->result = r;
    rs->resets = x->fg_resets;
    rs->fails = x->fg_fails;
    rs->refusals = x->fg_refusals;

    /* The log: every write at its own level; any other answer once per
     * distinct (op, result, baseSize words, owner), a repeat at TRACE - below
     * the default Diag\LogLevel - because the display DLL may ask at every
     * DrawPrimitives2 and Clear2 call, and the ring is 1024 entries by
     * default. The site is in the line but not in the key: an application
     * alternating Clear2 and DP2 would otherwise log every call. An
     * operator's VCR_FG_AT_TOOL request always logs at its own level, and so
     * does a check that ended a failed-reset count without writing. */
    ended = !wrote && was && !x->fg_fails;
    if (r == VCR_FG_RESET_FAILED)
        lv = VCR_LV_ERROR;
    else if (wrote || ended || r == VCR_FG_BAD_REQUEST)
        lv = VCR_LV_WARN;
    else if (!guard || r == VCR_FG_NOTHING || r == VCR_FG_NOT_VOODOO)
        lv = VCR_LV_DEBUG;
    else if (r == VCR_FG_GAVE_UP || r == VCR_FG_NO_BUS)
        lv = VCR_LV_WARN;
    else
        lv = VCR_LV_INFO;                   /* OWNED, SLI, UNARMED */
    key = 0x80000000u | (rq->op & 0xff) << 16 | (r & 0xff);
    if (!wrote && !ended && rq->where != VCR_FG_AT_TOOL && x->fg_memo[0] == key &&
        x->fg_memo[1] == bs0 && x->fg_memo[2] == bs1 && x->fg_memo[3] == rs->owner_pid) {
        lv = VCR_LV_TRACE;
    } else {
        x->fg_memo[0] = key;
        x->fg_memo[1] = bs0;
        x->fg_memo[2] = bs1;
        x->fg_memo[3] = rs->owner_pid;
    }
    if (wrote)
        VLOG(lv, VCR_EV_FIFO_GUARD, (rq->where & 0xff) | (r & 0xff) << 8,
             (bs0 & 0xffff) | (bs1 & 0xffff) << 16, rs->fifo[0].readptr, rs->owner_pid,
             "stale command FIFO %s @%u: baseSize %x/%x -> %x/%x, status %x -> %x",
             fg_what(r), rq->where, bs0, bs1, rs->basesize_after[0], rs->basesize_after[1],
             rs->status_before, rs->status_after);
    else
        VLOG(lv, VCR_EV_FIFO_GUARD, (rq->where & 0xff) | (r & 0xff) << 8,
             (bs0 & 0xffff) | (bs1 & 0xffff) << 16, rs->fifo[0].readptr, rs->owner_pid,
             "FIFO %s @%u: %s%s (owners %u sli %u fails %u -> %u pid %u/%u)",
             !ok ? "request" : guard ? "guard" : "query", rq->where,
             r == VCR_FG_RESET ? "a GUARD would reset" : fg_what(r),
             ended ? " - the failed-reset count ends" : "", rs->owners, x->sli_chips, was,
             x->fg_fails, rq->pid, rq->excl_pid);
    return NO_ERROR;
}

/* the mode set's own GUARD (voodoo_program, on an idle chip, armed only): a
 * request built here, in the context of whoever asked for the mode. It can
 * never arm itself: only VCR_FG_AT_TOOL arms without Diag\D3DSafe, and that
 * is an operator's request, never the kernel's. */
ULONG VcrFifoGuardKernel(VCR_EXT *x, ULONG where)
{
    vcr_fifo_guard_req rq;
    vcr_fifo_guard_res rs;

    VideoPortZeroMemory(&rq, sizeof rq);
    rq.size = sizeof rq;
    rq.op = VCR_FG_OP_GUARD;
    rq.where = where == VCR_FG_AT_TOOL ? 0 : where;
    rq.pid = (ULONG)(ULONG_PTR)PsGetCurrentProcessId();
    VcrFifoGuard(x, &rq, sizeof rq, &rs);
    return rs.result;
}

/* ---- discovery --------------------------------------------------------------------- */

static ULONG voodoo_fb_bytes(VCR_EXT *x)
{
    ULONG di0 = VcrRd(x, 0, VCR_R_DRAMINIT0);
    ULONG di1 = VcrRd(x, 0, VCR_R_DRAMINIT1);
    ULONG parts = (di0 & VCR_DI0_SGRAM_NUM_CHIPSETS) ? 8 : 4;
    ULONG part_mb, bytes;

    if (VCR_IS_NAPALM(x->device)) {
        part_mb = 1u << ((di0 & VCR_DI0_H5_SGRAM_TYPE_MASK) >> VCR_DI0_SGRAM_TYPE_SHIFT);
    } else {
        ULONG sgram = !(di1 & VCR_DI1_MCTL_TYPE_SDRAM);
        part_mb = 2;
        if (sgram && !(di0 & VCR_DI0_H4_SGRAM_TYPE))
            part_mb = 1;
    }
    bytes = parts * part_mb * 1024u * 1024u;
    VLOG(VCR_LV_INFO, VCR_EV_MEMSIZE, di0, di1, bytes, x->lfb_len,
         "fb %u MB (%u parts x %u MB), BAR1 %u MB", bytes >> 20, parts, part_mb,
         x->lfb_len >> 20);
    /* never claim more than half the LFB aperture (the upper half is tiled) */
    if (x->lfb_len && bytes > x->lfb_len / 2 && x->lfb_len >= 2 * (4u << 20))
        bytes = x->lfb_len / 2;
    return bytes;
}

static void find_slaves(VCR_EXT *x)
{
    ULONG dev = x->slot & 0x1f, fn, id;
    x->nchips = 1;
    for (fn = 1; fn < 8 && x->nchips < VCR_MAX_CHIPS; fn++) {
        ULONG slot = VcrPciSlot(dev, fn);
        id = VcrPciRead(x, slot, 0, 4);
        if (id == 0xffffffffu || (id & 0xffff) != x->vendor || (id >> 16) != x->device)
            continue;
        x->chip[x->nchips].slot = slot;
        x->chip[x->nchips].mmio_phys.QuadPart = VcrPciRead(x, slot, 0x10, 4) & ~0xfu;
        x->chip[x->nchips].lfb_phys.QuadPart = VcrPciRead(x, slot, 0x14, 4) & ~0xfu;
        x->chip[x->nchips].io_phys = VcrPciRead(x, slot, 0x18, 4) & ~0x3u;
        VLOG(VCR_LV_INFO, VCR_EV_CHIP_FOUND, x->nchips, (x->bus << 8) | slot,
             x->chip[x->nchips].mmio_phys.LowPart, x->chip[x->nchips].lfb_phys.LowPart,
             "slave chip %u at %u:%u.%u (BARs as found, not programmed)",
             x->nchips, x->bus, dev, fn);
        x->nchips++;
    }
}

static void find_hint_bridge(VCR_EXT *x)
{
    ULONG bus, dev;
    for (bus = 0; bus < x->bus + 1 && bus < 8; bus++)
        for (dev = 0; dev < 32; dev++) {
            ULONG id = pci_read_bus(bus, VcrPciSlot(dev, 0), 0);
            if (id == ((VCR_DEV_HINT_HB1 << 16) | VCR_PCI_VENDOR_HINT)) {
                ULONG buses = pci_read_bus(bus, VcrPciSlot(dev, 0), 0x18);
                VLOG(VCR_LV_INFO, VCR_EV_BRIDGE_FOUND, bus, dev, id, buses,
                     "HiNT HB1 bridge %u:%u (secondary bus %u)", bus, dev,
                     (buses >> 8) & 0xff);
                if (((buses >> 8) & 0xff) == x->bus) {
                    x->bridge_bus = bus;
                    x->bridge_slot = VcrPciSlot(dev, 0);
                    x->bridge_found = 1;
                }
            }
        }
}

VP_STATUS VcrHwDiscover(VCR_EXT *x)
{
    ULONG over;
    if (x->backend == VCR_HW_BOCHS) {
        ULONG id = x->dispi[0];
        x->nchips = 1;
        x->bochs_vram = (ULONG)x->dispi[0xa] << 16;
        if (!x->bochs_vram)
            x->bochs_vram = x->lfb_len;
        x->fb_per_chip = x->bochs_vram;
        x->caps.device_id = 0;
        x->caps.max_pixclk_khz = 400000;
        x->caps.twox_above_khz = 400000;
        x->caps.fb_bytes = x->fb_per_chip;
        x->caps.fb_reserved = 0;
        x->desktop_offset = 0;
        VLOG(VCR_LV_INFO, VCR_EV_MEMSIZE, id, 0, x->fb_per_chip, x->lfb_len,
             "bochs dispi id %x, %u MB", id, x->fb_per_chip >> 20);
        return (id >= 0xb0c0 && id <= 0xb0cf) ? NO_ERROR : ERROR_DEV_NOT_EXIST;
    }

    find_slaves(x);
    find_hint_bridge(x);
    /* The BIOS leaves a VSA-100 in its POWER-UP decode (membase0 128 MB,
     * membase1 256 MB on the V5 6000: cfgPciDecode 0x10). The vendor driver
     * and Glide's own GPL multi-chip code (dos_mode.c mapSlavePhysical:
     * "the board is still in its powerup config and we need to fiddle with
     * it") narrow it to 32 MB / 64 MB / 256 B (0x45) before 3D is used. Left
     * wide, our first Glide run hung the engine (measured on .124). */
    /* memBase1 decodes TWICE the chip's memory (linear half + tiled half):
     * 64 MB for 32 MB/chip, 128 MB in the V5 6000's 256 MB VBIOS mode (64 MB
     * a chip) - so the memory is sized FIRST (dramInit0/1 through memBase0,
     * which the narrowing does not move). It was narrowed to a fixed 64 MB,
     * which at 64 MB/chip would cut the tiled half off. A size the decode
     * cannot express leaves the power-up decode alone, loudly. */
    x->fb_per_chip = voodoo_fb_bytes(x);
    if (VCR_IS_NAPALM(x->device) && VcrDiagGet(L"FixPciDecode", 1)) {
        ULONG dec = VcrPciRead(x, x->slot, VCR_CFG_PCIDECODE, 4), want;
        int mb1 = vcr_pcidec_index(2ul * x->fb_per_chip);
        if (mb1 < 0 || x->fb_per_chip > (512u << 20)) {
            VLOG(VCR_LV_WARN, VCR_EV_PCI_DECODE, dec, dec, x->fb_per_chip, 0,
                 "master decode left at power-up: %u MB a chip has no 2x decode", 
                 x->fb_per_chip >> 20);
        } else if ((dec & VCR_PCIDEC_MB0_MASK) != VCR_PCIDEC_32MB ||
                   ((dec & VCR_PCIDEC_MB1_MASK) >> VCR_PCIDEC_MB1_SHIFT) != (ULONG)mb1) {
            want = (dec & ~(VCR_PCIDEC_MB0_MASK | VCR_PCIDEC_MB1_MASK | VCR_PCIDEC_IO_MASK)) |
                   VCR_PCIDEC_32MB | ((ULONG)mb1 << VCR_PCIDEC_MB1_SHIFT);
            VcrPciWrite(x, x->slot, VCR_CFG_PCIDECODE, want, 4);
            VLOG(VCR_LV_INFO, VCR_EV_PCI_DECODE, dec, want,
                 VcrPciRead(x, x->slot, VCR_CFG_PCIDECODE, 4), x->fb_per_chip,
                 "master decode narrowed (32 MB / %u MB = 2 x %u MB / 256 B)",
                 x->fb_per_chip >> 19, x->fb_per_chip >> 20);
        } else {
            VLOG(VCR_LV_DEBUG, VCR_EV_PCI_DECODE, dec, dec, dec, x->fb_per_chip,
                 "master decode already 32 MB / 2 x memory");
        }
    }
    /* pciInit0's PCI FIFO low-water threshold: the BIOS leaves 8, the vendor
     * driver runs every chip at 10 (golden, all 123 modes and every SLI
     * capture: 0x01841b28 vs our 0x01841320). The slaves inherit it through
     * initSlave's copy. The vendor's other extra bit, 11 (PCI I/O decode off),
     * is NOT taken: our VGA access goes through the I/O BAR. */
    if (VCR_IS_NAPALM(x->device)) {
        ULONG th = VcrDiagGet(L"PciLowThresh", 10), p0 = VcrRd(x, 0, VCR_R_PCIINIT0), p1;
        if (th <= 31 && ((p0 >> VCR_PI0_LOWTHRESH_SHIFT) & 0x1f) != th) {
            p1 = (p0 & ~(0x1fu << VCR_PI0_LOWTHRESH_SHIFT)) | (th << VCR_PI0_LOWTHRESH_SHIFT);
            VcrWr(x, 0, VCR_R_PCIINIT0, p1);
            VLOG(VCR_LV_INFO, VCR_EV_PCI_DECODE, p0, p1, VcrRd(x, 0, VCR_R_PCIINIT0), 0,
                 "pciInit0 PCI FIFO low threshold %u -> %u",
                 (p0 >> VCR_PI0_LOWTHRESH_SHIFT) & 0x1f, th);
        }
    }
    x->caps.device_id = x->device;
    x->caps.max_pixclk_khz = VCR_IS_NAPALM(x->device) ? 350000
                             : x->device == VCR_DEV_VOODOO3 ? 300000 : 270000;
    /* 2X mode, the vendor's rule (H5 h3modeset.c; golden capture: dacMode 0
     * at every mode .124's monitor offers) - see vcr_mode_compute(). */
    x->caps.twox_above_khz = VCR_IS_NAPALM(x->device) ? 262000 : 160000;
    x->caps.twox_htotal_chars = VCR_IS_NAPALM(x->device) ? 261 : 0;
    x->caps.fb_bytes = x->fb_per_chip;
    /* The desktop sits at the TOP of video memory, per mode (the vendor's
     * layout; vcr_desktop_offset()). It first sat at 1 MB - inside Glide's
     * command FIFO, which spans 96 KB .. ~1116 KB on VSA-100 (minihwc.c:
     * 96 KB pad + MAXFIFOSIZE_16MB): the desktop repaint after a game's mode
     * switch wrote into the live command stream and the engine hung (the
     * first Glide run on .124). Diag\\DesktopOffset (non-zero) pins it
     * instead. Glide needs its FIFO below the desktop: reserve it. */
    x->desktop_fixed = VcrDiagGet(L"DesktopOffset", 0) & ~0xfffu;
    x->desktop_offset = x->desktop_fixed;
    x->caps.fb_reserved = 0x118000;
    /* Overrides, so a golden-capture disagreement is fixed by a registry value
     * on the box before it is fixed in the table. */
    if ((over = VcrDiagGet(L"MaxPixclkKhz", 0)) != 0)
        x->caps.max_pixclk_khz = over;
    if ((over = VcrDiagGet(L"TwoXAboveKhz", 0)) != 0)
        x->caps.twox_above_khz = over;
    x->caps.napalm_vpc_extra = VcrDiagGet(L"NapalmVpcExtra", 0);
    x->lfbmemcfg_linear = VcrDiagGet(L"LfbMemoryConfig", 0x01803fff);
    return NO_ERROR;
}

/* ---- snapshots ----------------------------------------------------------------------- */

static const struct { USHORT off; const char *name; } k_regs[] = {
    { VCR_R_STATUS, "status" },           { VCR_R_PCIINIT0, "pciInit0" },
    { VCR_R_LFBMEMORYCONFIG, "lfbMemCfg" }, { VCR_R_MISCINIT0, "miscInit0" },
    { VCR_R_MISCINIT1, "miscInit1" },     { VCR_R_DRAMINIT0, "dramInit0" },
    { VCR_R_DRAMINIT1, "dramInit1" },     { VCR_R_AGPINIT, "agpInit" },
    { VCR_R_TMUGBEINIT, "tmuGbeInit" },   { VCR_R_VGAINIT0, "vgaInit0" },
    { VCR_R_VGAINIT1, "vgaInit1" },       { VCR_R_STRAPINFO, "strapInfo" },
    { VCR_R_PLLCTRL0, "pllCtrl0" },       { VCR_R_PLLCTRL1, "pllCtrl1" },
    { VCR_R_PLLCTRL2, "pllCtrl2" },       { VCR_R_DACMODE, "dacMode" },
    { VCR_R_VIDPROCCFG, "vidProcCfg" },   { VCR_R_VIDSCREENSIZE, "vidScreenSize" },
    { VCR_R_VIDDESKTOPSTARTADDR, "deskStart" },
    { VCR_R_VIDDESKTOPOVERLAYSTRIDE, "deskStride" },
    { VCR_R_VIDPIXELBUFTHOLD, "pixBufThold" },
};

void VcrHwSnapshotToLog(VCR_EXT *x, const char *why)
{
    ULONG i, c;
    if (x->backend != VCR_HW_VOODOO)
        return;
    for (c = 0; c < x->nchips; c++) {
        if (!x->chip[c].regs)
            continue;
        for (i = 0; i < sizeof k_regs / sizeof k_regs[0]; i++)
            VLOG(VCR_LV_DEBUG, VCR_EV_REG_SNAPSHOT, k_regs[i].off,
                 VcrRd(x, c, k_regs[i].off), c, 0, "%s chip%u %s", why, c, k_regs[i].name);
    }
    VLOG(VCR_LV_DEBUG, VCR_EV_REG_SNAPSHOT, 0x1a, VcrVgaIdxRd(x, VCR_VGA_CRTC_I, 0x1a),
         0, 0x3d4, "%s CR1A", why);
    VLOG(VCR_LV_DEBUG, VCR_EV_REG_SNAPSHOT, 0x1b, VcrVgaIdxRd(x, VCR_VGA_CRTC_I, 0x1b),
         0, 0x3d4, "%s CR1B", why);
}

void VcrHwSaveBootState(VCR_EXT *x)
{
    VCR_BOOTSTATE *b = &x->boot;
    ULONG i;
    if (x->backend != VCR_HW_VOODOO)
        return;
    b->vidproccfg = VcrRd(x, 0, VCR_R_VIDPROCCFG);
    b->dacmode = VcrRd(x, 0, VCR_R_DACMODE);
    b->pllctrl0 = VcrRd(x, 0, VCR_R_PLLCTRL0);
    b->vgainit0 = VcrRd(x, 0, VCR_R_VGAINIT0);
    b->vgainit1 = VcrRd(x, 0, VCR_R_VGAINIT1);
    b->miscinit0 = VcrRd(x, 0, VCR_R_MISCINIT0);
    b->lfbmemcfg = VcrRd(x, 0, VCR_R_LFBMEMORYCONFIG);
    b->desktopstart = VcrRd(x, 0, VCR_R_VIDDESKTOPSTARTADDR);
    b->stride = VcrRd(x, 0, VCR_R_VIDDESKTOPOVERLAYSTRIDE);
    b->screensize = VcrRd(x, 0, VCR_R_VIDSCREENSIZE);
    b->misc = VcrVgaRd(x, VCR_VGA_MISC_R);
    for (i = 0; i < sizeof b->crtc; i++)
        b->crtc[i] = VcrVgaIdxRd(x, VCR_VGA_CRTC_I, (UCHAR)i);
    for (i = 0; i < sizeof b->seq; i++)
        b->seq[i] = VcrVgaIdxRd(x, VCR_VGA_SEQ_I, (UCHAR)i);
    for (i = 0; i < sizeof b->gfx; i++)
        b->gfx[i] = VcrVgaIdxRd(x, VCR_VGA_GFX_I, (UCHAR)i);
    for (i = 0; i < sizeof b->attr; i++)
        b->attr[i] = VcrAttrRd(x, (UCHAR)i);
    b->saved = 1;
}

void VcrHwSnapshot(VCR_EXT *x, vcr_snapshot *s)
{
    ULONG c, i;
    VideoPortZeroMemory(s, sizeof *s);
    s->nchips = x->nchips;
    for (c = 0; c < x->nchips && c < VCR_MAX_CHIPS; c++) {
        vcr_chip_snapshot *k = &s->chip[c];
        for (i = 0; i < 64; i++) {
            k->ioregs[i] = x->chip[c].regs ? VcrRd(x, c, i * 4) : 0xffffffffu;
            k->cfg[i] = VcrPciRead(x, x->chip[c].slot, i * 4, 4);
        }
        if (c != 0)
            continue;       /* the I/O BAR decodes for the master only */
        k->misc = VcrVgaRd(x, VCR_VGA_MISC_R);
        for (i = 0; i < sizeof k->crtc; i++)
            k->crtc[i] = VcrVgaIdxRd(x, VCR_VGA_CRTC_I, (UCHAR)i);
        for (i = 0; i < sizeof k->seq; i++)
            k->seq[i] = VcrVgaIdxRd(x, VCR_VGA_SEQ_I, (UCHAR)i);
        for (i = 0; i < sizeof k->gfx; i++)
            k->gfx[i] = VcrVgaIdxRd(x, VCR_VGA_GFX_I, (UCHAR)i);
        for (i = 0; i < sizeof k->attr; i++)
            k->attr[i] = VcrAttrRd(x, (UCHAR)i);
    }
}

/* ---- CLUT -------------------------------------------------------------------------- */

/* xf86-video-tdfx retries both writes until they read back (up to 100x): the
 * DAC address/data pair is known to drop writes. Count the retries - a box that
 * needs them is telling us something about its bus. */
static ULONG clut_write(VCR_EXT *x, ULONG index, ULONG rgb)
{
    ULONG tries = 0;
    do {
        VcrWr(x, 0, VCR_R_DACADDR, index);
    } while (VcrRd(x, 0, VCR_R_DACADDR) != index && ++tries < 100);
    do {
        VcrWr(x, 0, VCR_R_DACDATA, rgb);
    } while (VcrRd(x, 0, VCR_R_DACDATA) != rgb && ++tries < 200);
    return tries;
}

static void clut_identity(VCR_EXT *x)
{
    ULONG i, retries = 0;
    for (i = 0; i < 512; i++) {
        ULONG v = i & 0xff;
        retries += clut_write(x, i, (v << 16) | (v << 8) | v);
    }
    VLOG(retries ? VCR_LV_WARN : VCR_LV_DEBUG, VCR_EV_PALETTE, 0, 512, retries, 0,
         "identity CLUT (both banks), %u retries", retries);
}

static vcr_u32 dac_rd(void *ctx, vcr_u32 off)
{
    return VcrRd((VCR_EXT *)ctx, 0, off);
}

static void dac_wr(void *ctx, vcr_u32 off, vcr_u32 v)
{
    VcrWr((VCR_EXT *)ctx, 0, off, v);
}

/* One CLUT entry, READ ONLY, dacAddr put back (vcr_clutread.h). Runs in
 * StartIO, so no kernel CLUT write (SET_COLOR_REGISTERS, the mode set) can
 * interleave. A failure is logged; a clean read is not (256 of them a shot). */
ULONG VcrHwClutRead(VCR_EXT *x, ULONG index, ULONG *rgb)
{
    vcr_dac_io io;
    vcr_u32 v = 0;
    int rc;
    io.ctx = x;
    io.rd = dac_rd;
    io.wr = dac_wr;
    rc = vcr_clut_read_entry(&io, index, &v);
    if (rc)
        VLOG(VCR_LV_WARN, VCR_EV_PALETTE, index, 1, (ULONG)rc, 1,
             "CLUT read of entry %u: %s%s", index,
             (rc & VCR_CLUT_E_ADDR) ? "dacAddr would not hold the index " : "",
             (rc & VCR_CLUT_E_RESTORE) ? "dacAddr NOT restored" : "");
    else
        *rgb = v;
    if (rc == VCR_CLUT_E_RESTORE)
        *rgb = v;               /* the entry is good; the log says what is not */
    return (ULONG)rc;
}

VP_STATUS VcrHwSetClut(VCR_EXT *x, const VIDEO_CLUT *clut, ULONG len)
{
    ULONG i, retries = 0;
    if (len < sizeof(VIDEO_CLUT) - sizeof(ULONG) ||
        len < sizeof(VIDEO_CLUT) - sizeof(ULONG) + clut->NumEntries * sizeof(ULONG) ||
        clut->FirstEntry + clut->NumEntries > 256)
        return ERROR_INVALID_PARAMETER;
    for (i = 0; i < clut->NumEntries; i++) {
        const VIDEO_CLUTDATA *d = &clut->LookupTable[i].RgbArray;
        ULONG idx = clut->FirstEntry + i;
        if (x->backend == VCR_HW_BOCHS) {
            VcrVgaWr(x, VCR_VGA_DAC_WI, (UCHAR)idx);
            VcrVgaWr(x, VCR_VGA_DAC_D, d->Red);
            VcrVgaWr(x, VCR_VGA_DAC_D, d->Green);
            VcrVgaWr(x, VCR_VGA_DAC_D, d->Blue);
        } else {
            retries += clut_write(x, idx, ((ULONG)d->Red << 16) |
                                          ((ULONG)d->Green << 8) | d->Blue);
        }
    }
    VLOG(retries ? VCR_LV_WARN : VCR_LV_TRACE, VCR_EV_PALETTE, clut->FirstEntry,
         clut->NumEntries, retries, 0, "palette");
    return NO_ERROR;
}

/* ---- mode set ------------------------------------------------------------------------ */

static void verify(VCR_EXT *x, ULONG off, ULONG want, ULONG mask, const char *name)
{
    ULONG got = VcrRd(x, 0, off);
    ULONG bad = (got & mask) != (want & mask);
    VLOG(bad ? VCR_LV_WARN : VCR_LV_DEBUG, VCR_EV_MODESET_REG, off, want, got, bad,
         "%s %s", name, bad ? "MISMATCH" : "ok");
}

static void verify_crtc(VCR_EXT *x, UCHAR idx, UCHAR want)
{
    UCHAR got = VcrVgaIdxRd(x, VCR_VGA_CRTC_I, idx);
    VLOG(got != want ? VCR_LV_WARN : VCR_LV_DEBUG, VCR_EV_MODESET_REG, 0x300 | idx,
         want, got, got != want, "CR%02x %s", idx, got != want ? "MISMATCH" : "ok");
}

static VP_STATUS voodoo_program(VCR_EXT *x, const vcr_modeset *m)
{
    ULONG i, v;

    /* Still busy here means a 3D client died mid-stream (a Glide program -
     * the display DLL's own 2D/D3D work is synced before every mode change):
     * reset it, or no later Glide program can open the board.
     * Idle is not proof of clean, though: a Glide program that closed while
     * the chip was not idle leaves its command FIFO ON and merely parked
     * (status 0x1f, idle), and every later Direct3D triangle is lost (G01,
     * vcr_fifoguard.h). With Diag\D3DSafe bit 0 the guard looks: reads only,
     * unless a FIFO is on, no live process holds a Glide mapping (a Glide
     * program's own opening and closing mode sets see its live mapping) and
     * SLI/AA is off (VcrSliOff ran before this). With the bit clear this
     * branch reads nothing - the mode set's traffic is exactly what it was. */
    if (!VcrHwWaitIdle(x, 0, 200000))
        VcrHwResetEngine(x, 0, "busy at mode set");
    else if (x->d3dsafe & VCR_D3DSAFE_FIFO)
        VcrFifoGuardKernel(x, VCR_FG_AT_MODESET);

    VcrWr(x, 0, VCR_R_MISCINIT1, VcrRd(x, 0, VCR_R_MISCINIT1) | VCR_MI1_CLUT_INVERT);
    /* keep VGA decode and the VGA base-address bits; set the extension bits */
    v = (VcrRd(x, 0, VCR_R_VGAINIT0) & (VCR_VGA0_LEGACY_DECODE | 0xffffc000u)) |
        m->vgainit0_set;
    VcrWr(x, 0, VCR_R_VGAINIT0, v);
    VcrVgaWr(x, VCR_VGA_WAKEUP, 1);
    VcrVgaIdxWr(x, VCR_VGA_CRTC_I, 0x11,
                (UCHAR)(VcrVgaIdxRd(x, VCR_VGA_CRTC_I, 0x11) & 0x7f));
    VcrWr(x, 0, VCR_R_VGAINIT1, VcrRd(x, 0, VCR_R_VGAINIT1) & 0x001fffffu);
    VcrWr(x, 0, VCR_R_VIDPROCCFG, m->vidproccfg & ~VCR_VPC_VIDEO_PROCESSOR_EN);
    VcrWr(x, 0, VCR_R_PLLCTRL0, m->pllctrl0);

    VcrVgaWr(x, VCR_VGA_MISC_W, m->misc);
    VcrVgaIdxWr(x, VCR_VGA_SEQ_I, 0, 0x01);         /* synchronous reset */
    for (i = 1; i < 5; i++)
        VcrVgaIdxWr(x, VCR_VGA_SEQ_I, (UCHAR)i, m->seq[i]);
    VcrVgaIdxWr(x, VCR_VGA_SEQ_I, 0, m->seq[0]);
    for (i = 0; i < 25; i++)
        VcrVgaIdxWr(x, VCR_VGA_CRTC_I, (UCHAR)i, m->crtc[i]);
    for (i = 0; i < 9; i++)
        VcrVgaIdxWr(x, VCR_VGA_GFX_I, (UCHAR)i, m->gfx[i]);
    for (i = 0; i < 21; i++)
        attr_wr(x, (UCHAR)i, m->attr[i]);
    (void)VcrVgaRd(x, VCR_VGA_IS1_R);
    VcrVgaWr(x, VCR_VGA_ATTR_W, 0x20);              /* palette on, video on */
    VcrVgaIdxWr(x, VCR_VGA_CRTC_I, 0x1a, m->crtc_ext[0]);
    VcrVgaIdxWr(x, VCR_VGA_CRTC_I, 0x1b, m->crtc_ext[1]);

    VcrWr(x, 0, VCR_R_DACMODE, m->dacmode);
    VcrWr(x, 0, VCR_R_VIDDESKTOPOVERLAYSTRIDE, m->stride);
    VcrWr(x, 0, VCR_R_VIDSCREENSIZE, m->vidscreensize);
    VcrWr(x, 0, VCR_R_VIDPIXELBUFTHOLD, 0x00010410);    /* vendor value, every mode */
    VcrWr(x, 0, VCR_R_VIDDESKTOPSTARTADDR, x->desktop_offset);
    /* Glide re-tiles the LFB and moves the Y origin; a linear desktop wants
     * the tile aperture pushed past the end of memory and no Y flip - the
     * vendor's own values for its linear (8 bpp) desktops, golden capture
     * (Diag\\LfbMemoryConfig overrides). */
    VcrWr(x, 0, VCR_R_LFBMEMORYCONFIG, x->lfbmemcfg_linear);
    VcrWr(x, 0, VCR_R_MISCINIT0, 0);
    clut_identity(x);
    VcrWr(x, 0, VCR_R_VIDPROCCFG, m->vidproccfg);

    verify(x, VCR_R_VIDPROCCFG, m->vidproccfg, 0xffffffffu, "vidProcCfg");
    verify(x, VCR_R_PLLCTRL0, m->pllctrl0, 0xffffu, "pllCtrl0");
    verify(x, VCR_R_DACMODE, m->dacmode, 0x1f, "dacMode");
    verify(x, VCR_R_VIDSCREENSIZE, m->vidscreensize, 0x00ffffffu, "vidScreenSize");
    verify(x, VCR_R_VIDDESKTOPOVERLAYSTRIDE, m->stride, 0x7fff, "deskStride");
    verify_crtc(x, 0x00, m->crtc[0x00]);
    verify_crtc(x, 0x06, m->crtc[0x06]);
    verify_crtc(x, 0x1a, m->crtc_ext[0]);
    verify_crtc(x, 0x1b, m->crtc_ext[1]);
    return NO_ERROR;
}

#define DISPI(x, i, v) ((x)->dispi[(i)] = (USHORT)(v))
static VP_STATUS bochs_program(VCR_EXT *x, const vcr_timing *t, ULONG bpp)
{
    DISPI(x, 4, 0);                                 /* ENABLE off */
    DISPI(x, 1, t->w);
    DISPI(x, 2, t->h);
    DISPI(x, 3, bpp);
    DISPI(x, 6, t->w);                              /* virtual width */
    /* virtual height: all of video memory, so a DirectDraw flip can put the
     * Y offset on any surface the heap holds (vcrmp_dd.c) */
    {
        ULONG stride = t->w * ((bpp + 7) / 8), vh = stride ? x->bochs_vram / stride : t->h;
        DISPI(x, 7, vh > 0xffff ? 0xffff : (vh < t->h ? t->h : vh));
    }
    DISPI(x, 8, 0);
    DISPI(x, 9, 0);
    DISPI(x, 4, 0x01 | 0x20 | 0x40);                /* on, 8-bit DAC, LFB */
    VLOG(VCR_LV_DEBUG, VCR_EV_MODESET_REG, 1, t->w, x->dispi[1], x->dispi[1] != t->w,
         "bochs xres");
    VLOG(VCR_LV_DEBUG, VCR_EV_MODESET_REG, 3, bpp, x->dispi[3], x->dispi[3] != bpp,
         "bochs bpp");
    return NO_ERROR;
}

VP_STATUS VcrHwSetMode(VCR_EXT *x, ULONG idx)
{
    const vcr_timing *t;
    vcr_modeset m;
    ULONG bpp, t0 = VcrMs();
    int rc;
    VP_STATUS st;

    if (idx >= x->nmodes)
        return ERROR_INVALID_PARAMETER;
    t = &vcr_timings[x->modes[idx].timing];
    bpp = x->modes[idx].bpp;
    rc = vcr_mode_compute(&x->caps, t, bpp, &m);
    if (rc) {
        VLOG(VCR_LV_ERROR, VCR_EV_MODESET_FAIL, idx, rc, 0, 0, "compute refused %ux%u",
             t->w, t->h);
        return ERROR_INVALID_PARAMETER;
    }
    VcrPhase(VCR_EV_MODESET_BEGIN, (t->w << 16) | t->h, (bpp << 16) | t->refresh,
             "mode set");
    /* whoever takes the display now, the slaves stop merging into it - this
     * is also the teardown of a Glide client that died with SLI on */
    VcrSliOff(x, "mode set");
    /* and with no SLI session, every slave keeps its DAC syncs tristated: a
     * slave driving HSYNC/VSYNC fights the master's and the monitor loses sync
     * (.124, 2026-09-27: Glide's close wrote 0 to each chip's cfgVideoCtrl0 -
     * dark screen, PC alive). The PCI_OP path now keeps the bits, and this
     * repairs whatever else left them clear. Reads only, unless one is wrong. */
    if (x->backend == VCR_HW_VOODOO && VCR_IS_NAPALM(x->device) && !x->sli_chips) {
        const ULONG keep = VCR_VC0_DAC_HSYNC_TRISTATE | VCR_VC0_DAC_VSYNC_TRISTATE;
        ULONG c, v;
        for (c = 1; c < x->nchips && c < VCR_MAX_CHIPS; c++) {
            v = VcrPciRead(x, x->chip[c].slot, VCR_CFG_VIDEOCTRL0, 4);
            if ((v & keep) != keep && v != 0xffffffffu) {
                VcrPciWrite(x, x->chip[c].slot, VCR_CFG_VIDEOCTRL0, v | keep, 4);
                VLOG(VCR_LV_WARN, VCR_EV_PCI_OP, c, VCR_CFG_VIDEOCTRL0, v | keep, v,
                     "slave %u was driving its syncs (cfgVideoCtrl0 %08x) - tristated again",
                     c, v);
            }
        }
    }
    VLOG(VCR_LV_INFO, VCR_EV_MODESET_BEGIN, t->w, t->h, bpp, t->refresh,
         "mode %u: %ux%ux%u@%u", idx, t->w, t->h, bpp, t->refresh);
    VLOG(VCR_LV_INFO, VCR_EV_MODESET_PLL, m.pix_khz_target, m.pix_khz_actual, m.pllctrl0,
         m.twox, "pll %u kHz -> %u kHz, refresh %u mHz", m.pix_khz_target,
         m.pix_khz_actual, m.refresh_mhz);

    if (x->backend == VCR_HW_VOODOO)
        x->desktop_offset = x->desktop_fixed ? x->desktop_fixed
                          : vcr_desktop_offset(x->fb_per_chip, m.stride, t->h);
    st = x->backend == VCR_HW_BOCHS ? bochs_program(x, t, bpp) : voodoo_program(x, &m);
    if (st != NO_ERROR)
        return st;
    x->cur_mode = (LONG)idx;
    x->cur_set = m;
    x->cur_stride = m.stride;
    x->dd_scan = x->desktop_offset;     /* scanning out the primary again */
    /* The flip deadline's achieved-refresh rule (include/vcr_flip.h) is OFF
     * unless Diag\FlipDeadline = 1: the default keeps the nominal-rate rule
     * the silicon runs were measured with. Read at every mode set, so a
     * DirectDraw application's own mode switch picks a change up. Never on
     * the VM backend - QEMU's std-vga has no PLL behind this number. */
    x->dd_refresh_mhz = x->backend == VCR_HW_VOODOO && VcrDiagGet(L"FlipDeadline", 0)
                        ? m.refresh_mhz : 0;
    VcrCursorApply(x);          /* a mode set rewrote vidProcCfg; Glide owned the memory */
    VLOG(VCR_LV_INFO, VCR_EV_MODESET_DONE, m.vidproccfg, m.vidscreensize, m.stride,
         (VcrMs() - t0) * 1000, "mode set done");
    VcrPhase(VCR_EV_MODESET_DONE, idx, 0, "mode set done");
    return NO_ERROR;
}

VP_STATUS VcrHwRestoreMode(VCR_EXT *x)
{
    if (x->cur_mode < 0)
        return ERROR_INVALID_PARAMETER;
    VLOG(VCR_LV_INFO, VCR_EV_VGA_RESTORE, x->cur_mode, 0, 0, 0,
         "re-programming mode %d after an exclusive owner", x->cur_mode);
    return VcrHwSetMode(x, (ULONG)x->cur_mode);
}

/* ---- the SLI/AA video path, from any IRQL ---------------------------------------
 * The accessor table vcrmp_sli.c's reset half runs on. Not vcrmp_multi.c's:
 * that one reaches the master through HalGetBusDataByOffset (callers must be
 * at IRQL <= DISPATCH_LEVEL; a bugcheck runs at HIGH_LEVEL) and logs through
 * VcrPhase (registry). Here every config cycle, the master's included, is a
 * raw mechanism #1 cycle with interrupts off (vcr_pciraw.h - the same SMP
 * caveat as every raw cycle this driver makes; .124 is one CPU), register
 * access is the kernel mapping, and the log is the ring alone: nothing
 * allocates, nothing waits, nothing touches the registry. A config cycle the
 * crashed code left half done (0xCF8 written, 0xCFC not) is simply
 * overwritten - that code never runs again. */
static ULONG rst_slot(VCR_EXT *x, vcr_u32 chip)
{
    return chip ? x->chip[chip].slot : x->slot;
}

static vcr_u32 rst_cfg_rd(void *ctx, vcr_u32 chip, vcr_u32 off)
{
    VCR_EXT *x = (VCR_EXT *)ctx;
    return chip < x->nchips ? raw_read(x, rst_slot(x, chip), off, 4) : 0xffffffffu;
}

static void rst_cfg_wr(void *ctx, vcr_u32 chip, vcr_u32 off, vcr_u32 v)
{
    VCR_EXT *x = (VCR_EXT *)ctx;
    ULONG slot;
    if (chip >= x->nchips)
        return;
    slot = rst_slot(x, chip);
    vcr_pci_raw_write32(x->bus, slot & 0x1f, (slot >> 5) & 7, off & ~3u, v);
}

static vcr_u32 rst_io_rd(void *ctx, vcr_u32 chip, vcr_u32 off)
{
    return VcrRd((VCR_EXT *)ctx, chip, off);        /* unmapped chip: ~0, no access */
}

static void rst_io_wr(void *ctx, vcr_u32 chip, vcr_u32 off, vcr_u32 v)
{
    VcrWr((VCR_EXT *)ctx, chip, off, v);            /* unmapped chip: skipped */
}

static vcr_u8 rst_vga_rd(void *ctx, vcr_u32 chip, vcr_u32 port)
{
    (void)chip;
    return VcrVgaRd((VCR_EXT *)ctx, port);
}

static void rst_vga_wr(void *ctx, vcr_u32 chip, vcr_u32 port, vcr_u8 v)
{
    (void)chip;
    VcrVgaWr((VCR_EXT *)ctx, port, v);
}

static void rst_stall(void *ctx, vcr_u32 us)
{
    (void)ctx;
    VideoPortStallExecution(us);
}

static void rst_log(void *ctx, vcr_u32 step, vcr_u32 chip, vcr_u32 reg, vcr_u32 val,
                    const char *what)
{
    (void)ctx;
    VLOG(VCR_LV_INFO, VCR_EV_SLI_STEP, step, chip, reg, val, "reset: %s", what);
}

/* Before the VGA restore: if the video path is SLI/AA's, give it back to the
 * master's own PLL. The HARDWARE is asked, not only x->sli_chips: a bugcheck
 * in the middle of an SLI enable (sli_chips is set when it returns), or an
 * SLI/AA the driver did not start (Glide's single-chip AA through PCI_OP
 * with Diag\SliAA = 1, or a Diag\AllowPoke config write), leaves
 * the flag at 0 with the master off its own clock. Outside SLI/AA the
 * master's cfgVideoCtrl0 is 0 (golden cfg0, ours and the vendor's), so any
 * other value means the path is not the plain one. */
static void sli_video_reset(VCR_EXT *x)
{
    vcr_sli_io io;
    vcr_u32 vc0;
    int rc;
    if (!VCR_IS_NAPALM(x->device) || !x->nchips)
        return;
    vc0 = rst_cfg_rd(x, 0, VCR_CFG_VIDEOCTRL0);
    if (!x->sli_chips && (vc0 == 0 || vc0 == 0xffffffffu))
        return;
    io.ctx = x;
    io.cfg_rd = rst_cfg_rd;
    io.cfg_wr = rst_cfg_wr;
    io.io_rd = rst_io_rd;
    io.io_wr = rst_io_wr;
    io.vga_rd = rst_vga_rd;
    io.vga_wr = rst_vga_wr;
    io.stall_us = rst_stall;
    io.log = rst_log;
    VLOG(VCR_LV_WARN, VCR_EV_SLI_DONE, 0, x->nchips, vc0, x->sli_chips,
         "reset: SLI/AA video path on (cfgVideoCtrl0 %08x, sli %u) - to the master's clock",
         vc0, x->sli_chips);
    rc = vcr_sli_reset_video(&io, x->nchips);
    x->sli_chips = 0;
    x->sli_active = 0;
    x->sli_result = rc;
    vc0 = rst_cfg_rd(x, 0, VCR_CFG_VIDEOCTRL0);
    VLOG(rc || vc0 ? VCR_LV_WARN : VCR_LV_INFO, VCR_EV_SLI_DONE, 0, x->nchips, (ULONG)rc, vc0,
         "reset: SLI/AA video path off -> %d, master cfgVideoCtrl0 now %08x", rc, vc0);
}

/* Back to what the BIOS left. Called from HwResetHw at bugcheck/shutdown time
 * (any IRQL, no allocation, no registry) and from RESET_DEVICE - which is
 * also the hand-off to VgaSave, so the VGA state has to be complete: why the
 * RESET_DEVICE shortcut that skipped it was rejected is at that IOCTL. */
void VcrHwResetToVga(VCR_EXT *x)
{
    VCR_BOOTSTATE *b = &x->boot;
    ULONG i;
    x->dd_refresh_mhz = 0;          /* no mode of ours: no achieved refresh */
    if (x->backend == VCR_HW_BOCHS) {
        if (x->dispi)
            DISPI(x, 4, 0);
        x->cur_mode = -1;
        return;
    }
    if (!b->saved || !x->chip[0].regs)
        return;
    /* the master's video clock must be its own PLL BEFORE pllCtrl0 is put
     * back, or the BIOS's text-mode clock goes to a PLL nothing scans from */
    sli_video_reset(x);
    VcrWr(x, 0, VCR_R_VIDPROCCFG, b->vidproccfg & ~VCR_VPC_VIDEO_PROCESSOR_EN);
    VcrWr(x, 0, VCR_R_DACMODE, b->dacmode);
    VcrWr(x, 0, VCR_R_PLLCTRL0, b->pllctrl0);
    VcrWr(x, 0, VCR_R_VGAINIT0, b->vgainit0);
    VcrWr(x, 0, VCR_R_VGAINIT1, b->vgainit1);
    VcrWr(x, 0, VCR_R_LFBMEMORYCONFIG, b->lfbmemcfg);
    VcrWr(x, 0, VCR_R_MISCINIT0, b->miscinit0);
    VcrWr(x, 0, VCR_R_VIDSCREENSIZE, b->screensize);
    VcrWr(x, 0, VCR_R_VIDDESKTOPOVERLAYSTRIDE, b->stride);
    VcrWr(x, 0, VCR_R_VIDDESKTOPSTARTADDR, b->desktopstart);
    VcrVgaWr(x, VCR_VGA_MISC_W, b->misc);
    VcrVgaIdxWr(x, VCR_VGA_SEQ_I, 0, 0x01);
    for (i = 1; i < sizeof b->seq; i++)
        VcrVgaIdxWr(x, VCR_VGA_SEQ_I, (UCHAR)i, b->seq[i]);
    VcrVgaIdxWr(x, VCR_VGA_SEQ_I, 0, b->seq[0]);
    VcrVgaIdxWr(x, VCR_VGA_CRTC_I, 0x11, (UCHAR)(b->crtc[0x11] & 0x7f));
    for (i = 0; i < sizeof b->crtc; i++)
        VcrVgaIdxWr(x, VCR_VGA_CRTC_I, (UCHAR)i, b->crtc[i]);
    for (i = 0; i < sizeof b->gfx; i++)
        VcrVgaIdxWr(x, VCR_VGA_GFX_I, (UCHAR)i, b->gfx[i]);
    for (i = 0; i < sizeof b->attr; i++)
        attr_wr(x, (UCHAR)i, b->attr[i]);
    (void)VcrVgaRd(x, VCR_VGA_IS1_R);
    VcrVgaWr(x, VCR_VGA_ATTR_W, 0x20);
    VcrWr(x, 0, VCR_R_VIDPROCCFG, b->vidproccfg);
    x->cur_mode = -1;
}

/* DPMS through dacMode, as tdfxfb blanks: bit 1 / bit 3 hold the syncs. */
void VcrHwPower(VCR_EXT *x, ULONG state)
{
    ULONG d, bits;
    if (x->backend != VCR_HW_VOODOO)
        return;
    bits = state == VideoPowerOn ? 0
         : state == VideoPowerStandBy ? VCR_DAC_DPMS_ON_HSYNC
         : state == VideoPowerSuspend ? VCR_DAC_DPMS_ON_VSYNC
         : (VCR_DAC_DPMS_ON_VSYNC | VCR_DAC_DPMS_ON_HSYNC);
    d = VcrRd(x, 0, VCR_R_DACMODE) & ~(VCR_DAC_DPMS_ON_VSYNC | VCR_DAC_DPMS_ON_HSYNC);
    VcrWr(x, 0, VCR_R_DACMODE, d | bits);
}
