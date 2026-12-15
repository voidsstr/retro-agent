/* test_glide_pixstats.c - our h5 Glide's FX_GLIDE_STATS pixel counters
 * ([retro3dfx PIXSTATS]; fork voidsstr/retro3dfx-glide, branch
 * retro3dfx-pixstats on retro3dfx-stats 04f57c2, base 104fa84; 2026-12-15;
 * clean-room lane). TRUE SOURCE: gstats.h's grst_pix_* and its formatter.
 *
 * With FX_GLIDE_STATS set, the h5 Glide reads the VSA-100's own pixel
 * counters - fbiPixelsIn, fbiChromaFail, fbiZfuncFail, fbiAfuncFail,
 * fbiPixelsOut, five 24-bit registers per chip, what grGet(GR_STATS_PIXELS_*)
 * reads on the master alone - on EVERY chip, once when the session starts and
 * once at every counted swap, and writes their totals, per-frame averages,
 * z_fail/pixels_in and pixels_in per screen sample into the session's JSON
 * line ("pixels", and again inside "steady"). The question it answers: how
 * much of the fill goes to pixels the depth test throws away - the most any
 * hidden-geometry culling in Glide could win (ReinventFX's "HSR").
 *
 * What this pins, value by value:
 *  1. a counter's advance is (now - last) mod 2^24, the register's top byte
 *     ignored - the plain 32-bit difference across a wrap reads ~4.29e9;
 *  2. the counters are never reset: the session's first read is the base;
 *     every read adds each chip's advance to that chip and to the board;
 *  3. nothing is read or counted unless the session's first read was taken;
 *  4. "wrap_unsure" counts reads more than 40 ms after the one before (a
 *     24-bit counter can come round twice there), and an rdtsc that went
 *     backwards; unknown (no calibrated TSC) is null, never 0;
 *  5. the reads sit before the frame-boundary snapshot, so "steady" (the
 *     longest download-free run) holds exactly its own frames' pixels;
 *  6. the JSON: the session block (chips, samples per chip, screen samples,
 *     scope, reads, wrap_unsure, app_resets, the five metrics, z_fail_ratio to
 *     four places, depth_complexity to three, by_chip), the steady block, the
 *     "not sampled" block and its reason, no block at all when the session
 *     never set the counters up, nulls instead of a division by zero, the
 *     worst case within the buffer;
 *  7. FX_GLIDE_STATS_PIXELS: "0" (blanks allowed) turns the reads off,
 *     nothing else does.
 * tests/python/test_glide_pixstats.py pins where the reads sit (session
 * start and the counted swap only), parses the line with a JSON parser, and
 * proves the OFF path is 104fa84's call for call.
 *
 * The header: the copy vendored at voodoo-cleanroom/patches/h5-glide-pixstats/
 * gstats.h, which test_glide_pixstats.py pins byte-identical to the fork
 * branch wherever a clone has it - so this runs on every checkout.
 * -DGPIXSTATS_TEST_LIVE=<path> compiles a fork clone's header instead (the
 * Python test does, when the clone is on the branch).
 */
#include <string.h>
#include "munit.h"

#define GRST_IMPLEMENTATION
#ifdef GPIXSTATS_TEST_LIVE
#  define GPIXSTATS_FROM "the fork clone's gstats.h"
#  include GPIXSTATS_TEST_LIVE
#else
#  define GPIXSTATS_FROM "the vendored copy voodoo-cleanroom/patches/h5-glide-pixstats/gstats.h"
#  include "../../voodoo-cleanroom/patches/h5-glide-pixstats/gstats.h"
#endif

static GrStatsState S;
static grst_report  R;
static unsigned long RAW[GRST_PIX_CHIPS][GRST_PIX_REGS];

/* 40 ms at 2 GHz */
#define HZ      2000000000ULL
#define SAFE    80000000ULL
#define MS(x)   ((grst_u64) (x) * 2000000ULL)

