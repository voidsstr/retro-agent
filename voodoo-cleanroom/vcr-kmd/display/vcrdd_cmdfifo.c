/*
 * vcrdd_cmdfifo.c - the Direct3D HAL's own command FIFO (Diag\\D3DCmdFifo,
 * design evidence/d3dplan_1112/designs/G47.md, phase 1a). NOT yet run on
 * silicon: every bit of the switch is off by default, and off, nothing in
 * this file is reached - each hook (vcrdd_3d.c, vcrdd_2d.c, vcrdd.c,
 * vcrdd_d3d.c, vcrdd_escape.c) tests pd->cf.on or pd->cf.armed first.
 *
 * Armed, chip 0 FETCHES the HAL's 3D register writes and triangles from a
 * ring in video memory, [0x18000, 0x117000) - Glide's window on a VSA-100 -
 * instead of taking them one uncached write at a time through its 31-entry
 * PCI FIFO with a status read whenever that might be short:
 *   - the target, state and clear writes are the proven code's, write for
 *     write: vcrdd_3d.c w3() collects them (VcrDdCfStage) while the ring is
 *     armed, and they go out as packet-1 packets, adjacent ascending registers
 *     merged, in exactly their order (include/vcr_cmdfifo.h vcr_cf_pack);
 *   - a triangle is ONE packet 3 (vcrdd_3d.c tri_pk3), the words the direct
 *     path writes to sVx .. sTow1, built before the first one is stored.
 * The ring's read pointer is read only when the ring is short. Every wait is
 * bounded: VCR_CF_SPIN_CAP register reads, one budget per call - except a
 * drain's read-pointer wait, which may hold a queued megabyte of the chip's
 * work: its SPIN_CAP counts reads WITHOUT PROGRESS and restarts while the
 * chip comes nearer the writer, VCR_CF_DRAIN_CAP reads in all (about 10 s on
 * .124, inside XP's display watchdog: include/vcr_cmdfifo.h
 * vcr_cf_drain_budget), and its idle tail has a SPIN_CAP of its own.
 *
 * TWO LEVELS (design 3.5). A CPU access to video memory needs the chip done
 * with it: VcrDd2dSync then DRAINS the ring (the read pointer at the write
 * position, the engine idle) and it stays armed. Any direct register writer
 * (VcrDdRoom - 2D, text, Blt, the Glide 3D reset; the texture flush; a tiled
 * render target's resolve or unresolve copy, vcrdd_trt.c), a Glide
 * hand-over, a harness escape, DrvAssertMode(FALSE), the teardown and the
 * last context gone DISARM it: a drain, then cmdFifo0 off. Direct and ring
 * writes are never mixed - an enabled cmdFifo0 nobody feeds makes PIO writes
 * vanish (G01). So with tiled render targets on (Diag\\D3DFeat bit 0, as
 * .124 runs) every fullscreen flip of a target the 3D engine drew, and every
 * Lock of one, disarms the ring and the next draw arms it again - counted
 * under its own reason (VCR_CF_D_TRT) until the copies go through the ring
 * (G47 phase 1b).
 *
 * A FAILURE (a stall, a read pointer out of the ring, an arm that reads back
 * wrong) logs 515 what 3 and 4, turns cmdFifo0 off, resets the engine
 * through the miniport (IOCTL_VCR_RESET_ENGINE, the proven reset) and leaves
 * the PDEV on the direct path: what it knew of the chip is forgotten (the fog
 * table, the FIFO credit's reserve) and g_vcr_eng_resets moves, so every
 * Direct3D context sends its target and state again (vcrdd_d3d.c prepare).
 * A reset that does not come back idle turns acceleration off - today's
 * outcome for a wedge. Neither goes through G01 (VcrDdEngineWasReset,
 * give_up): DrvAssertMode reaches this file, and G01 keeps its guard out of
 * reach of DrvAssertMode (tests/python/test_vcr_kmd_fifoguard.py). The ring
 * is never armed while a Glide program holds the chip (VCR_CF_R_OWNER), so
 * the reset here can never cut a live game's command stream.
 *
 * Integer only (-mgeneral-regs-only, like the rest of the DLL but vcrdd_3d.c):
 * the fence is one locked xchg, Glide's P6FENCE - it drains the write
 * combining buffers on P6 and K7 and needs no SSE.
 */
