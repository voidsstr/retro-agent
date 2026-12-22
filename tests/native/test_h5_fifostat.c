/* test_h5_fifostat.c
 *
 * OUR h5 (Voodoo 4/5) Glide's FIFO write-session trace, FX_GLIDE_FIFOSTAT -
 * fork voidsstr/retro3dfx-glide, branch retro3dfx-094l-fifostat (off
 * retro3dfx-094i 2b5366c). Clean-room lane, NOT the vintage retro-3dfx Glide.
 * A MEASUREMENT build: default-off, it changes nothing the card is sent.
 *
 * This file compiles h5fifostat_pin.h beside it: a byte-identical copy of the
 * branch's glide3x/h5/glide3/src/h5fifostat.h (tests/python/
 * test_h5_glide_fifostat.py keeps the two equal). The header is the trace's
 * whole logic and its file format; fifostat.c is only the glue (environment,
 * rdtsc, the file handle), and the off-path cost of the hook sites is checked
 * on the built DLL (vcr-kmd/evidence/perf_1222/glide094l_fifostat/checks/
 * offcost.py), not here.
 *
 * What is pinned, because each mistake turns into a wrong number in a trace
 * that a simulator then believes:
 *  (a) the environment: FX_GLIDE_FIFOSTAT's path (blanks, one pair of
 *      quotes, too long = refused), FX_GLIDE_FIFOSTAT_FRAMES "<first>,<count>"
 *      / ":" / "<first>", malformed = the defaults AND said, the clamps;
 *  (b) a session: bytes = the stream's advance, dur = end - start, the start
 *      time relative to its frame, the source site in the low 24 bits;
 *  (c) the odd cases: a room check over an open session closes it NOEND
 *      (dur 0) or counts it empty, an end with nothing open is an idle end,
 *      a frame's end closes an open session NOEND;
 *  (d) the stream position across FIFO wraps and across a pause/resume;
 *  (e) events: only top-level ones recorded, nesting counted, the per-type
 *      cap counts what it drops; MakeRoom waits recorded nested or not;
 *  (f) frames: a row for every frame, records only inside the window, the
 *      window's end reported once, full buffers counted never overwritten;
 *  (g) the file: header field offsets, the file table, rows, the partial
 *      row, records - the layout fifosim.py parses.
 */
#include "munit.h"
#include <string.h>
#include <stdlib.h>

#define H5FIFOSTAT_IMPL
#include "h5fifostat_pin.h"
#define H5FS_FROM "pinned copy: tests/native/h5fifostat_pin.h (fork retro3dfx-094l-fifostat)"

static h5fs_rec   g_rec[4096];
static h5fs_frame g_frm[64];

static h5fs_u32 rtype(const h5fs_rec *r)  { return r->info >> 28; }
static h5fs_u32 rflags(const h5fs_rec *r) { return (r->info >> 24) & 0xFu; }
static h5fs_u32 rlow(const h5fs_rec *r)   { return r->info & 0xFFFFFFu; }

/* a session the way the glue makes one: open at off, stamp, end at off2 */
static void session(h5fs_state *s, h5fs_u32 off, h5fs_u64 t0, h5fs_u32 off2, h5fs_u64 t1,
                    h5fs_u32 file, h5fs_u32 line, h5fs_u32 flags)
{
    h5fs_session_open(s, h5fs_pos(s, off), file, line, flags);
    h5fs_session_stamp(s, t0);
    h5fs_session_end(s, t1, h5fs_pos(s, off2));
}

/* ---- (a) the environment ------------------------------------------------- */
TEST(env_path_trims_blanks_and_one_pair_of_quotes)
{
    char out[16];
    CHECK_EQ_I(h5fs_env_path(NULL, out, sizeof(out)), 0);
    CHECK_EQ_I(out[0], 0);
    CHECK_EQ_I(h5fs_env_path("", out, sizeof(out)), 0);
    CHECK_EQ_I(h5fs_env_path("  \t ", out, sizeof(out)), 0);
    CHECK_EQ_I(h5fs_env_path("\"\"", out, sizeof(out)), 0);
    CHECK_EQ_I(h5fs_env_path("C:\\t.bin", out, sizeof(out)), 1);
    CHECK(strcmp(out, "C:\\t.bin") == 0, "plain path");
    CHECK_EQ_I(h5fs_env_path("  C:\\t.bin \r\n", out, sizeof(out)), 1);
    CHECK(strcmp(out, "C:\\t.bin") == 0, "blanks and a CR LF around it");
    CHECK_EQ_I(h5fs_env_path(" \"C:\\a b.bin\" ", out, sizeof(out)), 1);
    CHECK(strcmp(out, "C:\\a b.bin") == 0, "a batch's set X=\"...\" keeps the quotes: removed");
    /* exactly fits (15 chars + NUL) and one too long */
    CHECK_EQ_I(h5fs_env_path("C:\\abcdefghijkl", out, sizeof(out)), 1);
    CHECK_EQ_I(h5fs_env_path("C:\\abcdefghijklm", out, sizeof(out)), -1);
    CHECK_EQ_I(out[0], 0);
    CHECK_EQ_I(h5fs_env_path("x", out, 0), -1);
}

