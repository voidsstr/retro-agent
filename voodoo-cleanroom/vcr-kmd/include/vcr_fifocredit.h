/*
 * vcr_fifocredit.h - the PCI FIFO's free count spent as CREDIT by the
 * Direct3D HAL's register writes (Diag\D3DFastSetup bit 1, VCR_FS_CREDIT;
 * design evidence/d3dplan_1112/designs/G48.md). Off unless armed.
 *
 * Why. Every Direct3D vertex used to cost one uncached status read before its
 * 9/12/15 register writes (VcrDdRoom), so every triangle cost at least three.
 * Measured on .124 (System Shock 2, 1024x768x16, one chip, 2026-12-07, the
 * profile counters of include/vcr_prof.h): 3912 status reads a frame for
 * ~1058 triangles, and 3.86 ms of a 31.3 ms frame spent in them. A read must
 * wait for every posted write before it to cross the host bridge and the V5
 * 6000's HiNT bridge, then make the round trip; when the chip keeps up - small
 * triangles - it nearly always finds the FIFO empty (31 free) and changes
 * nothing. One read can pay for 21 writes instead.
 *
 * The rule. A status read that finds `free` entries empty may be followed by
 * up to free - r writes with no further read: with nobody else writing the
 * FIFO, the chip only DRAINS it in between, so what was free still is. r is
 * the RESERVE: pciInit0's PCI FIFO low-water mark (bits 6:2 on a VSA-100 - the
 * miniport programs 10, Diag\PciLowThresh, vcrmp_hw.c; bits 5:2 on a
 * Banshee/Voodoo3, h3 h3defs.h SST_PCI_LOWTHRESH = 0xF << 2). Below the mark
 * the chip RETRIES a PCI write instead of taking it (Napalm spec, pciInit0;
 * 3dfx's miniport: "PCI FIFO empty retries low water mark", H3.C), and a CPU
 * held on a retried uncached write is a wait no SPIN_CAP can bound - on a hung
 * chip it never ends. So the empty count never falls below r through our own
 * writes: the credit path is SAFER than the proven one, whose VcrDdRoom(n)
 * guarantees only free >= n and so writes into the retry zone whenever the
 * chip is the bottleneck (tests/native/test_vcr_kmd_fifocredit.c, the slow
 * chip). 3dfx's Voodoo Graphics Glide 2.x keeps exactly this reserve
 * (GR_CHECK_FOR_ROOM / _grReCacheFifo: fifoFree minus swFifoLWM).
 *
 * The reserve is the mark the chip HOLDS NOW, not the one it held at boot.
 * 3dfx's h5 Glide rewrites it: hwcInitVideo (GPL h5 minihwc.c, the "Temp
 * hack") sets pciInit0's mark at every grSstWinOpen from SST_PCI_LOWTHRESH -
 * the environment, or a REG_SZ under the Glide registry path - capped at 15,
 * and nothing puts it back. So every other user of the chip marks the reserve
 * STALE (vcr_cr_reserve_stale): each HWCEXT escape (a Glide session -
 * display/vcrdd_escape.c), a register poke, DrvAssertMode, an engine reset.
 * The next refill reads pciInit0 again before it trusts the reserve
 * (display/vcrdd_2d.c credit_follow): one register read per such event, none
 * per call, and none with the credit off.
 *
 * The credit runs only on a FIFO where every take fits above the WHOLE
 * reserve in an empty FIFO (vcr_cr_fits: full >= reserve + VCR_CR_TAKE_MAX).
 * A mark read back as 31 (a bad Diag\PciLowThresh, a dead bus), or a free
 * count learned short, leaves the credit OFF - the proven path, logged -
 * instead of cutting the reserve and spending entries below the mark. The
 * cut in vcr_cr_reserve_for is a backstop that no take of the emitters
 * reaches while the credit runs (tests/python/test_vcr_kmd_fastsetup.py pins
 * every ask against VCR_CR_TAKE_MAX).
 *
 * Where the credit dies (display/vcrdd_2d.c, display/vcrdd_d3d.c): any other
 * writer - VcrDdRoom's first statement (the 2D engine, text, the Glide release
 * reset), VcrDd2dSync's (before every CPU access to video memory, whose LFB
 * writes also take FIFO entries), give_up, every stale mark above (an engine
 * reset among them) - and the entry and every exit of DrawPrimitives2 and
 * Clear2: a credit never outlives the call that earned it, because between two
 * calls anything may write.
 *
 * Integer only and Win32-free, and it knows nothing about status[4:0]: the
 * caller reads the register and passes `free` (G47's command FIFO can reuse
 * it for its room to the read pointer). tests/native/test_vcr_kmd_fifocredit.c
 * compiles this header and drives it against a model FIFO.
 */
#ifndef VCR_FIFOCREDIT_H
#define VCR_FIFOCREDIT_H

#include "vcr_types.h"

