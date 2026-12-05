/* test_vcr_kmd_fifoguard.c
 *
 * The stale command FIFO guard's decision (voodoo-cleanroom/vcr-kmd/include/
 * vcr_fifoguard.h: vcr_fifo_guard, vcr_fifo_after_reset, vcr_fifo_window /
 * vcr_fifo_overlaps, vcr_proc_verdict, vcr_fifo_blocked,
 * vcr_fifo_stall_recoverable, vcr_fifo_quiet, vcr_fifo_fails_next,
 * vcr_fifo_tell_off). G01 / docs/d3d-plan.md M1.1,
 * Diag\D3DSafe bit 0 (vcr_ioctl.h VCR_D3DSAFE_FIFO), 2026-12-04, clean-room
 * lane. Stage A: the header and this test land first and NOTHING CALLS THEM
 * YET - the miniport (voodoo_program, the guard IOCTL) and the display DLL
 * (unmap, ContextCreate, DP2 / Clear2 / SETRENDERTARGET, the 2D give-up)
 * follow behind the switch, default off.
 *
 * The failure, on .124 on 2026-11-12 (evidence/d3dplan_1112/onbox): a Glide
 * close on a board that was not idle skipped Glide's own "disable the CMD
 * fifo" (minihwc.c hwcRestoreVideo) and left chip 0's cmdFifo0 ON - baseAddr
 * 0x18, baseSize 0x1fe, readPtr parked at 0x2f624 (regs_after_windowed_1009.
 * txt). Every Direct3D triangle was lost (13 ok / 29 FAIL at 1024x768x32,
 * 40/40 on 09-28); a windowed device's surfaces inside the FIFO's window then
 * stalled the desktop's 2D engine (status 0xa1f). Nothing in the driver
 * could cure it: the mode set resets only a BUSY chip (vcrmp_hw.c
 * voodoo_program: !VcrHwWaitIdle -> VcrHwResetEngine) and a parked stale FIFO
 * reads 0x1f, idle; Reset3D refuses while the FIFO is on
 * (vcr_3dseq.h vcr_3d_reset_blocked). One busy-at-mode-set reset later the
 * same probe was 40/40.
 *
 * Each test pins the fixed answer AND the old one: the old rules are modelled
 * below exactly as the driver has them today.
 */
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_ioctl.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_fifoguard.h"

#define KB 1024u

/* vcrmp_hw.c voodoo_program today: VcrHwWaitIdle (BUSY clear, seen 3x; an
 * all-ones read is not idle) decides, and only a chip that fails it is reset */
static unsigned old_modeset_resets(unsigned status)
{
    return status == 0xffffffffu || (status & VCR_STATUS_BUSY) != 0;
}

/* vcrmp_hw.c VcrHwResetEngine: the one FIFO write is cmdFifo0.baseSize = 0 */
static void old_cure(unsigned bs0, unsigned bs1, unsigned *after0, unsigned *after1)
{
    (void)bs0;
    *after0 = 0;
    *after1 = bs1;
}

/* the cure the header asks for: cmdFifo1.baseSize = 0 when it is on, then the
 * engine reset (which stops cmdFifo0) */
static void new_cure(unsigned bs0, unsigned bs1, unsigned *after0, unsigned *after1)
{
    (void)bs0;
    *after0 = 0;
    *after1 = vcr_fifo_on(bs1) ? 0 : bs1;
}

