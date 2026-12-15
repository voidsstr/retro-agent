/* test_glide_stats.c
 *
 * TRUE-SOURCE: OUR h5 Glide's FX_GLIDE_STATS accounting - fork
 * voidsstr/retro3dfx-glide, glide3x/h5/glide3/src/gstats.h ([retro3dfx STATS],
 * branch retro3dfx-stats off 104fa84, 2026-12-15; clean-room lane, NOT the
 * vintage retro-3dfx Glide). This file includes THAT header - the helpers the
 * hook sites in fifo.c, gdraw.c, distrip.c, gglide.c, gsst.c and gtexdl.c call
 * and the formatter gstats.c writes the line with.
 *
 * Why: Quake III demo four at 1024x768x32 on the V5 6000 is card/bus-bound
 * (~17% of the render thread inside Glide waiting on the card). To choose
 * between fewer command bytes per triangle, fewer redundant register writes
 * and fewer texture downloads inside timed frames, FX_GLIDE_STATS=<file>
 * appends one JSON line per fullscreen session. Every number in it is pinned
 * here:
 *
 *  1. the command-FIFO byte count is exact across wraps of the ring - banked
 *     at each MakeRoom wrap (the autoBump jump dword included), never the
 *     naive "write pointer now minus write pointer at open", which a single
 *     wrap turns into ~2^64 (asserted, old value and new);
 *  2. a write pointer found BEHIND its mark adds nothing and is counted
 *     (fifo_ptr_backwards), never an unsigned wrap;
 *  3. grDrawTriangle's setup-proc answer is split sent / zero area /
 *     backfacing, and a call while the context is lost is NOT a cull (the null
 *     setup proc answers 0, the zero-area value - the naive "<= 0 is culled"
 *     reading counts it as one; asserted both ways);
 *  4. grDrawVertexArray's paths partition the triangles: strips n-2 (n when
 *     continued), fans/polygons n-2, GR_TRIANGLES n/3 (antialiased or not),
 *     with _grDrawVertexList's 15-vertex packets for the vertex bytes;
 *  5. the waits: polls, spins and WEDGE-BREAKs of MakeRoom, the swap throttle
 *     (spins+1 calls, spins at a WEDGE-BREAK) and grFinish;
 *  6. texel downloads per frame: frames that had one, the last such frame,
 *     the largest; downloads after the last swap belong to frame N+1; table
 *     loads do not mark a frame;
 *  7. muldiv rounds and does not overflow at session-sized operands;
 *  8. the JSON line: exact keys and values, three-place per-frame averages,
 *     null without frames or without a calibrated TSC, the drawtri/array
 *     partition (clamped for the uninstrumented asm build), string escaping,
 *     one line, -1 on overflow.
 * tests/python/test_glide_stats.py parses the same line with a real JSON
 * parser and checks the hook sites (off = one test of _grStatsOn).
 *
 * The header lives in the fork clone under voodoo-cleanroom/build/ (gitignored;
 * the main tree's when a worktree has none). Without it this test SKIPS
 * loudly - it does not pass.
 */
#include <string.h>
#include "munit.h"

/* -DGSTATS_TEST_NO_HEADER exercises the skip path */
#if defined(__has_include) && !defined(GSTATS_TEST_NO_HEADER)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h")
#    define GRST_IMPLEMENTATION
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h"
#    define HAVE_GSTATS 1
#  elif __has_include("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h")
#    define GRST_IMPLEMENTATION
#    include "/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h"
#    define HAVE_GSTATS 1
#  endif
#endif

#ifndef HAVE_GSTATS
int main(void)
{
    (void)munit_fails; (void)munit_total_fails; (void)munit_total_tests;
    printf("== h5 Glide FX_GLIDE_STATS ==\n");
    printf("  [SKIP] retro3dfx-glide clone without glide3x/h5/glide3/src/gstats.h (branch\n"
           "         retro3dfx-stats) - the stats accounting was NOT checked.\n");
    return 0;
}
#else

static GrStatsState S;

static void reset(void) { memset(&S, 0, sizeof(S)); }

/* a 1 MB command FIFO at a realistic mapped address */
#define FSTART  ((grst_uptr) 0x10000000UL)
#define FSIZE   ((grst_uptr) 0x100000UL)

/* ---- 1. FIFO bytes across a wrap ------------------------------------------ */