static void reset(void)
{
    memset(&S, 0, sizeof(S));
    memset(&R, 0, sizeof(R));
    memset(RAW, 0, sizeof(RAW));
}

/* the registers advance by in/chroma/z/a/out on chip k (24 bits, wrapping) */
static void bump(unsigned int k, unsigned long in, unsigned long chroma, unsigned long z,
                 unsigned long a, unsigned long out)
{
    RAW[k][GRST_PIX_IN]     = (RAW[k][GRST_PIX_IN] + in) & GRST_PIX_MASK;
    RAW[k][GRST_PIX_CHROMA] = (RAW[k][GRST_PIX_CHROMA] + chroma) & GRST_PIX_MASK;
    RAW[k][GRST_PIX_Z]      = (RAW[k][GRST_PIX_Z] + z) & GRST_PIX_MASK;
    RAW[k][GRST_PIX_A]      = (RAW[k][GRST_PIX_A] + a) & GRST_PIX_MASK;
    RAW[k][GRST_PIX_OUT]    = (RAW[k][GRST_PIX_OUT] + out) & GRST_PIX_MASK;
}

static int has(const char *line, const char *what)
{
    return strstr(line, what) != NULL;
}

/* ---- 1. the advance is mod 2^24 ----------------------------------------- */

TEST(delta_is_the_advance_modulo_2_to_the_24) {
    CHECK_EQ_U(grst_pix_delta(100, 250), 150);
    CHECK_EQ_U(grst_pix_delta(777, 777), 0);
    /* across one wrap: 0xFFFFF0 -> 0x10 is 0x20 counts */
    CHECK_EQ_U(grst_pix_delta(0xFFFFF0UL, 0x10UL), 0x20);
    /* the plain difference a 32-bit read gives across that wrap - the bug
     * the mask prevents: four billion pixels in one frame */
    CHECK(((0x10UL - 0xFFFFF0UL) & 0xFFFFFFFFUL) == 0xFF000020UL, "the unmasked difference");
    CHECK(grst_pix_delta(0xFFFFF0UL, 0x10UL) != 0xFF000020UL, "is not what we count");
    /* the register's top byte is not part of the count */
    CHECK_EQ_U(grst_pix_delta(0xAB000064UL, 0xCD0000FAUL), 150);
    /* the largest advance one interval can show */
    CHECK_EQ_U(grst_pix_delta(1, 0), 0xFFFFFF);
    /* the limit wrap_unsure exists for: a whole turn reads as nothing */
    CHECK_EQ_U(grst_pix_delta(5, (5 + 0x1000000UL) & 0xFFFFFFFFUL), 0);
}

/* ---- 2. start: the base, never a reset ------------------------------------- */

TEST(start_takes_the_base_and_clamps_the_chips) {
    reset();
    RAW[0][GRST_PIX_IN] = 0x12345678UL;            /* top byte set: masked */
    RAW[3][GRST_PIX_OUT] = 0x00ABCDEFUL;
    S.pixChip[2][GRST_PIX_Z] = 99;                 /* left over: cleared */
    grst_pix_start(&S, 6, RAW, 1000, SAFE);
    CHECK_EQ_I(S.pixMode, GRST_PIXM_ON);
    CHECK_EQ_U(S.pixChips, GRST_PIX_CHIPS);
    CHECK_EQ_U(S.pixLast[0][GRST_PIX_IN], 0x345678);
    CHECK_EQ_U(S.pixLast[3][GRST_PIX_OUT], 0xABCDEF);
    CHECK_EQ_U(S.pixChip[2][GRST_PIX_Z], 0);
    CHECK_EQ_U(S.pixLastTsc, 1000);
    CHECK_EQ_U(S.pixSafeCyc, SAFE);
    /* the base is not counted */
    CHECK_EQ_U(S.c[GRST_PX_IN], 0);
    CHECK_EQ_U(S.c[GRST_PX_READS], 0);
}