TEST(the_offsets_are_the_ones_read_on_the_box) {
    /* regs_after_windowed_1009.txt read exactly these: 80020 = 0x18,
     * 80024 = 0x1fe, 8002c = 0x2f624, 80034 = 0x2f630, 8003c = 0xe000c,
     * 80044 = 0, 80048 = 0x22177, 80054 = 0 (cmdFifo1 off) */
    CHECK_EQ_U(VCR_CMD_BASEADDR(0), 0x80020u);
    CHECK_EQ_U(VCR_CMD_BASESIZE(0), 0x80024u);
    CHECK_EQ_U(VCR_CMD_READPTRL0, 0x8002cu);
    CHECK_EQ_U(VCR_CMD_AMIN0, 0x80034u);
    CHECK_EQ_U(VCR_CMD_AMAX0, 0x8003cu);
    CHECK_EQ_U(VCR_CMD_DEPTH0, 0x80044u);
    CHECK_EQ_U(VCR_CMD_HOLES0, 0x80048u);
    CHECK_EQ_U(VCR_CMD_BASEADDR(1), 0x80050u);
    CHECK_EQ_U(VCR_CMD_BASESIZE1, 0x80054u);
    CHECK_EQ_U(VCR_CMD_READPTRL(1), 0x8005cu);
    CHECK_EQ_U(VCR_CMD_HOLES(1), 0x80078u);
    /* the parametric form agrees with the names vcr_regs.h already had */
    CHECK_EQ_U(VCR_CMD_BASEADDR(0), VCR_CMD_BASEADDR0);
    CHECK_EQ_U(VCR_CMD_BASESIZE(0), VCR_CMD_BASESIZE0);
    /* baseSize and status bits (h3defs.h) */
    CHECK_EQ_U(VCR_CMDFIFO_EN, 0x100u);
    CHECK_EQ_U(VCR_CMDFIFO_AGP, 0x200u);
    CHECK_EQ_U(VCR_CMDFIFO_HOLES_OFF, 0x400u);
    CHECK_EQ_U(VCR_STATUS_FBI_BUSY, 0x80u);
    CHECK_EQ_U(VCR_STATUS_TMU_BUSY, 0x100u);
    CHECK_EQ_U(VCR_STATUS_GUI_BUSY, 0x400u);
    CHECK_EQ_U(VCR_STATUS_CMD0_BUSY, 0x800u);
    CHECK_EQ_U(VCR_STATUS_CMD1_BUSY, 0x1000u);
    /* 0xa1f, the stalled state: BUSY + CMD0, nothing else */
    CHECK_EQ_U(0xa1fu, VCR_STATUS_BUSY | VCR_STATUS_CMD0_BUSY | 0x1fu);
}

TEST(the_codes_are_fixed_and_the_designs_numbers_kept) {
    /* the IOCTL answer and the 309 / 514 log lines carry these numbers */
    CHECK_EQ_U(VCR_FG_NOTHING, 0);
    CHECK_EQ_U(VCR_FG_RESET, 1);
    CHECK_EQ_U(VCR_FG_OWNED, 2);
    CHECK_EQ_U(VCR_FG_SLI, 3);
    CHECK_EQ_U(VCR_FG_UNARMED, 4);
    CHECK_EQ_U(VCR_FG_RESET_FAILED, 5);
    CHECK_EQ_U(VCR_FG_GAVE_UP, 6);
    CHECK_EQ_U(VCR_FG_NO_BUS, 7);
    CHECK_EQ_U(VCR_FG_BAD_REQUEST, 8);
    CHECK_EQ_U(VCR_FG_NOT_VOODOO, 9);
    CHECK_EQ_U(VCR_FG_AT_UNMAP, 1);
    CHECK_EQ_U(VCR_FG_AT_MODESET, 2);
    CHECK_EQ_U(VCR_FG_AT_CONTEXT, 3);
    CHECK_EQ_U(VCR_FG_AT_DP2, 4);
    CHECK_EQ_U(VCR_FG_AT_STALL, 5);
    CHECK_EQ_U(VCR_FG_AT_TOOL, 6);
    /* the d3d-plan's own sites: one check per Clear2 call and at SETRENDERTARGET */
    CHECK_EQ_U(VCR_FG_AT_CLEAR2, 7);
    CHECK_EQ_U(VCR_FG_AT_SETRT, 8);
    CHECK_EQ_U(VCR_FG_MAX_RECOVERIES, 3);
    CHECK_EQ_U(VCR_FG_MAX_FAILS, 2);
    CHECK_EQ_U(VCR_D3DSAFE_FIFO, 1);
}