TEST(fifo_bytes_without_a_wrap_are_the_pointer_advance) {
    reset();
    grst_fifo_start(&S, FSTART + 0x1000);
    CHECK_EQ_U(grst_fifo_total(&S, FSTART + 0x1000), 0);
    CHECK_EQ_U(grst_fifo_total(&S, FSTART + 0x5234), 0x4234);
    CHECK_EQ_U(S.c[GRST_FIFO_WRAPS], 0);
    CHECK_EQ_U(S.c[GRST_FIFO_BACKWARDS], 0);
}

TEST(fifo_bytes_across_a_wrap_bank_the_pass_and_the_jump_packet) {
    const grst_uptr mark = FSTART + 0x80000, cur = FSTART + 0x200;
    reset();
    grst_fifo_start(&S, mark);
    /* the pass ran to 0xFFF00; the !autoBump branch writes its two jump
     * dwords with fifoPtr++ - the pointer MakeRoom hands over is past them */
    grst_fifo_wrap(&S, FSTART + 0xFFF08, 0, FSTART);
    CHECK_EQ_U(S.c[GRST_FIFO_WRAPS], 1);
    CHECK_EQ_U(grst_fifo_total(&S, cur), (0xFFF08 - 0x80000) + 0x200);
    /* the OLD-style measurement - pointer now minus pointer at open - is
     * garbage after one wrap of the ring: a ~2^64 unsigned difference */
    CHECK((grst_u64) (cur - mark) != (0xFFF08 - 0x80000) + 0x200,
          "naive cur - mark must not equal the banked total");
    CHECK((grst_u64) (cur - mark) > (grst_u64) 0xFFFFFFFFUL,
          "naive cur - mark across a wrap is an unsigned underflow");
    CHECK_EQ_U(S.c[GRST_FIFO_BACKWARDS], 0);
}

TEST(fifo_autobump_jump_dword_is_written_without_advancing_and_still_counted) {
    reset();
    grst_fifo_start(&S, FSTART);
    /* autoBump: SET(*fifoPtr, jmpHdr[0]) - the pointer stays at 0xFFF00 */
    grst_fifo_wrap(&S, FSTART + 0xFFF00, 4, FSTART);
    CHECK_EQ_U(grst_fifo_total(&S, FSTART), 0xFFF00 + 4);
}

TEST(fifo_bytes_over_many_wraps_are_exact) {
    int i;
    reset();
    grst_fifo_start(&S, FSTART + 0x10);
    grst_fifo_wrap(&S, FSTART + FSIZE - 0x18, 0, FSTART);     /* pass 1 */
    for (i = 0; i < 9; i++)                                     /* 9 full rings */
        grst_fifo_wrap(&S, FSTART + FSIZE - 0x18, 0, FSTART);
    CHECK_EQ_U(S.c[GRST_FIFO_WRAPS], 10);
    CHECK_EQ_U(grst_fifo_total(&S, FSTART + 0x40),
               (FSIZE - 0x18 - 0x10) + 9 * (FSIZE - 0x18) + 0x40);
}

/* ---- 2. a pointer behind its mark ----------------------------------------- */

TEST(fifo_pointer_behind_its_mark_adds_nothing_and_says_so) {
    reset();
    grst_fifo_start(&S, FSTART + 0x100);
    /* no wrap was recorded, yet the pointer is behind the mark: the one
     * assumption broke. 0 bytes and a count, not 2^64 - 0x80 */
    CHECK_EQ_U(grst_fifo_total(&S, FSTART + 0x80), 0);
    CHECK_EQ_U(S.c[GRST_FIFO_BACKWARDS], 1);
    /* and a wrap from behind the mark banks nothing either */
    grst_fifo_wrap(&S, FSTART + 0x80, 0, FSTART);
    CHECK_EQ_U(S.fifoBanked, 0);
    CHECK_EQ_U(S.c[GRST_FIFO_BACKWARDS], 2);
}

/* ---- 3. grDrawTriangle's setup answer ------------------------------------- */

