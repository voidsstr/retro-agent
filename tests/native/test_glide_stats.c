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
 *     at each MakeRoom wrap (the autoBump jump dword included); without the
 *     wrap hook the same pointer movement reads 0 bytes AND is flagged
 *     (fifo_ptr_backwards), never a silent wrong count;
 *  2. a write pointer found BEHIND its mark adds nothing and is counted;
 *  3. grDrawTriangle's setup-proc answer is split sent / zero area /
 *     backfacing, and a call while the context is lost is NOT a cull - lost
 *     as the setup proc itself decides it: its own *lostContext test with
 *     contextP still TRUE (nothing refreshes contextP during an alt-tab), the
 *     case the first version counted as a zero-area cull;
 *  4. grDrawVertexArray's paths partition the triangles: strips n-2 (n when
 *     continued), fans/polygons n-2, GR_TRIANGLES n/3 (antialiased or not),
 *     with _grDrawVertexList's 15-vertex packets for the vertex bytes;
 *  5. the waits: MakeRoom's polls from Glide's always-on fifoStalls counter
 *     (+1 for the WEDGE-BREAK iteration), spins and WEDGE-BREAKs; the swap
 *     throttle (spins+1 calls, spins at a WEDGE-BREAK) and grFinish;
 *  6. texel downloads per frame: frames that had one, the last such frame,
 *     the largest; downloads after the last swap belong to frame N+1; table
 *     loads do not mark a frame;
 *  7. the steady run: the longest run of whole frames with no texel download,
 *     its counters, FIFO bytes and clock as differences - the level load
 *     before it and a menu upload after it are outside it;
 *  8. muldiv rounds and does not overflow at session-sized operands;
 *  9. FX_GLIDE_STATS's value: blanks and one pair of quotes removed, empty =
 *     off, too long = refused;
 * 10. the JSON line: exact keys and values, three-place per-frame averages,
 *     null without frames or without a calibrated TSC, the drawtri/array
 *     partition (clamped for the uninstrumented asm build), string escaping,
 *     the steady block, one line, the worst case fits, -1 on overflow.
 * tests/python/test_glide_stats.py parses the same line with a real JSON
 * parser, checks the hook sites (off = one test of _grStatsOn) and that the
 * vendored copy below is the fork's.
 *
 * The header: the fork clone's working tree when it has it (this worktree's
 * voodoo-cleanroom/build/, else the main tree's), else the copy vendored at
 * voodoo-cleanroom/patches/h5-glide-stats/gstats.h - pinned byte-identical to
 * the fork by test_glide_stats.py - so this test runs on every checkout, not
 * only where the unmerged branch is checked out. -DGSTATS_TEST_VENDORED
 * forces the vendored copy.
 */
#include <string.h>
#include "munit.h"

#define GRST_IMPLEMENTATION
#if defined(__has_include) && !defined(GSTATS_TEST_VENDORED)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h")
#    define GSTATS_FROM "this worktree's retro3dfx-glide clone"
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h"
#  elif __has_include("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h")
#    define GSTATS_FROM "the main tree's retro3dfx-glide clone"
#    include "/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gstats.h"
#  endif
#endif
#ifndef GSTATS_FROM
#  define GSTATS_FROM "the vendored copy voodoo-cleanroom/patches/h5-glide-stats/gstats.h"
#  include "../../voodoo-cleanroom/patches/h5-glide-stats/gstats.h"
#endif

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
    CHECK_EQ_U(S.c[GRST_FIFO_BACKWARDS], 0);
}

TEST(fifo_a_missing_wrap_hook_reads_zero_and_is_flagged_not_a_wrong_count) {
    /* the same pointer movement as above WITHOUT the MakeRoom wrap hook: the
     * pointer is behind the session's mark. The real total reads 0 bytes and
     * fifo_ptr_backwards says why - never the unsigned underflow of ~2^64 a
     * plain "now - mark" would report */
    reset();
    grst_fifo_start(&S, FSTART + 0x80000);
    CHECK_EQ_U(grst_fifo_total(&S, FSTART + 0x200), 0);
    CHECK_EQ_U(S.c[GRST_FIFO_BACKWARDS], 1);
    /* the frame-boundary peek agrees and does not count it again */
    CHECK_EQ_U(grst_fifo_peek(&S, FSTART + 0x200), 0);
    CHECK_EQ_U(S.c[GRST_FIFO_BACKWARDS], 1);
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
    CHECK_EQ_U(grst_fifo_peek(&S, FSTART + 0x40), grst_fifo_total(&S, FSTART + 0x40));
}