TEST(the_measured_window_holds_the_windowed_surfaces_not_the_fullscreen_ones) {
    unsigned lo, hi;
    vcr_fifo_window(0x18, 0x1fe, &lo, &hi);
    CHECK_EQ_U(lo, 0x18000u);
    CHECK_EQ_U(hi, 0x117000u);                  /* 255 pages: Glide's 0xff000 FIFO */
    /* the windowed probe (256x256 X8R8G8B8 + D24X8): target 0x40000, Z
     * 0x80000, the first texture at 0xc0000 - all inside */
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x40000, 256 * KB), 1);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x80000, 256 * KB), 1);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0xc0000, 8 * KB), 1);
    /* the fullscreen 1024x768x32 run: target 0x300000, Z 0x600000, textures
     * 0x900000 / 0x902000 - all outside, and its triangles were lost anyway:
     * the window is the escalation, an enabled FIFO alone stops the PIO */
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x300000, 3072 * KB), 0);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x600000, 3072 * KB), 0);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x900000, 8 * KB), 0);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x902000, 8 * KB), 0);
    /* the edges: a page ending at lo is outside, the last page inside */
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x17000, 4 * KB), 0);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x116000, 4 * KB), 1);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x117000, 4 * KB), 0);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x10000, 0x8000), 0);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x10000, 0x8001), 1);
    /* the GPL header's 4-bit size mask would give 15 pages and put the
     * measured readPtr 0x2f624 outside its own FIFO: the field is [7:0] */
    CHECK(0x2f624u >= 0x18000u + ((0x1feu & 0xfu) + 1u) * 4 * KB, "4 bits are too few");
    CHECK(vcr_fifo_overlaps(lo, hi, 0x2f624, 4), "readPtr inside the 8-bit window");
}

TEST(no_window_wraps_or_lies) {
    unsigned lo, hi;
    /* an AGP FIFO covers no video memory */
    vcr_fifo_window(0x18, 0x307, &lo, &hi);
    CHECK_EQ_U(lo, 0u);
    CHECK_EQ_U(hi, 0u);
    CHECK_EQ_U(vcr_fifo_overlaps(lo, hi, 0x18000, 4 * KB), 0);
    /* a base past 4 GB: empty, not truncated into a false window */
    vcr_fifo_window(0x100018, 0x1fe, &lo, &hi);
    CHECK_EQ_U(lo, hi);
    /* a ring that would run past 4 GB stops at the top instead of wrapping */
    vcr_fifo_window(0xfffff, 0x1ff, &lo, &hi);
    CHECK_EQ_U(lo, 0xfffff000u);
    CHECK_EQ_U(hi, 0xffffffffu);
    CHECK(hi > lo, "never reversed");
    /* the enable bit is not geometry: the same window off or on */
    vcr_fifo_window(0x18, 0x0fe, &lo, &hi);
    CHECK_EQ_U(lo, 0x18000u);
    CHECK_EQ_U(hi, 0x117000u);
    /* a surface whose end would wrap past 4 GB is judged without the sum */
    CHECK_EQ_U(vcr_fifo_overlaps(0x18000, 0x117000, 0xfffff000u, 0x2000), 0);
    CHECK_EQ_U(vcr_fifo_overlaps(0x18000, 0x117000, 0x10000, 0xffffffffu), 1);
    CHECK_EQ_U(vcr_fifo_overlaps(0x18000, 0x117000, 0x20000, 0), 0);   /* empty surface */
    CHECK_EQ_U(vcr_fifo_overlaps(0x5000, 0x5000, 0x5000, 4 * KB), 0);  /* empty window */
}