#include "vcrdd.h"

#define ARM_READS 64u           /* the arm's read-back: readPtrL until two reads agree */

static ULONG cf_rd(VCR_PDEV *pd, ULONG off)
{
    return *(volatile ULONG *)(pd->pjRegs + off);
}

static void cf_wr(VCR_PDEV *pd, ULONG off, ULONG v)
{
    *(volatile ULONG *)(pd->pjRegs + off) = v;
}

/* the fence: everything stored before it reaches the chip before anything
 * stored after it (fifo.c P6FENCE). Counted; resets the 64K-dword rule */
static void cf_fence(VCR_PDEV *pd)
{
    ULONG dummy = 0;
    __asm__ __volatile__("xchgl %%eax, %0" : "+m"(dummy) : : "eax", "memory");
    pd->cf.ring.since_fence = 0;
    pd->cf.cnt[VCR_CF_C_FENCES]++;
}

/* Diag\\D3DFeat bit 1 (the frame profile, include/vcr_prof.h): a wait on the
 * chip that the ring path makes counts where the direct path's does - the
 * read-pointer polls for room in the ring and the arm's reads in `room` (513
 * what 29; `reads` join its read count), a disarm's drain in `sync`. Log-only:
 * the clock and adds, never a register; nothing with the profile off */
static void cf_prof(VCR_PDEV *pd, ULONG k, vcr_cyc t0, ULONG reads)
{
    if (!pd->prof_on)
        return;
    if (k == VCR_PROF_ROOM)
        pd->prof.room_reads += reads;
    vcr_prof_add(&pd->prof, k, vcr_rdtsc() - t0);
}

static const char *cf_refusal(ULONG why)
{
    switch (why) {
    case VCR_CF_R_OFF:      return "off for this chip";
    case VCR_CF_R_FAILED:   return "an earlier failure";
    case VCR_CF_R_OWNER:    return "Glide holds the chip";
    case VCR_CF_R_SLI:      return "SLI/AA is live";
    case VCR_CF_R_ENGINE:   return "the 2D engine is off";
    case VCR_CF_R_FOREIGN:  return "a command FIFO is on";
    case VCR_CF_R_BUSY:     return "the chip is not idle";
    case VCR_CF_R_LAYOUT:   return "no room below the desktop";
    }
    return "?";
}

static const char *cf_failure(ULONG why)
{
    switch (why) {
    case VCR_CF_E_TOOBIG:   return "a request over 4 KB";
    case VCR_CF_E_STALL:    return "no room: the read pointer stalled";
    case VCR_CF_E_RANGE:    return "the read pointer left the ring";
    case VCR_CF_E_PACK:     return "a write no packet carries";
    case VCR_CF_E_VERIFY:   return "the read-back is wrong";
    case VCR_CF_E_DRAIN:    return "a drain stalled";
    case VCR_CF_E_IDLE:     return "never idle after a drain";
    }
    return "?";
}

/* an arm refused: once per reason per PDEV in the ring, every time in the counter */
static void cf_refused(VCR_PDEV *pd, ULONG why, ULONG bs0, ULONG bs1)
{
    vcr_cf *f = &pd->cf;
    f->cnt[VCR_CF_C_REFUSALS]++;
    if (why < 32 && !(f->refused_seen & (1u << why))) {
        f->refused_seen |= 1u << why;
        VcrDd(VCR_LV_WARN, VCR_EV_DD_CMDFIFO, VCR_CFE_REFUSED, why, bs0, bs1,
              "command FIFO refused: %s (cmdFifo0 %x, cmdFifo1 %x) - direct",
              cf_refusal(why), bs0, bs1);
    }
}

/* a failure: the fingerprint, cmdFifo0 off, the proven engine reset, and the
 * direct path for the rest of this PDEV (the file comment). `seen`: the read
 * pointer it was decided on (0 if none). Returns nothing - every caller
 * answers FALSE/NULL after it */