TEST(tri_result_splits_sent_zero_area_backface) {
    reset();
    grst_tri_result(&S, 1, 1, 40);      /* sent: one packet, three 40-byte vertices */
    grst_tri_result(&S, 1, 1, 40);
    grst_tri_result(&S, 0, 1, 40);      /* _grTriCull: zero area */
    grst_tri_result(&S, -1, 1, 40);     /* _grTriCull: backfacing */
    CHECK_EQ_U(S.c[GRST_TRI_DT], 4);
    CHECK_EQ_U(S.c[GRST_VERTS], 6);
    CHECK_EQ_U(S.c[GRST_TRI_PKTS], 2);
    CHECK_EQ_U(S.c[GRST_VTX_BYTES], 2 * (4 + 3 * 40));
    CHECK_EQ_U(S.c[GRST_CULL_ZERO], 1);
    CHECK_EQ_U(S.c[GRST_CULL_BACK], 1);
    CHECK_EQ_U(S.c[GRST_TRI_LOST], 0);
}

TEST(tri_with_the_context_lost_is_not_a_cull) {
    long r = 0;                         /* _trisetup_null answers 0 */
    int  naive_zero_culls;
    reset();
    grst_tri_result(&S, r, 0, 40);
    CHECK_EQ_U(S.c[GRST_TRI_DT], 1);
    CHECK_EQ_U(S.c[GRST_TRI_LOST], 1);
    CHECK_EQ_U(S.c[GRST_CULL_ZERO], 0);
    CHECK_EQ_U(S.c[GRST_VERTS], 0);
    /* the naive reading of the answer alone calls it a zero-area cull */
    naive_zero_culls = (r == 0);
    CHECK_EQ_I(naive_zero_culls, 1);
    /* a sent answer with the context gone wrote nothing either */
    grst_tri_result(&S, 1, 0, 40);
    CHECK_EQ_U(S.c[GRST_TRI_LOST], 2);
    CHECK_EQ_U(S.c[GRST_VTX_BYTES], 0);
}

/* ---- 4. grDrawVertexArray's paths ------------------------------------------ */

TEST(vertex_array_strips_fans_polygons) {
    reset();
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_STRIP, 5, 32, 0);
    CHECK_EQ_U(S.c[GRST_TRI_STRIP], 3);
    CHECK_EQ_U(S.c[GRST_VERTS], 5);
    CHECK_EQ_U(S.c[GRST_TRI_PKTS], 1);
    CHECK_EQ_U(S.c[GRST_VTX_BYTES], 4 + 5 * 32);
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_STRIP_CONTINUE, 4, 32, 0);
    CHECK_EQ_U(S.c[GRST_TRI_STRIP], 3 + 4);
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_FAN, 4, 32, 0);        /* a quad */
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_FAN_CONTINUE, 1, 32, 0);
    CHECK_EQ_U(S.c[GRST_TRI_FAN], 2 + 1);
    grst_vertex_array(&S, GRST_MODE_POLYGON, 6, 32, 0);
    CHECK_EQ_U(S.c[GRST_TRI_POLY], 4);
    CHECK_EQ_U(S.c[GRST_VERTS], 5 + 4 + 4 + 1 + 6);
    CHECK_EQ_U(S.c[GRST_TRI_PKTS], 5);
}

TEST(vertex_list_packets_hold_fifteen_vertices) {
    reset();
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_STRIP, 15, 36, 0);
    CHECK_EQ_U(S.c[GRST_TRI_PKTS], 1);
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_STRIP, 16, 36, 0);
    CHECK_EQ_U(S.c[GRST_TRI_PKTS], 1 + 2);
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_FAN, 31, 36, 0);
    CHECK_EQ_U(S.c[GRST_TRI_PKTS], 1 + 2 + 3);
    CHECK_EQ_U(S.c[GRST_VTX_BYTES], (1 + 2 + 3) * 4 + (15 + 16 + 31) * 36);
    CHECK_EQ_U(S.c[GRST_TRI_STRIP], 13 + 14);
    CHECK_EQ_U(S.c[GRST_TRI_FAN], 29);
}

TEST(vertex_array_triangles_by_aa_mode_and_whole_triangles_only) {
    reset();
    grst_vertex_array(&S, GRST_MODE_TRIANGLES, 9, 32, 0);
    grst_vertex_array(&S, GRST_MODE_TRIANGLES, 8, 32, 0);   /* (int)Count >= 3: 2 */
    grst_vertex_array(&S, GRST_MODE_TRIANGLES, 2, 32, 0);   /* none */
    CHECK_EQ_U(S.c[GRST_TRI_ARRAY], 5);
    grst_vertex_array(&S, GRST_MODE_TRIANGLES, 6, 32, 1);   /* _grAADrawTriangles */
    CHECK_EQ_U(S.c[GRST_TRI_AA], 2);
    CHECK_EQ_U(S.c[GRST_TRI_ARRAY], 5);
    /* their vertices and culls are grDrawTriangle's to count, not the array's */
    CHECK_EQ_U(S.c[GRST_VERTS], 0);
}