TEST(the_stale_fifo_on_an_idle_chip_is_reset_where_the_old_rule_left_it_on) {
    /* OLD: the mode set looked at the status only. The stale FIFO parked on an
     * idle chip (0x1f) was left on - the bug; a busy chip (0xa5f, the 10:12
     * modeseq) was reset - and that busy line stays exactly as it is. */
    CHECK_EQ_U(old_modeset_resets(0x1f), 0);
    CHECK_EQ_U(old_modeset_resets(0xa5f), 1);
    CHECK_EQ_U(old_modeset_resets(0xa1f), 1);
    /* NEW: the guard looks at the FIFO itself */
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 0, 0, 0), VCR_FG_RESET);
    /* Reset3D could never have cured it: it refuses while the FIFO is on -
     * and is free to run once the guard has turned it off */
    CHECK_EQ_U(vcr_3d_reset_blocked(VCR_IDLE_READS, 0x1fe), VCR_R3D_CMDFIFO);  /* chip read idle */
    CHECK_EQ_U(vcr_3d_reset_blocked(VCR_IDLE_READS, 0), 0);
    /* the normal case: both off, nothing to do */
    CHECK_EQ_U(vcr_fifo_guard(1, 0, 0, 0, 0, 0), VCR_FG_NOTHING);
    CHECK_EQ_U(vcr_fifo_guard(0, 0, 0, 0, 0, 0), VCR_FG_NOTHING);
}

TEST(a_live_owner_live_sli_or_the_switch_off_is_never_reset) {
    /* the trigger is the owner's exit: a live mapping refuses */
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 1, 0, 0), VCR_FG_OWNED);
    /* SLI/AA live: a master reset would reach the snooping slaves */
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 0, 4, 0), VCR_FG_SLI);
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 0, 2, 0), VCR_FG_SLI);
    /* the switch off: today's behaviour, before owners are even counted */
    CHECK_EQ_U(vcr_fifo_guard(0, 0x1fe, 0, 0, 0, 0), VCR_FG_UNARMED);
    CHECK_EQ_U(vcr_fifo_guard(0, 0x1fe, 0, 3, 4, 0), VCR_FG_UNARMED);
    /* an owner AND SLI: the owner is named */
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 1, 4, 0), VCR_FG_OWNED);
    /* the failure cap never overrides a refusal */
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 1, 0, VCR_FG_MAX_FAILS), VCR_FG_OWNED);
}

TEST(the_enable_bit_alone_decides_and_cmdfifo1_counts) {
    CHECK_EQ_U(vcr_fifo_on(0x0fe), 0);          /* a size with no enable: off */
    CHECK_EQ_U(vcr_fifo_on(0x100), 1);
    CHECK_EQ_U(vcr_fifo_on(0x307), 1);          /* AGP */
    CHECK_EQ_U(vcr_fifo_on(0x5fe), 1);          /* hole counting off */
    CHECK_EQ_U(vcr_fifo_guard(1, 0x0fe, 0x0fe, 0, 0, 0), VCR_FG_NOTHING);
    /* cmdFifo1 on alone is a stale FIFO too */
    CHECK_EQ_U(vcr_fifo_guard(1, 0, 0x100, 0, 0, 0), VCR_FG_RESET);
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0x100, 0, 0, 0), VCR_FG_RESET);
    CHECK_EQ_U(vcr_fifo_guard(0, 0, 0x100, 0, 0, 0), VCR_FG_UNARMED);
}