static void cf_fail(VCR_PDEV *pd, ULONG why, ULONG seen)
{
    vcr_cf *f = &pd->cf;
    ULONG st = cf_rd(pd, 0), amin = cf_rd(pd, VCR_CF_AMIN0), amax = cf_rd(pd, VCR_CF_AMAX0);
    ULONG depth = cf_rd(pd, VCR_CF_DEPTH0), holes = cf_rd(pd, VCR_CF_HOLES0);
    DWORD rc;
    f->cnt[VCR_CF_C_FAILS]++;
    if (why == VCR_CF_E_STALL || why == VCR_CF_E_DRAIN)
        f->cnt[VCR_CF_C_STALLS]++;
    VcrDd(VCR_LV_ERROR, VCR_EV_DD_CMDFIFO, VCR_CFE_FAILED, why, seen, st,
          "command FIFO failed: %s (readPtrL %x, status %x)", cf_failure(why), seen, st);
    VcrDd(VCR_LV_ERROR, VCR_EV_DD_CMDFIFO, VCR_CFE_PRINT, amin, amax,
          ((depth & 0xffffu) << 16) | (holes & 0xffffu),
          "command FIFO then: aMin %x aMax %x depth %x holes %x wofs %x",
          amin, amax, depth, holes, f->ring.wofs);
    cf_wr(pd, VCR_CF_BASESIZE0, 0);
    f->armed = 0;
    f->staging = 0;         /* VcrDdCfStage puts the swallow back when it was inside one */
    f->stage_n = 0;
    f->smode_ok = 0;
    f->failed = 1;
    rc = VcrIoctl(pd->hDriver, IOCTL_VCR_RESET_ENGINE, NULL, 0, NULL, 0, NULL);
    /* what this PDEV knew of the chip is gone - as after G01's reset
     * (vcrdd_2d.c VcrDdEngineWasReset): the fog table, the queued work, the
     * FIFO credit's reserve (read again at its next refill); every Direct3D
     * context sends its target and state again (prepare compares
     * g_vcr_eng_resets). Stores only */
    pd->fog_valid = 0;
    pd->g2d_busy = 0;
    vcr_cr_reserve_stale(&pd->cr);
    pd->cr.full = pd->g2d_fifo_full;
    g_vcr_eng_resets++;
    /* a reset that did not come back idle: a wedge's own outcome on the
     * direct path (vcrdd_2d.c give_up) - acceleration off for this PDEV, the
     * software paths from here. Not give_up itself: that is G01's way to its
     * guard, which DrvAssertMode must never reach */
    if (rc)
        pd->g2d_ok = 0;
    VcrDd(rc ? VCR_LV_ERROR : VCR_LV_WARN, VCR_EV_DD_CMDFIFO, VCR_CFE_RESET, !rc,
          f->cnt[VCR_CF_C_FAILS], rc,
          "command FIFO off after %u failure(s): engine reset %s", f->cnt[VCR_CF_C_FAILS],
          rc ? "NOT idle - acceleration off" : "idle - the direct path from here");
}

/* the read pointer, read until two reads in a row agree (it moves while the
 * chip fetches; Glide's HW_FIFO_PTR does the same) - out of *budget reads.
 * FALSE: the budget ran out first */
static BOOL cf_readptr(VCR_PDEV *pd, ULONG *budget, ULONG *rp)
{
    ULONG a, b;
    if (!*budget)
        return FALSE;
    (*budget)--;
    a = cf_rd(pd, VCR_CF_READPTRL0);
    while (*budget) {
        (*budget)--;
        b = cf_rd(pd, VCR_CF_READPTRL0);
        if (a == b) {
            *rp = a;
            return TRUE;
        }
        a = b;
    }
    *rp = a;
    return FALSE;
}

/* a read pointer the ring can trust: inside it (always), and - Diag\\D3DCmdFifo
 * bit 3 - not ahead of the writer */
static BOOL cf_trust(VCR_PDEV *pd, ULONG rp)
{
    if (!vcr_cf_readptr_sane(&pd->cf.ring, rp))
        return FALSE;
    return !pd->cf.paranoid || vcr_cf_readptr_plausible(&pd->cf.ring, rp);
}

/* room for ndw dwords at the write position: where to store them, NULL =
 * failed (cf_fail ran). No register read while the ring has room; short, a
 * fence (the chip must see what is written before we wait on it), then the
 * read pointer until it made room - one VCR_CF_SPIN_CAP budget for the whole
 * call, the wait timed as the profile's room (cf_prof); at the end of the
 * ring the JMP back to the base, fenced on both sides, at most once (a
 * request is at most 4 KB, a lap a megabyte) */