TEST(start_with_no_chip_says_so_and_reads_nothing_later) {
    reset();
    grst_pix_start(&S, 0, RAW, 1000, SAFE);
    CHECK_EQ_I(S.pixMode, GRST_PIXM_NOREGS);
    CHECK_EQ_U(S.pixChips, 0);
    bump(0, 500, 0, 100, 0, 400);
    grst_pix_read(&S, RAW, MS(10));
    CHECK_EQ_U(S.c[GRST_PX_IN], 0);
    CHECK_EQ_U(S.c[GRST_PX_READS], 0);
}

/* ---- 2b. every chip, and the board's sum --------------------------------- */

TEST(read_adds_each_chips_advance_to_the_chip_and_the_board) {
    unsigned int k;
    reset();
    for (k = 0; k < 4; k++)
        RAW[k][GRST_PIX_IN] = 1000 * (k + 1);     /* arbitrary bases */
    grst_pix_start(&S, 4, RAW, MS(1), SAFE);
    /* SLI: four chips, four bands of lines - each counts its own */
    bump(0, 50000, 10, 12000, 300, 38000);
    bump(1, 51000, 0, 13000, 200, 38500);
    bump(2, 49000, 5, 11000, 100, 37800);
    bump(3, 50500, 0, 12500, 0, 38100);
    grst_pix_read(&S, RAW, MS(11));
    bump(0, 1, 2, 3, 4, 5);
    grst_pix_read(&S, RAW, MS(21));
    CHECK_EQ_U(S.c[GRST_PX_READS], 2);
    CHECK_EQ_U(S.c[GRST_PX_IN], 50000 + 51000 + 49000 + 50500 + 1);
    CHECK_EQ_U(S.c[GRST_PX_CHROMA], 10 + 0 + 5 + 0 + 2);
    CHECK_EQ_U(S.c[GRST_PX_Z], 12000 + 13000 + 11000 + 12500 + 3);
    CHECK_EQ_U(S.c[GRST_PX_A], 300 + 200 + 100 + 0 + 4);
    CHECK_EQ_U(S.c[GRST_PX_OUT], 38000 + 38500 + 37800 + 38100 + 5);
    CHECK_EQ_U(S.pixChip[0][GRST_PIX_IN], 50001);
    CHECK_EQ_U(S.pixChip[1][GRST_PIX_Z], 13000);
    CHECK_EQ_U(S.pixChip[3][GRST_PIX_OUT], 38100);
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 0);
}

TEST(read_across_a_wrap_counts_the_true_advance) {
    reset();
    RAW[0][GRST_PIX_IN] = 0xFFF000UL;
    grst_pix_start(&S, 1, RAW, MS(1), SAFE);
    bump(0, 0x2000, 0, 0, 0, 0);                  /* 0xFFF000 -> 0x001000 */
    CHECK_EQ_U(RAW[0][GRST_PIX_IN], 0x1000);
    grst_pix_read(&S, RAW, MS(11));
    CHECK_EQ_U(S.c[GRST_PX_IN], 0x2000);
    /* and again, a sum past 2^24 over several reads stays exact */
    bump(0, 0xF00000, 0, 0, 0, 0);
    grst_pix_read(&S, RAW, MS(21));
    bump(0, 0xF00000, 0, 0, 0, 0);
    grst_pix_read(&S, RAW, MS(31));
    CHECK_EQ_U(S.c[GRST_PX_IN], 0x2000 + 2 * 0xF00000ULL);
}

/* ---- 3. nothing without the start ----------------------------------------- */

TEST(read_does_nothing_unless_the_first_read_was_taken) {
    static const int modes[3] = { GRST_PIXM_NONE, GRST_PIXM_OFF, GRST_PIXM_NOREGS };
    int i;
    for (i = 0; i < 3; i++) {
        reset();
        S.pixMode = modes[i];
        S.pixChips = 4;                            /* even with chips set */
        bump(0, 500, 1, 100, 2, 400);
        grst_pix_read(&S, RAW, MS(10));
        CHECK_EQ_U(S.c[GRST_PX_IN], 0);
        CHECK_EQ_U(S.c[GRST_PX_READS], 0);
        CHECK_EQ_U(S.pixLast[0][GRST_PIX_IN], 0);
    }
}