TEST(frames_window_parses_and_malformed_falls_back_to_the_defaults)
{
    h5fs_u32 f = 7, c = 7;
    CHECK_EQ_I(h5fs_parse_window(NULL, &f, &c), 0);
    CHECK_EQ_U(f, H5FS_DEF_FIRST); CHECK_EQ_U(c, H5FS_DEF_COUNT);
    CHECK_EQ_I(h5fs_parse_window("", &f, &c), 0);
    CHECK_EQ_I(h5fs_parse_window("150,200", &f, &c), 1);
    CHECK_EQ_U(f, 150); CHECK_EQ_U(c, 200);
    CHECK_EQ_I(h5fs_parse_window("150:20", &f, &c), 1);
    CHECK_EQ_U(f, 150); CHECK_EQ_U(c, 20);
    CHECK_EQ_I(h5fs_parse_window(" 7 , 3 ", &f, &c), 1);
    CHECK_EQ_U(f, 7); CHECK_EQ_U(c, 3);
    CHECK_EQ_I(h5fs_parse_window("40", &f, &c), 1);
    CHECK_EQ_U(f, 40); CHECK_EQ_U(c, H5FS_DEF_COUNT);
    CHECK_EQ_I(h5fs_parse_window("0,0", &f, &c), 1);
    CHECK_EQ_U(f, 0); CHECK_EQ_U(c, 0);
    {
        static const char *bad[] = { "a,b", "1,2,3", ",5", "5,", "5;6", "-1,4", "99999999999,1",
                                     "4294967295,1", "1,4294967295", "12345678901234567890123,1" };
        unsigned i;
        for (i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
            f = c = 7;
            CHECK_EQ_I(h5fs_parse_window(bad[i], &f, &c), -1);
            CHECK_EQ_U(f, H5FS_DEF_FIRST);
            CHECK_EQ_U(c, H5FS_DEF_COUNT);
        }
    }
    CHECK_EQ_I(h5fs_parse_window("4294967294,1", &f, &c), 1);
    CHECK_EQ_U(f, 4294967294u); CHECK_EQ_U(c, 1);
}

TEST(numbers_are_clamped_and_a_bad_one_is_said)
{
    int bad = 0;
    CHECK_EQ_U(h5fs_env_clamped(NULL, 5, 1, 9, &bad), 5);
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_U(h5fs_env_clamped("3", 5, 1, 9, &bad), 3);
    CHECK_EQ_U(h5fs_env_clamped("0", 5, 1, 9, &bad), 1);
    CHECK_EQ_U(h5fs_env_clamped("99", 5, 1, 9, &bad), 9);
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_U(h5fs_env_clamped("1e6", 5, 1, 9, &bad), 5);
    CHECK_EQ_I(bad, 1);
    bad = 0;
    CHECK_EQ_U(h5fs_env_clamped("4294967296", 5, 1, 9, &bad), 5);
    CHECK_EQ_I(bad, 1);
}

/* ---- (b) a session -------------------------------------------------------- */
TEST(a_session_records_bytes_duration_start_and_site)
{
    h5fs_state s;
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 2, 256, 10000, 400);
    CHECK_EQ_U(h5fs_pos(&s, 400), 400);
    session(&s, 400, 10250, 464, 10750, 3, 4321, 0);
    CHECK_EQ_U(s.rec_n, 1);
    CHECK_EQ_U(g_rec[0].t, 250);          /* from the frame's start */
    CHECK_EQ_U(g_rec[0].dur, 500);
    CHECK_EQ_U(g_rec[0].a, 64);
    CHECK_EQ_U(rtype(&g_rec[0]), H5FS_T_SESSION);
    CHECK_EQ_U(rflags(&g_rec[0]), 0);
    CHECK_EQ_U(rlow(&g_rec[0]), (3u << 16) | 4321u);
    CHECK_EQ_U(s.cur.sessions, 1);
    CHECK_EQ_U(s.cur.bytes, 64);
    CHECK_EQ_U(s.cur.sess_cycles, 500);
    CHECK_EQ_U(s.cur.noend, 0);
    CHECK_EQ_U(s.open, 0);
    /* the room check's MakeRoom and Glide's fence ride along as flags */
    session(&s, 464, 11000, 500, 11010, 3, 99, H5FS_F_MAKEROOM | H5FS_F_FENCE | H5FS_F_NOEND);
    CHECK_EQ_U(rflags(&g_rec[1]), H5FS_F_MAKEROOM | H5FS_F_FENCE);   /* NOEND is not the caller's */
    CHECK_EQ_U(s.cur.fences, 1);
    CHECK_EQ_U(s.cur.bytes, 100);
}