static volatile vcr_u32 *cf_ring_begin(VCR_PDEV *pd, ULONG ndw)
{
    vcr_cf *f = &pd->cf;
    ULONG budget = VCR_CF_SPIN_CAP, rp = 0, fenced = 0, wrapped = 0;
    vcr_cyc t0 = 0;
    for (;;) {
        int r = vcr_cf_check(&f->ring, ndw << 2);
        if (r == VCR_CF_OK)
            break;
        if (r == VCR_CF_TOOBIG) {
            cf_fail(pd, VCR_CF_E_TOOBIG, 0);
            return NULL;
        }
        if (r == VCR_CF_WRAP) {
            if (wrapped) {                      /* cannot happen: a lap holds any request */
                cf_fail(pd, VCR_CF_E_TOOBIG, 0);
                return NULL;
            }
            cf_fence(pd);
            f->va[f->ring.wofs >> 2] = f->ring.jmp;
            cf_fence(pd);
            vcr_cf_wrap(&f->ring);
            f->cnt[VCR_CF_C_WRAPS]++;
            wrapped = 1;
            continue;
        }
        if (!fenced) {
            t0 = pd->prof_on ? vcr_rdtsc() : 0;     /* D3DFeat bit 1: the clock only */
            cf_fence(pd);
            fenced = 1;
        }
        f->cnt[VCR_CF_C_POLLS]++;
        if (!cf_readptr(pd, &budget, &rp)) {
            cf_fail(pd, VCR_CF_E_STALL, rp);
            return NULL;
        }
        if (!cf_trust(pd, rp)) {
            cf_fail(pd, VCR_CF_E_RANGE, rp);
            return NULL;
        }
        vcr_cf_update_read(&f->ring, rp);
    }
    if (fenced)                 /* a wait that made room - a failure is not a measured wait */
        cf_prof(pd, VCR_PROF_ROOM, t0, VCR_CF_SPIN_CAP - budget);
    if (vcr_cf_fence_due(&f->ring, ndw))
        cf_fence(pd);
    return f->va + (f->ring.wofs >> 2);
}

/* ndw dwords WERE stored at the write position */
static void cf_end(VCR_PDEV *pd, ULONG ndw)
{
    vcr_cf *f = &pd->cf;
    vcr_cf_advance(&f->ring, ndw << 2);
    f->byte_rem += ndw << 2;
    f->cnt[VCR_CF_C_KB] += f->byte_rem >> 10;
    f->byte_rem &= 1023u;
    pd->g2d_busy = 1;
    if (f->paranoid)
        cf_fence(pd);
}

/* the collected register writes as packet-1 packets, built whole before the
 * first word is stored: the chip counts every store into the ring, so a
 * packet that could not be finished must never be begun */
static BOOL cf_stage_out(VCR_PDEV *pd)
{
    vcr_cf *f = &pd->cf;
    vcr_u32 out[VCR_CF_PACK_MAX];
    ULONG n = f->stage_n, ndw, i;
    volatile vcr_u32 *p;
    if (!n)
        return TRUE;
    f->stage_n = 0;
    ndw = vcr_cf_pack(f->stage, n, out);
    if (!ndw) {
        cf_fail(pd, VCR_CF_E_PACK, 0);
        return FALSE;
    }
    p = cf_ring_begin(pd, ndw);
    if (!p)
        return FALSE;
    for (i = 0; i < ndw; i++)
        p[i] = out[i];
    cf_end(pd, ndw);
    f->cnt[VCR_CF_C_PACKETS]++;
    return TRUE;
}

/* the switch, at VcrDd2dInit (the register window mapped, the engine tested).
 * word: Diag\\D3DCmdFifo as vcr_info carried it - never 0 here. On for this
 * PDEV: this chip's bit, the 2D engine, and the window clear of the desktop
 * (vcr_cf_layout_ok). Logged once: 515 what 9, c = 1 when on (the ring is
 * armed later, at the first Direct3D draw: 515 what 1) */
