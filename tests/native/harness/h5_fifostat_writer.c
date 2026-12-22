/* h5_fifostat_writer.c - writes an FX_GLIDE_FIFOSTAT trace with the TRUE trace code.
 *
 * Clean-room lane, h5 Glide measurement build retro3dfx-094l-fifostat. This program
 * compiles the pinned copy of the branch's h5fifostat.h (tests/native/h5fifostat_pin.h,
 * kept equal to the fork's by tests/python/test_h5_glide_fifostat.py) and drives it the
 * way the DLL's glue (fifostat.c) does: sessions opened and stamped at room checks, ended
 * at GR_CHECK_SIZE, events begun and ended, MakeRoom waits, a FIFO wrap, frames ended at
 * swaps. It serializes the result with h5fs_serialize - the same function the DLL calls -
 * to argv[1], and prints what it put in as one JSON object on stdout, so that
 * tests/python/test_fifosim.py can check the reader (vcr-kmd/evidence/perf_1222/
 * glide094l_fifostat/fifosim.py) against a file the C code wrote, not one Python wrote.
 */
#include <stdio.h>
#include <string.h>

#define H5FIFOSTAT_IMPL
#include "h5fifostat_pin.h"

static h5fs_rec   rec[256];
static h5fs_frame frm[16];

static int fput(void *ctx, const void *p, h5fs_u32 n)
{
    return fwrite(p, 1, n, (FILE *) ctx) == n;
}