TEST(a_cure_that_leaves_cmdfifo1_on_is_a_failure_not_a_loop) {
    /* d3d-plan M1.1 (d): the cure must clear cmdFifo1 too. VcrHwResetEngine
     * stops cmdFifo0 only; with cmdFifo1 on, the OLD cure leaves it on and
     * the next check decides RESET again - at every DP2 call, forever. */
    unsigned a0, a1, i, resets, fails;
    old_cure(0x1fe, 0x100, &a0, &a1);
    CHECK_EQ_U(a0, 0u);
    CHECK_EQ_U(a1, 0x100u);
    CHECK_EQ_U(vcr_fifo_guard(1, a0, a1, 0, 0, 0), VCR_FG_RESET);    /* the loop */
    for (i = 0, resets = 0; i < 10; i++)
        if (vcr_fifo_guard(1, a0, a1, 0, 0, 0) == VCR_FG_RESET)
            resets++;
    CHECK_EQ_U(resets, 10u);                    /* unbounded without a post-check */
    /* NEW: the post-check calls that cure a failure, and the cap stops it */
    CHECK_EQ_U(vcr_fifo_after_reset(a0, a1, 1), VCR_FG_RESET_FAILED);
    for (i = 0, resets = 0, fails = 0; i < 10; i++) {
        if (vcr_fifo_guard(1, a0, a1, 0, 0, fails) != VCR_FG_RESET)
            continue;
        resets++;
        if (vcr_fifo_after_reset(a0, a1, 1) == VCR_FG_RESET_FAILED)
            fails++;
    }
    CHECK_EQ_U(resets, VCR_FG_MAX_FAILS);
    CHECK_EQ_U(vcr_fifo_guard(1, a0, a1, 0, 0, fails), VCR_FG_GAVE_UP);
    /* the cure that stops both is a reset - and the next check finds nothing */
    new_cure(0x1fe, 0x100, &a0, &a1);
    CHECK_EQ_U(a0, 0u);
    CHECK_EQ_U(a1, 0u);
    CHECK_EQ_U(vcr_fifo_after_reset(a0, a1, 1), VCR_FG_RESET);
    CHECK_EQ_U(vcr_fifo_guard(1, a0, a1, 0, 0, 0), VCR_FG_NOTHING);
    /* a FIFO 1 that was off is not written: the new cure leaves it as read */
    new_cure(0x1fe, 0x0fe, &a0, &a1);
    CHECK_EQ_U(a1, 0x0feu);
    /* both off but the chip stayed busy: still a failure */
    CHECK_EQ_U(vcr_fifo_after_reset(0, 0, 0), VCR_FG_RESET_FAILED);
    /* one retry, then nothing written */
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 0, 0, 1), VCR_FG_RESET);
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 0, 0, 2), VCR_FG_GAVE_UP);
}

TEST(a_give_up_ends_when_any_check_finds_both_fifos_off) {
    /* review round 2: VCR_FG_MAX_FAILS failed resets in a row stop the writes
     * (GAVE_UP) "until a check finds both FIFOs off". The display DLL's check
     * finds both off from its OWN two reads and decides NOTHING without asking
     * the miniport, and the miniport ended the count only on a GUARD's
     * NOTHING - which never came. So one give-up outlived the FIFO it was
     * about and refused every later stale FIFO. */
    unsigned fails = 0, local, r, round1_fails;
    /* two cures that did not take (cmdFifo1 stuck on, say) */
    fails = vcr_fifo_fails_next(fails, VCR_FG_RESET_FAILED, 1);
    CHECK_EQ_U(fails, 1u);
    fails = vcr_fifo_fails_next(fails, VCR_FG_RESET_FAILED, 1);
    CHECK_EQ_U(fails, 2u);
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0x100, 0, 0, fails), VCR_FG_GAVE_UP);
    /* refusals and queries that find a FIFO on leave the count alone */
    CHECK_EQ_U(vcr_fifo_fails_next(fails, VCR_FG_GAVE_UP, 0), 2u);
    CHECK_EQ_U(vcr_fifo_fails_next(fails, VCR_FG_RESET, 0), 2u);   /* a QUERY's "would reset" */
    CHECK_EQ_U(vcr_fifo_fails_next(fails, VCR_FG_OWNED, 0), 2u);
    CHECK_EQ_U(vcr_fifo_fails_next(fails, VCR_FG_NO_BUS, 0), 2u);
    CHECK_EQ_U(vcr_fifo_fails_next(fails, VCR_FG_UNARMED, 0), 2u);
    /* later both FIFOs are off (a clean Glide close, a busy reset, vcrctl
     * reset-engine). The display's check, as round 1 had it: NOTHING,
     * nothing asked - and the miniport's count stays */
    local = vcr_fifo_guard(1, 0, 0, 0, 0, 0);
    CHECK_EQ_U(local, VCR_FG_NOTHING);
    round1_fails = fails;
    /* NEW: the PDEV heard a count (res.fails 2), so that NOTHING tells it -
     * one QUERY; the miniport reads both off itself and the count ends */
    CHECK_EQ_U(vcr_fifo_tell_off(local, fails != 0), 1u);
    r = vcr_fifo_guard(1, 0, 0, 0, 0, fails);
    CHECK_EQ_U(r, VCR_FG_NOTHING);
    fails = vcr_fifo_fails_next(fails, r, 0);
    CHECK_EQ_U(fails, 0u);
    /* the next Glide close that leaves a FIFO on is reset again - round 1
     * refused it, GAVE_UP, Direct3D skipped for good */
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 0, 0, fails), VCR_FG_RESET);
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, 0, 0, round1_fails), VCR_FG_GAVE_UP);
    /* nothing to tell: no count heard, or a FIFO on (that is asked about
     * anyway), or a dead read (nothing is asked of a dead bus) */
    CHECK_EQ_U(vcr_fifo_tell_off(VCR_FG_NOTHING, 0), 0u);
    CHECK_EQ_U(vcr_fifo_tell_off(VCR_FG_RESET, 1), 0u);
    CHECK_EQ_U(vcr_fifo_tell_off(VCR_FG_NO_BUS, 1), 0u);
    /* the cure's own accounting is as before: a reset that works ends the
     * count, one that fails adds to it */
    CHECK_EQ_U(vcr_fifo_fails_next(1, VCR_FG_RESET, 1), 0u);
    CHECK_EQ_U(vcr_fifo_fails_next(1, VCR_FG_RESET_FAILED, 1), 2u);
    CHECK_EQ_U(vcr_fifo_fails_next(0, VCR_FG_NOTHING, 0), 0u);
}