void VcrDdCfInit(VCR_PDEV *pd, ULONG word, ULONG device, ULONG sli_chips)
{
    vcr_cf *f = &pd->cf;
    ULONG desk = pd->pvRamBase && pd->pjScreen ? (ULONG)(pd->pjScreen - (PUCHAR)pd->pvRamBase) : 0;
    ULONG chip = vcr_cf_switch_on(word, pd->napalm);
    ULONG room = pd->pvRamBase && vcr_cf_layout_ok(desk, pd->cjVram);
    ULONG ignored = word & ~VCR_D3DCMDFIFO_IMPLEMENTED;
    f->word = word;
    f->paranoid = (word & VCR_D3DCMDFIFO_PARANOID) ? 1 : 0;
    f->bisect = (word & VCR_D3DCMDFIFO_BISECT) ? 1 : 0;
    f->thresh = device == 0x0003 ? VCR_CF_THRESH_H3 : VCR_CF_THRESH;
    f->sli_chips = sli_chips;
    f->on = chip && pd->g2d_ok && pd->pjRegs && room;
    if (f->on) {
        f->va = (volatile vcr_u32 *)((PUCHAR)pd->pvRamBase + VCR_CF_BASE);
        VcrDd(VCR_LV_INFO, VCR_EV_DD_CMDFIFO, VCR_CFE_SWITCH, word, 1, VCR_CF_SIZE,
              "Diag\\D3DCmdFifo %x: command FIFO on, ring at %x, %u KB (%x ignored)",
              word, VCR_CF_BASE, VCR_CF_SIZE >> 10, ignored);
        return;
    }
    /* off for this PDEV: the line says why (VCR_CF_R_LAYOUT's text for a
     * layout that leaves no room), and nothing else of this file runs */
    VcrDd(VCR_LV_INFO, VCR_EV_DD_CMDFIFO, VCR_CFE_SWITCH, word, 0, VCR_CF_SIZE,
          "Diag\\D3DCmdFifo %x unused: %s (desktop %x of %x)", word,
          !chip ? "not this chip's bit" : !pd->g2d_ok || !pd->pjRegs ? "the 2D engine is off"
          : cf_refusal(VCR_CF_R_LAYOUT), desk, (ULONG)pd->cjVram);
}

/* the arm (design 3.3): the direct path's own drain, then - the cheap tests
 * passed - both command FIFOs' baseSize and the idle rule; then the ten
 * stores of vcr_cf_init_seq and their read-back. Those reads (and the stores
 * between them) are the profile's room (cf_prof): with tiled render targets
 * an arm can come every frame. TRUE: armed, staging on */