TEST(the_site_and_file_table)
{
    h5fs_state s;
    static const char a1[] = "h5/glide3/src/gdraw.c", a2[] = "h5/glide3/src/gdraw.c";
    h5fs_u32 i;
    char name[16][24];
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 1, 256, 0, 0);
    CHECK_EQ_U(h5fs_file_index(&s, NULL), 0);
    CHECK_EQ_U(h5fs_file_index(&s, a1), 1);
    CHECK_EQ_U(h5fs_file_index(&s, a1), 1);
    CHECK_EQ_U(h5fs_file_index(&s, a2), 1);           /* another literal, same text */
    CHECK_EQ_U(h5fs_file_index(&s, "gxdraw.c"), 2);
    CHECK_EQ_U(h5fs_file_index(&s, a1), 1);
    for (i = 0; i < 16; i++)
        snprintf(name[i], sizeof(name[i]), "f%u.c", i);
    for (i = 0; i < 16; i++)
        CHECK_EQ_U(h5fs_file_index(&s, name[i]), 3 + i);
    while (s.nfiles < H5FS_MAXFILES)
        s.file[s.nfiles++] = "filler.c";
    CHECK_EQ_U(h5fs_file_index(&s, "new.c"), 0);      /* full: unknown, never another's index */
    CHECK_EQ_U(h5fs_file_index(&s, name[5]), 8);
    /* the index and line are cut to their fields, never into the type */
    h5fs_session_open(&s, 0, 0x1FF, 0x12345, 0);
    CHECK_EQ_U(s.s_site, (0xFFu << 16) | 0x2345u);
}

/* ---- (c) the odd cases ---------------------------------------------------- */
TEST(a_room_check_over_an_open_session_closes_it_noend_or_empty)
{
    h5fs_state s;
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 1, 256, 0, 0);
    /* a pre-reservation: GR_CHECK_FOR_ROOM, writes, then another room check */
    h5fs_session_open(&s, 0, 1, 10, 0);
    h5fs_session_stamp(&s, 100);
    h5fs_session_open(&s, 32, 1, 20, 0);   /* 32 bytes were written: NOEND */
    h5fs_session_stamp(&s, 200);
    CHECK_EQ_U(s.rec_n, 1);
    CHECK_EQ_U(g_rec[0].a, 32);
    CHECK_EQ_U(g_rec[0].dur, 0);
    CHECK_EQ_U(g_rec[0].t, 100);
    CHECK_EQ_U(rflags(&g_rec[0]), H5FS_F_NOEND);
    CHECK_EQ_U(rlow(&g_rec[0]), (1u << 16) | 10u);
    CHECK_EQ_U(s.cur.noend, 1);
    CHECK_EQ_U(s.cur.sessions, 1);
    CHECK_EQ_U(s.cur.sess_cycles, 0);
    /* nothing written before the next room check: empty, no record */
    h5fs_session_open(&s, 32, 1, 30, 0);
    CHECK_EQ_U(s.rec_n, 1);
    CHECK_EQ_U(s.cur.empty, 1);
    h5fs_session_stamp(&s, 300);
    h5fs_session_end(&s, 350, 48);
    CHECK_EQ_U(s.rec_n, 2);
    CHECK_EQ_U(g_rec[1].dur, 50);
    CHECK_EQ_U(g_rec[1].a, 16);
    /* GR_CHECK_SIZE with nothing open */
    h5fs_session_end(&s, 400, 48);
    CHECK_EQ_U(s.cur.idle_ends, 1);
    CHECK_EQ_U(s.rec_n, 2);
    /* an ended session with nothing written: empty */
    session(&s, 48, 500, 48, 600, 1, 40, 0);
    CHECK_EQ_U(s.cur.empty, 2);
    CHECK_EQ_U(s.cur.sessions, 2);
    CHECK_EQ_U(s.cur.bytes, 48);
}

