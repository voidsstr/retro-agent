/* h5_fifostat_replay.c - replays a script of FIFOSTAT writer calls through the TRUE trace code.
 *
 * Clean-room lane, P0 of the h5 Glide shadow FIFO (voodoo-cleanroom/docs/research/v5-1222/
 * shadow-fifo.md, sec. 7.4). The synthetic trace generator
 * voodoo-cleanroom/vcr-kmd/evidence/perf_1222/shadowsim/gentrace.py ports the trace's state
 * machine to Python and logs every call it makes as one line of a script. This program reads that
 * script and makes the same calls on the pinned copy of the a23e3d1 header
 * (tests/native/h5fifostat_pin.h: h5fs_init, h5fs_session_open/_stamp/_end, h5fs_makeroom_calls/
 * _wait, h5fs_ev_begin/_end, h5fs_mark, h5fs_wrap, h5fs_rebase, h5fs_frame_end, h5fs_serialize),
 * writing the file the DLL would write. tests/python/test_shadowsim.py requires it to be
 * byte-identical to the generator's, so "exactly the a23e3d1 format" is a checked claim.
 *
 * Script lines (one call each; numbers are decimal):
 *   init FIRST COUNT EVCAP T0 POS0 REC_CAP FRM_CAP
 *   open OFF LINE FLAGS FILE...      h5fs_file_index(FILE) + h5fs_session_open at h5fs_pos(OFF)
 *   stamp T | end T OFF | mrcalls N | mrwait T0 T1 POLLS WEDGE | evbegin | evend TYPE T0 T1 A
 *   mark TYPE T | curmarks BITS | frameend T OFF | wrap OFF | rebase POS OFF
 *   meta FLAGS TSC_HZ HOOK RDTSC FIFO CHIPS W H BPP AA FENCE PID WRITES OPENS
 *   build TEXT... | exe TEXT...
 *   serialize PARTIAL NOW OFF        h5fs_serialize to OUT (rewritten at each serialize line)
 *
 * Usage: h5_fifostat_replay SCRIPT OUT.bin ; prints {"rows", "records", "files", "done": [...]}.
 * Exit: 0 ok, 2 usage, 3 a bad line (its number on stderr), 4 the file could not be written.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define H5FIFOSTAT_IMPL
#include "h5fifostat_pin.h"

#define MAXLINE 512
#define MAXNAMES 4096

static char *names[MAXNAMES];
static int nnames;

static int fput(void *ctx, const void *p, h5fs_u32 n)
{
    return fwrite(p, 1, n, (FILE *) ctx) == n;
}

/* the same text gets the same pointer: h5fs_file_index compares pointers first, then text */
static const char *intern(const char *s)
{
    int i;
    size_t n;
    for (i = 0; i < nnames; i++)
        if (strcmp(names[i], s) == 0)
            return names[i];
    if (nnames >= MAXNAMES)
        return NULL;
    n = strlen(s);
    names[nnames] = (char *) malloc(n + 1);
    if (!names[nnames])
        return NULL;
    memcpy(names[nnames], s, n + 1);
    return names[nnames++];
}

static const char *rest(const char *line, int skip)
{
    const char *p = line;
    while (skip-- > 0) {
        while (*p == ' ')
            p++;
        while (*p && *p != ' ')
            p++;
    }
    if (*p == ' ')
        p++;
    return p;
}