TEST(vertex_array_points_lines_and_degenerate_counts) {
    reset();
    grst_vertex_array(&S, GRST_MODE_POINTS, 7, 32, 0);
    grst_vertex_array(&S, GRST_MODE_LINE_STRIP, 4, 32, 0);
    grst_vertex_array(&S, GRST_MODE_LINES, 5, 32, 0);
    CHECK_EQ_U(S.c[GRST_POINTS], 7);
    CHECK_EQ_U(S.c[GRST_LINES], 3 + 2);
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_STRIP, 0, 32, 0);
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_STRIP, -3, 32, 0);   /* (FxI32) of a huge FxU32 */
    CHECK_EQ_U(S.c[GRST_VERTS], 0);
    /* two strip vertices are WRITTEN, though they make no triangle */
    grst_vertex_array(&S, GRST_MODE_TRIANGLE_STRIP, 2, 32, 0);
    CHECK_EQ_U(S.c[GRST_TRI_STRIP], 0);
    CHECK_EQ_U(S.c[GRST_VERTS], 2);
    grst_vertex_array(&S, 99, 30, 32, 0);                           /* not a mode */
    CHECK_EQ_U(S.c[GRST_VERTS], 2);
}

/* ---- 5. the waits ----------------------------------------------------------- */

TEST(room_waits_polls_spins_and_wedge_breaks) {
    reset();
    grst_room_wait(&S, 1000, 1, 0);     /* one read freed enough: polled, no spin */
    grst_room_wait(&S, 9000, 4, 0);     /* the card had to drain: spun */
    grst_room_wait(&S, 5, GRST_WEDGE_POLLS + 1, 1);
    CHECK_EQ_U(S.c[GRST_ROOM_WAITS], 3);
    CHECK_EQ_U(S.c[GRST_ROOM_SPINS], 2);
    CHECK_EQ_U(S.c[GRST_ROOM_POLLS], 1 + 4 + GRST_WEDGE_POLLS + 1);
    CHECK_EQ_U(S.c[GRST_ROOM_CYC], 10005);
    CHECK_EQ_U(S.c[GRST_ROOM_WEDGE], 1);
}

TEST(swap_throttle_calls_are_spins_plus_one_except_at_a_wedge_break) {
    reset();
    grst_swap_wait(&S, 100, 0);         /* under the limit at once: one call */
    CHECK_EQ_U(S.c[GRST_SWAP_POLLS], 1);
    CHECK_EQ_U(S.c[GRST_SWAP_WAITS], 0);
    grst_swap_wait(&S, 700, 2);         /* two over, the third under */
    CHECK_EQ_U(S.c[GRST_SWAP_POLLS], 1 + 3);
    CHECK_EQ_U(S.c[GRST_SWAP_WAITS], 1);
    /* the WEDGE-BREAK leaves on ++swapSpins > 4000000 without another call */
    grst_swap_wait(&S, 1, GRST_WEDGE_POLLS + 1);
    CHECK_EQ_U(S.c[GRST_SWAP_POLLS], 1 + 3 + GRST_WEDGE_POLLS + 1);
    CHECK_EQ_U(S.c[GRST_SWAP_WEDGE], 1);
    CHECK_EQ_U(S.c[GRST_SWAP_CYC], 801);
}

TEST(idle_waits_count_busy_reads_and_bound_hits) {
    reset();
    grst_idle_wait(&S, 50, 0);
    grst_idle_wait(&S, 70, 12);
    grst_idle_wait(&S, 9, GRST_WEDGE_POLLS + 1);
    CHECK_EQ_U(S.c[GRST_IDLE_WAITS], 3);
    CHECK_EQ_U(S.c[GRST_IDLE_BUSY], 12 + GRST_WEDGE_POLLS + 1);
    CHECK_EQ_U(S.c[GRST_IDLE_CYC], 129);
    CHECK_EQ_U(S.c[GRST_IDLE_WEDGE], 1);
}