/* ---- 4. wrap_unsure ------------------------------------------------------- */

TEST(wrap_unsure_counts_reads_over_40_ms_apart_and_a_backwards_tsc) {
    reset();
    grst_pix_start(&S, 1, RAW, MS(100), SAFE);
    grst_pix_read(&S, RAW, MS(110));               /* 10 ms */
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 0);
    grst_pix_read(&S, RAW, MS(150));               /* exactly 40 ms: sure */
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 0);
    grst_pix_read(&S, RAW, MS(190) + 1);           /* one cycle over */
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 1);
    grst_pix_read(&S, RAW, MS(1190));              /* a level load: 1 s */
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 2);
    grst_pix_read(&S, RAW, MS(1000));              /* rdtsc went backwards */
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 3);
    grst_pix_read(&S, RAW, MS(1010));
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 3);
    CHECK_EQ_U(S.c[GRST_PX_READS], 6);
}

TEST(wrap_unsure_is_not_counted_without_a_calibrated_tsc) {
    reset();
    grst_pix_start(&S, 1, RAW, MS(100), 0);        /* rate unknown */
    grst_pix_read(&S, RAW, MS(5000));
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 0);
    reset();
    grst_pix_start(&S, 1, RAW, 0, SAFE);           /* no TSC */
    grst_pix_read(&S, RAW, 0);
    grst_pix_read(&S, RAW, 0);
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 0);
    CHECK_EQ_U(S.c[GRST_PX_READS], 2);
}

/* ---- 5. the steady run holds its own frames' pixels ----------------------- */

/* a counted swap as _grStatsSwapEnd makes it: the read, then the frame end */
static void swap(grst_u64 tsc)
{
    grst_pix_read(&S, RAW, tsc);
    grst_frame_end(&S, 0x10000000UL, tsc);
}

TEST(steady_run_is_the_demo_frames_pixels_exactly) {
    int i;
    grst_u64 t = MS(1);
    reset();
    S.tscOk = 1;
    grst_session_start(&S, 0x10000000UL, t);
    grst_pix_start(&S, 2, RAW, t, SAFE);
    /* three load frames: uploads, few pixels, slow */
    for (i = 0; i < 3; i++) {
        grst_texels(&S, 1L << 20);
        bump(0, 1000, 0, 0, 0, 1000);
        bump(1, 1000, 0, 0, 0, 1000);
        t += MS(300);
        swap(t);
    }
    /* the demo: 100 frames, no upload, a counter wrap on the way */
    for (i = 0; i < 100; i++) {
        bump(0, 400000, 0, 100000, 2000, 298000);
        bump(1, 390000, 0, 90000, 1000, 299000);
        t += MS(10);
        swap(t);
    }
    /* the menu after it uploads its art */
    grst_texels(&S, 4096);
    bump(0, 7, 0, 0, 0, 7);
    t += MS(10);
    swap(t);
    grst_session_end(&S);
    CHECK_EQ_U(S.bestStart.frame, 3);
    CHECK_EQ_U(S.bestEnd.frame, 103);
    CHECK_EQ_U(S.bestEnd.c[GRST_PX_IN] - S.bestStart.c[GRST_PX_IN], 100ULL * 790000);
    CHECK_EQ_U(S.bestEnd.c[GRST_PX_Z] - S.bestStart.c[GRST_PX_Z], 100ULL * 190000);
    CHECK_EQ_U(S.bestEnd.c[GRST_PX_OUT] - S.bestStart.c[GRST_PX_OUT], 100ULL * 597000);
    CHECK_EQ_U(S.bestEnd.c[GRST_PX_READS] - S.bestStart.c[GRST_PX_READS], 100);
    CHECK_EQ_U(S.bestEnd.c[GRST_PX_UNSURE] - S.bestStart.c[GRST_PX_UNSURE], 0);
    /* the session: everything; the load's 300 ms frames are unsure */
    CHECK_EQ_U(S.c[GRST_PX_IN], 3ULL * 2000 + 100ULL * 790000 + 7);
    CHECK_EQ_U(S.c[GRST_PX_UNSURE], 3);
    CHECK_EQ_U(S.c[GRST_PX_READS], 104);
    CHECK_EQ_U(S.c[GRST_FRAMES], 104);
}