int main(int argc, char **argv)
{
    FILE *in, *out;
    char line[MAXLINE];
    char cmd[32];
    h5fs_state s;
    h5fs_meta m;
    h5fs_rec *rec = NULL;
    h5fs_frame *frm = NULL;
    static char build[H5FS_BUILD_BYTES * 2], exe[H5FS_EXE_BYTES * 2];
    unsigned long long v[16];
    int ln = 0, inited = 0, ndone = 0, done[4096];
    int i;

    (void) h5fs_env_path;           /* the pin's parsers: the glue's, not called here */
    (void) h5fs_parse_window;
    (void) h5fs_env_clamped;
    if (argc != 3) {
        fprintf(stderr, "usage: %s SCRIPT OUT.bin\n", argv[0]);
        return 2;
    }
    in = fopen(argv[1], "r");
    if (!in)
        return 2;
    memset(&m, 0, sizeof(m));
    m.build = build;
    m.exe = exe;
    while (fgets(line, sizeof(line), in)) {
        size_t n = strlen(line);
        ln++;
        while (n && (line[n - 1] == '\n' || line[n - 1] == '\r'))
            line[--n] = 0;
        if (!n)
            continue;
        if (sscanf(line, "%31s", cmd) != 1)
            goto bad;
        if (!inited && strcmp(cmd, "init") != 0)
            goto bad;
        if (strcmp(cmd, "init") == 0) {
            if (sscanf(line, "init %llu %llu %llu %llu %llu %llu %llu", &v[0], &v[1], &v[2], &v[3], &v[4],
                       &v[5], &v[6]) != 7 || inited)
                goto bad;
            rec = (h5fs_rec *) calloc(v[5] ? v[5] : 1, sizeof(h5fs_rec));
            frm = (h5fs_frame *) calloc(v[6] ? v[6] : 1, sizeof(h5fs_frame));
            if (!rec || !frm)
                return 4;
            h5fs_init(&s, rec, (h5fs_u32) v[5], frm, (h5fs_u32) v[6], (h5fs_u32) v[0], (h5fs_u32) v[1],
                      (h5fs_u32) v[2], v[3], v[4]);
            inited = 1;
        } else if (strcmp(cmd, "open") == 0) {
            const char *f;
            if (sscanf(line, "open %llu %llu %llu", &v[0], &v[1], &v[2]) != 3)
                goto bad;
            f = intern(rest(line, 4));
            if (!f)
                goto bad;
            h5fs_session_open(&s, h5fs_pos(&s, (h5fs_u32) v[0]), h5fs_file_index(&s, f), (h5fs_u32) v[1],
                              (h5fs_u32) v[2]);
        } else if (strcmp(cmd, "stamp") == 0) {
            if (sscanf(line, "stamp %llu", &v[0]) != 1)
                goto bad;
            h5fs_session_stamp(&s, v[0]);
        } else if (strcmp(cmd, "end") == 0) {
            if (sscanf(line, "end %llu %llu", &v[0], &v[1]) != 2)
                goto bad;
            h5fs_session_end(&s, v[0], h5fs_pos(&s, (h5fs_u32) v[1]));
        } else if (strcmp(cmd, "mrcalls") == 0) {
            if (sscanf(line, "mrcalls %llu", &v[0]) != 1)
                goto bad;
            h5fs_makeroom_calls(&s, (h5fs_u32) v[0]);
        } else if (strcmp(cmd, "mrwait") == 0) {
            if (sscanf(line, "mrwait %llu %llu %llu %llu", &v[0], &v[1], &v[2], &v[3]) != 4)
                goto bad;
            h5fs_makeroom_wait(&s, v[0], v[1], (h5fs_u32) v[2], (int) v[3]);
        } else if (strcmp(cmd, "evbegin") == 0) {
            h5fs_ev_begin(&s);
        } else if (strcmp(cmd, "evend") == 0) {
            if (sscanf(line, "evend %llu %llu %llu %llu", &v[0], &v[1], &v[2], &v[3]) != 4)
                goto bad;
            h5fs_ev_end(&s, (h5fs_u32) v[0], v[1], v[2], (h5fs_u32) v[3]);
        } else if (strcmp(cmd, "mark") == 0) {
            if (sscanf(line, "mark %llu %llu", &v[0], &v[1]) != 2)
                goto bad;
            h5fs_mark(&s, (h5fs_u32) v[0], v[1]);
        } else if (strcmp(cmd, "curmarks") == 0) {
            if (sscanf(line, "curmarks %llu", &v[0]) != 1)
                goto bad;
            s.cur.marks |= (h5fs_u32) v[0];       /* the glue's own `s->cur.marks |= H5FS_M_WRITE` */
        } else if (strcmp(cmd, "frameend") == 0) {
            if (sscanf(line, "frameend %llu %llu", &v[0], &v[1]) != 2)
                goto bad;
            i = h5fs_frame_end(&s, v[0], h5fs_pos(&s, (h5fs_u32) v[1]));
            if (i && ndone < 4096)
                done[ndone++] = (int) s.frame - 1;
        } else if (strcmp(cmd, "wrap") == 0) {
            if (sscanf(line, "wrap %llu", &v[0]) != 1)
                goto bad;
            h5fs_wrap(&s, (h5fs_u32) v[0]);
        } else if (strcmp(cmd, "rebase") == 0) {
            if (sscanf(line, "rebase %llu %llu", &v[0], &v[1]) != 2)
                goto bad;
            h5fs_rebase(&s, v[0], (h5fs_u32) v[1]);
        } else if (strcmp(cmd, "meta") == 0) {
            if (sscanf(line, "meta %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu",
                       &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6], &v[7], &v[8], &v[9], &v[10], &v[11],
                       &v[12], &v[13]) != 14)
                goto bad;
            m.flags = (h5fs_u32) v[0];
            m.tsc_hz = v[1];
            m.hook_cycles = (h5fs_u32) v[2];
            m.rdtsc_cycles = (h5fs_u32) v[3];
            m.fifo_bytes = (h5fs_u32) v[4];
            m.chips = (h5fs_u32) v[5];
            m.width = (h5fs_u32) v[6];
            m.height = (h5fs_u32) v[7];
            m.bpp = (h5fs_u32) v[8];
            m.aa = (h5fs_u32) v[9];
            m.fence_limit = (h5fs_u32) v[10];
            m.pid = (h5fs_u32) v[11];
            m.writes = (h5fs_u32) v[12];
            m.opens = (h5fs_u32) v[13];
        } else if (strcmp(cmd, "build") == 0) {
            strncpy(build, rest(line, 1), sizeof(build) - 1);
        } else if (strcmp(cmd, "exe") == 0) {
            strncpy(exe, rest(line, 1), sizeof(exe) - 1);
        } else if (strcmp(cmd, "serialize") == 0) {
            if (sscanf(line, "serialize %llu %llu %llu", &v[0], &v[1], &v[2]) != 3)
                goto bad;
            out = fopen(argv[2], "wb");
            if (!out)
                return 4;
            if (!h5fs_serialize(&s, &m, (int) v[0], v[1], h5fs_pos(&s, (h5fs_u32) v[2]), fput, out)) {
                fclose(out);
                return 4;
            }
            if (fclose(out) != 0)
                return 4;
        } else {
            goto bad;
        }
    }
    fclose(in);
    printf("{\"rows\": %u, \"records\": %u, \"files\": %u, \"done\": [", s.frm_n, s.rec_n, s.nfiles);
    for (i = 0; i < ndone; i++)
        printf("%s%d", i ? ", " : "", done[i]);
    printf("]}\n");
    return 0;
bad:
    fprintf(stderr, "line %d: %s\n", ln, line);
    return 3;
}