BOOL VcrDdCfWant(VCR_PDEV *pd)
{
    vcr_cf *f = &pd->cf;
    vcr_regw w[10];
    ULONG why, bs0 = 0, bs1 = 0, run = 0, s = 0, i, n, budget = ARM_READS, rp = 0, depth, bs;
    ULONG reads = 0;
    vcr_cyc t0 = 0;
    if (f->armed)
        return TRUE;
    /* a swallow left by a failure part-way through a staged function ends
     * here: a new function begins, on the direct path */
    f->staging = f->stage_bad = 0;
    why = vcr_cf_arm_why(f->on, f->failed, pd->exclusive_pid != 0, f->sli_chips != 0, pd->g2d_ok,
                         0, 0, VCR_IDLE_READS);
    if (!why) {
        VcrDd2dSync(pd);                /* bounded; a give-up turns g2d_ok off */
        if (pd->g2d_ok) {
            t0 = pd->prof_on ? vcr_rdtsc() : 0;     /* D3DFeat bit 1: the clock only */
            bs0 = cf_rd(pd, VCR_CF_BASESIZE0);
            bs1 = cf_rd(pd, VCR_CF_BASESIZE1);
            /* just synced: idle within a few reads, or refused for this call */
            for (i = 0; i < 4 * VCR_IDLE_READS && run < VCR_IDLE_READS; i++) {
                s = cf_rd(pd, 0);
                run = vcr_idle_run(s, pd->g2d_fifo_full, run);
            }
            reads = 2 + i;
        }
        why = vcr_cf_arm_why(f->on, f->failed, pd->exclusive_pid != 0, f->sli_chips != 0,
                             pd->g2d_ok, bs0, bs1, run);
    }
    if (why) {
        if (reads)
            cf_prof(pd, VCR_PROF_ROOM, t0, reads);
        cf_refused(pd, why, bs0, bs1);
        return FALSE;
    }
    n = vcr_cf_init_seq(VCR_CF_BASE, VCR_CF_SIZE, f->thresh, w);
    for (i = 0; i < n; i++)
        cf_wr(pd, w[i].off, w[i].val);
    /* the read-back (Glide gsst.c "Initial fifo state is incorrect"); the
     * reads also make sure the stores reached the chip before any ring write */
    if (!cf_readptr(pd, &budget, &rp))
        rp = 0xffffffffu;
    depth = cf_rd(pd, VCR_CF_DEPTH0);
    bs = cf_rd(pd, VCR_CF_BASESIZE0);
    cf_prof(pd, VCR_PROF_ROOM, t0, reads + (ARM_READS - budget) + 2);
    if (!vcr_cf_init_ok(rp, depth, bs, VCR_CF_BASE, VCR_CF_SIZE)) {
        /* the ring never ran: off again, and no reset - nothing was queued */
        cf_wr(pd, VCR_CF_BASESIZE0, 0);
        f->failed = 1;
        f->cnt[VCR_CF_C_FAILS]++;
        VcrDd(VCR_LV_ERROR, VCR_EV_DD_CMDFIFO, VCR_CFE_FAILED, VCR_CF_E_VERIFY, rp, bs,
              "command FIFO arm read back wrong: readPtrL %x, baseSize %x, depth %x",
              rp, bs, depth);
        return FALSE;
    }
    vcr_cf_reset(&f->ring, VCR_CF_BASE, VCR_CF_SIZE);
    f->armed = f->staging = 1;
    f->stage_n = f->stage_bad = 0;
    f->smode_ok = 0;
    f->cnt[VCR_CF_C_ARMS]++;
    if (!f->first_logged) {
        f->first_logged = 1;
        VcrDd(VCR_LV_INFO, VCR_EV_DD_CMDFIFO, VCR_CFE_FIRST_ARM, VCR_CF_BASE, VCR_CF_SIZE, bs,
              "command FIFO armed: ring at %x, %u KB, baseSize %x read back", VCR_CF_BASE,
              VCR_CF_SIZE >> 10, bs);
    }
    return TRUE;
}

/* vcrdd_3d.c w3() while staging: one register write collected, in order.
 * The stage full (a caller that wrote more than its room check asked for):
 * out first. A failure part-way swallows the function's remaining writes -
 * never written direct with no room check - and its next room check answers
 * FALSE (VcrDdCfStageRoom) */
void VcrDdCfStage(VCR_PDEV *pd, ULONG off, ULONG v)
{
    vcr_cf *f = &pd->cf;
    if (f->stage_bad)
        return;
    if (f->stage_n >= VCR_CF_STAGE_MAX && !cf_stage_out(pd)) {
        f->staging = f->stage_bad = 1;
        return;
    }
    f->stage[f->stage_n].off = off;
    f->stage[f->stage_n].val = v;
    f->stage_n++;
    if (off == V3D_SSETUPMODE) {        /* packet 3's header carries the state's own */
        f->smode = v;
        f->smode_ok = 1;
    }
}

/* VcrDd3dRoom while staging: room in the stage for the n writes that follow
 * (out first when they would not fit - every packet is whole by itself, so a
 * function's writes may span two). FALSE: a failure, now or part-way through
 * this function - it stops, as it does when VcrDdRoom gives up */
BOOL VcrDdCfStageRoom(VCR_PDEV *pd, ULONG n)
{
    vcr_cf *f = &pd->cf;
    if (f->stage_bad || !f->armed) {
        f->staging = f->stage_bad = 0;
        return FALSE;
    }
    if (f->stage_n + n > VCR_CF_STAGE_MAX && !cf_stage_out(pd)) {
        f->staging = f->stage_bad = 0;
        return FALSE;
    }
    return TRUE;
}

/* a packet straight into the ring (vcrdd_3d.c tri_pk3): what was staged goes
 * out first, so the chip sees everything in the order it was written */
volatile vcr_u32 *VcrDdCfBegin(VCR_PDEV *pd, ULONG ndw)
{
    if (!pd->cf.armed)
        return NULL;
    if (pd->cf.stage_n && !cf_stage_out(pd))
        return NULL;
    return cf_ring_begin(pd, ndw);
}

void VcrDdCfEnd(VCR_PDEV *pd, ULONG ndw)
{
    cf_end(pd, ndw);
}

