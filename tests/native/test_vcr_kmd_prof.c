/* test_vcr_kmd_prof.c - TRUE-SOURCE test of voodoo-cleanroom/vcr-kmd/include/
 * vcr_prof.h: the Direct3D frame profile counters (Diag\D3DFeat bit 1,
 * 2026-12-07).
 *
 * What it proves:
 *   - the first accepted flip only OPENS a window (what ran before it - the
 *     context's setup, a menu - belongs to no measured frame and is dropped);
 *   - each later accepted flip closes one frame, and the 256th asks for a
 *     report; the report is the window ending at that flip, in kc (1024
 *     cycles: a shift, no 64-bit division in kernel mode);
 *   - a window that never opened, or a clock that went backwards, reports 0
 *     frames, so the caller logs nothing;
 *   - stop() goes back to "no window": the gap between two game sessions is
 *     never reported as one long frame;
 *   - a counter index out of range is ignored, never written past the array.
 * Old value: there were no counters - the only split of System Shock 2's
 * frame was wmic's thread times (77 % kernel, 17 % user), which cannot say
 * which part of the driver the kernel time is.
 */
#include <string.h>
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_prof.h"

TEST(the_first_flip_opens_the_window_and_drops_what_came_before) {
    vcr_prof p;
    memset(&p, 0, sizeof p);
    /* before any flip: a context's setup calls and a FIFO wait */
    vcr_prof_add(&p, VCR_PROF_DP2, 5000);
    vcr_prof_add(&p, VCR_PROF_ROOM, 700);
    p.room_reads = 9;
    p.tris = 12;
    CHECK_EQ_U(vcr_prof_frame(&p, 1000000), 0);     /* opens, reports nothing */
    CHECK_EQ_U(p.t0, 1000000);
    CHECK_EQ_U(p.frames, 0);
    CHECK_EQ_U(p.c[VCR_PROF_DP2].n, 0);              /* the setup is not a frame's */
    CHECK_EQ_U((unsigned long)p.c[VCR_PROF_DP2].cyc, 0);
    CHECK_EQ_U(p.room_reads, 0);
    CHECK_EQ_U(p.tris, 0);
    /* a clock that reads 0 at the first flip still opens a window */
    memset(&p, 0, sizeof p);
    CHECK_EQ_U(vcr_prof_frame(&p, 0), 0);
    CHECK(p.t0 != 0, "a zero clock must still open the window");
}

TEST(the_256th_frame_asks_for_the_report_of_exactly_that_window) {
    vcr_prof p;
    vcr_prof_report r;
    unsigned i, asked = 0;
    vcr_cyc t = 4000000000ull;                       /* past 32 bits on purpose */
    const vcr_cyc frame = 60000000ull;               /* 30 ms at 2004 MHz */
    memset(&p, 0, sizeof p);
    CHECK_EQ_U(vcr_prof_frame(&p, t), 0);
    for (i = 1; i <= VCR_PROF_FRAMES; i++) {
        vcr_prof_add(&p, VCR_PROF_DP2, 20000000ull);     /* 20 ms of D3D calls */
        vcr_prof_add(&p, VCR_PROF_ROOM, 10240000ull);
        vcr_prof_add(&p, VCR_PROF_FLIP, 1024ull);
        p.room_reads += 3000;
        p.tris += 1057;
        t += frame;
        asked = vcr_prof_frame(&p, t);
        if (i < VCR_PROF_FRAMES)
            CHECK_EQ_U(asked, 0);
    }
    CHECK_EQ_U(asked, 1);
    CHECK_EQ_U(VCR_PROF_FRAMES, 256u);
    vcr_prof_report_of(&p, t, &r);
    CHECK_EQ_U(r.frames, 256);
    CHECK_EQ_U(r.window_kc, (unsigned long)((256ull * frame) >> 10));   /* 15,000,000 */
    CHECK_EQ_U(r.window_kc, 15000000ul);
    CHECK_EQ_U(r.n[VCR_PROF_DP2], 256);
    CHECK_EQ_U(r.kc[VCR_PROF_DP2], (unsigned long)((256ull * 20000000ull) >> 10));
    CHECK_EQ_U(r.kc[VCR_PROF_ROOM], 256u * 10000u);  /* 10,240,000 cycles = 10,000 kc each */
    CHECK_EQ_U(r.kc[VCR_PROF_FLIP], 256u);           /* 1024 cycles = 1 kc each */
    CHECK_EQ_U(r.room_reads, 256u * 3000u);
    CHECK_EQ_U(r.tris, 256u * 1057u);
    CHECK_EQ_U(r.n[VCR_PROF_LOCK], 0);
    /* the caller restarts at that flip: the next window begins there */
    vcr_prof_restart(&p, t);
    CHECK_EQ_U(p.t0, t);
    CHECK_EQ_U(p.frames, 0);
    CHECK_EQ_U(p.c[VCR_PROF_DP2].n, 0);
    CHECK_EQ_U(vcr_prof_frame(&p, t + frame), 0);
    CHECK_EQ_U(p.frames, 1);
}