/* ---- 6. texel downloads per frame ------------------------------------------- */

TEST(texture_frames_last_frame_and_largest_frame) {
    reset();
    grst_texels(&S, 100);
    grst_texels(&S, 300);
    grst_table(&S, 1024);               /* a palette: not a texel download */
    grst_frame_end(&S);                 /* frame 1: 400 bytes */
    grst_table(&S, 1024);
    grst_frame_end(&S);                 /* frame 2: tables only */
    grst_texels(&S, 50);
    grst_frame_end(&S);                 /* frame 3: 50 bytes */
    grst_frame_end(&S);                 /* frame 4: nothing */
    CHECK_EQ_U(S.c[GRST_FRAMES], 4);
    CHECK_EQ_U(S.c[GRST_TEX_FRAMES], 2);
    CHECK_EQ_U(S.texLastFrame, 3);
    CHECK_EQ_U(S.texMaxFrameBytes, 400);
    CHECK_EQ_U(S.c[GRST_TEX_BYTES], 450);
    CHECK_EQ_U(S.c[GRST_TABLE_LOADS], 2);
    CHECK_EQ_U(S.c[GRST_TABLE_BYTES], 2048);
    /* a download after the last swap belongs to frame 5, which never swapped */
    grst_texels(&S, 4096);
    grst_session_end(&S);
    CHECK_EQ_U(S.c[GRST_FRAMES], 4);
    CHECK_EQ_U(S.c[GRST_TEX_FRAMES], 3);
    CHECK_EQ_U(S.texLastFrame, 5);
    CHECK_EQ_U(S.texMaxFrameBytes, 4096);
    /* an inverted row range is 0 bytes, never a negative long made huge */
    grst_texels(&S, -64);
    CHECK_EQ_U(S.c[GRST_TEX_BYTES], 450 + 4096);
}

/* ---- 7. muldiv ---------------------------------------------------------------- */

TEST(muldiv_rounds_and_survives_session_sized_operands) {
    CHECK_EQ_U(grst_muldiv(7, 1000, 3), 2333);
    CHECK_EQ_U(grst_muldiv(2, 1000, 3), 667);
    CHECK_EQ_U(grst_muldiv(1, 1, 2), 1);            /* .5 rounds up */
    CHECK_EQ_U(grst_muldiv(5, 7, 0), 0);
    /* an hour of waiting at 2 GHz: 7.2e12 cycles -> 3.6e9 microseconds;
     * cycles * 10^6 alone is 7.2e18, at the edge of 2^64 */
    CHECK_EQ_U(grst_muldiv(7200000000000ULL, 1000000, 2000000000ULL), 3600000000ULL);
    /* the open-time calibration: rdtsc delta x QPC frequency / QPC delta,
     * 1e8 cycles in 178977 ticks (50 ms) of a 3.579545 MHz QPC */
    CHECK_EQ_U(grst_muldiv(100000000ULL, 3579545ULL, 178977ULL), 2000002794ULL);
    /* remainder x multiplier past 2^64 (1e12 x 1e9): the remainder and the
     * divisor are halved together - approximate in the far digits only,
     * never an overflowed product (exact: 333333333333333) */
    {
        const grst_u64 v = grst_muldiv(1000000000000000000ULL, 1000000000ULL, 3000000000000ULL);
        CHECK(v > 333333333333000ULL && v < 333333333334000ULL,
              "1e18 * 1e9 / 3e12 ~ 3.333e14");
    }
}

/* ---- 8. the JSON line -------------------------------------------------------- */

static grst_report R;