/* the end of a DrawPrimitives2 or Clear2 call: nothing left in the stage or
 * in a write-combining line while the chip waits on it; bit 4 (bisect):
 * drained, so no work runs ahead across calls */
void VcrDdCfFlush(VCR_PDEV *pd)
{
    vcr_cf *f = &pd->cf;
    if (!f->armed)
        return;
    if (f->stage_n && !cf_stage_out(pd))
        return;
    if (f->bisect) {
        VcrDd2dSync(pd);                /* armed: VcrDdCfDrain */
        return;
    }
    if (f->ring.since_fence)
        cf_fence(pd);
}

/* VcrDd2dSync while armed: the staged writes out, a fence, the read pointer
 * at the write position, then the engine idle (VcrDd2dSync's own rule, three
 * reads). TWO budgets (include/vcr_cmdfifo.h vcr_cf_drain_budget): the
 * read-pointer wait fails after VCR_CF_SPIN_CAP reads in which the chip came
 * no nearer the writer - a queued megabyte may be seconds of its work, and a
 * chip still fetching is no wedge - or VCR_CF_DRAIN_CAP reads in all; the
 * idle tail has a VCR_CF_SPIN_CAP of its own, VcrDd2dSync's. The ring stays
 * armed. FALSE: failed */
BOOL VcrDdCfDrain(VCR_PDEV *pd)
{
    vcr_cf *f = &pd->cf;
    ULONG budget = VCR_CF_SPIN_CAP, total = VCR_CF_DRAIN_CAP, had, idle = VCR_CF_SPIN_CAP;
    ULONG rp = 0, run = 0, s = 0;
    vcr_i32 left;
    if (!f->armed)
        return TRUE;
    if (f->stage_n && !cf_stage_out(pd))
        return FALSE;
    cf_fence(pd);
    left = vcr_cf_outstanding(&f->ring);
    for (;;) {
        had = budget;
        if (!cf_readptr(pd, &budget, &rp)) {
            cf_fail(pd, VCR_CF_E_DRAIN, rp);
            return FALSE;
        }
        total -= had - budget;
        if (!cf_trust(pd, rp)) {
            cf_fail(pd, VCR_CF_E_RANGE, rp);
            return FALSE;
        }
        vcr_cf_update_read(&f->ring, rp);
        if (vcr_cf_drained(&f->ring, rp))
            break;
        budget = vcr_cf_drain_budget(&f->ring, &left, budget, total);
    }
    while (idle && run < VCR_IDLE_READS) {
        idle--;
        s = cf_rd(pd, 0);
        run = vcr_idle_run(s, pd->g2d_fifo_full, run);
    }
    if (run < VCR_IDLE_READS) {
        cf_fail(pd, VCR_CF_E_IDLE, rp);
        return FALSE;
    }
    pd->g2d_busy = 0;
    f->cnt[VCR_CF_C_DRAINS]++;
    return TRUE;
}

/* before a direct register write: drained, then cmdFifo0 off (read back - an
 * enabled cmdFifo0 nobody feeds swallows the PIO writes that follow). The
 * drain, with work queued, is the profile's sync, as it is inside
 * VcrDd2dSync - reached here without it (VcrDdRoom, the texture flush, a
 * hand-over). FALSE: failed (the ring is off either way, and the engine was
 * reset) */
BOOL VcrDdCfDisarm(VCR_PDEV *pd, ULONG why)
{
    vcr_cf *f = &pd->cf;
    ULONG busy = pd->g2d_busy;
    vcr_cyc t0;
    if (!f->armed)
        return TRUE;
    t0 = pd->prof_on && busy ? vcr_rdtsc() : 0;    /* D3DFeat bit 1: the clock only */
    if (!VcrDdCfDrain(pd))
        return FALSE;
    if (busy)
        cf_prof(pd, VCR_PROF_SYNC, t0, 0);
    cf_wr(pd, VCR_CF_BASESIZE0, 0);
    if (cf_rd(pd, VCR_CF_BASESIZE0) & VCR_CMDFIFO_EN) {
        cf_fail(pd, VCR_CF_E_VERIFY, cf_rd(pd, VCR_CF_READPTRL0));
        return FALSE;
    }
    f->armed = f->staging = 0;
    f->smode_ok = 0;
    f->cnt[VCR_CF_C_DISARMS]++;
    if (why < VCR_CF_D_N)
        f->disarms[why]++;
    return TRUE;
}