TEST(no_window_or_a_clock_going_back_reports_no_frames) {
    vcr_prof p;
    vcr_prof_report r;
    memset(&p, 0, sizeof p);
    vcr_prof_add(&p, VCR_PROF_SYNC, 99999);
    vcr_prof_report_of(&p, 123456789, &r);           /* never opened */
    CHECK_EQ_U(r.frames, 0);
    CHECK_EQ_U(r.window_kc, 0);
    CHECK_EQ_U(vcr_prof_frame(&p, 5000000), 0);
    CHECK_EQ_U(vcr_prof_frame(&p, 6000000), 0);
    CHECK_EQ_U(p.frames, 1);
    vcr_prof_report_of(&p, 4000000, &r);             /* earlier than t0 */
    CHECK_EQ_U(r.frames, 0);
    CHECK_EQ_U(r.window_kc, 0);
}

TEST(stop_means_the_next_flip_opens_a_new_window) {
    vcr_prof p;
    memset(&p, 0, sizeof p);
    CHECK_EQ_U(vcr_prof_frame(&p, 1000), 0);
    CHECK_EQ_U(vcr_prof_frame(&p, 2000), 0);
    CHECK_EQ_U(p.frames, 1);
    vcr_prof_stop(&p);                               /* a context ended */
    CHECK_EQ_U(p.t0, 0);
    CHECK_EQ_U(p.frames, 0);
    /* an hour later the next session's first flip only opens a window: the
     * hour is not a frame */
    CHECK_EQ_U(vcr_prof_frame(&p, 7200000000000ull), 0);
    CHECK_EQ_U(p.t0, 7200000000000ull);
    CHECK_EQ_U(p.frames, 0);
}

TEST(an_index_out_of_range_is_ignored) {
    vcr_prof p;
    unsigned k;
    memset(&p, 0, sizeof p);
    vcr_prof_add(&p, VCR_PROF_N, 777);
    vcr_prof_add(&p, 1000, 777);
    for (k = 0; k < VCR_PROF_N; k++) {
        CHECK_EQ_U(p.c[k].n, 0);
        CHECK_EQ_U((unsigned long)p.c[k].cyc, 0);
    }
    CHECK_EQ_U(vcr_prof_kc(1023), 0);                /* the unit is 1024 cycles */
    CHECK_EQ_U(vcr_prof_kc(1024), 1);
    CHECK_EQ_U(vcr_prof_kc(2004000000ull), 1957031); /* one second on .124 */
    CHECK_EQ_U(vcr_prof_kc(1ull << 50), 0xfffffffful);  /* saturates, never wraps */
}

MUNIT_MAIN("vcr-kmd frame profile counters (vcr_prof.h)", {
    RUN(the_first_flip_opens_the_window_and_drops_what_came_before);
    RUN(the_256th_frame_asks_for_the_report_of_exactly_that_window);
    RUN(no_window_or_a_clock_going_back_reports_no_frames);
    RUN(stop_means_the_next_flip_opens_a_new_window);
    RUN(an_index_out_of_range_is_ignored);
})