TEST(a_dead_read_is_not_an_enabled_fifo) {
    /* all-ones = no chip answered: bit 8 is set in it, so this check must
     * come first or a dead bus would be "reset" */
    CHECK_EQ_U(vcr_fifo_on(0xffffffffu), 1);
    CHECK_EQ_U(vcr_fifo_guard(1, 0xffffffffu, 0, 0, 0, 0), VCR_FG_NO_BUS);
    CHECK_EQ_U(vcr_fifo_guard(1, 0, 0xffffffffu, 0, 0, 0), VCR_FG_NO_BUS);
    CHECK_EQ_U(vcr_fifo_guard(0, 0xffffffffu, 0xffffffffu, 0, 0, 0), VCR_FG_NO_BUS);
    CHECK_EQ_U(vcr_fifo_after_reset(0xffffffffu, 0, 1), VCR_FG_RESET_FAILED);
    CHECK_EQ_U(vcr_fifo_after_reset(0, 0xffffffffu, 1), VCR_FG_RESET_FAILED);
    CHECK_EQ_U(vcr_fifo_quiet(0xffffffffu, 31), 0);
    CHECK_EQ_U(vcr_fifo_stall_recoverable(1, 0xffffffffu, 0), 0);
}

TEST(liveness_needs_the_same_process_the_same_birth_and_no_exit) {
    /* OLD: the mapping table (vcrmp_map.c) never asks - a killed Glide
     * program's slot stays until the table is full, so counting slots would
     * call its FIFO owned forever. NEW: only the verdict's ALIVE counts. */
    static const struct { unsigned nva, found, same_obj, same_ctime, pending, signaled; } slot[] = {
        { 14, 1, 1, 1, 0, 1 },  /* killed, still referenced by a handle: a zombie */
        {  3, 0, 0, 0, 0, 0 },  /* gone: no process has the pid */
        {  2, 1, 0, 1, 1, 0 },  /* the pid now belongs to another process */
        {  0, 1, 1, 1, 1, 0 },  /* alive but unmapped: not an owner */
        {  5, 1, 1, 1, 1, 1 },  /* exited with code 259 (STILL_ACTIVE): a zombie as well */
    };
    unsigned i, old_owners = 0, owners = 0, round1_owners = 0;
    for (i = 0; i < sizeof slot / sizeof slot[0]; i++) {
        if (!slot[i].nva)
            continue;
        old_owners++;
        if (vcr_proc_verdict(slot[i].found, slot[i].same_obj, slot[i].same_ctime,
                             slot[i].pending, slot[i].signaled) == VCR_PROC_ALIVE)
            owners++;
        /* review round 1 judged the exit status alone (signaled was not an input) */
        if (vcr_proc_verdict(slot[i].found, slot[i].same_obj, slot[i].same_ctime,
                             slot[i].pending, 0) == VCR_PROC_ALIVE)
            round1_owners++;
    }
    CHECK_EQ_U(old_owners, 4u);
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, old_owners, 0, 0), VCR_FG_OWNED);   /* never cured */
    CHECK_EQ_U(round1_owners, 1u);
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, round1_owners, 0, 0), VCR_FG_OWNED);  /* the 259 zombie */
    CHECK_EQ_U(owners, 0u);
    CHECK_EQ_U(vcr_fifo_guard(1, 0x1fe, 0, owners, 0, 0), VCR_FG_RESET);
    /* each verdict, and the 406 'why' numbers */
    CHECK_EQ_U(vcr_proc_verdict(1, 1, 1, 1, 0), VCR_PROC_ALIVE);
    CHECK_EQ_U(vcr_proc_verdict(0, 1, 1, 1, 0), VCR_PROC_GONE_NONE);
    CHECK_EQ_U(vcr_proc_verdict(1, 0, 1, 1, 0), VCR_PROC_GONE_REUSED);
    CHECK_EQ_U(vcr_proc_verdict(1, 1, 0, 1, 0), VCR_PROC_GONE_REUSED);
    CHECK_EQ_U(vcr_proc_verdict(1, 1, 1, 0, 0), VCR_PROC_GONE_EXITED);  /* exit status set, not yet signaled */
    CHECK_EQ_U(vcr_proc_verdict(1, 1, 1, 0, 1), VCR_PROC_GONE_EXITED);  /* terminated, any exit code */
    /* review round 2: a process that ended with ExitProcess(259) reads an
     * exit status of 259 - which IS STATUS_PENDING (0x103) - for good, so
     * vcr_proc_alive's exit-status test says pending; only the process
     * object's signal says it is gone. Round 1 had no such input and called
     * it alive: an owner forever, its stale FIFO OWNED for good */
    {
        const unsigned exit_code = 259u, status_pending = 0x103u;
        CHECK_EQ_U(exit_code, status_pending);
        CHECK_EQ_U(vcr_proc_verdict(1, 1, 1, exit_code == status_pending, 0), VCR_PROC_ALIVE);
        CHECK_EQ_U(vcr_proc_verdict(1, 1, 1, exit_code == status_pending, 1), VCR_PROC_GONE_EXITED);
    }
    /* an object or a birth that differs outranks the exit tests */
    CHECK_EQ_U(vcr_proc_verdict(1, 0, 1, 1, 1), VCR_PROC_GONE_REUSED);
    CHECK_EQ_U(vcr_proc_verdict(0, 0, 0, 0, 1), VCR_PROC_GONE_NONE);
    CHECK_EQ_U(VCR_PROC_ALIVE, 0u);
    CHECK_EQ_U(VCR_PROC_GONE_NONE, 1u);
    CHECK_EQ_U(VCR_PROC_GONE_REUSED, 2u);
    CHECK_EQ_U(VCR_PROC_GONE_EXITED, 3u);
}