static void sample(void)
{
    reset();
    memset(&R, 0, sizeof(R));
    R.end = "close";
    R.exe = "quake3.exe";
    R.trisetup = "c";
    R.pid = 1234;
    R.year = 2026; R.month = 12; R.day = 5; R.hour = 9; R.minute = 7; R.second = 3;
    R.width = 1024; R.height = 768; R.bpp = 32; R.aaSamples = 1;
    R.chips = 4; R.sli = 4; R.buffers = 3; R.refreshHz = 75;
    R.fifoSize = 0xFF000;
    R.wallUs = 12345678;                /* 12.345678 s */
    R.tscHz = 2000000000ULL;
    R.tscHzSession = 1999999000ULL;
    R.fifoBytes = 4000000;
    S.tscOk = 1;
    S.c[GRST_FRAMES] = 4;
    S.c[GRST_TRI_DT] = 13;              /* 10 direct + 3 from a GR_TRIANGLES array */
    S.c[GRST_TRI_ARRAY] = 3;
    S.c[GRST_TRI_STRIP] = 20;
    S.c[GRST_TRI_FAN] = 6;
    S.c[GRST_TRI_POLY] = 1;
    S.c[GRST_TRI_AA] = 2;
    S.c[GRST_CULL_BACK] = 5;
    S.c[GRST_CULL_ZERO] = 1;
    S.c[GRST_ROOM_CYC] = 4000000000ULL; /* 2 s at 2 GHz */
    S.c[GRST_SWAP_CYC] = 3;
    S.c[GRST_TEX_FRAMES] = 1;
    S.texLastFrame = 1;
    S.texMaxFrameBytes = 65536;
}

static int has(const char *line, const char *what)
{
    return strstr(line, what) != NULL;
}

TEST(json_line_identity_mode_and_clock) {
    static const char head[] =
        "{\"glide_stats\":1,\"end\":\"close\",\"exe\":\"quake3.exe\",\"pid\":1234,"
        "\"start\":\"2026-12-05T09:07:03\",\"trisetup\":\"c\",";
    char line[GRST_LINE_MAX];
    int n;
    sample();
    n = grst_format_line(line, sizeof(line), &R, &S);
    CHECK(n > 0, "the line fits");
    CHECK_EQ_U((unsigned long) n, strlen(line));
    CHECK(!strncmp(line, head, strlen(head)), "header fields, in order");
    CHECK(has(line, ",\"width\":1024,\"height\":768,\"bpp\":32,\"aa_samples\":1,\"chips\":4,"
                    "\"sli\":4,\"buffers\":3,\"refresh_hz\":75,\"fifo_size\":1044480,"), "mode");
    /* 12345678 us = 12345.678 ms -> 12.346 s; 4 frames / 12.345678 s = 0.324 fps */
    CHECK(has(line, ",\"frames\":4,\"seconds\":12.346,\"fps\":0.324,\"tsc\":true,"
                    "\"tsc_hz\":2000000000,\"tsc_hz_session\":1999999000,"), "clock");
    CHECK(line[n - 1] == '\n' && line[n - 2] == '}', "ends with }\\n");
    CHECK(strchr(line, '\n') == line + n - 1, "exactly one line");
}

TEST(json_line_triangle_partition_and_per_frame) {
    char line[GRST_LINE_MAX];
    sample();
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    /* drawtri = 13 grDrawTriangle calls - 3 that came from the array */
    CHECK(has(line, ",\"tris_drawtri\":{\"total\":10,\"per_frame\":2.500}"), "drawtri");
    CHECK(has(line, ",\"tris_array\":{\"total\":3,\"per_frame\":0.750}"), "array");
    CHECK(has(line, ",\"tris_strip\":{\"total\":20,\"per_frame\":5.000}"), "strip");
    CHECK(has(line, ",\"tris_fan\":{\"total\":6,\"per_frame\":1.500}"), "fan");
    CHECK(has(line, ",\"tris_other\":{\"total\":3,\"per_frame\":0.750}"), "other = polygon + aa");
    CHECK(has(line, ",\"tris_total\":{\"total\":42,\"per_frame\":10.500}"), "total = 10+3+20+6+3");
    CHECK(has(line, ",\"tris_culled\":{\"total\":6,\"per_frame\":1.500}"), "culled");
    CHECK(has(line, ",\"fifo_bytes\":{\"total\":4000000,\"per_frame\":1000000.000}"), "fifo bytes");
}

TEST(json_line_times_need_a_calibrated_tsc) {
    char line[GRST_LINE_MAX];
    sample();
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    CHECK(has(line, ",\"fifo_room_wait_cycles\":{\"total\":4000000000,\"per_frame\":1000000000.000}"),
          "cycles");
    CHECK(has(line, ",\"fifo_room_wait_ms\":{\"total\":2000.000,\"per_frame\":500.000}"), "2 s in 4 frames");
    /* 3 cycles at 2 GHz = 1.5 ns: 0.000 ms, never a negative or a garbage */
    CHECK(has(line, ",\"swap_wait_ms\":{\"total\":0.000,\"per_frame\":0.000}"), "tiny");
    R.tscHz = 0;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    CHECK(has(line, ",\"fifo_room_wait_ms\":{\"total\":null,\"per_frame\":null}"), "no rate: null");
    CHECK(has(line, ",\"fifo_room_wait_cycles\":{\"total\":4000000000,"), "cycles stay");
}