typedef struct vcr_credit {
    vcr_u32 credit;     /* entries writable now with no status read */
    vcr_u32 held;       /* what the last refill claims is empty besides the credit - the
                         * verify check's claim: the reserve it kept back, or what the read
                         * found when that was less (a take of 0, VCR_FS_VERIFY). 0 after
                         * a drop - then nothing is claimed */
    vcr_u32 reserve;    /* empty entries never spent: the low-water mark, 0 with VCR_FS_NORESERVE */
    vcr_u32 full;       /* status[4:0] of an empty FIFO, learned at init (31 on .124) */
    vcr_u32 stale;      /* another user of the chip may have moved the mark: pciInit0 is
                         * read again before the next refill (vcr_cr_reserve_stale) */
    /* counters, CPU side only - they add no traffic. The 3D emitters' (VcrDd3dRoom)
     * in both modes, so an A/B's off arm counts with the same build */
    vcr_u32 reads;      /* status reads */
    vcr_u32 waits;      /* of those, the reads that found too little room */
    vcr_u32 entries;    /* entries reserved: room checked or charged (>= the writes made) */
    vcr_u32 misses;     /* verify reads that found fewer empty entries than claimed */
} vcr_credit;

/* the largest single take a 3D emitter asks VcrDd3dRoom for while the credit
 * runs: VcrDd3dState's 12 (display/vcrdd_3d.c - a render target's 7 or 9, the
 * fog table's and the baseline's 8, a texture flush's 7, a vertex a write at a
 * time). tests/python/test_vcr_kmd_fastsetup.py pins every ask against it */
#define VCR_CR_TAKE_MAX     12u

/* can the credit run on this FIFO at all: does every take fit above the
 * whole reserve in an EMPTY FIFO? Then the reserve is never cut, and no write
 * of ours meets fewer empty entries than the mark. 0: the credit stays off -
 * the proven path (display/vcrdd_2d.c asks at the arming and at every re-read
 * of the mark). On .124: 31 >= 10 + 12 */
static __inline int vcr_cr_fits(const vcr_credit *c)
{
    return c->full >= c->reserve + VCR_CR_TAKE_MAX;
}

/* the reserve a take of n keeps back: the low-water mark - cut to full - n
 * only for a take that could never be made above it. vcr_cr_fits rules that
 * out for every take the emitters ask, so the cut is a backstop: a take of
 * n <= full is never an endless spin (n > full never fits, as for VcrDdRoom) */
static __inline vcr_u32 vcr_cr_reserve_for(const vcr_credit *c, vcr_u32 n)
{
    vcr_u32 cap = c->full > n ? c->full - n : 0;
    return c->reserve < cap ? c->reserve : cap;
}

/* n entries out of the credit, with no status read: 1 = write them now;
 * 0 = not enough left (the credit is unchanged) */
static __inline int vcr_cr_charge(vcr_credit *c, vcr_u32 n)
{
    if (c->credit < n)
        return 0;
    c->credit -= n;
    c->entries += n;
    return 1;
}

/* a status read found `free` entries empty: 1 = n entries may be written now
 * and room - n more after them with no read (the credit); 0 = too few - read
 * again. n = 0 only re-bases the credit (the verify read). */
static __inline int vcr_cr_refill(vcr_credit *c, vcr_u32 free, vcr_u32 n)
{
    vcr_u32 r = vcr_cr_reserve_for(c, n), room = free > r ? free - r : 0;
    if (room < n)
        return 0;
    c->credit = room - n;
    /* the claim is never more than the read saw: a take of 0 (the verify
     * read) on a FIFO already below the reserve - the chip behind, or a
     * foreign write - claims what it found, so the next honest check does
     * not count that same event a second time (it claimed r until the
     * 2026-12-07 review) */
    c->held = r < free ? r : free;
    c->entries += n;
    return 1;
}

/* the invariant the credit rests on: with no other writer the chip only
 * drains the FIFO, so the empty entries a read finds are never fewer than the
 * credit still held plus the reserve the last refill kept. A read that finds
 * fewer saw a write nobody charged (VCR_FS_VERIFY counts it) */
static __inline int vcr_cr_honest(const vcr_credit *c, vcr_u32 free)
{
    return free >= c->credit + c->held;
}

/* another writer was (or may have been) there: no credit, and no claim */
static __inline void vcr_cr_drop(vcr_credit *c)
{
    c->credit = 0;
    c->held = 0;
}

/* another USER of the chip - a Glide session, a mode set, an engine reset, a
 * register poke - may have written the FIFO and moved the mark: no credit, no
 * claim, and pciInit0 read again before the next refill trusts the reserve.
 * Stores only: nothing is read here, armed or not */
static __inline void vcr_cr_reserve_stale(vcr_credit *c)
{
    vcr_cr_drop(c);
    c->stale = 1;
}

#endif /* VCR_FIFOCREDIT_H */