TEST(a_frames_end_closes_an_open_session_noend)
{
    h5fs_state s;
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 2, 256, 1000, 0);
    h5fs_session_open(&s, 0, 2, 7, 0);
    h5fs_session_stamp(&s, 1100);
    CHECK_EQ_I(h5fs_frame_end(&s, 2000, 24), 0);
    CHECK_EQ_U(s.frm_n, 1);
    CHECK_EQ_U(g_frm[0].noend, 1);
    CHECK_EQ_U(g_frm[0].bytes, 24);
    CHECK_EQ_U(g_frm[0].cycles, 1000);
    CHECK_EQ_U(g_frm[0].fifo_bytes, 24);
    CHECK_EQ_U(g_rec[0].a, 24);
    CHECK_EQ_U(g_rec[0].t, 100);
    CHECK_EQ_U(g_rec[0].dur, 0);                          /* its end was never seen */
    CHECK_EQ_U(g_frm[0].sess_cycles, 0);
    CHECK_EQ_U(rflags(&g_rec[0]), H5FS_F_NOEND);
    CHECK_EQ_U(s.open, 0);
    /* the next frame starts where the last ended */
    CHECK_EQ_U(s.cur.t0_lo, 2000);
    CHECK_EQ_U(s.cur.rec_first, 1);
    CHECK_EQ_U(s.frame, 1);
}

/* ---- (d) the stream position ---------------------------------------------- */
TEST(the_stream_position_runs_on_across_wraps_and_a_pause)
{
    h5fs_state s;
    const h5fs_u32 fifo = 4096;
    h5fs_u64 pause_pos;
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 2, 256, 0, 1000);
    session(&s, 1000, 10, 3000, 20, 1, 1, 0);            /* 2000 bytes */
    session(&s, 3000, 30, 4000, 40, 1, 2, 0);            /* 1000 bytes */
    /* MakeRoom wraps at 4000 with a 4-byte jump packet (autoBump) */
    h5fs_wrap(&s, 4000 + 4);
    CHECK_EQ_U(s.cur.wraps, 1);
    CHECK_EQ_U(h5fs_pos(&s, 0), 4004);
    session(&s, 0, 50, 96, 60, 1, 3, 0);                 /* 96 bytes after the wrap */
    CHECK_EQ_U(g_rec[2].a, 96);
    CHECK_EQ_I(h5fs_frame_end(&s, 100, h5fs_pos(&s, 96)), 0);
    CHECK_EQ_U(g_frm[0].fifo_bytes, 4004 - 1000 + 96);    /* the jump packet counts */
    CHECK_EQ_U(g_frm[0].bytes, 3096);
    CHECK_EQ_U(g_frm[0].wraps, 1);
    /* a non-autoBump wrap: the two jump dwords already advanced the pointer */
    h5fs_wrap(&s, fifo - 8);
    CHECK_EQ_U(h5fs_pos(&s, 0), 4004 + fifo - 8);
    /* pause at offset 200, then a new open with the pointer at offset 3000:
     * the stream continues from the paused position */
    pause_pos = h5fs_pos(&s, 200);
    h5fs_rebase(&s, pause_pos, 3000);
    CHECK_EQ_U(h5fs_pos(&s, 3000), pause_pos);
    session(&s, 3000, 200, 3016, 210, 1, 4, 0);
    CHECK_EQ_U(g_rec[3].a, 16);
}