/* ---- 6. the JSON ----------------------------------------------------------- */

/* a 1024x768 4-chip session: 10 frames, each chip 200,000 pixels in, a
 * quarter rejected by the depth test */
static void pix_session(int frames)
{
    int i;
    unsigned int k;
    grst_u64 t = MS(1);
    reset();
    R.end = "close"; R.exe = "quake3.exe"; R.trisetup = "c"; R.pid = 7;
    R.width = 1024; R.height = 768; R.bpp = 32; R.aaSamples = 1;
    R.chips = 4; R.sli = 4; R.buffers = 2; R.samplesPerChip = 1;
    R.tscHz = HZ; R.wallUs = 100000;
    S.tscOk = 1;
    grst_session_start(&S, 0x10000000UL, t);
    grst_pix_start(&S, 4, RAW, t, SAFE);
    for (i = 0; i < frames; i++) {
        for (k = 0; k < 4; k++)
            bump(k, 200000, 0, 50000, 1000, 149000);
        t += MS(10);
        swap(t);
    }
    grst_session_end(&S);
}

TEST(json_session_block_every_field_in_order) {
    static char line[GRST_LINE_MAX];
    int n;
    pix_session(10);
    n = grst_format_line(line, sizeof(line), &R, &S);
    CHECK(n > 0, "the line fits");
    CHECK(has(line,
        ",\"pixels\":{\"sampled\":true,\"chips\":4,\"samples_per_chip\":1,"
        "\"screen_samples\":786432,\"scope\":\"" GRST_PIX_SCOPE "\","
        "\"reads\":10,\"wrap_unsure\":0,\"app_resets\":0,"
        "\"pixels_in\":{\"total\":8000000,\"per_frame\":800000.000},"
        "\"chroma_fail\":{\"total\":0,\"per_frame\":0.000},"
        "\"z_fail\":{\"total\":2000000,\"per_frame\":200000.000},"
        "\"a_fail\":{\"total\":40000,\"per_frame\":4000.000},"
        "\"pixels_out\":{\"total\":5960000,\"per_frame\":596000.000},"
        "\"z_fail_ratio\":0.2500,"
        "\"depth_complexity\":1.017,"
        "\"by_chip\":[{\"pixels_in\":2000000,\"chroma_fail\":0,\"z_fail\":500000,"
        "\"a_fail\":10000,\"pixels_out\":1490000},"), "the session's block");
    /* 800,000 pixels a frame over 786,432 screen samples = 1.0172... */
    CHECK(has(line, "\"pixels_out\":1490000}]},\"steady\":{"), "by_chip closes before steady");
    CHECK(line[n - 1] == '\n', "one line");
}

TEST(json_steady_block_carries_the_runs_pixels_without_the_board) {
    static char line[GRST_LINE_MAX];
    const char *st;
    pix_session(10);
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    st = strstr(line, ",\"steady\":{");
    CHECK(st != NULL, "a steady block");
    if (!st)
        return;
    /* the whole session is download-free: the run is frames 1..10 */
    CHECK(has(st, ",\"pixels\":{\"sampled\":true,\"reads\":10,\"wrap_unsure\":0,"
                  "\"app_resets\":0,\"pixels_in\":{\"total\":8000000,\"per_frame\":800000.000},"),
          "the run's block");
    CHECK(has(st, "\"z_fail_ratio\":0.2500,\"depth_complexity\":1.017}}}\n"),
          "ratio and complexity, then the block, steady and the line close");
    CHECK(!has(st, "\"by_chip\"") && !has(st, "\"scope\"") && !has(st, "\"screen_samples\""),
          "the board's fields only in the session's block");
}