int main(int argc, char **argv)
{
    h5fs_state s;
    h5fs_meta m;
    FILE *f;
    h5fs_u64 t = 1000000;           /* the clock */
    h5fs_u32 off = 4096;            /* the write pointer's offset in an 8192-byte FIFO */
    h5fs_u32 fr, k;
    const h5fs_u32 fifo = 8192;
    unsigned long long frame_bytes[8] = { 0 };
    int done_at = -1;
    static const char *const files[2] = { "h5/glide3/src/gdraw.c", "h5\\glide3\\src\\gxdraw.c" };
    char path[32];
    h5fs_u32 first, count, evcap;
    int bad = 0;
    unsigned long long paused_pos = 0;

    if (argc != 2) {
        fprintf(stderr, "usage: %s OUT.bin\n", argv[0]);
        return 2;
    }
    /* the variable as a batch's `set X="..."` leaves it: the quotes are not part of the path */
    if (h5fs_env_path(" \"C:\\RETRO_AGENT\\cr\\t.bin\" ", path, sizeof(path)) != 1)
        return 7;
    /* window: frames 1 and 2; event cap 3 per type - parsed as the glue parses them */
    if (h5fs_parse_window("1,2", &first, &count) != 1)
        return 6;
    evcap = h5fs_env_clamped("3", H5FS_DEF_EVCAP, 0, H5FS_MAX_EVCAP, &bad);
    h5fs_init(&s, rec, 256, frm, 16, first, count, evcap, t, off);
    for (fr = 0; fr < 4; fr++) {
        for (k = 0; k < 10; k++) {
            const h5fs_u32 bytes = 64u * (k + 1);
            const h5fs_u32 fl = (k == 0) ? H5FS_F_FENCE : 0u;
            if (off + bytes + 64 > fifo) {          /* MakeRoom wraps first */
                h5fs_makeroom_calls(&s, 1);
                h5fs_wrap(&s, off + 4);
                off = 0;
            }
            h5fs_session_open(&s, h5fs_pos(&s, off), h5fs_file_index(&s, files[k & 1]), 100 + k, fl);
            t += 50;
            h5fs_session_stamp(&s, t);
            off += bytes;
            t += 200 + 3 * bytes;
            h5fs_session_end(&s, t, h5fs_pos(&s, off));
            frame_bytes[fr] += bytes;
            t += 400;
        }
        /* a session whose room check ran MakeRoom: 12 bytes, ended normally */
        h5fs_makeroom_calls(&s, 1);
        h5fs_session_open(&s, h5fs_pos(&s, off), 2, 600, H5FS_F_MAKEROOM);
        t += 30;
        h5fs_session_stamp(&s, t);
        off += 12;
        frame_bytes[fr] += 12;
        t += 100;
        h5fs_session_end(&s, t, h5fs_pos(&s, off));
        /* a pre-reservation left open (20 bytes): the next room check closes it NOEND;
         * that next one writes nothing before its GR_CHECK_SIZE (empty) */
        h5fs_session_open(&s, h5fs_pos(&s, off), 2, 700, 0);
        h5fs_session_stamp(&s, t + 5);
        off += 20;
        frame_bytes[fr] += 20;
        t += 60;
        h5fs_session_open(&s, h5fs_pos(&s, off), 2, 701, 0);
        h5fs_session_stamp(&s, t);
        t += 40;
        h5fs_session_end(&s, t, h5fs_pos(&s, off));
        /* a GR_CHECK_SIZE with nothing open: an idle end */
        h5fs_session_end(&s, t + 1, h5fs_pos(&s, off));
        /* grFinish with two status polls inside, and a MakeRoom wait inside it */
        h5fs_ev_begin(&s);
        h5fs_ev_begin(&s);
        h5fs_ev_end(&s, H5FS_T_STATUS, t + 10, t + 20, 0x80000000u);
        h5fs_ev_begin(&s);
        h5fs_ev_end(&s, H5FS_T_STATUS, t + 30, t + 40, 0x80000001u);
        h5fs_makeroom_wait(&s, t + 50, t + 150, 9, 0);
        h5fs_ev_end(&s, H5FS_T_FINISH, t + 5, t + 300, 0);
        t += 400;
        /* four top-level status calls: the cap (3) drops one */
        for (k = 0; k < 4; k++) {
            h5fs_ev_begin(&s);
            h5fs_ev_end(&s, H5FS_T_STATUS, t, t + 7, k);
            t += 20;
        }
        /* the swap: its packet, then the frame ends at its return */
        h5fs_ev_begin(&s);
        {
            const h5fs_u64 ts = t;
            h5fs_session_open(&s, h5fs_pos(&s, off), 1, 900, 0);
            h5fs_session_stamp(&s, t + 20);
            off += 16;
            frame_bytes[fr] += 16;
            t += 90;
            h5fs_session_end(&s, t, h5fs_pos(&s, off));
            t += 500;
            h5fs_makeroom_calls(&s, 2);
            h5fs_ev_end(&s, H5FS_T_SWAP, ts, t, 77);
            if (h5fs_frame_end(&s, t, h5fs_pos(&s, off)))
                done_at = (int) fr;
        }
        t += 1000;
        if (fr == 2) {
            /* grSstWinClose + a new grSstWinOpen between frames 2 and 3: the stream position is
             * kept across the pause and the new context's write pointer starts elsewhere */
            paused_pos = h5fs_pos(&s, off);
            off = 256;
            h5fs_rebase(&s, paused_pos, off);
        }
    }
    /* the trace ends inside frame 4 */
    h5fs_session_open(&s, h5fs_pos(&s, off), 1, 1000, 0);
    h5fs_session_stamp(&s, t);
    off += 32;
    t += 300;
    h5fs_session_end(&s, t, h5fs_pos(&s, off));
    h5fs_mark(&s, H5FS_T_CLOSE, t + 10);

    memset(&m, 0, sizeof(m));
    m.flags = H5FS_H_CTRISETUP | H5FS_H_AT_CLOSE;
    m.tsc_hz = 2000000000ull;
    m.hook_cycles = 55;
    m.rdtsc_cycles = 31;
    m.fifo_bytes = fifo;
    m.chips = 4; m.width = 1024; m.height = 768; m.bpp = 16; m.aa = 1;
    m.fence_limit = 0x10000; m.pid = 1234; m.writes = 1; m.opens = 1;
    m.build = "retro3dfx-094l-fifostat h5 glide3x c-trisetup v1";
    m.exe = "harness.exe";

    f = fopen(argv[1], "wb");
    if (!f)
        return 3;
    if (!h5fs_serialize(&s, &m, 1, t + 20, h5fs_pos(&s, off), fput, f))
        return 4;
    if (fclose(f) != 0)
        return 5;

    printf("{\"rows\": %u, \"frames_lost\": %u, \"records\": %u, \"files\": %u, \"done_at\": %d,"
           " \"wraps\": [%u, %u, %u, %u], \"sessions\": [%u, %u, %u, %u], \"bytes\": [%u, %u, %u, %u],"
           " \"frame_bytes\": [%llu, %llu, %llu, %llu], \"noend\": [%u, %u, %u, %u],"
           " \"empty\": [%u, %u, %u, %u], \"idle\": [%u, %u, %u, %u], \"ev_dropped\": [%u, %u, %u, %u],"
           " \"ev_nested\": [%u, %u, %u, %u], \"mr_calls\": [%u, %u, %u, %u], \"cycles\": [%u, %u, %u, %u],"
           " \"rec_n\": [%u, %u, %u, %u], \"window_done\": %u, \"paused_pos\": %llu,"
           " \"fifo_bytes\": [%u, %u, %u, %u], \"path_len\": %u}\n",
           s.frm_n, s.frames_lost, s.rec_n, s.nfiles, done_at,
           frm[0].wraps, frm[1].wraps, frm[2].wraps, frm[3].wraps,
           frm[0].sessions, frm[1].sessions, frm[2].sessions, frm[3].sessions,
           frm[0].bytes, frm[1].bytes, frm[2].bytes, frm[3].bytes,
           frame_bytes[0], frame_bytes[1], frame_bytes[2], frame_bytes[3],
           frm[0].noend, frm[1].noend, frm[2].noend, frm[3].noend,
           frm[0].empty, frm[1].empty, frm[2].empty, frm[3].empty,
           frm[0].idle_ends, frm[1].idle_ends, frm[2].idle_ends, frm[3].idle_ends,
           frm[0].ev_dropped, frm[1].ev_dropped, frm[2].ev_dropped, frm[3].ev_dropped,
           frm[0].ev_nested, frm[1].ev_nested, frm[2].ev_nested, frm[3].ev_nested,
           frm[0].mr_calls, frm[1].mr_calls, frm[2].mr_calls, frm[3].mr_calls,
           frm[0].cycles, frm[1].cycles, frm[2].cycles, frm[3].cycles,
           frm[0].rec_n, frm[1].rec_n, frm[2].rec_n, frm[3].rec_n, s.window_done, paused_pos,
           frm[0].fifo_bytes, frm[1].fifo_bytes, frm[2].fifo_bytes, frm[3].fifo_bytes,
           (unsigned) strlen(path));
    return 0;
}