/* ---- (e) events and MakeRoom ---------------------------------------------- */
TEST(only_top_level_events_are_recorded_and_nesting_is_counted)
{
    h5fs_state s;
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 1, 256, 0, 0);
    h5fs_ev_begin(&s);                                    /* grFinish */
    h5fs_ev_begin(&s);                                    /* its grSstStatus polls */
    h5fs_ev_end(&s, H5FS_T_STATUS, 110, 120, 0x1234);
    h5fs_ev_begin(&s);
    h5fs_ev_end(&s, H5FS_T_STATUS, 130, 140, 0x1235);
    h5fs_makeroom_wait(&s, 150, 190, 7, 0);               /* a MakeRoom wait inside grFinish */
    h5fs_ev_end(&s, H5FS_T_FINISH, 100, 200, 0);
    CHECK_EQ_U(s.depth, 0);
    CHECK_EQ_U(s.rec_n, 2);
    CHECK_EQ_U(rtype(&g_rec[0]), H5FS_T_MAKEROOM);
    CHECK_EQ_U(rflags(&g_rec[0]), H5FS_F_NESTED);
    CHECK_EQ_U(g_rec[0].a, 7);
    CHECK_EQ_U(g_rec[0].dur, 40);
    CHECK_EQ_U(rtype(&g_rec[1]), H5FS_T_FINISH);
    CHECK_EQ_U(g_rec[1].t, 100);
    CHECK_EQ_U(g_rec[1].dur, 100);
    CHECK_EQ_U(rlow(&g_rec[1]), 2);                       /* two events nested inside it */
    CHECK_EQ_U(s.cur.ev_nested, 2);
    CHECK_EQ_U(s.cur.ev_n[H5FS_T_FINISH], 1);
    CHECK_EQ_U(s.cur.ev_n[H5FS_T_STATUS], 0);
    CHECK_EQ_U(s.cur.ev_cycles[H5FS_T_FINISH], 100);
    CHECK_EQ_U(s.cur.mr_waits, 1);
    CHECK_EQ_U(s.cur.mr_wait_cycles, 40);
    CHECK_EQ_U(s.cur.mr_polls, 7);
    /* a top-level one now: its nest count starts again */
    h5fs_ev_begin(&s);
    h5fs_ev_end(&s, H5FS_T_STATUS, 300, 305, 9);
    CHECK_EQ_U(rlow(&g_rec[2]), 0);
    CHECK_EQ_U(g_rec[2].a, 9);
    CHECK_EQ_U(s.cur.ev_n[H5FS_T_STATUS], 1);
    /* a MakeRoom wait at top level, WEDGE-BREAK */
    h5fs_makeroom_calls(&s, 3);
    h5fs_makeroom_wait(&s, 400, 900, 1000, 1);
    CHECK_EQ_U(rflags(&g_rec[3]), 0);
    CHECK_EQ_U(rlow(&g_rec[3]), 1);
    CHECK_EQ_U(s.cur.mr_calls, 3);
}

TEST(the_per_type_event_cap_counts_what_it_drops)
{
    h5fs_state s;
    int i;
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 2, 2, 0, 0);
    for (i = 0; i < 5; i++) {
        h5fs_ev_begin(&s);
        h5fs_ev_end(&s, H5FS_T_STATUS, 10 * i, 10 * i + 3, 0);
    }
    h5fs_ev_begin(&s);
    h5fs_ev_end(&s, H5FS_T_FINISH, 100, 150, 0);
    CHECK_EQ_U(s.rec_n, 3);                 /* 2 STATUS + 1 FINISH */
    CHECK_EQ_U(s.cur.ev_dropped, 3);
    CHECK_EQ_U(s.cur.ev_n[H5FS_T_STATUS], 5);
    CHECK_EQ_U(s.cur.ev_cycles[H5FS_T_STATUS], 15);
    /* the cap is per frame */
    h5fs_frame_end(&s, 200, 0);
    h5fs_ev_begin(&s);
    h5fs_ev_end(&s, H5FS_T_STATUS, 210, 220, 0);
    CHECK_EQ_U(s.rec_n, 4);
    CHECK_EQ_U(s.cur.ev_dropped, 0);
    /* an end with no begin (the trace started inside an event) is top level */
    h5fs_ev_end(&s, H5FS_T_FLUSH, 230, 240, 0);
    CHECK_EQ_U(s.depth, 0);
    CHECK_EQ_U(s.cur.ev_n[H5FS_T_FLUSH], 1);
}

/* ---- (f) frames and the window -------------------------------------------- */
TEST(every_frame_gets_a_row_and_only_the_window_keeps_records)
{
    h5fs_state s;
    h5fs_u32 f;
    int done = 0, ends = 0;
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 2, 3, 256, 0, 0);
    for (f = 0; f < 7; f++) {
        session(&s, 0, 1000 * f + 10, 64, 1000 * f + 20, 1, f, 0);
        h5fs_wrap(&s, 64);
        done = h5fs_frame_end(&s, 1000 * f + 1000, h5fs_pos(&s, 0));
        if (done) {
            ends++;
            CHECK_EQ_U(f, 4);               /* the window's last frame: 2 + 3 - 1 */
        }
    }
    CHECK_EQ_I(ends, 1);
    CHECK_EQ_U(s.window_done, 1);
    CHECK_EQ_U(s.frm_n, 7);
    CHECK_EQ_U(s.rec_n, 3);
    for (f = 0; f < 7; f++) {
        CHECK_EQ_U(g_frm[f].sessions, 1);
        CHECK_EQ_U(g_frm[f].bytes, 64);
        CHECK_EQ_U(g_frm[f].fifo_bytes, 64);
        CHECK_EQ_U(g_frm[f].cycles, 1000);
        CHECK_EQ_U(!!(g_frm[f].marks & H5FS_M_WINDOW), f >= 2 && f <= 4);
        CHECK_EQ_U(g_frm[f].rec_n, (f >= 2 && f <= 4) ? 1u : 0u);
    }
    CHECK_EQ_U(g_frm[2].rec_first, 0);
    CHECK_EQ_U(g_frm[3].rec_first, 1);
    CHECK_EQ_U(g_frm[5].rec_first, 3);
    CHECK_EQ_U(rlow(&g_rec[0]) & 0xFFFFu, 2);           /* frame 2's session (line = frame) */
    CHECK_EQ_U(rlow(&g_rec[2]) & 0xFFFFu, 4);
    /* a window of 0 frames keeps no record and never ends */
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 0, 256, 0, 0);
    session(&s, 0, 10, 64, 20, 1, 1, 0);
    CHECK_EQ_I(h5fs_frame_end(&s, 100, 64), 0);
    CHECK_EQ_U(s.rec_n, 0);
    CHECK_EQ_U(g_frm[0].sessions, 1);
    CHECK_EQ_U(s.window_done, 0);
}