TEST(json_line_without_frames_or_wall_clock_is_null_not_a_division) {
    char line[GRST_LINE_MAX];
    sample();
    S.c[GRST_FRAMES] = 0;
    R.wallUs = 0;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    CHECK(has(line, ",\"frames\":0,\"seconds\":null,\"fps\":null,"), "no clock");
    CHECK(has(line, ",\"tris_strip\":{\"total\":20,\"per_frame\":null}"), "no frames");
    CHECK(has(line, ",\"texdl_frames\":1,\"texdl_last_frame\":1,\"texdl_max_frame_bytes\":65536,"),
          "texture frame fields");
}

TEST(json_line_drawtri_clamps_when_grDrawTriangle_is_not_instrumented) {
    char line[GRST_LINE_MAX];
    sample();
    /* the USE_X86 build: grDrawTriangle is xdrawtri.asm, nothing counts it,
     * while the GR_TRIANGLES array still does */
    S.c[GRST_TRI_DT] = 0;
    R.trisetup = "asm";
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    CHECK(has(line, ",\"tris_drawtri\":{\"total\":0,"), "0, not 2^64 - 3");
    CHECK(has(line, ",\"trisetup\":\"asm\","), "says which");
}

TEST(json_line_escapes_strings) {
    char line[GRST_LINE_MAX];
    sample();
    R.exe = "q\"3\\x\x01\xe9.exe";
    R.end = NULL;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    CHECK(has(line, ",\"exe\":\"q\\\"3\\\\x\\u0001?.exe\","), "quote, backslash, control, high byte");
    CHECK(has(line, "{\"glide_stats\":1,\"end\":null,"), "a missing string is null");
    R.year = 0;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    CHECK(has(line, ",\"start\":null,"), "no local time");
}

TEST(json_line_too_long_is_refused_not_written_truncated) {
    char small[200];
    sample();
    CHECK_EQ_I(grst_format_line(small, sizeof(small), &R, &S), -1);
    CHECK(strlen(small) < sizeof(small), "still NUL-terminated");
    CHECK_EQ_I(grst_format_line(small, 1, &R, &S), -1);
    CHECK_EQ_I(grst_format_line(NULL, 100, &R, &S), -1);
}

MUNIT_MAIN("h5 Glide FX_GLIDE_STATS accounting + JSON line (gstats.h)", {
    RUN(fifo_bytes_without_a_wrap_are_the_pointer_advance);
    RUN(fifo_bytes_across_a_wrap_bank_the_pass_and_the_jump_packet);
    RUN(fifo_autobump_jump_dword_is_written_without_advancing_and_still_counted);
    RUN(fifo_bytes_over_many_wraps_are_exact);
    RUN(fifo_pointer_behind_its_mark_adds_nothing_and_says_so);
    RUN(tri_result_splits_sent_zero_area_backface);
    RUN(tri_with_the_context_lost_is_not_a_cull);
    RUN(vertex_array_strips_fans_polygons);
    RUN(vertex_list_packets_hold_fifteen_vertices);
    RUN(vertex_array_triangles_by_aa_mode_and_whole_triangles_only);
    RUN(vertex_array_points_lines_and_degenerate_counts);
    RUN(room_waits_polls_spins_and_wedge_breaks);
    RUN(swap_throttle_calls_are_spins_plus_one_except_at_a_wedge_break);
    RUN(idle_waits_count_busy_reads_and_bound_hits);
    RUN(texture_frames_last_frame_and_largest_frame);
    RUN(muldiv_rounds_and_survives_session_sized_operands);
    RUN(json_line_identity_mode_and_clock);
    RUN(json_line_triangle_partition_and_per_frame);
    RUN(json_line_times_need_a_calibrated_tsc);
    RUN(json_line_without_frames_or_wall_clock_is_null_not_a_division);
    RUN(json_line_drawtri_clamps_when_grDrawTriangle_is_not_instrumented);
    RUN(json_line_escapes_strings);
    RUN(json_line_too_long_is_refused_not_written_truncated);
})

#endif /* HAVE_GSTATS */