/* ---- 2. a pointer behind its mark ----------------------------------------- */

TEST(fifo_pointer_behind_its_mark_adds_nothing_and_says_so) {
    reset();
    grst_fifo_start(&S, FSTART + 0x100);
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
    grst_tri_result(&S, 1, 0, 40);      /* sent: one packet, three 40-byte vertices */
    grst_tri_result(&S, 1, 0, 40);
    grst_tri_result(&S, 0, 0, 40);      /* _grTriCull: zero area */
    grst_tri_result(&S, -1, 0, 40);     /* _grTriCull: backfacing */
    CHECK_EQ_U(S.c[GRST_TRI_DT], 4);
    CHECK_EQ_U(S.c[GRST_VERTS], 6);
    CHECK_EQ_U(S.c[GRST_TRI_PKTS], 2);
    CHECK_EQ_U(S.c[GRST_VTX_BYTES], 2 * (4 + 3 * 40));
    CHECK_EQ_U(S.c[GRST_CULL_ZERO], 1);
    CHECK_EQ_U(S.c[GRST_CULL_BACK], 1);
    CHECK_EQ_U(S.c[GRST_TRI_LOST], 0);
}

TEST(context_lost_is_the_setup_procs_own_test) {
    /* contextP true, the proc's *lostContext test clear: drawing */
    CHECK_EQ_I(grst_context_lost(1, 0), 0);
    /* contextP STILL TRUE through an alt-tab (only MakeRoom and
     * grSelectContext refresh it, and nothing reaches MakeRoom while
     * GR_BEGIN_NOFIFOCHECK returns early) - the flag alone decides */
    CHECK_EQ_I(grst_context_lost(1, 1), 1);
    /* contextP false: grSelectContext installed the null procs */
    CHECK_EQ_I(grst_context_lost(0, 0), 1);
    CHECK_EQ_I(grst_context_lost(0, 1), 1);
}