TEST(direct3d_refuses_or_skips_on_every_refusal_and_draws_as_today_unarmed) {
    /* one verdict for ContextCreate and the three drawable sites */
    CHECK_EQ_U(vcr_fifo_blocked(VCR_FG_NOTHING), 0);
    CHECK_EQ_U(vcr_fifo_blocked(VCR_FG_RESET), 0);
    CHECK_EQ_U(vcr_fifo_blocked(VCR_FG_UNARMED), 0);    /* the switch off changes nothing */
    CHECK_EQ_U(vcr_fifo_blocked(VCR_FG_OWNED), 1);
    CHECK_EQ_U(vcr_fifo_blocked(VCR_FG_SLI), 1);
    CHECK_EQ_U(vcr_fifo_blocked(VCR_FG_RESET_FAILED), 1);
    CHECK_EQ_U(vcr_fifo_blocked(VCR_FG_GAVE_UP), 1);
    CHECK_EQ_U(vcr_fifo_blocked(VCR_FG_NO_BUS), 1);
    /* the measured case end to end: armed, nobody alive, SLI off -> reset,
     * the batch draws; the same FIFO under a live owner -> skipped, visibly */
    CHECK_EQ_U(vcr_fifo_blocked(vcr_fifo_guard(1, 0x1fe, 0, 0, 0, 0)), 0);
    CHECK_EQ_U(vcr_fifo_blocked(vcr_fifo_guard(1, 0x1fe, 0, 1, 0, 0)), 1);
}