TEST(full_buffers_are_counted_and_never_overwritten)
{
    h5fs_state s;
    h5fs_frame frm[2];
    int f;
    h5fs_init(&s, g_rec, 2, frm, 2, 0, 10, 256, 0, 0);
    session(&s, 0, 1, 8, 2, 1, 1, 0);
    session(&s, 8, 3, 16, 4, 1, 2, 0);
    session(&s, 16, 5, 24, 6, 1, 3, 0);
    h5fs_ev_begin(&s);
    h5fs_ev_end(&s, H5FS_T_FINISH, 7, 9, 0);
    CHECK_EQ_U(s.rec_n, 2);
    CHECK_EQ_U(s.rec_dropped, 2);
    CHECK_EQ_U(s.cur.rec_dropped, 2);
    CHECK_EQ_U(s.cur.sessions, 3);            /* the totals still see everything */
    CHECK_EQ_U(s.cur.bytes, 24);
    CHECK_EQ_U(rlow(&g_rec[1]) & 0xFFFFu, 2);
    for (f = 0; f < 4; f++)
        h5fs_frame_end(&s, 100 * (f + 1), 24);
    CHECK_EQ_U(s.frm_n, 2);
    CHECK_EQ_U(s.frames_lost, 2);
    CHECK_EQ_U(frm[0].sessions, 3);           /* row 0 kept, not overwritten */
    CHECK_EQ_U(frm[1].sessions, 0);
    CHECK_EQ_U(s.frame, 4);
}

TEST(the_partial_row_is_the_frame_so_far_and_changes_nothing)
{
    h5fs_state s;
    h5fs_frame row;
    h5fs_init(&s, g_rec, 4096, g_frm, 64, 0, 5, 256, 5000, 100);
    session(&s, 100, 5100, 160, 5200, 1, 1, 0);
    h5fs_partial_row(&s, 5600, 260, &row);
    CHECK_EQ_U(row.cycles, 600);
    CHECK_EQ_U(row.fifo_bytes, 160);
    CHECK(row.marks & H5FS_M_PARTIAL, "marked partial");
    CHECK(row.marks & H5FS_M_WINDOW, "and in the window");
    CHECK_EQ_U(row.sessions, 1);
    CHECK_EQ_U(s.cur.cycles, 0);
    CHECK(!(s.cur.marks & H5FS_M_PARTIAL), "the state is untouched");
    CHECK_EQ_U(s.frm_n, 0);
    h5fs_mark(&s, H5FS_T_CLOSE, 5700);
    CHECK(s.cur.marks & H5FS_M_CLOSE, "close mark");
    CHECK_EQ_U(rtype(&g_rec[1]), H5FS_T_CLOSE);
    CHECK_EQ_U(g_rec[1].t, 700);
    CHECK_EQ_U(g_rec[1].dur, 0);
}

/* ---- (g) the file ---------------------------------------------------------- */
typedef struct { unsigned char *p; size_t n, cap; int fail_at; int calls; } sink_t;

static int sink_put(void *ctx, const void *p, h5fs_u32 n)
{
    sink_t *k = (sink_t *) ctx;
    k->calls++;
    if (k->fail_at && k->calls == k->fail_at)
        return 0;
    if (k->n + n > k->cap)
        return 0;
    memcpy(k->p + k->n, p, n);
    k->n += n;
    return 1;
}

static h5fs_u32 rd32(const unsigned char *p)
{
    return (h5fs_u32) p[0] | ((h5fs_u32) p[1] << 8) | ((h5fs_u32) p[2] << 16) | ((h5fs_u32) p[3] << 24);
}