void VcrDdQuiesce(VCR_PDEV *pd, ULONG why)
{
    if (pd->cf.armed)
        VcrDdCfDisarm(pd, why);
    VcrDd2dSync(pd);
}

/* the counters (515 what 6-8, and 10: the disarms by reason, in VCR_CF_D_*
 * order - b..d the three a frame can cost: direct, texflush, trt), when
 * anything was armed or failed since the last report - never per frame. Each
 * line fits the ring's 95 characters with every value at its widest
 * (tests/python/test_vcr_kmd_cmdfifo.py) - the eight reasons exactly */
static void cf_report(VCR_PDEV *pd)
{
    vcr_cf *f = &pd->cf;
    const vcr_u32 *k = f->cnt, *d = f->disarms;
    if (f->cnt[VCR_CF_C_ARMS] == f->reported_arms && f->cnt[VCR_CF_C_FAILS] == f->reported_fails)
        return;
    f->reported_arms = f->cnt[VCR_CF_C_ARMS];
    f->reported_fails = f->cnt[VCR_CF_C_FAILS];
    VcrDd(VCR_LV_INFO, VCR_EV_DD_CMDFIFO, VCR_CFE_COUNT_A, k[VCR_CF_C_ARMS], k[VCR_CF_C_DISARMS],
          k[VCR_CF_C_DRAINS], "command FIFO: %u arms, %u disarms, %u drains, %u wraps",
          k[VCR_CF_C_ARMS], k[VCR_CF_C_DISARMS], k[VCR_CF_C_DRAINS], k[VCR_CF_C_WRAPS]);
    VcrDd(VCR_LV_INFO, VCR_EV_DD_CMDFIFO, VCR_CFE_COUNT_B, k[VCR_CF_C_TRIS], k[VCR_CF_C_PACKETS],
          k[VCR_CF_C_KB], "command FIFO: %u triangles, %u state packets, %u KB, %u polls",
          k[VCR_CF_C_TRIS], k[VCR_CF_C_PACKETS], k[VCR_CF_C_KB], k[VCR_CF_C_POLLS]);
    VcrDd(VCR_LV_INFO, VCR_EV_DD_CMDFIFO, VCR_CFE_COUNT_C, k[VCR_CF_C_REFUSALS],
          k[VCR_CF_C_FENCES], k[VCR_CF_C_FAILS],
          "command FIFO: %u refused, %u fences, %u stalls, %u failed",
          k[VCR_CF_C_REFUSALS], k[VCR_CF_C_FENCES], k[VCR_CF_C_STALLS], k[VCR_CF_C_FAILS]);
    VcrDd(VCR_LV_INFO, VCR_EV_DD_CMDFIFO, VCR_CFE_DISARMS, d[VCR_CF_D_DIRECT],
          d[VCR_CF_D_TEXFLUSH], d[VCR_CF_D_TRT], "disarms %u/%u/%u/%u/%u/%u/%u/%u",
          d[VCR_CF_D_DIRECT], d[VCR_CF_D_TEXFLUSH], d[VCR_CF_D_ASSERT], d[VCR_CF_D_TERM],
          d[VCR_CF_D_GLIDE], d[VCR_CF_D_TOOL], d[VCR_CF_D_CTXGONE], d[VCR_CF_D_TRT]);
}

/* the last context gone, DrvAssertMode(FALSE), the teardown: the ring
 * stopped, then the counters */
void VcrDdCfIdle(VCR_PDEV *pd, ULONG why)
{
    VcrDdQuiesce(pd, why);
    cf_report(pd);
}

/* the SLI/AA chip count, again from the miniport: a live session reaches
 * every chip a ring write would be snooped by, so none arms during one */
void VcrDdCfSliRefresh(VCR_PDEV *pd)
{
    vcr_info info;
    if (!pd->cf.on)
        return;
    memset(&info, 0, sizeof info);
    if (!VcrIoctl(pd->hDriver, IOCTL_VCR_INFO, NULL, 0, &info, sizeof info, NULL) &&
        VCR_INFO_HAS(info, sli_chips))
        pd->cf.sli_chips = info.sli_chips;
}