TEST(json_not_sampled_says_why_and_steady_has_no_block) {
    static char line[GRST_LINE_MAX];
    const char *st;
    pix_session(10);
    S.pixMode = GRST_PIXM_OFF;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    CHECK(has(line, ",\"pixels\":{\"sampled\":false,\"why\":\"FX_GLIDE_STATS_PIXELS=0\"},\"steady\":{"),
          "switched off");
    st = strstr(line, ",\"steady\":{");
    CHECK(st && !has(st, "\"pixels\""), "steady says nothing");
    S.pixMode = GRST_PIXM_NOREGS;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    CHECK(has(line, ",\"pixels\":{\"sampled\":false,\"why\":\"no 3D register mapping to read\"}"),
          "no mapping");
}

TEST(json_a_session_that_never_set_them_up_has_no_block) {
    static char line[GRST_LINE_MAX];
    pix_session(10);
    S.pixMode = GRST_PIXM_NONE;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    CHECK(!has(line, "\"pixels\""), "the base STATS line");
}

TEST(json_nulls_instead_of_a_division_by_zero) {
    static char line[GRST_LINE_MAX];
    pix_session(10);
    memset(S.c + GRST_PX_IN, 0, 5 * sizeof(S.c[0]));   /* nothing drawn */
    S.pixSafeCyc = 0;                                   /* rate unknown */
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    CHECK(has(line, "\"reads\":10,\"wrap_unsure\":null,"), "unknown is null, not 0");
    CHECK(has(line, "\"z_fail_ratio\":null,\"depth_complexity\":0.000,"), "no pixels: no ratio");
    R.width = 0;                                        /* no screen */
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    CHECK(has(line, "\"screen_samples\":0,"), "zero samples");
    CHECK(has(line, "\"depth_complexity\":null,"), "and no complexity");
}

TEST(json_aa_counts_every_sample_of_the_screen) {
    static char line[GRST_LINE_MAX];
    pix_session(10);
    R.aaSamples = 4;
    R.samplesPerChip = 1;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    /* 4x on four chips: 1024x768x4 samples; 800,000 a frame = 0.254 each */
    CHECK(has(line, "\"samples_per_chip\":1,\"screen_samples\":3145728,"), "samples");
    CHECK(has(line, "\"depth_complexity\":0.254,"), "complexity per sample");
}

TEST(json_ratio_has_four_places) {
    static char line[GRST_LINE_MAX];
    pix_session(10);
    S.c[GRST_PX_IN] = 3;
    S.c[GRST_PX_Z] = 2;                                 /* 0.66666 -> 0.6667 */
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    CHECK(has(line, "\"z_fail_ratio\":0.6667,"), "rounded to four places");
    S.c[GRST_PX_Z] = 3;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    CHECK(has(line, "\"z_fail_ratio\":1.0000,"), "all of them");
}

TEST(json_app_resets_and_unsure_reads_are_reported) {
    static char line[GRST_LINE_MAX];
    pix_session(10);
    S.c[GRST_PX_RESETS] = 2;
    S.c[GRST_PX_UNSURE] = 3;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "fits");
    CHECK(has(line, "\"reads\":10,\"wrap_unsure\":3,\"app_resets\":2,"), "said in the line");
}