TEST(tri_while_the_context_is_lost_is_not_a_cull) {
    reset();
    /* internal_trisetup returned 0 from GR_BEGIN_NOFIFOCHECK_RET's lost-
     * context test, contextP still true - the reviewed case */
    grst_tri_result(&S, 0, grst_context_lost(1, 1), 40);
    CHECK_EQ_U(S.c[GRST_TRI_DT], 1);
    CHECK_EQ_U(S.c[GRST_TRI_LOST], 1);
    CHECK_EQ_U(S.c[GRST_CULL_ZERO], 0);
    CHECK_EQ_U(S.c[GRST_VERTS], 0);
    /* the identical answer with the flag clear IS Glide's zero-area cull */
    grst_tri_result(&S, 0, grst_context_lost(1, 0), 40);
    CHECK_EQ_U(S.c[GRST_CULL_ZERO], 1);
    CHECK_EQ_U(S.c[GRST_TRI_LOST], 1);
    /* the null proc (contextP false) answers 0 too: lost, not a cull */
    grst_tri_result(&S, 0, grst_context_lost(0, 0), 40);
    CHECK_EQ_U(S.c[GRST_TRI_LOST], 2);
    CHECK_EQ_U(S.c[GRST_CULL_ZERO], 1);
    /* a "sent" answer with the context gone wrote nothing either */
    grst_tri_result(&S, 1, grst_context_lost(1, 1), 40);
    CHECK_EQ_U(S.c[GRST_TRI_LOST], 3);
    CHECK_EQ_U(S.c[GRST_VTX_BYTES], 0);
    CHECK_EQ_U(S.c[GRST_TRI_DT], 4);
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

TEST(room_polls_are_fifostalls_advance_plus_the_wedge_break_iteration) {
    /* fifo.c's loop: fifoStalls++ ends every iteration but the one that
     * breaks on ++stuckPolls > 4000000 */
    CHECK_EQ_U(grst_room_polls(1, 0), 1);
    CHECK_EQ_U(grst_room_polls(7, 0), 7);
    CHECK_EQ_U(grst_room_polls(GRST_WEDGE_POLLS, 1), GRST_WEDGE_POLLS + 1);
    /* FxU32 wrap of the always-on counter: the hook passes (FxU32) (now - then) */
    CHECK_EQ_U(grst_room_polls((unsigned long) (unsigned int) (0x00000002u - 0xFFFFFFFEu), 0), 4);
}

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
    grst_session_start(&S, FSTART, 0);
    grst_texels(&S, 100);
    grst_texels(&S, 300);
    grst_table(&S, 1024);               /* a palette: not a texel download */
    grst_frame_end(&S, FSTART, 0);      /* frame 1: 400 bytes */
    grst_table(&S, 1024);
    grst_frame_end(&S, FSTART, 0);      /* frame 2: tables only */
    grst_texels(&S, 50);
    grst_frame_end(&S, FSTART, 0);      /* frame 3: 50 bytes */
    grst_frame_end(&S, FSTART, 0);      /* frame 4: nothing */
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

/* ---- 7. the steady run ------------------------------------------------------- */

/* one frame of the simulated session: tris direct grDrawTriangle calls, a
 * texel download of tex bytes (0 = none), FIFO pointer advanced by adv,
 * swap at rdtsc *tsc += 1000 */
static grst_uptr fptr;
static grst_u64  tclk;
static void frame(int tris, long tex, grst_uptr adv)
{
    int k;
    for (k = 0; k < tris; k++)
        grst_tri_result(&S, 1, 0, 40);
    if (tex)
        grst_texels(&S, tex);
    fptr += adv;
    tclk += 1000;
    grst_frame_end(&S, fptr, tclk);
}

static void session(void)
{
    reset();
    fptr = FSTART + 0x100;
    tclk = 5000;
    grst_session_start(&S, fptr, tclk);
}

TEST(steady_run_is_the_longest_download_free_run_not_the_load_or_the_menu) {
    int i;
    session();
    for (i = 0; i < 5; i++)
        frame(1, 65536, 0x100);         /* frames 1-5: the level load uploads */
    for (i = 0; i < 10; i++)
        frame(7, 0, 0x40);              /* frames 6-15: the timed demo */
    frame(2, 4096, 0x80);               /* frame 16: the main menu uploads its art */
    frame(2, 0, 0x80);                  /* frames 17-18: menu, a shorter run */
    frame(2, 0, 0x80);
    grst_session_end(&S);
    CHECK_EQ_U(S.bestStart.frame, 5);
    CHECK_EQ_U(S.bestEnd.frame, 15);
    /* its counters are the demo's alone */
    CHECK_EQ_U(S.bestEnd.c[GRST_TRI_DT] - S.bestStart.c[GRST_TRI_DT], 70);
    CHECK_EQ_U(S.bestEnd.c[GRST_TEX_BYTES] - S.bestStart.c[GRST_TEX_BYTES], 0);
    CHECK_EQ_U(S.bestEnd.fifo - S.bestStart.fifo, 10 * 0x40);
    CHECK_EQ_U(S.bestEnd.tsc - S.bestStart.tsc, 10 * 1000);
    /* while the whole session's say otherwise */
    CHECK_EQ_U(S.c[GRST_TRI_DT], 5 + 70 + 6);
    CHECK_EQ_U(S.c[GRST_TEX_FRAMES], 6);
}

TEST(steady_run_without_any_download_is_the_whole_session) {
    int i;
    session();
    for (i = 0; i < 4; i++)
        frame(3, 0, 0x10);
    grst_session_end(&S);
    CHECK_EQ_U(S.bestStart.frame, 0);
    CHECK_EQ_U(S.bestEnd.frame, 4);
    CHECK_EQ_U(S.bestEnd.c[GRST_TRI_DT], 12);
}

TEST(steady_run_is_none_when_every_frame_uploads) {
    int i;
    session();
    for (i = 0; i < 6; i++)
        frame(3, 512, 0x10);            /* texture thrash: no download-free frame */
    grst_session_end(&S);
    CHECK(S.bestEnd.frame <= S.bestStart.frame, "no run");
}

TEST(steady_run_is_not_cut_by_a_download_after_the_last_swap) {
    int i;
    session();
    frame(1, 100, 0x10);                /* frame 1 uploads */
    for (i = 0; i < 3; i++)
        frame(1, 0, 0x10);              /* frames 2-4 */
    grst_texels(&S, 999);               /* frame 5 uploads and never swaps */
    grst_session_end(&S);
    CHECK_EQ_U(S.bestStart.frame, 1);
    CHECK_EQ_U(S.bestEnd.frame, 4);
}

TEST(steady_run_fifo_bytes_are_exact_across_a_wrap_inside_it) {
    session();
    frame(1, 100, 0x40);                /* frame 1 uploads: the run starts after it */
    frame(1, 0, 0x40);                  /* frame 2 */
    /* MakeRoom wraps during frame 3: the pass up to the end, then 0x30 */
    grst_fifo_wrap(&S, FSTART + FSIZE - 0x20, 0, FSTART);
    fptr = FSTART;
    frame(1, 0, 0x30);                  /* frame 3 */
    grst_session_end(&S);
    CHECK_EQ_U(S.bestStart.frame, 1);
    CHECK_EQ_U(S.bestEnd.frame, 3);
    /* the run starts at frame 1's end (+0x140): frame 2's 0x40 to +0x180,
     * from there to where the pass wrapped (FSIZE - 0x20), then frame 3's
     * 0x30 from the start of the ring */
    CHECK_EQ_U(S.bestEnd.fifo - S.bestStart.fifo,
               0x40 + ((FSIZE - 0x20) - 0x180) + 0x30);
    CHECK_EQ_U(S.c[GRST_FIFO_BACKWARDS], 0);
}

/* ---- 8. muldiv ---------------------------------------------------------------- */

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

/* ---- 9. the environment value ------------------------------------------------- */

TEST(env_path_strips_blanks_and_one_pair_of_quotes) {
    char p[32];
    CHECK_EQ_I(grst_env_path("C:\\vcr\\gs.jsonl", p, sizeof(p)), 1);
    CHECK(!strcmp(p, "C:\\vcr\\gs.jsonl"), "plain");
    /* `set FX_GLIDE_STATS="C:\vcr\gs.jsonl"` keeps the quotes in the value */
    CHECK_EQ_I(grst_env_path("\"C:\\vcr\\gs.jsonl\"", p, sizeof(p)), 1);
    CHECK(!strcmp(p, "C:\\vcr\\gs.jsonl"), "quotes removed");
    /* and `set X=C:\a b.jsonl ` keeps the trailing blank */
    CHECK_EQ_I(grst_env_path("  \" C:\\a b.jsonl \" \t", p, sizeof(p)), 1);
    CHECK(!strcmp(p, "C:\\a b.jsonl"), "blanks around and inside the quotes; the inner blank kept");
    /* one quote alone is not a pair: kept, and the open will say so */
    CHECK_EQ_I(grst_env_path("\"C:\\x", p, sizeof(p)), 1);
    CHECK(!strcmp(p, "\"C:\\x"), "a lone quote is kept");
}

TEST(env_path_empty_is_off_and_too_long_is_refused) {
    char p[8];
    CHECK_EQ_I(grst_env_path(NULL, p, sizeof(p)), 0);
    CHECK_EQ_I(grst_env_path("", p, sizeof(p)), 0);
    CHECK_EQ_I(grst_env_path("   ", p, sizeof(p)), 0);
    CHECK_EQ_I(grst_env_path("\"\"", p, sizeof(p)), 0);
    CHECK(p[0] == '\0', "empty");
    CHECK_EQ_I(grst_env_path("1234567", p, sizeof(p)), 1);      /* 7 + NUL fits 8 */
    CHECK_EQ_I(grst_env_path("12345678", p, sizeof(p)), -1);    /* 8 + NUL does not */
    CHECK(p[0] == '\0', "a refused value leaves no partial name");
    CHECK_EQ_I(grst_env_path("x", p, 0), -1);
}

/* ---- 10. the JSON line -------------------------------------------------------- */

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
    /* frames 2-4 had no download: the steady run (bestStart = frame 1's end) */
    S.bestStart.frame = 1;
    S.bestStart.c[GRST_FRAMES] = 1;
    S.bestStart.c[GRST_TRI_DT] = 4;
    S.bestStart.c[GRST_TRI_ARRAY] = 1;
    S.bestStart.fifo = 1000000;
    S.bestStart.tsc = 10000000000ULL;
    S.bestEnd = S.bestStart;
    S.bestEnd.frame = 4;
    S.bestEnd.c[GRST_FRAMES] = 4;
    S.bestEnd.c[GRST_TRI_DT] = 13;
    S.bestEnd.c[GRST_TRI_ARRAY] = 3;
    S.bestEnd.fifo = 3700000;
    S.bestEnd.tsc = 10000000000ULL + 60000000ULL;    /* 30 ms at 2 GHz */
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

TEST(json_line_steady_block_is_the_runs_differences) {
    char line[GRST_LINE_MAX];
    const char *st;
    sample();
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    st = strstr(line, ",\"steady\":{");
    CHECK(st != NULL, "a steady block");
    if (!st)
        return;
    /* frames 2-4: 3 frames in 30 ms = 0.030 s, 100 fps */
    CHECK(has(st, ",\"steady\":{\"first_frame\":2,\"last_frame\":4,\"frames\":3,"
                  "\"seconds\":0.030,\"fps\":100.000,"), "run and clock");
    /* 13-4 = 9 grDrawTriangle calls, 3-1 = 2 of them from an array */
    CHECK(has(st, ",\"tris_drawtri\":{\"total\":7,\"per_frame\":2.333}"), "drawtri difference");
    CHECK(has(st, ",\"tris_array\":{\"total\":2,\"per_frame\":0.667}"), "array difference");
    CHECK(has(st, ",\"fifo_bytes\":{\"total\":2700000,\"per_frame\":900000.000}"), "fifo difference");
    /* the session scalars are the session's: not repeated in the run */
    CHECK(!has(st, "texdl_frames") && !has(st, "fifo_ptr_backwards") &&
          !has(st, "wedge_breaks"), "no session scalars in the run");
    CHECK(has(st, ",\"lfb_locks\":{\"total\":0,\"per_frame\":0.000}}}\n"), "the block closes the line");
    /* no calibrated rate: the run's clock is null, its counts stay */
    R.tscHz = 0;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    CHECK(has(line, ",\"steady\":{\"first_frame\":2,\"last_frame\":4,\"frames\":3,"
                    "\"seconds\":null,\"fps\":null,"), "null clock");
    /* no run at all */
    S.bestEnd = S.bestStart;
    CHECK(grst_format_line(line, sizeof(line), &R, &S) > 0, "formats");
    CHECK(has(line, ",\"steady\":null}\n"), "null steady");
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

TEST(json_line_worst_case_fits_the_buffer) {
    /* every counter and snapshot field at 2^64-1, an exe name of MAX_PATH
     * control characters (6 bytes each escaped), and the divisors that make
     * the averages longest (1 frame, a 1 Hz rate) as well as the largest:
     * the longest line there is must fit with room to spare */
    static char line[GRST_LINE_MAX];
    static char exe[261];
    const grst_u64 M = ~(grst_u64) 0;
    const grst_u64 div[2] = { 1, ~(grst_u64) 0 };
    int i, a, b, n, longest = 0;
    for (a = 0; a < 2; a++) {
        for (b = 0; b < 2; b++) {
            sample();
            for (i = 0; i < GRST_N; i++) {
                S.c[i] = M;
                S.bestEnd.c[i] = M;
                S.bestStart.c[i] = 0;
            }
            S.c[GRST_FRAMES] = div[a];
            S.bestStart.frame = 0;
            S.bestEnd.frame = div[a];
            S.bestStart.fifo = 0;
            S.bestEnd.fifo = M;
            S.bestStart.tsc = 0;
            S.bestEnd.tsc = M;
            S.texLastFrame = S.texMaxFrameBytes = M;
            memset(exe, 0x01, sizeof(exe) - 1);
            exe[sizeof(exe) - 1] = '\0';
            R.exe = exe;
            R.pid = 0xFFFFFFFFUL;
            R.fifoBytes = R.wallUs = R.tscHzSession = M;
            R.tscHz = div[b];
            n = grst_format_line(line, sizeof(line), &R, &S);
            CHECK(n > 0, "the worst case fits GRST_LINE_MAX");
            if (n > longest)
                longest = n;
        }
    }
    printf("    (longest line: %d of %d bytes)\n", longest, GRST_LINE_MAX);
    CHECK(longest < GRST_LINE_MAX - 1024, "with room to spare");
}

TEST(json_line_too_long_is_refused_not_written_truncated) {
    char small[200];
    sample();
    CHECK_EQ_I(grst_format_line(small, sizeof(small), &R, &S), -1);
    CHECK(strlen(small) < sizeof(small), "still NUL-terminated");
    CHECK_EQ_I(grst_format_line(small, 1, &R, &S), -1);
    CHECK_EQ_I(grst_format_line(NULL, 100, &R, &S), -1);
}

MUNIT_MAIN("h5 Glide FX_GLIDE_STATS accounting + JSON line (gstats.h, " GSTATS_FROM ")", {
    RUN(fifo_bytes_without_a_wrap_are_the_pointer_advance);
    RUN(fifo_bytes_across_a_wrap_bank_the_pass_and_the_jump_packet);
    RUN(fifo_a_missing_wrap_hook_reads_zero_and_is_flagged_not_a_wrong_count);
    RUN(fifo_autobump_jump_dword_is_written_without_advancing_and_still_counted);
    RUN(fifo_bytes_over_many_wraps_are_exact);
    RUN(fifo_pointer_behind_its_mark_adds_nothing_and_says_so);
    RUN(tri_result_splits_sent_zero_area_backface);
    RUN(context_lost_is_the_setup_procs_own_test);
    RUN(tri_while_the_context_is_lost_is_not_a_cull);
    RUN(vertex_array_strips_fans_polygons);
    RUN(vertex_list_packets_hold_fifteen_vertices);
    RUN(vertex_array_triangles_by_aa_mode_and_whole_triangles_only);
    RUN(vertex_array_points_lines_and_degenerate_counts);
    RUN(room_polls_are_fifostalls_advance_plus_the_wedge_break_iteration);
    RUN(room_waits_polls_spins_and_wedge_breaks);
    RUN(swap_throttle_calls_are_spins_plus_one_except_at_a_wedge_break);
    RUN(idle_waits_count_busy_reads_and_bound_hits);
    RUN(texture_frames_last_frame_and_largest_frame);
    RUN(steady_run_is_the_longest_download_free_run_not_the_load_or_the_menu);
    RUN(steady_run_without_any_download_is_the_whole_session);
    RUN(steady_run_is_none_when_every_frame_uploads);
    RUN(steady_run_is_not_cut_by_a_download_after_the_last_swap);
    RUN(steady_run_fifo_bytes_are_exact_across_a_wrap_inside_it);
    RUN(muldiv_rounds_and_survives_session_sized_operands);
    RUN(env_path_strips_blanks_and_one_pair_of_quotes);
    RUN(env_path_empty_is_off_and_too_long_is_refused);
    RUN(json_line_identity_mode_and_clock);
    RUN(json_line_triangle_partition_and_per_frame);
    RUN(json_line_times_need_a_calibrated_tsc);
    RUN(json_line_without_frames_or_wall_clock_is_null_not_a_division);
    RUN(json_line_steady_block_is_the_runs_differences);
    RUN(json_line_drawtri_clamps_when_grDrawTriangle_is_not_instrumented);
    RUN(json_line_escapes_strings);
    RUN(json_line_worst_case_fits_the_buffer);
    RUN(json_line_too_long_is_refused_not_written_truncated);
})