TEST(the_stall_is_recovered_only_when_it_is_the_command_streams) {
    CHECK_EQ_U(vcr_fifo_stall_recoverable(1, 0xa1f, 0), 1);     /* CMD0: the measured stall */
    CHECK_EQ_U(vcr_fifo_stall_recoverable(1, 0x121f, 0), 1);    /* CMD1 */
    CHECK_EQ_U(vcr_fifo_stall_recoverable(1, 0x21f, 0), 0);     /* busy, not the stream */
    CHECK_EQ_U(vcr_fifo_stall_recoverable(0, 0xa1f, 0), 0);     /* OLD: give up, as today */
    CHECK_EQ_U(vcr_fifo_stall_recoverable(1, 0xa1f, 2), 1);
    CHECK_EQ_U(vcr_fifo_stall_recoverable(1, 0xa1f, VCR_FG_MAX_RECOVERIES), 0);  /* capped */
}

TEST(the_quiesce_ignores_the_parked_stream_not_the_engines) {
    CHECK_EQ_U(vcr_fifo_quiet(0xa1f, 31), 1);   /* only BUSY + CMD0 */
    CHECK_EQ_U(vcr_fifo_quiet(0x29f, 31), 0);   /* FBI busy */
    CHECK_EQ_U(vcr_fifo_quiet(0x31f, 31), 0);   /* TMU busy */
    CHECK_EQ_U(vcr_fifo_quiet(0x61f, 31), 0);   /* 2D busy */
    CHECK_EQ_U(vcr_fifo_quiet(0xa10, 31), 0);   /* PCI FIFO not drained */
    CHECK_EQ_U(vcr_fifo_quiet(0x5f, 31), 1);    /* "idle again (0x5f)" after the 10:12 reset */
    CHECK_EQ_U(vcr_fifo_quiet(0x1f, 31), 1);
}

MUNIT_MAIN("vcr-kmd stale command FIFO guard (G01)", {
    RUN(the_offsets_are_the_ones_read_on_the_box);
    RUN(the_codes_are_fixed_and_the_designs_numbers_kept);
    RUN(the_measured_window_holds_the_windowed_surfaces_not_the_fullscreen_ones);
    RUN(no_window_wraps_or_lies);
    RUN(the_stale_fifo_on_an_idle_chip_is_reset_where_the_old_rule_left_it_on);
    RUN(a_live_owner_live_sli_or_the_switch_off_is_never_reset);
    RUN(the_enable_bit_alone_decides_and_cmdfifo1_counts);
    RUN(a_cure_that_leaves_cmdfifo1_on_is_a_failure_not_a_loop);
    RUN(a_give_up_ends_when_any_check_finds_both_fifos_off);
    RUN(a_dead_read_is_not_an_enabled_fifo);
    RUN(liveness_needs_the_same_process_the_same_birth_and_no_exit);
    RUN(direct3d_refuses_or_skips_on_every_refusal_and_draws_as_today_unarmed);
    RUN(the_stall_is_recovered_only_when_it_is_the_command_streams);
    RUN(the_quiesce_ignores_the_parked_stream_not_the_engines);
})