TEST(json_worst_case_with_pixels_fits_the_buffer) {
    /* every counter, snapshot and chip total at 2^64-1, an exe name of
     * MAX_PATH control characters, the largest screen and the divisors that
     * make the numbers longest: must fit with 1 KB to spare */
    static char line[GRST_LINE_MAX];
    static char exe[261];
    const grst_u64 M = ~(grst_u64) 0;
    const grst_u64 div[2] = { 1, ~(grst_u64) 0 };
    int i, a, n, longest = 0;
    unsigned int k, r;
    for (a = 0; a < 2; a++) {
        pix_session(1);
        for (i = 0; i < GRST_N; i++) {
            S.c[i] = M;
            S.bestEnd.c[i] = M;
            S.bestStart.c[i] = 0;
        }
        for (k = 0; k < GRST_PIX_CHIPS; k++)
            for (r = 0; r < GRST_PIX_REGS; r++)
                S.pixChip[k][r] = M;
        S.c[GRST_FRAMES] = div[a];
        S.bestStart.frame = 0;
        S.bestEnd.frame = div[a];
        S.bestEnd.fifo = M;
        S.bestEnd.tsc = M;
        S.texLastFrame = S.texMaxFrameBytes = M;
        memset(exe, 0x01, sizeof(exe) - 1);
        exe[sizeof(exe) - 1] = '\0';
        R.exe = exe;
        R.pid = 0xFFFFFFFFUL;
        R.width = R.height = R.samplesPerChip = 0xFFFFFFFFUL;
        R.aaSamples = 1;
        R.fifoBytes = R.wallUs = R.tscHzSession = M;
        R.tscHz = 1;
        n = grst_format_line(line, sizeof(line), &R, &S);
        CHECK(n > 0, "the worst case fits GRST_LINE_MAX");
        CHECK(has(line, "\"by_chip\":[{") && has(line, ",\"steady\":{"), "both blocks");
        if (n > longest)
            longest = n;
    }
    printf("    (longest line with pixels: %d of %d bytes)\n", longest, GRST_LINE_MAX);
    CHECK(longest < GRST_LINE_MAX - 1024, "with room to spare");
}

/* ---- 7. FX_GLIDE_STATS_PIXELS ------------------------------------------------ */

TEST(env_only_zero_turns_the_reads_off) {
    CHECK_EQ_I(grst_pix_env_off(NULL), 0);
    CHECK_EQ_I(grst_pix_env_off(""), 0);
    CHECK_EQ_I(grst_pix_env_off("0"), 1);
    CHECK_EQ_I(grst_pix_env_off(" 0\t\r\n"), 1);
    CHECK_EQ_I(grst_pix_env_off("1"), 0);
    CHECK_EQ_I(grst_pix_env_off("00"), 0);
    CHECK_EQ_I(grst_pix_env_off("0x"), 0);
    CHECK_EQ_I(grst_pix_env_off("off"), 0);
    CHECK_EQ_I(grst_pix_env_off("  "), 0);
}

MUNIT_MAIN("h5 Glide FX_GLIDE_STATS pixel counters (gstats.h, " GPIXSTATS_FROM ")", {
    RUN(delta_is_the_advance_modulo_2_to_the_24);
    RUN(start_takes_the_base_and_clamps_the_chips);
    RUN(start_with_no_chip_says_so_and_reads_nothing_later);
    RUN(read_adds_each_chips_advance_to_the_chip_and_the_board);
    RUN(read_across_a_wrap_counts_the_true_advance);
    RUN(read_does_nothing_unless_the_first_read_was_taken);
    RUN(wrap_unsure_counts_reads_over_40_ms_apart_and_a_backwards_tsc);
    RUN(wrap_unsure_is_not_counted_without_a_calibrated_tsc);
    RUN(steady_run_is_the_demo_frames_pixels_exactly);
    RUN(json_session_block_every_field_in_order);
    RUN(json_steady_block_carries_the_runs_pixels_without_the_board);
    RUN(json_not_sampled_says_why_and_steady_has_no_block);
    RUN(json_a_session_that_never_set_them_up_has_no_block);
    RUN(json_nulls_instead_of_a_division_by_zero);
    RUN(json_aa_counts_every_sample_of_the_screen);
    RUN(json_ratio_has_four_places);
    RUN(json_app_resets_and_unsure_reads_are_reported);
    RUN(json_worst_case_with_pixels_fits_the_buffer);
    RUN(env_only_zero_turns_the_reads_off);
})