TEST(the_file_layout_is_the_documented_one)
{
    h5fs_state s;
    h5fs_meta m;
    static unsigned char buf[65536];
    sink_t k = { buf, 0, sizeof(buf), 0, 0 };
    const unsigned char *h = buf, *rows, *recs;
    h5fs_u32 i;
    static const char build[] = "retro3dfx-094l-fifostat h5 glide3x c-trisetup v1 "
                                "and a tail longer than sixty-four bytes";

    h5fs_init(&s, g_rec, 4096, g_frm, 64, 1, 1, 256, 1000, 0);
    session(&s, 0, 1010, 32, 1020, h5fs_file_index(&s, "src\\gdraw.c"), 77, 0);
    h5fs_frame_end(&s, 2000, 32);
    session(&s, 32, 2100, 96, 2150, h5fs_file_index(&s, "h5/glide3/src/gxdraw.c"), 345, H5FS_F_FENCE);
    CHECK_EQ_I(h5fs_frame_end(&s, 3000, 96), 1);
    session(&s, 96, 3100, 128, 3110, 2, 346, 0);

    memset(&m, 0, sizeof(m));
    m.flags = H5FS_H_CTRISETUP | H5FS_H_AT_CLOSE;
    m.tsc_hz = 2000000000ull + 0x100000000ull;
    m.hook_cycles = 61; m.rdtsc_cycles = 33;
    m.fifo_bytes = 0x40000; m.chips = 4; m.width = 1024; m.height = 768; m.bpp = 16; m.aa = 1;
    m.fence_limit = 0x10000; m.pid = 4242; m.writes = 2; m.opens = 1;
    m.build = build;
    m.exe = "WolfSP.exe";
    CHECK_EQ_I(h5fs_serialize(&s, &m, 1, 3500, 128, sink_put, &k), 1);

    CHECK(memcmp(h, "H5FIFOST", 8) == 0, "magic");
    CHECK_EQ_U(rd32(h + 8), H5FS_VERSION);
    CHECK_EQ_U(rd32(h + 12), 256);
    CHECK_EQ_U(rd32(h + 16), 16);
    CHECK_EQ_U(rd32(h + 20), 216);
    CHECK_EQ_U(rd32(h + 24), 64);
    CHECK_EQ_U(rd32(h + 28), 2);                         /* files */
    CHECK_EQ_U(rd32(h + 32), 1);                         /* window first */
    CHECK_EQ_U(rd32(h + 36), 1);                         /* window count */
    CHECK_EQ_U(rd32(h + 40), 1);                         /* records: frame 1's only */
    CHECK_EQ_U(rd32(h + 44), 4096);
    CHECK_EQ_U(rd32(h + 48), 0);
    CHECK_EQ_U(rd32(h + 52), 3);                         /* 2 rows + the partial one */
    CHECK_EQ_U(rd32(h + 56), 3);
    CHECK_EQ_U(rd32(h + 60), 0);
    CHECK_EQ_U(rd32(h + 64), 256);
    CHECK_EQ_U(rd32(h + 68), H5FS_H_CTRISETUP | H5FS_H_AT_CLOSE | H5FS_H_WINDOW_DONE | H5FS_H_PARTIAL_ROW);
    CHECK_EQ_U(rd32(h + 72), (h5fs_u32) m.tsc_hz);
    CHECK_EQ_U(rd32(h + 76), 1);
    CHECK_EQ_U(rd32(h + 80), 61);
    CHECK_EQ_U(rd32(h + 84), 33);
    CHECK_EQ_U(rd32(h + 88), 0x40000);
    CHECK_EQ_U(rd32(h + 92), 4);
    CHECK_EQ_U(rd32(h + 96), 1024);
    CHECK_EQ_U(rd32(h + 100), 768);
    CHECK_EQ_U(rd32(h + 104), 16);
    CHECK_EQ_U(rd32(h + 108), 1);
    CHECK_EQ_U(rd32(h + 112), 0x10000);
    CHECK_EQ_U(rd32(h + 116), 4242);
    CHECK_EQ_U(rd32(h + 120), 2);
    CHECK_EQ_U(rd32(h + 124), 1);
    CHECK(memcmp(h + 128, build, 63) == 0, "build string");
    CHECK_EQ_U(h[128 + 63], 0);                          /* cut, NUL terminated */
    CHECK(strcmp((const char *) h + 192, "WolfSP.exe") == 0, "exe");
    for (i = 192 + 11; i < 256; i++)
        CHECK_EQ_U(h[i], 0);
    /* the file table: base names */
    CHECK(strcmp((const char *) buf + 256, "gdraw.c") == 0, "entry 1, a backslash path");
    CHECK(strcmp((const char *) buf + 256 + 64, "gxdraw.c") == 0, "entry 2, a slash path");
    /* rows, then the records */
    rows = buf + 256 + 2 * 64;
    CHECK_EQ_U(rd32(rows + 0 * 216 + 8), 1000);          /* row 0 cycles */
    CHECK_EQ_U(rd32(rows + 1 * 216 + 8), 1000);
    CHECK_EQ_U(rd32(rows + 1 * 216 + 16), 64);           /* row 1 bytes */
    CHECK_EQ_U(rd32(rows + 1 * 216 + 56), 1);            /* row 1 fences: u32 #14 */
    CHECK_EQ_U(rd32(rows + 2 * 216 + 8), 500);           /* partial row: 3500 - 3000 */
    CHECK_EQ_U(rd32(rows + 2 * 216 + 24), 32);           /* its fifo_bytes */
    CHECK_EQ_U(rd32(rows + 2 * 216 + 84) & H5FS_M_PARTIAL, H5FS_M_PARTIAL);   /* marks: u32 #21 */
    recs = rows + 3 * 216;
    CHECK_EQ_U(rd32(recs + 0), 100);                     /* t from frame 1's start */
    CHECK_EQ_U(rd32(recs + 4), 50);
    CHECK_EQ_U(rd32(recs + 8), 64);
    CHECK_EQ_U(rd32(recs + 12), (H5FS_F_FENCE << 24) | (2u << 16) | 345u);
    CHECK_EQ_U(k.n, 256 + 2 * 64 + 3 * 216 + 1 * 16);
    /* without the partial row */
    k.n = 0; k.calls = 0;
    CHECK_EQ_I(h5fs_serialize(&s, &m, 0, 0, 0, sink_put, &k), 1);
    CHECK_EQ_U(rd32(buf + 52), 2);
    CHECK_EQ_U(rd32(buf + 68) & H5FS_H_PARTIAL_ROW, 0);
    CHECK_EQ_U(k.n, 256 + 2 * 64 + 2 * 216 + 16);
    /* a failed write is reported */
    for (i = 1; i <= 5; i++) {
        k.n = 0; k.calls = 0; k.fail_at = (int) i;
        CHECK_EQ_I(h5fs_serialize(&s, &m, 1, 3500, 128, sink_put, &k), 0);
    }
}

TEST(the_row_and_record_layouts_are_the_documented_sizes_and_orders)
{
    h5fs_frame f;
    CHECK_EQ_U(sizeof(h5fs_rec), 16);
    CHECK_EQ_U(sizeof(h5fs_frame), 216);
    CHECK_EQ_U((size_t) ((char *) &f.cycles - (char *) &f), 8);
    CHECK_EQ_U((size_t) ((char *) &f.mr_calls - (char *) &f), 40);
    CHECK_EQ_U((size_t) ((char *) &f.fences - (char *) &f), 56);
    CHECK_EQ_U((size_t) ((char *) &f.rec_first - (char *) &f), 64);
    CHECK_EQ_U((size_t) ((char *) &f.marks - (char *) &f), 84);
    CHECK_EQ_U((size_t) ((char *) &f.ev_n - (char *) &f), 88);
    CHECK_EQ_U((size_t) ((char *) &f.ev_cycles - (char *) &f), 88 + 64);
    CHECK_EQ_U(H5FS_HEADER_BYTES, 256);
    CHECK_EQ_U(H5FS_BUILD_BYTES + H5FS_EXE_BYTES, 128);
}

MUNIT_MAIN("h5 Glide FIFO write-session trace (FIFOSTAT, 094l)",
    printf("  header: %s\n", H5FS_FROM);
    RUN(env_path_trims_blanks_and_one_pair_of_quotes);
    RUN(frames_window_parses_and_malformed_falls_back_to_the_defaults);
    RUN(numbers_are_clamped_and_a_bad_one_is_said);
    RUN(a_session_records_bytes_duration_start_and_site);
    RUN(the_site_and_file_table);
    RUN(a_room_check_over_an_open_session_closes_it_noend_or_empty);
    RUN(a_frames_end_closes_an_open_session_noend);
    RUN(the_stream_position_runs_on_across_wraps_and_a_pause);
    RUN(only_top_level_events_are_recorded_and_nesting_is_counted);
    RUN(the_per_type_event_cap_counts_what_it_drops);
    RUN(every_frame_gets_a_row_and_only_the_window_keeps_records);
    RUN(full_buffers_are_counted_and_never_overwritten);
    RUN(the_partial_row_is_the_frame_so_far_and_changes_nothing);
    RUN(the_file_layout_is_the_documented_one);
    RUN(the_row_and_record_layouts_are_the_documented_sizes_and_orders);
)
